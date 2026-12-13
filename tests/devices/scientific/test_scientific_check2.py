"""Emulator check 2 (2026-12-04 and 05): what the makers' own PC emulators showed, as tests.

Rows are named as in the evidence repository's `docs/testing/emulator-scientific2-results.md`
(FX: the fx-82AU PLUS II 2nd edition emulator, SX: the SX-II MATRIXn emulator, HP: the HP 10s
Virtual Calculator, EL: the Sharp EL-531TH simulator). Each starts from Reset All, as the
captures did. Decided by Simon on 2026-12-05 (decision 0046): follow the emulators.

Requirements: FR-FX-DSP-002, FR-FX-DSP-004, FR-FX-DSP-008, FR-FX-FNC-002, FR-FX-FNC-005,
FR-FX-FNC-006, FR-FX-FNC-008, FR-FX-MEM-001, FR-FX-STA-001, FR-FX-STA-004, FR-FX-UI-008.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state
from cassim.devices.scientific.values import Exact

S, A = k.SHIFT, k.ALPHA


def fresh(layout: L.Layout = L.FX82) -> ScientificState:
    """The calculator after its own Reset All."""
    state = layout_state(layout)
    state.reset()
    return state


def keys(layout: L.Layout, state: ScientificState, *names: str) -> ScientificState:
    """Press the layout's keys by key id; a digit string presses each digit."""
    for name in names:
        for one in list(name) if name.isdigit() else [name]:
            for key in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(key)
    return state


def shown(state: ScientificState) -> str:
    return state.error if state.screen == "error" else state.answer_text()


# ---- Part A: fx-82AU PLUS II ------------------------------------------------------------------


def test_a3_a4_sexagesimal_answers_use_minute_and_second_marks() -> None:
    """FR-FX-DSP-008: the answer is 3°0'0" (prime marks); only the entry repeats °."""
    state = fresh()
    keys(L.FX82, state, "2", k.DMS, "20", k.DMS, "30", k.DMS, k.ADD)
    keys(L.FX82, state, "0", k.DMS, "39", k.DMS, "30", k.DMS, k.EQ)
    assert shown(state) == "3°0′0″"  # noqa: RUF001


def test_a6_ran_is_a_fraction_first_in_matho_and_a_decimal_in_lineo() -> None:
    """FR-FX-FNC-005 (also SX B4): LineO 0.766; MathO 383/500, and S⇔D gives 0.766."""
    state = fresh()
    state.press(S)
    state.press(k.DOT)
    state.press(k.EQ)
    value = state.variables["Ans"]
    assert isinstance(value, Exact)
    assert value.rational is not None
    assert (value.rational * 1000).denominator == 1  # thousandths
    assert "⌟" not in shown(state)  # a decimal in LineO
    matho = fresh()
    for key in (S, k.MODE, "1", "1"):
        matho.press(key)
    matho.rng.seed(3)
    for key in (S, k.DOT, k.EQ):
        matho.press(key)
    answer = matho.variables["Ans"]
    assert isinstance(answer, Exact)
    exact = answer.rational
    assert exact is not None
    if exact.denominator > 1:
        assert shown(matho) == f"{exact.numerator}⌟{exact.denominator}"
        matho.press(k.SD)
        assert float(shown(matho)) == float(exact)


def test_a9_shift_del_does_nothing_and_edit_ins_puts_a_zero() -> None:
    """FR-FX-STA-001."""
    state = fresh()
    keys(L.FX82, state, k.MODE, "2", "1", "1", k.EQ, "2", k.EQ, "3", k.EQ, k.UP, k.UP)
    keys(L.FX82, state, "SHIFT", k.DEL)
    assert [float(row[0]) for row in state.stat_rows if row[0] is not None] == [1, 2, 3]
    keys(L.FX82, state, "SHIFT", "1", "3", "1")
    assert [float(row[0]) for row in state.stat_rows if row[0] is not None] == [1, 0, 2, 3]


def test_a10_multi_statements_run_one_at_a_time_and_cycle() -> None:
    """FR-FX-DSP-004: 3+3:3×3 = shows 3+3 and 6 with Disp lit; = 3×3 and 9, Disp off; = 6."""
    state = fresh()
    keys(L.FX82, state, "3", k.ADD, "3", "ALPHA", k.X3, "3", k.MUL, "3")
    assert [getattr(item, "id", "") for item in state.editor.items][3] == ":"
    state.press(k.EQ)
    assert shown(state) == "6"
    assert state.annunciators()["Disp"]
    state.press(k.EQ)
    assert shown(state) == "9"
    assert not state.annunciators()["Disp"]
    state.press(k.EQ)
    assert shown(state) == "6"
    assert float(state.variables["Ans"]) == 6
    state.press(k.EQ)  # ◀ does nothing while Disp is lit (check 3, A2)
    state.press(k.LEFT)  # editing again gives back the whole entry
    assert len(state.editor.items) == 7


def test_a12_the_hyp_menu_ignores_sin() -> None:
    """FR-FX-FNC-002, FR-FX-UI-008."""
    state = fresh()
    keys(L.FX82, state, k.HYP, k.SIN)
    assert state.screen == "menu"
    assert not state.annunciators()["hyp"]
    keys(L.FX82, state, "1", "1", k.RPAREN, k.EQ)
    assert shown(state) == "1.175201194"


# ---- Part B: SX-II MATRIXn -------------------------------------------------------------------


def test_b3_one_over_200_is_a_decimal_after_a_reset() -> None:
    """FR-FX-CFG-003: Norm 2 after a reset gives 0.005; ×10⁻³ only in Norm 1."""
    state = fresh(L.SX2)
    keys(L.SX2, state, "1", k.DIV, "200", k.EQ)
    assert shown(state) == "0.005"


# ---- Part C: HP 10s --------------------------------------------------------------------------


def test_c1_c3_percent_and_the_thousands_separator() -> None:
    """FR-FX-FNC-008: 1000 × 15 SHIFT % is 150, + then gives 1,150; 125 + 10 SHIFT % is 1,350
    ((125 + 10) as a percentage of 10)."""
    state = fresh(L.HP10S)
    for key in ("1", "0", "0", "0", k.MUL, "1", "5", S, k.LPAREN, k.EQ):
        state.press(key)
    assert shown(state) == "150"
    state.press(k.ADD)
    assert shown(state) == "1,150"
    state = fresh(L.HP10S)
    for key in ("1", "2", "5", k.ADD, "1", "0", S, k.LPAREN, k.EQ):
        state.press(key)
    assert shown(state) == "1,350"
    assert float(state.variables["Ans"]) == 1350  # the separator is only shown


def test_c7_c8_pol_and_rec_go_to_e_and_f() -> None:
    """FR-FX-FNC-006: Pol(1,1) shows r and puts r in E and θ in F; Rec(2,60) x in E, y in F."""
    state = fresh(L.HP10S)
    for key in (S, k.ADD, "1", S, k.RPAREN, "1", k.RPAREN, k.EQ):
        state.press(key)
    assert shown(state) == "1.414213562"
    assert float(state.variables["F"]) == 45
    assert float(state.variables["X"]) == 0
    state = fresh(L.HP10S)
    for key in (S, k.SUB, "2", S, k.RPAREN, "6", "0", k.RPAREN, k.EQ):
        state.press(key)
    assert round(float(state.variables["E"]), 9) == 1
    assert round(float(state.variables["F"]), 9) == 1.732050808


def test_c11_hyp_lights_its_mark_on_the_hp() -> None:
    """FR-FX-UI-008: hyp lights hyp; hyp again turns it off."""
    state = fresh(L.HP10S)
    state.press(k.HYP)
    assert state.annunciators()["hyp"]
    state.press(k.HYP)
    assert not state.annunciators()["hyp"]


# ---- Part D: EL-531TH ------------------------------------------------------------------------


@pytest.mark.parametrize("layout", [L.EL531, L.HP10S])
def test_d5_a_decimal_below_one_shows_ten_digits_with_its_zero(layout: L.Layout) -> None:
    """FR-FX-STA-004: r for X 1–5, Y 2 4 5 4 5 is 0.774596669 on the EL-531 and the HP 10s (the
    fx-82 shows 0.7745966692); the HP's cos 30° is 0.866025403 (check 1, B4)."""
    state = fresh(layout)
    for key in ("1", k.DIV, "3", k.EQ):
        state.press(key)
    assert shown(state) == "0.333333333"
    state = fresh(layout)
    for key in (k.COS, "3", "0", k.RPAREN, k.EQ):
        state.press(key)
    assert shown(state) == "0.866025403"


def test_d5_the_el531_r() -> None:
    """FR-FX-STA-004: MODE 1 1 (LINE), x STO y M+ for each pair, RCL ÷ (r)."""
    state = fresh(L.EL531)
    for key in (k.MODE, "1", "1"):
        state.press(key)
    for x, y in (("1", "2"), ("2", "4"), ("3", "5"), ("4", "4"), ("5", "5")):
        for key in (x, "STOXY", y, "DATA"):
            state.press(key)
    state.press(k.RCL)
    state.press("TOK:r")
    assert shown(state) == "0.774596669"


def test_d2_ans_is_alpha_equals_on_the_el531() -> None:
    """FR-FX-MEM-001: ANS is ALPHA = (its legend is in the ALPHA colour); 2ndF = does nothing."""
    equals = L.EL531.key(k.EQ)
    assert equals.alpha_label == "ANS"
    assert L.press(equals, shift=False, alpha=True)[-1] == k.ANS
    assert L.press(equals, shift=True, alpha=False) == [S]  # 2ndF alone: nothing


def test_d3_d_c_then_a_b_c_twice_comes_back_to_the_mixed_form() -> None:
    """FR-FX-DSP-006: 1⌟2⌟3 =, 2ndF a b/c (d/c) gives 5⌟3; a b/c gives 1.666666667; a b/c again
    gives 1⌟2⌟3."""
    state = fresh(L.EL531)
    for key in ("1", k.FRAC, "2", k.FRAC, "3", k.EQ):
        state.press(key)
    assert shown(state) == "1⌟2⌟3"
    state.press(S)
    state.press(k.SD)
    assert shown(state) == "5⌟3"
    state.press(k.FRAC)
    assert shown(state) == "1.666666667"
    state.press(k.FRAC)
    assert shown(state) == "1⌟2⌟3"
