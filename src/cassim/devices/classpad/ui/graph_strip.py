"""The Graph and Graph Editor strips of an eActivity (UG ch. 10; ClassPad check 6 AY2).

Graph & Table is the app's own screen, not a view that can be made twice, so an open strip
borrows it: the application's own graphs, window, table and sheets are held here and the
strip's are on the screen, until ✕, Back or another application. The strip's lines are defined
for its page and never for Main, and stay so when it is closed (check 7, BI7). A document saved
meanwhile has both. The two strips keep the same work and differ in the window they open with.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from cassim.devices.classpad import document
from cassim.doc.serialize import DocumentFileError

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
        self._rows: list[float] | None = None  # and its number table's rows, if changed by hand
        self._turn = asyncio.Lock()  # one change of whose work is on the screen at a time

    async def open(self, row: Row) -> None:
        """The strip's work on the Graph & Table screen, in the application's place."""
        host = self.host
        if host.busy or self.row is not None:
            return
        try:
            kept = document.saved_graphs(row.data, host.calculator.settings)
        except DocumentFileError as error:  # its work stays as it is, not read
            host.shell.notice("Strip", f"This strip cannot be opened: {error}")
            return
        if self.own is None:  # else the last strip closed has not given the screen back yet
            host.keep_typed_line()
            self.own, self._drawn = host.graph_fields(), bool(host.graph.picture)
            self._rows = host.table_rows
        self.row = row
        host.eact.page.graph, host.eact.page.graph_defined = row, True  # y1, … from now on
        # Before the screen shows, so the application's own graphs are not seen first
        async with self._turn:
            await self._show(kept, draw=True)
        if self.row is not row:  # another application was chosen meanwhile
            return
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
        if not self._changing:
            self.host.keep_typed_line()
        self.keep()
        self.row = None
        self.host.page.run_task(self.give_back)

    async def give_back(self) -> None:
        async with self._turn:
            if self.own is None or self.row is not None:  # back already, or another strip has it
                return
            own = document.graph_part(self.own)
            await self._show(
                document.saved_graphs(own, self.host.calculator.settings), draw=self._drawn
            )
            self.host.table_rows, self._rows = self._rows, None
            self.own = None
        self.host.refresh()

    def drop(self) -> None:
        """Another document is being opened: neither is wanted."""
        self.row = self.own = self._rows = None

    async def _show(self, kept: document.Saved, *, draw: bool) -> None:
        host = self.host
        host.busy = self._changing = True
        host.refresh()
        try:
            await host.replace_graphs(kept)
            if draw:
                host.graph.draw()
        finally:
            host.busy = self._changing = False
