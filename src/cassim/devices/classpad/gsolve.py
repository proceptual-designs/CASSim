"""The ClassPad's G-Solve and Trace on the graph (SDD-16 section 5; slice 8f).

G-Solve works across the View Window, not between bounds the user picks as the Nspire's Analyze
Graph does: Root, Max, Min, Inflection, Intersection and x-Cal find every answer from left to
right, the first is shown, and ▶ and ◀ step to the next and the one before (user's guide,
Graph & Table chapter; emulator check 2, rows I2-I7). y-Intercept and y-Cal have one answer;
fMax and fMin ask nothing: they find the greatest or least value across the window's x range,
and are labelled Max and Min (row I5). ∫dx is the integral between two x values chosen with the
pointer or typed; ∫dx Root and ∫dx Intersection choose among the roots or intersections, and
give the area too; π∫f(x)²dx is a volume of revolution (check 6, AV6 and AV7).
The answers come from `cassim.graph.analysis`, each found near a sign change
or a turning point seen by sampling the window.

The readout under the graph is `xc=… yc=…` with eight significant digits, seven for a negative
number (`xc=-1.732051`, `xc=1.7320508`; row I2), and ∫dx's is `Lower=… Upper=…` then `∫dx=…`.
Trace starts at the window's middle and moves two dots a press (0.1 in the default window; row
I9). Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from cassim.devices.classpad.dialect.numbers import decimal_text
from cassim.graph.analysis import (
    derivative,
    find_inflection,
    find_maximum,
    find_minimum,
    find_zero,
    integral,
)
from cassim.graph.sampling import Window

type Function = Callable[[float], float]

SAMPLES = 600  # points across the window to see where the answers are
_ZERO = 1e-9  # |f| this small at a touching root counts as zero
_SAME = 1e-7  # answers closer than this share of the window's width are one answer
_SHOW_AS_ZERO = 1e-10  # a coordinate this small is written 0 (a root's y, rounding noise)
_EXACT = 1e-13  # roots are found to this share of their size: ten digits show exactly

# The G-Solve items: (action, label, needs) where needs is "" (nothing), "two" (a second
# graph), "x" (an x value), "y" (a y value) or "range" (a lower and an upper x).
ITEMS: tuple[tuple[str, str, str], ...] = (
    ("root", "Root", ""),
    ("max", "Max", ""),
    ("min", "Min", ""),
    ("fmax", "fMax", ""),
    ("fmin", "fMin", ""),
    ("y_intercept", "y-Intercept", ""),
    ("intersection", "Intersection", "two"),
    ("y_cal", "y-Cal", "x"),
    ("x_cal", "x-Cal", "y"),
    ("inflection", "Inflection", ""),
    ("integral", "∫dx", "range"),
    ("integral_root", "∫dx Root", "range"),
    ("integral_meet", "∫dx Intersection", "two"),
    ("distance", "Distance", "taps"),
    ("volume", "π∫f(x)²dx", "range"),
)
INTEGRALS = frozenset({"integral", "integral_root", "integral_meet", "volume"})  # Lower, Upper
BETWEEN = {"integral_root": "root", "integral_meet": "intersection"}  # its bounds are these
MEETS = frozenset({"intersection", "integral_meet"})  # the items for two graphs
NEEDS = {action: needs for action, _, needs in ITEMS}
LABELS = {action: label for action, label, _ in ITEMS}

# What shows at the right above the readout, where it is not the menu's label (row I5)
SHOWN = {"fmax": "Max", "fmin": "Min"}
# The G-Solve menu in the emulator's order (check 2, row I1): x-Cal/y-Cal and Integral are
# submenus. An item is (action, label), with "" for one not built (greyed); a submenu is (label,
# its items). Intersection is greyed while fewer than two graphs are drawn.
type MenuItem = tuple[str, str] | tuple[str, tuple[tuple[str, str], ...]]
MENU: tuple[MenuItem, ...] = (
    ("x-Cal/y-Cal", (("x_cal", "x-Cal"), ("y_cal", "y-Cal"))),
    ("root", "Root"),
    ("min", "Min"),
    ("max", "Max"),
    ("fmin", "fMin"),
    ("fmax", "fMax"),
    ("y_intercept", "y-Intercept"),
    ("intersection", "Intersection"),
    (
        "Integral",
        (("integral", "∫dx"), ("integral_root", "∫dx Root"), ("integral_meet", "∫dx Intersection")),
    ),
    ("inflection", "Inflection"),
    ("distance", "Distance"),
    ("volume", "π∫f(x)²dx"),
)
# The device's words on its dialogs and prompts (check 2, rows I4, I5, I6 and I9): short
# functional labels, kept in the device's case
ENTER_VALUE = "Enter Value"  # the dialog a typed number opens
X_VALUE, Y_VALUE = "x-value", "y-value"
LOWER, UPPER = "Lower", "Upper"  # ∫dx's prompts and fields
ERROR_TITLE, NOT_FOUND = "ERROR!", "Not Found"  # no root, no y-intercept, …
READOUT_DIGITS = 8  # significant digits in `xc=` and `yc=`; one fewer for a negative number
INTEGRAL_DIGITS = 9  # these integrals show one more (`∫dx=-11.682133`, `53.6165146`; AV6)
TRACE_DOTS = 2  # Trace's step: two of the window's dots a press (row I9)


@dataclass(frozen=True)
class Found:
    """One answer: the point marked on the graph, and for ∫dx the integral and its bounds."""

    x: float
    y: float
    value: float | None = None  # ∫dx, or π∫f(x)²dx
    area: float | None = None  # ∫dx Root and ∫dx Intersection: the area shaded
    lower: float | None = None  # ∫dx, fMax, fMin: the bounds given
    upper: float | None = None
    text: str = ""  # its readout when it is not `xc=… yc=…` (a polar or parametric line)


def solve(
    action: str,
    function: Function,
    window: Window,
    *,
    other: Function | None = None,
    given: tuple[float, ...] = (),
) -> list[Found]:
    """Every answer to a G-Solve item for `function`, left to right; empty if there is none.
    `other` is the second graph for Intersection; `given` the x, the y, or the two bounds."""
    low, high = window.x_min, window.x_max
    finders: dict[str, Callable[[], list[Found]]] = {
        "root": lambda: _roots(function, low, high),
        "max": lambda: _turning(function, low, high, maximum=True),
        "min": lambda: _turning(function, low, high, maximum=False),
        "inflection": lambda: _inflections(function, low, high),
        "y_intercept": lambda: _at(function, 0.0) if low <= 0 <= high else [],
        "y_cal": lambda: _at(function, given[0]),
        "x_cal": lambda: _roots(lambda x: function(x) - given[0], low, high, shift=given[0]),
        "intersection": lambda: _intersections(function, other, low, high),
        "fmax": lambda: _extreme(function, low, high, maximum=True),
        "fmin": lambda: _extreme(function, low, high, maximum=False),
        "integral": lambda: _integral(function, *_ordered(given)),
        "integral_root": lambda: _region(function, None, *_ordered(given)),
        "integral_meet": lambda: _region(function, other, *_ordered(given)),
        "volume": lambda: _volume(function, *_ordered(given)),
    }
    if action not in finders:
        msg = f"unknown G-Solve item {action!r}"
        raise ValueError(msg)
    try:
        return finders[action]()
    except ArithmeticError, ValueError, TypeError, IndexError:
        return []


def trace_step(window: Window, dots_across: float) -> float:
    """Trace's step in x: two of the window's `dots_across` dots (0.1 in the default window)."""
    return TRACE_DOTS * (window.x_max - window.x_min) / max(dots_across, 1.0)


def trace_point(function: Function, x: float) -> Found | None:
    """The traced point at `x`, or None where the graph is not defined."""
    found = _at(function, x)
    return found[0] if found else None


def readout(action: str, found: Found) -> str:
    """The line under the graph for an answer: `xc=… yc=…`; for ∫dx two lines, the bounds and
    then `∫dx=…` (row I5)."""
    if action in INTEGRALS and found.value is not None:
        bounds = f"Lower={number(found.lower or 0.0)}   Upper={number(found.upper or 0.0)}"
        if action == "integral":
            return f"{bounds}\n∫dx={number(found.value)}"
        value = number(found.value, INTEGRAL_DIGITS)
        if action == "volume":
            return f"{bounds}\nπ∫f(x)²dx={value}"
        area = number(found.area or 0.0, INTEGRAL_DIGITS)
        return f"{bounds}\n∫dx={value}   Area={area}"
    return found.text or f"xc={number(found.x)}   yc={number(found.y)}"


def point_label(found: Found) -> str:
    """The coordinates beside the cross: `(-1,2)` (rows I3 and I6)."""
    return f"({number(found.x)},{number(found.y)})"


def number(value: float, most: int = READOUT_DIGITS) -> str:
    """A coordinate as the readout writes it: eight significant digits, seven for a negative
    number (the sign takes a place), in Normal 1's form: `ᴇ` below 10⁻² and from 10¹⁰ [TBC:
    the emulator showed digits only between 0.1 and 1000]."""
    if abs(value) < _SHOW_AS_ZERO:
        return "0"
    digits = most - (value < 0)
    text = decimal_text(Decimal(repr(abs(value))), f"float{digits}")
    return f"-{text}" if value < 0 else text


# ---- finding the answers ------------------------------------------------------------------------


def _samples(function: Function, low: float, high: float) -> list[tuple[float, float | None]]:
    """(x, f(x)) across [low, high]; None where f is not a finite real number there."""
    points: list[tuple[float, float | None]] = []
    for i in range(SAMPLES + 1):
        x = low + (high - low) * i / SAMPLES
        points.append((x, _value(function, x)))
    return points


def _value(function: Function, x: float) -> float | None:
    try:
        y = float(function(x))
    except ArithmeticError, ValueError, TypeError:
        return None
    return y if math.isfinite(y) else None


def _at(function: Function, x: float) -> list[Found]:
    y = _value(function, x)
    return [] if y is None else [Found(x, y)]


def _distinct(found: list[Found], width: float) -> list[Found]:
    """Left to right, with answers found twice (at a sample, from both sides) kept once."""
    kept: list[Found] = []
    for item in sorted(found, key=lambda f: f.x):
        if not kept or item.x - kept[-1].x > _SAME * width:
            kept.append(item)
    return kept


def _roots(function: Function, low: float, high: float, *, shift: float = 0.0) -> list[Found]:
    """Where `function` is zero: each sign change refined, and each touch of the axis (a
    sampled minimum of |f| that is zero, as x² at 0). `shift` is added back to y (x-Cal)."""
    points = _samples(function, low, high)
    found: list[Found] = []
    for (x0, y0), (x1, y1) in itertools.pairwise(points):
        if y0 is None or y1 is None:
            continue
        if y0 == 0:
            found.append(Found(x0, shift))
        elif (y0 < 0) != (y1 < 0) and y1 != 0:
            try:  # a pole changes sign too: find_zero refuses it, and the bracket is skipped
                x = find_zero(function, x0, x1, tolerance=_EXACT * max(1.0, abs(x0), abs(x1)))
            except ArithmeticError, ValueError:
                continue
            at = _value(function, x)
            if at is not None and abs(at) <= max(abs(y0), abs(y1)):
                found.append(Found(x, shift))
    found.extend(Found(x, shift) for x in _touches(function, points))
    if points[-1][1] == 0:
        found.append(Found(high, shift))
    return _distinct(found, high - low)


def _touches(function: Function, points: list[tuple[float, float | None]]) -> list[float]:
    """Zeros where the graph touches the axis without crossing it."""
    touches: list[float] = []
    for (x0, y0), (_, y1), (x2, y2) in zip(points, points[1:], points[2:], strict=False):
        if y0 is None or y1 is None or y2 is None:
            continue
        if abs(y1) <= abs(y0) and abs(y1) <= abs(y2) and (y0 > 0) == (y2 > 0):
            try:
                x, smallest = find_minimum(lambda t: abs(function(t)), x0, x2)
            except ArithmeticError, ValueError:
                continue
            if smallest <= _ZERO:
                touches.append(x)
    return touches


def _turning(function: Function, low: float, high: float, *, maximum: bool) -> list[Found]:
    """Each local maximum (or minimum) inside the window: a sample higher (lower) than both
    its neighbours, refined between them."""
    points = _samples(function, low, high)
    find = find_maximum if maximum else find_minimum
    found: list[Found] = []
    for (x0, y0), (_, y1), (x2, y2) in zip(points, points[1:], points[2:], strict=False):
        if y0 is None or y1 is None or y2 is None:
            continue
        higher = y1 > y0 and y1 >= y2 if maximum else y1 < y0 and y1 <= y2
        if not higher:
            continue
        try:
            x, y = find(function, x0, x2)
        except ArithmeticError, ValueError:
            continue
        polished = _polished(function, x, x0, x2)
        if polished is None:
            continue  # the slope does not change sign there: a pole, not a turning point
        x = polished
        at = _value(function, x)
        y = y if at is None else at
        # Beside a pole the search runs into it: what it finds is not above (below) the
        # samples either side, as a real turning point is (1/(x²-1) at x=±1).
        if (y >= max(y0, y2)) if maximum else (y <= min(y0, y2)):
            found.append(Found(x, y))
    return _distinct(found, high - low)


def _polished(function: Function, x: float, x0: float, x2: float) -> float | None:
    """A turning point found by golden section made good to ten digits: the zero of the slope
    near it, or else between the samples either side (on a steep curve such as 100 - x²,
    golden section can miss by more than the near bracket). None if the slope does not change
    sign there."""
    near = max(1e-6 * (x2 - x0), 1e-9 * max(1.0, abs(x)))
    for left, right in ((max(x0, x - near), min(x2, x + near)), (x0, x2)):
        try:
            return find_zero(
                lambda t: derivative(function, t),
                left,
                right,
                tolerance=_EXACT * max(1.0, abs(x)),
            )
        except ArithmeticError, ValueError:
            continue
    return None


def _inflections(function: Function, low: float, high: float) -> list[Found]:
    """Where the second difference of the samples changes sign, refined."""
    points = _samples(function, low, high)
    found: list[Found] = []
    bends: list[tuple[float, float, float]] = []  # x, the second difference, |y| there
    for (_, y0), (x1, y1), (_, y2) in zip(points, points[1:], points[2:], strict=False):
        if y0 is not None and y1 is not None and y2 is not None:
            bends.append((x1, y0 - 2 * y1 + y2, max(abs(y0), abs(y1), abs(y2))))
    brackets = [
        (x0, x1, max(s0, s1))
        for (x0, b0, s0), (x1, b1, s1) in itertools.pairwise(bends)
        if b0 != 0 and b1 != 0 and (b0 < 0) != (b1 < 0)
    ]
    # A bend exactly zero at a sample (x³ at 0 in a window the same both sides of 0): the
    # bracket is its neighbours.
    brackets += [
        (x0, x2, max(s0, s2))
        for (x0, b0, s0), (_, b1, _), (x2, b2, s2) in zip(bends, bends[1:], bends[2:], strict=False)
        if b1 == 0 and b0 != 0 and b2 != 0 and (b0 < 0) != (b2 < 0)
    ]
    for left, right, size in brackets:
        try:
            x, y = find_inflection(function, left, right)
        except ArithmeticError, ValueError:
            continue
        if abs(y) <= 2 * max(size, 1.0):  # not a pole's jump (tan x at π/2)
            found.append(Found(x, y))
    return _distinct(found, high - low)


def _intersections(
    function: Function, other: Function | None, low: float, high: float
) -> list[Found]:
    if other is None:
        return []
    gap = _roots(lambda x: function(x) - other(x), low, high)
    return [Found(f.x, y) for f in gap if (y := _value(function, f.x)) is not None]


def _ordered(given: tuple[float, ...]) -> tuple[float, float]:
    lower, upper = given[0], given[1]
    return (lower, upper) if lower <= upper else (upper, lower)


def _extreme(function: Function, lower: float, upper: float, *, maximum: bool) -> list[Found]:
    """fMax and fMin: the greatest (least) value between the bounds, an end included."""
    if lower == upper:
        return _at(function, lower)
    inside = _turning(function, lower, upper, maximum=maximum)
    ends = [f for x in (lower, upper) for f in _at(function, x)]
    candidates = inside + ends
    if not candidates:
        return []
    pick = max if maximum else min
    best = pick(candidates, key=lambda f: f.y)
    return [Found(best.x, best.y, lower=lower, upper=upper)]


def _integral(function: Function, lower: float, upper: float) -> list[Found]:
    value = integral(function, lower, upper)
    y = _value(function, upper)
    return [Found(upper, 0.0 if y is None else y, value=value, lower=lower, upper=upper)]


def _region(function: Function, other: Function | None, lower: float, upper: float) -> list[Found]:
    """∫dx Root and ∫dx Intersection: the integral of f, or of f - g, between two of its zeros,
    and the area between the curves, each part between zeros counted as positive."""

    def gap(x: float) -> float:
        return function(x) - (0.0 if other is None else other(x))

    middle = (
        [f.x for f in _roots(gap, lower, upper) if lower < f.x < upper] if lower < upper else []
    )
    parts = [integral(gap, a, b) for a, b in itertools.pairwise([lower, *middle, upper])]
    y = _value(function, upper)
    area = math.fsum(abs(part) for part in parts)
    at = 0.0 if y is None else y
    return [Found(upper, at, value=math.fsum(parts), area=area, lower=lower, upper=upper)]


def _volume(function: Function, lower: float, upper: float) -> list[Found]:
    """π∫f(x)²dx: the volume when the graph turns about the x-axis."""
    value = math.pi * integral(lambda x: function(x) ** 2, lower, upper)
    y = _value(function, upper)
    return [Found(upper, 0.0 if y is None else y, value=value, lower=lower, upper=upper)]
