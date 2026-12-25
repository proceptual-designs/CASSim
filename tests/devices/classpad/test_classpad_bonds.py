"""Financial's Bond Calculation and the bond commands (UG pp. 185-186), against the emulator's
values (ClassPad check 6, AX10 and AU22). FR-FIN-001's ClassPad equivalent."""

from __future__ import annotations

import asyncio
import datetime
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.devices.classpad.test_classpad_main import started

from cassim.core.session import Session
from cassim.devices.classpad import financial as model
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.ui.app import FIN_APP

BOUGHT, REDEEMED = datetime.date(2004, 6, 1), datetime.date(2006, 12, 15)


def test_the_emulators_values() -> None:
    """AX10: Term, then Date."""
    term = model.term_bond(3, 100, 3)
    assert model.shown(term.price(4)) == "-97.22490897"
    assert term.interest == 0
    assert model.shown(term.percent(-97.2)) == "4.009151157"  # AU22
    dated = model.date_bond(BOUGHT, REDEEMED, 100, 3)
    assert model.shown(dated.price(4)) == "-97.61645734"
    assert model.shown(dated.interest) == "-1.385245902"
    assert model.shown(dated.price(4) + dated.interest) == "-99.00170324"


def test_the_last_part_period_uses_simple_interest() -> None:
    """UG p. 185, one or fewer coupon periods to go: worked by hand with 360-day years. Half
    of the half-year is left: -(100 + 2)/(1 + 0.5·0.03) + 0.5·2."""
    bond = model.date_bond(
        datetime.date(2026, 4, 15), datetime.date(2026, 7, 15), 100, 4, yearly=2, days_in_year="360"
    )
    assert (bond.count, bond.accrued) == (1, 0.5)
    assert bond.price(6) == pytest.approx(-102 / 1.015 + 1)


def test_coupon_days_in_short_months_and_on_the_purchase_day() -> None:
    bond = model.date_bond(datetime.date(2026, 2, 28), datetime.date(2026, 8, 31), 100, 4, yearly=2)
    assert (bond.count, bond.accrued) == (1, 0)  # 31 August back six months is 28 February
    for bought in (REDEEMED, datetime.date(2007, 1, 1)):
        with pytest.raises(model.FinanceError):
            model.date_bond(bought, REDEEMED, 100, 3)
    for n in (0, 2.5, 10000):
        with pytest.raises(model.FinanceError):
            model.term_bond(n, 100, 3)


@given(
    st.integers(1, 60),
    st.floats(0.5, 12),
    st.floats(0.1, 15),
    st.sampled_from([1, 2]),
    st.floats(0, 0.99),
)
def test_the_yield_gives_back_the_price(
    count: int, coupon: float, percent: float, yearly: int, accrued: float
) -> None:
    bond = model.Bond(100, coupon, count, yearly, accrued)
    assert bond.percent(bond.price(percent)) == pytest.approx(percent, rel=1e-6)


def test_the_page_fills_interest_and_cost() -> None:
    app = started()
    app.show_app(FIN_APP)
    fin = app.fin
    fin.add(model.BOND_CALC)
    names = [box.name for box in fin.book.page.calculation.boxes] if fin.book.page else []
    assert names == ["d1", "d2", "N", "RDV", "CPN", "PRC", "YLD", "INT", "Cost"]
    for name, text in {"N": "3", "RDV": "100", "CPN": "3", "YLD": "4"}.items():
        fin.fill(name, text)
    assert asyncio.run(fin.work_out("PRC"))
    page: Any = fin.book.page
    assert [page.values[n] for n in ("PRC", "INT", "Cost")] == ["-97.22490897", "0", "-97.22490897"]
    page.settings[model.BOND] = "Date"
    assert not asyncio.run(fin.work_out("PRC"))  # the dates are empty
    assert fin.message == model.REQUIRED
    fin.fill("d1", "6/1/2004")
    fin.fill("d2", "12/15/2006")
    assert asyncio.run(fin.work_out("PRC"))
    assert page.values["Cost"] == "-99.00170324"
    assert asyncio.run(fin.work_out("YLD"))
    assert float(page.values["YLD"]) == pytest.approx(4)


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("bondPriceTerm(3,100,3,4)", (-97.22490897, 0, -97.22490897)),
        ("bondYieldTerm(3,100,3,-97.2)", (4.009151157,)),
        ("bondPriceDate(6,1,2004,12,15,2006,100,3,4)", (-97.61645734, -1.385245902, -99.00170324)),
        ("bondYieldDate(6,1,2004,12,15,2006,100,3,-97.61645734)", (4,)),
    ],
)
def test_the_commands(line: str, wanted: tuple[float, ...]) -> None:
    result = Session(dialect=CLASSPAD).eval(line)
    assert not result.error
    found = [float(item) for item in result.text.strip("{}").split(",")]
    assert found == pytest.approx(wanted, rel=1e-6, abs=1e-6)


def test_a_bond_command_that_cannot_be_done_is_an_error() -> None:
    assert Session(dialect=CLASSPAD).eval("bondPriceDate(12,15,2006,6,1,2004,100,3,4)").error
    assert Session(dialect=CLASSPAD).eval("bondYieldTerm(3,100,3,97)").error  # paid, so negative
