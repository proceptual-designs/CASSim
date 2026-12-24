"""FR-GRAPH-005: the function table over a Lists & Spreadsheet page (ctrl+T; Data run 8)."""

from cassim.app.theme import DARK
from cassim.devices.nspire.pages import graph_table
from cassim.devices.nspire.ui.graph_table_view import GraphTableView
from cassim.devices.nspire.ui.state import AppState


def _state(*functions: str) -> AppState:
    state = AppState()
    state.show_wizard = lambda _: None
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    for index, text in enumerate(functions):
        graphs.submit(index, text)
    state.run_action("add_page", "spreadsheet")
    assert state.sheet is not None
    return state


def test_ctrl_t_shows_the_problems_functions_and_goes_back() -> None:
    state = _state("x^2", "x+1")
    state.run_action("graphs", "table")
    table = state.sheet_table()
    assert table is not None
    assert table.table is not None
    assert table.table.columns == ["f1", "f2"]
    assert graph_table.cells(table)[2] == ("2.", ["4.", "3."])
    state.key_event("Arrow Down")
    assert table.table.row == 1
    state.key_event("5")  # not typed into the sheet beneath
    assert state.sheet is not None
    assert state.sheet.editing is None
    state.key_event("F2")
    assert state.menu is not None
    assert state.menu.root.label == "Table"
    state.menu = None
    state.run_action("graphs", "table_settings:0.0,0.5")
    assert graph_table.cells(table)[1][0] == "0.5"
    view = GraphTableView(DARK, lambda *_: None, lambda: 1.0)
    view.refresh(table, 318, 212)
    assert view.control.visible
    state.run_action("graphs", "table")
    assert state.sheet_table() is None


def test_the_menu_opens_it_and_a_problem_with_no_functions_says_so() -> None:
    state = _state()
    for key in ("F2", "5", "1"):
        state.key_event(key)
    assert state.sheet_table() is None
    assert state.sheet is not None
    assert state.sheet.dialogs[-1].message == graph_table.NO_FUNCTIONS


def test_a_function_deleted_meanwhile_leaves_the_table() -> None:
    state = _state("x", "2x")
    state.run_action("graphs", "table")
    problem = state.document.problems[0]
    graph_table.problem_functions(problem)[0].expression = ""
    table = state.sheet_table()
    assert table is not None
    assert table.table is not None
    assert table.table.columns == ["f2"]
