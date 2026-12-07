"""The Seshat bytecode compiler.

The compiler walks the AST and emits bytecode for a stack machine. It resolves
every variable reference at compile time into one of three kinds of access:

* ``local``   - a slot in the current call frame,
* ``upvalue`` - a slot in an enclosing function, captured by a closure,
* ``global``  - a name looked up in the global table at runtime.

Doing the resolution here means the VM never has to search a scope chain.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import ast
from .chunk import FunctionProto, Instruction, Op, UpvalueSpec
from .errors import CompileError, SourcePos
from .tokens import TokenType

MAX_LOCALS = 200
MAX_UPVALUES = 200

_BINARY_OPS: dict[TokenType, Op] = {
    TokenType.PLUS: Op.ADD,
    TokenType.MINUS: Op.SUB,
    TokenType.STAR: Op.MUL,
    TokenType.SLASH: Op.DIV,
    TokenType.PERCENT: Op.MOD,
    TokenType.STAR_STAR: Op.POW,
    TokenType.EQUAL_EQUAL: Op.EQUAL,
    TokenType.GREATER: Op.GREATER,
    TokenType.GREATER_EQUAL: Op.GREATER_EQUAL,
    TokenType.LESS: Op.LESS,
    TokenType.LESS_EQUAL: Op.LESS_EQUAL,
}

_LOGICAL_OPS: dict[TokenType, tuple[Op, bool]] = {
    # operator -> (jump opcode, jump when the left side is true?)
    TokenType.AND: (Op.JUMP_IF_FALSE, False),
    TokenType.AMP_AMP: (Op.JUMP_IF_FALSE, False),
    TokenType.OR: (Op.JUMP_IF_TRUE, True),
    TokenType.PIPE_PIPE: (Op.JUMP_IF_TRUE, True),
}


@dataclass(slots=True)
class Local:
    """A compile-time record of a local variable slot."""

    name: str
    depth: int
    is_const: bool = False
    captured: bool = False


@dataclass(slots=True)
class LoopContext:
    """Bookkeeping for the loop a ``break`` or ``continue`` belongs to."""

    scope_depth: int
    continue_target: int | None = None
    break_jumps: list[int] = field(default_factory=list)
    continue_jumps: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class VariableRef:
    """Where a variable lives, as resolved at compile time."""

    kind: str
    index: int


class Compiler:
    """Compile an AST into a :class:`FunctionProto` tree."""

    def __init__(self, name: str = "main", enclosing: Compiler | None = None) -> None:
        self.enclosing = enclosing
        self.proto = FunctionProto(name=name, arity=0)
        self.locals: list[Local] = [Local(name="", depth=0)]
        self.scope_depth = 0
        self.loops: list[LoopContext] = []
        self._max_slots = 1
        self.global_consts: set[str] = set() if enclosing is None else enclosing.global_consts

    # ---------------------------------------------------------------- entry API

    def compile(self, statements: tuple[ast.Stmt, ...]) -> FunctionProto:
        """Compile a whole program and return its top-level function."""
        for statement in statements:
            self._statement(statement)
        end = self.proto.code[-1].pos if self.proto.code else SourcePos(1, 1)
        self._emit(Op.NIL, None, end)
        self._emit(Op.RETURN, None, end)
        self.proto.slot_count = self._max_slots
        return self.proto

    def compile_expression(self, expr: ast.Expr) -> FunctionProto:
        """Compile a single expression as a program that returns its value."""
        self._expression(expr)
        self._emit(Op.RETURN, None, expr.pos)
        self.proto.slot_count = self._max_slots
        return self.proto

    # ------------------------------------------------------------------ emitting

    def _emit(self, op: Op, operand: int | None, pos: SourcePos) -> int:
        self.proto.code.append(Instruction(op, pos, 0 if operand is None else operand))
        return len(self.proto.code) - 1

    def _patch(self, index: int, target: int | None = None) -> None:
        instruction = self.proto.code[index]
        destination = len(self.proto.code) if target is None else target
        self.proto.code[index] = Instruction(instruction.op, instruction.pos, destination)

    def _here(self) -> int:
        return len(self.proto.code)

    # -------------------------------------------------------------------- scopes

    def _begin_scope(self) -> None:
        self.scope_depth += 1

    def _end_scope(self, pos: SourcePos) -> None:
        self.scope_depth -= 1
        while len(self.locals) > 1 and self.locals[-1].depth > self.scope_depth:
            local = self.locals.pop()
            self._emit(Op.CLOSE_UPVALUE if local.captured else Op.POP, None, pos)

    def _declare_local(self, name: str, is_const: bool, pos: SourcePos) -> int:
        if len(self.locals) >= MAX_LOCALS:
            raise CompileError(f"too many local variables (limit is {MAX_LOCALS})", pos)
        for local in reversed(self.locals):
            if local.depth < self.scope_depth:
                break
            if local.name == name:
                raise CompileError(f"'{name}' is already declared in this scope", pos)
        self.locals.append(Local(name=name, depth=self.scope_depth, is_const=is_const))
        self._max_slots = max(self._max_slots, len(self.locals))
        return len(self.locals) - 1

    # ------------------------------------------------------------------ resolving

    def _resolve_local(self, name: str) -> int | None:
        for index in range(len(self.locals) - 1, -1, -1):
            if self.locals[index].name == name:
                return index
        return None

    def _resolve_upvalue(self, name: str) -> int | None:
        if self.enclosing is None:
            return None
        index = self.enclosing._resolve_local(name)
        if index is not None:
            self.enclosing.locals[index].captured = True
            return self._add_upvalue(UpvalueSpec(is_local=True, index=index))
        index = self.enclosing._resolve_upvalue(name)
        if index is not None:
            return self._add_upvalue(UpvalueSpec(is_local=False, index=index))
        return None

    def _add_upvalue(self, spec: UpvalueSpec) -> int:
        if spec in self.proto.upvalues:
            return self.proto.upvalues.index(spec)
        if len(self.proto.upvalues) >= MAX_UPVALUES:
            raise CompileError(
                f"too many closure variables (limit is {MAX_UPVALUES})", self.proto.pos
            )
        self.proto.upvalues.append(spec)
        return len(self.proto.upvalues) - 1

    def _emit_get(self, name: str, pos: SourcePos) -> None:
        local = self._resolve_local(name)
        if local is not None:
            self._emit(Op.GET_LOCAL, local, pos)
            return
        upvalue = self._resolve_upvalue(name)
        if upvalue is not None:
            self._emit(Op.GET_UPVALUE, upvalue, pos)
            return
        self._emit(Op.GET_GLOBAL, self.proto.add_constant(name), pos)

    def _emit_set(self, name: str, pos: SourcePos) -> None:
        local = self._resolve_local(name)
        if local is not None:
            if self.locals[local].is_const:
                raise CompileError(f"cannot assign to const '{name}'", pos)
            self._emit(Op.SET_LOCAL, local, pos)
            return
        upvalue = self._resolve_upvalue(name)
        if upvalue is not None:
            self._emit(Op.SET_UPVALUE, upvalue, pos)
            return
        if name in self.global_consts:
            raise CompileError(f"cannot assign to const '{name}'", pos)
        self._emit(Op.SET_GLOBAL, self.proto.add_constant(name), pos)

    # ------------------------------------------------------------------ statements

    def _statement(self, statement: ast.Stmt) -> None:
        match statement:
            case ast.ExprStmt():
                self._expression(statement.expression)
                self._emit(Op.POP, None, statement.pos)
            case ast.LetStmt():
                self._let(statement)
            case ast.BlockStmt():
                self._begin_scope()
                for inner in statement.statements:
                    self._statement(inner)
                self._end_scope(statement.pos)
            case ast.IfStmt():
                self._if(statement)
            case ast.WhileStmt():
                self._while(statement)
            case ast.ForStmt():
                self._for(statement)
            case ast.FunctionDecl():
                self._function_decl(statement)
            case ast.ReturnStmt():
                self._return(statement)
            case ast.BreakStmt():
                self._loop_jump(statement.pos, is_break=True)
            case ast.ContinueStmt():
                self._loop_jump(statement.pos, is_break=False)
            case _:
                raise CompileError(
                    f"unsupported statement {type(statement).__name__}", statement.pos
                )

    def _let(self, statement: ast.LetStmt) -> None:
        if statement.initializer is None:
            self._emit(Op.NIL, None, statement.pos)
        else:
            self._expression(statement.initializer)
        if self.scope_depth == 0:
            self._emit(Op.DEFINE_GLOBAL, self.proto.add_constant(statement.name), statement.pos)
            if statement.is_const:
                self.global_consts.add(statement.name)
        else:
            self._declare_local(statement.name, statement.is_const, statement.pos)

    def _if(self, statement: ast.IfStmt) -> None:
        self._expression(statement.condition)
        jump_to_else = self._emit(Op.JUMP_IF_FALSE, None, statement.pos)
        self._emit(Op.POP, None, statement.pos)
        self._statement(statement.then_branch)
        # Always jump over the else path's pop, even when there is no else.
        jump_over_else = self._emit(Op.JUMP, None, statement.pos)
        self._patch(jump_to_else)
        self._emit(Op.POP, None, statement.pos)
        if statement.else_branch is not None:
            self._statement(statement.else_branch)
        self._patch(jump_over_else)

    def _while(self, statement: ast.WhileStmt) -> None:
        loop_start = self._here()
        self._expression(statement.condition)
        exit_jump = self._emit(Op.JUMP_IF_FALSE, None, statement.pos)
        self._emit(Op.POP, None, statement.pos)
        context = LoopContext(scope_depth=self.scope_depth, continue_target=loop_start)
        self.loops.append(context)
        self._statement(statement.body)
        self.loops.pop()
        self._emit(Op.LOOP, loop_start, statement.pos)
        self._patch(exit_jump)
        self._emit(Op.POP, None, statement.pos)
        for index in context.continue_jumps:
            self._patch(index, loop_start)
        for index in context.break_jumps:
            self._patch(index)

    def _for(self, statement: ast.ForStmt) -> None:
        self._begin_scope()
        if statement.initializer is not None:
            self._statement(statement.initializer)
        loop_start = self._here()
        exit_jump: int | None = None
        if statement.condition is not None:
            self._expression(statement.condition)
            exit_jump = self._emit(Op.JUMP_IF_FALSE, None, statement.pos)
            self._emit(Op.POP, None, statement.pos)
        context = LoopContext(scope_depth=self.scope_depth)
        self.loops.append(context)
        self._statement(statement.body)
        self.loops.pop()
        # `continue` resumes at the update clause, not at the condition.
        context.continue_target = self._here()
        for index in context.continue_jumps:
            self._patch(index, context.continue_target)
        if statement.update is not None:
            self._expression(statement.update)
            self._emit(Op.POP, None, statement.pos)
        self._emit(Op.LOOP, loop_start, statement.pos)
        if exit_jump is not None:
            self._patch(exit_jump)
            self._emit(Op.POP, None, statement.pos)
        for index in context.break_jumps:
            self._patch(index)
        self._end_scope(statement.pos)

    def _loop_jump(self, pos: SourcePos, *, is_break: bool) -> None:
        if not self.loops:
            keyword = "break" if is_break else "continue"
            raise CompileError(f"'{keyword}' outside of a loop", pos)
        context = self.loops[-1]
        self._discard_locals(context.scope_depth, pos)
        index = self._emit(Op.JUMP, None, pos)
        if is_break:
            context.break_jumps.append(index)
        else:
            context.continue_jumps.append(index)

    def _discard_locals(self, depth: int, pos: SourcePos) -> None:
        """Emit pops for locals that a jump is about to skip past."""
        for local in reversed(self.locals):
            if local.depth <= depth:
                break
            self._emit(Op.CLOSE_UPVALUE if local.captured else Op.POP, None, pos)

    def _return(self, statement: ast.ReturnStmt) -> None:
        if self.enclosing is None:
            raise CompileError("cannot return from top-level code", statement.pos)
        if statement.value is None:
            self._emit(Op.NIL, None, statement.pos)
        else:
            self._expression(statement.value)
        self._emit(Op.RETURN, None, statement.pos)

    def _function_decl(self, statement: ast.FunctionDecl) -> None:
        proto = self._compile_function(
            statement.name, statement.params, statement.body, statement.pos
        )
        if self.scope_depth == 0:
            self._emit(Op.CLOSURE, self.proto.add_constant(proto), statement.pos)
            self._emit(Op.DEFINE_GLOBAL, self.proto.add_constant(statement.name), statement.pos)
            return
        # Declare before emitting the closure so the function can call itself.
        self._declare_local(statement.name, False, statement.pos)
        self._emit(Op.CLOSURE, self.proto.add_constant(proto), statement.pos)

    def _compile_function(
        self,
        name: str,
        params: tuple[str, ...],
        body: tuple[ast.Stmt, ...],
        pos: SourcePos,
    ) -> FunctionProto:
        compiler = Compiler(name, enclosing=self)
        compiler.proto.arity = len(params)
        compiler.proto.params = list(params)
        compiler.proto.pos = pos
        compiler.scope_depth = 1
        for param in params:
            compiler._declare_local(param, False, pos)
        for statement in body:
            compiler._statement(statement)
        compiler._emit(Op.NIL, None, pos)
        compiler._emit(Op.RETURN, None, pos)
        compiler.proto.slot_count = compiler._max_slots
        return compiler.proto

    # ----------------------------------------------------------------- expressions

    def _expression(self, expr: ast.Expr) -> None:
        match expr:
            case ast.Literal():
                self._literal(expr)
            case ast.ListExpr():
                for item in expr.items:
                    self._expression(item)
                self._emit(Op.BUILD_LIST, len(expr.items), expr.pos)
            case ast.MapExpr():
                for key, value in expr.pairs:
                    self._expression(key)
                    self._expression(value)
                self._emit(Op.BUILD_MAP, len(expr.pairs), expr.pos)
            case ast.Grouping():
                self._expression(expr.expression)
            case ast.Unary():
                self._unary(expr)
            case ast.Binary():
                self._binary(expr)
            case ast.Logical():
                self._logical(expr)
            case ast.Variable():
                self._emit_get(expr.name, expr.pos)
            case ast.Assign():
                self._expression(expr.value)
                self._emit_set(expr.name, expr.pos)
            case ast.Call():
                self._expression(expr.callee)
                for argument in expr.arguments:
                    self._expression(argument)
                self._emit(Op.CALL, len(expr.arguments), expr.pos)
            case ast.Index():
                self._expression(expr.target)
                self._expression(expr.index)
                self._emit(Op.INDEX_GET, None, expr.pos)
            case ast.IndexAssign():
                self._expression(expr.target)
                self._expression(expr.index)
                self._expression(expr.value)
                self._emit(Op.INDEX_SET, None, expr.pos)
            case ast.FunctionExpr():
                name = expr.name or "anonymous"
                proto = self._compile_function(name, expr.params, expr.body, expr.pos)
                self._emit(Op.CLOSURE, self.proto.add_constant(proto), expr.pos)
            case _:
                raise CompileError(f"unsupported expression {type(expr).__name__}", expr.pos)

    def _literal(self, expr: ast.Literal) -> None:
        value = expr.value
        if value is None:
            self._emit(Op.NIL, None, expr.pos)
        elif value is True:
            self._emit(Op.TRUE, None, expr.pos)
        elif value is False:
            self._emit(Op.FALSE, None, expr.pos)
        else:
            self._emit(Op.CONST, self.proto.add_constant(value), expr.pos)

    def _unary(self, expr: ast.Unary) -> None:
        self._expression(expr.operand)
        if expr.op is TokenType.MINUS:
            self._emit(Op.NEG, None, expr.pos)
        else:
            self._emit(Op.NOT, None, expr.pos)

    def _binary(self, expr: ast.Binary) -> None:
        self._expression(expr.left)
        self._expression(expr.right)
        if expr.op is TokenType.BANG_EQUAL:
            self._emit(Op.EQUAL, None, expr.pos)
            self._emit(Op.NOT, None, expr.pos)
            return
        op = _BINARY_OPS.get(expr.op)
        if op is None:
            raise CompileError(f"unsupported operator {expr.op.name}", expr.pos)
        self._emit(op, None, expr.pos)

    def _logical(self, expr: ast.Logical) -> None:
        self._expression(expr.left)
        jump_op, _ = _LOGICAL_OPS[expr.op]
        jump = self._emit(jump_op, None, expr.pos)
        self._emit(Op.POP, None, expr.pos)
        self._expression(expr.right)
        self._patch(jump)


def compile_program(statements: tuple[ast.Stmt, ...], name: str = "main") -> FunctionProto:
    """Compile a parsed program to bytecode."""
    return Compiler(name).compile(statements)


def compile_expression(expr: ast.Expr, name: str = "<repl>") -> FunctionProto:
    """Compile a single expression to bytecode that returns its value."""
    return Compiler(name).compile_expression(expr)
