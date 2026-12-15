"""Relations in x and y drawn by marching squares, and regions filled column by column.

A relation `left = right` (or `<`, `≤`, `>`, `≥`) is drawn from g(x, y) = left - right sampled
on a grid of screen cells: its curve is where g changes sign (spike D, decision 0031), and an
inequality's region is where g has the right sign, found down each column of cells. Pure
Python, no Flet: the device pages put the shapes in their scenes.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from cassim.graph.sampling import Viewport
from cassim.graph.scene import Fill, Segments, Stroke

Relation = Callable[[float, float], float]
Span = tuple[float, float]  # a stretch of a screen column, top to bottom
CELL = 4.0  # pixels a cell, as spike D found fast enough in the browser
ROUGH_CELL = 8.0  # while a gesture is going
SHADE = 0.3  # a region's opacity: overlaps blend (emulator-graphs2 D15)
_JUMP = 0.5  # a crossing whose middle value is this far from 0, as a share of its ends: a jump


def _value(relation: Relation, x: float, y: float) -> float:
    try:
        value = float(relation(x, y))
    except ArithmeticError, ValueError, TypeError:
        return math.nan
    return value if math.isfinite(value) else math.nan


def _grid(
    relation: Relation, viewport: Viewport, cell: float
) -> tuple[list[float], list[float], list[list[float]]]:
    """The cell corners' screen positions across and down, and g at each, row by row."""
    window, width, height = viewport.window, viewport.width, viewport.height
    columns = max(2, math.ceil(width / cell))
    rows = max(2, math.ceil(height / cell))
    sxs = [width * n / columns for n in range(columns + 1)]
    sys_ = [height * n / rows for n in range(rows + 1)]
    xs = [window.x_min + (window.x_max - window.x_min) * sx / width for sx in sxs]
    ys = [window.y_max - (window.y_max - window.y_min) * sy / height for sy in sys_]
    return sxs, sys_, [[_value(relation, x, y) for x in xs] for y in ys]


def _to_graph(viewport: Viewport, sx: float, sy: float) -> tuple[float, float]:
    window = viewport.window
    x = window.x_min + (window.x_max - window.x_min) * sx / viewport.width
    y = window.y_max - (window.y_max - window.y_min) * sy / viewport.height
    return x, y


def curve(
    relation: Relation, viewport: Viewport, stroke: Stroke, *, cell: float = CELL
) -> tuple[Segments, ...]:
    """Where g = 0: a segment across each cell the sign changes in, its ends interpolated on
    the cell's edges. A crossing at a jump (`y=tan(x)` at an asymptote) is dropped: g in the
    middle of the edge is far from 0 there."""
    sxs, sys_, values = _grid(relation, viewport, cell)
    points: list[tuple[float, float]] = []

    def crossing(
        a: tuple[float, float, float], b: tuple[float, float, float]
    ) -> tuple[float, float] | None:
        (ax, ay, av), (bx, by, bv) = a, b
        if math.isnan(av) or math.isnan(bv) or (av > 0) == (bv > 0):
            return None
        share = av / (av - bv)
        sx, sy = ax + (bx - ax) * share, ay + (by - ay) * share
        middle = _value(relation, *_to_graph(viewport, sx, sy))
        if math.isnan(middle) or abs(middle) > _JUMP * max(abs(av), abs(bv)):
            return None
        return sx, sy

    for row in range(len(sys_) - 1):
        for column in range(len(sxs) - 1):
            corners = (
                (sxs[column], sys_[row], values[row][column]),
                (sxs[column + 1], sys_[row], values[row][column + 1]),
                (sxs[column + 1], sys_[row + 1], values[row + 1][column + 1]),
                (sxs[column], sys_[row + 1], values[row + 1][column]),
            )
            found = [
                point
                for point in (crossing(corners[n], corners[(n + 1) % 4]) for n in range(4))
                if point is not None
            ]
            if len(found) == 2:  # noqa: PLR2004 (one curve through the cell)
                points.extend(found)
            elif len(found) == 4:  # noqa: PLR2004 (a saddle: two pieces)
                points.extend((found[0], found[1], found[2], found[3]))
    return (Segments(tuple(points), stroke),) if points else ()


def region(
    relation: Relation,
    viewport: Viewport,
    holds: Callable[[float], bool],
    colour: str,
    *,
    cell: float = CELL,
) -> list[Fill]:
    """Where `holds(g)`: down each column of cells, the stretches whose corners hold, with
    their ends moved to where g crosses 0, joined across the columns into filled regions."""
    sxs, sys_, values = _grid(relation, viewport, cell)
    found: list[tuple[float, list[Span]]] = []
    for column, sx in enumerate(sxs):
        spans: list[Span] = []
        start: float | None = None
        for row, sy in enumerate(sys_):
            value = values[row][column]
            inside = not math.isnan(value) and holds(value)
            if inside and start is None:
                start = sy if row == 0 else _edge(sys_[row - 1], sy, values[row - 1][column], value)
            elif not inside and start is not None:
                spans.append((start, _edge(sys_[row - 1], sy, values[row - 1][column], value)))
                start = None
        if start is not None:
            spans.append((start, sys_[-1]))
        found.append((sx, spans))
    return traced_fills(found, colour, SHADE)


def _edge(top: float, bottom: float, above: float, below: float) -> float:
    """Where g crosses 0 between two rows; the lower row's place if it cannot be said."""
    if math.isnan(above) or math.isnan(below) or above == below:
        return bottom
    share = above / (above - below)
    return top + (bottom - top) * min(max(share, 0.0), 1.0)


def traced_fills(
    found: list[tuple[float, list[Span]]], colour: str, opacity: float = 0.3
) -> list[Fill]:
    """Join each column's stretches to the next column's into regions while their number stays
    the same and each overlaps the one before; a change starts new regions."""
    fills: list[Fill] = []
    runs: list[list[tuple[float, float, float]]] = []

    def close() -> None:
        for run in runs:
            if len(run) >= 2:  # noqa: PLR2004 (a region needs two columns)
                tops = [(sx, top) for sx, top, _ in run]
                bottoms = [(sx, bottom) for sx, _, bottom in reversed(run)]
                fills.append(Fill((*tops, *bottoms), colour, opacity))
        runs.clear()

    for sx, spans in found:
        joined = len(spans) == len(runs) and all(
            top < run[-1][2] and bottom > run[-1][1]
            for (top, bottom), run in zip(spans, runs, strict=True)
        )
        if not joined:
            close()
            runs.extend([] for _ in spans)
        for (top, bottom), run in zip(spans, runs, strict=True):
            run.append((sx, top, bottom))
    close()
    return fills
