"""Scale instead of rebuild: a small change of the page's size is one cheap property change
(SDD-15 section 8.6).

A calculator's keys and screen are laid out from the page's size: each key, label and gap is
sized in Python, and a change of size built them all again (about 80 ms of Python for the
Noether and 140 ms for the Cauchy on a desktop, more on a phone; measured 2026-12-16). Flutter
can scale what is already laid out in one frame, with no Python at all. So a part laid out at one
size is drawn at another by scaling it (`Fitted`), as long as the scale stays near 1
(`LEAST_FIT` to `MOST_FIT` of the size it was laid out at): the system bars showing, a window
dragged a little. A larger change, a turn or a change of view lays it out again at its own size,
so the text is drawn at its own size again (`fits` decides).
"""

from __future__ import annotations

import flet as ft

# The range of scales drawn without laying out again, of the size the part was laid out at.
# Wide enough for a phone's system bars (72 px of 915 on a Pixel 6, which shrinks a keypad that
# takes the height by about 10%) and a window dragged a little; narrow enough that the text,
# scaled, stays as sharp as it would be drawn at that size and the layout's own rules (a margin,
# a share of the room) are not visibly off.
LEAST_FIT, MOST_FIT = 0.85, 1.15


def fits(built: float, wanted: float) -> bool:
    """Whether a part laid out at scale `built` can be drawn at scale `wanted` by scaling it."""
    if built <= 0 or wanted <= 0:
        return False
    return LEAST_FIT <= wanted / built <= MOST_FIT


class Fitted:
    """`content` laid out at its own size (`natural`) and drawn scaled by `factor` from its top
    left corner, taking `natural` times `factor` in its parent's layout. Taps go through
    Flutter's hit test with the same scale, so a tap on a scaled key presses that key, and the
    positions a handler is given are in the content's own (unscaled) pixels."""

    def __init__(self, content: ft.Control, width: float, height: float) -> None:
        self.natural = (width, height)
        self.factor = self.tall = 1.0  # across, and up and down
        # Positioned in a Stack with only its left and top given, the content is laid out at
        # its own size whatever the Stack's (a plain Container would squeeze it to the scaled
        # size and its rows would overflow)
        self.inner = ft.Container(
            content, left=0, top=0, scale=ft.Scale(1.0, alignment=ft.Alignment.TOP_LEFT)
        )
        self.control = ft.Stack(
            [self.inner], width=width, height=height, clip_behavior=ft.ClipBehavior.NONE
        )

    def hold(self, content: ft.Control, width: float, height: float) -> None:
        """Hold `content`, laid out at this size, unscaled. A box is kept for the app's life
        and given its content again at each layout: Flet takes a control made afresh in the
        place of one of its kind as that one, so a reference to a box made at each layout can
        be to a control no longer on the page, and changes to it are lost (found with the
        Cauchy, 2026-12-16)."""
        self.inner.content = content
        self.laid_out(width, height)

    def laid_out(self, width: float, height: float) -> None:
        """The content was laid out again at this size: drawn at it, unscaled."""
        self.natural = (width, height)
        self.fit(1.0)

    def fit(self, factor: float, tall: float | None = None) -> None:
        """Draw the content scaled by `factor`, or by `tall` up and down when that is given
        (the Scientific app's keys, whose height alone follows a phone's)."""
        self.factor, self.tall = factor, factor if tall is None else tall
        self.inner.scale = ft.Scale(
            scale_x=factor, scale_y=self.tall, alignment=ft.Alignment.TOP_LEFT
        )
        self.control.width = self.natural[0] * factor
        self.control.height = self.natural[1] * self.tall


def reported(offers: object) -> tuple[object, ...]:
    """What the page reports that a layout depends on (installed or fullscreen, a finger, the
    safe area, Install and an update in the CASSim menu). The page reports again at every
    resize; an app lays itself out again for a report only when this has changed, and leaves
    the size to its resize handler, so a resize the handler scaled or held back (the system
    bars, `cassim.app.system_bars`) is not laid out again by the report that follows it."""
    names = (
        "installable",
        "apple_browser",  # Install's steps (Safari has no install prompt)
        "standalone",
        "in_fullscreen",
        "installed",
        "touch",
        "safe_area",
        "segments",  # a fold can change them with no resize (`cassim.app.fold`)
    )
    attention = getattr(offers, "needs_attention", False)
    return (*(getattr(offers, name, None) for name in names), attention)
