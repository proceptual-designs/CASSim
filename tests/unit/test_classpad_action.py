"""The ClassPad's Action menu commands of `dialect.action` (FR-CPD-003, FR-CALC-001), against
what ClassPad check 6 recorded on the emulator (rows AU1 to AU21, AP38 of the evidence
repository's `classpad-check6-results.md`)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from cassim.core.session import Session
from cassim.core.settings import Angle, Domain
from cassim.devices.classpad import menus
from cassim.devices.classpad.dialect import CLASSPAD


def shown(*lines: str, domain: Domain = Domain.REAL, angle: Angle = Angle.RADIAN) -> str:
    session = Session(dialect=CLASSPAD)
    session.settings = replace(session.settings, domain=domain, angle=angle)
    result = None
    for line in lines:
        result = session.eval(line)
    assert result is not None
    return result.error or result.text


@pytest.mark.parametrize(
    ("line", "text"),
    [
        # Transformation, Calculation (AU1 to AU5)
        ("rFactor(x^2-3)", "(x+√3)*(x-√3)"),
        ("rFactor(x^4-4)", "(x^2+2)*(x+√2)*(x-√2)"),
        ("factorOut(6x^2+4x,2x)", "2*x*(3*x+2)"),
        ("collect(a*x+b*x+x^2,x)", "x^2+x*(a+b)"),  # the device: x^2+(a+b)*x
        ("expToTrig(@e^(@i*x))", "Non-Real in Calc"),
        ("trigToExp(cos(x))", "Non-Real in Calc"),
        ("toDMS(12.5125)", "12°30'45\""),
        ("denominator(x/(2x+4))", "2*x+4"),
        ("numerator(x/(2x+4))", "x"),
        ("numerator(1/x+1/y)", "x+y"),
        ("denominator(6/4)", "2"),
        ("rangeAppoint({1,2,3,4,5},2,4)", "{2,3,4}"),
        ("rangeAppoint(x^2,1,5)", "{x^2}"),
        # List ▸ Statistics (AU6, AU7)
        ("mode({1,2,2,3,3})", "{2,3}"),
        ("mode({1,2,3})", "{1,2,3}"),
        ("Q₁({1,4,9,16,25,36,49,64})", "13/2"),
        ("Q₃({1,4,9,16,25,36,49,64})", "85/2"),
        ("Q₁({1,2,3,4,5})", "3/2"),
        ("percentile({1,4,9,16,25},40)", "7"),
        ("percentile({1,4,9,16,25},50)", "9"),
        ("percentile({1,4,9,16,25},0)", "1"),
        ("percentile({1,4,9,16,25},100)", "25"),
        # List ▸ Calculation and Create (AU8 to AU10)
        ("prod({2,3,4})", "24"),
        ("prod({2,3},{2,1})", "12"),
        ("cuml({1,2,3})", "{1,3,6}"),
        ("⊿list({1,4,9})", "{3,5}"),
        ("percent({1,2,5})", "{25/2,25,125/2}"),
        ("sequence({1,4,9,16})", "x^2"),
        ("sequence({1,2,3},{2,4,8},x)", "x^2-x+2"),
        ("sumSeq({1,4,9,16})", "x^3/3+x^2/2+x/6"),
        ("fill(3,4)", "{3,3,3,3}"),
        ("fill({5,6},{2,3})", "{5,5,6,6,6}"),
        ("fill(7,2,3)", "[[7,7,7][7,7,7]]"),
        ("subList({1,2,3,4,5},2,4)", "{2,3,4}"),
        ("shift({1,2,3,4})", "{Undefined,1,2,3}"),
        ("shift({1,2,3,4},2)", "{3,4,Undefined,Undefined}"),
        ("rotate({1,2,3,4})", "{4,1,2,3}"),
        ("rotate({1,2,3,4},1)", "{2,3,4,1}"),
        # Matrix and Vector (AU11, AU14)
        ("listToMat({1,2},{3,4})", "[[1,3][2,4]]"),
        ("matToList([[1,2][3,4]],2)", "{2,4}"),
        ("ident(3)", "[[1,0,0][0,1,0][0,0,1]]"),
        ("rank([[1,2][2,4]])", "1"),
        ("swap([[1,2][3,4]],1,2)", "[[3,4][1,2]]"),
        ("toRect([2,∠(π/3)])", "[1,√3]"),
        ("toPol([1,1])", "[√2 ∠(π/4)]"),
        ("toSph([1,1,1])", "[√3 ∠(π/4) ∠(cos⁻¹(√3/3))]"),
        ("toCyl([1,1,1])", "[√2 ∠(π/4) 1]"),
        ("toPol([1,1],2)", "π/4"),
        # Equation/Inequality and Assistant (AU16, AU17)
        ("rewrite(x^2=3x+1)", "x^2-3*x-1=0"),
        ("exchange(3>5x-2)", "5*x-2<3"),
        ("eliminate(x+y=3,y,x-y=1)", "2*x-1=3"),
        ("andConnect(x>1,x<3)", "1<x<3"),
        ("getRight(y=2x+1)", "2*x+1"),
        ("getLeft(y=2x+1)", "y"),
        ("arrange(x+3+2x)", "3*x+3"),
        ("invert(y=2x+1)", "x=2*y+1"),
        ("invert(x^2)", "y^2"),
        # Advanced (AU19, AP38)
        ("laplace(sin(2t),t,s)", "2/(s^2+4)"),
        ("invLaplace(1/(s^2+1),s,t)", "sin(t)"),
        ("heaviside(-1)", "0"),
        ("heaviside(0)", "1/2"),
        ("heaviside(x)", "heaviside(x)"),
        ("delta(-2)", "0"),
        # Distribution (AU20, AU21)
        ("chiPDf(3,4)", "0.1673476201"),
        ("chiCDf(0,3,4)", "0.4421745996"),
        ("approx(geoPDf(3,0.2))", "0.128"),
        ("approx(geoCDf(1,3,0.2))", "0.488"),
        ("approx(hypergeoPDf(2,5,10,40))", "0.2776561987"),
        ("approx(hypergeoCDf(0,2,5,10,40))", "0.9107123318"),
        ("invTCDf(0.95,8)", "-1.859548038"),
        ("invChiCDf(0.95,4)", "0.7107230214"),
        ("invFCDf(0.95,3,10)", "0.1138235943"),
        ("invBinomialCDf(0.6,10,0.4)", "4"),
        ("invGeoCDf(0.5,0.2)", "4"),
        ("invHypergeoCDf(0.5,5,10,40)", "1"),
    ],
)
def test_the_commands_give_the_devices_results(line: str, text: str) -> None:
    assert shown(line) == text


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("expToTrig(@e^(@i*x))", "ⅈ*sin(x)+cos(x)"),  # the device: cos(x)+sin(x)·ⅈ
        ("trigToExp(cos(x))", "(ⅇ^(ⅈ*x)+ⅇ^(-ⅈ*x))/2"),
        ("compToRect(2*@e^(π/3*@i))", "1+√3*ⅈ"),  # the device leaves 2·(1/2+√3·ⅈ/2)
        ("invFourier(delta(w),w,x)", "1/(2*π)"),
        ("FFT({1,2,3,4})", "{10,-2+2*ⅈ,-2,-2-2*ⅈ}"),
        ("IFFT({10,-2+2*@i,-2,-2-2*@i})", "{1,2,3,4}"),
        ("invFourier(fourier(cos(x),x,w),w,x)", "cos(x)"),
        ("invFourier(fourier(@e^(-x^2),x,w),w,x)", "ⅇ^(-x^2)"),
    ],
)
def test_the_commands_in_cplx(line: str, text: str) -> None:
    """AU2, AU15 and AU19: the answers with ⅈ in them need the Cplx setting."""
    assert shown(line, domain=Domain.RECTANGULAR) == text


def test_lu_and_qr_store_their_parts() -> None:
    """AU12: `done`, the parts exact and l's diagonal ones."""
    lu, qr = "LU([[4,3][6,3]],l,u)", "QR([[1,2][3,4]],q,r)"
    assert shown(lu) == shown(qr) == "done"
    assert shown(lu, "l") == "[[1,0][3/2,1]]"
    assert shown(lu, "u") == "[[4,3][0,-3/2]]"
    assert shown(qr, "q") == "[[√10/10,3*√10/10][3*√10/10,-√10/10]]"
    assert shown(qr, "r") == "[[√10,7*√10/5][0,√10/5]]"


def test_degrees() -> None:
    """`toDMS` takes degrees in either angle unit (AU3); a vector's angles follow the unit."""
    assert shown("toDMS(12.5125)", angle=Angle.DEGREE) == "12°30'45\""
    assert shown("toRect([2,∠60])", angle=Angle.DEGREE) == "[1,√3]"
    assert shown("toPol([1,1],2)", angle=Angle.DEGREE) == "45"


def test_spherical_and_cylindrical_vectors_come_back() -> None:
    assert shown("toRect([2,∠(π/2),5])") == "[0,2,5]"
    assert shown("toRect([2,∠(π/2),∠(π/6)])") == "[0,1,√3]"


@pytest.mark.parametrize(
    "line",
    [
        "getRight(x+1)", "eliminate(x+y=3,y,x=1)", "subList({1,2},3)", "factorOut(x,0)",
        "listToMat({1,2},{3})", "matToList([[1,2]],3)", "percentile({1,2},101)", "percent({1,-1})",
        "mode({x,1})", "toPol([1,2,3])", "LU([[0,1][1,0]],l,u)", "LU([[1,2][3,4]],1,2)",
        "QR([[1,2][2,4]],q,r)", "geoPDf(3,2)", "invTCDf(2,8)", "hypergeoPDf(1,50,10,40)",
        "fill(1,10^9)", "sequence({1,1},{2,3})",
    ],
)  # fmt: skip
def test_arguments_that_will_not_do_are_errors(line: str) -> None:
    session = Session(dialect=CLASSPAD)
    assert session.eval(line).error is not None


def test_every_dialog_makes_an_entry_that_works() -> None:
    """An Interactive item that needs more than an expression asks for the rest."""
    wizard = menus.dialog("eliminate", "x+y=3")
    assert wizard is not None
    values = {"expression": "x+y=3", "box1": "y", "box2": "x-y=1"}
    assert menus.built(wizard, values) == "eliminate(x+y=3,y,x-y=1)"
    assert wizard.problems({**values, "box2": ""})
    wizard = menus.dialog("invTCDf", "")
    assert wizard is not None
    assert menus.built(wizard, {"box1": "0.95", "box2": "8"}) == "invTCDf(0.95,8)"
    assert menus.dialog("rFactor", "x^2-3") is None  # the expression is all it needs


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("rFactor(x^2-3=0)", "(x+√3)*(x-√3)=0"),
        ("collect(a*x+b*x=x+a*x)", "x*(a+b)=x*(a+1)"),
        ("factorOut(6x^2+4x=2x,2x)", "2*x*(3*x+2)=2*x"),
        ("numerator(x/2=y/3)", "Wrong Argument Type"),
        ("denominator(x/2=y/3)", "Wrong Argument Type"),
    ],
)
def test_an_equation_in_the_transformation_commands(line: str, text: str) -> None:
    """Review of the 2026-12-25 batch: each was an Internal error."""
    assert shown(line) == text
