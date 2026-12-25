"""Graph & Table's `y◆` lines: the region between two functions (FR-CPD-003, FR-GRAPH-001).

A line is `{lower,upper}|L<x<R` (ClassPad check 6, AV8): the region between the two functions
is filled from L to R, with no outline. Type ▸ ShadeType and the palette's `y◆` make a line one;
◆ ▸ Draw Shade writes one from a dialog (AV9). Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TITLE = "Draw Shade"
FIELDS = ("Lower Func", "Upper Func", "x min", "x max")  # the dialog's boxes, in order
FORM = "Type {lower,upper}, or {lower,upper}|a<x<b."
_BETWEEN = re.compile(r"(?P<low>[^<≤]+)(?:<=|<|≤)\s*x\s*(?:<=|<|≤)(?P<high>[^<≤]+)")
_OPEN, _CLOSE = "([{", ")]}"


@dataclass(frozen=True)
class Parts:
    """A line's two functions, and its bounds as typed; "" for a side with none."""

    lower: str
    upper: str
    low: str = ""
    high: str = ""


def split(text: str, mark: str) -> list[str]:
    """`text` at each `mark` that is in no brackets."""
    parts, depth, start = [], 0, 0
    for at, char in enumerate(text):
        if char in _OPEN:
            depth += 1
        elif char in _CLOSE:
            depth -= 1
        elif char == mark and depth == 0:
            parts.append(text[start:at])
            start = at + 1
    return [part.strip() for part in (*parts, text[start:])]


def parse(text: str) -> Parts:
    """A `y◆` line's parts; ValueError says how to write one."""
    functions, *conditions = split(text.strip(), "|")
    if not (functions.startswith("{") and functions.endswith("}")) or len(conditions) > 1:
        raise ValueError(FORM)
    pair = split(functions[1:-1], ",")
    if len(pair) != 2 or not all(pair):  # noqa: PLR2004 (a lower and an upper)
        raise ValueError(FORM)
    if not conditions:
        return Parts(*pair)
    between = _BETWEEN.fullmatch(conditions[0])
    if between is None:
        raise ValueError(FORM)
    return Parts(pair[0], pair[1], between["low"].strip(), between["high"].strip())


def line(lower: str, upper: str, low: str, high: str) -> str:
    """The line Draw Shade writes: `{0,3}|4<x<6`; without the bounds it is the whole width."""
    lower, upper, low, high = (text.strip() for text in (lower, upper, low, high))
    if not lower or not upper:
        msg = "type both functions"
        raise ValueError(msg)
    if bool(low) != bool(high):
        msg = "type both x min and x max, or neither"
        raise ValueError(msg)
    text = f"{{{lower},{upper}}}" + (f"|{low}<x<{high}" if low else "")
    parse(text)
    return text
