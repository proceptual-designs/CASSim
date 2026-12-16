# Requirements traced here: NFR-PORT-002, NFR-PORT-003
"""Scale instead of rebuild (SDD-15 section 8.6, `cassim.app.fit`): the rule that decides, and
the box that draws a part laid out at one size at another."""

import flet as ft
import pytest

from cassim.app.fit import LEAST_FIT, MOST_FIT, Fitted, fits, reported
from cassim.app.shell import BrowserOffers


@pytest.mark.parametrize(
    ("built", "wanted", "scaled"),
    [
        (1.0, 1.0, True),
        (1.09, 0.98, True),  # the Noether's keys as a phone's bars show (412x860 to 412x800)
        (1.0, LEAST_FIT, True),
        (1.0, MOST_FIT, True),
        (1.0, LEAST_FIT - 0.01, False),  # much smaller: laid out again, the text at its size
        (1.0, MOST_FIT + 0.01, False),
        (2.0, 1.0, False),  # a turn, or a window halved
        (0.0, 1.0, False),  # never laid out
        (1.0, 0.0, False),
    ],
)
def test_a_small_change_scales_and_a_large_one_lays_out_again(
    built: float, wanted: float, *, scaled: bool
) -> None:
    assert fits(built, wanted) is scaled


def test_the_range_covers_a_phones_system_bars() -> None:
    """The bars take 72 px of a Pixel 6's 915: a part that takes all the height they take
    shrinks by 8%, inside the range, and the range is about as wide either way."""
    assert fits(1.0, (915 - 72) / 915)
    assert pytest.approx(1 - LEAST_FIT) == MOST_FIT - 1


def test_a_fitted_box_takes_its_scaled_size_and_scales_from_its_top_left() -> None:
    content = ft.Container(width=300, height=400)
    box = Fitted(content, 300, 400)
    assert (box.control.width, box.control.height) == (300, 400)
    box.fit(0.9)
    assert (box.control.width, box.control.height) == pytest.approx((270, 360))
    scale = box.inner.scale
    assert isinstance(scale, ft.Scale)
    assert (scale.scale_x, scale.scale_y) == (0.9, 0.9)
    assert scale.alignment == ft.Alignment.TOP_LEFT
    assert box.inner.content is content  # the content itself is untouched
    # laid out in a Stack with only its left and top given, so at its own size, not squeezed
    assert (box.inner.left, box.inner.top, box.inner.right, box.inner.bottom) == (0, 0, None, None)
    box.laid_out(320, 420)
    assert box.factor == 1.0
    assert (box.control.width, box.control.height) == (320, 420)


def test_a_report_counts_only_what_a_layout_depends_on() -> None:
    before = reported(BrowserOffers())
    assert reported(BrowserOffers(offline_message="Offline")) == before  # words, not layout
    assert reported(BrowserOffers(safe_area=(24.0, 0.0, 0.0, 0.0))) != before
