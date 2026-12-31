"""The Program Editor page: a function or program written over several lines, then checked and
stored in the Problem (FR-PROG-002, SDD-09 section 6). A page may be in pseudocode or Python
instead, which CASSim adds: it stores each function on it (SDD-19 part 4, FR-RUN-011).

It is a page of plain text (`pages/written`), typed in a text box. **Check syntax & store**
(ctrl+B) reads the text here, which puts the cursor where a mistake is, and then sends it to the
engine as a Calculator entry would be.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, TypeGuard

from cassim.core import ast
from cassim.core.builtin_names import is_function_name
from cassim.core.code import LANGUAGES
from cassim.core.dialect import default_dialect
from cassim.core.errors import TISyntaxError
from cassim.core.scope import Function, definition
from cassim.core.settings import variable_key
from cassim.device.code_typing import (
    BLOCKS,
    INDENT,
    INDENTS,
    key_text,
    new_function,
    next_indent,
    set_in,
)
from cassim.device.editor import MARK
from cassim.device.engine import RemoteSession, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.menus import MENU, MenuItem, sub, todo
from cassim.devices.nspire.pages.written import MAX_LENGTH, TextPage

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Sequence

    from cassim.core.results import VariableInfo
    from cassim.doc.document import Page, PageType, Problem

ACTION = "program"  # the key action's name: `new:<Func or Prgm>:<name>`, `open:<name>`, ...
_NAME = re.compile(r"[^\W\d_]\w{0,15}")


@dataclass
class ProgramPage(TextPage):
    name: str = ""
    language: str = ""  # "python" or "pseudocode"; empty for the calculator's own
    message: str = ""  # what the last check said, shown above the text
    stored: str = ""  # the text as it was last stored
    stored_as: str = ""  # and the page's name then, which a program without a name is stored by
    stored_in: str = ""  # and its language then: the page may be in another since
    mistaken: bool = False  # the last check found a mistake
    sought: str = ""  # what Find looked for last
    asks_name: bool = False  # a new page: its New dialog is still to be opened
    indent: int = INDENT  # the spaces a block of code goes in by, the app's setting
    keeps: bool = False  # opened from a file, where its definition was the one in use

    @property
    def title(self) -> str:
        """The name, with a `*` while there is something that has not been stored."""
        star = "*" if self.text != self.stored else ""
        return f"{star}{self.name}" if self.name else "Program Editor"

    @property
    def is_stored(self) -> bool:
        """Whether what is written is what was stored, with no mistake in it."""
        return bool(self.stored) and self.text == self.stored and not self.mistaken

    def show(self, text: str, cursor: int | None = None) -> None:
        self.text = text[:MAX_LENGTH]
        self.start = self.end = len(text) if cursor is None else cursor
        self.pushed = True

    def new(self, kind: str, name: str, language: str = "") -> None:
        """An empty function or program. The cursor goes where its first line will be typed, or
        for a function between the brackets, as it always has a parameter."""
        self.name, self.asks_name, self.message = name, False, ""
        self.language = language if language in LANGUAGES else ""
        if self.language:
            self.show(
                *(new_function(self.language, name, self.indent) if kind == "Func" else ("", 0))
            )
            return
        head = f"Define {name}("
        text = f"{head})=\n{kind}\n\nEnd{kind}"
        self.show(text, len(head) if kind == "Func" else text.index("\n\n") + 1)

    def open(self, variable: VariableInfo) -> None:
        self.name, self.asks_name, self.message = variable.name, False, ""
        code = code_in(variable.source)
        self.language = code.language if code is not None else ""
        if code is not None and code.is_function and self.session is not None:
            # a function of a page that is a program too: the page has the program's name
            whole = str(replace(code, is_function=False))
            rows = self.session.variables()
            self.name = next((r.name for r in rows if r.source.endswith(whole)), self.name)
        self.show(listing(variable.source), 0)
        self.stored, self.stored_as, self.stored_in = self.text, self.name, self.language

    def check(self, *, store: bool) -> None:
        """Read the text; a mistake is said and has the cursor. Then store it."""
        if self.language:
            self._check_code(store=store)
            return
        dialect, self.mistaken = default_dialect(), True
        try:
            statements = dialect.parse(self.text).statements
        except TISyntaxError as error:
            at = min(error.pos, len(self.text))
            line = self.text.count("\n", 0, at) + 1
            said = error.message_in(dialect) + (f": {error.hint}" if error.hint else "")
            self.message = f"Line {line}: {said}"
            self.start = self.end = at
            self.pushed = True
            return
        target = _defined(statements)
        if target is None:
            self.message = "The page is to hold one definition: Define name(…)="
            return
        self.name, self.mistaken = target, False
        self.message = "No mistakes found"
        if store:
            self.message = "Storing…"
            self._sent, self._sent_as, self._sent_in = self.text, self.name, ""
            self._work_out(self.id, self.text, wakes=True)

    def _check_code(self, *, store: bool) -> None:
        from cassim.device.code_text import CodeMistake, definitions  # noqa: PLC0415

        self.mistaken = True
        try:
            found = definitions(self.language, self.text, self.name, is_function_name)
        except CodeMistake as mistake:
            self.message = mistake.said[:1].upper() + mistake.said[1:]
            if mistake.line:
                self.go_to_line(mistake.line)
                self.message = f"Line {mistake.line}: {mistake.said}"
            return
        self.mistaken, self.message = False, "No mistakes found"
        if store:
            if self.name not in found:  # functions only: the page goes by the first one's name
                self.name = next(iter(found))
            self.message = "Storing…"
            self._sent, self._sent_as, self._sent_in = self.text, self.name, self.language
            self._work_out(self.id, ":".join(found.values()), wakes=True)

    @property
    def runs(self) -> str:
        """What Run types on a Calculator page: the program, or else the page's function. It goes
        by what is written: in the browser the engine has yet to say that it is stored."""
        if not self.language:
            return self.name
        found = self._lines_of(self.language, self.text, self.name)
        programs = (n for n, line in found.items() if not _code_of(line).is_function)
        return next(programs, next(iter(found), self.name))

    @staticmethod
    def _lines_of(language: str, text: str, name: str) -> dict[str, str]:
        # here and not above: the engine's worker loads this module, and most documents have no code
        from cassim.device.code_text import CodeMistake, definitions  # noqa: PLC0415

        try:
            return definitions(language, text, name, is_function_name)
        except CodeMistake:
            return {}

    _sent = _sent_as = _sent_in = ""

    def _stored_lines(self) -> dict[str, str]:
        return self._lines_of(self.stored_in, self.stored, self.stored_as)

    def _placed(self, key: int, result: str, *, failed: bool) -> None:
        """The engine's answer to a store: `Done`, or why not."""
        if result == "Done":
            self.stored, self.stored_as = self._sent, self._sent_as
            self.stored_in = self._sent_in
            named = list(self._stored_lines()) if self.stored_in else [self.name]
            result = f"Stored {', '.join(named)}"
        else:
            self.mistaken = True
        self.message = result

    @property
    def definitions(self) -> dict[str, str]:
        """The name of each thing that was stored, and its row's `source` in the variable list.
        Empty when nothing was."""
        if self.session is None or not self.stored:
            return {}
        settings = self.session.settings
        found: dict[str, str] = {}
        lines: Iterable[str] = (self.stored,)
        if self.stored_in:
            lines = self._stored_lines().values()
        for line in lines:
            try:
                statements = default_dialect().parse(line).statements
            except TISyntaxError:
                return {}
            if _defined(statements) is None:
                return {}
            (statement,) = statements
            assert isinstance(statement, ast.Define | ast.Assign)
            target = statement.target
            assert isinstance(target, ast.Call)
            body = statement.body if isinstance(statement, ast.Define) else statement.value
            name = variable_key(settings, target.func)
            given = [variable_key(settings, a.text) for a in target.args if _is_name(a)]
            found[name] = definition(name, Function(tuple(given), body))
        return found

    @property
    def is_current(self) -> bool:
        """Whether the Problem's definitions are the ones stored from here."""
        wanted = self.definitions
        if self.session is None or not wanted:
            return False
        rows = {row.name: row.source for row in self.session.variables()}
        return all(rows.get(name) == source for name, source in wanted.items())

    def put_back(self) -> None:
        """Store again what was stored, when the document is opened. That runs none of it."""
        if self.session is None or not self.definitions:
            return
        line = self.stored
        if self.stored_in:
            line = ":".join(self._stored_lines().values())
        if isinstance(self.session, RemoteSession):
            self.session.outbox.append(graph_calc_op(-1, line))  # no answer wanted
        else:
            self.session.preview(line)

    def translate(self, target: str) -> str:
        """The page in another of the three languages; or why it cannot be, which is returned.
        What it stored stays stored until it is stored again."""
        if target == self.language or target not in ("", *LANGUAGES):
            return ""
        if not self.text.strip() and target:
            self.language, self.message = target, ""
            self.show("")
            return ""
        from cassim.device.code_text import CodeMistake  # noqa: PLC0415
        from cassim.device.code_translate import TI_BASIC, translated  # noqa: PLC0415

        notes: list[str] = []
        try:
            text = translated(
                self.text,
                self.language,
                target,
                name=self.name,
                dialect=default_dialect(),
                is_command=is_function_name,
                indent=self.indent,
                notes=notes,
            )
        except CodeMistake as mistake:
            if mistake.line:
                self.go_to_line(mistake.line)
            at = f"Line {mistake.line}: " if mistake.line else ""
            self.message = f"{at}not written in {TI_BASIC.language(target)}: {mistake.said}"
            return self.message
        self.language, self.mistaken = target, False
        self.show(text, 0)
        self.message = "; ".join([f"{TI_BASIC.language(target)}. Ctrl+B stores it", *notes])
        return ""

    def find(self, wanted: str) -> None:
        """Select the next `wanted` after the cursor, going round to the top. Capitals are not
        told apart, as names in TI-Basic are not."""
        if not wanted:
            return
        self.sought, self.mistaken = wanted, False
        pattern = re.compile(re.escape(wanted), re.IGNORECASE)
        self._clamp()
        found = pattern.search(self.text, self.end) or pattern.search(self.text)
        if found is None:
            self.message = f"“{wanted}” is not here"
            return
        self.start, self.end = found.span()
        self._say_line()

    def go_to_line(self, number: int) -> None:
        lines = self.text.split("\n")
        at = min(max(number, 1), len(lines)) - 1
        self.start = self.end = sum(len(line) + 1 for line in lines[:at])
        self._say_line()

    def _say_line(self) -> None:
        line = self.text.count("\n", 0, self.start) + 1
        self.message, self.pushed = f"Line {line}", True

    def typed(self, text: str) -> None:
        super().typed(text)
        self.message = ""

    def replace(self, new: str) -> None:
        super().replace(new)
        self.message = ""  # `Stored` is no longer so, by the keypad as by the text box

    def perform(self, binding: Binding) -> bool:
        if self.language and binding.action == "enter":
            if not self.focused:
                before = self.text[: self.start]
                line = before.rpartition("\n")[2]
                self.replace("\n" + next_indent(line, self.language, self.indent))
            return True
        if self.language and binding.action == "backspace" and self.start == self.end:
            line = self.text[: self.start].rpartition("\n")[2]
            if line and not line.strip(" "):  # out by a block, as an editor of code does
                self.start -= (len(line) - 1) % self.indent + 1
        if self.language and binding.action == "power":  # x²: a template on other pages
            binding = Binding("insert", f"^{binding.arg}")
        if self.language and binding.action in ("insert", "insert_linear"):
            before = self.text[: self.start] if self.start == self.end else ""
            taken, text = key_text(self.language, binding.arg, before)
            self.start -= taken
            binding = replace(binding, arg=text)
        if binding.action == "insert_linear":
            text = binding.arg
            if self.language:  # a block's lines go as far in as the line it is put on
                text = set_in(text, self.text[: self.start], self.indent)
            before, _, after = text.partition(MARK)
            self.replace(before + after)
            self.start = self.end = self.start - len(after)
            return True
        return super().perform(binding)


def _is_name(node: ast.Expr) -> TypeGuard[ast.Name]:
    return isinstance(node, ast.Name)


def _defined(statements: Sequence[ast.Stmt]) -> str | None:
    """The function or program that the text defines, if that is all it does."""
    if len(statements) != 1:
        return None
    (statement,) = statements
    if isinstance(statement, ast.Define | ast.Assign) and isinstance(statement.target, ast.Call):
        return statement.target.func
    return None


# ---- a stored function as text -------------------------------------------------------------------


def as_define(source: str) -> str:
    """The definition as Recall Definition pastes it: `Define f(x)=…`."""
    return source if source.startswith("Define ") else "Define " + source.replace(":=", "=", 1)


def _code_of(source: str) -> ast.Code:
    found = code_in(source)
    assert found is not None
    return found


def code_in(source: str) -> ast.Code | None:
    """The pseudocode or Python a definition holds, if it is one of those."""
    (statement,) = default_dialect().parse(source).statements
    body = statement.body if isinstance(statement, ast.Define) else None
    return body if isinstance(body, ast.Code) else None


def listing(source: str) -> str:
    """A variable's `Define f(x)=Func:…:EndFunc` as the editor shows it. One that was typed over
    several lines keeps them; one typed on one line is set out, a statement to a line."""
    code = code_in(source)
    if code is not None:
        return code.source
    (statement,) = default_dialect().parse(source).statements
    if isinstance(statement, ast.Define):
        head, _, body = source.removeprefix("Define ").partition("=")
        program = statement.body
    else:
        head, _, body = source.partition(":=")
        program = statement.value if isinstance(statement, ast.Assign) else None
    if not isinstance(program, ast.Program):
        return f"Define {head}={body}"
    if "\n" in body:
        return f"Define {head}=\n{body}"
    word = "Func" if program.is_function else "Prgm"
    return "\n".join((f"Define {head}=", word, *_lines(program.body), f"End{word}"))


def _lines(body: Iterable[ast.Step]) -> list[str]:
    found: list[str] = []

    def block(head: str, inside: Iterable[ast.Step]) -> None:
        found.append(head)
        found.extend(_lines(inside))

    for step in body:
        match step:
            case ast.If(short=True):
                ((condition, inside),) = step.branches
                block(f"If {condition}", inside)
            case ast.If():
                for at, (condition, inside) in enumerate(step.branches):
                    block(f"{'ElseIf' if at else 'If'} {condition} Then", inside)
                if step.otherwise is not None:
                    block("Else", step.otherwise)
                found.append("EndIf")
            case ast.For():
                values = (step.variable, step.low, step.high, *([step.step] if step.step else []))
                block(f"For {','.join(map(str, values))}", step.body)
                found.append("EndFor")
            case ast.Repeat():
                block("Loop" if step.condition is None else f"While {step.condition}", step.body)
                found.append("EndLoop" if step.condition is None else "EndWhile")
            case ast.Try():
                block("Try", step.body)
                block("Else", step.handler)
                found.append("EndTry")
            case _:
                found.append(str(step))
    return found


# ---- the dialogs and the menu --------------------------------------------------------------------


def _name_problems(values: dict[str, str]) -> list[str]:
    name = values.get("name", "")
    if not _NAME.fullmatch(name) or is_function_name(name):
        return ["Name: up to 16 letters and digits, a letter first, and not a command's name"]
    return []


EXTRA = "A CASSim extra: not on the TI-Nspire"  # `cassim.app.extras.said`: no Flet here
# The TI-Nspire has Python, on pages of its own
CODE_EXTRA = "Pseudocode, and Python that the Calculator can use, are CASSim extras"


def new_wizard(language: str = "", *, code: bool = True) -> Wizard:
    """`language` is the one chosen to begin with. `code`: the Document settings let
    the CAS run pseudocode and Python."""
    return Wizard(
        "New program",
        (
            Field("name", "Name"),
            Field("kind", "Type", "Prgm", choices=(("Prgm", "Program"), ("Func", "Function"))),
            Field(
                "language",
                "Language",
                language,
                choices=(("", "TI-Basic"), *LANGUAGES.items()),
                greyed=() if code else tuple(LANGUAGES),
            ),
            Field(
                "library",
                "Library access",
                "none",
                choices=(("none", "None"), ("priv", "LibPriv"), ("pub", "LibPub")),
                greyed=("priv", "pub"),
            ),
        ),
        steps=lambda values: [
            Binding(ACTION, f"new:{values['kind']}:{values['name']}:{values.get('language', '')}")
        ],
        check=lambda values: _name_problems(dict(values)),
        message=CODE_EXTRA if code else "",
        variables=False,
        enter_is_ok=True,
    )


def open_wizard(variables: Iterable[VariableInfo]) -> Wizard:
    names = tuple(row.name for row in variables if row.is_function and row.source)
    if not names:
        return Wizard(
            "Open program",
            (),
            message="This Problem has no functions or programs yet",
            notice=True,
            steps=lambda _: [],
        )
    return Wizard(
        "Open program",
        (Field("name", "Name", names[0], choices=tuple((name, name) for name in names)),),
        steps=lambda values: [Binding(ACTION, f"open:{values['name']}")],
        variables=False,
    )


def find_wizard(page: ProgramPage) -> Wizard:
    return Wizard(
        "Find",
        (Field("text", "Find", page.sought),),
        steps=lambda values: [Binding(ACTION, f"find:{values['text']}")],
        variables=False,
        enter_is_ok=True,
    )


def trace_wizard(entry: str) -> Wizard:
    """What to trace: a call with its values put in (FR-PROG-003). It is run as an entry is. The
    cursor starts inside the call's brackets."""
    inside = len(entry) - 1 if entry.endswith(")") else None
    return Wizard(
        "Trace",
        (Field("entry", "Entry", entry, cursor=inside),),
        message=f"A call to a function or program, such as f(3). {EXTRA}",
        steps=lambda values: [Binding("trace", f"run:{values['entry']}")],
        variables=False,
        enter_is_ok=True,
    )


def line_wizard(page: ProgramPage) -> Wizard:
    last = page.text.count("\n") + 1
    return Wizard(
        "Go to line",
        (Field("line", f"Line (1 to {last})", whole=(1, last)),),
        steps=lambda values: [Binding(ACTION, f"line:{values['line']}")],
        variables=False,
        enter_is_ok=True,
    )


def _device_menu(label: str, key: str) -> MenuItem:
    """A submenu of the Calculator's Functions & programs, at its place in this page's menu."""
    (found,) = (item for item in MENU.items if item.key == "9")
    (chosen,) = (item for item in found.items if item.label == label)
    return sub(label, key, *chosen.items)


def _languages(language: str, key: str, *, code: bool) -> MenuItem:
    """The page in another language (Simon, 2026-12-29): CASSim's own, and greyed where Document
    settings turn code off."""
    choices = (("TI-Basic", ""), ("Pseudocode", "pseudocode"), ("Python", "python"))
    items = (
        MenuItem(
            label,
            ACTION,
            f"language:{name}",
            mark="●" if name == language else "",
            enabled=code or name in ("", language),
        )
        for label, name in choices
    )
    return replace(sub("Language", key, *items), extra=True)


def program_menu(language: str = "", indent: int = INDENT, *, code: bool = True) -> MenuItem:
    """The page's Menu, in the device's order (to be checked on the emulator, BU). A page of code,
    which the device does not have, has its own blocks in place of TI-Basic's statements."""
    if language:
        blocks = (MenuItem(label, "insert_linear", text) for label, text in BLOCKS[language])
        menu = program_menu()
        widths = (
            MenuItem(f"{n} spaces", ACTION, f"indent:{n}", mark="●" if n == indent else "")
            for n in INDENTS
        )
        extra = (sub("Insert", "3", *blocks), replace(sub("Indent", "4", *widths), extra=True))
        extra = (*extra, _languages(language, "5", code=code))
        return MenuItem("Menu", items=(*menu.items[:2], *extra))
    (local,) = (item for item in _device_menu_items() if item.label == "Local")
    return MenuItem(
        "Menu",
        items=(
            sub(
                "Actions",
                "1",
                MenuItem("New…", "add_page", "program", key="1"),
                MenuItem("Open…", ACTION, "choose", key="2"),
                todo("Import…", "3"),
                todo("View…", "4"),
                MenuItem("Find…", ACTION, "find", key="5", hint="Ctrl+F"),
                MenuItem("Go to line…", ACTION, "line", key="6", hint="Ctrl+G"),
            ),
            sub(
                "Check syntax & store",
                "2",
                MenuItem("Check syntax & store", ACTION, "store", key="1", hint="Ctrl+B"),
                MenuItem("Check syntax", ACTION, "check", key="2"),
                MenuItem("Run", ACTION, "run", key="3", hint="Ctrl+R"),
                MenuItem("Trace…", ACTION, "trace", hint="Ctrl+T", extra=True),
            ),
            sub("Define variables", "3", MenuItem("Local", local.action, local.arg, key="1")),
            _device_menu("Control", "4"),
            _device_menu("Transfer", "5"),
            _device_menu("I/O", "6"),
            _device_menu("Mode", "7"),
            _languages(language, "8", code=code),
        ),
    )


def _device_menu_items() -> tuple[MenuItem, ...]:
    return next(item for item in MENU.items if item.key == "9").items


def program_of(page: Page | None) -> ProgramPage | None:
    return page.model if page is not None and isinstance(page.model, ProgramPage) else None


# ---- the page type -------------------------------------------------------------------------------


def new_program(problem: Problem) -> ProgramPage:
    return ProgramPage(problem.session, asks_name=True)


def dump_program(page: ProgramPage) -> dict[str, Any]:
    return {
        "name": page.name,
        "text": page.text,
        "stored": page.stored,
        "current": page.is_current,
        **({"language": page.language} if page.language else {}),
        **({"stored_in": page.stored_in} if page.stored_in != page.language else {}),
        **({"stored_as": page.stored_as} if page.stored_as not in ("", page.name) else {}),
    }


def load_program(
    _page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[ProgramPage, None, ProgramPage]:
    """The page as it was. The definition it had stored is stored again, though what is written
    may have changed since: no entry of a Calculator page holds it."""
    yield from ()
    text = data.get("text")
    text = text[:MAX_LENGTH] if isinstance(text, str) else ""
    page = ProgramPage(problem.session, text=text, name=str(data.get("name", "")))
    if data.get("language") in LANGUAGES:
        page.language = str(data["language"])
    stored = data.get("stored")
    if isinstance(stored, str):
        page.stored = stored[:MAX_LENGTH]
        page.stored_as = str(data.get("stored_as", page.name))
        held = data.get("stored_in", page.language)
        page.stored_in = held if held in LANGUAGES else ""
        page.put_back()
        page.keeps = data.get("current") is not False
    return page


def after_program(page: ProgramPage) -> None:
    """Once more after the Calculator pages' entries, which may define the same name as it was
    before this page changed it; not if one of them had the last word."""
    if page.keeps:
        page.put_back()
