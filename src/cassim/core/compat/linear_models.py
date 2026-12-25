"""Analysis of variance and regression on several variables. The sums are worked out exactly in
fractions, so equal groups give exactly 0; only roots and distributions are decimals."""

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from cassim.core.compat import distributions
from cassim.core.compat.statistics import solve_linear

type Column = Sequence[Fraction]

_ZERO = Fraction(0)


def _mean(values: Column) -> Fraction:
    return sum(values, _ZERO) / len(values)


def _spread(values: Column) -> Fraction:
    """The sum of the squares of the distances from the mean."""
    mean = _mean(values)
    return sum(((value - mean) ** 2 for value in values), _ZERO)


@dataclass(frozen=True, slots=True)
class Source:
    """One source of variation: its degrees of freedom and sum of squares."""

    degrees: int
    squares: Fraction

    @property
    def mean_square(self) -> Fraction:
        return self.squares / self.degrees

    def against(self, error: Source) -> tuple[float, float]:
        """The F statistic and its p-value."""
        statistic = float(self.mean_square / error.mean_square)
        return statistic, distributions.f_cdf(statistic, math.inf, self.degrees, error.degrees)


def _usable(error: Source) -> Source:
    if error.degrees < 1 or error.squares == 0:
        raise ValueError(error)
    return error


@dataclass(frozen=True, slots=True)
class OneWay:
    groups: Source
    error: Source
    means: list[Fraction]
    margins: list[float]  # of the 95% interval about each mean


def one_way(groups: Sequence[Column], level: float = 0.95) -> OneWay:
    """Whether several groups have one mean."""
    everything = list(itertools.chain.from_iterable(groups))
    inside = sum((_spread(group) for group in groups), _ZERO)
    error = _usable(Source(len(everything) - len(groups), inside))
    critical = distributions.inv_t((1 + level) / 2, error.degrees)
    deviation = math.sqrt(error.mean_square)
    return OneWay(
        Source(len(groups) - 1, _spread(everything) - inside),
        error,
        [_mean(group) for group in groups],
        [critical * deviation / math.sqrt(len(group)) for group in groups],
    )


@dataclass(frozen=True, slots=True)
class TwoWay:
    columns: Source
    rows: Source
    error: Source
    interaction: Source | None = None


def two_way(columns: Sequence[Column], levels: int) -> TwoWay:
    """A table whose columns are the lists. With `levels` 0 each place down the lists is a block
    with one value from each list; else the lists are in that many equal parts, the levels of
    the row factor."""
    length = len(columns[0])
    size = length // levels if levels else 1  # how many values are in each cell
    cells = [[column[at : at + size] for at in range(0, length, size)] for column in columns]
    everything = [value for column in columns for value in column]
    middle = _mean(everything)

    def between(groups: Sequence[Column]) -> Fraction:
        return sum((len(group) * (_mean(group) - middle) ** 2 for group in groups), _ZERO)

    down = [list(itertools.chain.from_iterable(row)) for row in zip(*cells, strict=True)]
    column_factor = Source(len(columns) - 1, between(columns))
    row_factor = Source(len(down) - 1, between(down))
    both = column_factor.squares + row_factor.squares
    whole = _spread(everything)
    freedom = column_factor.degrees * row_factor.degrees
    if not levels:
        return TwoWay(column_factor, row_factor, _usable(Source(freedom, whole - both)))
    inside = sum((_spread(cell) for column in cells for cell in column), _ZERO)
    error = _usable(Source(len(everything) - len(columns) * len(down), inside))
    return TwoWay(column_factor, row_factor, error, Source(freedom, whole - both - inside))


@dataclass(frozen=True, slots=True)
class Multiple:
    """y = b0 + b1·x1 + … by least squares."""

    coefficients: list[Fraction]
    fitted: list[Fraction]
    residuals: list[Fraction]
    regression: Source
    error: Source
    inverse: list[list[Fraction]]  # of the normal equations' matrix
    rows: list[list[Fraction]]  # 1, x1, x2, … for each observation

    @property
    def r_squared(self) -> Fraction:
        whole = self.regression.squares + self.error.squares
        return self.regression.squares / whole

    def leverage(self, row: Column) -> Fraction:
        """How far a point is from the middle of the data: xᵀ(XᵀX)⁻¹x."""
        return sum(
            (a * entry * b for a, line in zip(row, self.inverse, strict=True)
             for entry, b in zip(line, row, strict=True)),
            _ZERO,
        )  # fmt: skip

    def predicted(self, row: Column) -> Fraction:
        return sum((b * x for b, x in zip(self.coefficients, row, strict=True)), _ZERO)


def multiple_regression(ys: Column, xs: Sequence[Column]) -> Multiple:
    """A ValueError when the lists do not fix the coefficients (too few values, or one list a
    combination of the others)."""
    rows = [[Fraction(1), *values] for values in zip(*xs, strict=True)]
    size = len(xs) + 1
    if len(rows) < size:
        raise ValueError(len(rows))
    normal = [
        [sum((row[a] * row[b] for row in rows), _ZERO) for b in range(size)] for a in range(size)
    ]
    units = [[Fraction(int(a == b)) for b in range(size)] for a in range(size)]
    inverse = [solve_linear(normal, unit) for unit in units]
    products = [sum((row[a] * y for row, y in zip(rows, ys, strict=True)), _ZERO)
                for a in range(size)]  # fmt: skip
    coefficients = solve_linear(normal, products)
    fitted = [sum((b * x for b, x in zip(coefficients, row, strict=True)), _ZERO) for row in rows]
    residuals = [y - each for y, each in zip(ys, fitted, strict=True)]
    left = sum((r * r for r in residuals), _ZERO)
    return Multiple(
        coefficients,
        fitted,
        residuals,
        Source(len(xs), _spread(ys) - left),
        Source(len(rows) - size, left),
        inverse,
        rows,
    )
