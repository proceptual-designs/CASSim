"""The list template and row/column selection in a matrix (M2d, FR-CALC-004)."""

from __future__ import annotations

from cassim.device.editor import Editor, Kind, Template
from cassim.device.keys import Binding
from cassim.devices.nspire.keymap import COMPUTER
from cassim.devices.nspire.pages.calculator import Calculator


def matrix(rows: int, cols: int, *cells: str) -> Editor:
    """A rows x cols matrix with `cells` typed in reading order, the cursor in the last cell."""
    editor = Editor()
    editor.insert_template(Kind.MATRIX, (rows, cols))
    for index, cell in enumerate(cells):
        editor.insert_text(cell)
        if index < len(cells) - 1:
            editor.tab()
    return editor


class TestList:
    def test_a_comma_starts_the_next_element(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 1))
        editor.insert_text("1,2,3")
        assert editor.linear() == "{1,2,3}"
        assert len(_list(editor).slots) == 3

    def test_a_comma_splits_the_element_at_the_cursor(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 1))
        editor.insert_text("12")
        editor.left()
        editor.insert(",")
        assert editor.linear() == "{1,2}"
        editor.insert_text("x")  # the cursor is at the start of the second element
        assert editor.linear() == "{1,x2}"

    def test_backspace_at_the_start_of_an_element_undoes_the_comma(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 1))
        editor.insert_text("1,2")
        editor.left()
        editor.backspace()
        assert editor.linear() == "{12}"
        assert editor.path == [(0, 0)]
        assert editor.pos == 1

    def test_backspace_in_the_first_element_keeps_the_old_dissolve(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 1))
        editor.insert_text("5")
        editor.left()
        editor.backspace()  # highlights the template, as for any non-empty template
        assert editor.selected

    def test_tab_visits_each_element_then_leaves(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 3))
        editor.insert_text("a")
        editor.tab()
        editor.insert_text("b")
        editor.tab()
        editor.insert_text("c")
        editor.tab()
        editor.insert_text("+1")
        assert editor.linear() == "{a,b,c}+1"

    def test_a_term_before_a_list_gets_a_star(self):
        editor = Editor("2")
        editor.insert_template(Kind.LIST, (1, 2))
        assert editor.linear() == "2*{,}"

    def test_latex_has_braces_and_the_elements(self):
        editor = Editor()
        editor.insert_template(Kind.LIST, (1, 2))
        assert editor.latex(cursor=False) == r"\left\{\square,\,\square\right\}"

    def test_the_list_key_action_takes_a_count(self):
        calc = Calculator()
        calc.perform(_template("list:4"))
        assert len(_list(calc.editor).slots) == 4


class TestSelectCells:
    """A block of cells from the cursor's cell (emulator run 9, R9-D4; FR-CALC-004)."""

    def test_first_press_takes_the_cursors_cell_and_the_next(self):
        editor = matrix(2, 2, "1", "2", "3", "4")
        editor.path[-1] = (0, 0)
        editor.select_cells("row", 1)  # shift+Down: down the column
        assert editor.selected_cells() == [0, 2]

    def test_a_second_press_grows_it_and_back(self):
        editor = matrix(3, 3, *"123456789")
        editor.path[-1] = (0, 3)  # the 4
        editor.select_cells("col", 1)
        editor.select_cells("col", 1)
        assert editor.selected_cells() == [3, 4, 5]
        editor.select_cells("col", -1)
        assert editor.selected_cells() == [3, 4]

    def test_it_stops_at_the_edges(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 0)
        editor.select_cells("row", -1)
        editor.select_cells("row", -1)
        assert editor.selected_cells() == [0]

    def test_both_ways_make_a_block(self):
        editor = matrix(3, 3, *"123456789")
        editor.path[-1] = (0, 0)
        editor.select_cells("col", 1)
        editor.select_cells("row", 1)
        assert editor.selected_cells() == [0, 1, 3, 4]

    def test_outside_a_matrix_it_does_nothing(self):
        editor = Editor("12")
        editor.select_cells("row", 1)
        assert editor.cell_sel is None

    def test_arrows_and_clicks_drop_it(self):
        for drop in (lambda e: e.left(), lambda e: e.right(), lambda e: e.place([], 0)):
            editor = matrix(2, 2, *"1234")
            editor.select_cells("row", -1)
            drop(editor)
            assert editor.cell_sel is None
            assert editor.linear() == "[1,2;3,4]"

    def test_copy_gives_a_matrix_of_the_selected_rows(self):
        editor = matrix(3, 2, *"123456")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.select_cells("row", 1)
        (part,) = editor.selection()
        assert isinstance(part, Template)
        assert (part.kind, part.cols, len(part.slots)) == (Kind.MATRIX, 2, 4)
        copy_editor = Editor()
        copy_editor.paste([part])
        assert copy_editor.linear() == "[3,4;5,6]"

    def test_copy_a_column_is_a_matrix_one_wide(self):
        editor = matrix(2, 3, *"123456")
        editor.path[-1] = (0, 1)
        editor.select_cells("row", 1)
        (part,) = editor.selection()
        assert isinstance(part, Template)
        assert (part.cols, len(part.slots)) == (1, 2)
        copy_editor = Editor()
        copy_editor.paste([part])
        assert copy_editor.linear() == "[2;5]"

    def test_typing_replaces_the_selected_cells(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.insert_text("9")
        assert editor.linear() == "[1,2;9,]"

    def test_backspace_removes_a_whole_selected_row(self):
        editor = matrix(3, 2, *"123456")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.backspace()
        assert editor.linear() == "[1,2;5,6]"
        assert editor.cell_sel is None
        assert editor.path == [(0, 2)]  # the row that closed up into its place

    def test_delete_removes_a_whole_selected_column(self):
        editor = matrix(2, 3, *"123456")
        editor.path[-1] = (0, 1)
        editor.select_cells("row", 1)
        editor.delete()
        assert editor.linear() == "[1,3;4,6]"
        assert _matrix(editor).cols == 2

    def test_part_of_a_row_is_only_emptied_and_stays_selected(self):
        """R9-D4: `4 5` selected in [1,2,3;4,5,6;7,8,9], del leaves the size; again, no change."""
        editor = matrix(3, 3, *"123456789")
        editor.path[-1] = (0, 4)
        editor.select_cells("col", -1)
        editor.backspace()
        assert editor.linear() == "[1,2,3;,,6;7,8,9]"
        assert editor.selected_cells() == [3, 4]
        editor.backspace()
        assert editor.linear() == "[1,2,3;,,6;7,8,9]"

    def test_removing_the_last_row_clamps_the_cursor(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.backspace()
        assert editor.linear() == "[1,2]"
        assert editor.path == [(0, 0)]

    def test_removing_every_cell_only_empties_them(self):
        editor = matrix(1, 2, "1", "2")
        editor.select_cells("col", -1)
        editor.backspace()
        assert editor.linear() == "[,]"

    def test_paste_a_row_over_a_row(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 0)
        editor.select_cells("col", 1)
        part = editor.selection()
        editor.cell_sel = None
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.paste(part)
        assert editor.linear() == "[1,2;1,2]"

    def test_paste_of_another_shape_nests(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        editor.paste([Template(Kind.MATRIX, [[], [], []], 3)])
        assert editor.linear() == "[1,2;[,,],]"

    def test_cut_empties_the_cells(self):
        editor = matrix(2, 2, *"1234")
        editor.path[-1] = (0, 2)
        editor.select_cells("col", 1)
        nodes = editor.cut()
        assert len(nodes) == 1
        assert editor.linear() == "[1,2;,]"


def _nspire_matrix(*cells: str, at: int) -> Editor:
    """A 3x3 matrix on the Nspire's rules, the cursor at the end of cell `at`."""
    editor = matrix(3, 3, *cells)
    editor.cell_arrows = True
    editor.path[-1] = (0, at)
    editor.pos = len(editor.row())
    return editor


class TestNspireShiftArrows:
    """Emulator run 9, R9-D4: shift with Left or Right in a matrix's cell, on the Nspire."""

    def test_left_takes_the_cells_text_then_cells_along_the_row(self):
        editor = _nspire_matrix(*"123456789", at=4)
        editor.select_left()
        assert editor.cell_sel is None
        assert editor.span == (0, 1)  # the 5
        editor.select_left()
        assert editor.selected_cells() == [3, 4]
        editor.select_left()  # the row's start: no further
        assert editor.selected_cells() == [3, 4]

    def test_right_from_the_end_of_a_cell_takes_cells_at_once(self):
        editor = _nspire_matrix(*"123456789", at=4)
        editor.select_right()
        assert editor.selected_cells() == [4, 5]
        editor.select_right()
        assert editor.selected_cells() == [4, 5]

    def test_left_from_the_start_of_a_cell_takes_cells_at_once(self):
        editor = _nspire_matrix(*"123456789", at=4)
        editor.pos = 0
        editor.select_left()
        assert editor.selected_cells() == [3, 4]

    def test_left_twice_from_the_first_cell_takes_the_whole_matrix(self):
        editor = _nspire_matrix(*"123456789", at=0)
        editor.select_left()
        editor.select_left()
        assert editor.selected_cells() == list(range(9))

    def test_a_whole_row_then_a_whole_column_deleted(self):
        editor = _nspire_matrix(*"123456789", at=0)
        editor.select_right()
        editor.select_right()
        assert editor.selected_cells() == [0, 1, 2]
        editor.backspace()
        assert editor.linear() == "[4,5,6;7,8,9]"
        assert editor.path == [(0, 0)]  # in the 4
        editor.select_cells("row", 1)
        assert editor.selected_cells() == [0, 3]
        editor.backspace()
        assert editor.linear() == "[5,6;8,9]"

    def test_elsewhere_shift_arrows_select_a_node(self):
        editor = Editor("12")
        editor.cell_arrows = True
        editor.select_left()
        assert editor.span == (1, 2)

    def test_without_the_nspire_rules_it_selects_text(self):
        editor = matrix(2, 2, *"12", "3", "4")
        editor.select_left()
        assert editor.cell_sel is None
        assert editor.span == (0, 1)


def test_undo_forgets_a_cell_selection() -> None:
    calc = Calculator()
    calc.perform(_template("matrix:2,2"))
    calc.perform(COMPUTER["shift+ArrowDown"])
    assert calc.editor.cell_sel is not None
    calc.perform(COMPUTER["Backspace"])
    assert calc.editor.cell_sel is None
    calc.perform(COMPUTER["ctrl+z"])
    assert calc.editor.cell_sel is None


def test_shift_arrows_select_cells_by_key() -> None:
    calc = Calculator()
    calc.perform(_template("matrix:3,3"))  # the cursor is in the first cell
    calc.perform(COMPUTER["shift+ArrowDown"])
    calc.perform(COMPUTER["shift+ArrowDown"])
    assert calc.editor.selected_cells() == [0, 3, 6]
    calc.perform(COMPUTER["shift+ArrowRight"])  # the block grows along the rows too
    assert calc.editor.selected_cells() == [0, 1, 3, 4, 6, 7]


def _template(spec: str) -> Binding:
    return Binding("template", spec)


def _list(editor: Editor) -> Template:
    node = editor.root[0]
    assert isinstance(node, Template)
    return node


def _matrix(editor: Editor) -> Template:
    return _list(editor)
