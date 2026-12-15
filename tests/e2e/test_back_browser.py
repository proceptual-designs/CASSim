"""The browser's Back in the published site, on a phone-sized page (SDD-15 section 8.5).

FR-PROF-016, NFR-PORT-002: Back closes an open menu, goes from an app to Home, and at Home asks
for a second press before the browser leaves, with no tap between the presses.
"""

from __future__ import annotations

import re
import time

import pytest
from playwright.sync_api import Browser, Page, expect

pytestmark = pytest.mark.e2e

BLANK = "about:blank"


def wait_for(page: Page, check: object, seconds: float = 60) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if callable(check) and check():
            return True
        page.wait_for_timeout(100)
    return False


def guarded(page: Page) -> bool:
    """The page is at one of Back's guard entries (`?back=1`, `?back=2`...)."""
    return re.search(r"[?&]back=\d", page.url) is not None


def enable_semantics(page: Page) -> None:
    placeholder = page.locator("flt-semantics-placeholder")
    if placeholder.count():
        placeholder.evaluate("(element) => element.click()")


def test_back_closes_a_menu_goes_home_then_asks_before_leaving(browser: Browser, site) -> None:
    page = browser.new_page(viewport={"width": 390, "height": 844})
    logs: list[str] = []
    page.on(
        "console",
        lambda message: logs.append(message.text) if message.text.startswith("CASSIM:") else None,
    )
    try:
        page.goto(BLANK)
        page.goto(site[1], wait_until="load")
        assert wait_for(page, lambda: "CASSIM: HOME" in logs), "Home never drew"
        assert wait_for(page, lambda: guarded(page)), "no guard entry"
        enable_semantics(page)

        page.get_by_role("button", name=re.compile("^CASSim")).click()
        appearance = page.get_by_role("button", name="Appearance…")
        expect(appearance).to_be_attached()
        page.go_back()
        expect(appearance).not_to_be_attached()  # the menu closed; Home stays
        assert wait_for(page, lambda: guarded(page))

        page.get_by_role("button", name=re.compile("Noether")).click()
        assert wait_for(page, lambda: "CASSIM: READY" in logs), "Noether did not open"
        logs.clear()
        # A new document opens on the list of applications, a menu: Back closes it first
        assert wait_for(page, lambda: guarded(page))
        page.go_back()
        assert wait_for(page, lambda: guarded(page)), "no guard after the menu closed"
        page.wait_for_timeout(500)
        assert "CASSIM: HOME" not in logs
        page.go_back()
        assert wait_for(page, lambda: "CASSIM: HOME" in logs), "Back did not go Home"
        assert wait_for(page, lambda: guarded(page))

        enable_semantics(page)
        page.go_back()
        expect(
            page.get_by_text("Press back again to close CASSim").first
        ).to_be_attached()  # the snack bar, also announced
        assert page.url.startswith(site[1])  # still here
        # and back past the guards left, so that the next Back leaves
        assert wait_for(page, lambda: not guarded(page), 10), "the guards are still below"
        page.go_back()
        assert wait_for(page, lambda: page.url == BLANK, 10), "a second Back did not leave"
    finally:
        page.close()
