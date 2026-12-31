"""The app's state without Flet: a document, the display mode and the two keyboards."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Protocol

from cassim.app.cassim_menu import LOCK_MARK
from cassim.app.keyboard import key_name
from cassim.core.settings import (
    Angle,
    Ascii,
    Base,
    Calc,
    Case,
    CodeCalls,
    Domain,
    Settings,
    VectorFormat,
    updated,
)
from cassim.device.code_typing import INDENT, INDENTS
from cassim.device.editor import MARK
from cassim.device.engine import RemoteSession, local_session
from cassim.device.keys import Action, Binding, Keyboard, Keypad
from cassim.device.menu import MenuItem, MenuState
from cassim.device.profile import Profile
from cassim.device.screen_form import CALCULATE, CANCEL, ESCAPE, OK, ScreenForm
from cassim.device.sheet_link import link_for
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire import keymap as nspire
from cassim.devices.nspire import statistics_menus
from cassim.devices.nspire.document import Document as NspireDocument
from cassim.devices.nspire.document import PageKind
from cassim.devices.nspire.menus import (
    DOC_COLOR,
    RECALL_DEFINITION,
    call_paste,
    entry_context,
    history_context,
    notes_actions,
    notes_attributes,
    notes_context,
    program_context,
    todo,
)
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_axis,
    graph_context,
    graph_drag,
    graph_slider_edit,
    graph_sliders,
    graph_table,
    graph_tools,
)
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.graphs import (
    Graphs,
    GridStyle,
    graphs_of,
    list_text,
    span_wizard,
)
from cassim.devices.nspire.pages.notes import Notes
from cassim.devices.nspire.pages.program import (
    ProgramPage,
    as_define,
    code_in,
    find_wizard,
    line_wizard,
    new_wizard,
    open_wizard,
    program_menu,
    program_of,
    trace_wizard,
)
from cassim.devices.nspire.pages.spreadsheet import (
    NAME_ROW,
    SHEET_ACTIONS,
    Dialog,
    Spreadsheet,
    spreadsheet_of,
)
from cassim.devices.nspire.pages.statistics import REGRESSIONS, Statistics, statistics_of
from cassim.devices.nspire.pages.statistics_axis import key as statistics_axis_key
from cassim.devices.nspire.pages.statistics_axis import perform as statistics_axis_tap
from cassim.devices.nspire.pages.written import TextPage, WrittenPage, written_of
from cassim.devices.nspire.screen import Screen, render
from cassim.devices.nspire.statistics import counted_wizard
from cassim.devices.nspire.ui.page_layout import FILL, PageLayout
from cassim.doc.document import EMPTY, Document, Page
from cassim.graph.sampling import Window
from cassim.stats.plots import PlotType

if TYPE_CHECKING:
    from cassim.core.session import Session
    from cassim.devices.nspire.pages.calculator import Calculator

_MENU_ONLY = frozenset({"menu_pick", "menu_back", "menu_page", "select"})
RETURN = Binding("select", "return")  # the keypad's small ⏎ key
_PROGRAM_BEGUN = re.compile(r"\b(?:Func|Prgm)\b", re.IGNORECASE)
_GRAPH_GESTURE_FIELDS = 5
# The physical keyboard's ctrl with Backspace or Delete acts by word while something is being
# typed, and does nothing otherwise. (ctrl with an arrow always changes page: the keymap.)
_WORD_KEYS: dict[str, Action | None] = {
    "delete_word_left": None,
    "delete_word_right": None,
}
_GRAPH_EDITOR_ACTIONS = frozenset(
    {
        "accent", "backspace", "clear", "copy", "cut", "delete", "down", "end", "escape",
        "grid_add", "home", "home_key", "insert", "insert_linear", "left", "paste", "power",
        "right", "select_all", "select_cells", "select_left", "select_right", "select_to_end",
        "select_to_start", "select_word_left", "select_word_right", "shift_tab", "tab",
        "template", "up", "word_left", "word_right",
    }
)  # fmt: skip
# With a Graphs page's entry line hidden: what brings it back, and what then does nothing
_GRAPH_ENTRY_OPENERS = frozenset(
    {"goto", "tab", "graphs_select", "insert", "insert_linear", "template", "power", "paste"}
)
_GRAPH_ENTRY_ONLY = (_GRAPH_EDITOR_ACTIONS | {"up", "down", "place", "extend"}) - {"copy"}
# Keys the page sorter passes on: they act on the document or open a menu, never on a page.
_SORTER_PASSES = frozenset(
    {
        "add_page",
        "add_problem",
        "move_page",
        "move_problem",
        "undo_pages",
        "redo_pages",
        "delete_page",
        "new_document",
        "dialog",
    }
)
SORTER = "page_sorter"  # the sorter's name as a `dialog` action (ctrl+up, Doc > View)
COMPUTER_COLUMNS = ("sidebar", "workspace", "keypad")
COMPUTER_MIN_SIDEBAR = 300
COMPUTER_MAX_SIDEBAR = 420


class Mode(StrEnum):
    """The views (SDD-15 section 8.1): Handheld is the device in one column, the keypad under the
    screen; Tablet puts the keypad beside it; Computer has the sidebar and the workspace."""

    HANDHELD = "handheld"
    TABLET = "tablet"
    COMPUTER = "computer"

    @property
    def device(self) -> bool:
        """The device as it looks, screen and keypad: Handheld or Tablet."""
        return self is not Mode.COMPUTER


AUTO_VIEW = "auto"  # Settings' Start in: by the window's size


def _start_view(data: dict[str, object]) -> Mode | None:
    """The saved Start in. A `start_view` is the setting itself; an older save has only
    `start_mode`, whose computer was the default written with every other setting, so it counts
    as not chosen; Tablet or Handheld there was a choice."""
    if "start_view" in data:
        value = data["start_view"]
        return Mode(value) if isinstance(value, str) and value in tuple(Mode) else None
    value = data.get("start_mode")
    if isinstance(value, str) and value in (Mode.TABLET, Mode.HANDHELD):
        return Mode(value)
    return None


@dataclass
class System:
    """System Settings: how the app looks, apart from the document (FR-DOC-002)."""

    # The view Settings' Start in chose; None: by the window's size, Tablet on a large window
    # and Handheld on a phone (Simon, 2026-12-05: Computer view only when chosen)
    start_mode: Mode | None = None
    math_size: int = 20  # LaTeX size in the entry and history
    computer_keypad: bool = False  # Computer mode shows the keypad beside the screen
    touchpad_pointer: bool = False  # the centre key steers as a touchpad, not a joystick
    code_indent: int = INDENT  # the spaces a block goes in by on a page of code
    drag_graphs: bool = True  # a drag on a Graphs page's curve rewrites its function
    computer_column_order: list[str] = field(default_factory=lambda: list(COMPUTER_COLUMNS))
    computer_sidebar_width: float = COMPUTER_MIN_SIDEBAR
    computer_keypad_width: float = 320.0
    # Computer view: a header on each column, to drag it by, and the bars' arrows and resize
    # buttons as buttons that Tab reaches (one setting, Simon 2026-12-05)
    computer_column_headers: bool = False
    keypad_first: bool = False  # Tablet: the keypad left of the screen
    zoom: float = 1.0  # everything larger or smaller than the fitted size
    letters: str = ""  # keypad letter layout, a name in `Profile.keypads` ("" is the default)
    # The colour theme is shared by every app: `Shell.appearance` (SDD-15 section 7).

    def dumps(self) -> str:
        data = asdict(self)
        # `start_view`, not `start_mode`: a saved `start_mode` of computer was the old default,
        # written with any other setting, so it cannot tell a choice of Computer view
        del data["start_mode"]
        data["start_view"] = self.start_mode.value if self.start_mode else None
        return json.dumps(data)

    @classmethod
    def loads(cls, text: str) -> System:
        """Saved settings; anything unreadable or out of range falls back to the default."""
        system = cls()
        try:
            data = json.loads(text)
            system.start_mode = _start_view(data)
            size = data["math_size"]
            system.math_size = size if size in MATH_SIZES.values() else system.math_size
            system.computer_keypad = data.get("computer_keypad") is True
            system.touchpad_pointer = data.get("touchpad_pointer") is True
            system.drag_graphs = data.get("drag_graphs") is not False
            indent = data.get("code_indent")
            system.code_indent = indent if indent in INDENTS else INDENT
            # either of the two settings this one replaced turns it on
            system.computer_column_headers = any(
                data.get(name) is True
                for name in ("computer_column_headers", "computer_column_controls")
            )
            system.keypad_first = data.get("keypad_first") is True
            order = data.get("computer_column_order")
            if (
                isinstance(order, list)
                and len(order) == len(COMPUTER_COLUMNS)
                and all(isinstance(item, str) for item in order)
                and set(order) == set(COMPUTER_COLUMNS)
            ):
                system.computer_column_order = list(order)
            for name, low, high in (
                ("computer_sidebar_width", 160.0, COMPUTER_MAX_SIDEBAR),
                ("computer_keypad_width", 240.0, 500.0),
            ):
                value = data.get(name)
                ok = isinstance(value, int | float) and not isinstance(value, bool)
                if ok and low <= value <= high:
                    if name == "computer_sidebar_width":
                        value = max(value, COMPUTER_MIN_SIDEBAR)
                    setattr(system, name, float(value))
            value = data.get("zoom")
            ok = isinstance(value, int | float) and not isinstance(value, bool)
            if ok and 0.5 <= value <= 2.0:  # noqa: PLR2004 (the zoom's range)
                system.zoom = float(value)
            letters = data.get("letters", "")
            system.letters = letters if isinstance(letters, str) else ""
        except ValueError, KeyError, TypeError, AttributeError:
            return cls()
        return system


MATH_SIZES = {"Small": 16, "Normal": 20, "Large": 26}


def statistics_shade(page: Page) -> object:
    """The shaded test a Data & Statistics page was made to show, if it was."""
    model = statistics_of(page)
    return model.shade if model is not None else None


# The sheet's Menu and context menus, which grey items by what is selected (sheet5).
SHEET_MENUS = frozenset({"menu_sheet", "sheet_cell", "sheet_block", "sheet_name", "sheet_column"})


def _graphs_actions_menu() -> MenuItem:
    """Menu > 1 Actions on a Graphs page, numbered as on the device (emulator run 7, R7-B8)."""

    def tool(label: str, name: str, key: str) -> MenuItem:
        return MenuItem(label, "graphs", f"tool:{name}", key=key)

    return MenuItem(
        "Actions",
        key="1",
        items=(
            MenuItem("Pointer", "graphs", "escape", key="1"),
            MenuItem(
                "Select",
                key="2",
                items=(
                    tool("Region", "region", "1"),
                    MenuItem("Image", key="2", enabled=False),
                    MenuItem("Grid", key="3", enabled=False),
                ),
            ),
            tool("Hide/show", "hide_show", "3"),
            tool("Attributes", "attributes", "4"),
            tool("Set conditions", "conditions", "5"),
            MenuItem("Delete all", "graphs", "ask:delete_all", key="6"),
            tool("Text", "text", "7"),
            tool("Coordinates and equations", "coordinates", "8"),
            tool("Calculate", "calculate", "9"),
            tool("Redefine", "redefine", "A"),
            MenuItem("Insert slider", "graphs", "dialog:slider_insert", key="B"),
            todo("MathDraw", "C"),
        ),
    )


# Menu > 3 > 3 Equation templates: each opens a relation with the device's form, its letters to
# be replaced (emulator-graphs2 results, the menu's own labels; whether the device gives boxes
# for the letters instead: simulator-todo AD3)
EQUATION_TEMPLATES = {
    "Line slope intercept": "y=m*x+b",
    "Vertical line": "x=c",
    "Line standard": "a*x+b*y=c",
    "Vertex form y": "y=a*(x-h)^2+k",
    "Standard form y": "y=a*x^2+b*x+c",
    "Vertex form x": "x=a*(y-k)^2+h",
    "Standard form x": "x=a*y^2+b*y+c",
    "Center form": "(x-h)^2+(y-k)^2=r^2",
    "Standard form": "a*x^2+a*y^2+b*x+c*y+d=0",
    "Ellipse center form": "(x-h)^2/a^2+(y-k)^2/b^2=1",
    "East-West": "(x-h)^2/a^2-(y-k)^2/b^2=1",
    "South-North": "(y-k)^2/b^2-(x-h)^2/a^2=1",
    "General": "a*x^2+b*x*y+c*y^2+d*x+e*y+f=0",
}


def _graph_entry_menu() -> MenuItem:
    """Menu > 3 Graph entry/edit, numbered as on the device (R7-B9). CASSim plots
    every type."""

    def templates(label: str, key: str, *forms: str) -> MenuItem:
        return MenuItem(
            label,
            key=key,
            items=tuple(
                MenuItem(form, "graphs", f"template:{EQUATION_TEMPLATES[form]}", key=str(n))
                for n, form in enumerate(forms, start=1)
            ),
        )

    return MenuItem(
        "Graph entry/edit",
        key="3",
        items=(
            MenuItem("Function", "graphs", "kind:function", key="1"),
            MenuItem("Relation", "graphs", "kind:relation", key="2"),
            MenuItem(
                "Equation templates",
                key="3",
                items=(
                    templates(
                        "Line", "1", "Line slope intercept", "Vertical line", "Line standard"
                    ),
                    templates(
                        "Parabola",
                        "2",
                        "Vertex form y",
                        "Standard form y",
                        "Vertex form x",
                        "Standard form x",
                    ),
                    templates("Circle", "3", "Center form", "Standard form"),
                    MenuItem(
                        "Ellipse",
                        key="4",
                        items=(
                            MenuItem(
                                "Center form",
                                "graphs",
                                f"template:{EQUATION_TEMPLATES['Ellipse center form']}",
                                key="1",
                            ),
                        ),
                    ),
                    templates("Hyperbola", "5", "East-West", "South-North"),
                    templates("Conic", "6", "General"),
                ),
            ),
            MenuItem("Parametric", "graphs", "kind:parametric", key="4"),
            MenuItem("Polar", "graphs", "kind:polar", key="5"),
            MenuItem("Scatter plot", "graphs", "kind:scatter", key="6"),
            MenuItem(
                "Sequence",
                key="7",
                items=(
                    MenuItem("Sequence", "graphs", "kind:sequence", key="1"),
                    MenuItem("Custom", "graphs", "kind:custom", key="2"),
                ),
            ),
            MenuItem("Diff eq", "graphs", "kind:diffeq", key="8"),
        ),
    )


@dataclass
class Form:
    """A dialog open over the page (a menu item's dialog, Window Settings, Document Settings), as
    a tutorial lesson sees it: its title, its boxes and what OK does with their values. The GUI
    draws it; `show` and `press` are the GUI's own (put a value in a box, press OK), so Show me
    fills the dialog the student can see. Without a GUI, OK is `finish`."""

    title: str
    fields: tuple[Field, ...]
    finish: Callable[[dict[str, str]], list[str]]  # OK with these values: the problems, if any
    show: Callable[[str, str], None] | None = None
    press: Callable[[], None] | None = None

    def defaults(self) -> dict[str, str]:
        return {field.name: field.default for field in self.fields}

    def field(self, label: str) -> Field:
        """The box with this label; a lesson names boxes as the dialog shows them."""
        found = next((field for field in self.fields if field.label == label), None)
        if found is None:
            msg = f"the {self.title} dialog has no box {label!r}"
            raise LookupError(msg)
        return found


def _choices(enum: type[StrEnum]) -> tuple[tuple[str, str], ...]:
    return tuple((member.value, member.name.title()) for member in enum)


_DIGITS = tuple(
    # Float, Float1 to Float12, Fix0 to Fix12 (emulator run 9, the setMode menu)
    (d, d.title())
    for d in ["float", *(f"float{n}" for n in range(1, 13)), *(f"fix{n}" for n in range(13))]
)
# Document Settings' boxes, as the dialog shows them ("Radian", "Auto"): name, label, choices
_SETTINGS = (
    ("angle", "Angle", _choices(Angle)),
    ("calc", "Calculation mode", _choices(Calc)),
    ("domain", "Real or complex", _choices(Domain)),
    ("digits", "Display digits", _DIGITS),
    (
        "exp_format",
        "Exponential format",
        tuple((name, name.title()) for name in ("normal", "scientific", "engineering")),
    ),
    ("vector", "Vector format", _choices(VectorFormat)),
    ("base", "Base", _choices(Base)),
    ("unit_system", "Unit system", (("si", "SI"), ("us", "Eng/US"))),
    ("case", "Letter case", _choices(Case)),
    ("ascii", "Results as keyboard text", _choices(Ascii)),
    ("logic", "Join conditions with", (("words", "and, or"), ("symbols", "∧, ∨"))),
    ("code", "Pseudocode and Python", _choices(CodeCalls)),
)
# Bindings that go past an on-screen dialog: the CASSim menu's views and dialogs
_PAST_FORM = frozenset({"dialog"})


class Gate(Protocol):
    """A tutorial lesson's say over what runs (SDD-17 section 6.1)."""

    def allow(self, binding: Binding) -> bool:
        """Whether a key, tap or menu key may run."""
        ...

    def choice(self, binding: Binding) -> bool:
        """Whether the item just chosen from a menu may run (the menu has closed)."""
        ...

    def ran(self, binding: Binding) -> None:
        """The binding `allow` let through has run."""
        ...

    def refuse_form(self, form: Form, values: dict[str, str]) -> str:
        """A dialog's OK: "" when it may go ahead, else what to change (the dialog stays open
        and shows it)."""
        ...

    def filled_form(self, form: Form) -> None:
        """A dialog the gate let go ahead has done its work."""
        ...

    def closed_form(self, form: Form) -> None:
        """A dialog was closed without OK (Cancel, Esc)."""
        ...

    def changed_form(self, form: Form, values: dict[str, str]) -> None:
        """A box of the open dialog has a new value (typed, chosen, or put there by Show me)."""
        ...

    def latched(self) -> None:
        """A keypad modifier ([ctrl], [shift]) was pressed: it runs nothing, so it is never
        refused, and a refusal's hint from before it no longer applies."""
        ...


def _let_selection_go(graphs: Graphs, binding: Binding) -> None:
    """The entry line or the table takes the keys: a selection on the plot goes, so an arrow
    moves the cursor and Backspace deletes a character, not the graph (review)."""
    table_keys = graphs.table is not None and graphs.table.focused
    if graphs.selected and (binding.action in _GRAPH_ENTRY_OPENERS or table_keys):
        graphs.selected.clear()


# Shortcuts for another kind of page (ctrl+T a Graphs page's table, ctrl+M a Notes page's
# Math Box) do nothing on a Calculator page: they crashed it before (Simon, 2026-12-18).
_NOTES_ACTIONS = frozenset({"notes", "notes_place", "notes_extend", "notes_word", "context_menu"})
_OTHER_PAGE_ACTIONS = frozenset({"graphs", "notes", "statistics"})


class AppState:
    """Everything the views draw. A profile supplies the keymaps and keypad (FR-DEV-007)."""

    def __init__(
        self,
        document: Document | None = None,
        *,
        mode: Mode = Mode.COMPUTER,
        profile: Profile = nspire.PROFILE,
        sessions: Callable[[Settings], Session | RemoteSession] = local_session,
    ) -> None:
        self.sessions = sessions  # RemoteSessions when the maths runs in another worker
        self.document = document if document is not None else NspireDocument(sessions=sessions)
        self.mode = mode
        self.profile = profile
        self.keypad_keys = Keyboard(profile.handheld, profile.modifiers)
        self.computer_keys = Keyboard(profile.computer)
        # set by the GUI: reads the system clipboard and pastes it (keypad paste, which has no text)
        self.request_paste: Callable[[], None] | None = None
        self.save_system: Callable[[], None] | None = None
        self.clipboard_out: Callable[[str], None] | None = None  # set by the GUI: system clipboard
        self.held = 0.0  # seconds the arrow being run has been held down (the GUI's repeats)
        self.show_dialog: Callable[[str], None] | None = None  # set by the GUI: named dialogs
        self.show_wizard: Callable[[Wizard], None] | None = None  # set by the GUI: field dialogs
        self.menu: MenuState | None = None
        self.layout = PageLayout()  # Doc > Page layout
        self._graphs_context = "plot"  # what a Graphs context menu was last opened on
        self._prepared: object = None  # the page the last drawing was prepared for
        self._catalog_at: list[int] = []  # the Catalog's tab and row, where it opens next time
        self._statistics_wizard: tuple[Statistics, str, Wizard] | None = None
        # The page sorter is open on the screen (ctrl+up). The page it highlights is the current
        # page, so moving the highlight goes to that page and Enter only closes the sorter.
        self.sorting = False
        # Set by the GUI: app menu reflects the browser's current capabilities and status.
        self.cassim_menu: Callable[[], MenuItem] | None = None
        # Caps lock, set by the Caps Lock key or the keypad's ctrl+shift. Flet's key events do not
        # say whether the lock is on: the page does (`caps_heard`), and where there is none it is
        # tracked from its own key presses.
        self.caps = False
        self._caps_heard: bool | None = None
        self.system = System(mode)
        # The document's name as the title bar shows it, with `*` for unsaved changes (set by the
        # GUI, which knows the saved copies)
        self.doc_title = ""
        # Set by the GUI: runs the given step at once, or after asking, when it would throw away
        # unsaved changes (a new document)
        self.ask_discard: Callable[[Callable[[], None]], None] | None = None
        # set by the GUI: a yes-or-no question (title, message, the action's label, then what)
        self.ask_confirm: Callable[[str, str, str, Callable[[], None]], None] | None = None
        # Says why a program has no equal in the language chosen
        self.on_untranslated: Callable[[str], None] | None = None
        self.on_new_document: Callable[[], None] | None = None  # set by the GUI
        self.gate: Gate | None = None  # set while a tutorial lesson is open
        self._gated = False  # inside a binding the gate has already let through
        self.form: Form | None = None  # the dialog open over the page, for a lesson's `Fill`
        # The dialog drawn on the device's screen (Handheld and Tablet views, decision 0047): it
        # takes every key while it is open. Computer view draws dialogs with Flet instead.
        self.screen_form: ScreenForm | None = None
        # Opens the on-screen dialog again with these values in Computer view's own dialog
        self._reopen: Callable[[dict[str, str]], None] | None = None
        self.pad_scale = 1.0  # the keypad's own scale: the screen's times the splitter's ratio
        self.scale = 1.0  # Handheld mode draws everything this many times larger (FR-DEV-004)

    @property
    def math_size(self) -> float:
        """The LaTeX size in the entry and history, at the current Handheld scale."""
        return self.system.math_size * self.scale

    def px(self, size: float) -> float:
        """A length in the handheld's pixels, drawn at the current scale."""
        return size * self.scale

    def kpx(self, size: float) -> float:
        """A length on the keypad, drawn at the keypad's scale."""
        return size * self.pad_scale

    @property
    def keypad(self) -> Keypad:
        """The keypad in the chosen letter layout; an unknown choice gives the profile's own."""
        return self.profile.keypads.get(self.system.letters, self.profile.keypad)

    @property
    def pending(self) -> str:
        """The keypad modifier waiting for the next key ("ctrl", "shift" or "")."""
        return self.keypad_keys.pending

    def clear_pending(self) -> None:
        """Drop a keypad modifier that has done its job (a shift used for a tap in the entry)."""
        self.keypad_keys.pending = ""

    def replace_document(self, document: Document) -> None:
        """Open another document (a new one, a file or the autosave) and close any menu."""
        self.document = document
        self.menu = self.layout.mode = None
        self.form = self.screen_form = self._reopen = None  # its dialogs go with it
        self.sorting = False
        self.keypad_keys.pending = ""

    @property
    def sheet(self) -> Spreadsheet | None:
        """The current page's spreadsheet, if it is a Lists & Spreadsheet page."""
        return spreadsheet_of(self.document.current)

    @property
    def statistics(self) -> Statistics | None:
        """The current page's Data & Statistics model, if built."""
        return statistics_of(self.document.current)

    @property
    def graphs(self) -> Graphs | None:
        """The current page's function graph model, if built."""
        return graphs_of(self.document.current)

    @property
    def notes(self) -> WrittenPage | None:
        """The current page, if it is a Notes or a Program Editor page."""
        return written_of(self.document.current)

    def prepare(self) -> None:
        """Before drawing: the current sheet takes the engine's replies and asks for the cells
        it shows; a dialog it wants opened is opened."""
        self._follow_indent()
        for page in self.document.problems[self.document.problem].apps:
            if (graphs_page := graphs_of(page)) is not None:
                graphs_page.follow_angle()
        graphs_page = self.graphs
        if graphs_page is not None and graphs_page.tools.request is not None:
            self._graphs_request(graphs_page)
        for place in self.layout.others(self.document):
            with self.layout.looking_at(self.document, place) as pane:
                self.layout.update(pane)
        asking = calculator_of(self.document.current)
        if asking is not None:
            self._open_question(asking)
        sheet = self.sheet
        if sheet is not None:
            sheet.update()
            self._place_plots(sheet)
            self._place_shade_pages(sheet)
            self._open_sheet_wizard(sheet)
            for page in self.document.problems[self.document.problem].apps:
                functions = graphs_of(page)  # its function table (ctrl+T) shows them
                if functions is not None:
                    functions.take_functions()
        statistics = self.statistics
        if statistics is not None:
            statistics.update()
        graphs = self.graphs
        if graphs is not None:
            graphs.update()
        notes = self.notes
        if notes is not None:
            if self._prepared is not self.document.current:
                notes.recalculate()  # shown again: the Problem's variables may have changed
            notes.take_replies()
        self._prepared = self.document.current

    def _place_plots(self, sheet: Spreadsheet) -> None:
        """Quick Graph and Summary Plot split the page: the plot is an application of its own
        beside the sheet, with its own menus, and is the one in use (R5-Q1, R11-R2 to R4; data 8
        and 9). One undo step."""
        document = self.document
        while sheet.plots:
            plot, new = sheet.plots.pop(0)
            place = document.whole.focus
            document.add_application(PageKind.STATISTICS, plot, remember=new)
            if not new and document.whole.panes:  # a file's: the sheet stays in use
                document.focus_pane(place)

    def _place_shade_pages(self, sheet: Spreadsheet) -> None:
        """A shaded test with no room left on its page goes on a new Data & Statistics page
        after it, showing the shade alone, and the view goes there (emulator run 7, R7-C4; run
        8, R8-C8). The sheet's undo takes the page away again (`_drop_shade_pages`)."""
        document = self.document
        while sheet.shade_pages:
            plot = sheet.shade_pages.pop(0)
            if not document.can_add_page():
                continue
            model = statistics_of(document.add_page(PageKind.STATISTICS, remember=False))
            if model is not None:
                model.shade = plot
                model.shade_owner = sheet

    def _drop_shade_pages(self, sheet: Spreadsheet) -> None:
        """Take away the shade pages the sheet's undo has reached (R8-FU-5: the fourth ctrl+Z,
        one step after the test's results); the view goes back to the sheet."""
        document = self.document
        while sheet.unplaced_shades:
            plot = sheet.unplaced_shades.pop(0)
            for p, problem in enumerate(document.problems):
                pages = problem.pages
                found = next(
                    (q for q, page in enumerate(pages) if statistics_shade(page) is plot), None
                )
                if found is None:
                    continue
                home = next(
                    (q for q, page in enumerate(pages) if any(a.model is sheet for a in page.apps)),
                    None,
                )
                document.go(p, found)
                document.forget_page(document.current)  # no document undo brings it back
                document.delete_page(remember=False)
                if home is not None:
                    document.go(p, home - (1 if home > found else 0))
                break

    def _statistics_undo(self, statistics: Statistics, action: str) -> None:
        """ctrl+Z on a page made for a shaded test steps its sheet back first (R8-FU-5: the
        press on the shade page took the test's results away); else the document's."""
        owner = statistics.shade_owner
        if isinstance(owner, Spreadsheet) and (
            owner.can_undo if action == "undo" else owner.can_redo
        ):
            (owner.undo if action == "undo" else owner.redo)()
            self._drop_shade_pages(owner)
            self._place_shade_pages(owner)
            return
        if statistics.undo() if action == "undo" else statistics.redo():
            return  # the page's own steps (a variable, the window...) come first
        self._page_undo(action)
        self.retain_sheets()

    def retain_sheets(self) -> None:
        """After pages are added, deleted, moved or brought back: each Problem's engine keeps
        exactly the sheets of its pages (a deleted sheet frees the lists it linked)."""
        for problem in self.document.problems:
            sheets = [page.model for page in problem.apps if isinstance(page.model, Spreadsheet)]
            link_for(problem.session).retain(sheets)

    def _open_sheet_wizard(self, sheet: Spreadsheet) -> None:
        """A dialog the sheet asks for (Stat Calculations, Generate Sequence), kept as the open
        `form` so that a lesson can fill it, as a Calculator page's dialogs are."""
        if sheet.wizard is not None and (self.can_present() or self.gate is not None):
            wizard, sheet.wizard = sheet.wizard, None
            self._show_wizard(wizard)

    def _open_question(self, calculator: Calculator) -> None:
        """The dialog of a program that asks (`Request`) or tells (`Text`), once for each."""
        question = calculator.question
        if question is None or self.form is not None:
            return
        if not self.can_present() and self.gate is None:
            return
        answer = Field("answer", "Answer", question.value, optional=True)
        box = (answer,) if question.wants_answer else ()
        self._show_wizard(
            Wizard(
                "Program",
                box,
                message=question.prompt,
                notice=not question.wants_answer,
                variables=False,
                enter_is_ok=True,
                steps=lambda values: [Binding("answer", values.get("answer", ""))],
            )
        )

    def new_document(self) -> None:
        """A blank document with the current Document Settings, once any unsaved changes have
        been let go (the GUI asks)."""
        if self.ask_discard is not None:
            self.ask_discard(self._new_document)
        else:
            self._new_document()

    def _new_document(self) -> None:
        self.replace_document(
            NspireDocument(settings=self.document.settings, sessions=self.sessions)
        )
        self.choose_first_page()
        if self.on_new_document is not None:
            self.on_new_document()

    def choose_first_page(self) -> None:
        """A new document opens on the list of applications, as the device does (Simon,
        2026-11-30). Its page 1.1 is a blank Calculator until one is chosen, and stays one if
        the list is closed."""
        self._open_menu("first_page")

    def _first_page(self, kind: PageKind) -> None:
        """The application chosen for a new document's first page. Once the document has more
        than its blank first page, it is added as a page instead."""
        document = self.document
        problem = document.problems[0]
        calculator = calculator_of(problem.pages[0]) if problem.pages else None
        blank = (
            len(document.problems) == 1
            and len(problem.pages) == 1
            and calculator is not None
            and not calculator.history
            and calculator.editor.is_empty
        )
        if not blank:
            if document.can_add_page():
                document.add_page(kind)
            return
        problem.pages[0] = problem.new_page(kind)
        document.problem = document.page = 0
        if self.on_new_document is not None:
            self.on_new_document()  # still a new document: nothing to save yet

    def _fill_pane(self, kind: PageKind) -> None:
        if self.document.current.type is EMPTY:
            self.document.fill_pane(kind)

    def screen(self) -> Screen:
        view = self.menu.view() if self.menu is not None and self.menu.open else None
        status = self.profile.status(self.document.settings)
        status = f"{status} CAPS" if self.caps else status
        return render(self.document, status, view, self.profile.pages, sorter=self.sorting)

    def page_name(self, kind: str) -> str:
        """The device's name for a page type ("Lists & Spreadsheet")."""
        return self.profile.pages.get(str(kind), str(kind))

    def page_title(self, problem: int, page: int) -> str:
        """A page's name in the page list: a split page's is its applications' names."""
        apps = self.document.problems[problem].pages[page].apps
        return ", ".join(self.page_name(app.kind) for app in apps) or "Empty page"

    def press_keypad(self, name: str) -> None:
        ran = self._perform(self.keypad_keys, name)
        if not ran and name in self.keypad_keys.modifiers and self.gate is not None:
            self.gate.latched()  # ctrl waits for the next key: it is part of the step's key

    def key_event(
        self,
        key: str,
        *,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
        meta: bool = False,
    ) -> bool:
        """Handle a physical key. False means it is not ours: let the browser have it."""
        binding = self.binding_for(key, shift=shift, ctrl=ctrl, alt=alt, meta=meta)
        if binding is None:
            return False
        self.run(binding)
        return True

    def binding_for(
        self,
        key: str,
        *,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
        meta: bool = False,
    ) -> Binding | None:
        """What a physical key does, without doing it (the GUI fetches the system clipboard
        before a paste)."""
        name = key_name(key, shift=shift, ctrl=ctrl, alt=alt, meta=meta)
        sheet = self.sheet
        if (
            name in ("F2", "F4")
            and sheet is not None
            and sheet.editing is not None
            and sheet.editing.startswith("=")
            and not sheet.dialogs
            and sheet.mode is None
            and (self.menu is None or not self.menu.open)
        ):
            return Binding("sheet_ref_mode" if name == "F2" else "sheet_ref_fixed")
        binding = None if name is None else self._cased(self.computer_keys.press(name))
        if binding is not None and binding.action in _WORD_KEYS and not self._typing():
            instead = _WORD_KEYS[binding.action]
            return None if instead is None else Binding(instead)
        return binding

    def _typing(self) -> bool:
        """Something is being typed that a move or a delete by word would act on."""
        sheet, graphs = self.sheet, self.graphs
        if sheet is not None:
            return sheet.editing is not None
        if graphs is not None:
            if not graphs.functions or not graphs.entry_visible:
                return False
            return not graphs.functions[graphs.active_index].editing.editor.is_empty
        calculator = calculator_of(self.document.current)
        return calculator is not None and not calculator.editor.is_empty

    def caps_heard(self, on: bool | None) -> None:
        """What the page says of the computer's caps lock, before each of its keys. A change sets
        the lock; the keypad may have changed it since, and that stands until the next one."""
        if on is not None and on != self._caps_heard:
            self._caps_heard = self.caps = on

    def _cased(self, binding: Binding | None) -> Binding | None:
        """With caps lock on, a typed letter swaps case (so Shift still gives a small letter)."""
        letter = binding is not None and binding.action == "insert" and binding.arg.isalpha()
        if self.caps and binding is not None and letter and len(binding.arg) == 1:
            return Binding("insert", binding.arg.swapcase())
        return binding

    def run_action(self, action: Action, arg: str = "") -> None:
        """Do an action by name, for GUI buttons and menus."""
        self.run(Binding(action, arg))

    def paste_text(self, text: str) -> None:
        """Paste text from the system clipboard (the calculator's own nodes if it matches)."""
        self.run(Binding("paste", text))

    def run(self, binding: Binding) -> None:
        """Do a binding: document actions here, everything else on the current page. A lesson's
        gate is asked first (SDD-17 section 6.1): what it refuses does not run. While a dialog
        is open on the screen it takes the keys, past the gate: its OK is judged instead."""
        if self.screen_form is not None and binding.action not in _PAST_FORM:
            self.screen_form.key(binding)
            return
        gate = self.gate
        if gate is None or self._gated:
            self._run(binding)
            return
        if not gate.allow(binding):
            return
        self._gated = True  # what this binding sets off (a menu's chosen item) is part of it
        try:
            self._run(binding)
        finally:
            self._gated = False
        gate.ran(binding)

    def _run(self, binding: Binding) -> None:
        if binding.action in ("delete_word_left", "delete_word_right"):
            # ctrl with Backspace or Delete: the word is selected, then deleted
            left = binding.action == "delete_word_left"
            self.run(Binding("select_word_left" if left else "select_word_right"))
            self.run(Binding("backspace" if left else "delete"))
            return
        left = self.graphs
        if (
            # a key that lets a held curve go and does nothing else (R9-G5)
            (left is not None and graph_drag.lets_go(left, binding) is False)
            or self._shell_action(binding)
            or self._document_action(binding)
            or self._program_action(binding)
        ):
            if left is not None and left is not self.graphs:
                left.axis_edit = None  # an axis value left open on the page that was left
                left.slider_focus = None
            return
        sheet = self.sheet
        if sheet is not None:
            if not self._sheet_table_key(sheet, binding):
                self._sheet_key(sheet, binding)
            return
        statistics = self.statistics
        graphs = self.graphs
        if graphs is not None:
            self._graphs_key(graphs, binding)
            self._slider_dialogs(graphs)
            return
        if statistics is not None or self.notes is not None:
            self._other_page_key(statistics, binding)
            return
        calculator = calculator_of(self.document.current)
        if calculator is not None and binding.action == "context_menu":
            if binding.arg == "warning":
                calculator.show_warning_info()
            elif calculator.error is None and calculator.pending is None:
                self._open_menu("calculator_context")
            return
        if (
            calculator is not None
            and binding.action not in SHEET_ACTIONS
            and binding.action not in _OTHER_PAGE_ACTIONS
            and not (binding.action in ("undo", "redo") and self._page_undo(binding.action))
        ):
            calculator.perform(binding)
            self._open_question(calculator)
            if binding.action in ("copy", "cut") and self.clipboard_out is not None:
                self.clipboard_out(self.document.clipboard.text)

    def _statistics_key(self, statistics: Statistics, binding: Binding) -> None:
        if statistics_axis_key(statistics, binding):
            return  # an axis value is typed over
        if binding.action == "statistics":
            self._statistics_action(statistics, binding.arg)
        elif binding.action == "context_menu":
            self._open_menu(binding.arg or "menu_statistics")
        elif binding.action in ("tab", "shift_tab"):
            # Tab opens the x axis's variable list, shift+Tab the y axis's (emulator run 7,
            # R7-C9: Tab, then Tab again for y), as a click on its box does
            self._open_menu("statistics_x" if binding.action == "tab" else "statistics_y")
        elif binding.action == "escape" and statistics.zoom_tool:
            statistics.perform("zoom-tool:")  # leaves Zoom - In or Out (R8-C5)
        elif binding.action in ("undo", "redo"):
            self._statistics_undo(statistics, binding.action)

    def _graphs_key(self, graphs: Graphs, binding: Binding) -> None:
        graphs.tools.tip = ""  # a tip goes with the next key (R10-N7)
        _let_selection_go(graphs, binding)
        if (
            graph_slider_edit.key(graphs, binding)  # a slider that was clicked
            or graph_drag.refuses(graphs, binding.action)  # an arrow with a curve selected
            or graph_axis.key(graphs, binding)
            or self._graph_table_key(graphs, binding)
            or self._graphs_selection_key(graphs, binding)
        ):
            # the tip (R10-N7), an axis label is typed over, the table has the key, or a
            # selection
            return
        if binding.action == "graphs":
            self._graphs_tool_action(graphs, binding.arg)
        elif (
            graph_drag.key(graphs, binding)
            or graph_tools.key(graphs, binding, self.held)
            or graph_analyze.key(graphs, binding)
        ):
            return  # a curve held by the keypad's pointer, a zoom tool or a trace has the key
        elif binding.action == "graphs_submit":
            self._graphs_submit(graphs, binding.arg)
        elif binding.action in ("place", "extend"):
            self._graphs_place(graphs, binding)
        elif self._graphs_entry_key(graphs, binding):
            return
        elif binding.action in ("graphs_select", "up", "down", "goto", "tab"):
            self._graphs_navigation(graphs, binding)
        elif binding.action in {
            "graphs_toggle",
            "graphs_zoom",
            "graphs_gesture",
            "graphs_standard",
            "graphs_view",
        }:
            self._graphs_display_action(graphs, binding)
        elif binding.action == "context_menu":
            # by what was clicked; from the keys, the list for empty space
            named = binding.arg.startswith(graph_context.PREFIX)
            self._graphs_context = (
                binding.arg.removeprefix(graph_context.PREFIX) if named else "plot"
            )
            self._open_menu(graph_context.PREFIX + self._graphs_context)
        elif binding.action in ("undo", "redo"):
            self._graphs_undo(graphs, binding)
        elif binding.action in _GRAPH_EDITOR_ACTIONS:
            graphs.edit(binding)
            if binding.action in ("copy", "cut") and self.clipboard_out is not None:
                self.clipboard_out(self.document.clipboard.text)

    def _other_page_key(self, statistics: Statistics | None, binding: Binding) -> None:
        """A Data & Statistics page's key, or a Notes page's."""
        notes = self.notes
        if statistics is not None:
            self._statistics_key(statistics, binding)
        elif notes is not None:
            self._notes_key(notes, binding)

    def _notes_key(self, notes: WrittenPage, binding: Binding) -> None:
        """A Notes or Program Editor page: what its text box reports, clicks, and keys."""
        action = binding.action
        if action == "box_focus":
            notes.focus(binding.arg)
        elif isinstance(notes, TextPage) and action in ("box_text", "box_caret"):
            (notes.typed if action == "box_text" else notes.caret)(binding.arg)
        elif isinstance(notes, Notes) and action in _NOTES_ACTIONS:
            self._notes_action(notes, binding)
        elif action == "context_menu":  # a Program Editor's
            self._open_menu("notes_context")
        elif action in ("copy", "cut"):
            self._notes_copy(notes, cut=action == "cut")
        elif action == "paste":
            text = binding.arg or self.document.clipboard.text
            if text:  # nothing to paste leaves the selection as it is
                self._notes_paste(notes, text)
        elif action in ("undo", "redo"):
            if not notes.perform(binding):
                self._page_undo(action)
        else:
            notes.perform(binding)

    def _notes_paste(self, notes: WrittenPage, text: str) -> None:
        clipboard = self.document.clipboard
        if notes.in_box and text == clipboard.text and clipboard.nodes:
            notes.perform(Binding("paste"))  # maths keeps its fractions
        else:
            notes.perform(Binding("insert", text))

    def _notes_copy(self, notes: WrittenPage, *, cut: bool) -> None:
        text = notes.selection()
        if not text:
            return
        self.document.clipboard.nodes = (
            notes.selected_nodes() if isinstance(notes, Notes) else list(text)
        )
        if self.clipboard_out is not None:
            self.clipboard_out(text)
        if cut:
            notes.perform(Binding("delete"))

    def _notes_action(self, notes: Notes, binding: Binding) -> None:
        """Clicks on a Notes page, and its menu's actions: `math_box`, `evaluate`,
        `approximate`, `replace`."""
        action, argument = binding.action, binding.arg
        if action in ("notes_place", "notes_extend"):
            extend = action == "notes_extend" or self.pending == "shift"
            self.clear_pending()
            notes.click(argument, extend=extend)
        elif action == "notes_word":
            notes.select_word(argument)
        elif action == "context_menu":
            notes.point(argument)
            self._open_menu("notes_context")
        elif argument == "math_box":
            notes.insert_math_box()
        elif argument == "attributes" and notes.box is not None:
            self._show_wizard(notes_attributes(notes.box.attributes, _DIGITS))
        elif argument.startswith("attributes:"):
            notes.set_attributes(json.loads(argument.removeprefix("attributes:")))
        elif argument in ("evaluate", "approximate", "replace"):
            notes.evaluate(approximate=argument == "approximate", replace=argument == "replace")

    def _graph_table_key(self, graphs: Graphs, binding: Binding) -> bool:
        """A key for the split-screen table while it has the focus; Right past its last column
        asks which function to add."""
        if graph_table.key(graphs, binding):
            return True
        if binding.action == "right" and graph_table.wants_choice(graphs):
            self._open_menu(graph_table.CHOOSE_MENU)
            return True
        return False

    def sheet_table(self) -> Graphs | None:
        """The function table shown over the current sheet, if it is (ctrl+T)."""
        sheet = self.sheet
        if sheet is None or sheet.function_table is None:
            return None
        problem = self.document.problems[self.document.problem]
        sheet.function_table = graph_table.for_sheet(problem, sheet.function_table)
        return sheet.function_table

    def _sheet_table_key(self, sheet: Spreadsheet, binding: Binding) -> bool:
        """ctrl+T on a sheet shows the Problem's functions in a table, and goes back; while it
        shows, the keys are the table's. Returns whether the key was taken."""
        table = self.sheet_table()
        if binding == Binding("graphs", "table"):
            if table is not None:
                sheet.function_table = None
                return True
            problem = self.document.problems[self.document.problem]
            sheet.function_table = graph_table.for_sheet(problem)
            if sheet.function_table is None:
                sheet.dialogs.append(Dialog("Table", graph_table.NO_FUNCTIONS))
            return True
        if table is None:
            return binding.action == "graphs"
        if binding.action == "graphs" and binding.arg == "dialog:table":
            self._show_wizard(graph_table.settings_wizard(table))
        elif binding.action == "graphs":
            graph_table.perform(table, binding.arg)
        elif binding.action == "context_menu":
            self._open_menu(graph_table.MENU)
        else:
            self._graph_table_key(table, binding)
        return True

    def _graphs_entry_key(self, graphs: Graphs, binding: Binding) -> bool:
        """The keys that hide the entry line or bring it back, and those that do nothing while
        it is hidden. Returns whether the key was taken."""
        action = binding.action
        if graphs.entry_visible and not graphs.entry_shown and action != "escape":
            # The line is there only to show an error. A key in it means it is in use: it
            # stays when the key moves to a function with no error.
            graphs.entry_shown = True
        if action in ("enter", "approximate"):
            if graphs.next_part():
                return True  # from a parametric graph's xN(t) line to its yN(t)
            if graphs.functions and graphs.entry_visible:
                entry = graphs.functions[graphs.active_index]
                typed = any(not part.editor.is_empty for part in entry.parts)
                if entry.expression or typed:  # its last box may be left empty
                    graphs.submit_editor(graphs.active_index)
                # Enter on a function with nothing in it only puts the line away: the error
                # for that would keep the line there, and Esc leaves an error to be read.
                graphs.entry_shown = False  # an error still shows the line (`entry_visible`)
            return True
        if graphs.entry_visible:
            if action == "escape":
                graphs.entry_shown = False
            return action == "escape"
        if action in _GRAPH_ENTRY_OPENERS:
            # the entry line comes back on an empty entry of the kind last used, and something
            # typed goes into it
            graphs.entry_shown = True
            if action == "graphs_select":
                self._graphs_navigation(graphs, binding)
            elif graphs.functions:
                graphs.open_recent_kind()
                if action not in ("tab", "goto"):
                    graphs.edit(binding)
            return True
        return action in _GRAPH_ENTRY_ONLY  # nothing to move in or edit

    def _graphs_request(self, graphs: Graphs) -> None:
        """An Actions tool's dialog: Attributes for the graph it took, or the text for Text."""
        request, graphs.tools.request = graphs.tools.request, None
        if request is None or not self.can_present():
            return
        kind, argument = request
        if kind == "attributes":
            entry = next((f for f in graphs.functions if f.name == argument), None)
            if entry is None:
                return
            found = graphs.attributes.get(argument, graph_actions.Attributes())
            form = graph_actions.attributes_wizard(entry, found)
            self.present(
                Wizard(
                    form.title,
                    form.fields,
                    steps=lambda values: [
                        Binding("graphs", f"attributes:{argument}:{json.dumps(dict(values))}")
                    ],
                    check=partial(graph_actions.attributes_problems, entry),
                )
            )
        elif kind == "conditions":
            entry = next((f for f in graphs.functions if f.name == argument), None)
            if entry is None:
                return
            found = graphs.attributes.get(argument, graph_actions.Attributes())
            self.present(
                replace(
                    graph_actions.conditions_wizard(entry, found),
                    steps=lambda values: [
                        Binding("graphs", f"conditions:{argument}:{json.dumps(dict(values))}")
                    ],
                )
            )
        else:
            self.present(
                Wizard(
                    "Text",
                    (Field("text", "Text"),),
                    steps=lambda values: [
                        Binding("graphs", f"text:{argument}:{values.get('text', '')}")
                    ],
                )
            )

    def _graphs_tool_action(self, graphs: Graphs, argument: str) -> None:
        """Window / Zoom and Trace: a dialog opens here, everything else is the page's."""
        graphs.tools.tip = ""  # and with a click
        dialogs = {
            "dialog:window": graph_tools.window_wizard,
            "dialog:trace_step": graph_tools.trace_step_wizard,
            "dialog:table": graph_table.settings_wizard,
            "dialog:settings": graph_axis.settings_wizard,
            "dialog:span": span_wizard,
            "dialog:slider_insert": graph_sliders.settings_wizard,
        }
        if argument in dialogs:
            self._show_wizard(dialogs[argument](graphs))
            return
        if argument.startswith("dialog:slider_settings:"):
            variable = argument.removeprefix("dialog:slider_settings:")
            self._show_wizard(graph_sliders.settings_wizard(graphs, variable))
            return
        if argument == "ask:delete_all":  # Actions > Delete all asks first (R8-B5)
            self._ask_delete_all(graphs)
            return
        if (
            graphs.perform_entry(argument)
            or graph_context.perform(graphs, argument)
            or graph_slider_edit.perform(graphs, argument)
            or graph_sliders.perform(graphs, argument)
            or graph_axis.perform(graphs, argument)
            or graph_table.perform(graphs, argument)
        ):
            return
        if not graph_analyze.perform(graphs, argument):
            graph_tools.perform(graphs, argument)

    @staticmethod
    def _graphs_selection_key(graphs: Graphs, binding: Binding) -> bool:
        """With a Region selection the keypad's del deletes it and Esc lets it go (R8-FU-3)."""
        if not graphs.selected or binding.action not in ("backspace", "escape"):
            return False
        if binding.action == "backspace":
            graphs.delete_selected()
        graphs.selected.clear()
        return True  # Esc drops the selection; the tool, if on, stays

    def _ask_delete_all(self, graphs: Graphs) -> None:
        if self.ask_confirm is None:
            graphs.delete_all()
            return
        self.ask_confirm(
            "Delete everything on this page?",
            "Every graph, label, text and point on this Graphs page is removed. "
            "Undo brings them back.",
            "Delete all",
            graphs.delete_all,
        )

    def _graphs_display_action(self, graphs: Graphs, binding: Binding) -> None:
        if binding.action == "graphs_toggle":
            graphs.toggle(binding.arg)
        elif binding.action == "graphs_zoom":
            graphs.zoom(float(binding.arg))
        elif binding.action == "graphs_gesture":
            self._graphs_gesture(graphs, binding.arg)
        elif binding.action == "graphs_standard":
            graphs.set_window(Window())
            graphs.x_scale = graphs.y_scale = None  # the tick spacings go back to automatic
        else:
            graphs.set_view(binding.arg)

    def _graphs_navigation(self, graphs: Graphs, binding: Binding) -> None:
        if not graphs.functions:
            return
        if binding.action == "graphs_select":
            graphs.select_function(int(binding.arg))
        elif binding.action == "tab" and graphs.next_part():
            return  # x to y, in a parametric graph or a scatter plot
        elif binding.action == "goto" or (
            # Tab goes to an empty entry of the same kind (Simon, 2026-12-25);
            # inside a template it moves between the slots (R6-A9)
            binding.action == "tab"
            and not graphs.functions[graphs.active_index].editing.editor.path
        ):  # ctrl+G
            graphs.open_recent_kind()
        elif graphs.functions[graphs.active_index].editing.editor.path:
            graphs.edit(binding)
        else:
            graphs.move_function(-1 if binding.action == "up" else 1)

    def _graphs_gesture(self, graphs: Graphs, argument: str) -> None:
        values = argument.split(",")
        axis = values.pop() if len(values) == _GRAPH_GESTURE_FIELDS + 1 else ""
        if len(values) != _GRAPH_GESTURE_FIELDS or axis not in ("", "x", "y"):
            msg = "a graph gesture needs five values, and may name an axis"
            raise ValueError(msg)
        dx, dy, factor, x, y = (float(value) for value in values)
        graphs.gesture(dx, dy, factor, x, y, axis)

    def _graphs_undo(self, graphs: Graphs, binding: Binding) -> None:
        # With the entry line hidden the page's own steps (a curve drag, Delete all) come first
        undo = binding.action == "undo"
        if not graphs.entry_shown and (graphs.undo() if undo else graphs.redo()):
            return
        if graphs.functions:
            editing = graphs.functions[graphs.active_index].editing
            can_step = editing.can_undo if binding.action == "undo" else editing.can_redo
            if can_step:
                # The entry line's own steps come first, and it shows for them: with the line
                # hidden, the first ctrl+Z after a function was entered undid the page.
                graphs.entry_shown = True
                graphs.edit(binding)
                return
        if graphs.undo() if undo else graphs.redo():
            return
        self._page_undo(binding.action)

    def _graphs_submit(self, graphs: Graphs, argument: str) -> None:
        index_text, separator, expression = argument.partition(":")
        try:
            index = int(index_text)
        except ValueError as error:
            raise ValueError(f"invalid graph entry index {index_text!r}") from error
        if separator:
            graphs.submit(index, expression, offer=True)
        else:
            graphs.submit_editor(index)

    def _graphs_place(self, graphs: Graphs, binding: Binding) -> None:
        index_text, separator, target = binding.arg.partition(":")
        if not separator:
            msg = "a graph editor target needs an entry index"
            raise ValueError(msg)
        index = int(index_text)
        if not 0 <= index < len(graphs.functions):
            raise IndexError(f"no graph function at index {index}")
        graphs.active_index = index
        graphs.edit(Binding(binding.action, target))

    def _sheet_key(self, sheet: Spreadsheet, binding: Binding) -> None:
        if binding.action == "context_menu":
            self._open_menu(sheet.context_menu())
            return
        undo = binding.action in ("undo", "redo") and not sheet.dialogs and sheet.mode is None
        if undo and sheet.editing is None:
            can = sheet.can_undo if binding.action == "undo" else sheet.can_redo
            if not can:  # nothing left on the page: the document's own undo (as the Calculator)
                (self.document.undo if binding.action == "undo" else self.document.redo)()
                self.retain_sheets()
                return
        sheet.perform(binding)
        if undo:
            self._drop_shade_pages(sheet)
        if binding.action in ("copy", "cut") and self.clipboard_out is not None:
            self.clipboard_out(self.document.clipboard.text)
        self._place_plots(sheet)
        self._open_sheet_wizard(sheet)

    def _move_first(self, action: str) -> bool:
        """Undo or redo of a page move (ctrl with an arrow) that came after the last change on
        this page: it goes before the page's own steps (emulator run 8, R8-D2 H1 i)."""
        calculator = calculator_of(self.document.current)
        if calculator is None or calculator.error is not None or calculator.pending is not None:
            return False
        moved = self.document.move_first(_page_undo_state, redo=action == "redo")
        if moved:
            self._end_typing_group()
        return moved

    def _turn_page(self, step: int) -> None:
        """ctrl with an arrow: an undo step of the document's (`Document.turn_page`)."""
        self.document.turn_page(step, _page_undo_state)
        self._end_typing_group()

    def _end_typing_group(self) -> None:
        """Typing on the page arrived at is an undo step of its own, not more of the run typed
        before the page was left, so that undo takes it back before the page move."""
        calculator = calculator_of(self.document.current)
        if calculator is not None:
            calculator.entry.end_group()

    def _page_undo(self, action: str) -> bool:
        """Undo or redo with nothing left to step in the entry line falls through to the document
        (emulator run S7 f: ctrl+Z on a fresh page undoes the page insert, ctrl+Y brings it back).
        True if the document took the key."""
        calculator = calculator_of(self.document.current)
        if calculator is not None and (
            calculator.error is not None or calculator.pending is not None
        ):
            return False  # the key belongs to the dialog or the run
        if action == "redo":
            if calculator is not None and calculator.can_redo:
                return False
            return self.document.redo()
        if calculator is not None and calculator.can_undo:
            return False
        return self.document.undo()

    def _shell_action(self, binding: Binding) -> bool:
        """Caps lock, menus and dialogs, which belong to the shell and not to a page."""
        if self.layout.key(self.document, binding):
            return True
        if binding.action == "caps":
            self.caps = not self.caps
        elif self.menu is not None and self.menu.open:
            self._active_menu_key(binding)
        elif self.sorting:
            self._sorter_key(binding)
        elif binding == Binding("dialog", SORTER):
            self.sorting = True
        elif binding.action == "open_menu":
            self._open_menu(binding.arg)
        elif binding.action == "wizard":
            self._open_wizard(binding.arg)
        elif (
            binding.action == "select"
            and (graphs := self.graphs) is not None
            and graphs.tools.grab is not None
        ):
            return False  # the centre key lets what the pointer holds go (a label too: TIN-G7)
        elif binding == RETURN and program_of(self.document.current) is not None:
            self._run(Binding("enter"))  # a new line of the program
        elif binding == RETURN and self.can_add_row():
            self._run(Binding("grid_add", "row"))  # the keypad's return, as alt+Enter
        else:
            return binding.action in _MENU_ONLY  # a menu click with no menu open does nothing
        return True

    def can_add_row(self) -> bool:
        """Whether the entry line being typed in (a Calculator page's, or a Graphs page's
        while it shows) has its cursor in a matrix, piecewise or system template, or has a
        function or program being typed, whose next line it starts."""
        graphs = self.graphs
        if graphs is not None:
            if not graphs.functions or not graphs.entry_visible:
                return False
            editor = graphs.functions[graphs.active_index].editing.editor
        else:
            calculator = calculator_of(self.document.current)
            if calculator is None:
                return False
            editor = calculator.editor
        if editor.can_add_line and _PROGRAM_BEGUN.search(editor.linear()):
            return True
        return editor.can_add_grid_line("row")

    def _active_menu_key(self, binding: Binding) -> None:
        assert self.menu is not None
        if binding.action == "dialog" and binding.arg in {
            "help",
            "view:computer",
            "view:tablet",
            "view:handheld",
        }:
            self.menu = None
            self.run(binding)
            return
        name = ""
        if binding.action == "open_menu":
            name = binding.arg
        elif binding.action == "context_menu" and self.sheet is not None:
            name = self.sheet.context_menu()
        elif binding.action in {"add_page", "add_problem"} and not binding.arg:
            name = binding.action
        if name:
            if self.sorting and name not in {"doc", "cassim", "add_page", "add_problem"}:
                return
            target = self._menu_root(name)
            self._remember_catalog()
            if target is not None:
                same = target is self.menu.root or (
                    (
                        name
                        in {
                            "variables",
                            "cassim",
                            "doc",
                            "graphs_history",
                            "menu_sheet",
                            "menu_graphs",
                        }
                        or name == "menu"  # built afresh each time (Recall definition)
                        or name.startswith("sheet_")
                        or name.startswith(graph_context.PREFIX)
                    )
                    and target.label == self.menu.root.label
                )
                self.menu = None if same else self._menu_state(name, target)
            return
        self._menu_key(binding)

    def _sorter_key(self, binding: Binding) -> None:
        """While the page sorter is open it takes every key. The arrows move the highlight (left
        and right through the pages in order, up and down between Problems), Enter, the centre
        key, Esc and ctrl+up close it, and Delete or del removes the highlighted page. A tap on a
        tile highlights it, and a tap on the highlighted tile opens it."""
        document = self.document
        action = binding.action
        if action in ("enter", "select", "escape") or binding == Binding("dialog", SORTER):
            self.sorting = False
        elif action == "sorter_go":
            self._sorter_tap(binding.arg)
        elif action == "open_menu":
            if binding.arg in ("doc", "cassim"):  # a page's Menu has nothing to do in the sorter
                self._open_menu(binding.arg)
        elif action in _SORTER_PASSES:
            self._document_action(binding)
        else:
            keys: dict[Action, Callable[[], object]] = {
                "left": lambda: document.next_page(-1),
                "right": document.next_page,
                "up": lambda: self._sorter_problem(-1),
                "down": lambda: self._sorter_problem(1),
                "delete": document.delete_page,
                "backspace": document.delete_page,
                "undo": document.undo,
                "redo": document.redo,
            }
            key = keys.get(action)
            if key is not None:  # anything else (typing, the page's own keys) does nothing
                key()

    def _sorter_problem(self, step: int) -> None:
        """Up or down in the sorter: the same page number in the Problem above or below, or its
        last page when it has fewer."""
        document = self.document
        problem = document.problem + step
        if 0 <= problem < len(document.problems):
            document.go(problem, min(document.page, len(document.problems[problem].pages) - 1))

    def _sorter_tap(self, where: str) -> None:
        """A tap on tile `problem.page` (from 0) highlights it; a tap on the highlighted one opens
        it."""
        document = self.document
        problem, page = (int(part) for part in where.split("."))
        if (problem, page) == (document.problem, document.page):
            self.sorting = False
        else:
            document.go(problem, page)

    def _page_menu(self) -> str | None:
        """The menu of the application in use."""
        if self.document.current.type is EMPTY:
            return FILL  # an empty pane: its application is chosen
        if self.sheet is not None:
            return "menu_sheet" if self.sheet_table() is None else graph_table.MENU
        if self.statistics is not None:
            return "menu_statistics"
        if self.graphs is not None:
            # with the table focused, the table's own menu (graphs3 D28)
            table = self.graphs.table
            return graph_table.MENU if table is not None and table.focused else "menu_graphs"
        if self.notes is not None:
            return "menu_notes"
        return None if calculator_of(self.document.current) is None else "menu"

    def _menu_root(self, name: str) -> MenuItem | None:
        if name == "menu":
            found = self._page_menu()
            if found is None:
                return None  # a page CASSim has not built yet has no Menu
            name = found
        if name == "cassim" and self.cassim_menu is not None:
            return self.cassim_menu()
        if name == "menu_statistics" or name.startswith("statistics_"):
            return self._statistics_menu(name)
        built = {
            "doc": self._doc_menu,
            "graphs_history": self._graphs_history_menu,
            "menu_graphs": self._graphs_menu,
            "menu_notes": self._notes_menu,
            "calculator_context": self._calculator_context,
            "notes_context": self._notes_context,
        }.get(name)
        if name.startswith(graph_context.PREFIX):
            built = self._graphs_context_menu
        graphs = self.graphs or self.sheet_table()
        if name in (graph_table.MENU, graph_table.CHOOSE_MENU) and graphs is not None:
            built = (
                (lambda: graph_table.menu(graphs))
                if name == graph_table.MENU
                else (lambda: graph_table.choose_menu(graphs))
            )
        if built is not None:
            return built()
        root = self._variables_menu() if name == "variables" else self._profile_menu(name)
        if self.sheet is not None and root is not None and name in SHEET_MENUS:
            root = self.sheet.adjust_menu(root)
        return root

    def _doc_menu(self) -> MenuItem:
        """Doc, its Edit ▸ Color live on a sheet (emulator run 14, R14-BV7)."""
        root = self.layout.menu(self.document)
        if self.sheet is None or self.sheet_table() is not None:
            return root

        def coloured(part: MenuItem) -> MenuItem:
            if part.label != "Edit":
                return part
            items = (DOC_COLOR if each.label == "Color" else each for each in part.items)
            return replace(part, items=tuple(items))

        return replace(root, items=tuple(coloured(part) for part in root.items))

    def _profile_menu(self, name: str) -> MenuItem | None:
        root = self.profile.menus.get(name)
        return self._with_definitions(root) if name == "menu" and root is not None else root

    def _with_definitions(self, root: MenuItem) -> MenuItem:
        """The Calculator's Menu with Actions ▸ Recall Definition listing this Problem's
        functions. Only functions are offered, not variables, lists or matrices, and choosing one
        pastes `Define f(x)=…` without running it (emulator run 8, R8-D2 item 5)."""
        calculator = calculator_of(self.document.current)
        if calculator is None:
            return root
        rows = sorted(
            (
                row
                for row in calculator.session.variables()
                if row.is_function and row.source and code_in(row.source) is None  # not one line
            ),
            key=lambda row: row.name.casefold(),
        )
        recall = MenuItem(
            RECALL_DEFINITION,
            key="2",
            jump=True,
            items=tuple(
                MenuItem(
                    row.text,
                    "insert_linear",
                    as_define(row.source),
                    hint="function",
                )
                for row in rows
            )
            or (MenuItem("(none)", "escape"),),
        )

        def swap(item: MenuItem) -> MenuItem:
            if item.label == RECALL_DEFINITION and not item.items:
                return recall
            return replace(item, items=tuple(swap(child) for child in item.items))

        return swap(root)

    def _calculator_context(self) -> MenuItem | None:
        """The Calculator's context menu: a history line's while one is picked, else the entry
        line's, with the device's grey states (run 5, H3 j)."""
        calculator = calculator_of(self.document.current)
        if calculator is None:
            return None
        if calculator.recall is not None:
            return history_context(warning=calculator.warning_info() is not None)
        variables = self._variables_menu()
        listed = variables.items if variables is not None else ()
        return entry_context(selection=bool(calculator.editor.selection()), variables=listed)

    def _notes_context(self) -> MenuItem | None:
        """The Notes page's context menu, for the Math Box or the text with the cursor (N3), or
        the Program Editor's."""
        notes = self.notes
        if notes is None:
            return None
        variables = self._variables_menu()
        listed = variables.items if variables is not None else ()
        selected = bool(notes.selection())
        if program_of(self.document.current) is not None:
            return program_context(selection=selected, variables=listed)
        return notes_context(in_box=notes.in_box, selection=selected, variables=listed)

    def _notes_menu(self) -> MenuItem | None:
        """The Notes page's Menu (emulator notes N1, check 6 run 5): what CASSim has, in the
        device's places; the rest greyed."""
        notes = self.notes
        if notes is None:
            return None
        program = program_of(self.document.current)
        if program is not None:
            code = self.document.settings.code is not CodeCalls.OFF
            return program_menu(program.language, self.system.code_indent, code=code)

        def grey(label: str, key: str) -> MenuItem:
            return MenuItem(label, key=key, enabled=False)

        return MenuItem(
            "Menu",
            items=(
                notes_actions("1", in_box=notes.in_box),
                MenuItem(
                    "Templates",
                    key="2",
                    items=(
                        grey("Q&A", "1"),
                        grey("Proof", "2"),
                        grey("Default", "3"),
                        grey("Hide answer (Q&A)", "4"),
                    ),
                ),
                MenuItem(
                    "Insert",
                    key="3",
                    items=(
                        MenuItem("Math box", "notes", "math_box", key="1", hint="Ctrl+M"),
                        grey("Chem box", "2"),
                        grey("Shape", "3"),
                        grey("Comment", "4"),
                        grey("Slider", "5"),
                    ),
                ),
                MenuItem(
                    "Format",
                    key="4",
                    items=(
                        grey("Format text…", "1"),
                        grey("Line color", "2"),
                        grey("Fill color", "3"),
                        grey("Text color", "4"),
                    ),
                ),
                MenuItem(
                    "Math box options",
                    key="5",
                    enabled=notes.in_box,
                    items=(MenuItem("Math box attributes…", "notes", "attributes", key="1"),),
                ),
                grey("Calculations", "6"),
            ),
        )

    def _graphs_history_menu(self) -> MenuItem | None:
        graphs = self.graphs
        if graphs is None:
            return None
        items = tuple(
            MenuItem(
                list_text(entry),
                "graphs_select",
                str(index),
                hint="hidden" if not entry.visible else "",
            )
            for index, entry in enumerate(graphs.functions)
        )
        return MenuItem("Graph functions", items=items)

    def _graphs_context_menu(self) -> MenuItem | None:
        """The menu for what was last right-clicked or long-pressed on the plot."""
        graphs = self.graphs
        return None if graphs is None else graph_context.menu(graphs, self._graphs_context)

    def _graphs_menu(self) -> MenuItem | None:
        graphs = self.graphs
        if graphs is None:
            return None
        grid = MenuItem(
            "Grid",
            key="6",
            items=tuple(
                MenuItem(
                    label, "graphs_view", style.value, key=key, enabled=style != graphs.grid_style
                )
                for key, label, style in (
                    ("1", "No Grid", GridStyle.NONE),
                    ("2", "Dot Grid", GridStyle.DOT),
                    ("3", "Lined Grid", GridStyle.LINED),
                )
            ),
        )
        return MenuItem(
            "Menu",
            items=(
                _graphs_actions_menu(),
                MenuItem(
                    "View",
                    key="2",
                    items=(
                        MenuItem("Graphing", key="1", enabled=False),
                        MenuItem("Plane geometry", key="2", enabled=False),
                        MenuItem("3D graphing", key="3", enabled=False),
                        MenuItem("Hide analytic window", key="4", enabled=False),
                        MenuItem(
                            "Hide axes" if graphs.show_axes else "Show axes",
                            "graphs_view",
                            "axes",
                            key="5",
                        ),
                        grid,
                        MenuItem("Show entry line", key="7", enabled=False),
                        MenuItem(
                            "Hide axes end values"
                            if graphs.show_end_values
                            else "Show axes end values",
                            "graphs_view",
                            "end-values",
                            key="8",
                            enabled=graphs.show_axes,
                        ),
                        MenuItem("Hide object selection guides", key="9", enabled=False),
                    ),
                ),
                _graph_entry_menu(),
                graph_tools.window_zoom_menu(),
                graph_tools.trace_menu(),
                graph_analyze.menu(),
                graph_table.graphs_menu_item(graphs),
                MenuItem("Geometry", key="8", enabled=False),
                MenuItem("Settings…", "graphs", "dialog:settings", key="9"),
            ),
        )

    def _statistics_menu(self, name: str) -> MenuItem | None:
        statistics = self.statistics
        if statistics is None:
            return None
        has_x, has_y = bool(statistics.x_name), bool(statistics.y_name)
        categorical = statistics.categorical_x
        numeric_pair = has_x and has_y and not categorical
        categorical_chart = statistics.plot_type in (
            PlotType.DOT_CHART,
            PlotType.BAR,
            PlotType.PIE,
        )
        histogram = statistics.plot_type is PlotType.HISTOGRAM
        if name == "statistics_plot":
            return MenuItem(
                "Plot type",
                items=tuple(
                    MenuItem(
                        plot.value,
                        "statistics",
                        f"plot:{plot.value}",
                        enabled=plot is not statistics.plot_type,
                    )
                    for plot in statistics.available_plot_types()
                ),
            )
        if name in {
            "statistics_x",
            "statistics_y",
            "statistics_summary",
            "statistics_split",
        }:
            purpose = name.removeprefix("statistics_")
            if purpose == "y" and statistics.summary_name and not statistics.y_name:
                purpose = "summary"  # the y label of a summary plot changes its list (R11-R1)
            choices = statistics.lists
            if purpose in ("summary", "y"):
                choices = statistics.numeric_lists
            elif purpose == "split":
                choices = statistics.category_lists
            selected = {
                "x": statistics.x_name,
                "y": statistics.y_name,
                "summary": statistics.summary_name,
                "split": statistics.split_name,
            }[purpose]
            action = {
                "x": "x",
                "y": "y",
                "summary": "summary",
                "split": "split",
            }[purpose]
            return MenuItem(
                f"Choose {purpose.title()} List",
                jump=True,
                # the chosen list, or the first list when none is (the device's list starts
                # there: emulator stats 1 and run 7, R7-C9)
                start=(choices.index(selected) + 1 if selected in choices else int(bool(choices)),),
                items=(
                    MenuItem("(none)", "statistics", f"{action}:"),
                    *(
                        MenuItem(variable, "statistics", f"{action}:{variable}")
                        for variable in choices
                    ),
                ),
            )
        if name.startswith(("statistics_context_", "statistics_add_")):
            # an axis's or a mark's context menu, or the lists Add X or Y Variable offers
            return (
                statistics_menus.add_list(statistics, name[-1])
                if name in ("statistics_add_x", "statistics_add_y")
                else statistics_menus.context_menu(
                    statistics, name.removeprefix("statistics_context_")
                )
            )
        if name != "menu_statistics":
            return None
        plot_types = tuple(
            MenuItem(
                plot.value,
                "statistics",
                f"plot:{plot.value}",
                enabled=plot is not statistics.plot_type,
            )
            for plot in statistics.available_plot_types()
        )
        return MenuItem(
            "Menu",
            items=(
                MenuItem("Plot type", key="1", jump=True, items=plot_types, enabled=has_x),
                MenuItem(
                    "Plot properties",
                    key="2",
                    items=(
                        MenuItem(
                            "Connect data points",
                            "statistics",
                            "toggle-connect",
                            key="1",
                            enabled=has_y
                            and statistics.plot_type in (PlotType.SCATTER, PlotType.XY_LINE),
                        ),
                        statistics_menus.add_variable(statistics, "x", "5"),
                        MenuItem(
                            "Add X summary list",
                            "open_menu",
                            "statistics_summary",
                            key="6",
                            enabled=categorical and bool(statistics.numeric_lists),
                        ),
                        statistics_menus.remove_variable(statistics, "x", "7"),
                        statistics_menus.add_variable(statistics, "y", "8"),
                        statistics_menus.remove_variable(statistics, "y", "9"),
                        MenuItem(
                            "Force categorical X"
                            if not statistics.categorical_x
                            else "Force numeric X",
                            "statistics",
                            "toggle-force-x",
                            key="B",
                            enabled=has_x and not statistics.more_x,
                        ),
                        MenuItem(
                            "Split categories by variable",
                            "open_menu",
                            "statistics_split",
                            key="D",
                            enabled=categorical and bool(statistics.category_lists),
                        ),
                        MenuItem(
                            "Remove split variable",
                            "statistics",
                            "split:",
                            key="E",
                            enabled=bool(statistics.split_name),
                        ),
                        MenuItem(
                            "Show all labels"
                            if not statistics.show_all_labels
                            else "Hide all labels",
                            "statistics",
                            "toggle-labels",
                            key="4",
                            enabled=categorical_chart,
                        ),
                        MenuItem(
                            "Extend box plot whiskers"
                            if not statistics.extend_whiskers
                            else "Show box plot outliers",
                            "statistics",
                            "toggle-whiskers",
                            key="3",
                            enabled=statistics.plot_type is PlotType.BOX,
                        ),
                        MenuItem(
                            "Histogram bin width…",
                            "statistics",
                            "wizard:bin-width",
                            key="2",
                            enabled=histogram,
                        ),
                        MenuItem(
                            "Histogram scale",
                            key="A",
                            items=tuple(
                                MenuItem(scale, "statistics", f"histogram-scale:{scale}")
                                for scale in ("Frequency", "Percent", "Density")
                            ),
                            enabled=histogram,
                        ),
                        MenuItem(
                            "Clear all",
                            "statistics",
                            "clear",
                            key="F",
                            enabled=has_x or has_y or bool(statistics.split_name),
                        ),
                    ),
                ),
                MenuItem(
                    "Actions",
                    key="3",
                    # numbered as on the device (emulator run 8, R8-C4); only Sort is built.
                    # Sort shows no mark on the current order, as the device's does not.
                    items=(
                        MenuItem("Remove", key="1", enabled=False),
                        MenuItem("Hide text", key="2", enabled=False),
                        MenuItem("Insert text", key="3", enabled=False),
                        MenuItem("Insert slider", key="4", enabled=False),
                        MenuItem("Select all points", key="5", enabled=False),
                        MenuItem("Select image", key="6", enabled=False),
                        MenuItem(
                            "Sort",
                            key="7",
                            items=tuple(
                                MenuItem(label, "statistics", f"sort-order:{order}", key=key)
                                for key, label, order in (
                                    ("1", "List order", "List Order"),
                                    ("2", "Value order", "Value Order"),
                                    ("3", "Alpha order", "Alpha Order"),
                                )
                            ),
                            enabled=categorical or bool(statistics.summary_name),
                        ),
                    ),
                ),
                MenuItem(
                    "Analyze",
                    key="4",
                    enabled=has_x and not categorical_chart,
                    items=(
                        MenuItem(
                            "Plot function…",
                            "statistics",
                            "wizard:function",
                            key="4",
                            enabled=numeric_pair,
                        ),
                        MenuItem(
                            "Remove plotted function",
                            "statistics",
                            "function:",
                            key="1",
                            enabled=bool(statistics.function_text),
                        ),
                        MenuItem(
                            "Regression",
                            key="6",
                            jump=True,
                            enabled=numeric_pair,
                            items=(
                                MenuItem("None", "statistics", "regression:none"),
                                *(
                                    MenuItem(label, "statistics", f"regression:{command}")
                                    for command, label in REGRESSIONS
                                ),
                            ),
                        ),
                        MenuItem(
                            "Residuals",
                            key="7",
                            enabled=bool(statistics.regression),
                            items=(
                                MenuItem(
                                    "Show residual squares"
                                    if not statistics.residual_squares
                                    else "Hide residual squares",
                                    "statistics",
                                    "toggle-residual-squares",
                                    key="1",
                                    enabled=bool(statistics.regression),
                                ),
                                MenuItem(
                                    "Show residual plot"
                                    if not statistics.residual_plot
                                    else "Hide residual plot",
                                    "statistics",
                                    "toggle-residual-plot",
                                    key="2",
                                    enabled=bool(statistics.regression),
                                ),
                            ),
                        ),
                        MenuItem(
                            "Plot value…",
                            "statistics",
                            "wizard:value",
                            key="8",
                            enabled=has_x and not categorical_chart,
                        ),
                        MenuItem(
                            "Show normal PDF" if not statistics.normal_pdf else "Hide normal PDF",
                            "statistics",
                            "toggle-normal-pdf",
                            key="9",
                            enabled=statistics.plot_type is PlotType.HISTOGRAM,
                        ),
                    ),
                ),
                MenuItem(
                    "Window/zoom",
                    key="5",
                    enabled=has_x and statistics.plot_type is not PlotType.PIE,
                    items=(
                        MenuItem(
                            "Window settings…",
                            "statistics",
                            "wizard:window",
                            key="1",
                            enabled=not categorical_chart,
                        ),
                        MenuItem(
                            "Zoom - data",
                            "statistics",
                            "zoom-data",
                            key="2",
                            enabled=has_x,
                        ),
                        # click tools, zooming by 2 about the click (emulator run 8, R8-C5)
                        MenuItem(
                            "Zoom - in",
                            "statistics",
                            "zoom-tool:in",
                            key="3",
                            enabled=not categorical_chart,
                        ),
                        MenuItem(
                            "Zoom - out",
                            "statistics",
                            "zoom-tool:out",
                            key="4",
                            enabled=not categorical_chart,
                        ),
                    ),
                ),
            ),
        )

    def _statistics_action(self, statistics: Statistics, action: str) -> None:
        if statistics_axis_tap(statistics, action):
            return  # a click on an axis value, or off the one picked
        statistics.axis_edit = None
        name, _, argument = action.partition(":")
        if name == "wizard":
            wizard = statistics.wizard(argument)
            self._statistics_wizard = (statistics, argument, wizard)
            self.present(wizard)
        elif name == "function":
            statistics.perform(f"set-function:{argument}")
        else:
            statistics.perform(action)

    def _open_menu(self, name: str) -> None:
        root = self._menu_root(name)
        if root is not None:
            self.menu = self._menu_state(name, root)

    def _menu_state(self, name: str, root: MenuItem) -> MenuState:
        """A menu opening; the Catalog where it was left."""
        menu = MenuState(root)
        if name == "catalog" and self._catalog_at:
            menu.reopen(self._catalog_at)
        return menu

    def _remember_catalog(self) -> None:
        """Keep the open Catalog's tab and row for the next time it opens (run 5, E5)."""
        if self.menu is not None and self.menu.root is self.profile.menus.get("catalog"):
            self._catalog_at = self.menu.positions()

    def _form_variables(self) -> tuple[str, ...]:
        """The current Problem's variables, for a dialog box's ▸ list (R9-FU-I-c)."""
        menu = self._variables_menu()
        return tuple(item.label for item in menu.items) if menu is not None else ()

    def _variables_menu(self) -> MenuItem | None:
        """The var key: the current Problem's variables, each typed by choosing it. On a sheet's
        name cell it links the column instead (check 6, E7)."""
        sheet = self.sheet
        calculator = calculator_of(self.document.current)
        graphs = self.graphs
        session = (
            sheet.session
            if sheet is not None
            else graphs.session
            if graphs is not None
            else calculator.session
            if calculator
            else None
        )
        if session is None:
            return None
        rows = sorted(session.variables(), key=lambda row: row.name.casefold())
        padlock = {row.name: LOCK_MARK for row in rows if row.locked}  # run 14, R14-BN6
        if (
            sheet is not None
            and sheet.cursor[1] == NAME_ROW
            and not sheet.columns[sheet.cursor[0]][1]
        ):
            # an empty name cell lists the variables; a list links the column (sheet5, R5-E7)
            return MenuItem(
                "Variables",
                jump=True,
                items=tuple(
                    MenuItem(
                        row.name,
                        "sheet",
                        f"link:{row.name}",
                        hint=row.text,
                        mark=padlock.get(row.name, ""),
                    )
                    if row.text.startswith("{")
                    else MenuItem(
                        row.name,
                        "insert",
                        row.name,
                        hint="function" if row.is_function else row.text,
                        mark=padlock.get(row.name, ""),
                    )
                    for row in rows
                )
                or (MenuItem("(none)", "escape"),),
            )
        if sheet is not None and sheet.cursor[1] == NAME_ROW:
            lists = tuple(
                MenuItem(row.name, "sheet", f"link:{row.name}", hint=row.text)
                for row in rows
                if row.text.startswith("{")
            )
            return MenuItem(
                "var",
                items=(
                    MenuItem("Store var", "sheet", "store_var", key="1"),
                    MenuItem("Unlink", "sheet", "unlink", key="2"),
                    MenuItem(
                        "Link to:",
                        key="3",
                        jump=True,
                        items=lists or (MenuItem("(none)", "escape"),),
                    ),
                ),
            )
        # A function comes with both brackets and the cursor between them, `f9()`, as on a
        # Graphs entry line (emulator run 7, R7-B11) and as the menus paste functions (run 8)
        items = tuple(
            MenuItem(
                row.text,
                "insert_linear",
                call_paste(row.name),
                hint="function",
                mark=padlock.get(row.name, ""),
            )
            if row.is_function
            else MenuItem(
                row.name,
                "insert",
                row.name,
                hint=f"{row.name} = {row.text}",
                mark=padlock.get(row.name, ""),
            )
            for row in rows
        )
        return MenuItem("Variables", jump=True, items=items or (MenuItem("(none)", "escape"),))

    def _slider_dialogs(self, graphs: Graphs) -> None:
        """After a key on a Graphs page: Create sliders for a line's undefined names (D16), or
        the Warning for a slider value outside its range (emulator run 12, AE2)."""
        if self.form is not None:
            return
        if graphs.slider_offer is not None:
            self._show_wizard(graph_sliders.offer_wizard(graphs))
        elif graphs.slider_warning:
            graphs.slider_warning = False
            self._show_wizard(graph_sliders.warning_wizard())
        elif graphs.slider_locked:
            name, graphs.slider_locked = graphs.slider_locked, ""
            self._show_wizard(graph_sliders.locked_wizard(name))

    def _open_wizard(self, name: str) -> None:
        wizard = self.profile.wizards.get(name) or counted_wizard(name)
        if wizard is None:
            return
        fields = tuple(
            replace(box, default=self._free_function()) if box.name == "save" else box
            for box in wizard.fields
        )
        self._show_wizard(wizard if fields == wizard.fields else replace(wizard, fields=fields))

    def _free_function(self) -> str:
        """The first of f1, f2, … that is not in use: Save RegEqn to's default."""
        session = self.document.problems[self.document.problem].session
        return next(f"f{n}" for n in range(1, 100) if not session.is_defined(f"f{n}"))

    def _show_wizard(self, wizard: Wizard) -> None:
        """Open a command's dialog, kept as the open `form` for a lesson."""
        self.form = Form(
            wizard.title, wizard.fields, lambda values: self._finish_wizard(wizard, values)
        )
        self.present(wizard)

    @property
    def covered(self) -> bool:
        """Whether a dialog or a menu is over the page, and has the keys."""
        return self.screen_form is not None or self.menu is not None

    @property
    def tracing(self) -> bool:
        """Whether a program's trace is on show, in place of the screen and the keys. A menu or
        a dialog opened from the keyboard meanwhile needs the screen, so it has it back."""
        calculator = calculator_of(self.document.current)
        return calculator is not None and calculator.trace is not None and not self.covered

    def can_present(self) -> bool:
        """Whether a dialog can be shown: on the screen (Handheld, Tablet), or by the GUI."""
        return self.mode.device or self.show_wizard is not None

    def present(self, wizard: Wizard) -> None:
        """Show a command's dialog: on the device's screen in Handheld and Tablet views, as
        the handheld does (decision 0047); in Computer view the GUI's own dialog."""
        if self.mode.device:
            self._screen_wizard(wizard)
        elif self.show_wizard is not None:
            self.show_wizard(wizard)

    def _screen_wizard(self, wizard: Wizard, values: dict[str, str] | None = None) -> None:
        """A command's dialog on the screen. OK pastes the command, or shows what will not do;
        Esc goes back to the dialog before it, where there is one; a live dialog's Enter in a
        box works that box out (the Finance Solver), as Computer view's dialog does."""
        live = wizard.calculate
        extra: dict[str, str] = {}  # values with no box (the field solved last)

        def press(name: str) -> None:
            all_values = {**extra, **form.values}
            if name == CALCULATE and live is not None:
                try:
                    found = live(all_values, form.calculated)
                except ValueError as error:
                    form.problems = str(error)
                    return
                extra.update({k: v for k, v in found.items() if k not in form.values})
                for key in form.values.keys() & found.keys():
                    form.set(key, found[key])
                form.problems = ""
                self.store_wizard(wizard, {**extra, **form.values})
            elif name == OK:
                problems = self.wizard_problems(wizard, all_values)
                if problems:
                    form.problems = "\n".join(problems)
                    return
                self._close_screen(form)
                self.finish_wizard(wizard, all_values)
            elif name in (CANCEL, ESCAPE):
                self._close_screen(form)
                self.close_form()
                if name == ESCAPE and wizard.back:
                    self.escape_wizard(wizard)

        form = ScreenForm(
            wizard.title,
            wizard.fields,
            press,
            buttons=(CALCULATE, OK, CANCEL) if live is not None else _buttons(wizard),
            hint="Press ENTER in a box to calculate it." if live is not None else wizard.message,
            live=live is not None,
            copies=wizard.copies,
            values=dict(values or {}),
            arrow_focus=not wizard.enter_is_ok,
            required=live is None
            and not wizard.enter_is_ok,  # an empty box: a second dialog says which (R9-I6)
            variables=self._form_variables if wizard.variables else None,
        )
        self._open_screen(form, lambda kept: self._wizard_elsewhere(wizard, kept))

    def _wizard_elsewhere(self, wizard: Wizard, values: dict[str, str]) -> None:
        """An on-screen dialog moved to Computer view: the GUI's dialog, with what was typed."""
        if self.show_wizard is None:
            return
        fields = tuple(
            replace(box, default=values.get(box.name, box.default)) for box in wizard.fields
        )
        self.show_wizard(replace(wizard, fields=fields))

    def _open_screen(self, form: ScreenForm, elsewhere: Callable[[dict[str, str]], None]) -> None:
        """Open `form` on the screen, as the open `Form` a lesson fills where it is one."""
        self.menu = None
        self.screen_form, self._reopen = form, elsewhere
        form.on_change = self._form_changed
        lesson = self.form
        if lesson is not None and lesson.title == form.title:
            lesson.show = lambda name, value: form.set(name, value, focus=True)
            lesson.press = lambda: form.press(OK)

    def _close_screen(self, form: ScreenForm) -> None:
        if self.screen_form is form:
            self.screen_form = self._reopen = None

    def _form_changed(self, values: dict[str, str]) -> None:
        form, gate = self.form, self.gate
        screen = self.screen_form
        same = form is not None and screen is not None and form.title == screen.title
        if same and gate is not None:
            assert form is not None
            gate.changed_form(form, values)

    def escapable(self) -> tuple[object, ...]:
        """What esc would close on the current page, for Back (SDD-15 section 8.5): on Lists &
        Spreadsheet a dialog drawn on the sheet, a cell being edited, Fill or Move; on Graphs a
        tool in use (Trace, Zoom, Analyze Graph...) or its typed value, a curve held, an axis
        value or a slider's typed over, the entry line; on Data & Statistics Zoom In or Out, an
        axis value; on a Calculator page a trace, and the call it shows. All false when none is
        open (a selection is not: esc only lets it go)."""
        sheet, graphs, statistics = self.sheet, self.graphs, self.statistics
        if sheet is not None:  # its keys go to the sheet, even with a plot beside it
            return (len(sheet.dialogs), sheet.editing is not None, sheet.mode)
        if graphs is not None:
            tools, slider = graphs.tools, graphs.slider_focus
            held = tools.grab is not None
            return (
                tools.tool,
                tools.typed,
                tools.message,
                held,
                graphs.axis_edit is not None,
                slider is not None and bool(slider.part),
                graphs.entry_visible,
            )
        if statistics is not None:
            return (statistics.zoom_tool, statistics.axis_edit is not None)
        calculator = calculator_of(self.document.current)
        trace = calculator.trace if calculator is not None else None
        return () if trace is None else (True, trace.call)

    def selection(self) -> int:
        """How many things are selected on a Graphs page (esc lets them go before a tool)."""
        graphs = self.graphs
        return len(graphs.selected) if graphs is not None else 0

    def screen_form_elsewhere(self) -> None:
        """The view has changed to Computer: an on-screen dialog becomes the GUI's own."""
        form, reopen = self.screen_form, self._reopen
        if form is None or self.mode.device:
            return
        self.screen_form = self._reopen = None
        if reopen is not None:
            reopen(dict(form.values))

    def settings_form(self) -> Form:
        """Document Settings as a dialog of boxes, each a choice: the angle, the calculation
        mode, real or complex, the display digits and the rest. OK applies them to every
        Problem."""
        current = self.document.settings
        fields = tuple(
            Field(name, label, str(getattr(current, name)), choices=choices)
            for name, label, choices in _SETTINGS
        )
        return Form("Document settings", fields, self._apply_settings)

    def _screen_settings(self, settings: Form) -> None:
        """Document Settings on the screen: OK applies the choices, as the GUI's dialog does."""

        def press(name: str) -> None:
            if name == OK:
                if self.form is settings:  # through the open form, so a lesson's gate judges it
                    problems = self.finish_form(dict(form.values))
                    if problems:
                        form.problems = "\n".join(problems)
                        return
                else:
                    settings.finish(dict(form.values))
                self._close_screen(form)
            elif name in (CANCEL, ESCAPE):
                self._close_screen(form)
                self.close_form()

        def elsewhere(_: dict[str, str]) -> None:
            if self.show_dialog is not None:
                self.show_dialog("document_settings")

        form = ScreenForm(settings.title, settings.fields, press, arrow_focus=True)
        self._open_screen(form, elsewhere)

    def _apply_settings(self, values: dict[str, str]) -> list[str]:
        """Document Settings' OK: the changes go to every Problem (FR-DOC-002)."""
        self.document.use(updated(self.document.settings, values))
        return []

    def form_refusal(self, values: dict[str, str]) -> str:
        """Why a lesson will not let the open dialog's OK go ahead with these values ("" when it
        will, or when no lesson is open)."""
        form, gate = self.form, self.gate
        if gate is None or form is None:
            return ""
        return gate.refuse_form(form, values)

    def wizard_problems(self, wizard: Wizard, values: dict[str, str]) -> list[str]:
        """What keeps a dialog's OK from going ahead: a box that will not do, or in a lesson
        the gate's hint. The dialog stays open and shows them."""
        refusal = self.form_refusal(values)
        return wizard.problems(values) or ([refusal] if refusal else [])

    def finish_form(self, values: dict[str, str]) -> list[str]:
        """OK in the open dialog. In a lesson the gate judges the values first, and what it lets
        go ahead runs as one act; a refusal keeps the dialog open with the gate's hint."""
        form, gate = self.form, self.gate
        if form is None:
            return []
        refusal = self.form_refusal(values)
        if refusal:
            return [refusal]
        self.form = None
        opened = self.screen_form
        gated, self._gated = self._gated, gate is not None
        try:
            problems = form.finish(values)
        finally:
            self._gated = gated
        if problems:
            self.form = form  # a box will not do: the dialog stays open
        else:
            screen = self.screen_form
            if screen is not None and screen.title == form.title and screen is opened:
                self.screen_form = self._reopen = None  # OK'd from elsewhere (a test, Show me)
            if gate is not None:
                gate.filled_form(form)
        return problems

    def close_form(self) -> None:
        """The open dialog was closed without OK."""
        form, self.form = self.form, None
        asking = calculator_of(self.document.current)
        screen = self.screen_form
        if form is not None and screen is not None and screen.title == form.title:
            self.screen_form = self._reopen = None
        if form is not None and self.gate is not None:
            self.gate.closed_form(form)
        if form is not None and asking is not None and asking.question is not None:
            asking.answer(None)  # Cancel in a program's dialog: the program goes on
            self._open_question(asking)

    def finish_wizard(self, wizard: Wizard, values: dict[str, str]) -> list[str]:
        """Paste what a dialog built. Returns the problems instead if a field will not do."""
        if self.form is not None and self.form.title == wizard.title:
            return self.finish_form(values)
        return self._finish_wizard(wizard, values)

    def _finish_wizard(self, wizard: Wizard, values: dict[str, str]) -> list[str]:
        problems = wizard.problems(values)
        if not problems:
            if self._statistics_wizard is not None and self._statistics_wizard[2] is wizard:
                statistics, action, _ = self._statistics_wizard
                problems = statistics.finish_wizard(action, values)
                if not problems:
                    self._statistics_wizard = None
                return problems
            bindings = wizard.bindings(values)
            if self.sheet is not None and wizard.steps is None:
                # On a sheet a command's dialog (Distributions) puts `=its formula` in the
                # selected cell's entry line, to be entered with Return (run 4, S10)
                text = "".join(b.arg for b in bindings if b.action in ("insert", "insert_linear"))
                text = text.replace(MARK, "")
                bindings = [Binding("sheet", f"edit:={text}")] if text else []
            for binding in bindings:
                self.run(binding)
        return problems

    def escape_wizard(self, wizard: Wizard) -> None:
        """Esc in a dialog: back to the dialog before it, where there is one (a test's fields go
        back to its Data Input Method box: emulator run 6, R6-C3)."""
        for binding in wizard.back:
            self.run(binding)

    def store_wizard(self, wizard: Wizard, values: dict[str, str]) -> None:
        """Leave a live dialog's results in variables (the Finance Solver's `tvm.` set)."""
        calculator = calculator_of(self.document.current)
        if wizard.store is not None and calculator is not None:
            calculator.session.store_numbers(wizard.store(values))

    def _menu_key(self, binding: Binding) -> None:
        """While a menu is open it takes every key; a chosen leaf runs once the menu has closed."""
        assert self.menu is not None
        chosen = self.menu.press(binding.action, binding.arg)
        self._remember_catalog()
        if not self.menu.open:
            self.menu = None
        if chosen is not None and (self.gate is None or self.gate.choice(chosen)):
            if chosen.action == "paste" and not chosen.arg and self.request_paste is not None:
                self.request_paste()  # the system clipboard, as ctrl+v pastes
            else:
                self.run(chosen)

    def _document_action(self, binding: Binding) -> bool:
        document = self.document
        if binding.action in ("undo", "redo"):
            if document.current.type is EMPTY:  # an empty pane has no steps of its own
                (document.undo if binding.action == "undo" else document.redo)()
                self.retain_sheets()
                return True
            return self._move_first(binding.action)
        kind = (
            PageKind(binding.arg or PageKind.CALCULATOR)
            if binding.action.startswith(("add", "first_page", FILL))
            else None
        )
        python = kind is PageKind.PYTHON and document.settings.code is CodeCalls.ON
        if python:  # Python is written on a Program Editor page (Simon, 2026-12-29)
            kind = PageKind.PROGRAM
        steps = int(binding.arg or 1) if binding.action.startswith("move") else 0
        actions: dict[Action, Callable[[], object]] = {
            "add_page": lambda: (
                document.can_add_page() and document.add_page(kind or PageKind.CALCULATOR)
            ),
            "add_problem": lambda: document.add_problem(kind or PageKind.CALCULATOR),
            "first_page": lambda: self._first_page(kind or PageKind.CALCULATOR),
            "fill_pane": lambda: self._fill_pane(kind or PageKind.CALCULATOR),
            "page_layout": lambda: self.layout.perform(document, binding.arg),
            "delete_page": document.delete_page,
            "next_page": lambda: self._turn_page(1),
            "prev_page": lambda: self._turn_page(-1),
            "move_page": lambda: document.move_page(document.page + steps),
            "move_problem": lambda: document.move_problem(document.problem + steps),
            "undo_pages": document.undo,
            "redo_pages": document.redo,
            "dialog": lambda: self._dialog(binding.arg),
            "new_document": self.new_document,
        }
        if binding.action in ("add_page", "add_problem") and not binding.arg:
            # ctrl+I, ctrl+doc, Doc > Insert > Page or Problem: choose the application first
            self._open_menu(binding.action)
            return True
        action = actions.get(binding.action)
        if action is None:
            return False
        action()
        self.retain_sheets()
        page = program_of(document.current)
        if page is not None and page.asks_name and (self.can_present() or self.gate is not None):
            page.asks_name = False
            self._show_wizard(
                new_wizard("python" if python else "", code=document.settings.code is CodeCalls.ON)
            )
        return True

    def _program_action(self, binding: Binding) -> bool:
        """The Program Editor's own actions. Open… is on a Calculator page's Menu too, and always
        opens a page of its own, so that nothing written is lost (FR-PROG-002)."""
        document = self.document
        page = program_of(document.current)
        if binding.action == "recalculate" and page is not None:  # ctrl+R there runs it
            binding = Binding("program", "run")
        if binding.action == "goto" and page is not None:  # and ctrl+G goes to a line
            binding = Binding("program", "line")
        calculator = calculator_of(document.current)
        if binding == Binding("graphs", "table") and (page is not None or calculator is not None):
            binding = Binding("program", "trace")  # ctrl+T
        if binding.action != "program":
            return False
        verb, _, rest = binding.arg.partition(":")
        session = document.problems[document.problem].session
        if verb == "choose":
            self._show_wizard(open_wizard(session.variables()))
        elif verb == "open":
            found = next((row for row in session.variables() if row.name == rest), None)
            if found is not None and document.can_add_page():
                document.add_page(PageKind.PROGRAM)
                page = program_of(document.current)
                assert page is not None
                page.open(found)
        elif page is not None:
            self._on_program(page, verb, rest)
        elif verb == "trace" and calculator is not None and calculator.pending is None:
            self._show_wizard(trace_wizard(calculator.to_trace))
        return True

    def _on_program(self, page: ProgramPage, verb: str, rest: str) -> None:
        """What is done to the program shown. Find and Go to line ask first, with no `rest`."""
        if verb in ("find", "line") and not rest:
            self._show_wizard(find_wizard(page) if verb == "find" else line_wizard(page))
            return
        actions: dict[str, Callable[[], None]] = {
            "new": lambda: page.new(*rest.split(":")),
            "language": lambda: self._translate(page, rest),
            "indent": lambda: self._set_indent(int(rest)),
            "check": lambda: page.check(store=False),
            "store": lambda: page.check(store=True),
            "find": lambda: page.find(rest),
            "line": lambda: page.go_to_line(int(rest)),
            "run": lambda: self._run_program(page),
            "trace": lambda: self._trace_program(page),
        }
        if verb in actions:
            actions[verb]()

    def _translate(self, page: ProgramPage, language: str) -> None:
        said = page.translate(language)
        if said and self.on_untranslated is not None:
            self.on_untranslated(said)

    def _follow_indent(self) -> None:
        program = program_of(self.document.current)
        if program is not None:
            program.indent = self.system.code_indent

    def _set_indent(self, spaces: int) -> None:
        """The Program Editor's Indent: for every page of code from now on, kept as a setting."""
        self.system.code_indent = spaces
        self._follow_indent()
        if self.save_system is not None:
            self.save_system()

    def _trace_program(self, page: ProgramPage) -> None:
        """As Run does, but its name goes in the Trace dialog, for its values to be put in."""
        if self._to_calculator(page):
            self._show_wizard(trace_wizard(f"{page.runs}()"))

    def _run_program(self, page: ProgramPage) -> None:
        """Store what is written, then type its name on a Calculator page, for its values to be
        put in."""
        if self._to_calculator(page):
            self.run(Binding("insert_linear", f"{page.runs}({MARK})"))

    def _to_calculator(self, page: ProgramPage) -> bool:
        """Store what is written, and go to the Problem's first Calculator page or a new one.
        False if there is a mistake in it, or no room for a page."""
        if page.mistaken or page.text != page.stored:
            page.check(store=True)
        if page.mistaken:
            return False
        document = self.document
        pages = document.problems[document.problem].pages
        found = next((n for n, each in enumerate(pages) if calculator_of(each) is not None), None)
        if found is not None:
            document.go(document.problem, found)
        elif document.can_add_page():
            document.add_page(PageKind.CALCULATOR)
        else:
            return False
        return True

    def _dialog(self, name: str) -> None:
        """A named dialog the GUI draws; Document Settings is also kept as the open `form`."""
        if name == "document_settings":
            self.form = self.settings_form()
            if self.mode.device:
                self._screen_settings(self.form)
                return
        if self.show_dialog is not None:
            self.show_dialog(name)

    def _perform(self, keyboard: Keyboard, name: str) -> bool:
        binding = keyboard.press(name)
        if binding is None:
            return False
        cased = self._cased(binding) if keyboard is self.keypad_keys else binding
        assert cased is not None
        if cased.action == "paste" and not cased.arg and self.request_paste is not None:
            self.request_paste()  # the GUI fetches the system clipboard, then pastes
            return True
        self.run(cased)
        return True


def _page_undo_state(page: Page) -> object:
    """A Calculator page's own undo state (how many undo steps it has), for telling whether it has
    changed since a page move; None on other pages, whose moves are undone after their own
    steps, as before."""
    calculator = calculator_of(page)
    return None if calculator is None else calculator.entry.depth


def _buttons(wizard: Wizard) -> tuple[str, ...]:
    """A dialog's buttons on the screen: OK alone for one that only tells (run 12 AE2)."""
    return (OK,) if wizard.notice else (OK, CANCEL)
