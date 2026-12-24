"""FR-GRAPH-001, FR-GRAPH-002, FR-GRAPH-004, FR-GRAPH-006: initial function Graphs page."""

import math
from dataclasses import replace

import pytest

from cassim.core.session import Session
from cassim.device.editor import Kind, Template, format_target
from cassim.device.engine import (
    UNDEFINED_NAME,
    EngineCore,
    EngineError,
    RemoteSession,
    graph_compile_op,
)
from cassim.device.keys import Binding
from cassim.device.menu import MenuItem
from cassim.device.wizard import Wizard
from cassim.devices.nspire.document import Document, PageKind, loads
from cassim.devices.nspire.menus import NOT_YET
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_axis,
    graph_context,
    graph_tools,
)
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.graphs import (
    FUNCTION_COLOURS,
    GRAPH_ANS,
    Graphs,
    GridStyle,
    axis_drag_factor,
    axis_grabbed,
    dump_graphs,
    function_colour,
    graphs_of,
)
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Dots, Fill, Label, Polyline, Segments


def test_function_entry_creates_a_shared_problem_function_and_curve() -> None:
    session = Session()
    graphs = Graphs(session)
    graphs.submit(0, "x^2-4")

    assert session.is_function("f1")
    assert session.eval("f1(3)").text == "5"
    scene = graphs.scene(400, 280)
    curves = scene.layer("curves")
    assert curves is not None
    assert len(curves.shapes) == 1
    assert isinstance(curves.shapes[0], Polyline)


def test_invalid_function_reports_an_error_without_drawing_a_curve() -> None:
    graphs = Graphs(Session())
    graphs.submit(0, "gamma(x)")

    assert graphs.functions[0].error
    assert graphs.functions[0].compiled is None
    curves = graphs.scene(400, 280).layer("curves")
    assert curves is not None
    assert curves.shapes == ()


def test_visibility_and_zoom_change_the_rendered_graph() -> None:
    graphs = Graphs(Session())
    graphs.submit(0, "x")
    default_scene = graphs.scene(400, 280)
    graphs.toggle("f1")
    hidden_scene = graphs.scene(400, 280)
    assert default_scene.layer("curves") != hidden_scene.layer("curves")
    hidden_curves = hidden_scene.layer("curves")
    assert hidden_curves is not None
    assert hidden_curves.shapes == ()

    graphs.toggle("f1")
    graphs.zoom(0.5)
    assert graphs.window.x_min == -5
    assert graphs.window.x_max == 5


def test_default_axes_use_ticks_and_end_values_without_a_grid() -> None:
    graphs = Graphs(Session())
    axes = graphs.scene(400, 280).layer("grid")
    assert axes is not None
    segments = [shape for shape in axes.shapes if isinstance(shape, Segments)]
    assert len(segments) == 1
    assert segments[0].stroke.colour == "axis"
    points = segments[0].points
    assert ((220, 137), (220, 143)) in list(zip(points[::2], points[1::2], strict=True))
    labels = [shape.text for shape in axes.shapes if isinstance(shape, Label)]
    assert labels == ["-10", "10", "x", "1", "6.67", "-6.67", "y", "1"]  # Float 3


def test_axes_outside_the_window_do_not_draw_false_grid_lines() -> None:
    graphs = Graphs(Session())
    graphs.set_window(Window(2, 6, 3, 7))
    axes = graphs.scene(400, 280).layer("grid")
    assert axes is not None
    assert axes.shapes == ()

    graphs.set_window(Window(2, 6, -2, 2))
    axes = graphs.scene(400, 280).layer("grid")
    assert axes is not None
    labels = [shape.text for shape in axes.shapes if isinstance(shape, Label)]
    assert "x" in labels
    assert "y" not in labels


def test_zoomed_axis_end_values_remain_distinguishable() -> None:
    graphs = Graphs(Session())
    graphs.set_window(Window(1000, 1001, -2, 2))
    axes = graphs.scene(400, 280).layer("grid")
    assert axes is not None
    labels = [shape.text for shape in axes.shapes if isinstance(shape, Label)]
    assert labels[:2] == ["1000", "1001"]


def test_graph_view_menu_controls_axes_end_values_and_grid() -> None:
    """FR-GRAPH-002: Graphs View follows the observed axes and grid options."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")

    def pick(*keys: str) -> None:
        state.key_event("F2")
        for key in keys:
            state.key_event(key)

    pick("2", "8")
    axes = graphs.scene(400, 280).layer("grid")
    assert axes is not None
    assert [shape.text for shape in axes.shapes if isinstance(shape, Label)] == ["x", "1", "y", "1"]
    pick("2", "6", "2")
    pick("2", "5")
    scene = graphs.scene(400, 280)
    grid = scene.layer("grid")
    assert grid is not None
    assert len(grid.shapes) == 1
    assert isinstance(grid.shapes[0], Dots)
    assert len(grid.shapes[0].points) > 1
    curves = scene.layer("curves")
    assert curves is not None
    assert curves.shapes

    state.key_event("F2")
    state.key_event("2")
    assert state.menu is not None
    rows = {row.label: row for row in state.menu.view().rows}
    assert "Show axes" in rows
    assert not rows["Show axes end values"].enabled
    state.key_event("8")
    assert state.menu is not None
    state.key_event("5")
    assert graphs.show_axes
    assert not graphs.show_end_values

    pick("2", "6", "3")
    grid = graphs.scene(400, 280).layer("grid")
    assert grid is not None
    assert isinstance(grid.shapes[0], Segments)
    assert grid.shapes[0].stroke.colour == "grid"
    pick("2", "6", "1")
    assert graphs.grid_style is GridStyle.NONE
    pick("2", "8")
    assert graphs.show_end_values


def test_graph_view_settings_survive_save_load() -> None:
    """FR-DOC-003: preserve Graphs view settings in CASSim documents."""
    state = AppState()
    state.run_action("add_page", "graphs")
    state.run_action("graphs_view", "dot")
    state.run_action("graphs_view", "end-values")
    state.run_action("graphs_view", "axes")

    restored = loads(dumps(state.document))
    graphs = graphs_of(restored.current)
    assert graphs is not None
    assert graphs.grid_style is GridStyle.DOT
    assert not graphs.show_axes
    assert not graphs.show_end_values
    grid = graphs.scene(400, 280).layer("grid")
    assert grid is not None
    assert len(grid.shapes) == 1
    assert isinstance(grid.shapes[0], Dots)
    second = graphs_of(restored.add_page(PageKind.GRAPHS))
    assert second is not None
    assert second.grid_style is GridStyle.NONE
    assert second.show_axes
    assert second.show_end_values


def test_pan_and_zoom_gesture_keeps_the_focal_point_in_place() -> None:
    graphs = Graphs(Session())
    graphs.set_window(Window(-10, 10, -10, 10))
    graphs.scene(120, 100)

    graphs.gesture(12, 20, 0.5, 30, 25)

    assert graphs.window == Window(-9.5, 0.5, 1.5, 11.5)


def test_graph_gesture_action_updates_the_active_page() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.set_window(Window(-10, 10, -10, 10))
    graphs.scene(120, 100)

    state.run_action("graphs_gesture", "12,20,0.5,30,25")

    assert graphs.window == Window(-9.5, 0.5, 1.5, 11.5)


def test_graph_editor_uses_calculator_bindings_and_submits_a_template() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for action, argument in (
        ("insert", "x"),
        ("template", "fraction"),
        ("insert", "2"),
        ("up", ""),
        ("right", ""),
        ("enter", ""),
    ):
        state.run_action(action, argument)

    entry = graphs.functions[0]
    assert isinstance(entry.editing.editor.root[0], Template)
    assert entry.editing.editor.root[0].kind is Kind.FRACTION
    assert entry.compiled is not None
    assert entry.compiled(6) == 3
    assert state.document.problems[0].session.is_function("f1")


def test_an_operator_typed_first_in_a_graph_entry_gets_no_ans() -> None:
    """FR-GRAPH-001: `-x` typed into a function entry is `-x`, not `Ans-x` (PLAN.md M4 notes, 1);
    the Calculator's `Ans` prefix stays on the Calculator's entry line."""
    state = AppState()
    state.run_action("insert", "5")
    state.run_action("enter", "")  # an answer exists on the Problem
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    state.run_action("insert", "-")
    state.run_action("insert", "x")
    state.run_action("enter", "")

    entry = graphs.functions[0]
    assert entry.expression == "-x"
    assert entry.compiled is not None
    assert entry.compiled(2) == -2

    graphs.functions[1].editing.perform(Binding("power", "2"))
    assert graphs.functions[1].editing.editor.linear() == "^(2)"


def test_graph_editor_accepts_keyboard_and_keypad_navigation() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    assert state.key_event("x")
    state.press_keypad("ctrl")
    state.press_keypad("div")
    assert state.key_event("2")
    editor = graphs.functions[0].editing.editor
    assert editor.path == [(0, 1)]
    state.press_keypad("up")
    assert editor.path == [(0, 0)]
    state.press_keypad("down")
    assert editor.path == [(0, 1)]
    state.press_keypad("enter")
    assert graphs.functions[0].compiled is not None
    assert graphs.functions[0].compiled(8) == 4


def test_graph_up_down_and_history_menu_select_one_function_slot() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")

    state.key_event("ArrowDown")
    assert graphs.active_index == 1
    state.key_event("ArrowUp")
    assert graphs.active_index == 0

    state.run_action("open_menu", "graphs_history")
    assert state.menu is not None
    assert [row.label for row in state.menu.view().rows] == ["f1(x) = x^2", "f2(x) = …"]
    state.key_event("2")
    assert state.menu is None
    assert graphs.active_index == 1


def test_graph_goto_selects_the_first_empty_function_slot() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.add_function()

    graphs.active_index = 0
    state.key_event("g", ctrl=True)

    assert graphs.active_index == 1


def test_graph_editor_can_insert_a_shared_problem_variable_from_the_menu() -> None:
    state = AppState()
    state.document.problems[0].session.eval("a:=2")
    state.run_action("add_page", "graphs")
    state.run_action("open_menu", "variables")
    assert state.menu is not None
    names = [item.label for item in state.menu.root.items]
    index = names.index("a")
    state.run_action("menu_pick", f"0:{index}")
    graphs = state.graphs
    assert graphs is not None
    assert graphs.functions[0].editing.editor.linear() == "a"


def test_graph_editor_selection_clipboard_undo_and_row_focus() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    state.run_action("insert", "x")
    state.run_action("power", "2")
    state.run_action("enter")
    state.run_action("place", f"1:{format_target([], 0)}")
    state.run_action("insert", "3")
    state.run_action("undo")
    assert graphs.functions[1].editing.editor.is_empty
    state.run_action("redo")
    assert graphs.functions[1].editing.editor.linear() == "3"

    state.run_action("place", f"0:{format_target([], 0)}")
    state.run_action("select_all")
    state.run_action("copy")
    state.run_action("place", f"1:{format_target([], 1)}")
    state.run_action("paste")
    editor = graphs.functions[1].editing.editor
    assert editor.linear() == "3x^(2)"
    assert isinstance(editor.root[-1], Template)
    assert graphs.active_index == 1


def test_graph_editor_templates_and_unsubmitted_drafts_survive_save_load() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    state.run_action("insert", "x")
    state.run_action("power", "2")
    state.run_action("enter")
    state.run_action("place", f"1:{format_target([], 0)}")
    state.run_action("template", "root")
    state.run_action("insert", "x")

    restored = loads(dumps(state.document))
    graphs = graphs_of(restored.current)
    assert graphs is not None
    assert graphs.functions[0].compiled is not None
    assert graphs.functions[0].compiled(3) == 9
    assert isinstance(graphs.functions[0].editing.editor.root[-1], Template)
    draft = graphs.functions[1].editing.editor
    assert isinstance(draft.root[0], Template)
    assert draft.root[0].kind is Kind.ROOT
    assert graphs.functions[1].expression == ""


def test_graph_save_restores_plotted_expression_and_a_separate_edited_draft() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    state.run_action("insert", "x")
    state.run_action("enter")
    state.run_action("graphs_select", "0")  # Enter hid the entry line: f1 again, to edit it
    state.run_action("insert", "+")
    state.run_action("insert", "3")

    restored = loads(dumps(state.document))
    graphs = graphs_of(restored.current)
    assert graphs is not None
    entry = graphs.functions[0]
    assert entry.compiled is not None
    assert entry.compiled(2) == 2
    assert entry.editing.editor.linear() == "x+3"
    graphs.submit_editor(0)
    assert entry.compiled is not None
    assert entry.compiled(2) == 5


def test_graph_save_restores_the_active_function_slot() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x")
    graphs.submit_editor(0)
    graphs.edit(Binding("insert", "+"))
    graphs.edit(Binding("insert", "1"))
    graphs.add_function()
    graphs.active_index = 1

    restored = loads(dumps(state.document))
    restored_graphs = graphs_of(restored.current)
    assert restored_graphs is not None
    assert restored_graphs.active_index == 1
    assert restored_graphs.functions[0].editing.editor.linear() == "x+1"


def test_graph_compile_op_runs_in_the_engine_and_preserves_ans() -> None:
    engine = EngineCore()
    initial = engine.apply(0, [{"op": "eval", "line": "7", "approximate": False}])
    assert initial["result"] is not None

    reply = engine.apply(0, [graph_compile_op("f1", "x^2+1")])
    assert reply["graph_compiles"] is not None
    compiled = reply["graph_compiles"][0]
    assert compiled["name"] == "f1"
    assert compiled["error"] is None
    assert compiled["source"] is not None

    answer = engine.apply(0, [{"op": "eval", "line": "Ans", "approximate": False}])
    assert answer["result"] is not None
    assert answer["result"]["text"] == "7"


def test_graph_compile_is_checked_and_returns_expression_errors() -> None:
    engine = EngineCore()
    reply = engine.apply(0, [graph_compile_op("f1", "x+z")])
    assert reply["graph_compiles"] is not None
    assert reply["graph_compiles"][0]["source"] is None
    # CASSim's words, with no internal parameter name in them (run 12 AE3)
    assert reply["graph_compiles"][0]["error"] == UNDEFINED_NAME
    with pytest.raises(EngineError, match="invalid graph function name"):
        engine.apply(0, [{"op": "graph_compile", "name": "bad", "expression": "x"}])


def test_graph_compile_takes_another_variable() -> None:
    """A ClassPad r= line is in θ and an x= line in y (check 4, P12); only x, y, t and θ."""
    engine = EngineCore()
    reply = engine.apply(0, [graph_compile_op("r6", "2θ", "θ")])
    compiled = reply.get("graph_compiles", [])[0]
    assert compiled["error"] is None
    assert compiled["source"] is not None
    assert graph_compile_op("y1", "x") == {"op": "graph_compile", "name": "y1", "expression": "x"}
    with pytest.raises(EngineError, match="invalid graph variable"):
        engine.apply(0, [{"op": "graph_compile", "name": "x8", "expression": "z", "variable": "z"}])


def test_remote_graph_compile_reaches_the_model_and_save_load_replays() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graphs.submit(0, "x+2")
    sent = remote.take()
    reply = engine.apply(0, sent)
    remote.accept(sent, reply)
    graphs.update()
    assert graphs.functions[0].compiled is not None
    assert graphs.functions[0].compiled(3) == 5
    curves = graphs.scene(400, 280).layer("curves")
    assert curves is not None
    assert isinstance(curves.shapes[0], Polyline)

    document = Document()
    page = document.add_page(PageKind.GRAPHS)
    graphs = graphs_of(page)
    assert graphs is not None
    graphs.submit(0, "x+2")
    text = dumps(document)
    restored = loads(text)
    restored_graphs = graphs_of(restored.current)
    assert restored_graphs is not None
    assert restored_graphs.functions[0].expression == "x+2"
    assert restored_graphs.functions[0].compiled is not None
    assert restored_graphs.functions[0].compiled(3) == 5


def test_local_graph_creation_uses_a_new_function_name_on_each_page() -> None:
    document = Document()
    first = graphs_of(document.add_page(PageKind.GRAPHS))
    assert first is not None
    first.submit(0, "x")
    second = graphs_of(document.add_page(PageKind.GRAPHS))
    assert second is not None
    assert second.functions[0].name == "f2"


def test_multiple_graph_pages_reload_without_creating_extra_function_rows() -> None:
    """FR-DOC-003: function slots on later Graphs pages survive document replay."""
    document = Document()
    for expression in ("x", "x+1", "x+2"):
        graphs = graphs_of(document.add_page(PageKind.GRAPHS))
        assert graphs is not None
        graphs.submit(0, expression)

    restored = loads(dumps(document))
    for index, page in enumerate(restored.problems[0].pages[1:], start=1):
        graphs = graphs_of(page)
        assert graphs is not None
        assert [entry.name for entry in graphs.functions] == [f"f{index}", f"f{index + 1}"]
        assert graphs.functions[0].compiled is not None
        assert graphs.functions[0].compiled(2) == index + 1


def test_f99_does_not_create_an_unusable_f100_entry() -> None:
    graphs = Graphs(Session(), tuple(f"f{number}" for number in range(1, 99)))
    assert graphs.functions[0].name == "f99"
    graphs.submit(0, "x")
    assert len(graphs.functions) == 1


def test_f99_reloads_when_earlier_function_slots_are_reserved() -> None:
    """FR-DOC-003: a high-numbered Graphs function keeps its name on reload."""
    state = AppState()
    state.run_action("insert", "f98(x):=x")
    state.run_action("enter")
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x+1")

    restored = loads(dumps(state.document))
    graphs = graphs_of(restored.current)
    assert graphs is not None
    assert [entry.name for entry in graphs.functions] == ["f99"]
    assert graphs.functions[0].compiled is not None
    assert graphs.functions[0].compiled(2) == 3


def test_function_colours_follow_the_function_number_in_ti_order() -> None:
    """FR-GRAPH-001: blue, red, black, magenta, green, orange, brown, then round again (R5-D36,
    G-D12h: f8 is blue and f9 red)."""
    names = [f"f{number}" for number in range(1, 10)]
    assert [function_colour(name) for name in names] == [
        "graph_blue",
        "graph_red",
        "ink",
        "graph_magenta",
        "graph_green",
        "graph_orange",
        "graph_brown",
        "graph_blue",
        "graph_red",
    ]
    assert tuple(function_colour(name) for name in names[:7]) == FUNCTION_COLOURS


def test_a_curve_keeps_its_colour_across_pages_of_a_problem() -> None:
    """FR-GRAPH-001: the colour follows fN, so f2 on a second page is red, not blue."""
    document = Document()
    first = graphs_of(document.add_page(PageKind.GRAPHS))
    assert first is not None
    first.submit(0, "x")
    second = graphs_of(document.add_page(PageKind.GRAPHS))
    assert second is not None
    second.submit(0, "x+1")
    curves = second.scene(400, 280).layer("curves")
    assert curves is not None
    assert {shape.stroke.colour for shape in curves.shapes if isinstance(shape, Polyline)} == {
        "graph_red"
    }
    first_curves = first.scene(400, 280).layer("curves")
    assert first_curves is not None
    assert {
        shape.stroke.colour for shape in first_curves.shapes if isinstance(shape, Polyline)
    } == {"graph_blue"}


def test_a_function_set_from_text_keeps_its_templates() -> None:
    """FR-CALC-004: text from a saved file or a menu is parsed into templates (decision 0035), so
    `(x-1)^2-1` keeps `2` as its exponent and a saved fraction comes back stacked."""
    graphs = Graphs(Session())
    graphs.submit(0, "(x-1)^2-1+((1)/(2))")
    editor = graphs.functions[0].editing.editor
    templates = [node for node in editor.root if isinstance(node, Template)]
    assert [t.kind for t in templates] == [Kind.POWER, Kind.FRACTION]
    assert templates[0].slots == [["2"]]
    assert editor.pos == len(editor.root)


def test_a_restriction_is_labelled_with_a_brace() -> None:
    """R6-A9: `x^2|x>0` is labelled `f1(x)={x², x>0`; a `|` substitution is not a brace."""
    graphs = Graphs(Session())
    graphs.submit(0, "x^2|x>0")
    assert graphs.functions[0].latex == r"\begin{cases}x{}^{2}, & x\gt 0\end{cases}"
    graphs.submit(0, "x^2|x=2")
    assert r"\begin{cases}" not in graphs.functions[0].latex


def test_an_empty_last_condition_of_a_piecewise_is_labelled_else() -> None:
    """R6-A9: the piecewise template with no last condition reads `Else`."""
    graphs = Graphs(Session())
    editor = graphs.functions[0].editing.editor
    editor.insert_template(Kind.PIECEWISE)
    template = editor.root[0]
    assert isinstance(template, Template)
    template.slots[0][:] = list("x+1")
    template.slots[1][:] = list("x<0")
    template.slots[2][:] = list("x")
    graphs.submit(0, editor.linear())
    assert graphs.functions[0].latex.endswith(r"x, & \mathrm{Else}\end{cases}")


def _curve_xs(graphs: Graphs) -> list[float]:
    curves = graphs.scene(400, 280).layer("curves")
    assert curves is not None
    window, xs = graphs.window, []
    for shape in curves.shapes:
        if isinstance(shape, Polyline):
            xs.extend(
                window.x_min + x * (window.x_max - window.x_min) / 400 for x, _ in shape.points
            )
    return xs


@pytest.mark.parametrize(
    ("expression", "low", "high"),
    [
        ("sqrt(x)", 0, 10),
        ("ln(x)", 0, 10),
        ("1/sqrt(4-x^2)", -2, 2),
        ("x^(1/3)", -10, 10),
    ],
)
def test_a_function_is_drawn_only_where_it_is_real(
    expression: str, low: float, high: float
) -> None:
    """R6-A10 and Simon's note 3: no error, no message, and only the real part is drawn;
    `x^(1/3)` is the real cube root, so it is drawn for x<0 too."""
    graphs = Graphs(Session())
    graphs.submit(0, expression)
    assert graphs.functions[0].error == ""
    xs = _curve_xs(graphs)
    assert xs
    step = (graphs.window.x_max - graphs.window.x_min) / 400
    assert min(xs) >= low - step
    assert max(xs) <= high + step
    if expression == "x^(1/3)":
        assert min(xs) < -9


def _graphs_state(*expressions: str) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for index, expression in enumerate(expressions):
        graphs.submit(index, expression)
    return state, graphs


def test_an_operator_typed_first_in_a_graph_entry_takes_no_ans() -> None:
    """Simon's note 1 (2026-11-22): the Calculator's `Ans` prefix stays out of graph entries."""
    state, graphs = _graphs_state()
    state.key_event("-")
    state.key_event("x")
    assert graphs.functions[graphs.active_index].editing.editor.linear() == "-x"


def test_tab_opens_the_first_empty_function() -> None:
    """Simon's note 2: Tab on a Graphs page opens the entry line on the first empty fN, as
    ctrl+G does."""
    state, graphs = _graphs_state("x^2", "x+1")
    graphs.select_function(0)
    state.key_event("Tab")
    assert graphs.functions[graphs.active_index].name == "f3"


def test_a_drag_on_an_axis_rescales_about_the_origin() -> None:
    """R6-A1 (Handheld view): a drag starting on either axis is a rescale about the origin,
    not a pan; away from the origin zooms in, toward it zooms out. Off the axes it pans.
    CASSim rescales the dragged axis alone (Simon, 2026-11-30); a pinch does both."""
    origin = (159.0, 106.0)
    assert axis_grabbed(origin, (175.0, 108.0)) == "x"
    assert axis_grabbed(origin, (157.0, 80.0)) == "y"
    assert axis_grabbed(origin, (200.0, 150.0)) is None
    assert axis_grabbed(origin, (161.0, 107.0)) is None  # at the origin: a pan
    assert axis_drag_factor("x", origin, (175.0, 108.0), (195.0, 108.0)) == pytest.approx(16 / 36)
    assert axis_drag_factor("y", origin, (157.0, 80.0), (157.0, 93.0)) == pytest.approx(26 / 13)
    assert axis_drag_factor("x", origin, (175.0, 108.0), (140.0, 108.0)) == 1.0  # across: none
    graphs = Graphs(Session())
    graphs.scene(318, 212)  # the plot size the gesture works in
    before = graphs.window
    graphs.gesture(0, 0, 0.5, 159.0, 106.0)
    assert graphs.window.x_max == pytest.approx(before.x_max / 2)
    assert graphs.window.y_max == pytest.approx(before.y_max / 2)
    state = AppState()
    state.run_action("add_page", "graphs")
    page = state.graphs
    assert page is not None
    page.scene(318, 212)
    before = page.window
    state.run_action("graphs_gesture", "0,0,0.5,159,106,x")  # a drag along the x axis
    assert page.window.x_max == pytest.approx(before.x_max / 2)
    assert page.window.y_max == pytest.approx(before.y_max)
    state.run_action("graphs_gesture", "0,0,0.5,159,106,y")
    assert page.window.x_max == pytest.approx(before.x_max / 2)
    assert page.window.y_max == pytest.approx(before.y_max / 2)


def test_ans_is_refused_in_a_graph_and_var_types_a_function_with_its_brackets() -> None:
    """Emulator run 7, R7-B11: `Ans` in a graph's entry gives an error on Enter and stays to be
    edited; the var list types `f1()` with the cursor between the brackets."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.submit(1, "Ans+1")
    assert graphs.functions[1].error == GRAPH_ANS
    assert graphs.functions[1].compiled is None
    assert graphs.functions[1].editing.editor.linear() == "Ans+1"
    graphs.submit(1, "")
    graphs.active_index = 1
    menu = state._variables_menu()
    assert menu is not None
    item = next(item for item in menu.items if item.arg.startswith("f1("))
    assert item.action == "insert_linear"
    state.run(Binding("insert_linear", item.arg))
    editor = graphs.functions[1].editing.editor
    assert editor.linear() == "f1()"


def test_the_entry_line_hides_after_enter_or_esc_and_tab_brings_it_back() -> None:
    """FR-GRAPH-002: the plot gets the entry line's room once a function is entered, as on the
    device; Tab, ctrl+G, the menu or typing bring the line back (Simon, 2026-11-30)."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    assert graphs.entry_visible  # a new page shows it
    state.key_event("x")
    state.key_event("Enter")
    assert graphs.functions[0].expression == "x"
    assert not graphs.entry_visible
    state.key_event("ArrowUp")  # nothing to move in
    state.key_event("Backspace")
    assert graphs.active_index == 0
    assert not graphs.entry_visible
    state.key_event("Tab")
    assert graphs.entry_visible
    assert graphs.active_index == 1  # on the first empty function
    state.key_event("Escape")
    assert not graphs.entry_visible
    state.key_event("2")  # typing brings it back, and is typed
    assert graphs.entry_visible
    assert graphs.functions[1].editing.editor.linear() == "2"
    state.key_event("Escape")
    state.run_action("graphs_select", "0")  # chosen from the history menu
    assert graphs.entry_visible
    assert graphs.active_index == 0


def test_an_entry_with_an_error_keeps_its_line() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    state.key_event("Enter")  # nothing typed: the line goes, with no error to keep it
    assert not graphs.functions[0].error
    assert not graphs.entry_visible
    state.key_event("x")
    state.key_event("Enter")
    state.key_event("Tab")
    assert graphs.active_index == 1
    for key in "ans":
        state.key_event(key)
    state.key_event("Enter")
    assert graphs.functions[1].error
    assert graphs.entry_visible
    state.key_event("Escape")
    assert graphs.entry_visible  # the error is still to be read
    state.key_event("ArrowUp")  # on to a function with no error: the line is in use, and stays
    assert graphs.active_index == 0
    assert graphs.entry_visible
    state.key_event("Escape")
    assert not graphs.entry_visible


def test_undo_steps_the_hidden_entry_line_before_the_document() -> None:
    """With the line hidden, the first ctrl+Z after a function was entered undid the page."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    state.key_event("x")
    state.key_event("Enter")
    assert not graphs.entry_visible
    state.run_action("undo")
    assert state.graphs is graphs  # the page is still there
    assert graphs.entry_visible  # and the line shows what was stepped back


def test_the_hidden_entry_line_is_saved() -> None:
    """FR-DOC-003"""
    state = AppState()
    state.run_action("add_page", "graphs")
    state.key_event("x")
    state.key_event("Enter")
    restored = graphs_of(loads(dumps(state.document)).current)
    assert restored is not None
    assert not restored.entry_shown


def test_the_context_menu_is_for_what_was_clicked() -> None:
    """FR-GRAPH-002. The device's lists, in its order and with its numbers (emulator runs
    graphs2 and graphs4, D2): empty space, an axis, a graph, a graph's label."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.scene(318, 212)

    def opened(target: str) -> list[tuple[str, str, bool]]:
        state.menu = None
        state.run_action("context_menu", f"graphs_context_{target}" if target else "")
        assert state.menu is not None
        return [(item.key, item.label, item.enabled) for item in state.menu.root.items]

    assert [key + " " + label for key, label, _ in opened("")] == [  # from the keys
        "1 Recent",
        "2 Hide/show",
        "3 Select",
        "4 Window / zoom",
        "5 Text",
        "6 Delete all",
        "7 Erase geometry trace",
        "8 Pin",
    ]
    assert [label for _, label, enabled in opened("plot") if enabled] == [
        "Hide/show",
        "Select",
        "Window / zoom",
        "Text",
        "Delete all",
    ]
    assert [key for key, _, _ in opened("axis")] == list("1234567")
    assert [label for _, label, enabled in opened("axis") if enabled] == [
        "Hide/show",
        "Window / zoom",
    ]
    graph = opened("graph:f1")
    assert [key for key, _, _ in graph] == list("123456789ABC")
    assert [label for _, label, enabled in graph if enabled] == [
        "Label",
        "Attributes",
        "Hide",
        "Delete",
        "Edit relation",
        "Trace",
        "Analyze graph",
        "Table",
        "Pin",
        "Color",
    ]
    assert [label for _, label, enabled in opened("label:f1") if enabled] == [
        "Hide",
        "Delete",
        "Pin",
        "Color",
    ]
    assert graph_context.target_at(graphs, 159, 106) == "graph:f1"  # the vertex, mid plot
    assert graph_context.target_at(graphs, 40, 180) == "plot"


def test_a_graphs_context_menu_acts_on_its_graph_text_or_point() -> None:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.scene(318, 212)
    asked: list[str] = []
    state.show_wizard = lambda wizard: asked.append(wizard.title)
    state.run_action("graphs", "attributes_of:f1")
    state.prepare()  # a dialog the page wants opened is opened before it is drawn
    assert asked == ["Attributes: graph f1"]
    state.run_action("graphs_toggle", "f1")  # Hide
    assert not graphs.functions[0].visible
    graphs.texts.append(graph_actions.TextObject(1.0, 1.0, "a"))
    graphs.objects.append(graph_analyze.AnalysisObject("point", ("f1",), (2.0,)))
    state.run_action("context_menu", "graphs_context_text:0")
    assert state.menu is not None
    delete = state.menu.root.items[2]
    assert (delete.label, delete.enabled) == ("Delete", True)
    assert delete.action == "graphs"
    state.menu = None  # picked: the menu closes, and its action runs
    state.run_action("graphs", delete.arg)
    assert graphs.texts == []
    state.run_action("graphs", "delete_object:0")
    assert graphs.objects == []


def _axis_page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x")
    state.key_event("Escape")  # the entry line away: keys go to the page
    graphs.scene(318, 212)
    return state, graphs


def _type(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)


def test_an_end_value_is_picked_then_opened_and_typed_over() -> None:
    """FR-GRAPH-002 (Simon, 2026-11-30): a click picks an axis's end value, a click on the
    picked one opens it, what is typed replaces it, and Enter sets that bound of the window."""
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmax")
    assert graphs.axis_edit is not None
    assert not graphs.axis_edit.editing  # picked only
    state.run_action("graphs", "axis_tap:xmax")
    assert graphs.axis_edit.editing
    assert graphs.axis_edit.text == "10"
    _type(state, "25")  # the first key replaces the value
    assert graphs.axis_edit.text == "25"
    state.key_event("Backspace")
    _type(state, "0")
    state.key_event("Enter")
    assert graphs.axis_edit is None
    assert graphs.window.x_max == 20
    assert graphs.window.x_min == -10


def test_tab_goes_round_the_four_ends_clockwise() -> None:
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmax")
    state.key_event("Enter")  # Enter opens the picked one too
    _type(state, "8")
    seen = []
    for typed in ("-4", "-8", "4"):
        state.key_event("Tab")
        assert graphs.axis_edit is not None
        seen.append(graphs.axis_edit.name)
        _type(state, typed)
    state.key_event("Tab")
    assert graphs.axis_edit is not None
    assert [*seen, graphs.axis_edit.name] == ["ymin", "xmin", "ymax", "xmax"]
    state.key_event("Escape")
    assert graphs.axis_edit is None
    assert graphs.window == Window(-8, 8, -4, 4)


def test_a_value_that_will_not_do_keeps_the_label_open() -> None:
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmin")
    state.run_action("graphs", "axis_tap:xmin")
    _type(state, "50")  # past the other end
    state.key_event("Enter")
    assert graphs.axis_edit is not None
    assert graphs.window.x_min == -10
    state.key_event("Escape")  # Esc drops it
    assert graphs.axis_edit is None
    assert graphs.window.x_min == -10


def test_the_first_ticks_value_sets_the_spacing_of_its_axis() -> None:
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xscale")
    state.run_action("graphs", "axis_tap:xscale")
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.text == "1"  # the automatic spacing
    _type(state, "2.5")
    state.key_event("Tab")  # on to the other axis's
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.name == "yscale"
    _type(state, "2")
    state.key_event("Enter")
    assert (graphs.x_scale, graphs.y_scale) == (2.5, 2)
    assert graph_axis.ticks(graphs.x_scale, -10, 10) == (-10, -7.5, -5, -2.5, 0, 2.5, 5, 7.5, 10)
    labels = graph_axis.labels(Viewport(graphs.window, 318, 212), True, (2.5, 2))
    assert (labels["xscale"].text, labels["yscale"].text) == ("2.5", "2")
    # too many ticks to draw: automatic until the window suits it again
    assert graph_axis.ticks(0.001, -10, 10) == graph_axis.ticks(None, -10, 10)
    again = loads(dumps(state.document))  # kept with the page
    reloaded = graphs_of(again.current)
    assert reloaded is not None
    assert (reloaded.x_scale, reloaded.y_scale) == (2.5, 2)


def test_a_picked_label_is_framed_and_an_open_one_shows_what_is_typed() -> None:
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:ymax")
    scene = graphs.scene(318, 212)
    tool = next(layer for layer in scene.layers if layer.name == "tool")
    assert [type(shape).__name__ for shape in tool.shapes] == ["Segments"]
    state.run_action("graphs", "axis_tap:ymax")
    _type(state, "9")
    scene = graphs.scene(318, 212)
    tool = next(layer for layer in scene.layers if layer.name == "tool")
    assert [shape.text for shape in tool.shapes if isinstance(shape, Label)] == ["9|"]
    grid = next(layer for layer in scene.layers if layer.name == "grid")
    assert "6.67" not in [shape.text for shape in grid.shapes if isinstance(shape, Label)]
    state.run_action("graphs_gesture", "5,0,1,0,0")  # the plot is moved: the label is let go
    assert graphs.axis_edit is None


def test_ctrl_with_a_delete_key_acts_by_word_while_typing() -> None:
    """The physical keyboard's ctrl with Backspace or Delete, as in any text box (Simon,
    2026-11-30). ctrl+Left and ctrl+Right change page even while typing: on the Teacher Software
    they are not word moves (emulator run 8, R8-D2 H7 b)."""
    state = AppState()
    calculator = calculator_of(state.document.current)
    assert calculator is not None
    assert state.binding_for("ArrowLeft", ctrl=True) == Binding("prev_page")
    assert state.binding_for("Backspace", ctrl=True) is None
    for character in "sin(x)+cos":
        state.key_event(character)
    assert state.binding_for("ArrowLeft", ctrl=True) == Binding("prev_page")
    assert state.binding_for("ArrowRight", ctrl=True) == Binding("next_page")
    state.key_event("ArrowLeft")
    state.key_event("ArrowLeft")
    state.key_event("ArrowLeft")
    state.key_event("y")
    assert calculator.editor.linear() == "sin(x)+ycos"
    state.key_event("Backspace", ctrl=True)  # the word to the left: y
    assert calculator.editor.linear() == "sin(x)+cos"
    state.key_event("Delete", ctrl=True)  # the word to the right
    assert calculator.editor.linear() == "sin(x)+"
    state.key_event("Delete", ctrl=True)  # nothing to the right: nothing goes
    assert calculator.editor.linear() == "sin(x)+"


def test_a_tick_spacing_too_wide_for_the_window_is_not_used() -> None:
    """A spacing wider than half the window left an axis with no tick but 0, and so no tick
    value to click to change it. Zoom Standard puts the spacings back to automatic."""
    state, graphs = _axis_page()
    graphs.x_scale = 100.0
    assert graph_axis.ticks(graphs.x_scale, -10, 10) == graph_axis.ticks(None, -10, 10)
    assert "xscale" in graph_axis.labels(Viewport(graphs.window, 318, 212), True, (100.0, None))
    graphs.y_scale = 2.0
    state.run_action("graphs_standard")
    assert (graphs.x_scale, graphs.y_scale) == (None, None)


def test_an_open_axis_value_lets_other_actions_through() -> None:
    """With a value open, a click in the entry line or a menu's item did nothing."""
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    _type(state, "20")
    state.run_action("graphs_view", "axes")  # Menu > View > Hide axes
    assert graphs.axis_edit is None
    assert not graphs.show_axes
    assert graphs.window.x_max == 10  # what was typed is dropped
    state.run_action("graphs_view", "axes")
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    _type(state, "20")
    state.run_action("graphs", "axis_tap:")  # a click on empty plot: kept, and let go
    assert graphs.axis_edit is None
    assert graphs.window.x_max == 20
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("add_page", "calculator")  # the page is left
    assert graphs.axis_edit is None


def test_a_refused_axis_value_goes_back_to_what_it_was_and_pi_can_be_typed() -> None:
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    _type(state, "-20")  # below the other end
    state.key_event("Enter")
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.text == "10"  # put back, still open
    for typed in ("2", "·", "π"):
        state.run_action("insert", typed)
    state.key_event("Enter")
    assert graphs.window.x_max == pytest.approx(2 * math.pi)


def test_an_opened_value_is_drawn_selected_so_tab_then_typing_replaces_it() -> None:
    """FR-GRAPH-002 (Simon, 2026-12-02): an opened end value or tick value starts selected,
    as a text box's does after Tab, so the next value is typed over without deleting it; an
    arrow lets go of the selection and typing then adds to the value."""
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    viewport = Viewport(graphs.window, 318, 212)

    def drawn() -> tuple[bool, str]:
        shapes = graph_axis.edit_shapes(graphs, viewport)
        selected = any(isinstance(s, Fill) and s.colour == "selection" for s in shapes)
        text = next(s.text for s in shapes if isinstance(s, Label))
        return selected, text

    assert drawn() == (True, "10")  # selected, no cursor
    state.key_event("Tab")  # on to ymin, selected in its turn
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.name == "ymin"
    assert drawn()[0]
    _type(state, "-3")
    assert drawn() == (False, "-3|")
    state.key_event("Tab")  # xmin
    state.key_event("ArrowRight")  # lets go of the selection
    assert drawn()[0] is False
    _type(state, "5")
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.text == "-105"


def test_the_pages_display_digits_set_its_axis_values_and_coordinates() -> None:
    """FR-GRAPH-002 (Simon, 2026-12-02): Menu > 9 Settings sets the page's own Display
    Digits (Float 3 on a new page, graphs2 D1), which its axis values, coordinates and
    readouts follow, and a value opens for typing as it is drawn. The document's Display
    digits are the Calculator's and do not change them."""
    state, graphs = _axis_page()
    graphs.session.settings = replace(graphs.session.settings, digits="float8")
    assert graphs.label_digits == "float3"
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    state.run_action("graphs", "dialog:settings")
    assert [field.label for field in shown[0].fields] == ["Display digits"]
    assert shown[0].defaults() == {"digits": "float3"}
    assert state.finish_wizard(shown[0], {"digits": "fix2"}) == []
    assert graphs.label_digits == "fix2"
    named = graph_axis.labels(Viewport(graphs.window, 318, 212), True, (None, None), "fix2")
    assert named["ymax"].text == "6.67"
    assert named["xmax"].text == "10.00"
    assert graph_tools.coordinate_text(0.5, "fix2") == "0.50"
    assert graph_tools.coordinate_text(0.0009) == "9.ᴇ-4"  # Float 3, as on the device
    state.run_action("graphs", "axis_tap:xmax")
    state.run_action("graphs", "axis_tap:xmax")
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.text == "10.00"
    state.key_event("Escape")
    graphs.label_digits = "float5"
    assert (
        graph_axis.labels(Viewport(graphs.window, 318, 212), True, (None, None), "float5")[
            "ymax"
        ].text
        == "6.6667"
    )
    state.run_action("graphs", "axis_tap:ymax")
    state.run_action("graphs", "axis_tap:ymax")
    state.key_event("Enter")  # nothing typed: the window keeps its own value
    assert graphs.window.y_max == 20 / 3
    restored = graphs_of(loads(dumps(state.document)).current)  # saved with the page
    assert restored is not None
    assert restored.label_digits == "float5"


def test_an_arrow_then_enter_keeps_the_windows_own_value() -> None:
    """Review of batch 2026-12-02: the value opens as drawn (6.67 in Float 3); an arrow then
    Enter, with nothing typed, must not round the window to it. Delete clears a selected
    value."""
    state, graphs = _axis_page()
    state.run_action("graphs", "axis_tap:ymax")
    state.run_action("graphs", "axis_tap:ymax")
    state.key_event("ArrowRight")
    state.key_event("Enter")
    assert graphs.window.y_max == 20 / 3
    state.run_action("graphs", "axis_tap:ymax")
    state.run_action("graphs", "axis_tap:ymax")
    state.key_event("Delete")
    assert graphs.axis_edit is not None
    assert graphs.axis_edit.text == ""


def _leaves(item: MenuItem) -> list[MenuItem]:
    if item.items:
        return [leaf for inner in item.items for leaf in _leaves(inner)]
    return [item]


def _context_page() -> tuple[AppState, Graphs, list[str]]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2-1")
    graphs.set_window(Window(-5, 5, -5, 5))  # not the standard window: Zoom - Standard shows
    graphs.tools.user_window = Window(-2, 2, -2, 2)  # and Zoom - User has one to go back to
    state.key_event("Escape")  # the entry line away
    graphs.texts.append(graph_actions.TextObject(1.0, 1.0, "a"))
    graphs.objects.append(graph_analyze.AnalysisObject("point", ("f1",), (2.0,)))
    graphs.scene(318, 212)
    shown: list[str] = []
    state.show_wizard = lambda wizard: shown.append(wizard.title)
    state.ask_confirm = lambda *args: shown.append(str(args[0]))
    return state, graphs, shown


def _seen(state: AppState, graphs: Graphs, shown: list[str]) -> str:
    tools = graphs.tools
    return repr(
        (
            dump_graphs(graphs),
            graphs.hidden_labels,
            graphs.selected,
            tools.tool,
            tools.analysis,
            tools.request,
            graphs.entry_shown,
            graphs.active_index,
            shown,
        )
    )


@pytest.mark.parametrize("target", ["plot", "axis", "graph:f1", "label:f1", "text:0", "point:0"])
def test_every_context_menu_item_does_something_or_says_it_is_not_built(target: str) -> None:
    """FR-GRAPH-002, FR-GRAPH-008 (Simon, 2026-12-07, TIN-G12: "no options are implemented!"):
    on a Graphs page, every item of a right-click menu that is not greyed changes something, and
    every greyed one says "Not in CASSim yet" (SDD-15: greyed, not hidden)."""
    state, graphs, shown = _context_page()
    root = graph_context.menu(graphs, target)
    assert root is not None
    for leaf in _leaves(root):
        if not leaf.enabled:
            assert leaf.hint in {NOT_YET, graph_analyze.NEEDS_TWO}, leaf.label
            continue
        state, graphs, shown = _context_page()
        before = _seen(state, graphs, shown)
        state.run_action(leaf.action or "graphs", leaf.arg)
        state.prepare()
        assert _seen(state, graphs, shown) != before, f"{target}: {leaf.label} does nothing"


def test_a_labels_delete_hides_it_and_the_graphs_label_item_brings_it_back() -> None:
    """FR-GRAPH-008 (TIN-G12; a guess, decision 0034 item 25): Delete on a graph's label takes
    the label away and leaves the graph; Label in the graph's menu shows it again; each is one
    ctrl+Z step, and it is saved with the page. Table opens the table with that graph."""
    state, graphs, _ = _context_page()
    label = graph_context.menu(graphs, "label:f1")
    assert label is not None
    delete = label.items[2]
    assert (delete.label, delete.enabled) == ("Delete", True)
    state.run_action("graphs", delete.arg)
    assert graphs.hidden_labels == {"f1"}
    assert graphs.functions[0].expression == "x^2-1"
    assert dump_graphs(graphs)["hidden_labels"] == ["f1"]
    assert graphs.undo()
    assert graphs.hidden_labels == set()
    graph = graph_context.menu(graphs, "graph:f1")
    assert graph is not None
    state.run_action("graphs", graph.items[1].arg)  # 2 Label
    assert graphs.hidden_labels == {"f1"}
    state.run_action("graphs", graph.items[1].arg)
    assert graphs.hidden_labels == set()
    state.run_action("graphs", graph.items[8].arg)  # 9 Table
    assert graphs.table is not None
    assert graphs.table.columns == ["f1"]
