"""The Seshat parser: tokens in, AST out.

A recursive-descent parser with precedence climbing for binary operators. Every
error carries the position of the token that broke the grammar.
"""

from __future__ import annotations

from . import ast
from .errors import ParseError
from .tokens import Token, TokenType

# Binary operator precedence, loosest first. Assignment binds below all of them.
_BINARY_PRECEDENCE: dict[TokenType, int] = {
    TokenType.OR: 1,
    TokenType.PIPE_PIPE: 1,
    TokenType.AND: 2,
    TokenType.AMP_AMP: 2,
    TokenType.EQUAL_EQUAL: 3,
    TokenType.BANG_EQUAL: 3,
    TokenType.GREATER: 4,
    TokenType.GREATER_EQUAL: 4,
    TokenType.LESS: 4,
    TokenType.LESS_EQUAL: 4,
    TokenType.PLUS: 5,
    TokenType.MINUS: 5,
    TokenType.STAR: 6,
    TokenType.SLASH: 6,
    TokenType.PERCENT: 6,
}

_LOGICAL = frozenset({TokenType.OR, TokenType.PIPE_PIPE, TokenType.AND, TokenType.AMP_AMP})


class Parser:
    """Parse a token list into a sequence of statements."""

    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._current = 0

    def parse(self) -> tuple[ast.Stmt, ...]:
        """Parse a whole program."""
        statements: list[ast.Stmt] = []
        while not self._check(TokenType.EOF):
            statements.append(self._declaration())
        return tuple(statements)

    def parse_expression(self) -> ast.Expr:
        """Parse a single expression and require end of input (used by the REPL)."""
        expr = self._expression()
        if not self._check(TokenType.EOF):
            raise self._error(
                self._peek(), f"unexpected {self._peek().describe()} after expression"
            )
        return expr

    # ------------------------------------------------------------------ helpers

    def _peek(self) -> Token:
        return self._tokens[self._current]

    def _previous(self) -> Token:
        return self._tokens[self._current - 1]

    def _at_end(self) -> bool:
        return self._peek().type is TokenType.EOF

    def _advance(self) -> Token:
        if not self._at_end():
            self._current += 1
        return self._previous()

    def _check(self, token_type: TokenType) -> bool:
        return self._peek().type is token_type

    def _match(self, *types: TokenType) -> bool:
        for token_type in types:
            if self._check(token_type):
                self._advance()
                return True
        return False

    def _consume(self, token_type: TokenType, message: str) -> Token:
        if self._check(token_type):
            return self._advance()
        raise self._error(self._peek(), message)

    @staticmethod
    def _error(token: Token, message: str) -> ParseError:
        return ParseError(f"{message} (found {token.describe()})", token.pos)

    # ------------------------------------------------------------- declarations

    def _declaration(self) -> ast.Stmt:
        if self._match(TokenType.FN):
            return self._function_decl()
        if self._match(TokenType.LET):
            return self._let_decl(is_const=False)
        if self._match(TokenType.CONST):
            return self._let_decl(is_const=True)
        return self._statement()

    def _function_decl(self) -> ast.Stmt:
        keyword = self._previous()
        name = self._consume(TokenType.IDENTIFIER, "expected function name")
        params, body = self._function_tail()
        return ast.FunctionDecl(name.lexeme, params, body, keyword.pos)

    def _function_tail(self) -> tuple[tuple[str, ...], tuple[ast.Stmt, ...]]:
        self._consume(TokenType.LEFT_PAREN, "expected '(' before parameter list")
        params: list[str] = []
        if not self._check(TokenType.RIGHT_PAREN):
            while True:
                param = self._consume(TokenType.IDENTIFIER, "expected parameter name")
                if param.lexeme in params:
                    raise self._error(param, f"duplicate parameter '{param.lexeme}'")
                params.append(param.lexeme)
                if not self._match(TokenType.COMMA):
                    break
        self._consume(TokenType.RIGHT_PAREN, "expected ')' after parameter list")
        body = self._block_body()
        return tuple(params), body

    def _block_body(self) -> tuple[ast.Stmt, ...]:
        self._consume(TokenType.LEFT_BRACE, "expected '{' before function body")
        statements: list[ast.Stmt] = []
        while not self._check(TokenType.RIGHT_BRACE) and not self._at_end():
            statements.append(self._declaration())
        self._consume(TokenType.RIGHT_BRACE, "expected '}' after function body")
        return tuple(statements)

    def _let_decl(self, *, is_const: bool) -> ast.Stmt:
        keyword = self._previous()
        name = self._consume(TokenType.IDENTIFIER, "expected variable name")
        initializer: ast.Expr | None = None
        if self._match(TokenType.EQUAL):
            initializer = self._expression()
        if is_const and initializer is None:
            raise self._error(name, "a const declaration needs an initializer")
        self._consume(TokenType.SEMICOLON, "expected ';' after declaration")
        return ast.LetStmt(name.lexeme, initializer, is_const, keyword.pos)

    # --------------------------------------------------------------- statements

    def _statement(self) -> ast.Stmt:
        if self._match(TokenType.IF):
            return self._if_statement()
        if self._match(TokenType.WHILE):
            return self._while_statement()
        if self._match(TokenType.FOR):
            return self._for_statement()
        if self._match(TokenType.RETURN):
            return self._return_statement()
        if self._match(TokenType.BREAK):
            keyword = self._previous()
            self._consume(TokenType.SEMICOLON, "expected ';' after 'break'")
            return ast.BreakStmt(keyword.pos)
        if self._match(TokenType.CONTINUE):
            keyword = self._previous()
            self._consume(TokenType.SEMICOLON, "expected ';' after 'continue'")
            return ast.ContinueStmt(keyword.pos)
        if self._check(TokenType.LEFT_BRACE):
            pos = self._peek().pos
            return ast.BlockStmt(self._block_body(), pos)
        return self._expression_statement()

    def _if_statement(self) -> ast.Stmt:
        keyword = self._previous()
        self._consume(TokenType.LEFT_PAREN, "expected '(' after 'if'")
        condition = self._expression()
        self._consume(TokenType.RIGHT_PAREN, "expected ')' after condition")
        then_branch = self._statement()
        else_branch = self._statement() if self._match(TokenType.ELSE) else None
        return ast.IfStmt(condition, then_branch, else_branch, keyword.pos)

    def _while_statement(self) -> ast.Stmt:
        keyword = self._previous()
        self._consume(TokenType.LEFT_PAREN, "expected '(' after 'while'")
        condition = self._expression()
        self._consume(TokenType.RIGHT_PAREN, "expected ')' after condition")
        body = self._statement()
        return ast.WhileStmt(condition, body, keyword.pos)

    def _for_statement(self) -> ast.Stmt:
        keyword = self._previous()
        self._consume(TokenType.LEFT_PAREN, "expected '(' after 'for'")
        if self._match(TokenType.SEMICOLON):
            initializer: ast.Stmt | None = None
        elif self._match(TokenType.LET):
            initializer = self._let_decl(is_const=False)
        elif self._match(TokenType.CONST):
            initializer = self._let_decl(is_const=True)
        else:
            initializer = self._expression_statement()
        condition = None if self._check(TokenType.SEMICOLON) else self._expression()
        self._consume(TokenType.SEMICOLON, "expected ';' after loop condition")
        update = None if self._check(TokenType.RIGHT_PAREN) else self._expression()
        self._consume(TokenType.RIGHT_PAREN, "expected ')' after for clauses")
        body = self._statement()
        return ast.ForStmt(initializer, condition, update, body, keyword.pos)

    def _return_statement(self) -> ast.Stmt:
        keyword = self._previous()
        value = None if self._check(TokenType.SEMICOLON) else self._expression()
        self._consume(TokenType.SEMICOLON, "expected ';' after return value")
        return ast.ReturnStmt(value, keyword.pos)

    def _expression_statement(self) -> ast.Stmt:
        expr = self._expression()
        self._consume(TokenType.SEMICOLON, "expected ';' after expression")
        return ast.ExprStmt(expr, expr.pos)

    # -------------------------------------------------------------- expressions

    def _expression(self) -> ast.Expr:
        return self._assignment()

    def _assignment(self) -> ast.Expr:
        expr = self._binary(1)
        if self._match(TokenType.EQUAL):
            equals = self._previous()
            value = self._assignment()
            if isinstance(expr, ast.Variable):
                return ast.Assign(expr.name, value, equals.pos)
            if isinstance(expr, ast.Index):
                return ast.IndexAssign(expr.target, expr.index, value, equals.pos)
            raise self._error(equals, "invalid assignment target")
        return expr

    def _binary(self, min_precedence: int) -> ast.Expr:
        left = self._unary()
        while True:
            op = self._peek().type
            precedence = _BINARY_PRECEDENCE.get(op)
            if precedence is None or precedence < min_precedence:
                break
            self._advance()
            # '**' is right-associative; everything else is left-associative.
            next_min = precedence if op is TokenType.STAR_STAR else precedence + 1
            right = self._binary(next_min)
            node: ast.Expr
            if op in _LOGICAL:
                node = ast.Logical(left, op, right, left.pos)
            else:
                node = ast.Binary(left, op, right, left.pos)
            left = node
        return left

    def _unary(self) -> ast.Expr:
        if self._match(TokenType.BANG, TokenType.NOT, TokenType.MINUS):
            op = self._previous()
            operand = self._unary()
            return ast.Unary(op.type, operand, op.pos)
        return self._power()

    def _power(self) -> ast.Expr:
        """``**`` binds tighter than unary minus and groups to the right."""
        base = self._postfix()
        if self._match(TokenType.STAR_STAR):
            op = self._previous()
            exponent = self._unary()
            return ast.Binary(base, op.type, exponent, base.pos)
        return base

    def _postfix(self) -> ast.Expr:
        expr = self._primary()
        while True:
            if self._match(TokenType.LEFT_PAREN):
                args: list[ast.Expr] = []
                if not self._check(TokenType.RIGHT_PAREN):
                    while True:
                        args.append(self._expression())
                        if not self._match(TokenType.COMMA):
                            break
                self._consume(TokenType.RIGHT_PAREN, "expected ')' after arguments")
                expr = ast.Call(expr, tuple(args), expr.pos)
            elif self._match(TokenType.LEFT_BRACKET):
                index = self._expression()
                self._consume(TokenType.RIGHT_BRACKET, "expected ']' after index")
                expr = ast.Index(expr, index, expr.pos)
            else:
                return expr

    def _primary(self) -> ast.Expr:
        if self._match(TokenType.NUMBER, TokenType.STRING):
            token = self._previous()
            return ast.Literal(token.literal, token.pos)
        if self._match(TokenType.TRUE):
            return ast.Literal(True, self._previous().pos)
        if self._match(TokenType.FALSE):
            return ast.Literal(False, self._previous().pos)
        if self._match(TokenType.NIL):
            return ast.Literal(None, self._previous().pos)
        if self._match(TokenType.IDENTIFIER):
            token = self._previous()
            return ast.Variable(token.lexeme, token.pos)
        if self._match(TokenType.LEFT_PAREN):
            pos = self._previous().pos
            expr = self._expression()
            self._consume(TokenType.RIGHT_PAREN, "expected ')' after expression")
            return ast.Grouping(expr, pos)
        if self._match(TokenType.LEFT_BRACKET):
            return self._list_literal()
        if self._match(TokenType.LEFT_BRACE):
            return self._map_literal()
        if self._match(TokenType.FN):
            keyword = self._previous()
            params, body = self._function_tail()
            return ast.FunctionExpr(params, body, keyword.pos)
        raise self._error(self._peek(), "expected an expression")

    def _list_literal(self) -> ast.Expr:
        pos = self._previous().pos
        items: list[ast.Expr] = []
        if not self._check(TokenType.RIGHT_BRACKET):
            while True:
                items.append(self._expression())
                if not self._match(TokenType.COMMA):
                    break
                if self._check(TokenType.RIGHT_BRACKET):
                    break
        self._consume(TokenType.RIGHT_BRACKET, "expected ']' after list literal")
        return ast.ListExpr(tuple(items), pos)

    def _map_literal(self) -> ast.Expr:
        pos = self._previous().pos
        pairs: list[tuple[ast.Expr, ast.Expr]] = []
        if not self._check(TokenType.RIGHT_BRACE):
            while True:
                key = self._expression()
                self._consume(TokenType.COLON, "expected ':' between map key and value")
                value = self._expression()
                pairs.append((key, value))
                if not self._match(TokenType.COMMA):
                    break
                if self._check(TokenType.RIGHT_BRACE):
                    break
        self._consume(TokenType.RIGHT_BRACE, "expected '}' after map literal")
        return ast.MapExpr(tuple(pairs), pos)


def parse(source: str) -> tuple[ast.Stmt, ...]:
    """Tokenize and parse ``source`` in one step."""
    from .lexer import tokenize

    return Parser(tokenize(source)).parse()
