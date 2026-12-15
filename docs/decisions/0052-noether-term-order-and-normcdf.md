# 0052: Noether follows TI's term order and normCdf; deliberate differences are listed

Status: accepted 2026-12-13 (Simon). Requirements: FR-CALC-004, FR-DEV-001. Evidence: `emulator-check6-run11-results.md` (U1, U2, U4, L4, L7, L9, P2, P7, T1, T3) and `nspire-tutorials-results.md` (T33, T35) in the evidence repository; `docs/testing/ingest-2026-12-13.md` there.

## Context

Run 11 and the tutorials check found three kinds of difference from the emulator: the order Noether writes terms and factors in, normCdf's last digit, and a handful of places where CASSim behaves differently on purpose.

## Decision

1. **Term order.** Noether writes sums and products in TI's order: the main variable (x) first, descending powers, coefficients factored as the device factors them, and constant factors such as `tan(1)` before variables (`2·tan(1)·x`, not `2·x·tan(1)`; `2·h·x+h·(h-3)`; `g(y)+y`). It touches every result, so it is its own slice, with the corpus updated as it goes. Built so far (2026-12-14), as dialect conventions in `core/conventions.py`: `imaginary_last`, ⅈ after the rest of a term outside an exponent (`π/2·ⅈ`, `√(2)/2·ⅈ`, nine corpus answers), and `main_variable`, x's powers lead a sum, highest first, when every term holds x only as a power that is a factor (`x+h`, `(x+h)·(x+h-3)`, `x²+2·h·x+h²`). The corpus survey went from 795 answers in the device's exact text to 805, and from 28 that differ only in order to 19. Still to do, with Cowork rows first where the rule is unsure: taylor in ascending powers, propFrac's remainder first, the polar form's exponent (`ⅇ^(2·ⅈ·π/3)`), `ⅇ^x·y²`, `sin(2·a²·π)`, and sums of arctangents.
2. **normCdf.** Noether's normCdf copies TI's approximation (Abramowitz and Stegun 26.2.17), which matches the device in every value checked, including its eighth-digit error (`0.89999993`, not `0.9`).
3. **Deliberate differences stay, and are listed.** Where CASSim differs from the device on purpose, the choice is kept for now and recorded in `docs/design/deliberate-differences.md`, with the reason and the evidence. A new deliberate difference is added there in the same commit that makes it.
4. **Histogram bins.** The default bin width and alignment rule (it fits the seven cases of run 11 T1 and T3) is kept; more cases are checked only if someone reports a problem.

5. **A search that runs off towards a limit.** `nfMax(-ⅇ^(-x),x)` stays `1.ᴇ13`, where CASSim's search ends, with CASSim's own warning that there is no true maximum or minimum (run 11 Q6; the device gives `2301.` with an underflow warning). Listed as a deliberate difference.
