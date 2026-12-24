"""Responsive Code workspace and trace controls (FR-RUN-008, FR-TRC-001 to -008)."""

import re
import time
from collections.abc import Generator
from contextlib import contextmanager
from io import BytesIO
from itertools import pairwise
from typing import cast

import pytest
from PIL import Image
from playwright.sync_api import Browser, BrowserContext, Page, expect
from tests.e2e.test_home_browser import AID_WAIT, REDRAW, clear_editor

from cassim.app.home import WELCOME

pytestmark = pytest.mark.e2e


@contextmanager
def code_app(browser: Browser, url: str, width: int, height: int) -> Generator[Page]:
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    try:
        page.goto(url, wait_until="load")
        placeholder = page.locator("flt-semantics-placeholder")
        expect(placeholder).to_be_attached(timeout=60_000)
        placeholder.evaluate("(element) => element.click()")
        pseudocode = page.get_by_role("button", name=re.compile("^Pseudocode"))
        expect(pseudocode).to_be_attached(timeout=45_000)
        pseudocode.click()
        expect(page.get_by_role("button", name="Pseudocode", exact=True)).to_be_attached(
            timeout=15_000
        )
        expect(page.get_by_text("Code", exact=True)).to_be_attached(timeout=15_000)
        yield page
    finally:
        if errors:
            print("\n".join(errors))
        context.close()


@pytest.mark.parametrize(
    ("width", "height"),
    [(390, 844), (768, 1024), (1024, 768), (1366, 768)],
)
@pytest.mark.parametrize("theme", ["Dark", "Light"])
def test_code_workspace_is_responsive_in_both_themes(
    browser: Browser,
    site,
    width: int,
    height: int,
    theme: str,
) -> None:
    with code_app(browser, site[1], width, height) as page:
        if theme == "Light":
            page.get_by_role("button", name=re.compile("^CASSim")).click()
            page.get_by_role("button", name="Appearance…").click()
            page.get_by_role("button", name="Light", exact=True).click()
            page.get_by_role("button", name="Save", exact=True).click()

        expect(page.get_by_text("Code", exact=True)).to_be_attached()
        expect(page.get_by_text("Console", exact=True)).to_be_attached()
        expect(page.get_by_text("Symbols", exact=True)).to_be_attached()
        expect(page.get_by_text("Trace Table", exact=True)).to_be_attached()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        line_numbers = page.get_by_text("1", exact=True)  # a number per line, each its own
        expect(line_numbers).to_be_attached()
        expect(page.get_by_text("3", exact=True)).to_be_attached()
        editor = page.locator("textarea").first.bounding_box()
        gutter = line_numbers.bounding_box()
        assert editor is not None
        assert gutter is not None
        assert abs(editor["y"] - gutter["y"]) < 16

        code = page.get_by_text("Code", exact=True).bounding_box()
        trace = page.get_by_text("Trace Table", exact=True).bounding_box()
        assert code is not None
        assert trace is not None
        top_controls = [
            page.get_by_role("button", name="CASSim", exact=True).bounding_box(),
            page.get_by_role("button", name="Doc", exact=True).bounding_box(),
            page.get_by_role("button", name="Modes: Approx, Radian, Real").bounding_box(),
            page.get_by_role("button", name="√π", exact=True).bounding_box(),
        ]
        assert all(box is not None for box in top_controls)
        assert (
            max(box["y"] for box in top_controls if box is not None)
            - min(box["y"] for box in top_controls if box is not None)
            < 6
        )
        if width < 900:
            assert trace["y"] > code["y"]
        else:
            assert trace["x"] > code["x"]


# Run sits in the top bar over the trace, after the 24 px column splitter (2026-12-20)
RUN_BUTTON = (568, 12, 624, 44)  # at a 1100 x 760 viewport


def wait_until_drawn(page: Page, box: tuple[int, int, int, int], timeout: float = 60.0) -> None:
    """Wait until `box` shows a drawn control: dark fill with light text. The loading screen
    is light all over and an empty dark page has no light text, so neither passes."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        counts = Image.open(BytesIO(page.screenshot())).convert("L").crop(box).histogram()
        if any(counts[:80]) and any(counts[181:]):  # dark and light pixels both present
            return
        page.wait_for_timeout(500)
    pytest.fail(f"nothing was drawn at {box} within {timeout} s")


def test_mouse_clicks_reach_the_editor_and_checkboxes(browser: Browser, site) -> None:
    """FR-RUN-008: a person's clicks go to Flutter's canvas, not to the accessibility layer the
    other tests use, so this test clicks screen positions and only turns that layer on at the
    end to read the result. A pane-sized resize layer once swallowed these clicks."""
    context = browser.new_context(viewport={"width": 1100, "height": 760})
    page = context.new_page()
    try:
        page.goto(site[1] + "#/app/pseudocode", wait_until="load")
        expect(page.locator("flt-semantics-placeholder")).to_be_attached(timeout=60_000)
        wait_until_drawn(page, RUN_BUTTON)
        page.mouse.click(300, 460)  # below the example in the Code pane: caret at the end
        page.wait_for_timeout(1_000)  # let the field connect, or the first keys are lost
        page.keyboard.press("Enter")
        page.keyboard.type("print 7")
        page.mouse.click(596, 28)  # Run
        page.wait_for_timeout(3_000)
        page.mouse.click(1065, 136)  # Expand Symbols: it starts collapsed (2026-11-30)
        page.wait_for_timeout(1_000)
        page.mouse.click(589, 203)  # the first variable's checkbox (a)
        page.wait_for_timeout(1_000)

        page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
        # The browser's text box is empty unless focused; Python's gutter shows the new line.
        expect(page.get_by_text("10", exact=True)).to_be_attached()  # a number per line
        expect(page.get_by_role("checkbox", name="a", exact=True)).not_to_be_checked()
    finally:
        context.close()


def test_trace_controls_discover_and_toggle_constants(browser: Browser, site) -> None:
    with code_app(browser, site[1], 1100, 760) as page:
        page.get_by_role("button", name="Run", exact=True).click()
        # Symbols starts collapsed and stays so after a run (Simon, 2026-11-30)
        page.get_by_role("button", name="Expand Symbols", exact=True).click()

        terms = page.get_by_role("checkbox", name="terms = 10", exact=True)
        expect(terms).not_to_be_checked()
        expect(page.get_by_text(re.compile(r"^0 / \d+ steps?$"))).to_be_attached()
        terms.click()
        page.wait_for_timeout(300)
        expect(terms).to_be_checked()
        page.get_by_role("button", name="Step", exact=True).click()
        expect(page.get_by_text("1 /", exact=False)).to_be_attached()
        page.get_by_role("button", name="Last", exact=True).click()
        expect(page.get_by_text("steps", exact=False)).to_be_attached()
        page.get_by_role("button", name="First", exact=True).click()
        expect(page.get_by_text(re.compile(r"^0 / \d+ steps?$"))).to_be_attached()

        expect(page.get_by_text("Variables", exact=True)).to_be_attached()
        expect(page.get_by_text("Constants", exact=True)).to_be_attached()
        expect(page.get_by_text("Functions", exact=True)).to_be_attached()
        expect(page.get_by_text("Resize Symbols column 1", exact=True)).to_be_attached()
        expect(page.get_by_text("Resize Symbols column 2", exact=True)).to_be_attached()
        expect(page.get_by_role("textbox", name="Input or expression", exact=True)).to_be_attached()
        page.get_by_role("button", name="Horizontal", exact=True).click()
        expect(page.get_by_text("Resize Code column", exact=True)).to_be_attached()
        expect(page.get_by_text("Resize Line column", exact=True)).not_to_be_attached()


def test_boxed_panes_offer_grips_and_resize(browser: Browser, site) -> None:
    with code_app(browser, site[1], 1100, 760) as page:
        for title in ("Code", "Trace Table"):
            expect(page.get_by_text(f"Resize {title}", exact=True)).to_be_attached()
        expect(page.get_by_role("button", name="Expand Symbols", exact=True)).to_be_attached()

        console_before = page.get_by_text("Console", exact=True).bounding_box()
        grip = page.get_by_text("Resize Code", exact=True).bounding_box()
        assert console_before is not None
        assert grip is not None
        page.mouse.move(grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2)
        page.mouse.down()
        page.mouse.move(
            grip["x"] + grip["width"] / 2,
            grip["y"] + grip["height"] / 2 + 60,
            steps=5,
        )
        page.mouse.up()
        page.wait_for_timeout(300)
        console_after = page.get_by_text("Console", exact=True).bounding_box()
        assert console_after is not None
        assert console_after["y"] > console_before["y"] + 40


def test_workspace_and_trace_columns_resize(browser: Browser, site) -> None:
    with code_app(browser, site[1], 1100, 760) as page:
        split = page.get_by_text("Resize columns", exact=True).bounding_box()
        trace = page.get_by_text("Trace Table", exact=True).bounding_box()
        assert split is not None
        assert trace is not None
        original_trace_x = trace["x"]
        page.mouse.move(split["x"] + 6, split["y"] + 20)
        page.mouse.down()
        page.mouse.move(split["x"] + 80, split["y"] + 20, steps=5)
        page.mouse.up()
        page.wait_for_timeout(300)
        moved_trace = page.get_by_text("Trace Table", exact=True).bounding_box()
        assert moved_trace is not None
        assert moved_trace["x"] > original_trace_x + 40

        page.get_by_role("button", name="Run", exact=True).click()
        header = page.get_by_text("Line", exact=True).bounding_box()
        assert page.get_by_text("Resize Line column", exact=True).count() == 0
        variable_grip = page.get_by_text("Resize a column", exact=True).bounding_box()
        assert header is not None
        assert header["width"] <= 45
        assert variable_grip is not None
        original_header_y = header["y"]
        page.mouse.move(header["x"] + 12, header["y"] + 140)
        page.mouse.wheel(0, 700)
        page.wait_for_timeout(200)
        locked_header = page.get_by_text("Line", exact=True).bounding_box()
        assert locked_header is not None
        assert abs(locked_header["y"] - original_header_y) < 2
        expect(page.get_by_text("Resize a column", exact=True)).to_be_attached()


def test_a_long_trace_scrolls_through_the_whole_run(browser: Browser, site) -> None:
    """FR-TRC-002: rows are built as they come near the view, so after Last, a jump to the top,
    one to the middle and a Back the table must be full of rows, never blank space. (Which rows
    they are is in tests/app: a cell's text is not in the accessibility tree.)"""
    with code_app(browser, site[1], 1100, 760) as page:
        editor = page.locator("textarea").first
        clear_editor(page, editor)
        page.keyboard.insert_text("t ← 0\nfor i from 1 to 300\n  t ← t + i\nend for")
        page.wait_for_timeout(AID_WAIT)
        page.get_by_role("button", name=re.compile("^Run")).dispatch_event("click")
        expect(page.get_by_text("0 / 601 steps", exact=True)).to_be_attached(timeout=15_000)
        header = page.get_by_text("Calcs / Output", exact=True).bounding_box()
        assert header is not None
        x, top = int(header["x"]) + 40, int(header["y"] + header["height"])

        def rows_in_view() -> int:
            """The horizontal lines between rows, down one column of the table's pixels."""
            shot = Image.open(BytesIO(page.screenshot())).convert("L")
            column = [cast("int", shot.getpixel((x, y))) for y in range(top + 20, top + 300)]
            return sum(1 for a, b in pairwise(column) if b - a > 40)

        def wait_for_rows() -> None:
            deadline = time.monotonic() + 15
            while rows_in_view() < 5 and time.monotonic() < deadline:
                page.wait_for_timeout(200)
            assert rows_in_view() >= 5

        assert rows_in_view() == 0  # First: no row yet
        page.get_by_role("button", name="Last", exact=True).dispatch_event("click")
        expect(page.get_by_text("601 / 601 steps", exact=True)).to_be_attached(timeout=15_000)
        wait_for_rows()
        page.mouse.move(x, top + 120)
        for distance in (-100_000, 300 * 38, -100_000):  # the top, the middle, the top again
            page.mouse.wheel(0, distance)
            page.wait_for_timeout(REDRAW)
            wait_for_rows()
        page.get_by_role("button", name="Back", exact=True).dispatch_event("click")
        expect(page.get_by_text("600 / 601 steps", exact=True)).to_be_attached(timeout=15_000)
        wait_for_rows()


def test_settings_hold_line_numbers_and_typing_aid(browser: Browser, site) -> None:
    with code_app(browser, site[1], 1100, 760) as page:
        page.get_by_role("button", name=re.compile("^CASSim")).click()
        page.get_by_role("button", name="Settings…").click()
        expect(page.get_by_role("switch", name="Line numbers", exact=True)).to_be_checked()
        expect(page.get_by_role("switch", name="Typing aid", exact=True)).to_be_checked()
        expect(
            page.get_by_text("Plain names such as pi are never changed.", exact=False)
        ).to_be_attached()


def test_python_toggle_translates_and_traces(browser: Browser, site) -> None:
    with code_app(browser, site[1], 1100, 760) as page:
        page.get_by_role("button", name="Python", exact=True).click()
        editor = page.locator("textarea").first
        expect(editor).not_to_have_value(re.compile("CASSim pseudocode translation"))
        page.get_by_role("button", name=re.compile("^Run")).click()
        expect(page.get_by_text(re.compile(r"^0 / \d+ steps?$"))).to_be_attached()

        page.get_by_role("button", name="Pseudocode", exact=True).click()
        page.get_by_role("button", name=re.compile("^Run")).click()
        expect(page.get_by_text(re.compile(r"^0 / \d+ steps?$"))).to_be_attached()


ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
)


def test_phone_opens_runs_and_traces_typed_pseudocode(browser: Browser, site) -> None:
    """FR-RUN-008, FR-PROF-014: on a touch phone Home opens Pseudocode, and code typed as an
    on-screen keyboard types it runs and traces. No request fails (fallback fonts are shipped)."""
    context = browser.new_context(
        viewport={"width": 412, "height": 839},
        device_scale_factor=2.625,
        is_mobile=True,
        has_touch=True,
        user_agent=ANDROID_UA,
    )
    page = context.new_page()
    failed: list[str] = []
    page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("pageerror", lambda error: failed.append(str(error)))
    try:
        page.goto(site[1], wait_until="load")
        pseudocode = page.get_by_role("button", name=re.compile("^Pseudocode"))
        placeholder = page.locator("flt-semantics-placeholder")
        expect(placeholder).to_be_attached(timeout=60_000)
        for _ in range(20):  # a mobile Flutter page enables semantics on a real tap
            if pseudocode.count():
                break
            if placeholder.count():
                placeholder.tap(force=True, timeout=5_000)
            page.wait_for_timeout(500)
        expect(page.get_by_text(WELCOME)).to_be_attached()
        pseudocode.tap()
        editor = page.locator("textarea").first
        expect(editor).to_be_attached(timeout=15_000)
        editor.tap()
        clear_editor(page, editor)  # waits until the app has seen the clear
        page.keyboard.insert_text("total ← 0\nfor k from 1 to 4\n  total ← total + k\nend for\n")
        page.keyboard.insert_text("print total")
        page.get_by_role("button", name=re.compile("^Run")).tap()
        expect(page.get_by_text("0 / 10 steps", exact=False)).to_be_attached(timeout=15_000)
        page.get_by_role("button", name="Last", exact=True).tap()
        expect(page.get_by_text("10 / 10 steps", exact=False)).to_be_attached()
        page.get_by_role("button", name="Expand Symbols", exact=True).tap()
        expect(page.get_by_role("checkbox", name="total", exact=True)).to_be_attached()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert failed == []
    finally:
        context.close()


def touch_code_app(
    browser: Browser, url: str, width: int, height: int
) -> tuple[Page, BrowserContext]:
    """Home's Pseudocode on a touch phone of this size, its accessibility layer on."""
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2.625,
        is_mobile=True,
        has_touch=True,
        user_agent=ANDROID_UA,
    )
    page = context.new_page()
    page.goto(url, wait_until="load")
    pseudocode = page.get_by_role("button", name=re.compile("^Pseudocode"))
    placeholder = page.locator("flt-semantics-placeholder")
    expect(placeholder).to_be_attached(timeout=60_000)
    for _ in range(20):  # a mobile Flutter page enables semantics on a real tap
        if pseudocode.count():
            break
        if placeholder.count():
            placeholder.tap(force=True, timeout=5_000)
        page.wait_for_timeout(500)
    pseudocode.tap()
    expect(page.get_by_text("Trace Table", exact=True)).to_be_attached(timeout=15_000)
    return page, context


@pytest.mark.parametrize(("width", "height"), [(915, 412), (800, 360)])
def test_a_phone_on_its_side_has_run_in_the_top_bar_and_nothing_out_of_reach(
    browser: Browser, site, width: int, height: int
) -> None:
    """SDD-15 section 8.9 (Pixel 6, 2026-12-18): on its side, Run to Last sit in the top bar
    beside √π, and the Console and the Trace Table are on screen or a swipe away."""
    page, context = touch_code_app(browser, site[1], width, height)
    try:
        symbols = page.get_by_role("button", name="√π", exact=True).bounding_box()
        assert symbols is not None
        for name in ("Run", "First", "Back", "Step", "Last"):
            box = page.get_by_role("button", name=name, exact=True).bounding_box()
            assert box is not None, name
            assert abs(box["y"] - symbols["y"]) < 6, name  # in the top bar
            assert box["x"] > symbols["x"], name
            assert box["x"] + box["width"] <= width, name
        # Run's left edge lines up with the right column's: the Trace Table pane's left edge,
        # its title less the title's padding and the pane's border (Simon, Pixel 6, 2026-12-18)
        run = page.get_by_role("button", name="Run", exact=True).bounding_box()
        title = page.get_by_text("Trace Table", exact=True).bounding_box()
        assert run is not None
        assert title is not None
        assert abs(run["x"] - (title["x"] - 9)) <= 2
        assert run["x"] > symbols["x"] + symbols["width"]
        for name in ("Console", "Trace Table"):
            box = page.get_by_text(name, exact=True).bounding_box()
            assert box is not None, name
            assert box["y"] + box["height"] <= height, f"{name} is off the bottom"
        # an opened Console no longer fits under Code: its column scrolls to show all of it
        page.get_by_role("button", name="Expand Console", exact=True).tap()
        page.wait_for_timeout(500)
        console = page.get_by_text("Console", exact=True).bounding_box()
        assert console is not None
        page.mouse.move(console["x"] + 4, console["y"] + 4)
        for _ in range(6):  # Flutter scrolls a wheel's turn smoothly, a little at a time
            grip = page.get_by_text("Resize Console", exact=True).bounding_box()
            assert grip is not None
            if grip["y"] + grip["height"] <= height + 1:
                break
            page.mouse.wheel(0, 300)
            page.wait_for_timeout(500)
        else:
            pytest.fail("the Console's foot is out of reach")
        page.get_by_role("button", name="Run", exact=True).tap()
        expect(page.get_by_text(re.compile(r"^0 / \d+ steps?$"))).to_be_attached(timeout=15_000)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        context.close()


def test_typing_aid_converts_latex_words(browser: Browser, site) -> None:
    """FR-SYN-013: with the default typing aid, `\\theta ` becomes θ as it is typed (before the
    two typing-aid switches were merged, the reachable mode never converted these words)."""
    with code_app(browser, site[1], 1100, 760) as page:
        editor = page.locator("textarea").first
        clear_editor(page, editor)  # waits until the app has seen the clear
        editor.press_sequentially("t <-")
        # The aid converts once typing pauses (0.5 s), and a key typed while that conversion is
        # on its way back can be overwritten on a busy machine (PLAN.md A12). So wait well past
        # the pause before typing on. (The browser's text box can lag what the editor shows,
        # so the check reads it only after more typing has synced it.)
        page.wait_for_timeout(AID_WAIT)
        editor.press_sequentially(" \\theta")
        page.wait_for_timeout(REDRAW)
        editor.press_sequentially(" ")
        page.wait_for_timeout(AID_WAIT)
        editor.press_sequentially("+x^2")
        page.wait_for_timeout(REDRAW)
        editor.press_sequentially(" ")
        expect(editor).to_have_value("t ← θ +x² ")  # `^2 ` became a superscript


def test_typing_aid_keeps_the_caret_where_the_typing_was(browser: Browser, site) -> None:
    """FR-SYN-013 (Simon, 2026-12-20): typed in the middle of the code, a conversion left the
    caret at the end of the program, so the next key went there. Now it stays after what was
    typed: the browser applies new text after a caret sent with it, so the caret goes later."""
    with code_app(browser, site[1], 1100, 760) as page:
        editor = page.locator("textarea").first
        clear_editor(page, editor)
        editor.press_sequentially("print b")
        editor.press("Home")
        editor.press_sequentially("x")
        editor.press("Enter")
        editor.press("ArrowLeft")  # after the x, above the last line (Up can miss a new line)
        page.wait_for_timeout(AID_WAIT)
        editor.press_sequentially(" <-")
        page.wait_for_timeout(AID_WAIT)  # converted to ←, and the caret placed
        editor.press_sequentially("Q")
        page.wait_for_timeout(REDRAW)
        editor.press_sequentially(" ")
        expect(editor).to_have_value("x ←Q \nprint b")
