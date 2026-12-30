"""What a session hands back: a result row and a variable-list row.

Kept apart from `session.py` so the UI can hold these without importing the engine. In the browser
the UI's worker never loads SymPy; the engine runs in a worker of its own (decision 0027).
"""

from dataclasses import dataclass

from cassim.core.tracing import Trace
from cassim.core.values import Value


@dataclass(frozen=True, slots=True)
class Question:
    """What a running program asks the person: `Request`'s and `RequestStr`'s prompt, or
    `Text`'s message, which only wants OK (FR-PROG-001)."""

    prompt: str
    wants_answer: bool = True
    value: str = ""  # what its box starts with: the variable's present value (run 14, BT7)
    title: str = ""  # its dialog's, where the program gives one (the ClassPad)
    needs_answer: bool = False  # OK does nothing while its box is empty


@dataclass(frozen=True, slots=True)
class Result:
    text: str
    latex: str
    value: Value | None
    error: str | None
    full: str = ""  # the text at 14 digits: what `Ans` stands for in a history line
    warnings: tuple[str, ...] = ()  # shown by the entry's warning triangle (FR-CALC-007)
    hint: str = ""  # with an error: what in particular is wrong, in CASSim's words
    unread: bool = False  # an error found in reading the entry, before any of it was worked out
    printed: tuple[str, ...] = ()  # what the entry's programs showed with Disp (FR-PROG-001)
    # A program stopped to ask this: nothing it did is kept, and the entry is to be run again
    # from its start with one more answer (`Session.eval`)
    asks: Question | None = None
    # The entry ran a program: what it changed in the Problem, a name and its new definition
    # each ("" for one deleted). None: it ran none.
    ran: tuple[tuple[str, str], ...] | None = None
    trace: Trace | None = None  # the statements run, when they were asked for (FR-PROG-003)
    setup: tuple[tuple[str, str], ...] = ()  # the document's settings that a program changed

    @property
    def explained(self) -> str | None:
        """The error with its hint, as a dialog shows it."""
        if self.error is None or not self.hint:
            return self.error
        return f"{self.error}: {self.hint}"


NOT_RUN = "Not run"  # an entry of an opened file whose program or code was not run


@dataclass(frozen=True, slots=True)
class Kept:
    """What an entry that ran a program left, as saved with it: opening the file shows this and
    puts back `changes` (`Result.ran`), and does not run the program again."""

    text: str
    full: str
    error: str | None
    printed: tuple[str, ...]
    changes: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class VariableInfo:
    """One row of the variable list."""

    name: str
    text: str  # the value as linear text, or `f(x)` for a function
    latex: str
    is_function: bool
    items: tuple[str, ...] | None = None  # formatted list items or matrix rows/cells
    source: str = ""  # a restorable TI definition, for the Computer variable-list undo
    locked: bool = False  # by the Nspire's `Lock`: nothing changes or deletes it


def latex_for_markdown(latex: str) -> str:
    r"""Make LaTeX survive Flet's Markdown, which collapses a double backslash to one (0014).

    The TeX row end `\cr` means the same as a row break and passes through unchanged.
    """
    return latex.replace("\\\\", r"\cr ")
