"""Back on a phone or tablet, and the browser's Back (SDD-15 section 8.5).

FR-PROF-016, FR-PROF-018, FR-DOC-007, NFR-PORT-002.

Back closes the topmost thing first (a dialog, then a menu, then what the app has open), then
goes from an app to Home, and at Home (or a single-app site's app) asks for a second press.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_screen_dialogs import device as classpad_device
from tests.devices.nspire.test_splitter_drag import handheld_app
from tests.devices.scientific.test_scientific_ui import FakePage as ScientificPage
from tests.devices.scientific.test_scientific_ui import started as scientific_started

from cassim.app import back as back_module
from cassim.app.back import (
    EXIT_MESSAGE,
    BackButton,
    OpenMenus,
    close_top_dialog,
    guard_route,
    is_guard,
    without_guard,
)
from cassim.app.main import Application
from cassim.app.shell import Shell
from cassim.app.tutorials_panel import Frame

PRODUCT = "CASSim"


class Dialogs(SimpleNamespace):
    def update(self) -> None:
        pass


class WebPage(SimpleNamespace):
    """Enough of a Flet page in the browser: its route, history pushes, dialogs, tasks."""

    def __init__(self, route: str = "/", url: str = "http://site/") -> None:
        super().__init__(
            web=True, route=route, url=url, controls=[], views=[], on_route_change=None
        )
        self.pushed: list[str] = []
        self._dialogs = Dialogs(controls=[])
        self.tasks: list[Coroutine[Any, Any, None]] = []

    async def push_route(self, route: str) -> None:
        self.pushed.append(route)
        self.route = route

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, None]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_queued(self) -> None:
        while self.tasks:
            asyncio.run(self.tasks.pop(0))

    def show_dialog(self, dialog: ft.DialogControl) -> None:
        dialog.open = True
        self._dialogs.controls.append(dialog)

    def pop_dialog(self) -> ft.DialogControl | None:
        for dialog in reversed(self._dialogs.controls):
            if dialog.open:
                dialog.open = False
                return dialog
        return None

    def press_back(self) -> None:
        """The browser goes back from the guard to the entry below it."""
        below = without_guard(self.route)
        self.route = below
        asyncio.run(self.on_route_change(SimpleNamespace(route=below)))


class Recorder:
    def __init__(self) -> None:
        self.said: list[str] = []
        self.device_open = 0
        self.left = 0
        self.can_leave = True

    def close_device(self) -> bool:
        if self.device_open:
            self.device_open -= 1
            return True
        return False

    def leave(self) -> bool:
        if self.can_leave:
            self.left += 1
            return True
        return False


async def no_wait(_seconds: float) -> None:
    pass


def fire(handler: object) -> None:
    """A menu's event, as Flet sends it to the handler Back wrapped round the app's."""
    asyncio.run(cast("Callable[[object], Coroutine[Any, Any, None]]", handler)(None))


def started(page: WebPage, recorder: Recorder) -> BackButton:
    button = BackButton(
        cast("ft.Page", page),
        close_device=recorder.close_device,
        leave=recorder.leave,
        say=recorder.said.append,
        sleep=no_wait,
    )
    asyncio.run(button.start())
    return button


@pytest.fixture(autouse=True)
def _cassim_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(back_module.about, "installed_name", lambda: PRODUCT)


@pytest.fixture
def menus_update(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    """A menu's redraw, recorded: its key is what closes it in the browser."""
    keys: list[str | None] = []

    def update(self: ft.SubmenuButton) -> None:
        keys.append(cast("str | None", self.key))

    monkeypatch.setattr(ft.SubmenuButton, "update", update)
    return keys


# ---- the guard entry ----------------------------------------------------------------------------


def test_the_guard_is_the_same_address_with_back_in_its_query() -> None:
    assert guard_route("/") == "/?back=1"
    assert guard_route("/app/noether") == "/app/noether?back=1"
    assert guard_route("/?x=2") == "/?x=2&back=1"
    assert guard_route("/?back=1") == "/?back=1"  # never stacked
    assert is_guard("/?back=1")
    assert is_guard("/?x=2&back=1")
    assert not is_guard("/")
    assert not is_guard("/doc=back=1")
    assert without_guard("/?x=2&back=1") == "/?x=2"
    assert without_guard("http://site/?back=1") == "http://site/"


def test_start_pushes_one_guard_and_back_pushes_the_same_one_again() -> None:
    page = WebPage()
    recorder = Recorder()
    started(page, recorder)
    assert page.pushed == ["/?back=1"]
    asyncio.run(page.on_route_change(SimpleNamespace(route="/?back=1")))  # Flet's echo
    page.press_back()  # app to Home
    assert recorder.left == 1
    assert page.pushed == ["/?back=1", "/?back=1"]  # the same entry: history does not grow


def test_a_reload_at_the_guard_pushes_nothing_more() -> None:
    page = WebPage(route="/?back=1")
    started(page, Recorder())
    assert page.pushed == []
    page.press_back()
    assert page.pushed == ["/?back=1"]


def test_on_the_desktop_back_does_nothing() -> None:
    page = WebPage()
    page.web = False
    started(page, Recorder())
    assert page.pushed == []
    assert page.on_route_change is None


# ---- the layers ---------------------------------------------------------------------------------


def test_back_closes_a_dialog_first_then_a_menu_then_the_apps_own_then_goes_home(
    menus_update: list[str | None],
) -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 1  # e.g. a dialog drawn on the calculator's screen
    button = started(page, recorder)
    menu = ft.SubmenuButton(content=ft.Text("CASSim"))
    page.controls.append(menu)
    page.views.append(SimpleNamespace())  # not a control: skipped
    button.menus.watch(ft.MenuBar(controls=[menu]))
    fire(menu.on_open)
    dialog = ft.AlertDialog(title=ft.Text("Save as"))
    page.show_dialog(dialog)

    page.press_back()
    assert not dialog.open
    assert menus_update == []  # the menu is still open
    assert (recorder.device_open, recorder.left) == (1, 0)

    page.press_back()
    assert menus_update == ["cassim-back-1"]  # redrawn with a new key: closed
    assert (recorder.device_open, recorder.left) == (1, 0)

    page.press_back()
    assert (recorder.device_open, recorder.left) == (0, 0)

    page.press_back()
    assert recorder.left == 1
    assert recorder.said == []
    assert page.pushed.count("/?back=1") == 5  # the guard again after every press


def test_a_snack_bar_is_not_a_dialog_back_closes() -> None:
    page = WebPage()
    page.show_dialog(ft.SnackBar(ft.Text("Saved")))
    assert not close_top_dialog(page)
    dialog = ft.AlertDialog(title=ft.Text("Open"))
    page.show_dialog(dialog)
    page.show_dialog(ft.SnackBar(ft.Text("Saved")))
    assert close_top_dialog(page)
    assert not dialog.open


def test_back_closes_the_submenu_opened_last_and_keeps_the_apps_handlers(
    menus_update: list[str | None],
) -> None:
    calls: list[str] = []
    inner = ft.SubmenuButton(content=ft.Text("View"), on_open=lambda _: calls.append("inner"))
    outer = ft.SubmenuButton(
        content=ft.Text("CASSim"), controls=[inner], on_close=lambda: calls.append("closed")
    )
    menus = OpenMenus()
    menus.watch(ft.Row([ft.MenuBar(controls=[outer])]))
    menus.watch(outer)  # watched once only
    fire(outer.on_open)
    fire(inner.on_open)
    assert calls == ["inner"]
    assert asyncio.run(menus.close())
    assert menus.open == [outer]
    assert calls == ["inner"]
    assert asyncio.run(menus.close())
    assert calls == ["inner", "closed"]  # the app hears of it, as from Flet (Scientific's keys)
    assert not asyncio.run(menus.close())
    assert len(menus_update) == 2
    fire(outer.on_close)  # a close Flet sends itself
    assert calls == ["inner", "closed", "closed"]


def test_a_menu_no_longer_on_the_page_is_passed_over() -> None:
    menus = OpenMenus()
    gone = ft.SubmenuButton(content=ft.Text("Doc"))
    menus.watch(gone)
    fire(gone.on_open)
    assert not asyncio.run(menus.close())  # its redraw fails: it went with the app that drew it
    assert menus.open == []


# ---- at Home ----------------------------------------------------------------------------------


def test_at_home_the_first_back_asks_and_a_second_leaves() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.can_leave = False  # Home, or a single-app site's app
    started(page, recorder)
    page.press_back()
    assert recorder.said == [EXIT_MESSAGE.format(product=PRODUCT)]
    assert recorder.said == ["Press back again to close CASSim"]
    assert page.pushed == ["/?back=1"]  # no guard: a second Back now leaves the app
    page.run_queued()  # EXIT_SECONDS later
    assert page.pushed == ["/?back=1", "/?back=1"]  # the guard is back
    page.press_back()
    assert len(recorder.said) == 2
    page.run_queued()


# ---- with the app -----------------------------------------------------------------------------


class AppShell:
    """The shell's part Back uses, around a `WebPage`."""

    def __init__(self, page: WebPage) -> None:
        self.page = cast("ft.Page", page)
        self.route = "/"
        self.available_devices: tuple[str, ...] = ()
        self.home: Any = None
        self.device: object | None = None
        self.close_topmost: Callable[[], bool] = lambda: False
        self.said: list[str] = []
        self.back: BackButton | None = None

    def say(self, text: str) -> None:
        self.said.append(text)

    def select(self, device: object) -> None:
        self.device = device


class Mounted:
    def __init__(self, shell: AppShell, open_things: int) -> None:
        self.shell = shell
        self.open_things = open_things
        self.unmounted = 0

    async def start(self, **_options: object) -> None:
        self.shell.close_topmost = self.close_topmost

    def close_topmost(self) -> bool:
        if self.open_things:
            self.open_things -= 1
            return True
        return False

    def unmount(self) -> None:
        self.unmounted += 1


class HomeScreen:
    started = 0

    def __init__(self, shell: AppShell, choose: Any) -> None:
        self.shell, self.choose = shell, choose

    async def start(self) -> None:
        HomeScreen.started += 1


def application(
    monkeypatch: pytest.MonkeyPatch, bundle_name: str, open_things: int = 0
) -> tuple[Application, WebPage, AppShell, Mounted]:
    page = WebPage()
    shell = AppShell(page)
    mounted = Mounted(shell, open_things)
    device = SimpleNamespace(id="nspire", ui="cassim.devices.nspire.ui")
    monkeypatch.setattr("cassim.app.main.devices.load", lambda _item: device)
    monkeypatch.setattr(
        "cassim.app.main.import_module", lambda _name: SimpleNamespace(mount=lambda _s: mounted)
    )
    monkeypatch.setattr("cassim.app.main.Home", HomeScreen)
    app = Application(
        cast("ft.Page", page),
        shell=cast(Any, shell),
        bundle_name=bundle_name,
        available=("nspire",),
    )
    app.back.sleep = no_wait
    return app, page, shell, mounted


def test_back_from_an_app_goes_home_after_what_it_has_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-PROF-016: Back with nothing open is the CASSim menu's Home."""
    app, page, shell, mounted = application(monkeypatch, "all", open_things=1)
    asyncio.run(app.open_device("nspire"))
    asyncio.run(app.back.start())
    assert page.pushed == ["/?back=1"]
    HomeScreen.started = 0

    page.press_back()  # the app's own thing closes
    page.run_queued()
    assert (mounted.open_things, mounted.unmounted, HomeScreen.started) == (0, 0, 0)

    page.press_back()  # Home
    page.run_queued()
    assert (mounted.unmounted, HomeScreen.started) == (1, 1)
    assert app.active is None
    assert shell.close_topmost() is False  # the app's hook went with it

    page.press_back()  # at Home: the message, and no guard until it is over
    assert shell.said == ["Press back again to close CASSim"]
    assert page.pushed == ["/?back=1"] * 3
    page.run_queued()
    assert page.pushed == ["/?back=1"] * 4


def test_a_single_app_sites_app_is_its_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-PROF-018: no Home, so the app's first Back with nothing open asks to close."""
    app, page, shell, mounted = application(monkeypatch, "noether")
    asyncio.run(app.start())
    assert page.pushed == ["/?back=1"]
    page.press_back()
    assert shell.said == ["Press back again to close CASSim"]
    assert mounted.unmounted == 0
    page.run_queued()


def test_the_share_link_in_the_address_is_the_route_the_apps_read() -> None:
    """FR-DOC-007: the published site uses Flet's path strategy, so a share link's fragment is
    not the page's route; Back's guard is never part of what an app reads either."""
    page = SimpleNamespace(route="/", url="http://site/#/doc=abc", services=[])
    shell = Shell(cast("ft.Page", page))
    assert shell.route == "/doc=abc"
    page.route, page.url = "/?back=1", "http://site/?back=1"
    assert shell.route == "/"
    assert shell.link("doc=xyz") == "http://site/#/doc=xyz"


# ---- what the apps close ------------------------------------------------------------------------


def test_the_noether_closes_a_submenu_then_its_menu_then_nothing() -> None:
    app, page = handheld_app()
    state = app.state
    state.run_action("open_menu", "menu")
    state.run_action("right")  # into the first submenu
    assert state.menu is not None
    depth = len(state.menu.levels)
    assert app.shell.close_topmost()
    after = len(state.menu.levels) if state.menu is not None and state.menu.open else 0
    assert after < depth
    while state.menu is not None and state.menu.open:
        assert app.shell.close_topmost()
    assert not app.shell.close_topmost()
    for task in page.tasks:
        task.close()  # the autosave a refresh queues


def test_the_tutorials_box_over_a_device_tucks_away_and_beside_one_stays() -> None:
    over = Frame(on_resized=lambda: None)
    over.place(beside=False, width=360, height=600, cover=300)
    over.visible = True
    assert over.tuck()
    assert not over.revealed
    assert not over.tuck()
    beside = Frame(on_resized=lambda: None)
    beside.place(beside=True, width=400, height=600)
    beside.visible = True
    assert not beside.tuck()
    off = Frame(on_resized=lambda: None)
    assert not off.tuck()


def test_the_cauchy_closes_its_screen_dialog_then_its_keyboard() -> None:
    app = classpad_device()
    app.open_view_window()
    assert app.screen_form is not None
    assert app.shell.close_topmost()
    assert app.screen_form is None
    if not app.keyboard_panel.visible:
        app.toggle_keyboard()
    assert app.shell.close_topmost()
    assert not app.keyboard_panel.visible
    assert not app.shell.close_topmost()
    page: Any = app.page
    page.run_tasks()


def test_the_scientific_on_a_phone_closes_its_tutorials() -> None:
    app, _shell, page = scientific_started(ScientificPage(390, 844))
    assert not app.shell.close_topmost()  # hidden at first on a phone
    app.toggle_panel()
    assert app.shell.close_topmost()
    assert not app.panel_open
    page.drop_tasks()
