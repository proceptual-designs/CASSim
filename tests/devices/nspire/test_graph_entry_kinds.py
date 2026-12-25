"""The Graphs entry line after a graph that is not a function, and a held Trace arrow
(FR-GRAPH-001, FR-GRAPH-002; Simon's check NO-14, 2026-12-25)."""

import asyncio
from typing import cast

import flet as ft
import pytest
from tests.app.test_keyboard import handheld_app

from cassim.app.theme import DARK
from cassim.devices.nspire.pages import graph_tools
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.devices.nspire.ui import app as app_module
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.devices.nspire.ui.state import AppState


def _on_graphs(state: AppState) -> Graphs:
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.scene(400, 400)
    return graphs


def _enter(state: AppState, text: str) -> None:
    for character in text:
        state.run_action("insert", character)
    state.run_action("enter", "")


def _active(graphs: Graphs) -> str:
    return graphs.functions[graphs.active_index].name


@pytest.mark.parametrize(
    ("kind", "text", "following"),
    [("relation", "x*x+y*y=9", "rel2"), ("polar", "2", "r2"), ("function", "x+1", "f2")],
)
def test_tab_opens_the_next_entry_of_the_kind_last_entered(
    kind: str, text: str, following: str
) -> None:
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry(f"kind:{kind}")
    _enter(state, text)
    assert not graphs.entry_visible
    state.run_action("tab", "")
    assert graphs.entry_visible
    assert _active(graphs) == following
    state.run_action("tab", "")  # with the line showing, and nothing typed: it stays
    assert _active(graphs) == following


def test_ctrl_g_opens_the_next_relation_and_the_menu_the_next_function() -> None:
    """As the device does (R13-AS33)."""
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry("kind:relation")
    _enter(state, "x=3")
    state.run_action("goto", "")
    assert _active(graphs) == "rel2"
    state.run_action("graphs", "kind:function")  # Menu > Graph entry/edit > Function
    assert _active(graphs) == "f1"


def test_tab_follows_the_latest_kind_back_to_functions() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry("kind:relation")
    _enter(state, "x=3")
    graphs.perform_entry("kind:function")
    _enter(state, "x+1")
    state.run_action("tab", "")
    assert _active(graphs) == "f2"


def test_tab_still_goes_through_a_parametric_graphs_boxes_first() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry("kind:parametric")
    state.run_action("insert", "t")
    state.run_action("tab", "")
    entry = graphs.functions[graphs.active_index]
    assert (entry.name, entry.part) == ("x1", 1)
    state.run_action("insert", "t")
    state.run_action("enter", "")
    state.run_action("tab", "")
    assert _active(graphs) == "x2"
    assert graphs.functions[graphs.active_index].part == 0


def test_the_functions_list_names_each_kind_as_its_entry_line_does() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    _enter(state, "x+1")
    graphs.perform_entry("kind:relation")
    _enter(state, "x+y=9")
    graphs.perform_entry("kind:parametric")
    graphs.submit(graphs.active_index, "t", "2*t")
    state.run_action("open_menu", "graphs_history")
    assert state.menu is not None
    labels = [row.label for row in state.menu.view().rows]
    assert {"f1(x) = x+1", "rel1(x,y): x+y=9", "rel2(x,y): …"} <= set(labels)
    assert {"x1(t) = t, y1(t) = 2*t", "x2(t) = …"} <= set(labels)


def test_a_relations_entry_line_has_a_colon_a_gap_and_a_level_tick_box() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry("kind:relation")
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    view.refresh(graphs, 600, 400)
    outer = cast("ft.Row", cast("ft.Container", view.functions.controls[0]).content)
    tick, column = outer.controls
    line = cast("ft.Row", cast("ft.Column", column).controls[0])
    assert cast("ft.Text", line.controls[0]).value == "rel1(x,y):"
    assert line.spacing >= 6
    assert cast("ft.Container", tick).height == line.height


def test_a_held_arrow_traces_faster_the_longer_it_is_down() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    _enter(state, "x")
    graph_tools.perform(graphs, "tool:trace")
    step = graph_tools.trace_step(graphs)
    moved = []
    for held in (0.0, 0.5, 1.5, 3.0):
        before = graphs.tools.trace_x or 0.0
        state.held = held
        state.run_action("right", "")
        moved.append(((graphs.tools.trace_x or 0.0) - before) / step)
    assert moved == pytest.approx([1, 1, 2, 5])


def test_a_held_arrow_passes_over_no_term_of_a_sequence() -> None:
    state = AppState()
    graphs = _on_graphs(state)
    graphs.perform_entry("kind:sequence")
    graphs.submit(graphs.active_index, "n", "")
    graph_tools.perform(graphs, "tool:trace")
    before = graphs.tools.trace_x
    assert before is not None
    state.held = 3.0
    state.run_action("right", "")
    assert graphs.tools.trace_x == before + 1


@pytest.mark.parametrize("keypad", [True, False])
def test_the_app_says_how_long_an_arrow_has_been_held(
    keypad: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, page = handheld_app()
    monkeypatch.setattr(app, "refresh", lambda: None)
    monkeypatch.setattr(app_module, "REPEAT_DELAY", 0.01)
    monkeypatch.setattr(app_module, "repeat_interval", lambda _: 0.01)
    held: list[float] = []
    run = app.state.run

    def spy(binding: app_module.Binding) -> None:
        held.append(app.state.held)
        run(binding)

    monkeypatch.setattr(app.state, "run", spy)

    async def hold() -> None:
        if keypad:
            app.hold_keypad_arrow("left", True)
        else:
            app.keyboard_down("Arrow Left")
            await app.on_key(
                ft.KeyboardEvent(
                    "keyboard_event",
                    cast("ft.Page", page),
                    "Arrow Left",
                    False,
                    False,
                    False,
                    False,
                )
            )
        task = asyncio.create_task(page.tasks.pop())
        await asyncio.sleep(0.08)
        if keypad:
            app.hold_keypad_arrow("left", False)
        else:
            app.keyboard_up("Arrow Left")
        await task

    asyncio.run(hold())
    assert held[0] == 0
    assert len(held) > 2
    assert held[1:] == sorted(held[1:])
    assert held[1] > 0
    assert app.state.held == 0
