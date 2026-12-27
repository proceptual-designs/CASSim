"""Verify, from Main's toolbar (UG 2-10; check 6 AY6): is each line of working equal to the line
above it? Without the screen or the engine.

The device takes a right step without a word and says only that a wrong one is not equivalent.
CASSim marks each line, and for a wrong one gives values where the two differ. Two lines are
compared at a spread of values first: a clear difference settles it. Lines that agree everywhere
are then right if the engine simplifies their difference to 0 or they agree to about 11 figures.
Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

TITLE = "Verify"
REAL, COMPLEX, POSITIVE = "real", "complex", "positive"
DOMAINS = {COMPLEX: "Complex", REAL: "Real", POSITIVE: "Positive"}
MOST_LINES = 40
RIGHT, WRONG, UNSURE = "right", "wrong", "unsure"
MARKS = {RIGHT: "✓", WRONG: "✗", UNSURE: "?"}
CANNOT = "CASSim cannot check this step."
CLOSE = "Very close, but CASSim cannot show that they are equal."
PRODUCT = "{name}(…) is read as a function. For a product, type {name}×(…)."
NOT_EQUAL = "Not equal to the line above."
EXPRESSIONS = "Verify compares expressions: type each line without an equals or inequality sign."
_RELATION = re.compile(r"[=<>≤≥≠]")

# Where lines are compared: small whole numbers, where a line is most often undefined, and
# others between them, so that nothing periodic agrees by chance
POINTS = (2.0, 0.37, 1.0, -1.0, 0.0, 1.73, -0.61, 3.0, -2.29, -2.0, 3.19, 0.83, 5.41, -4.7, 7.13)
COMPLEX_POINTS = ("1.3+0.7ⅈ", "-0.8+1.9ⅈ", "2.1-0.4ⅈ", "-1.7-0.6ⅈ", "0.45", "-2.35")
_STRETCH = 4  # this many places with one value are a stretch, not points left out
_CLEAR = 1e-6  # a difference this large, as a share of the values, is no rounding error
_CLEAR_NUMBER = 1e-10  # for lines with no letters: 0.333333 is not 1/3, nor 1.414213562 √2
_TIGHT = 1e-11
_TIGHT_NUMBER = 1e-13
_TINY = 1e-9  # values this near 0 (sin(π) worked out) are not called different


@dataclass
class Verdict:
    """What is known about one line: its mark, and what is said under it."""

    mark: str
    note: str = ""


@dataclass
class Sheet:
    """The lines as typed (the first is the expression), and the numbers the letters stand for."""

    lines: list[str] = field(default_factory=lambda: [""])
    domain: str = REAL

    def to_dict(self) -> dict[str, object]:
        if self == Sheet():
            return {}
        return {"lines": list(self.lines), "domain": self.domain}

    @classmethod
    def from_dict(cls, raw: object) -> Sheet:
        found = cls()
        if not isinstance(raw, dict):
            return found
        lines = raw.get("lines")
        if isinstance(lines, list) and lines:
            found.lines = [str(line) for line in lines[:MOST_LINES]]
        if raw.get("domain") in DOMAINS:
            found.domain = str(raw["domain"])
        return found


def expression(line: str) -> str:
    """A line's expression, without an `=` typed at its start. Raises ValueError for an
    equation or an inequality."""
    text = line.strip().removeprefix("=").strip()
    if _RELATION.search(text):
        raise ValueError(EXPRESSIONS)
    return text


def places(count: int, domain: str) -> list[tuple[float, ...]]:
    """Values for `count` letters, a different mixture each time."""
    points = [p for p in POINTS if p > 0] if domain == POSITIVE else list(POINTS)
    size = len(points)
    return [
        tuple(points[(at * (k + 1) + 2 * k) % size] for k in range(count)) for at in range(size)
    ]


type Line = Callable[[tuple[float, ...]], float | None]  # None where it is undefined


def compare(
    above: Line, below: Line, names: Sequence[str], domain: str, *, proved: bool
) -> Verdict | None:
    """Whether two lines are equal, from their values and whether the engine `proved` it; None
    if there is nowhere that both have a value. A line may lose a point (`(x²-1)/(x-1)` is `x+1`
    but at 1); one with no value for many letters' values is not equal (`ln(x²)` and `2ln(x)`,
    ClassPad check 7, BG2)."""
    pairs: list[tuple[float, float]] = []
    clear = _CLEAR if names or proved else _CLEAR_NUMBER
    note, alone = "", 0  # places where one line alone has a value
    for place in places(len(names), domain) if names else [()]:
        a, b = above(place), below(place)
        where = f"At {_at(names, place)}, it" if names else "It"
        if a is not None and b is not None:
            if differ(a, b, clear):
                return Verdict(WRONG, f"{NOT_EQUAL} {where} {_values(a, b)}")
            pairs.append((a, b))
        elif (a is None) != (b is None):
            alone += 1
            which = "the line above" if a is None else "this line"
            note = note or f"at {_at(names, place)}, {which} has none."
    if not pairs:
        return None
    if alone >= _STRETCH:
        return Verdict(WRONG, f"Not equal everywhere: {note}")
    note = note and f"Equal where both have a value; {note}"
    tight = _TIGHT if names else _TIGHT_NUMBER
    if proved or all(abs(a - b) <= tight * max(abs(a), abs(b)) for a, b in pairs):
        return Verdict(RIGHT, note)
    return Verdict(UNSURE, CLOSE)


def differ(a: float, b: float, clear: float = _CLEAR) -> bool:
    """Whether two values are clearly not the same number."""
    tiny = _TINY * clear / _CLEAR
    return abs(a - b) > max(clear * max(abs(a), abs(b)), tiny)


def _at(names: Sequence[str], place: tuple[float, ...]) -> str:
    return ", ".join(f"{name}={value:g}" for name, value in zip(names, place, strict=True))


def _values(a: float, b: float) -> str:
    """Both values, with as many figures as it takes to see the difference."""
    for figures in (6, 10, 15):
        above, below = f"{a:.{figures}g}", f"{b:.{figures}g}"
        if above != below:
            break
    return f"is {below}; the line above is {above}."


def value(found: object) -> float | None:
    """A compiled line's value as a number; None for one that is not real or not finite."""
    if isinstance(found, bool) or not isinstance(found, int | float):
        return None
    return float(found) if math.isfinite(found) else None
