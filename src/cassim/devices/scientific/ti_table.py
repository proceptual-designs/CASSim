"""The TI-30X MultiView's function table (dialect `ti`; the TI-34 has none).

`table` shows `y=` with the last function, kept between uses; enter goes to TABLE SETUP, which
has Start, Step, Auto or Ask-x, and OK. Auto lists x from Start in steps of Step; Ask-x starts
empty and each x typed in the x column adds a row. The table shows x and y, three rows at a
time, and its bottom line the whole value of the highlighted cell.

Read from TI's guidebook (pp. 33 to 35, `references/scientific/` in the evidence repository);
behaviour only, in CASSim's own words (decision 0028). What the guidebook leaves open (where
clear goes, a step of 0, INVALID FUNCTION, rows above Start, how cells are written) follows
TI-SmartView 2.1.3 (emulator check 5, part AA, 2026-12-13).

Pure Python: no Flet.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import values as v
from cassim.devices.scientific.editor import Editor
from cassim.devices.scientific.layout import Seq, Text, to_text
from cassim.devices.scientific.parser import evaluate, number
from cassim.devices.scientific.values import CalcError, Number

if TYPE_CHECKING:
    from cassim.devices.scientific.state import Grid, ScientificState

GRID_ROWS = 3
SETUP_ROWS = 4  # Start, Step, Auto/Ask-x, OK
CHOICE_ROW = 2  # the Auto/Ask-x row; rows above it take a number
CHOICES = ("Auto", "Ask-x")
MAX_ASKED = 42  # as many x values as a data list holds (a guess)
FAR = 10**6  # Auto rows run this far either way from Start


def open_function(state: ScientificState) -> None:
    """`table`: y= with the stored function to edit. The editing is a draft: clear empties it,
    but leaving without enter keeps the stored function (emulator check 5, AA3)."""
    state.screen = "ti_table_fx"
    state.ti_table_draft = Editor(list(state.ti_table_function.items))
    state.ti_table_draft.end()


def function_key(state: ScientificState, key: str, *, shift: bool) -> None:
    draft = state.ti_table_draft
    match key:
        case k.EQ if draft.is_empty():
            pass
        case k.EQ:
            if _invalid(state, draft):
                _error(state, "INVALID FUNCTION", "ti_table_fx")
                return
            state.ti_table_function = Editor(list(draft.items))
            state.ti_table_row = 0
            state.ti_table_entry = Editor()
            state.ti_table_blank = False
            state.screen = "ti_table_setup"
        case k.AC if not draft.is_empty():
            draft.clear()
        case k.AC | "TI_QUIT" | k.ON:
            state._to_calc()
        case "TI_VAR":
            draft.insert("x")  # the table's variable is x
        case "TI_DATA":
            from cassim.devices.scientific import ti_data  # noqa: PLC0415

            ti_data.open_editor(state)  # data leaves y= for the lists (AA8)
        case "TI_STAT":
            state._to_calc()
            state.open_menu("ti_stats")
        case k.UP | k.DOWN:
            draft.vertical(-1 if key == k.UP else 1)  # into a fraction's denominator (AA6)
        case _ if key.startswith("TI_"):
            pass  # the other TI keys do nothing here
        case _:
            _type(state, draft, key, shift=shift)


def _invalid(state: ScientificState, function: Editor) -> bool:
    """A function that will not parse (worked out at x = 0; other errors are a row's own)."""
    try:
        _y(state, v.rational(0), function)
    except CalcError as error:
        return error.kind.upper() == "SYNTAX"
    return False


def _type(state: ScientificState, editor: Editor, key: str, *, shift: bool) -> None:
    from cassim.devices.scientific.state import apply_action, key_action  # noqa: PLC0415

    match key:
        case k.DEL if not shift:
            editor.delete()
        case k.LEFT:
            editor.left()
        case k.RIGHT:
            editor.right()
        case _:
            action = key_action(key, shift=shift, alpha=False, hyp=False)
            if action is not None:
                apply_action(editor, action)


# ---- TABLE SETUP -------------------------------------------------------------------------------


def setup_lines(state: ScientificState) -> tuple[str, ...]:
    """The screen as text: ▸ before the cursor's row, [ ] around the chosen Auto or Ask-x."""
    row = state.ti_table_row
    typing = not state.ti_table_entry.is_empty()

    def value(at: int, current: Number) -> str:
        if typing and row == at:
            return to_text(state.ti_table_entry.layout(natural=False))
        if state.ti_table_blank and row == at:
            return ""
        return _raised(state._cell(current))

    chosen = 1 if state.ti_table_ask else 0
    cells = []
    for col, name in enumerate(CHOICES):
        text = f"[{name}]" if col == chosen else name
        cells.append(f"▸{text}" if row == CHOICE_ROW and col == state.ti_table_col else text)
    lines = (
        f"Start={value(0, state.ti_table_start)}",
        f"Step={value(1, state.ti_table_step)}",
        " ".join(cells),
        "OK",
    )
    return tuple(
        f"▸{line}" if index == row and index != CHOICE_ROW else line
        for index, line in enumerate(lines)
    )


def setup_key(state: ScientificState, key: str, *, shift: bool) -> None:
    row = state.ti_table_row
    entry = state.ti_table_entry
    match key:
        case k.UP | k.DOWN | k.EQ if row < CHOICE_ROW and not entry.is_empty():
            if not _commit(state):
                return
            _setup_move(state, row - 1 if key == k.UP else row + 1)
        case k.UP | k.DOWN:
            _setup_move(state, row + (-1 if key == k.UP else 1))
        case k.LEFT | k.RIGHT if row == CHOICE_ROW:
            state.ti_table_col = 1 - state.ti_table_col
        case k.EQ if row == CHOICE_ROW:
            state.ti_table_ask = state.ti_table_col == 1
        case k.EQ if row == SETUP_ROWS - 1:
            _open_table(state)
        case k.EQ:
            _setup_move(state, row + 1)
        case k.AC:
            _setup_clear(state)
        case "TI_TABLE":
            open_function(state)
        case "TI_QUIT" | k.ON:
            state._to_calc()
        case _ if key.startswith("TI_") or row >= CHOICE_ROW:
            pass
        case _:
            state.ti_table_blank = False
            _type(state, entry, key, shift=shift)


def _setup_clear(state: ScientificState) -> None:
    """clear: what is typed, then the field itself (it shows empty), then back to y= (AA3)."""
    if not state.ti_table_entry.is_empty():
        state.ti_table_entry = Editor()
    elif state.ti_table_row < CHOICE_ROW and not state.ti_table_blank:
        state.ti_table_blank = True
    else:
        open_function(state)


def _setup_move(state: ScientificState, row: int) -> None:
    state.ti_table_row = row % SETUP_ROWS
    state.ti_table_entry = Editor()
    state.ti_table_blank = False
    if state.ti_table_row == CHOICE_ROW:
        state.ti_table_col = 1 if state.ti_table_ask else 0


def _commit(state: ScientificState) -> bool:
    """The typed Start or Step; an error shows and keeps it for correcting."""
    try:
        value = number(evaluate(state.ti_table_entry.items, state.context(statistics=False)))
    except CalcError as error:
        from cassim.devices.scientific import ti  # noqa: PLC0415 (a cycle otherwise)

        _error(state, ti.error_text(error), "ti_table_setup")
        return False
    q = v.as_rational(value)
    if q is None or q.denominator != 1:
        value = float(value)  # the field turns 1/3 into 0.3333333… (check 5, AA9)
    if state.ti_table_row == 0:
        state.ti_table_start = value
    else:
        state.ti_table_step = value
    return True


def _open_table(state: ScientificState) -> None:
    """OK. A Step of 0 is taken: every row is Start (TI-SmartView, emulator check 5, AA7)."""
    state.ti_table_cursor = (0, 0)
    state.ti_table_top = 0
    state.ti_table_entry = Editor()
    state.screen = "ti_table"


def _error(
    state: ScientificState, name: str, back: Literal["ti_table_fx", "ti_table_setup", "ti_table"]
) -> None:
    state.error = name
    state.back = back
    state.screen = "error"


# ---- the table -------------------------------------------------------------------------------


def _x(state: ScientificState, row: int) -> Number | None:
    if state.ti_table_ask:
        return state.ti_table_xs[row] if 0 <= row < len(state.ti_table_xs) else None
    return v.add(state.ti_table_start, v.mul(state.ti_table_step, v.rational(row)))


def _y(state: ScientificState, x: Number, function: Editor | None = None) -> Number:
    items = (function or state.ti_table_function).items
    saved = state.variables["x"]
    state.variables["x"] = x
    try:
        return number(evaluate(items, state.context(statistics=False)))
    finally:
        state.variables["x"] = saved


def _cells(state: ScientificState, row: int) -> tuple[str, str]:
    x = _x(state, row)
    if x is None:
        return "", ""
    try:
        y = _y_cell(state, _y(state, x))
    except CalcError, ArithmeticError:
        y = "Error"
    return _raised(_x_cell(state, x)), _raised(y)


def _raised(text: str) -> str:
    """The table writes a negative number with the raised minus, ⁻2 (AA2)."""
    return "⁻" + text[1:] if text[:1] in ("-", "−") else text


def _x_cell(state: ScientificState, x: Number) -> str:
    """x to fit its column: five decimal places at most (0.33333, AA9)."""
    text = state._cell(x)
    if "." in text and "ᴇ" not in text and "×" not in text:
        whole, places = text.split(".", 1)
        text = f"{whole}.{places[:5]}".rstrip("0").rstrip(".")
    return text


def _y_cell(state: ScientificState, y: Number) -> str:
    """y as the TI shows an answer: a fraction stays a fraction (1/x at −2 is ⁻1/2, AA6)."""
    q = v.as_rational(y)
    if q is not None and q.denominator != 1 and q.denominator < 10**6:
        return f"{q.numerator}/{q.denominator}"
    return state._cell(y)


def grid(state: ScientificState) -> Grid:
    from cassim.devices.scientific.state import Grid  # noqa: PLC0415

    top = state.ti_table_top
    rows = tuple(_cells(state, row) for row in range(top, top + GRID_ROWS))
    row, col = state.ti_table_cursor
    return Grid(("x", "y"), rows, top + 1, (row - top, col), numbered=False)


def bottom_line(state: ScientificState, *, natural: bool) -> Seq:
    """The highlighted cell's whole value (`x=15`, `y=315`), or the x being typed."""
    from cassim.devices.scientific import ti  # noqa: PLC0415 (a cycle otherwise)

    row, col = state.ti_table_cursor
    if not state.ti_table_entry.is_empty():
        return (Text("x="), *state.ti_table_entry.layout(natural=natural))
    x = _x(state, row)
    if x is None:
        return (Text("x="),)
    if col == 0:
        return (Text(f"x={_raised(ti.shown(x, state.setup))}"),)
    try:
        return (Text(f"y={_raised(ti.shown(_y(state, x), state.setup))}"),)
    except CalcError, ArithmeticError:
        return (Text("y=Error"),)


def table_key(state: ScientificState, key: str, *, shift: bool) -> None:
    row, col = state.ti_table_cursor
    entry = state.ti_table_entry
    asking = state.ti_table_ask
    match key:
        case k.EQ | k.DOWN if asking and not entry.is_empty():
            _ask(state, row)
        case k.UP | k.DOWN:
            state.ti_table_entry = Editor()
            _move(state, row + (1 if key == k.DOWN else -1), col)
        case k.LEFT | k.RIGHT if entry.is_empty():
            _move(state, row, 1 if key == k.RIGHT else 0)
        case k.AC if not entry.is_empty():
            state.ti_table_entry = Editor()
        case k.AC:
            if not asking:  # Start follows the rows scrolled to (AA3)
                top = _x(state, state.ti_table_top)
                state.ti_table_start = top if top is not None else state.ti_table_start
            state.screen = "ti_table_setup"
            _setup_move(state, 0)
        case "TI_TABLE":
            open_function(state)
        case "TI_QUIT" | k.ON:
            state._to_calc()
        case k.DEL if asking and entry.is_empty() and col == 0 and row < len(state.ti_table_xs):
            del state.ti_table_xs[row]
            _move(state, row, col)
        case _ if key.startswith("TI_") or not asking or col != 0:
            pass  # Auto's x and every y are worked out, not typed
        case _:
            _type(state, entry, key, shift=shift)


def _ask(state: ScientificState, row: int) -> None:
    try:
        x = number(evaluate(state.ti_table_entry.items, state.context(statistics=False)))
    except CalcError as error:
        from cassim.devices.scientific import ti  # noqa: PLC0415 (a cycle otherwise)

        _error(state, ti.error_text(error), "ti_table")
        return
    xs = state.ti_table_xs
    if row < len(xs):
        xs[row] = x
    elif len(xs) < MAX_ASKED:
        xs.append(x)
    state.ti_table_entry = Editor()
    _move(state, row + 1, 0)


def _move(state: ScientificState, row: int, col: int) -> None:
    if state.ti_table_ask:
        row = max(0, min(row, len(state.ti_table_xs), MAX_ASKED - 1))
    else:
        row = max(-FAR, min(row, FAR))
    state.ti_table_cursor = (row, col)
    if row < state.ti_table_top:
        state.ti_table_top = row
    elif row >= state.ti_table_top + GRID_ROWS:
        state.ti_table_top = row - GRID_ROWS + 1


def row_values(state: ScientificState, row: int) -> tuple[float, float] | None:
    """A row's x and y as numbers (None for an empty Ask-x row or a y that is an error)."""
    x = _x(state, row)
    if x is None:
        return None
    try:
        return float(x), float(_y(state, x))
    except CalcError, ArithmeticError:
        return None
