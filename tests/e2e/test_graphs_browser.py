"""FR-GRAPH-001: function entry compiles through the browser engine worker."""

import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect
from tests.e2e.test_flows_browser import AppPage

pytestmark = pytest.mark.e2e


def test_function_entry_finishes_plotting_in_the_browser(
    browser: Browser, site: tuple[Path, str]
) -> None:
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")

    expect(app.page.get_by_text("f1(x) =")).to_be_visible(timeout=30000)
    app.type_text("x^2")
    app.press("ArrowRight")
    app.type_text("-4")
    app.press("Enter")

    # the entry line hides after Enter, and Tab brings it back on the next empty function
    expect(app.page.get_by_text("f1(x) =")).to_be_hidden(timeout=30000)
    app.press("Tab")
    expect(app.page.get_by_text("f2(x) =")).to_be_visible(timeout=30000)
    expect(app.page.get_by_text("Plotting…")).to_be_hidden(timeout=30000)
    app.page.get_by_text("Graph function history", exact=True).evaluate(
        "(element) => element.click()"
    )
    expect(app.page.get_by_role("button", name="1 f1(x) = x^(2)-4")).to_be_visible(timeout=10000)
    expect(app.page.get_by_role("button", name="2 f2(x) = …")).to_be_visible(timeout=10000)
    app.press("Escape")
    app.press("ctrl+Left")
    app.type_text("f1(3)")
    app.press("Enter")
    app.wait(lambda: bool(app.results), "the graph function result")
    assert app.results[-1] == "5"
    app.page.close()


def test_graph_view_menu_updates_grid_and_axes(browser: Browser, site: tuple[Path, str]) -> None:
    """FR-GRAPH-002: Graphs View options are reachable in the browser."""
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    expect(app.page.get_by_text("f1(x) =")).to_be_visible(timeout=30000)

    for key in ("F2", "2", "6", "2", "F2", "2", "5", "F2", "2"):
        app.press(key)
    expect(app.page.get_by_role("button", name="5 Show axes", exact=True)).to_be_visible(
        timeout=10000
    )
    expect(
        app.page.get_by_role("button", name="8 Hide axes end values", exact=True)
    ).to_be_visible()
    app.press("Escape")
    app.press("Escape")
    for key in ("F2", "2", "6"):
        app.press(key)
    expect(app.page.get_by_role("button", name="2 Dot Grid", exact=True)).to_be_visible(
        timeout=10000
    )
    app.page.close()


def test_window_zoom_and_trace_menus_work_in_the_browser(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """FR-GRAPH-002, FR-GRAPH-003: Window Settings opens with full digits; Trace and Analyze
    Graph are reachable once a function is plotted."""
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    expect(app.page.get_by_text("f1(x) =")).to_be_visible(timeout=30000)
    app.type_text("x^2")
    app.press("ArrowRight")
    app.press("Enter")
    expect(app.page.get_by_text("Plotting…")).to_be_hidden(timeout=30000)
    # sqrt(x) is not real for x < 0: the samples there are gaps, the app carries on
    app.press("ArrowDown")
    app.type_text("sqrt(x")
    app.press("Enter")
    expect(app.page.get_by_text("Plotting…")).to_be_hidden(timeout=30000)
    expect(app.page.get_by_text("encountered an error")).to_have_count(0)

    for key in ("F2", "4"):
        app.press(key)
    expect(app.page.get_by_role("button", name="A Zoom – Fit", exact=True)).to_be_visible(
        timeout=10000
    )
    app.press("1")
    expect(app.page.get_by_text("Window settings")).to_be_visible(timeout=10000)
    # Flutter exposes the value of the focused box only (XMin); the full digits of the other
    # boxes are checked headless in tests/unit/test_graph_window_zoom.py
    expect(app.page.get_by_role("textbox", name="XMin")).to_have_value("-10", timeout=10000)
    expect(app.page.get_by_role("textbox", name="YMin")).to_be_attached()
    app.page.get_by_role("button", name="Cancel").click()

    for key in ("F2", "5"):
        app.press(key)
    expect(app.page.get_by_role("button", name="3 Trace step…", exact=True)).to_be_visible(
        timeout=10000
    )
    app.press("Escape")
    app.press("Escape")
    for key in ("F2", "6"):
        app.press(key)
    expect(app.page.get_by_role("button", name="7 Integral", exact=True)).to_be_visible(
        timeout=10000
    )
    app.page.close()


def test_the_mouse_cursor_shows_what_a_drag_would_do(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """TIN-G4, FR-GRAPH-008 (Simon, 2026-12-05): over x^2 in Computer view, the vertex shows
    the four-way arrow (a drag moves the curve), the arm the diagonal one (a drag stretches it),
    the label and a traced point an open hand (R9-J3), and empty space the plot's own
    cursor (its right-click is CASSim's menu). A right-click on what a drag moves is CASSim's
    menu too, not the browser's. Places are for this window: the plot runs from (340, 37) to
    (1084, 648), with the origin at (712, 343)."""
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    app.page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    expect(app.page.get_by_text("f1(x) =")).to_be_visible(timeout=30000)
    app.type_text("x^2")
    app.press("ArrowRight")
    app.press("Enter")
    # a trace chosen before f1 is plotted waits for it (tests/unit/test_batch_c_graphs.py)
    expect(app.page.get_by_text("Untitled*").first).to_be_visible(timeout=30000)
    expect(app.page.get_by_text("Plotting…")).to_be_hidden(timeout=30000)
    # A traced point at (1, 1). On a loaded machine the spare engine (a second Pyodide worker,
    # booted a few seconds after the first: decision 0053) took the trace's keys' time: they
    # reached the app late, all at once after its `ENGINE READY`, or not at all, and with fixed
    # pauses no point was made (the arm's cursor showed where it should be). So the trace waits
    # for the spare, where there is one (not an error if none comes), and each key waits for
    # what it did: the menu it opens, or the `CASSIM: TRACE` line (the traced x and the points
    # kept) it leads to.
    end = time.monotonic() + 60
    while app.logs.count("CASSIM: ENGINE READY") < 2 and time.monotonic() < end:
        app.page.wait_for_timeout(100)
    app.press("F2")
    expect(app.page.get_by_text("Analyze graph").first).to_be_visible(timeout=150000)
    app.press("5")
    expect(app.page.get_by_role("button", name="1 Graph trace", exact=True)).to_be_visible(
        timeout=150000
    )

    def trace_key(key: str, line: str) -> None:
        """Press `key` once (a late key is not lost) and wait for `CASSIM: TRACE <line>`."""
        before = len(app.logs)
        app.press(key)
        app.wait(lambda: f"CASSIM: TRACE {line}" in app.logs[before:], f"TRACE {line}")

    trace_key("1", "0 points=0")
    for x in ("0.2", "0.4", "0.6", "0.8", "1"):
        trace_key("Right", f"{x} points=0")
    trace_key("Enter", "1 points=1")
    app.until(
        lambda: app.press("Escape"),
        lambda: "CASSIM: TRACE off points=1" in app.logs,
        "the trace's end",
    )
    app.page.wait_for_timeout(1500)  # the point is drawn on the plot, not in the page's text
    app.page.evaluate("""() => {
      window.contextResults = [];
      window.addEventListener("contextmenu", e => {
        setTimeout(() => window.contextResults.push(e.defaultPrevented), 0);
      }, true);
    }""")

    def cursor_at(x: float, y: float, expected: str) -> None:
        """Move there as a hand does, a few small moves (the page hears a mouse move at most
        every 50 ms, so the last of a quick sweep can be missed), until the cursor shows."""
        found = ""
        for step in range(10):
            app.page.mouse.move(x - 4 + step % 2, y - 4)
            app.page.wait_for_timeout(100)
            app.page.mouse.move(x, y)
            app.page.wait_for_timeout(400)
            found = app.page.evaluate(
                "() => getComputedStyle(document.querySelector('flutter-view')).cursor"
            )
            if found == expected:
                return
        raise AssertionError(f"{expected} wanted at ({x}, {y}), {found} shown")

    cursor_at(712, 343, "move")  # the vertex
    cursor_at(656, 240, "nesw-resize")  # the arm, x = -1.5
    cursor_at(600, 500, "context-menu")  # empty space
    cursor_at(749, 297, "grab")  # the traced point (1, 1): an open hand (R9-J3)
    cursor_at(820, 143, "grab")  # the label
    app.page.mouse.click(820, 143, button="right")
    app.page.wait_for_function("() => window.contextResults.length > 0")
    assert app.page.evaluate("() => window.contextResults[0]")  # CASSim's menu, not the browser's
    app.page.close()


def test_a_held_finger_on_a_slider_or_the_plot_does_not_stop_the_app(
    browser: Browser, site: tuple[Path, str]
) -> None:
    """FR-GRAPH-005, FR-GRAPH-008 (Pixel 6, 2026-12-17): in Handheld view on a phone, a finger
    held on a slider's thumb, or on the plot, for more than half a second and then moved sent a
    long-press move that Flet could not read, and "Error running app" replaced the whole app.
    Create sliders' ☑ also asked for an emoji font the site does not ship and drew as a box.
    A quick drag on the thumb moves it; a held one opens the slider's menu."""
    _, url = site
    context = browser.new_context(viewport={"width": 412, "height": 900}, has_touch=True)
    page = context.new_page()
    failed: list[str] = []
    page.on(
        "response",
        lambda r: failed.append(r.url) if r.status >= 400 and "/fonts/" in r.url else None,
    )
    app = AppPage(page, url, "handheld")
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    app.wait(lambda: any(line.startswith("CASSIM: PAGE 1.2") for line in app.logs), "Graphs")
    page.wait_for_timeout(1000)
    app.type_text("a*x^2")
    app.press("Enter")  # Create sliders, with a ☑ for a
    page.wait_for_timeout(2500)  # a missing glyph's font is fetched after the frame
    assert failed == [], "fonts the site lacks, in Create sliders"
    slider = page.locator('[role="slider"]')
    app.until(lambda: app.press("Enter"), lambda: slider.count() == 1, "the slider")
    box = slider.first.bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    session = context.new_cdp_session(page)

    def drag(start: tuple[float, float], hold: int, dx: float) -> None:
        def touch(kind: str, at: tuple[float, float] | None) -> None:
            points = [] if at is None else [{"x": at[0], "y": at[1]}]
            session.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

        touch("touchStart", start)
        page.wait_for_timeout(hold)
        for step in range(1, 13):
            touch("touchMove", (start[0] + dx * step / 12, start[1]))
            page.wait_for_timeout(30)
        touch("touchEnd", None)
        page.wait_for_timeout(1500)
        assert page.get_by_text("Error running app").count() == 0

    moved = page.get_by_text(re.compile(r"^a =(?!1\.$)"))  # the box's name and value
    # A quick drag moves the thumb: a = 1 to 3. On a loaded machine the drag can arrive too
    # late to be quick (Flutter then gives it to the long press), so it is tried again.
    app.until(
        lambda: drag((x, y), 0, 40), lambda: moved.count() == 1, "the thumb to move", seconds=10
    )
    drag((x + 40, y), 900, -40)  # held: the slider's menu, and no crash on the move
    app.press("Escape")
    drag((300, 120), 900, 40)  # held on the plot, then moved
    app.press("Escape")
    before = len(app.logs)
    app.press("ctrl+Left")  # the app still answers: back to the Calculator page
    app.wait(lambda: any("CASSIM: PAGE 1.1" in line for line in app.logs[before:]), "page 1.1")
    context.close()


def test_a_clicked_slider_takes_the_arrow_keys_typing_and_cassims_right_click(  # noqa: PLR0915
    browser: Browser, site: tuple[Path, str]
) -> None:
    """FR-GRAPH-005 (Simon, 2026-12-26): the arrow keys did nothing on a clicked slider, its
    value and ends could not be typed over, and a right click opened the browser's menu too."""
    _, url = site
    app = AppPage(browser.new_page(viewport={"width": 1100, "height": 700}), url)
    page = app.page
    app.wait(lambda: "CASSIM: ENGINE READY" in app.logs, "ENGINE READY")
    for key in ("F4", "4", "4"):
        app.press(key)
    page.locator("flt-semantics-placeholder").evaluate("(element) => element.click()")
    expect(page.get_by_text("f1(x) =")).to_be_visible(timeout=15000)
    app.type_text("a*x^2")
    slider = page.locator('[role="slider"]')
    app.press("Enter")
    page.get_by_role("button", name="OK", exact=True).click(timeout=20000)  # Create sliders
    app.wait(lambda: slider.count() == 1, "the slider", seconds=20)
    box = slider.first.bounding_box()
    assert box is not None
    # the accessibility tree's slider is the knob alone
    knob, middle = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def shows(text: str) -> None:
        expect(page.get_by_text(text, exact=True).first).to_be_visible(timeout=15000)

    def click_text(text: str) -> None:
        at = page.get_by_text(text, exact=True).first.bounding_box()
        assert at is not None
        page.mouse.click(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)

    page.mouse.click(knob, middle)
    shows("a =1.")
    app.press("Right")
    shows("a =2.")
    page.wait_for_timeout(500)
    shows("a =2.")  # one press, one step: Flutter's own slider does not step it as well
    app.press("Left")
    app.press("Left")
    shows("a =0.")
    click_text("a =0.")
    app.type_text("1.5")
    shows("a =1.5|")
    app.press("Enter")
    shows("a =1.5")
    click_text("5.")
    app.type_text("8")
    app.press("Enter")
    shows("8.")

    page.evaluate("""() => {
      window.contextResults = [];
      window.addEventListener("contextmenu", e => {
        setTimeout(() => window.contextResults.push(e.defaultPrevented), 0);
      }, true);
    }""")
    track = [(knob, middle), (knob - 50, middle)]
    name = page.get_by_text("a =1.5", exact=True).first.bounding_box()
    assert name is not None
    beside = (knob + 40, name["y"] + name["height"] / 2)  # the box's empty part
    for count, (x, y) in enumerate([*track, (name["x"] + 5, beside[1]), beside], 1):
        for near in (3, 2, 1, 0):  # as a hand moves: the cursor shows before the click
            page.mouse.move(x - near, y)
            page.wait_for_timeout(120)
        page.mouse.click(x, y, button="right")
        page.wait_for_function(f"() => window.contextResults.length >= {count}")
        assert page.evaluate(f"() => window.contextResults[{count - 1}]"), (x, y)
        expect(page.get_by_text("Settings...").first).to_be_visible(timeout=15000)
        app.press("Escape")
        expect(page.get_by_text("Settings...")).to_have_count(0, timeout=15000)
    page.close()
