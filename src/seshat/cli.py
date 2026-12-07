"""The ``seshat`` command line interface: run, repl, dis and bench."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from . import __version__
from .benchmarks import BenchmarkResult, run_benchmarks
from .chunk import FunctionProto, disassemble
from .compiler import compile_expression, compile_program
from .errors import ParseError, SeshatError, SeshatRuntimeError, format_diagnostic
from .lexer import tokenize
from .parser import Parser
from .values import format_value
from .vm import VM

EXIT_OK = 0
EXIT_USAGE = 64
EXIT_NOINPUT = 66
EXIT_COMPILE = 65
EXIT_RUNTIME = 70

SOURCE_SUFFIX = ".sht"
PROMPT = "seshat> "
CONTINUATION = "     ..> "


class CliError(Exception):
    """A user-facing command line problem that is not a language error."""


def compile_source(source: str, name: str) -> FunctionProto:
    """Compile source text to a top-level function."""
    return compile_program(Parser(tokenize(source)).parse(), name=name)


def _read_source(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CliError(f"no such file: {path}") from None
    except OSError as error:
        raise CliError(f"cannot read {path}: {error.strerror or error}") from None


def _warn_suffix(path: Path, stderr: TextIO) -> None:
    if path.suffix and path.suffix != SOURCE_SUFFIX:
        print(f"warning: {path.name} does not use the {SOURCE_SUFFIX} extension", file=stderr)


def run_file(path: Path, stdout: TextIO, stderr: TextIO) -> int:
    """Run a source file. Returns a process exit code."""
    try:
        source = _read_source(path)
    except CliError as error:
        print(error, file=stderr)
        return EXIT_NOINPUT
    _warn_suffix(path, stderr)
    try:
        proto = compile_source(source, path.name)
    except SeshatError as error:
        print(format_diagnostic(str(path), source, error), file=stderr)
        return EXIT_COMPILE
    vm = VM(write=lambda line: print(line, file=stdout, flush=True))
    try:
        vm.interpret(proto)
    except SeshatRuntimeError as error:
        print(format_diagnostic(str(path), source, error), file=stderr)
        return EXIT_RUNTIME
    return EXIT_OK


def disassemble_file(path: Path, stdout: TextIO, stderr: TextIO) -> int:
    """Print the bytecode for a source file."""
    try:
        source = _read_source(path)
    except CliError as error:
        print(error, file=stderr)
        return EXIT_NOINPUT
    try:
        proto = compile_source(source, path.name)
    except SeshatError as error:
        print(format_diagnostic(str(path), source, error), file=stderr)
        return EXIT_COMPILE
    print(disassemble(proto), file=stdout)
    return EXIT_OK


def _brace_balance(source: str) -> int:
    """Count unclosed braces, ignoring those inside string literals."""
    depth = 0
    quote: str | None = None
    escaped = False
    for char in source:
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
    return depth


def _execute_repl_input(vm: VM, source: str, stdout: TextIO, stderr: TextIO, name: str) -> None:
    """Run one REPL entry: an expression prints its value, a statement does not."""
    try:
        try:
            expression = Parser(tokenize(source)).parse_expression()
        except ParseError:
            proto = compile_source(source, name)
            vm.interpret(proto)
            return
        result = vm.interpret(compile_expression(expression, name=name))
        if result is not None:
            print(format_value(result), file=stdout, flush=True)
    except SeshatRuntimeError as error:
        print(format_diagnostic(name, source, error), file=stderr)
    except SeshatError as error:
        print(format_diagnostic(name, source, error), file=stderr)


def repl(stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    """A line-oriented read-eval-print loop with multi-line continuation."""
    vm = VM(write=lambda line: print(line, file=stdout, flush=True))
    buffer = ""
    print(f"Seshat {__version__} - type Ctrl-D to exit", file=stdout)
    while True:
        prompt = CONTINUATION if buffer else PROMPT
        print(prompt, end="", file=stdout, flush=True)
        line = stdin.readline()
        if line == "":
            print("", file=stdout)
            break
        buffer += line
        if _brace_balance(buffer) > 0:
            continue
        entry, buffer = buffer, ""
        if entry.strip():
            _execute_repl_input(vm, entry, stdout, stderr, "<repl>")
    return EXIT_OK


def _format_bench_table(results: Sequence[BenchmarkResult]) -> str:
    header = (
        f"{'benchmark':<16}{'runs':>5}{'best ms':>10}{'mean ms':>10}{'instr':>12}{'M instr/s':>11}"
    )
    lines = [header, "-" * len(header)]
    lines.extend(
        f"{result.name:<16}{result.runs:>5}{result.best_ms:>10.2f}{result.mean_ms:>10.2f}"
        f"{result.instructions:>12,}{result.mega_instructions_per_second:>11.2f}"
        for result in results
    )
    return "\n".join(lines)


def run_bench(
    runs: int,
    selected: Sequence[str] | None,
    as_json: bool,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    """Run the benchmark suite."""
    if runs < 1:
        print("bench: --runs must be at least 1", file=stderr)
        return EXIT_USAGE
    results = run_benchmarks(runs=runs, selected=selected)
    if not results:
        print("bench: no benchmark matched", file=stderr)
        return EXIT_USAGE
    failed = [result.name for result in results if not result.output_ok]
    if failed:
        print(f"bench: wrong output from {', '.join(failed)}", file=stderr)
        return EXIT_RUNTIME
    if as_json:
        payload = [
            {
                "name": result.name,
                "description": result.description,
                "runs": result.runs,
                "best_ms": round(result.best_ms, 3),
                "mean_ms": round(result.mean_ms, 3),
                "instructions": result.instructions,
                "mega_instructions_per_second": round(result.mega_instructions_per_second, 3),
            }
            for result in results
        ]
        print(json.dumps(payload, indent=2), file=stdout)
        return EXIT_OK
    print(_format_bench_table(results), file=stdout)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the ``seshat`` command."""
    parser = argparse.ArgumentParser(
        prog="seshat",
        description="Seshat - a small language with a bytecode compiler and stack VM.",
    )
    parser.add_argument("--version", action="version", version=f"seshat {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run a .sht program")
    run_parser.add_argument("path", type=Path, help="program to run")

    subparsers.add_parser("repl", help="start an interactive session")

    dis_parser = subparsers.add_parser("dis", help="disassemble a .sht program")
    dis_parser.add_argument("path", type=Path, help="program to disassemble")

    bench_parser = subparsers.add_parser("bench", help="run the benchmark suite")
    bench_parser.add_argument("--runs", type=int, default=3, help="timed runs per benchmark")
    bench_parser.add_argument(
        "--filter", action="append", default=None, help="only run benchmarks matching this text"
    )
    bench_parser.add_argument("--json", action="store_true", help="emit results as JSON")
    return parser


def main(
    argv: Sequence[str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Entry point. Returns the process exit code."""
    args = build_parser().parse_args(argv)
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr
    match args.command:
        case "run":
            return run_file(args.path, stdout, stderr)
        case "dis":
            return disassemble_file(args.path, stdout, stderr)
        case "repl":
            return repl(stdin, stdout, stderr)
        case "bench":
            return run_bench(args.runs, args.filter, args.json, stdout, stderr)
        case _:  # pragma: no cover - argparse rejects unknown commands
            print(f"unknown command {args.command}", file=stderr)
            return EXIT_USAGE
