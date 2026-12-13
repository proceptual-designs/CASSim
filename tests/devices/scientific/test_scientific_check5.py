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
