"""Code and its trace, as every app lays them out: side by side when there is room, with a divider
that a drag moves, and the trace under the code when there is not (FR-TRC-013, FR-PROG-003)."""

from __future__ import annotations

import contextlib

import flet as ft

from cassim.app.sizes import POINTER_TARGET

STACK_WIDTH = 624  # room narrower than this stacks the two parts in one column
DIVIDER_WIDTH = POINTER_TARGET  # a hit area a finger can use (SDD-15 section 8.3)
SHARE = 0.42  # the first part's share of the width, side by side
STACKED = (2, 3)  # the two parts' shares of the height, stacked


class TwoParts:
    """`control` holds the two parts, arranged for `width`; `fit` is told when that changes."""

    def __init__(self, first: ft.Container, second: ft.Container, width: float) -> None:
        self.first, self.second, self.width = first, second, width
        self.share = SHARE
        self.stacked = width < STACK_WIDTH
        self.control = ft.Container(self._arrange(), expand=True)

    def _columns_width(self) -> float:
        return max(1.0, self.width - DIVIDER_WIDTH)

    def _arrange(self) -> ft.Control:
        if self.stacked:
            self.first.width = None
            self.first.expand, self.second.expand = STACKED
            return ft.Column(
                [self.first, ft.Divider(height=8), self.second], spacing=0, expand=True
            )
        self.first.width, self.first.expand = self.share * self._columns_width(), None
        divider = ft.GestureDetector(
            ft.Container(
                ft.Icon(ft.Icons.DRAG_INDICATOR, size=14),
                width=DIVIDER_WIDTH,
                expand=True,
                alignment=ft.Alignment.CENTER,
                tooltip="Resize columns",
            ),
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            on_horizontal_drag_update=self.resize_columns,
            drag_interval=25,
        )
        return ft.Row(
            [self.first, divider, self.second],
            spacing=0,
            expand=True,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def fit(self, width: float) -> None:
        """The room is `width` now: rearranged if that crosses the line, and the columns keep
        their shares. The owner updates the page."""
        self.width = width
        stacked = width < STACK_WIDTH
        if stacked != self.stacked:
            self.stacked = stacked
            self.control.content = self._arrange()
        elif not stacked:
            self.first.width = self.share * self._columns_width()

    def resize_columns(self, event: ft.DragUpdateEvent) -> None:
        """Drag the divider: the first part's share of the width, kept between 20% and 80%."""
        if event.global_delta is None or self.stacked:
            return
        width = self._columns_width()
        self.share = min(0.8, max(0.2, self.share + event.global_delta.x / width))
        self.first.width = self.share * width
        with contextlib.suppress(RuntimeError):  # not on a page
            self.first.update()
