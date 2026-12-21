# Requirements traced here: FR-SHEET-001, FR-SHEET-002, FR-DOC-008
"""The Lists & Spreadsheet page in the built site (slice 3b), typed key by key.

The canvas has nothing to read, so with `#/debug` the app prints `CASSIM: SHEET <cell> <shown>`
whenever the cursor's cell or what it shows changes, and `CASSIM: RESULT` for the Calculator.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect
from tests.e2e.test_flows_browser import AppPage

from cassim.devices.nspire.pages.spreadsheet import DEFAULT_WIDTH
from cassim.devices.nspire.sheet_scene import FORMULA, HEAD, ROW, ROW_LABELS
from cassim.devices.nspire.ui.views import TITLE_H

pytestmark = pytest.mark.e2e


def sheet_line(app: AppPage, text: str) -> None:
    app.wait(lambda: f"CASSIM: SHEET {text}" in app.logs, f"SHEET {text}")


def ready(app: AppPage) -> AppPage:
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    return app


def enter(app: AppPage, text: str) -> None:
    app.type_text(text)  # shifted symbols (`^`) go as Shift and the key, as Flutter reads them
    app.page.keyboard.press("Enter")


def sheet_origin(app: AppPage) -> tuple[float, float]:
    title = app.page.get_by_role("button", name="Page sorter 1.2")
    app.wait(lambda: title.bounding_box() is not None, "sheet title")
    box = title.bounding_box()
    assert box is not None
    return box["x"] - 6, box["y"] - 2 + TITLE_H


def cell_point(app: AppPage, column: int, row: int) -> tuple[float, float]:
    return cell_at(sheet_origin(app), column, row)


def cell_at(origin: tuple[float, float], column: int, row: int) -> tuple[float, float]:
    x, y = origin
    return (
        x + ROW_LABELS + (column + 0.5) * DEFAULT_WIDTH,
        y + HEAD + FORMULA + (row + 0.5) * ROW,
    )


def sheet_points(app: AppPage) -> tuple[tuple[float, float], tuple[float, float]]:
    origin = sheet_origin(app)
    x, y = origin
    return (x + 10, y + 8), cell_at(origin, 2, 0)


def check_shared_column(app: AppPage) -> None:
    for key in ("F4", "4", "6"):  # Doc > Insert > Lists & Spreadsheet
        app.press(key)
    sheet_line(app, "A1")
    enter(app, "2")
    enter(app, "4")
    sheet_line(app, "A3")
    app.press("Right")
    for _ in range(3):
        app.press("Up")  # B3 to B1 to the formula row

    def enter_formula() -> None:
        sheet = [line for line in app.logs if line.startswith("CASSIM: SHEET ")]
        if sheet and sheet[-1].startswith("CASSIM: SHEET B1"):
            app.press("Up")  # a dropped key left B1 empty: back to the formula row
        enter(app, "=a[]^2")

    app.until(enter_formula, lambda: "CASSIM: SHEET B1 4" in app.logs, "SHEET B1 4")
    app.press("Down")
    sheet_line(app, "B2 16")
    # name column A `xs`, then store to it from the Calculator page
    app.press("Left")
    for _ in range(3):
        app.press("Up")  # A2 to A1, the formula row, the name row
    enter(app, "xs")
    app.page.keyboard.press("Alt+ArrowLeft")
    before = len(app.results)
    app.type_text("xs[1]:=10")
    app.page.keyboard.press("Enter")
    app.wait(lambda: len(app.results) > before, "the store")
    assert app.results[-1] == "10"
    app.page.keyboard.press("Alt+ArrowRight")
    app.press("Down")  # the formula row to A1
    sheet_line(app, "A1 10")
    app.press("Right")
    sheet_line(app, "B1 100")


def check_pointed_range(app: AppPage) -> None:
    app.press("Right")
    app.type_text("=sum(")
    app.press("Left")
    app.page.keyboard.press("Shift+ArrowDown")
    app.type_text(")")
    app.press("Enter")
    app.press("Up")
    app.wait(lambda: "CASSIM: SHEET C1 116" in app.logs, "C1 116")


def test_structured_fraction_in_a_sheet_formula(browser: Browser, site: tuple[Path, str]) -> None:
    """FR-SHEET-001: the sheet accepts the Calculator's fraction template."""
    app = ready(AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1]))
    for key in ("F4", "4", "6"):
        app.press(key)
    sheet_line(app, "A1")
    app.type_text("=1")
    app.press("ctrl+/")
    app.type_text("2")
    app.press("Right")
    app.type_text("+1")
    app.press("Enter")
    app.press("Up")
    sheet_line(app, "A1 3/2")
    app.page.close()


def check_shifted_formula(app: AppPage) -> None:
    app.press("Right")
    app.type_text("=2")
    app.page.keyboard.press("Shift+ArrowLeft")
    app.press("Enter")
    app.press("Up")
    app.wait(lambda: "CASSIM: SHEET D1 2" in app.logs, "D1 2")
    app.press("Left")
    app.wait(lambda: "CASSIM: SHEET C1 116" in app.logs, "C1 116")


def check_clicked_reference(app: AppPage) -> None:
    app.press("Right")
    app.press("Right")
    app.type_text("=")
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    app.page.mouse.click(*cell_point(app, 0, 0))
    app.page.wait_for_timeout(1000)
    app.type_text("+1")
    app.press("Enter")
    app.press("Up")
    app.wait(lambda: "CASSIM: SHEET E1 11" in app.logs, "E1 11", seconds=20)


@pytest.mark.xfail(
    strict=False,
    reason="Flaky under load: waits for SHEET B1 4 in check_shared_column while typed sheet keys "
    "are dropped (failed on main 2026-11-22). To fix and un-mark: PLAN.md section 12, A13.",
)
def test_sheet_formula_journeys(browser: Browser, site: tuple[Path, str]) -> None:
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    check_shared_column(app)
    check_pointed_range(app)
    check_shifted_formula(app)
    check_clicked_reference(app)
    app.page.close()


def test_drag_shift_click_and_headings_select_ranges(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """FR-SHEET-005 to 007: pointer and keyboard modifiers select spreadsheet ranges."""
    app = ready(AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1]))
    for key in ("F4", "4", "6"):
        app.press(key)
    sheet_line(app, "A1")
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")

    a1, b2 = cell_point(app, 0, 0), cell_point(app, 1, 1)
    app.page.mouse.click(*a1)
    app.page.keyboard.down("Shift")
    app.page.wait_for_timeout(100)
    app.page.mouse.click(*b2)
    app.page.keyboard.up("Shift")
    app.wait(lambda: "CASSIM: SHEET SELECTION A1:B2" in app.logs, "shift-click range")
    app.page.mouse.click(*b2)
    app.wait(lambda: "CASSIM: SHEET SELECTION NONE" in app.logs, "single-cell selection")

    app.page.mouse.move(*b2)
    app.page.mouse.down()
    app.page.mouse.move(*a1)
    app.page.mouse.up()
    app.wait(lambda: "CASSIM: SHEET SELECTION A1:B2" in app.logs, "drag range")

    x, y = sheet_origin(app)
    app.page.mouse.click(x + ROW_LABELS + 2.5 * DEFAULT_WIDTH, y + HEAD / 2)
    app.wait(lambda: "CASSIM: SHEET SELECTION C" in app.logs, "whole-column selection")
    app.page.mouse.click(x + 4, y + HEAD + FORMULA + 1.5 * ROW)
    app.wait(lambda: "CASSIM: SHEET SELECTION 2" in app.logs, "whole-row selection")
    app.page.close()


@pytest.mark.xfail(
    strict=False,
    reason="Flaky under load: typed sheet keys can be dropped (after a page switch, or while "
    "entering =a[]^2). To fix and un-mark: PLAN.md section 12, A13.",
)
def test_sorter_shows_sheet_column_names(browser: Browser, site: tuple[Path, str]) -> None:
    """FR-DOC-001: the sheet's column names appear in its page-sorter preview."""
    app = ready(AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1]))
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    check_shared_column(app)
    app.page.get_by_role("button", name="Page manager", exact=True).click()
    expect(
        app.page.get_by_role("button", name="1.2 Lists & Spreadsheet xs", exact=False)
    ).to_be_attached(timeout=30000)
    app.page.close()


def test_right_click_context_menus(browser: Browser, site: tuple[Path, str]) -> None:
    app = ready(AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), site[1]))
    for key in ("F4", "4", "6"):
        app.press(key)
    sheet_line(app, "A1")
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    app.page.evaluate("""() => {
      window.contextResults = [];
      window.addEventListener("contextmenu", e => {
        setTimeout(() => window.contextResults.push({
          prevented: e.defaultPrevented, trusted: e.isTrusted
        }), 0);
      }, true);
    }""")

    def right_click(x: float, y: float, *, ctrl: bool = False) -> bool:
        before = app.page.evaluate("window.contextResults.length")
        if ctrl:
            app.page.keyboard.down("Control")
        app.page.mouse.click(x, y, button="right")
        if ctrl:
            app.page.keyboard.up("Control")
        app.page.wait_for_function("n => window.contextResults.length > n", arg=before)
        result = app.page.evaluate("n => window.contextResults[n]", before)
        assert result["trusted"]
        return result["prevented"]

    # Keep layout coordinates from a rendered sheet. Rebuilding page semantics after a switch is
    # not a prerequisite for the canvas continuing to receive pointer input.
    corner, c1 = sheet_points(app)
    assert not right_click(*corner)  # the grid's top-left corner has no cell
    assert not right_click(*c1, ctrl=True)
    before = app.page.evaluate("window.contextResults.length")
    app.page.keyboard.down("Control")
    app.page.mouse.down(button="right")
    app.page.keyboard.up("Control")
    app.page.mouse.up(button="right")
    app.page.wait_for_function("n => window.contextResults.length > n", arg=before)
    assert not app.page.evaluate("n => window.contextResults[n].prevented", before)
    enter(app, "7")  # Ctrl+right-click neither selected C1 nor opened its menu
    app.press("Up")
    sheet_line(app, "A1 7")
    assert right_click(*c1)
    sheet_line(app, "C1")
    app.press("4")  # Insert Cell from the CASSim menu, not a digit in C1
    enter(app, "9")
    app.press("Up")
    sheet_line(app, "C1 9")

    before = len(app.logs)
    app.page.keyboard.press("Alt+ArrowLeft")
    app.wait(lambda: any("CASSIM: PAGE 1.1 " in s for s in app.logs[before:]), "calculator page")
    app.page.wait_for_function(
        "() => getComputedStyle(document.querySelector('flutter-view')).cursor !== 'context-menu'"
    )
    assert not right_click(*c1)
    before = len(app.logs)
    app.page.keyboard.press("Alt+ArrowRight")
    app.wait(lambda: any("CASSIM: PAGE 1.2 " in s for s in app.logs[before:]), "sheet page")
    app.page.wait_for_function(
        "() => getComputedStyle(document.querySelector('flutter-view')).cursor === 'context-menu'"
    )
    assert right_click(*c1)
    app.press("Escape")
    app.page.set_viewport_size({"width": 1200, "height": 760})
    app.page.wait_for_timeout(500)
    assert not right_click(*c1, ctrl=True)
    assert right_click(*c1)
    app.page.close()


@pytest.mark.xfail(
    strict=False,
    reason="Flaky under load: a hold can arrive as taps, and a key after Insert cell can be "
    "dropped (four full runs, 2026-12-21). To fix and un-mark: PLAN.md section 12, A22.",
)
def test_long_press_still_opens_the_cell_menu(browser: Browser, site: tuple[Path, str]) -> None:
    _, url = site
    context = browser.new_context(viewport={"width": 1100, "height": 700}, has_touch=True)
    app = AppPage(context.new_page(), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "6"):
        app.press(key)
    sheet_line(app, "A1")
    app.press("Right")
    app.press("Right")
    enter(app, "9")
    app.press("Up")
    sheet_line(app, "C1 9")
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    x, y = cell_point(app, 2, 0)
    session = context.new_cdp_session(app.page)
    item = app.page.get_by_role("button", name="4 Insert cell")

    def hold() -> None:  # under load a hold can arrive as taps: hold again until the menu shows
        if item.is_visible():
            return
        session.send(
            "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]}
        )
        app.page.wait_for_timeout(800)
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    app.until(hold, item.is_visible, "cell menu")
    # The sheet says when C1 empties: the 9 has moved down. (This waited for another "ENGINE
    # READY", which since decision 0053 is the spare engine's: on CI it came before the click.)
    before = len(app.logs)

    def choose() -> None:  # under load a tap can be dropped: tap again only if the menu is open
        if item.is_visible():
            item.click()

    app.until(choose, lambda: "CASSIM: SHEET C1" in app.logs[before:], "insert cell")
    # Under load the first key after the menu closes can be dropped (2026-12-02): press again
    app.until(lambda: app.press("Down"), lambda: "CASSIM: SHEET C2 9" in app.logs, "SHEET C2 9")
    context.close()
