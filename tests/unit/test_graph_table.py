# Requirements traced here: FR-GRAPH-002
"""The split-screen table of a Graphs page (PLAN.md M4 4e), as the emulator showed it: graphs2
and graphs3 (D17, D28), graphs5 (R5-H12) and graphs6 (R6-D6)."""

from typing import Any

import flet as ft
import pytest

from cassim.app.theme import DARK
from cassim.core.session import Session
from cassim.device.keys import Binding
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.keymap import COMPUTER, HANDHELD
from cassim.devices.nspire.pages import graph_table
from cassim.devices.nspire.pages.graph_table import GraphTable, number_text
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.devices.nspire.ui.state import AppState
from cassim.doc.serialize import dumps
from cassim.graph.sampling import Window


def _page(*expressions: str) -> tuple[AppState, Graphs]:
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for index, expression in enumerate(expressions):
        graphs.submit(index, expression)
    state.key_event("Escape")  # the entry line away
    return state, graphs


def _labels(state: AppState) -> list[tuple[str, str, bool]]:
    assert state.menu is not None
    return [(item.key, item.label, item.enabled) for item in state.menu.root.items]


def test_ctrl_t_opens_the_table_beside_the_graph_and_closes_it() -> None:
    assert HANDHELD["ctrl+t"] == Binding("graphs", "table")
    assert COMPUTER["ctrl+t"] == Binding("graphs", "table")
    state, graphs = _page("4-x^2", "x+1")
    window = graphs.window
    state.key_event("t", ctrl=True)
    table = graphs.table
    assert table is not None
    assert table.columns == ["f1", "f2"]
    assert (table.start, table.step) == (0.0, 1.0)  # the dialog's defaults (D28)
    assert table.focused  # the table has the keys (teal border on the device)
    assert graph_table.cells(graphs)[:3] == [
        ("0.", ["4.", "1."]),
        ("1.", ["3.", "2."]),
        ("2.", ["0.", "3."]),
    ]
    assert graph_table.expression(graphs, "f1") == "4-x^2"  # its column's header
    state.key_event("t", ctrl=True)
    assert graphs.table is None
    assert graphs.window == window  # the window is left as it was


def test_no_table_without_a_function() -> None:
    state, graphs = _page()
    state.run_action("graphs", "table")
    assert graphs.table is None
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    table = next(item for item in state.menu.root.items if item.label == "Table")
    assert (table.key, table.enabled) == ("7", False)  # greyed (graphs D1)


def test_the_graphs_menu_has_split_screen_and_remove_table() -> None:
    state, graphs = _page("x^2")
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    table = next(item for item in state.menu.root.items if item.label == "Table")
    assert [(item.key, item.label, item.hint, item.enabled) for item in table.items] == [
        ("1", "Split-screen table", "Ctrl+T", True),
        ("2", "Remove table", "Ctrl+T", False),  # greyed until a table shows (R6-D6)
    ]
    state.menu = None
    state.run_action("graphs", "table")
    assert graphs.table is not None


def test_with_the_table_focused_menu_is_the_tables() -> None:
    """graphs3 D28: 1 Actions, 2 Table (1 Remove Table, 2 Delete Column, 3 Choose…,
    4 Edit Expression, 5 Edit Table Settings…)."""
    state, _ = _page("x^2")
    state.run_action("graphs", "table")
    state.run_action("open_menu", "menu")
    assert _labels(state) == [("1", "Actions", False), ("2", "Table", True)]
    assert state.menu is not None
    table = state.menu.root.items[1]
    assert [(item.key, item.label) for item in table.items] == [
        ("1", "Remove table"),
        ("2", "Delete column"),
        ("3", "Choose…"),
        ("4", "Edit expression"),
        ("5", "Edit table settings…"),
    ]
    state.menu = None
    state.run_action("graphs", "table_focus:graph")  # a tap on the plot
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    assert state.menu.root.items[0].label == "Actions"
    assert len(state.menu.root.items) > 2  # the Graphs menu again


def test_up_from_the_first_row_shows_the_rows_before_it() -> None:
    """graphs3 D17: Up showed 0., then -1., -2., with no limit at the top."""
    state, graphs = _page("x^2-2")
    state.run_action("graphs", "table")
    for _ in range(3):
        state.key_event("ArrowUp")
    table = graphs.table
    assert table is not None
    assert (table.row, table.top) == (-3, -3)
    assert graph_table.cells(graphs)[0] == ("-3.", ["7."])
    assert graph_table.selected_text(graphs) == "7."  # the line under the table
    state.key_event("ArrowLeft")
    assert graph_table.selected_text(graphs) == "-3."


def test_right_past_the_last_column_asks_for_a_function_to_add() -> None:
    """graphs3 D17: Right from the last function column opens the chooser at once."""
    state, graphs = _page("x^2", "x^3")
    graphs.table = GraphTable(["f1"])
    state.key_event("ArrowRight")
    assert state.menu is not None
    assert [item.label for item in state.menu.root.items] == ["f1(x)=x^2", "f2(x)=x^3"]
    state.menu = None
    state.run_action("graphs", "table_choose:f2")
    assert graphs.table.columns == ["f1", "f2"]
    state.run_action("graphs", "table_choose:f1")  # Choose… on a column replaces it
    assert graphs.table.columns == ["f1", "f1"]
    state.run_action("graphs", "table_delete")
    assert graphs.table.columns == ["f1"]


def test_edit_table_settings_sets_the_start_and_the_step() -> None:
    """graphs2 D17: Start -2 and Step 0.5 gave rows -2., -1.5, -1. ..."""
    state, graphs = _page("4-x^2", "x+1")
    state.run_action("graphs", "table")
    asked: list[Any] = []
    state.show_wizard = asked.append
    state.run_action("graphs", "dialog:table")
    (wizard,) = asked
    assert wizard.title == "Table"
    assert [(field.label, field.default) for field in wizard.fields] == [
        ("Table start", "0."),
        ("Table step", "1."),
        ("Independent", "auto"),
        ("Dependent", "auto"),
    ]
    assert graph_table.settings_problems({"start": "a", "step": "0"}) == [
        "Table start: enter a number",
        "Table step: enter a number other than 0",
    ]
    (binding,) = wizard.steps({"start": "-2", "step": "0.5"})
    state.run(binding)
    assert graph_table.cells(graphs)[:4] == [
        ("-2.", ["0.", "-1."]),
        ("-1.5", ["1.75", "-0.5"]),
        ("-1.", ["3.", "0."]),
        ("-0.5", ["3.75", "0.5"]),
    ]


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (1.0, "1."),
        (-0.5, "-0.5"),
        (1.682941969615793, "1.682942"),
        (0.0, "0."),
        (1.5e12, "1.5ᴇ12"),
        (0.00002, "2.ᴇ-5"),
        (None, "undef"),
        (float("inf"), "undef"),
    ],
)
def test_a_table_cell_shows_seven_significant_digits(value: float | None, text: str) -> None:
    assert number_text(value) == text


def test_the_table_is_kept_with_the_page() -> None:
    state, graphs = _page("x^2")
    state.run_action("graphs", "table")
    assert graphs.table is not None
    graphs.table.start, graphs.table.step = -1.0, 0.25
    again = graphs_of(loads(dumps(state.document)).current)
    assert again is not None
    assert again.table is not None
    assert (again.table.columns, again.table.start, again.table.step) == (["f1"], -1.0, 0.25)
    assert GraphTable.load({"columns": ["f1"], "start": 0, "step": 0}) is None
    assert GraphTable.load({"columns": [1], "start": 0, "step": 1}) is None


def test_the_view_splits_the_page_and_a_tap_or_a_drag_works_the_table() -> None:
    actions: list[tuple[str, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    graphs.set_window(Window(-10, 10, -10, 10))
    view.refresh(graphs, 400, 440)
    assert not view.table.control.visible
    assert view._width == 400
    graph_table.toggle(graphs)
    view.refresh(graphs, 400, 440)
    assert view.table.control.visible
    assert view._width == 200  # the plot takes the left half
    assert graphs.table is not None
    assert graphs.table.rows_shown > 10
    column = view.table.control.content
    assert isinstance(column, ft.Column)
    body = column.controls[0]
    assert isinstance(body, ft.GestureDetector)
    rows = body.content
    assert isinstance(rows, ft.Column)
    first = rows.controls[2]  # under the two header rows
    assert isinstance(first, ft.Row)
    cell = first.controls[1]
    assert isinstance(cell, ft.Container)
    assert cell.on_click is not None
    cell.on_click(None)  # type: ignore[arg-type]
    view.table._scroll_pixels(45)  # two rows and a bit
    view._tap(ft.TapEvent(name="tap", control=view.plot, local_position=ft.Offset(5, 5)))
    assert actions == [
        ("graphs", "table_tap:0,1"),
        ("graphs", "table_scroll:2"),
        ("graphs", "table_focus:graph"),
    ]
