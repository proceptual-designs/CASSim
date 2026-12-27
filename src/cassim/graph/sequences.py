"""Sequences u1(n), u2(n)... for the Graphs page (FR-GRAPH-001), headless.

A rule may use earlier terms of its own sequence and terms of others: `u1(n-1)*0.8+1`,
`u1(n-1)+u1(n-2)`, `u2(n)+1`. Each such term becomes an argument of the rule's function.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

MAX_USED = 7  # terms one rule can use (the engine's limit on a compiled graph's names)
MAX_TERMS = 1000
# u1(n), u1(n-1), u2(n − 2); u1(n+1) is read so it can be refused
_TERM = re.compile(r"\bu([1-9]\d?)\(\s*n\s*(?:([-−+])\s*(\d+)\s*)?\)", re.IGNORECASE)
# a number typed straight before a term: 0.8u1(n-1)
_NUMBER_BEFORE = re.compile(r"(?<![\w.])(\d+\.?\d*|\.\d+)(?=u[1-9]\d?\()", re.IGNORECASE)
_LONE_N = re.compile(r"(?<![^\W\d])n(?!\w)", re.IGNORECASE)  # `n` or `2n`, not `sin` or `n1`
_ANY_TERM = re.compile(r"\bu[1-9]\d?\(", re.IGNORECASE)


class SequenceError(ValueError):
    """A rule CASSim cannot use, with what to do about it."""


@dataclass(frozen=True)
class Rule:
    """One sequence: its function of n and the terms it `uses` (sequence number, how far
    back), its first terms, and the n it runs over."""

    function: Callable[..., float]
    uses: tuple[tuple[int, int], ...] = ()
    initial: tuple[float, ...] = ()
    low: int = 1
    high: int = 99


def read_rule(number: int, text: str) -> tuple[str, tuple[tuple[int, int], ...]]:
    """A rule typed for u<number> with each term it uses replaced by an argument's name, and
    those terms in order: `u1(n-1)*0.8` is `uterm1*0.8` and ((1, 1),)."""
    uses: list[tuple[int, int]] = []

    def argument(match: re.Match[str]) -> str:
        which, sign, by = int(match[1]), match[2], int(match[3] or 0)
        if sign == "+" and by:
            raise SequenceError(
                f"Use terms before the one being worked out, such as u{which}(n-1)."
            )
        if which == number and by == 0:
            raise SequenceError(f"u{number}(n) cannot use itself: use u{number}(n-1).")
        if (which, by) not in uses:
            uses.append((which, by))
        return f"(uterm{uses.index((which, by)) + 1})"

    found = _TERM.sub(argument, _NUMBER_BEFORE.sub(r"\1*", text))
    if _ANY_TERM.search(found):
        raise SequenceError(f"Write a term as u{number}(n-1) or u{number}(n-2).")
    if len(uses) > MAX_USED:
        raise SequenceError(f"A sequence can use at most {MAX_USED} other terms.")
    return found, tuple(uses)


def argument_names(uses: tuple[tuple[int, int], ...]) -> str:
    """The names of a rule's arguments after n; one unused when it uses no terms."""
    return ",".join(f"uterm{n}" for n in range(1, max(len(uses), 1) + 1))


def terms_needed(number: int, uses: tuple[tuple[int, int], ...]) -> int:
    """How many first terms a rule needs: as far back as it uses its own."""
    return max((back for which, back in uses if which == number), default=0)


def terms(rules: Mapping[int, Rule], number: int) -> list[tuple[int, float | None]]:
    """Sequence u<number>'s terms, (n, value), None where one is undefined."""
    known: dict[tuple[int, int], float | None] = {}
    working: set[tuple[int, int]] = set()

    def value(which: int, n: int) -> float | None:
        key = which, n
        if key in known:
            return known[key]
        rule = rules.get(which)
        if rule is None or n < rule.low or key in working:  # `working`: two using each other
            return None
        if n - rule.low < len(rule.initial):
            known[key] = rule.initial[n - rule.low]
            return known[key]
        working.add(key)
        # another sequence is worked out from its start, so a long one is not deep
        used = [value(other, n - back) for other, back in rule.uses]
        working.discard(key)
        known[key] = _call(rule.function, n, used)
        return known[key]

    rule = rules[number]
    others = [which for which in rules if which != number]
    found: list[tuple[int, float | None]] = []
    first = min(each.low for each in rules.values())
    for n in range(first, min(rule.high, rule.low + MAX_TERMS - 1) + 1):
        for which in others:
            value(which, n)
        if n >= rule.low:
            found.append((n, value(number, n)))
    return found


def _call(function: Callable[..., float], n: int, used: list[float | None]) -> float | None:
    if any(each is None for each in used):
        return None
    try:
        found = float(function(float(n), *(used or [0.0])))
    except ArithmeticError, TypeError, ValueError:
        return None
    return found if math.isfinite(found) else None


def web(step: Callable[[float], float], start: float, strokes: int) -> list[tuple[float, float]]:
    """The corners of a web (cobweb) diagram, one more for each stroke: from the first term on
    the x-axis up or down to y = step(x), across to y = x, and so on. It ends early at a term
    that has none after it (`step` raises ValueError, or gives no finite number)."""
    points = [(start, 0.0)]
    for at in range(strokes):
        x, y = points[-1]
        if at % 2:
            points.append((y, y))
            continue
        try:
            following = float(step(x))
        except ArithmeticError, TypeError, ValueError:
            break
        if not math.isfinite(following):
            break
        points.append((x, following))
    return points


def web_rule(number: int, text: str, uses: tuple[tuple[int, int], ...]) -> bool:
    """Whether a rule has a web plot: each term from the one before it alone, without n."""
    return uses == ((number, 1),) and not _LONE_N.search(read_rule(number, text)[0])
