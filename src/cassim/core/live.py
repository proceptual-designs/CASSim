"""A program that is run while the person watches (SDD-19 part 2, FR-PROG-004).

The session, the evaluator's lines and the program runner are generators (`Steps`). In a live run
they hand control back with a `Pause`: every few hundredths of a second, and whenever the program
waits for a key, an answer or a time. Whoever drives them (`cassim.device.live`) then takes in what
the person has done and goes on. Any other run never pauses, and `finished` gives its answer.

A statement that needs a key or an answer that is not there yet is dropped with a `Needs`, and is
run again when it comes. A statement changes nothing before its values are worked out, so that is
safe wherever in it the program asks, in a function it calls too; the keys it had taken go back.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Generator
from dataclasses import dataclass, field

from cassim.core.results import Question

SLICE = 0.02  # seconds between pauses: a key is then heard within about that
MOST_KEYS = 64  # presses kept for a program that has not read them yet


@dataclass(frozen=True, slots=True)
class Pause:
    """Why a live run has handed control back. With nothing set it only lets others in."""

    question: Question | None = None  # it waits for the answer to this
    for_key: bool = False
    seconds: float = 0.0  # it waits for this long


type Steps[T] = Generator[Pause, None, T]


def finished[T](steps: Steps[T]) -> T:
    """The answer of steps that are not live, which never pause."""
    try:
        next(steps)
    except StopIteration as done:
        return done.value
    msg = "a run that is not live has paused"
    raise RuntimeError(msg)


class Signal(Exception):
    """A program ends here for a reason that `Try` does not catch."""


class Needs(Signal):
    """The statement needs a key or an answer that has not come."""

    def __init__(self, pause: Pause) -> None:
        super().__init__("a key" if pause.question is None else pause.question.prompt)
        self.pause = pause


class Interrupted(Signal):
    """The person has stopped the program."""


@dataclass
class Live:
    """What a live program and the person have said to each other."""

    clock: Callable[[], float] = time.monotonic
    keys: deque[str] = field(default_factory=deque)
    answers: deque[str | None] = field(default_factory=deque)  # None: the dialog was cancelled
    printed: list[str] = field(default_factory=list)
    changed_from: int | None = None  # the first line shown or changed since it was last asked
    running: bool = False  # the entry has come to a program
    reads_keys: bool = False  # the program has getKey in it, so every key is the program's
    due: float = 0.0  # when to pause next
    _taken_keys: list[str] = field(default_factory=list)
    _taken_answers: list[str | None] = field(default_factory=list)

    def press(self, key: str) -> None:
        if len(self.keys) < MOST_KEYS:
            self.keys.append(key)

    def key(self, *, wait: bool) -> str:
        """The next key pressed, by name; with none, "" or a wait for one."""
        self.reads_keys = True
        if self.keys:
            self._taken_keys.append(self.keys.popleft())
            return self._taken_keys[-1]
        if wait:
            raise Needs(Pause(for_key=True))
        return ""

    def answer(self, question: Question) -> str | None:
        if not self.answers:
            raise Needs(Pause(question))
        self._taken_answers.append(self.answers.popleft())
        return self._taken_answers[-1]

    def start_statement(self) -> None:
        self._taken_keys.clear()
        self._taken_answers.clear()

    def put_back(self) -> None:
        """The statement is dropped: what it had taken is there again when it is run again."""
        self.keys.extendleft(reversed(self._taken_keys))
        self.answers.extendleft(reversed(self._taken_answers))
        self.start_statement()

    def line_changed(self, at: int) -> None:
        self.changed_from = at if self.changed_from is None else min(self.changed_from, at)
