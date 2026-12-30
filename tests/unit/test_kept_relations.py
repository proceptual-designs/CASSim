# Requirements traced here: FR-CAT-001, FR-VAR-001
"""Functions of equations, and inequalities that the Nspire leaves as they were typed (emulator
check 6, run 15: rows CO1 and CO3; the review of 2026-12-30)."""

import pytest

from cassim.core.session import Session


@pytest.mark.parametrize(
    ("typed", "plain"), [("√(x=-4)", "√(-4)"), ("ln(x=-1)", "ln(-1)"), ("sin⁻¹(x=2)", "sin⁻¹(2)")]
)
def test_in_real_mode_a_function_of_an_equation_has_no_complex_answer(
    typed: str, plain: str
) -> None:
    session = Session()
    assert session.eval(plain).error is not None
    assert session.eval(typed).error == session.eval(plain).error
    assert session.eval("√(x=4)").text == "√(x)=2"


@pytest.mark.parametrize("typed", ["(x<2)*a", "(x<2)^a", "a*(x<2)"])
def test_a_stored_one_follows_its_variables(typed: str) -> None:
    session = Session()
    session.eval(f"c:={typed}")
    assert session.eval("c").text == session.eval(typed).text
    assert session.eval("c|a=2").text == session.eval(f"{typed}|a=2").text
    assert session.eval("c|a=2").error is None
    session.eval("a:=3")
    assert session.eval("c").text == session.eval(typed).text
    assert "a" not in session.eval("c").text


def test_one_cannot_be_stored_in_its_own_variable() -> None:
    assert Session().eval("a:=(x<2)*a").error is not None
