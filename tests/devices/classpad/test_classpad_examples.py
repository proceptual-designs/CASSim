"""Casio's ClassPad II Examples booklet as test cases (FR-CPD-001, FR-GRAPH-002, FR-GRAPH-003).

Each case is a numbered example of the booklet (`0201` = chapter 2, example 1), with the
booklet's result, written in CASSim's text form. The notes, with every example and which
results need an emulator check, are `docs/design/reference/classpad/cp-examples-notes.md` in
the evidence repository. Expected values are the booklet's (hand-checked where the notes say
so); none is emulator-verified. Cases CASSim does not pass yet are `xfail(strict=True)`.
"""

from __future__ import annotations

import asyncio
import math

import pytest

from cassim.device.engine import LocalEngine
from cassim.devices.classpad import gsolve
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW
from cassim.devices.classpad.main import Calculator, MainArea
from cassim.devices.classpad.number_table import TableInput, columns

STANDARD, DECIMAL, COMPLEX = "standard", "decimal", "complex"


def results(lines: tuple[str, ...], mode: str = STANDARD) -> list[tuple[str, str]]:
    """Each line's result (or error) in a new Main, in the booklet's mode."""

    async def run() -> list[tuple[str, str]]:
        area, calc = MainArea(), Calculator(LocalEngine(CLASSPAD))
        if mode == DECIMAL:
            calc.settings = basic_format.toggled(calc.settings, "format")
        elif mode == COMPLEX:
            calc.settings = basic_format.toggled(calc.settings, "domain")
        for line in lines:
            await area.submit(line, calc)
        return [(pair.text, pair.error or "") for pair in area.pairs]

    return asyncio.run(run())


def last(lines: tuple[str, ...], mode: str = STANDARD) -> str:
    return results(lines, mode)[-1][0]


def gap(reason: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(strict=True, reason=f"not built yet: {reason}")


# ---- Main (booklet chapter 2) ------------------------------------------------------------

MAIN = [
    # id, lines, mode, the last line's result
    ("0201", ("56*(-12)/(-2.5)",), DECIMAL, "268.8"),
    ("0201b", ("2+3*(4+5)",), STANDARD, "29"),
    ("0201c", ("6/(4*5)",), DECIMAL, "0.3"),
    ("0202", ("2.54@E3",), STANDARD, "2540"),
    ("0202b", ("1600@E-4",), DECIMAL, "0.16"),
    ("0203", ("123+456", "789-ans", "/7"), STANDARD, "30"),
    ("0204", ("x:=123",), STANDARD, "123"),
    ("0205", ("100/6",), STANDARD, "50/3"),
    ("0205b", ("100/6",), DECIMAL, "16.66666667"),
    ("0206", ("√(2)+2",), DECIMAL, "3.414213562"),
    ("0207", ("solve(x^3-x^2+x-1=0,x)",), STANDARD, "{x=1}"),
    ("0208", ("x^2+2x+3x+6",), STANDARD, "x^2+5*x+6"),
    ("0208b", ("expand((x+1)^2)",), STANDARD, "x^2+2*x+1"),
    ("0208c", ("1=>x", "x+1"), STANDARD, "2"),
    ("0214", ("{1,2,3}=>lista", "lista[2]"), STANDARD, "2"),
    ("0216", ("{1,2,3}=>lista", "5=>lista[2]", "lista"), STANDARD, "{1,5,3}"),
    ("0216b", ("{1,2,3}", "ans[2]"), STANDARD, "2"),
    ("0217", ("{41,65,22}=>list3", "list3*{6,0,4}"), STANDARD, "{246,0,88}"),
    ("0223", ("[[1,1][2,1]]+[[2,3][2,1]]",), STANDARD, "[[3,4][4,2]]"),
    ("0224", ("[[1,1][2,1]]*[[2,3][2,1]]",), STANDARD, "[[4,4][6,7]]"),
    ("0225", ("[[1,2][3,4]]*5",), STANDARD, "[[5,10][15,20]]"),
    ("0226", ("[[1,2][3,4]]^3",), STANDARD, "[[37,54][81,118]]"),
    ("0234", ("solve([[1][2][3]]+s*[[4][5][6]]=[[5][7][9]],s)",), STANDARD, "{s=1}"),
    ("0234b", ("solve([[1][2][3]]+s*[[4][5][6]]=[[5][7][8]],s)",), STANDARD, "No Solution"),
    ("0235", ("factor(x^3-3x^2+3x-1)",), STANDARD, "(x-1)^3"),
    ("0236", ("∫(x^2+2x,x,1,2)",), STANDARD, "16/3"),
    (
        "0237",
        ("diff(sin(x),x)*cos(x)+sin(x)*diff(cos(x),x)",),
        STANDARD,
        "-sin(x)^2+cos(x)^2",
    ),
    ("0603", ("Σ(n^2+2n-1,n,2,10)",), STANDARD, "483"),
    ("0602", ("rSolve(a(n+1)=a(n)+2,a(1)=1)",), STANDARD, "{a(n)=2*n-1}"),
    ("0710", ("normCDf(-∞,36,2,35)",), STANDARD, "0.6914624613"),
    ("0711", ('invNormCDf("L",0.7,2,35)',), STANDARD, "36.04880103"),
    # Not built yet, or not as the ClassPad does it:
    pytest.param(
        "0207b",
        ("ⅈ+2ⅈ",),
        STANDARD,
        "Non-Real in Calc",
        marks=gap("Real mode gives 3·ⅈ, not the Non-Real error"),
    ),
    pytest.param(
        "0207c",
        ("(1+√(3)ⅈ)*∠(2,45°)",),
        COMPLEX,
        "∠(4,105)",
        marks=gap("polar entry ∠(r,θ)"),
    ),
    pytest.param("0210", ("delta(-2)",), STANDARD, "0", marks=gap("delta stays unevaluated")),
    pytest.param(
        "0212", ("heaviside(0)",), STANDARD, "1/2", marks=gap("heaviside stays unevaluated")
    ),
    pytest.param(
        "0212b",
        ("diff(heaviside(x),x)",),
        STANDARD,
        "δ(x)",
        marks=gap("shows SymPy's Derivative(heaviside(x), x)"),
    ),
    pytest.param("0213", ("gamma(3)",), STANDARD, "2", marks=gap("gamma stays unevaluated")),
    pytest.param(
        "0213b", ("gamma(1.5)",), STANDARD, "√(π)/2", marks=gap("gamma stays unevaluated")
    ),
    pytest.param(
        "0218",
        ("{10,20,30}=>{x,y,z}", "y"),
        STANDARD,
        "20",
        marks=gap("storing a list into a list of variables"),
    ),
    pytest.param(
        "0220",
        ("[[1,2][3,4]]=>mat1", "mat1[2,1]"),
        STANDARD,
        "3",
        marks=gap("matrix element mat1[2,1]"),
    ),
    pytest.param(
        "0221",
        ("[[1,2][3,4]]=>mat1", "5=>mat1[1,2]", "mat1"),
        STANDARD,
        "[[1,5][3,4]]",
        marks=gap("storing into a matrix element"),
    ),
    pytest.param(
        "0233",
        ("baseConvert(579,15,12)",),
        STANDARD,
        "873",
        marks=gap("baseConvert stays unevaluated"),
    ),
    pytest.param(
        "0709",
        ("normPDf(37.5,2,35)",),
        STANDARD,
        "0.09132454269",
        marks=gap("normPDf reads (x, μ, σ), not the ClassPad's (x, σ, μ)"),
    ),
    pytest.param(
        "0712",
        ("poissPDf(10,6)",),
        STANDARD,
        "0.04130309341",
        marks=gap("poissPDf swaps x and λ"),
    ),
    pytest.param(
        "0713",
        ("poissCDf(2,3,2.26)",),
        STANDARD,
        "0.4672462",
        marks=gap("poissCDf(lower, upper, λ) gives a Domain error"),
    ),
    pytest.param(
        "0714",
        ("invPoissonCDf(0.8074,2.26)",),
        STANDARD,
        "3",
        marks=gap("invPoissonCDf stays unevaluated"),
    ),
    pytest.param(
        "1212",
        ("dayCount(7,4,1976,7,4,2013)",),
        STANDARD,
        "13514",
        marks=gap("dayCount stays unevaluated (Financial, release 2)"),
    ),
]


@pytest.mark.parametrize(("example", "lines", "mode", "expected"), MAIN)
def test_main_gives_the_booklets_result(
    example: str, lines: tuple[str, ...], mode: str, expected: str
) -> None:
    text, error = results(lines, mode)[-1]
    assert (error or text) == expected, example


def test_0203_ans_follows_each_line() -> None:
    assert [text for text, _ in results(("123+456", "789-ans", "/7"))] == ["579", "210", "30"]


def test_0207_complex_mode_finds_every_root() -> None:
    """The booklet lists {x=−i,x=i,x=1}; CASSim's order differs, so compare as sets."""
    text = last(("solve(x^3-x^2+x-1=0,x)",), COMPLEX)
    assert set(text.strip("{}").split(",")) == {"x=1", "x=-ⅈ", "x=ⅈ"}
    assert last(("ⅈ+2ⅈ",), COMPLEX) == "3*ⅈ"


def test_0209_an_edited_entry_recalculates_those_below() -> None:
    async def run() -> list[str]:
        area, calc = MainArea(), Calculator(LocalEngine(CLASSPAD))
        for line in ("7+5", "ans*2", "ans+6"):
            await area.submit(line, calc)
        await area.edit(1, "ans*3", calc)
        return [pair.text for pair in area.pairs]

    assert asyncio.run(run()) == ["12", "36", "42"]


# ---- Graph & Table (booklet chapter 3) ----------------------------------------------------


def test_0302_and_0303_the_number_tables() -> None:
    table = columns(TableInput(-4.9, 7.1, 2), [("y1", lambda x: 3 * math.log10(x + 5))])
    # 7.1 is a row too; the booklet's screen shows the first six
    assert table[0].values == pytest.approx((-4.9, -2.9, -0.9, 1.1, 3.1, 5.1, 7.1))
    assert table[1].values[:6] == pytest.approx(
        (-3, 0.9667, 1.8384, 2.3560, 2.7255, 3.0130), abs=5e-5
    )
    assert table[1].values[4] == pytest.approx(2.725455056636)  # the foot line at x = 3.1
    cubic = columns(TableInput(0, 1, 0.2), [("y1", lambda x: x**3 - 3 * x)])
    assert cubic[1].values == pytest.approx((0, -0.592, -1.136, -1.584, -1.888, -2))


def test_0307_intersection_left_to_right() -> None:
    found = gsolve.solve("intersection", lambda x: x + 1, DEFAULT_WINDOW, other=lambda x: x * x)
    assert [(f.x, f.y) for f in found] == [
        pytest.approx((-0.618034, 0.381966), abs=5e-7),
        pytest.approx((1.618034, 2.618034), abs=5e-7),
    ]
    assert gsolve.readout("intersection", found[0]) == "xc=-0.6180339887   yc=0.3819660113"


def cubic(x: float) -> float:
    return x * (x + 2) * (x - 2)


def test_0308_y_cal_and_x_cal() -> None:
    (point,) = gsolve.solve("y_cal", cubic, DEFAULT_WINDOW, given=(0.5,))
    assert (point.x, point.y) == pytest.approx((0.5, -1.875))
    first = gsolve.solve("x_cal", cubic, DEFAULT_WINDOW, given=(2.2,))[0]
    assert (first.x, first.y) == pytest.approx((-1.627284, 2.2), abs=5e-7)


def test_0309_the_integral_from_1_to_2() -> None:
    (area,) = gsolve.solve("integral", cubic, DEFAULT_WINDOW, given=(1.0, 2.0))
    assert area.value == pytest.approx(-2.25)
    assert gsolve.readout("integral", area) == "∫dx=-2.25"


def test_0310_the_inflection_of_x_cubed_minus_1() -> None:
    (bend,) = gsolve.solve("inflection", lambda x: x**3 - 1, DEFAULT_WINDOW)
    assert (bend.x, bend.y) == pytest.approx((0, -1), abs=1e-5)


@gap("G-Solve π∫f(x)²dx (volume of revolution)")
def test_0311_the_volume_of_revolution() -> None:
    (solid,) = gsolve.solve("volume", lambda x: x * x - x - 2, DEFAULT_WINDOW, given=(1.0, 2.0))
    assert solid.value == pytest.approx(5.34070751)  # 1.7π
