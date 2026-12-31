# Requirements traced here: NFR-PERF-006
"""The parts of the page left out of its updates: what is in one is still sent when it changes."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest
from flet.controls.base_control import BaseControl
from tests.app.test_random_use import Counting, cauchy
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.apart import ApartColumn, ApartMenuBar
from cassim.app.back import OpenMenus


@pytest.fixture(autouse=True)
def _no_calls_to_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(BaseControl, "_invoke_method", nothing)
    monkeypatch.setattr(ft.Page, "run_task", lambda *_: None)  # these pages have no event loop


def test_a_part_is_sent_by_its_own_send_and_not_with_the_page() -> None:
    client, inside = Counting(), ft.Text("a")
    part = ApartColumn([ft.Container(inside)])
    client.page.add(part)
    inside.value = "b"
    assert client.bytes_of(client.page.update) == 0
    assert client.bytes_of(part.send) > 0
    client.check(part)


def test_a_handler_inside_a_part_still_updates_the_rest_of_the_page() -> None:
    """Flet updates the nearest isolated control after a handler: here the part, not the page."""
    client, outside = Counting(), ft.Text("a")
    button = ft.Button("x")
    client.page.add(ApartColumn([button]), outside)
    outside.value = "b"
    ft.context.reset_update_called()  # as before each handler
    asyncio.run(client.session.after_event(button))
    client.check(outside)


def test_a_part_off_the_page_is_not_sent_and_comes_whole() -> None:
    client, inside = Counting(), ft.Text("a")
    part = ApartColumn([inside])
    part.send()  # raises nothing
    inside.value = "b"
    client.page.add(part)
    client.check(part)


def test_back_hears_of_a_menu_opened_in_a_part() -> None:
    """The browser says that a menu has opened only when the menu asks: the asking is sent."""
    client = Counting()
    menu = ft.SubmenuButton(content="More", controls=[ft.MenuItemButton(content="One")])
    client.page.add(ApartMenuBar([ft.SubmenuButton(content="Edit", controls=[menu])]))
    OpenMenus().watch(client.page)
    assert client.shown(menu).get("on_open")


def test_noethers_keypad_is_not_looked_through_for_each_key() -> None:
    app, fake = handheld_app(412, 840)
    page: Any = fake
    client = Counting()
    client.page.add(app.frame)
    page.update = app.frame.update
    app.press("1")  # the first key finds the keypad drawn before the app had started
    page.run_queued()
    _, key = app.keypad._boxes[0]
    key.opacity = 0.5  # as a change that nobody sends
    app.press("1")
    page.run_queued()
    assert client.shown(key).get("opacity") is None
    app.press("shift")  # its labels change: the keys are made again and sent
    client.check(app.keypad.control)


def test_cauchys_menus_reach_the_browser_when_one_changes() -> None:
    app, client = cauchy(line=False)
    app.cassim_action("view:handheld")
    app.show_app("graph")
    menu: Any = app.device_bar.controls[1]
    menu.controls[0].tooltip = "changed"
    app.menus_changed = True
    app.refresh()
    client.check(app.root)
    assert client.shown(menu.controls[0])["tooltip"] == "changed"
