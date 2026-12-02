"""The ClassPad's Zoom menu (SDD-16 section 5; FR-GRAPH-002)."""

from __future__ import annotations

import math

import pytest

from cassim.devices.classpad import zooms
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW
from cassim.graph.sampling import Window


def test_the_quick_windows() -> None:
    assert zooms.quick("quick_standard") == Window(-10, 10, -10, 10)
    assert zooms.quick("quick_x2") == Window(-7.7, 7.7, -12, 80)
    trig = zooms.quick("quick_trig")
    assert trig.x_max == pytest.approx(7.7 * math.pi / 2)
    assert (trig.y_min, trig.y_max) == (-2.1, 2.1)
    assert zooms.quick("quick_trig", "degree").x_max == pytest.approx(693)


def test_zoom_in_and_out_by_the_factors_about_the_middle() -> None:
    w = Window(0, 10, -2, 2)
    inside = zooms.by_factor(w, 2, 4, zoom_in=True)
    assert (inside.x_min, inside.x_max, inside.y_min, inside.y_max) == (2.5, 7.5, -0.5, 0.5)
    assert zooms.by_factor(inside, 2, 4, zoom_in=False) == w
    with pytest.raises(ValueError, match="factors"):
        zooms.by_factor(w, 0, 1, zoom_in=True)


def test_auto_square_integer_and_round() -> None:
    fitted = zooms.auto(Window(-2, 2, -1, 1), [lambda x: x**2])
    assert fitted.x_min == -2
    assert fitted.y_min < 0
    assert fitted.y_max > 4  # x² reaches 4 at the ends
    down = 160.0
    sq = zooms.square(DEFAULT_WINDOW, down)
    assert (sq.y_min, sq.y_max) == (DEFAULT_WINDOW.y_min, DEFAULT_WINDOW.y_max)
    x_dot = (sq.x_max - sq.x_min) / zooms.DOTS_ACROSS
    y_dot = (sq.y_max - sq.y_min) / down
    assert x_dot == pytest.approx(y_dot)
    whole = zooms.integer(Window(0.4, 10.4, -3, 3), down)
    assert (whole.x_max - whole.x_min) / zooms.DOTS_ACROSS == 1
    assert (whole.y_max - whole.y_min) / down == 1
    assert (whole.x_min + whole.x_max) / 2 == 5
    tidy = zooms.rounded(Window(-7.71234, 7.70987, -1, 1))  # a dot is about 0.05
    assert (tidy.x_min, tidy.x_max) == (-7.71, 7.71)


def test_box_zooms_into_the_rectangle_dragged() -> None:
    w = Window(-10, 10, -5, 5)  # on a 200 by 100 plot: 10 px a unit
    inside = zooms.box(w, 200, 100, (100, 50), (150, 20))
    assert inside == Window(0, 5, 0, 3)
    assert zooms.box(w, 200, 100, (10, 10), (11, 40)) is None  # too thin: a tap
