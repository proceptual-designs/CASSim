"""Parts of the page that seldom change, left out of the page's updates (NFR-PERF-006).

Flet looks through everything on the page for changes at each update, changed or not: Noether's
keypad was four fifths of that for each key pressed on it, and Cauchy's menus a third to a half.
An isolated control is stepped over. What changes inside one is not seen until its own `send()`,
so whatever changes it must end with that. `docs/design/flet-notes.md`, section 3.3.
"""

from __future__ import annotations

import contextlib

import flet as ft


class Apart(ft.BaseControl):
    """What the isolated controls below share."""

    def send(self) -> None:
        """Send what has changed inside, and nothing else. Off the page there is no need: a part
        put on the page is sent whole."""
        with contextlib.suppress(RuntimeError):
            ft.BaseControl.update(self)

    def update(self) -> None:
        """Flet calls this after a handler of anything inside: such a handler may have changed
        the rest of the page, as it may from anywhere else."""
        ft.BaseControl.update(self)
        self.page.update()


@ft.control("Column", isolated=True)
class ApartColumn(Apart, ft.Column):
    """A column sent only by its own `send()`."""


@ft.control("MenuBar", isolated=True)
class ApartMenuBar(Apart, ft.MenuBar):
    """A menu bar sent only by its own `send()`. Its list of menus is still sent with the page:
    it is what is inside a menu that needs `send()`."""


def send_parts_with(controls: list[ft.Control]) -> None:
    """Send the isolated parts that hold these controls, which something else has changed."""
    parts: dict[int, Apart] = {}
    for control in controls:
        above: object = control
        while isinstance(above, ft.BaseControl):
            if isinstance(above, Apart):
                parts[id(above)] = above
            above = above.parent
    for part in parts.values():
        part.send()
