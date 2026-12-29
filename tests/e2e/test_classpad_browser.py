"""The ClassPad on the testing site: Methods exam-style flows typed into the built app
(FR-CPD-005; SDD-16 slice 8e's gate), the Nspire's (`corpus/flows/exam.yaml`) in the ClassPad's
words: `Define`, `diff`, the integral sign, `approx`, and the distributions' argument order
(the standard deviation before the mean; the trials and probability last). Specialist and
General flows follow when more of the device is built.

With `#/classpad/debug` the app prints each result (`CASSIM: RESULT`) and each G-Solve answer
(`CASSIM: GRAPH`), since the canvas has nothing to read.
"""

from __future__ import annotations

import json
import re
import time
import warnings
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, ViewportSize, expect

from cassim.devices.classpad import lessons

pytestmark = pytest.mark.e2e

ENTRY = "Type an entry, then EXE (Enter)"
# Where the soft keyboard's Line key is in Computer view at 1280 by 800: the keys are drawn, with
# no role or name to find them by. `line_input` fails if the text field does not appear.
VIEWPORT: ViewportSize = {"width": 1280, "height": 800}
LINE_KEY = (552, 555)
FRACTION_KEY = (613, 555)
# Each flow is the entries a student types into Main, in order, and the results the ClassPad
# shows. Checked against the engine; [TBC] on ClassPad Manager for the decimals' digits.
METHODS_FLOWS: dict[str, tuple[tuple[str, str], ...]] = {
    "a quadratic's roots": (("solve(x^2-x-2=0,x)", "{x=-1,x=2}"),),
    "a cubic's analysis": (
        ("Define f(x)=x^3-6x^2+9x", "done"),
        ("solve(f(x)=0,x)", "{x=0,x=3}"),
        ("diff(f(x),x)", "3*x^2-12*x+9"),
        ("solve(diff(f(x),x)=0,x)", "{x=1,x=3}"),
        ("f(1)", "4"),
        ("fMax(f(x),x,0,2)", "{MaxValue=4,x=1}"),
        ("fMin(f(x),x,2,4)", "{MinValue=0,x=3}"),
        ("tanLine(f(x),x,0)", "9*x"),
        ("∫(f(x),x,0,3)", "27/4"),
        ("approx(∫(f(x),x,0,3))", "6.75"),
    ),
    "distributions": (
        ("binomialPDf(2,5,0.3)", "0.3087"),
        ("binomialCDf(0,5,20,0.3)", "0.4163708294"),
        ("binomialCDf(3,5,10,0.5)", "0.568359375"),
        ("normCDf(-1,1,1,0)", "0.6826894921"),
        ('invNormCDf("L",0.975,1,0)', "1.959963985"),
        ('invNormCDf("L",0.9,10,50)', "62.81551566"),
    ),
    "trig and exponentials": (
        ("solve(2sin(x)^2-sin(x)-1=0,x)|0<=x<=2pi", "{x=π/2,x=7*π/6,x=11*π/6}"),
        ("sin(pi/6)", "1/2"),
        ("cos(pi/3)", "1/2"),
        ("ln(@e^3)", "3"),
        ("solve(2^x=7,x)", "{x=ln(7)/ln(2)}"),
        ("solve(@e^(2x)-3@e^x+2=0,x)", "{x=0,x=ln(2)}"),
        ("approx(pi/7)", "0.4487989505"),
    ),
    "ans": (
        ("5+7", "12"),
        ("*2", "24"),  # an operator first works on ans
        ("ans-4", "20"),
        ("ans^2", "400"),
    ),
}


class ClassPadPage:
    """The ClassPad with its debug lines, typed into as a person would."""

    def __init__(self, page: Page, url: str, view: str = "computer") -> None:
        """`view` is named in the address (Tablet is the first view on a large window)."""
        self.page = page
        self.logs: list[str] = []
        page.on(
            "console",
            lambda m: self.logs.append(m.text) if m.text.startswith("CASSIM:") else None,
        )
        page.goto(url + f"#/classpad/debug/{view}", wait_until="load")
        # The app's READY (its document recovered) and the engine's, before any typing
        started = self.wait(
            lambda: "CASSIM: READY" in self.logs and "CASSIM: ENGINE READY" in self.logs, 150
        )
        assert started, f"the ClassPad did not start: {self.logs}"
        page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")

    def line_input(self):
        """Tap the Line key: Main's entry line becomes the text field these flows type into."""
        self.page.mouse.click(*LINE_KEY)
        entry = self.page.get_by_role("textbox", name=ENTRY)
        entry.wait_for(timeout=15000)
        return entry

    def type_2d(self, text: str) -> str:
        """Type into the 2D entry line (a drawing: the page's own keys) and EXE."""
        before = len(self.lines("RESULT"))
        self.page.keyboard.type(text, delay=80)
        self.page.keyboard.press("Enter")
        assert self.wait(lambda: len(self.lines("RESULT")) > before, 120), self.logs
        return self.lines("RESULT")[-1]

    def lines(self, kind: str) -> list[str]:
        prefix = f"CASSIM: {kind} "
        return [line.removeprefix(prefix) for line in self.logs if line.startswith(prefix)]

    def wait(self, done, seconds: float = 30) -> bool:
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            self.page.wait_for_timeout(100)
        return done()

    def type_into(self, field, text: str, kind: str, *, tries: int = 3) -> str:
        """Type `text` and Enter until the app prints a new `kind` line: on a loaded machine
        Flutter web can drop typed keys, and a person would type the line again."""
        for _ in range(tries):
            before = len(self.lines(kind))
            field.click()
            self.page.keyboard.press("Control+a")
            self.page.keyboard.type(text)
            self.page.keyboard.press("Enter")
            arrived = self.wait(lambda b=before: len(self.lines(kind)) > b)
            if not arrived and kind == "RESULT" and not field.input_value():
                # Main took the line (it cleared) and is still calculating: typing it again
                # would run it twice (`*2` on ans), so wait for its answer instead
                arrived = self.wait(lambda b=before: len(self.lines(kind)) > b, 120)
            if arrived:
                return self.lines(kind)[-1]
        msg = f"no {kind} line for {text!r}: {self.logs}"
        raise AssertionError(msg)


def test_methods_flows_in_main(browser: Browser, site) -> None:
    """FR-CPD-005, FR-PROF-013: the ClassPad opens on the testing site and Main calculates the
    Methods flows, typed as a student would."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ClassPadPage(page, site[1])
        entry = app.line_input()
        for flow, steps in METHODS_FLOWS.items():
            for text, expected in steps:
                assert app.type_into(entry, text, "RESULT") == expected, f"{flow}: {text}"
    finally:
        page.close()


def test_the_2d_entry_line_takes_the_computers_keys(browser: Browser, site) -> None:
    """FR-DEV-001, FR-CALC-004: Main starts with template input, a drawing with no text field;
    typed keys reach it, `/` between numbers is kept as typed, and Enter is EXE."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ClassPadPage(page, site[1])
        assert page.get_by_role("textbox", name=ENTRY).count() == 0
        assert app.type_2d("7*6") == "42"
        assert app.type_2d("1/4+1/4") == "1/2"
        assert app.type_2d("ans+1") == "3/2"
        assert app.type_2d("+1") == "5/2"  # an operator first works on ans
        # Tab does nothing, as on the ClassPad (check 2, K21), and stays the page's: the keys
        # after it still reach the entry line (it moved the browser's focus: Simon, 2026-12-04)
        shown = ""
        for _ in range(3):  # a loaded machine can lose the click on the key: 14, not 1/4
            page.mouse.click(*FRACTION_KEY)
            page.wait_for_timeout(300)
            page.keyboard.type("1", delay=80)
            page.keyboard.press("Tab")
            page.keyboard.press("ArrowDown")
            shown = app.type_2d("4")
            if shown != "14":
                break
        assert shown == "1/4"
        assert app.type_2d("7*6") == "42"
    finally:
        page.close()


def test_tab_stays_the_calculators_in_handheld_view(browser: Browser, site) -> None:
    """FR-DEV-001: in Handheld view on a computer, Tab does not take the keys away from the
    entry line (on a page without the site's key script it did: Simon, 2026-12-04)."""
    page = browser.new_page(viewport={"width": 430, "height": 900})
    try:
        app = ClassPadPage(page, site[1], "handheld")
        page.keyboard.type("1", delay=80)
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        assert app.type_2d("2") == "12"
        assert app.type_2d("7*6") == "42"
    finally:
        page.close()


def test_a_cubics_turning_points_by_g_solve(browser: Browser, site) -> None:
    """FR-CPD-005, FR-CALC-004: Graph & Table draws the cubic typed into the Graph Editor's 2D
    line, and G-Solve (Analysis, the graph window's menu) finds its maximum and minimum."""
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ClassPadPage(page, site[1])
        page.get_by_role("button", name="Graph & Table").click()
        before = len(app.lines("DEFINED"))
        # The editor is active, so y1 takes the keys. Playwright's typed `^` arrives as the 6
        # key without Shift, so the caret is pressed as a person does
        page.keyboard.type("x", delay=80)
        page.keyboard.press("Shift+Digit6")
        page.keyboard.type("3-3x", delay=80)
        page.keyboard.press("Enter")
        assert app.wait(lambda: len(app.lines("DEFINED")) > before), app.logs
        assert app.lines("DEFINED")[-1] == "y1 ok"  # compiled: it is drawn
        draw = page.get_by_role("button", name="Draw", exact=True)
        draw.click()  # the graph is active
        # Three times (2026-12) the menu never came. The third time the editor was still the
        # active window, as if the click was lost: it is clicked again, and a warning says so
        menu = page.get_by_role("button", name="Analysis")
        if not app.wait(lambda: menu.count() > 0, 10):
            labels = "(all) => all.map((b) => b.getAttribute('aria-label') || b.innerText)"
            there = ", ".join(page.get_by_role("button").evaluate_all(labels))
            warnings.warn(f"Draw did nothing: {app.logs[-6:]} {there}", stacklevel=1)
            draw.click()
            assert app.wait(lambda: menu.count() > 0), (app.logs, there)
        for item, expected in (("Max", "xc=-1   yc=2"), ("Min", "xc=1   yc=-2")):
            before = len(app.lines("GRAPH"))
            page.get_by_role("button", name="Analysis").click()
            page.get_by_role("button", name="G-Solve").hover()  # a submenu opens on hover
            # the toolbar's second page has Max and Min buttons too: the submenu's is the last
            page.get_by_role("button", name=item, exact=True).last.click()
            assert app.wait(lambda b=before: len(app.lines("GRAPH")) > b), app.logs
            assert app.lines("GRAPH")[-1] == expected, item
    finally:
        page.close()


def test_tutorials_list_the_lessons_and_import_a_tutorial(
    browser: Browser, site, tmp_path: Path
) -> None:
    """FR-TUT-011, FR-TUT-012: the built-in lessons, data files in the build, are listed,
    and a tutorial file picked with the panel's Import tutorial… joins them (decision 0050)."""
    count = len(lessons.LESSONS)
    file = tmp_path / "adding.c.cassim"
    file.write_text(
        json.dumps({
            "format": "cassim-tutorial", "version": 1, "device": "classpad",
            "lessons": [{
                "id": "adding", "title": "Adding", "category": "Getting started",
                "course": ["methods"], "problem": "Work out 1+1.",
                "steps": [{"say": "Type 1+1.", "do": [{"type": "1+1"}], "done": {"entry": "1+1"}}],
                "challenge": {"problem": "Work out 2+2.", "check": "ans=4",
                              "answer": [{"type": "2+2"}, {"key": "EXE"}]},
            }],
        }),
        encoding="utf-8",
    )  # fmt: skip
    page = browser.new_page(viewport=VIEWPORT)
    try:
        app = ClassPadPage(page, site[1])
        page.get_by_role("button", name=re.compile("^CASSim")).first.click()
        page.get_by_role("button", name=re.compile(r"^Tutorials, (on|off)$")).click()
        expect(page.get_by_text(f"0 of {count} done")).to_be_attached(timeout=30000)
        page.get_by_role("button", name="More").click()
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Import tutorial…").click()  # a Flet menu's item
        chooser.value.set_files(file)
        expect(page.get_by_text(f"0 of {count + 1} done")).to_be_attached(timeout=30000)
        assert app.logs  # the app is still running
    finally:
        page.close()
