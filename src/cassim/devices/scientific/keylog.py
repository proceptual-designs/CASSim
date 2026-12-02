"""The key press history beside the calculator in Computer view (owner's layout, 2026-12-02).

Each key is kept as it is labelled on the keypad, with the layer it was pressed on (SHIFT or
ALPHA shows as its own key before it, as the makers' key logs do). A press of `=` ends the line,
so each calculation reads on its own. Nothing here imports Flet.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_KEYS = 400  # the oldest lines go first once the history holds more keys than this


@dataclass
class KeyLog:
    """The keys pressed, in lines: a line ends after `=`."""

    lines: list[list[str]] = field(default_factory=lambda: [[]])
    version: int = 0  # changes with every key and every clear, so a view redraws only then

    def press(self, face: str, *, ends_line: bool = False) -> None:
        """Add a key; `ends_line` for `=`, so the next key starts a new line."""
        self.version += 1
        self.lines[-1].append(face)
        if ends_line:
            self.lines.append([])
        while sum(len(line) for line in self.lines) > MAX_KEYS and len(self.lines) > 1:
            del self.lines[0]

    def clear(self) -> None:
        self.version += 1
        self.lines = [[]]

    @property
    def empty(self) -> bool:
        return not any(self.lines)

    def text(self) -> str:
        """The history as text, a line per calculation, each key in brackets: `[1] [+] [1] [=]`."""
        return "\n".join(" ".join(f"[{face}]" for face in line) for line in self.lines if line)
