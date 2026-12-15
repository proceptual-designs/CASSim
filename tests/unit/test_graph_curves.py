"""FR-GRAPH-001: parametric and polar graphs on a Noether Graphs page."""

import math

from cassim.device.engine import EngineCore, RemoteSession, graph_compile_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages.graphs import (
    DEFAULT_SPAN,
    PARAMETRIC,
    POLAR,
    SCATTER,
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
from cassim.graph.scene import Dots, Polyline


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


def _dots(graphs: Graphs) -> list[tuple[float, float]]:
    """The scatter dots drawn, in graph units (rounded), on a 400 by 400 plot."""
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    window = graphs.window
    return [
        (
            round(window.x_min + sx * (window.x_max - window.x_min) / 400, 6),
            round(window.y_max - sy * (window.y_max - window.y_min) / 400, 6),
        )
        for shape in layer.shapes
        if isinstance(shape, Dots)
        for sx, sy in shape.points
    ]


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


def test_a_scatter_plot_of_named_lists_follows_the_lists() -> None:
    """Menu > 3 > 6 Scatter plot: `s1  x←` and `y←`, Tab between (emulator-graphs2); the
    lists are read from the Problem, so a change to them moves the dots."""
    state, graphs = _graphs_page()
    session = state.document.problems[0].session
    session.eval("xs:={1,2,3}")
    session.eval("ys:={2,4,6}")
    _menu(state, "3", "6")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.name, entry.prompts) == (SCATTER, "s1", ("s1  x←", "y←"))
    _type(state, "xs")
    state.key_event("Tab")
    assert entry.part == 1
    _type(state, "ys")
    state.key_event("Enter")
    assert entry.error == ""
    assert entry_text(entry) == "s1: x←xs, y←ys"
    assert _dots(graphs) == [(1, 2), (2, 4), (3, 6)]
    session.eval("ys:={1,1,1,9}")
    assert _dots(graphs) == [(1, 1), (2, 1), (3, 1)]  # as far as the shorter list
    assert not session.is_defined("s1")  # a scatter plot defines nothing


def test_a_scatter_plot_of_typed_lists_and_its_save() -> None:
    state, graphs = _graphs_page()
    graphs.open_kind(SCATTER)
    graphs.submit(graphs.active_index, "{1,2,π}", "{-1,_,2}")
    assert _dots(graphs) == [(1, -1), (round(math.pi, 6), 2)]  # the void pair is left out
    restored = graphs_of(loads(dumps(state.document)).current)
    assert restored is not None
    found = next(entry for entry in restored.functions if entry.name == "s1")
    assert (found.expression, found.expression2) == ("{1,2,π}", "{-1,_,2}")
    assert _dots(restored) == _dots(graphs)


def test_a_scatter_plot_finds_a_list_named_with_capitals() -> None:
    """Names are not case sensitive: `Height` is the Problem's `height` (review)."""
    state, graphs = _graphs_page()
    session = state.document.problems[0].session
    session.eval("Height:={1,2,3}")
    session.eval("wt:={4,5,6}")
    graphs.open_kind(SCATTER)
    graphs.submit(graphs.active_index, "Height", "WT")
    assert _dots(graphs) == [(1, 4), (2, 5), (3, 6)]
    assert graphs.scatter_points() == [(1, 4), (2, 5), (3, 6)]


def test_a_scatter_plot_needs_both_lists() -> None:
    _, graphs = _graphs_page()
    graphs.open_kind(SCATTER)
    graphs.submit(graphs.active_index, "xs")
    assert graphs.functions[graphs.active_index].error == "Enter a list for x and for y."


def _scatter_page() -> tuple[AppState, Graphs]:
    """R6-D3's data: xs 1..8, ys 2..16, as a scatter plot s1."""
    state, graphs = _graphs_page()
    session = state.document.problems[0].session
    session.eval("xs:={1,2,3,4,5,6,7,8}")
    session.eval("ys:={2,3,5,8,9,12,14,16}")
    graphs.open_kind(SCATTER)
    graphs.submit(graphs.active_index, "xs", "ys")
    return state, graphs


def _close(window: Window, *expected: float) -> bool:
    found = (window.x_min, window.x_max, window.y_min, window.y_max)
    return all(math.isclose(a, b, abs_tol=0.05) for a, b in zip(found, expected, strict=True))


def test_zoom_data_and_fit_take_in_a_scatter_plot() -> None:
    """R5-D29 and R6-D3: Zoom - Data is the data's ranges padded by 10% at each side; Zoom -
    Fit with the scatter plot alone does the same, from any window."""
    state, graphs = _scatter_page()
    state.run_action("graphs", "zoom:data")
    assert _close(graphs.window, 0.3, 8.7, 0.6, 17.4)
    graphs.window = Window(-5, 20, -3, 30)
    state.run_action("graphs", "zoom:fit")
    assert _close(graphs.window, 0.3, 8.7, 0.6, 17.4)


def test_zoom_fit_with_a_function_and_a_scatter_plot_widens_x() -> None:
    """R6-D3: x^2 and the scatter plot from x -5..20 give x -7.5..22.5 and y about -40..440;
    R5-D29: from 0.3..8.7, x -0.54..9.54."""
    state, graphs = _scatter_page()
    graphs.submit(0, "x^2")
    graphs.window = Window(-5, 20, -3, 30)
    graphs.scene(400, 300)
    state.run_action("graphs", "zoom:fit")
    assert math.isclose(graphs.window.y_min, -40.0, abs_tol=0.5)
    assert math.isclose(graphs.window.y_max, 440.0, abs_tol=0.5)
    assert (graphs.window.x_min, graphs.window.x_max) == (-7.5, 22.5)
    graphs.window = Window(0.3, 8.7, 0, 10)
    state.run_action("graphs", "zoom:fit")
    assert math.isclose(graphs.window.x_min, -0.54)
    assert math.isclose(graphs.window.x_max, 9.54)
