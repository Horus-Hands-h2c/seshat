"""Lexer tests: token kinds, positions, literals and error cases."""

from __future__ import annotations

import pytest

from seshat.errors import LexError, SourcePos
from seshat.lexer import tokenize
from seshat.tokens import TokenType


def types_of(source: str) -> list[TokenType]:
    return [token.type for token in tokenize(source)]


def test_empty_input_is_just_eof() -> None:
    assert types_of("") == [TokenType.EOF]


def test_operators_and_punctuation() -> None:
    source = "(){}[],.;+-*/% ** ! == = != < > <= >= && ||"
    assert types_of(source) == [
        TokenType.LEFT_PAREN,
        TokenType.RIGHT_PAREN,
        TokenType.LEFT_BRACE,
        TokenType.RIGHT_BRACE,
        TokenType.LEFT_BRACKET,
        TokenType.RIGHT_BRACKET,
        TokenType.COMMA,
        TokenType.DOT,
        TokenType.SEMICOLON,
        TokenType.PLUS,
        TokenType.MINUS,
        TokenType.STAR,
        TokenType.SLASH,
        TokenType.PERCENT,
        TokenType.STAR_STAR,
        TokenType.BANG,
        TokenType.EQUAL_EQUAL,
        TokenType.EQUAL,
        TokenType.BANG_EQUAL,
        TokenType.LESS,
        TokenType.GREATER,
        TokenType.LESS_EQUAL,
        TokenType.GREATER_EQUAL,
        TokenType.AMP_AMP,
        TokenType.PIPE_PIPE,
        TokenType.EOF,
    ]


def test_keywords_and_identifiers() -> None:
    tokens = tokenize(
        "let const fn if else while for return break continue true false nil and or not"
    )
    assert [token.type for token in tokens][:16] == [
        TokenType.LET,
        TokenType.CONST,
        TokenType.FN,
        TokenType.IF,
        TokenType.ELSE,
        TokenType.WHILE,
        TokenType.FOR,
        TokenType.RETURN,
        TokenType.BREAK,
        TokenType.CONTINUE,
        TokenType.TRUE,
        TokenType.FALSE,
        TokenType.NIL,
        TokenType.AND,
        TokenType.OR,
        TokenType.NOT,
    ]
    identifier = tokenize("letter letter2 _x")[0]
    assert identifier.type is TokenType.IDENTIFIER
    assert identifier.lexeme == "letter"


def test_number_literals() -> None:
    tokens = tokenize("0 12 3.5 100.25")
    assert [token.literal for token in tokens[:-1]] == [0.0, 12.0, 3.5, 100.25]


def test_string_literals_and_escapes() -> None:
    tokens = tokenize(r'"hello" "tab\there" "quote\"inside" "newline\nend"')
    assert [token.literal for token in tokens[:-1]] == [
        "hello",
        "tab\there",
        'quote"inside',
        "newline\nend",
    ]


def test_single_quoted_strings_are_allowed() -> None:
    assert tokenize("'text'")[0].literal == "text"


def test_positions_track_lines_and_columns() -> None:
    tokens = tokenize("let a = 1;\n  let b = 2;\n")
    assert tokens[0].pos == SourcePos(1, 1)
    assert tokens[5].pos == SourcePos(2, 3)
    assert tokens[0].pos.line == 1


def test_comments_are_skipped() -> None:
    source = "// line comment\nlet x = 1; /* block /* nested */ comment */"
    assert types_of(source) == [
        TokenType.LET,
        TokenType.IDENTIFIER,
        TokenType.EQUAL,
        TokenType.NUMBER,
        TokenType.SEMICOLON,
        TokenType.EOF,
    ]


def test_unterminated_string_reports_position() -> None:
    with pytest.raises(LexError) as info:
        tokenize('let x = "open;')
    assert "unterminated string" in info.value.message
    assert info.value.pos == SourcePos(1, 9)


def test_unterminated_block_comment() -> None:
    with pytest.raises(LexError) as info:
        tokenize("/* open")
    assert "unterminated block comment" in info.value.message


def test_unknown_escape_sequence() -> None:
    with pytest.raises(LexError) as info:
        tokenize(r'"bad \q escape"')
    assert "unknown escape sequence" in info.value.message


def test_single_ampersand_is_a_helpful_error() -> None:
    with pytest.raises(LexError) as info:
        tokenize("a & b")
    assert "did you mean '&&'" in info.value.message


def test_unexpected_character() -> None:
    with pytest.raises(LexError) as info:
        tokenize("let x = 1 @ 2;")
    assert "unexpected character" in info.value.message
    assert info.value.pos == SourcePos(1, 11)
