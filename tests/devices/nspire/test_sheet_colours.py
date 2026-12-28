# Requirements traced here: FR-SHEET-001, FR-DOC-003
"""Color ▸ Fill color and Text color on a Lists & Spreadsheet page."""

from __future__ import annotations

import flet as ft
import pytest

from cassim.app.cassim_menu import LOCK_MARK, mark_control
from cassim.device.menu import MenuItem
from cassim.devices.nspire.document import PageKind, loads
from cassim.devices.nspire.pages.sheet_colours import EVERY, SheetColours
from cassim.devices.nspire.pages.spreadsheet import Spreadsheet, spreadsheet_of
from cassim.devices.nspire.sheet_scene import FILL_OPACITY, sheet_scene
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.scene import Fill, Label
from cassim.sheet.refs import COLUMNS, ROWS


def sheet_state() -> tuple[AppState, Spreadsheet]:
    state = AppState()
    state.run_action("add_page", PageKind.SPREADSHEET)
    sheet = spreadsheet_of(state.document.current)
    assert sheet is not None
    for text in ("1", "2", "3"):
        for key in (*text, "Enter"):
            state.key_event(key)
    sheet.go((0, 1))
    return state, sheet


def fills(sheet: Spreadsheet) -> dict[tuple[int, int], str]:
    return sheet.screen().fills


def test_the_last_colour_given_is_the_one_that_shows() -> None:
    colours = SheetColours()
    colours.paint("fill", (1, 2, 1, 2), "graph_red")
    colours.paint("fill", (0, 2, COLUMNS - 1, 2), "graph_blue")  # row 2, over the cell
    assert colours.of("fill", 1, 2) == "graph_blue"
    colours.paint("fill", (1, 1, 1, ROWS), "graph_green")  # column B, over the row
    shown = [colours.of("fill", c, 2) for c in range(3)]
    assert shown == ["graph_blue", "graph_green", "graph_blue"]
    colours.paint("fill", (1, 5, 1, 5), "")  # no colour, in a coloured column
    assert [colours.of("fill", 1, r) for r in (4, 5, 6)] == ["graph_green", "", "graph_green"]
    assert colours.of("text", 1, 2) == ""


def test_colours_move_with_their_cells() -> None:
    colours = SheetColours()
    colours.paint("fill", (1, 3, 1, 3), "graph_red")
    colours.paint("text", (2, 1, 2, ROWS), "graph_blue")
    colours.shift("row", 0, 3, 1)
    assert (colours.of("fill", 1, 3), colours.of("fill", 1, 4)) == ("", "graph_red")
    colours.shift("column", 0, 1, 1)
    assert colours.of("fill", 2, 4) == "graph_red"
    assert colours.of("text", 3, 99) == "graph_blue"
    colours.shift("cell", 2, 1, -1)
    assert colours.of("fill", 2, 3) == "graph_red"
    colours.shift("cell", 1, 1, -1)  # another column's cells
    assert colours.of("fill", 2, 3) == "graph_red"
    colours.move_column(2, 0)
    assert (colours.of("fill", 0, 3), colours.of("text", 3, 1)) == ("graph_red", "graph_blue")
    colours.shift("row", 0, 3, -1)
    assert not colours.dump().get("fill")


def test_the_menu_colours_a_cell_and_undo_takes_it_off() -> None:
    state, sheet = sheet_state()
    state.run_action("context_menu", "")
    for key in ("b", "1", "3"):  # Color ▸ Fill color ▸ Red
        state.key_event(key)
    assert fills(sheet) == {(0, 1): "graph_red"}
    state.run_action("sheet", "colour:text:graph_blue")
    assert sheet.screen().inks == {(0, 1): "graph_blue"}
    state.key_event("z", ctrl=True)
    assert (fills(sheet), sheet.screen().inks) == ({(0, 1): "graph_red"}, {})
    state.key_event("z", ctrl=True)
    assert fills(sheet) == {}
    assert sheet.cells[(0, 3)] == ("entry", "3")  # the numbers are as they were
    state.key_event("y", ctrl=True)
    assert fills(sheet) == {(0, 1): "graph_red"}


@pytest.mark.parametrize("where", ["name", "column"])
def test_a_name_cell_or_a_column_colours_the_whole_column(where: str) -> None:
    state, sheet = sheet_state()
    if where == "name":
        sheet.go((0, -1))
    else:
        sheet.select_whole("column")
    state.run_action("sheet", "colour:fill:graph_green")
    assert sheet.colours.dump() == {"fill": [[0, EVERY, "graph_green"]]}
    state.run_action("sheet", "colour:fill:")
    assert fills(sheet) == {}


def test_a_row_put_in_or_taken_out_and_a_moved_column_take_the_colours_along() -> None:
    state, sheet = sheet_state()
    sheet.go((0, 2))
    state.run_action("sheet", "colour:fill:graph_red")
    sheet.go((0, 1))
    state.run_action("sheet", "insert_row")
    assert list(fills(sheet)) == [(0, 3)]
    assert sheet.cells[(0, 3)] == ("entry", "2")
    state.run_action("sheet", "move_column")
    for key in ("Arrow Right", "Arrow Right", "Enter"):
        state.key_event(key)
    ((column, row),) = fills(sheet)
    assert sheet.cells[(column, row)] == ("entry", "2")
    sheet.go((column, 1))
    state.run_action("sheet", "delete_cell")
    assert list(fills(sheet)) == [(column, 2)]


def test_the_colours_are_saved_with_the_page() -> None:
    state, sheet = sheet_state()
    state.run_action("sheet", "colour:fill:graph_orange")
    state.run_action("sheet", "colour:text:graph_brown")
    again = spreadsheet_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.colours.dump() == sheet.colours.dump() != {}


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {"fill": 3},
        {"fill": [[0, 0, "graph_red"], [0, 1, "nope"], [0, 1], [99999, 1, ""]]},
    ],
)
def test_a_file_with_colours_that_make_no_sense_still_opens(data: object) -> None:
    assert SheetColours.load(data).dump() == {}


def test_the_drawing_has_a_rectangle_for_a_run_and_a_label_for_each_ink() -> None:
    state, sheet = sheet_state()
    sheet.anchor, sheet.cursor = (0, 1), (0, 2)
    state.run_action("sheet", "colour:fill:graph_red")
    sheet.anchor, sheet.cursor = None, (0, 3)
    state.run_action("sheet", "colour:text:graph_blue")
    layers = {layer.name: layer.shapes for layer in sheet_scene(sheet.screen(), 1, 300, 200).layers}
    (fill,) = (s for s in layers["grid"] if isinstance(s, Fill) and s.opacity == FILL_OPACITY)
    ys = [y for _, y in fill.points]
    assert max(ys) - min(ys) == 34  # two rows
    inks = {s.colour: s.text.split() for s in layers["cells"] if isinstance(s, Label)}
    assert inks == {"ink": ["1", "2"], "graph_blue": ["3"]}


def coloured_sheet() -> tuple[AppState, Spreadsheet]:
    """1, 2, 3 in A, with A2 red and its text blue."""
    state, sheet = sheet_state()
    sheet.go((0, 2))
    state.run_action("sheet", "colour:fill:graph_red")
    state.run_action("sheet", "colour:text:graph_blue")
    return state, sheet


def test_copy_and_paste_take_the_colours_in_one_undo_step() -> None:
    """Emulator run 14, R14-BV5."""
    state, sheet = coloured_sheet()
    state.run_action("copy")
    sheet.go((3, 4))
    state.run_action("paste")
    assert sheet.cells[(3, 4)] == ("entry", "2")
    assert (sheet.colours.of("fill", 3, 4), sheet.colours.of("text", 3, 4)) == (
        "graph_red",
        "graph_blue",
    )
    state.run_action("undo")
    assert (3, 4) not in sheet.cells
    assert sheet.colours.of("fill", 3, 4) == ""
    assert sheet.colours.of("fill", 0, 2) == "graph_red"


def test_cut_takes_the_colours_away_with_the_cells() -> None:
    """Emulator run 14, R14-BV5; Del leaves them."""
    state, sheet = coloured_sheet()
    state.run_action("cut")
    assert (0, 2) not in sheet.cells
    assert not fills(sheet)
    sheet.go((2, 4))
    state.run_action("paste")
    assert fills(sheet) == {(2, 4): "graph_red"}
    state.run_action("undo")
    state.run_action("undo")
    assert (sheet.cells[(0, 2)], fills(sheet)) == (("entry", "2"), {(0, 2): "graph_red"})
    sheet.go((0, 2))
    sheet.clear()
    assert fills(sheet) == {(0, 2): "graph_red"}


def test_an_empty_cells_colour_is_cut_and_pasted_too() -> None:
    state, sheet = sheet_state()
    sheet.go((1, 5))
    state.run_action("sheet", "colour:fill:graph_green")
    state.run_action("cut")
    assert not fills(sheet)
    sheet.go((2, 1))
    state.run_action("paste")
    assert fills(sheet) == {(2, 1): "graph_green"}
    state.run_action("undo")
    assert not fills(sheet)


def test_fill_repeats_the_colours() -> None:
    """Emulator run 14, R14-BV5: A2 filled to A4; a block is repeated as its cells are."""
    state, sheet = coloured_sheet()
    sheet.go((0, 1))
    sheet.anchor, sheet.cursor = (0, 1), (0, 2)
    state.run_action("sheet", "fill")
    for _ in range(3):
        state.run_action("down")
    state.run_action("enter")
    assert [sheet.cells[(0, r)][1] for r in range(1, 6)] == ["1", "2", "1", "2", "1"]
    assert fills(sheet) == {(0, 2): "graph_red", (0, 4): "graph_red"}


def test_a_paste_that_asks_first_colours_only_after_ok() -> None:
    """Over a formula column the engine asks (Data Loss): nothing is coloured until OK."""
    state, sheet = coloured_sheet()
    sheet.link.send(sheet.op("formula", column=1, text="a", choose={}))
    sheet.update()
    state.run_action("copy")
    sheet.go((1, 1))
    state.run_action("paste")
    assert [dialog.title for dialog in sheet.dialogs] == ["Data Loss"]
    assert (1, 1) not in fills(sheet)
    then = sheet.dialogs.pop().then
    assert then is not None
    state.run_action(then.action, then.arg)
    assert fills(sheet)[(1, 1)] == "graph_red"


def test_a_change_to_a_locked_list_is_refused_with_its_colours_and_heights() -> None:
    """Emulator run 14, R14-BN4: `Lock l2`, then a column named l2 is taken; typing in it, and
    putting a row in, are refused, and the list stays as it is (FR-CAT-002)."""
    state, sheet = coloured_sheet()
    session = sheet.session
    session.eval("l2:={1,2}")
    session.eval("Lock l2")
    sheet.link.send(sheet.op("name", column=1, text="l2", choose={}))
    sheet.update()
    assert not sheet.dialogs
    assert [sheet.cells[(1, r)][1] for r in (1, 2)] == ["1", "2"]
    sheet.go((1, 1))
    for key in ("9", "Enter"):
        state.key_event(key)
    assert [dialog.title for dialog in sheet.dialogs] == ["Error"]
    sheet.dialogs.clear()
    state.key_event("Escape")
    assert sheet.cells[(1, 1)] == ("entry", "1")
    sheet.go((0, 1))
    state.run_action("sheet", "insert_row")
    assert [dialog.title for dialog in sheet.dialogs] == ["Error"]
    sheet.dialogs.clear()
    assert fills(sheet) == {(0, 2): "graph_red"}
    assert session.eval("l2").text == "{1,2}"
    sheet.go((3, 1))  # another column is free
    for key in ("7", "Enter"):
        state.key_event(key)
    assert sheet.cells[(3, 1)] == ("entry", "7")
    session.eval("unLock l2")
    sheet.go((1, 1))
    for key in ("9", "Enter"):
        state.key_event(key)
    assert session.eval("l2").text == "{9,2}"


def test_doc_edit_color_is_live_on_a_sheet() -> None:
    """Emulator run 14, R14-BV7: Line color greyed, Fill and Text color live."""
    state, sheet = sheet_state()

    def color() -> MenuItem:
        root = state._menu_root("doc")
        assert root is not None
        (edit,) = (part for part in root.items if part.label == "Edit")
        (found,) = (part for part in edit.items if part.label == "Color")
        return found

    assert [(item.label, item.enabled) for item in color().items] == [
        ("Line color", False),
        ("Fill color", True),
        ("Text color", True),
    ]
    red = color().items[1].items[2]
    assert red.action
    state.run_action(red.action, red.arg)
    assert fills(sheet) == {(0, 1): "graph_red"}
    state.run_action("add_page", PageKind.GRAPHS)
    assert not any(item.enabled for item in color().items)


def test_a_locked_variable_has_a_padlock_in_the_var_list() -> None:
    """Emulator run 14, R14-BN6 (FR-CAT-002): on a sheet's cells and on its name cells."""
    state, sheet = sheet_state()
    sheet.session.eval("a1b:={1,2}")
    sheet.session.eval("k:=5")
    sheet.session.eval("Lock a1b")
    for cell in ((0, 1), (3, -1)):
        sheet.go(cell)
        menu = state._variables_menu()
        assert menu is not None
        assert [(item.label, item.mark) for item in menu.items] == [("a1b", LOCK_MARK), ("k", "")]
    icon = mark_control(LOCK_MARK, 10).content
    assert isinstance(icon, ft.Icon)
    assert icon.icon == ft.Icons.LOCK_OUTLINE
