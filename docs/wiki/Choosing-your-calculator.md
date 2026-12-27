# Choosing your calculator

**Calculator**, in **CASSim ▸ Appearance…**, shows the keys of the calculator you use, so you can find them in the same places: the Casio fx-82 series (the default), the Abacus SX-II series, the Sharp EL-531 series, the HP 10s series, the TI-30X MultiView (the TI-30XS and TI-30XB, which have the same keys) or the TI-34 MultiView. The title on the calculator says which, for example CASSim Scientific (SX-II). To change calculator without opening Appearance, click the name in that title, or the calculator's name in the menu bar, and pick from the list; the word CASSim in the title opens the CASSim menu. The TI-30X Plus, Pro and Prio MathPrint have a different keypad and are not one of these. The key names, the labels above the keys and the arrangement follow that calculator, and so do the key sequences: the menus, clearing, entering statistics and getting the results work as they do on that calculator, so you can practise on your own model. The look is CASSim's own. The tutorials are written in that calculator's keys.

## How the calculators differ

Those calculators differ in what they can do and in the keys you press, and CASSim follows them:

| | fx-82 series | SX-II series | EL-531 series | 10s series |
|---|---|---|---|---|
| SHIFT key is called | SHIFT | 2nd | 2ndF | SHIFT |
| Display | natural (textbook) | natural ("Math") | two lines, linear | two lines, linear |
| Modes | COMP, STAT, VERIF (TABLE as a CASSim extra) | COMP, STAT, VERIF (TABLE as a CASSim extra) | NORMAL, STAT (SD, LINE and other fits) | COMP, SD, REG |
| Settings | SHIFT MODE (SETUP) | 2nd SET UP | SET UP, and DRG for the angle | MODE, pressed again for each page |
| Clearing | SHIFT 9 (CLR) | 2nd CLR | 2ndF M-CLR, 2ndF CA | SHIFT MODE (CLR) |
| Exact or decimal | S⇔D | F↔D | a b/c after an answer | a b/c after an answer |
| Entering STAT data | the data table | the data table | x (x,y) f DATA | x ; f DT, or x , y DT |
| STAT results | SHIFT 1 menus | 2nd STATVAR menus | RCL then the key (RCL x̄) | SHIFT S-SUM, SHIFT S-VAR |
| Q1, median, Q3 | yes | yes | no | no |
| Prime factors (FACT) | yes | yes | no | no |

## Notes

- On a linear calculator a fraction shows as 2⌟3 and a surd as a decimal. Choosing the EL-531 or 10s keys switches SETUP to linear display; you can switch it back in SETUP. On the EL-531, SET UP offers TAB only once FIX, SCI or ENG is set, as on the real calculator.
- The EL-531 keys also show base-n and logic functions; CASSim Scientific does not do those, so the keys do nothing.
- The tutorials offer only what your calculator can do, in its own keys: the HP 10s and EL-531 have no frequency setting, five-number summary, prime factorisation or table lessons, but they have lessons of their own: rounding with Fix (or FIX and TAB), changing the angle unit, percentage change on the HP 10s, and converting angles with DRG▸ on the EL-531. Every calculator has the same core lessons (resetting, mean and standard deviation, frequency tables, regression, fractions, trigonometry, percentages, memories, rounding and the angle unit); the TI-30X adds five-number summaries and tables, and the TI-34, which has neither, does its trigonometry through 2nd trig.
- On the fx-82 and SX-II, ALPHA x³ types `:` to put several calculations on one line (see [[Scientific calculator]]); the EL-531 and 10s have no `:`.
- On the fx-82 and SX-II, % just divides by 100: 250 + 15% is 250.15, so a 15% increase is typed 250 + 250 × 15%.
- On the fx-82 and SX-II, hyp opens a list of the six hyperbolic functions, and you press a number to choose. On the EL-531, 10s and TI-30X it waits for sin, cos or tan: the calculator lights hyp (HYP on the EL-531 and TI-30X), and CASSim also names the trig keys sinh, cosh and tanh while it waits.
- Errors read as on each calculator: the EL-531 numbers them (Error 1 for a mistake in what was typed, Error 2 for a calculation it cannot do), the TI names them (DIVIDE BY 0, OVERFLOW, MEMORY LIMIT), and the others say Syntax ERROR, Math ERROR or Stack ERROR. CASSim adds a short explanation where the calculator's own is terse; **Explain error messages**, in **CASSim ▸ Settings…**, turns that off to show only the calculator's own words.
- On the HP 10s, % works out the whole calculation as the fx-82MS family does: 250 × 15 SHIFT % gives 37.5, and + straight after gives 287.5; 125 + 10 SHIFT % gives 1,350 (125 + 10 as a percentage of 10). On the EL-531, 250 + 15 2ndF % gives 287.5.
- The HP 10s shows answers of 1,000 and more with a separator (1,150), and Pol( and Rec( put their two results in E and F (RCL F shows the angle or y). On the EL-531 and 10s a decimal below 1 has nine decimal places (0.774596669). On the 10s, = on degrees, minutes and seconds gives a decimal (3); the ° ' " key then shows 3°0′0″. Whole numbers show without the point the EL-531 and 10s put after them (150, not 150.).
- The TI-30X and TI-34 MultiView keys are new and only partly built: mode, the menus, the variables x to c, sto▸, the conversions and (on the TI-34) int÷ (17 int÷ 5 gives 3r2), op1 and op2 (which count n=1, n=2, …) work as on TI-SmartView, and so do data (three lists, L1 to L3), 2nd stat (1-Var Stats, 2-Var Stats and StatVars) and, on the TI-30X, table (type y= in x, enter, then TABLE SETUP: Start, Step, and Auto or Ask-x, where you type each x yourself; ▲ ▼ ◀ ▶ move round the table and its bottom line shows the highlighted value in full; clear goes back to the setup, with Start where you had scrolled to, then empties the field, then goes back to y=, where clearing the line and leaving keeps the function you had). On the TI-30X, 2nd K keeps an operation to repeat: type × 3 at K= and press enter, and K shows at the top of the screen; then 2 enter gives 2×3 = 6 and 5 enter gives 5×3 = 15, and enter on an empty line uses the last answer. K adds its operation to every line, whatever the line is, so `2→x`, ▸% and f◂▸d are syntax errors while it is on and nothing is stored: CASSim's error says that K did it. 2nd K turns it off, and pressed again shows the operation to change. It is not saved with the calculation. ▸simp, MANSIMP and list formulas are not built yet. mode opens a screen of settings: the arrows choose one and enter sets it. There is no ALPHA key: x yzt abc types x, and pressed again y, z, t, a, b and c. The TI-34 has no sin, cos, tan, log or ln keys: they are in the 2nd trig, 2nd log and math menus. On both, a decimal typed in or the ÷ key gives a decimal answer (1 ÷ 3 is 0.333333333), except that the TI-30X keeps an answer with a surd (√8 ÷ 2 is √2); n/d gives a fraction, and ◂▸ or f◂▸d switches. The TI-30X keeps √8 as 2√2 and sin 60° as √3/2; the TI-34 shows them as decimals (◂▸ does not change them) but keeps π. On an error 2nd quit does nothing: clear on a STAT or FRQ DOMAIN error from 2nd stat goes to the data editor, and on any other error (DIVIDE BY 0, for example) back to the line, kept for editing.
- The computer keyboard types the fx-82's keys, so F1 then Ctrl+M is SETUP on the fx-82 but CLR on the HP 10s, as SHIFT MODE is on each.
- The EL-531's M-CLR menu, CA and STAT VAR have not yet been checked against a real calculator.
- Older fx-82 models (such as the fx-82MS) have a linear display and no VERIFY or TABLE.

## Switching calculators

- **Calculator**, in **CASSim ▸ Appearance…**, chooses from the list.
- The **model chip** in the menu bar (between Doc and the mode) shows the current one; click it for the next. Clicking the title on the calculator does the same.
- The mode chip uses the calculator's own names (SD and REG on the 10s, NORMAL on the EL-531), and its tooltip says how to get back to calculating.
- Switching ends a lesson in progress, and puts SETUP back to the new calculator's defaults.

Back to [[Scientific calculator]].
