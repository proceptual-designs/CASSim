"""The Nspire's tutorial lessons, and the run of one on the app's state (SDD-17 section 8.1).

A lesson names keys by the keypad's own names (`menu`, `enter`, `ctrl+enter`) and menu items by
their labels; `LessonRun` turns the bindings that reach `AppState.run` into those acts, asks the
shared session about each, and answers the session's questions about the calculator.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.core.settings import PRESETS
from cassim.device.editor import linear_text
from cassim.device.editor_ast import normal_form
from cassim.device.keys import Binding
from cassim.device.lessons import (
    Act,
    Challenge,
    Did,
    Entry,
    Key,
    Lesson,
    Menu,
    Mode,
    Result,
    Session,
    Start,
    Step,
    Type,
    Verdict,
    plain,
    same_entry,
    typed_so_far,
)
from cassim.devices.nspire.document import Document
from cassim.devices.nspire.keymap import HANDHELD
from cassim.devices.nspire.pages.calculator import calculator_of

if TYPE_CHECKING:
    from cassim.device.menu import MenuItem
    from cassim.devices.nspire.pages.calculator import Calculator
    from cassim.devices.nspire.ui.state import AppState

# Bindings that type into or edit the entry line: a typing step lets them all through
_TYPING = frozenset(
    {"insert", "insert_linear", "backspace", "delete", "power", "accent", "paste", "clear"}
)
# Bindings that change nothing a lesson cares about: the caret, a selection, the clipboard
_HARMLESS = frozenset(
    {"left", "right", "up", "down", "home", "end", "caps", "copy", "select_all", "select_left"}
    | {"select_right", "select_to_end", "select_to_start", "select_word_left", "select_word_right"}
)
_MENU = "menu"  # the page's own menu, which a `Menu` act's labels are looked up in


def key_name(binding: Binding) -> str:
    """The keypad's name for the key that does `binding` (the plain key before a ctrl or shift
    one), or the binding's own action when no key does it (a tap, a computer shortcut)."""
    names = [name for name, bound in HANDHELD.items() if bound == binding]
    if names:
        return min(names, key=lambda name: (name.count("+"), len(name)))
    return f"{binding.action}:{binding.arg}" if binding.arg else binding.action


def bindings(act: Act, state: AppState) -> list[Binding]:
    """The bindings that do `act`: what Show me and Back's replay run."""
    match act:
        case Key(name):
            return [HANDHELD[name]]
        case Menu(path):
            return [menu_leaf(state, path)]
        case Type(text):
            return [Binding("insert_linear", text)]
        case _:
            msg = f"the Nspire has no way to do {act!r} yet"
            raise LookupError(msg)


def menu_leaf(state: AppState, path: tuple[str, ...]) -> Binding:
    """The binding of the menu item at `path` (its labels, from the page's menu down)."""
    item: MenuItem | None = state._menu_root(_MENU)
    for label in path:
        found = next((x for x in (item.items if item else ()) if x.label == label), None)
        if found is None:
            msg = f"no menu item {' ▸ '.join(path)!r} (at {label!r})"
            raise LookupError(msg)
        item = found
    if item is None or not item.action or not item.enabled:
        msg = f"{' ▸ '.join(path)!r} is not an item that can be chosen"
        raise LookupError(msg)
    return Binding(item.action, item.arg)


def menu_numbers(state: AppState, path: tuple[str, ...]) -> list[str]:
    """The keys that choose `path` once the menu is open (`3`, `1`), for the panel to show."""
    item: MenuItem | None = state._menu_root(_MENU)
    keys: list[str] = []
    for label in path:
        items = item.items if item else ()
        index = next(i for i, x in enumerate(items) if x.label == label)
        keys.append(items[index].key or str(index + 1))
        item = items[index]
    return keys


def start_document(state: AppState, start: Start) -> Document:
    """The document a lesson begins in: the course's settings and one blank Calculator page.
    (Prepared pages and data come with the lessons that need them.)"""
    return Document(settings=PRESETS[start.course], sessions=state.sessions)


class LessonRun:
    """One lesson open on the app: the app's gate, and the session's view of the calculator."""

    def __init__(self, state: AppState, lesson: Lesson, mode: Mode = Mode.GUIDE) -> None:
        self.state = state
        self.session = Session(lesson, self, mode)
        self._binding = Binding("escape")  # the binding being judged
        self._verdict = Verdict.HARMLESS
        self._act: Act = Key("esc")
        self._showing: Act | None = None  # the act `perform` is doing

    # -- the gate (AppState.run asks) ----------------------------------------------------------

    def _menu_open(self) -> bool:
        menu = self.state.menu
        return menu is not None and menu.open

    def allow(self, binding: Binding) -> bool:
        self._binding = binding
        self._act = self._showing or Key(key_name(binding))
        if isinstance(self.session.next_act, Menu) and binding == HANDHELD[_MENU]:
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
        session.allow(Menu(("another item",)))  # refused: sets the hint
        self._act, self._verdict = Key("esc"), Verdict.HARMLESS  # back to the step's start
        return False

    def ran(self, binding: Binding) -> None:
        self.session.acted(self._act, self._verdict)

    def settled(self) -> None:
        """A result has arrived, or the document changed without a key: see what is finished."""
        self.session.settled()

    # -- the calculator, as the session sees it ------------------------------------------------

    def _calculator(self) -> Calculator | None:
        return calculator_of(self.state.document.current)

    def entry(self) -> str:
        calculator = self._calculator()
        return linear_text(calculator.editor.root) if calculator is not None else ""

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
        calculator = self._calculator()
        if calculator is None or calculator.editor.path:
            return ""  # inside a template: no simple tail
        return linear_text(calculator.editor.root[calculator.editor.pos :])

    def typed_so_far(self, got: str, wanted: str, after: str) -> int | None:
        return typed_so_far(got, wanted, after)

    def perform(self, act: Act) -> None:
        """Do `act` as Show me and Back's replay do: through the gate, like the student's own.
        A menu item is chosen outright, and a typing act types what the entry still lacks."""
        state = self.state
        if isinstance(act, Menu):
            state.menu = None
            self._showing = act
        todo = bindings(act, state)
        if isinstance(act, Type):
            have = typed_so_far(self.entry(), act.text, self.after_cursor())
            wanted = plain(act.text)
            tail = len(plain(self.after_cursor()))
            if have is None:
                todo = [Binding("clear"), Binding("insert_linear", act.text)]
            else:
                todo = [Binding("insert_linear", wanted[have : len(wanted) - tail])]
        try:
            for binding in todo:
                state.run(binding)
        finally:
            self._showing = None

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
        """A check on what the document shows: `ans=text` (the last result), `history=n`
        (the page has n lines) or `setting:name=value` (a Document Setting). A variable's
        value is not asked for: in the browser the engine answers later, in another worker."""
        name, _, value = check.partition("=")
        if name == "ans":
            return self.same_value(self.result() or "", value)
        if name == "history":
            calculator = self._calculator()
            return calculator is not None and len(calculator.history) == int(value)
        if name.startswith("setting:"):
            return str(getattr(self.state.document.settings, name[8:])) == value
        msg = f"no check named {name!r}"
        raise LookupError(msg)

    def harmless(self, act: Act) -> bool:
        return self._menu_open() or self._binding.action in _HARMLESS

    def types(self, act: Act) -> bool:
        """An edit of the entry line. Undo (ctrl then esc, or ctrl Z) takes back one typing step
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
            why="The ÷ key types a slash on one line; after enter the history draws the "
            "fractions stacked.",
        ),
        Step(
            "Press enter.",
            (Key("enter"),),
            Result("1/2"),
            why="In Auto mode an exact entry gives an exact answer.",
            expect="1/2",
        ),
        Step(
            "Type 1/3+1/6 again.",
            (Type("1/3+1/6"),),
            Entry("1/3+1/6"),
            why="A wrong key? ctrl then esc undoes it; del deletes the key before the cursor.",
        ),
        Step(
            "Press ctrl, then enter, for the decimal answer.",
            (Key("ctrl+enter"),),
            Result("0.5"),
            why="ctrl enter (≈) gives a decimal whatever the mode.",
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
        Step("Press enter.", (Key("enter"),), Result("180"), expect="180"),
        Step(
            "Press ÷. On an empty line the calculator writes Ans in front.",
            (Key("div"),),
            Entry("Ans/"),
            why="An operator typed first on a line works on the last answer, Ans.",
        ),
        Step("Type 9.", (Type("Ans/9"),), Entry("Ans/9")),
        Step(
            "Press enter.",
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
            why=":= (ctrl, then the templates key) stores what is on its right in the name on "
            "its left.",
        ),
        Step("Press enter.", (Key("enter"),), Result("5"), expect="5"),
        Step("Type 2*a+1.", (Type("2*a+1"),), Entry("2*a+1")),
        Step("Press enter.", (Key("enter"),), Result("11"), expect="11"),
        Step(
            "Open the menu.",
            (Key("menu"),),
            Did(),
            why="A stored value stays until it is deleted, and changes later answers.",
        ),
        Step(
            "Choose Actions, then Delete variable.",
            (Menu(("Actions", "Delete variable")),),
            Entry("DelVar "),
            why="The menu types DelVar and a space.",
        ),
        Step("Type a.", (Type("DelVar a"),), Entry("DelVar a")),
        Step("Press enter.", (Key("enter"),), Result("Done"), expect="Done"),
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
        Step("Press enter.", (Key("enter"),), Result("x=-3"), expect="x=-3"),
    ),
    challenge=Challenge(
        "Solve 2x + 1 = 7 for x.",
        "ans=x=3",
        answer=(Type("solve(2*x+1=7,x)"), Key("enter")),
    ),
)

LESSONS: tuple[Lesson, ...] = (
    FIRST_CALCULATION,
    LAST_ANSWER,
    STORE_A_VALUE,
    SOLVE_FROM_THE_MENU,
)
