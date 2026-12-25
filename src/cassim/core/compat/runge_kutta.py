"""The Runge-Kutta 2(3) method of Bogacki and Shampine (1989), for `rk23`.

The steps are the method's own, longer where the curve is smooth, and the values asked for are
read off the cubic between steps. The rule for the step length was fitted to the Teacher
Software's results (Catalog run 9, part C3: `rk23` and `interpolate`), which it gives to every
digit shown: the first step is the one asked for, the error allowed is the tolerance times
max(1, |y|), and the next step is 0.8·(allowed/error)^(1/3) times the last, at most twice it.
"""

from collections.abc import Callable

type Slope = Callable[[float, list[float]], list[float]]

_SAFETY = 0.8
_MOST_GROWTH = 2.0
_LEAST_SHRINK = 0.1
_MOST_STEPS = 20_000


def _moved(values: list[float], *parts: tuple[float, list[float]]) -> list[float]:
    return [
        value + sum(scale * slopes[n] for scale, slopes in parts) for n, value in enumerate(values)
    ]


def _between(
    s: float, h: float, start: tuple[list[float], list[float]], end: tuple[list[float], list[float]]
) -> list[float]:
    """The cubic with the values and slopes at both ends of a step, a fraction s along it."""
    (y0, k0), (y1, k1) = start, end
    return [
        (1 - s) ** 2 * ((1 + 2 * s) * a + s * h * da) + s**2 * ((3 - 2 * s) * b - (1 - s) * h * db)
        for a, da, b, db in zip(y0, k0, y1, k1, strict=True)
    ]


def table(
    slope: Slope, span: tuple[float, float], initial: list[float], step: float, tolerance: float
) -> list[list[float]]:
    """The times from span[0] to span[1] a step apart, then each unknown's values there. A
    ValueError when the method gets nowhere (the solution runs off to infinity)."""
    start, end = span
    count = int((end - start) / step + 1e-9)
    times = [start + n * step for n in range(count + 1)]
    found = [list(initial)]
    t, y, h = start, list(initial), step
    k1 = slope(t, y)
    for _ in range(_MOST_STEPS):
        if len(found) > count:
            break
        k2 = slope(t + h / 2, _moved(y, (h / 2, k1)))
        k3 = slope(t + 3 * h / 4, _moved(y, (3 * h / 4, k2)))
        ahead = _moved(y, (2 * h / 9, k1), (h / 3, k2), (4 * h / 9, k3))
        k4 = slope(t + h, ahead)
        # how far the error of each unknown is over what is allowed for it
        excess = max(
            abs(h * (-5 * a / 72 + b / 12 + c / 9 - d / 8)) / (tolerance * max(1.0, abs(value)))
            for a, b, c, d, value in zip(k1, k2, k3, k4, y, strict=True)
        )
        growth = _SAFETY * excess ** (-1 / 3) if excess else _MOST_GROWTH
        if excess <= 1:
            while len(found) <= count and abs(times[len(found)] - t) <= abs(h) * (1 + 1e-12):
                s = (times[len(found)] - t) / h
                found.append(_between(s, h, (y, k1), (ahead, k4)))
            t, y, k1 = t + h, ahead, k4
        h *= max(_LEAST_SHRINK, min(_MOST_GROWTH, growth))
        if t + h == t:
            raise ValueError(t)
    if len(found) <= count:
        raise ValueError(t)
    return [times, *(list(column) for column in zip(*found, strict=True))]
