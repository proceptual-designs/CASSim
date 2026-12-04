"""Analysis ▸ Sketch (SDD-16 section 5; FR-GRAPH-003)."""

from __future__ import annotations

import math

import pytest

from cassim.devices.classpad import sketch
from cassim.devices.classpad.sketch import Mark
from cassim.graph.sampling import Window
from cassim.graph.scene import Fill, Label, Segments


def test_the_tangent_and_its_equation() -> None:
    found = sketch.tangent(lambda x: x**2 - x - 2, 1)  # the guide's example
    assert found is not None
    mark, text = found
    assert (mark.kind, mark.slope, mark.at) == ("line", 1, -3)
    assert text == "y=x-3"  # no `1·` (check 2, row I21)
    normal = sketch.tangent(lambda x: x**2 - x - 2, 1, normal=True)
    assert normal is not None
    assert normal[1] == "y=-x-1"


def test_the_normal_and_a_flat_tangents_normal() -> None:
    found = sketch.tangent(lambda x: x**2, 1, normal=True)
    assert found is not None
    mark, text = found
    assert mark.slope == pytest.approx(-0.5)
    assert text == "y=-0.5·x+1.5"
    flat = sketch.tangent(lambda x: x**2, 0, normal=True)
    assert flat is not None
    assert flat[0].kind == "vertical"
    assert flat[1] == "x=0"
    level = sketch.tangent(lambda x: x**2, 0)
    assert level is not None
    assert level[1] == "y=0"


def test_no_tangent_where_the_function_is_undefined() -> None:
    assert sketch.tangent(math.sqrt, -1) is None
    assert sketch.tangent(lambda x: 1 / x, 0) is None


def test_the_sketch_layer_in_pixels() -> None:
    window = Window(-10, 10, -5, 5)  # 200 by 100 px: 10 px a unit
    marks = [
        Mark("point", x=0, y=0),
        Mark("segment", x=0, y=0, x2=5, y2=5),
        Mark("vertical", at=2),
        Mark("line", slope=0, at=1),
    ]
    layer = sketch.layer(marks, window, 200, 100)
    segments, dot = layer.shapes
    assert isinstance(segments, Segments)
    assert segments.stroke.colour == "sketch"  # the device's green ink
    assert isinstance(dot, Fill)  # a point is a tiny dot (follow-up 4)
    assert (99, 49) in dot.points
    assert (150, 0) in segments.points  # the segment's end
    assert (120, 100) in segments.points  # x = 2, bottom
    assert (0, 40) in segments.points  # y = 1 at the left
    assert sketch.layer([], window, 200, 100).shapes == ()


def test_the_menu_is_the_devices_and_nothing_is_greyed() -> None:
    labels = [label for label, _ in sketch.MENU]
    assert labels == [
        "Cls", "Plot", "Line", "Text", "Tangent", "Normal", "Inverse", "Circle", "Vertical",
        "Horizontal",
    ]  # fmt: skip
    assert all(action for _, action in sketch.MENU)


def test_a_circle_and_text_and_what_a_new_window_keeps() -> None:
    window = Window(-10, 10, -5, 5)
    circle = Mark("circle", x=0, y=0, x2=1, y2=0)  # 10 px across
    (ring,) = sketch.layer([circle], window, 200, 100).shapes
    assert isinstance(ring, Segments)
    assert all(math.hypot(x - 100, y - 50) == pytest.approx(10) for x, y in ring.points)
    (words,) = sketch.layer([Mark("text", x=0, y=0, text="A")], window, 200, 100).shapes
    assert isinstance(words, Label)
    assert words.text == "A"
    marks = [
        Mark("segment", x2=1, y2=1),
        Mark("line", slope=1),
        Mark("point"),
        sketch.inverse(lambda y: y, window, name="y1"),
    ]
    kept = sketch.kept_through(marks, lambda _: lambda y: 2 * y, Window(-1, 1, -1, 1))
    assert [m.kind for m in kept] == ["line", "point", "curve"]  # the segment went
    assert kept[-1].points[-1] == (2, 1)  # the inverse sampled again for the new window


def test_inverse_is_x_as_the_function_of_y_with_gaps_where_undefined() -> None:
    window = Window(-10, 10, -5, 5)
    mark = sketch.inverse(lambda y: y**2 - y - 2, window, steps=10)  # the guide's example
    assert mark.kind == "curve"
    assert mark.points[0] == (28, -5)  # y = -5 gives x = 25 + 5 - 2, within a width of it
    assert mark.points[5] == (-2, 0)
    gaps = sketch.inverse(math.sqrt, window, steps=10)
    assert gaps.points[0] is None  # √(-5)
    assert gaps.points[-1] == pytest.approx((math.sqrt(5), 5))
    (segments,) = sketch.layer([gaps], window, 200, 100).shapes
    assert isinstance(segments, Segments)
    assert len(segments.points) == 10  # y = 0 to 5: five pieces, two ends each


def test_inverse_breaks_at_a_pole_and_a_jump() -> None:
    window = Window(-10, 10, -3.8, 3.8)
    pole = sketch.inverse(lambda y: 1 / y if y else math.inf, window, steps=320)
    pieces = sketch.layer([pole], window, 200, 100).shapes[0]
    assert isinstance(pieces, Segments)
    for a, b in zip(pieces.points[::2], pieces.points[1::2], strict=True):
        assert abs(a[0] - b[0]) < 200
    jump = sketch.inverse(math.tan, window, steps=320)
    near = [p for p in jump.points if p is not None]
    assert all(-30 <= x <= 30 for x, _ in near)
    assert None in jump.points[1:-1]  # broken at y = ±π/2
