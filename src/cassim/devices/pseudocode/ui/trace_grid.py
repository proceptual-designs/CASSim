"""The trace table grid: resizable columns, shared by the trace pane and the call dialogs."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from typing import cast

import flet as ft

LINE_COLUMN_WIDTH = 40
VARIABLE_COLUMN_WIDTH = 76
CONDITION_COLUMN_WIDTH = 130
OUTPUT_COLUMN_WIDTH = 140
ROW_HEIGHT = 38
TEXT_SIZE = 12
# Fitting a column to its text (size 12): an average character, the cell's padding, and the
# header's resize grip. Fitted columns stay between these widths; longer text wraps.
CHAR_WIDTH = 7.2
CELL_PADDING = 16
GRIP_WIDTH = 16
MIN_FITTED_WIDTH = 48
MAX_FITTED_WIDTH = 300

# (key, title, default width): `__line__` is the fixed Line column, `__output__` Calcs / Output.
Column = tuple[str, str, float]


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError):
        control.update()


def fit_width(title: str, values: list[str]) -> float:
    """A column just wide enough for its title and its longest cell, so short values do not
    leave space and longer ones do not wrap (up to MAX_FITTED_WIDTH)."""
    longest = max((len(value) for value in values), default=0)
    wanted = max(longest * CHAR_WIDTH, len(title) * CHAR_WIDTH + GRIP_WIDTH) + CELL_PADDING
    return min(MAX_FITTED_WIDTH, max(MIN_FITTED_WIDTH, round(wanted)))


class TraceGrid:
    """Draws a trace table whose columns resize by dragging the grip in their header.

    `widths` is kept between draws, so a resized column stays resized when the table is
    redrawn; a column the user has not resized takes its default width again each draw. A
    row in `calls` (row number -> step) is a call to a function defined in the
    code: its Calcs / Output cell has a button that calls `open_call` with the step."""

    def __init__(
        self,
        open_call: Callable[[int], None],
        widths: dict[str, float] | None = None,
        fallback_fonts: list[str] | None = None,
    ) -> None:
        self.open_call = open_call
        # Fonts for characters the default font lacks (✔, ✘, ←), as in the code and console.
        self.fallback_fonts = fallback_fonts
        self.widths: dict[str, float] = (
            widths
            if widths is not None
            else {"__line__": LINE_COLUMN_WIDTH, "__output__": OUTPUT_COLUMN_WIDTH}
        )
        self.resized: set[str] = set()  # columns the user has dragged to a width
        self.active_columns: list[str] = []
        self.resize_controls: dict[str, list[ft.Container]] = {}
        self.container: ft.Container | None = None
        self.scale = 1.0  # Appearance > Text size: the text, its rows and the Line column grow
        self.edge: str | None = None  # the cells' lines: the theme's `chip_edge`, set by the app
        # A redraw keeps the rows it draws again unchanged (a Step late in a long trace built
        # and sent 2,000 cells again): Flet matches a control it has sent by identity and sends
        # only the rows that are new. They are kept while the columns, their widths, the text
        # size and the lines' colour stay the same.
        self._look: tuple[object, ...] = ()
        self._rows: dict[tuple[object, ...], ft.Row] = {}
        self._headers: list[ft.Container] = []
        self.body = ft.Column([], scroll=ft.ScrollMode.AUTO, expand=True, spacing=0)
        self.header_row = ft.Row([], spacing=0, tight=True)
        self.grid = ft.Row(
            [],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
            on_size_change=self.room_changed,
            size_change_interval=100,
        )
        # The width the table has on the page (None until it is laid out): Calcs / Output
        # fills what the other columns leave, so the table is no wider than its pane and the
        # body's scroll bar, at the table's right edge, is in sight (Simon, 2026-12-20)
        self.room: float | None = None
        self.frozen: ft.Column | None = None  # the kept first column, in `build_frozen`

    def px(self, size: float) -> float:
        return size * self.scale

    def build(
        self,
        columns: list[Column],
        rows: list[list[str]],
        calls: dict[int, int] | None = None,
        first_step: int = 1,
    ) -> ft.Control:
        """`first_step` is the step the first row is: a Line cell's hint says which step its
        row is (rows hidden above a long table shift it)."""
        for key, _, default in columns:
            if key not in self.resized:
                self.widths[key] = self.px(default)
        self.active_columns = [key for key, _, _ in columns]
        self.fill_output()
        self.resize_controls = {key: [] for key in self.active_columns}
        look = (
            tuple(columns),
            tuple(self.widths[key] for key in self.active_columns),
            self.scale,
            self.edge,
        )
        if look != self._look:
            self._look = look
            self._rows = {}
            self._headers = [self._header(key, title) for key, title, _ in columns]
        for key, control in zip(self.active_columns, self._headers, strict=True):
            self.resize_controls[key].append(control)
        rows_kept: dict[tuple[object, ...], ft.Row] = {}
        body_rows: list[ft.Control] = []
        calls = calls or {}
        for number, row in enumerate(rows):
            step = first_step + number
            call = calls.get(number)
            row_key = (step, tuple(row), call)
            drawn = self._rows.get(row_key)
            if drawn is None:
                drawn = ft.Row(
                    [
                        self._call_cell(key, value, call)
                        if key == "__output__" and call is not None
                        else self._cell(key, value, f"Step {step}")
                        for key, value in zip(self.active_columns, row, strict=True)
                    ],
                    spacing=0,
                    tight=True,
                    height=self.px(ROW_HEIGHT),
                )
            rows_kept[row_key] = drawn
            for key, control in zip(self.active_columns, drawn.controls, strict=True):
                self.resize_controls[key].append(cast("ft.Container", control))
            body_rows.append(drawn)
        self._rows = rows_kept
        self.body.controls = body_rows
        self.header_row.controls = list(self._headers)
        width = sum(self.widths[key] for key, _, _ in columns)
        if self.container is None:
            self.container = ft.Container(
                ft.Column([self.header_row, self.body], spacing=0, expand=True), expand=True
            )
            self.grid.controls = [self.container]
        self.container.width = width
        return self.grid

    def build_frozen(self, columns: list[Column], rows: list[list[str]]) -> ft.Control:
        """The table with its first column kept in place while the rest scrolls sideways (the
        horizontal trace's Code column, as the vertical trace keeps its header row: Simon,
        2026-12-21). Both parts scroll up and down together; the header row scrolls with them."""
        for key, _, default in columns:
            if key not in self.resized:
                self.widths[key] = self.px(default)
        self.active_columns = [key for key, _, _ in columns]
        self.resize_controls = {key: [] for key in self.active_columns}
        self._look, self._rows = (), {}  # the shared grid's kept rows are not these
        headers = [self._header(key, title) for key, title, _ in columns]
        cells = [
            [self._cell(key, value) for key, value in zip(self.active_columns, row, strict=True)]
            for row in rows
        ]
        for index, key in enumerate(self.active_columns):
            self.resize_controls[key] = [headers[index], *(row[index] for row in cells)]
        first = ft.Column([headers[0], *(row[0] for row in cells)], spacing=0, tight=True)
        rest = ft.Column(
            [
                ft.Row(list[ft.Control](headers[1:]), spacing=0, tight=True),
                *(
                    ft.Row(
                        list[ft.Control](row[1:]), spacing=0, tight=True, height=self.px(ROW_HEIGHT)
                    )
                    for row in cells
                ),
            ],
            spacing=0,
            tight=True,
        )
        self.frozen = first
        return ft.Column(
            [
                ft.Row(
                    [first, ft.Row([rest], scroll=ft.ScrollMode.AUTO, expand=True, spacing=0)],
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                )
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
        )

    def fill_output(self) -> bool:
        """Widen Calcs / Output, unless dragged to a width, to fill the room the other
        columns leave; at least its own width. Whether its width changed."""
        key = "__output__"
        if self.room is None or key not in self.active_columns or key in self.resized:
            return False
        others = sum(self.widths[column] for column in self.active_columns if column != key)
        width = max(self.px(OUTPUT_COLUMN_WIDTH), self.room - others)
        if abs(width - self.widths.get(key, 0)) < 1:
            return False
        self.widths[key] = width
        return True

    def room_changed(self, event: ft.LayoutSizeChangeEvent) -> None:
        if self.room is not None and abs(event.width - self.room) < 1:
            return
        self.room = event.width
        if not self.fill_output():
            return
        self._look = (
            *self._look[:1],
            tuple(self.widths[k] for k in self.active_columns),
            *self._look[2:],
        )
        self.show_widths("__output__")

    def show_widths(self, key: str) -> None:
        """Send a column's new width, and the table's, to the page."""
        for control in self.resize_controls.get(key, []):
            control.width = self.widths[key]
            _safe_update(control)
        if self.container is not None:
            self.container.width = sum(self.widths[column] for column in self.active_columns)
            _safe_update(self.container)

    def resize(self, key: str, event: ft.DragUpdateEvent) -> None:
        if key == "__line__" or event.global_delta is None:
            return
        current = self.widths.get(key, VARIABLE_COLUMN_WIDTH)
        self.widths[key] = min(420, max(48, current + event.global_delta.x))
        self.resized.add(key)
        self.show_widths(key)
        if self.fill_output():  # Calcs / Output takes up the room the column gave or took
            self.show_widths("__output__")

    def _header(self, key: str, title: str) -> ft.Container:
        width = self.widths[key]
        if key == "__line__":
            return ft.Container(
                ft.Text(
                    title,
                    weight=ft.FontWeight.BOLD,
                    size=self.px(TEXT_SIZE),
                    no_wrap=True,
                    text_align=ft.TextAlign.CENTER,
                ),
                width=self.widths[key],
                height=self.px(ROW_HEIGHT),
                padding=0,
                border=ft.Border.all(1, self.edge),
                alignment=ft.Alignment.CENTER,
            )

        def resize(event: ft.DragUpdateEvent) -> None:
            self.resize(key, event)

        grip = ft.GestureDetector(
            ft.Icon(ft.Icons.DRAG_INDICATOR, size=12),
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            on_horizontal_drag_update=resize,
            drag_interval=25,
            tooltip=f"Resize {title} column",
        )
        return ft.Container(
            ft.Row(
                [
                    ft.Text(title, weight=ft.FontWeight.BOLD, size=self.px(TEXT_SIZE), expand=True),
                    grip,
                ],
                tight=True,
                spacing=2,
            ),
            width=width,
            height=self.px(ROW_HEIGHT),
            padding=ft.Padding.symmetric(horizontal=6),
            border=ft.Border.all(1, self.edge),
            alignment=ft.Alignment.CENTER_LEFT,
        )

    def _cell(self, key: str, value: str, step: str = "") -> ft.Container:
        return ft.Container(
            ft.Text(
                value,
                size=self.px(TEXT_SIZE),
                selectable=True,
                no_wrap=key == "__line__",
                font_family_fallback=self.fallback_fonts,
            ),
            width=self.widths.get(key, VARIABLE_COLUMN_WIDTH),
            height=self.px(ROW_HEIGHT),
            padding=ft.Padding.symmetric(horizontal=6, vertical=4),
            border=ft.Border.all(1, self.edge),
            alignment=ft.Alignment.CENTER_LEFT,
            tooltip=step if key == "__line__" and step else None,
        )

    def _call_cell(self, key: str, value: str, call: int) -> ft.Container:
        """The call and a button that opens the call's own trace (FR-TRC-013)."""
        expand = f"Expand {value.partition(' → ')[0]}"  # the call, not its value
        return ft.Container(
            ft.Row(
                [
                    # First, so it shows even when a phone cuts the column off on the right.
                    # A tooltip alone left a screen reader with an unnamed button.
                    ft.Semantics(
                        content=ft.IconButton(
                            icon=ft.Icons.OPEN_IN_NEW,
                            icon_size=14,
                            width=28,
                            height=28,
                            padding=0,
                            tooltip=expand,
                            on_click=lambda _: self.open_call(call),
                        ),
                        label=expand,
                        button=True,
                    ),
                    ft.Text(
                        value,
                        size=self.px(TEXT_SIZE),
                        selectable=True,
                        expand=True,
                        font_family_fallback=self.fallback_fonts,
                    ),
                ],
                spacing=2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=self.widths.get(key, OUTPUT_COLUMN_WIDTH),
            height=self.px(ROW_HEIGHT),
            padding=ft.Padding.only(left=2, right=6),
            border=ft.Border.all(1, self.edge),
            alignment=ft.Alignment.CENTER_LEFT,
        )
