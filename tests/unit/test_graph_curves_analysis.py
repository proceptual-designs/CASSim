"""FR-GRAPH-003: zeros, turning points, crossings and gradients of curves and relations."""

import math

import pytest

from cassim.graph import curves
from cassim.graph.curves import Implicit, Traced


def ellipse_g(x: float, y: float) -> float:
    return x * x / 9 + y * y / 4 - 1


RING = [(3 * math.cos(t / 40), 2 * math.sin(t / 40)) for t in range(252)]
RELATION = Implicit(ellipse_g, [RING])
PARAMETRIC = Traced(lambda t: (3 * math.cos(t), 2 * math.sin(t)), 0, 2 * math.pi)
BOTH = pytest.mark.parametrize("ellipse", [RELATION, PARAMETRIC], ids=["relation", "parametric"])


def line(f) -> Traced:
    return Traced(lambda x: (x, f(x)), -10, 10, function=f)


@BOTH
def test_zeros_within_the_bounds(ellipse: curves.Curve) -> None:
    assert curves.zeros(ellipse, -5, 5) == [pytest.approx((-3, 0)), pytest.approx((3, 0))]
    assert curves.zeros(ellipse, 0, 5) == [pytest.approx((3, 0))]
    assert curves.zeros(ellipse, -1, 1) == []


@BOTH
def test_highest_and_lowest_also_at_a_bound(ellipse: curves.Curve) -> None:
    assert curves.turning_point(ellipse, -3, 3, highest=True) == pytest.approx((0, 2), abs=1e-6)
    assert curves.turning_point(ellipse, -3, 3, highest=False) == pytest.approx((0, -2), abs=1e-6)
    at_bound = (1.5, 2 * math.sqrt(0.75))
    assert curves.turning_point(ellipse, 1.5, 3, highest=True) == pytest.approx(at_bound, abs=1e-6)
    assert curves.turning_point(ellipse, 4, 5, highest=True) is None


@BOTH
def test_crossings_with_a_line_a_relation_and_a_curve(ellipse: curves.Curve) -> None:
    x = math.sqrt(1 / (1 / 9 + 1 / 4))
    both = [pytest.approx((-x, -x)), pytest.approx((x, x))]
    assert curves.crossings(ellipse, line(lambda v: v), -5, 5) == both
    assert curves.crossings(line(lambda v: v), ellipse, 0, 5) == [both[1]]
    # x² + y² = 5 meets it at x² = 9/5, y² = 16/5
    a, b = 3 / math.sqrt(5), 4 / math.sqrt(5)
    root = math.sqrt(5)
    turn = [(root * math.cos(t / 40), root * math.sin(t / 40)) for t in range(252)]
    circle = Implicit(lambda p, q: p * p + q * q - 5, [turn])
    drawn = Traced(lambda t: (root * math.cos(t), root * math.sin(t)), 0, 2 * math.pi)
    for other in (circle, drawn):
        found = curves.crossings(ellipse, other, -5, 5)
        assert sorted((abs(p), abs(q)) for p, q in found) == [pytest.approx((a, b))] * 4


@BOTH
def test_the_gradient_on_the_side_that_was_clicked(ellipse: curves.Curve) -> None:
    y = 2 * math.sqrt(0.75)
    slope = -(1.5 / 9) / (y / 4)
    assert curves.gradient(ellipse, (1.5, 3)) == (pytest.approx((1.5, y)), pytest.approx(slope))
    assert curves.gradient(ellipse, (1.5, -3)) == (pytest.approx((1.5, -y)), pytest.approx(-slope))
    assert curves.gradient(ellipse, (4, 0)) is None


def test_touches_count_and_jumps_do_not() -> None:
    assert curves.roots(lambda x: (x - 1.23) ** 2, 0, 3) == [pytest.approx(1.23, abs=1e-6)]
    assert curves.roots(math.tan, 1, 2) == []
    assert curves.roots(lambda _: 0.0, 0, 1) == []


def test_the_one_nearest_the_middle_is_taken() -> None:
    points = [(-3.0, 0.0), (3.0, 0.0)]
    assert curves.nearest_middle(points, -4, 4) == (-3, 0)
    assert curves.nearest_middle(points, 0, 4) == (3, 0)
    assert curves.nearest_middle([], 0, 4) is None
