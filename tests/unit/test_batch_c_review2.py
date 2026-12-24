"""Faults the second review of batch 2026-12-24c found on the Graphs pages and in the engine
(FR-GRAPH-001, FR-GRAPH-002, FR-GRAPH-004, FR-GRAPH-005, FR-CALC-007)."""

import json
import math

import pytest

from cassim.core.session import Session
from cassim.device.engine import (
    EngineCore,
    EngineError,
    RemoteSession,
    compile_graph,
    graph_calc_op,
)
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_curves, graph_drag, graph_tools
from cassim.devices.nspire.pages.graphs import DEFAULT_SPAN, Graphs, default_span, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps

SIZE = (400, 400)


def _state(**settings: str) -> tuple[AppState, Graphs]:
    state = AppState()
    state.document.set(**settings)
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(*SIZE)
    return state, graphs


def _enter(graphs: Graphs, kind: str, *texts: str):
    graphs.open_kind(kind) if kind != "function" else graphs.select_empty_function()
    entry = graphs.functions[graphs.active_index]
    graphs.submit(graphs.active_index, *texts)
    return entry


def _at(entry, x: float) -> float:
    assert entry.compiled is not None, entry.error
    return entry.compiled(x)


def _sync(remote: RemoteSession, engine: EngineCore) -> None:
    sent = remote.take()
    remote.accept(sent, engine.apply(0, json.loads(json.dumps(sent))))


# ---- graphs in the document's angle unit --------------------------------------------------


@pytest.mark.parametrize(("angle", "half_turn"), [("degree", 180), ("gradian", 200)])
def test_a_graph_is_in_the_documents_angle_unit(angle: str, half_turn: int) -> None:
    """On the device sin(x) in a Degree document is almost flat (emulator-graphs2 D24)."""
    _, graphs = _state(angle=angle)
    unit = math.pi / half_turn
    sine = _enter(graphs, "function", "sin(x)")
    slope = _enter(graphs, "function", "derivative(sin(x),x)")
    area = _enter(graphs, "function", "integral(sin(t),t,0,x)")
    inverse = _enter(graphs, "function", "tan⁻¹(x)")
    assert _at(sine, 30) == pytest.approx(math.sin(30 * unit))
    assert _at(inverse, 1) == pytest.approx(half_turn / 4)
    step = 1e-4
    rate = (_at(sine, 1 + step) - _at(sine, 1 - step)) / (2 * step)
    assert _at(slope, 1) == pytest.approx(rate, rel=1e-6)  # f2 is the slope of f1 as drawn
    whole = sum(_at(sine, (n + 0.5) / 100) for n in range(3000)) / 100
    assert _at(area, 30) == pytest.approx(whole, rel=1e-5)


def test_a_graph_agrees_with_the_calculator_in_degrees() -> None:
    _, graphs = _state(angle="degree")
    entry = _enter(graphs, "function", "2*sin(3*x)+x*sin(1)")
    value = graphs.session.eval(f"approx({entry.name}(10))").text
    assert _at(entry, 10) == pytest.approx(float(value), rel=1e-6)


def test_a_new_angle_unit_draws_the_graphs_again() -> None:
    state, graphs = _state()
    sine = _enter(graphs, "function", "sin(x)")
    relation = _enter(graphs, "relation", "y=sin(x)")
    polar = _enter(graphs, "polar", "2")
    assert _at(sine, math.pi / 2) == pytest.approx(1)
    state.document.set(angle="degree")
    state.prepare()
    assert _at(sine, 90) == pytest.approx(1)
    assert relation.relation(90, 1) == pytest.approx(0)
    assert polar.span == (0, 360, 7.5)
    x, y = graphs.curve_point(polar, 90) or (9, 9)
    assert (x, y) == (pytest.approx(0, abs=1e-9), pytest.approx(2))
    state.document.set(angle="radian")
    state.prepare()
    assert _at(sine, math.pi / 2) == pytest.approx(1)
    assert polar.span == DEFAULT_SPAN


def test_a_range_typed_in_is_kept_when_the_unit_changes() -> None:
    state, graphs = _state()
    polar = _enter(graphs, "polar", "2")
    polar.span = (0, 3, 0.1)
    state.document.set(angle="degree")
    state.prepare()
    assert polar.span == (0, 3, 0.1)


def test_a_new_angle_unit_reaches_the_browsers_engine() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    sine = _enter(graphs, "function", "sin(x)")
    _sync(remote, engine)
    graphs.update()
    assert _at(sine, 90) == pytest.approx(math.sin(90))
    remote.set(angle="degree")
    graphs.update()
    _sync(remote, engine)
    graphs.update()
    assert _at(sine, 90) == pytest.approx(1)


def test_a_degree_document_opens_with_its_polar_graph_whole() -> None:
    state, graphs = _state(angle="degree")
    polar = _enter(graphs, "polar", "2")
    assert polar.span == (0, 360, 7.5)
    for kept in (polar.span, DEFAULT_SPAN):  # the second as saved before graphs used the unit
        polar.span = kept
        again = graphs_of(loads(dumps(state.document)).current)
        assert again is not None
        found = next(entry for entry in again.functions if entry.name == polar.name)
        assert found.span == (0, 360, 7.5)
        points = [(x, y) for _, x, y in graph_curves.trace_points(again, found)]
        assert min(x for x, _ in points) == pytest.approx(-2)


def test_the_default_range_in_radians_is_the_devices() -> None:
    _, graphs = _state()
    assert default_span(graphs.session.settings.angle) == DEFAULT_SPAN


def test_a_sine_is_dragged_by_its_crest_in_degrees() -> None:
    _, graphs = _state(angle="degree")
    entry = _enter(graphs, "function", "2*sin(x)")
    graph_tools.zoom(graphs, "trig")
    assert (graphs.window.x_min, graphs.window.x_max) == (-360, 360)
    size = graphs.viewport_size
    index = graphs.functions.index(entry)
    crest = graphs.window.to_screen(90, 2, *size)
    assert graph_drag.stretches(graphs, index, *crest)
    assert not graph_drag.stretches(graphs, index, *graphs.window.to_screen(0, 0, *size))
    graph_drag.drag_curve(graphs, index, crest, graphs.window.to_screen(90, 3, *size))
    assert _at(entry, 90) == pytest.approx(3, abs=0.01)


# ---- replies, lists and sequences ---------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "one", "two"),
    [("diffeq", ("x", "0", "1"), ("2*x", "0", "1")), ("relation", ("x^2+y^2=4",), ("y=x",))],
)
def test_two_pages_graphs_of_one_name_keep_their_own_replies(
    kind: str, one: tuple[str, ...], two: tuple[str, ...]
) -> None:
    remote, engine = RemoteSession(0), EngineCore()
    first, second = Graphs(remote), Graphs(remote)
    entries = [_enter(first, kind, *one), _enter(second, kind, *two)]
    assert entries[0].name == entries[1].name
    _sync(remote, engine)
    first.update()
    second.update()
    alone, other = Graphs(Session()), Graphs(Session())
    wanted = [_enter(alone, kind, *one), _enter(other, kind, *two)]
    for entry, want in zip(entries, wanted, strict=True):
        assert entry.relation is not None
        assert want.relation is not None
        assert entry.relation(1.0, 3.0) == pytest.approx(want.relation(1.0, 3.0))


@pytest.mark.parametrize("remote", [False, True])
def test_a_scatter_plots_large_numbers_with_keyboard_text(remote: bool) -> None:
    session = RemoteSession(0) if remote else Session()
    session.set(ascii="on")
    engine = EngineCore()
    graphs = Graphs(session)
    line = "xs:={1,2*10^20,3*10^(-20)}"
    if isinstance(session, RemoteSession):
        session.outbox.append(graph_calc_op(-1, line))
        _sync(session, engine)
    else:
        session.eval(line)
    entry = _enter(graphs, "scatter", "2*xs", "{1,2,3}")
    graphs.pairs(entry)
    if isinstance(session, RemoteSession):
        _sync(session, engine)
        graphs.update()
    assert [x for x, _ in graphs.pairs(entry)] == pytest.approx([2, 4e20, 6e-20])


def test_a_scatter_plots_list_follows_the_angle_unit() -> None:
    state, graphs = _state()
    graphs.session.eval("xs:={30,90}")
    entry = _enter(graphs, "scatter", "sin(xs)", "xs")
    assert graphs.pairs(entry)[1][0] == pytest.approx(math.sin(90))
    state.document.set(angle="degree")
    assert [x for x, _ in graphs.pairs(entry)] == pytest.approx([0.5, 1])


@pytest.mark.parametrize("change", ["span", "initial"])
def test_a_sequences_line_follows_the_one_it_uses(change: str) -> None:
    _, graphs = _state()
    used = _enter(graphs, "sequence", "u1(n-1)*2", "1")
    entry = _enter(graphs, "sequence", "u1(n)+1", "")
    before = graph_curves.drawn_points(graphs, entry)
    assert before[1] == (2, 3)
    if change == "span":
        used.span = (2.0, 99.0, 1.0)
        assert graph_curves.drawn_points(graphs, entry)[0] == (2, 2)
    else:
        used.initial = (5.0,)
        assert graph_curves.drawn_points(graphs, entry)[1] == (2, 11)


def test_a_sequence_uses_one_on_another_page() -> None:
    state, first = _state()
    _enter(first, "sequence", "u1(n-1)*2", "1")
    state.run_action("add_page", "graphs")
    second = state.graphs
    assert second is not None
    assert second is not first
    entry = _enter(second, "sequence", "u1(n)+1", "")
    assert entry.name == "u2"
    assert entry.error == ""
    assert graph_curves.sequence_terms(second, entry)[:3] == [(1, 2), (2, 3), (3, 5)]
    index = next(n for n, each in enumerate(first.functions) if each.name == "u1")
    first.submit(index, "u1(n-1)*3", "1")
    assert second.session.eval("u2(3)").text == "10"  # the other page's was stored again
    opened = loads(dumps(state.document))
    again = graphs_of(opened.current)
    assert again is not None
    found = next(each for each in again.functions if each.name == "u2")
    assert (found.error, graph_curves.sequence_terms(again, found)[2]) == ("", (3, 10))


def test_a_sequence_that_uses_one_nobody_entered_says_so() -> None:
    _, graphs = _state()
    entry = _enter(graphs, "sequence", "u1(n-1)+u2(n-1)", "1")
    assert entry.error == "Enter u2(n) too: u1(n) uses it."
    assert graph_curves.sequence_terms(graphs, entry) == [(1, 1)]
    other = _enter(graphs, "sequence", "u1(n-1)", "1")  # each uses the other
    assert (other.name, entry.error, other.error) == ("u2", "", "")
    values = [value for _, value in graph_curves.sequence_terms(graphs, entry)[:5]]
    assert values == [1, 2, 3, 5, 8]
    graphs.selected = {("graph", "u2")}
    graphs.delete_selected()
    assert entry.error == "Enter u2(n) too: u1(n) uses it."


def test_sequences_on_two_pages_in_the_browser() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    first, second = Graphs(remote), Graphs(remote)
    first.pages = lambda: [first, second]
    second.pages = lambda: [second, first]
    _enter(first, "sequence", "u1(n-1)*2", "1")
    second.open_kind("sequence")
    second.functions[second.active_index].name = "u2"
    second.submit(second.active_index, "u1(n)+1", "")
    entry = second.functions[second.active_index]
    _sync(remote, engine)
    second.update()  # the first page is not on the screen
    assert entry.error == ""
    assert graph_curves.sequence_terms(second, entry)[:3] == [(1, 2), (2, 3), (3, 5)]


# ---- the engine ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "root"), [("nSolve(x*ln(x)=1,x)", 1.7632228), ("nSolve(x^x=2,x)", 1.5596105)]
)
def test_nsolve_goes_on_from_a_start_that_is_not_a_number(line: str, root: float) -> None:
    assert float(Session().eval(line).text) == pytest.approx(root, abs=1e-6)


def test_only_a_graph_that_defines_nothing_has_its_page_in_its_name() -> None:
    engine = EngineCore()
    op = {"op": "graph_compile", "name": "f1@2", "expression": "x"}
    with pytest.raises(EngineError):
        engine.apply(0, [op])
    session = Session()
    assert compile_graph(session, "rel1@2", "x-y", "x", "y")["name"] == "rel1@2"
    assert not session.is_defined("rel1")
