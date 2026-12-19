"""A foldable and a phone on its side in the published site (SDD-15 section 8.7).

NFR-PORT-003, FR-DEV-003: the page reports a foldable's viewport segments to the app, and the
Noether and the Cauchy draw their screen in one segment and their keys in the other, nothing
over the fold, for a fold upright (book) and across (laptop); the Scientific app draws its one
body in one segment, its display above its keys on a book and beside them in a laptop's short
half; Handheld view picked on a book is drawn in the left segment, the right left free; a
phone on its side has the screen beside the keys, as tall as the phone allows, and a tap on a
key still presses it.

There is no foldable here: Chromium emulates one through the DevTools protocol. A display
feature given to `Emulation.setDeviceMetricsOverride` splits the viewport into two segments
(`window.viewport.segments`, the `*-viewport-segments` media features); the standalone
`Emulation.setDisplayFeaturesOverride` did nothing in Edge 159 with Playwright's own viewport
override in place (2026-12-16). `Emulation.setDevicePostureOverride` sets the posture, and only
after the page has loaded. `CASSIM_SHOTS` names a folder for screenshots of each case.
"""

from __future__ import annotations

import io
import os
import re
import time
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import Browser, BrowserContext, CDPSession, Page, expect
from test_flows_browser import AppPage

pytestmark = pytest.mark.e2e

# The tappable semantics nodes (the keys, among others) and where each is drawn
TAPPABLE = """() => [...document.querySelectorAll('flt-semantics')]
  .filter(n => n.hasAttribute('flt-tappable') || n.getAttribute('role') === 'button')
  .map(n => { const r = n.getBoundingClientRect();
              return [n.textContent.split('\\n').pop(), r.x, r.y, r.width, r.height]; })
  .filter(k => k[3] > 0 && k[4] > 0)"""
SPLIT = re.compile(r"CASSIM: SPLIT (\w+)(?: (\w+) screen=([\d,.-]+) keys=([\d,.-]+))?")


def fold(cdp: CDPSession, size: tuple[int, int], feature: dict | None) -> None:
    """Emulate the window `size` with a fold (`feature`: orientation, offset, maskLength), or
    flat with None."""
    metrics = {"width": size[0], "height": size[1], "deviceScaleFactor": 1, "mobile": True}
    if feature is not None:
        metrics["displayFeature"] = feature
    cdp.send("Emulation.setDeviceMetricsOverride", metrics)


def opened(
    browser: Browser, url: str, size: tuple[int, int], feature: dict | None = None
) -> tuple[BrowserContext, Page, CDPSession, list[str]]:
    context = browser.new_context(
        viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=True
    )
    page = context.new_page()
    logs: list[str] = []
    page.on("console", lambda m: logs.append(m.text) if m.text.startswith("CASSIM:") else None)
    cdp = context.new_cdp_session(page)
    if feature is not None:
        fold(cdp, size, feature)
    page.goto(url, wait_until="load")
    if feature is not None:
        cdp.send("Emulation.setDevicePostureOverride", {"posture": {"type": "folded"}})
    return context, page, cdp, logs


def wait(page: Page, done, what: str, logs: list[str], seconds: float = 150) -> None:
    for _ in range(int(seconds * 10)):
        if done():
            return
        page.wait_for_timeout(100)
    assert done(), f"timed out waiting for {what}: {logs[-20:]}"


def last_split(logs: list[str]) -> tuple[str, ...] | None:
    found = [SPLIT.match(line) for line in logs]
    lines = [match.groups() for match in found if match]
    return lines[-1] if lines else None


def rect(text: str) -> tuple[float, ...]:
    return tuple(float(v) for v in text.split(","))


def tappable(page: Page) -> list[list]:
    page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    page.wait_for_timeout(1500)
    return page.evaluate(TAPPABLE)


def keys_inside(keys: list[list], part: tuple[float, ...]) -> list[list]:
    x, y, w, h = part
    return [
        k for k in keys if k[1] >= x - 1 and k[2] >= y - 1 and k[1] + k[3] <= x + w + 1
        and k[2] + k[4] <= y + h + 1
    ]  # fmt: skip


def shoot(page: Page, name: str) -> Image.Image:
    data = page.screenshot()
    shots = os.environ.get("CASSIM_SHOTS")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        (Path(shots) / f"{name}.png").write_bytes(data)
    return Image.open(io.BytesIO(data)).convert("RGB")


def fold_is_bare(image: Image.Image, band: tuple[int, int, int, int]) -> bool:
    """Nothing drawn in the fold: the band is one colour (the page's background)."""
    colours = image.crop(band).getcolors(maxcolors=4)
    return colours is not None and len(colours) == 1


APPS = {
    "noether": "#/debug",
    "cauchy": "#/classpad/debug",
    "scientific": "#/scientific/debug",
}
BOOK = {"orientation": "vertical", "offset": 540, "maskLength": 20}
LAPTOP = {"orientation": "horizontal", "offset": 390, "maskLength": 20}


@pytest.mark.parametrize("app", ["noether", "cauchy"])
@pytest.mark.parametrize(("posture", "feature"), [("book", BOOK), ("laptop", LAPTOP)])
def test_a_fold_puts_the_screen_and_the_keys_either_side(
    browser: Browser, site: tuple[Path, str], app: str, posture: str, feature: dict
) -> None:
    size = (1100, 800)
    context, page, _, logs = opened(browser, site[1] + APPS[app], size, feature)
    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    # the page reports the segments, which the app splits on
    beside = feature is BOOK
    wanted = "beside" if beside else "below"
    wait(page, lambda: (last_split(logs) or ("",))[:2] == ("fold", wanted), "SPLIT", logs)
    segments = page.evaluate("() => [...window.viewport.segments].map(r => [r.x, r.y])")
    assert len(segments) == 2
    assert page.evaluate("() => navigator.devicePosture.type") == "folded"
    split = last_split(logs)
    assert split is not None
    screen, keys = rect(split[2]), rect(split[3])
    assert screen == ((0, 0, 540, 800) if beside else (0, 0, 1100, 390))
    assert keys == ((560, 0, 540, 800) if beside else (0, 410, 1100, 390))
    page.wait_for_timeout(1500)
    found = tappable(page)
    digits = [k for k in found if k[0].strip() in {"7", "8", "9"}]
    assert digits, found
    assert keys_inside(digits, keys) == digits  # the keys in their segment
    image = shoot(page, f"fold-{posture}-{app}")
    band = (540, 0, 560, 800) if beside else (0, 390, 1100, 410)
    assert fold_is_bare(image, band)
    context.close()


@pytest.mark.parametrize(("posture", "feature"), [("book", BOOK), ("laptop", LAPTOP)])
def test_the_scientific_calculator_on_a_fold_is_one_body_in_one_segment(
    browser: Browser, site: tuple[Path, str], posture: str, feature: dict
) -> None:
    """Simon (2026-12-16): the display stays above the keys on a book (its 540 by 800 half
    gives digit keys about 39 px tall), on one body in the left segment; the laptop's 1100 by
    390 half would give 17 px, so there the display goes beside the keys, still one body in
    the top segment. The Tutorials box, open, is in the other segment."""
    size = (1100, 800)
    context, page, _, logs = opened(browser, site[1] + APPS["scientific"], size, feature)
    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    book = feature is BOOK
    wanted = "below" if book else "beside"
    wait(page, lambda: (last_split(logs) or ("",))[:2] == ("one", wanted), "SPLIT", logs)
    segment = (0, 0, 540, 800) if book else (0, 0, 1100, 390)
    split = last_split(logs)
    assert split is not None
    if book:
        assert rect(split[2]) == rect(split[3]) == segment
    else:  # the display's column at the left, the keys at the right, in the top segment
        screen, keys = rect(split[2]), rect(split[3])
        assert screen[0] == 0
        assert screen[0] + screen[2] == keys[0]
        assert keys[0] + keys[2] == 1100
        assert screen[3] == keys[3] == 390
    page.wait_for_timeout(1500)
    found = tappable(page)
    digits = [k for k in found if k[0].strip() in {"1", "2", "3", "4", "5", "6", "7", "8", "9"}]
    assert len(digits) >= 9, found
    assert keys_inside(digits, segment) == digits  # the whole calculator in one segment
    image = shoot(page, f"fold-{posture}-scientific")
    band = (540, 0, 560, 800) if book else (0, 390, 1100, 410)
    assert fold_is_bare(image, band)
    context.close()


@pytest.mark.parametrize("app", list(APPS))
def test_handheld_picked_on_a_book_fold_is_drawn_in_the_left_segment(
    browser: Browser, site: tuple[Path, str], app: str
) -> None:
    """Simon (2026-12-16): "If we have phone mode on an open foldable it should go on one
    screen and leave the other free for a 2nd app". The view named in the address counts as
    picked from the menu."""
    size = (1100, 800)
    url = site[1] + APPS[app] + "/handheld"
    context, page, _, logs = opened(browser, url, size, BOOK)
    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    wait(page, lambda: (last_split(logs) or ("",))[:2] == ("one", "below"), "SPLIT", logs)
    split = last_split(logs)
    assert split is not None
    assert rect(split[2]) == (0, 0, 540, 800)
    page.wait_for_timeout(1500)
    found = tappable(page)
    digits = [k for k in found if k[0].strip() in {"7", "8", "9"}]
    assert digits, found
    assert keys_inside(digits, (0, 0, 540, 800)) == digits
    image = shoot(page, f"fold-book-handheld-{app}")
    assert fold_is_bare(image, (540, 0, 560, 800))
    if app != "scientific":  # its Tutorials box, when open, goes in the other segment
        assert fold_is_bare(image, (560, 0, 1100, 800))  # left free for a second app
    context.close()


def test_the_split_follows_a_fold_with_no_resize(browser: Browser, site: tuple[Path, str]) -> None:
    """A fold that changes the segments but not the window's size (as DevTools emulates it)
    still reaches the app: the page listens to the media features and the posture."""
    size = (1100, 800)
    context, page, cdp, logs = opened(browser, site[1] + APPS["noether"], size)
    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    page.wait_for_timeout(1000)
    assert (last_split(logs) or ("none",))[0] == "none"
    fold(cdp, size, BOOK)
    wait(page, lambda: (last_split(logs) or ("",))[0] == "fold", "the fold", logs, 30)
    fold(cdp, size, None)
    wait(page, lambda: (last_split(logs) or ("",))[0] == "none", "flat again", logs, 30)
    context.close()


@pytest.mark.parametrize(("app", "least"), [("noether", 33), ("cauchy", 40), ("scientific", 23)])
def test_a_phone_on_its_side_splits_with_tall_keys(
    browser: Browser, site: tuple[Path, str], app: str, least: float
) -> None:
    """A Pixel 6's browser tab on its side (915 by 412): the screen at the left, the keys at
    the right as tall as the phone allows. The digit keys were 32, 21 and 19 px tall in Tablet
    view (the Noether, the Cauchy, the Scientific app) and are 34, 42 and 25 px split: the
    Noether's keypad is 11 keys tall and the Scientific app's 10 rows, under its menu bar
    (one body, the bar above it), so 412 px allows no more."""
    size = (915, 412)
    context, page, _, logs = opened(browser, site[1] + APPS[app], size)
    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    wait(page, lambda: (last_split(logs) or ("",))[:2] == ("phone", "beside"), "SPLIT", logs)
    split = last_split(logs)
    assert split is not None
    keys = rect(split[3])
    assert keys[0] >= 915 / 2 - 1  # the right half, or less
    assert keys[3] == 412
    page.wait_for_timeout(1500)
    found = keys_inside(tappable(page), keys)
    digits = [k for k in found if k[0].strip() in {"1", "2", "3", "4", "5", "6", "7", "8", "9"}]
    assert len(digits) >= 9, found
    assert min(k[4] for k in digits) >= least
    shoot(page, f"phone-landscape-{app}")
    context.close()


def test_a_tap_on_a_key_of_a_phone_on_its_side_presses_it(
    browser: Browser, site: tuple[Path, str]
) -> None:
    context = browser.new_context(
        viewport={"width": 915, "height": 412}, has_touch=True, is_mobile=True
    )
    page = context.new_page()
    app = AppPage(page, site[1], view="tablet")
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    app.wait(lambda: any(line.startswith("CASSIM: SPLIT phone") for line in app.logs), "SPLIT")
    page.wait_for_timeout(1000)
    keys = {k[0].strip(): k for k in tappable(page)}
    assert {"7", "8", "enter"} <= set(keys), sorted(keys)
    # The taps go to the page's canvas, through Flutter's hit test, not to the semantics nodes
    page.add_style_tag(
        content="flt-semantics, flt-semantics-host { pointer-events: none !important; }"
    )
    before = len(app.results)
    for name in ("7", "8", "enter"):
        _, x, y, w, h = keys[name]
        page.touchscreen.tap(x + w / 2, y + h / 2)
        page.wait_for_timeout(300)
    app.wait(lambda: len(app.results) > before, "the result")
    assert app.results[-1] == "78"
    context.close()


def test_pseudocode_on_a_phone_on_its_side_still_opens(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """Pseudocode & Python has no keypad and no split; on its side it lays out as before."""
    context = browser.new_context(
        viewport={"width": 915, "height": 412}, has_touch=True, is_mobile=True
    )
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    logs: list[str] = []
    page.on("console", lambda m: logs.append(m.text))
    page.goto(site[1] + "#/app/pseudocode", wait_until="load")
    expect(page.locator("flt-semantics-placeholder")).to_be_attached(timeout=150_000)
    # The workspace is drawn when the screenshot has many colours. Under load that takes longer
    # than a fixed wait (a blank page failed local_ci on 2026-12-18), so look again until then.
    end = time.monotonic() + 60
    while True:
        page.wait_for_timeout(1000)
        image = shoot(page, "phone-landscape-pseudocode")
        colours = image.getcolors(maxcolors=100_000)
        drawn = colours is None or len(colours) > 20
        if drawn or time.monotonic() > end:
            break
    assert drawn  # the workspace is drawn
    assert not [line for line in logs if "Traceback" in line]
    assert not errors
    context.close()
