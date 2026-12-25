# SDD-09: functions and programs (TI-Basic)

Status: the language is built (2026-12-26, FR-PROG-001); the Program Editor page and libraries (FR-PROG-002) are not. Behaviour is from the Reference Guide and has not been checked on the emulator (evidence repository, `simulator-todo.md`, section BT).

## 1. Shape

| Part | Where |
|---|---|
| Reading | `core/parser.py`: `Func…EndFunc` and `Prgm…EndPrgm` after `Define f(x)=` or `f(x):=`, only where the dialect's `Syntax.programs` is on (the Nspire). A new line ends a statement, as `:` does; `©` starts a remark |
| Tree | `core/ast.py`: `Program`, `If`, `For`, `Repeat` (While and Loop), `Try`, `Return`, `Jump` (Exit, Cycle, Stop, Goto, Lbl). `Program.source` keeps the text as typed, so that saving and the variable list keep its lines and remarks |
| Running | `core/programs.py`: `Runner` walks the tree and asks the evaluator for every expression. Python's `exec` and `eval` are not used |
| Showing | `Result.printed`, drawn between the entry and `Done` |

A block that ends early returns a `Left` (which word, with a value or a label), and each block round it passes that on until a loop or the program takes it. The words that end a block (`Then`, `EndIf`, …) are special only inside a program, so `then:=4` is still a variable.

## 2. Variables

A call has an `Activation`: its parameters and its `Local` variables. A read looks there, then in the Problem. A store goes to the call's own variable if it has one of that name; otherwise a program changes the Problem and a function is refused. A `Local` variable has no value until it is given one, and reading it is an error rather than a symbol. `setMode` changes the settings until the call ends.

## 3. Asking the person

The engine runs in a worker and cannot wait in the middle of an entry. So a `Request`, `RequestStr` or `Text` with no answer stops the entry: the session puts back the variables and the random numbers, and the result carries the question (`Result.asks`). The page shows the dialog, then runs the entry again from its start with the answers so far. The entry's answers are saved with the page, so that opening the file asks nothing. Only a Calculator page can ask: a graph or a sheet gives an error.

The cost is that a program with many questions repeats its work. That is not noticeable for the programs a class writes.

## 4. Limits

One entry may run 100,000 statements (`MOST_STEPS`), calls included; Esc ends the engine's worker sooner. `Try` does not catch that limit. Calls nest as other functions' do.

## 5. Differences and gaps

- Two or more things in a `Disp` have a space between them, and are text, not drawn as maths.
- A function with `If` cannot be graphed, differentiated or integrated by the CAS, since its condition is neither true nor false for a symbol. The piecewise template can.
- Not built: the Program Editor page, `LibPub` and `LibPriv`, `DispAt`, `getKey`, `Wait`, `Get`, `Send`, `warnCodes`.
