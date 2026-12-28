# Requirements traced here: FR-CALC-001, FR-CAT-002, FR-PROG-001
"""Answers corrected from emulator check 6, run 14 (the evidence repository), by its row IDs."""

import pytest

from cassim.core import errors
from cassim.core.session import Session

PIECES = "Define g(x)=Func:If x<0 Then:Return -x:Else:Return x^2:EndIf:EndFunc"


def last(*lines: str):
    session = Session()
    found = [session.eval(line) for line in lines]
    return found[-1]


@pytest.mark.parametrize(
    ("line", "wanted", "warned"),
    [
        # CE1, where CASSim differs from the device: a number and its unit are one quantity
        ("1_km/1_mi", "0.62137119", True),
        ("100_km/2_hr", "13.888889*_m/_s", True),
        ("1/2_m", "0.5/_m", True),
        ("1_km/(1_mi)", "0.62137119", False),
        ("(1/2)_m", "0.5*_m", False),
        ("1/2*_m", "0.5*_m", False),
        ("60_km/_hr", "16.666667*_m/_s", False),
        ("2_m^2", "2.*_m^2", False),
        ("2^3_m", "8.*_m", False),
        ("-3_m", "-3.*_m", False),
    ],
)
def test_a_unit_belongs_to_its_number(line: str, wanted: str, warned: bool) -> None:
    found = last(line)
    assert found.text == wanted
    assert (errors.UNIT_WITH_NUMBER in found.warnings) is warned


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("20_°C▶_°F", "68.*_°F"),  # BQ4
        ("0_°C▶_°F", "32.*_°F"),
        ("1_yr▶_day", "365.2422*_day"),  # BQ3
        ("√([4,1;1,9])", "[1.9899069,0.20067476;0.20067476,2.9932807]"),  # BL14
        ("2.*[1,2;3,4]", "[2.,4.;6.,8.]"),
        ("1-cos(x)^2", "sin(x)^2"),  # BO4
        ("cos(t)^2-1", "-sin(t)^2"),
        ("cos(x)^2▶sin", "1-sin(x)^2"),  # run 12: a conversion's answer stays
        ("x≥1 and x≤1", "x=1"),  # BR3
        ("x>1 and x≤1", "false"),
        ("[true,false] and [true,true]", "[true,false]"),  # BR4
        ("[true,false] or true", "[true,true]"),
        ("2/[1,2;3,4]", "Data type"),  # BL2
    ],
)
def test_as_on_the_emulator(line: str, wanted: str) -> None:
    assert last(line).text == wanted


def test_a_point_before_a_power_is_the_numbers() -> None:
    """BL14: `2.^m` is a power of the matrix, and the entry is told why."""
    found = last("2.^[1,2;3,4]")
    assert found.text == "[10.482739,14.151879;21.227818,31.710558]"
    assert found.warnings == (errors.POINT_OF_NUMBER,)
    assert last("(2).^[1,2;3,4]").text == "[2,4;8,16]"


def test_a_number_added_to_a_matrix_is_explained() -> None:
    """BL1"""
    assert last("[1,2;3,4]+1").warnings == (errors.ADDED_TO_DIAGONAL,)
    assert not last("[1,2;3,4].+1").warnings
    assert not last("[1,2;3,4]+[1,1;1,1]").warnings


def test_a_unit_in_other_capitals_is_suggested() -> None:
    """BQ7: the device takes `_Km` for `_km`; CASSim asks, as `_Mg` is not `_mg`."""
    (warning,) = last("5_Km").warnings
    assert "_km" in warning
    assert not last("5_foo").warnings


def test_a_tall_matrix_has_a_q_of_its_own_width() -> None:
    """BL6"""
    lines = ("QR [1,1;1,1;0,1],q,r",)
    assert last(*lines, "q").text == "[√(2)/2,0;√(2)/2,0;0,1]"
    assert last(*lines, "r").text == "[√(2),√(2);0,1]"


def test_a_function_with_a_test_is_integrated() -> None:
    """BT3"""
    assert last(PIECES, "∫(g(x),x,0,1)").text == "0.33333333"
    assert last(PIECES, "∫(g(x),x,-1,2)").text == "3.1666667"
    assert last(PIECES, "derivative(g(x),x)").text == "derivative(g(x),x)"
    assert last(PIECES, "g(a)").error is not None


@pytest.mark.parametrize("body", ["Func:Return x+1:EndFunc", "Prgm:Disp 1:EndPrgm"])
def test_only_define_takes_a_function_of_several_lines(body: str) -> None:
    """CC0: the device refuses `:=`; the error says what to type."""
    refused = last(f"g(x):={body}")
    assert refused.error == "Syntax error"
    assert "Define g(x)=" in refused.hint
    assert last(f"Define g(x)={body}").text == "Done"
    assert last("g(x):=x+1", "g(2)").text == "3"


def test_a_file_saved_with_one_still_opens() -> None:
    session = Session()
    assert session.reopen("g(x):=Func:Return x+1:EndFunc").text == "Done"
    assert session.eval("g(2)").text == "3"
    (row,) = session.variables()
    assert Session().eval(row.source).text == "Done"  # what undoing a delete types


@pytest.mark.parametrize("word", ["Exit", "Cycle"])
def test_leaving_a_loop_outside_one_is_an_error(word: str) -> None:
    """BT9"""
    assert last(word).error is not None
