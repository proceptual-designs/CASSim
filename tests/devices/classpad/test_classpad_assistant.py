"""The Assistant mode (FR-CPD-003), against ClassPad check 6 (AU17) and check 7 (BK1 to BK7), and
arithmetic on an equation (FR-CALC-001)."""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started

from cassim.core import assistant
from cassim.core.parser import parse_expression
from cassim.core.session import Session
from cassim.core.settings import Assistant
from cassim.device import editor
from cassim.devices.classpad import menus
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format


def worked(*lines: str, assist: bool = True) -> list[str]:
    format_: dict[str, object] = {"assistant": "1" if assist else "0"}
    session = Session(basic_format.settings(format_), dialect=CLASSPAD)
    return [session.eval(line).text for line in lines]


@pytest.mark.parametrize(
    ("typed", "answer"),
    [
        ("diff(x^2,x)", "2*x"),  # BK1
        ("∫(2x,x)", "x^2"),
        ("∫(2x,x,0,3)", "9"),
        ("sin(π/6)", "sin(π/6)"),
        ("√(8)", "√(8)"),
        ("2^3", "2^3"),
        ("2×3+4", "2*3+4"),
        ("sin(x)+(1)", "sin(x)+1"),
        ("diff(sin(x),x)", "cos(x)"),
        ("diff(x^2,x)+1", "2*x+1"),
        ("factor(x^2-1)", "(x+1)*(x-1)"),  # BK2
        ("expand((x+1)^2)", "x^2+2*x*1+1^2"),
        ("solve(2x+3=7,x)", "{x=2}"),
        ("simplify(x+x)", "2*x"),
        ("approx(1/3)", "0.3333333333"),
        ("arrange(3+x^2+2x+x^2)", "x^2+x^2+2*x+3"),  # BK4
        ("arrange(x*3*y)", "3*x*y"),
        ("arrange((x+1)(x-1))", "(x+1)*(x-1)"),
        ("apply(2+3)×4", "(2+3)*4"),  # BK6
        ("apply(diff(x^2,x))+1", "2*x+1"),
        ("{1+1,2}", "{1+1,2}"),  # BK7
        ("[1+1,2]", "[1+1,2]"),
        ("(2x)/(4x)", "2*x/(4*x)"),
        ("x+3+2x", "x+3+2*x"),  # AU17
        ("arrange(x+3+2x)", "x+2*x+3"),
        ("1/2+1/3", "1/2+1/3"),
    ],
)
def test_the_emulators_answers(typed: str, answer: str) -> None:
    assert worked(typed) == [answer]


def test_an_equation_a_step_at_a_time() -> None:
    """BK3."""
    assert worked("2x+3=7", "ans-3", "simplify(ans)", "ans/2", "simplify(ans)") == [
        "2*x+3=7", "2*x+3-3=7-3", "2*x=4", "2*x/2=4/2", "x=2",
    ]  # fmt: skip
    assert worked("2x+3=7", "ans-3", "arrange(ans)", "ans/2", "arrange(ans)")[2:] == [
        "2*x-3+3=-3+7", "(2*x-3+3)/2=(-3+7)/2", "(2*x-3+3)/2=(-3+7)/2",
    ]  # fmt: skip


def test_a_stored_value_goes_in_only_with_replace() -> None:
    """BK5."""
    lines = ("5⇒a", "a*x+a", "replace(ans)", "Define f(x)=x^2+1", "f(2)", "simplify(ans)")
    assert worked(*lines) == ["5", "a*x+a", "5*x+5", "done", "f(2)", "5"]
    assert worked("5⇒a", "simplify(a*x+a*x)", "a+a")[1:] == ["2*a*x", "a+a"]


def test_what_an_answer_means_is_kept_beside_how_it_is_shown() -> None:
    session = Session(basic_format.settings({"assistant": "1"}), dialect=CLASSPAD)
    assert session.eval("2+3").text == "2+3"
    session.settings = basic_format.toggled(session.settings, "assistant")
    assert session.eval("ans×2").text == "10"
    session.settings = basic_format.toggled(session.settings, "assistant")
    assert session.eval("ans+1").text == "10+1"
    assert session.preview("2+3").text == "5"  # a graph's or a dialog's number
    assert session.eval("[1,2]+[1,2,3]").error


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("y+x^2-3x", "x^2-3*x+y"),
        ("sin(x)+x+2", "x+sin(x)+2"),
        ("4-x", "-x+4"),
        ("4-2x", "-2*x+4"),
        ("x/2+3+x^2", "x^2+x/2+3"),
        ("π+x-(-2)", "x+2+π"),
        ("(3+x)/(2+x)=1+x", "(x+3)/(x+2)=x+1"),
        ("-(x*2)", "-2*x"),
    ],
)
def test_arrange_keeps_the_value(typed: str, shown: str) -> None:
    node = parse_expression(typed, CLASSPAD.syntax)
    assert str(assistant.arranged(node)) == shown


@pytest.mark.parametrize(
    ("typed", "answer"),
    [
        ("(2x+3=7)-3", "2*x=4"),
        ("3*(x=2)", "3*x=6"),
        ("(x=2)+(y=3)", "x+y=5"),
        ("(x=2)^2", "x^2=4"),
        ("(-2x<4)/(-2)", "x>-2"),
        ("(x<2)*3", "3*x<6"),
        ("5-(x<2)", "5-x>3"),
        ("(x<2)+(y<3)", "x+y<5"),
        ("(x≥2)+(y≥3)", "x+y≥5"),
        ("√(x=4)", "√x=2"),
        ("sin(x=2)", "sin(x)=sin(2)"),
    ],
)
def test_arithmetic_on_an_equation_is_done_to_each_side(typed: str, answer: str) -> None:
    """These gave an internal error, in both calculators."""
    got = worked(typed, assist=False)[0]
    assert got.replace("-x+5", "5-x") == answer
    assert not Session(dialect=None).eval(typed).error


@pytest.mark.parametrize(
    "typed", ["(x<2)*a", "(x<2)^2", "(x<2)+(y>3)", "(x<2)-(y<3)", "√(x<4)", "2/(x<1)"]
)
def test_what_would_not_follow_from_an_inequality_is_refused(typed: str) -> None:
    found = worked(typed, assist=False)[0]
    assert "Internal" not in found
    assert Session(basic_format.default_settings(), dialect=CLASSPAD).eval(typed).error


@pytest.mark.parametrize(
    ("typed", "text", "latex"),
    [
        ("(x<2)*a", "a*(x<2)", r"a\cdot \left(x < 2\right)"),
        ("(x<2)*(a+1)", "(a+1)*(x<2)", r"\left(a + 1\right)\cdot \left(x < 2\right)"),
        ("(x<2)^2", "(x<2)^2", r"\left(x < 2\right)^{2}"),
    ],
)
def test_the_nspire_leaves_an_inequality_that_nothing_follows_from(
    typed: str, text: str, latex: str
) -> None:
    """FR-CAS-001: emulator check 6, run 15, CO1."""
    found = Session().eval(typed)
    assert (found.error, found.text, found.latex) == (None, text, latex)


def test_an_inequality_a_step_at_a_time_is_turned_round() -> None:
    assert worked("4-2x<10", "ans-4", "simplify(ans)", "ans/(-2)", "simplify(ans)") == [
        "4-2*x<10", "4-2*x-4<10-4", "-2*x<6", "-2*x/-2>6/-2", "x>-3",
    ]  # fmt: skip


def test_the_status_bar_asks_first_and_basic_format_has_the_box() -> None:
    """AU17, BK: Alg asks, Assist does not; Standard goes from the bar."""
    app = started()
    page: Any = app.page
    app.tap_status("assistant")
    assert app.calculator.settings.assistant is Assistant.OFF
    page.dialogs[-1].actions[-1].on_click(None)
    assert app.calculator.settings.assistant is Assistant.ON
    assert app.status_words["assistant"].value == "Assist"
    assert not app.status_boxes["format"].visible
    kept = app.dump_document()
    app.tap_status("assistant")
    assert app.status_words["assistant"].value == "Alg"
    assert app.status_boxes["format"].visible
    assert '"assistant":"1"' in kept
    dialog: Any = app.open_basic_format()
    box = next(c for c in dialog.content.controls if getattr(c, "label", "") == "Assistant")
    assert not box.value
    assert not box.disabled


@pytest.mark.parametrize("name", ["simplify", "arrange", "rFactor", "expand", "sin", "ans"])
def test_a_classpad_command_is_drawn_upright(name: str) -> None:
    """`simplify(` was drawn as italic letters: only the Nspire's Catalog names were upright."""
    styles = editor.name_styles(list(f"{name}(x)"), lambda _: False, menus.is_command)
    assert set(styles) == set(range(len(name)))
    assert set(styles.values()) == {editor.Style.ROMAN}


def test_a_classpad_command_is_a_plain_name_elsewhere() -> None:
    assert not editor.name_styles(list("simplify(x)"), lambda _: False)


def test_a_command_uses_a_stored_list_or_matrix() -> None:
    """Review of the 2026-12-28 batch: `mean(list1)` was `Wrong Argument Type`."""
    kept = ("{1,2,3}⇒list1", "[[1,2][3,4]]⇒A", "5⇒n")
    assert worked(*kept, "mean(list1)", "sum(list1)", "det(A)")[3:] == ["2", "6", "-2"]
    in_alg = worked(*kept, "identity(n)", assist=False)[-1]
    assert worked(*kept, "identity(n)")[-1] == in_alg


@pytest.mark.parametrize(
    ("before", "typed", "answer"),
    [
        ("1", "(x<2)*(1-3)", "x*(1-3)>2*(1-3)"),
        ("-2⇒a", "(x<2)*a", "x*a>2*a"),
        ("2⇒a", "(x<2)*a", "x*a<2*a"),
        ("1", "2*(-3)*(x<2)", "2*(-3)*x>2*(-3)*2"),
        ("1", "(x<2)/(-3)", "x/(-3)>2/(-3)"),
    ],
)
def test_an_inequality_turns_by_its_factors_value(before: str, typed: str, answer: str) -> None:
    shown = worked(before, typed)[-1]
    assert shown.replace("(", "").replace(")", "") == answer.replace("(", "").replace(")", "")


def test_a_product_of_matrices_keeps_its_order() -> None:
    kept = ("[[1,2][3,4]]⇒A", "[[0,1][1,0]]⇒B")
    assert worked(*kept, "arrange(B*A)")[-1] == "B*A"
    assert worked(*kept, "arrange(B*x*3*A)")[-1] == "3*x*B*A"
    assert "2*A*B" not in worked(*kept, "expand((A+B)^2)")[-1]
