"""The Seshat abstract syntax tree.

The parser produces these nodes; the compiler consumes them. Nodes are frozen
dataclasses so a tree can be hashed, compared in tests and shared between
threads without defensive copying.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import SourcePos
from .tokens import TokenType

LiteralValue = float | str | bool | None


class Node:
    """Base class for every AST node."""

    __slots__ = ()

    pos: SourcePos


class Expr(Node):
    """Base class for expressions."""

    __slots__ = ()


class Stmt(Node):
    """Base class for statements."""

    __slots__ = ()


@dataclass(frozen=True, slots=True)
class Literal(Expr):
    value: LiteralValue
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class ListExpr(Expr):
    items: tuple[Expr, ...]
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class MapExpr(Expr):
    pairs: tuple[tuple[Expr, Expr], ...]
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Grouping(Expr):
    expression: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Unary(Expr):
    op: TokenType
    operand: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Binary(Expr):
    left: Expr
    op: TokenType
    right: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Logical(Expr):
    left: Expr
    op: TokenType
    right: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Variable(Expr):
    name: str
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Assign(Expr):
    name: str
    value: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Call(Expr):
    callee: Expr
    arguments: tuple[Expr, ...]
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class Index(Expr):
    target: Expr
    index: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class IndexAssign(Expr):
    target: Expr
    index: Expr
    value: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class FunctionExpr(Expr):
    params: tuple[str, ...]
    body: tuple[Stmt, ...]
    pos: SourcePos
    name: str = field(default="")


@dataclass(frozen=True, slots=True)
class ExprStmt(Stmt):
    expression: Expr
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class LetStmt(Stmt):
    name: str
    initializer: Expr | None
    is_const: bool
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class BlockStmt(Stmt):
    statements: tuple[Stmt, ...]
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class IfStmt(Stmt):
    condition: Expr
    then_branch: Stmt
    else_branch: Stmt | None
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class WhileStmt(Stmt):
    condition: Expr
    body: Stmt
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class ForStmt(Stmt):
    initializer: Stmt | None
    condition: Expr | None
    update: Expr | None
    body: Stmt
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class FunctionDecl(Stmt):
    name: str
    params: tuple[str, ...]
    body: tuple[Stmt, ...]
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class ReturnStmt(Stmt):
    value: Expr | None
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class BreakStmt(Stmt):
    pos: SourcePos


@dataclass(frozen=True, slots=True)
class ContinueStmt(Stmt):
    pos: SourcePos
