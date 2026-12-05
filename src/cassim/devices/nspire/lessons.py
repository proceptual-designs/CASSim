"""The Nspire's tutorial lessons, and the run of one on the app's state (SDD-17 section 8.1).

A lesson names keys by the keypad's own names (`menu`, `enter`, `ctrl+enter`) and menu items by
their labels; `LessonRun` turns the bindings that reach `AppState.run` into those acts, asks the
shared session about each, and answers the session's questions about the calculator.
"""

from __future__ import annotations

import copy
import math
from typing import TYPE_CHECKING

from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.core.settings import PRESETS
from cassim.device.editor import MARK, Template, linear_text
from cassim.device.editor_ast import normal_form
from cassim.device.keys import Binding
from cassim.device.lessons import (
    Act,
    Challenge,
    Did,
    Entry,
    Fill,
    Holds,
    Key,
    Lesson,
    Menu,
    Mode,
    Result,
    Session,
    Start,
    Step,
    Tap,
    Type,
    Verdict,
    literal,
    plain,
    same_entry,
    typed_so_far,
)
from cassim.device.templates import Kind
from cassim.devices.nspire.document import Document
from cassim.devices.nspire.keymap import HANDHELD
from cassim.devices.nspire.pages import PageKind, graph_analyze, graph_tools
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.graph.sampling import Window
from cassim.graph.zoom import parse_window_value

if TYPE_CHECKING:
    from cassim.device.editor import Editor, Row
    from cassim.device.menu import MenuItem
    from cassim.device.wizard import Field
    from cassim.devices.nspire.pages.calculator import Calculator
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


def key_name(binding: Binding) -> str:
    """The keypad's name for the key that does `binding` (the plain key before a ctrl or shift
    one), or the binding's own action when no key does it (a tap, a computer shortcut)."""
    names = [name for name, bound in HANDHELD.items() if bound == binding]
    if names:
        return min(names, key=lambda name: (name.count("+"), len(name)))
    if binding.action == "insert" and len(binding.arg) == 1:
        return binding.arg  # a digit or letter key types itself
    return f"{binding.action}:{binding.arg}" if binding.arg else binding.action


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
    item: MenuItem | None = state._menu_root(menu_key(state, path))
    found: list[tuple[int, MenuItem]] = []
    for label in path:
        items = item.items if item else ()
        index = next((i for i, x in enumerate(items) if x.label == label), None)
        if index is None:
            msg = f"no menu item {' ▸ '.join(path)!r} (at {label!r})"
            raise LookupError(msg)
        item = items[index]
        found.append((index, item))
    return found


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


def start_document(state: AppState, start: Start) -> Document:
    """The document a lesson begins in: the course's settings and its pages (the first is
    shown), with the functions `start.data` names already graphed on a Graphs page."""
    document = Document(settings=PRESETS[start.course], sessions=state.sessions)
    problem = document.problems[0]
    kinds = [PageKind(kind) for kind in start.pages]
    if kinds[0] is not PageKind.CALCULATOR:
        problem.pages[0] = problem.new_page(kinds[0])
    for kind in kinds[1:]:
        document.add_page(kind, remember=False)
    document.go(0, 0)
    graphs = graphs_of(problem.pages[0])
    if graphs is not None and start.window is not None:
        graphs.set_window(Window(*start.window))
    if graphs is not None and start.data:
        for name, expression in start.data:
            index = next(i for i, entry in enumerate(graphs.functions) if entry.name == name)
            graphs.submit(index, expression)
        graphs.active_index = len(graphs.functions) - 1
        graphs.entry_shown = False  # the graphs are drawn, as after Enter
    return document


def _numbers(text: str) -> list[float]:
    """The numbers in a check's value: `-2,6` or `(2,-9)`."""
    return [parse_window_value(part) for part in text.strip("()").split(",") if part.strip()]


def _close(a: float, b: float, tolerance: float = _TOLERANCE) -> bool:
    return math.isclose(a, b, rel_tol=tolerance, abs_tol=tolerance)


def read_along(before: str, wanted: str) -> int | None:
    """How many of `wanted`'s characters (read by `plain`) the text before the cursor already
    has, or None when it has left the route. A bracket the line has and `wanted` does not is a
    template's own (a power is `x^(2)` on the line, `x^2` in a lesson) and is read past."""
    want = plain(wanted)
    count = 0
    for char in plain(before):
        if count < len(want) and char == want[count]:
            count += 1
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
        point = found.point if found is not None else None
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
    return next((n for n, act in enumerate(step.do) if isinstance(act, (Fill, Tap))), 0)


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the calculator."""

    def __init__(self, state: AppState, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.state = state
        self.session = DialogSession(lesson, self, mode)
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
        if isinstance(wanted, Menu) and binding == HANDHELD[menu_key(self.state, wanted.path)]:
            self._verdict = Verdict.HARMLESS  # the menu, opened (again) to choose from
            return True
        self._verdict = self.session.allow(self._act)
        return self._verdict is not Verdict.REFUSED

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
            if not isinstance(act, (Fill, Tap)):
                break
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
        before, _, after = linear_text(marked).partition(MARK)
        return before, after

    def entry(self) -> str:
        field = self._field()
        return linear_text(field[0]) if field is not None else ""

    def same_entry(self, got: str, wanted: str) -> bool:
        """The same text, or the same expression once both are read (`2x` and `2*x`)."""
        if same_entry(got, wanted):
            return True
        try:
            return normal_form(parse_expression(plain(got))) == normal_form(
                parse_expression(plain(wanted))
            )
        except TIError, RecursionError, LookupError, ValueError:
            return False

    def after_cursor(self) -> str:
        return self._split()[1]

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        """How far along `wanted` the field is, reading past a template's own brackets; None
        when it has left the route or what is after the cursor is not the route's end."""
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
        dialog's boxes are filled and its OK pressed."""
        state = self.state
        if isinstance(act, (Fill, Tap)):
            self._perform_dialog(act)
            return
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

    def _typing(self, text: str) -> list[Binding]:
        """The keys that bring the field to `text`: out of an exponent first, then what is
        still missing; from scratch if the field has left the route."""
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
                return [Binding("clear"), Binding("insert_linear", text)]
            return [Binding("backspace")] * len(field[0]) + [Binding("insert_linear", text)]
        rest = _raw_rest(text, have)
        if before.endswith(" "):
            rest = rest.lstrip()
        tail = plain(after)  # a bracket the menu pasted stays: `)` is not typed again
        if tail and plain(rest).endswith(tail):
            rest = _drop_tail(rest, len(tail))
        return [Binding("insert_linear", rest)] if rest else []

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
        ymax`, `point=(x,y)` (Analyze Graph has marked it) and `table=start,step` (the
        function table shows). A variable's value is not asked for: in the browser the engine
        answers later, in another worker."""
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
            return bool(found) and found[0].compiled is not None and found[0].visible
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
        if name in ("window", "point", "table"):
            return False  # not a Graphs page
        msg = f"no check named {name!r}"
        raise LookupError(msg)

    def harmless(self, act: Act) -> bool:
        return (
            self._menu_open()
            or self._binding.action in _HARMLESS
            or self._binding == _CASSIM_MENU  # CASSim's own menu is outside the gate
            or self._bound_tap()
        )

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
        return action in _TYPING or action == "redo"


# ---- the lessons --------------------------------------------------------------------------------

_START = Start()  # Methods settings and a blank Calculator page
_CHECKED = "emulator 2026-12-04"  # nspire-tutorials-results.md, rows T1 to T6

FIRST_CALCULATION = Lesson(
    id="first-calculation",
    title="A first calculation",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Add two fractions, read the exact answer, then get its decimal form.",
    start=_START,
    checked=_CHECKED,
    steps=(
        Step(
            "Type 1/3+1/6 in the entry line.",
            (Type("1/3+1/6"),),
            Entry("1/3+1/6"),
            why="The [÷] key types a slash on one line; after [enter] the history draws the "
            "fractions stacked.",
        ),
        Step(
            "Press [enter].",
            (Key("enter"),),
            Result("1/2"),
            why="In Auto mode an exact entry gives an exact answer.",
            expect="1/2",
        ),
        Step(
            "Type 1/3+1/6 again.",
            (Type("1/3+1/6"),),
            Entry("1/3+1/6"),
            why="A wrong key? [ctrl] then [esc] undoes it; [del] deletes the key before the "
            "cursor.",
        ),
        Step(
            "Press [ctrl], then enter, for the decimal answer.",
            (Key("ctrl+enter"),),
            Result("0.5"),
            why="[ctrl] then [enter] (≈) gives a decimal whatever the mode.",
            expect="0.5",
        ),
    ),
    challenge=Challenge(
        "Work out 3/4 − 1/8 as an exact fraction.",
        "ans=5/8",
        answer=(Type("3/4-1/8"), Key("enter")),
    ),
)

LAST_ANSWER = Lesson(
    id="last-answer",
    title="Use the last answer",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Work out 12×15, then divide the answer by 9 without typing it again.",
    start=_START,
    checked=_CHECKED,
    steps=(
        Step("Type 12*15.", (Type("12*15"),), Entry("12*15")),
        Step("Press [enter].", (Key("enter"),), Result("180"), expect="180"),
        Step(
            "Press [÷]. On an empty line the calculator writes Ans in front.",
            (Key("div"),),
            Entry("Ans/"),
            why="An operator typed first on a line works on the last answer, Ans.",
        ),
        Step("Type 9.", (Type("Ans/9"),), Entry("Ans/9")),
        Step(
            "Press [enter].",
            (Key("enter"),),
            Result("20"),
            why="The history shows 180/9: Ans is replaced by the value it had.",
            expect="20",
        ),
    ),
    challenge=Challenge(
        "Work out 7×8, then subtract 6 from the answer. Use the last answer.",
        "ans=50",
        answer=(Type("7*8"), Key("enter"), Key("minus"), Type("Ans-6"), Key("enter")),
    ),
)

STORE_A_VALUE = Lesson(
    id="store-a-value",
    title="Store and use a value",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Store 5 as a, use it, then delete it.",
    start=_START,
    checked=_CHECKED,
    steps=(
        Step(
            "Type a:=5.",
            (Type("a:=5"),),
            Entry("a:=5"),
            why=":= ([ctrl], then the templates key [▦]) stores what is on its right in the "
            "name on its left.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("5"), expect="5"),
        Step("Type 2*a+1.", (Type("2*a+1"),), Entry("2*a+1")),
        Step("Press [enter].", (Key("enter"),), Result("11"), expect="11"),
        Step(
            "Press [menu], then choose Actions, then Delete variable.",
            (Key("menu"), Menu(("Actions", "Delete variable"))),
            Entry("DelVar "),
            why="A stored value stays until it is deleted, and changes later answers. The menu "
            "types DelVar and a space.",
        ),
        Step("Type a.", (Type("DelVar a"),), Entry("DelVar a")),
        Step("Press [enter].", (Key("enter"),), Result("Done"), expect="Done"),
    ),
    challenge=Challenge(
        "Store 12 as b, then work out b/4.",
        "ans=3",
        answer=(Type("b:=12"), Key("enter"), Type("b/4"), Key("enter")),
    ),
)

SOLVE_FROM_THE_MENU = Lesson(
    id="solve-from-the-menu",
    title="Find a command in the menu",
    category="Getting started",
    course=("methods", "specialist"),
    problem="Solve x + 5 = 2 with the Solve command from the menu.",
    start=_START,
    checked=_CHECKED,
    steps=(
        Step("Open the menu.", (Key("menu"),), Did()),
        Step(
            "Choose Algebra, then Solve.",
            (Menu(("Algebra", "Solve")),),
            Entry("solve()"),
            why="The menu types the command with both brackets and the cursor between them, "
            "so its spelling is right.",
        ),
        Step(
            "Type the equation, a comma and the variable: x+5=2,x",
            (Type("solve(x+5=2,x)"),),
            Entry("solve(x+5=2,x)"),
            why="A ) typed now steps over the bracket that is already there.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("x=-3"), expect="x=-3"),
    ),
    challenge=Challenge(
        "Solve 2x + 1 = 7 for x.",
        "ans=x=3",
        answer=(Type("solve(2*x+1=7,x)"), Key("enter")),
    ),
)

SET_UP = Lesson(
    id="set-up",
    title="Set up for your course",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Change the document from Degree and Approximate to Radian and Auto, and see what "
    "changes.",
    start=Start(course="general"),
    steps=(
        Step(
            "Type 1/3 and press [enter].",
            (Type("1/3"), Key("enter")),
            Result("0.33333333"),
            why="The status line at the top reads DEG APPROX REAL. In Approximate mode every "
            "answer is a decimal.",
            expect="0.33333333",
        ),
        Step(
            "Press [doc], then choose Settings & status, then Document settings.",
            (Key("doc"), Menu(("Settings & status", "Document settings…"))),
            Holds("form=Document settings"),
            why="The settings belong to the document, so they travel with it.",
        ),
        Step(
            "Set Angle to Radian and Calculation mode to Auto, then press OK.",
            (Fill("Angle", "Radian"), Fill("Calculation mode", "Auto"), Tap("OK")),
            Holds("setting:angle=radian & setting:calc=auto"),
            why="Methods and Specialist work in radians with exact answers. General keeps "
            "Degree and Approximate.",
            expect="RAD AUTO REAL",
        ),
        Step(
            "Type 1/3 and press [enter] again.",
            (Type("1/3"), Key("enter")),
            Result("1/3"),
            why="In Auto mode an exact entry gives an exact answer. The earlier line keeps its "
            "decimal.",
            expect="1/3",
        ),
    ),
    challenge=Challenge(
        "Set the document up for Specialist: Radian, Auto and Rectangular, so that complex "
        "answers are shown.",
        "setting:angle=radian & setting:calc=auto & setting:domain=rectangular",
        answer=(
            Key("doc"),
            Menu(("Settings & status", "Document settings…")),
            Fill("Angle", "Radian"),
            Fill("Calculation mode", "Auto"),
            Fill("Real or complex", "Rectangular"),
            Tap("OK"),
        ),
        hint="Real or complex is the third box.",
    ),
)

FIX_A_MISTAKE = Lesson(
    id="fix-a-mistake",
    title="Fix a mistake",
    category="Getting started",
    course=("methods", "specialist", "general"),
    problem="Work out 25×4, then change it to 25×8 without typing it all again.",
    start=_START,
    steps=(
        Step(
            "Type 25*4 and press [enter].",
            (Type("25*4"), Key("enter")),
            Result("100"),
            expect="100",
        ),
        Step(
            "Press [▲] twice, then [enter].",
            (Key("up"), Key("up"), Key("enter")),
            Entry("25*4"),
            why="The first [▲] picks the answer and the second the entry above it; [enter] copies "
            "the picked line down to the entry line.",
        ),
        Step(
            "Press [del] to delete the 4, then type 8.",
            (Type("25*8"),),
            Entry("25*8"),
            why="[del] deletes what is before the cursor. [◀] and [▶] move the cursor to a mistake "
            "further back.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("200"), expect="200"),
    ),
    challenge=Challenge(
        "Work out 12×7, then bring it down from the history and change it to 12×9.",
        "history=2 & ans=108",
        answer=(
            Type("12*7"),
            Key("enter"),
            Key("up"),
            Key("up"),
            Key("enter"),
            Key("del"),
            Type("12*9"),
            Key("enter"),
        ),
    ),
)

SOLVE_AN_EQUATION = Lesson(
    id="solve-equation",
    title="Solve an equation",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Solve x² − x − 6 = 0, then keep only the positive solution.",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Algebra, then Solve.",
            (Key("menu"), Menu(("Algebra", "Solve"))),
            Entry("solve()"),
        ),
        Step(
            "Type the equation, a comma and x: x^2-x-6=0,x",
            (Type("solve(x^2-x-6=0,x)"),),
            Entry("solve(x^2-x-6=0,x)"),
            why="After the 2 of the power, press [▶] to come back down before typing −x.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("x=-2 or x=3"), expect="x=-2 or x=3"),
        Step(
            "Press [▲] twice and [enter] to bring the entry down, then type |x>0 at its end.",
            (Key("up"), Key("up"), Key("enter"), Type("solve(x^2-x-6=0,x)|x>0")),
            Entry("solve(x^2-x-6=0,x)|x>0"),
            why="| ([ctrl] then [=], the last symbol) means 'such that': the condition after it "
            "restricts the domain.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("x=3"), expect="x=3"),
    ),
    challenge=Challenge(
        "Solve x² = 9 for x < 0.",
        "ans=x=-3",
        answer=(Type("solve(x^2=9,x)|x<0"), Key("enter")),
        hint="Put |x<0 after the closing bracket.",
    ),
)

DEFINE_A_FUNCTION = Lesson(
    id="define-function",
    title="Define a function and use it",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Define f(x) = x² − 3x, then work out f(2) and f(x + h).",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Actions, then Define.",
            (Key("menu"), Menu(("Actions", "Define"))),
            Entry("Define "),
        ),
        Step(
            "Type f(x)=x^2-3x and press [enter].",
            (Type("Define f(x)=x^2-3x"), Key("enter")),
            Result("Done"),
            why="Define keeps the rule under the name f until it is deleted. Press [▶] after "
            "the 2 of the power.",
            expect="Done",
        ),
        Step(
            "Type f(2) and press [enter].", (Type("f(2)"), Key("enter")), Result("-2"), expect="-2"
        ),
        Step(
            "Type f(x+h) and press [enter].",
            (Type("f(x+h)"), Key("enter")),
            Result("(h+x)^2-3*h-3*x"),
            why="A function takes an expression as readily as a number, as in first principles.",
            expect="(h+x)^2-3*h-3*x",
        ),
    ),
    challenge=Challenge(
        "Define g(x) = 2x + 1, then work out g(5).",
        "ans=11",
        answer=(Type("Define g(x)=2x+1"), Key("enter"), Type("g(5)"), Key("enter")),
    ),
)

EXPAND_AND_FACTORISE = Lesson(
    id="expand-factorise",
    title="Expand and factorise",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Expand (x + 2)(x − 5), then factorise x² − x − 6.",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Algebra, then Expand.",
            (Key("menu"), Menu(("Algebra", "Expand"))),
            Entry("expand()"),
        ),
        Step(
            "Type (x+2)(x-5) and press [enter].",
            (Type("expand((x+2)(x-5))"), Key("enter")),
            Result("x^2-3*x-10"),
            expect="x^2-3*x-10",
        ),
        Step(
            "Press [menu], then choose Algebra, then Factor.",
            (Key("menu"), Menu(("Algebra", "Factor"))),
            Entry("factor()"),
        ),
        Step(
            "Type x^2-x-6 and press [enter].",
            (Type("factor(x^2-x-6)"), Key("enter")),
            Result("(x-3)*(x+2)"),
            why="Factor works over the rationals. A quadratic with irrational roots comes back "
            "unchanged.",
            expect="(x-3)*(x+2)",
        ),
    ),
    challenge=Challenge(
        "Factorise x² + 5x + 6.",
        "ans=(x+2)*(x+3)",
        answer=(Type("factor(x^2+5x+6)"), Key("enter")),
    ),
)

DIFFERENTIATE = Lesson(
    id="differentiate",
    title="Differentiate and find a gradient",
    category="Calculus",
    course=("methods", "specialist"),
    problem="Differentiate x³ − 2x, then find the gradient at x = 2.",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Calculus, then Derivative.",
            (Key("menu"), Menu(("Calculus", "Derivative"))),
            why="The derivative template comes with the cursor in its small box, for the variable.",
        ),
        Step(
            "Type x, press [tab], then type x^3-2x.",
            (Type("x"), Key("tab"), Type("x^3-2x")),
            why="[tab] moves from one box of a template to the next.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("3*x^2-2"), expect="3*x^2-2"),
        Step(
            "Press [menu], then choose Calculus, then Derivative at a point.",
            (Key("menu"), Menu(("Calculus", "Derivative at a point…"))),
            Holds("form=Derivative at a point"),
        ),
        Step(
            "Put 2 in Value and press OK.",
            (Fill("Value", "2"), Tap("OK")),
            why="The variable is x already. The template comes back with |x=2 after it.",
        ),
        Step(
            "Type x^3-2x in the box and press [enter].",
            (Type("x^3-2x"), Key("enter")),
            Result("10"),
            why="The gradient of the curve at x = 2.",
            expect="10",
        ),
    ),
    challenge=Challenge(
        "Find the gradient of y = x² + 4x at x = 1.",
        "ans=6",
        answer=(Type("derivative(x^2+4x,x)|x=1"), Key("enter")),
    ),
)

DEFINITE_INTEGRAL = Lesson(
    id="definite-integral",
    title="A definite integral",
    category="Calculus",
    course=("methods", "specialist"),
    problem="Work out the integral of x(4 − x) from 0 to 4, exactly and as a decimal.",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Calculus, then Integral.",
            (Key("menu"), Menu(("Calculus", "Integral"))),
            why="The integral template comes with the cursor in the lower bound.",
        ),
        Step(
            "Type 0, [tab], 4, [tab], x*(4-x), [tab], x.",
            (
                Type("0"),
                Key("tab"),
                Type("4"),
                Key("tab"),
                Type("x*(4-x)"),
                Key("tab"),
                Type("x"),
            ),
            why="Type the × between x and the bracket: x(4−x) would be read as a function x.",
        ),
        Step("Press [enter].", (Key("enter"),), Result("32/3"), expect="32/3"),
        Step(
            "Press [▲] twice and [enter] to bring the integral down, then [ctrl] and [enter].",
            (Key("up"), Key("up"), Key("enter"), Key("ctrl+enter")),
            Result("10.666667"),
            why="[ctrl] then [enter] gives the decimal form of the same integral.",
            expect="10.666667",
        ),
    ),
    challenge=Challenge(
        "Work out the integral of 2x from 1 to 3.",
        "ans=8",
        answer=(
            Key("menu"),
            Menu(("Calculus", "Integral")),
            Type("1"),
            Key("tab"),
            Type("3"),
            Key("tab"),
            Type("2x"),
            Key("tab"),
            Type("x"),
            Key("enter"),
        ),
    ),
)

_GRAPHS = Start(pages=("graphs",))
# The window shows the turning point (2, -9) and the intercepts at -1, 5 and -5 (Simon,
# 2026-12-05: the standard window cut the minimum off)
_PARABOLA = Start(pages=("graphs",), data=(("f1", "x^2-4*x-5"),), window=(-4, 8, -12, 10))

GRAPH_AND_WINDOW = Lesson(
    id="graph-window",
    title="Graph a function and set the window",
    category="Graphs",
    course=("methods", "specialist"),
    problem="Graph y = x² − 4x − 5, then set the window to show its intercepts and turning point.",
    start=_GRAPHS,
    steps=(
        Step(
            "On the entry line f1(x)=, type x^2-4x-5 and press [enter].",
            (Type("x^2-4x-5"), Key("enter")),
            Holds("graph:f1"),
            why="After the 2 of the power, press [▶] to come back down. [enter] draws the graph "
            "and hides the entry line; [tab] brings it back.",
        ),
        Step(
            "Press [menu], then choose Window / zoom, then Window settings.",
            (Key("menu"), Menu(("Window / zoom", "Window Settings…"))),
            Holds("form=Window settings"),
        ),
        Step(
            "Set XMin to -4, XMax to 8, YMin to -12 and YMax to 10, then press OK.",
            (
                Fill("XMin", "-4"),
                Fill("XMax", "8"),
                Fill("YMin", "-12"),
                Fill("YMax", "10"),
                Tap("OK"),
            ),
            Holds("window=-4,8,-12,10"),
            why="The intercepts are at x = −1 and 5 and the turning point is at y = −9, so "
            "this window shows them all.",
        ),
    ),
    challenge=Challenge(
        "Graph y = 2x + 1 and set the window to x from −5 to 5 and y from −10 to 10.",
        "graph:f1 & window=-5,5,-10,10",
        answer=(
            Type("2x+1"),
            Key("enter"),
            Key("menu"),
            Menu(("Window / zoom", "Window Settings…")),
            Fill("XMin", "-5"),
            Fill("XMax", "5"),
            Fill("YMin", "-10"),
            Fill("YMax", "10"),
            Tap("OK"),
        ),
    ),
)

TURNING_POINT = Lesson(
    id="turning-point",
    title="Find a turning point and the intercepts",
    category="Graphs",
    course=("methods", "specialist"),
    problem="On the graph of y = x² − 4x − 5, find the turning point, an x-intercept and the "
    "y-intercept.",
    start=_PARABOLA,
    steps=(
        Step(
            "Press [menu], then choose Analyze graph, then Minimum.",
            (Key("menu"), Menu(("Analyze graph", "Minimum"))),
            why="The calculator asks for a lower bound and an upper bound that fence the "
            "turning point in.",
        ),
        Step(
            "Type 0 and press [enter], then type 4 and press [enter].",
            (Key("0"), Key("enter"), Key("4"), Key("enter")),
            Holds("point=(2,-9)"),
            why="The pointer works too: instead of typing, click or tap the graph once to the "
            "left of the turning point and once to its right.",
            expect="(2,-9)",
        ),
        Step(
            "Press [menu], then choose Analyze graph, then Zero.",
            (Key("menu"), Menu(("Analyze graph", "Zero"))),
        ),
        Step(
            "Type 4 and press [enter], then type 6 and press [enter].",
            (Key("4"), Key("enter"), Key("6"), Key("enter")),
            Holds("point=(5,0)"),
            why="Or click or tap the graph either side of the intercept.",
            expect="(5,0)",
        ),
        Step(
            "Press [menu], then choose Trace, then Graph trace.",
            (Key("menu"), Menu(("Trace", "Graph trace"))),
        ),
        Step(
            "Type 0 and press [enter], then press [enter] again.",
            (Key("0"), Key("enter"), Key("enter")),
            Holds("point=(0,-5)"),
            why="A typed x takes the trace there; the second [enter] leaves the point on the "
            "graph: the y-intercept.",
            expect="(0,-5)",
        ),
    ),
    challenge=Challenge(
        "Find the other x-intercept.",
        "point=(-1,0)",
        answer=(
            Key("menu"),
            Menu(("Analyze graph", "Zero")),
            Key("minus"),
            Key("2"),
            Key("enter"),
            Key("0"),
            Key("enter"),
        ),
        hint="Use Zero with bounds either side of it, such as −2 and 0.",
    ),
)

WHERE_GRAPHS_MEET = Lesson(
    id="graphs-meet",
    title="Where two graphs meet",
    category="Graphs",
    course=("methods", "specialist"),
    problem="Find where y = x² and y = x + 2 meet.",
    start=Start(pages=("graphs",), data=(("f1", "x^2"), ("f2", "x+2"))),
    steps=(
        Step(
            "Press [menu], then choose Analyze graph, then Intersection.",
            (Key("menu"), Menu(("Analyze graph", "Intersection"))),
            why="With two graphs on the page it takes both. With more, it asks which.",
        ),
        Step(
            "Type 0 and press [enter], then type 3 and press [enter].",
            (Key("0"), Key("enter"), Key("3"), Key("enter")),
            Holds("point=(2,4)"),
            expect="(2,4)",
        ),
        Step(
            "The tool stays on: type −2 and press [enter], then 0 and [enter].",
            (Key("minus"), Key("2"), Key("enter"), Key("0"), Key("enter")),
            Holds("point=(-1,1)"),
            why="[esc] puts the tool away.",
            expect="(-1,1)",
        ),
    ),
    challenge=Challenge(
        "Find the point where the graphs meet with x > 0.",
        "point=(2,4)",
        answer=(
            Key("menu"),
            Menu(("Analyze graph", "Intersection")),
            Key("1"),
            Key("enter"),
            Key("3"),
            Key("enter"),
        ),
    ),
)

TABLE_OF_VALUES = Lesson(
    id="table-of-values",
    title="A table of values",
    category="Graphs",
    course=("methods", "specialist"),
    problem="Show a table of y = x² − 4x − 5 from x = −2 in steps of 0.5.",
    start=_PARABOLA,
    steps=(
        Step(
            "Press [ctrl], then [T].",
            (Key("ctrl+t"),),
            Holds("table"),
            why="The table sits beside the graph: x from 0 in steps of 1, with f1's values.",
        ),
        Step(
            "Press [menu], then choose Table, then Edit table settings.",
            (Key("menu"), Menu(("Table", "Edit table settings…"))),
            Holds("form=Table"),
        ),
        Step(
            "Set Table start to -2 and Table step to 0.5, then press OK.",
            (Fill("Table start", "-2"), Fill("Table step", "0.5"), Tap("OK")),
            Holds("table=-2,0.5"),
            why="[▲] and [▼] move along the table; it goes on past the rows on show.",
        ),
    ),
    challenge=Challenge(
        "Show the table from x = 1 in steps of 0.25.",
        "table=1,0.25",
        answer=(
            Key("ctrl+t"),
            Key("menu"),
            Menu(("Table", "Edit table settings…")),
            Fill("Table start", "1"),
            Fill("Table step", "0.25"),
            Tap("OK"),
        ),
    ),
)

DISTRIBUTIONS = Lesson(
    id="normal-binomial",
    title="Normal and binomial probabilities",
    category="Probability",
    course=("methods", "specialist"),
    problem="Find Pr(−1 < Z < 1) for the standard normal, then Pr(X = 2) for X ~ Bi(10, 0.3).",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Probability, Distributions, Normal Cdf.",
            (Key("menu"), Menu(("Probability", "Distributions", "Normal Cdf…"))),
            Holds("form=Normal Cdf"),
            why="Cdf is for a range of values; Pdf is the height of the curve at one value.",
        ),
        Step(
            "Set Lower Bound to -1 and Upper Bound to 1, leave μ 0 and σ 1, then press OK.",
            (Fill("Lower Bound", "-1"), Fill("Upper Bound", "1"), Tap("OK")),
            Result("0.68268949"),
            why="The dialog types normCdf(-1,1,0,1) and works it out.",
            expect="0.68268949",
        ),
        Step(
            "Press [menu], then choose Probability, Distributions, Binomial Pdf.",
            (Key("menu"), Menu(("Probability", "Distributions", "Binomial Pdf…"))),
            Holds("form=Binomial Pdf"),
        ),
        Step(
            "Set n to 10, p to 0.3 and X Value to 2, then press OK.",
            (
                Fill("Num Trials, n", "10"),
                Fill("Prob Success, p", "0.3"),
                Fill("X Value (optional)", "2"),
                Tap("OK"),
            ),
            Result("0.23347444"),
            why="Pr(X = 2). Binomial Cdf gives Pr(a ≤ X ≤ b).",
            expect="0.23347444",
        ),
    ),
    challenge=Challenge(
        "Find Pr(X ≤ 2) for X ~ Bi(10, 0.3).",
        "ans=0.38278279",
        answer=(
            Key("menu"),
            Menu(("Probability", "Distributions", "Binomial Cdf…")),
            Fill("Num Trials, n", "10"),
            Fill("Prob Success, p", "0.3"),
            Fill("Upper Bound", "2"),
            Tap("OK"),
        ),
        hint="Binomial Cdf, from 0 to 2.",
    ),
)

SIMULTANEOUS = Lesson(
    id="simultaneous",
    title="Solve simultaneous equations",
    category="Algebra",
    course=("methods", "specialist"),
    problem="Solve x + y = 5 and x − y = 1 together.",
    start=_START,
    steps=(
        Step(
            "Press [menu], then choose Algebra, Solve system of equations, then Solve system "
            "of equations.",
            (
                Key("menu"),
                Menu(
                    (
                        "Algebra",
                        "Solve system of equations",
                        "Solve system of equations…",
                    )
                ),
            ),
            Holds("form=Solve a system of equations"),
        ),
        Step(
            "Two equations in x and y is what the dialog starts with: press OK.",
            (Tap("OK"),),
        ),
        Step(
            "Type x+y=5, press [tab], then type x-y=1.",
            (Type("x+y=5"), Key("tab"), Type("x-y=1")),
            why="[tab] moves to the next equation.",
        ),
        Step(
            "Press [enter].",
            (Key("enter"),),
            Result("x=3 and y=2"),
            why="Typing solve(x+y=5 and x-y=1,{x,y}) gives the same.",
            expect="x=3 and y=2",
        ),
    ),
    challenge=Challenge(
        "Solve 2x + y = 7 and x − y = 2.",
        "ans=x=3 and y=1",
        answer=(Type("solve(2x+y=7 and x-y=2,{x,y})"), Key("enter")),
    ),
)

COMPLEX_SOLUTIONS = Lesson(
    id="complex-solutions",
    title="Complex solutions",
    category="Algebra",
    course=("specialist",),
    problem="Solve z² + 2z + 5 = 0 over the complex numbers, then write 1 + i in polar form.",
    start=Start(course="specialist"),
    steps=(
        Step(
            "Type solve(z^2+2z+5=0,z) and press [enter].",
            (Type("solve(z^2+2z+5=0,z)"), Key("enter")),
            Result("false"),
            why="solve looks for real solutions only, and there are none.",
            expect="false",
        ),
        Step(
            "Press [menu], then choose Algebra, Complex, then Solve.",
            (Key("menu"), Menu(("Algebra", "Complex", "Solve"))),
            Entry("cSolve()"),
        ),
        Step(
            "Type z^2+2z+5=0,z and press [enter].",
            (Type("cSolve(z^2+2z+5=0,z)"), Key("enter")),
            Result("z=-1+2*ⅈ or z=-1-2*ⅈ"),
            why="cSolve gives the complex solutions too.",
            expect="z=-1+2*ⅈ or z=-1-2*ⅈ",
        ),
        Step(
            "Type 1+ⅈ, then press [menu] and choose Number, Complex number tools, Convert to "
            "polar.",
            (
                Type("1+ⅈ"),
                Key("menu"),
                Menu(("Number", "Complex number tools", "Convert to polar")),
            ),
            Entry("1+ⅈ▶Polar"),
            why="ⅈ is on the [π] key's list.",
        ),
        Step(
            "Press [enter].",
            (Key("enter"),),
            Result("ⅇ^(ⅈ*π/4)*√(2)"),
            why="In Radian mode the polar form is r·ⅇ^(ⅈθ): here r = √2 and θ = π/4.",
            expect="ⅇ^(ⅈ*π/4)*√(2)",
        ),
    ),
    challenge=Challenge(
        "Solve z² = −9 over the complex numbers.",
        "ans=z=3*ⅈ or z=-3*ⅈ",
        answer=(Type("cSolve(z^2=-9,z)"), Key("enter")),
    ),
)

LESSONS: tuple[Lesson, ...] = (
    SET_UP,
    FIRST_CALCULATION,
    FIX_A_MISTAKE,
    LAST_ANSWER,
    STORE_A_VALUE,
    SOLVE_FROM_THE_MENU,
    SOLVE_AN_EQUATION,
    DEFINE_A_FUNCTION,
    EXPAND_AND_FACTORISE,
    SIMULTANEOUS,
    COMPLEX_SOLUTIONS,
    DIFFERENTIATE,
    DEFINITE_INTEGRAL,
    GRAPH_AND_WINDOW,
    TURNING_POINT,
    WHERE_GRAPHS_MEET,
    TABLE_OF_VALUES,
    DISTRIBUTIONS,
)
