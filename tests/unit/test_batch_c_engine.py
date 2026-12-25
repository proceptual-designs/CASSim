"""Engine faults the review of batch 2026-12-24c found (FR-EVAL-001, FR-EVAL-002, FR-CALC-007)."""

import pytest

from cassim.core.session import Session
from cassim.core.settings import Settings, updated

DEGREE = {"angle": "degree"}
SPHERICAL = {"vector": "spherical"}


def _session(settings: dict[str, str]) -> Session:
    return Session(updated(Settings(), settings))


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("integral(1,x,0,sin(a))", "sin(a)"),
        ("tangentLine(x^2,x,sin(a))", "2*x*sin(a)-(sin(a))^2"),
        ("limit(x+1,x,cos(a))", "cos(a)+1"),
        ("sumSeq(k,k,1,1)*sin(a)", "sin(a)"),
        ("taylor(x^2,x,1,sin(a))", "2*x*sin(a)-(sin(a))^2"),
        ("avgRC(x^2,x=sin(a),1)", "2*sin(a)+1"),
    ],
)
def test_trig_in_a_bound_or_point_keeps_its_unit(typed: str, shown: str) -> None:
    session = _session(DEGREE)
    got, wanted = session.eval(typed), session.eval(shown)
    assert got.error is None
    assert session.eval(f"expand(({typed})-({shown}))").text == "0", (got.text, wanted.text)


def test_a_variables_own_trig_value_keeps_its_unit() -> None:
    session = _session(DEGREE)
    session.eval("g(x):=derivative(x^2,x)")
    assert session.eval("g(sin(a))").text == "2*sin(a)"


def test_trig_expands_and_collects_in_degrees_as_in_radians() -> None:
    degrees, radians = _session(DEGREE), _session({})
    for typed in ("tExpand(cos(2*x))", "tExpand(sin(3*x))", "tCollect(sin(x)*cos(x)+cos(20))"):
        assert degrees.eval(typed).text == radians.eval(typed).text != typed, typed
    assert (
        degrees.eval("tExpand(sin(x+20)+cos(20))-cos(20)").text == "sin(x)*cos(20)+sin(20)*cos(x)"
    )
    assert degrees.eval("tExpand(sin(x+180))").text == "-sin(x)"


def test_an_exact_system_keeps_to_its_condition() -> None:
    session = _session({})
    assert session.eval("solve({x^2=y,y=4},{x,y})|x<0").text == "x=-2 and y=4"
    assert session.eval("solve({x^2=y,y=4},{x,y})|x>5").text == "false"
    assert "or" in session.eval("solve({x^2=y,y=a},{x,y})|a>0").text


def test_texpand_with_a_number_in_the_angle() -> None:
    session = _session(DEGREE)
    assert session.eval("tExpand(sin(x+30))-(sin(x)*cos(30)+cos(x)*sin(30))").text == "0"
    assert "π" not in session.eval("tExpand(sin(x+30))").text
    assert "π" not in session.eval("tExpand(cos(x+45))").text


@pytest.mark.parametrize(
    ("typed", "root"),
    [("nSolve(√(x)=x-1,x)", 2.618034), ("nSolve(ln(x)=1,x)", 2.718282)],
)
def test_nsolve_through_complex_numbers(typed: str, root: float) -> None:
    assert float(_session({}).eval(typed).text) == pytest.approx(root, abs=1e-5)


def test_nsolve_with_no_real_root() -> None:
    assert _session({}).eval("nSolve(x^x=-0.5,x)").error == "No solution found"


def test_a_system_solved_in_decimals_keeps_to_its_condition() -> None:
    session = _session({})
    assert session.eval("solve({y=x^2,cos(x)=y},{x,y})|x<0").text.startswith("x=-0.82413")
    assert session.eval("solve({y=x^2,cos(x)=y},{x,y})|x>0").text.startswith("x=0.82413")
    assert session.eval("solve({sin(x)=y,cos(y)=x},{x,y})|x<0").error is not None


def test_a_derivative_before_a_bracketed_power() -> None:
    session, other = _session({}), _session({})
    assert (
        session.eval("deSolve(y'(x+1)^2=1,x,y)").text
        == other.eval("deSolve(y'*(x+1)^2=1,x,y)").text
        != ""
    )
    solved = _session({}).eval("deSolve(y''=y and y(0)=1 and y'(0)=2,x,y)")
    assert solved.error is None
    assert "c1" not in solved.text


def test_rect_shows_components_whatever_the_vector_format() -> None:
    session = _session(SPHERICAL)
    assert session.eval("[1,2,3]▶Rect").text == "[1,2,3]"
    assert session.eval("[1;2;3]▶Rect").text == _session({}).eval("[1;2;3]").text
    assert session.eval("[1,2,3]▶Rect").latex == _session({}).eval("[1,2,3]").latex
    assert "∠" in session.eval("[1,2,3]").text
    assert session.eval("v:=[1,2,3]▶Rect").text == "[1,2,3]"
    assert session.eval("dotP(v,v)").text == "14"  # and it is still a vector
    assert session.eval("(v+[1,1,1])▶Rect").text == "[2,3,4]"
    assert "∠" in session.eval("[1,2,3]▶Cylind").text


@pytest.mark.parametrize("vector", ["spherical", "cylindrical"])
def test_a_vector_with_no_angle_is_never_undef(vector: str) -> None:
    session = _session({"vector": vector})
    for typed in ("crossP([1,0,0],[0,1,0])", "[0,0]", "[0,0,0]", "[0,0,-2]", "[0,0,1]▶Sphere"):
        assert "undef" not in session.eval(typed).text, typed
    assert session.eval("[0,0]").text == "[0 ∠R▶Pθ(0,0)]"  # run 13, AS23
