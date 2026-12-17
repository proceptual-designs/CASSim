"""Avoid cutout: one choice for every app, kept by the shell (SDD-15 section 8.4).

The installed app on a phone is drawn under the camera cutout and the system bars' strips: the
page asks for the whole screen (`viewport-fit=cover` in tools/publish.py, and the manifest's
fullscreen display), and the page reports the strips it covers as the CSS safe area
(`BrowserOffers.safe_area`). An app draws into them by default. CASSim ▸ Avoid cutout, an on/off
item shown in every app's CASSim menu on an installed phone and in every view, keeps the app's
content clear of them instead: each app pads its root by the safe area.

The choice is saved for the browser under `CUTOUT_KEY`, as Turn with the phone is, so it is the
same in every app and lasts past a reload (before 0.4.2 it was each app's own, for the session,
and never saved, so there is nothing to carry over).

Kept apart from the shell so that an app's tests, with a stand-in shell, can use it too.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cassim.app.shell import BrowserOffers

CUTOUT_KEY = "cassim.avoid_cutout"  # shell-wide: every app reads the same choice
CUTOUT_LABEL = "Avoid cutout"
ON, OFF = "on", "off"
NO_INSETS = (0.0, 0.0, 0.0, 0.0)


def read_avoid(text: str | None) -> bool:
    """The stored choice: on only when saved as on, so drawing under the cutout is the
    default."""
    return (text or "").strip() == ON


def offered(offers: BrowserOffers | None, *, phone: bool) -> bool:
    """Whether Avoid cutout means anything here: the installed app on a phone."""
    return offers is not None and phone and offers.installed


def avoiding(shell: object) -> bool:
    """The shell's choice (False for a stand-in shell that has none)."""
    return bool(getattr(shell, "avoid_cutout", False))


def insets(shell: object, *, phone: bool) -> tuple[float, float, float, float]:
    """Top, right, bottom and left, the room an app keeps clear: the safe area on an installed
    phone with Avoid cutout on, else none (the app draws into the strips)."""
    offers: BrowserOffers | None = getattr(shell, "offers", None)
    if offers is not None and offered(offers, phone=phone) and avoiding(shell):
        top, right, bottom, left = offers.safe_area
        return float(top), float(right), float(bottom), float(left)
    return NO_INSETS
