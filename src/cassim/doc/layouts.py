"""How the applications of a split page are laid out (FR-DOC-009): the device's eight layouts, by
number, from one pane to a two by two page. A pane's place is its number in reading order; `split`
is where the dividers are, across and down, as parts of the page.

Seen on the emulator: the layouts (part H, H1, H8, H9), what a deleted application's neighbours
do in layout 8 (H10), the dividers' limits (H7)."""

from __future__ import annotations

from collections.abc import Sequence

type Box = tuple[float, float, float, float]  # left, top, width, height
type Split = tuple[float, float]

MIDDLE: Split = (0.5, 0.5)
LEAST = 0.05  # how near an edge a divider goes: about 15 of the handheld's 320 pixels
SIZES = {1: 1, 2: 2, 3: 2, 4: 3, 5: 3, 6: 3, 7: 3, 8: 4}  # how many panes each layout has
SHAPES = {
    1: "One application",
    2: "Two, side by side",
    3: "Two, one above the other",
    4: "One above two",
    5: "Two above one",
    6: "Two at the left, one at the right",
    7: "One at the left, two at the right",
    8: "Two by two",
}
MOST = 4
# The layout left when the pane at a place goes, its neighbour taking the room
_WITHOUT = {
    2: (1, 1),
    3: (1, 1),
    4: (2, 3, 3),
    5: (3, 3, 2),
    6: (2, 2, 3),
    7: (3, 2, 2),
    8: (4, 4, 5, 5),
}
_CLOCKWISE = {4: (0, 2, 1), 6: (0, 2, 1), 8: (0, 1, 3, 2)}  # the rest read so already
_FOR = {1: 1, 2: 2, 3: 7, 4: 8}  # the layout for so many applications grouped


def boxes(layout: int, width: float, height: float, split: Split = MIDDLE) -> list[Box]:
    """Where each pane goes on a page of this size."""
    x, y = split[0] * width, split[1] * height
    right, below = width - x, height - y
    found: dict[int, list[Box]] = {
        1: [(0, 0, width, height)],
        2: [(0, 0, x, height), (x, 0, right, height)],
        3: [(0, 0, width, y), (0, y, width, below)],
        4: [(0, 0, width, y), (0, y, x, below), (x, y, right, below)],
        5: [(0, 0, x, y), (x, 0, right, y), (0, y, width, below)],
        6: [(0, 0, x, y), (0, y, x, below), (x, 0, right, height)],
        7: [(0, 0, x, height), (x, 0, right, y), (x, y, right, below)],
        8: [(0, 0, x, y), (x, 0, right, y), (0, y, x, below), (x, y, right, below)],
    }
    return found[layout]


def dividers(layout: int, width: float, height: float, split: Split = MIDDLE) -> list[Box]:
    """The lines between the panes: the one across which they move left and right first, if the
    layout has it, then the other. A line has no width (or no height)."""
    x, y = split[0] * width, split[1] * height
    across = {2: (0.0, height), 4: (y, height), 5: (0.0, y), 6: (0.0, height), 7: (0.0, height)}
    down = {3: (0.0, width), 4: (0.0, width), 5: (0.0, width), 6: (0.0, x), 7: (x, width)}
    across[8], down[8] = (0.0, height), (0.0, width)
    lines: list[Box] = []
    if layout in across:
        top, bottom = across[layout]
        lines.append((x, top, 0, bottom - top))
    if layout in down:
        left, end = down[layout]
        lines.append((left, y, end - left, 0))
    return lines


def without(layout: int, place: int) -> int:
    """The layout once the pane at `place` has gone."""
    return _WITHOUT[layout][place]


def with_another(layout: int, count: int) -> tuple[int, Sequence[int], int]:
    """The layout with room for one more than the `count` applications of a page, which panes
    those take and which the new one: at the right of one, under the second of two, and at the
    bottom left of three, so that each keeps its side (emulator run 5, R5-I2)."""
    if layout == 7:  # noqa: PLR2004 (a layout number)
        return 8, (0, 1, 3), 2
    found = {1: 2, 2: 7, 3: 4}.get(layout, 8)
    return found, range(count), count


def for_count(count: int) -> int:
    return _FOR[count]


def moved(split: Split, across: float, down: float) -> Split:
    """The dividers moved by these parts of the page, no nearer an edge than the device lets
    them go."""

    def held(value: float) -> float:
        return round(min(1 - LEAST, max(LEAST, value)), 4)

    return held(split[0] + across), held(split[1] + down)


def clockwise(layout: int) -> Sequence[int]:
    """The panes clockwise from the top left, the order the device goes in: Ctrl+Tab, choosing a
    layout, Group and Ungroup (emulator run 14, R14-BM2, BM5, BM6). So the second of two side by
    side stays at the right (H9)."""
    return _CLOCKWISE.get(layout, range(SIZES[layout]))
