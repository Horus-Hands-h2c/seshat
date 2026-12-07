# Contributing to Seshat

Thanks for taking the time to look at this. Seshat is a small language with a
strict quality bar: every stage is tested, typed and linted, and CI must be green
before a change lands.

## Setting up

You need Python 3.11 or newer.

```bash
git clone https://github.com/Horus-Hands-h2c/seshat.git
cd seshat
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## The checks CI runs

Run these before you open a pull request. They are the same commands CI uses.

```bash
ruff check .            # lint
ruff format --check .   # formatting
mypy                    # types, strict mode
pytest -q --cov         # tests and coverage (must stay above 85%)
```

## Changing the language

A language change touches several layers, in this order:

1. **`tokens.py` / `lexer.py`** if you need a new token.
2. **`ast.py` / `parser.py`** for the new syntax. Keep error messages specific:
   say what was expected and where.
3. **`compiler.py`** to emit bytecode. Add an opcode in `chunk.py` if needed, and
   make sure the disassembler can print it.
4. **`vm.py`** to execute it. Every failure must raise `SeshatRuntimeError` with a
   position, never a Python exception.
5. **Tests**: a conformance case in `tests/conformance/` that shows the feature
   working, plus a unit test if the change has edge cases.
6. **Docs**: `docs/language-reference.md`, and `CHANGELOG.md` under "Unreleased".

## Conformance cases

A conformance case is one `.sht` file whose expected output lives in a comment
block at the end:

```seshat
print(1 + 1);

// expect:
// 2
```

Error cases use `// expect compile error: <text>` or
`// expect runtime error: <text>`. The runner checks the exit code and that the
message appears in the diagnostic.

## Style

- Type annotations everywhere. `mypy --strict` has no exceptions.
- Comments explain *why*, not *what*. The code should read on its own.
- No placeholder code, no `TODO` left behind, no dead branches.
- Error messages are sentences a user can act on: what happened, and what was
  expected.

## Commit messages

Short imperative subject line ("Fix `break` inside nested blocks"), then a body
explaining the reasoning when the change is not obvious. One logical change per
commit.

## Reporting problems

Open an issue with the program that triggers the problem, the output you got and
the output you expected. If it is a crash, include the full diagnostic.

## Code of conduct

Be direct, be kind, assume good faith. Disagree with the idea, not the person.
