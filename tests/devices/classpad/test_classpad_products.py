# Requirements traced here: FR-CPD-001
"""Whether a letter before a bracket multiplies it (ClassPad check 7, BG1; Simon, 2026-12-27)."""

import asyncio

import pytest
from tests.devices.classpad.test_classpad_main import press, started

from cassim.core.session import Session
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.ui.app import EACT_APP, ClassPadApp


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


def typing_2d() -> ClassPadApp:
    app = started()
    if not app.two_d:
        app.toggle_line_input()
    app.show_keyboard("Var")
    return app


def test_a_function_spelt_on_the_var_keyboard_is_still_called() -> None:
    app = typing_2d()
    press(app, "a", "b", "s", "( )", "x")
    assert app.line2d.text() == "abs(x)"
    app.line2d.clear()
    press(app, "d", "o", "t", "CAPS", "P", "( )")
    assert app.line2d.text() == "dotP()"


def test_a_defined_function_and_a_define_are_left_alone() -> None:
    app = typing_2d()
    asyncio.run(app.calculator.evaluate("Define f(x)=x^2", keep_ans=True))
    press(app, "f", "( )", "y")
    assert app.line2d.text() == "f(y)"
    app.line2d.load("Define ")
    press(app, "g", "( )", "x")
    assert app.line2d.text() == "Define g(x)"


def test_the_box_with_the_cursor_says_whether_it_is_a_define() -> None:
    """Review of the 2026-12-28 batch: Main's entry line was read whichever box had the keys."""
    app = typing_2d()
    app.line2d.load("Define f")
    app.show_app(EACT_APP)
    press(app, "a", "( )")
    assert app.eact.row.text.startswith("a*(")
    app.eact.lesson_type("Define ")
    press(app, "f", "( )")
    assert app.eact.row.text.startswith("Define f(")


def test_a_moved_cursor_or_a_computers_key_forgets_the_letter() -> None:
    app = typing_2d()
    press(app, "a")
    app.line2d.session.move("left")
    press(app, "( )")
    assert "*" not in app.line2d.text()
    app = typing_2d()
    press(app, "a")
    app.line2d.type_text("+")
    press(app, "( )")
    assert app.line2d.text() == "a+()"
    app = started()
    if app.two_d:
        app.toggle_line_input()
    app.show_keyboard("Var")
    press(app, "a")
    app.selection = (0, 0)
    press(app, "( )")
    assert "*" not in (app.field.value or "")
