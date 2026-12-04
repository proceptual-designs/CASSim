"""The Tutorials panel of the CAS devices (SDD-17 section 3): one for every app, in the order
and wording of the Scientific app's, so a student sees no difference between them.

The panel draws a `cassim.device.lessons.Session` and reports what the student chooses through
`Actions`; it holds no calculator and runs nothing itself. Its buttons take taps and clicks but
never the keyboard focus, so a computer's keys stay the calculator's.

`Frame` is the box it sits in: a fixed size, so the buttons at its foot stay where they are as the
words above them change, which the student can change by its corner grip as the Scientific app's
Tutorials box resizes. Words longer than the box scroll inside it.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.cassim_menu import MARK_FONTS
from cassim.app.press import pressable
from cassim.app.sizes import POINTER_TARGET, TOUCH_TARGET
from cassim.device.lessons import Lesson, Mode, Progress, Session, Target, Waiting, marked, unmarked

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from cassim.app.theme import Theme

WIDTH = 340  # the panel's width beside a device until its grip is dragged, in pixels
MIN_WIDTH, MAX_WIDTH = 280.0, 640.0
MIN_HEIGHT = 200.0  # beside a device
BELOW_HEIGHT = 230.0  # beneath a device (a narrow window, a phone) until its grip is dragged
MIN_BELOW = 150.0
GAP = 12  # between the device and the panel
SPEEDS = (0.5, 1.0, 1.5, 2.0)  # Show me's, as the Scientific app's
_MODES = ((Mode.GUIDE, "Guide me"), (Mode.SHOW, "Show me"), (Mode.TEST, "Test me"))
_START = {Mode.GUIDE: "Start lesson", Mode.SHOW: "Play lesson", Mode.TEST: "Start test"}
_KEYCAP_PAD = chr(0xA0)  # a no-break space each side of a key's name, inside its cap
_WORDS = re.compile(r"[A-Za-z]+( [A-Za-z]+)+")  # "RAD AUTO REAL", "No Solution": not maths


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
    "Algebra ▸ Solve"); `expected` draws a step's expected screen as the device's history draws
    maths, stacked fractions and all (None, or a None from it, for plain text)."""

    theme: Theme
    device: str  # the device's name, for "There are no tutorials for the ... yet."
    target_text: Callable[[Target], str]
    expected: Callable[[str], ft.Control | None] | None = None
    width: float = WIDTH
    compact: bool = False  # beneath the device, in a short box


def drawn_as_maths(text: str) -> bool:
    """Whether an expected screen is maths for the device to draw, rather than words the screen
    shows as they are: a status line ("RAD AUTO REAL"), a message ("No Solution") or a readout
    set out with wide spaces ("xc=1   yc=-4")."""
    return bool(text.strip()) and "  " not in text and _WORDS.fullmatch(text.strip()) is None


def keycap(theme: Theme) -> ft.TextStyle:
    """How a key's name looks in a lesson's words: bold on a key's face, as the handheld's own
    light keys (esc, tab, menu) are drawn, so it reads as a key in every theme."""
    fill, ink = theme.key_styles.get("nav", (theme.key, theme.key_text))
    return ft.TextStyle(weight=ft.FontWeight.BOLD, color=ink, bgcolor=fill)


def words(
    value: str,
    theme: Theme,
    *,
    size: float = 13,
    color: str | None = None,
    bold: bool = False,
) -> ft.Text:
    """A lesson's words, its marked key names drawn as keycaps (`cassim.device.lessons.marked`).
    A screen reader hears the words alone."""
    runs = marked(value)
    plain = unmarked(value)
    weight = ft.FontWeight.BOLD if bold else None
    if not any(run.key for run in runs):
        return ft.Text(plain, size=size, color=color, weight=weight)
    cap = keycap(theme)
    spans = [
        ft.TextSpan(f"{_KEYCAP_PAD}{run.text}{_KEYCAP_PAD}", style=cap)
        if run.key
        else ft.TextSpan(run.text)
        for run in runs
    ]
    return ft.Text(
        spans=spans,
        size=size,
        color=color,
        weight=weight,
        semantics_label=plain,
    )


def build(shown: Shown, actions: Actions, look: Look) -> ft.Control:
    """The panel's content for what is shown now: the title, the lesson and its mode at the top,
    the step's words in the middle (they scroll when they are long), and the buttons at the
    foot, where they stay."""
    theme, device, width = look.theme, look.device, look.width

    def text(value: str, *, size: float = 13, muted: bool = False, bold: bool = False) -> ft.Text:
        colour = theme.menu_hint if muted else theme.panel_text
        return words(value, theme, size=size, color=colour, bold=bold)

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
    top: list[ft.Control] = [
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
        top.append(ft.Row([text("Speed", size=12, muted=True), *speeds], spacing=4))
    body: list[ft.Control]
    foot: list[ft.Control]
    if session is None:
        body = [
            text(lesson.problem),
            text(
                "Your work is put aside during a lesson and comes back when it ends.",
                size=11,
                muted=True,
            ),
        ]
        foot = [button(_START[mode], actions.start, filled=True)]
    elif mode is Mode.TEST:
        body = [
            text("Your problem", size=12, muted=True, bold=True),
            text(lesson.challenge.problem, bold=True),
            text("Nothing is highlighted. Work it out, then check.", size=12, muted=True),
        ]
        foot = [
            button("Check my answer", actions.check, filled=True),
            button("End test", actions.stop),
        ]
    else:
        body = _step(session, actions, look, text, button)
        foot = [
            button("Back", actions.back),
            button("Restart", actions.restart),
            button("End", actions.stop),
        ]
    if shown.feedback:
        body.append(
            words(
                shown.feedback,
                theme,
                size=12,
                color=theme.success if shown.feedback_ok else theme.warning,
                bold=True,
            )
        )
    if look.compact:
        # Beneath the device the box is short: only the title stays put, the choices scroll
        # with the words, and during a lesson the locked choices give way to its name
        chosen = [text(f"{lesson.category}: {lesson.title}", size=12, muted=True)]
        body = [*(top[1:] if session is None else chosen), *body]
        top = top[:1]
    return ft.Column(
        [
            *top,
            ft.Column(body, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            ft.Row(foot, spacing=0, wrap=True),
        ],
        spacing=10,
        expand=True,
    )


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
            drawn = (
                expected(step.expect)
                if expected is not None and drawn_as_maths(step.expect)
                else None
            )
            body += [
                text("The screen should then show", size=12, muted=True),
                ft.Container(
                    ft.Row([drawn], scroll=ft.ScrollMode.AUTO)
                    if drawn is not None
                    else ft.Text(step.expect, size=13, color=theme.screen_text),
                    bgcolor=theme.screen,
                    padding=8,
                    border_radius=6,
                    width=width - 32,
                ),
            ]
    if session.hint:
        body.append(words(session.hint, theme, size=12, color=theme.warning))
    return body


# ---- the box the panel sits in ------------------------------------------------------------------


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page yet
        control.update()


class Frame:
    """The panel's box: a fixed size, which the student changes by dragging its corner grip, as
    the Scientific app's Tutorials box resizes. Beside a device the grip sets the width and the
    height (at first the column's full height, beside the handheld); beneath one, the height.
    The size chosen is kept for the visit. The device says where the box goes with `place` and
    lays itself out again by `on_resized` when a drag ends."""

    def __init__(self, on_resized: Callable[[], None]) -> None:
        self.on_resized = on_resized
        self.beside = True
        self.room_width = float(WIDTH)  # the most the box may take, from `place`
        self.room_height = 600.0
        self.chosen_width: float | None = None  # by the grip; None for the default
        self.chosen_height: float | None = None  # beside a device
        self.chosen_below: float | None = None  # beneath one
        self.box = ft.Container(visible=False, padding=16, border_radius=12)
        self.grip_icon = ft.Icon(ft.Icons.DRAG_HANDLE, size=15)
        self.grip = ft.GestureDetector(
            ft.Container(
                self.grip_icon,
                width=TOUCH_TARGET,
                height=POINTER_TARGET,
                alignment=ft.Alignment.BOTTOM_RIGHT,
                tooltip="Resize Tutorials",
            ),
            mouse_cursor=ft.MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT,
            on_pan_update=self._drag,
            on_pan_end=lambda _: self.on_resized(),
            right=0,
            bottom=0,
        )

    def place(self, *, beside: bool, width: float, height: float) -> None:
        """Where the box goes: beside the device in a column `height` tall, taking at most
        `width`; or beneath it, `width` wide and at most `height` tall."""
        self.beside = beside
        self.room_width = max(1.0, width)
        self.room_height = max(1.0, height)

    @property
    def width(self) -> float:
        if not self.beside:
            return self.room_width
        most = max(MIN_WIDTH, min(MAX_WIDTH, self.room_width))
        return max(MIN_WIDTH, min(most, self.chosen_width or WIDTH))

    @property
    def height(self) -> float:
        if self.beside:
            return max(MIN_HEIGHT, min(self.room_height, self.chosen_height or self.room_height))
        most = max(MIN_BELOW, self.room_height)
        return max(MIN_BELOW, min(most, self.chosen_below or BELOW_HEIGHT))

    def _drag(self, event: ft.DragUpdateEvent) -> None:
        if event.global_delta is not None:
            self.resize_by(event.global_delta.x, event.global_delta.y)

    def resize_by(self, across: float, down: float) -> None:
        """The grip moved: beside a device the box takes the width and height, beneath one the
        height, within the room."""
        if self.beside:
            self.chosen_width = self.width + across
            self.chosen_height = self.height + down
        else:
            self.chosen_below = self.height + down
        self.box.width, self.box.height = self.width, self.height
        _safe_update(self.box)

    def fill(self, content: ft.Control, theme: Theme) -> None:
        """Put the panel's content in the box at its size, with the grip at its corner."""
        self.grip_icon.color = theme.menu_hint
        self.box.content = ft.Stack([content, self.grip], expand=True)
        self.box.bgcolor = theme.home_card
        self.box.border = ft.Border.all(1, theme.chip_edge)
        self.box.width, self.box.height = self.width, self.height
