"""Emulator check 6, run 8 (2026-12-04): which rows carry a warning triangle.

The results are corpus cases (`corpus/seed/040_check6_run8.yaml`); these tests check the
triangles, which a corpus case cannot say. The warning texts are CASSim's own wording. The rule
for the domain warning (decision 0045): the device warns when it cancels a factor that could be
zero, clears a denominator in the unknown to solve, or uses sin²+cos²=1.

Requirements: FR-CALC-007.
"""

from __future__ import annotations

import pytest

from cassim.core import errors
from cassim.core.session import Session


def warnings_of(*lines: str) -> tuple[str, ...]:
    """The warnings of the last line, the earlier ones defining what it uses."""
    session = Session()
    for line in lines[:-1]:
        session.eval(line)
    return session.eval(lines[-1]).warnings


@pytest.mark.parametrize(
    "line",
    [
        # R8-A2 (typed)
        "(x^2-4)/(x-2)",
        "x/x",
        "(x^2+x)/x",
        "(x+1)/(x^2-1)",
        # R8-A3 (derivatives)
        "derivative(x/(x+1),x)",
        "derivative((x^2-1)/(x+1),x)",
        "derivative(tan(x),x)",
        # R8-A4 (tCollect)
        "tCollect(sin(x)^2+cos(x)^2)",
        "tCollect((sin(x)+cos(x))^2)",
    ],
)
def test_domain_warning(line: str) -> None:
    assert warnings_of(line) == (errors.DOMAIN_WIDER,)


@pytest.mark.parametrize(
    "line",
    [
        "1/x+1/x^2",  # R8-A2
        "derivative(1/x+1/x^2,x)",  # R8-A3
        "derivative(sqrt(x)/x,x)",
        "tCollect(2*sin(x)*cos(x))",  # R8-A4
        "fMin(sin(x)^2,x)",  # R8-A5 and A6 show no triangle
        "fMin(exp(x),x)",
        "solve(cos(x)=1/2,x)",  # R8-A7
        "log(2)+log(5)",  # R8-A8
        "solve(x^2=4,x)|x>0 and x<5",  # R8-A9
    ],
)
def test_no_domain_warning(line: str) -> None:
    assert warnings_of(line) == ()


F1 = "f1(x):=3*x/(x^3+x+2)"
F3 = "f3(x,a):=3*x/(x^3+a*x+2)"


@pytest.mark.parametrize(
    "lines",
    [
        # R8-A1 and R8-FU-2: exam-paper lines, each with its own triangle
        (F1, "solve(1/f1(x)=0,x)"),
        (F1, "solve(derivative(f1(x),x)=0,x)"),
        (F1, "solve(derivative(f1(x),x,2)=0,x)"),
        ("f2(x):=3*x/(x^3-5*x+2)", "solve(1/f2(x)=0,x)"),
        (F3, "solve(derivative(f3(x,a),x)=0,x)"),
        (F3, "derivative(f3(x,a),x)"),
        (F3, "solve(derivative(f3(x,a),x,2)=0,a)|x=2"),
        ("solve(1/20=(100+2*t)/(3000+20*t),t)",),
        ("q(x):=ln(x^2-1)-ln(1-x)", "derivative(q(x),x)"),
        ("v(t):=t/sqrt(t^2+k)", "derivative(v(t),t)"),
        # R8-FU-1: K7 4.1 #10
        (
            "r(t):=[5*cos(t)-4*cos(5*t/2),5*sin(t)-4*sin(5*t/2)]",
            "dr(t):=derivative(r(t),t)",
            "tCollect(dotP(dr(t),dr(t)))",
        ),
    ],
)
def test_paper_lines_warn(lines: tuple[str, ...]) -> None:
    assert errors.DOMAIN_WIDER in warnings_of(*lines)


def test_a_definition_does_not_warn() -> None:
    """R8-FU-2: `f1(x):=3*x/(x^3+x+2)` is Done with no triangle."""
    assert warnings_of(F1) == ()


def test_an_exponential_quotient_in_solve_does_not_warn() -> None:
    """Run 5, K4 4.1 #18: a quotient of exponentials has no polynomial denominator to clear."""
    line = "solve(sqrt(3)=(1-(2*@e^(-a)-2*@e^(-2*a)))/(1+2*@e^(-a)-2*@e^(-2*a)),a)"
    assert errors.DOMAIN_WIDER not in warnings_of(line)


def test_a_bound_with_a_parameter_warns_and_is_carried() -> None:
    """R8-A9: `x=2 and a>2`, with the warning that the condition may not have been used."""
    result = Session().eval("solve(x^2=4,x)|0<x<a")
    assert result.text == "x=2 and a>2"
    assert result.warnings == (errors.CONSTRAINT_IGNORED,)


def test_the_integer_counter_runs_on_through_a_problem() -> None:
    """R8-A6: a squared sine or cosine uses up two integers, and the counter keeps going."""
    session = Session()
    texts = [
        session.eval(line).text
        for line in ("fMin(sin(x)^2,x)", "fMax(cos(x)^2,x)", "fMax(sin(x)^2,x)", "fMin(cos(2x),x)")
    ]
    assert texts == [
        "x=-∞ or x=@n2*π or x=∞",
        "x=-∞ or x=@n4*π or x=∞",
        "x=-∞ or x=(2*@n5-1)*π/2 or x=∞",
        "x=(2*@n7-1)*π/2",
    ]
    session.new_problem()
    assert session.eval("solve(cos(x)=-1,x)").text == "x=(2*@n1-1)*π"
