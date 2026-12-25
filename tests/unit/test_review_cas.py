"""Batch review (2026-12-13): CAS results that recursed, printed `--x`, left a `Mod`, crashed in
`nfMax`, or turned a small decimal into 0.

Requirements: FR-CALC-007, FR-CAT-001.
"""

from __future__ import annotations

from fractions import Fraction

import pytest

import cassim.devices.nspire.dialect  # noqa: F401  (registers the dialect)
from cassim.core import errors
from cassim.core.compat.sympy_adapter import near_fraction
from cassim.core.session import Session
from cassim.core.settings import Angle, Domain, Settings
from cassim.devices.classpad.main import _near_fraction


def result(*lines: str, settings: Settings | None = None) -> str:
    session = Session(settings)
    for line in lines[:-1]:
        session.eval(line)
    return session.eval(lines[-1]).text


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("sin(x)-sin(2x)", "sin(x)-sin(2*x)"),
        ("cos(x)-cos(2x)", "cos(x)-cos(2*x)"),
        ("3*sin(x)-sin(3x)", "3*sin(x)-sin(3*x)"),
        ("tCollect(4*sin(x)^3)", "3*sin(x)-sin(3*x)"),
        ("integral(cos(x)-cos(2x),x)", "sin(x)-sin(2*x)/2"),
        ("(1-x)*@e^(-x)", "(1-x)*ⅇ^(-x)"),
    ],
)
def test_a_sum_led_by_a_negative_multiple_angle_prints(line: str, text: str) -> None:
    assert result(line) == text


@pytest.mark.parametrize(
    ("define", "call", "text"),
    [
        ("Define f(x)=x^2+x", "f(-x-1)", "x*(x+1)"),
        ("Define k(x)=x^2-x", "k(1-x)", "x*(x-1)"),
        ("Define q(x)=x^2-3x", "q(x+h)", "(x+h)*(x+h-3)"),
        ("Define g(x)=x^2-0.5x", "g(x+h)", "(x+h)^2-0.5*h-0.5*x"),
    ],
)
def test_a_function_at_a_sum_has_no_double_minus(define: str, call: str, text: str) -> None:
    assert result(define, call) == text


def test_a_negated_negation_is_the_operand() -> None:
    assert result("-(-x)*y") == "x*y"


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("cSolve(@e^(z)=1+@i,z)", "z=ln(2)/2+(2*@n1*π+π/4)*ⅈ"),
        ("cSolve(@e^(z)=@i,z)", "z=(2*@n1*π+π/2)*ⅈ"),
    ],
)
def test_a_complex_family_keeps_its_offset(line: str, text: str) -> None:
    assert result(line, settings=Settings(domain=Domain.RECTANGULAR)) == text


def test_a_real_family_still_moves_its_offset() -> None:
    assert result("solve(sin(x)=1/2,x)") == "x=2*@n1*π+π/6 or x=2*@n1*π+5*π/6"


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("nfMin(x+1/x,x,0,5)", "1."),
        ("nfMax(ln(x)/x,x,0,10)", "2.7182818"),
        ("nfMax(-(x-1)^2,x,0,3)", "1."),
        ("nfMax(quit(x),x,0,1)", "nfMax(quit(x),x)"),
        ("nfMax(input(x),x,0,1)", "nfMax(input(x),x)"),
    ],
)
def test_nf_max_and_nf_min(line: str, text: str) -> None:
    assert result(line) == text


def test_nf_max_in_degrees() -> None:
    assert result("nfMax(sin(x),x,0,180)", settings=Settings(angle=Angle.DEGREE)) == "90."


@pytest.mark.parametrize(
    ("typed", "fraction"),
    [
        ("1E-15", Fraction(1, 10**15)),
        ("3.2E-19", Fraction(1, 3125 * 10**15)),
        ("0.000001234567", Fraction(17771, 14394520508)),
        ("0.001", Fraction(1, 1000)),
        ("0.0099999999999", Fraction(999999999, 99999999901)),
        ("0.1428571428571", Fraction(476190476190, 3333333333331)),
        ("3.14159265358979", Fraction(69305155, 22060516)),
    ],
)
def test_a_small_decimal_never_becomes_zero(typed: str, fraction: Fraction) -> None:
    assert near_fraction(typed, 15) == fraction


@pytest.mark.parametrize(("text", "toggled"), [("1.6E-19", "1.6E-19"), ("0.66666666666667", "2/3")])
def test_the_fraction_toggle_keeps_a_small_decimal(text: str, toggled: str) -> None:
    assert _near_fraction(text) == toggled


def test_a_function_of_itself_is_factored() -> None:
    """Emulator run 11, U1: f(f(y)) for f(x)=x²-3·x is `y·(y-3)·(y²-3·y-3)`."""
    assert result("Define f(x)=x^2-3x", "f(f(y))") == "y*(y-3)*(y^2-3*y-3)"


@pytest.mark.parametrize("line", ["nfMax(-exp(-x),x)", "nfMin(exp(x),x)", "nfMin(1/x,x,0)"])
def test_a_search_that_runs_off_towards_a_limit_warns(line: str) -> None:
    """Emulator run 11, Q6 (decision 0052): with no true extremum the answer is where the search
    ended, ±1.ᴇ13, with CASSim's own warning; the device gives 2301. and an underflow warning."""
    found = Session().eval(line)
    assert found.text in ("1.ᴇ13", "-1.ᴇ13")
    assert found.warnings == (errors.NOT_REACHED,)


@pytest.mark.parametrize("line", ["nfMax(x,x)", "nfMin(x,x)", "nfMax(x,x,0)", "nfMax(-(x-1)^2,x)"])
def test_a_search_that_runs_off_without_end_does_not_warn(line: str) -> None:
    """R10-O10 and R11-Q6: growing without end (or a true maximum) has no warning."""
    assert Session().eval(line).warnings == ()
