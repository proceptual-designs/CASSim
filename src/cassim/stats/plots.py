"""Backend-neutral scenes for numeric and categorical statistics plots.

Requirements: FR-STAT-001 and FR-STAT-005.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, replace
from enum import StrEnum

from cassim.graph.scene import (
    Align,
    Box,
    Dots,
    Fill,
    Label,
    Layer,
    Marker,
    Polyline,
    Scene,
    Segments,
    Shape,
    Stroke,
)
from cassim.stats.data import DataValue

type Point = tuple[float, float]
type NumericPoint = tuple[float, float]
MIN_NORMAL_SAMPLE = 2


@dataclass(frozen=True, slots=True)
class _CategoryData:
    categories: tuple[str, ...]
    groups: tuple[str, ...]
    counts: tuple[float, ...]
    group_name: str
    color_order: tuple[str, ...]


class PlotType(StrEnum):
    DOT = "Dot Plot"
    BOX = "Box Plot"
    HISTOGRAM = "Histogram"
    NORMAL_PROBABILITY = "Normal Probability Plot"
    SCATTER = "Scatter Plot"
    XY_LINE = "XY Line Plot"
    DOT_CHART = "Dot Chart"
    BAR = "Bar Chart"
    PIE = "Pie Chart"


@dataclass(frozen=True, slots=True)
class PlotData:
    plot_type: PlotType = PlotType.DOT
    x_name: str = ""
    x: tuple[DataValue, ...] = ()
    y_name: str = ""
    y: tuple[DataValue, ...] = ()
    summary: tuple[float | None, ...] = ()
    summary_name: str = ""
    split_name: str = ""
    split: tuple[DataValue, ...] = ()
    force_categorical_x: bool = False
    category_order: str = "Alpha Order"
    connect_points: bool = False
    show_all_labels: bool = False
    extend_whiskers: bool = False
    histogram_width: float = 1.0
    histogram_scale: str = "Frequency"
    regression: tuple[NumericPoint, ...] = ()
    regression_label: str = ""
    residuals: tuple[NumericPoint, ...] = ()
    residual_plot: bool = False
    residual_squares: float | None = None
    normal_pdf: tuple[NumericPoint, ...] = ()
    function: tuple[NumericPoint, ...] = ()
    function_label: str = ""
    plot_value: float | None = None
    window: tuple[float, float, float, float] | None = None
    selected: frozenset[int] = frozenset()  # list rows drawn selected (shared across plots)
    # More X lists (Add X Variable): one plot each, stacked on the shared x axis
    more_x: tuple[tuple[str, tuple[DataValue, ...]], ...] = ()
    # More Y lists (Add Y Variable): one scatter plot each against the X list, in its colour
    more_y: tuple[tuple[str, tuple[DataValue, ...]], ...] = ()
    # a regression for each of `more_y`: its points and its label
    more_regressions: tuple[tuple[tuple[NumericPoint, ...], str], ...] = ()
    # the spacing of the x and y ticks: None is automatic
    scales: tuple[float | None, float | None] = (None, None)
    hidden_label: str = ""  # the axis value being typed over, left out of the drawing
    # the names of stacked plots' lists, written beside each (kept when the axis names are not)
    stacked_names: tuple[str, ...] = ()
    # the colour of each X list's one-variable plot, the first and then `more_x`; by default
    # each in turn (`series_colour`)
    x_colours: tuple[str, ...] = ()
    text_scale: float = 1.0  # how much larger the plot's text is drawn than its scene gives


@dataclass(frozen=True, slots=True)
class PlottedPoint:
    index: int
    x: float
    y: float
    screen_x: float
    screen_y: float
    series: int = 0  # which list of its axis: 0 the first, 1 the first added, ...


@dataclass(frozen=True, slots=True)
class _Area:
    left: float
    top: float
    right: float
    bottom: float
    xmin: float
    xmax: float
    ymin: float
    ymax: float

    def point(self, x: float, y: float) -> Point:
        return (
            self.left + (x - self.xmin) / (self.xmax - self.xmin) * (self.right - self.left),
            self.bottom - (y - self.ymin) / (self.ymax - self.ymin) * (self.bottom - self.top),
        )


_COLOURS = ("curve1", "curve4", "curve3", "curve2", "curve5", "curve6")


def series_colour(index: int) -> str:
    """The colour of the `index`th list on an axis (0 is the first)."""
    return _COLOURS[index % len(_COLOURS)]


def _x_colour(data: PlotData, series: int) -> str:
    """The colour of the `series`th X list's one-variable plot."""
    if series < len(data.x_colours):
        return data.x_colours[series]
    return series_colour(series)


# The marks' lines: dark, as the device draws a box plot (a filled box with a black outline,
# median and whiskers: emulator run 8, R8-C5), on every theme's light plot; one pixel wide, the
# median no wider than the outline (run 9, R9-H10)
INK_LINE = Stroke("ink", 1.0)
MEDIAN_LINE = Stroke("ink", 1.0)
BAR_EDGE = Stroke("ink", 1.2)
BOX_FILL = 0.85
# Below a numeric plot: its axis values, and under them the axis's box of list names, both
# larger when the plot's text is (a touch screen)
BOTTOM_MARGIN = 38.0


# Left of a plot: the y axis's values, or a stacked plot's names, then the y axis's box; wider
# when the text is larger, so the box and the names never meet (Simon's check H2, 2026-12-13)
LEFT_MARGIN = 48.0


def _left(data: PlotData) -> float:
    return LEFT_MARGIN + 30 * (data.text_scale - 1)


def _margin(data: PlotData) -> float:
    """Room for the axis values (about 18 pixels of text) and the box (20) under them."""
    return BOTTOM_MARGIN + 34 * (data.text_scale - 1)


def _finite(values: tuple[DataValue, ...]) -> tuple[float, ...]:
    return tuple(value for value in values if isinstance(value, float) and math.isfinite(value))


def _shown(value: float) -> str:
    if value == 0:
        return "0"
    return f"{value:.4g}"


# A box plot's automatic window pads the data's range by a tenth at each end (emulator run 8,
# R8-C5: 1 to 8 is shown on 0.3 to 8.7); other plots keep a twentieth.
BOX_MARGIN = 0.1


def _bounds(
    values: tuple[float, ...], *, include_zero: bool = False, margin: float = 0.05
) -> tuple[float, float]:
    if not values:
        return (0.0, 1.0)
    low, high = min(values), max(values)
    if include_zero:
        low, high = min(low, 0), max(high, 0)
    if low == high:
        pad = max(abs(low) * 0.05, 0.5)
        return low - pad, high + pad
    pad = (high - low) * margin
    return low - pad, high + pad


def _area(
    size: tuple[float, float],
    xvalues: tuple[float, ...],
    yvalues: tuple[float, ...],
    data: PlotData,
    *,
    residual_plot: bool = False,
) -> _Area:
    """The plot's area, and its window: `data`'s, or one about the values."""
    width, height = size
    window = data.window
    left, right, top, bottom = (
        _left(data),
        max(width - 14.0, 64.0),
        16.0,
        max(height - _margin(data), 48.0),
    )
    if residual_plot:
        bottom = top + (bottom - top) * 0.64
    xmin, xmax = _bounds(xvalues)
    ymin, ymax = _bounds(yvalues, include_zero=True)
    if window is not None:
        xmin, xmax, ymin, ymax = window
    if xmax <= xmin:
        xmax = xmin + 1
    if ymax <= ymin:
        ymax = ymin + 1
    return _Area(left, top, right, bottom, xmin, xmax, ymin, ymax)


# The values of a plot's axes that can be typed over (as on a Graphs page): the ends of each
# axis set the window, and the first tick value shown sets the spacing of that axis's ticks.
AXIS_VALUES = ("xmin", "xmax", "xscale", "ymin", "ymax", "yscale")
MIN_TICKS = 2  # a spacing giving fewer ticks than this, or more than MAX_TICKS, is not used
MAX_TICKS = 60
_TICK_LABEL = 10.0  # the axis values' text size
_TICK_LENGTH = 3.0


def axis_step(scale: float | None, minimum: float, maximum: float) -> float:
    """The spacing of an axis's ticks: the one set for it, or a 1-2-5 step giving about ten
    (R8-C5: a window of 0.3 to 8.7 is ticked every 1)."""
    span = maximum - minimum
    if scale is not None and scale > 0 and MIN_TICKS <= span / scale <= MAX_TICKS:
        return scale
    if not (math.isfinite(span) and span > 0):
        return 1.0
    target = span / 10
    magnitude = 10.0 ** math.floor(math.log10(target))
    return next(m * magnitude for m in (1, 2, 5, 10) if target <= m * magnitude * (1 + 1e-9))


def axis_ticks(scale: float | None, minimum: float, maximum: float) -> tuple[float, ...]:
    step = axis_step(scale, minimum, maximum)
    first = math.ceil(minimum / step - 1e-9)
    last = math.floor(maximum / step + 1e-9)
    return tuple(round(n * step, 12) + 0.0 for n in range(first, last + 1))


def _label_width(text: str, size: float = _TICK_LABEL) -> float:
    return 0.62 * size * max(len(text), 1) + 4


def _editable(data: PlotData) -> frozenset[str]:
    """Which axis values of the plot can be typed over: none on category axes or a normal
    probability plot; the x axis's on a one-variable plot; a histogram's y axis starts at 0."""
    categorical = data.force_categorical_x or any(isinstance(value, str) for value in data.x)
    if categorical or data.plot_type in (
        PlotType.DOT_CHART,
        PlotType.BAR,
        PlotType.PIE,
        PlotType.NORMAL_PROBABILITY,
    ):
        return frozenset()
    if data.plot_type is PlotType.HISTOGRAM and not data.more_x:
        return frozenset(("xmin", "xmax", "xscale", "ymax", "yscale"))
    if data.plot_type is PlotType.BOX or not data.y:
        return frozenset(("xmin", "xmax", "xscale"))
    return frozenset(AXIS_VALUES)


def _axis_labels(
    area: _Area,
    scales: tuple[float | None, float | None],
    editable: frozenset[str],
    *,
    y_ticks: bool,
    text_scale: float = 1.0,
) -> list[tuple[str, Label]]:
    """The axes' values, each with its name if it can be typed over ("" if not): the ends
    first, then the tick values that have room between them as drawn (`text_scale`)."""
    found: list[tuple[str, Label]] = []
    taken: list[tuple[float, float]] = []

    def free(low: float, high: float) -> bool:
        return all(high + 3 <= a or low >= b + 3 for a, b in taken)

    label_y = area.bottom + _TICK_LENGTH + 1
    for name, value, align in (("xmin", area.xmin, Align.LEFT), ("xmax", area.xmax, Align.RIGHT)):
        if name in editable:
            text = _shown(value)
            width = _label_width(text) * text_scale
            x = area.left if align is Align.LEFT else area.right
            found.append((name, Label(x, label_y, text, _TICK_LABEL, "ink", align)))
            taken.append((x, x + width) if align is Align.LEFT else (x - width, x))
    named = "xscale" not in editable
    for value in axis_ticks(scales[0], area.xmin, area.xmax):
        text = _shown(value)
        x, _ = area.point(value, area.ymin)
        width = _label_width(text) * text_scale
        if free(x - width / 2, x + width / 2) and area.left - 30 <= x - width / 2:
            name = "" if named else "xscale"
            named = True
            found.append((name, Label(x, label_y, text, _TICK_LABEL, "axis", Align.CENTRE)))
            taken.append((x - width / 2, x + width / 2))
    if not y_ticks:
        return found
    taken = []
    height = 1.35 * _TICK_LABEL * text_scale
    label_x = area.left - 5
    for name, value in (("ymax", area.ymax), ("ymin", area.ymin)):
        if name in editable:
            _, y = area.point(area.xmin, value)
            found.append(
                (
                    name,
                    Label(label_x, y - height / 2, _shown(value), _TICK_LABEL, "ink", Align.RIGHT),
                )
            )
            taken.append((y - height / 2, y + height / 2))
    named = "yscale" not in editable
    for value in axis_ticks(scales[1], area.ymin, area.ymax):
        _, y = area.point(area.xmin, value)
        if free(y - height / 2, y + height / 2):
            name = "" if named else "yscale"
            named = True
            found.append(
                (
                    name,
                    Label(label_x, y - height / 2, _shown(value), _TICK_LABEL, "axis", Align.RIGHT),
                )
            )
            taken.append((y - height / 2, y + height / 2))
    return found


def _axes(
    area: _Area, xname: str, yname: str, *, y_ticks: bool = True, data: PlotData | None = None
) -> Layer:
    """The axis lines with their ticks, a light line across the plot at each tick, the values
    (`_axis_labels`) and the axis names."""
    data = data or PlotData()
    scales = data.scales
    grid: list[Point] = []
    marks: list[Point] = [(area.left, area.bottom), (area.right, area.bottom)]
    for value in axis_ticks(scales[0], area.xmin, area.xmax):
        x, _ = area.point(value, area.ymin)
        grid.extend(((x, area.top), (x, area.bottom)))
        marks.extend(((x, area.bottom), (x, area.bottom + _TICK_LENGTH)))
    if y_ticks:
        marks.extend(((area.left, area.top), (area.left, area.bottom)))
        for value in axis_ticks(scales[1], area.ymin, area.ymax):
            _, y = area.point(area.xmin, value)
            grid.extend(((area.left, y), (area.right, y)))
            marks.extend(((area.left - _TICK_LENGTH, y), (area.left, y)))
    labels = [
        label
        for name, label in _axis_labels(
            area, scales, _editable(data), y_ticks=y_ticks, text_scale=data.text_scale
        )
        if not name or name != data.hidden_label
    ]
    labels.extend(
        (
            Label((area.left + area.right) / 2, area.bottom + 17, xname, 12, "ink", Align.CENTRE),
            *((Label(area.left + 2, area.top + 2, yname, 11, "axis"),) if yname else ()),
        )
    )
    return Layer(
        "axes",
        (
            Segments(tuple(grid), Stroke("grid", 0.6, dotted=True)),
            Segments(tuple(marks), Stroke("ink", 1.2)),
            *labels,
        ),
    )


def axis_labels(data: PlotData, width: float, height: float) -> dict[str, Label]:
    """The plot's axis values that can be typed over, by name (`AXIS_VALUES`), where they are
    drawn; none for a plot with category axes."""
    drawn = _drawn_area(data, width, height)
    if drawn is None:
        return {}
    area, _ = drawn
    found = _axis_labels(
        area, data.scales, _editable(data), y_ticks=_y_ticks(data), text_scale=data.text_scale
    )
    return {name: label for name, label in found if name}


def axis_window(data: PlotData, width: float, height: float) -> tuple[float, float, float, float]:
    """The window the plot is drawn on: the one set, or the automatic one."""
    drawn = _drawn_area(data, width, height)
    if drawn is None:
        return data.window or (0.0, 1.0, 0.0, 1.0)
    area, _ = drawn
    return area.xmin, area.xmax, area.ymin, area.ymax


def _y_ticks(data: PlotData) -> bool:
    return (data.plot_type is PlotType.HISTOGRAM and not data.more_x) or (
        bool(data.y) and data.plot_type is not PlotType.BOX
    )


def _map_points(points: tuple[NumericPoint, ...], area: _Area) -> tuple[Point, ...]:
    return tuple(area.point(x, y) for x, y in points)


def _scatter_rows(
    data: PlotData, y: tuple[DataValue, ...] | None = None
) -> tuple[tuple[int, float, float], ...]:
    return tuple(
        (index, x, y)
        for index, (x, y) in enumerate(zip(data.x, data.y if y is None else y, strict=False))
        if isinstance(x, float) and math.isfinite(x) and isinstance(y, float) and math.isfinite(y)
    )


def _scatter_series(data: PlotData) -> tuple[tuple[tuple[int, float, float], ...], ...]:
    """The rows of each scatter plot: the Y list's, then each added Y list's (Add Y Variable)."""
    return (_scatter_rows(data), *(_scatter_rows(data, values) for _, values in data.more_y))


def _scatter_area(
    data: PlotData, width: float, height: float
) -> tuple[tuple[tuple[int, float, float], ...], _Area]:
    """Every scatter plot's rows, and the area they share."""
    series = _scatter_series(data)
    rows = tuple(row for found in series for row in found)
    area = _area(
        (width, height),
        tuple(x for _, x, _ in rows),
        tuple(y for _, _, y in rows),
        data,
        residual_plot=data.residual_plot,
    )
    return rows, area


def scatter_points(data: PlotData, width: float, height: float) -> tuple[PlottedPoint, ...]:
    """Return scatter points in scene pixels, retaining their source-list row indices and which
    Y list they are of."""
    _, area = _scatter_area(data, width, height)
    return tuple(
        PlottedPoint(index, x, y, *area.point(x, y), series)
        for series, rows in enumerate(_scatter_series(data))
        for index, x, y in rows
    )


def scatter_data_at(
    data: PlotData, width: float, height: float, screen_x: float, screen_y: float
) -> NumericPoint | None:
    """Convert a point inside the scatter plot's data area back to data coordinates."""
    rows, area = _scatter_area(data, width, height)
    if not rows or not (
        area.left <= screen_x <= area.right and area.top <= screen_y <= area.bottom
    ):
        return None
    x = area.xmin + (screen_x - area.left) / (area.right - area.left) * (area.xmax - area.xmin)
    y = area.ymax - (screen_y - area.top) / (area.bottom - area.top) * (area.ymax - area.ymin)
    return x, y


def _x_lists(data: PlotData) -> tuple[tuple[str, tuple[DataValue, ...]], ...]:
    """The X list and each added X list (Add X Variable): one stacked plot each."""
    return ((data.x_name, data.x), *data.more_x)


def _all_x(data: PlotData) -> tuple[float, ...]:
    return tuple(value for _, values in _x_lists(data) for value in _finite(values))


def _bands(area: _Area, count: int) -> tuple[tuple[float, float], ...]:
    """The top and bottom of each of `count` stacked plots, the first at the top."""
    band = (area.bottom - area.top) / max(count, 1)
    return tuple((area.top + band * n, area.top + band * (n + 1)) for n in range(max(count, 1)))


def _dot_layout(
    data: PlotData, width: float, height: float
) -> tuple[tuple[PlottedPoint, ...], _Area]:
    # padded by a tenth of the range, as a box plot (run 9, R9-C4: 1 to 8 on 0.3 to 8.7)
    xmin, xmax = (
        data.window[:2] if data.window is not None else _bounds(_all_x(data), margin=BOX_MARGIN)
    )
    area = _Area(
        _left(data), 16, max(width - 14, 64), max(height - _margin(data), 48), xmin, xmax, 0, 1
    )
    lists = _x_lists(data)
    points = []
    for series, ((_, values), (top, bottom)) in enumerate(
        zip(lists, _bands(area, len(lists)), strict=True)
    ):
        rows = sorted(
            (
                (index, value)
                for index, value in enumerate(values)
                if isinstance(value, float) and math.isfinite(value)
            ),
            key=lambda row: row[1],
        )
        band = replace(area, top=top, bottom=bottom, ymax=max(len(rows), 1))
        counts: dict[float, int] = {}
        for index, value in rows:
            counts[value] = counts.get(value, 0) + 1
            y = counts[value] - 0.5
            points.append(PlottedPoint(index, value, y, *band.point(value, y), series))
    return tuple(points), area


def dot_points(data: PlotData, width: float, height: float) -> tuple[PlottedPoint, ...]:
    """Return one-variable dot-plot points in scene pixels with their source-list rows."""
    points, _ = _dot_layout(data, width, height)
    return points


def dot_data_at(
    data: PlotData, width: float, height: float, screen_x: float, screen_y: float
) -> float | None:
    """Convert a point inside a one-variable dot plot back to its X value."""
    points, area = _dot_layout(data, width, height)
    if not points or not (
        area.left <= screen_x <= area.right and area.top <= screen_y <= area.bottom
    ):
        return None
    return area.xmin + (screen_x - area.left) / (area.right - area.left) * (area.xmax - area.xmin)


def _histogram_drawn(data: PlotData, width: float, height: float) -> tuple[_Area, bool] | None:
    """A histogram's area; stacked histograms zoom along x only."""
    if data.more_x:
        found = _stacked_area(data, width, height)
        return (found[0], False) if found is not None else None
    bins = _histogram_bins(_distribution_data(data))
    return (_histogram_area(bins, width, height, data), True) if bins else None


def _drawn_area(data: PlotData, width: float, height: float) -> tuple[_Area, bool] | None:
    """The plot's area as `plot_scene` draws it, and whether its y axis zooms too; None for a
    plot with category axes, a normal probability plot or no data."""
    width, height = max(width, 120), max(height, 100)
    categorical = data.force_categorical_x or any(isinstance(value, str) for value in data.x)
    if categorical or data.plot_type in (
        PlotType.DOT_CHART,
        PlotType.BAR,
        PlotType.PIE,
        PlotType.NORMAL_PROBABILITY,
    ):
        return None
    values = _all_x(data)
    if not values:
        return None
    if data.plot_type is PlotType.HISTOGRAM:
        return _histogram_drawn(data, width, height)
    if data.plot_type is PlotType.BOX:
        xmin, xmax = (
            data.window[:2] if data.window is not None else _bounds(values, margin=BOX_MARGIN)
        )
        return _Area(
            _left(data), 16, max(width - 14, 64), max(height - _margin(data), 48), xmin, xmax, 0, 1
        ), False
    if data.y:
        rows, area = _scatter_area(data, width, height)
        return (area, True) if rows else None
    _, area = _dot_layout(data, width, height)
    return area, False


def zoomed_window(
    data: PlotData, size: tuple[float, float], factor: float, at: tuple[float, float]
) -> tuple[float, float, float, float] | None:
    """The window after zooming by `factor` (below 1 zooms in) about the screen point `at`:
    the mouse wheel and a pinch on a Data & Statistics plot (Simon, 2026-11-25; the device does
    not zoom, run 6 S1). One-variable plots zoom along x only. None if the plot does not zoom."""
    drawn = _drawn_area(data, *size)
    if drawn is None or not (math.isfinite(factor) and factor > 0):
        return None
    area, both = drawn
    x, y = at
    across = (x - area.left) / (area.right - area.left)
    down = (y - area.top) / (area.bottom - area.top)
    x_anchor = area.xmin + across * (area.xmax - area.xmin)
    x_span = (area.xmax - area.xmin) * factor
    xmin = x_anchor - across * x_span
    ymin, ymax = area.ymin, area.ymax
    if both:
        y_anchor = area.ymax - down * (area.ymax - area.ymin)
        y_span = (area.ymax - area.ymin) * factor
        ymax = y_anchor + down * y_span
        ymin = ymax - y_span
    return xmin, xmin + x_span, ymin, ymax


def _empty(width: float, height: float, xname: str, yname: str) -> Scene:
    return Scene(
        width,
        height,
        (
            Layer(
                "labels",
                (
                    Label(
                        width / 2,
                        height / 2 - 12,
                        "Choose a list to plot",
                        14,
                        "axis",
                        Align.CENTRE,
                    ),
                    Label(
                        width / 2,
                        height / 2 + 8,
                        f"X: {xname or 'Click to add variable'}",
                        12,
                        "axis",
                        Align.CENTRE,
                    ),
                    Label(
                        width / 2,
                        height / 2 + 28,
                        f"Y: {yname or 'Click to add variable'}",
                        12,
                        "axis",
                        Align.CENTRE,
                    ),
                ),
            ),
        ),
    )


def plot_scene(data: PlotData, width: float, height: float, *, axis_labels: bool = True) -> Scene:
    """Build a plot in screen coordinates; input data stays owned by the Problem's variables."""
    width, height = max(width, 120), max(height, 100)
    if not axis_labels:
        data = replace(data, x_name="", y_name="")
    if (
        data.y
        and data.plot_type in (PlotType.DOT, PlotType.BOX)
        and (data.force_categorical_x or any(isinstance(value, str) for value in data.x))
    ):
        scene = _grouped_numeric(data, width, height)
    elif (
        data.plot_type in (PlotType.DOT_CHART, PlotType.BAR, PlotType.PIE)
        or data.force_categorical_x
    ):
        scene = _categorical(data, width, height)
    elif not data.x:
        scene = _empty(width, height, data.x_name, data.y_name)
    elif data.plot_type is PlotType.HISTOGRAM:
        scene = _histogram(_distribution_data(data), width, height)
    elif data.plot_type is PlotType.BOX:
        scene = _box_plot(data, width, height)
    elif data.plot_type is PlotType.NORMAL_PROBABILITY:
        scene = _normal_probability(_distribution_data(data), width, height)
    elif data.y:
        scene = _scatter(data, width, height)
    else:
        scene = _dot_plot(data, width, height)
    if not axis_labels:
        scene = Scene(
            scene.width,
            scene.height,
            tuple(
                Layer(
                    layer.name,
                    tuple(
                        shape
                        for shape in layer.shapes
                        if not (isinstance(shape, Label) and shape.text.startswith(("X: ", "Y: ")))
                    ),
                )
                for layer in scene.layers
            ),
        )
    return scene


def _distribution_data(data: PlotData) -> PlotData:
    if data.y and any(isinstance(value, str) for value in data.x):
        return replace(data, x_name=data.y_name, x=data.y, y_name="", y=())
    return data


def _selected_dots(points: tuple[PlottedPoint, ...], selected: frozenset[int]) -> tuple[Dots, ...]:
    """Selected points drawn again, lighter and larger (R5-G1)."""
    chosen = tuple((p.screen_x, p.screen_y) for p in points if p.index in selected)
    return (Dots(chosen, "selection", size=9),) if chosen else ()


def _swatch(x: float, y: float, colour: str) -> Fill:
    """A small square of a list's colour, before its name."""
    return Fill(((x, y), (x + 9, y), (x + 9, y + 9), (x, y + 9)), colour, 1.0)


def _band_names(
    data: PlotData, area: _Area, lists: tuple[tuple[str, object], ...]
) -> tuple[Shape, ...]:
    """With several X lists, each stacked plot's list name written upwards at the left, level
    with its plot (emulator run 9, R9-H2), and a light line between the plots."""
    if len(lists) < 2:  # noqa: PLR2004
        return ()
    bands = _bands(area, len(lists))
    names = data.stacked_names or tuple(name for name, _ in lists)
    shapes: list[Shape] = [
        Segments(
            tuple(point for top, _ in bands[1:] for point in ((area.left, top), (area.right, top))),
            Stroke("grid"),
        )
    ]
    for name, (top, bottom) in zip(names, bands, strict=False):
        shapes.append(
            Label(
                area.left - 2 - 6 * data.text_scale,  # beside the plot, clear of the y box
                (top + bottom) / 2,
                name,
                11,
                "ink",
                Align.CENTRE,
                rotate=-math.pi / 2,
            )
        )
    return tuple(shapes)


def _legend(data: PlotData, area: _Area, names: tuple[str, ...]) -> tuple[Shape, ...]:
    """The x axis's box with several lists on it: a dot of each list's colour, then its name
    (R9-H2: "● xs ● zs"). Drawn where the axis's name goes, when it is drawn."""
    if len(names) < 2 or not data.x_name:  # noqa: PLR2004
        return ()
    size = 12.0
    widths = [14 + _label_width(name, size) for name in names]
    x = (area.left + area.right) / 2 - sum(widths) / 2
    y = area.bottom + 17
    shapes: list[Shape] = []
    for n, (name, width) in enumerate(zip(names, widths, strict=True)):
        shapes.append(Dots(((x + 4, y + size * 0.6),), _x_colour(data, n), 8))
        shapes.append(Label(x + 11, y, name, size, "ink"))
        x += width
    return tuple(shapes)


def _dot_plot(data: PlotData, width: float, height: float) -> Scene:
    points, area = _dot_layout(data, width, height)
    if not points:
        return _empty(width, height, data.x_name, data.y_name)
    axis = _axes(area, _axis_name(data), "", y_ticks=False, data=data)
    lists = _x_lists(data)
    shapes: list[Shape] = [
        *_band_names(data, area, lists),
        *_legend(data, area, tuple(name for name, _ in lists)),
        *(
            Dots(
                tuple((p.screen_x, p.screen_y) for p in points if p.series == series),
                _x_colour(data, series),
                size=7,
            )
            for series in range(len(lists))
            if any(p.series == series for p in points)
        ),
        *_selected_dots(points, data.selected),
    ]
    if data.plot_value is not None:
        x, _ = area.point(data.plot_value, 0)
        shapes.append(Polyline(((x, area.top), (x, area.bottom)), Stroke("curve2", 2)))
    return Scene(width, height, (axis, Layer("data", tuple(shapes))))


def _names(first: str, more: tuple[tuple[str, object], ...]) -> str:
    """An axis's name with several lists on it: theirs, in order."""
    return ", ".join((first, *(name for name, _ in more))) if first else ""


def _axis_name(data: PlotData) -> str:
    """The x axis's name for stacked one-variable plots: the list's, or none when several lists
    have a legend instead (`_legend`)."""
    return "" if data.more_x else data.x_name


def _histogram_bins(
    data: PlotData, start: float | None = None
) -> tuple[tuple[float, float, float], ...]:
    """The histogram's bins as (left, right, height); with a Summary List, each X value counts
    as its summary value (R5-Q2). The first bin starts at `start`, or the least value."""
    weighted = [
        (float(value), 1.0 if not data.summary else (data.summary[index] or 0.0))
        for index, value in enumerate(data.x)
        if isinstance(value, float)
        and math.isfinite(value)
        and (not data.summary or index < len(data.summary))
    ]
    values = tuple(value for value, _ in weighted)
    if not values:
        return ()
    bin_width = data.histogram_width if data.histogram_width > 0 else 1.0
    start = min(values) if start is None else start
    counts: dict[int, float] = {}
    for value, weight in weighted:
        index = math.floor((value - start) / bin_width)
        counts[index] = counts.get(index, 0) + weight
    count = sum(weight for _, weight in weighted) or 1.0
    bins = tuple(
        (
            start + index * bin_width,
            start + (index + 1) * bin_width,
            (
                amount / count * 100
                if data.histogram_scale == "Percent"
                else amount / (count * bin_width)
                if data.histogram_scale == "Density"
                else amount
            ),
        )
        for index, amount in sorted(counts.items())
    )
    return bins


def _histogram_area(
    bins: tuple[tuple[float, float, float], ...], width: float, height: float, data: PlotData
) -> _Area:
    return _area(
        (width, height),
        (bins[0][0], max(right for _, right, _ in bins)),
        tuple(amount for _, _, amount in bins),
        data,
    )


def _stacked_bins(
    data: PlotData,
) -> tuple[tuple[tuple[float, float, float], ...], ...]:
    """Each X list's histogram bins, all from the least value of any, so they line up."""
    every = _all_x(data)
    if not every:
        return ()
    start = min(every)
    return tuple(
        _histogram_bins(replace(data, x=values, summary=()), start) for _, values in _x_lists(data)
    )


def _stacked_area(
    data: PlotData, width: float, height: float
) -> tuple[_Area, tuple[tuple[tuple[float, float, float], ...], ...], float] | None:
    """Stacked histograms' area (x only), each list's bins, and the tallest bar."""
    binned = _stacked_bins(data)
    every = tuple(edge for bins in binned for left, right, _ in bins for edge in (left, right))
    if not every:
        return None
    xmin, xmax = data.window[:2] if data.window is not None else _bounds(every)
    area = _Area(
        _left(data), 16, max(width - 14, 64), max(height - _margin(data), 48), xmin, xmax, 0, 1
    )
    tallest = max((amount for bins in binned for _, _, amount in bins), default=1.0) or 1.0
    return area, binned, tallest


def _stacked_histogram(data: PlotData, width: float, height: float) -> Scene:
    """A histogram for each X list, stacked as dot and box plots are (Add X Variable; Histogram
    is live with two X lists, emulator run 9, R9-H3; how the device draws it was not seen)."""
    found = _stacked_area(data, width, height)
    if found is None:
        return _empty(width, height, data.x_name, "")
    area, binned, tallest = found
    lists = _x_lists(data)
    shapes: list[Shape] = [
        *_band_names(data, area, lists),
        *_legend(data, area, tuple(name for name, _ in lists)),
    ]
    for series, (bins, (top, bottom)) in enumerate(
        zip(binned, _bands(area, len(lists)), strict=True)
    ):
        band = replace(area, top=top + 4, bottom=bottom, ymax=tallest)
        for left, right, amount in bins:
            x0, y0 = band.point(left, 0)
            x1, y1 = band.point(right, amount)
            shapes.append(
                Fill(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), _x_colour(data, series), BOX_FILL)
            )
            shapes.append(Box(x0, y1, x1 - x0, y0 - y1, BAR_EDGE))
    if data.plot_value is not None:
        x, _ = area.point(data.plot_value, 0)
        shapes.append(Polyline(((x, area.top), (x, area.bottom)), Stroke("curve2", 2)))
    axis = _axes(area, _axis_name(data), "", y_ticks=False, data=data)
    return Scene(width, height, (axis, Layer("data", tuple(shapes))))


def _histogram(data: PlotData, width: float, height: float) -> Scene:
    """A histogram; with a Summary List, each X value counts as its summary value (R5-Q2)."""
    if data.more_x:
        return _stacked_histogram(data, width, height)
    bins = _histogram_bins(data)
    if not bins:
        return _empty(width, height, data.x_name, "Frequency")
    area = _histogram_area(bins, width, height, data)
    shapes: list[Shape] = []
    for left, right, amount in bins:
        x0, y0 = area.point(left, 0)
        x1, y1 = area.point(right, amount)
        shapes.append(Fill(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), "curve1", BOX_FILL))
        shapes.append(Box(x0, y1, x1 - x0, y0 - y1, BAR_EDGE))
    title = data.summary_name or data.histogram_scale
    if data.normal_pdf:
        shapes.append(Polyline(_map_points(data.normal_pdf, area), Stroke("curve4", 2)))
    if data.function:
        shapes.append(Polyline(_map_points(data.function, area), Stroke("curve3", 2)))
    if data.plot_value is not None:
        x, _ = area.point(data.plot_value, area.ymin)
        shapes.append(Polyline(((x, area.top), (x, area.bottom)), Stroke("curve2", 2)))
    labels = (
        (Label(area.left + 4, area.top + 4, data.function_label, 11, "curve3"),)
        if data.function_label
        else ()
    )
    return Scene(
        width,
        height,
        (
            _axes(area, data.x_name, title, data=data),
            Layer("data", tuple(shapes)),
            Layer("labels", labels),
        ),
    )


def _quartiles(values: tuple[float, ...]) -> tuple[float, float, float, float, float]:
    ordered = sorted(values)
    middle = len(ordered) // 2
    lower = ordered[:middle]
    upper = ordered[middle + len(ordered) % 2 :]
    median = statistics.median(ordered)
    return (
        ordered[0],
        float(statistics.median(lower)) if lower else ordered[0],
        float(median),
        float(statistics.median(upper)) if upper else ordered[-1],
        ordered[-1],
    )


def _whisker_ends(values: tuple[float, ...], extend: bool) -> tuple[float, float]:
    """Where the whiskers end: the data's ends, or the last values inside the fences 1.5 IQR
    past the quartiles when outliers are shown."""
    low, q1, _, q3, high = _quartiles(values)
    if extend:
        return low, high
    iqr = q3 - q1
    lower_fence, upper_fence = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return (
        min((v for v in values if v >= lower_fence), default=low),
        max((v for v in values if v <= upper_fence), default=high),
    )


def _box_plot(data: PlotData, width: float, height: float) -> Scene:
    """A box plot for the X list, and one under it for each added X list, on one x axis."""
    lists = (
        tuple((name, _finite(values)) for name, values in _x_lists(data))
        if data.x
        else ((data.y_name, _finite(data.y)),)
    )
    every = tuple(value for _, values in lists for value in values)
    if not every:
        return _empty(width, height, data.x_name or data.y_name, "")
    xmin, xmax = data.window[:2] if data.window is not None else _bounds(every, margin=BOX_MARGIN)
    area = _Area(
        _left(data), 16, max(width - 14, 64), max(height - _margin(data), 48), xmin, xmax, 0, 1
    )
    shapes: list[Shape] = [
        *_band_names(data, area, lists),
        *(_legend(data, area, tuple(name for name, _ in lists)) if data.x else ()),
    ]
    labels: list[Shape] = []
    for series, ((_, values), (top, bottom)) in enumerate(
        zip(lists, _bands(area, len(lists)), strict=True)
    ):
        if not values:
            continue
        _, q1, median, q3, _ = _quartiles(values)
        lower, upper = _whisker_ends(values, data.extend_whiskers)
        y = (top + bottom) / 2
        # half as tall as its band (emulator run 9, R9-H2 and R9-H10)
        half = max(6.0, (bottom - top) * 0.25)
        colour = _x_colour(data, series) if data.x else series_colour(series)
        box_left, _ = area.point(q1, 0.5)
        box_right, _ = area.point(q3, 0.5)
        low_x, _ = area.point(lower, 0.5)
        high_x, _ = area.point(upper, 0.5)
        median_x, _ = area.point(median, 0.5)
        corners = (
            (box_left, y - half),
            (box_right, y - half),
            (box_right, y + half),
            (box_left, y + half),
        )
        shapes.extend(
            (
                Segments(((low_x, y), (box_left, y), (box_right, y), (high_x, y)), INK_LINE),
                Fill(corners, colour, BOX_FILL),
                Box(box_left, y - half, box_right - box_left, 2 * half, INK_LINE),
                Segments(((median_x, y - half), (median_x, y + half)), MEDIAN_LINE),
            )
        )
        outliers = tuple(area.point(v, 0.5)[0] for v in values if v < lower or v > upper)
        if outliers:  # circles of the plot's colour with a dark edge (R9-H10)
            centres = tuple((x, y) for x in outliers)
            shapes.extend((Dots(centres, "ink", 12), Dots(centres, colour, 10)))
        if len(lists) == 1:  # one box has room for its quartiles
            labels.extend(
                (
                    Label(box_left, y - half - 15, f"Q₁: {_shown(q1)}", 10, "axis"),
                    Label(
                        median_x,
                        y + half + 3,
                        f"Median: {_shown(median)}",
                        10,
                        "axis",
                        Align.CENTRE,
                    ),
                    Label(box_right, y - half - 15, f"Q₃: {_shown(q3)}", 10, "axis", Align.RIGHT),
                )
            )
    if data.plot_value is not None:
        value_x, _ = area.point(data.plot_value, 0)
        shapes.append(Segments(((value_x, area.top), (value_x, area.bottom)), Stroke("curve2", 2)))
    name = _axis_name(data) if data.x else data.y_name
    axis = _axes(area, name, "", y_ticks=False, data=data)
    return Scene(
        width, height, (axis, Layer("data", tuple(shapes)), Layer("labels", tuple(labels)))
    )


def _grouped_numeric(data: PlotData, width: float, height: float) -> Scene:
    categories = _ordered_categories(data.x, data.category_order)
    if not categories:
        return _empty(width, height, data.x_name, data.y_name)
    grouped = {
        category: tuple(
            float(y)
            for x, y in zip(data.x, data.y, strict=False)
            if _category_label(x) == category and isinstance(y, float)
        )
        for category in categories
    }
    values = tuple(value for group in grouped.values() for value in group)
    if not values:
        return _empty(width, height, data.x_name, data.y_name)
    ymin, ymax = _bounds(values, include_zero=False)
    area = _Area(
        48, 18, max(width - 14, 64), max(height - 42, 54), -0.5, len(categories) - 0.5, ymin, ymax
    )
    grid: list[Point] = []
    labels: list[Label] = []
    for step in range(5):
        y = area.bottom - (area.bottom - area.top) * step / 4
        value = ymax - (ymax - ymin) * step / 4
        grid.extend(((area.left, y), (area.right, y)))
        labels.append(Label(area.left - 5, y - 6, _shown(value), 10, "axis", Align.RIGHT))
    for index, category in enumerate(categories):
        x = area.left + (area.right - area.left) * (index + 0.5) / len(categories)
        labels.append(Label(x, area.bottom + 4, category, 10, "ink", Align.CENTRE))
    labels.append(
        Label((area.left + area.right) / 2, height - 19, data.x_name, 12, "ink", Align.CENTRE)
    )
    labels.append(Label(area.left + 3, area.top + 2, data.y_name, 11, "axis"))
    shapes: list[Shape] = []
    band = (area.right - area.left) / len(categories)
    for index, category in enumerate(categories):
        group = grouped[category]
        centre = area.left + band * (index + 0.5)
        if data.plot_type is PlotType.DOT:
            dots = tuple(
                (centre + ((rank % 5) - 2) * 2.5, area.point(0, value)[1])
                for rank, value in enumerate(group)
            )
            shapes.append(Dots(dots, _COLOURS[index % len(_COLOURS)], 6))
        elif group:
            _, q1, median, q3, _ = _quartiles(group)
            lower, upper = _whisker_ends(group, data.extend_whiskers)
            low_y, _ = area.point(0, lower)
            high_y, _ = area.point(0, upper)
            q1_y, _ = area.point(0, q1)
            q3_y, _ = area.point(0, q3)
            median_y, _ = area.point(0, median)
            box_width = band * 0.48
            shapes.extend(
                (
                    Segments(
                        ((centre, low_y), (centre, q1_y), (centre, q3_y), (centre, high_y)),
                        INK_LINE,
                    ),
                    Fill(
                        (
                            (centre - box_width / 2, q1_y),
                            (centre + box_width / 2, q1_y),
                            (centre + box_width / 2, q3_y),
                            (centre - box_width / 2, q3_y),
                        ),
                        _COLOURS[index % len(_COLOURS)],
                        BOX_FILL,
                    ),
                    Box(centre - box_width / 2, q3_y, box_width, q1_y - q3_y, INK_LINE),
                    Segments(
                        ((centre - box_width / 2, median_y), (centre + box_width / 2, median_y)),
                        MEDIAN_LINE,
                    ),
                )
            )
            outliers = tuple(
                (centre, area.point(0, value)[1])
                for value in group
                if value < lower or value > upper
            )
            if outliers:
                shapes.append(Dots(outliers, "curve2", 6))
    return Scene(
        width,
        height,
        (
            Layer("axes", (Segments(tuple(grid), Stroke("grid")), *labels)),
            Layer("data", tuple(shapes)),
        ),
    )


def _normal_probability(data: PlotData, width: float, height: float) -> Scene:
    values = tuple(sorted(_finite(data.x)))
    if len(values) < MIN_NORMAL_SAMPLE:
        return _empty(width, height, data.x_name, "Expected z")
    points = tuple(
        (value, statistics.NormalDist().inv_cdf((index + 0.5) / len(values)))
        for index, value in enumerate(values)
    )
    mean = statistics.mean(values)
    deviation = statistics.stdev(values)
    low, high = min(values), max(values)
    line = ((low, (low - mean) / deviation), (high, (high - mean) / deviation)) if deviation else ()
    area = _area(
        (width, height),
        values,
        tuple(y for _, y in points),
        data,
    )
    return Scene(
        width,
        height,
        (
            _axes(area, data.x_name, "Expected z", data=data),
            Layer(
                "data",
                (
                    Dots(_map_points(points, area), size=6),
                    *((Polyline(_map_points(line, area), Stroke("curve2", 2)),) if line else ()),
                ),
            ),
            Layer(
                "labels",
                (
                    Label(
                        area.left + 4,
                        area.top + 4,
                        f"y = (x-{_shown(mean)})/{_shown(deviation)}"
                        if deviation
                        else "Constant data",
                        11,
                    ),
                ),
            ),
        ),
    )


def _scatter_overlays(data: PlotData, area: _Area) -> tuple[list[Polyline], list[Shape]]:
    """A scatter plot's lines over its points (regressions, a function, a normal curve, a
    plotted value) and their labels, one under another at the top left."""
    shapes: list[Polyline] = []
    labels: list[Shape] = []
    line = area.top + 4
    if data.regression:
        shapes.append(Polyline(_map_points(data.regression, area), Stroke("curve2", 2.5)))
    if data.regression_label and data.more_y and data.y_name:
        # with added Y lists, the first equation says whose it is too, after a square of its
        # points' colour (Simon, 2026-12-05: "make it clear which data it comes from")
        labels.append(_swatch(area.left + 4, line + 3, series_colour(0)))
        text = f"{data.y_name}: {data.regression_label}"
        labels.append(Label(area.left + 18, line, text, 11, "curve2"))
        line += 14
    elif data.regression_label:
        labels.append(Label(area.left + 4, line, data.regression_label, 11, "curve2"))
        line += 14
    # an added Y list's regression: in its colour, its equation after a square of that colour
    for n, ((points, label), (name, _)) in enumerate(
        zip(data.more_regressions, data.more_y, strict=False), start=1
    ):
        if points:
            shapes.append(Polyline(_map_points(points, area), Stroke(series_colour(n), 2.5)))
        if label:
            labels.append(_swatch(area.left + 4, line + 3, series_colour(n)))
            labels.append(Label(area.left + 18, line, f"{name}: {label}", 11, "ink"))
            line += 14
    if data.function:
        shapes.append(Polyline(_map_points(data.function, area), Stroke("curve3", 2)))
    if data.normal_pdf:
        shapes.append(Polyline(_map_points(data.normal_pdf, area), Stroke("curve4", 2)))
    if data.function_label:
        labels.append(Label(area.left + 4, line, data.function_label, 11, "curve3"))
        line += 14
    if data.residual_squares is not None:
        labels.append(
            Label(area.left + 4, line, f"Σres² = {_shown(data.residual_squares)}", 11, "curve2")
        )
    if data.plot_value is not None:
        x, _ = area.point(data.plot_value, area.ymin)
        shapes.append(Polyline(((x, area.top), (x, area.bottom)), Stroke("curve4", 2)))
    return shapes, labels


def _scatter(data: PlotData, width: float, height: float) -> Scene:
    """A scatter plot of each Y list against the X list, each in its colour (Add Y Variable),
    with the overlays of the first and a regression line for each."""
    series = _scatter_series(data)
    if not any(series):
        return _empty(width, height, data.x_name, data.y_name)
    rows, area = _scatter_area(data, width, height)
    xs = tuple(x for _, x, _ in rows)
    shapes: list[Polyline | Dots] = []
    for n, found in enumerate(series):
        pairs = tuple((x, y) for _, x, y in found)
        if pairs and (data.connect_points or data.plot_type is PlotType.XY_LINE):
            shapes.append(Polyline(_map_points(pairs, area), Stroke(series_colour(n), 2.5)))
    shapes.extend(
        Dots(_map_points(tuple((x, y) for _, x, y in found), area), series_colour(n), size=7)
        for n, found in enumerate(series)
        if found
    )
    shapes.extend(_selected_dots(scatter_points(data, width, height), data.selected))
    overlays, labels = _scatter_overlays(data, area)
    shapes.extend(overlays)
    y_name = _names(data.y_name, data.more_y)
    layers: list[Layer] = [
        _axes(area, data.x_name, y_name, data=data),
        Layer("data", tuple(shapes)),
    ]
    if labels:
        layers.append(Layer("labels", tuple(labels)))
    if data.residual_plot and data.residuals:
        residual_area = _Area(
            area.left,
            area.bottom + 28,
            area.right,
            max(height - 24, area.bottom + 48),
            min(xs),
            max(xs) if min(xs) != max(xs) else min(xs) + 1,
            min((r for _, r in data.residuals), default=-1),
            max((r for _, r in data.residuals), default=1),
        )
        if residual_area.ymax <= residual_area.ymin:
            residual_area = _Area(
                residual_area.left,
                residual_area.top,
                residual_area.right,
                residual_area.bottom,
                residual_area.xmin,
                residual_area.xmax,
                residual_area.ymin - 1,
                residual_area.ymax + 1,
            )
        y0 = residual_area.point(residual_area.xmin, 0)[1]
        layers.append(
            Layer(
                "residuals",
                (
                    Segments(
                        ((residual_area.left, y0), (residual_area.right, y0)),
                        Stroke("axis", 1, True),
                    ),
                    Dots(_map_points(data.residuals, residual_area), "curve5", 6),
                    Label(residual_area.left, residual_area.top, "Residual", 11, "axis"),
                ),
            )
        )
    return Scene(width, height, tuple(layers))


def _categorical(data: PlotData, width: float, height: float) -> Scene:
    values = data.x
    summary = data.summary
    if not values:
        return _empty(width, height, data.x_name, data.y_name)
    if summary:
        pairs = [
            (_category_label(value), max(summary[index] or 0.0, 0.0))
            for index, value in enumerate(values)
            if value is not None and value != "" and index < len(summary)
        ]
        category_data = _CategoryData(
            tuple(category for category, _ in pairs),
            ("",),
            tuple(count for _, count in pairs),
            "",
            tuple(category for category, _ in pairs),
        )
    else:
        color_order = _ordered_categories(values, "Alpha Order")
        groups = tuple(
            sorted(
                {
                    _category_label(value)
                    for value in data.split
                    if value is not None and value != ""
                }
            )
            or [""]
        )
        categories = tuple(_ordered_categories(values, data.category_order))
        xs = tuple(_category_label(value) if value is not None else "" for value in values)
        split = tuple(_category_label(value) if value is not None else "" for value in data.split)
        counts = tuple(
            float(
                sum(
                    1
                    for index, value in enumerate(xs)
                    if value == category
                    and (
                        not split
                        or (index < len(split) and split[index] == group)
                        or (index >= len(split) and group == "")
                    )
                )
            )
            for category in categories
            for group in groups
        )
        category_data = _CategoryData(categories, groups, counts, data.split_name, color_order)
    if not category_data.categories:
        return _empty(width, height, data.x_name, data.y_name)
    if data.plot_type is PlotType.PIE:
        return _pie(data, (width, height), category_data)
    return _bar_or_dots(data, (width, height), category_data)


def _category_label(value: DataValue) -> str:
    return _shown(value) if isinstance(value, float) else str(value)


def _ordered_categories(values: tuple[DataValue, ...], order: str) -> tuple[str, ...]:
    present = [value for value in values if value is not None and value != ""]
    if not present:
        labels: tuple[str, ...] = ()
    elif all(isinstance(value, float) for value in present):
        labels = tuple(_category_label(value) for value in present)
        if order == "List Order":
            labels = tuple(dict.fromkeys(labels))
        else:
            counts = {label: labels.count(label) for label in set(labels)}
            if order == "Value Order":
                labels = tuple(sorted(counts, key=lambda label: (-counts[label], float(label))))
            else:
                labels = tuple(sorted(counts, key=float))
    else:
        labels = tuple(_category_label(value) for value in present)
        if order == "List Order":
            labels = tuple(dict.fromkeys(labels))
        elif order == "Value Order":
            counts = {label: labels.count(label) for label in set(labels)}
            labels = tuple(sorted(counts, key=lambda label: (-counts[label], label)))
        else:
            labels = tuple(sorted(set(labels)))
    return labels


def _bar_or_dots(data: PlotData, size: tuple[float, float], categories: _CategoryData) -> Scene:
    width, height = size
    category_names, groups = categories.categories, categories.groups
    counts, group_name = categories.counts, categories.group_name
    left, right, top, bottom = 48.0, max(width - 14.0, 64.0), 20.0, max(height - 42.0, 54.0)
    ymax = max(counts, default=1.0)
    ymax = max(ymax * 1.15, 1.0)
    area = _Area(left, top, right, bottom, -0.5, len(category_names) - 0.5, 0.0, ymax)
    shapes: list[Shape] = []
    group_count = max(len(groups), 1)
    band = (right - left) / len(category_names)
    cluster = band * 0.78
    bar_width = cluster / group_count
    for category_index in range(len(category_names)):
        for group_index in range(len(groups)):
            count = counts[category_index * group_count + group_index]
            centre = (
                left + band * (category_index + 0.5) - cluster / 2 + bar_width * (group_index + 0.5)
            )
            colour = (
                _COLOURS[group_index % len(_COLOURS)]
                if group_name
                else _COLOURS[
                    categories.color_order.index(category_names[category_index]) % len(_COLOURS)
                ]
            )
            if data.plot_type is PlotType.DOT_CHART:
                marker = Marker.SQUARE if group_name and group_index % 2 else Marker.DOT
                dots = tuple((centre, area.point(0, i + 0.5)[1]) for i in range(math.ceil(count)))
                shapes.append(Dots(dots, colour, 6, marker))
            else:
                y = area.point(0, count)[1]
                shapes.append(
                    Fill(
                        (
                            (centre - bar_width / 2, bottom),
                            (centre + bar_width / 2, bottom),
                            (centre + bar_width / 2, y),
                            (centre - bar_width / 2, y),
                        ),
                        colour,
                        0.7,
                    )
                )
                shapes.append(Box(centre - bar_width / 2, y, bar_width, bottom - y, BAR_EDGE))
                if count == 0:
                    shapes.append(
                        Segments(
                            ((centre - bar_width / 2, bottom), (centre + bar_width / 2, bottom)),
                            Stroke(colour, 2),
                        )
                    )
                if data.show_all_labels:
                    total = sum(
                        counts[category_index * group_count : (category_index + 1) * group_count]
                    )
                    pct = count / total * 100 if total else 0
                    shapes.append(
                        Label(
                            centre, y - 14, f"{_shown(count)} ({pct:.1f}%)", 9, "ink", Align.CENTRE
                        )
                    )
    grid: list[Point] = []
    labels: list[Label] = []
    for step in range(5):
        y = bottom - (bottom - top) * step / 4
        value = ymax * step / 4
        grid.extend(((left, y), (right, y)))
        labels.append(Label(left - 5, y - 6, _shown(value), 10, "axis", Align.RIGHT))
    for index, category in enumerate(category_names):
        x = left + band * (index + 0.5)
        labels.append(Label(x, bottom + 4, category, 10, "ink", Align.CENTRE, width=band))
    labels.append(
        Label(
            (left + right) / 2,
            height - 19,
            f"{data.x_name}{' / ' + group_name if group_name else ''}",
            12,
            "ink",
            Align.CENTRE,
        )
    )
    labels.append(Label(left + 3, top + 2, data.y_name or "Frequency", 11, "axis"))
    if group_name:
        for index, group in enumerate(groups):
            y = top + 3 + index * 14
            labels.append(Label(right - 80, y, f"■ {group}", 10, _COLOURS[index % len(_COLOURS)]))
    return Scene(
        width,
        height,
        (
            Layer("axes", (Segments(tuple(grid), Stroke("grid")), *labels)),
            Layer("data", tuple(shapes)),
        ),
    )


def _pie(data: PlotData, size: tuple[float, float], categories: _CategoryData) -> Scene:
    width, height = size
    category_names, counts = categories.categories, categories.counts
    if categories.group_name:
        return _bar_or_dots(data, size, categories)
    total = sum(counts)
    if total <= 0:
        return _empty(width, height, data.x_name, data.y_name)
    radius = min(width * 0.25, height * 0.32, 90)
    cx, cy = width / 2, height / 2 - 6
    shapes: list[Shape] = []
    angle = 0.0
    for index, (category, count) in enumerate(zip(category_names, counts, strict=True)):
        end = angle + count / total * math.tau
        points = [(cx, cy)]
        steps = max(3, int((end - angle) * 24))
        points.extend(
            (
                cx + radius * math.cos(angle + (end - angle) * step / steps),
                cy + radius * math.sin(angle + (end - angle) * step / steps),
            )
            for step in range(steps + 1)
        )
        colour = _COLOURS[index % len(_COLOURS)]
        shapes.append(Fill(tuple(points), colour, 0.75))
        shapes.append(Polyline(tuple(points[1:]), BAR_EDGE))
        middle = (angle + end) / 2
        lx, ly = cx + (radius + 18) * math.cos(middle), cy + (radius + 18) * math.sin(middle)
        shapes.append(Label(lx, ly, category, 10, "ink", Align.CENTRE))
        angle = end
    labels = Layer("labels", (Label(cx, height - 18, data.x_name, 12, "ink", Align.CENTRE),))
    return Scene(width, height, (Layer("data", tuple(shapes)), labels))
