"""ANOVA, ANOVA2way, MultReg, MultRegIntervals and MultRegTests (FR-STAT-004). The results are
the ones the Reference Guide lists, in its order."""

import math
from collections.abc import Sequence
from fractions import Fraction

from cassim.core import ast, errors
from cassim.core.catalog.registry import Host, command
from cassim.core.catalog.statistics import (
    _MEAN_X,
    _fraction,
    _numbers,
    _Results,
    _store,
    _without_empty_rows,
)
from cassim.core.compat import distributions
from cassim.core.compat import linear_models as models
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.core.scope import Function
from cassim.core.valueops import list_of
from cassim.core.values import ListValue, Str, Value, Void

_MOST_GROUPS, _MOST_COLUMNS, _MOST_VARIABLES = 20, 10, 10
_LEAST_LISTS = 2
_SHORTENED = Str("{...}")
_FITTED = "ŷList"


def _split(host: Host, args: tuple[ast.Expr, ...]) -> tuple[list[ListValue], list[Value]]:
    """The lists a command starts with, and the plain values after them."""
    values = [host.expr(arg) for arg in args]
    lists: list[ListValue] = []
    for value in values:
        if not isinstance(value, ListValue):
            break
        lists.append(value)
    rest = values[len(lists) :]
    if any(isinstance(value, ListValue) for value in rest):
        raise TIError(errors.DATA_TYPE)
    return lists, rest


def _option(rest: Sequence[Value], default: Fraction) -> Fraction:
    if len(rest) > 1:
        raise TIError(errors.TOO_MANY_ARGUMENTS)
    return _fraction(rest[0]) if rest else default


def _same_length(lists: Sequence[ListValue]) -> list[list[Fraction]]:
    """The lists' numbers, leaving out a place where one is empty."""
    if len({len(each.items) for each in lists}) != 1:
        raise TIError(errors.DIMENSION_MISMATCH)
    return [_numbers(value) for value in _without_empty_rows(list(lists))]


def _store_list(host: Host, name: str, numbers: Sequence[float | Fraction]) -> None:
    _store(host, name, list_of([cas.from_float(float(number)) for number in numbers]))


def _source_rows(
    results: _Results, source: models.Source, error: models.Source, suffix: str = ""
) -> None:
    statistic, p_value = source.against(error)
    for name, value in (
        ("F", statistic),
        ("PVal", p_value),
        ("df", Fraction(source.degrees)),
        ("SS", source.squares),
        ("MS", source.mean_square),
    ):
        results.add(name + suffix, name + suffix, value)


def _error_rows(results: _Results, error: models.Source) -> None:
    results.add("dfError", "dfError", Fraction(error.degrees))
    results.add("SSError", "SSError", error.squares)
    results.add("MSError", "MSError", error.mean_square)


@command("ANOVA")
def anova(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`ANOVA list1, list2[, …, list20][, 0]`: whether the groups have one mean. A last 1, for
    lists of statistics instead of data, is not built."""
    lists, rest = _split(host, args)
    if _option(rest, Fraction(0)) != 0:
        raise TIError(errors.NOT_IMPLEMENTED, "Not implemented yet: ANOVA from statistics")
    if len(lists) < _LEAST_LISTS:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    if len(lists) > _MOST_GROUPS:
        raise TIError(errors.TOO_MANY_ARGUMENTS)
    groups = [_numbers(_without_empty_rows([value])[0]) for value in lists]
    try:
        found = models.one_way(groups)
    except ValueError, ZeroDivisionError:
        raise TIError(errors.DOMAIN) from None
    results = _Results("ANOVA")
    _source_rows(results, found.groups, found.error)
    _error_rows(results, found.error)
    results.add("sp", "sp", math.sqrt(found.error.mean_square))
    for label in ("CLowerList", "CUpperList", f"{_MEAN_X}List"):
        results.add(label, "", _SHORTENED)
    results.store(host)
    pairs = list(zip(found.means, found.margins, strict=True))
    _store_list(host, "CLowerList", [float(mean) - margin for mean, margin in pairs])
    _store_list(host, "CUpperList", [float(mean) + margin for mean, margin in pairs])
    _store_list(host, f"{_MEAN_X}List", found.means)
    _store_list(host, "xbarlist", found.means)
    return Void()


@command("ANOVA2way")
def anova_two_way(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`ANOVA2way list1, list2[, …, list10][, levRow]`: each list is a column. With levRow 0
    each row is a block; else the rows are in levRow equal parts, the levels of a second
    factor."""
    lists, rest = _split(host, args)
    levels = _option(rest, Fraction(0))
    if len(lists) < _LEAST_LISTS:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    if len(lists) > _MOST_COLUMNS:
        raise TIError(errors.TOO_MANY_ARGUMENTS)
    columns = _same_length(lists)
    length = len(columns[0])
    if levels.denominator != 1 or levels < 0 or levels == 1:
        raise TIError(errors.DOMAIN)
    if levels and (length % levels or length // levels < 2):  # noqa: PLR2004 (values in a cell)
        raise TIError(errors.DIMENSION_MISMATCH)
    try:
        found = models.two_way(columns, int(levels))
    except ValueError, ZeroDivisionError:
        raise TIError(errors.DOMAIN) from None
    results = _Results("ANOVA 2-way")
    if found.interaction is None:
        _source_rows(results, found.columns, found.error)
        _source_rows(results, found.rows, found.error, "Block")
    else:
        _source_rows(results, found.columns, found.error, "Col")
        _source_rows(results, found.rows, found.error, "Row")
        _source_rows(results, found.interaction, found.error, "Interact")
    _error_rows(results, found.error)
    results.add("s", "s", math.sqrt(found.error.mean_square))
    results.store(host)
    return Void()


def _fit(lists: Sequence[ListValue]) -> models.Multiple:
    if len(lists) < _LEAST_LISTS:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    if len(lists) > _MOST_VARIABLES + 1:
        raise TIError(errors.TOO_MANY_ARGUMENTS)
    ys, *xs = _same_length(lists)
    try:
        return models.multiple_regression(ys, xs)
    except ValueError, ZeroDivisionError:
        raise TIError(errors.DOMAIN) from None


def _regression_equation(host: Host, fit: models.Multiple) -> None:
    """`stat.RegEqn(x1,x2,…)`, the fitted equation."""
    names = [f"x{n}" for n in range(1, len(fit.coefficients))]
    numbers = [format(float(b), ".15g").replace("e", "ᴇ") for b in fit.coefficients]
    terms = [f"({number})*{name}" for number, name in zip(numbers[1:], names, strict=True)]
    body = parse_expression("+".join([f"({numbers[0]})", *terms]))
    _store(host, "regeqn", Function(tuple(names), body))


def _equation_text(fit: models.Multiple) -> Str:
    size = len(fit.coefficients) - 1
    shown = "+".join(["b0", *(f"b{n}·x{n}" for n in range(1, min(size, 2) + 1))])
    return Str(f"{shown}+..." if size > 1 else shown)


def _store_fit(host: Host, fit: models.Multiple) -> None:
    _regression_equation(host, fit)
    _store_list(host, _FITTED, fit.fitted)
    _store_list(host, "Resid", fit.residuals)


@command("MultReg")
def multiple_regression(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`MultReg Y, X1[, …, X10]`: y as b0+b1·x1+… by least squares."""
    lists, rest = _split(host, args)
    if rest:
        raise TIError(errors.DATA_TYPE)
    fit = _fit(lists)
    results = _Results("Multiple Linear Regression")
    results.add("RegEqn", "", _equation_text(fit))
    for n, coefficient in enumerate(fit.coefficients):
        results.add(f"b{n}", f"b{n}", coefficient)
    results.add(_FITTED, "", _SHORTENED)
    results.add("Resid", "", _SHORTENED)
    results.add("R²", "R²", _share(fit))
    results.store(host)
    _store_fit(host, fit)
    return Void()


def _share(fit: models.Multiple) -> Fraction:
    try:
        return fit.r_squared
    except ZeroDivisionError:  # every y the same
        raise TIError(errors.DOMAIN) from None


@command("MultRegIntervals")
def multiple_regression_intervals(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`MultRegIntervals Y, X1[, …, X10], {x1, …}[, CLevel]`: the predicted y at a point, with
    an interval for the mean there and one for a single new value."""
    lists, rest = _split(host, args)
    if len(lists) <= _LEAST_LISTS:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    level = float(_option(rest, Fraction(95, 100)))
    fit = _fit(lists[:-1])
    point = _numbers(lists[-1])
    if len(point) != len(lists) - 2:
        raise TIError(errors.DIMENSION_MISMATCH)
    if fit.error.degrees < 1 or not 0 < level < 1:
        raise TIError(errors.DOMAIN)
    row = [Fraction(1), *point]
    middle = float(fit.predicted(row))
    leverage = float(fit.leverage(row))
    spread = math.sqrt(fit.error.mean_square)
    critical = distributions.inv_t((1 + level) / 2, fit.error.degrees)
    results = _Results("Multiple Reg Intervals")
    results.add("RegEqn", "", _equation_text(fit))
    results.add("ŷ", "ŷ", middle)
    results.add("dfError", "dfError", Fraction(fit.error.degrees))
    for error, names in (
        (spread * math.sqrt(leverage), ("CLower", "CUpper", "ME", "SE")),
        (spread * math.sqrt(1 + leverage), ("LowerPred", "UpperPred", "MEPred", "SEPred")),
    ):
        margin = critical * error
        numbers = (middle - margin, middle + margin, margin, error)
        for name, number in zip(names, numbers, strict=True):
            results.add(name, name, number)
    results.add("bList", "", _SHORTENED)
    results.add("Resid", "", _SHORTENED)
    results.store(host)
    _store_fit(host, fit)
    _store_list(host, "bList", fit.coefficients)
    return Void()


@command("MultRegTests")
def multiple_regression_tests(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`MultRegTests Y, X1[, …, X10]`: whether the variables together explain y (F), and each
    one beside the rest (t)."""
    lists, rest = _split(host, args)
    if rest:
        raise TIError(errors.DATA_TYPE)
    fit = _fit(lists)
    if fit.error.degrees < 1 or fit.error.squares == 0:
        raise TIError(errors.DOMAIN)
    share = _share(fit)
    count, degrees = len(fit.rows), fit.error.degrees
    mean_square = float(fit.error.mean_square)
    statistic, p_value = fit.regression.against(fit.error)
    steps = zip(fit.residuals, fit.residuals[1:], strict=False)
    durbin_watson = sum(((b - a) ** 2 for a, b in steps), Fraction(0)) / fit.error.squares
    results = _Results("Multiple Reg Tests")
    results.add("RegEqn", "", _equation_text(fit))
    results.add("F", "F", statistic)
    results.add("PVal", "PVal", p_value)
    results.add("R²", "R²", share)
    results.add("AdjR²", "AdjR²", 1 - (1 - share) * Fraction(count - 1, degrees))
    results.add("s", "s", math.sqrt(mean_square))
    results.add("DW", "DW", durbin_watson)
    results.add("dfReg", "dfReg", Fraction(fit.regression.degrees))
    results.add("SSReg", "SSReg", fit.regression.squares)
    results.add("MSReg", "MSReg", fit.regression.mean_square)
    _error_rows(results, fit.error)
    errors_of = [math.sqrt(mean_square * fit.inverse[n][n]) for n in range(len(fit.coefficients))]
    ratios = [float(b) / error for b, error in zip(fit.coefficients, errors_of, strict=True)]
    leverages = [float(fit.leverage(row)) for row in fit.rows]
    standard = [
        float(residual) / math.sqrt(mean_square * (1 - leverage)) if leverage < 1 else 0.0
        for residual, leverage in zip(fit.residuals, leverages, strict=True)
    ]
    size = len(fit.coefficients)
    lists_found: dict[str, Sequence[float | Fraction]] = {
        "bList": fit.coefficients,
        "tList": ratios,
        "PList": [2 * distributions.t_cdf(abs(ratio), math.inf, degrees) for ratio in ratios],
        "SEList": errors_of,
        _FITTED: fit.fitted,
        "Resid": fit.residuals,
        "sResid": standard,
        "CookDist": [
            each**2 * leverage / (size * (1 - leverage)) if leverage < 1 else 0.0
            for each, leverage in zip(standard, leverages, strict=True)
        ],
        "Leverage": leverages,
    }
    for name in lists_found:
        results.add(name, "", _SHORTENED)
    results.store(host)
    _store_fit(host, fit)
    for name, numbers in lists_found.items():
        _store_list(host, name, numbers)
    return Void()
