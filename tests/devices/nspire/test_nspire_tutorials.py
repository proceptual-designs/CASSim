# Requirements traced here: FR-FX-TUT-003, FR-FX-TUT-005, FR-FX-TUT-006
"""Tutorials in the Nspire app (SDD-17 sections 3, 6 and 7): the panel, the lesson's own document
and the student's put aside."""

from __future__ import annotations

import flet as ft
import flet.canvas as cv
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.device.editor_ast import result_row
from cassim.device.keys import keypad_units
from cassim.device.lessons import Mode as LessonMode
from cassim.device.templates import Kind
from cassim.devices.nspire import keymap, lessons
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.ui import tutorials
from cassim.devices.nspire.ui.layout import MARGIN, PHYSICAL_RATIO, STATUS_H, handheld_width
from cassim.devices.nspire.ui.state import Mode


def texts(control: object) -> list[str]:
    found = []
    if isinstance(control, ft.Text):  # words with keycaps are spans, read as their words
        value = control.value or control.semantics_label
        found.extend([value] if value else [])
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(texts(item))
    return found


UNITS = keypad_units(keymap.KEYPAD)


def found(control: object, kind: type) -> list:
    """Every control of `kind` in the tree under `control`."""
    hits = [control] if isinstance(control, kind) else []
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            hits.extend(found(item, kind))
    return hits


def typed(app: object, text: str) -> None:
    app.state.run_action("insert_linear", text)  # ty: ignore[unresolved-attribute]


def test_tutorials_goes_to_handheld_view_and_back_to_the_view_before() -> None:
    """Section 3.2 and section 14 item 2: with Tutorials on only Handheld view is available."""
    app, _ = handheld_app(1200, 800)
    app.set_mode(Mode.COMPUTER)
    app.show_dialog("panel:tutorials")
    assert app.tutorials.on
    assert app.state.mode is Mode.HANDHELD
    assert app.tutorials.box.visible
    assert app.tutorials.beside  # a wide window: the lesson is beside the handheld
    assert "Tutorials" in texts(app.tutorials.box)
    app.show_dialog("view:tablet")
    assert app.state.mode is Mode.HANDHELD  # greyed: it does nothing
    app.show_dialog("panel:tutorials")
    assert not app.tutorials.on
    assert app.state.mode is Mode.COMPUTER


def test_the_handheld_gives_room_to_the_panel_and_a_narrow_window_puts_it_beneath() -> None:
    app, _ = handheld_app(1200, 800)
    app.set_mode(Mode.HANDHELD)
    assert app.plan is not None
    alone = app.plan.scale
    app.show_dialog("panel:tutorials")
    assert app.plan is not None
    assert app.plan.scale <= alone
    row = app.frame.controls[1]
    assert isinstance(row, ft.Row)
    assert row.controls[1] is app.tutorials.box
    narrow, _ = handheld_app(600, 900)
    narrow.show_dialog("panel:tutorials")
    assert not narrow.tutorials.beside
    assert isinstance(narrow.frame.controls[1], ft.Column)


@pytest.mark.parametrize(("width", "height"), [(1366, 768), (1920, 1080)])
def test_the_lesson_is_the_handhelds_neighbour_and_keeps_its_size(width: int, height: int) -> None:
    """Simon, 2026-12-05: the lesson sits right beside the handheld, not across the window, and
    is one size whatever the step says, so its buttons do not jump (SDD-17 section 3)."""
    app, _ = handheld_app(width, height)
    app.show_dialog("panel:tutorials")
    row = app.frame.controls[1]
    assert isinstance(row, ft.Row)
    assert row.alignment == ft.MainAxisAlignment.CENTER  # the two centred together
    assert app.plan is not None
    assert app.layout.width == pytest.approx(handheld_width(app.plan, *UNITS) + 2)
    assert not app.layout.expand  # the handheld's own width: no gap before the lesson
    assert app.plan.pad_scale == pytest.approx(app.plan.scale * PHYSICAL_RATIO)
    box = app.tutorials.box
    size = (box.width, box.height)
    assert size == (tutorials.panel.WIDTH, height - 2 * MARGIN - STATUS_H)  # the column's height
    app.tutorials.start()
    typed(app, "1/3+1/6")
    app.refresh()
    assert (box.width, box.height) == size


def test_the_lesson_box_is_resized_by_its_grip() -> None:
    """As the Scientific app's Tutorials box: a drag of the corner grip, kept within the room;
    the handheld fits what is left when the grip is let go."""
    app, _ = handheld_app(800, 900)  # narrow enough that the handheld's width counts
    app.show_dialog("panel:tutorials")
    frame = app.tutorials.frame
    assert app.plan is not None
    before = app.plan.scale
    tall = frame.height
    frame.resize_by(40, -120)
    assert (frame.box.width, frame.box.height) == (tutorials.panel.WIDTH + 40, tall - 120)
    frame.on_resized()  # the grip let go
    assert app.plan.scale < before  # a wider lesson leaves the handheld less room
    frame.resize_by(5000, 5000)
    assert frame.width <= tutorials.panel.MAX_WIDTH
    assert frame.height == tall  # no taller than the column
    narrow, _ = handheld_app(600, 900)
    narrow.show_dialog("panel:tutorials")
    below = narrow.tutorials.frame
    assert (below.box.width, below.box.height) == (600 - 2 * MARGIN, tutorials.panel.BELOW_HEIGHT)
    below.resize_by(0, 60)
    assert below.box.height == tutorials.panel.BELOW_HEIGHT + 60


def test_an_expected_result_is_drawn_as_the_history_draws_it() -> None:
    """Simon, 2026-12-05: the expected 1/2 is a stacked fraction, as on the screen above it."""
    app, _ = handheld_app(1366, 768)
    drawn = app.tutorials.expected("1/2")
    assert isinstance(drawn, cv.Canvas)
    assert drawn.height is not None
    line = app.tutorials.expected("12")
    assert isinstance(line, cv.Canvas)
    assert line.height is not None
    assert drawn.height > line.height  # taller than a line: stacked
    assert [node.kind for node in result_row("1/2") or ()] == [Kind.FRACTION]  # ty: ignore[unresolved-attribute]
    assert app.tutorials.expected("Done") is None  # a message stays as text


def test_a_lesson_starts_with_its_keys_as_keycaps() -> None:
    app, _ = handheld_app(1366, 768)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick("first-calculation")
    app.tutorials.start()
    typed(app, "1/3+1/6")
    app.refresh()
    caps = [
        span.text.strip(chr(0xA0))
        for text in found(app.tutorials.box, ft.Text)
        for span in text.spans or []
        if span.style is not None and span.style.bgcolor
    ]
    assert caps == ["enter"]  # "Press [enter]."


def test_a_lesson_runs_in_its_own_document_and_the_students_comes_back() -> None:
    """Section 7: the student's document is put aside, never saved over, and restored."""
    app, _ = handheld_app(1200, 800)
    typed(app, "7*6")
    app.state.run_action("enter")
    mine = app.state.document
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.start()
    assert app.state.document is not mine
    calculator = calculator_of(app.state.document.current)
    assert calculator is not None
    assert calculator.history == []
    assert app.state.gate is app.tutorials.run
    saved = app.saved
    typed(app, "1/3+1/6")
    app.refresh()
    assert app.saved == saved  # the lesson's document is not autosaved
    assert "Step 2 of 4" in texts(app.tutorials.box)
    app.state.run_action("enter")
    app.refresh()
    assert "Step 3 of 4" in texts(app.tutorials.box)
    app.tutorials.stop()
    assert app.state.document is mine
    assert app.state.gate is None
    assert "Start lesson" in texts(app.tutorials.box)


def test_another_key_is_refused_with_a_hint_in_the_panel_and_the_key_glows() -> None:
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.SOLVE_FROM_THE_MENU.id)
    app.tutorials.start()
    assert app.tutorials.glowing() == "menu"
    app.state.run_action("enter")
    app.refresh()
    assert "Press menu." in texts(app.tutorials.box)
    app.press("menu")
    assert app.state.menu is not None
    assert "3 Algebra  1 Solve" in texts(app.tutorials.box)


def test_finishing_a_lesson_is_remembered_and_back_replays_to_the_step() -> None:
    """FR-FX-TUT-006: progress goes to the app's own storage."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.LAST_ANSWER.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for act in lessons.LAST_ANSWER.steps[0].do + lessons.LAST_ANSWER.steps[1].do:
        run.perform(act)
    app.refresh()
    assert run.session.step == 2
    app.tutorials.back()  # at the step's start: to the one before, with step 1 replayed
    again = app.tutorials.run
    assert again is not None
    assert again.session.step == 1
    assert again.entry() == "12*15"
    for step in lessons.LAST_ANSWER.steps[1:]:
        for act in step.do:
            again.perform(act)
    app.refresh()
    assert "Lesson complete" in texts(app.tutorials.box)
    assert app.tutorials.shown.progress.finished == {lessons.LAST_ANSWER.id}
    app.tutorials.stop()
    assert f"1 of {len(lessons.LESSONS)} done" in texts(app.tutorials.box)


def test_test_me_leaves_the_keys_free_and_checks_the_answer() -> None:
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.set_mode(LessonMode.TEST)
    app.tutorials.start()
    app.tutorials.check()
    assert any(text.startswith("Not yet.") for text in texts(app.tutorials.box))
    typed(app, "3/4-1/8")
    app.state.run_action("enter")
    app.tutorials.check()
    assert "That is right. Well done." in texts(app.tutorials.box)


def ringed(app: object) -> list[str]:
    """The keypad keys drawn with the lesson's ring."""
    keypad = app.keypad  # ty: ignore[unresolved-attribute]
    accent = keypad.theme.panel_accent
    found = []
    for row, keys in zip(keypad.control.controls, keypad.state.keypad, strict=True):
        for control, key in zip(row.controls, keys, strict=True):
            box = control
            while box is not None and not isinstance(box, ft.Container):
                box = getattr(box, "content", None)
            border = getattr(box, "border", None)
            if border is not None and border.top is not None and border.top.color == accent:
                found.append(key.name)
    return found


def test_the_next_key_is_ringed_on_the_keypad() -> None:
    """Section 5.3: the key to press, then for a typing step the key that types what is
    missing, and for ctrl enter the modifier first."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    assert ringed(app) == []
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.start()
    assert ringed(app) == ["1"]
    app.press("1")
    assert ringed(app) == ["div"]
    typed(app, "/3+1/6")
    app.refresh()
    assert ringed(app) == ["enter"]
    app.press("enter")
    typed(app, "1/3+1/6")
    app.refresh()
    assert ringed(app) == ["ctrl"]
    app.press("ctrl")
    assert ringed(app) == ["enter"]
    app.tutorials.stop()
    assert ringed(app) == []


def test_show_me_fills_the_dialog_the_student_sees_and_presses_its_ok() -> None:
    """SDD-17 section 6.4 for a dialog: the boxes are filled where the student can see them,
    on the handheld's screen (decision 0047), and the panel goes on from box to box."""
    app, page = handheld_app(1200, 800)
    dialogs: list[ft.AlertDialog] = []
    page.show_dialog = dialogs.append
    page.pop_dialog = dialogs.pop
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.DISTRIBUTIONS.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for act in lessons.DISTRIBUTIONS.steps[0].do:
        run.perform(act)
    app.refresh()
    assert dialogs == []  # no Flet dialog: it is on the screen
    form = app.state.screen_form
    assert form is not None
    assert form.title == "Normal Cdf"
    assert app.view.form_layer.visible
    assert "Normal Cdf" in texts(app.view.form_layer)
    target = run.session.target()
    assert target is not None
    assert app.tutorials.target_text(target) == "Lower Bound: -1"
    assert app.tutorials.glowing() == ""
    first, second, ok = lessons.DISTRIBUTIONS.steps[1].do
    run.perform(first)
    assert form.value("lower") == "-1"
    target = run.session.target()
    assert target is not None
    assert app.tutorials.target_text(target) == "Upper Bound: 1"  # on to the next box
    run.perform(second)
    run.perform(ok)
    app.refresh()
    assert app.state.screen_form is None
    assert not app.view.form_layer.visible
    assert run.result() == "0.68268949"
    assert run.session.step == 2


def test_the_doc_key_glows_for_a_doc_menu_and_right_to_leave_a_power() -> None:
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.SET_UP.id)
    app.tutorials.start()
    typed(app, "1/3")
    app.press("enter")
    assert app.tutorials.glowing() == "doc"
    app.tutorials.stop()
    app.tutorials.pick(lessons.GRAPH_AND_WINDOW.id)
    app.tutorials.start()
    for key in ("x", "pow", "2"):
        app.press(key)
    assert app.tutorials.glowing() == "right"
    app.press("right")
    assert app.tutorials.glowing() == "minus"
