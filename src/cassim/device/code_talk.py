"""How a program in pseudocode or Python talks to the person: through its entry's `Dialogue`, as a
TI-Basic program does (SDD-19 parts 2 and 4, FR-PROG-004, FR-RUN-011).

Keys need nothing here: `getkey()` is a call of the calculator's own (`device/code_algebra.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from cassim.core.live import Needs, Pause, Steps
from cassim.core.results import Question
from cassim.runtime.pseudocode.errors import PseudocodeRuntimeError

if TYPE_CHECKING:
    from cassim.core.programs import Dialogue

_ON_ITS_OWN = (
    "a function, or a line that also changes a list, cannot wait for a key or an answer in the "
    "middle of a calculation: call it on a line of its own, as in x = f()"
)


class CodeTalk:
    """The interpreter's `Talk`."""

    def __init__(self, dialogue: Dialogue) -> None:
        self._dialogue = dialogue

    @property
    def live(self) -> bool:
        return self._dialogue.live is not None

    def rest(self) -> Pause | None:
        live = self._dialogue.live
        return Pause() if live is not None and live.clock() >= live.due else None

    def worked[T](self, work: Callable[[], T], again: Callable[[], bool]) -> Steps[T]:
        def checked() -> T:
            try:
                return work()
            except Needs:
                if again():
                    raise
                raise PseudocodeRuntimeError(_ON_ITS_OWN) from None

        return self._dialogue.worked(checked)

    def say(self, line: str) -> None:
        self._dialogue.show(line)

    def ask(self, prompt: str) -> str | None:
        return self._dialogue.ask(Question(prompt))
