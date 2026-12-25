"""The split-screen table beside a Graphs page's plot (`pages/graph_table`, PLAN.md M4 4e).

Drawn with plain controls: a table is a few columns of a dozen short numbers. A tap on a cell
puts the cursor there and gives the table the focus; a drag up or down, or the wheel, scrolls
its rows.
"""

from __future__ import annotations

from collections.abc import Callable

import flet as ft

from cassim.app.theme import Theme
from cassim.device.keys import Action
from cassim.devices.nspire.pages import graph_table
from cassim.devices.nspire.pages.graphs import Graphs

ROW = 20  # a row's height, in the handheld's pixels
HEAD = 2  # header rows: the function's name, then its expression
LINE = 22  # the line under the table that shows the cursor's cell


class GraphTableView:
    def __init__(
        self, theme: Theme, on_action: Callable[[Action, str], None], scale: Callable[[], float]
    ) -> None:
        self.theme = theme
        self.on_action = on_action
        self.scale = scale
        self._dragged = 0.0  # pixels dragged and not yet turned into rows
        self.control = ft.Container(visible=False)

    def rows_for(self, height: float) -> int:
        """How many data rows fit in `height`."""
        row = ROW * self.scale()
        return max(int((height - (HEAD * row) - LINE * self.scale()) // row), 1)

    def refresh(self, graphs: Graphs, width: float, height: float) -> None:
        table = graphs.table
        self.control.visible = table is not None
        if table is None:
            self.control.content = None
            return
        scale = self.scale()
        edge = 2 * scale  # the pane's border, on every side
        table.rows_shown = self.rows_for(height - 2 * edge)
        row_height = ROW * scale
        size = 11 * scale
        columns = len(table.columns) + 1
        cell_width = (width - 2 * edge) / max(columns, 2)
        ink, grid = self.theme.screen_text, self.theme.sheet_grid

        def cell(text: str, row: int, column: int, *, head: bool = False) -> ft.Control:
            picked = (
                not head
                and table.focused
                and row == table.row - table.top
                and column == table.column
            )
            return ft.Container(
                ft.Text(
                    text,
                    size=size,
                    color=ink,
                    no_wrap=True,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    weight=ft.FontWeight.BOLD if head and row == 0 else None,
                ),
                width=cell_width,
                height=row_height,
                alignment=ft.Alignment.CENTER_RIGHT if not head else ft.Alignment.CENTER_LEFT,
                padding=ft.Padding.symmetric(horizontal=3 * scale),
                bgcolor=self.theme.selection
                if picked
                else (self.theme.sheet_header if head or column == 0 else None),
                border=ft.Border(right=ft.BorderSide(0.5, grid), bottom=ft.BorderSide(0.5, grid)),
                on_click=None
                if head
                else (lambda _, r=row, c=column: self.on_action("graphs", f"table_tap:{r},{c}")),
            )

        variable = graph_table.variable(graphs)
        names = [variable, *(f"{name}({variable}):=" for name in table.columns)]
        formulas = ["", *(graph_table.expression(graphs, name) for name in table.columns)]
        rows: list[ft.Control] = [
            ft.Row([cell(text, 0, c, head=True) for c, text in enumerate(names)], spacing=0),
            ft.Row([cell(text, 1, c, head=True) for c, text in enumerate(formulas)], spacing=0),
        ]
        for r, (x, values) in enumerate(graph_table.cells(graphs)):
            rows.append(
                ft.Row(
                    [cell(text, r, c) for c, text in enumerate([x, *values])],
                    spacing=0,
                )
            )
        line = ft.Container(
            ft.Text(graph_table.selected_text(graphs), size=size, color=ink, no_wrap=True),
            height=LINE * scale,
            alignment=ft.Alignment.CENTER_LEFT,
            padding=ft.Padding.symmetric(horizontal=4 * scale),
            border=ft.Border(top=ft.BorderSide(1, grid)),
        )
        body = ft.GestureDetector(
            ft.Column(rows, spacing=0),
            on_vertical_drag_start=self._drag_start,
            on_vertical_drag_update=self._drag,
            on_scroll=self._wheel,
            expand=True,
        )
        self.control.content = ft.Column([body, line], spacing=0, expand=True)
        self.control.width = width
        self.control.height = height
        # the focused pane is outlined, as on the device
        self.control.border = ft.Border.all(
            edge, self.theme.screen_accent if table.focused else grid
        )

    def _drag_start(self, _: object = None) -> None:
        self._dragged = 0.0

    def _drag(self, event: ft.DragUpdateEvent) -> None:
        if event.primary_delta is not None:
            self._scroll_pixels(-event.primary_delta)

    def _wheel(self, event: ft.ScrollEvent) -> None:
        self._scroll_pixels(event.scroll_delta.y)

    def _scroll_pixels(self, pixels: float) -> None:
        """Whole rows: the pixels add up until they make one."""
        self._dragged += pixels
        row = ROW * self.scale()
        rows = int(self._dragged / row)
        if rows:
            self._dragged -= rows * row
            self.on_action("graphs", f"table_scroll:{rows}")
