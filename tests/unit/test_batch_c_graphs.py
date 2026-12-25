"""Graphs page faults the review of batch 2026-12-24c found (FR-GRAPH-001, FR-GRAPH-002,
FR-GRAPH-003, FR-GRAPH-005, FR-GRAPH-008)."""

import json
from collections.abc import Callable

import pytest

from cassim.device.engine import EngineCore, RemoteSession, graph_calc_op
from cassim.device.keys import Binding
from cassim.devices.nspire.pages import (
    graph_analyze,
    graph_context,
    graph_curves,
    graph_pick,
    graph_tools,
)
from cassim.devices.nspire.pages.graph_tools import Tool
from cassim.devices.nspire.pages.graphs import PLOTTING, Graphs
from cassim.devices.nspire.ui.state import AppState
from cassim.graph.scene import Dots, Segments

SIZE = (400, 400)


def _page(*entries: tuple[str, ...]) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(*SIZE)
    for kind, *texts in entries:
        graphs.open_kind(kind) if kind != "function" else graphs.select_empty_function()
        graphs.submit(graphs.active_index, *texts)
        assert graphs.functions[graphs.active_index].error == ""
    return state, graphs


def _named(graphs: Graphs, name: str):
    return next(entry for entry in graphs.functions if entry.name == name)


def _values(graphs: Graphs, name: str) -> list[tuple[int, float]]:
    return graph_curves.sequence_terms(graphs, _named(graphs, name))


@pytest.mark.parametrize(
    ("rule", "values"),
    [
        ("(-1)^n", [-1, 1, -1, 1]),
        ("(-2)^n", [-2, 4, -8, 16]),
        ("(-0.5)^n", [-0.5, 0.25, -0.125, 0.0625]),
        ("(-1)^n/n", [-1, 1 / 2, -1 / 3, 1 / 4]),
        ("-2^n", [-2, -4, -8, -16]),
    ],
)
def test_a_negative_number_to_the_power_n(rule: str, values: list[float]) -> None:
    _, graphs = _page(("sequence", rule, ""))
    assert [value for _, value in _values(graphs, "u1")][:4] == pytest.approx(values)


def test_a_number_straight_before_a_term_or_y() -> None:
    _, graphs = _page(("sequence", "0.8u1(n-1)+1", "2"))
    assert _values(graphs, "u1")[1] == (2, pytest.approx(2.6))
    graphs.open_kind("diffeq")
    index = graphs.active_index
    graphs.submit(index, "0.5y", "", "")
    assert graphs.functions[index].error == "Type y1 in place of y."
    graphs.submit(index, "0.5y1", "0", "1")
    assert graphs.functions[index].error == ""


@pytest.mark.parametrize(
    ("item", "typed", "name"),
    [(("7", "1"), ("n", "^", "2", "Enter", "Enter"), "u1"), (("8",), ("x", *["Enter"] * 3), "d1")],
)
def test_enter_past_an_empty_last_box_enters_the_graph(
    item: tuple[str, ...], typed: tuple[str, ...], name: str
) -> None:
    state, graphs = _page()
    for key in ("F2", "3", *item, *typed):
        state.key_event(key)
    assert _named(graphs, name).drawn


def test_a_refused_edit_leaves_the_graph_as_it_was() -> None:
    _, graphs = _page(("diffeq", "x", "0", "1"), ("sequence", "u1(n-1)*2", "1"))
    solution, sequence = _named(graphs, "d1"), _named(graphs, "u1")
    before = graph_curves.trace_points(graphs, solution), _values(graphs, "u1")
    graphs.submit(graphs.functions.index(solution), "x", "0", "")
    graphs.submit(graphs.functions.index(sequence), "u1(n-1)*2", "")
    assert solution.error
    assert sequence.error
    assert (graph_curves.trace_points(graphs, solution), _values(graphs, "u1")) == before
    graphs.submit(graphs.functions.index(solution), "x", "", "")  # the field alone will do
    assert solution.start is None


def test_a_sequence_with_no_first_term_replaces_what_the_calculator_had() -> None:
    _, graphs = _page(("sequence", "n^2", ""))
    assert graphs.session.eval("u1(5)").text == "25"
    graphs.submit(graphs.functions.index(_named(graphs, "u1")), "1/(n-1)", "")
    assert graphs.session.eval("u1(5)").text == "1/4"  # exact (emulator run 13, AS24)
    assert graphs.session.eval("u1(1)").text == "undef"


def test_a_large_irrational_term_is_not_made_a_fraction() -> None:
    """PR 40's review: some fraction is always near a number past a million."""
    _, graphs = _page(("sequence", "10^7*√(n)", ""))
    assert graphs.session.eval("u1(2)").text == "14142136."
    graphs.submit(graphs.functions.index(_named(graphs, "u1")), "1000*(3/4)^n", "")
    assert graphs.session.eval("u1(2)").text == "1125/2"


def test_undo_puts_back_every_box() -> None:
    _, graphs = _page(("sequence", "u1(n-1)*2", "1"), ("diffeq", "x", "0", "1"))
    for name, box, text in (("u1", 1, "5"), ("d1", 2, "7")):
        entry = _named(graphs, name)
        old = entry.parts[box].editor.linear()
        entry.parts[box].editor.clear()
        entry.part = box
        graphs.active_index = graphs.functions.index(entry)
        for key in text:
            entry.parts[box].editor.insert_text(key)
        graphs.submit_editor(graphs.active_index)
        assert _named(graphs, name).texts[box] == text
        assert graphs.undo()
        assert _named(graphs, name).parts[box].editor.linear() == old
        assert _named(graphs, name).texts[box] == old


@pytest.mark.parametrize("digits", ["fix0", "float2"])
def test_a_scatter_plot_of_an_expression_uses_every_digit(digits: str) -> None:
    _, graphs = _page()
    graphs.session.set(digits=digits)
    graphs.session.eval("xs:={0.123456,1.5,123.456}")
    graphs.open_kind("scatter")
    graphs.submit(graphs.active_index, "2*xs", "xs")
    pairs = graphs.pairs(graphs.functions[graphs.active_index])
    assert [x for x, _ in pairs] == pytest.approx([0.246912, 3, 246.912])


def test_two_pages_scatter_plots_each_get_their_lists() -> None:
    """In the browser the page shown takes the engine's replies, whichever page asked."""
    remote, engine = RemoteSession(0), EngineCore()
    remote.set(digits="fix0")
    remote.outbox.append(graph_calc_op(-1, "xs:={1.25,2}"))
    remote.outbox.append(graph_calc_op(-1, "ys:={3,4}"))
    first, second = Graphs(remote), Graphs(remote)
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    for page, text in ((first, "2*xs"), (second, "5*ys")):
        page.open_kind("scatter")
        page.submit(page.active_index, text, "{1,2}")
        page.update()
    sent = remote.take()
    remote.accept(sent, engine.apply(0, json.loads(json.dumps(sent))))
    second.update()  # only the second page is shown
    second.update()
    assert second.pairs(second.functions[second.active_index]) == [(15, 1), (20, 2)]
    assert first.pairs(first.functions[first.active_index]) == [(2.5, 1), (4, 2)]


def test_a_sheets_table_has_functions_still_being_compiled() -> None:
    state, graphs = _page(("function", "x^2"))
    entry = _named(graphs, "f1")
    compiled, entry.compiled, entry.error = entry.compiled, None, PLOTTING
    state.run_action("add_page", "spreadsheet")
    state.key_event("t", ctrl=True)
    table = state.sheet_table()
    assert table is not None
    assert table.table is not None
    assert table.table.columns == ["f1"]
    assert compiled is not None


def _plotting(kind: str, *typed: str) -> tuple[Graphs, Callable[[], None]]:
    """A page whose graph the engine has not answered about yet, and what brings the answer."""
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    if kind != "function":
        graphs.open_kind(kind)
    graphs.submit(graphs.active_index, *typed)

    def answer() -> None:
        sent = remote.take()
        remote.accept(sent, engine.apply(0, json.loads(json.dumps(sent))))
        graphs.update()

    return graphs, answer


@pytest.mark.parametrize(
    ("kind", "typed"), [("function", ("x^2",)), ("polar", ("2",)), ("relation", ("x^2+y^2=4",))]
)
def test_a_trace_chosen_while_the_graph_is_plotted_starts_when_it_is_there(
    kind: str, typed: tuple[str, ...]
) -> None:
    """FR-GRAPH-002: on a slow computer the menu is quicker than the engine (Simon, 2026-12-25)."""
    graphs, answer = _plotting(kind, *typed)
    graph_tools.perform(graphs, "tool:trace")
    graphs.update()  # no answer yet
    assert graphs.tools.tool is None
    assert graph_tools.key(graphs, Binding("right"))  # not the entry line's
    answer()
    assert graphs.tools.tool is graph_tools.Tool.TRACE
    assert graphs.tools.trace_at is not None
    assert graphs.tools.waiting is None


@pytest.mark.parametrize("key", [Binding("escape"), Binding("insert", "2")], ids=lambda x: x.action)
def test_a_waiting_trace_is_given_up_for_another_key(key: Binding) -> None:
    graphs, answer = _plotting("function", "x^2")
    graph_tools.perform(graphs, "tool:trace")
    assert graph_tools.key(graphs, key) == (key.action == "escape")
    answer()
    assert graphs.tools.tool is None


def test_a_trace_does_not_wait_for_a_graph_that_fails_or_for_none() -> None:
    graphs, answer = _plotting("function", "[1,2]")
    graph_tools.perform(graphs, "tool:trace")
    answer()
    assert graphs.functions[0].compiled is None
    assert graphs.tools.waiting is None  # and does not start by itself later
    empty = Graphs(RemoteSession(0))
    graph_tools.perform(empty, "tool:trace")
    assert empty.tools.waiting is None


def test_analyze_graph_waits_for_its_graph() -> None:
    """FR-GRAPH-003 (once PLAN.md section 12, A26): zero chosen before f1 is plotted starts when it
    is; for a graph that fails, it is dropped."""
    graphs, answer = _plotting("function", "x^2-1")
    graph_analyze.start(graphs, "zero")
    assert graphs.tools.tool is None
    assert graph_tools.key(graphs, Binding("right"))  # meant for what is about to start
    answer()
    assert graphs.tools.tool is graph_tools.Tool.ANALYZE
    assert graphs.tools.analysis == "zero"
    assert graphs.tools.waiting is None
    graphs, answer = _plotting("function", "[1,2]")
    graph_analyze.start(graphs, "zero")
    answer()
    assert (graphs.tools.tool, graphs.tools.waiting) == (None, None)


def test_a_page_not_shown_takes_its_functions() -> None:
    remote, engine = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)
    graphs.submit(0, "x^2")
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    assert _named(graphs, "f1").error == PLOTTING
    graphs.take_functions()
    entry = _named(graphs, "f1")
    assert entry.error == ""
    assert entry.compiled is not None
    assert entry.compiled(3) == 9


@pytest.mark.parametrize(
    "traced", [("parametric", "3cos(t)", "3sin(t)"), ("polar", "3"), ("relation", "x^2+y^2=9")]
)
def test_trace_all_puts_every_dot_on_the_line(traced: tuple[str, ...]) -> None:
    _, graphs = _page(("function", "x^2/4"), ("sequence", "n", ""), traced)
    graphs.tools.trace_index = graphs.active_index = next(
        n for n, entry in enumerate(graphs.functions) if entry.kind == traced[0] and entry.drawn
    )
    graph_tools.start(graphs, graph_tools.Tool.TRACE_ALL)
    for _ in range(5):
        graph_tools.key(graphs, Binding("right"))
    assert graphs.tools.tool is Tool.TRACE_ALL
    at = graphs.tools.trace_at
    assert at is not None
    index = graphs.functions.index(_named(graphs, "f1"))
    assert graph_tools.trace_place(graphs, index) == pytest.approx((at[0], at[0], at[0] ** 2 / 4))
    sequence = graph_tools.trace_place(graphs, graphs.functions.index(_named(graphs, "u1")))
    assert sequence is not None
    assert abs(sequence[1] - max(at[0], 1)) <= 0.5


def test_a_pinned_curve_is_not_dragged_from_a_point_on_its_vertex() -> None:
    _, graphs = _page(("function", "x^2"))
    graph_analyze.perform(graphs, "analyze:minimum")
    for x in (-2, 2):
        sx, sy = graphs.window.to_screen(x, 0, *SIZE)
        graph_analyze.perform(graphs, f"tap:{sx},{sy}")
    assert graphs.objects
    vertex = graphs.window.to_screen(0, 0, *SIZE)
    kinds = graph_pick.drag_kinds(graphs, touch=False)

    def target() -> graph_pick.Target | None:
        return graph_pick.drag_target(graphs, *vertex, graph_pick.MOUSE, kinds)

    found = target()
    assert found is not None
    assert found.kind == graph_pick.CURVE
    graph_context.perform(graphs, "pin:curve:0")
    assert graph_pick.pinned(graphs, graph_pick.CURVE, "0")
    assert target() is None


def test_the_table_item_is_for_graphs_it_can_show() -> None:
    _, graphs = _page(("function", "x^2"), ("polar", "3"))

    def enabled(name: str) -> bool:
        menu = graph_context.menu(graphs, f"graph:{name}")
        assert menu is not None
        return next(item for item in menu.items if item.label == "Table").enabled

    assert enabled("f1")
    assert enabled("r1")  # by θ (emulator run 13, AB8, has x1 and y1 by t)


def test_the_dots_drawn_by_trace_all_are_on_its_line() -> None:
    _, graphs = _page(("function", "x^2/4"), ("parametric", "3cos(t)", "3sin(t)"))

    index = next(n for n, entry in enumerate(graphs.functions) if entry.kind == "parametric")
    graphs.tools.trace_index = index
    graph_tools.start(graphs, Tool.TRACE_ALL)
    for _ in range(6):
        graph_tools.key(graphs, Binding("right"))
    layers = graphs.scene(*SIZE).layers
    shapes = [shape for layer in layers for shape in layer.shapes]
    line = next(
        s for s in shapes if isinstance(s, Segments) and s.points[0][1] == 0 and len(s.points) == 2
    )
    dots = [s for s in shapes if isinstance(s, Dots) and len(s.points) == 1 and s.size == 9]
    assert len(dots) == 2
    assert all(dot.points[0][0] == pytest.approx(line.points[0][0]) for dot in dots)
