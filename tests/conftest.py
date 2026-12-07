"""Shared test fixtures."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from seshat.cli import compile_source, main
from seshat.vm import VM


@dataclass(frozen=True)
class CliResult:
    """What the command line did with one source file."""

    stdout: str
    stderr: str
    exit_code: int


@dataclass(frozen=True)
class ProgramResult:
    """What an in-process program run produced."""

    output: list[str]
    value: object

    @property
    def text(self) -> str:
        return "\n".join(self.output)


@pytest.fixture
def run_file(tmp_path: Path) -> Callable[..., CliResult]:
    """Write a source file, run it through the CLI and capture the result."""

    def _run(source: str, name: str = "program.sht") -> CliResult:
        path = tmp_path / name
        path.write_text(source, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        code = main(["run", str(path)], stdout=out, stderr=err)
        return CliResult(out.getvalue(), err.getvalue(), code)

    return _run


@pytest.fixture
def run_text() -> Callable[..., ProgramResult]:
    """Compile and run source in-process, capturing printed lines."""

    def _run(source: str) -> ProgramResult:
        proto = compile_source(source, "test")
        output: list[str] = []
        vm = VM(write=output.append)
        value = vm.interpret(proto)
        return ProgramResult(output, value)

    return _run
