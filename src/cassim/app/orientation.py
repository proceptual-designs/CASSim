"""Turning a phone (SDD-15 section 8.4, decision 0054): the installed app stays upright.

On a phone, the installed app and a fullscreen tab are locked to portrait (Handheld view), unless
the person switches "Turn with the phone" on at the bottom of CASSim's Settings; then the window
turns and a phone on its side shows Tablet view, as before. In a browser tab the page cannot lock
(Chrome refuses), so a phone on its side shows Tablet view whatever the setting. Tablets,
Chromebooks and computers are never locked. Safari has no lock at all.

The page does the locking (`ORIENTATION_SCRIPT` in tools/publish.py): it has `screen.orientation`
and knows the screen's size and the display mode at once, before the app has loaded, and again on
every resize (a foldable is a phone folded and a tablet unfolded). The app knows the setting: it
sends it to the page (`Bridge.orientation`) at start and when it changes, and the page keeps a copy
in localStorage so that the next start is upright before the app is there to say so.

Kept apart from `cassim.app.web`, which needs Pyodide, so the setting and its field are tested.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import flet as ft

TURN_KEY = "cassim.turn_with_phone"  # shell-wide: every app reads the same choice
TURN_LABEL = "Turn with the phone"
TURN_EXPLANATION = (
    "Off keeps the installed app upright on a phone. "
    "On lets it turn, with Tablet view in landscape."
)
NOT_IN_DESKTOP_APP = "Only in the browser and the installed app"
NOT_ON_THIS_DEVICE = "Only on a phone"
ON, OFF = "on", "off"


def read_turn(text: str | None) -> bool:
    """The stored choice: on only when saved as on, so off is the default."""
    return (text or "").strip() == ON


def unavailable_reason(*, browser: bool, phone: bool) -> str | None:
    """Why the switch is greyed (SDD-15: unavailable items are greyed, not hidden), or None.
    The desktop app has no orientation to lock; a window that is not phone-sized (a tablet, an
    unfolded foldable, a Chromebook, a computer) is never locked, so the choice changes nothing
    there. It is open in a phone's browser tab, where it also changes nothing yet, so it can be
    set before the app is installed."""
    if not browser:
        return NOT_IN_DESKTOP_APP
    if not phone:
        return NOT_ON_THIS_DEVICE
    return None


class TurnField:
    """The "Turn with the phone" switch and its one-line explanation, for the bottom of CASSim's
    Settings dialog. Its `apply` is the dialog's confirming button."""

    def __init__(
        self,
        turn: bool,
        reason: str | None = None,
        on_turn: Callable[[bool], None] = lambda _turn: None,
    ) -> None:
        self.on_turn = on_turn  # called by `apply` with the choice (the shell keeps it)
        self.switch = ft.Switch(
            label=TURN_LABEL, value=turn, disabled=reason is not None, tooltip=reason
        )
        self.control = ft.Column(
            [self.switch, ft.Text(TURN_EXPLANATION, size=12, width=240)],
            spacing=4,
            tight=True,
        )

    @property
    def turn(self) -> bool:
        return bool(self.switch.value)

    def apply(self) -> None:
        """Keep the choice, where it can be changed."""
        if not self.switch.disabled:
            self.on_turn(self.turn)


class SettingField(Protocol):
    """One of CASSim's shared settings in a Settings dialog: `TurnField`, or the spare engine's
    `SpareField` (`cassim.app.spare_engine`)."""

    @property
    def control(self) -> ft.Control: ...

    def apply(self) -> None: ...


def cassim_settings_dialog(page: ft.Page, *fields: SettingField) -> ft.AlertDialog:
    """CASSim's Settings dialog for an app with no settings of its own there (Cauchy): the
    shared fields in order (Spare engine, then Turn with the phone), Cancel and OK (SDD-15
    section 9.1)."""

    def apply(_: object) -> None:
        page.pop_dialog()
        for field in fields:
            field.apply()

    dialog = ft.AlertDialog(
        title=ft.Text("Settings"),
        scrollable=True,  # on a short screen the fields scroll, Cancel and OK below them
        content=ft.Column([field.control for field in fields], tight=True, spacing=12),
        actions=[
            ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
            ft.TextButton("OK", on_click=apply),
        ],
    )
    page.show_dialog(dialog)
    return dialog
