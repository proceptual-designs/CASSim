"""Graph & Table's Summary Table on the screen, in the lower half in place of the graph (SDD-16
section 5; `summary_table`; ClassPad check 6 AV14). It shows one graph's table; past the top or
the bottom row the cursor goes to the graph before or after (ours)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft
import flet.canvas as cv

from cassim.app.scene_canvas import layer_shapes
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import summary_table as model

if TYPE_CHECKING:
    from cassim.devices.classpad.ui.app import ClassPadApp

NO_GRAPH = "Tick a y= graph in the Graph Editor first."
_STEPS = {kb.UP: (-1, 0), kb.DOWN: (1, 0), kb.LEFT: (0, -1), kb.RIGHT: (0, 1)}


class SummaryView:
    """The table of the graph `name`, and its cursor."""

    def __init__(self, host: ClassPadApp) -> None:
        self.host = host
        self.name = ""
        self.cursor = model.SummaryCursor()
        self.kept: tuple[object, model.Summary] | None = None
        self.canvas = cv.Canvas()
        self.control = ft.GestureDetector(content=self.canvas, on_tap_up=self._tapped)

    def names(self) -> list[str]:
        """The graphs with a summary table: the `y=` ones ticked."""
        return [function.name for _, function in self.host.graph.drawn()]

    def show(self) -> bool:
        """The table made for the Graph Editor's line, or the first graph ticked; False (and a
        message) with none."""
        names = self.names()
        if not names:
            self.host.shell.notice(model.TITLE, NO_GRAPH)
            return False
        line = self.host.graph_line
        self.name = line if line in names else names[0]
        self.cursor, self.kept = model.SummaryCursor(), None
        return True

    def remake(self) -> None:
        """ReTable: worked out again for the View Window as it is now."""
        self.kept = None
        self.host.refresh()

    def table(self) -> model.Summary | None:
        """The table, kept till its graph changes; made for the View Window there was."""
        names = self.names()
        if not names:
            return None
        if self.name not in names:
            self.name, self.kept = names[0], None
        function = self.host.graph.named(self.name).compiled
        if function is None:
            return None
        key = (self.name, function.source)
        if self.kept is None or self.kept[0] != key:
            self.kept = (key, model.summary(function, self.host.graph.window))
        return self.kept[1]

    def foot(self) -> str:
        """The selected cell in full, as the line under the table has it."""
        table, at = self.table(), self.cursor.column
        if table is None or not 0 < at <= len(table.columns):
            return ""
        return model.described(table.columns[at - 1], self.cursor.row)

    def place(self) -> tuple[str, float] | None:
        """The graph, and the x of the cursor's column: on a sign, half way between the columns
        beside it (check 7, BJ4)."""
        table = self.table()
        if table is None:
            return None
        at = max(0, self.cursor.column - 1)
        beside = [c.x for c in table.columns[max(0, at - 1) : at + 2] if isinstance(c, model.Place)]
        here = table.columns[at]
        x = here.x if isinstance(here, model.Place) else sum(beside) / len(beside)
        return self.name, x

    def places(self) -> dict[str, tuple[float, ...]]:
        """The x-values of every ticked graph's own table, for G-Plot (check 7, BJ5)."""
        graph = self.host.graph
        compiled = {name: graph.named(name).compiled for name in self.names()}
        return {
            name: tuple(place.x for place in model.summary(function, graph.window).places)
            for name, function in compiled.items()
            if function is not None
        }

    def draw(self, width: float, height: float) -> None:
        self.canvas.width, self.canvas.height = width, height
        table = self.table()
        if table is None:
            self.canvas.shapes = []
            return
        function = self.host.line_shown(self.name), self.host.graph.colour(self.name)
        scene = model.summary_scene(
            table, self.cursor, width, height, self.host.table_scale(), function=function
        )
        colours = self.host.graph_colours()
        self.canvas.shapes = [
            shape for layer in scene.layers for shape in layer_shapes(layer, colours)
        ]

    def key(self, action: str) -> bool:
        """The cursor keys; False for any other key."""
        if action not in _STEPS:
            return False
        table = self.table()
        if table is None:
            return True
        down, across = _STEPS[action]
        row = self.cursor.row + down
        if 0 <= row < len(model.ROWS):
            self.cursor.move(len(table.columns), down=down, across=across)
        else:
            self._next_graph(down)
        self.host.refresh()
        return True

    def _next_graph(self, way: int) -> None:
        names = self.names()
        at = names.index(self.name) + way
        if 0 <= at < len(names):
            self.name, self.cursor = names[at], model.SummaryCursor()
            self.cursor.row = 0 if way > 0 else len(model.ROWS) - 1

    def _tapped(self, event: ft.TapEvent) -> None:
        if event.local_position is not None:
            self.tap(event.local_position.x, event.local_position.y)

    def tap(self, x: float, y: float) -> None:
        """A tap on a cell selects it, and gives the table the cursor keys."""
        self.host.table_active, self.host.editor_focused = True, False
        table = self.table()
        if table is not None:
            found = model.cell_at(table, self.cursor, x, y, self.host.table_scale())
            if found is not None:
                self.cursor.row, self.cursor.column = found
        self.host.refresh()
