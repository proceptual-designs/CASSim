"""Verify: lines of working checked against the line above (UG 2-10; ClassPad check 6 AY6).
FR-CPD-003."""

from __future__ import annotations

import asyncio

import pytest
from tests.devices.classpad.test_classpad_main import started

from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import verify as model
from cassim.devices.classpad.ui.app import VERIFY_APP, ClassPadApp


def checked(*lines: str, domain: str = model.REAL) -> ClassPadApp:
    app = started()
    app.cassim_action("view:handheld")
    app.show_app(VERIFY_APP)
    asyncio.run(app.verify.load({"lines": list(lines), "domain": domain}))
    asyncio.run(app.verify.check_lines())
    return app


def step(above: str, below: str, domain: str = model.REAL) -> model.Verdict:
    return checked(above, below, domain=domain).verify.verdicts[1]


@pytest.mark.parametrize(
    ("above", "below"),
    [
        ("x^2-1", "(x-1)(x+1)"),  # AY6
        ("50", "2*5^2"),  # the guide's example 0243
        ("2(x+3)-4x", "6-2x"),
        ("sin(2x)", "2sin(x)*cos(x)"),
        ("diff(x^3,x)", "3x^2"),
        ("1/3+1/6", "0.5"),
        ("(x+1)^10-(x-1)^10", "20x^9+240x^7+504x^5+240x^3+20x"),
        ("a*b+a*c", "a*(b+c)"),
        ("√(8)", "2√(2)"),
    ],
)
def test_right_steps(above: str, below: str) -> None:
    assert step(above, below) == model.Verdict(model.RIGHT)


@pytest.mark.parametrize(
    ("above", "below"),
    [
        ("x^2-1", "(x-1)^2"),  # AY6
        ("(a+b)^2", "a^2+b^2"),
        ("√(x^2+9)", "x+3"),
        ("√(x^2)", "x"),  # not for a negative x
        ("1/3", "0.333333"),
        ("1/3", "0.33"),
        ("√(2)", "1.414213562"),
        ("sin(x)", "sin(x+3)"),
    ],
)
def test_wrong_steps_say_where(above: str, below: str) -> None:
    verdict = step(above, below)
    assert verdict.mark == model.WRONG
    assert "the line above is" in verdict.note


def test_a_wrong_step_gives_both_values() -> None:
    assert step("x^2-1", "(x-1)^2").note == (
        "Not equal to the line above. At x=2, it is 1; the line above is 3."
    )


def test_a_rounded_answer_is_not_taken_as_equal() -> None:
    assert "It is 0.333333; the line above is 0.3333333333." in step("1/3", "0.333333").note
    assert step("√(2)*x", "1.414213562*x") == model.Verdict(model.UNSURE, model.CLOSE)


def test_steps_true_only_where_both_have_a_value() -> None:
    """ClassPad check 7, BG2: a point may be lost, but not half the line."""
    assert step("(x^2-1)/(x-1)", "x+1").mark == model.RIGHT  # cancelled: x=1 goes unseen
    logs = step("ln(x^2)", "2ln(x)")
    assert logs.mark == model.WRONG
    assert "this line has none" in logs.note
    assert step("ln(x^2)", "2ln(x)", model.POSITIVE).mark == model.RIGHT


def test_the_numbers_the_letters_stand_for() -> None:
    assert step("√(x^2)", "x", model.POSITIVE).mark == model.RIGHT
    assert step("√(x^2)", "x", model.COMPLEX).mark == model.WRONG
    assert step("x^2+1", "(x+ⅈ)(x-ⅈ)", model.COMPLEX).mark == model.RIGHT  # example 0244
    assert step("x^2+1", "(x+ⅈ)^2", model.COMPLEX).mark == model.WRONG
    assert step("ⅈ^2", "-1", model.COMPLEX).mark == model.RIGHT


def test_mains_variables_and_settings_are_left_alone() -> None:
    """x is 3 in Main, but in Verify it is any number: 2x is not 6."""
    app = started()
    asyncio.run(app.calculator.evaluate("3⇒x"))
    before = app.calculator.settings
    app.show_app(VERIFY_APP)
    raw = {"lines": ["2x", "6"], "domain": model.COMPLEX}
    asyncio.run(app.verify.load(raw))
    assert not asyncio.run(app.verify.check_lines())
    raw["domain"] = model.REAL
    asyncio.run(app.verify.load(raw))
    assert not asyncio.run(app.verify.check_lines())
    assert app.verify.verdicts[1].mark == model.WRONG
    assert app.calculator.settings == before


def test_a_letter_before_a_bracket_is_explained() -> None:
    """`2x(x+6)` is a product (ClassPad check 7, BG1), and `a(b+c)` calls a function a; a
    function Main has is worked out."""
    assert step("2x^2+12x", "2x(x+6)").mark == model.RIGHT
    assert step("2x^2+12x", "2x*(x+12)").mark == model.WRONG
    assert checked("a(b+c)").verify.verdicts[0].note == model.PRODUCT.format(name="a")
    app = started()
    asyncio.run(app.calculator.evaluate("Define f(x)=x^2"))
    asyncio.run(app.verify.load({"lines": ["f(x+1)", "x^2+2x+1"]}))
    assert asyncio.run(app.verify.check_lines())


def test_what_cannot_be_checked_is_said() -> None:
    assert step("x+1", "x=1").note == model.EXPRESSIONS
    assert step("x+1", "x+").mark == model.UNSURE
    first = checked("x+(", "x").verify
    assert first.verdicts[0].mark == model.UNSURE
    assert 1 not in first.verdicts
    assert step("x!", "x*(x-1)!").mark in {model.RIGHT, model.UNSURE}
    assert step("x!", "x+1").mark != model.RIGHT


def test_exe_opens_the_next_line_and_a_change_forgets_the_marks() -> None:
    app = checked("2(x+1)", "2x+2")
    view = app.verify
    assert len(view.boxes) == 3
    assert view.focus == 2
    view.press(kb.Key("2", "2"))
    assert not asyncio.run(view.check(2))
    assert view.verdicts[2].mark == model.WRONG
    assert view.focus == 2
    view.press(kb.Key("up", action=kb.UP))
    view.press(kb.Key("del", action=kb.BACKSPACE))
    assert view.lesson_entry() == "2x+"
    assert view.verdicts == {}
    view.press(kb.Key("clear", action=kb.CLEAR))
    assert not asyncio.run(view.check(1))
    view.menu("delete_line")
    assert view.sheet.lines == ["2(x+1)", "2"]
    view.menu("cut")
    view.menu("paste")
    assert view.sheet.lines[view.focus] == "2"
    view.menu("clear_all")
    assert view.sheet == model.Sheet()


def test_it_opens_from_mains_toolbar_and_is_kept() -> None:
    app = started()
    app.tap_tool("Verify")
    assert app.app_name == VERIFY_APP
    app.verify.fill("1", "x+x")
    app.tap_tool("Positive")
    kept = document.loads(app.dump_document())
    assert kept.verify == {"lines": ["x+x"], "domain": model.POSITIVE}
    assert app.verify.close_window()
    assert app.app_name == "main"
    assert model.Sheet.from_dict({"lines": [], "domain": 3}) == model.Sheet()


def test_the_values_tried_are_mixed() -> None:
    rows = model.places(3, model.REAL)
    assert len(set(rows)) == len(rows)
    assert any(len(set(row)) == 3 for row in rows)
    assert all(v > 0 for row in model.places(2, model.POSITIVE) for v in row)


def test_a_blank_line_is_passed_over() -> None:
    """Review of the 2026-12-25 batch: Check every line stopped there and said nothing."""
    verdicts = checked("2x+2x", "", "4x", "5x").verify.verdicts
    assert {at: found.mark for at, found in verdicts.items()} == {2: model.RIGHT, 3: model.WRONG}
    assert checked("", "2x+2x", "4x").verify.verdicts == {2: model.Verdict(model.RIGHT)}
    assert checked("", "").verify.verdicts == {}
