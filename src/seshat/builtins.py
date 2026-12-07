"""Native (built-in) functions available to every Seshat program."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from .errors import SeshatRuntimeError
from .values import Value, format_value, type_name

if TYPE_CHECKING:  # pragma: no cover
    from .vm import VM

NativeFn = Callable[["VM", "list[Value]"], Value]


@dataclass(frozen=True, slots=True)
class NativeFunction:
    """A function implemented in Python and exposed to Seshat code."""

    name: str
    arity: int  # -1 means "any number of arguments"
    fn: NativeFn

    def __str__(self) -> str:
        return f"<native fn {self.name}>"


def _require_int(value: Value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, float):
        raise SeshatRuntimeError(f"{name} expects a whole number, got {type_name(value)}")
    if not value.is_integer():
        raise SeshatRuntimeError(f"{name} expects a whole number, got {format_value(value)}")
    return int(value)


def _print(vm: VM, args: list[Value]) -> Value:
    vm.write(" ".join(format_value(value) for value in args))
    return None


def _len(vm: VM, args: list[Value]) -> Value:
    target = args[0]
    if isinstance(target, (str, list, dict)):
        return float(len(target))
    raise SeshatRuntimeError(f"len() expects a string, list or map, got {type_name(target)}")


def _str(vm: VM, args: list[Value]) -> Value:
    return format_value(args[0])


def _num(vm: VM, args: list[Value]) -> Value:
    target = args[0]
    if isinstance(target, float) and not isinstance(target, bool):
        return target
    if isinstance(target, str):
        try:
            return float(target.strip())
        except ValueError:
            raise SeshatRuntimeError(
                f"num() cannot read {format_value(target)} as a number"
            ) from None
    raise SeshatRuntimeError(f"num() expects a string or number, got {type_name(target)}")


def _type(vm: VM, args: list[Value]) -> Value:
    return type_name(args[0])


def _push(vm: VM, args: list[Value]) -> Value:
    target = args[0]
    if not isinstance(target, list):
        raise SeshatRuntimeError(f"push() expects a list, got {type_name(target)}")
    target.append(args[1])
    return target


def _keys(vm: VM, args: list[Value]) -> Value:
    target = args[0]
    if not isinstance(target, dict):
        raise SeshatRuntimeError(f"keys() expects a map, got {type_name(target)}")
    return list(target.keys())


def _range(vm: VM, args: list[Value]) -> Value:
    if not 1 <= len(args) <= 3:
        raise SeshatRuntimeError(f"range() expects 1 to 3 arguments, got {len(args)}")
    numbers = [_require_int(value, "range()") for value in args]
    if len(numbers) == 1:
        start, stop, step = 0, numbers[0], 1
    elif len(numbers) == 2:
        start, stop, step = numbers[0], numbers[1], 1
    else:
        start, stop, step = numbers
    if step == 0:
        raise SeshatRuntimeError("range() step cannot be zero")
    return [float(value) for value in range(start, stop, step)]


def _clock(vm: VM, args: list[Value]) -> Value:
    return vm.now()


def _assert(vm: VM, args: list[Value]) -> Value:
    from .values import is_truthy

    if not 1 <= len(args) <= 2:
        raise SeshatRuntimeError(f"assert() expects 1 or 2 arguments, got {len(args)}")
    if is_truthy(args[0]):
        return None
    message = format_value(args[1]) if len(args) == 2 else "assertion failed"
    raise SeshatRuntimeError(f"assertion failed: {message}")


def _sort(vm: VM, args: list[Value]) -> Value:
    target = args[0]
    if not isinstance(target, list):
        raise SeshatRuntimeError(f"sort() expects a list, got {type_name(target)}")
    numbers = all(isinstance(item, float) and not isinstance(item, bool) for item in target)
    strings = all(isinstance(item, str) for item in target)
    if target and not (numbers or strings):
        raise SeshatRuntimeError("sort() expects a list of only numbers or only strings")
    return cast(list[Value], sorted(cast(list[float] | list[str], target)))


def _abs(vm: VM, args: list[Value]) -> Value:
    value = args[0]
    if isinstance(value, bool) or not isinstance(value, float):
        raise SeshatRuntimeError(f"abs() expects a number, got {type_name(value)}")
    return abs(value)


def _sqrt(vm: VM, args: list[Value]) -> Value:
    value = args[0]
    if isinstance(value, bool) or not isinstance(value, float):
        raise SeshatRuntimeError(f"sqrt() expects a number, got {type_name(value)}")
    if value < 0:
        raise SeshatRuntimeError("sqrt() expects a number that is not negative")
    return math.sqrt(value)


def make_builtins() -> dict[str, Value]:
    """Build the global table of native functions."""
    functions = [
        NativeFunction("print", -1, _print),
        NativeFunction("len", 1, _len),
        NativeFunction("str", 1, _str),
        NativeFunction("num", 1, _num),
        NativeFunction("type", 1, _type),
        NativeFunction("push", 2, _push),
        NativeFunction("keys", 1, _keys),
        NativeFunction("range", -1, _range),
        NativeFunction("clock", 0, _clock),
        NativeFunction("assert", -1, _assert),
        NativeFunction("sort", 1, _sort),
        NativeFunction("abs", 1, _abs),
        NativeFunction("sqrt", 1, _sqrt),
    ]
    builtins: dict[str, Value] = {}
    for function in functions:
        builtins[function.name] = function
    return builtins
