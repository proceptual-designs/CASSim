"""The TI MultiView calculators' data editor and statistics (dialect `ti`).

`data` shows three lists, L1 to L3, of up to 42 numbers each; `data` again there is a menu that
clears them. `2nd stat` offers 1-Var Stats and 2-Var Stats: a screen chooses the lists (and, for
one variable, a frequency list), CALC works the statistics out, and they are then listed as
StatVars, where choosing one types its name on the home screen. The statistics are those of the
data when CALC was pressed, as on the calculator.

Read from TI's guidebooks (`references/scientific/` in the evidence repository); behaviour only,
in CASSim's own words (decision 0028). List formulas (the TI-30XS) and list conversions (the
TI-34) are not built. Checked on TI-SmartView 2.1.3 (decision 0046).

Pure Python: no Flet.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from cassim.devices.scientific import engine
from cassim.devices.scientific import keys as k
from cassim.devices.scientific import values as v
from cassim.devices.scientific.editor import Editor
from cassim.devices.scientific.parser import evaluate, number
from cassim.devices.scientific.values import CalcError, Number

if TYPE_CHECKING:
    from cassim.devices.scientific.state import Grid, MenuSpec, ScientificState

LISTS = ("L1", "L2", "L3")
MAX_ITEMS = 42  # the guidebook: each list holds up to 42 items
# FRQ DOMAIN below 0; TI-SmartView took a frequency of 100 (2026-12-05, D6), so no upper limit
GRID_ROWS = 3  # list rows the screen shows at once
STAT_ERRORS = ("STAT", "FRQ DOMAIN")  # CALC's errors whose clear goes to the data editor
TI34 = "ti34"

# What StatVars lists, with the token each choice types (`editor.TOKENS`).
ONE_VAR = (("n", "n"), ("x̄", "x̄"), ("Sx", "Sx"), ("σx", "σx"), ("Σx", "Σx"), ("Σx²", "Σx²"))
QUARTILES = (("minX", "MinX"), ("Q1", "Q1"), ("Med", "Med"), ("Q3", "Q3"), ("maxX", "MaxX"))
TWO_VAR = (
    ("n", "n"), ("x̄", "x̄"), ("Sx", "Sx"), ("σx", "σx"), ("ȳ", "ȳ"), ("Sy", "Sy"), ("σy", "σy"),
    ("Σx", "Σx"), ("Σx²", "Σx²"), ("Σy", "Σy"), ("Σy²", "Σy²"), ("Σxy", "Σxy"), ("a", "stat_a"),
    ("b", "stat_b"), ("r", "r"), ("x′", "x′("), ("y′", "y′("),  # noqa: RUF001 (prime marks)
)  # fmt: skip
EXTREMES = (("minX", "MinX"), ("maxX", "MaxX"), ("minY", "MinY"), ("maxY", "MaxY"))
NUMBERS = "123456789ABCDEFGHIJKL"  # StatVars numbers its items past 9 with letters
PREDICTORS = ("x′(", "y′(")  # noqa: RUF001


def stat_vars(state: ScientificState) -> tuple[tuple[str, str], ...]:
    """The StatVars list for the statistics last worked out. The TI-34 has no quartiles or
    extremes (its guidebook lists none)."""
    full = state.ti_model != TI34
    if state.ti_stat_kind == 1:
        return (*ONE_VAR, *QUARTILES) if full else ONE_VAR
    return (*TWO_VAR, *EXTREMES) if full else TWO_VAR


# ---- the data editor ----------------------------------------------------------------------------


def open_editor(state: ScientificState) -> None:
    """The lists, with the cursor at the top of L1 (the guidebooks' keystrokes start there)."""
    state.screen = "ti_data"
    state.ti_data_entry = Editor()
    state.ti_data_top = 0
    state.ti_data_cursor = (0, 0)


def _move(state: ScientificState, row: int, col: int) -> None:
    col = max(0, min(col, len(LISTS) - 1))
    last = min(len(state.ti_lists[col]), MAX_ITEMS - 1)
    row = max(0, min(row, last))
    state.ti_data_cursor = (row, col)
    if row < state.ti_data_top:
        state.ti_data_top = row
    elif row >= state.ti_data_top + GRID_ROWS:
        state.ti_data_top = row - GRID_ROWS + 1


def key(state: ScientificState, key: str, *, shift: bool) -> None:  # noqa: PLR0912
    """A key in the data editor."""
    from cassim.devices.scientific.state import apply_action, key_action  # noqa: PLC0415

    entry = state.ti_data_entry
    row, col = state.ti_data_cursor
    items = state.ti_lists[col]
    match key:
        case "TI_DATA":
            state.open_menu("ti_data_clear")
        case "TI_STAT":
            state.open_menu("ti_stats")
        case "TI_QUIT" | k.ON:
            state._to_calc()
        case k.EQ | k.DOWN if not entry.is_empty():
            _enter(state)
        case k.EQ:
            _move(state, row + 1, col)
        case k.UP | k.DOWN:
            state.ti_data_entry = Editor()
            if shift:  # 2nd ▲ and 2nd ▼: the top of the list and its first blank row
                _move(state, 0 if key == k.UP else len(items), col)
            else:
                _move(state, row + (1 if key == k.DOWN else -1), col)
        case k.LEFT | k.RIGHT if entry.is_empty():
            _move(state, row, col + (1 if key == k.RIGHT else -1))
        case k.LEFT:
            entry.left()
        case k.RIGHT:
            entry.right()
        case k.AC if entry.is_empty():
            state._to_calc()  # clear backs up one screen
        case k.AC:
            state.ti_data_entry = Editor()
        case k.DEL if not entry.is_empty():
            entry.delete()
        case k.DEL:
            if row < len(items):
                del items[row]
                _move(state, row, col)
        case _ if key.startswith("TI_"):
            return  # the other TI keys do nothing here
        case _:
            action = key_action(key, shift=shift, alpha=False, hyp=False)
            if action is not None:
                apply_action(entry, action)


def _enter(state: ScientificState) -> None:
    """The entry becomes the list's item under the cursor, and the cursor moves down."""
    from cassim.devices.scientific import ti  # noqa: PLC0415 (a cycle otherwise)

    row, col = state.ti_data_cursor
    items = state.ti_lists[col]
    try:
        value = number(evaluate(state.ti_data_entry.items, state.context(statistics=False)))
    except CalcError as error:
        state.error = ti.error_text(error)
        state.back = "ti_data"
        state.screen = "error"
        return
    if row < len(items):
        items[row] = value
    else:
        items.append(value)
    state.ti_data_entry = Editor()
    _move(state, row + 1, col)


def grid(state: ScientificState) -> Grid:
    from cassim.devices.scientific.state import Grid  # noqa: PLC0415

    top = state.ti_data_top
    rows = tuple(
        tuple(state._cell(items[index]) if index < len(items) else "" for items in state.ti_lists)
        for index in range(top, top + GRID_ROWS)
    )
    row, col = state.ti_data_cursor
    return Grid(LISTS, rows, top + 1, (row - top, col))


def _clear(state: ScientificState, n: int) -> None:
    for index in range(len(LISTS)):
        if n in (index + 1, len(LISTS) + 1):
            state.ti_lists[index] = []
    state.ti_data_top = 0
    state.ti_data_cursor = (0, 0)
    open_editor(state)


def _formula(state: ScientificState, n: int) -> None:
    """The second tab: list formulas (conversions on the TI-34) are not built, so there are
    none to clear and none to add."""
    if n == 1:
        state.message = ("Not built yet", "This comes in a later CASSim version.")
        state.back = "ti_data"
        state.screen = "message"
    else:
        open_editor(state)


# ---- 1-Var Stats and 2-Var Stats ---------------------------------------------------------------


def setup_rows(state: ScientificState) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The rows of the screen that chooses the lists, above CALC."""
    if state.ti_stat_setup == 1:
        return (("DATA:", LISTS), ("FRQ:", ("ONE", *LISTS)))
    return (("xDATA:", LISTS), ("yDATA:", LISTS))


def _picks(state: ScientificState) -> list[int]:
    return state.ti_stat_one if state.ti_stat_setup == 1 else state.ti_stat_two


def setup_lines(state: ScientificState) -> tuple[str, ...]:
    """The screen as text: [ ] around each row's choice, ▸ before the cursor."""
    at_row, at_col = state.ti_stat_cursor
    picks = _picks(state)
    lines = []
    rows = setup_rows(state)
    for row, (label, names) in enumerate(rows):
        cells = []
        for col, name in enumerate(names):
            text = f"[{name}]" if picks[row] == col else name
            cells.append(f"▸{text}" if (row, col) == (at_row, at_col) else text)
        lines.append(f"{label} {' '.join(cells)}")
    lines.append("▸CALC" if at_row == len(rows) else "CALC")
    return tuple(lines)


def _open_setup(state: ScientificState, kind: int) -> None:
    state.ti_stat_setup = kind
    state.ti_stat_cursor = (0, _picks(state)[0])
    state.screen = "ti_statsetup"


def setup_key(state: ScientificState, key: str) -> None:
    rows = setup_rows(state)
    row, col = state.ti_stat_cursor
    picks = _picks(state)
    match key:
        case k.UP | k.DOWN:
            row = (row + (1 if key == k.DOWN else -1)) % (len(rows) + 1)
            state.ti_stat_cursor = (row, picks[row] if row < len(rows) else 0)
        case k.LEFT | k.RIGHT if row < len(rows):
            width = len(rows[row][1])
            state.ti_stat_cursor = (row, (col + (1 if key == k.RIGHT else -1)) % width)
        case k.EQ if row < len(rows):
            picks[row] = col
            row += 1  # on to the next row, as the guidebook's keystrokes show
            state.ti_stat_cursor = (row, picks[row] if row < len(rows) else 0)
        case k.EQ:
            calculate(state)
        case k.AC | "TI_QUIT" | k.ON:
            state._to_calc()
        case "TI_DATA":
            open_editor(state)


def _floats(items: list[Number]) -> list[float]:
    return [float(item) for item in items]


def calculate(state: ScientificState) -> None:
    """CALC: work the statistics out and list them."""
    try:
        if state.ti_stat_setup == 1:
            found, fit = _one_var(state), None
        else:
            found, fit = _two_var(state)
    except (CalcError, ArithmeticError) as error:  # a sum past the calculator's range too
        state.error = (error.reason if isinstance(error, CalcError) else "OVERFLOW") or "STAT"
        state.back = "ti_data" if state.error in STAT_ERRORS else "calc"
        state.screen = "error"
        return
    state.ti_stat, state.ti_stat_fit, state.ti_stat_kind = found, fit, state.ti_stat_setup
    state.screen = "calc"
    state.open_menu("ti_statvars")


def stat_error_key(state: ScientificState, key: str) -> bool:
    """A key on a STAT or FRQ DOMAIN error from CALC: clear goes to the data editor at L1(1),
    wherever the calculation was started, and quit does nothing (TI-SmartView, emulator check 3,
    E11 and F10). True when it has done all it does."""
    if key == k.AC:
        state.error = ""
        state.back = "calc"
        open_editor(state)
        return True
    return key == "TI_QUIT"


def _stat_error(reason: str = "STAT") -> CalcError:
    return CalcError("Math", reason)


def _one_var(state: ScientificState) -> dict[str, float]:
    data, frq = state.ti_stat_one
    xs = _floats(state.ti_lists[data])
    weights = [1.0] * len(xs) if frq == 0 else _floats(state.ti_lists[frq - 1])
    if not xs or len(weights) != len(xs):
        raise _stat_error()
    if any(w < 0 for w in weights):
        raise _stat_error("FRQ DOMAIN")
    n = math.fsum(weights)
    if n <= 0:
        raise _stat_error()
    sum_x = math.fsum(x * w for x, w in zip(xs, weights, strict=True))
    mean = sum_x / n
    squares = math.fsum(w * (x - mean) ** 2 for x, w in zip(xs, weights, strict=True))
    found = {
        "n": n,
        "x̄": mean,
        "Sx": math.nan,  # undefined for frequencies that are not whole numbers
        "σx": math.sqrt(squares / n),
        "Σx": sum_x,
        "Σx²": math.fsum(w * x * x for x, w in zip(xs, weights, strict=True)),
    }
    if all(w == int(w) for w in weights):
        one = engine.one_var(list(zip(xs, weights, strict=True)))
        found |= {"Sx": one.sx, "MinX": one.min_x, "Q1": one.q1, "Med": one.median,
                  "Q3": one.q3, "MaxX": one.max_x}  # fmt: skip
    else:
        used = sorted((x, w) for x, w in zip(xs, weights, strict=True) if w > 0)
        found |= {"MinX": used[0][0], "Q1": _at(used, n / 4), "Med": _at(used, n / 2),
                  "Q3": _at(used, 3 * n / 4), "MaxX": used[-1][0]}  # fmt: skip
    return found


def _at(weighted: list[tuple[float, float]], position: float) -> float:
    """The value the running total of the frequencies first reaches `position` at: the
    quartiles for frequencies that are not whole numbers. When the total equals `position`
    exactly, the mean of that value and the next. TI-SmartView gave Q1 2, Med 3 and Q3 3 for
    2, 3, 4 with frequencies 1.5, 2, 1 (2026-12-05, D5) and Q1 3.5 for 2, 3, 4 with 0.5, 0.5, 3
    (emulator check 3, E8)."""
    total = 0.0
    for index, (x, w) in enumerate(weighted):
        total += w
        if math.isclose(total, position) and index + 1 < len(weighted):
            return (x + weighted[index + 1][0]) / 2
        if total >= position:
            return x
    return weighted[-1][0]


def _two_var(state: ScientificState) -> tuple[dict[str, float], tuple[float, float] | None]:
    xs, ys = (_floats(state.ti_lists[index]) for index in state.ti_stat_two)
    if not xs or len(xs) != len(ys):
        raise _stat_error()
    rows = [(x, y, 1.0) for x, y in zip(xs, ys, strict=True)]
    two = engine.two_var(rows)
    found = {
        "n": two.n, "x̄": two.mean_x, "Sx": two.sx, "σx": two.sigma_x, "ȳ": two.mean_y,
        "Sy": two.sy, "σy": two.sigma_y, "Σx": two.sum_x, "Σx²": two.sum_x2, "Σy": two.sum_y,
        "Σy²": two.sum_y2, "Σxy": two.sum_xy, "MinX": two.min_x, "MaxX": two.max_x,
        "MinY": two.min_y, "MaxY": two.max_y,
    }  # fmt: skip
    try:
        line = engine.regression("A+BX", rows)  # y = a·x + b on the TI: a is the slope
    except CalcError:
        return found | {"stat_a": math.nan, "stat_b": math.nan, "r": math.nan}, None
    return found | {"stat_a": line.b, "stat_b": line.a, "r": line.r}, (line.b, line.a)


def _as_number(x: float) -> Number:
    if math.isnan(x):
        raise v.math_error()
    if x == int(x) and abs(x) < 1e15:  # noqa: PLR2004
        return v.rational(int(x))
    return v.check(x)


def stat_value(state: ScientificState, name: str) -> Number:
    """A statistic typed on the home screen (x̄, Sx, a), from the statistics last worked out."""
    if name not in state.ti_stat:
        raise v.syntax_error()
    return _as_number(state.ti_stat[name])


def estimate(state: ScientificState, name: str, value: Number) -> Number:
    """The predicted x and y functions: the regression line's x for a y, and its y for an
    x."""
    if state.ti_stat_fit is None:
        raise v.syntax_error()
    slope, intercept = state.ti_stat_fit
    if name.startswith("y"):
        return _as_number(slope * float(value) + intercept)
    if slope == 0:
        raise v.math_error()
    return _as_number((float(value) - intercept) / slope)


def _shown(state: ScientificState, label: str, token: str) -> str:
    if token in PREDICTORS:
        return label
    x = state.ti_stat.get(token, math.nan)
    if math.isnan(x):
        return f"{label}=Error"
    try:
        return f"{label}={state._cell(_as_number(x))}"
    except CalcError:  # past the range a number can have
        return f"{label}=Error"


def menu(state: ScientificState, name: str) -> MenuSpec | None:
    """The data and statistics menus."""
    from cassim.devices.scientific.state import MenuSpec  # noqa: PLC0415 (a cycle otherwise)

    match name:
        case "ti_data_clear":
            options = ("1:Clear L1", "2:Clear L2", "3:Clear L3", "4:Clear ALL")
            tab = "cnvrsn" if state.ti_model == TI34 else "formula"
            return MenuSpec(
                f"CLEAR  {tab}", options, lambda n: _clear(state, n), right="ti_data_formula"
            )
        case "ti_data_formula":
            word, short = ("Cnvrs", "CNVRSN") if state.ti_model == TI34 else ("Frmla", "FORMULA")
            options = (
                f"1:Add/Edit {word}", f"2:Clear L1 {word}", f"3:Clear L2 {word}",
                f"4:Clear L3 {word}", "5:Clear ALL",
            )  # fmt: skip
            return MenuSpec(
                f"clear  {short}", options, lambda n: _formula(state, n), left="ti_data_clear"
            )
        case "ti_stats":
            options = ("1:1-Var Stats", "2:2-Var Stats")
            if state.ti_stat:
                options = (*options, "3:StatVars")
            return MenuSpec("STATS", options, lambda n: _pick_stats(state, n))
        case "ti_statvars":
            entries = stat_vars(state)
            options = tuple(
                f"{NUMBERS[i]}:{_shown(state, label, token)}"
                for i, (label, token) in enumerate(entries)
            )
            tokens = tuple(token for _, token in entries)
            return MenuSpec("StatVars", options, lambda n: _pick_var(state, tokens[n - 1]))
    return None


def _pick_stats(state: ScientificState, n: int) -> None:
    if n == 3:  # noqa: PLR2004
        state.screen = "calc"
        state.open_menu("ti_statvars")
    else:
        _open_setup(state, n)


def _pick_var(state: ScientificState, token: str) -> None:
    """A statistic's name goes onto the home screen's entry."""
    state.back = "calc"
    state._insert_from((token,))(1)
