# Requirements traced here: FR-TUT-001, FR-TUT-003, FR-TUT-005, FR-TUT-006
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
from cassim.device.screen_form import ScreenForm
from cassim.device.templates import Kind
from cassim.devices.nspire import keymap, lessons
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.ui import tutorials
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.layout import MARGIN, STATUS_H, handheld_width, physical_ratio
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
    app.state.run_action("insert_linear", text)  # ty: ignore[missing-attribute]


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


def test_the_handheld_gives_room_to_the_panel_and_a_narrow_window_puts_it_over() -> None:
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
    narrow, page = handheld_app(600, 900)
    page.overlay, page.controls = [], []
    narrow.show_dialog("panel:tutorials")
    assert not narrow.tutorials.beside
    assert narrow.frame.controls[1] is narrow.layout  # the handheld's own layout, untouched
    frame = narrow.tutorials.frame
    assert page.overlay == [frame.box, frame.tab]  # the lesson floats over it
    narrow.show_dialog("panel:tutorials")
    assert page.overlay == []
    narrow.show_dialog("panel:tutorials")
    narrow.unmount()
    assert page.overlay == []  # Home: nothing of the lesson's is left over the page


@pytest.mark.parametrize(("width", "height"), [(412, 860), (600, 900)])
def test_on_a_phone_the_handheld_keeps_its_fit_and_the_lesson_covers_only_the_screen(
    width: int, height: int
) -> None:
    """FR-TUT-007, SDD-17 section 3.3 (Simon, 2026-12-05: "the handheld gets squished too
    small"): the handheld is as large as with Tutorials off, and the lesson slides over its
    screen from the right, its tab at the screen's foot, leaving every key free."""
    alone, _ = handheld_app(width, height)
    assert alone.plan is not None
    app, page = handheld_app(width, height)
    page.overlay = []
    app.show_dialog("panel:tutorials")
    assert app.plan is not None
    assert app.plan.scale == alone.plan.scale
    assert app.plan.pad_scale == alone.plan.pad_scale
    frame = app.tutorials.frame
    assert page.overlay == [frame.box, frame.tab]
    top, right = frame.inset
    padding = app.outer.padding
    assert isinstance(padding, ft.Padding)
    assert top == padding.top + STATUS_H  # the room's top, under the status line
    assert right == padding.right
    assert (frame.box.top, frame.box.right) == (top, right)
    screen = app.view.control.height
    assert screen is not None
    assert screen <= frame.cover < screen + (height - screen) / 2  # down to the screen's foot
    assert frame.box.height == max(frame.cover, tutorials.panel.MIN_OVER)
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.start()
    app.tutorials.frame.reveal(False)
    app.refresh()
    assert frame.tab.visible
    assert texts(frame.tab)[:3] == ["1/4", "Next", "1"]
    app.press("menu")  # a menu on the screen: the lesson had been tucked away, it stays
    assert not frame.revealed
    app.press("esc")
    frame.reveal(True)
    app.refresh()
    assert not frame.tab.visible


def test_on_a_phone_the_tab_stays_at_the_foot_for_a_short_list() -> None:
    """Simon, 2026-12-17: at the trig step of "Solve a trig equation" the tucked tab jumped
    from the screen's foot to its top, and so it did for the template palette (the `|` key).
    It goes up only for a dialog, or a menu whose panels reach down to it."""
    app, page = handheld_app(412, 915)
    page.overlay = []
    app.show_dialog("panel:tutorials")
    frame = app.tutorials.frame
    frame.reveal(False)
    app.refresh()
    foot = frame.tab.top
    assert foot is not None
    assert foot > frame.inset[0]
    for key in ("trig", "templates"):
        app.press(key)
        assert app.state.menu is not None
        assert app.state.menu.open
        assert app.menu_clear() > tutorials.panel.TOUCH_TARGET  # its foot is well above the tab
        assert frame.tab.top == foot, key
        app.press("esc")
        assert frame.tab.top == foot
    app.state.screen_form = ScreenForm("Settings", (), lambda _: None)
    app.refresh()  # a dialog on the screen: its buttons are at its foot
    assert frame.tab.top == frame.inset[0]
    app.state.screen_form = None
    app.refresh()
    assert frame.tab.top == foot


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
    assert app.plan.pad_scale == pytest.approx(app.plan.scale * physical_ratio(UNITS[0]))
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
    app, _ = handheld_app(800, 1400)  # narrow enough that the handheld's width counts
    app.show_dialog("panel:tutorials")
    frame = app.tutorials.frame
    assert app.plan is not None
    before = app.plan.scale
    tall = frame.height
    frame.resize_by(20, -120)  # beside: the two are centred, so the width grows twice
    assert (frame.box.width, frame.box.height) == (tutorials.panel.WIDTH + 40, tall - 120)
    frame.on_resized()  # the grip let go
    assert app.plan.scale < before  # a wider lesson leaves the handheld less room
    frame.resize_by(5000, 5000)
    assert frame.width <= tutorials.panel.MAX_WIDTH
    assert frame.height == tall  # no taller than the column
    narrow, _ = handheld_app(600, 900)
    narrow.show_dialog("panel:tutorials")
    over = narrow.tutorials.frame
    tall = over.height
    assert over.box.width == tutorials.panel.OVER_WIDTH
    over.resize_by(0, 60)
    assert over.box.height == tall + 60


# ---- closing Tutorials gives the calculator back (Simon, 2026-12-05) ---------------------------

CLOSES = {
    "the ✕": lambda app: app.tutorials.actions.close(),
    "the CASSim menu": lambda app: app.show_dialog("panel:tutorials"),
}


def close_by_the_cassim_key(app: object) -> None:
    """CASSim key, then Tutorials, on the handheld: the menu a student uses in a lesson."""
    app.press_cassim()  # ty: ignore[missing-attribute]
    state = app.state  # ty: ignore[missing-attribute]
    assert state.menu is not None
    assert state.menu.open  # the gate lets CASSim's own menu open (SDD-17 section 6.1)
    labels = [item.label for item in state.menu.root.items]
    app.press(str(labels.index("Tutorials") + 1))  # ty: ignore[missing-attribute]
    app.refresh()  # ty: ignore[missing-attribute]


CLOSES["the CASSim key"] = close_by_the_cassim_key


def usable(app: object) -> None:
    """The student's calculator works: their document, no gate, no dialog, keys that type and
    calculate, and the view laid out for the window."""
    state = app.state  # ty: ignore[missing-attribute]
    assert not app.tutorials.on  # ty: ignore[missing-attribute]
    assert state.gate is None
    assert state.form is None
    assert state.menu is None
    for key in ("7", "times", "6", "enter"):
        app.press(key)  # ty: ignore[missing-attribute]
    calculator = calculator_of(state.document.current)
    assert calculator is not None
    assert calculator.history[-1].result.text == "42"


@pytest.mark.parametrize("close", CLOSES, ids=list(CLOSES))
@pytest.mark.parametrize(
    ("lesson", "steps"),
    [
        (lessons.FIRST_CALCULATION, 1),
        (lessons.GRAPH_AND_WINDOW, 2),  # Window settings open
        (lessons.DISTRIBUTIONS, 1),  # Normal Cdf open
    ],
    ids=["calculator", "graphs-dialog", "distribution-dialog"],
)
@pytest.mark.parametrize("view", [Mode.COMPUTER, Mode.HANDHELD, Mode.TABLET])
def test_closing_tutorials_part_way_through_a_lesson_gives_the_calculator_back(
    close: str, lesson: object, steps: int, view: Mode
) -> None:
    """Simon, 2026-12-05: closing the tutorial by its ✕ or in the CASSim menu left the CAS
    unusable. From Computer view the calculator came back squeezed into the handheld's width
    (the layout kept the width it had beside the lesson), a dialog the lesson had opened stayed
    open over the student's document, and in a lesson the CASSim key was refused."""
    app, page = handheld_app(1366, 768)
    dialogs: list[ft.AlertDialog] = []
    page.show_dialog = dialogs.append
    page.pop_dialog = lambda: dialogs.pop() if dialogs else None
    typed(app, "1+1")
    app.state.run_action("enter")
    mine = app.state.document
    app.set_mode(view)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lesson.id)  # ty: ignore[missing-attribute]
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for step in lesson.steps[:steps]:  # ty: ignore[missing-attribute]
        for act in step.do:
            run.perform(act)
    app.refresh()
    if close == "the CASSim key" and app.state.form is not None:
        return  # a dialog has the keys: the CASSim key is not reachable behind it
    CLOSES[close](app)
    assert app.state.document is mine
    assert app.state.mode is view
    assert dialogs == []  # the lesson's dialog closed with it
    if view is Mode.COMPUTER:
        assert app.layout.width is None
        assert app.layout.expand  # the whole window again
    usable(app)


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
    kinds = [getattr(node, "kind", node) for node in result_row("1/2") or ()]
    assert kinds == [Kind.FRACTION]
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
    """FR-TUT-008, section 7: the student's document is put aside, never saved over, and
    restored."""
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
    assert "3 Algebra" in texts(app.tutorials.box)  # only the next item to choose
    app.press("3")
    app.refresh()
    assert "1 Solve" in texts(app.tutorials.box)


def test_finishing_a_lesson_is_remembered_and_back_replays_to_the_step() -> None:
    """FR-TUT-006: progress goes to the app's own storage."""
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
    keypad = app.keypad  # ty: ignore[missing-attribute]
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


def _at_ctrl_enter(app: object) -> lessons.LessonRun:
    """The definite-integral lesson at its last step, the integral brought down."""
    app.show_dialog("panel:tutorials")  # ty: ignore[missing-attribute]
    app.tutorials.pick(lessons.DEFINITE_INTEGRAL.id)  # ty: ignore[missing-attribute]
    app.tutorials.start()  # ty: ignore[missing-attribute]
    run = app.tutorials.run  # ty: ignore[missing-attribute]
    assert run is not None
    for step in lessons.DEFINITE_INTEGRAL.steps[:3]:
        for act in step.do:
            run.perform(act)
    for key in ("up", "up", "enter"):
        app.press(key)  # ty: ignore[missing-attribute]
    return run


def test_ctrl_clears_a_refused_keys_hint_and_ctrl_enter_finishes_the_step() -> None:
    """FR-TUT-003 (Simon, 2026-12-06): [ctrl] only latches, so it is never refused; the
    hint a wrong [enter] left goes when it is pressed, and [ctrl] then [enter] goes on."""
    app, _ = handheld_app(1200, 800)
    run = _at_ctrl_enter(app)
    app.press("enter")  # plain enter: not the step's key
    assert run.session.hint == "Press [ctrl] then [enter]."
    app.press("ctrl")
    assert (run.session.hint, app.state.pending) == ("", "ctrl")
    app.press("enter")
    assert run.session.finished


def test_ctrl_pressed_while_the_engine_works_lights_at_once() -> None:
    """A [ctrl] tapped while an answer is worked out latches straight away (it used to wait
    unseen, so a second tap undid it and the [enter] after was refused)."""
    app, _ = handheld_app(1200, 800)
    run = _at_ctrl_enter(app)
    app.starting = True  # busy
    app.press("ctrl")
    assert app.state.pending == "ctrl"
    assert not app.typeahead
    app.press("enter")  # waits for the engine, with ctrl
    app.starting = False
    app.drain_typeahead()
    assert run.session.finished


def test_ctrl_behind_waiting_keys_waits_with_them() -> None:
    """Queued behind other keys, [ctrl] waits its turn, so it does not change them."""
    app, _ = handheld_app(1200, 800)
    app.starting = True
    app.press("2")
    app.press("ctrl")
    assert app.state.pending == ""
    assert list(app.typeahead) == ["2", "ctrl"]
    app.starting = False


COMBO_STEPS = [
    (lesson, number, act.name)
    for lesson in lessons.LESSONS
    for number, step in enumerate(lesson.steps)
    for act in step.do
    if isinstance(act, lessons.Key) and "+" in act.name
]


@pytest.mark.parametrize(
    ("lesson", "number", "combo"),
    COMBO_STEPS,
    ids=[f"{lesson.id}-{number}-{combo}" for lesson, number, combo in COMBO_STEPS],
)
def test_every_combination_a_lesson_asks_for_can_be_pressed_key_by_key(
    lesson: object, number: int, combo: str
) -> None:
    """FR-TUT-003: a step that asks for [ctrl] then a key takes the two keypad taps, and
    the [ctrl] tap is never refused."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lesson.id)  # ty: ignore[missing-attribute]
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    for step in lesson.steps[:number]:  # ty: ignore[missing-attribute]
        for act in step.do:
            run.perform(act)
    acts = lesson.steps[number].do  # ty: ignore[missing-attribute]
    for act in acts[: acts.index(lessons.Key(combo))]:
        run.perform(act)
    app.refresh()
    modifier, key = combo.split("+")
    app.press(modifier)
    assert run.session.hint == ""
    app.press(key)
    assert run.session.hint == ""
    assert run.session.step > number or run.session.finished


def test_store_glows_ctrl_then_templates_and_both_routes_type_it() -> None:
    """`:=` is taught as the handheld types it: ctrl, then the templates key (▦), one press for
    the pair. A computer keyboard's `:` then `=` still finishes the step."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.STORE_A_VALUE.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    assert "[ctrl] then [▦]" in lessons.STORE_A_VALUE.steps[0].say
    app.press("a")
    target = run.session.target()
    assert target is not None
    assert target.char == ":="
    assert app.tutorials.target_text(target) == ":="
    assert app.tutorials.glowing() == "ctrl+templates"
    app.press("ctrl")
    app.press("templates")
    assert run.entry() == "a:="
    assert app.tutorials.glowing() == "5"
    app.press("5")
    assert run.session.step == 1  # the entry reads a:=5
    app.tutorials.stop()
    app.press("enter")
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    typed(app, "a:")  # a computer keyboard: a colon, then an equals sign
    target = run.session.target()
    assert target is not None
    assert target.char == "="
    typed(app, "=5")
    assert run.session.step == 1


def test_on_a_phone_a_key_with_no_lesson_open_tucks_the_box() -> None:
    """FR-TUT-001, SDD-17 section 3.3 (Simon, 2026-12-28), but not ctrl or shift alone."""
    app, page = handheld_app(412, 860)
    page.overlay = []
    app.show_dialog("panel:tutorials")
    frame = app.tutorials.frame
    app.press("ctrl")
    app.press("ctrl")
    assert frame.revealed
    app.press("1")
    app.refresh()
    assert not frame.revealed
    assert frame.tab.visible


def test_on_a_phone_a_key_in_a_lesson_tucks_the_box_but_ctrl_shift_and_back_do_not() -> None:
    """FR-TUT-001, SDD-17 section 3.3 (Simon, 2026-12-16): the box over the handheld's
    screen slides out to its tab at the student's key, so the screen is seen; ctrl and shift
    only latch, and Back has its own rule (what is open on the screen first)."""
    app, page = handheld_app(412, 860)
    page.overlay = []
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.start()
    frame = app.tutorials.frame
    assert not frame.beside
    assert frame.revealed
    for latch in ("ctrl", "ctrl", "shift", "shift"):  # each twice: on, then off again
        app.press(latch)
        app.refresh()
        assert frame.revealed
    app.press("1")
    app.refresh()
    assert not frame.revealed
    assert texts(frame.tab)[:3] == ["1/4", "Next", "/"]
    app.press("menu")  # refused: the tab says so for a moment
    app.refresh()
    assert texts(frame.tab)[:2] == ["Not that key: try", "/"]
    assert app.state.menu is None
    frame.hint_over()
    typed(app, "/3+1/6")
    app.refresh()
    assert texts(frame.tab) == ["Step 1 done · tap for step 2"]
    frame.reveal(True)  # the tab tapped
    app.refresh()
    assert frame.revealed
    assert "Step 2 of 4" in texts(frame.box)
    gate, app.state.gate = app.state.gate, None
    app.press("menu")  # a menu on the screen (past the gate, for the test)
    app.state.gate = gate
    frame.reveal(True)
    app.refresh()
    assert app.state.menu is not None
    assert app.state.menu.open
    assert app.shell.close_topmost()  # Back closes the menu, and its esc leaves the box
    app.refresh()
    assert app.state.menu is None or not app.state.menu.open
    assert frame.revealed
    assert app.shell.close_topmost()  # then Back tucks the box
    assert not frame.revealed


def test_beside_the_handheld_a_key_leaves_the_lesson_in_view() -> None:
    app, _ = handheld_app(1366, 768)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lessons.FIRST_CALCULATION.id)
    app.tutorials.start()
    app.press("1")
    app.refresh()
    assert app.tutorials.frame.beside
    assert app.tutorials.frame.shown
    assert not app.tutorials.frame.tab.visible


CHIP_MOST = 24  # characters: the Next chip on the tucked tab fits a phone (Simon, 2026-12-16)


def _menu_by_keys(app: object, chip: str) -> None:
    """A menu step done as a student does it: the key that glows opens the menu, then each
    level's item by the number the Next chip shows (only the next level's)."""
    glow = app.tutorials.glowing()  # ty: ignore[missing-attribute]
    menu = app.state.menu  # ty: ignore[missing-attribute]
    if not glow and menu is not None and menu.open:
        labels = [row.label for row in menu.view().rows]
        if chip in labels:  # a list with no keys: its item is tapped
            app.state.run_action("menu_pick", f"{len(menu.levels) - 1}:{labels.index(chip)}")  # ty: ignore[missing-attribute]
            app.refresh()  # ty: ignore[missing-attribute]
            return
    keys = glow.split("+") if glow else [chip.split(maxsplit=1)[0].lower()]
    for key in keys:
        app.press(key)  # ty: ignore[missing-attribute]
    app.refresh()  # ty: ignore[missing-attribute]


def _guided(lesson: object, choose: str) -> str:
    """`lesson` worked through in Guide me, every typing step by the keys that glow: a list key
    (π▸, the = key's list, trig) opens its list and the item the panel names is chosen there,
    by a tap (`choose="tap"`) or by the arrows and enter. Other acts take the route. "" when
    the lesson finishes, else where it stuck."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick(lesson.id)  # ty: ignore[missing-attribute]
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    session = run.session
    for _ in range(600):
        if session.finished:
            return ""
        act = session.next_act
        chip = app.tutorials.target_text(target) if (target := session.target()) else ""
        if len(chip) > CHIP_MOST:
            return f"step {session.step + 1}: the Next chip {chip!r} is too long for a phone"
        if isinstance(act, lessons.Menu):
            _menu_by_keys(app, chip)
            continue
        if not isinstance(act, lessons.Type):
            if act is None:
                return f"step {session.step + 1} waits for nothing"
            run.perform(act)
            app.refresh()
            continue
        target = session.target()
        assert target is not None
        glow = app.tutorials.glowing()
        where = f"step {session.step + 1} at {run.entry()!r} ({act.text!r})"
        if not glow:
            return f"{where}: nothing glows for {target.char!r}"
        before = (session.step, session.done_acts, run.after_cursor(), run.entry())
        for key in glow.split("+"):  # a chord: ctrl or shift, then the key
            app.press(key)
        problem = _choose_listed(app, target, choose)
        if (
            problem
            or session.hint
            or before
            == (
                session.step,
                session.done_acts,
                run.after_cursor(),
                run.entry(),
            )
        ):
            return f"{where}: {glow} {problem or 'did nothing'} ({session.hint!r})"
    return "the lesson does not end"


def _choose_listed(app: object, target: object, choose: str) -> str:
    """With a list open, the item the panel names chosen from it; "" when done or no list
    is open, else what is wrong."""
    state = app.state  # ty: ignore[missing-attribute]
    menu = state.menu
    if menu is None or not menu.open:
        return ""
    named = app.tutorials.target_text(target)  # ty: ignore[missing-attribute]
    labels = [row.label for row in menu.view().rows]
    if app.tutorials.glowing() or named not in labels:  # ty: ignore[missing-attribute]
        return f"opened a list without {named!r}, or a key still glows"
    index = labels.index(named)
    if choose == "tap":
        state.run_action("menu_pick", f"0:{index}")
    else:  # a grid goes cell by cell to the right, a list down
        step = "right" if menu.level.item.columns else "down"
        while menu.level.index != index:
            app.press(step)  # ty: ignore[missing-attribute]
        app.press("enter")  # ty: ignore[missing-attribute]
    app.refresh()  # ty: ignore[missing-attribute]
    return ""


@pytest.mark.parametrize("choose", ["tap", "arrows"])
@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda lesson: lesson.id)
def test_every_typing_step_can_be_done_by_the_keys_that_glow(lesson: object, choose: str) -> None:
    """FR-TUT-003: Guide me's glow is a route for every character a lesson types. A key that
    opens a list (π▸ for ⅈ, π and ∞; the = key's for |, < and ≤; trig for sin and cos⁻¹) is
    let through in a typing step and its item is named and taken, by a tap or by the arrows
    and enter (Simon, 2026-12-16: π▸ did nothing in Modulus, conjugate and reciprocal)."""
    assert _guided(lesson, choose) == ""


def test_the_pi_key_opens_its_list_in_a_typing_step_and_the_panel_names_i() -> None:
    """FR-TUT-003: in Modulus, conjugate and reciprocal, after `z:=1-2*` the π▸ key glows;
    pressed, its list opens with nothing refused, the panel names ⅈ, and choosing it finishes
    the entry. Spelling the computer's way still works too."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick("complex-arithmetic")
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    typed(app, "z:=1-2*")
    target = run.session.target()
    assert target is not None
    assert target.char == "ⅈ"
    assert app.tutorials.glowing() == "pi"
    app.press("pi")
    assert run.session.hint == ""
    assert app.state.menu is not None
    assert app.state.menu.open
    assert app.tutorials.glowing() == ""
    assert app.tutorials.target_text(target) == "ⅈ"
    app.press("right")  # π, then ⅈ
    app.press("enter")
    assert run.entry() == "z:=1-2*ⅈ"
    assert run.session.done_acts == 1


def test_the_glow_moves_without_drawing_the_keys_again() -> None:
    """FR-TUT-003: a finger down on a key as the glow moved lifted from a control that was gone,
    so quick typing in a lesson lost letters (Pixel 6)."""
    app, _ = handheld_app(1200, 800)
    keypad = app.keypad
    keypad.glow = "s"
    keypad.refresh()
    rows = list(keypad.control.controls)
    edges = {key.name: box.border for key, box in keypad._boxes}
    keypad.glow = "o"
    keypad.refresh()
    assert all(now is then for now, then in zip(keypad.control.controls, rows, strict=True))
    now = {key.name: box.border for key, box in keypad._boxes}
    assert now["o"] == edges["s"] != edges["o"]
    assert now["s"] == edges["o"]
    assert {name for name in now if now[name] != edges[name]} == {"s", "o"}


def _tap_down_arrow(app: object, name: str) -> None:
    """A finger down on a keypad arrow (its lift may never come: see below)."""
    key = next(k for row in app.state.keypad for k in row if k.name == name)  # ty: ignore[missing-attribute]
    control = app.keypad._key(key)  # ty: ignore[missing-attribute]
    assert isinstance(control, ft.GestureDetector)
    control.on_tap_down(None)


def test_a_held_arrow_stops_when_the_lessons_next_step_redraws_the_keypad() -> None:
    """FR-TUT-003: in Fit a line to two lists, two ▶ taps put the cursor in C1. The second
    finished the step, so the keypad was drawn again for the next glow; the ▶ the finger was
    on had gone and never heard the lift, so it repeated to column Z (Simon, on a phone,
    2026-12-16). Now a redraw lets a held arrow go."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick("linear-regression")
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    sheet = app.state.sheet
    assert sheet is not None
    start = sheet.cursor
    _tap_down_arrow(app, "right")
    app.hold_keypad_arrow("right", False)  # this lift is heard: the glow did not change
    _tap_down_arrow(app, "right")  # the step finishes here, and this lift is lost
    assert run.session.step == 1
    assert app.pad_hold is None  # nothing repeats
    assert app.keypad.held == ""
    assert sheet.cursor[0] == start[0] + 2  # column C


def test_one_arrow_tap_outside_a_lesson_moves_one_column() -> None:
    app, _ = handheld_app(1200, 800)
    app.state.run_action("add_page", "spreadsheet")
    app.refresh()
    sheet = app.state.sheet
    assert sheet is not None
    column = sheet.cursor[0]
    _tap_down_arrow(app, "right")
    app.hold_keypad_arrow("right", False)
    assert sheet.cursor[0] == column + 1
    assert app.pad_hold is None


def test_stat_r_is_chosen_from_the_var_list_after_the_regression_on_the_sheet() -> None:
    """FR-TUT-003: in Fit a line to two lists, stat.r is chosen from [var]'s list on the
    Calculator page (the regression ran on the sheet, in the same Problem), not typed; the
    Next chip names it once the list is open, and typing it still works (Simon, 2026-12-16)."""
    app, _ = handheld_app(1200, 800)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick("linear-regression")
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    lesson = run.session.lesson
    while not isinstance(run.session.next_act, lessons.Type):
        act = run.session.next_act
        assert act is not None
        run.perform(act)
    assert "[var]" in lesson.steps[run.session.step].say
    assert app.tutorials.glowing() == "var"
    app.press("var")
    assert run.session.hint == ""
    target = run.session.target()
    assert target is not None
    assert app.tutorials.target_text(target) == "stat.r"
    menu = app.state.menu
    assert menu is not None
    labels = [row.label for row in menu.view().rows]
    app.state.run_action("menu_pick", f"0:{labels.index('stat.r')}")
    assert run.entry() == "stat.r"


def _regression(width: int = 1200, height: int = 800) -> tuple[App, lessons.LessonRun]:
    app, _ = handheld_app(width, height)
    app.show_dialog("panel:tutorials")
    app.tutorials.pick("linear-regression")
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    return app, run


def test_a_tap_on_the_cell_the_arrows_lead_to_does_the_step() -> None:
    """FR-TUT-003 (Simon's tester, Pixel 6, 2026-12-16): in Fit a line to two lists, step 1
    is "Press [▶] twice, or tap cell C1": a tap on C1 was refused ("Not that key: try ▶").
    A tap on the cell the step's arrows lead to does the step; a tap elsewhere is refused with
    the hint, and the cursor stays."""
    app, run = _regression()
    session = run.session
    assert "tap cell C1" in session.lesson.steps[0].say
    sheet = app.state.sheet
    assert sheet is not None
    assert sheet.cursor == (0, 1)  # A1
    assert run.route_cell() == (2, 1)  # C1
    app.state.run_action("sheet_tap", "1,1")  # B1: refused
    assert session.step == 0
    assert sheet.cursor == (0, 1)
    assert session.hint == "Press [▶]."
    app.press("right")  # one ▶, then the tap on C1 does the rest
    assert run.route_cell() == (2, 1)
    app.state.run_action("sheet_tap", "2,1")
    assert sheet.cursor == (2, 1)
    assert session.step == 1
    assert session.hint == ""
    assert run.route_cell() is None  # the next step is a menu: no tap does it


def test_a_tap_on_the_cell_tucks_the_box_on_a_phone_and_a_wrong_one_says_why() -> None:
    """SDD-17 section 3.3: on a phone the tap is the student's act, so the box tucks away;
    a wrong cell shows the hint on the tab."""
    app, run = _regression(412, 860)
    app.page.overlay = []  # ty: ignore[invalid-assignment]
    frame = app.tutorials.frame
    app.state.run_action("sheet_tap", "3,4")
    app.refresh()
    assert not frame.revealed
    assert texts(frame.tab)[:2] == ["Not that key: try", "▶"]
    frame.hint_over()
    app.state.run_action("sheet_tap", "2,1")
    app.refresh()
    assert run.session.step == 1
    assert texts(frame.tab) == ["Step 1 done · tap for step 2"]


def test_a_wrong_submenu_shows_the_key_back_and_a_hint() -> None:
    """FR-TUT-003 (Simon's tester, Pixel 6, 2026-12-16): at "menu ▸ 4 Statistics ▸ 1 Stat
    calculations", the student opened 2 Insert: the chip said "Stat calculations", as if the
    right submenu were open, and there was no hint. The chip now names the key that goes back
    (◀, which glows), the hint says so, and once back the chip names the right item again."""
    app, run = _regression()
    session = run.session
    for act in session.lesson.steps[0].do:
        run.perform(act)
    assert session.step == 1
    app.press("menu")
    app.refresh()
    menu = app.state.menu
    assert menu is not None
    wanted = session.next_act
    assert isinstance(wanted, lessons.Menu)
    target = session.target()
    assert target is not None
    assert app.tutorials.target_text(target).endswith("Statistics")
    keys = menu.keys()
    wrong = next(
        n
        for n, item in enumerate(menu.level.item.items)
        if item.items and item.label != wanted.path[0]
    )
    app.press(keys[wrong].lower())
    app.refresh()
    assert len(menu.levels) == 2  # the wrong submenu is open
    assert run.wrong_menu()
    assert app.tutorials.target_text(target) == "Back: ◀"
    assert app.tutorials.glowing() == "left"
    assert session.hint.startswith("Not that menu: press [◀] to go back")
    assert "Not that menu" in " ".join(texts(app.tutorials.box))
    app.press("left")
    app.refresh()
    assert not run.wrong_menu()
    assert session.hint == ""
    assert app.tutorials.target_text(target).endswith("Statistics")
    app.press(app.tutorials.target_text(target).split()[0].lower())  # 4 Statistics
    app.refresh()
    assert not run.wrong_menu()
    assert app.tutorials.target_text(target).endswith("Stat calculations")


def test_the_next_chip_names_ctrl_right_by_its_face() -> None:
    """FR-TUT-004 (Simon's tester): the step "Press [ctrl] then [▶]" showed "ctrl right"."""
    app, run = _regression()
    session = run.session
    while session.next_act != lessons.Key("ctrl+right"):
        act = session.next_act
        assert act is not None
        run.perform(act)
        run.settled()
    target = session.target()
    assert target is not None
    assert app.tutorials.target_text(target) == "ctrl ▶"
    app.press("enter")  # refused: the hint's keycaps are the faces too
    assert session.hint == "Press [ctrl] then [▶]."
