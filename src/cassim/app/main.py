"""Entry point: shell Home and lazy device mounting (FR-PROF-010 to FR-PROF-018)."""

from __future__ import annotations

import json
from importlib import import_module
from pathlib import Path
from typing import Protocol, runtime_checkable

import flet as ft

from cassim import bundle, devices
from cassim.app import flet_events  # noqa: F401  (mends the long-press move event, invoke replies)
from cassim.app.back import BackButton
from cassim.app.home import Home
from cassim.app.shell import Shell
from cassim.doc.share import PREFIX, unpack

ASSETS = Path(__file__).parent / "assets"
# The desktop window's icon, in `ASSETS` (drawn by `python -m tools.publish --dev-icons`). The
# browser tab takes `favicon.png` from the same folder, or from the built site.
WINDOW_ICON = "icons/cassim.ico"
APP_ROUTE_PARTS = 2
# Apps whose text fields take the phone's keyboard, so a long-press offers Cut, Copy and Paste
TEXT_TOOLBAR_DEVICES = frozenset({"pseudocode"})


@runtime_checkable
class MountedApp(Protocol):
    """The part of a device UI that the shell controls."""

    async def start(self, **options: object) -> None: ...

    def unmount(self) -> None: ...


def shared_device(route: str) -> str | None:
    """Read only the device id from a share link; its document is not replayed."""
    fragment = route.lstrip("/")
    if not fragment.startswith(PREFIX):
        return None
    try:
        text = unpack(fragment)
        data = json.loads(text) if text is not None else None
    except TypeError, ValueError:
        return None
    found = data.get("device") if isinstance(data, dict) else None
    return found if isinstance(found, str) else None


def startup_device(
    route: str,
    bundle_name: str,
    available: tuple[str, ...],
    requested: str | None = None,
) -> str | None:
    """Choose the device to open, or None for the Home screen."""
    if not available:
        msg = "the build contains no devices"
        raise RuntimeError(msg)
    direct = devices.ALIASES.get(requested, requested) if requested else direct_device(route)
    if direct in available:
        return direct
    shared = shared_device(route)
    if shared in available:
        return shared
    if route.lstrip("/").startswith("debug"):
        return available[0]
    return None if bundle_name == "all" else available[0]


def direct_device(route: str) -> str | None:
    """Read an app route such as `/app/pseudocode` or `/pseudocode`. An app's own name is the
    same as its id (`/app/noether` is `/app/nspire`; decision 0048)."""
    parts = [part for part in route.lstrip("/").split("/") if part]
    if not parts:
        return None
    found = parts[1] if len(parts) == APP_ROUTE_PARTS and parts[0] == "app" else parts[0]
    return devices.ALIASES.get(found, found)


class Application:
    """Own the page and lazily switch between Home and one bundled device."""

    def __init__(
        self,
        page: ft.Page,
        *,
        options: dict[str, object] | None = None,
        shell: Shell | None = None,
        bundle_name: str = bundle.NAME,
        available: tuple[str, ...] = bundle.DEVICES,
    ) -> None:
        self.page = page
        # Options the command line left unset arrive as None; they are not options at all.
        self.options = {key: value for key, value in (options or {}).items() if value is not None}
        self.shell = shell or Shell(page)
        self.bundle_name = bundle_name
        requested = self.options.get("app")
        if isinstance(requested, str):
            requested = self.options["app"] = devices.ALIASES.get(requested, requested)
        if requested in getattr(bundle, "PREVIEW", ()) and requested not in available:
            available = (*available, str(requested))  # a device being built, opened by name
        self.available = available
        self.shell.available_devices = available
        self.shell.home = self.request_home if bundle_name == "all" else None
        self.shell.open_device_callback = lambda device_id: self.page.run_task(
            self.open_device, device_id
        )
        self.active: MountedApp | None = None
        self.home: Home | None = None
        # Back on a phone, and the browser's (SDD-15 section 8.5): looked up when pressed, as the
        # app or Home sets `close_topmost` when it starts. The page's bridge moves the history
        # and says when there has been a tap, so Back can keep a stack of guard entries.
        bridge = getattr(self.shell, "bridge", None)
        self.back = BackButton(
            page,
            close_device=self._close_topmost,
            leave=self.back_to_home,
            say=self._say,
            go=None if bridge is None else bridge.history_go,
        )
        if bridge is not None:
            bridge.on_activated = lambda: self.page.run_task(self.back.activated)
        self.shell.back = self.back

    async def start(self) -> None:
        url = getattr(self.page, "url", "") or ""
        route = url.partition("#")[2] if "#" in url else self.shell.route
        requested = self.options.get("app")
        selected = startup_device(
            route,
            self.bundle_name,
            self.available,
            requested if isinstance(requested, str) else None,
        )
        if selected is None and self.options.get("app") is None and self.options:
            selected = self.available[0]
        if selected is None:
            await self.show_home()
        else:
            await self.open_device(selected)
        await self.back.start()  # after the route has been read: the guard changes it

    async def open_device(self, device_id: str) -> None:
        if device_id not in self.available:
            return
        if self.active is not None:
            self.active.unmount()
            self.active = None
        self.home = None
        self.page.on_resize = None  # Home's: a resize while the device starts must not redraw it
        self.page.controls.clear()
        self._forget_back()
        device = devices.load(device_id)
        self.shell.select(device)
        ui = import_module(device.ui)
        mounted = ui.mount(self.shell)
        if not isinstance(mounted, MountedApp):
            msg = f"{device.ui}.mount() does not expose start() and unmount()"
            raise TypeError(msg)
        self.active = mounted
        await self.shell.text_toolbar(device_id in TEXT_TOOLBAR_DEVICES)
        # `app` chose the device; the device's own start() takes only its view options.
        await mounted.start(**{key: v for key, v in self.options.items() if key != "app"})
        self.back.menus.watch(self.page)

    async def show_home(self) -> None:
        if self.active is not None:
            self.active.unmount()
            self.active = None
        self.shell.device = None
        self._forget_back()
        await self.shell.text_toolbar(True)
        self.home = Home(self.shell, lambda item: self.page.run_task(self.open_device, item))
        await self.home.start()
        self.back.menus.watch(self.page)

    def _forget_back(self) -> None:
        """What Back could close belonged to the app or Home that is going."""
        self.shell.close_topmost = lambda: False
        # A reload for an update asks about the open app's unsaved work only: Home has none,
        # and an app that has gone (the Cauchy's unmount left its own) is not asked about
        self.shell.has_unsaved = lambda: False
        self.shell.export_work = None
        self.back.menus.clear()

    def request_home(self) -> None:
        if self.bundle_name == "all" and self.active is not None:
            self.page.run_task(self.show_home)

    def _close_topmost(self) -> bool:
        return self.shell.close_topmost()  # the app's, set when it starts

    def _say(self, text: str) -> None:
        self.shell.say(text)

    def back_to_home(self) -> bool:
        """Back with nothing open in an app: Home, as the CASSim menu's Home does (the app saves
        its work as it goes). False at Home, and in a single-app site, whose app is its Home."""
        if self.bundle_name != "all" or self.active is None:
            return False
        self.request_home()
        return True


async def main(page: ft.Page, **options: object) -> None:
    """Open Home, or the device a link or option names, on `page`."""
    await Application(page, options=options).start()


def run(*, web: bool = False, **options: object) -> None:
    """Start the app in its own window, or in the default browser with `web` (`cassim --web`).
    `view` and `settings` come from `--view`, `--course` and `--set`."""

    async def start(page: ft.Page) -> None:
        if not web:
            page.window.icon = WINDOW_ICON
        await main(page, **options)

    ft.run(
        start,
        view=ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP,
        route_url_strategy=ft.RouteUrlStrategy.HASH,
        assets_dir=str(ASSETS),
    )


if __name__ == "__main__":
    run()
