"""Trace, Analyze Graph, clicks and menus on graphs that are not functions, and scatter plots of
expressions, on a Noether Graphs page (FR-GRAPH-001, FR-GRAPH-002, FR-GRAPH-003, FR-GRAPH-008)."""

import math
from itertools import pairwise

import pytest

from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op
from cassim.device.menu import MenuItem
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import (
    graph_analyze,
    graph_context,
    graph_curves,
    graph_drag,
    graph_tools,
)
from cassim.devices.nspire.pages.graph_actions import TextObject
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps

SIZE = (400, 400)
CIRCLE = ("relation", "x^2+y^2=9")
ELLIPSE = ("parametric", "3cos(t)", "2sin(t)")


def _page(*entries: tuple[str, ...]) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(*SIZE)
    for kind, *texts in entries:
        graphs.open_kind(kind) if kind != "function" else graphs.select_empty_function()
        graphs.submit(graphs.active_index, *texts)
        assert graphs.functions[graphs.active_index].error in ("",)
    return state, graphs


def _at(graphs: Graphs, x: float, y: float) -> tuple[float, float]:
    return graphs.window.to_screen(x, y, *SIZE)


def _analyse(graphs: Graphs, kind: str, *clicks: tuple[float, float]) -> graph_analyze.Result:
    graph_analyze.perform(graphs, f"analyze:{kind}")
    for x, y in clicks:
        sx, sy = _at(graphs, x, y)
        graph_analyze.perform(graphs, f"tap:{sx},{sy}")
    assert graphs.tools.message == ""
    found = graph_analyze.result(graphs, graphs.objects[-1])
    assert found is not None
    return found


def _item(menu: MenuItem | None, label: str) -> MenuItem:
    assert menu is not None
    return next(item for item in menu.items if item.label == label)


def test_a_relations_curve_is_one_line_all_the_way_round() -> None:
    _, graphs = _page(CIRCLE)
    entry = next(entry for entry in graphs.functions if entry.name == "rel1")
    (line,) = graph_curves.lines(graphs, entry)
    assert math.dist(line[0], line[-1]) < 0.3
    assert all(math.hypot(x, y) == pytest.approx(3, abs=0.01) for x, y in line)
    assert max(math.dist(a, b) for a, b in pairwise(line)) < 0.35
    assert graph_curves.lines(graphs, entry) is graph_curves.lines(graphs, entry)  # kept


def test_trace_goes_round_a_relation() -> None:
    state, graphs = _page(CIRCLE)
    graph_tools.perform(graphs, "tool:trace")
    x, y = _at(graphs, 3, 0)
    graph_tools.perform(graphs, f"tap:{x},{y}")
    assert graphs.tools.trace_at == pytest.approx((3, 0), abs=0.05)
    assert graph_tools.readout(graphs).startswith("rel1: (3")
    places = []
    for _ in range(12):
        state.key_event("Arrow Right")
        assert graphs.tools.trace_at is not None
        places.append(graphs.tools.trace_at)
    assert all(math.hypot(*place) == pytest.approx(3, abs=0.02) for place in places)
    assert math.dist(places[0], places[-1]) > 0.5  # it moves on, not back and forth
    before = graphs.tools.trace_at
    graphs.set_window(graph_tools.STANDARD)
    state.key_event("Arrow Right")
    assert before is not None
    assert graphs.tools.trace_at is not None
    assert math.dist(before, graphs.tools.trace_at) < 1.0  # by place, not by number


@pytest.mark.parametrize("graph", [CIRCLE, ELLIPSE], ids=["relation", "parametric"])
def test_zero_maximum_and_gradient(graph: tuple[str, ...]) -> None:
    _, graphs = _page(graph)
    assert _analyse(graphs, "zero", (1, 0), (5, 0)).point == pytest.approx((3, 0))
    top = _analyse(graphs, "maximum", (-2, 0), (2, 0)).point
    assert top == pytest.approx((0, 3 if graph is CIRCLE else 2), abs=1e-6)
    above = _analyse(graphs, "dydx", (1.5, 4))
    below = _analyse(graphs, "dydx", (1.5, -4))
    assert above.point is not None
    assert above.point[1] > 0
    assert above.value is not None
    assert above.value < 0
    assert below.value == pytest.approx(-above.value)


def test_an_intersection_with_a_function_follows_a_slider() -> None:
    state, graphs = _page()
    graphs.session.eval("k:=1")
    graphs.submit(0, "k*x")
    graphs.open_kind("relation")
    graphs.submit(graphs.active_index, "x^2+y^2=8")
    found = _analyse(graphs, "intersection", (0, 0), (5, 0))
    assert found.point == pytest.approx((2, 2))
    graphs.session.eval("k:=0")
    graphs.redraw_using("k")
    moved = graph_analyze.result(graphs, graphs.objects[-1])
    assert moved is not None
    assert moved.point == pytest.approx((math.sqrt(8), 0))
    copy = graphs_of(loads(dumps(state.document)).current)
    assert copy is not None
    assert len(copy.objects) == 1


def test_items_for_functions_only_say_so() -> None:
    _, graphs = _page(CIRCLE)
    menu = graph_analyze.menu(graphs)
    assert _item(menu, "Integral").hint == graph_analyze.FUNCTIONS_ONLY
    assert not _item(menu, "Integral").enabled
    assert _item(menu, "Zero").enabled
    assert _item(menu, "Intersection").hint == graph_analyze.NEEDS_TWO


@pytest.mark.parametrize(
    ("graph", "place", "name"),
    [
        (CIRCLE, (0, 3), "rel1"),
        (ELLIPSE, (0, -2), "x1"),
        (("sequence", "n^2/4", ""), (4, 4), "u1"),
        (("diffeq", "y1", "0", "1"), (0, 1), "d1"),
        (("scatter", "{1,2,3}", "{4,5,6}"), (2, 5), "s1"),
    ],
    ids=["relation", "parametric", "sequence", "diffeq", "scatter"],
)
def test_each_kind_can_be_clicked_but_not_dragged(
    graph: tuple[str, ...], place: tuple[float, float], name: str
) -> None:
    _, graphs = _page(graph)
    graphs.show_axes = False
    x, y = _at(graphs, *place)
    assert graph_context.target_at(graphs, x, y) == f"graph:{name}"
    assert graph_drag.target(graphs, x, y, "mouse") is None
    graph_drag.select(graphs, x, y)
    assert graphs.selected == {("graph", name)}


def test_colour_and_pin_from_the_menu_are_kept_and_undone() -> None:
    state, graphs = _page(("function", "x"))
    menu = graph_context.menu(graphs, "graph:f1")
    colours = _item(_item(menu, "Color"), "Line color")
    assert not _item(colours, "Blue").enabled  # it is blue now
    state.run_action("graphs", _item(colours, "Red").arg)
    assert graphs.colour("f1") == "graph_red"
    x, y = _at(graphs, 2, 2)
    assert graph_drag.target(graphs, x, y, "mouse") is not None
    state.run_action("graphs", _item(menu, "Pin").arg)
    assert graph_drag.target(graphs, x, y, "mouse") is None
    assert _item(graph_context.menu(graphs, "graph:f1"), "Unpin").enabled
    copy = graphs_of(loads(dumps(state.document)).current)
    assert copy is not None
    assert copy.colour("f1") == "graph_red"
    assert copy.attributes["f1"].pinned
    assert graphs.undo()
    assert graphs.undo()
    assert graphs.colour("f1") == "graph_blue"


def test_a_piece_of_text_can_be_worked_out_and_pinned() -> None:
    state, graphs = _page()
    graphs.texts.append(TextObject(1, 1, "3*4"))
    menu = graph_context.menu(graphs, "text:0")
    state.run_action("graphs", _item(menu, "Calculate").arg)
    assert graphs.texts[1].text == "12"
    x, y = _at(graphs, 1, 1)
    assert graph_drag.target(graphs, x + 3, y + 3, "mouse") is not None
    state.run_action("graphs", _item(menu, "Pin").arg)
    assert graph_drag.target(graphs, x + 3, y + 3, "mouse") is None
    copy = graphs_of(loads(dumps(state.document)).current)
    assert copy is not None
    assert copy.texts[0].pinned


@pytest.mark.parametrize(
    ("target", "labels"),
    [
        ("point:0", "Recent Label Attributes Hide Delete Redefine"),
        ("pointlabel:0", "Recent Attributes Hide Delete Store Variables"),
        ("text:0", "Recent Hide Delete Calculate"),
        ("label:f1", "Recent Hide Delete Calculate"),
    ],
)
def test_the_menus_are_the_devices(target: str, labels: str) -> None:
    """Emulator run 11, L1 and L2."""
    _, graphs = _page(("function", "x"))
    graphs.texts.append(TextObject(1, 1, "a"))
    graphs.objects.append(graph_analyze.AnalysisObject("point", ("f1",), (2.0,)))
    menu = graph_context.menu(graphs, target)
    assert menu is not None
    wanted = labels.split()
    assert [item.label for item in menu.items][: len(wanted)] == wanted


def test_a_scatter_plot_of_an_expression_follows_its_lists() -> None:
    _, graphs = _page()
    graphs.session.eval("xs:={1,2,3}")
    graphs.open_kind("scatter")
    index = graphs.active_index
    graphs.submit(index, "2*xs", "xs^2")
    entry = graphs.functions[index]
    assert graphs.pairs(entry) == [(2, 1), (4, 4), (6, 9)]
    graphs.session.eval("xs:={5}")
    assert graphs.pairs(entry) == [(10, 25)]


def test_a_scatter_plot_of_an_expression_in_the_engines_own_thread() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    remote.outbox.append(graph_calc_op(-1, "xs:={1,2}"))
    graphs.open_kind("scatter")
    index = graphs.active_index
    graphs.submit(index, "2*xs", "{3,4}")

    def turn() -> int:
        graphs.update()
        sent = remote.take()
        remote.accept(sent, engine.apply(0, sent))
        graphs.update()
        return len(sent)

    turn()
    turn()
    entry = graphs.functions[index]
    assert graphs.pairs(entry) == [(2, 3), (4, 4)]
    assert turn() == 0  # and is not asked again
    remote.outbox.append(graph_calc_op(-1, "xs:={7,8}"))
    turn()
    turn()
    assert graphs.pairs(entry) == [(14, 3), (16, 4)]
