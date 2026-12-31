"""The CASSim Scientific view: top bar, calculator and tutorial panel (SDD-14 section 5).

The calculator is drawn from the key table in `keys.py` and the screen model of `state.py`; this
module only draws them and passes keys on. It scales to the window, so the whole keypad fits on a
Chromebook screen, and the tutorial panel moves under the calculator when there is no room beside
it; in Handheld view on a phone the lessons are in the shared box that slides over the calculator
(`cassim.app.tutorials_panel.Frame`). Keys come from the mouse, touch or the computer keyboard
(`keys.COMPUTER`).
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
from functools import partial
from typing import TYPE_CHECKING

import flet as ft

from cassim import devices
from cassim.app import about, cutout, fold
from cassim.app import tutorials_panel as lesson_box
from cassim.app.appearance import (
    Appearance,
    AppearanceDialog,
    calculator_appearance_dialog,
)
from cassim.app.cassim_menu import (
    PLAIN_BAR,
    STANDARD_VIEWS,
    VIEW_SHORTCUTS,
    AppMenu,
    Item,
    Panel,
    cassim_sections,
    fill_cassim_menu,
    menu_bar_controls,
    menu_over,
)
from cassim.app.cutout import avoiding
from cassim.app.fit import Fitted, fits, reported
from cassim.app.kept import Kept
from cassim.app.keyboard import key_name
from cassim.app.panes import TITLE_HEIGHT, BoxedPane, PaneOptions
from cassim.app.saved import SavedDocuments
from cassim.app.shell import BrowserOffers
from cassim.app.shortcuts_dialog import show_shortcuts
from cassim.app.sizes import (
    COMPUTER,
    HANDHELD,
    POINTER_TARGET,
    TABLET,
    TOUCH_TARGET,
    VIEWS,
    dialog_width,
    is_landscape,
    is_phone,
    page_is_phone,
    repick_view,
    route_view,
    starting_view,
)
from cassim.app.system_bars import SteadyResize, steady
from cassim.app.theme import DEFAULT_THEME, INK_ON_DARK, INK_ON_LIGHT
from cassim.device.lessons import ALL_TOPICS, Mode, in_topic, topics_in
from cassim.devices.scientific import HELP_PAGE, examples, layouts
from cassim.devices.scientific import keys as k
from cassim.devices.scientific.examples import EXAMPLES, load_example
from cassim.devices.scientific.keylog import KeyLog, Press, face_of, name_of
from cassim.devices.scientific.layouts import LAYOUTS, LAYOUTS_BY_ID, Cell, Layout, LKey
from cassim.devices.scientific.state import DEVICE_ID, Display, DocumentFileError, ScientificState
from cassim.devices.scientific.tutorials import (
    SPEEDS,
    Lesson,
    TutorialMode,
    TutorialSession,
    expected_screens,
    lessons_for,
    wording,
)
from cassim.devices.scientific.ui.render import FALLBACK, FONT, FONTS, Renderer
from cassim.devices.scientific.ui.skins import SKINS, Skin, skin_for
from cassim.doc.library import CURRENT_KEY
from cassim.doc.serialize import OPEN_EXTENSIONS

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.app.shell import Shell
    from cassim.app.theme import Theme

AUTOSAVE_KEY = "autosave"
PREFS_KEY = "prefs"
BASE_WIDTH = 360.0  # the calculator at scale 1
SETTING_LINE = 1.3  # a settings screen's line height, in font sizes, when there is room
BAR_HEIGHT = 48.0
PANEL_WIDTH = 330.0
BODY_GAP = 20  # between the calculator and the tutorials beside it
# Computer view: the calculator in one column; in the next, a larger copy of its display above
# the key press history (and the tutorials, when they are on), as one window (owner, 2026-12-02)
SIDE_MIN = 360.0  # the least width the second column needs, else the tutorials wrap below
SIDE_WIDTH = 900.0  # the most the column takes until the splitter is dragged
SIDE_MAX = 1400.0
DISPLAY_HEIGHT = 300.0  # the panes' heights until the person drags them
HISTORY_HEIGHT = 260.0
TUTORIALS_MIN = 160.0
BIG_LCD_MAX = 2.4  # the larger display's most scale
LOG_KEY = 14.0  # a key's label in the key press history
MIN_SCALE = 0.7
MAX_SCALE = 1.3
# On a phone (`cassim.app.sizes`) the calculator fills the screen, its keys grow to use the
# height, and the tutorials start hidden.
PHONE_MAX_SCALE = 2.0
# A split (`cassim.app.fold`): the title and display on their own body at scale 1 (the title
# 18, a gap of 6, the display 112, the body's padding 28), and what they and their gaps take
# of `layout_height` (the title, display, the spacer of 4 and three gaps of 6)
FACE_HEIGHT = 18 + 6 + 112 + 28
DISPLAY_SHARE = 18 + 112 + 4 + 18
SPLIT_MARGIN = 4  # px round each part
SPLIT_FULL_BAR = 560.0  # the menu bar's width with every chip
PHONE_MIN_SCALE = 0.4  # a landscape phone: smaller keys rather than a calculator cut off
# Settings > Display beside the keys (Simon, 2026-12-16: "I'm not keen on having the screen next
# to the keypad (unless the foldable is very small and has little vertical height)"). In Tablet
# view, Automatic keeps the display above the keys unless that would make the digit keys
# shorter than `BESIDE_BELOW` px. Stacked digit keys measured (`stacked_key`, the six
# keypads): a phone on its side (915 by 412) 16 to 19 px; the 1100 by 390 half of a foldable in
# its laptop posture 15 to 17 px, an 884 by 532 half 22 to 25 px; a 540 by 800 half of a book
# 34 to 39 px; a 1100 by 800 or 1280 by 800 tablet 33 to 38 px. Beside, a phone on its side
# gets 25 px and the 1100 by 390 half 23 px (the fx-82).
AUTOMATIC, ALWAYS, NEVER = "automatic", "always", "never"
BESIDE_CHOICES = {AUTOMATIC: "Automatic", ALWAYS: "Always", NEVER: "Never"}
BESIDE_BELOW = 30.0
DIGIT_KEY = 34.0  # a digit key's height at scale 1, before a phone's stretch
BESIDE_KEYS_SHARE = 0.5  # the display beside the keys: the keys take at most this of the width
DIALOG_TEXT = 14  # a dialog's radio and switch labels
MAX_STRETCH = 1.8  # how much taller the keys may grow on a phone
SAVE_DELAY = 0.6
FLASH_TIME = 0.12
DEMO_STEP = 2.0  # seconds per key at 1×: slow enough to talk through
DEMO_NEW_STEP = 2.0  # extra seconds before a new step, to read its instruction
# The legends above a key, as in the design mockup: 8 px bold, inset 2 px from the key's edges.
LEGEND_SIZE = 8.0
LEGEND_MIN = 6.5
LEGEND_INSET = 2.0
LEGEND_GAP = 3.0
LEGEND_ADVANCE = 0.62  # a generous average character width of the legend font, in em
# Handheld view on a phone: the Tutorials box over the calculator (SDD-14 section 7) reaches
# down over the display, the keys round the D-pad and the rows of keys under them until it is
# `READABLE` px tall, one row at least and `MOST_ROWS` at most (Simon, 2026-12-17: "They might
# need to cover some of the keypad too by default"). At 400 px a step, its why, its expected
# screen and the buttons fit without scrolling: one row at 412 by 915 (410 px), two at 360 by
# 800 (one gave 352 px, and the expected screen scrolled); the digits always stay in view.
READABLE = 400.0
MOST_ROWS = 2
OVER_MARGIN = 4.0  # px between the box and the window's edge, as the calculator's
HANDHELD_BESIDE = 760.0  # px of window width from which Handheld view has the tutorials beside
# The button that shows the menu bar again while it is hidden: 6 px in from the window's top
# right corner, and a Material icon button takes 48 px with its tap target. The box over the
# calculator and its tab start below it, so it covers neither the tab's Next key nor the box's
# Hide button (2026-12-17 review)
RESTORE_INSET = 6.0
RESTORE_SIZE = 48.0  # the restore button with its tap target
RESTORE_FOOT = RESTORE_INSET + RESTORE_SIZE
TAB_RISE = 6.0  # px the tab over the calculator sits above the box's top (`_draw_box`)


def display_beside(choice: str, view: str, stacked_key: float) -> bool:
    """Whether the display goes beside the keys (Settings > Display beside the keys): only in
    Tablet view, which a foldable shows unless a view was picked; Always and Never as they
    say; Automatic when the digit keys, stacked under the display, would be shorter than
    `BESIDE_BELOW` px (`stacked_key`)."""
    if view != TABLET:
        return False
    if choice == ALWAYS:
        return True
    if choice == NEVER:
        return False
    return stacked_key < BESIDE_BELOW


def legend_font_size(shift: str, alpha: str, width: float, scale: float) -> float:
    """The legend text size that keeps both labels inside the key: the design size, shrunk only
    when the pair (ab/c⇔d/c and Y) would otherwise run past the key's edge."""
    room = width - 2 * LEGEND_INSET * scale - (LEGEND_GAP * scale if shift and alpha else 0)
    chars = len(shift) + len(alpha)
    if not chars:
        return LEGEND_SIZE * scale
    fitted = room / (chars * LEGEND_ADVANCE)
    return max(LEGEND_MIN * scale, min(LEGEND_SIZE * scale, fitted))


# Faces and legends whose input boxes are drawn as the calculator prints them (Simon's check,
# 2026-12-13): an exponent's or a root index's box small and raised (x■, 10■, e■, ■√□), and the
# mixed fraction's two boxes stacked over a bar after the whole-number box.
RAISED_BOX = {
    "x■": ("x", "■", ""),
    "10■": ("10", "■", ""),
    "e■": ("e", "■", ""),
    "■√□": ("", "■", "√□"),
}
MIXED_FRACTION = "■□/□"
BOX_SCALE = 0.6  # a raised or stacked box's size, of the text's


def boxed(
    value: str, make: Callable[[str, float], ft.Text], size: float, colour: str
) -> ft.Control | None:
    """`value` with its boxes drawn as printed, from `make(text, size)`, or None when it has
    none to draw."""
    small = size * BOX_SCALE
    if value in RAISED_BOX:
        before, box, after = RAISED_BOX[value]
        parts = [
            make(text, at) for text, at in ((before, size), (box, small), (after, size)) if text
        ]
        return ft.Row(
            list[ft.Control](parts),
            spacing=0,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
    if value == MIXED_FRACTION:
        bar = ft.Container(width=small, height=max(1.0, small / 8), bgcolor=colour)
        stacked = ft.Column(
            [make("□", small), bar, make("□", small)],
            spacing=0,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Row(
            [make("■", small), stacked],
            spacing=1,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
    return None


def ink_on(fill: str) -> str:
    """Near-black or white text, whichever reads better on `fill` (a #rrggbb colour)."""
    hex_ = fill.lstrip("#")[:6]
    if len(hex_) != 6:  # noqa: PLR2004
        return INK_ON_DARK
    r, g, b = (int(hex_[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return INK_ON_LIGHT if 0.299 * r + 0.587 * g + 0.114 * b > 0.55 else INK_ON_DARK  # noqa: PLR2004


def _safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError, AssertionError):
        control.update()


def _shortcut_names() -> dict[str, str]:
    """For tooltips: the keyboard key that presses each keypad key on its own."""
    found: dict[str, str] = {}
    for name, binding in k.COMPUTER.items():
        presses = k.sequence(binding)
        if len(presses) == 1 and presses[0] not in found:
            found[presses[0]] = name.replace("ctrl+", "Ctrl+")
    return found


SHORTCUTS = _shortcut_names()


class Followed:
    """A lesson in progress as the shared Tutorials box follows it (`lesson_box.Followed`): its
    step, whether it is finished, and its mode."""

    def __init__(self, session: TutorialSession) -> None:
        self.session = session

    @property
    def step(self) -> int:
        return self.session.step_index

    @property
    def finished(self) -> bool:
        return self.session.is_complete

    @property
    def mode(self) -> Mode:
        return Mode(self.session.mode)


class ScientificApp:
    """The mounted CASSim Scientific app."""

    keylog_drawn: tuple[object, ...] | None = None  # what the key press history shows now

    reported: tuple[object, ...] = ()  # what the page last reported (`on_bridge`)
    steady: SteadyResize | None = None  # the page's resize handler (`start`)

    debug = False  # `#/scientific/debug` prints what shows, for the end-to-end tests
    debug_line = ""

    def __init__(self, shell: Shell) -> None:
        self.shell = shell
        self.page = shell.page
        self.state = ScientificState()
        # the shared theme, or one the Appearance dialog previews (a test's shell may have none)
        self.appearance: Appearance = getattr(shell, "appearance", None) or Appearance()
        self.scale = 1.0
        self.menu_visible = True
        self.badge_clear = 0.0  # how far the badge's label keeps left of the restore button
        self.badge_room = ft.Container()
        self.panel_open = True
        # Computer, Tablet or Handheld (SDD-15 section 8.1); a phone follows its orientation,
        # and elsewhere the size picks until a view is chosen; Settings > Start in is kept
        self.view = COMPUTER
        self.view_chosen = False
        self.start_view: str | None = None
        self.beside_choice = AUTOMATIC  # Settings > Display beside the keys
        self.landscape: bool | None = None  # the window's shape at the last resize
        self.stretch = 1.0  # the keys' height over their width's, above 1 on a tall phone
        self.doc_name = "Untitled"
        self.saved = SavedDocuments(
            self.page,
            shell,
            dump=self._dump,
            load=self._load_saved,
            changed=self._saved_changed,
            said=lambda text: shell.notice("Saved", text),
            noun="calculation",
        )
        self.key_controls: dict[str, ft.Container] = {}
        self.legend_controls: dict[str, ft.Text] = {}  # each key's SHIFT legend, by key id
        self.extra_table = False  # CASSim's TABLE mode for the fx-82 and SX-II (decision 0041)
        self.hyp_names = True  # the trig keys read sinh, cosh, tanh while hyp waits (FR-FX-UI-008)
        self.standard_errors = False  # descriptive error messages by default (Simon, 2026-12-13)
        self.completed: set[str] = set()
        self.speed = 1.0
        self.session: TutorialSession | None = None  # a lesson in progress
        self.lesson_index = 0
        self.tutorial_topic = ""  # the topic the lesson list shows; "" for All topics
        self.tutorial_mode: TutorialMode = "guide"
        self.saved_before_lesson: dict[str, object] | None = None
        self.demo_run = 0  # bumped to stop a Show me playback
        self.save_pending = False
        self.feedback = ""
        self.feedback_ok = True
        self.layout: Layout = layouts.DEFAULT  # the calculator chosen in Appearance
        self.shown_layout: Layout = layouts.DEFAULT  # the keypad drawn (a lesson may differ)
        self.pending: list[str] = []  # SHIFT or ALPHA pressed, waiting for the next key
        self.pressed_faces: list[str] = []  # the keys a lesson has seen, as labelled
        self.keylog = KeyLog()  # every key pressed, for the history in Computer view
        self.kept_log: Kept[ft.Control] = Kept()  # the history, as last drawn
        self.kept_chooser: Kept[ft.Control] = Kept()  # the tutorials, with no lesson on
        self.side_shown = False  # Computer view's second column: the larger display, the history
        self.big_scale = 1.0
        # the second column's panes: shown or hidden (saved, as other panels are), collapsed (for
        # this session), and the column's width once dragged (saved, as column splits are)
        self.display_open = True
        self.keylog_open = True
        self.tutorials_collapsed = False
        self.side_width: float | None = None
        self.prefs_pending = False
        self._build()

    @property
    def skin(self) -> Skin:
        return skin_for(self.appearance)

    @property
    def theme(self) -> Theme:
        return self.appearance.theme

    # ------------------------------------------------------------------------------------------
    # building
    # ------------------------------------------------------------------------------------------

    def _build(self) -> None:
        self.cassim_menu = ft.SubmenuButton(content="CASSim")
        self.refresh_cassim_menu()
        self.doc_menu = ft.SubmenuButton(
            content="Doc",
            controls=[  # the shared sections (SDD-15 section 9.4)
                ft.MenuItemButton(content="New", on_click=lambda _: self.new_calculation()),
                ft.MenuItemButton(content="Open…", on_click=self.open_saved),
                ft.MenuItemButton(content="Save", on_click=self.save),
                ft.MenuItemButton(content="Save as…", on_click=self.save_as),
                ft.Divider(height=1, thickness=1),
                ft.MenuItemButton(content="Import file…", on_click=self.import_file),
                ft.MenuItemButton(content="Export file…", on_click=self.export_file),
                ft.MenuItemButton(content="Share link…", on_click=lambda _: self.open_share_link()),
                ft.Divider(height=1, thickness=1),
                ft.SubmenuButton(
                    content="Examples",
                    controls=[
                        ft.MenuItemButton(
                            content=title, on_click=lambda _, i=index: self.load_example(i)
                        )
                        for index, (title, _) in enumerate(EXAMPLES)
                    ],
                ),
                ft.Divider(height=1, thickness=1),
                ft.MenuItemButton(content="Reset all…", on_click=lambda _: self.confirm_reset()),
            ],
        )
        self.open_menus: set[str] = set()  # the keyboard drives an open menu, not the keypad
        for menu in (self.cassim_menu, self.doc_menu, *self.doc_menu.controls):
            if isinstance(menu, ft.SubmenuButton):
                name = str(menu.content)
                menu.on_open = lambda _, name=name: self.open_menus.add(name)
                menu.on_close = lambda _, name=name: self.open_menus.discard(name)
        # The calculator whose keys show: a menu of them all in the bar, and the same menu in
        # the title on the calculator, which also has the CASSim menu (Simon, 2026-12-04: with
        # six calculators, stepping through them one click at a time was slow)
        self.model_label = ft.Text("fx-82", size=12, weight=ft.FontWeight.W_600)
        self.model_icon = ft.Icon(ft.Icons.ARROW_DROP_DOWN, size=16)
        self.model_menu = ft.SubmenuButton(
            content=ft.Row([self.model_label, self.model_icon], spacing=2, tight=True),
            tooltip="Calculator keys: choose a calculator",
        )
        self.model_menu.on_open = lambda _: self.open_menus.add("calculators")
        self.model_menu.on_close = lambda _: self.open_menus.discard("calculators")
        # In the title their buttons are the title's own plain text (`menu_over`): menus Back
        # can close, as it closes the bar's (SDD-15 section 8.5)
        self._model_menus_for: tuple[str, object] | None = None
        self.badge_cassim = ft.SubmenuButton(tooltip="The CASSim menu")
        # ⓘ beside the calculator's name while a terse menu is open: a plain-English note on
        # its choices, in CASSim's notice dialog (Simon, 2026-12-13; `menu_hints`)
        self.hint_text, self.hint_button = self._hint_flag()
        self.badge_model = ft.SubmenuButton(tooltip="Calculator keys: choose a calculator")
        for badge in (self.badge_cassim, self.badge_model):
            # A menu opens at once, as the bar's do (a popup's animation over the calculator's
            # keys was slow and jerky: Simon, 2026-12-04)
            name = f"badge {id(badge)}"
            badge.on_open = lambda _, name=name: self.open_menus.add(name)
            badge.on_close = lambda _, name=name: self.open_menus.discard(name)
        self.refresh_cassim_menu()
        self.mode_chip = self._chip("COMP", "Calculation mode: click for the MODE menu (Ctrl+M)")
        self.mode_chip.on_click = lambda _: self.on_key(k.MODE)
        self.angle_chip = self._chip("Deg", "Angle unit: click to change")
        self.angle_chip.on_click = lambda _: self.cycle_angle()
        self.io_chip = self._chip(
            "Math", "Natural display (Math) or linear (Line): click to change"
        )
        self.io_chip.on_click = lambda _: self.toggle_io()
        self.panel_button = ft.TextButton(
            "Tutorials",
            icon=ft.Icons.SCHOOL_OUTLINED,
            on_click=lambda _: self.toggle_panel(),
            tooltip="Show or hide the tutorials",
        )
        self.hide_button = ft.IconButton(
            icon=ft.Icons.FULLSCREEN,
            tooltip="Hide the menu bar for presenting (Esc brings it back)",
            on_click=lambda _: self.toggle_menu_bar(),
        )
        self.top_bar = ft.Container(
            ft.Row(
                [
                    ft.MenuBar(controls=[self.cassim_menu, self.doc_menu]),
                    ft.MenuBar(controls=[self.model_menu], style=PLAIN_BAR),
                    *(
                        self._tap_area(chip)
                        for chip in (self.mode_chip, self.angle_chip, self.io_chip)
                    ),
                    ft.Container(expand=True),
                    self.panel_button,
                    self.hide_button,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=10),
            height=BAR_HEIGHT,
        )
        self.restore_button = ft.Container(
            ft.IconButton(
                icon=ft.Icons.FULLSCREEN_EXIT,
                tooltip="Show the menu bar (Esc)",
                on_click=lambda _: self.toggle_menu_bar(),
            ),
            top=RESTORE_INSET,
            right=RESTORE_INSET,
            visible=False,
        )
        self.calculator = ft.Container()
        # Scale instead of rebuild (SDD-15 section 8.6): the calculator as laid out, in a box
        # that scales it, and whether the page's own resize is being fitted (only that may
        # scale) and was (`fitted`: nothing was built again)
        self.calculator_box = Fitted(self.calculator, BASE_WIDTH, self.layout_height())
        self.page_resize = self.fitted = False
        self.panel = ft.Container(width=PANEL_WIDTH)
        # In Computer view's column the Tutorials box resizes by a corner grip, as the Display
        # and Key press history panes do (Simon, 2026-12-04); a lesson longer than it scrolls.
        # None: it fills the column down to the calculator's foot until the grip is dragged, and
        # a double click on the grip goes back to that (Simon, 2026-12-12)
        self.tutorials_height: float | None = None
        self.tutorials_grip_icon = ft.Icon(ft.Icons.DRAG_HANDLE, size=15)
        self.tutorials_grip = ft.GestureDetector(
            ft.Container(
                self.tutorials_grip_icon,
                width=TOUCH_TARGET,
                height=POINTER_TARGET,
                alignment=ft.Alignment.BOTTOM_RIGHT,
                tooltip="Resize Tutorials (double-click to fill the column)",
            ),
            mouse_cursor=ft.MouseCursor.RESIZE_UP_DOWN,
            on_vertical_drag_update=self._resize_tutorials,
            on_double_tap=lambda _: self.fill_tutorials(),
            right=0,
            bottom=0,
        )
        # Computer view's second column: boxed panes that collapse, resize by their corner grip
        # and hide with ✕ or the CASSim menu; the splitter beside them sets the column's width
        self.big_lcd = ft.Container()  # the display again, larger
        self.display_pane = BoxedPane(
            "Display",
            ft.Container(self.big_lcd, alignment=ft.Alignment.TOP_CENTER),
            PaneOptions(
                height=DISPLAY_HEIGHT,
                minimum=120,
                maximum=900,
                on_change=self._side_resized,
                on_close=lambda: self.toggle_side_pane("display"),
            ),
        )
        # the scroll bar shows when the lines overflow, as on every other scrolling pane
        self.log_lines = ft.ListView(
            spacing=10, auto_scroll=True, expand=True, scroll=ft.ScrollMode.AUTO
        )
        self.keylog_pane = BoxedPane(
            "Key press history",
            ft.Container(self.log_lines, padding=ft.Padding.symmetric(horizontal=8)),
            PaneOptions(
                height=HISTORY_HEIGHT,
                minimum=120,
                maximum=1200,
                on_change=self._side_resized,
                on_close=lambda: self.toggle_side_pane("keylog"),
                title_controls=[
                    ft.IconButton(
                        icon=ft.Icons.CONTENT_COPY,
                        icon_size=16,
                        tooltip="Copy the key press history",
                        on_click=lambda _: self.copy_keylog(),
                    ),
                    ft.TextButton("Clear", on_click=lambda _: self.clear_keylog()),
                ],
            ),
        )
        self.splitter_bar = ft.Container(width=4, height=80, border_radius=2)
        self.splitter_area = ft.Container(
            self.splitter_bar,
            width=POINTER_TARGET,  # a 40 px target, the full height of the column (SDD-15 8.3)
            alignment=ft.Alignment.CENTER,
            tooltip="Drag to resize the columns",
        )
        self.splitter = ft.GestureDetector(
            self.splitter_area,
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            on_horizontal_drag_update=self._drag_split,
        )
        self.side = ft.Column(
            [self.display_pane.container, self.keylog_pane.container, self.panel],
            spacing=12,
            tight=True,
        )
        self.body = ft.Row(
            [self.calculator_box.control, self.panel],
            wrap=True,
            spacing=BODY_GAP,
            run_spacing=16,
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        self.body_frame = ft.Container(self.body, padding=12)
        self.content = ft.Column(
            [self.body_frame],
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self._build_root()

    def _build_root(self) -> None:
        """The page: the bar above the calculator, in the whole room or in one segment of a
        foldable (`area`), the Tutorials box in the other (`aside`) when there is one."""
        # The display beside the keys (`_fit_beside`): the title and display in a box of their
        # own, scaled to their column; the keys in `calculator_box`; the two on one body
        self.display_face = ft.Container()
        self.display_box = Fitted(self.display_face, BASE_WIDTH, FACE_HEIGHT)
        self.beside = False  # the last layout put the display beside the keys
        self.built_beside = False  # the calculator was built in two parts
        self.split_said = ""  # the last `CASSIM: SPLIT` line printed
        # Where the calculator goes, in the room the safe area leaves: all of it, or one
        # segment of a foldable (`in_segment`), the other (`aside`) for the Tutorials box
        self.area: fold.Rect = (0.0, 0.0, 1.0, 1.0)
        self.aside: fold.Rect | None = None
        self.in_segment = False
        self.laid_area: tuple[object, ...] = ()  # what the last layout was built for
        # Handheld view on a phone: the lessons in the shared box that slides over the
        # calculator, tucks to a tab at its right edge when a key is pressed and comes back
        # from the tab, as Noether's and Cauchy's do (SDD-14 section 7); `panel` elsewhere
        self.lesson_box = lesson_box.Frame(on_resized=lambda: None)
        self.over = False  # the last layout put the lessons in `lesson_box`
        self.followed: Followed | None = None  # the lesson as the box follows it
        self.main_column = ft.Column([self.top_bar, self.content], expand=True, spacing=0)
        self.main_frame = ft.Container(self.main_column, left=0, top=0, right=0, bottom=0)
        self.aside_frame = ft.Container(visible=False, padding=SPLIT_MARGIN)
        self.root = ft.Container(
            ft.Stack(
                [
                    self.main_frame,
                    self.aside_frame,
                    self.lesson_box.box,
                    self.lesson_box.tab,
                    self.restore_button,
                ],
                expand=True,
            ),
            expand=True,
        )

    @staticmethod
    def _tap_area(chip: ft.Container) -> ft.Container:
        """A chip drawn small, taking taps over the bar's full height (SDD-15 section 8.3:
        48 px by touch). A tap anywhere in it is a tap on the chip."""
        return ft.Container(
            chip,
            height=BAR_HEIGHT,
            alignment=ft.Alignment.CENTER,
            on_click=chip.on_click,  # set before the bar is built
            ink=False,  # not focusable either
        )

    def _chip(self, text: str, tooltip: str) -> ft.Container:
        return ft.Container(
            ft.Text(text, size=12, weight=ft.FontWeight.W_600),
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=6,
            tooltip=tooltip,
            ink=False,  # not focusable: Tab and Enter must not land on it
        )

    # ---- the calculator ----

    def _build_calculator(self) -> None:
        s = self.scale
        skin = self.skin
        layout = self.shown_layout
        self.key_controls = {}
        self.legend_controls = {}
        inner = (BASE_WIDTH - 28) * s
        apart = self.beside  # the display in its own column: never stretched
        self.built_beside = apart
        self.lcd = ft.Container(
            height=112 * s * (1 if apart else 1 + (self.stretch - 1) / 2),
            bgcolor=skin.lcd,
            border_radius=8 * s,
            border=ft.Border.all(3 * s, skin.lcd_edge),
            padding=ft.Padding.symmetric(horizontal=8 * s, vertical=4 * s),
            width=inner,
        )
        rows: list[ft.Control] = [self._top_block(inner)]
        rows.extend(self._key_row(row, inner) for row in layout.rows)
        subtitle = "TWO-LINE DISPLAY" if layout.linear else "NATURAL DISPLAY"
        self.badge_room = ft.Container(
            ft.Row(
                [
                    self.hint_button,
                    ft.Text(subtitle, size=9 * s, weight=ft.FontWeight.W_600, color=skin.badge_sub),
                ],
                spacing=2 * s,
                tight=True,
            ),
            padding=ft.Padding.only(right=self.badge_clear),
        )

        def title(text: str) -> ft.Text:
            return ft.Text(text, size=13 * s, weight=ft.FontWeight.BOLD, color=skin.badge)

        # It reads as plain text, "CASSim Scientific (fx-82)": CASSim is the CASSim menu and
        # the name in brackets the menu of calculators
        self.badge_cassim_face = title("CASSim")
        self.badge_model_face = title(layout.series)
        badge = ft.Row(
            [
                ft.Row(
                    [
                        menu_over(self.badge_cassim_face, self.badge_cassim),
                        title(" Scientific ("),
                        menu_over(self.badge_model_face, self.badge_model),
                        title(")"),
                    ],
                    spacing=0,
                    tight=True,
                ),
                self.badge_room,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=0,  # Flet's own 10 px does not scale with the calculator
            width=inner,
        )
        self.calculator.content = ft.Column(
            [badge, self.lcd, ft.Container(height=4 * s), *rows],
            spacing=6 * s,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.calculator.width = BASE_WIDTH * s
        self.calculator_box.laid_out(BASE_WIDTH * s, self.calculator_height(s, self.stretch))
        self.calculator.padding = 14 * s
        self.calculator.bgcolor = skin.chassis
        self.calculator.border_radius = 22 * s
        self.calculator.border = ft.Border.all(1.5, skin.chassis_edge)
        self.calculator.shadow = ft.BoxShadow(
            spread_radius=1,
            blur_radius=14,
            color=ft.Colors.with_opacity(0.4, self.appearance.theme.shadow),
        )
        if self.in_segment:
            self.calculator.shadow = None  # a shadow would reach into the fold
        if apart:  # the title and display in a column of their own, beside the keys
            self.calculator.shadow = None
            face = self.display_face
            face.content = ft.Column(
                [badge, self.lcd],
                spacing=6 * s,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
            face.width, face.padding = self.calculator.width, self.calculator.padding
            for part in (face, self.calculator):  # the two are drawn on one body
                part.bgcolor = part.border = part.border_radius = None
            self.display_box.laid_out(BASE_WIDTH * s, FACE_HEIGHT * s)
            self.calculator.content = ft.Column(
                rows,
                spacing=6 * s,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
            self.calculator_box.laid_out(BASE_WIDTH * s, self.keys_height(s, self.stretch))

    def _colours(self, key: LKey) -> tuple[str, str]:  # noqa: PLR0911
        skin = self.skin
        match key.style:
            case "num":
                return skin.num
            case "nav":
                return skin.nav
            case "del":
                return skin.delete
            case "ac":
                return skin.clear
            case "eq":
                return skin.equals
            case "mod_shift":
                return (skin.fn[0], self._legend_colours()[0] if self._dark() else skin.shift_key)
            case "mod_alpha":
                return (skin.fn[0], self._legend_colours()[1] if self._dark() else skin.alpha_key)
        return skin.fn

    def _dark(self) -> bool:
        return self.appearance.theme_name != "Light"

    def _legend_colours(self) -> tuple[str, str]:
        """SHIFT's and ALPHA's legend colours: the layout's own on a dark body, else the theme's."""
        layout = self.shown_layout
        skin = self.skin
        if self._dark() and layout.shift_colour:
            return layout.shift_colour, layout.alpha_colour or skin.alpha
        return skin.shift, skin.alpha

    def _key(self, key: LKey, w: float, h: float, *, legends: bool = True) -> ft.Control:
        s = self.scale
        skin = self.skin
        layout = self.shown_layout
        fill, text = self._colours(key)
        shortcut = SHORTCUTS.get(key.plain[0]) if len(key.plain) == 1 else None
        tip = key.spoken + (f" (keyboard: {shortcut})" if shortcut else "")
        tip += "".join(
            f"\n{layer}: {label}"
            for layer, label in (
                (layout.shift_name, key.shift_label),
                (layout.alpha_name, key.alpha_label),
            )
            if label
        )

        def label(value: str, size: float, *, italic: bool = False) -> ft.Text:
            return ft.Text(
                value,
                size=size * s,
                weight=ft.FontWeight.W_600,
                color=text,
                no_wrap=True,
                italic=italic,
                font_family=FONT if key.style in ("num", "eq") else None,
                style=ft.TextStyle(font_family_fallback=FALLBACK, height=1.0 if italic else None),
            )

        marks = key.face.split()
        if key.id == "VAR" and len(marks) == 3:  # noqa: PLR2004
            # The TI key: x with yzt raised and abc lowered beside it, as it is printed
            small = [
                ft.Text(m, size=8 * s, weight=ft.FontWeight.W_600, color=text) for m in marks[1:]
            ]
            for mark in small:
                mark.style = ft.TextStyle(height=1.0)
            drawn: ft.Control = ft.Row(
                [label(marks[0], 16, italic=True), ft.Column([*small], spacing=0, tight=True)],
                spacing=1.5 * s,
                tight=True,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        else:
            face_size = 12 if len(key.face) > 3 else 14  # noqa: PLR2004
            drawn = boxed(key.face, label, face_size, text) or label(key.face, face_size)
        face = ft.Container(
            drawn,
            width=w,
            height=h,
            alignment=ft.Alignment.CENTER,
            bgcolor=fill,
            border_radius=7 * s,
            border=ft.Border.all(1, skin.key_edge),
            on_click=lambda _, pressed=key: self.on_layout_key(pressed),
            ink=False,  # not focusable: Tab and Enter must not land on it
            tooltip=tip,
        )
        self.key_controls[key.id] = face
        spoken = ft.Semantics(content=face, label=key.spoken, button=True)
        if not legends:
            return spoken
        shift_colour, alpha_colour = self._legend_colours()
        # As in the design mockup: SHIFT's legend at the key's left and ALPHA's at its right (a
        # lone legend at the left), inset from the edges, bold, and clipped there so nothing runs
        # into the next key.
        size = legend_font_size(key.shift_label, key.alpha_label, w, s)

        def legend_text(value: str, colour: str) -> ft.Control:
            def make(part: str, at: float) -> ft.Text:
                return ft.Text(
                    part,
                    size=at,
                    color=colour,
                    weight=ft.FontWeight.BOLD,
                    no_wrap=True,
                    style=ft.TextStyle(
                        font_family_fallback=FALLBACK, height=1.0 if at < size else None
                    ),
                )

            return boxed(value, make, size, colour) or make(value, size)

        texts = [
            legend_text(value, colour)
            for value, colour in (
                ((key.shift_label, shift_colour), (key.alpha_label, alpha_colour))
                if key.shift_label
                else ((key.alpha_label, alpha_colour), ("", shift_colour))
            )
        ]
        if key.shift_label and isinstance(texts[0], ft.Text):
            self.legend_controls[key.id] = texts[0]
        legend = ft.Container(
            ft.Row(
                list[ft.Control](texts),
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                spacing=LEGEND_GAP * s,
                vertical_alignment=ft.CrossAxisAlignment.END,
            ),
            width=w,
            height=12 * s,
            padding=ft.Padding.symmetric(horizontal=LEGEND_INSET * s),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            alignment=ft.Alignment.BOTTOM_LEFT,
        )
        return ft.Column([legend, spoken], spacing=1 * s, tight=True)

    def _cells(self, cells: tuple[Cell, ...], width: float, height: float) -> ft.Row:
        """A row of keys sharing `width`; a key may span columns, and None leaves a gap."""
        s = self.scale
        gap = 5 * s
        units = sum(cell.span if cell is not None else 1 for cell in cells)
        unit = (width - gap * (units - 1)) / units
        controls: list[ft.Control] = []
        for cell in cells:
            if cell is None:
                controls.append(ft.Container(width=unit))
                continue
            w = unit * cell.span + gap * (cell.span - 1)
            controls.append(self._key(cell, w, height))
        return ft.Row(controls, spacing=gap, width=width, tight=True)

    def _key_row(self, row: tuple[Cell, ...], inner: float) -> ft.Row:
        return self._cells(row, inner, 34 * self.scale * self.stretch)

    def _dpad(self) -> ft.Column:
        s = self.scale
        nav_w, nav_h = 40 * s, 24 * s * self.stretch
        up, left, right, down = layouts.DPAD_KEYS
        return ft.Column(
            [
                self._key(up, nav_w, nav_h, legends=False),
                ft.Row(
                    [
                        self._key(left, nav_w, nav_h, legends=False),
                        ft.Container(width=14 * s),
                        self._key(right, nav_w, nav_h, legends=False),
                    ],
                    spacing=2 * s,
                    tight=True,
                ),
                self._key(down, nav_w, nav_h, legends=False),
            ],
            spacing=2 * s,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _top_block(self, inner: float) -> ft.Row:
        """The keys beside the D-pad: either side of it, or all to its left."""
        s = self.scale
        layout = self.shown_layout
        h = 30 * s * self.stretch
        dpad_w = 100 * s
        gap = 6 * s
        if layout.dpad == "right":
            side = inner - dpad_w - gap
            block = ft.Column(
                [self._cells(row, side, h) for row in layout.top], spacing=6 * s, tight=True
            )
            return ft.Row(
                [block, self._dpad()],
                width=inner,
                spacing=0,  # a row's own 10 px does not shrink with the keys
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        side = (inner - dpad_w) / 2 - gap
        left_rows, right_rows = [], []
        for row in layout.top:
            half = len(row) // 2
            left_rows.append(self._cells(row[:half], side, h))
            right_rows.append(self._cells(row[half:], side, h))
        return ft.Row(
            [
                ft.Column(left_rows, spacing=6 * s, tight=True),
                self._dpad(),
                ft.Column(right_rows, spacing=6 * s, tight=True),
            ],
            width=inner,
            spacing=0,  # a row's own 10 px does not shrink: the right keys were cut off
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def key_height(self) -> float:
        """The part of `layout_height` that is key faces (what grows on a tall phone)."""
        layout = self.shown_layout
        return len(layout.rows) * 34.0 + max(len(layout.top) * 30.0, 72.0) + 56.0

    def calculator_height(self, scale: float, stretch: float) -> float:
        """The calculator's height in px at `scale`, its keys taller by `stretch`."""
        return (self.layout_height() + (stretch - 1) * self.key_height()) * scale

    def keys_height(self, scale: float, stretch: float) -> float:
        """The keys alone in px at `scale`, taller by `stretch` (a split: `cassim.app.fold`):
        the calculator less its title, display and the gaps round them."""
        faces = self.key_height() - 56  # the display's share of the stretch is not here
        return (self.layout_height() - DISPLAY_SHARE + (stretch - 1) * faces) * scale

    def layout_height(self) -> float:
        """The calculator's height at scale 1 for the shown layout."""
        layout = self.shown_layout
        top = max(len(layout.top) * 49.0 - 6, 76.0)
        rows = len(layout.rows) * 47.0
        gaps = 6.0 * (3 + len(layout.rows))
        return 18 + 112 + 4 + top + rows + gaps + 28

    # ---- the screen ----

    def _draw_lcd(self) -> None:
        """The display, and in Computer view its larger copy beside the calculator."""
        self._paint_lcd(self.lcd, self.scale)
        if self.side_shown and self.display_open and not self.display_pane.collapsed:
            self._paint_lcd(self.big_lcd, self.big_scale)

    def _hint_flag(self) -> tuple[ft.Text, ft.Container]:
        """The ⓘ of a terse menu: text-sized, like the title's own menus, so the title does not
        grow when it shows, and in the calculator's SHIFT (2nd) colour, so it stands out but fits
        in (Simon, 2026-12-13)."""
        text = ft.Text("ⓘ", weight=ft.FontWeight.BOLD)
        flag = ft.Container(
            text,
            tooltip="What these choices mean",
            visible=False,
            on_click=lambda _: self.show_menu_hint(),
        )
        return text, flag

    def show_menu_hint(self) -> None:
        """The ⓘ: the open menu's note, in a dialog."""
        note = self.state.menu_hint()
        if note is not None:
            self.shell.notice(*note)

    def _paint_lcd(self, lcd: ft.Container, s: float) -> None:
        skin = self.skin
        state = self.state
        if lcd is self.lcd:
            # Not while the Tutorials box is over the calculator: its tab sits on the title's
            # right end, and a short tab ("Tutorials", "Lesson complete") left the ⓘ peeking out
            # beside it (Roadmap 0.4.2)
            covered = self.over and self.panel_open
            showing = state.menu_hint() is not None and not covered
            self.hint_text.size = 13 * s  # the title's size
            self.hint_text.color = self._legend_colours()[0]
            self.hint_text.style = ft.TextStyle(height=1.0)
            self.hint_button.padding = ft.Padding.symmetric(horizontal=3 * s)
            if self.hint_button.visible != showing:
                self.hint_button.visible = showing
                _safe_update(self.hint_button)
        shown = state.display()
        lit = state.annunciators()
        ink = skin.lcd_text
        width = (BASE_WIDTH - 28) * s - 22 * s
        renderer = Renderer(ink, ink)
        ann_names = (
            "S", "A", "M", "STO", "RCL", "hyp", "K", "STAT", "D", "R", "G", "FIX", "SCI", "ENG",
            "Math", "Disp",
        )  # fmt: skip
        marks = {"S": self.shown_layout.shift_mark, "A": self.shown_layout.alpha_mark}
        if self.shown_layout.dialect in ("sharp", "ti"):
            marks["hyp"] = "HYP"  # the EL-531 and TI-30XS spell it so (checks 2, D8; 3, E12)
        annunciators = ft.Row(
            [
                ft.Text(
                    marks.get(name, name),
                    size=9 * s,
                    weight=ft.FontWeight.BOLD,
                    color=ink if lit.get(name) else skin.lcd_dim,
                )
                for name in ann_names
                if name not in ("K", "D", "R", "G", "ENG", "Disp") or lit.get(name)
            ]
            + [
                ft.Container(expand=True),
                # a calculation typed on another model, as ▲ shows it (Simon, 2026-12-13)
                ft.Text(state.entry_model(), size=8 * s, italic=True, color=skin.lcd_dim),
                ft.Text("▲", size=9 * s, color=ink if lit["▲"] else skin.lcd_dim),
                ft.Text("▼", size=9 * s, color=ink if lit["▼"] else skin.lcd_dim),
            ],
            spacing=5 * s,
            height=12 * s,
        )
        body: ft.Control
        if shown.kind == "off":
            lcd.bgcolor = skin.lcd_dim
            lcd.content = None
            _safe_update(lcd)
            return
        lcd.bgcolor = skin.lcd
        if shown.kind == "menu":
            # the body's height: the display's, less its padding, edge and annunciators
            room = float(lcd.height or 112 * s) - 28 * s
            body = self._menu_body(shown, ink, room)
        elif shown.kind == "grid":
            body = self._grid_body(shown, renderer, width)
        elif shown.kind == "message":
            body = ft.Column(
                [
                    ft.Text(shown.title, size=15 * s, color=ink, font_family=FONT),
                    ft.Text(shown.footer, size=11 * s, color=ink, font_family=FONT),
                ],
                spacing=6 * s,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                expand=True,
            )
        else:
            title = (
                [ft.Text(shown.title, size=11 * s, color=ink, font_family=FONT)]
                if shown.title
                else []
            )
            body = ft.Column(
                [
                    *title,
                    ft.Container(
                        renderer.line(shown.input, 17 * s, width),
                        expand=True,
                        alignment=ft.Alignment.TOP_LEFT,
                    ),
                    ft.Container(
                        renderer.line(shown.result, 22 * s, width, keep="shrink"),
                        alignment=ft.Alignment.BOTTOM_RIGHT,
                    ),
                ],
                spacing=0,
                expand=True,
            )
        # SETUP CONT: the characters fade as the contrast is lowered (the default is the darkest
        # the theme draws, so raising it above 0 changes nothing)
        opacity = 1.0 + 0.1 * min(0, self.state.contrast)
        lcd.content = ft.Column([annunciators, body], spacing=2 * s, expand=True, opacity=opacity)
        _safe_update(lcd)

    def _menu_body(self, shown: Display, ink: str, room: float = 0.0) -> ft.Control:
        """A menu's options, in two columns when there are more than four; a settings screen's
        rows one to a line, closer together when there are many (the TI-34's six rows: in two
        columns "[CLASSIC] MATHPRINT" wrapped in its half of the display, Simon 2026-12-18)."""
        s = self.scale
        options = list(shown.options)
        split = len(options) > 4 and not shown.setting_rows  # noqa: PLR2004
        half = (len(options) + 1) // 2 if split else len(options)
        columns = [options[:half], options[half:]] if split else [options]
        size = (12 if len(options) > 6 else 13) * s  # noqa: PLR2004
        lines = len(options) + (1 if shown.title else 0)
        style = None
        if shown.setting_rows and room > 0:
            style = ft.TextStyle(height=max(1.0, min(SETTING_LINE, room / (lines * size))))
        title = (
            [ft.Text(shown.title, size=12 * s, color=ink, font_family=FONT, style=style)]
            if shown.title
            else []
        )
        return ft.Column(
            [
                *title,
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(o, size=size, color=ink, font_family=FONT, style=style)
                                for o in column
                            ],
                            spacing=0,
                            expand=True,
                        )
                        for column in columns
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    expand=True,
                ),
            ],
            spacing=2 * s,
            expand=True,
        )

    def _grid_body(self, shown: Display, renderer: Renderer, width: float) -> ft.Control:
        s = self.scale
        skin = self.skin
        ink = skin.lcd_text
        grid = shown.grid
        assert grid is not None
        size = 12 * s
        number_w = 18 * s if grid.numbered else 0
        cell_w = (width - number_w) / max(1, len(grid.headers))

        def cell(text: str, *, selected: bool, bold: bool = False) -> ft.Container:
            return ft.Container(
                ft.Text(
                    text,
                    size=size,
                    color=skin.lcd if selected else ink,
                    font_family=FONT,
                    no_wrap=True,
                    weight=ft.FontWeight.BOLD if bold else None,
                ),
                width=cell_w,
                bgcolor=skin.lcd_select if selected else None,
                alignment=ft.Alignment.CENTER_RIGHT,
                padding=ft.Padding.only(right=3 * s),
            )

        lines: list[ft.Control] = [
            ft.Row(
                [ft.Container(width=number_w)]
                + [cell(h, selected=False, bold=True) for h in grid.headers],
                spacing=0,
            )
        ]
        for index, row in enumerate(grid.rows):
            lines.append(
                ft.Row(
                    [
                        ft.Text(
                            str(grid.first_row + index) if grid.numbered else "",
                            size=10 * s,
                            color=ink,
                            width=number_w,
                            font_family=FONT,
                        )
                    ]
                    + [
                        cell(text, selected=grid.cursor == (index, col))
                        for col, text in enumerate(row)
                    ],
                    spacing=0,
                )
            )
        if shown.input:
            lines.append(
                ft.Container(
                    renderer.line(shown.input, 13 * s, width), alignment=ft.Alignment.CENTER_RIGHT
                )
            )
        return ft.Column(lines, spacing=0, expand=True)

    def _paint_keys(self) -> None:
        """Modifier keys light up while waiting; hyp too, and while it waits the trig keys are
        named sinh, cosh, tanh (FR-FX-UI-008, a setting); the tutorial's next key glows."""
        target = self._target_key()
        skin = self.skin
        shift_colour, alpha_colour = self._legend_colours()
        hyp = self.state.hyp_waiting
        for key, face in self.key_controls.items():
            spec = self._layout_key(key)
            fill, text = self._colours(spec)
            if spec.plain == (k.SHIFT,) and self.state.shift:
                fill = shift_colour
                text = ink_on(fill)
            elif spec.plain == (k.ALPHA,) and self.state.alpha:
                fill = alpha_colour
                text = ink_on(fill)
            elif spec.plain == (k.HYP,) and hyp:
                fill = shift_colour
                text = ink_on(fill)
            face.bgcolor = fill
            if isinstance(face.content, ft.Text):
                face.content.color = text  # a lit modifier's own name must stay readable
                self._rename_trig(key, spec, face.content, renamed=hyp and self.hyp_names)
            if key == target:
                face.border = ft.Border.all(3 * self.scale, skin.target)
                face.shadow = ft.BoxShadow(spread_radius=1, blur_radius=10, color=skin.target)
            else:
                face.border = ft.Border.all(1, skin.key_edge)
                face.shadow = None
            _safe_update(face)

    def _rename_trig(self, key: str, spec: LKey, face: ft.Text, *, renamed: bool) -> None:
        """sin, cos and tan (and their SHIFT legends) read sinh, cosh, tanh while hyp waits."""
        names = layouts.hyperbolic_names(spec)
        if names is None:
            return
        face.value = names[0] if renamed else spec.face
        legend = self.legend_controls.get(key)
        if legend is not None:
            legend.value = names[1] if renamed else spec.shift_label
            _safe_update(legend)

    def _paint_bar(self) -> None:
        skin = self.skin
        self.top_bar.bgcolor = skin.bar
        self.top_bar.border = ft.Border(bottom=ft.BorderSide(1, skin.chassis_edge))
        state = self.state
        self.mode_chip.tooltip = state.mode_help()
        for chip, text in (
            (self.mode_chip, state.mode_name()),
            (self.angle_chip, {"DEG": "Deg", "RAD": "Rad", "GRA": "Gra"}[state.setup.angle]),
            (self.io_chip, "Math" if state.setup.input == "math" else "Line"),
        ):
            chip.bgcolor = skin.chip
            chip.border = ft.Border.all(1, self.theme.chip_edge)
            label = chip.content
            assert isinstance(label, ft.Text)
            label.value = text
            label.color = skin.bar_text
            _safe_update(chip)
        self.model_menu.style = ft.ButtonStyle(
            bgcolor=skin.chip,
            side=ft.BorderSide(1, self.theme.chip_edge),
            shape=ft.RoundedRectangleBorder(radius=6),
            padding=ft.Padding.only(left=10, right=4),
            visual_density=ft.VisualDensity.COMPACT,
        )
        self.model_label.value = self.layout.series
        self.model_label.color = self.model_icon.color = skin.bar_text
        showing = (self.layout.id, self.theme)
        if showing != self._model_menus_for:  # not on every key: an open menu keeps its items
            self._model_menus_for = showing
            self._fill_model_menus()
        _safe_update(self.model_menu)
        for item in (self.panel_button, self.hide_button):
            if isinstance(item, ft.IconButton):
                item.icon_color = skin.bar_text
            else:
                item.style = ft.ButtonStyle(color=skin.bar_text)
            _safe_update(item)
        _safe_update(self.top_bar)

    def refresh(self) -> None:
        self.state.standard_errors = self.standard_errors  # a loaded document keeps the setting
        if not self.key_controls:
            self.fit()  # builds the calculator, then refreshes
            return
        self._draw_lcd()
        self._paint_keys()
        self._paint_bar()
        self._draw_panel()
        self._draw_keylog()
        if self.debug:
            self._report()

    def _report(self) -> None:
        """`#/scientific/debug`: print what shows when it changes, for the browser tests (the
        page is a drawing with nothing to read)."""
        session = self.session
        step = "-" if session is None else "done" if session.is_complete else session.step_index
        line = (
            f"CASSIM: SCI model={self.layout.id} view={self.view} step={step}"
            f" answer={self.state.answer_text()}"
        )
        if line != self.debug_line:
            self.debug_line = line
            print(line, flush=True)

    def _draw_keylog(self) -> None:
        """The key press history: each key as a small keycap, a line per calculation."""
        if not (self.side_shown and self.keylog_open):
            self.keylog_drawn = None
            return
        skin, theme = self.skin, self.theme
        drawn = (self.keylog.version, theme, self.ts(1))  # the hint is at the text size
        if drawn == self.keylog_drawn:
            return  # refresh runs at every key: rebuild the keycaps only when they change
        self.keylog_drawn = drawn
        for pane in (self.display_pane, self.keylog_pane):
            pane.container.bgcolor = theme.home_card
            pane.container.border = ft.Border.all(1, theme.chip_edge)
            pane.container.border_radius = 10

        def text(value: str, size: float) -> ft.Text:
            # The keypad's fonts, so a face such as S⇔D draws as it does on its key: the
            # default font lacks ⇔, and the browser's own fallback for it is a font CASSim
            # does not ship (Simon, 2026-12-16).
            return ft.Text(
                value,
                size=size,
                weight=ft.FontWeight.W_600,
                color=theme.key_text,
                no_wrap=True,
                style=ft.TextStyle(
                    font_family_fallback=FALLBACK, height=1.0 if size < LOG_KEY else None
                ),
            )

        def cap(key: Press) -> ft.Control:
            chip = ft.Container(
                boxed(key.face, text, LOG_KEY, theme.key_text) or text(key.face, LOG_KEY),
                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                bgcolor=theme.key,
                border=ft.Border.all(1, theme.chip_edge),
                border_radius=5,
            )
            # one node per key, read by the key's name as the keypad reads it (Simon, 2026-12-26)
            return ft.Semantics(
                content=chip, label=key.name, container=True, exclude_semantics=True
            )

        def drawn_line(at: int, line: list[Press]) -> ft.Control:
            box = self.kept_log.get(
                at,
                theme,
                lambda: ft.Container(
                    ft.Row(spacing=6, run_spacing=6, wrap=True),
                    padding=ft.Padding.only(bottom=8),  # some space after each =
                    border=ft.Border.only(bottom=ft.BorderSide(1, theme.chip_edge)),
                ),
            )
            assert isinstance(box, ft.Container)
            assert isinstance(box.content, ft.Row)
            box.content.controls = [
                self.kept_log.get((at, n), (key, theme), partial(cap, key))
                for n, key in enumerate(line)
            ]
            return box

        # Each keycap is kept while it is the same key: a press adds one to its line
        lines = self.keylog.numbered()
        caps = {(at, n) for at, line in lines.items() for n in range(len(line))}
        self.kept_log.keep_only(caps | set(lines))
        self.log_lines.controls = [drawn_line(at, line) for at, line in lines.items()] or [
            ft.Text("Keys you press appear here.", size=self.ts(13), color=skin.badge_sub)
        ]
        _safe_update(self.keylog_pane.container)

    def copy_keylog(self) -> None:
        self.shell.copy(self.keylog.text())

    def clear_keylog(self) -> None:
        self.keylog.clear()
        self._draw_keylog()

    def toggle_side_pane(self, name: str) -> None:
        """Show or hide the larger display or the key press history (their ✕, or the CASSim
        menu's Display and Key press history items)."""
        if name == "display":
            self.display_open = not self.display_open
        else:
            self.keylog_open = not self.keylog_open
        self._save_prefs()
        self.refresh_cassim_menu()
        self.fit()

    def toggle_tutorials_collapsed(self) -> None:
        self.tutorials_collapsed = not self.tutorials_collapsed
        self._draw_panel()

    def _drag_split(self, event: ft.DragUpdateEvent) -> None:
        """The splitter between the calculator and the second column: dragging it left widens
        the column (and shrinks the calculator), right narrows it."""
        if event.global_delta is None:
            return
        width = self.side_width or float(self.side.width or SIDE_MIN)
        self.side_width = max(SIDE_MIN, min(SIDE_MAX, width - event.global_delta.x))
        self._schedule_prefs()
        self.fit()

    def _tutorials_height(self) -> float:
        """The Tutorials box's height in the column: what was chosen, or until then what fills
        the column down to the calculator's foot, but no taller than the room the panes above
        leave in the window, so its grip stays in reach (the chosen height is kept, as the
        panes keep theirs)."""
        room = float(self.page.height or 800) - (BAR_HEIGHT if self.menu_visible else 0) - 32
        above = 0.0
        for shown, pane in (
            (self.display_open, self.display_pane),
            (self.keylog_open, self.keylog_pane),
        ):
            if shown:
                tall = TITLE_HEIGHT if pane.collapsed else min(pane.height, pane.maximum)
                above += tall + 12  # the pane and the gap under it
        wanted = self.tutorials_height
        if wanted is None:  # the column as tall as the calculator
            wanted = self.layout_height() * self.scale - above
        return max(TUTORIALS_MIN, min(wanted, room - above))

    def fill_tutorials(self) -> None:
        """A double click on the grip: the box fills the column again, down to the calculator's
        foot, and follows it from now on."""
        self.tutorials_height = None
        self._fit_tutorials()
        self._schedule_prefs()

    def _fit_tutorials(self) -> None:
        """The panes above changed, or the window did: the Tutorials box takes what is left."""
        if self.side_shown and not self.tutorials_collapsed and self.panel.height is not None:
            self.panel.height = self._tutorials_height()
            _safe_update(self.panel)

    def _resize_tutorials(self, event: ft.DragUpdateEvent) -> None:
        if event.global_delta is None:
            return
        self.tutorials_height = max(TUTORIALS_MIN, self._tutorials_height() + event.global_delta.y)
        self.panel.height = self._tutorials_height()
        _safe_update(self.panel)
        self._schedule_prefs()

    def _side_resized(self) -> None:
        """A pane was collapsed, expanded or dragged taller: the larger display follows."""
        self._fit_tutorials()
        self._size_big_lcd()
        self._draw_lcd()
        self._schedule_prefs()

    def _size_big_lcd(self) -> None:
        """Scale the larger display to fill its pane's width, or its height if that is less."""
        pane = self.display_pane
        width = float(self.side.width or SIDE_MIN) - 16
        height = min(pane.height, pane.maximum) - TITLE_HEIGHT - 12
        big = max(0.6, min(BIG_LCD_MAX, width / (BASE_WIDTH - 28), height / 112))
        self.big_scale = big
        self.big_lcd.width = (BASE_WIDTH - 28) * big
        self.big_lcd.height = 112 * big
        self.big_lcd.border_radius = 8 * big
        self.big_lcd.border = ft.Border.all(3, self.skin.lcd_edge)
        self.big_lcd.padding = ft.Padding.symmetric(horizontal=8 * big, vertical=4 * big)

    def _schedule_prefs(self) -> None:
        """Save the sizes once a drag has stopped, not at every step of it."""
        if self.prefs_pending:
            return
        self.prefs_pending = True

        async def save() -> None:
            await asyncio.sleep(SAVE_DELAY)
            self.prefs_pending = False
            self._save_prefs()

        self.page.run_task(save)

    # ------------------------------------------------------------------------------------------
    # start, stop, size
    # ------------------------------------------------------------------------------------------

    async def start(self, **_options: object) -> None:
        self.page.title = f"{about.product_name()} Scientific"
        self.page.fonts = {**(self.page.fonts or {}), **FONTS}
        self.page.padding = 0
        self.page.on_keyboard_event = self.on_keyboard
        self.steady = steady(self.page, self.on_resize, self.shell)
        self.page.on_resize = self.steady.handle
        self.shell.changed = self.on_bridge
        self.shell.has_unsaved = self.saved.dirty  # a reload for an update asks first
        self.shell.export_work = self.export_file
        self.shell.close_topmost = self.close_topmost  # Back (SDD-15 section 8.5)
        error = await self.shell.load_appearance()
        await self._load_prefs()
        self.view = starting_view(self.page.width, self.page.height, self.start_view)
        self.landscape = is_landscape(self.page.width, self.page.height)
        if self.phone:
            self.panel_open = False  # a phone starts with the whole screen for the calculator
        await self._load_state()
        layout = self.layout
        self.state.use_layout(
            self._modes(layout),
            linear=layout.linear,
            dialect=layout.dialect,
            model=layout.id,
            switch_display=False,
        )
        # Put on the page but not sent yet: `apply_theme` draws the saved calculator and sends it,
        # so the default's name and keys never show first (Roadmap 0.4.2)
        self.page.controls.clear()
        self.page.controls.append(self.root)
        # The route only (`#/scientific/debug`): a preview's host is named after its branch
        self.debug = "debug" in (getattr(self.page, "url", "") or "").partition("#")[2]
        named = route_view(self.shell.route)  # `#/scientific/debug/handheld`: the tests' view
        if named is not None and not (named == COMPUTER and self.phone):
            self.view, self.view_chosen = named, True  # as if picked from the menu
        self.apply_theme()
        if error:
            self.shell.notice("Appearance", error)
        print("CASSIM: READY", flush=True)  # the end-to-end tests wait for it

    def unmount(self) -> None:
        self.demo_run += 1
        self.page.on_keyboard_event = None
        self.page.on_resize = None
        if self.steady is not None:
            self.steady.stop()  # a resize held for the bars, and a report waiting with it
        self.shell.changed = lambda: None
        self.shell.has_unsaved = lambda: False
        self.shell.export_work = None
        self.page.controls.clear()

    def on_bridge(self) -> None:
        """The page reported a change (an update, installing, the safe area)."""
        self.refresh_cassim_menu()
        _safe_update(self.cassim_menu)
        now = reported(self.offers)
        # the page reports at every resize too: the size is on_resize's (SDD-15 section 8.6);
        # while the system bars show, their report waits with their resize (section 8.5)
        steady = self.steady
        if (
            self.key_controls
            and now != self.reported
            and (steady is None or not steady.waits(self.on_bridge))
        ):
            self.reported = now
            self.fit()

    @property
    def offers(self) -> BrowserOffers:
        return getattr(self.shell, "offers", None) or BrowserOffers()

    def refresh_cassim_menu(self) -> None:
        """The CASSim menu, shared with every app (SDD-15 section 4): Tutorials is this app's
        panel, Avoid cutout appears on an installed phone, and it has keyboard shortcuts."""
        facts = self._menu_facts()
        fill_cassim_menu(self.cassim_menu, self.offers, facts, self.cassim_action, self.theme)
        if hasattr(self, "badge_cassim"):  # the same menu, in the title on the calculator
            self.badge_cassim.controls = menu_bar_controls(
                cassim_sections(self.offers, facts), self.cassim_action, self.theme
            )
            _safe_update(self.badge_cassim)

    def _fill_model_menus(self) -> None:
        """The calculators, ● by the one whose keys show, in the bar's menu and the title's."""
        section = tuple(
            Item(layout.series, layout.id, mark="radio", on=layout is self.layout)
            for layout in LAYOUTS
        )
        self.model_menu.controls = menu_bar_controls([section], self.set_layout, self.theme)
        self.badge_model.controls = menu_bar_controls([section], self.set_layout, self.theme)

    def _menu_facts(self) -> AppMenu:
        return AppMenu(
            home=self.shell.home is not None,
            views=STANDARD_VIEWS,
            view=self.view,
            panels=(
                Panel("tutorials", "Tutorials", shown=self.panel_open),
                Panel(
                    "display",
                    "Display",
                    shown=self.display_open,
                    enabled=self.view == COMPUTER,
                    hint="Computer view only",
                ),
                Panel(
                    "keylog",
                    "Key press history",
                    shown=self.keylog_open,
                    enabled=self.view == COMPUTER,
                    hint="Computer view only",
                ),
            ),
            phone=self.phone,
            avoid_cutout=avoiding(self.shell),
            shortcuts=True,
        )

    def cassim_action(self, action: str) -> None:
        """A CASSim menu item: this app's own, or one the shell does for every app."""
        own: dict[str, Callable[[], object]] = {
            "home": self._home,
            "panel:tutorials": self.toggle_panel,
            "panel:display": lambda: self.toggle_side_pane("display"),
            "panel:keylog": lambda: self.toggle_side_pane("keylog"),
            "cutout": self.toggle_cutout,
            "settings": self.open_settings,
            "appearance": self.open_appearance,
            "shortcuts": self.open_shortcuts,
            **{f"view:{view}": lambda view=view: self.set_view(view) for view in VIEWS},
        }
        if action in own:
            own[action]()
        else:
            self.shell.menu_action(action, HELP_PAGE)

    @property
    def phone(self) -> bool:
        """A phone-sized window: its short side is narrow."""
        return page_is_phone(self.page)

    def on_resize(self) -> None:
        """A phone follows its orientation; elsewhere the size keeps picking until a view is
        chosen (SDD-15 section 8.4)."""
        width, height = self.page.width, self.page.height
        now = is_landscape(width, height)
        turned, self.landscape = self.landscape is not None and now != self.landscape, now
        if repick_view(width, height, self.view, chosen=self.view_chosen, turned=turned):
            self.view = starting_view(width, height, self.start_view)
            self.refresh_cassim_menu()  # ● on the view now showing
        self.refit()

    def refit(self) -> None:
        """`fit` for a change of the page (its size, or the safe area the page reports just
        after): a small one scales the calculator as laid out (SDD-15 section 8.6)."""
        self.page_resize = True
        try:
            self.fit()
        finally:
            self.page_resize = False

    def set_view(self, view: str) -> None:
        """CASSim > Computer, Tablet or Handheld view: for this session (Start in is saved)."""
        if view == COMPUTER and self.phone:
            return  # greyed on a phone (SDD-15 section 8.2)
        self.view, self.view_chosen = view, True
        self.refresh_cassim_menu()  # Display and Key press history are for Computer view
        self.fit()

    def _safe_area(self) -> tuple[float, float, float, float]:
        """The inset kept clear of a phone's camera cutout, with Avoid cutout on (installed app
        only; one choice for every app: `cassim.app.cutout`)."""
        return cutout.insets(self.shell, phone=self.phone)

    def toggle_cutout(self) -> None:
        self.shell.toggle_avoid_cutout()
        self.refresh_cassim_menu()
        self.fit()

    def fit(self) -> None:
        """Scale the calculator so all of it fits the window (FR-FX-DSP-001). On a phone it fills
        the width and its keys grow to use the height, unless the tutorials are open below it."""
        area = self._place()
        was_over = self.over
        # Handheld view: the tutorials beside the calculator in a window of at least
        # `HANDHELD_BESIDE` px, as Noether's and Cauchy's are; on a phone or in a narrower
        # window, in the box over it (Simon, 2026-12-17)
        narrow = self.phone or (self.page.width or 0) < HANDHELD_BESIDE
        self.over = self.view == HANDHELD and narrow and self.aside is None and not self.beside
        self._show_box()
        if self._fit_beside(area):
            return
        _, _, page_w, page_h = self.area
        # in one segment of a foldable: sized to it as on a phone, when the segment is one
        phone = is_phone(page_w, page_h) if self.in_segment else self.phone
        bar = BAR_HEIGHT if self.menu_visible else 0
        margin = 8 if phone else 28
        room = page_h - bar - (12 if phone else 32)
        tall = room / self.layout_height()
        # the tutorials take room across (not from a foldable's other segment)
        beside = (
            self.view in (TABLET, HANDHELD) and not self.over and self.panel_open and not self.aside
        )
        panel_w = min(PANEL_WIDTH, page_w - margin)
        # Computer: the second column (larger display, key press history) when there is room
        side = (
            self.view == COMPUTER
            and not phone
            and (self.display_open or self.keylog_open or self.panel_open)
            and page_w - margin >= BASE_WIDTH + BODY_GAP + SIDE_MIN
        )
        wanted = max(SIDE_MIN, self.side_width or SIDE_MIN)  # a dragged column keeps its width
        wide = (page_w - margin - (panel_w + BODY_GAP if beside else 0)) / BASE_WIDTH
        if side:
            wide = min(wide, (page_w - margin - wanted - BODY_GAP - POINTER_TARGET) / BASE_WIDTH)
        smallest = PHONE_MIN_SCALE if phone else MIN_SCALE
        scale = max(smallest, min(PHONE_MAX_SCALE if phone else MAX_SCALE, tall, wide))
        stretch = 1.0
        if phone and (not self.panel_open or self.aside is not None or self.over):
            spare = room - self.layout_height() * scale
            stretch = min(MAX_STRETCH, 1 + max(0.0, spare) / (self.key_height() * scale))
        changed = abs(scale - self.scale) > 0.02 or abs(stretch - self.stretch) > 0.02  # noqa: PLR2004
        # built again, not scaled; so too when the lessons move into the box over the calculator
        # or out of it, which only a full redraw (`refresh`) fills and shows (2026-12-17 review:
        # a resize across `HANDHELD_BESIDE` left the box empty, or the panel hidden)
        reshaped = self.built_beside or area != self.laid_area or self.over != was_over
        changed = changed or reshaped
        self.fitted = not reshaped and self._refit(scale, stretch)
        self.laid_area = area
        if not self.fitted and (changed or not self.key_controls):
            self.scale, self.stretch = scale, stretch
            self._build_calculator()
        self.body_frame.padding = 2 if phone else 12
        self.side_shown = side
        if side:
            room_w = page_w - margin - BASE_WIDTH * scale - BODY_GAP - POINTER_TARGET - 24
            self._place_side(min(room_w, self.side_width or SIDE_WIDTH), room)
        elif self.over:
            self._place_over(page_w, page_h, phone=phone)
        else:
            self._place_panel(panel_w)
        self._size_body(page_w, phone=phone, side=side)
        self._phone_bar(phone=phone)
        if self.main_column.controls != [self.top_bar, self.content]:
            self.main_column.controls = [self.top_bar, self.content]
        if not self.fitted:
            self.refresh()
        _safe_update(self.root if reshaped else self.body)

    def _size_body(self, page_w: float, *, phone: bool, side: bool) -> None:
        """The body's width (a wrapping row needs one), and the calculator's label clear of the
        restore button: with the menu bar hidden, the button that brings it back sits at the
        page's top right, and a calculator alone in the page and wide enough to reach under it
        (a phone) moves its "NATURAL DISPLAY" label left, clear of it (Roadmap 0.4.2)."""
        self.body.width = page_w - (4 if phone else 24)
        alone = not side and self.body.controls == [self.calculator_box.control]
        clear = 0.0
        if not self.menu_visible and alone:
            label_right = (page_w - BASE_WIDTH * self.scale) / 2 + 14 * self.scale
            clear = max(0.0, RESTORE_INSET + RESTORE_SIZE + 4 - label_right)
        if clear != self.badge_clear:
            self.badge_clear = clear
            self.badge_room.padding = ft.Padding.only(right=clear)
            _safe_update(self.badge_room)

    def _place_panel(self, width: float) -> None:
        """Tablet, and Handheld in a window wide enough: the tutorials beside the calculator,
        `width` wide; on a foldable, in its other segment (Computer view's column is
        `_place_side`; Handheld view in a narrow window and on a phone, `_place_over`)."""
        if self.aside is not None:
            self.body.controls = [self.calculator_box.control]
            if self.panel_open:
                self._place_aside(self.aside)
            return
        self.body.controls = [self.calculator_box.control, self.panel]
        self.body.wrap = False
        self.body.spacing = BODY_GAP
        self.panel.width = width

    def _show_box(self) -> None:
        """The box over the calculator is on when the lessons are, in Handheld view on a
        phone (`over`); off, it and its tab are gone. Turned on, it slides in."""
        wanted = self.over and self.panel_open
        if self.lesson_box.visible != wanted:
            self.lesson_box.visible = wanted
            _safe_update(self.lesson_box.box)
            _safe_update(self.lesson_box.tab)

    def _place_over(self, width: float, height: float, *, phone: bool) -> None:
        """Handheld view on a phone or in a narrow window: the calculator keeps the whole room
        and the Tutorials box goes over it, from the top of the calculator down over its
        display and its top keys (`over_cover`), as wide as the calculator and over it."""
        self.body.controls = [self.calculator_box.control]
        self.body.wrap = True
        self.body.spacing = BODY_GAP
        # below the menu bar, or below the button that brings it back; then the body's padding
        clear = BAR_HEIGHT if self.menu_visible else RESTORE_FOOT + TAB_RISE
        top = clear + (2 if phone else 12)
        across = min(width - 2 * OVER_MARGIN, BASE_WIDTH * self.scale)
        frame = self.lesson_box
        frame.place(
            beside=False,
            width=across,
            height=height - top - OVER_MARGIN,
            cover=self.over_cover(),
        )
        frame.inset = (top, max(OVER_MARGIN, (width - frame.width) / 2))  # centred on it

    def _cover(self) -> tuple[float, int]:
        """How far the box over the calculator reaches down from the calculator's top, in px,
        and the rows of keys it covers under the keys beside the D-pad: the title, the
        display, those keys and the rows, to the middle of the gap below the last (as
        `_build_calculator` lays them out at the scale and stretch in use)."""
        s, t = self.scale, self.stretch
        rows = len(self.shown_layout.top)
        legend = 13 * s  # a key's legends above it, and their gap
        top_block = max(rows * (legend + 30 * s * t) + (rows - 1) * 6 * s, 72 * s * t + 4 * s)
        row = 6 * s + legend + 34 * s * t
        display = 112 * s * (1 + (t - 1) / 2)
        above = 14 * s + 18 * s + 6 * s + display + 6 * s + 4 * s + 6 * s  # to the top keys
        covered = 1
        while covered < MOST_ROWS and above + top_block + covered * row + 3 * s < READABLE:
            covered += 1
        return above + top_block + covered * row + 3 * s, covered

    def over_cover(self) -> float:
        """How far the box over the calculator reaches down from its top, in px (`_cover`)."""
        return self._cover()[0]

    def covered_keys(self) -> set[str]:
        """The keys under the box over the calculator while it is in: the D-pad, the keys
        beside it and the rows under them that it covers (`_cover`)."""
        layout = self.shown_layout
        rows = (*layout.top, *layout.rows[: self._cover()[1]])
        cells = [cell for row in rows for cell in row]
        return {key.id for key in (*cells, *layouts.DPAD_KEYS) if key is not None}

    def stacked_key(self, width: float, height: float) -> float:
        """A digit key's height in px with the display above the keys in a room of `width` by
        `height` (the menu bar and margins taken off as `fit` does, no tutorials beside)."""
        phone = is_phone(width, height)
        bar = BAR_HEIGHT if self.menu_visible else 0
        room = height - bar - (12 if phone else 32)
        tall = room / self.layout_height()
        wide = (width - (8 if phone else 28)) / BASE_WIDTH
        smallest, largest = (PHONE_MIN_SCALE, PHONE_MAX_SCALE) if phone else (MIN_SCALE, MAX_SCALE)
        scale = max(smallest, min(largest, tall, wide))
        stretch = 1.0
        if phone:
            spare = room - self.layout_height() * scale
            stretch = min(MAX_STRETCH, 1 + max(0.0, spare) / (self.key_height() * scale))
        return DIGIT_KEY * scale * stretch

    def _place(self) -> tuple[object, ...]:
        """Where the calculator goes (SDD-15 section 8.7): on a foldable, in one segment in any
        view but Computer (the left of a book, the taller of two stacked), the Tutorials box in
        the other; else the whole room. In Tablet view, its display above or beside its keys
        by Settings > Display beside the keys. What the layout is built for."""
        width, height = self.page.width, self.page.height
        segments = self.offers.segments
        if not self.view_chosen:  # a fold shows Tablet view, or a saved Start in of Handheld
            view = fold.fold_view(
                self.view, width, height, segments, picked=False, start=self.start_view
            )
            if view != self.view:
                self.view = view
                self.refresh_cassim_menu()
        insets = self._safe_area()
        top, right, bottom, left = insets
        self.root.padding = ft.Padding.only(top=top, right=right, bottom=bottom, left=left)
        found = None if self.view == COMPUTER else fold.one_segment(segments, width, height, insets)
        if found is None:
            room_w = max(1.0, float(width or 1200) - left - right)
            room_h = max(1.0, float(height or 800) - top - bottom)
            self.area, self.aside, self.in_segment = (0.0, 0.0, room_w, room_h), None, False
        else:
            self.area, self.aside, self.in_segment = found[0], found[1], True
        x, y, w, h = self.area
        self.beside = display_beside(self.beside_choice, self.view, self.stacked_key(w, h))
        if self.in_segment:
            self.main_frame.left, self.main_frame.top = x, y
            self.main_frame.width, self.main_frame.height = w, h
            self.main_frame.right = self.main_frame.bottom = None
            self.main_frame.clip_behavior = ft.ClipBehavior.HARD_EDGE  # nothing in the fold
        else:
            self.main_frame.left = self.main_frame.top = 0
            self.main_frame.right = self.main_frame.bottom = 0
            self.main_frame.width = self.main_frame.height = None
            self.main_frame.clip_behavior = None
        if self.aside is None or not self.panel_open:
            self.aside_frame.visible = False
            self.aside_frame.content = None
        # the layout's shape: a segment's rects, but not the room's size, which a resize
        # changes and `fit` scales to (SDD-15 section 8.6)
        where = self.area if self.in_segment else None
        return (where, self.aside, self.beside, self.panel_open and self.aside is not None)

    def _say_split(self, screen: fold.Rect | None, keys: fold.Rect | None) -> None:
        """The `CASSIM: SPLIT` line a debug build prints when it changes (the browser tests
        read it): `none`; `phone beside` for the display beside the keys in the whole room;
        `one below` or `one beside` in one segment of a foldable; then the parts' rects."""
        if screen is None or keys is None:
            said = (
                fold.describe_one(self.area, self.area, beside=False) if self.in_segment else "none"
            )
        elif self.in_segment:
            said = fold.describe_one(screen, keys, beside=True)
        else:
            said = fold.describe(fold.Split(True, screen, keys, fold=False))
        if self.debug and said != self.split_said:
            self.split_said = said
            print(f"CASSIM: SPLIT {said}", flush=True)

    def _place_aside(self, aside: fold.Rect) -> None:
        """The Tutorials box in the other segment of a foldable, the calculator's left free."""
        x, y, w, h = aside
        frame = self.aside_frame
        frame.left, frame.top, frame.width, frame.height = x, y, w, h
        frame.visible = True
        frame.clip_behavior = ft.ClipBehavior.HARD_EDGE
        self.panel.width = max(1.0, w - 2 * SPLIT_MARGIN)
        self.panel.height = None
        frame.content = ft.Column(
            [self.panel],
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _fit_beside(self, area: tuple[object, ...]) -> bool:
        """The display beside the keys, on one body (Settings > Display beside the keys), in
        the room or one segment (`area`): the menu bar above; the keys at the right, as tall as
        the area allows and at most half its width, taller still when the width holds them
        back (as on a phone); the title and display in the column at the left, as large as it
        allows, with the tutorials under them unless they are in a foldable's other segment.
        `area` is what `_place` found; False when the display goes above the keys."""
        if not self.beside:
            self._say_split(None, None)
            return False
        m = SPLIT_MARGIN
        ax, ay, aw, ah = self.area
        bar = BAR_HEIGHT if self.menu_visible else 0
        room_w, room_h = max(1.0, aw - 2 * m), max(1.0, ah - 2 * m - bar)
        least = self.keys_height(1.0, 1.0)
        wide = room_w * BESIDE_KEYS_SHARE / BASE_WIDTH
        scale = max(PHONE_MIN_SCALE, min(PHONE_MAX_SCALE, room_h / least, wide))
        spare = max(0.0, room_h - least * scale)
        stretch = min(MAX_STRETCH, 1 + spare / ((self.key_height() - 56) * scale))
        changed = abs(scale - self.scale) > 0.02 or abs(stretch - self.stretch) > 0.02  # noqa: PLR2004
        if changed or not self.key_controls or not self.built_beside or self.laid_area != area:
            self.scale, self.stretch = scale, stretch
            self._build_calculator()
            self.laid_area = area
        self.fitted = False
        keys_w, keys_h = BASE_WIDTH * self.scale, self.keys_height(self.scale, self.stretch)
        face_w = max(1.0, room_w - keys_w)
        panel_here = self.panel_open and self.aside is None
        high = keys_h * (0.5 if panel_here else 1.0)
        natural_w, natural_h = self.display_box.natural
        self.display_box.fit(max(0.2, min(face_w / natural_w, high / natural_h)))
        column: list[ft.Control] = [self.display_box.control]
        if panel_here:
            self.panel.width = max(1.0, face_w - 16)
            self.panel.height = None
            column.append(self.panel)
        elif self.aside is not None and self.panel_open:
            self._place_aside(self.aside)
        skin = self.skin
        body = ft.Container(
            ft.Row(
                [
                    ft.Column(
                        column,
                        width=face_w,
                        height=keys_h,
                        spacing=8,
                        scroll=ft.ScrollMode.AUTO if panel_here else None,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.calculator_box.control,
                ],
                spacing=0,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            bgcolor=skin.chassis,
            border=ft.Border.all(1.5, skin.chassis_edge),
            border_radius=22 * self.scale,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        # the whole bar needs about 560 px; a narrower area gets the phone's (the angle and
        # display chips and the Tutorials button go: the CASSim menu has them)
        self._phone_bar(phone=self.phone or aw - 2 * m < SPLIT_FULL_BAR)
        self.main_column.controls = [
            *([self.top_bar] if bar else []),
            ft.Container(body, padding=m, alignment=ft.Alignment.CENTER, expand=True),
        ]
        cut = ax + m + face_w  # where the display's column meets the keys
        self._say_split((ax, ay, cut - ax, ah), (cut, ay, ax + aw - cut, ah))
        self.refresh()
        _safe_update(self.root)
        return True

    def _refit(self, scale: float, stretch: float) -> bool:
        """Scale instead of rebuild (SDD-15 section 8.6): on a resize of the page that changes
        the calculator's width and height each by a little (`cassim.app.fit.fits`), it is kept
        as it was laid out and scaled to the new size: across by the change of scale, up and
        down by the change of height (on a phone the keys stretch to the height, and a change
        of the stretch alone draws it taller or shorter, as the stretch itself does). Anything
        else lays it out again."""
        if not self.page_resize or not self.key_controls:
            return False
        across = scale / self.scale
        tall = self.calculator_height(scale, stretch) / self.calculator_height(
            self.scale, self.stretch
        )
        if not (fits(1.0, across) and fits(1.0, tall)):
            return False
        self.calculator_box.fit(across, tall)
        return True

    def _place_side(self, room_w: float, room: float) -> None:
        """Computer view's second column, `room_w` wide at most: the larger display, the key
        press history and, when they are on, the tutorials, sharing the window's height."""
        side_w = max(SIDE_MIN, min(SIDE_MAX, room_w))
        self.side.width = self.panel.width = side_w
        display, history = self.display_pane, self.keylog_pane
        display.container.visible = self.display_open
        history.container.visible = self.keylog_open
        for pane in (display, history):  # a pane is drawn no taller than the window, but
            # keeps the height chosen for it, so a short window does not shrink what is saved
            pane.maximum = max(pane.minimum, room - TITLE_HEIGHT)
            if not pane.collapsed:
                pane.container.height = min(pane.height, pane.maximum)
        self._fit_tutorials()
        self._size_big_lcd()
        self.splitter_area.height = room - 24  # the grip can be taken anywhere down the column
        self.body.controls = [self.calculator_box.control, self.splitter, self.side]
        self.body.wrap = False
        self.body.spacing = 4  # the splitter is the gap
        self.splitter_bar.bgcolor = self.theme.chip_edge

    def apply_theme(self, appearance: Appearance | None = None) -> None:
        """Draw in the shared theme, or in `appearance` while the dialog previews it."""
        self.appearance = appearance or self.shell.appearance
        self.page.bgcolor = self.skin.page
        self.page.theme_mode = self.appearance.mode
        self.key_controls = {}
        self.fit()
        _safe_update(self.page)

    # ------------------------------------------------------------------------------------------
    # keys
    # ------------------------------------------------------------------------------------------

    def _layout_key(self, key_id: str) -> LKey:
        return self.shown_layout.key(key_id)

    def on_layout_key(self, key: LKey, *, from_demo: bool = False) -> None:
        """A key of the drawn keypad: it sends the canonical keys of the layer that is waiting."""
        state = self.state
        produced = layouts.press(
            key, shift=state.shift, alpha=state.alpha, waiting=state.sto or state.rcl
        )
        self._feed(produced, key, from_demo=from_demo)

    def on_key(self, key: str, *, from_demo: bool = False) -> None:
        """A canonical key, from the computer keyboard or a status chip."""
        drawn = next((c for c in self.shown_layout.all_keys() if c.plain == (key,)), None)
        self._feed([key], drawn, from_demo=from_demo)

    def _feed(self, produced: list[str], key: LKey | None, *, from_demo: bool) -> None:
        """Send canonical keys to the calculator; in Guide me, first check that they are what the
        lesson asks for (FR-TUT-001 to -003). A SHIFT or ALPHA on its own waits for the next
        key, because what it means depends on that key."""
        self.open_menus.clear()  # any key that got here means no menu is open
        session = self.session
        effect = layouts.normalize(layouts.expand(tuple(self.pending + produced)))
        only_modifiers = bool(effect) and all(c in (k.SHIFT, k.ALPHA) for c in effect)
        self.lesson_box.key(quiet=only_modifiers)
        if session is not None and not from_demo and self.tutorial_mode == "show":
            self.stop_demo()
        checking = (
            session is not None
            and not session.is_complete
            and (from_demo or self.tutorial_mode == "guide")
        )
        judged = checking and not only_modifiers
        if session is not None and not from_demo and not judged:
            self.lesson_box.pressed()  # over the calculator the box tucks away (SDD-17 3.3)
        if checking and session is not None and not only_modifiers:
            expected = session.remaining_keys()[: len(effect)]
            if effect != expected and not from_demo:
                for modifier in self.pending:
                    self.state.press(modifier)  # cancel the waiting SHIFT or ALPHA
                self.pending = []
                target = self._target_face()
                # tucked, the box's tab says it for a moment
                self.lesson_box.pressed(("Not that key: try", target) if target else ("", ""))
                self.feedback = (
                    f"Not that one. Press [{target}] to continue, or use Show me."
                    if target
                    else "Not that one: use Show me to see the next key."
                )
                self.feedback_ok = False
                self.refresh()
                return
            if not from_demo:  # before the step moves on, so the tab can say it is done
                self.lesson_box.pressed()
            for canonical in effect:
                session.press(canonical)
            self.feedback, self.feedback_ok = "", True
        if key is not None:
            self.pressed_faces.append(key.face)
        self.keylog.press(
            key.face if key is not None else " ".join(map(face_of, produced)),
            key.spoken if key is not None else " ".join(map(name_of, produced)),
            ends_line=k.EQ in produced,
        )
        for canonical in produced:
            self.state.press(canonical)
        self.pending = list(effect) if only_modifiers else []
        if not (self.state.shift or self.state.alpha):
            self.pending = []
        if session is not None and session.is_complete and self.tutorial_mode != "test":
            self._lesson_done()
        self.refresh()
        if key is not None:
            self._flash(key.id)
        self._schedule_save()

    def _flash(self, key: str) -> None:
        face = self.key_controls.get(key)
        if face is None:
            return
        face.opacity = 0.55
        _safe_update(face)

        async def restore() -> None:
            await asyncio.sleep(FLASH_TIME)
            face.opacity = 1.0
            _safe_update(face)

        self.page.run_task(restore)

    def _dialog_open(self) -> bool:
        """A dialog or a menu has the keyboard (Flet's open-dialog stack, read defensively)."""
        if self.open_menus:
            return True
        stack = getattr(self.page, "_dialogs", None)
        return any(getattr(d, "open", False) for d in getattr(stack, "controls", []) or [])

    def on_keyboard(self, event: ft.KeyboardEvent) -> None:
        if self._dialog_open():
            return
        raw = event.key
        if raw.startswith("Numpad ") and raw[-1].isdigit():
            raw = raw[-1]
        name = key_name(raw, shift=event.shift, ctrl=event.ctrl, alt=event.alt, meta=event.meta)
        if name is None or self._app_shortcut(name):
            return
        binding = k.COMPUTER.get(name)
        if binding is None:
            return
        if binding.action == "copy":
            self.shell.copy(self.state.answer_text())
            return
        for key in k.sequence(binding):
            self.on_key(key)

    def _app_shortcut(self, name: str) -> bool:
        """A key the app takes before the calculator's keymap: Esc brings the menu bar back, the
        view shortcuts, and = typed in VERIFY is the relation key. True if it was taken."""
        if name == "Escape" and not self.menu_visible:
            self.toggle_menu_bar()
        elif name == "=" and self.state.mode == "VERIFY":
            self.on_key(k.REL_EQ)
        elif name in VIEW_SHORTCUTS:
            self.set_view(VIEW_SHORTCUTS[name])
        else:
            return False
        return True

    def cycle_angle(self) -> None:
        order = ("DEG", "RAD", "GRA")
        self.state.set_angle(order[(order.index(self.state.setup.angle) + 1) % 3])
        self.refresh()
        self._schedule_save()

    def toggle_io(self) -> None:
        setup = self.state.setup
        setup.input = "line" if setup.input == "math" else "math"
        setup.output = setup.input
        self.refresh()
        self._schedule_save()

    def toggle_menu_bar(self) -> None:
        self.menu_visible = not self.menu_visible
        self.top_bar.visible = self.menu_visible
        self.restore_button.visible = not self.menu_visible
        _safe_update(self.top_bar)
        _safe_update(self.restore_button)
        self.fit()

    def close_topmost(self) -> bool:
        """Back on a phone (SDD-15 section 8.5): the Tutorials box over the calculator slides
        out to its tab, as in Noether (once tucked, Back goes on); tutorials elsewhere close,
        as CASSim ▸ Tutorials would. Its menus and dialogs are the shell's to close first."""
        if self.over and self.panel_open:
            return self.lesson_box.tuck()
        if self.phone and self.panel_open:
            self.toggle_panel()
            return True
        return False

    def toggle_panel(self) -> None:
        """Show or hide the tutorials (the Tutorials button, or CASSim ▸ Show/Hide tutorials). In
        Handheld view on a phone the box slides over the calculator, which keeps its size."""
        self.panel_open = not self.panel_open
        self._show_box()
        self._draw_panel()
        if not self.phone:
            self._save_prefs()  # a phone always starts with them hidden; keep the saved choice
        self.fit()

    def _phone_bar(self, *, phone: bool) -> None:
        """The menu bar on a phone: the model and mode chips stay; the angle and display chips
        and the Tutorials button go (CASSim ▸ Show tutorials has it). The menu's own labels
        follow the state."""
        for item in (self.angle_chip, self.io_chip, self.panel_button):
            item.visible = not phone
        self.refresh_cassim_menu()  # ✓ Tutorials, Avoid cutout on an installed phone
        _safe_update(self.top_bar)

    def _home(self) -> None:
        if self.shell.home is not None:
            self.shell.home()

    # ------------------------------------------------------------------------------------------
    # tutorials (FR-TUT-001 to -006)
    # ------------------------------------------------------------------------------------------

    def ts(self, size: float) -> float:
        """A size in the Tutorials panel and box at Appearance > Text size (NFR-USE-003): the
        calculator itself already fills the window, so its text keeps the calculator's scale.
        Up to 150% (`CALCULATOR_TEXT_SIZE`)."""
        return size * self.appearance.calculator_text_scale

    def _panel_text(
        self, text: str, *, size: float | None = None, muted: bool = False, bold: bool = False
    ) -> ft.Text:
        """The panel's words, 13 at 100% unless `size` (already at the text size) says."""
        skin = self.skin
        return ft.Text(
            text,
            size=self.ts(13) if size is None else size,
            color=skin.panel_muted if muted else skin.panel_text,
            weight=ft.FontWeight.BOLD if bold else None,
            selectable=True,
        )

    def _draw_panel(self) -> None:
        skin = self.skin
        if self.over:  # Handheld view on a phone: the box over the calculator
            self.panel.visible = False
            _safe_update(self.panel)
            self._draw_box()
            return
        self.panel.visible = self.panel_open
        if not self.panel_open:
            _safe_update(self.panel)
            return
        lessons = self.lessons
        if not lessons:  # the TI MultiView's lessons are not written yet
            self.panel.content = ft.Column(
                [self._panel_text("Tutorials", size=self.ts(16), bold=True), self._no_lessons()],
                spacing=10,
                tight=True,
            )
            self.panel.padding = 16
            self.panel.bgcolor = skin.panel
            self.panel.border = ft.Border.all(1, skin.panel_edge)
            self.panel.border_radius = 12
            _safe_update(self.panel)
            return
        lesson = self._lesson_listed()
        picker_width = self.panel.width - 32 if self.panel.width else PANEL_WIDTH - 32
        look = self._chooser_look(picker_width)
        self.panel.content = self._kept_chooser(
            look, lambda: self._panel_content(lesson, picker_width)
        )
        fills = self.side_shown and not self.tutorials_collapsed
        # beside or under the calculator it is as tall as the lesson
        self.panel.height = self._tutorials_height() if fills else None
        self.panel.padding = 16
        self.panel.bgcolor = skin.panel
        self.panel.border = ft.Border.all(1, skin.panel_edge)
        self.panel.border_radius = 12
        _safe_update(self.panel)

    def _kept_chooser(self, look: object, draw: Callable[[], ft.Control]) -> ft.Control:
        """The panel's or the box's content. With no lesson on it is only choices, which a key
        does not change: made again, the list of lessons was sent for every key (NFR-PERF-006)."""
        if self.session is None:
            return self.kept_chooser.get("chooser", look, draw)
        self.kept_chooser.keep_only(set())
        return draw()

    def _chooser_look(self, width: float) -> object:
        """All that the choices are drawn from."""
        return (
            self.theme,
            self.skin,
            self.appearance.calculator_text_scale,
            width,
            self.over,
            self.layout.id,
            self.extra_table,
            self.lesson.key if self.lessons else "",
            tuple(item.key for item in self.listed),
            frozenset(self.completed),
            self.tutorial_topic,
            self.tutorial_mode,
            self.speed,
            self.feedback,
            self.side_shown,
            self.tutorials_collapsed,
        )

    def _panel_content(self, lesson: Lesson, picker_width: float) -> ft.Control:
        skin = self.skin
        controls: list[ft.Control] = [
            ft.Row(
                [
                    ft.Icon(ft.Icons.SCHOOL_OUTLINED, size=self.ts(18), color=skin.target),
                    *self._title_end(),
                    *self._collapse_tutorials_button(),
                    self._hide_button(),
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            *self._choices(picker_width),
        ]
        session = self.session
        if session is None:
            controls.append(self._panel_text(lesson.problem))
            controls.append(self._start_button())
            controls.append(self._put_aside_note())
        elif self.tutorial_mode == "test":
            controls.extend([*self._test_words(lesson), ft.Row(self._test_buttons())])
        else:
            head, next_row, screen = self._step_parts(session, PANEL_WIDTH - 32)
            controls.extend(
                [
                    *head,
                    *([next_row] if next_row is not None else []),
                    *screen,
                    self._step_buttons(),
                ]
            )
        if self.feedback:
            controls.append(self._feedback())
        if self.side_shown and self.tutorials_collapsed:
            del controls[1:]  # collapsed: the title row only
        if self.side_shown and not self.tutorials_collapsed:
            self.tutorials_grip_icon.color = skin.panel_muted
            return ft.Stack(
                [
                    ft.Column(controls, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                    self.tutorials_grip,
                ],
                expand=True,
            )
        return ft.Column(controls, spacing=10, tight=True)

    def _draw_box(self) -> None:
        """Handheld view on a phone: the lesson in the shared box over the calculator, as the
        shared panel's compact form lays it out. Only the title stays put; the choices (the
        lesson's name during one), the step and what the screen should show scroll under it,
        and what to press next and the buttons stay at the box's foot. The tab at its right
        edge says the step and the next key, boxed in the glow's colour, while it is tucked."""
        frame, session, skin = self.lesson_box, self.session, self.skin
        if session is None:
            self.followed = None
        elif self.followed is None or self.followed.session is not session:
            self.followed = Followed(session)
        frame.follow(self.followed)
        if not self.panel_open:
            return
        inner = frame.width - 32
        content = self._kept_chooser(self._chooser_look(inner), lambda: self._box_content(inner))
        frame.fill(content, self.theme, self._box_strip())
        # The tab at the top of the calculator, over the right of its title (NATURAL DISPLAY),
        # a little over the menu bar's edge so it clears the display's top line on a small
        # phone: at the box's foot, where the shared box puts it, it hid log and ln (a 412 by
        # 915 window, 2026-12-17); every key and the display's answer line stay in view
        frame.tab.top = max(0.0, frame.inset[0] - TAB_RISE)
        # In the Scientific app's own colours, as its panel elsewhere, the tab edged in the glow's
        frame.box.bgcolor = frame.tab.bgcolor = skin.panel
        frame.box.border = ft.Border.all(1, skin.panel_edge)
        frame.tab.border = ft.Border.all(1.5, skin.target)
        _safe_update(frame.box)
        _safe_update(frame.tab)

    def _box_content(self, inner: float) -> ft.Control:
        frame, session, skin = self.lesson_box, self.session, self.skin
        tuck = ft.IconButton(
            ft.Icons.CHEVRON_RIGHT,
            icon_size=20,
            icon_color=skin.target,
            tooltip="Show the calculator",
            on_click=lambda _: frame.reveal(False),
        )
        title = ft.Row(
            [tuck, *self._title_end(), self._hide_button()],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        body: list[ft.Control]
        pinned: list[ft.Control] = []
        foot: list[ft.Control]
        if not self.lessons:  # the TI MultiView's lessons are not written yet
            body, foot = list[ft.Control]([self._no_lessons()]), []
        else:
            lesson = self._lesson_listed()
            named = self._panel_text(
                f"{lesson.topic}: {lesson.title}", size=self.ts(12), muted=True
            )
            if session is None:
                body = [
                    *self._choices(inner),
                    self._panel_text(lesson.problem),
                    self._put_aside_note(),
                ]
                foot = [self._start_button()]
            elif self.tutorial_mode == "test":
                body, foot = [named, *self._test_words(lesson)], self._test_buttons()
            else:
                head, next_row, screen = self._step_parts(session, inner)
                speed = [self._speed_row()] if self.tutorial_mode == "show" else []
                body = [named, *speed, *head, *screen]
                foot = [self._step_buttons()]
                if next_row is not None:
                    if self._target_key() in self.covered_keys():  # under the box: show it
                        next_row.controls.append(
                            ft.TextButton("Show the key", on_click=lambda _: frame.reveal(False))
                        )
                    pinned = [next_row]
        if self.feedback:
            body.append(self._feedback())
        return ft.Column(
            [
                title,
                ft.Column(body, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True, data="words"),
                *pinned,
                *([ft.Row(foot, spacing=0, wrap=True)] if foot else []),
            ],
            spacing=10,
            expand=True,
        )

    def _box_strip(self) -> list[ft.Control]:
        """What the tab says while the box over the calculator is tucked: the step and the next
        key (in the glow's colour, as the key glows), or that the lesson is complete."""
        skin, session = self.skin, self.session
        if session is None or self.tutorial_mode == "test":
            return [ft.Text("Tutorials", size=self.ts(12), color=skin.panel_text)]
        if session.is_complete:
            return [ft.Text("Lesson complete", size=self.ts(12), color=skin.panel_text)]
        total = len(session.lesson.steps)
        count = ft.Text(
            f"{session.step_index + 1}/{total}",
            size=self.ts(12),
            color=skin.panel_muted,
            semantics_label=f"Step {session.step_index + 1} of {total}",
        )
        face = self._target_face()
        if not face:
            return [count]
        cap = ft.Container(
            ft.Text(
                face, size=self.ts(12), color=skin.target, weight=ft.FontWeight.BOLD, no_wrap=True
            ),
            border=ft.Border.all(1.5, skin.target),
            border_radius=6,
            padding=ft.Padding.symmetric(horizontal=6, vertical=1),
        )
        return [count, ft.Text("Next", size=self.ts(12), color=skin.panel_muted), cap]

    # the panel's parts, beside or under the calculator and in the box over it

    def _no_lessons(self) -> ft.Text:
        return self._panel_text(
            f"There are no tutorials for the {self.layout.title} yet.", muted=True
        )

    def _lesson_listed(self) -> Lesson:
        """The lesson the list is on, one of the topic chosen."""
        lessons = self.listed
        if self.lesson not in lessons:  # another calculator's lessons, or a topic just chosen
            self.lesson_index = self.lessons.index(lessons[0])
        return self.lesson

    def _title_end(self) -> list[ft.Control]:
        """The title row's words: Tutorials, and how many of the list's lessons are done."""
        lessons = self.listed
        return [
            self._panel_text("Tutorials", size=self.ts(15), bold=True),
            ft.Container(expand=True),
            self._panel_text(
                f"{sum(item.key in self.completed for item in lessons)} of {len(lessons)} done",
                size=self.ts(11),
                muted=True,
            ),
        ]

    def _hide_button(self) -> ft.Control:
        return ft.IconButton(
            ft.Icons.CLOSE,
            icon_size=16,
            icon_color=self.skin.panel_muted,
            tooltip="Hide the tutorials",
            on_click=lambda _: self.toggle_panel(),
        )

    def _choices(self, width: float) -> list[ft.Control]:
        """The topic, the lesson, Guide me, Show me or Test me, and Show me's speed."""
        skin, lesson = self.skin, self.lesson
        picker = ft.Dropdown(
            value=lesson.id,
            options=[
                ft.DropdownOption(
                    key=item.id,
                    text=("✓ " if item.key in self.completed else "")
                    + f"{item.topic}: {item.title}",
                    # the bundled symbols font draws ✓ (Android's own fallback drew a box)
                    style=ft.ButtonStyle(text_style=ft.TextStyle(font_family_fallback=FALLBACK)),
                )
                for item in self.listed
            ],
            on_select=self._pick_lesson,
            width=width,
            dense=True,
            disabled=self.session is not None,
            text_style=ft.TextStyle(
                color=skin.panel_text, size=self.ts(13), font_family_fallback=FALLBACK
            ),
        )
        modes = ft.Row(
            [
                self._mode_button("guide", "Guide me"),
                self._mode_button("show", "Show me"),
                self._mode_button("test", "Test me"),
            ],
            spacing=6,
        )
        speed = [self._speed_row()] if self.tutorial_mode == "show" else []
        return [*self._topic_picker(width), picker, modes, *speed]

    def _speed_row(self) -> ft.Control:
        return ft.Row(
            [self._panel_text("Speed", size=self.ts(12), muted=True)]
            + [self._speed_button(speed) for speed in SPEEDS],
            spacing=4,
        )

    def _start_button(self) -> ft.Control:
        label = {"guide": "Start lesson", "show": "Play lesson", "test": "Start test"}
        return ft.Button(
            label[self.tutorial_mode],
            icon=ft.Icons.PLAY_ARROW,
            on_click=lambda _: self.start_lesson(),
        )

    def _put_aside_note(self) -> ft.Control:
        return self._panel_text(
            "Your calculation is put aside during a lesson and comes back when it ends.",
            size=self.ts(11),
            muted=True,
        )

    def _test_words(self, lesson: Lesson) -> list[ft.Control]:
        return [
            self._panel_text("Your problem", size=self.ts(12), muted=True, bold=True),
            self._panel_text(lesson.challenge.prompt, bold=True),
            self._panel_text(
                "No keys are highlighted. Work it out, then check.", size=self.ts(12), muted=True
            ),
        ]

    def _test_buttons(self) -> list[ft.Control]:
        return [
            ft.Button("Check my answer", on_click=lambda _: self.check_test()),
            ft.TextButton("End test", on_click=lambda _: self.stop_lesson()),
        ]

    def _feedback(self) -> ft.Control:
        return ft.Text(
            self.feedback,
            size=self.ts(12),
            color=self.theme.success if self.feedback_ok else self.theme.warning,
            weight=ft.FontWeight.W_600,
        )

    def _collapse_tutorials_button(self) -> list[ft.Control]:
        """In Computer view's second column the tutorials collapse to their title, as the
        panes above them do."""
        if not self.side_shown:
            return []
        collapsed = self.tutorials_collapsed
        return [
            ft.IconButton(
                ft.Icons.CHEVRON_RIGHT if collapsed else ft.Icons.EXPAND_MORE,
                icon_size=18,
                icon_color=self.skin.panel_muted,
                tooltip="Expand the tutorials" if collapsed else "Collapse the tutorials",
                on_click=lambda _: self.toggle_tutorials_collapsed(),
            )
        ]

    def _step_parts(
        self, session: TutorialSession, width: float
    ) -> tuple[list[ft.Control], ft.Row | None, list[ft.Control]]:
        """A lesson in Guide me or Show me: the step and why (or that the lesson is complete),
        the row naming the next key (None when there is none), and what the screen should then
        show with the keys pressed so far, `width` wide."""
        skin = self.skin
        lesson = session.lesson
        layout = self.shown_layout
        total = len(lesson.steps)
        next_row: ft.Row | None = None
        if session.is_complete:
            answer = self.state.answer_text()
            head: list[ft.Control] = [
                self._panel_text("Lesson complete", size=self.ts(15), bold=True),
                self._panel_text(f"Answer: {answer}" if answer else "All steps done."),
            ]
        else:
            step = session.current_step
            assert step is not None
            target = self._target_face() if self.tutorial_mode != "test" else ""
            heading = self._panel_text(
                f"Step {session.step_index + 1} of {total}", size=self.ts(12), muted=True
            )
            heading.key = lesson_box.step_key()  # a new step opens scrolled to it
            head = [
                heading,
                self._panel_text(wording(step.instruction, layout), size=self.ts(14), bold=True),
            ]
            if step.why:
                head.append(
                    self._panel_text(wording(step.why, layout), size=self.ts(12), muted=True)
                )
            if target:
                next_row = ft.Row(
                    [
                        self._panel_text("Next key", size=self.ts(12), muted=True),
                        ft.Container(
                            ft.Text(
                                target,
                                size=self.ts(13),
                                color=skin.target,
                                weight=ft.FontWeight.BOLD,
                            ),
                            border=ft.Border.all(1.5, skin.target),
                            border_radius=6,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                        ),
                    ],
                    data="next",
                )
        expected = session.expected_screen()
        screen: list[ft.Control] = [
            self._panel_text("The screen should then show", size=self.ts(12), muted=True),
            ft.Container(
                ft.Text(
                    expected or "(an empty entry line)",
                    size=self.ts(12),
                    color=skin.lcd_text,
                    font_family=FONT,
                ),
                bgcolor=skin.lcd,
                padding=8,
                border_radius=6,
                width=width,
                data="expected",
            ),
            self._panel_text(
                "Keys so far: " + (" ".join(self.pressed_faces[-8:]) or "none"),
                size=self.ts(11),
                muted=True,
            ),
        ]
        return head, next_row, screen

    def _step_buttons(self) -> ft.Row:
        """Back, Skip step, Restart and End; once the lesson is complete there is no step to
        skip, so Skip step goes."""
        complete = self.session is not None and self.session.is_complete
        skip = (
            [] if complete else [ft.TextButton("Skip step", on_click=lambda _: self.lesson_skip())]
        )
        return ft.Row(
            [
                ft.TextButton("Back", on_click=lambda _: self.lesson_back()),
                *skip,
                ft.TextButton("Restart", on_click=lambda _: self.start_lesson()),
                ft.TextButton("End", on_click=lambda _: self.stop_lesson()),
            ],
            spacing=0,
            wrap=True,
        )

    def _mode_button(self, mode: TutorialMode, label: str) -> ft.Control:
        skin = self.skin
        chosen = self.tutorial_mode == mode
        return ft.Container(
            ft.Text(label, size=self.ts(12), color=skin.page if chosen else skin.panel_text),
            bgcolor=skin.target if chosen else None,
            border=ft.Border.all(1, skin.target),
            border_radius=14,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            on_click=lambda _: self.set_tutorial_mode(mode),
            ink=False,  # not focusable: Tab and Enter must not land on it
            disabled=self.session is not None and not chosen,
        )

    def _speed_button(self, speed: float) -> ft.Control:
        skin = self.skin
        chosen = self.speed == speed
        return ft.Container(
            ft.Text(
                f"{speed:g}×", size=self.ts(12), color=skin.page if chosen else skin.panel_text
            ),
            bgcolor=skin.target if chosen else None,
            border_radius=10,
            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
            on_click=lambda _: self.set_speed(speed),
            ink=False,  # not focusable: Tab and Enter must not land on it
        )

    def set_speed(self, speed: float) -> None:
        self.speed = speed
        self._draw_panel()
        self._save_prefs()

    def set_tutorial_mode(self, mode: TutorialMode) -> None:
        if self.session is not None:
            return
        self.tutorial_mode = mode
        self.feedback = ""
        self._draw_panel()

    def _topic_picker(self, width: float) -> list[ft.Control]:
        """The topic choice above the lesson list, as in Noether and Cauchy: All topics, then
        each topic this calculator has lessons in (none when it has one topic)."""
        topics = topics_in(self.lessons)
        if len(topics) < 2:  # noqa: PLR2004 (one topic is no choice)
            return []
        chosen = self.tutorial_topic if self.tutorial_topic in topics else ALL_TOPICS
        return [
            ft.Dropdown(
                value=chosen,
                options=[ft.DropdownOption(key=t, text=t) for t in (ALL_TOPICS, *topics)],
                on_select=lambda event: self.set_topic(
                    "" if event.control.value in (None, ALL_TOPICS) else str(event.control.value)
                ),
                width=width,
                dense=True,
                disabled=self.session is not None,
                leading_icon=ft.Icon(
                    ft.Icons.FILTER_LIST, size=self.ts(16), color=self.skin.panel_muted
                ),
                tooltip="Topic",
                text_style=ft.TextStyle(color=self.skin.panel_text, size=self.ts(13)),
                data="topic",
            )
        ]

    def set_topic(self, topic: str) -> None:
        """The topic choice: the list shows that topic's lessons. The lesson open stays if it
        is in the topic, else the topic's first lesson is picked. Kept with the preferences."""
        if self.session is not None:
            return
        self.tutorial_topic = topic if topic in topics_in(self.lessons) else ""
        listed = self.listed
        if self.lesson not in listed:
            self.lesson_index = self.lessons.index(listed[0])
        self.feedback = ""
        self._draw_panel()
        self._save_prefs()

    @property
    def listed(self) -> tuple[Lesson, ...]:
        """The lessons the list shows: the chosen topic's, or all of them for All topics."""
        return in_topic(self.lessons, self.tutorial_topic)

    def _pick_lesson(self, event: ft.Event[ft.Dropdown]) -> None:
        value = event.control.value
        for index, lesson in enumerate(self.lessons):
            if lesson.id == value:
                self.lesson_index = index
        self.feedback = ""
        self._draw_panel()

    @property
    def lessons(self) -> tuple[Lesson, ...]:
        """The chosen calculator's lessons, in its own keys."""
        return lessons_for(self.layout, table=self.extra_table)

    @property
    def lesson(self) -> Lesson:
        lessons = self.lessons
        return lessons[min(self.lesson_index, len(lessons) - 1)]

    def start_lesson(self) -> None:
        """Put the student's calculation aside, set the calculator up and begin."""
        self.stop_demo()
        lesson = self.lesson
        if self.saved_before_lesson is None:
            self.saved_before_lesson = self.state.to_dict()
        lesson.prepare(self.state, test=self.tutorial_mode == "test")
        self.session = TutorialSession(lesson, mode=self.tutorial_mode)
        self.session._screens = expected_screens(lesson, self.shown_layout)
        self.pending = []
        self.pressed_faces = []
        self.feedback = ""
        self.refresh()
        if self.tutorial_mode == "show":
            self.page.run_task(self._play)

    def stop_lesson(self) -> None:
        self.stop_demo()
        self.session = None
        self.feedback = ""
        self.pending = []
        if self.saved_before_lesson is not None:
            with contextlib.suppress(DocumentFileError):
                self.state.from_dict(self.saved_before_lesson)
            self.saved_before_lesson = None
        self._show_layout(self.layout, switch_display=False)
        self.refresh()

    def _show_layout(self, layout: Layout, *, switch_display: bool = True) -> None:
        """Draw this layout's keypad and give the calculator its modes (and display)."""
        changed = layout is not self.shown_layout
        self.shown_layout = layout
        self.state.use_layout(
            self._modes(layout),
            linear=layout.linear,
            dialect=layout.dialect,
            model=layout.id,
            switch_display=switch_display,
        )
        if changed:
            self.key_controls = {}
            self.fit()

    def _lesson_done(self) -> None:
        session = self.session
        if session is None:
            return
        if self.tutorial_mode == "guide":
            self.completed.add(session.lesson.key)
            self._save_prefs()
        self.feedback, self.feedback_ok = "Well done: every step is complete.", True

    def lesson_back(self) -> None:
        session = self.session
        if session is None:
            return
        self.stop_demo()
        session.back()
        self._replay_session()

    def lesson_skip(self) -> None:
        """Press the rest of this step's keys for the student."""
        session = self.session
        if session is None or session.is_complete:
            return
        step_index = session.step_index
        while not session.is_complete and session.step_index == step_index:
            key = session.target_key
            assert key is not None
            session.press(key)
            self.state.press(key)
        self.pending = []
        self.feedback = ""
        self.refresh()

    def _replay_session(self) -> None:
        session = self.session
        if session is None:
            return
        session.lesson.prepare(self.state)
        for key in session.keys_done():
            self.state.press(key)
        self.pending = []
        self.feedback = ""
        self.refresh()

    def stop_demo(self) -> None:
        self.demo_run += 1

    def _plan(self) -> list[layouts.Step]:
        session = self.session
        if session is None or session.is_complete:
            return []
        return layouts.plan(self.shown_layout, session.remaining_keys()) or []

    def _target_key(self) -> str | None:
        """The drawn key to press next (the one that glows), on the shown layout."""
        if self.session is None or self.tutorial_mode == "test":
            return None
        steps = self._plan()
        if not steps:
            return None
        presses = steps[0].presses
        if self.pending and len(presses) > 1:
            return presses[1].id  # SHIFT or ALPHA is already waiting
        return presses[0].id

    def _target_face(self) -> str:
        target = self._target_key()
        return self._layout_key(target).face if target else ""

    async def _play(self) -> None:
        """Show me: press the lesson's keys one by one on the shown keypad, each glowing first.
        Over the calculator the box tucks itself away as the first key is pressed, so the keys
        and the screen are seen; the student brings it back at the tab, and it stays."""
        run = self.demo_run
        session = self.session
        first = True
        while session is not None and not session.is_complete and run == self.demo_run:
            self.refresh()
            pause = DEMO_STEP + (DEMO_NEW_STEP if session.key_index == 0 else 0)
            await asyncio.sleep(pause / self.speed)
            if run != self.demo_run or self.session is not session:
                return
            target = self._target_key()
            if target is None:
                return
            if first:
                self.lesson_box.pressed()
                first = False
            self.on_layout_key(self._layout_key(target), from_demo=True)
        if session is not None and session.is_complete and run == self.demo_run:
            self.feedback, self.feedback_ok = "That is the whole lesson. Try Guide me next.", True
            self._draw_panel()

    def check_test(self) -> None:
        session = self.session
        if session is None:
            return
        challenge = session.lesson.challenge
        if challenge.check(self.state):
            self.completed.add(session.lesson.key)
            self._save_prefs()
            self.feedback, self.feedback_ok = "Correct. Well done.", True
        else:
            self.feedback = (
                f"Not yet. Check your keys and try again (the answer is {challenge.answer})."
            )
            self.feedback_ok = False
        self._draw_panel()

    # ------------------------------------------------------------------------------------------
    # storage, files and links (FR-FX-SHR-001 to -006)
    # ------------------------------------------------------------------------------------------

    def _schedule_save(self) -> None:
        if self.session is not None or self.save_pending:
            return  # a lesson never overwrites the student's own work
        self.save_pending = True

        async def save() -> None:
            await asyncio.sleep(SAVE_DELAY)
            self.save_pending = False
            if self.session is None:
                self.shell.write(AUTOSAVE_KEY, self.state.dumps(self.doc_name, compact=True))

        self.page.run_task(save)

    async def _load_state(self) -> None:
        await self.saved.start()
        route = self.shell.route or ""
        fragment = route.lstrip("/")
        if fragment.startswith("doc="):
            try:
                if self.state.open_fragment(fragment):
                    self.saved.unsaved()  # a link's calculator is saved nowhere here yet
                    return
            except DocumentFileError as error:
                self.shell.notice("Share link", f"The link could not be opened: {error}.")
        saved = await self.shell.read_kept(AUTOSAVE_KEY, CURRENT_KEY)
        if saved:
            try:
                self.doc_name = self.state.loads(saved)
            except DocumentFileError:
                self.state = ScientificState()
                self.saved.fresh()
            else:
                self.doc_name = self.saved.current.stored or self.doc_name
        else:
            self.saved.fresh()  # a first visit: nothing to lose yet

    async def _load_prefs(self) -> None:
        text = await self.shell.read(PREFS_KEY)
        if not text:
            return
        try:
            prefs = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(prefs, dict):
            return
        old = prefs.get("theme")  # this app's own theme, before every app shared one
        if old in SKINS and old != DEFAULT_THEME and not self.shell.appearance_saved:
            self.shell.save_appearance(Appearance(old))
        if prefs.get("layout") in LAYOUTS_BY_ID:
            self.layout = self.shown_layout = LAYOUTS_BY_ID[prefs["layout"]]
        self._load_tutorial_prefs(prefs)
        if isinstance(prefs.get("table"), bool):
            self.extra_table = prefs["table"]
        if isinstance(prefs.get("hyp_names"), bool):
            self.hyp_names = prefs["hyp_names"]
        if isinstance(prefs.get("standard_errors"), bool):
            self.standard_errors = prefs["standard_errors"]
        if prefs.get("start") in VIEWS:
            self.start_view = prefs["start"]
        if prefs.get("beside") in BESIDE_CHOICES:
            self.beside_choice = prefs["beside"]
        self._load_side_prefs(prefs)

    def _modes(self, layout: Layout) -> tuple[layouts.CalcModeName, ...]:
        """The layout's modes, with TABLE when the extra is on. A calculation saved or shared in
        TABLE mode switches the extra on, so the table it holds can still be used."""
        if self.state.mode == "TABLE" and layouts.offers_table(layout) and not self.extra_table:
            self.extra_table = True
            self._save_prefs()
        return layouts.modes_for(layout, table=self.extra_table)

    def _set_table(self, *, on: bool) -> None:
        """Settings switched the TABLE extra; off leaves TABLE mode, which would switch it back."""
        self.extra_table = on
        if not on:
            self.state.leave_table()

    def _load_tutorial_prefs(self, prefs: dict[str, object]) -> None:
        """Tutorials as they were left: the lessons finished, the panel on or off, Show me's
        speed and the topic chosen."""
        done = prefs.get("completed")
        if isinstance(done, list):
            self.completed = {item for item in done if isinstance(item, str)}
        panel, speed, topic = (prefs.get(name) for name in ("panel", "speed", "topic"))
        if isinstance(panel, bool):
            self.panel_open = panel
        if isinstance(speed, int | float) and speed in SPEEDS:
            self.speed = float(speed)
        if isinstance(topic, str):
            self.tutorial_topic = topic

    def _load_side_prefs(self, prefs: dict[str, object]) -> None:
        """Computer view's second column as it was left: which panes show, and their sizes."""
        for name in ("display", "keylog"):
            shown = prefs.get(name)
            if isinstance(shown, bool):
                setattr(self, f"{name}_open", shown)
        width = prefs.get("side_width")
        if isinstance(width, int | float):
            self.side_width = max(SIDE_MIN, min(SIDE_MAX, float(width)))
        for name, pane in (
            ("display_height", self.display_pane),
            ("keylog_height", self.keylog_pane),
        ):
            height = prefs.get(name)
            if isinstance(height, int | float):
                pane.height = max(pane.minimum, min(pane.maximum, float(height)))
        height = prefs.get("tutorials_height")
        if isinstance(height, int | float):
            self.tutorials_height = max(TUTORIALS_MIN, float(height))

    def _save_prefs(self) -> None:
        self.shell.write(
            PREFS_KEY,
            json.dumps(
                {
                    "layout": self.layout.id,
                    "completed": sorted(self.completed),
                    "panel": self.panel_open,
                    "speed": self.speed,
                    "topic": self.tutorial_topic,
                    "table": self.extra_table,
                    "hyp_names": self.hyp_names,
                    "standard_errors": self.standard_errors,
                    "start": self.start_view,
                    "beside": self.beside_choice,
                    "display": self.display_open,
                    "keylog": self.keylog_open,
                    "side_width": self.side_width,
                    "display_height": self.display_pane.height,
                    "keylog_height": self.keylog_pane.height,
                    "tutorials_height": self.tutorials_height,
                }
            ),
        )

    # Open, Save and Save as keep calculations by name in this app's storage (`self.saved`,
    # decision 0033); a file on disk comes in and goes out through Import and Export.

    def _dump(self, name: str) -> str:
        return self.state.dumps(name or "Untitled", compact=True)

    def _load_saved(self, text: str, name: str) -> None:
        trial = ScientificState()
        trial.loads(text)  # raises DocumentFileError before anything is replaced
        self.state.from_dict(trial.to_dict())
        self.doc_name = name

    def _saved_changed(self) -> None:
        self.doc_name = self.saved.name
        self.refresh()
        self._schedule_save()

    def open_saved(self, _: object = None) -> None:
        self.stop_lesson()
        self.saved.open()

    def save(self, _: object = None) -> None:
        self.stop_lesson()
        self.saved.save()

    def save_as(self, _: object = None) -> None:
        self.stop_lesson()
        self.saved.save_as()

    def import_file(self, _: object = None) -> None:
        """Import file…: open a `.cassim` file (or an old `.cassim.json` one), asking first if
        work would be lost."""
        self.stop_lesson()
        self.saved.ask_discard(lambda: self.page.run_task(self._import_file))

    async def _import_file(self) -> None:
        try:
            text = await self.shell.pick_file(OPEN_EXTENSIONS, "Import a calculation")
        except UnicodeDecodeError:
            self.shell.notice("Import file", "That file is not a CASSim document.")
            return
        if text is None:
            return
        trial = ScientificState()
        try:
            name = trial.loads(text)
        except DocumentFileError as error:
            self.shell.notice("Import file", f"The file could not be opened: {error}.")
            return
        self.state.from_dict(trial.to_dict())
        self.saved.unsaved()  # not in this app's storage until it is saved
        self.doc_name = name
        self.refresh()
        self._schedule_save()

    async def export_file(self, _: object = None) -> None:
        """Export file…: download the calculation as `<name>.s.cassim` (decision 0049)."""
        self.stop_lesson()
        await self.shell.save_file(
            devices.export_name(self.doc_name, DEVICE_ID),
            self.state.dumps(self.doc_name),
            "Export calculation",
        )

    def open_share_link(self) -> None:
        try:
            url = self.shell.link(self.state.share_fragment(self.doc_name))
        except ValueError:
            self.shell.notice(
                "Share link",
                "This calculation is too big for a link. Use Doc ▸ Export file… and share that.",
            )
            return

        self.shell.share_link(
            url,
            "Anyone who opens this link gets this calculator: its settings, memories, STAT data "
            "and table.",
            self.dialog_width(420),
        )

    def load_example(self, index: int) -> None:
        """Doc > Examples: load one, asking first if work would be lost (SDD-15 section 9.4)."""
        reason = examples.missing(index, self.layout, self._modes(self.layout))
        if reason:
            self.shell.notice("Examples", reason)
            return

        def load() -> None:
            self.stop_lesson()
            load_example(self.state, index)
            self.saved.unsaved()  # an example is not the saved calculation any more
            self.doc_name = "Untitled"
            self.refresh()
            self._schedule_save()

        self.saved.ask_discard(load)

    def new_calculation(self) -> None:
        """Doc > New: a cleared calculator that keeps its settings (Reset all clears those too),
        asking first if work would be lost."""

        def new() -> None:
            self.stop_lesson()
            setup, mode = self.state.setup, self.state.mode
            self.state.reset()
            self.state.setup = setup
            if mode in self.state.allowed_modes:
                self.state.mode = mode
            self.doc_name = "Untitled"
            self.saved.fresh()
            self.refresh()
            self._schedule_save()

        self.saved.ask_discard(new)

    def confirm_reset(self) -> None:
        async def reset() -> None:
            self.stop_lesson()
            self.state.reset()
            self.doc_name = "Untitled"
            self.saved.fresh()
            self.refresh()
            self._schedule_save()

        self.shell.confirm(
            "Reset all?",
            "Clear every setting, memory, STAT data and the table? This cannot be undone.",
            "Reset",
            reset,
        )

    # ------------------------------------------------------------------------------------------
    # dialogs
    # ------------------------------------------------------------------------------------------

    def dialog_width(self, preferred: float) -> float:
        """A dialog's content width: what it would like, or what a narrow window leaves."""
        return dialog_width(self.page, preferred)

    @staticmethod
    def _number_formats(*, eng: bool) -> list[tuple[str, int, str]]:
        """The Number format choices: Norm, Fix and Sci, and ENG where the calculator has it."""
        formats = [("Norm", n, f"Norm {n}") for n in (1, 2)]
        formats += [("Fix", n, f"Fix {n} (decimal places)") for n in range(10)]
        formats += [("Sci", n, f"Sci {n} (significant figures)") for n in range(10)]
        if eng:
            formats += [("Eng", n, f"ENG {n} (powers of 1000)") for n in range(10)]
        return formats

    @staticmethod
    def _choice(value: str, label: str, group: list[ft.RadioGroup]) -> ft.Control:
        """A radio button whose label wraps (a Radio's own label does not, so a long one runs
        off a phone). Tapping the label chooses it too."""

        def pick(_: object) -> None:
            if group:
                group[0].value = value
                _safe_update(group[0])

        return ft.Row(
            [
                ft.Radio(value=value),
                ft.Container(
                    ft.Text(label, size=DIALOG_TEXT), expand=True, on_click=pick, ink=False
                ),
            ],
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    @staticmethod
    def _switch(label: str, *, value: bool) -> tuple[ft.Control, ft.Switch]:
        """A switch whose label wraps (a Switch's own label does not: "Show sinh, cosh and
        tanh on the ke…" was cut off on a Pixel 6, 2026-12-17), and the switch, which keeps
        the label as its `data`. Tapping the label turns it too, as the Switch's own does."""
        switch = ft.Switch(value=value, data=label)

        def turn(_: object) -> None:
            switch.value = not switch.value
            _safe_update(switch)

        row = ft.Row(
            [
                switch,
                ft.Container(
                    ft.Text(label, size=DIALOG_TEXT), expand=True, on_click=turn, ink=False
                ),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return row, switch

    def _learning_switches(self) -> tuple[tuple[ft.Control, ft.Switch], ...]:
        """The sinh names after hyp, and error messages explained (descriptive, the default)."""
        return (
            self._switch("Show sinh, cosh and tanh on the keys after hyp", value=self.hyp_names),
            self._switch("Explain error messages", value=not self.standard_errors),
        )

    def _view_fields(self, width: float) -> tuple[ft.Dropdown, ft.Dropdown]:
        """Settings > View: Start in, and Display beside the keys (Automatic, Always or Never,
        `display_beside`)."""
        start = ft.Dropdown(
            label="Start in",
            value=self.start_view or COMPUTER,
            options=[ft.DropdownOption(key=v.id, text=v.label) for v in STANDARD_VIEWS],
            width=min(240, width),
            dense=True,
        )
        beside = ft.Dropdown(
            label="Display beside the keys",
            value=self.beside_choice,
            options=[ft.DropdownOption(key=key, text=text) for key, text in BESIDE_CHOICES.items()],
            width=min(240, width),
            dense=True,
        )
        return start, beside

    def _set_beside(self, choice: str | None) -> None:
        """Settings > Display beside the keys (kept with the preferences): the calculator is
        laid out again when it changed."""
        choice = choice if choice in BESIDE_CHOICES else AUTOMATIC
        if choice != self.beside_choice:
            self.beside_choice = choice
            self._save_prefs()
            self.fit()

    def open_settings(self) -> None:
        """The SETUP choices as a form (FR-FX-CFG-001 to -005), sized to fit a phone."""
        setup = self.state.setup
        dialect = self.state.dialect
        width = self.dialog_width(420)
        io = "line" if setup.input == "line" else ("math" if setup.output == "math" else "mathline")
        angle = ft.RadioGroup(
            ft.Row(
                [
                    ft.Radio(value=v, label=label)
                    for v, label in (("DEG", "Deg"), ("RAD", "Rad"), ("GRA", "Gra"))
                ],
                wrap=True,
            ),
            value=setup.angle,
        )
        display_group: list[ft.RadioGroup] = []
        display = ft.RadioGroup(
            ft.Column(
                [
                    self._choice("math", "MthIO, MathO: natural input and answers", display_group),
                    self._choice(
                        "mathline", "MthIO, LineO: natural input, linear answers", display_group
                    ),
                    self._choice("line", "LineIO: all on one line", display_group),
                ],
                spacing=0,
            ),
            value=io,
        )
        display_group.append(display)
        formats = self._number_formats(eng=dialect == "sharp" or setup.disp == "Eng")
        number = ft.Dropdown(
            value=f"{setup.disp} {setup.digits}",
            options=[ft.DropdownOption(key=f"{d} {n}", text=text) for d, n, text in formats],
            width=min(260, width),
            dense=True,
        )
        fraction = ft.RadioGroup(
            ft.Row(
                [
                    ft.Radio(value="d/c", label="d/c (improper)"),
                    ft.Radio(value="ab/c", label="a b/c (mixed)"),
                ],
                wrap=True,
            ),
            value=setup.fraction,
        )
        point = ft.RadioGroup(
            ft.Row(
                [
                    ft.Radio(value="dot", label="Dot (1.5)"),
                    ft.Radio(value="comma", label="Comma (1,5)"),
                ],
                wrap=True,
            ),
            value="comma" if setup.comma else "dot",
        )
        frequency_row, frequency = self._switch("STAT frequency column", value=setup.frequency)
        natural = dialect in ("casio", "sx2")  # the extras are for the natural-display calculators
        surds_row, surds = self._switch("Exact surds and π in MathO answers", value=setup.surds)
        table_row, table = self._switch("TABLE mode (MODE 4)", value=self.extra_table)
        (hyp_row, hyp_names), (explained_row, explained) = self._learning_switches()
        extras: list[ft.Control] = [surds_row, table_row] if natural else []
        start, beside = self._view_fields(width)
        where = {
            "ms": "These are the choices on the MODE pages (MODE, pressed again for each page).",
            "sharp": "These are the SET UP menu's choices; DRG also changes the angle unit.",
            "sx2": "These are the SET UP menu's choices (2nd then MODE).",
        }.get(dialect, "These are the SETUP menu's choices (SHIFT then MODE).")
        # CASSim's own, at the bottom: turning a phone (decision 0054)
        turn = self.shell.turn_field() if hasattr(self.shell, "turn_field") else None

        def apply(_: object) -> None:
            new = dataclasses.replace(setup)
            new.angle = "RAD" if angle.value == "RAD" else "GRA" if angle.value == "GRA" else "DEG"
            choice = display.value or "math"
            new.input = "line" if choice == "line" else "math"
            new.output = "math" if choice == "math" else "line"
            disp, digits = (number.value or "Norm 1").split()
            new.disp = (
                "Fix" if disp == "Fix" else "Sci" if disp == "Sci" else "Eng" if disp == "Eng"
                else "Norm"
            )  # fmt: skip
            # a format chosen here has its digits (the TI's FLOAT, kept if untouched, trims)
            new.digits, new.trim = (
                int(digits),
                setup.trim and (new.disp, int(digits)) == (setup.disp, setup.digits),
            )
            new.fraction = "ab/c" if fraction.value == "ab/c" else "d/c"
            new.comma = point.value == "comma"
            self.state.set_frequency(on=bool(frequency.value))
            new.frequency = self.state.setup.frequency
            new.surds = bool(surds.value) if natural else setup.surds
            self.state.setup = new
            if natural:
                self._set_table(on=bool(table.value))
            self.hyp_names, self.start_view, self.standard_errors = (
                bool(hyp_names.value),
                start.value or COMPUTER,
                not explained.value,
            )
            self.page.pop_dialog()
            self._show_layout(self.layout, switch_display=False)  # TABLE joins or leaves MODE
            self.refresh()
            self._save_prefs()
            self._schedule_save()
            self._set_beside(beside.value)
            if turn is not None:
                turn.apply()

        def heading(text: str) -> ft.Text:
            return ft.Text(text, weight=ft.FontWeight.BOLD, size=13)

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Settings"),
                content=ft.Column(
                    [
                        heading("Angle unit"),
                        angle,
                        heading("Input and output"),
                        display,
                        heading("Number format"),
                        number,
                        heading("Fraction answers"),
                        fraction,
                        heading("Decimal point in answers"),
                        point,
                        frequency_row,
                        ft.Text(where, size=12),
                        heading("View"),
                        start,
                        beside,
                        ft.Text(
                            "In Tablet view and on a foldable. Automatic keeps the display "
                            "above the keys unless the keys would be too small.",
                            size=12,
                        ),
                        heading("CASSim extras"),
                        *extras,
                        hyp_row,
                        explained_row,
                        ft.Text(
                            "Extras the calculator itself does not have start off. Exact "
                            "answers apply in MathO; TABLE joins the MODE menu.",
                            size=12,
                        ),
                        *((heading("Phone"), turn.control) if turn is not None else ()),
                    ],
                    tight=True,
                    spacing=6,
                    scroll=ft.ScrollMode.AUTO,
                    width=width,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton("Apply", on_click=apply),
                ],
            )
        )

    def open_appearance(self) -> AppearanceDialog:
        """Appearance: the calculator whose keys to show (FR-FX-UI-005) and the colour theme."""
        calculator = ft.Dropdown(
            label="Calculator",
            value=self.layout.id,
            options=[ft.DropdownOption(key=layout.id, text=layout.title) for layout in LAYOUTS],
            width=self.dialog_width(320),
            dense=True,
        )
        note = ft.Text(
            "The keys are named and arranged like that calculator's, so you can find yours. "
            "CASSim Scientific works the same behind them; see Help for what each model does "
            "differently.",
            size=12,
        )

        def save(appearance: Appearance) -> None:
            self.shell.save_appearance(appearance)
            self.set_layout(calculator.value or layouts.DEFAULT.id, save=False)
            self.apply_theme()
            self._save_prefs()

        return calculator_appearance_dialog(
            self.page,
            self.shell.appearance,
            save,
            extra=[calculator, note],
            on_preview=self.apply_theme,
        )

    def set_layout(self, layout_id: str, *, save: bool = True) -> None:
        """Show another calculator's keys. A lesson in progress ends first."""
        layout = LAYOUTS_BY_ID.get(layout_id, layouts.DEFAULT)
        if self.session is not None:
            self.stop_lesson()
        lesson_id = self.lesson.id if self.lessons else ""
        self.layout = layout
        self.lesson_index = next(
            (i for i, lesson in enumerate(self.lessons) if lesson.id == lesson_id), 0
        )
        self.pending = []
        self._show_layout(layout)
        self.refresh()
        self._schedule_save()
        if save:
            self._save_prefs()

    def open_shortcuts(self) -> None:
        show_shortcuts(
            self.page,
            k.SHORTCUT_HELP,
            "Hover over a key to see its own shortcut. The keypad works with a mouse or touch "
            "as well.",
            self.dialog_width(460),
        )


def mount(shell: Shell) -> ScientificApp:
    return ScientificApp(shell)
