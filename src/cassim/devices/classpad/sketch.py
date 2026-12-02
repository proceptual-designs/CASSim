"""Analysis ▸ Sketch: points, lines, tangents and normals drawn over the graphs (SDD-16 section 5;
the user's guide, "Using the Sketch Menu").

A sketch is kept in the graph's coordinates and drawn on its own layer. Cls clears them, and so
does anything that draws the graph again (a new window, a graph changed) [TBC: check 2, row I21].

Our readings, to check on the emulator [TBC]: the menu's order is the guide's; Tangent and Normal
ask for x and show the line's equation as `y=m·x+c`, in Normal 1; Vertical and Horizontal ask
for the value; Plot and Line take taps on the graph (a point, then the two ends).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from cassim.devices.classpad.gsolve import number
from cassim.graph.sampling import Window
from cassim.graph.scene import Layer, Segments, Shape, Stroke

type Function = Callable[[float], float]

# The Sketch menu, in the guide's order; "" marks an item not built (greyed).
MENU: tuple[tuple[str, str], ...] = (
    ("Cls", "cls"),
    ("Plot", "plot"),
    ("Line", "line"),
    ("Text", ""),
    ("Tangent", "tangent"),
    ("Normal", "normal"),
    ("Inverse", "inverse"),
    ("Circle", ""),
    ("Vertical", "vertical"),
    ("Horizontal", "horizontal"),
)
LABELS = dict((action, label) for label, action in MENU if action)
NEEDS = {"tangent": "x", "normal": "x", "vertical": "x", "horizontal": "y"}  # a typed value
TAPS = {"plot": 1, "line": 2}  # the taps on the graph each takes

_STEP = 1e-4  # the derivative's step, times (1 + |x|)
_MARK = 3.0  # a plotted point's half-size in pixels


@dataclass(frozen=True, slots=True)
class Mark:
    """One thing sketched: a point, a segment, or a line across the window (a slope, or x=c)."""

    kind: str  # "point", "segment", "line" (y = slope·x + intercept), "vertical" (x = at), or
    # "curve" (`points`, in the graph's coordinates; a None breaks it)
    x: float = 0.0
    y: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    slope: float = 0.0
    at: float = 0.0
    points: tuple[tuple[float, float] | None, ...] = ()


def inverse(function: Function, window: Window, steps: int = 320) -> Mark:
    """Inverse: x = f(y), y across the window, drawn over the graph (the guide's example
    overlays x = y² − y − 2 on y = x² − x − 2). The sketches go when the window changes, so
    the curve is sampled once, for this window."""
    span = window.x_max - window.x_min
    low, high = window.x_min - span, window.x_max + span  # past these the curve breaks
    points: list[tuple[float, float] | None] = []
    last: float | None = None
    for index in range(steps + 1):
        y = window.y_min + index * (window.y_max - window.y_min) / steps
        try:
            x = float(function(y))
        except ArithmeticError, IndexError, TypeError, ValueError:
            x = math.nan
        if not low <= x <= high:  # undefined, or far out of sight (1/y near 0)
            points.append(None)
            last = None
            continue
        if last is not None and abs(x - last) > span:  # a jump across the window (tan)
            points.append(None)
        points.append((x, y))
        last = x
    return Mark("curve", points=tuple(points))


def slope(function: Function, x: float) -> float | None:
    """f'(x) by a five-point difference; None where f is not a finite real number near x."""
    h = _STEP * (1 + abs(x))
    try:
        values = [float(function(x + k * h)) for k in (-2, -1, 1, 2)]
    except ArithmeticError, IndexError, TypeError, ValueError:
        return None
    if not all(math.isfinite(v) for v in values):
        return None
    m = (values[0] - 8 * values[1] + 8 * values[2] - values[3]) / (12 * h)
    return m if math.isfinite(m) else None


def tangent(function: Function, x: float, *, normal: bool = False) -> tuple[Mark, str] | None:
    """The tangent (or normal) at x, and its equation; None where f has no slope at x."""
    try:
        y = float(function(x))
    except ArithmeticError, IndexError, TypeError, ValueError:
        return None
    m = slope(function, x)
    if m is None or not math.isfinite(y):
        return None
    m = _tidy(m)
    if normal:
        if m == 0:
            return Mark("vertical", at=x), f"x={number(x)}"
        m = -1 / m
    c = _tidy(y - m * x)
    return Mark("line", slope=m, at=c), equation(m, c)


def equation(m: float, c: float) -> str:
    """`y=m·x+c` in Normal 1, with a zero part left out."""
    if m == 0:
        return f"y={number(c)}"
    text = f"y={number(m)}·x"
    if c:
        text += f"+{number(c)}" if c > 0 else f"-{number(-c)}"
    return text


def through(x1: float, y1: float, x2: float, y2: float) -> str:
    """The equation of the line through two points (Line's message)."""
    if x1 == x2:
        return f"x={number(x1)}"
    m = _tidy((y2 - y1) / (x2 - x1))
    return equation(m, _tidy(y1 - m * x1))


def _tidy(value: float) -> float:
    """A slope or intercept a hair from a round number is that number (a difference's noise)."""
    nearest = round(value, 8)
    return nearest if abs(value - nearest) < 1e-9 * (1 + abs(value)) else value


def layer(marks: list[Mark], window: Window, width: float, height: float) -> Layer:
    """The sketches in screen pixels, clipped to the window by the canvas."""
    if width <= 0 or height <= 0:
        return Layer("sketch")
    sx = width / (window.x_max - window.x_min)
    sy = height / (window.y_max - window.y_min)

    def px(x: float, y: float) -> tuple[float, float]:
        return (x - window.x_min) * sx, (window.y_max - y) * sy

    points: list[tuple[float, float]] = []
    for mark in marks:
        if mark.kind == "point":
            x, y = px(mark.x, mark.y)
            points += [(x - _MARK, y), (x + _MARK, y), (x, y - _MARK), (x, y + _MARK)]
        elif mark.kind == "segment":
            points += [px(mark.x, mark.y), px(mark.x2, mark.y2)]
        elif mark.kind == "vertical":
            points += [px(mark.at, window.y_min), px(mark.at, window.y_max)]
        elif mark.kind == "curve":
            for a, b in zip(mark.points, mark.points[1:], strict=False):
                if a is not None and b is not None:
                    points += [px(*a), px(*b)]
        elif mark.kind == "line":
            left, right = window.x_min, window.x_max
            points += [
                px(left, mark.slope * left + mark.at),
                px(right, mark.slope * right + mark.at),
            ]
    pairs = [points[i : i + 2] for i in range(0, len(points), 2)]
    kept = [p for pair in pairs if all(math.isfinite(v) for q in pair for v in q) for p in pair]
    shapes: tuple[Shape, ...] = (Segments(tuple(kept), Stroke("ink", 1.0)),) if kept else ()
    return Layer("sketch", shapes)
