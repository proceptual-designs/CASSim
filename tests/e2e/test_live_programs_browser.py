# Requirements traced here: FR-PROG-002, FR-PROG-004, FR-RUN-011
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
    app.page.keyboard.press("Control+c")
    app.wait(lambda: len(app.results) == 2, "the stop", seconds=5)
    assert "Break" in app.results[-1]
    app.press("Escape")  # the error's box

    # a loop that never rests hears Ctrl+C too, and the engine is not restarted for it
    enter("Define q()=Prgm:n:=0:Loop:n:=n+1:EndLoop:EndPrgm")
    app.wait(lambda: len(app.results) == 3, "the second definition")
    seen = len(live())
    enter("q()")
    app.wait(lambda: len(live()) > seen, "the loop's start")
    app.page.wait_for_timeout(500)
    started = time.monotonic()
    app.page.keyboard.press("Control+c")
    app.wait(lambda: len(app.results) == 4, "the loop's stop", seconds=5)
    assert time.monotonic() - started < 1.5
    app.press("Escape")
    enter("n>10")
    app.wait(lambda: len(app.results) == 5, "n")
    assert app.results[-1] == "true"
    assert "CASSIM: RESTARTED" not in app.logs

    # Request: the answer typed in its dialog reaches the program, which goes on
    enter('Define r()=Prgm:Request "Radius",r:s:=r+1:EndPrgm')
    app.wait(lambda: len(app.results) == 6, "the third definition")
    seen = len(live())
    enter("r()")
    app.wait(lambda: len(live()) > seen, "the question")
    app.page.wait_for_timeout(1000)
    app.page.keyboard.type("12")
    app.page.keyboard.press("Enter")
    app.wait(lambda: len(app.results) == 7, "the program's end", seconds=20)
    enter("s")
    app.wait(lambda: len(app.results) == 8, "s")
    assert app.results[-1] == "13"
    app.page.close()


def test_a_program_in_python_asks_and_then_reads_a_key(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """SDD-19, step 6."""
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")

    def live() -> int:
        return len([line for line in app.logs if line.startswith("CASSIM: LIVE")])

    def enter(line: str) -> None:
        app.type_text(line)
        app.press("Enter")

    enter('Define c()=Python Prgm "t = float(input())%0Ak = getKey(1)%0Aprint(k, t + 1)"')
    app.wait(lambda: len(app.results) == 1, "the program")
    enter("c()")
    app.wait(lambda: live() > 0, "its question", seconds=20)
    app.page.wait_for_timeout(1000)
    seen = live()
    app.page.keyboard.type("4")
    app.page.keyboard.press("Enter")
    app.wait(lambda: live() > seen, "its wait for a key", seconds=20)
    app.press("a")
    app.wait(lambda: len(app.results) == 2, "its end", seconds=20)
    enter("t")
    app.wait(lambda: len(app.results) == 3, "t")
    assert app.results[-1].rstrip(".") == "4"
    app.page.close()


# The text box's own text and cursor, wherever Flutter has put it
_BOX = """() => { const find = root => { for (const e of root.querySelectorAll('*')) {
  if (e.tagName === 'TEXTAREA') return [e.value, e.selectionStart];
  const inner = e.shadowRoot && find(e.shadowRoot); if (inner) return inner; } return null; };
  return find(document); }"""


def test_enter_in_the_middle_of_a_program_keeps_the_cursor_there(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """It went to the end of the program, and the next letters with it (Simon, 2026-12-29)."""
    app = AppPage(browser.new_page(viewport={"width": 1366, "height": 768}), site[1])
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    keyboard = app.page.keyboard

    def holds(text: str) -> None:
        wanted = [text.replace("|", ""), text.index("|")]
        app.wait(lambda: app.page.evaluate(_BOX) == wanted, repr(text))

    keyboard.press("Control+i")
    app.page.wait_for_timeout(800)
    keyboard.press("a")  # Add Python
    app.page.wait_for_timeout(1000)
    keyboard.type("aa")
    keyboard.press("Enter")
    app.wait(lambda: app.page.evaluate(_BOX) == ["", 0], "the empty page")
    keyboard.type("for k in range(3):", delay=40)
    keyboard.press("Enter")
    holds("for k in range(3):\n  |")
    keyboard.type("print(k)", delay=40)
    holds("for k in range(3):\n  print(k)|")
    keyboard.press("Home")
    keyboard.press("ArrowLeft")
    holds("for k in range(3):|\n  print(k)")
    keyboard.press("Enter")
    holds("for k in range(3):\n  |\n  print(k)")
    keyboard.type("n = k", delay=40)
    holds("for k in range(3):\n  n = k|\n  print(k)")
    keyboard.press("Enter")
    holds("for k in range(3):\n  n = k\n  |\n  print(k)")
    keyboard.press("Control+a")  # at once: the cursor was put back, and nothing selected
    app.page.wait_for_timeout(500)
    keyboard.type("x")
    holds("x|")
    app.page.close()
