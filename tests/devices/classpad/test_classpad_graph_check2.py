"""Graph & Table as the ClassPad emulator showed it (check 2, part I and follow-ups 3 and 4;
SDD-16 section 5; FR-GRAPH-002, FR-GRAPH-003, FR-GRAPH-005)."""

from __future__ import annotations

import math
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import (
    define,
    event,
    hard,
    key_event,
    point,
    readout,
    started,
)

from cassim.devices.classpad import document, gsolve, zooms
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW, Scales
from cassim.devices.classpad.number_table import TableInput
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.sampling import Window
from cassim.graph.scene import Align, Fill, Label, Polyline, Segments


def labels(app: ClassPadApp, layer_name: str = "analysis") -> list[Label]:
    scene = app._with_analysis(app.graph.scene(300, 200)).replace(app._sketch_layer(300, 200))
    layer = scene.layer(layer_name)
    assert layer is not None
    return [shape for shape in layer.shapes if isinstance(shape, Label)]


def right_label(app: ClassPadApp) -> str:
    return next(label.text for label in labels(app) if label.align == Align.RIGHT)


def dialog_fields(app: ClassPadApp) -> list[Any]:
    page: Any = app.page
    content: Any = page.dialogs[-1].content
    return list(content.controls[0].controls)


def ok(app: ClassPadApp) -> None:
    page: Any = app.page
    button: Any = page.dialogs[-1].actions[-1]
    button.on_click(None)


# ---- G-Solve --------------------------------------------------------------------------------


def test_an_answer_names_its_graph_command_and_point() -> None:
    """Row I2-I3: `y1=x^3-3·x` at the top left, `Max` at the right, `(-1,2)` by the cross."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("max")
    texts = [label.text for label in labels(app)]
    assert texts[0] == "y1=x^3-3·x"
    assert "(-1,2)" in texts
    assert right_label(app) == "Max"
    assert readout(app) == "xc=-1   yc=2"


def test_fmax_and_fmin_use_the_windows_x_range_and_are_labelled_max_and_min() -> None:
    """Row I5: they ask nothing."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("fmax")
    page: Any = app.page
    assert not page.dialogs
    assert readout(app) == "xc=7.7   yc=433.433"
    assert right_label(app) == "Max"
    app.start_gsolve("fmin")
    assert readout(app) == "xc=-7.7   yc=-433.433"
    assert right_label(app) == "Min"


def test_no_y_intercept_in_the_window_is_not_found() -> None:
    """Row I8."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.set_window(Window(1, 7.7, -4.6, 4.6))
    app.start_gsolve("y_intercept")
    page: Any = app.page
    assert page.dialogs[-1].content.value == gsolve.NOT_FOUND
    assert app.analysis is None


def test_with_three_graphs_intersection_asks_for_both() -> None:
    """Row I7: ▼ offers each graph (drawn in the pick colour, named at the top left); EXE
    picks it; the second is offered from the rest."""
    app = started()
    define(app, "y1", "x^3-3x")
    define(app, "y2", "x")
    define(app, "y3", "x^2")
    app.start_gsolve("intersection")
    assert app.analysis is not None
    assert app.analysis.action == "pick"
    assert labels(app)[0].text == "y1=x^3-3·x"
    curves = app.graph.scene(300, 200, "y1").layer("curves")
    assert curves is not None
    offered = [s for s in curves.shapes if isinstance(s, Polyline) and s.stroke.colour == "chosen"]
    assert offered  # drawn yellow (check 3, N4), as thick as it was
    assert all(shape.stroke.width == 2.0 for shape in offered)
    app.press(hard("▼"))
    app.press(hard("▼"))
    assert app.analysis.name == "y3"
    app.press(hard("EXE"))
    assert app.analysis.chosen == ("y3",)
    assert app.analysis.name == "y1"  # offered next
    app.press(hard("EXE"))
    assert readout(app) == "xc=-1.302776   yc=1.6972244"
    app.press(hard("▶"))
    assert readout(app) == "xc=0   yc=0"


def test_intersection_is_greyed_with_one_graph_and_root_asks_with_two() -> None:
    """Rows I1 and I11."""
    app = started()
    app.show_app("graph")
    define(app, "y1", "x^3-3x")
    assert app.intersection_items
    assert all(item.disabled for item in app.intersection_items)
    define(app, "y2", "x")
    assert not any(item.disabled for item in app.intersection_items)
    app.start_gsolve("root")
    assert app.analysis is not None
    assert app.analysis.action == "pick"
    assert right_label(app) == "Root"
    app.press(hard("EXE"))
    assert readout(app) == "xc=-1.732051   yc=0"


def test_the_integral_starts_with_a_pointer_and_its_shading_stays() -> None:
    """Row I5: `Lower` at the window's middle; EXE fixes it, then `Upper`; a typed number opens
    Enter Value with Lower holding it. The shading stays through y-Cal till the window
    changes."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("integral")
    assert right_label(app) == gsolve.LOWER
    assert readout(app) == "xc=0   yc=0"
    for _ in range(15):
        app.press(hard("◀"))  # 15 × 0.1
    app.press(hard("EXE"))
    assert right_label(app) == gsolve.UPPER
    for _ in range(25):
        app.press(hard("▶"))
    app.press(hard("EXE"))
    assert readout(app) == "Lower=-1.5   Upper=1\n∫dx=0.859375"
    app.start_gsolve("integral")
    app.press(hard("(−)"))
    lower, upper = dialog_fields(app)
    assert (lower.label, lower.value) == ("Lower", "-")
    lower.value, upper.value = "-1.5", "1"
    ok(app)
    assert readout(app).endswith("∫dx=0.859375")
    page: Any = app.page
    app.start_gsolve("y_cal")
    (x_value,) = dialog_fields(app)
    assert page.dialogs[-1].title.value == gsolve.ENTER_VALUE
    x_value.value = "2"
    ok(app)
    assert readout(app) == "xc=2   yc=2"
    scene = app._with_analysis(app.graph.scene(300, 200))
    analysis = scene.layer("analysis")
    assert analysis is not None
    assert any(isinstance(s, Fill) and s.colour == "curve1" for s in analysis.shapes)
    app.zoom_action("zoom_in")
    assert app.shaded == []


def test_answers_stay_till_the_window_changes() -> None:
    """Row I11: a tap on the editor or a changed y1 leaves the answer; a new window ends it."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("root")
    app._graph_focus("y1")
    assert app.analysis is not None
    assert readout(app) == "xc=-1.732051   yc=0"
    app.press(hard("▶"))  # the editor has the keys
    assert readout(app) == "xc=-1.732051   yc=0"
    app.set_window(Window(-7.7, 8, -4.6, 4.6))
    assert app.analysis is None


# ---- Trace ----------------------------------------------------------------------------------


def test_trace_moves_two_dots_and_a_typed_number_jumps() -> None:
    """Row I9: 0.1 a press in the default window; a number opens Enter Value / x-value; the
    computer's keys do the same."""
    app = started()
    define(app, "y1", "x^3-3x")
    define(app, "y2", "x")
    app.start_trace()
    app.press(hard("▶"))
    assert readout(app) == "xc=0.1   yc=-0.299"
    for _ in range(4):
        app.press(hard("▶"))
    assert readout(app) == "xc=0.5   yc=-1.375"
    assert "(0.5,-1.375)" in [label.text for label in labels(app)]
    app.press(hard("▼"))
    assert readout(app) == "xc=0.5   yc=0.5"
    app.press(hard("2"))
    (field,) = dialog_fields(app)
    assert (field.label, field.value) == (gsolve.X_VALUE, "2")
    ok(app)
    assert readout(app) == "xc=2   yc=2"
    app.on_key(key_event("1"))
    (field,) = dialog_fields(app)
    ok(app)
    assert readout(app) == "xc=1   yc=1"
    app.press(hard("EXE"))  # nothing in Trace
    assert app.analysis is not None


# ---- Zoom and View Window -------------------------------------------------------------------


def test_the_zoom_menu_has_quick_as_a_submenu() -> None:
    """Row I12."""
    app = started()
    items: Any = app.zoom_menu.controls
    names = [item.content for item in items]
    assert names == [
        "Box", "Factor", "Zoom In", "Zoom Out", "Auto", "Original", "Square", "Round",
        "Integer", "Previous", "Initialize", "Quick",
    ]  # fmt: skip
    assert [item.content for item in items[-1].controls] == [
        "Quick Trig", "Quick log(x)", "Quick e^x", "Quick x^2", "Quick -x^2", "Quick Standard",
    ]  # fmt: skip


def test_integer_quick_zooms_set_scales_and_previous_swaps() -> None:
    """Rows I12, I17, I18 and I19."""
    app = started()
    app.zoom_action("integer")
    assert app.graph.window == Window(-154, 154, -92, 92)
    assert app.graph.scales == Scales(10, 10)
    app.zoom_action("quick_x2")
    assert app.graph.scales == Scales(2, 5)
    app.zoom_action("previous")
    assert app.graph.window == Window(-154, 154, -92, 92)
    app.zoom_action("previous")  # back again: it swaps
    assert app.graph.window == Window(-7.7, 7.7, -12, 80)
    app.zoom_action("initialize")
    assert (app.graph.window, app.graph.scales) == (DEFAULT_WINDOW, Scales())


def test_the_view_window_holds_scales_dots_and_t_theta_and_original_returns_to_it() -> None:
    """Row I0 and follow-up 3."""
    app = started()
    dialog: Any = app.open_view_window()
    content: Any = dialog.content
    x_row, y_row, t_row = (row.controls for row in content.controls[:3])
    assert [f.label for f in x_row] == ["xmin", "max", "scale", "dot"]
    assert [f.value for f in x_row] == ["-7.7", "7.7", "1", "0.05"]
    assert [f.value for f in y_row] == ["-4.6", "4.6", "1", "0.05"]
    assert float(t_row[1].value) == pytest.approx(2 * math.pi)
    assert float(t_row[2].value) == pytest.approx(math.pi / 60)
    x_row[0].value, x_row[1].value = "-3", "3"
    y_row[0].value, y_row[1].value, y_row[2].value = "-5", "5", "2"
    ok(app)
    assert app.graph.window == Window(-3, 3, -5, 5)
    assert app.graph.scales == Scales(1, 2)
    app.zoom_action("zoom_in")
    app.zoom_action("zoom_in")
    app.zoom_action("original")
    assert app.graph.window == Window(-3, 3, -5, 5)
    dialog: Any = app.open_view_window()
    again: Any = dialog.content
    x_row = again.controls[0].controls
    x_row[3].value = "0.1"  # a new dot, the max unchanged: the max follows
    ok(app)
    assert app.graph.window.x_max == pytest.approx(-3 + 30.8)
    saved = document.loads(app._dump("T"))
    assert saved.scales == (1.0, 2.0)


def test_factor_and_box_are_the_devices() -> None:
    """Rows I16 and I19: the Factor dialog's names; Box's solid rectangle; a tap ends Box."""
    app = started()
    dialog: Any = app.open_zoom_factor()
    title: Any = dialog.title
    assert title.value == "Factor"
    content: Any = dialog.content
    assert [f.label for f in content.controls[0].controls] == ["xFactor", "yFactor"]
    app.page.pop_dialog()
    define(app, "y1", "x")
    app.zoom_action("box")
    width, height = app._drawn_size()
    app._box_start(event(local_position=point(10, 10)))
    app._box_moved(event(local_position=point(60, 60)))
    assert app.box_zoom
    app.box_from = app.box_to = None
    tap_up: Any = app.box_gestures.on_tap_up
    tap_up(None)
    assert not app.box_zoom
    app.zoom_action("box")
    app._box_end(event())  # a press with no drag
    assert not app.box_zoom
    assert width > 0
    assert height > 0


# ---- the table ------------------------------------------------------------------------------


def test_the_table_starts_at_one_to_five_and_a_typed_x_replaces_a_row() -> None:
    """Rows I13 and I14."""
    app = started()
    define(app, "y1", "x^3-3x")
    assert app.table_input == TableInput(1, 5, 1)
    app.toggle_table()
    columns = app._table_columns()
    assert columns[1].values == (-2, 2, 18, 52, 110)
    app.move_table_cursor(down=1, across=1)  # the y1 cell of row 2
    page: Any = app.page
    app.press(hard("2"))  # a y cell: typing opens nothing (check 3, N2)
    assert not page.dialogs
    page.run_tasks()
    app.move_table_cursor(across=-1)  # the x cell
    app.press(hard("2"))
    (field,) = dialog_fields(app)
    field.value = "2.5"
    ok(app)
    columns = app._table_columns()
    assert columns[0].values == (1, 2.5, 3, 4, 5)
    assert columns[1].values[1] == pytest.approx(8.125)


# ---- Sketch ---------------------------------------------------------------------------------


def test_plot_takes_a_typed_point_and_line_shows_its_first_end() -> None:
    """Rows I21 and I22."""
    app = started()
    define(app, "y1", "x^2-x-2")
    app.start_sketch("plot")
    assert "Plot" in [label.text for label in labels(app, "sketch")]
    app.press(hard("2"))
    x_field, y_field = dialog_fields(app)
    assert (x_field.label, y_field.label) == (gsolve.X_VALUE, gsolve.Y_VALUE)
    y_field.value = "1"
    ok(app)
    assert (app.sketches[-1].kind, app.sketches[-1].x, app.sketches[-1].y) == ("point", 2, 1)
    assert app.sketch_tool is None
    app.start_sketch("line")
    width, height = app._drawn_size()
    app._graph_tap(event(local_position=point(width / 4, height / 4)))
    scene = app.graph.scene(width, height).replace(app._sketch_layer(width, height))
    sketch_layer = scene.layer("sketch")
    assert sketch_layer is not None
    assert any(
        isinstance(s, Segments) and s.stroke.colour == "pointer" for s in sketch_layer.shapes
    )


def test_inverse_shows_its_equation_and_tangents_stay_through_a_new_window() -> None:
    app = started()
    define(app, "y1", "x^2-x-2")
    app.start_sketch("inverse")
    assert app.sketch_message == "x=y^2-y-2"
    app.start_sketch("normal")
    app.press(hard("1"))
    ok(app)
    app.press(hard("EXE"))
    assert app.sketch_message == "y=-x-1"
    kinds = [mark.kind for mark in app.sketches]
    app.open_view_window()
    ok(app)
    assert [mark.kind for mark in app.sketches] == kinds


def test_circle_and_text_are_built() -> None:
    app = started()
    define(app, "y1", "x")
    app.start_sketch("circle")
    width, height = app._drawn_size()
    app._graph_tap(event(local_position=point(width / 2, height / 2)))
    app._graph_tap(event(local_position=point(width / 2 + 20, height / 2)))
    assert app.sketches[-1].kind == "circle"
    app.start_sketch("text")  # check 3, N6: the dialog first, then a tap places the text
    page: Any = app.page
    assert page.dialogs[-1].title.value == "Input Text"
    field: Any = page.dialogs[-1].content
    field.value = "A"
    ok(app)
    assert app.sketches[-1].kind == "circle"
    app._graph_tap(event(local_position=point(10, 10)))
    assert (app.sketches[-1].kind, app.sketches[-1].text) == ("text", "A")


def test_the_readout_digits_rule() -> None:
    assert [gsolve.number(v) for v in (-math.sqrt(3), math.sqrt(3), -0.299)] == [
        "-1.732051", "1.7320508", "-0.299",
    ]  # fmt: skip
    assert zooms.DOTS_ACROSS == 308
