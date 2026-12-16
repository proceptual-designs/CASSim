"""The screen in one part of the window and the keys in the other: a foldable, and a phone on its
side (SDD-15 section 8.7, Simon 2026-12-16).

A foldable's browser reports the window's parts either side of the fold (the Viewport Segments
API, `window.viewport.segments`, Chrome 138; the page sends them in its `env` message). With two
parts side by side (the book posture) a calculator draws its screen in the left part and its keys
in the right; with two one above the other (the laptop or tabletop posture) the screen above and
the keys below; nothing is drawn across the fold between them. A phone on its side, which has no
fold, is split the same way, the keys at the right taking about half the width (less when their
height leaves them narrower), so the keys are as tall as the phone allows rather than as small as
Tablet view drew them.

Handheld view on a foldable (picked from the menu, or the saved Start in) draws the calculator
in one segment, sized to it as on a phone, and leaves the other free for a second app: the left
segment of a book, the taller of two stacked (the top one when they are as tall). The Scientific
app draws its calculator in one segment in every view but Computer (`one_segment`).

Plain numbers in and out, so the rules are tested without a browser.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cassim.app.sizes import HANDHELD, TABLET, is_landscape, is_phone

Rect = tuple[float, float, float, float]  # x, y, width, height in CSS px, from the page's top left
Insets = tuple[float, float, float, float]  # top, right, bottom, left
SLACK = 2.0  # px: rounding between the page's segments and the size Flet reports
KEYS_SHARE = 0.5  # a phone on its side: the keys take at most this share of the width


@dataclass(frozen=True)
class Split:
    """Where the screen and the keys go: two rects in the app's room (the page less the safe
    area kept clear), the keys right of the screen (`side_by_side`) or below it; `fold` when
    the rects are the segments either side of a foldable's fold, else a phone on its side."""

    side_by_side: bool
    screen: Rect
    keys: Rect
    fold: bool

    @property
    def gap(self) -> float:
        """The fold's width (or height) between the two parts: nothing is drawn there."""
        if self.side_by_side:
            return self.keys[0] - (self.screen[0] + self.screen[2])
        return self.keys[1] - (self.screen[1] + self.screen[3])


def segment_pair(
    segments: Sequence[Rect], width: float | None, height: float | None
) -> tuple[Rect, Rect, bool] | None:
    """The two segments, first the left (or top) one, and whether they are side by side; None
    unless there are exactly two, apart along one axis and lined up along the other, inside a
    page of `width` by `height` (a report from before a resize, which Flet's size may beat,
    is not used)."""
    if len(segments) != 2:  # noqa: PLR2004 (two parts, either side of one fold)
        return None
    first, second = sorted(segments, key=lambda r: (r[1], r[0]))
    if width and height:
        for x, y, w, h in segments:
            if x < -SLACK or y < -SLACK or x + w > width + SLACK or y + h > height + SLACK:
                return None
    if abs(first[1] - second[1]) <= SLACK and abs(first[3] - second[3]) <= SLACK:
        left, right = sorted(segments, key=lambda r: r[0])
        if left[0] + left[2] <= right[0] + SLACK:
            return left, right, True
    lined_up = abs(first[0] - second[0]) <= SLACK and abs(first[2] - second[2]) <= SLACK
    if lined_up and first[1] + first[3] <= second[1] + SLACK:
        return first, second, False
    return None


def fold_view(  # noqa: PLR0913 (the window, its segments and the views picked and saved)
    view: str,
    width: float | None,
    height: float | None,
    segments: Sequence[Rect],
    *,
    picked: bool,
    start: str | None = None,
) -> str:
    """The view to show: while the window has two segments the calculator is split across
    them, which is how Tablet view is drawn there, unless a view was picked from the menu in
    this session; a saved Start in of Handheld keeps Handheld view, drawn in one segment
    (`handheld_segment`), and any other saved Start in gives way to the split."""
    if not picked and segment_pair(segments, width, height) is not None:
        return HANDHELD if start == HANDHELD else TABLET
    return view


def outside(rect: Rect, width: float, height: float) -> Insets:
    """The page outside `rect`, as insets (top, right, bottom, left): a layout drawn inside
    them is drawn in `rect`."""
    x, y, w, h = rect
    return (y, max(0.0, width - x - w), max(0.0, height - y - h), x)


def widest(first: Insets, second: Insets) -> Insets:
    """Each inset the larger of the two: the safe area and a segment's insets together."""
    return (
        max(first[0], second[0]),
        max(first[1], second[1]),
        max(first[2], second[2]),
        max(first[3], second[3]),
    )


def one_segment(
    segments: Sequence[Rect],
    width: float | None,
    height: float | None,
    insets: Insets = (0.0, 0.0, 0.0, 0.0),
) -> tuple[Rect, Rect] | None:
    """The segment a calculator drawn whole goes in, and the other one, left free (a second
    app's, or the Scientific app's Tutorials box); None unless there are two. A book's left
    segment; of two stacked, the taller, or the top one when they are as tall. The rects are
    in the room the safe area (`insets`) leaves, from its top left."""
    pair = segment_pair(segments, width, height)
    if pair is None or not width or not height:
        return None
    first, second, side = pair
    if not side and first[3] < second[3] - SLACK:
        first, second = second, first
    top, right, bottom, left = insets
    room: Rect = (left, top, max(1.0, width - left - right), max(1.0, height - top - bottom))
    return _inside(first, room), _inside(second, room)


def handheld_segment(
    view: str, width: float | None, height: float | None, segments: Sequence[Rect]
) -> Rect | None:
    """Handheld view on a foldable: the one segment the calculator is drawn in, sized to it
    as on a phone, nothing across the fold (Simon, 2026-12-16: "If we have phone mode on an
    open foldable it should go on one screen and leave the other free for a 2nd app"). None
    in any other view or window."""
    if view != HANDHELD:
        return None
    found = one_segment(segments, width, height)
    return None if found is None else found[0]


def _inside(rect: Rect, room: Rect) -> Rect:
    """`rect` clipped to `room`, in the room's own coordinates."""
    x0, y0 = max(rect[0], room[0]), max(rect[1], room[1])
    x1 = min(rect[0] + rect[2], room[0] + room[2])
    y1 = min(rect[1] + rect[3], room[1] + room[3])
    return x0 - room[0], y0 - room[1], max(1.0, x1 - x0), max(1.0, y1 - y0)


def split_for(  # noqa: PLR0913 (the window, its segments and the app's choices)
    width: float | None,
    height: float | None,
    segments: Sequence[Rect],
    *,
    view: str,
    keys_ratio: float,
    margin: float = 0.0,
    insets: Insets = (0.0, 0.0, 0.0, 0.0),
) -> Split | None:
    """The split for the window, or None for the view's usual layout.

    - Two segments in Tablet view (which a fold shows unless another view was picked this
      session, `fold_view`): the screen in the first (left or top), the keys in the second.
      Handheld view there is drawn in one segment (`handheld_segment`), and Computer view
      across both, as usual.
    - Otherwise Tablet view on a phone on its side: the keys at the right, `keys_ratio`
      (their width over their height) times the height they get, but at most `KEYS_SHARE` of
      the width; the screen the rest.

    The rects are in the room the safe area leaves (`insets`), from its top left; `margin` is
    what the app keeps round its keys, so a phone's keys are as wide as they need with it."""
    if not width or not height:
        return None
    top, right, bottom, left = insets
    room: Rect = (left, top, max(1.0, width - left - right), max(1.0, height - top - bottom))
    pair = segment_pair(segments, width, height)
    if pair is not None and view == TABLET:
        first, second, side = pair
        return Split(side, _inside(first, room), _inside(second, room), fold=True)
    if pair is None and view == TABLET and is_phone(width, height):
        _, _, room_w, room_h = room
        if is_landscape(room_w, room_h):
            needed = max(0.0, room_h - 2 * margin) * keys_ratio + 2 * margin
            keys_w = max(1.0, min(room_w * KEYS_SHARE, needed))
            return Split(
                True,
                (0.0, 0.0, room_w - keys_w, room_h),
                (room_w - keys_w, 0.0, keys_w, room_h),
                fold=False,
            )
    return None


def describe(split: Split | None) -> str:
    """The split for the `CASSim: SPLIT` line a debug build prints (the browser tests read it):
    `none`, or `fold`/`phone`, `beside`/`below`, then the screen's and the keys' rects."""
    if split is None:
        return "none"
    kind = "fold" if split.fold else "phone"
    where = "beside" if split.side_by_side else "below"
    return f"{kind} {where} screen={_rect(split.screen)} keys={_rect(split.keys)}"


def describe_one(screen: Rect, keys: Rect, *, beside: bool) -> str:
    """The `CASSim: SPLIT` line for a calculator drawn whole in one segment of a foldable:
    `one`, `beside` or `below` (its display beside its keys or above them), and the rects
    its display and keys take, in the room's coordinates."""
    where = "beside" if beside else "below"
    return f"one {where} screen={_rect(screen)} keys={_rect(keys)}"


def _rect(r: Rect) -> str:
    return ",".join(f"{v:.0f}" for v in r)
