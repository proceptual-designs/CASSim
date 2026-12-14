"""FR-GRAPH-001: parametric and polar graphs on a Noether Graphs page."""

import math

from cassim.device.engine import EngineCore, RemoteSession, graph_compile_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages.graphs import (
    DEFAULT_SPAN,
    PARAMETRIC,
    POLAR,
    Graphs,
    entry_text,
    function_colour,
    graphs_of,
    span_wizard,
)
from cassim.devices.nspire.screen import thumbnail
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.sampling import Window
from cassim.graph.scene import Polyline


def _graphs_page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _menu(state: AppState, *keys: str) -> None:
    state.key_event("F2")
    for key in keys:
        state.key_event(key)


def _type(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)


def _curve_points(graphs: Graphs) -> list[tuple[float, float]]:
    """The points of every curve drawn, in graph units (window -10..10 on a 400 by 400 plot)."""
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    window = graphs.window
    points = []
    for shape in layer.shapes:
        assert isinstance(shape, Polyline)
        for sx, sy in shape.points:
            x = window.x_min + sx * (window.x_max - window.x_min) / 400
            y = window.y_max - sy * (window.y_max - window.y_min) / 400
            points.append((x, y))
    return points


def test_menu_parametric_types_both_lines_and_draws_the_unit_circle() -> None:
    """Menu > 3 Graph entry/edit > 4 Parametric: x1(t) =, Enter, y1(t) =, Enter draws it."""
    state, graphs = _graphs_page()
    graphs.window = Window(-2, 2, -2, 2)
    _menu(state, "3", "4")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.names, entry.variable) == (PARAMETRIC, ("x1", "y1"), "t")
    assert entry.span == DEFAULT_SPAN
    _type(state, "cos(t")
    state.key_event("Enter")  # on to the y1(t) line
    assert entry.part == 1
    assert graphs.entry_shown
    _type(state, "sin(t")
    state.key_event("Enter")
    assert entry.error == ""
    assert (entry.expression, entry.expression2) == ("cos(t)", "sin(t)")
    assert entry_text(entry) == "x1(t)=cos(t), y1(t)=sin(t)"
    points = _curve_points(graphs)
    assert len(points) > 40
    assert all(math.isclose(math.hypot(x, y), 1, abs_tol=0.02) for x, y in points)
    # x1 and y1 are functions of the Problem, as on the device
    calculator = state.document.problems[0].session
    assert calculator.eval("y1(π/2)").text == "1"
    # a new empty parametric entry waits after it; the functions are left alone
    assert [item.name for item in graphs.functions] == ["f1", "x1", "x2"]


def test_polar_draws_a_circle_of_radius_two_and_trace_passes_it_by() -> None:
    state, graphs = _graphs_page()
    _menu(state, "3", "5")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.name, entry.variable) == (POLAR, "r1", "θ")
    _type(state, "2")
    state.key_event("Enter")
    points = _curve_points(graphs)
    assert all(math.isclose(math.hypot(x, y), 2, abs_tol=0.05) for x, y in points)
    assert entry.compiled is None  # what works on y = f(x) alone passes it by
    assert function_colour("r1") == function_colour("f1")
    assert function_colour("x2") == function_colour("f2")


def test_a_parametric_graph_needs_both_lines() -> None:
    _, graphs = _graphs_page()
    graphs.open_kind(PARAMETRIC)
    index = graphs.active_index
    graphs.submit(index, "t", "")
    assert graphs.functions[index].error == "Enter an expression for x1(t) and y1(t)."
    assert not _curve_points(graphs)


def test_the_range_dialog_sets_t_and_the_curve_follows() -> None:
    """The t range under the lines opens a dialog: tmin, tmax, tstep (values as Window
    Settings shows them)."""
    state, graphs = _graphs_page()
    graphs.window = Window(-2, 2, -2, 2)
    graphs.open_kind(PARAMETRIC)
    index = graphs.active_index
    graphs.submit(index, "cos(t)", "sin(t)")
    wizard = span_wizard(graphs)
    assert [(box.name, box.label, box.default) for box in wizard.fields] == [
        ("min", "tmin", "0"),
        ("max", "tmax", "2·π"),
        ("step", "tstep", "0.13089969389957"),
    ]
    assert wizard.check is not None
    assert wizard.check({"min": "1", "max": "0", "step": "0"}) == [
        "tmin must be less than tmax",
        "tstep must be more than 0",
    ]
    values = {"min": "0", "max": "π/2", "step": "π/48"}
    assert not wizard.check(values)
    assert wizard.steps is not None
    for binding in wizard.steps(values):
        state.run_action(binding.action, binding.arg)
    assert graphs.functions[index].span == (0, math.pi / 2, math.pi / 48)
    points = _curve_points(graphs)
    assert all(x >= -1e-9 and y >= -1e-9 for x, y in points)  # a quarter circle


def test_up_and_down_move_between_the_lines_then_the_same_kind() -> None:
    state, graphs = _graphs_page()
    graphs.submit(0, "x")
    graphs.open_kind(PARAMETRIC)
    graphs.submit(graphs.active_index, "t", "t^2")
    graphs.open_kind(PARAMETRIC)
    second = graphs.active_index
    assert graphs.functions[second].name == "x2"
    state.key_event("ArrowUp")  # to x1's y line, not a function
    assert graphs.functions[graphs.active_index].name == "x1"
    assert graphs.functions[graphs.active_index].part == 1
    state.key_event("ArrowUp")
    assert graphs.functions[graphs.active_index].part == 0
    # ctrl+G, Menu > Function: back to the functions
    _menu(state, "3", "1")
    assert graphs.functions[graphs.active_index].name == "f2"


def test_parametric_and_polar_graphs_survive_save_load() -> None:
    """FR-DOC-003: the entries, a parametric graph's y line and the range are saved."""
    state, graphs = _graphs_page()
    graphs.open_kind(PARAMETRIC)
    graphs.submit(graphs.active_index, "cos(t)", "sin(2t)")
    state.run_action("graphs", f"span:{graphs.active_index}:0.0,3.0,0.5")
    graphs.open_kind(POLAR)
    graphs.submit(graphs.active_index, "θ")

    restored = graphs_of(loads(dumps(state.document)).current)
    assert restored is not None
    by_name = {entry.name: entry for entry in restored.functions}
    assert by_name["x1"].expression2 == "sin(2t)"
    assert by_name["x1"].span == (0, 3, 0.5)
    assert by_name["x1"].drawn
    assert by_name["r1"].drawn
    assert any(entry.name == "f1" for entry in restored.functions)
    assert thumbnail(state.document.current)[1:] == (
        "x1(t)=cos(t), y1(t)=sin(2t)",
        "r1(θ)=θ",
    )


def test_delete_all_deletes_x1_and_y1_from_the_problem() -> None:
    state, graphs = _graphs_page()
    graphs.open_kind(PARAMETRIC)
    graphs.submit(graphs.active_index, "t", "t")
    session = state.document.problems[0].session
    assert session.is_defined("y1")
    graphs.delete_all()
    assert not session.is_defined("x1")
    assert not session.is_defined("y1")


def test_the_engine_compiles_both_parts_before_the_curve_is_drawn() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graphs.window = Window(-2, 2, -2, 2)
    graphs.open_kind(PARAMETRIC)
    index = graphs.active_index
    graphs.submit(index, "cos(t)", "sin(t)")
    entry = graphs.functions[index]
    assert entry.error == "Plotting…"
    sent = remote.take()
    assert sent == [graph_compile_op("x1", "cos(t)", "t"), graph_compile_op("y1", "sin(t)", "t")]
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    assert entry.error == ""
    assert entry.drawn
    assert _curve_points(graphs)
