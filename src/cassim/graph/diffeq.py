"""First-order differential equations y' = f(x, y) for the Graphs page (FR-GRAPH-001), headless.

The settings and their defaults are the device's (emulator run 12, R12-AF6): Euler's method with
one iteration between plot steps, from x = -10 to 10 in steps of 0.1, over a slope field 14
segments across.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from cassim.graph.sampling import Viewport
from cassim.graph.scene import Polyline, Segments, Stroke

type Slope = Callable[[float, float], float]

EULER, RUNGE_KUTTA = "euler", "runge_kutta"
FIELD_NONE, FIELD_SLOPE = "none", "slope"
MAX_ITERATIONS = 100
MAX_RESOLUTION = 100
MAX_STEPS = 10_000  # plot steps each way, as a parametric graph's limit
_SEGMENT = 0.6  # a field segment's length, as a share of the space between them
_TOO_BIG = 1e12  # a solution this far out has run away: it is not followed further


@dataclass(frozen=True)
class Method:
    """How a differential equation is solved and its field drawn."""

    method: str = EULER
    iterations: int = 1
    field: str = FIELD_SLOPE
    resolution: int = 14


def _slope(f: Slope, x: float, y: float) -> float | None:
    try:
        value = float(f(x, y))
    except ArithmeticError, TypeError, ValueError:
        return None
    return value if math.isfinite(value) else None


def _advance(f: Slope, x: float, y: float, h: float, method: str) -> float | None:
    """y one step of h on; None where a slope is undefined or the solution runs away."""
    first = _slope(f, x, y)
    if first is None:
        return None
    rise = first
    if method == RUNGE_KUTTA:
        second = _slope(f, x + h / 2, y + h * first / 2)
        third = None if second is None else _slope(f, x + h / 2, y + h * second / 2)
        fourth = None if third is None else _slope(f, x + h, y + h * third)
        if second is None or third is None or fourth is None:
            return None
        rise = (first + 2 * second + 2 * third + fourth) / 6
    found = y + h * rise
    return found if abs(found) < _TOO_BIG else None


def solution(
    f: Slope, start: tuple[float, float], span: tuple[float, float, float], how: Method
) -> list[tuple[float, float]]:
    """The solution through `start`, a point each plot step to both sides as far as the span
    goes, from left to right. It stops where a slope is undefined."""
    low, high, step = span
    x0, y0 = start

    def one_way(sign: int, reach: float) -> list[tuple[float, float]]:
        found: list[tuple[float, float]] = []
        y: float | None = y0
        h = sign * step / how.iterations
        for n in range(min(int(reach / step + 1e-9), MAX_STEPS)):
            for i in range(how.iterations):
                assert y is not None
                y = _advance(f, x0 + sign * n * step + i * h, y, h, how.method)
                if y is None:
                    return found
            found.append((x0 + sign * (n + 1) * step, y))
        return found

    left = one_way(-1, max(0.0, x0 - low))
    points = [*reversed(left), (x0, y0), *one_way(1, max(0.0, high - x0))]
    return [(x, y) for x, y in points if low - 1e-9 <= x <= high + 1e-9]


def curve(points: list[tuple[float, float]], viewport: Viewport, stroke: Stroke) -> list[Polyline]:
    """A solution's points joined. One far off the plot is drawn at most a plot's height off."""
    width, height = viewport.width, viewport.height
    shown = [viewport.window.to_screen(x, y, width, height) for x, y in points]
    kept = tuple((x, min(max(y, -height), 2 * height)) for x, y in shown)
    return [Polyline(kept, stroke)] if len(kept) > 1 else []


def slope_field(f: Slope, viewport: Viewport, resolution: int, stroke: Stroke) -> list[Segments]:
    """Short segments with the slope at their middles, `resolution` across the plot and as far
    apart down it; none where the slope is undefined."""
    window, width, height = viewport.window, viewport.width, viewport.height
    space = width / resolution
    x_scale = width / (window.x_max - window.x_min)
    y_scale = height / (window.y_max - window.y_min)
    points: list[tuple[float, float]] = []
    for row in range(math.ceil(height / space)):
        for column in range(resolution):
            px, py = (column + 0.5) * space, (row + 0.5) * space
            if py > height:
                continue
            slope = _slope(f, window.x_min + px / x_scale, window.y_max - py / y_scale)
            if slope is None:
                continue
            across, down = x_scale, -slope * y_scale
            half = _SEGMENT * space / 2 / math.hypot(across, down)
            points.append((px - across * half, py - down * half))
            points.append((px + across * half, py + down * half))
    return [Segments(tuple(points), stroke)] if points else []
