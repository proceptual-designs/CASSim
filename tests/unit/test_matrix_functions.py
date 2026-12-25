"""Functions of a square matrix (FR-CAT-002): the matrix sine, not the sine of each element.
Compared with SciPy, which CASSim does not ship; not yet seen on the emulator (row BL2)."""

import numpy as np
import pytest
import scipy.linalg

from cassim.core.compat import sympy_adapter as cas
from cassim.core.session import Session
from cassim.core.settings import Angle, Domain, Settings
from cassim.core.values import Expr, MatrixValue
from cassim.devices.classpad.dialect import CLASSPAD

A = [[1, 5, 3], [4, 2, 1], [6, -2, 1]]
B = [[4, 1, 0], [1, 3, 1], [0, 1, 5]]  # positive definite: its logarithm is real
SMALL = [[0.2, 0.1, 0], [0.1, 0.3, 0.1], [0, 0.1, 0.4]]
RECTANGULAR = Settings(domain=Domain.RECTANGULAR)


def typed(rows):
    return "[" + ";".join(",".join(map(str, row)) for row in rows) + "]"


def matrix(entry, settings=None):
    result = Session(settings).eval(entry)
    assert result.error is None, result.error
    assert isinstance(result.value, MatrixValue)
    found = []
    for row in result.value.rows:
        numbers = [cas.number_value(cell.raw) for cell in row if isinstance(cell, Expr)]
        found.append(numbers)
    return np.array(found, dtype=complex)


def by_eigenvalues(function, rows):
    values, vectors = np.linalg.eig(np.array(rows, dtype=complex))
    return vectors @ np.diag(function(values)) @ np.linalg.inv(vectors)


@pytest.mark.parametrize(
    ("name", "function"),
    [
        ("sin", scipy.linalg.sinm),
        ("cos", scipy.linalg.cosm),
        ("tan", scipy.linalg.tanm),
        ("sinh", scipy.linalg.sinhm),
        ("cosh", scipy.linalg.coshm),
        ("tanh", scipy.linalg.tanhm),
        ("exp", scipy.linalg.expm),
    ],
)
def test_each_function_agrees_with_scipy(name, function):
    assert matrix(f"{name}({typed(A)})") == pytest.approx(function(np.array(A)), rel=1e-9)


@pytest.mark.parametrize(
    ("name", "function"),
    [
        ("arcsin", np.arcsin),
        ("arccos", np.arccos),
        ("arctan", np.arctan),
        ("arcsinh", np.arcsinh),
        ("arctanh", np.arctanh),
    ],
)
def test_the_inverse_functions(name, function):
    assert matrix(f"{name}({typed(SMALL)})") == pytest.approx(by_eigenvalues(function, SMALL))


def test_powers_and_logarithms():
    log = scipy.linalg.logm(np.array(B))
    assert matrix(f"ln({typed(B)})") == pytest.approx(log)
    assert matrix(f"log({typed(B)})") == pytest.approx(log / np.log(10))
    assert matrix(f"log({typed(B)},2)") == pytest.approx(log / np.log(2))
    power = scipy.linalg.expm
    assert matrix(f"@e^({typed(A)})") == pytest.approx(power(np.array(A)), rel=1e-9)
    assert matrix(f"2^{typed(A)}") == pytest.approx(power(np.array(A) * np.log(2)), rel=1e-9)
    assert matrix(f"10^{typed(SMALL)}") == pytest.approx(power(np.array(SMALL) * np.log(10)))


def test_angles_follow_the_document():
    degree = Settings(angle=Angle.DEGREE)
    assert matrix("sin([30,0;0,90])", degree) == pytest.approx(np.diag([0.5, 1]))
    assert matrix("arcsin([1/2,0;0,1])", degree) == pytest.approx(np.diag([30, 90]))


def test_answers_are_decimals_and_the_dot_power_is_each_element():
    assert Session().eval("cos([0,0;0,0])").text == "[1.,0;0,1.]"
    assert Session().eval("2.^[1,2;3,4]").text == "[2,4;8,16]"
    assert Session().eval("√([4,1;1,9])").text == "[2,1;1,3]"  # not one of the matrix functions


def test_a_non_real_answer_needs_a_complex_format():
    assert Session().eval("ln([1,2;3,4])").error == "Non-real result"
    found = matrix("ln([1,2;3,4])", RECTANGULAR)
    assert found == pytest.approx(scipy.linalg.logm(np.array([[1, 2], [3, 4]])))


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("sin([1,1;0,1])", "Matrix not diagonalizable"),
        ("ln([1,2;2,4])", "Domain error"),  # an eigenvalue is 0
        ("sin([1,2,3])", "Dimension mismatch"),
        ("sin([a,1;1,2])", "Data type"),
        ("0^[1,2;3,4]", "Domain error"),
        ("log([1,2;3,4],1)", "Domain error"),
    ],
)
def test_matrices_that_will_not_do(entry, message):
    assert Session().eval(entry).error == message


def test_the_classpads_rule_is_unchanged():
    assert Session(dialect=CLASSPAD).eval("sin([[0,0][0,0]])").text == "[[0,0][0,0]]"
