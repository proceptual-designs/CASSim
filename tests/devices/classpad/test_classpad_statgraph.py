"""Cauchy's Statistics graphs (slice 8g): Set StatGraphs, the draw button, Set Interval, the
graph under the Stat Editor and a regression's curve (FR-STAT-001, FR-STAT-005).

The settings, window and looks follow the ClassPad II user's guide and How Do I book where they
say, and are a guess elsewhere; the emulator checks are rows AH in the evidence repository's
simulator-todo.
"""

from __future__ import annotations

import json
from fractions import Fraction
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_statistics import app_key, asyncio_load, run

from cassim.devices.classpad import statgraph as graphs
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.ui.app import STAT_APP, ClassPadApp
from cassim.graph.scene import Box, Dots, Fill, Polyline, Segments


def columns(**lists: list[int]) -> graphs.Columns:
    return {name: [Fraction(v) for v in values] for name, values in lists.items()}


def shapes(scene: Any) -> list[Any]:
    return list(scene.layer("curves").shapes)


# ---- the model --------------------------------------------------------------------------------


def test_statgraph1_draws_list1_against_list2_by_default() -> None:
    found = graphs.default_graphs()
    assert len(found) == graphs.GRAPHS
    assert [g.draw for g in found] == [True] + [False] * 8
    assert (found[0].kind, found[0].xlist, found[0].ylist, found[0].mark) == (
        "Scatter", "list1", "list2", "square",
    )  # fmt: skip


def test_set_statgraphs_fields_and_their_values() -> None:
    graph = graphs.StatGraph(draw=True, kind=graphs.HISTOGRAM, xlist="list3")
    fields = graphs.setting_fields(graph, 2, model.LISTS)
    assert [f.label for f in fields] == [
        "StatGraph", "Draw", "Type", "XList", "YList", "Freq", "Mark", "Show Outliers",
    ]  # fmt: skip
    assert [t for t, _ in fields[2].choices] == list(graphs.TYPES)
    # check 5 AH1: Mark's list reads square, cross, large dot, dot
    assert [label for _, label in fields[6].choices] == ["square", "cross", "large dot", "dot"]
    values = graphs.setting_values(graph, 2, model.LISTS)
    assert (values["graph"], values["draw"], values["kind"], values["xlist"]) == (
        "2", "On", "Histogram", "list3",
    )  # fmt: skip
    changed = graphs.apply_setting(graph, {**values, "draw": "Off", "outliers": "1"})
    assert (changed.draw, changed.outliers, changed.kind) == (False, True, "Histogram")


def test_gather_takes_the_graphs_set_to_draw_and_checks_their_lists() -> None:
    data = columns(list1=[1, 2, 3], list2=[4, 5, 6], list3=[1, 2])
    drawn = graphs.gather(graphs.default_graphs(), data)
    assert [(d.number, d.xs, d.ys) for d in drawn] == [(1, (1.0, 2.0, 3.0), (4.0, 5.0, 6.0))]
    uneven = [graphs.StatGraph(draw=True, freq="list3")]
    with pytest.raises(ValueError, match="Invalid Dimension"):
        graphs.gather(uneven, data)
    missing = [graphs.StatGraph(draw=True, xlist="list5")]
    with pytest.raises(ValueError, match="Invalid data type"):
        graphs.gather(missing, data)
    weighted = [graphs.StatGraph(draw=True, kind=graphs.MED_BOX, freq="list3", xlist="list3")]
    assert graphs.gather(weighted, data)[0].xs == (1.0, 2.0, 2.0)  # 1 once, 2 twice


def test_drawing_errors_use_the_devices_words() -> None:
    """Check 5 AH6: every StatGraph off is "No Stat Graphs Selected"; an empty list is
    "Invalid Dimension"; a Scatter of lists of different lengths draws up to the shorter, with
    no error (FR-STAT-005)."""
    data = columns(list1=list(range(1, 21)), list2=[2, 4, 5, 9], list6=[])
    with pytest.raises(ValueError, match=r"^No Stat Graphs Selected$"):
        graphs.gather([graphs.StatGraph()], data)
    empty = graphs.StatGraph(draw=True, kind=graphs.NP_PLOT, xlist="list6")
    with pytest.raises(ValueError, match=r"^Invalid Dimension$"):
        graphs.gather([empty], data)
    with pytest.raises(ValueError, match=r"^Invalid Dimension$"):
        graphs.gather([graphs.StatGraph(draw=True, ylist="list6")], data)
    (drawn,) = graphs.gather([graphs.StatGraph(draw=True)], data)
    assert (drawn.xs, drawn.ys) == ((1.0, 2.0, 3.0, 4.0), (2.0, 4.0, 5.0, 9.0))


def test_a_scatter_marks_each_point_inside_the_auto_window() -> None:
    data = columns(list1=[1, 2, 3, 4], list2=[2, 4, 5, 9])
    plot = graphs.Plot(graphs.gather(graphs.default_graphs(), data))
    scene = plot.scene(300, 200)
    assert plot.window is not None
    assert plot.window.x_min < 1
    assert plot.window.x_max > 4
    assert plot.window.y_min < 2
    assert plot.window.y_max > 9
    (marks,) = shapes(scene)
    assert isinstance(marks, Dots)
    assert marks.marker == "square"
    assert marks.colour == "curve1"
    assert all(0 < x < 300 and 0 < y < 200 for x, y in marks.points)
    assert scene.layer("axes") is not None


def test_the_auto_window_reaches_10_percent_of_x_and_20_percent_of_y_past_the_data() -> None:
    """Check 5 AH3: list1 1…4 against 2, 4, 5, 9 gives View Window x 0.7 to 4.3 and y 0.6 to
    10.4, scale 1 each; a histogram of 1…20 stands on y = 0 with 20% of its tallest bar below
    and above it (shot C5-AH4-histogram-drawn) (FR-STAT-005)."""
    data = columns(list1=[1, 2, 3, 4], list2=[2, 4, 5, 9])
    window, scales = graphs.auto_window(graphs.gather(graphs.default_graphs(), data), {})
    assert (window.x_min, window.x_max) == pytest.approx((0.7, 4.3))
    assert (window.y_min, window.y_max) == pytest.approx((0.6, 10.4))
    assert (scales.x, scales.y) == (1, 1)
    bars = graphs.gather(
        [graphs.StatGraph(draw=True, kind=graphs.HISTOGRAM)], columns(list1=list(range(1, 21)))
    )
    window, _ = graphs.auto_window(bars, {1: graphs.Interval(1, 2.12)})
    assert (window.y_min, window.y_max) == pytest.approx((-0.6, 3.6))


def test_xyline_joins_the_points_in_list_order() -> None:
    data = columns(list1=[3, 1, 2], list2=[1, 2, 3])
    graph = graphs.StatGraph(draw=True, kind=graphs.XY_LINE, mark="cross")
    found = shapes(graphs.Plot(graphs.gather([graph], data)).scene(300, 200))
    line, marks = found
    assert isinstance(line, Polyline)
    assert isinstance(marks, Dots)
    assert line.points == marks.points
    assert marks.marker == "cross"


def test_a_histogram_counts_each_interval_from_hstart() -> None:
    data = columns(list1=[1, 2, 2, 3, 7])
    graph = graphs.StatGraph(draw=True, kind=graphs.HISTOGRAM)
    drawn = graphs.gather([graph], data)
    interval = graphs.Interval(0, 2)
    assert graphs.bar_bins(drawn[0].xs, interval) == [(0, 2, 1), (2, 4, 3), (4, 6, 0), (6, 8, 1)]
    plot = graphs.Plot(drawn, {1: interval})
    found = shapes(plot.scene(300, 200))
    bars = [s for s in found if isinstance(s, Fill)]
    assert len(bars) == 3  # the empty interval has no bar
    assert len([s for s in found if isinstance(s, Box)]) == 3
    assert plot.window is not None
    assert plot.window.y_min < 0 < plot.window.y_max


@pytest.mark.parametrize(
    ("low", "high", "start", "step", "bars"),
    [
        (1, 10, 1, 1, 10),
        (1, 20, 0, 2, 11),
        (50, 79, 50, 5, 6),
        (45, 96, 40, 10, 6),
        (0, 1000, 0, 100, 11),
    ],
)
def test_the_default_interval_is_a_round_step(
    low: int, high: int, start: float, step: float, bars: int
) -> None:
    """CASSim's own rule, not the device's (Simon, 2026-12-25; check 6 AP14; FR-STAT-005)."""
    values = [float(v) for v in range(low, high + 1)]
    interval = graphs.default_interval(values)
    assert interval == graphs.Interval(start, step)
    found = graphs.bar_bins(values, interval)
    assert len(found) == bars
    assert sum(count for *_, count in found) == len(values)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([5.0], (5, 1)),
        ([0.0, 3.0], (0, 1)),  # whole numbers: never less than 1
        ([0.1, 0.4, 1.1], (0.1, 0.1)),  # a tenth of the range exactly, with no float slip
        ([0.3, 2.3], (0.2, 0.2)),
        ([-7.5, 42.5], (-10, 5)),
        ([0.0001, 0.0002], (0.0001, 0.00001)),
    ],
)
def test_the_default_interval_of_decimals(
    values: list[float], expected: tuple[float, float]
) -> None:
    interval = graphs.default_interval(values)
    assert (interval.start, interval.step) == pytest.approx(expected, rel=1e-12)


def test_a_med_box_uses_the_school_quartiles_and_can_show_outliers() -> None:
    assert graphs.five_numbers([1, 4, 9, 16, 25, 36, 49, 64]) == (1, 6.5, 20.5, 42.5, 64)
    data = columns(list1=[1, 2, 3, 4, 5, 40])
    plain = graphs.StatGraph(draw=True, kind=graphs.MED_BOX)
    found = shapes(graphs.Plot(graphs.gather([plain], data)).scene(300, 200))
    assert [type(s) for s in found] == [Box, Segments]
    whisker_end = max(x for x, _ in found[1].points)
    shown = graphs.StatGraph(draw=True, kind=graphs.MED_BOX, outliers=True)
    found = shapes(graphs.Plot(graphs.gather([shown], data)).scene(300, 200))
    assert [type(s) for s in found] == [Box, Segments, Dots]  # 40 is past the fence
    assert max(x for x, _ in found[1].points) < whisker_end


def test_a_med_box_with_a_scatter_sits_at_the_top_above_its_points() -> None:
    """Check 5 AH8: a MedBox drawn with a Scatter sits near the top of the window, above the
    scatter's points; the window is the scatter's (FR-STAT-005)."""
    data = columns(list1=[1, 2, 3, 4, 5, 40], list2=[2, 3, 4, 5], list3=[2, 3, 4, 5])
    box = graphs.StatGraph(draw=True, kind=graphs.MED_BOX)
    scatter = graphs.StatGraph(draw=True, xlist="list2", ylist="list3")
    plot = graphs.Plot(graphs.gather([box, scatter], data))
    found = shapes(plot.scene(300, 200))
    assert plot.window is not None
    assert (plot.window.y_min, plot.window.y_max) == pytest.approx((1.4, 5.6))
    frame, _lines, marks = found
    assert isinstance(frame, Box)
    assert isinstance(marks, Dots)
    assert frame.y + frame.height < min(y for _, y in marks.points)  # above every point
    assert frame.y + frame.height < 20  # in the top tenth


def test_npplot_ndist_and_broken_draw() -> None:
    data = columns(list1=[1, 2, 2, 3, 4, 6])
    for kind, wanted in ((graphs.NP_PLOT, Dots), (graphs.N_DIST, Polyline)):
        graph = graphs.StatGraph(draw=True, kind=kind)
        found = shapes(graphs.Plot(graphs.gather([graph], data)).scene(300, 200))
        assert found
        assert isinstance(found[0], wanted)
    broken = graphs.StatGraph(draw=True, kind=graphs.BROKEN)
    plot = graphs.Plot(graphs.gather([broken], data), {1: graphs.Interval(0, 2)})
    line, _dots = shapes(plot.scene(300, 200))
    assert isinstance(line, Polyline)
    assert len(line.points) == 5  # four bars' tops, then down to 0


def test_broken_ends_with_a_segment_down_to_0_after_the_last_bar() -> None:
    """Check 5 AH5: Broken for 1…20 marks the nine bars' tops at their middles and ends at 0
    in the middle of the next bar; the window, as a histogram's, holds that bar too
    (FR-STAT-005)."""
    data = columns(list1=list(range(1, 21)))
    broken = graphs.StatGraph(draw=True, kind=graphs.BROKEN)
    plot = graphs.Plot(graphs.gather([broken], data), {1: graphs.Interval(1, 2.12)})
    line, _dots = shapes(plot.scene(300, 200))
    window = plot.window
    assert window is not None
    assert (window.x_min, window.x_max) == pytest.approx((-1.12, 24.32))
    model_points = [
        (
            window.x_min + x * (window.x_max - window.x_min) / 300,
            window.y_max - y * (window.y_max - window.y_min) / 200,
        )
        for x, y in line.points
    ]
    assert [round(y, 6) for _, y in model_points] == [3, 2, 2, 2, 2, 2, 2, 2, 3, 0]
    assert model_points[0][0] == pytest.approx(2.06)
    assert model_points[-1][0] == pytest.approx(1 + 9.5 * 2.12)


def test_each_statgraph_has_its_own_colour() -> None:
    assert [graphs.colour(n) for n in (1, 2, 5, 6)] == ["curve1", "curve2", "curve5", "curve1"]


def test_a_statgraph_round_trips_through_the_document() -> None:
    graph = graphs.StatGraph(draw=True, kind=graphs.MED_BOX, outliers=True, mark="dot")
    assert graphs.StatGraph.from_dict(graph.to_dict()) == graph
    odd = graphs.StatGraph.from_dict({"kind": "Pie", "mark": "star", "draw": "yes"})
    assert (odd.kind, odd.mark, odd.draw) == ("Scatter", "square", False)


def test_setgraph_menu_has_its_actions() -> None:
    labels = {c.label: c.action for c in model.SETGRAPH_MENU}
    assert labels["Setting..."] == "graph_setting"
    assert labels["StatGraph9"] == "graph_toggle:9"
    assert labels["Graph Function"] == ""  # not built yet: greyed


def test_a_regression_report_keeps_its_curve() -> None:
    xs = [Fraction(v) for v in (1, 2, 3, 4)]
    report = model.regression("Linear Reg", xs, [2 * x + 1 for x in xs])
    assert report.curve is not None
    assert report.curve(10) == pytest.approx(21)


# ---- the app ------------------------------------------------------------------------------------


def stat_app(*lines: str, view: str = "") -> ClassPadApp:
    app = started()
    if view:
        app.cassim_action(f"view:{view}")
    for line in lines:
        type_entry(app, line)
    app.show_app(STAT_APP)
    run(app)
    return app


def test_the_draw_button_draws_statgraph1_under_the_editor() -> None:
    app = stat_app("{1,2,3}=>list1", "{2,4,8}=>list2")
    tools = {tool.label: tool for tool in app.stat.tools()}
    assert tools["Draw stat graph"].act is not None
    assert tools["Set StatGraphs"].act is not None
    app.stat.draw_graphs()
    assert app.stat.plot is not None
    assert app.stat.graph_box.visible
    assert app.stat.graph_stack.controls  # a canvas for each layer
    assert "Close graph" in {tool.label for tool in app.stat.tools()}
    assert app.stat.computer_key("Escape")
    assert app.stat.plot is None
    assert not app.stat.graph_box.visible


def test_drawing_with_no_data_is_an_error() -> None:
    app = stat_app()
    app.stat.draw_graphs()
    shell: Any = app.shell
    assert shell.notices[-1][0] == "ERROR!"
    assert app.stat.plot is None


def test_setgraph_ticks_a_statgraph_on_and_off() -> None:
    app = stat_app()
    app.stat.menu("graph_toggle:2")
    assert app.stat.graphs[1].draw
    labels = [getattr(c, "content", "") for c in app.stat.setgraph_menu.controls]
    assert "☑ StatGraph2" in labels
    assert "☑ StatGraph1" in labels
    assert "☐ StatGraph3" in labels
    app.stat.menu("graph_toggle:2")
    assert not app.stat.graphs[1].draw


def test_set_statgraphs_in_computer_view_keeps_each_tabs_changes() -> None:
    app = stat_app("{1,2,2,3}=>list1")
    app.stat.menu("graph_setting")
    page: Any = app.page
    dialog = page.dialogs[-1]
    boxes = {box.label: box for box in dialog.content.controls if hasattr(box, "label")}
    boxes["Type"].value = graphs.HISTOGRAM
    boxes["Type"].on_select(None)
    boxes["StatGraph"].value = "2"  # to StatGraph2's tab: its own settings come back
    boxes["StatGraph"].on_select(None)
    assert boxes["Type"].value == graphs.SCATTER
    assert boxes["Draw"].value == "Off"
    boxes["Draw"].value = "On"
    boxes["Draw"].on_select(None)
    dialog.actions[-1].on_click(None)
    assert app.stat.graphs[0].kind == graphs.HISTOGRAM
    assert app.stat.graphs[1].draw
    app.stat.menu("graph_toggle:2")  # StatGraph2 off again
    app.stat.draw_graphs()  # a histogram asks Set Interval first
    interval = page.dialogs[-1]
    assert interval.title.value == graphs.INTERVAL_TITLE
    start, step = (box for box in interval.content.controls if hasattr(box, "label"))
    assert (start.label, start.value) == ("HStart", "1")
    step.value = "1"
    interval.actions[-1].on_click(None)
    assert app.stat.plot is not None
    assert app.stat.plot.intervals == {1: graphs.Interval(1, 1)}


def test_set_interval_refuses_a_step_of_zero() -> None:
    app = stat_app("{1,2,3}=>list1")
    app.stat.graphs[0].kind = graphs.HISTOGRAM
    app.stat.draw_graphs()
    page: Any = app.page
    interval = page.dialogs[-1]
    _, step = (box for box in interval.content.controls if hasattr(box, "label"))
    step.value = "0"
    interval.actions[-1].on_click(None)
    assert app.stat.plot is None
    assert interval.content.controls[-1].value == "Invalid data"


def test_a_regressions_ok_draws_its_curve_over_the_data() -> None:
    app = stat_app("{1,2,3,4}=>list1", "{3,5,7,9}=>list2")
    app.stat.open_calc("Linear Reg")
    page: Any = app.page
    page.dialogs[-1].actions[-1].on_click(None)
    run(app)
    assert app.stat.report is not None
    assert app.stat.plot is None
    app.stat.close_report()
    plot = app.stat.plot
    assert plot is not None
    assert plot.curve is not None
    assert plot.curve(10) == pytest.approx(21)
    found = shapes(plot.scene(300, 200))
    assert isinstance(found[0], Dots)
    assert isinstance(found[-1], Polyline)


def test_a_regressions_ok_draws_the_statgraphs_lists_not_its_own() -> None:
    """Check 5 AH7: after a regression of list4 and list5, OK draws StatGraph1 (list1 against
    list2), so an empty list1 is Invalid Dimension and nothing is drawn (FR-STAT-005)."""
    app = stat_app("{1,2,3,4}=>list4", "{3,5,7,9}=>list5")
    app.stat.open_calc("Linear Reg")
    page: Any = app.page
    dialog = page.dialogs[-1]
    boxes = {box.label: box for box in dialog.content.controls if hasattr(box, "label")}
    boxes["XList"].value, boxes["YList"].value = "list4", "list5"
    dialog.actions[-1].on_click(None)
    run(app)
    assert app.stat.report is not None
    app.stat.close_report()
    assert app.stat.plot is None
    shell: Any = app.shell
    assert shell.notices[-1] == ("ERROR!", "Invalid Dimension")


def test_previous_reg_draws_the_last_regressions_curve_with_the_statgraphs() -> None:
    """Check 5 AH5, AH6 and AH10: a regression ticks SetGraph's Previous Reg; while it is
    ticked the draw button draws the curve with the StatGraphs, alone and with no error when
    every StatGraph is off; unticked, it is not drawn (FR-STAT-005)."""
    app = stat_app("{1,2,3,4}=>list1", "{3,5,7,9}=>list2")
    labels = [getattr(c, "content", "") for c in app.stat.setgraph_menu.controls]
    assert "☐ Previous Reg" in labels
    app.stat.open_calc("Linear Reg")
    page: Any = app.page
    page.dialogs[-1].actions[-1].on_click(None)
    run(app)
    app.stat.close_report()
    labels = [getattr(c, "content", "") for c in app.stat.setgraph_menu.controls]
    assert "☑ Previous Reg" in labels
    app.stat.graphs[0].kind = graphs.N_DIST
    app.stat.draw_graphs()
    plot = app.stat.plot
    assert isinstance(plot, graphs.Plot)
    assert plot.curve is not None
    assert plot.curve(10) == pytest.approx(21)
    assert plot.drawn[0].graph.kind == graphs.N_DIST
    plot.scene(300, 200)
    app.stat.menu("graph_toggle:1")  # every StatGraph off: the curve alone
    app.stat.draw_graphs()
    assert isinstance(app.stat.plot, graphs.Plot)
    assert app.stat.plot.drawn == []
    assert app.stat.plot.curve is not None
    assert plot.window is not None  # the N-dist graph's, kept (check 6 AP19)
    assert app.stat.plot.window == plot.window
    app.stat.menu("previous_reg")
    labels = [getattr(c, "content", "") for c in app.stat.setgraph_menu.controls]
    assert "☐ Previous Reg" in labels
    app.stat.close_graph()
    app.stat.draw_graphs()
    shell: Any = app.shell
    assert shell.notices[-1] == ("ERROR!", "No Stat Graphs Selected")
    assert app.stat.plot is None
    app.stat.menu("graph_toggle:1")
    app.stat.draw_graphs()
    assert isinstance(app.stat.plot, graphs.Plot)
    assert app.stat.plot.curve is None


def test_handheld_set_statgraphs_and_set_interval_are_on_the_screen() -> None:
    app = stat_app("{1,2,2,3,5}=>list1", view="handheld")
    form: Any = app.stat.open_setting()
    assert form is app.screen_form
    assert form.title == graphs.SET_TITLE
    form.set("kind", graphs.MED_BOX)
    form.set("graph", "3")  # StatGraph3's tab
    assert form.values["kind"] == graphs.SCATTER
    form.set("graph", "1")
    assert form.values["kind"] == graphs.MED_BOX  # what was chosen on its tab came back
    form.on_press("OK")
    assert app.stat.graphs[0].kind == graphs.MED_BOX
    app.stat.draw_graphs()
    assert app.stat.plot is not None
    assert app.stat.graph_box.visible
    app.press(app_key("esc"))
    assert app.stat.plot is not None  # Esc leaves it (check 5 AH9): its ✕ closes it
    app.stat.close_graph()
    app.stat.graphs[0].kind = graphs.HISTOGRAM
    form = app.stat.draw_graphs()
    assert form is app.screen_form
    assert form.title == graphs.INTERVAL_TITLE
    form.on_press("OK")
    assert app.stat.plot is not None


def test_the_statgraphs_are_kept_in_the_document() -> None:
    app = stat_app()
    assert "graphs" not in json.loads(app._dump("Data")).get("statistics", {})  # the defaults
    app.stat.graphs[2] = graphs.StatGraph(draw=True, kind=graphs.N_DIST, xlist="list3")
    text = app._dump("Data")
    again = started({})
    asyncio_load(again, text)
    assert again.stat.graphs[2] == app.stat.graphs[2]
    assert again.stat.graphs[0] == graphs.StatGraph(draw=True)


def test_a_power_regression_curve_left_of_zero_is_not_drawn_there() -> None:
    """Review fix: a*x^b is complex for x < 0, inside the padded Auto window; it draws nothing
    there instead of raising out of the scene (FR-STAT-005)."""
    xs = [Fraction(v) for v in (1, 2, 5, 10, 20, 50)]
    ys = [Fraction(v) for v in (3, 5, 9, 14, 22, 37)]
    report = model.regression("Power Reg", xs, ys)
    data = {"list1": xs, "list2": ys}
    plot = graphs.Plot(graphs.gather([graphs.StatGraph(draw=True)], data), curve=report.curve)
    found = shapes(plot.scene(300, 200))
    assert plot.window is not None
    assert plot.window.x_min < 0
    assert isinstance(found[-1], Polyline)
    assert shapes(plot.scene(300, 200))  # and again: a later refresh works too


def test_a_histogram_with_hstart_past_every_value_draws_no_bars() -> None:
    """Review fix: with HStart above every value there are no bars, and the window falls back
    to a default range instead of failing (FR-STAT-005)."""
    data = columns(list1=[1, 2, 3])
    for kind in (graphs.HISTOGRAM, graphs.BROKEN):
        graph = graphs.StatGraph(draw=True, kind=kind)
        plot = graphs.Plot(graphs.gather([graph], data), {1: graphs.Interval(10, 1)})
        assert shapes(plot.scene(300, 200)) == []
        assert plot.window is not None


def test_set_interval_writes_an_exponent_with_e_marker() -> None:
    """Review fix: Set Interval's boxes showed Python's `1e-07` (and rounded a tiny step to
    0); they write ᴇ, which the boxes read back (FR-STAT-005)."""
    fields = graphs.interval_fields(graphs.Interval(-2.5e12, 1.5e-7))
    assert [f.default for f in fields] == ["-2.5ᴇ12", "1.5ᴇ-7"]
    assert graphs.interval_fields(graphs.Interval(0, 2))[1].default == "2"
    assert model.number("1.5ᴇ-7") == Fraction(15, 10**8)


def window_close(app: ClassPadApp) -> Any:
    """The ✕ at the right of the screen's menu bar."""
    row: Any = app.device_menu_row.content
    return row.controls[-1]


def test_on_the_screen_esc_leaves_the_graph_and_its_x_closes_it() -> None:
    """ClassPad check 5 AH9 (FR-STAT-003): with the graph window active, Esc (the computer's
    and the soft key) does nothing; the menu bar's ✕, greyed without a graph, closes it."""
    from cassim.devices.classpad import keyboards as kb  # noqa: PLC0415

    app = stat_app("{1,2,3}=>list1", "{2,4,8}=>list2", view="handheld")
    assert window_close(app).on_click is None  # no graph: greyed
    app.stat.draw_graphs()
    assert app.stat.plot is not None
    assert app.stat.computer_key("Escape")
    assert app.stat.press(app_key(kb.ESC))
    assert app.stat.plot is not None
    window_close(app).on_click(None)
    assert app.stat.plot is None
    assert window_close(app).on_click is None
