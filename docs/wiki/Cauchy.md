# Cauchy

> Cauchy is CASSim's ClassPad-style calculator, styled on the Casio ClassPad II. It is not made or endorsed by Casio, and it is not an approved exam calculator. ClassPad is a trademark of Casio Computer Co., Ltd.

Cauchy currently has the calculator's **Main**, **Graph & Table**, **Statistics**, **Sequence**, **Spreadsheet**, **Financial**, **NumSolve**, **DiffEq-Graph**, **Conics**, **eActivity**, **Program** and **Verify** applications, with its menus, keyboards and settings arranged as on the device.

Open it from the Home screen of <https://cassim.app/>, or use its own site, <https://cauchy.cassim.app/>, which opens straight into it.

Cauchy is new: version 0.3.0 brought Main and Graph & Table, and version 0.4.0 the Statistics, Sequence, Spreadsheet and Financial applications. NumSolve, DiffEq-Graph, Conics, eActivity, Verify and Program are on the beta site first, and come with the next version. CASSim's apps are checked against the calculators they follow, so that using them feels familiar and what students practise carries over to the real thing. Where a screen, keyboard or touch can do something better, CASSim takes the advantage. Some answer forms are still being checked; see [[What works and what does not yet]].

## Main

Type an entry and press **EXE** (or Enter). Each entry and its result stay in the history, and the last 30 are kept.

- **Templates (2D input).** The entry line starts with template input, as on the device. The fraction, root, power, logarithm, nth root and absolute value keys (Math1) and the derivative, integral, limit, sum, product and matrix keys (Math2) put in a template with empty boxes: type in a box, and move on with ▶, or down with ▼, as on the device (Tab does nothing). The integral starts in the expression; tap a bound to fill it, or leave the bounds empty for an indefinite integral. The fraction key puts an empty fraction, cursor in the top, and the power key starts in the exponent (◀ goes back to type the base). x² and x⁻¹ type `^2` and `^(-1)`. The piecewise key (Math3) makes rows of an expression and its condition; press it again inside to add a row. Math1's `{■` key makes simultaneous equations: two rows for the equations (▼ goes to the second) and a box after the bar for the variables (▶ goes to it), worked out as `solve({…},{x,y})`; with Line on the key types `solve(`. The Advance keyboard's Γ key gives Γ(□) (Γ(5) is 24) and its Fourier key F□(□)[□]: the variable, the expression, then ω. Tap in the line to put the cursor there; hold to select up to there.
- **Bigger matrices, and degrees, minutes and seconds.** A matrix key pressed with the cursor inside a matrix makes that matrix bigger: the row matrix key adds a column, the column matrix key adds a row, and the 2×2 key adds one of each, so a 3×3 is the 2×2 key twice. The three-box key (Math1) takes degrees, minutes and seconds, 3°5′6″, and gives the angle in degrees alone (617/200, or 3.085 in Decimal); in line input it is `dms(3,5,6)`.
- **Line input.** The keyboard's **Line** key swaps the entry line for a line of text, where the same keys type their line form, such as `diff(` or `log(`; press it again for templates. What is in the line stays. The history shows each entry as it was entered: as maths if made with templates, as typed if made with line input.
- **Changing an entry.** ▲ from the entry line selects (highlights) the last result; ▲ again selects its entry, and further presses go up the history (▼ comes back down). With an entry selected, ▶ puts the cursor at its end, and ⌫ empties it to type it again; typing does nothing while something is selected. A tap on an entry puts the cursor in it straight away. Change it and press EXE: that entry is calculated again in its place, and so is every entry below it. EXE with an entry selected calculates that line again in its place, in the settings now (useful after changing Real to Cplx); EXE with a result selected calculates its entry again as a new line at the bottom, leaving the selected line as it was.
- **0.5⇄½.** The toolbar's first button shows the selected result as a fraction or as a decimal (select it with ▲ or a tap). It does not change Standard or Decimal; with nothing selected it does nothing.
- **Sequences.** The Advance keyboard's `aₙ`, `₊₁` and the Catalog's `a₁` type a sequence's terms with subscripts: `rSolve(aₙ₊₁=2aₙ,a₁=1)` gives `{aₙ=2ⁿ⁻¹}`.
- **`ans`** is the last result. An entry that starts with an operator, such as `*2`, works on it: the calculator writes `ans` in front, as the device does; on the keypad +, −, ×, ÷ and ^ write it at once on an empty line. An empty bracket, as in `sin()`, also means `ans`. An entry with an error shows a message and stays in the entry line to be put right.
- **The keyboards.** Math1, Math2, Math3, Trig, Var, abc, Advance and Number type at the caret, as on the device. **Catalog** lists the commands by name: a letter button jumps along the list, Form chooses functions or commands (All, as on the device, leaves out the names that start with a symbol, such as `√(` and `π`: Func and Cmd list them), and INPUT (or a second tap) types the selected name. A letter from the Var keyboard is a variable, so `a(b+c)` typed there is `a·(b+c)`; from abc or a computer's keyboard it is a function called a. `x(x+1)`, and y and z, multiply however you type them, unless you have defined a function of that name. (On a ClassPad an x typed on a computer or the abc keyboard is a function's name.) On a computer you can type the same entries: `^` and `/` type themselves, `sqrt(`, `pi` for π and `@e` for e.
- **Action and Interactive.** Action puts a command at the caret. Interactive works on the selected part of the entry (or at the caret), asks for anything else the command needs, and calculates.
- **Basic Format.** The status bar shows the settings, for example `Alg Standard Real Rad`. Tap a word to change it, or use **⚙ ▸ Basic Format**. Standard gives exact answers (a typed decimal is read as a fraction) and Decimal gives decimals; Real or Complex chooses the number system; Rad, Deg or Gra is the angle unit.
- **Assist.** Tap **Alg** in the status bar for the Assistant mode, which shows algebra a step at a time. An entry stays as you typed it: `2x+3=7`, then `ans-3`, gives `2·x+3-3=7-3`, and `simplify(ans)` gives `2·x=4`. A command such as `diff`, `factor` or `solve` is still worked out. **Action ▸ Assistant** has `arrange`, which puts terms in order without collecting them, and `replace`, which puts stored values in place of their letters. Tap **Assist** to go back.
- **Arithmetic on an equation** is done to both sides: `(2x+3=7)-3` gives `2·x=4`. A function goes to both sides too: `√(x=4)` gives `√(x)=2`. An inequality multiplied or divided by a negative number is turned round, and two inequalities the same way round can be added: `(x<2)+(y<3)` gives `x+y<5`.

Some commands are spelt as the ClassPad spells them, not as the TI-Nspire does: `diff(` for a derivative, `∫(` for an integral, `approx(` for a decimal, and in the distributions the standard deviation comes before the mean (`normCDf(-1,1,1,0)`).

## Graph & Table

Choose Graph & Table from the icon panel's **Menu**.

- **The Graph Editor** has lines `y1` to `y20`. Type a function in x and press EXE: the line is stored and ticked and the next line is selected, but nothing is drawn yet. Tap the draw button (the toolbar's first button), or tap the graph, to draw every ticked line; untick a line to hide it at the next draw. Each line can be used in Main too: `y1(2.5)`. Over the graph, Edit ▸ Clear All asks *Are you sure?* and clears the graph until it is drawn again; the Graph Editor keeps its lines.
- **Sheets.** The Graph Editor has five sheets of 20 lines, on the tabs over it: Sheet2 starts at `y21`, Sheet3 at `y41`, and so on. Tap a tab to bring its sheet to the front; only that sheet's lines are drawn, but Main can use the lines of any sheet. Tap the tab in front to give the sheet a name; ◆ ▸ Sheet ▸ Default Name puts `Sheet1` back, and Clear Sheet empties that sheet alone (Edit ▸ Clear All empties all five).
- **Graph Memory.** File ▸ Save Graph Memory keeps all the Graph Editor's lines, on every sheet, under a name in your document; Open Graph Memory puts them back in place of the lines there now (it asks first if any would be lost). Tap the draw button to draw them.
- **Line types.** The ▼ beside the toolbar's `y=` button opens the device's palette of the 13 line types. Choose one for the selected line: `r=` (polar, in θ), `xt=` (parametric, in t: after EXE a `yt` row appears below for y), `x=` (x in terms of y) and the inequalities `y>`, `y<`, `y≥`, `y≤`, `x>`, `x<`, `x≥` and `x≤` (the region is shaded; a strict one has a dotted edge). The line's name changes (`r6`, `xt7`, `x8`) and the next empty line takes the same type. `y◆` shades between two functions: type `{x^2-4,x}|-1<x<2`, the lower function, the upper, then the x values. ◆ ▸ Draw Shade asks for the four parts and writes the line for you.
- **Sliders.** Put letters in a graph, such as `a·x^2+b`, then choose ◆ ▸ Dynamic Graph. Each letter gets a bar from -10 to 10, starting at 1. Drag the knob, tap the track or press ◀ and ▶, and the graph follows. ✕ takes the bars away; the letters keep their values.
- **Modify** (Analysis ▸ Modify) moves a `y=` graph, or changes one number of its formula. The formula shows under the graph: press ◀ or ▶ to take 1 from the whole of it or add 1, and watch the graph. Tap a number to change that one instead, or press EXE to go to the last number and then the one before; tap it again for the whole formula; ▲ and ▼ change graph. The graph as it was stays beside the new one. Modify does not change the Graph Editor: press Copy to keep the new formula, and Esc to stop.
- **Following each type of line.** Trace follows a polar graph by θ, a parametric one by t and an `x=` graph by y, and the table gives each its own column (`θ`, `t` or `y`). In G-Solve, y-Cal takes a θ or a t, and x-Cal an r on a polar graph; the other G-Solve items, and Sketch, work on `y=` lines. Graphs are in the status bar's angle unit (Rad, Deg or Gra), and are drawn again when it changes.
- **Graph Format** (⚙) sets Axes (On, Off, or Number: the value of each scale mark), Grid (On for dots, Off, or Line) and Labels (the axes' names). The graph starts as the device's does, with numbers, cyan grid lines and labels; as on the device, −1 has no number and the origin is marked with a bold O.
- **The window.** View Window sets the axes; the Zoom menu has Box (drag a rectangle), Factor, Zoom In and Out, Auto, Original (the window last set in View Window), Square, Round, Integer, Previous, Initialize and the Quick windows. Drag, pinch or use the mouse wheel to move and zoom.
- **Trace** moves along a graph with ◀ and ▶ (▲ and ▼ for the next graph) and shows the point; with Grid off, a dotted line joins it to the y axis. Type a number to go to that x.
- **G-Solve** finds roots, maxima, minima, inflection points, intersections, the y-intercept, y for a given x and x for a given y, and the area under a graph between two bounds. ◀ and ▶ step to the next answer across the window. With more than one graph, choose the graph with ▲ and ▼ and press EXE. For ∫dx, move the pointer to the lower bound and press EXE, then the upper, or type the bounds. ∫dx Root and ∫dx Intersection move from one root or intersection to the next, and show both the integral and the area between. π∫f(x)²dx is the volume when the graph turns about the x-axis, with its bounds chosen as for ∫dx. For Distance, tap two points; the distance shows under the graph.
- **Sketch** draws points, lines, text, circles, tangents and normals (with their equations), vertical and horizontal lines and the inverse of a graph.
- **The table** shows x and each drawn graph's values; Table Input sets the start, end and step, and the Table button shows the table. The first x is selected; ▼ walks down the x column and ▶ goes to the graphs' values. Type a number on an x cell to change that row's x. **T-Fact** deletes the selected row, or puts a copy of it above (Insert) or below (Add) for you to type over. **Graph ▸ G-Plot** draws the table's rows as points; draw the graphs again to get the curves back. ◆ ▸ ReTable makes the table from Table Input again.
- **The Summary Table** (the toolbar's Summary table button) shows how a `y=` graph behaves across the View Window: a column for each end, turning point and point of inflection, with x, f'(x), f''(x) and f(x), and between them the signs of f' and f'' and an arrow for the way f goes. Move around it with the cursor keys; the line at the foot gives the value in full, or says it in words, such as *f is increasing, concave down*. Past the top or bottom row is the next ticked graph. A place where the function or its derivative does not exist shows `Undefined`. After changing the View Window choose ◆ ▸ ReTable.
- **Link** (◆, in either table) puts the graph above the table, with a pointer at the selected x (on a sign of the Summary Table, half way between the columns beside it). Move the cursor and the pointer follows. Choose Link again to end it.
- **Built-In** (the Graph Editor's ◆) types a general formula such as `a·x^2+b·x+c` for you, ready for Dynamic Graph.
- **Dialogs.** View Window, Table Input, Factor, Enter Value, Style Settings, Graph Format and the Interactive menu's dialogs open on the calculator's screen in the Handheld and Tablet views, above the soft keyboard, as on the ClassPad. Type into them with the calculator's keys or your keyboard; a phone or tablet does not bring up its own keyboard. Tap a box to move to it; **EXE** goes on to the next box, **Esc** is Cancel, and on a computer **Tab** moves on and **Enter** is OK. On a touch screen the small keyboard button in the dialog lets you type with the system keyboard instead. In the Computer view the dialogs open in the middle of the window. Basic Format still opens in the middle of the window in every view.

## Statistics

Open it from **Menu ▸ Statistics**. The **Stat Editor** shows lists as columns, `list1` to `list6`, three at a time.

- **Entering data.** Tap a cell (or move to it with the cursor keys), type a number or a calculation, and press **EXE**: the result goes in the cell and the cursor moves down. The selected cell's entry shows faintly in the edit line, and what you type replaces it, as on the ClassPad; press **EXE** alone to keep it, or **Backspace** (or tap the edit line) to change it. A decimal you type stays a decimal (`1.5`), while a calculation is worked out as in Main (`1/3+1` gives 4/3). The lists are ordinary variables, so `list1` works in Main and a list made in Main shows in the editor (Main turns its decimals into fractions, so 2.1 shows as 21/10).
- **Naming a column.** Tap the name at the top of a column and type a name: an existing list opens in that column (even one already shown in another column), and a new name starts an empty list.
- **Cal▶.** Tap `Cal▶` at the foot of a column and type a formula such as `list1^2`: the whole column is filled from it.
- **Edit** sorts a column, deletes a cell or inserts one (it holds `Undefined` until you type in it), empties a column (its name stays), deletes a list, and clears everything (Clear All). **Close List** leaves the column empty with no name; the list is kept, and typing its name in a name cell shows it again.
- **Calc** works out **One-Variable** and **Two-Variable** statistics and eleven regressions (linear, med-med, quadratic, cubic, quartic, logarithmic, exponential, ab-exponential, power, sinusoidal and logistic), with a frequency list if you choose one. Quartiles are the median of the lower and upper halves, as the ClassPad works them out by default. When several values are modes, each has its own `Mode` row. Linear Reg's form (`y=a·x+b` or `y=a+b·x`) is chosen on its results and remembered. Results show up to 8 digits; a tiny or huge one is in ᴇ form in the same width (`7.15ᴇ-509`). Lists of different lengths give **Invalid Dimension**, and a list holding a variable such as `x` gives **Undefined Variable**. **Copy Formula** puts a regression's equation in a Graph & Table line, so `y1(23)` works in Main. **Copy Residual** puts each y value less the fitted one in a list from list3 on (On keeps them as `residual`), ready for a residual plot: draw a Scatter of them against the x list. **DispStat** shows the last results again.
- **Stat graphs.** **SetGraph ▸ Setting...** (or the toolbar's Set StatGraphs button) sets up nine StatGraphs: whether each is drawn, its type (Scatter, xyLine, NPPlot, Histogram, MedBox, NDist or Broken), its lists, a frequency list and the mark. Choose a StatGraph at the top to set that one. The SetGraph menu ticks a StatGraph on or off. The draw button draws every StatGraph that is ticked under the editor, in a window that fits the data. A histogram asks for **HStart** and **HStep** first, and suggests round numbers: the calculator's own suggestion divides the range into ninths, so its bars differ until you type the same two numbers. A MedBox can show outliers. After a regression, **Previous Reg** on the SetGraph menu is ticked and its curve is drawn with the StatGraphs until you untick it. In the Handheld and Tablet views the ✕ at the right of the menu bar closes the graph (**Esc** does not, as on the ClassPad); in the Computer view **Esc** or the Close graph button does.
- After a regression, **OK** on its results draws the data with the fitted curve.
- **Trace and Zoom.** While a stat graph is the active window (its frame was tapped last, or it has just been drawn) the menu bar has **Zoom** and **Analysis**; tap the lists to get **Edit** and **SetGraph** back. The Computer view shows them all. **Analysis ▸ Trace** starts on the regression's curve: ◀ and ▶ move along it, and ▼ goes to the data, where they move from point to point. A histogram's Trace reads each bar, and a box plot's the five-number summary. **Esc** ends Trace. **Zoom ▸ Original** brings back the window that fits the data.
- **Calc ▸ Distribution** works out a probability from 16 distributions: normal, Student's t, χ², F, binomial, Poisson, geometric and hypergeometric, each as a PD (one value) or a CD (from Lower to Upper). **Calc ▸ Inv. Distribution** goes the other way: inverse normal (with Left, Right or Center tails), t, χ², F, binomial, Poisson, geometric and hypergeometric. The four discrete inverses also work the answer out for a slightly smaller probability and, when the two differ, show it as `*xInv` under the first (inverse Poisson at prob 1 gives xInv ∞ and *xInv 4 for prob−0.1). In the Handheld and Tablet views Calc opens a wizard on the screen, as on the ClassPad: choose the **Type** (Test, Interval, Distribution or Inv. Distribution) and the command and press **Next >>**, fill in its boxes (they start empty, apart from σ 1 and μ 0) and press **Next >>** again for the results; **<< Back** goes back a page and keeps what you typed. In the Computer view each page is a dialog with OK. **Draw** shows the distribution with the region shaded under the editor; a PD's bars show its x with a trace cursor.
- **Calc ▸ Test** and **Calc ▸ Interval** work the same way. Choose the command and whether your data are in a list (**List**) or typed as values such as x̄ and n (**Variable**), then fill in the boxes. Commands with no such choice (the proportions' commands, Linear Reg t-Test, the χ² tests and the ANOVAs) do not show List and Variable. The tests are the one- and two-sample Z and t tests, the one- and two-proportion Z tests, Linear Reg t-Test, Two-Sample F-Test, the χ² tests and the ANOVAs. **χ² Test** asks for a matrix of counts, typed row by row in square brackets as in Main, or the name of one stored there, and shows the expected counts. **χ² GOF Test** asks for lists of the observed and expected counts and the degrees of freedom. **One-Way ANOVA** takes a list for each group (leave the other boxes Off), and its **Draw** shows a box plot for each. **Two-Way ANOVA** asks for the table's size with the command, then a list for each cell: (1,2) is row 1, column 2, and every cell needs as many values as the others. The other tests' **Draw** shades the p-value. The intervals are the one- and two-sample Z and t intervals and the one- and two-proportion Z intervals; C-Level is typed as a decimal, so 0.95 for 95%.
- The lists and the StatGraph settings are kept in the document.

Not built yet: Graph Function, Box zoom, Sketch and Modify on a stat graph, and CSV.

## Sequence

Open it from **Menu ▸ Sequence**. The **Sequence Editor** has two tabs.

- **Recursive** has the lines `aₙ₊₁`, `bₙ₊₁` and `cₙ₊₁`, each with its first term under it (`a₀=0`). Type a formula such as `2aₙ+1` (the **n,aₙ** menu types `n`, `aₙ`, `bₙ` and `cₙ`) and press **EXE**: the line is stored and ticked, and the cursor moves to its first term, highlighted so that a number types over it. **Type** changes the kind of recursion: `aₙ₊₁` from `a₀` or from `a₁`, or `aₙ₊₂` from `a₀` and `a₁` or from `a₁` and `a₂`. A line can use the others' terms, so `aₙ₊₁=aₙ+bₙ` and `bₙ₊₁=naₙ` step together.
- **Explicit** has `aₙE`, `bₙE` and `cₙE`, formulas in n such as `n^2-2`.
- **The table.** The toolbar's table button shows the ticked lines' terms under the editor, from n = 1 to 5; **Sequence Table Input** changes the first and last n. The **▼** beside the table button chooses the kind of table and makes it at once: an ordered pair table, or one that checks the sequence, with `Dfrn` (arithmetic: each term less the one before), `Quot` (geometric: each term over the one before), `Dfrn` and its `Quot` (progression of difference) or `Sum` (Fibonacci: each term plus the one before). **◆ ▸ Σdisplay ▸ On** adds a `Σaₙ` column after each sequence: the running sum of its terms from the first term (a₀ or a₁), even when the table starts later, or on the Explicit tab from the table's first n; in a Fibonacci table it takes the place of `Sum`. Sequence Table Input takes any numbers and the table checks them when it is made. Tap the table to move around it with the cursor keys.
- **The graph.** The Connect button joins the terms with lines, and the G-Plot button draws them as points, where the editor was, with the table under the graph. The graph uses the **View Window** as it stands; **Zoom Auto** fits it to the terms. With Σdisplay On, a **Type** dialog asks first whether to draw the terms or their sums. **Esc** brings back the editor.
- **Edit ▸ Clear All** empties both tabs; **◆ ▸ Clear Sheet** empties the tab shown. The lines are kept in the document.
- The Sequence RUN window is Main: `rSolve(aₙ₊₁=aₙ+2,a₁=1)` and `Σ(n^2+2n-1,n,2,10)` work there.

- **The cobweb diagram.** The staircase button draws each ticked line as y = f(x) with the line y = x, and a pointer on the x-axis at the first line's first term; ▼ and ▲ (or the toolbar's **Next sequence**) move the pointer to another line. Each **EXE** (or the toolbar's **Step**) draws the next stroke, to the curve and then across to y = x; the pointer's coordinates are at the foot. It needs an `aₙ₊₁` formula in `aₙ` alone, such as `0.5aₙ+2`. **Zoom Auto** fits the window to the steps.
- **◆ ▸ Table to List** stores the table column the cursor is in as a list, under a name you give, for Main or Statistics.

Not built yet: Set Sequence and Link Trace.

## Spreadsheet

Open it from **Menu ▸ Spreadsheet**. The sheet has columns A to BL and rows 1 to 999.

- **Entering data.** Tap a cell (or move to it with the cursor keys), type in the edit box above the grid and press **EXE** or ✓: the cell is stored, the sheet is worked out again, and the cursor moves down. On the keypad, the first key typed on a selected cell replaces what it holds. ✗ (or **Esc** on a computer) puts the cell's entry back. The line under the grid names the selected cell and shows its value.
- **Text and calculation cells.** A new cell is a text cell: a number there is a value, and anything else is text. The toolbar's first button makes the selected cells calculation cells, which work their entry out (`2^3` shows 8).
- **Formulas** start with `=` in either kind of cell: `=A1+B1`, `=mean(B1:B3)`. A range such as `A1:B3` is a list read down each column in turn. A result that is not a whole number shows as a decimal (`=mean(B1:B3)` of 2, 4 and 1 shows 2.33333), but a formula that uses the cell gets its exact value. In a column of the usual width a number shows in at most seven characters (`=1/3` shows 0.33333, 23456789012 shows 2.3ᴇ+10; the line under the grid shows it in full), and long text is cut at the cell's edge. While you type a formula, tapping a cell types its name. A missing closing bracket is put in for you. A formula with a syntax error, such as `=1+`, is refused with an Invalid Syntax message and the cell keeps what it held. A cell that refers to itself, and a cell that uses it, shows `#REF`; a cell whose formula cannot be worked out, or that uses such a cell, shows `#ERR`.
- **References.** `A1` is relative: copied one cell down it becomes `A2`. `$A$1` stays as it is, and `$A1` and `A$1` keep their column or their row.
- **Calc** types the cell functions `row`, `col`, `count` and `cellif`, and the list functions such as `mean`, `sum` and `stdDev`, into the edit box. `count(A1:A5)` counts every cell of the range, empty and text cells too; the list functions leave empty cells out. `sum(A1:A3,B1:B3)` takes the second range as the first's frequencies: with 1, 2, 3 and 5, 4, 6 it is 1·5+2·4+3·6 = 31.
- **Edit** has Cut, Copy and Paste (one cell copied pastes into every cell of a selected range), Delete ▸ Cells, Select ▸ Goto Cell and Select Range, and Fill ▸ **Fill Range** (a value or formula into a range) and **Fill Sequence** (an expression such as `x^2` for x from Low to High, down a column). Drag across cells to select a range; a drag that starts inside a selected range copies its cells to where you let go. Pasted references move as in Excel, and one moved off the sheet is written `?` (`=?8`) and shows `#REF`.
- **Edit ▸ Format** has **Column Width** (80 to start with), **AutoFit Selection** (as wide as the selected cells need) and **Number Format** (System, Normal 1 and 2, Fix 0 to 9, Sci 0 to 9). A wider column shows more figures, up to ten. The toolbar's **½** button shows the selected cells' fractions as fractions, and **0.5** as decimals again.
- **Edit ▸ Insert** and **Delete ▸ Rows** and **Columns** put in or take out as many as you have selected, and formulas follow the cells they use; one that used a deleted cell has `??` there and shows `#REF`. **Sort/Search ▸ Sort** puts a range's rows in order of its **Key Column**: each row moves whole, and blanks go last. **Search** finds text in the cells, and **Search Again** goes to the next one.
- **Calc ▸ Test**, **Interval**, **Distribution** and **Inv. Distribution** are Statistics' own, and their lists are the columns you have selected (`A`, `B` and so on), or every column in use if only one cell is selected. χ² Test starts with the selected range as its matrix. **Output >>** on any results writes their labels and values into the sheet, and **DispStat** shows the last results again.
- **File ▸ Import CSV…** puts a CSV file's cells in from the selected cell, and **File ▸ Export CSV…** saves the whole sheet's values, for Excel or another spreadsheet. Both are [[CASSim extras]].
- **File ▸ Import** puts a variable from Main in the sheet: a list goes down from the cell, and a matrix fills a block. **Export** stores a range as a list (read column by column), a matrix, or an expression (its first cell). An empty cell becomes `Undefined`, so the values after it keep their places; a matrix cannot hold text.
- **File ▸ Recalculate** works the sheet out again, as opening the app does. The cells are kept in the document.
- **Graph** draws the selected cells in a graph window under the sheet: Line, Scatter, Column, Bar, Pie, Histogram and Box Whisker. Line, Column and Bar can be **Clustered** (side by side), **Stacked** or **100% Stacked** (each place's total is 100). Each column is a series (Column Series), or each row (Row Series). Scatter takes the first series as x and plots each other one against it; Pie and Histogram use the first series; Box Whisker draws a box for each. On a computer, **Close graph** closes it.
- **Calc ▸ One-Variable, Two-Variable and Regression** work on the selected columns, as Statistics' do: one column (and a second for frequencies) for One-Variable, two (and a third for frequencies) for the others. Only the results are shown, with no graph; a range with text gives **Incorrect Argument**.

Not built yet: dragging a graph's points, the graph window's own menus, cell colours and alignment, and the Cell Viewer (the line under the grid shows a value in full).

## Financial

Open it from **Menu ▸ Financial**. It starts with a list of its calculations; tap one to start. Opened again, it shows the page you used last.

- **Pages.** Each calculation chosen from **Calc(1)** or **Calc(2)** opens a new page after the one you are on, and any pages after that one go. The toolbar's ◀ and ▶ move between pages. A new page starts with the values of the boxes it shares with the page before (the setting for this is in ⚙ ▸ Financial Format).
- **Boxes.** Type a number or an expression (`120/2`, a variable) in a box; **EXE** moves to the next one. A box with a button beside it can be worked out: tap its button (or **Solve** below the boxes while the cursor is in it) and it is worked out from the others. Money paid out is negative, money received positive. If a box the value needs is empty, a line under the boxes (and the Help tab) says so. A value that cannot be worked out shows `Undefined` (a selling price at a 100% margin) or `Error` (a payback period that is never reached) in its box.
- **Calc(1):** Simple Interest (SI and SFV), Compound Interest (any one of N, I%, PV, PMT and FV), Cash Flow (NPV, IRR, payback period and NFV of a list of cash flows, such as `{-1000,500,600}` or a list's name), Amortization (balance, interest and principal of payments PM1 to PM2), Interest Conversion (effective and nominal rates), Cost/Sell/Margin, Day Count (days between two dates, or a date from a count) and Depreciation (straight-line, fixed-percentage, sum-of-the-years'-digits and declining-balance).
- **Bond Calculation** (Calc(1)) works out a bond's price (PRC) or yield (YLD) for each $100 of face value, and fills in the interest built up (INT) and the Cost. Its Format tab chooses **Bond Interval**: **Term** uses N, the coupon payments left, and **Date** uses the purchase and redemption dates, d1 and d2. With N 3, RDV 100, CPN 3 and YLD 4, PRC is −97.22490897.
- **Calc(2):** Break-Even Point, Margin of Safety, Operating, Financial and Combined Leverage, and Quantity Conversion.
- **Format and Help.** Each page has a Format tab with the settings it uses (days in the year, payments at the start or end of each period, the odd period, profit as an amount or a ratio, the break-even value as a quantity or sales; empty for a calculation with none) and a Help tab saying what the box the cursor is in holds (it keeps the page before's line until you select a box). **⚙ ▸ Financial Format** sets what a new page starts with, and the date format.
- **Edit** has Cut, Copy, Paste and Delete (on the value in the box the cursor is in), Delete Page (the next page shows, or the list of calculations after the only page), Clear Page and Clear All (it asks first, then goes back to the list of calculations). The pages are kept in the document.
- **Main's commands.** Action and Interactive ▸ Financial type the same calculations as commands: `cmpdPmt(60,6,20000,0,12,12)`, `cashNPV(5,{-1000,500,600})`, `dayCount(1,1,2026,12,25,2026)`, `bondPriceTerm(3,100,3,4)` (a list of PRC, INT and Cost). They use payments at the end of each period and a 365-day year, whatever the Financial app's Format says.

Not built yet: the odd period's effect when N is worked out.

## NumSolve

Open it from **Menu ▸ NumSolve** (the Numeric Solver). It works out any letter of an equation from the others, without rearranging it.

1. Type the equation, such as `h=v·t-1/2·g·t^2`, and press **EXE**. Its letters are listed, each with a box. An expression with no `=` is taken as equal to 0.
2. Type the values you know. A letter that has a value in Main starts with it; the other boxes start empty.
3. Tap the button beside the letter you want (**●** marks it), then **Solve** (or **Solve ▸ Execute**).

**Result** shows the answer and `Left-Right`, how far the equation is from true: the closer to 0 the better. The answer goes into its box with 15 figures.

- It finds **one** solution, near the value already in the letter's box. For another, type a value near it, or change **Lower** and **Upper**: for `y=x^2-2` with y = 0, Upper 0 gives −√2.
- **◆ ▸ Initialize Bound** puts Lower and Upper back, and **◆ ▸ Convergence** sets how close the steps must come (1ᴇ-10 to start with).
- The letters are Main's variables, as on the calculator: solving stores them in Main, and **Now in Main** under the answer names the ones that changed. If `x` then has a value where you want a letter, clear it in Main with `DelVar x`. Trigonometry uses the angle unit in the status bar.

Not built yet: Clear a-z.

## DiffEq-Graph

Open it from **Menu ▸ DiffEq-Graph** (Differential Equation Graph). It draws slope fields and solution curves.

1. On the **DiffEq** tab, type the right side of the equation, such as `0.5y` for y' = 0.5y.
2. On the **IC** tab, type a start point (xi, yi). **Add condition** gives another, and a tick chooses which curves are drawn.
3. Tap **Draw**.

- **Type** chooses the kind of equation: **1st** has a slope field; **2nd** takes x' and y' and has a phase plane; **Nth** takes y1', y2' and so on, and draws curves only; each line you fill brings another, up to ten. A second-order equation goes in as a system: for y'' = -y, type y1' = `y2` and y2' = `-y1`.
- **Graphs** draws functions over the field, such as your own solution, to compare with the curve.
- On the graph, drag to move the window. **Analysis ▸ Modify**, then a tap, adds a start point; **Select** drags one, and its curve follows; **Trace** reads points with the arrow keys.
- **Zoom** has Box (drag a rectangle), Zoom In and Out, Original (the window you last set in View Window), Square, Previous and Quick Initialize (the first window).
- On a phase plane an arrow is longer where the point moves faster, in step with its speed. **Edit ▸ Unit Vectors** makes them all one length, and **Edit ▸ Arrows** changes between arrows and plain lines.
- **View Window** sets the window, the field (arrows, lines or none), how many arrows there are, and which way the curves run.
- A curve stops where the solution does, such as at an asymptote. The curves are worked out numerically, so a traced value is approximate.

## Conics

Open it from **Menu ▸ Conics**. It draws parabolas, circles, ellipses and hyperbolas from their equations and finds their features.

1. Type an equation in x and y, such as `(x-1)^2/4+y^2=1`, or tap **Form** and choose one of the ten forms. Each letter besides x and y gets its own box.
2. Tap **Draw**. The first window shows the whole curve, with equal scales, so a circle looks round.
3. Choose what to find from **Analysis ▸ G-Solve**. What this curve does not have is greyed. If there is more than one answer, **◀** and **▶** go through them.

- **G-Solve** has Focus, Vertex, Directrix, Symmetry (a parabola's axis), Latus Rectum Length, Center, Radius, Asymptotes, Eccentricity and the intercepts. **x-Cal/y-Cal** finds x for a given y, or y for a given x. They work for a tilted curve such as `x*y=1` too.
- **Fit** writes the equation in the form you choose, if it can be: `x^2+y^2+4x-6y+9=0` in the circle's first form is `(x+2)^2+(y-3)^2=4`. A circle does not fit the ellipse's form.
- Drag the graph to move it. **Zoom ▸ Original** goes back to the first window, and **Square** makes the scales equal.
- Answers are decimals. **Asymptotes** draws both lines at once and writes them exactly where it can, such as `y=-3·(x-1)/2+2,y=3·(x-1)/2+2`.

Not built yet: Sketch, and the other Zoom items.

## Verify

Open it from the **Verify** button on Main's toolbar. It checks algebra or arithmetic one line at a time.

1. Type an expression, such as `x^2-1`, and press **EXE**. A new line opens, starting with `=`.
2. Type the next line of working, such as `(x-1)(x+1)`, and press **EXE**.

- **✓** means the line equals the one above, and a new line opens. **✗** means it does not, and a line under it gives values where the two differ: for `(x-1)^2`, at x=2 it is 1 and the line above is 3. **?** means CASSim cannot tell, and says why.
- **Complex**, **Real** and **Positive** say what numbers the letters stand for. √(x^2) is x for Positive but not for Real. A letter's value in Main is not used.
- **✓ All** checks from the first line and stops at the first one that is not right.
- Lines are expressions, not equations. A rounded answer is not equal: 1/3 is not 0.333333. Type × between a letter and a bracket, `a×(b+c)`: `a(b+c)` is read as a function called a. `x(x+1)` is a product, as in Main.
- A line that has no value for a whole stretch of numbers is not equal: from `ln(x^2)` to `2ln(x)` is ✗ for Real, since the second has no value when x is negative, and ✓ for Positive. A single missing point, as when (x^2-1)/(x-1) is cancelled to x+1, is not noticed.

Not built yet: the File menu's Open and Save (the lines are kept in the document).

## eActivity

Open it from **Menu ▸ eActivity**. It is a page that mixes text, calculations and other applications: a worksheet that works.

- **A calculation row** is worked out by **EXE**, and so are the calculations below it, down to the next text row. `ans` is the result of the calculation above, so changing one line carries down. A mistake opens a box that says what it is, and the row has no answer.
- **A text row** is for words. **B** makes it bold. The first toolbar button (**1+2** or **Abc**) changes the row the cursor is in from one kind to the other.
- **Insert** adds a row, or a strip from **Strip(1)** or **Strip(2)**: Graph, Graph Editor, Spreadsheet or Notes, and Conics Editor, DiffEqGraph Editor, Financial, NumSolve, Sequence Editor or Verify. Type a title in its box, and tap its button to open it. **✕** or **Esc** goes back to the page.
- Each strip keeps its own work, and does not change the application itself.
- **A Graph or Graph Editor strip** opens Graph & Table with the strip's own graphs, window and table. Your own come back when you close it with **✕** (at the end of the menu bar; in Computer view, the last toolbar button) or go to another application. The two differ only in where they open: on the graph, or on the lines.
- **↻** (**File ▸ Reload**) works out every row again. **Edit ▸ Delete Line** takes away the row or strip the cursor is in, at once, and **File ▸ New** clears the page after asking.
- The page is part of the document: **Doc ▸ Save** keeps it, and **Doc ▸ Export** makes a file to give to a class. The page has its own variables, as on the ClassPad: what you store in it is not in Main, and Main's are not in it. Its strips share the page's, and `y1` in a row is the line of the Graph strip you opened last. **Edit ▸ Clear All Variables** clears the page's.

Not built yet: the other strips (Stat Graph, Stat Editor, Main, Conics Graph, DiffEqGraph and Probability among them), Geometry Link, strip help, and the File menu's Open and Save.

## Program

Programs in the ClassPad's own language, ClassPad Basic. There are two windows, with the **Program Output** window under both.

> The Program application was checked against ClassPad Manager in December 2026, so a program that runs here should run on the calculator.

- **Program Loader** runs a program: choose it in **Name**, put any values it needs in **Parameter**, and press **Run**.
- **Program Editor** writes one. **Edit ▸ New File** makes a file: **Program(Normal)**, **Program(Text)** (words only) or **Function** (one expression). A name has up to 8 letters and digits. The box at the top takes the program's parameters, such as `a,b`.
- **Ctrl**, **I/O** and **Misc** have the commands, so you need not spell them. A store is `⇒` (type `=>` on a computer, and Save writes `⇒`). `Then` goes on the line under its `If`. A remark starts with `'` and has a line of its own. `Break` leaves a loop or a `Switch`.
- **Save** checks the program. A mistake puts the cursor where it is.
- **Input** asks in a dialog. **OK** needs something in the box. **Cancel** there ends the program, and so does **Clear** on the keys, **Stop** or Esc. After an error, OK opens the editor at the line.
- A saved program also runs from Main: `squares()`, or `area(3,4)` with values. `area(3,4)+1` works too, if the program returns a value. The variables a program stores are Main's too, unless **Local** names them.
- **`Return 5` does not end the program.** It sets the program's value, and the lines after it still run. To go back at once, put `Return` on the next line. Save warns you when lines would run on. **Edit ▸ Language** adds the second `Return` for you when it turns Python or pseudocode into ClassPad Basic.
- After `For 1⇒k To 5` … `Next`, `k` is 5, the last value used.
- `SetDecimal`, `SetDegree` and the other settings stay after the program ends, as the status bar shows.
- Opening a document or a link runs none of its programs. An eActivity row that calls one written in pseudocode or Python shows **Not run** until you press EXE on it.

```
0⇒s
For 1⇒k To 5
s+k^2⇒s
Next
Print s
```

**CASSim extras**, which the ClassPad does not have:

- **Trace**, the button beside Run (or **Run ▸ Trace Program**), runs a program, then shows it one line at a time with a table of its variables. The **Result** column shows the working with values in place of names, such as `s = 5+3^2 = 14`.
- **Edit ▸ Language** puts the program in **pseudocode** or **Python**, or back in ClassPad Basic. Nothing is saved until you press Save. If something is left out, such as `SetDecimal`, a message says so. If a line cannot be put in the other language, such as a `Goto`, the program stays as it was and the message names the line. More below.
- **Language** in New File starts a file in pseudocode or Python. Its functions work in Main, and their arguments are in the text, not in a box. Several can share a file. With nothing in Parameter, Run runs the lines outside the functions. With values, it calls the function named as the file.
- In these two languages, `input_num()` (or `input x` in pseudocode) asks for a number, which stays exact, as `Input` does, and `input()` gives text, as `InputStr` does.
- In these two languages, `getKey()` gives a key's name, such as `up`. `GetKey` in ClassPad Basic gives its code, 28.
- To practise with only what the ClassPad has, turn off **Pseudocode and Python in programs** in **CASSim ▸ Settings…**. The choice is saved with the document.

[[Pseudocode & Python|Pseudocode]] lists the Python that CASSim runs.

### Change the language

**Edit ▸ Language** matches what VCE programs use:

| ClassPad Basic | Python | Pseudocode |
|---|---|---|
| `Input r,"Radius?"` | `r = input_num("Radius?")` | `print "Radius?"`, then `input r` |
| `InputStr n,"Name?"` | `n = input("Name?")` | `print "Name?"`, then `input n` |
| `If`, `For`, `While`, `Do` | `if`, `for`, `while`, `while True` | `if`, `for`, `while`, `repeat` |
| `SetDecimal`, `Pause`, `ClrText`, colours | left out, and a message says so | the same |
| `Goto`, a `Switch` that runs on, drawing | no equal | no equal |

Where there is no equal, the message links to this page and to [[Reporting a problem]].

## Tutorials

**CASSim ▸ Tutorials** puts a lesson beside the calculator, which goes to Handheld view while it is on. On a phone or in a narrow window the calculator keeps its full size and the lesson slides in over its screen from the right, down to the soft keyboard: tap **❯** to slide it away and the tab at the right edge to bring it back. During a lesson it slides away by itself as soon as you press a key or choose from a menu or toolbar (but not **Shift**, **CAPS**, the **Keyboard** key or the soft keyboard's tabs), so you can see what happened, and it stays away until you tap the tab. With no lesson open a key slides the list of lessons away too. The tab says when a step is done (**Step 2 done · tap for step 3**) or the whole lesson is (**Lesson done · tap to see**), and after a key the step does not want it names the key to try for a moment. **Show me** slides it away as it starts pressing keys. There are 71 lessons, by topic. Each lesson is listed with its topic, such as **Algebra: Solve an equation**, and your own lessons with theirs under My tutorials. The topic choice above the list (it starts at **All topics**) lists one topic's lessons only, and is remembered for next time.

- **Getting started:** setting up for your course from the status bar, a first calculation, the last answer, fixing a mistake, storing a value, finding solve in the Action menu, and a worksheet that works itself out in eActivity.
- **Algebra:** an equation a step at a time in Assist, solving an equation, defining a function, expanding and factorising, simultaneous equations, exponential and logarithm equations, solving numerically with NumSolve, and checking your algebra line by line with Verify.
- **Functions and graphs:** graphing a function and setting the window, a turning point and the intercepts with G-Solve, where two graphs meet, a table of values, where a graph rises and bends with the Summary Table, a graph inside an eActivity worksheet, exploring a graph with sliders, changing a number in a rule with Modify; in Conics, a circle from its equation, and a hyperbola and its asymptotes.
- **Trigonometry:** trigonometric equations on an interval, right-angled triangles.
- **Calculus:** differentiating and finding a gradient, stationary points, tangents and normals, an antiderivative, a definite integral, the area between two curves (in Main, and on the graph), a volume of revolution, a differential equation, and a slope field with a solution curve in DiffEq-Graph.
- **Complex numbers:** complex solutions; modulus, argument and polar form; roots of a complex number; factorising over the complex numbers; a locus in the complex plane.
- **Matrices and vectors:** matrices and simultaneous equations; the dot product and angle between vectors, where two lines meet in space, the angle between two lines in space, the distance from a point to a plane.
- **Probability:** normal and binomial probabilities by Main's commands and by the Statistics application's Distribution wizard, inverse normal, binomial at least one, a conditional normal probability, an unknown mean, expected value and variance, a discrete distribution with an unknown.
- **Statistics:** summary statistics of a list; in the Statistics application, entering data and its summary statistics, a least-squares line and a prediction, an exponential model, a histogram and a box plot, a residual plot, and a confidence interval for a proportion.
- **Sequences:** in the Sequence application, a recurrence relation and its graph, sums with Σdisplay, and the long run with a cobweb diagram; in the Spreadsheet, formulas, Fill Range and a graph.
- **Finance:** in the Financial application, loan repayments, the interest, principal and balance of a loan, and simple interest with the days between two dates.

How they work:

- **Guide me** takes one step at a time: the key, keyboard, status bar word or toolbar button to use next has a ring round it, and anything that is not the step's does nothing but show a hint. Typing is free, by the calculator's keys or the computer's, and so is typing in View Window's and Table Input's boxes, which open on the calculator's screen beside the lesson; the box to fill, then OK, has the ring. OK waits until the boxes hold what the step asks for, and the dialog says which box to change. In the applications other than Main and Graph & Table the keys type and move freely, while their menus and toolbar buttons, a Financial page's buttons and a wizard's Next >> are judged as in Main. A slider may be dragged or tapped: the step is done when it reaches the value.
- **Show me** plays the lesson for you, and **Test me** sets a problem and checks your answer.
- The keys a step names are drawn like keys, and the screen it expects is drawn as the calculator draws it. The lesson keeps its size as you go, with its buttons at the bottom; drag the grip in its bottom-right corner to make it wider, narrower, taller or shorter.
- A lesson works in a document of its own. Your work is put aside when a lesson starts and comes back when you press **End**.
- The first four lessons' keys have been checked against the ClassPad II; the others not yet.

## Views, documents and settings

- The **Computer**, **Tablet** and **Handheld** views are as in the other apps (see [[The views|The two views]]). Handheld and Tablet draw the calculator with its screen, icon panel and keys, and everything works by touch, mouse or keyboard.
- **The soft keyboard by the keys.** Where the calculator's keys have room beside or above them (Tablet view, a foldable), the **Keyboard** key has three states: press it once for the soft keyboard on the screen, as on the ClassPad, again to move it above the keys (on a foldable open like a laptop, beside them, at their left in the lower half), so the whole screen shows, and again to close it. The key is lit while the keyboard is open, with a small ▲ (or ◀) when it is by the keys; hold the pointer on it to see where it is. In Handheld view, and on a phone on its side (where the keys would have to get smaller), it shows and hides the keyboard on the screen, as before. **Back** on a phone closes it from either place.
- **Open**, **Save** and **Save as** keep your work by name on this device; **Import** and **Export** use `.cassim` files (Export names them `homework.c.cassim`, the `c` for Cauchy). A document keeps the settings, the Main entries, the Graph Editor and the window, the other applications' lists, sequences, cells and pages, and the variables they stored (Table to List, the Spreadsheet's Export, Dynamic Graph's letters), and your work comes back after a reload. **Share link…** puts a small document in a link: whoever opens it gets the same settings, entries and graphs, and nothing is sent anywhere. Opening a link asks first, because it replaces what is open. For a document too big for a link, the app says to use Export file… instead.
- **CASSim ▸ Appearance…** changes the theme for every app.
- **CASSim ▸ Settings…** has **Pseudocode and Python in programs** (above), the **Spare engine** choice, shared with Noether, and **Turn with the phone**, shared with every app ([[Settings]]).

## Not built yet

- The other applications (Geometry, 3D Graph, Probability, and Picture Plot).
- In Program: folders, Compress, `Locate`, `GetPen`, and the commands that draw or use other applications (greyed in its menus). `PrintNatural` shows text and not 2D maths, and `Print` leaves out its colour.
- The Catalog's Program commands (greyed there), and the Action menu's DispStat and Clear_a_z.
- Trace moving along a linked table.

Greyed menu items are on the device but not in CASSim yet. The [[Roadmap]] says what is coming.
