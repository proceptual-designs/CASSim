"""Graph & Table after ClassPad emulator check 4, part P (SDD-16 section 5.6): Trace's dotted
line with Grid off, the line styles' patterns, Zoom ▸ Round and the Graph Editor's line types."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Any

import flet.canvas as cv
import pytest
from tests.devices.classpad.test_classpad_main import define, hard, started

from cassim.app import scene_canvas
from cassim.devices.classpad import document
from cassim.devices.classpad.graph_table import GRID_COLOUR, GRID_LINE, GRID_OFF, GraphFormat, axes
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Fill, Label, Polyline, Segments


def dotted(app: ClassPadApp) -> list[Segments]:
    scene = app._with_analysis(app.graph.scene(308, 184, look=app.graph_format))
    layer = scene.layer("analysis")
    assert layer is not None
    return [s for s in layer.shapes if isinstance(s, Segments) and s.stroke.dotted]


def test_trace_draws_dotted_lines_to_both_axes() -> None:
    """Check 4, P3, Q1 and Q2 (FR-GRAPH-002): Trace draws dotted lines from the point across
    to the y axis and down to the x axis, with any Grid setting."""
    app = started()
    define(app, "y1", "x^2")
    app.graph.window = Window(-7.7, 7.7, -4.6, 4.6)
    app.start_trace()
    for _ in range(15):
        app.press(hard("▶"))
    origin_x, origin_y = app.graph.window.to_screen(0, 0, 308, 184)
    for grid in ("line", "on", "off"):
        app.graph_format = GraphFormat(grid=grid)
        (line,) = dotted(app)
        (ax, ay), (px, py), (vx, vy), (bx, by) = line.points
        assert (ax, ay) == (origin_x, py)
        assert px > ax
        assert (vx, vy, bx, by) == (px, py, px, origin_y)


def test_broken_thick_and_dot_plot_type_dash_as_the_device() -> None:
    """Check 4, P4: Broken Thick repeats every 9 dots, 6 drawn and 3 not; Dot Plot Type is 3×3
    squares every 6 dots (measured on y = x)."""
    app = started()
    define(app, "y1", "x")
    function = app.graph.named("y1")
    function.style = "Broken Thick"
    stroke = function.stroke("curve1")
    assert stroke.pattern == (6.0, 3.0)
    assert stroke.dashed
    function.style = "Dot Plot Type"
    stroke = function.stroke("curve1")
    assert (stroke.width, stroke.pattern) == (3.0, (3.0, 3.0))
    drawn = scene_canvas.shape(Segments(((0, 0), (9, 9)), stroke))
    assert isinstance(drawn, cv.Path)  # `Points` would be drawn solid
    paint = drawn.paint
    assert paint is not None
    assert paint.stroke_dash_pattern == [3.0, 3.0]
    function.style = "Normal"
    assert function.stroke("curve1").pattern == ()


def typed(app: ClassPadApp, name: str, expression: str) -> None:
    """Choose line `name` and store `expression` in it with EXE."""
    app._graph_focus(name)
    app._load_graph_2d(expression)
    app.graph_rows[name][1].value = expression
    app._graph_exe()
    page: Any = app.page
    page.run_tasks()


def drawn_curves(app: ClassPadApp) -> tuple[Any, ...]:
    app.graph.draw()
    layer = app.graph.scene(308, 184).layer("curves")
    assert layer is not None
    return layer.shapes


def test_a_line_type_changes_the_label_and_carries_to_the_next_empty_line() -> None:
    """Check 4, P12 (FR-GRAPH-002): r= on the empty y6 line makes it r6; the toolbar's type
    button shows r=; EXE stores it and the next empty line reads r7; Clear All puts every line
    back to y=."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y6")
    app.choose_graph_type("r=")
    assert app.graph.named("y6").label == "r6"
    assert app.graph_labels["y6"].value == "r6:"
    assert app.graph_kind == "r="
    typed(app, "y6", "2")
    assert app.graph.named("y6").compiled is not None
    assert app.graph_line == "y7"
    assert app.graph.named("y7").label == "r7"
    app.choose_graph_type("y>")
    assert app.graph_labels["y7"].value == "y7>"
    app.clear_graph_editor()
    assert {f.kind for f in app.graph.functions} == {"y="}
    assert app.graph_kind == "y="
    app.choose_graph_type("y◆")  # check 6, AV8
    assert app.graph_labels["y1"].value == "y1◆"


def test_polar_x_equals_and_parametric_lines_draw() -> None:
    """Check 4, P12: r6=2 is a circle of radius 2 (θ from 0 to 2π); x8=y² a sideways
    parabola; xt=3cos(t), yt=2sin(t) an ellipse (drawn from a document's lines)."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y6")
    app.choose_graph_type("r=")
    typed(app, "y6", "2")
    (circle,) = drawn_curves(app)
    window = app.graph.window
    centre = window.to_screen(0, 0, 308, 184)
    radius = 2 * 308 / (window.x_max - window.x_min)
    assert all(
        abs(math.hypot(x - centre[0], (y - centre[1]) * 184 / 308 * 308 / 184) - radius) < 1
        for x, y in circle.points
    )
    typed(app, "y7", "θ")  # an r= line is in θ; the empty line after r6 is r7
    spiral = app.graph.named("y7").compiled
    assert spiral is not None
    assert spiral(math.pi) == pytest.approx(math.pi)
    app.tick_graph("y6", False)
    app.tick_graph("y7", False)
    app._graph_focus("y8")
    app.choose_graph_type("x=")
    typed(app, "y8", "y^2")
    (parabola,) = drawn_curves(app)
    at_one = window.to_screen(1, 1, 308, 184)
    assert any(abs(x - at_one[0]) < 2 and abs(y - at_one[1]) < 2 for x, y in parabola.points)
    assert min(x for x, _ in parabola.points) >= centre[0] - 1  # x = y² is never negative
    function = app.graph.named("y8")
    function.kind, function.expression = "xt=", "3cos(t)"
    function.expression2 = "2sin(t)"
    page: Any = app.page
    page.run_task(app._define_graphs)
    page.run_tasks()
    assert function.label2 == "yt8"
    (ellipse,) = drawn_curves(app)
    right = window.to_screen(3, 0, 308, 184)
    assert any(abs(x - right[0]) < 1 and abs(y - right[1]) < 1 for x, y in ellipse.points)


def test_a_y_inequality_is_shaded_pale_with_a_dotted_edge_when_strict() -> None:
    """Check 4, P12: y9>x shades the region above y = x in the line's colour, pale, and its
    boundary is dotted; y≥ keeps a solid boundary and y< shades below."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y9")
    app.choose_graph_type("y>")
    typed(app, "y9", "x")
    shapes = drawn_curves(app)
    (fill,) = [s for s in shapes if isinstance(s, Fill)]
    (edge,) = [s for s in shapes if isinstance(s, Polyline)]
    assert edge.stroke.dotted
    assert fill.colour == app.graph.colour("y9")
    assert fill.opacity < 0.5
    assert {y for _, y in fill.points[-2:]} == {0.0}  # up to the top
    app.clear_graph_editor()  # a line with something in it keeps its type (Q8)
    page: Any = app.page
    page.run_tasks()
    app._graph_focus("y9")
    app.choose_graph_type("y≤")
    typed(app, "y9", "x")
    shapes = drawn_curves(app)
    (fill,) = [s for s in shapes if isinstance(s, Fill)]
    (edge,) = [s for s in shapes if isinstance(s, Polyline)]
    assert not edge.stroke.dotted
    assert {y for _, y in fill.points[-2:]} == {184}


def test_a_line_type_is_kept_in_a_document() -> None:
    app = started()
    app.show_app("graph")
    app._graph_focus("y6")
    app.choose_graph_type("r=")
    typed(app, "y6", "2")
    kept = document.loads(app._dump("T"))
    (graph,) = kept.graphs
    assert (graph.name, graph.kind, graph.expression) == ("y6", "r=", "2")
    text = document.dumps("T", kept.settings, [], [document.Graph("y7", "x", kind="Wavy")])
    with pytest.raises(document.DocumentFileError, match="Graph Editor"):
        document.loads(text)


def typed_here(app: ClassPadApp, expression: str) -> None:
    """Type `expression` in the selected row (a line's own or its yt row) and press EXE."""
    app._load_graph_2d(expression)
    app._line_field().value = expression
    app._graph_exe()
    page: Any = app.page
    page.run_tasks()


def test_a_line_drawn_before_the_engine_answers_appears_when_it_does() -> None:
    """FR-CPD-003: the draw button straight after EXE left the graph empty for good, or with the
    line's old curve (a phone-sized browser, 2026-12-31). A line that was not drawn stays so."""

    def curves(app: ClassPadApp) -> dict[str, float]:
        return {name: float(function(3)) for name, function in app.graph.shown()}

    app = started()
    page: Any = app.page
    app.show_app("graph")
    app.define_graph("y1", "x")
    app.graph.draw()
    assert curves(app) == {}
    page.run_tasks()
    assert curves(app) == {"y1": 3}
    app.define_graph("y1", "x^2")
    app.define_graph("y1", "x^2-4")  # entered again before the first answer
    app.graph.draw()
    page.run_tasks()
    assert curves(app) == {"y1": 5}
    app.define_graph("y1", "x+")  # no graph any more
    app.graph.draw()
    page.run_tasks()
    assert curves(app) == {}
    app.define_graph("y2", "2x")  # EXE alone draws nothing (check 3, O16)
    page.run_tasks()
    assert curves(app) == {}
    assert not app.graph.waiting


def test_a_parametric_line_gets_its_yt_row_after_the_first_exe() -> None:
    """Check 4, P12: xt= on y7 makes it `xt7:`; its first EXE adds `yt7:` below with the
    cursor in it; EXE there stores yt and moves to the next line, which is xt8; the two draw
    an ellipse over t from tθ min to tθ max."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y7")
    app.choose_graph_type("xt=")
    assert app.graph_labels["y7"].value == "xt7:"
    assert not app.graph_seconds["y7"].visible
    typed_here(app, "3cos(t)")
    assert (app.graph_line, app.graph_part2) == ("y7", True)
    assert app.graph_seconds["y7"].visible
    assert app.graph_labels2["y7"].value == "yt7:"
    typed_here(app, "2sin(t)")
    function = app.graph.named("y7")
    assert function.expression2 == "2sin(t)"
    assert function.compiled2 is not None
    assert (app.graph_line, app.graph_part2) == ("y8", False)
    assert app.graph.named("y8").label == "xt8"
    (ellipse,) = drawn_curves(app)
    top = app.graph.window.to_screen(0, 2, 308, 184)
    assert any(abs(x - top[0]) < 1 and abs(y - top[1]) < 1 for x, y in ellipse.points)
    app.press(hard("▲"))  # from xt8 up to yt7, then to xt7
    assert (app.graph_line, app.graph_part2) == ("y7", True)
    app.cassim_action("view:handheld")
    for line_input in (False, True):  # with Line on, the outline stayed on xt7 (Pixel 6)
        app.line_input = line_input
        app.refresh()
        edges = [holders["y7"].border for holders in (app.graph_holders, app.graph_holders2)]
        shown = [e is not None and e.top.color == app.theme.screen_text for e in edges]
        assert shown == [False, True]
    app.line_input = False
    app.press(hard("▲"))
    assert (app.graph_line, app.graph_part2) == ("y7", False)
    app.press(hard("▼"))
    assert (app.graph_line, app.graph_part2) == ("y7", True)
    kept = document.loads(app._dump("T"))
    assert (kept.graphs[0].kind, kept.graphs[0].expression2) == ("xt=", "2sin(t)")


def test_an_x_inequality_shades_right_or_left_of_its_line() -> None:
    """x> y² shades right of the sideways parabola, with a dotted edge; x≤ left of it."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y8")
    app.choose_graph_type("x>")
    assert app.graph_labels["y8"].value == "x8>"
    typed(app, "y8", "y^2")
    shapes = drawn_curves(app)
    (fill,) = [s for s in shapes if isinstance(s, Fill)]
    (edge,) = [s for s in shapes if isinstance(s, Polyline)]
    assert edge.stroke.dotted
    assert {x for x, _ in fill.points[-2:]} == {308}
    app.clear_graph_editor()  # a line with something in it keeps its type (Q8)
    page: Any = app.page
    page.run_tasks()
    app._graph_focus("y8")
    app.choose_graph_type("x≤")
    typed(app, "y8", "y^2")
    (fill,) = [s for s in drawn_curves(app) if isinstance(s, Fill)]
    assert {x for x, _ in fill.points[-2:]} == {0.0}


def test_a_document_keeps_its_t_theta_range() -> None:
    """Batch review: View Window's tθ min, max and step are saved with the polar and parametric
    lines, and a damaged range is refused; the default is not written."""
    app = started()
    assert "theta" not in app._dump("T")
    app.graph.theta = (0.0, 4 * math.pi, math.pi / 30)
    kept = document.loads(app._dump("T"))
    assert kept.theta == (0.0, 4 * math.pi, math.pi / 30)
    text = document.dumps("T", kept.settings, [], theta=(1.0, 0.0, 0.1))
    with pytest.raises(document.DocumentFileError, match="tθ"):
        document.loads(text)


def test_draw_from_a_yt_row_stores_it_as_yt() -> None:
    """Batch review: xt7 = 3cos(t) with EXE, then 2sin(t) typed in yt7 and the draw button:
    yt is stored as yt (not over xt) and the ellipse is drawn."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y7")
    app.choose_graph_type("xt=")
    typed_here(app, "3cos(t)")
    app._load_graph_2d("2sin(t)")
    app._line_field().value = "2sin(t)"
    app.draw_graphs()
    page: Any = app.page
    page.run_tasks()
    function = app.graph.named("y7")
    assert (function.expression, function.expression2) == ("3cos(t)", "2sin(t)")
    assert drawn_curves(app)


def test_a_type_takes_every_empty_line_and_no_filled_one() -> None:
    """Check 4, Q8 and Q9: with y1 = x², r= leaves y1 as it is and makes every empty line r
    at once; the toolbar's button still shows r= when y1 is tapped. A parametric line chosen
    from its yt row keeps its xt (batch review)."""
    app = started()
    app.show_app("graph")
    define(app, "y1", "x^2")
    app._graph_focus("y2")
    app.choose_graph_type("r=")
    assert app.graph.named("y1").kind == "y="
    assert {app.graph.named(f"y{n}").kind for n in range(2, 8)} == {"r="}
    app._graph_focus("y1")
    assert app.graph_kind == "r="
    app._graph_focus("y7")
    app.choose_graph_type("xt=")
    typed_here(app, "3cos(t)")
    assert app.graph_part2
    app.choose_graph_type("r=")
    assert (app.graph.named("y7").kind, app.graph.named("y7").expression) == ("xt=", "3cos(t)")


def test_a_new_document_starts_on_a_lines_own_row() -> None:
    """Batch review: Doc ▸ New while a yt row has the keys: the next EXE stores y7, not a
    hidden yt."""
    app = started()
    app.show_app("graph")
    app._graph_focus("y7")
    app.choose_graph_type("xt=")
    typed_here(app, "3cos(t)")
    assert app.graph_part2
    asyncio.run(app._open(document.loads(document.dumps("T", app.calculator.settings, []))))
    assert (app.graph_part2, app.type_palette_open) == (False, False)


def shaded_area(app: ClassPadApp) -> float:
    """The shaded fraction of the 308 x 184 screen (shoelace area of each fill)."""
    total = 0.0
    for fill in drawn_curves(app):
        if isinstance(fill, Fill):
            points = fill.points
            total += (
                abs(
                    sum(
                        x0 * y1 - x1 * y0
                        for (x0, y0), (x1, y1) in zip(points, (*points[1:], points[0]), strict=True)
                    )
                )
                / 2
            )
    return total / (308 * 184)


@pytest.mark.parametrize(
    ("kind", "expression", "low", "high"),
    [
        ("y<", "x^2", 0.85, 0.95),  # below x², right across the default window
        ("y>", "-14", 0.99, 1.01),  # the whole screen is above y = -14
        ("y<", "-14", -0.01, 0.01),
        ("x>", "-30", 0.99, 1.01),
    ],
)
def test_a_boundary_off_screen_shades_the_whole_column(
    kind: str, expression: str, low: float, high: float
) -> None:
    """Batch review: columns whose boundary is far beyond the edge are shaded (or not) whole."""
    app = started()
    app.show_app("graph")
    app.graph.window = Window(-7.7, 7.7, -4.6, 4.6)
    app._graph_focus("y9")
    app.choose_graph_type(kind)
    typed(app, "y9", expression)
    assert low <= shaded_area(app) <= high


def _inside(point: tuple[float, float], polygon: tuple[tuple[float, float], ...]) -> bool:
    x, y = point
    found = False
    for (x1, y1), (x2, y2) in zip(polygon, (*polygon[1:], polygon[0]), strict=True):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            found = not found
    return found


def _shaded_at(app: ClassPadApp, x: float, y: float, look: GraphFormat) -> bool:
    app.graph.draw()
    window = app.graph.window
    point = window.to_screen(x, y, 308, 184)
    layer = app.graph.scene(308, 184, look=look).layer("curves")
    assert layer is not None
    return any(_inside(point, s.points) for s in layer.shapes if isinstance(s, Fill))


def test_inequality_plot_intersection_shades_only_where_every_inequality_holds() -> None:
    """Simon (Q10, 2026-12-13): Graph Format's Inequality Plot. Union (the start) shades each
    region; Intersection only where y1>x² and y2<x both hold; with an x inequality too."""
    app = started()
    app.show_app("graph")
    app.graph.window = Window(-7.7, 7.7, -4.6, 4.6)
    app._graph_focus("y1")
    app.choose_graph_type("y>")
    typed(app, "y1", "x^2")
    app._graph_focus("y2")
    app.choose_graph_type("y<")
    typed(app, "y2", "x")
    union, both = GraphFormat(), GraphFormat(inequality="intersection")
    assert _shaded_at(app, 0.5, 0.4, union)
    assert _shaded_at(app, 0.0, 3.0, union)  # above the parabola only
    assert _shaded_at(app, 0.5, 0.4, both)
    assert not _shaded_at(app, 0.0, 3.0, both)
    assert not _shaded_at(app, 3.0, -2.0, both)  # below the line only
    app._graph_focus("y3")
    app.choose_graph_type("x>")
    typed(app, "y3", "0.7")
    assert not _shaded_at(app, 0.5, 0.4, both)  # left of x=0.7
    assert _shaded_at(app, 0.85, 0.8, both)


def test_inequality_plot_is_in_graph_format_and_kept_in_a_document() -> None:
    """Inequality Plot sits after Grid in Graph Format, and a document keeps it."""
    app = started()
    dialog: Any = app.open_graph_format()
    content: Any = dialog.content
    assert content.controls[2].label == "Inequality Plot"
    assert content.controls[2].value == "union"
    content.controls[2].value = "intersection"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert app.graph_format.inequality == "intersection"
    kept = json.loads(app._dump("T", compact=False))
    assert kept["graph_table"]["graph_format"] == {"inequality": "intersection"}
    assert document.loads(app._dump("T")).graph_format.inequality == "intersection"
    with pytest.raises(document.DocumentFileError):
        document._graph_format({"graph_format": {"inequality": "both"}})


def test_a_wide_window_numbers_only_the_ends_of_its_x_axis() -> None:
    """Check 5 P26 (FR-CPD-003): at x −20…20 (scale 1), y the default, the x axis has a mark
    at every unit but only the numbers −18 and 18; y keeps 4 to −4 without −1."""
    window = Window(-20, 20, -4.6, 4.6)
    layer = axes(Viewport(window, 308, 184), look=GraphFormat(grid=GRID_OFF))
    texts = [s.text for s in layer.shapes if isinstance(s, Label) and s.size < 12]
    assert texts == ["−18", "18", "−4", "−3", "−2", "1", "2", "3", "4"]
    marks = [s for s in layer.shapes if isinstance(s, Segments)]
    assert len(marks[0].points) == 2 * 40


def test_a_wide_window_never_numbers_the_mark_below_the_origin() -> None:
    """Batch review (FR-CPD-003): at x −3…20 (scale 1) only the end numbers are written, and
    they are taken from the numbered marks, so −1 (where the origin's O sits) stays blank."""
    window = Window(-3, 20, -4.6, 4.6)
    layer = axes(Viewport(window, 308, 184), look=GraphFormat(grid=GRID_OFF))
    texts = [s.text for s in layer.shapes if isinstance(s, Label) and s.size < 12]
    assert texts[:2] == ["−2", "19"]
    assert "−1" not in texts


@pytest.mark.parametrize(
    ("reach", "across", "up"),
    [(10, ["−9", "9"], ["−9", "9"]), (20, ["−18", "18"], ["−18", "19"]), (30, ["−27", "28"], None)],
)
def test_a_wide_window_numbers_the_outermost_marks_that_fit(
    reach: int, across: list[str], up: list[str] | None
) -> None:
    """Check 6 AP39 (FR-CPD-003); y ±10 is not from the device."""
    window = Window(-reach, reach, -reach, reach)
    layer = axes(Viewport(window, 308, 184), look=GraphFormat(grid=GRID_OFF))
    texts = [s.text for s in layer.shapes if isinstance(s, Label) and s.size < 12]
    assert texts[:2] == across
    if up is not None:
        assert texts[2:] == up


def test_a_wide_window_draws_no_grid() -> None:
    """Check 5 P26 (FR-CPD-003): Grid Line is drawn in the default window (x −7.7…7.7) but
    not at x −20…20, scale 1 (the limit between them is [TBC])."""

    def grid_lines(window: Window) -> list[Segments]:
        layer = axes(Viewport(window, 308, 184), look=GraphFormat(grid=GRID_LINE))
        return [
            s for s in layer.shapes if isinstance(s, Segments) and s.stroke.colour == GRID_COLOUR
        ]

    assert grid_lines(Window(-7.7, 7.7, -4.6, 4.6))
    assert not grid_lines(Window(-20, 20, -4.6, 4.6))


def test_a_late_answer_draws_only_what_was_there_when_the_graphs_were_drawn() -> None:
    """FR-CPD-003: a line entered after the draw button waits for the next draw (check 3, O16),
    and nothing comes back after Clear All or Open Graph Memory (review of PR 47)."""
    app = started()
    page: Any = app.page
    app.show_app("graph")
    app.define_graph("y1", "x")
    app.graph.draw()
    app.define_graph("y1", "x^2")  # EXE alone, before either answer
    page.run_tasks()
    assert [float(function(3)) for _, function in app.graph.shown()] == [3]
    app.define_graph("y1", "x^3")
    app.graph.draw()
    app.clear_graph()
    page.run_tasks()
    assert app.graph.shown() == []
    app.define_graph("y1", "x")
    app.graph.draw()
    asyncio.run(app.replace_graph_lines([]))
    page.run_tasks()
    assert app.graph.shown() == []
