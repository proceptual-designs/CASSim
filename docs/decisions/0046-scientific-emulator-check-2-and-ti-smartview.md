# 0046: CASSim Scientific follows emulator check 2 and TI-SmartView; one generic TI-30X

Status: accepted 2026-12-05 (Simon); check 3 added 2026-12-11. Requirements: FR-FX-DSP-002, FR-FX-DSP-004, FR-FX-DSP-006, FR-FX-DSP-008, FR-FX-FNC-002, FR-FX-FNC-005, FR-FX-FNC-006, FR-FX-FNC-008, FR-FX-STA-001, FR-FX-UI-005, FR-FX-UI-008. Changes decision 0041 (items 4 and 5, and the 10s percent rule it repeated), SDD-14 and the SRS rows named here.

## Context

Two emulator runs on 2026-12-04 and 05, both in the evidence repository (decision 0039):

- **Scientific check 2** (`docs/testing/emulator-scientific2-results.md`, shots in `scientific-shots-2/`): the rows check 1 left and the rows where decision 0041 had inferred CASSim's behaviour, on the makers' PC emulators of the fx-82AU PLUS II 2nd edition, the SX-II MATRIXn, the HP 10s and the EL-531TH.
- **TI-SmartView 2.1.3** (`docs/testing/emulator-ti-multiview-results.md`, shots in `ti-shots/`): the TI-30XS MultiView and TI-34 MultiView layouts, which had been built from the guidebooks only, and a comparison of the TI-30X models SmartView offers (part G).

Both are emulators, not handhelds. Where they contradicted CASSim, CASSim now follows them. The tests are `tests/devices/scientific/test_scientific_check2.py` and `test_scientific_ti_smartview.py`.

## Decision

1. **fx-82 and SX-II.**
   - A degrees-minutes-seconds answer is `3°0′0″`; only the entry repeats `°` (A3, A4). The EL-531 and TI show the same marks; the HP 10s keeps `°` three times (check 1, B6).
   - **Ran#** gives exact thousandths, so MathO shows a fraction first (`383/500`), and S⇔D the decimal; LineO shows the decimal (A6, B4). This replaces 0041 item 5.
   - In the **hyp menu** only the number keys choose; sin, cos and tan do nothing, and no mark is lit while it shows (A12). The lit hyp key, the `hyp` mark and the sinh names stay for the calculators where hyp is a prefix (the 10s, which lights `hyp`; the EL-531, which lights `HYP`; the TI-30XS). This narrows 0041 item 4.
   - In the **STAT data table** SHIFT DEL does nothing; SHIFT 1 there shows `1:Type 2:Data 3:Edit`, and Edit ▸ Ins puts a row holding 0 above the cursor (A9). Del-A clears the table.
   - **Multi-statements** (fx-82): ALPHA x³ types `:`; = runs the first statement with `Disp` lit, = again the next, and after the last the first again (A10). ◀ or ▶ edits the whole entry again.
   - Confirmed, nothing to change: 1÷200 is 0.005 after a reset (Norm 2), and the ×10⁻³ form is Norm 1's (B3).
2. **HP 10s.**
   - Pol( and Rec( put their results in **E and F**, not X and Y, and the answer line shows only r (or x) (C7, C8).
   - Answers of 1,000 and more show a **thousands separator** (`1,150`, `1,350`); the stored value is unchanged (C1, C3).
   - **Percent** is unchanged and now recorded correctly: A × B % is B% of A and + or − straight after adds it on or takes it off (1000 × 15 % then + is 1,150); A + B % is A + B as a percentage of B (125 + 10 % is 1,350); A − B % is the change as a percentage of B. 0041 and FR-FX-FNC-008 had said 125 + 10 % is 137.5 on the 10s, which is the EL-531's rule only.
   - A decimal below 1 shows ten digits with its leading 0, the last cut off: `0.774596669`, `0.866025403` (check 1 B4 and C5).
3. **EL-531.**
   - A decimal below 1 shows ten digits with its leading 0: r is `0.774596669` (D5). Whether the EL cuts or rounds the last digit is not yet known; CASSim cuts, as the HP does.
   - a b/c on a decimal answer goes back to the mixed form: 1⌟2⌟3, 2ndF d/c gives 5⌟3, a b/c 1.666666667, a b/c again 1⌟2⌟3 (D3).
   - ANS is ALPHA = and 2ndF = does nothing, as CASSim already had (D2).
4. **TI-30XS and TI-34 MultiView** (TI-SmartView).
   - The **÷ key gives a decimal**: 1 ÷ 3 is 0.333333333, 7 ÷ 2 is 3.5; n/d and ◂▸ give fractions, so f◂▸d on 3.5 gives 7/2 (A2, A5, E3, F4). A decimal typed in still gives a decimal.
   - The TI-30XS keeps surds, π and exact trig values, sin(30°) in RAD too (`1/2`); the TI-34 keeps π only, and shows surds and trig values as decimals (A7, H1). x⁻¹ gives a fraction on both.
   - A decimal below 1 shows ten digits with its leading 0, the last rounded (`0.333333333`, `0.866025404`).
   - Errors read `DIVIDE BY 0` over `Error`; mode does nothing on an error screen, and clear returns to the entry, kept (A9, H3).
   - `Recall Var` and `Clear Var` (B5). StatVars spells `minX maxX minY maxY` and numbers items past 9 `A:` to `L:` (D3, D8).
   - Quartiles with frequencies that are not whole numbers are values: CASSim takes the value where the running total of the frequencies first reaches n/4, n/2 and 3n/4 (Q1 2, Med 3, Q3 3 for 2, 3, 4 with 1.5, 2, 1: D5). This is a reading of one case. A frequency of 100 is taken; only a negative one is `FRQ DOMAIN` (D6).
   - The TI-34's int÷ shows `3r2` (F1); op1 and op2 show a counter, `n=1`, `n=2`, which starts again at 1 on the other op or a new number (F2).
5. **One generic TI-30X.** On TI-SmartView the TI-30XB MultiView has the TI-30XS's keys, mode screen and answers. The TI-30X Plus, Pro and Prio MathPrint are a later family with another keypad (combined ln/log, `EE`, `π e i`, a full-word mode screen with complex settings). The smallest change is a new name: the layout built on the TI-30XS is now **T-30X series** in the Calculator list, with notes saying it follows the TI-30XS MultiView and that the TI-30XB is the same. Its id stays `ti30xs`, so saved and shared calculations still open. The TI-34 MultiView layout stays as it is. A layout for the Plus, Pro and Prio family would be a new layout, not part of this one.

## Not changed, and why

- **HP 10s Rec(2,60) shows 0.999999999** (C8). CASSim shows 1. The HP's own rounding cannot be found from one value; check 3 asks for more Pol( and Rec( values before CASSim copies it.
- **The TI's look** (inverse video for the chosen setting, menu tab and cursor; the indicator line; four data rows in the editor; the foot line `L1(1)=`) waits for a screen redesign of the TI layouts (A1, A10, B1, B3, C1, C6). CASSim's `[ ]`, `▸` and lower-case tab names stand for inverse video until then.
- **◂▸ on the TI makes a new history line** each press (A6); CASSim switches the answer in place. Also a history change.
- **Not built yet:** the TI-34's MANSIMP (unsimplified fractions with `↓`, ▸simp and `Fac=`; A1, F3, F5, H2), list formulas and conversions (C7), the TI-30XS table and K constant (E1, E2; both built since, K on 2026-12-23), insert in the TI data editor (C5) and fractions kept in a list cell (C3). MANSIMP is the TI-34's default, so CASSim's TI-34 simplifies where the calculator would not; check 3 asks how unsimplified fractions add and multiply before it is built.

## Consequences

- The rows CASSim now guesses (the SX-II's Edit ▸ Ins and multi-statements, the EL's rounding, the TI-34's surds under ◂▸, √8 ÷ 2 on the TI-30XS, quartiles for other frequencies) are in the next check's brief, `docs/testing/emulator-scientific3-brief.md` in the evidence repository.
- The trailing decimal point the EL-531 and HP 10s show after a whole number (`150.`) is not copied; Simon to decide.

## Check 3 (2026-12-11)

Emulator check 3 (2026-12-10; `docs/testing/emulator-scientific3-results.md` in the evidence repository, shots in `scientific-shots-3/`) ran the rows above on the same emulators. Where it contradicted CASSim, CASSim now follows it, except where Simon decided otherwise (2026-12-11). The tests are `tests/devices/scientific/test_scientific_check3.py` and, for E12, `test_scientific_ui.py`.

Changed:

- **fx-82 history** (A1): ▲ reaches 15 calculations, not 30 (the other calculators keep 30). The emulator's limit is probably memory, not a count; check 4 asks with long entries.
- **Multi-statements** (A2, A3, B3): ◀ and ▶ do nothing while a statement shows with `Disp`; after the last one they edit the whole entry. An empty statement (`1::2`) is a Syntax ERROR only when = reaches it, so the first = shows `1`; ◀ then puts the cursor on the colon after the empty statement. An entry that starts with `:` is an error at once. The SX-II has the colon too (ALPHA x³), and runs multi-statements as the fx-82 does.
- **STO on the fx-82 and SX-II** (A4): STO then a letter adds `→A` to the end of the entry and runs it: `2→A` / `2`; `2:A×3` STO A runs `2` (with `Disp`), then `A×3→A` / `6`, and A is 6. After an answer, or on an empty line, it is still `Ans→A`. The SX-II's STO was not seen; CASSim guesses it is the fx-82's.
- **HP 10s degrees, minutes and seconds** (C8): = on `2°20°30°+0°39°30°` gives the decimal `3`; the ° ' " key then shows the degrees, minutes and seconds, and again the decimal. Simon's decision: they are written `3°0′0″` with the minute and second marks (the emulator shows `3°0°0.`), so every calculator now writes them the same way. This replaces item 1's "the HP 10s keeps ° three times" and that part of FR-FX-DSP-008.
- **EL-531 ENG** (D8): ENG shows at most ten digits: `624.0000000×10⁻³` with TAB 9, not `624.000000000`. FIX and SCI already matched.
- **TI-30XS ÷** (E4, E5): ÷ gives a decimal unless the answer has a surd: `√8÷2` is `√2`, `√2÷2` is `√2/2`, but `π÷2` is `1.570796327` and `1÷3` is `0.333333333`. This narrows item 4's "the ÷ key gives a decimal". On the TI-34 surds are decimals anyway.
- **TI quartiles with frequencies that are not whole** (E8): when the running total equals the position exactly, the quartile is the mean of that value and the next: Q1 of 2, 3, 4 with 0.5, 0.5, 3 is `3.5`. D5 (2, 3, 4 with 1.5, 2, 1) and E9 still give their values.
- **TI STAT errors** (E11, F10): clear on a `STAT` or `FRQ DOMAIN` error from CALC goes to the data editor with the cursor on L1(1), even when the calculation was started from the home screen; 2nd quit does nothing on that screen. Other errors still go back to the entry.
- **TI-34 ◂▸** (F3): never gives a surd: √8 stays `2.828427125`. The extra history line each press makes is left for the history change (DEC14).
- **TI-30XS hyp mark** (E12): it reads `HYP`, as on the EL-531.

Not changed, and why:

- **Trailing point and `'` separators** (C10, D3, D4): the HP 10s and EL-531 show `150.` after a whole number, and the EL-531 writes `1'234'500.`. Simon's decision: CASSim shows `150` and `1234500` (the 10s keeps its commas, `1,234,500`), with no trailing point. This settles the question left under Consequences above.
- **HP 10s Rec(2,60)** (C5): the emulator stores 0.999999999… (Ans−1 is −1.19×10⁻¹³). CASSim keeps `1`: a floating-point error is not copied.
- **HP 10s Rec(1,90)** (C4): the emulator showed Syntax ERROR while storing E and F; taken as an emulator fault. CASSim keeps `0`, F `1`.
- **TI-34 MANSIMP** (F4 to F6): waits for Simon; check 4 asks how unsimplified fractions add, multiply and simplify.

## Check 4 (2026-12-11)

Emulator check 4 (2026-12-11; `docs/testing/emulator-scientific4-results.md` in the evidence repository, shots in `scientific-shots-4/`) asked the questions check 3 left. CASSim now follows it; the tests are `tests/devices/scientific/test_scientific_check4.py`.

Changed:

- **fx-82 and SX-II history** (A1, B3): the history is limited by memory, not a count. The fx-82 reaches 15 short calculations (`26` … `40`) but only 7 long ones (`123456789×987654321` and the like); the SX-II reaches 16 short ones. CASSim models this as an approximation: each calculation costs its entry's length in items plus 14, and the oldest go once the total passes 240 on the fx-82 or 256 on the SX-II. That reproduces all three counts; other lengths are a guess. The other calculators keep 30. This replaces check 3's "15 calculations".
- **STO on an empty line** (A2): after AC, SHIFT RCL then a letter shows nothing and stores nothing (A keeps its value). STO on an answer is still `Ans→A`. The SX-II is taken to do the same (not seen).
- **TI-30XS surd order** (E1): in a sum of a surd and a rational the surd comes first: `(1+√2)÷2` is `(√2+1)/2`, stacked. CASSim puts the rational term last on the TI MultiView only; the Casio surds extra keeps `(1+√2)/2` (Simon, 2026-12-11: TI only, as no Casio order was checked).
- **TI errors** (E2): on `DIVIDE BY 0` (and any other error from the home screen) 2nd quit does nothing; clear goes back to the home screen with the entry (`1÷0`) kept for editing, which CASSim already did. STAT and FRQ DOMAIN errors still go to the data editor (check 3).
- **EL-531 SET UP** (D1): in NORM1 and NORM2 the menu shows `0:FSE` and an unnumbered `TAB` whose key does nothing; `1:TAB` is offered once FIX, SCI or ENG is set.

Already matched: `Sx=Error` with frequencies that are not whole (E3; σx is given), and A3, B1, B2, F3, F4, F5, F7. Not changed: the TI-30XS showed σx as `0.856956825` (the line fits 16 characters with its `4↑` label); CASSim shows `0.8569568251`.

**TI-34 MANSIMP** (F1, F2, F6): settled by check 4, not built yet (Simon, 2026-12-11: it is built with the TI screen redesign, so the TI display code is reworked once). With MANSIMP, adding and subtracting use the lowest common denominator and do not then simplify: `1/6+1/3` and `2/3−1/6` are `↓3/6`, `1/4+1/6` is `5/12` (already in lowest terms, so no `↓`). Products multiply straight across: `3/4×2/3` is `↓6/12`. ▸simp divides by the smallest prime factor and shows `Fac=` (`Fac=2` `↓3/6`, then `Fac=3` `1/2`); ▸simp n divides by n with no `Fac=` (`6/12▸simp 6` is `1/2`). Mixed numbers are kept (`↓1 2/4`), and `ans×2` after `5/12` is `↓10/12`.
