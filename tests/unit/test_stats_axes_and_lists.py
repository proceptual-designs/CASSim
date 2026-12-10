# Requirements traced here: FR-STAT-001, FR-STAT-006, FR-STAT-007
"""Data & Statistics plots: box plots, axis values that can be typed over, and several
lists on one axis (Simon's feedback, 2026-12-05)."""

import itertools
from dataclasses import replace

import pytest

from cassim.graph.scene import Box, Dots, Fill, Label, Polyline, Segments
from cassim.stats.plots import (
    INK_LINE,
    PlotData,
    PlotType,
    axis_labels,
    axis_step,
    axis_ticks,
    axis_window,
    dot_points,
    plot_scene,
    scatter_points,
)

XS = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0)
ZS = (2.0, 5.0, 5.0, 6.0, 8.0, 9.0, 12.0, 14.0, 30.0)


def _shapes(data: PlotData, width: float = 320, height: float = 220):
    return [shape for layer in plot_scene(data, width, height).layers for shape in layer.shapes]


def test_a_box_plot_is_a_filled_box_with_thin_dark_lines() -> None:
    """FR-STAT-001 (R8-C5's shot; emulator run 9, R9-H10): an opaque box, a black outline,
    median and whiskers one pixel wide, the median no wider, and no whisker caps."""
    shapes = _shapes(PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS))
    (outline,) = [shape for shape in shapes if isinstance(shape, Box)]
    assert outline.stroke == INK_LINE
    assert outline.stroke.width == 1
    (fill,) = [shape for shape in shapes if isinstance(shape, Fill)]
    assert fill.opacity >= 0.8
    data_lines = [
        shape for shape in shapes if isinstance(shape, Segments) and shape.stroke.colour == "ink"
    ]
    whiskers, median = data_lines[-2:]
    assert whiskers.stroke.width == 1
    assert len(whiskers.points) == 4  # the two whiskers, no caps
    assert median.stroke.width == whiskers.stroke.width
    # half as tall as the plot, as on the device (R9-H10)
    assert outline.height == pytest.approx(0.5 * (220 - 38 - 16))


def test_histogram_and_bar_edges_are_dark() -> None:
    """FR-STAT-001, FR-STAT-005: the bars' edges are the screen's ink, not the faint axis colour."""
    histogram = _shapes(PlotData(plot_type=PlotType.HISTOGRAM, x_name="xs", x=XS))
    bars = _shapes(PlotData(plot_type=PlotType.BAR, x_name="c", x=("a", "b", "a")))
    for shapes in (histogram, bars):
        edges = [shape for shape in shapes if isinstance(shape, Box)]
        assert edges
        assert all(edge.stroke.colour == "ink" for edge in edges)


def test_ticks_are_about_ten_or_the_spacing_typed() -> None:
    """FR-STAT-007: R8-C5's window 0.3 to 8.7 is ticked every 1; a spacing that gives too few
    or too many ticks is not used."""
    assert axis_step(None, 0.3, 8.7) == 1
    assert axis_ticks(None, 0.3, 8.7) == (1, 2, 3, 4, 5, 6, 7, 8)
    assert axis_ticks(2.0, 0.3, 8.7) == (2, 4, 6, 8)
    assert axis_step(100.0, 0.3, 8.7) == 1  # one tick at most: automatic
    assert axis_step(0.01, 0.3, 8.7) == 1  # 840 ticks: automatic
    assert axis_ticks(0.1, 0.0, 0.3) == (0, 0.1, 0.2, 0.3)


def test_which_axis_values_a_plot_offers() -> None:
    """FR-STAT-007: both axes' ends and first tick on a scatter plot; the x axis's only on a
    one-variable plot; a histogram's y axis starts at 0; none on category axes."""
    scatter = PlotData(plot_type=PlotType.SCATTER, x_name="xs", x=XS, y_name="ys", y=XS)
    assert set(axis_labels(scatter, 320, 220)) == {
        "xmin",
        "xmax",
        "xscale",
        "ymin",
        "ymax",
        "yscale",
    }
    box = PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS)
    labels = axis_labels(box, 320, 220)
    assert set(labels) == {"xmin", "xmax", "xscale"}
    assert (labels["xmin"].text, labels["xmax"].text) == ("0.3", "8.7")
    histogram = replace(box, plot_type=PlotType.HISTOGRAM)
    assert set(axis_labels(histogram, 320, 220)) == {"xmin", "xmax", "xscale", "ymax", "yscale"}
    categories = PlotData(plot_type=PlotType.BAR, x_name="c", x=("a", "b"))
    assert axis_labels(categories, 320, 220) == {}
    assert axis_window(box, 320, 220) == pytest.approx((0.3, 8.7, 0, 1))


def test_the_value_being_typed_over_is_not_drawn() -> None:
    box = PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS)
    texts = [shape.text for shape in _shapes(box) if isinstance(shape, Label)]
    assert "8.7" in texts
    hidden = [
        shape.text
        for shape in _shapes(replace(box, hidden_label="xmax"))
        if isinstance(shape, Label)
    ]
    assert "8.7" not in hidden


def test_tick_values_leave_room_for_the_ends_and_each_other() -> None:
    data = PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS)
    labels = [
        shape
        for shape in _shapes(data, 200, 160)
        if isinstance(shape, Label) and shape.size == 10 and not shape.text.startswith("Q")
    ]
    spans = sorted(
        (
            label.x
            - (len(label.text) * 6.2 + 4) * {"left": 0, "centre": 0.5, "right": 1}[label.align],
            label.x
            + (len(label.text) * 6.2 + 4) * {"left": 1, "centre": 0.5, "right": 0}[label.align],
        )
        for label in labels
        if label.text.replace(".", "").isdigit()
    )
    assert all(b[0] >= a[1] for a, b in itertools.pairwise(spans))


def test_several_x_lists_stack_one_box_plot_each_on_one_axis() -> None:
    """FR-STAT-006: Add X Variable puts a second box plot under the first, in its own colour,
    on an x axis that covers both lists; each is named beside it."""
    data = PlotData(
        plot_type=PlotType.BOX,
        x_name="xs",
        x=XS,
        more_x=(("zs", ZS),),
        stacked_names=("xs", "zs"),
    )
    shapes = _shapes(data)
    boxes = [shape for shape in shapes if isinstance(shape, Box)]
    assert len(boxes) == 2
    assert boxes[0].y + boxes[0].height < boxes[1].y  # the first on top
    fills = [shape for shape in shapes if isinstance(shape, Fill) and shape.opacity < 1]
    assert [fill.colour for fill in fills] == ["curve1", "curve4"]
    names = [shape.text for shape in shapes if isinstance(shape, Label)]
    assert "xs" in names
    assert "zs" in names
    assert any(isinstance(shape, Dots) for shape in shapes)  # zs's 30 is an outlier
    xmin, xmax, _, _ = axis_window(data, 320, 220)
    assert xmin < 1
    assert xmax > 30


def test_several_x_lists_stack_dot_plots_and_keep_which_list_each_point_is_of() -> None:
    data = PlotData(plot_type=PlotType.DOT, x_name="xs", x=XS, more_x=(("zs", ZS),))
    points = dot_points(data, 320, 220)
    assert {point.series for point in points} == {0, 1}
    first = [point for point in points if point.series == 0]
    second = [point for point in points if point.series == 1]
    assert max(p.screen_y for p in first) < min(p.screen_y for p in second)
    dots = [shape for shape in _shapes(data) if isinstance(shape, Dots) and shape.size == 7]
    assert [dot.colour for dot in dots] == ["curve1", "curve4"]


def test_stacked_plots_name_each_list_upwards_at_the_left_and_the_axis_has_a_legend() -> None:
    """FR-STAT-006 (emulator run 9, R9-H2): each band's list name is written upwards at the
    left, level with its plot; the axis's box is a legend, a dot of each colour then its name;
    each box is half as tall as its band."""
    data = PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS, more_x=(("zs", ZS),))
    shapes = _shapes(data, 320, 220)
    names = [s for s in shapes if isinstance(s, Label) and s.rotate and s.text in ("xs", "zs")]
    assert [name.text for name in names] == ["xs", "zs"]
    assert names[0].x < 48
    assert names[0].y < names[1].y
    legend = [s for s in shapes if isinstance(s, Dots) and s.size == 8]
    assert [dot.colour for dot in legend] == ["curve1", "curve4"]
    assert not any(isinstance(s, Label) and s.text == "xs, zs" for s in shapes)
    boxes = [s for s in shapes if isinstance(s, Box)]
    band = (220 - 38 - 16) / 2
    assert all(box.height == pytest.approx(band / 2) for box in boxes)


def test_outliers_are_circles_of_the_plots_colour_with_a_dark_edge() -> None:
    """R9-H10: `zs`'s 30 is drawn in the box's own colour, edged in the ink colour."""
    data = PlotData(plot_type=PlotType.BOX, x_name="zs", x=ZS, x_colours=("curve4",))
    dots = [shape for shape in _shapes(data) if isinstance(shape, Dots)]
    assert [(dot.colour, len(dot.points)) for dot in dots] == [("ink", 1), ("curve4", 1)]
    assert dots[0].size > dots[1].size
    (fill,) = [shape for shape in _shapes(data) if isinstance(shape, Fill)]
    assert fill.colour == "curve4"


def test_several_x_lists_draw_stacked_histograms() -> None:
    """R9-H3: Histogram is live with two X lists; CASSim stacks a histogram for each."""
    data = PlotData(plot_type=PlotType.HISTOGRAM, x_name="xs", x=XS, more_x=(("zs", ZS),))
    fills = [shape for shape in _shapes(data) if isinstance(shape, Fill)]
    assert {fill.colour for fill in fills} == {"curve1", "curve4"}
    xs_top = min(y for fill in fills if fill.colour == "curve1" for _, y in fill.points)
    zs_top = min(y for fill in fills if fill.colour == "curve4" for _, y in fill.points)
    assert xs_top < zs_top


def test_several_y_lists_are_scatter_plots_in_their_own_colours() -> None:
    """FR-STAT-006: Add Y Variable draws another scatter plot against the same X list, in its
    colour, on a window that holds both; each has its own regression line."""
    data = PlotData(
        plot_type=PlotType.SCATTER,
        x_name="xs",
        x=XS,
        y_name="ys",
        y=(3.0, 4.0, 6.0, 7.0, 9.0, 11.0, 12.0, 15.0),
        more_y=(("zs", ZS),),
        regression=((1.0, 2.0), (8.0, 14.0)),
        regression_label="y = a",
        more_regressions=((((1.0, 2.0), (8.0, 13.0)), "y = b"),),
    )
    points = scatter_points(data, 320, 220)
    assert len(points) == 16  # zs's ninth value has no x
    assert {point.series for point in points} == {0, 1}
    shapes = _shapes(data)
    dots = [shape for shape in shapes if isinstance(shape, Dots)]
    assert [dot.colour for dot in dots] == ["curve1", "curve4"]
    lines = [shape for shape in shapes if isinstance(shape, Polyline)]
    assert [line.stroke.colour for line in lines] == ["curve2", "curve4"]
    texts = [shape.text for shape in shapes if isinstance(shape, Label)]
    assert "ys: y = a" in texts  # the first says whose it is too (TIN25)
    assert "zs: y = b" in texts
    _, _, ymin, ymax = axis_window(data, 320, 220)
    assert ymin <= 2
    assert ymax >= 15


def test_larger_text_leaves_more_room_under_the_plot() -> None:
    """On a touch screen the axis values and the axis's box are larger (Simon's phone)."""
    data = PlotData(plot_type=PlotType.BOX, x_name="xs", x=XS)
    plain = axis_labels(data, 320, 220)["xmin"]
    large = axis_labels(replace(data, text_scale=1.4), 320, 220)["xmin"]
    assert large.y < plain.y
