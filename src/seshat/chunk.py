"""Bytecode containers and the disassembler.

A :class:`FunctionProto` owns a chunk: a flat list of instructions, a constant
pool, and the upvalue descriptors its closures need. The disassembler renders a
chunk as text, which is what ``seshat dis`` prints and what the compiler tests
assert against.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TypeAlias

from .errors import SourcePos


class Op(Enum):
    """Bytecode opcodes."""

    CONST = auto()
    NIL = auto()
    TRUE = auto()
    FALSE = auto()
    POP = auto()

    GET_LOCAL = auto()
    SET_LOCAL = auto()
    GET_GLOBAL = auto()
    DEFINE_GLOBAL = auto()
    SET_GLOBAL = auto()
    GET_UPVALUE = auto()
    SET_UPVALUE = auto()

    BUILD_LIST = auto()
    BUILD_MAP = auto()
    INDEX_GET = auto()
    INDEX_SET = auto()

    ADD = auto()
    SUB = auto()
    MUL = auto()
    DIV = auto()
    MOD = auto()
    POW = auto()
    NEG = auto()
    NOT = auto()
    EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    LESS = auto()
    LESS_EQUAL = auto()

    JUMP = auto()
    JUMP_IF_FALSE = auto()
    JUMP_IF_TRUE = auto()
    LOOP = auto()

    CALL = auto()
    CLOSURE = auto()
    CLOSE_UPVALUE = auto()
    RETURN = auto()
    HALT = auto()


#: Opcodes that carry a single integer operand.
OPERANDS: dict[Op, str] = {
    Op.CONST: "constant",
    Op.GET_LOCAL: "slot",
    Op.SET_LOCAL: "slot",
    Op.GET_GLOBAL: "name",
    Op.DEFINE_GLOBAL: "name",
    Op.SET_GLOBAL: "name",
    Op.GET_UPVALUE: "upvalue",
    Op.SET_UPVALUE: "upvalue",
    Op.BUILD_LIST: "count",
    Op.BUILD_MAP: "count",
    Op.JUMP: "target",
    Op.JUMP_IF_FALSE: "target",
    Op.JUMP_IF_TRUE: "target",
    Op.LOOP: "target",
    Op.CALL: "argc",
    Op.CLOSURE: "function",
}


@dataclass(frozen=True, slots=True)
class Instruction:
    """One bytecode instruction with its source position."""

    op: Op
    pos: SourcePos
    operand: int = 0

    def __str__(self) -> str:
        if self.op in OPERANDS:
            return f"{self.op.name} {self.operand}"
        return self.op.name


@dataclass(frozen=True, slots=True)
class UpvalueSpec:
    """How a closure captures one upvalue from its enclosing frame."""

    is_local: bool
    index: int


@dataclass(slots=True)
class FunctionProto:
    """A compiled function: code, constants and closure metadata."""

    name: str
    arity: int
    code: list[Instruction] = field(default_factory=list)
    constants: list[Constant] = field(default_factory=list)
    upvalues: list[UpvalueSpec] = field(default_factory=list)
    params: list[str] = field(default_factory=list)
    pos: SourcePos = field(default_factory=lambda: SourcePos(1, 1))
    slot_count: int = 0

    def add_constant(self, value: Constant) -> int:
        """Return the index of ``value`` in the constant pool, appending it once."""
        for index, existing in enumerate(self.constants):
            if type(existing) is type(value) and existing == value:
                return index
        self.constants.append(value)
        return len(self.constants) - 1

    def __str__(self) -> str:
        return f"<fn {self.name}/{self.arity}>"


#: Anything that can live in a constant pool.
Constant: TypeAlias = float | str | FunctionProto


def _describe_operand(proto: FunctionProto, instruction: Instruction) -> str:
    kind = OPERANDS.get(instruction.op)
    if kind is None:
        return ""
    if kind == "constant":
        value = proto.constants[instruction.operand]
        if isinstance(value, FunctionProto):
            return f"{instruction.operand} <fn {value.name}/{value.arity}>"
        return f"{instruction.operand} {value!r}"
    if kind in {"name", "function"}:
        value = proto.constants[instruction.operand]
        return f"{instruction.operand} {value!r}"
    if kind in {"target"}:
        return f"-> {instruction.operand:04d}"
    if kind == "slot":
        return f"slot {instruction.operand}"
    if kind == "upvalue":
        return f"upvalue {instruction.operand}"
    return str(instruction.operand)


def disassemble_function(proto: FunctionProto) -> str:
    """Render one function's chunk, including every nested function."""
    header = (
        f"== fn {proto.name}/{proto.arity} "
        f"({len(proto.code)} instructions, {len(proto.constants)} constants) =="
    )
    lines = [header]
    for offset, instruction in enumerate(proto.code):
        operand = _describe_operand(proto, instruction)
        body = f"{offset:04d}  {instruction.op.name:<16}{operand}"
        lines.append(f"{body:<56}; line {instruction.pos.line}")
    for constant in proto.constants:
        if isinstance(constant, FunctionProto):
            lines.append("")
            lines.append(disassemble_function(constant))
    return "\n".join(lines)


def disassemble(proto: FunctionProto) -> str:
    """Render a whole program starting from its top-level function."""
    return disassemble_function(proto)
