"""NumSolve, the Numeric Solver application (UG ch. 9; ClassPad check 6 AY3). FR-CPD-003."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.devices.classpad.test_classpad_main import started

from cassim.devices.classpad import document
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import numsolve as model
from cassim.devices.classpad.ui.app import APP_LABELS, NUM_APP, ClassPadApp

ALL = (-math.inf, math.inf)


@pytest.mark.parametrize(
    ("f", "start", "bounds", "root"),
    [
        (lambda r: 100 - math.pi * r * r * 5, 0, ALL, 2.52313252202016),  # AY3
        (lambda r: 100 - math.pi * r * r * 5, 1, ALL, 2.52313252202016),
        (lambda x: x * x - 2, 2, ALL, math.sqrt(2)),  # UG p. 172: near the last answer
        (lambda x: x * x - 2, math.sqrt(2), (-math.inf, 0), -math.sqrt(2)),  # Upper 0
        (lambda x: (x - 3) ** 2, 0, ALL, 3),  # it touches and does not cross
        (lambda x: math.log(x) - 1, 0, ALL, math.e),  # no value at the start
        (lambda x: math.exp(x) - 1e6, 0, ALL, math.log(1e6)),
        (lambda x: 1 / x - 4, 0, ALL, 0.25),
        (lambda x: math.atan(x) - 1, 50, ALL, math.tan(1)),  # Newton alone overshoots
        (lambda x: 5000 * 1.05**x - 20000, 0, ALL, math.log(4) / math.log(1.05)),
        (lambda x: x, 0, ALL, 0),
    ],
)
def test_solutions(
    f: Callable[[float], float], start: float, bounds: tuple[float, float], root: float
) -> None:
    assert model.solve(f, start, *bounds) == pytest.approx(root, rel=1e-6, abs=1e-9)


@pytest.mark.parametrize(
    "f",
    [
        lambda x: x * x + 1,
        lambda x: 1 / x,  # changes sign with no zero
        lambda x: math.exp(-x) + 1,
        lambda _: 3.0,
        lambda x: math.sqrt(-1 - x * x),
    ],
)
def test_no_solution_is_said_not_guessed(f: Callable[[float], float]) -> None:
    for start in (0.0, 2.0, -3.0):
        with pytest.raises(ValueError, match="No solution"):
            model.solve(f, start, *ALL)


def test_the_bounds_hold() -> None:
    with pytest.raises(ValueError, match="No solution"):
        model.solve(lambda x: x * x - 2, 5, 3, 10)
    with pytest.raises(ValueError, match="less than"):
        model.solve(lambda x: x, 0, 1, 1)


@given(st.floats(-50, 50), st.floats(-50, 50), st.floats(0.1, 20))
def test_a_cubics_only_root_is_found_from_anywhere(root: float, start: float, k: float) -> None:
    found = model.solve(lambda x: (x - root) * ((x - root) ** 2 + k), start, *ALL)
    assert found == pytest.approx(root, abs=1e-5)


def test_the_letters_and_the_bounds_text() -> None:
    assert model.letters("V=π·r^2·h") == ["V", "r", "h"]
    assert model.letters("h=v·t-1/2·g·t^2") == ["h", "v", "t", "g"]
    assert model.letters("x^2-2") == ["x"]
    assert model.residual("y=x^2-2") == "(y)-(x^2-2)"
    for bad in ("", "2=2", "x=1=2", "x=", "a+b+c+d+f+g+h+k=x"):
        with pytest.raises(ValueError, match=r"NumSolve|equation"):
            model.letters(bad)
    assert model.bound(None, "-9ᴇ999") == -math.inf
    assert model.bound(None, "9ᴇ+999") == math.inf
    assert model.bound(3.0, "3") == 3
    assert model.bound(None, "fish") is None


def test_the_window_keeps_in_a_document() -> None:
    window = model.Solver()
    window.store("y=x^2-2", {"y": "7"})
    assert (window.chosen, window.values) == ("y", {"y": "7", "x": ""})
    window.chosen, window.upper, window.digits = "x", "0", 8
    window.store("y=x^2-3", {})  # the same letters keep their values and the choice
    assert (window.chosen, window.values["y"]) == ("x", "7")
    assert model.Solver.from_dict(window.to_dict()) == window
    assert model.Solver.from_dict({"equation": "x=1=2"}) == model.Solver()
    assert model.Solver.from_dict({"equation": "x=1", "digits": 99, "chosen": "q"}).digits == 10
    assert model.Solver().to_dict() == {}


# ---- the application --------------------------------------------------------------------------


def opened(equation: str, *, handheld: bool = True, **values: str) -> ClassPadApp:
    app = started()
    app.show_app(NUM_APP)
    if handheld:
        app.cassim_action("view:handheld")
    app.num.fill("equation", equation)
    app.num.exe()
    for name, text in values.items():
        app.num.fill(name if name in {"lower", "upper"} else f"={name}", text)
    return app


def solved(app: ClassPadApp, name: str) -> float:
    app.num.choose(name)
    assert asyncio.run(app.num.work_out())
    return float(app.num.boxes[f"={name}"].value or "")


def test_the_emulators_cylinder() -> None:
    """AY3: V=π·r²·h with V 100 and h 5."""
    app = opened("V=π*r^2*h", V="100", h="5")
    assert app.num.names() == ["equation", "=V", "=r", "=h", "lower", "upper"]
    assert (app.num.boxes["lower"].value, app.num.boxes["upper"].value) == ("-9ᴇ999", "9ᴇ999")
    assert solved(app, "r") == pytest.approx(2.52313252202016, rel=1e-13)
    first, second, _ = app.num.result.split("\n")
    assert first == "r=2.5231325"
    assert second.startswith("Left-Right=")


def test_the_guides_examples() -> None:
    app = opened("y=x^2-2", y="2")  # UG p. 172
    assert solved(app, "x") == pytest.approx(2)
    app.num.fill("=y", "0")
    assert solved(app, "x") == pytest.approx(math.sqrt(2))
    app.num.fill("upper", "0")
    assert solved(app, "x") == pytest.approx(-math.sqrt(2))
    app = opened("h=v*t-1/2*g*t^2", h="14", t="2", g="9.8")  # Example 0901
    assert solved(app, "v") == pytest.approx(16.8)


def test_values_may_be_expressions_and_the_angle_unit_counts() -> None:
    app = opened("a=sin(x)", a="√(2)/2", x="30")
    assert solved(app, "x") == pytest.approx(math.pi * 12.25, abs=60)
    assert math.sin(solved(app, "x")) == pytest.approx(math.sqrt(2) / 2)


def test_capitals_are_other_letters() -> None:
    app = opened("a=A+1", a="5")
    assert solved(app, "A") == pytest.approx(4)


def test_the_letters_are_mains_variables() -> None:
    """ClassPad check 7, BE1 and BE2: a new letter's box is empty, one with a value in Main
    starts there, and solving sets Main's; the result says which changed."""
    app = started()
    asyncio.run(app.calculator.evaluate("7⇒k", keep_ans=True))
    app.show_app(NUM_APP)
    app.num.fill("equation", "k+m=10")
    app.num.exe()
    assert app.num.boxes["=k"].value == "7"
    assert not app.num.boxes["=m"].value
    assert solved(app, "m") == pytest.approx(3)
    assert app.num.result.endswith("Now in Main: m=3")
    assert asyncio.run(app.calculator.evaluate("k*m", keep_ans=True)).text == "21"


def test_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    app = opened("")
    notices: list[str] = []
    monkeypatch.setattr(app.shell, "notice", lambda _title, text: notices.append(text))
    app.num.exe()
    app.num.execute()
    app.num.fill("equation", "x^2+1")
    assert app.num.store()
    assert not asyncio.run(app.num.work_out())
    app.num.fill("upper", "fish(")
    assert not asyncio.run(app.num.work_out())
    assert notices[0] == notices[1] == model.NO_EQUATION  # EXE, then Solve
    assert notices[2:] == [model.NO_ANSWER, "Invalid Data Type"]


def test_the_keys_the_menus_and_convergence() -> None:
    app = opened("y=x+1")
    num = app.num
    num.focus = "=x"
    num.press(kb.Key("Clear", action=kb.CLEAR))
    num.press(kb.Key("4", "4"))
    num.menu("copy")
    num.press(kb.Key("EXE", action=kb.EXE))
    assert num.focus == "lower"
    num.menu("cut")
    num.menu("paste")
    assert num.boxes["lower"].value == "-9ᴇ999"
    num.fill("upper", "3")
    num.menu("bounds")
    assert num.solver.upper == model.UPPER
    num.menu("convergence")
    form: Any = app.screen_form
    form.set("digits", "14")
    form.on_press("OK")
    assert "1 to 13" in str(form.problems)
    form.set("digits", "6")
    form.on_press("OK")
    assert num.solver.digits == 6
    num.menu("clear_all")
    assert num.names() == ["equation"]


def test_the_window_comes_back_with_the_document() -> None:
    app = opened("y=x^2-2", y="7")
    app.num.choose("x")
    kept = document.loads(app.dump_document())
    assert kept.numsolve["chosen"] == "x"
    other = started()
    asyncio.run(other.num.load(kept.numsolve))
    assert other.num.boxes["=y"].value == "7"
    assert solved(other, "x") == pytest.approx(3)


def test_numsolve_is_on_the_application_menu() -> None:
    assert APP_LABELS[NUM_APP] == "NumSolve"


@pytest.mark.parametrize(
    ("f", "start", "root"),
    [
        (lambda f: 3e-19 - 6.63e-34 * f, 1, 3e-19 / 6.63e-34),  # a photon's frequency
        (lambda r: 8.2e-8 - 8.99e9 * 1.6e-19**2 / r**2, 1,
         math.sqrt(8.99e9 * 1.6e-19**2 / 8.2e-8)),  # an atom's radius
        (lambda x: x * x - 1e-20, 1, 1e-10),
        (lambda x: x * x - 1e-20, -1, -1e-10),
        (lambda x: x**3 + x, 1, 0),
        (lambda x: x * x, 1, 0),
    ],
)  # fmt: skip
def test_answers_far_from_one(f: Callable[[float], float], start: float, root: float) -> None:
    """Review of the 2026-12-25 batch: the sizes physics uses had No Answer or a wrong one."""
    assert model.solve(f, start, *ALL) == pytest.approx(root, rel=1e-9, abs=1e-12 * (root == 0))
