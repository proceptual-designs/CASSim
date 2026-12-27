"""Sliders on a Noether Graphs page (FR-GRAPH-005; emulator-graphs2 and graphs3, D16)."""

import math
from collections.abc import Callable
from typing import Any, cast

import flet as ft

from cassim.app.theme import DARK
from cassim.core.session import Session
from cassim.device.engine import (
    EngineCore,
    RemoteSession,
    eval_op,
    graph_calc_op,
    graph_compile_op,
    store_op,
)
from cassim.device.wizard import Wizard
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_context, graph_sliders
from cassim.devices.nspire.pages.graph_sliders import Slider
from cassim.devices.nspire.pages.graphs import PARAMETRIC, POLAR, Graphs, graphs_of
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps


def _graphs_page() -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    return state, graphs


def _type(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)


def test_names_a_slider_could_set_are_found_in_the_order_typed() -> None:
    """D16: `a*x^2` offers `a`, `t^2` offers `t`; x, built-ins, constants and calls do not."""
    session = Session()
    session.eval("k:=2")
    found = graph_sliders.slider_names("b*sin(x)+pi*k+f(x)+a*b+@e", session.is_defined)
    assert found == ["b", "a"]
    assert graph_sliders.slider_names("t^2", session.is_defined) == ["t"]
    assert graph_sliders.slider_names("x^2+", session.is_defined) == []  # does not parse


def test_a_function_with_an_undefined_name_offers_sliders_and_ok_draws_it() -> None:
    """D16: Enter on `a*x^2` opens Create sliders with `a` ticked; OK makes slider a = 1,
    -5 to 5, at the lower left, and the parabola is drawn at once."""
    state, graphs = _graphs_page()
    _type(state, "a*x^2")
    state.key_event("Enter")
    form = state.form
    assert form is not None
    assert form.title == "Create sliders"
    assert [(field.name, field.default, field.toggle) for field in form.fields] == [
        ("a", "1", True)
    ]
    entry = graphs.functions[0]
    assert entry.compiled is None  # waits for the dialog
    state.finish_form({"a": "1"})
    assert [slider.variable for slider in graphs.sliders] == ["a"]
    slider = graphs.sliders[0]
    assert (slider.value, slider.minimum, slider.maximum) == (1.0, -5.0, 5.0)
    assert slider.place == graph_sliders.SPOTS["offer"]
    assert entry.compiled is not None
    assert entry.compiled(3.0) == 9.0
    assert graphs.session.is_defined("a")


def test_esc_on_the_offer_puts_the_line_away_and_keeps_its_place() -> None:
    """D16: Esc closed the entry line and drew nothing; f4 stayed taken (the next function
    line was f5)."""
    state, graphs = _graphs_page()
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    _type(state, "k*x")
    state.key_event("Enter")
    assert state.form is not None
    state.close_form()
    state.escape_wizard(shown[-1])  # Esc, as the dialog's view does
    entry = graphs.functions[0]
    assert (entry.expression, entry.compiled, graphs.entry_shown) == ("k*x", None, False)
    assert not graphs.sliders
    assert graphs.functions[-1].name == "f2"


def test_moving_a_slider_snaps_to_its_step_and_redraws_the_graphs_that_use_it() -> None:
    _, graphs = _graphs_page()
    graphs.submit(0, "a*x^2", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graph_sliders.perform(graphs, "slider_value:a:2.37")
    assert graphs.sliders[0].value == 2.0  # a tenth of the range: to check, AE1
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(3.0) == 18.0
    graph_sliders.perform(graphs, "slider_value:a:99")
    assert graphs.sliders[0].value == 5.0  # kept in range


def test_a_slider_on_a_locked_variable_stays_where_it_is() -> None:
    """FR-CAT-002, `Lock`: neither a drag nor the settings dialog changes the variable."""
    state, graphs = _graphs_page()
    graph_sliders.add(graphs, Slider("b", value=2.0))
    session = state.document.problems[0].session
    session.eval("Lock b")
    asked: list[Wizard] = []
    state.show_wizard = asked.append
    state.run_action("graphs", "slider_value:b:4")
    state.prepare()
    # it says so, and the slider is drawn in grey (emulator run 14, R14-BN5)
    assert [(form.title, form.notice) for form in asked] == [("Error", True)]
    assert "b is locked" in asked[0].message
    slider = graph_sliders.find(graphs, "b")
    assert slider is not None
    assert slider.locked
    assert (slider.value, session.eval("b").text) == (2, "2")
    slider.animating = 1
    graph_sliders.tick(graphs)
    assert not slider.animating  # it stops, and does not ask again and again
    wizard = graph_sliders.settings_wizard(graphs, "b")
    assert wizard.steps is not None
    for binding in wizard.steps({**wizard.defaults(), "value": "4"}):
        graph_sliders.perform(graphs, binding.arg)
    state.prepare()
    assert (slider.value, session.eval("b").text) == (2, "2")
    session.eval("unLock b")
    graph_sliders.set_value(graphs, "b", 4.0)
    assert session.eval("b").text == "4"


def test_the_engine_hears_the_value_before_it_compiles_again() -> None:
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graphs.submit(0, "a*x^2", offer=True)
    assert graphs.slider_offer == (0, ("a",))
    graph_sliders.perform(graphs, "sliders_create:0:a")
    sent = remote.take()
    assert sent == [store_op({"a": 1.0}), graph_compile_op("f1", "a*x^2")]
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(2.0) == 4.0
    graph_sliders.perform(graphs, "slider_value:a:-3")
    sent = remote.take()
    assert sent == [store_op({"a": -3.0}), graph_compile_op("f1", "a*x^2")]
    assert graphs.functions[0].compiled is compiled  # kept till the reply: no flicker
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    again = graphs.functions[0].compiled
    assert again is not None
    assert again(2.0) == -12.0


def test_insert_slider_asks_for_v1_with_the_devices_fields() -> None:
    """Menu > 1 Actions > B Insert slider: Slider settings, Variable v1, Value 1, Minimum -5,
    Maximum 5, Step size Automatic, Display digits Float 3 (graphs3 D16)."""
    state, graphs = _graphs_page()
    state.run_action("graphs", "dialog:slider_insert")
    form = state.form
    assert form is not None
    assert form.title == "Slider settings"
    defaults = {field.name: field.default for field in form.fields}
    assert defaults == {
        "variable": "v1",
        "value": "1",
        "minimum": "-5",
        "maximum": "5",
        "step": "Automatic",
        "digits": "float3",
        "style": "horizontal",
        "minimized": "0",
        "show_variable": "1",
        "show_scale": "1",
    }
    state.finish_form({**defaults, "value": "2", "maximum": "10", "step": "0.5"})
    slider = graph_sliders.find(graphs, "v1")
    assert slider is not None
    assert (slider.value, slider.maximum, slider.step) == (2.0, 10.0, 0.5)
    assert slider.place == graph_sliders.SPOTS["insert"]
    assert graphs.session.is_defined("v1")


def test_slider_settings_refuse_a_range_the_wrong_way_round() -> None:
    _, graphs = _graphs_page()
    wizard = graph_sliders.settings_wizard(graphs)
    values = {**wizard.defaults(), "minimum": "5", "maximum": "-5"}
    assert wizard.problems(values) == ["Minimum must be less than Maximum"]
    assert wizard.problems({**wizard.defaults(), "variable": "sin"})


def test_the_sliders_menu_minimizes_and_deletes() -> None:
    """The device's mouse list: 1 Move, 2 Settings..., 3 Minimize, 4 Animate, 5 Delete."""
    _, graphs = _graphs_page()
    graph_sliders.add(graphs, Slider("a"))
    menu = graph_context.menu(graphs, "slider:a")
    assert menu is not None
    assert [(item.label, item.enabled) for item in menu.items] == [
        ("Move", False),
        ("Settings...", True),
        ("Minimize", True),
        ("Animate", True),
        ("Delete", True),
    ]
    graph_sliders.perform(graphs, "slider_minimize:a")
    assert graphs.sliders[0].minimized
    graph_sliders.perform(graphs, "slider_delete:a")
    assert not graphs.sliders


def test_delete_all_leaves_the_sliders() -> None:
    """graphs2 D16 and D24: sliders stay after Delete all."""
    _, graphs = _graphs_page()
    graphs.submit(0, "a*x", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graphs.delete_all()
    assert [slider.variable for slider in graphs.sliders] == ["a"]


def test_sliders_are_saved_and_their_values_set_before_the_graphs_are_drawn() -> None:
    state, graphs = _graphs_page()
    graphs.submit(0, "a*x^2", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graph_sliders.perform(graphs, "slider_value:a:3")
    graph_sliders.perform(graphs, "slider_place:a:0.5,0.25")
    reopened = graphs_of(loads(dumps(state.document)).current)
    assert reopened is not None
    assert [(s.variable, s.value, s.place) for s in reopened.sliders] == [("a", 3.0, (0.5, 0.25))]
    compiled = reopened.functions[0].compiled
    assert compiled is not None
    assert compiled(1.0) == 3.0
    assert reopened.slider_offer is None


def test_the_value_shows_as_the_device_shows_it() -> None:
    assert graph_sliders.value_text(1.0) == "1."
    assert graph_sliders.value_text(-4.0) == "-4."
    assert graph_sliders.value_text(2.5) == "2.5"


def test_a_slider_is_drawn_over_the_plot_with_its_name_track_and_ends() -> None:
    actions: list[tuple[str, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graph_sliders.add(graphs, Slider("a", place=(0.5, 0.25)))
    view.refresh(graphs, 600, 400)
    placed = [
        control
        for control in view._stack.controls
        if isinstance(control, ft.Container) and isinstance(control.content, ft.GestureDetector)
    ]
    assert len(placed) == 1
    assert placed[0].left == 300
    held = placed[0].content
    assert isinstance(held, ft.GestureDetector)
    box = held.content
    assert isinstance(box, ft.Container)
    column = box.content
    assert isinstance(column, ft.Column)
    name, track, ends = column.controls
    assert isinstance(name, ft.GestureDetector)
    assert isinstance(name.content, ft.Text)
    assert name.content.value == "a =1."
    assert isinstance(track, ft.Slider)
    assert (track.min, track.max, track.value, track.divisions) == (-5.0, 5.0, 1.0, 10)
    assert isinstance(ends, ft.Row)
    texts = [cast("ft.Text", cast("ft.GestureDetector", end).content) for end in ends.controls]
    assert [text.value for text in texts] == ["-5.", "5."]
    assert name.on_secondary_tap_down is not None
    handler = cast("Callable[[object], None]", name.on_secondary_tap_down)
    handler(None)
    assert actions[-1] == ("context_menu", "graphs_context_slider:a")


def test_animate_runs_to_an_end_and_back_until_stopped() -> None:
    """graphs3 D16: Animate ran a from 1 toward -5 and back; the item then read Stop animate."""
    _, graphs = _graphs_page()
    graphs.submit(0, "a*x", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graph_sliders.perform(graphs, "slider_animate:a")
    assert graph_sliders.animating(graphs)
    menu = graph_context.menu(graphs, "slider:a")
    assert menu is not None
    assert menu.items[3].label == "Stop animate"
    seen = []
    for _ in range(9):
        graph_sliders.perform(graphs, "slider_tick")
        seen.append(graphs.sliders[0].value)
    assert seen == [0.0, -1.0, -2.0, -3.0, -4.0, -5.0, -4.0, -3.0, -2.0]
    compiled = graphs.functions[0].compiled
    assert compiled is not None
    assert compiled(1.0) == -2.0  # the graph follows
    graph_sliders.perform(graphs, "slider_animate:a")
    assert not graph_sliders.animating(graphs)


def test_ok_with_a_name_unticked_draws_and_does_not_ask_again() -> None:
    """Review: `a*x+b`, Enter, untick b, OK made slider a and closed the dialog; it did not
    reopen with b for ever. The line is compiled, with b left undefined: not drawn, and no
    error shown (emulator run 12, AE3)."""
    state, graphs = _graphs_page()
    _type(state, "a*x+b")
    state.key_event("Enter")
    form = state.form
    assert form is not None
    assert [field.name for field in form.fields] == ["a", "b"]
    state.finish_form({"a": "1", "b": "0"})
    assert graphs.slider_offer is None
    assert state.form is None
    assert [slider.variable for slider in graphs.sliders] == ["a"]
    entry = graphs.functions[0]
    assert entry.expression == "a*x+b"
    assert (entry.compiled, entry.error, entry.visible) == (None, "", True)


def test_a_declined_offer_does_not_come_back_on_reopen_or_undo() -> None:
    """Review: Esc on Create sliders, then the document reopened or ctrl+Z: no dialog."""
    state, graphs = _graphs_page()
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    _type(state, "k*x")
    state.key_event("Enter")
    state.close_form()
    state.escape_wizard(shown[-1])
    reopened = graphs_of(loads(dumps(state.document)).current)
    assert reopened is not None
    assert reopened.slider_offer is None
    assert reopened.functions[0].expression == "k*x"
    _type(state, "x^2")
    state.key_event("Enter")
    assert graphs.slider_offer is None
    assert graphs.undo()
    assert graphs.slider_offer is None


def test_a_name_set_by_a_queued_op_is_defined_in_the_browser() -> None:
    """Review: at load in the browser a variable set by a Notes Math Box or another page's
    slider is still queued; it counts as defined, so no slider is offered for it."""
    remote = RemoteSession(0)
    remote.outbox.append(graph_calc_op(1000, "a:=5"))
    remote.outbox.append(store_op({"b": 2.0}))
    remote.outbox.append(eval_op("3→Cc", approximate=False))
    remote.outbox.append(eval_op("Define g(x)=x^2", approximate=False))
    assert remote.is_defined("a")
    assert remote.is_defined("b")
    assert remote.is_defined("cc")
    assert remote.is_defined("g")
    assert not remote.is_defined("d")
    graphs = Graphs(remote)
    graphs.submit(0, "a*x+b+cc", offer=True)
    assert graphs.slider_offer is None
    remote.outbox.append({"op": "new_problem"})
    assert not remote.is_defined("a")  # a new Problem starts with nothing


def test_a_slider_move_leaves_a_curves_half_typed_line_alone() -> None:
    """Review: a slider change compiled parametric, polar and relation graphs again through
    Enter, which reset each line's editor (a half-typed change lost, with no undo) and cleared
    the drawn parts. It compiles them again as entered and leaves the lines alone."""
    _, graphs = _graphs_page()
    graph_sliders.add(graphs, Slider("a"))
    graphs.open_kind(PARAMETRIC)
    index = graphs.active_index
    graphs.submit(index, "a*cos(t)", "sin(t)")
    entry = graphs.functions[index]
    editor = entry.parts[0].editor
    entry.parts[0].insert("+1")  # typed, not entered
    typed = editor.linear()
    assert typed != "a*cos(t)"
    graph_sliders.perform(graphs, "slider_value:a:3")
    assert entry.parts[0].editor.linear() == typed
    assert entry.parts[0].can_undo
    assert entry.expression == "a*cos(t)"  # the curve drawn is still the one entered
    traced = entry.traced[0]
    assert traced is not None
    assert traced(0.0) == 3.0


def test_in_the_browser_a_slider_move_keeps_the_curve_till_the_reply() -> None:
    """Review: the parts stay drawn until the engine's reply, as a function's does; a curve
    that neither uses the variable nor calls a function of the user's is left alone."""
    remote = RemoteSession(0)
    engine = EngineCore()
    graphs = Graphs(remote)
    graph_sliders.add(graphs, Slider("a"))
    graphs.open_kind(PARAMETRIC)
    index = graphs.active_index
    graphs.submit(index, "a*cos(t)", "sin(t)")
    graphs.open_kind(POLAR)
    graphs.submit(graphs.active_index, "cos(θ)")
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    entry = graphs.functions[index]
    before = list(entry.traced)
    assert all(part is not None for part in before)
    graph_sliders.perform(graphs, "slider_value:a:2")
    sent = remote.take()
    assert sent == [
        store_op({"a": 2.0}),
        graph_compile_op("x1", "a*cos(t)", "t"),
        graph_compile_op("y1", "sin(t)", "t"),
    ]
    assert entry.traced == before  # no flicker
    assert entry.error == ""
    remote.accept(sent, engine.apply(0, sent))
    graphs.update()
    traced = entry.traced[0]
    assert traced is not None
    assert traced(0.0) == 2.0


def test_slider_settings_take_a_value_typed_with_the_ee_key() -> None:
    """Review: `1ᴇ-1` passed the dialog's check but OK failed on it."""
    _, graphs = _graphs_page()
    wizard = graph_sliders.settings_wizard(graphs)
    values = {**wizard.defaults(), "value": "1ᴇ-1", "minimum": "−1", "step": "5ᴇ-2"}
    assert wizard.problems(values) == []
    assert wizard.steps is not None
    for binding in wizard.steps(values):
        graph_sliders.perform(graphs, binding.arg)
    slider = graph_sliders.find(graphs, "v1")
    assert slider is not None
    assert (slider.value, slider.minimum, slider.step) == (0.1, -1.0, 0.05)


def test_a_reopened_slider_does_not_undo_a_value_set_elsewhere() -> None:
    """Decision 0031 (review): the Problem's variable is the only copy. A slider moved to 2,
    then `a:=3` on the Calculator: reopened, a is still 3 and the slider shows it."""
    state, graphs = _graphs_page()
    graphs.submit(0, "a*x", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graph_sliders.perform(graphs, "slider_value:a:2")
    state.document.go(0, 0)
    _type(state, "a:=3")
    state.key_event("Enter")
    here = state.document.problems[0].session
    assert isinstance(here, Session)
    assert here.preview("a").text == "3"
    reopened = loads(dumps(state.document))
    session = reopened.problems[0].session
    assert isinstance(session, Session)
    assert session.preview("a").text == "3"
    page = graphs_of(reopened.problems[0].pages[1])
    assert page is not None
    assert page.sliders[0].value == 3.0
    compiled = page.functions[0].compiled
    assert compiled is not None
    assert compiled(1.0) == 3.0


def test_an_animation_tick_keeps_the_sliders_controls_so_a_long_press_can_stop_it() -> None:
    """Phone check: each tick (0.4 s) built the slider again, which ended a long press (about
    0.5 s) before it opened the slider's menu, so Stop animate was out of reach by touch."""
    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    graphs = Graphs(Session())
    graph_sliders.add(graphs, Slider("a", place=(0.5, 0.25)))
    view.refresh(graphs, 600, 400)
    first = [control for control in view._stack.controls if isinstance(control, ft.Container)]
    graph_sliders.perform(graphs, "slider_animate:a")
    graph_sliders.perform(graphs, "slider_tick")
    view.refresh(graphs, 600, 400)
    again = [control for control in view._stack.controls if isinstance(control, ft.Container)]
    slider = next(control for control in again if control in first and control.left == 300)
    box = cast("ft.Container", cast("ft.GestureDetector", slider.content).content)
    name, track, _ = cast("ft.Column", box.content).controls
    assert cast("ft.Text", cast("ft.GestureDetector", name).content).value == "a =0."
    assert cast("ft.Slider", track).value == 0.0
    graphs.sliders[0].minimum = -10.0  # a setting changed: built again
    view.refresh(graphs, 600, 400)
    assert slider not in view._stack.controls


def test_a_finger_held_on_a_sliders_box_opens_the_sliders_menu() -> None:
    """FR-GRAPH-005: a finger held on the thumb was taken by the plot's long press, which opened
    the Graphs menu and then crashed on the move (Pixel 6, 2026-12-17). The box takes it now."""
    actions: list[tuple[str, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graph_sliders.add(graphs, Slider("a", place=(0.5, 0.25)))
    view.refresh(graphs, 600, 400)
    held = next(
        control.content
        for control in view._stack.controls
        if isinstance(control, ft.Container) and isinstance(control.content, ft.GestureDetector)
    )
    assert held.on_long_press_start is not None
    menu = cast("Callable[[], None]", held.on_long_press_start)
    menu()
    assert actions[-1][0] == "context_menu"
    assert actions[-1][1].endswith("slider:a")


def test_an_offered_slider_stays_clear_of_the_entry_opener_on_a_short_plot() -> None:
    """FR-GRAPH-005: on a phone's short plot the » opener at the lower left drew over the
    offered slider's `-5.` (Pixel 6, 2026-12-17)."""
    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    graphs = Graphs(Session())
    graph_sliders.add(graphs, Slider("a"))  # the offered place, at the lower left
    graphs.entry_shown = False  # the line closed: the » opener shows
    view.refresh(graphs, 400, 290)
    placed = next(
        control
        for control in view._stack.controls
        if isinstance(control, ft.Container) and isinstance(control.content, ft.GestureDetector)
    )
    opener = next(
        control
        for control in view._stack.controls
        if isinstance(control, ft.Container) and control.tooltip == "Show the entry line (tab)"
    )
    box_bottom = cast("float", placed.top) + 12 * 1.35 + 10 * 1.35 + 6 + 2 + 48
    assert box_bottom <= cast("float", opener.top)
    view.refresh(graphs, 600, 800)  # a tall plot: where it was put
    placed = next(
        control
        for control in view._stack.controls
        if isinstance(control, ft.Container) and isinstance(control.content, ft.GestureDetector)
    )
    assert placed.top == graph_sliders.SPOTS["offer"][1] * view._plot_height


def test_a_slider_follows_an_exact_value_given_elsewhere() -> None:
    """PR 40's review: `a:=√(2)` moved the graph and not the slider."""
    state, graphs = _graphs_page()
    graphs.submit(0, "a*x", offer=True)
    graph_sliders.perform(graphs, "sliders_create:0:a")
    graphs.update()
    graphs.session.eval("a:=√(2)")
    graphs.update()
    slider = graphs.sliders[0]
    assert slider.value == round(2**0.5, 12)
    graphs.session.eval("a:=q")  # no number: left as it is
    graphs.update()
    assert slider.value == round(2**0.5, 12)
    state.document.go(0, 0)
    _type(state, "a:=ln(2)")
    state.key_event("Enter")
    page = graphs_of(loads(dumps(state.document)).problems[0].pages[1])
    assert page is not None
    page.update()
    assert page.sliders[0].value == round(math.log(2), 12)


def test_in_the_browser_the_engine_gives_the_sliders_number() -> None:
    remote, core = RemoteSession(0), EngineCore()
    graphs = Graphs(remote)

    def answered() -> None:
        graphs.update()
        sent = remote.take()
        remote.accept(sent, core.apply(0, sent))
        graphs.update()

    graph_sliders.add(graphs, Slider("a"))
    answered()
    remote.outbox.append(eval_op("a:=√(2)", approximate=False))
    answered()
    answered()
    assert graphs.sliders[0].value == round(2**0.5, 12)


def test_style_vertical_stands_the_track_up_and_is_kept() -> None:
    """FR-GRAPH-005: Slider settings' Style, its maximum at the top; the whole box stays on a
    short plot, and a document saved before there was a Style opens as it was."""
    state, graphs = _graphs_page()
    graph_sliders.add(graphs, Slider("a", place=(0.62, 0.8)))
    wizard = graph_sliders.settings_wizard(graphs, "a")
    names = [field.name for field in wizard.fields]
    assert names[names.index("step") + 1 : names.index("digits")] == ["style"]
    values = {field.name: field.default for field in wizard.fields} | {"style": "vertical"}
    assert wizard.steps is not None
    for binding in wizard.steps(values):
        state.run_action(binding.action, binding.arg)
    assert graphs.sliders[0].vertical
    page = graphs_of(loads(dumps(state.document)).current)
    assert page is not None
    assert page.sliders[0].vertical
    saved = graph_sliders.dump(page)
    del saved[0]["vertical"]
    _, other = _graphs_page()
    graph_sliders.load(other, saved)
    assert not other.sliders[0].vertical

    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    view.refresh(graphs, 400, 290)
    controls = view._sliders["a"]
    assert controls.track is not None
    turned = view._slider_track(graphs.sliders[0], controls.track, 1.0)[0]
    assert isinstance(turned, ft.Row)
    ends, box = turned.controls  # the ends to the left (emulator run 14, R14-CB2)
    assert isinstance(box, ft.RotatedBox)
    assert box.quarter_turns == 3
    assert isinstance(ends, ft.Column)
    texts = [cast("ft.Text", cast("ft.GestureDetector", end).content) for end in ends.controls]
    assert [text.value for text in texts] == ["5.", "-5."]
    length = view._slider_length(graphs.sliders[0], 1.0)
    height = 12 * 1.35 + 6 + 2 + length
    assert cast("float", controls.placed.top) + height <= view._plot_height


def test_a_locked_sliders_colours_are_pale() -> None:
    """FR-GRAPH-005 (emulator run 14, R14-BN5)."""
    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    graphs = Graphs(Session())
    graph_sliders.add(graphs, Slider("a", place=(0.5, 0.25)))
    view.refresh(graphs, 600, 400)
    usual = view._sliders["a"].label.color
    graphs.sliders[0].locked = True
    view.refresh(graphs, 600, 400)
    assert view._sliders["a"].label.color != usual


def test_a_minimized_vertical_slider_has_its_arrows_one_above_the_other() -> None:
    """FR-GRAPH-005 (emulator run 14, R14-CB3): up over down; a horizontal one's side by side."""
    done: list[tuple[str, str]] = []
    view = GraphsView(DARK, lambda action, arg: done.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    slider = Slider("a", place=(0.5, 0.25), minimized=True, vertical=True)
    graph_sliders.add(graphs, slider)
    view.refresh(graphs, 600, 400)
    head = view._slider_head(slider, ft.Container(), 1.0)
    assert isinstance(head, ft.Row)
    arrows = head.controls[0]
    assert isinstance(arrows, ft.Column)
    for turned in arrows.controls:
        assert isinstance(turned, ft.RotatedBox)
        assert turned.quarter_turns == 3
        button = cast("ft.GestureDetector", turned.content)
        cast("Any", button.on_tap)(None)
    assert done == [("graphs", "slider_step:a:1"), ("graphs", "slider_step:a:-1")]
    slider.vertical = False
    head = view._slider_head(slider, ft.Container(), 1.0)
    assert isinstance(head, ft.Row)
    assert len(head.controls) == 3


def _with_slider() -> tuple[AppState, Graphs, Slider]:
    state, graphs = _graphs_page()
    _type(state, "a*x^2")
    state.key_event("Enter")
    state.finish_form({"a": "1"})
    return state, graphs, graphs.sliders[0]


def test_the_arrow_keys_step_a_clicked_slider_until_esc() -> None:
    """FR-GRAPH-005 (Simon, 2026-12-26; run 12, R12-AE4): a clicked or dragged slider has the
    arrow keys, even with a curve selected before it, and stays in its range."""
    state, graphs, slider = _with_slider()
    graphs.selected.add(("curve", "0"))
    state.run_action("graphs", "slider_select:a:")
    for key, value in (("ArrowRight", 2.0), ("ArrowLeft", 1.0), ("ArrowUp", 2.0)):
        state.key_event(key)
        assert slider.value == value
    assert not graphs.selected
    state.key_event("ArrowDown")
    state.run_action("graphs", "slider_value:a:5")  # a drag to the end
    state.key_event("ArrowRight")
    assert slider.value == 5.0
    state.key_event("Escape")
    state.key_event("ArrowLeft")
    assert slider.value == 5.0
    assert graphs.session.eval("a").text in ("5", "5.")


def test_a_sliders_value_and_ends_are_typed_over() -> None:
    """FR-GRAPH-005 (Simon, 2026-12-26; run 12, R12-AE4: click the value, type 0, Enter)."""
    state, graphs, slider = _with_slider()
    state.run_action("graphs", "slider_select:a:value")
    _type(state, "0.25")
    assert graphs.slider_focus is not None
    assert graphs.slider_focus.shown == "0.25|"
    state.key_event("Tab")  # keeps it, and goes on to the minimum
    assert slider.value == 0.25  # off the steps, as typed
    _type(state, "-2")
    state.key_event("Tab")
    _type(state, "3")
    state.key_event("Enter")
    assert (slider.minimum, slider.maximum) == (-2.0, 3.0)
    state.key_event("ArrowRight")  # still selected: a step of a tenth of the new range
    assert slider.value in {0.5, 1.0}


def test_a_number_that_will_not_do_is_put_back_and_esc_drops_what_is_typed() -> None:
    state, graphs, slider = _with_slider()
    state.run_action("graphs", "slider_select:a:minimum")
    _type(state, "7")
    state.key_event("Enter")  # past the maximum
    assert slider.minimum == -5.0
    assert graphs.slider_focus is not None
    assert (graphs.slider_focus.part, graphs.slider_focus.text) == ("minimum", "-5")
    _type(state, "2")
    state.key_event("Escape")
    assert slider.minimum == -5.0
    assert graphs.slider_focus.part == ""
    state.run_action("graphs", "slider_select:a:value")
    _type(state, "8")
    state.key_event("Enter")  # outside the range: kept, with Slider settings' warning
    assert (slider.value, slider.maximum) == (8.0, 5.0)
    assert state.form is not None
    assert state.form.title == "Warning"


def test_a_click_elsewhere_keeps_what_was_typed_and_lets_the_slider_go() -> None:
    state, graphs, slider = _with_slider()
    state.run_action("graphs", "slider_select:a:value")
    _type(state, "3")
    state.run_action("graphs", "select:mouse,5,5")
    assert slider.value == 3.0
    assert graphs.slider_focus is None


def test_a_right_click_anywhere_on_a_slider_is_cassims() -> None:
    """FR-GRAPH-005 (Simon, 2026-12-26): the browser's menu opened over CASSim's, as the page
    leaves a right click to CASSim only under the cursors that `tools/publish.py` lists."""
    view = GraphsView(DARK, lambda action, arg: None, lambda: 1.0)
    graphs = Graphs(Session())
    for minimized in (False, True):
        graphs.sliders.clear()
        graph_sliders.add(graphs, Slider("a", place=(0.5, 0.25), minimized=minimized))
        view.refresh(graphs, 600, 400)
        placed = view._sliders["a"].placed
        found: list[ft.MouseCursor | None] = []

        def walk(control: object, found: list[ft.MouseCursor | None] = found) -> None:
            if isinstance(control, ft.GestureDetector | ft.Slider):
                found.append(control.mouse_cursor)
            for child in getattr(control, "controls", None) or [getattr(control, "content", None)]:
                if child is not None:
                    walk(child)

        walk(placed)
        allowed = {ft.MouseCursor.CONTEXT_MENU, ft.MouseCursor.MOVE, ft.MouseCursor.GRAB}
        assert len(found) >= 4
        assert set(found) <= allowed
