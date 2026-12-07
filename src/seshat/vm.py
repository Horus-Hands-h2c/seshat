"""The Seshat virtual machine: a stack machine over compiled chunks.

Execution model
---------------
Values live on a single value stack. A call pushes its arguments and callee onto
the stack; the callee's frame records where its first slot starts. Locals are
therefore plain stack slots, and closures capture them either as open upvalues
(a pointer into the stack) or closed upvalues (a copy taken when the local goes
out of scope).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from .builtins import NativeFunction, make_builtins
from .chunk import FunctionProto, Instruction, Op
from .errors import SeshatRuntimeError, SourcePos, TraceFrame
from .values import Value, format_value, is_truthy, type_name, values_equal

MAX_FRAMES = 256

_UNSET = object()

_SYMBOLS = {Op.SUB: "-", Op.MUL: "*", Op.DIV: "/", Op.MOD: "%", Op.POW: "**"}


def _operand(instruction: Instruction) -> int:
    if instruction.operand is None:
        raise SeshatRuntimeError(
            f"internal error: {instruction.op.name} is missing its operand", instruction.pos
        )
    return instruction.operand


class Upvalue:
    """A captured variable: an open slot on the stack, or a closed copy."""

    __slots__ = ("_closed", "_index", "_stack")

    def __init__(self, stack: list[Value], index: int) -> None:
        self._stack: list[Value] | None = stack
        self._index = index
        self._closed: Value | object = _UNSET

    @property
    def index(self) -> int:
        return self._index

    @property
    def is_open(self) -> bool:
        return self._closed is _UNSET

    def get(self) -> Value:
        if self._closed is _UNSET:
            if self._stack is None:  # pragma: no cover - defensive
                raise SeshatRuntimeError("internal error: closed upvalue without a value")
            return self._stack[self._index]
        return cast(Value, self._closed)

    def set(self, value: Value) -> None:
        if self._closed is _UNSET:
            if self._stack is None:  # pragma: no cover - defensive
                raise SeshatRuntimeError("internal error: closed upvalue without a value")
            self._stack[self._index] = value
            return
        self._closed = value

    def close(self) -> None:
        if self._closed is _UNSET:
            self._closed = self.get()
            self._stack = None

    def __repr__(self) -> str:
        state = "open" if self.is_open else "closed"
        return f"<upvalue {state} {self._index}>"


class Closure:
    """A compiled function together with the upvalues it captured."""

    __slots__ = ("proto", "upvalues")

    def __init__(self, proto: FunctionProto, upvalues: list[Upvalue]) -> None:
        self.proto = proto
        self.upvalues = upvalues

    @property
    def name(self) -> str:
        return self.proto.name

    def __repr__(self) -> str:
        return f"<fn {self.proto.name}/{self.proto.arity}>"


@dataclass(slots=True)
class CallFrame:
    """One active call: which closure, where it is, and where its slots start."""

    closure: Closure
    ip: int
    slot_start: int


class VM:
    """Execute compiled Seshat bytecode."""

    def __init__(
        self,
        write: Callable[[str], None] | None = None,
        now: Callable[[], float] | None = None,
    ) -> None:
        self.write: Callable[[str], None] = write if write is not None else print
        self.now: Callable[[], float] = now if now is not None else time.perf_counter
        self.globals: dict[str, Value] = dict(make_builtins())
        self.stack: list[Value] = []
        self.frames: list[CallFrame] = []
        self.open_upvalues: list[Upvalue] = []
        self.counting = False
        self.instruction_count = 0

    # ------------------------------------------------------------------- public

    def interpret(self, proto: FunctionProto) -> Value:
        """Run a compiled program and return the value it returns."""
        self.frames.append(CallFrame(Closure(proto, []), 0, 0))
        self.stack.append(self.frames[-1].closure)  # slot 0 holds the running closure
        try:
            return self.run()
        except SeshatRuntimeError as error:
            if error.pos is None:
                error.pos = self._current_pos()
            if not error.frames:
                error.frames = self._trace()
            raise
        finally:
            self.stack.clear()
            self.frames.clear()
            self.open_upvalues.clear()

    def run(self) -> Value:
        """The dispatch loop. Returns when the outermost frame returns.

        Hot locals (the stack, its push/pop, the current chunk) are bound to
        Python locals because attribute lookups dominate a dispatch loop this
        tight. They are rebound whenever execution moves to another frame.
        """
        stack = self.stack
        push = stack.append
        pop = stack.pop
        frame = self.frames[-1]
        code = frame.closure.proto.code
        constants = frame.closure.proto.constants
        counting = self.counting
        while True:
            if counting:
                self.instruction_count += 1
            instruction = code[frame.ip]
            frame.ip += 1
            op = instruction.op
            arg = instruction.operand
            pos = instruction.pos
            match op:
                case Op.CONST:
                    push(cast(Value, constants[arg]))
                case Op.NIL:
                    push(None)
                case Op.TRUE:
                    push(True)
                case Op.FALSE:
                    push(False)
                case Op.POP:
                    pop()
                case Op.GET_LOCAL:
                    push(stack[frame.slot_start + arg])
                case Op.SET_LOCAL:
                    stack[frame.slot_start + arg] = stack[-1]
                case Op.GET_GLOBAL:
                    name = cast(str, constants[arg])
                    if name not in self.globals:
                        raise SeshatRuntimeError(f"undefined variable '{name}'", pos)
                    push(self.globals[name])
                case Op.DEFINE_GLOBAL:
                    self.globals[cast(str, constants[arg])] = pop()
                case Op.SET_GLOBAL:
                    name = cast(str, constants[arg])
                    if name not in self.globals:
                        raise SeshatRuntimeError(f"undefined variable '{name}'", pos)
                    self.globals[name] = stack[-1]
                case Op.GET_UPVALUE:
                    push(frame.closure.upvalues[arg].get())
                case Op.SET_UPVALUE:
                    frame.closure.upvalues[arg].set(stack[-1])
                case Op.BUILD_LIST:
                    if arg:
                        items = stack[len(stack) - arg :]
                        del stack[len(stack) - arg :]
                    else:
                        items = []
                    push(list(items))
                case Op.BUILD_MAP:
                    if arg:
                        entries = stack[len(stack) - 2 * arg :]
                        del stack[len(stack) - 2 * arg :]
                    else:
                        entries = []
                    push(self._build_map(entries, pos))
                case Op.INDEX_GET:
                    index = pop()
                    target = pop()
                    push(self._index_get(target, index, pos))
                case Op.INDEX_SET:
                    value = pop()
                    index = pop()
                    target = pop()
                    self._index_set(target, index, value, pos)
                    push(value)
                case Op.ADD:
                    right = pop()
                    left = pop()
                    if isinstance(left, float) and isinstance(right, float):
                        push(left + right)
                    elif isinstance(left, str) and isinstance(right, str):
                        # Kept as a separate branch so the type checker narrows
                        # each operand before the addition.
                        push(left + right)
                    else:
                        raise SeshatRuntimeError(
                            f"cannot add {type_name(left)} and {type_name(right)}", pos
                        )
                case Op.SUB | Op.MUL | Op.DIV | Op.MOD | Op.POW:
                    right = pop()
                    left = pop()
                    if type(left) is not float or type(right) is not float:
                        raise SeshatRuntimeError(
                            f"cannot apply '{_SYMBOLS[op]}' to {type_name(left)} "
                            f"and {type_name(right)}",
                            pos,
                        )
                    if op is Op.SUB:
                        push(left - right)
                    elif op is Op.MUL:
                        push(left * right)
                    elif op is Op.DIV:
                        if right == 0:
                            raise SeshatRuntimeError("division by zero", pos)
                        push(left / right)
                    elif op is Op.MOD:
                        if right == 0:
                            raise SeshatRuntimeError("division by zero", pos)
                        push(left % right)
                    else:
                        powered = left**right
                        if isinstance(powered, complex):
                            raise SeshatRuntimeError("result is not a real number", pos)
                        push(float(powered))
                case Op.NEG:
                    operand = pop()
                    if type(operand) is not float:
                        raise SeshatRuntimeError(f"cannot negate {type_name(operand)}", pos)
                    push(-operand)
                case Op.NOT:
                    push(not is_truthy(pop()))
                case Op.EQUAL:
                    right = pop()
                    left = pop()
                    push(values_equal(left, right))
                case Op.GREATER | Op.GREATER_EQUAL | Op.LESS | Op.LESS_EQUAL:
                    right = pop()
                    left = pop()
                    if type(left) is not float or type(right) is not float:
                        raise SeshatRuntimeError(
                            f"cannot compare {type_name(left)} and {type_name(right)}", pos
                        )
                    if op is Op.GREATER:
                        push(left > right)
                    elif op is Op.GREATER_EQUAL:
                        push(left >= right)
                    elif op is Op.LESS:
                        push(left < right)
                    else:
                        push(left <= right)
                case Op.JUMP | Op.LOOP:
                    frame.ip = arg
                case Op.JUMP_IF_FALSE:
                    if not is_truthy(stack[-1]):
                        frame.ip = arg
                case Op.JUMP_IF_TRUE:
                    if is_truthy(stack[-1]):
                        frame.ip = arg
                case Op.CALL:
                    frame = self._call(arg, frame, pos)
                    code = frame.closure.proto.code
                    constants = frame.closure.proto.constants
                case Op.CLOSURE:
                    proto = cast(FunctionProto, constants[arg])
                    push(Closure(proto, self._capture(proto, frame)))
                case Op.CLOSE_UPVALUE:
                    self._close_upvalue_at(len(stack) - 1)
                    pop()
                case Op.RETURN:
                    result = pop()
                    finished = self.frames.pop()
                    self._close_upvalues(finished.slot_start)
                    del stack[finished.slot_start :]
                    if not self.frames:
                        return result
                    push(result)
                    frame = self.frames[-1]
                    code = frame.closure.proto.code
                    constants = frame.closure.proto.constants
                case Op.HALT:  # pragma: no cover - reserved for embedders
                    return None
                case _:  # pragma: no cover - every opcode is handled above
                    raise SeshatRuntimeError(f"internal error: unknown opcode {op.name}", pos)

    # ------------------------------------------------------------------ helpers

    def _current_pos(self) -> SourcePos | None:
        if not self.frames:
            return None
        frame = self.frames[-1]
        code = frame.closure.proto.code
        if not code:
            return None
        return code[min(frame.ip - 1, len(code) - 1)].pos

    def _trace(self) -> tuple[TraceFrame, ...]:
        frames: list[TraceFrame] = []
        for frame in self.frames:
            code = frame.closure.proto.code
            pos = code[min(frame.ip - 1, len(code) - 1)].pos if code else None
            frames.append(TraceFrame(frame.closure.proto.name, pos))
        return tuple(frames)

    def _capture(self, proto: FunctionProto, frame: CallFrame) -> list[Upvalue]:
        upvalues: list[Upvalue] = []
        for spec in proto.upvalues:
            if spec.is_local:
                upvalues.append(self._capture_upvalue(frame.slot_start + spec.index))
            else:
                upvalues.append(frame.closure.upvalues[spec.index])
        return upvalues

    def _capture_upvalue(self, slot: int) -> Upvalue:
        for upvalue in self.open_upvalues:
            if upvalue.is_open and upvalue.index == slot:
                return upvalue
        upvalue = Upvalue(self.stack, slot)
        self.open_upvalues.append(upvalue)
        return upvalue

    def _close_upvalue_at(self, slot: int) -> None:
        for upvalue in list(self.open_upvalues):
            if upvalue.is_open and upvalue.index == slot:
                upvalue.close()
                self.open_upvalues.remove(upvalue)

    def _close_upvalues(self, from_slot: int) -> None:
        for upvalue in list(self.open_upvalues):
            if upvalue.is_open and upvalue.index >= from_slot:
                upvalue.close()
                self.open_upvalues.remove(upvalue)

    def _call(self, argc: int, frame: CallFrame, pos: SourcePos) -> CallFrame:
        callee_slot = len(self.stack) - argc - 1
        callee = self.stack[callee_slot]
        if isinstance(callee, NativeFunction):
            self._check_arity(callee.name, callee.arity, argc, pos)
            arguments = list(self.stack[callee_slot + 1 :])
            result = callee.fn(self, arguments)
            del self.stack[callee_slot:]
            self.stack.append(result)
            return frame
        if isinstance(callee, Closure):
            self._check_arity(callee.proto.name, callee.proto.arity, argc, pos)
            if len(self.frames) >= MAX_FRAMES:
                raise SeshatRuntimeError(
                    f"stack overflow: call depth exceeded {MAX_FRAMES} frames", pos
                )
            self.frames.append(CallFrame(callee, 0, callee_slot))
            return self.frames[-1]
        raise SeshatRuntimeError(
            f"cannot call {type_name(callee)} value {format_value(callee)}", pos
        )

    @staticmethod
    def _check_arity(name: str, arity: int, argc: int, pos: SourcePos) -> None:
        if arity >= 0 and argc != arity:
            plural = "s" if arity != 1 else ""
            raise SeshatRuntimeError(
                f"{name}() expects {arity} argument{plural} but got {argc}", pos
            )

    @staticmethod
    def _build_map(entries: list[Value], pos: SourcePos) -> dict[str, Value]:
        mapping: dict[str, Value] = {}
        for offset in range(0, len(entries), 2):
            key = entries[offset]
            if not isinstance(key, str):
                raise SeshatRuntimeError(f"map keys must be strings, got {type_name(key)}", pos)
            mapping[key] = entries[offset + 1]
        return mapping

    def _index_get(self, target: Value, index: Value, pos: SourcePos) -> Value:
        if isinstance(target, list):
            return target[self._list_index(index, len(target), pos)]
        if isinstance(target, dict):
            if not isinstance(index, str):
                raise SeshatRuntimeError(f"map keys must be strings, got {type_name(index)}", pos)
            return target.get(index)
        raise SeshatRuntimeError(f"cannot index {type_name(target)}", pos)

    def _index_set(self, target: Value, index: Value, value: Value, pos: SourcePos) -> None:
        if isinstance(target, list):
            target[self._list_index(index, len(target), pos)] = value
            return
        if isinstance(target, dict):
            if not isinstance(index, str):
                raise SeshatRuntimeError(f"map keys must be strings, got {type_name(index)}", pos)
            target[index] = value
            return
        raise SeshatRuntimeError(f"cannot assign into {type_name(target)}", pos)

    @staticmethod
    def _list_index(index: Value, length: int, pos: SourcePos) -> int:
        if type(index) is not float:
            raise SeshatRuntimeError(f"list index must be a number, got {type_name(index)}", pos)
        if not index.is_integer():
            raise SeshatRuntimeError(f"list index must be whole, got {format_value(index)}", pos)
        offset = int(index)
        if offset < 0 or offset >= length:
            raise SeshatRuntimeError(f"list index {offset} is out of range (length {length})", pos)
        return offset
