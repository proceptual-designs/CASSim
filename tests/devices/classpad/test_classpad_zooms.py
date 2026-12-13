"""The ClassPad's Zoom menu (SDD-16 section 5; FR-GRAPH-002)."""

from __future__ import annotations

import math

import pytest

from cassim.devices.classpad import zooms
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW, Scales
from cassim.graph.sampling import Window


def test_the_quick_windows() -> None:
    """Emulator check 2, rows I12 and I18: each Quick zoom's window and scales."""
    assert zooms.quick("quick_standard") == (Window(-10, 10, -10, 10), Scales(1, 1))
    assert zooms.quick("quick_x2") == (Window(-7.7, 7.7, -12, 80), Scales(2, 5))
    assert zooms.quick("quick_minus_x2") == (Window(-7.7, 7.7, -80, 12), Scales(2, 5))
    assert zooms.quick("quick_log") == (Window(-2, 13.4, -4.6, 4.6), Scales(2, 1))
    exp, _ = zooms.quick("quick_exp")
    assert exp == Window(-2.2, 2.2, -1.4, 9)
    assert zooms.dots(exp) == pytest.approx((0.0142857142857143, 0.0565217391304348))
    trig, scales = zooms.quick("quick_trig")
    assert trig.x_max == pytest.approx(12.0951317163207)
    assert scales.x == pytest.approx(math.pi / 2)
    assert zooms.dots(trig)[0] == pytest.approx(0.0785398163397448)
    assert (trig.y_min, trig.y_max) == (-2.1, 2.1)
    degree, scales = zooms.quick("quick_trig", "degree")
    assert (degree.x_max, scales.x) == (pytest.approx(693), 90)
    standard, _ = zooms.quick("quick_standard")
    assert zooms.dots(standard) == pytest.approx((0.0649350649350649, 0.108695652173913))


def test_zoom_in_and_out_by_the_factors_about_the_middle() -> None:
    w = Window(0, 10, -2, 2)
    inside = zooms.by_factor(w, 2, 4, zoom_in=True)
    assert (inside.x_min, inside.x_max, inside.y_min, inside.y_max) == (2.5, 7.5, -0.5, 0.5)
    assert zooms.by_factor(inside, 2, 4, zoom_in=False) == w
    with pytest.raises(ValueError, match="factors"):
        zooms.by_factor(w, 0, 1, zoom_in=True)


def test_auto_square_integer_and_round() -> None:
    """Emulator check 2, rows I12 and I17: Auto fits y with no padding, Square widens x to y's
    dot, Integer is 308 by 184 dots of 1; the default window's dot is 0.05 both ways."""
    assert zooms.dots(DEFAULT_WINDOW) == pytest.approx((0.05, 0.05))
    fitted = zooms.auto(DEFAULT_WINDOW, [lambda x: x**3 - 3 * x])
    assert (fitted.x_min, fitted.x_max) == (DEFAULT_WINDOW.x_min, DEFAULT_WINDOW.x_max)
    assert (fitted.y_min, fitted.y_max) == (pytest.approx(-433.433), pytest.approx(433.433))
    assert zooms.dots(fitted)[1] == pytest.approx(4.71122826086957)
    assert zooms.auto(DEFAULT_WINDOW, []) == DEFAULT_WINDOW
    assert zooms.square(DEFAULT_WINDOW) == DEFAULT_WINDOW
    standard = Window(-10, 10, -10, 10)
    assert zooms.square(standard).x_max == pytest.approx(16.7391304347826)
    whole = zooms.integer(DEFAULT_WINDOW)
    assert whole == Window(-154, 154, -92, 92)
    assert zooms.integer(Window(0.4, 10.4, -3, 3)).x_min == 5 - 154


def test_round_keeps_the_centres_and_rounds_both_dots() -> None:
    """Emulator check 4, P7: x's dot to one figure, 154 dots each side of x's centre; y's dot
    (y max - y min)/92 to one figure, 92 dots each side (the y rule is a guess fitting all
    three windows the emulator was given)."""
    assert zooms.rounded(DEFAULT_WINDOW) == Window(-7.7, 7.7, -9.2, 9.2)
    assert zooms.rounded(Window(-3, 3, -5, 5)) == Window(-3.08, 3.08, -9.2, 9.2)
    assert zooms.rounded(Window(-1, 10, -2, 2)) == Window(-1.66, 10.66, -3.68, 3.68)
    assert zooms.dots(zooms.rounded(Window(-1, 10, -2, 2))) == pytest.approx((0.04, 0.04))


def test_box_zooms_into_the_rectangle_dragged() -> None:
    w = Window(-10, 10, -5, 5)  # on a 200 by 100 plot: 10 px a unit
    inside = zooms.box(w, 200, 100, (100, 50), (150, 20))
    assert inside == Window(0, 5, 0, 3)
    assert zooms.box(w, 200, 100, (10, 10), (11, 40)) is None  # too thin: a tap


def test_round_cuts_the_y_dot_to_one_figure() -> None:
    """Check 4, Q7: y's dot is cut, not rounded: y −30 … 30 gives 0.6 (±55.2), and y −1 … 3
    gives 0.04 about 1."""
    assert zooms.rounded(Window(-7.7, 7.7, -30, 30)).y_max == pytest.approx(55.2)
    window = zooms.rounded(Window(-7.7, 7.7, -1, 3))
    assert (window.y_min, window.y_max) == pytest.approx((-2.68, 4.68))
