"""FR-GRAPH-001, FR-GRAPH-002, FR-GRAPH-007: a sequence as a web plot, and its points connected
(its Attributes on a Noether Graphs page; emulator run 14, R14-CA5)."""

import json
import math

import pytest
from tests.unit.test_graph_custom_sequences import _enter, _page, _two

from cassim.device.wizard import Wizard
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_actions, graph_curves, graph_tools
from cassim.devices.nspire.pages.graph_curves import SEQUENCE
from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs, graphs_of
from cassim.doc.serialize import dumps
from cassim.graph import sequences
from cassim.graph.sampling import Viewport
from cassim.graph.scene import Dots, Polyline, Stroke


def _set(graphs: Graphs, entry: FunctionEntry, **values: str) -> list[str]:
    return graph_actions.apply_attributes(graphs, entry.name, values)


def _shapes(graphs: Graphs, entry: FunctionEntry) -> list[Polyline | Dots]:
    viewport = Viewport(graphs.window, 300, 200)
    found = graph_curves.shapes(graphs, entry, viewport, Stroke("graph_blue", 1))
    return [shape for shape in found if isinstance(shape, Polyline | Dots)]


@pytest.mark.parametrize(
    ("rule", "has"),
    [
        ("u1(n-1)/2+2", True),
        ("sin(u1(n-1))", True),  # the n of sin is not n
        ("u1(n-1)+n", False),
        ("u1(n-1)+2n", False),
        ("u1(n-1)+u1(n-2)", False),
        ("u2(n-1)", False),
        ("n^2", False),
    ],
)
def test_which_rules_have_a_web(rule: str, has: bool) -> None:
    _, uses = sequences.read_rule(1, rule)
    assert sequences.web_rule(1, rule, uses) is has


def test_a_web_plot_steps_between_the_rule_and_the_diagonal() -> None:
    _, graphs = _page()
    entry = _enter(graphs, SEQUENCE, "u1(n-1)/2+2", "1")
    assert len(_shapes(graphs, entry)) == 2  # the dots, and the first term's edge
    assert _set(graphs, entry, web="1") == []
    points = graph_curves.trace_points(graphs, entry)
    assert points[:5] == [
        (1, 1, 0), (1.5, 1, 2.5), (2, 2.5, 2.5), (2.5, 2.5, 3.25), (3, 3.25, 3.25),
    ]  # fmt: skip
    assert points[-1][1:] == (4, 4)
    shapes = _shapes(graphs, entry)
    lines = [shape for shape in shapes if isinstance(shape, Polyline)]
    assert [line.stroke.colour for line in lines] == ["axis", "axis", "graph_blue"]
    green, blue = (shape for shape in shapes if isinstance(shape, Dots))
    assert green.colour == "graph_green"
    assert green.points == (graphs.window.to_screen(1, 0, 300, 200),)  # the start alone
    assert blue.points == lines[-1].points
    assert _set(graphs, entry, web="0") == []
    assert graph_curves.trace_points(graphs, entry)[1] == (2, 2, 2.5)


def test_a_web_plot_is_traced_corner_by_corner_and_saved() -> None:
    state, graphs = _page()
    entry = _enter(graphs, SEQUENCE, "u1(n-1)/2+2", "1")
    _set(graphs, entry, web="1", joined="1")
    graph_tools.start(graphs, graph_tools.Tool.TRACE)
    seen = [graph_tools.readout(graphs)]
    for _ in range(2):
        state.key_event("Arrow Right")
        seen.append(graph_tools.readout(graphs))
    start = next(at for at, text in enumerate(seen) if text.endswith("n=1"))
    assert seen[start].startswith("u1: (1, ")
    assert all(text.rpartition("=")[2].isdigit() for text in seen)  # never n=1.5
    again = graphs_of(loads(dumps(state.document)).current)
    assert again is not None
    kept = again.attributes["u1"]
    assert (kept.web, kept.joined) == (True, True)


def test_a_rule_with_n_in_it_says_why_it_has_no_web() -> None:
    _, graphs = _page()
    entry = _enter(graphs, SEQUENCE, "u1(n-1)+n", "1")
    assert _set(graphs, entry, web="1") == [
        "A web plot needs u1(n) from u1(n-1) alone, without n in the rule."
    ]
    assert not graph_curves.as_web(graphs, entry)
    index = graphs.functions.index(entry)
    # one whose rule is changed to such a rule is a time plot, and the web is back with the rule
    graphs.submit(index, "u1(n-1)/2+2", "1")
    _set(graphs, entry, web="1")
    graphs.submit(index, "u1(n-1)+n", "1")
    assert graph_curves.trace_points(graphs, graphs.functions[index])[1] == (2, 2, 3)
    graphs.submit(index, "u1(n-1)/2+2", "1")
    assert graph_curves.as_web(graphs, graphs.functions[index])


def test_a_sequence_that_grows_draws_no_corner_far_away() -> None:
    _, graphs = _page()
    entry = _enter(graphs, SEQUENCE, "3*u1(n-1)+1", "1")
    _set(graphs, entry, web="1")
    for shape in _shapes(graphs, entry):
        assert all(math.isfinite(x) and abs(x) <= 600 for x, _ in shape.points)
    line = [shape for shape in _shapes(graphs, entry) if isinstance(shape, Polyline)][-1]
    for (x1, y1), (x2, y2) in zip(line.points, line.points[1:], strict=False):
        assert math.isclose(x1, x2) or math.isclose(y1, y2)  # still upright or level


def test_points_connected_for_a_sequence_and_a_custom_plot() -> None:
    _, graphs = _page()
    custom = _two(graphs)
    first = next(each for each in graphs.functions if each.name == "u1")
    for entry in (first, custom):
        fields = graph_actions.attributes_wizard(entry, graph_actions.Attributes()).fields
        names = [field.name for field in fields]
        assert "joined" in names
        assert ("web" in names) == (entry.kind == SEQUENCE)
        assert not any(isinstance(shape, Polyline) for shape in _shapes(graphs, entry))
        _set(graphs, entry, joined="1")
        assert any(isinstance(shape, Polyline) for shape in _shapes(graphs, entry))


def test_from_the_graphs_own_menu() -> None:
    state, graphs = _page()
    entry = _enter(graphs, SEQUENCE, "u1(n-1)/2+2", "1")
    asked: list[Wizard] = []
    state.show_wizard = asked.append
    state.run_action("graphs", "attributes_of:u1")
    state.prepare()  # a dialog the page wants opened is opened before it is drawn
    (wizard,) = asked
    assert [field.label for field in wizard.fields][-2:] == ["Points", "Plot type"]
    assert wizard.check is not None
    assert wizard.check({"web": "1"}) == []
    state.run_action("graphs", f"attributes:u1:{json.dumps({'web': '1'})}")
    assert graph_curves.as_web(graphs, entry)
