# Requirements traced here: FR-NOTE-001
"""A Notes page in the built site, typed on a computer's keyboard: each text box takes its own
typing, and the page does what goes across them (emulator check 6 run 14, CD3, CD8, CD10)."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e


def test_math_boxes_are_typed_changed_and_taken_away(
    browser: Browser, site: tuple[Path, str]
) -> None:
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")

    def notes() -> str:
        lines = [line for line in app.logs if line.startswith("CASSIM: NOTES ")]
        return lines[-1].removeprefix("CASSIM: NOTES ") if lines else ""

    def shows(wanted: str) -> None:
        app.wait(lambda: notes() == wanted, wanted, seconds=20)
        app.page.wait_for_timeout(400)  # the box with the cursor has the keyboard by now

    def type_text(text: str) -> None:  # a real text box: characters, not the keys
        app.page.keyboard.type(text, delay=30)

    app.press("ctrl+i")
    app.press("6")
    shows("0:0 ''")
    type_text("before after")
    shows("0:12 'before after'")
    for _ in range(5):
        app.press("Left")
    shows("0:7 'before after'")
    app.press("ctrl+m")
    shows("1:0 'before '[]'after'")
    type_text("2+3")
    shows("1:3 'before '[2+3]'after'")
    app.press("Enter")
    shows("2:0 'before '[2+3 ▶ 5]'after'")  # no new box: text goes on after this one

    app.press("Backspace")  # the answer first, and into the box
    shows("1:3 'before '[2+3]'after'")
    app.press("Backspace")
    type_text("4")
    shows("1:3 'before '[2+4]'after'")
    app.press("Enter")
    shows("2:0 'before '[2+4 ▶ 6]'after'")
    type_text("x")  # at the cursor, before the text
    shows("2:1 'before '[2+4 ▶ 6]'xafter'")
    app.press("Backspace")  # one press takes only what was typed
    shows("2:0 'before '[2+4 ▶ 6]'after'")
    app.page.close()
