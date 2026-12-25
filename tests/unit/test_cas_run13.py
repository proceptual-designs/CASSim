"""Emulator check 6, run 13 (2026-12-25): the Calculator's answers as the device gives them
(`emulator-check6-run13-results.md` in the evidence repository).

Requirements: FR-CALC-007, FR-CAT-001, FR-EVAL-001, FR-EVAL-002.
"""

from __future__ import annotations

import pytest

from cassim.core.session import Session
from cassim.core.settings import Settings, updated
from cassim.device.engine import EngineCore


def text(line: str, *, approximate: bool = False, **settings: str) -> str:
    session = Session(updated(Settings(), settings))
    return session.eval(line, approximate=approximate).text


@pytest.mark.parametrize(
    ("line", "scientific", "engineering"),
    [
        ("12345.678", "1.235ᴇ4", "12.35ᴇ3"),
        ("0.000123", "1.230ᴇ-4", "123.0ᴇ-6"),
        ("9999.6", "1.000ᴇ4", "10.00ᴇ3"),
    ],
)
def test_fix_keeps_the_same_figures_in_engineering(
    line: str, scientific: str, engineering: str
) -> None:
    """AS2."""
    assert text(line, digits="fix3", exp_format="scientific") == scientific
    assert text(line, digits="fix3", exp_format="engineering") == engineering


def test_engineering_with_no_figures_to_spare() -> None:
    assert text("12345.678", digits="fix0", exp_format="engineering") == "10.ᴇ3"


def test_zero_in_scientific() -> None:
    """AS3; in Normal it is `0.` still."""
    assert text("{0.,1.}", exp_format="scientific") == "{0.ᴇ0,1.ᴇ0}"
    assert text("0.") == "0."


def test_exp_leaves_trig_functions_alone_in_rectangular_too() -> None:
    """AP2."""
    assert text("sin(x)▶exp", domain="rectangular") == "sin(x)"
    assert text("cos(x)▶exp", domain="rectangular") == "cos(x)"
    assert text("sinh(x)▶exp", domain="rectangular") == "ⅇ^x/2-ⅇ^(-x)/2"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("arcLen(√(x),x,0,1)", "ln(√(5)+2)/4+√(5)/2"),  # the device: over one denominator
        ("arcLen(x^2,x,0,1)", "ln(2+√(5))/4+√(5)/2"),
        ("arcLen(√(1-x^2),x,0,1/2)", "0.52359878"),
        ("arcLen(√(1-x^2),x,0,1)", "1.5707963"),
    ],
)
def test_which_arc_lengths_are_exact(line: str, expected: str) -> None:
    """AP5: compared by value, and a decimal is a decimal."""
    session = Session()
    found = session.eval(line).text
    assert ("." in found) == ("." in expected)
    assert float(session.eval(f"approx({found}-({expected}))").text) == pytest.approx(0, abs=1e-7)


def test_a_complex_family_has_its_real_part_first() -> None:
    """AC1."""
    session = Session(updated(Settings(), {"domain": "rectangular"}))
    assert session.eval("cSolve(ⅇ^z=ⅈ,z)").text == "z=(2*@n1*π+π/2)*ⅈ"
    assert session.eval("cSolve(ⅇ^z=1+ⅈ,z)").text == "z=ln(2)/2+(2*@n2*π+π/4)*ⅈ"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("getDenom(1/(2.5x^2-2.5))", "x^2-1."),
        ("getNum(1/(2.5x^2-2.5))", "0.4"),
        ("getDenom(x/(2.5x+1))", "x+0.4"),
    ],
)
def test_a_leading_decimal_is_divided_out(line: str, expected: str) -> None:
    """AP44."""
    assert text(line) == expected


def test_factor_of_a_number_as_decimals() -> None:
    """AP45: ctrl+Enter, and Approximate mode."""
    assert text("factor(360)", approximate=True) == "(2.)^3*(3.)^2*5."
    assert text("factor(360)", calc="approximate") == "(2.)^3*(3.)^2*5."
    assert text("factor(360)") == "2^3*3^2*5"
    assert text("factor(12/35)", approximate=True) == "0.34285714"
    assert text("factor(2.5)", calc="approximate") == "2.5"
    session = Session()
    session.eval("factor(360)", approximate=True)
    assert session.eval("ans+1").text == "361."


@pytest.mark.parametrize("line", ["2+", "1/", "sin("])
def test_an_entry_that_cannot_be_read_says_so(line: str) -> None:
    """AP6: the page keeps no history line for it; one worked out in vain has one."""
    assert Session().eval(line).unread
    assert not Session().eval("solve(x^2,x)").unread
    reply = EngineCore().apply(1, [{"op": "eval", "line": line, "approximate": False}])
    result = reply["result"]
    assert isinstance(result, dict)
    assert result["unread"] is True


def test_a_vector_with_no_direction_has_no_angle() -> None:
    """AS23: the device leaves `R▶Pθ(0,0)`. It refuses the zero vector in Spherical, where
    CASSim shows it as it is (deliberate-differences.md)."""
    assert text("[0,0,1]", vector="cylindrical") == "[0 ∠R▶Pθ(0,0) 1]"
    assert text("[0,0,0]", vector="cylindrical") == "[0 ∠R▶Pθ(0,0) 0]"
    assert text("[0,0,1]", vector="spherical") == "[1 ∠R▶Pθ(0,0) ∠0]"
    assert text("[0,0,0]", vector="spherical") == text("[0,0,0]")
