"""Compile and sample graph functions into the backend-neutral scene types."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from cassim.core.values import Expr
from cassim.graph.scene import Layer, Polyline, Scene, Stroke

_DEFAULT_STROKE = Stroke()
_MAX_ADAPTIVE_DEPTH = 16
_TICK_MULTIPLIERS = (1, 2, 5, 10)


@dataclass(frozen=True, slots=True)
class Window:
    """A finite graphing window in mathematical coordinates."""

    x_min: float = -10.0
    x_max: float = 10.0
    y_min: float = -20 / 3
    y_max: float = 20 / 3

    def __post_init__(self) -> None:
        bounds = (self.x_min, self.x_max, self.y_min, self.y_max)
        if not all(math.isfinite(value) for value in bounds):
            msg = "window bounds must be finite"
            raise ValueError(msg)
        if self.x_min >= self.x_max or self.y_min >= self.y_max:
            msg = "window minimums must be below their maximums"
            raise ValueError(msg)

    def to_screen(self, x: float, y: float, width: float, height: float) -> tuple[float, float]:
        """Map a mathematical point into screen pixels, with y increasing upward."""
        return (
            (x - self.x_min) * width / (self.x_max - self.x_min),
            (self.y_max - y) * height / (self.y_max - self.y_min),
        )


@dataclass(frozen=True, slots=True)
class Viewport:
    """A graph window and its screen-space dimensions."""

    window: Window
    width: float
    height: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(value) and value > 0 for value in (self.width, self.height)):
            msg = "plot dimensions must be finite and positive"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class CompiledFunction:
    """An expression and its checked, worker-ready Python math source."""

    source: str
    _function: Callable[[float], float] = field(repr=False, compare=False)

    def __call__(self, x: float) -> float:
        value = self._function(x)
        if isinstance(value, complex):
            msg = "graph function produced a non-real value"
            raise ValueError(msg)
        return float(value)


class GraphCompileError(ValueError):
    """An expression is outside the graph worker's supported math subset."""


def compile_function(expression: Expr, variable: Expr) -> CompiledFunction:
    """Compile a symbolic expression using only the graph worker's approved math functions."""
    from cassim.core.compat.sympy_adapter import compile_math  # noqa: PLC0415

    try:
        source, function = compile_math(expression.raw, variable.raw)
    except ValueError as error:
        raise GraphCompileError(str(error)) from error
    return CompiledFunction(source, function)


def automatic_tick_step(minimum: float, maximum: float) -> float:
    """Choose a 1-2-5 tick spacing that gives about 10–20 ticks per window."""
    if not math.isfinite(minimum) or not math.isfinite(maximum) or minimum >= maximum:
        msg = "tick bounds must be finite and increasing"
        raise ValueError(msg)
    span = maximum - minimum
    if not math.isfinite(span):
        msg = "tick span must be finite"
        raise ValueError(msg)
    target = span / 20
    if target == 0:
        return span
    magnitude = 10.0 ** math.floor(math.log10(target))
    if magnitude == 0:
        return target
    normalized = target / magnitude
    multiplier = next(value for value in _TICK_MULTIPLIERS if normalized <= value)
    return multiplier * magnitude


def tick_values(minimum: float, maximum: float) -> tuple[float, ...]:
    """Return tick positions for an automatically scaled axis."""
    step = automatic_tick_step(minimum, maximum)
    first = math.ceil(minimum / step)
    last = math.floor(maximum / step)
    return tuple(index * step for index in range(first, last + 1))


@dataclass(frozen=True, slots=True)
class Mesh:
    """How finely a curve is sampled: a base point every `step_pixels` across, and midpoints
    added, up to `max_depth` deep, where the curve bends by more than `tolerance_pixels`. An
    interval still bending at `max_depth` is broken, or with `join_bends` drawn through its
    midpoint (a rough mesh would otherwise leave most of a wavy curve out); either way it is broken
    where a value is undefined or the curve jumps more than the screen's height."""

    step_pixels: float = 1.0
    max_depth: int = 8
    tolerance_pixels: float = 0.75
    join_bends: bool = False


FINE = Mesh()
# While a pinch, drag or resize is going: about a fifth of the work to work out and to draw. A
# fine drawing follows when it stops.
MAX_EVALUATIONS = 12_000  # of one curve in one window: about 30 for each pixel across
ROUGH = Mesh(step_pixels=4.0, max_depth=2, join_bends=True)


def _check_mesh(mesh: Mesh) -> None:
    tolerance_pixels, max_depth, step_pixels = (
        mesh.tolerance_pixels,
        mesh.max_depth,
        mesh.step_pixels,
    )
    if not math.isfinite(tolerance_pixels) or tolerance_pixels <= 0:
        msg = "sampling tolerance must be finite and positive"
        raise ValueError(msg)
    if not math.isfinite(step_pixels) or step_pixels <= 0:
        msg = "sampling step must be finite and positive"
        raise ValueError(msg)
    if not 1 <= max_depth <= _MAX_ADAPTIVE_DEPTH:
        msg = f"max_depth must be between 1 and {_MAX_ADAPTIVE_DEPTH}"
        raise ValueError(msg)


def sample_function(
    function: Callable[[float], float],
    viewport: Viewport,
    *,
    stroke: Stroke = _DEFAULT_STROKE,
    mesh: Mesh = FINE,
) -> tuple[Polyline, ...]:
    """Adaptively sample a function, splitting undefined points and unresolved jumps.

    The base grid is one point per `mesh.step_pixels` across (FINE: every pixel). Midpoints are
    added where the curve is nonlinear at screen resolution; an interval that remains unresolved
    at `mesh.max_depth` is broken rather than drawn as a false connecting line.
    """
    tolerance_pixels, max_depth, step_pixels = (
        mesh.tolerance_pixels,
        mesh.max_depth,
        mesh.step_pixels,
    )
    _check_mesh(mesh)

    window = viewport.window
    width = viewport.width
    height = viewport.height

    evaluations = 0

    def evaluate(x: float) -> float | None:
        nonlocal evaluations
        evaluations += 1
        try:
            value = float(function(x))
        except ArithmeticError, ValueError, TypeError:  # TypeError: a complex value
            return None
        return value if math.isfinite(value) else None

    y_span = window.y_max - window.y_min

    above, below = window.y_max + y_span, window.y_min - y_span

    def out_of_sight(y0: float, ym: float, y1: float) -> bool:
        """The piece is a whole window above or below the plot."""
        return min(y0, ym, y1) > above or max(y0, ym, y1) < below

    def needs_refinement(y0: float, ym: float, y1: float) -> bool:
        chord_error = abs(ym - (y0 + y1) / 2) * height / y_span
        chord_height = abs(y1 - y0) * height / y_span
        return chord_error > tolerance_pixels or chord_height > height

    def refine(
        x0: float,
        y0: float | None,
        x1: float,
        y1: float | None,
        depth: int,
    ) -> list[tuple[float, float | None]]:
        midpoint = (x0 + x1) / 2
        ym = evaluate(midpoint)
        if y0 is None and ym is None and y1 is None:
            # Not defined at either end or in the middle: there is nothing here to find.
            # Each such piece went to the last depth, so ln(x) spent most of its points
            # left of the y axis.
            return [(x0, None), (x1, None)]
        if y0 is not None and ym is not None and y1 is not None and out_of_sight(y0, ym, y1):
            # Not seen, so not worked out further, and not joined to its neighbours (the two
            # sides of a pole are both far off the top). Zoomed far in on 1/x every piece
            # is like this: each went to the last depth, about 98,000 points for a drawing,
            # which held a phone for seconds (Simon, Pixel 6, 2026-11-30).
            return [(x0, y0), (midpoint, None), (x1, y1)]
        unresolved = y0 is None or ym is None or y1 is None or needs_refinement(y0, ym, y1)
        if not unresolved:
            return [(x0, y0), (x1, y1)]
        # Out of points too: a curve that wavers everywhere (sin(1/x) zoomed far in) would
        # take every piece to the last depth
        if depth == max_depth or evaluations > MAX_EVALUATIONS:
            if (
                mesh.join_bends
                and y0 is not None
                and ym is not None
                and y1 is not None
                and abs(y1 - y0) / y_span <= 1
            ):
                return [(x0, y0), (midpoint, ym), (x1, y1)]
            return [(x0, y0), (midpoint, None), (x1, y1)]
        left = refine(x0, y0, midpoint, ym, depth + 1)
        right = refine(midpoint, ym, x1, y1, depth + 1)
        return [*left, *right[1:]]

    pixel_columns = max(1, math.ceil(width / step_pixels))
    x_values = [
        window.x_min + index * (window.x_max - window.x_min) / pixel_columns
        for index in range(pixel_columns + 1)
    ]
    samples: list[tuple[float, float | None]] = []
    for x0, x1 in pairwise(x_values):
        y0, y1 = evaluate(x0), evaluate(x1)
        interval = refine(x0, y0, x1, y1, 0)
        samples.extend(interval if not samples else interval[1:])

    branches: list[Polyline] = []
    points: list[tuple[float, float]] = []
    for x, y in samples:
        if y is None:
            if len(points) > 1:
                branches.append(Polyline(tuple(points), stroke))
            points = []
            continue
        points.append(window.to_screen(x, y, width, height))
    if len(points) > 1:
        branches.append(Polyline(tuple(points), stroke))
    return tuple(branches)


def sample_traced(
    point: Callable[[float], tuple[float, float]],
    viewport: Viewport,
    theta: tuple[float, float, float],
    stroke: Stroke,
) -> list[Polyline]:
    """A curve through `point(t)` for t from `theta`'s low to high in its steps, broken where
    it is undefined: a parametric or polar graph (Cauchy check 4, P12). At most 10,000 steps."""
    low, high, step = theta
    window, width, height = viewport.window, viewport.width, viewport.height
    if not (step > 0 and math.isfinite(low) and math.isfinite(high)) or high < low:
        return []
    count = min(int((high - low) / step + 1e-9), 10_000)
    pieces: list[list[tuple[float, float]]] = [[]]
    for n in range(count + 1):
        t = high if n == count and low + n * step > high else low + n * step
        try:
            x, y = point(t)
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError
        except ArithmeticError, ValueError, TypeError:
            if pieces[-1]:
                pieces.append([])
            continue
        pieces[-1].append(window.to_screen(x, y, width, height))
    return [Polyline(tuple(piece), stroke) for piece in pieces if len(piece) > 1]


def function_scene(
    functions: Sequence[tuple[Callable[[float], float], Stroke]],
    viewport: Viewport,
) -> Scene:
    """Build the curve layer of a graph scene from functions in one window."""
    curves = tuple(
        curve
        for function, stroke in functions
        for curve in sample_function(function, viewport, stroke=stroke)
    )
    return Scene(viewport.width, viewport.height, (Layer("curves", curves),))
