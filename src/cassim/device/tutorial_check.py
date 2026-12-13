"""The checker: whether a tutorial's lessons fit the device they are for (decision 0050,
FR-FX-TUT-008, FR-FX-TUT-010).

Two passes. `check_tutorial` reads every lesson against the device's fixed vocabulary, with no
engine: a key the keypad has, a menu path its menus hold, a check the device knows, a page it
can start on. It is quick and runs when a file is imported. `play_route` then plays a lesson's
route as Show me would, on a document built from its start, and says which step did not finish,
which stated screen the engine did not give, and whether the challenge's model answer passes its
check; the tests play every built-in lesson, and a device that can play without its views
passes its player to `check_tutorial`. Every message names the lesson and the step.

Pure Python with no Flet and no device: each device gives its `Vocabulary` and its runner.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from cassim.device.lessons import (
    Act,
    Challenge,
    Holds,
    Key,
    Lesson,
    Menu,
    Mode,
    Point,
    Result,
    Session,
    Soft,
    Start,
    Tap,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence


@dataclass(frozen=True)
class Vocabulary:
    """What a device's lessons may name. Each check gives "" when the name is the device's, or
    what is wrong with it."""

    app: str  # the app's name, as a message says it: "Noether"
    key: Callable[[str], str]
    menu: Callable[[tuple[str, ...], Start], str]
    check: Callable[[str], str]
    pages: frozenset[str]  # what `start.pages` may hold
    soft: Callable[[str, str], str] | None = None  # None: the device has no soft keyboard
    taps: frozenset[str] | None = None  # None: what may be tapped is left to the route's play
    points: bool = False  # whether a lesson may tap the graph (`point`)
    # what is wrong with `start.data`, the functions a lesson starts with ("" for nothing)
    data: Callable[[tuple[tuple[str, str], ...]], str] | None = None


class Runner(Protocol):
    """A lesson open on a device, as the route-running tests and Show me drive it."""

    @property
    def session(self) -> Session: ...

    def perform(self, act: Act) -> None: ...

    def result(self) -> str | None: ...

    def same_value(self, got: str, expected: str) -> bool: ...


def _name(number: int, lesson: Lesson) -> str:
    return f"Lesson {number} ({lesson.title})"


def _act_problem(act: Act, start: Start, vocabulary: Vocabulary) -> str:
    """What is wrong with `act` for this device ("" for nothing)."""
    app, problem = vocabulary.app, ""
    match act:
        case Key(name):
            problem = vocabulary.key(name)
        case Soft(tab, label) if vocabulary.soft is None:
            problem = f"{app} has no soft keyboard, so 'soft' cannot be used"
        case Soft(tab, label) if vocabulary.soft is not None:
            problem = vocabulary.soft(tab, label)
        case Menu(path):
            problem = vocabulary.menu(path, start)
        case Tap(target) if vocabulary.taps is not None and target not in vocabulary.taps:
            named = ", ".join(sorted(vocabulary.taps))
            problem = f"there is nothing named {target!r} to tap (one of {named})"
        case Point() if not vocabulary.points:
            problem = f"{app}'s lessons cannot tap the graph yet"
        case _:
            pass
    return problem


def check_lesson(number: int, lesson: Lesson, vocabulary: Vocabulary) -> list[str]:
    """Every name in `lesson` that the device does not have, a message each."""
    where = _name(number, lesson)
    problems: list[str] = []
    pages = sorted(vocabulary.pages)
    for page in lesson.start.pages:
        if page not in vocabulary.pages:
            problems.append(f"{where}, start: {vocabulary.app} has no page {page!r} (one of "
                            f"{', '.join(pages)})")  # fmt: skip
    if vocabulary.data is not None and lesson.start.data:
        problem = vocabulary.data(lesson.start.data)
        if problem:
            problems.append(f"{where}, start: {problem}")
    for at, step in enumerate(lesson.steps, 1):
        for act in step.do:
            problem = _act_problem(act, lesson.start, vocabulary)
            if problem:
                problems.append(f"{where}, step {at}: {problem}")
        if isinstance(step.done, Holds):
            problem = vocabulary.check(step.done.check)
            if problem:
                problems.append(f"{where}, step {at}: {problem}")
        if isinstance(step.done, Result) and not step.expect:
            problems.append(f"{where}, step {at}: a 'result' step needs 'expect', the screen "
                            "the student should then see")  # fmt: skip
    problems += _challenge_problems(where, lesson.challenge, lesson.start, vocabulary)
    return problems


def _challenge_problems(
    where: str, challenge: Challenge, start: Start, vocabulary: Vocabulary
) -> list[str]:
    problems: list[str] = []
    problem = vocabulary.check(challenge.check)
    if problem:
        problems.append(f"{where}, challenge: {problem}")
    if not challenge.answer:
        problems.append(f"{where}, challenge: 'answer' is empty (the model answer proves the "
                        "check can be passed)")  # fmt: skip
    for at, act in enumerate(challenge.answer, 1):
        problem = _act_problem(act, start, vocabulary)
        if problem:
            problems.append(f"{where}, challenge, answer act {at}: {problem}")
    return problems


def check_tutorial(
    lessons: Sequence[Lesson],
    vocabulary: Vocabulary,
    play: Callable[[Lesson], str] | None = None,
) -> list[str]:
    """Everything wrong with `lessons` on this device, a plain message each ([] when they are
    fine). With `play`, each lesson whose names are all the device's is also played."""
    problems: list[str] = []
    for number, lesson in enumerate(lessons, 1):
        found = check_lesson(number, lesson, vocabulary)
        if not found and play is not None:
            played = play(lesson)
            found = [f"{_name(number, lesson)}, {played}"] if played else []
        problems += found
    return problems


def play_route(
    lesson: Lesson,
    open_run: Callable[[Mode], Runner],
    settle: Callable[[Runner], None] = lambda run: None,
) -> str:
    """Play `lesson` as Show me does, then its challenge's model answer in Test me: "" when every
    step finishes on its route with the screen it states and the answer passes the check, else
    what went wrong first ("step 3: ..."). `settle` lets answers and queued work arrive after
    each act."""
    problem = _play_steps(lesson, open_run(Mode.GUIDE), settle)
    return problem or _play_challenge(lesson, open_run(Mode.TEST), settle)


def _play_steps(lesson: Lesson, run: Runner, settle: Callable[[Runner], None]) -> str:
    for at, step in enumerate(lesson.steps, 1):
        if run.session.step != at - 1:
            return f"step {at - 1}: the step does not finish when its route is followed"
        for act in step.do:
            try:
                run.perform(act)
            except (LookupError, ValueError, AssertionError) as error:
                return f"step {at}: {error or 'this act cannot be done here'}"
            settle(run)
        if isinstance(step.done, Result) and step.expect:
            got = run.result() or ""
            if not run.same_value(got, step.expect):
                return f"step {at}: the screen shows {got!r}, not {step.expect!r}"
    if not run.session.finished:
        return f"step {run.session.step + 1}: the step does not finish when its route is followed"
    return ""


def _play_challenge(lesson: Lesson, test: Runner, settle: Callable[[Runner], None]) -> str:
    problem = ""
    try:
        if test.session.check():
            problem = "challenge: its check passes before anything is done"
        else:
            for act in lesson.challenge.answer:
                test.perform(act)
                settle(test)
            if not test.session.check():
                problem = "challenge: the model answer does not pass the check"
    except (LookupError, ValueError, AssertionError) as error:
        problem = f"challenge: {error or 'the answer cannot be done here'}"
    return problem
