"""The Back button and gesture of a phone or tablet, and the browser's Back (SDD-15 section 8.5).

Back closes the topmost thing, one per press: a dialog, then an open menu or submenu, then
what the app itself has open (a dialog on the device's screen, a device menu, a panel over the
device, its on-screen keyboard: `Shell.close_topmost`). With nothing open, Back from an app goes
to Home, as the CASSim menu's Home does. At Home, or in a single-app site's one app, the first
Back only says "Press back again to close CASSim"; a second within `EXIT_SECONDS` leaves.

How it works in the browser: the app keeps a stack of `DEPTH` history entries above its own
entry, the same address with `?back=1`, `?back=2`... (the guards). Flet's web client adds a
history entry for `page.push_route` and reports the browser's Back as a route change, so a Back
lands on the guard below and the app hears of it as a route with a lower number: one layer a
press. Nothing is pushed then: the next press uses the next guard down. The stack is topped up
again when the page next has a tap or a key (the page tells the app through `Bridge`), and,
with no guard left, at once.

Why a stack: Chrome skips, on Back, the history entries a page added without a tap or a key
since its last Back (its history manipulation intervention; measured on a Pixel 6, 2026-12-15),
and a later tap counts them again. Guards pushed again after each Back would be skipped, so a
second Back with no tap between closed CASSim; guards pushed after a tap are not.

At Home's first Back the app goes back past the guards left (`go`, `history.go` on the page),
so that the second Back finds none and the browser goes back (or the installed app closes).
Without the page's bridge (the development server) there is one guard, pushed again after each
Back, as before the stack.

A Back swipe in the installed fullscreen app shows the system bars as the swipe starts, so the
page gets shorter before the Back itself comes; Flutter closes every open menu when the page
changes size (`RawMenuAnchor`: "Close the menus if the view changes size"), so the Back found
no menu open and closed the next thing as well (the Cauchy's soft keyboard, or the Scientific
app went Home; a Pixel 6, 2026-12-17). So a Back that comes while the bars show, when the bars'
resize closed a menu (`BackButton.bars_shown`, from `cassim.app.system_bars`), is taken as
having closed that menu (`RESIZE_CLOSE_SECONDS` after them, `RESIZE_LAG_SECONDS` before
Flet's report of them; a menu closed by a choice earlier than that does not count).
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import time
import weakref
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

import flet as ft

from cassim.app import about
from cassim.app.apart import send_parts_with

if TYPE_CHECKING:
    from collections.abc import Iterator

GUARD = "back"  # the query key of the guard entries: `back=1`, `back=2`...
DEPTH = 4  # guards kept above the app's own entry when the page can go back past them
EXIT_SECONDS = 3.0  # how long a second Back at Home closes the app
EXIT_MESSAGE = "Press back again to close {product}"
SETTLE_SECONDS = 0.3  # after a tap, before the guards are pushed again (`BackButton.activated`)
# A menu closed this close in time to the system bars showing was closed by their resize, and a
# Back within `BARS_SECONDS` of them is the swipe that showed them (`BackButton.bars_shown`)
RESIZE_CLOSE_SECONDS = 1.0
# A menu closed before the bars' report came is theirs only this soon before it: Flutter closes
# the menus in the frame the page changes size, and Flet's report of that resize can come a
# moment later. A close earlier than that was a choice or a tap, and a swipe followed it.
RESIZE_LAG_SECONDS = 0.3
BARS_SECONDS = 3.5  # Chrome hides the bars again after 3 s (`cassim.app.system_bars`)


def _guard_part(part: str) -> int:
    key, equals, value = part.partition("=")
    return int(value) if key == GUARD and equals and value.isdigit() else 0


def guard_index(route: str) -> int:
    """Which guard `route` is (`back=2` is 2), or 0 for the app's own entry."""
    return max((_guard_part(part) for part in route.partition("?")[2].split("&")), default=0)


def is_guard(route: str) -> bool:
    """Whether `route` is a guard entry (its query has `back=<n>`)."""
    return guard_index(route) > 0


def without_guard(route: str) -> str:
    """`route` with the guard's `back=<n>` taken out of its query."""
    path, _, query = route.partition("?")
    kept = [part for part in query.split("&") if part and not _guard_part(part)]
    return f"{path}?{'&'.join(kept)}" if kept else path


def guard_route(route: str, index: int = 1) -> str:
    """Guard number `index` above `route`."""
    base = without_guard(route) or "/"
    return f"{base}{'&' if '?' in base else '?'}{GUARD}={index}"


def close_top_dialog(page: object) -> bool:
    """Close the topmost open page dialog (an AlertDialog, a bottom sheet...), as a tap outside
    it would; a snack bar is a message, not a dialog, and stays. True if one closed. Flet's
    dialog stack is read defensively, as the apps' key handlers read it."""
    stack = getattr(page, "_dialogs", None)
    for dialog in reversed(list(getattr(stack, "controls", []) or [])):
        if not getattr(dialog, "open", False) or isinstance(dialog, ft.SnackBar):
            continue
        dialog.open = False  # as `page.pop_dialog`, which would take a snack bar above it
        with contextlib.suppress(RuntimeError, AssertionError):
            dialog.update()
        return True
    return False


async def _call(handler: Callable[..., Any] | None, event: object) -> None:
    """Call a Flet event handler as Flet would: with the event, or with nothing when it takes no
    argument, and awaited when it is a coroutine."""
    if handler is None:
        return
    try:
        takes = len(inspect.signature(handler).parameters) > 0
    except TypeError, ValueError:
        takes = True
    result = handler(event) if takes else handler()
    if inspect.isawaitable(result):
        await result


class OpenMenus:
    """Which Flet menus (`SubmenuButton`) are open, so that Back can close the last one opened.

    Flet cannot close a menu from Python, but a menu drawn again with a new `key`, and then the
    menu bar or menu it hangs from drawn again with a new key too, is closed, and the one it
    hangs from stays open (checked on a Pixel 6, 2026-12-15: a new key on the menu alone, or on
    its bar alone, left it on the screen until something else was drawn). `watch` wraps each
    menu's `on_open` and `on_close` (keeping the app's own handlers); a menu already watched is
    left alone, so it can be called on the whole page again whenever the app has drawn new
    menus."""

    def __init__(self) -> None:
        self.open: list[ft.SubmenuButton] = []
        self.all_closed: Callable[[], None] = lambda: None  # the last open menu has closed
        self._closes = 0
        self._watched: dict[int, weakref.ref[ft.SubmenuButton]] = {}  # unhashable controls
        self._holders: dict[int, weakref.ref[ft.Control]] = {}  # the bar or menu each is in
        self.clock: Callable[[], float] = time.monotonic  # tests replace it
        self.dropped_at: float | None = None  # when Flet last closed a menu of its own accord
        self._closing = False  # Back is closing one (`close`)

    def watch(self, root: object) -> None:
        wrapped: list[ft.Control] = []
        for menu, holder in _submenus(root):
            if holder is not None:
                self._holders[id(menu)] = weakref.ref(holder)
            known = self._watched.get(id(menu))
            if known is not None and known() is menu:
                continue
            self._watched[id(menu)] = weakref.ref(menu)
            self._wrap(menu)
            wrapped.append(menu)
        send_parts_with(wrapped)  # the browser reports a menu opened only once it is asked to

    def _wrap(self, menu: ft.SubmenuButton) -> None:
        opened_before, closed_before = menu.on_open, menu.on_close

        async def opened(event: object) -> None:
            self._forget(menu)  # by identity: two menus alike are equal dataclasses
            self.open.append(menu)
            await _call(opened_before, event)

        async def closed(event: object) -> None:
            if not self._closing and any(item is menu for item in self.open):
                self.dropped_at = self.clock()  # a tap elsewhere, a choice, or a resize
            self._forget(menu)
            await _call(closed_before, event)
            if not self.open:
                self.all_closed()

        menu.on_open, menu.on_close = opened, closed

    async def close(self) -> bool:
        """Close the menu opened last (a submenu before the menu it is in), and tell the app's
        `on_close` as Flet would have. True if one closed."""
        while self.open:
            menu = self.open.pop()
            self._closes += 1
            menu.key = f"cassim-back-{self._closes}"
            try:
                menu.update()
            except RuntimeError, AssertionError:
                continue  # no longer on the page: it closed with whatever held it
            known = self._holders.get(id(menu))
            holder = known() if known is not None else getattr(menu, "parent", None)
            if isinstance(holder, ft.MenuBar | ft.SubmenuButton):
                holder.key = f"cassim-back-{self._closes}-from"
                with contextlib.suppress(RuntimeError, AssertionError):
                    holder.update()
            self._closing = True
            try:
                await _call(menu.on_close, None)  # the redrawn menu sends no close of its own
            finally:
                self._closing = False
            return True
        return False

    def _forget(self, menu: ft.SubmenuButton) -> None:
        self.open = [item for item in self.open if item is not menu]

    def clear(self) -> None:
        self.open.clear()


def _submenus(root: object) -> Iterator[tuple[ft.SubmenuButton, ft.Control | None]]:
    """Every `SubmenuButton` in the control tree under `root` (a page or a control), with the
    menu bar or menu it is in (None for one on its own)."""
    seen: set[int] = set()
    stack: list[tuple[object, object]] = [(root, None)]
    while stack:
        item, above = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, ft.SubmenuButton):
            yield item, above if isinstance(above, ft.MenuBar | ft.SubmenuButton) else None
        stack.extend((child, item) for child in _children(item))


def _children(item: object) -> list[object]:
    """The controls a Flet control holds, in any of its fields (`controls`, `content`...)."""
    if isinstance(item, ft.Page):
        return [*item.views, *(getattr(item, "overlay", None) or [])]
    if not isinstance(item, ft.BaseControl):
        return []
    found: list[object] = []
    for name in getattr(item, "__dataclass_fields__", {}):
        if name.startswith("_") or name in ("parent", "page"):
            continue
        value = getattr(item, name, None)
        if isinstance(value, ft.BaseControl):
            found.append(value)
        elif isinstance(value, list):
            found.extend(v for v in value if isinstance(v, ft.BaseControl))
    return found


class BackButton:
    """The layered Back of the module docstring, for one page.

    `close_device` closes what the app (or Home) has open; `leave` goes from an app to Home and
    is False at Home or in a single-app site; `say` shows the message, which names the app as
    it is installed (`CASSim`, or a single-app site's name); `go` moves the browser's history
    by a number of entries (the page's `history.go`), None where the page cannot. The route
    events come only in the browser (`page.web`); on the desktop Back is never pressed and
    `start` does nothing."""

    def __init__(
        self,
        page: ft.Page,
        *,
        close_device: Callable[[], bool],
        leave: Callable[[], bool],
        say: Callable[[str], None],
        go: Callable[[int], None] | None = None,
    ) -> None:
        self.page = page
        self.close_device = close_device
        self.leave = leave
        self.say = say
        self.go = go
        self.sleep: Callable[[float], Awaitable[object]] = asyncio.sleep  # tests replace it
        self.menus = OpenMenus()
        self.menus.all_closed = self._menus_closed
        self.base = "/"
        self.index = 0  # where the history is: 0 the app's own entry, n the guard `back=n`
        self.started = False
        self._pushed: list[int] = []  # guards pushed whose route change has not come back yet
        self._going: int | None = None  # the entry `go` was sent to, until the browser is there
        self._backs = 0  # Backs so far: a top-up stops at one
        self._waiting = False  # a top-up waits for the open menus to close
        self._bars_at: float | None = None  # when the system bars last showed (`bars_shown`)

    @property
    def depth(self) -> int:
        """How many guards to keep: one where the history cannot be taken back past them."""
        return DEPTH if self.go is not None else 1

    async def start(self) -> None:
        """Push the guards above the address the app opened at (once, in the browser)."""
        if self.started or not getattr(self.page, "web", False):
            return
        self.started = True
        route = str(getattr(self.page, "route", "/") or "/")
        self.base = without_guard(route) or "/"
        self.index = guard_index(route)  # a reload at a guard: the entries below are still there
        self.page.on_route_change = self.on_route_change
        await self.top_up()

    async def top_up(self) -> None:
        """Push guards until there are `depth` above the app's entry (truncating any ahead).
        Called when the page has had a tap or a key since the last Back, so that Chrome keeps
        them; a Back while they go stops it, as a push after a Back without a tap is skipped."""
        if not self.started or self._going is not None:
            return
        backs = self._backs
        while self.index < self.depth and backs == self._backs:
            self.index += 1
            self._pushed.append(self.index)
            await self.page.push_route(guard_route(self.base, self.index))

    async def activated(self) -> None:
        """The page had a tap or a key since the last Back: the guards used can be pushed
        again. A hidden tab hears of another tab's taps (the channel is shared) and waits.

        A push closes an open Flet menu (on a Pixel 6 the menu a tap had just opened closed
        again), so the top-up waits `SETTLE_SECONDS` for the tap's own events, and while a
        menu is open it waits for the menus to close (a tap or a choice: still no Back)."""
        if not getattr(self.page, "app_visible", True):
            return
        backs = self._backs
        await self.sleep(SETTLE_SECONDS)
        if backs != self._backs:
            return  # a Back came first: Chrome would skip what is pushed now
        if self.menus.open:
            self._waiting = True
            return
        await self.top_up()

    def _menus_closed(self) -> None:
        if self._waiting:
            self._waiting = False
            self.page.run_task(self.top_up)

    def bars_shown(self) -> None:
        """The installed fullscreen app's system bars have just shown (a swipe from the edge):
        their resize closes any open menu, and the Back the swipe brings is that menu's."""
        self._bars_at = self.menus.clock()

    def _closed_by_bars(self) -> bool:
        """Whether this Back is the swipe whose bars' resize closed a menu just now: it is taken
        as having closed that menu, and once only."""
        bars, dropped = self._bars_at, self.menus.dropped_at
        if bars is None or dropped is None:
            return False
        now = self.menus.clock()
        if now - bars > BARS_SECONDS or not (
            -RESIZE_LAG_SECONDS <= dropped - bars <= RESIZE_CLOSE_SECONDS
        ):
            return False
        self._bars_at = self.menus.dropped_at = None
        return True

    async def on_route_change(self, event: object) -> None:
        route = str(getattr(event, "route", "") or "")
        number = guard_index(route)
        if number in self._pushed:  # Flet's report of a guard pushed here
            self._pushed = [n for n in self._pushed if n > number]
            return
        self._pushed.clear()
        if self._going is not None:
            arrived = number == self._going
            self._going = None
            if arrived:  # where Home's first Back sent the history
                self.index = number
                return
        if number >= self.index:  # Forward, or a guard pushed before this page was loaded
            self.index = number
            return
        self.index = number  # a Back (one press, though Chrome may have skipped entries)
        self._backs += 1
        self._waiting = False  # the menus Back closes do not top up
        if self._closed_by_bars() or await self.press():
            if number == 0:  # no guard left below: push them now (Chrome may skip them)
                await self.top_up()
            return
        if number > 0 and self.go is not None:  # leave the guards, so the next Back leaves
            self._going = 0
            self.go(-number)
        self.page.run_task(self._arm_later)

    async def press(self) -> bool:
        """One Back. True when it closed something or went Home (the app stays), False at Home
        on the first press, when it only shows the message."""
        self.menus.watch(self.page)  # menus drawn since the last press
        if self._dialog() or await self.menus.close():
            return True
        if self.close_device() or self.leave():
            return True
        self.say(EXIT_MESSAGE.format(product=about.installed_name()))
        return False

    def _dialog(self) -> bool:
        return close_top_dialog(self.page)

    async def _arm_later(self) -> None:
        """After Home's first Back: the guards again once the second press's time is over,
        unless a tap has put them back already."""
        await self.sleep(EXIT_SECONDS)
        self._going = None
        if self.index == 0:
            await self.top_up()
