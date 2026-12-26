# Requirements traced here: FR-SHEET-001, FR-DOC-003
"""Resize row height on a Lists & Spreadsheet page."""

from __future__ import annotations

from cassim.device.keys import Action
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.menus import _RESIZE, SHEET_ROW, MenuItem
from cassim.devices.nspire.pages.spreadsheet import (
    DEFAULT_HEIGHT,
    HEIGHT_STEP,
    MAX_HEIGHT,
    Spreadsheet,
    spreadsheet_of,
)
from cassim.devices.nspire.sheet_scene import FORMULA, HEAD, cell_at, sheet_scene
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.scene import Label
from cassim.sheet.refs import ROWS

TOP = HEAD + FORMULA
TALL = DEFAULT_HEIGHT + 2 * HEIGHT_STEP


def sheet_state() -> tuple[AppState, Spreadsheet]:
    state = AppState()
    state.run_action("add_page", PageKind.SPREADSHEET)
    sheet = spreadsheet_of(state.document.current)
    assert sheet is not None
    for text in ("1", "2", "3"):
        for key in (*text, "Enter"):
            state.key_event(key)
    sheet.set_window(6, 4)
    return state, sheet


def resize(state: AppState, sheet: Spreadsheet, row: int, *keys: Action) -> None:
    sheet.go((0, row))
    state.run_action("sheet", "resize_row")
    for key in keys:
        state.run_action(key)


def test_down_makes_a_row_taller_and_up_shorter() -> None:
    state, sheet = sheet_state()
    resize(state, sheet, 2, "down", "down", "down", "up", "enter")
    assert (sheet.mode, sheet.heights) == (None, {2: TALL})
    resize(state, sheet, 2, "up", "up", "up", "enter")
    assert sheet.heights == {}  # never less than a line of text
    resize(state, sheet, 2, *(("down",) * 60), "enter")
    assert sheet.height(2) == MAX_HEIGHT


def test_a_name_cell_has_no_row_to_resize() -> None:
    state, sheet = sheet_state()
    for row, live in ((-1, False), (0, False), (1, True)):
        sheet.go((0, row))
        for menu in (SHEET_ROW, MenuItem("Menu", items=(_RESIZE,))):
            found = sheet.adjust_menu(menu)
            items = found.items if menu is SHEET_ROW else found.items[0].items
            assert [item.enabled for item in items if item.arg == "resize_row"] == [live]
    sheet.go((0, 0))
    state.run_action("sheet", "resize_row")
    assert sheet.mode is None


def test_a_resize_is_one_undo_step() -> None:
    state, sheet = sheet_state()
    resize(state, sheet, 2, "down", "down", "enter")
    resize(state, sheet, 3, "enter")  # nothing changed: no step
    state.run_action("undo")
    assert sheet.heights == {}
    assert sheet.entry_text((0, 3)) == "3"
    state.run_action("redo")
    assert sheet.heights == {2: TALL}


def test_a_height_moves_with_its_row() -> None:
    state, sheet = sheet_state()
    resize(state, sheet, 2, "down", "down", "enter")
    sheet.go((0, 1))
    state.run_action("sheet", "insert_row")
    assert sheet.heights == {3: TALL}
    state.run_action("sheet", "delete_row")
    assert sheet.heights == {2: TALL}
    sheet.go((0, 2))
    state.run_action("sheet", "delete_row")
    assert sheet.heights == {}


def test_the_cursor_stays_on_show_past_tall_rows() -> None:
    _, sheet = sheet_state()
    sheet._set_heights({5: 60, 9: 90, ROWS: 40})
    for row in (4, 7, 10, 9, 3, ROWS, 1):
        sheet.go((0, row))
        assert sheet.top <= row < sheet.top + sheet.rows_shown
        shown = range(sheet.top, sheet.top + sheet.rows_shown)
        assert sum(map(sheet.height, shown)) <= sheet.room or len(shown) == 1
    sheet.drag(f"0,{ROWS}")  # the last row can be scrolled to, whole
    assert sheet.top + sheet.rows_shown - 1 == ROWS


def test_the_drawing_and_a_tap_agree_on_where_a_row_is() -> None:
    state, sheet = sheet_state()
    resize(state, sheet, 2, "down", "down", "enter")
    screen = sheet.screen()
    third = TOP + DEFAULT_HEIGHT + TALL
    assert cell_at(40, third - 1, screen, 1) == (0, 2)
    assert cell_at(40, third + 1, screen, 1) == (0, 3)
    layers = {layer.name: layer.shapes for layer in sheet_scene(screen, 1, 300, 200).layers}
    cells = [s for s in layers["cells"] if isinstance(s, Label)]
    assert [(s.text.split(), s.y) for s in cells] == [(["1", "2"], TOP + 2), (["3"], third + 2)]


def test_heights_are_kept_in_a_file() -> None:
    state, sheet = sheet_state()
    resize(state, sheet, 2, "down", "down", "enter")
    again = spreadsheet_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.heights == {2: TALL}


def test_page_down_moves_past_a_row_that_fills_the_page() -> None:
    state, sheet = sheet_state()
    sheet._set_heights({1: MAX_HEIGHT, 2: MAX_HEIGHT})
    sheet.set_window(1, 4)
    sheet.go((0, 1))
    assert sheet.rows_shown == 1
    state.run_action("page_down")
    assert sheet.cursor == (0, 2)
    state.run_action("page_up")
    assert sheet.cursor == (0, 1)
