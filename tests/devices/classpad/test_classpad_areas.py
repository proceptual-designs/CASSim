"""G-Solve's ∫dx Root, ∫dx Intersection, π∫f(x)²dx and Distance (FR-CPD-003, FR-CALC-004),
against what ClassPad check 6 recorded (rows AV6 and AV7)."""

from __future__ import annotations

import math
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_graph_check2 import dialog_fields, ok
from tests.devices.classpad.test_classpad_main import hard, started
from tests.devices.classpad.test_classpad_traced import app_with, labels

from cassim.devices.classpad import gsolve
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.scene import Fill, Segments

PARABOLA, LINE = ("y=", "x^2-4", ""), ("y=", "x", "")


def keys(app: ClassPadApp, *names: str) -> None:
    for name in names:
        app.press(hard(name))


def shapes(app: ClassPadApp, kind: type) -> list[Any]:
    layer = app._with_analysis(app.graph.scene(308, 184)).layer("analysis")
    assert layer is not None
    return [shape for shape in layer.shapes if isinstance(shape, kind)]


def test_the_integral_between_roots() -> None:
    """AV6: with two graphs it asks which; Lower on the first root, ▶ to the next; ∫dx is
    -10.67 and the area 10.67."""
    app = app_with(PARABOLA, LINE)
    app.start_gsolve("integral_root")
    assert app.analysis is not None
    assert app.analysis.action == "pick"
    keys(app, "EXE")
    assert app.analysis.given[0] == pytest.approx(-2)
    assert "Lower" in labels(app)
    keys(app, "EXE")
    assert "Upper" in labels(app)
    keys(app, "EXE")  # still on the lower root: nothing between
    assert not app.analysis.found
    lines = [s for s in shapes(app, Segments) if s.stroke.colour == "sketch"]
    assert [s.stroke.dotted for s in lines] == [True, False]  # the pointer's, the fixed one's
    keys(app, "▶", "EXE")
    text = next(t for t in labels(app) if t.startswith("Lower="))
    assert text == "Lower=-2   Upper=2\n∫dx=-10.666667   Area=10.6666667"
    assert any(fill.colour == "curve1" for fill in shapes(app, Fill))


def test_the_integral_between_intersections() -> None:
    """AV6: no choice with two graphs; ∫dx=-11.682133 and the area 11.6821326."""
    app = app_with(PARABOLA, LINE)
    app.start_gsolve("integral_meet")
    assert sum(t.startswith(("y1=", "y2=")) for t in labels(app)) == 2
    keys(app, "EXE", "▶", "EXE")
    assert any(t.endswith("∫dx=-11.682133   Area=11.6821326") for t in labels(app))
    shaded = next(f for f in shapes(app, Fill) if f.colour == "curve1")
    window = app.graph.window
    on_line = window.to_screen(0.0, 0.0, 308, 184)  # the edge follows y = x, not the axis
    assert min(math.dist(p, on_line) for p in shaded.points) < 2


def test_the_area_over_several_roots_counts_each_part() -> None:
    (found,) = gsolve.solve("integral_root", lambda x: x**3 - x, DEFAULT_WINDOW, given=(-1, 1))
    assert found.value == pytest.approx(0, abs=1e-9)
    assert found.area == pytest.approx(0.5)


def test_fewer_than_two_roots_are_not_found() -> None:
    app = app_with(LINE)
    app.start_gsolve("integral_root")
    page: Any = app.page
    assert page.dialogs[-1].content.value == gsolve.NOT_FOUND
    assert app.analysis is None
    app.start_gsolve("integral_meet")
    shell: Any = app.shell
    assert "two graphs" in shell.notices[-1][1]


def test_the_volume_of_revolution() -> None:
    """AV7: x²-4 from 0 to 2 gives 53.6165146; a digit opens Enter Value with both bounds, and
    the curve and its reflection are shaded."""
    app = app_with(PARABOLA)
    app.start_gsolve("volume")
    keys(app, "0")
    lower, upper = dialog_fields(app)
    assert (lower.label, lower.value, upper.label) == ("Lower", "0", "Upper")
    upper.value = "2"
    ok(app)
    assert any(t.endswith("π∫f(x)²dx=53.6165146") for t in labels(app))
    fill = next(f for f in shapes(app, Fill) if f.colour == "curve1")
    middle = app.graph.window.to_screen(0, 0, 308, 184)[1]
    ys = [y for _, y in fill.points]
    assert max(ys) - middle == pytest.approx(middle - min(ys))


def test_distance_between_two_taps() -> None:
    """AV7: taps go to the nearest dot, and (0,-2) to (4,2) gives D=5.65685424949238."""
    app = app_with(PARABOLA)
    app.start_gsolve("distance")
    assert app.sketch_tool == "distance"
    app._sketch_tap(0.01, -2.01)
    app._sketch_tap(3.99, 2.01)
    assert app.sketch_message == "D=5.65685424949238"
    assert app.sketch_tool is None
    assert [mark.kind for mark in app.sketches] == ["cross", "cross"]
    layer = app._sketch_layer(308, 184)
    assert sum(isinstance(s, Segments) for s in layer.shapes) == 2


def test_another_item_ends_distance() -> None:
    app = app_with(PARABOLA)
    app.start_gsolve("distance")
    app.start_gsolve("root")
    assert app.sketch_tool is None
    assert started().sketch_tool is None
