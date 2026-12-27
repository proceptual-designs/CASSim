"""FR-GRAPH-001, FR-GRAPH-002: a custom sequence plot, one sequence against another, on a Noether
Graphs page (Menu > 3 Graph entry/edit > 7 Sequence > 2 Custom; emulator run 12, R12-AF5)."""

import pytest

from cassim.device.engine import EngineCore, RemoteSession
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_curves, graph_pick, graph_tools
from cassim.devices.nspire.pages.graph_curves import CUSTOM, SEQUENCE
from cassim.devices.nspire.pages.graphs import (
    FunctionEntry,
    Graphs,
    entry_text,
    graphs_of,
    span_wizard,
)
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.scene import Dots


def _page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _keys(state: AppState, *keys: str) -> None:
    for key in keys:
        state.key_event(key)


def _enter(graphs: Graphs, kind: str, *texts: str) -> FunctionEntry:
    graphs.open_kind(kind)
    index = graphs.active_index
    graphs.submit(index, *texts)
    return graphs.functions[index]


def _two(graphs: Graphs) -> FunctionEntry:
    """n and n² as sequences, and the one against the other."""
    _enter(graphs, SEQUENCE, "n", "")
    _enter(graphs, SEQUENCE, "n^2", "")
    return _enter(graphs, CUSTOM, "u1", "u2(n)")


def test_custom_from_the_menu_plots_one_sequence_against_another() -> None:
    state, graphs = _page()
    _enter(graphs, SEQUENCE, "u1(n-1)*2", "1")
    _enter(graphs, SEQUENCE, "u1(n)+1", "")
    _keys(state, "F2", "3", "7", "2")
    entry = graphs.functions[graphs.active_index]
    assert (entry.kind, entry.name) == (CUSTOM, "p1")
    assert entry.prompts == ("p1  x←", "y←")
    assert (entry.variable, entry.span) == ("n", (1.0, 99.0, 1.0))
    _keys(state, *"u1", "Enter", *"u2(n)", "Enter")
    assert entry.error == ""
    assert entry_text(entry) == "p1: x←u1, y←u2(n)"
    assert graph_curves.custom_points(graphs, entry)[:3] == [(1, 1, 2), (2, 2, 3), (3, 4, 5)]
    # it names nothing in the Problem, and the next one is p2
    assert not graphs.session.is_defined("p1")
    assert [each.name for each in graphs.functions if each.kind == CUSTOM] == ["p1", "p2"]


def test_only_the_dots_are_drawn_and_they_follow_the_sequences() -> None:
    _, graphs = _page()
    entry = _two(graphs)
    layer = graphs.scene(400, 400).layer("curves")
    assert layer is not None
    assert all(isinstance(shape, Dots) for shape in layer.shapes)
    first = next(n for n, each in enumerate(graphs.functions) if each.name == "u1")
    graphs.submit(first, "2*n", "")
    assert graph_curves.custom_points(graphs, entry)[1] == (2, 4, 4)
    assert graph_curves.drawn_points(graphs, entry)[1] == (4, 4)


def test_each_term_against_the_one_before() -> None:
    """The device has no web plot of its own: a second sequence gives the term before."""
    _, graphs = _page()
    _enter(graphs, SEQUENCE, "u1(n-1)*0.5+2", "1")
    _enter(graphs, SEQUENCE, "u1(n-1)", "")
    entry = _enter(graphs, CUSTOM, "u2", "u1")
    points = graph_curves.custom_points(graphs, entry)
    assert points[0] == (2, 1, 2.5)  # u2(1) has no value, so n = 1 has no dot
    assert points[1] == (3, 2.5, 3.25)


@pytest.mark.parametrize("text", ["u1(n+1)", "u1(n-1)", "2*u1", "x", ""])
def test_anything_but_a_sequences_name_is_refused(text: str) -> None:
    _, graphs = _page()
    _enter(graphs, SEQUENCE, "n", "")
    entry = _enter(graphs, CUSTOM, "u1", text)
    assert entry.error.startswith("Enter the name of a sequence")
    assert not entry.drawn
    assert entry.parts[1].editor.linear() == text  # what was typed stays, to be put right


def test_a_sequence_not_entered_yet_is_asked_for() -> None:
    _, graphs = _page()
    _enter(graphs, SEQUENCE, "n", "")
    entry = _enter(graphs, CUSTOM, "u1", "u2")
    assert entry.error == "Enter u2(n) too: p1 uses it."
    assert graph_curves.custom_points(graphs, entry) == []
    _enter(graphs, SEQUENCE, "n^2", "")
    assert entry.error == ""
    assert graph_curves.custom_points(graphs, entry)[1] == (2, 2, 4)


def test_its_own_range_of_n_picks_the_terms() -> None:
    _, graphs = _page()
    entry = _two(graphs)
    index = graphs.functions.index(entry)
    graphs.perform_entry(f"span:{index}:3,9,2")
    assert [n for n, _, _ in graph_curves.custom_points(graphs, entry)] == [3, 5, 7, 9]
    graphs.active_index = index
    wizard = span_wizard(graphs)
    assert wizard is not None
    assert wizard.check is not None
    problems = wizard.check({"min": "1", "max": "9", "step": "0.5"})
    assert problems == ["n takes whole numbers only"]


def test_a_trace_goes_along_n_and_a_click_finds_a_dot() -> None:
    state, graphs = _page()
    entry = _two(graphs)
    for each in graphs.functions:
        each.visible = each is entry
    graphs.scene(400, 400)
    graph_tools.start(graphs, graph_tools.Tool.TRACE)
    assert graph_tools.readout(graphs) == "p1: (1, 1), n=1"
    _keys(state, "ArrowRight")
    assert graph_tools.readout(graphs) == "p1: (2, 4), n=2"
    graph_tools.leave(graphs)
    x, y = graphs.window.to_screen(2, 4, 400, 400)
    found = graph_pick.pick(graphs, x, y)
    assert found is not None
    assert (found.kind, found.which) == (graph_pick.CURVE, str(graphs.functions.index(entry)))


def test_it_comes_back_with_the_document() -> None:
    state, graphs = _page()
    entry = _two(graphs)
    graphs.perform_entry(f"span:{graphs.functions.index(entry)}:2,8,2")
    again = loads(dumps(state.document))
    page = next(p for problem in again.problems for p in problem.pages if graphs_of(p))
    back = graphs_of(page)
    assert back is not None
    found = next(each for each in back.functions if each.name == "p1")
    assert entry_text(found) == entry_text(entry)
    assert graph_curves.custom_points(back, found) == [(n, n, n * n) for n in (2, 4, 6, 8)]


def test_in_the_browser_it_is_drawn_once_its_sequences_are_compiled() -> None:
    """The engine is a worker there: the plot has no dots till the sequences' replies come."""
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    entry = _two(graphs)
    assert graph_curves.custom_points(graphs, entry) == []
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    assert entry.error == ""
    assert graph_curves.custom_points(graphs, entry)[2] == (3, 3, 9)


def test_the_label_names_both_sequences_and_an_initial_terms_dot_is_green() -> None:
    """Emulator run 14, R14-CA1 and the picture of R14-CA4."""
    _, graphs = _page()
    _enter(graphs, SEQUENCE, "0.8*u1(n-1)+1", "9")
    _enter(graphs, SEQUENCE, "n^2", "")
    entry = _enter(graphs, CUSTOM, "u2", "u1")
    assert entry.latex == r"p1{:}(\mathbf{u2}(n),\mathbf{u1}(n))"
    for number in (0, 1):
        graphs.functions[number].visible = False
    graph_tools.perform(graphs, "zoom:data")
    shapes = [shape for layer in graphs.scene(400, 400).layers for shape in layer.shapes]
    green = [s for s in shapes if isinstance(s, Dots) and s.colour == "graph_green"]
    assert [len(dots.points) for dots in green] == [1]


def test_zoom_data_fits_a_custom_plots_dots() -> None:
    """Emulator run 14, R14-CA4."""
    _, graphs = _page()
    _two(graphs)
    before = graphs.window
    graph_tools.perform(graphs, "zoom:data")
    assert graphs.window != before
    points = graphs.sequence_points(CUSTOM)
    assert points
    for x, y in points:
        assert graphs.window.x_min <= x <= graphs.window.x_max
        assert graphs.window.y_min <= y <= graphs.window.y_max
