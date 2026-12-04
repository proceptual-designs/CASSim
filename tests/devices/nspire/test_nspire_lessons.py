# Requirements traced here: FR-FX-TUT-003, FR-FX-TUT-004, FR-FX-TUT-005
"""The Nspire's lessons run on the engine from start to end, and its gate (SDD-17 section 10)."""

from __future__ import annotations

import pytest

from cassim.device import lessons as L
from cassim.device.lessons import Menu, Mode, Type
from cassim.devices.nspire import lessons as N
from cassim.devices.nspire.keymap import HANDHELD
from cassim.devices.nspire.ui.state import AppState


def opened(lesson: L.Lesson, mode: Mode = Mode.GUIDE) -> tuple[AppState, N.LessonRun]:
    state = AppState()
    state.replace_document(N.start_document(state, lesson.start))
    run = N.LessonRun(state, lesson, mode)
    state.gate = run
    return state, run


@pytest.mark.parametrize("lesson", N.LESSONS, ids=lambda lesson: lesson.id)
def test_every_lessons_route_runs_and_gives_what_it_says(lesson: L.Lesson) -> None:
    """The lessons are true: each step finishes on its route, and each stated screen is the
    engine's own answer."""
    _, run = opened(lesson)
    for number, step in enumerate(lesson.steps):
        assert run.session.step == number, step.say
        for act in step.do:
            run.perform(act)
        if isinstance(step.done, L.Result):
            assert run.same_value(run.result() or "", step.expect), step.say
    assert run.session.finished
    assert run.session.waiting is L.Waiting.FINISHED


@pytest.mark.parametrize("lesson", N.LESSONS, ids=lambda lesson: lesson.id)
def test_every_act_resolves_and_every_challenge_can_be_passed(lesson: L.Lesson) -> None:
    state, run = opened(lesson, Mode.TEST)
    for act in L.route(lesson):
        assert N.bindings(act, state)  # a key the keypad has, a menu item that is there
    assert not run.session.check()  # not passed by doing nothing
    for act in lesson.challenge.answer:
        run.perform(act)
    assert run.session.check()


def test_another_key_does_not_run_and_the_wanted_one_does() -> None:
    state, run = opened(N.SOLVE_FROM_THE_MENU)
    state.run(HANDHELD["enter"])
    assert run.session.hint == "Press menu."
    assert state.menu is None
    state.run(HANDHELD["menu"])
    assert state.menu is not None
    assert run.session.next_act == Menu(("Algebra", "Solve"))
    assert N.menu_numbers(state, ("Algebra", "Solve")) == ["3", "1"]


def test_the_menu_is_free_to_move_in_but_only_the_steps_item_runs() -> None:
    state, run = opened(N.SOLVE_FROM_THE_MENU)
    state.run(HANDHELD["menu"])
    state.run(HANDHELD["down"])  # moving in the menu is harmless
    assert state.menu is not None
    for key in ("4", "1"):  # Calculus, Derivative: not the step's item
        state.press_keypad(key)
    assert state.menu is None
    assert run.entry() == ""  # it did not run
    assert run.session.hint == "Choose Algebra ▸ Solve from the menu."
    assert run.session.next_act == Menu(("Algebra", "Solve"))  # the menu may be opened again
    for key in ("menu", "3", "1"):
        state.press_keypad(key)
    assert run.entry() == "solve()"
    assert run.session.step == 2
    assert run.session.target() == L.Target(Type("solve(x+5=2,x)"), "x")


def test_typing_is_free_key_by_key() -> None:
    state, run = opened(N.FIRST_CALCULATION)
    for key in ("1", "div", "3", "+", "1", "div", "6"):
        state.press_keypad(key)
    assert run.session.step == 1
    state.run(HANDHELD["enter"])
    assert run.session.step == 2
