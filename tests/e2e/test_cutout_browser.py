# Requirements traced here: FR-DEV-004
"""The installed app drawn under a phone's cutout again after another app was in front
(`COVER_SCRIPT` in tools/publish.py). Chrome's fault is played by the stubs: coming back takes the
safe area away until the page asks for `viewport-fit` afresh (Pixel 6, 2027-01-01).
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page
from tools import publish

pytestmark = pytest.mark.e2e

ORIGIN = "http://localhost:9/"
HTML = f"""<!DOCTYPE html><html><head>
<meta name="viewport" content="width=device-width, viewport-fit=cover"></head><body>
<div id="cassim-safe-area" style="padding:0"></div>
<script>
const test = {{installed: true, visible: true, asked: []}};
const real = window.matchMedia.bind(window);
window.matchMedia = (q) => q.includes("display-mode") ? {{matches: test.installed}} : real(q);
Object.defineProperty(document, "visibilityState",
  {{get: () => test.visible ? "visible" : "hidden"}});
const meta = document.querySelector("meta"), area = document.getElementById("cassim-safe-area");
function strip(px) {{ area.style.paddingTop = px + "px"; }}
new MutationObserver(() => {{
  const fit = meta.content.split("viewport-fit=")[1];
  test.asked.push(fit);
  if (fit === "cover") strip(49);
}}).observe(meta, {{attributes: true}});
function away() {{ test.visible = false; document.dispatchEvent(new Event("visibilitychange")); }}
function back() {{ test.visible = true; document.dispatchEvent(new Event("visibilitychange")); }}
</script><script>{publish.COVER_SCRIPT}</script></body></html>"""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context()
    page = context.new_page()
    page.clock.install()
    page.route(ORIGIN, lambda route: route.fulfill(body=HTML, content_type="text/html"))
    page.goto(ORIGIN)
    yield page
    context.close()


def switch(page: Page, before: int, after: int) -> list[str]:
    """Another app and back, with the strip at the top before and after; what the page asked."""
    page.evaluate(f"strip({before}); away(); strip({after}); back()")
    page.clock.run_for(6000)
    return page.evaluate("test.asked")


def test_a_lost_cutout_is_asked_for_again_once(page: Page) -> None:
    assert switch(page, 49, 0) == ["auto", "cover"]
    assert page.evaluate("area.style.paddingTop") == "49px"


def test_nothing_is_asked_when_it_was_not_lost_or_there_is_none(page: Page) -> None:
    assert switch(page, 0, 0) == []  # no cutout on this phone
    assert switch(page, 49, 49) == []


def test_a_browser_tab_is_left_alone(page: Page) -> None:
    page.evaluate("test.installed = false")
    assert switch(page, 49, 0) == []


def swipe(page: Page) -> list[str]:
    """Another app and back by the gesture: the strip goes before the page is hidden."""
    page.evaluate("strip(0); window.dispatchEvent(new Event('resize')); away(); back()")
    page.clock.run_for(6000)
    return page.evaluate("test.asked")


def test_a_swipe_soon_after_the_start_is_mended_too(page: Page) -> None:
    """NFR-PORT-002: nothing had resized the page yet, so the strip was never noticed."""
    page.evaluate("strip(49)")
    page.clock.run_for(1500)
    assert swipe(page) == ["auto", "cover"]


def test_a_touch_notices_the_strip_at_once(page: Page) -> None:
    page.evaluate("strip(49); window.dispatchEvent(new Event('pointerdown'))")
    assert swipe(page) == ["auto", "cover"]
