"""A split page on the screen (FR-DOC-009): the screen's own view draws the pane in use, and one
more view draws each of the others, its body alone. A tap on one of those uses it, as the
device's click does; lines divide the panes and a border marks the one in use."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import flet as ft

from cassim.device.keys import Action
from cassim.devices.nspire.ui import page_layout
from cassim.devices.nspire.ui.layout import COMPUTER_COLUMN_PADDING
from cassim.devices.nspire.ui.state import Mode
from cassim.doc import layouts
from cassim.doc.document import EMPTY, Page

if TYPE_CHECKING:
    from cassim.devices.nspire.ui.views import CalculatorView


class SplitView:
    """The panes of the page showing, round a screen's own `body`."""

    def __init__(self, view: CalculatorView, another: Callable[[], CalculatorView]) -> None:
        self.view = view
        self.another = another  # a view for a pane not in use
        self.boxes: list[layouts.Box] = []  # where the panes are; none on a page that is not split
        self.others: dict[int, tuple[Page, CalculatorView]] = {}

    @property
    def box(self) -> layouts.Box | None:
        """Where the pane in use is."""
        return self.boxes[self.view.state.document.whole.focus] if self.boxes else None

    def place(self) -> None:
        """The body on the whole screen, or in the pane in use."""
        view = self.view
        whole = view.state.document.whole
        self.boxes = []
        if whole.panes and not view.state.sorting and not view.in_pane:
            width, height = view.body_size()
            if view.state.mode is Mode.COMPUTER:
                width -= 2 * COMPUTER_COLUMN_PADDING
            self.boxes = layouts.boxes(whole.layout, width, height, whole.split)
        body = view.body
        body.left, body.top, body.width, body.height = self.box or (None, None, None, None)

    def controls(self) -> list[ft.Control]:
        """The body, and on a split page everything beside and over it."""
        view = self.view
        focused = self.box
        if focused is None:
            self.others.clear()
            return [view.body]
        document, layout = view.state.document, view.state.layout
        swapping = layout.mode is not None and layout.mode.kind == page_layout.SWAP
        kept, self.others = self.others, {}
        controls: list[ft.Control] = [view.body]
        for place in layout.others(document):
            box, page = self.boxes[place], document.whole.panes[place]
            other = next((v for p, v in kept.values() if p is page), None) or self.another()
            self.others[place] = page, other
            other.in_pane, other.touch_screen = True, view.touch_screen
            other.body_size = _fixed(box[2:])
            with layout.looking_at(document, place):
                other.refresh()
            body = other.body
            body.left, body.top, body.width, body.height = box
            use = f"{'swap_with' if swapping else 'focus'}:{place}"
            controls += [body, self._cover(box, page_layout.ACTION, use)]
        if document.current.type is EMPTY:
            controls.append(self._cover(focused, "open_menu", page_layout.FILL))
        return [*controls, *self._lines(), self._border(focused), *self._arranging()]

    def click(self, x: float, y: float) -> tuple[float, float] | None:
        """A click of the keypad's pointer at a place in the whole body's frame, as one in the
        pane in use for its application to take; None when it did something here instead."""
        view, layout = self.view, self.view.state.layout
        place = self._at(x, y)
        if layout.mode is not None and layout.mode.kind != page_layout.SELECT:
            if layout.mode.kind == page_layout.SWAP and place is not None:
                view.on_action(page_layout.ACTION, f"swap_with:{place}")
            else:
                view.on_action("enter", "")
        elif place is not None and place != view.state.document.whole.focus:
            view.on_action(page_layout.ACTION, f"focus:{place}")
        elif view.state.document.current.type is EMPTY:
            view.on_action("open_menu", page_layout.FILL)
        elif place is not None:
            return x - self.boxes[place][0], y - self.boxes[place][1]
        return None

    def inside(self, x: float, y: float) -> tuple[float, float] | None:
        """A place in the whole body's frame as one in the pane in use, if it is there."""
        place = self._at(x, y)
        if place is None or place != self.view.state.document.whole.focus:
            return None
        return x - self.boxes[place][0], y - self.boxes[place][1]

    def _at(self, x: float, y: float) -> int | None:
        for place, (left, top, width, height) in enumerate(self.boxes):
            if left <= x < left + width and top <= y < top + height:
                return place
        return None

    # ---- what is drawn over the panes -------------------------------------------------------

    def _cover(self, box: layouts.Box, action: Action, arg: str) -> ft.Control:
        """Over a pane whose taps are not its application's."""
        left, top, width, height = box

        def tapped(_: object) -> None:
            self.view.on_action(action, arg)

        return ft.GestureDetector(
            ft.Container(bgcolor=ft.Colors.TRANSPARENT),
            left=left,
            top=top,
            width=width,
            height=height,
            on_tap=tapped,
            on_secondary_tap=tapped,
        )

    def _whole(self) -> tuple[float, float]:
        return (
            max(left + width for left, _, width, _ in self.boxes),
            max(top + height for _, top, _, height in self.boxes),
        )

    def _lines(self) -> list[ft.Control]:
        view = self.view
        whole, theme = view.state.document.whole, view.theme
        thick = view.state.px(1)
        colour = theme.sheet_grid if view.state.layout.mode is None else theme.screen_accent
        return [
            ft.Container(
                left=left,
                top=top,
                width=width or thick,
                height=height or thick,
                bgcolor=colour,
                ignore_interactions=True,
            )
            for left, top, width, height in layouts.dividers(
                whole.layout, *self._whole(), whole.split
            )
        ]

    def _border(self, box: layouts.Box) -> ft.Control:
        left, top, width, height = box
        view, mode = self.view, self.view.state.layout.mode
        thick = mode is not None and mode.kind == page_layout.SELECT
        return ft.Container(
            left=left,
            top=top,
            width=width,
            height=height,
            border=ft.Border.all(view.state.px(4 if thick else 1.5), view.theme.screen_accent),
            ignore_interactions=True,
        )

    def _arranging(self) -> list[ft.Control]:
        """What Custom split and Swap applications show: what to press, and for a swap the mark
        on the application to swap with. In Custom split a drag anywhere moves the dividers, and
        a tap ends it."""
        mode, theme, px = self.view.state.layout.mode, self.view.theme, self.view.state.px
        if mode is None:
            return []
        width, height = self._whole()
        hint = ft.Container(
            ft.Text(
                page_layout.HINTS[mode.kind],
                size=px(9),
                color=theme.accent_text,
                text_align=ft.TextAlign.CENTER,
            ),
            left=0,
            width=width,
            bottom=0,
            bgcolor=theme.accent,
            padding=px(2),
            alignment=ft.Alignment.CENTER,
            ignore_interactions=True,
        )
        if mode.kind == page_layout.SPLIT:
            return [self._grip(width, height), hint]
        if mode.kind == page_layout.SELECT:
            return [hint]
        left, top, pane_width, pane_height = self.boxes[mode.target]
        size = px(28)
        mark = ft.Container(
            ft.Icon(ft.Icons.SWAP_HORIZ, size=size * 0.8, color=theme.accent_text),
            left=left + (pane_width - size) / 2,
            top=top + (pane_height - size) / 2,
            width=size,
            height=size,
            alignment=ft.Alignment.CENTER,
            bgcolor=theme.accent,
            border_radius=size / 2,
            ignore_interactions=True,
        )
        return [mark, hint]

    def _grip(self, width: float, height: float) -> ft.Control:
        def dragged(event: ft.DragUpdateEvent) -> None:
            if event.local_delta is not None:
                across, down = event.local_delta.x / width, event.local_delta.y / height
                self.view.on_action(page_layout.ACTION, f"drag:{across:.5f}:{down:.5f}")

        return ft.GestureDetector(
            ft.Container(bgcolor=ft.Colors.TRANSPARENT),
            left=0,
            top=0,
            width=width,
            height=height,
            drag_interval=30,
            on_pan_update=dragged,
            on_tap=lambda _: self.view.on_action("enter", ""),
        )


def _fixed(size: tuple[float, float]) -> Callable[[], tuple[float, float]]:
    return lambda: size
