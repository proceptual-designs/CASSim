# Keyboard shortcuts (FR-CALC-004, FR-DEV-001)

The shortcuts of the TI-Nspire CX family that the device model should map. This is the working table; `Check` says what still needs the emulator (brief: `docs/testing/emulator-shortcuts-capture.md`; results: `docs/testing/emulator-shortcuts-results.md`, run 2026-11-06).

Sources:
- **A** `references/nspire/TI-Nspire CX II Family Shortcuts 2026.pdf` (TI, with thanks to Neale Woods).
- **B** `references/nspire/TI Shortcuts and Tips.pdf` (not in the evidence repository as of 2026-12-02) (TI 2017, Woods and Bird; reuse for non-commercial educational purposes with acknowledgement).
- **C** TI's online keyboard-shortcuts page (education.ti.com, Nspire eGuide, "Keyboard shortcuts"). Its table is the only source for the template and keypad-layer shortcuts below. The page text has some garbled symbols and a few duplicated rows, so its entries are unverified until run on the emulator.
- **S** Simon: ctrl+/ on a computer keyboard, ctrl+÷ on the handheld keypad, give the fraction template (2026-11-06).

Mac users substitute Cmd for ctrl. "Hand" is the handheld keypad (in CASSim, Handheld mode), "Comp" a computer keyboard. A tick means the source says it works there. Plain `/`, `÷`, `^` and `√` are not shortcuts: see decision 0017.

## 1. Entry and templates (the editor)
| Keys | Action | Hand | Comp | Source | CASSim | Check |
|---|---|---|---|---|---|---|
| ctrl+/ | Fraction template (takes the preceding term) | ✓ (ctrl+÷) | ✓ | C, S | M2d, Must | Confirmed (S1): both work; takes the preceding term or whole product, stops at `+`, drops brackets on a bare `(a+b)` but keeps them before a power, a selection becomes the numerator, empty line gives an empty fraction (cursor in numerator), nests |
| ctrl+Q | Square root | ✓ | | C | M2d | Differs (S2): keypad ctrl+x² gives the template; computer ctrl+Q does nothing |
| ctrl+L | nth root | ✓ | | C | M2d | Differs (S2): keypad ctrl+^ gives it (slots index, radicand); computer ctrl+L opens the variable list |
| shift+minus | Derivative template | ✓ | | A, B, C | M2d | Confirmed (S2): slots variable, then expression |
| shift+plus | Integral template | ✓ | | A, B, C | M2d | Confirmed (S2): definite; slots lower, upper, integrand, variable |
| ctrl+* (keypad ×) | Template palette | ✓ | | C | M2d | Differs (S2): gives a string template `" "`, not the palette |
| ctrl+K | Symbol palette | ✓ | | C | M2e, Should | Differs (S2): no visible effect from the computer keyboard or the keypad |
| ctrl+( , ctrl+) | `[ ]` and `{ }` | ✓ | | C | M2d | Confirmed (S2) |
| ctrl+= | Inequality menu | ✓ | | C | M2e, Could | Confirmed (S2): menu `> < ≠ ≥ ≤ \|` |
| ctrl+S (keypad) | log( ) | ✓ | | C | M2d | Differs (S2): the key is ctrl+10ˣ and it gives a `log_a(b)` template (base slot, then argument) |
| ctrl+U (keypad) | ln( ) | ✓ | | C | M2d | Confirmed (S2): the key is ctrl+eˣ |
| ctrl+minus (keypad) | `Ans` | ✓ | | C | M2d | Confirmed (S3): keypad ctrl+(−) |
| ctrl+h / ctrl+Ë (keypad) | Store arrow `→` (and `=:`) | ✓ | | C | M2d | Confirmed (S3): keypad ctrl+var; computer ctrl+H does nothing |
| ctrl+space | Underscore | ✓ | ✓ | A, B, C | M2d | Confirmed (S3), computer keyboard |
| ctrl+· (keypad) | Approximate: force a decimal result | ✓ | ✓ | C | M2d | Differs (S4): keypad ctrl+enter and computer ctrl+Return both give `0.33333333` in a new history row; ctrl+· not used |
| ctrl+. | Clear entry (hand) / manual data capture | ✓ | | C | M2d | Differs (S3, S8): no effect; the only clear found is ctrl+A then Backspace |
| shift+/ | `\` symbol | ✓ | | C | M2d | Confirmed (S2): keypad shift+÷; Syntax on Return |

## 2. Moving and selecting
| Keys | Action | Hand | Comp | Source | CASSim | Check |
|---|---|---|---|---|---|---|
| Tab | Next field or slot (template slots in order, then out) | ✓ | ✓ | A, B, C | M2d | Confirmed in templates (results T7, T8) |
| shift+Tab | Previous field or slot | ✓ | ✓ | A, B, C | M2d | Confirmed (S5): exact reverse of Tab |
| shift+arrows | Select | ✓ | ✓ | A, B, C | M2d | Confirmed (S5): a template is selected as one unit |
| ctrl+A | Select all | ✓ | ✓ | A, B, C | M2d | Confirmed (S5): typing replaces |
| ctrl+7 / ctrl+8 | Jump to first line / start of line | ✓ | ✓ | A, B, C | M2d | Confirmed (S5): ctrl+7 selects the first history row, ctrl+8 start of line |
| ctrl+1 / ctrl+2 | Jump to last line / end of line | ✓ | ✓ | A, B, C | M2d | Confirmed (S5): ctrl+2 end of line; ctrl+1 returns the cursor to the entry line (last line) |
| ctrl+3 / ctrl+9 | Page down / page up | ✓ | ✓ | A, B, C | M2c | Confirmed (S5): scroll the history (ctrl+3 to the bottom) |
| ctrl+up | Move up the document hierarchy | ✓ | ✓ | C | M2c, Could | Confirmed (S5): opens the page sorter |
| Up on an empty entry line | Select last result, then last entry; Return copies | ✓ | ✓ | emulator | M2c | Confirmed (T4d) |

## 3. Matrices
| Keys | Action | Hand | Comp | Source | Check |
|---|---|---|---|---|---|
| Return (in a matrix) | Add a row | ✓ | | A, B | Differs (S6): Return and keypad enter evaluate the matrix |
| alt+Enter | Add a row | | ✓ | A, B, C | Run 8 (R8-D1 F5 T8 c): from the last cell an empty row is added **below** and the cursor stays in its cell (S6 had read "above"). In a piecewise or system template it adds a row below and the cursor moves to its first box (R8-D2 T7). CASSim adds the row below the cursor's row from any cell. Elsewhere in a Calculator entry it starts a new line (`Editor.add_line`; the Reference Guide's way to type a function; rows CC) |
| shift+Return | Add a column | ✓ | | A | Run 8: from the last cell an empty column is added to the **right**, the cursor stays (S6 had read "to the left"). CASSim adds it right of the cursor's column from any cell |
| shift+Enter | Add a column | | ✓ | A, B, C | As shift+Return (run 8) |
| keypad shift, enter | Add a column | ✓ | | Simon | Simon on a real CX II (2026-12-05): shift then enter adds a column (S6 b saw it on the emulator's keypad too). CASSim binds it to the same action as the computer's shift+Enter; outside a matrix it does nothing, as before. Cowork to confirm on the handheld view (check 6 run 9, R9-D3) |
| keypad shift, ◀ / ▶ | Select a step, in a matrix too | ✓ | | Simon | Simon on a real CX II (2026-12-05) found they select the cursor's row and column in a matrix, and CASSim did that for a few hours; the same day he took it out again ("Shift-arrow selects in the normal way"). Rows and columns are the computer's shift+Up/Down and alt+shift+Left/Right (decision 0024) |
| keypad ⏎ (return) | Add a row below | ✓ | | TI help | TI's help ("Inserting a Row or Column into a Matrix", TI-Nspire 4.2): on the handheld the return key adds a row and shift, enter a column. CASSim: in a matrix, piecewise or system template (Calculator, or a Graphs entry line) ⏎ does what alt+Enter does, and so it does in a Calculator entry with `Func` or `Prgm` in it (rows CC); elsewhere it chooses in a menu and does nothing on a page, as before. Not yet seen on the emulator: Cowork to confirm |
| Tab | Next cell, row by row; past the last cell leaves | ✓ | ✓ | emulator | Confirmed (T8b) |

## 4. Editing, document and page
| Keys | Action | Source | CASSim | Check |
|---|---|---|---|---|
| ctrl+C, ctrl+X, ctrl+V | Copy, cut, paste | A, B, C | M2d | Confirmed (S7): paste keeps the 2D template |
| ctrl+Z, ctrl+Y | Undo, redo | A, B, C | M2d | Confirmed (S7 d): entry-line undo grouped by operator (`ab+c` is 3 steps: `ab`, `+`, `c`); a template insert and each slot entry are separate steps; with an empty undo history ctrl+Z falls through and undoes the page insert. Keypad ctrl then esc is undo too (run 8, R8-FU-6: 7 of 7), as are keypad ctrl Z and ctrl Y (R8-D2 H1 k). A page move with ctrl+Left or ctrl+Right is an undo step of its own, undone before the steps on the page from before it (R8-D2 H1 i) |
| shift+Esc | Redo (hand) | B | M2d, Could | Differs (S7): the emulator's computer shift+Escape does not redo; redo is ctrl+Y. CASSim's does, as the keypad's shift, esc does (keyboard parity, below) |
| ctrl+I | Insert page | A, B, C | M2c | Used in the capture runs |
| ctrl+Left / ctrl+Right | Previous / next page | emulator | FR-DOC-001 | Run 8 (R8-D2 H7 b): previous and next page even while typing, as the keypad's ctrl ◀ ▶; not word moves |
| Insert | Nothing | emulator | | Simon (2026-12-04): there is no overwrite mode; typing always inserts |
| ctrl+N, ctrl+O, ctrl+S, ctrl+W | New, open, save, close document | A, B, C | M2c | not needed on the emulator |
| ctrl+L | Variable list (Calc); store or link a variable (L&S) | A, B, C | M2c | Confirmed (S2) for Calculator |
| ctrl+R | Recalculate (L&S) | A, B, C | M5 | |
| ctrl+G | Go to cell or line; toggle the graph entry line | A, B, C | M3, M4 | |
| ctrl+T | Toggle table | A, B | M3 | |
| ctrl+M | Insert math box (Notes) | A, B, C | Could | |
| ctrl+E | Insert chem box (Notes) | A, B, C | Won't | |
| ctrl+F, ctrl+H | Find, replace (program editor) | A | M7 | |
| ctrl+B, ctrl+R | Check syntax and store, run (program editor) | A | M7 | |
| ctrl+4, ctrl+6, ctrl+K, ctrl+Tab | Group, Ungroup, Select app, next pane of a split page | A, B, C | built 2026-12-26 | Ctrl+K marks the application in use and Backspace deletes it, as on the emulator (run 14, BM2); in CASSim a second Ctrl+K goes to the next, as a browser keeps ctrl+Tab |

## 5. Typed spellings (the parser reads these; no device model needed)
`pi` π, `theta` θ, `infinity` ∞, `<=` ≤, `>=` ≥, `/=` ≠, `=>` ⇒, `<=>` ⇔, `=:` →, `abs(` , `sqrt(`, `sumSeq(`, `prodSeq(`, `arcsin(`, `@e`, `@E`, `@t`, `@r`, `@d`, `@g`, `@<`, `@>`, `@i`, `@c1`, `@n1`. Already in the corpus and `to_ascii` (decision 0007).

## 6. Handheld key combinations not on the sheets
The handheld's blue ctrl layer and shift layer are drawn from the keypad (FR-DEV-005). Items in section 1 marked with a keypad label (ctrl+Q, ctrl+L, ctrl+S, ctrl+U, ctrl+h) refer to the letter printed under the key, not a computer key, so the Handheld key map must be built from the keypad and not from this table alone.

## Other findings from the shortcuts run (S5 to S9)
- Clearing an entry: only ctrl+A then Backspace worked. Esc, keypad shift+del and computer shift+Delete did nothing visible. Computer Delete deletes forward, and in front of a template selects it.
- Backspace: nothing at the start of the line; in an empty exponent or radicand it removes the template.
- Left from the start of a denominator leaves the fraction on the left. Tab runs numerator, denominator, out; shift+Tab reverses it.
- Matrix size limit is 99 by 99. A fraction in a cell exits with Right and stays in the cell.
- Symbols: EE key gives `ᴇ` (3.14ᴇ6 is 3140000.); `@E` is scientific notation, typed letters `EE` are not (Simon); `5%` gives 1/20; `<=`, `/=`, `=>` become ≤, ≠, ⇒ on Return; `pi`, `infinity`, `@i` become π, ∞, ⅈ; keypad eˣ gives bold ⅇ.
- A keypad click followed at once by typed text can be reordered; wait after a keypad click.

- Delete in front of a template: first Delete selects it, a second leaves only its first slot's content (`3/4` becomes `3`, selected); confirmed again by run 8 (R8-D1 F5 T3 f: `7/9+3` becomes `7+3` with `7` selected), and Delete at the end of the line does nothing. Run 5's F3 (one press removes a fraction whole) was the keypad's **del** from **after** the template, a different key and place; CASSim keeps it for the keypad's del.

## Built from the follow-up run (2026-11-12)
- ctrl+Z and ctrl+Y step through typing, evaluations and deleted pairs (a store is not undone). With nothing left to undo on the page, ctrl+Z undoes the page insert and ctrl+Y redoes it. Loading a document starts with no undo (emulator check 3, H1).
- Home with a history line picked goes to the first line (H2 c).
- The keypad has ctrl+Z and ctrl+Y as well as ctrl+esc (undo: run 8, R8-FU-6); shift+esc is bound to redo (run 5, H8 b).
- Keypad ctrl+7 picks the first history row and ctrl+1 returns to the entry line. They are not bound on the computer keyboard, where a browser keeps ctrl+1 to ctrl+8 for its tabs.
- The second Delete on a highlighted template keeps its first slot's content, selected. Seen on the emulator for a fraction only; CASSim does the same for every template.
- ctrl+K is not bound (no effect on the emulator).

## Implementation notes
- Bindings are data (profile registry), not code (FR-DEV-007). The editor exposes the actions: `insert_template(kind)`, `tab()`, `left()` and so on.
- A computer keyboard has two forms of some keys (Return versus Enter, ctrl+Enter, alt+Enter); the Handheld and Computer maps are separate tables.
- The computer map includes ctrl+N, ctrl+O, ctrl+S and ctrl+L. The published page cancels
  app-owned defaults before the browser can also handle them, including Ctrl/Command navigation,
  save, reload, help and Alt+Left/Right history commands. Editable dialog fields keep their normal
  editing shortcuts; browser/operating-system shortcuts never delivered to JavaScript remain
  outside CASSim's control. Browser-reserved ctrl+W, ctrl+P and ctrl+T are not bound.

## Selection and clipboard in CASSim (computer keyboard)
- shift+Left/Right select a node at a time (a template is one node); ctrl+shift+Left/Right select a word; shift+Home/End select to the start or end of the row; ctrl+A selects the line. ctrl+Left/Right move between pages, even while typing (run 8, R8-D2 H7 b, which also saw shift+Home/End and ctrl+shift+Left from the end select as here). ctrl+Backspace and ctrl+Delete delete a word while typing (Simon, 2026-11-30; not checked on the emulator).
- shift+Up and shift+Down do nothing to a picked history row (run 8, R8-FU-9).
- Left steps: π and ᴇ are one step each; an exponent is three (into its end, past its contents, out the front); a fraction is three and Left goes into the **numerator** at its end, never the denominator (run 8, R8-FU-7).
- A function from a menu, the Catalog or the var key is pasted with both brackets and the cursor between them (`solve()`, `getMode()`, `polyGcd()`: run 8, R8-D1 E7, R8-D2 items 4 and 7, tutorials T4). A `)` typed just before the pasted one steps over it while the line's brackets balance, so `x+5=2,x)` gives `solve(x+5=2,x)`; with an inner bracket still open it closes that one. Commands that take arguments are pasted with a space (`Define `, `DelVar `).
- ctrl+C, ctrl+X, ctrl+V: the calculator's clipboard keeps templates, so a pasted fraction is stacked (S7), and it is shared by all pages of a document. The text is also put on the system clipboard; on paste, system text that matches the calculator's clipboard brings the templates back, any other text is typed in (newlines become spaces).
- Spreadsheet formulas: after `=` or an operator, arrow keys point to a cell and Shift+arrow extends
  the reference to a range. Click a cell to insert a reference at the caret. Mouse-drag range
  selection is not yet reliable in the browser; use Shift+arrow to select a range.
  F2 switches between pointing and editing text; F4 cycles a cell reference through relative,
  absolute and mixed forms. These two keys retain their Menu/Doc roles outside formula editing.
  Click the entry bar to edit the selected cell, with the caret initially at the end.

## Menus (M2c)
- Computer: `F2` opens the Menu (commands), `F4` opens Doc, `Escape` closes. Pressing the other menu key switches directly between Menu and Doc. Up/Down move, Enter or Right opens, Left goes back, the item's number or letter chooses it. These keys are CASSim's own choice, not checked against the Nspire software (Unsure); shift+F10 opens the spreadsheet context menu.
- Pressing an open menu or palette's button closes it; pressing another menu or palette button switches directly to it. Computer/Handheld view switches with `Alt+Shift+C` / `Alt+Shift+H`; `F1` opens Help.
- Handheld keypad: the `esc`, `doc` and `menu` keys do the same.
- Doc > 4 Insert > 1 Problem / 3 Calculator and Doc > 7 Settings & Status > 2 Document Settings follow the routes used on the simulator. The Calculator Menu follows the handheld's numbering (M2f, decision 0022; unverified), and every row can be clicked or tapped.
- Keypad keys added in M2f (decision 0022): var, ctrl+var `→`, ctrl+del clear, ctrl+= relations, trig, templates, catalog, ctrl+catalog symbols, eˣ/ln, 10ˣ/log, ctrl+esc undo, ctrl+doc add page, ctrl+▲ sorter, ctrl+◀/▶ pages, ?!▸, π▸, shift+letter capitals. Computer: ctrl+L variables, ctrl+↑ sorter.
- CASSim additions: keypad shift+doc and computer ctrl+alt+I open the new Problem page-type picker.
- Keyboard parity (Simon, 2026-12-05: "Keyboard control should work the same as keypad control
  where reasonable"): a computer key that stands for a keypad key (`KEYPAD_KEYS` in
  `devices/nspire/keymap.py`: F2 menu, F4 doc, Enter, Escape, Tab, Backspace del, the arrows)
  also takes that key's ctrl and shift layers when the computer keymap has no chord of its own.
  New from this: ctrl+F4 add page and shift+F4 add problem (as ctrl, doc and shift, doc),
  ctrl+F2 context menu (ctrl, menu), ctrl+Escape undo and shift+Escape redo (ctrl, esc and
  shift, esc). The computer's own chords come first (ctrl+Backspace deletes a word; the
  keypad's ctrl, del clears). Browsers and systems keep some: Chrome's ctrl+F4 closes the tab
  and Windows' ctrl+Escape opens the Start menu. A press of Ctrl or Shift on its own is not a
  sticky modifier as the keypad's is: Flet reports key-downs only and never a bare modifier,
  so CASSim cannot see it (and a lone Ctrl is also part of ctrl+click, ctrl+wheel and
  ctrl+Tab, which would leave it waiting).
  The doc key shows `+problem` in orange when shift is pending instead of the blue `+page`.
  Ctrl+alt can overlap AltGr on some layouts; browser and platform shortcuts can also intercept keys.
- Use the arrow keys to move around palette grids; Enter chooses the highlighted item.
