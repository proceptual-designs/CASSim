# Requirements traced here: FR-DEV-009, FR-DEV-004, FR-DEV-003, FR-TUT-004, FR-TUT-005
"""The ClassPad's dialogs on the device's screen in Handheld and Tablet views (decision 0047, as
the Nspire's; Simon 2026-12-05, check CCP2: "the view window wouldn't close when I pressed OK -
and covered up some of the tutorial"). They are typed into by the device's keys, with no browser
text field (so no phone keyboard), judged by a lesson's gate with its hint in the dialog itself,
and filled by Show me. Computer view keeps Flet's."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_2d import key
from tests.devices.classpad.test_classpad_lessons import do, opened, run_of
from tests.devices.classpad.test_classpad_main import started

from cassim.app import sizes
from cassim.device import lessons as L
from cassim.device.keys import Binding
from cassim.device.lessons import Fill, Tap
from cassim.device.screen_form import ScreenForm
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import lessons as C
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.devices.classpad.ui.tutorials import find_key
from cassim.graph.sampling import Window

DIALOG_LESSONS = [
    lesson
    for lesson in C.LESSONS
    if any(isinstance(act, Fill) for step in lesson.steps for act in step.do)
]
_KEY_FOR = {"-": "(−)"}  # a typed character, as the device's key that types it


def form_of(app: ClassPadApp) -> ScreenForm:
    page: Any = app.page
    assert not page.dialogs  # not Flet's dialog
    form = app.screen_form
    assert form is not None
    return form


def press(app: ClassPadApp, *labels: str) -> None:
    """Press the device's keys by label (the keypad's, the hard keys', the icon panel's)."""
    page: Any = app.page
    for label in labels:
        found = find_key(app, label)
        if found is None and label.isalpha():  # a file's name: the abc keyboard's tab first
            app.show_keyboard("abc")
            found = find_key(app, label)
        assert found is not None, label
        app.press(found)
        page.run_tasks()


def type_in(app: ClassPadApp, field: str, text: str) -> None:
    """Tap a box on the screen, then type `text` with the device's keys, as a student would:
    a tap on the box that has the focus puts the cursor at its end, so Clear empties it."""
    form = form_of(app)
    index = next(n for n, box in enumerate(form.fields) if box.name == field)
    app.form_key(Binding("form", f"tap:{index}"))
    if not form.selected:
        press(app, "Clear")
    press(app, *(_KEY_FOR.get(char, char) for char in text))
    assert form.value(field) == text.replace("-", "−")


def device(view: str = sizes.TABLET) -> ClassPadApp:
    app = started(line=False)
    app.set_view(view, chosen=True)
    return app


def walk(control: object) -> list[object]:
    found = [control]
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(walk(item))
    return found


# ---- in a lesson (Handheld view) ---------------------------------------------------------------


@pytest.mark.parametrize("lesson", DIALOG_LESSONS, ids=lambda lesson: lesson.id)
def test_every_dialog_lesson_runs_with_its_dialog_on_the_screen(lesson: L.Lesson) -> None:
    """Each dialog step's boxes are typed with the device's keys on the screen, and OK is a tap
    on the dialog's OK; the gate judges as before and the lesson ends with what it says."""
    app = opened(lesson)
    run = run_of(app)
    for number, step in enumerate(lesson.steps):
        assert run.session.step == number, step.say
        for act in step.do:
            form = app.screen_form
            if isinstance(act, Fill) and form is not None and _typed(form, act.field, act.text):
                type_in(app, act.field, act.text)
            elif act == Tap("OK") and form is not None:
                assert app.tutorials.form_glow() == "OK"  # OK glows on the screen's dialog
                app.form_key(Binding("form", "press:OK"))
                assert app.screen_form is None, step.say
                page: Any = app.page
                page.run_tasks()  # what OK started (Fill Sequence's values)
                app.refresh()
            else:  # a choice box, another application's box, a wizard's Next >>
                do(app, act)
    assert run.session.finished


def _typed(form: ScreenForm, field: str, text: str) -> bool:
    """Whether the dialog's box `field` is typed in (not a choice or a toggle) with keys `press`
    finds (a capital, as in a cell name `B1`, needs the abc keyboard's caps)."""
    box = next(box for box in form.fields if box.name == field)
    return not box.choices and not box.toggle and not any(c.isupper() for c in text)


def test_ok_that_the_lesson_refuses_says_why_in_the_dialog() -> None:
    """CCP2's cause: the lesson keeps View Window open until each box holds the step's value,
    and said why only in the Tutorials panel, which the dialog covered, so OK seemed to do
    nothing. The dialog now says it, under its boxes; the right values then close it."""
    app = opened(C.GRAPH_AND_WINDOW)
    run = run_of(app)
    for act in (*L.route(C.GRAPH_AND_WINDOW, 4), Tap("View Window")):
        do(app, act)
    form = form_of(app)
    assert app.tutorials.form_glow() == "xmin"  # the box to fill has the lesson's ring
    type_in(app, "xmin", "-4")  # a wrong value
    app.form_key(Binding("form", "press:OK"))
    assert app.screen_form is form
    assert form.problems == run.session.hint == "Put -5 in xmin."
    type_in(app, "xmin", "-5")
    type_in(app, "xmax", "5")
    type_in(app, "ymin", "-5.0")  # the same number written another way will do
    type_in(app, "ymax", "10")
    assert run.session.step == 5
    key(app, "Enter")  # a computer's Enter is OK
    assert app.screen_form is None
    assert run.session.finished
    assert app.graph.window == Window(-5, 5, -5, 10)


def test_cancel_and_esc_go_back_to_the_step_that_opened_the_dialog() -> None:
    app = opened(C.GRAPH_AND_WINDOW)
    run = run_of(app)
    for act in (*L.route(C.GRAPH_AND_WINDOW, 4), Tap("View Window")):
        do(app, act)
    type_in(app, "xmin", "-5")
    type_in(app, "xmax", "5")
    assert run.session.step == 5
    press(app, "Esc")  # the icon panel's Esc is Cancel
    assert app.screen_form is None
    assert (run.session.step, run.session.done_acts) == (4, 0)
    assert app.glow == "View Window"


def test_the_lesson_steps_aside_for_the_dialog_over_a_phones_device() -> None:
    app = opened(C.GRAPH_AND_WINDOW)
    page: Any = app.page
    page.width, page.height = 412, 860
    app.relayout()
    frame = app.tutorials.frame
    assert not frame.beside
    frame.reveal(True)
    for act in (*L.route(C.GRAPH_AND_WINDOW, 4), Tap("View Window")):
        do(app, act)
    assert not frame.revealed  # out of the way of the dialog
    app.form_key(Binding("form", "press:Cancel"))
    assert not frame.revealed  # in a lesson it stays away until the tab is tapped (2026-12-16)
    frame.reveal(True)
    assert frame.revealed


# ---- outside lessons -----------------------------------------------------------------------


@pytest.mark.parametrize("view", [sizes.TABLET, sizes.HANDHELD])
def test_view_window_opens_on_the_screen_and_the_devices_keys_fill_it(view: str) -> None:
    """The device's keys type in the focused box (its text selected, so typing replaces it),
    EXE goes on to the next box as on the device (check 2, FU3a), and OK draws the window."""
    app = device(view)
    app.show_app("graph")
    app.tap_tool("View Window")
    form = form_of(app)
    assert app.form_layer.visible
    assert form.buttons == ("OK", "Cancel", "Default")  # the device's order (check 2, I0)
    assert form.box is not None
    assert (form.box.name, form.selected) == ("xmin", True)
    press(app, "(−)", "3", "EXE")  # xmin, then on to max
    assert form.value("xmin") == "−3"
    assert form.box.name == "xmax"
    press(app, "3")
    app.form_key(Binding("form", "press:OK"))
    assert app.screen_form is None
    assert not app.form_layer.visible
    assert app.graph.window == Window(-3, 3, -4.6, 4.6)


def test_a_box_that_will_not_do_keeps_the_dialog_open_and_says_so() -> None:
    app = device()
    app.open_table_input()
    form = form_of(app)
    app.form_key(Binding("form", "tap:2"))  # Step: its text selected
    press(app, "Clear")
    app.form_key(Binding("form", "press:OK"))
    assert app.screen_form is form
    assert form.problems == "Step is empty"
    press(app, "Esc")
    assert app.screen_form is None


def test_default_puts_the_factory_window_back() -> None:
    app = device()
    app.set_window(Window(-1, 1, -1, 1))
    form = app.open_view_window()
    assert isinstance(form, ScreenForm)
    assert form.value("xmin") == "-1"
    app.form_key(Binding("form", "press:Default"))
    assert (form.value("xmin"), form.value("ymax")) == ("-7.7", "4.6")
    app.form_key(Binding("form", "press:OK"))
    assert app.graph.window == Window(-7.7, 7.7, -4.6, 4.6)


def test_a_computers_keyboard_types_in_the_dialog_and_tab_goes_round_it() -> None:
    app = device()
    app.open_zoom_factor()
    form = form_of(app)
    key(app, "5", "Tab", "4")
    assert (form.value("xFactor"), form.value("yFactor")) == ("5", "4")
    key(app, "shift+Tab")
    assert form.box is not None
    assert form.box.name == "xFactor"
    key(app, "Enter")
    assert app.screen_form is None
    assert app.zoom_factors == (5, 4)
    assert app.area.pairs == []  # nothing went to the entry line


def test_enter_value_opened_by_a_number_goes_on_typing_after_it() -> None:
    """On the graph a number key opens Enter Value with the number in its box (check 2, I5)."""
    app = device()
    app.show_app("graph")
    app.enter_value(("x-value:",), lambda _: None, typed="2")
    form = form_of(app)
    press(app, "5")
    assert form.value("x-value:") == "25"


def test_an_interactive_dialog_on_the_screen_runs_its_command() -> None:
    app = device()
    app.interact("solve")
    form = form_of(app)
    assert form.title == "solve"
    type_in(app, "expression", "x")
    press(app, "^", "2", "=", "4")
    app.form_key(Binding("form", "press:OK"))
    page: Any = app.page
    page.run_tasks()
    assert app.screen_form is None
    assert app.area.pairs[-1].text == "{x=-2,x=2}"


def test_style_settings_and_graph_format_choose_on_the_screen() -> None:
    app = device()
    app.show_app("graph")
    app.open_style("y1")
    form = form_of(app)
    app.form_key(Binding("form", "tap:1"))  # Line Color's list
    assert form.listing
    app.form_key(Binding("form", "pick:Red"))
    app.form_key(Binding("form", "press:OK"))
    assert app.graph.colour_name("y1") == "Red"
    app.open_graph_format()
    form = form_of(app)
    app.form_key(Binding("form", "tap:3"))  # Labels' box, after Axes, Grid, Inequality Plot
    app.form_key(Binding("form", "press:OK"))
    assert not app.graph_format.labels
    assert (app.graph_format.axes, app.graph_format.grid) == ("number", "line")
    assert app.graph_format.inequality == "union"


def test_the_dialog_on_the_screen_has_no_text_field_so_no_phone_keyboard_opens() -> None:
    app = device()
    app.open_table_input()
    drawn = walk(app.form_layer)
    assert not [c for c in drawn if isinstance(c, ft.TextField)]
    assert any(isinstance(c, ft.Text) and c.value == "Table Input" for c in drawn)


def test_computer_view_keeps_flets_dialog() -> None:
    app = started()
    dialog = app.open_view_window()
    assert isinstance(dialog, ft.AlertDialog)
    assert app.screen_form is None


def test_a_dialog_on_the_screen_moves_to_computer_view_with_what_was_typed() -> None:
    app = device()
    app.open_table_input()
    type_in(app, "End", "9")
    app.set_view(sizes.COMPUTER, chosen=True)
    page: Any = app.page
    assert app.screen_form is None
    content: Any = page.dialogs[-1].content
    assert [f.value for f in content.controls[0].controls] == ["1", "9", "1"]


def test_keyboard_still_shows_and_hides_the_soft_keyboard() -> None:
    app = device(sizes.HANDHELD)
    app.open_table_input()
    shown = app.form_layer.height
    press(app, "Keyboard")
    assert app.keyboard_panel.visible is False
    assert (app.form_layer.height or 0) > (shown or 0)  # the dialog has the keyboard's room
    assert app.screen_form is not None


def test_keyboard_moves_the_soft_keyboard_off_a_dialog_in_tablet_view() -> None:
    """SDD-15 section 8.8: by the keys, the dialog has the screen's whole height."""
    app = device()
    app.open_table_input()
    shown = app.form_layer.height
    press(app, "Keyboard")
    assert app.keyboard_state() == "above the keys"
    assert (app.form_layer.height or 0) > (shown or 0)
    press(app, "Keyboard")
    assert app.keyboard_panel.visible is False
    assert app.screen_form is not None


def test_a_key_event_is_a_named_key() -> None:
    """The computer's numeric keypad types its digit in a box."""
    app = device()
    app.open_table_input()
    form = form_of(app)
    event = SimpleNamespace(key="Numpad 7", shift=False, ctrl=False, alt=False, meta=False)
    app.on_key(event)  # ty: ignore[invalid-argument-type]
    assert form.value("Start") == "7"


def test_shift_still_gives_a_keys_second_function_in_a_box() -> None:
    app = device()
    app.open_table_input()
    form = form_of(app)
    app.press(kb.Key("Shift", action=kb.SHIFT))
    press(app, ".")  # Shift . is i
    assert form.value("Start") == "ⅈ"
