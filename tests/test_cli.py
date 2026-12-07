"""Command line tests: exit codes, REPL, disassembly and the benchmark command."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from seshat import __version__
from seshat.cli import EXIT_COMPILE, EXIT_NOINPUT, EXIT_OK, EXIT_RUNTIME, EXIT_USAGE, main
from seshat.errors import SeshatError, SeshatRuntimeError, SourcePos, TraceFrame, format_diagnostic


def run_cli(argv: list[str], stdin: str = "") -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, stdin=io.StringIO(stdin), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def write(tmp_path: Path, source: str, name: str = "program.sht") -> Path:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return path


def test_run_prints_and_exits_zero(tmp_path: Path) -> None:
    path = write(tmp_path, 'print("hello");')
    code, out, err = run_cli(["run", str(path)])
    assert (code, out, err) == (EXIT_OK, "hello\n", "")


def test_run_missing_file_exits_66(tmp_path: Path) -> None:
    code, _, err = run_cli(["run", str(tmp_path / "nope.sht")])
    assert code == EXIT_NOINPUT
    assert "no such file" in err


def test_run_compile_error_exits_65(tmp_path: Path) -> None:
    path = write(tmp_path, "let x = ;")
    code, _, err = run_cli(["run", str(path)])
    assert code == EXIT_COMPILE
    assert "parse error" in err
    assert "|" in err


def test_run_runtime_error_exits_70(tmp_path: Path) -> None:
    path = write(tmp_path, "fn boom() { return 1 / 0; }\nboom();")
    code, _, err = run_cli(["run", str(path)])
    assert code == EXIT_RUNTIME
    assert "runtime error: division by zero" in err
    assert "stack trace" in err
    assert "in boom" in err


def test_warns_about_a_non_sht_extension(tmp_path: Path) -> None:
    path = write(tmp_path, "print(1);", name="script.txt")
    code, out, err = run_cli(["run", str(path)])
    assert code == EXIT_OK
    assert out == "1\n"
    assert "does not use the .sht extension" in err


def test_dis_prints_bytecode(tmp_path: Path) -> None:
    path = write(tmp_path, "let a = 1;")
    code, out, _ = run_cli(["dis", str(path)])
    assert code == EXIT_OK
    assert "== fn program.sht/0" in out
    assert "DEFINE_GLOBAL" in out


def test_dis_reports_compile_errors(tmp_path: Path) -> None:
    path = write(tmp_path, "break;")
    code, _, err = run_cli(["dis", str(path)])
    assert code == EXIT_COMPILE
    assert "outside of a loop" in err


def test_repl_evaluates_expressions_and_statements() -> None:
    code, out, err = run_cli(["repl"], stdin="1 + 2\nlet x = 5;\nprint(x);\n")
    assert code == EXIT_OK
    assert "3" in out
    assert "5" in out
    assert err == ""


def test_repl_handles_multi_line_input() -> None:
    code, out, _ = run_cli(["repl"], stdin="fn add(a, b) {\n  return a + b;\n}\nadd(2, 3)\n")
    assert code == EXIT_OK
    assert "5" in out


def test_repl_reports_errors_and_keeps_going() -> None:
    code, out, err = run_cli(["repl"], stdin='1 / 0\nprint("still here");\n')
    assert code == EXIT_OK
    assert "division by zero" in err
    assert "still here" in out


def test_repl_suppresses_a_nil_result() -> None:
    code, out, _ = run_cli(["repl"], stdin="nil\n1 + 1\n")
    assert code == EXIT_OK
    assert "nil" not in out
    assert "2" in out


def test_bench_json_output() -> None:
    code, out, _ = run_cli(["bench", "--runs", "1", "--filter", "sort_items", "--json"])
    assert code == EXIT_OK
    payload = json.loads(out)
    assert len(payload) == 1
    assert payload[0]["name"] == "sort_items"
    assert payload[0]["instructions"] > 0
    assert payload[0]["best_ms"] > 0


def test_bench_table_output() -> None:
    code, out, _ = run_cli(["bench", "--runs", "1", "--filter", "string_build"])
    assert code == EXIT_OK
    assert "benchmark" in out
    assert "string_build" in out


def test_bench_rejects_zero_runs() -> None:
    code, _, err = run_cli(["bench", "--runs", "0"])
    assert code == EXIT_USAGE
    assert "at least 1" in err


def test_bench_rejects_unknown_filter() -> None:
    code, _, err = run_cli(["bench", "--filter", "no-such-benchmark"])
    assert code == EXIT_USAGE
    assert "no benchmark matched" in err


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_module_entry_point_is_importable() -> None:
    import seshat.__main__ as entry

    assert entry.main is main  # type: ignore[attr-defined]


def test_diagnostic_without_position() -> None:
    text = format_diagnostic("x.sht", "print(1);", SeshatError("plain problem"))
    assert text == "x.sht: error: plain problem"


def test_diagnostic_points_at_the_column() -> None:
    error = SeshatError("bad", SourcePos(1, 8))
    text = format_diagnostic("x.sht", 'print("ok")', error)
    lines = text.splitlines()
    assert lines[0] == "x.sht:1:8: error: bad"
    assert lines[2] == '1 | print("ok")'
    assert lines[3].endswith("^")
    assert lines[3].index("^") == len("1 | ") + 7


def test_diagnostic_prints_a_stack_trace() -> None:
    error = SeshatRuntimeError(
        "boom",
        SourcePos(2, 3),
        (TraceFrame("main", SourcePos(4, 1)), TraceFrame("f", SourcePos(2, 3))),
    )
    text = format_diagnostic("x.sht", "a\nb", error)
    assert "stack trace (most recent call last):" in text
    assert "in main at 4:1" in text
    assert "in f at 2:3" in text


def test_run_file_fixture_reports_success(run_file: Callable[..., object]) -> None:
    result = run_file("print(2 + 2);")
    assert result.stdout == "4\n"  # type: ignore[attr-defined]
    assert result.exit_code == EXIT_OK  # type: ignore[attr-defined]
