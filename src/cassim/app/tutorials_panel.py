"""The Tutorials panel of the CAS devices (SDD-17 section 3): one for every app, in the order
and wording of the Scientific app's, so a student sees no difference between them.

The panel draws a `cassim.device.lessons.Session` and reports what the student chooses through
`Actions`; it holds no calculator and runs nothing itself. Its buttons take taps and clicks but
never the keyboard focus, so a computer's keys stay the calculator's.

`Frame` is the box it sits in: a fixed size, so the buttons at its foot stay where they are as the
words above them change, which the student can change by its corner grip as the Scientific app's
Tutorials box resizes. Words longer than the box scroll inside it; over a device each new step
opens scrolled to its "Step n of m" (`STEP_KEY`), so the lesson's name above it gives way to the
step and what the screen should show.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, cast

import flet as ft

from cassim.app.cassim_menu import MARK_FONTS, menu_over
from cassim.app.my_tutorials import GROUP, is_mine
from cassim.app.press import pressable
from cassim.app.sizes import POINTER_TARGET, TOUCH_TARGET
from cassim.device.lessons import (
    ALL_TOPICS,
    Key,
    Lesson,
    Mode,
    Progress,
    Session,
    Soft,
    Target,
    Type,
    Waiting,
    in_topic,
    marked,
    topics_in,
    unmarked,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Sequence

    from cassim.app.theme import Theme


LINE_LABEL = 16  # characters of the line being typed that the tab has room for
WIDTH = 340  # the panel's width beside a device until its grip is dragged, in pixels
MIN_WIDTH, MAX_WIDTH = 280.0, 640.0
MIN_HEIGHT = 200.0  # beside a device
OVER_WIDTH = 420.0  # the most the box takes over a device (a narrow window, a phone)
MIN_OVER = 240.0  # over a device: the least height, when its screen is shorter
GAP = 12  # between the device and the panel
HINT_SECONDS = 3.0  # how long the tucked tab shows a refused act's hint
PULSE_SECONDS = 0.22  # the tab's one pulse when a step or the lesson is done while it is tucked
PULSE_SCALE = 1.06
SPEEDS = (0.5, 1.0, 1.5, 2.0)  # Show me's, as the Scientific app's
# The "Step n of m" line in the words: over a device a new step scrolls it to the box's top (a
# Pixel 6, 2026-12-17: a step with a long why opened with what the screen should show cut in half)
STEP_KEY = "lesson-step"
# A new step's words scroll to it once its start has been drawn: the redraws as a lesson starts
# (the engine's answers) replace the words, so the scroll waits for them to settle, goes to the
# words on the page then, and goes again if a redraw replaced them while it was on its way
SCROLL_SETTLE = 0.25  # seconds
SCROLL_TRIES = 12  # 3 s of a phone's redraws as a lesson starts; then the next redraw tries
SCROLL_WAIT = 2.0  # seconds the client has to answer a scroll
_MODES = ((Mode.GUIDE, "Guide me"), (Mode.SHOW, "Show me"), (Mode.TEST, "Test me"))
_START = {Mode.GUIDE: "Start lesson", Mode.SHOW: "Play lesson", Mode.TEST: "Start test"}
_KEYCAP_PAD = chr(0xA0)  # a no-break space each side of a key's name, inside its cap
_KEYCAP_APART = chr(0x2009)  # a thin space between two caps with nothing between them
# A line holding keycaps is this many times the text's size tall, while each cap's face stays
# one size tall, so the caps of two lines never touch ("▲" over "enter" in Fix a mistake almost
# merged at 1.2, Simon 2026-12-05). Both scale with the text, so this holds at any text scale.
KEYCAP_LINE = 1.75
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
    tuck: Callable[[], None] | None = None  # over a device: slide the box out to its tab
    # The ⋯ menu (decision 0050): Import tutorial…, and Remove this tutorial for an imported one
    import_tutorial: Callable[[], None] | None = None
    remove: Callable[[str], None] | None = None  # by lesson id
    topic: Callable[[str], None] | None = None  # the topic chosen ("" for All topics)


class Followed(Protocol):
    """What the box over a device reads of the lesson open: a `Session`, or a device's own
    session seen through these three (the Scientific app's)."""

    @property
    def step(self) -> int: ...  # the step being done; the number of steps when finished

    @property
    def finished(self) -> bool: ...

    @property
    def mode(self) -> Mode: ...


@dataclass
class Shown:
    """What the panel shows now. The device keeps it and calls `build` again when it changes."""

    lessons: Sequence[Lesson]
    progress: Progress
    session: Session | None = None
    feedback: str = ""
    feedback_ok: bool = False


def listed(shown: Shown) -> tuple[Lesson, ...]:
    """The lessons the picker lists: the chosen topic's, or every lesson for All topics."""
    return in_topic(shown.lessons, shown.progress.topic)


CHIP_LABEL = 18  # the most of a menu item's label the Next chip shows (Simon, 2026-12-16)


def short_label(label: str, room: int = CHIP_LABEL) -> str:
    """A menu item's label for the Next chip, which must fit a phone: no trailing `…` (the
    dialog it opens is no news), and a long label cut short with one, after a whole word
    where that keeps at least half of it (`Complex number…`, not `Complex number to…`:
    Pixel 6, 2026-12-17)."""
    label = label.removesuffix("…").rstrip()
    if len(label) <= room:
        return label
    cut = label[: room - 1]
    if label[room - 1] != " ":  # the cut falls inside a word
        space = cut.rfind(" ")
        if space >= room // 2:
            cut = cut[:space]
    return cut.rstrip() + "…"


def lesson_shown(shown: Shown) -> Lesson | None:
    """The lesson the picker is on: the open one, else the first of the topic chosen."""
    lessons = listed(shown)
    by_id = {lesson.id: lesson for lesson in lessons}
    return by_id.get(shown.progress.lesson) or next(iter(lessons), None)


def choose_topic(shown: Shown, topic: str) -> None:
    """The student chose a topic ("" for All topics): the lesson open stays if it is in the
    topic, else the topic's first lesson is picked. A topic with no lessons here is All topics."""
    progress = shown.progress
    progress.topic = topic if topic in topics_in(shown.lessons) else ""
    lesson = lesson_shown(shown)
    if lesson is not None:
        progress.lesson = lesson.id


def show_lesson(shown: Shown, lesson_id: str) -> None:
    """Pick a lesson the student did not pick from the list (one just imported): the topic goes
    back to All topics when the lesson is not in the one chosen, so the picker can show it."""
    progress = shown.progress
    progress.lesson = lesson_id
    if all(lesson.id != lesson_id for lesson in listed(shown)):
        progress.topic = ""


def topic_picker(shown: Shown, actions: Actions, theme: Theme, width: float) -> ft.Control | None:
    """The topic choice above the lesson picker: All topics, then each topic that has lessons
    here. None when the device offers no choice or every lesson has one topic."""
    choose = actions.topic
    topics = topics_in(shown.lessons)
    if choose is None or len(topics) < 2:  # noqa: PLR2004 (one topic is no choice)
        return None
    chosen = shown.progress.topic if shown.progress.topic in topics else ""
    return ft.Dropdown(
        value=chosen or ALL_TOPICS,
        options=[ft.DropdownOption(key=topic, text=topic) for topic in (ALL_TOPICS, *topics)],
        on_select=lambda event: choose(
            "" if event.control.value in (None, ALL_TOPICS) else str(event.control.value)
        ),
        width=width,
        dense=True,
        disabled=shown.session is not None,
        leading_icon=ft.Icon(ft.Icons.FILTER_LIST, size=16, color=theme.menu_hint),
        tooltip="Topic",
        text_style=ft.TextStyle(color=theme.panel_text, size=13),
        data="topic",
    )


@dataclass(frozen=True)
class CodeLook:
    """How a device's code editor draws code: its font, and `colours` splits code into pieces,
    each with its colour."""

    font: str
    colours: Callable[[str], list[tuple[str, str]]]


@dataclass(frozen=True)
class Look:
    """How a device wants the panel drawn. `target_text` words what glows ("menu",
    "Algebra ▸ Solve"); `expected` draws a step's expected screen as the device's history draws
    maths, stacked fractions and all (None, or a None from it, for plain text)."""

    theme: Theme
    device: str  # the device's name, for "There are no tutorials for ... yet."
    target_text: Callable[[Target], str]
    expected: Callable[[str], ft.Control | None] | None = None
    width: float = WIDTH
    compact: bool = False  # over the device, in a short box
    text_scale: float = 1.0  # Appearance > Text size (SDD-15 section 7.4): the words' scale
    code: CodeLook | None = None  # code to type, as the device's code editor draws it


def option_text(lesson: Lesson, finished: bool) -> str:
    """A lesson in the picker: its topic and title, an imported one under My tutorials too."""
    group = f"{GROUP} · {lesson.topic}" if is_mine(lesson.id) else lesson.topic
    return ("✓ " if finished else "") + f"{group}: {lesson.title}"


def more_menu(shown: Shown, actions: Actions, theme: Theme) -> ft.Control | None:
    """The panel's ⋯ menu: Import tutorial…, and Remove this tutorial (greyed unless the lesson
    on show is an imported one). Both are greyed during a lesson. None when the device offers
    neither."""
    if actions.import_tutorial is None:
        return None
    lesson = lesson_shown(shown)
    busy = shown.session is not None
    importing = actions.import_tutorial
    removing = actions.remove
    mine = lesson is not None and is_mine(lesson.id) and removing is not None

    def remove() -> None:
        if lesson is not None and removing is not None:
            removing(lesson.id)

    items = [
        ("Import tutorial…", importing, not busy),
        ("Remove this tutorial", remove, mine and not busy),
    ]
    menu = ft.SubmenuButton(  # not a popup: Back closes it (SDD-15 section 8.5)
        tooltip="More",
        controls=[
            ft.MenuItemButton(
                content=ft.Text(label, size=14),
                on_click=(lambda _, action=action: action()) if enabled else None,  # None: greyed
                data=label,
            )
            for label, action, enabled in items
        ],
    )
    face = ft.Container(ft.Icon(ft.Icons.MORE_HORIZ, size=18, color=theme.menu_hint), padding=8)
    return menu_over(face, menu, "More")


def drawn_as_maths(text: str) -> bool:
    """Whether an expected screen is maths for the device to draw, rather than words the screen
    shows as they are: a status line ("RAD AUTO REAL"), a message ("No Solution") or a readout
    set out with wide spaces ("xc=1   yc=-4")."""
    return bool(text.strip()) and "  " not in text and _WORDS.fullmatch(text.strip()) is None


def keycap(theme: Theme) -> ft.TextStyle:
    """How a key's name looks in a lesson's words: bold on a key's face, as the handheld's own
    light keys (esc, tab, menu) are drawn, so it reads as a key in every theme. Its face is one
    line of text tall (`height=1`), inside a taller line (`KEYCAP_LINE`)."""
    fill, ink = theme.key_styles.get("nav", (theme.key, theme.key_text))
    return ft.TextStyle(weight=ft.FontWeight.BOLD, color=ink, bgcolor=fill, height=1.0)


def code_spans(code: str, theme: Theme, look: CodeLook | None = None) -> list[ft.TextSpan]:
    """Code to type, as a code editor shows it: on the editor's background, in the device's
    font and colours when it gives them (`Look.code`, else monospaced in the text colour), never
    bold, with a little room each side."""
    pieces = look.colours(code) if look is not None else [(code, theme.panel_text)]
    font = look.font if look is not None else "monospace"

    def style(colour: str) -> ft.TextStyle:
        return ft.TextStyle(
            font_family=font,
            color=colour,
            bgcolor=theme.code_background,
            weight=ft.FontWeight.NORMAL,
        )

    edge = ft.TextSpan(_KEYCAP_PAD, style=style(theme.panel_text))
    return [edge, *(ft.TextSpan(text, style=style(colour)) for text, colour in pieces), edge]


def words(
    value: str,
    look: Theme | Look,
    *,
    size: float = 13,
    color: str | None = None,
    bold: bool = False,
) -> ft.Text:
    """A lesson's words, its marked key names drawn as keycaps and its marked code as the code
    editor shows code (`cassim.device.lessons.marked`), in the device's code colours when `look`
    is the panel's `Look`. A screen reader hears the words alone."""
    theme, code = (look.theme, look.code) if isinstance(look, Look) else (look, None)
    runs = marked(value)
    plain = unmarked(value)
    weight = ft.FontWeight.BOLD if bold else None
    if not any(run.key or run.code for run in runs):
        return ft.Text(plain, size=size, color=color, weight=weight)
    cap = keycap(theme)
    spans: list[ft.TextSpan] = []
    for at, run in enumerate(runs):
        if run.key and at and runs[at - 1].key:  # two caps side by side: a gap between
            spans.append(ft.TextSpan(_KEYCAP_APART))
        if run.code:
            spans += code_spans(run.text, theme, code)
        else:
            spans.append(
                ft.TextSpan(f"{_KEYCAP_PAD}{run.text}{_KEYCAP_PAD}", style=cap)
                if run.key
                else ft.TextSpan(run.text)
            )
    return ft.Text(
        spans=spans,
        size=size,
        color=color,
        weight=weight,
        style=ft.TextStyle(height=KEYCAP_LINE),
        semantics_label=plain,
    )


def build(shown: Shown, actions: Actions, look: Look) -> ft.Control:
    """The panel's content for what is shown now: the title, the lesson and its mode at the top,
    the step's words in the middle (they scroll when they are long), and the buttons at the
    foot, where they stay."""
    theme, device, width = look.theme, look.device, look.width
    scale = look.text_scale

    def text(value: str, *, size: float = 13, muted: bool = False, bold: bool = False) -> ft.Text:
        colour = theme.menu_hint if muted else theme.panel_text
        return words(value, look, size=size * scale, color=colour, bold=bold)

    def button(label: str, action: Callable[[], None], *, filled: bool = False) -> ft.Control:
        box = ft.Container(
            ft.Text(
                label, size=13 * scale, color=theme.accent_text if filled else theme.panel_accent
            ),
            bgcolor=theme.accent if filled else None,
            border_radius=16,
            padding=ft.Padding.symmetric(horizontal=14 if filled else 8, vertical=7),
        )
        return ft.Semantics(content=pressable(box, action), label=label, button=True)

    def chip(label: str, action: Callable[[], None], *, on: bool, locked: bool) -> ft.Control:
        box = ft.Container(
            ft.Text(label, size=12 * scale, color=theme.background if on else theme.panel_text),
            bgcolor=theme.panel_accent if on else None,
            border=ft.Border.all(1, theme.panel_accent),
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            opacity=0.5 if locked else 1.0,
        )
        if locked:  # another mode cannot be chosen during a lesson
            return ft.Semantics(content=box, label=label, button=True, disabled=True)
        return ft.Semantics(content=pressable(box, action), label=label, button=True, selected=on)

    lessons, progress, session = listed(shown), shown.progress, shown.session
    lesson = lesson_shown(shown)
    tuck = (
        [
            ft.Semantics(
                content=pressable(
                    ft.Container(
                        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=theme.panel_accent),
                        padding=6,
                        tooltip="Show the calculator's screen",
                    ),
                    actions.tuck,
                ),
                label="Show the calculator's screen",
                button=True,
            )
        ]
        if actions.tuck is not None and look.compact
        else [ft.Icon(ft.Icons.SCHOOL_OUTLINED, size=18, color=theme.panel_accent)]
    )
    more = more_menu(shown, actions, theme)
    title = ft.Row(
        [
            *tuck,
            text("Tutorials", size=15, bold=True),
            ft.Container(expand=True),
            text(
                f"{sum(item.id in progress.finished for item in lessons)} of {len(lessons)} done",
                size=11,
                muted=True,
            ),
            *([more] if more is not None else []),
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
            [title, text(f"There are no tutorials for {device} yet.", muted=True)],
            spacing=10,
            tight=True,
        )
    picker = ft.Dropdown(
        value=lesson.id,
        options=[
            ft.DropdownOption(
                key=item.id,
                text=option_text(item, item.id in progress.finished),
                style=ft.ButtonStyle(text_style=ft.TextStyle(font_family_fallback=MARK_FONTS)),
            )
            for item in lessons
        ],
        on_select=lambda event: actions.pick(str(event.control.value or "")),
        width=width - 32,
        dense=True,
        disabled=session is not None,
        text_style=ft.TextStyle(
            color=theme.panel_text, size=13 * scale, font_family_fallback=MARK_FONTS
        ),
    )
    topics = topic_picker(shown, actions, theme, width - 32)
    mode = session.mode if session is not None else progress.mode
    top: list[ft.Control] = [
        title,
        *([topics] if topics is not None else []),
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
    pinned: list[ft.Control] = []  # under the words, never scrolled away: what to press next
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
        body, pinned = _step(session, actions, look, text, button)
        foot = [
            button("Back", actions.back),
            button("Restart", actions.restart),
            button("End", actions.stop),
        ]
    if shown.feedback:
        body.append(
            words(
                shown.feedback,
                look,
                size=12 * scale,
                color=theme.success if shown.feedback_ok else theme.warning,
                bold=True,
            )
        )
    if look.compact:
        # Over the device the box is short: only the title stays put, the choices scroll
        # with the words, and during a lesson the locked choices give way to its name
        chosen = [text(f"{lesson.topic}: {lesson.title}", size=12, muted=True)]
        body = [*(top[1:] if session is None else chosen), *body]
        top = top[:1]
    last: list[ft.Control] = [*pinned, ft.Row(foot, spacing=0, wrap=True)]
    if look.compact and pinned and pinned[0].data == "next":
        # Over the device, Next and the buttons share a row, which leaves the words the room
        # for what the screen should show: on a phone the Next row hid it (Pixel 6, 2026-12-17)
        last = [
            *pinned[1:],
            ft.Row(
                [pinned[0], ft.Row(foot, spacing=0, tight=True)],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                wrap=True,
                data="next",
            ),
        ]
    return ft.Column(
        [
            *top,
            ft.Column(body, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True, data="words"),
            *last,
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
) -> tuple[list[ft.Control], list[ft.Control]]:
    """A lesson in Guide me or Show me: the step, why and what the screen should show, which
    scroll in the box; then what glows next and a refused act's hint, which stay in view under
    them (Simon's tester, 2026-12-16: a step with a long why pushed the Next row out of a
    phone's box)."""
    theme, target_text, expected, width = look.theme, look.target_text, look.expected, look.width
    scale = look.text_scale
    total = len(session.lesson.steps)
    step = session.current
    body: list[ft.Control]
    pinned: list[ft.Control] = []
    if step is None:
        body = [text("Lesson complete", size=15, bold=True), text("All steps done.")]
    else:
        heading = text(f"Step {session.step + 1} of {total}", size=12, muted=True)
        heading.key = step_key()
        body = [heading, text(step.say, size=14, bold=True)]
        lines, now = session.program()
        if lines:
            body.append(_program(lines, now, look))
        if step.why:
            body.append(text(step.why, size=12, muted=True))
        target = session.target()
        if target is not None:
            pinned.append(
                ft.Row(
                    [
                        text("Next", size=12, muted=True),
                        ft.Container(
                            next_text(target_text(target), theme, 13 * scale, look.code),
                            border=ft.Border.all(1.5, theme.panel_accent),
                            border_radius=6,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                        ),
                    ],
                    data="next",
                )
            )
        if session.waiting is Waiting.RESULT:
            body.append(text("Calculating…", size=12, muted=True))
        if session.waiting is Waiting.DIFFERS:
            body += [
                ft.Text(
                    "CASSim gave a different answer here.", size=12 * scale, color=theme.warning
                ),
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
                    else ft.Text(step.expect, size=13 * scale, color=theme.screen_text),
                    bgcolor=theme.screen,
                    padding=8,
                    border_radius=6,
                    width=width - 32,
                ),
            ]
    if session.hint:
        pinned.append(words(session.hint, look, size=12 * scale, color=theme.warning))
    return body, pinned


def _program(lines: tuple[str, ...], now: int, look: Look) -> ft.Control:
    """A program to type, whole, with the line being typed marked (Simon, 2026-12-29: a key at a
    time is no way to learn what it says)."""
    theme, size = look.theme, 13 * look.text_scale
    rows: list[ft.Control] = []
    for at, line in enumerate(lines):
        shown = ft.Text(
            spans=code_spans(line, theme, look.code)[1:-1],
            size=size,
            semantics_label=f"{line}, the line to type now" if at == now else line,
        )
        edge = theme.panel_accent if at == now else ft.Colors.TRANSPARENT
        rows.append(
            ft.Container(
                shown,
                padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                border=ft.Border(left=ft.BorderSide(3, edge)),
            )
        )
    return ft.Container(
        ft.Column(rows, spacing=0),
        bgcolor=theme.code_background,
        border_radius=6,
        padding=ft.Padding.symmetric(vertical=6),
        width=look.width - 32,
        data="program",
    )


def strip(shown: Shown, look: Look) -> list[ft.Control]:
    """What the tab shows while the box is out of the way over a device: the step and what to
    press next, so the student can go on pressing keys with the screen in view."""
    theme = look.theme
    session = shown.session
    muted = ft.Text("Tutorials", size=12, color=theme.panel_text)
    if session is None or session.mode is Mode.TEST:
        return [muted]
    step = session.current
    if step is None:
        return [ft.Text("Lesson complete", size=12, color=theme.panel_text)]
    count = ft.Text(
        f"{session.step + 1}/{len(session.lesson.steps)}",
        size=12,
        color=theme.menu_hint,
        semantics_label=f"Step {session.step + 1} of {len(session.lesson.steps)}",
    )
    target = session.target()
    if target is None:
        return [count]
    lines, now = session.program()
    line: list[ft.Control] = []
    if now >= 0:  # with the box away, the line that the next key is part of
        short = short_label(lines[now], LINE_LABEL)
        line = [ft.Text(short, size=12, color=theme.panel_text, no_wrap=True)]
    return [
        count,
        *line,
        ft.Text("Next", size=12, color=theme.menu_hint),
        _cap(look.target_text(target), theme, look.code),
    ]


def next_text(
    value: str,
    theme: Theme,
    size: float,
    code: CodeLook | None = None,
) -> ft.Text:
    """What to do next, in the Next box: bold in the accent colour, or, when a device's
    `target_text` gives code to type in backticks ("`total ← 0`"), the code as its editor
    shows it, so the student sees exactly what to type."""
    if len(value) > 2 and value[0] == value[-1] == "`" and "`" not in value[1:-1]:  # noqa: PLR2004
        return ft.Text(
            spans=code_spans(value[1:-1], theme, code),
            size=size,
            no_wrap=True,
            semantics_label=value[1:-1],
        )
    return ft.Text(
        value, size=size, color=theme.panel_accent, weight=ft.FontWeight.BOLD, no_wrap=True
    )


def _cap(text: str, theme: Theme, code: CodeLook | None = None) -> ft.Control:
    """What to press, boxed as the tab draws it."""
    return ft.Container(
        next_text(text, theme, 12, code),
        border=ft.Border.all(1.5, theme.panel_accent),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=6, vertical=1),
    )


def refused(target: Target | None, target_text: Callable[[Target], str]) -> tuple[str, str]:
    """What the tucked tab says for a refused act (SDD-17 section 3.3): the words, then what
    to press instead ("Not that key: try", "trig"); empty when there is nothing to try."""
    if target is None:
        return "", ""
    lead = "Not that key: try" if isinstance(target.act, (Key, Soft, Type)) else "Not that: try"
    return lead, target_text(target)


# ---- the box the panel sits in ------------------------------------------------------------------


def step_key() -> ft.ScrollKey:
    """The key of a step's "Step n of m" line, which `scroll_to` finds (Flet's stubs hide
    ScrollKey's argument)."""
    return cast("Any", ft.ScrollKey)(value=STEP_KEY)


def _words(content: ft.Control) -> ft.Column | None:
    """The box's scrolling words (the Column marked `data="words"`) in `content`."""
    for item in getattr(content, "controls", []) or []:
        if isinstance(item, ft.Column) and item.data == "words":
            return item
    return None


def _has_key(column: ft.Column, key: str) -> bool:
    return any(
        isinstance(item.key, ft.ScrollKey) and item.key.value == key for item in column.controls
    )


def _mounted(control: ft.Control) -> bool:
    """Whether `control` is on the page now: registered with its session. A redraw that
    replaced it has taken it out, and a method invoked on it then has no control to answer."""
    try:
        page = control.page
    except RuntimeError:
        return False
    session = getattr(page, "session", None)
    return session is not None and session.index.get(control._i) is control


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page yet
        control.update()


def resized(start: float, moved: float, *, centred: bool = False) -> float:
    """A side's length after the grip has moved `moved` px from where the drag started, so the
    box's edge stays under the pointer. A box centred with its neighbour (beside a device, the
    two centred together) grows at both sides, so its width changes by twice the move."""
    return start + (2 * moved if centred else moved)


class Frame:
    """The panel's box: a fixed size, which the student changes by dragging its corner grip, as
    the Scientific app's Tutorials box resizes. The device says where the box goes with `place`
    and lays itself out again by `on_resized` when a drag ends.

    Beside a device the grip sets the width and the height (at first the column's full height,
    beside the handheld). In a narrow window or on a phone the box goes *over* the device
    (SDD-17 section 3.3): the device keeps its full fit, and the box slides in from the right
    edge over the device's screen, leaving the keys free; hidden, a tab at the right edge shows
    the step and the next key, and a tap on it brings the box back. The grip then sets the
    height. The sizes chosen are kept for the visit.

    During a lesson over the device (Simon, 2026-12-16) any calculator key the student presses
    tucks the box away, so the screen can be seen (`pressed`); it comes back only when the
    student taps the tab. Tucked, the tab says when a step or the lesson is done, with one short
    pulse, and shows a refused act's hint for a moment. The device says which lesson is open
    with `follow`."""

    def __init__(self, on_resized: Callable[[], None]) -> None:
        self.on_resized = on_resized
        self.beside = True
        self.room_width = float(WIDTH)  # the most the box may take, from `place`
        self.room_height = 600.0
        self.cover = 0.0  # over the device: the height of its screen, which the box covers
        # Over the device: where its room starts from the top of the box's parent, and how far
        # in from that parent's right edge (0, 0 in `layered`'s Stack; more in a page overlay)
        self.inset: tuple[float, float] = (0.0, 0.0)
        self.chosen_width: float | None = None  # by the grip; None for the default
        self.chosen_height: float | None = None  # beside a device
        self.chosen_over: float | None = None  # over one
        self.revealed = True  # over the device: the box is in, not only its tab
        self._screen_busy = False  # a menu or dialog on the device's screen
        self._clear = 0.0  # the room under it, down to the screen's foot (`screen_busy`)
        self._back_after = False  # the box stepped aside for it, and comes back after
        self.session: Followed | None = None  # the lesson open, from `follow`
        self._seen_step = 0  # the step the student last saw, or pressed a key in
        self._scrolled: tuple[int, int] | None = None  # the session and step scrolled to
        self._words_now: ft.Column | None = None  # the words drawn last over the device
        self._hint: tuple[str, str] = ("", "")  # a refused act, said on the tab for a moment
        self._hints = 0  # bumped with each hint, so an old one's timer leaves a new one alone
        self._notice = ""  # what the tab says of a finished step or lesson
        self.pulses = 0  # how many times the tab has pulsed (one for each new notice)
        self._strip: list[ft.Control] = []
        self._theme: Theme | None = None
        self._drag_from: tuple[float, float, float, float] | None = None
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
            on_pan_start=self._drag_start,
            on_pan_update=self._drag,
            on_pan_end=lambda _: self.on_resized(),
            right=0,
            bottom=0,
        )
        self.tab_content = ft.Row(spacing=6, tight=True)
        self.tab = ft.Container(visible=False, right=0, top=0)  # filled by `fill`

    def place(self, *, beside: bool, width: float, height: float, cover: float = 0.0) -> None:
        """Where the box goes: beside the device in a column `height` tall, taking at most
        `width`; or over it, in the device's room `width` by `height`, covering its screen,
        which is `cover` tall from the top of the room."""
        self.beside = beside
        self.room_width = max(1.0, width)
        self.room_height = max(1.0, height)
        self.cover = max(0.0, cover)

    @property
    def width(self) -> float:
        if not self.beside:
            return min(self.room_width, OVER_WIDTH)
        most = max(MIN_WIDTH, min(MAX_WIDTH, self.room_width))
        return max(MIN_WIDTH, min(most, self.chosen_width or WIDTH))

    @property
    def height(self) -> float:
        if self.beside:
            return max(MIN_HEIGHT, min(self.room_height, self.chosen_height or self.room_height))
        most = max(MIN_OVER, self.room_height)
        return max(MIN_OVER, min(most, self.chosen_over or max(self.cover, MIN_OVER)))

    @property
    def visible(self) -> bool:
        """Whether Tutorials is on: the box (or over a device, its tab) is on the page."""
        return bool(self.box.visible)

    @visible.setter
    def visible(self, on: bool) -> None:
        self.box.visible = on
        if on:
            self.revealed, self._back_after = True, False  # Tutorials on: the lesson in view
        self.tab.visible = on and not self.beside and not self.revealed

    @property
    def shown(self) -> bool:
        """Whether the box is in view: always beside a device; over one, when revealed."""
        return self.beside or self.revealed

    def tuck(self) -> bool:
        """Back on a phone (SDD-15 section 8.5): over the device, slide the box out to its tab,
        as its own tuck button does; the lesson goes on. False when it was not in view over
        the device (beside one it covers nothing, and Back goes on to Home)."""
        if not self.visible or self.beside or not self.revealed:
            return False
        self.reveal(False)
        return True

    # -- a lesson over the device -------------------------------------------------------------

    def follow(self, session: Followed | None) -> None:
        """The lesson open now (None for none), told with every drawing. A new session (a start,
        Back, Restart) starts with nothing to say on the tab."""
        if session is not self.session:
            self.session = session
            self._seen_step = session.step if session is not None else 0
            self._hint, self._notice = ("", ""), ""

    def pressed(self, hint: tuple[str, str] = ("", "")) -> None:
        """The student pressed a calculator key during a lesson (or chose from a menu or
        toolbar; the device leaves out ctrl, shift and keyboard tabs on their own, taps in the
        box and Back). Over the device a box in view tucks itself away so the screen can be
        seen; it comes back only at the tab. `hint` is a refused act's ("Not that key: try",
        "trig"), which the tab shows for a moment while the box is tucked."""
        session = self.session
        if session is None or not self.visible or self.beside:
            return
        self._seen_step = session.step
        if self.revealed:
            self.reveal(False)
        if hint[0]:
            self._hint = hint
            self._hints += 1
            self._later(self._hint_over, self._hints)
        else:
            self._hint = ("", "")
        self._draw_tab()

    def key(self, *, quiet: bool = False) -> None:
        """A calculator key with no lesson open: a box over the device tucks itself away as it
        does in a lesson, so that what is typed can be seen (Simon, 2026-12-28). Not at a
        `quiet` key, which changes nothing on the screen: shift, ctrl or CAPS alone."""
        if self.session is None and not quiet:
            self.tuck()

    async def _hint_over(self, which: int) -> None:
        await asyncio.sleep(HINT_SECONDS)
        if which == self._hints:
            self.hint_over()

    def hint_over(self) -> None:
        """A refused act's hint has had its moment: the tab says the step again."""
        self._hint = ("", "")
        self._draw_tab()
        _safe_update(self.tab)

    def _later(self, work: Callable[..., Coroutine[object, object, None]], *args: object) -> None:
        """Run `work` on the page (not when the tab is on none: a test)."""
        try:
            page = self.tab.page
        except RuntimeError:
            return
        page.run_task(work, *args)

    def notice(self) -> str:
        """What the tucked tab says of the lesson instead of the step: the lesson done; in Guide
        me, a step done since the student last saw the box or pressed a key; else nothing."""
        session = self.session
        if session is None or self.shown or session.mode is Mode.TEST:
            return ""
        if session.finished:
            return "Lesson done · tap to see"
        if session.mode is Mode.GUIDE and session.step > self._seen_step:
            return f"Step {session.step} done · tap for step {session.step + 1}"
        return ""

    # -- the grip ---------------------------------------------------------------------------

    def _drag_start(self, event: ft.DragStartEvent) -> None:
        at = event.global_position
        self.start_drag(at.x, at.y)

    def _drag(self, event: ft.DragUpdateEvent) -> None:
        # From positions: a pan's `global_delta` counts from the start of the drag, so adding
        # it at every update grew the box many times faster than the pointer moved (Simon,
        # 2026-12-05)
        at = event.global_position
        self.drag_to(at.x, at.y)

    def start_drag(self, x: float, y: float) -> None:
        self._drag_from = (x, y, self.width, self.height)

    def drag_to(self, x: float, y: float) -> None:
        """The grip is at (x, y): the box's corner follows it, within the room."""
        if self._drag_from is None:
            self.start_drag(x, y)
            return
        x0, y0, width, height = self._drag_from
        if self.beside:
            self.chosen_width = resized(width, x - x0, centred=True)
            self.chosen_height = resized(height, y - y0)
        else:
            self.chosen_over = resized(height, y - y0)
        self._size()
        _safe_update(self.box)

    def resize_by(self, across: float, down: float) -> None:
        """The grip moved by (across, down) from where a drag started."""
        self.start_drag(0, 0)
        self.drag_to(across, down)
        self._drag_from = None

    # -- over the device --------------------------------------------------------------------

    def reveal(self, shown: bool | None = None) -> None:
        """Over the device: slide the box in (or out; the other way when `shown` is None)."""
        self.revealed = not self.revealed if shown is None else shown
        self._back_after = False
        if self.revealed and self.session is not None:  # the student sees where the lesson is
            self._seen_step, self._hint, self._notice = self.session.step, ("", ""), ""
        # The tab is said again: a notice the student has seen in the box is spent, so tucking
        # the box again shows the step and its Next chip (Simon's tester, 2026-12-16: "Step 2
        # done · tap for step 3" stayed after step 3 had been seen)
        self._draw_tab()
        self._slide()

    def screen_busy(self, busy: bool, *, clear: float = 0.0) -> None:
        """A menu or a dialog is open on the device's screen (or has closed): over the device
        the box steps aside so the student can see it, and comes back when it closes, unless
        the student moved the box meanwhile. The tab names what to choose. During a lesson it
        stays away until the student taps the tab (Simon, 2026-12-16).

        `clear` is the room between the foot of what is open and the foot of the screen, in
        pixels as drawn: 0 for a dialog, whose buttons are at its foot, and for anything the
        device cannot measure. The tab moves to the screen's top only when what is open reaches
        down to it (`tab_top`)."""
        if busy and not self._screen_busy and self.revealed and not self.beside:
            self.revealed, self._back_after = False, self.session is None
        elif not busy and self._screen_busy and self._back_after:
            self.revealed, self._back_after = True, False
        self._screen_busy = busy
        self._clear = max(0.0, clear)
        self.tab.top = self.tab_top()

    def _tab_foot_top(self) -> float:
        """The tab's top at the foot of the device's screen, from the top of the room."""
        return max(0.0, min(self.cover, self.room_height) - TOUCH_TARGET - 6)

    def tab_top(self) -> float:
        """Where the tab goes, from the top of the box's parent: at the foot of the device's
        screen, but never below the room (a short or narrow window put it under the screen).
        While a dialog is open on the screen it goes to the screen's top, clear of the buttons
        at the dialog's foot (Simon, 2026-12-05: the tab covered a dialog's Cancel), and so it
        does for a menu or list that reaches down to it; a short one, such as the trig key's
        list or the template palette, leaves it at the foot (Simon, 2026-12-17: the tab
        jumped to the top at a lesson's trig step for no reason)."""
        top, foot = self.inset[0], self._tab_foot_top()
        if self._screen_busy and self.cover - self._clear > foot:
            return top
        return top + foot

    def _slide(self) -> None:
        out = not self.beside and not self.revealed
        self.box.offset = ft.Offset(1.08, 0) if out else ft.Offset(0, 0)
        self.tab.visible = self.box.visible and out
        for control in (self.box, self.tab):
            _safe_update(control)

    def layered(self, device: ft.Control) -> ft.Control:
        """Over the device: the device with the box and its tab above it. The stack gives the
        device all its room, so the device must not also ask to expand (an `expand` inside a
        Stack is a Flutter layout error that drew the handheld broken)."""
        device.expand = False
        base = ft.Container(device, left=0, top=0, right=0, bottom=0)
        return ft.Stack([base, self.box, self.tab], expand=True)

    # -- drawing ----------------------------------------------------------------------------

    def _size(self) -> None:
        self.box.width, self.box.height = self.width, self.height

    def fill(self, content: ft.Control, theme: Theme, strip: Sequence[ft.Control] = ()) -> None:
        """Put the panel's content in the box at its size, with the grip at its corner; over
        the device, `strip` is what the tab shows while the box is out of the way."""
        self.grip_icon.color = theme.menu_hint
        self.box.content = ft.Stack([content, self.grip], expand=True)
        self.box.bgcolor = theme.home_card
        self.box.border = ft.Border.all(1, theme.chip_edge)
        self._size()
        over = not self.beside
        # Positioned only over the device (in a Stack); beside it the box is a Row's child
        top, right = self.inset
        self.box.right, self.box.top = (right, top) if over else (None, None)
        self.box.animate_offset = ft.Animation(180, ft.AnimationCurve.EASE_OUT) if over else None
        self.box.shadow = (
            ft.BoxShadow(blur_radius=12, color=ft.Colors.with_opacity(0.4, ft.Colors.BLACK))
            if over
            else None
        )
        self._strip, self._theme = list(strip), theme
        self._scroll_to_step(content, over=over)
        self._draw_tab()
        self.tab.content = ft.Semantics(
            content=pressable(
                ft.Container(
                    self.tab_content,
                    height=TOUCH_TARGET,
                    padding=ft.Padding.only(left=6, right=10),
                    alignment=ft.Alignment.CENTER_LEFT,
                ),
                lambda: self.reveal(True),
            ),
            label="Show the lesson",
            button=True,
        )
        self.tab.bgcolor = theme.home_card
        self.tab.border = ft.Border.all(1, theme.panel_accent)
        self.tab.border_radius = ft.BorderRadius.only(top_left=12, bottom_left=12)
        self.tab.right = right
        self.tab.top = self.tab_top()
        self.box.offset = ft.Offset(1.08, 0) if over and not self.revealed else ft.Offset(0, 0)
        self.tab.visible = self.box.visible and over and not self.revealed

    def _scroll_to_step(self, content: ft.Control, *, over: bool) -> None:
        """Over the device, a new step's words open scrolled to its "Step n of m" line
        (`STEP_KEY`), so the step and what the screen should show are in view, not the lesson's
        name above them. Once a step: a redraw for a key keeps where the student scrolled.
        Each redraw replaces the words, so the scroll is never sent to these words but to those
        on the page when it goes (`_scroll_step`)."""
        session = self.session
        words = _words(content)
        self._words_now = words if over else None
        if not over or session is None:
            self._scrolled = None
            return
        now = (id(session), session.step)
        if now == self._scrolled or words is None or not _has_key(words, STEP_KEY):
            return
        self._scrolled = now
        self._later(self._scroll_step, now)

    async def _scroll_step(self, step: tuple[int, int]) -> None:
        """Scroll the words on the page to the step's heading, once the redraws of the step's
        start have settled; again if a redraw replaced them while the scroll was on its way.
        Never sent to words a redraw has taken off the page (Flet 1.0.5's answer to it killed
        the app; mended in 1.1), and given up when the step has moved on.
        When the words never stay on the page through the tries (a slow phone), the step is
        left unscrolled, so the next redraw of it tries again."""
        for _ in range(SCROLL_TRIES):
            await asyncio.sleep(SCROLL_SETTLE)
            words = self._words_now
            if self._scrolled != step or words is None or not _has_key(words, STEP_KEY):
                return
            if not _mounted(words):
                continue  # drawn but not yet on the page
            with contextlib.suppress(RuntimeError, AssertionError, TimeoutError):
                await asyncio.wait_for(
                    words.scroll_to(scroll_key=step_key(), duration=0), SCROLL_WAIT
                )
            if self._words_now is words:
                return
        if self._scrolled == step:
            self._scrolled = None

    def _draw_tab(self) -> None:
        """The tab's words: a refused act's hint for a moment, else a step or the lesson done,
        else the step and what to press next (`fill`'s strip). A new notice pulses the tab once."""
        theme = self._theme
        if theme is None:
            return
        notice = self.notice()
        said: list[ft.Control]
        if self._hint[0] and not self.shown:
            lead, cap = self._hint
            said = [ft.Text(lead, size=12, color=theme.warning, weight=ft.FontWeight.BOLD)]
            said += [_cap(cap, theme)] if cap else []
        elif notice:
            said = [ft.Text(notice, size=12, color=theme.panel_text, weight=ft.FontWeight.BOLD)]
        else:
            said = self._strip
        self.tab_content.controls = [
            ft.Icon(ft.Icons.CHEVRON_LEFT, size=18, color=theme.panel_accent),
            *said,
        ]
        if notice != self._notice:
            self._notice = notice
            if notice:
                self.pulse()

    def pulse(self) -> None:
        """The tab grows a little and settles back, once: something is done."""
        self.pulses += 1
        self._later(self._pulse)

    async def _pulse(self) -> None:
        tab = self.tab
        tab.animate_scale = ft.Animation(int(PULSE_SECONDS * 1000), ft.AnimationCurve.EASE_OUT)
        for scale in (PULSE_SCALE, 1.0):
            tab.scale = scale
            _safe_update(tab)
            await asyncio.sleep(PULSE_SECONDS)
