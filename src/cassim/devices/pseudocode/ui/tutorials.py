"""Tutorials in Pseudocode & Python (SDD-17; Simon, 2026-12-18): the run of a lesson on the Code
view (its gate, and the session's view of the app), the panel beside the code or over it, the
student's program put aside during a lesson, Show me's playback, and stored progress.

The lessons are `cassim.devices.pseudocode.lessons`; the panel is the shared
`cassim.app.tutorials_panel`. The gate judges the buttons a lesson can name and the Examples
menu; typing in the code is always let through, since a lesson's typing step is done when a line
of the code reads as it asks, whichever way it was typed.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from cassim.app import tutorials_panel as panel
from cassim.app.lesson_panel import STEP_SECONDS, LessonPanel, safe_update
from cassim.device.lessons import (
    Act,
    Lesson,
    Menu,
    Mode,
    Session,
    Tap,
    Target,
    Type,
    Verdict,
    Waiting,
    plain,
)
from cassim.devices.pseudocode import lessons
from cassim.devices.pseudocode.typing_aids import convert_region
from cassim.runtime.pseudocode.colouring import colour

if TYPE_CHECKING:
    from cassim.devices.pseudocode.ui.app import CodeApp
    from cassim.doc.library import Current

BESIDE_MIN = 1100  # px of room from which the panel sits beside the code columns
DEVICE_NAME = "Pseudocode & Python"


def _read(line: str) -> str:
    """A line as a typing step compares it: the typing aid's spellings (`<-`) as their symbols
    (`←`), and no spaces."""
    return plain(convert_region(line, 0, len(line)))


def _same_line(got: str, wanted: str) -> bool:
    return _read(got) == _read(wanted)


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the app."""

    def __init__(self, app: CodeApp, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.app = app
        self.session = Session(lesson, self, mode)
        self._act: Act = Tap("")
        self._verdict = Verdict.HARMLESS
        self._pending = False  # an act let through has not finished running
        self.performing = False  # Show me or Back is doing an act: the app's gate stands aside

    # -- the gate (the app asks before a button or an example runs) -----------------------------

    def _judge(self, act: Act) -> bool:
        self._act = act
        self._verdict = self.session.allow(act)
        self._pending = self._verdict is not Verdict.REFUSED
        return self._pending

    def tap(self, name: str) -> bool:
        """A button, by the name a lesson gives it (`lessons.BUTTONS`)."""
        return self._judge(Tap(name))

    def chose(self, path: tuple[str, ...]) -> bool:
        """A menu item, by its path (Doc, Examples, Intro, Loop (Fibonacci))."""
        return self._judge(Menu(path))

    def ran(self) -> None:
        """The act let through has run."""
        if self._pending:
            self._pending = False
            self.session.acted(self._act, self._verdict)

    def settled(self) -> None:
        """The code or the trace changed by itself: see what is finished (not while an act let
        through is still running: it finishes when it has run)."""
        if not self._pending:
            self.session.settled()

    # -- the app, as the session sees it --------------------------------------------------------

    def entry(self) -> str:
        return self.app.source()

    def same_entry(self, got: str, wanted: str) -> bool:
        """A typing step is done when any line of the code reads as it asks: spaces aside, and
        `<-` as `←` (the typing aid's spellings)."""
        return any(_same_line(line, wanted) for line in got.splitlines())

    def after_cursor(self) -> str:
        return ""

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """How far along `wanted` the line nearest to it is (0 when none has started it):
        never None, since there is no key to glow and Backspace is not the only way back."""
        want = _read(wanted)
        have = [_read(line) for line in got.splitlines()]
        return max((len(line) for line in have if line and want.startswith(line)), default=0)

    def result(self) -> str | None:
        lines = self.output()
        return lines[-1] if lines else ""

    def same_value(self, got: str, expected: str) -> bool:
        return plain(got) == plain(expected)

    def output(self) -> list[str]:
        app = self.app
        return [] if app.result is None else [str(line) for line in app.result.output]

    def holds(self, check: str) -> bool:
        return all(self._holds(part) for part in lessons.check_parts(check))

    def _holds(self, part: str) -> bool:
        app = self.app
        if part.startswith(lessons.OUTPUT):
            wanted = part[len(lessons.OUTPUT) :]
            return any(self.same_value(line, wanted) for line in self.output())
        last = app.result is not None and app.cursor >= app.last_cursor()
        answers = {
            "ran": app.result is not None,
            "first": app.result is not None and app.cursor == 0,
            "last": last,
            "horizontal": app.trace_mode == "horizontal",
            "vertical": app.trace_mode == "vertical",
            "pseudocode": app.language == "pseudocode",
            "python": app.language == "python",
        }
        return answers.get(part, False)

    def harmless(self, act: Act) -> bool:
        return False

    def types(self, act: Act) -> bool:
        return isinstance(act, Type)

    async def perform(self, act: Act) -> None:
        """Do `act` as the student would (Show me, and Back's replay)."""
        self.performing = self._pending = True  # judged when it has run, not part way
        try:
            await self._perform(act)
        finally:
            self.performing = False
        self._act, self._verdict = act, self.session.allow(act)
        self.ran()

    async def _perform(self, act: Act) -> None:
        app = self.app
        match act:
            case Menu(path):
                program = lessons.example_at(path)
                if program is not None:
                    app.load_lesson_program(program)
            case Type(text):
                source = app.source()
                indent = "  " if _in_block(source) else ""
                joiner = "\n" if source and not source.endswith("\n") else ""
                app.set_lesson_source(source + joiner + indent + text)
            case Tap("Run"):
                await app.run_code(None)
            case Tap(name):
                app.press(name)
            case _:
                pass


def _in_block(source: str) -> bool:
    """Whether the next line Show me types goes inside an open `for` (indented)."""
    depth = 0
    for line in source.splitlines():
        word = line.strip()
        if word.startswith(("for ", "while ", "if ")):
            depth += 1
        elif word.startswith("end"):
            depth = max(0, depth - 1)
    return depth > 0


class Tutorials(LessonPanel["CodeApp", "LessonRun"]):
    """The Tutorials panel's state in the app: whether it is on, the lesson open, and the
    student's program while it is put aside."""

    def __init__(self, app: CodeApp) -> None:
        super().__init__(app, lessons.LESSONS, app.arrange)
        self.stash: str | None = None  # the student's program, during a lesson
        # and its place in the saved programs: during a lesson Save asks for a name rather than
        # writing the lesson's code over it (code review, 2026-12-19)
        self.stash_current: Current | None = None
        self.stash_trace = "vertical"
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
            topic=self.set_topic,
        )

    def beside(self, room: float, *, stacked: bool) -> bool:
        """Whether there is room for the panel beside the code (else it goes over it)."""
        return not stacked and room >= BESIDE_MIN

    def toggle(self) -> None:
        """CASSim > Tutorials: the panel on or off; off ends a lesson and brings the student's
        program back."""
        if self.on:
            if self.run is not None:
                self.stop()
            self.on = False
            self.frame.visible = False
        else:
            self.on = True
            self.frame.visible = True
        self.app.arrange()
        self.app.refresh_cassim_menu()
        safe_update(self.app.cassim_menu)
        self.draw()

    # -- drawing --------------------------------------------------------------------------------

    def draw(self) -> None:
        """Draw the panel for what is shown now."""
        if not self.on:
            return
        run = self.run
        if run is not None:
            run.settled()
            session = run.session
            if session.finished and session.mode is not Mode.TEST:
                self._finished()
        self.frame.follow(self.shown.session)
        theme = self.app.theme
        look = panel.Look(
            theme,
            DEVICE_NAME,
            self.target_text,
            width=self.frame.width,
            compact=not self.frame.beside,
            text_scale=self.app.text_scale,
            code=panel.CodeLook(self.app.code_font, self.code_colours),
        )
        self.frame.fill(
            panel.build(self.shown, self.actions, look), theme, panel.strip(self.shown, look)
        )
        safe_update(self.box)
        safe_update(self.frame.tab)

    def target_text(self, target: Target) -> str:
        """What the panel's Next box says: the button, the menu item, or the line to type."""
        match target.act:
            case Menu(path):
                return panel.short_label(path[-1])
            case Type(text):
                return f"`{panel.short_label(text)}`"  # drawn as the code editor shows code
            case Tap(name):
                return name
            case _:
                return str(target.act)

    def code_colours(self, code: str) -> list[tuple[str, str]]:
        """Code to type in a lesson, coloured as the Code pane colours it (Simon, 2026-12-20)."""
        app = self.app
        pieces: list[tuple[str, str]] = []
        for number, line in enumerate(colour(code, app.language)):
            if number:
                pieces.append(("\n", app.theme.panel_text))
            pieces += [(text, app.colour_of(kind)) for text, kind in line]
        return pieces

    def changed(self) -> None:
        """The code or the trace changed outside the gate (typing, the slider)."""
        if self.run is not None:
            self.run.settled()
            self.draw()

    def tapped(self, name: str) -> bool:
        """The gate on a button: True when it may run. A refusal redraws the panel's hint."""
        run = self.run
        if run is None or run.performing:
            return True
        if run.tap(name):
            return True
        self._refused()
        return False

    def chose(self, path: tuple[str, ...]) -> bool:
        run = self.run
        if run is None or run.performing:
            return True
        if run.chose(path):
            return True
        self._refused()
        return False

    def ran(self) -> None:
        """A button or menu item the gate let through has run."""
        if self.run is not None and not self.run.performing:
            self.run.ran()
            self.draw()

    def _refused(self) -> None:
        run = self.run
        if run is not None:
            self.frame.pressed(panel.refused(run.session.target(), self.target_text))
        self.draw()

    # -- the panel's actions --------------------------------------------------------------------

    def _open(self, lesson: Lesson) -> None:
        """The lesson's start in the Code view: its program (none yet), in Pseudocode, with the
        vertical trace, and the gate on."""
        app = self.app
        app.set_language("pseudocode")
        app.change_trace_layout("vertical")
        if app.trace_pane.collapsed:  # the lessons are about the trace: it must show
            app.trace_pane.toggle_collapsed()
        app.set_lesson_source("")
        app.console.value = ""
        safe_update(app.console)
        self.run = LessonRun(app, lesson, self.shown.progress.mode)
        self.shown.session = self.run.session
        self.run.session.on_act = self._acted

    def _acted(self, act: Act, verdict: Verdict) -> None:
        """Over the code the box tucks itself away at a button the student presses, so the
        trace can be seen (SDD-17 section 3.3); Show me's own acts are its playback's."""
        run = self.run
        if run is None or run.session.mode is Mode.SHOW or verdict is Verdict.REFUSED:
            return
        self.frame.pressed()

    def start(self) -> None:
        """Start, Play or Start test: the student's program is put aside until the end."""
        lesson = panel.lesson_shown(self.shown)
        if self.run is not None or lesson is None or self.app.running:
            return
        app = self.app
        self.stash = app.dump_program()
        self.stash_trace = app.trace_mode
        self.stash_current = app.saved.current
        app.saved.unsaved()
        self.shown.progress.lesson = lesson.id
        self.shown.feedback = ""
        self._open(lesson)
        self._save()
        self.draw()
        if self.shown.progress.mode is Mode.SHOW:
            self.playing += 1
            app.page.run_task(self._play, self.playing)

    def stop(self) -> None:
        """End (and Tutorials off): the gate goes and the student's own program comes back."""
        app = self.app
        self.playing += 1
        self.run = None
        self.shown.session = None
        self.shown.feedback = ""
        stash, self.stash = self.stash, None
        current, self.stash_current = self.stash_current, None
        if stash is not None:
            app.restore_program(stash)
            app.change_trace_layout(self.stash_trace)
        if current is not None:
            app.saved.remember(current)
        self.draw()

    def back(self) -> None:
        """Back: the lesson's start again, with the earlier steps replayed unseen."""
        if self.run is None or self.app.running:
            return
        self.playing += 1
        self.app.page.run_task(self._back)

    async def _back(self) -> None:
        run = self.run
        if run is None:
            return
        todo = run.session.back()
        await self._replay(run.session.lesson, todo, run.session.step)

    async def _replay(self, lesson: Lesson, acts: list[Act], step: int) -> None:
        self._open(lesson)
        new = self.run
        assert new is not None
        session = new.session
        for act in acts:
            await new.perform(act)
        session.step, session.done_acts, session.hint = step, 0, ""
        self.draw()

    def restart(self) -> None:
        run = self.run
        if run is None or self.app.running:
            return
        self.playing += 1
        self._open(run.session.lesson)
        self.draw()
        if self.shown.progress.mode is Mode.SHOW:
            self.app.page.run_task(self._play, self.playing)

    async def _play(self, token: int) -> None:
        """Show me: the route's acts one at a time, each after a pause."""
        first = True
        while token == self.playing and self.run is not None:
            run = self.run
            session = run.session
            if session.waiting is Waiting.FINISHED:
                self.shown.feedback, self.shown.feedback_ok = (
                    "That is the whole lesson. Try Guide me next.",
                    True,
                )
                self.draw()
                return
            await asyncio.sleep(STEP_SECONDS / self.shown.progress.speed)
            if token != self.playing or self.run is not run:
                return
            if self.app.running:
                continue
            if session.waiting is Waiting.DIFFERS:
                session.go_on()
            act = session.next_act
            if act is None:
                run.settled()
            else:
                if first:
                    self.frame.pressed()
                    first = False
                await run.perform(act)
            self.draw()
