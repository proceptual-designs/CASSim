"""Emulator check 6, run 12 (2026-12-15), part AN: the Calculator menu tools as the device gives
them (`emulator-check6-run12-results.md` in the evidence repository).

Requirements: FR-CALC-007, FR-CAT-001.
"""

from __future__ import annotations

import pytest

from cassim.core import errors
from cassim.core.session import Session
from cassim.core.settings import Domain, Settings

WIDER = (errors.DOMAIN_WIDER,)


def result(*lines: str):
    session = Session()
    for line in lines[:-1]:
        session.eval(line)
    return session.eval(lines[-1])


def test_get_denom_is_factored_and_both_parts_carry_the_domain_triangle() -> None:
    """Run 12 AN1: getNum `x²+2·x+2` and getDenom `x·(x+1)`, both with the triangle; a
    denominator of numbers alone has none."""
    numerator = result("getNum(x/(x+1)+2/x)")
    assert (numerator.text, numerator.warnings) == ("x^2+2*x+2", WIDER)
    denominator = result("getDenom(x/(x+1)+2/x)")
    assert (denominator.text, denominator.warnings) == ("x*(x+1)", WIDER)
    plain = result("getNum(x/2+y/3)")
    assert (plain.text, plain.warnings) == ("3*x+2*y", ())


def test_get_denom_with_a_decimal_is_not_factored() -> None:
    """Batch review (FR-CAT-001): getDenom factors only a denominator with no decimal in it;
    SymPy's factoring of decimals (`1.5·x·(0.33333333·x+1.)`) is left out. getNum is never
    factored."""
    # the 0.5 is divided out (run 13, AP44)
    assert result("getDenom(1/(0.5x^2+1.5x))").text == "x^2+3.*x"
    assert result("getDenom(x/(x+1)+2/x)").text == "x*(x+1)"
    assert result("getNum((0.5x^2-0.5)/x)").text == "0.5*x^2-0.5"


def test_poly_degree_of_zero_is_zero() -> None:
    """Run 12 AN3: `polyDegree(0)` is 0 on the device (the Reference Guide's example says
    undef); with a variable too."""
    assert result("polyDegree(0)").text == "0"
    assert result("polyDegree(0,x)").text == "0"
    assert result("polyDegree(5)").text == "0"


def test_poly_gcd_takes_a_function_call_as_a_variable_of_its_own() -> None:
    """Run 12 AN4: `polyGcd(sin(x),x)` is 1, not an Argument error; polyQuotient and
    polyCoeffs of a non-polynomial still refuse it."""
    assert result("polyGcd(sin(x),x)").text == "1"
    assert result("polyGcd(sin(x)^2-1,sin(x)-1)").text == "sin(x)-1"
    assert result("polyQuotient(sin(x),x)").error == "Argument error"
    assert result("polyCoeffs(1/x,x)").error == "Argument error"


def test_arc_len_is_a_decimal_where_the_slope_is_unbounded_at_an_end() -> None:
    """Run 12 AN5: `arcLen(√(1-x^2),x,0,1)` is 1.5707963 in Auto mode, while x² and {x,2x}
    stay exact. CASSim takes the slope unbounded at x=1 as the reason."""
    assert result("arcLen(√(1-x^2),x,0,1)").text == "1.5707963"
    assert result("arcLen(x^2,x,0,1)").text == "ln(2+√(5))/4+√(5)/2"
    assert result("arcLen({x,2x},x,0,1)").text == "{√(2),√(5)}"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("cos(x)^2▶sin", "1-sin(x)^2"),
        ("sin(x)^2▶cos", "1-cos(x)^2"),
        ("tan(x)▶sin", "tan(x)"),  # a cos would be left: unchanged
        ("sec(x)^2▶sin", "-1/(sin(x)^2-1)"),
        ("sin(x)▶exp", "sin(x)"),  # Real mode
        ("sinh(x)▶exp", "ⅇ^x/2-ⅇ^(-x)/2"),
    ],
)
def test_the_convert_tools_as_the_device_gives_them(line: str, wanted: str) -> None:
    """Run 12 AN6, in Real mode."""
    assert result(line).text == wanted


def test_sin_to_exp_in_rectangular_mode_stays_too() -> None:
    """Run 13 AP2: Rectangular is as Real mode was in run 12 AN6."""
    session = Session(Settings(domain=Domain.RECTANGULAR))
    assert session.eval("sin(x)▶exp").text == "sin(x)"


def test_ref_with_a_variable_pivot_carries_the_domain_triangle() -> None:
    """Run 12 AN7: `ref([a,1;2,3])` is `[1,3/2;0,1]` with the triangle (its second pivot,
    1-3·a/2, is divided by); a matrix of numbers has none."""
    symbolic = result("ref([a,1;2,3])")
    assert (symbolic.text, symbolic.warnings) == ("[1,3/2;0,1]", WIDER)
    numeric = result("ref([1,2;3,4])")
    assert (numeric.text, numeric.warnings) == ("[1,4/3;0,1]", ())
