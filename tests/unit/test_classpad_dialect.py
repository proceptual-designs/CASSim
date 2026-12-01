# Requirements traced here: FR-CPD-002, FR-PROF-001
"""The ClassPad's CAS dialect, slice 8d (SDD-16 sections 3 and 4): registered beside the
Nspire's but not the default; its numbers, words, errors, store key and solution lists."""

from decimal import Decimal

import pytest

from cassim.core.dialect import default_dialect, dialect_named
from cassim.core.session import Session
from cassim.core.settings import Angle, Calc, Domain
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.dialect.format import decimal_text
from cassim.devices.nspire.dialect import NSPIRE


def classpad() -> Session:
    return Session(dialect=CLASSPAD)


def test_the_classpad_is_registered_beside_the_nspire_which_stays_the_default() -> None:
    assert dialect_named("classpad") is CLASSPAD
    assert default_dialect() is NSPIRE


@pytest.mark.parametrize(
    ("value", "number_format", "shown"),
    [
        ("0.09132454269", "normal1", "0.09132454269"),  # digest 3.2: 10 significant digits
        ("16.666666666667", "normal1", "16.66666667"),
        ("0.001666666666667", "normal1", "1.666666667ᴇ-3"),  # below 10⁻²: exponent form
        ("0.001666666666667", "normal2", "0.001666666667"),  # Normal 2 waits until 10⁻⁹
        ("25000000000", "normal1", "2.5ᴇ+10"),  # from 10¹⁰, with the sign
        ("0.5", "normal1", "0.5"),  # no trailing point
        ("16.666666666667", "fix3", "16.667"),
        ("0.0016666", "fix3", "0.002"),
        ("16.666666666667", "sci3", "1.67ᴇ+1"),
        ("25000000000", "sci3", "2.50ᴇ+10"),
    ],
)
def test_numbers_follow_the_number_format(value: str, number_format: str, shown: str) -> None:
    assert decimal_text(Decimal(value), number_format) == shown


def test_basic_format_maps_to_the_shared_settings() -> None:
    standard = basic_format.default_settings()
    assert (standard.calc, standard.angle, standard.domain) == (
        Calc.AUTO,
        Angle.RADIAN,
        Domain.REAL,
    )
    assert standard.digits == "normal1"
    decimal = basic_format.settings({"format": "decimal", "angle": "deg", "domain": "complex"})
    assert (decimal.calc, decimal.angle, decimal.domain) == (
        Calc.APPROXIMATE,
        Angle.DEGREE,
        Domain.RECTANGULAR,
    )
    changed = basic_format.settings({"number_format": "fix2"}, base=decimal)
    assert (changed.digits, changed.angle) == ("fix2", Angle.DEGREE)  # the rest is kept


def test_solutions_are_a_list_and_none_is_no_solution() -> None:
    """Digest section 5: `{x=-2,x=3}`; `solve(abs(x)=-1,x)` is `No Solution`."""
    session = classpad()
    assert session.eval("solve(x^2-x-6=0,x)").text == "{x=-2,x=3}"
    assert session.eval("solve(abs(x)=-1,x)").text == "No Solution"
    assert Session().eval("solve(x^2-x-6=0,x)").text == "x=-2 or x=3"  # the Nspire's own


def test_the_store_key_words_and_errors_are_the_classpads() -> None:
    session = classpad()
    assert session.eval("5=>a").text == "5"  # the store key ⇒, typed =>
    assert session.eval("a+1").text == "6"
    assert session.eval("3<2").text == "FALSE"
    assert session.eval("1+").text == "Invalid Syntax"
    assert session.eval("approx(1/600)").text == "1.666666667ᴇ-3"


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("log(2,8)", "3"),  # log(base,x)
        ("diff(x^4)", "4*x^3"),  # x when no variable is given
        ("diff(x^3-5x^2+x,x,1,2)", "-7"),  # the first derivative at x=2
        ("diff(x^3-5x^2+x,x,2)", "6*x-10"),
        ("int(-2.5)", "-2"),  # int truncates
        ("intg(-2.5)", "-3"),  # intg is the floor
        ("solve(2x-7)", "{x=7/2}"),
        ("solve({2x+y=7,x-y=2},{x,y})", "{x=3,y=1}"),  # a system's solution
        ("solve(x^2-x-6<0,x)", "{-2<x<3}"),  # an inequality's stays whole
        ("fMin(x^2-4x+7,x)", "{MinValue=3,x=2}"),
        ("fMax(-x^2+6x,x,0,5)", "{MaxValue=9,x=3}"),  # with bounds
        ("re(3-4@i)", "3"),
        ("simplify(sin(x)^2+cos(x)^2)", "1"),
    ],
)
def test_the_classpads_spellings_and_argument_orders(line: str, shown: str) -> None:
    """Digest 3.4: the ClassPad's names and argument orders, over the shared catalogue."""
    assert classpad().eval(line).text == shown


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("normCDf(40,60,10,50)", 0.6826894921),  # (lo,hi,σ,μ)
        ("invNormCDf(0.95,2,10)", 13.28970725),  # (p,σ,μ)
        ("invNormCDf(0.975)", 1.959963985),  # σ=1, μ=0
        ('invNormCDf("R",0.025)', 1.959963985),  # the right tail
        ('invNormCDf("C",0.95)', 1.959963985),  # a central interval's upper bound
        ("binomialPDf(3,6,0.4)", 0.27648),  # (x,n,p)
        ("binomialCDf(0,2,8,0.3)", 0.55177381),  # (lo,hi,n,p)
        ("stdDev({3,4,4,6,7,9,10,12})", 3.226563851),  # the sample form
    ],
)
def test_the_classpads_distributions_and_statistics(line: str, value: float) -> None:
    assert float(classpad().eval(f"approx({line})").text) == pytest.approx(value, rel=1e-9)
