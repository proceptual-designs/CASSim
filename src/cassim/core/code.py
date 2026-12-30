"""Functions and programs in another language, stored in a Problem beside the calculator's own
(SDD-19 part 4, FR-RUN-011).

The core keeps such a function and calls it, and does not know the language: the Problem's `Scope`
holds the `CodeRunner` that does (`device/code_functions.py`). Its definition is one line of text,
as every other's is, so what rebuilds a Problem from text (a file, Cancel, Undo) needs nothing
more: `Define f(x)=Python "…"`, or `Define p()=Python Prgm "…"` for a program. The text in quotes
has its own quotes and lines written as `%22` and `%0A`.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Protocol
from urllib.parse import quote, unquote

if TYPE_CHECKING:
    from cassim.core import ast
    from cassim.core.evaluator import Evaluator
    from cassim.core.live import Steps
    from cassim.core.values import Value

LANGUAGES = {"python": "Python", "pseudocode": "Pseudocode"}
_QUOTED = frozenset(
    '%"\\\r\n\t©@'
)  # what the calculator's own reader would take for something else


_HOLDS_CODE = re.compile(r'= ?(?:Python|Pseudocode) (?:Prgm )?"')


def is_code(source: str) -> bool:
    """Whether a variable's definition holds pseudocode or Python, without reading it whole."""
    return source.startswith("Define ") and _HOLDS_CODE.search(source) is not None


def quoted(source: str) -> str:
    return "".join(quote(char) if char in _QUOTED else char for char in source)


def unquoted(text: str) -> str:
    return unquote(text)


class CodeRunner(Protocol):
    """What runs them. An error is a `TIError` that says which line of the code it was."""

    def call(self, evaluator: Evaluator, code: ast.Code, name: str, args: list[Value]) -> Value:
        """The value of the function `name`, which can read the Problem's variables."""
        ...

    def steps(self, evaluator: Evaluator, code: ast.Code, name: str) -> Steps[None]:
        """The whole of the code, as the program `name`, which can change them too, and can wait
        for a key or an answer in a live run."""
        ...
