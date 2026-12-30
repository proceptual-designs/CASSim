"""What a traced run of TI-Basic records: one `TraceStep` for each statement run, enough to step
forwards and backwards through it (FR-PROG-003, SDD-19 part 3).

Nothing here needs the CAS, so the interface holds and draws a trace without loading it. Values
are text, as the CAS writes them: `√(2)` and `t^2+1` as well as numbers. A step names its
statement by its place in the program, counted from the top (`numbered`); the parser keeps where
each of them starts (`ast.Program.places`), which gives the line of a listing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import TYPE_CHECKING

from cassim.core import ast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from cassim.core.values import Value

MOST_TRACED = 5_000  # steps kept; the run goes on past them, and `Trace.cut` says so
_LONGEST = 200  # characters of one value: a long list is cut short in the table
_LONGEST_PUT_IN = 40  # characters of a value put in place of its name in the working shown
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
    # what was shown, a store's working (`s = 1+2^2 = 5`), the value worked out, the call as
    # made, or the error
    note: str = ""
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


# A value that needs no brackets where its name was: a number, a word, a list or a text, `√(2)`
_ONE_PIECE = re.compile(r"""[\w.]+|[\w√]*\([^()]*\)|\{[^{}]*\}|\[.*\]|"[^"]*\"""")
# Whose second argument is a letter of their own, or several: it is not the variable's value
_OWNERS = """
    ∑ sumseq ∏ prodseq ∫ integral tabintegral nint d derivative diff nderiv nderivative lim
    limit seq seqgen solve csolve ctosolve linsolve zeros czeros nsolve fmin fmax nfmin nfmax
    taylor tangentline normalline tanline normal arclen impdif impdiff desolve dsolve domain
    factor cfactor rfactor expand collect comdenom completesquare polycoeffs
"""
_OWN_LETTER = frozenset(_OWNERS.split())


@dataclass(frozen=True, slots=True)
class Worked(ast.Node):
    """Something worked out already, as text, where it was: a variable's value for a trace, or
    with its `value` what a `Switch` compares, which is worked out once."""

    text: str
    value: Value | None = None

    @property
    def prec(self) -> int:
        if _ONE_PIECE.fullmatch(self.text):
            return ast.Prec.ATOM
        negative = self.text.startswith("-") and _ONE_PIECE.fullmatch(self.text[1:])
        return ast.Prec.NEGATE if negative else 0

    def __str__(self) -> str:
        return self.text


type ValueOf = Callable[[ast.Name | ast.Index], str | None]


def with_values(node: ast.Expr, value_of: ValueOf) -> str:
    """An expression with its variables' values put in: `s+k^2` as `0+3^2`. `value_of` gives a
    name's value as text, or that of a list's item (`l[k]`), or None for one that stays (no
    value, a constant, a function). A long value stays a name too."""
    return str(_put_in(node, value_of, frozenset()))


def _put_in(node: object, value_of: ValueOf, own: frozenset[str]) -> object:
    if isinstance(node, tuple):
        return tuple(_put_in(each, value_of, own) for each in node)
    fixed = not is_dataclass(node) or isinstance(node, type | ast.Program | ast.Code)
    if fixed or (isinstance(node, ast.Unary) and node.op == "#"):
        return node
    match node:
        case Worked():
            return node
        case ast.Name(text):
            value = None if text.casefold() in own else value_of(node)
            return node if value is None or len(value) > _LONGEST_PUT_IN else Worked(value)
        case ast.Index(base=ast.Name()):
            return _item(node, value_of, own)
        case ast.Call(func, args) if func.casefold() in _OWN_LETTER and len(args) > 1:
            own |= _letters(args[1])
        case ast.Binary(op="|"):  # `x^2|x=3`: x is a letter there
            own |= _letters(node.right)
        case _:
            pass
    changed = {each.name: _put_in(getattr(node, each.name), value_of, own) for each in fields(node)}
    return replace(node, **changed)


def _item(node: ast.Index, value_of: ValueOf, own: frozenset[str]) -> object:
    """A list's item, or `l[2]` when it is not to be shown: not `{1,4,9}[2]`."""
    value = None if own.intersection(_all_names(node)) else value_of(node)
    if value is not None and len(value) <= _LONGEST_PUT_IN:
        return Worked(value)
    return replace(node, subscripts=_put_in(node.subscripts, value_of, own))


def _all_names(node: ast.Expr) -> set[str]:
    return {name.casefold() for name in ast.names_used(node)}


def _letters(node: object) -> frozenset[str]:
    """The names a call or a `|` has for its own: `x`, `{x,y}`, `x=1`, `x>0 and y>0`."""
    match node:
        case ast.Name(text):
            return frozenset({text.casefold()})
        case ast.ListLit(items):
            return frozenset().union(*map(_letters, items))
        case ast.Compare(first):
            return _letters(first)
        case ast.Binary(left=left, right=right):
            return _letters(left) | _letters(right)
        case _:
            return frozenset()


def equation(*parts: str) -> str:
    """`s = 0+1^2 = 1`, with what would only be said twice left out."""
    return " = ".join(dict.fromkeys(part for part in parts if part))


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

    @property
    def full(self) -> bool:
        """Whether what comes next is not kept, so nothing need be written out for it."""
        return len(self._steps) >= MOST_TRACED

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
        if self.full:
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
