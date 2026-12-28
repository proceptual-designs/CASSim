"""A page of pseudocode or Python read for a Problem: what it defines, and what is wrong with it
(SDD-19 part 4, FR-RUN-011). Nothing here runs it, or loads the CAS: the interface uses this too.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.builtin_names import is_function_name
from cassim.core.scope import Function, definition
from cassim.runtime.pseudocode import python_to_program
from cassim.runtime.pseudocode.errors import PseudocodeError
from cassim.runtime.pseudocode.interp import is_library
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.translation_error import TranslationError
from cassim.runtime.pseudocode.tree import Define, FuncAssign

if TYPE_CHECKING:
    from cassim.runtime.pseudocode.tree import Program


class CodeMistake(Exception):
    """What is wrong with the text, and in which line (0: no one line)."""

    def __init__(self, line: int, said: str) -> None:
        super().__init__(said)
        self.line, self.said = line, said


def read_code(language: str, source: str) -> Program:
    """The program that `source` is, or a `CodeMistake`."""
    try:
        return _read(language, source)
    except TranslationError as error:
        said = f"{error.construct}: {error.detail}" if error.detail else error.construct
        if error.construct != "syntax":
            said = f"CASSim's Python does not have this: {said}"
        raise CodeMistake(error.line, said) from None
    except PseudocodeError as error:
        raise CodeMistake(error.line, error.message) from None
    except RecursionError:
        raise CodeMistake(0, "that is nested too deeply") from None


@lru_cache(maxsize=64)
def _read(language: str, source: str) -> Program:
    return python_to_program(source) if language == "python" else parse(source)


def functions_in(program: Program) -> list[str]:
    return [stmt.name for stmt in program.body if isinstance(stmt, Define | FuncAssign)]


def definitions(language: str, source: str, name: str) -> dict[str, str]:
    """The lines that store what is on a page of code, by the name each defines: every function in
    it, and where there is more than functions and their constants, the program `name()`."""
    program = read_code(language, source)
    found: dict[str, str] = {}
    for stmt in program.body:
        if isinstance(stmt, Define):
            params = tuple(param.name for param in stmt.params)
        elif isinstance(stmt, FuncAssign):
            params = stmt.params
        else:
            continue
        if is_function_name(stmt.name):
            raise CodeMistake(
                stmt.line, f"{stmt.name} is a command of the calculator's: use another name"
            )
        if stmt.name.casefold() in {each.casefold() for each in found}:
            raise CodeMistake(stmt.line, f"{stmt.name} is defined twice")
        body = ast.Code(language, is_function=True, source=source)
        found[stmt.name] = definition(stmt.name, Function(params, body))
    if not program.body:
        raise CodeMistake(0, "there is nothing here to store")
    if not is_library(program):
        while name.casefold() in {each.casefold() for each in found}:
            name += "_run"  # a page named for its function, with lines that try it out
        body = ast.Code(language, is_function=False, source=source)
        found[name] = definition(name, Function((), body))
    return found
