"""Browser key events to key names (FR-DEV-001, FR-CALC-004).

Flet reports the key, not the typed character: `Shift+6` arrives as key `6` with shift set
(decision 0015 finding 4). So shifted symbols come from a US/AU layout table, which suits the
Chromebooks first and is wrong on other layouts until typed characters are captured (to do, see
decision 0024).
"""

from __future__ import annotations

ARROW_KEYS = frozenset(("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"))
REPEAT_DELAY = 0.45
# about what a keyboard does: 15 a second, then 25 (it was 7 a second for the first 1.5 s,
# which felt stuck: Simon, 2026-11-30)
REPEAT_SLOW_INTERVAL = 0.065
REPEAT_FAST_INTERVAL = 0.04
REPEAT_ACCELERATE_AFTER = 1.2


def repeat_interval(elapsed: float) -> float:
    return REPEAT_FAST_INTERVAL if elapsed >= REPEAT_ACCELERATE_AFTER else REPEAT_SLOW_INTERVAL


_NAMED = {
    "Arrow Left": "ArrowLeft",
    "Arrow Right": "ArrowRight",
    "Arrow Up": "ArrowUp",
    "Arrow Down": "ArrowDown",
    "Numpad Enter": "Enter",
    "Enter": "Enter",
    "Backspace": "Backspace",
    "Delete": "Delete",
    "Tab": "Tab",
    "Home": "Home",
    "Escape": "Escape",
    "Caps Lock": "CapsLock",
    "F1": "F1",
    "F2": "F2",
    "F4": "F4",
    "F10": "F10",
    "End": "End",
    "Page Up": "PageUp",
    "Page Down": "PageDown",
    "Context Menu": "ContextMenu",
    "Space": " ",
    "Slash": "/",
    "Minus": "-",
    "Equal": "=",
    "Period": ".",
    "Comma": ",",
    "Asterisk": "*",
    "Plus": "+",
    "Bracket Left": "[",
    "Bracket Right": "]",
    "Semicolon": ";",
    "Quote": "'",
    "Backslash": "\\",
    "Backquote": "`",
    "Numpad Add": "+",
    "Numpad Subtract": "-",
    "Numpad Multiply": "*",
    "Numpad Divide": "/",
    "Numpad Decimal": ".",
}
_SHIFTED = {
    **dict(zip("1234567890", "!@#$%^&*()", strict=True)),
    "-": "_",
    "=": "+",
    "[": "{",
    "]": "}",
    ";": ":",
    "'": '"',
    ",": "<",
    ".": ">",
    "/": "?",
    "\\": "|",
    "`": "~",
}


def key_name(
    key: str, *, shift: bool = False, ctrl: bool = False, alt: bool = False, meta: bool = False
) -> str | None:
    """The name a computer keymap uses for this event, or None for a bare modifier or a key we
    do not know. A typed character is its own name (`^`); a command key is `ctrl+z`,
    `shift+Tab`, `alt+Enter`. The Mac Command key counts as ctrl."""
    base = _NAMED.get(key, key)
    command = ctrl or meta
    if len(base) == 1:
        if base.isalpha():
            base = base.upper() if shift and not (command or alt) else base.lower()
        elif shift and base in _SHIFTED:
            base = _SHIFTED[base]
        if not (command or alt):
            return base
        shifted_letter = "shift+" if alt and shift and base.isalpha() else ""
        return ("ctrl+" if command else "") + ("alt+" if alt else "") + shifted_letter + base
    if base not in _NAMED.values():
        return None  # bare modifiers, other F-keys...
    return (
        ("ctrl+" if command else "") + ("alt+" if alt else "") + ("shift+" if shift else "") + base
    )


def in_case(name: str | None, *, caps: bool) -> str | None:
    """A typed letter's name with caps lock on or off: on, it swaps case (Shift gives a small
    letter). Flet does not say which it is; the page does (`Shell.caps_lock`)."""
    letter = name is not None and len(name) == 1 and name.isalpha()
    return name.swapcase() if caps and letter and name is not None else name
