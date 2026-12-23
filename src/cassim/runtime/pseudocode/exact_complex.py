"""Complex numbers with exact parts (FR-PSE-011): `(1+2ⅈ)(3-ⅈ)` is `5+5ⅈ`, not `5.+5.ⅈ`.

A complex value is a `Gaussian` while both its parts are whole numbers or fractions, and Python's
own `complex` (two floats) once either part is a decimal. Neither is kept with an imaginary part
of zero: `made` and `collapsed` give the real number instead.
"""

import math
from dataclasses import dataclass
from fractions import Fraction

type Rational = int | Fraction


def _tidy(x: Rational) -> Rational:
    return int(x.numerator) if x.denominator == 1 else x


def made(re: Rational, im: Rational) -> Rational | Gaussian:
    """re + im·ⅈ: a plain real number when `im` is zero."""
    return Gaussian(_tidy(re), _tidy(im)) if im else _tidy(re)


def collapsed(z: complex) -> float | complex:
    """A decimal complex number, or its real part when the imaginary part is zero."""
    return z.real if z.imag == 0 else z


def _parts(x: object) -> tuple[Rational, Rational] | None:
    if isinstance(x, Gaussian):
        return x.re, x.im
    if isinstance(x, int | Fraction):
        return x, 0
    return None


@dataclass(frozen=True, slots=True, eq=False)
class Gaussian:
    """re + im·ⅈ with exact parts and `im` not zero: make one with `made`."""

    re: Rational
    im: Rational

    def __complex__(self) -> complex:
        return complex(float(self.re), float(self.im))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Gaussian):
            return self.re == other.re and self.im == other.im
        if isinstance(other, complex):
            return self.re == other.real and self.im == other.imag
        return False  # a real number: `im` is not zero

    def __hash__(self) -> int:
        return hash((self.re, self.im))

    def __neg__(self) -> Gaussian:
        return Gaussian(-self.re, -self.im)

    def conjugate(self) -> Gaussian:
        return Gaussian(self.re, -self.im)

    def modulus_squared(self) -> Rational:
        return self.re * self.re + self.im * self.im


type Exact = Rational | Gaussian


def is_exact(x: object) -> bool:
    return isinstance(x, int | Fraction | Gaussian)


def add(x: Exact, y: Exact) -> Exact:
    (a, b), (c, d) = _both(x, y)
    return made(a + c, b + d)


def sub(x: Exact, y: Exact) -> Exact:
    (a, b), (c, d) = _both(x, y)
    return made(a - c, b - d)


def mul(x: Exact, y: Exact) -> Exact:
    (a, b), (c, d) = _both(x, y)
    return made(a * c - b * d, a * d + b * c)


def div(x: Exact, y: Exact) -> Exact:
    """x ÷ y, exactly; `y` is not zero."""
    (a, b), (c, d) = _both(x, y)
    size = Fraction(c * c + d * d)
    return made((a * c + b * d) / size, (b * c - a * d) / size)


def power(x: Exact, n: int) -> Exact:
    """x to a whole-number power, by repeated squaring; `x` is not zero when `n` is negative."""
    if n < 0:
        return div(1, power(x, -n))
    result: Exact = 1
    while n:
        if n & 1:
            result = mul(result, x)
        n >>= 1
        if n:
            x = mul(x, x)
    return result


def _both(x: Exact, y: Exact) -> tuple[tuple[Rational, Rational], tuple[Rational, Rational]]:
    left, right = _parts(x), _parts(y)
    assert left is not None
    assert right is not None
    return left, right


def root(x: Rational) -> Rational | None:
    """The exact square root of a number that is not negative, or None when it has none."""
    f = Fraction(x)
    n, d = math.isqrt(f.numerator), math.isqrt(f.denominator)
    if n * n == f.numerator and d * d == f.denominator:
        return _tidy(Fraction(n, d))
    return None


def complex_root(z: Gaussian) -> Gaussian | None:
    """The exact principal square root of `z`, as √(3+4ⅈ) = 2+ⅈ, or None when it has none."""
    size = root(z.modulus_squared())
    if size is None:
        return None
    re, im = root(Fraction(size + z.re) / 2), root(Fraction(size - z.re) / 2)
    if re is None or im is None:
        return None
    return Gaussian(re, im if z.im > 0 else -im)
