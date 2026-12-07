"""Benchmarks used by ``seshat bench``.

Each benchmark is a real Seshat program with a known result. Timings are wall
clock and are measured here rather than hard-coded, and the instruction counts
come from a separate instrumented run so that timed runs pay no counting cost.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .chunk import FunctionProto
from .compiler import compile_program
from .lexer import tokenize
from .parser import Parser
from .vm import VM

FIB = """
fn fib(n) {
  if (n < 2) { return n; }
  return fib(n - 1) + fib(n - 2);
}
print(fib(22));
"""

LOOP_SUM = """
let total = 0;
for (let i = 0; i < 300000; i = i + 1) {
  total = total + i % 7;
}
print(total);
"""

LIST_OPS = """
let items = [];
for (let i = 0; i < 20000; i = i + 1) {
  push(items, i * 2);
}
let total = 0;
for (let i = 0; i < len(items); i = i + 1) {
  total = total + items[i];
}
print(total);
"""

MAP_OPS = """
let counts = {};
let words = ["alpha", "beta", "gamma", "delta"];
for (let i = 0; i < 10000; i = i + 1) {
  let word = words[i % 4];
  if (counts[word] == nil) {
    counts[word] = 0;
  }
  counts[word] = counts[word] + 1;
}
print(counts["alpha"]);
"""

CLOSURES = """
fn make_counter() {
  let count = 0;
  return fn() {
    count = count + 1;
    return count;
  };
}
let counter = make_counter();
let last = 0;
for (let i = 0; i < 50000; i = i + 1) {
  last = counter();
}
print(last);
"""

STRING_BUILD = """
let text = "";
for (let i = 0; i < 2000; i = i + 1) {
  text = text + "x";
}
print(len(text));
"""

SORT_ITEMS = """
let numbers = [];
let seed = 12345;
for (let i = 0; i < 200; i = i + 1) {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  push(numbers, seed % 1000);
}
let sorted = sort(numbers);
print(sorted[0]);
"""


@dataclass(frozen=True, slots=True)
class Benchmark:
    """A named program with its expected output."""

    name: str
    description: str
    source: str
    expected_output: str


BENCHMARKS: tuple[Benchmark, ...] = (
    Benchmark("fib(22)", "recursive function calls, 2^22 leaf calls", FIB, "17711"),
    Benchmark("loop_sum", "300k iterations of arithmetic and modulo", LOOP_SUM, "899997"),
    Benchmark("list_ops", "20k pushes, then 20k indexed reads", LIST_OPS, "399980000"),
    Benchmark("map_ops", "10k map lookups and updates", MAP_OPS, "2500"),
    Benchmark("closures", "50k calls through a closure upvalue", CLOSURES, "50000"),
    Benchmark("string_build", "2k string concatenations", STRING_BUILD, "2000"),
    Benchmark("sort_items", "200 pseudo-random numbers, builtin sort", SORT_ITEMS, "0"),
)


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    """Measured results for one benchmark."""

    name: str
    description: str
    runs: int
    best_ms: float
    mean_ms: float
    instructions: int
    output_ok: bool

    @property
    def mega_instructions_per_second(self) -> float:
        if self.best_ms <= 0:
            return 0.0
        return self.instructions / (self.best_ms / 1000.0) / 1_000_000


def _compile(benchmark: Benchmark) -> FunctionProto:
    return compile_program(Parser(tokenize(benchmark.source)).parse(), name=benchmark.name)


def count_instructions(benchmark: Benchmark) -> int:
    """Run ``benchmark`` once with the instruction counter on."""
    proto = _compile(benchmark)
    vm = VM(write=lambda _line: None)
    vm.counting = True
    vm.interpret(proto)
    return vm.instruction_count


def run_benchmark(benchmark: Benchmark, runs: int = 3) -> BenchmarkResult:
    """Time ``benchmark`` ``runs`` times and check its output."""
    proto = _compile(benchmark)
    output: list[str] = []
    timings: list[float] = []
    for _ in range(max(runs, 1)):
        output.clear()
        vm = VM(write=output.append)
        start = time.perf_counter()
        vm.interpret(proto)
        timings.append((time.perf_counter() - start) * 1000.0)

    instructions = count_instructions(benchmark)
    produced = "\n".join(output)
    return BenchmarkResult(
        name=benchmark.name,
        description=benchmark.description,
        runs=len(timings),
        best_ms=min(timings),
        mean_ms=sum(timings) / len(timings),
        instructions=instructions,
        output_ok=produced == benchmark.expected_output,
    )


def run_benchmarks(
    runs: int = 3,
    selected: Sequence[str] | None = None,
    progress: Callable[[BenchmarkResult], None] | None = None,
) -> list[BenchmarkResult]:
    """Run every benchmark, optionally filtered by name substring."""
    results: list[BenchmarkResult] = []
    for benchmark in BENCHMARKS:
        if selected and not any(token in benchmark.name for token in selected):
            continue
        result = run_benchmark(benchmark, runs=runs)
        results.append(result)
        if progress is not None:
            progress(result)
    return results
