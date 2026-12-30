"""Back on a phone or tablet, and the browser's Back (SDD-15 section 8.5).

FR-PROF-016, FR-PROF-018, FR-DOC-007, NFR-PORT-002.

Back closes the topmost thing first (a dialog, then a menu, then what the app has open), then
goes from an app to Home, and at Home (or a single-app site's app) asks for a second press.
The history here behaves as Chrome's did on a Pixel 6 (2026-12-15): an entry a page adds after a
Back with no tap or key since makes the page's entries skipped by the next Back, and a tap
counts them again.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.classpad.test_classpad_main import started as classpad_started
from tests.devices.classpad.test_classpad_screen_dialogs import device as classpad_device
from tests.devices.classpad.test_classpad_spreadsheet import opened as sheet_opened
from tests.devices.classpad.test_classpad_spreadsheet import type_cell
from tests.devices.classpad.test_classpad_statgraph import stat_app
from tests.devices.classpad.test_classpad_statistics import run as run_classpad
from tests.devices.nspire.test_splitter_drag import handheld_app
from tests.devices.scientific.test_scientific_ui import FakePage as ScientificPage
from tests.devices.scientific.test_scientific_ui import started as scientific_started

from cassim.app import back as back_module
from cassim.app.back import (
    DEPTH,
    EXIT_MESSAGE,
    BackButton,
    OpenMenus,
    close_top_dialog,
    guard_index,
    guard_route,
    is_guard,
    without_guard,
)
from cassim.app.main import Application
from cassim.app.shell import BrowserOffers, Shell
from cassim.app.tutorials_panel import Frame
from cassim.devices.classpad import sequence_editor as sequence_model
from cassim.devices.classpad import sheet_graph as charts
from cassim.devices.classpad.ui.app import SEQ_APP
from cassim.devices.classpad.ui.sequence_view import FORMULA
from cassim.devices.nspire.pages.calculator import calculator_on
from cassim.devices.nspire.pages.graph_tools import Tool

PRODUCT = "CASSim"


class Dialogs(SimpleNamespace):
    def update(self) -> None:
        pass


class WebPage(SimpleNamespace):
    """Enough of a Flet page in the browser: its route and history, dialogs, tasks.

    The history is Chrome's: `push_route` adds an entry (Flet reports the new route before the
    push returns), `press_back` goes to the entry below that is not skipped, `go` is the page's
    `history.go`. `tap` is a tap on the page, which the page's bridge reports after a Back."""

    def __init__(self, route: str = "/", url: str = "http://site/") -> None:
        super().__init__(
            web=True, route=route, url=url, controls=[], views=[], on_route_change=None
        )
        self.pushed: list[str] = []
        self._dialogs = Dialogs(controls=[])
        self.tasks: list[Coroutine[Any, Any, None]] = []
        self.entries = [route]
        self.skipped = [False]
        self.at = 0
        self.tapped = True  # a tap or a key since the last Back
        self.report_tap = True  # the page's bridge tells the app of the next tap
        self.left = False  # the browser went back past the app (or closed it)
        self.on_tap: Callable[[], object] | None = None

    async def push_route(self, route: str) -> None:
        self.pushed.append(route)
        if not self.tapped:
            self.skipped = [True] * len(self.skipped)
        del self.entries[self.at + 1 :], self.skipped[self.at + 1 :]
        self.entries.append(route)
        self.skipped.append(False)
        self.at += 1
        self.route = route
        if self.on_route_change is not None:
            await self.on_route_change(SimpleNamespace(route=route))

    async def _arrive(self, at: int) -> None:
        self.at, self.tapped, self.report_tap = at, False, True
        self.route = self.entries[at]
        await self.on_route_change(SimpleNamespace(route=self.route))

    def press_back(self) -> None:
        """The phone's Back: the entry below that Chrome does not skip, else out of the app."""
        below = self.at - 1
        while below >= 0 and self.skipped[below]:
            below -= 1
        if below < 0:
            self.left = True
            return
        asyncio.run(self._arrive(below))

    def go(self, delta: int) -> None:
        """`history.go` on the page, which skips nothing; the route comes after it returns."""
        self.run_task(self._go, delta)

    async def _go(self, delta: int) -> None:
        await self._arrive(self.at + delta)

    def tap(self) -> None:
        self.skipped = [False] * len(self.skipped)
        self.tapped = True
        if self.report_tap and self.on_tap is not None:
            self.report_tap = False
            reported = self.on_tap()
            if asyncio.iscoroutine(reported):
                asyncio.run(reported)

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, None]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_queued(self) -> None:
        """Every task, Home's timer too (its time is over)."""
        while self.tasks:
            asyncio.run(self.tasks.pop(0))

    def run_go(self) -> None:
        """Only the `history.go` the app asked for, not Home's timer."""
        for task in [t for t in self.tasks if getattr(t, "__name__", "") == "_go"]:
            self.tasks.remove(task)
            asyncio.run(task)

    def drop_tasks(self) -> None:
        for task in self.tasks:
            task.close()
        self.tasks.clear()

    def show_dialog(self, dialog: ft.DialogControl) -> None:
        dialog.open = True
        self._dialogs.controls.append(dialog)

    def pop_dialog(self) -> ft.DialogControl | None:
        for dialog in reversed(self._dialogs.controls):
            if dialog.open:
                dialog.open = False
                return dialog
        return None

    @property
    def guard(self) -> int:
        return guard_index(self.route)


class Recorder:
    """The app's side of Back: things open in it, and whether it can go Home (it is at Home
    once it has gone, or `can_leave` is False from the start)."""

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
            self.can_leave = False  # now at Home
            return True
        return False


async def no_wait(_seconds: float) -> None:
    pass


def fire(handler: object) -> None:
    """A menu's event, as Flet sends it to the handler Back wrapped round the app's."""
    asyncio.run(cast("Callable[[object], Coroutine[Any, Any, None]]", handler)(None))


def started(page: WebPage, recorder: Recorder, *, bridge: bool = True) -> BackButton:
    """Back on `page`, with the page's bridge (`go`, taps reported) unless `bridge` is False."""
    button = BackButton(
        cast("ft.Page", page),
        close_device=recorder.close_device,
        leave=recorder.leave,
        say=recorder.said.append,
        go=page.go if bridge else None,
    )
    button.sleep = no_wait
    if bridge:
        page.on_tap = button.activated
    asyncio.run(button.start())
    return button


@pytest.fixture(autouse=True)
def _cassim_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(back_module.about, "installed_name", lambda: PRODUCT)


@pytest.fixture
def menus_update(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str | None]]:
    """A menu's or menu bar's redraw, recorded: a new key on a menu, then on what it hangs
    from, closes it in the browser."""
    keys: list[tuple[str, str | None]] = []

    def update(self: ft.Control) -> None:
        keys.append((type(self).__name__, cast("str | None", self.key)))

    monkeypatch.setattr(ft.SubmenuButton, "update", update)
    monkeypatch.setattr(ft.MenuBar, "update", update)
    return keys


# ---- the guard entries --------------------------------------------------------------------------


def test_the_guards_are_the_same_address_with_back_and_their_number() -> None:
    assert guard_route("/") == "/?back=1"
    assert guard_route("/", 3) == "/?back=3"
    assert guard_route("/app/noether", 2) == "/app/noether?back=2"
    assert guard_route("/?x=2") == "/?x=2&back=1"
    assert guard_route("/?back=1", 2) == "/?back=2"  # never stacked in one address
    assert [guard_index(r) for r in ("/", "/?back=1", "/?x=2&back=4", "/?back=x")] == [0, 1, 4, 0]
    assert is_guard("/?back=1")
    assert is_guard("/?x=2&back=3")
    assert not is_guard("/")
    assert not is_guard("/doc=back=1")
    assert without_guard("/?x=2&back=3") == "/?x=2"
    assert without_guard("http://site/?back=4") == "http://site/"
    assert without_guard("/?back=x") == "/?back=x"


def test_start_pushes_a_stack_of_guards_when_the_page_can_go_back_past_them() -> None:
    page = WebPage()
    started(page, Recorder())
    assert page.pushed == [f"/?back={n}" for n in range(1, DEPTH + 1)]
    assert page.guard == DEPTH
    assert DEPTH >= 3  # Simon, 2026-12-15: three or four


def test_without_the_pages_bridge_there_is_one_guard_pushed_again_after_each_back() -> None:
    """The development server has no bridge: one guard, as before the stack. In Chrome the
    second Back with no tap between then leaves, which is what the stack is for."""
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 2
    started(page, recorder, bridge=False)
    assert page.pushed == ["/?back=1"]
    page.press_back()
    assert recorder.device_open == 1
    assert page.pushed == ["/?back=1"] * 2  # the same address: the history does not grow
    page.press_back()
    assert page.left  # Chrome skipped the guard pushed with no tap since the Back
    assert recorder.device_open == 1


def test_a_reload_at_a_guard_pushes_only_the_ones_above_it() -> None:
    page = WebPage(route="/?back=3")
    started(page, Recorder())
    assert page.pushed == [f"/?back={n}" for n in range(4, DEPTH + 1)]
    assert page.guard == DEPTH


def test_on_the_desktop_back_does_nothing() -> None:
    page = WebPage()
    page.web = False
    started(page, Recorder())
    assert page.pushed == []
    assert page.on_route_change is None


# ---- a run of Backs -----------------------------------------------------------------------------


def test_a_run_of_backs_with_no_tap_between_does_one_layer_each_then_leaves() -> None:
    """Simon's Pixel 6: with a submenu open in Noether, Back closed it, then the menu, then went
    Home, then asked, then left; before the stack the second Back closed the app."""
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 2  # a submenu and its menu, say
    started(page, recorder)
    pushes = len(page.pushed)

    page.press_back()
    assert (recorder.device_open, page.guard) == (1, DEPTH - 1)
    page.press_back()
    assert (recorder.device_open, page.guard) == (0, DEPTH - 2)
    page.press_back()
    assert recorder.left == 1  # Home
    assert recorder.said == []
    page.press_back()
    assert recorder.said == [EXIT_MESSAGE.format(product=PRODUCT)]
    assert len(page.pushed) == pushes  # nothing pushed since the start: Chrome skips nothing
    assert not page.left
    page.run_go()  # back past the guards left
    assert page.route == "/"
    page.press_back()
    assert page.left
    page.drop_tasks()


def test_a_tap_puts_the_used_guards_back() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 9
    started(page, recorder)
    page.press_back()
    page.press_back()
    assert page.guard == DEPTH - 2
    page.tap()  # the bridge reports the first tap after a Back
    assert page.guard == DEPTH
    page.tap()  # and only the first
    assert len(page.pushed) == DEPTH + 2
    for _ in range(DEPTH):
        page.press_back()
    assert recorder.device_open == 9 - 2 - DEPTH
    assert not page.left


def test_with_every_guard_used_they_are_pushed_again_and_count_after_a_tap() -> None:
    """More layers than guards and no tap: the guards are pushed again at once, which Chrome
    skips (the next Back leaves) unless there is a tap first."""
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = DEPTH + 2
    started(page, recorder)
    for _ in range(DEPTH):
        page.press_back()
    assert page.guard == DEPTH  # pushed again
    assert recorder.device_open == 2
    page.tap()
    page.press_back()
    assert recorder.device_open == 1
    assert not page.left


class BackDuringPush(WebPage):
    """A Back comes while each push is on its way."""

    button: BackButton | None = None

    async def push_route(self, route: str) -> None:
        self.pushed.append(route)
        if self.button is not None:
            self.button._backs += 1


def test_a_back_while_the_guards_go_up_stops_them() -> None:
    page = BackDuringPush()
    button = started(page, Recorder())
    page.pushed.clear()
    page.button = button
    button.index = 1
    backs = button._backs
    asyncio.run(button.top_up())
    assert page.pushed == ["/?back=2"]  # one, then it stopped
    assert button._backs == backs + 1


def test_a_route_flet_reports_late_is_still_known_as_a_guard_pushed_here() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 3
    button = started(page, recorder)
    button._pushed = [3, 4]  # reports still to come
    asyncio.run(button.on_route_change(SimpleNamespace(route="/?back=4")))
    assert (recorder.device_open, button._pushed) == (3, [])
    page.press_back()
    assert recorder.device_open == 2


def test_a_tap_that_opens_a_menu_waits_for_it_to_close_before_the_guards_go_up(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """A push closes an open Flet menu (Pixel 6): the guards wait until the menus close."""
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 5
    button = started(page, recorder)
    menu = ft.SubmenuButton(content=ft.Text("CASSim"))
    button.menus.watch(ft.MenuBar(controls=[menu]))
    page.press_back()
    fire(menu.on_open)  # the tap opened a menu
    page.tap()
    assert page.guard == DEPTH - 1
    fire(menu.on_close)  # closed by a tap outside it, or a choice in it: no Back
    page.run_queued()
    assert page.guard == DEPTH
    assert menus_update == []


def test_a_menu_back_closes_does_not_put_the_guards_back(
    menus_update: list[tuple[str, str | None]],
) -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 5
    button = started(page, recorder)
    menu = ft.SubmenuButton(content=ft.Text("CASSim"))
    bar = ft.MenuBar(controls=[menu])
    button.menus.watch(bar)
    page.press_back()
    fire(menu.on_open)
    page.tap()
    page.press_back()  # closes the menu
    assert len(menus_update) == 2
    page.run_queued()
    assert page.guard == DEPTH - 2  # Chrome would skip a push now
    assert recorder.device_open == 4


def test_a_back_soon_after_a_tap_stops_the_guards_going_up() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 5
    button = started(page, recorder)
    page.press_back()

    async def back_meanwhile(_seconds: float) -> None:
        button._backs += 1

    button.sleep = back_meanwhile
    page.tap()
    assert page.guard == DEPTH - 1


def test_a_hidden_tab_waits_for_its_own_tap() -> None:
    """The page's channel reaches every tab of the site: another tab's tap is not this one's."""
    page = WebPage()
    page.app_visible = False
    recorder = Recorder()
    recorder.device_open = 5
    button = started(page, recorder)
    page.press_back()
    asyncio.run(button.activated())
    assert page.guard == DEPTH - 1
    page.app_visible = True
    asyncio.run(button.activated())
    assert page.guard == DEPTH


# ---- the layers ---------------------------------------------------------------------------------


def test_back_closes_a_dialog_first_then_a_menu_then_the_apps_own_then_goes_home(
    menus_update: list[tuple[str, str | None]],
) -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 1  # e.g. a dialog drawn on the calculator's screen
    button = started(page, recorder)
    menu = ft.SubmenuButton(content=ft.Text("CASSim"))
    bar = ft.MenuBar(controls=[menu])
    page.controls.append(bar)
    page.views.append(SimpleNamespace())  # not a control: skipped
    button.menus.watch(bar)
    fire(menu.on_open)
    dialog = ft.AlertDialog(title=ft.Text("Save as"))
    page.show_dialog(dialog)

    page.press_back()
    assert not dialog.open
    assert menus_update == []  # the menu is still open
    assert (recorder.device_open, recorder.left) == (1, 0)

    page.press_back()
    assert menus_update == [("SubmenuButton", "cassim-back-1"), ("MenuBar", "cassim-back-1-from")]
    assert (recorder.device_open, recorder.left) == (1, 0)

    page.press_back()
    assert (recorder.device_open, recorder.left) == (0, 0)

    page.press_back()
    assert recorder.left == 1
    assert recorder.said == []
    assert page.guard == DEPTH  # every guard used: pushed again
    page.drop_tasks()


def test_a_snack_bar_is_not_a_dialog_back_closes() -> None:
    page = WebPage()
    page.show_dialog(ft.SnackBar(ft.Text("Saved")))
    assert not close_top_dialog(page)
    dialog = ft.AlertDialog(title=ft.Text("Open"))
    page.show_dialog(dialog)
    page.show_dialog(ft.SnackBar(ft.Text("Saved")))
    assert close_top_dialog(page)
    assert not dialog.open


def test_back_closes_the_submenu_opened_last_then_its_menu_and_keeps_the_apps_handlers(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """One level a press: the submenu, redrawn and then the menu it is in redrawn (which stays
    open), then that menu and its bar (Cauchy's Action ▸ Advanced, on a Pixel 6)."""
    calls: list[str] = []
    inner = ft.SubmenuButton(content=ft.Text("View"), on_open=lambda _: calls.append("inner"))
    outer = ft.SubmenuButton(
        content=ft.Text("CASSim"), controls=[inner], on_close=lambda: calls.append("closed")
    )
    bar = ft.MenuBar(controls=[outer])
    menus = OpenMenus()
    menus.watch(ft.Row([bar]))
    menus.watch(outer)  # watched once only
    fire(outer.on_open)
    fire(inner.on_open)
    assert calls == ["inner"]
    assert asyncio.run(menus.close())
    assert menus.open == [outer]
    assert menus_update == [
        ("SubmenuButton", "cassim-back-1"),
        ("SubmenuButton", "cassim-back-1-from"),  # the menu it was in: redrawn, still open
    ]
    assert (inner.key, outer.key) == ("cassim-back-1", "cassim-back-1-from")
    assert calls == ["inner"]
    assert asyncio.run(menus.close())
    assert menus_update[-2:] == [
        ("SubmenuButton", "cassim-back-2"),
        ("MenuBar", "cassim-back-2-from"),
    ]
    assert calls == ["inner", "closed"]  # the app hears of it, as from Flet (Scientific's keys)
    assert not asyncio.run(menus.close())
    assert len(menus_update) == 4
    fire(outer.on_close)  # a close Flet sends itself
    assert calls == ["inner", "closed", "closed"]


def test_a_menu_with_no_bar_or_menu_above_gets_the_new_key_only_itself(
    menus_update: list[tuple[str, str | None]],
) -> None:
    menus = OpenMenus()
    alone = ft.SubmenuButton(content=ft.Text("⋮"))
    menus.watch(ft.Row([alone]))
    fire(alone.on_open)
    assert asyncio.run(menus.close())
    assert menus_update == [("SubmenuButton", "cassim-back-1")]


def test_a_menu_no_longer_on_the_page_is_passed_over() -> None:
    menus = OpenMenus()
    gone = ft.SubmenuButton(content=ft.Text("Doc"))
    menus.watch(gone)
    fire(gone.on_open)
    assert not asyncio.run(menus.close())  # its redraw fails: it went with the app that drew it
    assert menus.open == []


# ---- at Home ----------------------------------------------------------------------------------


def test_at_home_the_first_back_asks_and_goes_below_the_guards_so_a_second_leaves() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.can_leave = False  # Home, or a single-app site's app
    started(page, recorder)
    page.press_back()
    assert recorder.said == ["Press back again to close CASSim"]
    assert page.guard == DEPTH - 1
    page.run_go()  # the page's history.go
    assert page.route == "/"  # no guard below: a second Back now leaves the app
    page.press_back()
    assert page.left
    assert len(recorder.said) == 1
    page.drop_tasks()


def test_at_home_when_the_time_is_over_the_guards_come_back() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.can_leave = False
    started(page, recorder)
    page.press_back()
    page.run_queued()  # history.go, then EXIT_SECONDS later
    assert page.guard == DEPTH
    assert page.pushed[-DEPTH:] == [f"/?back={n}" for n in range(1, DEPTH + 1)]
    page.tap()  # Chrome counts them once there is a tap
    page.press_back()
    assert len(recorder.said) == 2  # asks again
    assert not page.left
    page.drop_tasks()


def test_at_home_a_tap_after_the_message_puts_the_guards_back() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.can_leave = False
    started(page, recorder)
    page.press_back()
    page.run_go()
    page.tap()
    assert page.guard == DEPTH
    page.press_back()
    assert len(recorder.said) == 2
    assert not page.left
    page.drop_tasks()


def test_without_the_bridge_home_waits_before_pushing_the_guard_again() -> None:
    page = WebPage()
    recorder = Recorder()
    recorder.can_leave = False
    started(page, recorder, bridge=False)
    page.press_back()
    assert recorder.said == ["Press back again to close CASSim"]
    assert page.pushed == ["/?back=1"]  # no guard: a second Back now leaves the app
    page.run_queued()  # EXIT_SECONDS later
    assert page.pushed == ["/?back=1", "/?back=1"]  # the guard is back


# ---- with the app -----------------------------------------------------------------------------


class Bridge:
    """The page's bridge, as far as Back uses it."""

    def __init__(self, page: WebPage) -> None:
        self.page = page
        self.on_activated: Callable[[], None] = lambda: None

    def history_go(self, delta: int) -> None:
        self.page.go(delta)


class AppShell:
    """The shell's part Back uses, around a `WebPage`."""

    def __init__(self, page: WebPage, *, bridge: bool) -> None:
        self.page = cast("ft.Page", page)
        self.route = "/"
        self.available_devices: tuple[str, ...] = ()
        self.home: Any = None
        self.device: object | None = None
        self.close_topmost: Callable[[], bool] = lambda: False
        self.has_unsaved: Callable[[], bool] = lambda: False
        self.said: list[str] = []
        self.back: BackButton | None = None
        self.bridge = Bridge(page) if bridge else None

    def say(self, text: str) -> None:
        self.said.append(text)

    def select(self, device: object) -> None:
        self.device = device

    async def text_toolbar(self, wanted: bool) -> None:
        self.toolbar = wanted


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
    monkeypatch: pytest.MonkeyPatch, bundle_name: str, open_things: int = 0, *, bridge: bool
) -> tuple[Application, WebPage, AppShell, Mounted]:
    page = WebPage()
    shell = AppShell(page, bridge=bridge)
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
    if shell.bridge is not None:
        on_activated = shell.bridge.on_activated

        def tapped() -> None:
            on_activated()
            page.run_queued()

        page.on_tap = tapped
    return app, page, shell, mounted


def test_back_from_an_app_goes_home_after_what_it_has_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-PROF-016: Back with nothing open is the CASSim menu's Home; then Home asks, and the
    next Back leaves, all with no tap between."""
    app, page, shell, mounted = application(monkeypatch, "all", open_things=1, bridge=True)
    asyncio.run(app.open_device("nspire"))
    asyncio.run(app.back.start())
    assert page.guard == DEPTH
    HomeScreen.started = 0

    page.press_back()  # the app's own thing closes
    page.run_queued()
    assert (mounted.open_things, mounted.unmounted, HomeScreen.started) == (0, 0, 0)

    page.press_back()  # Home
    page.run_queued()
    assert (mounted.unmounted, HomeScreen.started) == (1, 1)
    assert app.active is None
    assert shell.close_topmost() is False  # the app's hook went with it

    page.press_back()  # at Home: the message, and back past the guards
    assert shell.said == ["Press back again to close CASSim"]
    page.run_go()
    assert page.route == "/"
    page.press_back()
    assert page.left
    page.drop_tasks()


def test_at_home_a_reload_does_not_ask_about_an_app_that_has_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-DOC-010, SDD-15 section 5: CASSim > Reload at Home asked about unsaved changes (beta
    on a Pixel 6, 2026-12-17): the app that had gone left its question behind (the Cauchy's
    unmount does not take it back). Home has no work of its own to lose."""
    app, page, shell, _mounted = application(monkeypatch, "all", bridge=True)
    asyncio.run(app.open_device("nspire"))
    shell.has_unsaved = lambda: True
    asyncio.run(app.show_home())
    assert shell.has_unsaved() is False
    page.drop_tasks()


def test_a_tap_in_the_app_puts_the_guards_back(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page, _shell, mounted = application(monkeypatch, "all", open_things=3, bridge=True)
    asyncio.run(app.open_device("nspire"))
    asyncio.run(app.back.start())
    page.press_back()
    page.press_back()
    page.tap()
    assert page.guard == DEPTH
    assert mounted.open_things == 1


def test_without_the_bridge_the_app_keeps_one_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page, shell, _mounted = application(monkeypatch, "all", bridge=False)
    asyncio.run(app.open_device("nspire"))
    asyncio.run(app.back.start())
    assert page.pushed == ["/?back=1"]
    page.press_back()
    page.run_queued()
    assert app.active is None
    assert page.pushed == ["/?back=1"] * 2
    page.tap()
    page.press_back()
    assert shell.said == ["Press back again to close CASSim"]
    page.drop_tasks()


def test_a_single_app_sites_app_is_its_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-PROF-018: no Home, so the app's first Back with nothing open asks to close."""
    app, page, shell, mounted = application(monkeypatch, "noether", bridge=True)
    asyncio.run(app.start())
    assert page.guard == DEPTH
    page.press_back()
    assert shell.said == ["Press back again to close CASSim"]
    assert mounted.unmounted == 0
    page.drop_tasks()


def test_the_share_link_in_the_address_is_the_route_the_apps_read() -> None:
    """FR-DOC-007: the published site uses Flet's path strategy, so a share link's fragment is
    not the page's route; Back's guards are never part of what an app reads either."""
    page = SimpleNamespace(route="/", url="http://site/#/doc=abc", services=[])
    shell = Shell(cast("ft.Page", page))
    assert shell.route == "/doc=abc"
    page.route, page.url = "/?back=3", "http://site/?back=3"
    assert shell.route == "/"
    assert shell.link("doc=xyz") == "http://site/#/doc=xyz"


def test_what_cannot_be_translated_says_why_and_where_to_go() -> None:
    """FR-XLT-003: links to what can be, and to how to get in touch (Simon, 2026-12-30)."""
    shown: list[ft.AlertDialog] = []
    page = SimpleNamespace(route="/", url="", services=[], show_dialog=shown.append)
    shell = Shell(cast("ft.Page", page))
    opened: list[str] = []
    shell.help = opened.append  # ty: ignore[invalid-assignment]
    shell.cannot_translate("line 3: Try has no equal", "Noether.html#change-the-language")
    column = shown[0].content
    assert isinstance(column, ft.Column)
    first, _, links = column.controls
    assert isinstance(first, ft.Text)
    assert first.value == "Line 3: Try has no equal"
    assert isinstance(links, ft.Row)
    for link in links.controls:
        assert isinstance(link, ft.TextButton)
        assert link.on_click is not None
        link.on_click(None)  # ty: ignore[invalid-argument-type, too-many-positional-arguments]
    assert opened == ["Noether.html#change-the-language", "Reporting-a-problem.html"]


# ---- what the apps close ------------------------------------------------------------------------


def test_the_noether_closes_a_submenu_then_its_menu_then_nothing() -> None:
    """One level a press, as the left arrow goes back in a menu: Menu ▸ Algebra, then Menu."""
    app, page = handheld_app()
    state = app.state
    state.run_action("open_menu", "menu")
    state.run_action("right")  # into the first submenu
    assert state.menu is not None
    assert len(state.menu.levels) == 2
    assert app.shell.close_topmost()
    assert state.menu.open
    assert len(state.menu.levels) == 1  # the submenu closed, its menu is still open
    assert app.shell.close_topmost()
    assert state.menu is None or not state.menu.open
    assert not app.shell.close_topmost()
    for task in page.tasks:
        task.close()  # the autosave a refresh queues


def test_the_tutorials_box_over_a_device_tucks_away_and_beside_one_stays() -> None:
    """FR-TUT-007: Back slides the box over a device out to its tab; beside one it stays."""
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


def test_the_scientific_on_a_phone_tucks_its_tutorials() -> None:
    """FR-TUT-007: on a phone Back slides the Tutorials box over the calculator out to its tab,
    as in Noether; once it is tucked, Back goes on."""
    app, _shell, page = scientific_started(ScientificPage(390, 844))
    assert not app.shell.close_topmost()  # hidden at first on a phone
    app.toggle_panel()
    assert app.lesson_box.shown
    assert app.shell.close_topmost()
    assert app.panel_open  # still on: its tab brings it back
    assert not app.lesson_box.shown
    assert app.lesson_box.tab.visible
    assert not app.shell.close_topmost()
    page.drop_tasks()


def test_the_scientifics_title_menus_are_menus_back_closes(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """The CASSim menu and the calculators in the title on the calculator are Flet menus in a
    plain menu bar (a popup's menu is a route Flet cannot close), so Back closes them, and the
    app hears of it as from Flet: its keys go to the calculator again."""
    app, _shell, page = scientific_started()
    menus = OpenMenus()
    menus.watch(app.calculator)
    for badge in (app.badge_cassim, app.badge_model):
        fire(badge.on_open)
        assert app.open_menus
        assert asyncio.run(menus.close())
        assert not app.open_menus
        assert menus_update[-2:] == [
            ("SubmenuButton", f"cassim-back-{menus._closes}"),
            ("MenuBar", f"cassim-back-{menus._closes}-from"),
        ]
    assert not asyncio.run(menus.close())
    page.drop_tasks()


def test_the_tutorials_more_menu_is_watched_when_drawn_and_back_closes_it(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """The Tutorials box's ⋯ menu (Import tutorial…) is a Flet menu in a plain menu bar; the
    device tells Back of it each time the box is drawn, before it can be opened."""
    app = classpad_device()
    app.tutorials.toggle()
    shell: Any = app.shell
    assert shell.watched is app.tutorials.frame.box
    menus = OpenMenus()
    menus.watch(shell.watched)
    (more,) = [menu for menu in menus._watched.values() if menu() is not None]
    menu = cast("ft.SubmenuButton", more())
    assert menu.tooltip == "More"
    fire(menu.on_open)
    assert asyncio.run(menus.close())
    assert menus_update == [("SubmenuButton", "cassim-back-1"), ("MenuBar", "cassim-back-1-from")]
    page: Any = app.page
    page.run_tasks()


def test_the_cauchy_closes_the_statistics_results_on_its_screen_then_the_graph() -> None:
    """On the device's screen Stat Calculation's results close as Esc does; the stat graph
    under the editor closes as its ✕ does (Esc leaves it there: check 5 AH9)."""
    app = stat_app("{1,2,3}=>list1", "{2,4,8}=>list2", view="handheld")
    app.stat.draw_graphs()
    assert app.stat.plot is not None
    app.stat.menu("calc:One-Variable")
    form = app.screen_form
    assert form is not None
    form.on_press("OK")
    run_classpad(app)
    assert app.stat.report is not None
    assert app.shell.close_topmost()
    assert app.stat.report is None
    assert app.stat.plot is not None
    assert app.shell.close_topmost()
    assert app.stat.plot is None
    if app.keyboard_panel.visible:
        assert app.shell.close_topmost()  # then the soft keyboard
    assert not app.shell.close_topmost()


def test_the_cauchy_leaves_statistics_results_in_a_dialog_to_the_shell() -> None:
    """In Computer view the results are a dialog: Back's dialog step closes it, and the app's
    own step does not pop another."""
    app = stat_app("{1,2,3}=>list1")
    app.stat.menu("calc:One-Variable")
    page: Any = app.page
    page.dialogs[-1].actions[-1].on_click(None)
    run_classpad(app)
    assert app.stat.report is not None
    shown = len(page.dialogs)
    assert not app.stat.close_window()
    assert len(page.dialogs) == shown


def test_the_cauchy_closes_the_spreadsheets_graph_window() -> None:
    app = sheet_opened()
    view = app.sheet
    for name, entry in (("A1", "1"), ("A2", "2"), ("B1", "3"), ("B2", "5")):
        type_cell(app, name, entry)
    view._select((0, 0), (1, 1))
    view.menu("graph:" + charts.SCATTER)
    assert view.plot is not None
    assert app.shell.close_topmost()
    assert view.plot is None
    assert not view.close_window()


def test_the_cauchy_closes_the_sequence_graph_back_to_its_editor() -> None:
    app = classpad_started()
    app.show_app(SEQ_APP)
    view = app.seq
    view.boxes[sequence_model.RECURSIVE, 0, FORMULA].value = "aₙ+2"
    view.exe()
    run_classpad(app)
    view.make_table()
    view.draw_graph(sequence_model.CONNECT)
    assert view.graph_on
    assert app.shell.close_topmost()
    assert not view.graph_on
    assert not view.close_window()
    assert not app.fin.close_window()  # the Financial app opens no window


def test_the_noether_closes_a_cell_being_edited_on_a_lists_and_spreadsheet_page() -> None:
    """What esc closes on a page goes with Back too: a cell's entry, then nothing (a selection
    is not something open)."""
    app, page = handheld_app()
    state = app.state
    state.run_action("add_page", "spreadsheet")
    sheet = state.sheet
    assert sheet is not None
    state.run_action("insert", "7")
    assert sheet.editing is not None
    assert app.shell.close_topmost()
    assert sheet.editing is None
    assert not any(state.escapable())
    assert not app.shell.close_topmost()
    for task in page.tasks:
        task.close()


def test_the_noether_closes_a_graphs_tool_then_its_entry_line() -> None:
    app, page = handheld_app()
    state = app.state
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.tools.tool = Tool.TRACE
    graphs.entry_shown = True
    assert app.shell.close_topmost()
    assert graphs.tools.tool is None
    while any(state.escapable()):
        assert app.shell.close_topmost()
    assert not graphs.entry_visible
    assert not app.shell.close_topmost()
    for task in page.tasks:
        task.close()


def test_the_noether_tucks_the_tutorials_box_before_the_page_under_it() -> None:
    """FR-TUT-007. The box over the handheld covers the page: Back slides it away first, so esc
    never changes what the student cannot see (the entry line a lesson's next step needs)."""
    app, page = handheld_app()
    state = app.state
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.entry_shown = True
    frame = app.tutorials.frame
    frame.place(beside=False, width=360, height=600, cover=300)
    frame.visible = True
    assert app.shell.close_topmost()
    assert not frame.revealed
    assert graphs.entry_visible
    assert app.shell.close_topmost()
    assert not graphs.entry_visible
    for task in page.tasks:
        task.close()


# ---- the system bars of a Back swipe (the installed fullscreen app) -----------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def bars_case() -> tuple[WebPage, Recorder, BackButton, Clock, ft.SubmenuButton]:
    """A menu open over an app with something of its own open (a soft keyboard)."""
    page = WebPage()
    recorder = Recorder()
    recorder.device_open = 1
    button = started(page, recorder)
    clock = Clock()
    button.menus.clock = clock
    outer = ft.SubmenuButton(content=ft.Text("Action"))
    button.menus.watch(ft.MenuBar(controls=[outer]))
    fire(outer.on_open)
    return page, recorder, button, clock, outer


def test_a_back_swipe_whose_bars_closed_the_menus_closes_nothing_more(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """The swipe shows the bars, whose resize closes every Flet menu, then its Back comes: that
    Back was the menu's, so the app's own soft keyboard stays (the Cauchy on a Pixel 6,
    2026-12-17), and the next Back closes it."""
    page, recorder, button, clock, outer = bars_case()
    button.bars_shown()  # from `cassim.app.system_bars`, as the hold begins
    clock.now += 0.05
    fire(outer.on_close)  # Flutter closes the menus at the resize
    clock.now += 0.6
    page.press_back()  # the swipe ends
    assert recorder.device_open == 1
    assert recorder.left == 0
    page.press_back()  # a second Back closes the next thing, as usual
    assert recorder.device_open == 0
    assert recorder.left == 0


def test_a_menu_closed_just_before_the_bars_counts_too() -> None:
    """Flutter closes the menus in the frame the page changes size, and Flet's report of that
    resize can reach Python a moment after their close."""
    page, recorder, button, clock, outer = bars_case()
    fire(outer.on_close)
    clock.now += 0.2
    button.bars_shown()
    clock.now += 0.5
    page.press_back()
    assert recorder.device_open == 1


def test_a_menu_closed_by_a_choice_before_a_quick_swipe_does_not_take_its_back(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """A choice closes the menu (and opens, say, a dialog), then a swipe comes within a second:
    the bars showed after the close, which was not theirs, so the Back closes the next thing."""
    page, recorder, button, clock, outer = bars_case()
    fire(outer.on_close)  # the choice
    clock.now += 0.6
    button.bars_shown()  # the swipe starts
    clock.now += 0.3
    page.press_back()
    assert recorder.device_open == 0


def test_a_menu_closed_after_the_bars_showed_counts_within_a_second(
    menus_update: list[tuple[str, str | None]],
) -> None:
    page, recorder, button, clock, outer = bars_case()
    button.bars_shown()
    clock.now += 0.9
    fire(outer.on_close)
    clock.now += 0.5
    page.press_back()
    assert recorder.device_open == 1


@pytest.mark.parametrize("case", ["no-bars", "long-before", "back-late", "closed-by-back"])
def test_a_back_with_no_menu_closed_by_the_bars_closes_the_next_thing(
    case: str, menus_update: list[tuple[str, str | None]]
) -> None:
    page, recorder, button, clock, outer = bars_case()
    if case == "no-bars":  # a menu closed by a tap elsewhere, then Back
        fire(outer.on_close)
    elif case == "long-before":  # closed by a tap well before the bars showed
        fire(outer.on_close)
        clock.now += 5
        button.bars_shown()
    elif case == "back-late":  # the bars came and went; a Back later
        button.bars_shown()
        fire(outer.on_close)
        clock.now += 4
    else:  # Back closed the menu itself (the bars already showing: no resize)
        button.bars_shown()
        clock.now += 0.2
        page.press_back()
        assert recorder.device_open == 1
    page.press_back()
    assert recorder.device_open == 0


def installed_offers(safe_area: tuple[float, float, float, float]) -> BrowserOffers:
    """What the installed fullscreen app on a phone reports."""
    return BrowserOffers(
        installed=True, standalone=True, fullscreen_display=True, touch=True, safe_area=safe_area
    )


def scientific_with_back(
    menus_update: list[tuple[str, str | None]],
) -> tuple[Any, ScientificPage, Recorder, BackButton, Clock]:
    """A fresh Scientific app on a Pixel 6 in the installed fullscreen app, with the page's
    Back as `cassim.app.main` gives it (its menus watched once the app has started)."""
    del menus_update  # the fixture is only needed for its redraws
    app, shell, page = scientific_started(ScientificPage(412, 915))
    shell.offers = installed_offers((0, 0, 0, 0))
    app.on_bridge()  # the page's report as the app opened
    page.run_tasks()
    recorder = Recorder()
    button = BackButton(
        cast("ft.Page", page),
        close_device=app.shell.close_topmost,
        leave=recorder.leave,
        say=recorder.said.append,
    )
    button.sleep = no_wait
    button.index = DEPTH  # the guards are up
    shell.back = button
    clock = Clock()
    button.menus.clock = clock
    button.menus.watch(app.root)
    return app, page, recorder, button, clock


def run_named(page: ScientificPage, name: str) -> None:
    """Run the page's tasks of coroutine `name` only (the others stay queued)."""
    kept = []
    for task in page.tasks:
        if getattr(task, "__name__", "") == name:
            asyncio.run(task)
        else:
            kept.append(task)
    page.tasks = kept


def back_swipe(button: BackButton) -> None:
    asyncio.run(button.on_route_change(SimpleNamespace(route=guard_route("/", button.index - 1))))


def test_the_scientifics_first_menu_closes_with_back_and_the_app_stays(
    menus_update: list[tuple[str, str | None]],
) -> None:
    """FR-PROF-016: the first thing done in a fresh Scientific app is to open the CASSim menu;
    one Back closes it and the app stays (a Pixel 6, 2026-12-17)."""
    app, page, recorder, button, _clock = scientific_with_back(menus_update)
    fire(app.cassim_menu.on_open)
    back_swipe(button)
    assert recorder.left == 0
    assert not app.open_menus  # the app heard the menu close
    back_swipe(button)
    assert recorder.left == 1  # nothing else open: Home
    page.drop_tasks()


def test_the_scientifics_first_menu_closed_by_the_bars_takes_the_swipes_back(
    menus_update: list[tuple[str, str | None]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-PROF-016, NFR-PORT-002: a Back swipe with the CASSim menu open, the first thing done
    in a fresh Scientific app on a Pixel 6 (2026-12-17), went Home. The swipe shows the system
    bars: Flutter closes the menu, the page's report comes (its safe area changes with the
    bars), then Flet's resize. The app laid itself out for the report at once, which on the
    phone took long enough that the bars were heard too late to be the menu's closer. Now the
    report waits for the resize that comes with it (`SteadyResize.waits`), so the bars are heard
    at once and the Back is the menu's."""
    app, page, recorder, button, clock = scientific_with_back(menus_update)
    fits: list[float] = []
    fit = app.fit

    def slow_fit() -> None:
        fits.append(clock.now)
        clock.now += 0.6  # a layout on the phone
        fit()

    monkeypatch.setattr(app, "fit", slow_fit)
    fire(app.cassim_menu.on_open)
    clock.now += 8
    fire(app.cassim_menu.on_close)  # Flutter closes the menu as the page gets shorter
    app.shell.offers = installed_offers((30, 0, 0, 0))  # the safe area with the bars
    app.on_bridge()  # the page's report with the bars: it waits for the resize with it
    asyncio.run(app.steady.handle(SimpleNamespace(width=412, height=842)))  # the bars
    assert app.steady.holding
    app.steady.sleep = no_wait
    run_named(page, "_report_later")  # the report's wait ends: the resize is held, so it waits
    back_swipe(button)  # the swipe ends
    assert recorder.left == 0  # the app stays: this Back was the menu's
    assert fits == []
    asyncio.run(app.steady.handle(SimpleNamespace(width=412, height=915)))  # bars gone
    assert len(fits) == 1  # the report looked at again now
    page.drop_tasks()


def test_the_noether_closes_a_program_trace() -> None:
    """FR-PROG-003, SDD-15 section 8.5: Back leaves the trace, not the calculator."""
    app, page = handheld_app()
    state = app.state
    calculator = calculator_on(state.document.current)
    calculator.editor.insert_linear("Define f(n)=Func\nReturn n+1\nEndFunc")
    state.key_event("Enter")
    state.run_action("trace", "run:f(3)")
    assert calculator.trace is not None
    assert app.shell.close_topmost()
    assert calculator.trace is None
    assert not app.shell.close_topmost()
    for task in page.tasks:
        task.close()
