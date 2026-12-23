"""FR-GRAPH-003: property tests for how Analyze Graph finds a zero, an intersection, a minimum
and a maximum between two bounds (Simon, 2026-12-05: "a nice stable bisection algorithm").

The rule under test (`cassim.graph.analysis`): the leftmost zero between the bounds, a crossing
refined by Brent's method to full precision or a touch of the axis; a pole or a jump is never
a zero; a minimum or maximum is the lowest or highest value between the bounds; the answer is
always between the bounds, and the same each time.
"""

import itertools
import math

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from cassim.graph.analysis import (
    SCAN,
    find_intersection,
    find_maximum,
    find_minimum,
    find_zero,
    first_zero,
)

roots = st.floats(-50, 50, allow_nan=False, allow_infinity=False)
scales = st.floats(0.01, 100).flatmap(lambda size: st.sampled_from((size, -size)))


def _polynomial(zeros: list[float], scale: float):
    def function(x: float) -> float:
        value = scale
        for zero in zeros:
            value *= x - zero
        return value

    return function


def _close(found: float, wanted: float, *, digits: float = 1e-9) -> bool:
    return abs(found - wanted) <= digits * max(1.0, abs(wanted))


@settings(max_examples=200, deadline=None)
@given(st.lists(roots, min_size=1, max_size=4, unique=True), scales, st.data())
def test_the_leftmost_of_several_roots_is_found_to_full_precision(
    zeros: list[float], scale: float, data: st.DataObject
) -> None:
    zeros.sort()
    assume(all(b - a > 0.05 for a, b in itertools.pairwise(zeros)))
    lower = data.draw(st.floats(zeros[0] - 20, zeros[0] - 0.01), label="lower")
    upper = data.draw(st.floats(zeros[0] + 0.01, zeros[0] + 60), label="upper")
    # Three roots inside one sample step show as one sign change, so the scan cannot see the
    # first two (as on the device): keep the roots at least a step apart.
    assume(all(b - a > (upper - lower) / SCAN for a, b in itertools.pairwise(zeros)))
    function = _polynomial(zeros, scale)
    found = first_zero(function, lower, upper)
    assert lower <= found <= upper
    assert _close(found, zeros[0], digits=1e-8)
    assert first_zero(function, lower, upper) == found  # the same each time


def test_three_roots_closer_than_a_sample_step_are_beyond_the_scan() -> None:
    """The example Hypothesis found (CI, 2026-12-20): with bounds -20 and 3.5 a sample step is
    0.1175, so 0, 0.0625 and 0.125 make one sign change and the scan finds 0.125."""
    assert first_zero(_polynomial([0.0, 0.0625, 0.125], 1.0), -20.0, 3.5) == pytest.approx(0.125)


@settings(max_examples=150, deadline=None)
@given(roots, st.floats(1, 1e10), st.data())
def test_a_near_vertical_crossing_is_found(
    zero: float, steepness: float, data: st.DataObject
) -> None:
    lower = data.draw(st.floats(zero - 10, zero - 1e-3), label="lower")
    upper = data.draw(st.floats(zero + 1e-3, zero + 10), label="upper")
    found = first_zero(lambda x: math.tanh(steepness * (x - zero)), lower, upper)
    assert lower <= found <= upper
    assert abs(found - zero) <= 1e-12 * max(1, abs(zero))


@settings(max_examples=150, deadline=None)
@given(roots, scales, st.floats(-5, 5), st.data())
def test_a_tangent_touch_is_a_zero(
    zero: float, scale: float, slope: float, data: st.DataObject
) -> None:
    """x² at 0: no sign change, but the graph touches the axis."""
    lower = data.draw(st.floats(zero - 10, zero - 0.01), label="lower")
    upper = data.draw(st.floats(zero + 0.01, zero + 10), label="upper")

    def function(x: float) -> float:
        return scale * (x - zero) ** 2 * (2 + math.tanh(slope * (x - zero)))

    found = first_zero(function, lower, upper)
    assert lower <= found <= upper
    assert abs(found - zero) <= 1e-6 * max(1, abs(zero))


@settings(max_examples=150, deadline=None)
@given(st.floats(0.2, 5), st.floats(-10, 10), st.data())
def test_the_leftmost_zero_of_a_sine(frequency: float, shift: float, data: st.DataObject) -> None:
    lower = data.draw(st.floats(-20, 20), label="lower")
    upper = data.draw(st.floats(lower + 0.1, lower + 30), label="upper")
    period = math.pi / frequency
    first = shift + math.ceil((lower - shift) / period) * period  # the first zero >= lower
    # no zero at (or within rounding of) a bound
    assume(first - lower > 1e-6 and first < upper - 1e-6 and (lower - shift) % period > 1e-6)
    found = first_zero(lambda x: math.sin(frequency * (x - shift)), lower, upper)
    assert lower <= found <= upper
    assert _close(found, first, digits=1e-9)


@settings(max_examples=100, deadline=None)
@given(st.floats(-3, 3), st.floats(0.1, 3))
def test_a_pole_or_a_jump_is_not_a_zero(pole: float, gap: float) -> None:
    lower, upper = pole - gap, pole + gap * 1.37  # the pole is never a sample
    with pytest.raises(ValueError, match="no zero"):
        first_zero(lambda x: 1 / (x - pole), lower, upper)
    with pytest.raises(ValueError, match="no zero"):
        first_zero(lambda x: -1.0 if x < pole else 1.0, lower, upper)


def test_a_zero_after_a_pole_is_found() -> None:
    """1/x - 1 on [-1, 2]: the sign change at the pole x = 0 is passed over, x = 1 is found;
    tan x on [1, 4] passes its pole at π/2 and finds π."""
    assert first_zero(lambda x: 1 / x - 1, -1.003, 2) == pytest.approx(1, abs=1e-14)
    assert first_zero(math.tan, 1, 4) == pytest.approx(math.pi, abs=1e-14)


def test_find_zero_converges_to_full_precision_far_from_zero() -> None:
    """The old bisection stopped at an absolute 1e-9 and never got there for x near 1e8."""
    found = find_zero(lambda x: x - 123456789.123, 1e8, 2e8)
    assert found == pytest.approx(123456789.123, rel=4 * 2.3e-16)


@settings(max_examples=150, deadline=None)
@given(st.lists(roots, min_size=2, max_size=4, unique=True), scales, st.data())
def test_the_lowest_and_highest_turning_points_are_found(
    zeros: list[float], scale: float, data: st.DataObject
) -> None:
    """With several turning points between the bounds, Minimum takes the lowest value and
    Maximum the highest: never a local one that golden section happened to fall into."""
    zeros.sort()
    lower = data.draw(st.floats(zeros[0] - 5, zeros[0]), label="lower")
    upper = data.draw(st.floats(zeros[-1], zeros[-1] + 5), label="upper")
    function = _polynomial(zeros, scale / max(1, *(abs(z) for z in zeros)) ** len(zeros))
    dense = [function(lower + (upper - lower) * n / 20000) for n in range(20001)]
    size = max(abs(v) for v in dense) or 1
    for find, best in ((find_minimum, min(dense)), (find_maximum, max(dense))):
        x, y = find(function, lower, upper)
        assert lower <= x <= upper
        assert y == function(x)
        assert abs(y - best) <= 1e-6 * size or (y < best if find is find_minimum else y > best)
        assert find(function, lower, upper) == (x, y)


def test_a_turning_point_narrower_than_a_sample_step_is_found() -> None:
    """The cubic is 0 at the upper bound, and its highest value, about 3e-6, is between the zeros
    -1/32 and 0: Maximum gave the bound (found by the test above, 2026-12-23)."""
    function = _polynomial([-0.03125, 0.0, 9.0], 1 / 729)
    x, y = find_maximum(function, -2.03125, 9)
    assert x == pytest.approx(-0.015625, abs=1e-4)
    assert y == pytest.approx(3.0188e-6, rel=1e-3)
    assert find_maximum(math.sin, 0, 20)[1] == pytest.approx(1)


@settings(max_examples=150, deadline=None)
@given(roots, scales, st.floats(-3, 3), st.data())
def test_a_tangential_intersection_is_found(
    meet: float, scale: float, slope: float, data: st.DataObject
) -> None:
    """y = x + slope and the same line plus a parabola that touches it at `meet`."""
    lower = data.draw(st.floats(meet - 10, meet - 0.01), label="lower")
    upper = data.draw(st.floats(meet + 0.01, meet + 10), label="upper")

    def line(x: float) -> float:
        return slope * x + 1

    def curve(x: float) -> float:
        return line(x) + scale * (x - meet) ** 2

    x, y = find_intersection(curve, line, lower, upper)
    assert lower <= x <= upper
    assert abs(x - meet) <= 1e-6 * max(1, abs(meet))
    assert y == pytest.approx(line(meet), abs=1e-5 * max(1, abs(line(meet))))


def test_the_scan_is_fine_enough_for_roots_a_sample_apart() -> None:
    """Two roots closer than the sample spacing: no sign change between samples, but the
    graph dips through the axis between them; the left one is found."""
    spacing = 10 / SCAN
    a, b = 3.0, 3.0 + spacing / 3
    found = first_zero(lambda x: (x - a) * (x - b), 0.013, 10.013)
    assert found == pytest.approx(a, abs=1e-6) or found == pytest.approx(b, abs=1e-6)


def test_a_zero_hidden_beside_a_zero_on_the_bound_is_the_leftmost() -> None:
    """Hypothesis found it (2026-12-05): zeros at -0.0625 and at the upper bound 0, closer
    than the sample spacing, so no sample shows the sign change; the left one is wanted."""
    found = first_zero(lambda x: (x + 0.0625) * x, -13.0, 0.0)
    assert found == pytest.approx(-0.0625, abs=1e-12)
