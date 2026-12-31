# SDD-16. ClassPad device (Cauchy)

Status: plan, agreed with Simon 2026-11-30 (engine, interaction, model and first scope). Built since: Main and Graph & Table (release 1, in 0.3.0), then Statistics, Sequence, Spreadsheet and Financial (release 2, on `main` from 2026-12-15); PLAN.md M8 has the progress. Requirements: FR-CPD-001 to FR-CPD-005, FR-PROF-001 to FR-PROF-009, NFR-LEG-005, NFR-LEG-006, NFR-LEG-008. Milestone M8 (PLAN.md). The device as a whole is Could (SRS 4.12).
Conventions: clean room (decision 0028). Behaviour, menu structure, names, syntax and key or tab layouts follow the device; prose, artwork, icons and fonts are CASSim's own.

---

## 1. Purpose and decisions

The `classpad` device is a Casio ClassPad CAS calculator in the all-in-one app and on its own site (cauchy.cassim.app, Worker `cassim-cauchy`, bundle `cp`; PLAN.md section 15; the app is called Cauchy, decision 0048). It lets a VCE student or teacher who uses a ClassPad do the same Methods, Specialist and General work as on the Nspire device, with the ClassPad's own syntax, menus and answer forms.

Decisions (Simon, 2026-11-30):

| # | Decision | Answers |
|---|---|---|
| D1 | **Dialect split.** The CAS in `core/` takes a *dialect* (tokens and operators, catalogue, display rules, error table, settings). The Nspire becomes the first dialect, unchanged; the ClassPad is the second, over the same values, AST, evaluator and SymPy adapter. This is PLAN.md M8a and decision 0032 item 7, done in stages with the Nspire corpus as the gate. | PLAN.md 3.2 |
| D2 | **Touch-first interaction.** Soft keyboard tabs, Action and Interactive menus, status-bar toggles, and history that is edited in place and recalculated below. The Computer view also takes typing from the physical keyboard. | SRS Q19 |
| D3 | **Model: fx-CP400 (ClassPad II), current OS.** Behaviour is inferred first from the user's guide and from the shape of calculator use in the ClassPad activity books. Later it is checked against the current OS on an emulator, which may rename menu items or add apps. | SRS Q17 (oracle part open until the emulator is installed) |
| D4 | **First release: Main plus Graph & Table** (Methods and Specialist). The second release adds Statistics, Spreadsheet, Sequence and Financial (General). Geometry is out of scope, as for the Nspire. | FR-CPD-003 |

## 2. Sources and provenance

The sources are the user's guide and six activity books. CASSim does not ship any of them. Notes made from them are kept in the evidence repository (decision 0039), under `docs/design/reference/classpad/`:

- `cp-manual-digest.md`: a paraphrased behaviour digest of the fx-CP400 user's guide, with page references. It covers apps, keyboards, the Main menus, Basic Format, display rules, errors and the other apps.
- `cp-activities-inventory.md`: which apps, menus and commands the six activity books use, counted by subject.
- `cp-corpus-seed.yaml`: 127 candidate cases (106 on the Main screen, 21 in other apps) written with our own numbers and expressions, modelled on the *kinds* of entry the books use.

Rules for the activity books. Only generic calculator usage is taken from them: which command, which argument order, which menu path, and what kind of result. Their questions, scenarios, wording and worked examples are not copied. A corpus case uses our own numbers and its expected output is computed independently (by hand or with SymPy and mpmath). It never comes from the book's screenshot.

### 2.1 Provenance in the corpus

The ClassPad corpus lives in `corpus/classpad/` (FR-CPD-002) and uses the existing schema with three additions:

- a top-level `device: classpad` field (absent means `nspire`, as in `doc/serialize.py`);
- ClassPad settings: `format` (standard or decimal), `angle`, `complex`, `number_format` (normal1, normal2, fixN or sciN), `assistant` and `descending`;
- three new `provenance.source` values: `manual` (the form is stated or shown in the user's guide), `video` (the result is seen on the device or ClassPad Manager in a public video; `source_ref` gives the URL and timestamp, and the evidence repository's `cp-video-notes.md` describes what was seen, in our own words, with no frames kept) and `inferred` (only the shape of the usage is known; the output form is our best reading). Added 2026-12-01: `video` ranks below `simulator` and above `manual`.

A case's `status` follows the usual rules: `pass`, `xfail(strict=True)` with a reason, or `pending`. Each case also records `confidence` (high, medium or low) in the expected *form*. The maths itself is always checked. The corpus report counts emulator-verified cases separately from manual and inferred ones. When the emulator check runs (section 9), each case it confirms becomes `simulator`, and a mismatch is fixed in the engine or the case, never silently.

## 3. Architecture

### 3.1 The dialect split (M8a)

`core/` today has fixed module-level tables: the lexer and parser operators and `COMMANDS`, one global catalogue registry, the TI error codes, TI float formatting, the TI `Settings` and presets, and the generated `builtin_names`. The SymPy adapter also holds some Nspire output conventions. Outside `core/`, `device/editor.py`, `device/editor_ast.py`, `device/engine.py`, `device/profile.py`, `doc/document.py`, `sheet/` and `tools/replay.py` depend on these tables.

Target layout:

```
core/                      shared CAS: values, AST, Pratt framework, evaluator, scope, session,
  compat/sympy_adapter.py  the SymPy boundary (unchanged rule: SymPy only here)
  dialect.py               Dialect protocol: lexer table, parser table, catalogue, formatter,
                           error table, settings type and presets, builtin names
devices/nspire/dialect/    today's TI tables, moved (grammar, catalogue, errors, format, settings)
devices/classpad/dialect/  the ClassPad tables
```

A `Session` is built with a dialect, and the catalogue registry is per dialect instead of global. Commands that both devices have and that work the same way are written once in `core/catalog` and registered by both dialects; where the two differ, the device registers its own. Output conventions move out of the SymPy adapter into the dialect's formatter. The adapter returns neutral results (solution sets, conditions, constants), and the formatter writes `x=1 or x=2` for the Nspire and `{x=1,x=2}` for the ClassPad.

Stages, each a branch merged on its own with `local_ci` green, and every Nspire corpus case, render snapshot and coverage floor unchanged:

1. Introduce `Dialect` and pass it through `Session`, `device/engine` and `doc`. Its only implementation is the Nspire one, still in `core/`. **Done 2026-11-30** (`core/dialect.py`): a device's `Engine` names its dialect, and the worker builds its `EngineCore` with it (`cassim.app.worker_script`).
2. Make the catalogue registry per dialect, and the lexer and parser tables dialect data. **2a, the catalogue, done 2026-12-01**: `core.catalog.Catalog` is a dialect's functions, commands and `▶` conversions, and may extend a base catalogue; the `core/catalog` modules register into `SHARED`, which is the Nspire's (`Dialect.catalog`), and the evaluator asks its session's dialect. **2b, the lexer and parser tables, done 2026-12-01**: `core.syntax.Syntax` holds a dialect's spellings (operators and the spellings that fold to them, the `@` forms, word operators, one-character names, names with an arrow, statements without parentheses), and `tokenize` and `parse` read with one (`Dialect.syntax`); precedence stays shared, as the grammar's shape.
3. Move the TI tables, formatter, errors and settings to `devices/nspire/dialect/`. Update the `tests/test_architecture.py` rules and the PLAN.md section 3 map (core may not import `devices`, so a device passes its dialect in). **3a done 2026-12-01**: `core.dialect` keeps the protocol and a registry; `devices/nspire/dialect/` holds `NspireDialect` and the Nspire's `Syntax`, and registers itself as the default when imported. A session with no dialect named uses the default, and says plainly if none is registered. The importers are the Nspire package, the engine's worker (the device's name is data in its script), `tests/conftest.py`, the REPL and the tools. **3b-1 done 2026-12-01**: the shared catalogue and the sheet write a value through the session's dialect (`Host.text`, `Dialect.text`) instead of importing the formatter, which moved with its AST printer to `devices/nspire/dialect/format.py` and `pretty.py`. **3b-2 done 2026-12-01**: core keeps the error codes; their wording is the dialect's (`Dialect.error_message`; the Nspire's table is `devices/nspire/dialect/errors.py`), and a session words its errors in its own dialect. The warning texts are still shared in `core/errors.py`.
4. Split the neutral result types out of the SymPy adapter's Nspire text. **Done 2026-12-01, as conventions** (Simon chose this over redrawing the LaTeX from the tree): the adapter's two printers stay in the adapter, the one module that may touch SymPy, and read the dialect's habits from `core.conventions.Conventions` (constant names and LaTeX symbols, function names, relation symbols, the square root and piecewise spellings, chained bounds, surds after variables, integers before π, a positive term first beside an exponential, a negative sum taken out, the words between conditions, inverse-trig style, ln). The Nspire's are `devices/nspire/dialect/conventions.py`. A ClassPad formatter can turn an `or` of equations from `solve` into `{x=1,x=2}` from the tree; the conventions grow as its corpus shows more differences. **Corrected 2026-12-01** (starting slice 8d): a device may not import another, so the ClassPad could not reuse a formatter kept in `devices/nspire/`. The writing machinery is shared again, `core/writer.py` (value to tree, text, 2D drawing and LaTeX) and `core/pretty.py` (the AST's 2D printer), taking a dialect's conventions (now also its words for Done, true and false) and its number writer. The Nspire keeps its number rules, ASCII spellings and conventions in `devices/nspire/dialect/`.

`sheet/` and the `device/editor*` modules take the dialect instead of importing the TI tables. This is needed before the ClassPad Spreadsheet (release 2).

### 3.2 The device package

```
devices/classpad/
  __init__.py      DEVICE = Device("classpad", ..., engine=Engine("cassim.device.engine", ("sympy","mpmath")),
                   storage="classpad.")
  dialect/         lexer and parser tables, catalogue registrations, formatter, errors, settings and presets
  main.py          Main app model: history of entry and result pairs, edit in place and recalculate below, ans
  menus.py         Action and Interactive trees, Interactive dialogs (data)
  keyboards.py     soft keyboard sets (data): Math1-3, Trig, Var, abc, Catalog, Advance, Number
  catalog_list.py  the Catalog keyboard's list: names, Forms and letter jumps (data)
  graph_table.py   y1.. editor sheets, View Window, table settings, G-Solve (over cassim.graph)
  numsolve.py, diffeq_graph.py, conics.py, verify.py, eactivity.py
                   the applications of section 6.1: their models, with no Flet
  document.py      ClassPad document: apps' state; saved through cassim.app.saved
  ui/              Flet views: work area, soft keyboard, menu bar and toolbar, status bar, dialogs, skin
```

It imports the shared layers and never another device. `bundle.DEVICES` gains `"classpad"` when release 1 is ready. Until then the Home choice stays greyed out (FR-PROF-013). `tools.publish` needs a ClassPad mark for the icon (`ICON_MARKS`).

## 4. Main application (release 1)

### 4.1 Syntax (dialect)

Differences from the Nspire dialect that the parser and catalogue must handle (digest section 3):

- **Single-letter variables.** Letters from the Var keyboard are separate variables, so `ab` is `a·b`. A multi-letter name is typed on the abc keyboard, and a variable directly before `(` is a function call (`ab(3+b)`). In the editor, each token carries whether it was a single key or a typed name. The Computer view's typing rule needs an emulator check (section 9); the proposal is that a typed run of letters that is not a known name splits into single letters. **Built 2026-12-01 as proposed:** the evaluator splits a run of two or more letters that is not stored, built in, a constant, `ans` or one of the ClassPad's own words (`MinValue`, `MaxValue`), so `xy^2` is `x·y^2` and a stored `abc` stays whole (`Syntax.single_letter_names`, off for the Nspire). A line that starts with `+`, `×`, `÷` or `^` starts with `ans`; a typed `-` is the (−) key.
- Store: `expr⇒var`, and also `var:=expr` in Main. Define: `Define f(x)=…`.
- `|` (with) has the lowest precedence. Only one relational operator per entry.
- Matrices `[[1,2][3,4]]`; lists `{…}`; element access `a[2]`, `m[2,1]`.
- The `ans` rule: an entry starting with `+ − × ÷ ^` uses ans. On the keypad, `+`, `−` (not the (−) key), `×`, `÷` (which types `/`) and `^` write `ans` at once on an empty line; the fraction, x², x⁻¹ and power template keys write none (ClassPad check 2, 2026-12-04, K15, K16, follow-up 7; tutorials check CT4).
- **From the emulator (check 2, 2026-12-04):** an empty or unclosed argument is `ans` (`sin(` is sin(ans); H7). Each entry numbers its arbitrary constants from 1 (`constn(1)`, `const(1)`; H4), and a family's offset is taken in [−step/2, step/2), so `solve(cos(x)=0,x)` is `{x=π·constn(1)−π/2}`. A condition after `|` that bounds no family is kept, `{x>0 and x=…}`; one that picks members gives them in order of value; a false list, or one that leaves nothing, is `No Solution` (H5). `Define` refuses a function that calls itself, directly or through another, with Circular Reference, and a refused redefinition deletes the old definition (G3, follow-up 1). An entry that fails shows an error dialog and stays in the entry line, not run (G3, G11, K2). `dms(a,b,c)` is exact in Standard (`617/200`, K17); `propFrac(-7/3)` is `-1/3-2` (K23); `factor` writes linear factors in order of their roots, `(x+1)·(x−1)` (K11). There are no mixed fractions.
- **Standard mode's decimal rule (a fitted guess, H1c and H1d):** a decimal with fewer than 15 significant digits becomes the first continued-fraction convergent within 10⁻¹⁵ of it (absolute; times the value above 1), else its exact fraction (`0.3333333333333` stays `3333333333333/10¹³`; check 3, M1: `3.14159265358979` → `69305155/22060516`, `0.12345678901234` → `2743468/22222091`, `0.1428571428571` → `476190476190/3333333333331`); one with 15 or more is read as a 15-digit float and given the continued fraction that float arithmetic finds, each term rounded to the nearest whole number, which reproduces `0.123456789012345` → `6858705/55555511`. Those values and the earlier `0.0099999999999` are seen; the rest is our reading (`sympy_adapter.near_fraction`).
- Function spellings and argument orders follow the ClassPad, never the Nspire. Examples: `normCDf(lo,hi,σ,μ)`, `binomialCDf(lo,hi,n,p)`, `binomialPDf(x,n,p)`, `invNormCDf("L",p,σ,μ)`; `int` truncates and `intg` is the floor; `stdDev` and `variance` are the sample (n−1) forms; `diff(E,x,n,a)`, `∫(E,x,a,b)`, `lim(E,x,a,dir)`, `solve(E[,x])`, `solve({…},{…})`, `dSolve`, `rSolve`, `fMin` and `fMax`, `tExpand`, `tCollect`, `combine`, `rFactor`, `propFrac`, `toPol`, `compToPol`.

### 4.2 Settings and display

- Basic Format: Standard or Decimal, Algebra or Assistant, Real or Complex, Radian, Degree or Grad, Normal 1, Normal 2, Fix 0–9 or Sci 0–9, Descending Order, Variable is Real, Q1 and Q3 on data. Defaults are Standard, Algebra, Real, Radian and Normal 1. The status bar shows `Alg Standard Real Rad`, and tapping an item toggles it.
- VCE presets (FR-CPD-005) for Methods, Specialist and General, proposed 2026-12-03 as the Nspire's presets in the ClassPad's words (`dialect/settings.py` `COURSES`): Methods is the device's default (Standard, Real, Radian, Normal 1); Specialist is Complex; General is Decimal and Degree. `--course` opens the ClassPad with one. [TBC] with VCE teachers who use the ClassPad.
- Normal 1 shows 10 significant digits, in exponent form below 10⁻² and from 10¹⁰ (`1.666666667ᴇ−3`, `2.5ᴇ+10`, with an explicit sign). Normal 2 changes form below 10⁻⁹ and cuts a plain decimal (not rounded) to 13 characters, `0.00066666666` (check 2, G1; the width is our reading of two values). Fix n from 10¹⁰ shows Normal 1's form, `1ᴇ+10`, not fixed, and keeps the sign of a negative zero, `-0.00`. Sci n is n significant digits, always with a signed exponent. The canonical symbols stay CASSim's (`ⅇ`, `ⅈ`, `ᴇ`, `π`, `∞`), and the ClassPad formatter decides where they appear.
- Results: solutions as lists `{x=−2,x=3}`, `No Solution`, `Undefined`, `TRUE` and `FALSE`, `const(1)` and `constn(1)`. A mixed exact and decimal entry in Standard mode, and Decimal mode's `^0.5`, are open (section 9).
- Errors: the guide's error list (digest section 5.1) becomes the dialect's error table, with CASSim's own message wording where the device's wording is more than a short label.

### 4.3 Work area and menus

- **History.** Entry and result pairs, with up to 30 pairs kept as on the device. Tapping an earlier entry edits it in place. EXE recalculates that entry and every entry below it, in order (FR-CPD-001; the recalculation runs on the engine worker and can be cancelled, NFR-PERF cancel within 1 s).
- **Menu bar:** Edit, Action and Interactive, plus the settings menu (O) for Basic Format, Graph Format and Variable Manager. The CASSim and Doc menus follow SDD-15 and keep the device's own menus apart from CASSim's. **Action** inserts a command's text at the cursor. **Interactive** wraps the selected expression and opens a dialog for the other arguments: it reuses `device/wizard` dialogs, and the Interactive dialogs are data in `menus.py`. Menu order follows the guide until the emulator confirms or corrects it. The guide shows no item numbers, so none are shown.
- **Soft keyboard:** the tabs and key layouts of digest section 2.4, drawn in CASSim's own style. The physical keypad (digits, x, y, z, ^, =, ( ), comma, (−), EXP, EXE, Keyboard, Shift, Backspace, Clear, cursor) is the handheld skin's lower part. The touch strip (Settings, Menu, Main, Resize, Swap, Rotate, Esc) becomes the frame around the screen.
- **2D input:** the shared maths editor and renderer (decisions 0035 and 0038), with ClassPad templates for fraction, root, power, ∫, d/dx, lim, Σ, matrix and piecewise. **Built 2026-12-04; corrected from check 2 part K the same day:** the piecewise key makes rows of expression and condition, written `piecewise(cond,expr,piecewise(…,1/0))`, an empty last condition being the otherwise (K14, G9a); the simultaneous-equations brace is not built yet. Earlier notes: **Added 2026-12-04 (Simon's review):** a matrix key inside a matrix grows it (row key: a column; column key: a row; 2×2 key: both), from Casio's documented behaviour and one how-to video, not yet the emulator (check row K6); the Math1 three-box key is degrees, minutes and seconds, written `dms(a,b,c)` and giving a decimal (first built as a mixed number, which the ClassPad does not have; the user guide's dms entry, with its decimal result and the line form to confirm, K17); the power key on an empty line types `ans^`; a long entry scrolls only when the cursor nears an edge, and is typed at 80% of the width (K20).
  - Main's entry line is `devices/classpad/entry.py`'s `Entry2D`, an `EntrySession` drawn by `MathLine`; it is the default, and the soft keyboard's Line key swaps it for the text field of line input (the text is carried across). The Graph Editor's selected line is a second `Entry2D` (with no `ans` in front of an operator), drawn and edited by the same code; the other lines are drawn as maths and a tap selects one. With Line on every line is a text field (Simon, 2026-12-05).
  - What is calculated, kept in the history and saved is the entry's **line form in the ClassPad's syntax**, so documents, share links and the engine are unchanged. The shared template table writes the Nspire's text; a dialect registers the kinds whose line form differs (`device/templates.py` `register` and `using`; `devices/classpad/dialect/templates.py`: `log(base,value)`, `diff(`, `lim(`, `[[1,2][3,4]]`), and `editor_ast` reads text back into templates in the same forms. A history entry is drawn, and comes back for changing, through that reading, so its spelling is the parser's (`2x` comes back as `2·x`).
  - `entry.TEMPLATES` maps the template keys by label; every other key types its text. A computer's keys reach the line through the page's key events (`entry.KEYMAP`), since a drawing has no text field; the entry row's buttons are `cassim.app.press` pressables so that Enter and Space cannot also press a focused button.
  - From Simon's check on ClassPad Manager (2026-12-04): an operator typed first puts `ans` in front, in both inputs (`EntryRules.ans_text`; the history shows `ans+1`). The device's entry-line keys are the profile's `computer` keymap, so the published page keeps Tab and the arrows from the browser.
  - **From check 2 part K (2026-12-04):** template input is the start; text typed with Line on stays text when Line goes off, and the history draws each entry as it was entered (K8, K9). The fraction key never takes the term before it: it puts an empty fraction with the cursor in its top (K2). x² and x⁻¹ type `^2` and `^(-1)`; log₁₀ types `log(10,` (K3). ▶ walks the integral's integrand, variable, out; Σ and ∏ variable, lower, expression (the upper bound by a tap); lim variable, point, expression, with no direction box (K4, K5); a matrix along its row, then out; ▼ moves down a column. Backspace at the start of a box steps out before the template (K7). A matrix key inside a matrix grows it, the cursor going to the new cell (K6, K22). The power key starts in the exponent with no ans (K15). Tab and Shift+Tab do nothing, and a computer's `/` and `^` type text (K21). With Line on the three-box key types `dms(` (K17). ▶ from a log's base or a root's index goes to the value (our guess).
  - Earlier guesses, replaced by the line above (check 2 part K): what the power key shows on an empty line (CASSim types `ans^`, as the other operators do; check row K18); template input as the starting mode and how the Line key shows it; the cursor's first box and its order through each template; whether ▲ and ▼ move between a template's boxes; what Backspace does beside a template; how an entry made of templates reads in line input.
- **Views** (SDD-15): Handheld shows the skin: the device drawn at its own proportions (the 320 by 528 screen, the icon panel, the hard keys and keypad), scaled to fit the window, with the device's screen layout inside (menu bar, toolbar, work area with the entry line as its last line, soft keyboard, status bar; `ui/skin.py`). Tablet is the same device with the keys beside the screen. Computer shows the work area wide, with the keypad as a panel. All of them work with touch, mouse and keyboard: the ClassPad is a stylus device.

## 5. Graph & Table (release 1)

The app is built over `cassim.graph` (scene, sampling and analysis), which imports only `core.values`. It provides:

- the Graph Editor: `y1…` on five sheets of 20 entries, y=, r=, parametric and x= types, inequalities and shading, with drawing turned on and off per entry;
- View Window, Zoom, Trace, and the Table with its settings and summary table;
- G-Solve: x-Cal/y-Cal, Root, Min, Max, fMin, fMax, y-Intercept, Intersection, Integral (∫dx), Inflection, Distance and π∫f(x)²dx (Distance, π∫f(x)²dx, ∫dx Root and ∫dx Intersection greyed, not built);
- two windows, with Graph & Table in one half and Main in the other. `y1(…)` can be used in Main (the activity books do this);
- drag and drop of an expression from Main to the Graph Editor (Could within release 1).

### 5.1 From emulator check 2 (2026-12-04, parts I and J)

What the ClassPad emulator showed, and CASSim now does:

- **Window.** The half-screen Graph window is 308 by 184 device dots whatever CASSim's view; the default is x -7.7 to 7.7, y -4.6 to 4.6, dot 0.05, scales 1, tθ 0 to 2π step π/60. View Window has xmin, max, scale, dot; ymin, max, scale, dot; tθmin, max, step. Original returns to the window last set there. Scales are drawn and saved with the document.
- **Zoom.** Box (a solid rectangle in the pointer colour; a tap ends it), Factor (xFactor, yFactor), Zoom In, Zoom Out, Auto (x kept, y fitted with no padding), Original, Square (x widened to y's dot), Round (both dots rounded about the centres; section 5.6), Integer (308 by 184 dots of 1, scales 10), Previous (swaps), Initialize, and a Quick submenu (Trig, log(x), e^x, x^2, -x^2, Standard) with the emulator's windows and scales (`zooms.QUICK`).
- **G-Solve.** Results to 8 significant digits, 7 for a negative number (`xc=-1.732051   yc=0`). The graph's function at the top left, the command at the right above the readout (fMax and fMin show `Max` and `Min`), the point `(x,y)` by its cross. Nothing found gives an `ERROR!` dialog with `Not Found` (CASSim's own dialog; the device's longer messages are not reused). With two or more graphs, a command picks its graph first (▲ ▼ offer each, drawn in the pick colour; EXE picks); Intersection with two graphs asks nothing and is greyed with one. ∫dx starts with a pointer for Lower, then Upper; a typed number opens Enter Value; the readout is `Lower=…   Upper=…` over `∫dx=…`, and the shading stays through later commands until the window changes. An answer stays when the editor is used or a graph edited, until a graph is drawn again or the window changes.
- **Trace.** Two dots a press (0.1 in the default window); ▲ ▼ change graph; a typed number opens Enter Value with x-value; taps and drags on the graph do nothing.
- **Table.** Table Input starts at 1, 5, 1. A cell holds six characters, sign and point included, a million or more in the two-digit ᴇ form (`1.0ᴇ+6`); the foot gives the selected value to 15 digits with no name; the function shows above the heads. A number typed on an x cell replaces that row's x; the wheel scrolls rows without moving the selection; a drag selects the cell where it ends.
- **Sketch.** Cls, Plot, Line, Text, Tangent, Normal, Inverse, Circle, Vertical, Horizontal, all built, drawn in green. Plot's point is a tiny dot; Plot and the pointer tools take a typed number (Enter Value). Tangent and Normal start with a pointer and draw on EXE, writing `y=x-3` (no `1·`). A new window keeps every sketch but a Line segment, and samples Inverse again.
- **Catalog.** Forms All, Func, Cmd, Sys, User (User: the functions defined); letter pages A-F, G-L, M-R, S-X, Y Z *. The order ignores case and a leading space, sorts subscripts as letters before letters, and puts names starting with a symbol or Greek letter in the `*` group in the device's order; All leaves out the symbol-led names other than the operators (`∠( √( Σ(`, `° ⇒ π ∞`, `x̄ p̂` …), which only their own Form lists (check 4, P1). A letter scrolls the whole list and selects its first name. Commands are typed with a space after them (`Define `, `DelVar `; not `DispStat`); system variables with nothing after them. Form, letter and selection are kept through other keyboards.
- **Advance keyboard.** Every key types: aₙ, bₙ, cₙ, `₊₁`, `₊₂`, n, rSlv; the transform keys type their functions' line forms (`fourier(`, `laplace(`, `gamma(`, `delta(`, `heaviside(`…), which CASSim cannot work out yet. `sequences.as_calls` turns aₙ₊₁ and a₁ into `a(n+1)` and `a(1)` before calculating.

### 5.2 From Simon's check of the testing build (2026-12-05)

- **Each window has its own menu bar and toolbar**, as in check 2's screenshots and the user's guide (pp. 95-96): the active window (the Graph Editor, the graph or the table; a tap or a toolbar button makes one active, and the app opens with the Graph Editor active) decides them. Graph Editor: `⚙ File Edit Type ◆`, buttons Draw, Summary table, Table, y=Type, View Window, Table input. Graph: `⚙ Edit Zoom Analysis ◆`, buttons Graph Editor, Dynamic Graph, Table, View Window, Box, Zoom auto, Trace, then ▶ to a second page (Root, Max, Min, Table input, Summary table, Zoom in, Zoom out; check 3, O6). Table: `⚙ Edit T-Fact Graph ◆`, buttons Graph, G-Plot, Graph Editor, View Window, Table input. The menus are data (`menus.GRAPH_MENUS`); what is not built is greyed. Computer view shows the active window's menus after CASSim and Doc, and every button of the window as a labelled button. Still different: Summary table, Dynamic Graph, G-Plot, Graph Memory, Picture, Draw Shade, the other types and the Edit menus' cut and paste items are greyed.
- **Axis labels.** Graph Format's Labels (on by default, user's guide p. 36) draws `x` at the right end of the x axis, `y` at the top of the y axis and `O` by the origin; ⚙ ▸ Graph Format turns it off, and a document keeps it (`graph_table.graph_format`). Graph Format's other settings (axes numbers, grid) are not built.
- **Style Settings** (user's guide p. 98): the line sample at the end of a Graph Editor line opens it, with Graph Plot (Normal, Thick, Broken Thick, Dot Plot Type, Thin) and Line Color (Black, Blue, Red, Magenta, Green, Cyan, Yellow; White, Auto and Clear greyed); the graph is drawn in that style and colour, and the document keeps them. The order is the device's (check 3, O2); the device opens Graph Plot Type and Color Settings as their own dialogs, which CASSim shows as lists, and Computer view adds the greyed Character Color and Area Color rows.
- **Trace keeps the keys.** A menu that closes gives the focus back to the Graph Editor's text field; that focus used to end Trace and give the arrow keys to the field. Now only a tap on a Graph Editor line ends Trace or puts a G-Solve answer aside, so ◀ ▶ (the computer's and the skin's) move along the graph or to the next answer and ▲ ▼ change graph, however many times they are pressed. With the graph active and nothing on it (a G-Solve that found nothing), the cursor keys pan the view a scale mark a press (check 3, O19) rather than move the Graph Editor's line.

### 5.3 Dialogs on the device's screen (Simon, 2026-12-05, check CCP2; decision 0047)

- **Where.** In Handheld and Tablet views View Window, Table Input, Factor, Enter Value, Sketch's Text, Style Settings, Graph Format and the Interactive menu's dialogs open on the device's screen, over the menu bar, toolbar and work area, with the soft keyboard free below them (the device's View Window and Table Input, `classpad-shots/I0-default-window-top.png`, `I13-table-input-default.png`). They are the shared `ScreenForm`, drawn by `cassim.app.screen_form.draw` (SDD-15 section 9.6), so a phone or tablet keeps its own keyboard down. Computer view keeps Flet's dialogs; a dialog open on the screen when the view changes to Computer opens there with what was typed. Basic Format stays Flet's in every view for now: its greyed boxes (the settings not built) need a greyed box in `ScreenForm`.
- **Buttons, in the device's order:** OK, Cancel, and View Window's Default third (check 2, I0); the dialog is as tall as its rows and centred in the room, where the device's fills it (a difference, not a choice).
- **Keys.** Every key of the device goes to the dialog while it is open, ahead of a lesson's gate (the one place keys enter, `ClassPadApp.press`; a computer's keys, `on_key`): a typing key types in the focused box (its text selected when the focus arrives, so typing replaces it), ◀ ▶ move the cursor, ▲ ▼ go to the box above or below (or change a choice), ⌫ and Clear delete, Esc is Cancel, Shift gives the second functions, Keyboard shows or hides the soft keyboard (the dialog takes the room). **EXE goes on to the next box**, as the device's does in View Window (check 2, FU3a), and on a button presses it; a computer's Enter is OK and Tab and shift+Tab go round the boxes and buttons (SDD-15 section 9.6). A tap on a box moves to it; a second tap on the focused box puts the cursor at its end.
- **Lessons.** View Window and Table Input report each change of a box to the lesson (`LessonRun.filled`), so a `Fill` is done when its box holds the step's value, and Show me types into the boxes on the screen (`ScreenForm.set`). The box a step wants, then OK, has the lesson's ring, as its keys do. A value the same number as the step's (`-5.0` for `-5`) will do. **The CCP2 report**, "the view window wouldn't close when I pressed OK", was the lesson keeping View Window open until each box held the step's value: its hint went only to the Tutorials panel, which Flet's dialog covered, so OK seemed to do nothing. The hint is now shown in the dialog too, and the dialog no longer covers the panel. Outside lessons OK always closed it.

Still CASSim's guesses [TBC], for the next emulator check: a table cell below 0.001 in the ᴇ form, and a negative ᴇ cell with two digits; the foot's 15 digits for every value; one row a wheel notch; EXE in Trace does nothing; typing on a table's y cell opens nothing; Text is a tap then a dialog; Circle is a centre tap then an edge tap; Quick Trig in Grad uses 100; View Window's changed dot with an unchanged max moves the max; Round rounds x to the dot's decimal place; the history shows `a(n)` where the device shows aₙ; rSolve's answer is written `{a(n)=2^(n-1)}`.

### 5.4 From emulator check 3 (2026-12-10) and the tutorials check (CT9-CT27)

- **EXE does not draw.** EXE in the Graph Editor stores and ticks the line and selects the next one; View Window's OK draws the axes in the new window but not a line stored since; the draw button, a tap on the graph, ReDraw, a zoom or an Analysis command draws (`GraphTable.picture`; O16, CT17, CT19, CT26). The graph's Edit ▸ Clear All asks `Are you sure?` and blanks the graph till the next draw; the editor keeps its lines (O11).
- **Menus.** No Undo/Redo in Graph & Table's Edit menus; Select All in all three (O10). The graph's ◆ has no Built-In (O12).
- **From check 6 (AV12, AV14, AV15).** The Graph Editor's Built-In types a general formula at the cursor. T-Fact's Insert and Add both copy the selected row, above and below. G-Plot draws the table's rows as square points until the graphs are drawn again. The Summary Table (`summary_table.py`, `ui/summary_view.py`) covers the View Window with no questions asked. The Graph Editor has five sheets (AV13; `ui/graph_sheets.py`): the lines' numbers go on from sheet to sheet, only the front sheet is drawn, and a tap on its tab names it. Save and Open Graph Memory (AV17; `ui/graph_memory.py`) keep the lines of every sheet under a name in the document, with no Folder box. Link shows the graph over the table, its pointer on the selected row, where the Graph Editor was. **Ours, not seen on the device:** a sheet drawn as soon as its tab brings it to the front, Edit ▸ Clear All emptying all five sheets, the question before Open Graph Memory loses a line or Save replaces a name, a Summary Table column of `Undefined` at a gap or a corner, the cursor going on to the next graph past the top and bottom rows and the foot's words between two places. The arrows for f are curves, where the device draws right-angled hooks: they show concavity. **Not built:** Trace along a linked table's values (the table keeps the cursor keys).
- **Table.** Table Input's OK keeps the range without showing the table; the Table button shows it, with the first x selected (CT20). A negative ᴇ form keeps one significant digit to fit six characters (`-2ᴇ-8`, `-1ᴇ+9`; N1).
- **Trace, G-Solve, Sketch.** Trace's EXE leaves the point with its `(x,y)` (N3). The graph G-Solve offers is yellow in its own style; the device also makes it flash, which CASSim does not yet (N4). Sketch ▸ Text asks `Input Text` first, then a tap places it (N6). With the y axis off screen, `y` stays at the top of the nearer edge (O15).
- **Main.** The error dialog is titled `ERROR!` (M5). Standard mode's near fraction is within 10⁻¹⁵ (M1). factor puts the higher degree first and a + before a − (`(x+y)·(x-y)`, `(x²+x+1)·(x-1)`; M3). The Catalog's All leaves out User (L1). An Action menu item types its text: ∫ gives `∫(`, not the template (CT16).
- Main's history selection and Math1's `{■` template were left for the next round (section 5.5).

### 5.5 The second round on check 3 and the tutorials check (2026-12-11)

Simon chose to follow the emulator on each of these.

- **Main's history selection** (CT10, CT22, CT23, CT25). ▲ from the entry line selects (highlights) the last result, ▲ again its entry, then the result above, and so on; ▼ goes back down to the entry line (`main.moved`). ▶ on a selected entry, or a tap on any entry, gives a cursor at its end; ⌫ on a selected entry empties it in its place; ⌫ on a result and the typing keys do nothing; Clear and Esc leave the selection. EXE on a selected entry calculates that pair again in its place (and those below, as an edit does); EXE on a selected result calculates its entry again as a new pair at the bottom, the selected pair unchanged and the cursor on the empty entry line (check 4, P9). A tap on a result selects it. The toolbar's `0.5⇄½` shows only the selected result as a fraction or a decimal (a 15-digit decimal goes to the simple fraction it rounds, within 10⁻¹²); the Basic Format and `ans` stay. The lessons Fix a mistake and Complex solutions follow. Guesses for check 4: ▲ and ▼ from an entry being changed leave the change; ◀ on a selected entry acts as ▶; typing with an entry selected does nothing; `0.5⇄½` on √2's decimal.
- **Simultaneous equations template** (CT14): Math1's `{■` is a brace of two rows and a box after a bar (`Kind.SOLVE_SYSTEM`); ▼ goes to row 2, ▶ from a row's end to the next box; it is calculated and kept as `solve({…},{x,y})`. The history draws it in that line form, and the key still types `{` with Line on (guesses).
- **Γ and Fourier templates** (N14): the Advance keyboard's Γ key puts in `Γ(□)` (`gamma`, SymPy's Γ: `Γ(5)` is 24, `Γ(1/2)` is √π) and its Fourier key `F□(□)[□]` (variable, expression, then ω), copied as `fourier(t,x,1,1)`; which box is ω and where the fourth argument comes from are guesses. fourier uses the guide's five pairs of constants (n from 0 to 4) and stays unevaluated where SymPy cannot do the integral.
- **Sequence subscripts** (N13): the history keeps `rSolve(aₙ₊₁=2aₙ,a₁=1)` as typed, the engine reads it with calls, and the answer is shown `{aₙ=2ⁿ⁻¹}` (simple powers raised, `·` for `*`); an entry typed with calls is shown with calls.
- **Graph Editor line types** (O7): `y=` sets the type and opens nothing; the ▼ beside it opens the palette of 13 types, three to a row, in the device's order. Only `y=` is built; the rest are greyed (check 4 builds more: section 5.6).
- **Axis numbers and grid** (O14): the graph starts with Axes `Number` (each scale mark's value, under the x axis and left of the y axis; every other one past 16) and Grid `Line`; Graph Format has Axes (On, Off, Number) and Grid (On: dots, Off, Line) before Labels, and a document keeps what differs from the start. The guide's "maximum and minimum value of each axis" for Number is not what the emulator draws.
- **Inequality Plot** (Q10, Simon 2026-12-13): Graph Format's Inequality Plot comes after Grid: Union (the start, check 3, O13) shades each inequality's region; Intersection shades only where every drawn inequality holds, found column by column, in the last inequality's colour (a guess; the guide p. 99). Each region is a pale blend of its line's colour, not the device's 50% checkerboard: see `docs/design/deliberate-differences.md`.

### 5.6 Check 4 (2026-12-11)

Emulator check 4 (`classpad-check4-results.md`, Part P, in the evidence repository); Simon chose to follow the emulator.

- **Axis numbers and grid** (P13): the first mark below 0 (−1 in the default window) has no number on either axis, and the origin's `O` is bold; 0 is not written. The grid is cyan: lines (Line), or 2×2 square dots at each lattice point (On) (`graph_table.GRID_COLOUR`, `GRID_DOT_COLOUR`). The device's lines are about 2 dots wide in full colour; CASSim's are 1 px and faint (Simon, 2026-12-31).
- **Drawing before the engine answers** (2026-12-31): the draw button straight after EXE draws the line when its answer comes (`GraphTable.expect` and `arrived`).
- **Trace with Grid off** (P3): a dotted horizontal line from the y axis to the traced point; none down to the x axis (a guess, check 4 Part Q).
- **Line styles** (P4): Broken Thick's dashes repeat every 9 dots (6 drawn, 3 not); Dot Plot Type is 3×3 squares every 6 dots (`Stroke.pattern`). CASSim measures them along the line; the device counts screen dots, so a steep line's period differs (a guess, Part Q).
- **Catalog's All** (P1): it leaves out the 30 symbol-led names Func, Cmd and Sys list (`catalog_list.NOT_IN_ALL`); the operators stay. No name is in two Forms.
- **The Σ template** (P6) already matched: ▶ goes variable, lower limit, expression; the upper limit is reached by ▲ or a tap.
- **Line types** (P12): choosing a type in the palette changes the selected line's label (`y6` to `r6`, `x8`; an inequality shows its sign, `y9>`), the toolbar's type button shows it, and the empty line EXE moves to takes it; Clear All puts every line back to `y=`. `r=` draws a polar graph in θ from tθ min to tθ max in tθ steps; `x=` is x as a function of y; `y>` `y<` `y≥` `y≤` shade the region above or below in the line's colour, pale, with a dotted boundary for `>` and `<`, and `x>` `x<` `x≥` `x≤` right or left of x = f(y). `xt=` makes the line `xtN:`; its first EXE adds the `ytN:` row below with the cursor in it, EXE there stores yt and moves to the next line, and ▲ ▼ go through both rows; the pair is drawn over t from tθ min to tθ max. A line is defined on the engine under its label in its own variable (`graph_compile`'s `variable`: θ, y or t), so `r6(θ)` works in Main. A document keeps the type and the yt (`expression2`). Only `y◆` is greyed. Trace, G-Solve and the table work on `y=` lines only.
- **Zoom ▸ Round** (P7): both centres kept; x's dot rounded to one significant figure with 154 dots each side; y's dot is (y max − y min)/92 to one figure with 92 dots each side (from the default window y becomes −9.2 … 9.2). The y rule is the simplest fitting the three windows tried (a guess, Part Q).

## 6. Release 2: General Maths apps

- **Statistics:** the Stat Editor (lists), One-Variable and Two-Variable calculations, the regression list, stat graphs (histogram, box plot, scatter), and the Distribution dialogs. Everything uses `cassim.stats` with the school quartile rule (the ClassPad default matches it; "Q1, Q3 on Data" is a setting).
- **Spreadsheet:** over `cassim.sheet` once it takes a dialect (section 3.1). Fill Range, formulas, CAS results in cells, charts.
- **Sequence:** a(n+1), a(n+2) and explicit forms, the table, the graph and the cobweb, and `rSolve`.
- **Financial:** the calculation pages (simple and compound interest, amortisation, and others) and the `cmpd…` functions; sign conventions [TBC].

Later Coulds, not planned yet: Program (ClassPad Basic, as a separate dialect on the runtime interface), Assistant mode, Probability and Python (SRS Q22, if the current OS has it). Geometry is out of scope.

### 6.1 NumSolve, DiffEq-Graph, Conics, Verify and eActivity (built 2026-12-25)

From emulator check 6 (rows AY1 to AY6, in the evidence repository). Each has a model with no Flet (`<name>.py`) and a view (`ui/<name>_view.py`). `ui/box_view.py` (`BoxView`) holds what the ones made of text boxes share: the boxes by name, the device's keys typed into the one with the cursor, the Edit menu, and a lesson's hooks. Verify has a view of its own. Each is part of the document (`document.py`), and adding another means an entry in `ui/app.py`'s application table, `document.dumps`, `ui/tutorials.OTHERS` and `lessons.OTHER_APPS`.

| Application | How it works | Limits, and choices of CASSim's |
|---|---|---|
| **NumSolve** | The equation's letters each get a box. Left − Right is compiled once as a function of the chosen letter; Newton's method starts from the value in its box; where it fails, the nearest change of sign inside Lower and Upper is bisected | The letters are Main's variables: solving stores them, and the result names those that changed (check 7, BE2). Clear a-z is greyed |
| **DiffEq-Graph** | 1st order (slope field), 2nd (phase plane) and Nth order systems. Solutions are Runge-Kutta 4 with step halving, both ways from each start point, and are worked out again as a start point is dragged | At most 60,000 slopes each way a curve, so a rule such as `sin(100000x)` cannot hold the page up; 40 field steps and 12 conditions |
| **Conics** | The six coefficients are found from the equation's values, as fractions where they are exact; the kind, axes and G-Solve's answers come from them, and the curve is drawn from its own parameter | The first window shows the whole curve; each letter of a form has a box. Sketch is not built |
| **Verify** | Each line is compared with the one above: the engine simplifies the difference, and if that does not settle it the two are compared at fixed points | Marks ✓, ✗ or ? (not certain), and gives values where two lines differ. A letter before a bracket is a function (decision 0007), and the note under the line says so; x, y and z multiply (`Syntax.product_letters`). A line with no value at four or more of the points where the other has one is ✗ (check 7, BG2). The engine cancels first, so (x²−1)/(x−1) → x+1 gives no warning about x = 1 |
| **eActivity** | A page of rows: text, calculation or strip. EXE works out a row and every calculation below it; `ans` is the calculation above. A strip holds its application's saved work and opens it in a copy of the view | Built strips: Graph and Graph Editor, Spreadsheet, Notes, Conics, DiffEq-Graph, Financial, NumSolve, Sequence Editor, Verify. A Graph strip borrows the Graph & Table screen (`ui/graph_strip.py`): the application's own work is held and a document saved meanwhile has both. An open strip fills the page (the device uses the lower half) because half a phone's screen is too small. Main's `ans` is put back after a page is worked out; variables are shared |

The guesses still to check on the emulator are rows BE to BI of `simulator-todo.md`.

Also built from check 6, in the applications there before: Dynamic Graph's sliders (`dynamic.py`), Modify (`modify.py`), shading between two graphs, areas between roots and intersections, volume and Distance (`gsolve.py`, `sketch.py`), Trace and the table on polar, parametric and `x=` lines (`traced.py`), 58 more Main commands, ANOVA, the χ² tests and residuals in Statistics, the Spreadsheet's rows and columns, formats, stacked graphs, tests and CSV, bonds in Financial, and the cobweb diagram (`cobweb.py`) and Table to List in Sequence. The help page [Cauchy](../wiki/Cauchy.md) says what each does.

## 7. Milestone slices

Each slice is one or more feature branches, held to the usual `local_ci` and batch rules. The sizes are rough, compared with `devices/scientific` (about 9,100 lines and 2,950 lines of tests).

| Slice | Content | Gate | Size |
|---|---|---|---|
| 8a-1…4 | Dialect split (section 3.1) | Nspire corpus, snapshots and coverage unchanged | L |
| 8c | `corpus/classpad/` from the seed: schema additions, loader and replay, provenance report. Q17 is recorded as decided, with the oracle pending. **Done 2026-12-01**: `corpus/classpad/001_seed.yaml` (106 cases, 21 app cases, all `pending`, provenance `inferred`), `device`, `app`, `confidence`, `source_ref` and `classpad_settings` in `corpus/schema.json` (`validate.py` checks a case's settings against its device's kind), `tools.replay.load_cases(device)`, `tools.corpus_report` | Corpus validates; every case is `pending` | S |
| 8d | ClassPad dialect, Tier 1: syntax, catalogue (solve, diff, ∫, lim, Σ, factor, expand, simplify, approx, combine, propFrac, tExpand and tCollect, dSolve, matrices, vectors, complex, distributions), formatter, errors, settings | Tier 1 manual and inferred cases pass or are strict xfail | L |
| 8e | Main UI: history with cascade, Action and Interactive menus and dialogs, soft keyboard, status bar, Basic Format, Save and Open (SDD-15), skin; Home choice enabled; `cp` bundle | E2E: Methods and Specialist exam-style flows (FR-CPD-005); profile switching | L |
| 8f | Graph & Table (section 5) | Graph snapshots; G-Solve cases | M |
| — | **Release 1**: Main plus Graph & Table on beta.cassim.app (testing), then cassim.app and classpad.cassim.app with 0.3.0 | Simon's check on the testing site | |
| 8g | Emulator check, first pass (section 9) | Cases upgraded or fixed | M |
| 8h | Statistics, Spreadsheet, Sequence, Financial (release 2) | General flows | L |

## 8. Testing

- Corpus replay for `corpus/classpad/` through the same strict-xfail rules (`tests/corpus/`), with a device-aware loader.
- Unit tests for the dialect (lexer edge cases such as single-letter splitting, `|` precedence and the `ans` start rule) and for the formatter (Normal 1 and 2, Fix, Sci, solution lists).
- Device tests for history cascade, Interactive dialogs, keyboard tabs and the status-bar toggles. E2E tests in Playwright for the exam-style flows and for Home → ClassPad → Home.
- Architecture: `tests/test_architecture.py` keeps `classpad` free of other devices. Add "ClassPad" to the proper names in `tests/test_interface_rules.py`, and the skin's colours to its colour homes.
- SRS IDs FR-CPD-* are cited in the tests, and `docs/traceability.md` lists each one until it is covered.

## 9. Emulator check (later)

When the ClassPad emulator software is installed, its licence terms are recorded first (NFR-LEG-006, decision record in the evidence repository). Then a capture brief runs the corpus cases by ordinary use, settling these questions first:

1. The OS version, and any renamed or added apps and menu items (Python).
2. The exact Action and Interactive menu order, and the Interactive dialog fields and defaults.
3. How solutions display: their order, complex roots in Real mode, inequalities, identities, and `No Solution` against `{}`; the `constn(1)` form.
4. Standard mode with decimal inputs, the forms of `dSolve`, `tExpand`, `tCollect`, `propFrac` and partial fractions, and `∫(1/x)` (`ln(|x|)` or `ln(x)`).
5. The Normal 1, Normal 2, Fix and Sci thresholds, and how they behave inside symbolic results.
6. Distribution tails (invTCDf and its relatives), invNormCDf's Center form, and the older three-argument `invNormCDf` the activity books use.
7. When `1/0` gives `Undefined` and when it gives the Division by 0 error; error texts.
8. Typing letters from a physical keyboard: whether `ab` is one variable or a product; which key inserts Euler's e.
9. History after 30 pairs; how the recalculation cascade treats redefinitions.
10. Graph defaults, G-Solve label forms, the One-Variable labels and order, and the Financial page fields and signs.

Where the emulator disagrees with the guide, the emulator wins, and the case's provenance changes to `simulator` with its screenshot in the evidence repository.

## 10. Risks

- **The dialect split is the largest single step**, and it touches `device/`, `doc/`, `sheet/` and `tools/replay.py` as well as `core/`. Staging it with the Nspire corpus as the gate limits the risk, and release 1 needs only stages 1 to 3.
- **The output form is guessed** until the emulator check: about 40% of the seed cases have medium or low confidence in their form. Exact text is never required before then (the comparison is canonical).
- **Touch-first UI cost.** The history cascade, Interactive dialogs and soft keyboard are new UI work with no Nspire equivalent. The open touch and focus questions from the phone run (Tab focus, the hidden text box) apply here as well.
- **The activity books use Geometry and eActivity heavily in Units 1&2.** The Geometry parts of the books will not be reproducible in CASSim, nor will an eActivity that uses a strip not built yet (section 6.1).
