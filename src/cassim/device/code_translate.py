"""A Program Editor page from one of its three languages to another (SDD-19 parts 5 and 6,
FR-RUN-011): the calculator's own Basic, pseudocode or Python, each through
pseudocode. Nothing here runs a program."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TISyntaxError
from cassim.device.code_from_basic import Reader, to_pseudocode
from cassim.device.code_text import CodeMistake, read_code
from cassim.device.code_to_basic import Writer, to_basic, walk
from cassim.runtime.pseudocode import (
    TRANSLATION_MARKER,
    comments,
    pseudocode_to_python,
    tree,
)
from cassim.runtime.pseudocode.autoformat import format_pseudocode
from cassim.runtime.pseudocode.errors import PseudocodeError
from cassim.runtime.pseudocode.from_python import pseudocode_and_tree
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.printer import PrintError
from cassim.runtime.pseudocode.translation_error import TranslationError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from cassim.core.dialect import Dialect


@dataclass(frozen=True)
class Basic:
    """A calculator's own language."""

    name: str
    reader: type[Reader]
    writer: type[Writer]

    def language(self, language: str) -> str:
        """The name of one of a page's three, as `ProgramPage.language` has them."""
        return {"": self.name, "pseudocode": "Pseudocode", "python": "Python"}[language]


TI_BASIC = Basic("TI-Basic", Reader, Writer)


def translated(  # noqa: PLR0913 (a page, the two languages and the calculator's)
    text: str,
    start: str,
    target: str,
    *,
    name: str,
    dialect: Dialect,
    is_command: Callable[[str], bool],
    indent: int = 2,
    notes: list[str] | None = None,
    basic: Basic = TI_BASIC,
) -> str:
    """The page called `name`, whose `text` is in the language `start`, in `target`; both as
    `ProgramPage.language` has them. `CodeMistake` says what cannot be, with its line in
    `text`. `notes` is given what is not quite the same."""
    if start == target:
        return text
    at: Callable[[int], int] = int  # a line of the pseudocode, as one of `text`
    try:
        told = [] if notes is None else notes
        middle, program = _as_pseudocode(text, start, name, dialect, told, basic)
        parsed = parse(middle)
        if program is not None:
            at = _line_finder(parsed, program)
            _keep_reads(parsed, program)
        if target == "":
            try:
                written = to_basic(
                    name,
                    parsed,
                    dialect=dialect,
                    is_command=is_command,
                    kind=basic.writer,
                    notes=told,
                )
            except CodeMistake as mistake:
                raise CodeMistake(at(mistake.line), mistake.said) from None
            dialect.parse(written)  # it is to read back, or is not offered
            return written
        if target == "pseudocode":
            if names := _asked_as_text(parsed):
                told.append(f"{names}: input takes a number where one is typed, and else text")
            return format_pseudocode(middle, indent).text
        _ask_in_one_line(parsed.body)
        whole = pseudocode_to_python(parsed, indent=indent, number_input="input_num")
        code = whole.partition(TRANSLATION_MARKER)[2].strip("\n") + "\n"
        try:
            read_code("python", code)
        except CodeMistake as mistake:  # its line is one of the new code's
            raise CodeMistake(0, mistake.said) from None
    except TISyntaxError as error:
        line = text.count("\n", 0, error.pos) + 1 if start == "" else 0
        said = error.message_in(dialect) + (f": {error.hint}" if error.hint else "")
        raise CodeMistake(line, said) from None
    except TranslationError as error:
        said = f"{error.construct}: {error.detail}" if error.detail else error.construct
        raise CodeMistake(at(error.line), said) from None
    except PseudocodeError as error:
        raise CodeMistake(at(error.line), error.message) from None
    except (PrintError, RecursionError) as error:
        raise CodeMistake(0, str(error) or "that is nested too deeply") from None
    return code


def _inputs(program: tree.Program) -> list[tree.Input]:
    return [node for node in walk(program.body) if isinstance(node, tree.Input)]


def _keep_reads(written: tree.Program, source: tree.Program) -> None:
    """Whether each `input` is for text or a number, which pseudocode has no words for."""
    for ours, theirs in zip(_inputs(written), _inputs(source), strict=False):
        ours.read = theirs.read


def _ask_in_one_line(body: list[tree.Stmt]) -> None:
    """`print "Radius?"` and `input r` as one `r = input_num("Radius?")`, whose words are in the
    box that asks."""
    for number in range(len(body) - 1, -1, -1):
        stmt = body[number]
        match stmt:
            case tree.If(branches=branches, orelse=orelse):
                for _, inside, _ in branches:
                    _ask_in_one_line(inside)
                _ask_in_one_line(orelse or [])
            case tree.Input() if number and not stmt.prompt:
                match body[number - 1]:
                    case tree.Print(items=[tree.Str(value=asked)]) if asked.strip():
                        stmt.prompt = asked
                        del body[number - 1]
            case _:
                inside = getattr(stmt, "body", None)
                if isinstance(inside, list):  # that of `f(x) = …` is an expression
                    _ask_in_one_line(inside)


def _asked_as_text(program: tree.Program) -> str:
    """The variables given text that is typed."""
    asked = [each.target for each in _inputs(program) if each.read == "text"]
    return ", ".join(dict.fromkeys(each.name for each in asked if isinstance(each, tree.Name)))


def _line_finder(written: tree.Program, source: tree.Program) -> Callable[[int], int]:
    """From a line of the pseudocode `written` to the line it came from: `source` is the same
    tree, whose statements have the lines of the page they were read from."""
    theirs, ours = list(_lines(written.body)), list(_lines(source.body))
    if len(theirs) != len(ours):
        return lambda _: 0
    lines = dict(zip(theirs, ours, strict=True))

    def found(line: int) -> int:
        before = [each for each in lines if each <= line]
        return lines[max(before)] if line and before else 0

    return found


def _lines(body: Iterable[tree.Stmt]) -> Iterator[int]:
    """The line of each statement and test, in the order they are written."""
    for stmt in body:
        if isinstance(stmt, tree.ExprStmt) and comments.is_mark(stmt.expr):
            continue  # a comment's place
        if isinstance(stmt, tree.If):
            for _, inside, line in stmt.branches:
                yield line
                yield from _lines(inside)
            yield from _lines(stmt.orelse or ())
            continue
        yield stmt.line
        inside = getattr(stmt, "body", None)
        if isinstance(inside, list):  # the body of `f(x) = …` is an expression
            yield from _lines(inside)
        if isinstance(stmt, tree.RepeatUntil):
            yield stmt.until_line or stmt.line


def _as_pseudocode(  # noqa: PLR0913, PLR0917
    text: str, start: str, name: str, dialect: Dialect, notes: list[str], basic: Basic
) -> tuple[str, tree.Program | None]:
    """The page in pseudocode, and the tree it was written from where it was in another."""
    if start == "pseudocode":
        parse(text)
        return text, None
    if start == "python":
        read_code("python", text)
        return pseudocode_and_tree(text, prompts=True)
    statements = dialect.parse(text).statements
    if len(statements) == 1:
        (statement,) = statements
        body = statement.body if isinstance(statement, ast.Define) else None
        body = statement.value if isinstance(statement, ast.Assign) else body
        target = statement.target if isinstance(statement, ast.Define | ast.Assign) else None
        if isinstance(target, ast.Call) and body is not None and not isinstance(body, ast.Code):
            return to_pseudocode(name, basic.reader(target, body, text), notes)
    raise CodeMistake(1, "the page is to hold one definition: Define name(…)=")
