"""Decision 0052: Noether writes terms in the TI-Nspire's order (FR-CALC-003)."""

import pytest

import cassim.devices.nspire.dialect  # noqa: F401 (registers the Noether dialect)
from cassim.core.session import Session


def _text(*lines: str, domain: str = "real") -> str:
    session = Session()
    session.set(domain=domain)
    result = None
    for line in lines:
        result = session.eval(line)
    assert result is not None
    return result.text


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("sqrt(@i)", "√(2)/2+√(2)/2*ⅈ"),  # corpus domain.rectangular
        ("5*@e^(@i*pi/3)@>Rect", "5/2+5*√(3)/2*ⅈ"),  # corpus repr.polar.to-rect
        ("cZeros(x^3-1,x)", "{-1/2+√(3)/2*ⅈ,-1/2-√(3)/2*ⅈ,1}"),  # corpus m8.complex
        ("2+3*@i", "2+3*ⅈ"),
    ],
)
def test_the_imaginary_unit_is_written_last(line: str, text: str) -> None:
    assert _text(line, domain="rectangular") == text


def test_the_imaginary_unit_keeps_its_place_in_an_exponent() -> None:
    """`ⅇ^(ⅈ·π/4)·√(2)`: the polar form is left as it was (corpus domain.polar)."""
    assert _text("1+@i", domain="polar") == "ⅇ^(ⅈ*π/4)*√(2)"


def test_the_two_d_display_writes_the_imaginary_unit_last_too() -> None:
    session = Session()
    session.set(domain="rectangular")
    latex = session.eval("sqrt(@i)").latex
    assert latex.endswith(r"\boldsymbol{i}")
    assert r"i}}{2}" not in latex


@pytest.mark.parametrize(
    ("lines", "text"),
    [
        (("Define f(x)=x^2-3x", "f(x+h)"), "(x+h)*(x+h-3)"),  # corpus c6r9
        (("h+x",), "x+h"),
        (("expand((x+h)^2)",), "x^2+2*h*x+h^2"),
        # x only inside a quotient: SymPy's order stays (corpus papers.sm2025e2a)
        (("expand((x^2+a)/(b*x+c))",), "a/(b*x+c)+x/b+c^2/(b^2*(b*x+c))-c/b^2"),
        (("t^2+k",), "t^2+k"),  # no x: unchanged
    ],
)
def test_x_leads_a_sum_in_descending_powers(lines: tuple[str, ...], text: str) -> None:
    assert _text(*lines) == text
