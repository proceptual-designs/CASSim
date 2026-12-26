# Requirements traced here: FR-CAT-001, FR-CALC-004, FR-GRAPH-005
"""Noether's menus and pages as emulator check 6, run 12 showed them (2026-12-15:
`emulator-check6-run12-results.md`, parts AN and AE, in the evidence repository)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import cast

import flet as ft

from cassim.app.theme import DARK
from cassim.device.engine import EngineCore, RemoteSession
from cassim.devices.nspire.pages import graph_sliders
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.pages.graphs import Graphs
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.devices.nspire.ui.state import AppState, Mode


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


def _walk(control: ft.Control) -> Iterator[ft.Control]:
    yield control
    content = getattr(control, "content", None)
    if isinstance(content, ft.Control):
        yield from _walk(content)
    for child in getattr(control, "controls", None) or []:
        yield from _walk(child)


def test_a_minimized_slider_has_step_buttons_before_its_value() -> None:
    """Run 12 AE4: minimized, the slider is one line, `<` and `>` then `a =1.`; `>` steps the
    value up by the step size (1. to 2. to 3.) and `<` down."""
    state, graphs = _graphs_page()
    graphs.submit(0, "a*x^2", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graph_sliders.perform(graphs, "slider_minimize:a")
    actions: list[tuple[str, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    view.refresh(graphs, 600, 400)
    texts = [
        control.value
        for slider in view._stack.controls[1:]
        for control in _walk(slider)
        if isinstance(control, ft.Text)
    ]
    assert texts == ["<", ">", "a =1."]
    assert not any(isinstance(c, ft.Slider) for s in view._stack.controls for c in _walk(s))
    buttons = [
        control
        for slider in view._stack.controls[1:]
        for control in _walk(slider)
        if isinstance(control, ft.GestureDetector)
        and control.on_tap is not None
        and isinstance(control.content, ft.Container)
        and isinstance(control.content.content, ft.Text)
    ]
    for button in buttons:
        cast("Callable[[object], None]", button.on_tap)(None)
    assert actions == [("graphs", "slider_step:a:-1"), ("graphs", "slider_step:a:1")]
    state.run_action("graphs", "slider_step:a:1")
    state.run_action("graphs", "slider_step:a:1")
    assert graphs.sliders[0].value == 3.0
    state.run_action("graphs", "slider_step:a:-1")
    assert graphs.sliders[0].value == 2.0
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(1.0) == 2.0  # the graph follows


def test_a_value_outside_the_range_is_kept_with_a_warning_and_no_knob() -> None:
    """Run 12 AE2: Value 8 with Maximum 5, then OK: a Warning (OK alone, CASSim's words), the
    label `a =8.`, the range still -5 to 5, and no knob on the track. Min > Max is refused."""
    state, graphs = _graphs_page()
    graphs.submit(0, "a*x^2", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    state.run_action("graphs", "dialog:slider_settings:a")
    form = state.form
    assert form is not None
    assert form.title == "Slider settings"
    defaults = {field.name: field.default for field in form.fields}
    state.finish_form({**defaults, "value": "8"})
    slider = graphs.sliders[0]
    assert (slider.value, slider.minimum, slider.maximum, slider.inside) == (8.0, -5.0, 5.0, False)
    warning = state.form
    assert warning is not None
    assert (warning.title, warning.fields) == ("Warning", ())
    assert state.finish_form({}) == []
    assert state.form is None
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(1.0) == 8.0  # the graph uses the value kept

    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    view.refresh(graphs, 600, 400)
    tracks = [c for s in view._stack.controls for c in _walk(s) if isinstance(c, ft.Slider)]
    assert len(tracks) == 1
    assert (tracks[0].value, tracks[0].thumb_color) == (5.0, DARK.screen)  # no knob
    texts = [c.value for s in view._stack.controls[1:] for c in _walk(s) if isinstance(c, ft.Text)]
    assert "a =8." in texts
    assert [text for text in texts if text in ("-5.", "5.")] == ["-5.", "5."]

    wizard = graph_sliders.settings_wizard(graphs, "a")
    assert wizard.problems({**wizard.defaults(), "minimum": "5", "maximum": "-5"})


def test_the_warning_dialog_has_ok_alone_on_the_screen() -> None:
    """Run 12 AE2: the device's Warning has one button, OK."""
    state, graphs = _graphs_page()
    state.mode = Mode.HANDHELD
    graph_sliders.add(graphs, graph_sliders.Slider("a"))
    state.run_action("graphs", "dialog:slider_settings:a")
    screen = state.screen_form
    assert screen is not None
    screen.values["value"] = "8"
    screen.press("OK")
    warning = state.screen_form
    assert warning is not None
    assert (warning.title, warning.buttons, warning.hint) == (
        "Warning",
        ("OK",),
        graph_sliders.OUTSIDE_RANGE,
    )
