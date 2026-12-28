"""Graph & Table's Summary Table, T-Fact, G-Plot and Built-In (FR-GRAPH-002, FR-GRAPH-005,
FR-CPD-003), against ClassPad check 6, AV12, AV14 and AV15."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_2d import key, last
from tests.devices.classpad.test_classpad_dynamic import settle
from tests.devices.classpad.test_classpad_traced import app_with

from cassim.devices.classpad import dynamic, menus
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import summary_table as model
from cassim.devices.classpad.ui.app import SUMMARY, ClassPadApp
from cassim.graph.sampling import Window
from cassim.graph.scene import Dots, Label, Marker

WINDOW = Window(-7.7, 7.7, -4.6, 4.6)
CUBIC = ("y=", "x^3-3x", "")


def table(function: Callable[[float], float]) -> model.Summary:
    return model.summary(function, WINDOW)


def test_the_emulators_cubic() -> None:
    """AV14."""
    found = table(lambda x: x**3 - 3 * x)
    middle = [place.cells for place in found.places[1:-1]]
    assert middle == [(-1, 0, -6, 2), (0, -3, 0, 0), (1, 0, 6, -2)]
    first, last = found.places[0], found.places[-1]
    assert (first.x, last.x) == (-7.7, 7.7)
    assert first.cells[1:] == pytest.approx((174.87, -46.2, -433.433))
    assert last.cells[1:] == pytest.approx((174.87, 46.2, 433.433))
    assert [(b.slope, b.bend) for b in found.between] == [(1, -1), (-1, -1), (-1, 1), (1, 1)]


@pytest.mark.parametrize(
    ("function", "xs", "signs"),
    [
        (lambda x: x**4, [0], [(-1, 1), (1, 1)]),
        (lambda x: x**3, [0], [(1, -1), (1, 1)]),  # f'(0) is 0 with no turning point
        (lambda x: 2 * x + 1, [], [(1, 0)]),  # rounding makes no inflections
        (lambda x: 3, [], [(0, 0)]),
        (abs, [0], [(-1, 0), (1, 0)]),
        (lambda x: 1 / x, [0], [(-1, -1), (-1, 1)]),
        (lambda x: 1 / (x * x - 1), [-1, 0, 1], [(1, 1), (1, -1), (-1, -1), (-1, 1)]),
        (math.log, [0], [(None, None), (1, -1)]),
        (math.sqrt, [0], [(None, None), (1, -1)]),
        (lambda x: math.sqrt(9 - x * x), [-3, 0, 3],
         [(None, None), (1, -1), (-1, -1), (None, None)]),
    ],
)  # fmt: skip
def test_the_places_and_the_signs_between(
    function: Callable[[float], float], xs: list[float], signs: list[tuple[int, int]]
) -> None:
    found = table(function)
    assert [place.x for place in found.places[1:-1]] == pytest.approx(xs)
    assert [(b.slope, b.bend) for b in found.between] == signs


def test_where_there_is_no_derivative_or_no_value() -> None:
    corner = table(abs).places[1]
    assert corner.cells == (0, None, None, 0)
    assert table(math.log).places[1].cells == (0, None, None, None)
    assert table(math.sqrt).places[1].cells == (0, None, None, 0)


def test_the_arrows_rise_or_fall_and_bend() -> None:
    for (slope, bend), line in model._ARROWS.items():
        (x0, y0), (xm, ym), (x1, y1) = line[0], line[len(line) // 2], line[-1]
        assert math.copysign(1, y0 - y1) == slope or slope == 0
        if len(line) > 2:  # the chord is above a curve that is concave up (y is down)
            chord = y0 + (y1 - y0) * (xm - x0) / (x1 - x0)
            assert math.copysign(1, ym - chord) == bend


def test_the_foot_in_words() -> None:
    found = table(lambda x: x**3 - 3 * x)
    assert model.described(found.columns[1], 1) == "f is increasing, concave down"
    assert model.described(found.columns[2], 3) == "2"
    assert model.described(table(math.log).columns[1], 0) == "Undefined"
    assert model.described(table(lambda x: 3).columns[1], 0) == "f is constant"


def opened(*lines: tuple[str, str, str], handheld: bool = True) -> ClassPadApp:
    app = app_with(*lines)
    if handheld:
        app.cassim_action("view:handheld")
    app.tap_tool(SUMMARY)
    return app


def texts(app: ClassPadApp) -> list[str]:
    found = app.summary.table()
    assert found is not None
    scene = model.summary_scene(found, app.summary.cursor, 320, 184)
    return [s.text for layer in scene.layers for s in layer.shapes if isinstance(s, Label)]


@pytest.mark.parametrize("handheld", [True, False])
def test_the_table_takes_the_graphs_place_and_the_keys(handheld: bool) -> None:
    app = opened(CUBIC, ("y=", "x^2", ""), handheld=handheld)
    assert app.active_window == menus.SUMMARY_WINDOW
    assert app.graph_canvas.content is app.summary.control
    assert app.summary.canvas.shapes
    right, down = kb.Key("▶", action=kb.RIGHT), kb.Key("▼", action=kb.DOWN)
    for _ in range(3):
        app.press(right)
    assert (app.summary.cursor.row, app.summary.cursor.column) == (0, 3)
    assert "-1" in texts(app)
    for _ in range(4):  # past the last row: the next graph
        app.press(down)
    assert app.summary.name == "y2"
    app.press(kb.Key("▲", action=kb.UP))
    assert (app.summary.name, app.summary.cursor.row) == ("y1", 3)
    for _ in range(20):
        app.press(right)
    assert app.summary.cursor.column == 9
    assert "7.7" in texts(app)
    assert "-7.7" not in texts(app)  # scrolled along
    app.show_graph()
    assert app.active_window == menus.GRAPH_WINDOW


def test_a_tap_selects_a_cell_and_retable_follows_the_window() -> None:
    app = opened(CUBIC)
    scale = app.table_scale()
    app.summary.tap(100 * scale, 40 * scale)
    assert (app.summary.cursor.row, app.summary.cursor.column) == (1, 1)
    app.graph.window = Window(-2, 0.5, -4, 4)
    before = app.summary.table()
    assert before is not None
    assert before.places[0].x == -7.7
    app.graph_menu_action("retable")
    after = app.summary.table()
    assert after is not None
    assert [place.x for place in after.places] == [-2, -1, 0, 0.5]


def test_with_no_graph_it_says_what_is_needed() -> None:
    app = opened()
    shell: Any = app.shell
    assert shell.notices[-1][0] == model.TITLE
    assert app.lower == "graph"


def xs(app: ClassPadApp) -> tuple[float | None, ...]:
    return app._table_columns()[0].values


def test_t_fact_changes_the_rows() -> None:
    """AV15: Insert and Add both copy the row chosen."""
    rows = dict(menus.GRAPH_MENUS[menus.TABLE_WINDOW])["T-Fact"]
    assert [item.action for item in rows] == ["row:delete", "row:insert", "row:add"]
    app = app_with(CUBIC)
    app.show_table()
    app.table_cursor.row = 2
    app.graph_menu_action("row:insert")
    assert xs(app) == (1, 2, 3, 3, 4, 5)
    assert app.table_cursor.row == 2
    app.graph_menu_action("row:add")
    assert xs(app) == (1, 2, 3, 3, 3, 4, 5)
    assert app.table_cursor.row == 3
    app._table_x((2.5,))
    assert xs(app) == (1, 2, 3, 2.5, 3, 4, 5)
    assert app._table_columns()[1].values[3] == pytest.approx(8.125)
    app.table_cursor.row = 0
    for _ in range(9):  # every row but the last (check 7, BJ8)
        app.graph_menu_action("row:delete")
    assert xs(app) == (5,)
    app.graph_menu_action("row:add")
    app._table_x((1.0,))
    app.graph_menu_action("retable")
    assert xs(app) == (1, 2, 3, 4, 5)


def test_g_plot_draws_the_rows_as_square_points() -> None:
    app = app_with(CUBIC, ("xt=", "t", "2t"))
    app.show_table()
    app.graph_menu_action("g_plot")
    assert app.lower == "graph"
    assert app.graph.points == {
        "y1": [(1, -2), (2, 2), (3, 18), (4, 52), (5, 110)],
        "y2": [(1, 2), (2, 4), (3, 6), (4, 8), (5, 10)],
    }
    curves = app.graph.scene(308, 184).layer("curves")
    assert curves is not None
    assert [s.marker for s in curves.shapes if isinstance(s, Dots)] == [Marker.SQUARE] * 2
    app.zoom_action("zoom_out")
    assert app.graph.points is not None  # still points
    app.draw_graphs()
    assert app.graph.points is None


def test_built_in_types_a_formula_for_dynamic_graph() -> None:
    """AV12."""
    app = app_with()
    app._graph_focus("y1")
    app.graph_menu_action("built_in:a·x^2+b·x+c")
    assert app.field.value == "a·x^2+b·x+c"
    for form in menus.BUILT_IN:
        assert dynamic.letters(form)[0] == "a", form
    app.define_graph("y1", app.field.value or "")
    settle(app)
    app.open_dynamic()
    assert [slider.name for slider in app.sliders] == ["a", "b", "c"]


def pointer(app: ClassPadApp) -> tuple[str, float]:
    assert app.analysis is not None
    assert not app.analysis.active  # the table has the keys
    return app.analysis.name, app.analysis.given[0]


@pytest.mark.parametrize("handheld", [True, False])
def test_link_puts_a_pointer_on_the_tables_row(handheld: bool) -> None:
    """AV15: the graph over the table, its pointer on the row chosen; ▼ moves it."""
    app = app_with(CUBIC, ("r=", "2θ", ""))
    if handheld:
        app.cassim_action("view:handheld")
    app.show_table()
    app.graph_menu_action("link")
    assert app.link_box.visible
    assert not app.editor_box.visible
    assert app.link_graph.content is app.graph_stack
    assert pointer(app) == ("y1", 1)
    app.press(kb.Key("▼", action=kb.DOWN))
    assert pointer(app) == ("y1", 2)
    for _ in range(3):  # θ, then r2
        app.press(kb.Key("▶", action=kb.RIGHT))
    assert pointer(app) == ("y2", 2)
    app.graph_menu_action("row:delete")
    assert pointer(app) == ("y2", 3)
    app.graph_menu_action("link")
    assert app.analysis is None
    assert app.editor_box.visible
    app.graph_menu_action("link")
    app.show_graph()
    assert not app.linked
    assert app.editor_box.visible
    assert app.graph_canvas.content is app.graph_gestures


def test_the_graph_gets_new_canvases_wherever_it_goes() -> None:
    """Canvases taken off the page and put back kept an old readout in the browser."""
    app = opened(CUBIC)
    seen = []
    for step in ("link", "link", "table", "link", "graph", "table", "graph"):
        if step == "link":
            app.graph_menu_action("link")
        else:
            app.tap_tool("Table") if step == "table" else app.show_graph()
        if app.graph_place:
            seen.append(app.graph_layers["analysis"])
    assert len(seen) == 4
    assert len({id(canvas) for canvas in seen}) == 4
    kept = app.graph_layers["analysis"]
    app.refresh()
    assert app.graph_layers["analysis"] is kept  # the same place: the same canvases


def test_link_with_the_summary_table_and_with_no_graph() -> None:
    app = opened(CUBIC)
    app.graph_menu_action("link")
    assert pointer(app) == ("y1", -7.7)
    for _ in range(4):
        app.press(kb.Key("▶", action=kb.RIGHT))
    assert pointer(app) == ("y1", -0.5)  # half way between -1 and 0 (check 7, BJ4)
    app.tap_tool("Graph Editor")
    assert not app.linked
    empty = app_with()
    empty.show_table()
    empty.graph_menu_action("link")
    shell: Any = empty.shell
    assert shell.notices[-1][0] == "Link"


def test_g_plot_draws_each_graphs_own_places() -> None:
    """Check 7, BJ5."""
    app = opened(CUBIC)
    app.graph_menu_action("g_plot")
    assert [x for x, _ in (app.graph.points or {})["y1"]][1:-1] == [-1, 0, 1]


def test_a_vertical_tangent_where_the_graph_bends_over_has_no_gradient() -> None:
    """PR 40's review: the cube root at 0 gave a number that was only the step's."""
    root = model.summary(lambda x: math.copysign(abs(x) ** (1 / 3), x), WINDOW)
    assert next(place for place in root.places if place.x == 0).cells[1] is None
    smooth: tuple[Callable[[float], float], ...] = (lambda x: x**5, math.sin, math.exp, math.tan)
    for function in smooth:
        for x in (-1.5, 0.0, 0.3, 1.5):
            assert model._derivatives(function, x, 15.4)[0] is not None


def test_mains_keys_work_after_a_table_was_shown() -> None:
    """PR 40's review: Enter and the arrows went to the hidden table."""
    app = app_with(CUBIC)
    app.line_input = False
    app.show_table()
    app.editor_focused = False
    app.show_app("main")
    key(app, "1", "2", "Enter")
    assert last(app) == ("12", "12")


def test_clear_all_takes_g_plots_points_too() -> None:
    app = app_with(CUBIC)
    app.show_table()
    app.graph_menu_action("g_plot")
    app.clear_graph()
    assert app.graph.points is None
