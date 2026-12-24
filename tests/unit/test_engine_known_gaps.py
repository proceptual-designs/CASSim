"""Answers the device gives that CASSim once did not (emulator checks 5 and 6): the corpus holds
the captured cases, and these the ones around them (FR-EVAL-001, FR-EVAL-002, FR-CALC-007)."""

import sys

import pytest

from cassim.core import errors
from cassim.core.session import Session
from cassim.core.settings import Settings, updated


def _answers(settings: dict[str, str], *lines: str) -> str:
    session = Session(updated(Settings(), settings))
    return [session.eval(line).text for line in lines][-1]


DEGREE = {"angle": "degree"}


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("integral(sin(x),x)", "-180*cos(x)/π"),
        ("integral(cos(x)^2,x)", "90*sin(x)*cos(x)/π+x/2"),
        ("limit(sin(x)/x,x,0)", "π/180"),
        ("tangentLine(sin(x),x,0)", "π*x/180"),
        ("nDerivative(sin(x),x=0)", "0.01745329"),
        ("nInt(sin(x),x,0,90)", "57.29578"),
        ("nSolve(sin(x)=0.5,x)", "30."),
        ("impDif(sin(x)+y=1,x,y)", "-π*cos(x)/180"),
        ("integral(1/(x^2+1),x)", "π*tan⁻¹(x)/180"),
        ("derivative(derivative(sin(x),x),x)", "-π^2*sin(x)/32400"),
        ("fMax(sin(x),x)|0<=x<=180", "x=90"),
        ("derivative(x^2,x)", "2*x"),
        ("2*sin(1)", "2*sin(1)"),
        ("tan⁻¹(3/4)", "tan⁻¹(3/4)"),
        ("cos(60)+sin(30)", "1"),
    ],
)
def test_calculus_and_trig_in_degree_mode(typed: str, shown: str) -> None:
    assert _answers(DEGREE, typed) == shown


def test_a_stored_expression_in_degree_mode_takes_a_value() -> None:
    assert _answers(DEGREE, "a:=sin(x)", "a|x=90") == "1"
    assert _answers(DEGREE, "a:=sin(x)", "x:=30", "a") == "1/2"
    assert _answers(DEGREE, "f(x):=derivative(sin(x),x)", "f(0)") == "π/180"


def test_gradians_too() -> None:
    assert _answers({"angle": "gradian"}, "derivative(sin(x),x)") == "π*cos(x)/200"


def test_a_stored_expression_follows_its_variables() -> None:
    lines = ("a:=x+1", "l:={x,2*x}", "x:=2")
    assert _answers({}, *lines, "a^2") == "9"
    assert _answers({}, *lines, "l") == "{2,4}"
    assert _answers({}, *lines, "derivative(a,x)") == "1"  # x is the derivative's own there
    assert _answers({}, *lines, "DelVar x", "a") == "x+1"


def test_a_variable_in_terms_of_itself_is_refused() -> None:
    session = Session()
    message = session.eval("x:=x+1").error
    assert message is not None
    assert "itself" in message
    session.eval("b:=c")
    session.eval("c:=b+0*c")
    for line in ("b", "c"):  # an error at worst, never a loop
        session.eval(line)
    assert session.eval("2+2").text == "4"


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("(2@<pi/3)", "1+√(3)*ⅈ"),
        ("(1+real((2@<pi/3)))", "2"),  # brackets inside brackets
        ("(sum({(2@<pi/3),1}))", "2+√(3)*ⅈ"),
        ("deSolve(y''+y=0 and y(0)=1 and y'(0)=0,x,y)", "y=cos(x)"),
        ("deSolve(y'*2=x,x,y)", "y=x^2/4+c1"),
        ("mean([1,2;3,4])", "[2,3]"),
        ("solve(x^2-(a+b)*x+a*b=0,x)", "x=a or x=b"),
        ("solve(x^2=a,x)", "x=-√(a) and a≥0 or x=√(a) and a≥0"),
        ("nSolve(ln(x)=1,x)", "2.7182818"),
    ],
)
def test_the_cases_around_the_captured_ones(typed: str, shown: str) -> None:
    assert _answers({}, typed) == shown


def test_a_numeric_solution_of_a_system_warns() -> None:
    result = Session().eval("solve({sin(x)=y,cos(y)=x},{x,y})")
    assert result.warnings == (errors.NUMERIC_SOLUTION,)
    # one with another letter in it is not guessed at
    assert Session().eval("solve({sin(x)=k*y,cos(y)=x},{x,y})").error is not None


def test_pythons_own_recursion_limit_is_put_back() -> None:
    before = sys.getrecursionlimit()
    session = Session()
    session.eval("f(n):=when(n=1,2,3*f(n-1)+1)")
    assert session.eval("f(100)").error is None
    assert session.eval("f(0)").error is not None
    assert sys.getrecursionlimit() == before


def test_text_in_a_sum() -> None:
    assert _answers({}, '3+"x"') == '"x"+3'
    assert Session().eval('3*"x"').error is not None
    assert Session().eval('"a"+"b"').error is not None
