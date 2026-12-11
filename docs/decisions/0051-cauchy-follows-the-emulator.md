# 0051: Cauchy follows the ClassPad emulator on Main's history, templates and graph format

Status: accepted 2026-12-11 (Simon). Requirements: FR-CALC-004, FR-DEV-001, FR-GRAPH-002. Design: SDD-16 section 5.5. Evidence: `classpad-check3-results.md` (N13, N14, O7, O14) and `classpad-tutorials-results.md` ("Second run: CT9–CT27": CT10, CT14, CT22, CT23, CT25) in the evidence repository.

## Context

Emulator check 3 and the tutorials check found places where Cauchy did something sensible that the ClassPad does not: ▲ brought the last entry back to be edited; Math1's `{■` typed a brace; the Advance keyboard's Γ and Fourier keys typed line forms that stayed unevaluated; a sequence's answer was written with calls (`{a(n)=2^(n-1)}`); the `y=` button did nothing and there was no palette of line types; the graph had no axis numbers or grid; and `0.5⇄½` switched Standard and Decimal. The bar is "close enough not to confuse a student or teacher", and the tutorials teach the device's key presses, so each difference would teach a habit that fails on the real calculator.

## Decision

Follow the emulator on each (Simon, 2026-12-11):

1. **Main's history selection.** ▲ selects the last result, then its entry, then up the history; ▶ or a tap gives a cursor in an entry; ⌫ on a selected entry empties it; typing while something is selected does nothing; EXE on a selected entry calculates that pair again in its place, and on a selected result runs its entry again as a new pair at the bottom (check 4, P9); `0.5⇄½` converts only the selected result and leaves the Basic Format. The lessons that used ▲ teach ▲ ▲ ▶ (Fix a mistake) and ▲ EXE (Complex solutions).
2. **Templates.** `{■` is the simultaneous equations template (two rows and a variables box after a bar, `solve({…},{x,y})`); Γ is `Γ(□)` and Fourier `F□(□)[□]`, both worked out (Γ by SymPy's gamma, Fourier by SymPy's transform with the guide's five pairs of constants). These are new shared template kinds (`SOLVE_SYSTEM`, `GAMMA`, `FOURIER`); only the ClassPad's keys put them in, and only its dialect reads `gamma(` and `fourier(` back as templates.
3. **Sequence subscripts.** Entries keep `aₙ₊₁` as typed, and an answer to one is shown `{aₙ=2ⁿ⁻¹}`.
4. **Graph & Table.** The ▼ beside `y=` opens the 13-type palette (only `y=` built at first, the rest greyed; check 4 adds more); the graph starts with Axes Number and Grid Line, and Graph Format has Axes and Grid.
5. **Check 4** (`classpad-check4-results.md`, Part P; SDD-16 section 5.6): −1 has no axis number and the origin's `O` is bold; the grid is cyan (P13); Trace with Grid off draws a dotted line from the y axis to the point (P3); Broken Thick and Dot Plot Type have the device's dash lengths (P4); Zoom ▸ Round changes y as well as x (P7); the Catalog's All leaves out the symbol-led names (P1); the Graph Editor's `r=`, `x=` and `y` inequality types are built (P12; `xt=`, the x inequalities and `y◆` still greyed).

## Where CASSim guesses

Rows P14 onwards of `classpad-emulator-check4.md` in the evidence repository: ▲ and ▼ while an entry is being changed, ◀ on a selected entry, typing with an entry selected, `0.5⇄½` on an irrational decimal, ▶ from the first row of the `{■` template and the key with Line on, which Fourier box is ω and where its fourth argument comes from, how the axis numbers thin out in a wide window, and the grid's dots.
