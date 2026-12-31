# SDD-09: functions and programs (TI-Basic)

Status: the language (FR-PROG-001) and the Program Editor page (FR-PROG-002) are built, with a trace (FR-PROG-003; 2026-12-26); libraries are not. Behaviour is from the Reference Guide and has not been checked on the emulator (evidence repository, `simulator-todo.md`, sections BT and BU).

## 1. Shape

| Part | Where |
|---|---|
| Reading | `core/parser.py`: `Func…EndFunc` and `Prgm…EndPrgm` after `Define f(x)=` (`f(x):=` is refused in an entry, as on the device, but still read from a file: `Session.eval`), only where the dialect's `Syntax.programs` is on (the Nspire). A new line ends a statement, as `:` does; `©` starts a remark |
| Tree | `core/ast.py`: `Program`, `If`, `For`, `Repeat` (While and Loop), `Try`, `Return`, `Jump` (Exit, Cycle, Stop, Goto, Lbl). `Program.source` keeps the text as typed, so that saving and the variable list keep its lines and remarks |
| Running | `core/programs.py`: `Runner` walks the tree and asks the evaluator for every expression. Python's `exec` and `eval` are not used |
| Showing | `Result.printed`, drawn between the entry and `Done` |

A block that ends early returns a `Left` (which word, with a value or a label), and each block round it passes that on until a loop or the program takes it. The words that end a block (`Then`, `EndIf`, …) are special only inside a program, so `then:=4` is still a variable.

**Typing one on a Calculator page.** An entry can have several lines (`EntryRules.multiline`). A line's end is a `"\n"` node in the entry's own row, never in a template's box, so the text the engine reads has the new lines the parser already takes. alt+Enter puts one in (`Editor.add_line`), also from inside a template, which it leaves; the keypad's ⏎ does so once the entry has `Func` or `Prgm` in it. `line_span` finds the cursor's line, for Up, Down, Home, End, the selection to either end, and a bracket put in for an unmatched `)`. `math_layout` sets each line by itself, one under another, with a baseline for each. In an entry with one line only (a graph, a cell), pasted lines are joined with `:`.

## 2. Variables

A call has an `Activation`: its parameters and its `Local` variables. A read looks there, then in the Problem. A store goes to the call's own variable if it has one of that name; otherwise a program changes the Problem and a function is refused. A `Local` variable has no value until it is given one, and reading it is an error rather than a symbol. `setMode` changes the settings until the call ends.

## 3. Asking the person

An entry from a Calculator page is run live where there is an engine to run it (section 3a), and then waits for its answer. The rest of this section is any other run, such as the desktop version's, which cannot wait in the middle of an entry. There a `Request`, `RequestStr` or `Text` with no answer stops the entry: the session puts back the variables and the random numbers, and the result carries the question (`Result.asks`). The page shows the dialog, then runs the entry again from its start with the answers so far.

Only an entry of a Calculator page runs a program (`Dialogue.run_program`). A graph, a cell and a Math Box are worked out again unasked, whenever a variable changes, so they can call a function and not a program.

Opening a document runs no program either (NFR-SEC-002). A page's entries are worked out again as before, but one that ran a program is saved with what it left (`Result.ran`, `results.Kept`): the answer, the lines shown, and each variable it changed with its new definition. `Session.reopen` shows the answer and puts the variables back. An entry that calls a program and has nothing kept, as in a file made by hand, says `Not run`; Enter runs it.

The cost is that a program with many questions repeats its work. That is not noticeable for the programs a class writes.

## 3a. Live runs

SDD-19 part 2 has the reasons (FR-PROG-004).

| Part | Where |
|---|---|
| Pausing | `core/live.py`. The session, the evaluator's lines and the runner are generators (`Steps`). In a live run they yield a `Pause` every 20 ms and whenever the program waits; in any other run they never do, and `finished` gives the answer |
| Waiting | A statement, or a test, that needs a key or an answer that has not come is dropped (`Needs`) and run again when it comes (`Dialogue.worked`). A statement changes nothing before its values are worked out, so it may ask anywhere in it, a function it calls included. The keys it took, the random numbers and the trace go back first |
| Slices | `device/live.py`: `LiveRun.advance` runs one slice and says what is new (at most ten times a second while the program runs on) and how long to rest. `app/worker_script.py` drives it in the browser, `LocalEngine.live` in tests and with `CASSIM_ENGINE=remote` |
| Keys | `devices/nspire/program_keys.py` names them. A program with `getKey` in it has every key from its start; any other leaves them to wait for the end, as a long calculation does |
| Stopping | `Runner.stop` sends a Stop, heard at the next pause: the error is `Break`, which `Try` does not catch. If nothing is heard in 0.8 s, one long step is running, and the engine is replaced as before |
| Rebuilding | A live program is not run again after a Cancel: the journal keeps what it left, as a saved document does (`Result.ran`) |
| Pseudocode and Python | The interpreter's statements are generators too (`runtime/pseudocode/talk.py`), one path for watched and other runs. `device/code_talk.py` joins them to the entry's `Dialogue`. A call of one of the program's functions that is a whole statement, or all that is stored or returned, runs a statement at a time and so can wait; one in the middle of a calculation cannot be gone back into, and doing it again would print twice, so a wait there is an error that says what to write. Cancel in an `input` ends the program, since a name with no value would be a letter |

- A function that loops on `getKey()` is part of one statement, so it is stopped by its 100,000 statements and hears no key meanwhile. In a program the same loop works.
- `getKey(1)` twice in one statement after a `getKey()` in it that found nothing: the first may find a key when the statement is run again.

## 4. Limits

One entry may run 100,000 statements (`MOST_STEPS`), calls included. A live program has no limit, since it can be stopped; each statement of it does, for the functions it calls. `Try` does not catch that limit. Calls nest as other functions' do.

## 5. Differences and gaps

- Two or more things in a `Disp` have a space between them, and are text, not drawn as maths.
- A function with `If` cannot be differentiated or integrated by the CAS, since its condition is neither true nor false for a symbol. The piecewise template can.
- A graph of one is worked out in pieces (`Session.each_way`): each time a test cannot be decided for the graph's variable, the function is run again for each way it can go, and the answers become one piecewise expression, which the graph draws like any other. A test met again, or its opposite, goes the way already taken. More than 200 runs, or 12 tests on one way, means a loop whose end depends on the variable.
- A graph of a function with such a loop is drawn from its values (`GraphPointsOp`, `graph/sampled.py`; Simon, 2026-12-29), worked out in the engine across the window, whole numbers among them, and closer together at bends and jumps. A slow function gets 2 seconds for a window, coarse values first. Trace and the table ask for the exact value at an x they do not have. Analyze graph needs a formula and says so. The device works out every graph by points. For parametric, polar and other graphs a loop that depends on the variable is still an error.
- `DispAt` leaves the lines above it empty if nothing has written on them. That is a guess (row BT13).
- Not built: `LibPub` and `LibPriv`, `Get`, `Send`, `warnCodes`.

## 6. The Program Editor page

`devices/nspire/pages/program.py`. The page is a Notes page with one block of text and no Math Boxes, so it has the same text box, cursor and keypad keys (`cassim/app/program_view.py`), with a line above for the program's name (a `*` while it has changes that are not stored) and what the last check said.

- **New…** asks for a name and a type, and starts the definition. **Open…** lists the Problem's functions and programs and always opens a page of its own, so that nothing written is lost. A definition typed over several lines is shown as typed; one typed on a line is set out with a statement to a line (`listing`).
- **Check syntax & store** (ctrl+B) reads the text in the interface, which puts the cursor where a mistake is without waiting for the engine, and then sends the text to the engine as an entry. The page holds exactly one definition with brackets after its name.
- **Run** (ctrl+R) stores the text if it has changed, then types `name()` on the Problem's first Calculator page. Nothing runs until Enter is pressed there.
- The document saves the text, what was last stored from it, and whether that was still the Problem's definition. What was stored is stored again when the file is opened, before the other pages' entries, which may use it, and once more after them if it was the one in use: an older entry may define the same name.
- **Find…** (ctrl+F) selects the next match after the cursor and goes round to the top; capitals are not told apart. **Go to line…** (ctrl+G) takes a line number, which is how a mistake is named.
- Greyed: Library access, and Import and View, which read a library.
- A page can be in pseudocode or Python instead: SDD-19 part 4.

## 7. The trace

A CASSim extra (FR-PROG-003; SDD-19 part 3 has the reasons). An entry is traced only when asked, and is otherwise an ordinary entry.

| Part | Where |
|---|---|
| Recording | `core/tracing.py`: a `Recorder` on the entry's `Dialogue`. The runner says which statement it is at, the evaluator what is stored and shown. Each statement, test, loop pass and call is a `TraceStep`, its values text. A run goes on past 5,000 steps, unrecorded (`Trace.cut`) |
| Which line | A step has its statement's number, counted from the top (`numbered`). The parser keeps where each starts (`ast.Program.places`), so the interface reads the listing it shows and finds the line. The engine sends no positions, which would be those of the entry as typed |
| Stepping | `device/program_trace.py`: `ProgramTrace` holds the call on show and how far it has got. `move` takes `first`, `back`, `step`, `last`, `go:n`, `open:n` and `out`. The program is not run again, so nothing is asked twice |
| Drawing | `cassim/app/program_trace_view.py`, in place of the screen and the keypad (`App._arrange_trace`; Simon, 2026-12-29): the trace has its own buttons, and needs the room. The listing and the table are laid out as in the Code view's window for a call, by the same `cassim/app/two_parts.py`: side by side, or stacked in under 624 px. The controls and table are the Code view's too, in `trace_view.py` and `trace_grid.py`. A lesson keeps its place beside it or over it, and a menu or dialog opened from the keyboard has the screen back until it closes |

- **Ways in:** Trace… (ctrl+T) in the Calculator's Functions & programs menu and in the Program Editor's Check syntax & store menu. Both ask for the entry, and run it with the action `trace` and `run:<entry>`.
- **An error** is one row, at the statement that made it, in the innermost call.
- **The end:** a TI-Basic run that leaves by no `Return` or `Stop` has a last row on its `EndPrgm` or `EndFunc` (Simon, 2026-12-29). Pseudocode and Python have none.
- **Not built:** the Code view's horizontal table (a row to a loop's pass) for TI-Basic; a trace kept with a saved document.

## 8. Brackets and colour

CASSim extras (Simon, 2026-12-26): coloured words, and brackets to the left of each block, nested ones side by side. Brackets and not indents, because a statement can hold 2D maths, and because the text then stays as it was typed, with no spaces to put in and keep right.

`device/program_text.py` reads a program's text a word at a time and never parses it, so half-typed text is shown too. `coloured` cuts a line into runs by kind; `blocks` finds each block's lines, one still being typed going on to the last line; `brackets` gives each line its parts of them. `Func` and `Prgm` have none: they are the whole definition. An `If` with no `Then` is one statement and has none either.

- **Calculator entries,** being typed and in the history: `math_layout` draws the brackets as tall as the lines are, fractions and all. The words are in colour, those inside a template too; numbers and signs are left as maths.
- **Program Editor and the trace's listing:** `ProgramLines` (`app/code_text.py`), a control for each line, so that brackets go on past a line that wraps, and a line that has not changed is not sent again.
- **The editor's box** is under those lines, in the same font, padding and width. Its own text is dim and not clear, so that a letter shows at once and its colour a moment later on a slow computer. The box has the standard visual density: a computer's browser would otherwise draw it 4 px higher than a phone's.
- **Python and pseudocode** have the same brackets (Simon, 2026-12-29), found by how far in the lines are (`indented_blocks`); an `else` and an `end if` at the depth of the first line belong to its block.
- **Typing in the browser's box** (2026-12-29). A letter draws the Program Editor's page alone (`ProgramView.refresh_typed`), not the whole app. The spaces for a new line of code go in when typing pauses, and the cursor is sent `CARET_DELAY` after the text, as in the Code view (`caret_after_text`, shared by both). The step is 2 spaces, or 4 (Menu ▸ Indent, kept with the app's settings).
- **Typing with the device's keys** (Pixel 6, 2026-12-31). The page scrolls to the cursor's line (`app/follow.py`, shared with Cauchy's Statistics; with a keyboard the browser's box does so itself). ⏎ starts a line as **enter** does, **ctrl** then **a** selects the program, and in pseudocode and Python **del** in the spaces at a line's start goes out by one step of the indent.
- **Tried and taken out:** indenting while a keyboard types in the box. Given new text, a browser puts the cursor at its end until told otherwise, and letters typed in that moment landed after `EndPrgm`.
- **Kinds:** what steers a program (`If`, `For`, `Return`) is a keyword; what makes one (`Define`, `Func`, `Local`) a definition; the calculator's own commands and functions (`Disp`, `solve(`) are functions; `and`, `or` and `not` are operators. One's own functions are plain, so a misspelt built-in name shows.
- The colours are the theme's `code_*`, or the other theme's where the calculator's screen would make one hard to read.
