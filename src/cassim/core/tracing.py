"""What a traced run of TI-Basic records: one `TraceStep` for each statement run, enough to step
forwards and backwards through it (FR-PROG-003, SDD-19 part 3).

Nothing here needs the CAS, so the interface holds and draws a trace without loading it. Values
are text, as the CAS writes them: `√(2)` and `t^2+1` as well as numbers. A step names its
statement by its place in the program, counted from the top (`numbered`); the parser keeps where
each of them starts (`ast.Program.places`), which gives the line of a listing.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from cassim.core import ast

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

MOST_TRACED = 5_000  # steps kept; the run goes on past them, and `Trace.cut` says so
_LONGEST = 200  # characters of one value: a long list is cut short in the table
ENTRY = -1  # the `call` of what the entry itself called


@dataclass(frozen=True, slots=True)
class TraceStep:
    """One statement run, one test made, or one call begun.

    `call` is the step of the call it belongs to. `kind` is call, set, test, loop (a For's
    variable moved on), show, return, error, end (the last line of a body with no Return), or
    other. `at` is which of the program's statements it is, or -1 for what an entry calls."""

    call: int
    at: int
    kind: str
    function: str = ""
    changes: tuple[tuple[str, str], ...] = ()  # each variable stored to, with its new value
    test: str = ""
    holds: bool = False
    note: str = ""  # what was shown, the value worked out, the call as made, or the error
    returned: str = ""  # a call's value, or the value a Return gives


@dataclass(frozen=True, slots=True)
class Trace:
    steps: tuple[TraceStep, ...]
    cut: bool = False  # the run was longer than what is kept
    unknown: tuple[str, ...] = ()  # names code used that never had a value, so were symbols


def numbered(body: Iterable[ast.Step]) -> Iterator[tuple[int, int]]:
    """Every statement in the order it is written, as (its id, 0); each `ElseIf` and `Case`
    counts too, as (the If's or Switch's id, which branch). The parser notes their
    places in the same order."""
    for step in body:
        yield id(step), 0
        match step:
            case ast.If():
                for branch, (_, inside) in enumerate(step.branches):
                    if branch:
                        yield id(step), branch
                    yield from numbered(inside)
                yield from numbered(step.otherwise or ())
            case ast.For():
                yield from numbered(step.body)
            case ast.Repeat():
                yield from numbered(step.body)
                if step.after:  # its last line has the test
                    yield id(step), 1
            case ast.Switch():
                for case, (_, inside) in enumerate(step.cases, 1):
                    yield id(step), case
                    yield from numbered(inside)
            case ast.Try():
                yield from numbered(step.body)
                yield from numbered(step.handler)
            case _:
                pass


def shortened(text: str) -> str:
    return text if len(text) <= _LONGEST else f"{text[: _LONGEST - 1]}…"


@dataclass
class _Call:
    """A call being run: its step, and what the statement it is on has done so far."""

    step: int
    function: str
    order: dict[tuple[int, int], int] = field(default_factory=dict)
    at: int = -1
    changes: dict[str, str] = field(default_factory=dict)
    said: list[str] = field(default_factory=list)


class Recorder:
    """Takes down a run as it happens. The runner says which statement it is at, the evaluator
    what is stored and shown, and `done` ends each statement."""

    def __init__(self) -> None:
        self._steps: list[TraceStep] = []
        self._cut = False
        self._calls = [_Call(ENTRY, "")]
        self._failed: BaseException | None = None
        self._unknown: dict[str, None] = {}

    def trace(self) -> Trace:
        return Trace(tuple(self._steps), self._cut, tuple(self._unknown))

    def unknown(self, names: Iterable[str]) -> None:
        self._unknown.update(dict.fromkeys(names))

    def mark(self) -> int:
        """Where the trace has got to, for `rewind`: a live statement that has to wait is run
        again, and is one step."""
        return len(self._steps)

    def rewind(self, mark: int) -> None:
        del self._steps[mark:]
        self._now.changes, self._now.said = {}, []

    @property
    def _now(self) -> _Call:
        return self._calls[-1]

    def _add(self, step: TraceStep) -> int:
        if len(self._steps) >= MOST_TRACED:
            self._cut = True
            return ENTRY
        self._steps.append(step)
        return len(self._steps) - 1

    def enter(
        self,
        function: str,
        given: Sequence[tuple[str, str]],
        program: ast.Program | None = None,
        *,
        made: str = "",
    ) -> None:
        """A call begins. Code in another language has no `program`: it gives its lines
        (`at_line`), and how the call was `made`."""
        now = self._now
        made = made or f"{function}({','.join(value for _, value in given)})"
        changes = tuple((name, shortened(value)) for name, value in given)
        call = TraceStep(now.step, now.at, "call", function, changes, note=shortened(made))
        body = () if program is None else program.body
        order = {key: at for at, key in enumerate(numbered(body))}
        self._calls.append(_Call(self._add(call), function, order))

    def leave(self, returned: str) -> None:
        call = self._calls.pop()
        if call.step != ENTRY:
            step = self._steps[call.step]
            self._steps[call.step] = replace(step, returned=shortened(returned))

    def reach(self, statement: ast.Step, branch: int = 0) -> None:
        """The run is at `statement`, or at its `ElseIf` number `branch`."""
        now = self._now
        now.at = now.order.get((id(statement), branch), -1)
        now.changes, now.said = {}, []

    def ended(self, note: str) -> None:
        """The run came to the end of the body, so the trace ends at its `EndPrgm` or `EndFunc`,
        which counts as the statement after the last."""
        now = self._now
        now.at = len(now.order)
        now.changes, now.said = {}, []
        self.done("end", note=note)

    def at_line(self, line: int) -> None:
        """The run is at a line of code (from 1), each of which counts as a statement."""
        now = self._now
        now.at = line - 1
        now.changes, now.said = {}, []

    def changed(self, name: str, value: str) -> None:
        self._now.changes[name] = shortened(value)

    def say(self, line: str) -> None:
        self._now.said.append(shortened(line))

    def done(self, kind: str, *, note: str = "", returned: str = "") -> None:
        """The statement reached has been run."""
        now = self._now
        changes, said = tuple(now.changes.items()), "; ".join(now.said)
        note, returned = shortened(note) or said, shortened(returned)
        step = TraceStep(now.step, now.at, kind, now.function, changes, note=note)
        self._add(replace(step, returned=returned))
        now.changes, now.said = {}, []

    def tested(self, test: str, *, holds: bool) -> None:
        now = self._now
        step = TraceStep(now.step, now.at, "test", now.function, test=shortened(test))
        self._add(replace(step, holds=holds))

    def failed(self, error: BaseException, message: str) -> None:
        """An error, once: at the statement that made it, not at those round it."""
        if error is not self._failed:
            self._failed = error
            self.done("error", note=message)
