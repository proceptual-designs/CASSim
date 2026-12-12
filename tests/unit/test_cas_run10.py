"""Emulator check 6, run 10 (2026-12-11), part O: warning triangles, and the forms a corpus case
cannot pin down (`corpus/seed/042_check6_run10.yaml` holds the results).

Requirements: FR-CALC-007, FR-CAT-001.
"""

from __future__ import annotations

import pytest

from cassim.core import errors
from cassim.core.session import Session
from cassim.core.settings import Angle, Calc, Domain, Settings
from cassim.devices.classpad.dialect import ClassPadDialect


def result(*lines: str, settings: Settings | None = None):
    session = Session(settings)
    for line in lines[:-1]:
        session.eval(line)
    return session.eval(lines[-1])


WIDER = (errors.DOMAIN_WIDER,)


@pytest.mark.parametrize(
    ("line", "warnings"),
    [
        # R10-O1: a denominator that is a power of the unknown alone is not counted
        ("solve((x+1)/x=2,x)", ()),
        ("solve(1/x^2=4,x)", ()),
        ("solve(1/(x-1)=2,x)", WIDER),
        # R10-O2, with run 8 (R8-A3) and run 9 (R9-A2): the rule in decision 0045 section 7
        ("derivative(sin(x)*tan(x),x)", WIDER),
        ("derivative(tan(2x),x)", WIDER),
        ("derivative(tan(x)^2,x)", ()),
        ("derivative(tan(x),x)", WIDER),
        ("derivative(x*tan(x),x)", ()),
        # R10-O3
        ("tCollect(sin(x)^2)", WIDER),
        ("tCollect(sin(x)^3)", ()),
        ("tCollect(sin(x)*cos(x)^2)", WIDER),
    ],
)
def test_triangles(line: str, warnings: tuple[str, ...]) -> None:
    assert result(line).warnings == warnings


def test_the_tan_derivatives_are_one_fraction_over_cosines() -> None:
    """R10-O2: `sin(x)·((cos(x))²+1)/(cos(x))²` (the order of the two factors is SymPy's)."""
    assert result("derivative(sin(x)*tan(x),x)").text == "(cos(x)^2+1)*sin(x)/cos(x)^2"
    assert result("derivative(tan(2x),x)").text == "2/cos(2*x)^2"
    assert result("derivative(tan(x)^2,x)").text == "2*sin(x)/cos(x)^3"


def test_a_sum_of_cosines_outside_a_fraction_keeps_a_positive_term_first() -> None:
    """Run 6, R6-B7: `41-40·cos(3·t/2)`; only a numerator takes its minus out (R10-O3)."""
    assert result("tCollect(41-40*cos(3*t/2))").text == "41-40*cos(3*t/2)"


@pytest.mark.parametrize(
    ("line", "text", "latex"),
    [
        ("log(3,2)", "log(3,2)", r"\log_{2}\left(3\right)"),
        ("derivative(log(x),x)", "log(ⅇ)/x", r"\frac{\log_{10}\left(\mathbf{e}\right)}{x}"),
    ],
)
def test_logarithms_keep_their_base(line: str, text: str, latex: str) -> None:
    """R10-O6: `log₂(3)` and `log₁₀(ⅇ)/x`; the text reads back as the same value."""
    found = result(line)
    assert found.text == text
    assert found.latex == latex
    assert result(f"{line}-({text})").text == "0"


def test_a_constant_over_ln_10_that_is_not_a_quotient_of_polynomials_is_left() -> None:
    assert result("integral(10^x,x)").text == "10^x/ln(10)"


def test_the_classpad_keeps_its_logarithms_and_families() -> None:
    session = Session(dialect=ClassPadDialect())
    assert "log" not in session.eval("log(3,2)").text


def test_get_mode_is_whole_in_approximate_mode() -> None:
    """R10-O9: `16`, not `16.00`, in Fix 2, Degree, Approximate; arithmetic with it is not."""
    settings = Settings(
        digits="fix2", angle=Angle.DEGREE, calc=Calc.APPROXIMATE, domain=Domain.RECTANGULAR
    )
    assert result("getMode(1)", settings=settings).text == "16"
    assert result("getMode(0)", settings=settings).text == "{1,16,2,2,3,1,4,2,5,2,6,1,7,1,8,1}"
    assert result("getMode(1)", settings=settings).latex == "16"
    assert result("getMode(1)+1", settings=settings).text == "17.00"


def test_nfmax_with_no_bound_stops_where_the_search_ends() -> None:
    """R10-O10: `nfMax(x,x)` is `1.ᴇ13`."""
    assert result("nfMax(x,x)").text == "1.ᴇ13"
    assert result("nfMin(x,x)").text == "-1.ᴇ13"  # a guess (simulator-todo Q)


@pytest.mark.parametrize(
    "line", ["nfMax(a*x-x^2,x,0,1)", "nfMin(x^2+b*sin(x),x,-1,1)", "nfMax(abs(x-a),x,0,1)"]
)
def test_a_numeric_extremum_with_a_parameter_is_left_as_typed(line: str) -> None:
    """Batch review (2026-12-12): with a parameter there is no one decimal answer, so the call
    is not sampled into a made-up number, nor an internal error."""
    found = result(line)
    assert found.error is None
    assert found.text.startswith(line[:5])
