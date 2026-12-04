# Requirements traced here: FR-FX-TUT-003, FR-FX-TUT-004, FR-FX-TUT-005
"""The ClassPad's lessons run on the engine from start to end, its gate, and the Tutorials
panel in the app (SDD-17 sections 8.2 and 10)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_2d import key, tap
from tests.devices.classpad.test_classpad_main import started, type_entry

from cassim.app import sizes
from cassim.device import lessons as L
from cassim.device.lessons import Key, Menu, Mode, Type
from cassim.devices.classpad import lessons as C
from cassim.devices.classpad import menus
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.devices.classpad.ui.tutorials import LessonRun, find_key


def opened(lesson: L.Lesson, mode: Mode = Mode.GUIDE, *, line: bool = False) -> ClassPadApp:
    """The app with Tutorials on and `lesson` started."""
    app = started(line=line)
    app.tutorials.toggle()
    app.tutorials.pick(lesson.id)
    app.tutorials.set_mode(mode)
    asyncio.run(app.tutorials._start(lesson)) if mode is not Mode.SHOW else None
    return app


def run_of(app: ClassPadApp) -> LessonRun:
    run = app.tutorials.run
    assert run is not None
    return run


def do(app: ClassPadApp, act: L.Act) -> None:
    run_of(app).perform(act)
    page: Any = app.page
    page.run_tasks()
    app.refresh()


@pytest.mark.parametrize("line", [False, True], ids=["2d", "line"])
@pytest.mark.parametrize("lesson", C.LESSONS, ids=lambda lesson: lesson.id)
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
    for act in L.route(lesson):
        match act:
            case Key(name):
                assert find_key(app, name) is not None
            case Menu(path):
                assert menus.enabled(C.menu_item(path))
            case _:
                assert isinstance(act, Type)
    assert not run_of(app).session.check()  # not passed by doing nothing
    for act in lesson.challenge.answer:
        do(app, act)
    assert run_of(app).session.check()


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
    assert run.session.hint == "Press EXE."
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
    before = dict(app.shell.store)  # ty: ignore[unresolved-attribute]
    app.keep_now()
    assert app.shell.store == before  # ty: ignore[unresolved-attribute]  (not the lesson's)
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
    """SDD-17 section 3.1: the Handheld device at the left, the panel at its right."""
    app = started(line=False)
    page: Any = app.page
    page.width, page.height = 1400, 900
    app.relayout()
    wide = app.plan.px(100)
    app.tutorials.toggle()
    assert app.tutorials.beside
    assert app.plan.px(100) <= wide
    row = app.root.content.controls[-1]  # ty: ignore[unresolved-attribute]
    assert row.controls[-1] is app.tutorials.box
    page.width = 500  # a narrow window: the panel goes beneath
    app.relayout()
    assert not app.tutorials.beside
    assert app.tutorials.box.height is not None
    app.tutorials.toggle()
    assert not app.tutorials.box.visible
