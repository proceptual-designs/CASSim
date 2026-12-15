# Cauchy

> Cauchy is CASSim's own app, styled on the Casio ClassPad II. It is not made or endorsed by Casio, and it is not an approved exam calculator. ClassPad is a trademark of Casio Computer Co., Ltd.

Cauchy is CASSim's Casio ClassPad-style calculator: a simulator of the Casio fx-CP400 ClassPad II for VCE Mathematical Methods and Specialist Mathematics. It has the calculator's **Main** and **Graph & Table** applications, with its menus, keyboards and settings arranged as on the device.

Open it from the Home screen of <https://cassim.app/>, or use its own site, <https://cauchy.cassim.app/>, which opens straight into it.

Cauchy is new (version 0.3.0). CASSim's apps are checked against the calculators they follow, so that using them feels familiar and what students practise carries over to the real thing. Where a screen, keyboard or touch can do something better, CASSim takes the advantage. Some answer forms are still being checked; see [[What works and what does not yet]].

## Main

Type an entry and press **EXE** (or Enter). Each entry and its result stay in the history, and the last 30 are kept.

- **Templates (2D input).** The entry line starts with template input, as on the device. The fraction, root, power, logarithm, nth root and absolute value keys (Math1) and the derivative, integral, limit, sum, product and matrix keys (Math2) put in a template with empty boxes: type in a box, and move on with ▶, or down with ▼, as on the device (Tab does nothing). The integral starts in the expression; tap a bound to fill it, or leave the bounds empty for an indefinite integral. The fraction key puts an empty fraction, cursor in the top, and the power key starts in the exponent (◀ goes back to type the base). x² and x⁻¹ type `^2` and `^(-1)`. The piecewise key (Math3) makes rows of an expression and its condition; press it again inside to add a row. Math1's `{■` key makes simultaneous equations: two rows for the equations (▼ goes to the second) and a box after the bar for the variables (▶ goes to it), worked out as `solve({…},{x,y})`. The Advance keyboard's Γ key gives Γ(□) (Γ(5) is 24) and its Fourier key F□(□)[□]: the variable, the expression, then ω. Tap in the line to put the cursor there; hold to select up to there.
- **Bigger matrices, and degrees, minutes and seconds.** A matrix key pressed with the cursor inside a matrix makes that matrix bigger: the row matrix key adds a column, the column matrix key adds a row, and the 2×2 key adds one of each, so a 3×3 is the 2×2 key twice. The three-box key (Math1) takes degrees, minutes and seconds, 3°5′6″, and gives the angle in degrees alone (617/200, or 3.085 in Decimal); in line input it is `dms(3,5,6)`.
- **Line input.** The keyboard's **Line** key swaps the entry line for a line of text, where the same keys type their line form, such as `diff(` or `log(`; press it again for templates. What is in the line stays. The history shows each entry as it was entered: as maths if made with templates, as typed if made with line input.
- **Changing an entry.** ▲ from the entry line selects (highlights) the last result; ▲ again selects its entry, and further presses go up the history (▼ comes back down). With an entry selected, ▶ puts the cursor at its end, and ⌫ empties it to type it again; typing does nothing while something is selected. A tap on an entry puts the cursor in it straight away. Change it and press EXE: that entry is calculated again in its place, and so is every entry below it. EXE with an entry selected calculates that line again in its place, in the settings now (useful after changing Real to Cplx); EXE with a result selected calculates its entry again as a new line at the bottom, leaving the selected line as it was.
- **0.5⇄½.** The toolbar's first button shows the selected result as a fraction or as a decimal (select it with ▲ or a tap). It does not change Standard or Decimal; with nothing selected it does nothing.
- **Sequences.** The Advance keyboard's `aₙ`, `₊₁` and the Catalog's `a₁` type a sequence's terms with subscripts: `rSolve(aₙ₊₁=2aₙ,a₁=1)` gives `{aₙ=2ⁿ⁻¹}`.
- **`ans`** is the last result. An entry that starts with an operator, such as `*2`, works on it: the calculator writes `ans` in front, as the device does; on the keypad +, −, ×, ÷ and ^ write it at once on an empty line. An empty bracket, as in `sin()`, also means `ans`. An entry with an error shows a message and stays in the entry line to be put right.
- **The keyboards.** Math1, Math2, Math3, Trig, Var, abc, Advance and Number type at the caret, as on the device. **Catalog** lists the commands by name: a letter button jumps along the list, Form chooses functions or commands (All, as on the device, leaves out the names that start with a symbol, such as `√(` and `π`: Func and Cmd list them), and INPUT (or a second tap) types the selected name. On a computer you can type the same entries: `^` and `/` type themselves, `sqrt(`, `pi` for π and `@e` for e.
- **Action and Interactive.** Action puts a command at the caret. Interactive works on the selected part of the entry (or at the caret), asks for anything else the command needs, and calculates.
- **Basic Format.** The status bar shows the settings, for example `Alg Standard Real Rad`. Tap a word to change it, or use **⚙ ▸ Basic Format**. Standard gives exact answers (a typed decimal is read as a fraction) and Decimal gives decimals; Real or Complex chooses the number system; Rad, Deg or Gra is the angle unit.

Some commands are spelt as the ClassPad spells them, not as the TI-Nspire does: `diff(` for a derivative, `∫(` for an integral, `approx(` for a decimal, and in the distributions the standard deviation comes before the mean (`normCDf(-1,1,1,0)`).

## Graph & Table

Choose Graph & Table from the icon panel's **Menu**.

- **The Graph Editor** has lines `y1` to `y20`. Type a function in x and press EXE: the line is stored and ticked and the next line is selected, but nothing is drawn yet. Tap the draw button (the toolbar's first button), or tap the graph, to draw every ticked line; untick a line to hide it at the next draw. Each line can be used in Main too: `y1(2.5)`. Over the graph, Edit ▸ Clear All asks *Are you sure?* and clears the graph until it is drawn again; the Graph Editor keeps its lines.
- **Line types.** The ▼ beside the toolbar's `y=` button opens the device's palette of the 13 line types. Choose one for the selected line: `r=` (polar, in θ), `xt=` (parametric, in t: after EXE a `yt` row appears below for y), `x=` (x in terms of y) and the inequalities `y>`, `y<`, `y≥`, `y≤`, `x>`, `x<`, `x≥` and `x≤` (the region is shaded; a strict one has a dotted edge). The line's name changes (`r6`, `xt7`, `x8`) and the next empty line takes the same type. Only `y◆` is greyed. Trace, G-Solve and the table work on `y=` lines.
- **Graph Format** (⚙) sets Axes (On, Off, or Number: the value of each scale mark), Grid (On for dots, Off, or Line) and Labels (the axes' names). The graph starts as the device's does, with numbers, cyan grid lines and labels; as on the device, −1 has no number and the origin is marked with a bold O.
- **The window.** View Window sets the axes; the Zoom menu has Box (drag a rectangle), Factor, Zoom In and Out, Auto, Original (the window last set in View Window), Square, Round, Integer, Previous, Initialize and the Quick windows. Drag, pinch or use the mouse wheel to move and zoom.
- **Trace** moves along a graph with ◀ and ▶ (▲ and ▼ for the next graph) and shows the point; with Grid off, a dotted line joins it to the y axis. Type a number to go to that x.
- **G-Solve** finds roots, maxima, minima, inflection points, intersections, the y-intercept, y for a given x and x for a given y, and the area under a graph between two bounds. ◀ and ▶ step to the next answer across the window. With more than one graph, choose the graph with ▲ and ▼ and press EXE. For ∫dx, move the pointer to the lower bound and press EXE, then the upper, or type the bounds.
- **Sketch** draws points, lines, text, circles, tangents and normals (with their equations), vertical and horizontal lines and the inverse of a graph.
- **The table** shows x and each drawn graph's values; Table Input sets the start, end and step, and the Table button shows the table. The first x is selected; ▼ walks down the x column and ▶ goes to the graphs' values. Type a number on an x cell to change that row's x.
- **Dialogs.** View Window, Table Input, Factor, Enter Value, Style Settings, Graph Format and the Interactive menu's dialogs open on the calculator's screen in the Handheld and Tablet views, above the soft keyboard, as on the ClassPad. Type into them with the calculator's keys or your keyboard; a phone or tablet does not bring up its own keyboard. Tap a box to move to it; **EXE** goes on to the next box, **Esc** is Cancel, and on a computer **Tab** moves on and **Enter** is OK. On a touch screen the small keyboard button in the dialog lets you type with the system keyboard instead. In the Computer view the dialogs open in the middle of the window. Basic Format still opens in the middle of the window in every view.

## Statistics

Open it from **Menu ▸ Statistics**. The **Stat Editor** shows lists as columns, `list1` to `list6`, three at a time.

- **Entering data.** Tap a cell (or move to it with the cursor keys), type a number or a calculation, and press **EXE**: the result goes in the cell and the cursor moves down. The selected cell's entry shows faintly in the edit line, and what you type replaces it, as on the ClassPad; press **EXE** alone to keep it, or **Backspace** (or tap the edit line) to change it. A decimal you type stays a decimal (`1.5`), while a calculation is worked out as in Main (`1/3+1` gives 4/3). The lists are ordinary variables, so `list1` works in Main and a list made in Main shows in the editor (Main turns its decimals into fractions, so 2.1 shows as 21/10).
- **Naming a column.** Tap the name at the top of a column and type a name: an existing list opens in that column (even one already shown in another column), and a new name starts an empty list.
- **Cal▶.** Tap `Cal▶` at the foot of a column and type a formula such as `list1^2`: the whole column is filled from it.
- **Edit** sorts a column, deletes a cell or inserts one (it holds `Undefined` until you type in it), empties a column (its name stays), deletes a list, and clears everything (Clear All). **Close List** leaves the column empty with no name; the list is kept, and typing its name in a name cell shows it again.
- **Calc** works out **One-Variable** and **Two-Variable** statistics and eleven regressions (linear, med-med, quadratic, cubic, quartic, logarithmic, exponential, ab-exponential, power, sinusoidal and logistic), with a frequency list if you choose one. Quartiles are the median of the lower and upper halves, as the ClassPad works them out by default. When several values are modes, each has its own `Mode` row. Linear Reg's form (`y=a·x+b` or `y=a+b·x`) is chosen on its results and remembered. Results show up to 8 digits; a tiny or huge one is in ᴇ form in the same width (`7.15ᴇ-509`). Lists of different lengths give **Invalid Dimension**, and a list holding a variable such as `x` gives **Undefined Variable**. **Copy Formula** puts a regression's equation in a Graph & Table line, so `y1(23)` works in Main. **DispStat** shows the last results again.
- **Stat graphs.** **SetGraph ▸ Setting...** (or the toolbar's Set StatGraphs button) sets up nine StatGraphs: whether each is drawn, its type (Scatter, xyLine, NPPlot, Histogram, MedBox, NDist or Broken), its lists, a frequency list and the mark. Choose a StatGraph at the top to set that one. The SetGraph menu ticks a StatGraph on or off. The draw button draws every StatGraph that is ticked under the editor, in a window that fits the data. A histogram asks for **HStart** and **HStep** first. A MedBox can show outliers. After a regression, **Previous Reg** on the SetGraph menu is ticked and its curve is drawn with the StatGraphs until you untick it. In the Handheld and Tablet views the ✕ at the right of the menu bar closes the graph (**Esc** does not, as on the ClassPad); in the Computer view **Esc** or the Close graph button does.
- After a regression, **OK** on its results draws the data with the fitted curve.
- **Calc ▸ Distribution** works out a probability from 16 distributions: normal, Student's t, χ², F, binomial, Poisson, geometric and hypergeometric, each as a PD (one value) or a CD (from Lower to Upper). **Calc ▸ Inv. Distribution** goes the other way: inverse normal (with Left, Right or Center tails), t, χ², F, binomial, Poisson, geometric and hypergeometric. In the Handheld and Tablet views Calc opens a wizard on the screen, as on the ClassPad: choose the **Type** (Test, Interval, Distribution or Inv. Distribution) and the command and press **Next >>**, fill in its boxes (they start empty, apart from σ 1 and μ 0) and press **Next >>** again for the results; **<< Back** goes back a page and keeps what you typed. In the Computer view each page is a dialog with OK. **Draw** shows the distribution with the region shaded under the editor; a PD's bars show its x with a trace cursor.
- **Calc ▸ Test** and **Calc ▸ Interval** work the same way. Choose the command and whether your data are in a list (**List**) or typed as values such as x̄ and n (**Variable**), then fill in the boxes. Commands that take no list (the proportions' commands and Linear Reg t-Test) do not show List and Variable. The tests are the one- and two-sample Z and t tests, the one- and two-proportion Z tests, Linear Reg t-Test and Two-Sample F-Test. A test's **Draw** shades its p-value. The intervals are the one- and two-sample Z and t intervals and the one- and two-proportion Z intervals; C-Level is typed as a decimal, so 0.95 for 95%.
- The lists and the StatGraph settings are kept in the document.

Not built yet: Graph Function, zooming and tracing a stat graph, the χ² tests and the ANOVAs, Copy Residual, and CSV.

## Sequence

Open it from **Menu ▸ Sequence**. The **Sequence Editor** has two tabs.

- **Recursive** has the lines `aₙ₊₁`, `bₙ₊₁` and `cₙ₊₁`, each with its first term under it (`a₀=0`). Type a formula such as `2aₙ+1` (the **n,aₙ** menu types `n`, `aₙ`, `bₙ` and `cₙ`) and press **EXE**: the line is stored and ticked, and the cursor moves to its first term, highlighted so that a number types over it. **Type** changes the kind of recursion: `aₙ₊₁` from `a₀` or from `a₁`, or `aₙ₊₂` from `a₀` and `a₁` or from `a₁` and `a₂`. A line can use the others' terms, so `aₙ₊₁=aₙ+bₙ` and `bₙ₊₁=naₙ` step together.
- **Explicit** has `aₙE`, `bₙE` and `cₙE`, formulas in n such as `n^2-2`.
- **The table.** The toolbar's table button shows the ticked lines' terms under the editor, from n = 1 to 5; **Sequence Table Input** changes the first and last n. The **◆** menu chooses the kind of table: an ordered pair table, or one that checks the sequence, with `Dfrn` (arithmetic: each term less the one before), `Quot` (geometric: each term over the one before), `Dfrn` and its `Quot` (progression of difference) or `Sum` (Fibonacci: each term plus the one before). Tap the table to move around it with the cursor keys.
- **The graph.** The Connect button joins the terms with lines, and the G-Plot button draws them as points, where the editor was, with the table under the graph. The graph fits the terms until you set **View Window**; **Zoom Auto** fits them again. **Esc** brings back the editor.
- **Edit ▸ Clear All** empties both tabs; **◆ ▸ Clear Sheet** empties the tab shown. The lines are kept in the document.
- The Sequence RUN window is Main: `rSolve(aₙ₊₁=aₙ+2,a₁=1)` and `Σ(n^2+2n-1,n,2,10)` work there.

Not built yet: the cobweb diagram, Σdisplay, Set Sequence, Table to List and Link Trace.

## Spreadsheet

Open it from **Menu ▸ Spreadsheet**. The sheet has columns A to BL and rows 1 to 999.

- **Entering data.** Tap a cell (or move to it with the cursor keys), type in the edit box above the grid and press **EXE** or ✓: the cell is stored, the sheet is worked out again, and the cursor moves down. On the keypad, the first key typed on a selected cell replaces what it holds. ✗ (or **Esc** on a computer) puts the cell's entry back. The line under the grid names the selected cell and shows its value.
- **Text and calculation cells.** A new cell is a text cell: a number there is a value, and anything else is text. The toolbar's first button makes the selected cells calculation cells, which work their entry out (`2^3` shows 8).
- **Formulas** start with `=` in either kind of cell: `=A1+B1`, `=mean(B1:B3)`. A range such as `A1:B3` is a list read down each column in turn. A result that is not a whole number shows as a decimal (`=mean(B1:B3)` of 2, 4 and 1 shows 2.33333), but a formula that uses the cell gets its exact value. While you type a formula, tapping a cell types its name. A missing closing bracket is put in for you. A formula with a syntax error, such as `=1+`, is refused with an Invalid Syntax message and the cell keeps what it held. A cell that refers to itself, and a cell that uses it, shows `#REF`; a cell whose formula cannot be worked out, or that uses such a cell, shows `#ERR`.
- **References.** `A1` is relative: copied one cell down it becomes `A2`. `$A$1` stays as it is, and `$A1` and `A$1` keep their column or their row.
- **Calc** types the cell functions `row`, `col`, `count` and `cellif`, and the list functions such as `mean`, `sum` and `stdDev`, into the edit box. `count(A1:A5)` counts every cell of the range, empty and text cells too; the list functions leave empty cells out.
- **Edit** has Cut, Copy and Paste (one cell copied pastes into every cell of a selected range), Delete ▸ Cells, Select ▸ Goto Cell and Select Range, and Fill ▸ **Fill Range** (a value or formula into a range) and **Fill Sequence** (an expression such as `x^2` for x from Low to High, down a column). Drag across cells to select a range.
- **File ▸ Recalculate** works the sheet out again, as opening the app does. The cells are kept in the document.
- **Graph** draws the selected cells in a graph window under the sheet: Line, Scatter, Column, Bar, Pie, Histogram and Box Whisker. Each column is a series (Column Series), or each row (Row Series). Scatter takes the first series as x and plots each other one against it; Pie and Histogram use the first series; Box Whisker draws a box for each. On a computer, **Close graph** closes it.
- **Calc ▸ One-Variable, Two-Variable and Regression** work on the selected columns, as Statistics' do: one column (and a second for frequencies) for One-Variable, two (and a third for frequencies) for the others. A regression is drawn over the data's scatter.

Not built yet: the stacked graphs, dragging a graph's points, the graph window's own menus, Calc's Test, Interval and Distribution and its result output to the sheet, Import and Export, Insert and Delete Rows and Columns, Sort and Search, cell styles and number formats (and the toolbar's fraction and decimal switch), and the Cell Viewer.

## Financial

Open it from **Menu ▸ Financial**. It starts with a list of its calculations; tap one to start.

- **Pages.** Each calculation chosen from **Calc(1)** or **Calc(2)** opens a new page after the one you are on, and any pages after that one go. The toolbar's ◀ and ▶ move between pages. A new page starts with the values of the boxes it shares with the page before (the setting for this is in ⚙ ▸ Financial Format).
- **Boxes.** Type a number or an expression (`120/2`, a variable) in a box; **EXE** moves to the next one. A box with a button beside it can be worked out: tap its button (or **Solve** below the boxes while the cursor is in it) and it is worked out from the others. Money paid out is negative, money received positive. If a box the value needs is empty, a line under the boxes (and the Help tab) says so. A value that cannot be worked out shows `Undefined` (a selling price at a 100% margin) or `Error` (a payback period that is never reached) in its box.
- **Calc(1):** Simple Interest (SI and SFV), Compound Interest (any one of N, I%, PV, PMT and FV), Cash Flow (NPV, IRR, payback period and NFV of a list of cash flows, such as `{-1000,500,600}` or a list's name), Amortization (balance, interest and principal of payments PM1 to PM2), Interest Conversion (effective and nominal rates), Cost/Sell/Margin, Day Count (days between two dates, or a date from a count) and Depreciation (straight-line, fixed-percentage, sum-of-the-years'-digits and declining-balance).
- **Calc(2):** Break-Even Point, Margin of Safety, Operating, Financial and Combined Leverage, and Quantity Conversion.
- **Format and Help.** Each page has a Format tab with the settings it uses (days in the year, payments at the start or end of each period, the odd period, profit as an amount or a ratio) and a Help tab saying what the box the cursor is in holds. **⚙ ▸ Financial Format** sets what a new page starts with, and the date format.
- **Edit** has Delete Page (the next page shows, or the list of calculations after the only page), Clear Page and Clear All (it asks first, then goes back to the list of calculations). The pages are kept in the document.
- **Main's commands.** Action and Interactive ▸ Financial type the same calculations as commands: `cmpdPmt(60,6,20000,0,12,12)`, `cashNPV(5,{-1000,500,600})`, `dayCount(1,1,2026,12,25,2026)`. They use payments at the end of each period and a 365-day year, whatever the Financial app's Format says.

Not built yet: Bond Calculation and the bond commands, and the odd period's effect when N is worked out.

## Tutorials

**CASSim ▸ Tutorials** puts a lesson beside the calculator, which goes to Handheld view while it is on. On a phone or in a narrow window the calculator keeps its full size and the lesson slides in over its screen from the right, down to the soft keyboard: tap **❯** to slide it away and the tab at the right edge to bring it back. There are 18 lessons:

- **Getting started:** setting up for your course from the status bar, a first calculation, the last answer, fixing a mistake, storing a value, and finding solve in the Action menu.
- **Methods and Specialist:** solving an equation, defining a function, expanding and factorising, simultaneous equations, differentiating and finding a gradient, a definite integral, graphing a function and setting the window, a turning point and the intercepts with G-Solve, where two graphs meet, a table of values, normal and binomial probabilities, and (Specialist) complex solutions.

How they work:

- **Guide me** takes one step at a time: the key, keyboard, status bar word or toolbar button to use next has a ring round it, and anything that is not the step's does nothing but show a hint. Typing is free, by the calculator's keys or the computer's, and so is typing in View Window's and Table Input's boxes, which open on the calculator's screen beside the lesson; the box to fill, then OK, has the ring. OK waits until the boxes hold what the step asks for, and the dialog says which box to change.
- **Show me** plays the lesson for you, and **Test me** sets a problem and checks your answer.
- The keys a step names are drawn like keys, and the screen it expects is drawn as the calculator draws it. The lesson keeps its size as you go, with its buttons at the bottom; drag the grip in its bottom-right corner to make it wider, narrower, taller or shorter.
- A lesson works in a document of its own. Your work is put aside when a lesson starts and comes back when you press **End**.
- The first four lessons' keys have been checked against the ClassPad II; the others not yet.

## Views, documents and settings

- The **Computer**, **Tablet** and **Handheld** views are as in the other apps (see [[The views|The two views]]). Handheld and Tablet draw the calculator with its screen, icon panel and keys, and everything works by touch, mouse or keyboard.
- **Open**, **Save** and **Save as** keep your work by name on this device; **Import** and **Export** use `.cassim` files (Export names them `homework.c.cassim`, the `c` for Cauchy). A document keeps the settings, the Main entries, the Graph Editor and the window, and your work comes back after a reload. **Share link…** puts a small document in a link: whoever opens it gets the same settings, entries and graphs, and nothing is sent anywhere. Opening a link asks first, because it replaces what is open. For a document too big for a link, the app says to use Export file… instead.
- **CASSim ▸ Appearance…** changes the theme for every app.

## Not built yet

- The other applications (Geometry and the rest), and Financial's Bond Calculation. In the Spreadsheet, the stacked graphs, Calc's tests, and the list commands Main does not have yet (mode, Q1, Q3, percentile, prod, cuml, ⊿list, percent and sequence, greyed in Calc's List-Statistics and List-Calculation). In Statistics, the χ² tests and the ANOVAs (greyed in Calc ▸ Test's list).
- The Catalog's Program commands (greyed there), and working out the Advance keyboard's other transforms (the inverse Fourier transform, Laplace and its inverse, delta and Heaviside).
- Graph & Table's `y◆` line type (greyed in the line-type palette), the Graph Editor's other sheets, Link Trace, the summary table, and G-Solve's Distance, π∫f(x)²dx, ∫dx Root and ∫dx Intersection.

Greyed menu items are on the device but not in CASSim yet. The [[Roadmap]] says what is coming.
