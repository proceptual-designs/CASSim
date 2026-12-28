"""A traced run as it is stepped through: which call is on show, how far, its listing and its
table (FR-PROG-003, SDD-19 part 3). No Flet here; the view is a device's own.

The run is recorded once (`core.tracing`); stepping only shows more or less of it. A call made
inside another is one row of that call's table, and has a table of its own to open. When the
entry makes a single call, as `f(3)` does, that call is shown first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TISyntaxError
from cassim.core.tracing import ENTRY, Trace, TraceStep

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.core.dialect import Dialect


def _last_line(text: str) -> int:
    return text.rstrip().count("\n") + 1


@dataclass(frozen=True)
class Listing:
    """A function or program as lines, and the line each of its statements starts on, with that
    of its `EndPrgm` or `EndFunc` after them."""

    lines: tuple[str, ...] = ()
    places: tuple[int, ...] = ()
    language: str = ""  # "python" or "pseudocode"; empty for the calculator's own

    @staticmethod
    def of(text: str, dialect: Dialect) -> Listing:
        """One in the calculator's own language, as `dialect` reads it."""
        try:
            statements = dialect.parse(text).statements
        except TISyntaxError:
            return Listing()
        body = None
        for statement in statements:
            if isinstance(statement, ast.Define):
                body = statement.body
            elif isinstance(statement, ast.Assign):
                body = statement.value
        if not isinstance(body, ast.Program):
            return Listing()
        places = (*(text.count("\n", 0, at) + 1 for at in body.places), _last_line(text))
        return Listing(tuple(text.split("\n")), places)

    @staticmethod
    def of_code(text: str, language: str) -> Listing:
        """Pseudocode or Python, where a line is a statement (`device/code_trace.py`)."""
        lines = tuple(text.rstrip("\n").split("\n"))
        return Listing(lines, tuple(range(1, len(lines) + 1)), language)

    def line(self, at: int) -> int:
        """The line of statement `at`, from 1; 0 when it has none."""
        return self.places[at] if 0 <= at < len(self.places) else 0


@dataclass(frozen=True)
class TraceRow:
    step: int
    line: int  # 0 for what the entry itself calls
    values: dict[str, str]  # each variable it changed
    note: str  # its test, what it showed, its call, or its error
    is_call: bool


@dataclass
class ProgramTrace:
    """`listing_of` gives a function's or program's listing (an empty one if unknown)."""

    trace: Trace
    entry: str
    listing_of: Callable[[str], Listing]
    cursor: int = 0  # how many rows of the call on show have been run
    call: int = ENTRY
    _outer: list[tuple[int, int]] = field(default_factory=list)  # the calls round it, and where
    _listings: dict[str, Listing] = field(default_factory=dict)

    def __post_init__(self) -> None:
        top = self.steps(ENTRY)
        if len(top) == 1:
            self.call = top[0]

    def steps(self, call: int) -> list[int]:
        return [n for n, step in enumerate(self.trace.steps) if step.call == call]

    @property
    def can_go_out(self) -> bool:
        return bool(self._outer)

    @property
    def title(self) -> str:
        """The call on show and, once it has been run to its end, its value."""
        if self.call == ENTRY:
            return self.entry
        step = self.trace.steps[self.call]
        ended = self.cursor == len(self.rows) and step.returned
        return f"{step.note} → {step.returned}" if ended else step.note

    @property
    def listing(self) -> Listing:
        name = "" if self.call == ENTRY else self.trace.steps[self.call].function
        if name not in self._listings:
            self._listings[name] = self.listing_of(name) if name else Listing()
        return self._listings[name]

    @property
    def rows(self) -> list[TraceRow]:
        """Every row of the call on show, run or not."""
        listing = self.listing
        return [self._row(n, listing) for n in self.steps(self.call)]

    def _row(self, number: int, listing: Listing) -> TraceRow:
        step = self.trace.steps[number]
        # a call's own variables are in its own table: here it is only what was called
        values = {} if step.kind == "call" else dict(step.changes)
        return TraceRow(number, listing.line(step.at), values, _note(step), step.kind == "call")

    @property
    def variables(self) -> list[str]:
        """The call's parameters, then its other variables as they are first stored to: the
        same columns however far the run has got."""
        given = () if self.call == ENTRY else self.trace.steps[self.call].changes
        found = dict.fromkeys(name for name, _ in given)
        for row in self.rows:
            found.update(dict.fromkeys(row.values))
        return list(found)

    @property
    def given(self) -> dict[str, str]:
        """What the call's parameters started with."""
        return {} if self.call == ENTRY else dict(self.trace.steps[self.call].changes)

    @property
    def line(self) -> int:
        """The line of the last row shown; 0 before the first."""
        return self.rows[self.cursor - 1].line if self.cursor else 0

    def value(self, name: str) -> str:
        """What a variable holds at the cursor ("" before it has a value)."""
        found = self.given.get(name, "")
        for row in self.rows[: self.cursor]:
            found = row.values.get(name, found)
        return found

    def move(self, argument: str) -> bool:
        """`first`, `back`, `step`, `last`, `go:n`, `open:n` (the call that step `n` made), or
        `out` to the call that made this one. False for anything else."""
        verb, _, number = argument.partition(":")
        last = len(self.rows)
        places = {
            "first": 0,
            "back": max(self.cursor - 1, 0),
            "step": min(self.cursor + 1, last),
            "last": last,
        }
        if verb in places:
            self.cursor = places[verb]
        elif verb == "go" and number.isdigit():
            self.cursor = min(int(number), last)
        elif verb == "open" and int(number) in [row.step for row in self.rows if row.is_call]:
            self._outer.append((self.call, self.cursor))
            self.call, self.cursor = int(number), 0
        elif verb == "out" and self._outer:
            self.call, self.cursor = self._outer.pop()
        else:
            return False
        return True

    def enter(self) -> None:
        """Enter: into the call on the last row shown, else one more step."""
        shown = self.rows[: self.cursor]
        self.move(f"open:{shown[-1].step}" if shown and shown[-1].is_call else "step")


def _note(step: TraceStep) -> str:
    if step.test:
        return f"{step.test} is {'true' if step.holds else 'false'}"
    if step.kind == "error":
        return f"Error: {step.note}"
    if step.returned:
        return f"{step.note or 'Return'} → {step.returned}"
    return step.note
