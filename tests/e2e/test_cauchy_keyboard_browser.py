"""The Cauchy's soft keyboard by the keys in the published site (SDD-15 section 8.8).

FR-DEV-003, NFR-PORT-003: where the keys have room by them, the Keyboard key goes round three
states, closed, on the screen and by the keys, and by the keys the soft keyboard is beside
the screen, not over it: above the keys in Tablet view, at their left on a tabletop fold, with
nothing over the fold. On a phone on its side it keeps two states, closed and on the screen,
and the keys keep their size (Simon, 2026-12-16). `CASSIM_SHOTS` names a folder for
screenshots of each state.
"""

from __future__ import annotations

import base64
import io
import os
import re
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import Browser, CDPSession, Page
from test_fold_browser import LAPTOP, fold_is_bare, last_split, opened, rect, wait

pytestmark = pytest.mark.e2e

# Every tappable semantics node, its whole text (a key's label and its tooltip), and its place
NODES = """() => [...document.querySelectorAll('flt-semantics')]
  .filter(n => n.hasAttribute('flt-tappable') || n.getAttribute('role') === 'button')
  .map(n => { const r = n.getBoundingClientRect();
              return [n.textContent, n.getAttribute('aria-label') || '', r.x, r.y, r.width,
                      r.height]; })
  .filter(k => k[4] > 0 && k[5] > 0)"""
STATE = re.compile(r"CASSIM: KEYBOARD (.+)")


def nodes(page: Page) -> list[list]:
    # semantics on (the placeholder goes once they are)
    page.evaluate("() => document.querySelector('flt-semantics-placeholder')?.click()")
    page.wait_for_timeout(1500)
    return page.evaluate(NODES)


def find(found: list[list], text: str) -> list:
    """The smallest node whose text or label has `text`."""
    matches = [n for n in found if text in n[0] or text in n[1]]
    assert matches, [n[:2] for n in found]
    return min(matches, key=lambda n: n[4] * n[5])


def has(found: list[list], text: str) -> bool:
    return any(text in n[0] or text in n[1] for n in found)


def state(logs: list[str]) -> str:
    found = [m.group(1) for line in logs if (m := STATE.match(line))]
    return found[-1] if found else ""


def press_keyboard(page: Page, logs: list[str], wanted: str) -> list[list]:
    key = find(nodes(page), "Keyboard")
    page.mouse.click(key[2] + key[4] / 2, key[3] + key[5] / 2)
    wait(page, lambda: state(logs) == wanted, wanted, logs, 30)
    page.wait_for_timeout(1500)
    return nodes(page)


def shot(cdp: CDPSession, name: str) -> Image.Image:
    """A screenshot through the DevTools protocol: Playwright's own `page.screenshot` puts its
    viewport back for it, which drops an emulated fold (measured: one segment after it, and
    the fold given again did not come back)."""
    data = base64.b64decode(cdp.send("Page.captureScreenshot", {"format": "png"})["data"])
    shots = os.environ.get("CASSIM_SHOTS")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        (Path(shots) / f"{name}.png").write_bytes(data)
    return Image.open(io.BytesIO(data)).convert("RGB")


CASES = {
    # name: window, fold, where the keyboard goes by the keys ("" for nowhere: two states)
    "tablet": ((1280, 800), None, "above the keys"),
    "phone-side": ((915, 412), None, ""),
    "tabletop": ((1100, 800), LAPTOP, "beside the keys"),
}


@pytest.mark.parametrize("case", list(CASES))
def test_the_keyboard_key_goes_round_its_states(
    browser: Browser, site: tuple[Path, str], case: str
) -> None:
    size, feature, by_keys = CASES[case]
    context, page, cdp, logs = opened(browser, site[1] + "#/classpad/debug", size, feature)
    fonts: list[str] = []  # FR-PWA-002: a font the site lacks (a phone on its side, 2026-12-17)
    page.on(
        "response",
        lambda r: fonts.append(r.url) if r.status >= 400 and "/fonts/" in r.url else None,
    )

    def snap(name: str) -> Image.Image:
        return shot(cdp, f"cauchy-keyboard-{case}-{name}")

    wait(page, lambda: "CASSIM: READY" in logs, "READY", logs)
    if feature is not None:
        wait(page, lambda: (last_split(logs) or ("",))[0] == "fold", "SPLIT", logs)
    page.wait_for_timeout(2000)
    found = nodes(page)
    if has(found, "Math1"):  # it starts open: close it
        if by_keys:
            found = press_keyboard(page, logs, by_keys)
        found = press_keyboard(page, logs, "closed")
    assert not has(found, "Math1")
    closed_key = find(found, "Keyboard")
    snap("1-closed")
    found = press_keyboard(page, logs, "on the screen")
    on_screen = find(found, "Math1")
    snap("2-on-the-screen")
    if not by_keys:  # two states: the next press closes it, and the keys keep their size
        key = find(found, "Keyboard")
        assert abs(key[5] - closed_key[5]) <= 1
        assert key[5] >= 30  # about 34 px on a 915x412 phone (26 by the keys, before)
        found = press_keyboard(page, logs, "closed")
        assert not has(found, "Math1")
        assert fonts == [], "fonts the site lacks"
        context.close()
        return
    found = press_keyboard(page, logs, by_keys)
    tab = find(found, "Math1")
    image = snap(f"3-{by_keys.replace(' ', '-')}")
    key = find(found, "Keyboard")
    if by_keys == "above the keys":  # in the keys' column, above the Keyboard key
        assert tab[2] >= key[2] - 2
        assert tab[3] + tab[5] <= key[3]
        assert tab[2] > on_screen[2] + 100  # off the screen, at its right
    else:  # under the fold, at the keys' left
        split = last_split(logs)
        assert split is not None
        keys = rect(split[3])
        assert tab[3] >= keys[1]
        assert tab[2] < key[2]
        assert fold_is_bare(image, (0, 390, 1100, 410))
    found = press_keyboard(page, logs, "closed")
    assert not has(found, "Math1")
    assert fonts == [], "fonts the site lacks"
    context.close()
