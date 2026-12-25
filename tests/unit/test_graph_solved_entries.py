"""FR-GRAPH-001, FR-GRAPH-002: differential equations and sequences on a Noether Graphs page."""

import json
import math

import pytest

from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_curves, graph_tools
from cassim.devices.nspire.pages.graph_curves import DIFFEQ, SEQUENCE
from cassim.devices.nspire.pages.graphs import Graphs, entry_text, graphs_of, span_wizard
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.diffeq import FIELD_NONE, RUNGE_KUTTA
from cassim.graph.scene import Dots, Label, Polyline, Segments, Shape


def _page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _keys(state: AppState, *keys: str) -> None:
    for key in keys:
        state.key_event(key)


def _solved(graphs: Graphs, kind: str, *texts: str) -> int:
    graphs.open_kind(kind)
    index = graphs.active_index
    graphs.submit(index, *texts)
    assert graphs.functions[index].error == ""
    return index


def _shapes(graphs: Graphs) -> tuple[Shape, ...]:
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    return layer.shapes


def _of[T](graphs: Graphs, kind: type[T]) -> list[T]:
    return [shape for shape in _shapes(graphs) if isinstance(shape, kind)]


def test_a_differential_equation_from_the_menu_draws_its_field_and_solution() -> None:
    """Menu > 3 > 8, y1' = 0.5·y1 through (0,1) (emulator run 12, R12-AF6)."""
    state, graphs = _page()
    _keys(state, "F2", "3", "8")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.name) == (DIFFEQ, "d1")
    assert entry.prompts == ("y1' =", "x₀ =", "y1₀ =")
    _keys(state, *"0.5*y1", "Enter", "0", "Enter", "1", "Enter")
    assert entry.error == ""
    assert entry_text(entry) == "y1'=0.5*y1, (0,1)"
    (field,) = _of(graphs, Segments)
    assert len(field.points) == 2 * 14 * 14
    (curve,) = _of(graphs, Polyline)
    assert len(curve.points) == 201
    assert curve.points[100] == pytest.approx((200, 200 - 400 * 1 / 13.33), abs=1)
    assert entry.latex == r"\mathbf{y1\_1}"
    assert not _of(graphs, Label)  # the view draws the label, once, as every graph's
    assert not graphs.session.is_defined("d1")  # nothing is stored in the Problem


def test_the_field_alone_and_what_is_refused() -> None:
    _, graphs = _page()
    index = _solved(graphs, DIFFEQ, "x/y1", "", "")
    assert _of(graphs, Segments)
    assert not _of(graphs, Polyline)
    entry = graphs.functions[index]
    graphs.submit(index, "x/y", "", "")
    assert entry.error == "Type y1 in place of y."
    graphs.submit(index, "x/y1", "1", "")
    assert entry.error == "Enter both x₀ and y1₀, or neither for the slope field alone."
    graphs.submit(index, "x/y1", "1", "a")
    assert entry.error == "x₀ and y1₀ must be numbers."


def test_a_slider_moves_the_solution() -> None:
    _, graphs = _page()
    graphs.session.eval("k:=1")
    _solved(graphs, DIFFEQ, "k*y1", "0", "1")
    before = _of(graphs, Polyline)
    graphs.session.eval("k:=2")
    graphs.redraw_using("k")
    assert _of(graphs, Polyline) != before


def test_the_settings_change_how_it_is_solved() -> None:
    state, graphs = _page()
    index = _solved(graphs, DIFFEQ, "y1", "0", "1")
    wizard = span_wizard(graphs)
    values = {field.name: field.default for field in wizard.fields}
    assert [field.label for field in wizard.fields] == [
        "Solution method",
        "Iterations between plot step",
        "Field",
        "Plot start",
        "Plot end",
        "Plot step",
        "Field resolution",
    ]
    assert wizard.check is not None
    assert wizard.check({**values, "step": "0", "start": "11"}) == [
        "Plot start must be less than plot end",
        "Plot step must be more than 0",
    ]
    changed = {**values, "method": RUNGE_KUTTA, "field": FIELD_NONE, "start": "0", "end": "1"}
    assert wizard.steps is not None
    for binding in wizard.steps(changed):
        state.run_action(binding.action, binding.arg)
    entry = graphs.functions[index]
    assert entry.span == (0, 1, 0.1)
    assert not _of(graphs, Segments)
    points = graph_curves.trace_points(graphs, entry)
    assert points[-1][2] == pytest.approx(math.e, abs=1e-4)


def test_a_sequence_from_the_menu_draws_dots_and_can_be_used_in_the_calculator() -> None:
    """Menu > 3 > 7 > 1, u1(n-1)*0.8+1 from 2 (emulator run 12, R12-AF1, AF4)."""
    state, graphs = _page()
    _keys(state, "F2", "3", "7", "1")
    entry = graphs.functions[graphs.active_index]
    assert entry.prompts == ("u1(n) =", "Initial terms:=")
    graphs.submit(graphs.functions.index(entry), "u1(n-1)*0.8+1", "2")
    assert entry.error == ""
    given, dots = _of(graphs, Dots)
    assert len(given.points) == 1  # the initial term's green edge
    assert len(dots.points) == 99
    assert not _of(graphs, Polyline)  # not joined
    assert graphs.first_dot(entry) == (1, 2)
    assert graphs.session.eval("u1(5)").text == "3.7712"
    assert graphs.session.eval("u1(100)").error or "undef" in graphs.session.eval("u1(100)").text


def test_sequences_say_what_is_missing_and_use_each_other() -> None:
    _, graphs = _page()
    graphs.open_kind(SEQUENCE)
    index = graphs.active_index
    graphs.submit(index, "u1(n-1)+u1(n-2)", "1")
    assert graphs.functions[index].error == "This sequence needs 2 initial terms."
    graphs.submit(index, "u1(n-1)+u1(n-2)", "1,1")
    assert graphs.functions[index].error == ""
    second = _solved(graphs, SEQUENCE, "u1(n)*2", "")
    assert graphs.functions[second].name == "u2"
    values = [value for _, value in graph_curves.sequence_terms(graphs, graphs.functions[second])]
    assert values[:6] == [2, 2, 4, 6, 10, 16]
    assert graphs.session.eval("u2(6)").text == "16"


def test_a_sequences_n_range_takes_whole_numbers() -> None:
    state, graphs = _page()
    index = _solved(graphs, SEQUENCE, "n^2", "")
    wizard = span_wizard(graphs)
    values = {field.name: field.default for field in wizard.fields}
    low, high, step = values
    assert wizard.check is not None
    assert wizard.check({**values, low: "0.5"}) == ["n takes whole numbers only"]
    assert wizard.steps is not None
    for binding in wizard.steps({low: "0", high: "6", step: "2"}):
        state.run_action(binding.action, binding.arg)
    terms = graph_curves.sequence_terms(graphs, graphs.functions[index])
    assert terms == [(0, 0), (2, 4), (4, 16), (6, 36)]
    assert graphs.session.eval("u1(3)").text == "9"  # each term, not only those drawn


def test_trace_steps_from_term_to_term() -> None:
    """R12-AF5: from n=1, `u1: (3, 3.08), n=3`; it stops at the ends."""
    state, graphs = _page()
    graphs.scene(400, 400)
    _solved(graphs, SEQUENCE, "u1(n-1)*0.8+1", "2")
    graph_tools.perform(graphs, "tool:trace")
    assert graph_tools.readout(graphs) == "u1: (1, 2), n=1"
    _keys(state, "Arrow Right", "Arrow Right")
    assert graph_tools.readout(graphs) == "u1: (3, 3.08), n=3"
    _keys(state, *["Arrow Left"] * 4)
    assert graph_tools.readout(graphs) == "u1: (1, 2), n=1"
    _keys(state, *"40", "Enter")
    assert graph_tools.readout(graphs).endswith("n=40")
    assert graphs.window.x_max >= 40  # the window followed
    _keys(state, "Enter")
    assert graphs.texts[-1].text == "(40, 5)"


def test_trace_follows_a_solution_and_a_polar_graph() -> None:
    state, graphs = _page()
    graphs.scene(400, 400)
    _solved(graphs, DIFFEQ, "0.5*y1", "0", "1")
    graph_tools.perform(graphs, "tool:trace")
    assert graph_tools.readout(graphs) == "y1_1: (0, 1)"
    _keys(state, "Arrow Right")
    assert graph_tools.readout(graphs) == "y1_1: (0.1, 1.05)"
    _solved(graphs, "polar", "2", "")
    _keys(state, "Escape")
    graph_tools.perform(graphs, "tool:trace")
    while not graph_tools.readout(graphs).startswith("r1"):
        _keys(state, "Arrow Down")
    _keys(state, "Arrow Left", *"0", "Enter")
    assert graph_tools.readout(graphs) == "r1: (2, 0 rad)"  # r and θ (emulator run 13, AB15)
    x, y = graphs.window.to_screen(0, 2, 400, 400)
    graph_tools.perform(graphs, f"tap:{x},{y}")
    assert graph_tools.readout(graphs).startswith("r1: (")
    assert "2" in graph_tools.readout(graphs)


def test_both_are_saved_and_come_back_with_undo() -> None:
    state, graphs = _page()
    d = _solved(graphs, DIFFEQ, "y1", "0", "1")
    chosen = {"method": RUNGE_KUTTA, "iterations": 3, "field": "slope", "resolution": 20}
    state.run_action("graphs", f"diffeq:{d}:{json.dumps({**chosen, 'span': [0, 2, 0.5]})}")
    _solved(graphs, SEQUENCE, "u1(n-1)+u1(n-2)", "1,1")
    text = dumps(state.document)
    copy = graphs_of(loads(text).current)
    assert copy is not None
    for page in (graphs, copy):
        by_name = {entry.name: entry for entry in page.functions if entry.expression}
        assert by_name["d1"].start == (0, 1)
        assert graph_curves.dump_method(by_name["d1"].solving) == chosen
        assert by_name["d1"].span == (0, 2, 0.5)
        assert by_name["u1"].initial == (1, 1)
        assert by_name["u1"].drawn
    graphs.delete_all()
    assert not graphs.session.is_defined("u1")
    assert graphs.undo()
    assert {"d1", "u1"} <= {entry.name for entry in graphs.functions if entry.drawn}
    assert graphs.session.eval("u1(10)").text == "55"


def test_they_compile_in_the_engines_own_thread() -> None:
    """In the browser the engine is elsewhere: the page sends the rule and takes the reply."""
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    graphs.open_kind(SEQUENCE)
    index = graphs.active_index
    graphs.submit(index, "u1(n-1)*2", "1")

    def turn() -> None:
        sent = remote.take()
        remote.accept(sent, engine.apply(0, sent))
        graphs.update()

    turn()
    assert graphs.functions[index].error == ""
    assert graph_curves.sequence_terms(graphs, graphs.functions[index])[4] == (5, 16)
    turn()  # its terms, stored for the Calculator
    remote.outbox.append(graph_calc_op(-1, "u1(5)"))
    reply = engine.apply(0, remote.take())
    assert [calc["text"] for calc in reply.get("graph_calcs", [])] == ["16"]
