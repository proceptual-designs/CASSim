"""The Back button and gesture of a phone or tablet, and the browser's Back (SDD-15 section 8.5).

Back closes the topmost thing, one per press: a dialog, then an open menu or submenu, then
what the app itself has open (a dialog on the device's screen, a device menu, a panel over the
device, its on-screen keyboard: `Shell.close_topmost`). With nothing open, Back from an app goes
to Home, as the CASSim menu's Home does. At Home, or in a single-app site's one app, the first
Back only says "Press back again to close CASSim"; a second within `EXIT_SECONDS` leaves.

How it works in the browser: the app keeps one history entry ahead of where it is, the same
address with `?back=1` (the guard). Flet's web client adds a history entry for
`page.push_route` and reports the browser's Back as a route change, so Back lands on the entry
below the guard and the app hears of it as a route without `?back=1`. It then does one layer
and pushes the guard again; only at Home's first Back does it wait `EXIT_SECONDS` before
pushing it, so that a second Back finds no guard and the browser goes back (or the installed
app closes). The guard is the same entry each time, so the history never grows.

Chrome skips, on Back, the history entries a page added without a tap or a key since the entry
before (its history manipulation intervention), and a later tap counts them again. So two
presses of Back with no tap between them may close the app; a tap between them never does.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import weakref
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

import flet as ft

from cassim.app import about

if TYPE_CHECKING:
    from collections.abc import Iterator

GUARD = "back=1"  # the query that marks the guard entry
EXIT_SECONDS = 3.0  # how long a second Back at Home closes the app
EXIT_MESSAGE = "Press back again to close {product}"


def is_guard(route: str) -> bool:
    """Whether `route` is the guard entry (its query has `back=1`)."""
    return GUARD in route.partition("?")[2].split("&")


def without_guard(route: str) -> str:
    """`route` with the guard's `back=1` taken out of its query."""
    path, _, query = route.partition("?")
    kept = [part for part in query.split("&") if part and part != GUARD]
    return f"{path}?{'&'.join(kept)}" if kept else path


def guard_route(route: str) -> str:
    """The guard entry above `route`."""
    base = without_guard(route) or "/"
    return f"{base}{'&' if '?' in base else '?'}{GUARD}"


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

    Flet cannot close a menu from Python, but a menu whose control gets a new `key` is drawn
    again, closed (checked in Edge, 2026-12-15). `watch` wraps each menu's `on_open` and
    `on_close` (keeping the app's own handlers); a menu already watched is left alone, so it can
    be called on the whole page again whenever the app has drawn new menus."""

    def __init__(self) -> None:
        self.open: list[ft.SubmenuButton] = []
        self._closes = 0
        self._watched: dict[int, weakref.ref[ft.SubmenuButton]] = {}  # unhashable controls

    def watch(self, root: object) -> None:
        for menu in _submenus(root):
            known = self._watched.get(id(menu))
            if known is not None and known() is menu:
                continue
            self._watched[id(menu)] = weakref.ref(menu)
            self._wrap(menu)

    def _wrap(self, menu: ft.SubmenuButton) -> None:
        opened_before, closed_before = menu.on_open, menu.on_close

        async def opened(event: object) -> None:
            self._forget(menu)  # by identity: two menus alike are equal dataclasses
            self.open.append(menu)
            await _call(opened_before, event)

        async def closed(event: object) -> None:
            self._forget(menu)
            await _call(closed_before, event)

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
            await _call(menu.on_close, None)  # the redrawn menu sends no close of its own
            return True
        return False

    def _forget(self, menu: ft.SubmenuButton) -> None:
        self.open = [item for item in self.open if item is not menu]

    def clear(self) -> None:
        self.open.clear()


def _submenus(root: object) -> Iterator[ft.SubmenuButton]:
    """Every `SubmenuButton` in the control tree under `root` (a page or a control)."""
    seen: set[int] = set()
    stack: list[object] = [root]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, ft.SubmenuButton):
            yield item
        stack.extend(_children(item))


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
    it is installed (`CASSim`, or a single-app site's name). The route events come
    only in the browser (`page.web`); on the desktop Back is never pressed and `start` does
    nothing."""

    def __init__(
        self,
        page: ft.Page,
        *,
        close_device: Callable[[], bool],
        leave: Callable[[], bool],
        say: Callable[[str], None],
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self.page = page
        self.close_device = close_device
        self.leave = leave
        self.say = say
        self.sleep = sleep
        self.menus = OpenMenus()
        self.base = "/"
        self.armed = False  # the guard is the current history entry
        self.started = False

    @property
    def guard(self) -> str:
        return guard_route(self.base)

    async def start(self) -> None:
        """Push the guard above the address the app opened at (once, in the browser)."""
        if self.started or not getattr(self.page, "web", False):
            return
        self.started = True
        route = str(getattr(self.page, "route", "/") or "/")
        self.base = without_guard(route) or "/"
        self.page.on_route_change = self.on_route_change
        if is_guard(route):  # a reload of the guard: the entry below it is still there
            self.armed = True
            return
        await self.arm()

    async def arm(self) -> None:
        if self.armed:
            return
        self.armed = True
        await self.page.push_route(self.guard)

    async def on_route_change(self, event: object) -> None:
        route = str(getattr(event, "route", "") or "")
        if is_guard(route):
            self.armed = True  # the guard we pushed (or Forward onto it)
            return
        if not self.armed:
            return  # not a Back from the guard (Home's second press goes past the app)
        self.armed = False
        if await self.press():
            await self.arm()
        else:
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
        """After Home's first Back: the guard again once the second press's time is over."""
        await self.sleep(EXIT_SECONDS)
        await self.arm()
