"""The Spreadsheet's Graph window and its Calc statistics (UG ch. 13, 13-2 and 13-3).

A graph is drawn from the selected range: each column a series (Column Series, the default) or
each row (Row Series). Line plots each series against 1, 2, 3…; Column and Bar draw them as
clustered columns or bars; Pie uses the first series; Scatter takes the first series as x and
each other as y (one series alone against 1, 2, 3…); Histogram uses the first series and Box
Whisker draws a box for each (pp. 232-234). Scatter, Line, Histogram and Box Whisker are
Statistics' own graphs (`statgraph`); Column, Bar and Pie are drawn here.

Calc's One-Variable takes the first column (and the second as frequencies), Two-Variable and
the regressions the first two (and the third as frequencies), the data formats (a) to (d) of
p. 237; the results are Statistics' (`statistics`).

Guesses [TBC, emulator rows AM]: the colours and the axes of Column, Bar and Pie; a cell that
is not a number left out of a series; the stacked forms not built.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from cassim.devices.classpad import statgraph as graphs
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.spreadsheet import Key, Spreadsheet, cells_in, column_name
from cassim.devices.classpad.statgraph import Plot
from cassim.graph.sampling import Viewport, Window, automatic_tick_step
from cassim.graph.scene import Box, Fill, Layer, Scene, Shape, Stroke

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
CLUSTERED = "Clustered"
_COLOURS = 5


def colour(index: int) -> str:
    return f"curve{index % _COLOURS + 1}"


@dataclass(frozen=True)
class Series:
    """A series: its name (`A` or `3`) and its numbers, a cell that is not one left out."""

    name: str
    values: tuple[float, ...]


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
        values = []
        for key in keys:
            value = _number(sheet, key)
            if value is not None:
                values.append(float(value))
        found.append(Series(name, tuple(values)))
    return found


def _number(sheet: Spreadsheet, key: Key) -> Fraction | float | None:
    cell = sheet.cells.get(key)
    if cell is None or cell.value is None:
        return None
    return stats.number(cell.value)


@dataclass
class Chart:
    """A Column, Bar or Pie chart of `data`."""

    kind: str
    data: list[Series]
    window: Window | None = None
    scales: Scales = field(default_factory=Scales)

    def scene(self, width: float, height: float, *, label_size: float = 12.0) -> Scene:
        if self.kind == PIE:
            return Scene(width, height, (Layer("curves", tuple(self._pie(width, height))),))
        count = max((len(s.values) for s in self.data), default=0)
        values = [v for s in self.data for v in s.values]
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
        groups = max(1, len(self.data))
        for index, item in enumerate(self.data):
            for at, value in enumerate(item.values):
                left = at + 1 - 0.4 + 0.8 * index / groups
                right = left + 0.8 / groups
                corners = (
                    ((left, 0.0), (right, value))
                    if self.kind == COLUMN
                    else ((0.0, left), (value, right))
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
        )
        return Scene(width, height, layers)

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


def plot(kind: str, data: Sequence[Series]) -> Plot | Chart:
    """What Graph ▸ `kind` draws for `data`. Raises ValueError (`Too few data`) when there is
    nothing to draw."""
    data = [s for s in data if s.values]
    if not data:
        raise ValueError("Too few data")
    if kind in (COLUMN, BAR, PIE):
        return Chart(kind, data)
    if kind == HISTOGRAM:
        first = data[0].values
        histogram = graphs.StatGraph(draw=True, kind=graphs.HISTOGRAM)
        drawn = graphs.Drawn(1, histogram, first)
        return graphs.Plot([drawn], {1: graphs.default_interval(list(first))})
    if kind == BOX:
        box = graphs.StatGraph(draw=True, kind=graphs.MED_BOX)
        return graphs.Plot([graphs.Drawn(n + 1, box, s.values) for n, s in enumerate(data)])
    if kind == SCATTER and len(data) > 1:
        xs = data[0].values
        drawn = []
        for n, item in enumerate(data[1:]):
            size = min(len(xs), len(item.values))
            graph = graphs.StatGraph(draw=True, kind=graphs.SCATTER)
            drawn.append(graphs.Drawn(n + 1, graph, xs[:size], item.values[:size]))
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


# ---- Calc ------------------------------------------------------------------------------------


def columns_of(sheet: Spreadsheet, start: Key, end: Key) -> list[list[Fraction]]:
    """The range's columns as exact numbers. Raises ValueError for a cell that is not one."""
    found = []
    for column in range(start[0], end[0] + 1):
        values = []
        for key in cells_in((column, start[1]), (column, end[1])):
            cell = sheet.cells.get(key)
            if cell is None or not cell.entry.strip():
                continue
            value = _number(sheet, key)
            if value is None:
                raise ValueError("Invalid data type")
            values.append(Fraction(value))
        found.append(values)
    return found


def calculate(command: str, data: list[list[Fraction]]) -> stats.Report:
    """One-Variable, Two-Variable or a regression on the range's columns (p. 237)."""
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
    return stats.regression(command, xs, ys)


def _paired(
    xs: list[Fraction], ys: list[Fraction], frequencies: list[Fraction]
) -> tuple[list[Fraction], list[Fraction]]:
    if not len(xs) == len(ys) == len(frequencies):
        raise ValueError("Dimension mismatch")
    pairs = stats.expanded([Fraction(k) for k in range(len(xs))], frequencies)
    return [xs[int(k)] for k in pairs], [ys[int(k)] for k in pairs]
