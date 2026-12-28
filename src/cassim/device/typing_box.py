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
from typing import Literal

from cassim.device.keys import Binding

GAP = "\u200b"  # invisible
FILL = GAP * 40  # as many Backspaces as could be held down before a reset
# Before them, which reset a report comes after, as in `-12`
MARKED = re.compile(rf"-(\d+)(?={GAP})")
LONGEST = 2000  # characters held before the box is reset anyway
# Why a box is reset: for `room`, or its cursor's place; a key that `moved` the page's cursor or
# selected; or one the page has `done` that changes the box as well (a paste, Ctrl+Backspace)
type Reset = Literal["room", "moved", "done"]


@dataclass(frozen=True)
class _Held:
    """What the box holds: its mark, what is after it, and what was typed in front of it."""

    mark: int = 0
    body: str = FILL
    front: str = ""


class TypingBox:
    def __init__(self) -> None:
        self._now = _Held()
        # what it held at each reset it may not have had yet, oldest first, by its mark; and why
        # it was reset
        self._old: dict[int, tuple[_Held, Reset]] = {}
        self._late = False

    @property
    def value(self) -> str:
        """What the box holds, as far as is known here."""
        return f"{self._now.front}-{self._now.mark}{self._now.body}"

    def reset(self, why: Reset = "room") -> str:
        """What the box is to hold now, and `why`, for the reports still to come from before it."""
        self._old[self._now.mark] = (self._now, why)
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
        if found is None:  # everything in it was taken: a selection of it all, typed over
            mark = max(self._old, default=self._now.mark)
            held = _Held(mark, value.removeprefix(f"-{mark}"))
        else:
            held = _Held(int(found[1]), value[found.end() :], value[: found.start()])
        self._late = held.mark != self._now.mark
        why: Reset = "room"
        if not self._late:
            before, self._now = self._now, held
        elif held.mark in self._old:
            before, why = self._old[held.mark]
            # the key's own change is one report: what comes after it was typed
            self._old[held.mark] = (held, "moved" if why == "done" else why)
        else:  # none that is waited for
            return []
        for mark in list(self._old):  # the box has had every reset before this one
            if mark == held.mark:
                break
            del self._old[mark]
        # An edit before the end (a phone's keyboard: `word ` to `word. `) types the end again,
        # as the page's cursor is after it; not where the box's own cursor had moved
        again = why != "moved"
        taken, typed = _difference(before.body, held.body, again=again)
        ahead, front = _difference(before.front, held.front, again=again)
        if why == "done":
            return []
        if why == "moved":
            # The box moved or selected too. What it took is one Backspace, or its selection
            # typed over, as the page does with its own
            taken = 0 if typed or front else min(taken + ahead, 1)
            ahead = 0
        return [*_keys(taken, typed), *_keys(ahead, front)]


def _difference(before: str, after: str, *, again: bool) -> tuple[int, str]:
    """How many characters went, and what came in their place; with `again`, the end they have
    alike goes and comes too, unless it is of the filling."""
    most = min(len(before), len(after))
    start = 0
    while start < most and before[start] == after[start]:
        start += 1
    end = 0
    while end < most - start and before[-1 - end] == after[-1 - end]:
        end += 1
    if again and GAP not in before[len(before) - end :]:
        end = 0
    return len(before) - start - end, after[start : len(after) - end]


def _keys(taken: int, typed: str) -> list[Binding]:
    keys = [Binding("backspace")] * taken
    keys += [
        Binding("enter") if char == "\n" else Binding("insert", char)
        for char in typed
        if char != GAP
    ]
    return keys
