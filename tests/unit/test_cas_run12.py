"""Emulator check 6, run 12 (2026-12-15), part AN: the Calculator menu tools as the device gives
them (`emulator-check6-run12-results.md` in the evidence repository).

Requirements: FR-CALC-007, FR-CAT-001.
"""

from __future__ import annotations

from cassim.core import errors
from cassim.core.session import Session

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


def test_poly_degree_of_zero_is_zero() -> None:
    """Run 12 AN3: `polyDegree(0)` is 0 on the device (the Reference Guide's example says
    undef); with a variable too."""
    assert result("polyDegree(0)").text == "0"
    assert result("polyDegree(0,x)").text == "0"
    assert result("polyDegree(5)").text == "0"
