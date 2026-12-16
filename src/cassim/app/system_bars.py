"""Keep the layout still while a phone shows its system bars for a moment (SDD-15 section 8.5).

The installed app runs fullscreen on a phone (the manifest's `display_override`), with the status
and navigation bars hidden. A swipe from the edge (Back, or a pull from the top or bottom) shows
them, and the page gets shorter; Chrome hides them again about 3 seconds later
(`RESTORE_IMMERSIVE_MODE_DELAY_MILLIS`, 3000 ms, in Chromium's WebappActivity) and the page is
its full height again. Laid out again at each change, the keypad shrank and grew back with every
Back (seen on a Pixel 6, 2026-12-16). So, in that mode only, a resize that only makes the page
a little shorter (by no more than the bars, `BARS_MAX`) waits `HOLD_SECONDS`: if the page is its
old size again by then, nothing is laid out at all; if not (the bars stayed), it is laid out
then. A resize of any other kind (a turn, a window dragged, the on-screen keyboard, which is far
taller than the bars) is laid out at once, as before.

The page's report (`cassim.app.fit.reported`) changes with the bars too: the safe area is not
the same with them showing. While a resize is held, an app's layout for its report waits as
well (`SteadyResize.waits`), and the report is looked at again when the hold ends. Laid out at
once, it was laid out at the page's height with the bars, and the report that came as they went
again could arrive before the resize did: the app stayed laid out for the shorter page, with an
empty band at the bottom, until the next resize (the Noether and the Scientific app on a Pixel
6, 2026-12-17).
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import flet as ft

HOLD_SECONDS = 3.5  # a little longer than Chrome's 3 s before it hides the bars again
BARS_MAX = 120.0  # the status and navigation bars together, in CSS pixels, at most


def _size(event: object, page: object) -> tuple[float, float]:
    width = getattr(event, "width", None)
    height = getattr(event, "height", None)
    if width is None or height is None:
        width, height = getattr(page, "width", None), getattr(page, "height", None)
    return float(width or 0), float(height or 0)


def bars_only(before: tuple[float, float], now: tuple[float, float]) -> bool:
    """Whether the change from `before` to `now` is what the system bars appearing makes: the
    same width, and a little shorter."""
    return now[0] == before[0] and 0 < before[1] - now[1] <= BARS_MAX


def fullscreen_display(shell: object) -> bool:
    """Whether the page is the installed app shown fullscreen by its manifest (not a tab made
    fullscreen: Back leaves that for good). Read defensively: tests give simple shells."""
    return bool(getattr(getattr(shell, "offers", None), "fullscreen_display", False))


class SteadyResize:
    """A page's `on_resize` handler that holds back the relayout for the system bars, as the
    module docstring says. `handler` is the app's own (it may take the event or nothing, and may
    be a coroutine); `transient` says whether the bars can come and go (the installed app,
    fullscreen)."""

    def __init__(
        self,
        page: ft.Page,
        handler: Callable[..., Any],
        transient: Callable[[], bool],
    ) -> None:
        self.page = page
        self.handler = handler
        self.transient = transient
        self.laid_out = _size(None, page)  # the size the app last laid itself out for
        self.holding = False
        self._turn = 0  # a newer resize makes a held one stale
        self._again: Callable[[], object] | None = None  # a report's layout waiting (`waits`)
        self.bars_shown: Callable[[], object] = lambda: None  # a hold has begun
        self.sleep: Callable[[float], Awaitable[object]] = asyncio.sleep  # tests replace it

    async def handle(self, event: object = None) -> None:
        """The handler itself: a coroutine function, so that Flet awaits it (Flet only awaits
        what `inspect.iscoroutinefunction` says is one, which an object's `__call__` is not)."""
        size = _size(event, self.page)
        self._turn += 1
        if self.holding and size == self.laid_out:
            self.holding = False  # the bars went away again: nothing to lay out
            await self._settle()
            return
        if self.transient() and bars_only(self.laid_out, size):
            if not self.holding:
                self.bars_shown()  # Back: the menus their resize closed (`cassim.app.back`)
            self.holding = True
            self.page.run_task(self._later, self._turn, event)
            return
        self.holding = False
        await self._apply(size, event)
        await self._settle()

    def waits(self, again: Callable[[], object]) -> bool:
        """For an app's layout for the page's report: whether it waits, because a resize is
        held (the bars are showing, and their report with them). `again` is called when the
        hold ends, to look at the report then, at the size laid out then."""
        if not self.holding:
            return False
        self._again = again
        return True

    def stop(self) -> None:
        """The app is closing (its `unmount`): a held resize and a report waiting are dropped,
        so that nothing of the closed app runs when the hold's time is up."""
        self._turn += 1
        self._again = None
        self.holding = False

    def _hooked(self) -> bool:
        """Whether this is still the page's resize handler (an app's `unmount` clears it)."""
        return getattr(self.page, "on_resize", self.handle) == self.handle

    async def _settle(self) -> None:
        again, self._again = self._again, None
        if again is not None:
            result = again()
            if inspect.isawaitable(result):
                await result

    async def _later(self, turn: int, event: object) -> None:
        await self.sleep(HOLD_SECONDS)
        if turn != self._turn or not self.holding:
            return
        if not self._hooked():
            self.stop()  # the app has gone (an app with `steady_resize` has no `stop` to call)
            return
        self.holding = False
        await self._apply(_size(event, self.page), event)
        await self._settle()

    async def _apply(self, size: tuple[float, float], event: object) -> None:
        self.laid_out = size
        try:
            takes = len(inspect.signature(self.handler).parameters) > 0
        except TypeError, ValueError:
            takes = True
        start = time.perf_counter()
        result = self.handler(event) if takes else self.handler()
        if inspect.isawaitable(result):
            await result
        # The relayout's cost in Python (building and sending), read by the scale-or-rebuild
        # measurements (SDD-15 section 8.6)
        print(f"CASSIM: LAYOUT {(time.perf_counter() - start) * 1000:.0f}", flush=True)


def steady(page: ft.Page, handler: Callable[..., Any], shell: object) -> SteadyResize:
    """`handler` for `page.on_resize` (its `handle`), holding back the relayout for the system
    bars; for an app that also lays itself out for the page's report (`SteadyResize.waits`)."""
    resize = SteadyResize(page, handler, lambda: fullscreen_display(shell))
    resize.bars_shown = lambda: _tell_back(shell)
    return resize


def _tell_back(shell: object) -> None:
    back = getattr(shell, "back", None)  # the page's Back (`cassim.app.back.BackButton`)
    if back is not None:
        back.bars_shown()


def steady_resize(
    page: ft.Page, handler: Callable[..., Any], shell: object
) -> Callable[[object], Awaitable[None]]:
    """`handler` for `page.on_resize`, holding back the relayout for the system bars."""
    return steady(page, handler, shell).handle
