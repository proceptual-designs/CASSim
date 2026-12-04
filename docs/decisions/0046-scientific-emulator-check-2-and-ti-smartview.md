# 0046: CASSim Scientific follows emulator check 2 and TI-SmartView; one generic TI-30X

Status: accepted 2026-12-05 (Simon). Requirements: FR-FX-DSP-002, FR-FX-DSP-004, FR-FX-DSP-006, FR-FX-DSP-008, FR-FX-FNC-002, FR-FX-FNC-005, FR-FX-FNC-006, FR-FX-FNC-008, FR-FX-STA-001, FR-FX-UI-005, FR-FX-UI-008. Changes decision 0041 (items 4 and 5, and the 10s percent rule it repeated), SDD-14 and the SRS rows named here.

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
- **Not built yet:** the TI-34's MANSIMP (unsimplified fractions with `↓`, ▸simp and `Fac=`; A1, F3, F5, H2), list formulas and conversions (C7), the TI-30XS table and K constant (E1, E2), insert in the TI data editor (C5) and fractions kept in a list cell (C3). MANSIMP is the TI-34's default, so CASSim's TI-34 simplifies where the calculator would not; check 3 asks how unsimplified fractions add and multiply before it is built.

## Consequences

- The rows CASSim now guesses (the SX-II's Edit ▸ Ins and multi-statements, the EL's rounding, the TI-34's surds under ◂▸, √8 ÷ 2 on the TI-30XS, quartiles for other frequencies) are in the next check's brief, `docs/testing/emulator-scientific3-brief.md` in the evidence repository.
- The trailing decimal point the EL-531 and HP 10s show after a whole number (`150.`) is not copied; Simon to decide.
