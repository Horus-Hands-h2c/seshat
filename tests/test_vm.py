"""Virtual machine tests: semantics, closures, collections and runtime errors."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from seshat.cli import compile_source
from seshat.errors import SeshatRuntimeError
from seshat.values import format_value, is_truthy, type_name, values_equal
from seshat.vm import VM


def test_arithmetic_and_precedence(run_text: Callable[..., object]) -> None:
    result = run_text("print(1 + 2 * 3, (1 + 2) * 3, 2 ** 3 ** 2, 7 % 4, -3);")
    assert result.text == "7 9 512 3 -3"  # type: ignore[attr-defined]


def test_string_concatenation(run_text: Callable[..., object]) -> None:
    result = run_text('print("Horus" + " " + "Hands");')
    assert result.text == "Horus Hands"  # type: ignore[attr-defined]


def test_number_formatting(run_text: Callable[..., object]) -> None:
    result = run_text("print(1, 1.5, 10 / 4, 3.0, 1 / 3);")
    assert result.text == "1 1.5 2.5 3 0.3333333333333333"  # type: ignore[attr-defined]


def test_truthiness_follows_nil_and_false_only(run_text: Callable[..., object]) -> None:
    result = run_text(
        'if (0) { print("zero"); } if (nil) { print("nil"); } else { print("no nil"); } '
        'if ("") { print("empty string"); }'
    )
    assert result.text == "zero\nno nil\nempty string"  # type: ignore[attr-defined]


def test_equality_rules(run_text: Callable[..., object]) -> None:
    result = run_text('print(1 == 1, 1 == "1", nil == nil, nil == false, "a" == "a");')
    assert result.text == "true false true false true"  # type: ignore[attr-defined]


def test_closure_counter_keeps_state(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        fn counter() {
          let n = 0;
          return fn() { n = n + 1; return n; };
        }
        let c = counter();
        print(c(), c(), c());
        """
    )
    assert result.text == "1 2 3"  # type: ignore[attr-defined]


def test_two_closures_share_one_upvalue(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        fn pair() {
          let n = 0;
          let inc = fn() { n = n + 1; return n; };
          let get = fn() { return n; };
          return [inc, get];
        }
        let fns = pair();
        fns[0]();
        fns[0]();
        print(fns[1]());
        """
    )
    assert result.text == "2"  # type: ignore[attr-defined]


def test_recursion(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        fn fib(n) { if (n < 2) { return n; } return fib(n - 1) + fib(n - 2); }
        print(fib(15));
        """
    )
    assert result.text == "610"  # type: ignore[attr-defined]


def test_first_class_functions(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        fn twice(f, x) { return f(f(x)); }
        let add_two = fn(x) { return x + 2; };
        print(twice(add_two, 10));
        """
    )
    assert result.text == "14"  # type: ignore[attr-defined]


def test_list_operations(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let items = [1, 2, 3];
        push(items, 4);
        items[0] = 10;
        print(items, len(items), items[3], type(items));
        """
    )
    assert result.text == "[10, 2, 3, 4] 4 4 list"  # type: ignore[attr-defined]


def test_map_operations(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let m = {"a": 1};
        m["b"] = 2;
        print(m["a"], m["b"], m["missing"], len(m), keys(m));
        """
    )
    assert result.text == '1 2 nil 2 ["a", "b"]'  # type: ignore[attr-defined]


def test_nested_containers_print_with_quoted_strings(run_text: Callable[..., object]) -> None:
    result = run_text('print(["a", ["b"]], {"k": "v"});')
    assert result.text == '["a", ["b"]] {"k": "v"}'  # type: ignore[attr-defined]


def test_while_break_and_continue(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let i = 0;
        let seen = [];
        while (true) {
          i = i + 1;
          if (i > 6) { break; }
          if (i % 2 == 0) { continue; }
          push(seen, i);
        }
        print(seen);
        """
    )
    assert result.text == "[1, 3, 5]"  # type: ignore[attr-defined]


def test_for_continue_runs_the_update_clause(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let total = 0;
        for (let i = 0; i < 10; i = i + 1) {
          if (i % 2 == 0) { continue; }
          total = total + i;
        }
        print(total);
        """
    )
    assert result.text == "25"  # type: ignore[attr-defined]


def test_for_loop_without_clauses_breaks_out(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let n = 0;
        for (;;) { n = n + 1; if (n == 3) { break; } }
        print(n);
        """
    )
    assert result.text == "3"  # type: ignore[attr-defined]


def test_break_inside_nested_block_closes_locals(run_text: Callable[..., object]) -> None:
    result = run_text(
        """
        let captured = nil;
        let i = 0;
        while (i < 5) {
          i = i + 1;
          let inner = i * 10;
          let grab = fn() { return inner; };
          if (i == 2) { captured = grab; break; }
        }
        print(i, captured());
        """
    )
    assert result.text == "2 20"  # type: ignore[attr-defined]


def test_logical_operators_short_circuit(run_text: Callable[..., object]) -> None:
    result = run_text('print(nil or "fallback", "value" and "next", false and "never");')
    assert result.text == "fallback next false"  # type: ignore[attr-defined]


def test_builtin_range_and_sort(run_text: Callable[..., object]) -> None:
    result = run_text("print(range(3), range(1, 4), range(0, 6, 2), sort([3, 1, 2]));")
    assert result.text == "[0, 1, 2] [1, 2, 3] [0, 2, 4] [1, 2, 3]"  # type: ignore[attr-defined]


def test_builtin_conversions_and_type_names(run_text: Callable[..., object]) -> None:
    result = run_text('print(str(12), num("2.5"), type(nil), type(fn() {}), type(print));')
    assert result.text == "12 2.5 nil function native function"  # type: ignore[attr-defined]


def test_assert_passes_and_fails(run_text: Callable[..., object]) -> None:
    assert run_text('assert(1 == 1, "fine"); print("ok");').text == "ok"  # type: ignore[attr-defined]
    with pytest.raises(SeshatRuntimeError) as info:
        run_text('assert(1 == 2, "math is broken");')
    assert "math is broken" in info.value.message


def test_undefined_variable_error() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("print(missing);", "test"))
    assert "undefined variable 'missing'" in info.value.message
    assert info.value.pos is not None


def test_division_by_zero() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("print(1 / 0);", "test"))
    assert info.value.message == "division by zero"


def test_wrong_argument_count() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("fn f(a) { return a; } f(1, 2);", "test"))
    assert "expects 1 argument but got 2" in info.value.message


def test_calling_a_non_function() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("let x = 1; x();", "test"))
    assert "cannot call number" in info.value.message


def test_list_index_out_of_range() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("let a = [1]; print(a[3]);", "test"))
    assert "out of range" in info.value.message


def test_list_index_must_be_a_whole_number() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("let a = [1]; print(a[0.5]);", "test"))
    assert "must be whole" in info.value.message


def test_map_keys_must_be_strings() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("let m = {}; print(m[1]);", "test"))
    assert "map keys must be strings" in info.value.message


def test_type_errors_name_both_operands() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source('print("a" - 1);', "test"))
    assert "cannot apply '-' to string and number" in info.value.message


def test_stack_overflow_is_reported() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(compile_source("fn down(n) { return down(n + 1); } down(0);", "test"))
    assert "stack overflow" in info.value.message
    assert len(info.value.frames) > 10


def test_runtime_error_carries_a_stack_trace() -> None:
    vm = VM(write=lambda _line: None)
    with pytest.raises(SeshatRuntimeError) as info:
        vm.interpret(
            compile_source(
                "fn inner() { return 1 / 0; }\nfn outer() { return inner(); }\nouter();", "test"
            )
        )
    names = [frame.function for frame in info.value.frames]
    assert names[-2:] == ["outer", "inner"]
    assert all(frame.pos is not None for frame in info.value.frames)


def test_vm_can_run_twice_with_persistent_globals() -> None:
    output: list[str] = []
    vm = VM(write=output.append)
    vm.interpret(compile_source("let kept = 41;", "test"))
    vm.interpret(compile_source("print(kept + 1);", "test"))
    assert output == ["42"]


def test_instruction_counting_is_opt_in() -> None:
    proto = compile_source("print(1 + 1);", "test")
    plain = VM(write=lambda _line: None)
    plain.interpret(proto)
    assert plain.instruction_count == 0
    counted = VM(write=lambda _line: None)
    counted.counting = True
    counted.interpret(proto)
    assert counted.instruction_count > 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "nil"), (True, "true"), (False, "false"), (2.0, "2"), ("x", "x")],
)
def test_format_value_scalars(value: object, expected: str) -> None:
    assert format_value(value) == expected  # type: ignore[arg-type]


def test_value_helpers() -> None:
    assert is_truthy(0.0) is True
    assert is_truthy(None) is False
    assert values_equal(True, True) is True
    assert values_equal(True, 1.0) is False
    assert values_equal([1], [1]) is False
    assert type_name([1]) == "list"
    assert type_name({"a": 1.0}) == "map"
