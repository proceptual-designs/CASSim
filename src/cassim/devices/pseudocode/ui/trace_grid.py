"""The trace table grid: resizable columns, shared by the trace pane and the call dialogs."""

from __future__ import annotations

import contextlib
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import accumulate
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
CARET_WIDTH = 4  # text that can be selected keeps room for a caret
MIN_FITTED_WIDTH = 48
MAX_FITTED_WIDTH = 300
# Flet sends every cell it is given, so a long table builds only the part near the view, with
# blank space for the rest: the scroll bar covers the whole run (Simon, 2026-12-24; before,
# rows more than 200 and passes more than 40 back were hidden). A shorter table is all built.
WHOLE_ROWS = 200
WHOLE_PASSES = 40
ROWS_AROUND = 2400.0  # pixels built past each edge of the view, for a scroll to move into
PASSES_AROUND = 1500.0
ROOM_GUESS = 300.0  # the view's size until the page has laid it out

# (key, title, default width): `__line__` is the fixed Line column, `__output__` Calcs / Output.
Column = tuple[str, str, float]


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError):
        control.update()


def fit_width(title: str, values: list[str]) -> float:
    """A column just wide enough for its title and its longest cell, so short values do not
    leave space and longer ones do not wrap (up to MAX_FITTED_WIDTH)."""
    longest = max((len(value) for value in values), default=0)
    wanted = (
        max(longest * CHAR_WIDTH + CARET_WIDTH, len(title) * CHAR_WIDTH + GRIP_WIDTH) + CELL_PADDING
    )
    return min(MAX_FITTED_WIDTH, max(MIN_FITTED_WIDTH, round(wanted)))


@dataclass
class Reach:
    """Which items of a long line of them (a table's rows, or its passes) to build: those in
    view and `around` pixels each side. `edges` holds where each starts, then the end."""

    whole: int  # up to this many items are all built
    around: float
    edges: list[float] = field(default_factory=lambda: [0.0])
    offset: float = 0.0  # where the page is scrolled to
    room: float = ROOM_GUESS
    aim: int | None = None  # the item kept in view, until the user scrolls away
    first: int = 0
    last: int = 0  # one past the last item built

    def lay_out(self, sizes: list[float]) -> None:
        self.edges = [0.0, *accumulate(sizes)]
        self.offset = min(self.offset, max(0.0, self.edges[-1] - self.room))

    def choose(self) -> None:
        count = len(self.edges) - 1
        self.first, self.last = 0, count
        if count > self.whole:
            self.first = max(0, bisect_right(self.edges, self.offset - self.around) - 1)
            end = bisect_left(self.edges, self.offset + self.room + self.around)
            self.last = min(count, end)

    @property
    def before(self) -> float:
        """The blank space standing for the items before those built."""
        return self.edges[self.first]

    @property
    def after(self) -> float:
        return self.edges[-1] - self.edges[self.last]

    def running_out(self) -> bool:
        """Whether the view has come near the end of what is built."""
        near = self.around / 3
        return (self.first > 0 and self.before > self.offset - near) or (
            self.after > 0 and self.edges[self.last] < self.offset + self.room + near
        )

    def show(self, item: int) -> bool:
        """Keep `item` in view; whether the page has to scroll for it."""
        self.aim = item
        if not 0 <= item < len(self.edges) - 1:
            return False
        start, end = self.edges[item], self.edges[item + 1]
        offset = self.offset
        if end > offset + self.room:
            offset = end - self.room
        offset = max(0.0, min(offset, start))
        moved = abs(offset - self.offset) >= 1
        self.offset = offset
        return moved

    def scrolled(self, event: ft.OnScrollEvent) -> bool:
        """Take in a scroll of the page; whether more must be built. A cell's own text can
        scroll and reports it here too: its length is not this line's, so it is left out."""
        length = event.max_scroll_extent + event.viewport_dimension
        if abs(length - self.edges[-1]) > 2:  # noqa: PLR2004 (rounding)
            return False
        if abs(event.pixels - self.offset) >= 1:
            self.aim = None
        self.offset, self.room = max(0.0, event.pixels), event.viewport_dimension
        return self.running_out()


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
        self._table: tuple[list[list[str]], dict[int, int]] = ([], {})
        self.frozen_shown = False  # which layout was built last: they share the columns
        self.rows = Reach(WHOLE_ROWS, ROWS_AROUND)
        self.passes = Reach(WHOLE_PASSES, PASSES_AROUND)
        self.body = ft.Column(
            [],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
            on_scroll=self.rows_scrolled,
            scroll_interval=50,
        )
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
        # `build_frozen`'s parts, kept between draws so a Step leaves the table where it is
        # scrolled to: the kept first column, the passes beside it, and the cells drawn.
        self.frozen = ft.Column([], spacing=0, tight=True)
        self.lines = ft.Column([], spacing=0, tight=True)
        self.sideways = ft.Row(
            [self.lines],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
            on_scroll=self.passes_scrolled,
            scroll_interval=50,
            on_size_change=self.passes_room_changed,
            size_change_interval=100,
        )
        self.frozen_view = ft.Column(
            [
                ft.Row(
                    [self.frozen, self.sideways],
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                )
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
        )
        self._frozen_look: tuple[object, ...] = ()
        self._titles: list[Column] = []
        self._cells: dict[tuple[int, int, str], ft.Container] = {}

    def px(self, size: float) -> float:
        return size * self.scale

    def build(
        self,
        columns: list[Column],
        rows: list[list[str]],
        calls: dict[int, int] | None = None,
    ) -> ft.Control:
        """The table, a row for each of `rows`. When it has more rows than the last draw or
        fewer (a Step, Last, Back), the last one is brought into view."""
        self.frozen_shown = False
        for key, _, default in columns:
            if key not in self.resized:
                self.widths[key] = self.px(default)
        self.active_columns = [key for key, _, _ in columns]
        self.fill_output()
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
        moved = len(rows) != len(self._table[0])
        self._table = (rows, calls or {})
        self.rows.lay_out([self.px(ROW_HEIGHT)] * len(rows))
        scroll = moved and self.rows.show(len(rows) - 1)
        self._draw_rows()
        self.header_row.controls = list(self._headers)
        width = sum(self.widths[key] for key, _, _ in columns)
        if self.container is None:
            self.container = ft.Container(
                ft.Column([self.header_row, self.body], spacing=0, expand=True), expand=True
            )
            self.grid.controls = [self.container]
        self.container.width = width
        if scroll:
            self._scroll(self.body, self.rows)
        return self.grid

    def _draw_rows(self) -> None:
        """Build the rows near the view, keeping those already built."""
        rows, calls = self._table
        self.rows.choose()
        self.resize_controls = {
            key: [header] for key, header in zip(self.active_columns, self._headers, strict=True)
        }
        kept: dict[tuple[object, ...], ft.Row] = {}
        drawn: list[ft.Control] = []
        for number in range(self.rows.first, self.rows.last):
            row, call = rows[number], calls.get(number)
            row_key = (number, tuple(row), call)
            control = self._rows.get(row_key)
            if control is None:
                control = ft.Row(
                    [
                        self._call_cell(key, value, call)
                        if key == "__output__" and call is not None
                        else self._cell(key, value, f"Step {number + 1}")
                        for key, value in zip(self.active_columns, row, strict=True)
                    ],
                    spacing=0,
                    tight=True,
                    height=self.px(ROW_HEIGHT),
                )
            kept[row_key] = control
            for key, cell in zip(self.active_columns, control.controls, strict=True):
                assert isinstance(cell, ft.Container)
                self.resize_controls[key].append(cell)
            drawn.append(control)
        self._rows = kept
        if self.rows.before:
            drawn.insert(0, ft.Container(height=self.rows.before))
        if self.rows.after:
            drawn.append(ft.Container(height=self.rows.after))
        self.body.controls = drawn

    def build_frozen(
        self, columns: list[Column], rows: list[list[str]], reached: int = 0
    ) -> ft.Control:
        """The table with its first column kept in place while the rest scrolls sideways (the
        horizontal trace's Code column, as the vertical trace keeps its header row: Simon,
        2026-12-21). Both parts scroll up and down together; the header row scrolls with them.
        `reached` is the pass the cursor is in (0 is Init): it is brought into view when the
        cells have changed (a Step, Last, Back)."""
        self.frozen_shown = True
        for key, _, default in columns:
            if key not in self.resized:
                self.widths[key] = self.px(default)
        self.active_columns = [key for key, _, _ in columns]
        look = (
            tuple(columns),
            tuple(self.widths[key] for key in self.active_columns),
            self.scale,
            self.edge,
            len(rows),
        )
        if look != self._frozen_look:
            self._frozen_look = look
            self._cells = {}
            self.lines.controls = [
                ft.Row([], spacing=0, tight=True, height=self.px(ROW_HEIGHT))
                for _ in range(len(rows) + 1)
            ]
        self._titles = columns
        moved = rows != self._table[0]
        self._table = (rows, {})
        self.passes.lay_out([self.widths[key] for key in self.active_columns[1:]])
        scroll = moved and self.passes.show(reached)
        self._draw_passes()
        if scroll:
            self._scroll(self.sideways, self.passes)
        return self.frozen_view

    def _draw_passes(self) -> None:
        """Build the passes near the view, keeping the cells already built."""
        rows, _ = self._table
        self.passes.choose()
        self.resize_controls = {key: [] for key in self.active_columns}
        kept: dict[tuple[int, int, str], ft.Container] = {}

        def cell(line: int, column: int) -> ft.Container:
            key, title, _ = self._titles[column]
            text = title if line == 0 else rows[line - 1][column]
            control = self._cells.get((line, column, text))
            if control is None:
                control = self._header(key, title) if line == 0 else self._cell(key, text)
            kept[line, column, text] = control
            self.resize_controls[key].append(control)
            return control

        self.frozen.controls = [cell(line, 0) for line in range(len(rows) + 1)]
        for line, row in enumerate(self.lines.controls):
            assert isinstance(row, ft.Row)
            drawn: list[ft.Control] = [
                cell(line, column + 1) for column in range(self.passes.first, self.passes.last)
            ]
            if self.passes.before:
                drawn.insert(0, ft.Container(width=self.passes.before))
            if self.passes.after:
                drawn.append(ft.Container(width=self.passes.after))
            row.controls = drawn
        self._cells = kept

    # ---- scrolling ----------------------------------------------------------------------------

    def rows_scrolled(self, event: ft.OnScrollEvent) -> None:
        if self.rows.scrolled(event) and not self.frozen_shown:
            self._draw_rows()
            _safe_update(self.body)

    def passes_scrolled(self, event: ft.OnScrollEvent) -> None:
        if self.passes.scrolled(event) and self.frozen_shown:
            self._draw_passes()
            _safe_update(self.lines)

    def passes_room_changed(self, event: ft.LayoutSizeChangeEvent) -> None:
        self.passes.room = event.width
        if not self.frozen_shown:  # the layout changed before this came: for the next build
            return
        self._settle(self.passes)
        self._draw_passes()
        _safe_update(self.lines)
        self._scroll(self.sideways, self.passes)

    @staticmethod
    def _settle(reach: Reach) -> None:
        """The view's size changed: the item it was showing stays in view."""
        reach.offset = min(reach.offset, max(0.0, reach.edges[-1] - reach.room))
        if reach.aim is not None:
            reach.show(reach.aim)

    @staticmethod
    def _scroll(control: ft.ScrollableControl, reach: Reach) -> None:
        """Scroll the page to where the table is built. (A table put back on the page, after
        its pane was folded or the layout changed, starts again at the top: its size comes
        in, and `room_changed` calls this.)"""

        async def move() -> None:
            with contextlib.suppress(RuntimeError, TimeoutError):  # taken off the page
                await control.scroll_to(offset=reach.offset, duration=0)

        with contextlib.suppress(RuntimeError):  # not on a page
            cast("ft.Control", control).page.run_task(move)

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
        self.rows.room = max(self.px(ROW_HEIGHT), event.height - self.px(ROW_HEIGHT))
        if self.frozen_shown:  # the layout changed before this came: for the next build
            self.room = event.width
            return
        self._settle(self.rows)
        self._draw_rows()
        _safe_update(self.body)
        self._scroll(self.body, self.rows)
        self.fill_room(event)

    def fill_room(self, event: ft.LayoutSizeChangeEvent) -> None:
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
        if key.startswith("pass:"):  # the passes after it moved
            self.passes.lay_out([self.widths[column] for column in self.active_columns[1:]])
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
