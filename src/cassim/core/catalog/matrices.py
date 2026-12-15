"""Matrices and vectors: determinants, powers, row reduction, dot and cross products."""

from cassim.core import errors
from cassim.core.catalog.registry import Host, eager
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.valueops import (
    list_of,
    matrix_of,
    raw_of,
    raw_rows,
    vector_like,
    vector_parts,
)
from cassim.core.values import Expr, ListValue, MatrixValue, Raw, Value


def _square(value: Value) -> list[list[Raw]]:
    rows = raw_rows(value)
    if any(len(row) != len(rows) for row in rows):
        raise TIError(errors.DIMENSION_MISMATCH)
    return rows


def matrix_power(matrix: MatrixValue, exponent: Value) -> Value:
    """`m^n` for an integer `n`; a negative power is an inverse."""
    rows = _square(matrix)
    power = cas.integer_value(raw_of(exponent))
    if power is None:
        raise TIError(errors.DOMAIN)
    if power < 0 and cas.matrix_determinant(rows) == 0:
        raise TIError(errors.SINGULAR)
    return matrix_of(cas.matrix_power(rows, power))


@eager("eigVl", 1)
def eigenvalues(host: Host, args: list[Value]) -> Value:
    """Eigenvalues as a list of decimals, largest first."""
    return list_of(cas.eigenvalues(_square(args[0])))


@eager("eigVc", 1)
def eigenvectors(host: Host, args: list[Value]) -> Value:
    """Unit eigenvectors as the columns of a matrix, in the order of `eigVl`."""
    return matrix_of(cas.eigenvectors(_square(args[0])))


def _whole(value: Value) -> int:
    number = cas.integer_value(raw_of(value))
    if number is None:
        raise TIError(errors.DOMAIN)
    return number


@eager("subMat", 1, 5)
def sub_matrix(host: Host, args: list[Value]) -> Value:
    """`subMat(m[, startRow, startCol, endRow, endCol])`, with every index counted from 1."""
    rows = raw_rows(args[0])
    given = [_whole(arg) for arg in args[1:]]
    defaults = (1, 1, len(rows), len(rows[0]))
    first_row, first_column, last_row, last_column = [*given, *defaults[len(given) :]]
    if not (
        1 <= first_row <= last_row <= len(rows) and 1 <= first_column <= last_column <= len(rows[0])
    ):
        raise TIError(errors.DOMAIN)
    block = rows[first_row - 1 : last_row]
    return matrix_of([row[first_column - 1 : last_column] for row in block])


@eager("det", 1)
def det(host: Host, args: list[Value]) -> Value:
    return Expr(cas.matrix_determinant(_square(args[0])))


@eager("identity", 1)
def identity(host: Host, args: list[Value]) -> Value:
    size = cas.integer_value(raw_of(args[0]))
    if size is None or size < 1:
        raise TIError(errors.DOMAIN)
    return matrix_of(cas.matrix_identity(size))


@eager("rref", 1)
def rref(host: Host, args: list[Value]) -> Value:
    return matrix_of(cas.matrix_rref(raw_rows(args[0])))


@eager("simult", 2)
def simult(host: Host, args: list[Value]) -> Value:
    coefficients, constants = _square(args[0]), raw_rows(args[1])
    if len(constants) != len(coefficients):
        raise TIError(errors.DIMENSION_MISMATCH)
    if cas.matrix_determinant(coefficients) == 0:
        raise TIError(errors.SINGULAR)
    return matrix_of(cas.matrix_solve(coefficients, constants))


@eager("augment", 2)
def augment(host: Host, args: list[Value]) -> Value:
    left, right = raw_rows(args[0]), raw_rows(args[1])
    if len(left) != len(right):
        raise TIError(errors.DIMENSION_MISMATCH)
    return matrix_of([a + b for a, b in zip(left, right, strict=True)])


def _same_length(left: Value, right: Value) -> tuple[list[Raw], list[Raw]]:
    a, b = vector_parts(left), vector_parts(right)
    if len(a) != len(b):
        raise TIError(errors.DIMENSION_MISMATCH)
    return a, b


@eager("dotP", 2)
def dot_product(host: Host, args: list[Value]) -> Value:
    return Expr(cas.dot_product(*_same_length(args[0], args[1])))


@eager("crossP", 2)
def cross_product(host: Host, args: list[Value]) -> Value:
    left, right = _same_length(args[0], args[1])
    if len(left) not in (2, 3):
        raise TIError(errors.DIMENSION_MISMATCH)
    pad = [cas.integer(0)] * (3 - len(left))
    return vector_like(args[0], cas.cross_product(left + pad, right + pad))


@eager("norm", 1)
def norm(host: Host, args: list[Value]) -> Value:
    value = args[0]
    if isinstance(value, MatrixValue) and len(value.rows) > 1 and len(value.rows[0]) > 1:
        parts = [cell for row in raw_rows(value) for cell in row]
    else:
        parts = vector_parts(value)
    return Expr(cas.vector_norm(parts))


@eager("unitV", 1)
def unit_vector(host: Host, args: list[Value]) -> Value:
    parts = vector_parts(args[0])
    length = cas.vector_norm(parts)
    if length == 0:
        raise TIError(errors.DOMAIN)
    return vector_like(args[0], [part / length for part in parts])


# ---- Create, Norms, Dimensions, Row operations and Advanced (Menu ▸ Matrix & vector) ----------


@eager("newMat", 2)
def new_matrix(host: Host, args: list[Value]) -> Value:
    """A matrix of zeros."""
    height, width = _whole(args[0]), _whole(args[1])
    if height < 1 or width < 1:
        raise TIError(errors.DOMAIN)
    return matrix_of([[cas.integer(0)] * width for _ in range(height)])


@eager("diag", 1)
def diagonal(host: Host, args: list[Value]) -> Value:
    """A list, or a row or column matrix, on a matrix's diagonal; a square matrix's diagonal
    as a row matrix."""
    value = args[0]
    if isinstance(value, MatrixValue) and len(value.rows) > 1 and len(value.rows[0]) > 1:
        rows = _square(value)
        return matrix_of([[rows[n][n] for n in range(len(rows))]])
    items = list_of_items(value)
    zero = cas.integer(0)
    return matrix_of([[item if r == c else zero for c in range(len(items))]
                      for r, item in enumerate(items)])  # fmt: skip


def list_of_items(value: Value) -> list[Raw]:
    if isinstance(value, MatrixValue):
        return [cell for row in raw_rows(value) for cell in row]
    return (
        list(vector_parts(value))
        if not isinstance(value, ListValue)
        else [raw_of(item) for item in value.items]
    )


@eager("colAugment", 2)
def column_augment(host: Host, args: list[Value]) -> Value:
    """Matrix2's rows under Matrix1's."""
    top, bottom = raw_rows(args[0]), raw_rows(args[1])
    if len(top[0]) != len(bottom[0]):
        raise TIError(errors.DIMENSION_MISMATCH)
    return matrix_of(top + bottom)


@eager("ref", 1, 2)
def ref(host: Host, args: list[Value]) -> Value:
    """Row echelon form; dividing by a pivot with a variable in it gives the domain warning
    (emulator run 12, AN7)."""
    tolerance = raw_of(args[1]) if len(args) > 1 else None
    rows = cas.matrix_ref(raw_rows(args[0]), tolerance, lambda: host.warn(errors.DOMAIN_WIDER))
    return matrix_of(rows)


def _norm(rows: list[list[Raw]]) -> Raw:
    return cas.largest([cas.add_all([cas.magnitude(cell) for cell in row]) for row in rows])


@eager("rowNorm", 1)
def row_norm(host: Host, args: list[Value]) -> Value:
    """The largest sum of a row's entries' sizes."""
    return Expr(_norm(raw_rows(args[0])))


@eager("colNorm", 1)
def column_norm(host: Host, args: list[Value]) -> Value:
    rows = raw_rows(args[0])
    return Expr(_norm([list(column) for column in zip(*rows, strict=True)]))


@eager("rowDim", 1)
def row_dimension(host: Host, args: list[Value]) -> Value:
    return Expr(cas.integer(len(raw_rows(args[0]))))


@eager("colDim", 1)
def column_dimension(host: Host, args: list[Value]) -> Value:
    return Expr(cas.integer(len(raw_rows(args[0])[0])))


def _row(rows: list[list[Raw]], value: Value) -> int:
    index = _whole(value)
    if not 1 <= index <= len(rows):
        raise TIError(errors.DOMAIN)
    return index - 1


@eager("rowSwap", 3)
def row_swap(host: Host, args: list[Value]) -> Value:
    rows = raw_rows(args[0])
    first, second = _row(rows, args[1]), _row(rows, args[2])
    rows[first], rows[second] = rows[second], rows[first]
    return matrix_of(rows)


@eager("rowAdd", 3)
def row_add(host: Host, args: list[Value]) -> Value:
    """Row rIndex2 replaced by the sum of rows rIndex1 and rIndex2."""
    rows = raw_rows(args[0])
    first, second = _row(rows, args[1]), _row(rows, args[2])
    rows[second] = [a + b for a, b in zip(rows[first], rows[second], strict=True)]
    return matrix_of(rows)


@eager("mRow", 3)
def multiply_row(host: Host, args: list[Value]) -> Value:
    factor, rows = raw_of(args[0]), raw_rows(args[1])
    index = _row(rows, args[2])
    rows[index] = [cas.expand(factor * cell) for cell in rows[index]]
    return matrix_of(rows)


@eager("mRowAdd", 4)
def multiply_row_add(host: Host, args: list[Value]) -> Value:
    """Row Index2 replaced by Expr × row Index1 + row Index2."""
    factor, rows = raw_of(args[0]), raw_rows(args[1])
    first, second = _row(rows, args[2]), _row(rows, args[3])
    rows[second] = [cas.expand(factor * a + b) for a, b in zip(rows[first], rows[second],
                                                                 strict=True)]  # fmt: skip
    return matrix_of(rows)


@eager("trace", 1)
def trace(host: Host, args: list[Value]) -> Value:
    rows = _square(args[0])
    return Expr(cas.add_all([rows[n][n] for n in range(len(rows))]))
