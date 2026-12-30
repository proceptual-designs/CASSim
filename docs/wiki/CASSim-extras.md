# CASSim extras

CASSim has some things that the calculators it is styled on do not. They are here to help you learn, or because a browser can do them easily. **Don't expect to find them on your own calculator**, in a test or an exam.

## How to spot one

- In a menu, an extra has a small **CASSim** tag beside it. Point at it, or move the highlight to it, to read "A CASSim extra: not on the TI-Nspire" (or the ClassPad).
- A dialog that belongs to an extra says so at the top.

The **CASSim** and **Doc** menus at the top of the window, the **Tutorials**, the themes and the different views are CASSim's own in every app, so they have no tag.

## Noether (TI-Nspire)

| Extra | What it does | On the TI-Nspire |
|---|---|---|
| **Trace…** | Shows what a function or program did, one line at a time, with a table of its variables ([[Noether]]) | No trace: you add `Disp` lines to see what is happening |
| **Pseudocode and Python for the Calculator** | Functions you write in either language can be used in entries, graphs and cells, and can work with algebra | Python has pages of its own. A Calculator page can't use what you write there, and there is no pseudocode |
| **Language** | Rewrites a program in TI-Basic, pseudocode or Python | None |
| **`input_num()`** in Python | Asks for a number: whole, decimal, fraction, exact (`√(2)`) or complex | Its Python has only `input()`, which gives text: write `float(input())` |
| **`factorial`**, **`comb`** and **`gcd`** in Python | Count arrangements and choices, and find a common factor | Not in its Python's `math` |
| **Indent** | Sets how far blocks of pseudocode and Python go in | - |
| **Import file…**, **Export file…** and **Copy share link** | Moves a document between devices as a file or a link ([[Documents and sharing]]) | Documents are sent by cable or with TI's software, as `.tns` files, which CASSim can't open |
| **Move page earlier**, **Move page later**, **Move problem earlier** and **Move problem later** | Changes the order of pages and Problems from the menu | Done in the page sorter |
| **Undo page change** and **Redo page change** | Takes back adding, deleting or moving a page | - |
| **Import/export** on a spreadsheet page | Reads and writes CSV and XLSX files | - |

To practise with only what the calculator has, choose **Off** for **Pseudocode and Python** in **Doc ▸ Settings & status ▸ Document settings…**. Trace… still works on TI-Basic.

## Cauchy (ClassPad)

| Extra | What it does | On the ClassPad |
|---|---|---|
| **Import CSV…** and **Export CSV…** in Spreadsheet | Reads and writes CSV files | - |
| **Trace Program** in Program | Runs a program, then shows what it did, one line at a time, with a table of its variables ([[Cauchy]]) | No trace: you add `Print` lines to see what is happening |
| **Language** in Program | Rewrites a program in ClassPad Basic, pseudocode or Python, or starts a new file in one ([[Cauchy]]) | Only ClassPad Basic |
| **`input_num()`** in Python | Asks for a number, as `Input` does | `Input` in ClassPad Basic |
| **Indent** in Program | Sets how far blocks of pseudocode and Python go in | - |

To practise with only what the calculator has, turn off **Pseudocode and Python in programs** in **CASSim ▸ Settings…**. Trace Program still works on ClassPad Basic.

## Scientific

Exact surds and π, and TABLE mode, are extras that stay off until you switch them on: see [[Scientific calculator]].

## Small differences

Some things work a little differently from the calculator on purpose, usually so that they suit a touch screen or explain a mistake better. The ones you are most likely to notice:

- **Noether:** a program shows its lines as it runs, with a Stop button. The calculator shows them at the end, unless the program reads keys.
- **Noether:** Ctrl+T on a spreadsheet page fills the table with every function. The calculator asks you to choose.
- **Noether:** `1_km/1_mi` divides one length by the other, with a warning that the calculator needs brackets: `1_km/(1_mi)`.
- **Cauchy:** Verify marks each line ✓, ✗ or ?, and shows values where two lines differ. The ClassPad only tells you when a line is wrong.
- **Cauchy:** DiffEq-Graph's menus are all in one place, and Conics starts with a window that shows the whole curve.

If you find another difference, please say so: [[Reporting a problem]].
