# Requirements traced here: FR-PROG-004
"""A program that reads keys, in the built site: they reach the engine's worker while it runs."""

import time
from pathlib import Path

import pytest
from playwright.sync_api import Browser
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e


def test_keys_reach_a_running_program_and_ctrl_c_stops_it(
    browser: Browser, site: tuple[Path, str]
) -> None:
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")

    def live() -> list[str]:
        return [line for line in app.logs if line.startswith("CASSIM: LIVE")]

    def enter(line: str) -> None:
        app.type_text(line)
        app.press("Enter")

    enter("Define p()=Prgm:Local k:Loop:k:=getKey(1):Disp k:EndLoop:EndPrgm")
    app.wait(lambda: len(app.results) == 1, "the definition")
    enter("p()")
    app.wait(lambda: bool(live()), "the program's start")
    app.press("a")
    app.wait(lambda: live()[-1] == "CASSIM: LIVE 1 a", "a")
    app.press("Escape")
    app.wait(lambda: live()[-1] == "CASSIM: LIVE 2 esc", "esc")
    app.press("Ctrl+C")
    app.wait(lambda: len(app.results) == 2, "the stop", seconds=5)
    assert "Break" in app.results[-1]

    # a loop that never rests hears Ctrl+C too, and the engine is not restarted for it
    enter("Define q()=Prgm:n:=0:Loop:n:=n+1:EndLoop:EndPrgm")
    app.wait(lambda: len(app.results) == 3, "the second definition")
    seen = len(live())
    enter("q()")
    app.wait(lambda: len(live()) > seen, "the loop's start")
    app.page.wait_for_timeout(500)
    started = time.monotonic()
    app.press("Ctrl+C")
    app.wait(lambda: len(app.results) == 4, "the loop's stop", seconds=5)
    assert time.monotonic() - started < 1.5
    enter("n>10")
    app.wait(lambda: len(app.results) == 5, "n")
    assert app.results[-1] == "true"
    assert "CASSIM: RESTARTED" not in app.logs
    app.page.close()
