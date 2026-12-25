"""Analysis ▸ Sketch: points, lines, tangents and normals drawn over the graphs (SDD-16 section 5;
the user's guide, "Using the Sketch Menu").

A sketch is kept in the graph's coordinates and drawn on its own layer, in the sketch ink
(green, as on the device). Cls clears them. From the emulator (check 2, rows I15, I21, I22 and
follow-up 4): nothing in the menu is greyed; Tangent and Normal start with a pointer at the
window's middle and a live line, a typed number moves the pointer (Enter Value), and EXE fixes the
line and shows its equation, `y=x-3` (no `1·`), in the bar under the graph; Line draws the
segment between two taps; Plot's tap leaves a tiny dot at once and ends Plot, and a typed number
asks for x and y; Inverse draws x=f(y) at once with its equation in the bar. Tangents, normals,
points and the inverse stay through a zoom, a pan or a new View Window; a Line segment goes.

Our readings [TBC]: Vertical and Horizontal ask for the value; Circle takes two taps (the centre,
then a point on it) and Text a tap then the text; with a slope other than ±1 the equation is
`y=2·x-3`.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass

from cassim.devices.classpad.gsolve import number
from cassim.graph.sampling import Window
from cassim.graph.scene import Align, Fill, Label, Layer, Segments, Shape, Stroke

type Function = Callable[[float], float]

# The Sketch menu, in the device's order (check 2, row I15); "" would mark one not built.
MENU: tuple[tuple[str, str], ...] = (
    ("Cls", "cls"),
    ("Plot", "plot"),
    ("Line", "line"),
    ("Text", "text"),
    ("Tangent", "tangent"),
    ("Normal", "normal"),
    ("Inverse", "inverse"),
    ("Circle", "circle"),
    ("Vertical", "vertical"),
    ("Horizontal", "horizontal"),
)
LABELS = {action: label for label, action in MENU}
LABELS["distance"] = "Distance"  # G-Solve's, which waits for two taps as Line does
NEEDS = {"vertical": "x", "horizontal": "y"}  # a value asked for at once
POINTER = frozenset({"tangent", "normal"})  # a pointer and a live line, fixed by EXE
TAPS = {
    "plot": 1,
    "line": 2,
    "circle": 2,
    "text": 1,
    "distance": 2,
}  # the taps on the graph each takes
KEPT_THROUGH_A_NEW_WINDOW = frozenset(
    {"point", "line", "vertical", "curve", "circle", "text", "fixed"}
)

_STEP = 1e-4  # the derivative's step, times (1 + |x|)
_DOT = 1.0  # a plotted point's half-size in pixels: a tiny dot (follow-up 4)
_ROUND = 48  # sides of a sketched circle


@dataclass(frozen=True, slots=True)
class Mark:
    """One thing sketched: a point, a segment, or a line across the window (a slope, or x=c)."""

    kind: str  # "point", "segment", "line" (y = slope·x + intercept), "vertical" (x = at),
    # "curve" (`points`, in the graph's coordinates; a None breaks it; `name` the graph it is
    # the inverse of), "circle" (centre x, y through x2, y2), "text" (`text` at x, y) or
    # "cross" (an end of G-Solve's Distance), or
    # "fixed" (a point Trace's EXE leaves: a red dot with its `text`, `(0.1,0.01)`, above)
    x: float = 0.0
    y: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    slope: float = 0.0
    at: float = 0.0
    points: tuple[tuple[float, float] | None, ...] = ()
    name: str = ""
    text: str = ""


def inverse(function: Function, window: Window, steps: int = 320, name: str = "") -> Mark:
    """Inverse: x = f(y), y across the window, drawn over the graph (the guide's example
    overlays x = y² − y − 2 on y = x² − x − 2), sampled for this window: a new window samples
    it again (`name` says from which graph)."""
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
    return Mark("curve", points=tuple(points), name=name)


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
    """`y=m·x+c`, with a zero part left out and no `1·` (`y=x-3`, `y=-x-1`; row I21)."""
    if m == 0:
        return f"y={number(c)}"
    slope = {1.0: "", -1.0: "-"}.get(m, f"{number(m)}·")
    text = f"y={slope}x"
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


def kept_through(marks: list[Mark], function_of: Callable[[str], Function | None],
                 window: Window) -> list[Mark]:  # fmt: skip
    """The sketches after a zoom, a pan or a new View Window: a Line segment goes, an inverse
    is sampled again for the new window, the rest stay (row I21)."""
    kept: list[Mark] = []
    for mark in marks:
        if mark.kind not in KEPT_THROUGH_A_NEW_WINDOW:
            continue
        function = function_of(mark.name) if mark.kind == "curve" and mark.name else None
        kept.append(inverse(function, window, name=mark.name) if function else mark)
    return kept


def _pointed(mark: Mark, x: float, y: float) -> tuple[Shape, ...]:
    """A point an answer left at (x, y) on the screen: a Distance end's cross, or Trace's
    fixed dot with its coordinates above."""
    if mark.kind == "cross":
        arms = ((x - 4, y - 4), (x + 4, y + 4), (x - 4, y + 4), (x + 4, y - 4))
        return (Segments(arms, Stroke("pointer", 2.0)),)
    dot = 2 * _DOT
    square = ((x - dot, y - dot), (x + dot, y - dot), (x + dot, y + dot), (x - dot, y + dot))
    words = Label(x, y - 16, mark.text, size=11, colour="ink", align=Align.CENTRE)
    return Fill(square, "fixed", 1.0), words


def layer(marks: list[Mark], window: Window, width: float, height: float) -> Layer:
    """The sketches in screen pixels, clipped to the window by the canvas."""
    if width <= 0 or height <= 0:
        return Layer("sketch")
    sx = width / (window.x_max - window.x_min)
    sy = height / (window.y_max - window.y_min)

    def px(x: float, y: float) -> tuple[float, float]:
        return (x - window.x_min) * sx, (window.y_max - y) * sy

    points: list[tuple[float, float]] = []
    extra: list[Shape] = []
    for mark in marks:
        if mark.kind == "point":
            x, y = px(mark.x, mark.y)
            square = ((x - _DOT, y - _DOT), (x + _DOT, y - _DOT), (x + _DOT, y + _DOT),
                      (x - _DOT, y + _DOT))  # fmt: skip
            extra.append(Fill(square, "sketch", 1.0))
        elif mark.kind == "text":
            extra.append(Label(*px(mark.x, mark.y), mark.text, size=12, colour="sketch"))
        elif mark.kind in {"fixed", "cross"}:
            extra.extend(_pointed(mark, *px(mark.x, mark.y)))
        elif mark.kind == "circle":
            (cx, cy), (ex, ey) = px(mark.x, mark.y), px(mark.x2, mark.y2)
            r = math.hypot(ex - cx, ey - cy)
            turns = [2 * math.pi * k / _ROUND for k in range(_ROUND + 1)]
            ring = [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in turns]
            points += [p for a, b in itertools.pairwise(ring) for p in (a, b)]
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
    shapes: tuple[Shape, ...] = (Segments(tuple(kept), Stroke("sketch", 1.0)),) if kept else ()
    return Layer("sketch", (*shapes, *extra))
