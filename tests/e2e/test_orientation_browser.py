# Requirements traced here: FR-DEV-004, FR-DEV-003
"""The page's orientation lock (decision 0054, `ORIENTATION_SCRIPT` in tools/publish.py).

On a phone the installed app and a fullscreen tab are locked upright unless "Turn with the phone"
is on; a browser tab, a tablet and a computer are never locked; a foldable is locked folded and
unlocked unfolded. Only the script runs here, on a page of its own, with the browser's screen
size, display mode and `screen.orientation` replaced, so no site is built and no Python loads.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Browser, Page
from tools import publish

pytestmark = pytest.mark.e2e

ORIGIN = "http://cassim.test/"
PIXEL = (412, 915)  # a Pixel 6 upright, in CSS px
UNFOLDED = (884, 1104)  # a Pixel Fold open: a tablet
TABLET = (800, 1280)

# Stands in for the browser before the script runs: the screen's size, the display mode and the
# orientation lock are the test's to set, and every lock and unlock is recorded.
STUBS = """(() => {
  window.test = {screen: {w: 412, h: 915}, mode: "browser", calls: [], refuse: false};
  for (const side of ["width", "height"]) {
    Object.defineProperty(screen, side, {get: () => test.screen[side === "width" ? "w" : "h"]});
  }
  const real = window.matchMedia.bind(window);
  window.matchMedia = (query) => {
    const m = /display-mode: ([a-z-]+)/.exec(query);
    return m ? {matches: m[1] === test.mode} : real(query);
  };
  const orientation = {
    lock: (how) => {
      test.calls.push("lock " + how);
      return test.refuse ? Promise.reject(new Error("NotSupportedError")) : Promise.resolve();
    },
    unlock: () => { test.calls.push("unlock"); },
  };
  Object.defineProperty(screen, "orientation", {get: () => orientation});
  let saved = null;
  try { saved = sessionStorage.getItem("test-start"); } catch (e) {}  // about:blank has none
  if (saved) Object.assign(test, JSON.parse(saved));
})()"""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context()
    page = context.new_page()
    page.add_init_script(STUBS)
    html = f"<!DOCTYPE html><html><body><script>{publish.ORIENTATION_SCRIPT}</script></body></html>"
    page.route(ORIGIN, lambda route: route.fulfill(body=html, content_type="text/html"))
    yield page
    context.close()


def start(page: Page, size: tuple[int, int], mode: str, *, turn: str | None = None) -> None:
    """Open the page as `mode` ("browser", "standalone", "fullscreen") on a screen of `size`,
    with "Turn with the phone" as the page last heard it (None: never)."""
    page.goto("about:blank")
    page.goto(ORIGIN)  # the origin's storage, before the script's run counts
    page.evaluate(
        """([w, h, mode, turn]) => {
          sessionStorage.setItem("test-start", JSON.stringify({screen: {w, h}, mode}));
          if (turn === null) localStorage.removeItem("cassim-turn-with-phone");
          else localStorage.setItem("cassim-turn-with-phone", turn);
        }""",
        [size[0], size[1], mode, turn],
    )
    page.reload()


def calls(page: Page) -> list[str]:
    return page.evaluate("test.calls")


def resize(page: Page, size: tuple[int, int], **changes: Any) -> None:
    page.evaluate(
        """([w, h, changes]) => {
          test.screen = {w, h};
          Object.assign(test, changes);
          window.dispatchEvent(new Event("resize"));
        }""",
        [size[0], size[1], changes],
    )
    page.wait_for_timeout(50)  # a refused lock settles


@pytest.mark.parametrize("mode", ["standalone", "fullscreen"])
def test_a_phones_installed_app_is_upright_from_the_start(page: Page, mode: str) -> None:
    start(page, PIXEL, mode)
    assert calls(page) == ["lock portrait"]
    resize(page, (PIXEL[1], PIXEL[0]))  # turned anyway (before the lock took): no second lock
    assert calls(page) == ["lock portrait"]


def test_a_browser_tab_is_never_locked(page: Page) -> None:
    """A tab cannot be locked: it turns, and the app shows Tablet view on its side."""
    start(page, PIXEL, "browser")
    resize(page, (PIXEL[1], PIXEL[0]))
    assert calls(page) == []


def test_a_tab_made_fullscreen_is_locked_and_unlocked_when_it_leaves(page: Page) -> None:
    start(page, PIXEL, "browser")
    resize(page, PIXEL, mode="fullscreen")
    assert calls(page) == ["lock portrait"]
    resize(page, PIXEL, mode="browser")
    assert calls(page) == ["lock portrait", "unlock"]


@pytest.mark.parametrize("size", [TABLET, (TABLET[1], TABLET[0]), (1920, 1080)])
def test_tablets_and_computers_are_never_locked(page: Page, size: tuple[int, int]) -> None:
    start(page, size, "standalone")
    assert calls(page) == []


def test_turn_with_the_phone_unlocks_at_once_and_is_remembered(page: Page) -> None:
    start(page, PIXEL, "standalone")
    page.evaluate("window.cassimOrientation.setTurn(true)")  # the app's message
    assert calls(page) == ["lock portrait", "unlock"]
    assert page.evaluate("localStorage.getItem('cassim-turn-with-phone')") == "on"
    page.reload()  # the next start: not locked, before the app has said anything
    assert calls(page) == []
    page.evaluate("window.cassimOrientation.setTurn(false)")
    assert calls(page) == ["lock portrait"]


def test_a_foldable_is_locked_folded_and_free_unfolded(page: Page) -> None:
    start(page, PIXEL, "standalone")
    resize(page, UNFOLDED)
    assert calls(page) == ["lock portrait", "unlock"]
    resize(page, (UNFOLDED[1], UNFOLDED[0]))  # an unfolded one turns like a tablet
    resize(page, PIXEL)  # folded again
    assert calls(page) == ["lock portrait", "unlock", "lock portrait"]


def test_a_refused_lock_is_silent_and_tried_again(page: Page) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    start(page, PIXEL, "browser")
    resize(page, PIXEL, mode="standalone", refuse=True)
    resize(page, (PIXEL[1], PIXEL[0]))
    assert calls(page) == ["lock portrait", "lock portrait"]
    assert errors == []
