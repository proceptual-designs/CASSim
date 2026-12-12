"""Graph & Table after ClassPad emulator check 4, part P (SDD-16 section 5.6): Trace's dotted
line with Grid off, the line styles' patterns, Zoom ▸ Round and the Graph Editor's line types."""

from __future__ import annotations

import math
from typing import Any

import flet.canvas as cv
import pytest
from tests.devices.classpad.test_classpad_main import define, hard, started

from cassim.app import scene_canvas
from cassim.devices.classpad import document
from cassim.devices.classpad.graph_table import GraphFormat
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.sampling import Window
from cassim.graph.scene import Fill, Polyline, Segments


def dotted(app: ClassPadApp) -> list[Segments]:
    scene = app._with_analysis(app.graph.scene(308, 184, look=app.graph_format))
    layer = scene.layer("analysis")
    assert layer is not None
    return [s for s in layer.shapes if isinstance(s, Segments) and s.stroke.dotted]


def test_trace_with_grid_off_draws_a_dotted_line_from_the_y_axis() -> None:
    """Check 4, P3 (FR-GRAPH-002): with Grid off, Trace draws a dotted horizontal line from
    the y axis to the point, and none down to the x axis (a guess); with grid lines, none."""
    app = started()
    define(app, "y1", "x^2")
    app.graph.window = Window(-7.7, 7.7, -4.6, 4.6)
    app.start_trace()
    assert not dotted(app)  # Grid Line, as the device starts
    app.graph_format = GraphFormat(grid="off")
    for _ in range(15):
        app.press(hard("▶"))
    (line,) = dotted(app)
    (ax, ay), (px, py) = line.points
    origin_x, _ = app.graph.window.to_screen(0, 0, 308, 184)
    assert (ax, ay) == (origin_x, py)
    assert px > ax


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
    assert isinstance(drawn, cv.Points)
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
    back to y=. Only y◆ is greyed."""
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
    app.choose_graph_type("y◆")
    assert app.graph_kind == "y="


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
    app._graph_focus("y9")
    app.choose_graph_type("y≤")
    page: Any = app.page
    page.run_tasks()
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
    app._graph_focus("y8")
    app.choose_graph_type("x≤")
    page: Any = app.page
    page.run_tasks()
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
