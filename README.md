<img src="docs/banner.svg" alt="Seshat: lexer to parser to AST to bytecode to stack VM" width="880">

# Seshat

[![CI](https://github.com/Horus-Hands-h2c/seshat/actions/workflows/ci.yml/badge.svg)](https://github.com/Horus-Hands-h2c/seshat/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-c9a227?labelColor=0f2a1d&style=flat-square)
![Types](https://img.shields.io/badge/mypy-strict-c9a227?labelColor=0f2a1d&style=flat-square)
![Lint](https://img.shields.io/badge/ruff-clean-c9a227?labelColor=0f2a1d&style=flat-square)
![Coverage](https://img.shields.io/badge/coverage-94%25-c9a227?labelColor=0f2a1d&style=flat-square)
![License](https://img.shields.io/badge/license-MIT-c9a227?labelColor=0f2a1d&style=flat-square)

Seshat is a small programming language implemented from scratch in Python. Source
text goes through a **lexer**, a **parser**, an **AST**, a **bytecode compiler** and
a **stack virtual machine**. There is no tree-walking interpreter hiding in the
middle: the compiler emits bytecode, and the VM executes it with call frames,
a constant pool, and real upvalues.

![A Seshat REPL session](docs/repl.png)

## About Horus Hands

Horus Hands (H2C) is an Egyptian heritage project. We document Egyptian history,
architecture and heritage with sources, and we correct common misconceptions
about Egyptian civilization. Facts before fiction.

We build the tools we publish, in the open. Seshat started with one rule: build
the real thing. A heritage project does not need its own programming language,
and that is exactly why this one is honest work rather than a wrapper around
something else. It is a compiler and a virtual machine, written and tested end to
end, small enough to read in an afternoon.

The name is not decoration. Seshat is the ancient Egyptian goddess of writing and
measurement and the keeper of books, described by
[Encyclopaedia Britannica](https://www.britannica.com/topic/Seshat) as "the goddess
of writing and measurement and the ruler of books" and, with Thoth, one of the two
divine scribes. Record-keeping with a standard is the whole idea, which is also why
Seshat programs use the `.sht` extension.

## Quick start

```bash
git clone https://github.com/Horus-Hands-h2c/seshat.git
cd seshat
python -m venv .venv && source .venv/bin/activate
pip install -e .
seshat repl
```

```
Seshat 1.0.0 - type Ctrl-D to exit
seshat> let total = 0;
seshat> for (let i = 1; i <= 100; i = i + 1) { total = total + i; }
seshat> total
5050
seshat> fn twice(f, x) { return f(f(x)); }
seshat> twice(fn(n) { return n * 3; }, 7)
63
seshat> "seshat" + " " + "writes"
seshat writes
```

## A program

```seshat
// examples/tour.sht, abridged
fn make_counter(start) {
  let count = start;
  return fn() {
    count = count + 1;
    return count;
  };
}

fn map(items, f) {
  let out = [];
  for (let i = 0; i < len(items); i = i + 1) { push(out, f(items[i])); }
  return out;
}

let next = make_counter(100);
next();
print("counter:", next());
print("squares:", map(range(1, 6), fn(n) { return n * n; }));
```

```console
$ seshat run examples/tour.sht
counter: 102
squares: [1, 4, 9, 16, 25]
```

The full tour is in [`examples/tour.sht`](examples/tour.sht); run it with
`seshat run examples/tour.sht`.

## What the language has

| Area | Supported |
| --- | --- |
| Values | numbers (IEEE-754 doubles), strings, booleans, `nil`, lists, maps |
| Declarations | `let`, `const` (assignment to a `const` is a compile error) |
| Control flow | `if` / `else if` / `else`, `while`, C-style `for`, `break`, `continue` |
| Functions | `fn` declarations, anonymous `fn` expressions, recursion, first-class functions |
| Closures | capture locals and parameters; captured variables survive their frame |
| Collections | list and map literals, indexing, indexed assignment, `push`, `keys`, `len`, `sort` |
| Operators | `+ - * / % **`, unary `-` and `!` / `not`, comparisons, `==` / `!=`, `and` / `&&`, `or` / `\|\|` |
| Builtins | `print`, `len`, `str`, `num`, `type`, `push`, `keys`, `range`, `clock`, `assert`, `sort`, `abs`, `sqrt` |
| Errors | line and column on every diagnostic, with the source line and a caret, plus a call stack trace for runtime errors |
| Comments | `// line` and `/* block, /* nestable */ */` |

The full grammar and the exact semantics are in
[`docs/language-reference.md`](docs/language-reference.md).

## Command line

| Command | What it does |
| --- | --- |
| `seshat run program.sht` | run a program |
| `seshat repl` | interactive session, with continuation lines for open blocks |
| `seshat dis program.sht` | print the bytecode for every function |
| `seshat bench [--runs N] [--filter TEXT] [--json]` | run the benchmark suite |

Exit codes: `0` success, `64` bad usage, `65` compile error, `66` file not found,
`70` runtime error. That makes `seshat run article.sht` usable as a CI step.

## Bytecode and the disassembler

`seshat dis` is the window into the compiler. This program:

```seshat
fn add(a, b) { return a + b; }
print(add(1, 2));
```

produces:

```text
== fn program.sht/0 (11 instructions, 5 constants) ==
0000  CLOSURE         0 <fn add/2>                     ; line 1
0001  DEFINE_GLOBAL   1 'add'                          ; line 1
0002  GET_GLOBAL      2 'print'                        ; line 2
0003  GET_GLOBAL      1 'add'                          ; line 2
0004  CONST           3 1.0                            ; line 2
0005  CONST           4 2.0                            ; line 2
0006  CALL            2                                ; line 2
0007  CALL            1                                ; line 2
0008  POP                                              ; line 2
0009  NIL                                              ; line 2
0010  RETURN                                           ; line 2

== fn add/2 (6 instructions, 0 constants) ==
0000  GET_LOCAL       slot 1                           ; line 1
0001  GET_LOCAL       slot 2                           ; line 1
0002  ADD                                              ; line 1
0003  RETURN                                           ; line 1
0004  NIL                                              ; line 1
0005  RETURN                                           ; line 1
```

Locals are stack slots, globals are looked up by name in the global table, and
jumps carry absolute instruction targets, which is why the disassembler can print
them directly.

## Architecture

```text
source text
   |
   v
lexer.py      tokens with line/column
   |
   v
parser.py     recursive descent + precedence climbing -> ast.py nodes
   |
   v
compiler.py   scope resolution, constant pool, jump patching -> chunk.py
   |
   v
vm.py         call frames, value stack, upvalues, builtins
```

| Module | Responsibility |
| --- | --- |
| `errors.py` | error types, positions, diagnostic rendering |
| `tokens.py` / `lexer.py` | scanning, keywords, literals, escapes, comments |
| `ast.py` / `parser.py` | syntax tree and the parser that builds it |
| `chunk.py` | opcodes, instructions, function prototypes, the disassembler |
| `compiler.py` | AST to bytecode: locals, upvalues, jumps, `for` loop layout |
| `values.py` | value types, formatting, truthiness, equality |
| `builtins.py` | native functions |
| `vm.py` | the dispatch loop, call frames, closures, runtime errors |
| `cli.py` / `benchmarks.py` | `run`, `repl`, `dis`, `bench` |

Three details worth reading the code for:

- **Variable resolution happens at compile time.** Every reference becomes a local
  slot, an upvalue index or a global name, so the VM never searches a scope chain.
- **Upvalues are open or closed.** While a local is still on the stack, the closure
  points at the slot. When the scope ends (or the frame returns), the value is
  copied into the upvalue, so closures keep working after the frame is gone.
- **`for` loops are compiled, not desugared into `while`.** `continue` jumps to the
  update clause rather than to the condition, which is the behaviour a C-style loop
  should have.

`docs/architecture.md` walks through a call, an upvalue close, and the exact
bytecode layout of each construct.

## Benchmarks

Numbers below were measured on the machine that built this release: AMD EPYC 9655,
Python 3.13.18, Linux, `seshat bench --runs 5`. `best` is the fastest of five runs
of the whole program; `M instr/s` is executed VM instructions divided by that time.
Instruction counts come from a separate instrumented run, so timed runs do not pay
for counting.

| Benchmark | What it exercises | Instructions | Best (ms) | Mean (ms) | M instr/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| `fib(22)` | recursive calls | 687,761 | 238.76 | 241.36 | 2.88 |
| `loop_sum` | 300k iterations of arithmetic | 5,400,015 | 1326.18 | 1332.46 | 4.07 |
| `list_ops` | 20k pushes and 20k reads | 760,026 | 218.29 | 219.65 | 3.48 |
| `map_ops` | 10k map lookups and updates | 330,047 | 84.89 | 87.86 | 3.89 |
| `closures` | 50k calls through an upvalue | 1,100,023 | 330.60 | 339.59 | 3.33 |
| `string_build` | 2k concatenations | 32,017 | 8.04 | 8.31 | 3.98 |
| `sort_items` | 200 numbers, builtin sort | 5,423 | 1.48 | 1.52 | 3.66 |

Run `seshat bench` yourself; your numbers will differ with your CPU and Python
build. The point of the table is the shape: roughly 3 to 4 million VM instructions
per second, with the slowest case being call-heavy recursion, where frame setup
dominates.

## Tests

- 126 conformance programs in `tests/conformance/`, each with its expected output
  (or its expected error) in the file.
- Unit tests for the lexer, parser, compiler, VM, values and CLI.
- 94% line and branch coverage, `ruff` clean, `mypy --strict` clean.
- CI runs lint and types once, the tests on Python 3.11, 3.12 and 3.13, and builds
  the wheel and runs the example from the installed package.

```bash
pytest -q --cov
```

## Limitations

Stated plainly, because a language is defined as much by what it leaves out:

- **Speed.** This is a Python-hosted VM. Roughly 3 to 4 million instructions per
  second is fine for scripting-sized work and slow for anything numeric and large.
  There is no JIT, no constant folding, and no optimiser pass at all.
- **No objects or classes.** Records are maps with string keys. There is no method
  dispatch, no `self`, no inheritance.
- **No exceptions.** Errors stop the program. `assert` is the only guard, and there
  is no `try` / `catch`.
- **No modules.** Every program is one file, compiled as a single unit. There is no
  `import` and no standard library beyond the builtins listed above.
- **One error at a time.** The compiler stops at the first error rather than
  recovering and reporting several.
- **Numbers are doubles only.** No integers, no exact decimal arithmetic, so
  `0.1 + 0.2` is `0.30000000000000004` and integer division needs `%` or care.
- **Strings are not indexable.** There is `len`, `+` and comparison via `==`, but no
  `text[0]` and no slicing.
- **C-style `for` shares one loop variable.** Closures created inside the body all
  see the variable's final value, the way `var` behaves in older JavaScript. Use a
  function call or a fresh local per iteration if you need per-iteration capture.
- **Fixed limits.** 200 locals and 200 upvalues per function, 256 frames deep.
  Exceeding them is a clean error, not a crash.
- **Errors carry positions, not spans.** Diagnostics point at one column with a
  caret rather than underlining a whole expression.

## License

MIT. See [LICENSE](LICENSE).

Built by [Horus Hands (H2C)](https://github.com/Horus-Hands-h2c).
