"""FR-GRAPH-001: differential equations and sequences, worked out without a page."""

import math

import pytest

from cassim.graph import diffeq, sequences
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Segments, Stroke

SPAN = (-10.0, 10.0, 0.1)


def growth(_x: float, y: float) -> float:
    return 0.5 * y


def test_eulers_method_runs_both_ways_from_the_start() -> None:
    """Emulator run 12, AF6: y1'=0.5·y1 through (0,1), Euler, x from -10 to 10 by 0.1."""
    points = diffeq.solution(growth, (0, 1), SPAN, diffeq.Method())
    assert len(points) == 201
    assert points[100] == (0, 1)
    assert points[101] == pytest.approx((0.1, 1.05))
    assert points[99] == pytest.approx((-0.1, 0.95))
    assert points[110][1] == pytest.approx(1.05**10)
    assert [x for x, _ in points] == sorted(x for x, _ in points)
    top = next(x for x, y in points if y > 20 / 3)
    assert 3.8 <= top <= 4.0  # leaves the top of the Standard window at about 3.8


def test_runge_kutta_and_more_iterations_come_closer() -> None:
    exact = math.exp(5)

    def end(how: diffeq.Method) -> float:
        return abs(diffeq.solution(growth, (0, 1), SPAN, how)[-1][1] - exact)

    euler = end(diffeq.Method())
    assert end(diffeq.Method(iterations=10)) < euler / 5
    assert end(diffeq.Method(method=diffeq.RUNGE_KUTTA)) < 1e-3


def test_a_solution_stops_where_its_slope_is_undefined_or_it_runs_away() -> None:
    points = diffeq.solution(lambda x, _: 1 / x, (1, 0), (-10, 10, 0.5), diffeq.Method())
    assert min(x for x, _ in points) == pytest.approx(0)  # and no further: 1/0
    runaway = diffeq.solution(lambda _, y: y * y, (0, 1), SPAN, diffeq.Method())
    assert runaway[-1][0] < 3
    assert all(math.isfinite(y) for _, y in runaway)
    assert diffeq.solution(growth, (20, 1), SPAN, diffeq.Method())[-1][0] <= 10


def test_the_slope_field_is_as_dense_as_asked_with_equal_segments() -> None:
    """14 across (AF6); a slope is as it looks in the window, not in graph units."""
    viewport = Viewport(Window(-10, 10, -5, 5), 280, 280)
    (field,) = diffeq.slope_field(lambda _x, _y: 1, viewport, 14, Stroke())
    assert isinstance(field, Segments)
    pairs = list(zip(field.points[::2], field.points[1::2], strict=True))
    assert len(pairs) == 14 * 14
    (x0, y0), (x1, y1) = pairs[0]
    assert (y0 - y1) / (x1 - x0) == pytest.approx(2)  # y is stretched twice as much as x
    assert math.dist(*pairs[0]) == pytest.approx(12)
    (gap,) = diffeq.slope_field(lambda x, _: 1 if x > 0 else 1 / 0, viewport, 14, Stroke())
    assert len(gap.points) == 14 * 14  # none where it is undefined


def rule(number: int, text: str, function, initial=(), **span: int) -> sequences.Rule:
    return sequences.Rule(function, sequences.read_rule(number, text)[1], initial, **span)


def test_a_recurrence_gives_the_devices_terms() -> None:
    """Emulator run 12, AF1 and AF4: 2, 2.6, 3.08 … and u1(5) = 3.7712."""
    text, uses = sequences.read_rule(1, "u1(n-1)*0.8+1")
    assert (text, uses) == ("(uterm1)*0.8+1", ((1, 1),))
    found = sequences.terms({1: sequences.Rule(lambda _, a: a * 0.8 + 1, uses, (2,))}, 1)
    assert len(found) == 99
    assert [round(value or 0, 4) for _, value in found[:5]] == [2, 2.6, 3.08, 3.464, 3.7712]


def test_fibonacci_an_explicit_rule_and_two_sequences_together() -> None:
    fib = rule(1, "u1(n-1)+u1(n−2)", lambda _, a, b: a + b, (1, 1), high=30)
    assert sequences.terms({1: fib}, 1)[-1] == (30, 832040)
    square = rule(2, "n^2", lambda n, _: n * n, low=0, high=3)
    assert sequences.terms({2: square}, 2) == [(0, 0), (1, 1), (2, 4), (3, 9)]
    # predator and prey: each uses the other's last term
    a = rule(1, "u1(n-1)+u2(n-1)", lambda _, p, q: p + q, (1,), high=4)
    b = rule(2, "u1(n-1)", lambda _, p: p, (1,), high=4)
    assert [value for _, value in sequences.terms({1: a, 2: b}, 1)] == [1, 2, 3, 5]


def test_undefined_terms_and_sequences_that_need_each_other_give_nothing() -> None:
    lone = rule(1, "u1(n-1)+1", lambda _, a: a + 1, high=3)
    assert sequences.terms({1: lone}, 1) == [(1, None), (2, None), (3, None)]
    a = rule(1, "u2(n)", lambda _, p: p, high=2)
    b = rule(2, "u1(n)", lambda _, p: p, high=2)
    assert sequences.terms({1: a, 2: b}, 1) == [(1, None), (2, None)]
    assert sequences.terms_needed(1, ((1, 2), (2, 5))) == 2


@pytest.mark.parametrize("text", ["u1(n)+1", "u1(n+1)", "u1(3)", "u2(2n)"])
def test_a_rule_that_cannot_be_worked_out_says_why(text: str) -> None:
    with pytest.raises(sequences.SequenceError):
        sequences.read_rule(1, text)
