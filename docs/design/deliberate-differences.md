# Deliberate differences from the devices

CASSim aims to be close enough not to confuse a student or teacher (decision 0028 and the SRS). Where it differs from a device on purpose, the choice is listed here with its reason and evidence (decision 0052). Add a row in the same commit as the change; remove it if the choice is reversed. Evidence files are in the evidence repository.

## Cauchy (ClassPad)

| What | The device | CASSim, and why | Evidence |
|---|---|---|---|
| Inequality shading | A 50% checkerboard of the line's full colour; an overlap shows the later line's dots | A pale blend of the line's colour, where overlaps mix and stand out; Graph Format's Inequality Plot ▸ Intersection shows the overlap alone, as on the device (Simon, 2026-12-13) | check 4, Q10 |
| The graph's grid lines | Cyan in full colour, about 2 dots wide | 1 px and faint, so the graphs and the numbers on the axes stand out (Simon, 2026-12-31) | check 4, P13 |
| An eActivity strip | Opens in the lower half of the screen | Fills the page under its title, with ✕ to go back, since half a phone's screen is too small to work in | check 6, AY2 |
| Modify's number | Another number is chosen by a drag over it and EXE | A tap on the number, or EXE for the one before: a drag that small is hard on a touch screen | check 6, AV11 |
| Modify's step | A box asks for it first | Always 1: fewer taps to start | check 7, BA5 |
| Copy Residual's lists | Only those not in use, changing as XList does | All six; one in use is refused on OK, with the reason | check 7, BA3 |
| DiffEq-Graph's menus | One set for the editor and another for the graph, by which is active | One set with both, as both are on the screen; Edit's Editor ▸ is left out, since the tabs do it | check 7, BF4 |
| DiffEq-Graph's field arrows | One length in graph units, so upright ones look longer in a flat window | One length on the screen, which stays readable in any window | check 7, BF1 |
| The cobweb diagram's steps | EXE only | A Step button too, for a computer or a finger | check 6, AX8 |
| Verify's marks | A right line is taken silently; a wrong one gives a message that it is not equivalent | ✓, ✗ or ? beside each line, with values where two lines differ, to help find the mistake; ? is for a step CASSim cannot settle | check 6, AY6 |
| Conics' letters | In the equation (how they get values is to check, BH1) | A box for each letter, and a first window that shows the whole curve | simulator-todo BH1 |
| The Summary Table's arrows | Right-angled hooks | Curves, which show whether the graph is concave up or down | check 6, AV14 |
| G-Plot and G-Connect from a table | The graph above, the table still below | The graph alone, with the Graph Editor above it; ◆ ▸ Link shows a graph and its table together | check 6, AV15 |
| A letter before a bracket | A product when the letter comes from the *x* key or the Var keyboard, a function from the abc or a computer's keyboard, though the two look nearly the same | `x(x+1)`, and y and z, multiply from any keyboard; any letter does from the Var keyboard, with a × shown; another letter is a function. A stored function is always a function (Simon, 2026-12-27) | check 7, BG1 |
| NumSolve sets Main's variables | Without saying so | The result names the ones that changed, as a value left in x changes later answers | check 7, BE2 |
| Conics' first window | Stays as it was, so a far curve is out of sight | Shows the whole curve | check 7, BH4 |
| The cobweb after Zoom Auto | EXE no longer steps, until Analysis ▸ Trace | EXE goes on stepping | check 7, CT75 |
| CSV files | None on the calculator | Import and Export CSV under the Spreadsheet's File menu | decision 0033 |
| `=>` in a program | Refused | Save writes it as `⇒`, since a computer's keyboard has no key for the arrow | check 8, CR3 |
| A remark after a statement | Saved, then an error when it runs | Refused by Save, which says to give it a line of its own | check 8, CR17, CR28 |
| `Return 5` with lines after it | Saved without a word, and the lines run | The same, with a warning when it is saved | check 8, CR16 |
| Cancel on a program's dialog | Break, then the editor opens at the line | Break, and the editor stays shut: nothing in the program is wrong | check 8, CR8, CR18 |
| Roots in a program's output | `2·2^(1/2)` for √8 | `2*√2`, which is easier to read | check 8, CR7 |
| Error messages of a program | A few words | The same words, then what in particular is wrong and the line | check 8, CR6, CR24 |
| Programs in pseudocode and Python, and a trace | ClassPad Basic alone, and no trace | A file in any of the three, each put into the others, and Trace Program; marked as extras, and the languages can be turned off (Simon, 2026-12-29) | check 6, AY1 |

## Noether (TI-Nspire)

| What | The device | CASSim, and why | Evidence |
|---|---|---|---|
| ⏎ in the Program Editor | To check on the emulator (CT1) | A new line, as **enter** gives: the key did nothing here (Simon's Pixel, 2026-12-31) | simulator-todo CT1 |
| Dragging an axis | Scales both axes | Scales the dragged axis alone, so one axis can be stretched without the other | run 11 L4 (also runs 6, 8) |
| Tick spacing typed on an axis | Kept however many ticks it draws (160, or none in view) | Automatic again while it would draw fewer than 2 or more than 60 ticks, so the axis stays readable | run 11 L7 |
| Long press on a touch screen | No menu (mouse; touch not seen) | A long press opens the context menu, since a touch screen has no right-click | run 11 L9 |
| A dragged curve's numbers | The plot label rounds shorter than the entry line (`15.5` beside `15.49`); a dragged line's constant moves only in steps of 0.01 | One rounding for both, finer steps in a narrow window, so small moves still show | run 11 P2 |
| The typed-bound box at the bottom edge | Clipped or hidden | Kept on the plot, so it is never cut off | run 11 P7 |
| Equal answers written another way | `angle(3-4ⅈ)` is `(2·tan⁻¹(3/4)-π)/2`; `(3+4ⅈ)·t` is `3·t+4·t·ⅈ`; `x+y+h` keeps its order; ▶sin and ▶cos rewrite a whole sum over one denominator | `-tan⁻¹(4/3)`; `t·(3+4·ⅈ)`; `x+h+y`; each term rewritten alone. The values are equal, and correctness is judged by value | run 13 AS22, AC2, AC3, AP1 |
| A number with a unit after a division | `1_km/1_mi` divides by 1 and multiplies by the mile: `1609344.·_m²`. `1_km/(1_mi)` is `0.62137119` | A number and the unit typed straight after it are one quantity, so both are `0.62137119`, with a warning that the calculator needs the brackets. `1/2_m` is one over two metres (Simon, 2026-12-27) | run 14 CE1 |
| Capitals in a unit | Not looked at: `5_Km` is `5_km` | `_Km` is a unit of the user's own, with a warning naming `_km`: guessing could turn a megagram into a milligram | run 14 BQ7 |
| Large whole numbers in Hex or Bin | `ans` and what is stored from it keep only 64 bits | Shown in 64 bits, kept whole | run 14 BP3 |
| Numbers in an expression in Hex or Bin | Changed, except one that multiplies: `10·y+0h14` | Left in decimal: two bases in one line are hard to read | run 14 BP2 |
| `Lock` of a name with no value | `Done`, though nothing is locked | An error | run 14 BN2 |
| `dbd_MDY` and `dbd_DMY` | An error for every date tried | They work, as the guide describes | run 14 BL7 |
| `+` and `·` on strings | `"x"+"y"` is `"y"+"x"`, left unevaluated | An error: `&` joins strings, and a sum of two is a mistake worth showing | run 13 AS20 |
| The zero vector in Spherical | An error, "Non-real result" | The vector as it is, since it is a real vector with no direction | run 13 AS23 |
| nfMax or nfMin with no true extremum | `nfMax(-ⅇ^(-x),x)` is `2301.`, where its numbers underflow, with an underflow warning | `1.ᴇ13`, where the search ends, with a warning that the value only approaches a limit | run 11 Q6 |
| Data & Statistics prompt | Small grey text | The size of the axis names, greyed until a list is chosen, so the two axis boxes match (Simon, H2/H10) | SDD-07 |
| The range of a parametric or polar graph or a sequence | On its own line of the entry, typed over like text: Down to reach it, Right through to the step | A line under the entry that opens a dialog, as Window settings does, so the range is easy to change by touch | run 13 AB1, AF3 |
| A sequence's Attributes | Thirteen shapes of dot, and whether its label shows names or values | Left out: line weight and style, connected or not, and Time plot or Web plot are there. A rule with n in it, or another sequence, says why it has no web plot | run 14 CA5 (what the device does with such a rule was not seen: row CI2) |
| Analyze conics | Always needs a click on the graph; a value is bare (`4/5`, `18/5 u`) and needs a second click; nothing happens for a feature the conic has not got | One conic on the page is taken at once; a value has its name (`e=4/5`, `length=18/5`); a message says the conic has no such feature | run 14 BS1 to BS5 |
| Ctrl+K on a split page | Selects the application in use; pressed again, nothing | Pressed again it goes to the next one, since a browser keeps ctrl+Tab for its own tabs | run 14 BM2 |
| An equation template's letters | Empty boxes in the form, tab going to the next | The form typed in as text, its letters to be typed over. Boxes may come later | run 13 AD3 |
| ctrl+T on a spreadsheet page | An empty table, with a list of the functions open over its first column | Every function at once, so the values are there with no choosing; Choose and Delete column change it | run 13 AS14 |
| A graph's colours | Fifteen in the palette; differential equations have two of their own, brown then magenta | Seven, chosen to stay readable in the Dark and Light themes; differential equations take them in order | run 13 AS7, AS12 |
| Trace on a polar or parametric graph in Degree | Moves θ or t by 0.1 in Radian; Degree was not seen | 0.1 in Radian, and the graph's own step (7.5) in Degree, where 0.1 would take 3600 presses to go round | run 13 AB15 |
| A program's lines while it runs | Shown at the end, unless the program calls `getKey` | Shown as they are made, with a Stop button under them, so a long program can be followed | run 14 CF4 |
| A Math Box wider than the page | Cut off at the edge | Goes on over more lines, so a long answer can be read | run 14 CD5 |
| Math Box Attributes | Has Wrap expressions and Show warning indicator too, both ticked | Left out: long maths always wraps here, and a Math Box shows no warnings yet | run 14 CD13 |
| Selecting on a Notes page | Not looked at across a Math Box | Stays in the text, the maths or the answer it started in, so that what is copied or deleted is one kind of thing | - |
| Functions in Python and pseudocode | Its Python has pages of its own, which the Calculator cannot call | Called from entries, graphs and cells, and traced: one language's functions with the CAS's algebra. Off in Document settings, for practice (SDD-19) | - |
| Stopping a program | F12 held for some seconds, on the emulator; esc does nothing | Stop or Ctrl+C, at once; esc too, if the program has no `getKey` | run 14 CF5 |

## Scientific

| What | The device | CASSim, and why | Evidence |
|---|---|---|---|
| An error that the TI-30XS's K causes | `SYNTAX` alone | The same error, with a line saying that K adds to every line and 2nd K turns it off; not shown with standard error messages (Simon, 2026-12-27) | check 6, AR8, AR10 |
| Going back with ▲ on the TI-30XS | Stops on the answer, then on its entry | The entry and its answer together, as on the other models: one press each | check 6, AR3 |
