# Requirements traced here: FR-DEV-004, NFR-PORT-003
"""Avoid cutout (SDD-15 section 8.4, `cassim.app.cutout`): one choice for every app, kept by the
shell for the browser, offered in every app's CASSim menu on an installed phone in every view.
Off (the default), an app draws into the strips beside the camera; on, it keeps clear of the
safe area the page reports."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.app.test_pseudocode_view import DummyShell
from tests.devices.classpad.test_classpad_main import started as classpad_started
from tests.devices.nspire.test_splitter_drag import handheld_app
from tests.devices.scientific.test_scientific_ui import FakePage as ScientificPage
from tests.devices.scientific.test_scientific_ui import menu_item
from tests.devices.scientific.test_scientific_ui import started as scientific_started

from cassim.app import cutout
from cassim.app.cutout import CUTOUT_KEY, CUTOUT_LABEL, NO_INSETS, read_avoid
from cassim.app.panes import TITLE_HEIGHT
from cassim.app.shell import BrowserOffers, Shell
from cassim.devices.nspire.ui.state import Mode
from cassim.devices.pseudocode.ui.app import PAGE_MARGIN, CodeApp

SAFE = (40.0, 10.0, 20.0, 5.0)  # top, right, bottom, left: a camera at the top
INSTALLED = BrowserOffers(installed=True, standalone=True, safe_area=SAFE)


def labels(menu: ft.SubmenuButton) -> list[str]:
    return [str(c.content) for c in menu.controls if isinstance(c, ft.MenuItemButton)]


def cutout_item(menu: ft.SubmenuButton) -> ft.MenuItemButton | None:
    return next(
        (c for c in menu.controls if isinstance(c, ft.MenuItemButton) and c.data == "cutout"),
        None,
    )


def ticked(item: Any) -> bool:
    return item.leading.data == "✓"


# ---- the setting ----------------------------------------------------------------------------


def test_off_by_default_and_read_as_saved() -> None:
    """Drawing under the cutout is the default, as it was before the choice was shared."""
    assert not read_avoid(None)
    assert not read_avoid("off")
    assert read_avoid("on")
    assert CUTOUT_LABEL == "Avoid cutout"


def test_insets_only_on_an_installed_phone_with_avoid_cutout_on() -> None:
    shell = SimpleNamespace(offers=INSTALLED, avoid_cutout=True)
    assert cutout.insets(shell, phone=True) == SAFE
    assert cutout.insets(shell, phone=False) == NO_INSETS  # a tablet: never
    shell.avoid_cutout = False
    assert cutout.insets(shell, phone=True) == NO_INSETS
    tab = SimpleNamespace(offers=BrowserOffers(safe_area=SAFE), avoid_cutout=True)
    assert cutout.insets(tab, phone=True) == NO_INSETS  # a browser tab: not installed
    assert cutout.insets(SimpleNamespace(), phone=True) == NO_INSETS  # a shell with no choice


def test_the_shell_keeps_one_choice_for_every_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """Saved for the browser under its own key and read with the appearance, which every app
    loads before its first layout; a toggle in one app is the choice in the next."""
    stored: dict[str, str] = {CUTOUT_KEY: "on"}

    async def read_global(_self: Shell, full: str) -> str | None:
        return stored.get(full)

    monkeypatch.setattr(Shell, "read_global", read_global)
    monkeypatch.setattr(Shell, "write_global", lambda _s, full, text: stored.update({full: text}))
    page = SimpleNamespace(services=[], width=390, height=844)
    shell = Shell(cast("ft.Page", page))
    assert not shell.avoid_cutout
    asyncio.run(shell.load_appearance())
    assert shell.avoid_cutout
    assert shell.toggle_avoid_cutout() is False
    assert stored[CUTOUT_KEY] == "off"
    asyncio.run(shell.load_appearance())  # the next app reads the same choice
    assert not shell.avoid_cutout


# ---- each app -------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", [Mode.HANDHELD, Mode.TABLET])
def test_noether_offers_it_in_every_view_and_keeps_clear_when_on(mode: Mode) -> None:
    app, _ = handheld_app(400, 900)
    app.state.mode = mode
    shell: Any = app.shell
    shell.bridge = SimpleNamespace(
        installable=False, can_fullscreen=True, standalone=True, in_fullscreen=True,
        installed=False, touch=True, safe_area=SAFE, offline_state="ready",
        offline_message="", offline_retry=False, update_ready=False,
    )  # fmt: skip
    found = [i.label for i in app.cassim_menu().items]
    assert CUTOUT_LABEL not in found  # a browser tab: Fullscreen
    assert "Fullscreen" in found
    shell.bridge.installed = True
    item = next(i for i in app.cassim_menu().items if i.arg == "cutout")
    assert (item.label, item.mark) == (CUTOUT_LABEL, "")
    app.arrange()
    padding = app.outer.padding
    assert isinstance(padding, ft.Padding)
    assert padding.top == 0  # drawn into the strip by the camera
    app.page.update = lambda: None  # ty: ignore[invalid-assignment]
    app.refresh = lambda: None  # ty: ignore[invalid-assignment]
    app.show_dialog("cutout")
    assert shell.avoid_cutout
    item = next(i for i in app.cassim_menu().items if i.arg == "cutout")
    assert item.mark == "✓"
    padding = app.outer.padding
    assert isinstance(padding, ft.Padding)
    assert padding.top >= SAFE[0]


def test_scientific_offers_it_and_keeps_clear_when_on() -> None:
    app, shell, page = scientific_started(ScientificPage(390, 844))
    assert menu_item(app, CUTOUT_LABEL) is None
    shell.offers = INSTALLED
    app.on_bridge()
    assert app.root.padding.top == 0
    menu_item(app, CUTOUT_LABEL).on_click(None)
    assert shell.avoid_cutout
    assert ticked(menu_item(app, CUTOUT_LABEL))
    assert (app.root.padding.top, app.root.padding.left) == (SAFE[0], SAFE[3])
    page.drop_tasks()


def test_cauchy_offers_it_and_keeps_clear_when_on() -> None:
    """Cauchy had no cutout setting: on a Pixel 6 it showed a greyed Fullscreen instead."""
    app = classpad_started()
    page: Any = app.page
    page.width, page.height = 390, 844
    app.set_view("handheld", chosen=True)
    shell: Any = app.shell
    assert cutout_item(app.cassim_menu) is None
    shell.offers = INSTALLED
    app._browser_changed()
    item = cutout_item(app.cassim_menu)
    assert item is not None
    assert not ticked(item)
    assert "Fullscreen" not in labels(app.cassim_menu)
    off = app.root.padding
    assert isinstance(off, ft.Padding)
    assert off.top < SAFE[0]  # drawn into the strip
    plan_off = app.plan.scale
    app.cassim_action("cutout")
    assert shell.avoid_cutout
    on = app.root.padding
    assert isinstance(on, ft.Padding)
    assert on.top == off.top + SAFE[0]
    assert on.bottom == off.bottom + SAFE[2]
    assert app.plan.scale <= plan_off  # fitted to the room the safe area leaves
    assert ticked(cutout_item(app.cassim_menu))
    app.set_view("tablet", chosen=True)  # every view
    assert cutout_item(app.cassim_menu) is not None
    app.cassim_action("cutout")
    assert not shell.avoid_cutout


def test_pseudocode_offers_it_and_keeps_clear_when_on() -> None:
    """Pseudocode had no cutout setting either; its page margin moves past the safe area."""
    shell = DummyShell()
    shell.page = SimpleNamespace(width=390, height=844, padding=0, update=lambda: None)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.apply_insets()
    app.refresh_cassim_menu()
    assert cutout_item(app.cassim_menu) is None
    shell.offers = INSTALLED  # ty: ignore[unresolved-attribute]
    app.on_bridge()
    item = cutout_item(app.cassim_menu)
    assert item is not None
    assert not ticked(item)
    assert shell.page.padding.top == PAGE_MARGIN
    app.cassim_action("cutout")
    assert shell.avoid_cutout
    assert ticked(cutout_item(app.cassim_menu))
    padding = shell.page.padding
    assert (padding.top, padding.right, padding.bottom, padding.left) == tuple(
        PAGE_MARGIN + inset for inset in SAFE
    )
    assert app.room_width() == 390 - SAFE[1] - SAFE[3]


def test_pseudocode_opened_directly_keeps_clear_as_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    """The batch review of 2026-12-19: opened without Home, Pseudocode lays itself out before
    the saved choice is read, so it lays itself out again once the appearance is loaded."""
    shell = DummyShell()
    shell.offers = INSTALLED  # ty: ignore[unresolved-attribute]
    shell.page = SimpleNamespace(
        width=390, height=844, padding=0, update=lambda: None, add=lambda *_: None
    )

    async def load_appearance() -> str:
        shell.avoid_cutout = True  # the saved choice, read with the appearance
        return ""

    async def nothing(*_args: object) -> None:
        return None

    shell.load_appearance = load_appearance  # ty: ignore[unresolved-attribute]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    monkeypatch.setattr(app, "load_editor_settings", nothing)
    monkeypatch.setattr(app, "apply_theme", lambda *_: None)
    monkeypatch.setattr(app, "arrange", lambda: None)
    monkeypatch.setattr(app, "open_route", lambda: None)
    monkeypatch.setattr(app.saved, "start", nothing)
    monkeypatch.setattr(app.saved, "fresh", lambda: None)
    asyncio.run(app.start())
    assert shell.page.padding.top == PAGE_MARGIN + SAFE[0]
    assert app.laid_out_insets == SAFE


def test_the_pseudocode_editor_moves_with_its_scrolled_column() -> None:
    """The batch review of 2026-12-19: CodeMirror lies over the page, so when the left column
    scrolls (a phone on its side, the Console open) it moves up with it, and the part above
    the column is cut off once the Code pane's title has gone."""
    shell = DummyShell()
    shell.page = SimpleNamespace(width=915, height=412, padding=0, update=lambda: None)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    host = SimpleNamespace(style=SimpleNamespace())
    app.follow_scroll(host, 0.0)
    assert (host.style.top, host.style.clipPath) == ("58.0px", "inset(0.0px 0 0 0)")
    app.follow_scroll(host, 100.0)
    assert host.style.top == "-42.0px"
    assert host.style.clipPath == f"inset({100.0 - TITLE_HEIGHT}px 0 0 0)"
    app.left_scrolled(cast("ft.OnScrollEvent", SimpleNamespace(pixels=30.0)))
    assert app.left_scroll == 30.0  # kept for the next full placing (no editor here: no DOM)
