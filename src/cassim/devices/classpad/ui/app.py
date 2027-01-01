"""The ClassPad's Main application in Flet (SDD-16 section 4.3; slice 8e, first step).

The work area shows the history: each entry on the left and its result on the right, drawn as
maths. Clicking an entry brings it into the entry line to edit; EXE then calculates it and every
entry below it again. The status bar shows the Basic Format, `Alg Standard Real Rad`, and
tapping a word changes it. The CASSim and Doc menus are the shared ones (SDD-15).

The soft keyboard sits below the entry line, with its tabs down the left (Math1, Math2, Math3,
Trig, Var, abc, Number) as on the device; each key types at the caret
(`cassim.devices.classpad.keyboards`). The Keyboard button shows or hides it.

The Action menu inserts a command at the caret; the Interactive menu puts one in place of the
selected part of the entry line (or at the caret), asking for any other arguments in a dialog,
and runs the line (`cassim.devices.classpad.menus`).

The ⚙ menu opens Basic Format and Default Setup, and the Edit menu works on the entry line, with
Clear All Variables and Clear All asking first (`menus.EDIT`, `menus.SETTINGS`).

Graph & Table's menu bar and toolbar are those of its active window, the Graph Editor, the graph
or the table (`menus.GRAPH_MENUS`, `_graph_tools`; SDD-16 section 5.2). The Graph Editor's
selected line is a 2D line like Main's (`graph_2d`), and a line's style area opens Style
Settings. Trace and G-Solve keep the cursor keys until a Graph Editor line is tapped.

The Doc menu is the shared one (SDD-15 section 9.4; decision 0033): Open, Save and Save as keep
documents by name in the app's storage, Import and Export use `.cassim` files, and the work
is kept through a reload. A document holds the Basic Format and the entries; opening one
calculates them again (`cassim.devices.classpad.document`).

The views (SDD-15 section 8): Computer is the work area wide, with the keypad as a panel.
Handheld draws the device at its own proportions, scaled to the window (`skin`): the screen with
its menu bar, toolbar, history (the entry line is its last line, and a tapped entry is changed
in place), soft keyboard and status bar, then the icon panel, the hard keys and the keypad.
Tablet puts those keys beside the screen. There, Menu shows the application menu on the screen.
The size of the window picks the view until one is chosen. The skin is CASSim's own drawing in
the theme's colours (`keyboards.ICON_PANEL`, `HARD_KEYS`, `KEYPAD`); Shift gives the guide's
second functions.

Still to come in slice 8e: 2D input.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import math
import re
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import flet as ft
import flet.canvas as cv

from cassim import devices
from cassim.app import about, cutout, fold, sizes
from cassim.app import screen_form as form_view
from cassim.app.apart import ApartMenuBar
from cassim.app.appearance import (
    Appearance,
    AppearanceDialog,
    calculator_appearance_dialog,
)
from cassim.app.cassim_menu import (
    MARK_FONTS,
    STANDARD_VIEWS,
    SYMBOLS_FILE,
    AppMenu,
    Panel,
    fill_cassim_menu,
)
from cassim.app.extras import said, tag
from cassim.app.fit import Fitted, fits
from cassim.app.kept import Kept
from cassim.app.keyboard import in_case, key_name
from cassim.app.math_canvas import MathLine, draw
from cassim.app.orientation import SettingField, cassim_settings_dialog
from cassim.app.press import pressable
from cassim.app.saved import SavedDocuments
from cassim.app.scene_canvas import layer_shapes, scene_colours
from cassim.app.shell import BrowserOffers
from cassim.app.system_bars import steady_resize
from cassim.app.theme import readable
from cassim.core.compat.math_source import compile_math_source
from cassim.core.settings import variable_key
from cassim.device.editor import MARK
from cassim.device.editor_ast import result_row
from cassim.device.engine import LocalEngine
from cassim.device.keys import Binding
from cassim.device.lesson_file import is_tutorial
from cassim.device.lessons import Tap
from cassim.device.screen_form import CANCEL, ESCAPE, OK, ScreenForm
from cassim.device.wizard import Field
from cassim.devices.classpad import (
    HELP_PAGE,
    catalog_list,
    document,
    dynamic,
    gsolve,
    menus,
    modify,
    number_table,
    shade,
    sheet_edit,
    sketch,
    traced,
    zooms,
)
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import main as history_model
from cassim.devices.classpad import statistics as stats
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.entry import Entry2D
from cassim.devices.classpad.graph_table import (
    COLOURS,
    DEFAULT_SCALES,
    DEFAULT_THETA,
    DEFAULT_WINDOW,
    EVERYWHERE,
    GREY_COLOURS,
    GRID_COLOUR,
    GRID_DOT_COLOUR,
    INEQUALITIES,
    PARAMETRIC,
    SHADE,
    SHEET_NAMES,
    STYLES,
    Y_TYPE,
    GraphFormat,
    GraphFunction,
    GraphTable,
    Scales,
    theta_in,
)
from cassim.devices.classpad.lessons import MODIFY_PATH, gsolve_path
from cassim.devices.classpad.main import ENTRY, RESULT, Calculator, MainArea, Pair
from cassim.devices.classpad.number_table import TableCursor, TableInput
from cassim.devices.classpad.ui import skin, summary_view, tutorials
from cassim.devices.classpad.ui.conics_view import ConicsView
from cassim.devices.classpad.ui.diffeq_view import DiffEqView
from cassim.devices.classpad.ui.eactivity_view import CLOSE_STRIP, EActivityView
from cassim.devices.classpad.ui.financial_view import FinancialView
from cassim.devices.classpad.ui.graph_memory import GraphMemory
from cassim.devices.classpad.ui.graph_sheets import GraphSheets
from cassim.devices.classpad.ui.graph_strip import GraphStrip
from cassim.devices.classpad.ui.numsolve_view import NumSolveView
from cassim.devices.classpad.ui.program_view import CodeField, ProgramsView
from cassim.devices.classpad.ui.sequence_view import SequenceView
from cassim.devices.classpad.ui.spreadsheet_view import SpreadsheetView
from cassim.devices.classpad.ui.statistics_view import StatisticsView, computer_dialog
from cassim.devices.classpad.ui.summary_view import SummaryView
from cassim.devices.classpad.ui.verify_view import VerifyView
from cassim.doc.library import CURRENT_KEY
from cassim.doc.serialize import OPEN_EXTENSIONS, DocumentFileError
from cassim.doc.share import LinkTooLongError, encode_text, unpack
from cassim.graph.sampling import CompiledFunction, Viewport, Window, sample_function
from cassim.graph.scene import (
    Align,
    Box,
    Fill,
    Label,
    Layer,
    Polyline,
    Scene,
    Segments,
    Shape,
    Stroke,
)
from cassim.graph.zoom import pan_zoom, parse_window_value, window_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from cassim.app.shell import Shell
    from cassim.app.theme import Theme
    from cassim.core.results import Question
    from cassim.core.settings import Settings
    from cassim.device.keys import Action
    from cassim.device.program_trace import ProgramTrace
    from cassim.device.wizard import Wizard

# An application with a view of its own
type OtherView = (
    StatisticsView
    | SequenceView
    | SpreadsheetView
    | FinancialView
    | NumSolveView
    | DiffEqView
    | VerifyView
    | ConicsView
    | EActivityView
    | ProgramsView
)
AUTOSAVE_KEY = "autosave"  # the open document, kept through a reload
HANDHELD_WIDTH = 480  # px: the widest the Handheld view's device is drawn
KEYS_WIDTH = 440  # px: the icon panel, hard keys and keypad
SUMMARY = "Summary table"  # its toolbar button's name
_GRAPH_SPACING = 6  # between the toolbar and the two halves of Graph & Table
DYNAMIC = "Dynamic Graph"  # the toolbar button's name, and the ◆ menu's item
MAIN_APP, GRAPH_APP, MENU_APP, STAT_APP = "main", "graph", "menu", "statistics"
SEQ_APP, SHEET_APP, FIN_APP = "sequence", "spreadsheet", "financial"
NUM_APP, DIFFEQ_APP, VERIFY_APP = "numsolve", "diffeq", "verify"
CONICS_APP, EACT_APP, PROGRAM_APP = "conics", "eactivity", "program"
CONVERT = "0.5⇄½"  # the toolbar's button that shows the selected result the other way (CT25)
# The device's application menu, page one then page two, in its order (emulator screenshot
# `classpad-shots/skin-app-menu.png`; user's guide pp. 12-13). Main, Statistics and Graph &
# Table are built; the others keep their places, greyed.
# Each has a Material icon that suggests it (CASSim's own, not the device's pictures).
DEVICE_APPS = (
    ("Main", "CALCULATE"),
    ("eActivity", "EDIT_NOTE"),
    ("Statistics", "BAR_CHART"),
    ("Spreadsheet", "TABLE_CHART"),
    ("Graph & Table", "SHOW_CHART"),
    ("3D Graph", "VIEW_IN_AR"),
    ("Geometry", "CHANGE_HISTORY"),
    ("Picture Plot", "IMAGE"),
    ("Interactive DiffCalc", "STACKED_LINE_CHART"),
    ("Conics", "RADIO_BUTTON_UNCHECKED"),
    ("DiffEq-Graph", "WAVES"),
    ("NumSolve", "FUNCTIONS"),
    ("Sequence", "FORMAT_LIST_NUMBERED"),
    ("Financial", "ATTACH_MONEY"),
    ("Program", "CODE"),
    ("E-CON EA-200", "SENSORS"),
    ("Communication", "USB"),
    ("System", "SETTINGS_APPLICATIONS"),
)
FIRM = 12.0  # the contrast of a key that works, which is not to look like a greyed one
APP_LABELS = {
    MAIN_APP: "Main",
    GRAPH_APP: "Graph & Table",
    STAT_APP: "Statistics",
    SEQ_APP: "Sequence",
    SHEET_APP: "Spreadsheet",
    FIN_APP: "Financial",
    NUM_APP: "NumSolve",
    DIFFEQ_APP: "DiffEq-Graph",
    CONICS_APP: "Conics",
    EACT_APP: "eActivity",
    PROGRAM_APP: "Program",
    VERIFY_APP: "Verify",  # from Main's toolbar: not on the device's menu
}
GRAPH_HEIGHT = 240  # px: the graph window under the Graph Editor
HANDHELD_SCREEN = 560  # px: the Handheld view's screen, above the icon panel and keys
MATHS_SIZE = 18  # the history's maths, in pixels per em
ENTRY_HEIGHT = 44  # px: the 2D entry box in Computer view, at least
LONG_LABEL = 7  # characters from which a soft key's label is drawn smaller
ENTRY_MARGIN = 40  # px a long 2D entry keeps between its cursor and the window's edge
ENTRY_AHEAD = 0.2  # of the line's room kept clear after the cursor, so typing is not at the edge
ENTRY_BESIDE = 260  # px of Computer view's entry row that are not the line: buttons, padding
# Where the open soft keyboard is (SDD-15 section 8.8): on the screen, as on the device, or by
# the keys where the layout has room (`skin.keyboard_room`: above them or beside them)
ON_SCREEN, BY_KEYS = "on the screen", "by the keys"
ABOVE_KEYS, BESIDE_KEYS = skin.ABOVE_KEYS, skin.BESIDE_KEYS
# menu items drawn with the bundled symbols font after the theme's, for SetGraph's ☑ and ☐
_MARKED = ft.ButtonStyle(text_style=ft.TextStyle(font_family_fallback=MARK_FONTS))
_STATUS_ITEMS = ("assistant", "format", "domain", "angle")  # the status bar's words, in order
_ASSISTANT_QUESTION = (
    "In Assist an entry is shown as you typed it, not worked out, so you can do algebra a step "
    "at a time. Use simplify, expand or another command to work something out."
)
SAVE_DATA = "Save Data"  # Table to List's dialog, the device's title (check 6, AV15)
INPUT_TEXT = "Input Text"  # Sketch ▸ Text's dialog, the device's title (check 3, N6)
_STATUS_TIPS = {
    "assistant": "Alg works an entry out, Assist shows it a step at a time: click to change",
    "format": "Standard or Decimal: click to change",
    "domain": "Real or Complex: click to change",
    "angle": "Radian, Degree or Grad: click to change",
}


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):
        control.update()


def menu_panel_style(theme: Theme, level: int) -> ft.MenuStyle:
    """The look of a menu's open panel at `level` (1: a panel opened from the menu bar; 2 and
    deeper: one opened from an item of the panel before it). Every panel has an outline and a
    shadow, and a deeper one is raised: lighter, with an accent outline, so where it is drawn
    over the panels before it, as on a phone's narrow screen, its edge is clear and its items
    are not read as theirs."""
    raised = level > 1
    return ft.MenuStyle(
        bgcolor=theme.home_card if raised else None,
        side=ft.BorderSide(2, theme.panel_accent) if raised else ft.BorderSide(1, theme.chip_edge),
        elevation=8 + 4 * (level - 1),
        shadow_color=theme.shadow,
        shape=ft.RoundedRectangleBorder(radius=4),
    )


def style_menu_panels(controls: Sequence[ft.Control], theme: Theme, level: int = 1) -> None:
    """Give every submenu among `controls`, and every submenu inside them, its level's panel
    style (`menu_panel_style`); `controls` are a menu bar's menus at `level` 1."""
    for control in controls:
        if isinstance(control, ft.SubmenuButton):
            control.menu_style = menu_panel_style(theme, level)
            style_menu_panels(control.controls, theme, level + 1)


class ClassPadApp:
    """The mounted ClassPad app: Main only, for now."""

    gate: tutorials.LessonRun | None = None  # a lesson open: it judges each key
    answer_up = False  # `show_answer`'s dialog is open
    glow = ""  # the label of the key a lesson points at
    typed_at: tuple[object, ...] = ()  # where the last key left the cursor
    tracing: ProgramTrace | None = None  # a program's trace, in place of all the rest
    entry_offset = 0.0  # where the 2D entry's scrolling row is scrolled to, in pixels

    menus_watched: tuple[int, ...] = ()  # the menus on the bars that Back has been told of

    def __init__(self, shell: Shell) -> None:
        self.shell = shell
        self.page = shell.page
        self.appearance: Appearance = getattr(shell, "appearance", None) or Appearance()
        engine = (shell.engine() if hasattr(shell, "engine") else None) or LocalEngine(CLASSPAD)
        self.main_calculator = Calculator(engine, set_up=self.use_settings)
        self.area = MainArea()
        self.editing: int | None = None  # the history entry the entry line is changing
        self.chosen: history_model.Chosen | None = None  # the selected entry or result (CT10)
        # Main's entry line with templates (2D input), drawn by the shared maths editor; the
        # Line key swaps it for `self.entry`, the text field of line input
        self.line_input = False
        self.entry2d = Entry2D()
        self.math_entry = ft.Container(alignment=ft.Alignment.CENTER_LEFT)
        self.busy = False  # an entry is on the engine
        # variables stored by an application and not by an entry: the document keeps them
        self.stored: set[str] = set()
        self.selection = (0, 0)  # the entry line's selection, as its last event reported it
        self.keyboard_name = "Math1"
        self.letters_typed = 0  # how many letter keys have been pressed in a row
        self.var_letter = ""  # the Var keyboard's letter just typed, or nothing
        self.capitals = False  # CAPS on the Var and abc keyboards
        self.catalog_form = catalog_list.FORMS[0]  # the Catalog keyboard's Form
        self.catalog_letter = ""  # the letter its list starts from
        self.catalog_page = 0  # which six letter buttons show
        self.catalog_chosen = ""  # the line selected: a second tap, or INPUT, types it
        # One list kept for the app's life: a new one each refresh would scroll back to its top
        self.catalog_view = ft.ListView(spacing=0)
        # The 2D entry's scrolling row, kept between keys, and where it is scrolled to
        self.entry_row = ft.Row(
            scroll=ft.ScrollMode.AUTO, spacing=0, on_scroll=self._entry_scrolled
        )
        self.shift = False  # Shift waits for the next hard key
        width, height = self.page.width, self.page.height
        self.view = sizes.starting_view(width, height, fallback=sizes.TABLET)
        self.view_chosen = False  # the size picks the view until the person chooses one
        self.landscape = sizes.is_landscape(width, height)
        self.keypad_shown = False  # the keypad panel in Computer view
        self.plan = skin.plan(self.view, width, height)  # the skin's scale (Handheld, Tablet)
        self.laid_out_for_touch = False  # whether the layout is a tablet's (a finger)
        # Scale instead of rebuild (SDD-15 section 8.6): the device as laid out, in its box
        # that scales it, and its screen, whose height a phone's resize changes; each kept for
        # the app's life (`Fitted.hold`)
        self.device_box = Fitted(ft.Container(), 0, 0)
        self._init_split()
        self.screen_frame = ft.Container(clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self._init_graph_state()
        self.app_name = MAIN_APP  # the application on the screen
        # `autosaved` is the text last kept for a reload, so an unchanged one is not written
        self.doc_name, self.autosaved = document.UNTITLED, ""
        self.restored = False  # the document kept for a reload has been read back
        self.tutorials = tutorials.Tutorials(self)
        # A calculator's dialog on the device's screen (Handheld and Tablet; decision 0047),
        # where its rows are scrolled to, what opens it in Computer view's dialog with what was
        # typed, and whether a lesson fills it in (View Window, Table Input)
        self.screen_form: ScreenForm | None = None
        self.form_scroll = form_view.FormScroll()
        self.form_layer = ft.Container(visible=False, left=0, top=0, right=0)
        self.type_palette = ft.Container(visible=False)  # the Graph Editor's ▼ beside y= (O7)
        self.type_palette_open = False
        self._reopen: Callable[[dict[str, str]], object] | None = None
        self.lesson_form = False
        self.saved = SavedDocuments(
            self.page,
            shell,
            dump=self._dump,
            load=self._load_saved,
            changed=self._saved_changed,
            said=lambda text: shell.notice("Saved", text),
        )
        self._build()
        self._make_views()

    def _make_views(self) -> None:
        """The applications with a view of their own."""
        self.stat = StatisticsView(self)  # the Statistics application
        self.seq = SequenceView(self)  # the Sequence application
        self.sheet = SpreadsheetView(self)  # the Spreadsheet application
        self.fin = FinancialView(self)  # the Financial application
        self.num = NumSolveView(self)  # the Numeric Solver
        self.diffeq = DiffEqView(self)  # the Differential Equation Graph application
        self.verify = VerifyView(self)  # Verify, from Main's toolbar
        self.conics = ConicsView(self)
        self.program = ProgramsView(self)  # the Program application
        self.eact = EActivityView(self)

    def _init_graph_state(self) -> None:
        """Graph & Table's state: the graphs, the window, the table, the zooms and sketches."""
        self.graph = GraphTable(picture={})  # nothing drawn till the draw button
        self.table_input = TableInput()  # 1, 5 and 1 (check 2, row I13)
        # the table's x values once a row was typed over, put in or taken out
        self.table_rows: list[float] | None = None
        self.linked = False  # ◆ ▸ Link: the graph over the table, its pointer on the cursor's row
        self.link_graph = ft.Container(clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.link_box = ft.Container(
            self.link_graph, visible=False, expand=True, alignment=ft.Alignment.BOTTOM_LEFT
        )
        self.graph_place = "lower"  # where the graph is on the page: "lower", "link" or ""
        self.memory = GraphMemory(self)  # File ▸ Save and Open Graph Memory
        self.sheets = GraphSheets(self)  # the Graph Editor's tabs
        self.graph_strip = GraphStrip(self)  # an eActivity's strip that has this screen
        self.summary = SummaryView(self)  # the Summary Table, in the lower half
        self.table_cursor = TableCursor()
        self.lower = "graph"  # what Graph & Table's lower half shows: "graph" or "table"
        self.table_active = False  # the table, not the Graph Editor, has the cursor keys
        self.table_kept: tuple[object, list[number_table.Column]] | None = None
        self.zoom_factors = (zooms.DEFAULT_FACTOR, zooms.DEFAULT_FACTOR)  # x and y (Factor)
        self.previous_window: Window | None = None  # before the last Zoom (Previous)
        self.previous_scales = DEFAULT_SCALES
        self.original_window = DEFAULT_WINDOW  # the one last set in View Window (Original)
        self.original_scales = DEFAULT_SCALES
        # ∫dx's shaded areas: (graph, lower, upper), kept till the graph is drawn again (row I5)
        self.shaded: list[Shaded] = []
        self.intersection_items: list[ft.MenuItemButton] = []  # greyed with one graph drawn
        self.table_drag_at: tuple[float, float] | None = None  # where a drag on the table is
        self.box_zoom = False  # Zoom Box: a drag draws the box rather than moving the graph
        self.box_from: tuple[float, float] | None = None
        self.box_to: tuple[float, float] | None = None
        self.sketches: list[sketch.Mark] = []  # Analysis ▸ Sketch's marks, till the graph changes
        self.question_dialog: ft.AlertDialog | None = None  # a program's, in Computer view
        self.sketch_tool: str | None = None  # Plot or Line, waiting for taps on the graph
        self.sketch_words = ""  # Sketch ▸ Text's words, waiting for the tap that places them
        self.sketch_taps: list[tuple[float, float]] = []
        self.sketch_message = ""  # a line's equation, along the bottom

    @property
    def theme(self) -> Theme:
        return self.appearance.theme

    # ---- building ---------------------------------------------------------------------------

    def _build(self) -> None:
        self.cassim_menu = ft.SubmenuButton(content="CASSim")
        self.refresh_cassim_menu()
        self.doc_menu = ft.SubmenuButton(
            content="Doc",
            controls=[  # the shared sections (SDD-15 section 9.4)
                ft.MenuItemButton(content="New", on_click=lambda _: self.new_file()),
                ft.MenuItemButton(content="Open…", on_click=lambda _: self.open_saved()),
                ft.MenuItemButton(content="Save", on_click=lambda _: self.save()),
                ft.MenuItemButton(content="Save as…", on_click=lambda _: self.save_as()),
                ft.Divider(height=1, thickness=1),
                ft.MenuItemButton(content="Import file…", on_click=lambda _: self.import_file()),
                ft.MenuItemButton(
                    content="Export file…", on_click=lambda _: self.page.run_task(self.export_file)
                ),
                ft.MenuItemButton(content="Share link…", on_click=lambda _: self.share_link()),
            ],
        )
        self.settings_menu = ft.SubmenuButton(
            content=ft.Icon(ft.Icons.SETTINGS, size=18),
            tooltip="Settings",
            controls=self._choices(menus.SETTINGS, self.settings_action),
        )
        self.edit_menu = ft.SubmenuButton(
            content="Edit", controls=self._choices(menus.EDIT, self.edit_action)
        )
        self.undo_text: str | None = None  # Undo/Redo swaps the entry line with this
        self.action_menu = ft.SubmenuButton(
            content="Action", controls=self._menu_controls(menus.ACTION, self.insert_command)
        )
        self.interactive_menu = ft.SubmenuButton(
            content="Interactive",
            controls=self._menu_controls(
                menus.INTERACTIVE, lambda item: self.interact(item.command)
            ),
        )
        self.menus_open = 0  # the menu bar's menus showing: their keys are not the entry line's
        for menu in (
            self.cassim_menu,
            self.doc_menu,
            self.settings_menu,
            self.edit_menu,
            self.action_menu,
            self.interactive_menu,
        ):
            menu.on_open = lambda _: self._menu_shown(1)
            menu.on_close = lambda _: self._menu_shown(-1)
        self.dialog_values: dict[str, ft.TextField | ft.Dropdown] = {}
        self.dialog_problems = ft.Text("", size=13)
        self.interacting = ("", 0, 0)  # the entry line and selection an Interactive item acts on
        self.status_words: dict[str, ft.Text] = {}
        self.status_boxes: dict[str, ft.Container] = {}
        self.status_bar = ft.Row(
            [self._status_item(item) for item in _STATUS_ITEMS], spacing=4, tight=True
        )
        self.history = ft.ListView(expand=True, spacing=6, padding=12, auto_scroll=True)
        self.entry = ft.TextField(
            hint_text="Type an entry, then EXE (Enter)",
            expand=True,
            dense=True,
            autofocus=True,
            on_submit=lambda _: self._enter(),
            on_change=lambda _: self._field_changed(),
            on_selection_change=self._selected,
        )
        self.editing_label = ft.Text("", size=12, visible=False)
        self._build_buttons()
        self.keyboard_tabs = ft.Column(spacing=3, tight=True)
        self.keyboard_keys = ft.Column(spacing=3, tight=True)
        self.keyboard_panel = ft.Container(
            ft.Row(
                [self.keyboard_tabs, self.keyboard_keys],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.START,
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )
        # The document's name, with * while it has changes not saved (FR-DOC-010)
        self.doc_label = ft.Text("", size=13, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.screen = ft.Container(self.history, expand=True, border_radius=6)
        self.main_part = ft.Column(
            [
                self.screen,
                ft.Row([self.editing_label, self.stop_editing_button], spacing=8),
                ft.Row(
                    [self.entry_line, self.exe_button, self.cancel_button, self.keyboard_button],
                    spacing=8,
                ),
                self.keyboard_panel,
            ],
            spacing=6,
            expand=True,
        )
        self._build_graph_part()
        self.body = ft.Container(self.main_part, expand=True)
        self.app_tabs = ft.Row(spacing=4, tight=True)  # Main and Graph & Table
        self.screen_column = ft.Column(
            [
                ft.Row(
                    [
                        ft.MenuBar(
                            controls=[
                                self.cassim_menu,
                                self.doc_menu,
                                self.settings_menu,
                                self.edit_menu,
                                self.action_menu,
                                self.interactive_menu,
                            ]
                        ),
                        self.app_tabs,
                        self.doc_label,
                    ],
                    spacing=12,
                    wrap=True,  # a handheld's width puts the tabs on a second line
                ),
                self.body,
                self.status_bar,
            ],
            spacing=6,
            expand=True,
        )
        # The skin's keys (Handheld and Tablet; a panel in Computer view): the icon panel under
        # the screen, the hard keys, and the keypad (digest section 2.1)
        self.icon_row, self.hard_row = (
            ft.Row(spacing=4, run_spacing=4, wrap=True) for _ in range(2)
        )
        # As last drawn: the history's rows by number, and the keypad and the soft keyboard
        self.kept_pairs, self.kept_keys, self.kept_tabs = Kept(), Kept[None](), Kept[ft.Control]()
        self.keypad = ft.Column(spacing=4, tight=True)
        # Graph & Table's menus on the device's menu bar (the ⚙ menu is shared)
        self.zoom_menu = ft.SubmenuButton(content="Zoom", controls=self._zoom_items())
        self.analysis_menu = ft.SubmenuButton(content="Analysis", controls=self._analysis_menu())
        self.analysis: Analysis | None = None  # Trace or a G-Solve item on the graph
        self.editor_focused = False  # a Graph Editor line has the keys: the editor is active
        self.debug = False  # `#/classpad/debug` prints results for the end-to-end tests
        # each device menu and its label (the ⚙ menu has an icon)
        self.device_menus: dict[ft.SubmenuButton, str] = {
            self.settings_menu: "",
            self.edit_menu: "Edit",
            self.action_menu: "Action",
            self.interactive_menu: "Interactive",
            self.zoom_menu: "Zoom",
            self.analysis_menu: "Analysis",
        }
        self._build_graph_menus()
        self.device = False  # Handheld or Tablet: the skin is drawn
        self.app_menu_part = ft.ListView(expand=True)  # the application menu on the screen
        self.graph_line = "y1"  # the Graph Editor's selected line
        # The line type the toolbar's button shows, and whether the selected line's second row
        # (a parametric line's yt) has the keys (check 4, P12)
        self.graph_kind, self.graph_part2 = "y=", False
        self.keyboard_before = True  # the soft keyboard to show again after the menu
        self.device_menu_row = ft.Container()  # the screen's menu bar (Handheld, Tablet)
        self.device_toolbar = ft.Container()  # and its toolbar
        self.root = ft.Container(padding=8, expand=True)
        self._arrange()

    def _build_graph_menus(self) -> None:
        """Graph & Table's menu bar: each window's menus (`menus.GRAPH_MENUS`), Zoom and
        Analysis being the graph's."""
        self.window_menus: dict[str, list[ft.SubmenuButton]] = {}
        for window, bar in menus.GRAPH_MENUS.items():
            shown: list[ft.SubmenuButton] = []
            for label, choices in bar:
                menu = {"Zoom": self.zoom_menu, "Analysis": self.analysis_menu}.get(label)
                if menu is None:
                    menu = ft.SubmenuButton(
                        content=label, controls=self._choices(choices, self.graph_menu_action)
                    )
                    self.device_menus[menu] = label
                    menu.on_open = lambda _: self._menu_shown(1)
                    menu.on_close = lambda _: self._menu_shown(-1)
                shown.append(menu)
            self.window_menus[window] = shown
        # Both bars are left out of the page's updates: `menus_changed` has them sent. Computer
        # view's has CASSim's menus, then the app's; the screen's has the app's
        self.computer_bar, self.device_bar = ApartMenuBar(controls=[]), ApartMenuBar(controls=[])
        self.device_bar_row = ft.Row([self.device_bar])
        self.menus_changed = True
        self.tool_page = 0  # the device's toolbar shows its first buttons, or (▶) the rest

    def _arrange(self) -> None:
        """Lay out the view (SDD-15 section 8; SDD-16 section 4.3). Computer: the work area
        wide, with the keypad as a panel beside it. Handheld and Tablet: the device, drawn at
        its own proportions and scaled to the window (`skin`), with the keys under the screen
        or beside it."""
        if self.tracing is not None:  # it has the window to itself
            wide, high = self._page_room()
            self.root.padding = self._padded(0)
            self.root.content = self.program.draw_trace((wide or 1000.0, high or 700.0))
        else:
            self._arrange_view()

    def _arrange_view(self) -> None:
        self._choose_split()
        lesson = self.tutorials
        width, height = self._room_beside_lesson()
        self.plan, keys_scale = self._plans(width, height)
        self._style_menus()
        self._style_cassim_menus()
        self._style_entry()
        if not self.device:
            self._arrange_computer()
            return
        theme, plan = self.theme, self.plan
        px = plan.px
        self.keys_room = skin.keyboard_room(plan, self.split)
        by_keys = self.keyboard_by_keys()
        self.main_part.controls = [self.screen, self.program_output]
        self.main_part.spacing = 0
        self.screen.border_radius = 0
        self.screen.border = ft.Border.all(1, theme.chip_edge)
        self.screen.margin = ft.Margin.symmetric(horizontal=px(2))
        self.history.padding = ft.Padding.symmetric(horizontal=px(4), vertical=px(2))
        self.history.spacing = px(2)
        self.status_bar.spacing = px(10)
        # A dialog on the screen lies over the menu bar, toolbar and work area, leaving the
        # soft keyboard free to type into it (`classpad-shots/I0-default-window-top.png`)
        screen = self.screen_frame
        screen.content = ft.Stack(
            [
                ft.Column(
                    [
                        self.device_menu_row,
                        self.device_toolbar,
                        self.body,
                        *([] if by_keys else [self.keyboard_panel]),
                        ft.Container(
                            self.status_bar,
                            height=px(skin.STATUS_H),
                            alignment=ft.Alignment.CENTER_LEFT,
                            padding=ft.Padding.symmetric(horizontal=px(4)),
                            border=ft.Border.only(top=ft.BorderSide(1, theme.chip_edge)),
                        ),
                    ],
                    spacing=0,
                ),
                self.type_palette,
                self.form_layer,
            ],
            fit=ft.StackFit.EXPAND,
        )
        screen.width, screen.height, screen.bgcolor = (
            px(skin.SCREEN_W),
            px(plan.screen_h),
            theme.screen,
        )
        self._size_bars()
        glass = ft.Container(
            ft.Column([screen, self.icon_row], spacing=0, tight=True),
            padding=px(skin.BEZEL),
            border_radius=px(14),
            bgcolor=theme.key_edge,
        )
        keys = self._device_keys(by_keys and self.keys_room == ABOVE_KEYS)
        if self.split is not None:
            return self._arrange_split(self.split, glass, keys, keys_scale)
        parts: list[ft.Control] = [glass, keys]
        brand = self._brand_strip()
        body = (
            ft.Row(
                parts,
                spacing=px(skin.GAP),
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
            if plan.side_by_side
            else ft.Column(parts, spacing=px(skin.GAP), tight=True)
        )
        device = ft.Container(
            ft.Column([brand, body], spacing=0, tight=True),
            padding=ft.Padding.only(
                left=px(skin.BODY_PAD), right=px(skin.BODY_PAD), bottom=px(skin.BODY_PAD)
            ),
            border_radius=px(28),
            bgcolor=theme.home_card,
            border=ft.Border.all(px(skin.EDGE), theme.chip_edge),
        )
        above: list[ft.Control] = []
        if not plan.menus_on_device:  # a phone has them on the body, and no bar
            above = [
                ft.Row(
                    [ft.MenuBar(controls=[self.cassim_menu, self.doc_menu]), self.doc_label],
                    spacing=12,
                    height=skin.BAR_H,
                )
            ]
        self.root.padding = self._device_padding()
        self.device_box.hold(device, *map(px, skin.device_size(plan)))
        fitted = self.device_box.control
        shown: list[ft.Control] = [ft.Row([fitted], alignment=ft.MainAxisAlignment.CENTER)]
        if lesson.on and lesson.beside:
            shown = [
                ft.Row(
                    [fitted, lesson.box],
                    spacing=tutorials.GAP,
                    alignment=ft.MainAxisAlignment.CENTER,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                )
            ]
        column = ft.Column(
            [*above, *shown],
            spacing=0,
            scroll=ft.ScrollMode.AUTO if plan.scrolls else None,  # a drag is the graph's
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            expand=True,
        )
        self.root.content = column
        if lesson.on and not lesson.beside:
            # Over the device (SDD-17 section 3.3): the lesson covers the screen down to the
            # soft keyboard, which stays free with the keys below it
            keyboard = self._keyboard_on_screen_h()
            screen = skin.EDGE + skin.BRAND_H + skin.BEZEL + plan.screen_h - skin.STATUS_H
            lesson.frame.cover = (skin.BAR_H if above else 0) + px(screen - keyboard)
            self.root.content = lesson.frame.layered(column)

    def _size_bars(self) -> None:
        """The screen's menu bar, toolbar and soft keyboard at the device's sizes."""
        px = self.plan.px
        self.device_menu_row.height = px(skin.MENU_H)
        self.device_toolbar.height = px(skin.TOOL_H)
        self.keyboard_panel.height = px(skin.KEYBOARD_H)
        self.keyboard_panel.padding = ft.Padding.symmetric(horizontal=px(3), vertical=px(3))

    def _device_keys(self, above: bool) -> ft.Control:
        """The hard keys and the keypad, with the soft keyboard above them when `above` (SDD-15
        section 8.8). Beside the screen the keys stay where they were, centred on the glass,
        and the keyboard takes the room above them; a split's part fits them all."""
        px, plan = self.plan.px, self.plan
        keys = ft.Column(
            [*([self.keyboard_panel] if above else []), self.hard_row, self.keypad],
            spacing=px(skin.GAP),
            tight=True,
            width=px(skin.KEYS_W),
        )
        if not above or self.split is not None:
            return keys
        glass_h = plan.screen_h + skin.ICON_H + 2 * skin.BEZEL
        top = max(0.0, (glass_h - skin.KEYS_H) / 2 - skin.KEYBOARD_ABOVE)
        return ft.Container(keys, padding=ft.Padding.only(top=px(top)), height=px(glass_h))

    def _init_split(self) -> None:
        """The screen and the keys apart (a fold, a phone on its side; `cassim.app.fold`): the
        keys in a box of their own, scaled to their part, and the two parts, each its rect's
        size; `split` is the last layout's (None: none), `picked` a view chosen from the menu
        in this session (a foldable's split gives way to it)."""
        self.keys_box = Fitted(ft.Container(), 0, 0)
        self.split_screen = ft.Container(alignment=ft.Alignment.TOP_CENTER)
        self.split_keys = ft.Container(alignment=ft.Alignment.CENTER)
        self.split: fold.Split | None = None
        self.segment: fold.Rect | None = None  # Handheld view's one segment of a foldable
        self.split_said = ""  # the last `CASSIM: SPLIT` line printed
        self.picked = False
        self.laid_out_segments: tuple[tuple[float, float, float, float], ...] = ()
        self.laid_out_insets: tuple[float, float, float, float] = cutout.NO_INSETS
        # Where the soft keyboard goes when open (for the session), and whether the layout has
        # room for it by the keys (`skin.keyboard_room`, "" for none: it is on the screen)
        self.keyboard_place = ON_SCREEN
        self.keys_room = ""

    def _choose_split(self) -> None:
        """A fold splits the device, unless a view was picked (Tutorials keeps Handheld)."""
        self.laid_out_for_touch = self.offers.touch
        if not self.tutorials.on:
            self.view = fold.fold_view(
                self.view,
                self.page.width,
                self.page.height,
                self.offers.segments,
                picked=self.picked,
            )
        self.laid_out_segments = self.offers.segments
        self.laid_out_insets = self._insets()
        self.device = self.view != sizes.COMPUTER
        self.split = self.find_split() if self.device else None
        self.segment = self.find_segment() if self.device and self.split is None else None
        said = (
            fold.describe_one(self.segment, self.segment, beside=False)
            if self.segment is not None
            else fold.describe(self.split)
        )
        if self.debug and said != self.split_said:  # the browser tests read it
            self.split_said = said
            print(f"CASSIM: SPLIT {said}", flush=True)

    def _plans(self, width: float | None, height: float | None) -> tuple[skin.Plan, float]:
        """The skin's plan for the room, and the keys' own scale (the plan's but in a split)."""
        if self.split is not None:
            return skin.split_plan(self.split)
        plan = skin.plan(self.view, width, height, touch=self.laid_out_for_touch)
        return plan, plan.scale

    def find_split(self) -> fold.Split | None:
        """The screen and the keys apart (SDD-15 section 8.7): either side of a foldable's
        fold, or on a phone on its side in Tablet view (or in a lesson, which is in Handheld
        view); None for the view's usual layout."""
        return fold.split_for(
            self.page.width,
            self.page.height,
            self.offers.segments,
            view=sizes.TABLET if self.tutorials.on else self.view,
            keys_ratio=skin.SPLIT_KEYS_W / skin.SPLIT_KEYS_H,
            margin=skin.PHONE_MARGIN,
            insets=self._insets(),
        )

    def _device_padding(self) -> ft.Padding | float:
        """Round the device in Handheld and Tablet view: a margin, and in Handheld view on a
        foldable the rest of the page outside its one segment, left bare."""
        margin = skin.PHONE_MARGIN if self.plan.menus_on_device else skin.MARGIN
        top, right, bottom, left = self._insets()
        if self.segment is not None and self.page.width and self.page.height:
            top, right, bottom, left = fold.widest(
                (top, right, bottom, left),
                fold.outside(self.segment, self.page.width, self.page.height),
            )
        return ft.Padding.only(
            top=top + margin, right=right + margin, bottom=bottom + margin, left=left + margin
        )

    def cs(self, size: float) -> float:
        """A size of Computer view's text at Appearance > Text size (NFR-USE-003): the work
        area, its entry line, the status bar, tables and graph labels. Handheld and Tablet draw
        the device at the scale that fits the window, so their text keeps that scale."""
        # the dialog's while it previews one; up to 150% (`CALCULATOR_TEXT_SIZE`)
        return size * self.appearance.calculator_text_scale

    def _insets(self) -> tuple[float, float, float, float]:
        """The safe area kept clear on an installed phone with Avoid cutout on (one choice for
        every app: `cassim.app.cutout`); none otherwise, and the app draws into the strips."""
        return cutout.insets(self.shell, phone=sizes.page_is_phone(self.page))

    def _padded(self, margin: float) -> ft.Padding:
        """`margin` round the root, outside the safe area kept clear."""
        top, right, bottom, left = self._insets()
        return ft.Padding.only(
            top=top + margin, right=right + margin, bottom=bottom + margin, left=left + margin
        )

    def _page_room(self) -> tuple[float | None, float | None]:
        """The page's width and height, less the safe area kept clear."""
        top, right, bottom, left = self._insets()
        width, height = self.page.width, self.page.height
        return (
            max(1.0, width - left - right) if width else width,
            max(1.0, height - top - bottom) if height else height,
        )

    def toggle_cutout(self) -> None:
        """CASSim > Avoid cutout, on an installed phone: clear of the camera cutout, or under
        it again."""
        self.shell.toggle_avoid_cutout()
        self._relayout()

    def find_segment(self) -> fold.Rect | None:
        """Handheld view on a foldable: the one segment the device is drawn in, sized to it as
        on a phone, the other left free (SDD-15 section 8.7); None otherwise."""
        return fold.handheld_segment(
            self.view, self.page.width, self.page.height, self.offers.segments
        )

    def _arrange_split(
        self, split: fold.Split, glass: ft.Control, keys: ft.Control, keys_scale: float
    ) -> None:
        """The screen's part: the body's strip with CASSim's menus over the glass, as large as
        the part allows; the keys' part: the keys on a body of their own, as large as theirs
        allows (drawn at the screen's scale and scaled, `keys_box`); nothing in the fold."""
        theme, plan, lesson = self.theme, self.plan, self.tutorials
        px, margin = plan.px, skin.PHONE_MARGIN

        def body(content: ft.Control, *, strip: bool) -> ft.Container:
            pad = px(skin.BODY_PAD)
            return ft.Container(
                content,
                padding=ft.Padding.only(left=pad, right=pad, bottom=pad, top=0 if strip else pad),
                border_radius=px(28),
                bgcolor=theme.home_card,
                border=ft.Border.all(px(skin.EDGE), theme.chip_edge),
            )

        screen = body(ft.Column([self._brand_strip(), glass], spacing=0, tight=True), strip=True)
        self.device_box.hold(screen, *map(px, skin.split_screen_size(plan)))
        room, by_keys = self.keys_room, self.keyboard_by_keys()
        keys = body(keys, strip=False)
        if room == BESIDE_KEYS:  # a tabletop fold: at the keys' left, its room kept when closed
            board = body(self.keyboard_panel, strip=False) if by_keys else ft.Container()
            board.width = px(skin.SPLIT_BOARD_W)
            board.height = px(skin.SPLIT_BOARD_H)
            keys = ft.Row(
                [board, keys],
                spacing=px(skin.GAP),
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.END,
            )
        elif room == ABOVE_KEYS and by_keys:
            keys_scale = skin.split_keys_scale(split, ABOVE_KEYS)
        natural = skin.split_keys_size(room if room == BESIDE_KEYS or by_keys else "")
        self.keys_box.hold(keys, *map(px, natural))
        self.keys_box.fit(keys_scale / plan.scale)
        self.split_keys.alignment = (  # the keys at the right, the keyboard at their left
            ft.Alignment.CENTER_RIGHT if room == BESIDE_KEYS else ft.Alignment.CENTER
        )
        for slot, rect in ((self.split_screen, split.screen), (self.split_keys, split.keys)):
            slot.width, slot.height, slot.padding = rect[2], rect[3], margin
        shown: ft.Control = self.device_box.control
        if lesson.on:  # over the screen's part, which keeps the keys free
            frame = lesson.frame
            frame.place(beside=False, width=split.screen[2] - 2 * margin, height=split.screen[3])
            keyboard = self._keyboard_on_screen_h()
            frame.cover = px(skin.EDGE + skin.BRAND_H + skin.BEZEL + plan.screen_h - keyboard)
            shown = frame.layered(
                ft.Column([shown], horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            )
        self.split_screen.content = shown
        self.split_keys.content = self.keys_box.control
        gap = (
            ft.Container(width=split.gap) if split.side_by_side else ft.Container(height=split.gap)
        )
        parts: list[ft.Control] = [self.split_screen, gap, self.split_keys]
        self.root.padding = self._padded(0)
        self.root.content = (
            ft.Row(parts, spacing=0, vertical_alignment=ft.CrossAxisAlignment.START)
            if split.side_by_side
            else ft.Column(parts, spacing=0)
        )

    def _room_beside_lesson(self) -> tuple[float | None, float | None]:
        """The window's room for the device: all of it, or with Tutorials on what the panel
        leaves beside the device; in a narrow window the panel goes over the device, which
        keeps all of it (SDD-17 section 3)."""
        width, height = self.page.width, self.page.height
        if self.segment is not None:  # Handheld view in one segment of a foldable
            return self.segment[2], self.segment[3]
        width, height = self._page_room()
        lesson = self.tutorials
        if not lesson.on:
            return width, height
        frame, gap = lesson.frame, tutorials.GAP
        compact = sizes.page_is_phone(self.page) or self.laid_out_for_touch  # no bar above
        room_h = (height or 0) - 2 * skin.MARGIN - (0 if compact else skin.BAR_H)
        if lesson.beside:
            room_w = (width or 0) - 2 * skin.MARGIN - gap - skin.MIN_DEVICE_W
            frame.place(beside=True, width=room_w, height=room_h)
            return max(1, (width or 0) - frame.width - gap), height
        frame.place(beside=False, width=(width or 0) - 2 * skin.MARGIN, height=room_h)
        return width, height

    def _style_cassim_menus(self) -> None:
        """CASSim's own menus: small on the body on a phone or tablet, ordinary in the bar
        above with a mouse, and always in Computer view."""
        on_device = self.device and self.plan.menus_on_device
        px = self.plan.px
        compact = ft.ButtonStyle(
            padding=ft.Padding.symmetric(horizontal=px(6)),
            visual_density=ft.VisualDensity.COMPACT,
            shape=ft.RoundedRectangleBorder(radius=px(6)),
        )
        for menu, label in ((self.cassim_menu, "CASSim"), (self.doc_menu, "Doc")):
            weight = ft.FontWeight.BOLD if label == "CASSim" else None
            menu.style = compact if on_device else None
            menu.content = ft.Text(label, size=px(12), weight=weight) if on_device else label
        if not on_device:
            self.doc_label.size = 13

    def _brand_strip(self) -> ft.Control:
        """The strip at the top of the body, where the device has its maker's name: CASSim's
        name, or on a phone or tablet CASSim's own menus and the document's name, since they
        show no bar above the device (SDD-15 section 8)."""
        px, theme = self.plan.px, self.theme
        if self.plan.menus_on_device:
            self.doc_label.size = px(11)
            content: ft.Control = ft.Row(
                [
                    ft.MenuBar(
                        controls=[self.cassim_menu, self.doc_menu],
                        style=ft.MenuStyle(
                            padding=0,
                            bgcolor=theme.home_card,
                            elevation=0,
                            shape=ft.RoundedRectangleBorder(radius=0),
                        ),
                    ),
                    ft.Container(self.doc_label, expand=True),
                ],
                spacing=px(4),
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            content = ft.Text(
                about.product_name(), size=px(12), weight=ft.FontWeight.BOLD, opacity=0.6
            )
        return ft.Container(
            content,
            height=px(skin.BRAND_H),
            alignment=ft.Alignment.CENTER_LEFT,
            padding=ft.Padding.only(left=px(4)),
        )

    def _refit(self) -> bool:
        """Scale instead of rebuild (SDD-15 section 8.6): a resize of the page that keeps the
        layout's shape (the view, the keys under or beside the screen, the menus, scrolling,
        no lesson) and changes the device's scale only a little (`cassim.app.fit.fits`) keeps
        the device as it was laid out and scales it; a phone's screen takes the new height in
        its own pixels. Nothing is built again; False when it must be laid out again."""
        box, frame, old = self.device_box, self.screen_frame, self.plan
        if not self.device or self.tutorials.on:
            return False
        if self.split is not None or self.find_split() is not None:
            return False  # a split is laid out again (`_arrange_split`)
        if self.segment is not None or self.find_segment() is not None:
            return False  # so is Handheld view in one segment of a foldable
        new = skin.plan(self.view, *self._page_room(), touch=self.offers.touch)
        shape = (new.side_by_side, new.menus_on_device, new.scrolls, self.offers.touch)
        built = (old.side_by_side, old.menus_on_device, old.scrolls, self.laid_out_for_touch)
        if shape != built or not fits(old.scale, new.scale):
            return False
        taller = new.screen_h != old.screen_h
        self.plan = dataclasses.replace(new, scale=old.scale)  # drawn as laid out, scaled
        frame.height = self.plan.px(new.screen_h)
        width, height = skin.device_size(self.plan)
        box.natural = (self.plan.px(width), self.plan.px(height))
        box.fit(new.scale / old.scale)
        if taller and (self.app_name != MAIN_APP or self.screen_form is not None):
            self.refresh()  # a graph, table or dialog on the screen is drawn to its height
        _safe_update(self.page)
        return True

    def _arrange_computer(self) -> None:
        """Computer view: the menus, the work area and its entry line, the status bar, and the
        keypad as a panel when it is on."""
        if self.app_name == MENU_APP:  # the menu is on the device's screen only
            self.app_name = MAIN_APP
            self.body.content = self.main_part
        self.main_part.controls = [
            self.screen,
            self.program_output,
            ft.Row([self.editing_label, self.stop_editing_button], spacing=8),
            ft.Row(
                [self.entry_line, self.exe_button, self.cancel_button, self.keyboard_button],
                spacing=8,
            ),
            self.keyboard_panel,
        ]
        self.main_part.spacing = 6
        self.screen.border_radius = 6
        self.screen.border = None
        self.screen.margin = None
        self.history.padding = 12
        self.history.spacing = 6
        self.status_bar.spacing = 4
        self.keyboard_panel.height = None
        self.keyboard_panel.padding = None
        self.keys_room = ""
        self._draw_computer_bar()
        self.screen_column.controls = [
            ft.Row(
                [
                    self.computer_bar,
                    self.app_tabs,
                    self.doc_label,
                ],
                spacing=12,
                wrap=True,
            ),
            self.body,
            self.status_bar,
        ]
        keys = ft.Column(
            [self.icon_row, self.hard_row, self.keypad],
            spacing=10,
            tight=True,
            width=KEYS_WIDTH,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        parts: list[ft.Control] = [self.screen_column]
        if self.keypad_shown:
            parts.append(keys)
        self.root.padding = self._padded(8)
        self.root.content = ft.Row(
            parts, spacing=16, expand=True, vertical_alignment=ft.CrossAxisAlignment.START
        )

    def _style_menus(self) -> None:
        """The device's menus: small, on the screen's menu bar in Handheld and Tablet, as
        ordinary menus in Computer view."""
        px = self.plan.px
        size = px(13)
        compact = ft.ButtonStyle(
            padding=ft.Padding.symmetric(horizontal=px(5)),
            visual_density=ft.VisualDensity.COMPACT,
            shape=ft.RoundedRectangleBorder(radius=0),
        )
        # every menu's panels, the other applications' too (once they are built)
        views = (getattr(self, name, None) for name in ("stat", "seq", "sheet", "fin"))
        others = [menu for view in views if view is not None for menu in view.menus]
        own = (self.cassim_menu, self.doc_menu)  # CASSim's own look the same (Simon, 2026-12-26)
        style_menu_panels([*own, *self.device_menus, *others], self.theme)
        self.menus_changed = True
        for menu, label in self.device_menus.items():
            if not self.device:
                menu.style = None
                menu.content = label or ft.Icon(ft.Icons.SETTINGS, size=18)
                continue
            menu.style = compact
            menu.content = (
                ft.Text(label, size=size, color=self.theme.screen_text)
                if label
                else ft.Icon(ft.Icons.SETTINGS, size=size + 1, color=self.theme.screen_text)
            )

    def _build_buttons(self) -> None:
        self.program_output = ft.Container(visible=False)  # what Main's programs have shown
        # The entry row's buttons never take the keyboard focus (`cassim.app.press`): the 2D
        # entry line is typed into with the page's own keys, and Enter or Space would press a
        # focused button as well as reaching the entry line
        self.button_boxes: dict[str, ft.Container] = {}
        self.stop_editing_button = self._button("New entry", self.stop_editing)
        self.stop_editing_button.visible = False
        self.exe_button = self._button("EXE", self.execute)
        self.cancel_button = self._button("Cancel", self.cancel)
        self.cancel_button.visible = False
        self.keyboard_button = self._button(
            "Keyboard", self.toggle_keyboard, tip="Show or hide the soft keyboard"
        )

    def _button(
        self, label: str, action: Callable[[], None], *, tip: str | None = None
    ) -> ft.GestureDetector:
        """A button of the entry row: tapped or clicked, never focused."""
        box = ft.Container(
            ft.Text(label, size=14, weight=ft.FontWeight.W_500, no_wrap=True),
            padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            border_radius=18,
            tooltip=tip,
        )
        self.button_boxes[label] = box
        return pressable(box, action)

    def _style_buttons(self) -> None:
        """The entry row's buttons in the theme's colours: EXE filled, the others outlined."""
        theme = self.theme
        for label, box in self.button_boxes.items():
            text = box.content
            assert isinstance(text, ft.Text)
            if label == "EXE":
                box.bgcolor, text.color = theme.ctrl_on, theme.ctrl_on_text
                box.opacity = 0.5 if self.busy else 1.0
            elif label == "New entry":
                text.color = theme.panel_accent
            else:
                box.border, text.color = ft.Border.all(1, theme.chip_edge), theme.panel_text

    def _style_entry(self) -> None:
        """The entry line: in Handheld and Tablet it is the history's last line, as on the
        device; in Computer view it is a field under the history."""
        entry = self.entry
        box = self.math_entry
        box.expand = not self.device
        box.bgcolor = None if self.device else self.theme.screen
        box.border = None if self.device else ft.Border.all(1, self.theme.chip_edge)
        box.border_radius = 0 if self.device else 4
        box.padding = ft.Padding.all(0) if self.device else ft.Padding.symmetric(horizontal=8)
        if self.device:
            box.height = None
        keyboard = self.keyboard_type()
        lines = [row[1] for row in getattr(self, "graph_rows", {}).values()]
        for field in (entry, *lines, *getattr(self, "graph_rows2", {}).values()):
            field.keyboard_type = keyboard
        if self.device:
            entry.border = ft.NoInputBorder()
            entry.hint_text = None
            entry.content_padding = ft.Padding.all(0)
            entry.text_size = self.plan.px(14)
            entry.color = self.theme.screen_text  # on the device's light screen
            entry.cursor_color = self.theme.screen_text
            entry.expand = False
        else:
            entry.border = None
            entry.hint_text = "Type an entry, then EXE (Enter)"
            entry.content_padding = None
            entry.text_size = self.cs(16)  # Flutter's own size for a field, at the text size
            entry.color = entry.cursor_color = None
            entry.expand = True

    def keyboard_type(self) -> ft.KeyboardType:
        """The on-screen keyboard the fields ask for. Handheld and Tablet on a touch screen ask
        for none: a key gives the entry line the focus to show the caret, and on a phone that
        opened its keyboard over half the device (Pixel 6, 2026-12-02). The field stays
        editable, so the caret shows and a physical keyboard (a tablet's) still types; a
        read-only field would hide the caret, and Flet cannot turn it back on."""
        touch_device = self.view != sizes.COMPUTER and self.offers.touch
        return ft.KeyboardType.NONE if touch_device else ft.KeyboardType.TEXT

    def _draw_device_bars(self) -> None:
        """The screen's menu bar and toolbar for the application showing (Handheld, Tablet)."""
        if not self.device:
            return
        theme, px = self.theme, self.plan.px
        graph = self.app_name == GRAPH_APP
        on_menu = self.app_name == MENU_APP
        self.device_toolbar.visible = not on_menu
        if on_menu:  # the menu shows MENU and ⚙ only, as on the device
            self._draw_app_menu()
            title = ft.Text("MENU", size=px(12), color=theme.screen_text)
            self._fill_device_bar([self.settings_menu], [title, self.device_bar])
            self.device_bar_row.alignment = ft.MainAxisAlignment.START
            self.device_bar_row.spacing = px(2)
            self.device_menu_row.padding = ft.Padding.only(left=px(6))
            return
        shown: list[ft.Control] = list(self._app_menus())
        # ✕ closes Statistics' graph window, the only way to (check 5 AH9), or an eActivity's
        # strip on the Graph & Table screen; else greyed
        closing = self.stat.close_graph if self.app_name == STAT_APP and self.stat.plot else None
        closes = "Close the graph window"
        if graph and self.graph_strip.row is not None:
            closing, closes = self.close_graph_strip, CLOSE_STRIP
        ink = theme.screen_text if closing else theme.menu_disabled
        close = ft.Container(
            ft.Text("✕", size=px(12), color=ink),
            width=px(18),
            height=px(16),
            alignment=ft.Alignment.CENTER,
            border=ft.Border.all(1, ink),
            tooltip=closes if closing else "Close: Main has one window here",
            on_click=(lambda _: closing()) if closing else None,
        )
        self._fill_device_bar(shown, [self.device_bar, close])
        self.device_bar_row.alignment = ft.MainAxisAlignment.SPACE_BETWEEN
        self.device_bar_row.spacing = 0
        self.device_menu_row.padding = ft.Padding.only(right=px(3))
        if (view := self._other_view()) is not None:
            tools = [
                self._tool(t.label, self._gated_tool(t.label, t.act), icon=t.icon, text=t.text)
                for t in view.tools()
            ]
            for tool, control in zip(view.tools(), tools, strict=True):
                if tool.extra:
                    control.tooltip = tool.tip
        elif graph:
            pages = self._graph_tools()
            page = min(self.tool_page, len(pages) - 1)
            tools = [self._tool(t.tip, t.act, icon=t.icon, text=t.text) for t in pages[page]]
            if len(pages) > 1:  # ▶ shows the rest, ◀ the first again
                tools.append(
                    self._tool(
                        "More buttons" if page == 0 else "First buttons",
                        self._turn_toolbar,
                        text="▶" if page == 0 else "◀",
                    )
                )
        else:
            tools = [
                self._tool(
                    "0.5 ⇄ ½: the selected result as a fraction or a decimal",
                    lambda: self.tap_tool(CONVERT),
                    text=CONVERT,
                ),
                self._tool("Drag and drop (not built yet)", None, icon=ft.Icons.PAN_TOOL),
                self._tool(
                    "Simplify", lambda: self.press(kb.Key("Simp", "simplify()", 1)), text="Simp"
                ),
                self._tool("Graph (not built yet)", None, icon=ft.Icons.SHOW_CHART),
                self._tool(
                    "Verify: check working line by line",
                    lambda: self.tap_tool("Verify"),
                    text="Verify",
                ),
            ]
        self.device_toolbar.content = ft.Row(tools, spacing=px(3))
        self._draw_type_palette()
        self.device_toolbar.padding = ft.Padding.symmetric(horizontal=px(3), vertical=px(2))
        self.device_toolbar.bgcolor = theme.sheet_header
        self.device_toolbar.border = ft.Border.only(bottom=ft.BorderSide(1, theme.chip_edge))

    def toggle_type_palette(self) -> None:
        """The Graph Editor's ▼ beside `y=`: the palette of line types opens, or closes."""
        self.type_palette_open = not self.type_palette_open
        self.refresh()

    def choose_graph_type(self, name: str) -> None:
        """A line type from the palette or the toolbar's type button: every empty line takes it
        at once (`y2` … `y20` read `r2:` …), a line with something in it keeps its own, and
        the toolbar's button shows the type chosen, whichever line is tapped later; the palette
        closes (check 4, P12, Q8 and Q9)."""
        if name not in menus.BUILT_TYPES:
            return
        self.type_palette_open = False
        self.graph_kind = name
        typed = self._graph_text().strip()
        for function in self.graph.front:
            if function.expression or function.expression2:
                continue
            if function.name == self.graph_line and typed:
                continue  # typed in, not yet stored: it is not empty either
            function.kind = name
        self.refresh()

    def _draw_type_palette(self) -> None:
        """The palette of line types, under the toolbar's ▼, three to a row (check 3, O7)."""
        shown = (
            self.type_palette_open
            and self.app_name == GRAPH_APP
            and self.active_window == menus.EDITOR_WINDOW
        )
        self.type_palette_open = shown
        self.type_palette.visible = shown
        if not shown:
            return
        theme, px = self.theme, self.plan.px

        def cell(name: str) -> ft.Control:
            built = name in menus.BUILT_TYPES
            return ft.Container(
                ft.Text(
                    name, size=px(11), color=theme.screen_text if built else theme.menu_disabled
                ),
                width=px(34),
                height=px(20),
                alignment=ft.Alignment.CENTER,
                bgcolor=theme.screen,
                border=ft.Border.all(1, theme.chip_edge),
                border_radius=px(3),
                tooltip=name if built else f"{name} (not built yet)",
                on_click=(lambda _, name=name: self.choose_graph_type(name)) if built else None,
                ink=False,
            )

        names = list(menus.GRAPH_TYPES)
        rows = [names[at : at + 3] for at in range(0, len(names), 3)]
        self.type_palette.content = ft.Column(
            [ft.Row([cell(name) for name in row], spacing=px(3)) for row in rows],
            spacing=px(3),
            tight=True,
        )
        self.type_palette.left = px(100)
        self.type_palette.top = px(skin.MENU_H + skin.TOOL_H)
        self.type_palette.padding = px(4)
        self.type_palette.bgcolor = theme.sheet_header
        self.type_palette.border = ft.Border.all(1, theme.chip_edge)

    def _tool(
        self,
        tip: str,
        act: Callable[[], object] | None,
        *,
        icon: ft.IconData | None = None,
        text: str = "",
    ) -> ft.Control:
        """A toolbar button; one CASSim does not have yet is greyed (SDD-15)."""
        theme, px = self.theme, self.plan.px
        colour = theme.screen_text if act else theme.menu_disabled
        content: ft.Control = (
            ft.Icon(icon, size=px(15), color=colour)
            if icon is not None
            else ft.Text(text, size=px(11), color=colour, no_wrap=True)
        )
        return ft.Container(
            content,
            height=px(skin.TOOL_H - 6),
            padding=ft.Padding.symmetric(horizontal=px(4)),
            alignment=ft.Alignment.CENTER,
            bgcolor=theme.screen,
            border=ft.Border.all(px(2.5), theme.panel_accent)
            if tip == self.glow
            else ft.Border.all(1, theme.chip_edge),
            border_radius=px(3),
            tooltip=tip,
            on_click=(lambda _: act()) if act else None,
            ink=False,
        )

    # ---- Graph & Table's menu bar and toolbar: the active window's (`menus.GRAPH_MENUS`) ---------

    @property
    def active_window(self) -> str:
        """Graph & Table's active window, whose menus and buttons show: the table when it has
        the cursor keys, the Graph Editor when one of its lines has them, else the graph."""
        if self.lower == "table" and self.table_active:
            return menus.TABLE_WINDOW
        if self.lower == "summary" and self.table_active:
            return menus.SUMMARY_WINDOW
        if self.editor_focused:
            return menus.EDITOR_WINDOW
        return menus.GRAPH_WINDOW

    def _app_menus(self) -> list[ft.SubmenuButton]:
        """The device's menus for what is on the screen: ⚙, then Main's Edit, Action and
        Interactive, or the Graph & Table window's own."""
        if self.app_name == GRAPH_APP:
            return [self.settings_menu, *self.window_menus[self.active_window]]
        if (view := self._other_view()) is not None:
            return [self.settings_menu, *view.menus]
        return [self.settings_menu, self.edit_menu, self.action_menu, self.interactive_menu]

    def _draw_computer_bar(self) -> None:
        """Computer view's menu bar: CASSim's menus, then the device's."""
        self.computer_bar.controls = [self.cassim_menu, self.doc_menu, *self._app_menus()]

    def _fill_device_bar(self, shown: list[ft.Control], row: list[ft.Control]) -> None:
        """The menus on the screen's bar, and what is in the bar's row."""
        self.device_bar.controls = shown
        self.device_bar.style = ft.MenuStyle(
            padding=0,
            bgcolor=self.theme.screen,
            elevation=0,
            shape=ft.RoundedRectangleBorder(radius=0),
        )
        self.device_bar_row.controls = row
        self.device_menu_row.content = self.device_bar_row

    def _send_menus(self) -> None:
        """Send the menus when something in one has changed. An application's own are made when it
        is first opened, and Back must know of a menu before it opens: else it closed what was
        under the menu, or went Home (a Pixel 6, 2027-01-01)."""
        bars = (self.computer_bar, self.device_bar)
        shown = tuple(id(menu) for bar in bars for menu in bar.controls)
        if shown != self.menus_watched:
            self.menus_watched, self.menus_changed = shown, True
            for bar in bars:
                self.shell.watch_menus(bar)
        if self.menus_changed:
            self.menus_changed = False
            self.computer_bar.send()
            self.device_bar.send()

    def _graph_tools(self) -> list[list[Tool]]:
        """The toolbar's buttons for the active window, page by page: the device's buttons in
        its order (check 2 screenshots I0, I13 and I-end; user's guide pp. 95-96; check 3, O6:
        the graph's sixth button is Zoom Auto, and its second page Root, Max, Min, Table Input,
        Summary Table, Zoom In and Zoom Out)."""
        table = Tool("Table", lambda: self.tap_tool("Table"), ft.Icons.TABLE_CHART)
        view = Tool("View Window", lambda: self.tap_tool("View Window"), ft.Icons.TUNE)
        table_input = Tool("Table input", lambda: self.tap_tool("Table input"), ft.Icons.EDIT_NOTE)
        editor = Tool("Graph Editor", lambda: self.tap_tool("Graph Editor"), ft.Icons.LIST_ALT)
        summary = Tool(SUMMARY, lambda: self.tap_tool(SUMMARY), ft.Icons.SUMMARIZE)
        window = self.active_window
        if window == menus.EDITOR_WINDOW:
            draw = Tool("Draw", lambda: self.tap_tool("Draw"), ft.Icons.SHOW_CHART)
            # `y=` sets the line's type (on a y= line nothing shows); the ▼ beside it opens the
            # palette of types (check 3, O7)
            types = Tool("Graph types", self.toggle_type_palette, text="▼")
            return [
                [
                    draw,
                    summary,
                    table,
                    Tool(
                        "y=Type",
                        lambda: self.choose_graph_type(self.graph_kind),
                        text=self.graph_kind,
                    ),
                    types,
                    view,
                    table_input,
                ]
            ]
        if window == menus.TABLE_WINDOW:
            graph = Tool("Graph", lambda: self.tap_tool("Graph"), ft.Icons.SHOW_CHART)
            plot = Tool("G-Plot", self.plot_table, ft.Icons.SCATTER_PLOT)
            return [[graph, plot, editor, view, table_input]]
        if window == menus.SUMMARY_WINDOW:
            graph = Tool("Graph", lambda: self.tap_tool("Graph"), ft.Icons.SHOW_CHART)
            plot = Tool("G-Plot", self.plot_table, ft.Icons.SCATTER_PLOT)
            return [[graph, plot, editor, view, table_input]]
        return [
            [
                editor,
                Tool(DYNAMIC, lambda: self.tap_tool(DYNAMIC), ft.Icons.ANIMATION),
                table,
                view,
                Tool("Box", lambda: self.zoom_action("box"), ft.Icons.HIGHLIGHT_ALT),
                Tool("Zoom auto", lambda: self.zoom_action("auto"), ft.Icons.FIT_SCREEN),
                Tool("Trace", self.start_trace, ft.Icons.TIMELINE),
            ],
            [
                Tool("Root", lambda: self.choose_gsolve("root"), ft.Icons.VERTICAL_ALIGN_CENTER),
                Tool("Max", lambda: self.choose_gsolve("max"), ft.Icons.EXPAND_LESS),
                Tool("Min", lambda: self.choose_gsolve("min"), ft.Icons.EXPAND_MORE),
                table_input,
                summary,
                Tool("Zoom in", lambda: self.zoom_action("zoom_in"), ft.Icons.ZOOM_IN),
                Tool("Zoom out", lambda: self.zoom_action("zoom_out"), ft.Icons.ZOOM_OUT),
            ],
        ]

    def _turn_toolbar(self) -> None:
        """The toolbar's ▶ and ◀: its other page of buttons."""
        self.tool_page = 1 - self.tool_page
        self.refresh()

    def graph_menu_action(self, action: str) -> None:
        """An item of a Graph & Table window's own menus (File, Edit, Type, T-Fact, Graph, ◆)."""
        name, _, what = action.partition(":")
        actions: dict[str, Callable[[], object]] = {
            **{
                each: lambda: self.edit_action(action)
                for each in ("undo", "cut", "copy", "paste", "select_all", "delete")
            },
            "clear_editor": lambda: self.confirm(
                menus.CLEAR_ALL, "Clear every line of the Graph Editor?", self.clear_graph_editor
            ),
            "clear_sheet": lambda: self.confirm(
                menus.CLEAR_SHEET,
                "Are you sure?",
                lambda: self.clear_graph_editor(self.graph.front),
            ),
            "save_memory": self.memory.open_save,
            "open_memory": self.memory.open_open,
            "default_name": lambda: self.sheets.name(self.graph.sheet, ""),
            "clear_graph": lambda: self.confirm(menus.CLEAR_ALL, "Are you sure?", self.clear_graph),
            "redraw": self.draw_graphs,
            "dynamic": lambda: self.tap_tool(DYNAMIC),
            "draw_shade": self.open_draw_shade,
            "type": lambda: self.choose_graph_type(what),
            "built_in": lambda: self.press(kb.Key(what, what)),
            "g_connect": self.show_graph,
            "g_plot": self.plot_table,
            "row": lambda: self.change_rows(what),
            "delete_table": lambda: self.confirm(
                menus.DELETE_TABLE, "Are you sure?", self.show_graph
            ),
            "table_to_list": self.save_table_column,
            "retable": self.remake_table,
            "link": self.link_table,
        }
        if name in actions:
            actions[name]()

    def save_table_column(self) -> None:
        """Table to List, for the cursor's column."""
        table, column = self._table_columns(), self.table_cursor.column
        if column < len(table):
            self.open_save_list(table[column].values)

    def link_table(self) -> None:
        """◆ ▸ Link: the graph in the upper half, with a pointer that follows the table's cursor
        (check 6 AV15); Link again, or the Graph Editor, ends it."""
        if self.linked:
            self._unlink()
        elif self._linked_place() is None:
            self.shell.notice("Link", summary_view.NO_GRAPH)
            return
        else:
            self.graph.draw()
            self.linked = True
        self.refresh()

    def _unlink(self) -> None:
        if self.linked:
            self.linked, self.analysis = False, None

    def _linked_place(self) -> tuple[str, float] | None:
        """The graph the pointer is on and where along it: the table's cursor's column (the
        first graph's in the column of x) and row."""
        if self.lower == "summary":
            return self.summary.place()
        table, cursor = self._table_columns(), self.table_cursor
        column = next((c for c in table[min(cursor.column, len(table) - 1) :] if c.graph), None)
        if column is None or cursor.row >= len(column.values):
            return None
        variable = self.graph.named(column.graph).variable
        value = next(c.values[cursor.row] for c in table if not c.graph and c.name == variable)
        return None if value is None else (column.graph, value)

    def _point_to_row(self) -> None:
        place = self._linked_place()
        self.analysis = None
        if place is not None:
            self.analysis = Analysis("trace", place[0], given=(place[1],), active=False)

    def _house_graph(self, place: str) -> None:
        """New canvases for the graph when it goes to another place on the page ("" for none):
        ones taken off the page and put back kept an old readout on the screen (2026-12-25)."""
        if place == self.graph_place:
            return
        self.graph_place = place
        if place:
            self.graph_layers.clear()
            self.graph_stack = ft.Stack()
            self.graph_gestures.content = self.box_gestures.content = None

    def _draw_link(self, height: float) -> None:
        """Link's graph where the Graph Editor was, or the editor again."""
        if self.linked and self.lower == "graph":  # the graph window took the lower half
            self._unlink()
        self.link_box.visible, self.editor_box.visible = self.linked, not self.linked
        self.link_graph.bgcolor = self.theme.screen
        if not self.linked:
            self.link_graph.content = None
            return
        self._point_to_row()
        self._house_graph("link")
        # on the device the upper half is less the toolbar's and its own spacing
        shown = height - 2 * _GRAPH_SPACING if self.device else height
        self.link_graph.height = shown
        self._draw_graph_layers(self._graph_width(), shown)
        self.link_graph.content = self.graph_stack

    def remake_table(self) -> None:
        """ReTable: the table from Table Input again, or the Summary Table worked out again."""
        if self.lower == "summary":
            self.summary.remake()
            return
        self.table_rows, self.table_kept = None, None
        self.refresh()

    def open_save_list(self, values: Sequence[float | None]) -> object:
        """Table to List's Save Data dialog: a table's column stored as a list, for Main and
        Statistics (check 6 AV15; its Folder box is left out, as Cauchy has no folders). An
        Undefined cell stays Undefined in the list (check 7, BD2)."""
        fields = (Field("name", "Name", ""),)

        def check(entered: dict[str, str]) -> str | Callable[[], object]:
            name = entered["name"].strip()
            if not stats.is_name(name):
                return "Invalid name"
            return lambda: self.page.run_task(self._save_list, name, values)

        if self.device:
            return self.open_screen(
                SAVE_DATA, fields, check, elsewhere=lambda _: self.open_save_list(values)
            )
        return computer_dialog(self, SAVE_DATA, fields, check)

    async def _save_list(self, name: str, values: Sequence[float | None]) -> None:
        numbers = iter(stats.number_texts([value for value in values if value is not None]))
        texts = [sheet_edit.EMPTY if value is None else next(numbers) for value in values]
        await self.store_variable(name, stats.list_text(texts))
        self.refresh()

    @property
    def calculator(self) -> Calculator:
        """Main's, and the other applications'; an eActivity's own while its Graph strip has the
        Graph & Table screen."""
        return self.main_calculator if self._strip_row() is None else self.eact.calculator

    @property
    def shown_calculator(self) -> Calculator:
        """The one that works for what is on the screen: eActivity has variables of its own
        (check 7, BI1)."""
        return self.eact.calculator if self.app_name == EACT_APP else self.calculator

    def _strip_row(self) -> object | None:
        strip = getattr(self, "graph_strip", None)  # none yet while the app is being made
        return None if strip is None else strip.row

    async def store_variable(
        self, name: str, text: str, calculator: Calculator | None = None
    ) -> None:
        """`text` stored by an application (Table to List, the Spreadsheet's Export), not by an
        entry in Main: the document keeps the variable, as no entry makes it again. One that
        an eActivity's strip stores is its page's."""
        calculator = calculator or self.calculator
        result = await calculator.evaluate(f"{text}⇒{name}", keep_ans=True)
        if result.error:
            self.shell.notice(gsolve.ERROR_TITLE, result.error)
        elif calculator is self.main_calculator:
            self.stored.add(name)
        else:
            self.eact.page.stored[name] = text

    def _stored_values(self) -> dict[str, str]:
        """The variables no entry in Main made, as they are now; a deleted one is left out."""
        rows = {row.name: row for row in self.main_calculator.session.variables()}
        found: dict[str, str] = {}
        for name in sorted(self.stored):
            row = rows.get(variable_key(self.calculator.settings, name))
            if row is not None and not row.is_function:
                found[name] = row.source.partition(":=")[2]
        return found

    def _made(self) -> dict[str, str]:
        """The same for functions, as their definitions, and for the deleted, as no text; not
        those that are the Program application's files."""
        rows = {row.name: row for row in self.main_calculator.session.variables()}
        found: dict[str, str] = {}
        for name in sorted(self.stored):
            row = rows.get(variable_key(self.calculator.settings, name))
            if row is None:
                found[name] = ""
            elif row.is_function and self.program.programs.holding(name) is None:
                found[name] = row.source
        return found

    async def _store_values(self, kept: dict[str, str]) -> None:
        """A document's variables that no entry makes stored again, and its bars' letters."""
        for name, text in kept.items():
            await self.calculator.evaluate(f"{text}⇒{name}", keep_ans=True)
        self._store_sliders()

    def clear_graph(self) -> None:
        """The graph window's Edit ▸ Clear All: answers, sketches, shading and the graphs drawn
        go, blank till the next draw; the Graph Editor keeps its lines (check 3, O11)."""
        self.analysis, self.shaded = None, []
        self.clear_sketches()
        self.graph.blank()
        self.refresh()

    # ---- ◆ ▸ Dynamic Graph (`dynamic`): a bar for each letter ------------------------------------

    def open_dynamic(self) -> None:
        """Dynamic Graph: a bar for each letter in the lines ticked, all at 1, and the graphs
        drawn with them; with no letter, it says what is needed (check 6, AV10)."""
        lines = [f for f in self.graph.front if f.checked and f.expression]
        found = dynamic.sliders(
            text for f in lines for text in (f.expression, f.expression2) if text
        )
        if not found:
            self.shell.notice(dynamic.TITLE, dynamic.NONE_FOUND)
            return
        self.sliders = found
        self.stored.update(slider.name for slider in found)  # they outlast the bars
        self.analysis, self.lower, self.table_active = None, "graph", False
        self.refresh()
        self._slid(*(slider.name for slider in found))

    def close_dynamic(self) -> None:
        """✕: the bars go; the graphs stay, and the letters keep their values."""
        self.sliders = []
        self.refresh()

    def move_slider(self, name: str, value: float) -> None:
        """A bar moved by its knob, its track or its arrows: the graphs follow."""
        slider = next((each for each in self.sliders if each.name == name), None)
        if slider is None or not slider.to(value):
            return
        text, bar = self.slider_bars[name]
        text.value, bar.value = _slider_text(slider), slider.value
        _safe_update(self.slider_box)
        self._slid(name)
        self._lesson_moved()  # free, as typing is: a step reads the value it stops at

    def _slid(self, *names: str) -> None:
        """Draw the graphs again with these letters' new values. Moves made meanwhile are
        drawn together after, so a drag never leaves a queue of graphs to draw."""
        self.sliders_moved.update(names)
        if not self.sliding:
            self.sliding = True
            self.page.run_task(self._follow_sliders)

    async def _follow_sliders(self) -> None:
        try:
            while self.sliders_moved:
                moved = set(self.sliders_moved)
                self.sliders_moved.clear()
                self._store_sliders()
                for function in self._using(moved):
                    await self._define_line(function)
                self.graph.draw()
                self.analysis, self.shaded = None, []  # answers of the graph before
                self.clear_sketches()
                self.refresh()
                if self.debug:
                    values = " ".join(f"{s.name}={s.text}" for s in self.sliders)
                    print(f"CASSIM: SLIDERS {values}", flush=True)
        finally:
            self.sliding = False

    def _using(self, moved: set[str]) -> list[GraphFunction]:
        """The lines a moved letter changes: those with the letter in them, those that call a
        function defined in Main (it may use the letter), and those that call such a line, each
        after the lines it calls."""
        lines = {f.label: f for f in self.graph.functions if f.expression or f.expression2}
        texts = {
            name: [text for text in (f.expression, f.expression2) if text]
            for name, f in lines.items()
        }
        defined = {row.name for row in self.calculator.session.variables() if row.is_function}
        own = {name for f in lines.values() for name in (f.label, f.label2)}
        return [lines[name] for name in dynamic.followers(texts, moved | (defined - own))]

    def _store_sliders(self) -> None:
        """The letters' values, sent to the engine with the next entry."""
        if self.sliders:
            self.calculator.session.store_numbers({s.name: s.value for s in self.sliders})

    def _draw_sliders(self) -> None:
        """The bars: a letter and its value, ◀, the track from -10 to 10, ▶; the first line has
        ✕. More than fit the editor scroll."""
        self.slider_box.visible = bool(self.sliders)
        if not self.sliders:
            self.slider_box.content, self.slider_bars = None, {}
            return
        px, theme = self.plan.px if self.device else self.cs, self.theme
        built = (tuple(s.name for s in self.sliders), px(100), theme.screen, theme.screen_text)
        if self.slider_bars and built == self.sliders_built:
            for slider in self.sliders:  # the same controls: a drag under way goes on
                text, bar = self.slider_bars[slider.name]
                text.value, bar.value = _slider_text(slider), slider.value
            return
        self.sliders_built = built
        size, tall = px(12), px(28)
        colour = theme.screen_text

        def small(text: str, tip: str, press: Callable[[], None]) -> ft.Control:
            key = ft.Container(
                ft.Text(text, size=size, color=colour),
                width=px(24),
                height=tall,
                alignment=ft.Alignment.CENTER,
                tooltip=tip,
                on_click=lambda _: press(),
                ink=True,
            )
            return ft.Semantics(content=key, button=True, label=tip)  # a screen reader's button

        def row(slider: dynamic.Slider) -> ft.Control:
            name = slider.name

            def by(way: int) -> Callable[[], None]:
                return lambda: self.move_slider(name, slider.value + way * dynamic.STEP)

            text = ft.Text(_slider_text(slider), size=size, color=colour, width=px(48))
            bar = ft.Slider(
                value=slider.value,
                min=dynamic.LOW,
                max=dynamic.HIGH,
                divisions=round((dynamic.HIGH - dynamic.LOW) / dynamic.STEP),
                on_change=lambda event: self.move_slider(name, float(event.control.value or 0)),
                width=px(96),
                height=tall,
                padding=0,
            )
            self.slider_bars[name] = text, bar
            ends = [
                ft.Text(f"{end:g}", size=px(9), color=colour) for end in (dynamic.LOW, dynamic.HIGH)
            ]
            controls = [text, small("◀", f"{name} down by 1", by(-1)), ends[0], bar, ends[1]]
            return ft.Row([*controls, small("▶", f"{name} up by 1", by(1))], spacing=0, tight=True)

        self.slider_bars = {}
        rows = [row(slider) for slider in self.sliders]
        shut = small("✕", "Close the sliders", self.close_dynamic)
        many = len(rows) > _SLIDERS_SHOWN
        bars = ft.Column(
            rows,
            spacing=0,
            tight=True,
            height=tall * _SLIDERS_SHOWN if many else None,
            scroll=ft.ScrollMode.AUTO if many else None,
        )
        self.slider_box.content = ft.Row(
            [bars, shut],
            spacing=0,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        self.slider_box.bgcolor = theme.screen
        self.slider_box.border = ft.Border.all(1, theme.menu_disabled)
        self.slider_box.border_radius = 4

    def clear_graph_editor(self, lines: Sequence[GraphFunction] | None = None) -> None:
        """Edit ▸ Clear All, on every sheet, or ◆ ▸ Sheet ▸ Clear Sheet, with the front one's
        lines: each emptied and undefined, and its type back to `y=` (check 4, P13)."""
        self.sliders = []
        shown = {function.name for function in self.graph.front}
        for function in self.graph.functions if lines is None else lines:
            if function.expression:
                self.define_graph(function.name, "")
                if function.kind != "y=":  # its own name goes too: the line's is y again
                    self.page.run_task(self.calculator.define_graph, function.label, "")
            if function.expression2:
                self.page.run_task(self.calculator.define_graph, function.label2, "")
            function.kind, function.expression2 = "y=", ""
            function.source2 = function.compiled2 = None
            if function.name in shown:
                self.graph_rows[function.name][1].value = ""
                self.graph_rows2[function.name].value = ""
        self.graph_kind, self.graph_part2 = "y=", False
        self._load_graph_2d("")
        self.refresh()

    def draw_graphs(self) -> None:
        """The Graph Editor's draw button (and ◆ ▸ ReDraw): the selected line is stored if it
        changed, the graphs are drawn again (answers and shading go) and the graph is active."""
        if self.graph_part2:  # a parametric line's yt row: stored as yt, not xt (review)
            self.define_graph2(
                self.graph_line, self._graph_text(), only_changed=True, then_draw=True
            )
        else:
            self.define_graph(
                self.graph_line, self._graph_text(), only_changed=True, then_draw=True
            )
        self.analysis, self.shaded = None, []
        self.show_graph()

    def show_graph(self) -> None:
        """The graph in the lower half, as the active window: the graphs are drawn as the
        Graph Editor has them (check 3, CT19)."""
        if self.app_name != GRAPH_APP:
            self.show_app(GRAPH_APP)
        self.lower, self.table_active, self.editor_focused = "graph", False, False
        self.graph.draw()
        self.refresh()

    def show_table(self) -> None:
        """The table in the lower half, as the active window (the table button)."""
        self.end_sketch_tool()
        self._unlink()
        self.box_zoom, self.box_from = False, None
        self.analysis = None
        if self.app_name != GRAPH_APP:
            self.show_app(GRAPH_APP)
        self.lower, self.table_active, self.editor_focused = "table", True, False
        self.refresh()

    def show_summary(self) -> None:
        """The Summary Table in the lower half, as the active window (check 6 AV14)."""
        self.end_sketch_tool()
        if not self.summary.show():
            return
        self._unlink()
        self.box_zoom, self.box_from, self.analysis = False, None, None
        self.lower, self.table_active, self.editor_focused = "summary", True, False
        self.refresh()

    def plot_table(self) -> None:
        """G-Plot: the graph window with the table's rows as points, till the graphs are drawn
        again (check 6 AV15: square points). From a Summary Table, each graph's own places
        (check 7, BJ5)."""
        places = self.summary.places() if self.lower == "summary" else None
        table = self._table_columns()
        found: dict[str, list[tuple[float, float]]] = {}
        for _, function in self.graph.plotted():
            curve = self._curve(function.name)
            rows = next(
                (c.values for c in table if not c.graph and c.name == function.variable), ()
            )
            if places is not None:
                rows = places.get(function.name, ())
            if curve is not None:
                at = (curve.point(value) for value in rows if value is not None)
                found[function.name] = [(place.x, place.y) for place in at if place is not None]
        self.show_graph()
        self.graph.points = found
        self.refresh()

    def activate_editor(self) -> None:
        """The Graph Editor as the active window (its toolbar button, or a tap on a line)."""
        self._unlink()
        self._graph_focus(self.graph_line)
        self.refresh()
        self.page.run_task(self._focus)  # line input: the line's text field takes the keys

    # ---- Graph & Table (SDD-16 section 5): the Graph Editor above the graph, as on the device ---

    def _build_graph_part(self) -> None:
        # The selected line with template input: the same 2D editor as Main's entry line, with
        # no `ans` (the Graph Editor's keys type none); its line form is kept in the line's field
        self.graph_2d = Entry2D(ans=False)
        self.graph_loaded = ("", "")  # the text last put in it, and how the editor writes it
        self.graph_format = GraphFormat()  # Graph Format's Axes, Grid and Labels
        self.graph_editor = ft.ListView(spacing=2, padding=4, expand=True)
        self._build_graph_lines()
        self.graph_canvas = ft.Container(
            height=GRAPH_HEIGHT, border_radius=6, clip_behavior=ft.ClipBehavior.HARD_EDGE
        )
        # A canvas a layer, kept: a redraw sends new shapes, not new controls, and Trace's
        # cursor sends its own layer alone (decision 0031, spike A). The viewer moves the picture
        # in the browser while fingers are down; the graph is drawn once when they lift.
        self.graph_layers: dict[str, cv.Canvas] = {}
        self.graph_stack = ft.Stack()
        self.graph_viewers = 0
        self.graph_live: list[float] | None = None  # start x, y; latest x, y; latest scale
        self.graph_gestures = ft.GestureDetector(
            content=self._new_graph_viewer(),
            on_scroll=self._graph_wheel,
            on_tap_up=self._graph_tap,
        )
        self.graph_canvas.content = self.graph_gestures
        self.box_gestures = ft.GestureDetector(
            on_tap_up=lambda _: self.end_box_zoom(),
            on_pan_start=self._box_start,
            on_pan_update=self._box_moved,
            on_pan_end=self._box_end,
            drag_interval=30,
        )
        self.table_layers: dict[str, cv.Canvas] = {}  # kept, as the graph's
        self.table_stack = ft.Stack()
        self.table_gestures = ft.GestureDetector(
            content=self.table_stack,
            on_tap_up=self._table_tap,
            on_scroll=self._table_wheel,
            on_pan_update=self._table_dragged,
            on_pan_end=self._table_drag_end,
            drag_interval=30,
        )
        # Computer view's toolbar: the active window's buttons, both pages (`_graph_tools`); its
        # menus are on the menu bar above, as the device's are
        self.graph_toolbar = toolbar = ft.Row(spacing=6, wrap=True)
        # Dynamic Graph's bars, over the lower right of the editor (check 6, AV10)
        self.sliders: list[dynamic.Slider] = []
        self.slider_bars: dict[str, tuple[ft.Text, ft.Slider]] = {}
        self.sliders_built: tuple[object, ...] = ()  # what the bars were built for
        self.sliders_moved: set[str] = set()  # letters moved while the graphs are drawn
        self.sliding = False
        self.slider_box = ft.Container(right=0, bottom=0, visible=False)
        self.editor_box = ft.Stack([self.graph_editor, self.slider_box], expand=True)
        self.modify_bar = ft.Container(visible=False)  # Modify's formula (check 6, AV11)
        self.modifying = self.modify_again = False  # its graph being worked out, and again
        self.graph_part = ft.Column(
            [
                toolbar,
                self.sheets.control,
                self.editor_box,
                self.link_box,
                self.graph_canvas,
                self.modify_bar,
            ],
            spacing=_GRAPH_SPACING,
            expand=True,
        )

    def show_app(self, name: str) -> None:
        """Main or Graph & Table on the screen (the icon panel's Menu and Main keys), or the
        application menu on the device's screen."""
        if name == MENU_APP and self.app_name != MENU_APP:  # the menu has no keyboard
            self.keyboard_before = bool(self.keyboard_panel.visible)
            self.keyboard_panel.visible = False
        elif name != MENU_APP and self.app_name == MENU_APP:
            self.keyboard_panel.visible = self.keyboard_before
        if name == GRAPH_APP and self.app_name != GRAPH_APP and self.analysis is None:
            # Graph & Table opens with the Graph Editor active, as on the device
            self.editor_focused = not (self.lower != "graph" and self.table_active)
        self.app_name = name
        if name != GRAPH_APP:
            self.graph_strip.leave()
        if name == STAT_APP:  # not the columns a Spreadsheet wizard left
            self.stat.own_lists()
        end = len(self.field.value or "")  # the keys type at the end of the app's line
        self.selection = (end, end)
        parts = {GRAPH_APP: self.graph_part, MENU_APP: self.app_menu_part}
        parts[STAT_APP], parts[SEQ_APP] = self.stat.part, self.seq.part
        parts[SHEET_APP], parts[FIN_APP] = self.sheet.part, self.fin.part
        parts[NUM_APP], parts[DIFFEQ_APP] = self.num.part, self.diffeq.part
        parts[VERIFY_APP], parts[CONICS_APP] = self.verify.part, self.conics.part
        parts[EACT_APP] = self.eact.part
        self.body.content = (
            self.program.part if name == PROGRAM_APP else parts.get(name, self.main_part)
        )
        self.refresh()
        if name == STAT_APP and not self.busy:  # Main may have changed a list
            self.page.run_task(self.stat.reload)
        if name == SHEET_APP and not self.busy:  # worked out again on the way in (UG p. 227)
            self.page.run_task(self.sheet.reload)
        if name == EACT_APP and not self.busy:  # a document's rows, the first time
            self.page.run_task(self.eact.reload)

    def _other_view(
        self,
    ) -> OtherView | None:
        """The application on the screen when it has a view of its own (Statistics,
        Sequence), else None (Main, Graph & Table and the menu are the app's own)."""
        views: dict[str, OtherView] = {
            STAT_APP: self.stat,
            SEQ_APP: self.seq,
            SHEET_APP: self.sheet,
            FIN_APP: self.fin,
            NUM_APP: self.num,
            DIFFEQ_APP: self.diffeq,
            VERIFY_APP: self.verify,
            CONICS_APP: self.conics,
            EACT_APP: self.eact,
            PROGRAM_APP: self.program,
        }
        return views.get(self.app_name)

    def close_graph_strip(self) -> bool:
        """✕ or Back on an eActivity's Graph strip: its page again, the strip's work kept.
        False when none is open."""
        if self.graph_strip.row is None:
            return False
        if not self.busy:
            self.show_app(EACT_APP)
        return True

    def _menu_key(self) -> None:
        """The icon panel's Menu: the application menu, on the screen as on the device; in
        Computer view, a dialog."""
        if self.device:
            self.show_app(MENU_APP)
        else:
            self.open_app_menu()

    def _draw_app_menu(self) -> None:
        """The application menu on the device's screen: Main across the top, the others in
        pairs; those CASSim does not have are greyed."""
        theme, px = self.theme, self.plan.px
        built = {label: name for name, label in APP_LABELS.items()}

        tiles = [getattr(theme, f"plot_{n}") for n in range(1, 7)]

        def button(at: int, width: float) -> ft.Control:
            label, icon = DEVICE_APPS[at]
            name = built.get(label)
            tile = ft.Container(
                ft.Icon(getattr(ft.Icons, icon), size=px(22), color=theme.accent_text),
                width=px(36),
                height=px(36),
                alignment=ft.Alignment.CENTER,
                bgcolor=tiles[at % len(tiles)],
                border_radius=px(4),
                opacity=1.0 if name else 0.45,
            )
            words = ft.Text(
                label,
                size=px(11),
                weight=ft.FontWeight.W_600,
                color=theme.key_text if name else theme.menu_disabled,
                expand=True,
            )
            return ft.Container(
                ft.Row([tile, words], spacing=px(6)),
                width=px(width),
                height=px(44),
                padding=ft.Padding.symmetric(horizontal=px(3)),
                alignment=ft.Alignment.CENTER_LEFT,
                bgcolor=theme.key,
                border=ft.Border.all(
                    px(2.5) if label == self.glow else px(2),
                    theme.panel_accent
                    if label == self.glow
                    else (theme.chip_edge if name else theme.menu_disabled),
                ),
                border_radius=px(6),
                tooltip=None if name else "Not in Cauchy yet",
                on_click=(lambda _, label=label: self.tap_tool(label)) if name else None,
                ink=False,
            )

        rows: list[ft.Control] = [button(0, skin.SCREEN_W - 16)]
        half = (skin.SCREEN_W - 16 - 10) / 2
        rows += [
            ft.Row(
                [button(at, half) for at in range(first, min(first + 2, len(DEVICE_APPS)))],
                spacing=px(10),
            )
            for first in range(1, len(DEVICE_APPS), 2)
        ]
        self.app_menu_part.controls = rows
        self.app_menu_part.spacing = px(8)
        self.app_menu_part.padding = px(8)

    def open_app_menu(self) -> ft.AlertDialog:
        """The icon panel's Menu: the applications CASSim's ClassPad has, and Home."""

        def go(name: str) -> Callable[[object], None]:
            def pick(_: object) -> None:
                self.page.pop_dialog()
                self.show_app(name)

            return pick

        def home(_: object) -> None:
            self.page.pop_dialog()
            self._home()

        items: list[ft.Control] = [
            ft.ListTile(title=ft.Text(label), on_click=go(name))
            for name, label in APP_LABELS.items()
        ]
        if getattr(self.shell, "home", None) is not None:
            items.append(ft.ListTile(title=ft.Text("Home"), on_click=home))
        dialog = ft.AlertDialog(
            title=ft.Text("Menu"),
            content=ft.Column(items, tight=True, spacing=0),
            actions=[ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog())],
        )
        self.page.show_dialog(dialog)
        return dialog

    def _draw_app_tabs(self) -> None:
        theme = self.theme

        def tab(name: str) -> ft.Control:
            on = name == self.app_name
            return ft.TextButton(
                APP_LABELS[name],
                on_click=lambda _: self.show_app(name),
                style=ft.ButtonStyle(color=theme.ctrl_on if on else theme.panel_text),
            )

        self.app_tabs.controls = [
            self.kept_tabs.get(name, (theme, name == self.app_name), lambda name=name: tab(name))
            for name in APP_LABELS
        ]

    def _build_graph_lines(self) -> None:
        """The front sheet's lines: one sheet's at a time, made as it comes to the front."""
        self.graph_labels: dict[str, ft.Text] = {}
        self.graph_rows: dict[str, tuple[ft.Checkbox, ft.TextField, ft.Text]] = {}
        # A parametric line's second row, `ytN:` under `xtN:` (check 4, P12)
        self.graph_rows2: dict[str, ft.TextField] = {}
        self.graph_labels2: dict[str, ft.Text] = {}
        self.graph_holders2: dict[str, ft.Container] = {}
        self.graph_seconds: dict[str, ft.Row] = {}
        # Each line's place for its maths (template input) or its text field (line input), and
        # its style area, which a tap opens Style Settings from (user's guide p. 98)
        self.graph_holders: dict[str, ft.Container] = {}
        self.graph_styles: dict[str, ft.Container] = {}
        rows: list[ft.Control] = []
        for function in self.graph.front:
            name = function.name
            tick = ft.Checkbox(
                value=function.checked,
                tooltip=f"Draw {name}",
                on_change=lambda event, name=name: self.tick_graph(name, bool(event.control.value)),
            )
            field = ft.TextField(
                dense=True,
                expand=True,
                keyboard_type=self.keyboard_type(),
                on_submit=lambda event, name=name: self._graph_submit(
                    name, event.control.value or ""
                ),
                on_change=lambda _: self._lesson_moved(),
                on_blur=lambda event, name=name: self._graph_left(name, event.control.value),
                # The focus alone does not take the keys from Trace or G-Solve: a menu closing
                # gives it back to the line that had it. A tap does (`on_click`).
                on_focus=lambda _, name=name: self._graph_focused(name),
                on_click=lambda _, name=name: self._graph_focus(name, second=False),
                always_call_on_tap=True,
                on_selection_change=self._selected,
            )
            problem = ft.Text("", size=12, visible=False)
            self.graph_rows[name] = (tick, field, problem)
            label = ft.Text(f"{name}:", width=34, weight=ft.FontWeight.W_600)
            self.graph_labels[name] = label
            holder = self.graph_holders[name] = ft.Container(expand=True)
            style = self.graph_styles[name] = ft.Container(
                tooltip=f"{name}'s line style and colour",
                on_click=lambda _, name=name: self.open_style(name),
                ink=False,
            )
            field2 = ft.TextField(
                dense=True,
                expand=True,
                keyboard_type=self.keyboard_type(),
                on_submit=lambda event, name=name: self._graph_submit2(
                    name, event.control.value or ""
                ),
                on_change=lambda _: self._lesson_moved(),
                on_blur=lambda event, name=name: self._graph_left2(name, event.control.value),
                on_focus=lambda _, name=name: self._graph_focused(name, second=True),
                on_click=lambda _, name=name: self._graph_focus(name, second=True),
                always_call_on_tap=True,
                on_selection_change=self._selected,
            )
            self.graph_rows2[name] = field2
            label2 = self.graph_labels2[name] = ft.Text("", width=34, weight=ft.FontWeight.W_600)
            holder2 = self.graph_holders2[name] = ft.Container(expand=True)
            second = self.graph_seconds[name] = ft.Row(
                [ft.Container(width=34), label2, holder2], spacing=4, visible=False
            )
            rows.append(
                ft.Column(
                    [ft.Row([tick, label, holder, style], spacing=4), second, problem], spacing=0
                )
            )
        self.graph_editor.controls = rows

    def show_sheet(self, sheet: int) -> None:
        """The Graph Editor's sheet `sheet` to the front, and its ticked lines drawn [TBC: the
        device may wait for the draw button]."""
        if self._line_typed:  # and not entered: kept, as when another line is tapped
            self._store_selected()
        self.sliders = []  # the letters of the sheet before
        self.lower, self.table_active, self.editor_focused = "graph", False, True
        self.graph.sheet = sheet
        self.graph_line, self.graph_part2 = self.graph.front[0].name, False
        self._build_graph_lines()
        self._fill_graph_fields()
        self.graph.draw()
        self.analysis, self.shaded = None, []
        self.clear_sketches()
        self.table_kept = None
        self.refresh()

    def _draw_graph_part(self) -> None:
        theme, px = self.theme, self.plan.px
        colours = _graph_colours(theme)
        size = px(13) if self.device else None
        for function in self.graph.front:
            tick, field, problem = self.graph_rows[function.name]
            tick.value = function.checked and bool(function.expression)  # empty: unticked
            tick.visual_density = ft.VisualDensity.COMPACT if self.device else None
            tick.scale = 0.8 * self.plan.scale if self.device else None
            problem.value, problem.visible = function.error, bool(function.error)
            problem.color = theme.screen_error
            label = self.graph_labels[function.name]
            marked = function.kind in INEQUALITIES or function.kind == SHADE
            relation = function.kind[1:] if marked else ":"  # `y1>`, `y1◆`
            label.value = f"{function.label}{relation}"
            colour = self.graph.colour(function.name)
            # Black is the screen's ink: off the device the editor is on CASSim's panel, where
            # it would vanish in a dark theme, so it takes the panel's text colour
            on_panel = not self.device and colour == "curve5"
            label.color = theme.panel_text if on_panel else colours[colour]
            label.size = size
            label.width = px(30) if self.device else 34
            self._draw_second_row(function, label)
            for box in (field, self.graph_rows2[function.name]):  # a parametric line has both
                box.text_size = size
                box.border = ft.NoInputBorder() if self.device else None
                box.content_padding = ft.Padding.all(0) if self.device else None
                box.color = box.cursor_color = theme.screen_text if self.device else None
            self._draw_graph_line(function.name)
            self._draw_style(function, colours)
        self.sheets.draw()
        self._draw_sliders()
        self._draw_modify()
        self._grey_intersection()
        self.graph_toolbar.visible = not self.device  # the device's toolbar has these
        if not self.device:
            self.graph_toolbar.controls = [
                ft.OutlinedButton(
                    tool.label,
                    icon=tool.icon,
                    tooltip=tool.tip,
                    disabled=tool.act is None,
                    on_click=lambda _, act=tool.act: act() if act else None,
                )
                for page in self._graph_tools()
                for tool in page
            ]
            if self.graph_strip.row is not None:
                self.graph_toolbar.controls.append(
                    ft.OutlinedButton(
                        CLOSE_STRIP,
                        icon=ft.Icons.CLOSE,
                        on_click=lambda _: self.tap_tool(CLOSE_STRIP),
                    )
                )
        self.graph_editor.padding = px(2) if self.device else 4
        self.graph_editor.spacing = 0 if self.device else 2
        self._draw_lower(theme)

    def _draw_lower(self, theme: Theme) -> None:
        """The lower half: the graph, the table or the Summary Table."""
        height = self._graph_height()
        self.graph_canvas.height = height
        self._draw_link(height)
        self.graph_canvas.border_radius = 0 if self.device else 6
        self.graph_canvas.border = ft.Border.all(1, theme.chip_edge) if self.device else None
        self.graph_canvas.bgcolor = theme.screen
        if not self.linked:
            self._house_graph("lower" if self.lower == "graph" else "")
        if self.app_name == GRAPH_APP and self.lower == "table":
            self._draw_table(self._graph_width(), height)
            self.graph_canvas.content = self.table_gestures
        elif self.app_name == GRAPH_APP and self.lower == "summary":
            self.summary.draw(self._graph_width(), height)
            self.graph_canvas.content = self.summary.control
        elif self.app_name == GRAPH_APP:
            self._draw_graph_layers(self._graph_width(), height)
            if self.box_zoom:
                self.box_gestures.content = self.graph_stack
                self.graph_canvas.content = self.box_gestures
            else:
                if self.graph_gestures.content is None or self.box_gestures.content is not None:
                    self.box_gestures.content = None  # the stack goes back into a fresh viewer
                    self.graph_gestures.content = self._new_graph_viewer()
                self.graph_canvas.content = self.graph_gestures

    def _draw_second_row(self, function: GraphFunction, label: ft.Text) -> None:
        """A parametric line's `ytN:` row: shown once its first EXE, or while it has the keys."""
        here = function.name == self.graph_line and self.graph_part2
        self.graph_seconds[function.name].visible = function.kind == PARAMETRIC and bool(
            function.expression or function.expression2 or here
        )
        label2 = self.graph_labels2[function.name]
        label2.value = f"{function.label2}:"
        label2.color, label2.size, label2.width = label.color, label.size, label.width

    def _graph_height(self) -> float:
        """The graph's height: the lower half of the screen's work area on the device."""
        if not self.device:
            return GRAPH_HEIGHT
        used = skin.MENU_H + skin.TOOL_H + skin.STATUS_H
        used += self._keyboard_on_screen_h()
        return self.plan.px((self.plan.screen_h - used) / 2)  # a phone's screen is shorter

    def _fill_graph_fields(self) -> None:
        """Put the entries' expressions in the Graph Editor (after a document is opened); a
        redraw leaves the fields alone, so typing that is not entered yet stays."""
        for function in self.graph.front:
            self.graph_rows[function.name][1].value = function.expression
            self.graph_rows2[function.name].value = function.expression2
        self._load_graph_2d(self.graph.named(self.graph_line).expression)

    def _graph_width(self) -> float:
        """The graph's width in the current view, from the window's width."""
        page = self.page.width or sizes.DEFAULT_WIDTH
        if self.device:
            return self.plan.px(skin.SCREEN_W - 6)
        keys = KEYS_WIDTH + 16 if self.view == sizes.TABLET or self.keypad_shown else 0
        return max(200.0, page - keys - 36)

    def tick_graph(self, name: str, checked: bool) -> None:
        self.graph.named(name).checked = checked
        self.analysis = None  # the graphs drawn change: Trace and G-Solve start again
        self.shaded = []
        self.clear_sketches()
        self.refresh()

    def define_graph(
        self, name: str, expression: str, *, only_changed: bool = False, then_draw: bool = False
    ) -> None:
        """Define `name` as `expression` on the engine (EXE in the Graph Editor), and with
        `then_draw` draw the graphs once it is defined (the draw button)."""
        expression = expression.strip()
        function = self.graph.named(name)
        if only_changed and expression == function.expression:
            if then_draw:
                self.graph.draw()
            return
        # The answer shown stays till the graph is drawn again (check 2, row I11), but stops
        # taking the keys: the editor has them
        if self.analysis is not None:
            self.analysis.active = False
        if function.checked and expression != function.expression:
            self.clear_sketches()  # a drawn graph changes: the graph is drawn again
        self.graph.expect(name)
        self.page.run_task(self._define_graph, name, expression, then_draw)

    def define_graph2(
        self, name: str, expression: str, *, only_changed: bool = False, then_draw: bool = False
    ) -> None:
        """Define a parametric line's yt (its second row's EXE), and with `then_draw` draw the
        graphs once it is defined (the draw button)."""
        expression = expression.strip()
        function = self.graph.named(name)
        if only_changed and expression == function.expression2:
            if then_draw:
                self.graph.draw()
            return
        if self.analysis is not None:
            self.analysis.active = False
        self.graph.expect(name)
        self.page.run_task(self._define_graph2, name, expression, then_draw)

    async def _define_graph2(self, name: str, expression: str, then_draw: bool = False) -> None:
        function = self.graph.named(name)
        function.expression2 = expression
        graph = self.graph
        try:
            source, error = await self.calculator.define_graph(
                function.label2, expression, function.variable
            )
            function.define2(source, error)
        finally:
            graph.arrived(name)
        if then_draw:
            self.graph.draw()
        self.refresh()

    def _graph_submit2(self, name: str, expression: str) -> None:
        """A computer's Enter in a yt row."""
        if self.analysis is not None and self.analysis.active:
            return
        self.define_graph2(name, expression)

    def _graph_submit(self, name: str, expression: str) -> None:
        """A computer's Enter in a Graph Editor line: EXE, if a lesson open lets it. While
        Trace or G-Solve has the keys, Enter is theirs (`on_key`), not the line's."""
        if self.analysis is not None and self.analysis.active:
            return
        gate = self.gate
        if gate is not None and not gate.allow_computer("Enter"):
            self.refresh()
            return
        self.define_graph(name, expression)
        if gate is not None:
            gate.ran()

    async def _define_graph(self, name: str, expression: str, then_draw: bool = False) -> None:
        function = self.graph.named(name)
        function.expression = expression
        graph = self.graph
        try:
            await self._compile_line(function)
        finally:
            graph.arrived(name)
        if then_draw:
            self.graph.draw()
        self.refresh()
        if self.debug:
            print(f"CASSIM: DEFINED {name} {function.error or 'ok'}", flush=True)

    async def _compile_line(self, function: GraphFunction) -> None:
        """A line's expression through the engine (a `y◆` line's functions and bounds)."""
        if function.kind == SHADE and function.expression:
            await self._compile_shade(function)
            return
        source, error = await self.calculator.define_graph(
            function.label, function.expression, function.variable
        )
        function.define(source, error)
        if function.kind == SHADE:  # an empty one
            function.define2(None, None)
            function.bounds = EVERYWHERE

    async def _compile_shade(self, function: GraphFunction) -> None:
        """A `y◆` line, `{lower,upper}|L<x<R` (`shade`): it draws, and defines nothing."""
        function.define2(None, None)
        function.bounds = EVERYWHERE
        try:
            parts = shade.parse(function.expression)
        except ValueError as error:
            function.define(None, str(error))
            return
        texts = [t for t in (parts.lower, parts.upper, parts.low, parts.high) if t]
        sources: list[str] = []
        for text in texts:
            # with a second name the engine keeps no definition; a line in y has no graph
            source, error = await self.calculator.define_graph(function.label, text, "x", "y")
            try:
                CompiledFunction(source or "", compile_math_source(source or ""))
            except SyntaxError, ValueError:
                function.define(None, error or "it is not a function of x")
                return
            sources.append(source or "")
        ends = [compile_math_source(source) for source in sources[2:]]
        if ends:
            try:
                (low, high), again = [tuple(float(f(x)) for f in ends) for x in (0.0, 1.0)]
            except ArithmeticError, ValueError, TypeError:
                low, high, again = math.nan, math.nan, ()
            if (low, high) != again or not low < high:
                function.define(None, "the bounds are two numbers, the smaller first")
                return
            function.bounds = (low, high)
        function.define(sources[0], None)
        function.define2(sources[1], None)

    async def _define_graphs(self) -> None:
        """Define every Graph Editor entry that holds an expression (an opened document)."""
        for function in self.graph.functions:
            await self._define_line(function)

    async def _define_line(self, function: GraphFunction) -> None:
        """A line that holds something, both its rows."""
        if function.expression:
            await self._compile_line(function)
        if function.expression2:
            source, error = await self.calculator.define_graph(
                function.label2, function.expression2, function.variable
            )
            function.define2(source, error)

    def _zoom_items(self) -> list[ft.Control]:
        """The Zoom menu in the device's order, the Quick zooms in their own submenu (check 2,
        row I12); a new list each call, as the device's bar and Computer view's each have one."""
        main = tuple(c for c in menus.ZOOM if not c.action.startswith("quick_"))
        quick = tuple(c for c in menus.ZOOM if c.action.startswith("quick_"))
        return [
            *self._choices(main, self.zoom_action),
            ft.SubmenuButton(
                content=menus.QUICK_MENU, controls=self._choices(quick, self.zoom_action)
            ),
        ]

    def zoom_action(self, action: str) -> None:
        """A Zoom menu item (`zooms`)."""
        if action == "factor":
            self.open_zoom_factor()
        elif action == "box":
            self.start_box_zoom()
        else:
            self.box_zoom = False
            if action == "initialize":
                self.original_window, self.original_scales = DEFAULT_WINDOW, DEFAULT_SCALES
            try:
                new = self._zoomed(action)
            except ValueError:  # too far in or out to be a window: the graph stays
                return
            if new is not None:
                self.lower, self.table_active = "graph", False
                points = self.graph.points
                self.graph.draw()  # a zoom is the graph window's: it draws the graphs
                self.graph.points = points  # G-Plot's, still its points
                self.set_window(*new)

    def _zoomed(self, action: str) -> tuple[Window, Scales | None] | None:
        """The window a Zoom item gives, and its scales if it sets them (None for Previous
        with none, or an item not built)."""
        window = self.graph.window
        x_factor, y_factor = self.zoom_factors
        if action.startswith("quick_"):
            return zooms.quick(action, str(self.calculator.settings.angle))
        if action == "previous":
            if self.previous_window is None:
                return None
            return self.previous_window, self.previous_scales
        fixed: dict[str, tuple[Window, Scales]] = {
            "original": (self.original_window, self.original_scales),
            "initialize": (DEFAULT_WINDOW, DEFAULT_SCALES),
        }
        if action in fixed:
            return fixed[action]
        if action == "integer":
            return zooms.integer(window), Scales(zooms.INTEGER_SCALE, zooms.INTEGER_SCALE)
        windows: dict[str, Callable[[], Window]] = {
            "zoom_in": lambda: zooms.by_factor(window, x_factor, y_factor, zoom_in=True),
            "zoom_out": lambda: zooms.by_factor(window, x_factor, y_factor, zoom_in=False),
            "auto": lambda: zooms.auto(window, [f for _, f in self._drawn_functions()]),
            "square": lambda: zooms.square(window),
            "round": lambda: zooms.rounded(window),
        }
        make = windows.get(action)
        return (make(), None) if make else None

    def set_window(self, window: Window, scales: Scales | None = None) -> None:
        """A new View Window (and scales, if given): the graph is drawn again. Zoom ▸ Previous
        swaps back to the one before (check 2, row I19); answers and ∫dx's shading go, and so
        does a Line segment, while the other sketches stay (row I21)."""
        scales = scales or self.graph.scales
        if (window, scales) != (self.graph.window, self.graph.scales):
            self.previous_window, self.previous_scales = self.graph.window, self.graph.scales
        self.graph.window, self.graph.scales = window, scales
        self._window_changed()
        self.box_zoom = False
        self.refresh()

    def _window_changed(self) -> None:
        """What a new window ends: the answers, ∫dx's shading, a Line segment and a waiting
        sketch tool; the inverse is sampled again."""
        self.analysis = None
        self.shaded = []
        self.sketches = sketch.kept_through(self.sketches, self._compiled, self.graph.window)
        self.end_sketch_tool()

    def _compiled(self, name: str) -> Callable[[float], float] | None:
        try:
            return self.graph.named(name).compiled
        except KeyError:
            return None

    def _drawn_functions(self) -> list[tuple[str, Callable[[float], float]]]:
        return [(f.name, f.compiled) for _, f in self.graph.drawn() if f.compiled is not None]

    def open_zoom_factor(self, values: dict[str, str] | None = None) -> ft.AlertDialog | ScreenForm:
        """Factor: the x and y factors Zoom In and Zoom Out use."""
        names = zooms.FACTOR_FIELDS
        typed = {
            name: window_text(value) for name, value in zip(names, self.zoom_factors, strict=True)
        }
        typed.update(values or {})

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                x, y = (_field_value(name, values[name]) for name in names)
                for zoom_in in (True, False):  # refuses a factor that gives no window
                    zooms.by_factor(self.graph.window, x, y, zoom_in=zoom_in)
            except ValueError as error:
                return _sentence(str(error))
            return lambda: setattr(self, "zoom_factors", (x, y))

        if self.device:
            fields = tuple(Field(name, name, typed[name]) for name in names)
            return self._open_screen(
                zooms.FACTOR_TITLE, fields, check, elsewhere=self.open_zoom_factor
            )
        fields = [
            ft.TextField(label=name, value=typed[name], dense=True, width=110) for name in names
        ]
        problem = ft.Text("", size=12)

        def done(_: object) -> None:
            values = {name: field.value or "" for name, field in zip(names, fields, strict=True)}
            self._flet_ok(problem, values, check)

        fields[-1].on_submit = done
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(zooms.FACTOR_TITLE),
            content=ft.Column([ft.Row(list(fields)), problem], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def open_draw_shade(self, values: dict[str, str] | None = None) -> ft.AlertDialog | ScreenForm:
        """◆ ▸ Draw Shade: the two functions and the x values between which to shade. OK puts
        the region on the next empty line as `{0,3}|4<x<6`, ticked, and draws it (check 6, AV9;
        the device's Style button is not here: a tap on the line's style is the way)."""
        names = shade.FIELDS
        typed = dict.fromkeys(names, "") | (values or {})

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                text = shade.line(*(values[name] for name in names))
            except ValueError as error:
                return _sentence(str(error))
            return lambda: self._add_shade(text)

        if self.device:
            boxes = tuple(Field(name, name, typed[name]) for name in names)
            return self._open_screen(shade.TITLE, boxes, check, elsewhere=self.open_draw_shade)
        fields = [ft.TextField(label=n, value=typed[n], dense=True, width=230) for n in names]
        problem = ft.Text("", size=12)

        def done(_: object) -> None:
            values = {name: field.value or "" for name, field in zip(names, fields, strict=True)}
            self._flet_ok(problem, values, check)

        fields[-1].on_submit = done
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(shade.TITLE),
            content=ft.Column([*fields, problem], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def _add_shade(self, text: str) -> None:
        """Draw Shade's region on the first empty line, drawn at once."""
        typed = self.graph_line if self._graph_text().strip() else ""  # not yet stored
        empty = (
            f
            for f in self.graph.front
            if not f.expression and not f.expression2 and f.name != typed
        )
        function = next(empty, None)
        if function is None:
            self.shell.notice(shade.TITLE, "Every line of the Graph Editor is in use.")
            return
        function.kind, function.checked = SHADE, True
        self.define_graph(function.name, text, then_draw=True)

    def start_box_zoom(self) -> None:
        """Box: the next drag on the graph draws a box, and the graph zooms into it; a tap ends
        Box (check 2, row I19)."""
        self.end_sketch_tool()
        if self.app_name != GRAPH_APP:
            self.show_app(GRAPH_APP)
        self.box_zoom, self.box_from = True, None
        self.analysis, self.lower = None, "graph"
        self.refresh()

    def end_box_zoom(self) -> None:
        self.box_zoom, self.box_from = False, None
        self.refresh()

    def _box_start(self, event: ft.DragStartEvent) -> None:
        ft.context.disable_auto_update()
        if event.local_position is not None:
            self.box_from = (event.local_position.x, event.local_position.y)

    def _box_moved(self, event: ft.DragUpdateEvent) -> None:
        """The box follows the finger: the analysis layer alone is sent."""
        ft.context.disable_auto_update()
        kept = self.graph_layers.get("analysis")
        if self.box_from is None or event.local_position is None or kept is None:
            return
        (x0, y0), x1, y1 = self.box_from, event.local_position.x, event.local_position.y
        self.box_to = (x1, y1)
        box = Box(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), Stroke("pointer", 2))
        kept.shapes = layer_shapes(Layer("analysis", (box,)), _graph_colours(self.theme))
        _safe_update(kept)

    def _box_end(self, _: ft.DragEndEvent) -> None:
        ft.context.disable_auto_update()
        start, end = self.box_from, self.box_to
        self.box_from, self.box_to = None, None
        if start is None or end is None:
            self.end_box_zoom()  # no drag: a tap ends Box
            return
        width, height = self._drawn_size()
        window = zooms.box(self.graph.window, width, height, start, end)
        if window is None:  # too small to zoom into: as a tap, Box ends
            self.end_box_zoom()
            return
        self.set_window(window)

    # ---- Analysis: Trace and G-Solve (SDD-16 section 5; `gsolve`) -------------------------------

    def _analysis_menu(self) -> list[ft.Control]:
        """Analysis: Trace, Sketch's items, G-Solve's items, Modify."""
        items: list[ft.Control] = []
        for choice in menus.ANALYSIS:
            if choice.action == "gsolve":
                items.append(self._gsolve_menu())
                continue
            if choice.action == "sketch":
                items.append(self._sketch_menu())
                continue
            items.append(
                ft.MenuItemButton(
                    content=choice.label,
                    disabled=not choice.action,
                    tooltip=None if choice.action else "Not in Cauchy yet",
                    on_click=lambda _, a=choice.action: (
                        self.choose_modify() if a == "modify" else self.start_trace()
                    ),
                )
            )
        return items

    def _gsolve_menu(self) -> ft.SubmenuButton:
        """G-Solve's items, in the device's order (a new menu each call: the Analysis menu
        and Computer view's graph toolbar each have one)."""
        return ft.SubmenuButton(
            content=_label(menus.ANALYSIS, "gsolve"), controls=self._gsolve_items(gsolve.MENU)
        )

    def _gsolve_items(self, items: tuple[gsolve.MenuItem, ...]) -> list[ft.Control]:
        controls: list[ft.Control] = []
        for first, second in items:
            if isinstance(second, tuple):  # a submenu: its label, then its items
                controls.append(
                    ft.SubmenuButton(content=first, controls=self._gsolve_items(second))
                )
                continue
            item = ft.MenuItemButton(
                content=second,
                disabled=not first,
                tooltip=None if first else "Not in Cauchy yet",
                on_click=lambda _, a=first: self.choose_gsolve(a),
            )
            if first in gsolve.MEETS:
                self.intersection_items.append(item)
            controls.append(item)
        return controls

    def _grey_intersection(self) -> None:
        """Intersection and ∫dx Intersection are greyed while fewer than two
        graphs are drawn (check 2, row I1)."""
        two = len(self._drawn_names()) >= 2  # noqa: PLR2004 (two graphs meet)
        for item in self.intersection_items:
            self.menus_changed |= item.disabled == two
            item.disabled = not two

    # ---- Analysis ▸ Sketch (`sketch`) -----------------------------------------------------------

    def _sketch_menu(self) -> ft.SubmenuButton:
        """Sketch's items, in the device's order (a new menu each call, as G-Solve's)."""
        return ft.SubmenuButton(
            content=_label(menus.ANALYSIS, "sketch"),
            controls=[
                ft.MenuItemButton(
                    content=label,
                    disabled=not action,
                    tooltip=None if action else "Not in Cauchy yet",
                    on_click=lambda _, a=action: self.start_sketch(a),
                )
                for label, action in sketch.MENU
            ],
        )

    def start_sketch(self, action: str) -> ft.AlertDialog | ScreenForm | None:
        """A Sketch item: Cls clears; Tangent and Normal show a pointer and a live line; Plot,
        Line, Circle and Text wait for taps; Inverse draws at once; the rest ask for a value."""
        self.sketch_tool, self.sketch_taps = None, []
        if action == "cls":
            self.sketches, self.sketch_message = [], ""
            self._draw_sketch()
            return None
        name = self._analysed(sketch.LABELS[action])
        if name is None:
            return None
        self.analysis = None
        if action == "inverse":
            self.refresh()  # the table or Trace's cross goes
            self.sketch_inverse(name)
            return None
        if action in sketch.POINTER:
            w = self.graph.window
            self.analysis = Analysis(action, name, given=((w.x_min + w.x_max) / 2,))
            self.refresh()
            return None
        if action in sketch.TAPS and action != "text":
            self.sketch_tool = action  # its name shows at the right of the graph till it ends
            self.refresh()
            return None
        self.refresh()
        # Text: the words first, then a tap places them (check 3, N6)
        return self.enter_text(self._place_text) if action == "text" else self._ask_sketch(action)

    def _ask_sketch(self, action: str) -> ft.AlertDialog | ScreenForm:
        """The value Vertical (x) or Horizontal (y) needs."""
        label = gsolve.X_VALUE if sketch.NEEDS[action] == "x" else gsolve.Y_VALUE
        return self.enter_value((label,), lambda values: self.sketch_value(action, values[0]))

    def sketch_value(self, action: str, value: float) -> None:
        """Draw Tangent or Normal at x on the selected graph, or Vertical or Horizontal at the
        value."""
        if action == "vertical":
            self.sketches.append(sketch.Mark("vertical", at=value))
            self.sketch_message = ""
        elif action == "horizontal":
            self.sketches.append(sketch.Mark("line", slope=0.0, at=value))
            self.sketch_message = ""
        else:
            name = self._analysed(sketch.LABELS[action])
            if name is None:
                return
            function = self.graph.named(name).compiled
            found = sketch.tangent(function, value, normal=action == "normal") if function else None
            if found is None:
                self.sketch_message = "Undefined"  # [TBC] the device's message
            else:
                self.sketches.append(found[0])
                self.sketch_message = found[1]
        self._draw_sketch()

    def _fix_line(self) -> None:
        """EXE during Tangent or Normal: the line at the pointer is drawn, with its equation in
        the bar under the graph (check 2, row I21)."""
        analysis = self.analysis
        assert analysis is not None
        self.analysis = None
        self.sketch_value(analysis.action, analysis.given[0])
        self._draw_analysis()

    def sketch_inverse(self, name: str) -> None:
        """Inverse: x = f(y) of graph `name` (the selected one), over it, with its equation in
        the bar (`x=y^2-y-2`; check 2, row I22)."""
        function = self.graph.named(name).compiled
        if function is None:
            return
        self.sketches.append(sketch.inverse(function, self.graph.window, name=name))
        swapped = _LONE_X.sub("y", self._expression_shown(name))
        self.sketch_message = f"x={swapped}"
        self._draw_sketch()

    def _sketch_tap(self, x: float, y: float) -> None:
        """A tap during Plot, Line, Circle or Text: a point, an end, the centre and a point on
        the circle, or where the text goes."""
        tool = self.sketch_tool
        if tool == "plot":
            self.sketches.append(sketch.Mark("point", x=x, y=y))
            self.sketch_tool = None  # one tap plots and ends Plot (follow-up 4)
        elif tool == "text":
            self.sketch_tool = None
            self._sketch_text(x, y, self.sketch_words)
            return
        else:
            if tool == "distance":
                x, y = self._on_a_dot(x, y)
            if self.sketch_taps and self._same_spot(self.sketch_taps[0], (x, y)):
                return  # the same spot again: still waiting for the other end
            self.sketch_taps.append((x, y))
            if len(self.sketch_taps) < sketch.TAPS[tool or "line"]:
                self._draw_sketch()  # the first end's cross
                return
            (x1, y1), (x2, y2) = self.sketch_taps
            if tool == "circle":
                self.sketches.append(sketch.Mark("circle", x=x1, y=y1, x2=x2, y2=y2))
            elif tool == "distance":
                self.sketches += [
                    sketch.Mark("cross", x=x1, y=y1),
                    sketch.Mark("cross", x=x2, y=y2),
                ]
                self.sketch_message = f"D={math.hypot(x2 - x1, y2 - y1):.15g}"
            else:
                self.sketches.append(sketch.Mark("segment", x=x1, y=y1, x2=x2, y2=y2))
                self.sketch_message = sketch.through(x1, y1, x2, y2)
            self.sketch_tool, self.sketch_taps = None, []
        self._draw_sketch()

    def _on_a_dot(self, x: float, y: float) -> tuple[float, float]:
        """The nearest of the screen's dots, where Distance's taps go (check 6, AV7)."""
        w = self.graph.window
        across, up = zooms.dots(w)
        at_x = w.x_min + round((x - w.x_min) / across) * across
        at_y = w.y_min + round((y - w.y_min) / up) * up
        return round(at_x, 10), round(at_y, 10)

    def _place_text(self, text: str) -> None:
        """Input Text's OK: `Text` shows at the right of the graph till a tap places it."""
        if text:
            self.sketch_tool, self.sketch_words = "text", text
            self.refresh()

    def _sketch_text(self, x: float, y: float, text: str) -> None:
        if text:
            self.sketches.append(sketch.Mark("text", x=x, y=y, text=text))
        self._draw_sketch()

    def end_sketch_tool(self) -> None:
        """Plot, Line, Circle or Text stops waiting for taps (another tool, Esc or Clear)."""
        self.sketch_tool, self.sketch_taps = None, []

    def clear_sketches(self) -> None:
        """A drawn graph changed: the sketches go."""
        self.sketches, self.sketch_message = [], ""
        self.sketch_tool, self.sketch_taps = None, []

    def _same_spot(self, a: tuple[float, float], b: tuple[float, float]) -> bool:
        """Two points within two pixels of each other on the graph."""
        width, height = self._drawn_size()
        w = self.graph.window
        dx = (a[0] - b[0]) * width / (w.x_max - w.x_min)
        dy = (a[1] - b[1]) * height / (w.y_max - w.y_min)
        return math.hypot(dx, dy) < _SAME_SPOT

    def _sketch_layer(self, width: float, height: float) -> Layer:
        layer = sketch.layer(self.sketches, self.graph.window, width, height)
        shapes = list(layer.shapes)
        size = self.plan.px(11) if self.device else self.cs(13)
        if self.sketch_tool is not None:  # `Plot` at the right while it waits (row I22)
            label = sketch.LABELS[self.sketch_tool]
            shapes.append(Label(width - 4, height - size * 3.2, label, size, "ink", Align.RIGHT))
        for x, y in self.sketch_taps:  # Line's first end: a cross (row I21)
            px, py = self.graph.window.to_screen(x, y, width, height)
            shapes.append(Segments(_cross(px, py), Stroke("pointer", 2.0)))
        if self.sketch_message:
            band = height - size * 1.7
            strip = ((0, band), (width, band), (width, height), (0, height))
            shapes.append(Fill(strip, "screen", 1.0))
            shapes.append(Label(4, band + size * 0.3, self.sketch_message, size=size, colour="ink"))
        return Layer("sketch", tuple(shapes))

    def _draw_sketch(self) -> None:
        """Sketch's layer alone."""
        kept = self.graph_layers.get("sketch")
        if kept is None or self.app_name != GRAPH_APP:
            self.refresh()
            return
        ft.context.disable_auto_update()
        width, height = self._drawn_size()
        kept.shapes = layer_shapes(self._sketch_layer(width, height), _graph_colours(self.theme))
        _safe_update(kept)

    # ---- Enter Value, and the keys that open it -----------------------------------------------

    def enter_value(
        self,
        labels: tuple[str, ...],
        then: Callable[[tuple[float, ...]], None],
        *,
        typed: str = "",
        values: tuple[str, ...] = (),
    ) -> ft.AlertDialog | ScreenForm:
        """The device's Enter Value dialog: a field for each label, the first holding what was
        typed. OK (or Enter on a computer's keyboard) takes the numbers; the device's hard EXE
        does not (check 2, Part I notes): on the screen it goes on to the next box."""
        starts = values or (typed, *("" for _ in labels[1:]))

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                given = tuple(_field_value(label, values[label]) for label in labels)
            except ValueError as error:
                return _sentence(str(error))
            return lambda: then(given)

        if self.device:
            fields = tuple(
                Field(label, label, start) for label, start in zip(labels, starts, strict=True)
            )
            form = self._open_screen(
                gsolve.ENTER_VALUE,
                fields,
                check,
                elsewhere=lambda kept: self.enter_value(
                    labels, then, values=tuple(kept.get(label, "") for label in labels)
                ),
                lesson=self.gate is not None,
            )
            if typed:  # the key that opened it goes on typing after it
                form.selected, form.cursor = False, len(typed)
            return form
        fields = [
            ft.TextField(label=label, value=start, dense=True, width=140, autofocus=index == 0)
            for index, (label, start) in enumerate(zip(labels, starts, strict=True))
        ]
        problem = ft.Text("", size=12)

        def done(_: object) -> None:
            values = {label: f.value or "" for label, f in zip(labels, fields, strict=True)}
            self._flet_ok(problem, values, check)

        fields[-1].on_submit = done
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(gsolve.ENTER_VALUE),
            content=ft.Column([ft.Row(list(fields), wrap=True), problem], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def enter_text(self, then: Callable[[str], None]) -> ft.AlertDialog | ScreenForm:
        """Sketch ▸ Text's words, asked first in the dialog `Input Text` (check 3, N6)."""
        if self.device:
            return self._open_screen(
                INPUT_TEXT,
                (Field("text", "Text"),),
                lambda values: lambda: then(values["text"]),
                elsewhere=lambda _: self.enter_text(then),
            )
        field = ft.TextField(label="Text", dense=True, width=220, autofocus=True)

        def done(_: object) -> None:
            self.page.pop_dialog()
            then(field.value or "")

        field.on_submit = done
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(INPUT_TEXT),
            content=field,
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def _value_key(self, text: str) -> bool:
        """A number key on the graph or the table: where the device waits for a value, it opens
        Enter Value with the key's character in it (check 2, rows I5, I9, I14, I21, I22)."""
        if self.app_name != GRAPH_APP or len(text) != 1 or text not in _VALUE_KEYS:
            return False
        typed = "-" if text == "−" else text
        analysis = self.analysis
        if analysis is not None and analysis.active and not self.editor_focused:
            return self._pointer_value(analysis, typed)
        if self.sketch_tool == "plot":
            self.end_sketch_tool()
            self.enter_value((gsolve.X_VALUE, gsolve.Y_VALUE), self._plot_typed, typed=typed)
            return True
        if self._on_table() and not self.editor_focused:
            table, column = self._table_columns(), self.table_cursor.column
            if column < len(table) and not table[column].graph:  # x, or θ, t or y
                self.enter_value((f"{table[column].name}-value",), self._table_x, typed=typed)
                return True
        return False

    def _pointer_value(self, analysis: Analysis, typed: str) -> bool:
        """A number typed at Trace's, Tangent's, Normal's or ∫dx's pointer."""
        if analysis.action in _POINTER_ACTIONS:
            curve = self._curve(analysis.name)
            label = gsolve.X_VALUE if curve is None else curve.value_label
            self.enter_value((label,), self._pointer_to, typed=typed)
            return True
        if analysis.action not in {"integral", "volume"} or analysis.found:
            return False  # ∫dx Root's bounds are its roots: nothing to type
        lower = analysis.lower
        bounds = (typed, "") if lower is None else (window_text(lower), typed)
        self.enter_value(
            (gsolve.LOWER, gsolve.UPPER),
            lambda given: self.solve_graph(analysis.action, analysis.name, given=given),
            values=bounds,
        )
        return True

    def _pointer_to(self, given: tuple[float, ...]) -> None:
        """Trace's, Tangent's or Normal's pointer to a typed x (dashed lines to the axes)."""
        analysis = self.analysis
        if analysis is None:
            return
        analysis.given, analysis.typed = (given[0],), True
        self._draw_analysis()

    def _plot_typed(self, given: tuple[float, ...]) -> None:
        self.sketches.append(sketch.Mark("point", x=given[0], y=given[1]))
        self._draw_sketch()

    def _table_x(self, given: tuple[float, ...]) -> None:
        """A typed x replaces the selected row's x (row I14)."""
        rows = self._rows()
        if self.table_cursor.row < len(rows):
            rows[self.table_cursor.row] = given[0]
        self.refresh()

    def _rows(self) -> list[float]:
        """The table's x values, to be changed."""
        if self.table_rows is None:
            self.table_rows = self.table_input.xs()
        return self.table_rows

    def change_rows(self, action: str) -> None:
        """T-Fact ▸ Delete, Insert and Add, on the cursor's row: Insert puts a copy of it above
        and Add one below, to type over (check 6 AV15)."""
        rows, at = self._rows(), self.table_cursor.row
        if not at < len(rows):
            return
        if action == "delete":
            if len(rows) > 1:  # the last one stays (check 7, BJ8)
                del rows[at]
        elif len(rows) < number_table.MOST_ROWS:
            rows.insert(at, rows[at])
            if action == "add":
                self.table_cursor.row += 1
        self.refresh()

    # ---- the graphs Trace and G-Solve work on ----------------------------------------------

    def _drawn_names(self, action: str = "") -> list[str]:
        """The graphs drawn that Trace or a G-Solve item works on: the `y=` ones, and for some
        the polar, parametric and `x=` ones (`traced.kinds`)."""
        wanted = traced.kinds(action)
        return [function.name for _, function in self.graph.plotted() if function.kind in wanted]

    def _curve(self, name: str) -> traced.Curve | None:
        """The line `name` as Trace follows it, by x, θ, t or y."""
        angle = self.calculator.settings.angle
        return traced.curve(self.graph, self.graph.named(name), angle)

    def _analysed(self, title: str, action: str = "") -> str | None:
        """The graph Trace and Sketch work on: the Graph Editor's selected line if it is
        drawn, else the first drawn; None (with a notice) if none is drawn."""
        names = self._drawn_names(action)
        if not names:
            message = "No graph is drawn: type a function in the Graph Editor."
            if self.graph.plotted():
                message = "None of the graphs drawn is of a type this works on: draw a y= graph."
            self.shell.notice(title, message)
            return None
        if self.app_name != GRAPH_APP:
            self.show_app(GRAPH_APP)
        self.lower, self.table_active, self.box_zoom = "graph", False, False
        self.editor_focused = False
        self.graph.draw()  # in the graph window, which draws the graphs
        self.end_sketch_tool()
        return self.graph_line if self.graph_line in names else names[0]

    def _expression_shown(self, name: str, *, second: bool = False) -> str:
        """A graph's expression as the device writes it over the graph: `x^3-3·x` (a number
        before a letter gets its `·`; check 2, row I2)."""
        function = self.graph.named(name)
        expression = function.expression2 if second else function.expression
        expression = _BRACKETED_POWER.sub(r"^\1", expression)  # the 2D line's `x^(3)`: `x^3`
        return _NUMBER_THEN_NAME.sub("·", expression.replace("*", "·"))

    def line_shown(self, name: str) -> str:
        """A graph's whole line over the graph and the table: `y1=x^2-4`, `r2=2·θ`, and a
        parametric one's two parts."""
        function = self.graph.named(name)
        text = f"{function.label}={self._expression_shown(name)}"
        if function.kind != PARAMETRIC:
            return text
        second = self._expression_shown(name, second=True)
        return f"{text}   {function.label2}={second}"

    def start_trace(self) -> None:
        """Trace: a cross on the graph from the middle of the window, moved by ◀ and ▶ two dots
        at a time; ▲ and ▼ change graph; a number typed jumps to that x; Esc or Clear stops. A
        polar or parametric graph is followed by θ or t, an `x=` one by y (`traced`)."""
        name = self._analysed("Trace", "trace")
        curve = None if name is None else self._curve(name)
        if name is None or curve is None:
            return
        self.analysis = Analysis("trace", name, given=(curve.start(self.graph.window),))
        self.refresh()

    def choose_gsolve(self, action: str) -> None:
        """A G-Solve item chosen from the menu, if a lesson open lets it."""
        gate = self.gate
        if gate is not None and not gate.chose(gsolve_path(action)):
            self.refresh()
            return
        self.start_gsolve(action)
        if gate is not None:
            gate.ran()
            self._lesson_moved()

    def start_gsolve(self, action: str) -> None:
        """A G-Solve item. With more graphs drawn than it needs, it first asks which: ▲ and ▼
        offer each (recoloured and named at the top left) and EXE picks it (check 2, rows I7
        and I11); Intersection with two graphs asks nothing."""
        self.end_sketch_tool()
        if action == "distance":  # two taps, and no graph to choose (check 6, AV7)
            self.analysis, self.sketch_message, self.sketch_tool = None, "", action
            self.refresh()
            return
        name = self._analysed(gsolve.LABELS[action], action)
        if name is None:
            return
        names = self._drawn_names(action)
        if action in gsolve.MEETS:
            if len(names) < 2:  # noqa: PLR2004 (two graphs meet)
                title = gsolve.LABELS[action]
                self.shell.notice(title, f"{title} needs two graphs drawn.")
                return
            if len(names) == 2:  # noqa: PLR2004
                self._gsolve_on(action, names[0], names[1])
                return
        elif len(names) < 2:  # noqa: PLR2004
            self._gsolve_on(action, name)
            return
        self.analysis = Analysis("pick", names[0], then=action)
        self.refresh()

    def _gsolve_on(self, action: str, name: str, other: str | None = None) -> None:
        """Run a G-Solve item on its graphs: ∫dx and the volume start with a pointer (∫dx Root
        and ∫dx Intersection on the first root or intersection), y-Cal and x-Cal ask for their
        value, the rest answer at once."""
        needs = gsolve.NEEDS[action]
        if action in gsolve.BETWEEN:
            function, second = self._compiled(name), self._compiled(other) if other else None
            if function is None:
                return
            places = gsolve.solve(gsolve.BETWEEN[action], function, self.graph.window, other=second)
            if len(places) < 2:  # noqa: PLR2004 (nothing lies between fewer than two)
                self.end_analysis()
                self.refresh()
                self.not_found()
                return
            stops = tuple(place.x for place in places)
            self.analysis = Analysis(action, name, other=other, given=stops[:1], stops=stops)
            self.refresh()
        elif action in gsolve.INTEGRALS:  # pointer first: `Lower`, then `Upper` (row I5)
            w = self.graph.window
            self.analysis = Analysis(action, name, given=((w.x_min + w.x_max) / 2,))
            self.refresh()
        elif needs in {"x", "y"}:
            self.ask_gsolve(action, name, needs)
        else:
            self.solve_graph(action, name, other=other)

    def _pick(self) -> None:
        """EXE while G-Solve asks for a graph: the one offered is picked."""
        analysis = self.analysis
        assert analysis is not None
        chosen = (*analysis.chosen, analysis.name)
        wanted = 2 if analysis.then in gsolve.MEETS else 1
        if len(chosen) < wanted:
            names = [n for n in self._drawn_names(analysis.then) if n not in chosen]
            analysis.chosen, analysis.name = chosen, names[0]
            self.refresh()
            return
        self._gsolve_on(analysis.then, chosen[0], chosen[1] if wanted == 2 else None)  # noqa: PLR2004

    def solve_graph(
        self, action: str, name: str, *, other: str | None = None, given: tuple[float, ...] = ()
    ) -> None:
        """Find every answer to `action` for graph `name` and show the first; none gives the
        device's ERROR! dialog, Not Found (check 2, rows I4 and I8)."""
        function = self.graph.named(name).compiled
        second = self.graph.named(other).compiled if other else None
        if function is None:
            return
        curve = self._curve(name)
        if curve is not None and curve.turns:  # x-Cal and y-Cal of a polar or parametric graph
            found = curve.solve(action, given[0])
        else:
            found = gsolve.solve(action, function, self.graph.window, other=second, given=given)
        if not found:
            self.analysis = None
            self.refresh()
            self.not_found()
            return
        self.analysis = Analysis(action, name, found=found, other=other, given=given)
        if action in gsolve.INTEGRALS:  # the shading stays till it is drawn again (row I5)
            mirrored = action == "volume"
            self.shaded.append(Shaded(name, *gsolve._ordered(given), other, mirrored=mirrored))
        self.refresh()
        if self.debug:
            print(f"CASSIM: GRAPH {gsolve.readout(action, found[0])}", flush=True)

    def not_found(self) -> ft.AlertDialog:
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(gsolve.ERROR_TITLE),
            content=ft.Text(gsolve.NOT_FOUND),
            actions=[ft.TextButton("OK", on_click=lambda _: self.page.pop_dialog())],
        )
        self.page.show_dialog(dialog)
        if self.debug:
            print(f"CASSIM: GRAPH {gsolve.NOT_FOUND}", flush=True)
        return dialog

    def ask_gsolve(self, action: str, name: str, needs: str) -> ft.AlertDialog | ScreenForm:
        """The values a G-Solve item needs, in Enter Value: x (y-Cal), y (x-Cal), or a lower
        and an upper x (∫dx, when a number is typed at its pointer)."""
        curve = self._curve(name)
        turns = curve is not None and curve.turns
        labels = {
            "x": (gsolve.X_VALUE if curve is None else curve.value_label,),
            "y": (traced.R_VALUE if turns else gsolve.Y_VALUE,),
            "range": (gsolve.LOWER, gsolve.UPPER),
        }[needs]
        return self.enter_value(labels, lambda given: self.solve_graph(action, name, given=given))

    def end_analysis(self) -> None:
        modified = self.analysis is not None and self.analysis.edit is not None
        self.analysis = None
        if modified:
            self.refresh()  # its bar goes too
        else:
            self._draw_analysis()

    # ---- Analysis ▸ Modify (`modify`) -----------------------------------------------------------

    def choose_modify(self) -> None:
        """Modify chosen from the menu, if a lesson open lets it."""
        gate = self.gate
        if gate is not None and not gate.chose(MODIFY_PATH):
            self.refresh()
            return
        self.start_modify()
        if gate is not None:
            gate.ran()
            self._lesson_moved()

    def start_modify(self) -> None:
        """Modify: ◀ and ▶ move the graph down and up, or change a number of its formula, shown
        under the graph, and the graph follows; the Graph Editor's line is left alone (check 6,
        AV11; check 7, BA5)."""
        name = self._analysed("Modify")
        if name is not None:
            self.end_sketch_tool()
            self._modify(name)

    def _modify(self, name: str) -> None:
        function = self.graph.named(name)
        edit = modify.Edit(function.expression)
        self.analysis = Analysis("modify", name, edit=edit, trial=function.compiled)
        self.refresh()

    def _modify_by(self, steps: int) -> None:
        """◀ or ▶: the number changed. Presses made while a graph is worked out are drawn
        together after it."""
        edit = self.analysis.edit if self.analysis is not None else None
        if edit is None or not edit.by(steps):
            return
        self._show_modify()
        self._lesson_moved()
        self.modify_again = True
        if not self.modifying:
            self.modifying = True
            self.page.run_task(self._follow_modify)

    def _modify_pick(self, at: int) -> None:
        """A number tapped: the one ◀ and ▶ change, or the whole formula if it was already."""
        edit = self.analysis.edit if self.analysis is not None else None
        if edit is not None:
            edit.pick(modify.WHOLE if at == edit.at else at)
            self._show_modify()
            self._lesson_moved()

    async def _follow_modify(self) -> None:
        try:
            while self.modify_again:
                self.modify_again = False
                analysis = self.analysis
                if analysis is None or analysis.edit is None:
                    return
                # with a second name the engine compiles the formula and defines nothing
                source, _ = await self.calculator.define_graph(
                    analysis.name, analysis.edit.text, "x", "y"
                )
                try:
                    trial = CompiledFunction(source or "", compile_math_source(source or ""))
                except SyntaxError, ValueError:
                    trial = None
                analysis.trial = trial
                if self.analysis is analysis:  # not another graph's, nor ended meanwhile
                    self._draw_analysis()
                    if self.debug:
                        print(f"CASSIM: MODIFY {analysis.edit.text}", flush=True)
        finally:
            self.modifying = False

    def _show_modify(self) -> None:
        self._draw_modify()
        _safe_update(self.modify_bar)

    def _draw_modify(self) -> None:
        """The bar under the graph: ◀, the formula with its numbers to tap, ▶, and Copy."""
        analysis = self.analysis
        edit = analysis.edit if analysis is not None else None
        self.modify_bar.visible = edit is not None
        if edit is None or analysis is None:
            self.modify_bar.content = None
            return
        px, theme = self.plan.px if self.device else self.cs, self.theme
        size, tall = px(13), px(28)

        def button(
            text: str, tip: str, press: Callable[[], object], *, edge: str | None = None
        ) -> ft.Control:
            """`edge` is a number's outline: none for one not chosen, which has it unseen."""
            key = ft.Container(
                ft.Text(text, size=size, color=theme.screen_text),
                height=tall if edge is None else px(22),
                padding=ft.Padding.symmetric(horizontal=px(7)),
                alignment=ft.Alignment.CENTER,
                border=None if edge is None else ft.Border.all(px(1.5), edge),
                border_radius=3,
                on_click=lambda _: press(),
                ink=True,
            )
            return ft.Semantics(content=key, button=True, label=tip)

        def piece(text: str, at: int | None) -> ft.Control:
            shown = text.replace("*", "·")
            if at is None:
                return ft.Text(shown, size=size, color=theme.screen_text)
            chosen = at == edit.at
            tip = f"{shown}, the number to change" if chosen else f"Change {shown}"
            edge = theme.panel_accent if chosen else theme.screen
            # as wide as a finger needs: a digit alone was 16 px, and easily missed (Pixel 6)
            return button(shown, tip, lambda: self._modify_pick(at), edge=edge)

        label = self.graph.named(analysis.name).label
        formula = ft.Row(
            [
                ft.Text(f"{label}=", size=size, color=theme.screen_text),
                *(piece(text, at) for text, at in edit.pieces()),
            ],
            spacing=0,
            scroll=ft.ScrollMode.AUTO,
        )
        whole = theme.panel_accent if edit.at == modify.WHOLE else theme.screen
        marked = ft.Container(
            formula, border=ft.Border.all(px(1.5), whole), border_radius=3, expand=True
        )
        self.modify_bar.content = ft.Row(
            [
                button("◀", "Down by 1", lambda: self._modify_by(-1)),
                marked,
                button("▶", "Up by 1", lambda: self._modify_by(1)),
                button("Copy", "Copy the formula", lambda: self.shell.copy(edit.text)),
            ],
            spacing=0,
        )
        self.modify_bar.bgcolor = theme.screen
        self.modify_bar.border = ft.Border.all(1, theme.menu_disabled)
        self.modify_bar.border_radius = 4

    def _waiting(self, analysis: Analysis, width: float, height: float, size: float) -> list[Shape]:
        """What shows while a command has no answer to give: its name at the right, and the
        graph Modify is changing, thick."""
        shapes: list[Shape] = []
        label = "Modify"
        if analysis.action == "pick":
            label = gsolve.SHOWN.get(analysis.then, gsolve.LABELS[analysis.then])
        elif analysis.trial is not None:
            view = Viewport(self.graph.window, width, height)
            stroke = Stroke(self.graph.colour(analysis.name), _MODIFIED_WIDTH)
            shapes.extend(sample_function(analysis.trial, view, stroke=stroke))
        shapes.append(Label(width - 4, height - size * 1.6, label, size, "ink", Align.RIGHT))
        return shapes

    def _analysis_key(self, action: str) -> bool:
        """The keys during Trace, G-Solve or a Sketch pointer: ◀ ▶ move along, ▲ ▼ change
        graph, EXE picks a graph, fixes ∫dx's bound or a tangent, Esc and Clear stop. False
        for any other key."""
        analysis = self.analysis
        assert analysis is not None
        if action in (kb.LEFT, kb.RIGHT):
            if analysis.action != "pick":
                self._analysis_step(-1 if action == kb.LEFT else 1)
        elif action in (kb.UP, kb.DOWN):
            self._analysis_graph(-1 if action == kb.UP else 1)
        elif action == kb.EXE:
            self._analysis_exe()
        elif action == kb.CLEAR and self.busy:
            return False  # Break comes first (`_clear_key`)
        elif action in (kb.ESC, kb.CLEAR):
            self.end_analysis()
        else:
            return False
        return True

    def _analysis_exe(self) -> None:
        analysis = self.analysis
        assert analysis is not None
        if analysis.action == "pick":
            self._pick()
        elif analysis.edit is not None:  # Modify: the number before
            analysis.edit.before()
            self._show_modify()
            self._lesson_moved()
        elif analysis.action == "trace":
            self._fix_traced(analysis)
        elif analysis.action in sketch.POINTER:
            self._fix_line()
        elif analysis.action in gsolve.INTEGRALS and not analysis.found:
            x = analysis.given[0]
            if analysis.lower is None:
                analysis.lower = x
                self._draw_analysis()
            elif not analysis.stops or x != analysis.lower:  # one root bounds nothing
                bounds = (analysis.lower, x)
                self.solve_graph(analysis.action, analysis.name, other=analysis.other, given=bounds)

    def _fix_traced(self, analysis: Analysis) -> None:
        """EXE during Trace leaves the point and its `(x,y)` on the graph, and Trace goes on
        (check 3, N3)."""
        curve = self._curve(analysis.name)
        point = curve.point(analysis.given[0]) if curve is not None else None
        if point is not None:
            text = gsolve.point_label(point)
            self.sketches.append(sketch.Mark("fixed", x=point.x, y=point.y, text=text))
            self._draw_sketch()

    def _analysis_step(self, step: int) -> None:
        analysis = self.analysis
        assert analysis is not None
        if analysis.edit is not None:
            self._modify_by(step)
            return
        if analysis.stops and not analysis.found:  # from root to root
            stops = analysis.stops
            at = max(0, min(len(stops) - 1, stops.index(analysis.given[0]) + step))
            analysis.given = (stops[at],)
        elif analysis.action in _POINTER_ACTIONS or (
            analysis.action in gsolve.INTEGRALS and not analysis.found
        ):
            curve = self._curve(analysis.name)
            if curve is None:
                return
            to = curve.moved(analysis.given[0], step, self.graph.window)
            analysis.given, analysis.typed = (to,), False
        elif analysis.found:
            analysis.index = max(0, min(len(analysis.found) - 1, analysis.index + step))
        self._draw_analysis()

    def _analysis_graph(self, step: int) -> None:
        """▲ ▼: the graph above or below among those drawn (and not picked already)."""
        analysis = self.analysis
        assert analysis is not None
        if analysis.action in gsolve.BETWEEN:
            return  # its bounds are this graph's own roots
        action = analysis.then if analysis.action == "pick" else analysis.action
        names = [n for n in self._drawn_names(action) if n not in analysis.chosen]
        if analysis.name not in names or len(names) < 2:  # noqa: PLR2004 (one graph: stay)
            return
        name = names[(names.index(analysis.name) + step) % len(names)]
        if analysis.action == "pick":
            analysis.name = name
            self.refresh()  # the graph offered is drawn in the pick colour
            return
        self.graph_line = name
        if analysis.edit is not None:
            self._modify(name)
            return
        if analysis.action in _POINTER_ACTIONS or not analysis.found:
            before, after = self._curve(analysis.name), self._curve(name)
            if before is not None and after is not None and before.kind != after.kind:
                analysis.given = (after.start(self.graph.window),)  # an x is not a θ
                analysis.typed = False
            analysis.name = name
            self._draw_analysis()
            return
        other = analysis.other
        self.solve_graph(analysis.action, name, other=other, given=analysis.given)

    def _with_analysis(self, scene: Scene) -> Scene:
        """The graph with ∫dx's shading, and Trace's or G-Solve's pointer: the cross and its
        coordinates beside it, the graph at the top left, the command at the right, and the
        readout along the bottom (check 2, rows I2-I9)."""
        shapes: list[Shape] = self._shading(scene.width, scene.height)
        analysis = self.analysis
        if analysis is not None and analysis.name not in self._drawn_names("trace"):
            self.analysis = analysis = None  # the graph went away
        if analysis is None:
            return scene.replace(Layer("analysis", tuple(shapes)))
        function, curve = self.graph.named(analysis.name).compiled, self._curve(analysis.name)
        if function is None or curve is None:
            self.analysis = None
            return scene.replace(Layer("analysis", tuple(shapes)))
        width, height = scene.width, scene.height
        size = self.plan.px(11) if self.device else self.cs(13)
        colours = {f.name: self.graph.colour(f.name) for _, f in self.graph.plotted()}
        top = [*analysis.chosen, analysis.name] if analysis.action == "pick" else [analysis.name]
        if analysis.other:
            top.append(analysis.other)
        for line, name in enumerate(top):
            text = self.line_shown(name)
            offered = analysis.action == "pick" and name == analysis.name
            colour = "chosen" if offered else colours[name]
            shapes.append(Label(4, 2 + line * size * 1.3, text, size=size, colour=colour))
        if analysis.action in {"pick", "modify"}:  # no readout: it waits for its graph, or keys
            shapes.extend(self._waiting(analysis, width, height, size))
            return scene.replace(Layer("analysis", tuple(shapes)))
        point, text, label = self._pointer(analysis, curve)
        window = self.graph.window
        lines = text.count("\n") + 1
        band = height - size * (1.3 * lines + 0.4)  # the readout has its own strip
        if point is not None:
            x, y = window.to_screen(point.x, point.y, width, height)
            if analysis.action in gsolve.INTEGRALS and not analysis.found:  # the pointer's line
                low = analysis.lower
                fixed = None if low is None else window.to_screen(low, 0, width, height)[0]
                shapes.extend(_bound_lines(x, fixed, band))
            if analysis.action in sketch.POINTER:
                shapes.extend(self._live_line(function, analysis, width, height))
            if analysis.typed or analysis.action == "y_cal":  # dashed lines to the axes
                ax, ay = window.to_screen(0, 0, width, height)
                dashes = ((x, y), (x, ay), (x, y), (ax, y))
                shapes.append(Segments(dashes, Stroke("ink", 1.0, dashed=True)))
            elif analysis.action == "trace":
                shapes.append(_trace_guides(window, x, y, width, height))
            if 0 <= x <= width and 0 <= y <= height:
                shapes.append(Segments(_cross(x, y), Stroke("pointer", 2.0)))
                words = gsolve.point_label(point)
                shapes.append(_point_words(words, (x, y), size * 0.85, width, band))
        shapes.append(Label(width - 4, band - size * 1.4, label, size, "ink", Align.RIGHT))
        strip = ((0, band), (width, band), (width, height), (0, height))
        shapes.append(Fill(strip, "screen", opacity=1.0))
        shapes.append(
            Label(4, band + size * 0.2, text, size=size, colour="ink", line_height=size * 1.3)
        )
        return scene.replace(Layer("analysis", tuple(shapes)))

    def _pointer(
        self, analysis: Analysis, curve: traced.Curve
    ) -> tuple[gsolve.Found | None, str, str]:
        """The point marked, the readout, and the label at the right."""
        if analysis.action in _POINTER_ACTIONS or not analysis.found:
            at = analysis.given[0]
            point = curve.point(at)
            text = gsolve.readout("trace", point) if point else curve.undefined(at)
            if analysis.action in gsolve.INTEGRALS:
                label = gsolve.LOWER if analysis.lower is None else gsolve.UPPER
            elif analysis.action == "trace":
                label = ""
            else:
                label = sketch.LABELS[analysis.action]
            return point, text, label
        point = analysis.found[analysis.index]
        label = (
            ""
            if analysis.action in gsolve.INTEGRALS
            else gsolve.SHOWN.get(analysis.action, gsolve.LABELS[analysis.action])
        )
        return point, gsolve.readout(analysis.action, point), label

    def _live_line(
        self, function: Callable[[float], float], analysis: Analysis, w: float, h: float
    ) -> list[Shape]:
        """Tangent's or Normal's line at the pointer, as it moves (row I21)."""
        found = sketch.tangent(function, analysis.given[0], normal=analysis.action == "normal")
        if found is None:
            return []
        return list(sketch.layer([found[0]], self.graph.window, w, h).shapes)

    def _shading(self, width: float, height: float) -> list[Shape]:
        """∫dx's areas and the volume's, each in its curve's colour."""
        shapes: list[Shape] = []
        colours = {f.name: self.graph.colour(f.name) for _, f in self.graph.drawn()}
        for part in self.shaded:
            function = self._compiled(part.name)
            second = self._compiled(part.other) if part.other else None
            if function is None or part.name not in colours or (part.other and second is None):
                continue
            if part.mirrored:  # the curve and its reflection in the x-axis (AV7)
                second = _reflected(function)
            bounds = (part.lower, part.upper)
            shapes.append(self._area(function, bounds, colours[part.name], (width, height), second))
        return shapes

    def _area(
        self,
        function: Callable[[float], float],
        bounds: tuple[float, float],
        colour: str,
        size: tuple[float, float],
        other: Callable[[float], float] | None = None,
    ) -> Fill:
        """∫dx's area: from the curve to the x-axis, or to the `other` curve, between the
        bounds, shaded."""
        window = self.graph.window
        lower, upper = bounds
        w, h = size
        steps = 120

        def edge_of(curve: Callable[[float], float]) -> list[tuple[float, float]]:
            points: list[tuple[float, float]] = []
            for i in range(steps + 1):
                x = lower + (upper - lower) * i / steps
                try:
                    y = float(curve(x))
                except ArithmeticError, ValueError, TypeError:
                    continue
                if math.isfinite(y):
                    y = max(window.y_min, min(window.y_max, y))
                    points.append(window.to_screen(x, y, w, h))
            return points

        top = edge_of(function)
        if other is not None:
            return Fill((*top, *reversed(edge_of(other))), colour, opacity=0.3)
        base = max(window.y_min, min(window.y_max, 0.0))
        edge = [window.to_screen(upper, base, w, h), window.to_screen(lower, base, w, h)]
        return Fill(tuple(top + edge), colour, opacity=0.3)

    # ---- drawing the graph, and moving it by touch, mouse and wheel ------------------------------

    def _draw_graph_layers(self, width: float, height: float) -> None:
        """The graph's layers into their kept canvases."""
        analysis = self.analysis
        chosen = analysis.name if analysis is not None and analysis.action == "pick" else None
        size = self.plan.px(12) if self.device else self.cs(13)
        scene = self.graph.scene(
            width,
            height,
            chosen,
            look=self.graph_format,
            label_size=size,
            angle=self.calculator.settings.angle,
        ).replace(self._sketch_layer(width, height))
        scene = self._with_analysis(scene)
        colours = _graph_colours(self.theme)
        canvases: list[ft.Control] = []
        for layer in scene.layers:
            kept = self.graph_layers.get(layer.name)
            if kept is None:
                kept = self.graph_layers[layer.name] = cv.Canvas()
            kept.shapes = layer_shapes(layer, colours)
            kept.width, kept.height = width, height
            canvases.append(kept)
        self.graph_stack.controls = canvases
        self.graph_stack.width, self.graph_stack.height = width, height

    def _draw_analysis(self) -> None:
        """Trace's or G-Solve's layer alone: a cursor key sends only its shapes, not the page
        (Flet compares the whole page after a handler: about 14 ms an event on a Pixel 6)."""
        kept = self.graph_layers.get("analysis")
        if kept is None or self.app_name != GRAPH_APP:
            self.refresh()
            return
        ft.context.disable_auto_update()
        width = kept.width or self._graph_width()
        height = kept.height or self._graph_height()
        layer = self._with_analysis(Scene(width, height)).layer("analysis")
        kept.shapes = layer_shapes(layer, _graph_colours(self.theme)) if layer else []
        _safe_update(kept)

    def _new_graph_viewer(self) -> ft.InteractiveViewer:
        """A viewer with no transform yet, one for each gesture, as on the Nspire's Graphs page:
        numbered (Flet takes a control equal to the old one as unchanged, and the new drawing
        came out moved), every report sent, and next to no glide, so the graph is drawn where
        the fingers left it (Pixel 6, 2026-11-30)."""
        self.graph_viewers += 1
        return ft.InteractiveViewer(
            data=self.graph_viewers,
            content=self.graph_stack,
            min_scale=_LIVE_MIN_SCALE,
            max_scale=_LIVE_MAX_SCALE,
            boundary_margin=ft.Margin.all(float("inf")),
            interaction_update_interval=-1,
            interaction_end_friction_coefficient=_LIVE_FRICTION,
            scale_factor=_WHEEL_STEP,
            on_interaction_start=self._graph_live_start,
            on_interaction_update=self._graph_live_update,
            on_interaction_end=self._graph_live_end,
        )

    def _graph_live_start(self, event: ft.ScaleStartEvent) -> None:
        ft.context.disable_auto_update()  # the browser moves the picture: nothing to send
        if event.pointer_count == 0:
            self.graph_live = None  # a wheel notch: `_graph_wheel` takes it
            return
        x, y = event.local_focal_point.x, event.local_focal_point.y
        self.graph_live = [x, y, x, y, 1.0]

    def _graph_live_update(self, event: ft.ScaleUpdateEvent) -> None:
        ft.context.disable_auto_update()  # as `_graph_live_start`
        if self.graph_live is None:
            return
        self.graph_live[2], self.graph_live[3] = (
            event.local_focal_point.x,
            event.local_focal_point.y,
        )
        if math.isfinite(event.scale) and event.scale > 0:
            self.graph_live[4] = event.scale

    def _graph_live_end(self, _: ft.ScaleEndEvent) -> None:
        """The fingers lifted: the window moves as the picture did, and the graph is drawn."""
        ft.context.disable_auto_update()
        live, self.graph_live = self.graph_live, None
        if live is None:
            return
        x0, y0, x1, y1, scale = live
        scale = max(_LIVE_MIN_SCALE, min(_LIVE_MAX_SCALE, scale))
        if (x0, y0, scale) == (x1, y1, 1.0):
            return  # a tap: `_graph_tap` takes it
        if self.analysis is not None or self.sketch_tool is not None:
            # The device does not pan during Trace, G-Solve or Sketch (the user's guide): the
            # picture the viewer moved goes back.
            self._draw_graph_layers(*self._drawn_size())
            self.graph_gestures.content = self._new_graph_viewer()
            _safe_update(self.graph_canvas)
            return
        self.move_graph(dx=x1 - x0, dy=y1 - y0, factor=1 / scale, at=(x1, y1))

    def _graph_wheel(self, event: ft.ScrollEvent) -> None:
        """A wheel notch zooms about the pointer (the viewer's own reports of it are thinned)."""
        delta = event.scroll_delta.y
        busy = self.analysis is not None or self.sketch_tool is not None
        if not delta or not math.isfinite(delta) or busy:
            ft.context.disable_auto_update()
            return
        at = (event.local_position.x, event.local_position.y)
        self.move_graph(factor=math.exp(delta / _WHEEL_STEP), at=at)

    def _graph_tap(self, event: ft.TapEvent) -> None:
        """A tap on the graph during Plot, Line, Circle or Text places a point, an end or the
        text. During Trace a tap does nothing (check 2, row I10). Otherwise a tap makes the
        graph the active window, with its menus and buttons."""
        ft.context.disable_auto_update()
        if self.active_window != menus.GRAPH_WINDOW and self.analysis is None:
            self.editor_focused = self.table_active = False
            self.graph.draw()  # the graph window made active draws the graphs (check 3, CT19)
            self.refresh()
        if self.sketch_tool is not None and event.local_position is not None:
            width, height = self._drawn_size()
            w = self.graph.window
            x = w.x_min + event.local_position.x * (w.x_max - w.x_min) / width
            y = w.y_max - event.local_position.y * (w.y_max - w.y_min) / height
            self._sketch_tap(x, y)

    def _drawn_size(self) -> tuple[float, float]:
        return (
            self.graph_stack.width or self._graph_width(),
            self.graph_stack.height or self._graph_height(),
        )

    def move_graph(
        self,
        *,
        dx: float = 0.0,
        dy: float = 0.0,
        factor: float = 1.0,
        at: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        """Pan by (dx, dy) pixels and zoom by `factor` about `at`, then draw the graph alone on
        a fresh viewer."""
        ft.context.disable_auto_update()
        width, height = self._drawn_size()
        try:
            window = pan_zoom(self.graph.window, width, height, dx=dx, dy=dy, factor=factor, at=at)
        except ValueError:
            return
        self.graph.window = window
        self._window_changed()  # its answers were the old window's; most sketches stay
        self._draw_graph_layers(width, height)
        self.graph_gestures.content = self._new_graph_viewer()
        self.doc_label.value = self.doc_name + ("*" if self.saved.dirty() else "")
        _safe_update(self.graph_canvas)
        _safe_update(self.doc_label)
        self._autosave()

    # ---- taps a lesson can ask for (`ui.tutorials`) ---------------------------------------------

    def tap_tool(self, name: str) -> None:
        """A tap on a named place (a toolbar button, a status bar word, an application on the
        menu), if a lesson open lets it."""
        status = dict(
            zip(basic_format.status_words(self.calculator.settings), _STATUS_ITEMS, strict=True)
        )
        tools: dict[str, Callable[[], object]] = {
            "View Window": self.open_view_window,
            "Table input": self.open_table_input,
            "Table": self.show_table,
            SUMMARY: self.show_summary,
            CLOSE_STRIP: self.close_graph_strip,
            "Graph": self.show_graph,
            "Graph Editor": self.activate_editor,
            "Draw": self.draw_graphs,
            DYNAMIC: self.open_dynamic,
            **{
                f"{s.name} {arrow}": lambda s=s, way=way: self.move_slider(
                    s.name, s.value + way * dynamic.STEP
                )
                for s in self.sliders
                for arrow, way in (("◀", -1), ("▶", 1))
            },
            CONVERT: self.convert_chosen,
            **{label: lambda name=app: self.show_app(name) for app, label in APP_LABELS.items()},
            **{
                word: lambda item=item: self.toggle(item)
                for word, item in status.items()
                if word  # Assist has no Standard or Decimal
            },
        }
        if (view := self._other_view()) is not None:  # its toolbar, and its own buttons
            tools |= {t.label: t.act for t in view.tools() if t.act is not None}
            tools |= view.lesson_taps()
        tool = tools.get(name)
        if tool is None:
            msg = f"nothing to tap named {name!r}"
            raise LookupError(msg)
        gate = self.gate
        if gate is not None and not gate.tap(name):
            self.refresh()
            return
        tool()
        if gate is not None:
            gate.ran()
            self._lesson_moved()

    # ---- the calculator's dialogs: on the device's screen, or Flet's in Computer view ----------
    # Each dialog has a check: it reads the boxes' values and gives why OK will not go ahead, or
    # what OK then does. In Handheld and Tablet the dialog is a `ScreenForm` on the screen
    # (decision 0047, SDD-15 section 9.6), typed into by the device's keys; in Computer view it
    # is Flet's own. A lesson's dialog (View Window, Table Input) tells the lesson of each change
    # and lets it judge OK; the lesson's hint is then shown in the dialog itself too, where the
    # student is looking (Simon, 2026-12-05: OK seemed to do nothing, its hint being under the
    # dialog).

    def _open_screen(  # noqa: PLR0913 (the dialog, then what each button does)
        self,
        title: str,
        fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        *,
        buttons: tuple[str, ...] = (OK, CANCEL),
        other: Callable[[str, ScreenForm], object] | None = None,
        elsewhere: Callable[[dict[str, str]], object] | None = None,
        lesson: bool = False,
        copies: Sequence[tuple[str, str]] = (),
        cancelled: Callable[[], object] | None = None,
    ) -> ScreenForm:
        """Open a dialog on the screen. OK goes through `check` (and a lesson's gate); Cancel
        and Esc close it; any other button is `other`'s. `elsewhere` opens it as Computer
        view's dialog with what was typed, when the view changes with it open."""

        def press(name: str) -> None:
            if name in (CANCEL, ESCAPE):
                self._close_screen(form)
                if cancelled is not None:
                    cancelled()
                if lesson:
                    self._dialog_closed(ok=False)
            elif name == OK:
                self._screen_ok(form, check, lesson=lesson)
            elif other is not None:
                other(name, form)
            self._draw_screen_form()

        form = ScreenForm(title, fields, press, buttons=buttons, copies=copies)
        if lesson:
            form.on_change = self._fields_changed
        self.screen_form, self._reopen, self.lesson_form = form, elsewhere, lesson
        self._draw_screen_form()
        self.tutorials.draw()  # over the device, the lesson steps aside
        return form

    def _screen_ok(
        self,
        form: ScreenForm,
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        *,
        lesson: bool,
    ) -> None:
        values = dict(form.values)
        done = check(values)
        if not isinstance(done, str) and lesson:
            done = self._lesson_refusal(values) or done
        if isinstance(done, str):
            form.problems = done
            return
        self._close_screen(form)
        done()
        if lesson:
            self._dialog_closed(ok=True)

    def _flet_ok(
        self,
        problem: ft.Text,
        values: dict[str, str],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        *,
        lesson: bool = False,
    ) -> None:
        """OK in Computer view's dialog: as on the screen, with the message under the boxes."""
        done = check(values)
        if not isinstance(done, str) and lesson:
            done = self._lesson_refusal(values) or done
        if isinstance(done, str):
            problem.value = done
            problem.color = self.theme.error
            _safe_update(problem)
            return
        self.page.pop_dialog()
        done()
        if lesson:
            self._dialog_closed(ok=True)

    def _close_screen(self, form: ScreenForm) -> None:
        if self.screen_form is form:
            self.screen_form, self._reopen, self.lesson_form = None, None, False
            self._draw_screen_form()
            self.tutorials.draw()

    def close_screen_form(self) -> None:
        """Close the dialog on the screen, if one is open, as nothing (a lesson ending)."""
        if self.screen_form is not None:
            self._close_screen(self.screen_form)

    def _draw_screen_form(self) -> None:
        """The dialog open on the screen, if any, over the menu bar, toolbar and work area: the
        soft keyboard stays below it, as on the device."""
        form, layer = self.screen_form, self.form_layer
        shown = form is not None and self.device
        layer.visible = shown
        if form is None or not shown:
            layer.content = None
        else:
            px = self.plan.px
            keyboard = self._keyboard_on_screen_h()
            room = (px(skin.SCREEN_W), px(self.plan.screen_h - skin.STATUS_H - keyboard))
            layer.height = room[1]
            look = form_view.Look(
                self.theme, px, room, touch=self.offers.touch, glow=self.tutorials.form_glow()
            )
            layer.content = form_view.draw(
                form, look, lambda arg: self.form_key(Binding("form", arg)), self.form_scroll
            )
        _safe_update(layer)

    def form_key(self, binding: Binding) -> None:
        """A key, or a tap's action, for the dialog on the screen."""
        form = self.screen_form
        if form is None:
            return
        form.key(binding)
        self._draw_screen_form()

    def _form_press(self, key: kb.Key) -> None:
        """A key of the device for the dialog on the screen: a typing key types in the focused
        box, ◀ ▶ move its cursor, ▲ ▼ go to the box above or below, ⌫ and Clear delete, Esc is
        Cancel. EXE goes on to the next box, as on the device (check 2, FU3a), and presses the
        button that has the focus. Keyboard shows or hides the soft keyboard; the other icon
        panel keys wait for the dialog to close."""
        form = self.screen_form
        if form is None:
            return
        action = key.action
        if action == kb.KEYBOARD:
            self.toggle_keyboard()
            self._draw_screen_form()  # the dialog has the room the keyboard leaves
        elif action == kb.CAPS:
            self.capitals = not self.capitals
            self.refresh()
        elif action == kb.EXE:
            self.form_key(Binding("enter" if form.box is None else "tab"))
        elif action in _FORM_KEYS:
            self.form_key(Binding(_FORM_KEYS[action]))
        elif not action and key.text:
            text = key.text
            if key.back:
                text = text[: len(text) - key.back] + MARK + text[len(text) - key.back :]
            self.form_key(Binding("insert", text))

    def _typed_name(self, key: str, event: ft.KeyboardEvent) -> str | None:
        """The name of a computer's key, its letters in the case typed (`A` is not `a` here)."""
        name = key_name(key, shift=event.shift, ctrl=event.ctrl, alt=event.alt, meta=event.meta)
        return in_case(name, caps=bool(self.shell.caps_lock))

    def _form_computer_key(self, event: ft.KeyboardEvent) -> None:
        """A computer's key for the dialog on the screen (SDD-15 section 9.6): Tab and
        shift+Tab go round it, Enter is OK, Esc is Cancel, and a character types."""
        form = self.screen_form
        if form is None or form.keyboard:
            return  # the system keyboard's text field has the keys
        key = event.key
        if key.startswith("Numpad ") and key[7:].isdigit():
            key = key[7:]
        name = self._typed_name(key, event)
        if name is None:
            return
        if name in _FORM_COMPUTER_KEYS:
            self.form_key(Binding(_FORM_COMPUTER_KEYS[name]))
        elif len(name) == 1:
            self.form_key(Binding("insert", name))

    def _screen_elsewhere(self) -> None:
        """The view has changed to Computer: a dialog on the screen becomes Computer view's
        own, with what was typed in it."""
        form, reopen = self.screen_form, self._reopen
        if form is None or self.device:
            return
        self.screen_form, self._reopen, self.lesson_form = None, None, False
        self.form_layer.visible, self.form_layer.content = False, None
        if reopen is not None:
            reopen(dict(form.values))

    def _fields_changed(self, values: dict[str, str]) -> None:
        """A box of a lesson's dialog changed: the lesson sees whether a field it wants is
        done."""
        if self.gate is not None:
            self.gate.filled(values)
            self._lesson_moved()

    def fill_field(self, name: str, text: str) -> None:
        """Put `text` in the open dialog's field `name` (Show me, and Back's replay), or in
        another application's box of that name (Financial's `PV`)."""
        form = self.screen_form
        if form is None:
            if (view := self._other_view()) is not None:
                view.fill(name, text)
            return
        form.set(name, text, focus=True)
        self._draw_screen_form()

    def dialog_ok(self) -> None:
        """The open dialog's OK (Show me, and Back's replay)."""
        form = self.screen_form
        if form is not None:
            form.press(OK)
        elif self.answer_up:
            self.page.pop_dialog()
            self._answer_gone()

    def show_answer(self, title: str, text: str) -> None:
        """An application's answer in a dialog of its own (NumSolve's Result). A lesson's step
        may be to read it and tap OK."""
        self.answer_up = True
        self.shell.notice(title, text, self._answer_gone)

    def _answer_gone(self) -> None:
        if not self.answer_up:
            return
        self.answer_up, gate = False, self.gate
        if gate is not None and gate.session.next_act == Tap("OK"):
            gate.tap("OK")
            gate.ran()
            self._lesson_moved()

    def dialog_button(self, name: str) -> bool:
        """Press the open dialog's button `name` (View Window's Default), if it has one."""
        form = self.screen_form
        if form is None or name not in form.buttons:
            return False
        form.press(name)
        return True

    def _lesson_refusal(self, values: dict[str, str]) -> str:
        """OK in a dialog a lesson fills in: why the lesson keeps it open ("" when it lets it
        close)."""
        gate = self.gate
        if gate is None or gate.confirm(values):
            return ""
        self.refresh()
        return gate.session.hint or "Not yet: the lesson panel says what to do."

    def _dialog_closed(self, *, ok: bool) -> None:
        """The dialog has gone: by OK (the lesson's step moves on) or by Cancel (as Esc)."""
        gate = self.gate
        if gate is None:
            return
        if ok:
            gate.ran()
        else:
            gate.cancelled()
        self._lesson_moved()

    def _cancel_dialog(self) -> None:
        self.page.pop_dialog()
        self._dialog_closed(ok=False)

    async def exe_now(self) -> None:
        """EXE, awaited: Back's replay of a lesson's earlier steps. In Graph & Table the line
        is stored and the next one selected; in Main the entry is calculated."""
        if self.app_name != GRAPH_APP:
            await self.calculate_entry()
            return
        name = self.graph_line
        function = self.graph.named(name)
        function.expression = (self.field.value or "").strip()
        source, error = await self.calculator.define_graph(name, function.expression)
        function.define(source, error)
        self._graph_line(1)

    # ---- the number table (Graph & Table's Table window; `number_table`) ------------------------

    def _on_table(self) -> bool:
        return self.app_name == GRAPH_APP and self.lower == "table" and self.table_active

    def _lower_key(self, action: str) -> bool:
        """The cursor keys, in the table or the Summary Table when it is the active window."""
        if self._on_table():
            return self._table_key(action)
        on_summary = self.app_name == GRAPH_APP and self.lower == "summary"
        return on_summary and self.table_active and self.summary.key(action)

    def toggle_table(self) -> None:
        """The table in the lower half in place of the graph, or the graph again. Showing the
        table gives it the cursor keys."""
        if self.lower != "table":
            self.show_table()
        else:
            self.show_graph()

    def _table_columns(self) -> list[number_table.Column]:
        """The table's columns, kept till Table Input or the graphs drawn change: a cursor
        move does not work every cell out again."""
        drawn = [f for _, f in self.graph.plotted()]
        rows = None if self.table_rows is None else tuple(self.table_rows)
        lines = tuple((f.name, f.kind, f.source, f.source2) for f in drawn)
        key = (self.table_input, rows, lines)
        if self.table_kept is None or self.table_kept[0] != key:
            columns: list[number_table.Column] = []
            for variable, functions in traced.table_groups(drawn) or [("x", [])]:
                parts = [
                    (label, compiled, f.name)
                    for f in functions
                    for label, compiled in ((f.label, f.compiled), (f.label2, f.compiled2))
                    if compiled is not None and (label == f.label or f.kind == PARAMETRIC)
                ]
                columns += number_table.columns(
                    self.table_input,
                    [(label, compiled) for label, compiled, _ in parts],
                    rows,
                    variable=variable,
                    lines=[name for *_, name in parts],
                )
            self.table_kept = (key, columns)
        return self.table_kept[1]

    def table_scale(self) -> float:
        return self.plan.scale if self.device else self.cs(1.0)

    def _draw_table(self, width: float, height: float, layers: tuple[str, ...] = ()) -> None:
        """The table into its kept canvases; `layers` names the ones to redraw (all if none)."""
        table = self._table_columns()
        scale = self.table_scale()
        function = ("", "ink")
        column = self.table_cursor.column
        # a graph's cell: its function over the heads (row I14)
        name = table[column].graph if column < len(table) else ""
        if name:
            function = (self.line_shown(name), self.graph.colour(name))
        scene = number_table.table_scene(
            table, self.table_cursor, width, height, scale, function=function
        )
        colours = _graph_colours(self.theme)
        canvases: list[ft.Control] = []
        for layer in scene.layers:
            kept = self.table_layers.get(layer.name)
            if kept is None:
                kept = self.table_layers[layer.name] = cv.Canvas()
            if not layers or layer.name in layers:
                kept.shapes = layer_shapes(layer, colours)
                kept.width, kept.height = width, height
            canvases.append(kept)
        self.table_stack.controls = canvases
        self.table_stack.width, self.table_stack.height = width, height

    def _redraw_table(self, *, scrolled: bool) -> None:
        """After the cursor moved: its layer alone, or the cells too when the rows scrolled."""
        ft.context.disable_auto_update()
        width = self.table_stack.width or self._graph_width()
        height = self.table_stack.height or self._graph_height()
        layers = ("cells", "cursor") if scrolled else ("cursor",)
        self._draw_table(width, height, layers)
        for name in layers:
            kept = self.table_layers.get(name)
            if kept is not None:
                _safe_update(kept)
        if self.linked:
            self._point_to_row()
            self._draw_analysis()

    def move_table_cursor(self, *, down: int = 0, across: int = 0) -> None:
        table = self._table_columns()
        rows = len(table[0].values) if table else 0
        if not rows:
            return
        top = self.table_cursor.top
        self.table_cursor.move(rows, len(table), down=down, across=across)
        height = self.table_stack.height or self._graph_height()
        self.table_cursor.keep_in_view(number_table.shown_rows(height, self.table_scale()))
        self._redraw_table(scrolled=self.table_cursor.top != top)

    def _table_key(self, action: str) -> bool:
        """The cursor keys move the table's cursor; False for any other key."""
        steps = {kb.UP: (-1, 0), kb.DOWN: (1, 0), kb.LEFT: (0, -1), kb.RIGHT: (0, 1)}
        if action not in steps:
            return False
        down, across = steps[action]
        self.move_table_cursor(down=down, across=across)
        return True

    def _table_tap(self, event: ft.TapEvent) -> None:
        """A tap on a cell selects it, and gives the table the cursor keys."""
        ft.context.disable_auto_update()
        if event.local_position is not None:
            self._select_cell(event.local_position.x, event.local_position.y)

    def _select_cell(self, at_x: float, at_y: float) -> None:
        table = self._table_columns()
        rows = len(table[0].values) if table else 0
        width = self.table_stack.width or self._graph_width()
        row_h = number_table.ROW_H * self.table_scale()
        height = self.table_stack.height or self._graph_height()
        shown = number_table.shown_rows(height, self.table_scale())
        line = int(at_y // row_h) - 1  # the heads are line -1
        row = line + self.table_cursor.top
        column = int(at_x // (width / max(1, len(table))))
        before = self.active_window
        self.table_active, self.editor_focused = True, False
        if before != self.active_window:
            self.refresh()  # the table's menus and buttons
        if 0 <= line < shown and 0 <= row < rows and 0 <= column < len(table):
            self.table_cursor.row, self.table_cursor.column = row, column
            self._redraw_table(scrolled=False)

    def _table_wheel(self, event: ft.ScrollEvent) -> None:
        """The wheel scrolls the rows, a row a notch, and leaves the selection (check 2, row
        I20: there three notches made a row) [TBC: a row a notch is our choice]."""
        delta = event.scroll_delta.y
        table = self._table_columns()
        if not delta or not math.isfinite(delta) or not table:
            ft.context.disable_auto_update()
            return
        height = self.table_stack.height or self._graph_height()
        shown = number_table.shown_rows(height, self.table_scale())
        top = self.table_cursor.top
        self.table_cursor.scroll(1 if delta > 0 else -1, shown, len(table[0].values))
        if self.table_cursor.top != top:
            self._redraw_table(scrolled=True)
        else:
            ft.context.disable_auto_update()

    def _table_dragged(self, event: ft.DragUpdateEvent) -> None:
        """A drag does not scroll the table: the cell where it ends is selected (row I20)."""
        ft.context.disable_auto_update()
        if event.local_position is not None:
            self.table_drag_at = (event.local_position.x, event.local_position.y)

    def _table_drag_end(self, _: ft.DragEndEvent) -> None:
        ft.context.disable_auto_update()
        at, self.table_drag_at = self.table_drag_at, None
        if at is not None:
            self._select_cell(*at)

    def open_table_input(self, values: dict[str, str] | None = None) -> ft.AlertDialog | ScreenForm:
        """Table Input: the start, end and step of x."""
        names = ("Start", "End", "Step")
        now = self.table_input
        typed = {
            name: window_text(value)
            for name, value in zip(names, (now.start, now.end, now.step), strict=True)
        }
        typed.update(values or {})

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                table_input = TableInput(*(_field_value(name, values[name]) for name in names))
            except ValueError as error:
                return _sentence(str(error))
            return lambda: self._use_table_input(table_input)

        if self.device:
            fields = tuple(Field(name, name, typed[name]) for name in names)
            return self._open_screen(
                number_table.TITLE, fields, check, elsewhere=self.open_table_input, lesson=True
            )
        fields = {
            name: ft.TextField(label=name, value=typed[name], dense=True, width=110)
            for name in names
        }
        problem = ft.Text("", size=12)

        def done(_: object) -> None:
            values = {name: field.value or "" for name, field in fields.items()}
            self._flet_ok(problem, values, check, lesson=True)

        fields["Step"].on_submit = done
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(number_table.TITLE),
            content=ft.Column([ft.Row(list(fields.values())), problem], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self._cancel_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def _use_table_input(self, table_input: TableInput) -> None:
        """Table Input's OK: the new range, for the table. It does not show the table: the
        Table button does (tutorials check CT20); a table showing is made again."""
        self.table_input, self.table_cursor = table_input, TableCursor()
        self.table_rows = None  # a new range: the rows changed by hand go
        if self.app_name != GRAPH_APP:
            self.show_app(GRAPH_APP)
        else:
            self.refresh()

    def open_view_window(self, values: dict[str, str] | None = None) -> ft.AlertDialog | ScreenForm:
        """View Window, as the device's (check 2, row I0): x min, max, scale and dot; the same
        for y; tθ min, max and step, with OK, Cancel and Default. A dot is the window's width
        over the graph's 308 dots (184 up): a dot changed with the max left as it was sets the
        max [TBC: the device's rule]. Default puts the factory values back; OK draws the graph
        in the new window, which Zoom ▸ Original then returns to."""
        w, scales, theta = self.graph.window, self.graph.scales, self.graph.theta
        shown = _view_texts(w, scales, theta)
        typed = {**shown, **(values or {})}

        def check(values: dict[str, str]) -> str | Callable[[], object]:
            try:
                window, new_scales, new_theta = _view_window(values, shown)
            except ValueError as error:
                return _sentence(str(error))
            return lambda: self._use_view_window(window, new_scales, new_theta)

        def initial() -> dict[str, str]:
            usual = theta_in(DEFAULT_THETA, self.calculator.settings.angle)
            shown.update(_view_texts(DEFAULT_WINDOW, DEFAULT_SCALES, usual))
            return dict(shown)

        if self.device:

            def other(name: str, form: ScreenForm) -> None:
                if name == DEFAULT:
                    for field, value in initial().items():
                        form.set(field, value)
                    form.problems = ""

            fields = tuple(
                Field(name, label, typed[name])
                for name, label in zip(VIEW_FIELDS, _VIEW_LABELS, strict=True)
            )
            return self._open_screen(
                "View Window",
                fields,
                check,
                buttons=(OK, CANCEL, DEFAULT),
                other=other,
                elsewhere=self.open_view_window,
                lesson=True,
            )
        boxes = {
            name: ft.TextField(label=label, value=typed[name], dense=True, width=110)
            for name, label in zip(VIEW_FIELDS, _VIEW_LABELS, strict=True)
        }
        rows = [[boxes[name] for name in row] for row in _VIEW_ROWS]
        problem = ft.Text("", size=12)

        def done(_: object) -> None:
            values = {name: box.value or "" for name, box in boxes.items()}
            self._flet_ok(problem, values, check, lesson=True)

        def reset(_: object) -> None:
            for name, value in initial().items():
                boxes[name].value = value
            _safe_update(dialog)

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("View Window"),
            content=ft.Column([*(self._field_row(row) for row in rows), problem], tight=True),
            actions=[
                ft.TextButton(DEFAULT, on_click=reset),
                ft.TextButton("Cancel", on_click=lambda _: self._cancel_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def _use_view_window(self, window: Window, scales: Scales, theta: tuple[float, ...]) -> None:
        """View Window's OK: the axes drawn in the new window, which Original returns to. A
        line stored since the last draw is not drawn (tutorials check CT17)."""
        t_min, t_max, t_step = theta
        self.graph.theta = (t_min, t_max, t_step)
        self.original_window, self.original_scales = window, scales
        self.set_window(window, scales)

    @staticmethod
    def _field_row(row: Sequence[ft.TextField]) -> ft.Row:
        controls: list[ft.Control] = list(row)
        return ft.Row(controls, wrap=True)

    def _draw_hard_keys(self) -> None:
        """The hard keys, drawn again only when one of them would look different."""
        # `view` is ahead of `device` and `plan` while a trace has the window (`_arrange`)
        look = (self.theme, self.plan, self.device, self.view, self.shift, self.glow)
        keyboard = (bool(self.keyboard_panel.visible), self.keyboard_state(), self._keyboard_tip())
        self.kept_keys.get("hard", (look, keyboard), self._draw_hard_keys_now)

    def _draw_hard_keys_now(self) -> None:
        if self.device:
            self._draw_device_keys()
            return
        touch = self.view != sizes.COMPUTER
        height = sizes.target(touch=touch)
        for row in (self.icon_row, self.hard_row):  # as the skin left them: back to a panel's
            row.spacing, row.wrap, row.height = 4, True, None
            row.alignment = ft.MainAxisAlignment.START
        self.keypad.spacing = 4
        self.icon_row.controls = [self._hard_key(key, 56, height) for key in kb.ICON_PANEL]
        widths = {kb.KEYBOARD: 76, kb.SHIFT: 56, kb.CLEAR: 56}
        self.hard_row.controls = [
            self._hard_key(key, widths.get(key.action, 44), height) for key in kb.HARD_KEYS
        ]
        self.keypad.controls = [
            ft.Row([self._hard_key(key, 56, height) for key in row], spacing=4, tight=True)
            for row in kb.KEYPAD.rows
        ]

    def _hard_key(self, key: kb.Key, width: int, height: int) -> ft.Control:
        theme = self.theme
        on = key.action == kb.SHIFT and self.shift
        label = ft.Text(
            key.label,
            size=14,
            italic=key.italic,
            color=theme.key_text if key.enabled else theme.menu_disabled,
            no_wrap=True,
        )
        tip = key.tip or None
        after = kb.shifted(key)
        if after is not None:
            tip = f"{tip or key.label}; after Shift: {after.label}"
        lit = key.action == kb.KEYBOARD and bool(self.keyboard_panel.visible)
        if lit:
            label.color = theme.ctrl_on_text
        box = self._key_box(
            label,
            (lambda _, key=key: self.press(key)) if key.enabled else None,
            size=(width, height),
            bgcolor=theme.modifier_on if on else theme.ctrl_on if lit else theme.key,
            tip=tip,
        )
        if key.italic or key.action == kb.EXE:  # x, y, z and EXE stand out, as on the device
            box.border = ft.Border.all(2, theme.key_outline)
        if key.label == self.glow:
            box.border = ft.Border.all(3, theme.panel_accent)
        return box

    def _draw_device_keys(self) -> None:
        """The skin's keys (Handheld, Tablet; user's guide p. 10): the icon panel under the
        screen, the keys above the keypad, and the keypad, in the device's places."""
        theme, px = self.theme, self.plan.px
        self.icon_row.controls = [self._icon(key) for key in kb.ICON_PANEL]
        self.icon_row.spacing = 0
        self.icon_row.wrap = False
        self.icon_row.height = px(skin.ICON_H)
        self.icon_row.alignment = ft.MainAxisAlignment.SPACE_AROUND
        hard = {key.action: key for key in kb.HARD_KEYS}

        def side(*actions: str) -> ft.Control:
            return ft.Column(
                [
                    self._device_key(hard[action], (skin.HARD_KEY_W, skin.HARD_KEY_H), "digit")
                    for action in actions
                ],
                spacing=0,
                tight=True,
            )

        def arrow(action: str, size: tuple[float, float]) -> ft.Control:
            key = hard[action]
            return ft.Container(
                ft.Text(
                    key.label, size=px(11), color=readable(theme.key_text, theme.key_edge, FIRM)
                ),
                width=px(size[0]),
                height=px(size[1]),
                alignment=ft.Alignment.CENTER,
                tooltip=key.tip,
                on_click=lambda _: self.press(key),
                ink=False,
            )

        third = skin.PAD_H / 3
        pad = ft.Container(
            ft.Column(
                [
                    arrow(kb.UP, (skin.PAD_W, third)),
                    ft.Row(
                        [
                            arrow(kb.LEFT, (skin.PAD_W / 3, third)),
                            ft.Container(
                                width=px(skin.PAD_W / 3),
                                height=px(8),
                                border_radius=px(4),
                                bgcolor=theme.key,
                            ),
                            arrow(kb.RIGHT, (skin.PAD_W / 3, third)),
                        ],
                        spacing=0,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    arrow(kb.DOWN, (skin.PAD_W, third)),
                ],
                spacing=0,
                tight=True,
            ),
            width=px(skin.PAD_W),
            height=px(skin.PAD_H),
            border_radius=px(skin.PAD_H / 2),
            border=ft.Border.all(px(2), theme.chip_edge),
            bgcolor=theme.key_edge,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        self.hard_row.controls = [
            side(kb.KEYBOARD, kb.SHIFT),
            pad,
            side(kb.BACKSPACE, kb.CLEAR),
        ]
        self.hard_row.wrap = False
        self.hard_row.spacing = 0
        self.hard_row.alignment = ft.MainAxisAlignment.SPACE_BETWEEN
        self.hard_row.vertical_alignment = ft.CrossAxisAlignment.CENTER
        self.hard_row.height = px(skin.HARD_H)
        rows: list[ft.Control] = []
        for at, row in enumerate(kb.KEYPAD.rows):
            widths = skin.keypad_widths(at, len(row))
            last = len(row) - 1
            keys = [
                self._device_key(
                    key,
                    (width, skin.KEYPAD_ROW_H),
                    "digit" if at == 0 or index in {0, last} else "nav",
                    gap=(skin.keypad_gap(at, len(row)), skin.KEYPAD_GAP),
                )
                for index, (key, width) in enumerate(zip(row, widths, strict=True))
            ]
            rows.append(ft.Row(keys, spacing=0, tight=True))
        self.keypad.controls = rows
        self.keypad.spacing = 0
        self.keypad.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    def _device_key(
        self,
        key: kb.Key,
        size: tuple[float, float],
        style: str,
        *,
        gap: tuple[float, float] = (0, 8),
    ) -> ft.Control:
        """A hard key in device units. It takes taps over half the gap round it too, so a
        finger finds it as easily as the stylus does."""
        theme, px = self.theme, self.plan.px
        fill, text = theme.key_colours(style)
        if key.action == kb.EXE:
            fill, text = theme.accent, theme.accent_text
        elif key.action == kb.SHIFT:
            text = readable(theme.modifier_on if self.shift else theme.panel_accent, fill)
        elif key.action == kb.KEYBOARD and self.keyboard_panel.visible:
            fill, text = theme.ctrl_on, theme.ctrl_on_text  # open: lit, as a toggle
        label = {kb.BACKSPACE: "←"}.get(key.action, key.label)
        tip = key.tip or None
        after = kb.shifted(key)
        if after is not None:
            tip = f"{tip or key.label}; after Shift: {after.label}"
        if key.action == kb.KEYBOARD:
            tip = self._keyboard_tip()
        words = ft.Text(
            label,
            size=px(13),
            italic=key.italic,
            color=text if key.enabled else theme.menu_disabled,
            weight=ft.FontWeight.W_600,
            no_wrap=True,
        )
        shown: ft.Control = words
        sign = {ABOVE_KEYS: "▲", BESIDE_KEYS: "◀"}.get(self.keyboard_state(), "")
        if key.action == kb.KEYBOARD and sign:  # where it is: above the keys, or at their left
            mark = ft.Text(sign, size=px(8), color=text)
            shown = ft.Row([words, mark], spacing=px(2), tight=True)
        face = ft.Container(
            shown,
            width=px(size[0]),
            height=px(size[1]),
            alignment=ft.Alignment.CENTER,
            bgcolor=fill,
            border_radius=px(5),
            border=ft.Border.all(px(2.5), theme.panel_accent) if key.label == self.glow else None,
        )
        return ft.Container(
            face,
            padding=ft.Padding.symmetric(horizontal=px(gap[0] / 2), vertical=px(gap[1] / 2)),
            on_click=(lambda _: self.press(key)) if key.enabled else None,
            tooltip=tip,
            ink=False,
        )

    def _icon(self, key: kb.Key) -> ft.Control:
        """An icon panel key: its name above its picture. The pictures are generic Material
        icons, never the device's own."""
        theme, px = self.theme, self.plan.px
        icons = {
            kb.SETTINGS: ft.Icons.SETTINGS,
            kb.MENU: ft.Icons.GRID_VIEW,
            kb.MAIN: ft.Icons.CALCULATE,
            kb.RESIZE: ft.Icons.OPEN_IN_FULL,
            kb.SWAP: ft.Icons.SWAP_VERT,
            kb.ROTATE: ft.Icons.SCREEN_ROTATION,
            kb.ESC: ft.Icons.UNDO,
        }
        names = {kb.SETTINGS: "Settings"}
        # the glass it is on follows the keys' edge, white in High contrast
        firm = readable(theme.panel_text, theme.key_edge, FIRM)
        colour = firm if key.enabled else theme.menu_disabled
        picture = ft.Icon(icons[key.action], size=px(18), color=colour)
        return ft.Container(
            ft.Column(
                [ft.Text(names.get(key.action, key.label), size=px(9), color=colour), picture],
                spacing=0,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=px(skin.SCREEN_W / len(kb.ICON_PANEL)),
            height=px(skin.ICON_H),
            alignment=ft.Alignment.CENTER,
            tooltip=key.tip or None,
            on_click=(lambda _: self.press(key)) if key.enabled else None,
            ink=False,
        )

    def set_view(self, view: str, *, chosen: bool) -> None:
        """Show `view`; one the person chose stays until the app closes (SDD-15 section 8.4)."""
        if self.tutorials.on and view != sizes.HANDHELD:
            return  # greyed while Tutorials is on
        self.view = view
        self.view_chosen = self.view_chosen or chosen
        self._relayout()
        self._screen_elsewhere()  # a dialog on the screen moves to Computer view's own

    def relayout(self) -> None:
        self._relayout()

    def _relayout(self) -> None:
        """Lay out the view again. The screen moves to a new parent, so the whole page is
        sent: updating the root alone leaves the browser showing the old layout."""
        self._arrange()
        self.entry_offset = 0.0  # a row put back on the page starts unscrolled
        self.refresh_cassim_menu()
        self.refresh()
        _safe_update(self.page)
        if self.two_d and self.app_name != GRAPH_APP:
            self._draw_main_entry()  # and is scrolled to its cursor again

    def _resized(self) -> None:
        width, height = self.page.width, self.page.height
        landscape = sizes.is_landscape(width, height)
        turned, self.landscape = landscape != self.landscape, landscape
        if self.tutorials.on:
            pass  # Tutorials keeps the Handheld view
        elif sizes.repick_view(width, height, self.view, chosen=self.view_chosen, turned=turned):
            view = sizes.starting_view(width, height, fallback=sizes.TABLET)
            if view != self.view:
                self.set_view(view, chosen=False)
                return
        if not self._refit():
            self._relayout()  # Handheld's width follows the window's

    def _menu_controls(
        self, items: tuple[menus.Item, ...], pick: Callable[[menus.Item], None]
    ) -> list[ft.Control]:
        """A device menu's items: submenus open, commands the dialect lacks are greyed."""
        controls: list[ft.Control] = []
        for item in items:
            if item.items:
                controls.append(
                    ft.SubmenuButton(
                        content=item.label, controls=self._menu_controls(item.items, pick)
                    )
                )
                continue
            ready = menus.enabled(item)
            controls.append(
                ft.MenuItemButton(
                    content=item.label,
                    disabled=not ready,
                    tooltip=None if ready else "Not in Cauchy yet",
                    on_click=lambda _, item=item: pick(item),
                )
            )
        return controls

    def menu_choices(
        self, choices: tuple[menus.Choice, ...], pick: Callable[[str], None]
    ) -> list[ft.Control]:
        """A device menu's items (another application's: Statistics), each chosen past a
        lesson's gate (`other_choice`)."""
        controls = self._choices(choices, lambda action: self.other_choice(action, pick))
        style_menu_panels(controls, self.theme, level=2)  # the menu's own panel is level 1
        return controls

    def other_choice(self, action: str, pick: Callable[[str], None]) -> None:
        """An item of another application's menus (`action`), if a lesson open lets it: the
        lesson knows it by its path of labels (`Calc`, `Regression`, `Linear Reg`)."""
        gate, view = self.gate, self._other_view()
        if gate is None or view is None:
            pick(action)
            return
        path = menus.path_of(view.menu_model(), action)
        if not gate.chose(path, types=action.startswith("insert:")):
            self.refresh()
            return
        pick(action)
        gate.ran()
        self._lesson_moved()

    def choose_other(self, path: tuple[str, ...]) -> None:
        """Choose another application's menu item by its path (Show me, and Back's replay)."""
        view = self._other_view()
        if view is None:
            msg = f"no application with a menu {path!r} is showing"
            raise LookupError(msg)
        self.other_choice(menus.action_at(view.menu_model(), path), view.menu)

    def lesson_moved(self) -> None:
        """Another application's typing changed what a lesson looks at."""
        self._lesson_moved()

    def _gated_tool(
        self, label: str, act: Callable[[], object] | None
    ) -> Callable[[], object] | None:
        """Another application's toolbar button: past a lesson's gate when one is open."""
        if act is None or self.gate is None:
            return act
        return lambda: self.tap_tool(label)

    def menu_shown(self, change: int) -> None:
        self._menu_shown(change)

    def open_screen(  # noqa: PLR0913 (the dialog, then its buttons and what they do)
        self,
        title: str,
        fields: tuple[Field, ...],
        check: Callable[[dict[str, str]], str | Callable[[], object]],
        *,
        elsewhere: Callable[[dict[str, str]], object] | None = None,
        hint: str = "",
        buttons: tuple[str, ...] = (OK, CANCEL),
        other: Callable[[str, ScreenForm], object] | None = None,
        cancelled: Callable[[], object] | None = None,
    ) -> ScreenForm:
        """A dialog on the device's screen, for another application (Statistics); `hint` is
        a line above its boxes; a button not OK or Cancel is `other`'s (a wizard's)."""
        form = self._open_screen(
            title,
            fields,
            check,
            elsewhere=elsewhere,
            buttons=buttons,
            other=other,
            lesson=self.gate is not None,
            cancelled=cancelled,
        )
        if hint:
            form.hint = hint
            self._draw_screen_form()
        return form

    def graph_size(self) -> tuple[float, float]:
        """The lower window's width and height, for another application's graph (Statistics)."""
        return self._graph_width(), self._graph_height()

    def graph_colours(self) -> dict[str, str]:
        return _graph_colours(self.theme)

    def copy_formula(self, name: str, expression: str) -> None:
        """Calc's Copy Formula: a regression's equation into Graph & Table's line `name`,
        ticked (user's guide p. 138)."""
        if self.graph.sheet_of(name) != self.graph.sheet:
            self.show_sheet(self.graph.sheet_of(name))
        function = self.graph.named(name)
        function.kind, function.checked = Y_TYPE, True
        self.graph_rows[name][1].value = expression
        if name == self.graph_line:  # on the device the selected line shows its 2D editor
            self._load_graph_2d(expression)
        self.define_graph(name, expression)

    @staticmethod
    def _choice_label(choice: menus.Choice) -> str | ft.Control:
        """In the label, since Flet does not draw a menu button's `trailing`."""
        if not choice.extra:
            return choice.label
        mark = tag(10, ft.Colors.ON_SURFACE_VARIANT)
        return ft.Row([ft.Text(choice.label), mark], spacing=12, tight=True)

    @staticmethod
    def _choice_tip(choice: menus.Choice) -> str | None:
        if not choice.action:
            return "Not in Cauchy yet"
        return said("ClassPad") if choice.extra else None

    def _choices(
        self, choices: tuple[menus.Choice, ...], pick: Callable[[str], None]
    ) -> list[ft.Control]:
        """The Edit or Settings menu: the device's items in its order, unbuilt ones greyed."""
        controls: list[ft.Control] = []
        for choice in choices:
            if choice.rule:
                controls.append(ft.Divider(height=1, thickness=1))
            if choice.items:
                controls.append(
                    ft.SubmenuButton(
                        content=self._choice_label(choice),
                        controls=self._choices(choice.items, pick),
                    )
                )
                continue
            controls.append(
                ft.MenuItemButton(
                    content=self._choice_label(choice),
                    style=_MARKED,  # SetGraph's ☑ and ☐
                    disabled=not choice.action,
                    tooltip=self._choice_tip(choice),
                    on_click=lambda _, action=choice.action: pick(action),
                )
            )
        return controls

    def _status_item(self, item: str) -> ft.Control:
        word = ft.Text("", size=13, weight=ft.FontWeight.W_600)
        self.status_words[item] = word
        box = self.status_boxes[item] = ft.Container(
            word,
            padding=ft.Padding.symmetric(horizontal=8, vertical=3),
            border_radius=4,
            tooltip=_STATUS_TIPS[item],
            on_click=lambda _, item=item: self.tap_status(item),
            ink=False,
        )
        return box

    # ---- the shell --------------------------------------------------------------------------

    async def start(self, settings: Settings | None = None, **_options: object) -> None:
        """Open the app. `settings` (the command line's `--course` and `--set`) replace the
        Basic Format of the document recovered."""
        # The route only (`#/classpad/debug`): a preview's host is named after its branch
        route = (getattr(self.page, "url", "") or "").partition("#")[2]
        self.debug = "debug" in route
        self.page.title = f"{about.product_name()} Cauchy"
        self.page.padding = 0
        # the bundled symbols font, for the ✓, ☑ and ☐ marks (`MARK_FONTS`): opened straight
        # from its own address, no Home registered it, and Flutter's fallback wanted an emoji
        # font the site does not ship
        self.page.fonts = {**(self.page.fonts or {}), MARK_FONTS[0]: SYMBOLS_FILE}
        self.page.on_keyboard_event = self.on_key
        self.page.on_resize = steady_resize(self.page, self._resized, self.shell)
        error = await self.shell.load_appearance()
        self.page.controls.clear()
        self.page.add(self.root)
        self.apply_theme()
        if error:
            self.shell.notice("Appearance", error)
        self.shell.has_unsaved = self.saved.dirty  # a reload for an update asks first
        self.shell.export_work = self.export_file
        self.shell.close_topmost = self.close_topmost  # Back (SDD-15 section 8.5)
        self.shell.changed = self._browser_changed  # the page reports touch, Install, updates
        chosen = None if settings is None else basic_format.from_core(settings)
        await self._restore(chosen)
        await self.tutorials.load()
        named = sizes.route_view(route)  # `#/classpad/debug/computer`: the tests' known view
        if named is not None and not (named == sizes.COMPUTER and sizes.page_is_phone(self.page)):
            self.picked = True  # as if picked from the menu: a foldable's split gives way
            self.set_view(named, chosen=True)
        self.refresh()
        self.offer_shared(chosen)
        print("CASSIM: READY", flush=True)  # the end-to-end tests wait for it

    def unmount(self) -> None:
        self.shell.changed = lambda: None
        self.page.on_keyboard_event = None
        self.page.controls.clear()

    def on_key(self, event: ft.KeyboardEvent) -> None:
        """A computer's keys during Trace or G-Solve: the arrows and Esc, as the device's.
        A dialog's keys are its own (an arrow in View Window's field moves the caret only)."""
        if self._dialog_open():
            return
        if self.screen_form is not None:  # a dialog on the screen takes the keys, past a lesson
            self._form_computer_key(event)
        elif self.program.running:
            name = self._typed_name(event.key.removeprefix("Numpad "), event)
            self.program.key(name or "")
        else:
            self._page_key(event)

    def _page_key(self, event: ft.KeyboardEvent) -> None:
        if (view := self._other_view()) is not None:  # its typing goes into its text fields
            view.computer_key(event.key)
            return
        action = _ANALYSIS_KEYS.get(event.key)
        if action == kb.ESC and self.box_zoom:
            self.end_box_zoom()
            return
        if action == kb.ESC and self.sketch_tool is not None:
            self.end_sketch_tool()
            self._draw_sketch()
            return
        analysing = self.analysis is not None and self.analysis.active
        on_graph = analysing and self.app_name == GRAPH_APP
        typed = event.key[7:] if event.key.startswith("Numpad ") else event.key
        if not self.editor_focused and self.app_name == GRAPH_APP and self._value_key(typed):
            return  # a number where the graph or table waits for one: Enter Value
        # Trace, G-Solve or a pointer has the keys until a tap on the editor takes them (which
        # stops it having them): a text field the focus came back to does not
        if action and on_graph:
            self._analysis_key(action)
        elif (
            action
            and self.app_name == GRAPH_APP
            and self.lower != "graph"
            and not self.editor_focused
        ):
            self._lower_key(action)
        elif action and not self.editor_focused and self._graph_has_arrows(action):
            pass  # the arrows pan the graph (check 3, O19)
        elif self.two_d and not self.menus_open and self._typing_line():
            self._entry_key(event)  # an open menu's arrows and Enter are its own

    def _typing_line(self) -> bool:
        """Whether a computer's keys type into a 2D line: Main's, or the Graph Editor's when
        it is the active window."""
        if self.app_name == GRAPH_APP:
            return self.active_window == menus.EDITOR_WINDOW
        return self.app_name == MAIN_APP

    def _menu_shown(self, change: int) -> None:
        self.menus_open = max(0, self.menus_open + change)

    def _entry_key(self, event: ft.KeyboardEvent) -> None:
        """A computer's key typed into the 2D entry line (it is a drawing, not a text field)."""
        key = event.key
        if key.startswith("Numpad ") and key[7:].isdigit():
            key = key[7:]  # the numeric keypad's digits have no name of their own
        name = self._typed_name(key, event)
        if name == "ctrl+z" and event.shift:
            name = "ctrl+y"  # `key_name` drops Shift from a command letter: this one is redo
        entry = self.line2d
        if name is None:
            return
        self.tutorials.frame.key()
        if name == "Enter":
            self._enter()
            return
        gate = self.gate
        if gate is not None and not gate.allow_computer(name):
            self.refresh()
            return
        self._entry_named(name, entry)
        if gate is not None:
            gate.ran()
            self._lesson_moved()

    def _entry_named(self, name: str, entry: Entry2D) -> None:
        edits = {"ctrl+c": "copy", "ctrl+x": "cut", "ctrl+v": "paste"}
        if name == "Escape":
            self._escape()
        elif self._chosen() is not None:  # a history entry or result is selected
            arrows = {"ArrowLeft": -1, "ArrowRight": 1, "ArrowUp": -1, "ArrowDown": 1}
            if name in ("ArrowLeft", "ArrowRight"):
                self._move_caret(arrows[name])
            elif name in arrows:
                self._move_entry(arrows[name])
            else:
                names = {"Backspace": kb.BACKSPACE, "Delete": kb.BACKSPACE, "ctrl+c": kb.COPY}
                if name in names:
                    self._chosen_key(kb.Key(name, action=names[name]))
                elif len(name) == 1 and not self._chosen_key(kb.Key(name)) and entry.key(name):
                    self._draw_entry()  # a typed key replaced the selected entry (P16)
        elif name in edits:
            self.edit_action(edits[name])
        elif name in ("ArrowUp", "ArrowDown") and not entry.editor.path:
            # not in a template: the history, or the Graph Editor's line above or below
            self._move_entry(-1 if name == "ArrowUp" else 1)
        elif entry.key(name):
            self._draw_entry()

    def _dialog_open(self) -> bool:
        """A dialog has the keyboard (Flet's open-dialog stack, read defensively)."""
        stack = getattr(self.page, "_dialogs", None)
        return any(getattr(d, "open", False) for d in getattr(stack, "controls", []) or [])

    def _browser_changed(self) -> None:
        """The page reported what the browser offers, after the first layout: whether a finger
        is the pointer (a tablet's device is compact, and the fields take only the device's
        keys), and Install or an update in the CASSim menu. The layout changes only for a
        finger; the menu is redrawn for the rest."""
        offers = self.offers
        if (
            offers.touch != self.laid_out_for_touch
            or offers.segments != self.laid_out_segments
            or self._insets() != self.laid_out_insets  # Avoid cutout on: the safe area changed
        ):
            self._relayout()  # a fold can change the segments with no resize
            return
        self.refresh_cassim_menu()
        _safe_update(self.page)
        self._send_menus()

    @property
    def offers(self) -> BrowserOffers:
        return getattr(self.shell, "offers", None) or BrowserOffers()

    def refresh_cassim_menu(self) -> None:
        """The CASSim menu shared by every app (SDD-15 section 4): the three views, and the
        keypad as a panel in Computer view (the other views always show it)."""
        computer = self.view == sizes.COMPUTER
        keypad = Panel(
            "keypad",
            "Keypad",
            shown=self.keypad_shown or not computer,
            enabled=computer,
            hint="" if computer else "Always shown in this view",
        )
        facts = AppMenu(
            home=getattr(self.shell, "home", None) is not None,
            views=STANDARD_VIEWS,
            view=self.view,
            panels=(keypad, Panel("tutorials", "Tutorials", shown=self.tutorials.on)),
            phone=sizes.page_is_phone(self.page),
            avoid_cutout=cutout.avoiding(self.shell),
            settings=hasattr(self.shell, "spare_field") or hasattr(self.shell, "turn_field"),
            only_view=sizes.HANDHELD if self.tutorials.on else "",
        )
        fill_cassim_menu(self.cassim_menu, self.offers, facts, self.cassim_action, self.theme)
        self.menus_changed = True

    def cassim_action(self, action: str) -> None:
        own: dict[str, Callable[[], object]] = {
            "home": self._home,
            "appearance": self.open_appearance,
            "settings": self.open_settings,
            "panel:keypad": self.toggle_keypad,
            "panel:tutorials": self.tutorials.toggle,
            "cutout": self.toggle_cutout,
        }
        if action.startswith("view:"):
            self.picked = True  # a foldable's split gives way to it (`cassim.app.fold`)
            self.set_view(action.removeprefix("view:"), chosen=True)
        elif action in own:
            own[action]()
        else:
            self.shell.menu_action(action, HELP_PAGE)

    def open_settings(self) -> ft.AlertDialog:
        """CASSim ▸ Settings…: CASSim's own settings: Pseudocode and Python in programs, the
        spare engine (decision 0053) and "Turn with the phone" (decision 0054), in that order; the
        ClassPad's own setup is in its Settings menu (the keyboard's set-up key)."""
        fields: list[SettingField] = [CodeField(self.calculator.settings, self.use_settings)]
        if hasattr(self.shell, "spare_field"):
            fields.append(self.shell.spare_field())
        if hasattr(self.shell, "turn_field"):
            fields.append(self.shell.turn_field())
        return cassim_settings_dialog(self.page, *fields)

    def _home(self) -> None:
        home = self.shell.home
        if home is not None:
            home()

    def open_appearance(self) -> AppearanceDialog:
        def save(appearance: Appearance) -> None:
            self.shell.save_appearance(appearance)
            self.apply_theme()

        return calculator_appearance_dialog(
            self.page,
            self.shell.appearance,
            save,
            on_preview=self.apply_theme,
        )

    def apply_theme(self, appearance: Appearance | None = None) -> None:
        """Draw in the shared theme, or in `appearance` while the dialog previews it."""
        self.appearance = appearance or getattr(self.shell, "appearance", None) or self.appearance
        theme = self.theme
        self.page.bgcolor = theme.background
        self.page.theme_mode = self.appearance.mode
        self.screen.bgcolor = theme.screen
        self.editing_label.color = theme.panel_accent
        self._arrange()  # the device's body and screen edge are in the theme's colours
        self.refresh_cassim_menu()
        self.refresh()
        _safe_update(self.page)

    # ---- drawing ------------------------------------------------------------------------------

    def refresh(self) -> None:
        """The history and the status bar, from the model."""
        theme = self.theme
        for item, word in zip(
            _STATUS_ITEMS, basic_format.status_words(self.calculator.settings), strict=True
        ):
            self.status_words[item].value = word
            self.status_boxes[item].visible = bool(word)
            self.status_words[item].color = theme.screen_text if self.device else theme.panel_text
            self.status_words[item].size = self.plan.px(11) if self.device else self.cs(13)
            self.status_boxes[item].padding = (
                ft.Padding.symmetric(horizontal=self.plan.px(4))
                if self.device
                else ft.Padding.symmetric(horizontal=8, vertical=3)
            )
        rows = [self._kept_row(index, pair) for index, pair in enumerate(self.area.pairs)]
        self.kept_pairs.keep_only(set(range(len(rows))))
        self.tutorials.draw()
        self.glow = self.tutorials.glowing()
        for item in _STATUS_ITEMS:  # a lesson's word to tap glows as its keys do
            on = bool(self.glow) and self.status_words[item].value == self.glow
            self.status_boxes[item].border = ft.Border.all(2, theme.panel_accent) if on else None
        self._style_entry()
        self._draw_main_entry(update=False)
        if self.device and self.editing is None:  # the entry line is the history's last line
            rows.append(self.entry_line)
        self.history.controls = rows
        self._draw_device_bars()
        self._draw_computer_bar()
        self._draw_keyboard()
        self._draw_hard_keys()
        self._draw_app_tabs()
        self._draw_graph_part()
        if (view := self._other_view()) is not None:
            view.draw()
        self.program.draw_in_main()
        busy = self.busy
        self._style_buttons()
        self.cancel_button.visible = busy
        editing = self.editing is not None
        self.editing_label.visible = self.stop_editing_button.visible = editing
        if editing:
            self.editing_label.value = (
                f"Changing entry {(self.editing or 0) + 1}: EXE calculates it and those below"
            )
        self.doc_label.value = self.doc_name + ("*" if self.saved.dirty() else "")
        self.doc_label.color = theme.panel_text
        self._draw_screen_form()  # a lesson's ring on it follows the step
        _safe_update(self.root)
        self._send_menus()
        self._autosave()

    def _kept_row(self, index: int, pair: Pair) -> ft.Control:
        """A history pair's row, as it is unless something it shows has changed."""
        if self.device and index == self.editing:
            return self._pair_row(index, pair)  # it holds the entry line
        chosen = self._chosen()
        marked = (index == self.editing, chosen[1] if chosen and chosen[0] == index else None)
        scale = self.plan if self.device else self.cs(1)
        shown = (pair.entry, pair.text, pair.error, pair.line)
        return self.kept_pairs.get(
            index, (shown, marked, self.theme, scale), lambda: self._pair_row(index, pair)
        )

    def _pair_row(self, index: int, pair: Pair) -> ft.Control:
        theme = self.theme
        if self.device:
            return self._device_pair(index, pair)
        entry = ft.Container(
            self._typed(pair, self.cs(15), self.cs(MATHS_SIZE)),
            on_click=lambda _, index=index: self.start_editing(index),
            tooltip="Click to change this entry",
            padding=ft.Padding.symmetric(vertical=2),
            bgcolor=theme.selection
            if index == self.editing or self._chosen() == (index, ENTRY)
            else None,
            ink=False,
        )
        return ft.Column(
            [
                ft.Row([entry]),
                ft.Row([self._chosen_result(index, pair)], alignment=ft.MainAxisAlignment.END),
                ft.Divider(height=1, thickness=1, color=theme.chip_edge),
            ],
            spacing=2,
        )

    def _device_pair(self, index: int, pair: Pair) -> ft.Control:
        """A history pair on the device's screen: the entry on the left, changed in place when
        tapped (it becomes the entry line), and the result on the right."""
        px = self.plan.px
        entry: ft.Control = (
            self.entry_line
            if index == self.editing
            else ft.Container(
                self._typed(pair, px(14), px(15)),
                on_click=lambda _, index=index: self.start_editing(index),
                tooltip="Tap to change this entry",
                bgcolor=self.theme.selection if self._chosen() == (index, ENTRY) else None,
                ink=False,
            )
        )
        return ft.Column(
            [
                ft.Row([entry]),
                ft.Row([self._chosen_result(index, pair)], alignment=ft.MainAxisAlignment.END),
            ],
            spacing=0,
        )

    def _chosen_result(self, index: int, pair: Pair) -> ft.Control:
        """A history result: a tap selects it, as ▲ does; selected, it is highlighted."""
        chosen = self._chosen() == (index, RESULT)
        return ft.Container(
            self._result(pair),
            on_click=lambda _, index=index: self.choose((index, RESULT)),
            bgcolor=self.theme.selection if chosen else None,
            ink=False,
        )

    def _typed(self, pair: Pair, text_size: float, maths_size: float) -> ft.Control:
        """A history entry as it was typed: drawn as maths when made with template input, as
        text when typed with Line on (whatever Line is now: ClassPad check 2, K8) or when the
        shared tree does not read it (`Define f(x)=...`)."""
        row = None if pair.line else result_row(pair.entry, CLASSPAD.name)
        if row is None:
            return ft.Text(pair.entry, size=text_size, color=self.theme.screen_text)
        return draw(list(row), self.theme, maths_size, menus.is_command)

    def _draw_entry(self, *, update: bool = True) -> None:
        """Draw the 2D line the keys type into again: the Graph Editor's selected line in Graph
        & Table, else Main's entry line."""
        if self.app_name == GRAPH_APP:
            self._graph_changed()
        else:
            self._draw_main_entry(update=update)

    def _draw_main_entry(self, *, update: bool = True) -> None:
        """Draw Main's 2D entry line again: its maths, cursor and selection."""
        size = self.plan.px(15) if self.device else self.cs(MATHS_SIZE)
        line = MathLine(
            self.theme,
            size,
            lambda path, pos: self._place_entry(path, pos, extend=False),
            hold=lambda path, pos: self._place_entry(path, pos, extend=True),
        )
        line.is_command = menus.is_command
        drawn = line.build(self.entry2d.editor)
        # room after the line's end, so its last character can sit short of the edge
        ahead = self._entry_room() * ENTRY_AHEAD
        self.entry_row.controls = [drawn, ft.Container(width=ahead)]
        self.math_entry.content = self.entry_row
        if not self.device:  # a matrix or a stacked fraction is taller than a line of text
            self.math_entry.height = max(ENTRY_HEIGHT, line.height + 10)
        if update:
            _safe_update(self.math_entry)
            # A long line moves only when its cursor nears an edge of what shows (the row is
            # kept, so it stays where it was scrolled to between keys): moving it on every
            # key made it jump (Simon, 2026-12-04)
            view = self._entry_room()
            before = self.entry_offset
            margin = min(ENTRY_MARGIN, view / 3)
            offset = before
            if line.cursor_x - offset < margin:
                offset = line.cursor_x - margin
            elif line.cursor_x - offset > view - max(margin, ahead):
                # typing goes on at 80% of the width, with what follows the cursor in view
                # (Simon, 2026-12-04)
                offset = line.cursor_x - view + max(margin, ahead)
            self.entry_offset = max(0.0, min(offset, line.width + ahead - view))
            if self.entry_offset != before:
                self.page.run_task(self._follow_entry, self.entry_offset)

    def _entry_room(self) -> float:
        """About how wide the 2D entry line's window is, in pixels."""
        if self.device:
            return self.plan.px(skin.SCREEN_W - 28)  # the history's padding either side
        keypad = KEYS_WIDTH + 16 if self.keypad_shown else 0  # the panel beside the screen
        return max(200.0, (self.page.width or 800) - ENTRY_BESIDE - keypad)

    def _entry_scrolled(self, event: ft.OnScrollEvent) -> None:
        """Where the 2D entry really is, when it is scrolled by hand."""
        ft.context.disable_auto_update()  # kept for later: nothing shown changes
        self.entry_offset = float(event.pixels)

    async def _follow_entry(self, offset: float) -> None:
        with contextlib.suppress(RuntimeError, AssertionError):
            await self.entry_row.scroll_to(offset=offset, duration=0)

    def _place_entry(self, path: Sequence[tuple[int, int]], pos: int, *, extend: bool) -> None:
        """A tap in the 2D entry line: the cursor goes there (a long press selects up to it)."""
        self.entry2d.place(path, pos, extend=extend)
        self._draw_main_entry()

    def drawn_result(self, pair: Pair) -> ft.Control:
        """A result as Main's history draws it, for another application's rows (eActivity)."""
        return self._result(pair)

    def _result(self, pair: Pair) -> ft.Control:
        theme = self.theme
        size = self.plan.px(14) if self.device else self.cs(15)
        if pair.error is not None:
            return ft.Text(pair.error, size=size, color=theme.screen_error, selectable=True)
        row = result_row(pair.text, CLASSPAD.name) if pair.text else None
        if row is None:  # text the shared tree does not read: shown as it is
            return ft.Text(pair.text, size=size, color=theme.screen_text, selectable=True)
        maths = self.plan.px(15) if self.device else self.cs(MATHS_SIZE)
        return ft.Container(draw(list(row), theme, maths, menus.is_command), tooltip=pair.text)

    def _draw_keyboard(self) -> None:
        """The soft keyboard: its tabs down the left, its keys beside them. On the device's
        screen the tabs are Math1 to abc, with a last tab for the second page (Catalog, Advance
        and Number). Drawn again only when a key or a tab would look different; the Catalog's
        list changes in ways of its own, so it always is."""
        if self.keyboard_name == kb.CATALOG:
            self.kept_keys.get("soft", object(), self._draw_keyboard_now)
            return
        look = (self.theme, self.plan, self.device, self.glow)
        keys = (self.keyboard_name, self.capitals, self.line_input)
        self.kept_keys.get("soft", (look, keys), self._draw_keyboard_now)

    def _draw_keyboard_now(self) -> None:
        theme, px = self.theme, self.plan.px
        page_two = self.keyboard_name not in kb.NAMES[: kb.PAGE_ONE]
        names: tuple[str, ...] = kb.NAMES
        tab_size: tuple[float, float] = (66, 22)  # nine tabs as tall as the six key rows
        gap: float = 3
        if self.device:
            names = kb.NAMES[kb.PAGE_ONE :] if page_two else kb.NAMES[: kb.PAGE_ONE]
            gap = px(skin.KEYBOARD_GAP)
            tab_size = (px(skin.TABS_W), (px(skin.KEYBOARD_H - 6) - 6 * gap) / 7)

        def tab(name: str) -> ft.Control:
            shown = name == self.keyboard_name
            box = self._key_box(
                ft.Text(
                    name,
                    size=px(11) if self.device else 12,
                    color=theme.ctrl_on_text if shown else theme.key_text,
                    weight=ft.FontWeight.W_600,
                    no_wrap=True,
                ),
                lambda _: self.show_keyboard(name),
                size=tab_size,
                bgcolor=theme.ctrl_on if shown else theme.key,
                tip=f"The {name} keyboard",
            )
            if name == self.glow:  # a lesson's key is on this keyboard
                box.border = ft.Border.all(px(2.5) if self.device else 3, theme.panel_accent)
            return box

        tabs = [tab(name) for name in names]
        if self.device:  # the tabs' other page, as the device's arrows give it
            other = kb.NAMES[0] if page_two else kb.NAMES[kb.PAGE_ONE]
            arrow = ft.Text("▲" if page_two else "▼", size=px(10), color=theme.key_text)
            tabs.append(
                self._key_box(
                    arrow,
                    lambda _: self.show_keyboard(other),
                    size=tab_size,
                    bgcolor=theme.key,
                    tip="Math1 to abc" if page_two else "The other keyboards",
                )
            )
        self.keyboard_tabs.controls = tabs
        self.keyboard_tabs.spacing = gap
        self.keyboard_keys.spacing = gap
        if self.keyboard_name == kb.CATALOG:
            self.keyboard_keys.controls = self._catalog_controls(gap)
            return
        board = kb.keyboard(self.keyboard_name, capitals=self.capitals)
        self.keyboard_keys.controls = [
            ft.Row([self._key(key, len(row)) for key in row], spacing=gap, tight=True)
            for row in board.rows
        ]

    def _catalog_controls(self, gap: float) -> list[ft.Control]:
        """The Catalog keyboard: letter buttons between ◀ and ▶, the whole list of the Form
        (a letter scrolls it), then Form, INPUT and EXE. A tap selects a line; a second tap, or
        INPUT, types it. A name CASSim does not have yet is greyed."""
        theme, px = self.theme, self.plan.px
        device = self.device
        row_h = px(skin.KEY_ROW_H) if device else 34
        width = px(skin.soft_key_width(1)) if device else 5 * 58 + 4 * gap
        size = px(12) if device else 13

        def button(
            label: str,
            on_click: Callable[[], None] | None,
            count: int,
            tip: str,
            *,
            on: bool = False,
        ) -> ft.Control:
            text = ft.Text(
                label,
                size=size,
                color=theme.menu_disabled
                if on_click is None
                else theme.ctrl_on_text
                if on
                else theme.key_text,
                no_wrap=True,
            )
            return self._key_box(
                text,
                None if on_click is None else (lambda _: on_click()),
                size=((width - (count - 1) * gap) / count, row_h),
                bgcolor=theme.ctrl_on if on else theme.key,
                tip=tip,
            )

        shown = catalog_list.letters(self.catalog_page)
        letters = ft.Row(
            [
                button("◀", lambda: self.turn_catalog_letters(-1), 8, "Earlier letters"),
                *(
                    button(
                        c,
                        lambda c=c: self.jump_catalog(c),
                        8,
                        "Names that start with a symbol" if c == "*" else f"Names from {c}",
                    )
                    for c in shown
                ),
                button("▶", lambda: self.turn_catalog_letters(1), 8, "Later letters"),
            ],
            spacing=gap,
            tight=True,
        )
        lines: list[ft.Control] = [
            ft.Container(
                ft.Text(
                    entry.name,
                    size=size,
                    color=(theme.ctrl_on_text if entry.name == self.catalog_chosen
                           else theme.screen_text if entry.built else theme.menu_disabled),
                    no_wrap=True,
                ),
                bgcolor=theme.ctrl_on if entry.name == self.catalog_chosen else None,
                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                tooltip=None if entry.built else "Not in Cauchy yet",
                on_click=(lambda _, entry=entry: self.tap_catalog(entry)) if entry.built else None,
            )
            for entry in self._catalog_lines()
        ]  # fmt: skip
        self.catalog_view.controls = lines
        self.catalog_view.item_extent = self._catalog_line_h()
        listing = ft.Container(
            self.catalog_view,
            width=width,
            height=4 * row_h + 3 * gap,
            bgcolor=theme.screen,
            border=ft.Border.all(1, theme.key),
        )
        chosen = bool(self.catalog_chosen)
        foot = ft.Row(
            [
                button(
                    f"Form: {self.catalog_form}", self.next_catalog_form, 3,
                    "Which names are listed: all, functions, commands, system or yours",
                ),
                button(
                    "INPUT", self.input_catalog if chosen else None, 3,
                    "Type the selected name at the caret",
                ),
                button("EXE", lambda: self.press(kb.Key("EXE", action=kb.EXE)), 3, "Calculate"),
            ],
            spacing=gap,
            tight=True,
        )  # fmt: skip
        return [letters, listing, foot]

    def turn_catalog_letters(self, step: int) -> None:
        self.catalog_page = (self.catalog_page + step) % catalog_list.pages()
        self._draw_keyboard()  # the letters only: a whole refresh was slow to show them
        _safe_update(self.keyboard_panel)

    def _catalog_lines(self) -> tuple[catalog_list.Entry, ...]:
        """The Form's lines, with the functions the user has defined in User and All."""
        names = [
            row.name
            for row in self.shown_calculator.session.variables()
            if row.is_function and not re.fullmatch(r"y[0-9]+", row.name)  # not the graphs
        ]
        return catalog_list.listed(self.catalog_form, catalog_list.user_entries(names))

    def _catalog_line_h(self) -> float:
        """A list line's height: fixed, so a letter can scroll to its first name."""
        return (self.plan.px(12) if self.device else self.cs(13)) + 8

    def jump_catalog(self, letter: str) -> None:
        """A letter button: the list scrolls to the first name from that letter, which is
        selected; the names above stay (check 2, row J2)."""
        self.catalog_letter = letter
        lines = self._catalog_lines()
        at = catalog_list.first_at(lines, letter)
        if at is None:
            return
        self.catalog_chosen = lines[at].name
        self.refresh()
        self.page.run_task(self._catalog_scroll, at * self._catalog_line_h())

    async def _catalog_scroll(self, offset: float = 0.0) -> None:
        """The list is one kept control, so it stays scrolled between refreshes and keyboards
        (row J6): a letter scrolls it, and a new Form shows its first names."""
        with contextlib.suppress(RuntimeError, AssertionError):
            await self.catalog_view.scroll_to(offset=offset, duration=0)

    def next_catalog_form(self) -> None:
        forms = catalog_list.FORMS
        self.catalog_form = forms[(forms.index(self.catalog_form) + 1) % len(forms)]
        self.catalog_chosen, self.catalog_letter = "", ""
        self.refresh()
        self.page.run_task(self._catalog_scroll)  # back to the top (row J3)

    def tap_catalog(self, entry: catalog_list.Entry) -> None:
        """A tap selects a line; a tap on the selected line types it."""
        if entry.name == self.catalog_chosen:
            self.input_catalog()
            return
        self.catalog_chosen = entry.name
        self.refresh()

    def input_catalog(self) -> None:
        """INPUT: the selected name at the caret, a function with its opening bracket and a
        command with a space after it (row J11)."""
        found = [e for e in self._catalog_lines() if e.name == self.catalog_chosen and e.built]
        if found:
            self.press(kb.Key(found[0].name, found[0].text))

    def _key(self, key: kb.Key, count: int = 5) -> ft.Control:
        theme, px = self.theme, self.plan.px
        on = (key.action == kb.CAPS and self.capitals) or (
            key.action == kb.LINE and self.line_input
        )
        long = len(key.label) >= LONG_LABEL  # [■■;■■] lost its bracket at full size
        label = ft.Text(
            key.label,
            size=(px(13) if self.device else 14) * (0.82 if long else 1),
            italic=key.italic,
            color=theme.key_text if key.enabled else theme.menu_disabled,
            no_wrap=True,
        )
        size = (px(skin.soft_key_width(count)), px(skin.KEY_ROW_H)) if self.device else (58, 34)
        box = self._key_box(
            label,
            (lambda _, key=key: self.press(key)) if key.enabled else None,
            size=size,
            bgcolor=theme.modifier_on if on else theme.key,
            tip=key.tip or None,
        )
        if key.label == self.glow:
            box.border = ft.Border.all(px(2.5) if self.device else 3, theme.panel_accent)
        return box

    def _key_box(
        self,
        content: ft.Control,
        on_click: Callable[[ft.Event[ft.Container]], None] | None,
        *,
        size: tuple[float, float],
        bgcolor: str,
        tip: str | None,
    ) -> ft.Container:
        return ft.Container(
            content,
            width=size[0],
            height=size[1],
            alignment=ft.Alignment.CENTER,
            bgcolor=bgcolor,
            border=ft.Border.all(1, self.theme.key_edge),
            border_radius=4,
            on_click=on_click,
            tooltip=tip,
            ink=False,
        )

    # ---- actions ------------------------------------------------------------------------------

    def _selected(self, event: ft.TextSelectionChangeEvent[ft.TextField]) -> None:
        self.selection = (event.selection.start, event.selection.end)

    @property
    def field(self) -> ft.TextField:
        """The line the keys type into: in Graph & Table the Graph Editor's selected line, as
        on the device; otherwise the entry line."""
        if self.app_name == GRAPH_APP:
            return self._line_field()
        return self.entry

    def _line_field(self) -> ft.TextField:
        """The Graph Editor's selected row's text field: its line's, or its yt row's."""
        if self.graph_part2:
            return self.graph_rows2[self.graph_line]
        return self.graph_rows[self.graph_line][1]

    @property
    def two_d(self) -> bool:
        """The keys type into a 2D line: Main's entry line, or in Graph & Table the Graph
        Editor's selected line (template input, as Main's: check 2, K13), not line input."""
        return not self.line_input

    @property
    def line2d(self) -> Entry2D:
        """The 2D line the keys type into: the Graph Editor's in Graph & Table, else Main's."""
        return self.graph_2d if self.app_name == GRAPH_APP else self.entry2d

    @property
    def entry_line(self) -> ft.Control:
        """The control that is Main's entry line now."""
        return self.entry if self.line_input else self.math_entry

    def entry_text(self) -> str:
        """Main's entry line in line form."""
        return (self.entry.value or "") if self.line_input else self.entry2d.text()

    def toggle_line_input(self) -> None:
        """The Line key: line input on or off. What is in the entry line stays, and what was
        typed with Line on stays text with it off (ClassPad check 2, K9)."""
        text = self.entry_text()
        self.line_input = not self.line_input
        if self.line_input:
            self._set_entry(text, field=self.entry)
        else:
            self.entry2d.load(text, as_text=True)
            self._draw_main_entry()
            # the Graph Editor's line too: its field holds its text either way
            self._load_graph_2d(self._line_field().value or "", as_text=True)
        self._relayout()

    def _set_entry(
        self, text: str, caret: int | None = None, *, field: ft.TextField | None = None
    ) -> None:
        """Put `text` in the line the keys type into (or `field`) with the caret at `caret`
        (the end by default; the 2D entry line's cursor always goes to the end)."""
        field = field or self.field
        if field is self.entry and not self.line_input:
            self.entry2d.load(text)
            self._draw_main_entry()
            return
        if not self.line_input and field is self._line_field():
            self._load_graph_2d(text)  # the Graph Editor's selected line, drawn as maths
            self._graph_changed()
            return
        caret = len(text) if caret is None else caret
        field.value = text
        if field is self.field:  # the caret kept is that of the line the keys type into
            self.selection = (caret, caret)
        field.selection = ft.TextSelection(base_offset=caret, extent_offset=caret)
        _safe_update(field)

    def _graph_left(self, name: str, value: str | None) -> None:
        """A Graph Editor line lost the focus: the keys are no longer its, and a changed
        expression is defined."""
        self.editor_focused = False
        self.define_graph(name, value or "", only_changed=True)

    def _graph_left2(self, name: str, value: str | None) -> None:
        """A yt row lost the focus: a changed yt is defined."""
        self.editor_focused = False
        self.define_graph2(name, value or "", only_changed=True)

    def _graph_focused(self, name: str, *, second: bool = False) -> None:
        """A Graph Editor line's text field took the focus. While Trace, G-Solve or a Sketch
        pointer has the keys this changes nothing: a menu that closes gives the focus back to
        the field that had it, and that ended Trace at once, so ◀ and ▶ moved the line's caret
        (Simon, 2026-12-05). A tap on the line (`_graph_focus`) takes the keys."""
        if self.analysis is not None and self.analysis.active:
            return
        self._graph_focus(name, second=second)

    def _store_selected(self) -> None:
        """The selected row is stored if it changed, as a blur does."""
        if self.graph_part2:
            self.define_graph2(self.graph_line, self._graph_text(), only_changed=True)
        else:
            self.define_graph(self.graph_line, self._graph_text(), only_changed=True)

    @property
    def _line_typed(self) -> bool:
        """Whether the 2D line has been changed since it was loaded. (A text field is stored as
        it loses the focus.)"""
        return not self.line_input and self.graph_2d.text() != self.graph_loaded[1]

    def keep_typed_line(self) -> None:
        """The selected row has what is typed in it, at once and not defined: for work about to
        leave the screen, whose lines are defined when it is back."""
        if not self._line_typed:
            return
        function, text = self.graph.named(self.graph_line), self._graph_text().strip()
        if self.graph_part2:
            function.expression2 = text
        else:
            function.expression = text

    def _graph_focus(self, name: str, *, second: bool | None = None) -> None:
        """A Graph Editor line was tapped: the keys type into it and the editor is the active
        window. An answer on the graph stays until the graph is drawn again (check 2, row I11),
        but no longer takes the keys."""
        before = self.active_window
        self.editor_focused = True
        self.table_active = False
        if self.analysis is not None:
            if self.analysis.found:
                self.analysis.active = False
            else:  # Trace or a pointer: it ends
                self.end_analysis()
        if second is None:  # the same row, or a new line's first
            second = self.graph_part2 if name == self.graph_line else False
        second = second and self.graph.named(name).kind == PARAMETRIC
        if (name, second) != (self.graph_line, self.graph_part2):
            if not self.line_input:  # the row left is stored if it changed, as a blur does
                self._store_selected()
            self.graph_line, self.graph_part2 = name, second
            text = self._line_field().value or ""
            self.selection = (len(text), len(text))
            self._load_graph_2d(text)
            if not self.line_input:
                self._draw_graph_part()
                _safe_update(self.graph_editor)
        if before != self.active_window:
            self.refresh()  # the active window's menus and buttons

    def _graph_text(self) -> str:
        """The Graph Editor's selected line, in line form."""
        if self.line_input:
            return self._line_field().value or ""
        text = self.graph_2d.text()
        loaded, written = self.graph_loaded
        return loaded if text == written else text  # unchanged: as it was typed or saved

    def _load_graph_2d(self, text: str, *, as_text: bool = False) -> None:
        """Put line-form `text` in the Graph Editor's 2D line, remembering it: while the line
        is not changed, EXE stores it as it was (`x^3-3x`, not the editor's `x^(3)-3*x`)."""
        self.graph_2d.load(text, as_text=as_text)
        self.graph_loaded = (text, self.graph_2d.text())

    def _graph_changed(self) -> None:
        """The selected line's 2D editor changed: its field keeps its line form (what EXE
        stores and a lesson reads), and the line is drawn again."""
        text = self._graph_text()
        self._line_field().value = text
        self.selection = (len(text), len(text))
        self._draw_graph_line(self.graph_line)
        _safe_update(self.graph_holders[self.graph_line])
        _safe_update(self.graph_holders2[self.graph_line])

    def _graph_line(self, step: int) -> None:
        """▲ and ▼ in the Graph Editor, and EXE's move down: the line above or below."""

        def has_yt(function: GraphFunction) -> bool:
            return function.kind == PARAMETRIC and bool(function.expression or function.expression2)

        function = self.graph.named(self.graph_line)
        if has_yt(function) and self.graph_part2 != (step > 0):
            self._graph_focus(self.graph_line, second=step > 0)  # between xt and yt
            self.page.run_task(self._focus)
            return
        names = [function.name for function in self.graph.front]
        at = names.index(self.graph_line) + step
        if 0 <= at < len(names):
            above = step < 0 and has_yt(self.graph.front[at])
            self._graph_focus(names[at], second=above)  # up into a line: its yt row
            self.page.run_task(self._focus)

    def _graph_exe(self) -> None:
        """EXE in the Graph Editor: the line is stored and ticked, and the next one selected;
        it is not drawn till the draw button (check 3, O16; tutorials check CT17)."""
        name = self.graph_line
        function = self.graph.named(name)
        if self.graph_part2:
            self.define_graph2(name, self._graph_text())
        else:
            self.define_graph(name, self._graph_text())
            if function.kind == PARAMETRIC:  # its yt row comes, with the cursor (check 4, P12)
                function.expression = self._graph_text().strip()
                self._graph_focus(name, second=True)
                self.page.run_task(self._focus)
                return
        names = [function.name for function in self.graph.front]
        at = names.index(name) + 1
        if at < len(names) and not self.graph.front[at].expression:
            self.graph.front[at].kind = self.graph.named(name).kind  # check 4, P12
        self._graph_line(1)

    def _draw_graph_line(self, name: str) -> None:
        """A Graph Editor line's content: its text field with line input; with template input
        the selected line's 2D editor (cursor and all), or another line's maths, which a tap
        selects."""
        self._draw_holder(name, second=False)
        self._draw_holder(name, second=True)

    def _draw_holder(self, name: str, *, second: bool) -> None:
        """One row of a Graph Editor line: its own, or a parametric line's yt row."""
        holder = self.graph_holders2[name] if second else self.graph_holders[name]
        field = self.graph_rows2[name] if second else self.graph_rows[name][1]
        if self.line_input:
            holder.content, holder.on_click = field, None
            # the box that takes the keys is outlined, as with template input
            here = name == self.graph_line and self.graph_part2 == second and self.editor_focused
            edge = self.theme.screen_text if here else self.theme.screen  # unseen: nothing moves
            holder.border = ft.Border.all(1, edge) if self.device else None
            return
        size = self.plan.px(15) if self.device else self.cs(16)
        editing = name == self.graph_line and self.graph_part2 == second
        selected = editing and self.editor_focused
        theme = self.theme
        if not (self.device or selected):  # Computer view's editor is on the dark panel
            theme = dataclasses.replace(theme, screen_text=theme.panel_text)
        if editing:
            line = MathLine(
                theme,
                size,
                lambda path, pos: self._place_graph(path, pos, extend=False),
                hold=lambda path, pos: self._place_graph(path, pos, extend=True),
            )
            line.is_command = menus.is_command
            content: ft.Control = line.build(self.graph_2d.editor)
        else:
            text = field.value or ""
            row = result_row(text, CLASSPAD.name) if text else None
            content = (
                draw(list(row), theme, size, menus.is_command)
                if row is not None
                else ft.Text(text, size=size, color=theme.screen_text)
            )
        holder.content = ft.Row([content], scroll=ft.ScrollMode.AUTO)
        tapped = self._graph_tapped2 if second else self._graph_tapped
        holder.on_click = None if editing else lambda _: tapped(name)
        holder.bgcolor = self.theme.selection if selected and not self.device else None
        holder.border = (
            ft.Border.all(1, self.theme.screen_text) if selected and self.device else None
        )
        holder.padding = ft.Padding.symmetric(horizontal=2)

    def _graph_tapped(self, name: str) -> None:
        """A tap on a Graph Editor line drawn as maths: it is selected and takes the keys."""
        self._graph_focus(name, second=False)
        self._draw_graph_part()
        _safe_update(self.graph_editor)

    def _graph_tapped2(self, name: str) -> None:
        """A tap on a yt row drawn as maths."""
        self._graph_focus(name, second=True)
        self._draw_graph_part()
        _safe_update(self.graph_editor)

    def _place_graph(self, path: Sequence[tuple[int, int]], pos: int, *, extend: bool) -> None:
        """A tap in the selected Graph Editor line: the cursor goes there, and the editor is
        the active window."""
        if not self.editor_focused:
            self._graph_focus(self.graph_line)
        self.graph_2d.place(path, pos, extend=extend)
        self._graph_changed()

    def _draw_style(self, function: GraphFunction, colours: dict[str, str]) -> None:
        """A line's style area: a short stroke in its style and colour, for a line that holds
        an expression (the device shows none for an empty line)."""
        box = self.graph_styles[function.name]
        if not function.expression:
            box.content, box.width = None, 0
            return
        width, height = (self.plan.px(22), self.plan.px(10)) if self.device else (28, 14)
        stroke = function.stroke(self.graph.colour(function.name))
        sample = Layer("style", (Polyline(((2, height / 2), (width - 2, height / 2)), stroke),))
        box.content = cv.Canvas(layer_shapes(sample, colours), width=width, height=height)
        box.width = width

    def open_style(
        self, name: str, values: dict[str, str] | None = None
    ) -> ft.AlertDialog | ScreenForm:
        """Style Settings for a Graph Editor line: its Graph Plot (line type) and Line Color,
        drawn in the graph from OK (user's guide p. 98). Computer view's dialog has the device's
        Character Color and Area Color rows and White, Auto and Clear, greyed (check 3, O1, O2);
        the screen's dialog leaves them out."""
        function = self.graph.named(name)
        if self.device:
            fields = (
                Field(
                    "plot",
                    menus.GRAPH_PLOT,
                    function.style,
                    choices=tuple((style, style) for style in STYLES),
                ),
                Field(
                    "colour",
                    menus.LINE_COLOR,
                    self.graph.colour_name(name),
                    choices=tuple((colour, colour) for colour in COLOURS),
                ),
            )
            return self._open_screen(
                menus.STYLE_SETTINGS,
                fields,
                lambda chosen: lambda: self.set_style(name, chosen["plot"], chosen["colour"]),
                elsewhere=lambda kept: self.open_style(name, kept),
            )
        values = values or {}
        plot = ft.Dropdown(
            label=menus.GRAPH_PLOT,
            value=values.get("plot", function.style),
            options=[ft.dropdown.Option(style) for style in STYLES],
        )
        colour = ft.Dropdown(
            label=menus.LINE_COLOR,
            value=values.get("colour", self.graph.colour_name(name)),
            options=[
                *(ft.dropdown.Option(c) for c in COLOURS),
                *(ft.dropdown.Option(c, disabled=True) for c in GREY_COLOURS),
            ],
        )
        character, area = (
            ft.Dropdown(label=label, value="Black", options=[ft.dropdown.Option("Black")],
                        disabled=True)
            for label in (menus.CHARACTER_COLOR, menus.AREA_COLOR)
        )  # fmt: skip

        def done(_: object) -> None:
            self.page.pop_dialog()
            self.set_style(name, plot.value or function.style, colour.value or "")

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(menus.STYLE_SETTINGS),
            content=ft.Column([character, plot, colour, area], tight=True, spacing=12),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def set_style(self, name: str, style: str, colour: str) -> None:
        """Give line `name` a line type and colour; the colour of its place is kept as none,
        so it follows the line if the colours by place ever change."""
        function = self.graph.named(name)
        function.style = style if style in STYLES else function.style
        function.colour = ""  # now `colour_name` gives its place's
        if colour in COLOURS and colour != self.graph.colour_name(name):
            function.colour = colour
        self.refresh()

    def show_keyboard(self, name: str) -> None:
        self.keyboard_name = name
        self.refresh()

    def close_topmost(self) -> bool:
        """Back on a phone (SDD-15 section 8.5), one thing a press: a program's trace, which has
        the window to itself; the dialog on the screen
        (as Esc: an open list first, else Cancel), the Graph Editor's palette of line types,
        the Tutorials box over the device (to its tab), a window of Statistics, Spreadsheet
        or Sequence (results, then a graph: as Esc or its close button), a tool on Graph &
        Table's graph, then the soft keyboard. False when none is open."""
        if self._close_trace() or self._escape_form():
            return True
        if self.type_palette_open:
            self.toggle_type_palette()
            return True
        view = self._other_view()
        if self.tutorials.frame.tuck() or (view is not None and view.close_window()):
            return True
        if self.close_graph_tool() or self.close_graph_strip():
            return True
        if self.keyboard_panel.visible and self.app_name != MENU_APP:
            self.close_keyboard()
            return True
        return False

    def _close_trace(self) -> bool:
        if self.tracing is None:
            return False
        self.tracing = None
        self.relayout()
        return True

    def _escape_form(self) -> bool:
        """Esc in the dialog on the screen; False when there is none, or it did nothing."""
        form = self.screen_form
        if form is None:
            return False
        before = (form.listing, len(form.alert))
        self.form_key(Binding("escape"))
        return self.screen_form is not form or (form.listing, len(form.alert)) != before

    def close_graph_tool(self) -> bool:
        """Back on Graph & Table: a Zoom Box, Sketch, Trace, G-Solve or Modify under way ends, as
        Esc ends it; then the sliders of Dynamic Graph close, as their ✕ does."""
        if self.app_name != GRAPH_APP:
            return False
        if self.box_zoom:
            self.end_box_zoom()
        elif self.sketch_tool is not None:
            self.end_sketch_tool()
            self._draw_sketch()
        elif self.analysis is not None and self.analysis.active:
            self.end_analysis()
        elif self.sliders:
            self.close_dynamic()
        else:
            return False
        return True

    def keyboard_state(self) -> str:
        """Where the soft keyboard is: "" (closed), `ON_SCREEN`, `ABOVE_KEYS` or `BESIDE_KEYS`."""
        if not self.keyboard_panel.visible:
            return ""
        return self.keys_room if self.keyboard_by_keys() else ON_SCREEN

    def _keyboard_tip(self) -> str:
        """The Keyboard key's tooltip: where the soft keyboard is, and what a press does."""
        state = self.keyboard_state()
        room = self.keys_room
        if not room:
            return "Hide the soft keyboard" if state else "Show the soft keyboard"
        if not state:
            return "Soft keyboard off: press to show it on the screen"
        if state == ON_SCREEN:
            return f"Soft keyboard on the screen: press to move it {room}"
        return f"Soft keyboard {room}: press to hide it"

    def keyboard_by_keys(self) -> bool:
        """Whether the soft keyboard (open or not) is drawn by the keys: placed there in this
        session, and the layout has room (SDD-15 section 8.8)."""
        return self.keyboard_place == BY_KEYS and bool(self.keys_room)

    def _keyboard_on_screen_h(self) -> float:
        """The device units the open soft keyboard takes from the screen: none above the keys."""
        on = self.keyboard_panel.visible is not False and not self.keyboard_by_keys()
        return skin.KEYBOARD_H if on else 0

    def toggle_keyboard(self) -> None:
        """The Keyboard key. With room by the keys (SDD-15 section 8.8) it goes round three
        states: closed, on the screen, above or beside the keys; else it shows or hides the
        keyboard on the screen, as on the device."""
        if not self.keyboard_panel.visible:
            self._place_keyboard(ON_SCREEN, shown=True)
        elif self.keys_room and not self.keyboard_by_keys():
            self._place_keyboard(BY_KEYS, shown=True)
        else:
            self.close_keyboard()

    def close_keyboard(self) -> None:
        """Close the soft keyboard, wherever it is; it opens on the screen next time."""
        self._place_keyboard(ON_SCREEN, shown=False)

    def _place_keyboard(self, place: str, *, shown: bool) -> None:
        """Show or hide the soft keyboard at `place`; a move between the screen and the keys
        lays the device out again (the keys' part of a split changes its size)."""
        moved = self.keyboard_by_keys() != (place == BY_KEYS and bool(self.keys_room))
        self.keyboard_place = place
        self.keyboard_panel.visible = shown
        if self.debug:  # the browser tests read it
            print(f"CASSIM: KEYBOARD {self.keyboard_state() or 'closed'}", flush=True)
        if moved and self.device:
            self._relayout()
            self._draw_screen_form()  # a dialog has the room the keyboard leaves
            return
        self._draw_hard_keys()  # the Keyboard key shows the state
        if self.app_name == GRAPH_APP:
            self._draw_graph_part()  # the graph takes half of the room the keyboard leaves
        elif (view := self._other_view()) is not None:
            view.draw()  # a Spreadsheet's grid fills the room (it kept five rows on a Pixel)
        _safe_update(self.root)

    def toggle_keypad(self) -> None:
        self.keypad_shown = not self.keypad_shown
        self._relayout()

    def press(self, key: kb.Key) -> None:
        """A key, soft or hard: it types at the caret, or does its action. After Shift, a
        keypad key does its second function, or nothing if it has none here."""
        pressed = self._shifted(key)
        if pressed is None:
            return
        self.tutorials.frame.key(quiet=pressed.action in (kb.CAPS, kb.KEYBOARD))
        if self.screen_form is not None:  # a dialog on the screen takes the keys, past a lesson
            self._form_press(pressed)
            return
        if self.program.running:
            self.program.device_key(pressed)
            return
        gate = self.gate
        if gate is not None and not gate.allow(pressed):
            self.refresh()  # the panel says which key the step wants
            return
        pressed = self._multiplied(pressed)
        view = self._other_view()
        if view is not None and view.press(pressed):
            pass  # another application's key (Statistics, Financial, ...)
        elif pressed.action or not self._value_key(pressed.text):  # else Enter Value opened
            self._press(pressed)
        self.typed_at = self._typing_at()
        if gate is not None:
            gate.ran()
            self._lesson_moved()

    def _typing_at(self) -> tuple[object, ...]:
        """The text the keys type into, the application's or the box's, and the cursor's place."""
        if (view := self._other_view()) is not None:
            return view.lesson_entry(), self.app_name, getattr(view, "focus", None)
        if self.two_d:
            editor = self.line2d.editor
            return self.line2d.text(), self.app_name, tuple(editor.path), editor.pos
        return self.field.value or "", self.app_name, self.selection

    def _multiplied(self, key: kb.Key) -> kb.Key:
        """A letter from the Var keyboard is a variable, so the bracket after it multiplies:
        `a(b+c)` is typed as `a*(b+c)` (ClassPad check 7, BG1). Not where Main has a function of
        that name, nor in the name a Define is giving, nor at the end of a longer name spelt
        with these keys (`angle(`), nor once the cursor has moved or a computer has typed."""
        if key.action == kb.CAPS:  # the next letter is still the same name's: `dotP(`
            return key
        now = self._typing_at()
        moved = now != self.typed_at
        letter, spelt = ("", 0) if moved else (self.var_letter, self.letters_typed)
        single = len(key.text) == 1 and key.text.isalpha()
        self.letters_typed = spelt + 1 if single else 0
        self.var_letter = key.text if key.italic else ""
        if not letter or spelt != 1 or not key.text.startswith("("):
            return key
        line = str(now[0])
        if line.lstrip().startswith("Define ") and "=" not in line:
            return key
        if letter in CLASSPAD.syntax.product_letters:
            return key  # the parser multiplies these from any keyboard
        rows = self.shown_calculator.session.variables()
        if any(row.name == letter and row.is_function for row in rows):
            return key
        return dataclasses.replace(key, text="*" + key.text)

    def _lesson_moved(self) -> None:
        """A lesson is open and something changed: the panel and the glowing key follow."""
        if self.gate is not None and not self.busy:
            self.gate.settled()
            self.refresh()

    def _enter(self) -> None:
        """The computer's Enter: EXE, if a lesson open lets it."""
        gate = self.gate
        if gate is not None and not gate.allow_computer("Enter"):
            self.refresh()
            return
        if self.app_name == GRAPH_APP:
            self._graph_exe()  # the Graph Editor's line is stored and drawn
        else:
            self.execute()
        if gate is not None:
            gate.ran()

    def _press(self, key: kb.Key) -> None:
        if self._chosen_key(key) or self._hard_action(key.action):
            return
        if self.two_d and key.action not in (kb.EXE, kb.CAPS, kb.PASTE):
            self._press_2d(key)
            return
        text = self.field.value or ""
        if key.action == kb.EXE:
            if self.app_name == GRAPH_APP:
                self._graph_exe()
            else:
                self.execute()
            return
        if key.action == kb.CAPS:
            self.capitals = not self.capitals
            self.refresh()
            return
        if key.action == kb.COPY:
            start, end = sorted(self.selection)
            self.shell.copy(text[start:end] if start != end else text)
            return
        if key.action == kb.PASTE:
            self.page.run_task(self._paste)
            return
        self.undo_text = text  # Edit > Undo/Redo takes the line back to this
        if key.action == kb.BACKSPACE:
            self._set_entry(*kb.backspace(text, *self.selection))
        else:
            main = self.field is self.entry  # not a Graph Editor line
            self._set_entry(*kb.typed(text, *self.selection, key, ans=main))
        self.page.run_task(self._focus)

    def _press_2d(self, key: kb.Key) -> None:
        """A key that types or edits, in the 2D line (Main's, or the Graph Editor's)."""
        entry = self.line2d
        if key.action == kb.COPY:
            self.shell.copy(entry.selected_text() or entry.text())
            return
        if key.action == kb.BACKSPACE:
            entry.session.backspace()
        elif key.label == "Paste":
            entry.type_text(key.text)
        else:
            entry.press(key)
        self._draw_entry()

    def _edit_2d(self, action: str) -> None:
        """Undo/Redo, Cut, Copy, Select all and Delete in the 2D line."""
        entry = self.line2d
        session = entry.session
        if action == "undo":  # one item: it takes the last change back, then puts it back
            if not session.step(undo=True):
                session.step(undo=False)
        elif action in {"cut", "copy"}:
            self.shell.copy(entry.selected_text() or entry.text())
            if action == "cut":
                session.cut()
        elif action == "select_all":
            session.move("select_all")
        else:
            session.backspace()
        self._draw_entry()

    def _shifted(self, key: kb.Key) -> kb.Key | None:
        """The key to act on: Shift itself waits for the next key (None); after it, a key's
        second function, or None when it has none."""
        if key.action == kb.SHIFT:
            self.shift = not self.shift
            self.refresh()
            return None
        if not self.shift:
            return key
        self.shift = False
        self.refresh()
        return kb.shifted(key)

    def _hard_action(self, action: str) -> bool:
        """The hard keys' and icon panel's actions; False for a key that types or edits."""
        analysing = self.analysis is not None and self.analysis.active
        if analysing and self.app_name == GRAPH_APP and self._analysis_key(action):
            return True
        if self._lower_key(action) or self._graph_has_arrows(action):
            return True
        if self.box_zoom and action in (kb.ESC, kb.CLEAR):
            self.end_box_zoom()
            return True
        if self.sketch_tool is not None and action in (kb.ESC, kb.CLEAR):
            self.end_sketch_tool()
            self._draw_sketch()
            return True
        handlers: dict[str, Callable[[], object]] = {
            kb.KEYBOARD: self.toggle_keyboard,
            kb.LINE: self.toggle_line_input,
            kb.CLEAR: self._clear_key,
            kb.LEFT: lambda: self._move_caret(-1),
            kb.RIGHT: lambda: self._move_caret(1),
            kb.UP: lambda: self._move_entry(-1),
            kb.DOWN: lambda: self._move_entry(1),
            kb.CUT: lambda: self.edit_action("cut"),
            kb.UNDO: lambda: self.edit_action("undo"),
            kb.SETTINGS: self.open_basic_format,
            kb.MENU: self._menu_key,
            kb.MAIN: lambda: self.show_app(MAIN_APP),
            kb.ESC: self._escape,
        }
        handler = handlers.get(action)
        if handler is None:
            return False
        handler()
        return True

    def _graph_has_arrows(self, action: str) -> bool:
        """A cursor key while the graph is the active window and nothing on it takes them (a
        G-Solve that found nothing, say): it pans the view a step, ◀ to the left and ▲ up
        (check 3, O19; a scale mark a press, which fits the ▲ seen). It never moves the Graph
        Editor's line or its caret, which took the window from the graph (Simon, 2026-12-05)."""
        steps = {kb.LEFT: (-1, 0), kb.RIGHT: (1, 0), kb.UP: (0, 1), kb.DOWN: (0, -1)}
        if action not in steps or self.app_name != GRAPH_APP:
            return False
        if self.active_window != menus.GRAPH_WINDOW:
            return False
        across, up = steps[action]
        w, scales = self.graph.window, self.graph.scales
        dx, dy = across * scales.x, up * scales.y
        self.set_window(Window(w.x_min + dx, w.x_max + dx, w.y_min + dy, w.y_max + dy))
        return True

    def _clear_key(self) -> None:
        """Clear: Break during a calculation, else an empty entry line."""
        if self.busy:
            self.cancel()
        elif self.two_d:
            self.line2d.clear()
            self._draw_entry()
        else:
            self._change_entry("", 0)

    def _move_caret(self, step: int) -> None:
        chosen = self._chosen()
        if chosen is not None:  # ▶ on a selected entry: a cursor at its end; ◀ at its start (P15)
            if chosen[1] == ENTRY:
                self.start_editing(chosen[0])
                if step < 0:
                    self._caret_home()
            return
        if self.two_d:
            self.line2d.move("left" if step < 0 else "right")
            self._draw_entry()
            return
        start, end = sorted(self.selection)
        text = self.field.value or ""
        caret = (start if step < 0 else end) if start != end else start + step
        self._set_entry(text, max(0, min(len(text), caret)))
        self.page.run_task(self._focus)

    def _caret_home(self) -> None:
        """Main's entry line with the cursor at its start (check 5 P15)."""
        if self.line_input:
            self._set_entry(self.entry.value or "", 0, field=self.entry)
            self.page.run_task(self._focus)
        else:
            self.entry2d.editor.home()
            self._draw_main_entry()

    def _move_entry(self, step: int) -> None:
        """▲ and ▼: change the entry above or below; below the last, a new entry. In the
        Graph Editor, the line above or below."""
        if self.two_d and self.line2d.editor.path:  # in a template: its box above or below
            self.line2d.move("up" if step < 0 else "down")
            self._draw_entry()
            return
        if self.app_name == GRAPH_APP:
            self._graph_line(step)
            return
        if self.busy or (self.app_name != MAIN_APP):
            return
        chosen = history_model.moved(self._chosen(), self.editing, len(self.area.pairs), step)
        self._keep_change()
        self.choose(chosen)

    def _keep_change(self) -> None:
        """Leave the entry being changed with the change kept in the history but not
        calculated: its result stays as it was, and a later EXE elsewhere does not work it out
        (check 5 P14: `1+1` changed to `1+10`, then ▲ or ▼, shows `1+10` with the result 2).
        An entry emptied by ⌫ keeps its old text (a guess)."""
        if self.editing is None:
            return
        text = self.entry_text().strip()
        if text:
            self.area.pairs[self.editing].entry = text
        self.editing = None
        self._set_entry("", field=self.entry)

    # ---- the history's selection (the tutorials check, CT10, CT22, CT23, CT25) ----------------

    def _chosen(self) -> history_model.Chosen | None:
        """The history's selected entry or result, while Main's entry line is not changing one."""
        chosen = self.chosen
        if chosen is None or self.app_name != MAIN_APP or self.editing is not None:
            return None
        return chosen if 0 <= chosen[0] < len(self.area.pairs) else None

    def choose(self, chosen: history_model.Chosen | None) -> None:
        """Select a history entry or result (None: the entry line again)."""
        if self.busy:
            return
        if chosen is not None:
            self._keep_change()  # a tap on a result while an entry is changed (P14)
        self.chosen = chosen
        self.refresh()

    def _chosen_key(self, key: kb.Key) -> bool:
        """A key while a history entry or result is selected; False for one that acts as
        usual (the cursor keys, the keyboards, Settings). EXE calculates the pair again in its
        place; ⌫ on an entry deletes it, leaving its line empty to type in; a typing key on an
        entry replaces it (check 5 P16: False, so the key then types into it); ⌫ and a typing
        key on a result do nothing (CT10, CT23); Clear and Esc go back to the entry line."""
        chosen = self._chosen()
        if chosen is None:
            return False
        index, part = chosen
        pair = self.area.pairs[index]
        action = key.action
        if action == kb.EXE:
            self.rerun(index, part)
        elif action == kb.BACKSPACE:
            if part == ENTRY:
                self.start_editing(index, "")
        elif action in (kb.CLEAR, kb.ESC):
            self.choose(None)
        elif action == kb.COPY:
            self.shell.copy(
                pair.entry if part == ENTRY else pair.error or history_model.copied(pair.text)
            )
        elif action:
            return False
        elif part == ENTRY:
            self.start_editing(index, "")
            return False
        return True

    def rerun(self, index: int, part: str = ENTRY) -> None:
        """EXE on a selected entry: the pair is calculated again in its place, in the settings
        now (CT22: Real to Cplx), and those below it. On a selected result the pair's entry is
        calculated again as a new pair at the bottom, the selected pair left as it was, as the
        emulator does (check 4, P9)."""
        if self.busy:
            return
        self.chosen = None
        self.busy = True
        self.refresh()
        at = index if part == ENTRY else None
        self.page.run_task(self._execute, self.area.pairs[index].entry, at)

    def convert_chosen(self) -> None:
        """0.5⇄½: the selected result as a fraction or a decimal, in its place; the Basic
        Format stays (CT25) and the selection goes, so a second press does nothing until ▲
        selects it again (check 5 P18). With nothing selected it does nothing."""
        chosen = self._chosen()
        if chosen is None or chosen[1] != RESULT or self.busy:
            return
        self.busy = True
        self.chosen = None
        self.refresh()

        async def convert() -> None:
            try:
                await self.area.convert(chosen[0], self.calculator)
            finally:
                self.busy = False
                self.refresh()

        self.page.run_task(convert)

    def _field_changed(self) -> None:
        """The line input field changed by a computer's typing: a history selection ends."""
        if self.chosen is not None and self.field is self.entry:
            self.chosen = None
            self.refresh()
        self._lesson_moved()

    def _escape(self) -> None:
        if self.editing is not None:
            self.stop_editing()
        elif self._chosen() is not None:
            self.choose(None)

    async def _paste(self) -> None:
        pasted = await self.shell.pasted()
        self.press(kb.Key("Paste", " ".join(pasted.splitlines())))

    async def _focus(self) -> None:
        """Focus the entry line, keeping the caret where the key left it (focusing a field
        selects all of its text in the browser)."""
        if self.two_d:
            return  # a drawing: the page's own keys type into it
        start, end = self.selection
        field = self.field
        with contextlib.suppress(RuntimeError, AssertionError):
            await field.focus()
        self.selection = (start, end)
        field.selection = ft.TextSelection(base_offset=start, extent_offset=end)
        _safe_update(field)

    # ---- the Edit and Settings menus ---------------------------------------------------------

    def edit_action(self, action: str) -> None:
        """An Edit menu item, on the entry line (its selection) or the whole Main area."""
        if self.two_d and action in {"undo", "cut", "copy", "select_all", "delete"}:
            self._edit_2d(action)
            return
        text = self.field.value or ""
        start, end = sorted(self.selection)
        if action == "undo":
            if self.undo_text is not None:
                swapped, self.undo_text = self.undo_text, text
                self._set_entry(swapped)
        elif action in {"cut", "copy"}:
            self.shell.copy(text[start:end] if start != end else text)
            if action == "cut" and start != end:
                self._change_entry(text[:start] + text[end:], start)
        elif action == "paste":
            self.page.run_task(self._paste)
        elif action == "select_all":
            self.selection = (0, len(text))
            self.field.selection = ft.TextSelection(base_offset=0, extent_offset=len(text))
            _safe_update(self.field)
        elif action == "delete":
            self._change_entry(*kb.backspace(text, start, end) if start == end else
                               (text[:start] + text[end:], start))  # fmt: skip
        elif action == "clear_variables":
            self.confirm(
                _label(menus.EDIT, action),
                "Delete every variable and function? The history stays.",
                lambda: self.page.run_task(self._clear_variables),
            )
        elif action == "clear_all":
            self.confirm(
                _label(menus.EDIT, action),
                "Clear the history and the entry line?",
                self.new_document,
            )

    def _change_entry(self, text: str, caret: int) -> None:
        """Change the entry line, keeping what it was for Undo/Redo."""
        self.undo_text = self.field.value or ""
        self._set_entry(text, caret)

    async def _clear_variables(self) -> None:
        if not self.busy:
            calculator = self.shown_calculator
            page = calculator is not self.main_calculator
            await calculator.clear_variables(lines=page)
            if page:
                self.eact.page.graph = None
                self.eact.page.stored.clear()

    def confirm(self, title: str, message: str, then: Callable[[], object]) -> ft.AlertDialog:
        """A question with Cancel and OK, as Clear All and Clear All Variables ask."""

        def ok(_: object) -> None:
            self.page.pop_dialog()
            then()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title),
            content=ft.Text(message),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=ok),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def settings_action(self, action: str) -> None:
        if action == "basic_format":
            self.open_basic_format()
        elif action == "default_setup":
            self.confirm(
                _label(menus.SETTINGS, action),
                "Put every setting back to Cauchy's defaults?",
                self._default_setup,
            )
        elif action == "keyboard":
            self.toggle_keyboard()
        elif action == "view_window":
            self.tap_tool("View Window")
        elif action == "graph_format":
            self.open_graph_format()
        elif action == "financial_format":
            strip = self.eact.strip if self.app_name == EACT_APP else None
            (strip if isinstance(strip, FinancialView) else self.fin).open_format()

    def open_graph_format(
        self, values: dict[str, str] | None = None
    ) -> ft.AlertDialog | ScreenForm:
        """⚙ ▸ Graph Format: Axes (On, Off, Number), Grid (On: dots, Off, Line), Inequality
        Plot (Union, Intersection) and Labels, the axes' names, in the device's order; it
        starts with Number, Line, Union and Labels on (user's guide p. 36; check 3, O13 and
        O14). The device's other settings are not built yet."""
        look = self.graph_format
        values = values or {}
        axes_value = values.get("axes", look.axes)
        grid_value = values.get("grid", look.grid)
        inequality_value = values.get("inequality", look.inequality)
        on = values.get("labels", "1" if look.labels else "0")
        if self.device:

            def check(chosen: dict[str, str]) -> Callable[[], object]:
                def done() -> None:
                    self.graph_format = GraphFormat(
                        chosen["labels"] == "1",
                        chosen["axes"],
                        chosen["grid"],
                        chosen["inequality"],
                    )
                    self.refresh()

                return done

            return self._open_screen(
                menus.GRAPH_FORMAT,
                (
                    Field("axes", menus.AXES, axes_value, choices=menus.AXES_CHOICES),
                    Field("grid", menus.GRID, grid_value, choices=menus.GRID_CHOICES),
                    Field(
                        "inequality",
                        menus.INEQUALITY_PLOT,
                        inequality_value,
                        choices=menus.INEQUALITY_CHOICES,
                    ),
                    Field("labels", menus.LABELS, on, toggle=True),
                ),
                check,
                elsewhere=self.open_graph_format,
            )
        axes = ft.Dropdown(
            label=menus.AXES,
            value=axes_value,
            options=[ft.dropdown.Option(key, text) for key, text in menus.AXES_CHOICES],
        )
        grid = ft.Dropdown(
            label=menus.GRID,
            value=grid_value,
            options=[ft.dropdown.Option(key, text) for key, text in menus.GRID_CHOICES],
        )
        inequality = ft.Dropdown(
            label=menus.INEQUALITY_PLOT,
            value=inequality_value,
            options=[ft.dropdown.Option(key, text) for key, text in menus.INEQUALITY_CHOICES],
        )
        labels = ft.Checkbox(label=menus.LABELS, value=on == "1")

        def done(_: object) -> None:
            self.page.pop_dialog()
            self.graph_format = GraphFormat(
                bool(labels.value),
                axes.value or look.axes,
                grid.value or look.grid,
                inequality.value or look.inequality,
            )
            self.refresh()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(menus.GRAPH_FORMAT),
            content=ft.Column([axes, grid, inequality, labels], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def use_settings(self, settings: Settings) -> None:
        """New settings, for the entries that follow. A new angle unit draws the graphs again
        in it, as `sin(x)` is another curve, and a default tθ range is still one turn."""
        turned = settings.angle is not self.calculator.settings.angle
        self.main_calculator.use(settings)
        if turned:
            self.graph.theta = theta_in(self.graph.theta, settings.angle)
            self.page.run_task(self._define_again)

    async def _define_again(self) -> None:
        """Every graph line and sequence compiled again. Of the graphs drawn, those whose lines
        have not changed since are drawn again; the others wait for the draw button."""
        graph = self.graph
        before = {f.name: (f.compiled, f.compiled2) for f in graph.functions}
        await self._define_graphs()
        for function in graph.functions:
            name, (first, second) = function.name, before[function.name]
            if graph.picture is None or first is None or graph.picture.get(name) != first:
                continue
            if function.compiled is not None:
                graph.picture[name] = function.compiled
            kind, drawn = graph.picture2.get(name, (function.kind, None))
            if drawn == second:
                graph.picture2[name] = (kind, function.compiled2)
                graph.picture_bounds[name] = function.bounds
        await self.seq.compile_again()
        if isinstance(self.eact.strip, SequenceView):  # one open in an eActivity
            await self.eact.strip.compile_again()
        self.analysis, self.shaded = None, []
        self.refresh()

    def _default_setup(self) -> None:
        code = self.calculator.settings.code  # CASSim's own setting, which the device has not
        self.use_settings(replace(basic_format.default_settings(), code=code))
        self.refresh()

    def open_basic_format(self) -> ft.AlertDialog:
        """Basic Format, as the emulator shows it (classpad-shots/B3-basic-format-default.png).
        Number Format, Angle, Complex Format, Decimal Calculation and Assistant are built; the
        other boxes show the device's defaults, greyed."""
        values = basic_format.basic_format(self.calculator.settings)

        def choice(label: str, value: str, options: tuple[tuple[str, str], ...]) -> ft.Dropdown:
            return ft.Dropdown(
                label=label,
                value=value,
                options=[ft.DropdownOption(key=key, text=text) for key, text in options],
                dense=True,
            )

        labels = basic_format.LABELS
        number = choice(
            labels["number_format"], values["number_format"], basic_format.NUMBER_FORMATS
        )
        angle = choice(labels["angle"], values["angle"], basic_format.ANGLES)
        complex_box = ft.Checkbox(label=labels["complex"], value=values["complex"] == "1")
        decimal_box = ft.Checkbox(label=labels["decimal"], value=values["decimal"] == "1")
        assistant_box = ft.Checkbox(label=labels["assistant"], value=values["assistant"] == "1")
        greyed = [
            ft.Checkbox(label=label, value=on, disabled=True)
            for label, on in basic_format.NOT_BUILT
        ]

        def reset(_: object) -> None:
            defaults = basic_format.basic_format(basic_format.default_settings())
            number.value, angle.value = defaults["number_format"], defaults["angle"]
            complex_box.value = decimal_box.value = assistant_box.value = False
            _safe_update(dialog)

        def done(_: object) -> None:
            self.page.pop_dialog()
            chosen = {
                "number_format": number.value or "normal1",
                "angle": angle.value or "rad",
                "complex": "1" if complex_box.value else "0",
                "decimal": "1" if decimal_box.value else "0",
                "assistant": "1" if assistant_box.value else "0",
            }
            self.use_settings(basic_format.from_basic_format(chosen, self.calculator.settings))
            self.refresh()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(basic_format.TITLE),
            content=ft.Column(
                [number, angle, complex_box, decimal_box, assistant_box, *greyed],
                tight=True,
                spacing=6,
            ),
            actions=[
                ft.TextButton("Default", on_click=reset),
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("Set", on_click=done),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def insert_command(self, item: menus.Item) -> None:
        """Action: the command's text goes in at the caret."""
        if self.gate is not None and not self.gate.choice(item):
            self.refresh()  # not the step's item: the panel says which is
            return
        if item.command == menus.CLEAR_VARIABLES:  # Action > Command's last item is Edit's
            self.edit_action("clear_variables")
            return
        # Its text, even in 2D input: ∫ types `∫(`, not Math2's template (tutorials check CT16)
        self.press(kb.Key(item.text, item.text))

    def interact(self, command: str) -> None:
        """Interactive: the command takes the place of the selected part of the entry line, or
        goes in at the caret when nothing is selected (the dialog then asks for everything); a
        dialog asks for anything more, and the whole line then runs."""
        if self.busy or self._in_lesson():
            return
        if self.line_input:
            text = self.entry.value or ""
            start, end = sorted(self.selection)
        else:
            before, chosen, after = self.entry2d.around_selection()
            text, start, end = before + chosen + after, len(before), len(before + chosen)
        self.interacting = (text, start, end)
        expression = text[start:end].strip()
        wizard = menus.dialog(command, expression)
        if wizard is None:
            self.run_entry(menus.placed(text, start, end, menus.applied(command, expression)))
            return
        values = wizard.defaults()
        if menus.EXPRESSION_FIELD in values:
            values[menus.EXPRESSION_FIELD] = expression
        self.open_dialog(wizard, values)

    def open_dialog(self, wizard: Wizard, values: dict[str, str]) -> ft.AlertDialog | ScreenForm:
        """An Interactive dialog: a box (or a choice) per field; OK runs the command."""
        if self.device:

            def check(chosen: dict[str, str]) -> str | Callable[[], object]:
                problems = wizard.problems(chosen)
                if problems:
                    return "\n".join(problems)
                text, start, end = self.interacting
                return lambda: self.run_entry(
                    menus.placed(text, start, end, menus.built(wizard, chosen))
                )

            fields = tuple(
                dataclasses.replace(field, default=values.get(field.name, field.default))
                for field in wizard.fields
            )
            return self._open_screen(
                wizard.title,
                fields,
                check,
                elsewhere=lambda kept: self.open_dialog(wizard, kept),
                copies=wizard.copies,
            )
        self.dialog_values = {}
        for field in wizard.fields:
            if field.choices:
                box: ft.TextField | ft.Dropdown = ft.Dropdown(
                    label=field.label,
                    value=values[field.name],
                    options=[
                        ft.DropdownOption(key=key, text=text, disabled=key in field.greyed)
                        for key, text in field.choices
                    ],
                    dense=True,
                )
            else:
                box = ft.TextField(
                    label=field.label,
                    value=values[field.name],
                    dense=True,
                    on_submit=lambda _: self.finish_dialog(wizard),
                )
            self.dialog_values[field.name] = box
        self.dialog_problems.value = ""
        self.dialog_problems.color = self.theme.error
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(wizard.title),
            content=ft.Column(
                [*self.dialog_values.values(), self.dialog_problems], tight=True, spacing=8
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.TextButton("OK", on_click=lambda _: self.finish_dialog(wizard)),
            ],
        )
        self.page.show_dialog(dialog)
        return dialog

    def finish_dialog(self, wizard: Wizard) -> None:
        values = {name: box.value or "" for name, box in self.dialog_values.items()}
        problems = wizard.problems(values)
        if problems:
            self.dialog_problems.value = "\n".join(problems)
            _safe_update(self.dialog_problems)
            return
        self.page.pop_dialog()
        text, start, end = self.interacting
        self.run_entry(menus.placed(text, start, end, menus.built(wizard, values)))

    def run_entry(self, text: str) -> None:
        """Put `text` in the entry line and calculate it, as an Interactive command does."""
        if self.editing is not None:
            self.editing = None
        self._set_entry(text, field=self.entry)
        self.execute()

    def tap_status(self, item: str) -> None:
        """A tap on a status bar word (or the toolbar's 0.5⇄½): the setting changes."""
        words = dict(
            zip(_STATUS_ITEMS, basic_format.status_words(self.calculator.settings), strict=True)
        )
        self.tap_tool(words[item])

    def toggle(self, item: str) -> None:
        """A status bar word: the setting changes for the entries that follow. Alg asks first,
        as on the device (check 6, AU17), but not in a lesson that has just asked for it."""
        if item == "assistant" and self.gate is None and self.status_words[item].value == "Alg":
            self.confirm("Assistant", _ASSISTANT_QUESTION, lambda: self._toggle(item))
            return
        self._toggle(item)

    def _toggle(self, item: str) -> None:
        self.use_settings(basic_format.toggled(self.calculator.settings, item))
        self.refresh()

    def start_editing(self, index: int, text: str | None = None) -> None:
        """A cursor in history entry `index` (a tap, or ▶ on it selected): it is changed in
        place; `text` replaces it (⌫ on it selected leaves it empty)."""
        if self.busy:
            return
        self.editing, self.chosen = index, None
        self.refresh()
        self._set_entry(self.area.pairs[index].entry if text is None else text, field=self.entry)

    def stop_editing(self) -> None:
        self.editing = None
        self.refresh()
        self._set_entry("", field=self.entry)

    def _to_calculate(self) -> str:
        text = self.entry_text().strip()
        if text and text[0] in CLASSPAD.syntax.ans_before:
            text = "ans" + text  # as the device shows it; the 2D line has put it in already
        return text  # a sequence's `aₙ₊₁` is kept as typed: the engine reads it as `a(n+1)`

    def execute(self) -> None:
        """EXE: calculate the entry line, or the entry being changed and those below it, or the
        selected pair again in its place."""
        chosen = self._chosen()
        if chosen is not None:
            self.rerun(*chosen)
            return
        text = self._to_calculate()
        if not text or self.busy:
            return
        self.busy = True
        self.refresh()
        self.page.run_task(self._execute, text, self.editing)

    async def calculate_entry(self) -> None:
        """EXE, awaited: a lesson's Back replays its earlier steps with it."""
        text = self._to_calculate()
        if text and not self.busy:
            self.busy = True
            await self._execute(text, None)

    def set_entry_text(self, text: str) -> None:
        """Make the line the keys type into read `text` (Show me's typing): Main's entry line,
        or the Graph Editor's selected line."""
        self._set_entry(text)

    def _in_lesson(self) -> bool:
        """Whether a lesson open keeps this from running (not a key, not an Action item)."""
        if self.gate is None or self.gate.other():
            return False
        self.refresh()
        return True

    def dump_document(self) -> str:
        return self._dump(self.doc_name)

    def keep_now(self) -> None:
        self._autosave()

    async def open_document(self, kept: document.Saved) -> None:
        await self._open(kept)

    async def _execute(self, text: str, editing: int | None) -> None:
        # Only with a program in the document can an entry run one, and have the keys
        heard = self.program.hear if self.program.programs.of_kind("normal") else None
        if heard is not None:
            self.program.begin(text, in_main=True)

        def calculated(at: int) -> None:
            """Each entry worked out again is a run of its own for the output."""
            if heard is not None:
                if (kept := self.area.pairs[at].kept) is not None:
                    self.program.finish(kept.printed)
                if at + 1 < len(self.area.pairs):
                    self.program.begin(self.area.pairs[at + 1].entry, in_main=True)
            self.refresh()

        try:
            if editing is None:
                pair = await self.area.submit(
                    text, self.calculator, line=self.line_input, refused=True, heard=heard
                )
                if pair.kept is not None:
                    self.program.finish(pair.kept.printed)
                if pair.error is not None:
                    # an error dialog titled ERROR!; the entry stays in the entry line, not run
                    # (check 2, G3; check 3, M5)
                    self.shell.notice(gsolve.ERROR_TITLE, pair.error)
                    if pair not in self.area.pairs:
                        if pair.kept is not None:  # what the program did before it failed
                            await self.programs_changed(pair.kept.changes)
                        return
            else:
                await self.area.edit(editing, text, self.calculator, calculated, heard)
            await self.stat.reload()  # the entry may have changed a list: the document keeps it
            self._set_entry("", field=self.entry)
            self.editing = None
            if self.debug and self.area.pairs:  # the entry calculated or changed
                last = self.area.pairs[-1 if editing is None else editing]
                print(f"CASSIM: RESULT {last.error or last.text}", flush=True)
        except asyncio.CancelledError:
            pass  # the entry stays in the entry line, as typed
        finally:
            self.busy = False
            self.program.end()
            self.program.follow_main()
            self.refresh()
            if self.line_input:
                _safe_update(self.entry)
                with contextlib.suppress(RuntimeError, AssertionError):
                    await self.entry.focus()

    def ask_question(
        self, asks: Question, answer: Callable[[str | None], object], typed: str | None = None
    ) -> None:
        """A running program's dialog. Cancel answers None, which ends the program."""

        def answered(values: dict[str, str]) -> str | Callable[[], object]:
            text = values.get("answer", "")
            if asks.needs_answer and not text.strip():
                return "Type a value, or press Cancel to end the program"
            return lambda: answer(text)

        title = asks.title or "Program"
        value = asks.value if typed is None else typed
        box = (Field("answer", "Answer", value, optional=True),) if asks.wants_answer else ()
        if self.device:
            self.open_screen(
                title,
                box,
                answered,
                elsewhere=lambda values: self.ask_question(asks, answer, values.get("answer")),
                hint=asks.prompt,
                cancelled=lambda: answer(None),
            )
            return
        entry = ft.TextField(label="Answer", value=value, autofocus=True)

        def said(text: str | None) -> None:
            if text is not None and asks.needs_answer and not text.strip():
                return  # OK on an empty box does nothing (check 8, CR18)
            self.question_dialog = None
            self.page.pop_dialog()
            answer(text)

        entry.on_submit = lambda _: said(entry.value or "")
        words: list[ft.Control] = [ft.Text(asks.prompt)] if asks.prompt else []
        self.question_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(title),
            content=ft.Column([*words, *([entry] if asks.wants_answer else [])], tight=True),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: said(None)),
                ft.TextButton(
                    "OK",
                    autofocus=not asks.wants_answer,
                    on_click=lambda _: said(entry.value or ""),
                ),
            ],
        )
        self.page.show_dialog(self.question_dialog)

    def close_question(self) -> None:
        """The program that asked has gone."""
        if self.question_dialog is not None:
            self.question_dialog = None
            self.page.pop_dialog()
        elif self.screen_form is not None:
            self._close_screen(self.screen_form)

    async def programs_changed(self, changes: Iterable[tuple[str, str]]) -> None:
        """A program that no entry in Main runs stored, defined or deleted these: the document
        keeps how they end."""
        self.stored.update(name for name, _ in changes)
        await self.stat.reload()

    def cancel(self) -> None:
        if self.program.running:
            self.program.stop()
            return

        async def stop() -> None:
            if not await self.calculator.cancel() and self.busy:
                self.shell.notice("Cancel", "This calculation cannot be stopped here.")

        self.page.run_task(stop)

    # ---- documents: Open, Save and Save as in the app's storage; Import and Export as files ----

    def _dump(self, name: str, *, compact: bool = True) -> str:
        return document.dumps(
            name,
            self.calculator.settings,
            self.area.entries(),
            # its own, not those of an eActivity's strip on its screen
            **(self.graph_strip.own or self.graph_fields()),
            memory=self.memory.kept,
            variables=self._stored_values(),
            made=self._made(),
            statistics=self.stat.dump(),
            sequence=self.seq.dump(),
            spreadsheet=self.sheet.dump(),
            financial=self.fin.dump(),
            numsolve=self.num.dump(),
            diffeq=self.diffeq.dump(),
            verify=self.verify.dump(),
            conics=self.conics.dump(),
            programs=self.program.dump(),
            kept=self.area.kept(),
            eactivity=self.eact.dump(),
            compact=compact,
        )  # fmt: skip

    def graph_fields(self) -> dict[str, Any]:
        """Graph & Table's own arguments of `document.dumps`; Graph Memory is apart, as every
        Graph strip shares it."""
        graph, table = self.graph, self.table_input
        window, scales = graph.window, graph.scales
        return {
            "graphs": self.graph_lines(),
            "window": (window.x_min, window.x_max, window.y_min, window.y_max),
            "table": None if table == TableInput() else (table.start, table.end, table.step),
            "scales": None if scales == DEFAULT_SCALES else (scales.x, scales.y),
            "sheet": graph.sheet,
            "sheet_names": [
                (at, name) for at, name in enumerate(graph.sheet_names) if name != SHEET_NAMES[at]
            ],
            "graph_format": self.graph_format,
            "theta": None if graph.theta == DEFAULT_THETA else graph.theta,
            "sliders": [(slider.name, slider.value) for slider in self.sliders],
        }

    def _autosave(self) -> None:
        """Keep the open document for a reload, unless it is half calculated or unchanged, or
        the one kept before has not been read back yet (that would write an empty one over it)."""
        if self.busy or not self.restored or self.tutorials.run is not None:
            return  # a lesson's document is not the student's: theirs is kept as it was
        text = self._dump(self.doc_name)
        if text != self.autosaved:
            self.autosaved = text
            self.shell.write(AUTOSAVE_KEY, text)

    async def _restore(self, chosen: Settings | None = None) -> None:
        """The document open before a reload, calculated again; a first visit starts empty.
        `chosen` (the command line's settings) replaces its Basic Format before the entries
        are calculated, so the history shown is in the settings shown."""
        await self.saved.start()
        text = await self.shell.read_kept(AUTOSAVE_KEY, CURRENT_KEY)
        try:
            kept = document.loads(text) if text else None
        except DocumentFileError:
            kept = None
        if kept is not None:
            if chosen is not None:
                kept = dataclasses.replace(kept, settings=chosen)
            await self._open(kept)
            self.doc_name = self.saved.current.stored or kept.name
        else:
            self.saved.fresh()
            if chosen is not None:
                self.use_settings(chosen)
        self.restored = True

    def graph_lines(self) -> list[document.Graph]:
        """The Graph Editor's lines that hold something, as a document keeps them."""
        return [
            document.Graph(
                f.name, f.expression, f.checked, f.style, f.colour, f.kind, f.expression2
            )
            for f in self.graph.functions
            if f.expression
        ]

    async def replace_graph_lines(self, lines: Iterable[document.Graph]) -> None:
        """Open Graph Memory: the lines on every sheet replaced; the draw button draws them."""
        gone = [f.label for f in self.graph.functions if f.expression]
        gone += [f.label2 for f in self.graph.functions if f.expression2]
        for label in gone:
            await self.calculator.define_graph(label, "")
        self.graph.functions = GraphTable().functions
        self.graph.blank()
        self.sliders, self.graph_part2, self.graph_kind = [], False, Y_TYPE
        self.analysis, self.shaded = None, []
        self.clear_sketches()
        self._open_graph_lines(lines)
        await self._define_graphs()
        self.table_kept = None
        self.refresh()

    def _open_graph_lines(self, lines: Iterable[document.Graph]) -> None:
        """A document's lines in the Graph Editor, its front sheet's shown."""
        for saved in lines:
            function = self.graph.named(saved.name)
            function.expression, function.checked = saved.expression, saved.checked
            function.style, function.colour = saved.style, saved.colour
            function.kind, function.expression2 = saved.kind, saved.expression2
        if self.graph.named(self.graph_line) not in self.graph.front:
            self.graph_line = self.graph.front[0].name
        self._build_graph_lines()
        self._fill_graph_fields()

    def _set_graphs(self, kept: document.Saved) -> None:
        """Graph & Table as a document has it, nothing yet defined in the engine or drawn."""
        self.graph_part2, self.type_palette_open = False, False  # no hidden yt row (review)
        self.graph = GraphTable(picture={}, sheet=kept.sheet)
        renamed = dict(kept.sheet_names)
        self.graph.sheet_names = [renamed.get(at, own) for at, own in enumerate(SHEET_NAMES)]
        self.analysis = None  # the old document's answers
        self.shaded = []
        self.clear_sketches()
        if kept.window is not None:
            self.graph.window = Window(*kept.window)
        self.graph.scales = Scales(*kept.scales) if kept.scales else DEFAULT_SCALES
        self.graph.theta = theta_in(kept.theta or DEFAULT_THETA, kept.settings.angle)
        self.original_window, self.previous_window = self.graph.window, None
        self.original_scales = self.graph.scales
        self.table_rows = None
        self.box_zoom = False
        self.table_input = TableInput(*kept.table) if kept.table else TableInput()
        self.table_cursor = TableCursor()
        self.graph_format = kept.graph_format
        self._open_graph_lines(kept.graphs)
        self.sliders = [dynamic.Slider(*bar) for bar in kept.sliders]

    async def replace_graphs(self, kept: document.Saved) -> None:
        """An eActivity's Graph strip on the screen, or the application's own work back."""
        for function in self.graph.functions:
            for label, text in (
                (function.label, function.expression),
                (function.label2, function.expression2),
            ):
                if text:
                    await self.calculator.define_graph(label, "")
        self._set_graphs(kept)
        self.lower, self.linked, self.table_active, self.table_kept = "graph", False, False, None
        self.graph_kind = Y_TYPE
        if self.graph_strip.row is None:  # a strip's letters are its page's
            self.stored |= {slider.name for slider in self.sliders}
        self._store_sliders()
        await self._define_graphs()

    def show_graph_app(self) -> None:
        self.show_app(GRAPH_APP)

    async def _open(self, kept: document.Saved) -> None:
        """Replace the history and the variables with a document's, calculating each entry."""
        self.busy = True
        self.editing, self.chosen = None, None  # an old selection would name a new pair
        self._set_entry("", field=self.entry)
        self.graph_strip.drop()
        self.refresh()
        try:
            await self.calculator.restart(kept.settings)
            # The graphs first: Main's entries may use y1 (as `y1(2.5)`)
            self._set_graphs(kept)
            self.memory.kept = dict(kept.memory)
            self.stored = {
                *kept.variables, *kept.made, *(slider.name for slider in self.sliders)
            }  # fmt: skip
            await self._store_values(kept.variables)  # the graphs and the entries may use them
            await self.calculator.put_back(kept.made)
            await self._define_graphs()
            self.graph.draw()  # an opened document's graphs are drawn
            await self.stat.load(kept.statistics)  # Main's entries may use the lists
            await self.fin.load(kept.financial)
            await self.program.load(kept.programs)  # and the programs, none of which is run
            await self.area.replay(
                kept.entries, self.calculator, lambda _at: self.refresh(), kept.kept
            )
            if self.stored:  # an entry may have stored to one: they end as they were saved
                await self._store_values(kept.variables)
                await self.calculator.put_back(kept.made)
                await self._define_graphs()
                self.graph.draw()
            # the lists as they were when it was saved, over what the entries made of them
            await self.stat.store_lists(kept.statistics)
            await self.stat.reload()
            # after the entries, so a formula or a cell can use a variable they define
            for view, raw in (
                (self.seq, kept.sequence),
                (self.sheet, kept.spreadsheet),
                (self.num, kept.numsolve),
                (self.diffeq, kept.diffeq),
                (self.verify, kept.verify),
                (self.conics, kept.conics),
                (self.eact, kept.eactivity),
            ):
                await view.load(raw)
        finally:
            self.busy = False
            self.refresh()
        if self.app_name == EACT_APP:  # on the screen already: its rows are worked out now
            await self.eact.reload()

    async def _load_saved(self, text: str, name: str) -> None:
        kept = document.loads(text)  # raises before anything is replaced
        await self._open(kept)
        self.doc_name = name

    def _saved_changed(self) -> None:
        self.doc_name = self.saved.name
        self.refresh()

    def open_saved(self) -> None:
        if not self.busy and not self._in_lesson():
            self.saved.open()

    def save(self) -> None:
        if not self.busy and not self._in_lesson():
            self.saved.save()

    def save_as(self) -> None:
        if not self.busy and not self._in_lesson():
            self.saved.save_as()

    def import_file(self) -> None:
        """Import file…: open a `.cassim` file (or an old `.cassim.json` one), asking first if
        work would be lost."""
        if not self.busy and not self._in_lesson():
            self.saved.ask_discard(lambda: self.page.run_task(self._import_file))

    async def _import_file(self) -> None:
        try:
            text = await self.shell.pick_file(OPEN_EXTENSIONS, "Import a document")
        except UnicodeDecodeError:
            self.shell.notice("Import file", "That file is not a CASSim document.")
            return
        if text is None:
            return
        if is_tutorial(text):  # a tutorial file: for My tutorials (decision 0050)
            await self.tutorials.import_text(text)
            return
        try:
            kept = document.loads(text)
        except DocumentFileError as error:
            self.shell.notice("Import file", f"The file could not be opened: {error}.")
            return
        await self._open(kept)
        self.saved.unsaved()  # not in this app's storage until it is saved
        self.doc_name = kept.name
        self.refresh()

    def _shared_document(self) -> document.Saved | None:
        """The document in the page's address, when it was opened from a share link. The hash
        URL strategy makes the fragment `/doc=...` the page's route. Another app's link (the
        page was opened by it, and the ClassPad from Home) is not this app's to open."""
        fragment = (getattr(self.shell, "route", "") or "").lstrip("/")
        try:
            text = unpack(fragment)
            if text is None or document.device_of(text) not in (None, document.DEVICE_ID):
                return None
            return document.loads(text)
        except DocumentFileError as error:
            self.shell.notice("Share link", f"The link could not be opened: {error}.")
            return None

    def offer_shared(self, chosen: Settings | None = None) -> None:
        """A page opened from a share link asks before the link's document replaces what is
        open (FR-DOC-007): the work kept from before stays until the answer is Open. The page's
        address keeps the link, so a reload asks again and never replaces anything unasked."""
        shared = self._shared_document()
        if shared is None:
            return
        if chosen is not None:
            shared = dataclasses.replace(shared, settings=chosen)

        async def accept() -> None:
            await self._open(shared)
            self.saved.unsaved()  # a link's document is saved nowhere here yet
            self.doc_name = shared.name
            self.refresh()

        self.shell.confirm(
            "Open shared document?",
            f"“{shared.name}” came from a link. It replaces what is open now, and is "
            "calculated again when it opens.",
            "Open",
            accept,
        )

    def share_link(self) -> None:
        """Doc > Share link…: the document in a link's fragment, so nothing is sent anywhere
        (FR-DOC-007). For a document too big for a link, it says to export a file instead."""
        if self.busy:  # half calculated: the link would hold part of the document
            return
        try:
            url = self.shell.link(encode_text(self._dump(self.doc_name)))
        except LinkTooLongError:
            self.shell.notice(
                "Share link",
                "This document is too big for a link. Use Doc ▸ Export file… and share that.",
            )
            return
        self.shell.share_link(
            url,
            "Anyone who opens this link gets this document: its settings, entries and graphs, "
            "calculated again when it opens.",
        )

    async def export_file(self) -> None:
        """Export file…: download the document as `<name>.c.cassim` (decision 0049)."""
        if self.busy:  # half calculated: the file would hold part of the document
            return
        await self.shell.save_file(
            devices.export_name(self.doc_name, document.DEVICE_ID),
            self._dump(self.doc_name, compact=False),
            "Export document",
        )

    def new_file(self) -> None:
        """Doc > New: an empty document with no variables and the same settings, asking first
        if work would be lost."""
        if not self.busy and not self._in_lesson():
            self.saved.ask_discard(lambda: self.page.run_task(self._new_file))

    async def _new_file(self) -> None:
        await self._open(document.Saved(document.UNTITLED, self.calculator.settings, ()))
        self.doc_name = document.UNTITLED
        self.saved.fresh()
        self.refresh()

    def new_document(self) -> None:
        """Doc > New: an empty history (the variables stay, as on the device's Clear All)."""
        if self.busy or self._in_lesson():
            return
        self.area.clear()
        self.editing, self.chosen = None, None  # the old selection goes with the history
        self._set_entry("", field=self.entry)
        self.refresh()


# The ClassPad's graph colours in order: y1 blue, y2 red, y3 green, y4 magenta, y5 black, then
# blue again (emulator screenshot `classpad-shots/skin-graph-table.png`)
_CURVES = ("graph_blue", "graph_red", "graph_green", "graph_magenta", "screen_text")


_MODIFIED_WIDTH = 3.0  # Modify's graph is thick, beside the line as it was (check 6, AV11)
_SLIDERS_SHOWN = 3  # Dynamic Graph's bars before they scroll: more would hide the lines


def _slider_text(slider: dynamic.Slider) -> str:
    return f"{slider.name}={slider.text}"


@dataclasses.dataclass(frozen=True)
class Shaded:
    """An area ∫dx or the volume shades: the graph, the bounds, the graph it goes to (none: the
    x-axis), or the graph's reflection."""

    name: str
    lower: float
    upper: float
    other: str | None = None
    mirrored: bool = False


def _bound_lines(x: float, fixed: float | None, bottom: float) -> list[Shape]:
    """The upright line at ∫dx's pointer, dotted, and the lower bound's once it is fixed,
    solid (check 6, AV6)."""
    lines: list[Shape] = [
        Segments(((x, 0), (x, bottom)), Stroke("sketch", 1.0, dotted=True)),
    ]
    if fixed is not None:
        lines.append(Segments(((fixed, 0), (fixed, bottom)), Stroke("sketch", 1.0)))
    return lines


def _reflected(function: Callable[[float], float]) -> Callable[[float], float]:
    """The graph reflected in the x-axis."""
    return lambda x: -function(x)


def _point_words(
    text: str, at: tuple[float, float], size: float, width: float, bottom: float
) -> Label:
    """A point's (x,y) beside its cross: at the right and below, or at the left or above where
    it would run off the graph or under the readout."""
    x, y = at
    room = len(text) * size * 0.56  # about its width: digits are this wide
    top = y + 4 if y + 4 + size * 1.2 <= bottom else y - 4 - size * 1.2
    if x + 6 + room <= width:
        return Label(x + 6, top, text, size, "ink")
    return Label(max(x - 6, room + 2), top, text, size, "ink", Align.RIGHT)


def _trace_guides(window: Window, x: float, y: float, width: float, height: float) -> Segments:
    """Trace's dotted lines from the point across to the y axis and down to the x axis, with
    any Grid setting (check 4, Q1 and Q2); for a point off screen, the whole height (Q3)."""
    ax, ay = window.to_screen(0, 0, width, height)
    ax, ay = min(max(ax, 0.0), width), min(max(ay, 0.0), height)
    guides: tuple[tuple[float, float], ...] = ((x, min(max(y, 0.0), height)), (x, ay))
    if 0 <= y <= height:
        guides = ((ax, y), (x, y), *guides)
    return Segments(guides, Stroke("ink", 1.0, dotted=True))


_SAME_SPOT = 2.0  # pixels: Line's second tap closer than this to the first is not an end
_THETA_ROW = 2  # View Window's tθ row, written in decimals
# View Window's fields as a lesson names them: the device's labels, with x or y on each max
VIEW_FIELDS = (
    "xmin",
    "xmax",
    "xscale",
    "xdot",
    "ymin",
    "ymax",
    "yscale",
    "ydot",
    "tθmin",
    "tθmax",
    "tθstep",
)
# and as the dialog labels them (the device's), in its rows: x, y and tθ
_VIEW_LABELS = (
    *("xmin", "max", "scale", "dot"),
    *("ymin", "max", "scale", "dot"),
    *("tθmin", "max", "step"),
)
_VIEW_ROWS = (VIEW_FIELDS[:4], VIEW_FIELDS[4:8], VIEW_FIELDS[8:])
_LONE_X = re.compile(r"(?<![A-Za-z])x(?![A-Za-z])")  # the variable x, not in a name
_NUMBER_THEN_NAME = re.compile(r"(?<=[0-9])(?=[A-Za-z(])")  # where `3x` gets its `·`
_BRACKETED_POWER = re.compile(r"\^\(([0-9.]+|[A-Za-z])\)")  # a power of one number or letter
_VALUE_KEYS = frozenset("0123456789.−-")  # the keys that open Enter Value on the graph
_POINTER_ACTIONS = frozenset({"trace", "tangent", "normal"})  # a pointer the keys move
_CROSS = 6.0  # px: the pointer's half-width


def _cross(x: float, y: float) -> tuple[tuple[float, float], ...]:
    """The pointer's cross at (x, y), as two segments."""
    r = _CROSS
    return ((x - r, y - r), (x + r, y + r), (x - r, y + r), (x + r, y - r))


def _sentence(text: str) -> str:
    """A message with its first letter a capital and the rest as written; a first word with a
    capital in it already (a field's name, `xFact`), or a single letter (the variable x),
    stays as it is."""
    first = text.split(" ", 1)[0]
    keep = first != first.lower() or len(first) == 1 or first[1:2] == "-"  # x-value
    return text if keep else text[:1].upper() + text[1:]


def _view_text(value: float, *, theta: bool = False) -> str:
    """A View Window field: tθ as the device writes it, `6.2831853071796` (check 2, row I0)."""
    return f"{value:.14g}" if theta else window_text(value)


def _view_texts(window: Window, scales: Scales, theta: tuple[float, ...]) -> dict[str, str]:
    """View Window's fields for a window, its scales and tθ, by name (`VIEW_FIELDS`)."""
    x_dot, y_dot = zooms.dots(window)
    values = (
        *(window.x_min, window.x_max, scales.x, x_dot),
        *(window.y_min, window.y_max, scales.y, y_dot),
        *theta,
    )
    return {
        name: _view_text(value, theta=name.startswith("tθ"))
        for name, value in zip(VIEW_FIELDS, values, strict=True)
    }


def _view_window(
    values: dict[str, str], shown: dict[str, str]
) -> tuple[Window, Scales, tuple[float, float, float]]:
    """View Window's fields read: the window, its scales and tθ, or a ValueError naming the
    field that will not do. A dot changed with its max as `shown` sets the max."""
    labels = dict(zip(VIEW_FIELDS, _VIEW_LABELS, strict=True))

    def number(name: str) -> float:
        return _field_value(labels[name], values[name])

    def axis(row: tuple[str, ...], dots: int) -> tuple[float, float, float]:
        low, high, scale, dot = (number(name) for name in row)
        if values[row[3]] != shown[row[3]] and values[row[1]] == shown[row[1]]:
            high = low + dot * dots  # the dot was changed: it sets the max
        return low, high, scale

    x_min, x_max, x_scale = axis(_VIEW_ROWS[0], zooms.DOTS_ACROSS)
    y_min, y_max, y_scale = axis(_VIEW_ROWS[1], zooms.DOTS_DOWN)
    window = Window(x_min, x_max, y_min, y_max)
    t_min, t_max, t_step = (number(name) for name in _VIEW_ROWS[2])
    if not (t_min < t_max and t_step > 0):
        msg = "tθ needs min below max and a step more than 0"
        raise ValueError(msg)
    return window, Scales(x_scale, y_scale), (t_min, t_max, t_step)


def _field_value(name: str, text: str) -> float:
    """A dialog field's number (Table Input, G-Solve), or a message naming the field."""
    try:
        return parse_window_value(text)
    except ValueError as error:
        msg = f"{name} needs a number" if text.strip() else f"{name} is empty"
        raise ValueError(msg) from error


_LIVE_MIN_SCALE, _LIVE_MAX_SCALE = 0.05, 20.0  # how far one pinch can zoom
_LIVE_FRICTION = 1e-30  # a flick glides a few pixels at most: the graph is drawn where it stops
_WHEEL_STEP = 600  # wheel pixels for a zoom of e (as the Nspire's Graphs page)

_ANALYSIS_KEYS = {
    "Arrow Left": kb.LEFT,
    "Arrow Right": kb.RIGHT,
    "Arrow Up": kb.UP,
    "Arrow Down": kb.DOWN,
    "Escape": kb.ESC,
    "Enter": kb.EXE,
}


# A dialog on the screen: the device's keys (`kb` actions) and a computer's (`key_name`), as the
# shared dialog's key actions (`cassim.device.screen_form`)
_FORM_KEYS: dict[str, Action] = {
    kb.BACKSPACE: "backspace",
    kb.CLEAR: "clear",
    kb.LEFT: "left",
    kb.RIGHT: "right",
    kb.UP: "up",
    kb.DOWN: "down",
    kb.ESC: "escape",
}
_FORM_COMPUTER_KEYS: dict[str, Action] = {
    "Tab": "tab",
    "shift+Tab": "shift_tab",
    "Enter": "enter",
    "Escape": "escape",
    "Backspace": "backspace",
    "Delete": "delete",
    "ArrowLeft": "left",
    "ArrowRight": "right",
    "ArrowUp": "up",
    "ArrowDown": "down",
    "Home": "home",
    "End": "end",
    "ctrl+a": "select_all",
}
GRID_STRENGTH = 0.35  # of full colour: the grid lines'
DEFAULT = "Default"  # View Window's third button, after OK and Cancel (check 2, I0)


def _graph_colours(theme: Theme) -> dict[str, str]:
    """A scene's colours, with the curves in the ClassPad's order."""
    colours = scene_colours(theme)
    colours.update({f"curve{n}": getattr(theme, name) for n, name in enumerate(_CURVES, 1)})
    colours["curve6"], colours["curve7"] = theme.graph_cyan, theme.graph_yellow  # Line Color
    colours["screen"] = theme.screen  # the readout's strip
    # The grid is cyan as on the device (check 4, P13), but faint, so the graphs stand out (Simon,
    # 2026-12-31)
    colours[GRID_COLOUR] = ft.Colors.with_opacity(GRID_STRENGTH, theme.graph_cyan)
    colours[GRID_DOT_COLOUR] = theme.graph_cyan
    colours["sketch"] = theme.graph_green  # Sketch's ink, green as on the device
    colours["fixed"] = theme.graph_red  # a point Trace's EXE leaves (check 3, N3)
    colours["pointer"] = theme.graph_magenta  # the pointer's cross and Zoom Box's rectangle
    colours["chosen"] = theme.graph_yellow  # the graph G-Solve offers to pick (check 3, N4)
    return colours


def _label(choices: tuple[menus.Choice, ...], action: str) -> str:
    """The device's label for a menu action, which titles the dialog it opens."""
    return next(choice.label for choice in choices if choice.action == action)


@dataclasses.dataclass(frozen=True)
class Tool:
    """A toolbar button: its name (what a lesson taps, and Computer view's label), what it
    does (None: not built yet, greyed), and its picture: a Material icon or a short text."""

    label: str
    act: Callable[[], object] | None
    icon: ft.IconData | None = None
    text: str = ""
    extra: bool = False  # CASSim's own, not on the ClassPad (SDD-15 section 9.7)

    @property
    def tip(self) -> str:
        if self.extra:
            return f"{self.label}. {said('ClassPad')}"
        return self.label if self.act else f"{self.label} (not built yet)"


@dataclasses.dataclass
class Analysis:
    """Trace or a G-Solve item on the graph: which graph, its answers and the one shown, the
    second graph (Intersection), and what was given (Trace: the x; y-Cal: x; ∫dx: bounds)."""

    action: str  # "trace", "tangent", "normal", "pick", or a G-Solve item (`gsolve.ITEMS`)
    name: str  # the graph (for "pick", the one offered)
    found: list[gsolve.Found] = dataclasses.field(default_factory=list)
    index: int = 0
    other: str | None = None
    given: tuple[float, ...] = ()  # the pointer's x, or what was typed
    active: bool = True  # it has the cursor keys; once the editor has them it is only shown
    then: str = ""  # "pick": the G-Solve item waiting for its graphs
    chosen: tuple[str, ...] = ()  # "pick": the graphs picked so far
    lower: float | None = None  # ∫dx: the lower bound fixed with EXE
    edit: modify.Edit | None = None  # Modify: the formula as changed so far
    trial: Callable[[float], float] | None = None  # and its graph
    stops: tuple[float, ...] = ()  # ∫dx Root, ∫dx Intersection: where the pointer can go
    typed: bool = False  # the pointer went to a typed x: dashed lines to the axes


def mount(shell: Shell) -> ClassPadApp:
    return ClassPadApp(shell)
