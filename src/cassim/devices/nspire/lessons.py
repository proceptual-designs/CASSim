"""The Nspire's tutorial lessons, and the run of one on the app's state (SDD-17 section 8.1).

A lesson names keys by the keypad's own names (`menu`, `enter`, `ctrl+enter`) and menu items by
their labels; `LessonRun` turns the bindings that reach `AppState.run` into those acts, asks the
shared session about each, and answers the session's questions about the calculator.

The lessons themselves are data, in `lessons.json` beside this module, in the tutorial file
format a teacher's own tutorials use (decision 0050); `VOCABULARY` is what the checker
(`cassim.device.tutorial_check`) holds a lesson's names against, and `play` plays its route.
"""

from __future__ import annotations

import copy
import functools
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.core.settings import PRESETS
from cassim.device.editor import MARK, NEW_LINE, Editor, Template, linear_text, quoted_at_end
from cassim.device.editor_ast import normal_form
from cassim.device.engine import RemoteSession
from cassim.device.keys import Binding
from cassim.device.lesson_file import load_builtin
from cassim.device.lessons import (
    Act,
    Fill,
    Key,
    Lesson,
    Menu,
    Mode,
    Session,
    Start,
    Step,
    Tap,
    Type,
    Verdict,
    in_order,
    key_parts,
    literal,
    plain,
    same_entry,
    typed_so_far,
)
from cassim.device.templates import Kind
from cassim.device.tutorial_check import Vocabulary, play_route
from cassim.device.tutorial_check import check_tutorial as check
from cassim.devices.nspire.document import Document
from cassim.devices.nspire.keymap import HANDHELD, KEYPAD, KEYPAD_QWERTY
from cassim.devices.nspire.menus import FILL_PANE
from cassim.devices.nspire.pages import (
    PageKind,
    graph_analyze,
    graph_slider_edit,
    graph_sliders,
    graph_table,
    graph_tools,
)
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.pages.program import program_of
from cassim.devices.nspire.pages.spreadsheet import NAME_ROW, letter, load, spreadsheet_of
from cassim.devices.nspire.pages.written import line_away
from cassim.graph.sampling import Window
from cassim.graph.zoom import parse_window_value
from cassim.sheet import refs
from cassim.sheet.refs import COLUMNS, ROWS

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from cassim.device.editor import Editor, Row
    from cassim.device.menu import MenuItem
    from cassim.device.wizard import Field
    from cassim.devices.nspire.pages.calculator import Calculator
    from cassim.devices.nspire.pages.program import ProgramPage
    from cassim.devices.nspire.ui.state import AppState, Form

# Bindings that type into or edit the entry line: a typing step lets them all through
_TYPING = frozenset(
    {"insert", "insert_linear", "backspace", "delete", "power", "accent", "paste", "clear"}
    | {"template"}
)
# Bindings that change nothing a lesson cares about: the caret, a selection, the clipboard
_HARMLESS = frozenset(
    {"left", "right", "up", "down", "home", "end", "caps", "copy", "select_all", "select_left"}
    | {"select_right", "select_to_end", "select_to_start", "select_word_left", "select_word_right"}
)
# What a Program Editor page's text box reports, and the keypad's Enter, a new line there
_BOX = frozenset({"box_text", "box_caret", "box_focus", "enter"})
_CASSIM_MENU = Binding("open_menu", "cassim")  # the CASSim key
_MENUS = ("menu", "doc")  # the menus a `Menu` act's labels are looked up in, in this order
# Templates whose boxes a lesson fills one at a time (Tab between them): a `Type` act builds the
# box the cursor is in. A power or a fraction is part of what is typed, not a box of its own.
_FIELDS = frozenset(
    {Kind.DERIVATIVE, Kind.DERIVATIVE2, Kind.DERIVATIVE_N, Kind.INTEGRAL, Kind.ANTIDERIVATIVE}
    | {Kind.SUM, Kind.PRODUCT, Kind.LIMIT, Kind.SYSTEM, Kind.PIECEWISE, Kind.MATRIX}
)
_TOLERANCE = 1e-6  # numbers in a check are equal to this (relative) tolerance
_POINT_TOLERANCE = 1e-3  # a graph's found point, as the screen shows it to 3 figures
# A slider's step arrows, which a lesson taps (`Tap("Slider ▶")`): the first slider on the
# Graphs page one step up or down. Dragging its track is another way to the same value.
SLIDER_TAPS = {"Slider ▶": 1, "Slider ◀": -1}
# A program's trace: its buttons, by what they do (`ProgramTrace.move`)
TRACE_TAPS = {
    "First": "first", "Back": "back", "Step": "step", "Last": "last", "Out": "out",
    "Close": "close",
}  # fmt: skip
PAGE_TAPS = frozenset({*SLIDER_TAPS, *TRACE_TAPS})  # taps on the page, not in a dialog
# The arrow keys' moves of a spreadsheet's cursor (column, row): a step made of them is also done
# by a tap on the cell they lead to (Simon's tester, 2026-12-16: a tap on C1 was refused)
_ARROWS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


def key_name(binding: Binding) -> str:
    """The keypad's name for the key that does `binding` (the plain key before a ctrl or shift
    one), or the binding's own action when no key does it (a tap, a computer shortcut)."""
    names = [name for name, bound in HANDHELD.items() if bound == binding]
    if names:
        return min(names, key=lambda name: (name.count("+"), len(name)))
    if binding.action == "insert" and len(binding.arg) == 1:
        return binding.arg  # a digit or letter key types itself
    return f"{binding.action}:{binding.arg}" if binding.arg else binding.action


# The face each keypad key shows, by the name a lesson gives it: `right` is ▶, `templates` ▦.
# The chips and hints name a key by its face, as the keypad draws it (Simon's tester, 2026-12-16:
# the Next chip said "ctrl right" for ctrl ▶).
_FACES = {
    key.name: key.label
    for row in (*KEYPAD, *KEYPAD_QWERTY)
    for key in row
    if key.name and key.label
}
_LESSON_KEYS = {"backspace": "del"}  # a lesson's key names that the keypad calls otherwise


def key_face(name: str) -> str:
    """The face of the keypad key a lesson calls `name` (one key, not a chord): `right` is ▶;
    a name no key has is itself."""
    name = _LESSON_KEYS.get(name, name)
    return _FACES.get(name, name)


def key_text(name: str) -> str:
    """A lesson's key name as the Next chip says it: each key's face, a chord's keys with a
    space between them (`ctrl+right` is "ctrl ▶")."""
    return " ".join(key_face(part) for part in key_parts(name))


def key_binding(name: str) -> Binding:
    """What the keypad key `name` does: its keymap entry, or a digit or letter typing itself."""
    if name in HANDHELD:
        return HANDHELD[name]
    if len(name) == 1:
        return Binding("insert", name)
    msg = f"the keypad has no key {name!r}"
    raise LookupError(msg)


def bindings(act: Act, state: AppState) -> list[Binding]:
    """The bindings that do `act`: what Show me and Back's replay run. A dialog's `Fill` and
    `Tap` have none: they act on the open dialog (`LessonRun.perform`)."""
    match act:
        case Key(name):
            return [key_binding(name)]
        case Menu(path):
            return [menu_leaf(state, path)]
        case Type(text):
            return [Binding("insert_linear", text)]
        case Tap(target) if target in TRACE_TAPS:
            return [Binding("trace", TRACE_TAPS[target])]
        case Tap(target) if target in SLIDER_TAPS:
            graphs = state.graphs
            if graphs is None or not graphs.sliders:
                msg = f"there is no slider to tap {target!r} on"
                raise LookupError(msg)
            variable = graphs.sliders[0].variable
            return [Binding("graphs", f"slider_step:{variable}:{SLIDER_TAPS[target]}")]
        case Fill() | Tap():
            return []
        case _:
            msg = f"the Nspire has no way to do {act!r} yet"
            raise LookupError(msg)


def menu_key(state: AppState, path: tuple[str, ...]) -> str:
    """The key that opens the menu `path` starts in: the page's `menu`, or `doc` for the
    document's own (Settings & status, Insert)."""
    for name in _MENUS:
        root = state._menu_root(name)
        if root is not None and any(item.label == path[0] for item in root.items):
            return name
    msg = f"no menu has {path[0]!r}"
    raise LookupError(msg)


def _walk(state: AppState, path: tuple[str, ...]) -> list[tuple[int, MenuItem]]:
    """Each item along `path` with its place in its menu."""
    return _walk_from(state._menu_root(menu_key(state, path)), path, state._menu_root)


def _walk_from(
    item: MenuItem | None,
    path: tuple[str, ...],
    opens: Callable[[str], MenuItem | None] | None = None,
) -> list[tuple[int, MenuItem]]:
    """Each item along `path` from the menu `item`, with its place in its menu. An item that
    opens another menu (Data & Statistics' Add X variable, a list of the Problem's lists) goes
    on in that menu, when `opens` builds it."""
    found: list[tuple[int, MenuItem]] = []
    for label in path:
        if item is not None and item.action == "open_menu" and opens is not None:
            item = opens(item.arg)
        items = item.items if item else ()
        index = next((i for i, x in enumerate(items) if x.label == label), None)
        if index is None:
            msg = f"no menu item {' ▸ '.join(path)!r} (at {label!r})"
            raise LookupError(msg)
        item = items[index]
        found.append((index, item))
    return found


def menu_openers(state: AppState, path: tuple[str, ...]) -> list[Binding]:
    """The items along `path` that open another menu on the way to its leaf."""
    return [
        Binding(item.action, item.arg)
        for _, item in _walk(state, path)[:-1]
        if item.action == "open_menu"
    ]


def menu_leaf(state: AppState, path: tuple[str, ...]) -> Binding:
    """The binding of the menu item at `path` (its labels, from the menu down)."""
    item = _walk(state, path)[-1][1]
    if not item.action or not item.enabled:
        msg = f"{' ▸ '.join(path)!r} is not an item that can be chosen"
        raise LookupError(msg)
    return Binding(item.action, item.arg)


def menu_numbers(state: AppState, path: tuple[str, ...]) -> list[str]:
    """The keys that choose `path` once the menu is open (`3`, `1`), for the panel to show."""
    return [item.key or str(index + 1) for index, item in _walk(state, path)]


# ---- the keys that type a lesson's text (Guide me's glow) ----------------------------------------

# The keys whose lists a typing step takes words and symbols from, in the order Guide me looks
# in them: sin is chosen from the trig key's list, not spelt out, as a lesson's words say
# (Simon, 2026-12-16: the trig and π▸ keys were refused in a typing step)
LIST_KEYS = ("pi", "ctrl+=", "trig", "punct", "var")
# The lists a typing step lets a student open, to choose what types: those above, and the
# templates and the Catalog, which hold the same and more
TYPING_LISTS = frozenset(
    {"symbols", "relations", "trig", "punctuation", "variables", "templates", "catalog"}
)
# Text no key types by itself: the chord or key that does
CHORDS = {":=": "ctrl+templates", "ⅇ^": "exp", "√": "ctrl+square", "[": "ctrl+(", "{": "ctrl+)"}
_CLOSERS = "]}"  # the closer of a pair no key types: ▶ goes past it


@dataclass(frozen=True)
class Press:
    """What Guide me points to for the next of a typing step's characters: a keypad key, and
    when that key opens a list, the item to choose in it (its place and its label)."""

    key: str  # "" when no key types it
    index: int = -1  # in the list `key` opens
    label: str = ""


def item_text(item: MenuItem) -> str:
    """What choosing a list's item types before the cursor ("" for one that types no text)."""
    if item.action in ("insert", "insert_linear") and item.enabled:
        return plain(item.arg.partition(MARK)[0])
    return ""


def list_items(state: AppState, key: str) -> tuple[MenuItem, ...]:
    """The items of the list keypad key `key` opens."""
    binding = key_binding(key)
    root = state._menu_root(binding.arg) if binding.action == "open_menu" else None
    return root.items if root is not None else ()


def _from_list(state: AppState, rest: str, before: str) -> Press | None:
    """The longest list item that types the start of `rest`, at the start of a word (so the s
    of `cos` is not taken for a list's). A symbol such as π is never part of the word before."""
    if before[-1:].isalpha() and rest[:1].isalnum() and rest[:1].isascii():
        return None
    best: Press | None = None
    longest = 0
    for key in LIST_KEYS:
        for index, item in enumerate(list_items(state, key)):
            text = item_text(item)
            if key == "var" and "." not in text:
                continue  # a result's name (`stat.r`) is chosen from var; a letter is typed
            if text and rest.startswith(text) and len(text) > longest:
                best, longest = Press(key, index, item.label), len(text)
    return best


def typing_press(state: AppState, rest: str, before: str = "", after: str = "") -> Press:
    """The key (and list item) that types the start of `rest`, the plain text a typing step
    still lacks. `before` is what is typed already and `after` what is after the cursor."""
    char = rest[:1]
    if char and char in _CLOSERS and plain(after).startswith(char):
        return Press("right")  # the pair's own closer: step past it
    chord = next(
        (key for text, key in CHORDS.items() if len(text) > 1 and rest.startswith(text)), ""
    )
    listed = None if chord else _from_list(state, rest, before)
    return listed or Press(chord or _key_for(state, char))


def _key_for(state: AppState, char: str) -> str:
    """The keypad key that types `char` ("" when none does: it is typed on a computer)."""
    names = {key.name for row in state.keypad for key in row}
    if char in names or not char:
        return char
    if char in CHORDS:
        return CHORDS[char]
    if char.isupper() and char.lower() in names:
        return f"shift+{char.lower()}"  # shift, then the letter
    name = key_name(Binding("insert", char))
    return name if name.rpartition("+")[2] in names else ""


def on_lines(text: str) -> str:
    """A function or program with a line for each statement, as Show me types it. A lesson
    writes `:` between statements, as the engine reads it: `:=` and a `:` in quotes are not
    ends of statements."""
    return "".join(
        NEW_LINE
        if char == ":" and text[at + 1 : at + 2] != "=" and not quoted_at_end(text[:at])
        else char
        for at, char in enumerate(text)
    )


def as_typed(text: str) -> str:
    """What the entry line reads once `text` is typed on it: `x^2` is `x^(2)` there."""
    editor = Editor()
    editor.insert_linear(text)
    return editor.linear()


def _list_values(text: str) -> list[str]:
    """The entries of a list in a lesson's data: `{2,4,5}` gives 2, 4 and 5."""
    return [part.strip() for part in text.strip().strip("{}").split(",") if part.strip()]


def _fill_sheet(document: Document, data: tuple[tuple[str, str], ...]) -> bool:
    """`data`'s lists as named columns A, B, ... of the first Lists & Spreadsheet page, as if
    typed there; False when the lesson has no such page."""
    for page in document.problems[0].pages:
        sheet = spreadsheet_of(page)
        if sheet is None:
            continue
        cells: list[list[object]] = []
        columns: dict[str, list[str | None]] = {}
        for column, (name, values) in enumerate(data):
            columns[letter(column)] = [name, name, None]
            cells += [[column, row, "entry", v] for row, v in enumerate(_list_values(values), 1)]
        load(sheet, {"cells": cells, "columns": columns})
        sheet.loaded()
        return True
    return False


def start_document(state: AppState, start: Start) -> Document:
    """The document a lesson begins in: the course's settings and its pages (the first is
    shown), with the functions `start.data` names already graphed on a Graphs page, or the
    lists it names in the columns of a Lists & Spreadsheet page."""
    document = Document(settings=PRESETS[start.course], sessions=state.sessions)
    problem = document.problems[0]
    kinds = [PageKind(kind) for kind in start.pages]
    if kinds[0] is not PageKind.CALCULATOR:
        problem.pages[0] = problem.new_page(kinds[0])
    for kind in kinds[1:]:
        document.add_page(kind, remember=False)
    filled = _fill_sheet(document, start.data) if start.data else False
    document.go(0, 0)
    graphs = graphs_of(problem.pages[0])
    if graphs is not None and start.window is not None:
        graphs.set_window(Window(*start.window))
    if graphs is not None and start.data and not filled:
        for name, expression in start.data:
            index = next(i for i, entry in enumerate(graphs.functions) if entry.name == name)
            graphs.submit(index, expression)
        graphs.active_index = len(graphs.functions) - 1
        graphs.entry_shown = False  # the graphs are drawn, as after Enter
    return document


def _code_lines(text: str) -> list[tuple[int, str]]:
    """Each line that is not blank: how far in it is, and its text, whose spaces do not count."""
    lines = [line for line in text.splitlines() if line.strip()]
    return [(len(line) - len(line.lstrip()), "".join(line.split())) for line in lines]


def _starts_line(code: str) -> bool:
    return not code.rpartition("\n")[2].strip(" ")


def _past_space(code: str, at: int) -> int:
    """`at`, or past a space there that `code` can do without (`f, x`; not `return x`)."""
    before, after = code[at - 1 : at], code[at + 1 : at + 2]
    needed = _starts_line(code[:at]) or (before.isalnum() and after.isalnum())
    return at + 1 if code[at : at + 1] == " " and not needed else at


def _along_code(code: str, wanted: str) -> int | None:
    """How far along `wanted` the lines of `code` are, or None when they are not its start."""
    at = 0
    for index, char in enumerate(code):
        if char == wanted[at : at + 1]:
            at += 1
        elif char == wanted[(on := _past_space(wanted, at)) : on + 1]:
            at = on + 1
        elif char != " " or _starts_line(code[:index]):
            return None
    return at


def code_step(code: str, cursor: int, wanted: str) -> int | str:
    """What brings a page of `code` nearer to `wanted`, from where its cursor is: the place in
    `wanted` of the character to type, or the key to press (an arrow, or backspace)."""
    before, after = code[:cursor], code[cursor:]
    at = _along_code(before, wanted)
    if at is None:  # go back to where something is missing, or take out what is wrong
        missing = in_order("".join(code.split()), "".join(wanted.split()))
        return "left" if missing else "del"
    spaced = _past_space(wanted, at)
    if not after or (after[:1] not in (wanted[at : at + 1], wanted[spaced : spaced + 1])):
        return "right" if after and at == len(wanted) else spaced
    below = line_away(code, cursor, 1)
    skips = below < len(code) or "\n" in after
    return "down" if skips and _along_code(code[:below], wanted) is not None else "right"


def _numbers(text: str) -> list[float]:
    """The numbers in a check's value: `-2,6` or `(2,-9)`."""
    return [parse_window_value(part) for part in text.strip("()").split(",") if part.strip()]


def _close(a: float, b: float, tolerance: float = _TOLERANCE) -> bool:
    return math.isclose(a, b, rel_tol=tolerance, abs_tol=tolerance)


# What a product may be written without its `×` before: `2ⅈ` is `2·ⅈ`, `3π`, `2(x+1)` (Pixel
# 6, 2026-12-17: Modulus, conjugate and reciprocal refused `1−2ⅈ`, typed as its words say)
_IMPLIED_AFTER = frozenset("0123456789.)ⅈπⅇ")
_IMPLIED_BEFORE = frozenset("ⅈπⅇ(√")
_NUMBER = frozenset("0123456789.")


def _ends_factor(text: str, at: int) -> bool:
    """Whether `text[:at]` ends with what a left-out `×` may follow: a number, `)`, ⅈ, π or
    ⅇ. Digits that end a name (`f1`, `a2`, `x_1`) do not count: `f1*(6)` is not `f1(6)`."""
    if at <= 0 or text[at - 1] not in _IMPLIED_AFTER:
        return False
    if text[at - 1] not in _NUMBER:
        return True
    start = at - 1
    while start > 0 and text[start - 1] in _NUMBER:
        start -= 1
    before = text[start - 1] if start > 0 else ""
    return not (before == "_" or (before.isalpha() and before not in "ⅈπⅇ"))


def _implied(text: str, at: int) -> bool:
    """Whether `text[at]` is a `*` that could be left out: a number (not a name's last digits)
    or `)` before it, and ⅈ, π, ⅇ, `(` or `√` after it."""
    return (
        0 < at < len(text) - 1
        and text[at] == "*"
        and _ends_factor(text, at)
        and text[at + 1] in _IMPLIED_BEFORE
    )


def without_implied(text: str) -> str:
    """`text` (read by `plain`) with every `*` that could be left out left out."""
    text = plain(text)
    return "".join(char for at, char in enumerate(text) if not _implied(text, at))


def read_along(before: str, wanted: str) -> int | None:
    """How many of `wanted`'s characters (read by `plain`) the text before the cursor already
    has, or None when it has left the route. A bracket the line has and `wanted` does not is a
    template's own (a power is `x^(2)` on the line, `x^2` in a lesson) and is read past. A `×`
    that `wanted` has before ⅈ or π may be left out, and one it leaves out may be typed."""
    want, have = plain(wanted), plain(before)
    count = 0
    for at, char in enumerate(have):
        if count < len(want) and char == want[count]:
            count += 1
        elif _implied(want, count) and char == want[count + 1]:
            count += 2  # `2ⅈ` for `2*ⅈ`
        elif (
            char == "*"
            and 0 < count < len(want)
            and _ends_factor(want, count)
            and want[count] in _IMPLIED_BEFORE
            and have[at + 1 : at + 2] in ("", want[count])
        ):
            continue  # `2*ⅈ` for `2ⅈ`, or its `×` just typed
        elif char not in "()":
            return None
    return count


def _raw_rest(text: str, count: int) -> str:
    """`text` after its first `count` characters that are not spaces: what is still to type,
    spaces kept (`x+y=5 and x-y=1` needs them)."""
    seen = 0
    for index, char in enumerate(text):
        if seen == count:
            return text[index:]
        if not char.isspace():
            seen += 1
    return ""


def _drop_tail(text: str, count: int) -> str:
    """`text` without its last `count` characters that are not spaces."""
    end = len(text)
    while count and end:
        end -= 1
        if not text[end].isspace():
            count -= 1
    return text[:end]


def _same_box(field: Field, got: str, wanted: str) -> bool:
    """A dialog box holds what a lesson asks for: the same choice (by its value or its label),
    the same number or the same text."""
    if field.choices:
        labels = {value.casefold(): label.casefold() for value, label in field.choices}
        return got.casefold() == wanted.casefold() or labels.get(got.casefold()) == (
            wanted.casefold()
        )
    if plain(got) == plain(wanted):
        return True
    try:
        return _close(parse_window_value(got), parse_window_value(wanted))
    except ValueError:
        return False


def _marked(graphs: Graphs, wanted: list[float]) -> bool:
    """Whether Analyze Graph has marked the point `wanted` on the page."""
    for item in graphs.objects:
        found = graph_analyze.result(graphs, item)
        point = found.point if found is not None and found.line is None else None
        if point is not None and all(
            _close(a, b, _POINT_TOLERANCE) for a, b in zip(point, wanted, strict=True)
        ):
            return True
    return False


class DialogSession(Session):
    """The shared session, with a dialog's boxes done one at a time: a `Fill` is done once its
    box holds the step's text (the student's typing or Show me's), in the route's order, so the
    panel names the next box and Show me goes on to it. Back from part way through a dialog's
    boxes goes back past the dialog, to the step that opened it, as from its start."""

    def back(self) -> list[Act]:
        step = self.current
        if step is not None and all(isinstance(a, Fill) for a in step.do[: self.done_acts]):
            self.done_acts = 0
        return super().back()


def _dialog_start(step: Step) -> int:
    """Where a step's dialog acts (its boxes and OK) begin."""
    return next((n for n, act in enumerate(step.do) if _in_dialog(act)), 0)


def _in_dialog(act: Act) -> bool:
    """Whether `act` fills or closes a dialog (a slider's arrows are on the page)."""
    return isinstance(act, Fill) or (isinstance(act, Tap) and act.target not in PAGE_TAPS)


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the calculator."""

    def __init__(self, state: AppState, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.state = state
        self.session = DialogSession(lesson, self, mode)
        self.session.key_face = key_face
        self._binding = Binding("escape")  # the binding being judged
        self._verdict = Verdict.HARMLESS
        self._act: Act = Key("esc")
        self._showing: Act | None = None  # the act `perform` is doing
        self._filled: dict[str, str] = {}  # what Show me has put in the open dialog's boxes

    # -- the gate (AppState.run asks) ----------------------------------------------------------

    def _menu_open(self) -> bool:
        menu = self.state.menu
        return menu is not None and menu.open

    def allow(self, binding: Binding) -> bool:
        self._binding = binding
        self._act = self._showing or Key(key_name(binding))
        wanted = self.session.next_act
        if isinstance(wanted, Key) and HANDHELD.get(wanted.name) == binding:
            self._act = self._showing or wanted  # by any key that does it
        if wanted == Key("ctrl+tab") and binding == Binding("page_layout", "select"):
            # Ctrl+K marks the application in use, and pressed again goes to the next one
            if self.state.layout.mode is None:
                self._verdict = Verdict.HARMLESS
                return True
            self._act = wanted
        if isinstance(wanted, Menu) and binding == HANDHELD[menu_key(self.state, wanted.path)]:
            self._verdict = Verdict.HARMLESS  # the menu, opened (again) to choose from
            return True
        if wanted == Key("tab") and binding == HANDHELD["tab"] and self.nested():
            # Tab from an exponent typed in a box leaves the exponent first, as ▶ does; the
            # next Tab goes on to the next box (it took the step's Tab and left the route)
            self._verdict = Verdict.HARMLESS
            return True
        if isinstance(wanted, Type) and self._typing_list(binding):
            self._verdict = Verdict.HARMLESS  # a list to choose what types from (π▸, trig)
            return True
        cell = self.route_cell()
        if cell is not None and binding == Binding("sheet_tap", f"{cell[0]},{cell[1]}"):
            # a tap on the cell the step's arrows lead to: the same outcome by another way
            self._act = Tap(f"cell {letter(cell[0]).upper()}{cell[1]}")
            self._verdict = self.session.took_route(self._act)
            return True
        self._verdict = self.session.allow(self._act)
        return self._verdict is not Verdict.REFUSED

    def route_cell(self) -> tuple[int, int] | None:
        """The spreadsheet cell (column, row) the rest of the step's route moves the cursor to,
        when the rest is arrow keys on a Lists & Spreadsheet page that is not editing a cell
        ("Press ▶ twice": C1 from A1); None otherwise. Guide me only."""
        session, sheet = self.session, self.state.sheet
        step = session.current
        if (
            step is None
            or session.mode is not Mode.GUIDE
            or sheet is None
            or sheet.editing is not None
            or sheet.dialogs
            or sheet.mode is not None
            or self._menu_open()
        ):
            return None
        rest = step.do[session.done_acts :]
        if not rest or not all(isinstance(act, Key) and act.name in _ARROWS for act in rest):
            return None
        column, row = sheet.cursor
        for act in rest:
            assert isinstance(act, Key)
            across, down = _ARROWS[act.name]
            if down < 0 and row == NAME_ROW:
                return None  # up from a column's name selects the column: no cell
            column = min(max(column + across, 0), COLUMNS - 1)
            row = min(max(row + down, NAME_ROW), ROWS)
        return column, row

    def wrong_menu(self) -> bool:
        """Whether the student has opened a submenu off the step's menu path (2 Insert, when the
        step goes through 4 Statistics): the Next chip then names the key that goes back, and the
        gate's hint says so (Simon's tester, 2026-12-16). A menu another opens (Data &
        Statistics' Add X variable) starts a level of the path, so any open level whose name is
        not on the path is off it."""
        wanted, menu = self.session.next_act, self.state.menu
        if self.session.mode is not Mode.GUIDE or not isinstance(wanted, Menu):
            return False
        if menu is None or not menu.open:
            return False
        on_path = wanted.path[:-1]
        return any(level.item.label not in on_path for level in menu.levels[1:])

    def _typing_list(self, binding: Binding) -> bool:
        """Whether `binding` opens a list a typing step's text may be chosen from (the π▸ key's
        ⅈ, the trig key's sin): its items are judged when one is chosen (`choice`)."""
        return binding.action == "open_menu" and binding.arg in TYPING_LISTS

    def press(self) -> Press | None:
        """What Guide me points to in a typing step: the key for the next character still
        missing, or the list item that types it. None when the step's next act is not typing
        or the entry has left the route (then backspace glows)."""
        act = self.session.next_act
        if not isinstance(act, Type):
            return None
        after = self.after_cursor()
        if (program := self._program()) is not None:
            return self._code_press(program, act.text)
        have = self.typed_so_far(self.entry(), act.text, after)
        if have is None:
            return None
        want = plain(act.text)
        if _implied(want, have):
            have += 1  # a `×` that may be left out: the key after it, as the words say (`2ⅈ`)
        rest = _raw_rest(act.text, have)
        if rest[:1].isspace() and not self._split()[0].endswith(" "):
            return Press("space")  # a space the text needs (`Define f(x)`), which plain drops
        if on_lines(want)[have : have + 1] == NEW_LINE and self.state.can_add_row():
            return Press("return")
        return typing_press(self.state, want[have:], want[:have], after)

    def _code_press(self, program: ProgramPage, wanted: str) -> Press | None:
        """The key that brings the page of code nearer to the lesson's."""
        at = code_step(program.text, program.start, wanted)
        if isinstance(at, str):
            return Press(at)
        if at >= len(wanted):
            return None
        special = {"\n": "enter", " ": "space"}.get(wanted[at])
        return Press(special) if special else typing_press(self.state, wanted[at:], wanted[:at])

    def choice(self, binding: Binding) -> bool:
        """An item chosen from the open menu. The step's own item runs; in a typing step any
        item that types does; anything else does not run, and the step starts again."""
        session = self.session
        wanted = session.next_act
        if session.mode is Mode.TEST or session.finished:
            return True
        if isinstance(wanted, Menu) and binding == menu_leaf(self.state, wanted.path):
            self._act, self._verdict = wanted, Verdict.NEXT
            return True
        if isinstance(wanted, Menu) and binding in menu_openers(self.state, wanted.path):
            self._act, self._verdict = Key("menu"), Verdict.HARMLESS  # on to the next menu
            return True
        if isinstance(wanted, Type) and binding.action in _TYPING:
            return True
        if self._cassim_item(binding):  # SDD-17 section 6.1: Tutorials off, a view, Help...
            self._act, self._verdict = Key("cassim"), Verdict.HARMLESS
            return True
        session.allow(Menu(("another item",)))  # refused: sets the hint
        self._act, self._verdict = Key("esc"), Verdict.HARMLESS  # back to the step's start
        return False

    def _cassim_item(self, binding: Binding) -> bool:
        """Whether `binding` is an item of CASSim's own menu, which the gate never judges
        (Simon, 2026-12-05: Tutorials could not be turned off from the CASSim key in a lesson)."""
        menu = self.state.cassim_menu
        return menu is not None and any(
            item.action == binding.action and item.arg == binding.arg for item in menu().items
        )

    def ran(self, binding: Binding) -> None:
        self.session.acted(self._act, self._verdict)
        if self._verdict is not Verdict.REFUSED and self.wrong_menu():
            self._off_the_menu_path()

    def _off_the_menu_path(self) -> None:
        """A key took the student into a submenu off the step's path: the hint says to go back,
        and `on_act` hears of it as of a refused act, so the tucked tab says it too."""
        session, wanted = self.session, self.session.next_act
        assert isinstance(wanted, Menu)
        back = key_face("left")
        session.hint = (
            f"Not that menu: press [{back}] to go back, then choose "
            + literal(" ▸ ".join(wanted.path))
            + "."
        )
        if session.on_act is not None:
            session.on_act(self._act, Verdict.REFUSED)

    def latched(self) -> None:
        """[ctrl] or [shift] waits for the next key, so it is never refused; a hint left by a
        refused key goes (Simon, 2026-12-06: [ctrl] seemed refused at ctrl enter)."""
        self.session.hint = ""

    def settled(self) -> None:
        """A result has arrived, or the document changed without a key: see what is finished."""
        self.session.settled()

    # -- dialogs (AppState.finish_form asks) ---------------------------------------------------

    def _dialog_acts(self) -> list[Fill | Tap]:
        """The step's dialog acts still to do: its boxes and OK."""
        step = self.session.current
        if step is None:
            return []
        acts: list[Fill | Tap] = []
        for act in step.do[self.session.done_acts :]:
            if not _in_dialog(act):
                break
            assert isinstance(act, (Fill, Tap))
            acts.append(act)
        return acts

    def refuse_form(self, form: Form, values: dict[str, str]) -> str:
        """OK in a dialog goes ahead when every box holds what the step asks (a box the step
        does not name keeps the dialog's own value); else the hint names the first box to
        change. A dialog the step does not expect is not judged here: its menu item was."""
        session = self.session
        step = session.current
        if session.mode is Mode.TEST or step is None or not self._dialog_acts():
            return ""
        wanted = {form.field(act.field).name: act.text for act in step.do if isinstance(act, Fill)}
        for field in form.fields:
            want = wanted.get(field.name, field.default)
            if not _same_box(field, values.get(field.name, ""), want):
                session.hint = f"Put {literal(want)} in {literal(field.label)}."
                return session.hint
        session.hint = ""
        return ""

    def filled_form(self, form: Form) -> None:
        """The dialog's OK has done its work: the step's boxes and OK are done."""
        self._filled = {}
        if self.session.mode is Mode.TEST:
            return
        self.session.done_acts += len(self._dialog_acts())  # one act: the step may finish
        self.session.settled()

    def closed_form(self, form: Form) -> None:
        """A dialog the step was filling closed without OK: back to the start of the step that
        opened it (this one, or the one before when it was opened there), so the menu can be
        chosen again."""
        session = self.session
        self._filled = {}
        step = session.current
        if session.mode is Mode.TEST or step is None or not self._dialog_acts():
            return
        if _dialog_start(step) == 0 and session.step > 0:
            session.step -= 1
        session.done_acts, session.hint = 0, ""

    def changed_form(self, form: Form, values: dict[str, str]) -> None:
        """A box of the open dialog has a new value: the step's boxes that now hold their text,
        in the route's order, are done (so the panel and Show me go on to the next)."""
        session = self.session
        if session.mode is Mode.TEST:
            return
        while isinstance(act := session.next_act, Fill):
            field = next((f for f in form.fields if f.label == act.field), None)
            if field is None or not _same_box(field, values.get(field.name, ""), act.text):
                return
            session.done_acts += 1

    # -- the calculator, as the session sees it ------------------------------------------------

    def _calculator(self) -> Calculator | None:
        return calculator_of(self.state.document.current)

    def _program(self) -> ProgramPage | None:
        """The Program Editor page on show. Its text box is free: a page of code is written in any
        order, so it is judged whole."""
        return program_of(self.state.document.current)

    def _editor(self) -> Editor | None:
        """The entry line on show: the Calculator's, or the Graphs page's function entry."""
        calculator = self._calculator()
        if calculator is not None:
            return calculator.editor
        graphs = self.state.graphs
        if graphs is not None and graphs.functions:
            return graphs.functions[graphs.active_index].editing.editor
        return None

    def _field(self) -> tuple[Row, list[tuple[int, int]], int] | None:
        """The row a `Type` act builds, with the cursor's path and place in it: the entry line,
        or the box of a template (a derivative's, an integral's) the cursor is in."""
        editor = self._editor()
        if editor is None:
            return None
        path = editor.path
        if path:
            index, slot = path[0]
            node = editor.root[index]
            if isinstance(node, Template) and node.kind in _FIELDS:
                return node.slots[slot], path[1:], editor.pos
        return editor.root, path, editor.pos

    def nested(self) -> bool:
        """Whether the cursor is in a template inside what is typed (a power's exponent), so
        that going on with the line needs ▶ first."""
        field = self._field()
        return field is not None and bool(field[1])

    def leaves(self, char: str) -> bool:
        """Whether the cursor must come down out of an exponent (▶) before `char`, the typing
        step's next: it is up there and the exponent is whole. The lesson's text says where
        the exponent ends: after the bracketed group `^` takes (`2^(x+1)`, whose bracket the
        power's own stands for), or after a run of digits and letters (`x^2`)."""
        act = self.session.next_act
        if not char or not self.nested() or not isinstance(act, Type):
            return False
        want = plain(act.text)
        have = self.typed_so_far(self.entry(), act.text, self.after_cursor())
        caret = want.rfind("^", 0, have) if have is not None else -1
        if caret < 0:
            return not (char.isalnum() or char == ".")
        if want[caret + 1 : caret + 2] != "(":
            return not (char.isalnum() or char == ".")
        depth = 0
        for at in range(caret + 1, len(want)):
            depth += {"(": 1, ")": -1}.get(want[at], 0)
            if depth == 0:
                return have is not None and have >= at  # its `)` is the power's own
        return False

    def _split(self) -> tuple[str, str]:
        """The field's text before and after the cursor."""
        field = self._field()
        if field is None:
            return "", ""
        row, path, pos = field
        marked = copy.deepcopy(row)
        target = marked
        for index, slot in path:
            node = target[index]
            assert isinstance(node, Template)
            target = node.slots[slot]
        target.insert(pos, MARK)
        before, _, after = linear_text(marked).replace(NEW_LINE, ":").partition(MARK)
        return before, after

    def entry(self) -> str:
        """The field's text, with `:` for a new line: the two are the same to the engine, and a
        lesson takes either."""
        program = self._program()
        if program is not None:
            return program.text
        field = self._field()
        return linear_text(field[0]).replace(NEW_LINE, ":") if field is not None else ""

    def same_entry(self, got: str, wanted: str) -> bool:
        """The same text, or the same expression once both are read (`2x` and `2*x`)."""
        if "\n" in wanted:  # a Program Editor page, where how far in a line is counts
            return _code_lines(got) == _code_lines(wanted)
        if same_entry(got, wanted) or without_implied(got) == without_implied(wanted):
            return True
        if same_entry(got, as_typed(wanted)):  # a program with a power: it is no expression
            return True
        try:
            return normal_form(parse_expression(plain(got))) == normal_form(
                parse_expression(plain(wanted))
            )
        except TIError, RecursionError, LookupError, ValueError:
            return False

    def after_cursor(self) -> str:
        program = self._program()
        return self._split()[1] if program is None else program.text[program.start :]

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """How far along `wanted` the field is, reading past a template's own brackets; None
        when it has left the route or what is after the cursor is not the route's end."""
        if self._program() is not None:
            return len(plain(wanted))  # judged whole; `press` says which key is next
        if got != self.entry():
            return typed_so_far(got, wanted, after)
        before, tail = self._split()
        have = read_along(before, wanted)
        if have is None:
            return None
        rest, tail = plain(wanted)[have:], "".join(c for c in plain(tail) if c not in "()")
        if tail and not "".join(c for c in rest if c not in "()").endswith(tail):
            return None
        return have

    def perform(self, act: Act) -> None:
        """Do `act` as Show me and Back's replay do: through the gate, like the student's own.
        A menu item is chosen outright, a typing act types what the field still lacks, and a
        dialog's boxes are filled and its OK pressed. The page is brought up to date first, as
        it is before it is drawn (a Data & Statistics page learns the Problem's lists then)."""
        state = self.state
        state.prepare()
        if isinstance(act, Fill) or (isinstance(act, Tap) and act.target not in PAGE_TAPS):
            self._perform_dialog(act)
            return
        if isinstance(act, Tap):
            self._showing = act
        if isinstance(act, Menu):
            state.menu = None
            self._showing = act
        todo = bindings(act, state)
        if isinstance(act, Type):
            todo = self._typing(act.text)
        try:
            for binding in todo:
                state.run(binding)
        finally:
            self._showing = None
        program = self._program()
        if isinstance(act, Type) and program is not None:
            program.pushed = True  # the box did not type this, so it has to be shown it

    def _typing(self, text: str) -> list[Binding]:
        """The keys that bring the field to `text`: out of an exponent first, then what is
        still missing; from scratch if the field has left the route."""
        if self._program() is not None:
            return [Binding("box_text", text)]
        moves = 0
        while self.nested() and moves < len(text) + 8:  # bounded: each ▶ leaves one level
            self.state.run(Binding("right"))
            moves += 1
        before, after = self._split()
        have = read_along(before, text)
        if have is None or self.typed_so_far(self.entry(), text, after) is None:
            editor, field = self._editor(), self._field()
            assert editor is not None
            assert field is not None
            if field[0] is editor.root:
                return [Binding("clear"), Binding("insert_linear", on_lines(text))]
            return [Binding("backspace")] * len(field[0]) + [Binding("insert_linear", text)]
        rest = _raw_rest(text, have)
        if before.endswith(" "):
            rest = rest.lstrip()
        tail = plain(after)  # a bracket the menu pasted stays: `)` is not typed again
        if tail and plain(rest).endswith(tail):
            rest = _drop_tail(rest, len(tail))
        whole = on_lines(text[: len(text) - len(rest)] + rest) if text.endswith(rest) else ""
        return [Binding("insert_linear", whole[-len(rest) :] if whole else rest)] if rest else []

    def _perform_dialog(self, act: Fill | Tap) -> None:
        form = self.state.form
        if form is None:
            msg = f"no dialog is open for {act!r}"
            raise LookupError(msg)
        if isinstance(act, Fill):
            field = form.field(act.field)
            value = act.text
            for choice, label in field.choices:
                if act.text.casefold() in (choice.casefold(), label.casefold()):
                    value = choice
            self._filled[field.name] = value
            if form.show is not None:
                form.show(field.name, value)  # an on-screen dialog reports it (changed_form)
            # The box is done, so Show me goes on to the next (it repeated this one for ever:
            # "stuck after the first number", Simon 2026-12-05)
            self.changed_form(form, {**form.defaults(), **self._filled})
            return
        if act.target != "OK":
            msg = f"the {form.title} dialog has no button {act.target!r}"
            raise LookupError(msg)
        if form.press is not None:
            form.press()
            return
        problems = self.state.finish_form({**form.defaults(), **self._filled})
        if problems:
            raise ValueError("; ".join(problems))

    def result(self) -> str | None:
        calculator = self._calculator()
        if calculator is None or calculator.pending is not None:
            return None
        return calculator.history[-1].result.text if calculator.history else ""

    def same_value(self, got: str, expected: str) -> bool:
        """The engine writes a value one way, so the texts are compared, spaces aside; the
        lessons' tests prove each expected text against the engine."""
        return "".join(got.split()) == "".join(expected.split())

    def holds(self, check: str) -> bool:
        """Checks on what the document shows, joined by ` & `: `ans=text` (the last result),
        `history=n` (the page has n lines), `setting:name=value` (a Document Setting),
        `form=Title` (that dialog is open), `graph:f1` (f1 is drawn), `window=xmin,xmax,ymin,
        ymax`, `point=(x,y)` (Analyze Graph has marked it), `table=start,step` (the
        function table shows), `slider:v=value` (the Graphs page's slider for v), `page=kind`
        (the page on show: `spreadsheet`, `statistics`, ...), `cell:D3=text` (a Lists &
        Spreadsheet cell shows this text) and, on a Data & Statistics page, `plot:x=list`,
        `program=name` (the Program Editor page on show is stored, as name),
        `plot:y=list`, `plot:type=Box Plot` and `plot:regression=LinRegMx`. A variable's
        value is not asked for: in the browser the engine answers later, in another worker."""
        return all(self._holds(part.strip()) for part in check.split(" & "))

    def _holds(self, check: str) -> bool:  # noqa: PLR0911 (one return per check)
        name, _, value = check.partition("=")
        graphs = self.state.graphs
        if name == "ans":
            return self.same_value(self.result() or "", value)
        if name == "history":
            calculator = self._calculator()
            return calculator is not None and len(calculator.history) == int(value)
        if name.startswith("setting:"):
            return str(getattr(self.state.document.settings, name[8:])) == value
        if name == "form":
            return self.state.form is not None and self.state.form.title == value
        if name.startswith("graph:"):
            found = [f for f in graphs.functions if f.name == name[6:]] if graphs else []
            if not found or not found[0].visible:
                return False
            return found[0].compiled is not None or (found[0].kind != "function" and found[0].drawn)
        if name == "window" and graphs is not None:
            window = graphs.window
            have = (window.x_min, window.x_max, window.y_min, window.y_max)
            return all(_close(a, b) for a, b in zip(have, _numbers(value), strict=True))
        if name == "point" and graphs is not None:
            return _marked(graphs, _numbers(value))
        if name == "table" and graphs is not None:
            table = graphs.table
            if table is None or not value:
                return table is not None
            start, step = _numbers(value)
            return _close(table.start, start) and _close(table.step, step)
        if name.partition(":")[0] == "trace":
            return self._holds_in_trace(name[6:], value)
        if name in ("window", "point", "table"):
            return False  # not a Graphs page
        return self._holds_on_page(name, value)

    def _holds_in_trace(self, variable: str, value: str) -> bool:
        """`trace` alone: a trace is open; `trace=closed`: none is. `trace=n`: n of its rows are
        shown. `trace:v=152.`: v holds that there. A lesson checks where the
        student is, by whatever button or key."""
        calculator = self._calculator()
        trace = None if calculator is None else calculator.trace
        if trace is None or not (variable or value):
            return trace is not None or (value == "closed" and not variable)
        if value == "closed":
            return False
        if variable:
            return self.same_value(trace.value(variable), value)
        return trace.cursor == int(value)

    def _holds_on_page(self, name: str, value: str) -> bool:  # noqa: PLR0911 (as above)
        """The checks on sliders, the page on show, a sheet's cells and a statistics plot."""
        graphs, kind, _, detail = self.state.graphs, *name.partition(":")
        if kind == "slider":
            slider = graph_sliders.find(graphs, detail) if graphs is not None else None
            return slider is not None and _close(slider.value, parse_window_value(value))
        if kind == "program":
            program = self._program()
            return program is not None and program.is_stored and program.name == value
        if kind == "page":
            return str(self.state.document.current.kind) == value
        if kind == "cell":
            sheet, where = self.state.sheet, refs.address(detail.lower())
            if sheet is None or where is None:
                return False
            shown = sheet.view.get((where.column, where.row))
            return shown is not None and "".join(shown.text.split()) == "".join(value.split())
        if kind == "plot":
            statistics = self.state.statistics
            if statistics is None:
                return False
            have = {
                "x": statistics.x_name,
                "y": statistics.y_name,
                "type": statistics.plot_type.value,
                "regression": statistics.regression,
            }.get(detail)
            return have is not None and have.casefold() == value.casefold()
        msg = f"no check named {name!r}"
        raise LookupError(msg)

    def harmless(self, act: Act) -> bool:
        return (
            self._menu_open()
            or self._binding.action in _HARMLESS
            or self._binding == _CASSIM_MENU  # CASSim's own menu is outside the gate
            or self._bound_tap()
            or self._slider_move()
            or self._trace_move()
            or self._over_closer()
            or (self._program() is not None and self._binding.action in _TYPING | _BOX)
        )

    def _over_closer(self) -> bool:
        """A closing bracket typed over the one the line already has after the cursor (the
        pair of a typed `(`, which the editor steps over): it changes nothing, and refusing it
        after `f1(6` said "try enter" (Pixel 6, 2026-12-17, Fit a line to two lists)."""
        binding = self._binding
        return (
            binding.action == "insert"
            and binding.arg in (")", "]", "}")
            and plain(self.after_cursor()).startswith(binding.arg)
        )

    def _slider_move(self) -> bool:
        """A slider dragged, stepped or typed over: free, as typing is, since the step's check
        reads the value it comes to by whatever route."""
        binding, graphs = self._binding, self.state.graphs
        if graphs is not None and graph_slider_edit.takes(graphs, binding):
            # but Enter on a slider that is only selected is a key like any other
            focus = graphs.slider_focus
            return binding.action != "enter" or (focus is not None and bool(focus.part))
        return binding.action == "graphs" and binding.arg.startswith(
            ("slider_value:", "slider_step:", "slider_select:")
        )

    def _trace_move(self) -> bool:
        """Stepping through a trace: free, as a slider is, by its buttons, slider or keys."""
        calculator = self._calculator()
        if calculator is None or calculator.trace is None:
            return False
        return calculator.traces(self._binding)

    def _bound_tap(self) -> bool:
        """A click or tap on the graph while Analyze Graph asks for a bound: another way to
        the same point as typing it, which the step's check judges (Simon, 2026-12-05)."""
        binding, graphs = self._binding, self.state.graphs
        return (
            binding.action == "graphs"
            and binding.arg.startswith("tap:")
            and graphs is not None
            and graphs.tools.tool is graph_tools.Tool.ANALYZE
        )

    def types(self, act: Act) -> bool:
        """An edit of the entry line. Undo ([ctrl] then [esc], or ctrl Z) takes back one typing step
        (emulator run 8, R8-FU-6) and is an edit while there is typing on the line; on an empty
        line it would take back an earlier step's answer, so it is refused there."""
        action = self._binding.action
        if action == "undo":
            return bool(self.entry())
        new_line = self._binding == Binding("select", "return") or action == "grid_add"
        return action in _TYPING or action == "redo" or new_line


# ---- the lessons --------------------------------------------------------------------------------

# The lessons are data in the tutorial file format (decision 0050), in this package's
# `lessons.json`, in the order the picker lists them; an imported tutorial is read the same way.
DEVICE_ID = "nspire"  # the device a tutorial file for this app names
LESSONS: tuple[Lesson, ...] = load_builtin(
    (Path(__file__).parent / "lessons.json").read_text(encoding="utf-8"), DEVICE_ID
)
_BY_ID = {lesson.id: lesson for lesson in LESSONS}

FIRST_CALCULATION = _BY_ID["first-calculation"]
LAST_ANSWER = _BY_ID["last-answer"]
STORE_A_VALUE = _BY_ID["store-a-value"]
SOLVE_FROM_THE_MENU = _BY_ID["solve-from-the-menu"]
SET_UP = _BY_ID["set-up"]
FIX_A_MISTAKE = _BY_ID["fix-a-mistake"]
SOLVE_AN_EQUATION = _BY_ID["solve-equation"]
DEFINE_A_FUNCTION = _BY_ID["define-function"]
EXPAND_AND_FACTORISE = _BY_ID["expand-factorise"]
DIFFERENTIATE = _BY_ID["differentiate"]
DEFINITE_INTEGRAL = _BY_ID["definite-integral"]
GRAPH_AND_WINDOW = _BY_ID["graph-window"]
TURNING_POINT = _BY_ID["turning-point"]
WHERE_GRAPHS_MEET = _BY_ID["graphs-meet"]
TABLE_OF_VALUES = _BY_ID["table-of-values"]
DISTRIBUTIONS = _BY_ID["normal-binomial"]
SIMULTANEOUS = _BY_ID["simultaneous"]
COMPLEX_SOLUTIONS = _BY_ID["complex-solutions"]


# ---- the checker's view of the Nspire (decision 0050) -------------------------------------------

# The named checks `LessonRun.holds` answers: `name=value`, or `setting:field=value` and
# `graph:f1` with the name after the colon
CHECKS = ("ans", "history", "form", "window", "point", "table", "page", "trace", "program")
CHECKS_WITH_NAME = ("setting", "graph", "slider", "cell", "plot", "trace")
CHECK_JOIN = " & "


def _state(course: str, page: str) -> AppState:
    """A fresh app state on a document that starts with `page`, for its menus alone (no Flet:
    `AppState` is the app's model, not its view). Its sessions never do maths, so the checker
    loads no engine: in the browser the engine is in another worker."""
    from cassim.devices.nspire.ui.state import AppState  # noqa: PLC0415 (the view model loads late)

    state = AppState(sessions=lambda settings: RemoteSession(0, settings))
    state.replace_document(start_document(state, Start(course, (page,))))
    return state


def _key_problem(name: str) -> str:
    if name in HANDHELD or len(name) == 1:
        return ""
    return f"Noether's keypad has no key {name!r}"


def _menu_problem(path: tuple[str, ...], start: Start) -> str:
    """ "" when `path` names an item in the menus of one of the lesson's pages. A Data &
    Statistics page's menus follow the lists it plots (Plot type, Add X variable), which the
    checker cannot see without an engine: there the first label is checked, and the rest when
    the route is played (the tests play every built-in lesson)."""
    problem = f"no menu has {path[0]!r}" if path else "a menu path is empty"
    for page in start.pages:
        if page not in set(PageKind):
            continue
        state = _state(start.course, page)
        graphs = state.graphs
        walks: list[Callable[[], object]] = [
            functools.partial(_walk_from, FILL_PANE, path),  # an empty pane's own menu
            functools.partial(_walk, state, path),
        ]
        if graphs is not None:  # the menu while the function table has the focus
            walks.append(functools.partial(_walk_from, graph_table.menu(graphs), path))
        if page == PageKind.STATISTICS:
            walks.append(functools.partial(_walk, state, path[:1]))
        for walk in walks:
            try:
                walk()
            except LookupError as error:
                problem = str(error)
            else:
                return ""
    return problem


def _check_problem(check: str) -> str:
    """ "" when every part of a check is one `LessonRun.holds` answers."""
    from dataclasses import fields  # noqa: PLC0415

    from cassim.core.settings import Settings  # noqa: PLC0415

    settings = {field.name for field in fields(Settings)}
    for part in check.split(CHECK_JOIN):
        name, _, value = part.strip().partition("=")
        kind, colon, detail = name.partition(":")
        if colon and kind == "setting" and detail in settings and value:
            continue
        if colon and kind in ("graph", "slider", "cell") and detail and (value or kind == "graph"):
            if kind == "cell" and refs.address(detail.lower()) is None:
                return f"'cell' takes a cell such as D3, not {detail!r}"
            continue
        if colon and kind == "plot" and detail in _PLOT_PARTS and value:
            continue
        if colon and kind == "trace" and detail and value:
            continue
        if not colon and name in CHECKS and (value or name in ("table", "trace")):
            counted = value.isdigit() or (name == "trace" and value in ("", "closed"))
            if name in ("history", "trace") and not counted:
                return f"{name!r} takes a whole number of lines, not {value!r}"
            problem = _numbers_problem(name, value)
            if problem:
                return problem
            continue
        known = ", ".join([*CHECKS, *(f"{name}:<name>" for name in CHECKS_WITH_NAME)])
        return f"there is no check {part.strip()!r} (checks are {known}, joined by '&')"
    return ""


_PLOT_PARTS = ("x", "y", "type", "regression")  # what `plot:` asks of a statistics plot

# how many numbers these checks take: `window=-5,5,-5,5`, `point=(2,-9)`, `table=0,1` (or none)
_NUMBERS = {"window": (4,), "point": (2,), "table": (0, 2)}


def _numbers_problem(name: str, value: str) -> str:
    counts = _NUMBERS.get(name)
    if counts is None:
        return ""
    try:
        found = len(_numbers(value))
    except ValueError:
        found = -1
    if found not in counts:
        wanted = " or ".join(str(count) for count in counts)
        return f"'{name}' takes {wanted} numbers joined by ',', not {value!r}"
    return ""


def _data_problem(data: tuple[tuple[str, str], ...]) -> str:
    """`start.data` names the functions graphed, f1, f2, ... in order (Cauchy's are y1 ...), or
    the lists put in a Lists & Spreadsheet page's columns, each written `{2,4,5}`."""
    if all(value.strip().startswith("{") for _, value in data):
        for name, _ in data:
            if not name.isidentifier() or (name[:1] == "f" and name[1:].isdigit()):
                return f"a list a lesson starts with needs a plain name, not {name!r}"
        return ""
    for number, (name, _) in enumerate(data, 1):
        if name != f"f{number}":
            return f"the functions a lesson starts with are f1, f2, ... in order, not {name!r}"
    return ""


# the pages a lesson may start with
_LESSON_PAGES = (PageKind.CALCULATOR, PageKind.GRAPHS, PageKind.SPREADSHEET, PageKind.STATISTICS)

VOCABULARY = Vocabulary(
    app="Noether",
    key=_key_problem,
    menu=_menu_problem,
    check=_check_problem,
    pages=frozenset(kind.value for kind in _LESSON_PAGES),
    taps=frozenset({"OK", *PAGE_TAPS}),
    data=_data_problem,
)


def open_lesson(lesson: Lesson, mode: Mode = Mode.GUIDE) -> LessonRun:
    """`lesson` open on a fresh app state with its gate on, as Tutorials opens it, with no
    view: what the checker plays and the route-running tests drive."""
    from cassim.devices.nspire.ui.state import AppState  # noqa: PLC0415

    state = AppState()
    state.replace_document(start_document(state, lesson.start))
    run = LessonRun(state, lesson, mode)
    state.gate = run
    return run


def play(lesson: Lesson) -> str:
    """The lesson's route played on the local engine: "" when it is true, else the first fault."""
    return play_route(lesson, lambda mode: open_lesson(lesson, mode))


def check_tutorial(lessons: Sequence[Lesson], *, played: bool = False) -> list[str]:
    """What is wrong with `lessons` as Noether's (decision 0050): their names always, and with
    `played` their routes too."""
    return check(lessons, VOCABULARY, play if played else None)
