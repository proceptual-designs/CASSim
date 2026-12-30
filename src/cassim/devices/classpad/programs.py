"""The Program application's files and its editor, without the screen (SDD-19 part 5, FR-PROG-005;
user's guide ch. 12).

A file is a program, a text or a function, with its parameter variables in a box of their own.
CASSim's own: it can be written in pseudocode or Python instead, whose text has its functions and
their arguments in it (FR-RUN-011).
Saving one checks it and gives what the engine is to store: a program is
`Define name(a,b)=Prgm…EndPrgm`, whose wrapper is CASSim's own and never shown. Nothing here runs a
program, and a file of an opened document is stored, not run (NFR-SEC-002).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, replace
from functools import lru_cache
from typing import TYPE_CHECKING

from cassim.core import ast, errors
from cassim.core.code import LANGUAGES
from cassim.core.errors import TISyntaxError
from cassim.device.code_typing import (
    INDENT,
    INDENTS,
    MARK,
    key_text,
    new_function,
    next_indent,
    set_in,
)
from cassim.device.program_text import Words
from cassim.devices.classpad import catalog_list, keyboards, menus
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect.syntax import CLEARS, PROGRAM

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

NORMAL, TEXT, FUNCTION = "normal", "text", "function"
TYPES = ((NORMAL, "Program(Normal)"), (TEXT, "Program(Text)"), (FUNCTION, "Function"))
LETTERS = {NORMAL: "N", TEXT: "T", FUNCTION: "F"}  # beside the file's name in the editor
FOLDER = "main"  # the only one CASSim has
LONGEST = 100_000  # characters of a file, as other CASSim pages
MOST_LINES = 1_000  # kept in the output window
LONGEST_NAME = 8  # characters of a name (UG p. 190)
_NAME = re.compile(rf"[^\W\d_]\w{{0,{LONGEST_NAME - 1}}}")
GIVEN = "given"  # the parameter variable box, as the place of a mistake


@lru_cache(maxsize=1)
def _kinds() -> dict[str, str]:
    form = PROGRAM
    return {
        **dict.fromkeys(form.commands, "function"),
        **dict.fromkeys((*form.statements, *form.stops), "keyword"),
        **dict.fromkeys(CLASSPAD.syntax.word_operators, "operator"),
        **dict.fromkeys(("local", "define"), "definition"),
    }


WORDS = Words(
    opens=frozenset({"if", "for", "while", "do", "switch"}),
    closes=frozenset({"ifend", "next", "whileend", "lpwhile", "switchend"}),
    remark="'",
    kinds=_kinds,
    escapes=True,
)


@dataclass(frozen=True)
class Mistake:
    """Why a file will not do, and the place in its text or in its parameter box (`GIVEN`)."""

    said: str
    at: int = 0
    box: str = ""


@dataclass(frozen=True)
class File:
    name: str
    kind: str = NORMAL
    given: str = ""  # the parameter variables, `a,b`
    text: str = ""
    language: str = ""  # "python" or "pseudocode"; empty for ClassPad Basic

    @property
    def stored(self) -> dict[str, str]:
        """What the engine is to store, by name; nothing for a text, or for code that cannot
        be read."""
        if self.language:
            from cassim.device.code_text import CodeMistake, definitions  # noqa: PLC0415

            try:
                return definitions(self.language, self.text, self.name, is_taken)
            except CodeMistake:
                return {}
        return {self.name: self.source} if self.source else {}

    def runs(self, given: str) -> str:
        """The name to call with the Loader's Parameter: in code, its lines where there are some
        and no values, else its function of the file's name, else its first."""
        if not self.language:
            return self.name
        found = self.stored
        lines = [name for name, line in found.items() if not is_function_of_code(line)]
        if lines and not given.strip():
            return lines[0]
        return self.name if self.name in found else next(iter(found), self.name)

    @property
    def head(self) -> str:
        return f"Define {self.name}({self.given})="

    @property
    def source(self) -> str:
        """The definition that a file in ClassPad Basic is; nothing for a text."""
        if self.kind == TEXT:
            return ""
        if self.kind == FUNCTION:
            return self.head + self.text.strip()
        return f"{self.head}Prgm\n{self.text}\nEndPrgm"

    def mistake(self) -> Mistake | None:
        """What is wrong with it. It must read as the one definition it is to be, so that no text
        can end it early and have the rest of itself run when it is stored."""
        if self.kind == TEXT:
            return None
        return self._mistake_in_code() if self.language else self._mistake_in_basic()

    def tidied(self) -> File:
        """With the `=>` that a computer's keyboard has for the store key written as `⇒`, which
        is all that a program takes (check 8, CR3)."""
        if self.language or self.kind != NORMAL or "=>" not in self.text:
            return self
        lines = []
        for line in self.text.split("\n"):
            code = WORDS.code(line)
            parts = zip(re.split("(=>)", code), _cut(line, re.split("(=>)", code)), strict=True)
            lines.append("".join("⇒" if seen == "=>" else as_is for seen, as_is in parts))
        return replace(self, text="\n".join(lines))

    def warning(self) -> str | None:
        """What a program that can be saved does otherwise than it seems to."""
        if self.language or self.kind != NORMAL:
            return None
        try:
            made = CLASSPAD.parse(self.source).statements[0]
        except TISyntaxError:
            return None
        if not isinstance(made, ast.Define) or not isinstance(made.body, ast.Program):
            return None
        steps = made.body.body
        found = next((step for step in returns_in(steps) if id(step) not in final(steps)), None)
        if found is None:
            return None
        return (
            f"{found} sets the program's value, but the lines after it still run on a ClassPad. "
            "To go back there, put Return on the next line."
        )

    def _mistake_in_basic(self) -> Mistake | None:
        start = len(self.head) + (len("Prgm\n") if self.kind == NORMAL else 0)
        try:
            statements = CLASSPAD.parse(self.source).statements
        except TISyntaxError as error:
            said = error.message_in(CLASSPAD) + (f": {error.hint}" if error.hint else "")
            if error.pos < len(self.head):
                return Mistake(said, max(0, error.pos - len(f"Define {self.name}(")), GIVEN)
            return Mistake(said, min(max(0, error.pos - start), len(self.text)))
        made = statements[0] if len(statements) == 1 else None
        if not isinstance(made, ast.Define):
            return Mistake(CLASSPAD.error_message(errors.SYNTAX))
        words = {word.casefold() for word in re.findall(r"[^\W\d]\w*", self.text)}
        plain = self.kind == NORMAL or not words & {*PROGRAM.commands, *PROGRAM.statements}
        if isinstance(made.body, ast.Program) != (self.kind == NORMAL) or not plain:
            return Mistake("A function holds one expression and no commands")
        return None

    def _mistake_in_code(self) -> Mistake | None:
        from cassim.device.code_text import CodeMistake, definitions  # noqa: PLC0415

        try:
            definitions(self.language, self.text, self.name, is_taken)
        except CodeMistake as mistake:
            at = f"Line {mistake.line}: " if mistake.line else ""
            return Mistake(at + mistake.said, line_start(self.text, mistake.line))
        return None

    def translated(self, target: str, indent: int, notes: list[str]) -> File | Mistake:
        """The file in another of the three languages, or why it cannot be. `notes` is given
        what is not quite the same."""
        from cassim.device.code_text import CodeMistake  # noqa: PLC0415
        from cassim.device.code_translate import translated  # noqa: PLC0415
        from cassim.devices.classpad.code_basic import CLASSPAD_BASIC  # noqa: PLC0415

        if not self.text.strip():
            return File(self.name, language=target)
        try:
            text = translated(
                self.text if self.language else self.source,
                self.language,
                target,
                name=self.name,
                dialect=CLASSPAD,
                is_command=is_taken,
                indent=indent,
                notes=notes,
                basic=CLASSPAD_BASIC,
            )
        except CodeMistake as mistake:
            line = mistake.line - (0 if self.language or self.kind == FUNCTION else 1)
            at = f"Line {line}: " if line > 0 else ""
            said = f"{at}not written in {CLASSPAD_BASIC.language(target)}: {mistake.said}"
            return Mistake(said, line_start(self.text, line))
        if target:
            return File(self.name, text=text, language=target)
        found = _file_of(text)
        if found.name != self.name:
            return Mistake(
                f"a ClassPad program is called by its file's name: name the function {self.name}, "
                f"not {found.name}, or save the file as {found.name}"
            )
        return found


def _cut(text: str, parts: list[str]) -> list[str]:
    """`text` cut into lengths of `parts`."""
    found, at = [], 0
    for part in parts:
        found.append(text[at : at + len(part)])
        at += len(part)
    return found


def _blocks(step: ast.Step) -> list[tuple[ast.Step, ...]]:
    match step:
        case ast.If(branches=branches, otherwise=otherwise):
            return [*(body for _, body in branches), otherwise or ()]
        case ast.For(body=body) | ast.Repeat(body=body):
            return [body]
        case ast.Switch(cases=cases):
            return [body for _, body in cases]
    return []


def returns_in(steps: Sequence[ast.Step]) -> Iterator[ast.Return]:
    """Every `Return` that has a value."""
    for step in steps:
        if isinstance(step, ast.Return) and step.value is not None:
            yield step
        for body in _blocks(step):
            yield from returns_in(body)


def final(steps: Sequence[ast.Step], *, ends: bool = True) -> set[int]:
    """The `id` of each `Return a` after which nothing runs. On the ClassPad it sets the
    program's value and the run goes on (check 8, CR16), so it is one at the end of the program
    or with a plain `Return` after it. `ends`: nothing runs after these steps."""
    found: set[int] = set()
    for at, step in enumerate(steps):
        after = steps[at + 1] if at + 1 < len(steps) else None
        last = ends if after is None else after == ast.Return()
        if isinstance(step, ast.Return) and step.value is not None and last:
            found.add(id(step))
        for number, body in enumerate(_blocks(step)):
            leaves = body[-1:] == (ast.Jump("Exit"),)
            if isinstance(step, ast.Switch):  # a case runs on into the next
                stops = last and (leaves or number == len(step.cases) - 1)
                found |= final(body[:-1] if leaves else body, ends=stops)
            else:
                found |= final(body, ends=last and isinstance(step, ast.If))
    return found


def _file_of(definition: str) -> File:
    """`Define name(a,b)=Prgm…EndPrgm` as a file: a function where all it does is return a value."""
    head, _, body = definition.partition(")=")
    name, _, given = head.removeprefix("Define ").partition("(")
    if not body.startswith("Prgm\n"):
        return File(name, FUNCTION, given, body)
    text = body.removeprefix("Prgm\n").removesuffix("EndPrgm").removesuffix("\n")
    if text.startswith("Return ") and "\n" not in text:
        return File(name, FUNCTION, given, text.removeprefix("Return "))
    return File(name, NORMAL, given, text)


def is_function_of_code(line: str) -> bool:
    """Whether a definition in pseudocode or Python is a function, and not the file's lines."""
    return ' Prgm "' not in line.partition("=")[2][:20]


def line_start(text: str, line: int) -> int:
    """The place where a line starts, from 1; the text's start for a line it does not have."""
    return sum(len(each) + 1 for each in text.split("\n")[: max(0, line - 1)])


def is_taken(name: str) -> bool:
    return name in _taken()


@lru_cache(maxsize=1)
def _taken() -> set[str]:
    """The names of the calculator's own functions, commands and system variables."""
    boards = [keyboards.keyboard(name) for name in keyboards.NAMES if name != keyboards.CATALOG]
    typed = {key.text for board in boards for row in board.rows for key in row}
    functions = {text.partition("(")[0] for text in typed if "(" in text}
    return functions | menus.READY | {entry.name for entry in catalog_list.entries()}


def name_problem(name: str) -> str | None:
    """Why a file cannot have this name."""
    if not _NAME.fullmatch(name):
        return "A name has a letter first, and up to 8 letters and digits"
    # `z3` and `z16` are refused (check 8, CR0); which others are is row CS2
    if name in _taken() or name.casefold() in _kinds() or re.fullmatch(r"z\d+", name):
        return f"{name} is a name the calculator uses"
    return None


@dataclass
class Editor:
    """The file open in the Program Editor. It is what `app.program_view.ProgramView` draws."""

    file: File  # as last saved
    text: str = ""
    given: str = ""
    kind: str = NORMAL
    start: int = 0  # the cursor, or a selection from `start` to `end`
    end: int = 0
    pushed: bool = True  # the text was changed here, so the box is to have it
    language: str = ""
    message: str = ""
    sought: str = ""  # what Search looked for last

    @staticmethod
    def of(file: File) -> Editor:
        editor = Editor(file)
        editor.fill(file)
        return editor

    @staticmethod
    def new(file: File, indent: int = INDENT) -> Editor:
        """A new file's. A function in code starts with its first line and `return`."""
        if not file.language:
            return Editor.of(file)
        editor = Editor.of(replace(file, kind=NORMAL))
        if file.kind == FUNCTION:
            editor.show(*new_function(file.language, file.name, indent))
        return editor

    def fill(self, now: File) -> None:
        """What is written is now `now`, which is not saved by this."""
        self.text, self.given, self.kind = now.text, now.given, now.kind
        self.language, self.pushed = now.language, True
        self.start = self.end = 0

    @property
    def title(self) -> str:
        star = "*" if self.changed else ""
        letter = LANGUAGES[self.language] if self.language else LETTERS[self.kind]
        return f"{star}{self.file.name}  {letter}"

    @property
    def changed(self) -> bool:
        return self.now != self.file

    @property
    def now(self) -> File:
        """The file as it is written now."""
        return File(self.file.name, self.kind, self.given.strip(), self.text, self.language)

    def show(self, text: str, at: int) -> None:
        self.text = text[:LONGEST]
        self.start = self.end = min(at, len(self.text))
        self.pushed = True

    def insert(self, text: str) -> None:
        """A menu's command, or a key, in place of the selection."""
        low, high = sorted((self.start, self.end))
        self.show(self.text[:low] + text + self.text[high:], low + len(text))

    def type_code(self, text: str, indent: int) -> None:
        """The same in pseudocode or Python: a key puts in what the language has for it, and a
        new line starts as far in as its block."""
        low = min(self.start, self.end)
        before = self.text[:low]
        if text == "\n":
            line = before.rpartition("\n")[2]
            self.insert("\n" + next_indent(line, self.language, indent))
            return
        taken, text = key_text(self.language, text, before if self.start == self.end else "")
        self.start, self.end = low - taken, max(self.start, self.end)
        self.insert(text)

    def put_block(self, block: str, indent: int) -> None:
        """A block of pseudocode or Python, with the cursor where it is to be filled in."""
        before, _, after = set_in(block, self.text[: self.start], indent).partition(MARK)
        self.insert(before + after)
        self.start = self.end = self.start - len(after)

    def backspace(self) -> None:
        low, high = sorted((self.start, self.end))
        low = max(0, low - 1) if low == high else low
        self.show(self.text[:low] + self.text[high:], low)

    def move(self, across: int = 0, down: int = 0) -> None:
        at = max(0, min(len(self.text), self.end + across))
        if down:
            lines = self.text.split("\n")
            before = self.text[: self.end]
            row, column = before.count("\n"), len(before.rpartition("\n")[2])
            row = max(0, min(len(lines) - 1, row + down))
            at = sum(len(line) + 1 for line in lines[:row]) + min(column, len(lines[row]))
        self.start = self.end = at
        self.pushed = True

    def search(self, words: str) -> bool:
        """Edit ▸ Search: the next place, from the cursor on and then from the top."""
        self.sought = words
        text, wanted = self.text.casefold(), words.casefold()
        found = text.find(wanted, max(self.start, self.end))
        found = text.find(wanted) if found < 0 else found
        if not words or found < 0 or len(text) != len(self.text):
            return False
        self.start, self.end, self.pushed = found, found + len(words), True
        return True

    def point(self, mistake: Mistake) -> None:
        """The cursor where a mistake is."""
        if not mistake.box:
            self.start = self.end = min(mistake.at, len(self.text))
            self.pushed = True

    def point_to_line(self, line: int) -> None:
        """The cursor at the start of a line, from 1."""
        self.start = self.end = min(line_start(self.text, line), len(self.text))
        self.pushed = True


@dataclass
class Output:
    """The Program Output window: it keeps what was shown until it is cleared, over many runs."""

    lines: list[str] = field(default_factory=list)
    _before: list[str] = field(default_factory=list)  # what was there when this run began
    _shown: list[str] = field(default_factory=list)  # and what it has shown

    def start(self) -> None:
        self._before, self._shown = list(self.lines), []

    def hear(self, start: int, lines: list[str]) -> None:
        """A run's lines from `start` on are now `lines`."""
        self._shown[start:] = lines
        if CLEARS in self._shown:
            last = len(self._shown) - self._shown[::-1].index(CLEARS)
            self.lines = self._shown[last:]
        else:
            self.lines = [*self._before, *self._shown]
        del self.lines[:-MOST_LINES]

    def clear(self) -> None:
        self.lines, self._before, self._shown = [], [], []


@dataclass
class Programs:
    """The files, the one the Program Loader names, and the one in the editor."""

    files: dict[str, File] = field(default_factory=dict)
    chosen: str = ""
    parameter: str = ""  # the Loader's box: the values for a run
    editor: Editor | None = None
    indent: int = INDENT  # the spaces a block of pseudocode or Python goes in by

    def holding(self, name: str) -> File | None:
        """The file that defines `name`: it may be one of several functions in code."""
        if name in self.files:
            return self.files[name]
        return next((file for file in self.files.values() if name in file.stored), None)

    def clash(self, file: File) -> str | None:
        """Why a file in code cannot be kept: it defines what another does."""
        others = [each for name, each in self.files.items() if name != file.name]
        for name in file.stored:
            other = next((each for each in others if name in (each.name, *each.stored)), None)
            if other is not None:
                return f"{name} is defined in the file {other.name}: use another name"
        return None

    def named(self, name: str) -> File | None:
        return self.files.get(name)

    def of_kind(self, kind: str) -> list[str]:
        return sorted(name for name, file in self.files.items() if file.kind == kind)

    def runnable(self) -> list[str]:
        """What the Loader lists: programs and texts."""
        return sorted(name for name, file in self.files.items() if file.kind != FUNCTION)

    def keep(self, file: File) -> None:
        self.files[file.name] = file
        if file.kind != FUNCTION:
            self.chosen = file.name

    def forget(self, name: str) -> None:
        self.files.pop(name, None)
        if self.chosen == name:
            self.chosen = ""

    def open(self, name: str) -> None:
        self.editor = Editor.of(self.files[name])

    def call(self) -> str:
        """The entry that runs the Loader's file."""
        given = self.parameter.strip()
        file = self.files.get(self.chosen)
        return f"{self.chosen if file is None else file.runs(given)}({given})"

    def to_dict(self) -> dict[str, object]:
        kept: dict[str, object] = {}
        if self.files:
            kept["files"] = [_kept(file) for file in self.files.values()]
        if self.chosen:
            kept["chosen"] = self.chosen
        if self.parameter:
            kept["parameter"] = self.parameter
        if self.indent != INDENT:
            kept["indent"] = self.indent
        if self.editor is not None:
            kept["open"] = _kept(self.editor.now)
        return kept

    @staticmethod
    def from_dict(raw: object) -> Programs:
        """What a document holds; anything that is not a file is left out."""
        found = Programs()
        if not isinstance(raw, dict):
            return found
        files = raw.get("files")
        for each in files if isinstance(files, list) else ():
            file = _file(each)
            if file is not None:
                found.files[file.name] = file
        chosen, parameter = raw.get("chosen"), raw.get("parameter")
        if isinstance(chosen, str) and chosen in found.runnable():
            found.chosen = chosen
        if isinstance(parameter, str):
            found.parameter = parameter[:LONGEST]
        if raw.get("indent") in INDENTS:
            found.indent = int(raw["indent"])
        now = _file(raw.get("open"))
        if now is not None:
            editor = Editor.of(found.files.get(now.name, File(now.name, now.kind)))
            editor.fill(now)
            found.editor = editor
        return found


def _kept(file: File) -> dict[str, str]:
    return {name: value for name, value in asdict(file).items() if value or name != "language"}


def _file(raw: object) -> File | None:
    match raw:
        case {"name": str(name), "kind": str(kind), "given": str(given), "text": str(text)}:
            language = raw.get("language", "") if isinstance(raw, dict) else ""
            if not isinstance(language, str) or (language and language not in LANGUAGES):
                return None
            if kind in LETTERS and name_problem(name) is None:
                return File(name, kind, given[:LONGEST], text[:LONGEST], language)
    return None


# ---- a run's keys, by the codes a program reads (UG p. 204) -------------------------------------

_KEY_CODES = {
    "x": 60856, "y": 60857, "z": 60858, "×": 60944, "*": 60944, "÷": 47, "/": 47, "^": 94,
    "+": 43, "-": 45, "−": 45, "=": 61, "(": 40, ")": 41, ",": 44, ".": 46, "ᴇ": 147,
    "Enter": 13, "Escape": 12,
    "ArrowUp": 28, "ArrowDown": 29, "ArrowLeft": 30, "ArrowRight": 31, "Backspace": 145,
}  # fmt: skip


def key_code(name: str) -> int | None:
    """The code of a key by its name on a computer or what it types on the device."""
    if len(name) == 1 and name in "0123456789":
        return ord(name)
    return _KEY_CODES.get(name)


_CODE_KEYS = {
    "ArrowUp": "up", "ArrowDown": "down", "ArrowLeft": "left", "ArrowRight": "right",
    "Enter": "enter", "Backspace": "del", "×": "*", "÷": "/",
}  # fmt: skip


def key_text_for_code(name: str) -> str:
    """What `getKey()` gives pseudocode and Python for the same key, as in CASSim's other apps."""
    return _CODE_KEYS.get(name, name if len(name) == 1 else "")
