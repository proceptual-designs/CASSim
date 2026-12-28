"""A function of a square matrix, in decimals: with A = X·diag(λ)·X⁻¹, f(A) is X·diag(f(λ))·X⁻¹
(the method the TI-Nspire's Reference Guide describes for `cos`)."""

from collections.abc import Callable, Sequence

import mpmath as mp

type Number = complex | float

_DIGITS = 30  # worked to, so that the 14 digits kept are right
_DEPENDENT = mp.mpf(10) ** -12  # eigenvectors closer than this to dependent: none are missing
_ROUNDING = mp.mpf(10) ** -16


class NotDiagonalizable(ValueError):
    """The matrix has too few independent eigenvectors."""


def apply(
    rows: Sequence[Sequence[Number]], function: Callable[[mp.mpc], mp.mpc]
) -> list[list[complex]]:
    """`function` of a square matrix of numbers. A ValueError where it has no value at an
    eigenvalue (`ln` of a singular matrix)."""
    size = len(rows)
    with mp.workdps(_DIGITS):
        matrix = mp.matrix([[mp.mpmathify(entry) for entry in row] for row in rows])
        if all(matrix[r, c] == 0 for r in range(size) for c in range(size) if r != c):
            values, vectors = [matrix[n, n] for n in range(size)], mp.eye(size)
        else:
            values, vectors = mp.eig(matrix)
            if abs(mp.det(vectors)) < _DEPENDENT:
                raise NotDiagonalizable
        try:
            images = [mp.mpc(function(mp.mpc(value))) for value in values]
        except ZeroDivisionError as error:
            raise ValueError(str(error)) from None
        if not all(mp.isfinite(image) for image in images):
            raise ValueError(images)
        result = vectors * mp.diag(images) * mp.inverse(vectors)
        largest = max(abs(entry) for entry in result) or mp.mpf(1)
        return [[_tidy(result[r, c], largest) for c in range(size)] for r in range(size)]


def _tidy(entry: mp.mpc, largest: mp.mpf) -> complex:
    """The entry without the tiny parts that rounding left."""
    parts = (mp.re(entry), mp.im(entry))
    real, imaginary = (part if abs(part) > largest * _ROUNDING else mp.mpf(0) for part in parts)
    return complex(float(real), float(imaginary))


# The functions the guide defines for a square matrix, on an angle in radians
FUNCTIONS: dict[str, Callable[[mp.mpc], mp.mpc]] = {
    "sin": mp.sin,
    "cos": mp.cos,
    "tan": mp.tan,
    "arcsin": mp.asin,
    "arccos": mp.acos,
    "arctan": mp.atan,
    "sinh": mp.sinh,
    "cosh": mp.cosh,
    "tanh": mp.tanh,
    "arcsinh": mp.asinh,
    "arccosh": mp.acosh,
    "arctanh": mp.atanh,
    "ln": mp.log,
    "√": mp.sqrt,
    "sqrt": mp.sqrt,
    "exp": mp.exp,
}


def logarithm(rows: Sequence[Sequence[Number]], base: Number) -> list[list[complex]]:
    return apply(rows, lambda value: mp.log(value) / mp.log(base))


def exponential(rows: Sequence[Sequence[Number]], base: Number) -> list[list[complex]]:
    """`base^matrix`."""
    if base == 0:
        raise ValueError(base)
    return apply(rows, lambda value: mp.exp(value * mp.log(base)))
