"""Graph & Table's Analysis ▸ Modify: a number of a graph's formula changed with ◀ and ▶ while
the graph follows (FR-GRAPH-005).

As on the ClassPad (check 6, AV11): the formula shows in a bar under the graph, the last number
is the one that changes, by 1, and the line as it was stays beside the new one. Nothing is
written to the Graph Editor: Copy at the bar's end keeps the formula, and Esc leaves the line as
it was. The device picks another number by a drag over it and EXE; here a tap on a number picks
it, or EXE goes to the one before. Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

STEP = 1  # what ◀ and ▶ change the number by
_NUMBER = re.compile(r"(?<![\w.₀-₉])\d+(?:\.\d+)?(?![\d.ᴇ])")
_SIGNS = "+-"
_OPENS = "([{,=<>≤≥|"  # a number after one of these begins a part: its sign needs no bracket


@dataclass(frozen=True)
class Spot:
    """A number in a formula, with the sign that is its own: where it is, its value, and how it
    is joined to what is before it ("sum" after a + or -, "start" at a part's beginning,
    "tight" after another operator)."""

    start: int
    end: int
    value: Decimal
    joined: str


def spots(text: str) -> list[Spot]:
    """The numbers of `text` that can be changed, left to right: not a name's (`x1`)."""
    found: list[Spot] = []
    for match in _NUMBER.finditer(text):
        value, start = Decimal(match[0]), match.start()
        before = text[:start].rstrip()
        joined = "tight"
        if not before or before[-1] in _OPENS:
            joined = "start"
        elif before[-1] in _SIGNS:
            sign = len(before) - 1
            earlier = before[:sign].rstrip()
            value = -value if before[-1] == "-" else value
            start = sign
            if not earlier or earlier[-1] in _OPENS:
                joined = "start"
            else:  # `x-4` is x and -4; `x^-2` is a power of -2
                joined = "tight" if earlier[-1] in "*/^·×÷" else "sum"
        found.append(Spot(start, match.end(), value, joined))
    return found


def written(value: Decimal, joined: str) -> str:
    """A number as it goes back into the formula."""
    size = f"{abs(value):f}"
    if joined == "sum":
        return f"-{size}" if value < 0 else f"+{size}"
    if value >= 0:
        return size
    return f"(-{size})" if joined == "tight" else f"-{size}"


@dataclass
class Edit:
    """A formula being changed: its text, and which number ◀ and ▶ change (from the left)."""

    text: str
    at: int = -1

    def __post_init__(self) -> None:
        self.at = len(spots(self.text)) - 1  # the last number (AV11)

    @property
    def spot(self) -> Spot | None:
        found = spots(self.text)
        return found[self.at] if 0 <= self.at < len(found) else None

    def by(self, steps: int) -> bool:
        """Change the number by `steps`; False with none to change."""
        spot = self.spot
        if spot is None:
            return False
        new = written(spot.value + steps * STEP, spot.joined)
        self.text = self.text[: spot.start] + new + self.text[spot.end :]
        return True

    def pick(self, at: int) -> None:
        """The number to change, counted from the left; past either end it goes round."""
        count = len(spots(self.text))
        self.at = at % count if count else -1

    def pieces(self) -> list[tuple[str, int | None]]:
        """The formula in pieces: its text, and each number with its place."""
        pieces: list[tuple[str, int | None]] = []
        end = 0
        for index, spot in enumerate(spots(self.text)):
            if spot.start > end:
                pieces.append((self.text[end : spot.start], None))
            pieces.append((self.text[spot.start : spot.end], index))
            end = spot.end
        if end < len(self.text):
            pieces.append((self.text[end:], None))
        return pieces
