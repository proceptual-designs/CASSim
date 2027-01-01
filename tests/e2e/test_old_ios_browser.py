"""iOS and iPadOS 18.0 to 18.5, which Pyodide 314.0.8 does not run on, are told so."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser
from tools import publish

pytestmark = pytest.mark.e2e

ORIGIN = "http://localhost:9/"
HTML = f"<!DOCTYPE html><html><head>{publish.OLD_IOS_SCRIPT}</head><body>the app</body></html>"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS {} like Mac OS X) Version/18.0 Mobile Safari/604.1"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/{} Safari/605.1.15"


@pytest.mark.parametrize(
    ("agent", "touch", "told"),
    [
        (IPHONE.format("18_0"), True, True),
        (IPHONE.format("18_3_1"), True, True),
        (IPHONE.format("18_6"), True, False),
        (IPHONE.format("17_5"), True, False),
        (MAC.format("18.5"), True, True),  # an iPad
        (MAC.format("18.6"), True, False),
        (MAC.format("18.5"), False, False),  # a Mac
    ],
)
def test_an_ios_it_cannot_run_on_is_told(
    browser: Browser, agent: str, touch: bool, told: bool
) -> None:
    context = browser.new_context(user_agent=agent, has_touch=touch)
    page = context.new_page()
    points = 5 if touch else 0
    page.add_init_script(
        f"Object.defineProperty(navigator, 'maxTouchPoints', {{get: () => {points}}})"
    )
    page.route(ORIGIN, lambda route: route.fulfill(body=HTML, content_type="text/html"))
    page.goto(ORIGIN, wait_until="commit")
    page.get_by_text("Update to iOS 18.6 or later" if told else "the app").wait_for(timeout=5000)
    assert ("the app" in page.content()) is not told
    context.close()


@pytest.mark.parametrize(
    ("version", "stopped"), [("18_3_1", "Needs iOS 18.6"), ("18_6", "downloading")]
)
def test_an_iphone_it_cannot_run_on_keeps_the_version_it_has(
    browser: Browser, site: tuple[Path, str], version: str, stopped: str
) -> None:
    """FR-PWA-004: the new version's worker does not install, so the old one is never replaced.
    Its install step is run here on its own, as a page's user agent does not reach a worker."""
    page = browser.new_page()
    page.goto(site[1] + "version.json")
    found = page.evaluate(
        """async (agent) => {
          const source = await (await fetch("flutter_service_worker.js")).text();
          const on = {};
          const worker = {registration: {scope: location.href},
            addEventListener: (kind, act) => { on[kind] = act; }};
          const caches = {open: () => Promise.reject(new Error("downloading"))};
          new Function("self", "navigator", "caches", source)(worker, {userAgent: agent}, caches);
          let work;
          on.install({waitUntil: (promise) => { work = promise; }});
          return await work.then(() => "installed", (error) => error.message);
        }""",
        IPHONE.format(version),
    )
    assert found == stopped
