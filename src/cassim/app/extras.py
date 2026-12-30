"""What marks a CASSim extra: something the calculator an app is styled on does not have (SDD-15
section 9.7; Simon, 2026-12-29). A small tag beside a menu's item, and the same
words wherever it is explained. The wiki page "CASSim extras" lists them all."""

import flet as ft

TAG = "CASSim"


def said(calculator: str) -> str:
    """What the tag means, for a tooltip, a menu's foot or a dialog."""
    return f"A CASSim extra: not on the {calculator}"


def tag(size: float, colour: str, *, tooltip: str = "") -> ft.Control:
    """The word in a thin outline, in the colour of what it stands beside."""
    return ft.Container(
        ft.Text(TAG, size=size, color=colour, no_wrap=True),
        padding=ft.Padding.symmetric(horizontal=size * 0.4),
        border=ft.Border.all(1, colour),
        border_radius=size * 0.4,
        tooltip=tooltip or None,
    )
