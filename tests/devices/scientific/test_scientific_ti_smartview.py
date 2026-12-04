"""The TI MultiView layouts against TI-SmartView 2.1.3 (2026-12-05): the TI-30XS MultiView and
TI-34 MultiView rows that contradicted CASSim, as tests.

Rows are named as in the evidence repository's `docs/testing/emulator-ti-multiview-results.md`
(observations on TI's emulator, not on a handheld). Decided by Simon on 2026-12-05 (decision
0046): follow the emulator.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005 FR-FX-DSP-005 FR-FX-STA-002 FR-FX-STA-003.
"""

from __future__ import annotations

import pytest

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.state import ScientificState
from cassim.devices.scientific.tutorials import layout_state

SECOND = "SHIFT"  # the layout's 2nd key
STAT = (SECOND, "DATA")
BOTH = pytest.mark.parametrize("layout", [L.TI30XS, L.TI34], ids=lambda layout: layout.id)


def press(layout: L.Layout, state: ScientificState, *keys: str) -> ScientificState:
    """Press the layout's keys, by key id; a digit string presses each digit. An id the layout
    has no key for (a `TI_` function) goes to the calculator as it is."""
    for key_id in keys:
        for one in list(key_id) if key_id.isdigit() and len(key_id) > 1 else [key_id]:
            if one.startswith("TI_"):
                state.press(one)
                continue
            for c in L.press(layout.key(one), shift=state.shift, alpha=state.alpha):
                state.press(c)
    return state


def on(layout: L.Layout, *keys: str) -> str:
    state = press(layout, layout_state(layout), *keys)
    return state.display().title if state.screen == "error" else state.answer_text()


def column(*values: str) -> tuple[str, ...]:
    keys: list[str] = []
    for value in values:
        whole, _, part = value.partition(".")
        keys += [whole] if whole else []
        keys += [k.DOT, part] if part else []
        keys.append(k.DOWN)
    return tuple(keys)


# ---- answers: decimal or exact ------------------------------------------------------------------


@BOTH
def test_a5_f4_the_divide_key_gives_a_decimal(layout: L.Layout) -> None:
    """1 ÷ 3 is 0.333333333 (ten digits with the 0); 7 ÷ 2 is 3.5; 7 n/d 2 stays a fraction
    (3 1/2 in the TI-34's Un/d)."""
    assert on(layout, "1", k.DIV, "3", k.EQ) == "0.333333333"
    assert on(layout, "7", k.DIV, "2", k.EQ) == "3.5"
    assert on(layout, "7", k.FRAC, "2", k.EQ) == ("3 1⌟2" if layout is L.TI34 else "7⌟2")


def test_a2_fix_2_gives_the_decimal_first() -> None:
    """FIX 2: 2 ÷ 3 is 0.67, and ◂▸ gives 2/3."""
    state = press(L.TI30XS, layout_state(L.TI30XS), k.MODE, k.DOWN, k.DOWN, k.RIGHT, k.RIGHT)
    press(L.TI30XS, state, k.RIGHT, k.EQ, k.AC, "2", k.DIV, "3", k.EQ)
    assert state.answer_text() == "0.67"
    assert press(L.TI30XS, state, k.SD).answer_text() == "2⌟3"


def test_a7_the_30xs_keeps_surds_pi_and_trig_values_and_the_34_only_pi() -> None:
    assert on(L.TI30XS, SECOND, k.X2, "8", k.EQ) == "2√2"
    assert on(L.TI30XS, "PI", k.EQ) == "π"
    assert on(L.TI30XS, k.SIN, "60", k.EQ) == "(√3)⌟2"
    assert on(L.TI34, k.SQRT, "8", k.EQ) == "2.828427125"
    assert on(L.TI34, "PI", k.EQ) == "π"
    assert on(L.TI34, SECOND, "PI", "1", "60", k.RPAREN, k.EQ) == "0.866025404"


def test_h1_sin_of_30_degrees_in_radians() -> None:
    """RAD, sin(30°): 1/2 on the TI-30XS (exact), 0.5 on the TI-34."""
    rad = (k.MODE, k.RIGHT, k.EQ, k.AC)
    assert on(L.TI30XS, *rad, k.SIN, "30", SECOND, "PRB", "1", k.RPAREN, k.EQ) == "1⌟2"
    assert on(L.TI34, *rad, SECOND, "PI", "1", "30", SECOND, "MATH", "1", k.RPAREN, k.EQ) == "0.5"


def test_e3_fd_on_a_divide_answer_gives_the_fraction() -> None:
    """7 ÷ 2 is 3.5; 2nd f◂▸d enter gives 7/2."""
    assert on(L.TI30XS, "7", k.DIV, "2", k.EQ, SECOND, "TABLE", k.EQ) == "7⌟2"


# ---- errors ------------------------------------------------------------------------------------


@BOTH
def test_a9_h3_errors_have_a_second_line_and_mode_waits_for_clear(layout: L.Layout) -> None:
    state = press(layout, layout_state(layout), "1", k.DIV, "0", k.EQ)
    shown = state.display()
    assert (shown.title, shown.footer) == ("DIVIDE BY 0", "Error")
    press(layout, state, k.MODE)
    assert state.screen == "error"  # mode does nothing on an error
    press(layout, state, k.AC)
    assert state.screen == "calc"
    assert len(state.editor.items) == 3  # clear returns to the entry 1÷0


# ---- menus -------------------------------------------------------------------------------------


@BOTH
def test_b5_recall_and_clear_var_titles(layout: L.Layout) -> None:
    assert press(layout, layout_state(layout), SECOND, "STO").display().title == "Recall Var"
    assert press(layout, layout_state(layout), SECOND, "VAR").display().title == "Clear Var"


# ---- statistics --------------------------------------------------------------------------------


def test_d3_d8_statvars_names_and_letter_numbers() -> None:
    """2-Var Stats on the TI-30XS: 21 items, A: to L: after 9, minX maxX minY maxY."""
    state = press(L.TI30XS, layout_state(L.TI30XS), "DATA", *column("20", "30", "40", "50", "60"))
    press(L.TI30XS, state, k.RIGHT, *column("5", "9", "15", "22", "30"))
    press(L.TI30XS, state, *STAT, "2", k.DOWN, k.DOWN, k.EQ)
    lines = state.menu_spec().options
    assert len(lines) == 21
    assert lines[12:15] == ("D:a=0.63", "E:b=−9", "F:r=0.9926492494")
    assert lines[15:17] == ("G:x′", "H:y′")  # noqa: RUF001  (no value)
    assert lines[17:] == ("I:minX=20", "J:maxX=60", "K:minY=5", "L:maxY=30")


def test_d5_quartiles_with_frequencies_that_are_not_whole() -> None:
    """L1 2 3 4 with FRQ L2 1.5 2 1: n 4.5, Sx an error, Q1 2, Med 3, Q3 3."""
    state = press(L.TI30XS, layout_state(L.TI30XS), "DATA", *column("2", "3", "4"), k.RIGHT)
    press(L.TI30XS, state, *column("1.5", "2", "1"))
    press(L.TI30XS, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    found = dict(line.split(":")[1].split("=") for line in state.menu_spec().options)
    assert (found["n"], found["Sx"]) == ("4.5", "Error")
    assert (found["Q1"], found["Med"], found["Q3"]) == ("2", "3", "3")


def test_d6_a_frequency_of_100_is_taken() -> None:
    state = press(L.TI30XS, layout_state(L.TI30XS), "DATA", *column("2", "3", "4"), k.RIGHT)
    press(L.TI30XS, state, *column("100", "2", "1"))
    press(L.TI30XS, state, *STAT, "1", k.DOWN, k.RIGHT, k.RIGHT, k.EQ, k.EQ)
    assert state.menu_spec().options[0] == "1:n=103"


# ---- the TI-34's int÷ and op1, op2 -------------------------------------------------------------


def test_f1_integer_divide_shows_3r2() -> None:
    state = press(L.TI34, layout_state(L.TI34), "17", SECOND, k.DIV, "5", k.EQ)
    assert state.answer_text() == "3r2"
    assert float(state.variables["Ans"]) == 3


def test_f2_op_counts_its_uses_and_starts_again_on_the_other() -> None:
    """op1 = ×2, op2 = +1: 3 op1 op1 op1 gives n=1 6, n=2 12, n=3 24; 5 op2 n=1 6, op1 n=1 12,
    op2 n=1 13."""
    state = press(L.TI34, layout_state(L.TI34), SECOND, "OP1", k.MUL, "2", k.EQ)
    press(L.TI34, state, SECOND, "OP2", k.ADD, "1", k.EQ)
    shown = [
        press(L.TI34, state, *keys).answer_text() for keys in (("3", "OP1"), ("OP1",), ("OP1",))
    ]
    assert shown == ["n=1  6", "n=2  12", "n=3  24"]
    shown = [
        press(L.TI34, state, *keys).answer_text() for keys in (("5", "OP2"), ("OP1",), ("OP2",))
    ]
    assert shown == ["n=1  6", "n=1  12", "n=1  13"]
