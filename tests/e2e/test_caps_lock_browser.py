"""Caps lock as the page reports it (decision 0024). FR-CALC-004.

Playwright has no caps lock of its own, so the page's `getModifierState` is stood in for: what a
real keyboard's lock says is for a hand check.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page
from tests.e2e.test_classpad_browser import ClassPadPage
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e

LOCK = """window.capsOn = %s;
for (const kind of [KeyboardEvent, MouseEvent]) {
  const real = kind.prototype.getModifierState;
  kind.prototype.getModifierState = function (key) {
    return key === "CapsLock" ? window.capsOn : real.call(this, key); };
}"""


def locked(browser: Browser, *, on: bool) -> Page:
    page = browser.new_page(viewport={"width": 1100, "height": 700})
    page.add_init_script(LOCK % ("true" if on else "false"))
    return page


def test_noether_opened_with_the_lock_on(browser: Browser, site: tuple[Path, str]) -> None:
    app = AppPage(locked(browser, on=True), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")

    def said(wanted: str) -> None:
        app.page.keyboard.press("Shift+Quote")
        app.page.keyboard.type("ab", delay=60)
        app.page.keyboard.press("Shift+Quote")
        app.page.keyboard.press("Enter")
        app.wait(lambda: wanted in "".join(app.results[-1:]), wanted, seconds=40)

    said("AB")
    app.page.evaluate("window.capsOn = false")  # turned off in another window: no key heard
    said("ab")
    app.page.evaluate("window.capsOn = true")
    app.page.keyboard.press("CapsLock")
    said("AB")
    app.page.close()


def test_cauchy_opened_with_the_lock_on(browser: Browser, site: tuple[Path, str]) -> None:
    app = ClassPadPage(locked(browser, on=True), site[1])
    app.page.mouse.click(600, 150)
    assert app.type_2d("a+a") == "2*A"
    app.page.evaluate("window.capsOn = false")
    assert app.type_2d("a+a") == "2*a"
    app.page.close()
