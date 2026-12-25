# Requirements traced here: FR-CAT-002, FR-EVAL-001
"""Vectors typed by length and direction, ▶Polar on a vector, and sin²+cos²=1."""

import pytest

from cassim.core.session import Session, same_value
from cassim.core.settings import Settings, updated


def evaluated(*lines, **settings):
    session = Session(updated(Settings(), settings))
    result = None
    for line in lines:
        result = session.eval(line)
    assert result is not None
    return result


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("[3,∠π/4,∠π/6]", "[3√(2)/4,3√(2)/4,3√(3)/2]"),  # Catalog run 9, ▶Rect
        ("[3,∠π/4,∠π/6]▶Rect", "[3√(2)/4,3√(2)/4,3√(3)/2]"),
        ("[2,∠π/3]", "[1,√(3)]"),
        ("[2,∠π/3,5]", "[1,√(3),5]"),
        ("[2;∠π/3]", "[1;√(3)]"),
        ("[2,∠π/3]+[1,1]", "[2,1+√(3)]"),
        ("dotP([2,∠π/3],[2,∠π/6])", "2√(3)"),
        ("norm([2,∠a])", "2"),
        ("angle(2∠π/3)", "π/3"),
    ],
)
def test_a_vector_typed_with_an_angle_is_its_x_and_y(line, wanted):
    got, expected = evaluated(line), evaluated(wanted)
    assert got.error is None, got.error
    assert same_value(got.value, expected.value), got.text


def test_the_angle_is_in_the_documents_unit():
    assert evaluated("[2,∠60]", angle="degree").text == "[1,√(3)]"
    assert evaluated("[2,∠60°]").text == "[1,√(3)]"


@pytest.mark.parametrize("line", ["[∠1,2]", "[1,2;∠3,4]", "[∠1,∠2]", "[1,2,∠3]", "[1,∠2,3,4]"])
def test_angles_only_where_a_vector_has_them(line):
    assert evaluated(line).error == "Data type"


def test_polar_shows_a_plane_vector_by_its_length_and_direction():
    assert evaluated("[1,1]▶Polar").text == "[√(2) ∠π/4]"
    assert evaluated("[1;1]▶Polar").text == "[√(2);∠π/4]"
    assert evaluated("[1,1]▶Polar", angle="degree").text == "[√(2) ∠45]"
    assert evaluated("[0,0]▶Polar").text == "[0 ∠R▶Pθ(0,0)]"
    assert evaluated("[x,y]▶Polar").text == "[√(x^2+y^2) ∠π*sign(y)/2-tan⁻¹(x/y)]"
    assert evaluated("[10,∠200]▶Polar", angle="degree").text.startswith("[10 ∠")
    assert evaluated("[1,2,3]▶Polar").error == "Dimension mismatch"  # the guide: two parts


def test_polar_changes_only_how_the_vector_is_shown():
    assert evaluated("[1,1]▶Polar", "ans+[1,2]").text == "[2,3]"
    assert evaluated("v:=[1,1]▶Polar", "2*v-[1,0]").text == "[1,2]"
    assert evaluated("[1,1,1]▶Sphere", "norm(ans)").text == "√(3)"
    assert evaluated("[1,1,1]▶Cylind", "dotP(ans,[1,2,3])").text == "6"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("[1,√(3)]▶Polar", "[2. ∠1.0471976]"),
        ("[1,1,1]▶Sphere", "[1.7320508 ∠0.78539816 ∠0.95531662]"),
        ("[1,1,1]▶Cylind", "[1.4142136 ∠0.78539816 1.]"),
        ("(1+@i)▶Polar", "ⅇ^(ⅈ*0.78539816)*1.4142136"),
        ("{1+@i,2}▶Polar", "{ⅇ^(ⅈ*0.78539816)*1.4142136,2.}"),
    ],
)
def test_ctrl_enter_keeps_the_form_with_decimals(line, wanted):
    """It gave "Data type" for a vector, and a+bi for a complex number."""
    assert Session().eval(line, approximate=True).text == wanted


def test_a_direction_with_no_exact_value_is_from_the_y_axis():
    """Catalog run 9: `[1,2,3]▶Sphere` has the azimuth π/2-tan⁻¹(1/2)."""
    assert "tan⁻¹(1/2)" in evaluated("[1,2,3]▶Sphere").text
    assert "tan⁻¹(3/4)" in evaluated("[3,4]▶Polar").text


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("sin(x)^2+cos(x)^2", "1"),  # corpus m4.trig.inverse-and-solve, from the emulator
        ("3*sin(2x)^2+3*cos(2x)^2+x", "x+3"),
        ("a*sin(x)^2+a*cos(x)^2", "a"),
        ("√(4*sin(t)^2+4*cos(t)^2)", "2"),
    ],
)
def test_the_squares_of_a_sine_and_cosine_make_one(line, wanted):
    assert evaluated(line).text == wanted


@pytest.mark.parametrize("line", ["1-cos(x)^2", "sin(x)^2+cos(y)^2", "2*sin(x)^2+cos(x)^2"])
def test_other_squares_are_left(line):
    text = evaluated(line).text
    assert "cos" in text
    assert "^2" in text
