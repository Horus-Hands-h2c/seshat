"""Parser tests: tree shape, precedence and error reporting."""

from __future__ import annotations

import pytest

from seshat import ast
from seshat.errors import ParseError, SourcePos
from seshat.lexer import tokenize
from seshat.parser import Parser


def parse(source: str) -> tuple[ast.Stmt, ...]:
    return Parser(tokenize(source)).parse()


def parse_expr(source: str) -> ast.Expr:
    return Parser(tokenize(source)).parse_expression()


def test_let_and_const_declarations() -> None:
    statements = parse("let a = 1; const b = 2;")
    first, second = statements
    assert isinstance(first, ast.LetStmt)
    assert first.name == "a"
    assert first.is_const is False
    assert isinstance(second, ast.LetStmt)
    assert second.is_const is True


def test_let_without_initializer_is_allowed() -> None:
    (statement,) = parse("let a;")
    assert isinstance(statement, ast.LetStmt)
    assert statement.initializer is None


def test_const_without_initializer_is_rejected() -> None:
    with pytest.raises(ParseError) as info:
        parse("const a;")
    assert "needs an initializer" in info.value.message


def test_function_declaration_shape() -> None:
    (statement,) = parse("fn add(a, b) { return a + b; }")
    assert isinstance(statement, ast.FunctionDecl)
    assert statement.name == "add"
    assert statement.params == ("a", "b")
    assert isinstance(statement.body[0], ast.ReturnStmt)


def test_duplicate_parameter_is_rejected() -> None:
    with pytest.raises(ParseError) as info:
        parse("fn f(a, a) { return a; }")
    assert "duplicate parameter" in info.value.message


def test_precedence_multiplication_before_addition() -> None:
    expr = parse_expr("1 + 2 * 3")
    assert isinstance(expr, ast.Binary)
    assert expr.op.name == "PLUS"
    assert isinstance(expr.right, ast.Binary)
    assert expr.right.op.name == "STAR"


def test_power_is_right_associative() -> None:
    expr = parse_expr("2 ** 3 ** 2")
    assert isinstance(expr, ast.Binary)
    assert expr.op.name == "STAR_STAR"
    assert isinstance(expr.right, ast.Binary)
    assert expr.right.op.name == "STAR_STAR"


def test_unary_minus_binds_looser_than_power() -> None:
    expr = parse_expr("-2 ** 2")
    assert isinstance(expr, ast.Unary)
    assert isinstance(expr.operand, ast.Binary)


def test_logical_operators_are_logical_nodes() -> None:
    expr = parse_expr("a and b or c")
    assert isinstance(expr, ast.Logical)
    assert expr.op.name == "OR"
    assert isinstance(expr.left, ast.Logical)


def test_call_and_index_chain() -> None:
    expr = parse_expr("outer(1)(2)[3]")
    assert isinstance(expr, ast.Index)
    assert isinstance(expr.target, ast.Call)
    assert isinstance(expr.target.callee, ast.Call)


def test_assignment_to_index() -> None:
    expr = parse_expr("items[0] = 5")
    assert isinstance(expr, ast.IndexAssign)
    assert isinstance(expr.index, ast.Literal)


def test_invalid_assignment_target() -> None:
    with pytest.raises(ParseError) as info:
        parse("1 + 2 = 3;")
    assert "invalid assignment target" in info.value.message


def test_list_and_map_literals_with_trailing_comma() -> None:
    expr = parse_expr('{"a": [1, 2,], "b": [],}')
    assert isinstance(expr, ast.MapExpr)
    assert len(expr.pairs) == 2
    key, value = expr.pairs[0]
    assert isinstance(key, ast.Literal)
    assert isinstance(value, ast.ListExpr)
    assert len(value.items) == 2


def test_anonymous_function_expression() -> None:
    expr = parse_expr("fn(x) { return x; }")
    assert isinstance(expr, ast.FunctionExpr)
    assert expr.params == ("x",)


def test_for_loop_parts() -> None:
    (statement,) = parse("for (let i = 0; i < 3; i = i + 1) { }")
    assert isinstance(statement, ast.ForStmt)
    assert isinstance(statement.initializer, ast.LetStmt)
    assert statement.condition is not None
    assert statement.update is not None


def test_missing_semicolon_reports_position() -> None:
    with pytest.raises(ParseError) as info:
        parse("let a = 1\nlet b = 2;")
    assert info.value.pos == SourcePos(2, 1)
    assert "expected ';'" in info.value.message


def test_unclosed_block_reports_eof() -> None:
    with pytest.raises(ParseError) as info:
        parse("if (true) { print(1);")
    assert "expected '}'" in info.value.message


def test_parse_expression_rejects_trailing_tokens() -> None:
    with pytest.raises(ParseError) as info:
        Parser(tokenize("1 + 1 2")).parse_expression()
    assert "after expression" in info.value.message


def test_if_else_binding() -> None:
    (statement,) = parse("if (a) if (b) print(1); else print(2);")
    assert isinstance(statement, ast.IfStmt)
    assert isinstance(statement.then_branch, ast.IfStmt)
    assert statement.else_branch is None
    assert statement.then_branch.else_branch is not None
