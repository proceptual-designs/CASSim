# Scientific calculator

> Scientific is CASSim's own app, styled on the scientific calculators listed in [[Choosing your calculator]]. It is not made or endorsed by any of their makers, and it is not an approved exam calculator.

CASSim Scientific is a natural-display scientific calculator of the kind used in Australian schools for Years 7–10, VCE General Mathematics and the non-CAS parts of Methods and Specialist. Its keys can follow the Casio fx-82 series (the default), the Abacus SX-II series, the Sharp EL-531 series, the HP 10s series, the TI-30X MultiView (TI-30XS and TI-30XB) or the TI-34 MultiView (the TI keys are new and partly built), so what students practise here carries over to their own calculator: see [[Choosing your calculator]].

Open it from the Home screen of <https://cassim.app/>, or use its own site, <https://scientific.cassim.app/>, which opens straight into it.

CASSim's apps are checked against the calculators they follow, so that using them feels familiar and what students practise carries over to the real thing. Where a screen, keyboard or touch can do something better, CASSim takes the advantage. It has not yet been checked against a physical calculator; see [[What works and what does not yet]].

## The keypad

This page describes the fx-82 series keys. On the other calculators the keys and some sequences differ: [[Choosing your calculator]] lists the differences.

Each key does what its face says. The small yellow label above a key is its **SHIFT** function and the red label is its **ALPHA** function: press SHIFT or ALPHA first, then the key. S or A lights at the top of the screen while one is waiting.

**hyp** opens a list of the hyperbolic functions (sinh, cosh, tanh and their inverses): press the number of the one you want (sin, cos and tan do nothing while the list shows, as on the real calculator). Press hyp again to cancel.

**ALPHA x³** types `:`, to put several calculations on one line (3+3:3×3). = works out the first, with `Disp` lit at the top of the screen; = again works out the next, and after the last the first again. While `Disp` is lit, ◀ and ▶ do nothing; after the last calculation they let you edit the whole line. A calculation left empty (1::2) gives Syntax ERROR when = reaches it.

- **MODE** chooses 1 COMP (calculations), 2 STAT (statistics) or 3 VERIF (true or false). With the TABLE extra on (see below), 4 is TABLE (a table of values). **SHIFT MODE** opens SETUP.
- **SHIFT 9** (CLR) resets the setup, clears the memories, or both. Press = to confirm or AC to cancel.
- **SHIFT AC** (OFF) switches the calculator off; **ON** (or `o` on the keyboard) switches it on again.
- The arrow keys move the cursor through fractions and other templates. After an answer, ▲ and ▼ show earlier calculations (as on the fx-82, how far back ▲ reaches depends on how long the calculations are: about the last 15 short ones, or 7 long ones) and ◀ ▶ let you edit the last one.
- **SHIFT RCL** (STO) then a letter adds →A to the end of the line and works it out: 2 STO A shows 2→A and puts 2 in A. After an answer it stores the answer (Ans→A); on an empty line (after AC) it does nothing.
- **SHIFT .** (Ran#) gives a random number in thousandths: a decimal such as 0.766 in LineO, and a fraction such as 383/500 in MathO (S⇔D gives the decimal).

## Answers

After a reset the calculator is in MthIO-LineO, as the fx-82 and SX-II are: you type in natural display, and answers come as decimals first (1 ÷ 200 gives 0.005) unless you typed a fraction (1/3 + 1/4 gives 7/12). **S⇔D** switches between the decimal and the fraction; **SHIFT S⇔D** switches between a mixed number and an improper fraction. In SETUP, MthIO-MathO gives fractions first. A decimal only turns into a fraction when the fraction really equals it. Like the real calculators, surds and π are shown as decimals: √2 + √8 gives 4.242640687.

**%** divides by 100. To increase 250 by 15%, type 250 + 250 × 15 SHIFT ( (%) =, which gives 287.5. (250 + 15% gives 250.15, as on the real calculator.)

SETUP sets Norm 1 or Norm 2, a fixed number of decimal places (Fix) or significant figures (Sci), degrees, radians or gradians, and natural or linear display. **ENG** shows the answer with a power of ten that is a multiple of 3; press it again for the next one, or SHIFT ENG to go the other way. **° ' "** turns the answer into degrees, minutes and seconds and back; an answer worked out from degrees, minutes and seconds (such as 2°20'30" + 39'30", which gives 3°0'0") comes in them already. **SHIFT ° ' "** (FACT) writes a whole number as a product of primes.

## What a menu means

Scientific calculators' menus are terse (`Norm 1~2?`, `FSE`, `TAB`). While one of them is open, an ⓘ shows beside the calculator's name at the top: tap or click it for a short note on what each choice does.

## Statistics

1. Press MODE, 2 (STAT), then 1 for one variable or 2 for a straight line (3–8 are the curved fits).
2. Type each value and press =. Use the arrow keys to move between columns. DEL deletes a row. To insert one, put the cursor on the row it should go above and press SHIFT 1, 3 (Edit), 1 (Ins): the new row holds 0. Edit ▸ 2 (Del-A) deletes all the data.
3. Press AC to go back to the calculation screen. The data stays until you leave STAT mode.
4. Press SHIFT 1 for the STAT menu: Sum, Var (n, x̄, σx, sx…), MinMax (min, Q1, median, Q3, max) and, for two variables, Reg (A, B, r, x̂, ŷ). Choose an item, then press =.

Quartiles use the method taught in Australian schools: Q1 and Q3 are the medians of the lower and upper halves, leaving the median out when there is an odd number of values. sx divides by n − 1 and σx by n. To use frequencies, turn on the FREQ column first: SHIFT MODE, ▼, 3 (STAT), 1 (ON). SETUP's second page also has Disp (a decimal point or a decimal comma in answers) and CONT (contrast: ◀ ▶, then AC).

## CASSim extras

Some things the fx-82 and SX-II do not do are in CASSim as extras. They are off until you switch them on under **CASSim extras** in **CASSim ▸ Settings…** ([[CASSim extras]] lists the ones in every app):

- **Exact surds and π**: in MathO, answers such as 3√2, √3/2 and π/2 stay exact, as on more advanced scientific calculators (the fx-8200 AU, for example). S⇔D gives the decimal.
- **TABLE mode**: adds TABLE to the MODE menu as 4 (see Tables, below).

## Tables

Switch on the TABLE extra first, then press MODE, 4. Type f(X) (ALPHA then ) types X), press =, then enter the start, end and step, pressing = after each. Use ▲ ▼ to scroll the table and AC to change the function. A table can have up to 30 rows. The TI-30X has a table key of its own, which works as the TI-30X does ([[Choosing your calculator]]).

## Tutorials

The **Tutorials** panel teaches the skills students need, in the keys of the calculator you chose. On the fx-82 keys there are fourteen: resetting the calculator, the frequency column, mean and standard deviation, five-number summaries, frequency tables, regression, fractions, trigonometry, percentages, memories, rounding with Fix, the angle unit, prime factorisation and tables (with the TABLE extra on). The SX-II, EL-531, 10s, TI-30X and TI-34 have their own lists ([[Choosing your calculator]]). The lessons are listed with their topics (Getting started, Number, Functions and graphs, Trigonometry, Statistics), and the topic choice above the list (it starts at **All topics**) lists one topic's lessons only, as in Noether and Cauchy; it is remembered for next time.

- **Guide me**: you press every key. The next key glows; a wrong key gives a hint and changes nothing.
- **Show me**: the lesson plays itself, at a speed you choose.
- **Test me**: a new problem with no hints. Press **Check my answer** when you have it.

Your own calculation is put aside during a lesson and comes back when the lesson ends. Finished lessons are ticked. Progress is kept in your browser only.

## Keyboard

| Keys | What they do |
|---|---|
| 0–9 . + - * / ( ) ^ | As on the keypad (/ is ÷ and ^ is the power key) |
| Enter or = | = (in VERIFY mode = types the equals sign; Enter calculates) |
| Backspace, Delete | DEL |
| Esc | AC, and shows the menu bar when it is hidden |
| Arrow keys, Home, End | Move the cursor; ▲ ▼ recall earlier calculations |
| F1, F2 | SHIFT and ALPHA, then any key |
| Ctrl+M | MODE (F1 then Ctrl+M for SETUP) |
| Ctrl+/ | Fraction |
| s, c, t (S, C, T) | sin, cos, tan (their inverses) |
| h, l, n (L, N) | hyp, log, ln (10■ and e■) |
| r (R), q | √ (³√), x² |
| g | log■□, a logarithm with a base |
| ! % , | x!, %, comma |
| d (D) | ° ' " (FACT) |
| m (M) | M+ (M−) |
| p, e, a, x, y | π, e, Ans, X, Y |
| o | ON: switches the calculator on again after SHIFT AC (OFF) |
| < > | Relations, in VERIFY mode |
| Ctrl+C | Copy the answer |

Hover over a key to see its shortcut, or open **CASSim ▸ Keyboard shortcuts…**.

## Saving and sharing

Your calculator is saved in the browser as you go. **Doc ▸ New** clears the calculation (entries, memories, STAT data and the table) and keeps your settings; **Doc ▸ Reset all…** clears the settings too. **Doc ▸ Save** keeps the calculator under a name in this browser, and **Doc ▸ Open…** lists what you have saved, as in the other CASSim apps. To move one to another computer, **Doc ▸ Export file…** downloads a `.cassim` file (named like `homework.s.cassim`) and **Import file…** opens one. **Doc ▸ Share link…** makes a link that holds the settings, memories, STAT data and TABLE function, so a teacher can send a class a data set ready to analyse. The link never sends anything to a server. **Doc ▸ Examples** loads ready-made problems. New, Open, Import and an example ask first if the calculation has changes you have not saved.

The full-screen button at the right of the menu bar hides the bar for presenting; Esc or the button in the corner brings it back. **CASSim ▸ Appearance…** offers a dark theme, a light theme and a high-contrast theme for projectors; the choice is shared with Home and the other CASSim apps. **CASSim ▸ Settings…** sets the same choices as SETUP, including a decimal comma in answers, and the CASSim extras.

## Views

**CASSim ▸ Computer view**, **Tablet view** or **Handheld view** (Alt+Shift+C, T or H) chooses the layout. Computer has the menu bar and chips, with the tutorials beside the calculator when there is room; Tablet always keeps the tutorials beside it; Handheld puts them beside the calculator too in a large window, and in a box over the calculator on a phone or in a narrow window. **Start in**, in **CASSim ▸ Settings…**, chooses the view CASSim opens in.

## On a phone

On a phone the view follows the way you hold it: Handheld upright, Tablet on its side (Computer view is greyed). On a phone on its side the display goes beside the keys, so the keys can be as tall as the phone allows. On a foldable the whole calculator is in one half, nothing over the fold: the left half of a book, the taller half of a laptop (the top one when they are the same); the tutorials, when shown, are in the other half ([[The views|The two views]]). In Tablet view the display stays above the keys unless that would make the keys too small (as in the short half of a foldable opened like a laptop): **Display beside the keys**, under **View** in **CASSim ▸ Settings…**, is *Automatic* for that, *Always* to put it beside them in Tablet view, or *Never* to keep it above them even when the keys are small. Handheld view always has the display above the keys. The calculator fills the screen and its keys grow to use the height. The tutorials start hidden: **CASSim ▸ Tutorials** brings them back in a box over the top of the calculator, with a ✓ in the menu, and choosing it again puts them away (on a larger screen the same menu item, or the Tutorials button, shows them beside or below the calculator). The box covers the display and the top rows of keys, never the digits. During a lesson, pressing any key slides the box away to a tab at the top right, which shows the step and the next key; tap the tab to bring the box back. If the key to press is under the box, **Show the key** slides it away. The phone's Back button slides the box away too. The menu bar keeps the calculator and mode chips. In the installed app, **CASSim ▸ Avoid cutout** keeps the calculator clear of the camera cutout, and choosing it again draws under it; the choice is shared by every CASSim app and remembered.
