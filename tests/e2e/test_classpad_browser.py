"""The ClassPad on the testing site: a Methods exam-style flow typed into the built app
(FR-CPD-005; SDD-16 slice 8e's gate). Specialist and General flows follow when more of the
device is built.

With `#/classpad/debug` the app prints each result (`CASSIM: RESULT`) and each G-Solve answer
(`CASSIM: GRAPH`), since the canvas has nothing to read.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import Browser, Page

pytestmark = pytest.mark.e2e

ENTRY = "Type an entry, then EXE (Enter)"
# A Methods flow: a quadratic's roots, a cubic's derivative and stationary points, a binomial
# probability (the ClassPad's argument order), and the cubic's maximum by G-Solve.
MAIN_STEPS = (
    ("solve(x^2-x-2=0,x)", "{x=-1,x=2}"),
    ("Define f(x)=x^3-3x", "done"),
    ("diff(f(x),x)", "3*x^2-3"),
    ("solve(diff(f(x),x)=0,x)", "{x=-1,x=1}"),
    ("binomialPDf(2,5,0.3)", "0.3087"),
)


class ClassPadPage:
    """The ClassPad with its debug lines, typed into as a person would."""

    def __init__(self, page: Page, url: str) -> None:
        self.page = page
        self.logs: list[str] = []
        page.on(
            "console",
            lambda m: self.logs.append(m.text) if m.text.startswith("CASSIM:") else None,
        )
        page.goto(url + "#/classpad/debug", wait_until="load")
        # The app's READY (its document recovered) and the engine's, before any typing
        started = self.wait(
            lambda: "CASSIM: READY" in self.logs and "CASSIM: ENGINE READY" in self.logs, 150
        )
        assert started, f"the ClassPad did not start: {self.logs}"
        page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")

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
            if self.wait(lambda b=before: len(self.lines(kind)) > b):
                return self.lines(kind)[-1]
        msg = f"no {kind} line for {text!r}: {self.logs}"
        raise AssertionError(msg)


def test_a_methods_flow_in_main_and_graph_and_table(browser: Browser, site) -> None:
    """FR-CPD-005, FR-PROF-013: the ClassPad opens on the testing site, Main calculates a Methods
    flow, and Graph & Table finds the cubic's maximum."""
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    try:
        app = ClassPadPage(page, site[1])
        entry = page.get_by_role("textbox", name=ENTRY)
        for text, expected in MAIN_STEPS:
            assert app.type_into(entry, text, "RESULT") == expected, text
        page.get_by_role("button", name="Graph & Table").click()
        y1 = page.get_by_role("textbox").first
        assert app.type_into(y1, "x^3-3x", "DEFINED") == "y1 ok"  # compiled: it is drawn
        page.get_by_role("button", name="G-Solve").click()
        page.get_by_role("button", name="Max", exact=True).click()
        assert app.wait(lambda: bool(app.lines("GRAPH"))), app.logs
        assert app.lines("GRAPH")[-1] == "xc=-1   yc=2"
    finally:
        page.close()
