# Requirements traced here: FR-NOTE-001
"""A Notes page in the built site, typed on a computer's keyboard and on a phone's: a hidden text
box takes what is typed, and the page does the rest (emulator check 6 run 14, CD1 to CD10)."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e


class NotesPage(AppPage):
    """A new Notes page. The app logs its cursor and text when they change."""

    def __init__(self, page: Page, url: str, view: str = "computer") -> None:
        super().__init__(page, url, view)
        self.wait(lambda: "CASSIM: ENGINE READY" in self.logs, "ENGINE READY")
        self.press("ctrl+i")
        self.press("6")
        self.shows("0:0 ''")

    @property
    def notes(self) -> str:
        lines = [line for line in self.logs if line.startswith("CASSIM: NOTES ")]
        return lines[-1].removeprefix("CASSIM: NOTES ") if lines else ""

    def shows(self, wanted: str) -> None:
        self.wait(lambda: self.notes == wanted, wanted, seconds=20)

    def has_keyboard(self) -> None:
        """Wait until the hidden box has the keyboard. Playwright types `(` or `D` without Shift,
        which only a text box takes as it is."""
        inner = """() => { let at = document.activeElement;
            while (at && at.shadowRoot) at = at.shadowRoot.activeElement;
            return !!at && ["TEXTAREA", "INPUT"].includes(at.tagName); }"""
        self.wait(lambda: bool(self.page.evaluate(inner)), "the hidden box", seconds=20)

    def type(self, text: str) -> None:
        self.page.keyboard.type(text, delay=20)  # characters, faster than anyone types


def test_a_page_typed_on_a_computers_keyboard(browser: Browser, site: tuple[Path, str]) -> None:
    app = NotesPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1])
    app.page.keyboard.press("Shift+D")  # at once: before the hidden box has the keyboard, or after
    app.page.keyboard.type("on't", delay=20)
    app.has_keyboard()
    app.type(" stop, café. ")
    shown = "Don't stop, café. "
    app.shows(f"0:18 {shown!r}")
    app.press("ctrl+m")
    app.type("(1/2+3)*2")  # no wait: nothing changes hands
    app.press("Enter")
    app.type("7*8")
    app.press("Enter")
    app.press("Escape")
    app.type("ok")
    app.shows(f"4:2 {shown!r}[(1/2+3)*2 ▶ 7]'\\n'[7*8 ▶ 56]'ok'")

    app.press("Left")
    app.press("Left")
    app.press("Backspace")  # the answer first, and into the box
    app.shows(f"3:3 {shown!r}[(1/2+3)*2 ▶ 7]'\\n'[7*8]'ok'")
    app.press("Backspace")
    app.type("9")
    app.press("Enter")
    app.shows(f"4:0 {shown!r}[(1/2+3)*2 ▶ 7]'\\n'[7*9 ▶ 63]'ok'")
    app.page.keyboard.press("Control+z")
    app.page.keyboard.press("Control+z")
    app.shows(f"3:2 {shown!r}[(1/2+3)*2 ▶ 7]'\\n'[7*]'ok'")
    app.page.close()


def test_typing_while_answers_come_loses_nothing(browser: Browser, site: tuple[Path, str]) -> None:
    app = NotesPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1], "handheld")
    app.has_keyboard()
    app.press("ctrl+m")
    lines = ["expand((x+y)*(x-y))", "12345678*87654321", "factor(2*x+4*x*y)", "1/2+1/3"] * 2
    for line in lines:
        app.type(line)
        app.page.keyboard.press("Enter")
    app.type("done")
    app.wait(lambda: app.notes.endswith("[done]''"), "the last box", seconds=40)
    app.wait(lambda: app.notes.count("▶") == len(lines), "the answers", seconds=40)
    for line in lines:
        assert f"[{line} ▶" in app.notes
    app.page.close()


def test_a_phones_keyboard_types_after_a_tap(browser: Browser, site: tuple[Path, str]) -> None:
    context = browser.new_context(viewport={"width": 1100, "height": 700}, has_touch=True)
    app = NotesPage(context.new_page(), site[1])
    app.page.touchscreen.tap(700, 200)
    app.page.wait_for_timeout(800)
    for text in ("The answer ", "is"):  # as such a keyboard does: text, and no key events
        app.page.keyboard.insert_text(text)
        app.page.wait_for_timeout(100)
    app.shows("0:13 'The answer is'")
    context.close()


def test_the_first_press_on_a_dialog_over_the_page(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """It takes the keyboard from the page's hidden box, and must still count. The list's signs are
    drawn with fonts the site ships (conftest's check)."""
    app = NotesPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1], "handheld")
    app.has_keyboard()
    app.type("2 ")
    app.press("ctrl+m")
    app.type("2*3")
    app.press("Enter")
    app.press("Escape")
    app.shows("2:0 '2 '[2*3 ▶ 6]''")
    app.press("Left")
    app.press("Left")
    app.shows("1:0 '2 '[2*3 ▶ 6]''")  # the start of the answer
    app.page.mouse.click(438, 62, button="right")  # on the maths
    app.page.wait_for_timeout(1000)
    app.page.keyboard.press("8")  # Math box attributes
    app.page.wait_for_timeout(1000)
    app.page.mouse.click(600, 122)  # Insert symbol
    app.page.wait_for_timeout(1000)
    app.page.keyboard.press("ArrowDown")
    app.page.keyboard.press("Enter")
    app.page.wait_for_timeout(500)
    app.page.mouse.click(599, 195)  # OK
    app.wait(lambda: "[2*3 = 6]" in app.notes, "the sign chosen", seconds=20)
    app.page.close()
