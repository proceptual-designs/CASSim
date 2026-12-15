# Requirements traced here: FR-CAT-001, FR-CALC-004, FR-GRAPH-005
"""Noether's menus and pages as emulator check 6, run 12 showed them (2026-12-15:
`emulator-check6-run12-results.md`, parts AN and AE, in the evidence repository)."""

from __future__ import annotations

from cassim.device.engine import EngineCore, RemoteSession
from cassim.devices.nspire.pages import graph_sliders
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.devices.nspire.ui.state import AppState


def _calculator(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _type(state: AppState, text: str) -> None:
    for char in text:
        state.key_event(char)


def _graphs_page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _insert_slider(state: AppState) -> None:
    state.run_action("graphs", "dialog:slider_insert")
    form = state.form
    assert form is not None
    state.finish_form({field.name: field.default for field in form.fields})


def test_difference_list_pastes_delta_list_and_a_typed_delta_list_is_shown_so() -> None:
    """Run 12 AN8: Menu > Statistics > List operations > 6 Difference list pastes `ΔList()`;
    a typed `deltaList(` is taken and shown as `ΔList(` in the history."""
    state = AppState()
    for key in ("F2", "6", "4", "6"):
        state.key_event(key)
    calculator = _calculator(state)
    assert calculator.editor.linear() == "ΔList()"
    calculator.editor.clear()
    _type(state, "deltaList({1,4,9})")
    state.key_event("Enter")
    entry = calculator.history[-1]
    assert (entry.text, entry.result.text) == ("ΔList({1,4,9})", "{3,5}")
    _type(state, "ΔList({1,4,9,16})")
    state.key_event("Enter")
    assert calculator.history[-1].result.text == "{3,5,7}"


def test_sliders_are_not_stacked_each_new_one_covers_the_last() -> None:
    """Run 12 AE5: Insert slider puts v1 at the top right and v2 exactly on it; offered
    sliders c and d both land at the lower left."""
    state, graphs = _graphs_page()
    _insert_slider(state)
    _insert_slider(state)
    graphs.submit(0, "c*x^2", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:c")
    graphs.submit(1, "d*x", offer=True)
    graph_sliders.perform(graphs, "sliders_create:1:d")
    places = {slider.variable: slider.place for slider in graphs.sliders}
    insert, offer = graph_sliders.SPOTS["insert"], graph_sliders.SPOTS["offer"]
    assert places == {"v1": insert, "v2": insert, "c": offer, "d": offer}


def test_a_function_with_an_unticked_slider_name_is_silently_not_drawn() -> None:
    """Run 12 AE3: `a*x+b` with only a's slider made: no error anywhere, f1 not drawn, its
    entry still ticked; in the browser too, where the engine compiles it."""
    state, graphs = _graphs_page()
    _type(state, "a*x+b")
    state.key_event("Enter")
    state.finish_form({"a": "1", "b": "0"})
    entry = graphs.functions[0]
    assert (entry.compiled, entry.error, entry.visible) == (None, "", True)
    assert not graphs.entry_visible  # no error holds the entry line open

    session, engine = RemoteSession(0), EngineCore()
    remote = Graphs(session)
    remote.submit(0, "c*x+d")
    sent = session.take()
    session.accept(sent, engine.apply(0, sent))
    remote.update()
    assert (remote.functions[0].compiled, remote.functions[0].error) == (None, "")
