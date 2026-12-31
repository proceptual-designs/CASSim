"""The key press history beside the calculator in Computer view (owner's layout, 2026-12-02).

Each key is kept as it is labelled on the keypad, with the layer it was pressed on (SHIFT or
ALPHA shows as its own key before it, as the makers' key logs do), and with the name a screen
reader says for it. A press of `=` ends the line, so each calculation reads on its own. Nothing
here imports Flet.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cassim.devices.scientific import keys as k

MAX_KEYS = 400  # the oldest lines go first once the history holds more keys than this

# Keys a computer keyboard sends that no keypad has, as the history shows them.
KEYBOARD_FACES = {k.HOME: "Home", k.END: "End", k.REL_EQ: "=", k.REL_LT: "<", k.REL_GT: ">"}
# Their names, where the face is a sign a screen reader may skip.
KEYBOARD_NAMES = {k.REL_EQ: "Equal to", k.REL_LT: "Less than", k.REL_GT: "Greater than"}


def face_of(key: str) -> str:
    """How the history shows a key typed on the computer keyboard that the shown keypad has no
    key for (the TI-34's sin, the EL-531's x⁻¹, Home): the face of the fx-82's key, never
    the key's id."""
    spec = k.KEYS_BY_ID.get(key)
    return spec.label if spec is not None else KEYBOARD_FACES.get(key, key)


def name_of(key: str) -> str:
    """What a screen reader says for a key `face_of` shows: "Square root", not √."""
    spec = k.KEYS_BY_ID.get(key)
    return spec.spoken if spec is not None else KEYBOARD_NAMES.get(key, face_of(key))


@dataclass(frozen=True)
class Press:
    """One key in the history: its face, and the name a screen reader says for it."""

    face: str
    name: str


@dataclass
class KeyLog:
    """The keys pressed, in lines: a line ends after `=`."""

    lines: list[list[Press]] = field(default_factory=lambda: [[]])
    dropped: int = 0  # the lines no longer kept, so each line has a number of its own
    version: int = 0  # changes with every key and every clear, so a view redraws only then

    def press(self, face: str, name: str, *, ends_line: bool = False) -> None:
        """Add a key by its face and its spoken name; `ends_line` for `=`, so the next key
        starts a new line."""
        self.version += 1
        self.lines[-1].append(Press(face, name))
        if ends_line:
            self.lines.append([])
        while sum(len(line) for line in self.lines) > MAX_KEYS and len(self.lines) > 1:
            del self.lines[0]
            self.dropped += 1

    def clear(self) -> None:
        self.version += 1
        self.dropped += len(self.lines)
        self.lines = [[]]

    def numbered(self) -> dict[int, list[Press]]:
        """The lines with keys in them, by number: a line's number does not change."""
        return {at: line for at, line in enumerate(self.lines, self.dropped) if line}

    @property
    def empty(self) -> bool:
        return not any(self.lines)

    def text(self) -> str:
        """The history as text, a line per calculation, each key in brackets: `[1] [+] [1] [=]`."""
        return "\n".join(" ".join(f"[{key.face}]" for key in line) for line in self.lines if line)
