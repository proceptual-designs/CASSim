"""The ClassPad's Statistics application, as a model (no Flet; SDD-16; slice 8f).

The Stat Editor shows lists as columns, `list1` to `list6` by default, three at a time, each with
its name at the top and a `Cal▶` row at the foot (user's guide pp. 128-130). The lists are the
engine's variables, as every list is (decision 0031): the editor keeps the items as the engine
wrote them, for drawing, and writes a column back with `{…}⇒list1` when a cell changes.

Calc works out One-Variable, Two-Variable and the regressions from the lists, with CASSim's
statistics (`core.compat.statistics`: the school quartiles, as the device's default, p. 136), and
shows them in the `Stat Calculation` dialog in the device's order (pp. 133-138). The forms and
orders are from the user's guide and the How Do I book; none is checked on the emulator yet
(simulator-todo AG).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction

from cassim.core.compat import statistics as stats
from cassim.device.wizard import Field
from cassim.devices.classpad.menus import Choice
from cassim.stats.data import NumericExpression

LISTS = tuple(f"list{n}" for n in range(1, 7))
SHOWN = 3  # columns across (Graph Format's Cell Width Pattern: 3 Cells, the default, p. 37)
NAME, CAL = -1, -2  # the rows above and below the data: the list's name, and `Cal▶`
TITLE = "Stat Calculation"  # the result dialog (p. 134)
SET_TITLE = "Set Calculation"  # the Calc commands' dialog (p. 134)
FREQ_ONE = "1"
UNDEFINED = "Undefined"  # what Insert Cell puts in (check 5 AG4)
# the emulator's messages (check 5 AG7): lists of different lengths, and an item that is a name
DIMENSION, UNDEFINED_VARIABLE = "Invalid Dimension", "Undefined Variable"
_LETTER = re.compile(r"[A-Za-z]")
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,7}$")  # up to 8 bytes (p. 129)
_BARE_ROOT = re.compile(r"√(\d+(?:\.\d+)?|[A-Za-zπ])")
_DECIMAL = re.compile(r"[-−]?(?:\d+\.\d*|\.\d+|\d+(?=ᴇ))(?:ᴇ[-−+]?\d+)?$")  # `1.5`, `-2.5ᴇ-3`


# ---- the editor ------------------------------------------------------------------------------


@dataclass
class StatEditor:
    """The columns shown, what each holds (the engine's text for each item at full precision,
    and as the Number Format shows it), and the cell the cursor is on."""

    names: list[str] = field(default_factory=lambda: list(LISTS))  # "" for a closed column
    items: dict[str, list[str]] = field(default_factory=dict)  # worked out and stored from
    shown: dict[str, list[str]] = field(default_factory=dict)  # drawn in the cells
    column: int = 0
    row: int = 0  # a data row from 0; NAME or CAL for the rows above and below
    first: int = 0  # the leftmost column shown
    formulas: dict[str, str] = field(default_factory=dict)  # a column's Cal= formula
    last: Report | None = None  # DispStat shows it again

    @property
    def name(self) -> str:
        return self.names[self.column]

    def column_items(self, name: str) -> list[str]:
        return self.items.get(name, [])

    def shown_item(self, name: str, row: int) -> str:
        """A cell's text as the Number Format shows it (its full item if not known)."""
        items, shown = self.column_items(name), self.shown.get(name, [])
        if len(shown) != len(items):
            shown = items
        return shown[row] if 0 <= row < len(shown) else ""

    def keep(self, name: str, result_text: str, result_full: str) -> list[str] | None:
        """The engine's list `name` kept: its items at full precision for working out and
        storing, and as shown for the cells. None if the result is not a list."""
        items = items_of(result_full or result_text)
        if items is None:
            return None
        shown = items_of(result_text)
        self.items[name] = items
        self.shown[name] = shown if shown is not None and len(shown) == len(items) else items
        return items

    def move(self, *, down: int = 0, across: int = 0) -> None:
        """The cursor keys: down past the last item to the empty cell after it (where a new
        item goes), up to the name; across the columns, the view following."""
        if across:
            self.column = max(0, min(len(self.names) - 1, self.column + across))
            if self.column < self.first:
                self.first = self.column
            elif self.column >= self.first + SHOWN:
                self.first = self.column - SHOWN + 1
        if down:
            last = len(self.column_items(self.name))  # the empty cell after the items
            order = [NAME, *range(last + 1)]
            at = order.index(self.row) if self.row in order else len(order) - 1
            self.row = order[max(0, min(len(order) - 1, at + down))]

    def select(self, column: int, row: int) -> None:
        """A tap on a cell. A cell below the empty one after the items selects that empty
        cell, so what is typed goes where the cursor shows (as the cursor keys stop there;
        the device's own behaviour is to check [TBC], AG)."""
        self.column = max(0, min(len(self.names) - 1, column))
        self.row = row if row < 0 else min(row, len(self.column_items(self.name)))
        if not self.first <= self.column < self.first + SHOWN:
            self.first = max(0, min(self.column, len(self.names) - SHOWN))

    def prompt(self) -> str:
        """The edit line's label (p. 128; How Do I p. 141): `[  5]=` for a cell, `list=` for a
        name, `Cal=` for the Cal row."""
        if self.row == NAME:
            return "list="
        if self.row == CAL:
            return "Cal="
        return f"[{self.row + 1:>3}]="

    def current_text(self) -> str:
        """What the selected cell holds, for the edit line."""
        if self.row == NAME:
            return self.name
        if self.row == CAL:
            return self.formulas.get(self.name, "")
        items = self.column_items(self.name)
        return items[self.row] if 0 <= self.row < len(items) else ""

    def put(self, text: str) -> list[str]:
        """The selected cell's new item (the engine's text for it): the column with it, to be
        stored. A cell past the end adds an item; the cursor goes down, as on the device."""
        items = list(self.column_items(self.name))
        if self.row >= len(items):
            items.append(text)
        else:
            items[self.row] = text
        self.items[self.name] = items
        self.shown.pop(self.name, None)  # the cells show the items until they are stored
        self.row += 1
        return items

    def delete_cell(self) -> list[str] | None:
        """Edit ▸ Delete ▸ Cell: the item goes and the ones below move up."""
        items = list(self.column_items(self.name))
        if not 0 <= self.row < len(items):
            return None
        del items[self.row]
        self.items[self.name] = items
        self.shown.pop(self.name, None)  # the cells show the items until they are stored
        return items

    def insert_cell(self) -> list[str] | None:
        """Edit ▸ Insert Cell: `Undefined` above the cursor (emulator, check 5 AG4)."""
        items = list(self.column_items(self.name))
        if not self.name or not 0 <= self.row <= len(items):
            return None
        items.insert(self.row, UNDEFINED)
        self.items[self.name] = items
        self.shown.pop(self.name, None)  # the cells show the items until they are stored
        return items

    def rename(self, name: str) -> str | None:
        """A name typed in the name cell: that list in this column (an existing one's items
        come with it, p. 129). A list already in another column may be shown in both (check 5
        AG5). The reason it will not do, or None."""
        if not _NAME.match(name):
            return "Invalid name"
        self.names[self.column] = name
        self.row = 0
        return None


def is_name(name: str) -> bool:
    """Whether a list may have this name."""
    return _NAME.match(name) is not None


def number_texts(values: Sequence[float]) -> list[str]:
    """Worked-out numbers as entries that keep every digit: `3`, `0.1`, `1.5ᴇ-7`."""
    found = []
    for value in values:
        whole = value == int(value) and abs(value) < 1e15  # noqa: PLR2004
        mantissa, _, power = repr(float(value)).partition("e")
        text = f"{mantissa}ᴇ{int(power)}" if power else mantissa
        found.append(str(int(value)) if whole else text)
    return found


def list_text(items: Sequence[str]) -> str:
    """A column as a list for the engine: `{1,1/3,5/2}`. A decimal typed in a cell stays a
    decimal even in Standard, where Main makes `1.5` 3/2 (check 5 AG6), so it is stored as
    `approx(1.5)`; a calculation such as `1/3+1` is worked out as Main would (4/3)."""
    return (
        "{" + ",".join(f"approx({item})" if _DECIMAL.match(item) else item for item in items) + "}"
    )


def items_of(text: str) -> list[str] | None:
    """The items of a list the engine wrote, `{1,1/3,5/2}`; None if it is not a list (an
    undefined name comes back as itself)."""
    text = text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return None
    inner = text[1:-1].strip()
    if not inner:
        return []
    found, depth, start = [], 0, 0
    for index, character in enumerate(inner):
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif character == "," and depth == 0:
            found.append(inner[start:index].strip())
            start = index + 1
    found.append(inner[start:].strip())
    return found


def number(text: str) -> Fraction | float | None:
    """An item as a number: `1/3`, `-4`, `2.5`, `√2`, `3·π`; None for anything else."""
    shown = _BARE_ROOT.sub(r"√(\1)", text.replace("−", "-"))
    try:
        return NumericExpression().evaluate(shown)
    except Exception:  # any item that is not a number
        return None


def numbers(items: Sequence[str]) -> list[Fraction] | None:
    """A column's items as exact numbers (a decimal as the fraction it stands for); None if an
    item is not a number."""
    found: list[Fraction] = []
    for item in items:
        value = number(item)
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return None
        found.append(Fraction(value))
    return found


# ---- shown values -----------------------------------------------------------------------------


WIDTH = 9  # a result's characters: digits, point and sign (`0.9243376`, `-1221.535`)
_LARGEST_POWER = 700.0  # e to it is about a float's largest
_SMALLEST = 1e-300  # a float's full precision ends about here


def box_text(value: float) -> str:
    """A number for a setting's box (Set Interval, View Window): 10 significant figures, the
    exponent written with ᴇ as the device writes it (`1.5ᴇ-7`, not Python's `1.5e-07`)."""
    text = f"{value:.10g}"
    if "e" in text:
        mantissa, _, exponent = text.partition("e")
        return f"{mantissa}ᴇ{int(exponent)}"
    return text


def shown(value: float | Fraction | Decimal) -> str:
    """A result as the Stat Calculation dialog shows it: 9 characters, so 8 digits and a
    point, a minus sign taking one (`0.9243376`, `11.263214`, `-1221.535`; How Do I pp. 59,
    144), and ᴇ below 0.01, as Normal 1 does (`2.7465ᴇ-3`; p. 138). A Decimal may be beyond
    a float's range (`7.15ᴇ-509`)."""
    exact = value if isinstance(value, Decimal) else None
    if exact is not None:
        if not exact.is_finite():
            return "Undefined"
        value = float(exact)
    else:
        value = float(value)
        if not math.isfinite(value):
            return "Undefined"
        exact = Decimal(value)
    if exact == 0:
        return "0"
    size = abs(exact)
    digits = WIDTH - 1 - (exact < 0)
    if size < Decimal("0.01") or size >= 10**digits:  # Normal 1's switch
        return _exponent_form(exact)
    whole = max(1, math.floor(math.log10(size)) + 1)
    text = f"{value:.{max(0, digits - whole)}f}"
    if abs(float(text)) >= 10**whole:  # 9.99999999 rounds up to 10.000000: one digit fewer
        text = f"{value:.{max(0, digits - whole - 1)}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _exponent_form(value: Decimal) -> str:
    """ᴇ form in the same 9 characters: the exponent takes room from the mantissa's digits
    (`6.4815ᴇ-3`, `1.0087ᴇ-3`, `7.15ᴇ-509`; emulator, check 5 AG3 and AG12)."""
    exponent = value.adjusted()
    mantissa = value
    for _ in range(2):  # rounding up may carry into the next power of 10 (9.99999ᴇ-3)
        places = max(0, WIDTH - len(f"ᴇ{exponent}") - 2 - (value < 0))  # sign, digit, point
        mantissa = value.scaleb(-exponent).quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN)
        if abs(mantissa) < 10:  # noqa: PLR2004 (one digit before the point)
            break
        exponent += 1
    text = format(mantissa, "f")
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return f"{text}ᴇ{exponent}"


# ---- Calc ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Report:
    """What `Stat Calculation` shows: the command, a model's formula, and `label =value`
    rows in order. `formula` and `coefficients` are a regression's, for Copy Formula."""

    command: str
    rows: tuple[tuple[str, str], ...]
    formula: str = ""
    equation: str = ""  # the fitted function of x, in the dialect's line form
    curve: Callable[[float], float] | None = field(default=None, compare=False)  # drawn


_COEFFICIENT = re.compile(r"(?<![^\W_])[a-h](?![^\W_])")  # a letter on its own: not ln's or sin's


def fitted(report: Report) -> str:
    """A regression's model with its values, as Trace shows it: `y=0.6·x+2.2` (check 6 AW5)."""
    values = dict(report.rows)
    written = _COEFFICIENT.sub(lambda m: values.get(m[0], m[0]), report.formula)
    return written.replace("+-", "-")


ONE_VARIABLE, TWO_VARIABLE = "One-Variable", "Two-Variable"
RESIDUAL = "residual"  # the list Copy Residual's On keeps
# Calc ▸ Regression, in the device's order (How Do I p. 144; UG p. 133): the command, the
# model shown, the coefficient letters, whether r is shown, and whether r² is
_Model = tuple[str, str, bool, bool]
REGRESSIONS: dict[str, _Model] = {
    "Linear Reg": ("y=a·x+b", "ab", True, True),
    "MedMed Line": ("y=a·x+b", "ab", False, False),
    "Quadratic Reg": ("y=a·x²+b·x+c", "abc", False, True),
    "Cubic Reg": ("y=a·x³+b·x²+c·x+d", "abcd", False, True),
    "Quartic Reg": ("y=a·x⁴+b·x³+c·x²+d·x+e", "abcde", False, True),
    "Logarithmic Reg": ("y=a+b·ln(x)", "ab", True, True),
    "Exponential Reg": ("y=a·e^(b·x)", "ab", True, True),
    "abExponential Reg": ("y=a·b^x", "ab", True, True),
    "Power Reg": ("y=a·x^b", "ab", True, True),
    "Sinusoidal Reg": ("y=a·sin(b·x+c)+d", "abcd", False, False),
    "Logistic Reg": ("y=c/(1+a·e^(-b·x))", "abc", False, False),
}
# Linear Reg's formula drop-down, on the Stat Calculation window and remembered (HDI p. 144;
# emulator, check 5 AG3)
LINEAR_FORMS = ("y=a·x+b", "y=a+b·x")
# the equation each puts in a Graph Editor line (Copy Formula), from the letters' values
_EQUATIONS: dict[str, Callable[[dict[str, str]], str]] = {
    "y=a·x+b": lambda v: f"{v['a']}·x+{v['b']}",
    "y=a+b·x": lambda v: f"{v['a']}+{v['b']}·x",
    "y=a·x²+b·x+c": lambda v: f"{v['a']}·x^2+{v['b']}·x+{v['c']}",
    "y=a·x³+b·x²+c·x+d": lambda v: f"{v['a']}·x^3+{v['b']}·x^2+{v['c']}·x+{v['d']}",
    "y=a·x⁴+b·x³+c·x²+d·x+e": lambda v: (
        f"{v['a']}·x^4+{v['b']}·x^3+{v['c']}·x^2+{v['d']}·x+{v['e']}"
    ),
    "y=a+b·ln(x)": lambda v: f"{v['a']}+{v['b']}·ln(x)",
    "y=a·e^(b·x)": lambda v: f"{v['a']}·ⅇ^({v['b']}·x)",
    "y=a·b^x": lambda v: f"{v['a']}·{v['b']}^x",
    "y=a·x^b": lambda v: f"{v['a']}·x^{v['b']}",
    "y=a·sin(b·x+c)+d": lambda v: f"{v['a']}·sin({v['b']}·x+{v['c']})+{v['d']}",
    "y=c/(1+a·e^(-b·x))": lambda v: f"{v['c']}/(1+{v['a']}·ⅇ^(-{v['b']}·x))",
}
# the parameters each model has, for MSe's divisor n - p (p. 138: n - 2 for the two-letter
# models and, as printed, for Sinusoidal and Logistic; n - 3, n - 4, n - 5 for the polynomials)
_DIVISOR = {"Quadratic Reg": 3, "Cubic Reg": 4, "Quartic Reg": 5}


def expanded(values: Sequence[Fraction], frequencies: Sequence[Fraction] | None) -> list[Fraction]:
    """The values with each repeated its frequency's times. A frequency must be a whole number
    of 0 or more here (the device takes decimals for One-Variable: to come)."""
    if frequencies is None:
        return list(values)
    if len(frequencies) != len(values):
        raise ValueError(DIMENSION)
    found: list[Fraction] = []
    for value, frequency in zip(values, frequencies, strict=True):
        if frequency < 0 or frequency.denominator != 1:
            raise ValueError("Invalid data")
        found.extend([value] * int(frequency))
    return found


def one_variable(values: Sequence[Fraction]) -> Report:
    """x̄ Σx Σx² σx sx n minX Q₁ Med Q₃ maxX Mode ModeN ModeF (p. 136; How Do I p. 59). When
    several values are modes, each has its own `Mode` row, smallest first (emulator, check 5
    AG1)."""
    if not values:
        raise ValueError("Too few data")
    summary = stats.summarise(sorted(values))
    counts = Counter(values)
    top = max(counts.values())
    modes = sorted(value for value, count in counts.items() if count == top)
    sx = summary.sample_deviation
    rows = (
        ("x̄", shown(summary.mean)),
        ("Σx", shown(summary.total)),
        ("Σx²", shown(summary.total_squares)),
        ("σx", shown(summary.population_deviation)),
        ("sx", shown(sx) if summary.n > 1 else "Undefined"),
        ("n", str(summary.n)),
        ("minX", shown(summary.minimum)),
        ("Q₁", shown(summary.q1)),
        ("Med", shown(summary.median)),
        ("Q₃", shown(summary.q3)),
        ("maxX", shown(summary.maximum)),
        *(("Mode", shown(mode)) for mode in modes),  # each its own row (check 5 AG1)
        ("ModeN", str(len(modes))),
        ("ModeF", str(top)),
    )
    return Report(ONE_VARIABLE, rows)


def two_variable(xs: Sequence[Fraction], ys: Sequence[Fraction]) -> Report:
    """x̄ Σx Σx² σx sx n ȳ Σy Σy² (How Do I p. 143), then σy sy Σxy minX maxX minY maxY (the
    guide lists them; their order to check, AG2)."""
    if len(xs) != len(ys):
        raise ValueError(DIMENSION)
    if not xs:
        raise ValueError("Too few data")
    x, y = stats.summarise(sorted(xs)), stats.summarise(sorted(ys))

    def deviation(summary: stats.Summary) -> str:
        return shown(summary.sample_deviation) if summary.n > 1 else "Undefined"

    rows = (
        ("x̄", shown(x.mean)),
        ("Σx", shown(x.total)),
        ("Σx²", shown(x.total_squares)),
        ("σx", shown(x.population_deviation)),
        ("sx", deviation(x)),
        ("n", str(x.n)),
        ("ȳ", shown(y.mean)),
        ("Σy", shown(y.total)),
        ("Σy²", shown(y.total_squares)),
        ("σy", shown(y.population_deviation)),
        ("sy", deviation(y)),
        ("Σxy", shown(stats.cross_total(xs, ys))),
        ("minX", shown(x.minimum)),
        ("maxX", shown(x.maximum)),
        ("minY", shown(y.minimum)),
        ("maxY", shown(y.maximum)),
    )
    return Report(TWO_VARIABLE, rows)


def regression(
    command: str, xs: Sequence[Fraction], ys: Sequence[Fraction], form: str = ""
) -> Report:
    """A Calc ▸ Regression command's results: a, b, … then r, r² and MSe as the model has
    them (p. 138)."""
    if len(xs) != len(ys):
        raise ValueError(DIMENSION)
    formula, letters, with_r, with_r2 = REGRESSIONS[command]
    if command == "Linear Reg" and form in LINEAR_FORMS:
        formula = form
    needed = max(len(letters), 2) + (1 if command in ("Sinusoidal Reg", "Logistic Reg") else 0)
    if len(xs) < needed:
        raise ValueError("Too few data")
    try:  # data the model cannot take: ln of a value ≤ 0, an overflow, a singular system
        values, predict, r, r_squared, logged = _fit(command, formula, list(xs), list(ys))
        rows = [(letter, shown(values[letter])) for letter in letters]
        if with_r and r is not None:
            rows.append(("r", shown(r)))
        if with_r2 and r_squared is not None:
            rows.append(("r²", shown(r_squared)))
        if command != "MedMed Line":
            mse = _mse(command, xs, ys, predict, logged=logged)
            rows.append(("MSe", "" if math.isnan(mse) else shown(mse)))  # blank: n ≤ p (AG7)
        equation = _EQUATIONS[formula]({letter: _exact(values[letter]) for letter in letters})
        if isinstance(values["a"], Decimal):  # a beyond a float: the graph's floats overflow
            equation = _logged_equation(command, values)
    except (ArithmeticError, TypeError, ValueError) as error:  # the wording a guess [TBC]
        raise ValueError("Invalid data") from error
    return Report(command, tuple(rows), formula, equation.replace("+-", "-"), predict)


_Fitted = tuple[
    dict[str, float | Decimal], Callable[[float], float], float | None, float | None, bool
]


def _fit(command: str, formula: str, xs: list[Fraction], ys: list[Fraction]) -> _Fitted:
    """The coefficients by the device's letters, the model, r, r² and whether it was fitted to
    ln y, from CASSim's fits (`core.compat.statistics`)."""
    names = {
        "Linear Reg": "LinRegBx" if formula == "y=a+b·x" else "LinRegMx",
        "MedMed Line": "MedMed",
        "Quadratic Reg": "QuadReg",
        "Cubic Reg": "CubicReg",
        "Quartic Reg": "QuartReg",
        "Logarithmic Reg": "LnReg",
        "Exponential Reg": "ExpReg",
        "abExponential Reg": "ExpReg",
        "Power Reg": "PowerReg",
        "Logistic Reg": "Logistic",
    }
    if command == "Sinusoidal Reg":
        return _sine(xs, ys)
    if command in ("Exponential Reg", "abExponential Reg"):
        return _exponential(xs, ys, ab=command == "abExponential Reg")
    fit = stats.fit_regression(names[command], xs, ys)
    values: dict[str, float | Decimal] = dict(fit.coefficients)
    if "m" in values:  # a·x+b: the slope is a
        values = {"a": values["m"], "b": values["b"]}
    return (
        values,
        fit.predict,
        fit.r,
        fit.r_squared,
        fit.transformed and command != "Logarithmic Reg",
    )


def _exponential(xs: list[Fraction], ys: list[Fraction], *, ab: bool) -> _Fitted:
    """Exponential Reg (a·e^(b·x)) and abExponential Reg (a·b^x), from the line through
    (x, ln y), kept in logs: for x = 2000 to 2005, a = e^(-1170.6…) = 7.15ᴇ-509, beyond a float
    (it was Invalid data; check 5 AG12), so a is a Decimal."""
    if any(y <= 0 for y in ys):
        raise ValueError("Invalid data")
    line = stats.line_fit(xs, [Fraction(math.log(y)) for y in ys])
    start, slope = line.intercept, line.slope
    exact = Decimal(start).exp()
    near = float(exact)
    a: float | Decimal = near if _SMALLEST < abs(near) < math.inf else exact  # a float if it can

    def predict(x: float) -> float:
        return math.exp(min(start + slope * x, _LARGEST_POWER))

    values: dict[str, float | Decimal] = {"a": a, "b": math.exp(slope) if ab else slope}
    return values, predict, line.r, line.r_squared, True


def _sine(xs: list[Fraction], ys: list[Fraction]) -> _Fitted:
    """Sinusoidal Reg with b no smaller than π/(4·(maxX - minX)): at most an eighth of a wave
    over the data. On line-like data the error keeps falling as b goes to 0 (a huge, flat wave:
    CASSim's a was 84576.694); the emulator stops at that bound, b = π/20 for x = 1 to 6, giving
    a = 13.311916 (check 5 AG3). The bound fits the one case seen."""
    span = float(max(xs) - min(xs))
    if span <= 0:
        raise ValueError("Invalid data")
    a, b, c, d = stats.sine_fit(xs, ys, lowest=math.pi / (4 * span))

    def predict(x: float) -> float:
        return a * math.sin(b * x + c) + d

    return {"a": a, "b": b, "c": c, "d": d}, predict, None, None, False


def _mse(
    command: str,
    xs: Sequence[Fraction],
    ys: Sequence[Fraction],
    predict: Callable[[float], float],
    *,
    logged: bool,
) -> float:
    """The mean square error, Σ residual² / (n - p); on ln y for the models fitted that way
    (p. 138)."""
    total = 0.0
    for x, y in zip(xs, ys, strict=True):
        guess = predict(float(x))
        if logged:
            total += (math.log(float(y)) - math.log(guess)) ** 2
        else:
            total += (float(y) - guess) ** 2
    divisor = len(xs) - _DIVISOR.get(command, 2)
    return total / divisor if divisor > 0 else math.nan


def _logged_equation(command: str, values: dict[str, float | Decimal]) -> str:
    """An exponential model whose a is beyond a float, with ln a in the power so the graph
    can draw it: `ⅇ^(0.5855…·x-1170.6…)` for a·e^(b·x) with a = 7.15ᴇ-509 (check 5 AG12)."""
    a, b = values["a"], float(values["b"])
    log_a = float(Decimal(a).ln())
    rate = math.log(b) if command == "abExponential Reg" else b
    return f"ⅇ^({_exact(rate)}·x+{_exact(log_a)})"


def _exact(value: float | Decimal) -> str:
    """A coefficient for a Graph Editor line to 15 significant figures: `-1221.5347`, and a
    small or large one with the exponent marker, bracketed so it splices into any template
    (`(4.18217176431ᴇ-41)·ⅇ^(…)`; rounding to decimal places made that 0)."""
    text = f"{value:.15g}"
    if "e" in text.lower():
        mantissa, _, exponent = text.lower().partition("e")
        mantissa = mantissa.rstrip("0").rstrip(".") if "." in mantissa else mantissa
        sign, mantissa = ("-", mantissa[1:]) if mantissa.startswith("-") else ("", mantissa)
        return f"{sign}({mantissa}ᴇ{int(exponent)})"
    return text


# ---- the dialogs ------------------------------------------------------------------------------


def list_choices(editor: StatEditor) -> tuple[tuple[str, str], ...]:
    """The lists in the columns, for XList, YList and Freq (a closed column has none)."""
    return tuple((name, name) for name in dict.fromkeys(editor.names) if name)


def calc_fields(editor: StatEditor, command: str) -> tuple[Field, ...]:
    """Set Calculation's fields (p. 134; How Do I pp. 137, 143-144): XList, then YList for two
    lists, Freq, and for a regression Copy Formula and Copy Residual. Linear Reg's formula is
    chosen on the results instead (check 5 AG3)."""
    lists = list_choices(editor)
    first = lists[0][0] if lists else LISTS[0]
    second = lists[1][0] if len(lists) > 1 else first
    found: list[Field] = []
    found.append(Field("xlist", "XList", first, choices=lists))
    if command != ONE_VARIABLE:
        found.append(Field("ylist", "YList", second, choices=lists))
    found.append(Field("freq", "Freq", FREQ_ONE, choices=((FREQ_ONE, FREQ_ONE), *lists)))
    if command in REGRESSIONS:
        lines = tuple((f"y{n}", f"y{n}") for n in range(1, 21))
        found.append(Field("copy", "Copy Formula", "Off", choices=(("Off", "Off"), *lines)))
        # On, then the lists; one that is in use is refused on OK. The device leaves those out,
        # and changes the choices as XList changes (check 7, BA3)
        kept = tuple((name, name) for name in LISTS)
        choices = (("Off", "Off"), ("On", "On"), *kept)
        found.append(Field("residual", "Copy Residual", "Off", choices=choices))
    return tuple(found)


def calculate(editor: StatEditor, command: str, values: dict[str, str]) -> Report:
    """OK on Set Calculation: the command worked out from the lists chosen. Raises ValueError
    with the device's kind of message when the data will not do."""
    xs = _column(editor, values["xlist"])
    frequency = values.get("freq", FREQ_ONE)
    weights = None if frequency == FREQ_ONE else _column(editor, frequency)
    if values.get("residual", "Off") in (values["xlist"], values.get("ylist"), frequency):
        raise ValueError("Copy Residual: choose a list the data are not in")
    if command == ONE_VARIABLE:
        report = one_variable(expanded(xs, weights))
    else:
        ys = _column(editor, values["ylist"])
        if len(xs) != len(ys):
            raise ValueError(DIMENSION)
        if weights is not None:
            places = expanded([Fraction(i) for i in range(len(xs))], weights)
            xs, ys = [xs[int(i)] for i in places], [ys[int(i)] for i in places]
        if command == TWO_VARIABLE:
            report = two_variable(xs, ys)
        else:
            report = regression(command, xs, ys, values.get("form", ""))
    editor.last = report
    return report


def residuals(
    editor: StatEditor, report: Report, values: dict[str, str]
) -> tuple[str, list[str]] | None:
    """Copy Residual: the list to keep them in, and each y less the fitted one (check 6 AW6);
    None with the box Off. On keeps them as `residual`, which no column shows (a guess)."""
    target = values.get("residual", "Off")
    if report.curve is None or target == "Off":
        return None
    xs, ys = (list(map(float, _column(editor, values[key]))) for key in ("xlist", "ylist"))
    # a fit is good to about 15 digits, so what is past the 12th of the greatest y is dropped
    places = 11 - math.floor(math.log10(max(map(abs, ys)) or 1))
    left = [round(y - report.curve(x), places) or 0.0 for x, y in zip(xs, ys, strict=True)]
    return RESIDUAL if target == "On" else target, [f"{Decimal(repr(v)):f}" for v in left]


def _column(editor: StatEditor, name: str) -> list[Fraction]:
    """A list's items as numbers; an item holding a name such as `x` is the emulator's
    Undefined Variable (check 5 AG7), anything else that is not a number Invalid data type."""
    items = editor.column_items(name)
    found = numbers(items)
    if found is None:
        names = (item for item in items if item != UNDEFINED and number(item) is None)
        if any(_LETTER.search(item) for item in names):
            raise ValueError(UNDEFINED_VARIABLE)
        raise ValueError("Invalid data type")
    return found


# ---- the menus --------------------------------------------------------------------------------

# The Stat Editor's menus in the device's order (Edit: a video, D2MhA_1dTtI 0:10; Calc: UG
# p. 237 and How Do I p. 137; Regression: How Do I p. 144; SetGraph: How Do I p. 146). An item
# with no action is greyed: not built yet.
EDIT_MENU = (
    Choice("Open List"),
    Choice("Close List", "close_list"),
    Choice("CSV", items=(Choice("Import"), Choice("Export"))),
    Choice("Jump", items=(Choice("Top", "jump_top"), Choice("Bottom", "jump_bottom"))),
    Choice("Sort", items=(Choice("Ascending", "sort_up"), Choice("Descending", "sort_down"))),
    Choice(
        "Delete",
        items=(
            Choice("Cell", "delete_cell"),
            Choice("Column", "delete_column"),
            Choice("List Variable", "delete_list"),
        ),
    ),
    Choice("Insert Cell", "insert_cell"),
    Choice("Cut", rule=True),
    Choice("Copy"),
    Choice("Paste"),
    Choice("Select All"),
    Choice("Clear All", "clear_all", rule=True),
)
CALC_MENU = (
    Choice(ONE_VARIABLE, "calc:" + ONE_VARIABLE),
    Choice(TWO_VARIABLE, "calc:" + TWO_VARIABLE),
    Choice("Regression", items=tuple(Choice(name, "calc:" + name) for name in REGRESSIONS)),
    Choice("Test", "infer:Test"),
    Choice("Interval", "infer:Interval"),
    Choice("Distribution", "dist:Distribution"),
    Choice("Inv. Distribution", "dist:Inv. Distribution"),
    Choice("DispStat", "disp_stat"),
)
SETGRAPH_MENU = (
    Choice("Setting...", "graph_setting"),
    *(Choice(f"StatGraph{n}", f"graph_toggle:{n}", rule=n == 1) for n in range(1, 10)),
    Choice("Graph Function", rule=True),
    Choice("Previous Reg", "previous_reg"),
)
DIAMOND_MENU = (Choice("Stat Window Auto"),)
MENUS = (("Edit", EDIT_MENU), ("Calc", CALC_MENU), ("SetGraph", SETGRAPH_MENU), ("◆", DIAMOND_MENU))


def sorted_items(items: Sequence[str], *, descending: bool = False) -> list[str] | None:
    """Edit ▸ Sort: the items in order of size; None when one is not a number."""
    values = numbers(items)
    if values is None:
        return None
    order = sorted(range(len(items)), key=lambda i: values[i], reverse=descending)
    return [items[i] for i in order]
