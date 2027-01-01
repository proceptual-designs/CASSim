"""The Nspire's app: its state joined to its views, inside the shell (decision 0032 item 5).

Everything that belongs to the browser (storage, files, the clipboard, links, notices, install
and full screen, the engine worker) is reached through the `Shell` it is mounted with.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import os
import time
from collections import deque
from collections.abc import Callable, Collection
from dataclasses import dataclass, replace

import flet as ft

from cassim import devices
from cassim.app import about, cutout, fold
from cassim.app.appearance import Appearance, calculator_appearance_dialog
from cassim.app.cassim_menu import (
    MARKS,
    STANDARD_VIEWS,
    AppMenu,
    Panel,
    cassim_sections,
    needs_attention_tooltip,
)
from cassim.app.choice import chosen
from cassim.app.cutout import avoiding
from cassim.app.fit import Fitted, fits, reported
from cassim.app.kept import Kept
from cassim.app.keyboard import (
    ARROW_KEYS,
    REPEAT_DELAY,
    in_case,
    key_name,
    repeat_interval,
)
from cassim.app.repaint import repaint_boundary
from cassim.app.saved import SavedDocuments
from cassim.app.shell import BrowserOffers, Shell
from cassim.app.sizes import is_landscape, is_phone, page_is_phone, repick_view, route_view
from cassim.app.system_bars import SteadyResize, steady
from cassim.app.theme import Theme
from cassim.core.results import VariableInfo
from cassim.core.settings import Settings, next_choice
from cassim.device.editor import Editor
from cassim.device.engine import LocalEngine, RemoteSession, local_session
from cassim.device.keys import Action, Binding, keypad_units
from cassim.device.lesson_file import is_tutorial
from cassim.device.menu import MenuItem
from cassim.device.pointer import Pointer
from cassim.device.wizard import Wizard
from cassim.devices.nspire.document import check_app, loads
from cassim.devices.nspire.pages import PAGES, graph_drag, graph_sliders, graph_tools
from cassim.devices.nspire.pages.calculator import (
    Calculator,
    LiveProgram,
    Pending,
    calculator_of,
)
from cassim.devices.nspire.pages.notes import Notes, Words
from cassim.devices.nspire.pages.program import ProgramPage
from cassim.devices.nspire.pages.written import WrittenPage
from cassim.devices.nspire.program_keys import computer_text, keypad_text, typed_text
from cassim.devices.nspire.runner import Runner, Status
from cassim.devices.nspire.ui import soft_keys, tutorials
from cassim.devices.nspire.ui.keypad import STICK_KEY, Keypad
from cassim.devices.nspire.ui.layout import (
    COMPUTER_COLUMN_PADDING,
    COMPUTER_SPLITTER,
    FULL_RESERVE,
    GAP,
    KEY_H,
    MARGIN,
    MIN_HANDHELD_W,
    PHONE_MARGIN,
    SCREEN_H,
    SCREEN_W,
    SIDE_SPLITTER,
    SPLITTER,
    STATUS_H,
    HandheldPlan,
    Sizing,
    clamp_share,
    computer_columns,
    computer_screen_height,
    full_screen_height,
    handheld_plan,
    handheld_width,
    key_span,
    keypad_size,
    split_plan,
    starting_mode,
    tablet_corner,
    tablet_width_for,
)
from cassim.devices.nspire.ui.sidebar import Sidebar
from cassim.devices.nspire.ui.soft_keys import TYPING_ACTIONS
from cassim.devices.nspire.ui.state import (
    COMPUTER_MAX_SIDEBAR,
    COMPUTER_MIN_SIDEBAR,
    SORTER,
    AppState,
    Mode,
    System,
)
from cassim.devices.nspire.ui.views import (
    FONTS,
    POINTER_TICK,
    CalculatorView,
    label_text,
    settings_dialog,
    system_settings_dialog,
    wizard_dialog,
)
from cassim.doc.document import Document
from cassim.doc.library import (
    CURRENT_KEY,
    UNTITLED,
    Current,
    document_fingerprint,
    fingerprint,
    title,
)
from cassim.doc.serialize import (
    OPEN_EXTENSIONS,
    DocumentFileError,
    dumps,
    parse,
    to_dict,
)
from cassim.doc.share import LinkTooLongError, encode, unpack
from cassim.sheet.fileio import read_csv, read_xlsx, write_csv, write_xlsx

# TODO(M2b): a first visit should pick Handheld below about 700 px (decision 0013 item 3).
# Flet fires no resize event at start-up, so this needs a different hook.


TITLE_H = 20  # the screen's title bar, in the handheld's pixels
TYPEAHEAD = 64  # keys kept while the engine works
# A held key's first repeat from the keyboard comes within this: a second at most by its settings
FIRST_REPEAT = 1.1
NATIVE_REPEAT = 0.1  # seconds: an arrow again sooner than this is the keyboard's own repeat
COLUMN_HEADER_H = 32  # a column's header, if shown: its name, to drag
# < and > either side of a resize bar: they fit the bar's width, and are tall for a finger
COLUMN_ARROW_W, COLUMN_ARROW_H = 11, 40
GRIP_FAINT = 0.4  # the Tablet screen's corner grip until the pointer is over it
COMPUTER_PANEL_NAMES = {
    "sidebar": "Controls and pages",
    "workspace": "Calculation",
    "keypad": "Keypad",
}

# The keys of the two texts kept in browser storage, after the device's prefix (`cassim.`).
AUTOSAVE_KEY = "autosave"
HELP_PAGE = "Noether.html"  # docs/wiki/Noether.md, its page on the help site
SYSTEM_KEY = "system"
# The document is saved this long after the last change, not on every key (decision 0031): saving
# writes the whole document, and with sheet data that is too slow to do per key.
AUTOSAVE_DELAY = 0.5  # seconds
SAME_KEY = 0.3  # seconds in which the browser may press the button in focus for a key as well
SETTLE_DELAY = 0.25  # seconds after the last gesture or resize step, graphs are drawn in full
# Keys the hidden text box takes itself while it has the focus. ctrl with Backspace or Delete
# is the box's too: run here as well, the word went and then one more character.
_SINK_TEXTS = {"backspace": "del", "enter": "enter"}


def _sink_text(key: Binding) -> str:
    """What `getKey` gives for a key of the on-screen keyboard."""
    return typed_text(key.arg) if key.action == "insert" else _SINK_TEXTS.get(key.action, "")


# Keys the Program Editor's text box takes itself while it has the focus: typing, moving, selecting
# and its own undo. Others (pages, menus, documents) are still the app's.
_NOTE_KEYS = frozenset(
    {
        "insert", "insert_linear", "backspace", "delete", "tab",
        "shift_tab", "left", "right", "up", "down", "home", "home_key", "end", "select_left",
        "select_right", "select_all", "select_to_start", "select_to_end", "select_word_left",
        "select_word_right", "word_left", "word_right", "delete_word_left", "delete_word_right",
        "copy", "cut", "paste", "undo", "redo", "select_cells",
    }
)  # fmt: skip
_NOTE_REPORTS = frozenset({"box_text", "box_caret", "box_focus"})
LIVE_PAUSE = 0.12  # seconds after a pan or pinch the page showed, before the plot is drawn again
TOUCH_POLL = 0.03  # seconds between looks at whether a finger is down on the plot
FLASH_SECONDS = 2.0  # how long a note such as "Saved" stays in the status line
ARROWS = frozenset(("left", "right", "up", "down"))  # the keypad's arrow keys


@dataclass(frozen=True)
class VariableDeletion:
    calculator: Calculator
    sources: tuple[str, ...]
    names: tuple[str, ...]


NSPIRE_VIEWS = STANDARD_VIEWS


def nspire_menu(
    *,
    view: Mode,
    phone: bool = False,
    avoid_cutout: bool = False,
    home: bool = False,
    shown: Collection[str] = (),
) -> AppMenu:
    """What the Nspire puts in the CASSim menu: its three views, the Keypad (a panel only in
    Computer view; Tablet and Handheld always have it), Tutorials (with it on, only Handheld
    view: SDD-17 section 14), and Avoid cutout on an installed phone (in every view)."""
    handheld = view.device
    keypad, tutorials = "keypad" in shown, "tutorials" in shown  # the panels that are on
    return AppMenu(
        home=home,
        views=NSPIRE_VIEWS,
        view=view.value,
        panels=(
            Panel(
                "keypad",
                "Keypad",
                shown=keypad or handheld,
                enabled=not handheld,
                hint="In Computer view" if handheld else "",
            ),
            Panel("tutorials", "Tutorials", shown=tutorials),
        ),
        only_view=Mode.HANDHELD.value if tutorials else "",
        phone=phone,
        avoid_cutout=avoid_cutout,
        help_key=True,
    )


def cassim_items(offers: BrowserOffers, app: AppMenu) -> tuple[MenuItem, ...]:
    """The CASSim menu's shared sections (SDD-15 section 4) as the Nspire's numbered panel: a
    section after the first starts with a rule, and ✓ and ● mark what is on."""
    return tuple(
        MenuItem(
            item.label,
            "dialog",
            item.action,
            hint=item.shortcut or item.hint,
            enabled=item.enabled,
            mark=MARKS[item.mark] if item.mark and item.on else "",
            rule=number > 0 and index == 0,
        )
        for number, section in enumerate(cassim_sections(offers, app))
        for index, item in enumerate(section)
    )


class App:
    """Wires the state to the views: the top bar, the screen, the keypad and the sidebar."""

    _animating = False  # a slider animation task is running

    draining = False  # running the keys typed while the engine worked
    landscape: bool | None = None  # the window's shape at the last resize
    key_last: tuple[str | None, float] = (None, 0.0)  # the last key the page reported, and when
    key_since = 0.0  # when the first of its repeats came
    sorter_closed = -1.0  # when a key last closed the page sorter
    settle_at = 0.0  # graphs are drawn rough until this time (`rough_for_now`)
    opener_down = False  # an arrow that opens something is down (Ctrl+▲), as far as we know
    trace_shown = False  # a program's trace is laid out, not the screen and the keys
    called = False  # the engine has been called for the pending entry (`kick`)
    mode_control: ft.SegmentedButton | None = None  # the toolbar's

    def __init__(self, shell: Shell, state: AppState, runner: Runner | None = None) -> None:
        page = shell.page
        self.shell = shell
        self.page = page
        self.state = state
        shell.changed = self.on_bridge  # the browser's offers changed
        self.runner = runner  # None: the maths runs in this process, synchronously
        self.status = ft.Text("", size=13, color=shell.theme.status_text)
        # `#/debug` prints results for the e2e tests; the route only, since a preview's host
        # is named after its branch
        self.debug = "debug" in (page.url or "").partition("#")[2]
        self.shown: tuple[int, int] | None = None  # the page last drawn, for the debug PAGE line
        # `#/debug/keytime` shows what each redraw cost in the status line, to measure typing on a
        # Chromebook or phone with no tools (decision 0035 stage 4)
        self.keytime = "keytime" in (page.url or "")
        # the debug SHEET and TRACE lines last printed
        self.sheet_line = self.sheet_selection_line = self.trace_line = self.notes_line = ""
        self.plan: HandheldPlan | None = None  # the last Handheld arrangement
        self.shape: tuple[object, ...] | None = None  # what the layout is built from
        self.holder: ft.Container | None = None  # the splitter's box in a portrait layout
        self._init_splits()
        # a splitter redraw (`resizing`) or a graph redraw (`plot_queued`) is queued: further drag
        # or pinch steps only add up
        self.resizing = self.plot_queued = self.settling = False
        self.first_visit = False  # nothing saved yet: the window size picks the mode
        self.starting = False  # loading the autosave through a remote engine
        self.sheet_file_busy = False
        self.theme = shell.theme
        self.shift = False  # Flet sends no modifiers with a click, so remember the key
        self.arrow_event: ft.KeyboardEvent | None = None
        self.arrow_heard: str | None = None  # the arrow the key listener has heard go down
        self.releases_unheard = False  # it lacks the focus, so it hears no key go down or up
        self.pad_hold: str | None = None
        self.pad_hold_generation = 0
        self.view = self.new_view()
        self.pointer = Pointer()  # steered by the keypad's centre key
        self.ticking = False  # the pointer's timer is running
        self.keypad = self.new_keypad(self.theme)
        self.keypad.refresh()
        self.sidebar = Sidebar(
            state,
            self.refresh,
            self.theme,
            on_delete=self.delete_variables,
        )
        self.toolbar, self.kept_toolbar = ft.Column(spacing=4), Kept[list[ft.Control]]()
        self.layout = ft.Container(expand=True)
        self.tutorials = tutorials.Tutorials(self)
        self.computer_panels: dict[str, ft.Container] = {}
        self.computer_row: ft.Row | None = None
        self.dragged_column: str | None = None  # a column whose header is being dragged
        # Keys typed while the engine works: run in order once it is free, as a handheld keeps
        # them, instead of lost (a key typed just after adding a page or pressing Enter)
        self.typeahead: deque[Binding | str] = deque()
        # Computer view on a phone or tablet: a hidden text box in the toolbar row takes the
        # focus when typing is expected, so the on-screen keyboard opens (see soft_keys)
        self.typing, self.sink = soft_keys.box(
            self.on_sink, lambda has: setattr(self, "sink_focused", has)
        )
        self.sink_focused = False
        # Not quite invisible: Flutter leaves a control with no opacity at all out of the
        # accessibility tree, and with that tree on (a screen reader) typing went nowhere
        self.sink_box = ft.Container(self.sink, width=1, height=1, opacity=0.01)
        self.frame = ft.Column([self.toolbar, self.layout], expand=True)
        # Handheld in full screen or the installed app: the screen fills the height, there is no
        # toolbar row, and a status message (Calculating..., Saved) shows in the title bar
        self.full = False
        # The margin round everything. Not `page.padding`: a change to that after start-up does
        # not reach the page, and a phone needs a thinner margin than a computer.
        self.outer = ft.Container(self.frame, padding=MARGIN, expand=True)
        self._wire_state(shell, state)
        self.variable_undo: list[VariableDeletion] = []
        self.variable_redo: list[VariableDeletion] = []
        state.ask_discard, state.ask_confirm = self.ask_discard, self.ask_confirm
        state.on_new_document = self.on_new_document

    def unmount(self) -> None:
        """Save the current document and release the page owned by this device."""
        self.save_now()
        self.shell.changed = lambda: None
        self.shell.has_unsaved = lambda: False
        self.shell.export_work = None
        self.page.on_keyboard_event = None
        self.page.on_resize = None
        if self.steady is not None:
            self.steady.stop()  # a resize held for the bars, and a report waiting with it
        self.page.on_app_lifecycle_state_change = None
        self._overlay_lesson(over=False)  # the lesson's box, floating over a narrow window
        self.page.controls.clear()

    def _wire_state(self, shell: Shell, state: AppState) -> None:
        state.clipboard_out = shell.copy  # copy and cut also fill the system clipboard
        state.show_dialog = self.show_dialog
        state.cassim_menu = self.cassim_menu
        shell.has_unsaved = self.has_unsaved  # a reload for an update asks first
        shell.export_work = self.export_file
        shell.close_topmost = self.close_topmost  # Back (SDD-15 section 8.5)
        state.show_wizard = self.show_wizard
        state.request_paste = self.request_paste
        state.on_untranslated = lambda said: shell.cannot_translate(
            said, "Noether.html#change-the-language"
        )
        state.save_system = lambda: self.shell.write(SYSTEM_KEY, state.system.dumps())
        self.typing_dialog: ft.AlertDialog | None = None  # its text boxes take the keyboard
        self.appearance_error = ""  # a saved theme that could not be read
        self.saved = ""  # the last text autosaved, so an idle refresh writes nothing
        self.save_at = 0.0  # when the waiting autosave runs (time.monotonic)
        self.save_waiting = False  # a save task is waiting for that time
        # Documents saved by name in this app (FR-DOC-010), with every app's Open and Save
        # (`app/saved.py`, SDD-15 section 9.3), and the open one's link to them
        self.documents = SavedDocuments(
            shell.page,
            shell,
            dump=self.dump_named,
            load=self.load_named,
            changed=self.on_documents_change,
            said=self.said,
            noun="document",
            menu="Doc ▸ File",
            mark=lambda: document_fingerprint(self.state.document),
            on_dialog=self.on_name_dialog,
            suggest=lambda: "" if state.document.name == UNTITLED else state.document.name,
            open_title="Open document",
        )
        self.documents.current = Current(None, document_fingerprint(state.document))
        self.dirty = False  # the document differs from its saved copy (or has none)

    async def start(self, view: Mode | None = None, settings: Settings | None = None) -> None:
        """Open the app. `view` and `settings` (from the command line) override the saved view and
        the settings of the recovered document."""
        self.starting = True  # refresh callbacks can run before the autosave has been recovered
        page = self.page
        page.title = f"{about.product_name()} Noether"
        page.fonts = dict(FONTS)
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = self.theme.background
        page.padding = 0
        page.on_keyboard_event = self.on_key
        self.watch_programs()
        self.steady = steady(page, self.on_resize, self.shell)
        page.on_resize = self.steady.handle
        page.on_app_lifecycle_state_change = self.on_lifecycle
        # Pick the view before the first draw, so the page never shows one view and then swaps
        await self.recover_system()
        self.apply_theme()
        named = route_view(page.url)  # `#/.../computer`: the browser tests' known view
        if view is None and named is not None and not (self.phone and named == Mode.COMPUTER):
            view = Mode(named)
            self.picked = True  # as if picked from the menu: a foldable's split gives way
        if view is not None:
            self.state.mode = view
            self.first_visit = False
        self.arrange()
        # The page's key event never reports Shift on its own, so a listener tracks it for
        # shift+click (decision 0019).
        page.add(
            ft.KeyboardListener(
                self.outer,
                autofocus=True,
                expand=True,
                on_key_down=lambda e: self.keyboard_down(e.key),
                on_key_up=lambda e: self.keyboard_up(e.key),
            )
        )
        if self.appearance_error:
            self.notice("Appearance", self.appearance_error)
        print("CASSIM: UI", flush=True)  # the first screen is on its way (tools/loadtime.py)
        if self.runner is not None:
            self.status.value = "Starting the calculator engine..."
        try:
            await self.recover()
        finally:
            self.starting = False
            self.status.value = ""
        if settings is not None:
            self.state.document.use(settings)
        self.refresh()
        self.offer_shared(self.shell.route)
        print("CASSIM: READY", flush=True)

    def autosave(self) -> None:
        """Save the document AUTOSAVE_DELAY after the last change, so a reload or crash loses
        nothing (FR-DOC-003). Each change pushes the save back; one save task waits for it."""
        if self.starting or self.tutorials.run is not None:
            return  # a lesson's document is never saved: the student's own is put aside
        self.save_at = time.monotonic() + AUTOSAVE_DELAY
        if not self.save_waiting:
            self.save_waiting = True
            self.page.run_task(self.save_later)

    async def save_later(self) -> None:
        while (wait := self.save_at - time.monotonic()) > 0:
            await asyncio.sleep(wait)
        self.save_waiting = False
        self.save_now()

    def save_now(self) -> None:
        """Autosave the document at once, if it changed since the last autosave, and update the
        unsaved-changes marker. This is the working state only: the named copy changes only on
        Save (FR-DOC-010)."""
        if self.tutorials.run is not None:
            return
        data = to_dict(self.state.document)
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if text != self.saved:
            self.saved = text
            self.shell.write(AUTOSAVE_KEY, text)
        self.mark(fingerprint(data))

    def mark(self, printed: str) -> None:
        """Show whether the document (with fingerprint `printed`) has unsaved changes."""
        dirty = printed != self.current.saved
        if dirty != self.dirty:
            self.dirty = dirty
            self.state.doc_title = self.doc_title()
            self.view.set_doc_title(self.state.doc_title)
            self.page.update()

    def doc_title(self) -> str:
        """The title bar's middle: the document's name, or in full screen (no toolbar row) a
        status message while there is one."""
        if self.full and self.status.value:
            return str(self.status.value)
        return title(self.state.document.name, dirty=self.dirty)

    @property
    def current(self) -> Current:
        """The open document's link to its saved copy (`self.documents`)."""
        return self.documents.current

    @current.setter
    def current(self, current: Current) -> None:
        self.documents.current = current

    def remember(self, current: Current) -> None:
        """Link the open document to its saved copy (or to none) and keep that with the
        autosave, so the name and the marker survive a reload."""
        self.documents.remember(current)
        self.on_documents_change(redraw=False)

    def on_documents_change(self, *, redraw: bool = True) -> None:
        """The open document or its link changed (saved, opened, deleted): the title's marker."""
        self.dirty = document_fingerprint(self.state.document) != self.current.saved
        self.state.doc_title = self.doc_title()
        if redraw:
            self.refresh()

    def dump_named(self, name: str) -> str:
        """The document as saved under `name`, which becomes its name."""
        document = self.state.document
        document.name = name
        return json.dumps(to_dict(document), ensure_ascii=False, separators=(",", ":"))

    async def load_named(self, text: str, name: str) -> None:
        """Open a saved document: replayed by this app's engine (a DocumentFileError, which is a
        ValueError, if it cannot be)."""
        self.replace(await self.read(text))
        self.state.document.name = name

    def said(self, text: str) -> None:
        self.flash(text)
        if self.debug:
            print(f"CASSIM: SAVED {self.current.stored}", flush=True)

    def on_name_dialog(self, dialog: ft.AlertDialog | None) -> None:
        """Save as is open: its name box takes the keys, not the calculator."""
        self.typing_dialog = dialog

    async def recover_system(self) -> None:
        """Reopen the saved System Settings, if any, and pick the view to start in. A phone is
        always in Handheld, whatever start view was saved; with nothing saved, the window's size
        picks the view (and keeps picking it as the window changes, until a view is chosen)."""
        self.appearance_error = await self.shell.load_appearance()
        await self.tutorials.load()
        saved = await self.shell.read(SYSTEM_KEY)
        if saved is not None:
            self.state.system = System.loads(saved)
            self.adopt_zoom()
            start = self.state.system.start_mode
            self.first_visit = start is None  # the window's size picks it until one is chosen
            self.state.mode = (
                starting_mode(self.page.width, self.page.height)
                if self.phone or start is None
                else start
            )
        else:
            self.first_visit = True
            self.state.mode = starting_mode(self.page.width, self.page.height)

    async def recover(self) -> None:
        """Reopen the autosaved document, if it is readable."""
        await self.documents.store.index()  # read now, so the dialogs can check names at once
        self.state.doc_title = self.doc_title()
        text = await self.shell.read_kept(AUTOSAVE_KEY, CURRENT_KEY)
        if text is None:
            # nothing kept: a new document, which opens on the list of applications. Not for
            # the end-to-end tests (`#/debug`), which start typing into a Calculator at once.
            if not self.debug:
                self.state.choose_first_page()
            return
        try:
            self.replace(await self.read(text))
            self.saved = text
            link = await self.shell.read(CURRENT_KEY)
            current = Current.loads(link)
            if link is None:  # an autosave from before named documents: count it as saved
                current.saved = document_fingerprint(self.state.document)
            self.current = current
            self.dirty = document_fingerprint(self.state.document) != current.saved
            self.state.doc_title = self.doc_title()
            if self.debug:  # the end-to-end tests check what came back
                count = sum(len(problem.pages) for problem in self.state.document.problems)
                print(f"CASSIM: RECOVERED {count} pages", flush=True)
        except DocumentFileError:
            return  # a damaged autosave is ignored, and overwritten by the next change

    def body_size(self) -> tuple[float, float]:
        """The screen's room under its title bar, for a page that draws to size (the sheet)."""
        state = self.state
        title = state.px(TITLE_H)
        if state.mode.device:
            view = self.view.control
            width = view.width or state.px(SCREEN_W) / self.text_zoom
            return width, (view.height or state.px(SCREEN_H) / self.text_zoom) - title
        widths, _ = computer_columns(
            self.page.width,
            state.system.computer_sidebar_width,
            state.system.computer_keypad_width,
            keypad_visible=state.system.computer_keypad,
        )
        height = self.view.control.height or computer_screen_height(self.page.height)
        return max(widths["workspace"], 200.0), max(height - title, 120.0)

    def refresh(self) -> None:
        start = time.perf_counter()
        graphs = self.state.graphs
        if graphs is not None and graph_sliders.animating(graphs) and not self._animating:
            self._animating = True
            self.page.run_task(self.animate)
        self.state.prepare()  # a sheet takes the engine's replies first
        self.state.doc_title = self.doc_title()
        self.autosave()
        if self.state.tracing != self.trace_shown:  # it takes the place of the screen and keys
            self.arrange()
        self.view.refresh()
        self.view.show_pointer(self.pointer)
        self.tutorials.draw()
        self.keypad.glow = self.tutorials.glowing()
        self.keypad.refresh()
        if self.state.mode is Mode.COMPUTER:  # the sidebar is not shown in Tablet or Handheld
            self.sidebar.refresh()
        self.place_status()
        built = time.perf_counter()
        self.page.update()
        self.view.follow_selection()
        if self.keytime:
            self.show_key_time((built - start) * 1000, (time.perf_counter() - built) * 1000)
        if self.debug:  # tools/switchtime.py times a page change by this line (NFR-PERF-006)
            document = self.state.document
            here = (document.problem, document.page)
            if here != self.shown:
                self.shown = here
                build = (built - start) * 1000
                send = (time.perf_counter() - built) * 1000
                print(
                    f"CASSIM: PAGE {here[0] + 1}.{here[1] + 1} build={build:.0f} send={send:.0f}",
                    flush=True,
                )
            self.print_sheet()
            self.print_notes()
            self.print_trace()
        self.kick()
        self.drain_typeahead()

    def drain_typeahead(self) -> None:
        """Run the keys typed while the engine worked, in order, until one sends an entry to
        the engine again (the rest wait for that run)."""
        if self.draining:
            return  # a key's own redraw: the loop below goes on
        self.draining = True
        try:
            while self.typeahead and not self.busy and not self.engine_owed():
                if self.typing_dialog is not None and self.typing_dialog.open:
                    self.typeahead.clear()  # keys meant for the screen do not go behind a dialog
                    break
                key = self.typeahead.popleft()
                if isinstance(key, str):
                    self.press(key)
                elif key.action == "paste":  # reads the clipboard: the rest wait for it
                    self.page.run_task(self.run_binding, key)
                    break
                elif key.action in ("undo", "redo") and self.variable_history_action(key.action):
                    self.refresh()
                else:
                    self.pointer.hide()
                    self.state.run(key)
                    self.refresh()
        finally:
            self.draining = False

    def engine_owed(self) -> bool:
        """An entry is waiting for the engine (Enter was pressed, the run not started yet), or is
        with it. A slow phone handles more keys before the run starts: they must wait, or they
        change the entry line that the answer is filed beside."""
        calculator = calculator_of(self.state.document.current)
        return calculator is not None and calculator.pending is not None

    def show_key_time(self, build: float, send: float) -> None:
        """The last redraw's cost in the status line and the console (`CASSIM: KEY`): `build` is
        Python making the controls, `send` is Flet working out what changed and sending it. The
        browser's own drawing time comes after both and is not in either."""
        self.status.value = f"build {build:.0f} ms, send {send:.0f} ms"
        print(f"CASSIM: KEY build={build:.0f} send={send:.0f}", flush=True)
        with contextlib.suppress(RuntimeError):  # not on a page (the tests' stand-in page)
            self.status.update()

    def place_status(self) -> None:
        """The status line goes in the toolbar row, or in full screen (which has no toolbar row)
        in the middle of the screen's title bar, in place of the name while it has something to
        say."""
        if self.full:
            self.toolbar.controls = []
        else:
            # The hidden text box is on the page only where it is used (Computer view by
            # touch). In the other views it could still take the focus (Flutter gives the
            # focus to a text box when what had it goes away), and on a phone that opened the
            # phone's own keyboard over the keypad and shrank the view (Simon, 2026-11-30).
            sink = [self.sink_box] if self.soft_keyboard else []
            self.toolbar.controls = [*self.toolbar_controls(), self.status, *sink]
        self.state.doc_title = self.doc_title()
        self.view.set_doc_title(self.state.doc_title)

    def print_trace(self) -> None:
        """`CASSIM: TRACE 1 points=0`: the traced x (`off` with no trace on) and how many points
        a trace has left on the page, when that changes. The end-to-end tests wait for it, as
        the trace is drawn on the plot's canvas, with nothing to read."""
        graphs = self.state.graphs
        if graphs is None:
            return
        tools = graphs.tools
        tracing = tools.tool in graph_tools.TRACE_TOOLS and tools.trace_x is not None
        x = f"{tools.trace_x:.6g}" if tracing else "off"
        points = sum(item.kind == "point" for item in graphs.objects)
        line = f"{x} points={points}"
        if line != self.trace_line:
            self.trace_line = line
            print(f"CASSIM: TRACE {line}", flush=True)

    def print_sheet(self) -> None:
        """`CASSIM: SHEET A2 16`: the cursor's cell and what it shows, when that changes. The
        end-to-end tests read the sheet this way; its canvas has nothing to read."""
        sheet = self.state.sheet
        if sheet is None:
            return
        screen = sheet.screen()
        line = f"{screen.address} {screen.cells.get(sheet.cursor, ('', False))[0]}".strip()
        if line != self.sheet_line:
            self.sheet_line = line
            print(f"CASSIM: SHEET {line}", flush=True)
        selection = screen.address if screen.selection is not None else ""
        if selection != self.sheet_selection_line:
            self.sheet_selection_line = selection
            print(f"CASSIM: SHEET SELECTION {selection or 'NONE'}", flush=True)

    def print_notes(self) -> None:
        """`CASSIM: NOTES 1:2 'a '[2+3 ▶ 5]'b'`: the cursor (block and place) and each block of a
        Notes page, when they change. The end-to-end tests check typing with it."""
        notes = self.state.notes
        if not isinstance(notes, Notes):
            return
        shown = ""
        for block in notes.blocks:
            if isinstance(block, Words):
                shown += repr(block.text)
                continue
            answer = f" {block.attributes.symbol} {block.output}" if block.output else ""
            shown += f"[{block.line}{answer}]"
        line = f"{notes.current}:{notes.place.pos} {shown}"
        if line != self.notes_line:
            self.notes_line = line
            print(f"CASSIM: NOTES {line}", flush=True)

    # ---- the engine -------------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        """Keys have to wait. Not while a program asks something: they are its dialog's."""
        return (
            self.starting
            or self.sheet_file_busy
            or (self.runner is not None and not self.runner.idle and not self.asking)
            or (self.engine_owed() and not self.running)
        )

    @property
    def asking(self) -> bool:
        """The running program's dialog is open."""
        calculator = calculator_of(self.state.document.current)
        return self.live is not None and calculator is not None and calculator.question is not None

    @property
    def running(self) -> bool:
        """An entry is being calculated, so Esc can cancel it."""
        return self.runner is not None and self.runner.status is Status.BUSY

    async def read(self, text: str) -> Document:
        """A document from its text, replayed by whichever engine this app uses. Another app's
        document is refused by name first, here, so the worker's load says the same."""
        check_app(text)
        return loads(text) if self.runner is None else await self.runner.load(text, PAGES)

    def replace(self, document: Document) -> None:
        self.variable_undo.clear()
        self.variable_redo.clear()
        self.state.replace_document(document)
        if self.runner is not None:
            self.runner.retain(document)

    def kick(self) -> None:
        """Start whatever the engine owes the screen: a queued entry, or queued settings."""
        runner = self.runner
        if self.sheet_file_busy or runner is None or not runner.idle:
            return
        calculator = calculator_of(self.state.document.current)
        if calculator is not None and calculator.pending is not None:
            if not self.called:  # a second redraw before the run starts would run it twice
                self.called = True
                self.page.run_task(self.run_pending, calculator)
        elif runner.dirty(self.state.document):
            self.page.run_task(self.run_sync)

    async def run_pending(self, calculator: Calculator) -> None:
        assert self.runner is not None
        self.called = False  # from here the runner is busy until the entry is finished
        self.say("Calculating... press Esc to cancel")
        finished = await self.runner.evaluate(calculator)
        if self.debug:  # the end-to-end tests read the canvas app through the console
            history = calculator.history
            shown = history[-1].result.text if finished and history else ""
            print("CASSIM: RESULT " + shown if finished else "CASSIM: CANCELLED", flush=True)
        self.status.value = "" if finished else "Cancelled"
        self.refresh()

    async def animate(self) -> None:
        """Step the page's animated sliders while any runs (graphs3 D16), a step when the
        engine has drawn the last."""
        try:
            while True:
                await asyncio.sleep(graph_sliders.ANIMATION_TICK)
                graphs = self.state.graphs
                if graphs is None or not graph_sliders.animating(graphs):
                    return
                if self.runner is not None and not self.runner.idle:
                    continue
                self.state.run_action("graphs", "slider_tick")
                self.refresh()
                self.kick()
        finally:
            self._animating = False

    async def run_sync(self) -> None:
        assert self.runner is not None
        await self.runner.sync(self.state.document)
        self.refresh()

    def watch_programs(self) -> None:
        """Draw what a running program shows as it runs."""
        if self.runner is not None:
            self.runner.on_news = self.live_news

    @property
    def live(self) -> LiveProgram | None:
        """The program running now, if the engine has come to one."""
        calculator = calculator_of(self.state.document.current)
        return calculator.live if calculator is not None and self.running else None

    def live_news(self) -> None:
        """The running program has shown something, or waits."""
        live = self.live
        if live is not None:
            self.status.value = "Running... Ctrl+C stops" if live.reads_keys else "Running..."
            if self.debug:
                print(f"CASSIM: LIVE {len(live.lines)} {(live.lines or [''])[-1]}", flush=True)
        self.refresh()

    def tell_program(self, key: str) -> bool:
        """Give the running program a key, by its `getKey` text. False when it reads none."""
        live = self.live
        if live is None or not live.reads_keys:
            return False
        if key:
            live.tell({"kind": "key", "text": key})
        return True

    def stop_program(self) -> None:
        """The Stop button, Ctrl+C, and Esc in a program that does not read keys."""
        if self.runner is not None and self.running:
            self.typeahead.clear()
            self.page.run_task(self.runner.stop)

    async def cancel(self) -> None:
        assert self.runner is not None
        self.say("Cancelling... restarting the calculator")
        await self.runner.cancel()
        self.status.value = ""
        if self.debug:
            print("CASSIM: RESTARTED", flush=True)
        self.refresh()

    def press(self, name: str) -> None:
        self.tutorials.frame.key(quiet=name in self.state.keypad_keys.modifiers)
        if self.busy and not self.typeahead and self._latch(name):
            self.refresh()  # [ctrl] lights at once while the engine works: it runs nothing
            return
        if self.busy:
            layer = self.state.pending or ""
            if self.live is not None and layer == "ctrl" and name == "c":
                self.state.clear_pending()
                self.stop_program()
            elif self.tell_program(keypad_text(name, layer)):
                self.state.clear_pending()
            elif name == "esc":
                self.typeahead.clear()
                if self.live is not None:
                    self.stop_program()
                elif self.running:
                    self.page.run_task(self.cancel)
            else:
                self.keep(name)  # a keypad key, run when the engine is free
            return
        if self.pointer.visible and name in ARROWS:
            if self.state.pending == "ctrl":
                # the pointer moved after ctrl: ctrl ends, and this arrow is used up (run 10,
                # R10-N8: the first arrow after ctrl did nothing, and a later click selected)
                self.state.clear_pending()
                self.refresh()
                return
            graphs = self.state.graphs
            if graphs is not None and graph_drag.would_refuse(graphs, name):
                # a curve selected: the tip shows by the pointer, which stays (R10-N7)
                self.state.press_keypad(name)
                self.refresh()
                return
        if name not in self.state.keypad_keys.modifiers:
            # a key press puts the pointer away; ctrl stays for a ctrl+click (R9-G1)
            self.pointer.hide()
        self.state.press_keypad(name)
        self.refresh()

    def _latch(self, name: str) -> bool:
        """Whether `name` is a keypad modifier that only latches now ([ctrl] or [shift], not
        a pair such as ctrl then shift that is a key of its own); it is pressed if so. Queued
        behind other keys it would change them, so it waits with them instead."""
        keys = self.state.keypad_keys
        pending = keys.pending
        if name not in keys.modifiers or (pending and f"{pending}+{name}" in keys.keymap):
            return False
        self.state.press_keypad(name)
        return True

    def hold_keypad_arrow(self, name: str, down: bool) -> None:
        if not down:
            if self.pad_hold == name:
                self.pad_hold = None
                self.pad_hold_generation += 1
            return
        # Held from before the press: the press may let it go (a lesson's next step redraws the
        # keypad, whose key would never hear the finger lift), and then it must not repeat
        self.pad_hold = name
        self.pad_hold_generation += 1
        generation = self.pad_hold_generation
        pending = self.state.pending
        self.press(name)
        if self.pad_hold_generation != generation:
            return  # let go during the press
        if self.busy or pending:
            self.pad_hold = None
            return
        self.page.run_task(self._repeat_keypad_arrow, name, generation)

    async def _repeat_keypad_arrow(self, name: str, generation: int) -> None:
        started = time.monotonic()
        await asyncio.sleep(REPEAT_DELAY)
        while self.pad_hold == name and self.pad_hold_generation == generation and not self.busy:
            self.state.held = time.monotonic() - started
            self.press(name)
            self.state.held = 0.0
            await asyncio.sleep(repeat_interval(time.monotonic() - started))

    def press_cassim(self) -> None:
        if self.busy:
            return
        ctrl = self.state.pending == "ctrl"
        self.state.clear_pending()
        if ctrl and self.installable:
            self.install()
        else:
            self.state.run_action("open_menu", "cassim")
        self.refresh()

    # ---- the pointer that the keypad's centre key steers -----------------------------------

    def on_stick(self, event: str, dx: float, dy: float) -> None:
        """The centre key as a joystick (see `Keypad.on_stick`). A tap with the pointer showing
        clicks where it is; with it hidden, the key does its usual `select`. After the keypad's
        ctrl, or held down (`hold`), the click is a ctrl+click: on a Graphs page it takes hold
        of what is under the pointer, where a plain click only selects it (run 9, R9-G1)."""
        pointer = self.pointer
        if event in ("tap", "hold"):
            place = pointer.click()
            ctrl = event == "hold" or self.state.pending == "ctrl"
            if place is None:  # a slow press (`hold`) selects too (batch review)
                self.press(STICK_KEY)
            elif not self.busy:
                if ctrl:
                    self.state.clear_pending()
                if not self.view.click_at(*place, ctrl=ctrl):
                    # no hit test on this page, or its sizes not in yet: select as before
                    self.state.press_keypad(STICK_KEY)
                self.refresh()
                self.view.pointer_moved(*place, moved=False)  # the arrow for what it now holds
                self.show_pointer()
            return
        if event == "start":
            self._pointer_ends_ctrl()
            pointer.touchpad = self.state.system.touchpad_pointer
            pointer.resize(*self.body_size())
            pointer.press()
            if self.view.measuring:
                self.show_pointer()
            else:  # redraw once with the history reporting its sizes, for clicks
                self.view.measuring = True
                self.refresh()
            if not self.ticking:
                self.page.run_task(self.steer)
        elif event == "move":
            self._pointer_ends_ctrl()
            pointer.drag(dx, dy)
        else:
            pointer.release()

    def _pointer_ends_ctrl(self) -> None:
        """Moving the pointer ends a waiting ctrl, so a later click only selects (run 10,
        R10-N8); a ctrl+click is ctrl, then the centre key with no move between."""
        if self.state.pending == "ctrl" and not self.busy:
            self.state.clear_pending()
            self.refresh()

    def pointer_moved(self) -> None:
        """The pointer moved: a page that follows it (a Graphs page: what the pointer holds goes
        with it, and the arrow shows what a click there would take) is told, as of a mouse."""
        pointer = self.pointer
        if pointer.visible and not self.busy:
            self.view.pointer_moved(pointer.x, pointer.y)

    def show_pointer(self) -> None:
        """Send only the arrow: a whole refresh per step would be far too slow on a phone."""
        self.view.show_pointer(self.pointer)
        with contextlib.suppress(RuntimeError):  # not on a page (the tests' stand-in page)
            self.view.pointer.update()

    async def steer(self) -> None:
        """Move the pointer while it shows; the loop ends when it hides."""
        self.ticking = True
        try:
            last = time.monotonic()
            while self.pointer.visible:
                await asyncio.sleep(POINTER_TICK)
                now = time.monotonic()
                if self.pointer.step(now - last):
                    self.pointer_moved()
                    self.show_pointer()
                last = now
            self.show_pointer()  # hidden by a key press between steps
        finally:
            self.ticking = False
            self.view.measuring = False  # the next refresh stops the size reports

    def on_lifecycle(self, e: ft.AppLifecycleStateChangeEvent) -> None:
        """A key-up is lost when the window loses focus, so drop Shift then. A tab that is hidden
        may be closed without warning, so a waiting autosave is done at once."""
        if e.state is not ft.AppLifecycleState.RESUME:
            self.shift = False
            self.arrow_event = None
            self.arrow_heard = None
            self.releases_unheard = False
            self.opener_down = False
            self.pad_hold = None
            self.pad_hold_generation += 1
        if e.state in (ft.AppLifecycleState.HIDE, ft.AppLifecycleState.PAUSE) and self.save_waiting:
            self.save_now()

    def track_shift(self, key: str, *, down: bool) -> None:
        if "shift" in key.lower():
            self.shift = down

    def keyboard_down(self, key: str) -> None:
        self.track_shift(key, down=True)
        self.releases_unheard = False
        if key_name(key) in ARROW_KEYS:
            self.arrow_heard = key_name(key)
        if any(modifier in key.lower() for modifier in ("shift", "control", "alt", "meta")):
            self.arrow_event = None

    def keyboard_up(self, key: str) -> None:
        self.track_shift(key, down=False)
        if key_name(key) == self.arrow_heard:
            self.arrow_heard = None
        if key_name(key) in ARROW_KEYS:
            self.opener_down = False
        released_arrow = self.arrow_event is not None and key_name(key) == key_name(
            self.arrow_event.key
        )
        if released_arrow or any(
            modifier in key.lower() for modifier in ("shift", "control", "alt", "meta")
        ):
            self.arrow_event = None

    async def repeat_arrow(self, event: ft.KeyboardEvent) -> None:
        started = time.monotonic()
        await asyncio.sleep(REPEAT_DELAY)
        if self.arrow_event is not event:
            return  # let go already, or another key is down
        heard, self.arrow_heard = self.arrow_heard, None  # it vouches for this press alone
        if heard != key_name(event.key):
            # The listener reports releases only while it has the focus, which a menu can keep. It
            # did not hear this press, so it would not hear the release: one tap would run away
            # and later taps be taken for its repeats. The keyboard's own repeats count instead.
            self.arrow_event = None
            self.releases_unheard = True
        while self.arrow_event is event:
            if not self.busy:  # a held arrow does not pile up keys while the engine works
                self.state.held = time.monotonic() - started
                await self._handle_key(event)
                self.state.held = 0.0
            await asyncio.sleep(repeat_interval(time.monotonic() - started))

    def show_wizard(self, wizard: Wizard) -> None:
        self.typing_dialog = wizard_dialog(
            self.page, self.state, wizard, self.refresh, problem_colour=self.theme.problem_text
        )

    async def on_key(self, e: ft.KeyboardEvent) -> None:
        key = key_name(e.key)
        (last, at), now = self.key_last, time.monotonic()
        self.key_last = (key, now)
        repeated = last == key and now - at < NATIVE_REPEAT
        if not repeated:
            self.key_since = now
        if key in ARROW_KEYS and self._opens(e):
            # Ctrl+▲ opens the page sorter and closes it, so it acts once however long it is held.
            # Repeated like an arrow, it went from one to the other, and for ever if the release
            # was not heard (Simon, 2026-12-29)
            self.arrow_event = None
            held = self.opener_down and self.arrow_heard == key and now - at < FIRST_REPEAT
            if not repeated and not held:
                self.opener_down = True
                await self._handle_key(e)
            return
        if key in ARROW_KEYS and self.releases_unheard and self.busy and repeated:
            return  # the keyboard's own repeats do not pile up while the engine works
        if key in ARROW_KEYS and not self.releases_unheard:
            if self.arrow_event is not None and key_name(self.arrow_event.key) == key:
                return  # native key-repeat must not restart our slower, accelerated repeat timer
            self.arrow_event = e
        elif self.arrow_event is not None:
            self.arrow_event = None
        self.state.held = now - self.key_since  # the keyboard's own repeats
        sorting = self.state.sorting
        await self._handle_key(e)
        if sorting and not self.state.sorting:
            self.sorter_closed = time.monotonic()  # the page's drawing took its own time
        self.state.held = 0.0
        if self.arrow_event is e:
            self.page.run_task(self.repeat_arrow, e)

    def _opens(self, e: ft.KeyboardEvent) -> bool:
        """Whether an arrow, with Ctrl, opens something and does not move."""
        binding = self.state.binding_for(e.key, shift=e.shift, ctrl=e.ctrl, alt=e.alt, meta=e.meta)
        return binding is not None and binding.action in ("dialog", "open_menu")

    def _caps_key(self, binding: Binding) -> bool:
        """Whether this was the Caps Lock key and the page has said which way it went, so the
        app is not to turn the lock over itself: only CAPS in the title bar changes."""
        if binding.action != "caps" or self.shell.caps_lock is None:
            return False
        self.refresh()
        return True

    async def _handle_key(self, e: ft.KeyboardEvent) -> None:
        state = self.state
        state.caps_heard(self.shell.caps_lock)
        if self.typing_dialog is not None and self.typing_dialog.open:
            return  # keys typed into a dialog's boxes are not calculator keys
        form = state.screen_form
        if form is not None and form.keyboard:
            return  # the on-screen dialog's box is a text field for now: it has the keys
        self.shift = e.shift
        binding = state.binding_for(e.key, shift=e.shift, ctrl=e.ctrl, alt=e.alt, meta=e.meta)
        if binding is None or self._caps_key(binding):
            return
        self.tutorials.frame.key()
        if binding.action == "escape":
            state.clear_pending()
        in_sink = self.sink_focused and self.soft_keyboard
        if in_sink and soft_keys.takes(self.sink, self.typing, binding.action):
            return  # typed into the hidden box: on_sink turns it into keys
        notes = state.notes
        covered = state.covered  # a dialog or a menu over the page has the keys
        if notes is not None and notes.focused and not covered and self._box_takes(notes, binding):
            return
        if self.busy:
            await self._key_while_busy(binding, e)
            return
        await self.run_binding(binding)

    def _box_takes(self, notes: WrittenPage, binding: Binding) -> bool:
        """Whether the page's text box has the key: a Notes page's hidden one reports what was
        typed (`on_note_keys`), and the Program Editor's keeps it itself."""
        if isinstance(notes, Notes):
            return self.view.notes_view.takes(binding.action)
        return binding.action in _NOTE_KEYS

    async def _key_while_busy(self, binding: Binding, e: ft.KeyboardEvent) -> None:
        """Ctrl+C stops a program, and one that reads keys has the others. Otherwise Esc cancels
        the run and what was typed after it, and other keys wait."""
        name = key_name(e.key, shift=e.shift, ctrl=e.ctrl, alt=e.alt, meta=e.meta)
        name = in_case(name, caps=self.state.caps)
        text = computer_text(name or "")
        live = self.live is not None
        escape = binding.action == "escape"
        if live and (binding.action == "copy" or (escape and not self.tell_program(text))):
            self.stop_program()
        elif live and (escape or self.tell_program(text)):
            pass  # it is the program's
        elif not escape:
            self.keep(binding)
        else:
            self.typeahead.clear()
            if self.running:
                await self.cancel()
            else:
                self.refresh()

    async def run_binding(self, binding: Binding) -> None:
        """One key, typed now or kept while the engine worked."""
        if binding.action == "paste":  # the system clipboard may hold text from elsewhere
            binding = Binding("paste", await self.shell.pasted())
        if binding.action in ("undo", "redo") and self.variable_history_action(binding.action):
            self.refresh()
            return
        self.pointer.hide()
        self.state.run(binding)
        self.refresh()

    def keep(self, key: Binding | str) -> None:
        """Keep a key typed while the engine works; when the queue is full, later keys are
        refused rather than the first ones lost."""
        if len(self.typeahead) < TYPEAHEAD:
            self.typeahead.append(key)

    # ---- the on-screen keyboard (Computer view on a phone or tablet) --------------------------

    @property
    def soft_keyboard(self) -> bool:
        return self.state.mode is Mode.COMPUTER and self.shell.offers.touch

    def on_sink(self, event: ft.Event[ft.TextField] | None = None) -> None:
        """Keys typed on the on-screen keyboard reach the calculator."""
        keys = soft_keys.heard(self.sink, self.typing, event)
        if keys:
            self.tutorials.frame.key()
        if self.busy:
            for key in keys:
                if not self.tell_program(_sink_text(key)):
                    self.keep(key)
            return
        for binding in keys:
            if binding.action in ("undo", "redo") and self.variable_history_action(binding.action):
                continue
            self.state.run(binding)
        self.refresh()

    def on_note_keys(self, keys: list[Binding]) -> None:
        """What was typed on a Notes page."""
        for key in keys:
            if self.busy:
                self.keep(key)
            else:
                self.state.run(key)
        self.refresh()

    def offer_keyboard(self, action: str) -> None:
        """After a tap where typing goes, open the on-screen keyboard."""
        if self.debug and action in TYPING_ACTIONS:
            print(f"CASSIM: KEYBOARD {action} touch={self.soft_keyboard}", flush=True)
        if action in TYPING_ACTIONS and self.soft_keyboard:
            self.page.run_task(self.sink.focus)

    def request_paste(self) -> None:
        self.page.run_task(self.paste_from_clipboard)

    async def paste_from_clipboard(self) -> None:
        """Paste the system clipboard into the entry line (the keypad's ctrl+v)."""
        self.state.paste_text(await self.shell.pasted())
        self.refresh()

    def act(self, action: Action, arg: str = "") -> None:
        if action == "box_focus" and self.state.notes is not None and self.state.covered:
            # A press on the dialog over the page took the keyboard from its text box. Drawn again
            # now, the dialog would have a new button under the finger, and the press would be lost
            self.state.notes.focus(arg)
            return
        # A Notes box's reports only record what the box already shows: dropping them while the
        # engine works would lose typing when an answer comes back and the boxes are redrawn.
        if self.busy and action not in _NOTE_REPORTS:
            if action == "graphs_gesture" and self.view.graphs_view.take_live_done():
                # the page moved the plot, but the window stays: draw it again as it is
                self.redraw_plot_soon()
            elif action == "menu_pick" and self.state.menu is not None and not self.typeahead:
                # A menu's row chosen while the engine works waits, as a key does. With something
                # waiting already, the menu may have changed before its turn: that tap is dropped,
                # like the others, which mean a place on a screen about to be redrawn.
                self.keep(Binding(action, arg))
            return
        if action == "statistics_eval":
            self.page.run_task(self.run_statistics_eval, arg)
            return
        self.state.run_action(action, arg)
        program = self.state.notes
        if (
            action in ("box_text", "box_caret")
            and isinstance(program, ProgramPage)
            and self.tutorials.run is None
        ):  # a letter in a program: its page alone, not the keypad, the sidebar and the rest
            if action == "box_text":
                self.autosave()
                self.view.program_view.refresh_typed(program)
            ft.context.disable_auto_update()
            return
        if action == "graphs_gesture" and self.state.graphs is not None:
            if not self.view.graphs_view.take_live_done():
                self.rough_for_now()
            self.redraw_plot_soon()
            return
        graphs = self.state.graphs
        if (
            action == "graphs"
            and arg.startswith(("drag_", "move:"))
            and not arg.startswith("drag_curve")  # a curve dragged: its function changed
            and graphs is not None
        ):
            # a point, text, label or held curve being moved: only the plot changes
            held = graphs.tools.grab
            if held is not None and held.target is not None and held.target[0] == "plane":
                self.rough_for_now()  # the keypad's pointer pans the plane
            self.redraw_plot_soon()
            return
        self.refresh()
        self.offer_keyboard(action)

    def redraw_plot_soon(self) -> None:
        """Queue one redraw of the graph after a pinch, drag or wheel step. The steps come every
        16 ms; a full refresh for each (the entry line, keypad and whole page) fell far behind
        the fingers on a phone. Steps that arrive while a redraw is queued or running only move
        the window, and the redraw draws the plot alone."""
        if self.plot_queued:
            return
        self.plot_queued = True
        self.page.run_task(self.redraw_plot)

    def rough_for_now(self) -> None:
        """Draw graphs from a coarse mesh while steps keep coming (a pinch, drag or resize), and
        once in full SETTLE_DELAY after the last one."""
        if self.state.graphs is None:
            return  # only graphs draw differently
        self.view.graphs_view.rough = True
        self.settle_at = time.monotonic() + SETTLE_DELAY
        if not self.settling:
            self.settling = True
            self.page.run_task(self.settle)

    async def settle(self) -> None:
        while (wait := self.settle_at - time.monotonic()) > 0:
            await asyncio.sleep(wait)
        self.settling = False
        self.view.graphs_view.rough = False
        if self.state.graphs is not None:
            self.redraw_plot_soon()

    async def redraw_plot(self) -> None:
        await asyncio.sleep(0)  # the steps already waiting are taken in first
        try:
            plot = self.view.graphs_view
            if plot.moved:
                # The page moved the plot itself. Wait a moment: a second drag often follows
                # the first at once, and a pinch ends one finger at a time. A drawing that
                # arrives while fingers are down stops their gesture and holds the page up, so
                # it waits for them to lift (the end of that gesture asks for it again).
                # A finger that has only just come down is not a gesture yet: the page
                # tells of it at once, and a drag begun within half a second of the last one
                # did nothing on a Pixel 6 when the drawing came under it (2026-11-30).
                await asyncio.sleep(LIVE_PAUSE)
                while plot.touched:
                    await asyncio.sleep(TOUCH_POLL)
                if plot.live:
                    return
            graphs = self.state.graphs
            if graphs is None:  # the page changed meanwhile: a full refresh draws it
                self.refresh()
                return
            self.view.graphs_view.draw_plot(graphs)
            if self.debug:  # the browser tests read the window this way
                w = graphs.window
                print(
                    f"CASSIM: WINDOW {w.x_min:.6g} {w.x_max:.6g} {w.y_min:.6g} {w.y_max:.6g}"
                    f" rough={self.view.graphs_view.rough}"
                    f" labels={sorted(graphs.label_places)}",
                    flush=True,
                )
            self.autosave()  # the window is part of the document
            try:
                self.view.graphs_view.plot.update()
            except RuntimeError:  # not on a page yet
                self.page.update()
        finally:
            self.plot_queued = False

    async def run_statistics_eval(self, expression: str) -> None:
        statistics = self.state.statistics
        if statistics is None:
            return
        self.say("Updating data...")
        if isinstance(statistics.session, RemoteSession):
            if self.runner is None:
                msg = "a remote Data & Statistics session requires the Runner"
                raise RuntimeError(msg)
            calculator = Calculator(statistics.session)
            calculator.pending = Pending(expression, False)
            finished = await self.runner.evaluate(calculator)
            if not finished:
                statistics.message = "Update cancelled."
            elif calculator.history:
                statistics.message = calculator.history[-1].result.error or ""
            else:
                msg = "the engine accepted no point update result"
                raise RuntimeError(msg)
        else:
            result = statistics.session.eval(expression, approximate=False)
            statistics.message = result.error or ""
        self.status.value = ""
        self.refresh()

    def cycle_setting(self, name: str) -> None:
        """A click on Rad/Deg, Auto/Approx or Real/Rect/Polar in the title bar."""
        if self.busy:
            return
        self.state.document.set(**{name: next_choice(self.state.document.settings, name)})
        self.refresh()

    def on_resize(self, e: ft.PageResizeEvent) -> None:
        """Keep the layout fitted to the window. A first visit follows its size until a view is
        chosen; a phone follows its orientation (Handheld upright, Tablet on its side), and so
        does a window that shrinks to phone size."""
        now = is_landscape(e.width, e.height)
        turned, self.landscape = self.landscape is not None and now != self.landscape, now
        mode = self.state.mode.value
        if repick_view(e.width, e.height, mode, chosen=not self.first_visit, turned=turned):
            self.state.mode = starting_mode(e.width, e.height)
        screen_h = self.view.control.height
        self.page_resize = True
        try:
            self.arrange()
        finally:
            self.page_resize = False
        if self.debug:  # the end-to-end tests check which it was (SDD-15 section 8.6)
            print(f"CASSIM: FIT {'scaled' if self.fitted else 'laid out'}", flush=True)
        if self.fitted and self.view.control.height == screen_h:
            self.page.update()  # only the boxes' scales and sizes changed (SDD-15 section 8.6)
            return
        if not self.fitted:
            self.rough_for_now()
        self.refresh()

    @property
    def phone(self) -> bool:
        """A phone-sized window (its short side is narrow): only Handheld view is offered, with no
        splitter and a thinner margin."""
        return page_is_phone(self.page)

    @property
    def installable(self) -> bool:
        """The browser has offered to install CASSim and it is not installed yet."""
        return self.shell.offers.installable

    def install(self) -> None:
        self.shell.install()

    def toggle_cutout(self) -> None:
        """CASSim > Avoid cutout, on an installed phone: draw clear of the camera cutout, or
        under it again (one choice for every app, kept by the shell: `cassim.app.cutout`)."""
        self.shell.toggle_avoid_cutout()
        self.arrange()
        self.refresh()

    def new_view(self) -> CalculatorView:
        """The screen, drawn with the present theme."""
        view = CalculatorView(
            self.state, self.theme, self.act, lambda: self.shift, self.cycle_setting
        )
        view.body_size = self.body_size
        view.on_stop = self.stop_program
        view.notes_view.on_keys = self.on_note_keys
        view.touch_screen = self.shell.offers.touch
        return view

    def on_bridge(self) -> None:
        """The page reported a change in browser capabilities or offline/update status."""
        self.view.touch_screen = self.shell.offers.touch
        if self.state.menu is not None and self.state.menu.root.label == about.product_name():
            root = self.cassim_menu()
            if self.state.menu.root != root:
                self.state._open_menu("cassim")
        now = reported(self.shell.offers)
        # The page reports at every resize too: the size is on_resize's. While the system bars
        # show, their report waits with their resize (`SteadyResize.waits`, SDD-15 section 8.5)
        steady = self.steady
        if now != self.reported and (steady is None or not steady.waits(self.on_bridge)):
            self.reported = now
            self.arrange()
        self.refresh()

    def cassim_menu(self) -> MenuItem:
        return MenuItem(
            about.product_name(),
            items=cassim_items(
                self.shell.offers,
                nspire_menu(
                    view=self.state.mode,
                    phone=self.phone,
                    avoid_cutout=avoiding(self.shell),
                    home=self.shell.home is not None,
                    shown=[
                        name
                        for name, on in (
                            ("keypad", self.state.system.computer_keypad),
                            ("tutorials", self.tutorials.on),
                        )
                        if on
                    ],
                ),
            ),
        )

    def toggle_keypad(self) -> None:
        """Show or hide the keypad beside the screen in Computer mode (kept with the settings)."""
        system = self.state.system
        system.computer_keypad = not system.computer_keypad
        self.arrange()
        self.on_system_change()

    def set_mode(self, mode: Mode) -> None:
        if mode is Mode.COMPUTER and self.phone:
            return  # no room on a phone for Computer view and the on-screen keyboard
        if self.tutorials.on and mode is not Mode.HANDHELD:
            return  # greyed while Tutorials is on
        self.first_visit = False
        self.picked = True
        if mode is Mode.HANDHELD and self.state.mode is not Mode.HANDHELD:
            self.handheld_share = None  # Handheld view always opens in the device's shape
        self.state.mode = mode
        self.state.screen_form_elsewhere()  # a dialog on the screen moves to Computer's own
        self.arrange()
        self.refresh()

    def toolbar_controls(self) -> list[ft.Control]:
        mode, offers = self.state.mode, self.shell.offers
        if mode.device:
            return []  # the keypad has the Doc, Menu and CASSim keys
        drawn_from = (
            self.theme,
            mode,
            self.state.system.computer_keypad,
            offers.needs_attention,
            needs_attention_tooltip(offers),
        )
        rows = self.kept_toolbar.get("toolbar", drawn_from, self._new_toolbar)
        if self.mode_control is not None:  # a tap moves it even where the view cannot change
            self.mode_control.selected = {mode.value}
        return rows

    def _new_toolbar(self) -> list[ft.Control]:
        theme, mode = self.theme, self.state.mode

        def button(text: str, action: Callable[[], None], fill: str, colour: str) -> ft.Container:
            return ft.Container(
                label_text(text, size=13, color=colour, no_wrap=True),
                expand=True,
                height=36,
                alignment=ft.Alignment.CENTER,
                bgcolor=fill,
                border_radius=6,
                ink=True,
                on_click=lambda _: action(),
            )

        mode_control = self.mode_control = ft.SegmentedButton(
            segments=[
                ft.Segment(value=Mode.HANDHELD.value, label="Handheld"),
                ft.Segment(value=Mode.TABLET.value, label="Tablet"),
                ft.Segment(value=Mode.COMPUTER.value, label="Computer"),
            ],
            selected={mode.value},
            show_selected_icon=False,
            expand=True,
            style=ft.ButtonStyle(
                bgcolor={
                    ft.ControlState.SELECTED: theme.accent,
                    ft.ControlState.DEFAULT: theme.key,
                },
                color={
                    ft.ControlState.SELECTED: theme.accent_text,
                    ft.ControlState.DEFAULT: theme.key_text,
                },
                padding=ft.Padding.symmetric(horizontal=4, vertical=5),
                text_style=ft.TextStyle(size=12),
            ),
            on_change=lambda e: self.set_mode(Mode(chosen(e.control))),
        )
        keypad = button(
            "Keypad",
            self.toggle_keypad,
            theme.accent if self.state.system.computer_keypad else theme.key,
            theme.accent_text if self.state.system.computer_keypad else theme.key_text,
        )
        keypad.expand = False
        keypad.width = 76
        cassim = button(
            about.product_name(),
            lambda: self.act("open_menu", "cassim"),
            theme.accent,
            theme.accent_text,
        )
        cassim.tooltip = needs_attention_tooltip(self.shell.offers)
        if self.shell.offers.needs_attention:
            cassim.content = ft.Row(
                [
                    label_text(about.product_name(), size=13, color=theme.accent_text),
                    ft.Icon(ft.Icons.CIRCLE, size=8, color=self.theme.attention),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=4,
            )
        doc_fill, doc_text = theme.key_colours("nav")
        # named as the dialog it opens (SDD-15 section 9.2), so it takes more of the row
        document_settings = button(
            "Document settings", self.open_settings, theme.key, theme.key_text
        )
        document_settings.expand = 2
        undo = ft.IconButton(
            icon=ft.Icons.UNDO,
            tooltip="Undo (Ctrl+Z)",
            on_click=lambda _: self.undo_action(),
            icon_color=theme.key_text,
            bgcolor=theme.key,
            icon_size=15,
            width=42,
            height=36,
            padding=4,
        )
        redo = ft.IconButton(
            icon=ft.Icons.REDO,
            tooltip="Redo (Ctrl+Y)",
            on_click=lambda _: self.redo_action(),
            icon_color=theme.key_text,
            bgcolor=theme.key,
            icon_size=15,
            width=42,
            height=36,
            padding=4,
        )
        return [
            ft.Row([mode_control, keypad], spacing=4),
            ft.Row(
                [
                    cassim,
                    button("Doc", lambda: self.act("open_menu", "doc"), doc_fill, doc_text),
                    document_settings,
                ],
                spacing=4,
            ),
            ft.Row(
                [
                    undo,
                    redo,
                    button(
                        "Menu",
                        lambda: self.act("open_menu", "menu"),
                        theme.accent,
                        theme.accent_text,
                    ),
                ],
                spacing=4,
            ),
            ft.Row(
                [
                    button(
                        "Page manager",
                        self.page_manager,
                        theme.key,
                        theme.key_text,
                    ),
                    button("+ Page", lambda: self.act("add_page"), theme.key, theme.key_text),
                    button("+ Problem", lambda: self.act("add_problem"), theme.key, theme.key_text),
                ],
                spacing=4,
            ),
        ]

    def page_manager(self) -> None:
        """The button opens the page sorter and closes it. With a screen reader on it keeps the
        browser's focus, so the Enter that closes the sorter presses it too: that one is not
        counted, or the sorter opened again at once (2027-01-01)."""
        closed, self.sorter_closed = self.sorter_closed, -1.0  # one press only
        if time.monotonic() - closed > SAME_KEY:
            self.act("dialog", SORTER)

    def delete_variables(self, variables: tuple[VariableInfo, ...]) -> None:
        if not variables or self.busy:
            return
        problem = self.state.document.problems[self.state.document.problem]
        calculator = next(
            (
                model
                for page in problem.apps
                if (model := calculator_of(page)) is not None
                and model.pending is None
                and model.error is None
            ),
            None,
        )
        if calculator is None:
            self.notice(
                "Delete variables",
                "Add a Calculator page to this Problem before deleting variables.",
            )
            return
        sources = tuple(variable.source for variable in variables)
        if any(not source for source in sources):
            self.notice("Delete variables", "One or more variables cannot be restored.")
            return
        names = tuple(variable.name for variable in variables)
        self.page.run_task(self._delete_variables, calculator, names, sources)

    async def _delete_variables(
        self, calculator: Calculator, names: tuple[str, ...], sources: tuple[str, ...]
    ) -> None:
        if await self._calculator_command(calculator, f"DelVar {','.join(names)}"):
            self.variable_undo.append(VariableDeletion(calculator, sources, names))
            self.variable_redo.clear()
            self.flash(f"Deleted {', '.join(names)}. Ctrl+Z to restore.")
        self.refresh()

    async def _calculator_command(self, calculator: Calculator, command: str) -> bool:
        saved_editor = calculator.editor
        calculator.editor = Editor()
        calculator.editor.insert_linear(command)
        try:
            calculator.perform(Binding("enter"))
            if calculator.pending is not None:
                if self.runner is None:
                    msg = "a local calculator left a command pending"
                    raise RuntimeError(msg)
                await self.runner.evaluate(calculator)
        finally:
            calculator.editor = saved_editor
        if not calculator.history or calculator.history[-1].result.error is not None:
            error = calculator.history[-1].result.error if calculator.history else "No result"
            self.notice("Variable change failed", str(error))
            return False
        return True

    def variable_history_action(self, action: str) -> bool:
        history = self.variable_undo if action == "undo" else self.variable_redo
        if not history or self.busy:
            return False
        self.page.run_task(self._apply_variable_history, action)
        return True

    async def _apply_variable_history(self, action: str) -> None:
        source = self.variable_undo if action == "undo" else self.variable_redo
        target = self.variable_redo if action == "undo" else self.variable_undo
        change = source[-1]
        commands = change.sources if action == "undo" else (f"DelVar {','.join(change.names)}",)
        for command in commands:
            if not await self._calculator_command(change.calculator, command):
                self.refresh()
                return
        source.pop()
        target.append(change)
        self.flash("Restored variables" if action == "undo" else "Deleted variables")
        self.refresh()

    def undo_action(self) -> None:
        if not self.variable_history_action("undo"):
            self.state.run_action("undo_pages")
            self.refresh()

    def redo_action(self) -> None:
        if not self.variable_history_action("redo"):
            self.state.run_action("redo_pages")
            self.refresh()

    def show_dialog(self, name: str) -> None:
        dialogs: dict[str, Callable[[], object]] = {
            "cutout": self.toggle_cutout,
            "view:computer": lambda: self.set_mode(Mode.COMPUTER),
            "view:handheld": lambda: self.set_mode(Mode.HANDHELD),
            "view:tablet": lambda: self.set_mode(Mode.TABLET),
            "panel:keypad": self.toggle_keypad,
            "panel:tutorials": self.tutorials.toggle,
            "settings": lambda: self.open_system_settings("Settings"),
            "appearance": self.open_appearance,
            "save": self.documents.save,
            "save_as": self.documents.save_as,
            "open_document": self.documents.open,
            "export_file": lambda: self.page.run_task(self.export_file),
            "import_file": lambda: self.ask_discard(lambda: self.page.run_task(self.import_file)),
            "sheet_import_csv": lambda: self._start_sheet_file_action("csv", importing=True),
            "sheet_export_csv": lambda: self._start_sheet_file_action("csv", importing=False),
            "sheet_import_xlsx": lambda: self._start_sheet_file_action("xlsx", importing=True),
            "sheet_export_xlsx": lambda: self._start_sheet_file_action("xlsx", importing=False),
            "share_link": self.share_link,
            "document_settings": self.open_settings,
            "system_settings": lambda: self.open_system_settings("Handheld setup"),
            "home": lambda: self.shell.home() if self.shell.home is not None else None,
        }
        dialog = dialogs.get(name)
        if dialog is not None:
            dialog()
        else:
            self.shell.menu_action(name, HELP_PAGE)  # install, update, help... (every app's)

    def open_system_settings(self, title: str) -> None:
        """System Settings, titled after the item that opened it (SDD-15 section 9.2)."""
        shell = self.shell
        dialog = system_settings_dialog(
            self.page,
            self.state,
            self.on_system_change,
            self.open_appearance,
            shared=[
                *((shell.spare_field(),) if hasattr(shell, "spare_field") else ()),
                *((shell.turn_field(),) if hasattr(shell, "turn_field") else ()),
            ],
        )
        dialog.title = ft.Text(title)

    def has_unsaved(self) -> bool:
        """The document has changes since it was last saved (so a reload asks first)."""
        return self.documents.dirty()

    def close_topmost(self) -> bool:
        """Back on a phone (SDD-15 section 8.5): what esc would close on the screen (a dialog
        drawn there, a menu or submenu, the page sorter); then the Tutorials box over the
        handheld slides out to its tab, as it covers the page (as on Cauchy); then on the page,
        what `escapable` lists: a cell being edited, a Graphs tool, the entry line... False
        when none is open, or a lesson's gate kept it."""
        state = self.state

        def screen_open() -> tuple[int, int, bool, bool, int]:
            menu = state.menu
            levels = len(menu.levels) if menu is not None and menu.open else 0
            form = state.screen_form
            if form is None:
                return levels, 0, False, state.sorting, 0
            return levels, id(form), form.listing, state.sorting, len(form.alert)

        before = screen_open()
        tutorials = self.tutorials
        if any(before):
            # a submenu goes back to the menu it is in, one level a press, as the left arrow does
            tutorials.quiet = True  # Back's own: it does not tuck the lesson's box (below)
            try:
                state.run(Binding("menu_back" if before[0] > 1 and not before[1] else "escape"))
            finally:
                tutorials.quiet = False
            self.refresh()
            if screen_open() != before:
                return True
        if self.tutorials.frame.tuck():
            return True
        on_page = state.escapable()
        if any(on_page):
            seen = (on_page, state.selection())
            state.run(Binding("escape"))
            self.refresh()
            if (state.escapable(), state.selection()) != seen:
                return True
        return False

    def say(self, text: str) -> None:
        """Show `text` in the status line now, without redrawing the rest."""
        self.status.value = text
        self.place_status()
        self.page.update()

    def flash(self, text: str) -> None:
        """Show `text` in the status line for a moment."""
        self.say(text)

        async def clear() -> None:
            await asyncio.sleep(FLASH_SECONDS)
            if self.status.value == text:
                self.say("")

        self.page.run_task(clear)

    def ask_discard(self, then: Callable[[], object]) -> None:
        """Do `then` (which replaces the document) at once, or after asking when the open
        document has changes that are not saved (every app's question, `app/saved.py`)."""

        def go() -> None:
            then()
            self.refresh()

        self.documents.ask_discard(go)

    def ask_confirm(self, title: str, message: str, action: str, then: Callable[[], None]) -> None:
        """A yes-or-no question from the page (Graphs > Delete all); `then` once confirmed."""

        async def accept() -> None:
            then()
            self.refresh()

        self.shell.confirm(title, message, action, accept)

    def on_new_document(self) -> None:
        """A new document is saved nowhere, and has nothing to lose yet."""
        self.variable_undo.clear()
        self.variable_redo.clear()
        self.remember(Current(None, document_fingerprint(self.state.document)))

    # ---- files on disk: Import and Export (FR-DOC-004, FR-DOC-006) ----------------------------

    async def export_file(self) -> None:
        """Download the document as `<name>.n.cassim` (decision 0049)."""
        document = self.state.document
        name = devices.export_name(document.name, document.types.device)
        await self.shell.save_file(name, dumps(document), "Export document")

    async def import_file(self) -> None:
        """Open a `.cassim` file (or an old `.cassim.json` one). It is not in the browser's
        library until it is saved, so it shows as unsaved. A tutorial file goes to the Tutorials
        panel's My tutorials instead (decision 0050)."""
        try:
            text = await self.shell.pick_file(OPEN_EXTENSIONS, "Import document")
            if text is None:
                return
            if is_tutorial(text):
                await self.tutorials.import_text(text)
                self.refresh()
                return
            self.replace(await self.read(text))
            self.remember(Current(None, ""))
        except (DocumentFileError, UnicodeDecodeError) as error:
            self.notice("Cannot open that file", str(error))
        self.refresh()

    def _start_sheet_file_action(self, kind: str, *, importing: bool) -> None:
        if self.sheet_file_busy:
            return
        self.sheet_file_busy = True
        self.page.run_task(self._sheet_file_action, kind, importing)

    async def _sheet_file_action(self, kind: str, importing: bool) -> None:
        try:
            sheet = self.state.sheet
            if sheet is None:
                return
            if importing:
                data = await self.shell.pick_file_bytes((kind,), f"Import {kind.upper()} data")
                if data is None:
                    return
                rows = read_csv(data) if kind == "csv" else read_xlsx(data)
                sheet.import_rows(rows)
                if self.runner is not None:
                    await self.runner.sync(self.state.document)
                sheet.update()
            else:
                if self.runner is not None:
                    await self.runner.sync(self.state.document)
                sheet.update()
                sheet.request_export_view()
                if self.runner is not None:
                    await self.runner.sync(self.state.document)
                sheet.update()
                rows = sheet.export_rows(formulas=kind == "xlsx")
                if kind == "csv":
                    data = write_csv([[cell.text for cell in row] for row in rows])
                else:
                    data = write_xlsx(rows)
                await self.shell.save_bytes_file(
                    f"spreadsheet.{kind}", data, f"Export {kind.upper()} data"
                )
        except (OSError, ValueError) as error:
            operation = "import" if importing else "export"
            self.notice(f"Cannot {operation} {kind.upper()} data", str(error))
        finally:
            self.sheet_file_busy = False
            self.refresh()

    def share_link(self) -> None:
        """Copy a link that holds the document in its fragment (FR-DOC-007)."""
        try:
            fragment = encode(self.state.document)
        except LinkTooLongError as error:
            self.notice("Too big for a link", f"{error}. Use Doc ▸ File ▸ Export file… instead.")
            return
        self.shell.copy(self.shell.link(fragment))
        self.notice("Link copied", "Anyone with the link can open this document. Nothing is sent.")

    def offer_shared(self, fragment: str) -> None:
        """A page opened from a share link asks before replacing the document (FR-DOC-007). The
        hash URL strategy makes the fragment `/doc=...` the page's route."""
        try:
            text = unpack(fragment.lstrip("/"))
            name = "Untitled" if text is None else str(parse(text).get("name", "Untitled"))
        except DocumentFileError as error:
            self.notice("Cannot open that link", str(error))
            return
        if text is None:
            return

        async def accept() -> None:
            try:
                self.replace(await self.read(text))
                self.remember(Current(None, ""))  # not saved in this app yet
            except DocumentFileError as error:
                self.notice("Cannot open that link", str(error))
            self.refresh()

        self.shell.confirm(
            "Open shared document?",
            f"“{name}” came from a link. It replaces what is open now; "
            "nothing in it runs until you run it.",
            "Open",
            accept,
        )

    def notice(self, title: str, message: str) -> None:
        self.shell.notice(title, message)

    def on_system_change(self) -> None:
        self.pointer.hide()  # the way the centre key steers it may have changed
        self.shell.write(SYSTEM_KEY, self.state.system.dumps())
        self.apply_theme()
        self.arrange()  # the letter layout changes the keypad's size
        self.refresh()

    def open_appearance(self) -> None:
        """CASSim's shared Appearance dialog; its colour boxes take the keyboard."""

        def save(appearance: Appearance) -> None:
            self.shell.save_appearance(appearance)
            self.on_appearance_change()

        def preview(appearance: Appearance) -> None:
            self.apply_theme(appearance)
            self.refresh()

        self.typing_dialog = calculator_appearance_dialog(
            self.page,
            self.shell.appearance,
            save,
            on_preview=preview,
        ).dialog

    def on_appearance_change(self) -> None:
        self.apply_theme()
        self.arrange()
        self.refresh()

    def adopt_zoom(self) -> None:
        """Settings > Zoom became Appearance > Text size, shared by every app: a zoom saved
        before then becomes the text size, once, if none has been chosen."""
        appearance, zoom = self.shell.appearance, self.state.system.zoom
        if appearance.text_size is None and zoom != 1.0:
            self.shell.save_appearance(dataclasses.replace(appearance, text_size=zoom))

    def apply_theme(self, appearance: Appearance | None = None) -> None:
        """Draw in the shared theme, or in `appearance` while the dialog previews it, at its
        text size: the Noether's zoom, everything on its screen larger or smaller (up to 150%,
        `CALCULATOR_TEXT_SIZE`)."""
        appearance = appearance or self.shell.appearance
        system = self.state.system
        if system.zoom != appearance.calculator_text_scale:
            system.zoom = appearance.calculator_text_scale
            self.shape = None  # built again at the new size
            if not self.starting:
                self.arrange()
        theme = appearance.theme
        self.page.theme_mode = appearance.mode
        self.page.bgcolor = theme.background
        self.status.color = theme.status_text
        if theme == self.theme:
            return
        self.theme = self.shell.theme = theme
        self.view = self.new_view()
        self.keypad = self.new_keypad(theme)
        self.sidebar.theme = theme
        self.shape = None

    def new_keypad(self, theme: Theme) -> Keypad:
        """The keypad in `theme`, with a held arrow repeating. A keypad made again for a new
        theme once lacked the repeat, so in any theme but Dark a held arrow moved once."""
        keypad = Keypad(
            self.state, self.press, theme, on_cassim=self.press_cassim, on_stick=self.on_stick
        )
        keypad.on_arrow_hold = self.hold_keypad_arrow
        return keypad

    def open_settings(self) -> None:
        settings_dialog(self.page, self.state, self.refresh, self.theme)

    def handheld_room(
        self, *, phone: bool, full: bool, margin: int
    ) -> tuple[float | None, float | None]:
        """Set the outer padding and return the viewport inside the selected safe area (and,
        in Handheld view on a foldable, inside its one segment: `cassim.app.fold`)."""
        top, right, bottom, left = cutout.insets(self.shell, phone=self.phone)
        if self.segment is not None and self.page.width and self.page.height:
            top, right, bottom, left = fold.widest(
                (top, right, bottom, left),
                fold.outside(self.segment, self.page.width, self.page.height),
            )
        self.outer.padding = ft.Padding.only(
            top=top + (0 if full else margin),
            right=right + margin,
            bottom=bottom + margin,
            left=left + margin,
        )
        width = max(1, self.page.width - left - right) if self.page.width else None
        height = max(1, self.page.height - top - bottom) if self.page.height else None
        return width, height

    def arrange(self) -> None:
        state = self.state
        system = state.system
        if self.landscape is None:  # the shape the first layout had, for telling a phone turned
            self.landscape = is_landscape(self.page.width, self.page.height)
        self.keypad.installable = self.installable
        self.keypad.needs_attention = self.shell.offers.needs_attention
        self.keypad.attention_tooltip = needs_attention_tooltip(self.shell.offers)
        segments = self.shell.offers.segments
        width, height = self.page.width, self.page.height
        start = system.start_mode.value if system.start_mode is not None else None
        if not self.tutorials.on:  # Tutorials keeps Handheld view; `find_split` splits it
            state.mode = Mode(
                fold.fold_view(
                    state.mode.value, width, height, segments, picked=self.picked, start=start
                )
            )
        full = state.mode.device and self.shell.offers.standalone
        self.full = full
        self.toolbar.visible = not full
        if state.mode.device:
            phone = self.phone
            self.split = self.find_split(phone=phone)
            # Handheld view on a foldable: in one segment, sized to it as on a phone
            self.segment = (
                None
                if self.split is not None
                else fold.handheld_segment(state.mode.value, width, height, segments)
            )
            if self.split is not None:
                self._arrange_split(self.split, full=full, phone=phone)
            elif self.segment is not None:
                _, _, seg_w, seg_h = self.segment
                self._arrange_handheld(full=full, phone=is_phone(seg_w, seg_h))
            else:
                self._arrange_handheld(full=full, phone=phone)
        else:
            self.split = self.segment = None
            self._arrange_computer()
        self.trace_shown = state.tracing
        if self.trace_shown:
            self._arrange_trace(full=full)
        said = (
            fold.describe_one(self.segment, self.segment, beside=False)
            if self.segment is not None
            else fold.describe(self.split)
        )
        if self.debug and said != self.split_said:  # the browser tests read it
            self.split_said = said
            print(f"CASSIM: SPLIT {said}", flush=True)

    def _arrange_trace(self, *, full: bool) -> None:
        """A program's trace in place of the screen and the keypad, or of Computer view's columns
        (Simon, 2026-12-29): it is a CASSim extra, stepped by its own buttons, and needs the
        room. The rest stays as just arranged: the edges kept clear, the status line, and a
        lesson beside it or over it."""
        self.shape = None  # the layout is built again once the trace closes
        width, height = self.room if self.state.mode.device else (self.page.width, None)
        margin = self.sizing.margin if self.state.mode.device else MARGIN
        status = STATUS_H if self.state.mode.device and not full else 0
        height = height or self.page.height
        self.view.trace_view.room = (
            (width or 1000.0) - 2 * margin,
            (height or 700.0) - 2 * margin - status,
        )
        self.layout.width, self.layout.expand, self.layout.alignment = None, True, None
        self.layout.content = self.view.trace_view.control

    def _insets(self, *, phone: bool) -> tuple[float, float, float, float]:
        """The safe area kept clear: a phone's installed app, with Avoid cutout on."""
        return cutout.insets(self.shell, phone=phone)

    def find_split(self, *, phone: bool) -> fold.Split | None:
        """The screen and the keys apart (SDD-15 section 8.7): either side of a foldable's
        fold, or on a phone on its side in Tablet view (or in a lesson, which is in Handheld
        view); None for the view's usual layout."""
        state = self.state
        if not state.mode.device or state.tracing:
            return None
        view = Mode.TABLET.value if self.tutorials.on else state.mode.value
        pad_w, pad_h = keypad_size(*keypad_units(state.keypad))
        return fold.split_for(
            self.page.width,
            self.page.height,
            self.shell.offers.segments,
            view=view,
            keys_ratio=pad_w / pad_h,
            margin=PHONE_MARGIN if phone else MARGIN,
            insets=self._insets(phone=phone),
        )

    def _arrange_split(self, split: fold.Split, *, full: bool, phone: bool) -> None:
        """The screen in one part of the window and the keys in the other, each as large as its
        part allows: the keys sized as in Handheld view, the screen as wide as its part and as
        tall (more lines), the status line above it; nothing in the fold between them."""
        state, lesson = self.state, self.tutorials
        view = self.view.control
        margin = PHONE_MARGIN if phone else MARGIN
        top, right, bottom, left = self._insets(phone=phone)
        self.outer.padding = ft.Padding.only(top=top, right=right, bottom=bottom, left=left)
        units = keypad_units(state.keypad)
        sh = split.screen[3]
        status = 0 if full else STATUS_H
        plan = split_plan(split, *units, margin=margin, status=status)
        room_w, room_h = split.screen[2] - 2 * margin, plan.screen_h
        self.plan, self.room = plan, (room_w, room_h)
        self.sizing = Sizing(None, 1.0, status, margin, splitter=False, side=split.side_by_side)
        shape = ("split", split.side_by_side, split.fold, phone, full, lesson.on)
        screen_fit, pad_fit = self._fit_or_build(plan, shape)
        view.width, view.height = SCREEN_W * plan.scale / screen_fit, room_h / screen_fit
        view.expand = False
        self.layout.width, self.layout.expand = None, True
        for slot, rect in ((self.split_screen, split.screen), (self.split_keys, split.keys)):
            slot.width, slot.height = rect[2], rect[3]
            slot.padding = margin
        self._overlay_lesson(False)  # over the screen's part, not the page
        if lesson.on:
            lesson.frame.place(beside=False, width=room_w, height=room_h + status, cover=sh)
            lesson.frame.inset = (0.0, 0.0)
        self.frame.controls = [self.layout]  # the status line is over the screen's part
        self.frame.spacing = 0
        self.layout.alignment = ft.Alignment.TOP_LEFT
        pad_size = (state.kpx(key_span(units[0])), state.kpx(key_span(units[1], KEY_H)))
        if self._refit(plan, shape, (screen_fit, pad_fit), pad_size):
            return
        self.shape = shape
        self.screen_box.hold(repaint_boundary(view), view.width or 0, view.height or 0)
        self.pad_box.hold(repaint_boundary(self.keypad.control), *pad_size)
        screen = ft.Column(
            [self.toolbar, self.screen_box.control],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.split_screen.content = lesson.frame.layered(screen) if lesson.on else screen
        self.split_keys.content = self.pad_box.control
        # the two parts from the room's top left, the fold's gap between them (rects that
        # start at the room's edge and meet at the fold, `cassim.app.fold`)
        gap = (
            ft.Container(width=split.gap) if split.side_by_side else ft.Container(height=split.gap)
        )
        parts: list[ft.Control] = [self.split_screen, gap, self.split_keys]
        self.layout.content = (
            ft.Row(parts, spacing=0, vertical_alignment=ft.CrossAxisAlignment.START)
            if split.side_by_side
            else ft.Column(parts, spacing=0)
        )

    def _arrange_handheld(self, *, full: bool, phone: bool) -> None:
        view = self.view.control
        state = self.state
        system = state.system
        margin = PHONE_MARGIN if phone else MARGIN
        width, height = self.handheld_room(phone=phone, full=full, margin=margin)
        lesson = self.tutorials
        beside = lesson.on and lesson.beside
        width, height, body = self._with_lesson(width, height, margin)
        self.frame.controls = [self.toolbar, body]
        self.frame.spacing = 0  # the toolbar holds only the status line
        units = keypad_units(state.keypad)
        sizing = self._sizing(phone=phone, full=full, margin=margin)
        plan = handheld_plan(width, height, units[0], units[1], sizing)
        self.plan, self.sizing, self.room = plan, sizing, (width, height)
        sizing = replace(sizing, bar=0) if full else sizing
        # Tablet with the keypad moved left; not on a phone, which has no bar to move it back
        first = plan.side_by_side and system.keypad_first and not phone
        shape = self._handheld_shape(plan, phone=phone, full=full, first=first)
        screen_fit, pad_fit = self._fit_or_build(plan, shape)
        # the screen's box in its own pixels: drawn scaled by `screen_fit` to the size wanted
        view.width, view.height = (
            SCREEN_W * plan.scale / screen_fit,
            self._screen_height(plan, sizing, height, units[1], full=full) / screen_fit,
        )
        view.expand = False
        if beside:  # the handheld's own width, the lesson right beside it
            self.layout.width = handheld_width(plan, *units) + 2
            self.layout.expand = False
        if lesson.on and not beside and width is not None and height is not None:
            # Over the handheld, the lesson covers its screen and leaves the keys free
            room_h = height - 2 * margin - STATUS_H
            screen_h = (view.height or 0) * screen_fit
            pad_h = keypad_size(*units)[1] * plan.pad_scale
            content = screen_h + sizing.between + pad_h
            lesson.frame.cover = max(0.0, (room_h - content) / 2) + screen_h
            padding = self.outer.padding
            top = padding.top if isinstance(padding, ft.Padding) else margin
            right = padding.right if isinstance(padding, ft.Padding) else margin
            lesson.frame.inset = (top + (0 if full else STATUS_H), right)
        self._overlay_lesson(lesson.on and not beside)
        pad_size = (state.kpx(key_span(units[0])), state.kpx(key_span(units[1], KEY_H)))
        if self._refit(plan, shape, (screen_fit, pad_fit), pad_size):
            return
        self.shape = shape
        # each repaints alone: a key press does not repaint the screen, nor a graph the keys
        self.screen_box.hold(repaint_boundary(view), view.width or 0, view.height or 0)
        self.pad_box.hold(repaint_boundary(self.keypad.control), *pad_size)
        screen: ft.Control = (  # Tablet: with the screen's corner grip
            ft.Stack([self.screen_box.control, self.screen_grip()])
            if plan.side_by_side and not phone
            else self.screen_box.control
        )
        parts: list[ft.Control] = [screen, self.pad_box.control]
        if not phone:
            parts.insert(1, self.splitter(plan))
        if first:  # Tablet with the keypad moved left of the screen
            parts.reverse()
        gap = GAP / 2
        # Tablet: the screen and the keys from the top, so the screen's corner grip follows the
        # pointer down as the screen grows
        self.layout.alignment = (
            ft.Alignment.TOP_CENTER if plan.side_by_side else ft.Alignment.CENTER
        )
        self.layout.content = (
            ft.Row(
                parts,
                spacing=gap,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
            if plan.side_by_side
            else ft.Column(
                parts,
                spacing=gap,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    def _handheld_shape(
        self, plan: HandheldPlan, *, phone: bool, full: bool, first: bool
    ) -> tuple[object, ...]:
        """What the Handheld or Tablet layout is built from, apart from the scales: when it
        changes, the layout is built again."""
        state, lesson = self.state, self.tutorials
        return (
            state.mode,
            plan.side_by_side,
            phone,
            self.segment,
            full,
            first,
            plan.side_by_side and state.system.computer_column_headers,  # the bar's arrows
            (lesson.on, lesson.on and lesson.beside),
        )

    def _fit_or_build(self, plan: HandheldPlan, shape: tuple[object, ...]) -> tuple[float, float]:
        """Scale instead of rebuild (SDD-15 section 8.6): a resize of the page that keeps the
        layout's shape and changes the screen's and the keys' scales only a little
        (`cassim.app.fit.fits`) keeps them as they were laid out (`state.scale` and
        `state.pad_scale` unchanged, so nothing is built again) and draws them scaled; anything
        else lays them out at the plan's scales. The screen's and the keys' scale factors."""
        state = self.state
        # Appearance > Text size: the screen's contents are built that much larger, in a screen
        # of the plan's size (so it shows less), and the keys keep the plan's scale
        content = plan.scale * self.text_zoom
        self.fitted = (
            self.page_resize
            and shape == self.shape
            and self.built is not None
            and fits(self.built[0], content)
            and fits(self.built[1], plan.pad_scale)
        )
        if not self.fitted:
            state.scale, state.pad_scale = content, plan.pad_scale
            self.built = (content, plan.pad_scale)
        return content / state.scale, plan.pad_scale / state.pad_scale

    @property
    def text_zoom(self) -> float:
        """Appearance > Text size in Handheld and Tablet view (SDD-15 section 7.4): the screen's
        contents and the lesson are drawn this much larger, while the screen and the keys keep
        the size that fits the window. Computer view zooms everything (`_arrange_computer`)."""
        return max(self.state.system.zoom, 0.01) if self.state.mode.device else 1.0

    def _refit(
        self,
        plan: HandheldPlan,
        shape: tuple[object, ...],
        factors: tuple[float, float],
        pad_size: tuple[float, float],
    ) -> bool:
        """The layout keeps its shape: the screen's and the keys' boxes take their sizes (in
        their own pixels) and scale factors, and nothing is built again."""
        if shape != self.shape:
            return False
        self.size_splitter(plan)
        view = self.view.control
        self.screen_box.natural = (view.width or 0, view.height or 0)
        self.screen_box.fit(factors[0])
        self.pad_box.natural = pad_size
        self.pad_box.fit(factors[1])
        return True

    def _init_splits(self) -> None:
        """The splits chosen for the visit, not kept with the settings: Handheld's keypad share
        (None: the device's shape, as every time Handheld view opens) and Tablet's screen width
        and height (None: the default split), Simon 2026-12-05."""
        self.handheld_share: float | None = None
        self.tablet_screen: tuple[float | None, float | None] = (None, None)
        # Scale instead of rebuild (SDD-15 section 8.6): the screen's and the keys' scales they
        # were last laid out at, their boxes, and whether the page's own resize is being laid
        # out (only that may scale) and was (`fitted`: nothing was built again). The boxes are
        # kept for the app's life (`Fitted.hold`)
        self.built: tuple[float, float] | None = None
        self.screen_box = Fitted(ft.Container(), 0, 0)
        self.pad_box = Fitted(ft.Container(), 0, 0)
        # The screen's and the keys' parts of a split window (`cassim.app.fold`), each its
        # rect's size, kept for the app's life too; `split` is the last layout's (None: none)
        self.split: fold.Split | None = None
        self.segment: fold.Rect | None = None  # Handheld view's one segment of a foldable
        # A view picked from the menu in this session: a foldable's split gives way to it
        # (a saved Start in does not count)
        self.picked = False
        self.split_said = ""  # the last `CASSIM: SPLIT` line printed
        self.split_screen = ft.Container(alignment=ft.Alignment.TOP_CENTER)
        self.split_keys = ft.Container(alignment=ft.Alignment.CENTER)
        self.page_resize = self.fitted = False
        self.reported: tuple[object, ...] = ()  # what the page last reported (`on_bridge`)
        self.steady: SteadyResize | None = None  # the page's resize handler (`start`)
        self._drag_from: tuple[float, float, float, float] | None = None
        self.sizing: Sizing = Sizing()  # the last arrangement's, and its room, for drags
        self.room: tuple[float | None, float | None] = (None, None)
        self._width_from = 0.0  # Tablet: the screen's width when a drag of the bar started

    def _sizing(self, *, phone: bool, full: bool, margin: float) -> Sizing:
        state = self.state
        return Sizing(
            None if phone else self.handheld_share,
            1.0,  # the device fits the window at any text size (`text_zoom`)
            FULL_RESERVE if full else STATUS_H,
            margin,
            not phone,
            side=state.mode is Mode.TABLET,
            # Handheld view draws the device in its own proportions, except on a phone, where
            # the screen and the keys each take the full width (SDD-17 section 3.1)
            physical=state.mode is Mode.HANDHELD and not phone,
            screen_w=self.tablet_screen[0],
            screen_h=self.tablet_screen[1],
        )

    def _screen_height(
        self, plan: HandheldPlan, sizing: Sizing, height: float | None, rows: float, *, full: bool
    ) -> float:
        """The screen's height: Tablet's as chosen (or as tall as the keys), else its scale's
        240 lines, or in full screen the height the keys leave."""
        if plan.screen_h and not (full and self.tablet_screen[1] is None):
            return plan.screen_h
        return full_screen_height(plan, height, rows, sizing) if full else SCREEN_H * plan.scale

    def _with_lesson(
        self, width: float | None, height: float | None, margin: float
    ) -> tuple[float | None, float | None, ft.Control]:
        """With Tutorials on, the lesson has the room beside the handheld, or in a narrow window
        or on a phone it goes over the handheld, which keeps all the room (SDD-17 section 3):
        the room left for the handheld, and the two together. Beside it, the lesson is the
        handheld's neighbour, the two centred together, so the eyes and the pointer move little
        between them."""
        lesson = self.tutorials
        beside = lesson.on and lesson.beside
        frame = lesson.frame
        if lesson.on and width is not None and height is not None:
            room_h = height - 2 * margin - STATUS_H  # the row under the status line
            if beside:
                room_w = width - 2 * margin - tutorials.GAP - MIN_HANDHELD_W
                frame.place(beside=True, width=room_w, height=room_h)
                width = max(1, width - frame.width - tutorials.GAP)
            else:
                frame.place(beside=False, width=width - 2 * margin, height=room_h, cover=room_h / 2)
        self.layout.width = None
        self.layout.expand = True
        if beside:
            body: ft.Control = ft.Row(
                [self.layout, lesson.box],
                spacing=tutorials.GAP,
                expand=True,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        elif lesson.on:
            body = self.layout  # the lesson floats over it, in the page's overlay
        else:
            body = self.layout
        return width, height, body

    def _overlay_lesson(self, over: bool) -> None:
        """Over the handheld (a narrow window, a phone) the lesson's box and tab float in the
        page's overlay, so the handheld's own layout is untouched by them: in a Stack round the
        handheld Flet drew its screen and keys on top of each other."""
        overlay = getattr(self.page, "overlay", None)
        if overlay is None:
            return  # the tests' stand-in page
        frame = self.tutorials.frame
        for control in (frame.box, frame.tab):
            if over and control not in overlay:
                overlay.append(control)
            elif not over and control in overlay:
                overlay.remove(control)

    def menu_clear(self) -> float:
        """The room between the foot of the open menu and the foot of the screen, in pixels as
        drawn (the screen is drawn scaled by its plan's scale over the one it was built at), so
        the lesson's tab moves only for a menu that reaches down to it; 0 when it cannot tell."""
        foot, height, plan = self.view.menu_foot(), self.view.control.height, self.plan
        if foot is None or not isinstance(height, int | float) or plan is None:
            return 0.0
        fit = plan.scale * self.text_zoom / self.state.scale if self.state.scale else 1.0
        return max(0.0, (height - foot) * fit)

    def _arrange_computer(self) -> None:
        state = self.state
        system = state.system
        view = self.view.control
        # laid out at every resize: only a device view scales (SDD-15 section 8.6), so a
        # scaled one before this must not leave `on_resize` thinking nothing was laid out
        self.shape, self.fitted = None, False
        self._overlay_lesson(over=False)
        self.outer.padding = MARGIN
        self.frame.spacing = 0
        self.frame.controls = [self.layout]
        # Handheld view beside the Tutorials panel gave the layout the handheld's own width:
        # Computer view takes the whole window again (Simon, 2026-12-05: closing Tutorials from
        # Computer view left the calculator squeezed into the handheld's width)
        self.layout.width = None
        self.layout.expand = True
        state.scale = state.pad_scale = system.zoom
        self.layout.alignment = None
        view.width = None
        view.expand = True
        height = computer_screen_height(self.page.height, toolbar_height=28)
        self.sidebar.height = max(180, height - 160)
        widths, _ = computer_columns(
            self.page.width,
            system.computer_sidebar_width,
            system.computer_keypad_width,
            keypad_visible=system.computer_keypad,
        )
        visible = [
            name
            for name in system.computer_column_order
            if name != "keypad" or system.computer_keypad
        ]
        children: list[ft.Control] = []
        self.computer_panels = {}
        for index, name in enumerate(visible):
            panel = self._computer_panel(name, widths[name], height)
            self.computer_panels[name] = panel
            children.append(
                ft.DragTarget(
                    panel,
                    group="computer-columns",
                    on_will_accept=lambda _, target=name: self._mark_drop(target),
                    on_leave=lambda _, target=name: self._mark_drop(target, over=False),
                    on_accept=lambda _, target=name: self._drop_column(target),
                )
            )
            if index + 1 < len(visible):
                children.append(self._computer_splitter(name, visible[index + 1], height))
        self.computer_row = ft.Row(
            children,
            width=max((self.page.width or 1000) - 2 * MARGIN, 1),
            height=height,
            spacing=0,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        self.layout.content = self.computer_row

    def _computer_panel(self, name: str, width: float, height: float) -> ft.Container:
        headers = self.state.system.computer_column_headers
        controls: list[ft.Control] = [self._column_header(name)] if headers else []
        if name == "sidebar":
            content: ft.Control = ft.Column(
                [self.toolbar, self.sidebar.control], spacing=6, expand=True
            )
        elif name == "workspace":
            self.view.control.height = max(height - (COLUMN_HEADER_H if headers else 0) - 8, 300)
            content = self.view.control
        else:
            content = ft.Column(
                [ft.Row([self.keypad.control], scroll=ft.ScrollMode.AUTO)],
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            )
        controls.append(content)
        return ft.Container(
            ft.Column(controls, spacing=6, expand=True),
            width=width,
            height=height,
            padding=COMPUTER_COLUMN_PADDING,
        )

    def _column_header(self, name: str) -> ft.Control:
        """A column's header (Settings: Column headers and buttons): drag it by its name to move the
        column, and a bar shows where it will go."""
        theme = self.theme
        title = COMPUTER_PANEL_NAMES[name]
        label = ft.Row(
            [
                ft.Icon(ft.Icons.DRAG_INDICATOR, size=16, color=theme.key_label),
                label_text(title, size=12, color=theme.panel_text, no_wrap=True),
            ],
            spacing=4,
            tight=True,
        )
        grip = ft.Draggable(
            ft.Container(
                label,
                height=COLUMN_HEADER_H,
                padding=ft.Padding.symmetric(horizontal=6),
                alignment=ft.Alignment.CENTER_LEFT,
                tooltip=f"Drag to move {title.lower()}",
            ),
            group="computer-columns",
            content_feedback=ft.Container(
                label_text(title, size=13, color=theme.accent_text, no_wrap=True),
                bgcolor=theme.accent,
                padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                border_radius=8,
                opacity=0.9,
            ),
            on_drag_start=lambda _: setattr(self, "dragged_column", name),
        )
        return ft.Row([ft.Container(grip, expand=True)], height=COLUMN_HEADER_H, spacing=0)

    def _move_arrow(self, name: str, step: int) -> ft.Control:
        """A < or > beside a resize bar: < moves the column right of the bar one place left, >
        the column left of it one place right. A tap area that takes no keyboard focus, so Tab
        and Enter stay the calculator's keys; with the keyboard column controls on (Settings)
        it is a button that Tab reaches."""
        tip = f"Move {COMPUTER_PANEL_NAMES[name].lower()} {'left' if step < 0 else 'right'}"
        return self._bar_arrow(step, tip, lambda: self._move_column(name, step))

    def _bar_arrow(self, step: int, tip: str, act: Callable[[], None]) -> ft.Control:
        """< (step -1) or > (step 1) beside a bar's line. Each icon fills its box and sits
        against the line, so the two are mirror images round it."""
        icon = ft.Icons.CHEVRON_LEFT if step < 0 else ft.Icons.CHEVRON_RIGHT
        colour = self.theme.key_label
        if self.state.system.computer_column_headers:
            return ft.IconButton(
                icon=ft.Semantics(label=tip, content=ft.Icon(icon)),
                tooltip=tip,
                on_click=lambda _: act(),
                icon_color=colour,
                icon_size=COLUMN_ARROW_W,
                width=COLUMN_ARROW_W,
                height=COLUMN_ARROW_H,
                padding=0,
            )
        return ft.Container(
            ft.Icon(icon, size=COLUMN_ARROW_W, color=colour),
            width=COLUMN_ARROW_W,
            height=COLUMN_ARROW_H,
            alignment=ft.Alignment.CENTER_RIGHT if step < 0 else ft.Alignment.CENTER_LEFT,
            tooltip=tip,
            on_click=lambda _: act(),
            ink=False,  # not focusable: Tab and Enter must not land on it
        )

    def _visible_columns(self) -> list[str]:
        system = self.state.system
        return [c for c in system.computer_column_order if c != "keypad" or system.computer_keypad]

    def _mark_drop(self, target: str, *, over: bool = True) -> None:
        """While a column is dragged over `target`, a bar on the side it will go to: before the
        target if it comes from the right, after it if from the left."""
        panel = self.computer_panels.get(target)
        source = self.dragged_column
        if panel is None:
            return
        panel.border = None
        if over and source is not None and source != target:
            order = self._visible_columns()
            side = ft.BorderSide(3, self.theme.accent)
            after = order.index(source) < order.index(target)
            panel.border = ft.Border(right=side) if after else ft.Border(left=side)
        with contextlib.suppress(RuntimeError):  # not on a page (the tests' stand-in page)
            panel.update()

    def _computer_splitter(self, first: str, second: str, height: float) -> ft.Control:
        def resize(delta: float) -> None:
            self._resize_boundary(first, second, delta)

        def step(delta: float) -> None:
            resize(delta)
            self.shell.write(SYSTEM_KEY, self.state.system.dumps())

        # The line's parts have fixed heights: a bar made only of parts that stretch broke the
        # layout so that typed keys stopped reaching a sheet (the flows browser test)
        room = max(height - (48 if self.state.system.computer_column_headers else 0), 1)
        half = max((room - COLUMN_ARROW_H) / 2, 1)

        def line(length: float) -> ft.Container:
            return ft.Container(width=2, height=length, bgcolor=self.theme.key_label)

        divider = ft.GestureDetector(
            ft.Container(
                ft.Column(
                    [
                        line(half),
                        ft.Row(  # < | > in the bar's middle: move a column across it
                            [
                                self._move_arrow(second, -1),
                                line(COLUMN_ARROW_H),
                                self._move_arrow(first, 1),
                            ],
                            spacing=0,
                            tight=True,
                        ),
                        line(half),
                    ],
                    spacing=0,
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                expand=True,
                alignment=ft.Alignment.CENTER,
                bgcolor=ft.Colors.TRANSPARENT,
                tooltip="Drag to resize adjacent columns",
            ),
            expand=True,
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            drag_interval=24,
            on_horizontal_drag_update=lambda event: (
                resize(event.global_delta.x) if event.global_delta is not None else None
            ),
            on_horizontal_drag_end=lambda _: self.shell.write(
                SYSTEM_KEY, self.state.system.dumps()
            ),
        )
        controls: list[ft.Control] = []
        if self.state.system.computer_column_headers:
            controls.extend(
                [
                    ft.IconButton(
                        icon=ft.Semantics(
                            label="Narrow the column on the left",
                            content=ft.Icon(ft.Icons.ARROW_LEFT),
                        ),
                        tooltip="Narrow the column on the left",
                        on_click=lambda _: step(-16),
                        icon_color=self.theme.key_text,
                        icon_size=10,
                        width=16,
                        height=24,
                        padding=0,
                    ),
                    ft.IconButton(
                        icon=ft.Semantics(
                            label="Widen the column on the left",
                            content=ft.Icon(ft.Icons.ARROW_RIGHT),
                        ),
                        tooltip="Widen the column on the left",
                        on_click=lambda _: step(16),
                        icon_color=self.theme.key_text,
                        icon_size=10,
                        width=16,
                        height=24,
                        padding=0,
                    ),
                ]
            )
        controls.append(divider)
        return ft.Container(
            ft.Column(
                controls, spacing=0, expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER
            ),
            width=COMPUTER_SPLITTER,
            height=height,
            alignment=ft.Alignment.TOP_CENTER,
        )

    def _resize_boundary(self, first: str, second: str, delta: float) -> None:
        system = self.state.system
        if first == "sidebar" and second == "workspace":
            system.computer_sidebar_width += delta
        elif first == "workspace" and second == "sidebar":
            system.computer_sidebar_width -= delta
        elif first == "workspace" and second == "keypad":
            system.computer_keypad_width -= delta
        elif first == "keypad" and second == "workspace":
            system.computer_keypad_width += delta
        elif first == "sidebar" and second == "keypad":
            system.computer_sidebar_width += delta / 2
            system.computer_keypad_width -= delta / 2
        elif first == "keypad" and second == "sidebar":
            system.computer_sidebar_width -= delta / 2
            system.computer_keypad_width += delta / 2
        system.computer_sidebar_width = max(
            COMPUTER_MIN_SIDEBAR, min(COMPUTER_MAX_SIDEBAR, system.computer_sidebar_width)
        )
        system.computer_keypad_width = max(240.0, min(500.0, system.computer_keypad_width))
        self._size_computer_panels()

    def _size_computer_panels(self) -> None:
        if self.computer_row is None:
            return
        system = self.state.system
        widths, _ = computer_columns(
            self.page.width,
            system.computer_sidebar_width,
            system.computer_keypad_width,
            keypad_visible=system.computer_keypad,
        )
        for name, panel in self.computer_panels.items():
            panel.width = widths[name]
        self.page.update()

    def _move_column(self, name: str, step: int) -> None:
        """Move a column one place left (-1) or right (1): its header's ⋯ menu."""
        order = self._visible_columns()
        place = order.index(name) + step
        if 0 <= place < len(order):
            self._place_column(name, order[place])

    def _drop_column(self, target: str) -> None:
        """A column dragged by its header was dropped on `target`: it takes the target's place,
        and the columns between move up one."""
        source, self.dragged_column = self.dragged_column, None
        if source is not None and source != target:
            self._place_column(source, target)

    def _place_column(self, source: str, target: str) -> None:
        """`source` takes `target`'s place: after it if it came from the left, else before."""
        order = self.state.system.computer_column_order
        after = order.index(source) < order.index(target)
        order.remove(source)
        order.insert(order.index(target) + (1 if after else 0), source)
        self.on_system_change()

    def screen_grip(self) -> ft.Control:
        """Tablet: the grip at the screen's bottom-right corner. A drag makes the screen wider or
        narrower (the keys take the rest of the row) and taller or shorter (more lines or fewer),
        the corner following the pointer; a double-click goes back to the default split. The
        size is kept for the visit (Simon, 2026-12-05). It is always there but faint, and
        stands out while the pointer is over it (Simon, 2026-12-05)."""
        theme = self.theme
        box = ft.Container(
            ft.Icon(ft.Icons.SOUTH_EAST, size=14, color=theme.key_label),
            width=22,
            height=22,
            alignment=ft.Alignment.BOTTOM_RIGHT,
            tooltip="Drag to resize the screen; double-click to reset",
            opacity=GRIP_FAINT,
        )

        def shown(opacity: float) -> None:
            box.opacity = opacity
            with contextlib.suppress(RuntimeError):  # not on a page (the tests' stand-in page)
                box.update()

        return ft.GestureDetector(
            box,
            on_enter=lambda _: shown(1.0),
            on_exit=lambda _: shown(GRIP_FAINT),
            mouse_cursor=ft.MouseCursor.RESIZE_UP_LEFT_DOWN_RIGHT,
            on_pan_start=lambda e: self.screen_drag_start(e.global_position.x, e.global_position.y),
            on_pan_update=lambda e: self.screen_drag_to(e.global_position.x, e.global_position.y),
            on_pan_end=lambda _: self._end_drag(),
            on_double_tap=lambda _: self.reset_split(),
            right=0,
            bottom=0,
        )

    def screen_drag_start(self, x: float, y: float) -> None:
        plan = self.plan
        if plan is None:
            return
        corner = tablet_corner(plan, *keypad_units(self.state.keypad))
        self._drag_from = (x, y, corner, plan.screen_h or SCREEN_H * plan.scale)

    def screen_drag_to(self, x: float, y: float) -> None:
        """The corner grip is at (x, y): the screen's corner follows it (from where the drag
        started: a pan's `global_delta` counts from the start, see the tutorial panel's grip)."""
        if self._drag_from is None:
            self.screen_drag_start(x, y)
            return
        x0, y0, corner, height = self._drag_from
        chosen_w = self.tablet_screen[0]
        width, room_h = self.room
        if not self.state.system.keypad_first and width and room_h:
            chosen_w = tablet_width_for(
                corner + (x - x0), width, room_h, *keypad_units(self.state.keypad), self.sizing
            )
        self.tablet_screen = (chosen_w, height + (y - y0))
        self.resize_soon()

    def _end_drag(self) -> None:
        self._drag_from = None

    def reset_split(self) -> None:
        """The default split again: Handheld's device shape, Tablet's first split."""
        if self.state.mode is Mode.TABLET:
            self.tablet_screen = (None, None)
        else:
            self.handheld_share = None
        self.resize_now()

    def splitter(self, plan: HandheldPlan) -> ft.Control:
        """The bar between the screen and the keypad: drag it to give the screen or the keys more
        of the window, double-click it to go back to the default (kept for the visit)."""
        side = plan.side_by_side
        theme = self.theme
        grip = ft.Container(
            width=4 if side else 48,
            height=48 if side else 4,
            border_radius=2,
            bgcolor=theme.key_label,
        )

        def start(e: ft.DragStartEvent) -> None:
            self.split_drag_start(e.global_position.x, e.global_position.y)

        def drag(e: ft.DragUpdateEvent) -> None:
            self.split_drag_to(e.global_position.x, e.global_position.y)

        def reset(_: object) -> None:
            self.reset_split()

        def done(_: object) -> None:
            self._end_drag()

        if side:  # Tablet: < | > round the grip swap the screen and the keypad
            first = self.state.system.keypad_first
            grip = ft.Row(
                [
                    self._bar_arrow(
                        -1, f"Move the {'screen' if first else 'keypad'} left", self.swap_keypad
                    ),
                    grip,
                    self._bar_arrow(
                        1, f"Move the {'keypad' if first else 'screen'} right", self.swap_keypad
                    ),
                ],
                spacing=0,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        bar = ft.Container(
            grip,
            alignment=ft.Alignment.CENTER,
            width=SIDE_SPLITTER if side else None,
            height=None if side else SPLITTER,
            tooltip="Drag to resize the keypad; double-click to reset",
        )
        detector = ft.GestureDetector(
            bar,
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT
            if side
            else ft.MouseCursor.RESIZE_UP_DOWN,
            on_double_tap=reset,
            drag_interval=30,
            on_horizontal_drag_start=start if side else None,
            on_horizontal_drag_update=drag if side else None,
            on_horizontal_drag_end=done if side else None,
            on_vertical_drag_start=None if side else start,
            on_vertical_drag_update=None if side else drag,
            on_vertical_drag_end=None if side else done,
        )
        if side:
            self.holder = None
            return detector
        self.holder = ft.Container(detector)  # a column would shrink the bar to its grip
        self.size_splitter(plan)
        return self.holder

    def split_drag_start(self, x: float, y: float) -> None:
        plan = self.plan
        if plan is None:
            return
        if plan.side_by_side:
            self.screen_drag_start(x, y)
            self._width_from = SCREEN_W * plan.scale
        else:
            self._drag_from = (x, y, self.handheld_share or plan.share, 0.0)

    def split_drag_to(self, x: float, y: float) -> None:
        """The bar between the screen and the keys is at (x, y), from where the drag started.
        Handheld: the keypad's share of the room. Tablet: the screen's width (its right edge
        follows the bar; with the keys moved left of it, its left edge)."""
        plan = self.plan
        if plan is None:
            return
        if self._drag_from is None:
            self.split_drag_start(x, y)
            return
        x0, y0, start, _ = self._drag_from
        if plan.side_by_side and not self.state.system.keypad_first:
            self.screen_drag_to(x, y0)
            return
        if plan.side_by_side:
            self.tablet_screen = (self._width_from - (x - x0), self.tablet_screen[1])
        else:
            self.handheld_share = clamp_share(start - (y - y0) / plan.extent)
        self.resize_soon()

    def swap_keypad(self) -> None:
        """Tablet: put the keypad on the other side of the screen (kept with the settings)."""
        self.state.system.keypad_first = not self.state.system.keypad_first
        self.on_system_change()

    def resize_soon(self) -> None:
        """Queue one redraw for the splitter. Drag steps arrive faster than the screen and keys
        can be rebuilt, and a redraw per step made the drag lag far behind the pointer; the steps
        that arrive while a redraw is queued or running only move the share."""
        if self.resizing:
            return
        self.resizing = True
        self.page.run_task(self.resize)

    async def resize(self) -> None:
        await asyncio.sleep(0)  # the drag steps already waiting are taken in first
        try:
            self.resize_now()
        finally:
            self.resizing = False

    def resize_now(self) -> None:
        """Redraw after a splitter step: only the part whose scale changed (often just the keys,
        since the screen is limited by the window's other side), and nothing else. The document
        has not changed, so there is no autosave, toolbar or sidebar work."""
        before = self.state.scale
        self.rough_for_now()
        self.arrange()
        if self.state.scale != before:
            self.view.refresh()
        self.keypad.refresh()
        self.page.update()

    def size_splitter(self, plan: HandheldPlan) -> None:
        if self.holder is not None:
            across = keypad_size(*keypad_units(self.state.keypad))[0] * plan.pad_scale
            self.holder.width = across


def mount(shell: Shell) -> App:
    """The Nspire's app in `shell`. In the browser the maths runs in the shell's engine worker (so
    Cancel can end it); on the desktop it stays in this process, unless `CASSIM_ENGINE=remote`
    asks for the same code path with a local engine."""
    engine = shell.engine()
    if engine is None and os.environ.get("CASSIM_ENGINE") == "remote":
        engine = LocalEngine()
    runner = None if engine is None else Runner(engine)
    state = AppState(sessions=local_session if runner is None else runner.new_session)
    return App(shell, state, runner)
