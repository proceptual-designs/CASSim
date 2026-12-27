"""The TI MultiView calculators' own key sequences, settings screen and menus (dialect `ti`).

The TI-30XS MultiView and TI-34 MultiView work unlike the other four: `mode` opens a screen of
settings chosen with the arrows and enter, prb and angle are menus with two tabs, the seven
variables x, y, z, t, a, b and c share one key pressed again for the next, and sto▸ types → so
that enter stores. Their data editor and statistics are in `ti_data.py`. Everything here was
read from TI's guidebooks (`references/scientific/` in the evidence repository); behaviour only,
in CASSim's own words (decision 0028), then checked on TI-SmartView 2.1.3 (decision 0046).

`press` sees each key before the shared state does and returns True when it has handled it; the
menus are `MenuSpec`s like every other calculator's.

Pure Python: no Flet.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.devices.scientific import keys as k
from cassim.devices.scientific import ti_data, ti_table
from cassim.devices.scientific import values as v
from cassim.devices.scientific.display import Setup, decimal
from cassim.devices.scientific.editor import TI_VARIABLES, Editor, Item, Tmpl, Tok
from cassim.devices.scientific.layout import to_text
from cassim.devices.scientific.parser import Pair, evaluate, number
from cassim.devices.scientific.values import CalcError

if TYPE_CHECKING:
    from cassim.devices.scientific.state import MenuSpec, ScientificState

# The keys only the TI MultiView layouts press (layouts.py), all handled by `press`.
KEYS = (
    "TI_QUIT", "TI_PRB", "TI_ANGLE", "TI_DATA", "TI_STAT", "TI_TABLE", "TI_FD", "TI_MIXED",
    "TI_PCT", "TI_VAR", "TI_CLRVAR", "TI_STO", "TI_RCL", "TI_RESET", "TI_CONST", "TI_ROOT",
    # the TI-34 MultiView's
    "TI_TRIG", "TI_LOG", "TI_MATH", "TI_SIMP", "TI_OP1", "TI_OP2", "TI_SETOP1", "TI_SETOP2",
    "TI_INTDIV",
)  # fmt: skip

# The conversion each key types at the end of an entry (f◂▸d, n/d◂▸Un/d, ▸%).
CONVERSIONS = {"TI_FD": "▸FD", "TI_MIXED": "▸Un/d", "TI_PCT": "▸%"}
CONVERSION_MARKS = (*CONVERSIONS.values(), "▸DMS")

# The settings screen, row by row: what each choice is called.
MODE_ROWS: tuple[tuple[str, ...], ...] = (
    ("DEG", "RAD", "GRAD"),
    ("NORM", "SCI", "ENG"),
    ("FLOAT", *"0123456789"),
    ("CLASSIC", "MATHPRINT"),
)
# The TI-34 MultiView's: no gradians or ENG, and two more rows (mixed numbers, simplifying).
MODE_ROWS_34: tuple[tuple[str, ...], ...] = (
    ("DEG", "RAD"),
    ("NORM", "SCI"),
    ("FLOAT", *"0123456789"),
    ("CLASSIC", "MATHPRINT"),
    ("Un/d", "n/d"),
    ("MANSIMP", "AUTOSIMP"),
)

# The guidebook's error names, for CASSim's error kinds.
ERRORS = {"Math": "DOMAIN", "Syntax": "SYNTAX", "Stack": "MEMORY LIMIT", "Argument": "ARGUMENT"}
K_OP = 3  # where the TI-30XS's constant K is kept in `ti_ops`, after the TI-34's op1 and op2
TI34 = "ti34"  # the TI-34 MultiView layout's id: the model whose menus and settings differ
LONG_MENU = 7  # a menu with more lines than this scrolls with its cursor
MENU_KEYS = {"TI_PRB": "ti_prb", "TI_TRIG": "ti_trig", "TI_LOG": "ti_log", "TI_MATH": "ti_math"}
# The fx-82 keys a computer keyboard's x and y send after ALPHA, and the TI variable each means
ALPHA_VARIABLES = {k.RPAREN: "x", k.SD: "y"}


@dataclass
class TiSettings:
    """What the settings screen holds beyond `Setup`: the notation and the decimal places."""

    notation: str = "NORM"  # NORM, SCI or ENG
    places: int = -1  # FLOAT, or 0-9 fixed places
    autosimp: bool = False  # the TI-34's AUTOSIMP (MANSIMP is not built: fractions simplify)


def default_setup(model: str = "") -> Setup:
    """DEG, NORM, FLOAT and MATHPRINT (the guidebook's defaults), and the exact surds and
    multiples of π that MathPrint gives; improper fractions, or mixed numbers on the TI-34
    (its Un/d)."""
    fraction = "ab/c" if model == TI34 else "d/c"
    return Setup(input="math", output="math", digits=2, fraction=fraction, surds=True)


def rows(state: ScientificState) -> tuple[tuple[str, ...], ...]:
    """The settings screen's rows on this model."""
    return MODE_ROWS_34 if state.ti_model == TI34 else MODE_ROWS


def apply_settings(setup: Setup, settings: TiSettings) -> None:
    """NORM, SCI or ENG with FLOAT or n places, as `Setup` spells them."""
    places = settings.places
    setup.trim = places < 0
    match settings.notation:
        case "SCI":
            setup.disp, setup.digits = "Sci", 0 if places < 0 else (places + 1) % 10
        case "ENG":
            setup.disp, setup.digits = "Eng", 9 if places < 0 else places
        case _:
            if places < 0:
                setup.disp, setup.digits = "Norm", 2
            else:
                setup.disp, setup.digits = "Fix", places


def read_settings(state: ScientificState) -> None:
    """Take the notation and places from SETUP, which the Settings dialog and a change of
    calculator also write: `apply_settings` read backwards."""
    setup, settings = state.setup, state.ti_settings
    match setup.disp:
        case "Sci":
            settings.notation = "SCI"
            settings.places = -1 if setup.trim else (setup.digits - 1) % 10
        case "Eng" if state.ti_model != TI34:
            settings.notation = "ENG"
            settings.places = -1 if setup.trim else setup.digits
        case "Fix":
            settings.notation, settings.places = "NORM", setup.digits
        case _:
            settings.notation, settings.places = "NORM", -1


def chosen(state: ScientificState) -> tuple[int, ...]:
    """The column chosen on each row of the settings screen."""
    read_settings(state)
    angle = ("DEG", "RAD", "GRA").index(state.setup.angle)
    notation = MODE_ROWS[1].index(state.ti_settings.notation)
    places = state.ti_settings.places + 1
    style = 1 if state.setup.input == "math" else 0
    if state.ti_model == TI34:
        fraction = 0 if state.setup.fraction == "ab/c" else 1
        return min(angle, 1), notation, places, style, fraction, int(state.ti_settings.autosimp)
    return angle, notation, places, style


def mode_lines(state: ScientificState) -> tuple[str, ...]:
    """The settings screen as text: [ ] around each row's setting, ▸ before the cursor."""
    picks = chosen(state)
    row_at, col_at = state.ti_cursor
    lines = []
    for row, names in enumerate(rows(state)):
        cells = []
        for col, name in enumerate(names):
            text = f"[{name}]" if picks[row] == col else name
            cells.append(f"▸{text}" if (row, col) == (row_at, col_at) else text)
        if names[0] == "FLOAT":  # the places run together, as the guidebook prints them
            lines.append(f"{cells[0]} {''.join(cells[1:])}")
        else:
            lines.append(" ".join(cells))
    return tuple(lines)


def _mode_key(state: ScientificState, key: str) -> None:
    row, col = state.ti_cursor
    table = rows(state)
    match key:
        case k.UP | k.DOWN:
            row = (row + (1 if key == k.DOWN else -1)) % len(table)
            state.ti_cursor = (row, min(col, len(table[row]) - 1))
        case k.LEFT | k.RIGHT:
            col = (col + (1 if key == k.RIGHT else -1)) % len(table[row])
            state.ti_cursor = (row, col)
        case k.EQ:
            _set(state, row, col)
        case k.AC | k.MODE | "TI_QUIT" | k.ON:
            state._to_calc()


def _set(state: ScientificState, row: int, col: int) -> None:
    match row:
        case 0:
            state.setup.angle = ("DEG", "RAD", "GRA")[col]
        case 1:
            state.ti_settings.notation = MODE_ROWS[1][col]
        case 2:
            state.ti_settings.places = col - 1
        case 3:
            line = "line" if col == 0 else "math"
            if state.setup.input != line:
                state.ti_ops.clear()  # the guidebook: switching clears the stored operations
                state.ti_k_on = False
            state.setup.input = state.setup.output = line
        case 4:
            state.setup.fraction = "ab/c" if col == 0 else "d/c"
        case _:
            state.ti_settings.autosimp = col == 1
    apply_settings(state.setup, state.ti_settings)


TYPING_SCREENS = ("ti_data", "ti_table_fx", "ti_table_setup", "ti_table")


def _keyboard_variable(state: ScientificState, name: str) -> None:
    """A computer keyboard's x or y on a screen that takes typing (it sends ALPHA and the
    fx-82's key, which is `)` or ◂▸ here): the variable, where that screen has a line being
    typed."""
    editor = None
    match state.screen:
        case "ti_data":
            editor = state.ti_data_entry
        case "ti_table_fx":
            editor = state.ti_table_draft
        case "ti_table_setup" if state.ti_table_row < ti_table.CHOICE_ROW:
            editor = state.ti_table_entry
        case "ti_table" if state.ti_table_ask and state.ti_table_cursor[1] == 0:
            editor = state.ti_table_entry
    if editor is not None:
        editor.insert(name)


def _own_screen(state: ScientificState, key: str, *, shift: bool, alpha: bool) -> bool:
    """A key on the settings screen, the data editor or the screen that chooses the lists; and
    quit on an error from the home screen, which does nothing (DIVIDE BY 0: emulator check 4,
    E2; clear leaves it)."""
    match state.screen:
        case screen if alpha and key in ALPHA_VARIABLES and screen in TYPING_SCREENS:
            _keyboard_variable(state, ALPHA_VARIABLES[key])
        case "error" if key == "TI_QUIT" and state.back == "calc":
            pass
        case "ti_mode":
            _mode_key(state, key)
        case "ti_data":
            ti_data.key(state, key, shift=shift)
        case "ti_statsetup":
            ti_data.setup_key(state, key)
        case "ti_table_fx":
            ti_table.function_key(state, key, shift=shift)
        case "ti_table_setup":
            ti_table.setup_key(state, key, shift=shift)
        case "ti_table":
            ti_table.table_key(state, key, shift=shift)
        case _:
            return False
    return True


def press(  # noqa: PLR0911, PLR0912, PLR0915
    state: ScientificState, key: str, *, shift: bool, alpha: bool = False
) -> bool:
    """A key, before the shared state sees it; True when it was handled here."""
    tapping, state.ti_tap = state.ti_tap, -1
    counted, state.ti_op_count = state.ti_op_count, (0, 0)
    state.ti_k_kept = state.ti_k_error = False
    recalled, state.ti_recalled = state.ti_recalled, key in (k.UP, k.DOWN)
    if _own_screen(state, key, shift=shift, alpha=alpha):
        return True
    if (
        state.screen == "error"
        and state.back == "ti_data"
        and state.error in ti_data.STAT_ERRORS
        and ti_data.stat_error_key(state, key)
    ):
        return True
    if key == k.MODE and state.screen != "calc" and _mode_elsewhere(state):
        return True
    if state.screen == "menu":
        return _menu_cursor(state, key)
    if alpha and state.screen == "calc" and key in ALPHA_VARIABLES:
        # a computer keyboard's x or y (it sends ALPHA and the fx-82's key): the TI's variable
        _start(state, continuing=False)
        state.editor.insert(ALPHA_VARIABLES[key])
        return True
    if state.screen not in ("calc",) and key not in ("TI_QUIT",):
        return False
    if (
        state.setup.input == "line"
        and not state.showing_result
        and _classic(state, key, shift=shift)
    ):
        return True
    if key == k.EQ and state.ti_k_on:
        _enter_with_constant(state, recalled=recalled)
        return True
    match key:
        case k.MODE:
            state.ti_cursor = (0, chosen(state)[0])
            state.screen = "ti_mode"
            return True
        case "TI_QUIT":
            state.ti_setting_op = 0
            state.note = ""
            state._to_calc()
            return True
        case "TI_PRB" | "TI_TRIG" | "TI_LOG" | "TI_MATH":
            state.open_menu(MENU_KEYS[key])
            return True
        case "TI_ANGLE":
            state.open_menu("ti_dms")
            return True
        case "TI_RCL":
            state.open_menu("ti_recall")
            return True
        case "TI_CLRVAR":
            state.open_menu("ti_clrvar")
            return True
        case "TI_RESET":
            state.open_menu("ti_reset")
            return True
        case "TI_VAR":
            _variable(state, tapping)
            return True
        case "TI_STO":
            _start(state, continuing=True)
            state.editor.insert("→")
            return True
        case "TI_ROOT":
            _start(state, continuing=False)
            state.editor.template("root", absorb=True)
            return True
        case "TI_FD" | "TI_MIXED" | "TI_PCT":
            state.ti_prev_exact = state._shows_exact() if state.showing_result else None
            state._insert_token(CONVERSIONS[key])
            return True
        case k.EQ if any(isinstance(item, Tok) and item.id == "→" for item in state.editor.items):
            _store(state)
            return True
        case "TI_DATA":
            ti_data.open_editor(state)
            return True
        case "TI_STAT":
            state.open_menu("ti_stats")
            return True
        case "TI_TABLE" | "TI_CONST" | "TI_SIMP":
            _extra(state, key)
            return True
    return _operations(state, key, counted)


def _extra(state: ScientificState, key: str) -> None:
    """The TI-30XS's function table and constant; the simplifying key is not built."""
    if key == "TI_CONST":
        _constant(state)
        return
    if key == "TI_TABLE" and state.ti_model != ti_data.TI34:
        ti_table.open_function(state)
        return
    state.message = ("Not built yet", "This key comes in a later CASSim version.")
    state.screen = "message"


def _mode_elsewhere(state: ScientificState) -> bool:
    """mode from a menu or a message goes on to the settings screen, keeping the entry; on an
    error it does nothing until clear (TI-SmartView, H3). True when it has done all it does."""
    if state.screen == "error":
        return True
    state.screen, state.error = "calc", ""
    return False


def _menu_cursor(state: ScientificState, key: str) -> bool:
    """In a menu: ▲ ▼ move a cursor and enter chooses what it is on (a number still chooses
    at once), and quit goes home."""
    spec = state.menu_spec()
    count = len(spec.options)
    match key:
        case k.UP | k.DOWN if count and not (spec.up or spec.down):
            state.ti_menu_at = (state.ti_menu_at + (1 if key == k.DOWN else -1)) % count
        case k.EQ if count:
            spec.pick(min(state.ti_menu_at, count - 1) + 1)
        case "TI_QUIT":
            state._to_calc()
        case k.LEFT | k.RIGHT:
            state.ti_menu_at = 0
            return False  # the shared menu turns the tab
        case _:
            return False
    return True


def menu_lines(state: ScientificState, options: tuple[str, ...]) -> tuple[str, ...]:
    """A menu's lines with ▸ on the cursor's; a long list shows the three around it."""
    at = min(state.ti_menu_at, len(options) - 1)
    marked = tuple(f"▸{text}" if i == at else text for i, text in enumerate(options))
    if len(marked) <= LONG_MENU:
        return marked
    first = max(0, min(at - 1, len(marked) - 3))
    return marked[first : first + 3]


def _operations(state: ScientificState, key: str, counted: tuple[int, int]) -> bool:
    """The TI-34's int÷, set op1, set op2, op1 and op2, and enter at the TI-30XS's K=."""
    match key:
        case "TI_INTDIV":
            state._insert_token("int÷")
        case "TI_SETOP1" | "TI_SETOP2":
            _set_op(state, 1 if key == "TI_SETOP1" else 2)
        case "TI_OP1" | "TI_OP2":
            n = 1 if key == "TI_OP1" else 2
            again = counted[0] == n and state.showing_result
            _use_op(state, n)
            if state.showing_result:
                state.ti_op_count = (n, counted[1] + 1 if again else 1)
        case k.EQ if state.ti_setting_op == K_OP:
            _keep_constant(state)
        case k.EQ if state.ti_setting_op:
            state.ti_ops[state.ti_setting_op] = copy.deepcopy(state.editor.items)
            state.ti_setting_op = 0
            state.note = ""
            state.editor = Editor()
        case _:
            return False
    return True


def prefers_exact(state: ScientificState, items: list[Item]) -> bool:
    """Whether an answer shows exactly first (TI-SmartView, 2026-12-05). A decimal typed in, or
    the ÷ key, gives a decimal (1÷3 is 0.333333333, 7÷2 is 3.5, π÷2 is 1.570796327); n/d and ◂▸
    give fractions. The TI-30XS keeps surds, π and exact trig values (√8 is 2√2, sin 60° is
    √3/2, sin 30° is 1/2), and keeps an answer with a surd after ÷ too (√8÷2 is √2, √2÷2 is
    √2/2: emulator check 3, E4 and E5); the TI-34 keeps π but shows surds and trig values as
    decimals (sin 30° is 0.5)."""
    if has_decimal(items):
        return False
    if _has(items, "÷"):
        return state.ti_model != TI34 and has_surd(state.result)
    if state.ti_model != TI34 or _has_fraction(items) or _has(items, "⁻¹"):
        return True  # x⁻¹ gives a fraction on the TI-34 too (4 2nd 1/x is 1/4, F6)
    value = state.result
    return (
        isinstance(value, v.Exact)
        and value.rational is None
        and all(radicand == 1 and pi > 0 for radicand, pi, _ in value.terms)
    )


def has_surd(value: object) -> bool:
    """Whether an exact value has a surd term (√2, 1+√3), not only rationals and π."""
    return isinstance(value, v.Exact) and any(radicand != 1 for radicand, _, _ in value.terms)


def _has(items: list[Item], token: str) -> bool:
    """Whether an entry has this token anywhere, in a template's slots too."""
    for item in items:
        if isinstance(item, Tok) and item.id == token:
            return True
        if isinstance(item, Tmpl) and any(_has(slot, token) for slot in item.slots):
            return True
    return False


def _has_fraction(items: list[Item]) -> bool:
    for item in items:
        if isinstance(item, Tmpl) and (
            item.kind in ("frac", "mixed") or any(_has_fraction(slot) for slot in item.slots)
        ):
            return True
    return False


def has_decimal(items: list[Item]) -> bool:
    """Whether an entry has a decimal point anywhere, in a fraction or root too."""
    for item in items:
        if isinstance(item, Tok) and item.id == ".":
            return True
        if isinstance(item, Tmpl) and any(has_decimal(slot) for slot in item.slots):
            return True
    return False


def _set_op(state: ScientificState, n: int) -> None:
    """2nd set op1: type an operation (×2+3) and enter keeps it; a kept one is shown to change."""
    state.ti_setting_op = n
    state.note = entry_title(state)
    state.editor = Editor(copy.deepcopy(state.ti_ops.get(n, [])))
    state.showing_result = False
    state.result = None


def _constant(state: ScientificState) -> None:
    """2nd K: turns the constant off when it is on; otherwise asks for its operation at K=, with
    the last one there to change (the guidebook, p. 35). Pressed again at K=, it goes back."""
    if state.ti_k_on or state.ti_setting_op == K_OP:
        was_on, state.ti_k_on = state.ti_k_on, False
        if not was_on:
            state.ti_setting_op = 0
            state.note = ""
            state.editor = Editor()
        return
    _set_op(state, K_OP)


def _keep_constant(state: ScientificState) -> None:
    """enter at K=: the operation is kept and K comes on, the line staying until the next key
    (TI-SmartView, E2). An empty line leaves K off."""
    items = copy.deepcopy(state.editor.items)
    state.ti_setting_op = 0
    state.note = ""
    state.editor = Editor()
    if items:
        state.ti_ops[K_OP] = items
        state.ti_k_on = state.ti_k_kept = True
    else:
        state.ti_ops.pop(K_OP, None)


def _enter_with_constant(state: ScientificState, *, recalled: bool) -> None:
    """enter while K is on: its operation goes on the end of the line, whatever the line is, or
    of the last answer (2 enter is 2×3). So `2→x` and `6▸F◂▸D` become errors and nothing is
    stored, and the operation is still there when the error is cleared; the error's screen says
    that K did it (TI-SmartView, check 6 AR4, AR8 and AR10; Simon, 2026-12-27). On a line gone
    back to with ▲, enter only copies it to a new line (AR3)."""
    if recalled and state.showing_result:
        state.editor = Editor(copy.deepcopy(state.editor.items))
        state.editor.end()
        state.showing_result = False
        state.result = None
        return
    fresh = not state.showing_result and not state.editor.is_empty()
    length = len(state.editor.items) if fresh else 1
    last = state.editor.items[-1] if fresh else None
    if isinstance(last, Tok) and last.id in CONVERSION_MARKS:  # `6▸F◂▸D×3`: nothing to work out
        operation = copy.deepcopy(state.ti_ops[K_OP])
        state.editor = Editor([*state.editor.items, *operation])
        state.error, state.screen = "SYNTAX", "error"
    else:
        _use_op(state, K_OP)
    if state.screen == "error":
        state.editor.path = []
        state.editor.pos = length  # the cursor on K's operation, as clear leaves it
        state.ti_k_error = True


def entry_title(state: ScientificState) -> str:
    """What the line being typed is for: op1=, op2= or K=, or nothing."""
    if not state.ti_setting_op:
        return ""
    return "K=" if state.ti_setting_op == K_OP else f"op{state.ti_setting_op}="


def _use_op(state: ScientificState, n: int) -> None:
    """op1: the stored operation applied to the entry, or to the last answer, at once."""
    if n not in state.ti_ops:
        state.error = "OP NOT DEFINED"
        state.screen = "error"
        return
    base: list[Item] = (
        [Tok("Ans")]
        if state.showing_result or state.editor.is_empty()
        else copy.deepcopy(state.editor.items)
    )
    state.editor = Editor([*base, *copy.deepcopy(state.ti_ops[n])])
    state.showing_result = False
    state.execute()


def convert(state: ScientificState, last: str) -> None:
    """After enter: an entry that ends in a conversion shows its answer that way."""
    match last:
        case "▸%":
            state.form = "percent"
        case "▸DMS":
            state.form = "dms"
        case "▸FD":
            was_exact, state.ti_prev_exact = state.ti_prev_exact, None
            items = state.editor.items
            on_answer = len(items) == 2 and isinstance(items[0], Tok) and items[0].id == "Ans"  # noqa: PLR2004
            if on_answer and was_exact is not None:
                # the new entry is `Ans▸F◂▸D`: the other form from the one the answer showed
                state.form = "exact" if was_exact else "decimal"
            state._toggle_sd(mixed=False)
        case "▸Un/d":
            state._toggle_sd(mixed=True)


def _in_fraction(editor: Editor) -> bool:
    """Whether the caret is in a part of a fraction or a mixed number (not under a root or in
    a power, which take operators in CLASSIC as anywhere)."""
    if not editor.path:
        return False
    index, _slot = editor.path[-1]
    template = editor._seq_at(editor.path[:-1])[index]
    return isinstance(template, Tmpl) and template.kind in ("frac", "mixed")


def _classic(state: ScientificState, key: str, *, shift: bool) -> bool:
    """CLASSIC's one-line fractions take no operators: an operator ends the fraction, and n/d
    in a numerator moves on to the denominator (3 n/d 4, 1 2nd U n/d 7 n/d 12). True when the
    key has done all it does."""
    editor = state.editor
    if key in (k.ADD, k.SUB, k.MUL, k.DIV) and not shift:
        while _in_fraction(editor):  # out of the fraction, then the operator is typed as usual
            editor.pos = len(editor.seq)
            editor.right()
        return False
    if key == k.FRAC and not shift and editor.path:
        index, slot = editor.path[-1]
        template = editor._seq_at(editor.path[:-1])[index]
        if (
            isinstance(template, Tmpl)
            and template.kind in ("frac", "mixed")
            and slot < len(template.slots) - 1
        ):
            editor.pos = len(editor.seq)
            editor.right()  # into the next part of the number
            return True
    return False


def _start(state: ScientificState, *, continuing: bool) -> None:
    """Begin typing after an answer: a fresh entry, which starts with Ans when `continuing`."""
    if state.showing_result:
        state.editor = Editor()
        if continuing:
            state.editor.insert("Ans")
        state.showing_result = False
        state.result = None


def _variable(state: ScientificState, tapping: int) -> None:
    """x yzt abc: x, or the next variable when the key was the last one pressed."""
    _start(state, continuing=False)
    index = 0
    if tapping >= 0:
        state.editor.delete()
        index = (tapping + 1) % len(TI_VARIABLES)
    if state.editor.insert(TI_VARIABLES[index]):
        state.ti_tap = index


def _store(state: ScientificState) -> None:
    """enter on `value→x`: the value goes into the variable and is the answer."""
    items = state.editor.items
    at = next(i for i, item in enumerate(items) if isinstance(item, Tok) and item.id == "→")
    target = items[at + 1 :]
    if len(target) != 1 or not isinstance(target[0], Tok) or target[0].id not in TI_VARIABLES:
        state.error = "SYNTAX"
        state.screen = "error"
        return
    try:
        value = evaluate(items[:at], state.context())
        if isinstance(value, (Pair, bool)):
            raise v.syntax_error()
        stored = number(value)
    except CalcError as error:
        state.error = error_text(error)
        state.screen = "error"
        return
    state.variables[target[0].id] = stored
    state._set_ans(stored)
    state._show(stored)


def error_text(error: CalcError) -> str:
    """An error as the TI MultiView names it (`DOMAIN`, `DIVIDE BY 0`)."""
    if error.reason == "divide by 0":
        return "DIVIDE BY 0"
    if error.reason == "overflow":
        return "OVERFLOW"
    return ERRORS.get(error.kind, error.kind.upper())


def shown(value: v.Number, setup: Setup) -> str:
    """A stored value as the recall menu lists it."""
    return to_text(decimal(float(value), setup))


def menu(state: ScientificState, name: str) -> MenuSpec | None:  # noqa: PLR0911
    """The TI MultiView's menus."""
    from cassim.devices.scientific.state import MenuSpec  # noqa: PLC0415 (a cycle otherwise)

    insert = state._insert_from
    match name:
        case "ti_prb":
            return MenuSpec("PRB  rand", ("1:nPr", "2:nCr", "3:!"), insert(("nPr", "nCr", "!")),
                            right="ti_rand")  # fmt: skip
        case "ti_rand":
            return MenuSpec("prb  RAND", ("1:rand", "2:randint("), insert(("rand", "randint(")),
                            left="ti_prb")  # fmt: skip
        case "ti_dms" if state.ti_model == TI34:  # no gradians
            options = ("1:°", "2:′", "3:″", "4:ʳ", "5:▸DMS")  # noqa: RUF001
            picks = ("dms", "min", "sec", "rad", "▸DMS")
            return MenuSpec("DMS  R◂▸P", options, insert(picks), right="ti_rp")
        case "ti_dms":
            options = ("1:°", "2:′", "3:″", "4:ʳ", "5:ᵍ", "6:▸DMS")  # noqa: RUF001
            return MenuSpec("DMS  R◂▸P", options, lambda n: _pick_dms(state, n), right="ti_rp")
        case "ti_rp":
            labels = ("R▸Pr(", "R▸Pθ(", "P▸Rx(", "P▸Ry(")
            options = tuple(f"{i}:{label}" for i, label in enumerate(labels, start=1))
            return MenuSpec("dms  R◂▸P", options, insert(labels), left="ti_dms")
        case "ti_recall":
            options = tuple(
                f"{i}:{name}={shown(state.variables[name], state.setup)}"
                for i, name in enumerate(TI_VARIABLES, start=1)
            )
            return MenuSpec("Recall Var", options, insert(TI_VARIABLES))
        case "ti_clrvar":
            return MenuSpec("Clear Var", ("1:Yes", "2:No"), lambda n: _clear_variables(state, n))
        case "ti_reset":
            return MenuSpec("RESET", ("1:No", "2:Yes"), lambda n: _reset(state, n))
    return _menu_34(state, name) or ti_data.menu(state, name)


def _menu_34(state: ScientificState, name: str) -> MenuSpec | None:
    """The TI-34 MultiView's trig, log and math menus."""
    from cassim.devices.scientific.state import MenuSpec  # noqa: PLC0415 (a cycle otherwise)

    insert = state._insert_from
    match name:
        case "ti_trig":
            names = ("sin(", "cos(", "tan(", "sin⁻¹(", "cos⁻¹(", "tan⁻¹(")
            return MenuSpec("TRIG", _numbered(names), insert(names))
        case "ti_log":
            names = ("log(", "10^(")
            return MenuSpec("LOG  ln", _numbered(names), insert(names), right="ti_ln")
        case "ti_ln":
            names = ("ln(", "e^(")
            return MenuSpec("log  LN", _numbered(names), insert(names), left="ti_log")
        case "ti_math":
            names = ("lcm(", "gcd(", "³", "³√(")
            return MenuSpec("MATH  num", _numbered(names), insert(names), right="ti_num")
        case "ti_num":
            names = ("abs(", "round(", "iPart(", "fPart(", "min(", "max(", "remainder(")
            return MenuSpec("math  NUM", _numbered(names), insert(names), left="ti_math")
    return None


def _numbered(labels: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{i}:{label}" for i, label in enumerate(labels, start=1))


def _pick_dms(state: ScientificState, n: int) -> None:
    state._insert_from(("dms", "min", "sec", "rad", "gra", "▸DMS"))(n)


def _clear_variables(state: ScientificState, n: int) -> None:
    if n == 1:
        for name in TI_VARIABLES:
            state.variables[name] = v.ZERO
    state._to_calc()


def _reset(state: ScientificState, n: int) -> None:
    if n == 2:  # noqa: PLR2004
        state.reset()
    state._to_calc()
