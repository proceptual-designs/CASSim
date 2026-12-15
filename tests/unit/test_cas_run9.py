"""Emulator check 6, run 9 (2026-12-10): warning triangles, and the forms a corpus case cannot
pin down (`corpus/seed/041_check6_run9.yaml` holds the results).

Requirements: FR-CALC-007, FR-CAT-001.
"""

from __future__ import annotations

import pytest

from cassim.core import errors
from cassim.core.session import Session
from cassim.core.settings import Calc, Settings
from cassim.devices.classpad.dialect import ClassPadDialect
from cassim.devices.nspire.dialect.format import to_latex


def result(*lines: str):
    session = Session()
    for line in lines[:-1]:
        session.eval(line)
    return session.eval(lines[-1])


@pytest.mark.parametrize(
    ("line", "warnings"),
    [
        # R9-A1: a cancelling line warns; solving 1/x=2 does not
        ("x^2/x", (errors.DOMAIN_WIDER,)),
        ("sin(x)/sin(x)", (errors.DOMAIN_WIDER,)),
        ("1/(1/x)", (errors.DOMAIN_WIDER,)),
        ("solve(1/x=2,x)", ()),
        # R9-A2 and A3
        ("derivative((x+1)/x,x)", ()),
        ("derivative(x*tan(x),x)", ()),
        ("derivative(tan(x),x)", (errors.DOMAIN_WIDER,)),
        # R9-A4: an underflow on the way to x=∞, none for ⅇ^x at -∞ (run 8, R8-A5)
        ("fMin(exp(-x),x)", (errors.UNDERFLOW,)),
        ("fMin(exp(x),x)", ()),
        ("fMin(1/(x^2+1),x)", ()),
        # R9-A8
        ("tCollect(cos(x)^2)", (errors.DOMAIN_WIDER,)),
        ("tCollect(2*sin(x)*cos(x))", ()),
    ],
)
def test_triangles(line: str, warnings: tuple[str, ...]) -> None:
    assert result(line).warnings == warnings


def test_a_quotient_still_in_a_solve_warns() -> None:
    """Run 8, R8-A1: the unknown in a sum's denominator still warns."""
    assert result("solve(1/20=(100+2*t)/(3000+20*t),t)").warnings == (errors.DOMAIN_WIDER,)


def test_the_derivative_of_x_tan_x_is_one_fraction() -> None:
    """R9-A2: `(sin(x)·cos(x)+x)/(cos(x))²`."""
    assert result("derivative(x*tan(x),x)").text == "(sin(x)*cos(x)+x)/cos(x)^2"


@pytest.mark.parametrize(
    ("line", "text", "latex"),
    [
        ("log(2)", "log(2)", r"\log_{10}\left(2\right)"),  # R9-A3
        ("log(2)+log(3)", "log(6)", r"\log_{10}\left(6\right)"),  # R9-A7
        ("log(x)", "log(x)", r"\log_{10}\left(x\right)"),
    ],
)
def test_common_logarithms_keep_base_ten(line: str, text: str, latex: str) -> None:
    found = result(line)
    assert found.text == text
    assert found.latex == latex
    assert result(f"{line}-({text})").text == "0"  # the text reads back as the same value


def test_the_classpad_is_unchanged() -> None:
    """Other bases on the Nspire: `tests/unit/test_cas_run10.py` (R10-O6)."""
    session = Session(dialect=ClassPadDialect())
    assert "log" not in session.eval("log(10,2)").text


def test_a_lone_family_is_written_about_zero() -> None:
    """R9-A6: `x=2·n1·π-π/2`, and `tan(x)=-1` the same way."""
    session = Session()
    assert session.eval("solve(sin(x)=-1,x)").text == "x=2*@n1*π-π/2"
    assert session.eval("solve(tan(x)=1,x)").text == "x=@n2*π+π/4"
    assert session.eval("solve(sin(x)=1,x)").text == "x=2*@n3*π+π/2"


def test_t_collect_reduces_a_square() -> None:
    """R9-A8: `(cos(2·x)+1)/2`."""
    assert result("tCollect(cos(x)^2)").text == "(cos(2*x)+1)/2"
    assert result("tCollect(sin(x)^2+cos(x)^2)").text == "1"


def test_a_function_of_a_sum_takes_the_sum_out() -> None:
    """T10: f(x+h) for f(x)=x²-3·x is `(x+h)·(x+h-3)`; a value without that factor is not
    changed, and neither is the ClassPad."""
    assert result("Define f(x)=x^2-3x", "f(x+h)").text == "(x+h)*(x+h-3)"
    assert result("Define g(x)=2x+1", "g(x+h)").text == "2*x+2*h+1"
    assert result("Define f(x)=x^2-3x", "f(2)").text == "-2"
    session = Session(dialect=ClassPadDialect())
    session.eval("Define f(x)=x^2-3x")
    assert "*(" not in session.eval("f(x+h)").text


@pytest.mark.parametrize("line", ["x(4-x)", "integral(x(4-x),x,0,4)", "x(x+1)"])
def test_a_name_called_with_itself_is_an_implied_multiply(line: str) -> None:
    """T15: `x(4-x)` is an error, not an unknown function of x."""
    found = result(line)
    assert found.error == "Invalid implied multiply"


def test_an_unknown_function_of_another_variable_stays() -> None:
    assert result("f(4-x)").error is None


def test_nfmax_and_nfmin() -> None:
    """Part F: `nfMax(-x^2-2x-1,x)` (the device's search gives -0.99999993) and
    `nfMin(x^2+2x+5,x)` is -1.; bounds are a closed interval."""
    assert result("nfMax(-x^2-2x-1,x)").text == "-1."
    assert result("nfMin(x^2+2x+5,x)").text == "-1."
    assert result("nfMax(sin(x),x,0,3)").text == "1.5707963"
    assert result("nfMax(x^2,x,-1,2)").text == "2."
    assert result("nfMax(sin(x),x)|0<x<3").text == "1.5707963"
    assert result("nfMax(x,x)").text == "1.ᴇ13"  # the end of the search (run 10, R10-O10)


def test_nfmax_searches_between_bounds_when_there_is_no_exact_answer() -> None:
    found = float(result("nfMax(sin(x)*exp(-x/5)+x/50,x,0,10)").text)
    assert found == pytest.approx(1.3993, abs=1e-3)


def test_get_mode() -> None:
    """Part F: `getMode(0)` pairs each mode with its setting; Float 8 is 9."""
    assert result("getMode(0)").text == "{1,9,2,1,3,1,4,1,5,1,6,1,7,1,8,1}"
    assert Session(Settings(digits="fix2")).eval("getMode(1)").text == "16"
    assert Session(Settings(calc=Calc.EXACT)).eval("getMode(5)").text == "3"
    assert Session(Settings(digits="float")).eval("getMode(1)").text == "1"
    assert result("getMode(9)").error == "Domain error"


def test_latex_of_a_log_through_the_dialect() -> None:
    value = Session().eval("log(5)").value
    assert value is not None
    assert r"\log_{10}" in to_latex(value)


def test_a_nested_call_of_an_undefined_function_is_not_an_implied_multiply() -> None:
    """Batch review: `g(g(y))` stays as typed; only a bare `x(4-x)` is refused (T15)."""
    found = result("g(g(y))")
    assert found.error is None
    assert found.text == "g(g(y))"


def test_a_sum_argument_is_factored_only_in_a_whole_result() -> None:
    """T10 factors `f(x+h)` when it is the whole result; inside `f(x+h)-f(x)` the call is not
    factored on its own (batch review). The device's form for the difference is to be checked
    (simulator-todo U1); here only its value and the absence of the half-factored product."""
    assert result("Define f(x)=x^2-3*x", "f(x+h)").text == "(x+h)*(x+h-3)"
    found = result("Define f(x)=x^2-3*x", "f(x+h)-f(x)")
    assert "(x+h)*(x+h-3)" not in found.text
    assert result("Define f(x)=x^2-3*x", f"expand({found.text})").text == "2*h*x+h^2-3*h"


@pytest.mark.parametrize(
    ("line", "text"),
    [("derivative(tan(2)*x,x)", "tan(2)"), ("derivative(tan(1)*x^2,x)", "2*x*tan(1)")],
)
def test_the_tan_of_a_constant_stays_tan_in_a_derivative(line: str, text: str) -> None:
    """Batch review: only a tan of the variable is written over cos²."""
    assert result(line).text == text
