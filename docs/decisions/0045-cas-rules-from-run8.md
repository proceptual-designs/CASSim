# 0045: CAS rules from emulator check 6, run 8

Status: accepted (2026-12-04). Context: emulator check 6 run 8, part A (R8-A2 to R8-A9, R8-FU-1, R8-FU-2), in `docs/testing/emulator-calc9-results.md` in the evidence repository. The cases are in `corpus/seed/040_check6_run8.yaml`; the triangles are tested in `tests/unit/test_cas_run8.py`. This replaces the guesses recorded under "Check 6, run 7" in `docs/testing/TESTING.md` where they disagree. Warning texts stay CASSim's own wording (NFR-LEG-008).

## 1. The domain warning

**Rule:** the device warns that the result may be defined where the input is not when its working (a) cancels a factor that could be zero, (b) clears a denominator that holds the unknown in order to solve, or (c) uses sin²+cos²=1. In CASSim:

- **Division** (`/` in the evaluator, `division_widens_domain`): the top and bottom share a factor in a variable (`x/x` → 1, `(x²+x)/x`, `(x²-4)/(x-2)`), or the divisor has a polynomial denominator of its own, which goes on top (`1/f1(x)` with `f1(x)=3·x/(x³+x+2)`). A typed quotient that SymPy leaves whole is still cancelled and warned in `_finish`.
- **Derivatives** (`derivative_widens_domain`): the derivative as the product and quotient rules give it is put over the product of its denominators, and a factor cancels (`d/dx(x/(x+1))`, `d/dx(t/√(t²+k))`, `d/dx(ln(x²-1)-ln(1-x))`). Terms over powers of a variable alone are not combined, as the device leaves `-1/x²-2/x³` a sum, so `d/dx(1/x+1/x²)` does not warn. `d/dx(tan(x))` is `1/(cos(x))²`, from (sin²+cos²)/cos², so it warns. A higher derivative warns if any step does.
- **solve and cSolve:** an equation with the unknown in a polynomial denominator (`1/20=(100+2·t)/(3000+20·t)`, `1/f1(x)=0`, `d²/dx²(f1(x))=0`). A quotient of exponentials does not count (run 5, K4 4.1 #18 shows no triangle).
- **tCollect:** when the input, multiplied out, has even powers of both sin(u) and cos(u). This covers `sin(x)²+cos(x)²`, `(sin(x)+cos(x))²` and the dot product of run 5 K7, and not `2·sin(x)·cos(x)`. It replaces "when the sum is multiplied out first", which missed `sin(x)²+cos(x)²`.
- **expand** with no variable still warns when it divides a term out (run 7, R7-A4).

Every row seen with the domain text (runs 7 and 8) and every row seen without a triangle (runs 5 to 8) fits. Some run 5 triangles were never opened, so their text is not known (K4 5.1 #9, the solve of a piecewise integral, and K4 6.1 #8 and #10). (c) is the narrowest part: it is seen only through `tCollect` and the derivative of tan, and why the device treats the identity as widening the domain is not known.

## 2. fMin and fMax

- **An end at ±∞** is the answer when the least (or greatest) value is only approached there: `fMin(ⅇ^x,x)` is `x=-∞`. A value approached at an open finite end (`fMax(-x^2,x)|x>1`) still echoes the call.
- **A squared sine or cosine:** when f' is a product of a sine and a cosine (sin(x)², cos(x)²), the device numbers the zeros of each factor with an integer of its own, the cosine's first, and gives the family where the extremum is between `x=-∞` and `x=∞`. Only sin² and cos² have been seen (R8-A6, R7-A10); the rule for f' of that form is a narrow one. Why ±∞ appear is not known.
- **An offset half a step from 0** goes below it: `fMin(cos(2·x),x)` is `x=(2·n-1)·π/2`, not `(2·n+1)·π/2`.

## 3. solve: families of solutions

Families that hold -x for every x they hold (a cosine's solutions, ±a+2·n·π) are written about 0 and factored: `cos(x)=1/2` gives `x=(6·n1-1)·π/3 or x=(6·n1+1)·π/3`, `cos(x)=-1` gives `x=(2·n1-1)·π`. Others keep the sum form: `sin(x)=1/2` gives `x=2·n1·π+π/6 or x=2·n1·π+5·π/6`, `tan(x)=1` gives `x=n1·π+π/4`. Families that merge into one with a smaller step are factored as before (`(2·n1-1)·π/2` for cos(x)=0). The symmetry test is a reading of six cases, not a documented rule.

## 4. The arbitrary-integer counter

The `n` counter runs through a Problem (decision 0034 item 4), and an answer uses up integers it does not show: a squared sine or cosine in fMin and fMax uses two (R8-A6: n2, n4, n5, n7 in one Problem). `ArbitraryConstants.held` records them.

## 5. Logarithms in one base

Logarithms of rational numbers in one base are combined as natural logarithms are: `log(2)+log(5)` is 1, `2·log(5)+log(4)` is 2. A combined logarithm that is not a whole power of the base is kept as one (`log(2)+log(3)` is `log(6)` since run 9, drawn `log₁₀(6)` as the device writes it; see section 7).

## 6. A bound on the unknown with a parameter

A bound that the root does not decide is carried into the answer: `solve(x^2=4,x)|0<x<a` is `x=2 and a>2` (R8-A9), with the warning that the condition may not have been used.

## 7. Run 9 changes (2026-12-10)

Emulator check 6 run 9 (`emulator-calc10-results.md` part A, the tutorials check's second run and the Catalog sweep, part F) amends sections 1, 3 and 5. The cases are in `corpus/seed/041_check6_run9.yaml`; the triangles are tested in `tests/unit/test_cas_run9.py`.

- **solve** (section 1): a number over a power of the unknown alone is not a denominator that warns: `solve(1/x=2,x)` shows no triangle, while `1/f1(x)=0` and `1/20=(100+2·t)/(3000+20·t)` still do.
- **Derivatives** (section 1): only a derivative that is the secant squared (times a factor) warns; `d/dx(x·tan(x))`, a sum, does not, and its tan(x) and 1/cos(x)² are put over one denominator, `(sin(x)·cos(x)+x)/(cos(x))²`.
- **tCollect** (section 1): a sine or cosine power left over is reduced to multiple angles, `tCollect(cos(x)^2)` is `(cos(2·x)+1)/2`, and an even one warns. Only cos² has been seen; sin² and odd powers follow by guess.
- **Underflow:** fMin or fMax answering `x=∞` alone where an exponential in the expression goes to 0 shows a triangle (`fMin(ⅇ^(-x),x)`); `fMin(ⅇ^x,x)`, `x=-∞`, does not. The asymmetry is as seen; the reason is not known.
- **Families** (section 3): a lone family is written with its offset in (-step/2, step/2], multiplied out: `x=2·n1·π-π/2` for sin(x)=-1.
- **Logarithms** (section 5): the Nspire prints a logarithm over ln(10) as `log(…)`, drawn `log₁₀(…)` (the `common_log` convention). Other bases still print as a quotient of `ln`s.
- **Functions of a sum:** a one-argument function of a sum whose value has the sum as a factor once is written with it taken out (`sum_argument_factored`): `f(x+h)` is `(h+x)·(h+x-3)` for f(x)=x²-3·x (tutorial T10). A name called with itself in its arguments, `x(4-x)`, is an "Invalid implied multiply" error (`own_name_call_errors`, T15; the Reference Guide's example is `x(x+1)`).

## 8. Run 10 changes (2026-12-11)

Emulator check 6 run 10 (`emulator-check6-run10-results.md` part O, in a new document set to Radian, Auto, Rectangular, Float 8) amends sections 1, 3 and 5 and section 7. The cases are in `corpus/seed/042_check6_run10.yaml`; the triangles are tested in `tests/unit/test_cas_run10.py`.

- **solve** (section 1, replacing section 7's first item): a cleared denominator that is a power of the unknown alone does not warn, whatever is over it: `solve((x+1)/x=2,x)` and `solve(1/x^2=4,x)` show no triangle, `solve(1/(x-1)=2,x)` does (R10-O1).
- **Derivatives with tan** (section 1, replacing section 7's second item): the derivative of tan(u) is taken as u'/(cos(u))², and tan(u) elsewhere is written sin(u)/cos(u), all over one denominator with the numerator's common factor taken out: `d/dx(tan(2·x))` is `2/(cos(2·x))²`, `d/dx(sin(x)·tan(x))` is `sin(x)·((cos(x))²+1)/(cos(x))²`, `d/dx((tan(x))²)` is `2·sin(x)/(cos(x))³`. **Warning rule:** a term of that derivative warns when it is a number over (cos(u))² alone (the derivative of tan(u), from sin²+cos²=1) or when a tan(u) in it meets a cos(u), which cancels (`cos(x)·tan(x)` is `sin(x)`). It fits all five cases seen: tan(x), tan(2·x) and sin(x)·tan(x) warn; x·tan(x) and (tan(x))² do not (R8-A3, R9-A2, R10-O2). It is a reading of five cases, not a documented rule. CASSim writes `(cos(x)^2+1)·sin(x)`, SymPy's factor order, where the device puts sin(x) first.
- **tCollect** (section 7): a numerator of sines and cosines with a multiple angle in it has the highest multiple angle first and a leading minus taken out: `-(cos(2·x)-1)/2` for sin(x)², `-(sin(3·x)-3·sin(x))/4` for sin(x)³, `(sin(3·x)+sin(x))/4` for sin(x)·cos(x)². A sum that is not a numerator keeps a positive term first, `41-40·cos(3·t/2)` (run 6). The triangle rule is unchanged (sin² and sin·cos² warn, sin³ does not).
- **Families** (section 3): two families with one step that are not symmetric about 0 are written with the offset nearest 0 first, moved about 0, and the other in the step after it: `sin(x)=-1/2` gives `x=2·n1·π-π/6 or x=2·n1·π+7·π/6` (a and π-a with a=sin⁻¹(-1/2)); `sin(x)=1/2` keeps π/6 and 5·π/6 (R10-O5).
- **Logarithms** (section 5): any whole-number base is kept: `log(3,2)` is `log₂(3)` (text `log(3,2)`), and `d/dx(log(x))` is `log₁₀(ⅇ)/x`: a quotient of polynomials over ln(10) alone is written with `log₁₀(ⅇ)` (R10-O6). Only base 10 takes the `log(ⅇ)` form; `∫10^x dx` stays `10^x/ln(10)` until seen.
- **getMode** gives whole numbers even in Approximate mode: `16`, not `16.` (R10-O9).
- **nfMax and nfMin** with no bound on the side where the extremum lies give where the search ends, `nfMax(x,x)` is `1.ᴇ13` (R10-O10); `nfMin(x,x)` is `-1.ᴇ13` by guess.
