# Architecture notes

Seshat is five stages in a straight line. This document explains what each stage
owns, and then follows one function call through the machine.

## The pipeline

```text
source text
    |  lexer.py       characters -> tokens (line, column, literal)
    v
tokens
    |  parser.py      tokens -> AST nodes (ast.py)
    v
AST
    |  compiler.py    AST -> bytecode (chunk.py)
    v
function prototypes (code, constants, upvalue specs)
    |  vm.py          stack machine
    v
output
```

Nothing is shared between stages except data structures. The lexer does not know
about the parser, the parser does not emit bytecode, and the compiler does not know
what a frame is. That separation is what makes each layer testable on its own, and
the tests do exactly that: `tests/test_lexer.py` asserts token streams,
`tests/test_compiler.py` asserts bytecode shape, `tests/test_vm.py` asserts runtime
behaviour, and `tests/test_conformance.py` asserts end-to-end output.

## What each module owns

| Module | Owns | Does not know about |
| --- | --- | --- |
| `errors.py` | `SourcePos`, the error hierarchy, diagnostic rendering | any stage |
| `tokens.py` | token types, keywords | syntax |
| `lexer.py` | scanning, escapes, comment nesting | grammar |
| `ast.py` | node shapes | how they are executed |
| `parser.py` | grammar, precedence, parse errors | bytecode |
| `chunk.py` | opcodes, `Instruction`, `FunctionProto`, the disassembler | parsing |
| `compiler.py` | scope resolution, jumps, constant pool | the value stack |
| `values.py` | value semantics: truthiness, equality, formatting | execution |
| `builtins.py` | native functions | the dispatch loop |
| `vm.py` | frames, stack, upvalues, runtime errors | syntax |
| `cli.py` | argument parsing, exit codes, the REPL | internals |

## Instructions

A chunk is a flat `list[Instruction]`, and an instruction is a small frozen
dataclass: opcode, source position, and an integer operand (0 when unused).

```python
@dataclass(frozen=True, slots=True)
class Instruction:
    op: Op
    pos: SourcePos
    operand: int = 0
```

The alternative, packing opcodes and operands into a `bytearray` the way a C
interpreter would, is faster but opaque: the disassembler would have to decode, and
tests could not assert on a readable list. This is a teaching-quality machine, so
readability wins. The cost is one Python object per instruction; the benchmark table
in the README shows what that costs in practice.

Because operands are absolute instruction indices rather than relative offsets,
jump patching is simple: emit the jump with a placeholder, keep its index, and
rewrite the operand once the target is known.

## Constants

Every function has its own constant pool. Numbers and strings are deduplicated by
value (`1` appears once no matter how often it is used), and nested function
prototypes are stored in the enclosing function's pool, so a `CLOSURE` instruction
just names an index.

## Locals, upvalues and globals

Variable resolution happens entirely in the compiler. Each reference becomes one of:

| Reference | Instruction | Meaning |
| --- | --- | --- |
| local slot `i` | `GET_LOCAL i` | `stack[frame.slot_start + i]` |
| upvalue `i` | `GET_UPVALUE i` | `frame.closure.upvalues[i].get()` |
| global name | `GET_GLOBAL k` | `globals[constants[k]]` |

Resolution order is local, then upvalue (walking outwards through enclosing
compilers), then global. When an enclosing compiler finds the name in one of its
locals, it marks that local `captured` so the compiler knows to emit
`CLOSE_UPVALUE` instead of `POP` when the scope ends.

## The value stack and frames

One list holds every value. A frame records where its slots begin:

```text
stack: [ script closure | local 1 | local 2 | ... | callee | arg 1 | arg 2 | ... ]
         ^ frame.slot_start for the script frame   ^ callee slot for the new frame
```

`slot 0` of every frame is the running closure itself, which keeps local indices
equal to stack offsets and gives the disassembler stable slot numbers.

## Following one call

For this program:

```seshat
fn add(a, b) { return a + b; }
print(add(1, 2));
```

1. `CLOSURE` builds a `Closure` from the `add` prototype and pushes it.
2. `DEFINE_GLOBAL` pops it into `globals["add"]`.
3. `GET_GLOBAL print`, `GET_GLOBAL add`, `CONST 1`, `CONST 2` push four values.
4. `CALL 2` finds the callee at `len(stack) - argc - 1`, checks arity, and pushes a
   frame whose `slot_start` is the callee's slot.
5. Inside `add`, `GET_LOCAL 1` and `GET_LOCAL 2` read the arguments straight off the
   stack, `ADD` replaces them with the sum, and `RETURN` pops the result, closes any
   upvalues that belong to the frame, truncates the stack back to `slot_start`, and
   pushes the result.
6. `CALL 1` then calls the native `print` with the result.

## Upvalues: open, then closed

An `Upvalue` starts *open*: it holds a reference to the stack and an index into it.
While it is open, reads and writes go to the stack slot, so a closure and its
enclosing function see the same variable.

When the slot is about to disappear, the upvalue is *closed*: the current value is
copied into the upvalue and the stack reference is dropped. Two things trigger this:

- `CLOSE_UPVALUE` when a captured local goes out of scope,
- `RETURN`, which closes every open upvalue at or above the frame's `slot_start`.

Capturing is deduplicated: two closures over the same slot share one `Upvalue`
object, which is why `[inc, get]` in the tests see each other's writes.

## Control flow

`if` compiles to a conditional jump plus a jump over the else branch. The trailing
`POP` in each path discards the condition value, and the compiler always emits the
jump over the else path, even when there is no `else`. (Skipping that jump is a real
bug that this project hit during development: the then-branch fell through into the
else-path pop and shifted the stack. The conformance case
`flow_if_no_else_keeps_stack` exists to keep it fixed.)

`while` compiles to:

```text
loop_start: <condition>
            JUMP_IF_FALSE exit
            POP
            <body>
            LOOP loop_start
exit:       POP
```

`for` is compiled directly rather than rewritten as a `while`, because `continue`
must jump to the update clause:

```text
<init>
loop_start: <condition>
            JUMP_IF_FALSE exit
            POP
            <body>          (continue jumps to update_start)
update_start: <update>
            LOOP loop_start
exit:       POP
```

`break` and `continue` patch their jump lists when the loop ends, and both emit pops
for any locals that the jump skips past, so the stack stays balanced.

## Errors

Nothing in the VM raises a Python exception for a program-level problem. Every
failure raises `SeshatRuntimeError` with a position; the dispatch loop lets it
propagate, and `interpret` attaches the frame trace before re-raising. The CLI turns
that into a diagnostic. A Python `IndexError` escaping from the VM is therefore a
bug in the compiler, not a user error, and the test suite treats it that way.

## The dispatch loop

`run` binds the stack, its `push`/`pop` methods and the current chunk to Python
locals, and rebinds them whenever execution moves to another frame. Attribute lookups
dominate a loop this tight, so this is where the performance lives: it is worth
roughly a third of the total throughput. Numeric operations are inlined in the loop
rather than hidden behind method calls for the same reason.

Instruction counting is opt-in (`vm.counting = True`). Benchmarks count instructions
in a separate run so the timed runs are not distorted.

## Testing strategy

| Layer | How it is tested |
| --- | --- |
| lexer | token streams, positions, every error branch |
| parser | tree shape, precedence, associativity, error positions |
| compiler | opcode sequences, scope slots, jump targets, compile-time errors |
| VM | semantics, closures, collections, every runtime error path |
| CLI | exit codes, diagnostics, REPL behaviour, benchmark output |
| end to end | 126 conformance programs with expected output in-file |

Coverage is measured with branch coverage and must stay above 85%; the suite
currently sits at 94%.
