# Requirements traced here: FR-DEV-004
"""Tab from a hardware keyboard in Handheld view must not move Flutter's focus onto a keypad key
or a screen control, where Enter then pressed it as well (pixel-6-results P2; cassim.app.press).
Before the fix, a tap on 8 then Tab lost the 8, and Enter then opened the page sorter."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e


def test_enter_still_calculates_after_tab_in_handheld(
    browser: Browser, site: tuple[Path, str]
) -> None:
    # a phone-sized window opens in Handheld view, as on the Pixel 6
    app = AppPage(browser.new_page(viewport={"width": 411, "height": 784}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    app.page.get_by_role("button", name="8", exact=True).click()
    app.page.wait_for_timeout(500)
    for _ in range(3):
        app.press("Tab")
    app.type_text("+3")
    app.press("Enter")
    app.wait(lambda: bool(app.results), "calculator result")
    assert app.results[-1] == "11", app.results
    # nothing took the focus and Enter pressed nothing else: the next entry still calculates
    app.press("Tab")
    app.type_text("2*5")
    app.press("Enter")
    app.wait(lambda: len(app.results) >= 2, "second result", seconds=20)
    assert app.results[-1] == "10", app.results
    app.page.close()
