"""A function drawn from values worked out one at a time: one with a loop, say, which has no
formula in x (FR-PROG-002). The engine works them out over the window (`sample`), and the page
draws between them (`Sampled`)."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from heapq import heapify, heappop, heappush

from cassim.graph.sampling import Window, automatic_tick_step

_FINER = 10  # sample steps in each step of the axis's ticks, so whole numbers are among them
_STRIDES = (8, 4, 2, 1)  # a slow function is drawn coarsely, not from one side
_LOOKED_INTO = 2  # the stride from which bends are looked into
_CLOSEST = 1_000  # a jump is found to under this part of a step
_BEND = 400.0  # a bend under this part of the window's height is not looked into
_MOST = 2_000  # values for one window

Value = float | None  # None where the function has none


def tidy(x: float) -> float:
    """0.3, not 0.30000000000000004, so that a table's x and a sample's are the same."""
    return float(f"{x:.12g}")


def sample(
    function: Callable[[float], Value], window: Window, hurry: Callable[[], bool]
) -> dict[float, Value]:
    """Values across `window`, closer together at bends and jumps. It stops early, with what it
    has, when `hurry` says so."""
    step = automatic_tick_step(window.x_min, window.x_max) / _FINER
    first, last = int(window.x_min // step), int(-(-window.x_max // step))
    found: dict[float, Value] = {}

    def at(x: float) -> Value:
        if x not in found:
            found[x] = function(x)
        return found[x]

    height = window.y_max - window.y_min
    above, below = window.y_max + height, window.y_min - height

    def bend(left: Value, middle: Value, right: Value) -> float:
        """How far a straight line would be from the middle, or 0 where that is not seen."""
        if left is None or middle is None or right is None:
            return 0.0 if left is None and middle is None and right is None else height
        if min(left, middle, right) > above or max(left, middle, right) < below:
            return 0.0  # out of sight
        off = abs(middle - (left + right) / 2)
        return min(off, height) if off > height / _BEND else 0.0

    def closer() -> None:
        """More values where straight lines would look worst, wherever that is."""
        xs = sorted(found)
        worst: dict[tuple[float, float], float] = {}
        for n in range(1, len(xs) - 1):
            a, b, c = xs[n - 1 : n + 2]
            if off := bend(found[a], found[b], found[c]):
                for part in ((a, b), (b, c)):
                    worst[part] = max(off, worst.get(part, 0.0))
        due = [(-off, a, c) for (a, c), off in worst.items()]
        heapify(due)
        while due and len(found) < _MOST and not hurry():
            _, a, c = heappop(due)
            if c - a < step / _CLOSEST:
                continue
            b = tidy((a + c) / 2)
            if off := bend(at(a), at(b), at(c)):
                heappush(due, (-off, a, b))
                heappush(due, (-off, b, c))

    for stride in _STRIDES:
        for n in range(first, last + 1, stride):
            at(tidy(n * step))
            if hurry():
                return found
        if stride <= _LOOKED_INTO:  # before the last of the even steps: the time may run out
            closer()
    return found


@dataclass(slots=True)
class Sampled:
    """What is known of such a function. `number` tells its replies from those of the function
    that had its name before."""

    number: int
    window: Window | None = None  # what `xs` cover
    asked: Window | None = None  # and what the engine is working on
    xs: list[float] = field(default_factory=list)
    ys: list[Value] = field(default_factory=list)
    exact: dict[float, Value] = field(default_factory=dict)
    wanted: set[float] = field(default_factory=set)  # single values asked for
    drawn: bool = False  # it has had a value in some window

    def cover(self, window: Window, values: Mapping[float, Value]) -> None:
        """A window's values, and no others: what it calls may be another function by now."""
        self.window, self.asked = window, None
        self.exact = dict(values)
        self.drawn = self.drawn or any(y is not None for y in values.values())
        self.xs = sorted(values)
        self.ys = [values[x] for x in self.xs]

    def __call__(self, x: float) -> float:
        """The value at x, or between those either side. At a jump it is one side or the other."""
        value = self.exact.get(tidy(x)) if tidy(x) in self.exact else self._between(x)
        if value is None:
            msg = "no value here"
            raise ValueError(msg)
        return value

    def _between(self, x: float) -> Value:
        n = bisect_left(self.xs, x)
        if not 0 < n < len(self.xs):
            return None
        (a, c), (left, right) = self.xs[n - 1 : n + 1], self.ys[n - 1 : n + 1]
        if left is None or right is None:
            return None
        if (c - a) * 1000 < (self.xs[-1] - self.xs[0]) / (_FINER * 20):
            return left  # a jump, not a steep line
        return left + (right - left) * (x - a) / (c - a)
