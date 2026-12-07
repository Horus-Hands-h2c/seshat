# Changelog

All notable changes to Seshat are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-07

The first release. Seshat is a complete small language: source text goes through
a lexer, a parser, an AST, a bytecode compiler and a stack virtual machine.

### Added

- **Language**
  - Values: numbers (IEEE-754 doubles), strings, booleans, `nil`, lists, maps.
  - Declarations: `let` and `const`, with `const` enforced at compile time.
  - Control flow: `if`/`else`, `while`, C-style `for`, `break`, `continue`.
  - Functions: named declarations, anonymous `fn` expressions, recursion,
    first-class functions, closures over locals and parameters, upvalues that
    survive the frame that created them.
  - Operators: `+ - * / % **`, unary `-` and `!`/`not`, comparisons, `==`/`!=`,
    short-circuiting `and`/`&&` and `or`/`||`, with `**` binding tighter than
    unary minus.
  - Indexing and indexed assignment for lists and maps.
  - Line comments and nestable block comments.
- **Compiler and VM**
  - Constant pool per function, deduplicated by value.
  - Call frames with a fixed slot layout, locals as stack slots.
  - Open and closed upvalues, so a closure keeps working after its frame returns.
  - `seshat dis` prints bytecode for every function, with jump targets and the
    source line of each instruction.
  - Runtime errors carry a position and a call stack trace.
  - A 256-frame call depth limit reported as a clean stack overflow error.
- **Tooling**
  - `seshat run`, `seshat repl`, `seshat dis`, `seshat bench`.
  - Exit codes: 0 success, 64 usage, 65 compile error, 66 no input, 70 runtime error.
  - 126 conformance programs plus unit tests for the lexer, parser, compiler,
    VM and CLI (94% line and branch coverage).
  - `ruff` and `mypy --strict` clean, enforced in CI on Python 3.11, 3.12 and 3.13.
- **Documentation**
  - `docs/language-reference.md`, `docs/architecture.md`, and a README with
    measured benchmark numbers.

[1.0.0]: https://github.com/Horus-Hands-h2c/seshat/releases/tag/v1.0.0
