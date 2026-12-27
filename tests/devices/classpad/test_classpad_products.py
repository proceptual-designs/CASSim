# Requirements traced here: FR-CPD-001
"""Whether a letter before a bracket multiplies it (ClassPad check 7, BG1; Simon, 2026-12-27)."""

import pytest
from tests.devices.classpad.test_classpad_main import press, started

from cassim.core.session import Session
from cassim.devices.classpad.dialect import CLASSPAD


def last(*lines: str) -> str:
    session = Session(dialect=CLASSPAD)
    return [session.eval(line) for line in lines][-1].text


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("expand(x(x+1))", "x^2+x"),
        ("expand(2x(x+1)^2)", "2*x^3+4*x^2+2*x"),
        ("solve(x(x-3)=0,x)", "{x=0,x=3}"),
        ("expand(y(z+1))", "y*z+y"),
        ("diff(x(x+1),x)", "2*x+1"),
        ("expand(a(b+c))", "a(b+c)"),  # any other letter is a function's
        ("x(1,2)", "x(1,2)"),
        ("expand(X(X+1))", "X(X+1)"),
    ],
)
def test_x_y_and_z_multiply(line: str, wanted: str) -> None:
    assert last(line) == wanted


def test_a_stored_function_is_always_a_function() -> None:
    assert last("Define x(t)=t^2", "x(3)") == "9"
    assert last("Define y(x)=x+1", "2y(2)") == "6"
    assert last("Define f(x)=x(x+1)", "f(2)") == "6"
    assert last("Define y(x)=y(x-1)") != "done"  # its own name is a function in its rule
    assert last("Define x(t)=t^2", "DelVar x", "expand(x(x+1))") == "x^2+x"


def test_dsolve_keeps_its_condition_and_its_products() -> None:
    assert last("dSolve(y'=y,x,y,y(0)=2)") == last("dSolve(y'=y,x,y,x=0,y=2)")
    assert last("dSolve(y'=x(x+1),x,y)") == last("dSolve(y'=x*(x+1),x,y)")


@pytest.mark.parametrize("two_d", [True, False])
def test_a_letter_from_the_var_keyboard_multiplies(two_d: bool) -> None:
    app = started()
    if app.two_d != two_d:
        app.toggle_line_input()
    app.show_keyboard("Var")
    press(app, "a", "( )", "b")
    line = app.line2d.text() if app.two_d else app.field.value
    assert line == "a*(b)"
