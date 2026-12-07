"""Token definitions shared by the lexer, parser and diagnostics."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from .errors import SourcePos


class TokenType(Enum):
    """Every lexical category Seshat recognises."""

    # Single-character tokens.
    LEFT_PAREN = auto()
    RIGHT_PAREN = auto()
    LEFT_BRACE = auto()
    RIGHT_BRACE = auto()
    LEFT_BRACKET = auto()
    RIGHT_BRACKET = auto()
    COMMA = auto()
    DOT = auto()
    COLON = auto()
    SEMICOLON = auto()

    # One or two character operators.
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    STAR_STAR = auto()
    SLASH = auto()
    PERCENT = auto()
    BANG = auto()
    BANG_EQUAL = auto()
    EQUAL = auto()
    EQUAL_EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    LESS = auto()
    LESS_EQUAL = auto()
    AMP_AMP = auto()
    PIPE_PIPE = auto()
    ARROW = auto()

    # Literals and identifiers.
    IDENTIFIER = auto()
    NUMBER = auto()
    STRING = auto()

    # Keywords.
    AND = auto()
    BREAK = auto()
    CONST = auto()
    CONTINUE = auto()
    ELSE = auto()
    FALSE = auto()
    FN = auto()
    FOR = auto()
    IF = auto()
    LET = auto()
    NIL = auto()
    OR = auto()
    NOT = auto()
    RETURN = auto()
    TRUE = auto()
    WHILE = auto()

    EOF = auto()


KEYWORDS: dict[str, TokenType] = {
    "and": TokenType.AND,
    "break": TokenType.BREAK,
    "const": TokenType.CONST,
    "continue": TokenType.CONTINUE,
    "else": TokenType.ELSE,
    "false": TokenType.FALSE,
    "fn": TokenType.FN,
    "for": TokenType.FOR,
    "if": TokenType.IF,
    "let": TokenType.LET,
    "nil": TokenType.NIL,
    "not": TokenType.NOT,
    "or": TokenType.OR,
    "return": TokenType.RETURN,
    "true": TokenType.TRUE,
    "while": TokenType.WHILE,
}


@dataclass(frozen=True, slots=True)
class Token:
    """A single lexeme plus its resolved type, literal value and position."""

    type: TokenType
    lexeme: str
    literal: float | str | None
    pos: SourcePos

    def describe(self) -> str:
        """Human-readable form used in "expected X, found Y" messages."""
        if self.type is TokenType.EOF:
            return "end of file"
        if self.type is TokenType.STRING:
            return f"string {self.lexeme}"
        return f"'{self.lexeme}'"
