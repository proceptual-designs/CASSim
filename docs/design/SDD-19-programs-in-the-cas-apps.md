# SDD-19: programs in the CAS apps (Noether, Cauchy and Pascal)

Agreed by Simon, 2026-12-26. Steps 1 to 3 are built (SDD-09 sections 3a and 7), and so is step 4 in the shared code, with no screen of its own yet; the rest is not. Related requirements: FR-PROG-001, FR-PROG-002, FR-PROG-003, FR-PY-001, FR-RUN-010, FR-RUN-011, NFR-SEC-002, NFR-SEC-004.

## What we want

1. Extend the calculator in TI-Basic, pseudocode or Python, whichever suits.
2. In Noether, pseudocode and Python can do at least what TI-Basic can, **algebra included**: `f(t)` with an unknown `t` gives an expression.
3. `getKey()` works in all three.
4. A TI-Basic program can be traced line by line.
5. Cauchy and Pascal get their own calculators' languages the same way (part 5).

"Python" here means the Python the Code view already runs: a subset, translated to pseudocode and run by CASSim's own interpreter. It is not full Python, and `import numpy` will not work.

## Where we are

| | TI-Basic | Pseudocode and Python |
|---|---|---|
| Values | Anything the CAS has | Whole numbers, fractions, decimals, complex numbers, lists, text |
| Unknown name | A symbol | An error, which helps beginners |
| Problem variables | Reads them; programs change them | None |
| Trace | Every step, forwards and backwards (2026-12-26) | The same |
| Output | Appears when the program ends | Appears when the program ends |
| `getKey` | Not built | Not built |

The two interpreters share no code. This note keeps them separate and gives them three things in common: algebraic values, live runs and one trace view.

## Part 1. Algebraic values

Pseudocode and Python get one more kind of value, a **CAS expression**. Arithmetic with one goes to the CAS and gives another; arithmetic without one stays as it is now, just as fast. The interpreter does not import the CAS: Noether hands it one through a small interface, so the Code view on its own works as before.

```python
def tangent(f, x, a):
    return tangentLine(f, x, a)


def turning(f, x):
    return solve(derivative(f, x) == 0, x)
```

`tangent(x^2,x,3)` on a Calculator page would give `6*x-9`, and `turning(x^2-4*x,x)` would give `x=2`. A few calculator names cannot be written in Python (`nDerivative(f(x),x=1)`, `▶Decimal`); each needs a plain spelling.

- **A name with no value** is a symbol on a Noether page, as in TI-Basic, and an error in the standalone Pseudocode & Python app. Since a typing mistake then gives no error, the trace lists the names that never had a value.
- **What code can call:** the calculator's own names in each app. In Noether, `solve`, `factor`, `expand`, `limit`, `exact`, `approx` and the rest of the catalogue.
- **Text as maths:** `cas("solve(x^2=a,x)")` is read by the calculator's own parser, never by Python (NFR-SEC-004).
- **Problem variables:** a function reads them, a program can change them, as in TI-Basic.
- **Tests on symbols:** `if x > 0` with an unknown `x` is an error in all three languages. A graph works out each branch, as it does now for TI-Basic.
- **`√2`** stays exact on a Noether page. In the Code view it is a decimal, as now.

**As built (2026-12-28).** `runtime/pseudocode/algebra.py` has the interface, `Algebra`, and the value, `Expression`; `device/code_algebra.py` is the CAS side, over a Problem's session, in whichever dialect it has. Nothing in the app uses it until step 5.

- A result that is a plain number, text, list or truth value comes back as the interpreter's own, so loops and tests on it need no CAS. The rest stays an `Expression`.
- `sqrt`, `sin` and the like are the calculator's unless given a decimal. The language's own names for them (`log10`, `asin`, `ceil`, `re`) still work.
- A comparison that cannot be settled is the equation or inequality itself, so `solve(x**2 == 4, x)` works, and so does `nDerivative(f, x == 1)`. As the test of an `if` it is an error.
- A list stays a list, so `+` joins two; a list of rows of one length is a matrix to the calculator's commands.
- A function is passed as `f(x)`. A bare `f` is an error that says so, since as a letter its derivative would be 0.
- A plain `i` is a letter, as on the calculator; `ⅈ` is the imaginary unit. `e` is Euler's number unless that setting is off.
- `RunResult.symbols` lists the names used with no value, for the trace to show.
- `cas("…")` takes an expression, with the program's variables in it. It cannot store: changing the Problem's variables comes with step 5.

## Part 2. Live runs, for `getKey`

**The obstacle.** The engine runs in a background worker that hears nothing until the entry it is on has ended, so a key cannot reach a running program.

**The proposal: programs that can pause.** The interpreter hands control back every few hundredths of a second, and whenever it waits. In those gaps the worker takes in keys and sends out what the program has shown.

This gives more than `getKey`:

- `Disp` and `DispAt` show their lines as they happen.
- `Wait 2` really waits.
- `Request` carries on from where it stopped, instead of running the entry again from the start.
- Stop can end a program without restarting the engine. A single long calculation inside one step still needs the restart used now.

**`getKey` itself,** from the Reference Guide: `getKey()` returns at once, with `""` if nothing was pressed, and `getKey(1)` waits. The names are the guide's: `"up"`, `"enter"`, `"esc"`, `"0"`, `"a"`. The on-screen keypad and a computer's keyboard both send them.

**What needs care**

- **Only programs can wait.** A function called from a graph, a cell or the middle of an expression cannot pause, so `getKey` there gives a clear error. Whether the device allows it in a `Func` needs an emulator row.
- **The 100,000-step limit** would stop a game after a few seconds of `getKey()` in a loop. A live program can be stopped by hand, so it needs no limit; functions keep it.
- **Reopening and Cancel.** CASSim rebuilds a Problem by repeating its entries. A program that depended on keys cannot be repeated, so its results are kept instead. That already happens for saved documents and must cover Cancel too.
- **Stopping.** The guide lists `"esc"` as a key a program can read, so On stops a program on the keypad and **Ctrl+C** on a computer, with a Stop button for touch. Ctrl+C still copies when text is selected and no program is running.

**Ways not chosen**

- *Shared memory between the page and the worker:* needs special web headers and rules out hosts that cannot send them (decision 0005).
- *Running again from the start for each key,* as `Request` does now: slower with every key, and any timing is lost.

**The trial (2026-12-26, on Simon's computer): it works.**

- *Speed, desktop Python.* A copy of the TI-Basic runner that can pause before any statement gave the same answers, between 5% faster and 2% slower than the one built (median of 5 runs, so no real difference), on a counting loop, nested loops with `If`, and a loop of algebra. It paused about every 21 ms, 26 ms at most.
- *Keys, Edge with a real worker.* With slices of 20 ms, a key sent to a busy worker was taken in after 10 ms (median) and 20 ms at most, with no loss of speed. With no slices, as now, keys waited until the end.
- *Not measured:* a Chromebook or phone; the two halves together; one long algebra step, which still holds keys up until it ends.

## Part 3. The trace

Built 2026-12-26; how is in SDD-09 section 7.

- TI-Basic records the same kind of step the Code view uses: line, variables changed, a test's result, loop pass, output, value returned.
- It records only when asked, so normal runs and graphs are not slowed.
- The trace table moves from the Pseudocode app to the shared code, so both can use it.
- Values are shown as the CAS writes them, so `√2` and `t^2+1` can be traced.
- With `getKey` or `Request`, stepping back shows what happened; it does not ask again.

## Part 4. Where it appears

- **Program Editor:** a Trace button. Later, each program's language: TI-Basic, Pseudocode or Python.
- **Calculator, graphs, cells:** a function is called by name, whichever language it is in.
- **Marked as CASSim extras:** the trace, algebra in Python, and calling Python from the CAS. The handheld has none of them. One setting turns off the language link, for practice under exam conditions.
- **Unchanged:** opening a document or share link runs nothing (NFR-SEC-002).

**As built (2026-12-28, the engine's side).**

- *How it is stored.* A page of code gives the Problem each of its functions, by name. Where there is more on it than functions and their constants, it is also a program with the page's name. Each is one line of text, `Define f(x)=Python "…"`, so a file, Undo and Cancel need nothing new (`core/code.py`).
- *Who runs it.* The core keeps the function and calls the Problem's `CodeRunner` (`device/code_runner.py`), which loads the interpreter at the first call (`device/code_functions.py`). `device/code_text.py` reads a page without loading the CAS, for the interface.
- *A function* reads the Problem's variables and changes none. *A program* stores its own top-level variables in the Problem, also those it had set before an error. A name the calculator has for a command (`sum`) stays in the program, with a warning.
- *Opening a document runs no code.* Functions in code are asleep until the person presses Enter on an entry, or stores a page. A graph that calls one says so till then, and is drawn after. An entry's answer is kept in the file with it, as a program's is.
- *Limits.* 100,000 loop passes and calls in all, and 100 calls deep.
- *Graphs* work out each way a test on x can go, as for TI-Basic.

**As built (2026-12-28, the pages).**

- *The Program Editor* has a Language in New…, colours the code, and types a language's own blocks and symbols (`device/code_typing.py`). Python's indents are part of the text, so a new line gets its spaces, written when typing pauses: writing at once lost letters typed fast.
- *The trace* is the one TI-Basic has (`device/code_trace.py` fills the same `Recorder`), so one table follows a call from either language into the other. Names that never had a value are listed above it, since a slip in spelling is a letter here and not an error.
- *The setting* is `code` in Document settings, so it is saved with the document. Off, a call of code is an error that says why, and New… greys the two languages. What is stored stays stored.
- *The Python* is the Code view's (`from_python.py`), listed in the wiki's Pseudocode page; `tests/runtime/test_python_subset.py` runs every item of that list. The common functions need no import (Simon, 2026-12-28), so that Python stays as close to pseudocode as it can.
- *Lists* are shared with a function, as in Python, in both languages (Simon, 2026-12-28: to see what users say). The Problem's own lists are not: a function changes nothing there.

**What Translate matches (Simon, 2026-12-30).** Only what VCE programs use.

- `Request` and `Input` are `input_num()`; `RequestStr` and `InputStr` are `input()`. Pseudocode's `input x` does for both, and a note says so where text was asked for.
- Settings, pauses, clearing the screen and colours are left out, with a note.
- `Goto`, `Try`, drawing and a `Switch` that runs on are refused, with the line. The message (`Shell.cannot_translate`) links to the help page and to Reporting a problem. It never sends or copies the program.
- Maths that only the CAS has stays as `cas("…")`.
- `[0] * n` is `seq(0,k,1,n)`, since `*` works on each item of a calculator's list.
- `sort(L)` is `SortA L`, `comb` is `nCr` and `factorial(n)` is `n!`. The other list functions, `uniform` and `choice` are refused.

## Part 5. Cauchy and Pascal

Each app gets its own calculator's language first, then the same extras. From the makers' guides:

| | Noether | Cauchy (ClassPad) | Pascal (HP Prime) |
|---|---|---|---|
| Language | TI-Basic | ClassPad Basic | HP PPL |
| Where | Program Editor page | Program application: a loader and an editor | Program Catalog and editor |
| Blocks | `If … EndIf` | `If … IfEnd`, `While … WhileEnd`, `Do … LpWhile`, `Switch … SwitchEnd` | `BEGIN … END`, `EXPORT` for programs others can call |
| Output | Under the entry | A Program Output window, `Locate`, graphs | Its own screen, pixels too |
| Reading a key | `getKey()` gives a name | `GetKey` puts it in a variable | `GETKEY` gives a number, -1 for none; `ISKEYDOWN` |
| Debugging | None | None seen in the guide | A debugger that steps through a program |
| Python | On its own page | To check | Not in our guide (2014); to check on the emulator |

**Shared by all three:** the statement tree and the code that runs it, pausing, Stop, the trace, and algebraic values in pseudocode and Python. **Each app's own:** how its language is read, its commands, its screens and its words. No app imports another, so the shared parts go in `core/`.

- **ClassPad Basic is a good fit.** Its loops and tests map onto the statements TI-Basic has. New ones: `Switch`, `Do … LpWhile`, `Skip`, folders. Only `⇒` stores in a program. A user function is a single expression.
- **HP PPL is further away.** It keeps the CAS apart from Home: capital-letter variables hold numbers, and algebra goes through the CAS. Its debugger means Pascal's trace follows the device and is not an extra.
- **Ready to use for both** (2026-12-28; `tests/device/test_code_other_calculators.py` runs it with the ClassPad's CAS): `Syntax.code` lets a dialect store pseudocode and Python without TI-Basic (`Syntax.programs`); `code_text.definitions` is told which names are the calculator's; `device/code_typing.py` has the blocks, keys and indents; `device/code_lesson.py` the next key in a lesson; `app/program_view.py` and `app/program_trace_view.py` draw the page and the trace. A device adds its page, menu, wording and its own language, and gives `device/program_text.py` (the colours and brackets) its words as a `Words`.
- **Extending slightly** means the same in each: the trace, pseudocode and Python functions called from the CAS, both marked as CASSim extras.
- **Cauchy has all three languages** (Simon, 2026-12-29): ClassPad Basic, pseudocode and Python, each turned into the others as in part 6. The ClassPad has no Python (check 6, AY1), so pseudocode and Python there are CASSim extras, marked as SDD-15 section 9.7 says.
- **Drawing commands** (`DrawGraph`, `PIXON`) come after text output, if wanted.
- **Not checked:** all of this is from the guides. The ClassPad's rows are CR1 to CR27; HP PPL needs rows of its own.

**As built in Cauchy (2026-12-29), from the user's guide, and put right on 2026-12-30 from the emulator (check 8, rows CR1 to CR31).**

- *The language* is `classpad/dialect/syntax.py` (`ProgramForm`: the blocks) and `basic.py` (the commands), run by the shared runner. A program is stored as `Define name(a,b)=Prgm…EndPrgm`, a wrapper that is CASSim's own and never shown; Main refuses the words, so an entry cannot use them.
- *The application* is `programs.py` (the files, editor and output, no Flet), `program_menus.py` and `ui/program_view.py`. A run is live and always recorded, so that an error opens the editor at its line; Trace shows the same record.
- *As the emulator has it* (`ProgramForm`'s fields): `Return a` sets the program's value and the run goes on, so it is an ending only as the last thing run or with a plain `Return` under it (`programs.final`); a program can be called in an expression; after a `For` the variable is the last value used; a `Set…` stays, so `Result.setup` tells the page (CR25); `Break` leaves loops and `Switch` only; `Prnt 3` and `zz()` are errors as they run; `Local u` with no value is the letter.
- *A program called in an expression* runs as part of its statement, so it cannot ask for a value there in a live run: the statement would be run again from its start with the answer.
- *Refused when saved, with what to write:* `Then` on the `If`'s line, `→` for the store key, and a remark after a statement (the ClassPad refuses the last only as it runs). `=>` is written as `⇒` by Save, since a computer has no key for it.
- *Not checked:* Main goes past a `Pause` by itself (guide p. 93); rows CS1 to CS4, with whether a program can call itself (it is Circular Reference here).
- *Pseudocode and Python* are files too (`File.language`). Such a file stores each of its functions, and its own lines as a program, as a page of Noether's does. A name that another file defines is refused. A key is read by name there and by code in ClassPad Basic.
- *The translator* is `classpad/code_basic.py`: a `Reader` and a `Writer` made from TI-Basic's. Capitals are told apart. A program that returns a value is a function in code. `Switch` is an `if` chain, refused where a case runs on into the next. `Do … LpWhile` is `repeat … until`. A program with arguments that stores variables without `Local` is translated with a note, not refused as TI-Basic's is, since the guide's own examples do it. Setup commands, `ClrText`, `Pause`, `Wait` and `DelVar` are left out with a note. `GetKey` is refused both ways, as is text joined with `+` (`StrJoin`).
- *The setting* is `code`, in CASSim ▸ Settings and saved with the document.

**What a run leaves in Cauchy's document** (review, 2026-12-29). An entry in Main keeps what its program did. A run from the Program Loader, or an entry that failed, has no entry to keep it with, so the document has how those names end: values in `variables`, and functions and deletions (no text) in `made`. They are put back after Main's entries. A Loader run leaves Main's `ans` as it was.

## Part 6. From one language to another

Asked for by Simon, 2026-12-29, as the Pseudocode & Python app has. The Program Editor's **Menu ▸ Language** puts the page in TI-Basic, pseudocode or Python (`device/code_translate.py`).

- **Everything goes through pseudocode.** Python and pseudocode have had each other's translators since M5; `code_from_basic.py` reads a TI-Basic definition into the same program tree, and `code_to_basic.py` writes one from it.
- **What pseudocode has no words for** (`n!`, `∑(…)`, `x^2|x=3`) is given to the calculator as text, `cas("n!")`, and comes back as itself.
- **What is not the same is not left the same:** `log(x)` is `log10(x)`, `round(x)` is to 12 places, `l+{3}` and `L + [3]` are different sums, and TI-Basic takes `P` and `p` for one name. `tests/device/test_code_translate.py` runs each translation beside the program it is from.
- **Sums of lists.** The calculator adds lists item by item and code joins them, so a sum with a known list in it stays the calculator's: `cas("a+{1,1}")`. A list is known by what it is given or how it is used (`l[1]`, `dim(l)`). An argument that nothing shows to be a list is taken for a number, both ways.
- **`Local`.** A program's own lines have no local names in code, so the page says which names now change the Problem's. A program with arguments becomes a function, whose names are its own; one that also stores to the Problem is refused.
- **Refused, with the line:** `Goto`, `Try` and commands such as `DelVar`; and to TI-Basic, a page of more than one function, a function given to a function, or a function that also prints.
- **What the page stored stays stored,** in the language it was in (`ProgramPage.stored_in`), until it is stored again.
- Remarks and comments are kept. A remark after a statement goes on the line above it. A comment after a statement in Python or pseudocode is lost, as in the Pseudocode & Python app.
- The files know nothing of the Nspire but TI-Basic's own words, so ClassPad Basic and HP PPL need a reader and a writer each (part 5).

## Order

| Step | What | Depends on |
|---|---|---|
| 1 | Trace for TI-Basic (built) | Nothing |
| 2 | TI-Basic tutorials, using the trace (built: three) | 1 |
| 3 | Live runs and `getKey` in TI-Basic (built 2026-12-27: SDD-09 section 3a) | Nothing |
| 4 | Algebraic values in pseudocode and Python (built 2026-12-28, in the shared code) | Nothing |
| 5 | Pseudocode and Python programs in a Noether document, called from the CAS (built 2026-12-28) | 4 |
| 6 | `getKey` and `input` in pseudocode and Python programs in Noether (built 2026-12-29: SDD-09 section 3a) | 3, 5 |
| 7 | ClassPad Basic in Cauchy: programs, trace, `GetKey`, then pseudocode and Python (built 2026-12-29 from the guide; rows CR wait) | 1, 3, 5 |
| 8 | HP PPL in Pascal, the same way | Pascal having its CAS and Home screens |

Cauchy and Pascal are to reach what Noether has here: their own language, the trace, code pages and the setting (Simon, 2026-12-28).

Steps 1, 3 and 4 are built in the shared code from the start, so that Cauchy and Pascal need only their own language on top.

## Decided (Simon, 2026-12-26)

1. A name with no value is a symbol in the Nspire app, following TI-Basic, and an error in the standalone Pseudocode & Python app.
2. Code uses the calculator's names inside the Nspire app. Taken to mean each app's own calculator's names in Cauchy and Pascal.
3. Ctrl+C stops a running program.
4. Cauchy and Pascal are in the plan, following what their calculators have and extending it slightly.
5. No `getKey` in the standalone Pseudocode & Python app for now: neither exam pseudocode nor ordinary Python has one.
6. The plan and its order are agreed.
