"""Analysis ▸ Modify (FR-GRAPH-005, FR-CPD-003), against ClassPad check 6, AV11."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_traced import app_with, press

from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import modify
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.scene import Polyline


def settle(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def started_on(*formulas: str) -> ClassPadApp:
    app = app_with(*(("y=", formula, "") for formula in formulas))
    app.start_modify()
    return app


def text(app: ClassPadApp) -> str:
    assert app.analysis is not None
    assert app.analysis.edit is not None
    return app.analysis.edit.text


@pytest.mark.parametrize(
    ("before", "steps", "after"),
    [
        ("x^2-4", 1, "x^2-3"),  # AV11: ▶ takes x²-4 to x²-3, then x²-2
        ("x^2-4", 5, "x^2+1"),
        ("x^2+1", -2, "x^2-1"),
        ("2*x+1", 1, "2*x+2"),
        ("x^(2)", -3, "x^(-1)"),
        ("x^2", -3, "x^(-1)"),
        ("-3", 1, "-2"),
        ("0.1", 1, "1.1"),
        ("sin(x)*2", -2, "sin(x)*0"),
        ("x-0.5", 1, "x+0.5"),
    ],
)
def test_the_last_number_changes_by_one(before: str, steps: int, after: str) -> None:
    edit = modify.Edit(before)
    edit.before()
    for _ in range(abs(steps)):
        assert edit.by(1 if steps > 0 else -1)
    assert edit.text == after


def test_a_names_digits_are_not_numbers() -> None:
    assert [spot.value for spot in modify.spots("x1+log₂(3)-y2*4")] == [Decimal(3), Decimal(4)]
    edit = modify.Edit("2*x^3-4")
    edit.before()
    assert edit.at == 2
    edit.pick(0)
    edit.by(1)
    assert edit.text == "3*x^3-4"
    assert edit.pieces() == [("3", 0), ("*x^", None), ("3", 1), ("-4", 2)]


@pytest.mark.parametrize(
    ("before", "steps", "after"),
    [
        ("sin(x)", -1, "sin(x)-1"),
        ("x^2-4*x+1", -1, "x^2-4*x"),
        ("x^2-4*x+1", -2, "x^2-4*x-1"),
        ("x^(-1)", -2, "x^(-1)-2"),
        ("x^-2", 1, "x^-2+1"),
        ("2*x-3*4", 1, "2*x-3*4+1"),
        ("x^2|x>0", 1, "x^2+1|x>0"),
        ("x", 1, "x+1"),
        ("5", -6, "-1"),
    ],
)
def test_the_whole_formula_moves_until_a_number_is_chosen(
    before: str, steps: int, after: str
) -> None:
    """Check 7, BA5."""
    edit = modify.Edit(before)
    for _ in range(abs(steps)):
        assert edit.by(1 if steps > 0 else -1)
    assert edit.text == after


def test_exe_goes_from_number_to_number_and_back_to_the_whole() -> None:
    edit = modify.Edit("2*x+1")
    seen = []
    for _ in range(4):
        edit.before()
        seen.append(edit.at)
    assert seen == [1, 0, modify.WHOLE, 1]


def test_the_graph_follows_and_the_editor_is_left_alone() -> None:
    """AV11: the graph moves with the number, the line as it was stays, and Esc keeps nothing."""
    app = started_on("x^2-4", "x")
    assert app.modify_bar.visible
    press(app, kb.RIGHT, 2)
    settle(app)
    assert text(app) == "x^2-2"
    assert app.analysis is not None
    assert app.analysis.trial is not None
    assert app.analysis.trial(0) == pytest.approx(-2)
    scene = app._with_analysis(app.graph.scene(308, 184))
    layer = scene.layer("analysis")
    assert layer is not None
    assert any(isinstance(s, Polyline) and s.stroke.width == 3 for s in layer.shapes)
    line = app.graph.named("y1")
    assert line.compiled is not None
    assert (line.expression, line.compiled(0)) == ("x^2-4", -4)
    press(app, kb.ESC)
    assert app.analysis is None
    assert not app.modify_bar.visible
    assert app.graph.named("y1").expression == "x^2-4"


def test_up_and_down_go_to_another_graph_and_exe_to_another_number() -> None:
    app = started_on("x^2-4", "2*x+1")
    press(app, kb.EXE, 2)
    press(app, kb.RIGHT)
    assert text(app) == "x^3-4"
    press(app, kb.DOWN)
    assert text(app) == "2*x+1"
    press(app, kb.LEFT)
    settle(app)
    assert text(app) == "2*x"


def test_the_bars_numbers_and_copy_are_buttons(monkeypatch: pytest.MonkeyPatch) -> None:
    app = started_on("2*x+1")
    bar: Any = app.modify_bar.content
    down, marked, up, copy = bar.controls
    formula = marked.content
    assert [down.label, up.label] == ["Down by 1", "Up by 1"]
    numbers = [c for c in formula.controls if hasattr(c, "button")]
    assert [c.label for c in numbers] == ["Change 2", "Change +1"]
    numbers[0].content.on_click(None)
    up.content.on_click(None)
    assert text(app) == "3*x+1"
    app._modify_pick(0)  # the chosen number again: the whole formula
    assert app.analysis is not None
    assert app.analysis.edit is not None
    assert app.analysis.edit.at == modify.WHOLE
    copied: list[str] = []
    monkeypatch.setattr(app.shell, "copy", copied.append)
    copy.content.on_click(None)
    assert copied == ["3*x+1"]


def test_a_graph_that_stops_being_one_draws_nothing() -> None:
    """The bar still changes the number, and nothing fails to draw."""
    app = started_on("1/(x-1)")
    press(app, kb.EXE)
    press(app, kb.RIGHT)
    settle(app)
    assert text(app) == "1/(x+0)"
    assert app._with_analysis(app.graph.scene(308, 184)).layer("analysis") is not None


def test_modify_needs_a_y_equals_graph() -> None:
    app = app_with(("r=", "2", ""))
    app.start_modify()
    assert app.analysis is None
    shell: Any = app.shell
    assert shell.notices[-1][0] == "Modify"


def test_back_ends_a_graph_tool_before_it_leaves() -> None:
    """SDD-15 section 8.5: Back during Modify or Trace went Home (Pixel 6); it ends the tool as
    Esc does, and only then goes on."""
    app = started_on("x^2-4", "a*x")
    if app.keyboard_panel.visible:
        app.close_keyboard()
    assert app.close_topmost()
    assert app.analysis is None
    assert not app.close_topmost()
    app.start_sketch("plot")
    assert app.sketch_tool == "plot"
    assert app.close_topmost()
    assert app.sketch_tool is None
    app.start_box_zoom()
    assert app.close_topmost()
    assert not app.box_zoom
    app.open_dynamic()
    assert app.sliders
    assert app.close_topmost()
    assert not app.sliders
    assert not app.close_topmost()
