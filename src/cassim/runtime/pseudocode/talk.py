"""What a running program and the person can say to each other, where the app has a way to.

The interpreter's statements are generators (`Steps`), so that a program someone is watching can
hand control back between two of them: to let a key in, or to wait for an answer. What it hands
back is the app's own business. Any other run never pauses, and `finished` gives its answer.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from typing import Any, Protocol

type Steps[T] = Generator[Any, None, T]


def finished[T](steps: Steps[T]) -> T:
    """The answer of steps that do not pause."""
    try:
        next(steps)
    except StopIteration as done:
        return done.value
    msg = "a run that nobody watches has paused"
    raise RuntimeError(msg)


class Talk(Protocol):
    @property
    def live(self) -> bool:
        """The person is watching, so the program may pause."""
        ...

    def rest(self) -> object | None:
        """A pause to hand back, if it is time for one."""
        ...

    def worked[T](self, work: Callable[[], T], again: Callable[[], bool]) -> Steps[T]:
        """`work`, waiting for a key or an answer that it needs and doing it again when that has
        come. That is an error unless `again` says that it is safe."""
        ...

    def say(self, line: str) -> None:
        """Show a line that the program prints."""
        ...

    def ask(self, prompt: str) -> str | None:
        """What the person types for `prompt`; None if they would rather not."""
        ...
