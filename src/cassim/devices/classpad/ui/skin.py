"""The ClassPad's skin in Handheld and Tablet views: its sizes, in the device's own units.

The screen is drawn at the device's 320 by 528 pixels, times a scale that fits the window, as the
Nspire's is (SDD-15 section 8; SDD-16 section 4.3). Below the screen is the icon panel, then the
hard keys (Keyboard and Shift, the cursor pad, Backspace and Clear) and the keypad: a row of six
small keys (`= x y z ^ ÷`), then four rows with a narrow key at each end and three wide keys
between (user's guide p. 10; emulator screenshots `classpad-shots/skin-*.png`).

Handheld puts the keys under the screen; Tablet puts them beside it. Both work by touch, by
mouse and from the keyboard: the ClassPad is a stylus device.
"""

from __future__ import annotations

from dataclasses import dataclass

from cassim.app import sizes

SCREEN_W, SCREEN_H = 320, 528  # the ClassPad II's screen, in its pixels
MENU_H = 22  # the menu bar: ⚙, the app's menus, and ✕
TOOL_H = 26  # the toolbar
STATUS_H = 18  # the status bar: Alg, Standard, Real, Rad
KEY_ROW_H = 25  # a soft keyboard row
KEYBOARD_ROWS = 6
KEYBOARD_GAP = 2
KEYBOARD_H = KEYBOARD_ROWS * KEY_ROW_H + (KEYBOARD_ROWS - 1) * KEYBOARD_GAP + 6
TABS_W = 46  # the soft keyboard's tabs, down its left
ICON_H = 40  # the icon panel under the screen
BEZEL = 10  # the dark glass round the screen and icon panel
HARD_H = 64  # Keyboard, Shift, the cursor pad, Backspace and Clear
HARD_KEY_W, HARD_KEY_H = 76, 24
PAD_W, PAD_H = 116, 60  # the cursor pad
KEYPAD_ROWS = 5
KEYPAD_ROW_H = 28
KEYPAD_GAP = 10
KEYPAD_H = KEYPAD_ROWS * KEYPAD_ROW_H + (KEYPAD_ROWS - 1) * KEYPAD_GAP
NARROW_W, WIDE_W, SMALL_W = 46, 64, 44  # keypad keys: end, middle, and the top row's six
KEYS_W = SCREEN_W  # the keys are as wide as the screen
BODY_PAD = 12  # the device's body round the glass and keys
EDGE = 3  # the body's outline
GAP = 12  # between the glass and the keys
BAR_H = 44  # px, not scaled: CASSim's own bar above the device (CASSim and Doc menus)
MARGIN = 8  # px, not scaled: round the device in the window

GLASS_W = SCREEN_W + 2 * BEZEL
GLASS_H = SCREEN_H + ICON_H + 2 * BEZEL
KEYS_H = HARD_H + GAP + KEYPAD_H
HANDHELD_W = GLASS_W + 2 * (BODY_PAD + EDGE)
HANDHELD_H = GLASS_H + GAP + KEYS_H + 2 * (BODY_PAD + EDGE)
TABLET_W = GLASS_W + GAP + KEYS_W + 2 * (BODY_PAD + EDGE)
TABLET_H = max(GLASS_H, KEYS_H) + 2 * (BODY_PAD + EDGE)

LEAST_SCALE = 0.6  # below this the device is drawn at this scale and the window scrolls
MOST_SCALE = 2.5


@dataclass(frozen=True)
class Plan:
    """How the device is drawn: its scale, and whether the keys are beside the screen."""

    scale: float
    side_by_side: bool

    def px(self, units: float) -> float:
        """Device units in pixels."""
        return units * self.scale


def plan(view: str, width: float | None, height: float | None) -> Plan:
    """The scale that fits the Handheld or Tablet device in a window of `width` by `height`."""
    side = view == sizes.TABLET
    room_w = float(width or sizes.DEFAULT_WIDTH) - 2 * MARGIN
    room_h = float(height or 800) - BAR_H - 2 * MARGIN
    w, h = (TABLET_W, TABLET_H) if side else (HANDHELD_W, HANDHELD_H)
    scale = min(room_w / w, room_h / h)
    if not side and sizes.is_phone(width, height):  # a phone fits its width, and scrolls
        scale = max(scale, min(room_w / w, 1.0))
    return Plan(round(max(LEAST_SCALE, min(MOST_SCALE, scale)), 3), side)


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
