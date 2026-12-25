"""File ▸ Save Graph Memory and Open Graph Memory in the Graph Editor: every sheet's lines kept
under a name, in the document (ClassPad check 6 AV17; the device's Folder box is left out, as
Cauchy has no folders)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.device.wizard import Field
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.ui.statistics_view import computer_dialog

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.classpad import document
    from cassim.devices.classpad.ui.app import ClassPadApp

SAVE, OPEN = "Save Graph Memory", "Open Graph Memory"
NOTHING_KEPT = "Nothing is saved yet: Save Graph Memory keeps the Graph Editor's lines."
NO_LINES = "The Graph Editor has no lines to save."


class GraphMemory:
    """The sets of lines kept, by name."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.kept: dict[str, tuple[document.Graph, ...]] = {}

    def open_save(self) -> object:
        host = self.host
        if not host.graph_lines():
            return host.shell.notice(SAVE, NO_LINES)

        def check(entered: dict[str, str]) -> str | Callable[[], object]:
            name = entered["name"].strip()
            if not stats.is_name(name):
                return "Invalid name"
            if name not in self.kept:
                return lambda: self.save(name)
            question = f"Replace {name}, saved before?"
            return lambda: host.confirm(SAVE, question, lambda: self.save(name))

        fields = (Field("name", "Name", ""),)
        if host.device:
            return host.open_screen(SAVE, fields, check, elsewhere=lambda _: self.open_save())
        return computer_dialog(host, SAVE, fields, check)

    def save(self, name: str) -> None:
        self.kept[name] = tuple(self.host.graph_lines())
        self.host.refresh()

    def open_open(self) -> object:
        host = self.host
        if not self.kept:
            return host.shell.notice(OPEN, NOTHING_KEPT)

        def check(entered: dict[str, str]) -> str | Callable[[], object]:
            name = entered["name"]
            if set(host.graph_lines()) <= set(self.kept[name]):  # nothing would be lost
                return lambda: self.open(name)
            question = "Replace the lines in the Graph Editor?"
            return lambda: host.confirm(OPEN, question, lambda: self.open(name))

        names = tuple((name, name) for name in self.kept)
        fields = (Field("name", "Name", names[0][0], choices=names),)
        if host.device:
            return host.open_screen(OPEN, fields, check, elsewhere=lambda _: self.open_open())
        return computer_dialog(host, OPEN, fields, check)

    def open(self, name: str) -> None:
        self.host.page.run_task(self.host.replace_graph_lines, self.kept[name])
