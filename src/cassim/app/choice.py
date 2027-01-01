"""The choice made in a row of buttons of which one is on (`ft.SegmentedButton`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import flet as ft


def chosen(switch: ft.SegmentedButton, otherwise: str = "") -> str:
    """The value of the button that is on, or `otherwise`. Flet holds them as a set (1.2.0)."""
    return next(iter(switch.selected), otherwise)
