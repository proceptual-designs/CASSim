"""Tutorials in the Nspire app (SDD-17 sections 3, 6 and 7): the panel beside the handheld, the
lesson's own document with the student's put aside, Show me's playback, and stored progress.

The lessons and the gate are `cassim.devices.nspire.lessons`; the panel is the shared
`cassim.app.tutorials_panel`. This module joins them to the app.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from cassim.app import tutorials_panel as panel
from cassim.app.lesson_panel import CalculatorLessons
from cassim.app.math_canvas import draw
from cassim.app.my_tutorials import MyTutorials
from cassim.device.editor_ast import result_row
from cassim.device.lessons import (
    Act,
    Fill,
    Key,
    Menu,
    Mode,
    Tap,
    Target,
    Type,
    Verdict,
)
from cassim.device.menu import MenuState, item_keys
from cassim.devices.nspire import lessons
from cassim.devices.nspire.ui.state import Mode as View

if TYPE_CHECKING:
    from cassim.devices.nspire.ui.app import App
    from cassim.doc.document import Document

BESIDE_MIN = 760  # px of window width from which the panel sits beside the handheld
GAP = panel.GAP
EXPECTED_SIZE = 22  # px: the maths of a step's expected screen, as the history draws it
KEYPAD_NAMES = {"backspace": "del"}  # a lesson's key names that the keypad calls otherwise
# The Next chip while the student is in a submenu off the step's path (2 Insert, when the step
# goes through 4 Statistics): the key that goes back a level (Simon's tester, 2026-12-16)
BACK_CHIP = f"Back: {lessons.key_face('left')}"


def _next_item(menu: MenuState, path: tuple[str, ...]) -> str:
    """The Next chip while a menu is open: the item of `path` that the open level lists (the
    one at the open depth, else the furthest along, as a submenu may open another menu), with
    the key that chooses it, its label shortened to fit a phone (Simon, 2026-12-16: the whole
    path overflowed the tab)."""
    level = menu.level.item
    keys = item_keys(level)
    labels = [item.label for item in level.items]
    depth = min(len(menu.levels) - 1, len(path) - 1)  # the path's item at this depth first
    for label in (path[depth], *reversed(path)):
        if label in labels:
            key = "" if level.columns or level.jump else keys[labels.index(label)]
            return f"{key} {panel.short_label(label)}".strip()
    return panel.short_label(path[depth])


class Tutorials(CalculatorLessons["App", "lessons.LessonRun"]):
    """The Tutorials panel's state in one app: whether it is on, the lesson open, the student's
    document while it is put aside."""

    def __init__(self, app: App) -> None:
        super().__init__(
            app,
            lessons.LESSONS,
            self._resized,
            lambda changed: MyTutorials(
                app.shell, lessons.DEVICE_ID, lessons.check_tutorial, changed
            ),
        )
        self.stash: Document | None = None  # the student's document, during a lesson
        self.view_before: View | None = None  # the view to return to when Tutorials goes off
        self.quiet = False  # Back's own esc, and Back's replay: no key of the student's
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
            tuck=lambda: self.frame.reveal(False),
            import_tutorial=self.import_tutorial,
            remove=self.remove,
            topic=self.set_topic,
        )

    # -- on and off -----------------------------------------------------------------------------

    def _resized(self) -> None:
        """The panel's grip was let go: the handheld fits the room the panel now leaves."""
        self.app.shape = None
        self.app.arrange()
        self.app.refresh()

    @property
    def beside(self) -> bool:
        """Whether there is room for the panel beside the handheld (else it goes over it). With
        the screen and the keys apart (a fold, a phone on its side) it goes over the screen."""
        app = self.app
        return not app.phone and app.split is None and (app.page.width or 0) >= BESIDE_MIN

    def toggle(self) -> None:
        """CASSim > Tutorials. On: the handheld layout, with the lesson beside it. Off: the
        view the student was in, and their own document if a lesson was open."""
        app = self.app
        if self.on:
            if self.run is not None:
                self.stop()
            self.on = False
            if self.view_before is not None and not app.phone:
                app.state.mode = self.view_before
        else:
            self.on = True
            self.view_before = app.state.mode
            app.state.mode = View.HANDHELD
        self.frame.visible = self.on
        app.shape = None
        app.arrange()
        app.refresh()

    def answering(self) -> bool:
        return self.app.busy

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
        self.frame.follow(self.shown.session)
        state = self.app.state
        # Over the handheld the lesson steps aside while a menu or a dialog is on its screen;
        # its tab goes to the top for a dialog, or a menu that reaches down to it
        dialog = state.form is not None or state.screen_form is not None
        menu = state.menu is not None and state.menu.open
        self.frame.screen_busy(dialog or menu, clear=0.0 if dialog else self.app.menu_clear())
        theme = self.app.theme
        look = panel.Look(
            theme,
            "Noether",
            self.target_text,
            expected=self.expected,
            width=self.frame.width,
            compact=not self.frame.beside,
            text_scale=self.app.state.system.zoom,  # Appearance > Text size
        )
        self.frame.fill(
            panel.build(self.shown, self.actions, look), theme, panel.strip(self.shown, look)
        )
        self.app.shell.watch_menus(self.frame.box)  # its ⋯ menu, which Back closes

    def expected(self, text: str) -> ft.Control | None:
        """A step's expected screen drawn as the history draws a result (fractions stacked,
        powers raised), or None when the text is not maths the history would draw."""
        row = result_row(text)
        size = EXPECTED_SIZE * self.app.state.system.zoom  # at the text size
        return None if row is None else draw(list(row), self.app.theme, size)

    def target_text(self, target: Target) -> str:
        """What the panel's Next box says: the key's name, a menu path with its numbers, or the
        next character to type."""
        act, run, state = target.act, self.run, self.app.state
        match act:
            case Menu(path) if state.menu is None or not state.menu.open:
                text = lessons.menu_key(state, path)
            case Menu() if run is not None and run.wrong_menu():
                text = BACK_CHIP  # a submenu off the step's path: the key that goes back
            case Menu(path):  # the menu is open: only the next item to choose
                assert state.menu is not None
                text = _next_item(state.menu, path)
            case Type() if run is not None and run.leaves(target.char):
                text = "▶"
            case Type():
                press = run.press() if run is not None else None
                text = press.label if press is not None and press.label else target.char
                text = text or "the lines"  # a Program Editor page: no one key is next
            case Fill(field, value):  # the box's name short, as the menus' (no "(Optional)")
                name = field.split(" (", 1)[0]
                text = f"{panel.short_label(name, 12)}: {value}"
            case Tap(name):
                text = name
            case Key(name):  # the key's face, as the keypad shows it: ▶, "ctrl ▶"
                text = lessons.key_text(name)
            case _:
                text = str(act)
        return text

    def glowing(self) -> str:
        """The keypad key that should glow now ("" for none)."""
        run = self.run
        target = run.session.target() if run is not None else None
        if target is None:
            return ""
        match target.act:
            case Key(name):
                return KEYPAD_NAMES.get(name, name)
            case Menu(path):
                state = self.app.state
                if state.menu is not None and state.menu.open:
                    assert run is not None
                    return "left" if run.wrong_menu() else ""  # back out of a wrong submenu
                return lessons.menu_key(state, path)
            case Type():
                assert run is not None
                return self._typing_glow(run, target)
            case _:
                return ""  # a dialog's box or button: the panel names it

    def _typing_glow(self, run: lessons.LessonRun, target: Target) -> str:
        """In a typing step: ▶ out of a finished exponent, else the key for the next character,
        or the key whose list holds it (π▸ for ⅈ, trig for sin). While a list is open nothing
        on the keypad glows: the panel names the item to choose."""
        if run.leaves(target.char):
            return "right"
        press, menu = run.press(), self.app.state.menu
        if press is None or (menu is not None and menu.open):
            return ""
        return press.key

    # -- the panel's actions --------------------------------------------------------------------

    def _open(self) -> None:
        """Put the lesson's start document on the calculator, with the gate on."""
        app = self.app
        lesson = panel.lesson_shown(self.shown)
        assert lesson is not None
        app.state.gate = None
        app.state.menu = None
        app.replace(lessons.start_document(app.state, lesson.start))
        self.run = lessons.LessonRun(app.state, lesson, self.shown.progress.mode)
        self.shown.session = self.run.session
        self.run.session.on_act = self._acted
        app.state.gate = self.run

    def _acted(self, act: Act, verdict: Verdict) -> None:
        """The gate judged a key, a menu choice or a tap of the student's: over the handheld the
        box tucks itself away (SDD-17 section 3.3). Ctrl and shift alone never reach the gate;
        Show me's own keys are its playback's (`_play`)."""
        run = self.run
        if run is None or self.quiet or run.session.mode is Mode.SHOW:
            return
        wrong = verdict is Verdict.REFUSED
        self.frame.pressed(
            panel.refused(run.session.target(), self.target_text) if wrong else ("", "")
        )

    def start(self) -> None:
        """Start, Play or Start test: the student's document is put aside until the end."""
        app = self.app
        if app.busy or self.run is not None:
            return
        lesson = panel.lesson_shown(self.shown)
        if lesson is None:
            return
        app.save_now()  # the student's work as it is, before the lesson takes the screen
        self.stash = app.state.document
        self.shown.progress.lesson = lesson.id
        self.shown.feedback = ""
        self._open()
        self._save()
        app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            self.playing += 1
            app.page.run_task(self._play, self.playing)

    def stop(self) -> None:
        """End (and Tutorials off): the gate goes, a dialog the lesson opened closes, and the
        student's own document comes back. A dialog left open belonged to the lesson's document:
        its OK would act on a page that is gone, and it kept the calculator's keys."""
        app = self.app
        self.playing += 1
        app.state.gate = None
        if app.state.form is not None:
            app.state.form = None
            app.page.pop_dialog()  # None when the dialog is drawn on the calculator's screen
        app.state.menu = None
        self.run = None
        self.shown.session = None
        self.shown.feedback = ""
        if self.stash is not None:
            app.replace(self.stash)
            self.stash = None
        app.refresh()

    def back(self) -> None:
        """Back: the lesson's document is built again and the earlier steps replayed unseen."""
        run = self.run
        if run is None or self.app.busy:
            return
        self.playing += 1
        todo = run.session.back()
        step = run.session.step
        self._open()
        new = self.run
        assert new is not None
        self.quiet = True  # the replay is not the student's: the box stays as it is
        try:
            for act in todo:
                new.perform(act)
        finally:
            self.quiet = False
        new.session.step, new.session.done_acts = step, 0
        self.app.refresh()

    def restart(self) -> None:
        if self.run is None or self.app.busy:
            return
        self.playing += 1
        self._open()
        self.app.refresh()
        if self.shown.progress.mode is Mode.SHOW:
            self.app.page.run_task(self._play, self.playing)
