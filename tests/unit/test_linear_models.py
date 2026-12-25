"""ANOVA and regression on several variables (FR-STAT-004, FR-CAT-002). The one-way figures and
MultReg are the Teacher Software's (check 5, C3: corpus c5.stats); the rest are compared with SciPy
and with NumPy's own least squares, which CASSim does not use."""

import math

import numpy as np
import pytest
from scipy import stats as scipy_stats

from cassim.core.compat import sympy_adapter as cas
from cassim.core.session import Session
from cassim.core.values import Expr, ListValue

YS = [2, 4.1, 6, 8.3, 9.9, 12]
X1 = [1, 2, 3, 4, 5, 6]
X2 = [1, 0, 2, 1, 3, 0]


def text(values):
    return "{" + ",".join(map(str, values)) + "}"


DATA = f"{text(YS)},{text(X1)},{text(X2)}"


def after(command):
    session = Session()
    result = session.eval(command)
    assert result.error is None, result.error
    return session


def decimal(value):
    found = cas.real_float(value.raw)
    assert found is not None
    return found


def number(session, name):
    value = session.eval(f"approx(stat.{name})").value
    assert isinstance(value, Expr), name
    return decimal(value)


def numbers(session, name):
    value = session.eval(f"approx(stat.{name})").value
    assert isinstance(value, ListValue), name
    return [decimal(item) for item in value.items if isinstance(item, Expr)]


def error(command):
    return Session().eval(command).error


def least_squares():
    x = np.column_stack([np.ones(6), X1, X2])
    y = np.array(YS)
    b = np.linalg.solve(x.T @ x, x.T @ y)
    residuals = y - x @ b
    s2 = residuals @ residuals / 3
    return x, y, b, residuals, s2, np.linalg.inv(x.T @ x)


def test_one_way_agrees_with_scipy():
    groups = [[23, 25, 21, 22], [30, 28, 31], [20, 24, 19, 22, 25]]
    session = after("ANOVA " + ",".join(map(text, groups)))
    wanted = scipy_stats.f_oneway(*groups)
    assert number(session, "F") == pytest.approx(wanted.statistic)
    assert number(session, "PVal") == pytest.approx(wanted.pvalue)
    margin = scipy_stats.t.ppf(0.975, 9) * number(session, "sp") / math.sqrt(3)
    means = numbers(session, "xbarlist")
    assert means == pytest.approx([22.75, 89 / 3, 22])
    assert numbers(session, "CLowerList")[1] == pytest.approx(means[1] - margin)
    assert numbers(session, "CUpperList")[1] == pytest.approx(means[1] + margin)


def test_two_way_blocks():
    """The error is what the columns and the blocks leave."""
    table = np.array([[1, 2, 5], [2, 4, 6], [3, 6, 8], [5, 7, 8]], dtype=float)
    session = after("ANOVA2way {1,2,3,5},{2,4,6,7},{5,6,8,8}")
    middle = table.mean()
    columns = 4 * ((table.mean(axis=0) - middle) ** 2).sum()
    blocks = 3 * ((table.mean(axis=1) - middle) ** 2).sum()
    left = ((table - middle) ** 2).sum() - columns - blocks
    assert number(session, "SS") == pytest.approx(columns)
    assert number(session, "SSBlock") == pytest.approx(blocks)
    assert number(session, "SSError") == pytest.approx(left)
    assert number(session, "F") == pytest.approx(columns / 2 / (left / 6))
    assert number(session, "PValBlock") == pytest.approx(
        scipy_stats.f.sf(blocks / 3 / (left / 6), 3, 6)
    )


def test_two_factors():
    session = after("ANOVA2way {1,2,3,5},{2,4,6,7},{5,6,8,8},2")
    cells = np.array([[[1, 2], [3, 5]], [[2, 4], [6, 7]], [[5, 6], [8, 8]]], dtype=float)
    middle = cells.mean()
    columns = 4 * ((cells.mean(axis=(1, 2)) - middle) ** 2).sum()
    rows = 6 * ((cells.mean(axis=(0, 2)) - middle) ** 2).sum()
    inside = ((cells - cells.mean(axis=2, keepdims=True)) ** 2).sum()
    both = ((cells - middle) ** 2).sum() - inside - columns - rows
    for name, squares, degrees in (("Col", columns, 2), ("Row", rows, 1), ("Interact", both, 2)):
        assert number(session, f"SS{name}") == pytest.approx(squares)
        assert number(session, f"df{name}") == degrees
        f = squares / degrees / (inside / 6)
        assert number(session, f"F{name}") == pytest.approx(f)
        assert number(session, f"PVal{name}") == pytest.approx(scipy_stats.f.sf(f, degrees, 6))
    assert number(session, "s") == pytest.approx(math.sqrt(inside / 6))


def test_multiple_regression():
    session = after(f"MultReg {DATA}")
    x, y, b, residuals, _, _ = least_squares()
    assert [number(session, f"b{n}") for n in range(3)] == pytest.approx(list(b))
    assert numbers(session, "Resid") == pytest.approx(list(residuals))
    assert numbers(session, "ŷList") == pytest.approx(list(x @ b))
    whole = ((y - y.mean()) ** 2).sum()
    assert number(session, "R²") == pytest.approx(1 - residuals @ residuals / whole)
    # the equation can be used as a function
    at = session.eval("approx(stat.RegEqn(4,2))").value
    assert isinstance(at, Expr)
    assert decimal(at) == pytest.approx(b @ [1, 4, 2])


def test_multiple_regression_tests():
    session = after(f"MultRegTests {DATA}")
    x, y, b, residuals, s2, inverse = least_squares()
    left = residuals @ residuals
    whole = ((y - y.mean()) ** 2).sum()
    f = (whole - left) / 2 / s2
    assert number(session, "F") == pytest.approx(f)
    assert number(session, "PVal") == pytest.approx(scipy_stats.f.sf(f, 2, 3), abs=1e-9)
    assert number(session, "AdjR²") == pytest.approx(1 - s2 / (whole / 5))
    assert number(session, "DW") == pytest.approx((np.diff(residuals) ** 2).sum() / left)
    spread = np.sqrt(s2 * np.diag(inverse))
    assert numbers(session, "SEList") == pytest.approx(list(spread))
    assert numbers(session, "tList") == pytest.approx(list(b / spread))
    p_values = 2 * scipy_stats.t.sf(np.abs(b / spread), 3)
    assert numbers(session, "PList") == pytest.approx(list(p_values), abs=1e-9)
    leverage = np.diag(x @ inverse @ x.T)
    standard = residuals / np.sqrt(s2 * (1 - leverage))
    assert numbers(session, "Leverage") == pytest.approx(list(leverage))
    assert numbers(session, "sResid") == pytest.approx(list(standard))
    cook = standard**2 * leverage / (3 * (1 - leverage))
    assert numbers(session, "CookDist") == pytest.approx(list(cook))


def test_multiple_regression_intervals():
    session = after(f"MultRegIntervals {DATA},{{3,1}},0.9")
    _, _, b, _, s2, inverse = least_squares()
    at = np.array([1, 3, 1])
    critical = scipy_stats.t.ppf(0.95, 3)
    mean_error = math.sqrt(s2 * (at @ inverse @ at))
    single_error = math.sqrt(s2 * (1 + at @ inverse @ at))
    assert number(session, "ŷ") == pytest.approx(b @ at)
    assert number(session, "SE") == pytest.approx(mean_error)
    assert number(session, "CLower") == pytest.approx(b @ at - critical * mean_error)
    assert number(session, "UpperPred") == pytest.approx(b @ at + critical * single_error)
    assert number(session, "MEPred") == pytest.approx(critical * single_error)


def test_one_variable_agrees_with_the_straight_line():
    several = after(f"MultReg {text(YS)},{text(X1)}")
    line = after(f"LinRegBx {text(X1)},{text(YS)}")
    assert number(several, "b0") == pytest.approx(number(line, "a"))
    assert number(several, "b1") == pytest.approx(number(line, "b"))


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ("ANOVA {1,2,3}", "Too few arguments"),
        ("ANOVA {1,1},{2,2}", "Domain error"),  # nothing varies inside the groups
        ("ANOVA2way {1,2,3},{4,5}", "Dimension mismatch"),
        ("ANOVA2way {1,2,3,4},{4,5,7,9},3", "Dimension mismatch"),
        ("ANOVA2way {1,2,3,4},{4,5,7,9},1", "Domain error"),
        ("MultReg {1,2,3}", "Too few arguments"),
        ("MultReg {1,2,3},{1,2}", "Dimension mismatch"),
        ("MultReg {1,2,4,5},{1,2,3,4},{2,4,6,8}", "Domain error"),  # X2 is 2·X1
        ("MultRegTests {2,4,6},{1,2,3}", "Domain error"),  # a perfect fit has no error to test
        ("MultRegIntervals {1,2,4},{1,2,3},{1,2}", "Dimension mismatch"),
    ],
)
def test_data_that_cannot_be_used(command, message):
    assert error(command) == message
