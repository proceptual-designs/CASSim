"""The Financial application's pages and calculations (UG ch. 11), without the screen.

Each calculation chosen from Calc(1) or Calc(2) adds a page after the one shown (dropping any
pages after it), with input boxes and input/calculation boxes: a box with a button works out
its value from the others. A new page starts with the values of the fields it shares with the
page before (Financial Format's "Automatically copy common fields") and that page's settings.
The formulas are the guide's (section 11-3); money paid out is negative.

Not built yet: the odd-period settings' effect when N is worked out.
"""

from __future__ import annotations

import calendar
import datetime
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeIs

from cassim.core.compat import finance as fin

if TYPE_CHECKING:
    from collections.abc import Callable

ERROR = "Invalid Data Type"  # a box holding something that is not a number
DOMAIN = "Domain"  # [TBC] what the device says when a calculation has no answer
NO_SOLUTION = "No Solution"  # [TBC] Newton's method found no I%, IRR or N
# A box the value needs is empty: no dialog, the Help pane says so (ClassPad check 5 AO9)
REQUIRED = "A box this value needs is empty: fill in the boxes it uses first."
# Shown in the box worked out, with no dialog (check 5): Sell at Margin 100 is Undefined (AO9),
# and a payback period never reached is Error (AO5) [TBC] the other divisions by zero
UNDEFINED, BOX_ERROR = "Undefined", "Error"
IN_BOX = frozenset({UNDEFINED, BOX_ERROR})
INVALID = "invalid"  # a box's value when what it holds could not be read as a number

DATE_FORMATS = ("MM/DD/YYYY", "DD/MM/YYYY", "YYYY/MM/DD")
LAST_PAYMENT = 9999  # the device's largest PM2 (ClassPad check 5 AO14)
PAYMENT_RANGE = "PM1 and PM2 must be from 1 to 9999"  # the dialog for 10000 (AO14)
FIRST_YEAR, LAST_YEAR = 1902, 2097  # the dates the device takes (UG p. 188)

# Settings: the Financial Format dialog's items and their choices, the first the device's start
DAYS, PAYMENT, DATE_FORMAT, COPY = "days", "payment", "date_format", "copy"
ODD, COMPOUNDING, BOND, PROFIT = "odd", "compounding", "bond", "profit"
BREAK_VALUE = "break_value"
CHOICES: dict[str, tuple[tuple[str, str], ...]] = {
    DAYS: (("365", "365 days"), ("360", "360 days")),
    PAYMENT: (("End", "End of period"), ("Begin", "Beginning of period")),
    DATE_FORMAT: tuple((f, f) for f in DATE_FORMATS),
    COPY: (("1", "On"), ("0", "Off")),
    ODD: (("Off", "Off"), ("CI", "Compound (CI)"), ("SI", "Simple (SI)")),
    COMPOUNDING: (("Annual", "Annual"), ("Semi-annual", "Semi-annual")),
    BOND: (("Term", "Term"), ("Date", "Date")),
    PROFIT: (("Amount", "Amount (PRF)"), ("Ratio", "Ratio (r%)")),
    BREAK_VALUE: (("Quantity", "Quantity"), ("Sales", "Sales")),
}
SETTING_LABELS = {
    DAYS: "Days in Year",
    PAYMENT: "Payment Date",
    DATE_FORMAT: "Date Format",
    COPY: "Automatically copy common fields to new calculation",
    ODD: "Odd Period",
    COMPOUNDING: "Compounding Frequency",
    BOND: "Bond Interval",
    PROFIT: "Profit Amount/Ratio",
    BREAK_VALUE: "Break-Even Value",
}
DEFAULTS = {name: choices[0][0] for name, choices in CHOICES.items()}


class FinanceError(ValueError):
    """A calculation that cannot be done, with the message the device shows."""


@dataclass(frozen=True)
class Box:
    """A box on a page: its name (also its label), whether its button works it out, what it
    holds (a number, a list of cash flows, a date), its start value and a short help line."""

    name: str
    solves: bool = False
    holds: str = "number"  # "number", "list" or "date"
    start: str = ""
    help: str = ""
    label: str = ""

    @property
    def shown_label(self) -> str:
        return self.label or self.name


@dataclass(frozen=True)
class Kind:
    """A calculation: its menu item, its boxes in order and the page's own settings."""

    key: str
    label: str
    boxes: tuple[Box, ...]
    settings: tuple[str, ...] = ()

    def box(self, name: str) -> Box:
        return next(b for b in self.boxes if b.name == name)


def _n(name: str, help_text: str, *, solves: bool = False, start: str = "") -> Box:
    return Box(name, solves=solves, start=start, help=help_text)


# Compound Interest starts with P/Y 1 and C/Y 1 (ClassPad check 5 AO2); Amortization shares
# the boxes [TBC] its own start values (on the emulator it copied 12 from the page before)
_PY = _n("P/Y", "Payments per year", start="1")
_CY = _n("C/Y", "Compounding periods per year", start="1")
_RATE = _n("I%", "Annual interest rate, as a percent")

SIMPLE, COMPOUND, CASH, AMORTIZATION, CONVERSION = "simple", "compound", "cash", "amort", "conv"
COST, DAY_COUNT, DEPRECIATION, BOND_CALC = "cost", "days", "depreciation", "bond"
BREAK_EVEN, SAFETY, OPERATING, FINANCIAL, COMBINED, QUANTITY = (
    "break_even",
    "safety",
    "operating",
    "financial",
    "combined",
    "quantity",
)

CALC_1 = (
    Kind(
        SIMPLE,
        "Simple Interest",
        (
            _n("Days", "Number of days the money is invested"),
            _RATE,
            _n("PV", "Present value (the principal)"),
            _n("SI", "Simple interest", solves=True),
            _n("SFV", "Simple future value: principal plus interest", solves=True),
        ),
        (DAYS,),
    ),
    Kind(
        COMPOUND,
        "Compound Interest",
        (
            _n("N", "Number of payment periods", solves=True),
            _n("I%", "Annual interest rate, as a percent", solves=True),
            _n("PV", "Present value", solves=True),
            _n("PMT", "Payment each period", solves=True),
            _n("FV", "Future value", solves=True),
            _PY,
            _CY,
        ),
        (ODD, PAYMENT),  # the Format pane's order (ClassPad check 5 AO10)
    ),
    Kind(
        CASH,
        "Cash Flow",
        (
            _RATE,
            Box("Cash", holds="list", help="Cash flows, from the start: a list or a list name"),
            _n("NPV", "Net present value", solves=True),
            _n("IRR", "Internal rate of return, as a percent", solves=True),
            _n("PBP", "Payback period", solves=True),
            _n("NFV", "Net future value", solves=True),
        ),
    ),
    Kind(
        AMORTIZATION,
        "Amortization",
        (
            _n("PM1", "First payment of the interval"),
            _n("PM2", "Last payment of the interval"),
            _RATE,
            _n("PV", "Present value (the amount borrowed)"),
            _n("PMT", "Payment each period"),
            _PY,
            _CY,
            _n("BAL", "Balance after payment PM2", solves=True),
            _n("INT", "Interest part of payment PM1", solves=True),
            _n("PRN", "Principal part of payment PM1", solves=True),
            _n("ΣINT", "Interest paid from PM1 to PM2", solves=True),
            _n("ΣPRN", "Principal paid from PM1 to PM2", solves=True),
        ),
        (PAYMENT,),
    ),
    Kind(
        CONVERSION,
        "Interest Conversion",
        (
            _n("N", "Compounding periods per year"),
            _n("EFF", "Effective annual rate, as a percent", solves=True),
            _n("APR", "Nominal annual rate, as a percent", solves=True),
        ),
    ),
    Kind(
        COST,
        "Cost/Sell/Margin",
        (
            _n("Cost", "Cost", solves=True),
            _n("Sell", "Selling price", solves=True),
            _n("Margin", "Margin of profit, as a percent of the selling price", solves=True),
        ),
    ),
    Kind(
        DAY_COUNT,
        "Day Count",
        (
            Box("d1", solves=True, holds="date", help="First date"),
            Box("d2", solves=True, holds="date", help="Second date"),
            _n("Days", "Days from d1 to d2", solves=True),
        ),
        (DAYS,),
    ),
    Kind(
        DEPRECIATION,
        "Depreciation",
        (
            _n("N", "Years over which the item depreciates"),
            _n("I%", "Depreciation rate, as a percent (fixed-percentage and declining-balance)"),
            _n("PV", "Cost of the item"),
            _n("FV", "Residual value at the end"),
            _n("j", "Year to work out", start="1"),
            _n("YR1", "Months of depreciation in the first year", start="12"),
            _n("SL", "Straight-line depreciation for year j", solves=True),
            _n("FP", "Fixed-percentage depreciation for year j", solves=True),
            _n("SYD", "Sum-of-the-years'-digits depreciation for year j", solves=True),
            _n("DB", "Declining-balance depreciation for year j", solves=True),
            _n("RDV", "Value left to depreciate after year j, by the last method", solves=True),
        ),
    ),
    Kind(
        BOND_CALC,
        "Bond Calculation",
        (  # the boxes in the device's order, all empty (ClassPad check 6 AX10)
            Box("d1", holds="date", help="Purchase date, used with Bond Interval: Date"),
            Box("d2", holds="date", help="Redemption date, used with Bond Interval: Date"),
            _n("N", "Coupon payments until maturity, used with Bond Interval: Term"),
            _n("RDV", "Redemption value per $100 of face value"),
            _n("CPN", "Annual coupon rate, as a percent"),
            _n("PRC", "Price per $100 of face value", solves=True),
            _n("YLD", "Annual yield, as a percent", solves=True),
            _n("INT", "Interest built up since the last coupon payment"),
            _n("Cost", "Price with the interest"),
        ),
        (DAYS, COMPOUNDING, BOND),
    ),
)
CALC_2 = (
    Kind(
        BREAK_EVEN,
        "Break-Even Point",
        (
            _n("PRC", "Selling price per unit"),
            _n("VCU", "Variable cost per unit"),
            _n("FC", "Fixed costs"),
            _n("PRF", "Profit wanted (Amount) or r%, profit as a percent of sales (Ratio)"),
            _n("QBE", "Units to sell", solves=True),
            _n("SBE", "Sales to make", solves=True),
        ),
        (PROFIT, BREAK_VALUE),  # [TBC] what Break-Even Value changes: both boxes show
    ),
    Kind(
        SAFETY,
        "Margin of Safety",
        (
            _n("SAL", "Sales"),
            _n("SBE", "Break-even sales"),
            _n("MOS", "Margin of safety", solves=True),
        ),
    ),
    Kind(
        OPERATING,
        "Operating Leverage",
        (
            _n("SAL", "Sales"),
            _n("VC", "Variable costs"),
            _n("FC", "Fixed costs"),
            _n("DOL", "Degree of operating leverage", solves=True),
        ),
    ),
    Kind(
        FINANCIAL,
        "Financial Leverage",
        (
            _n("EBIT", "Earnings before interest and taxes"),
            _n("INT", "Interest paid to bondholders"),
            _n("DFL", "Degree of financial leverage", solves=True),
        ),
    ),
    Kind(
        COMBINED,
        "Combined Leverage",
        (
            _n("SAL", "Sales"),
            _n("VC", "Variable costs"),
            _n("FC", "Fixed costs"),
            _n("INT", "Interest paid to bondholders"),
            _n("DCL", "Degree of combined leverage", solves=True),
        ),
    ),
    Kind(
        QUANTITY,
        "Quantity Conversion",
        (
            _n("SAL", "Sales", solves=True),
            _n("PRC", "Selling price per unit", solves=True),
            _n("QTY", "Units sold", solves=True),
            Box("VC", solves=True, help="Variable cost of the units made"),
            Box("VCU", solves=True, help="Variable cost per unit"),
            Box("QTY₂", solves=True, help="Units made", label="QTY"),
        ),
    ),
)
KINDS = {kind.key: kind for kind in (*CALC_1, *CALC_2)}


# ---- pages ------------------------------------------------------------------------------------


@dataclass
class Page:
    """A calculation's page: its kind, what its boxes hold and its own settings."""

    kind: str
    values: dict[str, str] = field(default_factory=dict)
    settings: dict[str, str] = field(default_factory=dict)
    method: str = "SL"  # Depreciation: the method worked out last, which RDV follows

    @property
    def calculation(self) -> Kind:
        return KINDS[self.kind]

    def clear(self) -> None:
        """Edit ▸ Clear Page: every box back to its start."""
        self.values = {b.name: b.start for b in self.calculation.boxes}

    def setting(self, name: str) -> str:
        return self.settings.get(name, DEFAULTS[name])


@dataclass
class Book:
    """The Financial application's pages, the one shown, and the Financial Format defaults."""

    pages: list[Page] = field(default_factory=list)
    at: int = 0
    defaults: dict[str, str] = field(default_factory=lambda: dict(DEFAULTS))

    @property
    def page(self) -> Page | None:
        return self.pages[self.at] if self.pages else None

    def add(self, kind: str) -> Page:
        """A new page after the one shown; any after it go (UG p. 180). It takes the shown
        page's values for the boxes they share, if Financial Format says so, and its settings
        for the items they share; the rest start from the defaults."""
        before = self.page
        page = Page(kind)
        page.clear()
        own = KINDS[kind].settings
        page.settings = {name: self.defaults[name] for name in own}
        if before is not None:
            if self.defaults[COPY] == "1":
                for box in page.calculation.boxes:
                    if box.name in before.values and box.name in _shared(before, page):
                        page.values[box.name] = before.values[box.name]
            for name in own:
                if name in before.settings:
                    page.settings[name] = before.settings[name]
        self.pages = [*self.pages[: self.at + 1], page] if self.pages else [page]
        self.at = len(self.pages) - 1
        return page

    def step(self, by: int) -> bool:
        """◀ or ▶: the page before or after, if there is one."""
        to = self.at + by
        if not 0 <= to < len(self.pages):
            return False
        self.at = to
        return True

    def delete(self) -> None:
        """Edit ▸ Delete Page: the next page shows (the one before if it was the last); with
        one page left, the menu window shows again (ClassPad check 5 AO11)."""
        if self.pages:
            del self.pages[self.at]
            self.at = min(self.at, len(self.pages) - 1) if self.pages else 0

    def clear_all(self) -> None:
        self.pages, self.at = [], 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "pages": [
                {"kind": p.kind, "values": dict(p.values), "settings": dict(p.settings)}
                for p in self.pages
            ],
            "at": self.at,
            "defaults": dict(self.defaults),
        }

    @classmethod
    def from_dict(cls, raw: object) -> Book:
        """A document's pages; anything it does not know is left out."""
        book = cls()
        if not isinstance(raw, dict):
            return book
        for item in raw.get("pages", ()):
            if not isinstance(item, dict) or item.get("kind") not in KINDS:
                continue
            page = Page(str(item["kind"]))
            page.clear()
            values = item.get("values", {})
            for box in page.calculation.boxes:
                if isinstance(values, dict) and isinstance(values.get(box.name), str):
                    page.values[box.name] = values[box.name]
            settings = item.get("settings", {})
            for name in page.calculation.settings:
                chosen = settings.get(name) if isinstance(settings, dict) else None
                page.settings[name] = str(chosen) if _allowed(name, chosen) else DEFAULTS[name]
            book.pages.append(page)
        defaults = raw.get("defaults", {})
        if isinstance(defaults, dict):
            for name in DEFAULTS:
                if _allowed(name, defaults.get(name)):
                    book.defaults[name] = str(defaults[name])
        at = raw.get("at", 0)
        book.at = at if isinstance(at, int) and 0 <= at < len(book.pages) else 0
        return book


def _shared(before: Page, page: Page) -> set[str]:
    """The boxes two pages share: the same name, holding the same kind of thing."""
    holds = {b.name: b.holds for b in before.calculation.boxes}
    return {b.name for b in page.calculation.boxes if holds.get(b.name) == b.holds}


def _allowed(name: str, value: object) -> TypeIs[str]:
    return isinstance(value, str) and value in {key for key, _ in CHOICES[name]}


# ---- dates ------------------------------------------------------------------------------------


def parse_date(text: str, date_format: str) -> datetime.date:
    """A date typed as the format has it (`12/25/2026`), between 1902 and 2097."""
    parts = [p for p in text.replace("-", "/").replace(".", "/").split("/") if p.strip()]
    if len(parts) != 3 or not all(p.strip().isdigit() for p in parts):  # noqa: PLR2004
        raise FinanceError(ERROR)
    numbers = [int(p) for p in parts]
    order = {"MM/DD/YYYY": (2, 0, 1), "DD/MM/YYYY": (2, 1, 0), "YYYY/MM/DD": (0, 1, 2)}
    year, month, day = (numbers[k] for k in order[date_format])
    if not FIRST_YEAR <= year <= LAST_YEAR:
        raise FinanceError(ERROR)
    try:
        return datetime.date(year, month, day)
    except ValueError as error:
        raise FinanceError(ERROR) from error


def show_date(day: datetime.date, date_format: str) -> str:
    if date_format == "DD/MM/YYYY":
        return f"{day.day:02d}/{day.month:02d}/{day.year}"
    if date_format == "YYYY/MM/DD":
        return f"{day.year}/{day.month:02d}/{day.day:02d}"
    return f"{day.month:02d}/{day.day:02d}/{day.year}"


def day_count(first: datetime.date, second: datetime.date, days_in_year: str = "365") -> int:
    """Days from `first` to `second`: actual days, or with 360 days a year 30-day months
    (a 31st counts as the 30th)."""
    if days_in_year == "365":
        return (second - first).days
    d1 = min(first.day, 30)
    d2 = 30 if second.day == 31 and d1 == 30 else second.day  # noqa: PLR2004
    return (second.year - first.year) * 360 + (second.month - first.month) * 30 + d2 - d1


def date_after(start: datetime.date, days: float) -> datetime.date:
    if days != int(days):
        raise FinanceError(ERROR)
    found = start + datetime.timedelta(days=int(days))
    if not FIRST_YEAR <= found.year <= LAST_YEAR:
        raise FinanceError(ERROR)
    return found


# ---- bonds --------------------------------------------------------------------------------------

_YIELDS = (-0.5, -0.1, 1e-9, 0.01, 0.05, 0.1, 0.2, 0.5, 1, 3, 10)  # where a yield is looked for


@dataclass(frozen=True)
class Bond:
    """A bond per $100 of face value (UG p. 185): `count` coupons left, `yearly` of them a
    year, bought `accrued` of the way through a coupon period."""

    redemption: float
    coupon: float  # a year, as a percent
    count: int
    yearly: int = 1
    accrued: float = 0.0

    @property
    def interest(self) -> float:
        return -self.accrued * self.coupon / self.yearly

    def price(self, percent: float) -> float:
        """PRC for a yield: what is still to be paid, brought back to the day it is bought,
        less the interest built up."""
        rate, payment = percent / 100 / self.yearly, self.coupon / self.yearly
        wait = 1 - self.accrued  # coupon periods to the next payment
        if self.count == 1 and self.accrued:  # simple interest over the last part period
            worth = (self.redemption + payment) / (1 + wait * rate)
        else:
            last = self.count - 1 + wait
            coupons = sum((1 + rate) ** -(k + wait) for k in range(self.count))
            worth = self.redemption * (1 + rate) ** -last + payment * coupons
        return -worth - self.interest

    def percent(self, price: float) -> float:
        """YLD for a price."""
        return 100 * _root(lambda rate: self.price(rate * 100) - price, _YIELDS)


def term_bond(n: float, redemption: float, coupon: float, yearly: int = 1) -> Bond:
    """Bond Interval ▸ Term: bought on a coupon day with `n` payments left."""
    if n != int(n) or not 1 <= n <= LAST_PAYMENT:  # [TBC] a part period (row BC1)
        raise FinanceError(DOMAIN)
    return Bond(redemption, coupon, int(n), yearly)


def date_bond(  # noqa: PLR0913 (the boxes of the page)
    bought: datetime.date,
    redeemed: datetime.date,
    redemption: float,
    coupon: float,
    *,
    yearly: int = 1,
    days_in_year: str = "365",
) -> Bond:
    """Bond Interval ▸ Date: the coupons are paid on the redemption date's day, each year or
    half-year back from it ([TBC] the last day of a month too short for that day)."""
    if bought >= redeemed:
        raise FinanceError(DOMAIN)
    months, count = 12 // yearly, 1
    while (before := _months_before(redeemed, count * months)) > bought:
        count += 1
    after = _months_before(redeemed, (count - 1) * months)
    period = day_count(before, after, days_in_year)
    return Bond(redemption, coupon, count, yearly, day_count(before, bought, days_in_year) / period)


def _months_before(day: datetime.date, months: int) -> datetime.date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return datetime.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


# ---- the calculations ---------------------------------------------------------------------------


def simple_interest(days: float, percent: float, pv: float, days_in_year: str = "365") -> float:
    """SI = -(days/365 × PV × I%/100): the interest earned on money paid in (PV < 0)."""
    year = 365 if days_in_year == "365" else 360
    return -(days / year * pv * percent / 100)


def simple_future_value(days: float, percent: float, pv: float, days_in_year: str = "365") -> float:
    year = 365 if days_in_year == "365" else 360
    return -(pv + days / year * pv * percent / 100)


@dataclass(frozen=True)
class Compound:
    """Compound Interest's boxes as numbers (None for the one worked out) and its settings."""

    n: float | None
    percent: float | None
    pv: float | None
    pmt: float | None
    fv: float | None
    py: float = 1
    cy: float = 1
    begin: bool = False
    odd: str = "Off"

    def _rate(self) -> float:
        if self.percent is None:
            raise FinanceError(REQUIRED)
        if self.py <= 0 or self.cy <= 0:
            raise FinanceError(ERROR)
        if self.py == self.cy == 1:
            return self.percent / 100
        return fin.period_rate(self.percent, self.py, self.cy)

    def _factors(self, n: float, rate: float) -> tuple[float, float]:
        """(growth, annuity): 0 = growth·PV + annuity·PMT + FV. An odd (fractional) period
        earns compound or simple interest on PV, or none (Off: N is used as it is)."""
        whole = n if self.odd == "Off" else math.floor(n)
        part = n - whole
        start = {"Off": 1.0, "CI": (1 + rate) ** part, "SI": 1 + rate * part}[self.odd]
        growth = start * (1 + rate) ** whole
        if abs(rate) < 1e-15:  # noqa: PLR2004
            return growth, whole
        timing = 1 + rate if self.begin else 1
        return growth, timing * ((1 + rate) ** whole - 1) / rate

    def _known(self, *names: str) -> list[float]:
        found = [getattr(self, name) for name in names]
        if any(value is None for value in found):
            raise FinanceError(REQUIRED)
        return [float(value) for value in found]

    def solve(self, name: str) -> float:
        """The box `name` (N, I%, PV, PMT or FV) worked out from the others."""
        if name == "I%":
            return self._percent()
        if name == "N":
            pv, pmt, fv = self._known("pv", "pmt", "fv")
            try:
                return fin.periods(self._rate(), pv, pmt, fv, int(self.begin))
            except (ValueError, ZeroDivisionError) as error:
                raise FinanceError(NO_SOLUTION) from error
        (n,) = self._known("n")
        growth, annuity = self._factors(n, self._rate())
        if name == "PV":
            pmt, fv = self._known("pmt", "fv")
            return -(annuity * pmt + fv) / growth
        if name == "PMT":
            pv, fv = self._known("pv", "fv")
            if annuity == 0:
                raise FinanceError(DOMAIN)
            return -(growth * pv + fv) / annuity
        pv, pmt = self._known("pv", "pmt")
        return -(growth * pv + annuity * pmt)

    def _percent(self) -> float:
        n, pv, pmt, fv = self._known("n", "pv", "pmt", "fv")

        def residual(rate: float) -> float:
            growth, annuity = self._factors(n, rate)
            return growth * pv + annuity * pmt + fv

        size = max(abs(pv), abs(pmt) * max(n, 1), abs(fv), 1.0)
        if abs(residual(0.0)) <= 1e-12 * size:  # no interest: 0, not a rate near it
            return 0.0
        rate = _root(residual, (-0.9, -0.5, -0.1, -0.01, 1e-9, 0.001, 0.01, 0.05, 0.1, 0.5, 1, 5))
        if self.py == self.cy == 1:
            return rate * 100
        return fin.nominal_percent(rate, self.py, self.cy)


def _root(residual: Callable[[float], float], scan: tuple[float, ...]) -> float:
    """A zero of `residual`, bisected between the first two points of `scan` it changes sign
    between."""

    def safe(rate: float) -> float:  # nan where the sum is too big, or undefined, at `rate`
        try:
            return residual(rate)
        except OverflowError, ZeroDivisionError:
            return math.nan

    previous = scan[0]
    for current in scan[1:]:
        low_value = safe(previous)
        if low_value == 0:
            return previous
        if low_value * safe(current) < 0:
            low, high = previous, current
            for _ in range(200):
                middle = (low + high) / 2
                if safe(low) * safe(middle) <= 0:
                    high = middle
                else:
                    low = middle
            return (low + high) / 2
        previous = current
    raise FinanceError(NO_SOLUTION)


def npv(percent: float, cash: list[float]) -> float:
    rate = percent / 100
    return sum(flow / (1 + rate) ** k for k, flow in enumerate(cash))


def nfv(percent: float, cash: list[float]) -> float:
    return npv(percent, cash) * (1 + percent / 100) ** (len(cash) - 1)


def irr(cash: list[float]) -> float:
    """The rate, as a percent, that makes NPV 0."""
    if len(cash) < 2:  # noqa: PLR2004
        raise FinanceError(ERROR)
    scan = (-0.99, -0.5, -0.1, 1e-9, 0.01, 0.05, 0.1, 0.2, 0.5, 1, 3, 10)
    return 100 * _root(lambda rate: npv(rate * 100, cash), scan)


def payback(percent: float, cash: list[float]) -> float:
    """PBP: 0 if the first flow is not an outlay, else where the running NPV reaches 0,
    between the whole periods either side."""
    if not cash or cash[0] >= 0:
        return 0.0
    rate = percent / 100
    running = [0.0]
    for k, flow in enumerate(cash):
        running.append(running[-1] + flow / (1 + rate) ** k)
    totals = running[1:]
    for k in range(len(totals) - 1):
        if totals[k] <= 0 <= totals[k + 1]:
            return k - totals[k] / (totals[k + 1] - totals[k])
    raise FinanceError(BOX_ERROR)


@dataclass(frozen=True)
class Amortized:
    """Amortization over payments PM1 to PM2: BAL after PM2, INT and PRN of payment PM1, and
    the totals ΣINT and ΣPRN."""

    bal: float
    interest: float
    principal: float
    sum_interest: float
    sum_principal: float


@dataclass(frozen=True)
class Loan:
    """Amortization's boxes: payments PM1 to PM2 of a loan of PV at I% with payment PMT."""

    first: float
    last: float
    percent: float
    pv: float
    pmt: float
    py: float = 1
    cy: float = 1
    begin: bool = False

    def schedule(self) -> Amortized:
        """The guide's schedule, unrounded: PRN = PMT + BAL·i, INT = PMT - PRN, BAL += PRN;
        with payments at the beginning the first payment is all principal."""
        first, last = self.first, self.last
        if not (1 <= first <= LAST_PAYMENT and 1 <= last <= LAST_PAYMENT):
            raise FinanceError(PAYMENT_RANGE)
        if first != int(first) or last != int(last) or first > last:
            raise FinanceError(ERROR)
        if self.py <= 0 or self.cy <= 0:
            raise FinanceError(ERROR)
        if self.py == self.cy == 1:
            rate = self.percent / 100
        else:
            rate = fin.period_rate(self.percent, self.py, self.cy)
        balance = self.pv
        rows: list[tuple[float, float]] = []
        for k in range(1, int(last) + 1):
            principal = self.pmt if self.begin and k == 1 else self.pmt + balance * rate
            rows.append((self.pmt - principal, principal))
            balance += principal
        chosen = rows[int(first) - 1 :]
        return Amortized(
            balance,
            chosen[0][0],
            chosen[0][1],
            sum(row[0] for row in chosen),
            sum(row[1] for row in chosen),
        )


def effective(n: float, apr: float) -> float:
    if n <= 0:
        raise FinanceError(ERROR)
    return fin.effective_percent(apr, n)


def nominal(n: float, eff: float) -> float:
    if n <= 0:
        raise FinanceError(ERROR)
    return fin.nominal_from_effective(eff, n)


def price_cost(sell: float, margin: float) -> float:
    return sell * (1 - margin / 100)


def price_sell(cost: float, margin: float) -> float:
    if margin == 100:  # noqa: PLR2004
        raise FinanceError(UNDEFINED)
    return cost / (1 - margin / 100)


def price_margin(cost: float, sell: float) -> float:
    if sell == 0:
        raise FinanceError(UNDEFINED)
    return (1 - cost / sell) * 100


METHODS = ("SL", "FP", "SYD", "DB")


@dataclass(frozen=True)
class Asset:
    """Depreciation's boxes: N years, rate I%, cost PV, residual FV, year j, and YR1 months of
    depreciation in the first year (fewer than 12 adds a part year N+1 at the end)."""

    n: float
    percent: float
    pv: float
    fv: float
    year: float
    yr1: float = 12

    def depreciation(self, method: str) -> tuple[float, float]:
        """(depreciation in year j, value left to depreciate after it) by SL, FP, SYD or DB."""
        n, year, yr1 = self.n, self.year, self.yr1
        if n <= 0 or year != int(year) or not 1 <= yr1 <= 12:  # noqa: PLR2004
            raise FinanceError(ERROR)
        years = int(n) + (yr1 != 12)  # noqa: PLR2004
        if not 1 <= year <= years:
            raise FinanceError(ERROR)
        amount, left = 0.0, self.pv - self.fv
        for j in range(1, int(year) + 1):
            amount = self._year(method, j, left, last=j == years and yr1 != 12)  # noqa: PLR2004
            left -= amount
        return amount, left

    def _year(self, method: str, j: int, left: float, *, last: bool) -> float:
        first, rest = self.yr1 / 12, (12 - self.yr1) / 12
        if method == "SL":
            each = (self.pv - self.fv) / self.n
            return each * first if j == 1 else each * rest if last else each
        if method in ("FP", "DB"):
            rate = self.percent / 100 / (self.n if method == "DB" else 1)
            return self.pv * rate * first if j == 1 else left if last else (left + self.fv) * rate
        return self._digits(j, last=last)

    def _digits(self, j: int, *, last: bool) -> float:
        n, spread = self.n, self.pv - self.fv
        first = n / (n * (n + 1) / 2) * self.yr1 / 12 * spread
        if j == 1:
            return first
        left = n - self.yr1 / 12
        part = left - math.floor(left)
        scale = (math.floor(left) + 1) * (math.floor(left) + 2 * part) / 2
        share = (left - j + 2) / scale * (spread - first)
        return share * (12 - self.yr1) / 12 if last else share


def break_even(
    costs: tuple[float, float, float], prf: float, *, ratio: bool
) -> tuple[float, float]:
    """(QBE, SBE) for (PRC, VCU, FC): the units and sales that give the profit PRF, or with
    `ratio` a profit of PRF percent of sales."""
    prc, vcu, fc = costs
    per_unit = prc * (1 - prf / 100) - vcu if ratio else prc - vcu
    if per_unit == 0:
        raise FinanceError(UNDEFINED)
    units = fc / per_unit if ratio else (fc + prf) / per_unit
    return units, units * prc


def _ratio(top: float, bottom: float) -> float:
    if bottom == 0:
        raise FinanceError(UNDEFINED)
    return top / bottom


# ---- a page's boxes worked out --------------------------------------------------------------

# a box read: a number, flows or a date; None if it is empty, INVALID if it could not be read
Value = float | list[float] | datetime.date | str | None
Answer = float | datetime.date


class _Read:
    """The boxes of a page as read, with the device's message for one empty or wrong."""

    def __init__(self, values: dict[str, Value]) -> None:
        self.values = values

    def _filled(self, name: str) -> Value:
        value = self.values.get(name)
        if value is None:
            raise FinanceError(REQUIRED)
        return value

    def numbers(self, *names: str) -> list[float]:
        found = [self._filled(name) for name in names]
        if not all(isinstance(value, float | int) for value in found):
            raise FinanceError(ERROR)
        return [float(value) for value in found if isinstance(value, float | int)]

    def number(self, name: str) -> float:
        return self.numbers(name)[0]

    def flows(self, name: str) -> list[float]:
        value = self._filled(name)
        if not isinstance(value, list) or not value:
            raise FinanceError(ERROR)
        return value

    def date(self, name: str) -> datetime.date:
        value = self._filled(name)
        if not isinstance(value, datetime.date):
            raise FinanceError(ERROR)
        return value


def _simple(page: Page, name: str, read: _Read) -> Answer:
    days, percent, pv = read.numbers("Days", "I%", "PV")
    work = simple_interest if name == "SI" else simple_future_value
    return work(days, percent, pv, page.setting(DAYS))


_COMPOUND = ("N", "I%", "PV", "PMT", "FV")


def _compound(page: Page, name: str, read: _Read) -> Answer:
    py, cy = read.numbers("P/Y", "C/Y")
    known: dict[str, float | None] = {}
    for key in _COMPOUND:
        value = read.values.get(key)
        if key != name and value is not None and not isinstance(value, float | int):
            raise FinanceError(ERROR)
        known[key] = float(value) if key != name and isinstance(value, float | int) else None
    return Compound(
        known["N"],
        known["I%"],
        known["PV"],
        known["PMT"],
        known["FV"],
        py,
        cy,
        begin=page.setting(PAYMENT) == "Begin",
        odd=page.setting(ODD),
    ).solve(name)


def _cash(_page: Page, name: str, read: _Read) -> Answer:
    cash = read.flows("Cash")
    if name == "IRR":
        return irr(cash)
    work = {"NPV": npv, "NFV": nfv, "PBP": payback}[name]
    return work(read.number("I%"), cash)


def _amortization(page: Page, name: str, read: _Read) -> Answer:
    first, last, percent, pv, pmt, py, cy = read.numbers(
        "PM1", "PM2", "I%", "PV", "PMT", "P/Y", "C/Y"
    )
    begin = page.setting(PAYMENT) == "Begin"
    done = Loan(first, last, percent, pv, pmt, py, cy, begin).schedule()
    parts = {
        "BAL": done.bal,
        "INT": done.interest,
        "PRN": done.principal,
        "ΣINT": done.sum_interest,
        "ΣPRN": done.sum_principal,
    }
    return parts[name]


def _conversion(_page: Page, name: str, read: _Read) -> Answer:
    n, other = read.numbers("N", "APR" if name == "EFF" else "EFF")
    return effective(n, other) if name == "EFF" else nominal(n, other)


def _cost(_page: Page, name: str, read: _Read) -> Answer:
    if name == "Cost":
        return price_cost(*read.numbers("Sell", "Margin"))
    if name == "Sell":
        return price_sell(*read.numbers("Cost", "Margin"))
    return price_margin(*read.numbers("Cost", "Sell"))


def _day_count(page: Page, name: str, read: _Read) -> Answer:
    if name == "Days":
        return day_count(read.date("d1"), read.date("d2"), page.setting(DAYS))
    if page.setting(DAYS) != "365":  # [TBC] a date from a 360-day count
        raise FinanceError(ERROR)
    if name == "d2":
        return date_after(read.date("d1"), read.number("Days"))
    return date_after(read.date("d2"), -read.number("Days"))


def _bond_of(page: Page, read: _Read) -> Bond:
    yearly = 2 if page.setting(COMPOUNDING) == "Semi-annual" else 1
    if page.setting(BOND) == "Term":
        n, redemption, coupon = read.numbers("N", "RDV", "CPN")
        return term_bond(n, redemption, coupon, yearly)
    redemption, coupon = read.numbers("RDV", "CPN")
    return date_bond(
        read.date("d1"),
        read.date("d2"),
        redemption,
        coupon,
        yearly=yearly,
        days_in_year=page.setting(DAYS),
    )


def _bond(page: Page, name: str, read: _Read) -> Answer:
    bond = _bond_of(page, read)
    if name == "YLD":
        return bond.percent(read.number("PRC"))
    return bond.price(read.number("YLD"))


def with_answer(
    page: Page, name: str, answer: Answer, values: dict[str, Value]
) -> dict[str, float]:
    """The boxes with no button that `name`'s button fills too: a bond's INT and Cost (check 6
    AX10)."""
    if page.kind != BOND_CALC:
        return {}
    read = _Read({**values, name: answer})
    interest = _bond_of(page, read).interest
    return {"INT": interest, "Cost": read.number("PRC") + interest}


def _depreciation(page: Page, name: str, read: _Read) -> Answer:
    asset = Asset(*read.numbers("N", "I%", "PV", "FV", "j", "YR1"))
    if name == "RDV":  # by the method worked out last
        return asset.depreciation(page.method)[1]
    found = asset.depreciation(name)[0]
    page.method = name
    return found


def _break_even(page: Page, name: str, read: _Read) -> Answer:
    prc, vcu, fc, prf = read.numbers("PRC", "VCU", "FC", "PRF")
    found = break_even((prc, vcu, fc), prf, ratio=page.setting(PROFIT) == "Ratio")
    return found[0] if name == "QBE" else found[1]


def _safety(_page: Page, _name: str, read: _Read) -> Answer:
    sal, sbe = read.numbers("SAL", "SBE")
    return _ratio(sal - sbe, sal)


def _operating(_page: Page, _name: str, read: _Read) -> Answer:
    sal, vc, fc = read.numbers("SAL", "VC", "FC")
    return _ratio(sal - vc, sal - vc - fc)


def _financial(_page: Page, _name: str, read: _Read) -> Answer:
    ebit, paid = read.numbers("EBIT", "INT")
    return _ratio(ebit, ebit - paid)


def _combined(_page: Page, _name: str, read: _Read) -> Answer:
    sal, vc, fc, paid = read.numbers("SAL", "VC", "FC", "INT")
    return _ratio(sal - vc, sal - vc - fc - paid)


def _quantity(_page: Page, name: str, read: _Read) -> Answer:
    """SAL = PRC × QTY (sales) and VC = VCU × QTY (units made): any one from the other two."""
    total, each, count = (
        ("SAL", "PRC", "QTY")
        if name in ("SAL", "PRC", "QTY")
        else (
            "VC",
            "VCU",
            "QTY₂",
        )
    )
    if name == total:
        a, b = read.numbers(each, count)
        return a * b
    whole, part = read.numbers(total, count if name == each else each)
    return _ratio(whole, part)


_SOLVERS = {
    SIMPLE: _simple,
    COMPOUND: _compound,
    CASH: _cash,
    AMORTIZATION: _amortization,
    CONVERSION: _conversion,
    COST: _cost,
    DAY_COUNT: _day_count,
    BOND_CALC: _bond,
    DEPRECIATION: _depreciation,
    BREAK_EVEN: _break_even,
    SAFETY: _safety,
    OPERATING: _operating,
    FINANCIAL: _financial,
    COMBINED: _combined,
    QUANTITY: _quantity,
}


def solve(page: Page, name: str, values: dict[str, Value]) -> Answer:
    """The box `name` on `page` worked out from `values` (each box's number, list of flows or
    date, None if it is empty or INVALID). Raises `FinanceError` with the device's message:
    REQUIRED for an empty box it needs, UNDEFINED or BOX_ERROR to show in the box."""
    work = _SOLVERS.get(page.kind)
    if work is None:
        raise FinanceError(ERROR)
    try:
        answer = work(page, name, _Read(values))
    except FinanceError:
        raise
    except (ArithmeticError, TypeError, ValueError) as error:  # too big, or no real answer
        raise FinanceError(DOMAIN) from error
    if isinstance(answer, complex):
        raise FinanceError(DOMAIN)
    return answer


def shown(value: float) -> str:
    """A worked-out value in its box: ten significant digits, `ᴇ` for the very large or
    small [TBC] the device's own rounding in these boxes."""
    if not math.isfinite(value):
        raise FinanceError(DOMAIN)
    if value == 0:
        return "0"
    text = f"{value:.10g}"
    if "e" in text:
        mantissa, _, exponent = text.partition("e")
        return f"{mantissa}ᴇ{int(exponent)}"
    return text
