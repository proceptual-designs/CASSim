# Noether

> Noether is CASSim's Nspire-style app, styled on the TI-Nspire CX II CAS. It is not made or endorsed by Texas Instruments, and it is not an approved exam calculator. TI-Nspire is a trademark of Texas Instruments.

This page covers a first calculation, where the menus are, and what each kind of page does.

Open it from the Home screen of <https://cassim.app/>, or use its own site, <https://noether.cassim.app/>, which opens straight into it.

## A new document

A new document opens on the **Add a page** list, as the handheld does: choose an application and it becomes page 1.1. Close the list (Esc) and you get a blank Calculator page. This happens with **Doc ▸ File ▸ New document** (Ctrl+N) and the first time CASSim starts with nothing saved. [[Documents and sharing]] explains Problems, pages and saving.

## Your first calculation

1. On a Calculator page, type an entry, for example `solve(x^2-2=0,x)`, using your keyboard or the on-screen keypad.
2. Press Enter. The answer appears above the entry line.
3. Press Ctrl+Enter to get the answer as a decimal.
4. Press the up arrow to reuse an earlier entry or answer.

Fractions, roots, powers and other templates appear as you would write them on paper. Use the arrow keys to move between the parts. The Templates menu has the full set.

An entry that cannot be read, such as `2+`, shows a message and stays on the entry line, so you can mend it and press Enter again. An entry that can be read but has no answer, such as `getMode(9)`, goes into the history with its error beside it.

## Where things are

- **Menu** (F2 on a computer, or the **menu** key): the current page's own menu. A Calculator page has Actions, Number, Algebra, Calculus and so on; a Graphs page has Window / zoom, Trace, Analyze graph and Table.
- **Doc** (F4, or the **doc** key): files, editing, pages and settings.
- **CASSim**: views, settings, appearance, installing and help. It is the same in every CASSim app.

[[Menus]] lists what is in each one, and [[Keys and shortcuts]] lists the keys.

## Dialogs

A menu item that asks for values (Normal Cdf…, Derivative at a point…, Window settings…, Document settings…) opens a dialog. In the Handheld and Tablet views it opens on the calculator's screen, as on the handheld, and you type into it with the calculator's keys or your keyboard; a phone or tablet does not bring up its own keyboard. **tab**, **▲** and **▼** move to the next or previous box (and on to OK and Cancel), and **esc** is Cancel. **enter** after typing in a box selects what you typed, as the handheld does; **enter** again (or on a box you have not changed) is OK; **▶** or a tap opens a box's list of choices, where **▲** and **▼** try each choice, **enter** keeps it and **esc** puts back the old one. The **▸** beside a box lists the Problem's variables (in Window settings, the scale boxes' **▸** offers Auto and 1, and the other boxes have none). A box left empty brings up a small message saying which one. On a touch screen the small keyboard button in the dialog lets you type into the box with the system keyboard instead. In the Computer view the dialogs open in the middle of the window.

## Tutorials

**CASSim ▸ Tutorials** puts a lesson beside the handheld, which is the view it uses while it is on. **Guide me** takes one step at a time, with a ring round the key to press next; **Show me** plays the keys for you; **Test me** sets a problem and checks your answer. Your own document is put aside when a lesson starts and comes back when you press **End**. The keys a step names are drawn like keys, and the screen it expects is drawn as the handheld draws it. The lesson sits right beside the handheld and keeps its size as you go, with its buttons at the bottom; drag the grip in its bottom-right corner to make it wider, narrower, taller or shorter. On a phone or in a narrow window the handheld keeps its full size and the lesson slides in over its screen from the right, leaving the keys free: tap **❯** in the lesson's title to slide it away, and the tab left at the right edge shows the step and the next key; tap the tab to bring the lesson back. During a lesson it slides away by itself as soon as you press a key (but not **ctrl** or **shift** on their own), so you can see what the key did, and it stays away until you tap the tab. The tab says when a step is done (**Step 2 done · tap for step 3**) or the whole lesson is (**Lesson done · tap to see**), and after a key the step does not want it names the key to try for a moment (**Not that key: try** …). **Show me** slides it away as it starts pressing keys. With no lesson running a key slides it away in the same way, and it steps aside while a menu or dialog you opened by a tap is open. Closing the lesson (its ✕, or **CASSim ▸ Tutorials**, which the CASSim key opens even during a lesson) brings back your own document and the view you were in.

There are 59 lessons, by topic. Each lesson is listed with its topic, such as **Algebra: Solve an equation**, and your own lessons with theirs under My tutorials. The topic choice above the list (it starts at **All topics**) lists one topic's lessons only, and is remembered for next time.

- **Getting started:** set up for your course, a first calculation, fix a mistake, use the last answer, store and use a value, find a command in the menu.
- **Algebra:** solve an equation (and restrict its domain), define a function and use it, expand and factorise, solve simultaneous equations, solve an exponential equation.
- **Functions and graphs:** find an inverse function; graph a function and set the window, find a turning point and the intercepts, where two graphs meet, a table of values, explore a family of graphs with a slider, then see the value it leaves in a on a Calculator page (these start on a Graphs page).
- **Trigonometry:** solve a trigonometric equation.
- **Calculus:** differentiate and find a gradient, find a local maximum, the tangent at a point, find an antiderivative, a definite integral, area between two curves, solve a differential equation.
- **Complex numbers:** complex solutions; modulus, conjugate and reciprocal; roots of a complex number; factorise a polynomial over the complex numbers.
- **Matrices and vectors:** length, dot product and cross product; the angle between two lines; where a line meets a plane; simultaneous equations with a matrix and `rref`.
- **Probability:** normal and binomial probabilities, with the distribution dialogs; inverse normal, the mean and variance of a discrete distribution, a conditional normal probability, how many trials are needed.
- **Statistics:** summary statistics of a list, count the values that meet a condition, a box plot and a histogram, fit a line to two lists, a scatterplot and the least squares line. These start with the data already in a Lists & Spreadsheet page.
- **Programs:** a function that decides, repeat with `For`, repeat until with `While`, a program that asks and shows, step through a loop, find a mistake with a trace, a function that calls itself.
- **Sequences:** a recurrence relation.
- **Finance:** loan repayments, an investment with regular deposits.

A step that uses a dialog (Document settings, Window settings, a distribution) names the boxes to fill; in Guide me the dialog's OK says which box to change if one is not what the step asks. The keys of the first four Getting started lessons were checked against the TI-Nspire CX CAS in December 2026; the others have not been checked yet.

## Commands beyond the menus' first page

Most Catalog commands work as on the handheld. Some that are easy to miss:

| To | Use | Example |
|---|---|---|
| Count or add the values that meet a condition (`?` is each value) | `countIf`, `sumIf` | `countIf({3,8,6,1},?>2)` gives 3 |
| Count values in intervals | `frequency` | `frequency({1,2,3,4},{2.5})` gives `{2,2}` |
| Choose between two values for each element | `ifFn` | `ifFn({1,2,3}<2.5,1,0)` gives `{1,1,0}` |
| Take a sample from a list | `randSamp` | `randSamp(s,5)` is 5 values, `randSamp(s,5,1)` without replacement |
| Write a series | `series`, `taylor`, `dominantTerm` | `series(sin(x),x,3)` |
| Solve a differential equation numerically | `euler`, `rk23` | `rk23(0.001*y*(100-y),t,y,{0,100},10,1)` |
| Factorise a matrix, or find its characteristic polynomial | `LU`, `QR`, `charPoly` | `charPoly([1,2;3,4],x)` |
| Value cash flows | `npv`, `irr`, `mirr` | `npv(10,-500,{200,200,200})` |
| Count the days between two dates | `dbd_MDY`, `dbd_DMY` | `dbd_MDY(1.0126,12.2526)`: month, day, then the year's last two digits |
| Compare several groups, or fit y to several lists | `ANOVA`, `ANOVA2way`, `MultReg`, `MultRegTests` | **Menu ▸ Statistics ▸ Stat tests**, which asks how many lists first; multiple linear regression is in **Stat calculations** |

**Matrices and numbers:** `m+3` adds 3 down the diagonal of a square matrix; `m.+3` adds it to every element. In the same way `m*n` is the matrix product and `m.*n` multiplies the elements in the same places. `m[1,2]` is one element, and `m[1,2]:=7` changes it.

**Functions of a square matrix:** `sin(m)`, `ln(m)`, `√(m)`, `ⅇ^m` and `2^m` are the matrix sine, logarithm, square root and powers, not the function of each element, and are always decimals. For each element use the dot operator with the number in brackets, `(2).^m`, or make a list of them. (In `2.^m` the point belongs to the number, so it is the matrix power, as on the calculator.) A number added to a matrix goes on the diagonal only; `m.+1` adds it to every entry.

**A regression's equation** is saved as a function: the **Save RegEqn to** box of the regression dialogs starts at the first of `f1`, `f2`, … that is not in use. Clear the box to save nothing.

## The pages

A Problem can hold any mix of these pages, and they share the Problem's variables: a list typed on a Calculator page can be a spreadsheet column and a plot, and a change on one page shows on the others.

| Page | What you can do |
|---|---|
| Calculator | Algebra, calculus, matrices, lists, probability, statistics and finance, with 2D templates |
| Graphs | Graph functions `f1` to `f99`, parametric and polar graphs, scatter plots (of lists or of an expression such as `2*xs`), relations with the equation templates, sequences and differential equations (**Menu ▸ Graph entry/edit**). A sequence such as `u1(n)=0.8·u1(n-1)+1` takes its initial terms below the rule, and can use a sequence on another Graphs page of the Problem. **Sequence ▸ Custom** plots one sequence against another, by their names: `x←u1`, `y←u2`. **Attributes** in a sequence's own menu can connect its points, and turn a sequence that takes each term from the one before, such as `u1(n)=u1(n-1)/2+2`, into a **Web plot**: the rule's line, the line y = x, and the steps between them from the first term, which show where the terms are going. Trace goes along the steps. **Zoom - Data** fits scatter and custom plots. A differential equation such as `y1'=0.5·y1` draws a slope field, and with a starting point its solution; tap the line under the entry for Euler or Runge-Kutta, the step and the field. Every graph has a label beside it in its colour: drag it to move it, or hide it with **Label** in the graph's own menu (right-click or long press). Graphs are in the document's angle unit: in Degree, `sin(x)` has its first crest at x = 90, and Zoom - Trig is -360 to 360. Sliders: a function with a name that has no value, such as `a·x^2`, offers to make one, or use **Actions ▸ Insert slider**; a slider's menu can Minimize it (then its < and > step the value) or Animate it, and *Style* in its settings stands it up (Vertical), with the maximum at the top. Click a slider and the arrow keys step it. Click its value, or the number at either end, to type a new one: **enter** keeps it, **tab** goes on to the next, **esc** drops it. A slider follows its variable: give it a value on another page and the slider moves; delete it (`DelVar a`) and the slider shows `a =_`, and its graph goes until it has a value again. Window / zoom; Trace (left and right along a graph, up and down to the next one; it reads a parametric graph by t, a polar one as r and θ, and goes from dot to dot on a scatter plot; type a number and press Enter to go there); Analyze graph (zero, minimum, maximum, intersection, inflection, dy/dx, integral and bounded area; on a parametric, polar or relation graph all but inflection, integral and area); a split-screen table of values (Ctrl+T, or **Menu ▸ Table**), by x for functions, by t for a parametric graph and by θ for a polar one. Drag to pan, and pinch or use the mouse wheel to zoom. A click on a curve, a label, text or a point selects it (drawn pale; del deletes it). With a mouse, drag a curve to move or stretch it (the pointer shows a four-way arrow where a drag moves it and a diagonal one where it stretches, and a curved arrow where it turns: a parabola moves near its vertex, a sine stretches at a crest, a line (or a constant such as `2`) turns about its y-intercept unless grabbed near it, and `3·ln(x)` or `ln(x-1)` changes only the number by x; **CASSim ▸ Settings…** can turn this off); by touch, hold a finger on the curve for half a second, then drag (a hold without a drag opens the curve's menu). The keypad's pointer works as a mouse: its arrow takes the same shapes, a click of the centre key selects, and **ctrl** then the centre key (or holding the centre key down) takes hold of what is under it; moving the pointer drags it, and a click, Enter or Esc lets it go where it is (the arrows move it about two pixels a press; ctrl+Z puts it back). Any other key lets it go too, and menu still opens the menu. Move the pointer after **ctrl** and the ctrl is dropped, so the click only selects. With a curve selected but not held, an arrow only shows "Cannot accept change: Invalid input." A ctrl+click on empty space takes hold of the plane, so moving the pointer pans it. Drag a label, a point's coordinates or text to put it somewhere else, even with a tool on, and ctrl+Z puts it back. A drag that starts on a worked-out point (a zero, an intersection) pans, even on an axis; but a minimum or maximum on a parabola's vertex or a sine's crest leaves it to the curve, and the curve's worked-out points move with it. Right-click a graph, its label, an axis or empty space for its menu: a label's **Delete** hides the label, and the graph's **Label** shows it again; **Color** changes its colour and **Pin** stops it being dragged. **Menu ▸ Actions ▸ Set conditions**, then a click on a graph, makes it depend on the Problem's variables: *Show when* `a>0` hides it while the test is false (with a slider for `a`, graphs can come and go), and *Line color* `a+2` picks a colour from 1 to 15 by its number. Choose Set conditions again to see a graph its test has hidden, in grey, and change it. **Menu ▸ Actions ▸ Redefine** moves a point you have kept (press Enter during a trace to keep one): click the point, then another graph, or the place where two graphs cross. At a crossing it becomes their intersection, and follows it when the graphs change. Greyed items are not in CASSim yet. In Analyze graph, with more graphs on the page than the item needs, click the graph first (`graph?`, then `2nd graph?`; the graph under the pointer is drawn thick), then click once for the lower bound and once for the upper (the region between them is shaded as you go), or type them (a typed bound shows in a small box at the pointer). With several zeros or crossings between the bounds you get the one nearest their middle. After each answer, or an error, the tool ends; choose it again for another answer |
| Lists & Spreadsheet | Columns that are lists, formulas, statistics calculations and tests from the sheet, Quick graph and Summary plot. The last two split the page and put a plot beside the sheet, with its own menu: **Menu ▸ Analyze ▸ Regression** there fits a line. Ctrl+Tab on the keypad, Ctrl+K twice on a computer or a tap goes from one to the other, and Ctrl+Z straight after takes the plot away. Right-click (or hold a finger on) a cell, a selected block, a row or a column for its menu: **Color** there gives the cells a fill or their text a colour, which moves with them when you insert or delete rows and columns, and goes with a copy, a cut or a fill (**Doc ▸ Edit ▸ Color** has the same choices). A list locked with `Lock` can be a column, but a change to it is refused until `unLock`. **Menu ▸ Actions ▸ Resize** changes a column's width (Left and Right, then Enter) or a row's height (Up and Down, then Enter). **Menu ▸ Data ▸ Import/export** reads and writes CSV and XLSX files. Ctrl+T shows a table of the Problem's functions in place of the sheet, and Ctrl+T goes back |
| Data & Statistics | Dot plots, box plots, histograms, normal probability plots, scatter and xy-line plots with regression lines, and the dot charts, bar charts and pie charts used in General Maths. **Plot properties ▸ Add X variable** stacks a dot plot, box plot or histogram for each list on one axis, each named at the left, with a legend of the lists' colours under the axis (**Remove X variable** takes off the list added last), and **Add Y variable** draws a scatter plot for each list. Click a value at the end of an axis, or the first tick value, then click it again to type a new end or tick spacing |
| Notes | Text, and Math Boxes that work out maths in the Problem (below) |
| Program Editor | A function or program written over several lines (below) |

A page can also show up to four of these at once, such as a graph beside a Calculator: see [[Documents and sharing]].

Greyed menu items are on the handheld but not in CASSim yet. [[What works and what does not yet]] lists what is missing.

### Vectors by length and direction

Type a vector as `[length,∠angle]` and CASSim gives its parts: `[2,∠π/3]` is `[1  √3]`, so you can add it to another vector or use it in `dotP(`. In three dimensions, `[r,∠θ,z]` and `[r,∠θ,∠φ]` work too, with φ measured from the z axis. The angle is in the document's angle unit, and `°` after it means degrees whatever the unit. `∠` is in the **π** key's list; on a computer, type `@<`.

To see a vector's length and direction, put `▶Polar` after it (typed `@>Polar`): `[1,1]▶Polar` is `[√2 ∠π/4]`. Only the display changes, so `ans` is still `[1  1]`.

### Units

A name that starts with an underscore is a unit: `3_m`, `60_km/_hr`, `5_kg`. On the keypad `_` is **ctrl** then the space key, and the Catalog's **Units** tab (3) lists the units by kind, with physical constants such as `_c` (the speed of light) and `_g` (acceleration due to gravity). Capital letters matter: `_mm` is a millimetre and `_Mm` is not a unit, so CASSim asks whether you meant `_mm`.

A number and the unit typed straight after it are one quantity: `1_km/1_mi` is `0.62137119` and `100_km/2_hr` is `13.888889·_m/_s`. **Your calculator reads these differently:** it divides by the number alone and then multiplies by the unit, so there you need brackets, `1_km/(1_mi)`. CASSim shows a warning triangle to remind you. For half a metre type `(1/2)_m` or `0.5_m`, as `1/2_m` is one over two metres.

Quantities are worked out in SI units, as decimals: `5_cm+1_in` is `0.0754·_m`, and `70_kg*_g` is `686.4655·_N`. Adding things that are not alike, such as `3_m+2_s`, gives "Inconsistent units".

To change a unit, put `▶` and the new one last (`▶` is on the **π** key's list; on a computer, type `@>`): `60_mph▶_km/_hr` is `96.56064·_km/_hr`. Temperatures work the same way, `20_°C▶_°F` is `68.·_°F`, and so does `tmpCnv(100_°C,_°F)`, `212.·_°F`, and `ΔtmpCnv(` converts a rise or fall in temperature. Type `@d` for `°`.

To make a unit of your own, store it: `_lap:=400_m`, and then `12_lap▶_km`.

Results are in SI units unless **Unit system** in Document settings is Eng/US. Then lengths are in feet and masses in pounds, force in `_lbf`, energy in `_Btu`, power in `_hp` and pressure in `_psi`: `3_m` is `9.8425197·_ft`. Other units, such as volts, stay the same. A conversion with `▶` gives the unit you ask for in either system.

### Circles, ellipses, parabolas and hyperbolas

Graph one with **Menu ▸ Graph entry/edit ▸ Relation**, such as `x^2/9-y^2/4=1`, or from the equation templates. Then **Menu ▸ Analyze graph ▸ Analyze conics** marks its center, vertices, foci, axes of symmetry, directrix, asymptotes, radius, eccentricity or latus rectum (drawn through each focus, with its length). Numbers are exact, such as `y=2/3·x` or `√(13)`, unless the equation has a decimal or a variable in it or the document is in Approximate mode. With more than one conic on the page the tool stays on for the next one until Esc. Points show their coordinates and lines are dashed, with their equations. A parabola that is a function, such as `f1(x)=x^2`, works too. If the curve has no such feature, a message says so. The marks follow the graph when you change it; right-click one (or press and hold) to delete it.

### Conditions and logic

`and`, `or`, `not`, `xor`, `nand` and `nor` join conditions, and so do `⇒` (implies, typed `=>`) and `⇔` (the same truth value, typed `<=>`). The answer is written with `and`, `or` and `not`: `a⇒b` is `not a or b`, which is a quick way to check a line of a truth table. Only the number that settles a condition is kept: `x≥3 and x≥4` is `x≥4`. Between two whole numbers, all of these work on the binary digits.

### Functions and programs

A function that needs a decision or a loop is written between `Func` and `EndFunc`, and a program, which does things instead of giving an answer, between `Prgm` and `EndPrgm`. Type them on a Calculator page with a line for each statement: **Alt+Enter** starts a new line (**⏎** beside the letters on the keypad). A `:` between statements does the same on one line. Start with `Define`: like the calculator, CASSim does not take `:=` for these. **Menu ▸ Functions & programs** types the longer statements with their lines. ▲ and ▼ move between the lines, and Enter, from any of them, stores the whole definition. Coloured brackets at the left join the start and end of each `If … EndIf`, loop and `Try`, and words are coloured by what they do: control words such as `If` and `Return`, words that make a function such as `Func` and `Local`, and the calculator's own commands and functions.

```text
Define tax(x)=Func
If x≤18200 Then
Return 0
Else
Return 0.16*(x-18200)
EndIf
EndFunc
```

or, on one line:

- `Define tax(x)=Func:If x≤18200 Then:Return 0:Else:Return 0.16*(x-18200):EndIf:EndFunc`, then `tax(30000)` gives `1888.`
- `Define table(n)=Prgm:Local i:For i,1,n:Disp i,i^2:EndFor:EndPrgm`, then `table(3)` shows three lines and `Done`

| To | Use |
|---|---|
| Keep a variable to the function | `Local a,b` |
| Choose | `If c:statement`, or `If c Then … ElseIf d Then … Else … EndIf` |
| Repeat | `For i,1,10 … EndFor` (a fourth value is the step), `While c … EndWhile`, `Loop … EndLoop` |
| Leave a loop, or go to its next pass | `Exit`, `Cycle` |
| Finish | `Return answer` in a function, `Return` or `Stop` in a program |
| Carry on after an error | `Try … Else … EndTry`; `errCode` is the error's number, `ClrErr` clears it and `PassErr` passes it on |
| Show something (programs only) | `Disp "x is",x`; `DispAt 1,x` writes over line 1 of what is shown (lines 1 to 8); `Text "message"` waits for OK |
| Pause (programs only) | `Wait 2` waits two seconds |
| Read a key | `getKey()` gives the next key pressed, or `""` if there is none; `getKey(1)` waits for one |
| Ask for something (programs only) | `Request "Radius:",r` (the box starts with the value `r` has now); `RequestStr` keeps the answer as text |
| Change a mode until the end | `setMode(2,1)`, from **Functions & programs ▸ Mode** |

**While a program runs** its lines appear under the entry as they are made. Press **Stop** under them, or Ctrl+C, to end it: the lines and any variables it has changed stay, and the entry says `Break`. Esc stops it too, unless the program reads keys: then Esc is a key like any other.

**Keys.** The names are the calculator's: `"a"`, `"5"`, `"up"`, `"down"`, `"left"`, `"right"`, `"enter"`, `"esc"`, `"del"`, `"tab"`, `"menu"` and so on. The keypad and a computer's keyboard give the same ones. Presses are kept in order until the program reads them. This one moves a number with the arrows until you press Esc:

```
Define move()=Prgm
Local k,x
x:=0
k:=""
While k≠"esc"
k:=getKey(1)
If k="right" Then
x:=x+1
ElseIf k="left" Then
x:=x-1
EndIf
DispAt 1,x
EndWhile
EndPrgm
```

`getKey` also works on a Calculator line and in a function you call there, but not in a Math Box, a graph or a cell. In the desktop version `getKey(1)` cannot wait yet, and a program shows its lines when it ends.

A function without `Return` gives the last value it worked out. It can use the Problem's variables but not change them, so make its own with `Local`; a program can change them. A condition must be true or false: `tax(a)` is an error if `a` has no value. A function written with `If` can be graphed (`f1(x)=tax(x)`). One with a loop whose number of passes depends on `x` is drawn from its values, so Trace and the table work but **Analyze graph** needs a formula. To differentiate or integrate it, use the piecewise template instead. Esc stops a program that runs on, and one that takes more than 100,000 steps is stopped.

#### The Program Editor

For anything longer than a line or two, use a Program Editor page: **Doc ▸ Insert ▸ Program Editor ▸ New…**, or the same item in the Calculator's **Functions & programs** menu. Give it a name, choose Program or Function, and type a statement on each line. The page's menu types the longer ones, such as `For … EndFor`.

- **Check syntax & store** (Ctrl+B) looks for mistakes and stores it. A mistake is named with its line, and the cursor goes there. A `*` before the name means there are changes you have not stored.
- **Run** (Ctrl+R) stores it, then types its name on a Calculator page. Fill in the values and press Enter.
- **Open…** shows a function or program the Problem already has, on a page of its own.
- **Actions ▸ Find…** (Ctrl+F) selects the next place some text appears, and **Go to line…** (Ctrl+G) goes to a line by its number.

- **Trace…** (Ctrl+T) stores it and asks for the call to follow, such as `tax(30000)` (below).

A TI-Basic page holds one function or program.

#### Pages in Python or pseudocode

**New…** has a **Language** box: TI-Basic, Pseudocode or Python. A page of code can hold several functions, and each can be called from a Calculator page, a graph or a cell. This is one of the [[CASSim extras]]: the handheld's own Python can't be called from its Calculator.

1. Choose **Doc ▸ Insert ▸ Program Editor ▸ New…**, name it `turning`, choose Function and Python, and press OK. (**Add Python** in the list of pages, Ctrl+I, does the same with Python already chosen.)
2. Type the function:

```
def turning(f, x):
  return solve(derivative(f, x) == 0, x)
```

   Enter after a line that opens a block starts the next one two spaces further in, and brackets at the left show which lines belong together. For four spaces, choose **Menu ▸ Indent ▸ 4 spaces**: it is kept for every page of code, and lines already written stay as they are.

3. Press Ctrl+B to store it. On a Calculator page, `turning(x^3-3x,x)` gives `x=-1 or x=1`.

It is the Python listed in [[Pseudocode & Python|Pseudocode]], "Which Python it runs", or the pseudocode in [[Pseudocode syntax]], with these differences:

- **Algebra works.** The calculator's commands can be used by name: `solve(x**2 - 4 == 0, x)`, `derivative(f, x)`, `integral(f, x, 0, 1)`, `factor`, `expand`, `tangentLine`. `cas("…")` reads a line of maths as the calculator would, as in `cas("solve(x^2=4,x)")`.
- **A name with no value is a letter**, as on the calculator, so `w + 1` is `w+1`. In the Pseudocode & Python app it is an error, so check your spelling.
- **Answers follow Document settings.** In Auto, `1/3` stays `1/3` and `sqrt(8)` is `2*√(2)`.
- **A function** can read the Problem's variables but not change them, even a list it is given. **A program** (a page with lines outside its functions) also stores its variables in the Problem.
- **`input` and `getKey` are for programs** (below). A function is given its values as arguments, as in `area(3)`.
- **A function can't have a calculator command's name**, such as `count` or `shift`.
- **Limits:** a function has 100,000 loop passes and calls in all; calls go 100 deep.

**Programs that ask, and read keys.** `r = input_num("Radius? ")`, or `input r` in pseudocode, opens a box for the value. Type a number as on the calculator, such as `√(2)` or `1/2`: it stays exact. `input()` gives text, as in Python, and `float(input())` a decimal. Cancel ends the program. `getKey()` and `getKey(1)` are as in TI-Basic, with the same names for the keys, and printed lines appear as they are made. Here is the program that moves a number, in Python. Name the page `move`, store it, and run `move()`:

```
x = 0
k = ""
while k != "esc":
  k = getKey(1)
  if k == "right":
    x = x + 1
  elif k == "left":
    x = x - 1
  print(x)
```

A function of the program can wait too, if its call is a line of its own (`main()`) or all that is stored or returned (`k = ask()`). In the middle of a calculation, as in `2 * ask()`, it can't, and the error says so. Press **Stop**, or Ctrl+C, to end a program that runs on: a program has no limit of passes while you watch it.

**Trace…** follows code line by line, as below. Opening a document doesn't run its code: a graph that uses it is drawn once you press Enter on an entry. To practise with only what the handheld has, set **Pseudocode and Python** to Off in **Document settings…**.

#### Change the language

(One of the [[CASSim extras]].) **Menu ▸ Language** on a Program Editor page rewrites it in TI-Basic, pseudocode or Python, so you can compare the same program in each. ● marks the one it is in. Press Ctrl+B to store the new version; until then the old one is still what runs. If something has no equal, such as `Goto` or `Try`, nothing changes, and a message names the line and links to this page and to [[Reporting a problem]]. TI-Basic's `Request` becomes `input_num()`, and `RequestStr` becomes `input()`. `setMode`, colours and pauses are left out, with a note. A TI-Basic page holds one function or program, so a page of code with several functions can't become TI-Basic. A program's `Local` names are not local in Python or pseudocode: a message names them, as a run will change those variables in your Problem. Check a function that adds two lists: Python and pseudocode join lists where the calculator adds them item by item. Some calculator notation is written as text for the calculator to read: `n!` becomes `cas("n!")`.

#### Follow a program line by line

A trace shows what a function or program did, one line at a time. It is one of the [[CASSim extras]]: the calculator has no such command. On a Calculator page choose **Menu ▸ Functions & programs ▸ Trace…** (Ctrl+T), and put in a call such as `tax(30000)`. The box starts with what is on the entry line, or your last entry, with the cursor inside its brackets. The call runs as an ordinary entry, and its trace takes the place of the screen and the keypad until you close it.

- The whole function is shown, with the line just run lit up. The table is beside it, or under it on a phone held upright or in a narrow window. Each scrolls by itself, and you can drag the line between them when they are side by side.
- The table has a column for each variable, filled in where it changes, and a **Result** column for the working with values in place of names (`s = 5+3^2 = 14`), tests, what is shown, and the value returned. Values are as the calculator writes them, so `√(2)` and `t^2+1` can be followed too.
- A run with no `Return` or `Stop` ends on the last line, `EndPrgm` or `EndFunc`.
- **Step** and **Back** (▶ and ◀) move a line at a time, **First** and **Last** go to the ends, and the slider goes anywhere.
- A call to another function, or to itself, is one row. Press the row, or Enter, to see that call's own trace, and **Out** (Esc) to come back.
- **Close** (Esc, or Back on a phone) goes back to the calculator. So does typing on a keyboard.

If the run stops with an error, the last row is the line that caused it. Only functions and programs written with `Func` or `Prgm`, or in Python or pseudocode, can be traced, and only the first 5,000 steps are kept.

Programs run only from a Calculator page: a graph, a spreadsheet cell or a Math Box can use a function, but not run a program. Opening a document does not run its programs either. You see what they showed last time, with the variables as they left them; press Enter on the entry again to run it. An entry that says `Not run` came from a file with nothing saved for it.

### Symbols typed on a computer

These can be typed as plain characters, and become the symbol when you press Enter. Text between quote marks is left as it is.

| Type | For | Type | For |
|---|---|---|---|
| `pi`, `theta`, `infinity` | `π`, `θ`, `∞` | `@d` | `°` (degrees) |
| `<=`, `>=`, `/=` | `≤`, `≥`, `≠` | `@r`, `@g` | radians, gradians |
| `=>`, `<=>` | `⇒`, `⇔` | `@t` | `ᵀ` (transpose) |
| `@>` | `▶` (convert to) | `@<` | `∠` |
| `=:` or `->` | `→` (store) | `@e`, `@i` | `ⅇ`, `ⅈ` |
| `sqrt(2)` | `√2` | `@E` | `ᴇ` (times a power of ten) |

### Notes and Math Boxes

Type text anywhere on a Notes page, with the keyboard or the on-screen keypad. To work something out, insert a Math Box with Ctrl+M or **Menu ▸ Insert ▸ Math box**, type the maths, and:

- press Enter to show the answer beside it, as in `2+3 ▶ 5`. If no text follows, a new empty Math Box opens on the line below;
- press Ctrl+Enter for a decimal answer;
- choose **Menu ▸ Actions ▸ Evaluate & replace** to put the answer in place of the maths, as text;
- if you change the maths, the answer goes until you press Enter again, so an old answer is never left beside new maths;
- put the cursor in the middle of some text first and the box goes in there, with the rest of the text after it. If some text is selected, it becomes the maths in the box;
- press Backspace just after an answer to remove the answer and go back into the box;
- press Esc in an empty Math Box to remove it. What you type next is text on the same line, after the answer; Enter there starts a new line.

A Math Box sits in its line of text, and its maths is drawn as you would write it: fractions, powers and the templates all work in it. A dotted frame shows the box you are in. The arrow keys go into a box, through its answer and out the other side, and Shift with an arrow selects. You can copy an answer but not type in it.

Right-click for a menu of what you can do there (Ctrl then menu on the on-screen keypad): one for text and one for a Math Box, with Paste, Delete, Actions and more, and Cut and Copy when something is selected.

**Math box attributes…**, in a box's right-click menu or **Menu ▸ Math box options**, changes the box with the cursor:

- **Input & output** shows both, or hides one of them. A hidden input is seen again while the cursor is in the box. **No calculation** leaves the maths as written, with no answer.
- **Insert symbol** is the sign before the answer: `▶`, `=`, `≈` and others, or none.
- **Display digits** and **Angle** are for this box alone. **Auto** follows the document's settings.

Choosing a maths template while the cursor is in text opens a Math Box for it.

Math Boxes use the Problem's variables. When you press Enter in one that changes a variable (`a:=5`), the others that use it change at once. They are also worked out again each time the page is shown, so they follow changes made on other pages.

To type something else in a box that has an answer, press Ctrl+M in it: the answer goes and the whole input is selected. Delete in an answer takes the answer away and keeps the input.
