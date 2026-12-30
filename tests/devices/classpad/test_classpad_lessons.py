# Requirements traced here: FR-TUT-001, FR-TUT-003, FR-TUT-004, FR-TUT-005, FR-TUT-012
"""The ClassPad's lessons run on the engine from start to end, its gate, and the Tutorials
panel in the app (SDD-17 sections 8.2 and 10)."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

import flet as ft
import pytest
from tests.app.test_tutorials_panel import texts
from tests.device.test_tutorial_check import wiki_examples
from tests.devices.classpad.test_classpad_2d import key, tap
from tests.devices.classpad.test_classpad_main import started, type_entry

from cassim.app import sizes
from cassim.app import tutorials_panel as panel
from cassim.device import lesson_file
from cassim.device import lessons as L
from cassim.device.keys import Binding
from cassim.device.lessons import Key, Menu, Mode, Type
from cassim.device.tutorial_check import play_route
from cassim.devices.classpad import financial, menus
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import lessons as C
from cassim.devices.classpad.ui import skin, tutorials
from cassim.devices.classpad.ui.app import VIEW_FIELDS, ClassPadApp
from cassim.devices.classpad.ui.tutorials import LessonRun, find_key

# The places a lesson may tap, and the dialog fields it may fill (`ClassPadApp.tap_tool`)
TAPS = {"View Window", "Table input", "Table", "Graph", "OK", "Main", "Graph & Table"}
TAPS |= {"Draw", "Default"}  # the draw button; View Window's Default
TAPS |= {"Alg", "Assist", "Standard", "Decimal", "Real", "Cplx", "Rad", "Deg", "Gra"}
FIELDS = {*VIEW_FIELDS, "Start", "End", "Step"}
# The other applications' toolbar buttons and own buttons a lesson taps, and a wizard's Next >>
OTHER_TAPS = {"Draw stat graph", "Set StatGraphs", "Next >>", "Solve", "Recursive", "Explicit"}
OTHER_TAPS |= {"Ordered pair table", "Sequence Table Input", "Connect graph", "Plot graph"}
OTHER_TAPS |= {"Zoom Auto", "View Window", "Main", "OK", "Cobweb diagram"}
OTHER_TAPS |= {"Execute", "u=", "a=", "Draw", "IC", "Conics Form", "Fit into form"}
OTHER_TAPS |= {"Change to a text row", "Close the strip", "Save", "Program Loader", "Run"}
TAPS |= {"Summary table", "Dynamic Graph", *(f"{name} {arrow}" for name in "ahk" for arrow in "◀▶")}


def opened(lesson: L.Lesson, mode: Mode = Mode.GUIDE, *, line: bool = False) -> ClassPadApp:
    """The app with Tutorials on and `lesson` started."""
    app = started(line=line)
    app.tutorials.toggle()
    app.tutorials.pick(lesson.id)
    app.tutorials.set_mode(mode)
    if mode is not Mode.SHOW:
        asyncio.run(app.tutorials._start(lesson))
        page: Any = app.page
        page.run_tasks()  # what opening the lesson's application started (Statistics' lists)
    return app


def run_of(app: ClassPadApp) -> LessonRun:
    run = app.tutorials.run
    assert run is not None
    return run


# The lessons whose keys in line input are those of 2D input (measured by what glows, 2026-12-30).
# Each lesson's route runs in 2D; these run in line input as well only in the slow tests
# (`tools.local_ci --thorough`). A new lesson is not here, so it runs in both every day, and every
# lesson is typed by its glowing keys in both every day.
SAME_KEYS_IN_LINE = {
    "a-circle-from-its-equation",
    "a-confidence-interval-for-a-proportion",
    "a-definite-integral",
    "a-discrete-distribution-with-an-unknown",
    "a-first-program",
    "a-graph-inside-a-worksheet",
    "a-histogram-and-a-box-plot",
    "a-hyperbola-and-its-asymptotes",
    "a-least-squares-line",
    "a-recurrence-relation-in-the-sequence-app",
    "a-residual-plot",
    "a-slope-field-and-a-solution-curve",
    "a-table-of-values",
    "a-volume-of-revolution",
    "a-worksheet-that-works-in-eactivity",
    "an-amortisation-table",
    "area-between-two-curves",
    "area-between-two-graphs",
    "binomial-at-least-one",
    "change-a-number-in-a-rule",
    "check-your-algebra-with-verify",
    "complex-solutions",
    "conditional-normal-probability",
    "define-a-function-and-use-it",
    "differentiate-and-find-a-gradient",
    "dot-product-and-angle-between-vectors",
    "expand-and-factorise",
    "expected-value-and-variance",
    "explore-a-graph-with-sliders",
    "exponential-and-logarithm-equations",
    "factorise-a-polynomial-over-the-complex-numbers",
    "find-a-turning-point-and-the-intercepts",
    "find-an-unknown-mean",
    "first-calculation",
    "fit-an-exponential-model",
    "fix-a-mistake",
    "graph-a-function-and-set-the-window",
    "inverse-normal",
    "last-answer",
    "loan-repayments-with-the-financial-app",
    "normal-and-binomial-probabilities",
    "one-program-three-languages",
    "probabilities-from-the-distribution-wizard",
    "right-angled-triangles",
    "roots-of-a-complex-number",
    "set-up-for-your-course",
    "simple-interest-and-days-between-dates",
    "solve-a-differential-equation",
    "solve-an-equation",
    "solve-an-equation-a-step-at-a-time",
    "solve-from-the-menu",
    "solve-numerically-with-numsolve",
    "solve-simultaneous-equations",
    "spreadsheet-formulas-and-a-graph",
    "store-a-value",
    "summary-statistics-in-the-stat-editor",
    "summary-statistics-of-a-list",
    "sums-of-a-sequence",
    "tangent-and-normal-lines",
    "the-long-run-with-a-cobweb-diagram",
    "where-a-graph-rises-and-bends",
    "where-two-graphs-meet",
    "where-two-lines-meet-in-space",
}
IN_EACH_INPUT = pytest.mark.parametrize(
    ("lesson", "line"),
    [
        pytest.param(
            lesson,
            line,
            id=f"{lesson.id}-{'line' if line else '2d'}",
            marks=[pytest.mark.slow] if line and lesson.id in SAME_KEYS_IN_LINE else [],
        )
        for lesson in C.LESSONS
        for line in (False, True)
    ],
)


def test_the_lessons_with_the_same_keys_are_lessons() -> None:
    assert {lesson.id for lesson in C.LESSONS} >= SAME_KEYS_IN_LINE


def do(app: ClassPadApp, act: L.Act) -> None:
    run_of(app).perform(act)
    page: Any = app.page
    page.run_tasks()
    app.refresh()


@IN_EACH_INPUT
def test_every_lessons_route_runs_and_gives_what_it_says(lesson: L.Lesson, line: bool) -> None:
    """The lessons are true in both input modes: each step finishes on its route, and each
    stated screen is the engine's own answer."""
    app = opened(lesson, line=line)
    run = run_of(app)
    for number, step in enumerate(lesson.steps):
        assert run.session.step == number, step.say
        for act in step.do:
            do(app, act)
        if isinstance(step.done, L.Result):
            assert run.same_value(run.result() or "", step.expect), step.say
    assert run.session.finished
    assert lesson.id in app.tutorials.shown.progress.finished


@pytest.mark.parametrize("lesson", C.LESSONS, ids=lambda lesson: lesson.id)
def test_every_act_resolves_and_every_challenge_can_be_passed(lesson: L.Lesson) -> None:
    app = opened(lesson, Mode.TEST)
    other = next((page for page in lesson.start.pages if page in C.OTHER_APPS), None)
    for act in (*L.route(lesson), *lesson.challenge.answer):
        match act:
            case Key(name):
                assert find_key(app, name) is not None
            case L.Soft(tab, label):
                assert any(k.label == label for row in kb.keyboard(tab).rows for k in row)
            case Menu(path) if other is not None and path[0] != C.ACTION:
                assert menus.action_at(C.other_menus(other), path)
            case Menu(C.MODIFY_PATH):
                pass
            case Menu(path) if path[0] == C.ANALYSIS:
                assert C.gsolve_path(C.graph_action(path)) == path
            case Menu(path):
                assert menus.enabled(C.menu_item(path))
            case L.Tap(name):
                assert name in _taps(other)
            case L.Fill(name, _):
                assert other is not None or name in FIELDS | {"Lower", "Upper"}
            case _:
                assert isinstance(act, Type)
    assert not run_of(app).session.check()  # not passed by doing nothing
    for act in lesson.challenge.answer:
        do(app, act)
    assert run_of(app).session.check()


def _taps(other: str | None) -> set[str]:
    """What a lesson that starts in `other` (an application, or None for Main) may tap."""
    if other is None:
        return TAPS
    if other == "financial":  # its pages' buttons too
        return OTHER_TAPS | {box.name for kind in financial.KINDS.values() for box in kind.boxes}
    return OTHER_TAPS


def test_a_program_to_type_is_shown_whole_with_the_line_reached() -> None:
    """FR-TUT-003: Simon, 2026-12-29: a key at a time, no one learns what it says."""
    lesson = next(lesson for lesson in C.LESSONS if lesson.id == "a-first-program")
    app = opened(lesson)
    for act in lesson.steps[0].do:
        do(app, act)
    session = run_of(app).session
    assert session.program() == (("0⇒s", "For 1⇒k To 5", "s+k^2⇒s", "Next", "Print s"), 0)
    editor = app.program.programs.editor
    assert editor is not None
    editor.text = "0⇒s\nFor 1"
    editor.start = editor.end = len(editor.text)
    assert session.program()[1] == 1
    editor.text = "0⇒s\nXx"  # off the route: nothing is marked, and the program still shows
    editor.start = editor.end = len(editor.text)
    assert len(session.program()[0]) == 5
    assert session.program()[1] == -1


def test_a_programs_spaces_between_words_count() -> None:
    """FR-TUT-003, FR-PROG-005: `Prints` is not `Print s`, and the space key glows for it."""
    program = "0⇒s\nPrint s"
    assert tutorials._lines_so_far("0 ⇒ s\nPrint", program) == len("0⇒sPrint")
    assert tutorials._lines_so_far("0⇒s\nPrints", program) is None
    assert tutorials._wants_space("0⇒s\nPrint", program)
    assert not tutorials._wants_space("0⇒s\nPrint ", program)
    assert not tutorials._wants_space("0⇒s\n", program)
    assert tutorials._lines_so_far("", program) == 0


def test_another_key_does_not_run_and_the_wanted_one_does() -> None:
    app = opened(C.FIRST_CALCULATION)
    run = run_of(app)
    tap(app, "EXE")  # not yet: the entry is to be typed first
    assert run.session.hint == "Type 1/3+1/6"
    assert app.glow == "1"
    tap(app, "1", "÷", "3", "+", "1", "÷", "6")  # the device's ÷ key types / (CT1)
    assert run.session.step == 1
    assert app.glow == "EXE"
    tap(app, "7")  # typing when EXE is wanted
    assert run.entry() == "1/3+1/6"
    assert run.session.hint == "Press [EXE]."
    tap(app, "EXE")
    assert app.area.pairs[-1].text == "1/2"
    assert run.session.step == 2


def test_the_minus_and_divide_keys_write_ans_on_an_empty_line_as_the_lessons_say() -> None:
    """The ClassPad tutorials check (CT4 and "also seen"): ÷ on an empty line writes `ans/`
    and − writes `ans−`, at once."""
    app = opened(C.LAST_ANSWER)
    run = run_of(app)
    tap(app, "1", "2", "×", "1", "5", "EXE")
    tap(app, "÷")
    assert app.entry_text() == "ans/"
    tap(app, "9", "EXE")
    assert app.area.pairs[-1].text == "20"
    tap(app, "−", "6")
    assert app.entry_text() == "ans−6"
    tap(app, "EXE")
    assert app.area.pairs[-1].text == "14"
    assert "÷" not in run.session.hint


def test_a_computers_keys_are_judged_as_the_devices() -> None:
    app = opened(C.LAST_ANSWER)
    run = run_of(app)
    key(app, *"12*15")
    assert run.session.step == 1
    key(app, "ArrowLeft", "ArrowRight")  # the caret moves freely
    assert run.session.hint == ""
    key(app, "Enter")
    assert run.session.step == 2
    key(app, "/", "9")  # ans goes in front, as the lesson says
    assert run.session.step == 3
    key(app, "Enter")
    assert app.area.pairs[-1].text == "20"
    assert run.session.finished


def test_only_the_steps_menu_item_runs() -> None:
    app = opened(C.SOLVE_FROM_THE_MENU)
    run = run_of(app)
    app.insert_command(C.menu_item((C.ACTION, "Transformation", "expand")))
    assert run.entry() == ""  # it did not run
    assert run.session.hint == "Choose Action ▸ Advanced ▸ solve from the menu."
    app.interact("solve")  # Interactive is not the step's menu
    assert run.entry() == ""
    app.insert_command(C.menu_item((C.ACTION, "Advanced", "solve")))
    assert run.entry() == "solve("
    assert run.session.step == 1
    assert run.session.target() == L.Target(Type("solve(x+5=2,x)"), "x")
    assert app.glow == "x"


def test_the_students_document_is_put_aside_and_comes_back() -> None:
    """FR-TUT-008: the lesson has a document of its own and the student's comes back."""
    app = started(line=False)
    type_entry(app, "2+2")
    kept = app.dump_document()
    app.tutorials.toggle()
    assert app.view == sizes.HANDHELD
    assert app.tutorials.box.visible
    app.set_view(sizes.COMPUTER, chosen=True)  # greyed while Tutorials is on
    assert app.view == sizes.HANDHELD
    asyncio.run(app.tutorials._start(C.STORE_A_VALUE))
    assert app.area.pairs == []
    do(app, Type("5⇒a"))
    do(app, Key("EXE"))
    before = dict(app.shell.store)  # ty: ignore[missing-attribute]
    app.keep_now()
    assert app.shell.store == before  # ty: ignore[missing-attribute]  (not the lesson's)
    app.new_document()  # not during a lesson
    assert len(app.area.pairs) == 1
    app.tutorials.stop()
    page: Any = app.page
    page.run_tasks()
    assert app.gate is None
    assert app.dump_document() == kept
    assert [pair.text for pair in app.area.pairs] == ["4"]
    type_entry(app, "a")
    assert app.area.pairs[-1].text == "a"  # the lesson's variable went with it
    app.tutorials.toggle()
    assert not app.tutorials.on
    assert app.view != sizes.HANDHELD or app.tutorials.view_before == sizes.HANDHELD


def test_back_replays_the_earlier_steps() -> None:
    app = opened(C.LAST_ANSWER)
    run = run_of(app)
    for act in L.route(C.LAST_ANSWER, 3):
        do(app, act)
    assert run.session.step == 3
    app.tutorials.back()  # at the step's start: to the step before
    page: Any = app.page
    page.run_tasks()
    run = run_of(app)
    assert run.session.step == 2
    assert [pair.text for pair in app.area.pairs] == ["180"]
    assert run.entry() == ""


def test_test_me_lets_every_key_run_and_checks_the_answer() -> None:
    app = opened(C.FIRST_CALCULATION, Mode.TEST)
    key(app, *"3/4-1/8", "Enter")
    app.tutorials.check()
    assert app.tutorials.shown.feedback_ok
    assert app.glow == ""


def test_the_panel_sits_beside_the_device_and_the_device_gives_it_room() -> None:
    """FR-TUT-007, SDD-17 section 3.1: the Handheld device at the left, the panel at its
    right."""
    app = started(line=False)
    page: Any = app.page
    page.width, page.height = 1400, 900
    app.relayout()
    wide = app.plan.px(100)
    app.tutorials.toggle()
    assert app.tutorials.beside
    assert app.plan.px(100) <= wide
    row = app.root.content.controls[-1]  # ty: ignore[missing-attribute]
    assert row.controls[-1] is app.tutorials.box
    assert row.alignment == ft.MainAxisAlignment.CENTER  # the device's neighbour
    box = app.tutorials.box
    size = (box.width, box.height)
    assert size == (panel.WIDTH, 900 - 2 * skin.MARGIN - skin.BAR_H)  # the column's height
    app.tutorials.start()  # a lesson's words do not change the box's size (Simon, 2026-12-05)
    app.refresh()
    assert (box.width, box.height) == size
    app.tutorials.stop()
    page.width = 500  # a narrow window: the panel goes beneath
    app.relayout()
    assert not app.tutorials.beside
    assert app.tutorials.box.height is not None
    app.tutorials.toggle()
    assert not app.tutorials.box.visible


# ---- Graph & Table, taps and dialogs ----------------------------------------------------------


def dialog(app: ClassPadApp) -> Any:
    """The dialog open: on the device's screen, since a lesson is in Handheld view."""
    page: Any = app.page
    assert not page.dialogs  # not Flet's
    return app.screen_form


def test_a_tap_is_judged_and_the_wanted_one_glows() -> None:
    """FR-TUT-003: a status word, a toolbar button or an application is a step's target."""
    app = opened(C.SET_UP)
    run = run_of(app)
    assert app.glow == "Standard"
    app.tap_status("angle")  # Rad is not the step's word: nothing changes
    assert run.session.hint == "Tap Standard."
    assert str(app.calculator.settings.angle) == "radian"
    assert app.status_boxes["format"].border is not None  # the word to tap has a ring
    app.tap_status("format")
    assert app.status_words["format"].value == "Decimal"
    assert run.session.step == 1


def test_a_dialogs_fields_are_judged_as_they_are_typed_and_ok_waits_for_them() -> None:
    app = opened(C.GRAPH_AND_WINDOW)
    run = run_of(app)
    for act in L.route(C.GRAPH_AND_WINDOW, 4):
        do(app, act)
    assert run.session.step == 4
    app.tap_tool("Table input")  # not the step's button
    assert dialog(app) is None
    assert app.glow == "View Window"
    app.tap_tool("View Window")
    form = dialog(app)
    form.set("xmax", "5")  # out of the route's order: kept for later
    assert run.session.done_acts == 1
    form.set("xmin", "−5")  # the (−) key's sign
    assert run.session.step == 5  # both of the step's fields are done
    app.dialog_ok()  # ymin and ymax are still to do: the dialog stays
    assert dialog(app) is form
    assert run.session.hint == "Put -5 in ymin."
    assert form.problems == "Put -5 in ymin."  # in the dialog too, where the student looks
    form.set("xmin", "-4")  # a field done already, changed again
    form.set("ymin", "-5")
    form.set("ymax", "10")
    app.dialog_ok()
    assert run.session.hint == form.problems == "Put -5 in xmin."
    form.set("xmin", "-5")
    app.dialog_ok()
    assert dialog(app) is None
    assert run.session.finished
    assert run.holds("window=-5,5,-5,10")


def test_cancel_goes_back_to_the_step_that_opened_the_dialog() -> None:
    app = opened(C.GRAPH_AND_WINDOW)
    run = run_of(app)
    for act in (*L.route(C.GRAPH_AND_WINDOW, 4), L.Tap("View Window")):
        do(app, act)
    app.fill_field("xmin", "-5")
    app.fill_field("xmax", "5")
    assert run.session.step == 5
    app.form_key(Binding("form", "press:Cancel"))
    assert dialog(app) is None
    assert (run.session.step, run.session.done_acts) == (4, 0)
    assert app.glow == "View Window"


def test_a_g_solve_item_is_judged_and_the_answer_finishes_the_step() -> None:
    app = opened(C.TURNING_POINT)
    run = run_of(app)
    assert app.app_name == "graph"
    app.choose_gsolve("root")  # Min is the step's
    assert app.analysis is None
    assert run.session.hint == "Choose Analysis ▸ G-Solve ▸ Min from the menu."
    app.choose_gsolve("min")
    assert run.session.step == 1
    app.choose_gsolve("root")
    app.press(find_key(app, "▶") or kb.Key("?"))
    assert run.holds("readout=xc=3 yc=0")
    assert run.session.step == 3


def test_a_soft_key_glows_on_its_keyboards_tab_first() -> None:
    app = opened(C.DEFINE_A_FUNCTION)
    run = run_of(app)
    assert app.glow == "Math3"
    app.press(kb.Key("Define", "Define "))  # pressed without its keyboard showing: refused
    assert run.session.hint == "On the Math3 keyboard, press [Define]."
    app.show_keyboard("Math3")
    assert app.glow == "Define"
    tap(app, "Define")
    assert run.session.step == 1


def test_back_replays_a_graph_lessons_taps_dialogs_and_exe() -> None:
    app = opened(C.GRAPH_AND_WINDOW)
    for act in L.route(C.GRAPH_AND_WINDOW):
        do(app, act)
    run = run_of(app)
    assert run.session.finished
    app.tutorials.back()
    page: Any = app.page
    page.run_tasks()
    run = run_of(app)
    assert run.session.step == 5
    assert dialog(app) is not None  # the replay opened View Window and filled x
    assert dialog(app).value("xmin") == "-5"
    assert app.graph.named("y1").compiled is not None
    assert app.graph_line == "y2"


# ---- the other applications: Statistics, Financial, Sequence, Spreadsheet ----------------------


def test_another_applications_menu_item_is_judged_and_the_steps_one_opens_its_dialog() -> None:
    app = opened(C.SUMMARY_STATISTICS)
    run = run_of(app)
    for act in C.SUMMARY_STATISTICS.steps[0].do:
        do(app, act)
    assert run.session.step == 1
    app.choose_other(("Calc", "Two-Variable"))
    assert app.screen_form is None  # not the step's: it does not run
    assert L.unmarked(run.session.hint) == "Choose Calc ▸ One-Variable from the menu."
    app.choose_other(("Calc", "One-Variable"))
    assert app.screen_form is not None
    assert app.screen_form.title == "Set Calculation"


def test_another_applications_keys_type_and_move_but_do_not_leave_it() -> None:
    """In the Financial app the keys type in the box with the cursor, and the box filled
    finishes the step's fill; the icon panel's Menu, not the step's, is refused."""
    app = opened(C.LOAN_REPAYMENTS)
    run = run_of(app)
    do(app, Menu(("Calc(1)", "Compound Interest")))
    tap(app, "3", "0", "0")  # the cursor is in N
    assert app.fin.book.page is not None
    assert app.fin.book.page.values["N"] == "300"
    assert run.session.next_act == L.Fill("I%", "6.2")
    app.press(next(key for key in kb.ICON_PANEL if key.action == kb.MENU))
    assert app.app_name == "financial"
    assert run.session.hint.startswith("Put")


def test_a_financial_button_is_a_tap_and_its_answer_finishes_the_step() -> None:
    app = opened(C.LOAN_REPAYMENTS)
    run = run_of(app)
    for step in C.LOAN_REPAYMENTS.steps[:2]:
        for act in step.do:
            do(app, act)
    app.tap_tool("N")  # not the step's button
    assert app.fin.book.page is not None
    assert app.fin.book.page.values["N"] == "300"
    assert L.unmarked(run.session.hint) == "Tap PMT."
    app.tap_tool("PMT")
    page: Any = app.page
    page.run_tasks()
    app.refresh()
    assert run.holds("box=PMT=-2101.06")
    assert not run.holds("box=PMT=-2101.07")  # to the places written
    assert run.session.step == 3


def test_back_replays_another_applications_keys_and_dialogs() -> None:
    app = opened(C.SUMMARY_STATISTICS)
    for step in C.SUMMARY_STATISTICS.steps[:2]:
        for act in step.do:
            do(app, act)
    run = run_of(app)
    assert run.session.step == 2
    app.tutorials.back()
    page: Any = app.page
    page.run_tasks()
    run = run_of(app)
    assert run.session.step == 1
    assert run.holds("list1={7,9,6,8,10,7,5,8}")
    assert app.area.pairs == []  # EXE stored the cells; Main calculated nothing


SHOWN = (C.GRAPH_AND_WINDOW, C.TABLE_OF_VALUES, C.SUMMARY_STATISTICS, C.DISTRIBUTION_WIZARD)
SHOWN += (C.LOAN_REPAYMENTS, C.SEQUENCE_SUMS, C.SPREADSHEET)  # one in each other application


@pytest.mark.parametrize("lesson", SHOWN, ids=lambda x: x.id)
def test_show_me_plays_a_graph_lesson_to_the_end(
    lesson: L.Lesson, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Show me does each act through the gate, waiting for the graph to be drawn."""
    monkeypatch.setattr("cassim.app.lesson_panel.STEP_SECONDS", 0.0)
    app = started(line=True)
    page: Any = app.page

    def run_task(handler: Any, *args: object) -> None:
        try:
            asyncio.get_running_loop().create_task(handler(*args))
        except RuntimeError:  # no loop yet: the test runs it
            page.tasks.append(handler(*args))

    page.run_task = run_task
    app.tutorials.toggle()
    app.tutorials.set_mode(Mode.SHOW)
    asyncio.run(app.tutorials._start(lesson))
    run = run_of(app)
    assert run.session.finished
    assert run.session.mode is Mode.SHOW
    assert app.tutorials.shown.feedback.startswith("That is the whole lesson")


# Every lesson that starts outside Main, where the most is left over from the step before
ELSEWHERE = tuple(lesson for lesson in C.LESSONS if set(lesson.start.pages) - {"calculator"})


def live(app: ClassPadApp) -> None:
    """The page runs its tasks as a browser does: at once, beside what is running."""
    page: Any = app.page

    def run_task(handler: Any, *args: object) -> None:
        try:
            asyncio.get_running_loop().create_task(handler(*args))
        except RuntimeError:  # no loop yet: the test runs it
            page.tasks.append(handler(*args))

    page.run_task = run_task


@pytest.mark.parametrize("lesson", ELSEWHERE, ids=lambda x: x.id)
def test_show_me_then_back_work_outside_main(
    lesson: L.Lesson, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-TUT-003: Show me plays to the end with no dialog left open, and Back from the last
    step builds the steps before it again."""
    monkeypatch.setattr("cassim.app.lesson_panel.STEP_SECONDS", 0.0)
    app = started(line=True)
    page: Any = app.page
    live(app)
    app.tutorials.toggle()
    app.tutorials.set_mode(Mode.SHOW)

    async def played() -> None:
        await app.tutorials._start(lesson)
        assert run_of(app).session.finished
        assert not page.dialogs
        app.tutorials.shown.progress.mode = Mode.GUIDE
        await app.tutorials._open(lesson)
        session = run_of(app).session
        session.step = len(lesson.steps) - 1  # as if the student were on the last step
        await app.tutorials._back()
        run = run_of(app)
        assert run.session.step == len(lesson.steps) - 2
        for step in lesson.steps[run.session.step :]:
            for act in step.do:
                run.perform(act)
                for _ in range(5):
                    await asyncio.sleep(0.01)
                app.refresh()
        assert run.session.finished, run.session.hint

    asyncio.run(played())


GRAPHING = tuple(lesson for lesson in C.LESSONS if C.GRAPH_PAGE in lesson.start.pages)


@pytest.mark.parametrize("mode", [Mode.GUIDE, Mode.TEST], ids=["guide", "test"])
@pytest.mark.parametrize("lesson", GRAPHING, ids=lambda x: x.id)
def test_a_graph_lesson_opens_in_the_window_its_first_act_uses(
    lesson: L.Lesson, mode: Mode
) -> None:
    """The first step's menu or button (the challenge's, in Test me) is on the screen, at the
    start and after Restart."""
    app = opened(lesson, mode)
    first = (lesson.challenge.answer if mode is Mode.TEST else lesson.steps[0].do)[0]
    for _ in range(2):
        if isinstance(first, Menu):
            assert app.active_window == menus.GRAPH_WINDOW
        elif isinstance(first, L.Tap):
            shown = {tool.tip for page in app._graph_tools() for tool in page}
            assert first.target in shown
        else:
            assert app.active_window == menus.EDITOR_WINDOW
        asyncio.run(app.tutorials._open(lesson))


def test_a_slider_may_be_dragged_or_tapped_in_a_lesson() -> None:
    """A step reads where the bar stops, so any way there will do, past it and back too."""
    app = opened(next(each for each in C.LESSONS if each.id == "explore-a-graph-with-sliders"))
    page: Any = app.page
    do(app, L.Tap("Dynamic Graph"))
    assert run_of(app).session.step == 1
    for value in (6.0, 2.0, 3.0):
        app.move_slider("h", value)
        page.run_tasks()
    assert run_of(app).session.step == 2


def test_a_digit_replaces_the_0_a_box_starts_with() -> None:
    app = opened(next(e for e in C.LESSONS if e.id == "solve-numerically-with-numsolve"), Mode.TEST)
    page: Any = app.page
    do(app, Type("v^2=u^2+2a*s"))
    do(app, Key("EXE"))
    for label in ("2", "0"):
        pressed = find_key(app, label)
        assert pressed is not None
        app.press(pressed)
        page.run_tasks()
    assert run_of(app).holds("box=v=20")
    assert app.num.boxes["=v"].value == "20"


@pytest.mark.parametrize(
    ("check", "problem"),
    [
        ("verify=2", "takes a name"),
        ("slider=a", "takes a name"),
        ("row=4=7", ""),
        ("modify=x^2", ""),
    ],
)
def test_the_checker_reads_the_newer_checks(check: str, problem: str) -> None:
    assert problem in C._check_problem(check)
    assert bool(problem) == bool(C._check_problem(check))


# ---- closing Tutorials gives the calculator back (Simon, 2026-12-05) ---------------------------


@pytest.mark.parametrize("close", ["the ✕", "the CASSim menu"])
@pytest.mark.parametrize(
    ("lesson", "acts"),
    [
        (C.FIRST_CALCULATION, L.route(C.FIRST_CALCULATION, 1)),
        (C.GRAPH_AND_WINDOW, (*L.route(C.GRAPH_AND_WINDOW, 3), L.Tap("View Window"))),
    ],
    ids=["main", "view-window-open"],
)
@pytest.mark.parametrize("view", [sizes.COMPUTER, sizes.HANDHELD])
def test_closing_tutorials_part_way_through_a_lesson_gives_the_calculator_back(
    close: str, lesson: L.Lesson, acts: tuple[L.Act, ...], view: str
) -> None:
    """As the Nspire's: the ✕ or CASSim ▸ Tutorials part way through a lesson brings back the
    student's view and document, closes a dialog the lesson had opened, and the keys work."""
    app = started(line=False)
    type_entry(app, "2+2")
    kept = app.dump_document()
    app.set_view(view, chosen=True)
    app.tutorials.toggle()
    app.tutorials.pick(lesson.id)
    asyncio.run(app.tutorials._start(lesson))
    for act in acts:
        do(app, act)
    if close == "the ✕":
        app.tutorials.actions.close()
    else:
        app.cassim_action("panel:tutorials")  # CASSim ▸ Tutorials
    page: Any = app.page
    page.run_tasks()
    assert not app.tutorials.on
    assert app.view == view
    assert dialog(app) is None  # the lesson's View Window closed with it
    assert (app.gate, app.screen_form) == (None, None)
    assert app.dump_document() == kept
    type_entry(app, "6*7")
    assert app.area.pairs[-1].text == "42"


def test_on_a_phone_the_device_keeps_its_fit_and_the_lesson_goes_over_it() -> None:
    """FR-TUT-007, SDD-17 section 3.3: the lesson slides over the device's screen from the
    right, down to the soft keyboard, and the device is drawn as large as with Tutorials off."""
    app = started(line=False)
    page: Any = app.page
    page.width, page.height = 412, 860
    app.relayout()
    alone = app.plan.scale
    app.tutorials.toggle()
    assert not app.tutorials.beside
    assert app.plan.scale == alone
    layer = app.root.content
    assert isinstance(layer, ft.Stack)
    frame = app.tutorials.frame
    assert layer.controls[1:] == [frame.box, frame.tab]
    assert 0 < frame.cover < 860 / 2 + 200
    frame.reveal(False)
    app.refresh()
    assert frame.tab.visible
    app.tutorials.toggle()
    assert not frame.tab.visible
    assert not isinstance(app.root.content, ft.Stack)


class Played:
    """The checker's runner on the app: each act done as `do` does it (decision 0050)."""

    def __init__(self, lesson: L.Lesson, mode: Mode) -> None:
        self.app = opened(lesson, mode)

    @property
    def session(self) -> L.Session:
        return run_of(self.app).session

    def perform(self, act: L.Act) -> None:
        do(self.app, act)

    def result(self) -> str | None:
        return run_of(self.app).result()

    def same_value(self, got: str, expected: str) -> bool:
        return run_of(self.app).same_value(got, expected)


def test_the_checker_plays_a_cauchy_route_and_finds_where_it_stops() -> None:
    """FR-TUT-011, FR-TUT-012: the checker's player on the ClassPad app."""
    lesson = C.FIRST_CALCULATION
    assert play_route(lesson, lambda mode: Played(lesson, mode)) == ""
    steps = list(lesson.steps)
    steps[1] = replace(steps[1], done=L.Result("2/3"), expect="2/3")
    wrong = replace(lesson, steps=tuple(steps))
    assert play_route(wrong, lambda mode: Played(wrong, mode)) == (
        "step 2: the screen shows '1/2', not '2/3'"
    )


def test_the_help_pages_cauchy_example_plays() -> None:
    """FR-TUT-010: the Cauchy example on the Writing tutorials page is true on the app."""
    (lesson,) = lesson_file.loads(wiki_examples()["classpad"], "classpad").lessons
    assert play_route(lesson, lambda mode: Played(lesson, mode)) == ""


def test_a_solve_challenge_takes_the_solutions_in_any_order_and_in_decimal_mode() -> None:
    """Tutorials check CT23: Decimal mode gives `{x=1, x=-1.5}` for `{x=-3/2,x=1}`."""
    run = run_of(opened(C.SOLVE_AN_EQUATION))
    assert run.same_value("{x=1,x=-1.5}", "{x=-3/2,x=1}")
    assert run.same_value("{x=-3/2,x=1}", "{x=-3/2,x=1}")
    assert not run.same_value("{x=1,x=1.5}", "{x=-3/2,x=1}")
    assert not run.same_value("{x=1}", "{x=-3/2,x=1}")


# ---- the box over the device tucks itself away at a key (Simon, 2026-12-16) -------------------


def phone(lesson: L.Lesson, mode: Mode = Mode.GUIDE) -> ClassPadApp:
    """The app on a phone, Tutorials on and over the device, `lesson` ready to start."""
    app = started(line=True)
    page: Any = app.page
    page.width, page.height = 412, 860
    app.relayout()
    app.tutorials.toggle()
    app.tutorials.pick(lesson.id)
    app.tutorials.set_mode(mode)
    assert not app.tutorials.frame.beside
    return app


def press(app: ClassPadApp, label: str) -> None:
    found = find_key(app, label)
    assert found is not None, label
    app.press(found)
    page: Any = app.page
    page.run_tasks()
    app.refresh()


def test_on_a_phone_a_key_with_no_lesson_open_tucks_the_box() -> None:
    """FR-TUT-001, SDD-17 section 3.3 (Simon, 2026-12-28): the list of lessons hid the screen."""
    app = phone(C.FIRST_CALCULATION)
    frame = app.tutorials.frame
    app.show_keyboard("abc")
    press(app, "CAPS")
    press(app, "CAPS")
    app.show_keyboard("Math1")
    press(app, "Keyboard")
    press(app, "Keyboard")
    assert frame.revealed
    press(app, "1")
    assert not frame.revealed
    assert frame.tab.visible


def test_on_a_phone_a_key_tucks_the_box_but_shift_caps_and_the_keyboards_do_not() -> None:
    """FR-TUT-001, SDD-17 section 3.3: a key of the student's slides the box out to its tab
    so the screen is seen; Shift, CAPS, the soft keyboard's tabs and the Keyboard key change
    nothing on the screen, so the box stays. It comes back only at the tab."""
    app = phone(C.FIRST_CALCULATION)
    asyncio.run(app.tutorials._start(C.FIRST_CALCULATION))
    app.refresh()
    frame = app.tutorials.frame
    assert frame.revealed
    press(app, "Shift")
    press(app, "Shift")
    app.show_keyboard("abc")
    press(app, "CAPS")
    press(app, "CAPS")
    app.show_keyboard("Math1")
    press(app, "Keyboard")
    press(app, "Keyboard")
    assert frame.revealed
    press(app, "1")
    assert not frame.revealed
    assert frame.tab.visible
    press(app, "EXE")  # refused in a typing step: the tab names the key wanted
    assert texts(frame.tab) == ["Not that key: try", "/"]
    frame.reveal(True)
    app.refresh()
    assert frame.revealed
    assert "Step 1 of 5" in texts(app.tutorials.box)


def test_show_me_tucks_the_box_as_it_starts_and_the_tab_says_when_the_lesson_is_done(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Show me presses its own keys: the box goes out of the way as the first one runs, so
    the screen is seen, and the tab says when the lesson is done."""
    monkeypatch.setattr("cassim.app.lesson_panel.STEP_SECONDS", 0.0)
    app = phone(C.FIRST_CALCULATION, Mode.SHOW)
    page: Any = app.page

    def run_task(handler: Any, *args: object) -> None:
        try:
            asyncio.get_running_loop().create_task(handler(*args))
        except RuntimeError:  # no loop yet: the test runs it
            page.tasks.append(handler(*args))

    page.run_task = run_task
    asyncio.run(app.tutorials._start(C.FIRST_CALCULATION))
    frame = app.tutorials.frame
    assert run_of(app).session.finished
    app.refresh()
    assert not frame.revealed
    assert texts(frame.tab) == ["Lesson done · tap to see"]


CHIP_MOST = 24  # characters: the Next chip on the tucked tab fits a phone (Simon, 2026-12-16)


def _guided(app: ClassPadApp) -> str:
    """The open lesson worked through in Guide me, every typing step by what glows: a key on
    the keypad or the keyboard showing, else the tab whose keyboard has it (or CAPS), which is
    tapped first. Other acts take the route. "" when the lesson finishes, else where it stuck."""
    run = run_of(app)
    session = run.session
    page: Any = app.page
    for _ in range(600):
        act = session.next_act
        if session.finished or act is None:
            return "" if session.finished else f"step {session.step + 1} waits for nothing"
        chip = app.tutorials.target_text(target) if (target := session.target()) else ""
        if len(chip) > CHIP_MOST:
            return f"step {session.step + 1}: the Next chip {chip!r} is too long for a phone"
        if not isinstance(act, Type):
            do(app, act)
            continue
        glow = app.tutorials.glowing()
        before = (session.step, session.done_acts, run.entry(), run.after_cursor(), app.capitals)
        if glow in kb.NAMES:
            app.show_keyboard(glow)
        elif glow:
            app.press(find_key(app, glow) or kb.Key(glow))
            page.run_tasks()
        app.refresh()
        now = (session.step, session.done_acts, run.entry(), run.after_cursor(), app.capitals)
        if glow not in kb.NAMES and (session.hint or now == before):
            return (
                f"step {session.step + 1} at {run.entry()!r} ({act.text!r}): {glow!r} did not help"
            )
    return "the lesson does not end"


@pytest.mark.parametrize("line", [False, True], ids=["2d", "line"])
@pytest.mark.parametrize("lesson", C.LESSONS, ids=lambda lesson: lesson.id)
def test_every_typing_step_can_be_done_by_the_keys_that_glow(lesson: L.Lesson, line: bool) -> None:
    """FR-TUT-003: Guide me's glow is a route for every character a lesson types, as Noether's
    is: a key on another keyboard (ⅈ and ∞ on Math2, | on Math3, letters on Var) glows its tab
    first, and a key that types a word (solve( on Math1, sin( on Trig) is taken over spelling it,
    as the lessons' words say (Simon, 2026-12-16)."""
    assert _guided(opened(lesson, line=line)) == ""
