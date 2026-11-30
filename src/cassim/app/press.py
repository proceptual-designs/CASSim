"""Tappable controls that never take the keyboard focus.

An ink Container with `on_click` is focusable in Flutter, so Tab from a hardware keyboard moved
the focus onto a key or a screen control, and Enter then pressed it as well as reaching the
calculator (pixel-6-results P2). Flet cannot take a control out of the Tab order, and the page's
key handler reaches Python too late to stop Flutter's traversal. A GestureDetector is not
focusable, so tappable parts of a device's handheld and screen are wrapped in one instead, and
dim while pressed in place of the ink ripple.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import flet as ft

if TYPE_CHECKING:
    from collections.abc import Callable

PRESSED_OPACITY = 0.6


def dim(control: ft.Control, *, on: bool) -> None:
    """Show a control as pressed, or not. The view may have been rebuilt since the press (a tap
    usually refreshes it), and then the old control is off the page and needs nothing."""
    control.opacity = PRESSED_OPACITY if on else 1.0
    with contextlib.suppress(RuntimeError):
        control.update()


def pressable(control: ft.Control, action: Callable[[], None]) -> ft.GestureDetector:
    """`control`, taking taps and clicks but never the keyboard focus."""
    return ft.GestureDetector(
        content=control,
        mouse_cursor=ft.MouseCursor.CLICK,
        on_tap_down=lambda _: dim(control, on=True),
        on_tap_up=lambda _: dim(control, on=False),
        on_tap_cancel=lambda _: dim(control, on=False),
        on_tap=lambda _: action(),
    )
