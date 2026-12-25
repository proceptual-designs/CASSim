"""Trace, x-Cal, y-Cal and the table on polar, parametric and x= graphs (FR-CPD-003,
FR-GRAPH-002), against what ClassPad check 6 recorded (rows AV2 to AV5)."""

from __future__ import annotations

import math
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started

from cassim.core.settings import Angle
from cassim.devices.classpad import gsolve, traced
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.graph_table import DEFAULT_THETA, DEFAULT_WINDOW
from cassim.devices.classpad.ui.app import ClassPadApp, _point_words
from cassim.graph.scene import Align, Label


def app_with(*lines: tuple[str, str, str]) -> ClassPadApp:
    """Graph & Table with these lines drawn: each a type, an expression and a second one."""
    app = started()
    app.show_app("graph")
    for function, (kind, first, second) in zip(app.graph.functions, lines, strict=False):
        function.kind, function.expression, function.expression2 = kind, first, second
    page: Any = app.page
    page.run_task(app._define_graphs)
    page.run_tasks()
    app.graph.draw()
    return app


def labels(app: ClassPadApp) -> list[str]:
    layer = app._with_analysis(app.graph.scene(308, 184)).layer("analysis")
    assert layer is not None
    return [shape.text for shape in layer.shapes if isinstance(shape, Label)]


def press(app: ClassPadApp, action: str, times: int = 1) -> None:
    for _ in range(times):
        app._analysis_key(action)


def test_trace_follows_a_polar_graph_by_theta() -> None:
    """AV2: r1=2+2cos(θ) starts at rc=4, θc=0 and moves by π/60; θ = 1 gives rc=3.0806046 and
    the point (1.6645, 2.5922)."""
    app = app_with(("r=", "2+2cos(θ)", ""))
    app.start_trace()
    assert any("rc=4 " in text and "θc=0" in text for text in labels(app))
    assert any(text.startswith("r1=2+2·cos(θ)") for text in labels(app))
    press(app, kb.RIGHT)
    assert app.analysis is not None
    assert app.analysis.given[0] == pytest.approx(math.pi / 60)
    app._pointer_to((1.0,))
    assert any("rc=3.0806046" in text and "θc=1" in text for text in labels(app))
    assert any(text.startswith("(1.6644") or text.startswith("(1.6645") for text in labels(app))
    press(app, kb.LEFT, 40)
    assert app.analysis.given[0] == 0  # it stops at tθ min


def test_trace_follows_a_parametric_graph_by_t() -> None:
    """AV3: xt1=3cos(t), yt1=2sin(t): three presses give tc=0.1570796; t = 1 gives
    xc=1.6209069, yc=1.682942."""
    app = app_with(("xt=", "3cos(t)", "2sin(t)"))
    app.start_trace()
    assert any("tc=0\nxc=3 " in text and "yc=0" in text for text in labels(app))
    press(app, kb.RIGHT, 3)
    assert any("tc=0.1570796" in text for text in labels(app))
    app._pointer_to((1.0,))
    assert any("xc=1.6209069" in text and "yc=1.682942" in text for text in labels(app))
    assert any("xt1=3·cos(t)" in text and "yt1=2·sin(t)" in text for text in labels(app))


def test_trace_follows_an_x_equals_graph_by_y() -> None:
    """AV3: x1=y² starts at (0, 0) and moves up by 0.1: three presses give xc=0.09, yc=0.3."""
    app = app_with(("x=", "y^2", ""))
    app.start_trace()
    press(app, kb.RIGHT, 3)
    assert any("xc=0.09" in text and "yc=0.3" in text for text in labels(app))
    curve = app._curve("y1")
    assert curve is not None
    assert curve.value_label == "y-value"


def test_trace_moves_between_graphs_of_different_types() -> None:
    """▲ ▼ go through every graph; an x is not kept as a θ, but is on another y= graph."""
    app = app_with(("y=", "x^2", ""), ("y=", "x", ""), ("r=", "θ", ""))
    app.start_trace()
    press(app, kb.RIGHT, 5)
    analysis = app.analysis
    assert analysis is not None
    at = analysis.given[0]
    press(app, kb.DOWN)
    assert (analysis.name, analysis.given[0]) == ("y2", at)
    press(app, kb.DOWN)
    assert (analysis.name, analysis.given[0]) == ("y3", 0.0)
    press(app, kb.RIGHT)
    press(app, kb.DOWN)
    assert analysis.name == "y1"
    assert analysis.given[0] == pytest.approx(0)


def test_the_value_dialog_asks_for_the_lines_own_variable() -> None:
    for kind, label in (("y=", "x-value"), ("r=", "θ-value"), ("xt=", "t-value")):
        app = app_with((kind, "1", "2"))
        curve = app._curve("y1")
        assert curve is not None
        assert curve.value_label == label


def test_y_cal_and_x_cal_on_polar_and_parametric_graphs() -> None:
    """AV4: y-Cal at t = 2 on the ellipse gives (-1.248441, 1.8185949), and at θ = 1 on r=2
    (1.0806, 1.6829); x-Cal for r = 2 gives θc=0 on r=2 and θc=2 on r=θ."""
    app = app_with(("xt=", "3cos(t)", "2sin(t)"))
    app.solve_graph("y_cal", "y1", given=(2.0,))
    assert any("xc=-1.248441" in text and "yc=1.8185949" in text for text in labels(app))
    app = app_with(("r=", "2", ""))
    app.solve_graph("y_cal", "y1", given=(1.0,))
    assert app.analysis is not None
    found = app.analysis.found[0]
    assert (found.x, found.y) == pytest.approx((1.0806046, 1.6829420))
    app.solve_graph("x_cal", "y1", given=(2.0,))
    assert app.analysis.found[0].text == "rc=2   θc=0"
    app = app_with(("r=", "θ", ""))
    app.solve_graph("x_cal", "y1", given=(2.0,))
    assert app.analysis is not None
    (found,) = app.analysis.found
    assert found.text == "rc=2   θc=2"
    assert (found.x, found.y) == pytest.approx((-0.832294, 1.818595), abs=1e-5)


def test_the_other_gsolve_items_keep_to_y_equals_graphs() -> None:
    """AV4: Root, Min and the rest are not for these graphs."""
    app = app_with(("r=", "2", ""))
    app.start_gsolve("root")
    shell: Any = app.shell
    assert app.analysis is None
    assert shell.notices[-1][0] == "Root"
    assert "y=" in shell.notices[-1][1]
    assert traced.kinds("root") == ("y=",)


def test_the_table_has_a_column_of_each_lines_variable() -> None:
    """AV5: θ and r1 (1, 3.0806); t, xt1 and yt1 (1, 1.6209, 1.6829); y and x1 (1, 1)."""

    def first_row(*lines: tuple[str, str, str]) -> dict[str, float | None]:
        return {c.name: c.values[0] for c in app_with(*lines)._table_columns()}

    polar = first_row(("r=", "2+2cos(θ)", ""))
    assert list(polar) == ["θ", "r1"]
    assert polar["r1"] == pytest.approx(3.0806046)
    parametric = first_row(("xt=", "3cos(t)", "2sin(t)"))
    assert list(parametric) == ["t", "xt1", "yt1"]
    assert parametric["xt1"] == pytest.approx(1.6209069)
    assert parametric["yt1"] == pytest.approx(1.682942)
    assert first_row(("x=", "y^2", "")) == {"y": 1.0, "x1": 1.0}
    mixed = first_row(("y=", "x", ""), ("r=", "θ", ""), ("y=", "2x", ""), ("y>", "x", ""))
    assert list(mixed) == ["x", "y1", "y3", "θ", "r2"]


def test_a_value_typed_in_the_table_is_every_groups() -> None:
    app = app_with(("y=", "x", ""), ("r=", "2θ", ""))
    app.show_table()
    app._table_x((7.0,))
    assert [c.values[0] for c in app._table_columns()] == [7, 7, 7, 14]
    app.table_cursor.column = 3
    app._draw_table(300, 150)  # r2's function over the heads


def test_a_polar_graph_in_degrees() -> None:
    curve = traced.Curve("r=", lambda _: 2.0, None, (0.0, 360.0, 3.0), math.pi / 180)
    point = curve.point(90.0)
    assert point is not None
    assert (point.x, point.y) == pytest.approx((0, 2))
    assert curve.moved(0.0, 2, DEFAULT_WINDOW) == 6


def test_where_a_line_is_not_defined() -> None:
    root = traced.Curve("r=", math.sqrt, None, DEFAULT_THETA, 1.0)
    assert root.point(-1.0) is None
    assert root.undefined(-1.0) == "rc=Undefined   θc=-1"
    app = app_with(("y>", "x", ""))
    assert traced.curve(app.graph, app.graph.named("y1"), Angle.RADIAN) is None
    app.start_trace()
    assert app.analysis is None
    assert gsolve.NEEDS["y_cal"] == "x"


def test_the_points_label_stays_on_the_graph() -> None:
    """Near the right edge it goes at the left of the cross, and near the foot above it."""
    text = "(2.963065,0.31286893)"
    usual = _point_words(text, (50, 50), 10, 300, 180)
    assert (usual.x, usual.y, usual.align) == (56, 54, Align.LEFT)
    right = _point_words(text, (280, 50), 10, 300, 180)
    assert (right.x, right.align) == (274, Align.RIGHT)
    assert _point_words(text, (50, 175), 10, 300, 180).y < 175
    narrow = _point_words(text, (60, 50), 10, 130, 180)  # room on neither side: from the edge
    assert narrow.x - len(text) * 5.6 >= 0
