"""The ClassPad's financial functions, on Action ▸ Financial (UG 11-4): the Financial
application's calculations as commands, with its formulas (`cassim.devices.classpad.financial`).

They use the Financial Format's start settings, payments at the end of each period and a
365-day year, whatever the Financial app's Format says: with 360 days there, `dayCount` is still
358 and `simpInt(730,5,-3000)` still 300 (ClassPad check 5 AO12) [TBC] the payment date. P/Y and
C/Y may be left out of the compound-interest functions (both 1). The bond functions use a coupon
a year; a price comes as a list of PRC, INT and Cost, and a yield as a number (check 6 AU22).
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

from cassim.core import errors
from cassim.core.catalog.registry import EagerEntry
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.valueops import raw_of
from cassim.core.values import Expr, ListValue, Value
from cassim.devices.classpad import financial as fin

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.core.catalog.registry import Host


def _real(value: Value) -> float:
    number = cas.real_float(raw_of(value))
    if number is None:
        raise TIError(errors.DATA_TYPE)
    return number


def _numbers(args: list[Value]) -> list[float]:
    return [_real(arg) for arg in args]


def _flows(value: Value) -> list[float]:
    if not isinstance(value, ListValue) or not value.items:
        raise TIError(errors.DATA_TYPE)
    return [_real(item) for item in value.items]


def _answer(compute: Callable[[], float]) -> Value:
    try:
        return Expr(cas.from_float(compute()))
    except fin.FinanceError, ValueError, ZeroDivisionError, OverflowError:
        raise TIError(errors.DOMAIN) from None


def _compound(solving: str, order: tuple[str, ...]) -> Callable[[Host, list[Value]], Value]:
    """`cmpd…(four of N, I%, PV, PMT, FV in `order`[, P/Y, C/Y])`: the fifth."""

    def run(_host: Host, args: list[Value]) -> Value:
        numbers = _numbers(args)
        known = dict(zip(order, numbers[:4], strict=True))
        py, cy = [*numbers[4:], 1.0, 1.0][:2]
        values = {name: known.get(name) for name in ("N", "I%", "PV", "PMT", "FV")}
        problem = fin.Compound(
            values["N"], values["I%"], values["PV"], values["PMT"], values["FV"], py, cy
        )
        return _answer(lambda: problem.solve(solving))

    return run


def _amortization(part: str) -> Callable[[Host, list[Value]], Value]:
    """`amort…(PM1, PM2, I%, PV, PMT[, P/Y, C/Y])`."""

    def run(_host: Host, args: list[Value]) -> Value:
        numbers = _numbers(args)
        first, last, percent, pv, pmt = numbers[:5]
        py, cy = [*numbers[5:], 1.0, 1.0][:2]
        loan = fin.Loan(first, last, percent, pv, pmt, py, cy)
        return _answer(lambda: getattr(loan.schedule(), part))

    return run


def _cash(work: Callable[[float, list[float]], float]) -> Callable[[Host, list[Value]], Value]:
    """`cash…(I%, Cash)`."""

    def run(_host: Host, args: list[Value]) -> Value:
        percent, flows = _real(args[0]), _flows(args[1])
        return _answer(lambda: work(percent, flows))

    return run


def _two(work: Callable[[float, float], float]) -> Callable[[Host, list[Value]], Value]:
    def run(_host: Host, args: list[Value]) -> Value:
        a, b = _numbers(args)
        return _answer(lambda: work(a, b))

    return run


def _simple(future: bool) -> Callable[[Host, list[Value]], Value]:
    """`simpInt(Days, I%, PV)` and `simpFV(Days, I%, PV)`."""

    def run(_host: Host, args: list[Value]) -> Value:
        days, percent, pv = _numbers(args)
        work = fin.simple_future_value if future else fin.simple_interest
        return _answer(lambda: work(days, percent, pv))

    return run


def _cash_irr(_host: Host, args: list[Value]) -> Value:
    flows = _flows(args[0])
    return _answer(lambda: fin.irr(flows))


def _day_count(_host: Host, args: list[Value]) -> Value:
    """`dayCount(MM1, DD1, YYYY1, MM2, DD2, YYYY2)`."""
    return Expr(cas.integer(fin.day_count(*_dates(_numbers(args)))))


def _dates(numbers: list[float]) -> tuple[datetime.date, datetime.date]:
    """Two dates typed as MM1, DD1, YYYY1, MM2, DD2, YYYY2."""
    if any(n != int(n) for n in numbers):
        raise TIError(errors.DOMAIN)
    m1, d1, y1, m2, d2, y2 = (int(n) for n in numbers)
    try:
        return datetime.date(y1, m1, d1), datetime.date(y2, m2, d2)
    except ValueError:
        raise TIError(errors.DOMAIN) from None


def _bond(*, dates: bool, price: bool) -> Callable[[Host, list[Value]], Value]:
    """`bond…Term(N, RDV, CPN, YLD or PRC)` and `bond…Date(MM1, …, YYYY2, RDV, CPN, YLD or
    PRC)`."""

    def run(_host: Host, args: list[Value]) -> Value:
        *when, redemption, coupon, given = _numbers(args)
        try:
            bond = (
                fin.date_bond(*_dates(when), redemption, coupon)
                if dates
                else fin.term_bond(when[0], redemption, coupon)
            )
        except fin.FinanceError:
            raise TIError(errors.DOMAIN) from None
        if not price:
            return _answer(lambda: bond.percent(given))
        parts = (
            lambda: bond.price(given),
            lambda: bond.interest,
            lambda: bond.price(given) + bond.interest,
        )
        return ListValue(tuple(_answer(part) for part in parts))

    return run


def entries() -> list[EagerEntry]:
    """The commands, for the ClassPad's catalogue."""
    found = [
        EagerEntry("simpInt", _simple(False), 3, 3, cas=False),
        EagerEntry("simpFV", _simple(True), 3, 3, cas=False),
        EagerEntry("cmpdN", _compound("N", ("I%", "PV", "PMT", "FV")), 4, 6, cas=False),
        EagerEntry("cmpdIR", _compound("I%", ("N", "PV", "PMT", "FV")), 4, 6, cas=False),
        EagerEntry("cmpdPV", _compound("PV", ("N", "I%", "PMT", "FV")), 4, 6, cas=False),
        EagerEntry("cmpdPmt", _compound("PMT", ("N", "I%", "PV", "FV")), 4, 6, cas=False),
        EagerEntry("cmpdFV", _compound("FV", ("N", "I%", "PV", "PMT")), 4, 6, cas=False),
        EagerEntry("cashNPV", _cash(fin.npv), 2, 2, cas=False),
        EagerEntry("cashNFV", _cash(fin.nfv), 2, 2, cas=False),
        EagerEntry("cashPBP", _cash(fin.payback), 2, 2, cas=False),
        EagerEntry("cashIRR", _cash_irr, 1, 1, cas=False),
        EagerEntry("convEff", _two(fin.effective), 2, 2, cas=False),
        EagerEntry("convNom", _two(fin.nominal), 2, 2, cas=False),
        EagerEntry("priceCost", _two(fin.price_cost), 2, 2, cas=False),
        EagerEntry("priceSell", _two(fin.price_sell), 2, 2, cas=False),
        EagerEntry("priceMargin", _two(fin.price_margin), 2, 2, cas=False),
        EagerEntry("dayCount", _day_count, 6, 6, cas=False),
        EagerEntry("bondPriceDate", _bond(dates=True, price=True), 9, 9, cas=False),
        EagerEntry("bondYieldDate", _bond(dates=True, price=False), 9, 9, cas=False),
        EagerEntry("bondPriceTerm", _bond(dates=False, price=True), 4, 4, cas=False),
        EagerEntry("bondYieldTerm", _bond(dates=False, price=False), 4, 4, cas=False),
    ]
    parts = {
        "amortBal": "bal",
        "amortInt": "interest",
        "amortPrn": "principal",
        "amortSumInt": "sum_interest",
        "amortSumPrn": "sum_principal",
    }
    found += [EagerEntry(name, _amortization(p), 5, 7, cas=False) for name, p in parts.items()]
    return found
