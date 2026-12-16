# Requirements traced here: NFR-PORT-003, FR-DEV-003
"""A foldable and a phone on its side (SDD-15 section 8.7, `cassim.app.fold`): when the screen
and the keys go into parts of their own, and where."""

import pytest

from cassim.app.fold import (
    Split,
    describe,
    describe_one,
    fold_view,
    handheld_segment,
    one_segment,
    outside,
    segment_pair,
    split_for,
    widest,
)
from cassim.app.sizes import COMPUTER, HANDHELD, TABLET

# A foldable opened like a book (the fold upright, 20 px wide) and in its laptop posture
BOOK = ((0.0, 0.0, 540.0, 800.0), (560.0, 0.0, 540.0, 800.0))
LAPTOP = ((0.0, 0.0, 1100.0, 390.0), (0.0, 410.0, 1100.0, 390.0))
NOETHER_KEYS = 316 / 480  # the Noether's keypad's width over its height


def test_two_segments_side_by_side_put_the_keys_right_of_the_screen() -> None:
    split = split_for(1100, 800, BOOK, view=TABLET, keys_ratio=NOETHER_KEYS)
    assert split == Split(True, BOOK[0], BOOK[1], fold=True)
    assert split.gap == 20  # the fold: nothing is drawn there


def test_two_segments_one_above_the_other_put_the_keys_below() -> None:
    split = split_for(1100, 800, LAPTOP, view=TABLET, keys_ratio=NOETHER_KEYS)
    assert split == Split(False, LAPTOP[0], LAPTOP[1], fold=True)
    assert split.gap == 20


def test_the_segments_order_does_not_matter() -> None:
    assert segment_pair(BOOK[::-1], 1100, 800) == (*BOOK, True)
    assert segment_pair(LAPTOP[::-1], 1100, 800) == (*LAPTOP, False)


@pytest.mark.parametrize(
    "segments",
    [
        (),  # not a foldable
        ((0.0, 0.0, 1100.0, 800.0),),  # flat or shut: one segment
        (*BOOK, (0.0, 0.0, 10.0, 10.0)),  # three
        ((0.0, 0.0, 540.0, 800.0), (560.0, 100.0, 540.0, 700.0)),  # not lined up
        ((0.0, 0.0, 700.0, 900.0), (720.0, 0.0, 700.0, 900.0)),  # from a larger page: old
    ],
)
def test_anything_but_two_lined_up_segments_inside_the_page_is_no_fold(
    segments: tuple[tuple[float, float, float, float], ...],
) -> None:
    assert segment_pair(segments, 1100, 800) is None
    assert split_for(1100, 800, segments, view=TABLET, keys_ratio=1) is None


@pytest.mark.parametrize("view", [COMPUTER, TABLET, HANDHELD])
def test_a_fold_is_drawn_split_in_any_view_until_one_is_picked(view: str) -> None:
    """While there are two segments the calculator is split, shown as Tablet view (a saved
    Start in of Computer or Tablet does not count); a view picked from the menu in the
    session wins."""
    assert fold_view(view, 1100, 800, BOOK, picked=False) == TABLET
    assert fold_view(view, 1100, 800, BOOK, picked=False, start=COMPUTER) == TABLET
    assert fold_view(view, 1100, 800, BOOK, picked=True) == view
    assert fold_view(view, 1100, 800, (), picked=False) == view


@pytest.mark.parametrize("segments", [BOOK, LAPTOP])
def test_a_saved_start_in_handheld_keeps_handheld_on_a_fold(
    segments: tuple[tuple[float, float, float, float], ...],
) -> None:
    assert fold_view(TABLET, 1100, 800, segments, picked=False, start=HANDHELD) == HANDHELD
    assert fold_view(COMPUTER, 1100, 800, segments, picked=True, start=HANDHELD) == COMPUTER


@pytest.mark.parametrize("segments", [BOOK, LAPTOP])
def test_tablet_view_picked_on_a_fold_keeps_the_split(
    segments: tuple[tuple[float, float, float, float], ...],
) -> None:
    """Simon 2026-12-16: Tablet view picked from the menu keeps the screen and the keys in a
    segment each; Computer view is drawn across both, and Handheld in one."""
    split = split_for(1100, 800, segments, view=TABLET, keys_ratio=1)
    assert split is not None
    assert split.fold
    assert split_for(1100, 800, segments, view=COMPUTER, keys_ratio=1) is None
    assert split_for(1100, 800, segments, view=HANDHELD, keys_ratio=1) is None


def test_handheld_view_on_a_book_goes_in_the_left_segment() -> None:
    """Simon 2026-12-16: "If we have phone mode on an open foldable it should go on one screen
    and leave the other free for a 2nd app"."""
    assert handheld_segment(HANDHELD, 1100, 800, BOOK) == BOOK[0]
    assert handheld_segment(HANDHELD, 1100, 800, BOOK[::-1]) == BOOK[0]
    assert one_segment(BOOK, 1100, 800) == (BOOK[0], BOOK[1])


@pytest.mark.parametrize(
    ("segments", "chosen"),
    [
        (LAPTOP, LAPTOP[0]),  # as tall: the top one
        (((0.0, 0.0, 1100.0, 300.0), (0.0, 320.0, 1100.0, 480.0)), (0.0, 320.0, 1100.0, 480.0)),
        (((0.0, 0.0, 1100.0, 480.0), (0.0, 500.0, 1100.0, 300.0)), (0.0, 0.0, 1100.0, 480.0)),
    ],
)
def test_handheld_view_on_stacked_segments_takes_the_taller(
    segments: tuple[tuple[float, float, float, float], ...],
    chosen: tuple[float, float, float, float],
) -> None:
    assert handheld_segment(HANDHELD, 1100, 800, segments) == chosen


@pytest.mark.parametrize("segments", [BOOK, LAPTOP])
def test_handheld_in_one_segment_leaves_the_fold_and_the_other_segment_bare(
    segments: tuple[tuple[float, float, float, float], ...],
) -> None:
    """Drawn inside the insets `outside` gives, nothing reaches the fold or the other part."""
    seg = handheld_segment(HANDHELD, 1100, 800, segments)
    assert seg is not None
    top, right, bottom, left = outside(seg, 1100, 800)
    inner = (left, top, 1100 - left - right, 800 - top - bottom)
    assert inner == seg
    found = one_segment(segments, 1100, 800)
    assert found is not None
    other = found[1]
    apart_x = inner[0] + inner[2] <= other[0] or other[0] + other[2] <= inner[0]
    apart_y = inner[1] + inner[3] <= other[1] or other[1] + other[3] <= inner[1]
    assert apart_x or apart_y


@pytest.mark.parametrize("view", [COMPUTER, TABLET])
def test_handheld_segment_is_only_for_handheld_on_a_fold(view: str) -> None:
    assert handheld_segment(view, 1100, 800, BOOK) is None
    assert handheld_segment(HANDHELD, 1100, 800, ()) is None
    assert handheld_segment(HANDHELD, 915, 412, ((0.0, 0.0, 915.0, 412.0),)) is None


def test_one_segment_keeps_the_safe_area_clear() -> None:
    found = one_segment(BOOK, 1100, 800, (30.0, 0.0, 0.0, 0.0))
    assert found == ((0.0, 0.0, 540.0, 770.0), (560.0, 0.0, 540.0, 770.0))
    assert widest((30.0, 0.0, 5.0, 0.0), (0.0, 560.0, 0.0, 0.0)) == (30.0, 560.0, 5.0, 0.0)


def test_a_phone_on_its_side_gives_the_keys_what_their_height_needs() -> None:
    """A Pixel 6 in a browser tab, turned: the Noether's keys as tall as the phone, about 270
    px wide, and the screen the rest."""
    split = split_for(915, 412, (), view=TABLET, keys_ratio=NOETHER_KEYS, margin=4)
    assert split is not None
    assert not split.fold
    assert split.side_by_side
    assert split.gap == 0
    _, _, keys_w, keys_h = split.keys
    assert keys_h == 412
    assert keys_w == pytest.approx((412 - 8) * NOETHER_KEYS + 8)
    assert split.screen == (0.0, 0.0, 915 - keys_w, 412)


def test_wide_keys_take_at_most_half_a_phone_on_its_side() -> None:
    split = split_for(915, 412, (), view=TABLET, keys_ratio=1.6)
    assert split is not None
    assert split.keys == (457.5, 0.0, 457.5, 412.0)


@pytest.mark.parametrize(
    ("width", "height", "view"),
    [
        (412, 915, TABLET),  # upright
        (915, 412, HANDHELD),  # chosen Handheld on its side
        (1280, 800, TABLET),  # a tablet or a computer
        (None, None, TABLET),  # the size not known yet
    ],
)
def test_otherwise_the_view_keeps_its_usual_layout(
    width: float | None, height: float | None, view: str
) -> None:
    assert split_for(width, height, (), view=view, keys_ratio=1) is None


def test_the_safe_area_is_kept_clear() -> None:
    """An installed phone on its side with Avoid cutout: the room starts past the cutout."""
    split = split_for(915, 412, (), view=TABLET, keys_ratio=0.5, insets=(0, 0, 0, 40))
    assert split is not None
    assert split.screen[0] == 0
    assert split.screen[2] + split.keys[2] == 875
    folded = split_for(1100, 800, BOOK, view=TABLET, keys_ratio=1, insets=(30, 0, 0, 0))
    assert folded is not None
    assert folded.screen == (0.0, 0.0, 540.0, 770.0)
    assert folded.keys == (560.0, 0.0, 540.0, 770.0)


def test_the_debug_line_names_the_split() -> None:
    assert describe(None) == "none"
    assert describe(Split(True, BOOK[0], BOOK[1], fold=True)) == (
        "fold beside screen=0,0,540,800 keys=560,0,540,800"
    )
    assert describe_one(BOOK[0], BOOK[0], beside=False) == (
        "one below screen=0,0,540,800 keys=0,0,540,800"
    )
