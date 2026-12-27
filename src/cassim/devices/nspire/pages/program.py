"""The Program Editor page: a function or program written over several lines, then checked and
stored in the Problem (FR-PROG-002, SDD-09 section 6).

It is a Notes page with one block of text and no Math Boxes, so it has the same text box, keys
and cursor (`pages/notes`). **Check syntax & store** (ctrl+B) reads the text here, which puts the
cursor where a mistake is, and then sends it to the engine as a Calculator entry would be.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypeGuard

from cassim.core import ast
from cassim.core.builtin_names import is_function_name
from cassim.core.dialect import default_dialect
from cassim.core.errors import TISyntaxError
from cassim.core.scope import Function, definition
from cassim.core.settings import variable_key
from cassim.device.editor import MARK
from cassim.device.engine import RemoteSession, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.menus import MENU, MenuItem, sub, todo
from cassim.devices.nspire.pages.notes import MAX_LENGTH, Block, Notes

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Sequence

    from cassim.core.results import VariableInfo
    from cassim.doc.document import Page, PageType, Problem

ACTION = "program"  # the key action's name: `new:<Func or Prgm>:<name>`, `open:<name>`, ...
_NAME = re.compile(r"[^\W\d_]\w{0,15}")


@dataclass
class ProgramPage(Notes):
    name: str = ""
    message: str = ""  # what the last check said, shown above the text
    stored: str = ""  # the text as it was last stored
    mistaken: bool = False  # the last check found a mistake
    sought: str = ""  # what Find looked for last
    asks_name: bool = False  # a new page: its New dialog is still to be opened
    keeps: bool = False  # opened from a file, where its definition was the one in use

    @property
    def text(self) -> str:
        return self.blocks[0].text

    @property
    def title(self) -> str:
        """The name, with a `*` while there is something that has not been stored."""
        star = "*" if self.text != self.stored else ""
        return f"{star}{self.name}" if self.name else "Program Editor"

    def show(self, text: str, cursor: int | None = None) -> None:
        self.blocks[0].text = text[:MAX_LENGTH]
        self.current = 0
        self.start = self.end = len(text) if cursor is None else cursor
        self.pushed = True

    def new(self, kind: str, name: str) -> None:
        """An empty function or program. The cursor goes where its first line will be typed, or
        for a function between the brackets, as it always has a parameter."""
        self.name, self.asks_name, self.message = name, False, ""
        head = f"Define {name}("
        text = f"{head})=\n{kind}\n\nEnd{kind}"
        self.show(text, len(head) if kind == "Func" else text.index("\n\n") + 1)

    def open(self, variable: VariableInfo) -> None:
        self.name, self.asks_name, self.message = variable.name, False, ""
        self.show(listing(variable.source), 0)
        self.stored = self.text

    def check(self, *, store: bool) -> None:
        """Read the text; a mistake is said and has the cursor. Then store it."""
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
            self._sent = self.text
            self._work_out(self.blocks[0])

    _sent = ""

    def _placed(self, block: Block, result: str) -> None:
        """The engine's answer to a store: `Done`, or why not."""
        if result == "Done":
            self.stored, result = self._sent, f"Stored {self.name}"
        else:
            self.mistaken = True
        self.message = result

    @property
    def definition(self) -> tuple[str, str]:
        """The name of what was stored, and its row's `source` in the variable list. Empty when
        nothing was."""
        session = self.session
        if session is None or not self.stored:
            return "", ""
        try:
            statements = default_dialect().parse(self.stored).statements
        except TISyntaxError:
            return "", ""
        if _defined(statements) is None:
            return "", ""
        (statement,) = statements
        assert isinstance(statement, ast.Define | ast.Assign)
        target = statement.target
        assert isinstance(target, ast.Call)
        body = statement.body if isinstance(statement, ast.Define) else statement.value
        name = variable_key(session.settings, target.func)
        given = [variable_key(session.settings, a.text) for a in target.args if _is_name(a)]
        return name, definition(name, Function(tuple(given), body))

    @property
    def is_current(self) -> bool:
        """Whether the Problem's definition is the one stored from here."""
        name, source = self.definition
        if self.session is None or not name:
            return False
        return any(row.name == name and row.source == source for row in self.session.variables())

    def put_back(self) -> None:
        """Store again what was stored, when the document is opened."""
        if self.session is None or not self.definition[0]:
            return
        if isinstance(self.session, RemoteSession):
            self.session.outbox.append(graph_calc_op(-1, self.stored))  # no answer wanted
        else:
            self.session.preview(self.stored)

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

    def insert_math_box(self) -> None:
        """There are none here."""

    def evaluate(self, *, approximate: bool = False, replace: bool = False) -> bool:
        return False  # Enter is a new line

    def typed(self, argument: str) -> None:
        super().typed(argument)
        self.message = ""

    def perform(self, binding: Binding) -> bool:
        if binding.action == "insert_linear":
            text = binding.arg
            before, _, after = text.partition(MARK)
            self._replace(before + after)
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


def listing(source: str) -> str:
    """A variable's `Define f(x)=Func:…:EndFunc` as the editor shows it. One that was typed over
    several lines keeps them; one typed on one line is set out, a statement to a line."""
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


def new_wizard() -> Wizard:
    return Wizard(
        "New program",
        (
            Field("name", "Name"),
            Field("kind", "Type", "Prgm", choices=(("Prgm", "Program"), ("Func", "Function"))),
            Field(
                "library",
                "Library access",
                "none",
                choices=(("none", "None"), ("priv", "LibPriv"), ("pub", "LibPub")),
                greyed=("priv", "pub"),
            ),
        ),
        steps=lambda values: [Binding(ACTION, f"new:{values['kind']}:{values['name']}")],
        check=lambda values: _name_problems(dict(values)),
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
    """What to trace: a call with its values put in (FR-PROG-003). It is run as an entry is."""
    return Wizard(
        "Trace",
        (Field("entry", "Entry", entry),),
        message="A call to a function or program, such as f(3)",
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


def program_menu() -> MenuItem:
    """The page's Menu, in the device's order (to be checked on the emulator, BU)."""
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
                MenuItem("Trace…", ACTION, "trace", hint="CASSim, Ctrl+T"),
            ),
            sub("Define variables", "3", MenuItem("Local", local.action, local.arg, key="1")),
            _device_menu("Control", "4"),
            _device_menu("Transfer", "5"),
            _device_menu("I/O", "6"),
            _device_menu("Mode", "7"),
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
    }


def load_program(
    _page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[ProgramPage, None, ProgramPage]:
    """The page as it was. The definition it had stored is stored again, though what is written
    may have changed since: no entry of a Calculator page holds it."""
    yield from ()
    text = data.get("text")
    text = text[:MAX_LENGTH] if isinstance(text, str) else ""
    page = ProgramPage(problem.session, [Block(text)], name=str(data.get("name", "")))
    stored = data.get("stored")
    if isinstance(stored, str):
        page.stored = stored[:MAX_LENGTH]
        page.put_back()
        page.keeps = data.get("current") is not False
    return page


def after_program(page: ProgramPage) -> None:
    """Once more after the Calculator pages' entries, which may define the same name as it was
    before this page changed it; not if one of them had the last word."""
    if page.keeps:
        page.put_back()
