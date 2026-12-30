"""The Program application's screen (user's guide ch. 12; SDD-19 part 5, FR-PROG-005): the Program
Loader or the Program Editor, with the Program Output window in the lower half.

A program runs live: its lines come as it shows them, its questions are dialogs, and Clear stops
it. Main runs one too, by its name, so the question dialogs and the keys here serve both. An error
opens the editor at its line. The files and the editing are `cassim.devices.classpad.programs`.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from cassim.app.program_trace_view import ProgramTraceView
from cassim.app.program_view import ProgramView
from cassim.core import errors
from cassim.core.code import LANGUAGES
from cassim.core.results import Question, Result
from cassim.core.settings import CodeCalls, Settings
from cassim.device.code_typing import BLOCKS, reindented
from cassim.device.engine import question_from
from cassim.device.keys import Action
from cassim.device.program_trace import Listing, ProgramTrace
from cassim.device.wizard import Field
from cassim.devices.classpad import gsolve, program_menus
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import programs as model
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.ui.box_view import BoxView
from cassim.devices.classpad.ui.statistics_view import computer_dialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.device.live import News
    from cassim.devices.classpad.menus import MenuBar
    from cassim.devices.classpad.ui.app import ClassPadApp, Tool

LOADER, EDITOR = program_menus.LOADER, program_menus.EDITOR  # the windows
PARAMETER, GIVEN, TYPED = "parameter", model.GIVEN, "text"  # what the keys type into
HINT = "Type your program here"
DONE = "Done"
PAUSE = "Pause"  # the title of the question a `Pause` asks
_MOVES = {kb.LEFT: (-1, 0), kb.RIGHT: (1, 0), kb.UP: (0, -1), kb.DOWN: (0, 1)}
_DEVICE_KEYS = {  # the hard keys a program can read, by their names on a computer
    kb.EXE: "Enter",
    kb.BACKSPACE: "Backspace",
    kb.LEFT: "ArrowLeft",
    kb.RIGHT: "ArrowRight",
    kb.UP: "ArrowUp",
    kb.DOWN: "ArrowDown",
}


def menu_bar(window: str = LOADER, language: str = "", indent: int = 0) -> MenuBar:
    if window == LOADER:
        return program_menus.LOADER_MENUS
    if language:
        return program_menus.code_menus(language, indent)
    return program_menus.EDITOR_MENUS


class CodeField:
    """CASSim ▸ Settings: whether this document may have pseudocode and Python, which the
    ClassPad does not (as Noether's Document settings have it)."""

    def __init__(self, settings: Settings, use: Callable[[Settings], None]) -> None:
        self.settings, self.use = settings, use
        self.control = ft.Switch(
            label="Pseudocode and Python in programs", value=settings.code is not CodeCalls.OFF
        )

    def apply(self) -> None:
        code = CodeCalls.ON if self.control.value else CodeCalls.OFF
        if code is not self.settings.code:
            self.use(replace(self.settings, code=code))


class ProgramsView(BoxView):
    """The Program application in a `ClassPadApp`."""

    def __init__(self, host: ClassPadApp) -> None:
        super().__init__(host, menu_bar(LOADER))
        self._bars = {self.bar: self.menus}  # each menu bar's menus, made when it is first shown
        self.programs = model.Programs()
        self.output = model.Output()
        self.window = LOADER
        self.focus = PARAMETER
        self.running = False  # a program, from here or from Main
        self.reads_names = False  # it is code, whose `getKey()` gives a key's name
        self.in_main = False  # it was Main's: its Pause goes on by itself (UG p. 93)
        self.question: Question | None = None  # its dialog is open
        self.shown_text = ""  # the text file in the lower window, in place of the output
        self.boxes = {PARAMETER: self.box(PARAMETER, ""), GIVEN: self.box(GIVEN, "")}
        self.page_view = ProgramView(
            host.theme,
            self._on_page,
            lambda: self.text_size() / 13,
            lambda: host.device and host.keyboard_type() == ft.KeyboardType.NONE,
            hint=HINT,
            words=model.WORDS,
            indent=lambda: self.programs.indent,
            titled=False,
        )
        self.trace_view = ProgramTraceView(host.theme, self._on_trace, lambda: 1.0, model.WORDS)
        self.file_name = ft.Text(weight=ft.FontWeight.W_500)
        self.output_title = ft.Text(
            program_menus.PROGRAM_OUTPUT, weight=ft.FontWeight.W_500, expand=True
        )
        self.output_lines = ft.ListView(expand=True, spacing=0, auto_scroll=True)
        self.lower = ft.Container(expand=2)
        self.part = ft.Column(
            [self.toolbar, ft.Container(self.body, expand=3), self.lower], spacing=2, expand=True
        )

    def _use_bar(self) -> None:
        """The menus of the window and, in the editor, of its file's language."""
        editor = self.programs.editor
        language = "" if editor is None else editor.language
        self.bar = menu_bar(self.window, language, self.programs.indent)
        if self.bar not in self._bars:
            self.menus = []
            self._make_menus(self.bar)
            self._bars[self.bar] = self.menus
        self.menus = self._bars[self.bar]

    # ---- drawing ------------------------------------------------------------------------------

    def tools(self) -> list[Tool]:
        from cassim.devices.classpad.ui.app import Tool  # noqa: PLC0415 (the app imports this)

        icons = ft.Icons
        new = Tool("New file", self.new_file, icon=icons.NOTE_ADD)
        open_ = Tool("Open file", self.open_file, icon=icons.FOLDER_OPEN)
        if self.window == LOADER:
            run = Tool("Run", self.run, icon=icons.PLAY_ARROW)
            if self.running:
                run = Tool("Stop", self.stop, icon=icons.STOP)
            trace = Tool("Trace", lambda: self.run(traced=True), icon=icons.TABLE_ROWS, extra=True)
            editor = Tool(program_menus.PROGRAM_EDITOR, lambda: self.show(EDITOR), icon=icons.EDIT)
            return [run, trace, editor, new, open_]
        loader = Tool(
            program_menus.PROGRAM_LOADER, lambda: self.show(LOADER), icon=icons.PLAY_CIRCLE_OUTLINE
        )
        return [Tool("Save", self.save, icon=icons.SAVE), loader, new, open_]

    def names(self) -> list[str]:
        if self.window == LOADER:
            return [PARAMETER]
        if self.programs.editor is None:
            return []
        return [GIVEN, TYPED] if self._boxed(self.programs.editor) else [TYPED]

    @staticmethod
    def _boxed(editor: model.Editor) -> bool:
        """Whether its arguments have a box of their own: code has them in its text."""
        return editor.kind != model.TEXT and not editor.language

    def label(self, name: str) -> str:
        return name.capitalize()

    def draw(self) -> None:
        host, theme = self.host, self.host.theme
        self.toolbar.visible = not host.device
        if not host.device:
            self.toolbar.controls = [
                ft.OutlinedButton(
                    content=t.label,
                    icon=t.icon,
                    on_click=lambda _, label=t.label: self._tap(label),
                    tooltip=t.tip if t.extra else None,
                )
                for t in self.tools()
            ]
        self.draw_boxes()
        self.page_view.theme = self.trace_view.theme = theme
        self.body.controls = self._loader() if self.window == LOADER else self._editor()
        self.body.scroll = ft.ScrollMode.AUTO if self.window == LOADER else None
        self.lower.content = self._output()

    def _tap(self, label: str) -> None:
        self.host.tap_tool(label)

    def _loader(self) -> list[ft.Control]:
        width = self.text_size() * 6
        names = ft.Dropdown(
            value=self.programs.chosen or None,
            options=[ft.DropdownOption(key=n, text=n) for n in self.programs.runnable()],
            dense=True,
            text_size=self.text_size(),
            color=self.host.theme.screen_text,
            on_select=lambda event: self.choose(event.control.value or ""),
        )

        def row(label: str, control: ft.Control) -> ft.Control:
            return ft.Row([ft.Container(self.words(label), width=width), control], spacing=4)

        rows = [
            self.words(program_menus.PROGRAM_LOADER),
            row("Folder:", self.words(model.FOLDER)),
            row("Name:", names),
            row("Parameter:", self.boxes[PARAMETER]),
        ]
        if not self.programs.runnable():
            rows.append(self.words("There are no programs yet: Edit ▸ New File makes one."))
        return rows

    def _editor(self) -> list[ft.Control]:
        editor = self.programs.editor
        if editor is None:
            return [self.words("No file is open: Edit ▸ New File or Open File.")]
        self.page_view.refresh(editor)
        self.file_name.value, self.file_name.size = editor.title, self.text_size()
        self.file_name.color = self.host.theme.screen_text
        self.boxes[GIVEN].hint_text = "Parameters, such as a,b"
        given = ft.Row(
            [self.file_name, self.boxes[GIVEN]] if self._boxed(editor) else [self.file_name],
            spacing=8,
        )
        return [given, self.page_view.control]

    def _output(self, close: Callable[[], None] | None = None) -> ft.Control:
        """The lower window: what programs have shown, or a text file."""
        theme, size = self.host.theme, self.text_size()
        text = self.shown_text
        self.output_title.value = (
            program_menus.TEXT_CONTENTS if text else program_menus.PROGRAM_OUTPUT
        )
        self.output_title.size, self.output_title.color = size, theme.screen_text
        lines = text.split("\n") if text else self.output.lines
        old = self.output_lines.controls
        if [line.value for line in old if isinstance(line, ft.Text)] != lines or not lines:
            self.output_lines.controls = [
                ft.Text(line, size=size, color=theme.screen_text, selectable=not self.host.device)
                for line in lines
            ]
        for line in self.output_lines.controls:
            if isinstance(line, ft.Text):
                line.size, line.color = size, theme.screen_text
        style = ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=6), color=theme.screen_text)
        heading: list[ft.Control] = [
            self.output_title,
            ft.TextButton(
                program_menus.CLEAR_ALL,
                style=style,
                on_click=lambda _: self._tap_or(self.clear_output, close),
            ),
        ]
        if close is not None:
            heading.append(ft.TextButton("Close", style=style, on_click=lambda _: close()))
        return ft.Container(
            ft.Column([ft.Row(heading, height=size * 2.2), self.output_lines], spacing=0),
            border=ft.Border.only(top=ft.BorderSide(1, theme.chip_edge)),
            padding=ft.Padding.symmetric(horizontal=4),
            expand=True,
        )

    def _tap_or(self, act: Callable[[], None], close: Callable[[], None] | None) -> None:
        """Clear All: a lesson's tap in this application, not in Main's window of it."""
        if close is None:
            self._tap(program_menus.CLEAR_ALL)
        else:
            act()

    def draw_in_main(self) -> None:
        """Main's lower half, once a program run from it has shown something."""
        shown = self.host.program_output.visible
        self.host.program_output.content = self._output(self.close_in_main) if shown else None
        self.host.program_output.height = self.text_size() * 14

    def close_in_main(self) -> None:
        self.host.program_output.visible = False
        self.host.refresh()

    # ---- the windows and their files -----------------------------------------------------------

    def show(self, window: str) -> None:
        self.window = window
        if window == EDITOR and self.programs.editor is None and self.programs.chosen:
            self.programs.open(self.programs.chosen)
            self._fill_given()
        self.focus = PARAMETER if window == LOADER else TYPED
        self._use_bar()
        self.host.refresh()

    def _fill_given(self) -> None:
        editor = self.programs.editor
        self.boxes[GIVEN].value = "" if editor is None else editor.given

    def choose(self, name: str) -> None:
        """The Loader's Name."""
        if name in self.programs.runnable():
            self.programs.chosen = name
            self.host.refresh()

    def _dialog(
        self,
        title: str,
        fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
    ) -> object:
        if self.host.device:

            def again(_: dict[str, str]) -> object:
                return self._dialog(title, fields, check)

            return self.host.open_screen(title, fields, check, elsewhere=again)
        return computer_dialog(self.host, title, fields, check)

    def _leaving(self, then: Callable[[], object]) -> None:
        """Ask before the editor's file goes with changes that are not saved."""
        editor = self.programs.editor
        if editor is None or not editor.changed:
            then()
            return
        self.host.confirm(
            program_menus.CLOSE_FILE,
            f"{editor.file.name} has changes that are not saved. Lose them?",
            then,
        )

    def new_file(self) -> None:
        self._leaving(self._new_file)

    def _new_file(self) -> object:
        fields = (
            Field("kind", "Type", model.NORMAL, model.TYPES),
            Field("folder", "Folder", model.FOLDER, ((model.FOLDER, model.FOLDER),)),
            Field("name", "Name"),
        )
        if self._code_on():
            fields += (Field("language", "Language", "", program_menus.LANGUAGE_CHOICES),)

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            name, kind = values["name"].strip(), values["kind"]
            language = "" if kind == model.TEXT else values.get("language", "")
            problem = self._name_problem(name)
            if problem:
                return problem
            file = model.File(name, kind, language=language)
            return lambda: self._show_editor(model.Editor.new(file, self.programs.indent))

        return self._dialog(program_menus.NEW_FILE, fields, check)

    def _code_on(self) -> bool:
        return self.calculator.settings.code is not CodeCalls.OFF

    def _name_problem(self, name: str) -> str | None:
        """Why a new file cannot have this name. Main's variables share the names."""
        taken = name in self.programs.files or self.calculator.session.is_defined(name)
        return model.name_problem(name) or (f"{name} is in use" if taken else None)

    def _edit(self, file: model.File) -> None:
        self._show_editor(model.Editor.of(file))

    def _show_editor(self, editor: model.Editor) -> None:
        self.programs.editor = editor
        self._fill_given()
        self.show(EDITOR)

    def open_file(self) -> None:
        self._leaving(self._open_file)

    def _open_file(self) -> object:
        """Its Name lists every kind of file, each with its letter."""
        files = self.programs.files
        if not files:
            self.host.shell.notice(
                program_menus.OPEN_FILE, "There are no files yet: Edit ▸ New File."
            )
            return None
        names = tuple((name, model.Editor.of(files[name]).title) for name in sorted(files))
        chosen = self.programs.chosen or names[0][0]
        fields = (
            Field("folder", "Folder", model.FOLDER, ((model.FOLDER, model.FOLDER),)),
            Field("name", "Name", chosen, names),
        )
        return self._dialog(
            program_menus.OPEN_FILE,
            fields,
            lambda values: lambda: self._edit(files[values["name"]]),
        )

    def close_file(self) -> None:
        def close() -> None:
            self.programs.editor = None
            self.show(LOADER)

        self._leaving(close)

    def save(self) -> None:
        editor = self.programs.editor
        if editor is not None and not self.calculator.busy:
            self.host.page.run_task(self.keep, editor.now)

    def save_as(self) -> object:
        editor = self.programs.editor
        if editor is None:
            return None

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            name = values["name"].strip()
            now = editor.now
            file = replace(now, name=name)
            problem = self._name_problem(name)
            return problem or (lambda: self.host.page.run_task(self.keep, file))

        return self._dialog(program_menus.SAVE_FILE_AS, (Field("name", "Name"),), check)

    async def keep(self, file: model.File) -> bool:
        """Check a file and store it; False, with the cursor at the mistake, if it will not do."""
        editor, tidied = self.programs.editor, file.tidied()
        if tidied != file:
            if editor is not None and editor.now == file:
                editor.show(tidied.text, editor.start)
            file = tidied
        mistake = file.mistake()
        if mistake is not None:
            if editor is not None:
                editor.point(mistake)
                self.focus = GIVEN if mistake.box else TYPED
            self.host.shell.notice(gsolve.ERROR_TITLE, mistake.said)
            self.host.refresh()
            return False
        error = self.programs.clash(file) or await self._store(file)
        if error is not None:
            self.host.shell.notice(gsolve.ERROR_TITLE, error)
            return False
        self.programs.keep(file)
        if editor is not None:
            editor.file, editor.message = file, "Saved"
        if (warning := file.warning()) is not None:
            self.host.shell.notice("Saved, with a warning", warning)
        self.host.refresh()
        return True

    async def _store(self, file: model.File) -> str | None:
        """Into the engine. A text is only a file, so one that was a program goes from there."""
        stored = file.stored
        for source in stored.values():
            if (error := (await self.calculator.define(source)).error) is not None:
                return error
        old = self.programs.named(file.name)
        for name in () if old is None else old.stored:  # what it no longer defines
            if name not in stored and self.calculator.session.is_function(name):
                await self.calculator.evaluate(f"DelVar {name}", keep_ans=True)
        return None

    def follow_main(self) -> None:
        """An entry or a program may have deleted a program with DelVar, or Variable Manager."""
        session = self.calculator.session
        for name, file in list(self.programs.files.items()):
            stored = file.stored
            if stored and not any(map(session.is_defined, stored)):
                self.programs.forget(name)

    # ---- running ------------------------------------------------------------------------------

    def run(self, *, traced: bool = False) -> None:
        file = self.programs.named(self.programs.chosen)
        if file is None:
            self.host.shell.notice(program_menus.RUN_PROGRAM, "There is no program to run yet.")
            return
        if file.kind == model.TEXT:
            self.shown_text = file.text
            self.host.refresh()
            return
        if not self.calculator.busy and not self.running:
            self.host.page.run_task(self.work, traced)

    async def work(self, traced: bool = False) -> None:
        """The Loader's program, run to its end. It is always recorded, so that an error can be
        shown at its line."""
        host = self.host
        self.shown_text = ""
        call = self.programs.call()
        self.begin(call, in_main=False)
        host.busy = True
        host.refresh()
        try:
            result = await self.calculator.evaluate(call, heard=self.hear, traced=True)
        except asyncio.CancelledError:
            return
        finally:
            host.busy = False
            self.end()
            host.refresh()
        self.finish(result.printed)
        await self.calculator.set_ans(host.area.ans)  # Main's: this result is in no entry of it
        self.follow_main()
        await host.programs_changed(result.ran or ())
        if result.trace is not None and traced:
            self.host.tracing = ProgramTrace(result.trace, call, self._listing)
        elif result.error is not None:
            self._failed(result)
        else:
            host.shell.notice(DONE, "The program has ended.")
        host.relayout()
        host.lesson_moved()

    def begin(self, entry: str, *, in_main: bool) -> None:
        self.running, self.in_main = True, in_main
        called = map(self.programs.holding, re.findall(r"[^\W\d]\w*(?=\()", entry))
        self.reads_names = any(file is not None and file.language for file in called)
        self.output.start()

    def end(self) -> None:
        """The run is over, or was given up: its dialog goes."""
        self.running = False
        if self.question is not None:
            self.question = None
            self.host.close_question()

    def finish(self, printed: tuple[str, ...]) -> None:
        """All it showed, with what came after the last news."""
        self.output.hear(0, list(printed))
        if self.in_main and printed:
            self.shown_text, self.host.program_output.visible = "", True

    def hear(self, news: News) -> None:
        """The running program has shown something, or asks."""
        self.output.hear(news["start"], news["lines"])
        if self.in_main and self.output.lines:
            self.shown_text, self.host.program_output.visible = "", True
        asks = question_from(news["asks"])
        if asks is not None and self.question is None:
            if self.in_main and asks.title == PAUSE and not asks.prompt:
                self.answer("")
            else:
                self.question = asks
                self.host.ask_question(asks, self.answer)
        self.host.refresh()

    def answer(self, text: str | None) -> None:
        """What was typed in a program's dialog; None for Cancel, which ends the program with
        the error Break."""
        self.question = None
        self.calculator.say({"kind": "answer", "text": text})

    def stop(self) -> None:
        self.host.page.run_task(self.calculator.stop)

    def key(self, name: str) -> None:
        """A key while a program runs: Clear or Esc stops it, and it can read the others."""
        if name == "Escape":
            self.stop()
            return
        code = model.key_code(name)
        text = "" if code is None else str(code)
        if self.reads_names:
            text = model.key_text_for_code(name)
        if text:
            self.calculator.say({"kind": "key", "text": text})

    def device_key(self, key: kb.Key) -> None:
        if key.action in (kb.CLEAR, kb.ESC):
            self.key("Escape")
        else:
            self.key(_DEVICE_KEYS.get(key.action) or key.text)

    def _listing(self, name: str) -> Listing:
        """A program as its editor shows it: without the wrapper it is stored in."""
        file = self.programs.holding(name)
        if file is None or file.kind != model.NORMAL:
            return Listing()
        if file.language:
            return Listing.of_code(file.text, file.language)
        whole = Listing.of(file.source, CLASSPAD)
        places = [at - 1 for at in whole.places]
        places[-1:] = [0]  # where it ends has no line of its own
        return Listing(whole.lines[1:-1], tuple(places))

    def _failed(self, result: Result) -> None:
        """An error's dialog; its OK opens the editor at the line (UG p. 195)."""
        steps = () if result.trace is None else result.trace.steps
        place = next((step for step in reversed(steps) if step.kind == "error"), None)
        if result.error == CLASSPAD.error_message(errors.BREAK):
            place = None  # the person ended it: there is no line to put right
        file = None if place is None else self.programs.holding(place.function)
        said = f"{result.error}: {result.hint}" if result.hint else str(result.error)
        line = 0
        if place is not None and file is not None:
            line = self._listing(place.function).line(place.at)
            said += f"\n{file.name}, line {line}" if line > 0 and not file.language else ""

        def closed() -> None:
            if file is not None and line > 0:
                self._go_to(file.name, line)

        self.host.shell.notice(gsolve.ERROR_TITLE, said, closed)

    def _go_to(self, name: str, line: int) -> None:
        editor = self.programs.editor
        if editor is not None and editor.file.name != name and editor.changed:
            return  # what is written there is not saved: it stays
        if editor is None or editor.file.name != name:
            self.programs.open(name)
            self._fill_given()
        assert self.programs.editor is not None
        self.programs.editor.point_to_line(line)
        self.host.show_app("program")
        self.show(EDITOR)

    def clear_output(self) -> None:
        self.output.clear()
        self.shown_text = ""
        self.host.refresh()

    # ---- the trace, which has the window to itself ---------------------------------------------

    def _on_trace(self, action: Action, argument: str) -> None:
        if action != "trace" or self.host.tracing is None:
            return
        if argument == "close":
            self.host.tracing = None
        else:
            self.host.tracing.move(argument)
        self.host.relayout()
        if self.host.tracing is not None:
            self.host.page.run_task(self.trace_view.follow)

    def draw_trace(self, room: tuple[float, float]) -> ft.Control:
        self.trace_view.room = room
        self.trace_view.refresh(self.host.tracing)
        return self.trace_view.control

    # ---- typing -------------------------------------------------------------------------------

    def _on_page(self, action: Action, argument: str) -> None:
        """The editor's text box: its text, its cursor and whether it has the keys."""
        editor = self.programs.editor
        if editor is None:
            return
        if action == "box_text":
            editor.text, editor.message = argument[: model.LONGEST], ""
            self.page_view.refresh_typed(editor)
            self.file_name.value = editor.title  # its star
            with contextlib.suppress(RuntimeError):  # not on a page (a test)
                self.file_name.update()
            self.host.lesson_moved()
        elif action == "box_caret":
            start, _, end = argument.partition(",")
            editor.start, editor.end, self.focus = int(start), int(end), TYPED
        elif action == "box_focus" and argument == "1":
            self.focus = TYPED

    def _typed(self, name: str, text: str | None) -> None:
        if name == PARAMETER:
            self.programs.parameter = text or ""
        elif self.programs.editor is not None:
            self.programs.editor.given = text or ""

    def exe(self) -> None:
        """EXE in a box: the Loader runs its program; the editor's goes to the text."""
        if self.window == LOADER:
            self.run()
        else:
            self.focus = TYPED
            self.host.refresh()

    def press(self, key: kb.Key) -> bool:
        if self.focus not in self.names():
            self.focus = PARAMETER if self.window == LOADER else TYPED
        editor = self.programs.editor
        if self.window == LOADER or self.focus != TYPED:
            return super().press(key)
        if editor is None:
            return not key.action
        if key.action in _MOVES:
            editor.move(*_MOVES[key.action])
        elif key.action == kb.EXE:
            self._type(editor, "\n")
        elif key.action == kb.BACKSPACE:
            editor.backspace()
        elif key.action == kb.CLEAR:
            return True  # one key does not take a whole program away
        elif key.action:
            return False
        elif editor.language:
            self._type(editor, key.text)
        else:
            editor.show(*kb.typed(editor.text, editor.start, editor.end, key))
        editor.message = ""
        self.host.refresh()
        return True

    def _type(self, editor: model.Editor, text: str) -> None:
        """What a key or a menu types."""
        if editor.language:
            editor.type_code(text, self.programs.indent)
        else:
            editor.insert(text)

    def edit(self, action: str) -> None:
        editor = self.programs.editor
        if self.window == LOADER or self.focus != TYPED or editor is None:
            super().edit(action)
            return
        low, high = sorted((editor.start, editor.end))
        if action in {"cut", "copy"} and low != high:
            self.clip = editor.text[low:high]
            self.host.shell.copy(self.clip)
        if action == "cut" and low != high:
            editor.insert("")
        elif action == "paste":
            self.host.page.run_task(self._paste)
        elif action == "select_all":
            editor.start, editor.end, editor.pushed = 0, len(editor.text), True

    async def _paste(self) -> None:
        editor, text = self.programs.editor, await self.host.shell.pasted() or self.clip
        if editor is not None and text:
            editor.insert(re.sub(r"\r\n?", "\n", text))
            self.host.refresh()

    # ---- the menus ------------------------------------------------------------------------------

    def menu(self, action: str) -> None:
        editor = self.programs.editor
        acts: dict[str, Callable[[], object]] = {
            program_menus.NEW: self.new_file,
            program_menus.OPEN: self.open_file,
            program_menus.CLOSE: self.close_file,
            program_menus.SAVE: self.save,
            program_menus.SAVE_AS: self.save_as,
            program_menus.RUN: self.run,
            program_menus.TRACE: lambda: self.run(traced=True),
            program_menus.EDITOR: lambda: self.show(EDITOR),
            "search": self.new_search,
        }
        if action in acts:
            acts[action]()
            return
        verb, _, rest = action.partition(":")
        if editor is None:
            pass
        elif verb == "insert":
            editor.insert(rest)
            self.focus, editor.message = TYPED, ""
        elif verb == "block":
            editor.put_block(BLOCKS[editor.language][int(rest)][1], self.programs.indent)
            self.focus = TYPED
        elif verb == "language":
            self.translate(editor, rest)
        elif verb == "indent":
            self.programs.indent = int(rest)
            editor.show(reindented(editor.text, self.programs.indent), 0)
            self._use_bar()
        elif verb == "mode":
            self._change_mode(editor, rest)
        elif action == "search_next":
            self._search(editor, editor.sought)
        elif action in ("top", "bottom"):
            editor.start = editor.end = 0 if action == "top" else len(editor.text)
            editor.pushed = True
        else:
            self.edit(action)
        self.host.refresh()

    def translate(self, editor: model.Editor, target: str) -> None:
        """Edit ▸ Language: what is written, in another language. Nothing is saved by it."""
        if target == editor.language:
            return
        title, notes = "Language", list[str]()
        if target and not self._code_on():
            said = "Pseudocode and Python are turned off in CASSim ▸ Settings."
            self.host.shell.notice(title, said)
            return
        if editor.kind == model.TEXT:
            self.host.shell.notice(title, "A text file is not a program.")
            return
        found = editor.now.translated(target, self.programs.indent, notes)
        if isinstance(found, model.Mistake):
            editor.point(found)
            self.host.shell.cannot_translate(found.said, "Cauchy.html#change-the-language")
            return
        editor.fill(found)
        self._fill_given()
        self._use_bar()
        self.focus = TYPED
        if notes:
            name = LANGUAGES.get(target, program_menus.OWN)
            self.host.shell.notice(f"Now in {name}", "\n".join(notes))

    def _change_mode(self, editor: model.Editor, kind: str) -> None:
        if editor.kind == model.FUNCTION:
            self.host.shell.notice(
                program_menus.MODE_CHANGE, "A function cannot be changed to a program."
            )
        else:
            editor.kind = kind

    def new_search(self) -> object:
        editor = self.programs.editor
        if editor is None:
            return None

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            words = values["words"]
            if not words or words.casefold() not in editor.text.casefold():
                return "It is not in the program"
            return lambda: self._search(editor, words)

        return self._dialog("Search", (Field("words", "Search for", editor.sought),), check)

    def _search(self, editor: model.Editor, words: str) -> None:
        if not editor.search(words):
            self.host.shell.notice("Search", "It is not in the program.")
        self.focus = TYPED
        self.host.refresh()

    # ---- a lesson open (`ui.tutorials`) --------------------------------------------------------

    @property
    def writing(self) -> bool:
        """Whether the keys go to the text of a program."""
        return self.window == EDITOR and self.focus == TYPED and self.programs.editor is not None

    def lesson_entry(self) -> str:
        editor = self.programs.editor
        if self.writing and editor is not None:
            return editor.text
        return super().lesson_entry()

    def lesson_type(self, text: str) -> None:
        editor = self.programs.editor
        if self.writing and editor is not None:
            editor.show(text, len(text))
            self.host.refresh()
        else:
            super().lesson_type(text)

    def lesson_taps(self) -> dict[str, Callable[[], object]]:
        return {program_menus.CLEAR_ALL: self.clear_output}

    # ---- the document ---------------------------------------------------------------------------

    def dump(self) -> dict[str, object]:
        return self.programs.to_dict()

    async def load(self, raw: object) -> None:
        """A document's files: each is stored in the engine and none is run. One that will not
        do stays a file, for its editor to say why."""
        self.programs = model.Programs.from_dict(raw)
        self.output.clear()
        self.shown_text, self.host.tracing, self.host.program_output.visible = "", None, False
        self.boxes[PARAMETER].value = self.programs.parameter
        self._fill_given()
        for file in self.programs.files.values():
            if file.mistake() is None:
                for source in file.stored.values():
                    await self.calculator.reopen(source)
        self.window, self.focus = LOADER, PARAMETER
        self._use_bar()
