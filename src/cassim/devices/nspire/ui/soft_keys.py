"""The hidden text box behind a page that draws its own text.

A browser shows its on-screen keyboard only for a focused text box, and the calculator draws its
entry line itself. So in Computer view on a phone or tablet a hidden text box takes the focus when
the user taps where typing goes (the entry line, a sheet cell), and what is typed into it is turned
into calculator keys. A Notes page has one of its own, for a computer's keyboard too. Either is read
by `cassim.device.typing_box`: emptying the box after each key counted a key twice when the next was
typed before the box had been emptied (7*6 gave 462 on a busy computer, 2026-12-27).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from cassim.device.keys import Binding
from cassim.device.typing_box import Reset, TypingBox

if TYPE_CHECKING:
    from collections.abc import Callable

# Actions after which typing is expected: a tap in the entry line or on a cell
TYPING_ACTIONS = frozenset({"place", "extend", "sheet_tap", "sheet_bar"})
TYPED = frozenset({"insert", "backspace", "enter"})  # keys the hidden box reports
# The page does these, and the hidden box does something else with the same key
DONE = frozenset(
    {"paste", "cut", "undo", "redo", "delete_word_left", "delete_word_right", "approximate"}
)


def box(
    changed: Callable[[ft.Event[ft.TextField]], None], focused: Callable[[bool], None]
) -> tuple[TypingBox, ft.TextField]:
    """What is known of the hidden box, and the box."""
    typing = TypingBox()
    return typing, ft.TextField(
        value=typing.value,
        multiline=True,  # so that Enter does not put a phone's keyboard down
        max_lines=2,
        autocorrect=False,
        enable_suggestions=False,
        on_change=changed,
        # Nothing to do, but the box must have this: without it, Flet puts the cursor back where the
        # last reset had it whenever the box is drawn again, in the middle of what was typed since
        on_selection_change=lambda _: None,
        on_focus=lambda _: focused(True),
        on_blur=lambda _: focused(False),
    )


def reset(sink: ft.TextField, typing: TypingBox, why: Reset = "room") -> None:
    """Start the box again, with its cursor at the end."""
    sink.value = value = typing.reset(why)
    sink.selection = ft.TextSelection(base_offset=len(value), extent_offset=len(value))


def heard(
    sink: ft.TextField, typing: TypingBox, event: ft.Event[ft.TextField] | None
) -> list[Binding]:
    """The keys of a report from the box."""
    # The event's own text: the control's may be a later one already, or a reset's
    said = None if event is None else event.data
    keys = typing.changed(said if isinstance(said, str) else sink.value or "")
    # A report from before a reset may have taken the reset's place before it was sent
    if typing.full or (typing.behind and sink.value != typing.value):
        reset(sink, typing)
    return keys


def takes(sink: ft.TextField, typing: TypingBox, action: str) -> bool:
    """Whether the box reports this key of a computer's, so it is not to be typed twice. After any
    other the box's own cursor may have moved, so it starts again."""
    if action in TYPED:
        return True
    reset(sink, typing, "done" if action in DONE else "moved")
    return False
