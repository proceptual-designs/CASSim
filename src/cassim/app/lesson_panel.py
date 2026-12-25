"""What every app's Tutorials panel does the same way: the lesson chosen, how it is shown, the
progress stored, Check and, on the calculators, My tutorials and Show me's playback.

An app's own `ui/tutorials.py` adds what differs: how a lesson's start is put on the screen and the
student's work comes back, how Back replays, what glows, and the Next box's words. The panel itself
is drawn by `cassim.app.tutorials_panel`. Scientific's lessons are of another kind and do not use
this.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import TYPE_CHECKING, Protocol

import flet as ft

from cassim.app import tutorials_panel as panel
from cassim.app.my_tutorials import MyTutorials
from cassim.device.lessons import Mode, Progress, Waiting

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.app.shell import Shell
    from cassim.device.lessons import Act, Lesson, Session

PROGRESS_KEY = "tutorials"  # under the app's own storage prefix
STEP_SECONDS = 0.9  # Show me's pause before each act, at 1×


class LessonApp(Protocol):
    """What a panel asks of its app."""

    @property
    def shell(self) -> Shell: ...

    @property
    def page(self) -> ft.Page: ...


class Run(Protocol):
    """A lesson in progress: an app's `LessonRun`."""

    @property
    def session(self) -> Session: ...

    def settled(self) -> None: ...


class CalculatorApp(LessonApp, Protocol):
    def refresh(self) -> None: ...


class CalculatorRun(Run, Protocol):
    def perform(self, act: Act) -> None: ...


def safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):  # not on a page yet
        control.update()


class LessonPanel[App: LessonApp, LessonRun: Run]:
    """The panel's state in one app: whether it is on, the lesson open, the choices kept."""

    def __init__(
        self, app: App, built_in: tuple[Lesson, ...], on_resized: Callable[[], None]
    ) -> None:
        self.app = app
        self.on = False
        self.shown = panel.Shown(built_in, Progress())
        self.run: LessonRun | None = None
        self.playing = 0  # bumped to stop a Show me playback
        self.frame = panel.Frame(on_resized=on_resized)

    # -- what each app does its own way -----------------------------------------------------------

    def draw(self) -> None:
        """Draw the panel for what is shown now."""
        raise NotImplementedError

    def redraw(self) -> None:
        """Draw what a judgement changed: the panel, and the app where a key may glow."""
        self.draw()

    # -- the same in every app --------------------------------------------------------------------

    @property
    def box(self) -> ft.Container:
        """The panel's box, beside or over the device."""
        return self.frame.box

    async def load(self) -> None:
        """Stored progress, read once when the app starts."""
        text = await self.app.shell.read(PROGRESS_KEY)
        if text:
            with contextlib.suppress(ValueError):
                self.shown.progress = Progress.from_dict(json.loads(text))

    def _save(self) -> None:
        self.app.shell.write(PROGRESS_KEY, json.dumps(self.shown.progress.to_dict()))

    def pick(self, lesson_id: str) -> None:
        self.shown.progress.lesson = lesson_id
        self._changed()

    def set_topic(self, topic: str) -> None:
        """The topic choice: the list shows that topic's lessons, kept with the progress."""
        panel.choose_topic(self.shown, topic)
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
        safe_update(self.box)

    def _finished(self) -> None:
        run = self.run
        if run is None or run.session.lesson.id in self.shown.progress.finished:
            return
        self.shown.progress.finished.add(run.session.lesson.id)
        self._save()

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
        self.redraw()

    def go_on(self) -> None:
        if self.run is not None:
            self.run.session.go_on()
            self.redraw()


class CalculatorLessons[App: CalculatorApp, LessonRun: CalculatorRun](LessonPanel[App, LessonRun]):
    """A CAS calculator's panel: My tutorials (decision 0050) and Show me too."""

    def __init__(
        self,
        app: App,
        built_in: tuple[Lesson, ...],
        on_resized: Callable[[], None],
        mine: Callable[[Callable[[tuple[str, ...]], None]], MyTutorials],
    ) -> None:
        """`mine` makes the app's My tutorials, given what to call when they change."""
        super().__init__(app, built_in, on_resized)
        self.built_in = built_in
        self.mine = mine(self._imported)

    def answering(self) -> bool:
        """Whether the app is still working on the last act."""
        raise NotImplementedError

    def toggle(self) -> None:
        """CASSim > Tutorials: the panel on or off."""
        raise NotImplementedError

    def redraw(self) -> None:
        self.app.refresh()

    async def load(self) -> None:
        """Stored progress and My tutorials, read once when the app starts."""
        await super().load()
        await self.mine.load()
        self.shown.lessons = (*self.built_in, *self.mine.lessons)

    def import_tutorial(self) -> None:
        """The panel's Import tutorial…: a file picked, checked and kept."""
        if self.run is None:
            self.app.page.run_task(self.mine.pick)

    async def import_text(self, text: str) -> None:
        """A tutorial file opened with Doc > Import file…."""
        if self.run is None:
            await self.mine.add(text)

    def _imported(self, new: tuple[str, ...]) -> None:
        """My tutorials has changed: the list again, and after an import the first new lesson
        picked, with the panel on to show it."""
        self.shown.lessons = (*self.built_in, *self.mine.lessons)
        if new:
            panel.show_lesson(self.shown, new[0])
            self.shown.feedback_ok = True
            self.shown.feedback = (
                f"{self.mine.title(new[0])} is now in My tutorials."
                if len(new) == 1
                else f"{len(new)} tutorials are now in My tutorials."
            )
            self._save()
            if not self.on:
                self.toggle()
        self.draw()
        self.app.refresh()

    def remove(self, lesson_id: str) -> None:
        """The panel's Remove this tutorial, after asking."""
        if self.run is None:
            self.mine.ask_remove(lesson_id, self._removed)

    def _removed(self, lesson_id: str) -> None:
        progress = self.shown.progress
        progress.finished.discard(lesson_id)
        if progress.lesson == lesson_id:
            progress.lesson = ""
        self.shown.feedback = ""
        self._save()

    async def _play(self, token: int) -> None:
        """Show me: the route's acts one at a time, each after a pause, waiting for answers.
        Over the device the box tucks itself away as the first act runs, so the screen is seen;
        the student brings it back at the tab, and it stays."""
        first = True
        while token == self.playing and self.run is not None:
            run = self.run
            session = run.session
            if session.waiting is Waiting.FINISHED:
                self.shown.feedback, self.shown.feedback_ok = (
                    "That is the whole lesson. Try Guide me next.",
                    True,
                )
                self.app.refresh()
                return
            await asyncio.sleep(STEP_SECONDS / self.shown.progress.speed)
            if token != self.playing or self.run is not run:
                return
            if self.answering() or session.waiting is Waiting.RESULT:
                continue  # the engine has not answered yet
            if session.waiting is Waiting.DIFFERS:
                session.go_on()
            act = session.next_act
            if act is None:
                run.settled()
            else:
                if first:
                    self.frame.pressed()
                    first = False
                run.perform(act)
            self.app.refresh()
