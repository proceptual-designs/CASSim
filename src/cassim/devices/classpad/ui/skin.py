"""The ClassPad's skin in Handheld and Tablet views: its sizes, in the device's own units.

The screen is drawn at the device's 320 by 528 pixels, times a scale that fits the window, as the
Nspire's is (SDD-15 section 8; SDD-16 section 4.3). Below the screen is the icon panel, then the
hard keys (Keyboard and Shift, the cursor pad, Backspace and Clear) and the keypad: a row of six
small keys (`= x y z ^ ÷`), then four rows with a narrow key at each end and three wide keys
between (user's guide p. 10; emulator screenshots `classpad-shots/skin-*.png`).

Handheld puts the keys under the screen; Tablet puts them beside it. Both work by touch, by
mouse and from the keyboard: the ClassPad is a stylus device.

The body is drawn a little tighter than the device's (about 2.25 tall to 1 wide, the device
is about 2.31), so Handheld fills a 20:9 phone's width in full screen. On a phone or a tablet
the CASSim and Doc menus sit in the strip at the top of the body, where the device has its
maker's name, and there is no bar above it. On a phone the screen gives up height, down to
`LEAST_SCREEN`, when the window is shorter still (a browser tab with its toolbars).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from cassim.app import sizes
from cassim.app.fold import Split

SCREEN_W, SCREEN_H = 320, 528  # the ClassPad II's screen, in its pixels
MENU_H = 22  # the menu bar: ⚙, the app's menus, and ✕
TOOL_H = 26  # the toolbar
STATUS_H = 18  # the status bar: Alg, Standard, Real, Rad
KEY_ROW_H = 25  # a soft keyboard row
KEYBOARD_ROWS = 6
KEYBOARD_GAP = 2
KEYBOARD_H = KEYBOARD_ROWS * KEY_ROW_H + (KEYBOARD_ROWS - 1) * KEYBOARD_GAP + 6
TABS_W = 46  # the soft keyboard's tabs, down its left
ICON_H = 34  # the icon panel under the screen
BEZEL = 6  # the dark glass round the screen and icon panel
HARD_H = 52  # Keyboard, Shift, the cursor pad, Backspace and Clear
HARD_KEY_W, HARD_KEY_H = 76, 22
PAD_W, PAD_H = 112, 50  # the cursor pad
KEYPAD_ROWS = 5
KEYPAD_ROW_H = 26
KEYPAD_GAP = 6
KEYPAD_H = KEYPAD_ROWS * KEYPAD_ROW_H + (KEYPAD_ROWS - 1) * KEYPAD_GAP
NARROW_W, WIDE_W, SMALL_W = 46, 64, 44  # keypad keys: end, middle, and the top row's six
KEYS_W = SCREEN_W  # the keys are as wide as the screen
BODY_PAD = 8  # the device's body round the glass and keys
BRAND_H = 22  # the body's top strip: the device's maker's name; CASSim's menus on a phone
EDGE = 3  # the body's outline
GAP = 8  # between the glass and the keys
BAR_H = 44  # px, not scaled: CASSim's own bar above the device (CASSim and Doc menus)
MARGIN = 8  # px, not scaled: round the device in the window
PHONE_MARGIN = 2  # px: a phone has no room to spare
LEAST_SCREEN = 360  # a phone's screen gives up height to this, then the device scales down
MIN_DEVICE_W = 300  # px the device keeps beside a lesson; the Tutorials panel takes the rest

GLASS_W = SCREEN_W + 2 * BEZEL
GLASS_H = SCREEN_H + ICON_H + 2 * BEZEL
KEYS_H = HARD_H + GAP + KEYPAD_H
HANDHELD_W = GLASS_W + 2 * (BODY_PAD + EDGE)
HANDHELD_H = BRAND_H + GLASS_H + GAP + KEYS_H + BODY_PAD + 2 * EDGE
TABLET_W = GLASS_W + GAP + KEYS_W + 2 * (BODY_PAD + EDGE)
TABLET_H = BRAND_H + max(GLASS_H, KEYS_H) + BODY_PAD + 2 * EDGE

LEAST_SCALE = 0.6  # below this the device is drawn at this scale and the window scrolls
MOST_SCALE = 2.5


@dataclass(frozen=True)
class Plan:
    """How the device is drawn: its scale, whether the keys are beside the screen, the
    screen's height in device pixels, and whether CASSim's menus are on the body (a phone)."""

    scale: float
    side_by_side: bool
    screen_h: float = SCREEN_H
    menus_on_device: bool = False
    sized: bool = True  # the window's size was known (not yet, before the first resize)

    def px(self, units: float) -> float:
        """Device units in pixels."""
        return units * self.scale

    @property
    def scrolls(self) -> bool:
        """Whether the window scrolls: only when the device is held at its least scale and
        may not fit. A window that scrolls takes every vertical drag on the device (Flutter's
        scrollable wins them), so the graph and Zoom Box would get no vertical movement."""
        return self.scale <= LEAST_SCALE or not self.sized


def plan(view: str, width: float | None, height: float | None, *, touch: bool = False) -> Plan:
    """The scale that fits the Handheld or Tablet device in a window of `width` by `height`.
    On a phone, or a tablet (`touch`: a finger is the pointer), the device is compact: CASSim's
    menus are on its body and there is no bar above it."""
    side = view == sizes.TABLET
    phone = sizes.is_phone(width, height)
    if not side and phone:
        return _phone_plan(width, height)
    compact = phone or touch
    margin = PHONE_MARGIN if compact else MARGIN
    room_w = float(width or sizes.DEFAULT_WIDTH) - 2 * margin
    room_h = float(height or 800) - (0 if compact else BAR_H) - 2 * margin
    w, h = (TABLET_W, TABLET_H) if side else (HANDHELD_W, HANDHELD_H)
    scale = _bounded(min(room_w / w, room_h / h))
    return Plan(scale, side, menus_on_device=compact, sized=bool(width and height))


def _phone_plan(width: float | None, height: float | None) -> Plan:
    """Handheld on a phone: no bar above (the menus are on the body), the device as wide as
    the phone, and the screen shorter, down to `LEAST_SCREEN`, if the phone is not tall enough
    (a browser tab); past that the whole device scales down to fit."""
    room_w = float(width or sizes.DEFAULT_WIDTH) - 2 * PHONE_MARGIN
    room_h = float(height or 800) - 2 * PHONE_MARGIN
    rest = HANDHELD_H - SCREEN_H  # everything but the screen
    scale = _bounded(min(room_w / HANDHELD_W, room_h / (rest + LEAST_SCREEN)))
    screen_h = max(LEAST_SCREEN, min(SCREEN_H, room_h / scale - rest))
    return Plan(
        scale,
        side_by_side=False,
        screen_h=screen_h,
        menus_on_device=True,
        sized=bool(width and height),
    )


def _bounded(scale: float) -> float:
    """A scale kept between the least and the most, rounded down to 0.001 so the device is
    never a fraction of a pixel larger than the room it was fitted to."""
    return math.floor(max(LEAST_SCALE, min(MOST_SCALE, scale)) * 1000) / 1000


def device_size(plan: Plan) -> tuple[float, float]:
    """The device's width and height in device units for `plan` (its screen may be shorter
    on a phone): the size its Handheld or Tablet layout takes, unscaled."""
    glass_h = plan.screen_h + ICON_H + 2 * BEZEL
    if plan.side_by_side:
        return TABLET_W, BRAND_H + max(glass_h, KEYS_H) + BODY_PAD + 2 * EDGE
    return HANDHELD_W, BRAND_H + glass_h + GAP + KEYS_H + BODY_PAD + 2 * EDGE


def keypad_widths(row: int, count: int) -> list[float]:
    """The keypad keys' widths in a row: six small keys on top, else narrow, wide..., narrow."""
    if row == 0:
        return [SMALL_W] * count
    return [NARROW_W, *([WIDE_W] * (count - 2)), NARROW_W]


def keypad_gap(row: int, count: int) -> float:
    """The gap between keys that makes each row as wide as the keys' area."""
    used = sum(keypad_widths(row, count))
    return (KEYS_W - used) / max(count - 1, 1)


def soft_key_width(count: int) -> float:
    """A soft keyboard key's width, with `count` keys in the row beside the tabs."""
    room = SCREEN_W - TABS_W - 4 - 2 * 3 - 2  # the gap after the tabs, the padding
    return (room - (count - 1) * KEYBOARD_GAP) / count


SPLIT_W = HANDHELD_W  # the screen's part: the body round the glass, its strip above
SPLIT_KEYS_W = KEYS_W + 2 * (BODY_PAD + EDGE)  # the keys' part: the body round the keys
SPLIT_KEYS_H = KEYS_H + 2 * (BODY_PAD + EDGE)


def split_plan(split: Split, margin: float = PHONE_MARGIN) -> tuple[Plan, float]:
    """The screen and the keys apart (SDD-15 section 8.7): the plan for the screen's part (the
    body's strip with CASSim's menus, and the glass as wide as the part allows and as tall,
    its screen no shorter than `LEAST_SCREEN`), and the keys' own scale, as large as their part
    allows (as in Handheld view), with the soft keyboard's room beside them when they are
    under the screen."""
    _, _, sw, sh = split.screen
    room_w, room_h = max(1.0, sw - 2 * margin), max(1.0, sh - 2 * margin)
    rest = BRAND_H + ICON_H + 2 * BEZEL + BODY_PAD + 2 * EDGE  # all but the screen
    scale = _bounded(min(room_w / SPLIT_W, room_h / (rest + LEAST_SCREEN)))
    screen_h = max(LEAST_SCREEN, room_h / scale - rest)
    plan = Plan(scale, split.side_by_side, screen_h=screen_h, menus_on_device=True, sized=True)
    # under the screen, the keys keep the room beside them for the keyboard, open or not, so
    # they stay where they are when it opens (Simon, 2026-12-16)
    beside = keyboard_room(plan, split) == BESIDE_KEYS
    return plan, split_keys_scale(split, BESIDE_KEYS if beside else "", margin=margin)


def split_keys_scale(split: Split, room: str = "", *, margin: float = PHONE_MARGIN) -> float:
    """The keys' scale in a split: as large as their part allows, with the soft keyboard's
    room (`room`: `ABOVE_KEYS` or `BESIDE_KEYS`, "" for none) in it too."""
    _, _, kw, kh = split.keys
    wide, tall = split_keys_size(room)
    keys = min((kw - 2 * margin) / wide, (kh - 2 * margin) / tall)
    return math.floor(max(LEAST_SCALE, min(MOST_SCALE, keys)) * 1000) / 1000


# Where the soft keyboard can be off the screen (SDD-15 section 8.8): above the keys, when they
# are beside the screen (Tablet view, a book-posture fold), or at their left, beside them, when
# they are under the screen in a part of their own (a tabletop fold). Not on a phone on its
# side: the room above the keys shrank them from about 34 px to 26 px (Simon, 2026-12-16)
ABOVE_KEYS, BESIDE_KEYS = "above the keys", "beside the keys"
KEYBOARD_ABOVE = KEYBOARD_H + GAP  # the soft keyboard above the keys, and the gap under it
KEYBOARD_W = SCREEN_W  # the soft keyboard is as wide as the screen
SPLIT_BOARD_W = KEYBOARD_W + 2 * (BODY_PAD + EDGE)  # beside the keys: its own body round it
SPLIT_BOARD_H = KEYBOARD_H + 2 * (BODY_PAD + EDGE)


def split_keys_size(room: str = "") -> tuple[float, float]:
    """The keys' part's content in device units: the keys' body, with the soft keyboard in it
    above them (`ABOVE_KEYS`), or a body of its own at their left (`BESIDE_KEYS`)."""
    if room == ABOVE_KEYS:
        return SPLIT_KEYS_W, SPLIT_KEYS_H + KEYBOARD_ABOVE
    if room == BESIDE_KEYS:
        return SPLIT_BOARD_W + GAP + SPLIT_KEYS_W, max(SPLIT_KEYS_H, SPLIT_BOARD_H)
    return SPLIT_KEYS_W, SPLIT_KEYS_H


def keyboard_room(plan: Plan, split: Split | None = None) -> str:
    """Where the soft keyboard fits off the screen (SDD-15 section 8.8), measured, with its keys
    at least as big as on the screen; "" where it does not. In a split, the keys' part holds
    the keys and the keyboard at no less than the screen's scale: beside them when the keys are
    under the screen (a tabletop fold), else above them; a phone on its side (a split that is
    not a fold) has none, so its keys keep their size. Else the keys are beside the screen
    (Tablet view) and the glass is as tall as the keys and the keyboard. Handheld view's keys
    are under the screen, with no room."""
    if split is not None:
        if not split.fold:
            return ""
        room = ABOVE_KEYS if split.side_by_side else BESIDE_KEYS
        return room if split_keys_scale(split, room) >= plan.scale else ""
    glass_h = plan.screen_h + ICON_H + 2 * BEZEL
    return ABOVE_KEYS if plan.side_by_side and glass_h >= KEYS_H + KEYBOARD_ABOVE else ""


def split_screen_size(plan: Plan) -> tuple[float, float]:
    """The screen's part's width and height in device units (the body round the glass)."""
    return SPLIT_W, BRAND_H + plan.screen_h + ICON_H + 2 * BEZEL + BODY_PAD + 2 * EDGE
