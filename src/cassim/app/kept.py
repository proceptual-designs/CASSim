"""Drawn controls kept from one redraw to the next (NFR-PERF-006).

An app redraws the whole of itself after a key, and Flet sends the browser what is new. A control
made again is new even when it looks the same, so a long history or a keypad was sent whole for
every digit. A part drawn through `Kept` is made again only when what it is drawn from changes.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any


class Kept[T]:
    """Drawn parts by their place, each with the values it was drawn from."""

    def __init__(self) -> None:
        self._parts: dict[Hashable, tuple[Any, T]] = {}

    def get(self, place: Hashable, drawn_from: object, draw: Callable[[], T]) -> T:
        """The part at `place`: as it is if it was drawn from the same values, else drawn now.
        `drawn_from` holds everything the look and the actions of the part depend on."""
        old = self._parts.get(place)
        if old is not None and old[0] == drawn_from:
            return old[1]
        part = draw()
        self._parts[place] = (drawn_from, part)
        return part

    def keep_only(self, places: set[Any]) -> None:
        """Forget the parts at any other place (a history that got shorter)."""
        for place in self._parts.keys() - places:
            del self._parts[place]
