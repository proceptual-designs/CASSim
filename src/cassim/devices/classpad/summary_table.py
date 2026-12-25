"""Graph & Table's Summary Table (SDD-16 section 5; ClassPad check 6 AV14).

A function's variation table over the View Window: a column at each end, at each turning point
and each point of inflection, with x, f'(x), f''(x) and f(x); and between each pair a column with
the signs of f' and f'' and an arrow for f, which rises or falls and bends with the signs.

Ours, not seen on the emulator: a column with `Undefined` where the function has a gap (an
asymptote, or the end of its domain), and numbers to six characters, as in the number table (the
device cuts them to about four). Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass

from cassim.devices.classpad import gsolve
from cassim.devices.classpad.number_table import ROW_H, UNDEFINED, cell_text, full_text
from cassim.graph.sampling import Window
from cassim.graph.scene import Align, Fill, Label, Layer, Point, Scene, Segments, Shape, Stroke

type Function = Callable[[float], float]

TITLE = "Summary table"
ROWS = ("x", "f'(x)", "f''(x)", "f(x)")
_STEP = 3e-4  # the derivatives' step, as a share of the window's width
_ROUNDING = 1e-9  # a derivative this small beside the function's own size is 0
_CORNER = 1e-6  # and a second derivative this small does not make a corner
_STEEPER = 1.02  # f' this much larger at half the step has no limit
_SAME = 1e-6  # places closer than this share of the width are one
_HUGE = 1e6  # a value this large beside an asymptote is the asymptote's
_TURN, _BEND, _GAP = "turn", "bend", "gap"
_LABEL_W, _PLACE_W, _SIGN_W = 48.0, 62.0, 26.0  # px, at a scale of 1
_PAD = 4.0


@dataclass(frozen=True)
class Place:
    """A column at one x: the end of the window, a turning point, an inflection or a gap."""

    x: float
    slope: float | None
    bend: float | None
    value: float | None

    @property
    def cells(self) -> tuple[float | None, ...]:
        return self.x, self.slope, self.bend, self.value


@dataclass(frozen=True)
class Between:
    """A column between two places: the signs (1, 0 or -1) of f' and f'' there; None where the
    function has no value."""

    slope: int | None
    bend: int | None


@dataclass(frozen=True)
class Summary:
    """The table: `places` left to right, and what is `between` each two."""

    places: tuple[Place, ...]
    between: tuple[Between, ...]

    @property
    def columns(self) -> list[Place | Between]:
        """Every column in order, a place first and last."""
        found: list[Place | Between] = [self.places[0]]
        for middle, place in zip(self.between, self.places[1:], strict=True):
            found += [middle, place]
        return found


def summary(function: Function, window: Window) -> Summary:
    """The summary table of `function` from the window's x min to its x max."""
    low, high = window.x_min, window.x_max
    width = high - low
    kinds = {_TURN: ("max", "min"), _BEND: ("inflection",)}
    marks = [
        (found.x, kind)
        for kind, actions in kinds.items()
        for action in actions
        for found in gsolve.solve(action, function, window)
        if kind == _TURN or _bends_over(function, found.x, width)
    ]
    marks += [(x, _GAP) for x in _gaps(function, window)]
    places: list[tuple[float, set[str]]] = [(low, set())]
    for x, kind in sorted(marks):  # one column for a place found twice, or at an end
        if x - places[-1][0] < _SAME * width:
            places[-1][1].add(kind)
        else:
            places.append((x, {kind}))
    if high - places[-1][0] < _SAME * width and len(places) > 1:
        places[-1] = (high, places[-1][1])
    else:
        places.append((high, set()))
    xs = [x for x, _ in places]
    return Summary(
        tuple(_place(function, x, width, found) for x, found in places),
        tuple(_between(function, a, b, width) for a, b in itertools.pairwise(xs)),
    )


def _value(function: Function, x: float) -> float | None:
    try:
        y = float(function(x))
    except ArithmeticError, TypeError, ValueError:
        return None
    return y if math.isfinite(y) else None


def _gaps(function: Function, window: Window) -> list[float]:
    """Where the function goes to ±∞ (its reciprocal is 0) or starts or stops having a value."""

    def reciprocal(x: float) -> float:
        try:
            y = function(x)
        except ZeroDivisionError, OverflowError:
            return 0.0
        return 1 / y

    found = [
        pole.x
        for pole in gsolve.solve("root", reciprocal, window)
        if _value(function, pole.x) is None or abs(function(pole.x)) > _HUGE
    ]
    low, width = window.x_min, window.x_max - window.x_min
    xs = [low + width * at / gsolve.SAMPLES for at in range(gsolve.SAMPLES + 1)]
    known = [_value(function, x) is not None for x in xs]
    for at in range(gsolve.SAMPLES):
        if known[at] == known[at + 1]:
            continue
        a, b = xs[at], xs[at + 1]
        for _ in range(60):
            middle = (a + b) / 2
            if (_value(function, middle) is not None) == known[at]:
                a = middle
            else:
                b = middle
        found.append(a if known[at] else b)
    return found


def _bends_over(function: Function, x: float, width: float) -> bool:
    """Whether f'' has opposite signs either side: a straight line's is rounding only."""
    before, after = (_derivatives(function, x + side * width / 200, width)[1] for side in (-1, 1))
    return before is not None and after is not None and before * after < 0


def _derivatives(function: Function, x: float, width: float) -> tuple[float | None, float | None]:
    """f' and f'' at x, a rounding error as 0; None where there is none, as at a corner."""
    size = _size(function, x, width)
    near = width / 100
    wide = _five_points(function, x, _STEP * width)
    close = _five_points(function, x, _STEP * width / 2)
    if wide is None or close is None:
        return None, None
    (slope, bend), (nearer, again) = wide, close
    if abs(again) * near * near > _CORNER * size and abs(again) > 1.5 * abs(bend):
        return None, None  # f'' grows as the step shrinks: a corner, or a vertical tangent
    if abs(nearer) * near > _CORNER * size and abs(nearer) > _STEEPER * abs(slope):
        return None, None  # f' does: a vertical tangent where the graph bends over, as ∛x at 0
    return (
        0.0 if abs(slope) * near <= _ROUNDING * size else _figures(slope),
        0.0 if abs(bend) * near * near <= _ROUNDING * size else _figures(bend),
    )


def _five_points(function: Function, x: float, h: float) -> tuple[float, float] | None:
    """f' and f'' by the five-point rules with the step `h`."""
    ys = [value for k in (-2, -1, 0, 1, 2) if (value := _value(function, x + k * h)) is not None]
    if len(ys) < 5:  # noqa: PLR2004 (the five points)
        return None
    a, b, c, d, e = ys
    return (a - 8 * b + 8 * d - e) / (12 * h), (-a + 16 * b - 30 * c + 16 * d - e) / (12 * h * h)


def _size(function: Function, x: float, width: float) -> float:
    """The largest |f| at x and just beside it."""
    nearby = (_value(function, x + side * width / 100) for side in (-1, 0, 1))
    return max((abs(value) for value in nearby if value is not None), default=0.0)


def _figures(value: float) -> float:
    """A derivative to the figures it is good to: -1.99999999997 is -2."""
    return float(f"{value:.8g}")


def _place(function: Function, x: float, width: float, found: set[str]) -> Place:
    shown = 0.0 if abs(x) < _ROUNDING * width else float(f"{x:.10g}")
    value = _value(function, shown if _GAP in found else x)
    if value is None or (_GAP in found and abs(value) > _HUGE):
        return Place(shown, None, None, None)
    if abs(value) <= _ROUNDING * _size(function, x, width):
        value = 0.0
    value = float(f"{value:.12g}")
    slope, bend = (None, None) if _GAP in found else _derivatives(function, x, width)
    if slope is not None and _TURN in found:
        slope = 0.0
    if bend is not None and _BEND in found:
        bend = 0.0
    return Place(shown, slope, bend, value)


def _between(function: Function, a: float, b: float, width: float) -> Between:
    middle = (a + b) / 2
    if _value(function, middle) is None:
        return Between(None, None)
    slope, bend = _derivatives(function, middle, width)
    return Between(_sign(slope), _sign(bend))


def _sign(value: float | None) -> int | None:
    return None if value is None else (value > 0) - (value < 0)


# ---- in words, and drawn ----------------------------------------------------------------------


def described(column: Place | Between, row: int) -> str:
    """The foot: a cell's number in full, or in words what the graph does between two places."""
    if isinstance(column, Place):
        return full_text(column.cells[row])
    if column.slope is None:
        return UNDEFINED
    way = {1: "increasing", -1: "decreasing", 0: "constant"}[column.slope]
    if not column.bend:
        return f"f is {way}"
    return f"f is {way}, concave {'up' if column.bend > 0 else 'down'}"


def _bent(slope: int, bend: int) -> tuple[Point, ...]:
    """A quarter of an ellipse in a unit square, y down, that rises or falls and bends as f does
    (the device draws a right-angled hook)."""
    turns = [step * math.pi / 12 for step in range(7)]
    if slope == bend:  # flat, then steep
        across = [(math.sin(turn), 1 - math.cos(turn)) for turn in turns]
    else:  # steep, then flat
        across = [(1 - math.cos(turn), math.sin(turn)) for turn in turns]
    return tuple((0.05 + 0.9 * x, 0.5 - slope * (0.9 * y - 0.45)) for x, y in across)


# The arrows by the signs of f' and f'': the last point is the arrow's end
_ARROWS: dict[tuple[int, int], tuple[Point, ...]] = {
    **{(slope, bend): _bent(slope, bend) for slope in (1, -1) for bend in (1, -1)},
    (1, 0): ((0.1, 0.9), (0.9, 0.1)),
    (-1, 0): ((0.1, 0.1), (0.9, 0.9)),
    (0, 0): ((0.05, 0.5), (0.95, 0.5)),
}
_SIGNS = {1: "+", 0: "0", -1: "−"}
_COLOURS = {1: "curve2", 0: "ink", -1: "curve1"}  # rising red, falling blue


def _arrow(signs: tuple[int, int], x: float, y: float, size: float) -> Segments | None:
    line = _ARROWS.get(signs)
    if line is None:
        return None
    points = [(x + px * size, y + py * size) for px, py in line]
    (x0, y0), (x1, y1) = points[-2:]
    way = math.atan2(y1 - y0, x1 - x0)
    head = size * 0.35
    ends = [
        (x1 - head * math.cos(way + turn), y1 - head * math.sin(way + turn)) for turn in (0.6, -0.6)
    ]
    pairs = [*itertools.pairwise(points), *(((x1, y1), end) for end in ends)]
    return Segments(
        tuple(point for pair in pairs for point in pair), Stroke(_COLOURS[signs[0]], 1.5)
    )


@dataclass
class SummaryCursor:
    """The selected cell: a row, and a column (0 is the labels, then the table's); `left` is
    the first column shown after the labels."""

    row: int = 0
    column: int = 0
    left: int = 1

    def move(self, columns: int, *, down: int = 0, across: int = 0) -> None:
        self.row = max(0, min(len(ROWS) - 1, self.row + down))
        self.column = max(0, min(columns, self.column + across))

    def keep_in_view(self, table: Summary, width: float, scale: float) -> None:
        columns = table.columns
        self.left = max(1, min(self.left, len(columns)))
        if self.column <= 1:
            self.left = 1
        self.left = min(self.left, max(1, self.column))
        while self.left < self.column and _right(columns, self.left, self.column, scale) > width:
            self.left += 1


def _wide(column: Place | Between) -> float:
    return _PLACE_W if isinstance(column, Place) else _SIGN_W


def _right(columns: list[Place | Between], left: int, column: int, scale: float) -> float:
    """The right edge of a column when the first shown is `left`."""
    return (_LABEL_W + sum(_wide(c) for c in columns[left - 1 : column])) * scale


def cell_at(
    table: Summary, cursor: SummaryCursor, x: float, y: float, scale: float
) -> tuple[int, int] | None:
    """The row and column under a point."""
    row = int(y // (ROW_H * scale)) - 1
    if not 0 <= row < len(ROWS):
        return None
    if x < _LABEL_W * scale:
        return row, 0
    columns = table.columns
    for at in range(cursor.left, len(columns) + 1):
        if x < _right(columns, cursor.left, at, scale):
            return row, at
    return None


def summary_scene(  # noqa: PLR0913 (the table, its cursor and size, and the function)
    table: Summary,
    cursor: SummaryCursor,
    width: float,
    height: float,
    scale: float = 1.0,
    *,
    function: tuple[str, str] = ("", "ink"),
) -> Scene:
    """The function over the table, its rows, and at the foot the selected cell in full."""
    row_h, size = ROW_H * scale, 12 * scale
    cursor.keep_in_view(table, width, scale)
    columns = table.columns
    shapes: list[Shape] = [Label(_PAD, 2 * scale, function[0], size, function[1])]
    cells: list[Shape] = []
    marks: list[Shape] = []

    def mark(left: float, right: float) -> None:
        top = row_h * (cursor.row + 1)
        corners = ((left, top), (right, top), (right, top + row_h), (left, top + row_h))
        marks.append(Fill(corners, "cursor", 0.3))

    label_w = _LABEL_W * scale
    for at, text in enumerate(ROWS):
        cells.append(Label(_PAD, row_h * (at + 1) + 2 * scale, text, size, "ink"))
    if cursor.column == 0:
        mark(0, label_w)
    left = label_w
    for at in range(cursor.left, len(columns) + 1):
        column = columns[at - 1]
        right = left + _wide(column) * scale
        if right > width + 1:
            break
        if isinstance(column, Place):
            for row, value in enumerate(column.cells):
                top = row_h * (row + 1) + 2 * scale
                text = "Undef" if value is None else cell_text(value)
                cells.append(Label(right - _PAD, top, text, size, "ink", Align.RIGHT))
        else:
            cells.extend(_signs(column, left, scale))
        if at == cursor.column:
            mark(left, right)
        left = right
    foot = height - row_h
    lines = ((0.0, row_h), (width, row_h), (0.0, foot), (width, foot), (label_w, row_h),
             (label_w, row_h * (len(ROWS) + 1)))  # fmt: skip
    shapes.append(Segments(lines, Stroke("grid", 1)))
    if cursor.column:
        text = described(columns[cursor.column - 1], cursor.row)
        marks.append(Label(_PAD, foot + 2 * scale, text, size, "ink"))
    return Scene(
        width,
        height,
        (Layer("grid", tuple(shapes)), Layer("cursor", tuple(marks)), Layer("cells", tuple(cells))),
    )


def _signs(column: Between, left: float, scale: float) -> list[Shape]:
    """A column between two places: the two signs, and the arrow."""
    if column.slope is None:
        return []
    row_h, size, middle = ROW_H * scale, 12 * scale, left + _SIGN_W * scale / 2
    found: list[Shape] = []
    for row, sign in ((2, column.slope), (3, column.bend)):
        if sign is not None:
            label = Label(middle, row_h * row + 2 * scale, _SIGNS[sign], size, _COLOURS[sign],
                          Align.CENTRE)  # fmt: skip
            found.append(label)
    arrow = _arrow((column.slope, column.bend or 0), middle - size / 2, row_h * 4 + 3 * scale, size)
    return [*found, arrow] if arrow is not None else found
