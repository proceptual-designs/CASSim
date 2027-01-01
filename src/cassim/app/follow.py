"""Keep a place in a scrolling column in view: the cursor, or the cell being typed in."""

from __future__ import annotations

import asyncio
import contextlib

import flet as ft

PLACED = 0.1  # seconds for the browser to lay out a column put on the page
LOOKS = (0.4, 1.0)  # seconds after which a column drawn again is looked at again


def offset_for(top: float, bottom: float, at: float, room: float) -> float | None:
    """How far to scroll a column that is scrolled to `at`, with `room` px showing, for the part
    from `top` to `bottom` to be seen: None when it is seen already, so that nothing jumps."""
    if top < at:
        return top
    return bottom - room if bottom > at + room else None


class Follow:
    """A column's place and room, as the browser reports them, and `show` to scroll it."""

    def __init__(self, column: ft.Column) -> None:
        self.column = column
        self.at = self.room = 0.0  # px; no room until the browser has said
        self.wanted: tuple[float, float] | None = None  # the part last asked for
        self._looking = 0  # the last `redrawn`
        self._placing = 0  # columns just put on the page, not laid out yet
        column.did_mount = self._placed
        column.on_scroll = self._scrolled
        column.on_size_change = self._sized

    def _scrolled(self, event: ft.OnScrollEvent) -> None:
        ft.context.disable_auto_update()  # kept for later: nothing shown changes
        self.at, self.room = event.pixels, event.viewport_dimension

    def _sized(self, event: ft.LayoutSizeChangeEvent) -> None:
        ft.context.disable_auto_update()  # kept for later: nothing shown changes
        self.room = event.height

    def _placed(self) -> None:
        """The column is on the page, or on it again after another view or a new layout: the
        browser starts it at its top, whatever it was scrolled to before."""
        self.at = 0.0
        self._placing += 1
        self.column.page.run_task(self._again)

    async def _again(self) -> None:
        await asyncio.sleep(PLACED)
        self._placing -= 1
        if self.wanted is not None:
            await self.show(*self.wanted)

    def redrawn(self) -> None:
        """What the column holds was made again at another size, as when a phone is turned. Until
        it is laid out the browser may scroll it back by itself, or do nothing with a scroll it is
        asked for and not say so (a Pixel 6, 2027-01-01): `at` is not to be believed, and the
        place is asked for again whatever it says."""
        with contextlib.suppress(RuntimeError):  # not on the page yet: `_placed` does it then
            self.column.page.run_task(self._look_again)

    async def _look_again(self) -> None:
        self._looking += 1
        looking = self._looking
        for wait in LOOKS:
            await asyncio.sleep(wait)
            if looking != self._looking:
                return  # drawn again since, and so looked at again after that
            if self.wanted is not None and self.room:
                await self._go(offset_for(*self.wanted, 0.0, self.room) or 0.0)

    async def show(self, top: float, bottom: float) -> None:
        self.wanted = (top, bottom)
        if self._placing:
            return  # `_again` does it
        target = offset_for(top, bottom, self.at, self.room) if self.room else None
        if target is not None:
            await self._go(target)

    async def _go(self, target: float) -> None:
        self.at = target
        with contextlib.suppress(RuntimeError, TimeoutError):  # drawn again meanwhile
            await self.column.scroll_to(offset=target, duration=0)
