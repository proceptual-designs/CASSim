"""Emulator check 6, run 13 (2026-12-25), on Noether's Graphs page: what Trace shows (AB14,
AB15) and a slider whose variable another page changes (T49).

Requirements: FR-GRAPH-002, FR-GRAPH-005, FR-DOC-008.
"""

from __future__ import annotations

import math

import pytest

from cassim.core.settings import updated
from cassim.device.engine import EngineCore, RemoteSession, eval_op
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_sliders, graph_table, graph_tools
from cassim.devices.nspire.pages.graph_sliders import Slider
from cassim.devices.nspire.pages.graphs import PARAMETRIC, POLAR, SCATTER, Graphs, graphs_of
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps


def _page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(400, 400)
    return state, graphs


def _enter(graphs: Graphs, kind: str, *texts: str) -> int:
    graphs.open_kind(kind)
    index = graphs.active_index
    graphs.submit(index, *texts)
    assert not graphs.functions[index].error
    return index


def _keys(state: AppState, *keys: str) -> None:
    for key in keys:
        state.key_event(key)


def _trace(state: AppState, graphs: Graphs, index: int) -> str:
    graphs.active_index = index
    graph_tools.perform(graphs, "tool:trace")
    return graph_tools.readout(graphs)


def test_trace_moves_a_parametric_graph_by_a_tenth_of_t() -> None:
    state, graphs = _page()
    index = _enter(graphs, PARAMETRIC, "3cos(t)", "2sin(t)")
    assert _trace(state, graphs, index) == "x1: (3, 0), t=0"
    _keys(state, "Arrow Right")
    assert graph_tools.readout(graphs).endswith("t=0.1")
    _keys(state, "1", "Enter")
    assert graph_tools.readout(graphs) == "x1: (1.62, 1.68), t=1"
    _keys(state, *"0.55", "Enter")  # between two steps: t itself, not the nearest step
    assert graph_tools.readout(graphs).endswith("t=0.55")
    assert graphs.tools.trace_at == pytest.approx((3 * math.cos(0.55), 2 * math.sin(0.55)))
    _keys(state, *"99", "Enter")  # past the end: the last point
    assert (graphs.tools.trace_x or 0) <= graphs.functions[index].span[1]


def test_trace_reads_a_polar_graph_as_r_and_theta() -> None:
    state, graphs = _page()
    index = _enter(graphs, POLAR, "4cos(2θ)")
    assert _trace(state, graphs, index) == "r1: (4, 0 rad)"
    _keys(state, "1", "Enter")
    assert graph_tools.readout(graphs) == "r1: (-1.66, 1 rad)"  # r as it is, negative too


def test_in_degree_trace_goes_by_the_graphs_own_step() -> None:
    state, graphs = _page()
    graphs.session.settings = updated(graphs.session.settings, {"angle": "degree"})
    graphs.update()
    index = _enter(graphs, POLAR, "2")
    assert _trace(state, graphs, index) == "r1: (2, 0°)"
    _keys(state, "Arrow Right")
    assert graph_tools.readout(graphs) == "r1: (2, 7.5°)"


def test_trace_goes_from_dot_to_dot_and_from_plot_to_plot() -> None:
    state, graphs = _page()
    one = _enter(graphs, SCATTER, "{1,2,3,3}", "{1,4,2,5}")
    two = _enter(graphs, SCATTER, "{1,2,3}", "{0,3,1}")
    line = _enter(graphs, "function", "x")
    assert _trace(state, graphs, one) == "s1: (1, 1)"
    _keys(state, "Arrow Right")
    assert graph_tools.readout(graphs) == "s1: (2, 4)"
    _keys(state, "9", "Enter")
    assert graph_tools.readout(graphs) == "s1: (2, 4)"  # typing does nothing there
    assert not graphs.texts[1:]
    _keys(state, *["Arrow Right"] * 5)
    assert graph_tools.readout(graphs) == "s1: (3, 5)"  # the last, and it stops
    while graphs.tools.trace_index != two:
        _keys(state, "Arrow Down")
    assert graph_tools.readout(graphs).startswith("s2: (3, 1")
    while graphs.tools.trace_index != line:
        _keys(state, "Arrow Down")
    assert graph_tools.readout(graphs) == "f1: (3, 3)"  # the same x


def _with_slider() -> tuple[AppState, Graphs, Slider]:
    state, graphs = _page()
    graph_sliders.add(graphs, Slider("a"))
    graphs.submit(0, "a*x+2")
    graphs.update()
    assert graphs.functions[0].compiled is not None
    return state, graphs, graphs.sliders[0]


def test_deleting_a_sliders_variable_empties_it_and_takes_its_graph() -> None:
    state, graphs, slider = _with_slider()
    graphs.session.eval("DelVar a")
    graphs.update()
    assert slider.unset
    assert not slider.inside  # no knob
    assert graphs.functions[0].compiled is None
    again = graphs_of(loads(dumps(state.document)).current)
    assert again is not None
    again.update()
    assert again.sliders[0].unset  # and it is not given its old value back
    assert not again.session.is_defined("a")
    graph_sliders.set_value(graphs, "a", 2)
    assert not slider.unset
    assert graphs.functions[0].compiled is not None


def test_a_slider_shows_a_value_given_on_another_page() -> None:
    _, graphs, slider = _with_slider()
    graphs.session.eval("a:=3")
    graphs.update()
    assert slider.value == 3
    rule = graphs.functions[0].compiled
    assert rule is not None
    assert rule(1) == 5
    graphs.session.eval("a:=1/2")
    graphs.update()
    assert slider.value == 0.5


def test_fewer_digits_shown_do_not_round_a_sliders_value() -> None:
    _, graphs, slider = _with_slider()
    slider.step = 0.0001
    graph_sliders.set_value(graphs, "a", 1.2346)
    graphs.update()
    graphs.session.settings = updated(graphs.session.settings, {"digits": "float2"})
    graphs.update()
    graphs.update()
    assert slider.value == 1.2346


def test_in_the_browser_a_sliders_own_move_is_not_undone_by_an_old_value() -> None:
    """The store has the old value until the engine answers (FR-DOC-008)."""
    session, core = RemoteSession(1), EngineCore()

    def answer(*more: object) -> None:
        ops = [*session.take(), *more]
        session.accept(ops, core.apply(1, ops))  # ty: ignore[invalid-argument-type]

    graphs = Graphs(session)
    graph_sliders.add(graphs, Slider("a"))
    answer()
    graphs.update()
    graph_sliders.set_value(graphs, "a", 4)
    graphs.update()  # not answered yet
    assert graphs.sliders[0].value == 4
    answer()
    graphs.update()
    assert graphs.sliders[0].value == 4
    answer(eval_op("a:=2", approximate=False))
    graphs.update()
    assert graphs.sliders[0].value == 2
    answer(eval_op("DelVar a", approximate=False))
    graphs.update()
    assert graphs.sliders[0].unset


def test_ctrl_t_tables_a_parametric_graph_by_t() -> None:
    """AB8: column t, then x1(t) with its rule, and y1 to its right."""
    state, graphs = _page()
    _enter(graphs, PARAMETRIC, "t+1", "t^2")
    state.key_event("Escape")
    state.key_event("t", ctrl=True)
    table = graphs.table
    assert table is not None
    assert table.columns == ["x1", "y1"]
    assert graph_table.variable(graphs) == "t"
    assert graph_table.expression(graphs, "y1") == "t^2"
    assert graph_table.cells(graphs)[2] == ("2.", ["3.", "4."])
    again = graphs_of(loads(dumps(state.document)).current)
    assert again is not None
    assert graph_table.cells(again)[2] == ("2.", ["3.", "4."])


def test_a_table_has_one_independent_variable() -> None:
    state, graphs = _page()
    _enter(graphs, "function", "2x")
    _enter(graphs, POLAR, "3θ")
    graphs.active_index = 0
    state.key_event("Escape")
    state.key_event("t", ctrl=True)
    table = graphs.table
    assert table is not None
    assert table.columns == ["f1"]
    labels = [item.label for item in graph_table.choose_menu(graphs).items]
    assert labels == ["f1(x)=2x", "r1(θ)=3θ"]
    graph_table.choose(graphs, "r1")
    assert (table.columns, graph_table.variable(graphs)) == (["r1"], "θ")
    assert graph_table.cells(graphs)[1] == ("1.", ["3."])
    graph_table.choose(graphs, "f1")
    assert (table.columns, graph_table.variable(graphs)) == (["f1"], "x")
