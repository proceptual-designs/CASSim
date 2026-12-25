"""ShadeType and Draw Shade (FR-CPD-003, FR-GRAPH-001), against ClassPad check 6, AV8 and AV9."""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.classpad.test_classpad_graph_check2 import ok
from tests.devices.classpad.test_classpad_main import started
from tests.devices.classpad.test_classpad_traced import app_with

from cassim.core.settings import Angle
from cassim.devices.classpad import document, shade
from cassim.devices.classpad.graph_table import EVERYWHERE
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.scene import Fill, Polyline

SIZE = (308, 184)


def curves(app: ClassPadApp) -> tuple[Any, ...]:
    layer = app.graph.scene(*SIZE, angle=Angle.RADIAN).layer("curves")
    assert layer is not None
    return layer.shapes


def test_a_line_is_two_functions_and_its_bounds() -> None:
    assert shade.parse("{x²-4,x}|-1<x<2") == shade.Parts("x²-4", "x", "-1", "2")
    assert shade.parse("{log(2,x),f(x,1)} | 0<=x≤π") == shade.Parts("log(2,x)", "f(x,1)", "0", "π")
    assert shade.parse("{0,x}") == shade.Parts("0", "x")
    for wrong in ("x^2", "{x}", "{x,}", "{0,x,1}", "{0,x}|x>2", "{0,x}|1<x<2|x<3", "{0,x}|1<y<2"):
        with pytest.raises(ValueError, match="lower,upper"):
            shade.parse(wrong)


def test_shade_type_fills_between_the_functions() -> None:
    """AV8: {x²-4,x}|-1<x<2 fills the region between them, with no outline."""
    app = app_with(("y◆", "{x^2-4,x}|-1<x<2", ""))
    function = app.graph.named("y1")
    assert (function.error, function.bounds) == ("", (-1.0, 2.0))
    (fill,) = curves(app)
    assert isinstance(fill, Fill)
    assert not any(isinstance(shape, Polyline) for shape in curves(app))
    window = app.graph.window
    left, right = window.to_screen(-1, -1, *SIZE), window.to_screen(2, 2, *SIZE)
    assert min(x for x, _ in fill.points) == pytest.approx(left[0])
    assert max(x for x, _ in fill.points) == pytest.approx(right[0])
    assert min(y for _, y in fill.points) == pytest.approx(right[1])  # y = x at x = 2
    app.refresh()
    assert app.graph_labels["y1"].value == "y1◆"
    assert app._drawn_names("trace") == []


@pytest.mark.parametrize(
    "text", ["x^2", "{x,q}|0<x<1", "{0,x}|2<x<1", "{0,x}|x<x<4", "{0,y}|0<x<1"]
)
def test_a_line_that_cannot_be_shaded_says_why(text: str) -> None:
    app = app_with(("y◆", text, ""))
    assert app.graph.named("y1").error
    assert curves(app) == ()


def test_a_shaded_line_leaves_the_variables_alone() -> None:
    """It defines nothing in Main, and a cleared line is empty again."""
    app = app_with(("y◆", "{0,x}|0<x<pi", ""))
    page: Any = app.page
    app.define_graph("y1", "")
    page.run_tasks()
    function = app.graph.named("y1")
    assert (function.compiled, function.compiled2, function.bounds) == (None, None, EVERYWHERE)


def test_the_picture_keeps_its_bounds_till_drawn_again() -> None:
    app = app_with(("y◆", "{0,1}|0<x<1", ""))
    before = curves(app)
    page: Any = app.page
    app.define_graph("y1", "{0,1}|0<x<3")
    page.run_tasks()
    assert curves(app) == before
    app.graph.draw()
    assert curves(app) != before


def test_draw_shade_writes_the_line() -> None:
    """AV9: 0, 3, 4 and 6 add y2◆{0,3}|4<x<6, ticked, and draw it."""
    app = app_with(("y=", "x", ""))
    app.graph_menu_action("draw_shade")
    page: Any = app.page
    boxes = page.dialogs[-1].content.controls[:4]
    assert [box.label for box in boxes] == list(shade.FIELDS)
    for box, value in zip(boxes, ("0", "3", "4", "6"), strict=True):
        box.value = value
    ok(app)
    page.run_tasks()
    line = app.graph.named("y2")
    assert (line.kind, line.expression, line.checked) == ("y◆", "{0,3}|4<x<6", True)
    assert any(isinstance(shape, Fill) for shape in curves(app))


def test_draw_shade_needs_both_functions_and_both_ends() -> None:
    with pytest.raises(ValueError, match="both functions"):
        shade.line("", "x", "1", "2")
    with pytest.raises(ValueError, match="both x min"):
        shade.line("0", "x", "1", "")
    assert shade.line("0", "x", "", "") == "{0,x}"


def test_draw_shade_opens_on_the_devices_screen() -> None:
    app = started()
    app.cassim_action("view:handheld")
    app.show_app("graph")
    form: Any = app.open_draw_shade()
    assert form.title == "Draw Shade"


def test_a_document_keeps_a_shaded_line() -> None:
    graph = document.Graph("y1", "{0,x}|0<x<1", kind="y◆")
    app = started()
    text = document.dumps("d", app.calculator.settings, [], [graph])
    assert document.loads(text).graphs == (graph,)
