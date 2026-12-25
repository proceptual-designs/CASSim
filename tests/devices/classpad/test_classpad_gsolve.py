"""The ClassPad's G-Solve and Trace (SDD-16 section 5; FR-GRAPH-002, FR-GRAPH-003): every answer
across the View Window, left to right, from functions whose answers are known."""

from __future__ import annotations

import math
import subprocess
import sys

import pytest

from cassim.devices.classpad import gsolve
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW
from cassim.graph.sampling import Window


def cubic(x: float) -> float:
    return x**3 - 3 * x  # roots 0, ±√3; max at x=-1 (y=2), min at x=1 (y=-2); inflection at 0


def xs(found: list[gsolve.Found]) -> list[float]:
    return [f.x for f in found]


def test_root_finds_every_root_left_to_right() -> None:
    found = gsolve.solve("root", cubic, DEFAULT_WINDOW)
    assert xs(found) == pytest.approx([-math.sqrt(3), 0, math.sqrt(3)], abs=1e-8)
    assert all(f.y == 0 for f in found)


def test_a_root_that_touches_the_axis_is_found() -> None:
    found = gsolve.solve("root", lambda x: (x - 1) ** 2, DEFAULT_WINDOW)
    assert xs(found) == pytest.approx([1.0], abs=1e-4)


def test_a_pole_is_not_a_root() -> None:
    """1/x changes sign at 0 but is never zero."""
    found = gsolve.solve("root", lambda x: 1 / x if x else math.inf, DEFAULT_WINDOW)
    assert found == []


def test_max_min_and_inflection() -> None:
    (top,) = gsolve.solve("max", cubic, DEFAULT_WINDOW)
    assert (top.x, top.y) == pytest.approx((-1, 2), abs=1e-6)
    (bottom,) = gsolve.solve("min", cubic, DEFAULT_WINDOW)
    assert (bottom.x, bottom.y) == pytest.approx((1, -2), abs=1e-6)
    (bend,) = gsolve.solve("inflection", cubic, DEFAULT_WINDOW)
    assert (bend.x, bend.y) == pytest.approx((0, 0), abs=1e-5)


def test_sin_has_its_turning_points_in_order_across_the_window() -> None:
    maxima = gsolve.solve("max", math.sin, DEFAULT_WINDOW)
    assert xs(maxima) == pytest.approx([-3 * math.pi / 2, math.pi / 2], abs=1e-6)
    roots = gsolve.solve("root", math.sin, DEFAULT_WINDOW)
    assert xs(roots) == pytest.approx([n * math.pi for n in (-2, -1, 0, 1, 2)], abs=1e-8)


def test_intersection_y_cal_x_cal_and_y_intercept() -> None:
    found = gsolve.solve("intersection", cubic, DEFAULT_WINDOW, other=lambda x: x)
    assert xs(found) == pytest.approx([-2, 0, 2], abs=1e-8)
    assert [f.y for f in found] == pytest.approx([-2, 0, 2], abs=1e-8)
    (point,) = gsolve.solve("y_cal", cubic, DEFAULT_WINDOW, given=(2.0,))
    assert point.y == pytest.approx(2)
    x_cal = gsolve.solve("x_cal", cubic, DEFAULT_WINDOW, given=(2.0,))
    assert xs(x_cal) == pytest.approx([-1, 2], abs=1e-4)  # -1 touches y=2
    assert all(f.y == 2 for f in x_cal)
    (crossing,) = gsolve.solve("y_intercept", lambda x: x + 3, DEFAULT_WINDOW)
    assert (crossing.x, crossing.y) == (0, 3)
    away = Window(1, 5, -1, 1)
    assert gsolve.solve("y_intercept", cubic, away) == []


def test_fmax_and_fmin_over_the_window_and_the_integral_between_bounds() -> None:
    """fMax and fMin look across the range the Graph window shows (the user's guide)."""
    (top,) = gsolve.solve("fmax", cubic, Window(-3, 0, -5, 5))
    assert (top.x, top.y) == pytest.approx((-1, 2), abs=1e-6)
    (end,) = gsolve.solve("fmax", cubic, Window(0, 3, -5, 5))  # an end wins
    assert (end.x, end.y) == pytest.approx((3, 18))
    (bottom,) = gsolve.solve("fmin", cubic, Window(0, 3, -5, 5))
    assert (bottom.x, bottom.y) == pytest.approx((1, -2), abs=1e-6)
    (area,) = gsolve.solve("integral", lambda x: x**2, DEFAULT_WINDOW, given=(0.0, 3.0))
    assert area.value == pytest.approx(9)
    assert (area.lower, area.upper) == (0, 3)


def test_a_pole_in_the_window_does_not_spoil_the_other_answers() -> None:
    """tan x has poles at odd multiples of π/2: they are not roots, turning points or
    inflections, and they do not stop the real ones being found (review, 2026-12-03)."""
    multiples = [n * math.pi for n in (-2, -1, 0, 1, 2)]
    assert xs(gsolve.solve("root", math.tan, DEFAULT_WINDOW)) == pytest.approx(multiples)
    assert xs(gsolve.solve("inflection", math.tan, DEFAULT_WINDOW)) == pytest.approx(
        multiples, abs=1e-5
    )
    assert gsolve.solve("max", math.tan, DEFAULT_WINDOW) == []
    x_cal = gsolve.solve("x_cal", math.tan, DEFAULT_WINDOW, given=(1.0,))
    assert len(x_cal) == 5  # π/4 + nπ in the window
    (top,) = gsolve.solve("max", lambda x: 1 / (x * x - 1), DEFAULT_WINDOW)
    assert (top.x, top.y) == pytest.approx((0, -1), abs=1e-9)
    assert xs(gsolve.solve("root", lambda x: 1 / (x - 0.3) - 1, DEFAULT_WINDOW)) == [
        pytest.approx(1.3)
    ]


def test_no_answer_is_an_empty_list() -> None:
    assert gsolve.solve("root", lambda x: x**2 + 1, DEFAULT_WINDOW) == []
    assert gsolve.solve("max", lambda x: x, DEFAULT_WINDOW) == []
    assert gsolve.solve("intersection", cubic, DEFAULT_WINDOW) == []  # no second graph
    with pytest.raises(ValueError, match="unknown"):
        gsolve.solve("nothing", cubic, DEFAULT_WINDOW)


def test_the_readout_and_trace() -> None:
    """Emulator check 2, rows I2, I5 and I9: eight significant digits, seven for a negative
    number; ∫dx's bounds above its value; Trace moves two dots (0.1) a press."""
    assert gsolve.readout("root", gsolve.Found(math.sqrt(3), 1e-16)) == "xc=1.7320508   yc=0"
    assert gsolve.readout("root", gsolve.Found(-math.sqrt(3), 0)) == "xc=-1.732051   yc=0"
    assert gsolve.readout("fmax", gsolve.Found(7.7, 433.433)) == "xc=7.7   yc=433.433"
    found = gsolve.Found(1, 0, value=0.859375, lower=-1.5, upper=1)
    assert gsolve.readout("integral", found) == "Lower=-1.5   Upper=1\n∫dx=0.859375"
    assert gsolve.point_label(gsolve.Found(-1, 2)) == "(-1,2)"
    assert gsolve.number(-0.000125) == "-1.25ᴇ-4"
    step = gsolve.trace_step(DEFAULT_WINDOW, 308)
    assert step == pytest.approx(0.1)
    traced = gsolve.trace_point(cubic, 2.0)
    assert traced == gsolve.Found(2.0, 2.0)
    assert gsolve.trace_point(math.sqrt, -1.0) is None


def test_the_menu_follows_the_guide_and_the_module_loads_no_sympy() -> None:
    assert [label for _, label, _ in gsolve.ITEMS] == [
        "Root", "Max", "Min", "fMax", "fMin", "y-Intercept", "Intersection", "y-Cal",
        "x-Cal", "Inflection", "∫dx", "∫dx Root", "∫dx Intersection", "Distance", "π∫f(x)²dx",
    ]  # fmt: skip
    check = "import sys, cassim.devices.classpad.gsolve; print('sympy' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "False"  # the graph screen writes numbers without SymPy


def test_answers_are_good_to_the_ten_digits_shown() -> None:
    """Golden section alone gives x to about 10⁻⁸: the readout would show -0.9999999932."""
    (top,) = gsolve.solve("max", math.sin, Window(0, 3, -2, 2))
    assert top.x == pytest.approx(math.pi / 2, abs=1e-11)
    assert gsolve.readout("max", top) == "xc=1.5707963   yc=1"
    (bottom,) = gsolve.solve("min", cubic, DEFAULT_WINDOW)
    assert gsolve.readout("min", bottom) == "xc=1   yc=-2"
    roots = gsolve.solve("root", cubic, DEFAULT_WINDOW)
    assert roots[-1].x == pytest.approx(math.sqrt(3), abs=1e-11)
    assert gsolve.readout("root", roots[-1]) == "xc=1.7320508   yc=0"


def test_a_steep_turning_point_and_an_inflection_on_a_sample_are_found() -> None:
    """Golden section misses 100 - x²'s top by more than the near bracket, and x³'s bend is
    exactly 0 at the sample x = 0 in a window the same both sides of 0 (code review, batch
    2026-12-03)."""
    window = Window(-10, 10, -10, 10)
    for top in (100.0, 1000.0):
        assert [(f.x, f.y) for f in gsolve.solve("max", lambda x, t=top: t - x * x, window)] == [
            (pytest.approx(0, abs=1e-9), pytest.approx(top))
        ]
        found = gsolve.solve("fmax", lambda x, t=top: t - x * x, window)
        assert (found[0].x, found[0].y) == (pytest.approx(0, abs=1e-9), pytest.approx(top))
    assert [f.x for f in gsolve.solve("inflection", lambda x: x**3, window)] == [
        pytest.approx(0, abs=1e-9)
    ]
    assert [f.x for f in gsolve.solve("inflection", cubic, window)] == [pytest.approx(0, abs=1e-9)]
    assert len(gsolve.solve("inflection", math.sin, window)) == 7
    assert [f.y for f in gsolve.solve("max", lambda x: 1 / (x * x - 1), Window(-3, 3, -5, 5))] == [
        pytest.approx(-1)
    ]  # the poles at ±1 are not turning points


def test_one_undefined_intersection_keeps_the_others() -> None:
    def holed(x: float) -> float:  # (x² - 1)/(x - 1), undefined at 1
        return (x * x - 1) / (x - 1)

    found = gsolve.solve("intersection", holed, Window(-5, 5, -5, 5), other=lambda x: x * x - 1)
    assert [f.x for f in found] == [pytest.approx(-1), pytest.approx(2)]
