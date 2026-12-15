# Requirements traced here: FR-DEV-009, FR-DEV-004, FR-DEV-003, FR-DOC-002, FR-FX-TUT-004
# Requirements traced here: FR-FX-TUT-005
"""The Nspire's dialogs on the handheld's screen in Handheld and Tablet views (decision 0047, Simon
2026-12-05): typed into by the device's keys, with no browser text field (so no phone keyboard),
judged by a lesson's gate, filled by Show me and replayed by Back. Computer view keeps Flet's."""

from __future__ import annotations

import asyncio

import flet as ft
import pytest
from tests.devices.nspire.test_nspire_tutorials import found, texts
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.device import lessons as L
from cassim.device.keys import Binding
from cassim.device.lessons import Fill, Mode, Tap
from cassim.devices.nspire import lessons as N
from cassim.devices.nspire.pages.graph_tools import window_wizard
from cassim.devices.nspire.ui import tutorials
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.state import Mode as View

DIALOG_LESSONS = [
    lesson
    for lesson in N.LESSONS
    if any(isinstance(act, (Fill, Tap)) for step in lesson.steps for act in step.do)
]


def opened(lesson: L.Lesson, view: View = View.HANDHELD) -> tuple[AppState, N.LessonRun]:
    state = AppState(mode=view)
    state.replace_document(N.start_document(state, lesson.start))
    run = N.LessonRun(state, lesson, Mode.GUIDE)
    state.gate = run
    return state, run


def fill_by_keys(state: AppState, act: Fill) -> None:
    """Do a `Fill` as a student would on the handheld: tap the box, then the keys (or the
    choice from its list)."""
    form = state.screen_form
    assert form is not None
    assert state.form is not None
    field = state.form.field(act.field)
    index = form.fields.index(field)
    state.run(Binding("form", f"tap:{index}"))
    if field.choices:
        value = next(
            choice
            for choice, label in field.choices
            if act.text.casefold() in (choice.casefold(), label.casefold())
        )
        state.run(Binding("form", f"pick:{value}"))
        return
    state.run(Binding("clear"))
    for char in act.text:
        state.run(Binding("insert", char))
    assert form.value(field.name) == act.text


@pytest.mark.parametrize("view", [View.HANDHELD, View.TABLET])
@pytest.mark.parametrize("lesson", DIALOG_LESSONS, ids=lambda lesson: lesson.id)
def test_every_dialog_lesson_runs_with_its_dialog_on_the_screen(
    lesson: L.Lesson, view: View
) -> None:
    """Each dialog step's boxes are typed into on the screen and OK is [enter]; the gate judges
    OK as before, and the lesson ends with what it says."""
    state, run = opened(lesson, view)
    for number, step in enumerate(lesson.steps):
        assert run.session.step == number, step.say
        for act in step.do:
            if isinstance(act, Fill):
                assert state.screen_form is not None, step.say
                assert state.form is not None
                assert state.screen_form.title == state.form.title
                fill_by_keys(state, act)
            elif isinstance(act, Tap) and act.target not in N.SLIDER_TAPS:
                form = state.screen_form
                assert form is not None, step.say
                state.run(Binding("enter"))  # OK, or in a box just typed in, a selection
                if state.screen_form is form and not form.problems:
                    state.run(Binding("enter"))  # then OK (R10-B2)
                # closed, or the next dialog open (One-variable statistics' two)
                assert state.screen_form is not form, form.problems
            else:
                run.perform(act)
        if isinstance(step.done, L.Result):
            assert run.same_value(run.result() or "", step.expect), step.say
    assert run.session.finished


def test_a_box_that_will_not_do_keeps_the_dialog_open_and_says_which() -> None:
    state, run = opened(N.DISTRIBUTIONS)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    form = state.screen_form
    assert form is not None
    for char in "-1":
        state.press_keypad("neg" if char == "-" else char)  # the keypad's own keys
    assert form.value("lower") == "-1"
    assert run.session.target() == L.Target(Fill("Upper Bound", "1"))  # the next box
    state.press_keypad("enter")  # the box being edited: its text is selected (R10-B2)
    assert form.selected
    assert form.box is not None
    assert form.box.name == "lower"
    assert not form.alert
    state.press_keypad("enter")  # now OK
    assert state.screen_form is form  # still open, with a second dialog over it (R9-I6)
    assert form.alert[0] == "Input error"
    assert "Upper Bound" in form.alert[-1]
    state.press_keypad("enter")  # its OK: back to the empty box
    assert not form.alert
    assert form.box is not None
    assert form.box.name == "upper"
    state.press_keypad("1")
    state.press_keypad("enter")
    assert state.screen_form is form  # selected only
    state.press_keypad("enter")
    assert state.screen_form is None
    assert run.session.step == 2


def test_esc_closes_the_dialog_and_the_lesson_goes_back_to_the_menu_step() -> None:
    state, run = opened(N.DISTRIBUTIONS)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    state.run(Binding("insert", "5"))
    assert run.session.step == 1
    state.press_keypad("esc")
    assert state.screen_form is None
    assert state.form is None
    assert run.session.step == 0
    assert run.session.done_acts == 0


def test_document_settings_open_on_the_screen_and_apply_with_enter() -> None:
    state = AppState(mode=View.HANDHELD)
    state.run(Binding("dialog", "document_settings"))
    form = state.screen_form
    assert form is not None
    assert [box.label for box in form.fields][:3] == [
        "Angle",
        "Calculation mode",
        "Real or complex",
    ]
    assert form.box is not None
    assert form.box.name == "angle"  # no text box: the first choice has the focus
    before = state.document.settings.angle
    state.run(Binding("right"))  # ▶ opens the list; ▼ shows the next in the box (R9-I7)
    state.run(Binding("down"))
    assert form.value("angle") != before
    state.run(Binding("enter"))  # keeps it and closes the list
    assert state.screen_form is form
    state.run(Binding("enter"))
    assert state.screen_form is None
    assert state.document.settings.angle == form.value("angle")


def test_cancel_changes_nothing() -> None:
    state = AppState(mode=View.HANDHELD)
    before = state.document.settings
    state.run(Binding("dialog", "document_settings"))
    state.run(Binding("down"))
    state.run(Binding("form", "press:Cancel"))
    assert state.screen_form is None
    assert state.document.settings == before


def test_computer_view_keeps_flets_dialog() -> None:
    app, page = handheld_app(1200, 800)
    dialogs: list[ft.AlertDialog] = []
    page.show_dialog = dialogs.append
    page.pop_dialog = dialogs.pop
    app.set_mode(View.COMPUTER)
    run = N.LessonRun(app.state, N.DISTRIBUTIONS, Mode.TEST)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    assert app.state.screen_form is None
    assert len(dialogs) == 1
    assert isinstance(dialogs[0], ft.AlertDialog)


def test_a_dialog_on_the_screen_moves_to_computer_view_with_what_was_typed() -> None:
    app, page = handheld_app(1200, 800)
    dialogs: list[ft.AlertDialog] = []
    page.show_dialog = dialogs.append
    page.pop_dialog = dialogs.pop
    run = N.LessonRun(app.state, N.DISTRIBUTIONS, Mode.TEST)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    app.state.run(Binding("insert", "7"))
    app.refresh()
    assert app.view.form_layer.visible
    app.set_mode(View.COMPUTER)
    assert app.state.screen_form is None
    assert len(dialogs) == 1
    boxes = found(dialogs[0].content, ft.TextField)
    assert boxes[0].value == "7"


def test_the_screen_dialog_has_no_text_field_so_no_phone_keyboard_opens() -> None:
    """On a phone (412 × 860) the dialog fits the screen and no box is a browser text field;
    the keyboard button turns one into a text field only when it is pressed."""
    app, _ = handheld_app(412, 860)
    app.view.touch_screen = True
    run = N.LessonRun(app.state, N.DISTRIBUTIONS, Mode.TEST)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    app.refresh()
    layer = app.view.form_layer
    assert found(layer, ft.TextField) == []
    assert "Lower Bound" in texts(layer)
    dialog = next(c for c in found(layer, ft.Container) if c.width is not None and c.height)
    width, height = app.body_size()
    assert dialog.width <= width
    assert dialog.height <= height
    app.act("form", "keyboard")
    assert len(found(app.view.form_layer, ft.TextField)) == 1


def test_show_me_plays_a_dialog_step_to_its_end() -> None:
    """The bug of 2026-12-05: Show me stopped after the first box of Normal Cdf. A `Fill` did
    not count as done, so the playback put the same value in the same box for ever."""
    app, page = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(N.DISTRIBUTIONS.id)
    app.tutorials.set_mode(Mode.SHOW)
    saved = tutorials.STEP_SECONDS
    tutorials.STEP_SECONDS = 0.0
    try:
        app.tutorials.start()
        page.tasks.clear()  # the playback started by Start: run here instead, with a limit
        run = app.tutorials.run
        assert run is not None
        asyncio.run(asyncio.wait_for(app.tutorials._play(app.tutorials.playing), timeout=20))
    finally:
        tutorials.STEP_SECONDS = saved
    assert run.session.finished
    assert run.result() == "0.23347444"
    assert app.state.screen_form is None


def test_back_from_part_way_through_a_dialog_goes_back_to_the_step_that_opened_it() -> None:
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(N.DISTRIBUTIONS.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for act in N.DISTRIBUTIONS.steps[0].do:
        run.perform(act)
    run.perform(N.DISTRIBUTIONS.steps[1].do[0])  # one box filled
    assert run.session.done_acts == 1
    app.tutorials.back()
    run = app.tutorials.run
    assert run is not None
    assert run.session.step == 0
    assert app.state.screen_form is None


def test_back_replays_an_earlier_dialog_on_the_screen() -> None:
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(N.DISTRIBUTIONS.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for step in N.DISTRIBUTIONS.steps[:3]:  # Normal Cdf, then Binomial Pdf opened
        for act in step.do:
            run.perform(act)
    assert run.session.step == 3
    app.tutorials.back()  # to the Binomial Pdf menu step: the Normal Cdf dialog is replayed
    run = app.tutorials.run
    assert run is not None
    assert run.session.step == 2
    assert app.state.screen_form is None
    calculator = app.state.document.current.model
    assert calculator.history[-1].result.text == "0.68268949"
    for act in N.DISTRIBUTIONS.steps[2].do:
        run.perform(act)
    assert app.state.screen_form is not None
    assert app.state.screen_form.title == "Binomial Pdf"


@pytest.mark.parametrize("view", [View.COMPUTER, View.HANDHELD])
def test_a_fill_by_show_me_moves_the_route_on_to_the_next_box(view: View) -> None:
    """The cause of the bug above, in both kinds of dialog: Show me asks the session for its
    next act, and that must move past a box once it is filled."""
    _, run = opened(N.DISTRIBUTIONS, view)
    for act in N.DISTRIBUTIONS.steps[0].do:
        run.perform(act)
    first, second, ok = N.DISTRIBUTIONS.steps[1].do
    assert run.session.next_act == first
    run.perform(first)
    assert run.session.next_act == second
    run.perform(second)
    assert run.session.next_act == ok
    run.perform(ok)
    assert run.session.step == 2


def test_normal_cdf_boxes_list_the_variables_and_window_settings_bounds_have_no_arrow() -> None:
    """Emulator run 10, R10-B3: every Normal Cdf box has a ▸ with the Problem's variables;
    Window Settings' bounds have none, and its scales' ▸ offers Auto and 1."""
    state, run = opened(N.DISTRIBUTIONS)
    run.perform(L.Key("menu"))
    run.perform(L.Menu(("Probability", "Distributions", "Normal Cdf…")))
    form = state.screen_form
    assert form is not None
    assert form.variables is not None
    assert all(form.has_list(box) for box in form.fields)
    state.screen_form = None
    window = AppState(mode=View.HANDHELD)
    window.run_action("add_page", "graphs")
    assert window.graphs is not None
    window.present(window_wizard(window.graphs))
    form = window.screen_form
    assert form is not None
    assert form.variables is None
    assert [box.name for box in form.fields if form.has_list(box)] == ["xscale", "yscale"]
