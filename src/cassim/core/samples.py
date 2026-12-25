"""What the tests and intervals work out before any distribution is asked: the spread of two
samples, a line's slope and its error, and which tail a p-value is.

`math` only, so both can use it: the engine (`core.compat.inference`, with mpmath's
distributions) and ClassPad's screens, whose Python has no mpmath (`devices.classpad.densities`).
The distributions stay two on purpose: the tests check one against the other.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

_MIN_SAMPLE = 2  # one degree of freedom
_MIN_LINE = 3


def p_value(statistic: float, below: Callable[[float], float], alternative: int) -> float:
    """The p-value of `statistic`, given P(X ≤ x): `alternative` is 0 for ≠, negative for < and
    positive for >."""
    lower = below(statistic)
    if alternative == 0:
        return min(1.0, 2 * min(lower, 1 - lower))
    return lower if alternative < 0 else 1 - lower


@dataclass(frozen=True, slots=True)
class Spread:
    error: float  # the standard error of the difference of the means
    degrees: float
    pooled: float | None  # the pooled deviation sp, when the samples are pooled


def two_sample_spread(
    first: tuple[float, int], second: tuple[float, int], *, pooled: bool
) -> Spread:
    """Welch's spread of two samples, each its sample deviation and size, or the pooled one.
    ValueError when a sample is too small, or neither varies."""
    (s1, n1), (s2, n2) = first, second
    if n1 < _MIN_SAMPLE or n2 < _MIN_SAMPLE or s1 < 0 or s2 < 0 or s1 == s2 == 0:
        raise ValueError((first, second))
    if pooled:
        degrees = n1 + n2 - 2
        sp = math.sqrt(((n1 - 1) * s1**2 + (n2 - 1) * s2**2) / degrees)
        return Spread(sp * math.sqrt(1 / n1 + 1 / n2), degrees, sp)
    a, b = s1**2 / n1, s2**2 / n2
    return Spread(math.sqrt(a + b), (a + b) ** 2 / (a**2 / (n1 - 1) + b**2 / (n2 - 1)), None)


@dataclass(frozen=True, slots=True)
class Line:
    intercept: float
    slope: float
    residual: float  # the residuals' standard deviation, with n - 2 degrees of freedom
    slope_error: float
    correlation: float  # nan when y does not vary
    degrees: int


def fitted_line(xs: Sequence[float], ys: Sequence[float]) -> Line:
    """The least squares line y = a + b·x with what a t test of its slope needs."""
    count = len(xs)
    if count != len(ys) or count < _MIN_LINE:
        raise ValueError((count, len(ys)))
    mean_x, mean_y = math.fsum(xs) / count, math.fsum(ys) / count
    sxx = math.fsum((x - mean_x) ** 2 for x in xs)
    syy = math.fsum((y - mean_y) ** 2 for y in ys)
    sxy = math.fsum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    if sxx == 0:
        raise ValueError(sxx)
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    left = math.fsum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys, strict=True))
    residual = math.sqrt(left / (count - 2))
    correlation = sxy / math.sqrt(sxx * syy) if syy else math.nan
    return Line(intercept, slope, residual, residual / math.sqrt(sxx), correlation, count - 2)
