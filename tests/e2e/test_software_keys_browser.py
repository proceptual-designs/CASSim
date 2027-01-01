"""Keys pressed by software, which have no place on a keyboard: their `code` is empty. NFR-PORT-002.

Android's `input` and remote-control apps send them so. Flutter 3.50 drops them (Pixel 6,
2027-01-01) unless the page names the place (`CODE_SCRIPT` in tools/publish.py).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e

SHIFT = 8  # the DevTools protocol's modifier bit
CODES = {"Shift": 16, "Backspace": 8, "Enter": 13}


def test_keys_with_no_place_on_a_keyboard_type(browser: Browser, site: tuple[Path, str]) -> None:
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    keys = app.page.context.new_cdp_session(app.page)

    def send(kind: str, key: str, modifiers: int = 0) -> None:
        number = CODES.get(key) or ord(key.upper())
        event = {"type": kind, "key": key, "code": "", "windowsVirtualKeyCode": number}
        keys.send("Input.dispatchKeyEvent", {**event, "modifiers": modifiers})

    for key in [*"2*(a+3)-4.57", "Backspace", "Enter"]:
        shifted = key in "()+*"
        if shifted:  # pressed first, as Android does
            send("rawKeyDown", "Shift", SHIFT)
        send("rawKeyDown", key, SHIFT if shifted else 0)
        send("keyUp", key, SHIFT if shifted else 0)
        if shifted:
            send("keyUp", "Shift")
        app.page.wait_for_timeout(60)
    app.wait(lambda: bool(app.results), "a result", seconds=40)
    assert app.results[-1].replace(" ", "") == "2.*a+1.5"
    app.page.close()
