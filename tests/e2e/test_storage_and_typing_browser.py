"""Two things only a browser can show: work the browser's storage refuses is reported
(NFR-REL-003), and typing after a tap works with the accessibility tree on (NFR-USE-002)."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e

# A full disk: the request is accepted, then the browser gives the transaction up
FULL = """() => {
  const put = IDBObjectStore.prototype.put;
  IDBObjectStore.prototype.put = function (...args) {
    const request = put.apply(this, args);
    this.transaction.abort();
    return request;
  };
}"""


def _semantics(app: AppPage) -> None:
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")


def test_work_the_storage_refuses_is_reported(browser: Browser, site: tuple[Path, str]) -> None:
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for worker in app.page.workers:  # the app's Python, and its storage, run in a worker
        worker.evaluate(FULL)
    app.type_text("1+2")
    app.press("Enter")
    app.wait(lambda: any("STORAGE write" in line for line in app.logs), "the refused write", 40)
    _semantics(app)
    expect(app.page.get_by_text("Your work is not being saved").first).to_be_visible(timeout=30000)
    with app.page.expect_download(timeout=30000) as download:
        app.page.get_by_role("button", name="Export", exact=True).click()
    assert download.value.suggested_filename.endswith(".n.cassim")
    app.page.close()


def test_typing_after_a_tap_with_the_accessibility_tree_on(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """The hidden box that takes the on-screen keyboard's typing had no element in the tree."""
    _, url = site
    context = browser.new_context(viewport={"width": 1100, "height": 700}, has_touch=True)
    app = AppPage(context.new_page(), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    _semantics(app)
    app.page.touchscreen.tap(347, 60)  # the empty entry line
    app.wait(
        lambda: any("KEYBOARD" in line and "touch=True" in line for line in app.logs),
        "the tap to ask for the keyboard",
        40,
    )
    app.page.wait_for_timeout(500)
    app.page.keyboard.type("7*6", delay=60)
    app.page.keyboard.press("Enter")
    app.wait(lambda: app.results[-1:] == ["42"], "the answer to what was typed", 30)
    # Faster than anyone types: each key comes before the box can have been started again
    app.page.keyboard.type("123456789+1", delay=5)
    app.page.keyboard.press("Backspace")
    app.page.keyboard.type("2", delay=5)
    app.page.keyboard.press("Enter")
    app.wait(lambda: app.results[-1:] == ["123456791"], "fast typing", 30)
    app.page.keyboard.type("1/4", delay=5)
    app.page.keyboard.press("Control+Enter")  # the app's: the box does not report it as well
    app.wait(lambda: app.results[-1:] == ["0.25"], "the approximate answer", 30)
    app.page.wait_for_timeout(500)
    assert len(app.results) == 3
    context.close()
