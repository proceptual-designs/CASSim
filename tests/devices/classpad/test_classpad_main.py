"""The ClassPad's Main application: its history model and its view, run headless.

Requirements: FR-CPD-001 (the Main application's history and recalculation), FR-PROF-013 (a
device being built is not offered on Home), FR-DOC-003, FR-DOC-010 and FR-PROF-009 (documents).
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import math
from collections.abc import Callable, Coroutine, Sequence
from types import SimpleNamespace
from typing import Any, cast

import flet as ft
import pytest

from cassim import bundle
from cassim.app import sizes
from cassim.app.appearance import LIKE_CALCULATOR, MATCH_THEME, Appearance
from cassim.app.back import OpenMenus
from cassim.app.home import home_choices
from cassim.app.shell import BrowserOffers
from cassim.app.theme import THEMES, contrast
from cassim.core.settings import PRESETS
from cassim.device.editor import Template
from cassim.device.editor_ast import result_row
from cassim.device.engine import LocalEngine
from cassim.device.wizard import Wizard
from cassim.devices import load
from cassim.devices.classpad import (
    catalog_list,
    document,
    keyboards,
    menus,
    number_table,
    sequences,
)
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.graph_table import DEFAULT_WINDOW, GraphTable, axes
from cassim.devices.classpad.main import LIMIT, Calculator, MainArea
from cassim.devices.classpad.number_table import TableInput
from cassim.devices.classpad.ui import skin
from cassim.devices.classpad.ui.app import (
    GRAPH_APP,
    SEQ_APP,
    SHEET_APP,
    STAT_APP,
    ClassPadApp,
    menu_panel_style,
)
from cassim.doc.serialize import DocumentFileError
from cassim.doc.share import encode_text
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Align, Fill, Label, Segments


def calculator() -> Calculator:
    return Calculator(LocalEngine(CLASSPAD))


def entries(area: MainArea) -> list[tuple[str, str]]:
    return [(pair.entry, pair.text) for pair in area.pairs]


def test_entries_run_in_order_and_ans_follows() -> None:
    async def run() -> MainArea:
        area, calc = MainArea(), calculator()
        for entry in ("3=>a", "a^2", "+1", "solve(x^2-x-6=0,x)", "1+"):
            await area.submit(entry, calc)
        return area

    area = asyncio.run(run())
    assert entries(area)[:4] == [
        ("3=>a", "3"),
        ("a^2", "9"),
        ("+1", "10"),  # starts with ans (digest 3.3)
        ("solve(x^2-x-6=0,x)", "{x=-2,x=3}"),
    ]
    assert area.pairs[4].error == "Invalid Syntax"


def test_changing_an_entry_calculates_it_and_those_below_again() -> None:
    """SDD-16 4.3: EXE on an edited entry recalculates it and every entry below, in order, with
    ans starting from the entry above."""

    async def run() -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[int]]:
        area, calc = MainArea(), calculator()
        for entry in ("3=>a", "a^2", "+1", "solve(x^2=a+1,x)"):
            await area.submit(entry, calc)
        seen: list[int] = []
        await area.edit(0, "5=>a", calc, seen.append)
        first = entries(area)
        await area.edit(2, "+10", calc)
        return first, entries(area), seen

    first, second, seen = asyncio.run(run())
    assert first == [
        ("5=>a", "5"),
        ("a^2", "25"),
        ("+1", "26"),
        ("solve(x^2=a+1,x)", "{x=-√6,x=√6}"),
    ]
    assert seen == [0, 1, 2, 3]
    assert second[2] == ("+10", "35")


def test_the_history_keeps_thirty_pairs_and_settings_reach_the_engine() -> None:
    async def run() -> tuple[MainArea, str]:
        area, calc = MainArea(), calculator()
        for n in range(LIMIT + 5):
            await area.submit(str(n), calc)
        calc.settings = basic_format.toggled(calc.settings, "format")  # Decimal
        return area, (await area.submit("1/3", calc)).text

    area, third = asyncio.run(run())
    assert len(area.pairs) == LIMIT
    assert area.pairs[0].entry == "6"
    assert third == "0.3333333333"


# ---- the view -----------------------------------------------------------------------------------


class FakePage(SimpleNamespace):
    def __init__(self) -> None:
        super().__init__(
            width=1200, height=800, controls=[], title="", padding=0, bgcolor="",
            theme_mode=None, on_keyboard_event=None, on_resize=None, fonts={},
            # The view named in the address, as the browser tests do: these tests were written
            # for Computer view, and a large window now opens in Tablet (Simon, 2026-12-05)
            url="https://cassim.test/#/classpad/computer",
        )  # fmt: skip
        self.tasks: list[Coroutine[Any, Any, Any]] = []
        self.dialogs: list[ft.AlertDialog] = []
        self._dialogs = SimpleNamespace(controls=self.dialogs)  # as Flet's open-dialog stack

    def show_dialog(self, dialog: ft.AlertDialog) -> None:
        dialog.open = True
        self.dialogs.append(dialog)

    def pop_dialog(self) -> None:
        self.dialogs.pop().open = False

    def add(self, control: ft.Control) -> None:
        self.controls.append(control)

    def update(self) -> None:
        pass

    def run_task(self, handler: Callable[..., Coroutine[Any, Any, Any]], *args: object) -> None:
        self.tasks.append(handler(*args))

    def run_tasks(self) -> None:
        while self.tasks:  # a task may queue another (Paste types, which focuses the entry)
            asyncio.run(self.tasks.pop(0))


class FakeShell:
    def __init__(self, store: dict[str, str] | None = None) -> None:
        self.page = FakePage()
        self.home: Callable[[], None] | None = None
        self.appearance = Appearance()
        self.notices: list[tuple[str, str]] = []
        self.store = {} if store is None else store  # the app's storage, kept through a reload
        self.exported: list[tuple[str, str]] = []
        self.picked: str | None = None
        self.asked: list[tuple[str, ...]] = []  # what each file picker offered
        self.offers = BrowserOffers()  # what the browser reports: a mouse, not a finger
        self.route = ""  # the page's address fragment: `/doc=...` when opened from a link
        self.shared: list[tuple[str, str]] = []  # the Share link dialogs shown: (url, what)
        self.caps_lock: bool | None = None  # the computer's, as the page reports it
        self.avoid_cutout = False  # the shell's shared Avoid cutout (`cassim.app.cutout`)

    def toggle_avoid_cutout(self) -> bool:
        self.avoid_cutout = not self.avoid_cutout
        return self.avoid_cutout

    def link(self, fragment: str) -> str:
        return f"https://cassim.test/#/{fragment}"

    def share_link(self, url: str, what: str, width: float = 420) -> None:
        self.shared.append((url, what))

    async def read(self, key: str) -> str | None:
        return self.store.get(key)

    async def read_kept(self, key: str, *_also: str) -> str | None:
        return await self.read(key)

    def read_failed(self, key: str) -> bool:
        return False

    async def written(self, *keys: str) -> bool:
        return True

    def write(self, key: str, text: str) -> None:
        self.store[key] = text

    def remove(self, key: str) -> None:
        self.store.pop(key, None)

    def confirm(self, title: str, message: str, action: str, accept: Any) -> None:
        self.notices.append((title, message))
        self.page.run_task(accept)

    async def save_file(self, name: str, text: str, title: str = "") -> None:
        self.exported.append((name, text))

    async def pick_file(self, extensions: tuple[str, ...], title: str = "") -> str | None:
        self.asked.append(extensions)
        return self.picked

    async def load_appearance(self) -> str:
        return ""

    def engine(self) -> None:
        return None  # the desktop: the engine runs in this process

    def notice(self, title: str, message: str, closed: Callable[[], None] | None = None) -> None:
        self.notices.append((title, message))
        if closed is not None:  # one the app closes itself (`dialog_ok`)
            self.page.show_dialog(ft.AlertDialog(on_dismiss=lambda _: closed()))

    def cannot_translate(self, message: str, page: str) -> None:
        self.notices.append((page, message))

    def copy(self, text: str) -> None:
        self.clipboard = text

    async def pasted(self) -> str:
        return getattr(self, "clipboard", "")

    def watch_menus(self, root: object = None) -> None:
        self.watched = root  # Back's menus (`Shell.watch_menus`)


def started(store: dict[str, str] | None = None, *, line: bool = True) -> ClassPadApp:
    """The app, started. These tests type in line form unless `line` is false: the 2D entry
    line has its own tests (test_classpad_2d.py)."""
    shell = FakeShell(store)
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    if line:
        app.toggle_line_input()
    return app


def type_entry(app: ClassPadApp, text: str) -> None:
    app._set_entry(text, field=app.entry)  # line input or the 2D entry line
    app.execute()
    page: Any = app.page
    page.run_tasks()


def test_the_view_shows_entries_results_and_the_basic_format() -> None:
    app = started()
    type_entry(app, "solve(x^2-x-6=0,x)")
    assert [(p.entry, p.text, p.error) for p in app.area.pairs] == [
        ("solve(x^2-x-6=0,x)", "{x=-2,x=3}", None),
    ]
    assert len(app.history.controls) == 1
    assert app.entry.value == ""
    # An error is a dialog; the entry stays, not run, and the history gains nothing (ClassPad
    # check 2, G3, G11, K2)
    type_entry(app, "1+")
    assert len(app.area.pairs) == 1
    assert app.entry.value == "1+"
    shell: Any = app.shell
    assert shell.notices[-1] == ("ERROR!", "Invalid Syntax")
    type_entry(app, "Define r(x)=r(x-1)")
    assert app.entry.value == "Define r(x)=r(x-1)"
    assert shell.notices[-1] == ("ERROR!", "Circular Reference")
    words = [app.status_words[item].value for item in ("assistant", "format", "domain", "angle")]
    assert words == ["Alg", "Standard", "Real", "Rad"]
    app.toggle("angle")
    assert app.status_words["angle"].value == "Deg"
    type_entry(app, "sin(30)")
    assert app.area.pairs[-1].text == "1/2"


def test_clicking_an_entry_changes_it_and_recalculates_below() -> None:
    app = started()
    for text in ("2=>b", "b^3"):
        type_entry(app, text)
    app.start_editing(0)
    assert app.entry.value == "2=>b"
    assert app.editing_label.visible
    type_entry(app, "4=>b")
    assert [p.text for p in app.area.pairs] == ["4", "64"]
    assert app.editing is None
    assert not app.editing_label.visible


def test_the_classpad_is_in_the_bundle_and_on_home() -> None:
    """FR-PROF-013: from 0.3.0 the all-in-one bundle holds the ClassPad, so Home opens it on
    every site; a single-device build without it still shows it as coming soon."""
    assert "classpad" in bundle.DEVICES
    assert "classpad" not in bundle.PREVIEW
    assert next(c for c in home_choices(bundle.DEVICES) if c.id == "classpad").available
    assert not next(c for c in home_choices(("nspire",)) if c.id == "classpad").available
    assert load("classpad").ui == "cassim.devices.classpad.ui"


@pytest.mark.parametrize("item", ["format", "domain", "angle"])
def test_each_status_word_changes_its_setting(item: str) -> None:
    before = basic_format.default_settings()
    after = basic_format.toggled(before, item)
    assert basic_format.status_words(after) != basic_format.status_words(before)


# ---- the soft keyboard --------------------------------------------------------------------------


def press(app: ClassPadApp, *labels: str) -> None:
    """Press the keys with these labels on the keyboard showing, in order."""
    for label in labels:
        board = keyboards.keyboard(app.keyboard_name, capitals=app.capitals)
        key = next(k for row in board.rows for k in row if k.label == label)
        app.press(key)
        page: Any = app.page
        page.run_tasks()


def test_the_math_keyboards_have_the_device_layout() -> None:
    """Digest 2.4 and cp-video-notes.md: shared top and bottom rows, five keys wide."""
    for name in ("Math1", "Math2", "Math3", "Trig"):
        board = keyboards.keyboard(name)
        assert [k.label for k in board.rows[0]] == ["Line", "■/■", "√■", "π", "⇒"]
        assert [k.label for k in board.rows[-1]] == ["⌫", "Copy", "Paste", "ans", "EXE"]
        assert all(len(row) <= 5 for row in board.rows)
    math3 = [k.label for row in keyboards.MATH3.rows[1:4] for k in row]
    assert math3 == ["Define", "f", "g", "i", "∞", "solve(", "dSlv", "'", "{■■", "|",
                     "<", ">", "( )", "{ }", "[ ]"]  # fmt: skip
    assert keyboards.MATH1.rows[0][0].enabled  # Line: line input or templates
    assert keyboards.keyboard("Var", capitals=True).rows[0][0].label == "A"
    # ClassPad emulator check 1, D1: Var has six letters a row; Math1 has the three-box DMS key
    var = keyboards.keyboard("Var")
    assert [k.label for k in var.rows[0]] == list("abcdef")
    assert [k.label for k in var.rows[4]] == ["y", "z", "( )", ",", "⇒", "CAPS"]
    assert keyboards.MATH1.rows[3][0].label == "■°■'■\""
    with pytest.raises(KeyError):
        keyboards.keyboard("Catalog")


def test_keys_type_at_the_caret_and_backspace_deletes() -> None:
    sqrt = keyboards.Key("√■", "√(")
    assert keyboards.typed("2+9", 2, 2, sqrt) == ("2+√(9", 4)
    assert keyboards.typed("2+9", 2, 3, sqrt) == ("2+√(", 4)  # replaces the selection
    assert keyboards.typed("", 0, 0, keyboards.Key("( )", "()", back=1)) == ("()", 1)
    assert keyboards.backspace("abc", 3, 3) == ("ab", 2)
    assert keyboards.backspace("abc", 0, 2) == ("c", 0)
    assert keyboards.backspace("", 0, 0) == ("", 0)
    math2 = {key.label: key for row in keyboards.keyboard("Math2").rows for key in row}
    assert keyboards.typed("", 0, 0, math2["[■;■]"]) == ("[[][]]", 2)  # in the first row
    math3 = {key.label: key for row in keyboards.keyboard("Math3").rows for key in row}
    assert math3["{■■"].text == "piecewise("  # with Line on (ClassPad check 2, K14)
    # An operator key on Main's empty line writes ans before it, minus and ÷ (shown /) too
    # (check 2, K16; the tutorials check, CT4)
    number = {key.label: key for row in keyboards.keyboard("Number").rows for key in row}
    assert keyboards.typed("", 0, 0, number["÷"], ans=True) == ("ans/", 4)
    assert keyboards.typed("", 0, 0, number["−"], ans=True) == ("ans−", 4)
    assert keyboards.typed("", 0, 0, number["(−)"], ans=True) == ("−", 1)
    assert keyboards.typed("", 0, 0, number["÷"]) == ("/", 1)  # a Graph Editor line: no ans
    assert keyboards.typed("2", 1, 1, number["−"], ans=True) == ("2−", 2)


# Entries typed with keys only: (keyboard, keys) pairs, where a key not on the keyboard is typed as
# itself (the physical keypad), and the result each gives.
KEYED = [
    ([("Math1", "√■"), "16)"], "4"),
    (["2", ("Math1", "■^■"), "10"], "1024"),
    ([("Math1", "e^■"), "0)"], "1"),
    ([("Math1", "ln"), ("Math2", "e^■"), "2))"], "2"),
    ([("Math1", "log■(■)"), "2,8)"], "3"),
    ([("Math1", "ⁿ√■"), "27,3)"], "3"),
    ([("Math1", "|■|"), "-3)"], "3"),
    (["3", ("Math1", "x²")], "9"),
    (["4", ("Math1", "x⁻¹")], "1/4"),
    ([("Math1", "log₁₀(■)"), "1000)"], "3"),
    ([("Math1", "solve("), "x^2=4,x)"], "{x=-2,x=2}"),
    (
        [("Math1", "{■"), "{x+y=3,x-y=1},{x,y})"],  # Line on: `solve(` (check 5 P22)
        "{x=2,y=1}",
    ),
    ([("Math1", "sin"), "30", ("Math1", "°"), ")"], "1/2"),
    ([("Math1", "cos"), ("Math1", "π"), ")"], "-1"),
    (["3", ("Math1", "⇒"), "a"], "3"),
    ([("Math2", "i"), "^2"], "-1"),
    ([("Math2", "d/d■"), "x^3,x)"], "3*x^2"),
    ([("Math2", "d²/d■²"), "x^3,x,2)"], "6*x"),
    ([("Math2", "∫"), "x^2,x)"], "x^3/3"),
    ([("Math2", "∫"), "x^2,x,0,1)"], "1/3"),
    ([("Math2", "|■|"), "-3)"], "3"),
    ([("Math2", "lim"), "1/x,x,", ("Math2", "∞"), ")"], "0"),
    ([("Math2", "Σ"), "k,k,1,4)"], "10"),
    ([("Math2", "Π"), "k,k,1,4)"], "24"),
    ([("Math3", "Define"), "f(x)=x^2"], "done"),
    ([("Math3", "f"), "(3)"], "9"),
    ([("Math3", "dSlv"), "y", ("Math3", "'"), "=y,x,y)"], "{y=const(1)*ⅇ^x}"),
    (["x^2", ("Math3", "|"), "x=3"], "9"),
    (["3", ("Math3", "<"), "4"], "TRUE"),
    ([("Trig", "sin⁻¹"), "1)"], "π/2"),
    ([("Trig", "tan⁻¹"), "1)"], "π/4"),
    ([("Trig", "cosh"), "0)"], "1"),
    ([("Trig", "sinh⁻¹"), "0)"], "0"),
    (
        [("Number", "2"), ("Number", "ᴇ"), ("Number", "3"), ("Number", "÷"), ("Number", "8")],
        "250",
    ),
    ([("Number", "(−)"), ("Number", "3"), ("Number", "×"), ("Number", "4")], "-12"),
]


def spelled(keys: Sequence[str | tuple[str, str]]) -> str:
    """The entry line after these keys, each typed at the caret the one before left."""
    text, caret = "", 0
    for part in keys:
        if isinstance(part, str):
            key = keyboards.Key(part, part)
        else:
            name, label = part
            board = keyboards.keyboard(name)
            key = next(k for row in board.rows for k in row if k.label == label)
        text, caret = keyboards.typed(text, caret, caret, key)
    return text


def test_entries_typed_with_the_keys_give_their_results() -> None:
    async def run() -> list[tuple[str, str]]:
        calc = calculator()
        return [
            (entry, (await calc.evaluate(entry)).text)
            for entry in map(spelled, [k for k, _ in KEYED])
        ]

    got = asyncio.run(run())
    assert [text for _, text in got] == [want for _, want in KEYED], got


def test_soft_keys_build_an_entry_and_exe_calculates_it() -> None:
    app = started()
    assert app.keyboard_name == "Math1"
    press(app, "√■")
    app.show_keyboard("Number")
    press(app, "1", "6", ")", "×", "2", "⌫", "3")
    assert app.entry.value == "√(16)×3"
    app.selection = (0, 0)  # the caret moved to the start
    app.show_keyboard("Number")
    press(app, "(−)")
    assert app.entry.value == "−√(16)×3"
    press(app, "EXE")
    page: Any = app.page
    page.run_tasks()
    assert app.area.pairs[-1].text == "-12"
    assert app.entry.value == ""
    assert len(app.keyboard_keys.controls) == 6
    app.toggle_keyboard()
    assert not app.keyboard_panel.visible


def test_caps_copy_and_paste() -> None:
    app = started()
    app.show_keyboard("Var")
    press(app, "CAPS", "A")
    assert app.entry.value == "A"
    assert app.capitals
    press(app, "Copy", "Paste")
    assert app.entry.value == "AA"


# ---- the Action and Interactive menus -----------------------------------------------------------


def leaves(items: Sequence[menus.Item]) -> list[menus.Item]:
    found: list[menus.Item] = []
    for item in items:
        found += leaves(item.items) if item.items else [item]
    return found


def test_the_action_menus_lists_are_the_emulators() -> None:
    """ClassPad check 2, G7 and H8: the submenus' items in the emulator's order and labels."""

    def labels(*path: str) -> list[str]:
        items = menus.ACTION
        for label in path:
            items = next(item for item in items if item.label == label).items
        return [item.label for item in items]

    assert labels("Command") == ["Define", "DispStat", "Clear_a_z", "DelVar", "Clear All Variables"]
    assert labels("List", "Statistics")[5:7] == ["Q₁", "Q₃"]
    assert "⊿list" in labels("List", "Calculation")
    assert labels("Financial", "Compound Interest") == [
        "cmpdN", "cmpdIR", "cmpdPV", "cmpdPmt", "cmpdFV",
    ]  # fmt: skip
    assert labels("Financial", "Cash Flow") == ["cashNPV", "cashIRR", "cashPBP", "cashNFV"]
    assert labels("Financial", "Bond Calculation") == [
        "bondPriceDate", "bondYieldDate", "bondPriceTerm", "bondYieldTerm",
    ]  # fmt: skip
    assert labels("Transformation")[0] == "approx"  # the tutorials check, CT3
    assert labels("Advanced")[0] == "solve"  # CT7


def test_action_clear_all_variables_asks_as_edits_does() -> None:
    app = started()
    command = next(item for item in menus.ACTION if item.label == "Command")
    app.insert_command(command.items[-1])
    page: Any = app.page
    assert page.dialogs[-1].title.value == "Clear All Variables"
    assert app.entry.value == ""


def test_the_menus_follow_the_book_and_grey_what_is_not_built() -> None:
    """The How Do I book's screens (cp-howto-notes.md 1): the top levels, Interactive's own
    Assistant ending with apply, and ∏ for the product."""
    shared = [
        "Transformation", "Advanced", "Calculation", "Complex", "List", "Matrix", "Vector",
        "Equation/Inequality", "Assistant", "Distribution/Inv. Dist", "Financial",
    ]  # fmt: skip
    assert [item.label for item in menus.ACTION] == [*shared, "Command"]
    assert [item.label for item in menus.INTERACTIVE] == [*shared, "Define"]
    assistant = next(item for item in menus.INTERACTIVE if item.label == "Assistant")
    assert [item.label for item in assistant.items] == ["arrange", "replace", "invert", "apply"]
    catalog = CLASSPAD.catalog
    commands = {item.command for item in leaves([*menus.ACTION, *menus.INTERACTIVE])}
    known = {
        name
        for name in commands
        if catalog.is_builtin(name) or catalog.lookup_command(name) is not None
    }
    # READY is kept in step with the catalogue by hand; DispStat is there only to be refused by
    # name in a program, so it stays greyed
    assert known - {"DispStat"} == menus.READY
    calculation = next(item for item in menus.ACTION if item.label == "Calculation")
    diff, apply = calculation.items[0], assistant.items[-1]
    assert (diff.label, diff.text, menus.enabled(diff)) == ("diff", "diff(", True)
    assert [item.label for item in calculation.items[:6]] == [
        "diff",
        "impDiff",
        "∫",
        "lim",
        "Σ",
        "∏",
    ]
    assert menus.enabled(apply)  # check 7, BK6
    assert all(menus.enabled(menus.Item(name, command=name)) for name in menus.WORDS)


@pytest.mark.parametrize(
    ("command", "values", "entry"),
    [
        ("diff", {"expression": "x^3-2x"}, "diff(x^3-2x,x)"),
        ("diff", {"expression": "x^3", "order": "2"}, "diff(x^3,x,2)"),
        ("diff", {"expression": "x^3-2x", "kind": "value", "value": "2"}, "diff(x^3-2x,x,1,2)"),
        ("∫", {"expression": "x^2"}, "∫(x^2,x)"),
        (
            "∫",
            {"expression": "x^2", "kind": "definite", "lower": "0", "upper": "3"},
            "∫(x^2,x,0,3)",
        ),
        ("fMax", {"expression": "-x^2"}, "fMax(-x^2,x,-∞,∞)"),  # as the device fills it
        ("fMax", {"expression": "cos(x)", "lower": "0", "upper": "4π"}, "fMax(cos(x),x,0,4π)"),
        ("Define", {"expression": "x^2-1"}, "Define f(x)=x^2-1"),
        ("solve", {"expression": "sin(2x)=1/2"}, "solve(sin(2x)=1/2,x)"),
        (
            "solve",
            {"expression": "5x^2*@e^(-x)=2", "kind": "numeric"},
            "solve(5x^2*@e^(-x)=2,x,0,-∞,∞)",
        ),
        ("expand", {"expression": "(x+1)^2"}, "expand((x+1)^2)"),
        ("expand", {"expression": "1/(x^2-1)", "kind": "partial"}, "expand(1/(x^2-1),x)"),
        ("lim", {"expression": "1/(x-2)", "point": "2", "direction": "-1"}, "lim(1/(x-2),x,2,-1)"),
        ("lim", {"expression": "1/x", "point": "∞"}, "lim(1/x,x,∞)"),
        ("invert", {"expression": "y=x^2"}, "invert(y=x^2,x,y)"),
        ("normCDf", {"lower": "-1", "upper": "1"}, "normCDf(-1,1,1,0)"),
        ("invNormCDf", {"area": "0.9", "tail": "C"}, 'invNormCDf("C",0.9,1,0)'),
        (
            "binomialCDf",
            {"lower": "0", "upper": "2", "n": "8", "p": "0.3"},
            "binomialCDf(0,2,8,0.3)",
        ),
        # Batch review 2026-12-03: the Poisson items ran with one argument before they had dialogs
        ("poissonPDf", {"x": "3", "rate": "2.26"}, "poissonPDf(3,2.26)"),
        ("poissonCDf", {"lower": "0", "upper": "3", "rate": "2.26"}, "poissonCDf(0,3,2.26)"),
        ("invPoissonCDf", {"area": "0.8074", "rate": "2.26"}, "invPoissonCDf(0.8074,2.26)"),
        # ClassPad emulator check 1, part C
        (
            "∫",
            {"expression": "x^3-2x", "kind": "numeric", "lower": "0", "upper": "2"},
            "∫(x^3-2x,x,0,2,1ᴇ-5)",
        ),
        (
            "fMax",
            {"expression": "x^2", "kind": "numeric", "lower": "-2", "upper": "1"},
            "fMax(x^2,x,-2,1,4)",
        ),
        ("fMin", {"expression": "x^2"}, "fMin(x^2,x,-∞,∞)"),
        ("taylor", {"expression": "sin(x)", "order": "5"}, "taylor(sin(x),x,5,0)"),
        ("impDiff", {"expression": "x^2+y^2=1"}, "impDiff(x^2+y^2=1,x,y)"),
        (
            "dSolve",
            {"expression": "y'=y", "variable": "x", "dependent": "y", "kind": "conditions",
             "first": "y(0)=2"},
            "dSolve(y'=y,x,y,y(0)=2)",
        ),
    ],
)  # fmt: skip
def test_each_dialog_builds_the_command(command: str, values: dict[str, str], entry: str) -> None:
    wizard = menus.dialog(command, values.get("expression", ""))
    assert wizard is not None
    filled = wizard.defaults() | values
    assert wizard.problems(filled) == []
    assert menus.built(wizard, filled) == entry


def test_a_dialog_will_not_close_without_what_it_needs() -> None:
    diff = menus.dialog("diff", "x^2")
    integral = menus.dialog("∫", "x^2")
    normal = menus.dialog("normCDf", "")
    assert diff is not None
    assert integral is not None
    assert normal is not None
    assert diff.problems(diff.defaults() | {"kind": "value"}) == [
        "Value: enter the value of the variable"
    ]
    assert integral.problems(integral.defaults() | {"kind": "definite"}) != []
    assert normal.problems(normal.defaults()) == ["Lower: enter a value", "Upper: enter a value"]
    # A command with no dialog runs on its expression at once, or asks for one when there is none.
    assert menus.dialog("factor", "x^2-1") is None
    asked = menus.dialog("factor", "")
    assert asked is not None
    assert [field.label for field in asked.fields] == ["Expression"]
    assert menus.built(asked, {"expression": "x^2-1"}) == "factor(x^2-1)"


def opened(command: str, expression: str) -> Wizard:
    """The dialog an Interactive item opens (one that has a dialog)."""
    wizard = menus.dialog(command, expression)
    assert wizard is not None
    return wizard


def menu_item(menu: ft.SubmenuButton, *path: str) -> Any:
    control: Any = menu
    for label in path:
        control = next(item for item in control.controls if getattr(item, "content", None) == label)
    return control


def test_a_deeper_menu_panel_is_raised_with_a_clear_edge() -> None:
    """FR-CPD-004 (Simon on a Pixel 6): Action ▸ Transformation ▸ factor opens a third panel
    drawn over the Action menu's first; every panel has an outline and a shadow, and each
    deeper one is raised, with an accent outline, so its items are not read as the ones under
    it. The other applications' menus, and Graph & Table's, are styled the same way."""
    app = started()
    theme = app.theme
    first = app.action_menu.menu_style
    transformation = menu_item(app.action_menu, "Transformation")
    factor = menu_item(app.action_menu, "Transformation", "factor")
    assert first == menu_panel_style(theme, 1)
    assert transformation.menu_style == menu_panel_style(theme, 2)
    assert factor.menu_style == menu_panel_style(theme, 3)
    assert first is not None
    assert first.bgcolor is None
    assert first.side == ft.BorderSide(1, theme.chip_edge)
    assert first.shadow_color == theme.shadow
    deeper = factor.menu_style
    assert deeper.bgcolor == theme.home_card
    assert deeper.side == ft.BorderSide(2, theme.panel_accent)
    assert deeper.elevation > transformation.menu_style.elevation > first.elevation
    for menu in (app.cassim_menu, app.doc_menu):  # CASSim's own menus too (DE-2)
        assert menu.menu_style == menu_panel_style(theme, 1)
    for menu in [*app.stat.menus, app.zoom_menu, *app.interactive_menu.controls]:
        if isinstance(menu, ft.SubmenuButton):
            assert menu.menu_style is not None
    # a new theme restyles them
    app.apply_theme(Appearance(theme_name="High contrast"))
    assert factor.menu_style == menu_panel_style(app.theme, 3)
    assert app.doc_menu.menu_style == menu_panel_style(app.theme, 1)
    assert factor.menu_style.side == ft.BorderSide(2, app.theme.panel_accent)


def test_exe_closes_the_brackets_left_open_in_the_history() -> None:
    """FR-CPD-001 (Simon on a Pixel 6): EXE closes the round brackets an entry leaves open
    (ClassPad emulator check 1, E4d), and the history shows the entry closed, so it is drawn
    as maths like any other. A balanced entry is kept as typed."""
    app = started()
    type_entry(app, "factor(22/35")
    type_entry(app, "sin(cos(0")
    type_entry(app, "factor(99)")
    type_entry(app, "(2+3")
    assert [(p.entry, p.error) for p in app.area.pairs] == [
        ("factor(22/35)", None),
        ("sin(cos(0))", None),
        ("factor(99)", None),
        ("(2+3)", None),
    ]
    assert app.area.pairs[0].text != ""
    assert result_row(app.area.pairs[0].entry, CLASSPAD.name) is not None


def test_action_inserts_a_command_at_the_caret() -> None:
    app = started()
    app.entry.value = "x^2-1"
    app.selection = (0, 0)
    item = menu_item(app.action_menu, "Transformation", "factor", "factor")
    assert not item.disabled
    item.on_click(None)
    page: Any = app.page
    page.run_tasks()
    assert (app.entry.value, app.selection) == ("factor(x^2-1", (7, 7))
    assert menu_item(app.action_menu, "Command", "DispStat").disabled  # not built yet


def test_placed_replaces_the_selection_or_goes_in_at_the_caret() -> None:
    assert menus.placed("2+x^2-1", 2, 7, "factor(x^2-1)") == "2+factor(x^2-1)"
    assert menus.placed("1-", 2, 2, "binomialCDf(0,6,10,0.4)") == "1-binomialCDf(0,6,10,0.4)"


def test_interactive_runs_a_command_on_the_selection_or_at_the_caret() -> None:
    """Book pp. 18, 100: the command replaces the selection, or goes in at the caret when
    nothing is selected, and the whole line runs."""
    app = started()
    page: Any = app.page
    app.entry.value = "2*(x^2-1)"
    app.selection = (3, 8)
    menu_item(app.interactive_menu, "Transformation", "factor", "factor").on_click(None)
    page.run_tasks()
    assert app.area.pairs[-1].entry == "2*(factor(x^2-1))"
    # Nothing selected: the dialog asks for everything, and the command goes in at the caret.
    app.entry.value = "1-"
    app.selection = (2, 2)
    app.interact("binomialCDf")
    for name, value in (("lower", "0"), ("upper", "6"), ("n", "10"), ("p", "0.4")):
        app.dialog_values[name].value = value
    app.finish_dialog(opened("binomialCDf", ""))
    page.run_tasks()
    assert app.area.pairs[-1].entry == "1-binomialCDf(0,6,10,0.4)"
    assert app.area.pairs[-1].text.startswith("0.05476188")  # book p. 100: 0.0547618816
    # The diff dialog, as in the video (dVj8PseahqA 1:35): Derivative at value gives 10.
    app.entry.value = "2+(x^3-2x)"
    app.selection = (3, 9)
    app.interact("diff")
    dialog = page.dialogs[-1]
    assert dialog.title.value == "diff"
    assert app.dialog_values["expression"].value == "x^3-2x"
    app.dialog_values["kind"].value = "value"
    app.finish_dialog(opened("diff", "x"))
    assert page.dialogs  # Value is empty: the dialog stays, saying so
    assert "Value" in str(app.dialog_problems.value)
    app.dialog_values["value"].value = "2"
    app.finish_dialog(opened("diff", "x"))
    page.run_tasks()
    assert not page.dialogs
    assert (app.area.pairs[-1].entry, app.area.pairs[-1].text) == ("2+(diff(x^3-2x,x,1,2))", "12")


def test_the_edit_and_settings_menus_are_the_emulators() -> None:
    """classpad-shots B2 and B3 (ClassPad emulator check 1)."""
    assert [choice.label for choice in menus.EDIT] == [
        "Undo/Redo", "Cut", "Copy", "Paste", "Select All", "Delete",
        "Clear All Variables", "Clear All",
    ]  # fmt: skip
    built = [choice.label for choice in menus.SETTINGS if choice.action]
    assert built == [
        "View Window", "Basic Format", "Graph Format", "Financial Format", "Default Setup",
        "Keyboard",
    ]  # fmt: skip
    assert [choice.label for choice in menus.SETTINGS][:3] == [
        "Variable Manager",
        "View Window",
        "Basic Format",
    ]
    numbers = [label for _, label in basic_format.NUMBER_FORMATS]
    assert numbers[:3] == ["Normal 1", "Normal 2", "Fix 0"]
    assert numbers[-1] == "Sci 9"
    assert len(numbers) == 22


def test_basic_format_sets_what_the_status_bar_shows() -> None:
    app = started()
    page: Any = app.page
    app.settings_action("basic_format")
    dialog = page.dialogs[-1]
    number, angle, complex_box, decimal_box = dialog.content.controls[:4]
    assert (number.value, angle.value, complex_box.value) == ("normal1", "rad", False)
    angle.value, decimal_box.value, number.value = "deg", True, "fix2"
    dialog.actions[-1].on_click(None)  # Set
    assert not page.dialogs
    words = [app.status_words[item].value for item in ("assistant", "format", "domain", "angle")]
    assert words == ["Alg", "Decimal", "Real", "Deg"]
    type_entry(app, "1/3")
    assert app.area.pairs[-1].text == "0.33"
    app.settings_action("default_setup")
    page.dialogs[-1].actions[-1].on_click(None)  # OK
    assert app.status_words["format"].value == "Standard"


def test_edit_works_on_the_entry_line_and_clears_with_a_question() -> None:
    app = started()
    page: Any = app.page
    type_entry(app, "Define f(x)=x^2")
    type_entry(app, "3=>a")
    app.entry.value = "a+12"
    app.selection = (2, 4)
    app.edit_action("cut")
    assert (app.entry.value, app.shell.clipboard) == ("a+", "12")
    app.edit_action("undo")
    assert app.entry.value == "a+12"
    app.edit_action("undo")  # Undo/Redo: the second press redoes
    assert app.entry.value == "a+"
    app.edit_action("select_all")
    assert app.selection == (0, 2)
    app.edit_action("delete")
    assert app.entry.value == ""
    app.edit_action("clear_variables")
    assert page.dialogs[-1].title.value == "Clear All Variables"
    page.dialogs[-1].actions[0].on_click(None)  # Cancel: nothing happens
    type_entry(app, "a")
    assert app.area.pairs[-1].text == "3"
    app.edit_action("clear_variables")
    page.dialogs[-1].actions[-1].on_click(None)  # OK
    page.run_tasks()
    type_entry(app, "a")
    assert app.area.pairs[-1].text == "a"  # forgotten; the history stays
    type_entry(app, "f(3)")
    assert app.area.pairs[-1].text == "9"  # Define's functions stay (emulator check 1, B2)
    assert len(app.area.pairs) == 5
    app.edit_action("clear_all")
    page.dialogs[-1].actions[-1].on_click(None)
    assert app.area.pairs == []


def test_an_edit_starts_from_the_result_above_without_running_it_again() -> None:
    """Review of batch 2026-12-01: `ans` was the entry above run again, so its stores repeated
    and a leading operator read `ans` from the end of the history."""

    async def run(lines: tuple[str, ...], index: int, entry: str) -> list[str]:
        area, calc = MainArea(), calculator()
        for line in lines:
            await area.submit(line, calc)
        await area.edit(index, entry, calc)
        return [pair.text for pair in area.pairs]

    assert asyncio.run(run(("2", "+3", "*10"), 2, "*2")) == ["2", "5", "10"]
    assert asyncio.run(run(("5=>a", "a+1=>a", "a*2"), 2, "a*3")) == ["5", "6", "18"]
    assert asyncio.run(run(("-2", "4"), 1, "*3")) == ["-2", "-6"]  # not ans-2


def test_a_setting_changed_during_a_calculation_reaches_the_next_entry() -> None:
    async def run() -> str:
        calc = calculator()
        running = asyncio.ensure_future(calc.evaluate("1+1"))
        await asyncio.sleep(0)
        calc.settings = basic_format.toggled(calc.settings, "angle")  # Deg, while it runs
        await running
        return (await calc.evaluate("sin(90)")).text

    assert asyncio.run(run()) == "1"


def test_results_are_read_in_the_classpads_syntax() -> None:
    app = started()
    type_entry(app, "[[1,3][2,4]]")
    assert app.area.pairs[-1].text == "[[1,3][2,4]]"
    row = result_row(app.area.pairs[-1].text, CLASSPAD.name)
    assert row is not None
    assert [(t.kind, len(t.slots)) for t in row if isinstance(t, Template)] == [("matrix", 4)]
    assert isinstance(app._result(app.area.pairs[-1]), ft.Container)  # drawn as maths
    assert result_row("x=2", "no such dialect") is None


# ---- documents: Open, Save and Save as, Import and Export, and the reload (FR-DOC-003,
# FR-DOC-010, FR-PROF-009)


def test_a_document_file_holds_the_basic_format_and_the_entries() -> None:
    settings = basic_format.toggled(basic_format.default_settings(), "angle")  # Deg
    text = document.dumps("Work", settings, ["2=>b", "b^3"])
    kept = document.loads(text)
    assert (kept.name, kept.entries) == ("Work", ("2=>b", "b^3"))
    assert basic_format.status_words(kept.settings)[3] == "Deg"
    assert json.loads(text)["device"] == "classpad"


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("{", "not valid JSON"),
        ('{"format":"other"}', "not a CASSim document"),
        ('{"format":"cassim-document","device":"nspire","schema":5}', "for Noether, not Cauchy"),
        ('{"format":"cassim-document","device":"classpad","schema":99,"main":{}}', "newer"),
        ('{"format":"cassim-document","device":"classpad","schema":1,"main":{"entries":[1]}}',
         "entries are damaged"),
    ],
)  # fmt: skip
def test_a_file_that_is_not_a_classpad_document_is_refused(text: str, says: str) -> None:
    with pytest.raises(DocumentFileError, match=says):
        document.loads(text)


def test_the_work_comes_back_after_a_reload_calculated_again() -> None:
    store: dict[str, str] = {}
    app = started(store)
    app.toggle("angle")
    for text in ("2=>b", "b^3"):
        type_entry(app, text)
    again = started(store)  # the same storage, as after a reload
    assert [(p.entry, p.text) for p in again.area.pairs] == [("2=>b", "2"), ("b^3", "8")]
    assert again.status_words["angle"].value == "Deg"
    type_entry(again, "b+1")  # the variables came back too
    assert again.area.pairs[-1].text == "3"


def test_save_as_then_open_brings_back_the_saved_history() -> None:
    app = started()
    page: Any = app.page
    type_entry(app, "5=>c")
    asyncio.run(app.saved.store_as("Lesson"))
    assert app.doc_label.value == "Lesson"
    type_entry(app, "c^2")
    assert app.doc_label.value == "Lesson*"
    app.new_file()  # asks first: there are changes not saved
    page.run_tasks()
    assert app.area.pairs == []
    assert app.doc_label.value == "Untitled"
    asyncio.run(app.saved.open_saved("Lesson"))
    assert [p.entry for p in app.area.pairs] == ["5=>c"]
    assert app.doc_label.value == "Lesson"
    type_entry(app, "c+1")
    assert app.area.pairs[-1].text == "6"


def test_new_forgets_the_variables() -> None:
    app = started()
    page: Any = app.page
    type_entry(app, "5=>c")
    app.new_file()
    page.run_tasks()
    type_entry(app, "c")
    assert app.area.pairs[-1].text == "c"


def test_export_and_import_use_cassim_files() -> None:
    """FR-DOC-010, decision 0049: Cauchy exports `<name>.c.cassim`; another app's file is
    refused by that app's name."""
    app = started()
    page: Any = app.page
    shell: Any = app.shell
    type_entry(app, "3=>d")
    page.run_tasks()
    asyncio.run(app.export_file())
    name, text = shell.exported[-1]
    assert name == "Untitled.c.cassim"
    other = started()
    other_shell: Any = other.shell
    other_shell.picked = text
    other.import_file()
    other_page: Any = other.page
    other_page.run_tasks()
    assert [p.text for p in other.area.pairs] == ["3"]
    assert other.doc_name == "Untitled"  # the name inside the file, not the file's ending
    assert other_shell.asked[-1] == ("cassim", "json")  # new `.c.cassim` and old `.cassim.json`
    other_shell.picked = '{"format":"cassim-document","device":"scientific","schema":1}'
    other.import_file()
    other_page.run_tasks()
    assert other_shell.notices[-1][0] == "Import file"
    assert "this document is for Scientific, not Cauchy" in other_shell.notices[-1][1]
    assert [p.text for p in other.area.pairs] == ["3"]  # nothing changed


def test_a_share_link_holds_the_document_and_opens_it_calculated_again() -> None:
    """FR-DOC-007: Doc ▸ Share link… puts the document in the link's fragment, and a page opened
    from the link has its entries, variables and settings; it is saved nowhere there yet."""
    app = started()
    shell: Any = app.shell
    app.toggle("angle")
    for text in ("2=>b", "b^3"):
        type_entry(app, text)
    app.share_link()
    url, what = shell.shared[-1]
    assert "#/doc=" in url
    assert "settings, entries and graphs" in what
    other_shell = FakeShell()
    other_shell.route = "/" + url.partition("#/")[2]
    other = ClassPadApp(other_shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(other.start())
    assert other.area.pairs == []  # nothing is replaced before the answer
    assert other_shell.notices[-1][0] == "Open shared document?"
    other_shell.page.run_tasks()  # Open
    assert [(p.entry, p.text) for p in other.area.pairs] == [("2=>b", "2"), ("b^3", "8")]
    assert other.status_words["angle"].value == "Deg"
    assert other.saved.dirty()
    type_entry(other, "b+1")
    assert other.area.pairs[-1].text == "3"


def test_a_share_link_replaces_the_work_kept_from_before_only_after_open() -> None:
    first = started()
    shell: Any = first.shell
    type_entry(first, "7=>k")
    first.share_link()
    url = shell.shared[-1][0]
    store: dict[str, str] = {}
    type_entry(started(store), "1+1")  # work kept in this browser
    other_shell = FakeShell(store)
    other_shell.route = "/" + url.partition("#/")[2]
    other = ClassPadApp(other_shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(other.start())
    assert [p.entry for p in other.area.pairs] == ["1+1"]  # Cancel would leave this
    assert json.loads(store["autosave"])["main"]["entries"] == ["1+1"]
    other_shell.page.run_tasks()  # Open
    assert [p.entry for p in other.area.pairs] == ["7=>k"]


def test_another_apps_link_is_not_the_classpads_to_open() -> None:
    """The page was opened by a Scientific link, and the ClassPad from Home: no notice."""
    shell = FakeShell()
    text = '{"format":"cassim-document","device":"scientific","schema":1}'
    shell.route = "/" + encode_text(text)
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    assert shell.notices == []
    assert app.area.pairs == []


def test_no_link_or_file_is_made_while_the_document_is_being_calculated() -> None:
    app = started()
    shell: Any = app.shell
    type_entry(app, "1+1")
    app.busy = True
    app.share_link()
    asyncio.run(app.export_file())
    assert shell.shared == []
    assert shell.exported == []


def test_a_damaged_or_foreign_link_says_so_and_opens_the_kept_work() -> None:
    store: dict[str, str] = {}
    type_entry(started(store), "1+1")
    shell = FakeShell(store)
    shell.route = "/doc=not-a-document"
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    assert shell.notices[-1][0] == "Share link"
    assert [p.entry for p in app.area.pairs] == ["1+1"]


def test_a_document_too_big_for_a_link_offers_a_file() -> None:
    app = started()
    shell: Any = app.shell
    for n in range(30):  # 30 different long entries do not compress into 2,000 characters
        entry = "+".join(f"{(n + 1) * (k + 7) * 7919 % 99991}*x^{k}" for k in range(1, 25))
        type_entry(app, entry)
    app.share_link()
    assert shell.shared == []
    assert shell.notices[-1] == (
        "Share link",
        "This document is too big for a link. Use Doc ▸ Export file… and share that.",
    )


# ---- views and the skin's keys (SDD-15 section 8, SDD-16 section 4.3)


def sized(width: int, height: int) -> ClassPadApp:
    """The app opened in a window of this size, with no view named: the size picks it."""
    shell = FakeShell()
    shell.page.width, shell.page.height, shell.page.url = width, height, "https://cassim.test/"
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start())
    app.toggle_line_input()  # these tests type in line form, as `started` does
    return app


def hard(label: str) -> keyboards.Key:
    keys = (*keyboards.ICON_PANEL, *keyboards.HARD_KEYS)
    found = [k for k in keys if k.label == label]
    found += [k for row in keyboards.KEYPAD.rows for k in row if k.label == label]
    return found[0]


def test_the_window_picks_the_view_until_one_is_chosen() -> None:
    # Tablet on a large window: Computer view only when chosen (Simon, 2026-12-05)
    assert sized(1200, 800).view == "tablet"
    phone = sized(360, 740)
    assert phone.view == "handheld"
    phone.page.width, phone.page.height = 740, 360  # turned on its side
    phone._resized()
    assert phone.view == "tablet"
    app = sized(1200, 800)
    app.cassim_action("view:handheld")
    app.page.width = 1300
    app._resized()
    assert app.view == "handheld"  # chosen, so a resize leaves it


def test_the_skin_is_scaled_to_fit_the_window() -> None:
    """SDD-16 4.3: the device is drawn at its own proportions, scaled to fit."""
    tall = skin.plan("handheld", 1200, 1000)
    assert not tall.side_by_side
    assert tall.px(skin.HANDHELD_H) <= 1000 - skin.BAR_H
    wide = skin.plan("tablet", 1400, 800)
    assert wide.side_by_side
    assert wide.px(skin.TABLET_W) <= 1400
    assert wide.px(skin.TABLET_H) <= 800 - skin.BAR_H
    phone = skin.plan("handheld", 390, 700)
    assert phone.px(skin.HANDHELD_W) <= 390
    assert phone.scale > tall.scale * 0.8
    for row, keys in enumerate(keyboards.KEYPAD.rows):  # each keypad row is the keys' width
        widths = skin.keypad_widths(row, len(keys))
        gap = skin.keypad_gap(row, len(keys))
        assert gap > 0
        assert sum(widths) + gap * (len(keys) - 1) == pytest.approx(skin.KEYS_W)


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (411, 915),
        (411, 870),
        (411, 760),
        (412, 915),
        (390, 844),
        (390, 780),
        (375, 667),
        (360, 800),
    ],
)
def test_a_phone_fits_the_whole_device_without_scrolling(width: int, height: int) -> None:
    """Full screen, the installed app and a browser tab, on 20:9, 19.5:9 and 16:9 phones
    (Pixel 6 run, 2026-12-02): the device is as wide as the phone, the screen gives up height
    first, and the whole device fits, so the keypad never scrolls off the bottom."""
    plan = skin.plan("handheld", width, height)
    assert plan.menus_on_device
    drawn_h = plan.px(skin.HANDHELD_H - skin.SCREEN_H + plan.screen_h)
    assert drawn_h <= height - 2 * skin.PHONE_MARGIN  # not even a fraction over
    assert plan.px(skin.HANDHELD_W) <= width - 2 * skin.PHONE_MARGIN
    assert skin.LEAST_SCREEN <= plan.screen_h <= skin.SCREEN_H


def test_the_skin_is_a_little_tighter_than_the_device() -> None:
    """The real ClassPad II is about 2.31 tall to 1 wide; ours is a little tighter on a
    phone, where the screen gives up height, and fills a 20:9 phone in full screen."""
    assert skin.HANDHELD_H / skin.HANDHELD_W < 2.4
    full = skin.plan("handheld", 411, 915)  # a Pixel 6 in full screen
    assert full.screen_h > 0.9 * skin.SCREEN_H
    shown = skin.HANDHELD_H - skin.SCREEN_H + full.screen_h
    assert shown / skin.HANDHELD_W < 2.3


def test_on_a_phone_the_cassim_menus_are_on_the_body_and_there_is_no_bar() -> None:
    """SDD-15 section 8: a phone shows no bar above the device; CASSim and Doc sit in the
    strip at the top of the body, and so on a tablet (a finger as the pointer). With a mouse,
    and in Computer view, the bar stays."""
    app = started()
    page: Any = app.page
    page.width, page.height = 411, 915
    app.set_view(sizes.HANDHELD, chosen=True)
    column: Any = app.root.content
    assert app.plan.menus_on_device
    assert len(column.controls) == 1  # the device alone
    page.width, page.height = 1200, 800
    app.set_view(sizes.HANDHELD, chosen=True)
    column = app.root.content
    assert not app.plan.menus_on_device
    assert len(column.controls) == 2  # the bar, then the device
    assert app.cassim_menu.style is None  # an ordinary menu in the bar
    shell: Any = app.shell
    shell.offers = BrowserOffers(touch=True)  # a tablet: compact too
    app.set_view(sizes.TABLET, chosen=True)
    column = app.root.content
    assert app.plan.menus_on_device
    assert len(column.controls) == 1
    app.set_view(sizes.COMPUTER, chosen=True)  # Computer view keeps its bar
    assert app.cassim_menu.style is None


def test_handheld_draws_the_entry_line_in_the_history() -> None:
    """In Handheld and Tablet the entry line is the history's last line, and a tapped entry is
    changed in place, as on the device."""
    app = sized(1200, 900)
    app.cassim_action("view:handheld")
    assert app.device
    type_entry(app, "7*6")
    assert app.history.controls[-1] is app.entry
    app.start_editing(0)
    pair: Any = app.history.controls[0]
    assert pair.controls[0].controls[0] is app.entry
    app.cassim_action("view:computer")
    assert app.entry not in app.history.controls


def test_the_menu_key_shows_the_applications_on_the_screen() -> None:
    app = sized(1200, 900)
    app.cassim_action("view:tablet")
    app.press(hard("Menu"))
    assert app.app_name == "menu"
    assert not app.keyboard_panel.visible  # the menu has no keyboard
    rows: list[Any] = app.app_menu_part.controls
    labels = [box.content.controls[1].value for row in rows[1:] for box in row.controls]
    assert labels[:4] == ["eActivity", "Statistics", "Spreadsheet", "Graph & Table"]
    graph: Any = rows[2].controls[1]
    graph.on_click(None)
    assert app.app_name == "graph"
    assert app.keyboard_panel.visible
    menu_bar: Any = app.device_menu_row.content.controls[0]
    # Graph & Table opens with the Graph Editor active: its menus (check 2, I-end-editor-empty)
    assert menu_bar.controls == [app.settings_menu, *app.window_menus["editor"]]
    assert [app.device_menus[m] for m in menu_bar.controls[1:]] == ["File", "Edit", "Type", "◆"]
    app.press(hard("Menu"))
    app.cassim_action("view:computer")  # the menu is on the device's screen only
    assert app.app_name == "main"
    assert not isinstance(app.open_app_menu(), type(None))


def test_the_keys_type_into_the_graph_editors_line() -> None:
    """In Graph & Table the keypad types into the selected line, EXE stores it and moves down,
    and ▲ goes back, as on the device."""
    app = started()
    app.entry.value = "abc"
    app.selection = (0, 0)  # the caret in Main's line does not carry over
    app.show_app("graph")
    page: Any = app.page
    for label in ("x", "^", "2"):
        app.press(hard(label))
    assert app.graph_rows["y1"][1].value == "x^2"
    assert app.entry.value == "abc"  # Main's entry line is left alone
    app.press(hard("EXE"))
    page.run_tasks()
    assert app.graph.named("y1").expression == "x^2"
    assert app.graph_line == "y2"
    app.press(hard("▲"))
    assert app.graph_line == "y1"
    app.show_app("main")
    app.press(hard("7"))
    assert app.entry.value == "abc7"


def test_the_graph_editors_black_labels_show_on_the_dark_panel() -> None:
    """y5 and y10 are drawn in the screen's black: on the device's light screen they stay
    black, and in Computer view, on CASSim's panel, they take the panel's text colour."""
    app = sized(1200, 800)
    app.cassim_action("view:computer")
    app.show_app("graph")
    theme = app.theme
    assert app.view == "computer"
    for name in ("y5", "y10"):
        assert app.graph_labels[name].color == theme.panel_text
    assert app.graph_labels["y1"].color == theme.graph_blue
    app.cassim_action("view:handheld")
    app.show_app("graph")
    for name in ("y5", "y10"):
        assert app.graph_labels[name].color == theme.screen_text


def test_the_zoom_menu_and_view_window() -> None:
    app = started()
    before = app.graph.window
    app.zoom_action("zoom_in")
    assert app.graph.window.x_max - app.graph.window.x_min == pytest.approx(
        (before.x_max - before.x_min) / 2
    )
    app.zoom_action("initialize")
    assert app.graph.window == DEFAULT_WINDOW
    assert all(c.action for c in menus.ZOOM)  # every Zoom item is built
    app.settings_action("view_window")
    page: Any = app.page
    assert page.dialogs


def test_computer_view_shows_the_keypad_as_a_panel() -> None:
    app = started()
    row: Any = app.root.content
    assert len(row.controls) == 1
    app.cassim_action("panel:keypad")
    shown: Any = app.root.content
    assert len(shown.controls) == 2
    assert app.keypad_shown


def test_the_keypad_types_and_exe_calculates() -> None:
    app = started()
    page: Any = app.page
    for label in ("7", "×", "6"):
        app.press(hard(label))
    assert app.entry.value == "7×6"
    app.press(hard("EXE"))
    page.run_tasks()
    assert app.area.pairs[-1].text == "42"


def test_shift_gives_a_keys_second_function_once() -> None:
    app = started()
    app.press(hard("Shift"))
    assert app.shift
    app.press(hard("1"))
    assert app.entry.value == "sin("
    assert not app.shift
    app.press(hard("1"))
    assert app.entry.value == "sin(1"
    app.press(hard("Shift"))
    app.press(hard("4"))  # no second function here: nothing happens
    assert app.entry.value == "sin(1"


def test_clear_and_the_cursor_keys() -> None:
    app = started()
    for text in ("2=>b", "b^2"):
        type_entry(app, text)
    app.press(hard("▲"))  # the last result, then its entry, then the result above
    assert (app.chosen, app.editing, app.entry.value) == ((1, "result"), None, "")
    app.press(hard("▲"))
    assert app.chosen == (1, "entry")
    app.press(hard("▲"))
    assert app.chosen == (0, "result")
    for _ in range(3):
        app.press(hard("▼"))
    assert (app.chosen, app.editing) == (None, None)
    app.entry.value = "abc"
    app.selection = (3, 3)
    app.press(hard("◀"))
    assert app.selection == (2, 2)
    app.press(hard("Clear"))
    assert app.entry.value == ""
    assert not hard("Resize").enabled
    page: Any = app.page
    page.run_tasks()  # the caret keys focus the entry line


# ---- Graph & Table (SDD-16 section 5)


def define(app: ClassPadApp, name: str, expression: str) -> None:
    """Store a Graph Editor line and draw the graphs, as EXE and then the draw button do."""
    app.define_graph(name, expression, then_draw=True)
    page: Any = app.page
    page.run_tasks()


def test_a_graph_editor_entry_is_drawn_and_usable_in_main() -> None:
    app = started()
    app.show_app("graph")
    define(app, "y1", "x*(x-3)*(x-5)")
    assert app.graph.named("y1").compiled is not None
    scene = app.graph.scene(300, 200)
    curves = scene.layer("curves")
    assert curves is not None
    assert curves.shapes
    app.show_app("main")
    type_entry(app, "y1(2.5)")
    assert app.area.pairs[-1].text == "25/8"
    type_entry(app, "solve(y1(x)=0,x)")
    assert app.area.pairs[-1].text == "{x=0,x=3,x=5}"


def test_an_unticked_or_wrong_entry_is_not_drawn() -> None:
    app = started()
    define(app, "y1", "x^2")
    define(app, "y2", "x+")
    assert app.graph.named("y2").error
    assert [f.name for _, f in app.graph.drawn()] == ["y1"]
    app.tick_graph("y1", False)
    assert app.graph.drawn() == []


def test_the_graphs_and_window_are_saved_with_the_document() -> None:
    store: dict[str, str] = {}
    app = started(store)
    define(app, "y1", "x^2-1")
    app.zoom_action("zoom_out")
    type_entry(app, "y1(3)")
    again = started(store)
    assert again.graph.named("y1").expression == "x^2-1"
    assert again.graph.named("y1").compiled is not None
    assert again.graph.window.x_max == pytest.approx(15.4)
    assert again.area.pairs[-1].text == "8"  # Main's entry found y1 when it was replayed


def test_view_window_sets_the_ranges_and_refuses_a_bad_one() -> None:
    app = started()
    dialog: Any = app.open_view_window()
    content: Any = dialog.content
    rows = content.controls
    xmin, xmax, _, _ = rows[0].controls
    xmin.value, xmax.value = "-2", "-5"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert app.graph.window.x_min == pytest.approx(-7.7)  # refused: min above max
    xmax.value = "2"
    ok.on_click(None)
    assert (app.graph.window.x_min, app.graph.window.x_max) == (-2.0, 2.0)


def test_the_menu_key_switches_between_main_and_graph_and_table() -> None:
    app = started()
    dialog: Any = app.open_app_menu()
    content: Any = dialog.content
    content.controls[1].on_click(None)
    assert app.app_name == "graph"
    assert app.body.content is app.graph_part
    app.press(hard("Main"))
    assert app.app_name == "main"


def test_graph_table_axes_mark_each_unit() -> None:
    """SDD-16 section 5: the default View Window's axes, with a mark at every whole unit."""
    layer = axes(Viewport(DEFAULT_WINDOW, 154, 92))
    marks = [s for s in layer.shapes if isinstance(s, Segments)]
    assert len(marks[0].points) == 2 * 14  # x from -7 to 7 without 0
    assert len(marks[1].points) == 2 * 8  # y from -4 to 4 without 0
    table = GraphTable()
    assert [f.name for f in table.functions][:3] == ["y1", "y2", "y3"]
    assert table.drawn() == []


def test_on_a_touch_screen_handheld_and_tablet_do_not_open_the_phones_keyboard() -> None:
    """On a Pixel 6 a key gave the entry line the focus and Android's keyboard covered half the
    device (2026-12-02). With a finger as the pointer, Handheld and Tablet fields ask for no
    on-screen keyboard but stay editable: the caret shows, the device's keys type, and so
    does a tablet's physical keyboard (review, 2026-12-03). Computer view, and a mouse, type
    as before."""
    app = started()
    shell: Any = app.shell
    app.set_view(sizes.HANDHELD, chosen=True)
    assert app.entry.keyboard_type == ft.KeyboardType.TEXT
    shell.offers = BrowserOffers(touch=True)
    shell.changed()  # the page reports a finger after the first layout
    assert app.entry.keyboard_type == ft.KeyboardType.NONE
    app.press(hard("2"))
    assert app.entry.value == "2"
    app.show_app("graph")
    assert app.graph_rows["y1"][1].keyboard_type == ft.KeyboardType.NONE
    # The Stat Editor's, Sequence's and Spreadsheet's edit lines too: on the Pixel the
    # Spreadsheet's took the focus after EXE and its keyboard typed letters (2026-12-15)
    fields = {
        STAT_APP: lambda: [app.stat.line],
        SEQ_APP: lambda: list(app.seq.boxes.values()),
        SHEET_APP: lambda: [app.sheet.line],
    }
    for name, found in fields.items():
        app.show_app(name)
        assert {field.keyboard_type for field in found()} == {ft.KeyboardType.NONE}, name
    app.show_app("main")
    app.set_view(sizes.COMPUTER, chosen=True)
    assert app.entry.keyboard_type == ft.KeyboardType.TEXT
    assert app.graph_rows["y1"][1].keyboard_type == ft.KeyboardType.TEXT
    shell.offers = BrowserOffers()
    app.set_view(sizes.HANDHELD, chosen=True)
    assert app.entry.keyboard_type == ft.KeyboardType.TEXT


def test_on_a_short_phone_the_graph_fits_the_shorter_screen() -> None:
    """Review, 2026-12-03: the graph was sized from the full screen, so on a phone in a browser
    tab (the screen shorter) its lower part was cut off."""
    app = started()
    page: Any = app.page
    page.width, page.height = 411, 760
    app.set_view(sizes.HANDHELD, chosen=True)
    app.show_app("graph")
    assert app.plan.screen_h < skin.SCREEN_H
    used = skin.MENU_H + skin.TOOL_H + skin.STATUS_H
    if app.keyboard_panel.visible:
        used += skin.KEYBOARD_H
    assert app._graph_height() <= app.plan.px(app.plan.screen_h - used) / 2 + 0.01


# ---- Analysis: Trace and G-Solve (SDD-16 section 5) ---------------------------------------------


def readout(app: ClassPadApp) -> str:
    """The line along the graph's foot while Trace or G-Solve is on."""
    scene = app._with_analysis(app.graph.scene(300, 200))
    layer = scene.layer("analysis")
    assert layer is not None
    return [shape.text for shape in layer.shapes if isinstance(shape, Label)][-1]


def title(app: ClassPadApp) -> str:
    """The command's name at the right above the readout while it runs ("Root"), or the graph
    at the top left for Trace (which has no name there)."""
    scene = app._with_analysis(app.graph.scene(300, 200))
    layer = scene.layer("analysis")
    assert layer is not None
    labels = [shape for shape in layer.shapes if isinstance(shape, Label)]
    right = [shape.text for shape in labels if shape.align == Align.RIGHT and shape.text]
    return right[0] if right else labels[0].text


def test_the_analysis_menu_has_trace_and_g_solves_items() -> None:
    app = started()
    items: Any = app.analysis_menu.controls
    assert [item.content for item in items] == ["Trace", "Sketch", "G-Solve", "Modify"]
    assert [bool(item.disabled) for item in items] == [False] * 4
    solve: Any = items[2]
    labels = [item.content for item in solve.controls]
    assert labels == [  # the emulator's order (check 2, row I1)
        "x-Cal/y-Cal", "Root", "Min", "Max", "fMin", "fMax", "y-Intercept", "Intersection",
        "Integral", "Inflection", "Distance", "π∫f(x)²dx",
    ]  # fmt: skip
    cal: Any = solve.controls[0]
    assert [item.content for item in cal.controls] == ["x-Cal", "y-Cal"]
    integral: Any = solve.controls[labels.index("Integral")]
    assert [item.content for item in integral.controls] == ["∫dx", "∫dx Root", "∫dx Intersection"]
    assert [bool(item.disabled) for item in integral.controls] == [False, False, True]
    assert not solve.controls[labels.index("Distance")].disabled


def test_g_solve_root_shows_each_root_in_turn_and_esc_stops() -> None:
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("root")
    assert app.app_name == "graph"
    assert readout(app) == "xc=-1.732051   yc=0"  # check 2, row I2
    assert title(app) == "Root"
    app.press(hard("▶"))
    assert readout(app) == "xc=0   yc=0"
    app.press(hard("▶"))
    app.press(hard("▶"))  # past the last: stays on it
    assert readout(app) == "xc=1.7320508   yc=0"
    app.press(hard("◀"))
    assert readout(app) == "xc=0   yc=0"
    app.press(hard("Esc"))
    assert app.analysis is None
    app.start_gsolve("max")
    assert readout(app) == "xc=-1   yc=2"


def test_trace_moves_a_pixel_at_a_time_and_changes_graph() -> None:
    app = started()
    define(app, "y1", "x^2")
    define(app, "y2", "x+1")
    app.start_trace()
    assert readout(app) == "xc=0   yc=0"
    app.press(hard("▶"))
    assert app.analysis is not None
    assert app.analysis.given[0] > 0
    app.press(hard("▼"))
    assert app.analysis.name == "y2"
    assert readout(app).endswith(f"yc={1 + app.analysis.given[0]:.10g}")
    app.press(hard("Clear"))
    assert app.analysis is None


def test_intersection_needs_two_graphs() -> None:
    app = started()
    shell: Any = app.shell
    define(app, "y1", "x^2")
    app.start_gsolve("intersection")
    assert app.analysis is None
    assert shell.notices[-1][0] == "Intersection"
    define(app, "y2", "x+2")
    app.start_gsolve("intersection")
    assert readout(app) == "xc=-1   yc=1"
    app.press(hard("▶"))
    assert readout(app) == "xc=2   yc=4"


def test_the_integral_asks_for_its_bounds() -> None:
    app = started()
    define(app, "y1", "x^2")
    dialog: Any = app.ask_gsolve("integral", "y1", "range")
    content: Any = dialog.content
    lower, upper = content.controls[0].controls
    lower.value, upper.value = "0", "3"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert readout(app) == "Lower=0   Upper=3\n∫dx=9"
    scene = app._with_analysis(app.graph.scene(300, 200))
    layer = scene.layer("analysis")
    assert layer is not None
    assert any(isinstance(shape, Fill) for shape in layer.shapes)  # the area is shaded


def test_no_graph_no_answer_and_a_changed_graph_stop_analysis() -> None:
    app = started()
    shell: Any = app.shell
    app.start_trace()
    assert app.analysis is None
    assert shell.notices[-1][0] == "Trace"
    define(app, "y1", "x^2+1")
    app.start_gsolve("root")
    assert app.analysis is None
    page: Any = app.page
    (dialog,) = page.dialogs  # check 2, row I4: ERROR! / Not Found
    assert (dialog.title.value, dialog.content.value) == ("ERROR!", "Not Found")
    page.pop_dialog()
    define(app, "y1", "x^2-1")
    app.start_gsolve("root")
    define(app, "y1", "x^2-4")
    assert app.analysis is not None  # the answer stays till the graph is drawn again (I11)
    assert not app.analysis.active  # but the editor has the keys
    app.start_gsolve("root")
    app.zoom_action("zoom_in")
    assert app.analysis is None  # the window changed


def key_event(key: str) -> Any:
    return SimpleNamespace(key=key)


def test_a_computers_arrow_keys_and_esc_work_during_g_solve() -> None:
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_gsolve("root")
    app.on_key(key_event("Arrow Right"))
    assert readout(app) == "xc=0   yc=0"
    app.on_key(key_event("Escape"))
    assert app.analysis is None
    app.on_key(key_event("Arrow Right"))  # nothing on
    assert app.analysis is None
    # The graph is the active window: Computer view's bar has its menus, as the device's
    toolbar: Any = app.graph_toolbar.controls
    assert "Trace" in [getattr(item, "content", None) for item in toolbar]
    bar: Any = app.computer_bar.controls
    assert bar[2:] == [app.settings_menu, *app.window_menus["graph"]]
    assert app.zoom_menu in bar
    assert app.analysis_menu in bar


# ---- moving the graph, and drawing it in layers (decision 0031) ---------------------------------


def point(x: float, y: float) -> Any:
    return SimpleNamespace(x=x, y=y)


def event(**fields: object) -> Any:
    return SimpleNamespace(**fields)


def test_a_cursor_key_redraws_the_trace_layer_alone() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.start_trace()
    canvases = dict(app.graph_layers)
    viewer = app.graph_gestures.content
    curves = canvases["curves"].shapes
    app.press(hard("▶"))
    assert app.graph_layers == canvases  # the same canvases: no new controls
    assert app.graph_gestures.content is viewer
    assert app.graph_layers["curves"].shapes is curves  # the curves were not sent again
    assert app.graph_layers["analysis"].shapes  # the cross and readout


def test_a_drag_and_a_pinch_move_the_window_once_the_fingers_lift() -> None:
    """Pan and pinch on the graph (FR-GRAPH-002), drawn once when the fingers lift."""
    app = started()
    app.show_app("graph")
    define(app, "y1", "x^2")
    before = app.graph.window
    width = float(app.graph_stack.width or 0)
    viewer = app.graph_gestures.content
    app._graph_live_start(event(pointer_count=1, local_focal_point=point(100, 50)))
    app._graph_live_update(event(local_focal_point=point(150, 50), scale=1.0))
    assert app.graph.window == before  # nothing moves till the fingers lift
    app._graph_live_end(event())
    shift = 50 * (before.x_max - before.x_min) / width
    assert app.graph.window.x_min == pytest.approx(before.x_min - shift)
    assert app.graph_gestures.content is not viewer  # a fresh viewer, with no transform
    app._graph_live_start(event(pointer_count=2, local_focal_point=point(100, 50)))
    app._graph_live_update(event(local_focal_point=point(100, 50), scale=2.0))
    span = app.graph.window.x_max - app.graph.window.x_min
    app._graph_live_end(event())
    assert app.graph.window.x_max - app.graph.window.x_min == pytest.approx(span / 2)


def test_a_tap_is_not_a_move_and_does_nothing_in_trace() -> None:
    """Check 2, row I10: in Trace a tap and a drag do nothing."""
    app = started()
    define(app, "y1", "x^2")
    app.start_trace()
    before = app.graph.window
    app._graph_live_start(event(pointer_count=1, local_focal_point=point(10, 10)))
    app._graph_live_end(event())
    assert app.graph.window == before
    width = float(app.graph_stack.width or 0)
    app._graph_tap(event(local_position=point(width / 4, 10)))
    assert app.analysis is not None
    assert app.analysis.given[0] == 0


def test_the_wheel_zooms_but_not_during_trace_or_g_solve() -> None:
    """The device does not pan during Trace, Sketch or G-Solve (the user's guide): the wheel
    and a drag leave the window, and a move made before ends nothing."""
    app = started()
    define(app, "y1", "x^3-3x")
    app.show_app("graph")
    span = app.graph.window.x_max - app.graph.window.x_min
    app._graph_wheel(event(scroll_delta=point(0, 600), local_position=point(50, 50)))
    assert app.graph.window.x_max - app.graph.window.x_min == pytest.approx(span * math.e)
    app.start_trace()
    assert title(app) == "y1=x^3-3·x"  # the graph at the top left
    before = app.graph.window
    app._graph_wheel(event(scroll_delta=point(0, 600), local_position=point(50, 50)))
    app._graph_live_start(event(pointer_count=1, local_focal_point=point(10, 10)))
    app._graph_live_update(event(local_focal_point=point(90, 10), scale=1.0))
    app._graph_live_end(event())
    assert app.graph.window == before
    assert app.analysis is not None
    app.start_gsolve("root")
    assert title(app) == "Root"
    app.move_graph(dx=10)  # by a button, say: the answers were the old window's
    assert app.analysis is None
    app._graph_wheel(event(scroll_delta=point(0, 0), local_position=point(0, 0)))


def test_hiding_the_keyboard_gives_the_graph_its_room() -> None:
    """The Keyboard key on the graph screen: the graph takes half of the room it leaves (on
    the phone it kept its small size till the next full redraw, 2026-12-03)."""
    app = started()
    app.set_view(sizes.HANDHELD, chosen=True)
    app.show_app("graph")
    define(app, "y1", "x^2")
    shown = app.keyboard_panel.visible
    before = app.graph_canvas.height
    app.toggle_keyboard()
    after = app.graph_canvas.height
    assert after is not None
    assert before is not None
    assert (after > before) if shown else (after < before)
    assert app.graph_stack.height == after


# ---- the review's cases (2026-12-03) ----------------------------------------------------------


def test_opening_a_document_or_unticking_a_graph_ends_the_analysis() -> None:
    store: dict[str, str] = {}
    app = started(store)
    define(app, "y1", "x^2-4")
    define(app, "y2", "x")
    app.start_gsolve("intersection")
    assert app.analysis is not None
    app.tick_graph("y2", False)
    assert app.analysis is None
    app.start_gsolve("root")
    assert app.analysis is not None
    other = document.dumps(
        "Other", basic_format.default_settings(), [], [document.Graph("y1", "x")]
    )
    page: Any = app.page
    page.run_task(app._open, document.loads(other))
    page.run_tasks()
    assert app.analysis is None


def test_the_editor_takes_the_keys_back_and_clear_breaks_first() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.start_trace()
    app._graph_focus("y2")  # a tap on a Graph Editor line
    assert app.analysis is None
    app.start_trace()
    traced = app.analysis
    assert traced is not None
    x = traced.given[0]
    # A menu closing gives the focus back to the line that had it: Trace keeps the keys, and
    # ◀ ▶ move along the graph (Simon, 2026-12-05)
    app._graph_focused("y2")
    assert not app.editor_focused
    app.on_key(key_event("Arrow Right"))
    assert app.analysis is not None
    assert app.analysis.given[0] > x
    app._graph_submit("y2", "")  # Enter in the field is Trace's, not the line's
    assert app.analysis.active
    app._graph_left("y2", "")
    assert not app.editor_focused
    app.busy = True  # Clear during a calculation is Break, not the end of Trace
    assert not app._analysis_key(keyboards.CLEAR)
    assert app.analysis is not None


def test_the_integrals_shading_is_its_curves_colour() -> None:
    app = started()
    define(app, "y2", "x^2")  # y1 is empty: y2 is drawn red (curve2)
    app.solve_graph("integral", "y2", given=(0.0, 1.0))
    scene = app._with_analysis(app.graph.scene(300, 200))
    layer = scene.layer("analysis")
    assert layer is not None
    (area,) = [
        shape for shape in layer.shapes if isinstance(shape, Fill) and shape.colour != "screen"
    ]
    assert area.colour == "curve2"


# ---- the number table (FR-GRAPH-005) -------------------------------------------------------------


def test_the_table_shows_x_and_each_drawn_graph() -> None:
    app = started()
    define(app, "y1", "x^2")
    define(app, "y2", "2x")
    app.toggle_table()
    assert app.app_name == "graph"
    assert app.lower == "table"
    assert app.graph_canvas.content is app.table_gestures
    assert len(app.table_layers) == 3  # grid, cells, cursor
    texts = app.table_layers["cells"].shapes
    assert len(texts) == 3  # x, y1, y2
    app.toggle_table()
    assert app.graph_canvas.content is app.graph_gestures


def test_the_cursor_keys_move_the_tables_cursor_and_send_little() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.toggle_table()
    grid = app.table_layers["grid"].shapes
    assert (app.table_cursor.row, app.table_cursor.column) == (0, 0)  # the first x (CT20)
    app.press(hard("▼"))
    app.press(hard("▼"))
    assert (app.table_cursor.row, app.table_cursor.column) == (2, 0)  # ▼ walks the x column
    assert app.table_layers["grid"].shapes is grid  # the heads and lines were not sent again
    app.press(hard("▶"))
    assert app.table_cursor.column == 1
    app._graph_focus("y1")  # a tap on the Graph Editor takes the keys back
    app.press(hard("▼"))
    assert app.table_cursor.row == 2


def test_a_tap_selects_a_cell_and_the_wheel_scrolls() -> None:
    app = started()
    define(app, "y1", "x^3")
    dialog: Any = app.open_table_input()
    content: Any = dialog.content
    start, end, step = content.controls[0].controls
    start.value, end.value, step.value = "0", "40", "1"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert app.table_input == TableInput(0, 40, 1)
    assert app.lower == "graph"  # OK does not show the table (CT20): the Table button does
    app.show_table()
    row_h = number_table.ROW_H
    app._table_tap(event(local_position=point(5, row_h * 3 + 2)))  # x column, third row
    assert (app.table_cursor.row, app.table_cursor.column) == (2, 0)
    app._table_wheel(event(scroll_delta=point(0, 100)))  # the rows scroll, not the selection
    assert (app.table_cursor.row, app.table_cursor.top) == (2, 1)
    # A drag selects the cell where it ends (check 2, row I20)
    app._table_dragged(event(local_position=point(5, row_h * 5 + 2)))
    app._table_drag_end(event())
    assert app.table_cursor.row == 5


def test_table_input_refuses_a_bad_range_and_is_saved_with_the_document() -> None:
    store: dict[str, str] = {}
    app = started(store)
    define(app, "y1", "x")
    dialog: Any = app.open_table_input()
    content: Any = dialog.content
    start, end, step = content.controls[0].controls
    start.value, end.value, step.value = "1", "2", "0"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    problem: Any = content.controls[1]
    assert "step" in problem.value.lower()
    step.value = "0.5"
    ok.on_click(None)
    again = started(store)
    assert again.table_input == TableInput(1, 2, 0.5)


def test_trace_shows_the_graph_again() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.toggle_table()
    app.start_trace()
    assert app.lower == "graph"
    assert app.analysis is not None


def test_a_damaged_table_input_is_refused_before_the_document_opens() -> None:
    good = document.dumps(
        "T", basic_format.default_settings(), [], [], table=(0.0, 1.0, 1.0), compact=True
    )
    assert '"table_input":[0.0,1.0,1.0]' in good
    for table in ("[0, 1000, 0.001]", "[0, Infinity, 1]", "[1, 0, 1]"):
        text = good.replace("[0.0,1.0,1.0]", table)
        with pytest.raises(document.DocumentFileError, match="Table Input"):
            document.loads(text)


def test_a_tap_below_the_shown_rows_selects_nothing_and_takes_the_keys() -> None:
    app = started()
    define(app, "y1", "x")
    app.toggle_table()
    app._graph_focus("y1")
    assert app.editor_focused
    before = (app.table_cursor.row, app.table_cursor.column)
    height = app.table_stack.height or 0
    app._table_tap(event(local_position=point(5, height - 2)))  # the foot line
    assert (app.table_cursor.row, app.table_cursor.column) == before
    assert app.table_active
    assert not app.editor_focused
    app.press(hard("▼"))
    assert app.table_cursor.row == before[0] + 1


def test_the_table_works_its_cells_out_once_for_a_cursor_move() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.toggle_table()
    kept = app._table_columns()
    app.press(hard("▼"))
    assert app._table_columns() is kept
    define(app, "y1", "x^3")
    assert app._table_columns() is not kept


def test_table_input_names_the_field_and_the_button_says_what_it_shows() -> None:
    app = started()
    dialog: Any = app.open_table_input()
    content: Any = dialog.content
    content.controls[0].controls[2].value = ""
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert content.controls[1].value == "Step is empty"
    app.page.pop_dialog()
    app.toggle_table()
    tools: Any = app.graph_toolbar.controls  # the table's buttons: Graph draws it again
    assert [getattr(c, "content", None) for c in tools][:3] == ["Graph", "G-Plot", "Graph Editor"]


# ---- the Zoom menu (FR-GRAPH-002; `zooms`) -------------------------------------------------------


def test_previous_and_original_go_back() -> None:
    app = started()
    set_by_view_window = Window(-4, 4, -3, 3)
    app.original_window = set_by_view_window
    app.set_window(set_by_view_window)
    app.zoom_action("quick_standard")
    assert app.graph.window == Window(-10, 10, -10, 10)
    app.zoom_action("previous")
    assert app.graph.window == set_by_view_window
    app.zoom_action("zoom_out")
    app.zoom_action("square")
    app.zoom_action("original")
    assert app.graph.window == set_by_view_window


def test_factor_sets_zoom_ins_factors_and_refuses_zero() -> None:
    app = started()
    dialog: Any = app.open_zoom_factor()
    content: Any = dialog.content
    x_field, y_field = content.controls[0].controls
    ok: Any = dialog.actions[-1]
    x_field.value, y_field.value = "0", "4"
    ok.on_click(None)
    assert "factor" in content.controls[1].value.lower()
    x_field.value = "5"
    ok.on_click(None)
    before = app.graph.window
    app.zoom_action("zoom_in")
    after = app.graph.window
    assert after.x_max - after.x_min == pytest.approx((before.x_max - before.x_min) / 5)
    assert after.y_max - after.y_min == pytest.approx((before.y_max - before.y_min) / 4)


def test_quick_trig_follows_the_angle_and_auto_fits_y() -> None:
    app = started()
    app.calculator.settings = basic_format.toggled(app.calculator.settings, "angle")
    app.zoom_action("quick_trig")
    assert app.graph.window.x_max == pytest.approx(693)  # 7.7 × 90 in Degree
    define(app, "y1", "x^2")
    app.set_window(Window(-2, 2, -1, 1))
    app.zoom_action("auto")
    assert app.graph.window.y_max == pytest.approx(4)  # no padding (check 2, row I12)


def test_box_zooms_into_the_box_dragged_and_esc_leaves_it() -> None:
    app = started()
    define(app, "y1", "x")
    app.set_window(Window(-10, 10, -5, 5))
    app.zoom_action("box")
    assert app.box_zoom
    assert app.graph_canvas.content is app.box_gestures
    width, height = app._drawn_size()
    app._box_start(event(local_position=point(width / 2, height / 2)))
    app._box_moved(event(local_position=point(width * 3 / 4, height / 4)))
    assert app.graph_layers["analysis"].shapes  # the box is drawn
    app._box_end(event())
    assert not app.box_zoom
    assert app.graph.window.x_min == pytest.approx(0)
    assert app.graph.window.x_max == pytest.approx(5)
    assert app.graph.window.y_max == pytest.approx(2.5)
    assert app.graph_canvas.content is app.graph_gestures
    app.zoom_action("box")
    app.press(hard("Clear"))
    assert not app.box_zoom


def test_a_zoom_too_far_keeps_the_window_and_factor_checks_both_ways() -> None:
    app = started()
    dialog: Any = app.open_zoom_factor()
    content: Any = dialog.content
    x_field, y_field = content.controls[0].controls
    x_field.value, y_field.value = "1E308", "2"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert app.zoom_factors == (2.0, 2.0)  # Zoom Out by it would give no window
    x_field.value = ""
    ok.on_click(None)
    assert content.controls[1].value == "xFactor is empty"
    app.zoom_factors = (1e150, 1e150)
    before = app.graph.window
    app.zoom_action("zoom_out")
    app.zoom_action("zoom_out")
    app.zoom_action("zoom_out")
    assert app.graph.window.x_max >= before.x_max  # the last that fitted, no error


def test_any_other_zoom_trace_or_esc_ends_box() -> None:
    app = started()
    define(app, "y1", "x")
    app.zoom_action("box")
    app.zoom_action("quick_standard")
    assert not app.box_zoom
    assert app.graph_canvas.content is app.graph_gestures
    app.zoom_action("box")
    app.start_trace()
    assert not app.box_zoom
    app.end_analysis()
    app.zoom_action("box")
    app.on_key(key_event("Escape"))
    assert not app.box_zoom


def test_view_window_keeps_the_table_and_initialize_resets_original() -> None:
    app = started()
    define(app, "y1", "x")
    app.toggle_table()
    app.set_window(Window(-4, 4, -3, 3))
    assert app.lower == "table"
    app.original_window = Window(-4, 4, -3, 3)
    app.show_graph()
    app.zoom_action("initialize")  # Zoom ▸ Initialize (no toolbar button: check 3, O6)
    assert app.original_window == DEFAULT_WINDOW
    tools: Any = app.graph_toolbar.controls
    labels = [getattr(c, "content", None) for c in tools]
    assert labels[5:] == [
        "Zoom auto", "Trace", "Root", "Max", "Min", "Table input", "Summary table", "Zoom in",
        "Zoom out",
    ]  # fmt: skip


# ---- Analysis ▸ Sketch (FR-GRAPH-003; `sketch`) ----------------------------------------------


def test_sketch_tangent_draws_the_line_and_shows_its_equation() -> None:
    app = started()
    define(app, "y1", "x^2-x-2")
    sketch_menu: Any = app.analysis_menu.controls[1]
    labels = [item.content for item in sketch_menu.controls]
    assert labels[:3] == ["Cls", "Plot", "Line"]
    assert app.start_sketch("tangent") is None  # a pointer first (check 2, row I21)
    assert title(app) == "Tangent"
    app.press(hard("1"))  # a number opens Enter Value
    page: Any = app.page
    dialog = page.dialogs[-1]
    content: Any = dialog.content
    assert content.controls[0].controls[0].value == "1"
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert readout(app) == "xc=1   yc=-2"
    assert app.sketches == []  # a live line till EXE
    app.press(hard("EXE"))
    assert app.analysis is None
    assert app.sketch_message == "y=x-3"
    assert len(app.sketches) == 1
    assert app.graph_layers["sketch"].shapes  # drawn on its own layer
    app.start_sketch("cls")
    assert app.sketches == []
    assert app.sketch_message == ""


def test_plot_and_line_take_taps_and_a_new_window_clears_them() -> None:
    app = started()
    define(app, "y1", "x")
    app.set_window(Window(-10, 10, -5, 5))
    app.start_sketch("plot")
    width, height = app._drawn_size()
    app._graph_tap(event(local_position=point(width / 2, height / 2)))
    assert app.sketches[-1].kind == "point"
    assert app.sketches[-1].x == pytest.approx(0)
    app.start_sketch("line")
    app._graph_tap(event(local_position=point(width / 2, height / 2)))
    assert len(app.sketches) == 1  # one end so far
    app._graph_tap(event(local_position=point(width * 3 / 4, height / 4)))
    assert app.sketches[-1].kind == "segment"
    assert app.sketch_message.startswith("y=")
    app.sketch_value("vertical", 2)
    app.sketch_value("horizontal", 1)
    assert len(app.sketches) == 4
    app.zoom_action("zoom_in")  # the Line segment goes, the rest stay (check 2, row I21)
    assert [mark.kind for mark in app.sketches] == ["point", "vertical", "line"]


def test_a_waiting_sketch_tool_ends_with_trace_esc_or_another_tool() -> None:
    app = started()
    define(app, "y1", "x")
    app.start_sketch("plot")
    assert app.sketch_tool == "plot"  # `Plot` shows at the right while it waits
    app.start_trace()
    assert app.sketch_tool is None
    width, height = app._drawn_size()
    app._graph_tap(event(local_position=point(width / 4, height / 2)))
    assert app.sketches == []  # a tap in Trace does nothing
    app.end_analysis()
    app.start_sketch("line")
    app.on_key(key_event("Escape"))
    assert app.sketch_tool is None
    assert app.sketch_message == ""
    app.start_sketch("line")
    app.press(hard("Clear"))
    assert app.sketch_tool is None


def test_a_finger_moving_during_plot_does_not_pan_or_clear() -> None:
    app = started()
    define(app, "y1", "x")
    app.sketch_value("vertical", 1)
    app.start_sketch("line")
    before = app.graph.window
    app._graph_live_start(event(pointer_count=1, local_focal_point=point(100, 50)))
    app._graph_live_update(event(local_focal_point=point(101, 50), scale=1.0))
    app._graph_live_end(event())
    app._graph_wheel(event(scroll_delta=point(0, 100), local_position=point(10, 10)))
    assert app.graph.window == before
    assert len(app.sketches) == 1
    assert app.sketch_tool == "line"


def test_sketches_stay_when_an_undrawn_line_changes_and_line_ignores_a_double_tap() -> None:
    app = started()
    define(app, "y1", "x")
    app.tick_graph("y5", False)
    app.sketch_value("horizontal", 1)
    define(app, "y5", "x^2")  # not drawn: the graph does not change
    define(app, "y1", "x")  # EXE on y1 unchanged
    assert len(app.sketches) == 1
    app.start_sketch("line")
    width, height = app._drawn_size()
    app._graph_tap(event(local_position=point(width / 2, height / 2)))
    app._graph_tap(event(local_position=point(width / 2 + 1, height / 2)))
    assert app.sketch_tool == "line"  # still waiting for the other end
    app.start_sketch("plot")
    app._graph_tap(event(local_position=point(width / 2, height / 2)))
    assert app.sketch_message == ""


def test_a_tangent_where_the_graph_has_no_value_says_undefined() -> None:
    app = started()
    define(app, "y1", "√(x)")
    app.sketch_value("tangent", -1)
    assert app.sketch_message == "Undefined"


def test_sketch_inverse_overlays_x_as_the_function_of_y() -> None:
    app = started()
    define(app, "y1", "x^2-x-2")
    app.start_sketch("inverse")
    assert app.sketches[-1].kind == "curve"
    assert app.graph_layers["sketch"].shapes


def test_inverse_from_the_table_or_trace_shows_the_graph() -> None:
    app = started()
    define(app, "y1", "x^3")
    app.toggle_table()
    app.start_sketch("inverse")
    assert app.lower == "graph"
    assert app.graph_canvas.content is app.graph_gestures
    app.start_trace()
    app.start_sketch("inverse")
    assert app.analysis is None
    assert not app.graph_layers["analysis"].shapes  # Trace's cross went


def test_a_device_that_fits_does_not_scroll_so_a_vertical_drag_is_the_graphs() -> None:
    """Pixel 6, 2026-12-03: with the window able to scroll, Flutter's scrollable took every
    vertical drag on the device, so the graph did not pan up or down and Zoom Box got no
    vertical movement. The window scrolls only when the device is held at its least scale."""
    for width, height in ((411, 915), (390, 780), (1200, 1000), (1400, 800)):
        assert not skin.plan("handheld", width, height).scrolls
    assert skin.plan("handheld", 200, 300).scrolls  # too small to fit: it scrolls
    assert not skin.plan("handheld", 1200, 1000, touch=True).scrolls  # a tablet's finger
    assert not skin.plan("tablet", 1400, 900, touch=True).scrolls
    assert skin.plan("handheld", None, None).scrolls  # the size not known yet: to be safe
    # A phone on its side in a browser tab is Tablet at the least scale: it scrolls, and the
    # graph loses vertical drags there (PLAN.md section 12, A20)
    assert skin.plan("tablet", 915, 360, touch=True).scrolls
    phone = sized(411, 870)
    assert phone.view == "handheld"
    column: Any = phone.root.content
    assert column.scroll is None
    tiny = sized(200, 300)
    tiny.cassim_action("view:handheld")
    small: Any = tiny.root.content
    assert small.scroll == ft.ScrollMode.AUTO


def test_a_dialogs_keys_do_not_move_what_is_behind_it() -> None:
    app = started()
    define(app, "y1", "x^3-3x")
    app.start_trace()
    before = readout(app)
    app.open_view_window()
    app.on_key(key_event("Arrow Right"))  # the field's caret, not the trace cursor
    assert readout(app) == before
    app.page.pop_dialog()
    app.on_key(key_event("Arrow Right"))
    assert readout(app) != before


def test_the_table_ends_box_zoom_and_dialog_messages_keep_their_case() -> None:
    app = started()
    define(app, "y1", "x^2")
    app.start_box_zoom()
    app.toggle_table()
    assert not app.box_zoom
    app.toggle_table()
    assert app.graph_canvas.content is app.graph_gestures  # a drag pans again
    dialog: Any = app.ask_gsolve("y_cal", "y1", "x")
    content: Any = dialog.content
    content.controls[0].controls[0].value = ""
    ok: Any = dialog.actions[-1]
    ok.on_click(None)
    assert content.controls[1].value == "x-value is empty"


def test_course_presets_are_the_nspires_in_the_classpads_words() -> None:
    """FR-CPD-005: Methods is the device's default, Specialist Complex, General Decimal and
    Degree; `--course` opens the ClassPad with them."""
    for course, chosen in basic_format.COURSES.items():
        mine = basic_format.settings(chosen)
        assert basic_format.from_core(PRESETS[course]) == mine
        assert mine.digits == "normal1"
    assert basic_format.COURSES["methods"] == basic_format.DEFAULTS
    assert basic_format.COURSES["methods"] is not basic_format.DEFAULTS
    fixed = basic_format.from_core(dataclasses.replace(PRESETS["methods"], digits="fix2"))
    assert fixed.digits == "fix2"  # `--set digits=fix2` is kept; the Nspire's float8 is not
    assert basic_format.from_core(PRESETS["methods"]).digits == "normal1"
    shell = FakeShell(None)
    app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.start(settings=PRESETS["general"]))
    assert basic_format.status_words(app.calculator.settings)[1:] == ("Decimal", "Real", "Deg")


def test_debug_lines_come_from_the_route_not_the_host() -> None:
    """`#/classpad/debug` prints the e2e lines; a preview's host named after a branch such as
    `fix/debug-panel` does not."""
    for url, debug in (
        ("https://fix-debug-panel-cassim-beta.example.workers.dev/#/classpad", False),
        ("http://127.0.0.1:8550/#/classpad/debug", True),
    ):
        shell = FakeShell()
        shell.page.url = url
        app = ClassPadApp(shell)  # ty: ignore[invalid-argument-type]
        asyncio.run(app.start())
        assert app.debug is debug, url


def test_course_settings_reach_the_history_recalculated_after_a_reload() -> None:
    """`--course` replaces the recovered document's Basic Format before its entries are
    calculated again, so the history is in the settings the status bar shows."""
    store: dict[str, str] = {}
    app = started(store)
    app.toggle("angle")  # Deg
    type_entry(app, "sin(30)")
    assert app.area.pairs[-1].text == "1/2"
    again = ClassPadApp(FakeShell(store))  # ty: ignore[invalid-argument-type]
    asyncio.run(again.start(settings=PRESETS["methods"]))  # Radian
    assert again.status_words["angle"].value == "Rad"
    assert again.area.pairs[-1].text != "1/2"


# ---- the Catalog and Advance keyboards (SDD-16 section 4.3; check 1, D1 screenshots)


def test_the_second_tab_page_is_catalog_advance_and_number() -> None:
    assert keyboards.NAMES[keyboards.PAGE_ONE :] == ("Catalog", "Advance", "Number")
    phone = sized(360, 740)
    phone.show_keyboard("Math1")
    assert len(phone.keyboard_tabs.controls) == 7  # six tabs and ▼
    phone.show_keyboard("Advance")
    assert len(phone.keyboard_tabs.controls) == 4  # three tabs and ▲


def test_every_advance_key_works() -> None:
    """Check 2, row J7: every key on the Advance keyboard works; CASSim types the transforms'
    line forms (it cannot work them out yet)."""
    rows = [[key.label for key in row] for row in keyboards.ADVANCE.rows]
    assert rows[0] == ["Line", "int", "!", "nPr", "nCr"]
    assert rows[1] == ["aₙ", "bₙ", "cₙ", "rSlv"]
    assert rows[2] == ["₊₁", "₊₂", "n"]
    assert rows[-1] == ["⌫", "Copy", "Paste", "ans", "EXE"]
    assert all(key.enabled for row in keyboards.ADVANCE.rows for key in row)
    texts = {key.label: key.text for row in keyboards.ADVANCE.rows for key in row}
    shown = (texts["aₙ"], texts["₊₁"], texts["Γ"], texts["H"])
    assert shown == ("aₙ", "₊₁", "gamma(", "heaviside(")


def test_advance_keys_type_commands_that_calculate() -> None:
    app = started()
    app.show_keyboard("Advance")
    press(app, "nCr")
    app.show_keyboard("Number")
    press(app, "5", ",", "2", ")", "EXE")
    assert (app.area.pairs[-1].entry, app.area.pairs[-1].text) == ("nCr(5,2)", "10")
    press(app, "5")
    app.show_keyboard("Advance")
    press(app, "!", "EXE")
    assert app.area.pairs[-1].text == "120"


def test_rsolve_reads_the_advance_keyboards_sequence_terms() -> None:
    """Check 2, row J8: `rSolve(aₙ₊₁=2aₙ, a₁=1)`, typed with aₙ, ₊₁ and the Catalog's a₁."""
    assert sequences.as_calls("rSolve(aₙ₊₁=2aₙ, a₁=1)") == "rSolve(a(n+1)=2a(n), a(1)=1)"
    assert sequences.as_calls("bₙ₊₂+c₁₀") == "b(n+2)+c(10)"
    assert sequences.as_calls("x+1") == "x+1"
    # FR-CPD-002: after a letter a term is a factor (`ab` is a·b), not part of a name
    assert sequences.as_calls("ab₁+xaₙ") == "a*b(1)+x*a(n)"
    app = started()
    app.show_keyboard("Advance")
    press(app, "rSlv", "aₙ", "₊₁")
    app.show_keyboard("Number")
    press(app, "=", "2")
    app.show_keyboard("Advance")
    press(app, "aₙ")
    app.show_keyboard("Number")
    press(app, ",")
    app.show_keyboard("Catalog")
    a1 = next(entry for entry in catalog_list.entries() if entry.name == "a₁")
    app.tap_catalog(a1)
    app.input_catalog()
    app.show_keyboard("Number")
    press(app, "=", "1", ")", "EXE")
    page: Any = app.page
    page.run_tasks()
    # the entry is kept with its subscripts and the answer shown as the device shows it (N13)
    pair = app.area.pairs[-1]
    assert (pair.entry, pair.text) == ("rSolve(aₙ₊₁=2aₙ,a₁=1)", "{aₙ=2ⁿ⁻¹}")
    type_entry(app, "rSolve(a(n+1)=a(n)+2,a(1)=1)")  # typed as calls: shown as calls
    assert app.area.pairs[-1].text == "{a(n)=2*n-1}"


def test_a_sequences_answer_is_shown_with_subscripts_and_raised_powers() -> None:
    assert sequences.as_terms("{a(n)=2^(n-1)}") == "{aₙ=2ⁿ⁻¹}"
    assert sequences.as_terms("{b(n)=3*2^n+b(1)}") == "{bₙ=3·2ⁿ+b₁}"
    assert sequences.as_terms("{c(n+1)=x^(2*n)}") == "{cₙ₊₁=x^(2·n)}"  # not simple: as written
    assert sequences.has_terms("aₙ")
    assert not sequences.has_terms("a(n)")


def test_the_catalog_order_follows_the_device() -> None:
    """Check 2, rows J3 and J4: case ignored, subscripts as their letters and before letters, a
    leading space ignored, symbols and Greek starts at the end in the device's order."""
    names = [entry.name for entry in catalog_list.entries()]
    assert len(names) == len({name.casefold() for name in names})
    assert names[:5] == ["a₀", "a₁", "a₂", "abs(", "absExpand("]
    pairs = (
        ("amortSumPrn(", "aₙ"), ("aₙ₊₂", " and"), (" and", "andConnect("), ("sin(", "sin⁻¹("),
        ("sin⁻¹(", "sinh("), ("seq(", "sequence("),
    )  # fmt: skip
    for earlier, later in pairs:
        assert names.index(earlier) < names.index(later), (earlier, later)
    symbols = names[names.index("+") :]
    assert symbols[:3] == ["+", "−", "×"]
    assert symbols[-4:] == ["√(", "Σ(", "Π(", "∫("]
    assert all(not name.lstrip()[:1].isascii() or not name.lstrip()[:1].isalpha()
               for name in symbols)  # fmt: skip
    assert catalog_list.FORMS == ("All", "Func", "Cmd", "Sys", "User")
    forms = {form: catalog_list.listed(form) for form in catalog_list.FORMS[1:]}
    assert all(entry.function for entry in forms["Func"])
    assert not any(entry.function for entry in forms["Cmd"])
    assert {entry.name for entry in forms["Sys"]} >= {"ans", "aₙ", "aₙ₊₁", "a₁"}
    assert sum(len(lines) for lines in forms.values()) == len(names)  # no Form overlaps
    user = catalog_list.user_entries(["g", "f"])
    assert [entry.name for entry in catalog_list.listed("User", user)] == ["f(", "g("]
    # check 3, row L1: the user's functions are under User only, not in All
    assert "f(" not in [entry.name for entry in catalog_list.listed("All", user)]


def test_all_leaves_out_the_symbol_led_names_that_func_cmd_and_sys_list() -> None:
    """Check 4, P1: All lists the operators but not `∠( √( Σ( Π( ∫(`, `° ⇒ := π ∞` …, which
    stay under Func and Cmd; no name is in two Forms."""
    every = {entry.name for entry in catalog_list.listed("All")}
    func = {entry.name for entry in catalog_list.listed("Func")}
    cmd = {entry.name for entry in catalog_list.listed("Cmd")}
    for name in ("∠(", "√(", "Σ(", "Π(", "∫("):
        assert name in func
        assert name not in every
    for name in ("°", "⇒", ":=", "π", "∞"):
        assert name in cmd
        assert name not in every
    assert {"+", "−", "×", "/", "^", "=", "ʳ", "abs(", "ans"} <= every
    names = [entry.name for entry in catalog_list.entries()]
    assert len(every) == len(names) - len(set(names) & catalog_list.NOT_IN_ALL)
    lines = catalog_list.listed("All")
    end = lines[catalog_list.first_at(lines, "*") or 0 :]
    assert [entry.name for entry in end][-1] == "ʳ"


def test_a_catalog_letter_scrolls_the_whole_list_and_selects_its_first_name() -> None:
    """Check 2, row J2: pages A-F, G-L, M-R, S-X and Y Z *; a letter scrolls to its first
    name and selects it; the names above stay."""
    assert [catalog_list.letters(page) for page in range(catalog_list.pages())] == [
        "ABCDEF", "GHIJKL", "MNOPQR", "STUVWX", "YZ*",
    ]  # fmt: skip
    app = started()
    app.show_keyboard("Catalog")
    lines = app._catalog_lines()
    app.jump_catalog("S")
    at = next(i for i, entry in enumerate(lines) if entry.name.casefold().startswith("s"))
    assert app.catalog_chosen == lines[at].name
    assert len(app.catalog_view.controls) == len(lines)  # not shortened
    page: Any = app.page
    scroll = page.tasks[-1]
    assert scroll.cr_frame.f_locals["offset"] == at * app._catalog_line_h()
    page.run_tasks()
    app.jump_catalog("*")
    assert app.catalog_chosen == "+"
    page.run_tasks()


def test_a_catalog_name_cassim_lacks_is_listed_but_cannot_be_typed() -> None:
    lacking = [entry for entry in catalog_list.entries() if not entry.built]
    assert lacking  # the menus' greyed commands keep their places here too
    app = started()
    app.show_keyboard("Catalog")
    app.tap_catalog(lacking[0])
    app.input_catalog()
    assert app.entry.value == ""


def test_catalog_input_types_the_selected_name_and_a_second_tap_does_too() -> None:
    app = started()
    page: Any = app.page
    app.show_keyboard("Catalog")
    assert len(app.keyboard_keys.controls) == 3  # the letters, the list, and Form INPUT EXE
    expand = next(entry for entry in catalog_list.entries() if entry.name == "expand(")
    app.tap_catalog(expand)
    assert app.catalog_chosen == "expand("
    assert app.entry.value == ""  # one tap selects only
    app.input_catalog()
    assert app.entry.value == "expand("
    app.show_keyboard("Number")
    press(app, "(")
    app.entry.value = "expand((x+1)^2"
    app.selection = (len(app.entry.value), len(app.entry.value))
    press(app, ")", "EXE")
    page.run_tasks()
    assert app.area.pairs[-1].text == "x^2+2*x+1"
    app.show_keyboard("Catalog")
    factor = next(entry for entry in catalog_list.entries() if entry.name == "factor(")
    app.tap_catalog(factor)
    app.tap_catalog(factor)
    assert app.entry.value == "factor("


def test_the_catalog_form_cycles_and_goes_back_to_the_top() -> None:
    app = started()
    page: Any = app.page
    app.show_keyboard("Catalog")
    assert app.catalog_form == "All"
    for form in ("Func", "Cmd", "Sys", "User", "All"):
        app.next_catalog_form()
        assert app.catalog_form == form
        assert page.tasks[-1].cr_frame.f_locals["offset"] == 0
    page.run_tasks()
    app.turn_catalog_letters(-1)
    assert catalog_list.letters(app.catalog_page) == "YZ*"


def test_catalog_commands_are_typed_with_a_space() -> None:
    """Check 2, row J11 and follow-up 6: `Define `, `DelVar `, `Clear_a_z ` but `DispStat`;
    system variables with nothing after them."""
    by_name = {entry.name: entry for entry in catalog_list.entries()}
    assert "Define(" not in by_name
    assert by_name["Define"].text == "Define "
    assert by_name["DelVar"].text == "DelVar "
    assert by_name["Clear_a_z"].text == "Clear_a_z "
    assert by_name["DispStat"].text == "DispStat"
    assert by_name["ans"].text == "ans"
    app = started()
    app.show_keyboard("Catalog")
    app.tap_catalog(by_name["Define"])
    app.input_catalog()
    app.entry.value = (app.entry.value or "") + "g(x)=x^2"
    app.execute()
    page: Any = app.page
    page.run_tasks()
    assert app.area.pairs[-1].error is None
    app.next_catalog_form()
    app.next_catalog_form()
    app.next_catalog_form()
    app.next_catalog_form()  # User: the functions defined
    page.run_tasks()
    assert [entry.name for entry in app._catalog_lines()] == ["g("]


def test_the_catalog_lists_the_advance_keyboards_functions() -> None:
    names = {entry.name for entry in catalog_list.entries()}
    assert {"int(", "nPr(", "nCr(", "rSolve("} <= names
    assert {"gamma(", "fourier("} <= names  # worked out since check 3, N14


def test_the_catalog_keeps_its_state_through_the_keyboards() -> None:
    """Check 2, row J6: Form, letter, selection and list are kept when the keyboard changes or
    is hidden, and it reopens on the Catalog."""
    app = started()
    app.show_keyboard("Catalog")
    view = app.catalog_view
    app.next_catalog_form()
    app.next_catalog_form()  # Cmd
    first = app._catalog_lines()[0]
    app.tap_catalog(first)
    app.show_keyboard("Math1")
    app.show_keyboard("Catalog")
    app.toggle_keyboard()
    app.toggle_keyboard()
    kept = (app.keyboard_name, app.catalog_form, app.catalog_chosen)
    assert kept == ("Catalog", "Cmd", first.name)
    assert app.catalog_view is view  # the same list, so its scroll place is kept
    page: Any = app.page
    page.run_tasks()


# ---- the history's selection (the tutorials check, CT10, CT22, CT23, CT25) ----------------------


def test_up_selects_the_result_then_the_entry_and_right_gives_a_cursor_in_it() -> None:
    """CT10: ▲ selects 180, ▲ again selects 15×12; ▶ puts the cursor at its end; EXE
    calculates it again in its place, so the history keeps one pair."""
    app = started()
    page: Any = app.page
    type_entry(app, "15*12")
    app.press(hard("▲"))
    assert app.chosen == (0, "result")
    app.press(hard("⌫"))  # on a result: nothing
    app.press(hard("1"))  # typing while a result is selected: nothing (CT23)
    assert (app.chosen, app.entry.value) == ((0, "result"), "")
    app.press(hard("▲"))
    assert app.chosen == (0, "entry")
    app.press(hard("▶"))
    assert (app.chosen, app.editing, app.entry.value) == (None, 0, "15*12")
    app._set_entry("15*13")
    app.press(hard("EXE"))
    page.run_tasks()
    assert [(p.entry, p.text) for p in app.area.pairs] == [("15*13", "195")]
    assert (app.editing, app.chosen) == (None, None)


@pytest.mark.parametrize("line", [True, False])
def test_left_on_a_selected_entry_puts_the_cursor_at_its_start(line: bool) -> None:
    """Check 5 P15 (FR-CPD-001): `15×12`, ▲ ▲ (the entry), ◀: the cursor is at its start."""
    app = started(line=line)
    type_entry(app, "15*12")
    app.press(hard("▲"))
    app.press(hard("▲"))
    app.press(hard("◀"))
    assert (app.chosen, app.editing, app.entry_text()) == (None, 0, "15*12")
    if line:
        assert app.selection == (0, 0)
    else:
        assert (app.entry2d.editor.path, app.entry2d.editor.pos) == ([], 0)
    page: Any = app.page
    page.run_tasks()


@pytest.mark.parametrize("line", [True, False])
def test_typing_on_a_selected_entry_replaces_it(line: bool) -> None:
    """Check 5 P16 (FR-CPD-001): `15×12`, ▲ ▲ (the entry), 3: the entry is replaced by `3`
    and its old result stays until EXE; on a selected result typing does nothing."""
    app = started(line=line)
    page: Any = app.page
    type_entry(app, "15*12")
    app.press(hard("▲"))
    app.press(hard("3"))  # the result selected: nothing
    assert (app.chosen, app.entry_text()) == ((0, "result"), "")
    app.press(hard("▲"))
    app.press(hard("3"))
    assert (app.chosen, app.editing, app.entry_text()) == (None, 0, "3")
    assert app.area.pairs[0].text == "180"
    app.press(hard("EXE"))
    page.run_tasks()
    assert [(p.entry, p.text) for p in app.area.pairs] == [("3", "3")]


def test_a_computer_key_on_a_selected_entry_replaces_it() -> None:
    """Check 5 P16, from a computer's keyboard in the 2D entry line."""
    app = started(line=False)
    type_entry(app, "15*12")
    app.press(hard("▲"))
    app.press(hard("▲"))
    app._entry_named("7", app.entry2d)
    assert (app.editing, app.entry_text()) == (0, "7")
    page: Any = app.page
    page.run_tasks()


def test_backspace_on_a_selected_entry_empties_it_in_its_place() -> None:
    app = started()
    page: Any = app.page
    type_entry(app, "15*12")
    app.press(hard("▲"))
    app.press(hard("▲"))
    app.press(hard("⌫"))
    assert (app.editing, app.entry.value) == (0, "")
    app._set_entry("15*13")
    app.press(hard("EXE"))
    page.run_tasks()
    assert [(p.entry, p.text) for p in app.area.pairs] == [("15*13", "195")]


def test_exe_on_a_selected_result_calculates_its_entry_again_as_a_new_pair() -> None:
    """CT22 and check 4 P9 (FR-CPD-001): No Solution in Real; Real to Cplx; ▲ (the result)
    and EXE add a new pair at the bottom made from that pair's entry, the selected pair left
    as it was, and the cursor on the empty entry line."""
    app = started()
    page: Any = app.page
    type_entry(app, "solve(x^2+2x+5=0,x)")
    assert app.area.pairs[-1].text == "No Solution"
    app.tap_tool("Real")
    app.press(hard("▲"))
    app.press(hard("EXE"))
    page.run_tasks()
    assert [(p.entry, p.text) for p in app.area.pairs] == [
        ("solve(x^2+2x+5=0,x)", "No Solution"),
        ("solve(x^2+2x+5=0,x)", "{x=-1-2*ⅈ,x=-1+2*ⅈ}"),
    ]
    assert (app.chosen, app.editing, app.entry.value) == (None, None, "")


def test_exe_on_a_selected_entry_calculates_it_again_in_place() -> None:
    """Check 4 P9: ▲ ▲ (the entry) and EXE: no new pair; the pair is worked out again."""
    app = started()
    page: Any = app.page
    type_entry(app, "solve(x^2+2x+5=0,x)")
    app.tap_tool("Real")
    app.press(hard("▲"))
    app.press(hard("▲"))
    app.press(hard("EXE"))
    page.run_tasks()
    assert [p.text for p in app.area.pairs] == ["{x=-1-2*ⅈ,x=-1+2*ⅈ}"]
    assert app.chosen is None


def test_clear_and_esc_leave_the_selection_and_a_tap_on_a_result_selects_it() -> None:
    app = started()
    type_entry(app, "7*8")
    app.press(hard("▲"))
    app.press(hard("Clear"))
    assert app.chosen is None
    app.choose((0, "result"))
    app.press(hard("Esc"))
    assert app.chosen is None
    app.start_editing(0)
    app.press(hard("▼"))  # from an entry being changed: its result, the change left
    assert (app.chosen, app.editing, app.area.pairs[0].entry) == ((0, "result"), None, "7*8")


def test_a_change_left_with_up_or_down_stays_in_the_history_uncalculated() -> None:
    """Check 5 P14 (FR-CPD-001): `1+1` changed to `1+10`, then ▲, then ▼: the entry reads
    `1+10` with its result still 2, and a later EXE on the entry line does not work it out."""
    app = started()
    page: Any = app.page
    type_entry(app, "1+1")
    type_entry(app, "2+2")
    app.start_editing(0)
    app._set_entry("1+10", field=app.entry)
    app.press(hard("▲"))
    assert (app.editing, app.area.pairs[0].entry, app.area.pairs[0].text) == (None, "1+10", "2")
    app.press(hard("▼"))
    assert app.chosen == (0, "result")
    app.press(hard("Clear"))
    type_entry(app, "3+3")
    assert [(p.entry, p.text) for p in app.area.pairs] == [
        ("1+10", "2"),
        ("2+2", "4"),
        ("3+3", "6"),
    ]
    page.run_tasks()


def test_the_fraction_button_converts_only_the_selected_result() -> None:
    """CT25: in Decimal, 1/4 gives 0.25; 0.5⇄½ with nothing selected does nothing; with the
    result selected it shows 1/4, and selected again 0.25; the status bar stays Decimal. The
    selection goes with each press (check 5 P18)."""
    app = started()
    page: Any = app.page
    app.tap_tool("Standard")
    type_entry(app, "1/4")
    assert app.area.pairs[0].text == "0.25"
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert app.area.pairs[0].text == "0.25"
    app.press(hard("▲"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert (app.area.pairs[0].text, app.chosen) == ("1/4", None)
    app.tap_tool("0.5⇄½")  # nothing selected: nothing
    page.run_tasks()
    assert app.area.pairs[0].text == "1/4"
    app.press(hard("▲"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert app.area.pairs[0].text == "0.25"
    assert basic_format.status_words(app.calculator.settings)[1] == "Decimal"
    type_entry(app, "1/3")
    app.press(hard("▲"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert app.area.pairs[1].text == "1/3"  # the fraction the 15-digit decimal was


def test_the_fraction_button_gives_an_irrational_decimals_exact_form() -> None:
    """Check 5 P18 (FR-CPD-001): in Decimal, √(2) is 1.414213562; ▲ and 0.5⇄½ give √2, not
    the decimal's own fraction; ▲ and the button again give the decimal."""
    app = started()
    page: Any = app.page
    app.tap_tool("Standard")
    type_entry(app, "1+1")
    type_entry(app, "√(2)")
    assert app.area.pairs[1].text == "1.414213562"
    app.press(hard("▲"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert (app.area.pairs[1].text, app.chosen) == ("√2", None)
    app.press(hard("▲"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert app.area.pairs[1].text == "1.414213562"
    type_entry(app, "ans^2")
    assert app.area.pairs[-1].text == "2"  # ans is still the last result


def test_the_fraction_button_does_not_work_out_an_entry_that_now_gives_another_value() -> None:
    """Batch review (FR-CPD-001): the exact form comes from the entry only when it still gives
    the decimal shown. `a:=2`, `√(a)` (1.414213562), `a:=3`: 0.5⇄½ on the first result must
    not show √3; nor after `√(2)` is changed to `√(3)` and left with ▲ (result unchanged)."""
    app = started()
    page: Any = app.page
    app.tap_tool("Standard")
    type_entry(app, "a:=2")
    type_entry(app, "√(a)")
    type_entry(app, "a:=3")
    assert app.area.pairs[1].text == "1.414213562"
    app.choose((1, "result"))
    app.tap_tool("0.5⇄½")
    page.run_tasks()
    assert app.area.pairs[1].text not in ("√3", "1.732050808")

    app = started()
    again: Any = app.page
    app.tap_tool("Standard")
    type_entry(app, "√(2)")
    app.start_editing(0)
    app._set_entry("√(3)", field=app.entry)
    app.press(hard("▲"))
    assert (app.area.pairs[0].entry, app.area.pairs[0].text) == ("√(3)", "1.414213562")
    app.choose((0, "result"))
    app.tap_tool("0.5⇄½")
    again.run_tasks()
    assert app.area.pairs[0].text not in ("√3", "1.732050808")


def test_clear_all_lets_a_history_selection_go() -> None:
    """Batch review: a result selected before Edit ▸ Clear All is not selected in the new
    history, and the keypad types into the entry line again."""
    app = started()
    type_entry(app, "1/4")
    app.press(hard("▲"))
    assert app.chosen == (0, "result")
    app.new_document()
    type_entry(app, "2+3")
    assert app.chosen is None
    app.press(hard("4"))
    assert app.entry.value == "4"


def test_factor_of_a_number_shows_its_prime_powers() -> None:
    """FR-CAT-001: Main shows `factor(360)` as `2^3·3^2·5`, drawn with raised powers, and the
    answer is still 360."""
    app = started()
    type_entry(app, "factor(360)")
    pair = app.area.pairs[-1]
    assert (pair.text, pair.error) == ("2^3*3^2*5", None)
    assert pair.latex == r"2^{3} \cdot 3^{2} \cdot 5"
    type_entry(app, "ans+1")
    assert app.area.pairs[-1].text == "361"


def test_caps_lock_gives_capitals_in_the_entry() -> None:
    """FR-CALC-004: the page says the lock is on; `A` is not `a` on a ClassPad."""
    app = started(line=False)
    shell = cast("Any", app.shell)
    for lock, shift in ((True, False), (True, True), (False, False), (False, True), (None, False)):
        shell.caps_lock = lock
        event = SimpleNamespace(key="A", shift=shift, ctrl=False, alt=False, meta=False)
        app._entry_key(cast("ft.KeyboardEvent", event))
    assert app.line2d is not None
    assert app.line2d.editor.linear() == "AaaAa"


@pytest.mark.parametrize("view", ["computer", "handheld"])
@pytest.mark.parametrize("name", [STAT_APP, SHEET_APP, SEQ_APP, GRAPH_APP])
def test_back_knows_an_applications_menus_as_soon_as_it_shows(name: str, view: str) -> None:
    """FR-DEV-003: they are made when it is first opened. Back with Spreadsheet's Edit menu open
    went Home (a Pixel 6, 2027-01-01)."""
    app = started()
    shell: Any = app.shell
    known = OpenMenus()
    shell.watch_menus = known.watch
    app.cassim_action(f"view:{view}")
    assert app.view == view
    app.show_app(name)
    bar = app.computer_bar if view == "computer" else app.device_bar
    assert len(bar.controls) > 2
    missed = [menu for menu in bar.controls if id(menu) not in known._watched]
    assert missed == []


@pytest.mark.parametrize("screen", [MATCH_THEME, LIKE_CALCULATOR])
@pytest.mark.parametrize("name", THEMES)
def test_the_skins_keys_icons_and_sheet_tabs_read_in_every_theme(name: str, screen: str) -> None:
    """FR-THEME-001: in High contrast Settings, Menu, Main, Esc, the arrows and the sheets at the
    back were white on white, and Light's Shift was dark on dark (a Pixel 6, 2027-01-01)."""
    app = started()
    app.cassim_action("view:handheld")
    app.show_app(GRAPH_APP)
    app.apply_theme(Appearance(theme_name=name, calculator_screen=screen))
    poor: list[tuple[str, float]] = []

    def look(control: Any, ground: str) -> None:
        ground = getattr(control, "bgcolor", None) or ground
        if isinstance(control, ft.Text | ft.Icon) and control.color != app.theme.menu_disabled:
            ratio = contrast(str(control.color), ground)
            if ratio < 4.5:
                poor.append((str(getattr(control, "value", control)), round(ratio, 1)))
        inside = getattr(control, "content", None)
        for child in [*(getattr(control, "controls", None) or []), inside]:
            if isinstance(child, ft.Control):
                look(child, ground)

    for key in app.icon_row.controls:  # those that work are not like the greyed ones beside them
        label = cast("Any", key).content.controls[0]
        if label.color != app.theme.menu_disabled:
            assert contrast(label.color, app.theme.key_edge) >= 12
    look(app.icon_row, app.theme.key_edge)
    look(app.hard_row, app.theme.key_edge)
    look(app.keypad, app.theme.background)
    look(app.sheets.control, app.theme.screen)
    assert poor == []
