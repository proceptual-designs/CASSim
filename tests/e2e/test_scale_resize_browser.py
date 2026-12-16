"""Scale instead of rebuild in the published site (SDD-15 section 8.6).

NFR-PORT-003, FR-DEV-005: after a small resize of a phone-sized page (the system bars) the
Noether's keys are drawn scaled, not laid out again, and a tap where a key is drawn presses
that key: Flutter's hit test goes through the same scale.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page
from test_back_browser import enable_semantics
from test_flows_browser import AppPage

pytestmark = pytest.mark.e2e

# Each key's semantics node is drawn where the key is (scaled with it); its text is the key's
KEYS = """() => Object.fromEntries([...document.querySelectorAll('flt-semantics')]
  .filter(n => n.hasAttribute('flt-tappable'))
  .map(n => { const r = n.getBoundingClientRect();
              return [n.textContent.split('\\n').pop(), [r.x + r.width / 2, r.y + r.height / 2,
                                                         r.width]]; }))"""


def key_centres(page: Page) -> dict[str, list[float]]:
    return page.evaluate(KEYS)


def test_a_tap_on_a_scaled_key_presses_that_key(browser: Browser, site: tuple[Path, str]) -> None:
    context = browser.new_context(viewport={"width": 412, "height": 860}, has_touch=True)
    page = context.new_page()
    app = AppPage(page, site[1], view="handheld")
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    enable_semantics(page)
    page.wait_for_timeout(1000)
    laid_out = key_centres(page)
    assert {"7", "8", "enter"} <= set(laid_out), sorted(laid_out)
    layouts = sum(line.startswith("CASSIM: LAYOUT") for line in app.logs)
    page.set_viewport_size({"width": 412, "height": 800})  # the system bars show
    app.wait(
        lambda: sum(line.startswith("CASSIM: LAYOUT") for line in app.logs) > layouts, "LAYOUT"
    )
    page.wait_for_timeout(1000)
    assert "CASSIM: FIT scaled" in app.logs  # not laid out again
    scaled = key_centres(page)
    # drawn smaller and higher: scaled, as the keys a layout at this size would have
    assert scaled["7"][2] < laid_out["7"][2] - 2
    assert scaled["enter"][1] < laid_out["enter"][1] - 20
    # The taps go to the page's canvas, not the semantics nodes (whose own click would not
    # go through Flutter's hit test)
    page.add_style_tag(
        content="flt-semantics, flt-semantics-host { pointer-events: none !important; }"
    )
    before = len(app.results)
    for name in ("7", "8", "enter"):
        x, y, _ = scaled[name]
        page.touchscreen.tap(x, y)
        page.wait_for_timeout(300)
    app.wait(lambda: len(app.results) > before, "the result")
    assert app.results[-1] == "78"
    context.close()
