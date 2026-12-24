"""Zeros, turning points, crossings and gradients of graphs that are not functions: parametric
and polar curves and relations (FR-GRAPH-003), headless.

A function has one y at each x; these can have several, so everything here returns all it finds
with x between the bounds, and the page takes the one nearest their middle, as it does for a
function (emulator run 10, R10-A1). Most questions become the zeros of one function: of y(t),
of g(x, 0), or of g(x(t), y(t)). Two relations, or two parametric curves, are followed by
Newton's method from where their drawn lines cross.
"""

from __future__ import annotations

import contextlib
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import pairwise

from cassim.graph.analysis import find_minimum, find_zero

type Point = tuple[float, float]
type Line = list[Point]
type Place = Callable[[float], Point | None]
type Relation = Callable[[float, float], float]

_LOOKS = 1200  # samples of a curve between which its zeros are looked for
_TOUCH = 1e-9  # |g| this small, as a share of its size, is a touch
_SAME = 1e-6  # points this close, as a share of the bounds' width, are one
_STEP = 1e-4  # for a relation's derivatives, as a share of the size of x or y


@dataclass(frozen=True)
class Traced:
    """x and y at a parameter from `low` to `high`; a function is this with x its parameter."""

    place: Place
    low: float
    high: float
    lines: list[Line] = field(default_factory=list)
    function: Callable[[float], float] | None = None


@dataclass(frozen=True)
class Implicit:
    """Where g(x, y) = 0, with the pieces of it that are drawn."""

    relation: Relation
    lines: list[Line] = field(default_factory=list)


type Curve = Traced | Implicit


def _number(function: Callable[..., float], *at: float) -> float:
    try:
        value = float(function(*at))
    except ArithmeticError, TypeError, ValueError:
        return math.nan
    return value if math.isfinite(value) else math.nan


def roots(function: Callable[[float], float], low: float, high: float) -> list[float]:
    """Every zero of `function` from low to high that a close look finds: crossings and
    touches, not jumps."""
    if not low < high:
        return []
    ts = [low + (high - low) * n / _LOOKS for n in range(_LOOKS + 1)]
    values = [_number(function, t) for t in ts]
    size = max((abs(v) for v in values if not math.isnan(v)), default=0.0)
    if size == 0:
        return []  # zero everywhere, or nowhere defined: no one place to give
    found = [t for t, v in zip(ts, values, strict=True) if v == 0]

    def distance(t: float) -> float:
        return abs(float(function(t)))

    for n in range(1, len(ts)):
        before, here = values[n - 1], values[n]
        if before * here < 0:
            try:
                found.append(find_zero(function, ts[n - 1], ts[n]))
            except ArithmeticError, ValueError:
                continue  # a jump
        elif n + 1 < len(ts) and before * here > 0 and here * values[n + 1] > 0:
            if not abs(before) >= abs(here) <= abs(values[n + 1]):
                continue
            try:
                t, least = find_minimum(distance, ts[n - 1], ts[n + 1])
            except ArithmeticError, ValueError:
                continue
            if least <= _TOUCH * size:
                found.append(t)
    return sorted(found)


def _between(points: Iterable[Point | None], low: float, high: float) -> list[Point]:
    """The points with x between the bounds, each once, from left to right."""
    edge = _SAME * (high - low)
    kept: list[Point] = []
    inside = [p for p in points if p is not None and low - edge <= p[0] <= high + edge]
    for point in sorted(inside):
        if all(math.dist(point, other) > edge for other in kept):
            kept.append(point)
    return kept


def nearest_middle(points: list[Point], low: float, high: float) -> Point | None:
    """The point nearest the bounds' middle, the left one of a tie."""
    middle = (low + high) / 2
    return min(points, key=lambda p: (round(abs(p[0] - middle), 9), p), default=None)


def zeros(curve: Curve, low: float, high: float) -> list[Point]:
    """Where the curve meets the x-axis between the bounds."""
    if isinstance(curve, Implicit):
        return _between(
            ((x, 0.0) for x in roots(lambda x: curve.relation(x, 0.0), low, high)), low, high
        )
    found = [curve.place(t) for t in roots(_part(curve, 1), curve.low, curve.high)]
    return _between(((p[0], 0.0) for p in found if p is not None), low, high)


def _part(curve: Traced, which: int) -> Callable[[float], float]:
    def part(t: float) -> float:
        point = curve.place(t)
        return math.nan if point is None else point[which]

    return part


def turning_point(curve: Curve, low: float, high: float, *, highest: bool) -> Point | None:
    """The highest or lowest point of the curve between the bounds, which may be at one."""
    sign = -1.0 if highest else 1.0
    found: list[Point] = []
    if isinstance(curve, Implicit):
        drawn = [p for line in curve.lines for p in line if low <= p[0] <= high]
        if not drawn:
            return None
        start = min(drawn, key=lambda p: sign * p[1])
        g = curve.relation
        flat = _newton(lambda x, y: (_number(g, x, y), _partials(g, x, y)[0]), start)
        if flat is not None and sign * flat[1] <= sign * start[1] + _near(start):
            found = _between([flat], low, high)
        ys = [p[1] for line in curve.lines for p in line]
        reach = 0.05 * (max(ys) - min(ys)) + _near(start)
        for x in (low, high):
            at = roots(lambda y, x=x: g(x, y), min(ys) - reach, max(ys) + reach)
            found.extend((x, y) for y in at)
        return min(found or [start], key=lambda p: sign * p[1])

    def height(t: float) -> float:
        point = curve.place(t)
        if point is None or not low - 1e-12 <= point[0] <= high + 1e-12:
            return math.inf
        return sign * point[1]

    ts = [curve.low + (curve.high - curve.low) * n / _LOOKS for n in range(_LOOKS + 1)]
    best = min(ts, key=height)
    if not math.isfinite(height(best)):
        return None
    step = (curve.high - curve.low) / _LOOKS
    a, b = max(curve.low, best - step), min(curve.high, best + step)
    places = [curve.place(best)]
    part = _part(curve, 0)
    for edge in (low, high):  # where the curve passes a bound
        places += [curve.place(t) for t in roots(lambda t, e=edge: part(t) - e, a, b)]
    with contextlib.suppress(ArithmeticError, ValueError):
        places.append(curve.place(find_minimum(height, a, b)[0]))
    return min(_between(places, low, high), key=lambda p: sign * p[1], default=None)


def crossings(first: Curve, second: Curve, low: float, high: float) -> list[Point]:
    """Where two curves meet between the bounds."""
    if isinstance(first, Implicit) and not isinstance(second, Implicit):
        first, second = second, first
    if isinstance(first, Traced) and isinstance(second, Implicit):
        return _on(first, second.relation, low, high)
    if isinstance(first, Traced) and isinstance(second, Traced):
        if first.function is not None:
            first, second = second, first
        if second.function is not None:
            f = second.function
            return _on(first, lambda x, y: y - f(x), low, high)
        return _traced_crossings(first, second, low, high)
    assert isinstance(first, Implicit)
    assert isinstance(second, Implicit)
    g, h = first.relation, second.relation
    starts = [
        a if abs(_number(h, *a)) < abs(_number(h, *b)) else b
        for line in first.lines
        for a, b in pairwise(line)
        if _number(h, *a) * _number(h, *b) <= 0
    ]
    return _between(
        (_newton(lambda x, y: (_number(g, x, y), _number(h, x, y)), p) for p in starts), low, high
    )


def _on(curve: Traced, relation: Relation, low: float, high: float) -> list[Point]:
    """The points of a traced curve where a relation holds."""

    def off(t: float) -> float:
        point = curve.place(t)
        return math.nan if point is None else float(relation(*point))

    start, end = curve.low, curve.high
    if curve.function is not None:  # x is the parameter: only between the bounds
        start, end = max(start, low), min(end, high)
    return _between((curve.place(t) for t in roots(off, start, end)), low, high)


def _traced_crossings(first: Traced, second: Traced, low: float, high: float) -> list[Point]:
    def samples(curve: Traced) -> list[tuple[float, Point]]:
        step = (curve.high - curve.low) / 400
        places = ((curve.low + n * step, curve.place(curve.low + n * step)) for n in range(401))
        return [(t, p) for t, p in places if p is not None]

    ones, twos = samples(first), samples(second)
    found: list[Point | None] = []
    for (t0, a), (t1, b) in pairwise(ones):
        left, right = min(a[0], b[0]), max(a[0], b[0])
        bottom, top = min(a[1], b[1]), max(a[1], b[1])
        for (s0, c), (s1, d) in pairwise(twos):
            if max(c[0], d[0]) < left or min(c[0], d[0]) > right:
                continue
            if max(c[1], d[1]) < bottom or min(c[1], d[1]) > top:
                continue

            def apart(t: float, s: float) -> Point:
                p, q = first.place(t), second.place(s)
                return (
                    (math.nan, math.nan) if p is None or q is None else (p[0] - q[0], p[1] - q[1])
                )

            solved = _newton(apart, ((t0 + t1) / 2, (s0 + s1) / 2))
            if solved is not None and abs(solved[0] - t0) <= 3 * abs(t1 - t0):
                found.append(first.place(solved[0]))
    return _between(found, low, high)


def gradient(curve: Curve, near: Point, scale: Point = (1.0, 1.0)) -> tuple[Point, float] | None:
    """The point of the curve at x = near[0] closest to `near` in y, with dy/dx there; None if
    the curve is not there, or is vertical. `scale` is a pixel's size in x and y."""
    x, y = near
    points: list[tuple[Point, float]] = []
    if isinstance(curve, Implicit):
        g = curve.relation
        reach = max((abs(p[1] - y) for line in curve.lines for p in line), default=0.0) + scale[1]
        for root in roots(lambda v: g(x, v), y - reach, y + reach):
            across, up = _partials(g, x, root)
            if abs(up) > _SAME * abs(across):
                points.append(((x, root), -across / up))
    else:
        part = _part(curve, 0)
        for t in roots(lambda v: part(v) - x, curve.low, curve.high):
            h = 1e-5 * max(1.0, abs(t))
            here, before, after = curve.place(t), curve.place(t - h), curve.place(t + h)
            if here is None or before is None or after is None:
                continue
            run, rise = after[0] - before[0], after[1] - before[1]
            if abs(run) > _SAME * abs(rise):
                points.append((here, rise / run))
    return min(points, key=lambda found: abs(found[0][1] - y), default=None)


def _near(point: Point) -> float:
    return _STEP * max(1.0, abs(point[0]), abs(point[1]))


def _partials(g: Relation, x: float, y: float) -> tuple[float, float]:
    h, k = _STEP * max(1.0, abs(x)), _STEP * max(1.0, abs(y))
    across = (_number(g, x + h, y) - _number(g, x - h, y)) / (2 * h)
    return across, (_number(g, x, y + k) - _number(g, x, y - k)) / (2 * k)


def _newton(equations: Callable[[float, float], Point], start: Point) -> Point | None:
    """Two equations in two unknowns solved from `start`; None if it does not settle."""
    x, y = start
    for _ in range(40):
        a, b = equations(x, y)
        h, k = 1e-6 * max(1.0, abs(x)), 1e-6 * max(1.0, abs(y))
        ax, bx = (
            (p - q) / (2 * h) for p, q in zip(equations(x + h, y), equations(x - h, y), strict=True)
        )
        ay, by = (
            (p - q) / (2 * k) for p, q in zip(equations(x, y + k), equations(x, y - k), strict=True)
        )
        area = ax * by - ay * bx
        if not math.isfinite(area) or area == 0 or not math.isfinite(a + b):
            return None
        dx, dy = (a * by - ay * b) / area, (ax * b - a * bx) / area
        x, y = x - dx, y - dy
        if abs(dx) <= 1e-10 * max(1.0, abs(x)) and abs(dy) <= 1e-10 * max(1.0, abs(y)):
            return x, y
    return None
