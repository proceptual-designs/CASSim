"""Pseudocode & Python's tutorials (FR-TUT-001 to FR-TUT-006, SDD-17; Simon, 2026-12-18): the
two lessons run from their start to their end, the gate refuses what a step does not ask for,
typing is done whichever way it is typed, and the student's program comes back at the end."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.app.test_pseudocode_view import DummyShell

from cassim.app.appearance import Appearance
from cassim.device.lessons import Holds, Menu, Mode, Tap, Type
from cassim.devices.pseudocode import lessons
from cassim.devices.pseudocode.ui.app import CodeApp
from cassim.devices.pseudocode.ui.tutorials import LessonRun


class Shell(DummyShell):
    def __init__(self, width: float = 1400) -> None:
        super().__init__()
        self.appearance = Appearance()
        self.stored: dict[str, str] = {}
        self.page = SimpleNamespace(
            width=width, height=900, padding=0, update=lambda: None, dialogs=[]
        )
        self.page.show_dialog = self.page.dialogs.append
        self.page.pop_dialog = self.page.dialogs.pop
        self.page.run_task = lambda *_args: None  # Show me plays from the tests here

    def write(self, key: str, text: str) -> None:
        self.stored[key] = text


def started(width: float = 1400) -> CodeApp:
    shell = Shell(width)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.page.controls = []
    app.arrange()
    del shell.page.update  # the editor is not on a page here: nothing to redraw
    return app


def opened(app: CodeApp, lesson: lessons.Lesson, mode: Mode = Mode.GUIDE) -> LessonRun:
    app.tutorials.on = True
    app.tutorials.shown.progress.mode = mode
    app.tutorials.pick(lesson.id)
    app.tutorials.start()
    run = app.tutorials.run
    assert run is not None
    return run


@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda lesson: lesson.id)
def test_each_lesson_names_only_what_the_app_has(lesson: lessons.Lesson) -> None:
    acts = [act for step in lesson.steps for act in step.do] + list(lesson.challenge.answer)
    for act in acts:
        match act:
            case Menu(path):
                assert lessons.example_at(path) is not None, path
            case Tap(name):
                assert name in lessons.BUTTONS, name
            case Type():
                pass
            case _:
                pytest.fail(f"{act} is not an act the Code view does")
    for step in lesson.steps:
        if isinstance(step.done, Holds):
            assert lessons.known_check(step.done.check), step.done.check
    assert lessons.known_check(lesson.challenge.check)


@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda lesson: lesson.id)
def test_show_me_plays_each_lesson_to_its_end(lesson: lessons.Lesson) -> None:
    """FR-TUT-002: the route, played as Show me plays it, finishes every step."""
    app = started()
    run = opened(app, lesson, Mode.SHOW)

    async def play() -> None:
        for step in lesson.steps:
            assert run.session.current is step
            for act in step.do:
                await run.perform(act)
        assert run.session.finished

    asyncio.run(play())


@pytest.mark.parametrize("lesson", lessons.LESSONS, ids=lambda lesson: lesson.id)
def test_each_challenges_model_answer_passes_its_check(lesson: lessons.Lesson) -> None:
    """FR-TUT-003: Test me's check can be passed, and is not passed before the work is done."""
    app = started()
    run = opened(app, lesson, Mode.TEST)
    assert not run.session.check()

    async def answer() -> None:
        for act in lesson.challenge.answer:
            await run.perform(act)

    asyncio.run(answer())
    assert run.session.check()


def test_a_button_the_step_does_not_ask_for_is_refused_with_a_hint() -> None:
    """FR-TUT-001: Guide me lets through only the step's act, and says what to do instead."""
    app = started()
    run = opened(app, lessons.TRACE_A_LOOP)
    asyncio.run(app.run_code(None))
    assert app.result is None  # Run did not run
    assert run.session.hint == "Choose Doc ▸ Examples ▸ Intro ▸ Loop from the menu."
    app.example_chosen("Intro", "Linear", "print 1")  # the wrong example
    assert app.source() == ""
    app.example_chosen("Intro", "Loop", lessons.example_at(lessons.LOOP) or "")
    assert run.session.step == 1
    app.step_forward(None)  # before Run: refused
    assert run.session.hint == "Tap Run."
    asyncio.run(app.run_code(None))
    assert run.session.step == 2
    assert app.result is not None


def test_a_typed_line_is_done_however_it_is_typed() -> None:
    """A typing step is done when a line reads as it asks: `<-` for ←, any indent."""
    app = started()
    run = opened(app, lessons.WRITE_AND_TRANSLATE)

    def type_in(text: str) -> None:
        app.fallback_editor.value = text
        app.on_fallback_source(cast("Any", SimpleNamespace(control=app.fallback_editor)))

    type_in("total <- 0")
    assert run.session.step == 1
    type_in("total <- 0\nfor i from 1 to 5\n    total<-total+i")
    assert run.session.step == 3


def test_end_brings_the_students_program_back() -> None:
    app = started()
    app.set_source("x ← 42\nprint x")
    app.change_trace_layout("horizontal")
    opened(app, lessons.TRACE_A_LOOP)
    assert app.source() == ""
    assert app.trace_mode == "vertical"
    app.tutorials.stop()
    assert app.source() == "x ← 42\nprint x"
    assert app.trace_mode == "horizontal"
    assert app.tutorials.run is None


def test_back_replays_the_steps_before() -> None:
    app = started()
    run = opened(app, lessons.TRACE_A_LOOP)

    async def go() -> None:
        for act in (*lessons.TRACE_A_LOOP.steps[0].do, *lessons.TRACE_A_LOOP.steps[1].do):
            await run.perform(act)
        assert run.session.step == 2
        await app.tutorials._back()  # to the start of the step before

    asyncio.run(go())
    new = app.tutorials.run
    assert new is not None
    assert new.session.step == 1
    assert app.source() == lessons.example_at(lessons.LOOP)
    assert app.result is None  # Run is the step to do again


def test_finishing_a_lesson_is_kept() -> None:
    app = started()
    run = opened(app, lessons.TRACE_A_LOOP, Mode.SHOW)

    async def play() -> None:
        for act in [act for step in lessons.TRACE_A_LOOP.steps for act in step.do]:
            await run.perform(act)

    asyncio.run(play())
    app.tutorials.draw()
    assert lessons.TRACE_A_LOOP.id in app.tutorials.shown.progress.finished
    assert lessons.TRACE_A_LOOP.id in cast("Any", app.shell).stored["tutorials"]


def test_the_cassim_menu_turns_tutorials_on_beside_the_code_or_over_it() -> None:
    """SDD-17 section 3.3: beside the code when there is room, else over it."""
    app = started()
    items = [c for c in app.cassim_menu.controls if isinstance(c, ft.MenuItemButton)]
    assert "Tutorials" in [str(c.content) for c in items]
    app.cassim_action("panel:tutorials")
    assert app.tutorials.on
    assert app.tutorials.frame.beside
    body = app.root.controls[1]
    assert isinstance(body, ft.Row)
    assert app.tutorials.box in body.controls
    narrow = started(width=800)
    narrow.cassim_action("panel:tutorials")
    assert not narrow.tutorials.frame.beside
    assert isinstance(narrow.root.controls[1], ft.Stack)
    narrow.cassim_action("panel:tutorials")
    assert not narrow.tutorials.on
