"""The Graph and Graph Editor strips of an eActivity (UG ch. 10; ClassPad check 6 AY2).

Graph & Table is the app's own screen, not a view that can be made twice, so an open strip
borrows it: the application's own graphs, window, table and sheets are held here and the
strip's are on the screen, until ✕, Back or another application. A document saved meanwhile
has both. The two strips keep the same work and differ in the window they open with.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cassim.devices.classpad import document

if TYPE_CHECKING:
    from cassim.devices.classpad.eactivity import Row
    from cassim.devices.classpad.ui.app import ClassPadApp

GRAPH, GRAPH_EDITOR = "graph", "graph_editor"  # the strips, as `eactivity.STRIPS` names them


class GraphStrip:
    """The strip that has Graph & Table, if one does."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.row: Row | None = None  # the strip on the screen
        self.own: dict[str, Any] | None = None  # the application's work, till it is back
        self._changing = False  # whose work is on the screen is being changed
        self._drawn = False  # whether the application had graphs drawn

    async def open(self, row: Row) -> None:
        """The strip's work on the Graph & Table screen, in the application's place."""
        host = self.host
        if host.busy or self.row is not None:
            return
        if self.own is None:  # else the last strip closed has not given the screen back yet
            self.own, self._drawn = host.graph_fields(), bool(host.graph.picture)
        self.row = row
        # Before the screen shows, so the application's own graphs are not seen first
        await self._show(row.data, draw=True)
        host.show_graph_app()
        host.editor_focused = row.app == GRAPH_EDITOR
        host.refresh()

    def keep(self) -> None:
        """The strip's row has what is on the screen (for a document, and on the way out)."""
        if self.row is not None and not self._changing:
            self.row.data = document.graph_part(self.host.graph_fields())

    def leave(self) -> None:
        """Another application is chosen: the strip keeps its work and Graph & Table gets its own
        back."""
        if self.row is None:
            return
        self.keep()
        self.row = None
        self.host.page.run_task(self.give_back)

    async def give_back(self) -> None:
        if self.own is None or self.row is not None:  # back already, or another strip has it
            return
        await self._show(document.graph_part(self.own), draw=self._drawn)
        self.own = None
        self.host.refresh()

    def drop(self) -> None:
        """Another document is being opened: neither is wanted."""
        self.row = self.own = None

    async def _show(self, part: dict[str, Any], *, draw: bool) -> None:
        host = self.host
        host.busy = self._changing = True
        host.refresh()
        try:
            await host.replace_graphs(document.saved_graphs(part, host.calculator.settings))
            if draw:
                host.graph.draw()
        finally:
            host.busy = self._changing = False
