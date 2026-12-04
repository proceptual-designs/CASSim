"""Tutorials in the ClassPad app (SDD-17 sections 3, 6, 7 and 8.2): the run of a lesson on the
app (its gate, and the session's view of the calculator), the panel beside the device, the
lesson's own document with the student's put aside, Show me's playback, and stored progress.

The lessons are `cassim.devices.classpad.lessons`; the panel is the shared
`cassim.app.tutorials_panel`.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import TYPE_CHECKING

import flet as ft

from cassim.app import sizes
from cassim.app import tutorials_panel as panel
from cassim.core.settings import PRESETS
from cassim.device.lessons import (
    ESCAPE,
    Act,
    Key,
    Lesson,
    Menu,
    Mode,
    Progress,
    Session,
    Target,
    Type,
    Verdict,
    Waiting,
    plain,
    same_entry,
    typed_so_far,
)
from cassim.devices.classpad import document, lessons
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format

if TYPE_CHECKING:
    from cassim.devices.classpad import menus
    from cassim.devices.classpad.ui.app import ClassPadApp

PROGRESS_KEY = "tutorials"  # under the ClassPad's own storage prefix
BESIDE_MIN = 760  # px of window width from which the panel sits beside the device
BELOW_HEIGHT = 230  # px the panel takes under the device in a narrower window
GAP = 12
STEP_SECONDS = 0.9  # Show me's pause before each act, at 1×

# Keys that edit the entry line (a typing step lets them through), and keys that change nothing
# a lesson cares about
_EDITS = frozenset({kb.BACKSPACE, kb.PASTE, kb.CLEAR, kb.CUT, kb.UNDO})
_HARMLESS = frozenset({kb.LEFT, kb.RIGHT, kb.KEYBOARD, kb.CAPS, kb.COPY, kb.LINE, kb.SHIFT})
_MOVES = ("Arrow", "Home", "End", "shift+Arrow", "shift+Home", "shift+End", "ctrl+c", "ctrl+a")
# The session reads an entry with the computer's operators; the keys and the panel show the
# device's. The device shows / for ÷ (ClassPad tutorials check, CT1 and CT4).
_DEVICE_CHARS = {"*": "×", "-": "−"}


_BRACKETS = "()"


def _bare(text: str) -> str:
    return "".join(char for char in text if char not in _BRACKETS)


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page yet
        control.update()


def find_key(app: ClassPadApp, label: str) -> kb.Key | None:
    """The key labelled `label`: on the soft keyboard showing, else the keypad or a hard key."""
    board = kb.keyboard(app.keyboard_name, capitals=app.capitals)
    rows = (*board.rows, *kb.KEYPAD.rows, kb.HARD_KEYS)
    return next((key for row in rows for key in row if key.label == label), None)


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the calculator."""

    def __init__(self, app: ClassPadApp, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.app = app
        self.session = Session(lesson, self, mode)
        self._act: Act = Key(ESCAPE)
        self._verdict = Verdict.HARMLESS
        self._types = False
        self._harmless = False
        self._chosen: Menu | None = None  # the step's menu item, chosen: its key runs next

    # -- the gate (the app asks before a key or a menu item runs) -------------------------------

    def _judge(self, act: Act, *, types: bool, harmless: bool) -> bool:
        if self._chosen is not None:
            act, self._chosen = self._chosen, None
        self._act, self._types, self._harmless = act, types, harmless
        self._verdict = self.session.allow(act)
        return self._verdict is not Verdict.REFUSED

    def allow(self, key: kb.Key) -> bool:
        """A soft, keypad or hard key."""
        act = Key(ESCAPE) if key.action == kb.ESC else Key(key.label)
        types = not key.action or key.action in _EDITS
        return self._judge(act, types=types, harmless=key.action in _HARMLESS)

    def allow_computer(self, name: str) -> bool:
        """A computer's key, by its name (`Enter`, `ArrowLeft`, `a`, `ctrl+v`)."""
        if name == "Enter":
            return self._judge(Key(lessons.EXE), types=False, harmless=False)
        if name == "Escape":
            return self._judge(Key(ESCAPE), types=False, harmless=True)
        moves = name.startswith(_MOVES)
        return self._judge(Key(name), types=not moves, harmless=moves)

    def choice(self, item: menus.Item) -> bool:
        """An Action menu item chosen. The step's own item runs; in a typing step any item
        does (it types); anything else does not run."""
        session = self.session
        wanted = session.next_act
        if session.mode is Mode.TEST or session.finished or isinstance(wanted, Type):
            return True
        if isinstance(wanted, Menu) and item is lessons.menu_item(wanted.path):
            self._chosen = wanted
            return True
        self._types = self._harmless = False
        session.allow(Menu(("another item",)))  # refused: sets the hint
        return False

    def other(self) -> bool:
        """Something that is not a key or an Action item (Interactive, another application, a
        new document): only Test me and a finished lesson let it run."""
        session = self.session
        if session.mode is Mode.TEST or session.finished:
            return True
        self._types = self._harmless = False
        session.allow(Menu(("something else",)))
        return False

    def ran(self) -> None:
        self.session.acted(self._act, self._verdict)

    def settled(self) -> None:
        """A result has arrived, or the entry changed without a key: see what is finished."""
        self.session.settled()

    # -- the calculator, as the session sees it -------------------------------------------------

    def entry(self) -> str:
        """The entry line as EXE would send it: an operator first works on `ans`."""
        text = self.app.entry_text()
        if text[:1] and text[0] in CLASSPAD.syntax.ans_before:
            return "ans" + text
        return text

    def same_entry(self, got: str, wanted: str) -> bool:
        """The same text, the brackets aside: the 2D line's fraction writes `((1)/(3))`."""
        return same_entry(got, wanted) or same_entry(_bare(got), _bare(wanted))

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """The plain rule; when a template's brackets break it, the texts without brackets."""
        have = typed_so_far(got, wanted, after)
        if have is not None:
            return have
        bare = typed_so_far(_bare(got), _bare(wanted), _bare(after))
        if bare is None:
            return None
        at = 0  # `bare` characters of `wanted`, counted in `wanted` with its brackets
        for at, char in enumerate(plain(wanted)):
            if bare == 0 and char not in _BRACKETS:
                return at
            bare -= char not in _BRACKETS
        return at + 1

    def after_cursor(self) -> str:
        app = self.app
        if app.line_input:
            return (app.entry.value or "")[max(app.selection) :]
        return app.entry2d.around_selection()[2]

    def result(self) -> str | None:
        app = self.app
        if app.busy:
            return None
        if not app.area.pairs:
            return ""
        last = app.area.pairs[-1]
        return last.error or last.text

    def same_value(self, got: str, expected: str) -> bool:
        """The engine writes a value one way, so the texts are compared, spaces aside; the
        lessons' tests prove each expected text against the engine."""
        return "".join(got.split()) == "".join(expected.split())

    def holds(self, check: str) -> bool:
        """A check on what Main shows: `ans=text` (the last result) or `history=n` (n lines)."""
        name, _, value = check.partition("=")
        if name == "ans":
            return self.same_value(self.result() or "", value)
        if name == "history":
            return len(self.app.area.pairs) == int(value)
        msg = f"no check named {name!r}"
        raise LookupError(msg)

    def harmless(self, act: Act) -> bool:
        return self._harmless

    def types(self, act: Act) -> bool:
        return self._types

    # -- Show me, and Back's replay -------------------------------------------------------------

    def perform(self, act: Act) -> None:
        """Do `act` through the gate, as the student's own: a key pressed, a menu item chosen,
        or the entry line made to read as a typing act asks."""
        app = self.app
        match act:
            case Key(name):
                key = find_key(app, name)
                if key is None:
                    msg = f"no key labelled {name!r}"
                    raise LookupError(msg)
                app.press(key)
            case Menu(path):
                app.insert_command(lessons.menu_item(path))
            case Type(text):
                app.set_entry_text(text)
                self.session.settled()
            case _:
                msg = f"the ClassPad's lessons have no act {act!r}"
                raise LookupError(msg)


class Tutorials:
    """The Tutorials panel's state in the app: whether it is on, the lesson open, and the
    student's document while it is put aside."""

    def __init__(self, app: ClassPadApp) -> None:
        self.app = app
        self.on = False
        self.shown = panel.Shown(lessons.LESSONS, Progress())
        self.run: LessonRun | None = None
        self.stash: str | None = None  # the student's document, during a lesson
        self.stash_name = ""
        self.view_before: str | None = None  # the view to return to when Tutorials goes off
        self.playing = 0  # bumped to stop a Show me playback
        self.box = ft.Container(visible=False, padding=16, border_radius=12)
        self.actions = panel.Actions(
            pick=self.pick,
            mode=self.set_mode,
            speed=self.set_speed,
            start=self.start,
            stop=self.stop,
            back=self.back,
            restart=self.restart,
            check=self.check,
            go_on=self.go_on,
            close=self.toggle,
        )

    # -- on and off -----------------------------------------------------------------------------

    @property
    def beside(self) -> bool:
        """Whether there is room for the panel beside the device (else it goes beneath)."""
        page = self.app.page
        return not sizes.page_is_phone(page) and (page.width or 0) >= BESIDE_MIN

    def toggle(self) -> None:
        """CASSim > Tutorials. On: the Handheld view, with the lesson beside it. Off: the view
        the student was in, and their own document if a lesson was open."""
        app = self.app
        if app.busy:
            return
        if self.on:
            if self.run is not None:
                self.stop()
            self.on = False
            self.box.visible = False
            if self.view_before is not None:
                app.view = self.view_before
        else:
            self.on = True
            self.box.visible = True
            self.view_before = app.view
            app.view = sizes.HANDHELD
        app.relayout()

    async def load(self) -> None:
        """Stored progress, read once when the app starts."""
        text = await self.app.shell.read(PROGRESS_KEY)
        if text:
            with contextlib.suppress(ValueError):
                self.shown.progress = Progress.from_dict(json.loads(text))

    def _save(self) -> None:
        self.app.shell.write(PROGRESS_KEY, json.dumps(self.shown.progress.to_dict()))

    # -- drawing --------------------------------------------------------------------------------

    def draw(self) -> None:
        """Draw the panel for what is shown now (called with every refresh of the app)."""
        if not self.on:
            return
        run = self.run
        if run is not None:
            run.settled()  # an answer may have arrived from the engine
            session = run.session
            if session.finished and session.mode is not Mode.TEST:
                self._finished()
        theme = self.app.theme
        look = panel.Look(theme, "ClassPad", self.target_text, width=self._width())
        self.box.content = ft.Column(
            [panel.build(self.shown, self.actions, look)], scroll=ft.ScrollMode.AUTO
        )
        self.box.bgcolor = theme.home_card
        self.box.border = ft.Border.all(1, theme.chip_edge)
        self.box.width = self._width()
        self.box.height = None if self.beside else BELOW_HEIGHT

    def _width(self) -> float:
        if self.beside:
            return panel.WIDTH
        return max(240.0, (self.app.page.width or 360) - 2 * GAP)

    def target_text(self, target: Target) -> str:
        """What the panel's Next box says: the key, the menu's path, or the next character."""
        match target.act:
            case Menu(path):
                return " ▸ ".join(path)
            case Type():
                return _DEVICE_CHARS.get(target.char, target.char)
            case Key(name):
                return name
            case _:
                return str(target.act)

    def glowing(self) -> str:
        """The label of the key that should glow now ("" for none: a menu item, or a character
        no key showing types)."""
        run = self.run
        target = run.session.target() if run is not None else None
        if target is None:
            return ""
        match target.act:
            case Key(name):
                return name
            case Type():
                return self._typing_key(target.char)
            case _:
                return ""

    def _typing_key(self, char: str) -> str:
        app = self.app
        wanted = _DEVICE_CHARS.get(char, char)
        board = kb.keyboard(app.keyboard_name, capitals=app.capitals)
        for row in (*kb.KEYPAD.rows, *board.rows):
            for key in row:
                if not key.action and key.text in (char, wanted):
                    return key.label
        return ""

    # -- the panel's actions --------------------------------------------------------------------

    def pick(self, lesson_id: str) -> None:
        self.shown.progress.lesson = lesson_id
        self._changed()

    def set_mode(self, mode: Mode) -> None:
        self.shown.progress.mode = mode
        self._changed()

    def set_speed(self, speed: float) -> None:
        self.shown.progress.speed = speed
        self._changed()

    def _changed(self) -> None:
        self.shown.feedback = ""
        self._save()
        self.draw()
        _safe_update(self.box)

    async def _open(self, lesson: Lesson) -> None:
        """Put the lesson's start on the calculator (its course's settings, an empty Main),
        with the gate on."""
        app = self.app
        app.gate = None
        settings = basic_format.from_core(PRESETS[lesson.start.course])
        await app.open_document(document.Saved(document.UNTITLED, settings, ()))
        self.run = LessonRun(app, lesson, self.shown.progress.mode)
        self.shown.session = self.run.session
        app.gate = self.run

    def start(self) -> None:
        """Start, Play or Start test: the student's document is put aside until the end."""
        app = self.app
        lesson = panel.lesson_shown(self.shown)
        if app.busy or self.run is not None or lesson is None:
            return
        app.page.run_task(self._start, lesson)

    async def _start(self, lesson: Lesson) -> None:
        app = self.app
        app.keep_now()  # the student's work as it is, before the lesson takes the screen
        self.stash, self.stash_name = app.dump_document(), app.doc_name
        self.shown.progress.lesson = lesson.id
        self.shown.feedback = ""
        await self._open(lesson)
        self._save()
        app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            self.playing += 1
            await self._play(self.playing)

    def stop(self) -> None:
        """End: the gate goes, and the student's own document comes back."""
        app = self.app
        self.playing += 1
        app.gate = None
        self.run = None
        self.shown.session = None
        self.shown.feedback = ""
        stash, self.stash = self.stash, None
        if stash is not None:
            app.page.run_task(self._restore, stash, self.stash_name)
        app.refresh()

    async def _restore(self, stash: str, name: str) -> None:
        app = self.app
        while app.busy:  # a calculation of the lesson's, still running
            await asyncio.sleep(0.05)
        await app.open_document(document.loads(stash))
        app.doc_name = name
        app.refresh()

    def _finished(self) -> None:
        run = self.run
        if run is None or run.session.lesson.id in self.shown.progress.finished:
            return
        self.shown.progress.finished.add(run.session.lesson.id)
        self._save()

    def back(self) -> None:
        """Back: the lesson's start is built again and the earlier steps replayed unseen."""
        if self.run is None or self.app.busy:
            return
        self.playing += 1
        self.app.page.run_task(self._back)

    async def _back(self) -> None:
        run, app = self.run, self.app
        if run is None:
            return
        todo = run.session.back()
        step = run.session.step
        await self._open(run.session.lesson)
        new = self.run
        assert new is not None
        app.gate = None  # the replay is not the student's: nothing is judged
        for act in todo:
            if act == Key(lessons.EXE):
                await app.calculate_entry()
            else:
                new.perform(act)
        app.gate = new
        new.session.step, new.session.done_acts, new.session.hint = step, 0, ""
        app.refresh()

    def restart(self) -> None:
        run = self.run
        if run is None or self.app.busy:
            return
        self.playing += 1
        self.app.page.run_task(self._restart, run.session.lesson, self.playing)

    async def _restart(self, lesson: Lesson, token: int) -> None:
        await self._open(lesson)
        self.app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            await self._play(token)

    def check(self) -> None:
        run = self.run
        if run is None:
            return
        passed = run.session.check()
        self.shown.feedback_ok = passed
        self.shown.feedback = (
            "That is right. Well done."
            if passed
            else "Not yet. " + (run.session.lesson.challenge.hint or "Check your working.")
        )
        if passed:
            self._finished()
        self.app.refresh()

    def go_on(self) -> None:
        if self.run is not None:
            self.run.session.go_on()
            self.app.refresh()

    async def _play(self, token: int) -> None:
        """Show me: the route's acts one at a time, each after a pause, waiting for answers."""
        while token == self.playing and self.run is not None:
            run, app = self.run, self.app
            session = run.session
            if session.waiting is Waiting.FINISHED:
                self.shown.feedback, self.shown.feedback_ok = (
                    "That is the whole lesson. Try Guide me next.",
                    True,
                )
                app.refresh()
                return
            await asyncio.sleep(STEP_SECONDS / self.shown.progress.speed)
            if token != self.playing or self.run is not run:
                return
            if app.busy or session.waiting is Waiting.RESULT:
                continue  # the engine has not answered yet
            if session.waiting is Waiting.DIFFERS:
                session.go_on()
            act = session.next_act
            if act is None:
                run.settled()
            else:
                run.perform(act)
            app.refresh()
