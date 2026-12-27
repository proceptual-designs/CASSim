"""The CASSim Scientific device: what each key does and what the screen shows (SDD-14 3, 6).

`ScientificState.press(key)` takes the key ids of `keys.py`; `display()` describes the LCD for the
view (and as text for the tests and the tutorials). The state also reads and writes its part of a
`.cassim` file and of a share link (decision 0032 item 4: both name the device).

Pure Python: no Flet.
"""

from __future__ import annotations

import base64
import copy
import functools
import json
import math
import random
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal, cast

from cassim import devices
from cassim.devices.scientific import display as fmt
from cassim.devices.scientific import keys as k
from cassim.devices.scientific import menu_hints, sharp_sign, ti, ti_data, ti_table
from cassim.devices.scientific import values as v
from cassim.devices.scientific.display import Setup
from cassim.devices.scientific.editor import (
    MAX_ITEMS,
    SLOTS,
    TI_VARIABLES,
    TOKENS,
    Editor,
    Item,
    Tmpl,
    TmplKind,
    Tok,
    count,
)
from cassim.devices.scientific.engine import (
    STAT_TYPE_LABELS,
    STAT_TYPES,
    OneVar,
    Regression,
    StatType,
    TwoVar,
    factor_layout,
    one_var,
    regression,
    two_var,
)
from cassim.devices.scientific.layout import Seq, Text, to_text
from cassim.devices.scientific.layouts import Dialect
from cassim.devices.scientific.parser import Context, Pair, Value, evaluate, number
from cassim.devices.scientific.values import CalcError, Exact, Number

DEVICE_ID = "scientific"
FORMAT = "cassim-document"  # the same envelope as every CASSim file (doc/serialize.py)
SCHEMA = 6
SHARE_PREFIX = "doc="  # a share link is the same for every device; its JSON names the device
MAX_FRAGMENT = 2000
MAX_JSON = 200_000
MAX_HISTORY = 30
# The fx-82 and SX-II keep calculations in a memory, not a fixed count (emulator checks 3 and
# 4): an approximation in which each one costs its entry's length (in items) plus a fixed
# overhead, and the oldest go once the total passes the calculator's budget. It reproduces
# what was seen: the fx-82 reaches 15 short entries (`26`, `27`, …) but 7 long ones
# (`123456789×987654321`), and the SX-II 16 short ones.
HISTORY_OVERHEAD = 14
HISTORY_MEMORY: dict[str, int] = {"casio": 240, "sx2": 256}
MAX_STAT_ROWS = 40
MAX_TABLE_ROWS = 30
# Open brackets each calculator takes before Stack ERROR (MEMORY LIMIT on the TI): the fx-82
# manual's command stack of 24, the TI guidebook's 23 pending operations; 25 failed on both
# (emulator check 5, X3). The EL-531 took 25; the HP 10s emulator garbled its screen.
BRACKETS = {"casio": 24, "sx2": 24, "ti": 23}
TI_FROM_ANS = (("tok", "+"), ("tok", "−"), ("tok", "×"), ("tok", "÷"))


def _from_ans(action: tuple[str, ...]) -> bool:
    """An operator the TI MultiView starts from Ans on an empty line (+ − × ÷ and ^)."""
    return action in TI_FROM_ANS or action[:2] == ("tmpl", "pow")


TABLE_STEP = v.rational(1)  # the TI-30XS table's Step to begin with
GRID_ROWS = 3  # data rows the LCD shows at once
MAX_DEPTH = 12

CalcMode = Literal["COMP", "STAT", "TABLE", "VERIFY"]
MODES: tuple[CalcMode, ...] = ("COMP", "STAT", "VERIFY")  # the fx-82's; TABLE is an extra
ALL_MODES: tuple[CalcMode, ...] = (*MODES, "TABLE")  # a saved calculation may be in TABLE
# The fx-82MS family's MODE pages: MODE again shows the next one.
MS_PAGES = ("ms_mode", "ms_angle", "ms_disp", "ms_more")
# The EL-531's own keys (layouts.py), which do nothing while a menu is open.
SHARP_KEYS = ("HOME", "CA", "MCLR", "RANDOM", "DRG", "DRGCONV", "STOXY")
MS_REG_TYPES: tuple[StatType, ...] = ("A+BX", "ln X", "e^X", "A·X^B", "1/X", "_+CX2")
SHARP_STAT_TYPES: tuple[StatType, ...] = (
    "1-VAR", "A+BX", "_+CX2", "e^X", "ln X", "A·X^B", "1/X",
)  # fmt: skip
ScreenKind = Literal[
    "calc", "menu", "error", "message", "stat_editor", "table_fx", "table_prompt", "table", "off",
    "ti_mode", "ti_data", "ti_statsetup", "ti_table_fx", "ti_table_setup", "ti_table",
]  # fmt: skip
Form = Literal["auto", "decimal", "exact", "dms", "eng", "fact", "percent"]
VARIABLES = ("A", "B", "C", "D", "E", "F", "M", "X", "Y")


class DocumentFileError(ValueError):
    """The text is not a CASSim Scientific document this version can open."""


# ---- what the LCD shows ---------------------------------------------------------------------


@dataclass(frozen=True)
class Grid:
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    first_row: int  # the row number (from 1) of rows[0]
    cursor: tuple[int, int] | None  # (index into rows, column)
    numbered: bool = True  # row numbers down the left (the TI's function table has none)


@dataclass(frozen=True)
class Display:
    kind: Literal["calc", "menu", "grid", "message", "off"]
    title: str = ""
    input: Seq = ()
    result: Seq = ()
    error: str = ""
    options: tuple[str, ...] = ()
    grid: Grid | None = None
    footer: str = ""
    # A settings screen: each option is a row of choices, drawn whole on a line of its own (a
    # menu of more than four options is drawn in two columns, which wrapped the TI-34's rows)
    setting_rows: bool = False

    def text(self) -> str:
        """The screen on plain lines (cursor left out)."""
        lines: list[str] = []
        if self.title:
            lines.append(self.title)
        if self.kind == "menu":
            lines.extend(self.options)
        if self.grid is not None:
            lines.append(" ".join(self.grid.headers))
            for index, row in enumerate(self.grid.rows):
                lines.append(f"{self.grid.first_row + index} " + " ".join(row))
        entry = to_text(self.input)
        if entry:
            lines.append(entry)
        if self.error:
            lines.append(self.error)
        answer = to_text(self.result)
        if answer:
            lines.append(answer)
        if self.footer:
            lines.append(self.footer)
        return "\n".join(lines)


@dataclass
class MenuSpec:
    title: str
    options: tuple[str, ...]
    pick: Callable[[int], None]  # called with the chosen number (1-based)
    numbers: str = ""  # keys that choose, when not 1..len(options) (Fix 0~9)
    up: str = ""  # the menu ▲ shows, if any
    down: str = ""
    left: str = ""  # the page ◀ shows (fx-82MS family's S-SUM and S-VAR pages)
    right: str = ""


@dataclass
class HistoryEntry:
    items: list[Item]
    value: Value
    model: str = ""  # the layout it was typed on, shown when ▲ reaches it on another one


# Short names for the history's mark of a calculation typed on another model (Simon, 2026-12-13)
MODEL_NAMES = {
    "fx82": "fx-82",
    "sx2": "SX-II",
    "hp10s": "HP 10s",
    "el531": "EL-531",
    "ti30xs": "TI-30XS",
    "ti34": "TI-34",
}


@dataclass
class ScientificState:
    """Everything the calculator holds."""

    setup: Setup = field(default_factory=Setup)
    mode: CalcMode = "COMP"
    stat_type: StatType = "1-VAR"
    variables: dict[str, Number] = field(
        default_factory=lambda: {
            name: v.ZERO for name in (*VARIABLES, *TI_VARIABLES, "Ans", "PreAns")
        }
    )
    editor: Editor = field(default_factory=Editor)
    result: Value | None = None
    form: Form = "auto"
    mixed: bool | None = None
    eng: int | None = None
    error: str = ""
    showing_result: bool = False
    history: list[HistoryEntry] = field(default_factory=list)
    history_index: int = 0
    statements: list[list[Item]] = field(default_factory=list)  # an entry split at its colons
    statement_at: int = 0  # the statement shown, while `statements` has more than one
    shift: bool = False
    alpha: bool = False
    hyp: bool = False
    sto: bool = False
    rcl: bool = False
    screen: ScreenKind = "calc"
    menu: str = ""
    back: ScreenKind = "calc"  # where AC returns from a menu
    message: tuple[str, str] = ("", "")
    pending: str = ""  # CLR choice awaiting =
    stat_rows: list[list[Number | None]] = field(default_factory=list)
    stat_cursor: tuple[int, int] = (0, 0)
    stat_top: int = 0
    stat_entry: Editor = field(default_factory=Editor)
    table_function: Editor = field(default_factory=Editor)
    table_range: list[Number] = field(
        default_factory=lambda: [v.rational(1), v.rational(5), v.rational(1)]
    )
    table_prompt: int = 0
    table_entry: Editor = field(default_factory=Editor)
    table_rows: list[tuple[Number, Value | str]] = field(default_factory=list)
    table_cursor: tuple[int, int] = (0, 0)
    table_top: int = 0
    fact: Seq = ()
    rng: random.Random = field(default_factory=random.Random)
    allowed_modes: tuple[CalcMode, ...] = MODES  # the modes the chosen keypad layout has
    linear_layout: bool = False  # the layout's calculator has a linear display
    dialect: Dialect = "casio"  # whose menus and key sequences (layouts.Dialect)
    note: str = ""  # a line above the entry (DATA SET)
    tab: int = 9  # the EL-531's TAB: decimal places for FIX and SCI
    contrast: int = 0  # SETUP CONT: −4 (lightest) to 4 (darkest)
    percent_base: Number | None = None  # fx-82MS family: A in A × B %, for a following + or −
    ti_settings: ti.TiSettings = field(default_factory=ti.TiSettings)  # the TI MultiView's settings
    ti_cursor: tuple[int, int] = (0, 0)  # where the cursor is on its settings screen
    ti_tap: int = -1  # the variable x yzt abc typed last, while it is pressed again
    ti_prev_exact: bool | None = None  # how the answer showed when f◂▸d was pressed on it
    ti_model: str = ""  # the TI layout's id: the TI-34 MultiView's menus and settings differ
    ti_ops: dict[int, list[Item]] = field(default_factory=dict)  # the TI-34's op1, op2; K
    ti_setting_op: int = 0  # 1 or 2 while 2nd set op1 or set op2 is being typed, 3 for K=
    ti_k_on: bool = False  # the TI-30XS's constant K: enter adds its operation to each entry
    ti_k_kept: bool = False  # K= was just entered: its line stays until the next key
    ti_k_error: bool = False  # the error showing came from a line K added its operation to
    ti_recalled: bool = False  # ▲ or ▼ was the last key: the line showing is an old one
    ti_op_count: tuple[int, int] = (0, 0)  # the op last used and how many times in a row (n=)
    ti_menu_at: int = 0  # the line a TI menu's cursor is on
    ti_lists: list[list[Number]] = field(default_factory=lambda: [[], [], []])  # L1, L2, L3
    ti_data_cursor: tuple[int, int] = (0, 0)  # (row, list) in the TI data editor
    ti_data_top: int = 0
    ti_data_entry: Editor = field(default_factory=Editor)
    standard_errors: bool = False  # each calculator's own error text only (a setting)
    ti_table_function: Editor = field(default_factory=Editor)  # the TI-30XS's table: y=
    ti_table_draft: Editor = field(default_factory=Editor)  # y= while it is being edited
    ti_table_blank: bool = False  # TABLE SETUP's field emptied by clear
    ti_table_start: Number = v.ZERO
    ti_table_step: Number = TABLE_STEP
    ti_table_ask: bool = False  # Ask-x rather than Auto
    ti_table_xs: list[Number] = field(default_factory=list)  # the x values typed in Ask-x
    ti_table_row: int = 0  # TABLE SETUP's row: Start, Step, Auto/Ask-x, OK
    ti_table_col: int = 0  # Auto or Ask-x under the cursor
    ti_table_entry: Editor = field(default_factory=Editor)  # a Start, Step or x being typed
    ti_table_cursor: tuple[int, int] = (0, 0)  # (row, x or y)
    ti_table_top: int = 0
    ti_stat_setup: int = 1  # 1-Var or 2-Var Stats, while its lists are being chosen
    ti_stat_cursor: tuple[int, int] = (0, 0)
    ti_stat_one: list[int] = field(default_factory=lambda: [0, 0])  # DATA list; FRQ (0 is ONE)
    ti_stat_two: list[int] = field(default_factory=lambda: [0, 1])  # xDATA and yDATA lists
    ti_stat_kind: int = 0  # 1 or 2 once statistics have been worked out
    ti_stat: dict[str, float] = field(default_factory=dict)  # the StatVars, as of CALC
    ti_stat_fit: tuple[float, float] | None = None  # the regression line's slope and intercept
    # a saved history being worked out again: kept whole, whatever this model's memory (review)
    replaying: bool = False

    # ------------------------------------------------------------------------------------------
    # keys
    # ------------------------------------------------------------------------------------------

    def press(self, key: str) -> None:  # noqa: PLR0912
        """One keypad key (or a keyboard key that stands for one)."""
        if self.screen == "off":
            if key == k.ON or (key == k.AC and self.dialect == "sharp"):  # the EL-531's ON/C
                self.screen = "calc"
                self._clear_entry()
            return
        if key == k.SHIFT:
            self.shift, self.alpha = not self.shift, False
            return
        if key == k.ALPHA:
            self.alpha, self.shift = not self.alpha, False
            return
        shift, alpha = self.shift, self.alpha
        self.shift = self.alpha = False
        if self.dialect == "ti" and ti.press(self, key, shift=shift, alpha=alpha):
            return
        if self._global(key, shift=shift):
            return
        if self._pseudo(key):
            return
        match self.screen:
            case "menu":
                if not (self.menu == "hyp" and self._hyp_menu_key(key)):
                    self._menu_key(key)
            case "message":
                if key in (k.AC, k.ON):
                    self._to_calc()
                elif key == k.EQ and self.pending:
                    self._do_clear(self.pending)
            case "error":
                self._error_key(key)
            case "stat_editor":
                self._stat_key(key, shift=shift, alpha=alpha)
            case "table_fx":
                self._table_fx_key(key, shift=shift, alpha=alpha)
            case "table_prompt":
                self._table_prompt_key(key, shift=shift, alpha=alpha)
            case "table":
                self._table_key(key)
            case _:
                self._calc_key(key, shift=shift, alpha=alpha)

    def _global(self, key: str, *, shift: bool) -> bool:  # noqa: PLR0911
        """Keys that work on any screen."""
        if key == k.AC and shift:
            self.screen = "off"
            return True
        if key == k.ON:
            self.hyp = self.sto = self.rcl = False
            self._to_calc()
            return True
        if key == k.MODE:
            self.hyp = self.sto = self.rcl = False
            self._mode_key(shift=shift)
            return True
        casio = self.dialect in ("casio", "sx2")
        if casio and shift and key == "9" and self.screen not in ("menu", "message"):
            self.open_menu("clr")
            return True
        if shift and key in ("1", "2") and self.mode == "STAT" and self.screen != "menu":
            match self.dialect, key:
                case "ms", _:
                    self.open_menu("ms_ssum1" if key == "1" else "ms_svar1")
                    return True
                case _, "1":
                    self.open_menu("stat")
                    return True
        return False

    def _mode_key(self, *, shift: bool) -> None:
        """MODE, and SHIFT MODE: SETUP on the fx-82 and SX-II; CLR on the fx-82MS family, whose
        MODE pressed again shows the next settings page; SET UP on the EL-531."""
        match self.dialect:
            case "ms":
                if shift:
                    self.open_menu("ms_clr")
                elif self.screen == "menu" and self.menu in MS_PAGES:
                    self.menu = MS_PAGES[(MS_PAGES.index(self.menu) + 1) % len(MS_PAGES)]
                else:
                    self.open_menu(MS_PAGES[0])
            case "sharp":
                self.open_menu("sh_setup" if shift else "sh_mode")
            case _:
                self.open_menu("setup1" if shift else "mode")

    # ---- the calculation screen ----

    def _calc_key(self, key: str, *, shift: bool, alpha: bool) -> None:  # noqa: PLR0911, PLR0912, PLR0915
        if self._dialect_key(key, shift=shift, alpha=alpha):
            return
        if self.sto or self.rcl:
            storing = self.sto
            self.sto = self.rcl = False
            name = k.VARIABLE_KEYS.get(key)
            if name is not None:
                self._store(name) if storing else self._recall(name)
                return
        if key == k.EQ:
            if self.showing_result and len(self.statements) > 1:
                self._next_statement()
                return
            self.execute()
            return
        if key == k.AC:
            self._clear_entry()
            return
        if key == k.RCL:
            if shift:
                self.sto = True
            else:
                self.rcl = True
            return
        if key == k.DEL:
            if self.showing_result:
                self._resume(at_end=True)
            elif not shift and not (self.dialect == "sharp" and sharp_sign.delete(self.editor)):
                self.editor.delete()
            return
        if key in (k.LEFT, k.RIGHT):
            editor = self.editor
            at_start = not editor.path and editor.pos == 0
            at_end = not editor.path and editor.pos == len(editor.items)
            if self.showing_result and self.annunciators()["Disp"]:
                return  # ◀ ▶ do nothing while a statement shows with Disp (check 3, A2)
            if self.showing_result:
                self._resume(at_end=key == k.LEFT)
            elif key == k.LEFT:
                editor.end() if at_start else editor.left()  # the cursor wraps round
            else:
                editor.home() if at_end else editor.right()
            return
        if key in (k.UP, k.DOWN):
            step = -1 if key == k.UP else 1
            if self.showing_result or self.editor.is_empty():
                self._replay(step)
            else:
                self.editor.vertical(step)
            return
        if key == k.HOME:
            self.editor.home()
            return
        if key == k.END:
            self.editor.end()
            return
        if key == k.SD:
            if alpha:
                self._type(key, shift=False, alpha=True)
                return
            self._answer_then(lambda: self._toggle_sd(mixed=shift))
            return
        if key == k.ENG:
            self._answer_then(lambda: self._engineering(up=shift))
            return
        if key == k.DMS and not alpha:
            if shift:
                self._answer_then(self._factorise)
            elif self.showing_result:
                self.form = "auto" if self.form == "dms" else "dms"
            else:
                self.editor.insert("dms")
            return
        if key == k.MPLUS and not alpha:
            self._memory(minus=shift)
            return
        if key == k.ANS and shift:
            self.open_menu("drg")
            return
        if key == "6" and shift:
            self.open_menu("rel")
            return
        if key == k.HYP and not alpha:
            self._hyp_key()
            return
        self._type(key, shift=shift, alpha=alpha)

    def _hyp_key(self) -> None:
        """hyp: on the fx-82 and SX-II it opens a menu of the six hyperbolic functions (both
        emulators, check 1); on the 10s and EL-531 the next sin, cos or tan is hyperbolic. Pressed
        again, it cancels (decision 0041: the keys show sinh, cosh, tanh while it waits)."""
        if self.dialect in ("casio", "sx2"):
            self.open_menu("hyp")
        else:
            self.hyp = not self.hyp

    @property
    def hyp_waiting(self) -> bool:
        """hyp has been pressed and the next sin, cos or tan will be hyperbolic (the 10s, EL-531
        and TI-30XS prefix): the keypad lights hyp and names the trig keys sinh, cosh, tanh
        (FR-FX-UI-008). The fx-82's and SX-II's hyp menu lists its choices instead, with no mark
        lit (emulator check 2, A12)."""
        return self.hyp

    def _hyp_menu_key(self, key: str) -> bool:
        """In the hyp menu only the number keys choose: sin, cos and tan do nothing (emulator
        check 2, A12), and hyp closes it."""
        if key == k.HYP:
            self._menu_key(k.AC)
            return True
        return key in (k.SIN, k.COS, k.TAN)

    def _type(self, key: str, *, shift: bool, alpha: bool) -> None:
        action = key_action(key, shift=shift, alpha=alpha, hyp=self.hyp)
        self.hyp = False
        if action is None:
            return
        self.note = ""
        if self.showing_result:
            continuing = action_continues(action)
            self.statements = []
            self.editor = Editor()
            if continuing:
                self.editor.insert("Ans")
            self.showing_result = False
        self.result = None
        if (
            self.dialect == "ti"
            and _from_ans(action)
            and not self.editor.items
            and not self.ti_setting_op
        ):
            # The TI MultiView starts an empty line's operator from Ans: − 3 shows Ans−3
            # (Simon's check, 2026-12-13), and + × ÷ ^ do the same (emulator check 5, V3)
            self.editor.insert("Ans")
        elif self.dialect == "sharp" and action == ("tok", "−") and not self.editor.items:
            # The EL-531 starts an empty line's subtract with 0: − 3 shows 0−3 (Simon's check,
            # 2026-12-13); 6 × − 3 is still an error, as there
            self.editor.insert("0")
        if self.dialect == "sharp" and action == ("tok", "neg"):
            sharp_sign.toggle(self.editor)  # +/− signs the number being typed (check 5, V4)
            return
        if self.dialect == "sharp" and not (action[0] == "tok" and action[1] in sharp_sign.NUMBER):
            sharp_sign.finish(self.editor)
        apply_action(self.editor, action)

    def _answer_then(self, then: Callable[[], None]) -> None:
        if not self.showing_result:
            if self.editor.is_empty():
                return
            self.execute()
            if not self.showing_result:
                return
        then()

    def _next_statement(self) -> None:
        """= on a multi-statement's answer: the next statement, then the first again (fx-82
        emulator, check 2 A10). An empty statement is a Syntax ERROR when = reaches it (check 3,
        A3: 1::2 shows 1 first)."""
        self.statement_at = (self.statement_at + 1) % len(self.statements)
        if not self.statements[self.statement_at]:
            self._statement_error(self.statements, self.statement_at)
            return
        self.editor = Editor(copy.deepcopy(self.statements[self.statement_at]))
        self._run()

    def _statement_error(self, parts: list[list[Item]], index: int) -> None:
        """Syntax ERROR at an empty statement; ◀ ▶ then edit the whole entry, the cursor on the
        colon after it (check 3, A3)."""
        self.editor = Editor(join_statements(parts))
        self.editor.pos = min(
            sum(len(part) + 1 for part in parts[:index]) + len(parts[index]),
            len(self.editor.items),
        )
        self.statements = []
        self.error = v.syntax_error().message
        self.screen = "error"

    def execute(self) -> None:
        """= : evaluate the entry; an entry with colons runs its first statement."""
        if self.editor.is_empty():
            return
        parts = split_statements(self.editor.items)
        if len(parts) > 1:
            if not parts[0]:
                self._statement_error(parts, 0)
                return
            self.statements, self.statement_at = parts, 0
            self.editor = Editor(copy.deepcopy(parts[0]))
        else:
            self.statements = []
        self._run()

    def _run(self) -> None:
        """Evaluate the entry (one statement) and show its answer."""
        self.percent_base = None
        try:
            items = fold_fraction_marks(self.editor.items)
            target = _store_target(items)
            value = self._ms_percent(items)
            if value is None:
                value = evaluate(items[:-2] if target else items, self.context())
            if target and isinstance(value, (Pair, bool)):
                raise v.syntax_error()
            if not isinstance(value, (Pair, bool)) and math.isnan(float(number(value))):
                raise v.math_error()
        except CalcError as error:
            self.error = ti.error_text(error) if self.dialect == "ti" else error.message
            self.screen = "error"
            return
        if isinstance(value, Pair):
            # Pol( and Rec( fill X and Y; on the HP 10s E and F (emulator check 2, C7 and C8)
            first, second = ("E", "F") if self.dialect == "ms" else ("X", "Y")
            self.variables[first], self.variables[second] = value.first, value.second
            self._set_ans(value.first)
        elif not isinstance(value, bool):
            self._set_ans(number(value))
        if target:
            self.variables[target] = number(value)
        self.history.append(HistoryEntry(copy.deepcopy(self.editor.items), value, self.ti_model))
        self._trim_history()
        self.history_index = len(self.history) - 1
        self._show(value)
        # an answer from ° ' " comes in them, except on the TI and the HP 10s, whose ° ' " key
        # turns it (emulator check 3, C8: the 10s gives 3, and ° ' " then the degrees)
        degrees = self.dialect not in ("ti", "ms")
        if degrees and not isinstance(value, (Pair, bool)) and _sexagesimal(items):
            self.form = "dms"
        if isinstance(items[-1], Tok) and items[-1].id in ti.CONVERSION_MARKS:
            ti.convert(self, items[-1].id)

    def _trim_history(self) -> None:
        """Drop the oldest calculations: past 30, or on the fx-82 and SX-II past their memory
        (HISTORY_MEMORY; the newest one always stays)."""
        del self.history[:-MAX_HISTORY]
        budget = HISTORY_MEMORY.get(self.dialect)
        if budget is None or self.replaying:
            return
        used = sum(len(entry.items) + HISTORY_OVERHEAD for entry in self.history)
        while len(self.history) > 1 and used > budget:
            used -= len(self.history.pop(0).items) + HISTORY_OVERHEAD

    def _set_ans(self, value: Number) -> None:
        self.variables["PreAns"] = self.variables["Ans"]
        self.variables["Ans"] = value

    def _show(self, value: Value) -> None:
        self.result = value
        self.form = "auto"
        self.mixed = None
        self.eng = None
        self.showing_result = True
        self.error = ""
        self.screen = "calc"

    def _resume(self, *, at_end: bool) -> None:
        """◀ ▶ after an answer: edit the entry again (the whole of a multi-statement)."""
        if len(self.statements) > 1:
            self.editor = Editor(join_statements(self.statements))
        self.statements = []
        self.showing_result = False
        self.result = None
        if at_end:
            self.editor.end()
        else:
            self.editor.home()

    def _replay(self, step: int) -> None:
        """▲ ▼: show an earlier calculation and its answer (FR-FX-DSP-004)."""
        if not self.history:
            return
        if self.showing_result:
            index = self.history_index + step
        elif self.editor.is_empty() and step < 0:
            index = len(self.history) - 1
        else:
            return
        if not 0 <= index < len(self.history):
            return
        self.history_index = index
        self.statements = []
        entry = self.history[index]
        self.editor = Editor(copy.deepcopy(entry.items))
        self._show(entry.value)

    def _clear_entry(self) -> None:
        self.statements = []
        self.editor = Editor()
        self.result = None
        self.showing_result = False
        self.error = ""
        self.hyp = self.sto = self.rcl = False
        self.history_index = len(self.history) - 1
        if self.screen != "off":
            self.screen = "calc" if self.mode != "TABLE" else "table_fx"
        if self.mode == "TABLE":
            self.editor = self.table_function

    def _to_calc(self) -> None:
        self.pending = ""
        self.screen = "calc"
        self._clear_entry()

    def _toggle_sd(self, *, mixed: bool) -> None:
        if self.result is None or isinstance(self.result, (bool, Pair)):
            return
        if mixed:
            current = self.setup.fraction == "ab/c" if self.mixed is None else self.mixed
            self.mixed = not current
            if self.form == "decimal":
                self.form = "exact"
            return
        value = number(self.result)
        shown_exact = self._shows_exact()
        self.form = "decimal" if shown_exact else "exact"
        if self.form == "exact" and fmt.exact(value, self.setup, mixed=False) is None:
            self.form = "decimal"
        ti34 = self.dialect == "ti" and self.ti_model == ti.TI34
        if self.form == "exact" and ti34 and ti.has_surd(value):
            self.form = "decimal"  # the TI-34's ◂▸ never gives a surd (check 3, F3)
        self.eng = None

    def _shows_exact(self) -> bool:
        if self.result is None or isinstance(self.result, (bool, Pair)):
            return False
        value = number(self.result)
        if self.form == "exact":
            return True
        if self.form != "auto":
            return False
        return (
            isinstance(value, Exact)
            and self._prefer_exact()
            and (fmt.exact(value, self.setup, mixed=False) is not None)
        )

    def _prefer_exact(self) -> bool:
        """MthIO-MathO shows exact answers first, except for an angle typed in ° ' ". MthIO-LineO
        (the fx-82's and SX-II's default) and LineIO show a decimal first, or a fraction when the
        entry has one (emulator check 1: 1÷200 is 0.005, 1/3+1/4 is 7/12)."""
        items = self.editor.items
        if self.dialect == "ti" and self.setup.natural_output:
            # MATHPRINT; an angle in ° stays exact there (SmartView H1: sin(30°) is 1/2)
            return ti.prefers_exact(self, items)
        if any(isinstance(item, Tok) and item.id == "dms" for item in items):
            return False
        if self.dialect == "ti" and ti.has_decimal(items):
            return False  # TI CLASSIC: a decimal typed in gives a decimal answer
        if self.setup.natural_output:
            return True
        return any(
            (isinstance(item, Tmpl) and item.kind in ("frac", "mixed")) or _is_tok(item, "⌟")
            for item in items
        )

    def _engineering(self, *, up: bool) -> None:
        if self.result is None or isinstance(self.result, (bool, Pair)):
            return
        x = float(number(self.result))
        if self.form != "eng" or self.eng is None:
            self.eng = fmt.engineering_exponent(x)
            if up:
                self.eng += 3
        else:
            self.eng += 3 if up else -3
        self.form = "eng"

    def _factorise(self) -> None:
        if self.result is None or isinstance(self.result, (bool, Pair)):
            return
        n = v.as_integer(number(self.result))
        try:
            if n is None:
                raise v.math_error()
            self.fact = factor_layout(n)
        except CalcError as error:
            self.error = error.message
            self.screen = "error"
            return
        self.form = "fact"

    def _memory(self, *, minus: bool) -> None:
        """M+ and M−: add the answer (calculating the entry first) to M (FR-FX-MEM-003)."""
        if not self.showing_result:
            if self.editor.is_empty():
                value = self.variables["Ans"]
            else:
                self.execute()
                if not self.showing_result:
                    return
                value = self.variables["Ans"]
        else:
            value = self.variables["Ans"]
        try:
            self.variables["M"] = (v.sub if minus else v.add)(self.variables["M"], value)
        except CalcError as error:
            self.error = error.message
            self.screen = "error"

    def _store(self, name: str) -> None:
        """STO then a variable key: the answer (calculating the entry first) goes into it. On
        the fx-82 and SX-II STO adds →A to the end of the entry and runs it (2→A, and 2:A×3
        runs 2 then A×3→A: emulator check 3, A4)."""
        casio = self.dialect in ("casio", "sx2")
        if casio and not self.showing_result:
            # on an empty line (after AC) the fx-82 shows nothing and stores nothing (emulator
            # check 4, A2); the SX-II is taken to do the same
            if not self.editor.is_empty():
                self.editor = Editor([*self.editor.items, Tok("→"), Tok(name)])
                self.execute()
            return
        if not self.showing_result and not self.editor.is_empty():
            self.execute()
            if not self.showing_result:
                return
        value = self.variables["Ans"]
        self.variables[name] = value
        self.editor = Editor([Tok("Ans"), Tok("→"), Tok(name)])
        self._show(value)

    def _recall(self, name: str) -> None:
        self.editor = Editor([Tok(name)])
        self.execute()

    def _error_key(self, key: str) -> None:
        if key == k.AC:
            self.error = ""
            self._back_from_error()
            if self.screen == "calc" and self.dialect != "ti":
                self._clear_entry()  # the TI MultiView's clear goes back to the entry, kept
        elif key in (k.LEFT, k.RIGHT, k.DEL):
            self.error = ""
            self._back_from_error()

    def _back_from_error(self) -> None:
        screens = ("stat_editor", "table_prompt", "ti_data", "ti_table_fx", "ti_table_setup")
        screens = (*screens, "ti_table")
        self.screen = self.back if self.back in screens else "calc"
        self.back = "calc"
        if self.screen == "calc" and self.mode == "TABLE":
            self.screen = "table_fx"
        self.showing_result = False

    def context(self, *, statistics: bool = True) -> Context:
        stats_on = statistics and self.mode == "STAT"
        stat = self.stat_value if stats_on else None
        estimate = self.estimate if stats_on and self.stat_type != "1-VAR" else None
        if self.dialect == "ti" and statistics and self.ti_stat:
            stat = functools.partial(ti_data.stat_value, self)
            estimate = functools.partial(ti_data.estimate, self)
        return Context(
            angle=self.setup.angle,
            variables=self.variables,
            stat=stat,
            estimate=estimate,
            rnd=lambda value: fmt.rnd(value, self.setup),
            rng=self.rng,
            relations=self.mode == "VERIFY",
            percent_addon=self.dialect not in ("casio", "sx2", "ti"),
            degree_unit=self.dialect == "ti",
            minus_sign=self.dialect in ("casio", "sx2", "ms"),
            plus_sign=self.dialect in ("casio", "sx2", "ms"),
            max_brackets=BRACKETS.get(self.dialect, 0),
        )

    # ---- menus ----

    def open_menu(self, name: str) -> None:
        if self.screen not in ("menu", "error"):
            self.back = self.screen
        self.menu = name
        self.ti_menu_at = 0
        self.screen = "menu"

    def menu_spec(self) -> MenuSpec:  # noqa: PLR0911, PLR0912
        name = self.menu
        match name:
            case "mode":
                names = {"VERIFY": "VERIF"}  # as the fx-82's and SX-II's MODE menus spell it
                options = tuple(
                    f"{i}:{names.get(m, m)}" for i, m in enumerate(self.allowed_modes, start=1)
                )
                return MenuSpec("", options, self._pick_mode)
            case "stat_type":
                options = tuple(
                    f"{i}:{STAT_TYPE_LABELS[t]}" for i, t in enumerate(STAT_TYPES, start=1)
                )
                return MenuSpec("", options, self._pick_stat_type)
            case "setup1":
                return MenuSpec(
                    "",
                    ("1:MthIO", "2:LineIO", "3:Deg", "4:Rad", "5:Gra", "6:Fix", "7:Sci", "8:Norm"),
                    self._pick_setup1,
                    down="setup2",
                )
            case "setup2":
                options = ("1:ab/c", "2:d/c", "3:STAT", "4:Disp", "5:CONT")
                return MenuSpec("", options, self._pick_setup2, up="setup1")
            case "disp":
                return MenuSpec("Disp", ("1:Dot", "2:Comma"), self._pick_point)
            case "cont":
                return MenuSpec("CONTRAST", ("◀ LIGHT   DARK ▶",), lambda _: None)
            case "setup_io":
                return MenuSpec("MthIO", ("1:MathO", "2:LineO"), self._pick_io)
            case "fix":
                return MenuSpec("Fix 0~9?", (), self._pick_digits("Fix"), numbers="0123456789")
            case "sci":
                return MenuSpec("Sci 0~9?", (), self._pick_digits("Sci"), numbers="0123456789")
            case "norm":
                return MenuSpec("Norm 1~2?", (), self._pick_digits("Norm"), numbers="12")
            case "freq":
                return MenuSpec("Frequency?", ("1:ON", "2:OFF"), self._pick_frequency)
            case "clr":
                title = "Clear?" if self.dialect == "sx2" else "CLR"  # check 5, SX-II Y2
                return MenuSpec(title, ("1:Setup", "2:Memory", "3:All"), self._pick_clear)
            case "drg":
                return MenuSpec("", ("1:°", "2:ʳ", "3:ᵍ"), self._insert_from(("deg", "rad", "gra")))
            case "rel":
                order = (
                    ("=", "≠", ">", "<", "≥", "≤")
                    if self.dialect == "sx2"
                    else ("=", "≠", ">", "≥", "<", "≤")
                )
                options = tuple(f"{i}:{rel}" for i, rel in enumerate(order, start=1))
                return MenuSpec("", options, self._insert_from(order))
            case "stat" if self.back == "stat_editor":
                # from the data table: Edit instead of the results (fx-82 emulator, check 2 A9)
                return MenuSpec("", ("1:Type", "2:Data", "3:Edit"), self._pick_stat)
            case "stat_edit":
                return MenuSpec("", ("1:Ins", "2:Del-A"), self._pick_stat_edit)
            case "stat":
                options = ["1:Type", "2:Data", "3:Sum", "4:Var"]
                options += ["5:MinMax"] if self.stat_type == "1-VAR" else ["5:Reg", "6:MinMax"]
                return MenuSpec("", tuple(options), self._pick_stat)
        spec = self._dialect_menu(name)
        if spec is not None:
            return spec
        tokens = self._stat_menu_tokens(name)
        labels = tuple(f"{i}:{TOKENS[t].text}" for i, t in enumerate(tokens, start=1))
        return MenuSpec("", labels, self._insert_from(tokens))

    def _stat_menu_tokens(self, name: str) -> tuple[str, ...]:  # noqa: PLR0911
        two = self.stat_type != "1-VAR"
        match name:
            case "stat_sum":
                if two:
                    return ("Σx²", "Σx", "Σy²", "Σy", "Σxy", "Σx³", "Σx²y", "Σx⁴")
                return ("Σx²", "Σx")
            case "stat_var":
                return ("n", "x̄", "σx", "sx", "ȳ", "σy", "sy") if two else ("n", "x̄", "σx", "sx")
            case "stat_minmax":
                if two:
                    return ("minX", "maxX", "minY", "maxY")
                return ("minX", "maxX", "Q1", "med", "Q3")
            case "stat_reg":
                if self.stat_type == "_+CX2":
                    return ("regA", "regB", "regC", "x̂1", "x̂2", "ŷ")
                return ("regA", "regB", "r", "x̂", "ŷ")
        return ()

    def _menu_key(self, key: str) -> None:  # noqa: PLR0911
        spec = self.menu_spec()
        if key in (k.AC,):
            self.screen = self.back if self.back != "menu" else "calc"
            if self.screen == "calc" and self.mode == "TABLE":
                self.screen = "table_fx"
            return
        if key == k.DOWN and spec.down:
            self.menu = spec.down
            return
        if key == k.UP and spec.up:
            self.menu = spec.up
            return
        if self.menu == "cont" and key in (k.LEFT, k.RIGHT):
            self.contrast = max(-4, min(4, self.contrast + (1 if key == k.RIGHT else -1)))
            return
        if key == k.RIGHT and spec.right:
            self.menu = spec.right
            return
        if key == k.LEFT and spec.left:
            self.menu = spec.left
            return
        if spec.numbers:
            if key in spec.numbers:
                spec.pick(int(key))
            return
        if key in k.DIGITS and 1 <= int(key) <= len(spec.options):
            spec.pick(int(key))

    def _insert_from(self, tokens: tuple[str, ...]) -> Callable[[int], None]:
        def pick(n: int) -> None:
            target = self.back
            if target not in ("calc", "table_fx", "stat_editor"):
                target = "calc"
            if (
                target == "stat_editor"
                and tokens[n - 1] in TOKENS
                and self.menu.startswith("stat_")
            ):
                target = "calc"  # statistics are read on the calculation screen
            self.screen = target
            editor = self._target_editor()
            if self.screen == "calc" and self.showing_result:
                token = TOKENS[tokens[n - 1]]
                self.editor = Editor()
                if token.kind in ("estimator", "postfix", "op"):
                    self.editor.insert("Ans")
                self.showing_result = False
                self.result = None
                editor = self.editor
            editor.insert(tokens[n - 1])

        return pick

    def _target_editor(self) -> Editor:
        if self.screen == "stat_editor":
            return self.stat_entry
        if self.screen == "ti_data":
            return self.ti_data_entry
        if self.screen == "ti_table_fx":
            return self.ti_table_draft
        if self.screen == "table_fx":
            return self.table_function
        return self.editor

    def _pick_mode(self, n: int) -> None:
        mode = self.allowed_modes[n - 1]
        if mode == "STAT":
            self.back = "calc"
            self.menu = "stat_type"
            return
        self._enter_mode(mode)

    def leave_table(self) -> None:
        """CASSim's TABLE extra was switched off: TABLE mode goes back to COMP (decision 0041)."""
        if self.mode == "TABLE":
            self._enter_mode("COMP")

    def _enter_mode(self, mode: CalcMode) -> None:
        if self.mode == "STAT" and mode != "STAT":
            self.stat_rows = []  # leaving STAT clears its data, as the device does
        self.mode = mode
        self.history = []
        self.history_index = 0
        if mode == "TABLE":
            self.table_function = Editor()
            self.screen = "table_fx"
            self.editor = self.table_function
            self.result = None
            self.showing_result = False
            return
        self.screen = "calc"
        self._clear_entry()

    def _pick_stat_type(self, n: int) -> None:
        self.mode = "STAT"
        self.stat_type = STAT_TYPES[n - 1]
        self.stat_rows = []
        self.stat_cursor = (0, 0)
        self.stat_top = 0
        self.stat_entry = Editor()
        self.history = []
        self.editor = Editor()
        self.result = None
        self.showing_result = False
        self.screen = "stat_editor"

    def _pick_stat(self, n: int) -> None:
        match n:
            case 1:
                self.menu = "stat_type"
            case 2:
                self.screen = "stat_editor"
                self.stat_entry = Editor()
            case 3 if self.back == "stat_editor":
                self.menu = "stat_edit"
            case 3:
                self.menu = "stat_sum"
            case 4:
                self.menu = "stat_var"
            case 5:
                self.menu = "stat_minmax" if self.stat_type == "1-VAR" else "stat_reg"
            case 6:
                self.menu = "stat_minmax"

    def _pick_stat_edit(self, n: int) -> None:
        """Edit ▸ Ins puts a row holding 0 above the cursor; Del-A deletes every row."""
        row, col = self.stat_cursor
        if n == 1:
            if row < len(self.stat_rows) and len(self.stat_rows) < MAX_STAT_ROWS:
                inserted = self._blank_row()
                inserted[: len(self.stat_columns()) - self.has_frequency] = [v.ZERO] * (
                    len(self.stat_columns()) - self.has_frequency
                )
                self.stat_rows.insert(row, inserted)
        else:
            self.stat_rows = []
            row = col = 0
        self.screen = "stat_editor"
        self.stat_entry = Editor()
        self._move_stat(row, col)

    def _after_setup(self) -> None:
        if self.mode == "STAT" and self.back == "stat_editor":
            self.screen = "stat_editor"
            return
        self._to_calc()

    def _pick_setup1(self, n: int) -> None:
        match n:
            case 1:
                self.menu = "setup_io"
                return
            case 2:
                self.setup.input = "line"
                self.setup.output = "line"
            case 3 | 4 | 5:
                self.setup.angle = ("DEG", "RAD", "GRA")[n - 3]
            case 6:
                self.menu = "fix"
                return
            case 7:
                self.menu = "sci"
                return
            case 8:
                self.menu = "norm"
                return
        self._after_setup()

    def _pick_setup2(self, n: int) -> None:
        """SETUP page 2, in the order the fx-82AU PLUS II and SX-II manuals give: ab/c, d/c,
        STAT (the FREQ column), Disp (dot or comma) and CONT (contrast)."""
        match n:
            case 1 | 2:
                self.setup.fraction = "ab/c" if n == 1 else "d/c"
                self._after_setup()
            case 3:
                self.menu = "freq"
            case 4:
                self.menu = "disp"
            case _:
                self.menu = "cont"

    def _pick_point(self, n: int) -> None:
        self.setup.comma = n == 2  # noqa: PLR2004
        self._after_setup()

    def _pick_io(self, n: int) -> None:
        self.setup.input = "math"
        self.setup.output = "math" if n == 1 else "line"
        self._after_setup()

    def _pick_digits(self, disp: Literal["Fix", "Sci", "Norm"]) -> Callable[[int], None]:
        def pick(n: int) -> None:
            self.setup.disp = disp
            self.setup.digits = n
            self._after_setup()

        return pick

    def _pick_frequency(self, n: int) -> None:
        self.set_frequency(on=n == 1)
        self._after_setup()

    def set_frequency(self, *, on: bool) -> None:
        if self.setup.frequency == on:
            return
        if self.dialect in ("ms", "sharp"):
            self.setup.frequency = on  # the column stays: these calculators always have it
            return
        self.setup.frequency = on
        for row in self.stat_rows:
            if on:
                row.append(v.rational(1))
            elif row:
                row.pop()
        self.stat_cursor = (self.stat_cursor[0], 0)

    def _pick_clear(self, n: int) -> None:
        choice = ("setup", "memory", "all")[n - 1]
        self._ask_clear(choice)

    def _ask_clear(self, choice: str) -> None:
        self.pending = choice
        question = {
            "setup": "Reset Setup?",
            "memory": "Clear Memory?",
            "all": "Reset All?",
            "scl": "Stat clear?",
            "mcl": "Memory clear?",
        }[choice]
        self.message = (question, "[=] :Yes  [AC] :Cancel")
        self.screen = "message"

    def _do_clear(self, choice: str) -> None:
        """CLR (FR-FX-CFG-006): reset the setup, clear the memories, or both. The fx-82MS family
        also clears just the statistics (Scl), and goes straight back to calculating."""
        if choice in ("setup", "all"):
            self.setup = self.default_setup()
            self.tab = 9
            self.mode = "COMP"
        if choice in ("memory", "all", "mcl"):
            for name in self.variables:
                self.variables[name] = v.ZERO
        if choice in ("all", "scl"):
            self.stat_rows = []
        if choice == "all":
            self.table_function = Editor()
            self.table_range = [v.rational(1), v.rational(5), v.rational(1)]
        self.history = []
        self.history_index = 0
        self.pending = ""
        self.editor = Editor()
        self.result = None
        self.showing_result = False
        if self.dialect in ("ms", "sharp"):
            self._to_calc()
            return
        done = {"setup": "Reset Setup", "memory": "Clear Memory", "all": "Reset All"}[choice]
        self.message = (done, "Press [AC] Key")
        self.screen = "message"

    # ---- other calculators' key sequences (FR-FX-UI-005; layouts.Dialect) ----

    def _dialect_key(self, key: str, *, shift: bool, alpha: bool) -> bool:
        """Calculation-screen keys that work differently on the linear calculators: + or − just
        after A × B % (fx-82MS family: A plus or minus B% of A), a b/c (a fraction mark, or
        after an answer fraction ⇔ decimal), and 2ndF M+ in STAT on the EL-531 (CD)."""
        base, self.percent_base = self.percent_base, None
        if self.dialect not in ("ms", "sharp"):
            return False
        plain = not shift and not alpha
        if base is not None and self.showing_result and plain and key in (k.ADD, k.SUB):
            try:
                total = (v.add if key == k.ADD else v.sub)(base, self.variables["Ans"])
            except CalcError as error:
                self.error = error.message
                self.screen = "error"
                return True
            self._set_ans(total)
            self._show(total)
            return True
        if key == k.FRAC and plain:
            if self.showing_result:
                if self.dialect == "sharp" and not self._shows_exact():
                    self.mixed = None  # the EL-531 goes back to the mixed form (check 2, D3)
                self._toggle_sd(mixed=False)
            else:
                self._insert_token("⌟")
            return True
        if key == k.MPLUS and shift and self.dialect == "sharp" and self.mode == "STAT":
            self._clear_entry()  # CD: clears the data being typed
            return True
        return False

    def _ms_percent(self, items: list[Item]) -> Value | None:
        """The fx-82MS family's %, which works out the whole calculation: A × B % is B% of A,
        A ÷ B % is A as a percentage of B, A + B % is A + B as a percentage of B, and A − B % is
        the change from B to A as a percentage of B. None when % is not used that way."""
        if self.dialect != "ms" or not items or not (_is_tok(items[-1], "%")):
            return None
        body = items[:-1]
        depth = 0
        split = -1
        sign = ""
        for index in range(len(body) - 1, -1, -1):
            item = body[index]
            if _is_tok(item, ")"):
                depth += 1
            elif isinstance(item, Tok) and item.id.endswith("("):
                depth -= 1
            elif depth == 0 and isinstance(item, Tok) and item.id in ("+", "−", "×", "÷"):
                split, sign = index, item.id
                break
        if split <= 0:
            return None
        context = self.context()
        a = number(evaluate(body[:split], context))
        b = number(evaluate(body[split + 1 :], context))
        hundred = v.rational(100)
        match sign:
            case "×":
                self.percent_base = a
                return v.div(v.mul(a, b), hundred)
            case "÷":
                return v.mul(v.div(a, b), hundred)
            case "+":
                return v.mul(v.div(v.add(a, b), b), hundred)
            case _:
                return v.mul(v.div(v.sub(a, b), b), hundred)

    def _enter_stat_calc(self, stat_type: StatType) -> None:
        """SD, REG (fx-82MS family) or STAT n (EL-531): statistics typed on the calculation
        screen with DT or DATA; there is no data table to fill in."""
        self._enter_mode("STAT")
        self.stat_type = stat_type
        self.stat_rows = []
        self.stat_cursor = (0, 0)
        self.stat_top = 0
        self.note = ""
        self._to_calc()

    def _dialect_menu(self, name: str) -> MenuSpec | None:  # noqa: PLR0911, PLR0912
        if name.startswith("ti_"):
            return ti.menu(self, name)
        two = self.stat_type != "1-VAR"
        quad = self.stat_type == "_+CX2"
        match name:
            case "ms_mode":
                return MenuSpec("", ("1:COMP", "2:SD", "3:REG"), self._ms_pick_mode)
            case "ms_angle":
                return MenuSpec("", ("1:Deg", "2:Rad", "3:Gra"), self._ms_pick_angle)
            case "ms_disp":
                return MenuSpec("", ("1:Fix", "2:Sci", "3:Norm"), self._ms_pick_disp)
            case "ms_more":
                return MenuSpec("", ("1:Disp",), lambda _: setattr(self, "menu", "ms_frac"))
            case "ms_frac":
                return MenuSpec(
                    "Disp", ("1:a b/c", "2:d/c"), self._ms_pick_fraction, right="ms_point"
                )
            case "ms_point":
                return MenuSpec("Disp", ("1:Dot", "2:Comma"), self._pick_point, left="ms_frac")
            case "ms_reg":
                return MenuSpec(
                    "", ("1:Lin", "2:Log", "3:Exp"), self._ms_pick_reg(0), right="ms_reg2"
                )
            case "ms_reg2":
                return MenuSpec(
                    "", ("1:Pwr", "2:Inv", "3:Quad"), self._ms_pick_reg(3), left="ms_reg"
                )
            case "ms_clr":
                first = "1:Scl" if self.mode == "STAT" else "1:Mcl"
                return MenuSpec("", (first, "2:Mode", "3:All"), self._ms_pick_clear)
            case "ms_ssum1":
                return self._ms_page(
                    ("Σx²", "Σx", "n"), ("Σx²", "Σx", "n"), "", "ms_ssum2" if two else ""
                )
            case "ms_ssum2":
                tokens = ("Σy²", "Σy", "Σxy")
                return self._ms_page(tokens, tokens, "ms_ssum1", "ms_ssum3")
            case "ms_ssum3":
                tokens = ("Σx³", "Σx²y", "Σx⁴")
                return self._ms_page(tokens, tokens, "ms_ssum2", "")
            case "ms_svar1":
                return self._ms_page(
                    ("x̄", "xσn", "xσn-1"), ("x̄", "σx", "sx"), "", "ms_svar2" if two else ""
                )
            case "ms_svar2":
                return self._ms_page(
                    ("ȳ", "yσn", "yσn-1"), ("ȳ", "σy", "sy"), "ms_svar1", "ms_svar3"
                )
            case "ms_svar3":
                tokens = ("regA", "regB", "regC" if quad else "r")
                return self._ms_page(
                    ("A", "B", "C" if quad else "r"), tokens, "ms_svar2", "ms_svar4"
                )
            case "ms_svar4":
                if quad:
                    return self._ms_page(("x̂1", "x̂2", "ŷ"), ("x̂1", "x̂2", "ŷ"), "ms_svar3", "")
                return self._ms_page(("x̂", "ŷ"), ("x̂", "ŷ"), "ms_svar3", "")
            case "hyp":
                labels = ("sinh", "cosh", "tanh", "sinh⁻¹", "cosh⁻¹", "tanh⁻¹")
                options = tuple(f"{i}:{label}" for i, label in enumerate(labels, start=1))
                return MenuSpec("", options, self._sx_pick_hyp)
            case "sh_mode":
                return MenuSpec("", ("0:NORMAL", "1:STAT"), self._sh_pick_mode, numbers="01")
            case "sh_stat":
                options = ("0:SD", "1:LINE", "2:QUAD", "3:EXP", "4:LOG", "5:PWR", "6:INV")
                pick = lambda n: self._enter_stat_calc(SHARP_STAT_TYPES[n])  # noqa: E731
                return MenuSpec("STAT", options, pick, numbers="0123456")
            case "sh_setup" if self.setup.disp == "Norm":
                # TAB has no number and its key does nothing until FIX, SCI or ENG is set
                # (emulator check 4, D1)
                return MenuSpec("SET UP", ("0:FSE", "TAB"), self._sh_pick_setup, numbers="0")
            case "sh_setup":
                return MenuSpec("SET UP", ("0:FSE", "1:TAB"), self._sh_pick_setup, numbers="01")
            case "sh_fse":
                options = ("0:FIX", "1:SCI", "2:ENG", "3:NORM1", "4:NORM2")
                return MenuSpec("FSE", options, self._sh_pick_fse, numbers="01234")
            case "sh_tab":
                return MenuSpec("TAB 0~9?", (), self._sh_pick_tab, numbers="0123456789")
            case "sh_mclr":
                return MenuSpec("", ("0:MEM", "1:RESET"), self._sh_pick_mclr, numbers="01")
            case "sh_random":
                options = ("0:RANDOM", "1:DICE", "2:COIN", "3:INTEGER")
                return MenuSpec("", options, self._sh_pick_random, numbers="0123")
        return None

    def _ms_page(
        self, labels: tuple[str, ...], tokens: tuple[str, ...], left: str, right: str
    ) -> MenuSpec:
        options = tuple(f"{i}:{label}" for i, label in enumerate(labels, start=1))
        return MenuSpec("", options, self._insert_from(tokens), left=left, right=right)

    def _ms_pick_mode(self, n: int) -> None:
        match n:
            case 1:
                self._enter_mode("COMP")
            case 2:
                self._enter_stat_calc("1-VAR")
            case _:
                self.menu = "ms_reg"

    def _ms_pick_reg(self, offset: int) -> Callable[[int], None]:
        return lambda n: self._enter_stat_calc(MS_REG_TYPES[offset + n - 1])

    def _ms_pick_angle(self, n: int) -> None:
        self.setup.angle = ("DEG", "RAD", "GRA")[n - 1]
        self._after_setup()

    def _ms_pick_disp(self, n: int) -> None:
        self.menu = ("fix", "sci", "norm")[n - 1]

    def _ms_pick_fraction(self, n: int) -> None:
        self.setup.fraction = "ab/c" if n == 1 else "d/c"
        self._after_setup()

    def _ms_pick_clear(self, n: int) -> None:
        first = "scl" if self.mode == "STAT" else "mcl"
        self._ask_clear((first, "setup", "all")[n - 1])

    def _sx_pick_hyp(self, n: int) -> None:
        target = self.back if self.back in ("calc", "table_fx", "stat_editor") else "calc"
        self.screen = target
        key = (k.SIN, k.COS, k.TAN)[(n - 1) % 3]
        self.hyp = True
        if target == "calc":
            self._type(key, shift=n > 3, alpha=False)  # noqa: PLR2004
        else:
            self._edit_key(self._target_editor(), key, shift=n > 3, alpha=False)  # noqa: PLR2004

    def _sh_pick_mode(self, n: int) -> None:
        if n == 0:
            self._enter_mode("COMP")
        else:
            self.menu = "sh_stat"

    def _sh_pick_setup(self, n: int) -> None:
        self.menu = "sh_fse" if n == 0 else "sh_tab"

    def _sh_pick_fse(self, n: int) -> None:
        """FIX, SCI and ENG use TAB places; NORM1 and NORM2 set the exponent range."""
        match n:
            case 0:
                self.setup.disp, self.setup.digits = "Fix", self.tab
            case 1:
                self.setup.disp, self.setup.digits = "Sci", (self.tab + 1) % 10
            case 2:
                self.setup.disp, self.setup.digits = "Eng", self.tab
            case 3 | 4:
                # Sharp numbers them the other way from Casio: NORM1 keeps decimals down to
                # 10⁻⁹ (CASSim's Norm 2), NORM2 switches below 0.01 (Norm 1; emulator check 3,
                # 1÷2000 is 5×10⁻⁴ in NORM2)
                self.setup.disp, self.setup.digits = "Norm", 5 - n
        self._after_setup()

    def _sh_pick_tab(self, n: int) -> None:
        self.tab = n
        if self.setup.disp in ("Fix", "Eng"):
            self.setup.digits = n
        elif self.setup.disp == "Sci":
            self.setup.digits = (n + 1) % 10
        self._after_setup()

    def _sh_pick_mclr(self, n: int) -> None:
        if n == 0:
            for name in self.variables:
                self.variables[name] = v.ZERO
            self._to_calc()
        else:
            self._ask_clear("all")

    def _sh_pick_random(self, n: int) -> None:
        ranges = {1: ("1", "6"), 2: ("0", "1"), 3: ("0", "9", "9")}
        self.screen = "calc"
        if self.showing_result:
            self.editor = Editor()
            self.showing_result = False
            self.result = None
        if n == 0:
            self.editor.insert("Ran#")
            return
        low, *high = ranges[n]
        self.editor.insert("RanInt#(", low, ",", *high, ")")

    # ---- STAT data editor (FR-FX-STA-001) ----

    @property
    def has_frequency(self) -> bool:
        """The FREQ column: a SETUP choice on the fx-82 and SX-II; always there on the fx-82MS
        family and the EL-531, whose data entry takes a frequency (x ; f DT, x (x,y) f DATA)."""
        return self.setup.frequency or self.dialect in ("ms", "sharp")

    def stat_columns(self) -> tuple[str, ...]:
        base = ("X",) if self.stat_type == "1-VAR" else ("X", "Y")
        return (*base, "FREQ") if self.has_frequency else base

    def _stat_key(self, key: str, *, shift: bool, alpha: bool) -> None:  # noqa: PLR0911, PLR0912
        entry = self.stat_entry
        row, col = self.stat_cursor
        columns = len(self.stat_columns())
        if key == k.EQ:
            if not entry.is_empty():
                try:
                    value = number(evaluate(entry.items, self.context(statistics=False)))
                except CalcError as error:
                    self.error = error.message
                    self.back = "stat_editor"
                    self.screen = "error"
                    return
                self._put_cell(row, col, value)
                self.stat_entry = Editor()
            self._move_stat(row + 1, col)
            return
        if key == k.AC:
            if entry.is_empty():
                self.screen = "calc"
                self._clear_entry()
            else:
                self.stat_entry = Editor()
            return
        if key == k.DEL:
            if shift:
                return  # SHIFT DEL does nothing; Edit ▸ Ins inserts (check 2, A9)
            if not entry.is_empty():
                entry.delete()
            elif row < len(self.stat_rows):
                del self.stat_rows[row]
                self._move_stat(row, col)
            return
        if key in (k.UP, k.DOWN):
            self.stat_entry = Editor()
            self._move_stat(row + (1 if key == k.DOWN else -1), col)
            return
        if key in (k.LEFT, k.RIGHT):
            if entry.is_empty():
                self._move_stat(row, max(0, min(columns - 1, col + (1 if key == k.RIGHT else -1))))
            elif key == k.LEFT:
                entry.left()
            else:
                entry.right()
            return
        if key == k.HYP and not alpha:
            self._hyp_key()
            return
        action = key_action(key, shift=shift, alpha=alpha, hyp=self.hyp)
        self.hyp = False
        if action is not None:
            apply_action(entry, action)

    def _blank_row(self) -> list[Number | None]:
        row: list[Number | None] = [None] * len(self.stat_columns())
        if self.has_frequency:
            row[-1] = v.rational(1)
        return row

    def _put_cell(self, row: int, col: int, value: Number) -> None:
        if row >= len(self.stat_rows):
            if len(self.stat_rows) >= MAX_STAT_ROWS:
                return
            self.stat_rows.append(self._blank_row())
            row = len(self.stat_rows) - 1
        self.stat_rows[row][col] = value

    def _move_stat(self, row: int, col: int) -> None:
        last = min(len(self.stat_rows), MAX_STAT_ROWS - 1)
        row = max(0, min(row, last))
        self.stat_cursor = (row, col)
        if row < self.stat_top:
            self.stat_top = row
        elif row >= self.stat_top + GRID_ROWS:
            self.stat_top = row - GRID_ROWS + 1

    def stat_data(self) -> list[tuple[float, float, float]]:
        """The complete rows as (x, y, frequency); y is 0 for 1-VAR."""
        out: list[tuple[float, float, float]] = []
        two = self.stat_type != "1-VAR"
        for row in self.stat_rows:
            x = row[0]
            y = row[1] if two else v.ZERO
            freq = row[-1] if self.has_frequency else v.rational(1)
            if x is None or y is None:
                continue
            out.append((float(x), float(y), float(freq) if freq is not None else 1.0))
        return out

    def _one(self) -> OneVar:
        return one_var([(x, f) for x, _, f in self.stat_data()])

    def _two(self) -> TwoVar:
        return two_var(self.stat_data())

    def _model(self) -> Regression:
        return regression(self.stat_type, self.stat_data())

    def stat_value(self, name: str) -> Number:
        """A STAT variable from the data editor's rows (FR-FX-STA-002 to -004)."""
        if self.stat_type == "1-VAR":
            one = self._one()
            table = {
                "n": one.n,
                "x̄": one.mean,
                "σx": one.sigma_x,
                "sx": one.sx,
                "Σx": one.sum_x,
                "Σx²": one.sum_x2,
                "minX": one.min_x,
                "maxX": one.max_x,
                "Q1": one.q1,
                "med": one.median,
                "Q3": one.q3,
            }
        else:
            if name in ("regA", "regB", "regC", "r"):
                model = self._model()
                found = {"regA": model.a, "regB": model.b, "regC": model.c, "r": model.r}[name]
                return _stat_number(found)
            two = self._two()
            table = {
                "n": two.n,
                "x̄": two.mean_x,
                "σx": two.sigma_x,
                "sx": two.sx,
                "ȳ": two.mean_y,
                "σy": two.sigma_y,
                "sy": two.sy,
                "Σx": two.sum_x,
                "Σx²": two.sum_x2,
                "Σy": two.sum_y,
                "Σy²": two.sum_y2,
                "Σxy": two.sum_xy,
                "Σx³": two.sum_x3,
                "Σx²y": two.sum_x2y,
                "Σx⁴": two.sum_x4,
                "minX": two.min_x,
                "maxX": two.max_x,
                "minY": two.min_y,
                "maxY": two.max_y,
            }
        if name not in table:
            raise v.syntax_error()
        return _stat_number(table[name])

    def estimate(self, name: str, value: Number) -> Number:
        """x̂, ŷ, x̂₁, x̂₂ (FR-FX-STA-005)."""
        model = self._model()
        x = float(value)
        if name == "ŷ":
            return _stat_number(model.predict_y(x))
        if name in ("x̂1", "x̂2"):
            if self.stat_type != "_+CX2":
                raise v.syntax_error()
            return _stat_number(model.predict_x(x, 1 if name == "x̂1" else 2))
        if self.stat_type == "_+CX2":
            raise v.syntax_error()
        return _stat_number(model.predict_x(x))

    # ---- TABLE mode (FR-FX-MOD-003) ----

    def _table_fx_key(self, key: str, *, shift: bool, alpha: bool) -> None:
        self.editor = self.table_function
        if key == k.EQ:
            if self.table_function.is_empty():
                return
            self.table_prompt = 0
            self.table_entry = Editor()
            self.screen = "table_prompt"
            return
        if key == k.AC:
            self.table_function.clear()
            return
        self._edit_key(self.table_function, key, shift=shift, alpha=alpha)

    def _edit_key(self, editor: Editor, key: str, *, shift: bool, alpha: bool) -> None:
        match key:
            case k.DEL:
                if not shift:
                    editor.delete()
            case k.LEFT:
                editor.left()
            case k.RIGHT:
                editor.right()
            case k.UP | k.DOWN:
                editor.vertical(-1 if key == k.UP else 1)
            case k.HOME:
                editor.home()
            case k.END:
                editor.end()
            case k.HYP if not alpha:
                self._hyp_key()
            case _:
                action = key_action(key, shift=shift, alpha=alpha, hyp=self.hyp)
                self.hyp = False
                if action is not None:
                    apply_action(editor, action)

    def _table_prompt_key(self, key: str, *, shift: bool, alpha: bool) -> None:
        if key == k.EQ:
            if not self.table_entry.is_empty():
                try:
                    value = number(evaluate(self.table_entry.items, self.context()))
                except CalcError as error:
                    self.error = error.message
                    self.back = "table_prompt"
                    self.screen = "error"
                    return
                self.table_range[self.table_prompt] = value
            self.table_entry = Editor()
            if self.table_prompt < 2:  # noqa: PLR2004
                self.table_prompt += 1
                return
            self._build_table()
            return
        if key == k.AC:
            self.screen = "table_fx"
            self.editor = self.table_function
            return
        self._edit_key(self.table_entry, key, shift=shift, alpha=alpha)

    def _build_table(self) -> None:
        start, end, step = (float(x) for x in self.table_range)
        if step == 0 or (end - start) / step < 0:
            self.error = "Math ERROR"
            self.back = "table_prompt"
            self.screen = "error"
            return
        count = math.floor((end - start) / step + 1e-9) + 1
        if count > MAX_TABLE_ROWS:
            self.error = "Range ERROR"
            self.back = "table_prompt"
            self.screen = "error"
            return
        rows: list[tuple[Number, Value | str]] = []
        saved = self.variables["X"]
        try:
            for index in range(count):
                x = v.add(self.table_range[0], v.mul(self.table_range[2], v.rational(index)))
                self.variables["X"] = x
                try:
                    rows.append((x, number(evaluate(self.table_function.items, self.context()))))
                except CalcError:
                    rows.append((x, "ERROR"))
        finally:
            self.variables["X"] = saved
        self.table_rows = rows
        self.table_cursor = (0, 0)
        self.table_top = 0
        self.screen = "table"

    def _table_key(self, key: str) -> None:
        row, col = self.table_cursor
        if key == k.AC:
            self.screen = "table_fx"
            self.editor = self.table_function
            return
        if key in (k.UP, k.DOWN):
            row = max(0, min(len(self.table_rows) - 1, row + (1 if key == k.DOWN else -1)))
        elif key in (k.LEFT, k.RIGHT):
            col = 0 if key == k.LEFT else 1
        self.table_cursor = (row, col)
        if row < self.table_top:
            self.table_top = row
        elif row >= self.table_top + GRID_ROWS:
            self.table_top = row - GRID_ROWS + 1

    # ------------------------------------------------------------------------------------------
    # keypad layouts (FR-FX-UI-005; layouts.py)
    # ------------------------------------------------------------------------------------------

    def default_setup(self) -> Setup:
        """SETUP's defaults, which follow the calculator's manual: MthIO-LineO and Norm 2 on the
        fx-82 and SX-II (both seen on their emulators, check 1); a linear display, Norm 2 and
        mixed numbers on the HP 10s; a linear display, NORM1 (CASSim's Norm 2) and mixed numbers
        on the EL-531."""
        match self.dialect:
            case "ms":
                return Setup(input="line", output="line", digits=2, fraction="ab/c")
            case "sharp":  # NORM1, its widest decimal range: CASSim's Norm 2
                return Setup(input="line", output="line", digits=2, fraction="ab/c")
            case "ti":
                return ti.default_setup(self.ti_model)
            case _:
                base = Setup(digits=2)  # Norm 2: the fx-82AU PLUS II and SX-II manuals
        if self.linear_layout:
            base.input = base.output = "line"
        return base

    def use_layout(
        self,
        modes: tuple[CalcMode, ...],
        *,
        linear: bool,
        dialect: Dialect = "casio",
        model: str = "",
        switch_display: bool = True,
    ) -> None:
        """Take on a keypad layout's modes, display and menus. A mode the layout lacks is left for
        COMP. When the calculator changes, SETUP goes to the new calculator's defaults
        (`switch_display`; a restored calculator keeps the SETUP it was saved with)."""
        self.allowed_modes = modes
        # The model tells the TI-30XS from the TI-34; the other calculators differ by their
        # modes and display, and a state loaded before its first layout has no model yet
        other_model = "ti" in (dialect, self.dialect) and self.ti_model != model
        changed = self.linear_layout != linear or self.dialect != dialect or other_model
        self.linear_layout = linear
        self.dialect = dialect
        self.ti_model = model
        if changed and switch_display:
            self.setup = self.default_setup()
            self.ti_settings = ti.TiSettings()
        if changed:
            if self.ti_setting_op:
                self.ti_setting_op, self.note = 0, ""
                self.editor = Editor()
            self.ti_k_on = self.ti_k_kept = False
        if dialect == "ti" and model == ti.TI34 and self.setup.angle == "GRA":
            self.setup.angle = "DEG"  # the TI-34 has no gradians
        if self.mode not in modes:
            self._enter_mode("COMP")
        elif self.screen == "menu" or (self.screen == "stat_editor" and changed):
            self._to_calc()
        elif changed and self.screen.startswith("ti_"):
            self._to_calc()  # the data editor or settings screen of the calculator left

    def _pseudo(self, key: str) -> bool:  # noqa: PLR0911, PLR0912
        """Keys only some layouts have: a token key, a STAT submenu key, DATA, and the EL-531's
        HOME, CA, M-CLR, DRG, DRG▸, RANDOM and STO-or-(x,y)."""
        if key.startswith("TOK:"):
            token = key[4:]
            if self.rcl and TOKENS.get(token) is not None and TOKENS[token].kind == "statvar":
                self.rcl = False  # RCL x̄ on the EL-531: the statistic's value
                self.editor = Editor([Tok(token)])
                self.execute()
                return True
            self.sto = self.rcl = False
            self._insert_token(token)
            return True
        if self.screen == "menu" and key in SHARP_KEYS:
            return True  # these keys do nothing while a menu is open
        match key:
            case "HOME":
                self._enter_mode("COMP")
                return True
            case "CA":
                self._clear_all_values()
                return True
            case "MCLR":
                self.open_menu("sh_mclr")
                return True
            case "RANDOM":
                self.open_menu("sh_random")
                return True
            case "DRG":
                order = ("DEG", "RAD", "GRA")
                self.setup.angle = order[(order.index(self.setup.angle) + 1) % 3]
                return True
            case "DRGCONV":
                self._answer_then(self._convert_angle)
                return True
            case "STOXY":
                if self.mode == "STAT" and self.screen == "calc" and not self.showing_result:
                    sharp_sign.finish(self.editor)  # out of a signed number first (review)
                    self.editor.insert(",")  # (x,y) in STAT mode
                else:
                    self.sto, self.rcl = True, False
                return True
        if key.startswith("STATSUB:"):
            if self.mode == "STAT" and self.screen != "menu":
                self.open_menu("stat")
                self._menu_key(key.split(":", 1)[1])
            return True
        if key == "DATA":
            if self.mode == "STAT" and self.screen == "calc":
                self._data_entry()
            elif self.mode != "STAT":
                self._memory(minus=False)
            return True
        return False

    def _clear_all_values(self) -> None:
        """The EL-531's CA: the entry, the answer and the statistics data; M stays."""
        self.stat_rows = []
        self.variables["Ans"] = v.ZERO
        self.note = ""
        self._to_calc()

    def _convert_angle(self) -> None:
        """The EL-531's DRG▸: the answer from this angle unit into the next, which becomes the
        unit."""
        order = ("DEG", "RAD", "GRA")
        here = self.setup.angle
        there = order[(order.index(here) + 1) % 3]
        per_turn = {"DEG": 360.0, "RAD": 2 * math.pi, "GRA": 400.0}
        value = float(number(self.variables["Ans"])) * per_turn[there] / per_turn[here]
        self.setup.angle = there
        self.editor = Editor([Tok("Ans")])
        converted = _stat_number(value)
        self._set_ans(converted)
        self._show(converted)

    def _insert_token(self, token: str) -> None:
        if token not in TOKENS or self.screen not in ("calc", "table_fx", "stat_editor"):
            return
        editor = self._target_editor()
        if self.screen == "calc" and self.showing_result:
            self.editor = Editor()
            if TOKENS[token].kind in ("estimator", "postfix", "op"):
                self.editor.insert("Ans")
            self.showing_result = False
            self.result = None
            editor = self.editor
        self.note = ""
        editor.insert(token)

    def _data_entry(self) -> None:  # noqa: PLR0912
        """DATA (DT): the entry, x or x,y (and a frequency: x,f or x,y,f on the EL-531, x;f or
        x,y;f on the fx-82MS family), becomes a new data row; the screen counts the rows. DT with
        nothing typed enters the last row again."""
        if len(self.stat_rows) >= MAX_STAT_ROWS:
            return
        if self.showing_result or self.editor.is_empty():
            if self.stat_rows and self.dialect == "ms":
                self.stat_rows.append(list(self.stat_rows[-1]))
                self._count_rows()
            return
        items = fold_fraction_marks(self.editor.items)
        frequency: list[Item] | None = None
        for index, item in enumerate(items):
            if isinstance(item, Tok) and item.id == ";":
                items, frequency = items[:index], items[index + 1 :]
                break
        parts: list[list[Item]] = [[]]
        for item in items:
            if isinstance(item, Tok) and item.id == ",":
                parts.append([])
            else:
                parts[-1].append(item)
        columns = len(self.stat_columns())
        try:
            if not 1 <= len(parts) <= columns or (frequency is not None and not self.has_frequency):
                raise v.syntax_error()
            context = self.context(statistics=False)
            values = [number(evaluate(part, context)) for part in parts]
            if frequency is not None:
                if len(values) != columns - 1:
                    raise v.syntax_error()
                values.append(number(evaluate(frequency, context)))
        except CalcError as error:
            self.error = error.message
            self.screen = "error"
            return
        row = self._blank_row()
        for index, value in enumerate(values):
            row[index] = value
        if self.stat_type != "1-VAR" and len(values) == 1:
            return  # a pair needs its y
        self.stat_rows.append(row)
        self._count_rows()

    def _count_rows(self) -> None:
        self.editor = Editor()
        self.note = "n=" if self.dialect == "ms" else "DATA SET="
        self._show(v.rational(len(self.stat_rows)))
        self.showing_result = True

    # ------------------------------------------------------------------------------------------
    # the screen
    # ------------------------------------------------------------------------------------------

    def mode_name(self) -> str:
        """The mode as this calculator names it: SD or REG on the fx-82MS family, NORMAL on the
        EL-531, VERIF on the fx-82 and SX-II."""
        match self.dialect, self.mode:
            case "ms", "STAT":
                return "SD" if self.stat_type == "1-VAR" else "REG"
            case "sharp", "COMP":
                return "NORMAL"
            case "casio" | "sx2", "VERIFY":
                return "VERIF"
        return self.mode

    def mode_help(self) -> str:
        """How to get back to calculating, for the mode chip's tooltip."""
        back = "MODE 0 (NORMAL) or HOME" if self.dialect == "sharp" else "MODE 1 (COMP)"
        return (
            f"Calculation mode: click for the MODE menu (Ctrl+M). {back} goes back to calculating."
        )

    def menu_hint(self) -> tuple[str, str] | None:
        """The open menu's plain-English note (`menu_hints`), or None."""
        if self.screen == "menu":
            return menu_hints.hint(self.menu)
        if self.screen == "ti_mode":
            return menu_hints.hint("ti_mode")
        return None

    def entry_model(self) -> str:
        """The model a calculation ▲ shows was typed on, when that is not this one: re-run
        here it follows this model's rules, so its answer may differ."""
        if not (self.screen == "calc" and self.showing_result and self.history):
            return ""
        model = self.history[self.history_index].model
        return MODEL_NAMES.get(model, model) if model and model != self.ti_model else ""

    def _error_display(self) -> Display:
        """An error as this calculator words it. The EL-531 numbers its errors (Error 1 for
        syntax, Error 2 for the rest) and the HP 10s shows one line (emulator check 5, part X).
        Descriptive messages, the default (Simon, 2026-12-13), add a short explanation where the
        calculator's own is terse; standard ones show only the calculator's own."""
        prompt = "[AC] :Cancel  [◀][▶] :Goto"
        match self.dialect:
            case "sharp":
                syntax = self.error.startswith("Syntax")
                title = "Error 1" if syntax else "Error 2"
                kind = "Syntax error" if syntax else "Math error"
                footer = "" if self.standard_errors else f"{kind}: ◀ ▶ to edit"
                return Display("message", title=title, footer=footer)
            case "ms":
                return Display(
                    "message", title=self.error, footer="" if self.standard_errors else prompt
                )
        return Display("message", title=self.error, footer=prompt)

    def _ti_error_footer(self) -> str:
        """`Error`, as the TI shows; with descriptive messages, that K added to the line too."""
        if self.ti_k_error and not self.standard_errors:
            return "Error: K adds to every line.\nClear, then 2nd K turns it off"
        return "Error"

    def _history_waiting(self) -> bool:
        """The fx-82 and SX-II light ▲ on an empty line when there are answers to go back to
        (emulator check 5, Y1 and Y2)."""
        return (
            self.dialect in ("casio", "sx2")
            and self.screen == "calc"
            and not self.showing_result
            and self.editor.is_empty()
            and bool(self.history)
        )

    def annunciators(self) -> dict[str, bool]:
        """Which status indicators are lit (FR-FX-DSP-002)."""
        in_history = self.screen == "calc" and self.showing_result
        return {
            "S": self.shift,
            "A": self.alpha,
            "M": float(self.variables["M"]) != 0,
            "STO": self.sto,
            "RCL": self.rcl,
            "hyp": self.hyp_waiting,  # the 10s, EL-531 and TI-30XS prefix (FR-FX-UI-008)
            "K": self.ti_k_on,  # the TI-30XS's constant (TI-SmartView, E2)
            "STAT": self.mode == "STAT",
            "D": self.setup.angle == "DEG",
            "R": self.setup.angle == "RAD",
            "G": self.setup.angle == "GRA",
            "FIX": self.setup.disp == "Fix",
            "SCI": self.setup.disp == "Sci",
            "ENG": self.setup.disp == "Eng",  # the EL-531's ENG (emulator check 5, Y6)
            "Math": self.setup.input == "math",
            "Disp": in_history and self.statement_at < len(self.statements) - 1,
            "▲": (in_history and self.history_index > 0) or self._history_waiting(),
            "▼": in_history and self.history_index < len(self.history) - 1,
        }

    def answer(self) -> Seq:
        """The answer line as it is shown now."""
        if self.result is None:
            return ()
        if self.form == "fact":
            return self.fact
        if self.dialect == "ti" and self.ti_op_count[1]:
            # the TI-34 counts op1 and op2 in a row: 6×2 n=2 12 (TI-SmartView, F2)
            return (Text(f"n={self.ti_op_count[1]}  "), *self._answer())
        return self._answer()

    def _answer(self) -> Seq:
        if self.result is None:
            return ()
        if self.form == "fact":
            return self.fact
        result = self.result
        if self.dialect == "ms" and isinstance(result, Pair):
            result = result.first  # the HP 10s shows r (or x); RCL F gives the other
        shown = fmt.show(
            result,
            self.setup,
            self.form,
            mixed=self.mixed,
            eng=self.eng,
            prefer_exact=self._prefer_exact(),
            surd_first=self.dialect == "ti",
        )
        if self.dialect in ("ms", "sharp", "ti"):
            shown = fmt.ten_digits(shown, rounded=self.dialect == "ti")  # 0.333333333
        if self.dialect == "ms" and not self.setup.comma:
            shown = fmt.with_thousands(shown)  # 1,150. on the HP 10s (emulator check 2, C1)
        return fmt.with_comma(shown) if self.setup.comma else shown

    def answer_text(self) -> str:
        return to_text(self.answer())

    def display(self) -> Display:  # noqa: PLR0911, PLR0912
        natural = self.setup.input == "math"
        match self.screen:
            case "off":
                return Display("off")
            case "menu":
                spec = self.menu_spec()
                options = spec.options
                if self.dialect == "ti" and options and not (spec.up or spec.down):
                    options = ti.menu_lines(self, options)
                return Display("menu", title=spec.title, options=options)
            case "ti_mode":
                return Display("menu", options=ti.mode_lines(self), setting_rows=True)
            case "ti_statsetup":
                title = "1-VAR STATS" if self.ti_stat_setup == 1 else "2-VAR STATS"
                return Display(
                    "menu", title=title, options=ti_data.setup_lines(self), setting_rows=True
                )
            case "ti_data":
                return Display(
                    "grid",
                    input=self.ti_data_entry.layout(natural=natural),
                    grid=ti_data.grid(self),
                )
            case "ti_table_fx":
                function = self.ti_table_draft.layout(natural=natural)
                # an empty y= says what to type, as TI-SmartView does (check 5, AA1)
                hint = (Text("Enter function in x"),) if self.ti_table_draft.is_empty() else ()
                return Display("calc", title="y=", input=function, result=hint)
            case "ti_table_setup":
                return Display("menu", options=ti_table.setup_lines(self))
            case "ti_table":
                bottom = ti_table.bottom_line(self, natural=natural)
                return Display("grid", input=bottom, grid=ti_table.grid(self))
            case "message":
                return Display("message", title=self.message[0], footer=self.message[1])
            case "error" if self.dialect == "ti":
                # DIVIDE BY 0 over Error, as TI-SmartView shows them (check of 2026-12-05, A9)
                return Display("message", title=self.error, footer=self._ti_error_footer())
            case "error":
                return self._error_display()
            case "stat_editor":
                return Display(
                    "grid",
                    input=self.stat_entry.layout(natural=natural),
                    grid=self._stat_grid(),
                )
            case "table_fx":
                return Display(
                    "calc", title="f(X)=", input=self.table_function.layout(natural=natural)
                )
            case "table_prompt":
                name = ("Start?", "End?", "Step?")[self.table_prompt]
                current = fmt.show(self.table_range[self.table_prompt], self.setup, "decimal")
                return Display(
                    "calc",
                    title=name,
                    input=self.table_entry.layout(natural=natural),
                    result=() if not self.table_entry.is_empty() else current,
                )
            case "table":
                return Display("grid", grid=self._table_grid())
        if self.ti_k_kept:
            kept = Editor(self.ti_ops[ti.K_OP])
            return Display("calc", title="K=", input=kept.layout(natural=natural, cursor=False))
        # typing clears the note, but op1=, op2= or K= stays while its operation is typed
        title = "VERIFY" if self.mode == "VERIFY" else ti.entry_title(self) or self.note
        return Display(
            "calc",
            title=title,
            input=self.editor.layout(natural=natural, cursor=not self.showing_result),
            result=self.answer(),
        )

    def _cell(self, value: Number | Value | str | None) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, (bool, Pair)):
            return to_text(fmt.show(value, self.setup))
        x = float(number(value))
        return to_text(fmt.decimal(x, Setup(disp="Sci", digits=6) if _wide(x) else self.setup))

    def _stat_grid(self) -> Grid:
        headers = self.stat_columns()
        rows = []
        last = len(self.stat_rows)
        for index in range(self.stat_top, min(self.stat_top + GRID_ROWS, last + 1)):
            if index < last:
                rows.append(tuple(self._cell(cell) for cell in self.stat_rows[index]))
            else:
                rows.append(tuple("" for _ in headers))
        cursor = (self.stat_cursor[0] - self.stat_top, self.stat_cursor[1])
        return Grid(headers, tuple(rows), self.stat_top + 1, cursor)

    def _table_grid(self) -> Grid:
        rows = tuple(
            (self._cell(x), self._cell(fx))
            for x, fx in self.table_rows[self.table_top : self.table_top + GRID_ROWS]
        )
        cursor = (self.table_cursor[0] - self.table_top, self.table_cursor[1])
        return Grid(("X", "F(X)"), rows, self.table_top + 1, cursor)

    # ------------------------------------------------------------------------------------------
    # settings shortcuts the CASSim menus use (they change state as SETUP would)
    # ------------------------------------------------------------------------------------------

    def set_angle(self, angle: Literal["DEG", "RAD", "GRA"]) -> None:
        if angle == "GRA" and self.dialect == "ti" and self.ti_model == ti.TI34:
            angle = "DEG"  # the TI-34 has no gradians: the cycle goes round to degrees
        self.setup.angle = angle

    def reset(self) -> None:
        """Everything back to its starting state (CLR 3 without the questions), keeping the
        keypad layout's modes and display."""
        fresh = ScientificState(
            rng=self.rng,
            allowed_modes=self.allowed_modes,
            linear_layout=self.linear_layout,
            dialect=self.dialect,
            ti_model=self.ti_model,
        )
        fresh.setup = fresh.default_setup()
        for name in fresh.__dataclass_fields__:
            setattr(self, name, getattr(fresh, name))

    def load_items(self, items: list[Item]) -> None:
        """Put an entry on the calculation screen (Examples)."""
        self.editor = Editor(items)
        self.result = None
        self.showing_result = False
        self.screen = "calc"

    # ------------------------------------------------------------------------------------------
    # files and share links (FR-FX-SHR-001 to -006)
    # ------------------------------------------------------------------------------------------

    def to_dict(self, *, history: bool = True) -> dict[str, Any]:
        defaults = Setup().to_dict()
        data: dict[str, Any] = {"mode": self.mode}
        setup = {key: v for key, v in self.setup.to_dict().items() if v != defaults[key]}
        if setup:
            data["setup"] = setup  # only what differs, so links stay short
        if self.mode == "STAT":
            data["stat_type"] = self.stat_type
        saved = {
            name: dump_number(value)
            for name, value in self.variables.items()
            if not _is_zero(value)
        }
        if saved:
            data["variables"] = saved
        if self.mode != "TABLE" and not self.editor.is_empty():
            data["entry"] = dump_items(self.editor.items)
        if self.stat_rows:
            data["stat"] = [[dump_cell(cell) for cell in row] for row in self.stat_rows]
        if not self.table_function.is_empty():
            data["table"] = {
                "f": dump_items(self.table_function.items),
                "range": [dump_number(x) for x in self.table_range],
            }
        if history and self.history:
            kept = self.history[-10:]
            data["history"] = [dump_items(entry.items) for entry in kept]
            # always: a file is opened before the app gives the model, so the entries cannot
            # take this one's (review)
            data["history_models"] = [entry.model for entry in kept]
        if any(self.ti_lists):
            data["ti_lists"] = [[dump_number(x) for x in items] for items in self.ti_lists]
        if not self.ti_table_function.is_empty():
            data["ti_table"] = {
                "f": dump_items(self.ti_table_function.items),
                "start": dump_number(self.ti_table_start),
                "step": dump_number(self.ti_table_step),
                "ask": self.ti_table_ask,
                "xs": [dump_number(x) for x in self.ti_table_xs],
            }
        if self.ti_settings != ti.TiSettings():
            settings = self.ti_settings
            data["ti"] = {
                "notation": settings.notation,
                "places": settings.places,
                "autosimp": settings.autosimp,
            }
        return data

    def from_dict(self, data: object) -> None:  # noqa: PLR0912, PLR0915
        """Replace the state with a saved one. Entries are tokens and are only parsed, never run:
        answers in the history are worked out again here."""
        if not isinstance(data, dict):
            msg = "the calculator state is not an object"
            raise DocumentFileError(msg)
        fresh = ScientificState(  # the keypad layout stays: opening a file does not change it
            rng=self.rng,
            allowed_modes=self.allowed_modes,
            linear_layout=self.linear_layout,
            dialect=self.dialect,
            ti_model=self.ti_model,
        )
        try:
            fresh.setup = Setup.from_dict(data.get("setup"))
            saved_ti = data.get("ti", {})
            if isinstance(saved_ti, dict):
                notation, places = saved_ti.get("notation"), saved_ti.get("places")
                if notation in ti.MODE_ROWS[1]:
                    fresh.ti_settings.notation = notation
                if isinstance(places, int) and -1 <= places <= 9:  # noqa: PLR2004
                    fresh.ti_settings.places = places
                fresh.ti_settings.autosimp = saved_ti.get("autosimp") is True
            saved_lists = data.get("ti_lists")
            if isinstance(saved_lists, list) and len(saved_lists) == len(ti_data.LISTS):
                fresh.ti_lists = [
                    [load_number(x) for x in items[: ti_data.MAX_ITEMS]]
                    for items in saved_lists
                    if isinstance(items, list)
                ]
                if len(fresh.ti_lists) != len(ti_data.LISTS):
                    fresh.ti_lists = [[], [], []]
            saved_table = data.get("ti_table")
            if isinstance(saved_table, dict):
                fresh.ti_table_function = Editor(load_items(saved_table.get("f", [])))
                fresh.ti_table_start = load_number(saved_table.get("start", 0))
                fresh.ti_table_step = load_number(saved_table.get("step", 1))
                fresh.ti_table_ask = saved_table.get("ask") is True
                fresh.ti_table_xs = [
                    load_number(x) for x in saved_table.get("xs", [])[: ti_table.MAX_ASKED]
                ]
            mode = data.get("mode", "COMP")
            # A TI MultiView has no modes of this kind and no key to leave one: a file saved
            # in STAT or TABLE on another calculator opens in COMP there. (On the others the
            # app switches an extra mode on for a file that needs it.)
            lacking = self.dialect == "ti" and mode not in self.allowed_modes
            fresh.mode = mode if mode in ALL_MODES and not lacking else "COMP"
            stat_type = data.get("stat_type", "1-VAR")
            fresh.stat_type = stat_type if stat_type in STAT_TYPES else "1-VAR"
            saved = data.get("variables", {})
            if isinstance(saved, dict):
                for name, value in saved.items():
                    if name in fresh.variables:
                        fresh.variables[name] = load_number(value)
            columns = len(fresh.stat_columns())
            for row in data.get("stat", [])[:MAX_STAT_ROWS]:
                if not isinstance(row, list) or len(row) != columns:
                    raise DocumentFileError("a STAT row has the wrong number of columns")
                fresh.stat_rows.append([load_cell(cell) for cell in row])
            table = data.get("table")
            if isinstance(table, dict):
                fresh.table_function = Editor(load_items(table.get("f", [])))
                bounds = table.get("range", [])
                if isinstance(bounds, list) and len(bounds) == 3:  # noqa: PLR2004
                    fresh.table_range = [load_number(x) for x in bounds]
            memories = dict(fresh.variables)
            fresh.replaying = True  # opened before the app gives the model: no fx-82 budget
            for items in data.get("history", [])[-10:]:
                fresh.editor = Editor(load_items(items))
                fresh.execute()
                if fresh.screen != "calc":
                    fresh.screen = "calc"
                    fresh.error = ""
            fresh.variables = memories  # replaying the history must not change Ans, X or Y
            fresh.replaying = False
            models = data.get("history_models")
            if isinstance(models, list) and len(models) == len(fresh.history):
                for entry, model in zip(fresh.history, models, strict=True):
                    entry.model = model if isinstance(model, str) else ""
            entry = load_items(data.get("entry", []))
            fresh.editor = Editor(entry)
            fresh.result = None
            fresh.showing_result = False
            last = fresh.history[-1] if fresh.history else None
            if last is not None and entry and dump_items(entry) == dump_items(last.items):
                fresh.history_index = len(fresh.history) - 1
                fresh._show(last.value)  # the calculation on screen when it was saved
        except (TypeError, ValueError, KeyError, AttributeError, ZeroDivisionError) as error:
            if isinstance(error, DocumentFileError):
                raise
            msg = f"the calculator state is damaged: {error}"
            raise DocumentFileError(msg) from error
        screens: dict[str, ScreenKind] = {"STAT": "stat_editor", "TABLE": "table_fx"}
        fresh.screen = screens.get(fresh.mode, "calc")
        if fresh.mode == "STAT" and not fresh.stat_rows:
            fresh.screen = "calc"
        if fresh.mode == "TABLE":
            fresh.editor = fresh.table_function
        for name in fresh.__dataclass_fields__:
            setattr(self, name, getattr(fresh, name))

    def to_document(self, name: str = "Untitled", *, history: bool = True) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "schema": SCHEMA,
            "device": DEVICE_ID,
            "name": name,
            "calculator": self.to_dict(history=history),
        }

    def dumps(self, name: str = "Untitled", *, compact: bool = False) -> str:
        document = self.to_document(name)
        if compact:
            return json.dumps(document, ensure_ascii=False, separators=(",", ":"))
        return json.dumps(document, ensure_ascii=False, indent=1)

    def loads(self, text: str) -> str:
        """Open a document's text; returns its name. Another device's file is refused with the
        site that opens it (FR-PROF-009), and nothing changes."""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            msg = f"the file is not valid JSON: {error}"
            raise DocumentFileError(msg) from error
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            msg = "this is not a CASSim document"
            raise DocumentFileError(msg)
        device = data.get("device", "nspire")
        if device != DEVICE_ID:
            here = devices.app_name(DEVICE_ID)
            msg = f"this document is for {devices.app_name(device)}, not {here}"
            raise DocumentFileError(msg)
        self.from_dict(data.get("calculator"))
        name = data.get("name", "Untitled")
        return name if isinstance(name, str) else "Untitled"

    def share_fragment(self, name: str = "Untitled") -> str:
        """The share link fragment (no `#`): a compressed document, history left out."""
        text = json.dumps(
            self.to_document(name, history=False), ensure_ascii=False, separators=(",", ":")
        )
        packed = zlib.compress(text.encode("utf-8"), 9)
        fragment = SHARE_PREFIX + base64.urlsafe_b64encode(packed).decode("ascii").rstrip("=")
        if len(fragment) > MAX_FRAGMENT:
            msg = f"the link would be {len(fragment)} characters (the limit is {MAX_FRAGMENT})"
            raise ValueError(msg)
        return fragment

    def open_fragment(self, fragment: str) -> bool:
        """Load a share link's state. False when the fragment is not a share link."""
        body = fragment.lstrip("#/")
        if not body.startswith(SHARE_PREFIX):
            return False
        body = body[len(SHARE_PREFIX) :]
        try:
            packed = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
            expander = zlib.decompressobj()
            raw = expander.decompress(packed, MAX_JSON)
            if expander.unconsumed_tail:
                msg = "the link holds too much data"
                raise DocumentFileError(msg)
            self.loads(raw.decode("utf-8"))
        except (ValueError, zlib.error) as error:
            if isinstance(error, DocumentFileError):
                raise
            msg = f"the link is damaged: {error}"
            raise DocumentFileError(msg) from error
        return True


# ---- what each key types --------------------------------------------------------------------

type Action = tuple[str, ...]  # ("tok", id, ...) or ("tmpl", kind, slot, absorb, filled...)


def _tok(*ids: str) -> Action:
    return ("tok", *ids)


def _tmpl(kind: TmplKind, slot: int = 0, *, absorb: bool = False, filled: str = "") -> Action:
    return ("tmpl", kind, str(slot), "1" if absorb else "", filled)


_PLAIN: dict[str, Action] = {
    **{digit: _tok(digit) for digit in k.DIGITS},
    k.DOT: _tok("."),
    k.ADD: _tok("+"),
    k.SUB: _tok("−"),
    k.MUL: _tok("×"),
    k.DIV: _tok("÷"),
    k.LPAREN: _tok("("),
    k.RPAREN: _tok(")"),
    k.NEG: _tok("neg"),
    k.ANS: _tok("Ans"),
    k.X2: _tok("²"),
    k.X3: _tok("³"),
    k.XINV: _tok("⁻¹"),
    k.LOG: _tok("log("),
    k.LN: _tok("ln("),
    k.EXP: _tmpl("exp10"),
    k.FRAC: _tmpl("frac", absorb=True),
    k.SQRT: _tmpl("sqrt"),
    k.POW: _tmpl("pow"),
    k.ABS: _tmpl("abs"),
    k.LOGAB: _tmpl("logab"),
    k.REL_EQ: _tok("="),
    k.REL_LT: _tok("<"),
    k.REL_GT: _tok(">"),
}
_SHIFTED: dict[str, Action] = {
    "0": _tok("Rnd("),
    k.DOT: _tok("Ran#"),
    k.EXP: _tok("π"),
    k.ADD: _tok("Pol("),
    k.SUB: _tok("Rec("),
    k.MUL: _tok("nPr"),
    k.DIV: _tok("nCr"),
    k.LPAREN: _tok("%"),
    k.RPAREN: _tok(","),
    k.XINV: _tok("!"),
    k.FRAC: _tmpl("mixed", absorb=True),
    k.SQRT: _tmpl("root", 1, filled="3"),
    k.POW: _tmpl("root"),
    k.LOG: ("seq", "ten"),
    k.LN: ("seq", "e"),
}
_ALPHA: dict[str, Action] = {
    **{key: _tok(name) for key, name in k.VARIABLE_KEYS.items()},
    k.X3: _tok(":"),  # the fx-82's multi-statement colon
    k.DOT: _tok("RanInt#("),
    k.EXP: _tok("e"),
    k.MUL: _tok("GCD("),
    k.DIV: _tok("LCM("),
}


def split_statements(items: list[Item]) -> list[list[Item]]:
    """An entry cut at its colons (multi-statements); one part when it has none."""
    parts: list[list[Item]] = [[]]
    for item in items:
        if isinstance(item, Tok) and item.id == ":":
            parts.append([])
        else:
            parts[-1].append(item)
    return parts


def join_statements(parts: list[list[Item]]) -> list[Item]:
    joined: list[Item] = []
    for index, part in enumerate(parts):
        if index:
            joined.append(Tok(":"))
        joined.extend(copy.deepcopy(part))
    return joined


def key_action(key: str, *, shift: bool, alpha: bool, hyp: bool) -> Action | None:
    """What a key types into an entry, or None if it types nothing."""
    if key in (k.SIN, k.COS, k.TAN) and not alpha:
        name = {k.SIN: "sin", k.COS: "cos", k.TAN: "tan"}[key] + ("h" if hyp else "")
        return _tok(f"{name}⁻¹(" if shift else f"{name}(")
    if alpha:
        return _ALPHA.get(key)
    if shift:
        return _SHIFTED.get(key)
    return _PLAIN.get(key)


def action_continues(action: Action) -> bool:
    """Whether the action, typed just after an answer, starts with Ans (Ans+, Ans², Ans×10³)."""
    if action[0] == "tok":
        return TOKENS[action[1]].kind in ("op", "postfix", "estimator")
    return action[0] == "tmpl" and action[1] in ("pow", "exp10")


def apply_action(editor: Editor, action: Action) -> None:
    match action[0]:
        case "tok":
            editor.insert(*action[1:])
        case "tmpl":
            kind = cast("TmplKind", action[1])
            filled = (tuple(action[4]),) if action[4] else ()
            editor.template(kind, filled, int(action[2]), absorb=bool(action[3]))
        case "seq":  # 10■ and e■: the base, then an empty power
            if editor.insert(action[1]):
                editor.template("pow")


# ---- saving entries and numbers -------------------------------------------------------------


def dump_items(items: list[Item]) -> list[Any]:
    out: list[Any] = []
    for item in items:
        if isinstance(item, Tok):
            out.append(item.id)
        else:
            out.append({"t": item.kind, "s": [dump_items(slot) for slot in item.slots]})
    return out


def load_items(data: object, depth: int = 0) -> list[Item]:
    if not isinstance(data, list) or depth > MAX_DEPTH:
        msg = "an entry is damaged"
        raise DocumentFileError(msg)
    items: list[Item] = []
    for entry in data:
        if isinstance(entry, str):
            if entry not in TOKENS:
                msg = f"unknown key {entry!r} in an entry"
                raise DocumentFileError(msg)
            items.append(Tok(entry))
        elif isinstance(entry, dict) and entry.get("t") in SLOTS:
            kind = cast("TmplKind", entry["t"])
            slots = entry.get("s", [])
            if not isinstance(slots, list) or len(slots) != SLOTS[kind]:
                msg = "a template in an entry is damaged"
                raise DocumentFileError(msg)
            items.append(Tmpl(kind, [load_items(slot, depth + 1) for slot in slots]))
        else:
            msg = "an entry is damaged"
            raise DocumentFileError(msg)
    if depth == 0 and count(items) > MAX_ITEMS:
        msg = "an entry is too long"
        raise DocumentFileError(msg)
    return items


def dump_number(value: Number) -> object:
    """A number in a file: an exact value as [[radicand, π power, "p/q"], ...], a decimal as a
    JSON number."""
    if isinstance(value, Exact):
        return [[r, p, str(c)] for r, p, c in value.terms]
    return float(value)


def load_number(data: object) -> Number:
    if isinstance(data, bool):
        raise DocumentFileError("a number is damaged")
    if isinstance(data, (int, float)):
        x = float(data)
        if not math.isfinite(x) or abs(x) >= v.MAX_MAGNITUDE:
            raise DocumentFileError("a number is out of range")
        return x
    if isinstance(data, list):
        total: Number = v.ZERO
        for term in data[: v.MAX_TERMS]:
            if not (isinstance(term, list) and len(term) == 3):  # noqa: PLR2004
                raise DocumentFileError("a number is damaged")
            radicand, power, coeff = term
            if (
                not isinstance(radicand, int)
                or not 1 <= radicand <= v.MAX_FACTOR
                or power not in (0, 1)
                or not isinstance(coeff, str)
                or len(coeff) > 2 * v.MAX_DIGITS + 1
            ):
                raise DocumentFileError("a number is damaged")
            part = v.mul(v.rational(Fraction(coeff)), v.sqrt(v.rational(radicand)))
            if power:
                part = v.mul(part, v.PI)
            total = v.add(total, part)
        return total
    raise DocumentFileError("a number is damaged")


def dump_cell(value: Number | None) -> object:
    return None if value is None else dump_number(value)


def load_cell(data: object) -> Number | None:
    return None if data is None else load_number(data)


def _is_tok(item: Item, token: str) -> bool:
    return isinstance(item, Tok) and item.id == token


def fold_fraction_marks(items: list[Item]) -> list[Item]:
    """The linear calculators' a b/c marks as fractions: 2⌟3 is two thirds and 1⌟2⌟3 is one and
    two thirds. A mark without numbers on both sides is left for the parser to reject."""
    if not any(_is_tok(item, "⌟") for item in items):
        return list(items)

    def digit(item: Item) -> bool:
        return isinstance(item, Tok) and item.id in DIGITS_DOT

    out: list[Item] = []
    index = 0
    while index < len(items):
        item = items[index]
        if not _is_tok(item, "⌟"):
            out.append(item)
            index += 1
            continue
        start = len(out)
        while start > 0 and digit(out[start - 1]):
            start -= 1
        first = out[start:]
        parts = [first]
        cursor = index
        while cursor < len(items) and _is_tok(items[cursor], "⌟") and len(parts) < 3:  # noqa: PLR2004
            cursor += 1
            run: list[Item] = []
            while cursor < len(items) and digit(items[cursor]):
                run.append(items[cursor])
                cursor += 1
            parts.append(run)
        if any(not part for part in parts):
            out.append(item)
            index += 1
            continue
        del out[len(out) - len(first) :]
        out.append(Tmpl("frac" if len(parts) == 2 else "mixed", [list(part) for part in parts]))  # noqa: PLR2004
        index = cursor
    return out


DIGITS_DOT = frozenset("0123456789.")


_SEXAGESIMAL_KINDS = frozenset({"digit", "dot", "op", "neg", "lparen", "rparen"})


def _sexagesimal(items: list[Item]) -> bool:
    """An entry of ° ' " values joined by + − × ÷ and brackets, whose answer the fx-82 shows in
    degrees, minutes and seconds (manual: Degree, Minute, Second Calculations; 12°34'56" =
    stays 12°34'56", emulator check 1, B6). A function such as sin( gives a decimal."""
    has_dms = False
    for item in items:
        if not isinstance(item, Tok):
            return False
        if item.id == "dms":
            has_dms = True
        elif item.id in ("nPr", "nCr") or TOKENS[item.id].kind not in _SEXAGESIMAL_KINDS:
            return False
    return has_dms


def _store_target(items: list[Item]) -> str:
    """The variable a statement ends by storing into (`A×3→A`), or ""."""
    if len(items) > 2 and _is_tok(items[-2], "→") and isinstance(items[-1], Tok):  # noqa: PLR2004
        name = items[-1].id
        if name in k.VARIABLE_KEYS.values():
            return name
    return ""


def _is_zero(value: Number) -> bool:
    return isinstance(value, Exact) and not value.terms


def _stat_number(x: float) -> Number:
    if math.isnan(x):
        raise v.math_error()
    if x == int(x) and abs(x) < 1e15:  # noqa: PLR2004
        return v.rational(int(x))
    return v.check(x)


def _wide(x: float) -> bool:
    return x != 0 and (abs(x) >= 1e6 or abs(x) < 1e-3)  # noqa: PLR2004
