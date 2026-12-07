"""Conformance suite runner.

Each ``.sht`` file in this directory is a self-contained program. Expected output
lives in a comment block at the end of the file:

    // expect:
    // 1
    // 2

Error cases use ``// expect compile error: <text>`` or ``// expect runtime error:
<text>`` instead, and the test asserts the exit code and that the message
appears in the diagnostic.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from seshat.cli import EXIT_COMPILE, EXIT_OK, EXIT_RUNTIME, main

CONFORMANCE_DIR = Path(__file__).parent / "conformance"
CASES = sorted(CONFORMANCE_DIR.glob("*.sht"))


def parse_expectations(source: str) -> tuple[list[str], str | None, str | None]:
    """Split a case file into expected output and an optional expected error."""
    expected: list[str] = []
    compile_error: str | None = None
    runtime_error: str | None = None
    in_block = False
    for raw in source.splitlines():
        line = raw.strip()
        if line == "// expect:":
            in_block = True
            continue
        if line.startswith("// expect compile error:"):
            compile_error = line.split(":", 1)[1].strip()
            in_block = False
            continue
        if line.startswith("// expect runtime error:"):
            runtime_error = line.split(":", 1)[1].strip()
            in_block = False
            continue
        if in_block:
            if line.startswith("//"):
                text = line[2:]
                expected.append(text[1:] if text.startswith(" ") else text)
            elif line == "":
                continue
            else:
                in_block = False
    return expected, compile_error, runtime_error


def test_suite_is_large_enough() -> None:
    assert len(CASES) >= 80, f"only {len(CASES)} conformance cases"


@pytest.mark.parametrize("path", CASES, ids=[path.stem for path in CASES])
def test_conformance_case(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    expected, compile_error, runtime_error = parse_expectations(source)
    out, err = io.StringIO(), io.StringIO()
    code = main(["run", str(path)], stdout=out, stderr=err)
    if compile_error is not None:
        assert code == EXIT_COMPILE, err.getvalue()
        assert compile_error in err.getvalue(), err.getvalue()
        return
    if runtime_error is not None:
        assert code == EXIT_RUNTIME, err.getvalue()
        assert runtime_error in err.getvalue(), err.getvalue()
        return
    assert code == EXIT_OK, err.getvalue()
    assert out.getvalue().splitlines() == expected
