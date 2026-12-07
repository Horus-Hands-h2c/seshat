"""The Seshat lexer: source text in, tokens out.

The lexer is a hand-written scanner. It tracks line and column for every token
so later stages can report precise positions, and it never raises anything but
:class:`~seshat.errors.LexError`.
"""

from __future__ import annotations

from .errors import LexError, SourcePos
from .tokens import KEYWORDS, Token, TokenType

_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "0": "\0",
    "\\": "\\",
    '"': '"',
    "'": "'",
}


class Lexer:
    """Turn a source string into a list of tokens ending with ``EOF``."""

    def __init__(self, source: str) -> None:
        self._source = source
        self._start = 0
        self._current = 0
        self._line = 1
        self._column = 1
        self._start_line = 1
        self._start_column = 1
        self.tokens: list[Token] = []

    def scan(self) -> list[Token]:
        """Scan the whole input and return every token."""
        while not self._at_end():
            self._start = self._current
            self._start_line = self._line
            self._start_column = self._column
            self._scan_token()
        self.tokens.append(Token(TokenType.EOF, "", None, SourcePos(self._line, self._column)))
        return self.tokens

    # ------------------------------------------------------------------ helpers

    def _at_end(self) -> bool:
        return self._current >= len(self._source)

    def _advance(self) -> str:
        char = self._source[self._current]
        self._current += 1
        if char == "\n":
            self._line += 1
            self._column = 1
        else:
            self._column += 1
        return char

    def _peek(self) -> str:
        if self._at_end():
            return "\0"
        return self._source[self._current]

    def _peek_next(self) -> str:
        if self._current + 1 >= len(self._source):
            return "\0"
        return self._source[self._current + 1]

    def _match(self, expected: str) -> bool:
        if self._at_end() or self._source[self._current] != expected:
            return False
        self._advance()
        return True

    def _pos(self) -> SourcePos:
        return SourcePos(self._start_line, self._start_column)

    def _add(self, token_type: TokenType, literal: float | str | None = None) -> None:
        self.tokens.append(
            Token(token_type, self._source[self._start : self._current], literal, self._pos())
        )

    def _error(self, message: str) -> LexError:
        return LexError(message, self._pos())

    # ------------------------------------------------------------------ scanner

    def _scan_token(self) -> None:
        char = self._advance()
        match char:
            case "(":
                self._add(TokenType.LEFT_PAREN)
            case ")":
                self._add(TokenType.RIGHT_PAREN)
            case "{":
                self._add(TokenType.LEFT_BRACE)
            case "}":
                self._add(TokenType.RIGHT_BRACE)
            case "[":
                self._add(TokenType.LEFT_BRACKET)
            case "]":
                self._add(TokenType.RIGHT_BRACKET)
            case ",":
                self._add(TokenType.COMMA)
            case ".":
                self._add(TokenType.DOT)
            case ":":
                self._add(TokenType.COLON)
            case ";":
                self._add(TokenType.SEMICOLON)
            case "+":
                self._add(TokenType.PLUS)
            case "-":
                self._add(TokenType.MINUS)
            case "*":
                self._add(TokenType.STAR_STAR if self._match("*") else TokenType.STAR)
            case "%":
                self._add(TokenType.PERCENT)
            case "!":
                self._add(TokenType.BANG_EQUAL if self._match("=") else TokenType.BANG)
            case "=":
                self._add(TokenType.EQUAL_EQUAL if self._match("=") else TokenType.EQUAL)
            case "<":
                self._add(TokenType.LESS_EQUAL if self._match("=") else TokenType.LESS)
            case ">":
                self._add(TokenType.GREATER_EQUAL if self._match("=") else TokenType.GREATER)
            case "&":
                if not self._match("&"):
                    raise self._error("unexpected character '&'; did you mean '&&'?")
                self._add(TokenType.AMP_AMP)
            case "|":
                if not self._match("|"):
                    raise self._error("unexpected character '|'; did you mean '||'?")
                self._add(TokenType.PIPE_PIPE)
            case "/":
                if self._match("/"):
                    self._line_comment()
                elif self._match("*"):
                    self._block_comment()
                else:
                    self._add(TokenType.SLASH)
            case " " | "\t" | "\r" | "\n":
                return
            case '"' | "'":
                self._string(char)
            case _:
                if char.isdigit():
                    self._number()
                elif char.isalpha() or char == "_":
                    self._identifier()
                else:
                    raise self._error(f"unexpected character {char!r}")

    def _line_comment(self) -> None:
        while not self._at_end() and self._peek() != "\n":
            self._advance()

    def _block_comment(self) -> None:
        depth = 1
        while depth > 0:
            if self._at_end():
                raise self._error("unterminated block comment")
            if self._peek() == "/" and self._peek_next() == "*":
                self._advance()
                self._advance()
                depth += 1
            elif self._peek() == "*" and self._peek_next() == "/":
                self._advance()
                self._advance()
                depth -= 1
            else:
                self._advance()

    def _string(self, quote: str) -> None:
        chars: list[str] = []
        while not self._at_end() and self._peek() != quote:
            char = self._advance()
            if char == "\\":
                if self._at_end():
                    break
                escape = self._advance()
                if escape not in _ESCAPES:
                    raise self._error(f"unknown escape sequence '\\{escape}'")
                chars.append(_ESCAPES[escape])
            else:
                chars.append(char)
        if self._at_end():
            raise self._error("unterminated string")
        self._advance()  # closing quote
        self._add(TokenType.STRING, "".join(chars))

    def _number(self) -> None:
        while self._peek().isdigit():
            self._advance()
        if self._peek() == "." and self._peek_next().isdigit():
            self._advance()
            while self._peek().isdigit():
                self._advance()
        self._add(TokenType.NUMBER, float(self._source[self._start : self._current]))

    def _identifier(self) -> None:
        while self._peek().isalnum() or self._peek() == "_":
            self._advance()
        text = self._source[self._start : self._current]
        self._add(KEYWORDS.get(text, TokenType.IDENTIFIER))


def tokenize(source: str) -> list[Token]:
    """Convenience wrapper around :class:`Lexer`."""
    return Lexer(source).scan()
