"""The continuous distributions the Statistics app's wizards need, on plain floats with `math`
only (slice 8h).

The app's screens run in the browser's own Python, which does not load mpmath (the engine's
worker does), so the normal, t, χ² and F distributions are worked out here: the normal from
`math.erfc`, the others from the regularised incomplete gamma and beta functions by their series
and continued fractions (Numerical Recipes, section 6.2 and 6.4), and the inverses by bisection.
The tests check them against `core.compat.distributions` (mpmath).
"""

from __future__ import annotations

import math
from collections.abc import Callable

_EPSILON = 1e-15
_TINY = 1e-300
_ITERATIONS = 500
_BISECTIONS = 200
_HALF = 0.5  # a symmetric distribution's area below its centre
_DOUBLINGS = 200
_ROOT_TWO = math.sqrt(2)


def _check_positive(value: float) -> None:
    if not value > 0:
        raise ValueError(value)


def _check_probability(area: float) -> None:
    if not 0 < area < 1:
        raise ValueError(area)


# ---- the normal distribution ------------------------------------------------------------------


def _phi(z: float) -> float:
    """P(Z ≤ z), accurate in both tails."""
    return 0.5 * math.erfc(-z / _ROOT_TWO)


def norm_pdf(x: float, mean: float, deviation: float) -> float:
    _check_positive(deviation)
    z = (x - mean) / deviation
    return math.exp(-z * z / 2) / (deviation * math.sqrt(2 * math.pi))


def norm_cdf(lower: float, upper: float, mean: float, deviation: float) -> float:
    _check_positive(deviation)
    low, high = (lower - mean) / deviation, (upper - mean) / deviation
    if low > 0:  # both in the upper tail: the difference of the smaller areas
        return 0.5 * (math.erfc(low / _ROOT_TWO) - math.erfc(high / _ROOT_TWO))
    return _phi(high) - _phi(low)


def inv_norm(area: float, mean: float, deviation: float) -> float:
    _check_probability(area)
    _check_positive(deviation)
    return mean + deviation * _invert(_phi, area, two_sided=True)


# ---- the incomplete gamma and beta functions --------------------------------------------------


def _gamma_below(a: float, x: float) -> float:
    """The regularised lower incomplete gamma function P(a, x)."""
    if x <= 0:
        return 0.0
    if math.isinf(x):
        return 1.0
    front = math.exp(-x + a * math.log(x) - math.lgamma(a))
    if x < a + 1:  # the series
        term = total = 1 / a
        n = a
        for _ in range(_ITERATIONS):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * _EPSILON:
                break
        return total * front
    return 1 - front * _gamma_fraction(a, x)


def _gamma_fraction(a: float, x: float) -> float:
    """Q(a, x)'s continued fraction, by Lentz's method."""
    b = x + 1 - a
    c, d = 1 / _TINY, 1 / b
    h = d
    for i in range(1, _ITERATIONS):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = _TINY if abs(d) < _TINY else d
        c = b + an / c
        c = _TINY if abs(c) < _TINY else c
        d = 1 / d
        step = d * c
        h *= step
        if abs(step - 1) < _EPSILON:
            break
    return h


def _beta_below(x: float, a: float, b: float) -> float:
    """The regularised incomplete beta function I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    if x < (a + 1) / (a + b + 2):
        return front * _beta_fraction(x, a, b) / a
    return 1 - front * _beta_fraction(1 - x, b, a) / b


def _beta_fraction(x: float, a: float, b: float) -> float:
    """I_x(a, b)'s continued fraction, by Lentz's method."""
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (_TINY if abs(d) < _TINY else d)
    h = d
    for m in range(1, _ITERATIONS):
        m2 = 2 * m
        for an in (m * (b - m) * x / ((qam + m2) * (a + m2)),
                   -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):  # fmt: skip
            d = 1 + an * d
            d = 1 / (_TINY if abs(d) < _TINY else d)
            c = 1 + an / c
            c = _TINY if abs(c) < _TINY else c
            h *= d * c
        if abs(d * c - 1) < _EPSILON:
            break
    return h


# ---- Student's t, χ² and F --------------------------------------------------------------------


def _t_below(t: float, df: float) -> float:
    if math.isinf(t):
        return 1.0 if t > 0 else 0.0
    square = t * t
    if square < df:  # near the middle: from t²/(df + t²), which keeps small t's digits
        half = _beta_below(square / (df + square), 0.5, df / 2) / 2
        return 0.5 + half if t > 0 else 0.5 - half
    tail = _beta_below(df / (df + square), df / 2, 0.5) / 2
    return 1 - tail if t > 0 else tail


def t_pdf(x: float, df: float) -> float:
    _check_positive(df)
    log = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    return math.exp(log - (df + 1) / 2 * math.log1p(x * x / df))


def t_cdf(lower: float, upper: float, df: float) -> float:
    _check_positive(df)
    return _t_below(upper, df) - _t_below(lower, df)


def _chi2_below(x: float, df: float) -> float:
    return _gamma_below(df / 2, x / 2) if x > 0 else 0.0


def chi2_pdf(x: float, df: float) -> float:
    _check_positive(df)
    if x <= 0:
        return 0.0
    k = df / 2
    return math.exp((k - 1) * math.log(x) - x / 2 - k * math.log(2) - math.lgamma(k))


def chi2_cdf(lower: float, upper: float, df: float) -> float:
    _check_positive(df)
    return _chi2_below(upper, df) - _chi2_below(lower, df)


def _f_below(x: float, n: float, d: float) -> float:
    if x <= 0:
        return 0.0
    if math.isinf(x):
        return 1.0
    return _beta_below(n * x / (n * x + d), n / 2, d / 2)


def f_pdf(x: float, n: float, d: float) -> float:
    _check_positive(n)
    _check_positive(d)
    if x <= 0:
        return 0.0
    log = (
        math.lgamma((n + d) / 2)
        - math.lgamma(n / 2)
        - math.lgamma(d / 2)
        + n / 2 * math.log(n / d)
        + (n / 2 - 1) * math.log(x)
        - (n + d) / 2 * math.log1p(n * x / d)
    )
    return math.exp(log)


def f_cdf(lower: float, upper: float, n: float, d: float) -> float:
    _check_positive(n)
    _check_positive(d)
    return _f_below(upper, n, d) - _f_below(lower, n, d)


# ---- the inverses -----------------------------------------------------------------------------


def _invert(below: Callable[[float], float], area: float, *, two_sided: bool) -> float:
    """x with P(X ≤ x) = area, for a rising distribution function, by bisection. A two-sided
    distribution here is symmetric about 0, so half its area is at 0 exactly (the bisection's
    distribution function is 0.5 for |x| below about 7ᴇ-17, which would give a tiny x)."""
    _check_probability(area)
    if two_sided and area == _HALF:
        return 0.0
    low, high = (-1.0, 1.0) if two_sided else (0.0, 1.0)
    for _ in range(_DOUBLINGS):
        if below(low) <= area <= below(high):
            break
        low, high = (low * 2 if two_sided else 0.0), high * 2
    for _ in range(_BISECTIONS):
        middle = (low + high) / 2
        if middle in (low, high):
            break
        if below(middle) < area:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def inv_t(area: float, df: float) -> float:
    _check_positive(df)
    return _invert(lambda x: _t_below(x, df), area, two_sided=True)


def inv_chi2(area: float, df: float) -> float:
    _check_positive(df)
    return _invert(lambda x: _chi2_below(x, df), area, two_sided=False)


def inv_f(area: float, n: float, d: float) -> float:
    _check_positive(n)
    _check_positive(d)
    return _invert(lambda x: _f_below(x, n, d), area, two_sided=False)
