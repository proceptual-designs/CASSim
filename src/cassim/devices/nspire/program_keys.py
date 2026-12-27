"""What `getKey` gives for each key (SDD-19 part 2; the names seen on the emulator, check 6 run 14,
CF1, CF2 and CF6). A computer's key gives the same text as the keypad's; ctrl with a key gives
nothing, and neither do ctrl, shift and the flag key alone."""

from __future__ import annotations

from cassim.devices.nspire.keymap import KEYPAD_KEYS

MINUS, NEGATE = "−", "-"
_CHARACTERS = {
    "plus": "+",
    "minus": MINUS,
    "neg": NEGATE,
    "times": "*",
    "div": "/",
    "pow": "^",
    "space": " ",
    "EE": "ᴇ",
}
_NAMES = {
    "click": "center",
    "square": "square",
    "10x": "10power",
    "templates": "template",
    "catalog": "cat",
    "punct": "?!",
    **{name: name for name in ("up", "down", "left", "right", "enter", "esc", "tab", "del")},
    **{name: name for name in ("trig", "var", "pi", "return", "menu", "doc", "exp")},
}


def keypad_text(name: str, layer: str = "") -> str:
    """A keypad key's text, "" for one that gives none. `layer` is a modifier pressed first."""
    if layer == "ctrl":
        return ""
    if len(name) == 1:
        return name.upper() if layer == "shift" else name
    return _CHARACTERS.get(name) or _NAMES.get(name, "")


def computer_text(key: str) -> str:
    """The same for a computer's key, by the name the keymaps give it (`A`, `ArrowLeft`)."""
    if len(key) == 1:
        return typed_text(key)
    return keypad_text(KEYPAD_KEYS[key]) if key in KEYPAD_KEYS else ""


def typed_text(character: str) -> str:
    """The same for a character from an on-screen keyboard."""
    return MINUS if character == "-" else character
