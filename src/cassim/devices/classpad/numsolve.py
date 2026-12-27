"""The Numeric Solver application, NumSolve on the menu (UG ch. 9): one equation, a value for
each of its letters, and the one chosen worked out from the others.

As the emulator does it (check 6 AY3): EXE after `V=π·r²·h` lists V, r and h in the equation's
order, each with a button that chooses it and a box for its value; Lower and Upper start at
∓9ᴇ999 and the convergence range at 1ᴇ-10. Execute works out the chosen letter near the value
in its box and between the bounds, shows it with `Left-Right` (how far the equation is from
true) and puts it in the box with 15 figures. An expression with no `=` is taken as equal to 0.

Guesses (row BE1): the first letter is chosen at the start, a letter starts at Main's value for
it or 0, and the values stay here: Main's variables are not changed. Nothing here imports Flet
or SymPy.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from cassim.devices.classpad import dynamic

LOWER, UPPER = "-9ᴇ999", "9ᴇ999"
DIGITS, LEAST_DIGITS, MOST_DIGITS = 10, 1, 13  # the convergence range, 1ᴇ-10 (UG p. 172)
MOST_LETTERS = 7  # besides x: the engine's limit for one formula
TITLE = "Numeric Solver"
# CASSim's words
NO_EQUATION = "Type an equation with at least one letter first, such as y=x^2-2."
TOO_MANY = f"NumSolve takes at most {MOST_LETTERS} letters besides x."
ONE_EQUALS = "Type one equation, with at most one = sign."
NO_ANSWER = "No solution found. Try another starting value, or change Lower and Upper."
BAD_BOUNDS = "Lower must be less than Upper."

type Residual = Callable[[float], float]


@dataclass
class Solver:
    """The window: the equation stored with EXE, its letters' values as typed, the letter
    chosen, and the bounds."""

    equation: str = ""
    names: list[str] = field(default_factory=list)
    values: dict[str, str] = field(default_factory=dict)
    chosen: str = ""
    lower: str = LOWER
    upper: str = UPPER
    digits: int = DIGITS

    def store(self, equation: str, known: dict[str, str]) -> None:
        """EXE on the equation: its letters listed. One listed before keeps its value; a new
        one starts at Main's value for it (`known`), or empty
        (check 7, BE1). Raises ValueError with a message."""
        names = letters(equation)
        self.equation, self.names = equation, names
        for name in names:
            self.values.setdefault(name, known.get(name, ""))
        if self.chosen not in names:
            self.chosen = names[0]

    def to_dict(self) -> dict[str, object]:
        if not self.equation:
            return {}
        return {
            "equation": self.equation,
            "values": {name: self.values.get(name, "") for name in self.names},
            "chosen": self.chosen,
            "lower": self.lower,
            "upper": self.upper,
            "digits": self.digits,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Solver:
        """A document's window; anything that will not do is left as at the start."""
        found = cls()
        if not isinstance(raw, dict) or not isinstance(raw.get("equation"), str):
            return found
        values = raw.get("values")
        known = values if isinstance(values, dict) else {}
        try:
            found.store(raw["equation"], {str(k): str(v) for k, v in known.items()})
        except ValueError:
            return cls()
        if raw.get("chosen") in found.names:
            found.chosen = str(raw["chosen"])
        for name in ("lower", "upper"):
            if isinstance(raw.get(name), str):
                setattr(found, name, raw[name])
        digits = raw.get("digits")
        if isinstance(digits, int) and LEAST_DIGITS <= digits <= MOST_DIGITS:
            found.digits = digits
        return found


def letters(equation: str) -> list[str]:
    """The equation's letters in its order. Raises ValueError with a message for one that will
    not do."""
    found = dynamic.letters(residual(equation), every=True)
    if not found:
        raise ValueError(NO_EQUATION)
    if len([name for name in found if name != "x"]) > MOST_LETTERS:
        raise ValueError(TOO_MANY)
    return found


def residual(equation: str) -> str:
    """Left - Right as one expression (Right is 0 with no `=`)."""
    left, *rest = equation.split("=")
    if len(rest) > 1:
        raise ValueError(ONE_EQUALS)
    if not left.strip() or (rest and not rest[0].strip()):
        raise ValueError(NO_EQUATION)
    return f"({left})-({rest[0]})" if rest else f"({left})"


def bound(value: float | None, text: str) -> float | None:
    """Lower or Upper: `9ᴇ999` is past a float's largest, so no bound at all."""
    if value is not None:
        return value
    mantissa, mark, power = text.replace("−", "-").strip().partition("ᴇ")
    try:
        if mark and float(mantissa) and int(power) > 300:  # noqa: PLR2004 (a float's range)
            return math.copysign(math.inf, float(mantissa))
    except ValueError:
        return None
    return None


# ---- working it out ---------------------------------------------------------------------------

_STEPS = 100
_LEAST = 1e-100  # smaller than any answer: the steps are closing on 0
_SCAN = tuple(
    10 ** (k / 8) for k in range(-32, 97)
)  # how far from the start is looked: 1e-4 to 1e12

_SIZES = range(-320, 321)  # and the sizes looked at, in eighths of a power: 1e-40 to 1e40


def solve(f: Residual, start: float, low: float, high: float, digits: int = DIGITS) -> float:
    """A zero of `f` near `start`, between `low` and `high`: Newton's method, and where that
    fails the nearest change of sign. Raises ValueError where neither finds one."""
    if not low < high:
        raise ValueError(BAD_BOUNDS)
    start = min(max(start, low), high)

    def safe(x: float) -> float:  # nan where f has no real value
        try:
            return float(f(x))
        except ArithmeticError, TypeError, ValueError:
            return math.nan

    bounds = (low, high)
    found = _newton(safe, start, bounds, digits, least=0.0)
    if found is None:
        found = _newton(safe, start, bounds, digits)
    if found is None:
        found = _nearest_change(safe, start, bounds)
    if found is None:
        found = _change_by_size(safe, start, bounds)
    if found is None:
        raise ValueError(NO_ANSWER)
    return found + 0.0


def _slope(f: Residual, x: float, least: float) -> float:
    h = 1e-6 * (max(least, abs(x)) or 1.0)
    return (f(x + h) - f(x - h)) / (2 * h)


def _newton(
    f: Residual, x: float, bounds: tuple[float, float], digits: int, *, least: float = 1.0
) -> float | None:
    """Newton's method from `x`. An answer is right to `digits` figures, or to that many places
    when it is smaller than `least`: 0 finds one as small as 1ᴇ-10, but not one at 0 exactly."""
    low, high = bounds
    value = f(x)
    for _ in range(_STEPS):
        if value == 0:
            return x
        if 0 < abs(x) < _LEAST:
            break
        slope = _slope(f, x, least)
        if not (math.isfinite(value) and math.isfinite(slope)) or slope == 0:
            return None
        step = value / slope
        new = min(max(x - step, low), high)
        after = f(new)
        for _ in range(30):  # a step that makes it worse, or leaves the domain, is halved
            if abs(after) <= abs(value):
                break
            step /= 2
            new = min(max(x - step, low), high)
            after = f(new)
        else:
            return x if _is_zero(f, x, least) else None
        moved, x, value = abs(new - x), new, after
        if moved <= 10.0**-digits * max(least, abs(x)):
            return x if _is_zero(f, x, least) else None
    # still closing on 0, which no number of steps reaches
    at_zero = abs(x) < 1e-9 and low <= 0 <= high and f(0.0) == 0  # noqa: PLR2004
    return 0.0 if at_zero else None


def _is_zero(f: Residual, x: float, least: float = 1.0) -> bool:
    """Whether `x` is where the steps settled on a zero, not on a turning point or an edge."""
    size = max(abs(x), 1e-3 * least) or 1e-3
    around = max((abs(v) for v in (f(x - size / 10), f(x + size / 10)) if v == v), default=1.0)  # noqa: PLR0124 (not NaN)
    return abs(f(x)) <= 1e-9 * around


def _nearest_change(f: Residual, start: float, bounds: tuple[float, float]) -> float | None:
    """The change of sign nearest `start`, a positive step first."""
    low, high = bounds
    before = {1: (start, f(start)), -1: (start, f(start))}
    for distance in _SCAN:
        for way in (1, -1):
            x = min(max(start + way * distance, low), high)
            last, value = before[way]
            here = f(x)
            before[way] = (x, here)
            if here == 0:
                return x
            if value * here < 0:
                root = _bisect(f, last, x)
                if _is_zero(f, root):  # not a jump from -∞ to ∞
                    return root
    return None


def _change_by_size(f: Residual, start: float, bounds: tuple[float, float]) -> float | None:
    """The change of sign nearest `start` in size, for an answer far larger or smaller than it
    (a wavelength, a planet's distance): the start's own sign first."""
    low, high = bounds
    signs = (-1, 1) if start < 0 else (1, -1)
    middle = math.log10(abs(start)) if start else 0.0
    for sign in signs:
        places = [x for power in _SIZES if low <= (x := sign * 10.0 ** (power / 8)) <= high]
        values = [f(x) for x in places]
        changes = [at for at in range(len(places) - 1) if values[at] * values[at + 1] <= 0]
        changes.sort(key=lambda at: abs(math.log10(abs(places[at])) - middle))
        for at in changes:
            root = _bisect(f, places[at], places[at + 1])
            if _is_zero(f, root, 0.0):
                return root
    return None


def _bisect(f: Residual, a: float, b: float) -> float:
    positive = f(a) > 0
    for _ in range(200):
        middle = (a + b) / 2
        if (f(middle) > 0) == positive:
            a = middle
        else:
            b = middle
    return min((a, b), key=lambda x: abs(f(x)))
