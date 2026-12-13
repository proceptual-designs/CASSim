"""Emulator check 5 (2026-12-13, `emulator-scientific5-results.md` in the evidence repository):
the leading + and the operators that start from Ans, deep brackets, and the TI's OVERFLOW.

Requirements: FR-FX-UI-005.
Cited: FR-FX-UI-005.
"""

from __future__ import annotations

import pytest
from tests.devices.scientific.test_scientific_check4 import fresh, keys

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import layouts as L
from cassim.devices.scientific.layout import to_text
from cassim.devices.scientific.state import ScientificState

CASIO_FAMILY = (L.FX82, L.SX2, L.HP10S)
TIS = (L.TI30XS, L.TI34)


@pytest.mark.parametrize("layout", CASIO_FAMILY, ids=lambda layout: layout.id)
def test_a_leading_plus_is_accepted(layout: L.Layout) -> None:
    """FR-FX-UI-005: V1b' and V2b': `+ 2 =` on an empty line gives 2, not Syntax ERROR."""
    state = keys(layout, fresh(layout), "ADD", "2", "EQ")
    assert state.answer_text() == "2"


@pytest.mark.parametrize("layout", TIS, ids=lambda layout: layout.id)
@pytest.mark.parametrize(("op", "value"), [("ADD", "6"), ("MUL", "9"), ("DIV", "1"), ("POW", "27")])
def test_a_ti_operator_on_an_empty_line_starts_from_ans(
    layout: L.Layout, op: str, value: str
) -> None:
    """FR-FX-UI-005: V3a to V3d: + × ÷ ^ on an empty line put ans first, as − does."""
    state = keys(layout, fresh(layout), "3", "EQ", "AC", op, "3", "EQ")
    assert state.answer_text() == value


@pytest.mark.parametrize(
    ("layout", "error"),
    [(L.FX82, "Stack ERROR"), (L.SX2, "Stack ERROR"), (L.TI30XS, "MEMORY LIMIT"),
     (L.TI34, "MEMORY LIMIT")],
    ids=lambda x: x.id if isinstance(x, L.Layout) else x,
)  # fmt: skip
def test_twenty_five_brackets_are_too_many(layout: L.Layout, error: str) -> None:
    """FR-FX-UI-005: X3: 25 ( then 1 gives Stack ERROR (MEMORY LIMIT on the TI); 20 are fine."""
    state = keys(layout, fresh(layout), *(["LPAREN"] * 25), "1", "EQ")
    assert state.error == error
    state = keys(layout, fresh(layout), *(["LPAREN"] * 20), "1", "EQ")
    assert state.answer_text() == "1"


def test_the_el531_takes_twenty_five_brackets() -> None:
    state = keys(L.EL531, fresh(L.EL531), *(["LPAREN"] * 25), "1", "EQ")
    assert state.answer_text() == "1"


@pytest.mark.parametrize("layout", TIS, ids=lambda layout: layout.id)
def test_the_ti_names_a_value_too_large_overflow(layout: L.Layout) -> None:
    """FR-FX-UI-005: X4a, X5c: 10^200 and 70! are OVERFLOW; √(−1) stays DOMAIN (X4b)."""
    assert keys(layout, fresh(layout), "1", "0", "POW", "2", "0", "0", "EQ").error == "OVERFLOW"
    assert keys(layout, fresh(layout), "7", "0", "PRB", "3", "EQ").error == "OVERFLOW"


def test_the_casio_still_calls_them_math_error() -> None:
    state = fresh(L.FX82)
    for key in ("7", "0", k.SHIFT, k.XINV, k.EQ):  # 70!: x! is SHIFT x⁻¹
        state.press(key)
    assert state.error == "Math ERROR"


def _sharp(*names: str) -> ScientificState:
    state = fresh(L.EL531)
    for key in names:
        state.press(key)
    return state


@pytest.mark.parametrize(
    ("names", "line", "value"),
    [
        (("3", k.NEG, k.EQ), "(-3)", "−3"),  # V4c, W2
        (("3", k.NEG, k.NEG, k.EQ), "3", "3"),  # V4d: a toggle
        (("3", k.NEG, k.NEG, k.NEG, k.EQ), "(-3)", "−3"),
        ((k.NEG, "3", k.EQ), "(-3)", "−3"),  # V4b
        (("6", k.MUL, "3", k.NEG, k.EQ), "6×(-3)", "−18"),  # V4e
        (("6", k.MUL, k.NEG, "3", k.EQ), "6×(-3)", "−18"),  # W3
        ((k.NEG, k.NEG, "3", k.EQ), "3", "3"),  # W1
        ((k.NEG, "2", k.X2, k.EQ), "(-2)²", "4"),  # W5: the sign belongs to the number
    ],
)
def test_the_el531_sign_key_toggles_the_numbers_sign(
    names: tuple[str, ...], line: str, value: str
) -> None:
    """FR-FX-UI-005: the EL-531's +/− (emulator check 5, V4 and W)."""
    state = _sharp(*names)
    assert to_text(state.display().input).replace("−", "-") == line
    assert state.answer_text() == value


def test_the_el531_sign_key_after_an_answer_starts_a_new_number() -> None:
    """V4f: 5 = then +/− 3 = is −3, not −5."""
    assert _sharp("5", k.EQ, k.NEG, "3", k.EQ).answer_text() == "−3"


def test_the_el531_lights_eng() -> None:
    """Y6: SET UP 0 2 (ENG) lights ENG."""
    state = _sharp(k.SHIFT, k.MODE, "0", "2")
    assert state.annunciators()["ENG"]


@pytest.mark.parametrize("layout", [L.FX82, L.SX2], ids=lambda layout: layout.id)
def test_up_is_lit_on_an_empty_line_with_history(layout: L.Layout) -> None:
    """Y1, Y2: after AC the fx-82 and SX-II light ▲ when there are answers to go back to."""
    state = keys(layout, fresh(layout), "1", "EQ")
    assert not keys(layout, fresh(layout)).annunciators()["▲"]
    keys(layout, state, "AC")
    assert state.annunciators()["▲"]


def test_the_sx2_calls_its_reset_menu_clear() -> None:
    """Y2: the SX-II titles it Clear?, the fx-82 CLR."""
    state = keys(L.SX2, fresh(L.SX2), "SHIFT", "9")
    assert state.display().title == "Clear?"


@pytest.mark.parametrize(
    ("names", "value"),
    [
        ((k.NEG, k.SHIFT, k.EXP, k.EQ), "−3.141592654"),  # +/− π: a plain minus sign
        ((k.NEG, k.SIN, "3", "0", k.EQ), "−0.5"),
        (("2", k.MUL, k.NEG, k.SHIFT, k.EXP, k.EQ), "−6.283185307"),
        ((k.NEG, k.DEL, k.DEL, "5", k.EQ), "5"),  # DEL takes the sign and its brackets
        (("3", k.NEG, k.DEL, "4", k.EQ), "−4"),  # DEL after (-3): the 3 goes, the sign stays
    ],
)
def test_the_el531_sign_with_other_keys(names: tuple[str, ...], value: str) -> None:
    """Batch review: +/− before a non-digit is a minus sign, and DEL leaves no `)` alone."""
    assert _sharp(*names).answer_text() == value


def test_the_el531_stat_comma_after_a_signed_x() -> None:
    """Batch review: +/− 3 STO(x,y) 5 DATA adds the pair (−3, 5)."""
    state = _sharp(k.MODE, "1", "1", k.NEG, "3", "STOXY", "5", "DATA")
    assert not state.error


@pytest.mark.parametrize("layout", [L.HP10S, L.EL531, L.TI30XS], ids=lambda layout: layout.id)
def test_a_saved_history_comes_back_whole_on_every_model(layout: L.Layout) -> None:
    """Batch review: a file is opened into a state with the fx-82's dialect (the app gives the
    model after), so the fx-82's history memory must not trim it: all ten come back, with the
    model each was typed on."""
    state = fresh(layout)
    for _ in range(10):
        keys(layout, state, *"123456789", k.MUL, *"98765432", k.EQ)
    assert len(state.history) == 10
    opened = ScientificState()
    opened.loads(state.dumps())
    assert len(opened.history) == 10
    assert [entry.model for entry in opened.history] == [entry.model for entry in state.history]
