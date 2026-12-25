"""The Statistics application's graphs, as a model (no Flet; SDD-16; slice 8g).

SetGraph ▸ Setting... opens `Set StatGraphs`: nine StatGraphs, each with Draw (On or Off), a
Type, XList, YList, Freq and a Mark (user's guide pp. 130-132; How Do I p. 146). The draw button
draws every StatGraph whose Draw is On in the lower half of the screen, in a window that fits the
data (◆ ▸ Stat Window Auto, on by default). A Histogram or Broken graph first asks `Set Interval`
for its HStart and HStep (p. 132). After a regression's Stat Calculation, OK draws the fitted
curve over the graphs (p. 138).

The defaults, the window's margins, the colours, the default HStep and how Broken and NDist look
follow ClassPad check 5 (simulator-todo AH); what is still a guess says so.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction

from cassim.device.wizard import Field
from cassim.devices.classpad.graph_table import PLAIN_FORMAT, GraphFormat, Scales, axes
from cassim.devices.classpad.statistics import box_text
from cassim.graph.sampling import Viewport, Window, automatic_tick_step, sample_function
from cassim.graph.scene import (
    Box,
    Dots,
    Fill,
    Layer,
    Marker,
    Polyline,
    Scene,
    Segments,
    Shape,
    Stroke,
)

GRAPHS = 9  # StatGraph1 to StatGraph9
SET_TITLE = "Set StatGraphs"  # SetGraph ▸ Setting... (How Do I p. 146)
INTERVAL_TITLE = "Set Interval"  # a Histogram's HStart and HStep (p. 132)
SCATTER, XY_LINE, NP_PLOT = "Scatter", "xyLine", "NPPlot"
HISTOGRAM, MED_BOX, N_DIST, BROKEN = "Histogram", "MedBox", "NDist", "Broken"
# Type's drop-down in the device's order (p. 131): the two-list graphs, then the one-list ones
TYPES = (SCATTER, XY_LINE, NP_PLOT, HISTOGRAM, MED_BOX, N_DIST, BROKEN)
ONE_LIST = frozenset({NP_PLOT, HISTOGRAM, MED_BOX, N_DIST, BROKEN})
BINNED = frozenset({HISTOGRAM, BROKEN})  # they ask Set Interval
MARKS = ("square", "cross", "dot", "point")  # Mark's drop-down (p. 131), as kept
# and as shown: square, cross, large dot, dot (check 5 AH1)
_MARK_LABELS = {"dot": "large dot", "point": "dot"}
_MARKERS = {"square": Marker.SQUARE, "cross": Marker.CROSS, "dot": Marker.DOT, "point": Marker.DOT}
_MARK_SIZE = {"square": 6.0, "cross": 7.0, "dot": 5.0, "point": 2.5}
ON, OFF = "On", "Off"
FREQ_ONE = "1"
_COLOURS = 5  # StatGraph1 to 5 in the Graph Editor's five colours, then round again
_MARGIN = 0.1  # the window's x margin past the data, each side, as a share of its range (AH3)
_Y_MARGIN = 0.2  # and its y margin (check 5 AH3: 2 to 9 gives ymin 0.6 and ymax 10.4)
_BOX_HEIGHT = 0.5  # a MedBox's box, as a share of its band
_SHARED_BAND = 0.1  # the boxes' share of the window with other graphs (a guess, AH8)


@dataclass
class StatGraph:
    """One StatGraph's settings (Set StatGraphs, one tab of nine)."""

    draw: bool = False
    kind: str = SCATTER
    xlist: str = "list1"
    ylist: str = "list2"
    freq: str = FREQ_ONE
    mark: str = MARKS[0]
    outliers: bool = False  # a MedBox's Show Outliers

    def to_dict(self) -> dict[str, object]:
        return {
            "draw": self.draw,
            "kind": self.kind,
            "xlist": self.xlist,
            "ylist": self.ylist,
            "freq": self.freq,
            "mark": self.mark,
            "outliers": self.outliers,
        }

    @classmethod
    def from_dict(cls, kept: dict[str, object]) -> StatGraph:
        graph = cls()
        flags, texts = ("draw", "outliers"), ("kind", "xlist", "ylist", "freq", "mark")
        for name, value in kept.items():
            kind = bool if name in flags else str if name in texts else None
            if kind is not None and isinstance(value, kind):
                setattr(graph, name, value)
        if graph.kind not in TYPES:
            graph.kind = SCATTER
        if graph.mark not in MARKS:
            graph.mark = MARKS[0]
        return graph


def default_graphs() -> list[StatGraph]:
    """StatGraph1 drawn, the rest off; each plots list1 against list2 (a guess, AH1)."""
    return [StatGraph(draw=n == 0) for n in range(GRAPHS)]


# ---- Set StatGraphs and Set Interval ---------------------------------------------------------


def setting_fields(graph: StatGraph, number: int, lists: Sequence[str]) -> tuple[Field, ...]:
    """Set StatGraphs' boxes for StatGraph `number` (1 to 9): the tab first, as a choice, then
    Draw, Type, XList, YList, Freq, Mark and Show Outliers (pp. 130-132)."""
    tabs = tuple((str(n), f"StatGraph{n}") for n in range(1, GRAPHS + 1))
    names = tuple((name, name) for name in lists)
    return (
        Field("graph", "StatGraph", str(number), choices=tabs),
        Field("draw", "Draw", ON if graph.draw else OFF, choices=((ON, ON), (OFF, OFF))),
        Field("kind", "Type", graph.kind, choices=tuple((t, t) for t in TYPES)),
        Field("xlist", "XList", _known(graph.xlist, lists), choices=names),
        Field("ylist", "YList", _known(graph.ylist, lists), choices=names),
        Field("freq", "Freq", graph.freq, choices=((FREQ_ONE, FREQ_ONE), *names)),
        Field(
            "mark", "Mark", graph.mark, choices=tuple((m, _MARK_LABELS.get(m, m)) for m in MARKS)
        ),
        Field("outliers", "Show Outliers", "1" if graph.outliers else "0", toggle=True),
    )


def _known(name: str, lists: Sequence[str]) -> str:
    return name if name in lists or not lists else lists[0]


def setting_values(graph: StatGraph, number: int, lists: Sequence[str]) -> dict[str, str]:
    return {box.name: box.default for box in setting_fields(graph, number, lists)}


def apply_setting(graph: StatGraph, values: dict[str, str]) -> StatGraph:
    """A tab's boxes as a StatGraph's settings."""
    return replace(
        graph,
        draw=values.get("draw", OFF) == ON,
        kind=values.get("kind", graph.kind),
        xlist=values.get("xlist", graph.xlist),
        ylist=values.get("ylist", graph.ylist),
        freq=values.get("freq", graph.freq),
        mark=values.get("mark", graph.mark),
        outliers=values.get("outliers", "0") == "1",
    )


@dataclass(frozen=True)
class Interval:
    """A Histogram's bars: the first starts at `start`, each `step` wide."""

    start: float
    step: float


def default_interval(values: Sequence[float]) -> Interval:
    """HStep a round number, the least of 1, 2 or 5 × 10^k that is at least a tenth of the
    range (1 or more for whole numbers), and HStart a multiple of it: 45…96 in tens from 40.
    CASSim's own rule (Simon, 2026-12-25): the device's HStep, a ninth of the range rounded up
    to three figures from the least value (check 6 AP14), makes bars such as 45 to 50.67."""
    low, high = min(values), max(values)
    if high <= low:
        step = Fraction(1)
    else:
        # Fractions of the decimals as typed, as 0.3 / 0.1 falls short of 3
        tenth = (Fraction(str(high)) - Fraction(str(low))) / 10
        power = Fraction(10) ** math.floor(math.log10(tenth))
        step = next(size for m in (1, 2, 5, 10, 20) if (size := m * power) >= tenth)
        if all(float(value).is_integer() for value in values):
            step = max(step, Fraction(1))
    start = math.floor(Fraction(str(low)) / step) * step
    return Interval(float(start), float(step))


def interval_fields(interval: Interval) -> tuple[Field, ...]:
    return (
        Field("start", "HStart", _plain(interval.start)),
        Field("step", "HStep", _plain(interval.step)),
    )


def _plain(value: float) -> str:
    return box_text(value)


# ---- the data a graph draws ------------------------------------------------------------------


Columns = dict[str, list[Fraction]]  # each list's items as numbers


@dataclass(frozen=True)
class Drawn:
    """A StatGraph ready to draw: its number (1 to 9) and its data, each x repeated its
    frequency's times for a one-list graph."""

    number: int
    graph: StatGraph
    xs: tuple[float, ...]
    ys: tuple[float, ...] = ()


NO_GRAPHS = "No Stat Graphs Selected"  # every StatGraph off (check 5 AH6)


def gather(graphs: Sequence[StatGraph], columns: Columns) -> list[Drawn]:
    """The StatGraphs whose Draw is On, with their lists' data. Raises ValueError with the
    device's message when a list will not do: Invalid Dimension for an empty list (check 5
    AH6) or a Freq list of another length (a guess), and NO_GRAPHS with none to draw. A
    Scatter or xyLine of lists of different lengths draws up to the shorter (AH6)."""
    found: list[Drawn] = []
    for number, graph in enumerate(graphs, start=1):
        if not graph.draw:
            continue
        xs = _list(columns, graph.xlist)
        weights = None if graph.freq == FREQ_ONE else _list(columns, graph.freq)
        if weights is not None and len(weights) != len(xs):
            raise ValueError("Invalid Dimension")
        if graph.kind in ONE_LIST:
            repeated = _repeat(xs, weights)
            if not repeated:
                raise ValueError("Invalid Dimension")
            found.append(Drawn(number, graph, tuple(float(x) for x in repeated)))
            continue
        ys = _list(columns, graph.ylist)
        shared = min(len(xs), len(ys))
        if not shared:
            raise ValueError("Invalid Dimension")
        xs, ys = xs[:shared], ys[:shared]
        found.append(Drawn(number, graph, tuple(map(float, xs)), tuple(map(float, ys))))
    if not found:
        raise ValueError(NO_GRAPHS)
    return found


def _list(columns: Columns, name: str) -> list[Fraction]:
    found = columns.get(name)
    if found is None:
        raise ValueError("Invalid data type")
    return found


def _repeat(values: Sequence[Fraction], weights: Sequence[Fraction] | None) -> list[Fraction]:
    if weights is None:
        return list(values)
    found: list[Fraction] = []
    for value, weight in zip(values, weights, strict=True):
        if weight < 0 or weight.denominator != 1:
            raise ValueError("Invalid data")
        found.extend([value] * int(weight))
    return found


# ---- the window -------------------------------------------------------------------------------


def bar_bins(values: Sequence[float], interval: Interval) -> list[tuple[float, float, int]]:
    """The bars as (left, right, count), from HStart to the last bar with a value."""
    counts: dict[int, int] = {}
    for value in values:
        if value < interval.start:
            continue
        index = math.floor((value - interval.start) / interval.step + 1e-9)
        counts[index] = counts.get(index, 0) + 1
    if not counts:
        return []
    last = max(counts)
    return [
        (
            interval.start + index * interval.step,
            interval.start + (index + 1) * interval.step,
            counts.get(index, 0),
        )
        for index in range(last + 1)
    ]


def _padded(low: float, high: float, *, margin: float = _MARGIN) -> tuple[float, float]:
    if high <= low:
        pad = abs(low) * 0.1 or 1.0
        return low - pad, high + pad
    pad = (high - low) * margin
    return low - pad, high + pad


def _z_scores(count: int) -> list[float]:
    """NPPlot's expected z of each ordered value (as Noether's normal probability plot)."""
    normal = statistics.NormalDist()
    return [normal.inv_cdf((index + 0.5) / count) for index in range(count)]


def _normal(values: Sequence[float]) -> tuple[float, float] | None:
    """NDist's mean and σ (the population's, as σx)."""
    if len(values) < 2:  # noqa: PLR2004 (a spread needs two values)
        return None
    deviation = statistics.pstdev(values)
    return (statistics.fmean(values), deviation) if deviation > 0 else None


def auto_window(drawn: Sequence[Drawn], intervals: dict[int, Interval]) -> tuple[Window, Scales]:
    """Stat Window Auto: a window that holds every drawn graph, reaching 10% of the x range
    and 20% of the y range past the data (check 5 AH3), with its scales."""
    xs: list[float] = []
    ys: list[float] = []
    for item in drawn:
        kind = item.graph.kind
        if kind in BINNED:
            interval = intervals[item.number]
            bins = bar_bins(item.xs, interval)
            xs.extend(edge for left, right, _ in bins for edge in (left, right))
            if bins:  # the window holds one more bar's width (C5-AH4, C5-AH5 shots)
                xs.append(bins[-1][1] + interval.step)
            ys.extend([0.0, *(count for _, _, count in bins)])
        elif kind == MED_BOX:
            xs.extend(item.xs)
        elif kind == NP_PLOT:
            xs.extend(item.xs)
            ys.extend(_z_scores(len(item.xs)))
        elif kind == N_DIST:
            found = _normal(item.xs)
            xs.extend(item.xs)
            if found is not None:
                mean, sigma = found
                xs.extend((mean - 3 * sigma, mean + 3 * sigma))
                ys.extend((0.0, 1 / (sigma * math.sqrt(2 * math.pi))))
        else:
            xs.extend(item.xs)
            ys.extend(item.ys)
    # no bars (HStart past every value): the x range of the values themselves, else a default
    xs = xs or [x for item in drawn for x in item.xs] or [0.0, 1.0]
    x_min, x_max = _padded(min(xs), max(xs))
    if ys:
        low, high = min(ys), max(ys)
        y_min, y_max = _padded(low, high, margin=_Y_MARGIN)
        if low >= 0 and all(i.graph.kind in BINNED | {N_DIST} for i in drawn):
            y_min = -(high - low) * _Y_MARGIN or -1.0  # the bars stand on the x axis
    else:
        y_min, y_max = -0.22, 1.0  # the boxes stand above the x axis and its numbers (AW3)
    window = Window(x_min, x_max, y_min, y_max)
    return window, Scales(_scale(x_min, x_max), _scale(y_min, y_max))


_MOST_MARKS = 50  # a guess: past this many, a scale of 1 would crowd the axis


def _scale(low: float, high: float) -> float:
    """The scale Auto leaves: 1, as in every drawn window of check 5 (AH3, AH4, AH5), unless
    that would crowd the axis, then a round step (a guess for a wide range)."""
    return 1.0 if high - low <= _MOST_MARKS else automatic_tick_step(low, high)


# ---- the scene --------------------------------------------------------------------------------


def colour(number: int) -> str:
    """StatGraph `number`'s colour: the Graph Editor's five in turn (a guess, AH2)."""
    return f"curve{(number - 1) % _COLOURS + 1}"


@dataclass
class Plot:
    """What the graph window shows: the drawn graphs, their window, and a regression's curve."""

    drawn: list[Drawn]
    intervals: dict[int, Interval] = field(default_factory=dict)
    curve: Callable[[float], float] | None = None
    equation: str = ""  # the curve's, as Trace shows it
    window: Window | None = None
    scales: Scales | None = None

    def fit(self) -> None:
        self.window, self.scales = auto_window(self.drawn, self.intervals)

    def scene(
        self,
        width: float,
        height: float,
        *,
        label_size: float = 12.0,
        look: GraphFormat = PLAIN_FORMAT,
    ) -> Scene:
        """`look` is Graph Format's axes, grid and labels, which the stat graphs follow too
        (check 6, AW1 to AW6)."""
        window, scales = self.window, self.scales
        if window is None or scales is None:
            window, scales = self.window, self.scales = auto_window(self.drawn, self.intervals)
        viewport = Viewport(window, width, height)
        shapes: list[Shape] = []
        boxes = [item for item in self.drawn if item.graph.kind == MED_BOX]
        for item in self.drawn:
            if item.graph.kind == MED_BOX:
                only = len(boxes) == len(self.drawn)
                band = box_band(boxes.index(item), len(boxes), window, only=only)
                shapes.extend(_med_box(item, viewport, band))
            else:
                shapes.extend(_graph(item, viewport, self.intervals.get(item.number)))
        if self.curve is not None:
            # the regression's curve is blue, as StatGraph1 (check 5 AH7)
            shapes.extend(sample_function(self.curve, viewport, stroke=Stroke("curve1", 2)))
        layers = (
            axes(viewport, scales, look=look, label_size=label_size),
            Layer("curves", tuple(shapes)),
        )
        return Scene(width, height, layers)


def _graph(item: Drawn, viewport: Viewport, interval: Interval | None) -> list[Shape]:
    if item.graph.kind in BINNED:
        return [] if interval is None else _binned(item, viewport, interval)
    window, width, height = viewport.window, viewport.width, viewport.height
    graph, paint = item.graph, colour(item.number)

    def screen(x: float, y: float) -> tuple[float, float]:
        return window.to_screen(x, y, width, height)

    kind = graph.kind
    if kind in (SCATTER, XY_LINE):
        places = tuple(screen(x, y) for x, y in points(item))
        marks = Dots(places, paint, _MARK_SIZE[graph.mark], _MARKERS[graph.mark])
        if kind == SCATTER:
            return [marks]
        return [Polyline(places, Stroke(paint, 1.5)), marks]
    if kind == NP_PLOT:
        places = tuple(screen(x, z) for x, z in points(item))
        return [Dots(places, paint, _MARK_SIZE[graph.mark], _MARKERS[graph.mark])]
    curve = normal_curve(item.xs) if kind == N_DIST else None
    if curve is None:
        return []
    return list(sample_function(curve, viewport, stroke=Stroke(paint, 1.5)))


def points(item: Drawn) -> list[tuple[float, float]]:
    """A Scatter's or xyLine's points in the lists' order, or an NPPlot's from the least."""
    if item.graph.kind == NP_PLOT:
        ordered = sorted(item.xs)
        return list(zip(ordered, _z_scores(len(ordered)), strict=True))
    return list(zip(item.xs, item.ys, strict=True))


def normal_curve(values: Sequence[float]) -> Callable[[float], float] | None:
    """NDist's curve; None for values with no spread."""
    found = _normal(values)
    return None if found is None else statistics.NormalDist(*found).pdf


def _binned(item: Drawn, viewport: Viewport, interval: Interval) -> list[Shape]:
    """A Histogram's bars, or Broken's line."""
    window, width, height = viewport.window, viewport.width, viewport.height
    paint = colour(item.number)

    def screen(x: float, y: float) -> tuple[float, float]:
        return window.to_screen(x, y, width, height)

    bins = bar_bins(item.xs, interval)
    if not bins:  # HStart past every value
        return []
    if item.graph.kind == BROKEN:
        # the bars' tops joined at their middles, then down to 0 at the next bar's middle
        # (check 5 AH5; it starts at the first bar's top, with no segment up from 0)
        middles = [((left + right) / 2, count) for left, right, count in bins]
        middles.append((middles[-1][0] + interval.step, 0))
        points = tuple(screen(x, y) for x, y in middles)
        return [Polyline(points, Stroke(paint, 1.5)), Dots(points, paint, 4)]
    shapes: list[Shape] = []
    for left, right, count in bins:
        if not count:
            continue
        x0, y0 = screen(left, 0)
        x1, y1 = screen(right, count)
        shapes.append(Fill(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), paint, 0.35))
        shapes.append(Box(x0, y1, x1 - x0, y0 - y1, Stroke(paint, 1)))
    return shapes


def box_band(index: int, count: int, window: Window, *, only: bool) -> tuple[float, float]:
    """The y range a MedBox draws in: the window split among the boxes, top to bottom; with
    other graphs, the top tenth, in the window's margin above their data (check 5 AH8: the
    box sits near the top, above a scatter's points; its height is a guess)."""
    top, bottom = window.y_max, 0.0 if only else window.y_min
    if not only:
        bottom = top - (top - bottom) * _SHARED_BAND
    size = (top - bottom) / count
    return top - (index + 1) * size, top - index * size


def five_numbers(values: Sequence[float]) -> tuple[float, float, float, float, float]:
    """minX, Q₁, Med, Q₃ and maxX by the school rule (the median left out of the halves)."""
    ordered = sorted(values)
    middle = len(ordered) // 2
    lower, upper = ordered[:middle], ordered[middle + len(ordered) % 2 :]
    q1 = statistics.median(lower) if lower else ordered[0]
    q3 = statistics.median(upper) if upper else ordered[-1]
    return ordered[0], q1, statistics.median(ordered), q3, ordered[-1]


def _med_box(item: Drawn, viewport: Viewport, band: tuple[float, float]) -> list[Shape]:
    """A MedBox: the box from Q₁ to Q₃ with the median across it, whiskers to the least and
    greatest values, or with Show Outliers to the last values within 1.5 IQR of the box and
    the rest marked (pp. 131-132)."""
    window, width, height = viewport.window, viewport.width, viewport.height
    paint = colour(item.number)
    low, q1, median, q3, high = five_numbers(item.xs)
    outliers: list[float] = []
    if item.graph.outliers:
        fence = 1.5 * (q3 - q1)
        inside = [v for v in item.xs if q1 - fence <= v <= q3 + fence]
        outliers = [v for v in item.xs if v not in inside]
        low, high = min(inside), max(inside)
    bottom, top = band
    middle = (bottom + top) / 2
    half = (top - bottom) * _BOX_HEIGHT / 2

    def screen(x: float, y: float) -> tuple[float, float]:
        return window.to_screen(x, y, width, height)

    left_top, right_bottom = screen(q1, middle + half), screen(q3, middle - half)
    stroke = Stroke(paint, 1.5)
    shapes: list[Shape] = [
        Box(
            left_top[0],
            left_top[1],
            right_bottom[0] - left_top[0],
            right_bottom[1] - left_top[1],
            stroke,
        ),
        Segments(
            (
                screen(low, middle),
                screen(q1, middle),
                screen(q3, middle),
                screen(high, middle),
                screen(median, middle + half),
                screen(median, middle - half),
            ),
            stroke,
        ),
    ]
    if outliers:
        marks = tuple(screen(v, middle) for v in outliers)
        shapes.append(Dots(marks, paint, _MARK_SIZE[item.graph.mark], _MARKERS[item.graph.mark]))
    return shapes
