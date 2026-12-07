"""Runtime values: formatting, truthiness and equality.

Seshat has no classes and no user-defined types, so a value is one of: a number
(a Python float), a string, a boolean, nil, a list, a map, a closure or a native
function. These helpers are the single place that knows how each one behaves.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias, Union

if TYPE_CHECKING:  # pragma: no cover - import cycle guard for type checkers only
    from .builtins import NativeFunction
    from .vm import Closure

#: A runtime value. Lists and maps are mutable and compared by identity.
Value: TypeAlias = Union[
    float,
    str,
    bool,
    list["Value"],
    dict[str, "Value"],
    "Closure",
    "NativeFunction",
    None,
]


def type_name(value: Value) -> str:
    """Return the Seshat name of a value's type."""
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "map"
    if hasattr(value, "proto"):
        return "function"
    if hasattr(value, "fn"):
        return "native function"
    return "value"


def format_number(value: float) -> str:
    """Format a number the way Seshat prints it: no trailing ``.0``."""
    if value != value:  # NaN
        return "nan"
    if value == float("inf"):
        return "inf"
    if value == float("-inf"):
        return "-inf"
    if value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    return repr(value)


def format_value(value: Value, *, nested: bool = False) -> str:
    """Render a value as text.

    ``nested`` is set while formatting a list or map element, where strings are
    quoted so that ``["a", "b"]`` cannot be confused with ``[a, b]``.
    """
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return format_number(value)
    if isinstance(value, str):
        return _quote(value) if nested else value
    if isinstance(value, list):
        return "[" + ", ".join(format_value(item, nested=True) for item in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(
            f"{_quote(key)}: {format_value(item, nested=True)}" for key, item in value.items()
        )
        return "{" + pairs + "}"
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return f"<fn {name}>"
    return "<value>"


def _quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def is_truthy(value: Value) -> bool:
    """Seshat truthiness: only ``nil`` and ``false`` are false."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return True


def values_equal(left: Value, right: Value) -> bool:
    """Structural equality for scalars, identity for lists and maps."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, float) and isinstance(right, float):
        return left == right
    if isinstance(left, str) and isinstance(right, str):
        return left == right
    return left is right
