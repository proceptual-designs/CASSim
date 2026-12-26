# Requirements traced here: FR-TUT-001, FR-TUT-003, FR-TUT-007
"""The Scientific calculator on the testing site: its keys by the computer's keyboard and by the
mouse, the menus in the title on its skin, and a tutorial lesson taken a step at a time.

With `#/scientific/debug` the app prints what shows whenever it changes (`CASSIM: SCI
model=... view=... step=... answer=...`), since the page is a drawing with nothing to read.
"""

from __future__ import annotations

import re
import time

import pytest
from playwright.sync_api import Browser, Page, ViewportSize

pytestmark = pytest.mark.e2e

VIEWPORT: ViewportSize = {"width": 1500, "height": 900}


class ScientificPage:
    """The Scientific app with its debug lines, used as a person would."""

    def __init__(self, page: Page, url: str) -> None:
        self.page = page
        self.logs: list[str] = []
        page.on(
            "console",
            lambda m: self.logs.append(m.text) if m.text.startswith("CASSIM:") else None,
        )
        page.goto(url + "#/scientific/debug", wait_until="load")
        assert self.wait(lambda: "CASSIM: READY" in self.logs, 150), self.logs
        # Flutter draws its named controls only once something asks for them
        page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
        assert self.wait(lambda: self.key("Equals").count() == 1), "the keys have no names"

    def wait(self, done, seconds: float = 30) -> bool:
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            self.page.wait_for_timeout(100)
        return done()

    def shown(self) -> dict[str, str]:
        """The last debug line: the model, the view, the lesson's step and the answer."""
        lines = [line for line in self.logs if line.startswith("CASSIM: SCI ")]
        if not lines:
            return {}
        head, _, answer = lines[-1].removeprefix("CASSIM: SCI ").partition(" answer=")
        return {**dict(part.split("=", 1) for part in head.split()), "answer": answer}

    def key(self, name: str):
        """A key on the calculator, by the start of its name ("Equals", "Square", "9")."""
        return self.page.get_by_role("button", name=re.compile(rf"^{re.escape(name)} "))

    def until(self, field: str, value: str, seconds: float = 30) -> bool:
        return self.wait(lambda: self.shown().get(field) == value, seconds)


def test_the_keys_work_by_keyboard_and_by_mouse(browser: Browser, site) -> None:
    """Typed keys reach the calculator, and so does a click on a drawn key."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ScientificPage(page, site[1])
        page.keyboard.type("2+3", delay=80)
        page.keyboard.press("Enter")
        assert app.until("answer", "5"), app.logs
        app.key("9 (keyboard: 9)").click()
        app.key("Square (keyboard: q)").click()
        app.key("Equals").click()
        assert app.until("answer", "81"), app.logs
    finally:
        page.close()


def test_the_titles_menus_open_and_choose_a_calculator(browser: Browser, site) -> None:
    """The model's name in the title on the skin is a menu of the calculators, and "CASSim"
    there is the CASSim menu; the calculator still takes keys after each."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ScientificPage(page, site[1])
        page.keyboard.type("1", delay=80)  # anything, so there is a first debug line
        assert app.wait(lambda: bool(app.shown())), app.logs
        before = app.shown()["model"]
        page.get_by_role("button", name=re.compile("^Calculator keys: choose a calculator")).click()
        # A Flet menu's items are buttons; each calculator's says whether it is the one showing
        items = page.get_by_role("button", name=re.compile(r", (on|off)$"))
        assert app.wait(lambda: items.count() >= 4), "the calculators' menu did not open"
        names = [
            items.nth(i).get_attribute("aria-label") or items.nth(i).inner_text()
            for i in range(items.count())
        ]
        assert sum(", on" in name for name in names) == 1, names  # ● by the one showing
        items.nth(next(i for i, name in enumerate(names) if "SX-II" in name)).click()
        assert app.wait(lambda: app.shown().get("model") not in ("", before, None)), app.logs
        page.get_by_role("button", name=re.compile("^The CASSim menu")).click()
        appearance = page.get_by_role("button", name=re.compile("^Appearance"))
        assert app.wait(lambda: appearance.count() == 1), "no CASSim menu"
        page.keyboard.press("Escape")
        assert app.wait(lambda: appearance.count() == 0)
        page.keyboard.press("o")  # ON: a fresh line on the new calculator
        page.keyboard.type("7*6", delay=80)
        page.keyboard.press("Enter")
        assert app.until("answer", "42"), app.logs
    finally:
        page.close()


def test_a_lesson_takes_the_right_keys_a_step_at_a_time(browser: Browser, site) -> None:
    """FR-TUT-001, FR-TUT-003: Guide me waits for the step's keys; another key does not
    move it on."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ScientificPage(page, site[1])
        page.get_by_role("button", name=re.compile("Start lesson")).click()
        assert app.until("step", "0"), app.logs  # Resetting the calculator: SHIFT 9 first
        page.keyboard.press("5")  # not the step's key
        page.wait_for_timeout(500)
        assert app.shown()["step"] == "0"
        app.key("Shift").click()
        app.key("9 (keyboard: 9)").click()
        assert app.until("step", "1"), app.logs
        page.keyboard.press("3")  # All
        assert app.until("step", "2"), app.logs
    finally:
        page.close()


# Keys whose faces the default font lacks, a few from each family of layouts: the layout's name
# in the calculators' menu and its id, then each key's spoken name and face.
UNUSUAL_KEYS = (
    ("fx-82", "fx82", (("Exact or decimal", "S⇔D"), ("Reciprocal", "x⁻¹"))),
    ("SX-II", "sx2", (("Fraction or decimal", "F↔D"), ("Power", "xʸ"))),
    ("TI-30X", "ti30xs", (("Toggle the answer", "◂▸"), ("Store", "sto▸"), ("Ten to", "×10ⁿ"))),
)


def test_the_key_press_history_draws_unusual_keys(browser: Browser, site) -> None:
    """FR-FX-UI-005: in Computer view each key pressed shows in the key press history, read by
    its name (NFR-USE-002), and drawing its face fetches no font the site lacks. The fx-82's S⇔D
    drew as S▯D there: the browser went for a Chinese font, for ⇔, that the site does not ship
    (Simon, 2026-12-16)."""
    page = browser.new_page(viewport=VIEWPORT)
    failed: list[str] = []
    page.on(
        "response",
        lambda r: failed.append(r.url) if r.status >= 400 and "/fonts/" in r.url else None,
    )

    def chips(name: str) -> int:
        """The things on the page that a screen reader reads as `name` and are not the keypad's
        keys (buttons): the history's chips."""
        return page.evaluate(
            """(name) => [...document.querySelectorAll("flt-semantics")].filter(
                (n) => n.getAttribute("role") !== "button"
                    && !n.querySelector("flt-semantics")
                    && ((n.getAttribute("aria-label") || "").trim() === name
                        || n.textContent.trim() === name)
            ).length""",
            name,
        )

    try:
        app = ScientificPage(page, site[1])
        menu = re.compile("^Calculator keys: choose a calculator")
        for model, layout_id, keys in UNUSUAL_KEYS:
            if layout_id != "fx82":  # the first calculator shown
                page.get_by_role("button", name=menu).click()
                item = page.get_by_role("button", name=re.compile(rf"{model}.*, off$"))
                assert app.wait(lambda item=item: item.count() == 1), f"{model} not in the menu"
                item.click()
                assert app.until("model", layout_id), app.logs
            before = set(failed)  # the start asks for none either (checked at the end)
            shown = {name: chips(name) for name, _ in keys}
            for name, face in keys:
                key = page.get_by_role("button", name=re.compile(rf"^{re.escape(name)}\b"))
                key.first.click()
                page.mouse.move(5, VIEWPORT["height"] - 5)  # away, so its tooltip goes
                assert app.wait(lambda name=name, shown=shown: chips(name) > shown[name]), (
                    f"{model} {face}: no chip"
                )
            page.wait_for_timeout(1500)  # a missing glyph's font is fetched after the frame
            assert set(failed) - before == set(), f"{model}: fonts the site lacks"
            for name, face in keys:  # still there once any tooltip has gone: it was the chip
                assert chips(name) > shown[name], f"{model} {face}: no chip"
        assert failed == [], "fonts the site lacks, at start"
    finally:
        page.close()


def test_the_settings_dialog_fetches_no_font_the_site_lacks(browser: Browser, site) -> None:
    """FR-PWA-002: Computer view with CASSim > Settings open asked for a Noto Sans KR slice the
    site did not ship (beta, desktop Chromium, 2026-12-17)."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    failed: list[str] = []
    page.on(
        "response",
        lambda r: failed.append(r.url) if r.status >= 400 and "/fonts/" in r.url else None,
    )
    try:
        app = ScientificPage(page, site[1])
        page.get_by_role("button", name=re.compile("^CASSim")).first.click()
        item = page.get_by_role("button", name=re.compile("^Settings"))
        assert app.wait(lambda: item.count() >= 1), "no Settings in the CASSim menu"
        item.first.click()
        done = page.get_by_role("button", name="Apply")
        assert app.wait(lambda: done.count() >= 1), "the Settings dialog did not open"
        page.wait_for_timeout(2500)  # a missing glyph's font is fetched after the frame
        assert failed == [], "fonts the site lacks"
    finally:
        page.close()


PHONE: ViewportSize = {"width": 412, "height": 915}


def test_a_lesson_on_a_phone_is_in_the_box_over_the_calculator(browser: Browser, site) -> None:
    """FR-TUT-001, FR-TUT-007 (SDD-14 section 7): on a phone, by touch, the lessons are in the
    box over the calculator. SHIFT is under it, so Show the key tucks the box; a key pressed
    moves the lesson on, and the tab brings the box back at the next step."""
    context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    try:
        app = ScientificPage(page, site[1])
        page.get_by_role("button", name=re.compile("^CASSim")).first.tap()
        tutorials = page.get_by_role("button", name=re.compile("^Tutorials"))
        assert app.wait(lambda: tutorials.count() >= 1), "no CASSim menu"
        tutorials.first.tap()
        start = page.get_by_role("button", name=re.compile("Start lesson"))
        assert app.wait(lambda: start.count() == 1), "the box did not open"
        start.tap()
        assert app.until("step", "0"), app.logs
        assert app.shown()["view"] == "handheld"
        show_key = page.get_by_role("button", name=re.compile("^Show the key"))
        assert app.wait(lambda: show_key.count() == 1), "SHIFT is under the box"
        show_key.tap()
        tab = page.get_by_role("button", name=re.compile("^Show the lesson"))
        assert app.wait(lambda: tab.count() == 1), "no tab"
        app.key("Shift").tap()
        app.key("9 (keyboard: 9)").tap()
        assert app.until("step", "1"), app.logs
        assert app.wait(lambda: tab.count() == 1), "the box came back by itself"
        tab.tap()
        skip = page.get_by_role("button", name=re.compile("^Skip step"))
        assert app.wait(lambda: skip.count() == 1), "the tab did not bring the box back"
        app.key("3").tap()  # All, under no box: the box tucks again and the lesson goes on
        assert app.until("step", "2"), app.logs
    finally:
        context.close()
