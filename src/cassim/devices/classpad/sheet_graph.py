"""The Spreadsheet's Graph window and its Calc statistics (UG ch. 13, 13-2 and 13-3).

A graph is drawn from the selected range: each column a series (Column Series, the default) or
each row (Row Series). Line plots each series against 1, 2, 3…; Column and Bar draw them as
clustered or stacked columns or bars (stacked, the first series is lowest, and 100% makes
each place's total 100: check 6 AX5); Pie uses the first series;
Scatter takes the first series as x and
each other as y (one series alone against 1, 2, 3…); Histogram uses the first series and Box
Whisker draws a box for each (pp. 232-234). Scatter, Line, Histogram and Box Whisker are
Statistics' own graphs (`statgraph`); Column, Bar and Pie are drawn here.

Calc's One-Variable takes the first column (and the second as frequencies), Two-Variable and
the regressions the first two (and the third as frequencies), the data formats (a) to (d) of
p. 237; the results are Statistics' (`statistics`).

Every graph but Pie writes one number on each axis (ClassPad check 5 AM1: `4` on x and `5`
on y for 1…4 and 2…8). Guesses [TBC]: the colours; which number that is (a 1, 2 or 5 step
near half the axis's positive part, and its last multiple); a cell that is not a number left
out of a series; negative values stacked down from the axis.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import accumulate

from cassim.devices.classpad import statgraph as graphs
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.spreadsheet import Key, Spreadsheet, column_name
from cassim.devices.classpad.statgraph import Plot
from cassim.graph.sampling import Viewport, Window, automatic_tick_step
from cassim.graph.scene import Align, Box, Fill, Label, Layer, Scene, Shape, Stroke

LINE, COLUMN, BAR, PIE, SCATTER, HISTOGRAM, BOX = (
    "Line",
    "Column",
    "Bar",
    "Pie",
    "Scatter",
    "Histogram",
    "Box Whisker",
)
KINDS = (LINE, COLUMN, BAR, PIE, SCATTER, HISTOGRAM, BOX)
CLUSTERED, STACKED, PERCENT = "Clustered", "Stacked", "100% Stacked"
INCORRECT_ARGUMENT = "Incorrect Argument"  # Calc on a range with text (check 5 AM6)
_COLOURS = 5


def colour(index: int) -> str:
    return f"curve{index % _COLOURS + 1}"


@dataclass(frozen=True)
class Series:
    """A series: its name (`A` or `3`) and its numbers, a cell that is not one left out.
    `cells` keeps each cell's place (None where it is not a number), so Scatter can pair x and
    y cell by cell; empty means `values` are the cells."""

    name: str
    values: tuple[float, ...]
    cells: tuple[float | None, ...] = field(default=(), compare=False)

    def places(self) -> tuple[float | None, ...]:
        return self.cells or self.values


def series(sheet: Spreadsheet, start: Key, end: Key, *, by_row: bool = False) -> list[Series]:
    """The selected range's series, a column (or a row) each."""
    found = []
    if by_row:
        lines = [[(c, r) for c in range(start[0], end[0] + 1)] for r in range(start[1], end[1] + 1)]
        names = [str(r + 1) for r in range(start[1], end[1] + 1)]
    else:
        lines = [[(c, r) for r in range(start[1], end[1] + 1)] for c in range(start[0], end[0] + 1)]
        names = [column_name(c) for c in range(start[0], end[0] + 1)]
    for name, keys in zip(names, lines, strict=True):
        cells = tuple(_number(sheet, key) for key in keys)
        values = tuple(v for v in cells if v is not None)
        found.append(Series(name, values, cells))
    return found


def _pairs(x: Series, y: Series) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """x's and y's numbers cell by cell, a place where either is not a number left out."""
    places = zip(x.places(), y.places(), strict=False)  # test-built series may differ
    kept = [(a, b) for a, b in places if a is not None and b is not None]
    return tuple(a for a, _ in kept), tuple(b for _, b in kept)


def _number(sheet: Spreadsheet, key: Key) -> float | None:
    """A cell's number, if it has one that can be drawn (`200!` is past a float's range)."""
    cell = sheet.cells.get(key)
    value = None if cell is None or cell.value is None else stats.number(cell.value)
    try:
        return None if value is None else float(value)
    except OverflowError:
        return None


@dataclass
class Chart:
    """A Column, Bar or Pie chart of `data`."""

    kind: str
    data: list[Series]
    form: str = CLUSTERED
    window: Window | None = None
    scales: Scales = field(default_factory=Scales)

    def scene(self, width: float, height: float, *, label_size: float = 12.0) -> Scene:
        if self.kind == PIE:
            return Scene(width, height, (Layer("curves", tuple(self._pie(width, height))),))
        count = max((len(s.places()) for s in self.data), default=0)
        blocks = self._blocks()
        values = [v for _, _, _, bottom, top in blocks for v in (bottom, top)]
        low, high = min([0.0, *values]), max([0.0, *values])
        pad = (high - low) * 0.1 or 1.0
        span = (0.4, count + 0.6)
        if self.kind == COLUMN:
            window = Window(span[0], span[1], low - (pad if low < 0 else 0), high + pad)
            self.scales = Scales(1.0, automatic_tick_step(window.y_min, window.y_max))
        else:
            window = Window(low - (pad if low < 0 else 0), high + pad, span[0], span[1])
            self.scales = Scales(automatic_tick_step(window.x_min, window.x_max), 1.0)
        self.window = window
        viewport = Viewport(window, width, height)
        shapes: list[Shape] = []
        for index, left, right, bottom, top in blocks:
            corners = (
                ((left, bottom), (right, top))
                if self.kind == COLUMN
                else ((bottom, left), (top, right))
            )
            (x0, y0), (x1, y1) = (window.to_screen(x, y, width, height) for x, y in corners)
            box = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
            shapes.append(Fill(box, colour(index), 0.7))
            left_x, top_y = min(x0, x1), min(y0, y1)
            outline = Box(left_x, top_y, abs(x1 - x0), abs(y1 - y0), Stroke(colour(index), 1))
            shapes.append(outline)
        layers = (
            axes(viewport, self.scales, label_size=label_size),
            Layer("curves", tuple(shapes)),
            axis_numbers(viewport, label_size),
        )
        return Scene(width, height, layers)

    def _blocks(self) -> list[tuple[int, float, float, float, float]]:
        """Each column or bar: its series, its sides, and the values it goes from and to."""
        groups = max(1, len(self.data))
        if self.form == CLUSTERED:
            return [
                (n, at + 0.6 + 0.8 * n / groups, at + 0.6 + 0.8 * (n + 1) / groups, 0.0, value)
                for n, item in enumerate(self.data)
                for at, value in enumerate(item.values)
            ]
        return [
            (n, at + 0.6, at + 1.4, bottom, top)
            for n, line in enumerate(stacked(self.data, percent=self.form == PERCENT))
            for at, (bottom, top) in enumerate(line)
            if top != bottom
        ]

    def _pie(self, width: float, height: float) -> list[Shape]:
        """The first series's share of its total, a slice each from the top, clockwise."""
        values = [v for v in (self.data[0].values if self.data else ()) if v > 0]
        total = sum(values)
        if not total:
            return []
        cx, cy, radius = width / 2, height / 2, min(width, height) * 0.42
        shapes: list[Shape] = []
        angle = -math.pi / 2
        for index, value in enumerate(values):
            sweep = 2 * math.pi * value / total
            steps = max(2, int(sweep / 0.1))
            points = [(cx, cy)] + [
                (cx + radius * math.cos(angle + sweep * k / steps),
                 cy + radius * math.sin(angle + sweep * k / steps))
                for k in range(steps + 1)
            ]  # fmt: skip
            shapes.append(Fill(tuple(points), colour(index), 0.8))
            angle += sweep
        return shapes


def stacked(data: Sequence[Series], *, percent: bool) -> list[list[tuple[float, float]]]:
    """For each series, where its part of the pile at each place begins and ends: those above
    the axis go up from it and those below go down. A place with no number adds nothing.
    With `percent` the sizes at a place add up to 100."""
    rows = _rows(data, percent=percent)
    count = len(rows[0]) if rows else 0
    up, down = [0.0] * count, [0.0] * count
    found: list[list[tuple[float, float]]] = []
    for row in rows:
        line: list[tuple[float, float]] = []
        for at, value in enumerate(row):
            pile = down if value < 0 else up
            line.append((pile[at], pile[at] + value))
            pile[at] += value
        found.append(line)
    return found


def running(data: Sequence[Series], *, percent: bool) -> list[tuple[float, ...]]:
    """For each series, the total at each place of it and those before: a Stacked line. A
    negative number takes from the total, where a stacked column has it below the axis. With
    `percent` each is out of the whole total, so the last is 100 throughout, and one before a
    negative number may be more (check 7, BB8)."""
    totals = [list(accumulate(place)) for place in zip(*_rows(data, percent=False), strict=True)]
    if percent:
        totals = [[100 * each / (place[-1] or 1.0) for each in place] for place in totals]
    return list(zip(*totals, strict=True))


def _rows(data: Sequence[Series], *, percent: bool) -> list[list[float]]:
    """Each series' numbers, 0 for a place with none; with `percent`, out of the sizes at each
    place, which add up to 100."""
    count = max((len(item.places()) for item in data), default=0)
    rows = [[*(v or 0.0 for v in s.places()), *[0.0] * (count - len(s.places()))] for s in data]
    if percent:
        sizes = [sum(abs(row[at]) for row in rows) or 1.0 for at in range(count)]
        rows = [[100 * v / sizes[at] for at, v in enumerate(row)] for row in rows]
    return rows


def axis_numbers(viewport: Viewport, size: float, *, up: bool = True) -> Layer:
    """One number on each axis, as the Spreadsheet's graphs have (check 5 AM1), under the x
    axis and left of the y axis (at the window's edge when the axis is outside it); only the
    x axis's without `up` (Box Whisker). Layer `numbers`."""
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    origin_x = min(max(origin_x, size * 2), width)
    origin_y = min(max(origin_y, 0.0), height - size * 1.2)
    shapes: list[Shape] = []
    # Box Whisker of 1…8 writes 8, so its steps are half as long (check 6 AP30) [TBC]
    x = _last_mark(window.x_min, window.x_max, parts=2 if up else 4)
    if x is not None:
        left = window.to_screen(x, 0, width, height)[0]
        shapes.append(Label(left, origin_y + 3, _mark(x), size * 0.8, "axis", Align.CENTRE))
    y = _last_mark(window.y_min, window.y_max) if up else None
    if y is not None:
        top = window.to_screen(0, y, width, height)[1]
        label = Label(origin_x - 4, top - size * 0.5, _mark(y), size * 0.8, "axis", Align.RIGHT)
        shapes.append(label)
    return Layer("numbers", tuple(shapes))


def _last_mark(low: float, high: float, parts: int = 2) -> float | None:
    """The number an axis shows [TBC]: a step of 1, 2 or 5 (times a power of ten) nearest one
    of the `parts` of the axis's positive part, and its last multiple in the window (`5` for
    y up to 8.6, `4` for x from 0.7 to 4.3, as the device shows them)."""
    part = (high - max(low, 0.0)) / parts
    if not math.isfinite(part) or part <= 0:
        return None
    power = 10.0 ** math.floor(math.log10(part))
    step = min((k * power for k in (1, 2, 5, 10)), key=lambda step: abs(step - part))
    mark = math.floor(high / step + 1e-9) * step
    return mark if mark > 0 and mark >= low else None


def _mark(value: float) -> str:
    return f"{value:.10g}".replace("-", "−")


def numbered(
    drawn: Plot | Chart, width: float, height: float, *, label_size: float = 12.0
) -> Scene:
    """The Graph window's scene: the graph and, but for Pie, one number on each axis (on the
    x axis only for Box Whisker, which has no y scale)."""
    scene = drawn.scene(width, height, label_size=label_size)
    if isinstance(drawn, Plot) and drawn.window is not None:
        viewport = Viewport(drawn.window, width, height)
        boxes = all(item.graph.kind == graphs.MED_BOX for item in drawn.drawn)
        scene = scene.replace(axis_numbers(viewport, label_size, up=not boxes))
    return scene


def plot(kind: str, data: Sequence[Series], form: str = CLUSTERED) -> Plot | Chart:
    """What Graph ▸ `kind` draws for `data`. Raises ValueError (`Too few data`) when there is
    nothing to draw."""
    data = [s for s in data if s.values]
    if not data:
        raise ValueError("Too few data")
    if kind in (COLUMN, BAR, PIE):
        return Chart(kind, data, form)
    if kind == LINE and form != CLUSTERED:  # each line is the total so far
        totals = running(data, percent=form == PERCENT)
        data = [Series(item.name, line) for item, line in zip(data, totals, strict=True)]
    if kind == HISTOGRAM:
        first = data[0].values
        histogram = graphs.StatGraph(draw=True, kind=graphs.HISTOGRAM)
        drawn = graphs.Drawn(1, histogram, first)
        return graphs.Plot([drawn], {1: graphs.default_interval(list(first))})
    if kind == BOX:
        box = graphs.StatGraph(draw=True, kind=graphs.MED_BOX)
        return graphs.Plot([graphs.Drawn(n + 1, box, s.values) for n, s in enumerate(data)])
    if kind == SCATTER and len(data) > 1:
        drawn = []
        for n, item in enumerate(data[1:]):
            graph = graphs.StatGraph(draw=True, kind=graphs.SCATTER)
            drawn.append(graphs.Drawn(n + 1, graph, *_pairs(data[0], item)))
        return graphs.Plot(drawn)
    kind_of = graphs.XY_LINE if kind == LINE else graphs.SCATTER
    drawn = [
        graphs.Drawn(
            n + 1,
            graphs.StatGraph(draw=True, kind=kind_of),
            tuple(float(k + 1) for k in range(len(s.values))),
            s.values,
        )
        for n, s in enumerate(data)
    ]
    return graphs.Plot(drawn)


def numbers_in(sheet: Spreadsheet, column: int, top: int, bottom: int) -> list[Fraction] | None:
    """A column's numbers for a test's list, its empty cells left out; None for one with text."""
    found: list[Fraction] = []
    for row in range(top, bottom + 1):
        if not sheet.cell((column, row)).entry.strip():
            continue
        value = _number(sheet, (column, row))
        if value is None:
            return None
        found.append(Fraction(value))
    return found


# ---- Calc ------------------------------------------------------------------------------------


def columns_of(sheet: Spreadsheet, start: Key, end: Key) -> list[list[Fraction]]:
    """The range's columns as exact numbers, read row by row so the columns stay paired: a row
    with a blank cell is left out whole. Raises ValueError (`Incorrect Argument`, as the device
    words it: ClassPad check 5 AM6) for a cell that is not a number."""

    def blank(key: Key) -> bool:
        cell = sheet.cells.get(key)
        return cell is None or not cell.entry.strip()

    columns = range(start[0], end[0] + 1)
    found: list[list[Fraction]] = [[] for _ in columns]
    for row in range(start[1], end[1] + 1):
        keys = [(column, row) for column in columns]
        if any(blank(key) for key in keys):
            continue
        for values, key in zip(found, keys, strict=True):
            value = _number(sheet, key)
            if value is None:
                raise ValueError(INCORRECT_ARGUMENT)
            values.append(Fraction(value))
    return found


def calculate(command: str, data: list[list[Fraction]], form: str = "") -> stats.Report:
    """One-Variable, Two-Variable or a regression on the range's columns (p. 237); `form` is
    Linear Reg's, shared with the Statistics application (ClassPad check 5 AG3)."""
    if command == stats.ONE_VARIABLE:
        if not data or len(data) > 2:  # noqa: PLR2004
            raise ValueError("Invalid data")
        return stats.one_variable(stats.expanded(data[0], data[1] if len(data) == 2 else None))  # noqa: PLR2004
    if not 2 <= len(data) <= 3:  # noqa: PLR2004
        raise ValueError("Invalid data")
    xs, ys = data[0], data[1]
    if len(data) == 3:  # noqa: PLR2004
        xs, ys = _paired(xs, ys, data[2])
    if command == stats.TWO_VARIABLE:
        return stats.two_variable(xs, ys)
    return stats.regression(command, xs, ys, form)


def _paired(
    xs: list[Fraction], ys: list[Fraction], frequencies: list[Fraction]
) -> tuple[list[Fraction], list[Fraction]]:
    if not len(xs) == len(ys) == len(frequencies):
        raise ValueError("Dimension mismatch")
    pairs = stats.expanded([Fraction(k) for k in range(len(xs))], frequencies)
    return [xs[int(k)] for k in pairs], [ys[int(k)] for k in pairs]
