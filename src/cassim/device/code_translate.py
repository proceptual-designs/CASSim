"""A Program Editor page from one of its three languages to another (SDD-19 part 6, FR-RUN-011):
TI-Basic, pseudocode or Python, each through pseudocode. Nothing here runs a program."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TISyntaxError
from cassim.device.code_from_basic import to_pseudocode
from cassim.device.code_text import CodeMistake, read_code
from cassim.device.code_to_basic import to_basic
from cassim.runtime.pseudocode import (
    TRANSLATION_MARKER,
    pseudocode_to_python,
    python_to_pseudocode,
)
from cassim.runtime.pseudocode.autoformat import format_pseudocode
from cassim.runtime.pseudocode.errors import PseudocodeError
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.printer import PrintError
from cassim.runtime.pseudocode.translation_error import TranslationError

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.core.dialect import Dialect

LANGUAGE_NAMES = {"": "TI-Basic", "pseudocode": "Pseudocode", "python": "Python"}


def translated(  # noqa: PLR0913 (a page, the two languages and the calculator's)
    text: str,
    start: str,
    target: str,
    *,
    name: str,
    dialect: Dialect,
    is_command: Callable[[str], bool],
    indent: int = 2,
) -> str:
    """The page called `name`, whose `text` is in the language `start`, in `target`; both as
    `ProgramPage.language` has them. `CodeMistake` says what cannot be."""
    if start == target:
        return text
    try:
        middle = _as_pseudocode(text, start, name, dialect)
        if target == "":
            written = to_basic(name, parse(middle), dialect, is_command)
            dialect.parse(written)  # it is to read back, or is not offered
            return written
        if target == "pseudocode":
            return format_pseudocode(middle, indent).text
        whole = pseudocode_to_python(middle, indent=indent)
        code = whole.partition(TRANSLATION_MARKER)[2].strip("\n") + "\n"
        read_code("python", code)
    except TISyntaxError as error:
        line = text.count("\n", 0, error.pos) + 1 if start == "" else 0
        raise CodeMistake(line, error.message_in(dialect)) from None
    except TranslationError as error:
        said = f"{error.construct}: {error.detail}" if error.detail else error.construct
        raise CodeMistake(error.line, said) from None
    except PseudocodeError as error:
        raise CodeMistake(error.line, error.message) from None
    except (PrintError, RecursionError) as error:
        raise CodeMistake(0, str(error) or "that is nested too deeply") from None
    return code


def _as_pseudocode(text: str, start: str, name: str, dialect: Dialect) -> str:
    if start == "pseudocode":
        parse(text)
        return text
    if start == "python":
        read_code("python", text)
        return python_to_pseudocode(text)
    statements = dialect.parse(text).statements
    if len(statements) == 1:
        (statement,) = statements
        body = statement.body if isinstance(statement, ast.Define) else None
        body = statement.value if isinstance(statement, ast.Assign) else body
        target = statement.target if isinstance(statement, ast.Define | ast.Assign) else None
        if isinstance(target, ast.Call) and body is not None and not isinstance(body, ast.Code):
            return to_pseudocode(name, target, body, text)
    raise CodeMistake(1, "the page is to hold one definition: Define name(…)=")
