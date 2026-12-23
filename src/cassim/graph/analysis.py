"""Headless numerical tools for Trace and Analyze Graph.

How an answer between two bounds is found (FR-GRAPH-003; Simon asked for a stable method,
2026-12-05). Everything here is deterministic: the same function and bounds give the same
answer, and no answer lies outside the bounds.

- A zero (`first_zero`; Zero and Intersection use `middle_zero`, the zero nearest the middle
  of the bounds, the left one of a tie, as the device does: run 10, R10-A1, R10-A2): the bounds
  are sampled at `SCAN` + 1 evenly spaced points. Each place where the sign changes between two
  samples is refined by Brent's method (`find_zero`: inverse quadratic and secant steps,
  falling back to bisection, so the bracket always holds the root) to full double precision.
  A sign change that is not a root, where the function jumps (a step) or runs off to infinity
  (a pole, tan x), is refused. Where the graph only touches the axis (x² at 0, two roots closer
  than the sample spacing) a sample nearer zero than both neighbours is refined by golden
  section on |f| and kept if |f| is zero to rounding there.
- A minimum or maximum: the sample with the least (greatest) value, the leftmost of equals, is
  refined by golden section between its neighbours, so with several turning points between the
  bounds the lowest (highest) one is found, not whichever golden section would fall into.
- An inflection: the leftmost sign change of a central second difference, by Brent's method.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from dataclasses import dataclass

type Function = Callable[[float], float]
type Point = tuple[float, float]
_MAX_QUADRATURE_DEPTH = 24
SCAN = 200  # evenly spaced pieces the bounds are sampled in, to see where the answers are
_EPSILON = sys.float_info.epsilon
_X_TOLERANCE = 1e-15  # the absolute part of a root's tolerance; the relative part is 2 eps |x|
_MAX_ITERATIONS = 200  # Brent's method needs about 10 to 60 on a double bracket
# A sign change is a root only if the function comes this near zero (as a share of its size at
# the bracket's ends) once the bracket has shrunk to rounding: a jump or a pole does not.
_JUMP = 1e-3
_TOUCH = 1e-10  # |f| at a touch, as a share of the largest |f| sampled, that counts as zero
_INVPHI = (math.sqrt(5) - 1) / 2
_TIE = 1e-9  # two zeros this near equally far from the middle (a share of the span) tie


@dataclass(frozen=True, slots=True)
class _SimpsonSegment:
    lower: float
    upper: float
    lower_value: float
    midpoint_value: float
    upper_value: float
    estimate: float
    tolerance: float
    depth: int


class GraphEvaluationError(ArithmeticError):
    """A graph function could not be evaluated as a finite real number."""


def _evaluate(function: Function, x: float) -> float:
    try:
        value = float(function(x))
    except (ArithmeticError, TypeError, ValueError) as error:
        raise GraphEvaluationError(f"graph function is undefined at x={x}") from error
    if not math.isfinite(value):
        raise GraphEvaluationError(f"graph function is not finite at x={x}")
    return value


def _value(function: Function, x: float) -> float | None:
    """f(x), or None where it is not a finite real number."""
    try:
        return _evaluate(function, x)
    except GraphEvaluationError:
        return None


def _validate_interval(lower: float, upper: float, tolerance: float) -> None:
    if not math.isfinite(lower) or not math.isfinite(upper) or lower >= upper:
        msg = "bounds must be finite and increasing"
        raise ValueError(msg)
    if not math.isfinite(tolerance) or tolerance <= 0:
        msg = "tolerance must be finite and positive"
        raise ValueError(msg)


def _samples(function: Function, lower: float, upper: float) -> list[tuple[float, float | None]]:
    """(x, f(x)) at SCAN + 1 evenly spaced points from lower to upper, both included."""
    points = []
    for index in range(SCAN + 1):
        x = upper if index == SCAN else lower + (upper - lower) * index / SCAN
        points.append((x, _value(function, x)))
    return points


def _brent_step(
    xs: tuple[float, float, float],
    fs: tuple[float, float, float],
    steps: tuple[float, float],
    middle: float,
    step_tolerance: float,
) -> tuple[float, float]:
    """Brent's next step (d) and the one before (e): an interpolation if it is inside the
    bracket and shrinks it fast enough, else half the bracket."""
    (a, b, c), (fa, fb, fc), (d, e) = xs, fs, steps
    if abs(e) < step_tolerance or abs(fa) <= abs(fb):
        return middle, middle
    s = fb / fa
    if a == c:  # the secant
        p, q = 2 * middle * s, 1 - s
    else:  # inverse quadratic interpolation
        q, r = fa / fc, fb / fc
        p = s * (2 * middle * q * (q - r) - (b - a) * (r - 1))
        q = (q - 1) * (r - 1) * (s - 1)
    if p > 0:
        q = -q
    else:
        p = -p
    if 2 * p < min(3 * middle * q - abs(step_tolerance * q), abs(e * q)):
        return p / q, d
    return middle, middle  # too slow or off the bracket: bisect


def find_zero(
    function: Function,
    lower: float,
    upper: float,
    *,
    tolerance: float = _X_TOLERANCE,
    max_iterations: int = _MAX_ITERATIONS,
) -> float:
    """The root in a sign-changing bracket, by Brent's method (Brent 1973, `zero`): it keeps a
    bracket and takes an interpolation step only when it shrinks the bracket fast enough, else
    it bisects, so it never leaves the bounds and always converges. It stops when the bracket
    is `tolerance` + 4 eps |x| wide. A sign change that does not come near zero as the bracket
    shrinks (a jump, a pole) is refused with ArithmeticError."""
    _validate_interval(lower, upper, tolerance)
    if max_iterations < 1:
        msg = "max_iterations must be positive"
        raise ValueError(msg)
    a, b = lower, upper
    fa, fb = _evaluate(function, a), _evaluate(function, b)
    if fa == 0:
        return a
    if fb == 0:
        return b
    if (fa < 0) == (fb < 0):
        msg = "bounds do not bracket a zero"
        raise ValueError(msg)
    size = max(abs(fa), abs(fb))
    c, fc = a, fa
    d = e = b - a
    for _ in range(max_iterations):
        if (fb < 0) == (fc < 0):  # c is kept on the other side of the root from b
            c, fc = a, fa
            d = e = b - a
        if abs(fc) < abs(fb):  # b is the best guess so far
            a, b, c = b, c, b
            fa, fb, fc = fb, fc, fb
        step_tolerance = 2 * _EPSILON * abs(b) + tolerance / 2
        middle = (c - b) / 2
        if abs(middle) <= step_tolerance or fb == 0:
            if fb != 0 and min(abs(fb), abs(fc)) > _JUMP * size:
                msg = "zero search did not converge to a root"
                raise ArithmeticError(msg)
            return b
        d, e = _brent_step((a, b, c), (fa, fb, fc), (d, e), middle, step_tolerance)
        a, fa = b, fb
        b += d if abs(d) > step_tolerance else math.copysign(step_tolerance, middle)
        fb = _evaluate(function, b)
    msg = "zero search did not converge within the iteration limit"
    raise ArithmeticError(msg)


def _golden(function: Function, lower: float, upper: float, tolerance: float) -> Point:
    """The least value of `function` on [lower, upper] by golden section: (x, f(x)) at the best
    point it evaluated. Undefined values count as larger than any other."""

    def value(x: float) -> float:
        found = _value(function, x)
        return math.inf if found is None else found

    left = upper - _INVPHI * (upper - lower)
    right = lower + _INVPHI * (upper - lower)
    f_left, f_right = value(left), value(right)
    best = min((f_left, left), (f_right, right))
    # relative to the bounds' size, so a minimum between 0 and 1e-20 is found as well
    scale = max(abs(lower), abs(upper))
    for _ in range(300):
        if upper - lower <= tolerance * scale or not lower < left < right < upper:
            break
        if f_left <= f_right:
            upper, right, f_right = right, left, f_left
            left = upper - _INVPHI * (upper - lower)
            f_left = value(left)
            best = min(best, (f_left, left))
        else:
            lower, left, f_left = left, right, f_right
            right = lower + _INVPHI * (upper - lower)
            f_right = value(right)
            best = min(best, (f_right, right))
    middle = (lower + upper) / 2
    best = min(best, (value(middle), middle))
    return best[1], best[0]


def _touch(function: Function, lower: float, upper: float, size: float) -> float | None:
    """A zero where the graph touches the axis between two samples, or None."""
    x, smallest = _golden(lambda t: abs(function(t)), lower, upper, 1e-15)
    return x if smallest <= _TOUCH * size else None


def _looks(
    function: Function, lower: float, upper: float, tolerance: float, *, touches: bool
) -> tuple[list[tuple[float, float | None]], list[tuple[float, int, int]], float]:
    """The samples, where to look for a zero (by the left end of each search) and the largest
    |f| sampled: a sample that is zero, a sign change between two samples, and (with
    `touches`) a sample nearer zero than its neighbours on the same side of the axis, an end
    sample included (a touch between it and the bound)."""
    _validate_interval(lower, upper, tolerance)
    points = _samples(function, lower, upper)
    sizes = [abs(y) for _, y in points if y is not None]
    if not sizes:
        msg = "graph function is undefined between the bounds"
        raise GraphEvaluationError(msg)
    looks: list[tuple[float, int, int]] = []  # left end, kind (0 zero, 1 bracket, 2 touch), i
    for index, (x, y) in enumerate(points):
        if y is None:
            continue
        if y == 0:
            looks.append((x, 0, index))
            continue
        before = points[index - 1][1] if index > 0 else None
        if before is not None and before != 0 and (before < 0) != (y < 0):
            looks.append((points[index - 1][0], 1, index))
        if touches and _dips(points, index):
            looks.append((points[max(index - 1, 0)][0], 2, index))
    looks.sort()
    return points, looks, max(sizes)


def first_zero(
    function: Function,
    lower: float,
    upper: float,
    *,
    tolerance: float = _X_TOLERANCE,
    touches: bool = True,
) -> float:
    """The leftmost zero between the bounds: a sign change refined by `find_zero`, or with
    `touches` a place where the graph touches the axis. ValueError if there is none."""
    points, looks, size = _looks(function, lower, upper, tolerance, touches=touches)
    best: float | None = None
    for left, kind, index in looks:
        if best is not None and left > best:
            break  # every search left starts right of the zero found
        found = _look(function, points, kind, index, (tolerance, size))
        if found is not None and (best is None or found < best):
            best = found
    if best is None:
        msg = "no zero between the bounds"
        raise ValueError(msg)
    return best


def middle_zero(
    function: Function, lower: float, upper: float, *, tolerance: float = _X_TOLERANCE
) -> float:
    """The zero between the bounds nearest their middle, the left one of two equally near:
    Zero and Intersection on the device (emulator check 6, run 10, R10-A1, R10-A2: bounds -3
    and 3 on (x+2)x(x-2) give 0, -2.6 and 1 give 0). ValueError if there is none."""
    points, looks, size = _looks(function, lower, upper, tolerance, touches=True)
    found = [
        zero
        for _, kind, index in looks
        if (zero := _look(function, points, kind, index, (tolerance, size))) is not None
    ]
    if not found:
        msg = "no zero between the bounds"
        raise ValueError(msg)
    middle = (lower + upper) / 2
    nearest = min(abs(zero - middle) for zero in found)
    tie = _TIE * (upper - lower)
    return min(zero for zero in found if abs(zero - middle) <= nearest + tie)


def _dips(points: list[tuple[float, float | None]], index: int) -> bool:
    """Sample `index` is nearer zero than the samples either side, all on one side of 0."""
    y = points[index][1]
    if y is None:
        return False
    neighbours = [points[n][1] for n in (index - 1, index + 1) if 0 <= n < len(points)]
    # A neighbour that is exactly zero is a zero of its own; it does not stop this sample being
    # a dip, since two zeros can sit between two samples (one of them on the sample).
    return y != 0 and all(
        other is not None and (other == 0 or ((other < 0) == (y < 0) and abs(y) <= abs(other)))
        for other in neighbours
    )


def _look(
    function: Function,
    points: list[tuple[float, float | None]],
    kind: int,
    index: int,
    limits: tuple[float, float],
) -> float | None:
    """The zero one search finds, or None: a sample that is zero (kind 0), a sign change
    refined by Brent's method (1), a touch (2)."""
    tolerance, size = limits
    if kind == 0:
        return points[index][0]
    if kind == 1:
        try:
            return find_zero(function, points[index - 1][0], points[index][0], tolerance=tolerance)
        except ArithmeticError:
            return None  # a pole or a jump
    left = points[max(index - 1, 0)][0]
    right = points[min(index + 1, len(points) - 1)][0]
    # Two zeros between neighbouring samples hide their sign change: the graph crosses and
    # comes back. Its far side shows as a value of the other sign at the least of sign·f.
    sign = 1.0 if (points[index][1] or 0.0) > 0 else -1.0
    far, value = _golden(lambda t: sign * function(t), left, right, 1e-15)
    if value < 0:
        try:
            return find_zero(function, left, far, tolerance=tolerance)
        except ArithmeticError, ValueError:
            pass
    return _touch(function, left, right, size)


def derivative(function: Function, x: float) -> float:
    """Estimate dy/dx with a scale-aware central difference."""
    if not math.isfinite(x):
        msg = "the derivative position must be finite"
        raise ValueError(msg)
    step = 1e-5 * max(1.0, abs(x))
    return (_evaluate(function, x + step) - _evaluate(function, x - step)) / (2 * step)


_DIPS = 8  # how many more dips among the samples Minimum and Maximum refine
_ROUNDING = 1e-9  # a dip must be lower than the best by this share of the values' size


def _extremum(
    function: Function, lower: float, upper: float, *, maximum: bool, tolerance: float
) -> Point:
    """The least (greatest) value between the bounds: the best sample, refined between its
    neighbours by golden section. A narrow turning point can hide between two samples, so the
    next best dips among the samples are refined too, and one of them is the answer when it is
    lower by more than rounding (equal turning points keep the best sample's)."""
    _validate_interval(lower, upper, tolerance)
    sign = -1.0 if maximum else 1.0
    points = _samples(function, lower, upper)
    defined = [(sign * y, index) for index, (_, y) in enumerate(points) if y is not None]
    if not defined:
        msg = "graph function is undefined between the bounds"
        raise GraphEvaluationError(msg)
    values = {index: value for value, index in defined}

    def refined(index: int) -> Point:
        left = points[max(index - 1, 0)][0]
        right = points[min(index + 1, SCAN)][0]
        x, value = _golden(lambda t: sign * function(t), left, right, tolerance)
        if value > values[index]:  # the sample itself was better (an end, a corner)
            return points[index][0], values[index]
        return x, value

    ranked = sorted(defined)  # the leftmost of equals first
    x, least = refined(ranked[0][1])
    dips = [
        index
        for value, index in ranked[1:]
        if all(value <= values.get(near, math.inf) for near in (index - 1, index + 1))
    ]
    rounding = _ROUNDING * max(abs(value) for value in values.values())
    for index in dips[:_DIPS]:
        other, value = refined(index)
        if value < least - rounding:
            x, least = other, value
    x = min(max(x, lower), upper)
    return x, _evaluate(function, x)


def find_minimum(
    function: Function, lower: float, upper: float, *, tolerance: float = 1e-10
) -> Point:
    """The least value between the bounds (the lowest of several turning points)."""
    return _extremum(function, lower, upper, maximum=False, tolerance=tolerance)


def find_maximum(
    function: Function, lower: float, upper: float, *, tolerance: float = 1e-10
) -> Point:
    """The greatest value between the bounds (the highest of several turning points)."""
    return _extremum(function, lower, upper, maximum=True, tolerance=tolerance)


def find_intersection(
    first: Function, second: Function, lower: float, upper: float, *, tolerance: float = 1e-15
) -> Point:
    """The intersection between the bounds nearest their middle (the left one of two equally
    near), a crossing or a tangent touch (R10-A2)."""
    x = middle_zero(
        lambda value: _evaluate(first, value) - _evaluate(second, value),
        lower,
        upper,
        tolerance=tolerance,
    )
    return x, _evaluate(first, x)


def find_inflection(
    function: Function, lower: float, upper: float, *, tolerance: float = 1e-12
) -> Point:
    """The leftmost inflection: where a central second difference changes sign."""

    def second_difference(x: float) -> float:
        step = 1e-3 * max(1.0, abs(x))
        return (
            _evaluate(function, x + step)
            - 2 * _evaluate(function, x)
            + _evaluate(function, x - step)
        ) / step**2

    x = first_zero(second_difference, lower, upper, tolerance=tolerance, touches=False)
    return x, _evaluate(function, x)


def integral(
    function: Function,
    lower: float,
    upper: float,
    *,
    tolerance: float = 1e-9,
    max_depth: int = 20,
) -> float:
    """Integrate a finite function with adaptive Simpson quadrature."""
    if not math.isfinite(tolerance) or tolerance <= 0:
        msg = "tolerance must be finite and positive"
        raise ValueError(msg)
    if not 1 <= max_depth <= _MAX_QUADRATURE_DEPTH:
        msg = f"max_depth must be between 1 and {_MAX_QUADRATURE_DEPTH}"
        raise ValueError(msg)
    if lower == upper:
        if not math.isfinite(lower):
            msg = "bounds must be finite"
            raise ValueError(msg)
        return 0.0
    if lower > upper:
        return -integral(function, upper, lower, tolerance=tolerance, max_depth=max_depth)
    _validate_interval(lower, upper, tolerance)
    f_lower = _evaluate(function, lower)
    f_upper = _evaluate(function, upper)
    midpoint = (lower + upper) / 2
    f_midpoint = _evaluate(function, midpoint)
    whole = (upper - lower) * (f_lower + 4 * f_midpoint + f_upper) / 6

    def refine(segment: _SimpsonSegment) -> float:
        middle = (segment.lower + segment.upper) / 2
        left_middle = (segment.lower + middle) / 2
        right_middle = (middle + segment.upper) / 2
        f_left_middle = _evaluate(function, left_middle)
        f_right_middle = _evaluate(function, right_middle)
        left_estimate = (
            (middle - segment.lower)
            * (segment.lower_value + 4 * f_left_middle + segment.midpoint_value)
            / 6
        )
        right_estimate = (
            (segment.upper - middle)
            * (segment.midpoint_value + 4 * f_right_middle + segment.upper_value)
            / 6
        )
        delta = left_estimate + right_estimate - segment.estimate
        if abs(delta) <= 15 * segment.tolerance:
            return left_estimate + right_estimate + delta / 15
        if segment.depth == 0:
            msg = "integral did not converge within the subdivision limit"
            raise ArithmeticError(msg)
        return refine(
            _SimpsonSegment(
                segment.lower,
                middle,
                segment.lower_value,
                f_left_middle,
                segment.midpoint_value,
                left_estimate,
                segment.tolerance / 2,
                segment.depth - 1,
            )
        ) + refine(
            _SimpsonSegment(
                middle,
                segment.upper,
                segment.midpoint_value,
                f_right_middle,
                segment.upper_value,
                right_estimate,
                segment.tolerance / 2,
                segment.depth - 1,
            )
        )

    return refine(
        _SimpsonSegment(lower, upper, f_lower, f_midpoint, f_upper, whole, tolerance, max_depth)
    )


def bounded_area(
    first: Function,
    second: Function,
    lower: float,
    upper: float,
    *,
    tolerance: float = 1e-9,
) -> float:
    """Return the unsigned area between two functions over typed x bounds."""
    return abs(
        integral(
            lambda x: abs(_evaluate(first, x) - _evaluate(second, x)),
            lower,
            upper,
            tolerance=tolerance,
        )
    )
