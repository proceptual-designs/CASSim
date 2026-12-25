# Requirements traced here: FR-STAT-004
"""`core.samples`, which Noether's and Cauchy's tests and intervals share, against SciPy: the two
calculators are checked against each other, which says nothing about a formula they share."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from scipy import stats

from cassim.core import samples

DEVIATION = st.floats(0.1, 50)
SIZE = st.integers(2, 60)


@given(DEVIATION, SIZE, DEVIATION, SIZE, st.booleans())
def test_the_spread_of_two_samples_is_scipys(
    s1: float, n1: int, s2: float, n2: int, pooled: bool
) -> None:
    found = samples.two_sample_spread((s1, n1), (s2, n2), pooled=pooled)
    wanted = stats.ttest_ind_from_stats(3.0, s1, n1, 1.0, s2, n2, equal_var=pooled)
    t = 2.0 / found.error
    assert t == pytest.approx(wanted.statistic, rel=1e-9)
    p = samples.p_value(t, lambda x: float(stats.t.cdf(x, found.degrees)), 0)
    assert p == pytest.approx(wanted.pvalue, rel=1e-6, abs=1e-12)
    assert (found.pooled is not None) is pooled


@pytest.mark.parametrize(
    "pair", [((1.0, 1), (1.0, 5)), ((0.0, 5), (0.0, 5)), ((-1.0, 5), (1.0, 5))]
)
def test_samples_with_no_spread_are_refused(pair: tuple) -> None:
    for pooled in (False, True):
        with pytest.raises(ValueError, match=r"\("):
            samples.two_sample_spread(*pair, pooled=pooled)


@given(st.lists(st.tuples(st.integers(-50, 50), st.integers(-50, 50)), min_size=3, max_size=20))
def test_the_line_is_scipys(points: list[tuple[int, int]]) -> None:
    xs, ys = [float(x) for x, _ in points], [float(y) for _, y in points]
    if len(set(xs)) == 1:
        with pytest.raises(ValueError, match="0"):
            samples.fitted_line(xs, ys)
        return
    line, wanted = samples.fitted_line(xs, ys), stats.linregress(xs, ys)
    assert line.slope == pytest.approx(wanted.slope, abs=1e-9)
    assert line.intercept == pytest.approx(wanted.intercept, abs=1e-8)
    if len(set(ys)) > 1:
        assert line.slope_error == pytest.approx(wanted.stderr, abs=1e-6)
        assert line.correlation == pytest.approx(wanted.rvalue, abs=1e-9)
    else:
        assert line.slope_error == 0  # SciPy gives nan
        assert math.isnan(line.correlation)


def test_the_p_value_takes_the_tail_asked_for() -> None:
    below = lambda x: 0.2  # noqa: E731
    assert [samples.p_value(1.0, below, way) for way in (-1, 0, 1)] == [0.2, 0.4, 0.8]
