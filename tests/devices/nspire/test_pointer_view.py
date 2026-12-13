# Requirements traced here: FR-DEV-005
"""The keypad's centre key steers a pointer on the screen: the arrow shows while it moves, hides
after a second, and a tap with it showing clicks where it is: a menu row, a history line, the entry
line or a sheet cell, as a tap there would (emulator check 6, part P4)."""

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.app.shell import BrowserOffers
from cassim.device import pointer as pointer_module
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.sheet_scene import FORMULA, HEAD, ROW, ROW_LABELS
from cassim.devices.nspire.ui import app as app_module
from cassim.devices.nspire.ui.keypad import STICK_KEY, Keypad
from cassim.devices.nspire.ui.layout import key_span
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import (
    HEADER_H,
    LIST_ROW_H,
    MENU_STEP_Y,
    selected_index,
)


def find_stick(keypad: Keypad) -> Any:
    """The centre key's gesture detector."""
    for row in keypad.control.controls:
        for key in row.controls:  # ty: ignore[unresolved-attribute]
            if isinstance(key, ft.GestureDetector) and key.on_pan_down is not None:
                return key
    raise AssertionError("no joystick key")


def panels(app: Any) -> int:
    menu = app.state.screen().menu
    return 0 if menu is None else len(menu.panels)


def test_the_centre_key_reports_its_travel_in_key_widths():
    heard: list[tuple[str, float, float]] = []
    keypad = Keypad(AppState(), lambda _: None, on_stick=lambda *a: heard.append(a))
    stick = find_stick(keypad)
    width = keypad.state.kpx(key_span(1.0))
    stick.on_pan_down(SimpleNamespace(local_position=ft.Offset(10, 10)))
    stick.on_pan_start(None)
    stick.on_pan_update(SimpleNamespace(local_position=ft.Offset(10 + width / 2, 10)))
    stick.on_pan_end(None)
    stick.on_tap(None)
    assert [event for event, *_ in heard] == ["start", "move", "end", "tap"]
    assert heard[1][1] == pytest.approx(0.5)  # half a key width
    assert heard[1][2] == 0


def test_without_a_handler_the_centre_key_is_a_plain_button():
    pressed: list[str] = []
    keypad = Keypad(AppState(), pressed.append)
    with pytest.raises(AssertionError):
        find_stick(keypad)


def test_a_tap_with_the_pointer_hidden_is_the_usual_select():
    app, _ = handheld_app()
    app.act("open_menu", "menu")
    assert panels(app) == 1
    app.on_stick("tap", 0, 0)
    assert panels(app) == 2  # the highlighted row opened its submenu, as the key always did


def test_a_slow_press_with_the_pointer_hidden_selects_too():
    """Batch review: a press held past the long-press time is a `hold`; with no pointer
    showing it is still the usual select, not lost."""
    app, _ = handheld_app()
    app.act("open_menu", "menu")
    app.on_stick("hold", 0, 0)
    assert panels(app) == 2


def test_moving_shows_the_arrow_and_it_hides_after_it_stops(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(app_module, "POINTER_TICK", 0.005)
    monkeypatch.setattr(pointer_module, "HIDE", 0.05)
    app, page = handheld_app()
    mark = app.view.pointer
    app.on_stick("start", 0, 0)
    assert mark.visible
    start = (mark.left, mark.top)
    app.on_stick("move", 1.0, 0)
    steer = page.tasks.pop()

    async def run() -> None:
        task = asyncio.ensure_future(steer)
        await asyncio.sleep(0.05)
        assert isinstance(mark.left, float)
        assert isinstance(start[0], float)
        assert mark.left > start[0]  # it moved right
        assert mark.top == start[1]
        app.on_stick("end", 0, 0)
        await asyncio.wait_for(task, 2)

    asyncio.run(run())
    assert not mark.visible
    assert not app.ticking


def test_a_key_press_hides_the_pointer():
    app, page = handheld_app()
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    assert app.view.pointer.visible
    app.press("5")
    assert not app.pointer.visible
    assert not app.view.pointer.visible


def test_a_tap_with_the_pointer_showing_clicks_the_sheet_cell_under_it():
    app, page = handheld_app()
    app.state.run_action("add_page", "spreadsheet")
    app.refresh()
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    scale = app.state.scale
    app.pointer.x = (ROW_LABELS + 70) * scale  # column B
    app.pointer.y = (HEAD + FORMULA + ROW + 2) * scale  # row 2
    app.on_stick("tap", 0, 0)
    sheet = app.state.sheet
    assert sheet is not None
    assert sheet.cursor == (1, 2)
    assert app.pointer.visible  # it stays a while after a click


def click(app: Any, x: float, y: float) -> None:
    """Show the pointer, put its tip at (`x`, `y`) handheld pixels of the body, and tap."""
    app.on_stick("start", 0, 0)
    app.page.tasks.clear()
    app.pointer.x, app.pointer.y = app.state.px(x), app.state.px(y)
    app.on_stick("tap", 0, 0)


def menu_row_y(row: int, depth: int = 0) -> float:
    """The middle of list row `row` of the panel at `depth`, with no ▲ above the rows."""
    return 4 + depth * MENU_STEP_Y + 4 + HEADER_H + (row + 0.5) * LIST_ROW_H


def test_a_click_on_a_menu_row_picks_it():
    app, _ = handheld_app()
    app.act("open_menu", "menu")
    click(app, 60, menu_row_y(2))  # 3: Algebra
    menu = app.state.screen().menu
    assert menu is not None
    assert len(menu.panels) == 2  # its submenu opened, as a tap on the row does
    assert selected_index(menu.panels[0]) == 2
    assert STICK_KEY == "click"


def test_a_click_on_a_submenu_header_goes_back_and_outside_closes():
    app, _ = handheld_app()
    app.act("open_menu", "menu")
    click(app, 60, menu_row_y(2))
    click(app, 60, 4 + MENU_STEP_Y + 4 + HEADER_H / 2)  # the submenu's ◀ header
    assert panels(app) == 1
    click(app, 300, 200)  # right of the panel
    assert panels(app) == 0


def test_a_click_on_a_grid_menu_picks_the_cell():
    app, _ = handheld_app()
    app.act("open_menu", "templates")
    view = app.view
    box = view._boxes[-1]
    assert box.columns
    x = (box.left + box.pad + 2.5 * box.cell) / app.state.px(1)  # the third cell
    y = (box.top + box.pad + box.header + box.line / 2) / app.state.px(1)
    assert view.menu_click(app.state.px(x), app.state.px(y)) == ("menu_pick", "0:2")


def report_sizes(app: Any, row_height: float = 30.0, entry_width: float = 40.0) -> None:
    """Stand in for Flet's size reports: every history child, and each history line."""
    for control in app.view.history.controls:
        handler = control.on_size_change
        assert handler is not None  # the pointer is in use, so sizes are asked for
        height = control.height if control.height is not None else row_height
        handler(SimpleNamespace(width=300.0, height=height))
        body = getattr(control, "content", None)
        for detector in getattr(body, "controls", []):
            # each line is a detector (clicks, right-clicks) round the container that reports
            line = detector.content if isinstance(detector, ft.GestureDetector) else detector
            if line.on_size_change is not None:
                line.on_size_change(SimpleNamespace(width=entry_width, height=row_height / 2))


def test_a_click_on_a_history_line_picks_it_and_on_the_entry_places_the_cursor():
    app, page = handheld_app()
    for keys in (("1", "plus", "1"), ("2", "times", "3")):
        for key in (*keys, "enter"):
            app.press(key)
    app.press("4")
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    report_sizes(app)
    px = app.state.px(1)
    spacing = app.view.history.spacing
    second_row = 6 * px + spacing + 30 + spacing  # under the spacer and the first row
    app.pointer.x, app.pointer.y = 10.0, second_row + 5
    app.on_stick("tap", 0, 0)
    calculator = calculator_of(app.state.document.current)
    assert calculator is not None
    assert calculator.recall == (1, "entry")
    report_sizes(app)  # the click redrew the history, which reports its sizes again
    first_row = 6 * px + spacing + 5
    app.pointer.x, app.pointer.y = 200.0, first_row  # right of the entry: its result
    app.on_stick("tap", 0, 0)
    assert calculator.recall == (0, "result")
    entry_line = second_row + 30 + spacing + 5
    app.pointer.x, app.pointer.y = 10.0, entry_line
    app.press("esc")  # back to the entry line
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    calculator.editor.home()
    report_sizes(app)
    app.on_stick("tap", 0, 0)
    assert calculator.editor.pos == len(calculator.editor.root)  # at the end of `4`


def size_handlers(app: Any) -> list[object]:
    return [getattr(control, "on_size_change", None) for control in app.view.history.controls]


def test_history_sizes_are_asked_for_only_while_the_pointer_is_in_use():
    app, page = handheld_app()
    app.press("1")
    app.press("enter")
    assert all(handler is None for handler in size_handlers(app))
    assert app.view.history.on_scroll is not None  # the scroll offset is always followed
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    assert all(handler is not None for handler in size_handlers(app))
    app.pointer.hide()
    asyncio.run(app.steer())  # the loop ends at once and turns the reports off
    app.refresh()
    assert all(handler is None for handler in size_handlers(app))


def test_before_the_sizes_arrive_a_tap_still_selects():
    app, page = handheld_app()
    app.press("1")
    app.press("enter")
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    assert not app.view.history_click(10, 10)


def test_a_clicked_line_is_picked_where_it_is_but_a_line_picked_by_keys_is_followed():
    """Picking a line scrolls the history to it, except when a click picked it: the line is under
    the pointer or the finger, and scrolling would move it away (found in the browser)."""
    app, _ = handheld_app()
    for key in ("1", "enter", "2", "enter"):
        app.press(key)
    app.view._click_line("0:entry")
    assert app.view._follow is False
    app.refresh()  # a pointer click redraws twice: the second must not follow either
    assert app.view._follow is False
    app.press("down")  # the keys pick another line: the view follows it
    assert app.view._follow is True


def test_the_entry_lines_size_is_kept_across_redraws():
    """The entry line is one control for the page's life, and Flet reports a size only when it
    changes, so its last report must survive a redraw."""
    app, page = handheld_app()
    app.press("1")
    app.press("enter")
    app.on_stick("start", 0, 0)
    page.tasks.clear()
    report_sizes(app)
    app.refresh()  # a redraw: the rows are new controls, the entry line is not
    for control in app.view.history.controls:
        handler = getattr(control, "on_size_change", None)
        if control is not app.view.entry and handler is not None:
            height = getattr(control, "height", None) or 30.0
            handler(SimpleNamespace(width=300.0, height=height))
    assert app.view.history_click(10, 2) is not False


def test_a_redraw_at_the_end_forgets_an_old_scroll_report():
    """A user scroll is reported, but the jump back to the end on the next redraw may not be: so
    a redraw with no line picked drops the old offset and the end is assumed (found in the
    browser: a click after a wheel scroll picked the line above)."""
    app, _ = handheld_app()
    app.press("1")
    app.press("enter")
    app.view._scrolled(cast("ft.OnScrollEvent", SimpleNamespace(pixels=40.0)))
    assert app.view._scroll == 40.0
    app.press("2")  # any redraw with no line picked
    assert app.view._scroll is None


def test_a_click_keeps_the_view_where_it_was_until_another_line_is_picked():
    """Picking a line makes the history stop keeping itself at its end, and Flet then resets the
    scroll position, so after a click the view is put back where the click was made."""
    app, _ = handheld_app()
    for key in ("1", "enter", "2", "enter"):
        app.press(key)
    view = app.view
    view._scrolled(cast("ft.OnScrollEvent", SimpleNamespace(pixels=12.0)))
    view._click_line("0:entry")
    assert (view._held, view._keep) == (0, 12.0)
    app.refresh()
    assert (view._held, view._keep) == (0, 12.0)  # still the clicked line: still kept
    app.press("esc")  # nothing picked: let go
    assert (view._held, view._keep) == (None, None)


def test_the_centre_key_shows_which_way_it_steers():
    """A dot for the joystick's centre point, a finger for the touchpad."""
    state = AppState()
    keypad = Keypad(state, lambda _: None, on_stick=lambda *_: None)

    def icons(control: Any) -> list[Any]:
        found = [control.icon] if isinstance(control, ft.Icon) else []
        children = list(getattr(control, "controls", None) or [])
        children.append(getattr(control, "content", None))
        for child in children:
            if child is not None:
                found += icons(child)
        return found

    assert ft.Icons.TOUCH_APP_OUTLINED not in icons(find_stick(keypad))
    state.system.touchpad_pointer = True
    keypad = Keypad(state, lambda _: None, on_stick=lambda *_: None)
    assert ft.Icons.TOUCH_APP_OUTLINED in icons(find_stick(keypad))


def test_as_a_touchpad_the_arrow_follows_the_finger_and_stays_for_the_tap(monkeypatch):
    """Settings > Centre key pointer > Touchpad (Simon, 2026-11-30)."""
    monkeypatch.setattr(app_module, "POINTER_TICK", 0.005)
    app, page = handheld_app()
    app.state.system.touchpad_pointer = True
    mark = app.view.pointer
    app.on_stick("start", 0, 0)
    start = cast("float", mark.left)
    app.on_stick("move", 0.5, 0)
    steer = page.tasks.pop()

    async def run() -> None:
        task = asyncio.ensure_future(steer)
        await asyncio.sleep(0.05)
        moved = cast("float", mark.left)
        assert moved == pytest.approx(start + 0.5 * pointer_module.GAIN * app.pointer.width)
        await asyncio.sleep(0.05)
        assert mark.left == moved  # the finger is still: so is the arrow
        app.on_stick("end", 0, 0)
        await asyncio.sleep(0.05)
        assert mark.visible  # it waits for the tap that clicks
        app.pointer.hide()
        await asyncio.wait_for(task, 2)

    asyncio.run(run())


def test_the_layer_that_scrolls_a_menu_by_touch_listens_only_with_a_menu():
    """It covers the screen and takes up-and-down drags. With no menu open it took every drag
    on a graph that was not level, and the pan did nothing (Pixel 6, 2026-11-30)."""
    app, _ = handheld_app()
    layer = app.view.menu_layer
    assert layer.on_vertical_drag_update is not None
    assert layer.allowed_devices == [ft.PointerDeviceType.INVERTED_STYLUS]  # no finger, no mouse
    app.act("open_menu", "menu")
    assert layer.allowed_devices is None  # every kind
    click(app, 300, 200)  # right of the panel: the menu closes
    app.refresh()
    assert layer.allowed_devices == [ft.PointerDeviceType.INVERTED_STYLUS]


def test_as_a_touchpad_the_centre_key_counts_from_where_the_drag_began():
    """Flutter calls a drag a drag after about 36 px. Counted from the press, the pointer's
    first move was that far times the gain, and no small move could be made."""
    state = AppState()
    state.system.touchpad_pointer = True
    heard: list[tuple[str, float, float]] = []
    keypad = Keypad(state, lambda _: None, on_stick=lambda *a: heard.append(a))
    stick = find_stick(keypad)
    width = keypad.state.kpx(key_span(1.0))
    stick.on_pan_down(SimpleNamespace(local_position=ft.Offset(10, 10)))
    stick.on_pan_start(SimpleNamespace(local_position=ft.Offset(46, 10)))
    stick.on_pan_update(SimpleNamespace(local_position=ft.Offset(46 + width / 4, 10)))
    assert heard[1][1] == pytest.approx(0.25)


def test_the_centre_key_is_drawn_again_when_its_way_of_steering_changes():
    state = AppState()
    keypad = Keypad(state, lambda _: None, on_stick=lambda *_: None)
    before = keypad._look
    state.system.touchpad_pointer = True
    keypad.refresh()
    assert keypad._look != before


def test_the_hidden_text_box_is_on_the_page_only_in_computer_view_by_touch(monkeypatch):
    """In Handheld view on a phone it could take the focus, and the phone's own keyboard then
    opened over the keypad and shrank the view (Simon, 2026-11-30)."""
    app, _ = handheld_app()
    touch = [True]
    monkeypatch.setattr(
        type(app.shell), "offers", property(lambda _: BrowserOffers(touch=touch[0]))
    )
    app.refresh()
    assert not any(control is app.sink_box for control in app.toolbar.controls)
    app.set_mode(Mode.COMPUTER)
    assert any(control is app.sink_box for control in app.toolbar.controls)
    touch[0] = False  # a mouse and keyboard
    app.refresh()
    assert not any(control is app.sink_box for control in app.toolbar.controls)


def graphs_app() -> tuple[Any, Any, Any]:
    """Handheld view with a Graphs page showing x^2 on the standard window."""
    from cassim.graph.sampling import Window  # noqa: PLC0415

    app, page = handheld_app()
    app.state.run_action("add_page", "graphs")
    app.refresh()
    graphs = app.state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2")
    graphs.set_window(Window(-10, 10, -10, 10))
    app.refresh()
    return app, page, graphs


def point_at(app: Any, x: float, y: float) -> None:
    """Show the pointer and put its tip at (`x`, `y`) on the plot (the view's frame is the
    plot's, lower by the entry line)."""
    app.on_stick("start", 0, 0)
    app.page.tasks.clear()
    app.pointer.x, app.pointer.y = x, y + app.view.graphs_view._plot_top


def test_in_handheld_view_the_pointer_takes_a_label_moves_it_and_lets_it_go():
    """TIN-G7, FR-GRAPH-008 (Simon, 2026-12-05: "the keypad mouse/touchpad needs to work more
    like a real mouse"): a plain click of the centre key on a label only selects it; holding
    the centre key takes hold of it (R9-G1); moving the pointer drags it; the arrows move it a
    step; the centre key lets it go, with the pointer showing or hidden; ctrl+Z puts it back.
    Handheld view is scaled: the pointer's place is in the view's frame, as the plot's handles
    are."""
    app, page, graphs = graphs_app()
    assert app.state.scale != 1
    left, top, _, _ = app.view.graphs_view._label_boxes["f1"]
    point_at(app, left + 5, top + 5)
    assert app.view.pointer_shape == ""  # it has not moved over the label yet
    app.pointer_moved()
    assert app.view.pointer_shape == "grab"  # an open hand over a label (R9-J3)
    app.on_stick("tap", 0, 0)
    assert graphs.tools.grab is None  # a plain click selects
    assert graphs.selected == {("label", "f1")}
    app.on_stick("hold", 0, 0)
    held = graphs.tools.grab
    assert held is not None
    assert held.target == ("label", "f1")
    app.pointer.x += 30  # the pointer moves: the label goes with it
    app.pointer_moved()
    page.tasks.clear()
    placed = graphs.window.to_screen(*graphs.label_places["f1"], *graphs.viewport_size)
    assert placed[0] == pytest.approx(left + 30)
    for _ in range(4):
        app.press("right")  # a step each; the pointer hides
    assert not app.pointer.visible
    assert graphs.tools.grab is not None
    app.on_stick("tap", 0, 0)  # the centre key with the pointer hidden: its select lets go
    assert graphs.tools.grab is None
    moved = graphs.window.to_screen(*graphs.label_places["f1"], *graphs.viewport_size)
    assert moved[0] > placed[0]
    app.state.run_action("undo", "")
    assert "f1" not in graphs.label_places


def test_the_pointer_takes_a_curve_or_the_plane_as_a_mouse_drag_would():
    """FR-GRAPH-008, R9-G1: ctrl then a click on the parabola's arm takes it (the arrow shows
    the stretch), the curve follows the pointer and is rewritten at the next click; ctrl+click
    on empty space takes the plane, which pans as the pointer moves, and Esc lets it go with
    the pan kept (R9-G1: "the pan stayed")."""
    app, page, graphs = graphs_app()
    width, height = graphs.viewport_size
    arm = graphs.window.to_screen(-2.5, 6.25, width, height)  # the left arm: no label there
    point_at(app, *arm)
    app.pointer_moved()
    assert app.view.pointer_shape == "stretch"
    app.press("ctrl")
    app.on_stick("tap", 0, 0)
    assert not app.state.pending
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target is None  # the curve
    app.pointer.y -= 10
    app.pointer_moved()
    page.tasks.clear()
    assert graphs.tools.grab.at[1] == pytest.approx(arm[1] - 10)
    assert graphs.functions[0].expression == "x^2"  # rewritten when it is let go
    app.on_stick("tap", 0, 0)
    assert graphs.tools.grab is None
    assert graphs.functions[0].expression.endswith("*x^2")  # stretched
    window = graphs.window
    point_at(app, 30, height - 20)  # empty space
    app.pointer_moved()
    assert app.view.pointer_shape == ""
    app.on_stick("tap", 0, 0)
    assert graphs.tools.grab is None  # a plain click on nothing takes nothing
    app.on_stick("hold", 0, 0)
    assert graphs.tools.grab is not None
    assert graphs.tools.grab.target == ("plane", "")
    app.pointer.x += 20
    app.pointer_moved()
    page.tasks.clear()
    assert graphs.window.x_min < window.x_min  # the plane moved right with the pointer
    app.press("esc")
    assert graphs.tools.grab is None
    assert graphs.window != window


def test_an_arrow_with_a_curve_selected_shows_the_tip_and_the_pointer_stays():
    """FR-GRAPH-008, R10-N7: a plain click selects the curve; an arrow then shows the tip
    "Cannot accept change: Invalid input." by the pointer, the pointer stays where it is and
    the function does not change; the next key takes the tip away."""
    from cassim.devices.nspire.pages import graph_drag  # noqa: PLC0415

    app, _, graphs = graphs_app()
    width, height = graphs.viewport_size
    arm = graphs.window.to_screen(-2.5, 6.25, width, height)
    point_at(app, *arm)
    app.on_stick("tap", 0, 0)
    assert graphs.selected == {("graph", "f1")}
    assert graphs.tools.grab is None
    place = (app.pointer.x, app.pointer.y)
    for _ in range(3):
        app.press("right")
    assert app.pointer.visible
    assert (app.pointer.x, app.pointer.y) == place
    assert graphs.tools.tip == graph_drag.INVALID_INPUT
    tool = graphs.scene(width, height).layer("tool")
    assert tool is not None
    assert graph_drag.INVALID_INPUT in [getattr(shape, "text", "") for shape in tool.shapes]
    assert graphs.functions[0].expression == "x^2"
    app.press("esc")
    assert not graphs.tools.tip


def test_moving_the_pointer_after_ctrl_ends_it_so_the_click_only_selects():
    """R10-N8: keypad ctrl, then the pointer moved by the touchpad: ctrl ends (the first arrow
    after ctrl is used up and does not hide the pointer), and a click on the curve selects it
    without taking hold. ctrl then the centre key at once still takes hold."""
    app, _, graphs = graphs_app()
    width, height = graphs.viewport_size
    arm = graphs.window.to_screen(-2.5, 6.25, width, height)
    point_at(app, *arm)
    app.press("ctrl")
    assert app.state.pending == "ctrl"
    app.on_stick("move", 0.1, 0)
    assert not app.state.pending
    app.press("ctrl")
    app.press("right")  # used up: no ctrl+right, and the pointer stays
    assert not app.state.pending
    assert app.pointer.visible
    app.pointer.x, app.pointer.y = arm[0], arm[1] + app.view.graphs_view._plot_top
    app.on_stick("tap", 0, 0)
    assert graphs.tools.grab is None
    assert graphs.selected == {("graph", "f1")}
    app.press("esc")
    app.on_stick("start", 0, 0)
    app.pointer.x, app.pointer.y = arm[0], arm[1] + app.view.graphs_view._plot_top
    app.press("ctrl")
    app.on_stick("tap", 0, 0)
    assert graphs.tools.grab is not None
