"""Compiler tests: bytecode shape, scope resolution and disassembly output."""

from __future__ import annotations

import pytest

from seshat.chunk import FunctionProto, Op, UpvalueSpec, disassemble
from seshat.compiler import compile_expression, compile_program
from seshat.errors import CompileError
from seshat.lexer import tokenize
from seshat.parser import Parser


def compile_source(source: str) -> FunctionProto:
    return compile_program(Parser(tokenize(source)).parse(), name="test")


def ops_of(proto: FunctionProto) -> list[Op]:
    return [instruction.op for instruction in proto.code]


def test_program_ends_with_nil_and_return() -> None:
    proto = compile_source("let a = 1;")
    assert ops_of(proto)[-2:] == [Op.NIL, Op.RETURN]


def test_global_definition_uses_constant_pool() -> None:
    proto = compile_source("let total = 1 + 2;")
    assert Op.DEFINE_GLOBAL in ops_of(proto)
    assert "total" in proto.constants
    assert 3.0 not in proto.constants


def test_constant_pool_deduplicates_literals() -> None:
    proto = compile_source('print("a", "a", "a");')
    assert proto.constants.count("a") == 1


def test_local_variables_use_slots() -> None:
    proto = compile_source("{ let a = 1; let b = a; }")
    get_local = [i for i in proto.code if i.op is Op.GET_LOCAL]
    assert get_local and get_local[0].operand == 1


def test_block_locals_are_popped() -> None:
    proto = compile_source("{ let a = 1; }")
    assert ops_of(proto).count(Op.POP) >= 1


def test_if_without_else_still_jumps_over_the_pop() -> None:
    proto = compile_source("if (true) { print(1); }")
    jumps = [i for i in proto.code if i.op is Op.JUMP]
    assert len(jumps) == 1


def test_while_loop_emits_backwards_jump() -> None:
    proto = compile_source("while (false) { print(1); }")
    loops = [i for i in proto.code if i.op is Op.LOOP]
    assert len(loops) == 1
    assert loops[0].operand == 0


def test_break_patches_to_after_the_loop() -> None:
    proto = compile_source("while (true) { break; }")
    jumps = [i for i in proto.code if i.op is Op.JUMP]
    assert len(jumps) == 1
    assert jumps[0].operand == len(proto.code) - 2


def test_break_outside_loop_is_rejected() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("break;")
    assert "outside of a loop" in info.value.message


def test_continue_outside_loop_is_rejected() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("continue;")
    assert "outside of a loop" in info.value.message


def test_return_at_top_level_is_rejected() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("return 1;")
    assert "top-level" in info.value.message


def test_assigning_to_const_is_a_compile_error() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("const limit = 1; limit = 2;")
    assert "cannot assign to const 'limit'" in info.value.message


def test_assigning_to_local_const_is_a_compile_error() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("{ const limit = 1; limit = 2; }")
    assert "cannot assign to const 'limit'" in info.value.message


def test_duplicate_local_in_same_scope() -> None:
    with pytest.raises(CompileError) as info:
        compile_source("{ let a = 1; let a = 2; }")
    assert "already declared" in info.value.message


def test_shadowing_in_inner_scope_is_allowed() -> None:
    proto = compile_source("let a = 1; { let a = 2; print(a); } print(a);")
    assert Op.DEFINE_GLOBAL in ops_of(proto)


def test_closure_captures_one_upvalue() -> None:
    proto = compile_source("fn outer() { let x = 1; return fn() { return x; }; }")
    outer = next(c for c in proto.constants if isinstance(c, FunctionProto))
    inner = next(c for c in outer.constants if isinstance(c, FunctionProto))
    assert inner.upvalues == [UpvalueSpec(is_local=True, index=1)]
    assert outer.code and any(i.op is Op.CLOSURE for i in outer.code)


def test_captured_local_closes_with_close_upvalue() -> None:
    proto = compile_source(
        "fn outer() { let f = nil; { let x = 1; f = fn() { return x; }; } return f; }"
    )
    outer = next(c for c in proto.constants if isinstance(c, FunctionProto))
    assert Op.CLOSE_UPVALUE in ops_of(outer)


def test_transitive_upvalue_is_captured_through_the_chain() -> None:
    proto = compile_source(
        "fn a() { let x = 1; fn b() { fn c() { return x; } return c; } return b; }"
    )
    outer = next(c for c in proto.constants if isinstance(c, FunctionProto))
    middle = next(c for c in outer.constants if isinstance(c, FunctionProto))
    inner = next(c for c in middle.constants if isinstance(c, FunctionProto))
    assert inner.upvalues == [UpvalueSpec(is_local=False, index=0)]


def test_disassembly_names_functions_and_lines() -> None:
    text = disassemble(compile_source("fn add(a, b) { return a + b; }\nprint(add(1, 2));"))
    assert "== fn test/0" in text
    assert "== fn add/2" in text
    assert "CLOSURE" in text
    assert "GET_LOCAL" in text
    assert "; line 2" in text


def test_disassembly_shows_jump_targets() -> None:
    text = disassemble(compile_source("while (true) { break; }"))
    assert "JUMP" in text
    assert "-> 00" in text


def test_compile_expression_returns_its_value() -> None:
    proto = compile_expression(Parser(tokenize("1 + 2")).parse_expression())
    assert proto.code[-1].op is Op.RETURN
    assert 1.0 in proto.constants and 2.0 in proto.constants


def test_logical_and_emits_conditional_jump() -> None:
    proto = compile_source("print(1 and 2, 3 or 4);")
    assert Op.JUMP_IF_FALSE in ops_of(proto)
    assert Op.JUMP_IF_TRUE in ops_of(proto)


def test_too_many_locals_is_reported() -> None:
    source = "{" + "".join(f"let v{i} = {i};" for i in range(210)) + "}"
    with pytest.raises(CompileError) as info:
        compile_source(source)
    assert "too many local variables" in info.value.message
