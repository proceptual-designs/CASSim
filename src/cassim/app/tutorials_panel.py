"""The Tutorials panel of the CAS devices (SDD-17 section 3): one for every app, in the order
and wording of the Scientific app's, so a student sees no difference between them.

The panel draws a `cassim.device.lessons.Session` and reports what the student chooses through
`Actions`; it holds no calculator and runs nothing itself. Its buttons take taps and clicks but
never the keyboard focus, so a computer's keys stay the calculator's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.cassim_menu import MARK_FONTS
from cassim.app.press import pressable
from cassim.device.lessons import Lesson, Mode, Progress, Session, Target, Waiting

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from cassim.app.theme import Theme

WIDTH = 340  # the panel's width beside a device, in pixels
SPEEDS = (0.5, 1.0, 1.5, 2.0)  # Show me's, as the Scientific app's
_MODES = ((Mode.GUIDE, "Guide me"), (Mode.SHOW, "Show me"), (Mode.TEST, "Test me"))
_START = {Mode.GUIDE: "Start lesson", Mode.SHOW: "Play lesson", Mode.TEST: "Start test"}


@dataclass(frozen=True)
class Actions:
    """What the panel asks the device to do."""

    pick: Callable[[str], None]  # another lesson, by id
    mode: Callable[[Mode], None]
    speed: Callable[[float], None]
    start: Callable[[], None]
    stop: Callable[[], None]  # End, and End test
    back: Callable[[], None]
    restart: Callable[[], None]
    check: Callable[[], None]  # Test me's Check my answer
    go_on: Callable[[], None]  # past a result that differs from the lesson's
    close: Callable[[], None]  # hide the panel


@dataclass
class Shown:
    """What the panel shows now. The device keeps it and calls `build` again when it changes."""

    lessons: Sequence[Lesson]
    progress: Progress
    session: Session | None = None
    feedback: str = ""
    feedback_ok: bool = False


def lesson_shown(shown: Shown) -> Lesson | None:
    """The lesson the picker is on: the open one, else the first."""
    by_id = {lesson.id: lesson for lesson in shown.lessons}
    return by_id.get(shown.progress.lesson) or next(iter(shown.lessons), None)


@dataclass(frozen=True)
class Look:
    """How a device wants the panel drawn. `target_text` words what glows ("menu",
    "Algebra ▸ Solve"); `expected` draws a step's expected screen as the device draws maths
    (plain text if None)."""

    theme: Theme
    device: str  # the device's name, for "There are no tutorials for the ... yet."
    target_text: Callable[[Target], str]
    expected: Callable[[str], ft.Control] | None = None
    width: float = WIDTH


def build(shown: Shown, actions: Actions, look: Look) -> ft.Control:
    """The panel's content for what is shown now."""
    theme, device, width = look.theme, look.device, look.width

    def text(value: str, *, size: float = 13, muted: bool = False, bold: bool = False) -> ft.Text:
        return ft.Text(
            value,
            size=size,
            color=theme.menu_hint if muted else theme.panel_text,
            weight=ft.FontWeight.BOLD if bold else None,
        )

    def button(label: str, action: Callable[[], None], *, filled: bool = False) -> ft.Control:
        box = ft.Container(
            ft.Text(label, size=13, color=theme.accent_text if filled else theme.panel_accent),
            bgcolor=theme.accent if filled else None,
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=14 if filled else 8, vertical=7),
        )
        return ft.Semantics(content=pressable(box, action), label=label, button=True)

    def chip(label: str, action: Callable[[], None], *, on: bool, locked: bool) -> ft.Control:
        box = ft.Container(
            ft.Text(label, size=12, color=theme.background if on else theme.panel_text),
            bgcolor=theme.panel_accent if on else None,
            border=ft.Border.all(1, theme.panel_accent),
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            opacity=0.5 if locked else 1.0,
        )
        if locked:  # another mode cannot be chosen during a lesson
            return ft.Semantics(content=box, label=label, button=True, disabled=True)
        return ft.Semantics(content=pressable(box, action), label=label, button=True, selected=on)

    lessons, progress, session = shown.lessons, shown.progress, shown.session
    lesson = lesson_shown(shown)
    title = ft.Row(
        [
            ft.Icon(ft.Icons.SCHOOL_OUTLINED, size=18, color=theme.panel_accent),
            text("Tutorials", size=15, bold=True),
            ft.Container(expand=True),
            text(
                f"{sum(item.id in progress.finished for item in lessons)} of {len(lessons)} done",
                size=11,
                muted=True,
            ),
            ft.Semantics(
                content=pressable(
                    ft.Container(
                        ft.Icon(ft.Icons.CLOSE, size=16, color=theme.menu_hint),
                        padding=8,
                        tooltip="Hide the tutorials",
                    ),
                    actions.close,
                ),
                label="Hide the tutorials",
                button=True,
            ),
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    if lesson is None:
        return ft.Column(
            [title, text(f"There are no tutorials for the {device} yet.", muted=True)],
            spacing=10,
            tight=True,
        )
    picker = ft.Dropdown(
        value=lesson.id,
        options=[
            ft.DropdownOption(
                key=item.id,
                text=("✓ " if item.id in progress.finished else "")
                + f"{item.category}: {item.title}",
                style=ft.ButtonStyle(text_style=ft.TextStyle(font_family_fallback=MARK_FONTS)),
            )
            for item in lessons
        ],
        on_select=lambda event: actions.pick(str(event.control.value or "")),
        width=width - 32,
        dense=True,
        disabled=session is not None,
        text_style=ft.TextStyle(color=theme.panel_text, size=13, font_family_fallback=MARK_FONTS),
    )
    mode = session.mode if session is not None else progress.mode
    controls: list[ft.Control] = [
        title,
        picker,
        ft.Row(
            [
                chip(
                    label,
                    lambda m=m: actions.mode(m),
                    on=m is mode,
                    locked=session is not None and m is not mode,
                )
                for m, label in _MODES
            ],
            spacing=6,
        ),
    ]
    if mode is Mode.SHOW:
        speeds = [
            chip(f"{s:g}×", lambda s=s: actions.speed(s), on=s == progress.speed, locked=False)
            for s in SPEEDS
        ]
        controls.append(ft.Row([text("Speed", size=12, muted=True), *speeds], spacing=4))
    if session is None:
        controls += [
            text(lesson.problem),
            ft.Row([button(_START[mode], actions.start, filled=True)]),
            text(
                "Your work is put aside during a lesson and comes back when it ends.",
                size=11,
                muted=True,
            ),
        ]
    elif mode is Mode.TEST:
        controls += [
            text("Your problem", size=12, muted=True, bold=True),
            text(lesson.challenge.problem, bold=True),
            text("Nothing is highlighted. Work it out, then check.", size=12, muted=True),
            ft.Row(
                [
                    button("Check my answer", actions.check, filled=True),
                    button("End test", actions.stop),
                ]
            ),
        ]
    else:
        controls += _step(session, actions, look, text, button)
    if shown.feedback:
        controls.append(
            ft.Text(
                shown.feedback,
                size=12,
                color=theme.success if shown.feedback_ok else theme.warning,
                weight=ft.FontWeight.W_600,
            )
        )
    return ft.Column(controls, spacing=10, tight=True)


def _step(
    session: Session,
    actions: Actions,
    look: Look,
    text: Callable[..., ft.Text],
    button: Callable[..., ft.Control],
) -> list[ft.Control]:
    """A lesson in Guide me or Show me: the step, why, what glows, what the screen should show."""
    theme, target_text, expected, width = look.theme, look.target_text, look.expected, look.width
    total = len(session.lesson.steps)
    step = session.current
    body: list[ft.Control]
    if step is None:
        body = [text("Lesson complete", size=15, bold=True), text("All steps done.")]
    else:
        body = [
            text(f"Step {session.step + 1} of {total}", size=12, muted=True),
            text(step.say, size=14, bold=True),
        ]
        if step.why:
            body.append(text(step.why, size=12, muted=True))
        target = session.target()
        if target is not None:
            body.append(
                ft.Row(
                    [
                        text("Next", size=12, muted=True),
                        ft.Container(
                            ft.Text(
                                target_text(target),
                                size=13,
                                color=theme.panel_accent,
                                weight=ft.FontWeight.BOLD,
                            ),
                            border=ft.Border.all(1.5, theme.panel_accent),
                            border_radius=6,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                        ),
                    ]
                )
            )
        if session.waiting is Waiting.RESULT:
            body.append(text("Calculating…", size=12, muted=True))
        if session.waiting is Waiting.DIFFERS:
            body += [
                ft.Text("CASSim gave a different answer here.", size=12, color=theme.warning),
                ft.Row([button("Go on", actions.go_on)]),
            ]
        if step.expect:
            drawn = expected(step.expect) if expected is not None else None
            body += [
                text("The screen should then show", size=12, muted=True),
                ft.Container(
                    drawn or ft.Text(step.expect, size=13, color=theme.screen_text),
                    bgcolor=theme.screen,
                    padding=8,
                    border_radius=6,
                    width=width - 32,
                ),
            ]
    if session.hint:
        body.append(ft.Text(session.hint, size=12, color=theme.warning))
    body.append(
        ft.Row(
            [
                button("Back", actions.back),
                button("Restart", actions.restart),
                button("End", actions.stop),
            ],
            spacing=0,
            wrap=True,
        )
    )
    return body
