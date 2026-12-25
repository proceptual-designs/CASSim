# Requirements traced here: FR-STAT-001, FR-STAT-003, FR-STAT-005, FR-STAT-006, FR-STAT-007
"""Data & Statistics: several lists on an axis, axis values typed over, undo of the page's own
changes, and the axis boxes (Simon's feedback, 2026-12-05)."""

from typing import cast

import pytest

from cassim.app.theme import DARK, LIGHT, contrast
from cassim.core.session import Session
from cassim.device.menu import MenuItem
from cassim.devices.nspire.pages import statistics_axis
from cassim.devices.nspire.pages.statistics import (
    Statistics,
    dump_statistics,
    load_statistics,
)
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.statistics_view import AXIS_TEXT_SIZE, StatisticsView
from cassim.graph.scene import Box
from cassim.stats.plots import PlotType


def _eval(session: Session, expression: str) -> None:
    result = session.eval(expression)
    assert result.error is None, result.error


def _page() -> tuple[AppState, Statistics]:
    state = AppState()
    state.run_action("add_page", "statistics")
    statistics = state.statistics
    assert statistics is not None
    session = cast("Session", statistics.session)
    _eval(session, "xs:={1,2,3,4,5,6,7,8}")
    _eval(session, "ys:={3,4,6,7,9,11,12,15}")
    _eval(session, "zs:={2,5,5,6,8,9,12,14,30}")
    _eval(session, 'cat:={"a","b","a"}')
    statistics.update()
    return state, statistics


def _item(menu: MenuItem, label: str) -> MenuItem:
    return next(item for item in menu.items if item.label == label)


def _plot_properties(state: AppState) -> MenuItem:
    state.menu = None
    state.run_action("open_menu", "menu_statistics")
    assert state.menu is not None
    return state.menu.root.items[1]


def test_add_x_variable_stacks_box_plots_and_remove_takes_the_last() -> None:
    """FR-STAT-006 (emulator run 9, R9-H1, H3, H4): Plot Properties > 5 Add X Variable with xs
    on the axis lists every list, xs too; zs is added under xs; Histogram and Add Y Variable stay
    live; 7 Remove X Variable takes zs, the list added last, at once."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("plot:Box Plot")
    add = _item(_plot_properties(state), "Add X variable")
    assert (add.key, add.action, add.arg, add.enabled) == (
        "5",
        "open_menu",
        "statistics_add_x",
        True,
    )
    state.menu = None
    state.run_action("open_menu", "statistics_add_x")
    assert state.menu is not None
    assert [item.label for item in state.menu.root.items] == ["cat", "xs", "ys", "zs"]
    state.menu = None
    state.run_action("statistics", "add-x:zs")
    assert statistics.x_names == ("xs", "zs")
    assert statistics.plot_type.value == "Box Plot"  # stays a box plot
    assert statistics.available_plot_types() == (
        statistics.plot_type.__class__("Dot Plot"),
        statistics.plot_type.__class__("Box Plot"),
        statistics.plot_type.__class__("Histogram"),
    )
    scene = statistics.scene(320, 220)
    assert sum(isinstance(s, Box) for layer in scene.layers for s in layer.shapes) == 2
    remove = _item(_plot_properties(state), "Remove X variable")
    assert (remove.key, remove.items, remove.arg) == ("7", (), "remove-x:#1")
    properties = _plot_properties(state)
    assert _item(properties, "Add Y variable").enabled
    assert not _item(properties, "Force categorical X").enabled
    state.menu = None
    state.run_action("statistics", remove.arg)  # zs, the last added, goes
    assert statistics.x_names == ("xs",)
    assert statistics.plot_type.value == "Box Plot"
    remove = _item(_plot_properties(state), "Remove X variable")
    assert (remove.items, remove.arg) == ((), "x:")


def test_add_x_variable_with_no_x_list_chooses_the_first() -> None:
    state, statistics = _page()
    add = _item(_plot_properties(state), "Add X variable")
    assert (add.arg, add.enabled) == ("statistics_x", True)
    state.menu = None
    state.run_action("statistics", "add-x:xs")
    assert statistics.x_names == ("xs",)


def test_several_x_lists_take_stacked_plot_types() -> None:
    _state, statistics = _page()
    statistics.perform("x:cat")
    assert not statistics.can_add_x()  # a category axis holds one list
    statistics.perform("x:xs")
    statistics.perform("plot:Normal Probability Plot")
    statistics.perform("add-x:zs")
    assert statistics.plot_type.value == "Dot Plot"  # a normal probability plot becomes dots
    statistics.perform("plot:Histogram")
    assert statistics.plot_type.value == "Histogram"  # live with two lists (R9-H3)
    statistics.perform("y:ys")  # a Y list makes it a scatter plot of the first X list
    assert statistics.x_names == ("xs",)


def test_add_y_variable_gives_another_scatter_plot_and_a_regression_each() -> None:
    """FR-STAT-006, FR-STAT-003: with xs and ys, Add Y Variable zs is a second scatter plot; a
    regression fits each Y list, the residuals are the first's (a guess, R9-H5)."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("y:ys")
    add = _item(_plot_properties(state), "Add Y variable")
    assert (add.key, add.arg, add.enabled) == ("8", "statistics_add_y", True)
    state.menu = None
    state.run_action("open_menu", "statistics_add_y")
    assert state.menu is not None
    assert [item.label for item in state.menu.root.items] == ["zs"]
    state.menu = None
    state.run_action("statistics", "add-y:zs")
    assert statistics.y_names == ("ys", "zs")
    points = statistics.plotted_points(320, 220)
    assert {point.series for point in points} == {0, 1}
    statistics.perform("regression:LinRegMx")
    statistics.perform("toggle-residual-squares")
    data = statistics.plot_data()
    assert data.regression
    assert data.regression_label
    ((line, label),) = data.more_regressions
    assert line
    assert label.startswith("y = ")
    assert data.residual_squares is not None
    remove = _item(_plot_properties(state), "Remove Y variable")
    assert [item.arg for item in remove.items] == ["remove-y:ys", "remove-y:zs"]


def test_a_point_of_an_added_list_drags_that_list() -> None:
    """FR-STAT-005 drag (R5-G1) on the second scatter plot changes zs, not ys."""
    _, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("y:ys")
    statistics.perform("add-y:zs")
    assert statistics.drag_expression(1, 2, 5.5, series=1) == "xs[2]:=2:zs[2]:=5.5"
    statistics.perform("y:")
    statistics.perform("plot:Dot Plot")
    statistics.perform("add-x:zs")
    assert statistics.drag_expression(2, 6.5, 0, series=1) == "zs[3]:=6.5"


def _context(state, target: str) -> list[tuple[str, str, bool]]:
    state.run_action("context_menu", f"statistics_context_{target}")
    assert state.menu is not None
    found = [(item.key, item.label, item.enabled) for item in state.menu.root.items]
    state.menu = None
    return found


def test_the_axis_boxes_and_the_plots_context_menus() -> None:
    """FR-STAT-006 (emulator run 9, R9-H6 and R9-FU-H6): the x axis's box has Force Categorical
    X, Remove X Variable and Zoom; the y axis's Add Y Variable, Force Categorical Y (not in
    CASSim yet, grey), Remove Y Variable and Zoom; a scatter plot's area has Zoom and Connect
    Data Points (run 11, R11-S3)."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("y:ys")
    assert _context(state, "x") == [
        ("1", "Force categorical X", True),
        ("2", "Remove X variable", True),
        ("3", "Zoom", True),
    ]
    assert _context(state, "y") == [
        ("1", "Add Y variable", True),
        ("2", "Force categorical Y", False),
        ("3", "Remove Y variable", True),
        ("4", "Zoom", True),
    ]
    assert _context(state, "plot") == [("1", "Zoom", True), ("2", "Connect data points", True)]
    assert _context(state, "point")[2:] == [("3", "Color", True)]
    state.run_action("context_menu", "statistics_context_x")
    assert state.menu is not None
    zoom = state.menu.root.items[2]
    assert [(item.key, item.label) for item in zoom.items] == [
        ("1", "Window settings…"),
        ("2", "Zoom - data"),
        ("3", "Zoom - in"),
        ("4", "Zoom - out"),
    ]


def test_a_deleted_added_list_leaves_the_axis() -> None:
    _, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("add-x:zs")
    _eval(cast("Session", statistics.session), "DelVar zs")
    statistics.update()
    assert statistics.x_names == ("xs",)
    _eval(cast("Session", statistics.session), "DelVar xs")
    statistics.update()
    assert statistics.x_names == ()


def test_added_lists_and_tick_spacings_are_saved() -> None:
    """FR-DOC-010: the page keeps its lists' names and its ticks' spacings, not their data."""
    _, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("add-x:zs")
    statistics.x_scale = 5.0
    saved = dump_statistics(statistics)
    assert saved["more_x"] == ["zs"]
    assert saved["x_scale"] == 5.0
    loaded = load_statistics(Statistics(statistics.session), saved)
    assert loaded.x_names == ("xs", "zs")
    assert loaded.x_scale == 5.0
    assert load_statistics(Statistics(statistics.session), {"x_scale": -1}).x_scale is None


def _typed(state: AppState, text: str) -> None:
    for character in text:
        state.run_action("insert", character)


def test_an_axis_end_is_picked_opened_and_typed_over() -> None:
    """FR-STAT-007: a click picks xmax, a second opens it showing 8.7, typing replaces it and
    Enter sets the window Window Settings shows; one undo step puts it back."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("plot:Box Plot")
    statistics.viewport_size = (320.0, 200.0)
    state.run_action("statistics", "axis_tap:xmax")
    assert statistics.axis_edit is not None
    assert not statistics.axis_edit.editing
    state.run_action("statistics", "axis_tap:xmax")
    assert statistics.axis_edit.editing
    assert statistics.axis_edit.text == "8.7"
    assert any(layer.name == "axis_edit" for layer in statistics.scene(320, 200).layers)
    _typed(state, "20")
    state.run_action("enter")
    assert statistics.axis_edit is None
    assert statistics.window is not None
    assert statistics.window[:2] == pytest.approx((0.3, 20.0))
    wizard = statistics.wizard("window")
    assert [field.default for field in wizard.fields] == ["0.3", "20"]
    state.run_action("undo")
    assert statistics.window is None
    state.run_action("redo")
    assert statistics.window is not None
    assert statistics.window[1] == 20


def test_a_tick_value_sets_the_spacing_and_tab_goes_round_the_ends() -> None:
    """FR-STAT-007: a tick value opens showing its axis's spacing; a bound past the other is
    refused and stays open; Esc drops what was typed."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("y:ys")
    statistics.viewport_size = (320.0, 220.0)
    state.run_action("statistics", "axis_tap:xscale")
    state.run_action("enter")  # Enter opens the picked value, as on Graphs
    assert statistics.axis_edit is not None
    assert statistics.axis_edit.text == "1"
    _typed(state, "2")
    state.run_action("tab")  # kept; the other tick value opens
    assert statistics.x_scale == 2
    assert statistics.axis_edit is not None
    assert statistics.axis_edit.name == "yscale"
    state.run_action("escape")
    state.run_action("statistics", "axis_tap:xmin")
    state.run_action("statistics", "axis_tap:xmin")
    _typed(state, "99")
    state.run_action("enter")
    assert statistics.axis_edit is not None
    assert statistics.axis_edit.editing
    assert statistics.window is None
    state.run_action("tab")  # Tab on the refused value: still refused; Esc lets it go
    state.run_action("escape")
    assert statistics.axis_edit is None
    state.run_action("statistics", "axis_tap:ymax")
    state.run_action("statistics", "axis_tap:ymax")
    _typed(state, "40")
    state.run_action("tab")  # clockwise round the ends, as on Graphs: ymax, then xmax
    assert statistics.axis_edit is not None
    assert statistics.axis_edit.name == "xmax"
    assert statistics.window is not None
    assert statistics.window[3] == 40
    state.run_action("statistics", "axis_tap:")  # a click off it lets it go
    assert statistics.axis_edit is None
    statistics.perform("zoom-data")
    assert statistics.window is None
    assert statistics.x_scale is None


def test_undo_takes_back_the_pages_own_changes_first() -> None:
    """ctrl+Z on a Data & Statistics page undoes its last view change (a variable, a plot
    type), and only then the page's insertion."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("plot:Box Plot")
    statistics.perform("add-x:zs")
    pages = len(state.document.problems[0].pages)
    state.run_action("undo")
    assert statistics.x_names == ("xs",)
    state.run_action("undo")
    assert statistics.plot_type.value == "Dot Plot"
    state.run_action("undo")
    assert statistics.x_names == ()
    assert len(state.document.problems[0].pages) == pages
    state.run_action("redo")
    assert statistics.x_names == ("xs",)
    # a run of wheel zooms is one step
    statistics.perform("zoom:320,200,0.5,100,100")
    statistics.perform("zoom:320,200,0.5,100,100")
    assert statistics.window is not None
    state.run_action("undo")
    assert statistics.window is None


def test_a_click_on_an_axis_value_picks_it_and_a_click_off_lets_go() -> None:
    _, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("plot:Box Plot")
    actions: list[tuple[str, str]] = []
    view = StatisticsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1)
    view.refresh(statistics, 320, 220)
    label = statistics.axis_labels()["xmax"]
    assert view.click_at(label.x - 6, label.y + 5)
    assert actions[-1] == ("statistics", "axis_tap:xmax")
    statistics_axis.tap(statistics, "xmax")  # what the state does with the action
    assert view.click_at(160, 60)
    assert actions[-1] == ("statistics", "axis_tap:")


def test_the_axis_boxes_read_well_on_every_theme() -> None:
    """Simon: the prompt was small and faint. It is 13-point text in the screen's text colour,
    in a box with a dark edge, and names every list on its axis: with several, as a legend of
    a dot of each list's colour before its name (emulator run 9, R9-H2)."""
    for theme in (DARK, LIGHT):
        assert contrast(theme.screen_text, theme.screen) >= 7
        assert contrast(theme.sheet_axis, theme.screen) >= 3
    _, statistics = _page()
    view = StatisticsView(LIGHT, lambda *_: None, lambda: 1)
    view.refresh(statistics, 320, 220)
    text = view.x_button.content
    assert getattr(text, "value", "") == "Click to add variable"
    assert getattr(text, "size", 0) == AXIS_TEXT_SIZE
    assert getattr(text, "color", "") != LIGHT.screen_text  # greyed until a list is chosen
    statistics.perform("x:xs")
    view.refresh(statistics, 320, 220)
    assert getattr(view.x_button.content, "color", "") == LIGHT.screen_text

    statistics.perform("add-x:zs")
    view.refresh(statistics, 320, 220)
    spans = getattr(view.x_button.content, "spans", None) or []
    assert [span.text for span in spans] == ["● ", "xs  ", "● ", "zs"]
    colours = [span.style.color for span in spans[::2]]
    assert colours == [view.colours[name] for name in statistics.x_colours()]
    assert colours[0] != colours[1]


def test_a_dot_plots_window_settings_has_xmin_and_xmax_only() -> None:
    """FR-STAT-007 (emulator run 9, R9-C4 and R9-H7): a dot plot of xs gives XMin 0.3 and XMax
    8.7, as a box plot does; with zs added the window covers both (-1.9 to 32.9)."""
    _, statistics = _page()
    statistics.perform("x:xs")
    wizard = statistics.wizard("window")
    assert [(field.label, field.default) for field in wizard.fields] == [
        ("XMin", "0.3"),
        ("XMax", "8.7"),
    ]
    statistics.perform("add-x:zs")
    assert [field.default for field in statistics.wizard("window").fields] == ["-1.9", "32.9"]
    assert statistics.finish_wizard("window", {"xmin": "0", "xmax": "10"}) == []
    assert statistics.window is not None
    assert statistics.window[:2] == (0.0, 10.0)


def test_a_list_keeps_the_colour_it_was_first_plotted_in() -> None:
    """FR-STAT-006 (emulator run 9, R9-H10, a guess at the rule): xs blue, zs beside it orange,
    and zs alone afterwards still orange."""
    _, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("add-x:zs")
    assert statistics.x_colours() == ("curve1", "curve4")
    statistics.perform("clear")
    statistics.perform("x:zs")
    statistics.perform("plot:Box Plot")
    assert statistics.x_colours() == ("curve4",)
    scene = statistics.scene(320, 220)
    assert any(
        getattr(shape, "colour", "") == "curve4" and hasattr(shape, "opacity")
        for layer in scene.layers
        for shape in layer.shapes
    )


def test_the_empty_plot_area_menu_changes_the_plot_type() -> None:
    """Simon's check (2026-12-13): a right-click beside a histogram's bars offered only Zoom and
    Connect data points; the other plot types are there too, as on the device (R11-S2)."""
    state, statistics = _page()
    statistics.perform("x:xs")
    statistics.perform("plot:Histogram")
    assert [label for _key, label, _on in _context(state, "plot")] == [
        "Dot Plot", "Box Plot", "Normal Probability Plot", "Scale", "Bin settings", "Zoom",
    ]  # fmt: skip
    state.run_action("context_menu", "statistics_context_plot")
    assert state.menu is not None
    box = next(item for item in state.menu.root.items if item.label == "Box Plot")
    state.menu = None  # as choosing the item does
    assert box.action == "statistics"
    state.run_action("statistics", box.arg)
    assert statistics.plot_type is PlotType.BOX


def _labels(state, target: str) -> list[str]:
    return [label for _key, label, _on in _context(state, target)]


def test_each_plots_context_menus_are_the_devices() -> None:
    """FR-STAT-006 (emulator run 11, R11-S1 to S4): the items that apply, numbered in turn."""
    state, statistics = _page()
    assert _labels(state, "x") == ["Add variable"]
    statistics.perform("x:xs")
    one = ["Force categorical X", "Add X variable", "Remove X variable", "Zoom"]
    others = ["Box Plot", "Histogram", "Normal Probability Plot"]
    assert _labels(state, "plot") == [*others, "Zoom"]
    assert _labels(state, "point") == [*others, "Zoom", "Color"]
    assert _labels(state, "x") == one
    assert _labels(state, "y") == ["Add variable", "Add Y summary list"]
    statistics.perform("plot:Histogram")
    assert _labels(state, "x") == one
    assert _labels(state, "y") == ["Add variable", "Add Y summary list", "Zoom"]
    statistics.perform("plot:Box Plot")
    statistics.perform("add-x:zs")
    assert _labels(state, "plot") == ["Dot Plot", "Histogram", "Extend box plot whiskers", "Zoom"]
    assert _labels(state, "x") == ["Add X variable", "Remove X variable", "Zoom"]
    assert _labels(state, "y") == ["Add variable"]


def test_a_summary_plots_y_axis() -> None:
    """FR-STAT-006 (R11-R1): its label chooses another summary list; Remove goes back to a
    histogram that counts."""
    state, statistics = _page()
    statistics.perform("x:xs")
    state.run_action("context_menu", "statistics_context_y")
    state.run_action("insert", "2")  # Add Y Summary List
    assert state.menu is not None
    assert "ys" in [item.label for item in state.menu.root.items]
    state.menu = None
    statistics.perform("summary:ys")
    assert _context(state, "y") == [
        ("1", "Force categorical Y", False),
        ("2", "Remove Y variable", True),
        ("3", "Add Y summary list", True),
        ("4", "Zoom", True),
    ]
    state.run_action("open_menu", "statistics_y")
    assert state.menu is not None
    choice = next(item for item in state.menu.root.items if item.label == "zs")
    state.menu = None
    state.run_action(choice.action, choice.arg)
    assert (statistics.summary_name, statistics.y_name) == ("zs", "")
    assert statistics.plot_type is PlotType.HISTOGRAM
    state.run_action("context_menu", "statistics_context_y")
    state.run_action("insert", "2")
    assert statistics.summary_name == ""
    assert statistics.plot_type is PlotType.HISTOGRAM
