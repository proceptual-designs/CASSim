"""What was typed, told from what a hidden text box now holds.

A page that draws its own text still needs a real text box behind it: only a focused one opens a
phone's keyboard, and only it is given accents, other alphabets and other keyboard layouts. The box
is not emptied after each character, as what is typed on the way there and back would be lost.
Instead each report is compared with the one before. It holds a run of invisible characters first,
so that Backspace always has something to take.

After a key that is not typing (an arrow, say) the page asks for the box to be `reset`, as its own
cursor has moved too. A report sent before the reset arrived is known by its mark, and what was
typed in it still counts. A browser may leave the box's cursor at the front after a reset, or after
an accented letter, so what comes before the mark is typing as well (found in Chromium, 2026-12-27).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from cassim.device.keys import Binding

GAP = "\u200b"  # invisible
FILL = GAP * 40  # as many Backspaces as could be held down before a reset
# Before them, which reset a report comes after, as in `-12`
MARKED = re.compile(rf"-(\d+)(?={GAP})")
LONGEST = 2000  # characters held before the box is reset anyway


@dataclass(frozen=True)
class _Held:
    """What the box holds: its mark, what is after it, and what was typed in front of it."""

    mark: int = 0
    body: str = FILL
    front: str = ""


class TypingBox:
    def __init__(self) -> None:
        self._now = _Held()
        # what it held at each reset it may not have had yet, oldest first, by its mark; and
        # whether a change from before that reset is not typing (a paste the page did)
        self._old: dict[int, tuple[_Held, bool]] = {}
        self._late = False

    @property
    def value(self) -> str:
        """What the box holds, as far as is known here."""
        return f"{self._now.front}-{self._now.mark}{self._now.body}"

    def reset(self, *, deaf: bool = False) -> str:
        """What the box is to hold now. With `deaf`, a report from before then is not typing: the
        page has done what the key did to the box."""
        self._old[self._now.mark] = (self._now, deaf)
        turn = self._now.mark + 1
        # one longer every other time, so that its cursor's new place is never the last one, and
        # is always sent
        self._now = _Held(turn, FILL + GAP * (turn % 2))
        return self.value

    @property
    def full(self) -> bool:
        """Whether it is time for a reset: it is long, or short of Backspaces, or a browser has put
        its cursor at the front, where a Backspace has nothing to take."""
        short = self._now.body.count(GAP) < len(FILL) // 2
        return len(self._now.body) > LONGEST or short or bool(self._now.front)

    @property
    def behind(self) -> bool:
        """Whether the last report was from before a reset."""
        return self._late

    def changed(self, value: str) -> list[Binding]:
        """The keys that made the box hold `value`."""
        found = MARKED.search(value)
        if found is None:  # everything in it was taken: a deletion, or a selection typed over
            held = _Held(self._now.mark, value.removeprefix(f"-{self._now.mark}"))
        else:
            held = _Held(int(found[1]), value[found.end() :], value[: found.start()])
        self._late = late = held.mark != self._now.mark
        deaf = False
        if late:
            if held.mark not in self._old:  # none that is waited for
                return []
            before, deaf = self._old[held.mark]
            self._old[held.mark] = (held, deaf)
        else:
            before, self._now = self._now, held
        for mark in list(self._old):  # the box has had every reset before this one
            if mark == held.mark:
                break
            del self._old[mark]
        taken, typed = _difference(before.body, held.body)
        ahead, front = _difference(before.front, held.front)
        if deaf:
            return []
        if late and not typed:
            taken = 0  # a key such as Ctrl+Backspace, which the page did itself
        return [*_keys(taken, typed), *_keys(ahead, front)]


def _difference(before: str, after: str) -> tuple[int, str]:
    """How many characters went, and what came in their place."""
    most = min(len(before), len(after))
    start = 0
    while start < most and before[start] == after[start]:
        start += 1
    end = 0
    while end < most - start and before[-1 - end] == after[-1 - end]:
        end += 1
    return len(before) - start - end, after[start : len(after) - end]


def _keys(taken: int, typed: str) -> list[Binding]:
    keys = [Binding("backspace")] * taken
    keys += [
        Binding("enter") if char == "\n" else Binding("insert", char)
        for char in typed
        if char != GAP
    ]
    return keys
