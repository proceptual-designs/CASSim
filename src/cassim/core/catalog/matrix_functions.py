"""Functions of a square matrix: `sin(m)`, `ln(m)`, `log(m,2)`, `ⅇ^m`, `2^m` (FR-CAT-002). They are
not the function of each element, and the answers are always decimals."""

from collections.abc import Callable

from cassim.core import angles, errors
from cassim.core.catalog.registry import Host
from cassim.core.compat import matrix_functions as functions
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.valueops import matrix_of, raw_of, raw_rows
from cassim.core.values import MatrixValue, Raw, Value

NAMES = frozenset(functions.FUNCTIONS)
_ANGLE_IN = frozenset({"sin", "cos", "tan"})
_ANGLE_OUT = frozenset({"arcsin", "arccos", "arctan"})


def _number(raw: Raw) -> complex:
    number = cas.number_value(raw)
    if number is None:  # a letter without a value
        raise TIError(errors.DATA_TYPE)
    return number


def _numbers(matrix: Value) -> list[list[complex]]:
    rows = [[_number(entry) for entry in row] for row in raw_rows(matrix)]
    if len(rows) != len(rows[0]):
        raise TIError(errors.DIMENSION_MISMATCH)
    return rows


def _matrix(find: Callable[[], list[list[complex]]]) -> MatrixValue:
    try:
        rows = find()
    except functions.NotDiagonalizable:
        raise TIError(errors.NOT_DIAGONALIZABLE) from None
    except ValueError:
        raise TIError(errors.DOMAIN) from None
    return matrix_of([[cas.from_complex(entry) for entry in row] for row in rows])


def _note_non_real(host: Host, given: list[list[complex]], found: MatrixValue) -> None:
    if host.settings.domain == "real" and not any(entry.imag for row in given for entry in row):
        shown = (raw for row in raw_rows(found) for raw in row)
        if any(cas.is_non_real_number(raw) for raw in shown):
            raise TIError(errors.NON_REAL)


def of_matrix(host: Host, name: str, matrix: MatrixValue) -> MatrixValue:
    """`name(matrix)`, in the document's angle unit."""
    rows = _numbers(matrix)
    unit = host.settings.angle
    one = cas.integer(1)
    if name in _ANGLE_IN:
        factor = _number(angles.to_radians(one, unit))
        rows = [[entry * factor for entry in row] for row in rows]
    found = _matrix(lambda: functions.apply(rows, functions.FUNCTIONS[name]))
    if name in _ANGLE_OUT:
        scale = cas.approximate(angles.from_radians(one, unit))
        found = matrix_of([[entry * scale for entry in row] for row in raw_rows(found)])
    _note_non_real(host, rows, found)
    return found


def logarithm(host: Host, matrix: MatrixValue, base: Value | None) -> MatrixValue:
    """`log(matrix)` and `log(matrix,b)`."""
    rows = _numbers(matrix)
    number = _number(raw_of(base)) if base is not None else 10
    if number in (0, 1):
        raise TIError(errors.DOMAIN)
    found = _matrix(lambda: functions.logarithm(rows, number))
    _note_non_real(host, rows, found)
    return found


def exponential(base: Value, matrix: Value) -> MatrixValue:
    """`b^matrix`, such as `ⅇ^m`, `10^m` and `2^m`."""
    number = _number(raw_of(base))
    rows = _numbers(matrix)
    return _matrix(lambda: functions.exponential(rows, number))
