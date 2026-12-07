# Seshat language reference

This is the complete description of Seshat 1.0.0: what the syntax is, what each
construct means, and where the edges are.

## Source files

Seshat programs are UTF-8 text in files ending in `.sht`. The extension is a
convention the CLI warns about but does not enforce, so `seshat run notes.md`
still runs.

Whitespace is insignificant. Comments are `// to end of line` and `/* block,
/* nestable */ comment */`.

## Grammar

```text
program     := declaration* EOF
declaration := fnDecl | letDecl | constDecl | statement

fnDecl      := "fn" IDENT "(" params? ")" block
params      := IDENT ("," IDENT)*
letDecl     := "let" IDENT ("=" expression)? ";"
constDecl   := "const" IDENT "=" expression ";"

statement   := ifStmt | whileStmt | forStmt | returnStmt | breakStmt
             | continueStmt | block | exprStmt
block       := "{" declaration* "}"
exprStmt    := expression ";"
ifStmt      := "if" "(" expression ")" statement ("else" statement)?
whileStmt   := "while" "(" expression ")" statement
forStmt     := "for" "(" (decl | exprStmt | ";") expression? ";" expression? ")" statement
returnStmt  := "return" expression? ";"

expression  := assignment
assignment  := logicOr ("=" assignment)?
logicOr     := logicAnd (("or" | "||") logicAnd)*
logicAnd    := equality (("and" | "&&") equality)*
equality    := comparison (("==" | "!=") comparison)*
comparison  := term (("<" | "<=" | ">" | ">=") term)*
term        := factor (("+" | "-") factor)*
factor      := unary (("*" | "/" | "%") unary)*
unary       := ("-" | "!" | "not") unary | power
power       := postfix ("**" unary)?
postfix     := primary ("(" arguments? ")" | "[" expression "]")*
primary     := NUMBER | STRING | "true" | "false" | "nil" | IDENT
             | "(" expression ")" | list | map | "fn" "(" params? ")" block
list        := "[" (expression ("," expression)* ","?)? "]"
map         := "{" (expression ":" expression ("," expression ":" expression)* ","?)? "}"
```

`**` is right-associative and binds tighter than unary minus, so `-2 ** 2` is
`-4` and `2 ** 3 ** 2` is `512`.

## Values

| Type | Literal | Notes |
| --- | --- | --- |
| number | `1`, `2.5`, `-3` | IEEE-754 double; printed without a trailing `.0` |
| string | `"text"`, `'text'` | escapes: `\n \t \r \0 \\ \" \'` |
| bool | `true`, `false` | |
| nil | `nil` | the absence of a value |
| list | `[1, "a"]` | mutable, ordered, compared by identity |
| map | `{"a": 1}` | mutable, string keys, insertion order preserved, compared by identity |
| function | `fn(a) { ... }` | closures; `type` reports `function` |
| native function | `print` | builtins; `type` reports `native function` |

Printing rules: `print` separates its arguments with a single space and adds a
newline. Strings print unquoted at the top level; inside a list or a map they are
quoted, so `["a"]` and `[a]` cannot be confused. Maps print in insertion order.

## Truthiness

Only `nil` and `false` are false. Everything else is true, including `0` and `""`.
`and` / `&&` and `or` / `||` return one of their operands, not a boolean:

```seshat
print(nil or "fallback");   // fallback
print("a" and "b");         // b
print(false and "never");   // false
```

## Variables

`let` declares a mutable binding, `const` an immutable one. Assigning to a `const`
is a **compile error**, so it is caught before the program runs. `let` without an
initializer binds `nil`.

Bindings are lexically scoped to the enclosing block, and inner blocks may shadow
outer names. Using a name that was never declared is a runtime error, reported with
the position of the use.

## Statements

- `if (cond) stmt else stmt` - `else if` chains are just nested `if`s.
- `while (cond) stmt` - re-evaluates the condition before each iteration.
- `for (init; cond; update) stmt` - `init` may be a declaration or an expression
  statement, and either clause may be omitted (`for (;;)`).
  `continue` jumps to the **update** clause, not to the condition.
- `break` and `continue` apply to the innermost enclosing loop. Using them outside a
  loop is a compile error.
- `return expr;` returns from the enclosing function. `return;` returns `nil`.
  `return` at the top level is a compile error.
- A block `{ ... }` introduces a new scope.

## Functions

```seshat
fn add(a, b) { return a + b; }          // declaration, hoisted into the current scope
let double = fn(n) { return n * 2; };   // expression, assigned like any value
print(add(1, 2), double(4));
```

- Functions are values: they can be stored in variables, lists and maps, passed as
  arguments and returned from other functions.
- Calling with the wrong number of arguments is a runtime error that names the
  function, the expected count and the actual count.
- A function that reaches the end of its body returns `nil`.
- Recursion is supported, including mutual recursion between top-level functions.
- Closures capture the variables they reference. A captured local keeps its value
  after the block or function that declared it returns.

## Collections

```seshat
let items = [1, 2, 3];
push(items, 4);          // mutates and returns the list
items[0] = 10;           // indexed assignment
print(items[1]);         // 2

let record = {"name": "Seshat"};
record["ext"] = ".sht";
print(record["missing"]); // nil
```

- List indices must be whole numbers in `[0, length)`. Anything else is a runtime
  error that reports the index and the length.
- Map keys must be strings. Reading a missing key returns `nil`; writing creates or
  updates the key.
- `keys(map)` returns the keys in insertion order.
- Lists and maps compare by identity with `==`: two separately built lists with the
  same contents are not equal.

## Operators

| Operator | Operands | Result |
| --- | --- | --- |
| `+` | two numbers, or two strings | sum, or concatenation |
| `- * / %` | two numbers | number; `/` and `%` by zero are runtime errors |
| `**` | two numbers | number; a complex result is a runtime error |
| `-` (unary) | number | negation |
| `!`, `not` | any | boolean, the inverse of truthiness |
| `< <= > >=` | two numbers | boolean |
| `==`, `!=` | any | structural for numbers, strings, booleans and nil; identity otherwise |
| `and`, `&&`, `or`, `\|\|` | any | one of the operands, short-circuiting |

Mixing types is an error, not a coercion: `"a" + 1` and `1 < "2"` both stop the
program with a message naming both types.

`%` follows the same rule as Python: the result has the sign of the divisor, so
`-7 % 3` is `2`.

## Builtins

| Function | Arity | Behaviour |
| --- | --- | --- |
| `print(...)` | any | writes values separated by spaces, then a newline |
| `len(x)` | 1 | length of a string, list or map |
| `str(x)` | 1 | the value as text |
| `num(x)` | 1 | a number, or a string parsed as one; fails if it cannot parse |
| `type(x)` | 1 | the type name as a string |
| `push(list, value)` | 2 | appends and returns the list |
| `keys(map)` | 1 | list of keys |
| `range(stop)` / `range(start, stop)` / `range(start, stop, step)` | 1-3 | list of numbers; step 0 is an error |
| `clock()` | 0 | seconds as a number, for timing |
| `assert(cond, message?)` | 1-2 | stops the program when `cond` is false |
| `sort(list)` | 1 | new sorted list of all numbers or all strings |
| `abs(n)` / `sqrt(n)` | 1 | absolute value / square root |

## Errors

Every error prints a header with file, line and column, the offending source line,
and a caret under the column:

```text
program.sht:4:11: parse error: expected ';' after expression (found 'let')
  |
4 | let total = 1 + 2
  |                   ^
```

Runtime errors add a stack trace, innermost frame last:

```text
program.sht:2:10: runtime error: division by zero
  |
2 |   return 10 / n;
  |          ^
stack trace (most recent call last):
  in program.sht at 7:7
  in divide at 2:10
```

Exit codes: `0` success, `64` bad usage, `65` compile error, `66` file not found,
`70` runtime error.

## Limits

| Limit | Value | Reported as |
| --- | --- | --- |
| locals per function | 200 | compile error |
| upvalues per function | 200 | compile error |
| call depth | 256 frames | runtime error (`stack overflow`) |
| parameters per function | 200 | compile error (same local limit) |

## Things that are deliberately not in the language

No classes or objects, no exceptions, no modules or imports, no integer type, no
string indexing or slicing, no `switch`, no destructuring, no generators, no
garbage collector beyond Python's own. See the README's limitations section for the
reasoning behind each omission.
