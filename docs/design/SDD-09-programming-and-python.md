# SDD-09: functions and programs (TI-Basic)

Status: the language (FR-PROG-001) and the Program Editor page (FR-PROG-002) are built, with a trace (FR-PROG-003; 2026-12-26); libraries are not. Behaviour is from the Reference Guide and has not been checked on the emulator (evidence repository, `simulator-todo.md`, sections BT and BU).

## 1. Shape

| Part | Where |
|---|---|
| Reading | `core/parser.py`: `Func…EndFunc` and `Prgm…EndPrgm` after `Define f(x)=` or `f(x):=`, only where the dialect's `Syntax.programs` is on (the Nspire). A new line ends a statement, as `:` does; `©` starts a remark |
| Tree | `core/ast.py`: `Program`, `If`, `For`, `Repeat` (While and Loop), `Try`, `Return`, `Jump` (Exit, Cycle, Stop, Goto, Lbl). `Program.source` keeps the text as typed, so that saving and the variable list keep its lines and remarks |
| Running | `core/programs.py`: `Runner` walks the tree and asks the evaluator for every expression. Python's `exec` and `eval` are not used |
| Showing | `Result.printed`, drawn between the entry and `Done` |

A block that ends early returns a `Left` (which word, with a value or a label), and each block round it passes that on until a loop or the program takes it. The words that end a block (`Then`, `EndIf`, …) are special only inside a program, so `then:=4` is still a variable.

**Typing one on a Calculator page.** An entry can have several lines (`EntryRules.multiline`). A line's end is a `"\n"` node in the entry's own row, never in a template's box, so the text the engine reads has the new lines the parser already takes. alt+Enter puts one in (`Editor.add_line`), also from inside a template, which it leaves; the keypad's ⏎ does so once the entry has `Func` or `Prgm` in it. `line_span` finds the cursor's line, for Up, Down, Home, End, the selection to either end, and a bracket put in for an unmatched `)`. `math_layout` sets each line by itself, one under another, with a baseline for each. In an entry with one line only (a graph, a cell), pasted lines are joined with `:`.

## 2. Variables

A call has an `Activation`: its parameters and its `Local` variables. A read looks there, then in the Problem. A store goes to the call's own variable if it has one of that name; otherwise a program changes the Problem and a function is refused. A `Local` variable has no value until it is given one, and reading it is an error rather than a symbol. `setMode` changes the settings until the call ends.

## 3. Asking the person

The engine runs in a worker and cannot wait in the middle of an entry. So a `Request`, `RequestStr` or `Text` with no answer stops the entry: the session puts back the variables and the random numbers, and the result carries the question (`Result.asks`). The page shows the dialog, then runs the entry again from its start with the answers so far.

Only an entry of a Calculator page runs a program (`Dialogue.run_program`). A graph, a cell and a Math Box are worked out again unasked, whenever a variable changes, so they can call a function and not a program.

Opening a document runs no program either (NFR-SEC-002). A page's entries are worked out again as before, but one that ran a program is saved with what it left (`Result.ran`, `results.Kept`): the answer, the lines shown, and each variable it changed with its new definition. `Session.reopen` shows the answer and puts the variables back. An entry that calls a program and has nothing kept, as in a file made by hand, says `Not run`; Enter runs it.

The cost is that a program with many questions repeats its work. That is not noticeable for the programs a class writes.

## 4. Limits

One entry may run 100,000 statements (`MOST_STEPS`), calls included; Esc ends the engine's worker sooner. `Try` does not catch that limit. Calls nest as other functions' do.

## 5. Differences and gaps

- Two or more things in a `Disp` have a space between them, and are text, not drawn as maths.
- A function with `If` cannot be differentiated or integrated by the CAS, since its condition is neither true nor false for a symbol. The piecewise template can.
- A graph of one is worked out in pieces (`Session.each_way`): each time a test cannot be decided for the graph's variable, the function is run again for each way it can go, and the answers become one piecewise expression, which the graph draws like any other. A test met again, or its opposite, goes the way already taken. More than 200 runs (a loop whose end depends on the variable) is the undecided-test error. The device works out each point instead; the graph is the same.
- `Wait` checks its time and does not pause, since what a program shows appears when it ends. For the same reason `getKey` is not built: there is nothing on the screen to answer with a key.
- `DispAt` leaves the lines above it empty if nothing has written on them. That is a guess (row BT13).
- Not built: `LibPub` and `LibPriv`, `getKey`, `Get`, `Send`, `warnCodes`.

## 6. The Program Editor page

`devices/nspire/pages/program.py`. The page is a Notes page with one block of text and no Math Boxes, so it has the same text box, cursor and keypad keys (`ui/notes_view.py`), with a line above for the program's name (a `*` while it has changes that are not stored) and what the last check said.

- **New…** asks for a name and a type, and starts the definition. **Open…** lists the Problem's functions and programs and always opens a page of its own, so that nothing written is lost. A definition typed over several lines is shown as typed; one typed on a line is set out with a statement to a line (`listing`).
- **Check syntax & store** (ctrl+B) reads the text in the interface, which puts the cursor where a mistake is without waiting for the engine, and then sends the text to the engine as an entry. The page holds exactly one definition with brackets after its name.
- **Run** (ctrl+R) stores the text if it has changed, then types `name()` on the Problem's first Calculator page. Nothing runs until Enter is pressed there.
- The document saves the text, what was last stored from it, and whether that was still the Problem's definition. What was stored is stored again when the file is opened, before the other pages' entries, which may use it, and once more after them if it was the one in use: an older entry may define the same name.
- **Find…** (ctrl+F) selects the next match after the cursor and goes round to the top; capitals are not told apart. **Go to line…** (ctrl+G) takes a line number, which is how a mistake is named.
- Greyed: Library access, and Import and View, which read a library.

## 7. The trace

A CASSim extra (FR-PROG-003; SDD-19 part 3 has the reasons). An entry is traced only when asked, and is otherwise an ordinary entry.

| Part | Where |
|---|---|
| Recording | `core/tracing.py`: a `Recorder` on the entry's `Dialogue`. The runner says which statement it is at, the evaluator what is stored and shown. Each statement, test, loop pass and call is a `TraceStep`, its values text. A run goes on past 5,000 steps, unrecorded (`Trace.cut`) |
| Which line | A step has its statement's number, counted from the top (`numbered`). The parser keeps where each starts (`ast.Program.places`), so the interface reads the listing it shows and finds the line. The engine sends no positions, which would be those of the entry as typed |
| Stepping | `device/program_trace.py`: `ProgramTrace` holds the call on show and how far it has got. `move` takes `first`, `back`, `step`, `last`, `go:n`, `open:n` and `out`. The program is not run again, so nothing is asked twice |
| Drawing | `ui/trace_view.py`, a layer over the Calculator page, not a dialog, so that a lesson's panel stays in reach. The controls and table are the Code view's, in `cassim/app/trace_view.py` and `trace_grid.py` |

- **Ways in:** Trace… (ctrl+T) in the Calculator's Functions & programs menu and in the Program Editor's Check syntax & store menu. Both ask for the entry, and run it with the action `trace` and `run:<entry>`.
- **An error** is one row, at the statement that made it, in the innermost call.
- **`getKey()`** gives "Not implemented yet" until live runs are built (SDD-19 part 2).
- **Not built:** the Code view's horizontal table (a row to a loop's pass) for TI-Basic; a trace kept with a saved document.
