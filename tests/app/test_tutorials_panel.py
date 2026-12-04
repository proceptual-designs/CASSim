# Requirements traced here: FR-FX-TUT-004, FR-FX-TUT-005
"""The shared Tutorials panel (SDD-17 section 3): what it shows for a session, and what its
buttons ask for."""

from __future__ import annotations

from typing import Any

import flet as ft

from cassim.app import tutorials_panel as panel
from cassim.app.theme import DARK
from cassim.device import lessons as L
from cassim.device.lessons import Key, Mode, Session, Step, Type


class Calc:
    line = ""
    answer: str | None = None

    def entry(self) -> str:
        return self.line

    def same_entry(self, got: str, wanted: str) -> bool:
        return L.same_entry(got, wanted)

    def after_cursor(self) -> str:
        return ""

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        return L.typed_so_far(got, wanted, after)

    def result(self) -> str | None:
        return self.answer

    def same_value(self, got: str, expected: str) -> bool:
        return got == expected

    def holds(self, check: str) -> bool:
        return False

    def harmless(self, act: L.Act) -> bool:
        return False

    def types(self, act: L.Act) -> bool:
        return isinstance(act, Type)


def lesson(ident: str, title: str) -> L.Lesson:
    return L.Lesson(
        ident,
        title,
        "Getting started",
        ("methods",),
        "Work out 1 + 2.",
        L.Start(),
        (
            Step("Type the sum.", (Type("1+2"),), L.Entry("1+2"), why="It is the entry."),
            Step("Press enter.", (Key("enter"),), L.Result("3"), expect="3"),
        ),
        L.Challenge("Work out 2 + 5.", "seven"),
    )


LESSONS = (lesson("first", "A first calculation"), lesson("second", "Fix a mistake"))


def texts(control: object) -> list[str]:
    found = []
    if isinstance(control, ft.Text) and isinstance(control.value, str):
        found.append(control.value)
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.extend(texts(item))
    return found


def buttons(control: object) -> dict[str, Any]:
    """Each button by its label: the tap handler, or None for one that cannot be pressed."""
    found: dict[str, Any] = {}
    if isinstance(control, ft.Semantics) and control.button:
        inner = control.content
        found[str(control.label)] = inner.on_tap if isinstance(inner, ft.GestureDetector) else None
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child] if child is not None else []:
            found.update(buttons(item))
    return found


def built(shown: panel.Shown, calls: list[object] | None = None) -> ft.Control:
    log = calls if calls is not None else []

    def said(name: str) -> Any:
        return lambda *args: log.append((name, *args))

    actions = panel.Actions(
        pick=said("pick"),
        mode=said("mode"),
        speed=said("speed"),
        start=lambda: log.append("start"),
        stop=lambda: log.append("stop"),
        back=lambda: log.append("back"),
        restart=lambda: log.append("restart"),
        check=lambda: log.append("check"),
        go_on=lambda: log.append("go on"),
        close=lambda: log.append("close"),
    )
    look = panel.Look(
        DARK,
        "ClassPad",
        lambda target: target.char or str(getattr(target.act, "name", target.act)),
    )
    return panel.build(shown, actions, look)


def test_before_a_lesson_it_offers_the_lessons_the_modes_and_a_start() -> None:
    calls: list[object] = []
    shown = panel.Shown(LESSONS, L.Progress(finished={"second"}))
    view = built(shown, calls)
    said = texts(view)
    assert said[:2] == ["Tutorials", "1 of 2 done"]
    assert said[2:5] == ["Guide me", "Show me", "Test me"]
    assert "Work out 1 + 2." in said
    assert "Start lesson" in said
    picker = next(c for c in view.controls if isinstance(c, ft.Dropdown))  # ty: ignore[unresolved-attribute]
    assert [option.text for option in picker.options] == [
        "Getting started: A first calculation",
        "✓ Getting started: Fix a mistake",
    ]
    found = buttons(view)
    found["Show me"](None)
    found["Start lesson"](None)
    found["Hide the tutorials"](None)
    assert calls == [("mode", Mode.SHOW), "start", "close"]


def test_show_me_has_its_speeds_and_test_me_its_own_start() -> None:
    view = built(panel.Shown(LESSONS, L.Progress(mode=Mode.SHOW, speed=1.5)))
    assert {"Speed", "0.5×", "1×", "1.5×", "2×", "Play lesson"} <= set(texts(view))
    assert "Start test" in texts(built(panel.Shown(LESSONS, L.Progress(mode=Mode.TEST))))


def test_a_step_shows_what_to_do_why_what_is_next_and_the_expected_screen() -> None:
    """FR-FX-TUT-004, for the CAS devices."""
    calc = Calc()
    session = Session(LESSONS[0], calc)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    said = texts(built(shown))
    assert said[5:10] == ["Step 1 of 2", "Type the sum.", "It is the entry.", "Next", "1"]
    found = buttons(built(shown))
    assert found["Show me"] is None  # the mode is fixed in a lesson
    assert found["Test me"] is None
    calc.line = "1+2"
    session.settled()
    said = texts(built(shown))
    assert said[5:9] == ["Step 2 of 2", "Press enter.", "Next", "enter"]
    assert said[9:11] == ["The screen should then show", "3"]
    session.allow(Key("9"))
    assert "Press enter." in texts(built(shown))[11:]  # the hint, under the step
    calls: list[object] = []
    found = buttons(built(shown, calls))
    for label in ("Back", "Restart", "End"):
        found[label](None)
    assert calls == ["back", "restart", "stop"]


def test_a_wait_a_different_answer_and_the_end_are_said() -> None:
    calc = Calc()
    calc.line = "1+2"
    session = Session(LESSONS[0], calc)
    session.settled()
    session.acted(Key("enter"), session.allow(Key("enter")))
    shown = panel.Shown(LESSONS, L.Progress(lesson="first"), session)
    assert "Calculating…" in texts(built(shown))
    calc.answer = "4"
    session.settled()
    calls: list[object] = []
    view = built(shown, calls)
    assert "CASSim gave a different answer here." in texts(view)
    buttons(view)["Go on"](None)
    assert calls == ["go on"]
    session.go_on()
    assert "Lesson complete" in texts(built(shown))


def test_test_me_shows_the_problem_and_feedback() -> None:
    """FR-FX-TUT-005: no steps and nothing highlighted, a problem and a check."""
    session = Session(LESSONS[0], Calc(), Mode.TEST)
    shown = panel.Shown(LESSONS, L.Progress(lesson="first", mode=Mode.TEST), session)
    shown.feedback = "Not yet: the answer should be 7."
    calls: list[object] = []
    view = built(shown, calls)
    said = texts(view)
    assert "Work out 2 + 5." in said
    assert "Step 1 of 2" not in said
    assert said[-1] == "Not yet: the answer should be 7."
    found = buttons(view)
    found["Check my answer"](None)
    found["End test"](None)
    assert calls == ["check", "stop"]


def test_a_device_with_no_lessons_says_so() -> None:
    said = texts(built(panel.Shown((), L.Progress())))
    assert said == ["Tutorials", "0 of 0 done", "There are no tutorials for the ClassPad yet."]
