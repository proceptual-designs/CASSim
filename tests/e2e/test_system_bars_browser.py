"""The system bars of a Back swipe in the installed fullscreen app, in the published site
(SDD-15 sections 8.5 and 8.6).

NFR-PORT-002, NFR-PORT-003: on a Pixel 6 (2026-12-17) the page got 73 px shorter for 3 s after
a Back swipe and then its full height again, and the Noether and the Scientific app stayed laid
out for the shorter page, with an empty band below the keys: the page's report, whose safe area
is not the same with the bars, was laid out at the shorter size and the resize back was held as
"no change". Here the installed app is faked (`display-mode: fullscreen`, a safe area at the
full height only) and the window is made shorter and then its full height again within the hold.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

pytestmark = pytest.mark.e2e

FULL, BARS = 914, 841

# The installed app shown fullscreen by its manifest, and a camera cutout that is in the safe
# area only while the bars are hidden (with them, the page starts below the status bar)
INSTALLED = """
(() => {
  const real = window.matchMedia.bind(window);
  window.matchMedia = (query) => query.includes("display-mode: fullscreen")
    ? {matches: true, media: query, onchange: null, addListener() {}, removeListener() {},
       addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; }}
    : real(query);
  document.addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = "@media (min-height: 900px) {"
      + " #cassim-safe-area { padding-top: 30px !important; } }";
    document.head.appendChild(style);
  });
})();
"""


def wait(page: Page, logs: list[str], text: str, seconds: float = 150) -> None:
    end = time.monotonic() + seconds
    while not any(text in line for line in logs) and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert any(text in line for line in logs), f"timed out waiting for {text}: {logs}"


def lowest_drawn_row(page: Page) -> int:
    """The lowest row of the page that is not the background: the bottom of the keys."""
    shot = page.screenshot()
    from io import BytesIO  # noqa: PLC0415

    from PIL import Image  # noqa: PLC0415

    image = Image.open(BytesIO(shot)).convert("RGB")
    width, height = image.size
    background = image.getpixel((2, height - 2))
    for y in range(height - 1, -1, -1):
        row = [image.getpixel((x, y)) for x in range(0, width, 4)]
        if any(
            sum(abs(a - b) for a, b in zip(pixel, background, strict=True)) > 40  # ty: ignore[invalid-argument-type]
            for pixel in row
        ):
            return y
    return -1


@pytest.mark.parametrize(
    ("route", "ready"),
    [
        ("#/debug/handheld", "CASSIM: ENGINE READY"),
        ("#/scientific/debug/handheld", "CASSIM: READY"),
    ],
    ids=["noether", "scientific"],
)
def test_the_keys_are_drawn_for_the_full_page_after_the_bars_go(
    browser: Browser, site: tuple[Path, str], route: str, ready: str
) -> None:
    context = browser.new_context(viewport={"width": 412, "height": FULL}, has_touch=True)
    context.add_init_script(INSTALLED)
    page = context.new_page()
    logs: list[str] = []
    page.on("console", lambda m: logs.append(m.text) if m.text.startswith("CASSIM:") else None)
    try:
        page.goto(site[1] + route, wait_until="load")
        wait(page, logs, ready)
        page.wait_for_timeout(2500)  # the first report, and the layout for it
        before = lowest_drawn_row(page)
        assert before > FULL - 120, before  # the keys reach down the phone
        page.set_viewport_size({"width": 412, "height": BARS})  # a Back swipe: the bars show
        page.wait_for_timeout(1500)
        page.set_viewport_size({"width": 412, "height": FULL})  # and Chrome hides them again
        page.wait_for_timeout(5000)  # past the hold
        after = lowest_drawn_row(page)
        assert abs(after - before) <= 2, (before, after, logs[-20:])
    finally:
        context.close()
