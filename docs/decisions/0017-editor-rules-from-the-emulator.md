# 0017. Editor rules confirmed or corrected by the emulator

Date: 2026-11-06. Status: accepted. Source: `docs/testing/emulator-editor-results.md` (Cowork run, OS 6.0.3.374), plus Simon's own check of `1/3` and `1/3x`.

## What the emulator does
- A typed `/` (or the ÷ key) stays **linear** while editing. `1/3` is stacked only after Return, in the history. `1/3x` is read as (1/3)·x and gives `x/3`; the engine already does this.
- A stacked fraction in the entry line comes only from the **fraction template** in the palette. It takes the term before the cursor as its numerator (digits, decimals, letters, function calls, powers, roots, finished fractions, and whole products such as `2*3`), stops at `+` and `-`, and puts the cursor in the denominator. On an empty line it leaves an empty numerator box.
- A bracketed plain sum loses its brackets as a numerator (`(a+b)/2`); a bracketed power keeps them (`(a+b)²/c`).
- Backspace just after a template highlights it; a second press deletes it. Backspace at the start of the first slot (numerator, exponent, radicand) highlights the whole template; at the start of the denominator it dissolves the fraction and keeps its contents.
- Right leaves the slot it is in, including a numerator. Tab visits slots in order, then leaves. Down goes from numerator to denominator.
- The fraction template also has a shortcut: **ctrl+/** on a computer keyboard and **ctrl+÷** on the handheld keypad (confirmed by Simon, 2026-11-06; not yet run through the emulator). Plain `/` and ÷ stay linear.
- An operator typed first on an empty line (`/ ^ * + -`) inserts `Ans`.
- Up on an **empty** entry line selects the last result, then the last entry; Return copies it into the line. This belongs to the document/history layer, not the editor (M2c).
- `^` and `√` build templates while typing and stay open until Right (confirmed).
- Brackets (emulator run 9, R9-D2; followed from 2026-12-11): a typed `(` comes with its `)` at once, the cursor between them. A typed `)` steps over a `)` just after the cursor when the line balances, unless that `)` was typed too (`Editor.step_over_closers`; Left in `(abc)`, then `)` gives `((abc))`). A `)` with no `(` to close puts a `(` at the start of the line, so `abc)` shows `(abc)`. On the emulator, backspace (del) on either bracket of a pair made by typing deletes both (run 10, R10-B5); CASSim departs from that (Simon, 2026-12-16): backspace deletes only the bracket before the cursor, so `f(x+1)` with the cursor after the `)` becomes `f(x+1`, which is easier to edit. Only an empty typed pair, `(|)`, goes together. A lone `(` is drawn alone and Enter closes it as usual; a lone `)` is the usual `Missing (` error. A `(` typed where a lone `)` lies ahead of it is one bracket that closes it (`f|x+1)` and `(` give `f(x+1)`), not a new pair.

## Added by the shortcuts run (`docs/testing/emulator-shortcuts-results.md`)
- ctrl+/ and keypad ctrl+÷ both give the fraction template, with the same capture rule. On an empty line it gives an empty fraction with the cursor in the **numerator**. A selection becomes the numerator (selection is not built yet).
- Left from the start of any slot leaves the template on the left. Left from just after a fraction goes into its **numerator** at its end, never the denominator; an exponent is entered at its end (emulator run 8, R8-FU-7, 2026-12-04). shift+Tab is the exact reverse of Tab. Forward Delete in front of a template highlights it (a second press deletes it). Backspace in an empty exponent, radicand or fraction removes the template.
- The keypad ctrl and shift layers use the keypad labels (x² square root, ^ nth root, 10ˣ log with a base, eˣ ln, × string template, var store arrow, (−) Ans, ctrl+enter approximate). Computer ctrl+Q, ctrl+K, ctrl+H and ctrl+. do nothing; computer ctrl+L is the variable list.
- Matrix: Return evaluates (it does not add a row); alt+Return adds a row, shift+Return a column; the size limit is 99 by 99. (This read "a row above" and "a column to the left"; emulator run 8, R8-D1 F5 T8 c, saw a row **below** and a column to the **right** from the last cell, the cursor staying in its cell, and CASSim does that: 2026-12-04.) On a real CX II the keypad's shift then enter adds a column, and shift then left or right selects the cursor's row or column (Simon, 2026-12-05). CASSim binds the keypad's shift, enter to the column; the row and column selection with shift and an arrow was taken out again the same day (Simon: "Shift-arrow selects in the normal way"). Emulator run 9 (R9-D4) saw a third behaviour, and Simon chose to follow it (2026-12-11): in a matrix's cell shift with left or right first takes the cell's text on that side of the cursor, then whole cells along the row, a cell a press, stopping at the row's end (from the first cell a second shift-left takes the whole matrix; from the last cell shift-right does the same, guessed); shift with up or down takes cells down or up a column. del on a block that covers whole rows or whole columns deletes them; on any other block it empties the cells, which stay selected (`Editor.cell_sel` is now a block of cells). TI's help ("Inserting a Row or Column into a Matrix") gives the handheld's return key for a new row, so the keypad's ⏎ adds a row in a matrix, piecewise or system template as alt+Return does (not yet seen on the emulator).
- Undo and redo (ctrl+Z, ctrl+Y) act on the entry line, grouped by operator (`ab+c` is three steps). Not built yet (M2d).
- The only way found to clear an entry is ctrl+A then Backspace; Esc does nothing.
- The key table is in `docs/design/shortcuts.md`.

## Changes made (`device/editor.py`)
Typed `/` is a plain character; `insert_template(Kind.FRACTION)` is the palette fraction with the capture rule above. Added highlight state (`selected`), `tab()` and `shift_tab()`, the `Ans` rule, the numerator and bracket rules, forward-delete highlight, and removal of an empty template. Tests in `tests/device/test_editor.py`.

## Not done, still open
- Drawing the highlight in `latex()`; the history echo that stacks a typed `/` after Return (GUI/result layer).
- Matrix, list and the other palette templates (slot orders are in the results file, section T7).
- Not tested on the emulator: forward delete, adding matrix rows and columns, copy and paste, `%`, `≤`, the EE key, Left from a denominator. Typing `ᴇ` is not accepted by the emulator, so the keypad EE key must be used.
- The `vce-cas-solver` skill says a typed `/` captures the rest as the denominator. The emulator shows it does not; that note should be corrected.
