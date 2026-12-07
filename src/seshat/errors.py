"""Error types and diagnostic rendering for Seshat.

Every stage of the pipeline raises a subclass of :class:`SeshatError` carrying a
source position. The CLI turns those into a compiler-style diagnostic with the
offending source line and a caret under the column, so a user never has to guess
where a problem is.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, order=True)
class SourcePos:
    """A 1-based line/column position in a source file."""

    line: int
    column: int

    def __str__(self) -> str:
        return f"{self.line}:{self.column}"


class SeshatError(Exception):
    """Base class for every error the language reports to the user."""

    kind = "error"

    def __init__(self, message: str, pos: SourcePos | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.pos = pos

    def __str__(self) -> str:
        if self.pos is None:
            return f"{self.kind}: {self.message}"
        return f"{self.pos}: {self.kind}: {self.message}"


class LexError(SeshatError):
    """Raised when the lexer meets a character or literal it cannot tokenize."""

    kind = "lex error"


class ParseError(SeshatError):
    """Raised when the token stream does not match the grammar."""

    kind = "parse error"


class CompileError(SeshatError):
    """Raised when a well-formed AST cannot be compiled to bytecode."""

    kind = "compile error"


@dataclass(frozen=True, slots=True)
class TraceFrame:
    """One entry of a runtime call stack trace."""

    function: str
    pos: SourcePos | None = None


class SeshatRuntimeError(SeshatError):
    """Raised by the VM when a program fails while running."""

    kind = "runtime error"

    def __init__(
        self,
        message: str,
        pos: SourcePos | None = None,
        frames: tuple[TraceFrame, ...] = (),
    ) -> None:
        super().__init__(message, pos)
        self.frames = frames


def _caret_line(source_line: str, column: int) -> str:
    """Return a caret line pointing at ``column`` (1-based) of ``source_line``.

    Tabs in the source line are preserved so the caret stays under the right
    character in terminals that render tabs.
    """
    prefix = source_line[: max(column - 1, 0)]
    padding = "".join("\t" if ch == "\t" else " " for ch in prefix)
    return padding + "^"


def format_diagnostic(source_name: str, source_text: str, error: SeshatError) -> str:
    """Render ``error`` as a multi-line diagnostic pointing into ``source_text``.

    The layout follows the convention used by compilers such as rustc::

        article.sht:4:11: parse error: expected ';' after expression
          |
        4 | let total = 1 + 2
          |                   ^

    Runtime errors additionally print a stack trace, innermost frame last.
    """
    lines: list[str] = []
    if error.pos is None:
        lines.append(f"{source_name}: {error.kind}: {error.message}")
    else:
        header = f"{source_name}:{error.pos.line}:{error.pos.column}: {error.kind}: {error.message}"
        lines.append(header)
        source_lines = source_text.splitlines()
        if 1 <= error.pos.line <= len(source_lines):
            source_line = source_lines[error.pos.line - 1]
            gutter = str(error.pos.line)
            pad = " " * len(gutter)
            lines.append(f"{pad} |")
            lines.append(f"{gutter} | {source_line}")
            lines.append(f"{pad} | {_caret_line(source_line, error.pos.column)}")

    if isinstance(error, SeshatRuntimeError) and error.frames:
        lines.append("stack trace (most recent call last):")
        for frame in error.frames:
            where = f" at {frame.pos}" if frame.pos is not None else ""
            lines.append(f"  in {frame.function}{where}")
    return "\n".join(lines)
