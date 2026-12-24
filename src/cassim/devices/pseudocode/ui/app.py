"""The standalone pseudocode Code view: CodeMirror, console and a vertical trace."""

from __future__ import annotations

import ast
import asyncio
import json
import random
import re
import sys
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any, cast

import flet as ft

from cassim.app import about, cutout
from cassim.app.appearance import (
    MAX_TEXT_SIZE,
    MIN_TEXT_SIZE,
    Appearance,
    CodeAppearanceDialog,
)
from cassim.app.cassim_menu import (
    STANDARD_VIEWS,
    VIEW_SHORTCUTS,
    AppMenu,
    Panel,
    fill_cassim_menu,
    label_width,
    with_key,
)
from cassim.app.keyboard import key_name
from cassim.app.panes import TITLE_HEIGHT, BoxedPane, PaneOptions
from cassim.app.saved import SavedDocuments
from cassim.app.shell import APPLE_PLATFORMS, BrowserOffers
from cassim.app.shortcuts_dialog import show_shortcuts
from cassim.app.sizes import (
    COMPUTER,
    HANDHELD,
    POINTER_TARGET,
    TABLET,
    VIEWS,
    dialog_width,
    is_landscape,
    is_narrow,
    is_phone,
    page_is_phone,
    repick_view,
    starting_view,
)
from cassim.app.system_bars import steady_resize
from cassim.app.theme import Theme
from cassim.devices.pseudocode import shortcuts
from cassim.devices.pseudocode.examples import (
    EXAMPLE,
    EXAMPLE_GROUPS,
)
from cassim.devices.pseudocode.file_header import (
    FileSettings,
    Language,
    read_header,
    with_header,
)
from cassim.devices.pseudocode.typing_aids import (
    TYPED_BURST,
    convert_region,
    convert_symbols,
    typed_span,
)
from cassim.devices.pseudocode.ui.call_window import CallWindow
from cassim.devices.pseudocode.ui.symbol_palette import Symbol, insert_at, palette
from cassim.devices.pseudocode.ui.trace_grid import (
    LINE_COLUMN_WIDTH,
    VARIABLE_COLUMN_WIDTH,
    Column,
    TraceGrid,
    fit_width,
)
from cassim.devices.pseudocode.ui.trace_view import (
    HORIZONTAL_TITLE,
    SCRUBBER_TICKS,
    TRACE_PASS_WINDOW,
    TRACE_ROW_WINDOW,
    Drawn,
    TraceView,
    spring_back,
)
from cassim.devices.pseudocode.ui.trace_view import control_style as _control_style
from cassim.devices.pseudocode.ui.trace_view import safe_update as _safe_update
from cassim.devices.pseudocode.ui.tutorials import Tutorials
from cassim.doc.library import title
from cassim.doc.serialize import DocumentFileError
from cassim.doc.share import LinkTooLongError, encode_text, unpack
from cassim.runtime.pseudocode import (
    TRANSLATION_MARKER,
    PseudocodeError,
    Settings,
    TranslationError,
    arith,
    parse,
    pseudocode_to_python,
    python_to_pseudocode,
    run,
    trace,
)
from cassim.runtime.pseudocode.autoformat import (
    INDENTS,
    FormatError,
    format_pseudocode,
    format_python,
)
from cassim.runtime.pseudocode.colouring import Kind, colour
from cassim.runtime.pseudocode.interp import WAITING_FOR_INPUT
from cassim.runtime.pseudocode.settings import AngleMode, DomainMode, NumberMode

if TYPE_CHECKING:
    from cassim.app.shell import Shell
    from cassim.doc.library import Current


HELP_PAGE = "Pseudocode.html"  # this app's page on the help site
# The typing aid converts once typing has paused this long (seconds). Converting on every
# key sent the whole text back from Python, overwriting keys typed in the meantime.
TYPING_AID_PAUSE = 0.5
CARET_DELAY = 0.05  # s: the caret after a typing aid's text, once the text has arrived
MIN_COLUMNS_WIDTH = 640  # the narrowest window that has room for two columns
EDITOR_FONT_SIZE = 14
CONSOLE_FONT_SIZE = 14  # the console's output and its input box
TRACE_FONT_SIZE = 12  # the trace table, its note and the step count
GUTTER_WIDTH = 42  # the line numbers' column
PAGE_MARGIN = 8  # round the page, outside the safe area an installed phone may keep clear
# A phone on its side (SDD-15 section 8.9): the top bar's height with the spacing under it,
# and the step slider's row, which then heads the right column.
TOOLBAR_ROW = 58
STEP_ROW = 48
COLUMN_GAP = 8  # between the panes of a column
TUTORIALS_GAP = 12  # between the code's columns and the Tutorials panel beside them
CODE_MINIMUM = 160  # the least the Code and Trace Table panes are fitted to on a phone
TRACE_MINIMUM = 160
# The top bar's CASSim, Doc, modes and √π with their spacing, at their widest (about 320 px with
# Approx, Deg and ℂ in Edge, 2026-12-24; their text keeps its size whatever the Text size),
# with some to spare
TOOLBAR_SPAN = 370
BODY_SPACING = 0  # between the columns and the gap or splitter of the body's row
# The splitter between the columns in Computer view: as Noether's, a thin line with the
# narrow and widen arrows at its top (Simon, 2026-12-20: a tighter layout)
COLUMN_SPLITTER = 24
SPLITTER_STEP = 16  # px an arrow moves the split by
TABLET_GAP = 8  # the gap between the columns in Tablet view, which has no splitter
# Width the text field keeps from its text: content padding (8 each side) and Flutter's caret
# (2 px) with the gap before it (1 px). Checked in Chrome, 2026-12-20, with a long row of zeros
# wrapping alike in the field and the code in colour (24 px, measured the day before, came from
# the field's letter spacing, since set to 0 in both).
EDITOR_SIDE_PADDING = 19
PROBE_LENGTH = 40  # characters in each hidden sample the editor font is measured with
ROW_HEIGHT = 20  # one editor row: font size 14 at line height 20/14
EDITOR_TOP = 8  # the first row's top in the editor box, as the gutter's padding
# The Doc menu's item labels, for the column its shortcuts line up in
DOC_LABELS = (
    "New", "Open…", "Save", "Save as…", "Import file…", "Export file…", "Share link…",
    "Autoformat",
)  # fmt: skip
SPAN_CACHE_LIMIT = 2000  # coloured lines kept for reuse before the cache starts again
# Before the samples are measured: character width as a fraction of the font size.
CHAR_EM = {"monospace": 0.6, "formatted": 0.5}


def console_error(error: str) -> str:
    """How the Console shows a run's error. A program waiting for `input` is not an error:
    it asks for the value, which the Console's box then supplies (each value reruns it)."""
    if error.startswith(WAITING_FOR_INPUT):
        name = error.removeprefix(WAITING_FOR_INPUT)
        return f"Type a value for {name} in the box above and press Enter"
    return f"Error: {error}"


def runs_in_top_bar(width: float | None, height: float | None, *, stacked: bool) -> bool:
    """A phone on its side with the columns side by side (SDD-15 section 8.9): Run, First,
    Back, Step and Last move up into the top bar, where there is room after √π, and free a
    row of the short right column for the trace."""
    return not stacked and is_phone(width, height) and is_landscape(width, height)


def right_column_left(left_width: float, *, splitter: bool) -> float:
    """The right column's left edge from the body's left: the left column, then the gap
    (Tablet) or the splitter (Computer), with the row's spacing either side."""
    middle = COLUMN_SPLITTER if splitter else TABLET_GAP
    return left_width + 2 * BODY_SPACING + middle


# The program's modes: the panel's heading, the app's attribute, and the values with their words
MODES = (
    ("Numbers", "number_mode", (("approx", "Approx"), ("auto", "Auto"), ("exact", "Exact"))),
    ("Angle", "angle_mode", (("radian", "Radian"), ("degree", "Degree"))),
    ("Domain", "domain_mode", (("real", "ℝ Real"), ("complex", "ℂ Complex"))),
)


def _mode_text(text: str, name: str | None = None) -> ft.Text:
    """A mode's words, with ℝ and ℂ from the maths font; `name` is what a screen reader says."""
    return ft.Text(
        text,
        no_wrap=True,
        font_family="Roboto",  # unnamed, the first fallback would draw every letter
        font_family_fallback=[MATH_FONT],
        semantics_label=name,
    )


def run_group_left(right_left: float) -> float | None:
    """Where the top bar's run group starts on a phone on its side: over the right column, so
    Run lines up with the Trace Table (Simon, Pixel 6, 2026-12-18); None when the top bar's
    own buttons would reach it, and the group then follows √π."""
    return right_left if right_left >= TOOLBAR_SPAN + COLUMN_GAP else None


def fitted_heights(room: float) -> tuple[float, float]:
    """The Code and Trace Table panes' heights that fill `room`, the height under the top bar,
    on a phone on its side: Code over the collapsed Console, and the Trace Table under the
    step slider and the collapsed Symbols. Never under the panes' least heights; each column
    scrolls when what is open does not fit."""
    code = room - COLUMN_GAP - TITLE_HEIGHT
    trace_table = room - STEP_ROW - TITLE_HEIGHT - 2 * COLUMN_GAP
    return max(CODE_MINIMUM, code), max(TRACE_MINIMUM, trace_table)


def _one(_char: str) -> float:
    return 1.0


def wrapped_rows(line: str, width: float, char_width: Callable[[str], float] = _one) -> int:
    """How many rows the editor draws `line` on in `width`, wrapping at spaces as Flutter
    does: a word that does not fit moves to the next row, and a word longer than a row is
    split. `char_width` gives each character's width (by default 1, so `width` counts
    characters); `width` 0 means not known yet, so no wrapping."""

    def measure(text: str) -> float:
        return sum(char_width(char) for char in text)

    if width <= 0 or measure(line) <= width:
        return 1
    rows, used = 1, 0.0
    # A row can end at a space or just after a "/" (Flutter breaks `x)/derivative` there).
    for piece in re.findall(r"\s*[^\s/]*/|\s*[^\s/]+", line):
        text = piece
        if used and used + measure(text) > width:
            rows, used = rows + 1, 0.0
            text = piece.lstrip()  # the spaces before a wrapped word end the last row
        while measure(text) > width:
            fits, total = 0, 0.0
            while fits < len(text) and total + char_width(text[fits]) <= width:
                total += char_width(text[fits])
                fits += 1
            rows, text = rows + 1, text[max(fits, 1) :]
        used += measure(text)
    return rows


SYMBOL_COLUMN_COUNT = 3
EDITOR_SETTINGS_KEY = "editor"
# The open program, kept a moment after each change so it comes back after a reload or a trip
# Home (Simon's Pixel check, 2026-12-20: an unsaved line was lost), as Cauchy keeps its document
AUTOSAVE_KEY = "autosave"
KEEP_DELAY = 0.5  # s after the last change: a burst of typing is written once
CODE_FONT = "CASSim Code"
# The code's font: Roboto Mono with the arrows, operators, superscripts and shapes it lacks,
# which the build copies in from Noto (`tools.publish.add_code_font`). The text field ignores
# a fallback font list and the code in colour under it does not, so a symbol from a fallback
# font gave the two different widths and heights, and the caret and selection drifted from
# the code they belong to (Simon, 2026-12-20). From one font both lay out alike.
CODE_FONT_FILE = "fonts/cassim-code.ttf"  # in a published build
CODE_FONT_SOURCE = "fonts/RobotoMono-Regular.ttf"  # what it is made from; run from source
CODE_FONT_RANGES = (
    (0x0370, 0x03FF),  # Greek: θ, π, ϕ, ϵ
    (0x02B0, 0x02FF),  # modifier letters: ˣ
    (0x1D00, 0x1DBF),  # phonetic extensions: ᴇ and small superscripts
    (0x2070, 0x209F),  # superscripts and subscripts
    (0x2100, 0x214F),  # letterlike: ⅇ, ⅈ
    (0x2190, 0x21FF),  # arrows: ← →
    (0x2200, 0x22FF),  # mathematical operators: ≠ ≤ ∧ ∨ √
    (0x2300, 0x23FF),  # technical: ⌊ ⌋ ⌈ ⌉
    (0x25A0, 0x25FF),  # geometric shapes: □ ▸ ●
    (0x2700, 0x27BF),  # dingbats: ✔ ✘
    (0x2A00, 0x2AFF),  # supplemental operators: ⩽ ⩾
)
MATH_FONT = "CASSim Math"
SYMBOL_FONT = "Symbols"
TRACE_FONTS = [MATH_FONT, SYMBOL_FONT]  # for ✔, ✘ and ← in trace cells
SUBSCRIPTS = str.maketrans("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")
SUPERSCRIPTS = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
_SCRIPTED = re.compile(r"([_^])(\{[^{}]*\}|.)")


def column_heading(text: str) -> str:
    """A typed column heading in maths form: `F_n` is Fₙ, `x_{n+1}` is xₙ₊₁, `x^2` is x², and
    the code's symbol spellings (`<-`, `\\theta`) become their symbols. A character with no
    small form is left as typed, with its _ or ^."""

    def small(match: re.Match[str]) -> str:
        mark, body = match.group(1), match.group(2).removeprefix("{").removesuffix("}")
        table = SUBSCRIPTS if mark == "_" else SUPERSCRIPTS
        made = body.translate(table)
        return made if all(a != b for a, b in zip(made, body, strict=True)) else match.group(0)

    typed = text.strip() + " "  # a spelling such as \theta ends at a space
    return _SCRIPTED.sub(small, convert_region(typed, 0, len(typed)).strip())


def moved_caret(text: str, converted: str, caret: int, fallback: int) -> int:
    """Where a caret at `caret` in `text` belongs in `converted`: unmoved before the changed
    part, after it if it was inside, and shifted by the change if it was after. A caret past the
    end (a stale report) is taken from `fallback`, the end of what was typed."""
    if not 0 <= caret <= len(text):
        caret = fallback
    shortest = min(len(text), len(converted))
    start = 0
    while start < shortest and text[start] == converted[start]:
        start += 1
    tail = 0
    while tail < shortest - start and text[-1 - tail] == converted[-1 - tail]:
        tail += 1
    if caret <= start:
        return caret
    if caret >= len(text) - tail:
        return caret + len(converted) - len(text)
    return len(converted) - tail  # inside what changed: after it


class CodeDocuments(SavedDocuments):
    """The saved programs, telling the app whenever the open program's link to them changes
    (New, an example, an import, a lesson), not only on Save and Open, so its name shows."""

    def remember(self, current: Current) -> None:
        super().remember(current)
        self.changed()


class CodeApp:
    code_font = CODE_FONT  # the Code pane's font, for code a lesson asks for

    def __init__(self, shell: Shell) -> None:  # noqa: PLR0915
        self.shell = shell
        self.page = shell.page
        self.laid_out_insets: tuple[float, float, float, float] = cutout.NO_INSETS
        self.left_scroll = 0.0  # how far the left column has scrolled (the editor follows it)
        # Appearance > Text size, shared by every app (NFR-USE-003, FR-RUN-008): the code, its
        # line numbers, the console and the trace table grow with it (`apply_text_size`)
        self.text_scale = 1.0
        shell.changed = self.on_bridge
        self.tutorials = Tutorials(self)  # CASSim > Tutorials (SDD-17)
        self.saved = CodeDocuments(
            self.page,
            shell,
            dump=self._dump,
            load=self._load_saved,
            changed=self.show_name,
            said=lambda text: shell.notice("Saved", text),
            noun="program",
        )
        shell.has_unsaved = self.saved.dirty  # a reload for an update asks first
        shell.close_topmost = self.close_topmost  # Back (SDD-15 section 8.5)
        # Computer, Tablet or Handheld (SDD-15 section 8.1); a phone follows its orientation,
        # and elsewhere the size picks until a view is chosen; Settings > Start in is kept
        self.view = COMPUTER
        self.view_chosen = False
        self.start_view: str | None = None
        self.landscape: bool | None = None  # the window's shape at the last resize
        self.result = None
        self.cursor = 0
        self.selection = trace.VerticalSelection()
        self.choices = trace.VerticalSelection()
        self.cancelled = False
        self.running = False
        self.dirty = False
        self.current_source = EXAMPLE
        self.trace_source = EXAMPLE
        self.line_numbers_visible = True
        self.typing_aid = True  # Settings, on by default
        self.typing_undo: tuple[str, str] | None = None
        self.code_style = "monospace"
        self.symbol_style = "unicode"
        self.console_inputs: list[str] = []
        # the Python Console's statements so far, run again before each line (sandboxed)
        self.python_console_lines: list[str] = []
        self.python_console_seed = random.randrange(2**31)
        self.language = "pseudocode"
        self.number_mode: NumberMode = "approx"
        self.angle_mode: AngleMode = "radian"
        self.domain_mode: DomainMode = "real"
        # the shared theme, or one the dialog previews (a test may pass a shell without one)
        self.appearance: Appearance = getattr(shell, "appearance", None) or Appearance()
        self.cm = None
        self.cm_change_proxy = None
        self.cm_focus_proxy = None
        self.editor_width = 0.0  # drawn width, reported by the box around the editor
        self.code_char_width = 0.0  # measured from the hidden samples once drawn
        # Typed since the typing aid last converted: (start, end) in the current text.
        self.typed_region: tuple[int, int] | None = None
        self.edit_generation = 0  # counts edits, so only the last one before a pause acts
        self.symbol_char_width = 0.0
        # Where the √π palette inserts: the field used last, at its last selection.
        self.insert_target = "code"
        self.editor_selection = (len(EXAMPLE), len(EXAMPLE))
        self.console_selection = (0, 0)
        # Other characters, each measured in its own hidden sample: ≠ and ≤ come from the
        # code font, ← and ⌊ from the fallback fonts, so one symbol width is not enough.
        self.char_widths: dict[str, float] = {}
        self.char_samples: dict[str, ft.Text] = {}
        self._init_workspace_state()

        self.fallback_editor = ft.TextField(
            value=EXAMPLE,
            multiline=True,
            min_lines=len(EXAMPLE.splitlines()) + 1,
            max_lines=5000,
            autocorrect=False,
            enable_suggestions=False,
            text_style=self.editor_field_style(),
            # the code in colour starts EDITOR_TOP down too, so the caret is on its row
            content_padding=ft.Padding.only(left=8, right=8, top=EDITOR_TOP, bottom=12),
            border=ft.NoInputBorder(),  # an outline, even unseen, moved the text 4 px right
            label="Code",
            label_style=ft.TextStyle(size=1, color="transparent"),
            tooltip="Code editor",
            on_change=self.on_fallback_source,
            on_focus=lambda _: self.set_insert_target("code"),
            on_blur=lambda _: self.left_text("code"),
            on_selection_change=self.on_editor_selection,
            expand=True,  # fill the pane: lines wrap only when the pane is too narrow
        )
        # The code in colour (`colouring`), under the text field, whose own text is clear:
        # the field keeps the caret, the selection and the typing; the same font, padding and
        # width make both wrap alike (Simon, 2026-12-19)
        self.code_colours = ft.Text("", style=self.editor_text_style(), selectable=False)
        self.code_colours_box = ft.Container(
            self.code_colours,
            left=0, right=0, top=0,
            # the field's text stops short of its right edge (EDITOR_SIDE_PADDING)
            padding=ft.Padding.only(left=8, right=EDITOR_SIDE_PADDING - 8, top=EDITOR_TOP),
        )  # fmt: skip
        self.highlighted_line = 0  # the source line the trace has reached (0: none)
        self.line_band = ft.Container(
            left=0, right=0, top=0, height=ROW_HEIGHT, visible=False,
            bgcolor=self.theme.line_highlight, border_radius=3,
        )  # fmt: skip
        # What is only seen, behind the field: hidden from screen readers, which have the code from
        # the field. It leaves an empty neighbour of the field in the accessibility tree, so it
        # always fills the field's own area: shrinking to nothing when the code was emptied, it
        # changed places with the field, and the field, moved, lost the keyboard
        self.behind_code = ft.Container(
            ft.Semantics(
                content=ft.Stack(
                    [self.line_band, self.code_colours_box], clip_behavior=ft.ClipBehavior.NONE
                ),
                exclude_semantics=True,
            ),
            left=0, right=0, top=0, bottom=0,
        )  # fmt: skip
        # A number per source line, in a box as tall as Flutter draws the line: a line with an
        # arrow or another symbol is a little taller than one without (its fallback font's
        # metrics), and a long line wraps onto more rows, so counting 20 px rows let the
        # numbers drift from their lines (Simon, 2026-12-19)
        self.line_number_gutter = ft.Column([], spacing=0, width=GUTTER_WIDTH, tight=True)
        self.gutter_box = ft.Container(
            self.line_number_gutter,
            width=GUTTER_WIDTH,
            padding=ft.Padding.only(top=8),
            alignment=ft.Alignment.TOP_RIGHT,
        )
        editor_row = ft.Row(
            [
                self.gutter_box,
                ft.Container(
                    # the band behind the text marks the line the trace has reached
                    ft.Stack([self.behind_code, self.fallback_editor]),
                    expand=True,
                    # The text field does not report its size; this box is exactly its width.
                    on_size_change=self.on_editor_size,
                    size_change_interval=100,
                ),
            ],
            expand=True,
            spacing=6,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        # Hidden samples in the editor's font: their drawn widths give the width of a code
        # character and of a symbol, so the gutter knows where long lines wrap.
        self.code_sample = ft.Text("0" * PROBE_LENGTH, style=self.editor_text_style())
        self.symbol_sample = ft.Text("←" * PROBE_LENGTH, style=self.editor_text_style())
        # One hidden copy of each code line, at the editor's text width: Flutter wraps it
        # as it wraps the editor, so its height gives the line's rows (the estimate from
        # character widths is only the fallback until it is measured).
        self.line_probes = ft.Column([], spacing=0, tight=True)
        # Each probe's height as Flutter last reported it (0: not yet). Flet reports a size only
        # when it changes, so a probe given new text that draws as tall keeps its height, and
        # forgetting it would leave the line at the 20 px estimate (code review, 2026-12-19).
        self.probe_heights: list[float] = []
        self.columns_width = 0.0  # the two columns' width, after the Tutorials box beside them
        # Each coloured line's spans, by its pieces and whether a line break comes first
        self.line_spans: dict[
            tuple[tuple[tuple[str, Kind], ...], bool], list[list[ft.TextSpan]]
        ] = {}
        self.spans_theme: object = None  # the theme the cached spans were coloured in
        self.sample_column = ft.Column(
            [
                ft.Container(self.code_sample, on_size_change=self.measured_sample("code")),
                ft.Container(self.symbol_sample, on_size_change=self.measured_sample("symbol")),
                self.line_probes,
            ],
            spacing=0,
            tight=True,
        )
        samples = ft.Container(
            self.sample_column,
            height=0,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        editor_content = ft.Column(
            [samples, editor_row],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=0,
        )

        self.mode_button = ft.Button("", on_click=self.open_modes, style=_control_style(self.theme))
        self.show_modes()
        self.cassim_menu = ft.SubmenuButton(content="CASSim")
        self.refresh_cassim_menu()
        examples = self.build_examples_menu()
        # Open and Save show their keys beside them in Computer view, as a desktop app's do
        self.open_item = ft.MenuItemButton(content="Open…", on_click=self.saved.open)
        self.save_item = ft.MenuItemButton(content="Save", on_click=self.saved.save)
        self.autoformat_item = ft.MenuItemButton(
            content="Autoformat", on_click=lambda _: self.autoformat()
        )
        self.doc_menu = ft.SubmenuButton(
            content="Doc",
            controls=[
                ft.MenuItemButton(content="New", on_click=self.new_program),
                self.open_item,
                self.save_item,
                ft.MenuItemButton(content="Save as…", on_click=self.saved.save_as),
                ft.Divider(height=1, thickness=1),
                ft.MenuItemButton(content="Import file…", on_click=self.import_file),
                ft.MenuItemButton(content="Export file…", on_click=self.export_file),
                ft.MenuItemButton(content="Share link…", on_click=self.open_share_link),
                ft.Divider(height=1, thickness=1),
                self.autoformat_item,
                examples,
            ],
        )
        self.show_menu_keys()
        self.app_menu = ft.Row(
            [
                ft.MenuBar(controls=[self.cassim_menu]),
                ft.MenuBar(controls=[self.doc_menu]),
            ],
            spacing=4,
            tight=True,
        )
        self.language_switch = ft.SegmentedButton(
            selected=["pseudocode"],
            segments=[
                ft.Segment(value="pseudocode", label="Pseudocode"),
                ft.Segment(value="python", label="Python"),
            ],
            show_selected_icon=False,
            style=_control_style(self.theme),
            on_change=self.toggle_language,
            tooltip=shortcuts.hint("language", "Pseudocode or Python"),
        )
        # Vertical | Horizontal, as Pseudocode | Python; collapsing the Trace Table is the old
        # Trace: None (Simon, 2026-12-20)
        self.trace_layout = ft.SegmentedButton(
            selected=["vertical"],
            segments=[
                ft.Segment(value="vertical", label="Vertical"),
                ft.Segment(value="horizontal", label="Horizontal"),
            ],
            show_selected_icon=False,
            style=_control_style(self.theme),
            on_change=self.choose_trace_layout,
            tooltip=shortcuts.hint("layout", "Trace layout"),
        )
        self.trace_items = ft.Column(
            [ft.Text("Run to discover constants, variables, functions, and conditions", size=12)],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=4,
        )

        self.console = ft.Text(
            "",
            size=CONSOLE_FONT_SIZE,
            selectable=True,
            font_family=CODE_FONT,
            font_family_fallback=[MATH_FONT, SYMBOL_FONT],
            expand=True,
        )
        self.console_input = ft.TextField(
            hint_text="Input or expression",
            dense=True,
            width=180,
            on_submit=self.submit_console,
            on_focus=lambda _: self.set_insert_target("console"),
            on_blur=lambda _: self.left_text("console"),
            on_selection_change=self.on_console_selection,
        )
        self.console_scroll = ft.Column(
            [
                self.console,
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )
        console_content = ft.Container(self.console_scroll, expand=True)
        self.trace = ft.Column(expand=True, spacing=0)
        self.trace_controls = self._build_trace_controls()

        self.editor_pane = BoxedPane(
            "Code",
            editor_content,
            PaneOptions(
                height=470,
                minimum=240,
                title_controls=[self.language_switch],
                on_change=self.position_codemirror,
            ),
        )
        self.console_pane = BoxedPane(
            "Console",
            console_content,
            PaneOptions(
                height=190,
                minimum=120,
                collapsed=True,
                on_change=self.position_codemirror,
                title_controls=[self.console_input],
            ),
        )
        self.items_pane = BoxedPane(
            "Symbols",
            self.trace_items,
            # Collapsed: it is only needed to change the columns the trace shows.
            PaneOptions(height=180, minimum=120, collapsed=True),
        )
        self.trace_pane = BoxedPane(
            "Trace Table",
            self.trace,
            # The layout button sets this pane's layout, so it sits in its title, as the
            # Code pane's Pseudocode | Python does; the run controls then fit one phone row.
            PaneOptions(
                height=420,
                minimum=240,
                title_controls=[self.trace_layout],
                on_change=self.trace_pane_changed,  # collapsed, the table is not drawn
            ),
        )
        self.symbol_button = ft.Button(
            "√π",
            on_click=self.open_symbols,
            style=_control_style(self.theme),
            tooltip=shortcuts.hint("symbols", "Symbols and templates"),
        )
        self.toolbar_controls: list[ft.Control] = [
            self.app_menu,
            self.mode_button,
            self.symbol_button,
        ]
        self.toolbar = ft.Row(
            list(self.toolbar_controls),
            scroll=ft.ScrollMode.AUTO,
            spacing=8,
            tight=True,
        )
        self.root = ft.Column(expand=True)
        # the box holding the top bar's own buttons when Run lines up with the right column
        self.toolbar_lead: ft.Container | None = None
        # the room under the top bar the panes were last fitted to on a phone on its side,
        # and the heights they had before, given back when the phone stands up again
        self.fitted_room: float | None = None
        self.roomy_heights: tuple[float, float] | None = None

    def build_examples_menu(self) -> ft.SubmenuButton:
        def group(title: str, items: tuple[tuple[str, str], ...]) -> ft.SubmenuButton:
            return ft.SubmenuButton(
                content=title,
                controls=[
                    ft.MenuItemButton(
                        content=label,
                        on_click=lambda _event, label=label, source=source: self.example_chosen(
                            title, label, source
                        ),
                    )
                    for label, source in items
                ],
            )

        return ft.SubmenuButton(
            content="Examples",
            controls=[group(title, items) for title, items in EXAMPLE_GROUPS],
        )

    def _init_workspace_state(self) -> None:
        self.compact_trace = False  # Settings: the horizontal trace's passes show values only
        self.indent_width = INDENTS[0]  # Settings: spaces a block is indented by (Simon: 2)
        # The vertical trace's columns as the student arranged them (Simon, 2026-12-20): headings
        # by column id ("variable:b", "condition:i ≤ 5") and the variables' order, kept with the
        # program; a variable not in the order follows, in the code's order
        self.column_labels: dict[str, str] = {}
        self.column_order: tuple[str, ...] = ()
        # The Move items of the Variables area's menus: the horizontal trace has no variable
        # columns to move, so there they are hidden and only Rename is offered
        self.move_items: list[ft.PopupMenuItem] = []
        self.restored = False  # the kept program is read back: until then nothing is kept
        self.kept = ""  # the text last kept, so an unchanged program is not written again
        self.keep_generation = 0
        self.typing_in: str | None = None  # the code or the Console input, while it has the keys
        self.generated_python = False
        self.python_header = ""
        self.column_split = 0.5
        self.left_host: ft.Container | None = None
        self.trace_mode = "vertical"
        self.trace_grid = TraceGrid(self.show_call, fallback_fonts=TRACE_FONTS)
        self.trace_note = ft.Text("", size=12, italic=True, visible=False)
        # (run and columns, fitted widths) of the vertical table's columns
        # (the run's result, the columns chosen, their widths): the result is compared by
        # identity, as `horizontal_full` is; an id can be reused once an old result is freed
        self.vertical_widths: tuple[object, object, list[float]] = (None, None, [])
        # (result, the whole horizontal table): column widths fit the whole run's text
        self.horizontal_full: tuple[object, trace.HorizontalTable | None] | None = None
        self.call_windows: list[CallWindow] = []  # open call windows, newest last
        # the variables unticked in each function's call windows; any other shows, so one that
        # only another call sets is never hidden by this one's ticks
        self.call_hidden: dict[str, frozenset[str]] = {}
        self.trace_widths = self.trace_grid.widths  # kept when the table is redrawn
        self.symbol_widths = [150.0, 150.0, 150.0]
        self.symbol_columns: list[ft.Container] = []

    def _build_trace_controls(self) -> ft.Column:
        self.status = ft.Text("")
        # Spins on the page while Python is busy running or drawing: the animation needs
        # nothing from Python, so it keeps moving when a long run holds Python up.
        self.busy = ft.ProgressRing(width=16, height=16, stroke_width=2, visible=False)
        hint = shortcuts.hint  # each button's hover hint names its shortcut
        self.run_button = ft.Button("Run", on_click=self.run_code, tooltip=hint("run", "Run"))
        self.stop_button = ft.Button("Stop", on_click=self.stop_code, visible=False)
        self.start_button = ft.Button(
            "First", on_click=self.to_start, tooltip=hint("first", "First step")
        )
        self.back_button = ft.Button(
            "Back", on_click=self.step_back, tooltip=hint("back", "Step back")
        )
        self.step_button = ft.Button(
            "Step", on_click=self.step_forward, tooltip=hint("step", "Step")
        )
        self.end_button = ft.Button("Last", on_click=self.to_end, tooltip=hint("last", "Last step"))
        for button in (
            self.run_button,
            self.stop_button,
            self.start_button,
            self.back_button,
            self.step_button,
            self.end_button,
        ):
            button.style = _control_style(self.theme, primary=button is self.run_button)
        # Drag to any step of a long run; the table is drawn when the drag ends.
        self.scrubber = ft.Slider(
            min=0,
            max=1,
            value=0,
            disabled=True,
            expand=True,
            on_change=self.scrubbing,
            on_change_end=self.scrubbed,
        )
        # The run buttons' row heads the right column, or sits in the top bar on a phone on
        # its side (`arrange`); the slider's row stays in the right column.
        self.run_row = ft.Row(
            [
                self.run_button,
                self.stop_button,
                # One block, so a phone wraps it whole below Trace and Run rather
                # than leaving Last alone on a row (Pixel 6, 2026-12-01).
                ft.Row(
                    [
                        self.start_button,
                        self.back_button,
                        self.step_button,
                        self.end_button,
                    ],
                    spacing=6,
                    tight=True,
                ),
            ],
            wrap=True,
            spacing=6,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.step_row = ft.Row(
            [self.scrubber, self.busy, self.status],
            spacing=6,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Column(
            [self.run_row, self.step_row],
            spacing=0,
            tight=True,
        )

    async def start(self, **_options: object) -> None:
        self.page.fonts = {
            CODE_FONT: CODE_FONT_FILE if sys.platform == "emscripten" else CODE_FONT_SOURCE,
            MATH_FONT: "fonts/NotoSansMath-Regular.ttf",
            SYMBOL_FONT: "fonts/NotoSansSymbols2-Regular.ttf",
        }
        await self.load_editor_settings()
        self.view = starting_view(self.page.width, self.page.height, self.start_view)
        self.landscape = is_landscape(self.page.width, self.page.height)
        self.page.title = f"{about.product_name()} Pseudocode & Python"  # until the name shows
        self.apply_insets()
        self.page.on_resize = steady_resize(self.page, self.on_resize, self.shell)
        self.page.on_keyboard_event = self.on_keyboard
        self.page.add(self.root)
        error = await self.shell.load_appearance()
        self.apply_insets()  # the saved Avoid cutout choice is known only now
        self.apply_theme()
        if error:
            self.shell.notice("Appearance", error)
        self.arrange()
        if self._has_browser_dom():
            await self.start_codemirror()
        await self.saved.start()
        await self.restore_kept()
        await self.tutorials.load()
        self.open_route()

    def editor_text_style(self) -> ft.TextStyle:
        family = CODE_FONT if self.code_style == "monospace" else "sans-serif"
        return ft.TextStyle(
            font_family=family,
            font_family_fallback=[MATH_FONT, SYMBOL_FONT],
            size=EDITOR_FONT_SIZE * self.text_scale,
            height=ROW_HEIGHT / EDITOR_FONT_SIZE,
            letter_spacing=0,  # the field would add its theme's 0.25 px, the colours none
        )

    def editor_field_style(self) -> ft.TextStyle:
        """The text field's own text: clear, over the code in colour."""
        return replace(self.editor_text_style(), color=ft.Colors.TRANSPARENT)

    def colour_of(self, kind: Kind) -> str:
        theme = self.theme
        return {
            "keyword": theme.code_keyword,
            "function": theme.code_function,
            "number": theme.code_number,
            "string": theme.code_string,
            "comment": theme.code_comment,
            "operator": theme.code_operator,
        }.get(kind, theme.panel_text)

    def recolour(self, source: str | None = None) -> None:
        """Draw the code in colour again, after a change to it, its language or the theme."""
        if self.cm is not None:
            return  # CodeMirror colours its own code
        source = str(self.fallback_editor.value or "") if source is None else source
        if self.theme != self.spans_theme or len(self.line_spans) > SPAN_CACHE_LIMIT:
            self.line_spans.clear()
            self.spans_theme = self.theme
        spans: list[ft.TextSpan] = []
        seen: dict[tuple[tuple[tuple[str, Kind], ...], bool], int] = {}
        for number, line in enumerate(colour(source, self.language)):
            # An unchanged line keeps its span objects, so Flet sends only the changed lines
            # on a keystroke, not the whole program (code review, 2026-12-19); a line seen
            # twice (two `end if`) has spans of its own for each time
            key = (tuple(line), number > 0)
            times = seen[key] = seen.get(key, 0) + 1
            kept = self.line_spans.setdefault(key, [])
            if len(kept) < times:
                fresh = [ft.TextSpan("\n")] if number else []
                fresh += [
                    ft.TextSpan(text, ft.TextStyle(color=self.colour_of(kind)))
                    for text, kind in line
                ]
                kept.append(fresh)
            spans.extend(kept[times - 1])
        self.code_colours.spans = spans
        self.code_colours.style = self.editor_text_style()
        self.fallback_editor.cursor_color = self.theme.panel_text
        _safe_update(self.code_colours)

    def gutter_text_style(self) -> ft.TextStyle:
        return ft.TextStyle(
            font_family="monospace",
            size=EDITOR_FONT_SIZE * self.text_scale,
            height=ROW_HEIGHT / EDITOR_FONT_SIZE,
        )

    @property
    def row_height(self) -> float:
        """One editor row, in pixels, at the text size."""
        return ROW_HEIGHT * self.text_scale

    def apply_text_size(self, scale: float) -> None:
        """Appearance > Text size: the code, its line numbers, the console and the trace table
        at `scale` times their usual size."""
        if scale == self.text_scale:
            return
        self.text_scale = scale
        for box in self.line_number_gutter.controls:
            cast("ft.Text", cast("ft.Container", box).content).style = self.gutter_text_style()
        self.line_number_gutter.width = self.gutter_box.width = GUTTER_WIDTH * scale
        self.console.size = CONSOLE_FONT_SIZE * scale
        self.console_input.text_style = ft.TextStyle(size=CONSOLE_FONT_SIZE * scale)
        self.trace_note.size = TRACE_FONT_SIZE * scale
        self.trace_grid.scale = scale
        self.code_char_width = self.symbol_char_width = 0.0  # measured again at the new size
        self.char_widths.clear()
        self.apply_code_style()  # the editor, its hidden samples and the line numbers
        if self.result is not None:
            self.update_trace()

    async def load_editor_settings(self) -> None:
        saved = await self.shell.read(EDITOR_SETTINGS_KEY)
        if saved is None:
            return
        try:
            data = json.loads(saved)
        except json.JSONDecodeError:
            self.shell.notice("Code settings", "Saved code display settings could not be read.")
            return
        if not isinstance(data, dict):
            self.shell.notice("Code settings", "Saved code display settings could not be read.")
            return
        code_style = data.get("code_style")
        symbol_style = data.get("symbol_style")
        # A new key: the old "typing_aids" mostly holds the old default (off).
        typing_aid = data.get("typing_aid")
        if code_style in ("monospace", "formatted"):
            self.code_style = str(code_style)
        if symbol_style in ("unicode", "ascii"):
            self.symbol_style = str(symbol_style)
        if isinstance(typing_aid, bool):
            self.typing_aid = typing_aid
        if isinstance(data.get("compact_trace"), bool):
            self.compact_trace = bool(data["compact_trace"])
        if data.get("indent") in INDENTS:
            self.indent_width = int(data["indent"])
            self.apply_indent()
        if data.get("start") in VIEWS:
            self.start_view = str(data["start"])
        self.update_typing_aids()
        self.apply_code_style()
        if self.symbol_style == "ascii":
            self.set_source(convert_symbols(self.current_source, "ascii"))

    def save_editor_settings(self) -> None:
        self.shell.write(
            EDITOR_SETTINGS_KEY,
            json.dumps(
                {
                    "code_style": self.code_style,
                    "symbol_style": self.symbol_style,
                    "typing_aid": self.typing_aid,
                    "compact_trace": self.compact_trace,
                    "indent": self.indent_width,
                    "start": self.start_view,
                }
            ),
        )

    def apply_code_style(self) -> None:
        self.fallback_editor.text_style = self.editor_field_style()
        for sample in (self.code_sample, self.symbol_sample, *self.char_samples.values()):
            sample.style = self.editor_text_style()  # re-measured in the new font
            _safe_update(sample)
        for probe in self.line_probes.controls:
            text = cast("ft.Container", probe).content
            if isinstance(text, ft.Text):
                text.style = self.editor_text_style()
        _safe_update(self.line_probes)
        self.refresh_line_numbers()  # the character width sets where lines wrap
        if self.cm is not None:
            family = (
                f'"{CODE_FONT}", "{MATH_FONT}", monospace'
                if self.code_style == "monospace"
                else f'sans-serif, "{MATH_FONT}"'
            )
            self.cm.getWrapperElement().style.fontFamily = family
            self.cm.getWrapperElement().style.fontSize = f"{EDITOR_FONT_SIZE * self.text_scale}px"

    def close_topmost(self) -> bool:
        """Back on a phone (SDD-15 section 8.5): the call window opened last closes, as its
        close button does. Dialogs (the √π palette, Settings) and menus are the shell's to
        close first. Then the Tutorials box over the code slides out to its tab. False when
        neither is open, and Back goes on to Home."""
        if not self.call_windows:
            return self.tutorials.on and self.tutorials.frame.tuck()
        self.call_windows[-1].close()  # its `on_close` takes it off the list
        return True

    def unmount(self) -> None:
        # A lesson ends: Show me stops, and the student's program comes back before the app
        # goes (code review, 2026-12-19)
        self.tutorials.stop()
        if self.cm is not None:
            import js  # ty: ignore[unresolved-import]  # noqa: PLC0415

            host = js.document.getElementById("cassim-codemirror")
            if host:
                host.remove()
        self.shell.changed = lambda: None
        self.shell.has_unsaved = lambda: False
        self.page.on_keyboard_event = None
        self.page.on_resize = None
        self.page.controls.clear()

    @staticmethod
    def _has_browser_dom() -> bool:
        """True only with a page document: the web build's UI runs in a worker, which has `js`
        but no `document`, so CodeMirror cannot be mounted there."""
        try:
            import js  # ty: ignore[unresolved-import]  # noqa: PLC0415
        except ImportError:
            return False
        return hasattr(js, "document")

    def on_bridge(self) -> None:
        """The page reported a change (an update, installing, going offline, the safe area)."""
        self.refresh_cassim_menu()
        _safe_update(self.cassim_menu)
        if self.insets() != self.laid_out_insets:  # Avoid cutout on: the safe area changed
            self.apply_insets()
            self.arrange()

    def insets(self) -> tuple[float, float, float, float]:
        """The safe area kept clear on an installed phone with Avoid cutout on (one choice for
        every app: `cassim.app.cutout`); none otherwise, and the app draws into the strips."""
        return cutout.insets(self.shell, phone=page_is_phone(self.page))

    def apply_insets(self) -> None:
        """The page's margin, outside the safe area kept clear."""
        top, right, bottom, left = self.laid_out_insets = self.insets()
        self.page.padding = ft.Padding.only(
            top=PAGE_MARGIN + top,
            right=PAGE_MARGIN + right,
            bottom=PAGE_MARGIN + bottom,
            left=PAGE_MARGIN + left,
        )

    def room_width(self) -> float:
        """The page's width less the safe area kept clear (1000 before it is known)."""
        _, right, _, left = self.laid_out_insets
        return max(1.0, (getattr(self.page, "width", 1000) or 1000) - left - right)

    def toggle_cutout(self) -> None:
        """CASSim > Avoid cutout, on an installed phone: clear of the camera cutout, or under
        it again."""
        self.shell.toggle_avoid_cutout()
        self.apply_insets()
        self.arrange()
        self.refresh_cassim_menu()
        _safe_update(self.cassim_menu)

    @property
    def offers(self) -> BrowserOffers:
        return getattr(self.shell, "offers", None) or BrowserOffers()

    def show_menu_keys(self) -> None:
        """The Doc menu's shortcuts beside their items in Computer view; the touch views,
        often without a keyboard, leave them out."""
        if getattr(self, "save_item", None) is None:
            return  # the Doc menu is made after the CASSim menu
        named = self.view == COMPUTER
        width = label_width(DOC_LABELS)
        for item, action, label in (
            (self.open_item, "open", "Open…"),
            (self.save_item, "save", "Save"),
            (self.autoformat_item, "autoformat", "Autoformat"),
        ):
            if isinstance(item.content, ft.Row) == named:
                continue  # as it is; new controls each time would be sent each time
            key = shortcuts.BY_ACTION[action].shown
            item.content = with_key(label, key, width, self.theme) if named else label
            _safe_update(item)

    def refresh_cassim_menu(self) -> None:
        """The CASSim menu, shared with every app (SDD-15 section 4)."""
        self.show_menu_keys()
        facts = AppMenu(
            home=getattr(self.shell, "home", None) is not None,
            views=STANDARD_VIEWS,
            view=self.view,
            phone=page_is_phone(self.page),
            avoid_cutout=cutout.avoiding(self.shell),
            shortcuts=True,
            panels=(Panel("tutorials", "Tutorials", shown=self.tutorials.on),),
            keys=self.view == COMPUTER,  # a touch view, often with no keyboard, names none
            help_key=True,
        )
        fill_cassim_menu(self.cassim_menu, self.offers, facts, self.cassim_action, self.theme)

    def cassim_action(self, action: str) -> None:
        """A CASSim menu item: this app's own, or one the shell does for every app."""
        own: dict[str, Callable[[], object]] = {
            "home": self.home,
            "settings": self.open_settings,
            "appearance": self.open_appearance,
            "shortcuts": self.open_shortcuts,
            "panel:tutorials": self.tutorials.toggle,
            "cutout": self.toggle_cutout,
            **{f"view:{view}": lambda view=view: self.set_view(view) for view in VIEWS},
        }
        if action in own:
            own[action]()
        else:
            self.shell.menu_action(action, HELP_PAGE)

    @property
    def theme(self) -> Theme:
        return self.appearance.theme

    @property
    def codemirror_theme(self) -> str:
        return "default" if self.appearance.theme_name == "Light" else "dracula"

    def styled_buttons(self) -> list[ft.Button | ft.SegmentedButton]:
        """The buttons drawn in the theme's key and accent colours."""
        return [
            self.mode_button,
            self.language_switch,
            self.symbol_button,
            self.trace_layout,
            self.run_button,
            self.stop_button,
            self.start_button,
            self.back_button,
            self.step_button,
            self.end_button,
        ]

    def apply_theme(self, appearance: Appearance | None = None) -> None:
        """Draw in the shared theme, or in `appearance` while the dialog previews it."""
        self.appearance = appearance or self.shell.appearance
        theme = self.theme
        self.page.theme_mode = self.appearance.mode
        self.page.bgcolor = theme.background
        style = _control_style(theme)
        for button in self.styled_buttons():
            button.style = style
        self.run_button.style = _control_style(theme, primary=True)
        for pane in (self.editor_pane, self.console_pane, self.items_pane, self.trace_pane):
            pane.container.border = ft.Border.all(1, theme.chip_edge)
        if self.trace_grid.edge != theme.chip_edge:
            self.trace_grid.edge = theme.chip_edge
            if self.result is not None:
                self.update_trace()
        self.line_band.bgcolor = theme.line_highlight
        self.apply_text_size(self.appearance.text_scale)
        self.recolour()
        if self.cm is not None:
            self.cm.setOption("theme", self.codemirror_theme)
            self.cm.getWrapperElement().parentNode.style.background = theme.code_background
            self.cm.refresh()
        self.page.update()

    def settings(self) -> Settings:
        return Settings(
            number=self.number_mode,
            angle=self.angle_mode,
            complex_domain=self.domain_mode == "complex",
        )

    def source(self) -> str:
        if self.cm is not None:
            return str(self.cm.getValue())
        return str(self.fallback_editor.value or "")

    def on_fallback_source(self, event: ft.Event[ft.TextField]) -> None:
        text = str(event.control.value or "")
        previous = self.current_source
        self.current_source = text
        self.highlighted_line = 0  # the trace no longer matches the code
        if self.typing_aid_available():
            self.note_typed(previous, text)
            self.edit_generation += 1
            run_task = getattr(self.page, "run_task", None)
            if run_task is None:  # no event loop (unit tests): convert at once
                self.apply_typing_aid()
            else:
                run_task(self.typing_aid_after_pause, self.edit_generation)
        self.refresh_line_numbers()
        self.mark_dirty()
        self.tutorials.changed()  # a lesson's typing step may now be done

    def set_insert_target(self, target: str) -> None:
        self.insert_target = target
        self.typing_in = target

    def left_text(self, target: str) -> None:
        if self.typing_in == target:
            self.typing_in = None

    def text_keeps(self, action: str) -> bool:
        """On a Mac or iPad, Option+arrows move by a word in text (Simon, 2026-12-20): in the
        code or the Console input they do that, and step through the trace everywhere else.
        Alt+arrows do nothing in text on other computers, so there they always step."""
        apple = getattr(self.page, "platform", None) in APPLE_PLATFORMS
        return apple and action in shortcuts.TRACE_KEYS and self.typing_in is not None

    def leave_text(self) -> None:
        """Esc in the code or the Console input moves the keyboard to Run, so the trace keys
        step again on a Mac without reaching for the mouse."""
        self.typing_in = None
        run_task = getattr(self.page, "run_task", None)
        if run_task is not None:
            run_task(self.run_button.focus)

    def on_editor_selection(self, event: ft.TextSelectionChangeEvent[ft.TextField]) -> None:
        self.editor_selection = (event.selection.start, event.selection.end)

    def on_console_selection(self, event: ft.TextSelectionChangeEvent[ft.TextField]) -> None:
        self.console_selection = (event.selection.start, event.selection.end)

    def open_symbols(self, _: object = None) -> None:
        """The √π palette: a symbol or template goes in at the caret of the code or the
        console input, whichever was used last."""
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Symbols"),
                content=ft.Container(
                    palette(self.pick_symbol, CODE_FONT, [MATH_FONT, SYMBOL_FONT]),
                    width=420,
                ),
                actions=[ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog())],
            )
        )

    def pick_symbol(self, symbol: Symbol) -> None:
        self.page.pop_dialog()
        self.insert_symbol(symbol)

    def insert_symbol(self, symbol: Symbol) -> None:
        if self.insert_target == "console":
            field = self.console_input
            text, caret = insert_at(str(field.value or ""), *self.console_selection, symbol)
            field.value = text
            self.console_selection = (caret, caret)
        elif self.cm is not None:
            self.cm.replaceSelection(symbol.text)
            if symbol.caret:
                self.cm.execCommand("goCharLeft")  # into the template's brackets
            self.cm.focus()
            return
        else:
            field = self.fallback_editor
            previous = self.current_source
            text, caret = insert_at(previous, *self.editor_selection, symbol)
            field.value = text
            self.editor_selection = (caret, caret)
            self.current_source = text
            self.highlighted_line = 0  # the trace no longer matches the code
            self.refresh_line_numbers()
            self.mark_dirty()
        field.selection = ft.TextSelection(base_offset=caret, extent_offset=caret)
        _safe_update(field)
        run_task = getattr(self.page, "run_task", None)
        if run_task is not None:
            run_task(field.focus)

    def note_typed(self, previous: str, text: str) -> None:
        """Widen the region typed since the last conversion to cover this edit."""
        shortest = min(len(previous), len(text))
        start = 0
        while start < shortest and previous[start] == text[start]:
            start += 1
        tail = 0
        while tail < shortest - start and previous[-1 - tail] == text[-1 - tail]:
            tail += 1
        end = len(text) - tail
        span = typed_span(previous, text)
        if span is None and end - start > TYPED_BURST:
            # A paste, or a long burst from a busy machine, is left as it is; what is typed after
            # it still converts, even before the pause
            self.typed_region = None
            return
        if self.typed_region is None:
            self.typed_region = (start, end)
            return
        low, high = self.typed_region
        moved = len(text) - len(previous)
        if low >= len(previous) - tail:
            low += moved
        if high > start:
            high = max(start, high + moved)
        self.typed_region = (max(0, min(low, start)), min(len(text), max(high, end)))

    async def typing_aid_after_pause(self, generation: int) -> None:
        await asyncio.sleep(TYPING_AID_PAUSE)
        if generation == self.edit_generation:  # nothing typed since: the pause is real
            self.apply_typing_aid()

    def apply_typing_aid(self) -> None:
        """Convert what was typed since the last conversion, then send the text back once."""
        region, self.typed_region = self.typed_region, None
        if region is None or not self.typing_aid_available():
            return
        text = self.current_source
        converted = convert_region(text, *region)
        if converted == text:
            return
        self.typing_undo = (converted, text)
        # Setting the text puts the caret at the end; put it back where it was, moved by what the
        # conversion changed before it. The region typed since the last conversion is no guide:
        # it can span two edits with a caret move between them (Simon, 2026-12-20).
        caret = moved_caret(text, converted, self.editor_selection[1], region[1])
        self.editor_selection = (caret, caret)  # on_selection_change does not report this move
        self.current_source = converted
        # The browser puts the caret at the end when the new text arrives, after any caret sent
        # with it, so the text goes first (with no caret, so the caret that follows is always a
        # change to send) and the caret a moment later (Simon, 2026-12-20).
        self.fallback_editor.value = converted
        self.fallback_editor.selection = None
        self.refresh_line_numbers()
        self.tutorials.changed()
        run_task = getattr(self.page, "run_task", None)
        if run_task is None:  # no event loop (unit tests): at once
            self.place_caret(caret, converted)
        else:
            run_task(self.place_caret_soon, caret, converted)

    async def place_caret_soon(self, caret: int, converted: str) -> None:
        await asyncio.sleep(CARET_DELAY)
        self.place_caret(caret, converted)

    def place_caret(self, caret: int, converted: str) -> None:
        """The caret after a typing aid's change, unless the code has changed again since."""
        if self.current_source != converted:
            return
        self.fallback_editor.selection = ft.TextSelection(base_offset=caret, extent_offset=caret)
        _safe_update(self.fallback_editor)

    def toggle_language(self, event: ft.Event[ft.SegmentedButton]) -> None:
        selected = event.control.selected
        self.change_language(selected[0] if selected else "pseudocode")

    def change_language(self, target: str) -> None:
        """Show the program in `target`, translated (the Pseudocode | Python switch, Alt+P)."""
        control = self.language_switch
        if target == self.language:
            return
        if not self.tutorials.tapped(target.title()):
            control.selected = [self.language]
            _safe_update(control)
            return
        try:
            self.translate_to(target)
        finally:
            self.tutorials.ran()

    def translate_to(self, target: str) -> None:
        control = self.language_switch
        try:
            translated = (
                pseudocode_to_python(self.source(), self.settings(), indent=self.indent_width)
                if target == "python"
                else python_to_pseudocode(
                    self.python_translation_source(), indent=self.indent_width
                )
            )
        except (PseudocodeError, SyntaxError, TranslationError) as error:
            self.shell.notice(
                "Translation not available", str(error), closed=lambda: self.undo_switch(target)
            )
            return
        self.language = target
        control.selected = [target]
        if target == "python":
            self.set_generated_python(translated)
        else:
            self.set_source(translated, generated_python=False)
        if self.cm is not None:
            self.cm.setOption("mode", "pseudocode" if self.language == "pseudocode" else "python")
            self.cm.refresh()
        _safe_update(control)
        self.update_typing_aids()
        self.mark_dirty()

    def toggle_line_numbers(self, event: ft.Event[ft.Switch]) -> None:
        self.line_numbers_visible = bool(event.control.value)
        self.line_number_gutter.visible = self.line_numbers_visible
        _safe_update(self.line_number_gutter)
        if self.cm is not None:
            self.cm.setOption("lineNumbers", self.line_numbers_visible)
            self.cm.refresh()

    def text_width(self) -> float:
        """Room for text on one editor row, in pixels (0 before the editor is drawn)."""
        return max(0.0, self.editor_width - EDITOR_SIDE_PADDING) if self.editor_width else 0.0

    def char_width(self, char: str) -> float:
        """A character's drawn width in the editor: measured from the hidden samples, ASCII
        in the code font and other characters (arrows, π, ≤) in the fallback symbol fonts."""
        if char.isascii():
            measured = self.code_char_width
        else:
            measured = self.char_widths.get(char) or self.symbol_char_width
        return measured or CHAR_EM[self.code_style] * EDITOR_FONT_SIZE * self.text_scale

    def sample_characters(self, source: str) -> None:
        """Add a hidden sample for each non-ASCII character not measured yet."""
        added = False
        for char in sorted({c for c in source if not c.isascii() and not c.isspace()}):
            if char in self.char_samples:
                continue
            sample = ft.Text(char * PROBE_LENGTH, style=self.editor_text_style())
            self.char_samples[char] = sample
            self.sample_column.controls.append(
                ft.Container(sample, on_size_change=self.measured_char(char))
            )
            added = True
        if added:
            _safe_update(self.sample_column)

    def measured_char(self, char: str) -> Callable[[ft.LayoutSizeChangeEvent], None]:
        def measured(event: ft.LayoutSizeChangeEvent) -> None:
            width = event.width / PROBE_LENGTH
            if width != self.char_widths.get(char):
                self.char_widths[char] = width
                self.refresh_line_numbers()

        return measured

    def on_editor_size(self, event: ft.LayoutSizeChangeEvent[ft.LayoutControl]) -> None:
        if abs(event.width - self.editor_width) >= 1:
            self.editor_width = event.width
            self.refresh_line_numbers()

    def measured_sample(self, kind: str) -> Callable[[ft.LayoutSizeChangeEvent], None]:
        def measured(event: ft.LayoutSizeChangeEvent) -> None:
            width = event.width / PROBE_LENGTH
            if kind == "code" and width != self.code_char_width:
                self.code_char_width = width
                self.refresh_line_numbers()
            elif kind == "symbol" and width != self.symbol_char_width:
                self.symbol_char_width = width
                self.refresh_line_numbers()

        return measured

    def line_height(self, index: int, line: str) -> float:
        """How tall the editor draws `line`, source line `index` (from 0), in pixels: as its
        probe was last measured (Flutter's own wrapping and line heights), else estimated from
        character widths and 20 px rows."""
        probes = self.line_probes.controls
        if index < len(probes) and index < len(self.probe_heights):
            probe = cast("ft.Container", probes[index])
            if cast("ft.Text", probe.content).value == line and self.probe_heights[index]:
                return self.probe_heights[index]
        return wrapped_rows(line, self.text_width(), self.char_width) * self.row_height

    def probe_lines(self, source: str) -> None:
        """Give each code line a hidden copy at the editor's text width to be measured."""
        width = self.text_width()
        if width <= 0:
            return
        lines = source.splitlines()
        probes = self.line_probes.controls
        changed = len(probes) != len(lines)
        del probes[len(lines) :]
        del self.probe_heights[len(lines) :]
        for index, line in enumerate(lines):
            if index == len(probes):
                probe = ft.Container(ft.Text(line, style=self.editor_text_style()), width=width)
                probe.on_size_change = self.measured_line(index)
                probes.append(probe)
                self.probe_heights.append(0.0)
                changed = True
                continue
            probe = cast("ft.Container", probes[index])
            text = cast("ft.Text", probe.content)
            if text.value != line or probe.width != width:
                # Its height is kept: a new size is reported if the new text changes it
                text.value, probe.width, changed = line, width, True
        if changed:
            _safe_update(self.line_probes)

    def measured_line(self, index: int) -> Callable[[ft.LayoutSizeChangeEvent], None]:
        def measured(event: ft.LayoutSizeChangeEvent) -> None:
            heights = self.probe_heights
            if index < len(heights) and event.height > 0 and heights[index] != event.height:
                heights[index] = event.height
                self.draw_line_numbers()

        return measured

    def draw_line_numbers(self) -> None:
        """A box per source line, as tall as the line; the boxes are kept and only changed."""
        lines = str(self.fallback_editor.value or "").splitlines()
        boxes = self.line_number_gutter.controls
        del boxes[len(lines) :]
        for index, line in enumerate(lines):
            height = self.line_height(index, line)
            if index == len(boxes):
                number = ft.Text(
                    str(index + 1),
                    style=self.gutter_text_style(),
                    text_align=ft.TextAlign.RIGHT,
                    selectable=False,
                )
                boxes.append(ft.Container(number, height=height, alignment=ft.Alignment.TOP_RIGHT))
            else:
                cast("ft.Container", boxes[index]).height = height
        _safe_update(self.line_number_gutter)
        self.highlight_line(self.highlighted_line)  # wrapping may have moved it

    def refresh_line_numbers(self) -> None:
        source = str(self.fallback_editor.value or "")
        self.sample_characters(source)
        self.probe_lines(source)
        self.draw_line_numbers()
        self.fallback_editor.min_lines = max(12, len(source.splitlines()) + 1)
        self.line_number_gutter.visible = self.line_numbers_visible
        _safe_update(self.line_number_gutter)
        _safe_update(self.fallback_editor)
        self.highlight_line(self.highlighted_line)  # wrapping may have moved it
        self.recolour(source)

    def highlight_line(self, line: int) -> None:
        """Put the band behind source line `line` (below the lines before it, as tall as the
        gutter draws them), as the call window highlights its code; 0 hides it."""
        self.highlighted_line = line
        lines = str(self.fallback_editor.value or "").splitlines()
        if not 1 <= line <= len(lines):
            self.line_band.visible = False
        else:
            above = sum(self.line_height(i, text) for i, text in enumerate(lines[: line - 1]))
            self.line_band.top = EDITOR_TOP + above
            self.line_band.height = self.line_height(line - 1, lines[line - 1])
            self.line_band.visible = True
        _safe_update(self.line_band)

    def cycle_trace_layout(self, _: object = None) -> None:
        """Alt+T, or a lesson's Show me: the other layout."""
        if not self.tutorials.tapped("Trace"):
            return
        self.change_trace_layout("horizontal" if self.trace_mode == "vertical" else "vertical")
        self.tutorials.ran()

    def choose_trace_layout(self, event: ft.Event[ft.SegmentedButton]) -> None:
        selected = event.control.selected
        wanted = selected[0] if selected else self.trace_mode
        if wanted == self.trace_mode:
            return
        if not self.tutorials.tapped("Trace"):
            # a lesson waits for something else: as it was
            spring_back(self.trace_layout, wanted, self.trace_mode)
            return
        self.change_trace_layout(wanted)
        self.tutorials.ran()

    def change_trace_layout(self, value: str) -> None:
        self.trace_mode = value if value in ("vertical", "horizontal") else "vertical"
        self.show_trace_layout()
        self.update_trace()

    def show_trace_layout(self) -> None:
        self.trace_layout.selected = [self.trace_mode]
        _safe_update(self.trace_layout)

    # Open, Save and Save as keep programs by name in this app's storage (`self.saved`,
    # decision 0033, FR-EDT-002); a file on disk comes in and goes out through Import and Export
    # (FR-EDT-003).

    def _dump(self, _name: str) -> str:
        """The program as it is stored: its language and text (FR-EDT-002), and its number,
        angle and Real or Complex modes, which belong to the program (SDD-15 section 6)."""
        return json.dumps(
            {
                "format": "cassim-code",
                "device": "pseudocode",
                "language": self.language,
                "number": self.number_mode,
                "angle": self.angle_mode,
                "source": self.python_translation_source()
                if self.language == "python"
                else self.source(),
                # only when Complex, as for the columns below
                **({"domain": "complex"} if self.domain_mode == "complex" else {}),
                # only when arranged, so a program saved before keeps its saved state
                **({"columns": self.columns_data()} if self.has_arranged_columns() else {}),
            },
            ensure_ascii=False,
        )

    def has_arranged_columns(self) -> bool:
        return bool(self.column_labels or self.column_order)

    def columns_data(self) -> dict[str, object]:
        return {"order": list(self.column_order), "labels": dict(self.column_labels)}

    def set_columns(self, data: object = None) -> None:
        """The vertical trace's headings and order from a stored program; none for another."""
        labels: dict[str, str] = {}
        order: tuple[str, ...] = ()
        if isinstance(data, dict):
            found = data.get("labels")
            if isinstance(found, dict):
                labels = {
                    str(key): str(value)
                    for key, value in found.items()
                    if isinstance(key, str) and isinstance(value, str) and value.strip()
                }
            names = data.get("order")
            if isinstance(names, list):
                order = tuple(dict.fromkeys(str(name) for name in names if isinstance(name, str)))
        self.column_labels, self.column_order = labels, order

    def _load_saved(self, text: str, _name: str) -> None:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            msg = "it is not a saved CASSim program"
            raise ValueError(msg) from error
        if not isinstance(data, dict) or not isinstance(data.get("source"), str):
            msg = "it is not a saved CASSim program"
            raise ValueError(msg)
        self.set_language("python" if data.get("language") == "python" else "pseudocode")
        self.set_columns(data.get("columns"))
        number, angle = data.get("number"), data.get("angle")
        self.set_modes(
            cast(NumberMode, number) if number in ("approx", "auto", "exact") else "approx",
            cast(AngleMode, angle) if angle in ("radian", "degree") else "radian",
            "complex" if data.get("domain") == "complex" else "real",
        )
        self.show_text(data["source"])

    def set_modes(self, number: NumberMode, angle: AngleMode, domain: DomainMode = "real") -> None:
        """Show the program's number, angle and domain modes on the toolbar, their only place."""
        self.number_mode, self.angle_mode, self.domain_mode = number, angle, domain
        self.show_modes()

    def new_program(self, _: object = None) -> None:
        """Doc > New: a blank program, asking first if work would be lost (SDD-15 9.4)."""

        def blank() -> None:
            self.set_columns()
            self.show_text("")
            self.saved.fresh()

        self.saved.ask_discard(blank)

    def open_share_link(self, _: object = None) -> None:
        """Doc > Share link…: the program in a link. Opening it never runs it (FR-RUN-004)."""
        try:
            url = self.shell.link(encode_text(self._dump(self.saved.name)))
        except LinkTooLongError:
            self.shell.notice(
                "Share link",
                "This program is too long for a link. Use Doc ▸ Export file… and share that.",
            )
            return
        self.shell.share_link(url, "Anyone who opens this link gets this program, ready to run.")

    def open_route(self) -> None:
        """A share link opens its program, saved nowhere here until Save. It waits for Run."""
        route = getattr(self.shell, "route", "") or ""
        try:
            text = unpack(route.lstrip("/"))
            if text is None:
                return
            self._load_saved(text, "")
        except (DocumentFileError, ValueError) as error:
            self.shell.notice("Share link", f"The link could not be opened: {error}.")
            return
        self.saved.unsaved()

    def undo_switch(self, tapped: str) -> None:
        """Put the Pseudocode | Python switch back on the code's language after a failed
        translation."""
        spring_back(self.language_switch, tapped, self.language)

    def set_language(self, target: str) -> None:
        """Show `target` as the language without translating the text (a saved program names
        its own)."""
        self.language = target
        self.language_switch.selected = [target]
        if self.cm is not None:
            self.cm.setOption("mode", "pseudocode" if target == "pseudocode" else "python")
        _safe_update(self.language_switch)
        self.update_typing_aids()

    def show_text(self, text: str) -> None:
        """Put a program's text in the editor (Python made by translation keeps its header)."""
        if TRANSLATION_MARKER in text.splitlines():
            self.set_generated_python(text)
        else:
            self.set_source(text)

    def import_file(self, _: object = None) -> None:
        """Import file…: open a code file, asking first if work would be lost."""
        self.saved.ask_discard(lambda: self.page.run_task(self._import_file))

    async def _import_file(self) -> None:
        try:
            text = await self.shell.pick_file(("py", "txt", "pseudo"), "Import code")
        except UnicodeDecodeError:
            self.shell.notice("Import file", "That file is not text.")
            return
        if text is not None:
            self.show_file(text)
            self.saved.unsaved()  # not in this app's storage until it is saved

    def show_file(self, text: str) -> None:
        """An imported file's program in the editor: its settings line (decision 0049) is taken
        off and applied, and a file without one opens with the default modes. Nothing runs."""
        found, program = read_header(text)
        settings = found or FileSettings(language=cast("Language", self.language))
        self.set_language(settings.language)
        self.set_modes(settings.number, settings.angle, settings.domain)
        self.set_columns()
        self.show_text(program)

    def file_text(self) -> str:
        """The program as Export writes it: the settings line, then the text (decision 0049)."""
        language: Language = "python" if self.language == "python" else "pseudocode"
        settings = FileSettings(
            language=language,
            number=self.number_mode,
            angle=self.angle_mode,
            domain=self.domain_mode,
        )
        return with_header(self.source(), settings)

    async def export_file(self, _: object = None) -> None:
        """Export file…: download the program as `.py` or `.pseudo` with its settings line
        (FR-EDT-003, decision 0049)."""
        extension = "py" if self.language == "python" else "pseudo"
        stem = self.saved.current.stored or "untitled"
        await self.shell.save_file(f"{stem}.{extension}", self.file_text(), "Export code")

    def example_chosen(self, group: str, label: str, text: str) -> None:
        """Doc > Examples > `group` > `label`: through a lesson's gate, if one is open; a
        lesson's program is its own, so loading over it asks nothing."""
        if not self.tutorials.chose(("Doc", "Examples", group, label)):
            return
        self.load_example(text, ask=self.tutorials.run is None, fresh=True)
        self.tutorials.ran()

    def load_example(self, text: str, *, ask: bool = True, fresh: bool = False) -> None:
        """Doc > Examples: load one, asking first if work would be lost (SDD-15 section 9.4).
        `fresh` (the menu): in Pseudocode, Approx, Radian and Real, whatever was showing (Simon,
        2026-12-21: exact Python's Fractions put students off; Newton's grow huge)."""
        try:
            source = (
                pseudocode_to_python(text, self.settings(), indent=self.indent_width)
                if self.language == "python" and not fresh
                else text
            )
        except (PseudocodeError, SyntaxError, TranslationError) as error:
            self.shell.notice("Cannot load example", str(error))
            return

        def load() -> None:
            self.set_columns()
            if fresh:
                self.set_language("pseudocode")
                self.set_modes("approx", "radian")
            if self.language == "python":
                self.set_generated_python(source)
            else:
                self.set_source(source)
            self.saved.unsaved()  # an example is not the saved program any more

        if ask:
            self.saved.ask_discard(load)
        else:
            load()

    @staticmethod
    def split_generated_python(source: str) -> tuple[str, str]:
        lines = source.splitlines()
        if TRANSLATION_MARKER in lines:
            marker = lines.index(TRANSLATION_MARKER)
            return "\n".join(lines[: marker + 1]), "\n".join(lines[marker + 1 :]) + "\n"
        return "", source

    def set_generated_python(self, source: str) -> None:
        self.python_header, visible = self.split_generated_python(source)
        self.set_source(visible, generated_python=True)

    def python_translation_source(self) -> str:
        source = self.source()
        if self.generated_python:
            return f"{self.python_header}\n{source}"
        return source

    def set_source(self, text: str, *, generated_python: bool = False) -> None:
        self.typed_region = None  # nothing typed in the new text
        if self.symbol_style == "ascii":
            text = convert_symbols(text, "ascii")
        self.generated_python = generated_python
        if not generated_python:
            self.python_header = ""
        if self.cm is not None:
            self.cm.setValue(text)
        self.fallback_editor.value = text
        self.editor_selection = (len(text), len(text))  # the caret goes to the end
        self.refresh_line_numbers()
        if hasattr(self.page, "update"):
            self.fallback_editor.update()
        self.current_source = text
        self.trace_source = text
        self.result = None
        self.call_hidden.clear()  # another program's functions are not these
        self.cursor = 0
        self.selection = trace.VerticalSelection()
        self.choices = trace.VerticalSelection()
        self.trace_items.controls = [
            ft.Text("Run to discover constants, variables, functions, and conditions", size=12)
        ]
        if hasattr(self.page, "update"):
            _safe_update(self.trace_items)
        self.status.value = ""
        if hasattr(self.page, "update"):
            _safe_update(self.status)
        self.update_trace()
        self.mark_dirty()

    def submit_console(self, event: ft.Event[ft.TextField]) -> None:
        text = str(event.control.value or "").strip()
        if not text:
            return
        event.control.value = ""
        event.control.update()
        previous = self.console.value or ""

        source = self.source()
        program = self.console_program(source)
        if self.language == "python" and program is None:
            output = self.submit_python_console(text)
            self.console.value = self.console_entry(previous, text, output)
            _safe_update(self.console)
            self.scroll_console_end()
            return
        if program is not None:
            # The program reads input: the value is its next one, and the run starts again
            # with every value given so far (in Python, through the pseudocode it is traced as).
            source = program
            self.console_inputs.append(text)
            inputs = tuple(self.console_inputs)
            result = run(source, self.settings(), inputs, trace=True)
            self.result = result
            self.trace_source = source  # the trace's rows and call windows read this run's code
            self.horizontal_full = None
            self.cursor = len([step for step in result.steps if step.kind != "halt"])
            output = "\n".join(result.output)
            if result.error:
                output = "\n".join(part for part in (output, console_error(result.error)) if part)
            self.console.value = self.console_entry(previous, text, output)
            _safe_update(self.console)
            self.scroll_console_end()
            self.choices = trace.vertical_choices(result, self.settings())
            constants = set(self.constant_names())
            self.selection = trace.VerticalSelection(
                tuple(name for name in self.choices.variables if name not in constants),
                self.condition_selection_values(),
            )
            self.build_variables()
            self.update_trace()
        else:
            baseline = run(source, self.settings(), trace=True)
            console_source = self.pseudocode_console_source(source, text)
            result = run(console_source, self.settings(), trace=True)
            output = "\n".join(result.output[len(baseline.output) :])
            if result.error:
                output = "\n".join(part for part in (output, console_error(result.error)) if part)
            self.console.value = self.console_entry(previous, text, output)
            _safe_update(self.console)
            self.scroll_console_end()

    def console_program(self, source: str) -> str | None:
        """The pseudocode to run with a Console value as input, or None when the program reads
        no input (then the Console evaluates the line by itself)."""
        if "input " not in source.lower() and "input(" not in source.lower():
            return None
        if self.language != "python":
            return source
        try:
            return python_to_pseudocode(self.python_translation_source(), indent=self.indent_width)
        except SyntaxError, TranslationError:
            return None

    @staticmethod
    def console_entry(previous: str, entered: str, output: str) -> str:
        parts = [previous.rstrip("\n"), f"> {entered}", output.rstrip("\n")]
        return "\n".join(part for part in parts if part).strip()

    def scroll_console_end(self) -> None:
        try:
            page = self.console_scroll.page
        except RuntimeError:
            return
        page.run_task(self.scroll_console_after_render)

    async def scroll_console_after_render(self) -> None:
        await asyncio.sleep(0.05)
        await self.console_scroll.scroll_to(offset=-1, duration=100)

    def show_name(self) -> None:
        """The program's saved name in the Code pane's title and the browser tab, `*` before it
        while there are unsaved changes (Simon, 2026-12-20; as Noether's title bar)."""
        pane = getattr(self, "editor_pane", None)
        if pane is None:
            return  # still being built
        name = title(self.saved.name, dirty=self.saved.dirty())
        pane.show_subtitle(f"· {name}")
        page_title = f"{name} – {about.product_name()} Pseudocode & Python"
        if getattr(self.page, "title", None) != page_title:
            self.page.title = page_title
            if hasattr(self.page, "update"):  # not in the tests' stand-in page
                _safe_update(self.page)
        self.keep_soon()  # every change to the program, or to its link to the library

    async def restore_kept(self) -> None:
        """The program open before a reload or a trip Home, with its name and whether it was
        saved (the library's own record of the open program); a first visit keeps the example,
        which has nothing to lose yet."""
        text = await self.shell.read(AUTOSAVE_KEY)
        if text:
            try:
                self._load_saved(text, "")
            except ValueError:
                text = None
        if text:
            self.kept = text
            self.show_name()
        else:
            self.saved.fresh()
        self.restored = True

    def keep_soon(self) -> None:
        """Keep the open program once changes pause, unless it is a lesson's (the student's own
        is put aside during a lesson and comes back at its end)."""
        tutorials = getattr(self, "tutorials", None)  # not yet made while the app is built
        if not self.restored or tutorials is None or tutorials.run is not None:
            return
        self.keep_generation += 1
        run_task = getattr(self.page, "run_task", None)
        if run_task is None:  # no event loop (unit tests): at once
            self.keep()
        else:
            run_task(self.keep_after_pause, self.keep_generation)

    async def keep_after_pause(self, generation: int) -> None:
        await asyncio.sleep(KEEP_DELAY)
        if generation == self.keep_generation:
            self.keep()

    def keep(self) -> None:
        if self.tutorials.run is not None:
            return
        text = self._dump("")
        if text != self.kept:
            self.kept = text
            self.shell.write(AUTOSAVE_KEY, text)

    def mark_dirty(self) -> None:
        self.show_name()
        if not self.dirty:
            self.dirty = True
            self.run_button.content = "Run *"
            if hasattr(self.page, "update"):
                _safe_update(self.run_button)

    def submit_python_console(self, text: str) -> str:
        """A Python Console line, run as Run runs a program: translated to pseudocode and run by
        CASSim's own interpreter, never executed as Python, so it cannot reach the page, the
        network, storage or the computer (SDD-15 section 9.5). Statements are kept and run again
        before the next line, with the session's own random seed, so `x = 6` then `x + 1` gives
        7; a bare expression is printed."""
        stripped = text.strip()
        try:
            parsed = ast.parse(stripped, mode="exec")
        except SyntaxError as error:
            return f"Error: SyntaxError: {error.msg}"
        body = parsed.body
        call = body[0].value if len(body) == 1 and isinstance(body[0], ast.Expr) else None
        is_print = (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "print"
        )
        # A method call (lst.append(3)) changes what it is called on: a statement to keep
        method = isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
        expression = call is not None and not is_print and not method
        line = f"print({stripped})" if expression else stripped
        settings = replace(self.settings(), seed=self.python_console_seed)
        earlier = self.python_console_lines
        try:
            before = python_to_pseudocode("\n".join(earlier) + "\n") if earlier else ""
            now = python_to_pseudocode("\n".join([*earlier, line]) + "\n")
        except (SyntaxError, TranslationError) as error:
            return f"Error: {error}"
        shown = len(run(before, settings).output) if before else 0
        result = run(now, settings)
        output = list(result.output[shown:])
        if result.error:
            return "\n".join([*output, console_error(result.error)])
        if not expression and not is_print:
            self.python_console_lines.append(stripped)  # a statement the next line can use
        return "\n".join(output)

    def pseudocode_console_source(self, source: str, text: str) -> str:
        """Turn a console line into valid pseudocode in the selected language."""
        stripped = text.strip()
        statement_prefixes = (
            "print ",
            "input ",
            "append ",
            "return ",
            "if ",
            "while ",
            "for ",
            "repeat ",
            "define ",
            "end ",
        )
        is_assignment = "←" in stripped or "<-" in stripped or stripped.count("=") == 1
        if stripped.startswith(statement_prefixes) or is_assignment:
            return f"{source}\n{stripped}"
        return f"{source}\nprint {stripped}"

    async def start_codemirror(self) -> None:
        import js  # ty: ignore[unresolved-import]  # noqa: PLC0415
        from pyodide.ffi import create_proxy, to_js  # ty: ignore[unresolved-import]  # noqa: PLC0415

        document = js.document
        for url in (
            "codemirror/codemirror.min.css",
            "codemirror/dracula.css",
        ):
            link = document.createElement("link")
            link.rel = "stylesheet"
            link.href = f"assets/{url}"
            document.head.appendChild(link)
        for url in (
            "codemirror/codemirror.min.js",
            "codemirror/simple.min.js",
            "codemirror/python.min.js",
        ):
            script = document.createElement("script")
            script.src = f"assets/{url}"
            document.head.appendChild(script)
        for _ in range(100):
            await asyncio.sleep(0.05)
            if bool(getattr(js, "CodeMirror", None)):
                break
        if not bool(getattr(js, "CodeMirror", None)):
            self.shell.notice("Code editor", "CodeMirror could not load; using the text fallback.")
            self.fallback_editor.visible = True
            self.page.update()
            return

        js.eval(r"""
if (!window.CASSimPseudocodeModeDefined) {
  window.CASSimPseudocodeModeDefined = true;
  CodeMirror.defineSimpleMode("pseudocode", {
    start: [
      {regex: /\b(if|then|else|while|for|define|end|return)\b/i, token:"keyword"},
      {regex: /\b(print|input|append|and|or|not|true|false)\b/i, token:"keyword"},
      {regex: /(?:←|<-|=|<=|>=|!=|<|>|\+|-|×|÷|\*|\/|\^)/, token:"operator"},
      {regex: /[0-9]+(?:\.[0-9]+)?/, token:"number"},
      {regex: /"(?:[^\\]|\\.)*"?/, token:"string"},
      {regex: /#.*/, token:"comment"},
    ],
  });
}
""")
        host = document.createElement("div")
        host.id = "cassim-codemirror"
        host.style.position = "fixed"
        host.style.zIndex = "20"
        host.style.background = self.appearance.theme.code_background
        host.style.border = "1px solid #555"
        # Flutter turns selection and the long-press callout off for the whole page; the code
        # editor wants them back, so a phone offers Cut, Copy and Paste (Pixel, 2026-12-21)
        for name, value in (
            ("userSelect", "text"),
            ("webkitUserSelect", "text"),
            ("webkitTouchCallout", "default"),
            ("touchAction", "auto"),
        ):
            setattr(host.style, name, value)
        document.body.appendChild(host)

        cm = js.CodeMirror(
            host,
            to_js(
                {
                    "value": self.current_source,
                    "mode": "pseudocode" if self.language == "pseudocode" else "python",
                    "theme": self.codemirror_theme,
                    "lineNumbers": self.line_numbers_visible,
                    "lineWrapping": True,
                    "indentUnit": self.indent_width,
                    "tabSize": self.indent_width,
                    "autofocus": False,
                    "cassimTypingAids": self.typing_aid_available(),
                },
                dict_converter=js.Object.fromEntries,
            ),
        )
        self.cm = cm
        self.fallback_editor.visible = False
        self.line_number_gutter.visible = False
        _safe_update(self.line_number_gutter)
        self.apply_code_style()
        self.update_typing_aids()
        self.install_typing_aids()

        def changed(_instance: object, _change: object) -> None:
            # CodeMirror's own `CASSimTypingAids` handler converts while typing.
            self.current_source = str(cm.getValue())
            self.mark_dirty()

        self.cm_change_proxy = create_proxy(changed)
        cm.on("change", self.cm_change_proxy)
        # Clicking back into the code after the Console makes √π insert in the code again.
        self.cm_focus_proxy = create_proxy(lambda *_: self.set_insert_target("code"))
        cm.on("focus", self.cm_focus_proxy)
        self.position_codemirror()

    def install_typing_aids(self) -> None:
        import js  # ty: ignore[unresolved-import]  # noqa: PLC0415

        assert self.cm is not None

        js.eval(r"""
window.CASSimTypingAids = function(editor, change) {
  if (!editor.getOption("cassimTypingAids") || change.origin !== "+input") return;
  if (change.text.length !== 1 || change.text[0].length !== 1) return;
  const inserted = change.text[0];
  const end = change.from.ch + 1;
  const pos = CodeMirror.Pos(change.from.line, change.from.ch);
  const token = editor.getTokenAt(pos);
  if (token && token.type && /string|comment/.test(token.type)) return;
  const line = editor.getLine(change.from.line).slice(0, end);
  const operators = {"-": ["<", "←"], "=": ["<", "≤"]};
  if (inserted in operators) {
    const pair = operators[inserted];
    if (line.endsWith(pair[0] + inserted)) {
      editor.replaceRange(pair[1], CodeMirror.Pos(change.from.line, end - 2),
                          CodeMirror.Pos(change.from.line, end), "+typingAid");
      return;
    }
  }
  const extra = {">=": "≥", "!=": "≠"};
  const operator = line.slice(-2);
  if (operator in extra) {
    editor.replaceRange(extra[operator], CodeMirror.Pos(change.from.line, end - 2),
                        CodeMirror.Pos(change.from.line, end), "+typingAid");
    return;
  }
  const aliases = {"@e": "ⅇ", "@i": "ⅈ", "@pi": "π"};
  const name = Object.keys(aliases).find((alias) => line.endsWith(alias));
  if (name) {
    const start = end - name.length;
    editor.replaceRange(aliases[name], CodeMirror.Pos(change.from.line, start),
                        CodeMirror.Pos(change.from.line, end), "+typingAid");
  }
};
""")
        self.cm.on("change", js.window.CASSimTypingAids)

    def position_codemirror(self) -> None:
        if self.cm is None:
            return
        import js  # ty: ignore[unresolved-import]  # noqa: PLC0415

        host = js.document.getElementById("cassim-codemirror")
        if not host:
            return
        width = self.room_width()
        _, _, _, inset = self.laid_out_insets
        editor_height = 0 if self.editor_pane.collapsed else self.editor_pane.height - 58
        host.style.display = "none" if self.editor_pane.collapsed else "block"
        self.follow_scroll(host, 0.0 if self.stacked(width) else self.left_scroll)
        host.style.left = f"{16 + inset}px"
        if self.stacked(width):
            host.style.width = f"{max(1, width - 32)}px"
        else:
            columns = self.columns_width or width
            host.style.width = f"{max(1, (columns - 28) * self.column_split - 20)}px"
        host.style.height = f"{max(120, editor_height)}px"
        if self.cm is not None:
            self.cm.refresh()

    def follow_scroll(self, host: object, scrolled: float) -> None:
        """The editor lies over the page, so it moves up as the left column scrolls, and the
        part above the column's top (the Code pane's title is the first `TITLE_HEIGHT` of it)
        is cut off (the review of 2026-12-19)."""
        style = cast("Any", host).style  # the editor's DOM element
        style.top = f"{58 + self.laid_out_insets[0] - scrolled}px"
        style.clipPath = f"inset({max(0.0, scrolled - TITLE_HEIGHT)}px 0 0 0)"

    def left_scrolled(self, event: ft.OnScrollEvent) -> None:
        """The left column scrolled: move the editor with it (no redraw, only its place)."""
        self.left_scroll = max(0.0, float(event.pixels))
        if self.cm is None:
            return
        import js  # ty: ignore[unresolved-import]  # noqa: PLC0415

        host = js.document.getElementById("cassim-codemirror")
        if host:
            self.follow_scroll(host, self.left_scroll)

    def arrange(self) -> None:
        self.show_menu_keys()  # the view may have changed: Computer view names the keys
        width = self.room_width()
        stacked = self.stacked(width)
        lesson = self.tutorials
        beside = lesson.on and lesson.beside(width, stacked=stacked)
        if lesson.on:
            top, _, bottom, _ = self.laid_out_insets
            height = float(getattr(self.page, "height", 0) or 0)
            room = max(1.0, height - top - bottom - 2 * PAGE_MARGIN - TOOLBAR_ROW)
            # Beside the code it takes up to a third of the width; over it, the box covers
            # the top of the page and tucks away to show the code and the trace
            lesson.frame.place(
                beside=beside, width=width / 3 if beside else width, height=room, cover=room / 2
            )
            if beside:
                width -= lesson.frame.width + TUTORIALS_GAP
        on_its_side = runs_in_top_bar(
            getattr(self.page, "width", None), getattr(self.page, "height", None), stacked=stacked
        )
        self.fit_panes(on_its_side)
        # Two columns: Run to Last go up into the top bar, over the right column (Simon,
        # 2026-12-20; at first only a phone on its side, SDD-15 section 8.9)
        in_top_bar = not stacked
        # Each column scrolls by itself when its panes do not fit the window's height, so the
        # Console and the Trace Table are never out of reach (a phone on its side, 2026-12-18)
        scroll = None if stacked else ft.ScrollMode.AUTO
        self.left_scroll = 0.0  # a new column starts at its top
        left = ft.Column(
            [self.editor_pane.container, self.console_pane.container],
            expand=not stacked,
            spacing=COLUMN_GAP,
            scroll=scroll,
            on_scroll=None if stacked else self.left_scrolled,
        )
        right = ft.Column(
            [
                self.step_row if in_top_bar else self.trace_controls,
                self.items_pane.container,
                self.trace_pane.container,
            ],
            expand=not stacked,
            spacing=COLUMN_GAP,
            scroll=scroll,
        )
        if stacked:
            body = ft.Column([left, right], scroll=ft.ScrollMode.AUTO, expand=True, spacing=8)
        else:
            self.columns_width = width
            available = max(640, width - 28)
            self.left_host = ft.Container(
                left,
                width=available * self.column_split,
                expand=False,
            )
            divider = self.column_splitter()
            # Tablet: the two columns with no splitter, only the gap between them
            body = ft.Row(
                [
                    self.left_host,
                    *([divider] if self.view == COMPUTER else [ft.Container(width=8)]),
                    ft.Container(right, expand=True),
                ],
                expand=True,
                spacing=BODY_SPACING,
                tight=True,
            )
        self.place_run_controls(in_top_bar=in_top_bar, left=self.run_left(in_top_bar))
        if beside:
            body = ft.Row(
                [ft.Container(body, expand=True), lesson.box],
                expand=True,
                spacing=TUTORIALS_GAP,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        elif lesson.on:
            body = lesson.frame.layered(body)
        lesson.draw()
        self.root.controls = [self.toolbar, body]
        self.root.expand = True
        if hasattr(self.page, "update"):
            self.page.update()
            self.position_codemirror()

    def place_run_controls(self, *, in_top_bar: bool, left: float | None = None) -> None:
        """Run to Last head the right column, over the step slider; on a phone on its side
        they go up into the top bar, from `left` (the right column's left edge, so Run lines
        up with it) or, when there is no room for that, just after √π (SDD-15 section 8.9)."""
        if in_top_bar:
            self.trace_controls.controls = []
            self.run_row.wrap = False  # one row, which the top bar scrolls if it must
            if left is None:
                self.toolbar_lead = None
                self.toolbar.controls = [
                    *self.toolbar_controls,
                    ft.Container(width=COLUMN_GAP),
                    self.run_row,
                ]
            else:
                # the top bar's own buttons in a box as wide as the left column and its gap
                self.toolbar_lead = ft.Container(
                    ft.Row(list(self.toolbar_controls), spacing=8, tight=True),
                    width=left - self.toolbar.spacing,
                    alignment=ft.Alignment.CENTER_LEFT,
                )
                self.toolbar.controls = [self.toolbar_lead, self.run_row]
        else:
            self.toolbar_lead = None
            self.run_row.wrap = True
            self.toolbar.controls = list(self.toolbar_controls)
            self.trace_controls.controls = [self.run_row, self.step_row]

    def run_left(self, in_top_bar: bool) -> float | None:
        """The top bar's run group's left edge on a phone on its side with the columns side by
        side: the right column's (None to follow √π, or when the run buttons are not there)."""
        if not in_top_bar or self.left_host is None or self.left_host.width is None:
            return None
        splitter = self.view == COMPUTER
        return run_group_left(right_column_left(self.left_host.width, splitter=splitter))

    def fit_panes(self, on_its_side: bool) -> None:
        """On a phone on its side, fit the Code and Trace Table panes to the height under the
        top bar (again when that changes); give back their heights when the phone stands up."""
        if not on_its_side:
            if self.roomy_heights is not None:
                self.editor_pane.set_height(self.roomy_heights[0])
                self.trace_pane.set_height(self.roomy_heights[1])
            self.fitted_room = self.roomy_heights = None
            return
        top, _, bottom, _ = self.laid_out_insets
        height = float(getattr(self.page, "height", 0) or 0)
        room = height - top - bottom - 2 * PAGE_MARGIN - TOOLBAR_ROW
        if room == self.fitted_room:
            return  # a pane resized by hand keeps its height
        if self.roomy_heights is None:
            self.roomy_heights = (self.editor_pane.height, self.trace_pane.height)
        self.fitted_room = room
        code, trace_table = fitted_heights(room)
        self.editor_pane.set_height(code)
        self.trace_pane.set_height(trace_table)

    def on_resize(self, _: ft.PageResizeEvent) -> None:
        """A phone follows its orientation; elsewhere the size keeps picking until a view is
        chosen (SDD-15 section 8.4)."""
        width, height = self.page.width, self.page.height
        now = is_landscape(width, height)
        turned, self.landscape = self.landscape is not None and now != self.landscape, now
        if repick_view(width, height, self.view, chosen=self.view_chosen, turned=turned):
            self.view = starting_view(width, height, self.start_view)
            self.refresh_cassim_menu()  # ● on the view now showing
            _safe_update(self.cassim_menu)
        self.arrange()

    def set_view(self, view: str) -> None:
        """CASSim > Computer, Tablet or Handheld view: for this session (Start in is saved)."""
        if view == COMPUTER and page_is_phone(self.page):
            return  # greyed on a phone (SDD-15 section 8.2)
        self.view, self.view_chosen = view, True
        self.arrange()
        self.refresh_cassim_menu()
        _safe_update(self.cassim_menu)

    def stacked(self, width: float) -> bool:
        """The columns one above the other: Handheld, Computer view in a narrow window (SDD-15
        section 8.2), and Tablet where two columns cannot fit."""
        if self.view == TABLET:
            return width < MIN_COLUMNS_WIDTH
        return self.view == HANDHELD or (self.view == COMPUTER and is_narrow(width))

    def column_splitter(self) -> ft.Control:
        """The bar between the columns in Computer view, as Noether's: the narrow and widen
        arrows at its top, then a thin line to drag (Simon, 2026-12-20)."""
        arrows = [
            ft.IconButton(
                icon=ft.Semantics(label=label, content=ft.Icon(icon)),
                tooltip=label,
                on_click=lambda _, step=step: self.move_split(step),
                icon_size=10,
                width=COLUMN_SPLITTER,
                height=24,
                padding=0,
            )
            for label, icon, step in (
                ("Narrow the code column", ft.Icons.ARROW_LEFT, -SPLITTER_STEP),
                ("Widen the code column", ft.Icons.ARROW_RIGHT, SPLITTER_STEP),
            )
        ]
        line = ft.GestureDetector(
            ft.Container(
                ft.Container(width=2, bgcolor=self.theme.chip_edge),
                expand=True,
                alignment=ft.Alignment.TOP_CENTER,
                bgcolor=ft.Colors.TRANSPARENT,  # the whole width takes the drag
                tooltip="Resize columns",  # read by a screen reader, and the tests
            ),
            expand=True,
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            on_horizontal_drag_update=self.resize_columns,
            drag_interval=25,
        )
        return ft.Container(
            ft.Column(
                [*arrows, line],
                spacing=0,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=COLUMN_SPLITTER,
        )

    def resize_columns(self, event: ft.DragUpdateEvent) -> None:
        if event.global_delta is not None:
            self.move_split(event.global_delta.x)

    def move_split(self, delta: float) -> None:
        """Move the line between the columns `delta` px to the right."""
        if self.left_host is None:
            return
        width = max(640, (self.columns_width or self.room_width()) - 28)
        self.column_split = min(0.72, max(0.28, self.column_split + delta / width))
        self.left_host.width = width * self.column_split
        _safe_update(self.left_host)
        left = self.run_left(self.toolbar_lead is not None)
        if self.toolbar_lead is not None and left is not None:  # Run stays over the column
            self.toolbar_lead.width = left - self.toolbar.spacing
            _safe_update(self.toolbar_lead)
        self.position_codemirror()

    def on_keyboard(self, event: ft.KeyboardEvent) -> None:
        name = key_name(
            event.key, shift=event.shift, ctrl=event.ctrl, alt=event.alt, meta=event.meta
        )  # a Mac's Command counts as Ctrl: Cmd+S saves
        if name in VIEW_SHORTCUTS:
            self.set_view(VIEW_SHORTCUTS[name])
            return
        if (
            self.cm is None
            and (event.ctrl or event.meta)
            and event.key.lower() == "z"
            and self.typing_undo
        ):
            converted, original = self.typing_undo
            if self.source() == converted:
                self.fallback_editor.value = original
                _safe_update(self.fallback_editor)
                self.current_source = original
                self.typing_undo = None
                self.mark_dirty()
                self.refresh_line_numbers()  # the code in colour is what shows, and re-colours
                return
        if name == "Escape" and self.typing_in and not self.dialog_open():
            self.leave_text()
            return
        action = shortcuts.BY_KEY.get(name or "")
        if action is not None and self.text_keeps(action):
            return  # Option+arrows edit the text they are in (Mac and iPad)
        if action in ("open", "save") and self.dialog_open():
            return  # Ctrl+S in the Save as dialog is not a second Save
        if action is not None:
            self.shortcut(action)

    def dialog_open(self) -> bool:
        stack = getattr(self.page, "_dialogs", None)
        return any(
            getattr(dialog, "open", False) and not isinstance(dialog, ft.SnackBar)
            for dialog in list(getattr(stack, "controls", []) or [])
        )

    def shortcut(self, action: str) -> None:
        """A keyboard shortcut (`shortcuts.SHORTCUTS`): what its button or menu item does."""
        moves: dict[str, Callable[[None], None]] = {
            "step": self.step_forward,
            "back": self.step_back,
            "first": self.to_start,
            "last": self.to_end,
            "layout": self.cycle_trace_layout,
        }
        simple: dict[str, Callable[[], object]] = {
            "language": lambda: self.change_language(
                "python" if self.language == "pseudocode" else "pseudocode"
            ),
            "comment": self.toggle_comment,
            "autoformat": self.autoformat,
            "console": self.console_pane.toggle_collapsed,
            "symbols": self.open_symbols,
            "help": lambda: self.cassim_action("help"),
            "open": self.saved.open,
            "save": self.saved.save,
            "larger": lambda: self.step_text_size(1),
            "smaller": lambda: self.step_text_size(-1),
        }
        if action in moves:
            moves[action](None)
        elif action in simple:
            simple[action]()
        elif action == "run" and not (self.running or self.run_button.disabled):
            self.page.run_task(self.run_code, None)

    def autoformat(self) -> None:
        """Doc > Autoformat (Simon, 2026-12-20): the code's indenting and spacing tidied, with
        a short note of what changed; Ctrl+Z gives the code back as it was."""
        source = self.source()
        try:
            if self.language == "python":
                result = format_python(source, self.indent_width)
            else:
                result = format_pseudocode(source, self.indent_width)
        except FormatError as error:
            self.shell.notice("Autoformat", str(error))
            return
        if result.text != source:
            self.replace_code(result.text)
        self.shell.say(result.summary())

    def replace_code(self, text: str) -> None:
        """All the code replaced as one edit, which Ctrl+Z undoes; the caret stays on its line."""
        if self.cm is not None:
            from pyodide.ffi import to_js  # ty: ignore[unresolved-import]  # noqa: PLC0415

            line = int(self.cm.getCursor().line)
            last = int(self.cm.lastLine())
            end = to_js({"line": last, "ch": len(str(self.cm.getLine(last)))})
            self.cm.replaceRange(text, to_js({"line": 0, "ch": 0}), end, "+autoformat")
            self.cm.setCursor(to_js({"line": min(line, int(self.cm.lastLine())), "ch": 0}))
            return  # the editor's change event brings the text back to Python
        caret = self.editor_selection[1]
        row = self.source().count("\n", 0, caret)
        lines = text.split("\n")
        start = sum(len(line) + 1 for line in lines[: min(row, len(lines) - 1)])
        self.fallback_editor.value = text
        self.current_source = text
        self.fallback_editor.selection = ft.TextSelection(start, start)
        self.editor_selection = (start, start)
        self.highlighted_line = 0  # the trace no longer matches the code
        self.refresh_line_numbers()
        _safe_update(self.fallback_editor)
        self.mark_dirty()

    def apply_indent(self) -> None:
        """The editor's own indent (Tab and a new line in a block) follows the setting."""
        if self.cm is not None:
            self.cm.setOption("indentUnit", self.indent_width)
            self.cm.setOption("tabSize", self.indent_width)

    def toggle_comment(self) -> None:
        """Ctrl+/: comment out the lines the selection touches, or uncomment them."""
        if self.cm is not None:
            return  # CodeMirror's own keys
        source = str(self.fallback_editor.value or "")
        start, end = sorted(self.editor_selection)
        first = source.count("\n", 0, start)
        last = source.count("\n", 0, max(start, end - 1 if end > start else end))
        lines = source.split("\n")
        marker = "#" if self.language == "python" else "//"
        lines[first : last + 1] = shortcuts.toggle_comment(lines[first : last + 1], marker)
        text = "\n".join(lines)
        self.fallback_editor.value = text
        self.current_source = text
        line_start = sum(len(line) + 1 for line in lines[:first])
        line_end = sum(len(line) + 1 for line in lines[: last + 1]) - 1
        self.fallback_editor.selection = ft.TextSelection(line_start, line_end)
        self.editor_selection = (line_start, line_end)
        self.highlighted_line = 0  # the trace no longer matches the code
        self.refresh_line_numbers()
        self.mark_dirty()

    def step_text_size(self, steps: int) -> None:
        """Alt+= and Alt+-: Appearance's text size a step (10%) larger or smaller, for every
        app, as the dialog's slider sets it."""
        appearance = self.shell.appearance
        size = round(appearance.text_scale + steps * 0.1, 2)
        size = min(MAX_TEXT_SIZE, max(MIN_TEXT_SIZE, size))
        if size == appearance.text_scale:
            return
        self.shell.save_appearance(replace(appearance, text_size=size))
        self.apply_theme()

    def open_shortcuts(self) -> None:
        """CASSim > Keyboard shortcuts…: the table the keys and hover hints come from."""
        show_shortcuts(
            self.page,
            [(s.shown, s.what) for s in shortcuts.SHORTCUTS],
            shortcuts.NOTE,
            dialog_width(self.page, 460),
        )

    def open_modes(self, _: object = None) -> None:
        """The Modes panel (Simon, 2026-12-24): every mode in words. A choice holds at once."""
        # each name beside its choices: all three fit a phone on its side
        choices = [
            ft.Row(
                [
                    ft.Text(name, weight=ft.FontWeight.BOLD, width=72),
                    ft.SegmentedButton(
                        segments=[
                            ft.Segment(value=value, label=_mode_text(label))
                            for value, label in options
                        ],
                        selected=[getattr(self, attribute)],
                        show_selected_icon=False,
                        style=_control_style(self.theme),
                        on_change=lambda e, a=attribute: self.choose_mode(
                            a, str(e.control.selected[0])
                        ),
                    ),
                ],
                spacing=8,
                tight=True,
            )
            for name, attribute, options in MODES
        ]
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Modes"),
                scrollable=True,
                content=ft.Column(
                    [
                        ft.Text(
                            "Saved with this program. Changes apply from the next run.", size=12
                        ),
                        *choices,
                        ft.Text(
                            "Complex gives roots and logs of negative numbers an answer: "
                            "√(-4) is 2ⅈ. In Real it is an error.",
                            size=12,
                            font_family="Roboto",
                            font_family_fallback=[MATH_FONT],
                        ),
                    ],
                    tight=True,
                    spacing=8,
                ),
                actions=[ft.TextButton("Close", on_click=lambda _: self.page.pop_dialog())],
            )
        )

    def choose_mode(self, attribute: str, value: str) -> None:
        """One mode of the program changed: it is kept, and `*` shows."""
        setattr(self, attribute, value)
        self.show_modes()
        self.show_name()

    def show_modes(self) -> None:
        """The modes on the toolbar's button, short; its name says them in full."""
        full = [
            next(label for value, label in options if value == getattr(self, attribute))
            for _, attribute, options in MODES
        ]
        words = ", ".join(label.split()[-1] for label in full)
        short = {"Radian": "Rad", "Degree": "Deg", "ℝ Real": "ℝ", "ℂ Complex": "ℂ"}
        self.mode_button.content = _mode_text(
            "  ".join(short.get(label, label) for label in full), f"Modes: {words}"
        )
        self.mode_button.tooltip = f"Modes of this program: {words}"
        _safe_update(self.mode_button)

    def typing_aid_available(self) -> bool:
        """The typing aid (Settings) converts only Pseudocode written in Unicode symbols."""
        return self.typing_aid and self.language == "pseudocode" and self.symbol_style == "unicode"

    def update_typing_aids(self) -> None:
        if not self.typing_aid_available():
            self.typing_undo = None
        if self.cm is not None:
            self.cm.setOption("cassimTypingAids", self.typing_aid_available())
        # The palette's symbols (←, ×, √()) are pseudocode: greyed in Python (SDD-15)
        python = self.language == "python"
        if self.symbol_button.disabled != python:
            self.symbol_button.disabled = python
            _safe_update(self.symbol_button)

    async def run_code(self, _: ft.Event[ft.Button] | None) -> None:
        if not self.tutorials.tapped("Run"):
            return
        try:
            await self._run_code()
        finally:
            self.tutorials.ran()

    async def _run_code(self) -> None:
        source = self.source()
        try:
            trace_source = (
                python_to_pseudocode(self.python_translation_source(), indent=self.indent_width)
                if self.language == "python"
                else source
            )
        except (SyntaxError, TranslationError) as error:
            self.shell.notice("Cannot trace Python", str(error))
            return
        self.running = True
        self.cancelled = False
        self.console_inputs = []
        self.run_button.disabled = True
        self.stop_button.visible = True
        self.busy.visible = True
        self.status.value = "Running..."
        _safe_update(self.status)
        _safe_update(self.busy)
        await asyncio.sleep(0.02)  # let the page show it before the run holds Python up
        try:
            result = run(
                trace_source,
                self.settings(),
                trace=True,
                cancelled=lambda: self.cancelled,
            )
        finally:  # Run can always be pressed again, even after a fault in the run itself
            self.running = False
            self.busy.visible = False
            _safe_update(self.busy)
            self.run_button.disabled = False
            self.stop_button.visible = False
            _safe_update(self.run_button)
            _safe_update(self.stop_button)
        # code changed since the run took it (while the page showed "Running...") still needs a run
        self.dirty = self.source() != source
        self.run_button.content = "Run *" if self.dirty else "Run"
        self.current_source = self.source()
        self.trace_source = trace_source
        self.result = result
        self.horizontal_full = None
        self.open_on_step = True  # the first step after a run shows a folded trace
        self.choices = trace.vertical_choices(result, self.settings())
        constants = set(self.constant_names())
        self.selection = trace.VerticalSelection(
            tuple(name for name in self.choices.variables if name not in constants),
            self.condition_selection_values(),
        )
        self.cursor = 0
        self.console.value = "\n".join(result.output)
        if result.error:
            self.console.value = "\n".join(
                part for part in (self.console.value, console_error(result.error)) if part
            )
        self.build_variables()
        self.update_trace()
        _safe_update(self.run_button)
        _safe_update(self.stop_button)
        _safe_update(self.console)
        self.scroll_console_end()
        if result.output or result.error:
            self.console_pane.set_collapsed(False)
            _safe_update(self.console_pane.container)
            self.position_codemirror()

    def stop_code(self, _: ft.Event[ft.Button]) -> None:
        self.cancelled = True

    def last_cursor(self) -> int:
        """Where Last puts the trace: after its last step."""
        return 0 if self.result is None else sum(s.kind != "halt" for s in self.result.steps)

    def open_folded_trace(self) -> None:
        """The first First, Back, Step or Last after a run opens a folded Trace Table: stepping
        is for watching it. Folded again, it stays so until the next run (a phone's student
        may want the code in view; Simon, 2026-12-21)."""
        if not getattr(self, "open_on_step", False):
            return
        self.open_on_step = False
        if self.trace_pane.collapsed:
            self.trace_pane.toggle_collapsed()

    def to_start(self, _: ft.Event[ft.Button] | None) -> None:
        if not self.tutorials.tapped("First"):
            return
        self.open_folded_trace()
        self.cursor = 0
        self.update_trace()
        self.tutorials.ran()

    def to_end(self, _: ft.Event[ft.Button] | None) -> None:
        if not self.tutorials.tapped("Last"):
            return
        self.open_folded_trace()
        self.cursor = self.last_cursor()
        self.update_trace()
        self.tutorials.ran()

    def step_stops(self) -> list[int]:
        """Where Step stops: after each top-level row, with the lines of any call on it run
        (step over; they are examined in the call's window)."""
        return [] if self.result is None else trace.step_over_stops(self.result)

    def step_back(self, _: ft.Event[ft.Button] | None) -> None:
        if not self.tutorials.tapped("Back"):
            return
        self.open_folded_trace()
        self.cursor = max((stop for stop in self.step_stops() if stop < self.cursor), default=0)
        self.update_trace()
        self.tutorials.ran()

    def step_forward(self, _: ft.Event[ft.Button] | None) -> None:
        if not self.tutorials.tapped("Step"):
            return
        self.open_folded_trace()
        stops = self.step_stops()
        self.cursor = next((stop for stop in stops if stop > self.cursor), self.cursor)
        self.update_trace()
        self.tutorials.ran()

    # -- what a lesson does (`cassim.devices.pseudocode.ui.tutorials`) ---------------------------

    def press(self, name: str) -> None:
        """A button, by the name a lesson gives it (Show me and Back's replay)."""
        moves: dict[str, Callable[[None], None]] = {
            "Step": self.step_forward,
            "Back": self.step_back,
            "First": self.to_start,
            "Last": self.to_end,
            "Trace": self.cycle_trace_layout,
        }
        if name in moves:
            moves[name](None)
        elif name in ("Pseudocode", "Python"):
            self.change_language(name.lower())

    def set_lesson_source(self, text: str) -> None:
        """A lesson's program in the editor, replacing what is there."""
        self.set_columns()
        self.set_source(text)

    def load_lesson_program(self, program: str) -> None:
        """An example a lesson loads, in the language showing."""
        self.load_example(program, ask=False)

    def dump_program(self) -> str:
        """The student's program, put aside during a lesson."""
        return self._dump(self.saved.name)

    def restore_program(self, text: str) -> None:
        """The student's program back after a lesson."""
        self._load_saved(text, self.saved.name)

    def scrubbing(self, event: ft.Event[ft.Slider]) -> None:
        """While the slider is dragged only the count follows it: the table waits."""
        stops = self.step_stops()
        self.status.value = f"{round(event.control.value or 0)} / {len(stops)} steps"
        _safe_update(self.status)

    def scrubbed(self, event: ft.Event[ft.Slider]) -> None:
        stops = self.step_stops()
        reached = min(len(stops), max(0, round(event.control.value or 0)))
        self.cursor = stops[reached - 1] if reached else 0
        self.update_trace()
        self.tutorials.changed()

    def variable_toggle(self, name: str) -> Callable[[ft.Event[ft.Checkbox]], None]:
        def toggle(event: ft.Event[ft.Checkbox]) -> None:
            values = set(self.selection.variables)
            if bool(event.control.value):
                values.add(name)
            else:
                values.discard(name)
            self.selection = trace.VerticalSelection(
                tuple(value for value in self.choices.variables if value in values),
                self.selection.conditions,
            )
            self.update_trace()

        return toggle

    def condition_toggle(self, label: str) -> Callable[[ft.Event[ft.Checkbox]], None]:
        def toggle(event: ft.Event[ft.Checkbox]) -> None:
            values = set(self.selection.conditions)
            if bool(event.control.value):
                values.add(label)
            else:
                values.discard(label)
            labels = self.condition_labels()
            selected = set()
            for item in labels:
                if item in values:
                    selected.add(item)
                    selected_line = item.partition(":")[0].strip()
                    if selected_line.isdigit():
                        selected.update(
                            step.cond[0]
                            for step in (self.result.steps if self.result is not None else [])
                            if step.line == int(selected_line) and step.cond is not None
                        )
            self.selection = trace.VerticalSelection(
                self.selection.variables,
                tuple(selected),
            )
            self.update_trace()

        return toggle

    def function_toggle(self, name: str) -> Callable[[ft.Event[ft.Checkbox]], None]:
        labels = tuple(label for label in self.condition_labels() if f"{name}(" in label)

        def toggle(event: ft.Event[ft.Checkbox]) -> None:
            selected_labels = set(
                label for label in self.condition_labels() if label in self.selection.conditions
            )
            if bool(event.control.value):
                selected_labels.update(labels)
            else:
                selected_labels.difference_update(labels)
            self.selection = trace.VerticalSelection(
                self.selection.variables,
                self.condition_values_for(selected_labels),
            )
            self.update_trace()

        return toggle

    def constant_names(self) -> tuple[str, ...]:
        if self.result is None:
            return ()
        counts: dict[str, int] = {}
        for step in self.result.steps:
            for change in step.changes:
                counts[change.name] = counts.get(change.name, 0) + 1
        return tuple(name for name in self.choices.variables if counts.get(name) == 1)

    def function_names(self) -> tuple[str, ...]:
        if self.result is None:
            return ()
        found: dict[str, None] = {}
        for step in self.result.steps:
            if step.function:
                found.setdefault(step.function, None)
        return tuple(found)

    def constant_value(self, name: str) -> str:
        if self.result is None:
            return ""
        for step in self.result.steps:
            for change in step.changes:
                if change.name == name:
                    return arith.format_value(change.new, self.settings(), minus=arith.MINUS)
        return ""

    @staticmethod
    def symbol_section(label: str, controls: list[ft.Control]) -> ft.Column:
        return ft.Column(
            [
                ft.Text(label, weight=ft.FontWeight.BOLD, size=13),
                *controls,
            ],
            spacing=3,
            tight=True,
        )

    def resize_symbol_columns(
        self,
        divider: int,
        event: ft.DragUpdateEvent,
    ) -> None:
        if event.global_delta is None or len(self.symbol_columns) != SYMBOL_COLUMN_COUNT:
            return
        left = divider
        right = divider + 1
        total = self.symbol_widths[left] + self.symbol_widths[right]
        left_width = min(
            total - 90,
            max(90, self.symbol_widths[left] + event.global_delta.x),
        )
        self.symbol_widths[left] = left_width
        self.symbol_widths[right] = total - left_width
        for control, width in zip(self.symbol_columns, self.symbol_widths, strict=True):
            control.width = width
            _safe_update(control)

    def symbol_divider(self, index: int) -> ft.GestureDetector:
        def resize(event: ft.DragUpdateEvent) -> None:
            self.resize_symbol_columns(index, event)

        return ft.GestureDetector(
            ft.Container(
                ft.Icon(ft.Icons.DRAG_INDICATOR, size=12),
                width=POINTER_TARGET,
                expand=True,
                tooltip=f"Resize Symbols column {index + 1}",
                alignment=ft.Alignment.CENTER,
            ),
            mouse_cursor=ft.MouseCursor.RESIZE_LEFT_RIGHT,
            on_horizontal_drag_update=resize,
            drag_interval=25,
        )

    def ordered(self, names: tuple[str, ...] | list[str]) -> list[str]:
        """`names` in the order the student chose, the rest after them in the code's order."""
        place = {name: index for index, name in enumerate(self.column_order)}
        return sorted(names, key=lambda name: place.get(name, len(place)))

    def heading(self, column: str, name: str) -> str:
        return self.column_labels.get(column, name)

    def column_item(  # noqa: PLR0913
        self,
        control: ft.Control,
        column: str,
        name: str,
        *,
        moves_into: list[ft.PopupMenuItem] | None = None,
        among: list[str] | None = None,
        layout: str | None = None,
    ) -> ft.Control:
        """A Variables-area item with its column's menu: rename it, and move a variable's column
        (Simon, 2026-12-20: the loop variable first, say). A call's window keeps its own move
        items (`moves_into`), among its own variables, shown or hidden by its own `layout`."""
        items = [
            ft.PopupMenuItem(content="Rename column…", on_click=lambda _: self.rename(column, name))
        ]
        if column.startswith("variable:"):
            moves = [
                ft.PopupMenuItem(
                    content=label,
                    on_click=lambda _, step=step: self.move(name, step, among),
                    visible=(layout or self.trace_mode) != "horizontal",
                )
                for label, step in (("Move to first", None), ("Move left", -1), ("Move right", 1))
            ]
            (self.move_items if moves_into is None else moves_into).extend(moves)
            items += moves
        menu = ft.PopupMenuButton(
            icon=ft.Icons.MORE_VERT,
            icon_size=18,
            tooltip=f"Column {self.heading(column, name)}",
            items=items,
        )
        return ft.Row([control, menu], spacing=0, tight=True)

    def item_label(self, column: str, name: str) -> str:
        """The item as it is in the code, with its column's own heading if it has one."""
        heading = self.heading(column, name)
        return name if heading == name else f"{name} ({heading})"

    def move(self, name: str, step: int | None, among: list[str] | None = None) -> None:
        """A variable's column to the first place, or one place left or right, `among` a call's
        variables or the program's. One order serves both: the names moved keep the places they
        had between them, so the other names' order does not change."""
        order = self.ordered(self.choices.variables if among is None else among)
        if name not in order:
            return
        index = order.index(name)
        order.remove(name)
        order.insert(0 if step is None else max(0, min(len(order), index + step)), name)
        known = dict.fromkeys([*self.column_order, *self.ordered(self.choices.variables), *order])
        moved = iter(order)
        self.column_order = tuple(next(moved) if n in order else n for n in known)
        self.columns_changed()

    def rename(self, column: str, name: str) -> None:
        """Rename a column of the vertical trace; an empty name gives back the code's."""
        field = ft.TextField(
            value=self.heading(column, name),
            label="Heading",
            helper="Type F_n for Fₙ or x^2 for x². Leave it empty for the name in the code.",
            autofocus=True,
        )

        def done(_: object = None) -> None:
            text = column_heading(str(field.value or ""))
            if text and text != name:
                self.column_labels[column] = text
            else:
                self.column_labels.pop(column, None)
            self.page.pop_dialog()
            self.columns_changed()

        field.on_submit = done
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(f"Rename column {name}"),
                content=field,
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton("Rename", on_click=done),
                ],
            )
        )

    def columns_changed(self) -> None:
        """The arrangement belongs to the program: its name shows the change, and the trace and
        the Variables area show the new arrangement."""
        self.vertical_widths = (None, None, [])
        self.show_name()
        if self.result is not None:
            self.build_variables()
        self.update_trace()
        self.refresh_call_windows()

    def show_move_items(self) -> None:
        """Move only where the variables are columns: not in the horizontal trace."""
        wanted = self.trace_mode != "horizontal"
        for item in self.move_items:
            if item.visible != wanted:
                item.visible = wanted
                _safe_update(item)

    def build_variables(self) -> None:
        self.move_items = []
        constants = set(self.constant_names())
        variables = tuple(
            name for name in self.ordered(self.choices.variables) if name not in constants
        )
        functions = self.function_names()
        labels = self.condition_labels()
        variable_controls: list[ft.Control] = [
            self.column_item(
                ft.Checkbox(
                    label=self.item_label(f"variable:{name}", name),
                    value=name in self.selection.variables,
                    on_change=self.variable_toggle(name),
                ),
                f"variable:{name}",
                name,
            )
            for name in variables
        ]
        constant_controls: list[ft.Control] = [
            self.column_item(
                ft.Checkbox(
                    label=(
                        f"{self.item_label(f'variable:{name}', name)} = {self.constant_value(name)}"
                    ),
                    value=name in self.selection.variables,
                    on_change=self.variable_toggle(name),
                ),
                f"variable:{name}",
                name,
            )
            for name in self.ordered(self.choices.variables)
            if name in constants
        ]
        function_controls: list[ft.Control] = [
            *(
                ft.Checkbox(
                    label=name,
                    value=any(
                        f"{name}(" in label and label in self.selection.conditions
                        for label in labels
                    ),
                    on_change=self.function_toggle(name),
                )
                for name in functions
            ),
            *(
                self.column_item(
                    ft.Checkbox(
                        label=self.item_label(f"condition:{expression}", label),
                        value=label in self.selection.conditions,
                        on_change=self.condition_toggle(label),
                    ),
                    f"condition:{expression}",
                    expression,
                )
                for label in labels
                for expression in (label.partition(": ")[2],)
            ),
        ]
        for controls in (variable_controls, constant_controls, function_controls):
            if not controls:
                controls.append(ft.Text("None", size=12))
        sections = [
            self.symbol_section("Variables", variable_controls),
            self.symbol_section("Constants", constant_controls),
            self.symbol_section("Functions", function_controls),
        ]
        self.symbol_columns = [
            ft.Container(section, width=width, alignment=ft.Alignment.TOP_LEFT)
            for section, width in zip(sections, self.symbol_widths, strict=True)
        ]
        self.trace_items.controls = [
            ft.Row(
                [
                    self.symbol_columns[0],
                    self.symbol_divider(0),
                    self.symbol_columns[1],
                    self.symbol_divider(1),
                    self.symbol_columns[2],
                ],
                spacing=2,
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
        ]
        if hasattr(self.page, "update"):
            _safe_update(self.trace_items)

    def condition_labels(self) -> tuple[str, ...]:
        """Each boolean expression the program's own lines ran, once, labelled by source line.
        Conditions inside a function belong to its calls' windows, as its variables do."""
        if self.result is None:
            return ()
        source_lines = self.trace_source.splitlines()
        found: dict[tuple[int, str], None] = {}
        for step in self.result.steps:
            if step.cond is None or step.depth > 0:
                continue
            line = step.line
            if not 1 <= line <= len(source_lines):
                continue
            source = source_lines[line - 1].strip()
            expression = source
            for prefix in ("while ", "if ", "repeat until ", "until "):
                if source.lower().startswith(prefix):
                    expression = (
                        source[len(prefix) :].strip().removesuffix(" do").removesuffix(" then")
                    )
                    break
            found.setdefault((line, expression), None)
        return tuple(f"{line}: {expression}" for line, expression in found)

    def condition_selection_values(self) -> tuple[str, ...]:
        """Labels plus runtime condition text, so the trace view can filter by source line."""
        return self.condition_values_for(self.condition_labels())

    def condition_values_for(self, labels: tuple[str, ...] | set[str]) -> tuple[str, ...]:
        values: set[str] = set(labels)
        if self.result is not None:
            for label in labels:
                line_text = label.partition(":")[0].strip()
                if line_text.isdigit():
                    line = int(line_text)
                    values.update(
                        step.cond[0]
                        for step in self.result.steps
                        if step.line == line and step.cond is not None
                    )
        return tuple(values)

    def resize_trace_column(self, key: str, event: ft.DragUpdateEvent) -> None:
        self.trace_grid.resize(key, event)

    def call_rows(self, table: trace.VerticalTable) -> dict[int, int]:
        """Row number -> step for the rows that call a function defined in the code."""
        if self.result is None:
            return {}
        steps = self.result.steps
        return {
            number: row.step
            for number, row in enumerate(table.rows)
            if row.step < len(steps) and steps[row.step].kind == "call"
        }

    def show_call(self, call: int) -> None:
        """Open one function call in a movable, resizable window: the function's code beside
        its trace (stacked on a phone), with the main trace's controls over the call's own
        steps: First, Back, Step, Last and the slider, Vertical | Horizontal where the call
        runs one loop, and its own Symbols. The code highlights the line reached; calls
        inside it open the same way (FR-TRC-013; Simon, 2026-12-21)."""
        if self.result is None:
            return
        source = CallTrace(self, call)  # a call that failed on its first line has no steps
        grid = TraceGrid(self.show_call, fallback_fonts=TRACE_FONTS)
        grid.scale = self.text_scale
        grid.edge = self.theme.chip_edge
        view = TraceView(
            source,
            grid,
            self.theme,
            notice=self.shell.notice,
            cursor=source.start(self.cursor),
        )
        source.view = view
        symbols = ft.ExpansionTile(
            title=ft.Text("Symbols", size=12, weight=ft.FontWeight.BOLD),
            controls=[source.symbols],
            dense=True,
            tile_padding=ft.Padding.symmetric(horizontal=4),
        )
        view.content.controls.insert(2, symbols)
        code_side = ft.Container(  # long lines scroll sideways rather than run under the trace
            ft.Row(
                [source.code],
                scroll=ft.ScrollMode.AUTO,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            expand=2,
            padding=ft.Padding.only(top=4),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )
        trace_side = ft.Container(view.content, expand=3)
        result = self.result
        starting = trace.call_parameters(result, call, self.settings())
        name = result.steps[call].calc
        window = CallWindow(  # side by side when it is wide enough, stacked when narrow
            self.page,
            f"{name}: {starting}" if starting else name,
            code_side,
            trace_side,
            offset=len(self.call_windows),
            on_close=self.call_windows.remove,
        )
        window.refresh = source.refresh
        source.build_symbols()
        view.draw()
        self.call_windows.append(window)
        window.open()

    def refresh_call_windows(self) -> None:
        """Headings, order or settings changed: every open call window shows them."""
        for window in self.call_windows:
            window.refresh()

    def draw_trace_table(
        self,
        columns: list[tuple[str, str, float]],
        rows: list[list[str]],
        calls: dict[int, int] | None = None,
    ) -> None:
        calls = calls or {}
        hidden = max(0, len(rows) - TRACE_ROW_WINDOW)
        if hidden:
            rows = rows[hidden:]
            calls = {number - hidden: step for number, step in calls.items() if number >= hidden}
        self.trace_note.value = (
            f"Rows 1 to {hidden} are hidden; drag the slider back to see them." if hidden else ""
        )
        self.show_trace(self.trace_grid.build(columns, rows, calls, first_step=hidden + 1))

    def show_trace(self, grid: ft.Control) -> None:
        self.trace_note.visible = bool(self.trace_note.value)
        self.trace.controls = [self.trace_note, grid]
        _safe_update(self.trace)

    def condition_name(self, line: int) -> str:
        source_lines = self.trace_source.splitlines()
        if not 1 <= line <= len(source_lines):
            return ""
        source = source_lines[line - 1].strip()
        for prefix in ("while ", "if ", "repeat until ", "until "):
            if source.lower().startswith(prefix):
                return source[len(prefix) :].strip().removesuffix(" do").removesuffix(" then")
        return source

    def update_vertical_trace(
        self,
    ) -> tuple[trace.VerticalTable, list[tuple[str, str, float]], list[list[str]]]:
        columns: list[tuple[str, str, float]] = [("__line__", "Line", LINE_COLUMN_WIDTH)]
        rows: list[list[str]] = []
        if self.result is None:
            return trace.VerticalTable([]), columns, rows
        table = trace.selected_vertical(
            self.result,
            self.settings(),
            self.selection,
            cursor=self.cursor,
        )

        condition_names = list(
            dict.fromkeys(
                name
                for step in self.result.steps
                if step.cond is not None and step.depth == 0
                for name in (self.condition_name(step.line),)
                if name and f"{step.line}: {name}" in self.selection.conditions
            )
        )
        variable_names = [
            name
            for name in self.ordered(self.choices.variables)
            if name in self.selection.variables
        ]
        rows = self.vertical_rows(table, variable_names, condition_names)
        titles = [
            *(
                (f"variable:{name}", self.heading(f"variable:{name}", name))
                for name in variable_names
            ),
            *(
                (f"condition:{name}", self.heading(f"condition:{name}", name))
                for name in condition_names
            ),
            ("__output__", "Calcs / Output"),
        ]
        # Widths fit the whole run's text (not just the rows reached), so a column keeps its
        # width while stepping and a phone does not lose Calcs off the edge (Pixel 6).
        key = self.cursor_free_key(variable_names, condition_names)
        if self.vertical_widths[0] is not self.result or self.vertical_widths[1] != key:
            whole = trace.selected_vertical(self.result, self.settings(), self.selection)
            every = self.vertical_rows(whole, variable_names, condition_names)
            widths = [
                fit_width(title, [row[index + 1] for row in every])
                for index, (_, title) in enumerate(titles)
            ]
            self.vertical_widths = (self.result, key, widths)
        columns.extend(
            (column, title, width)
            for (column, title), width in zip(titles, self.vertical_widths[2], strict=True)
        )
        return table, columns, rows

    @staticmethod
    def cursor_free_key(variables: list[str], conditions: list[str]) -> tuple[str, ...]:
        return (*variables, "|", *conditions)

    def vertical_rows(
        self, table: trace.VerticalTable, variable_names: list[str], condition_names: list[str]
    ) -> list[list[str]]:
        """The cells of each row: line, the variables, the conditions, then Calcs / Output."""
        assert self.result is not None
        steps = self.result.steps
        return [
            [
                str(row.line),
                *(row.cells.get(name, "") for name in variable_names),
                *(
                    next(iter(row.conditions.values()), "")
                    if self.condition_name(row.line) == name
                    else ""
                    for name in condition_names
                ),
                row.calc or (steps[row.step].output if row.step < len(steps) else None) or "",
            ]
            for row in table.rows
        ]

    def update_horizontal_trace(self) -> list[list[str]] | None:
        if self.result is None:
            self.draw_trace_table(
                [("__code__", "Code", VARIABLE_COLUMN_WIDTH)],
                [],
            )
            return []
        table = trace.horizontal(
            self.result,
            parse(self.trace_source),
            self.settings(),
            cursor=self.cursor,
            compact=self.compact_trace,
        )
        if table is None:
            return None
        # Widths fit the whole run's text, so a column does not change width while stepping.
        if self.horizontal_full is None or self.horizontal_full[0] is not self.result:
            whole = trace.horizontal(
                self.result,
                parse(self.trace_source),
                self.settings(),
                compact=self.compact_trace,
            )
            self.horizontal_full = (self.result, whole)
        whole = self.horizontal_full[1] or table
        widths = [
            fit_width(title, [row.cells[index] for row in whole.rows])
            for index, title in enumerate(whole.columns)
        ]
        shown = self.horizontal_passes(table)
        columns: list[tuple[str, str, float]] = [
            ("__code__", "Code", fit_width("Code", [row.code for row in table.rows])),
            *(
                (f"pass:{table.columns[index]}", table.columns[index], widths[index])
                for index in shown
            ),
        ]
        rows = [[row.code, *(row.cells[index] for index in shown)] for row in table.rows]
        hidden = len(table.columns) - len(shown)
        self.trace_note.value = (
            f"{hidden} loop passes are hidden; drag the slider to see them." if hidden else ""
        )
        self.show_trace(self.trace_grid.build_frozen(columns, rows))  # Code stays in view
        return rows

    @staticmethod
    def horizontal_passes(table: trace.HorizontalTable) -> list[int]:
        """The columns drawn: Init, then up to TRACE_PASS_WINDOW passes ending at the last
        one the cursor has reached (or the first ones before it reaches any)."""
        filled = [
            index
            for index in range(1, len(table.columns))
            if any(row.cells[index] for row in table.rows)
        ]
        last = max(filled[-1] if filled else 0, min(len(table.columns) - 1, TRACE_PASS_WINDOW))
        first = max(1, last - TRACE_PASS_WINDOW + 1)
        return [0, *range(first, last + 1)]

    def trace_pane_changed(self) -> None:
        """The pane folded or opened (it is also called as it is dragged: nothing to do)."""
        folded = self.trace_pane.collapsed
        if folded != getattr(self, "trace_folded", False):
            self.trace_folded = folded
            self.update_trace()

    def update_trace(self) -> None:
        pane = getattr(self, "trace_pane", None)
        if pane is not None and pane.collapsed:  # a long run's steps without drawing the table
            self.trace.controls = []
            _safe_update(self.trace)
            vertical = None
        elif self.trace_mode == "horizontal":
            if self.update_horizontal_trace() is not None:
                vertical = None
                rows: list[object] = []
            else:
                self.shell.notice(
                    HORIZONTAL_TITLE,
                    "This layout gives each pass of a loop its own column, so it only works "
                    "when the program has one loop, not inside another loop or a function. "
                    "Showing the vertical trace instead.",
                )
                self.trace_mode = "vertical"
                self.show_trace_layout()
                vertical, columns, rows = self.update_vertical_trace()
                self.draw_trace_table(columns, rows, self.call_rows(vertical))
        else:
            vertical, columns, rows = self.update_vertical_trace()
            self.draw_trace_table(columns, rows, self.call_rows(vertical))
        self.show_move_items()
        stops = self.step_stops()
        reached = sum(1 for stop in stops if stop <= self.cursor)
        self.status.value = f"{reached} / {len(stops)} steps"
        _safe_update(self.status)
        self.scrubber.max = max(1, len(stops))
        self.scrubber.value = reached
        self.scrubber.divisions = len(stops) if 0 < len(stops) <= SCRUBBER_TICKS else None
        self.scrubber.disabled = not stops
        _safe_update(self.scrubber)
        reached = [
            step
            for step in (self.result.steps[: self.cursor] if self.result is not None else [])
            if step.depth == 0 and step.kind != "halt"
        ]
        self.highlight_line(reached[-1].line if reached else 0)
        if self.cm is not None and vertical is not None and vertical.rows:
            line = vertical.rows[-1].line
            import js  # ty: ignore[unresolved-import]  # noqa: PLC0415
            from pyodide.ffi import to_js  # ty: ignore[unresolved-import]  # noqa: PLC0415

            self.cm.setCursor(
                to_js(
                    {"line": line - 1},
                    dict_converter=js.Object.fromEntries,
                )
            )

    def home(self, _: object = None) -> None:
        home = getattr(self.shell, "home", None)
        if home is not None:
            home()

    def open_settings(self, _: object = None) -> None:
        def switch_changed(event: ft.Event[ft.Switch]) -> None:
            event.control.value = bool(event.control.value)
            _safe_update(event.control)

        line_numbers = ft.Switch(
            label="Line numbers",
            value=self.line_numbers_visible,
            tooltip="Show source line numbers in the Code pane.",
            on_change=switch_changed,
        )
        typing_aid = ft.Switch(
            label="Typing aid",
            value=self.typing_aid,
            on_change=switch_changed,
            tooltip=(
                "Convert unambiguous spellings such as <-, <= and \\theta while typing. "
                "Plain names such as pi are never changed."
            ),
        )
        indent = ft.Dropdown(
            label="Indent",
            value=str(self.indent_width),
            options=[ft.DropdownOption(key=str(n), text=f"{n} spaces") for n in INDENTS],
            tooltip="Spaces a block is indented by, in the code and in Doc ▸ Autoformat.",
        )
        compact_trace = ft.Switch(
            label="Compact horizontal trace",
            value=self.compact_trace,
            on_change=switch_changed,
            tooltip="Passes headed 1, 2, 3, showing values and ✓ or ✗ without the code.",
        )
        code_style = ft.Dropdown(
            label="Code style",
            value=self.code_style,
            options=[
                ft.DropdownOption(key="monospace", text="Monospace"),
                ft.DropdownOption(key="formatted", text="Formatted (linear)"),
            ],
        )
        symbol_style = ft.Dropdown(
            label="Symbols",
            value=self.symbol_style,
            options=[
                ft.DropdownOption(key="unicode", text="Unicode symbols"),
                ft.DropdownOption(key="ascii", text="Plain ASCII"),
            ],
        )

        start = ft.Dropdown(
            label="Start in",
            value=self.start_view or COMPUTER,
            options=[ft.DropdownOption(key=v.id, text=v.label) for v in STANDARD_VIEWS],
        )
        # CASSim's own, at the bottom: turning a phone (decision 0054)
        turn = self.shell.turn_field() if hasattr(self.shell, "turn_field") else None

        def save(_: ft.Event[ft.TextButton]) -> None:
            self.start_view = str(start.value or COMPUTER)
            self.line_numbers_visible = bool(line_numbers.value)
            self.typing_aid = bool(typing_aid.value)
            if int(indent.value or INDENTS[0]) != self.indent_width:
                self.indent_width = int(indent.value or INDENTS[0])
                self.apply_indent()
            if bool(compact_trace.value) != self.compact_trace:
                self.compact_trace = bool(compact_trace.value)
                self.horizontal_full = None  # its widths were fitted to the other form
                self.update_trace()
            self.code_style = str(code_style.value or "monospace")
            new_symbol_style = str(symbol_style.value or "unicode")
            if new_symbol_style != self.symbol_style:
                old_source = self.source()
                self.symbol_style = new_symbol_style
                new_source = convert_symbols(old_source, new_symbol_style)
                if new_source != old_source:
                    self.set_source(new_source)
                    self.typing_undo = (new_source, old_source)
            self.symbol_style = new_symbol_style
            if self.cm is not None:
                self.cm.setOption("lineNumbers", self.line_numbers_visible)
                self.cm.refresh()
            else:
                self.line_number_gutter.visible = self.line_numbers_visible
                _safe_update(self.line_number_gutter)
            self.apply_code_style()
            _safe_update(self.fallback_editor)
            self.update_typing_aids()
            self.save_editor_settings()
            self.page.pop_dialog()
            if turn is not None:
                turn.apply()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Settings"),
                scrollable=True,  # a phone's short screen: the settings scroll, Save stays below
                content=ft.Column(
                    [
                        code_style,
                        symbol_style,
                        indent,
                        start,
                        ft.Divider(),
                        line_numbers,
                        typing_aid,
                        compact_trace,
                        ft.Text(
                            "Typing aid converts unambiguous symbols while you type. "
                            "Plain names such as pi are never changed.",
                            size=12,
                        ),
                        ft.Text(
                            "Formatted keeps linear source; it uses a proportional display face.",
                            size=12,
                        ),
                        *((ft.Divider(), turn.control) if turn is not None else ()),
                    ],
                    tight=True,
                    spacing=8,
                ),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.TextButton("Save", on_click=save),
                ],
            )
        )

    def open_appearance(self, _: object = None) -> None:
        """CASSim > Appearance…: the theme shared with Home and every app (SDD-15 section 7.3)."""

        def save(appearance: Appearance) -> None:
            self.shell.save_appearance(appearance)
            self.apply_theme()

        CodeAppearanceDialog(self.page, self.shell.appearance, save, on_preview=self.apply_theme)


def mount(shell: Shell) -> CodeApp:
    return CodeApp(shell)


CALL_UNAVAILABLE = (
    "This layout gives each pass of a loop its own column, so it only works when the function "
    "runs one loop, with no loop inside it. Showing the vertical trace instead."
)


SYMBOLS_ROWS = 3  # a call window's Symbols shows this many variables, then scrolls
SYMBOLS_HEIGHT = 140.0  # part of a fourth row shows, so it is seen to scroll


class CallTrace:
    """One function call, for its window's `TraceView`: the lines run directly inside it, the
    cursors Step stops at (a call made inside it is one step), its tables and its code. Its
    variables share the main trace's headings and order; which are shown is chosen for each
    function, so every call of it shows the same columns."""

    unavailable = CALL_UNAVAILABLE

    def __init__(self, app: CodeApp, call: int) -> None:
        assert app.result is not None
        self.app, self.call = app, call
        self.result = app.result
        self.settings = app.settings()
        self.program = parse(app.trace_source)
        self.function = self.result.steps[call].function
        self.whole = trace.call_table(self.result, self.settings, call)
        self.direct = trace.call_steps(self.result, call)
        inside = [step for step in self.result.steps[call + 1 :] if step.kind != "halt"]
        depth = self.result.steps[call].depth
        last = call
        for step in inside:
            if step.depth <= depth:
                break
            last = step.index
        self.end = last + 1
        self.source = trace.function_source(self.program, self.function)
        self.code = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=0)
        self.symbols = ft.Column(spacing=2, tight=True, scroll=ft.ScrollMode.AUTO)
        self.move_items: list[ft.PopupMenuItem] = []
        self.view: TraceView | None = None
        self.widths: tuple[tuple[str, ...], list[float]] | None = None

    # ---- what the view asks -------------------------------------------------------------------

    def stops(self) -> list[int]:
        return [*(step.index for step in self.direct[1:]), self.end] if self.direct else []

    def start(self, cursor: int) -> int:
        """Where the window opens: as far as the main trace had reached, or the call's end."""
        stops = self.stops()
        reached = [stop for stop in stops if stop <= cursor]
        return reached[-1] if reached else (stops[-1] if stops else 0)

    def chosen(self) -> list[str]:
        """The variables shown, in the main trace's order."""
        hidden = self.app.call_hidden.get(self.function, frozenset())
        return [name for name in self.app.ordered(self.whole.variables) if name not in hidden]

    def table(self, cursor: int, layout: str) -> Drawn | None:
        for item in self.move_items:  # moving columns is for the vertical layout
            item.visible = layout != "horizontal"
        if layout == "horizontal":
            return self.horizontal(cursor)
        app = self.app
        table = trace.call_table(self.result, self.settings, self.call, cursor=cursor)
        names = self.chosen()
        rows = app.vertical_rows(table, names, [])
        titles = [
            *((f"variable:{name}", app.heading(f"variable:{name}", name)) for name in names),
            ("__output__", "Calcs / Output"),
        ]
        key = tuple(title for _, title in titles)
        if self.widths is None or self.widths[0] != key:  # the whole call's text: steady widths
            every = app.vertical_rows(self.whole, names, [])
            self.widths = (
                key,
                [
                    fit_width(title, [row[index + 1] for row in every])
                    for index, (_, title) in enumerate(titles)
                ],
            )
        columns: list[Column] = [
            ("__line__", "Line", LINE_COLUMN_WIDTH),
            *(
                (column, title, width)
                for (column, title), width in zip(titles, self.widths[1], strict=True)
            ),
        ]
        return Drawn(columns, rows, app.call_rows(table))

    def horizontal(self, cursor: int) -> Drawn | None:
        app = self.app
        table = trace.call_horizontal(
            self.result,
            self.program,
            self.settings,
            self.call,
            cursor=cursor,
            compact=app.compact_trace,
        )
        whole = trace.call_horizontal(
            self.result, self.program, self.settings, self.call, compact=app.compact_trace
        )
        if table is None or whole is None:
            return None
        widths = [
            fit_width(title, [row.cells[index] for row in whole.rows])
            for index, title in enumerate(whole.columns)
        ]
        shown = app.horizontal_passes(table)
        columns: list[Column] = [
            ("__code__", "Code", fit_width("Code", [row.code for row in table.rows])),
            *((f"pass:{table.columns[i]}", table.columns[i], widths[i]) for i in shown),
        ]
        rows = [[row.code, *(row.cells[i] for i in shown)] for row in table.rows]
        hidden = len(table.columns) - len(shown)
        note = f"{hidden} loop passes are hidden; drag the slider to see them." if hidden else ""
        return Drawn(columns, rows, note=note, frozen=True)

    def moved(self, cursor: int) -> None:
        """Highlight the line of the last row reached (the `define` line before the first)."""
        reached = [step for step in self.direct if step.index < cursor]
        current = reached[-1].line if reached else (self.source[0][0] if self.source else 0)
        theme = self.app.theme
        self.code.controls = [
            ft.Container(
                ft.Row(
                    [
                        ft.Text(str(number), width=28, text_align=ft.TextAlign.RIGHT),
                        ft.Text(text, font_family=CODE_FONT, no_wrap=True),
                    ],
                    spacing=8,
                ),
                bgcolor=theme.line_highlight if number == current else None,
                padding=ft.Padding.symmetric(horizontal=4, vertical=1),
            )
            for number, text in self.source
        ]
        _safe_update(self.code)

    # ---- its Symbols --------------------------------------------------------------------------

    def build_symbols(self) -> None:
        """A tick for each of the call's variables, with the main trace's column menu."""
        app = self.app
        self.move_items = []
        layout = self.view.layout if self.view is not None else "vertical"
        shown = set(self.chosen())
        items: list[ft.Control] = [
            app.column_item(
                ft.Checkbox(
                    label=app.item_label(f"variable:{name}", name),
                    value=name in shown,
                    on_change=self.toggle(name),
                ),
                f"variable:{name}",
                name,
                moves_into=self.move_items,
                among=self.whole.variables,
                layout=layout,
            )
            for name in app.ordered(self.whole.variables)
        ]
        self.symbols.controls = items or [ft.Text("None", size=12)]
        # a long list scrolls, so the table below it keeps its room (a phone's window is short)
        self.symbols.height = SYMBOLS_HEIGHT if len(items) > SYMBOLS_ROWS else None
        _safe_update(self.symbols)

    def toggle(self, name: str) -> Callable[[ft.Event[ft.Checkbox]], None]:
        def changed(event: ft.Event[ft.Checkbox]) -> None:
            app = self.app
            hidden = app.call_hidden.get(self.function, frozenset())
            app.call_hidden[self.function] = (
                hidden - {name} if bool(event.control.value) else hidden | {name}
            )
            app.refresh_call_windows()  # every call of this function shows the same columns

        return changed

    def refresh(self) -> None:
        self.widths = None
        self.build_symbols()
        if self.view is not None:
            self.view.draw()
