# Requirements traced here: FR-TUT-001, FR-TUT-007
"""The Noether's lessons on a phone: starting one leaves the app answering.

On a Pixel 6 (0.4.0) starting "Fit a line to two lists" or "Modulus, conjugate and reciprocal"
froze the whole app at once: the scroll of the first step's words was answered after the redraws
of the lesson's start had replaced them, and Flet raised in the loop that reads the client's
messages ("Control with ID n is not registered"). A slower processor is needed to see it, so the
browser runs at a sixth of its speed while the lesson starts, as a phone does. With the old code
both lessons froze here every time.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, ViewportSize

pytestmark = pytest.mark.e2e

PHONE: ViewportSize = {"width": 412, "height": 915}
SLOWER = 6  # the CPU throttling while the lesson starts: a phone's pace


def _wait(page: Page, done, seconds: float = 30) -> bool:
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        page.wait_for_timeout(100)
    return done()


@pytest.mark.parametrize(
    ("topic", "lesson"),
    [
        ("Statistics", "Fit a line to two lists"),
        ("Complex numbers", "Modulus, conjugate and reciprocal"),
    ],
)
def test_a_lesson_started_on_a_phone_leaves_the_app_answering(
    browser: Browser, site: tuple[Path, str], topic: str, lesson: str
) -> None:
    context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    logs: list[str] = []
    failed: list[str] = []
    page.on("console", lambda m: logs.append(m.text))
    page.on("response", lambda r: failed.append(r.url) if r.status >= 400 else None)
    try:
        page.goto(site[1] + "#/debug", wait_until="load")
        assert _wait(page, lambda: "CASSIM: READY" in logs, 150), logs
        # Flutter draws its named controls only once something asks for them
        page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
        cassim = page.get_by_role("button", name=re.compile("^CASSim menu"))
        assert _wait(page, lambda: cassim.count() >= 1), "no CASSim key"
        cassim.first.tap()
        tutorials = page.get_by_role("button", name=re.compile("Tutorials$"))
        assert _wait(page, lambda: tutorials.count() >= 1), "no CASSim menu"
        tutorials.first.tap()
        picker = page.get_by_role("button", name="Topic")
        assert _wait(page, lambda: picker.count() == 1), "the box did not open"
        picker.tap()
        item = page.get_by_role("button", name=topic, exact=True)
        assert _wait(page, lambda: item.count() >= 1), "no topics"
        item.last.tap()
        page.wait_for_timeout(1000)
        below = picker.bounding_box()  # the lesson's picker is the next box down
        assert below is not None
        page.touchscreen.tap(below["x"] + below["width"] / 2, below["y"] + below["height"] * 1.7)
        chosen = page.get_by_role("button", name=re.compile(re.escape(lesson)))
        assert _wait(page, lambda: chosen.count() >= 1), "no lessons"
        chosen.last.tap()
        start = page.get_by_role("button", name=re.compile("^Start lesson"))
        assert _wait(page, lambda: start.count() == 1), "no Start lesson"
        cdp = context.new_cdp_session(page)
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": SLOWER})
        start.tap()
        page.wait_for_timeout(4000)  # the lesson's start, its redraws and its step's scroll
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
        cassim.first.tap()  # the app still answers: its menu opens
        assert _wait(page, lambda: tutorials.count() >= 1, 20), "the app froze"
        assert not [line for line in logs if "Unhandled exception" in line], logs
        assert failed == [], "files the site lacks (a fallback font?)"
    finally:
        context.close()
