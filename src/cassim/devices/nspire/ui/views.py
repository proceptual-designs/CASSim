"""The Flet views (FR-DEV-002, FR-DEV-004, FR-DEV-006) over one `AppState`."""

from __future__ import annotations

import asyncio
import contextlib
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import cos, pi, radians, sin
from typing import Any, cast

import flet as ft
import flet.canvas as cv

from cassim.app import scene_canvas, screen_form
from cassim.app.cassim_menu import GLYPH_MARKS, LOCK_MARK, mark_control
from cassim.app.code_text import (
    CODE_FONT,
    CODE_FONT_FILE,
    CODE_FONT_SOURCE,
    caret_after_text,
    keep_cursor,
)
from cassim.app.extras import tag
from cassim.app.math_canvas import PAD, MathLine, draw
from cassim.app.orientation import SettingField
from cassim.app.press import pressable
from cassim.app.program_trace_view import ProgramTraceView
from cassim.app.program_view import ProgramView
from cassim.app.screen_form import choice_style
from cassim.app.theme import DARK, Theme
from cassim.app.warning import warning_mark
from cassim.core.results import latex_for_markdown
from cassim.core.settings import updated
from cassim.device import math_layout
from cassim.device.editor import Editor, cursor_offset, estimated_width, format_target
from cassim.device.editor_ast import text_ems
from cassim.device.keys import Action
from cassim.device.menu import MenuView, Panel, Row
from cassim.device.pointer import Pointer
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.notes import Notes
from cassim.devices.nspire.pages.program import EXTRA, ProgramPage
from cassim.devices.nspire.pages.spreadsheet import AreaPane, Spreadsheet, pane_boxes
from cassim.devices.nspire.screen import Line, Screen, Tile
from cassim.devices.nspire.statistics_plot import area_scene, p_value_scene
from cassim.devices.nspire.ui import page_layout
from cassim.devices.nspire.ui.graph_table_view import GraphTableView
from cassim.devices.nspire.ui.graphs_view import GraphsView
from cassim.devices.nspire.ui.layout import COMPUTER_COLUMN_PADDING, SCREEN_H, SCREEN_W
from cassim.devices.nspire.ui.notes_view import NotesView
from cassim.devices.nspire.ui.sheet_view import SheetView
from cassim.devices.nspire.ui.split_view import SplitView
from cassim.devices.nspire.ui.state import AUTO_VIEW, MATH_SIZES, SORTER, AppState, Mode
from cassim.devices.nspire.ui.statistics_view import StatisticsView
from cassim.devices.nspire.ui.template_icons import HEIGHT as ICON_H
from cassim.devices.nspire.ui.template_icons import ICONS, Icon, Slot, Stroke
from cassim.devices.nspire.ui.template_icons import WIDTH as ICON_W

# Arrows and shapes are not in the default font, and the browser's fallback font comes from a
# Google server, which the offline build cannot reach (FR-PWA-002). They are set in a vendored font.
SYMBOL_FONT = "Symbols"
SYMBOL_FONT_FILE = "fonts/NotoSansSymbols2-Regular.ttf"
SYMBOLS = frozenset("◀▶▲▼␣●⏎▸□▮▦✓")  # ✓ too: Android's own fallback drew it as a box
MATH_FONT = "Math"
MATH_FONT_FILE = "fonts/NotoSansMath-Regular.ttf"
FONTS = {
    SYMBOL_FONT: SYMBOL_FONT_FILE,
    MATH_FONT: MATH_FONT_FILE,
    CODE_FONT: CODE_FONT_FILE if sys.platform == "emscripten" else CODE_FONT_SOURCE,
}
_FONT_OF = dict.fromkeys(SYMBOLS, SYMBOL_FONT) | dict.fromkeys("∠⇒⇔", MATH_FONT)


MULTI_CLICK = 0.45  # seconds between the clicks of a double or triple click
_ANY_PLACE = "*"  # a click that the next one counts with wherever it lands


def history_band(theme: Theme) -> str:
    """The light band behind every other history pair: a faint wash of the theme's screen text
    colour, so it follows every theme (Dark is the default)."""
    return "#14" + theme.screen_text[1:]


WIDTH_SLACK = 1.06  # drawn maths against its estimated width: a little room to spare
LINE_PADDING = 12  # a history row's padding, left and right together
PAIR_GAP = 1.5  # ems kept between an entry and its result on one line
SCROLL_MARGIN = 3.0  # ems the cursor is kept from a cut edge, so what is next to it shows
TO_END = -1.0  # a scroll offset: the end of the line


def scroll_offset(offset: float, cursor: float, total: float, view: float, margin: float) -> float:
    """Where a long line is scrolled to, in pixels, so its cursor (`cursor` pixels from the
    line's left) stays `margin` inside a window `view` wide. The line moves only when the cursor
    comes that near an edge, and never past its own ends."""
    margin = min(margin, view / 3)
    if cursor - offset < margin:
        offset = cursor - margin
    elif cursor - offset > view - margin:
        offset = cursor - view + margin
    return max(0.0, min(offset, total - view))


class Strip:
    """A long line that scrolls sideways: its scrolling row, kept between redraws so it keeps
    its place, where it is scrolled to in pixels, and whether that is still to be applied."""

    def __init__(self) -> None:
        self.row = ft.Row(scroll=ft.ScrollMode.HIDDEN, tight=True, expand=True)
        self.offset = 0.0
        self.due = False


async def _scroll_strip(strip: Strip) -> None:
    """Scroll a long line sideways to where its cursor is, and again a moment later: the first
    can run before the line's new width is laid out and then stops short, as the history's
    scroll to its end can. Each scroll goes to where the strip should be by then, so a later
    key's place is never undone. The
    window may be too busy to answer in time, or the row may have gone (the line got shorter,
    the page changed): the next redraw scrolls again, so a scroll that fails is dropped."""
    for wait in (_SETTLE, 0.0):
        with contextlib.suppress(RuntimeError, TimeoutError):
            await strip.row.scroll_to(offset=strip.offset, duration=0)
        await asyncio.sleep(wait)


def cut_off(
    content: ft.Control,
    theme: Theme,
    size: float,
    *,
    left: bool,
    right: bool,
) -> ft.Control:
    return cut_strip(Strip(), content, theme, size, more=(left, right))


def cut_strip(
    strip: Strip, content: ft.Control, theme: Theme, size: float, *, more: tuple[bool, bool]
) -> ft.Control:
    """`content` on one line, cut at the screen's edges; ◂ and ▸ mark the sides that have
    `more` (left, right). Both marks keep their room when not shown, so the line does not shift
    as they come and go."""

    def mark(sign: str, shown: bool) -> ft.Control:
        return ft.Text(
            sign, size=size * 0.6, color=theme.screen_text, no_wrap=True, opacity=1 if shown else 0
        )

    strip.row.controls = [content]
    return ft.Row(
        [mark("◂", more[0]), strip.row, mark("▸", more[1])],
        spacing=2,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def mark_width(size: float) -> float:
    """The room one ◂ or ▸ takes beside a cut line, with its gap."""
    return size * 0.6 * 0.6 + 2


def label_text(text: str, **style: object) -> ft.Text:
    """Text whose arrows and symbols use the vendored fonts; `style` is `ft.Text` keywords."""
    if not _FONT_OF.keys() & set(text):
        return ft.Text(text, **style)  # ty: ignore[invalid-argument-type]
    spans: list[ft.TextSpan] = []
    run = ""
    for ch in text:
        if not run or _FONT_OF.get(ch) == _FONT_OF.get(run[0]):
            run += ch
            continue
        spans.append(_span(run))
        run = ch
    spans.append(_span(run))
    return ft.Text(spans=spans, **style)  # ty: ignore[invalid-argument-type]


def _span(run: str) -> ft.TextSpan:
    font = _FONT_OF.get(run[0])
    style = None if font is None else ft.TextStyle(font_family=font)
    return ft.TextSpan(run, style=style)


def icon_canvas(icon: Icon, scale: float, colour: str) -> cv.Canvas:
    """A template icon drawn at `scale` screen pixels per handheld pixel. Slots are thinner than
    the strokes, so the fixed parts of a template stand out from the places to type in."""

    def paint(width: float) -> ft.Paint:
        return ft.Paint(
            color=colour,
            stroke_width=width * scale,
            style=ft.PaintingStyle.STROKE,
            stroke_cap=ft.StrokeCap.ROUND,
            stroke_join=ft.StrokeJoin.ROUND,
        )

    shapes: list[cv.Shape] = []
    for shape in icon:
        if isinstance(shape, Stroke):
            (x, y), *rest = shape.points
            elements: list[cv.Path.PathElement] = [cv.Path.MoveTo(x * scale, y * scale)]
            elements.extend(cv.Path.LineTo(x * scale, y * scale) for x, y in rest)
            shapes.append(cv.Path(elements, paint=paint(1.1)))
        elif isinstance(shape, Slot):
            side = shape.side * scale
            shapes.append(cv.Rect(shape.x * scale, shape.y * scale, side, side, paint=paint(0.6)))
        else:
            shapes.append(
                cv.Text(
                    shape.x * scale,
                    shape.y * scale,
                    shape.text,
                    style=ft.TextStyle(size=shape.size * scale, color=colour, italic=shape.italic),
                    alignment=ft.Alignment.CENTER,
                )
            )
    return cv.Canvas(shapes, width=ICON_W * scale, height=ICON_H * scale)


SELECTED_KEY = "picked-line"
_SETTLE = 0.08  # seconds: a redraw's new lines are laid out by then, for a second scroll


def _scroll_key() -> ft.ScrollKey:
    """The key `scroll_to` finds the picked line by (Flet's stubs hide ScrollKey's argument)."""
    return cast("Any", ft.ScrollKey)(value=SELECTED_KEY)


ENTRY_ROOM = 56  # blank space kept below the entry: the list scrolls once 3/4 of the screen is used
MENU_W, MENU_W_WIDE = 200, 400  # a menu panel, in Handheld and in Computer mode
GRID_CELL = 26  # a grid menu's cell (11 fit the handheld's 320 px)
SHORT_CELL = 2  # characters that fit a grid cell at full size
# Rows of a menu shown at once in Computer mode before the screen's height is known
MENU_ROWS_WIDE = 16
# A menu is as tall as the screen allows (Simon, 2026-12-18), so its rows are counted from
# what is left of the screen's height (all in handheld pixels): the title bar, a panel's
# padding, header, hint line, and the ▲ ▼ rows only when it does not show every row.
TITLE_H, PANEL_PAD, HEADER_H, HINT_H, ARROW_H, LIST_ROW_H = 20, 8, 18, 16, 14, 19.5
DOC_NAME_WIDTH = 105  # handheld px reserved for the document name beside the page number
MENU_STEP_Y = 6  # each submenu sits this far lower than its parent


# The pointer's arrow in handheld pixels, tip at (0, 0): CASSim's own drawing
POINTER_SHAPE = ((0, 0), (0, 13), (3.5, 10), (6, 15.5), (8, 14.6), (5.6, 9.4), (10, 9.4))
# Seconds between the pointer's moves, and how long the page takes over each. The page takes
# longer than the gap, so a move that arrives late (they do, on a phone) finds the arrow still
# moving and it does not stop and start: at 1/30 s with the same time for both, the joystick
# was jerky on a Pixel 6 (Simon, 2026-11-30).
POINTER_TICK = 1 / 20
POINTER_GLIDE = 1.5 * POINTER_TICK
NO_POINTER = [ft.PointerDeviceType.INVERTED_STYLUS]  # a detector that is to hear nothing
TOUCH_TEXT = 1.2  # a plot's text on a touch screen, against a mouse's


# A hint that is a keyboard shortcut (Ctrl+N, Alt+Shift+H, F1, Esc): beside its menu item in
# Computer view. Any other hint (a command's syntax, "Not in CASSim yet") goes under the menu.
_MODIFIERS = r"(?:(?:Ctrl|Alt|Shift|Cmd)\+)"
_NAMED_KEYS = r"(?:F\d{1,2}|Esc|Enter|Tab|Delete|Del|Home|End|Backspace|Insert|Page ?Up|Page ?Down)"
_SHORTCUT = re.compile(
    rf"{_MODIFIERS}+\S"  # a modifier and one key: Ctrl+C, Ctrl+◀
    rf"|{_MODIFIERS}*{_NAMED_KEYS}"  # a named key, alone or with modifiers: F1, Delete
)


def is_shortcut(hint: str) -> bool:
    return bool(hint) and _SHORTCUT.fullmatch(hint.strip()) is not None


def _double_arrow(turn: float) -> tuple[tuple[float, float], ...]:
    """A double-headed arrow through (8, 8), turned `turn` radians from left-right."""
    flat = ((0, 8), (4, 4), (4, 6.5), (12, 6.5), (12, 4), (16, 8), (12, 12), (12, 9.5))
    flat += ((4, 9.5), (4, 12))
    c, s = cos(turn), sin(turn)
    return tuple((8 + (x - 8) * c - (y - 8) * s, 8 + (x - 8) * s + (y - 8) * c) for x, y in flat)


def _curved_arrow() -> tuple[tuple[float, float], ...]:
    """A curved arrow about (8, 8): a band from -40° round over the top to 220°, with a head at
    its end."""
    start, end, steps = radians(-40), radians(220), 12
    outer, inner = 6.0, 3.0

    def at(radius: float, angle: float) -> tuple[float, float]:
        return 8 + radius * cos(angle), 8 - radius * sin(angle)

    angles = [start + (end - start) * n / steps for n in range(steps + 1)]
    head = end + radians(28)
    return (
        *(at(outer, angle) for angle in angles),
        at(outer + 2, end),
        at((outer + inner) / 2, head),
        at(inner - 2, end),
        *(at(inner, angle) for angle in reversed(angles)),
    )


# The pointer's other shapes, as the mouse's cursors over the Graphs page (`graph_drag.hover`):
# outline and the point a click goes to, in handheld pixels. CASSim's own drawings.
POINTER_SHAPES: dict[str, tuple[tuple[tuple[float, float], ...], tuple[float, float]]] = {
    "move": (
        (
            (8, 0),
            (11.5, 3.5),
            (9.5, 3.5),
            (9.5, 6.5),
            (12.5, 6.5),
            (12.5, 4.5),
            (16, 8),
            (12.5, 11.5),
            (12.5, 9.5),
            (9.5, 9.5),
            (9.5, 12.5),
            (11.5, 12.5),
            (8, 16),
            (4.5, 12.5),
            (6.5, 12.5),
            (6.5, 9.5),
            (3.5, 9.5),
            (3.5, 11.5),
            (0, 8),
            (3.5, 4.5),
            (3.5, 6.5),
            (6.5, 6.5),
            (6.5, 3.5),
            (4.5, 3.5),
        ),
        (8, 8),
    ),
    "slide": (_double_arrow(0), (8, 8)),
    # an open hand over a label, text or a point (the device's, run 9, R9-J1, R9-J3)
    "grab": (
        (
            (3, 11),
            (3, 4),
            (4.5, 4),
            (4.5, 8),
            (5, 8),
            (5, 2),
            (6.5, 2),
            (6.5, 8),
            (7, 8),
            (7, 1),
            (8.5, 1),
            (8.5, 8),
            (9, 8),
            (9, 2),
            (10.5, 2),
            (10.5, 8),
            (11, 8),
            (11, 5),
            (12.5, 5),
            (12.5, 11),
            (11, 15),
            (5, 15),
        ),
        (8, 8),
    ),
    "stretch": (_double_arrow(-pi / 4), (8, 8)),
    # a curved arrow while a line would turn (the device's, run 10, R10-N5)
    "turn": (_curved_arrow(), (8, 8)),
}


def pointer_mark(scale: float, theme: Theme, shape: str = "") -> ft.Container:
    """The pointer's arrow, hidden until the centre key moves it. Its tip is the place a click
    goes to; a short glide between steps keeps the motion smooth at a low step rate. On a
    Graphs page it can take another `shape` (`POINTER_SHAPES`), centred on that place."""
    points = POINTER_SHAPES[shape][0] if shape in POINTER_SHAPES else POINTER_SHAPE
    (x, y), *rest = points
    outline: list[cv.Path.PathElement] = [cv.Path.MoveTo(x * scale, y * scale)]
    outline.extend(cv.Path.LineTo(x * scale, y * scale) for x, y in rest)
    outline.append(cv.Path.Close())
    canvas = cv.Canvas(
        [
            cv.Path(outline, paint=ft.Paint(color=theme.pointer_fill, style=ft.PaintingStyle.FILL)),
            cv.Path(
                outline,
                paint=ft.Paint(
                    color=theme.pointer_edge,
                    stroke_width=max(1.0, scale),
                    style=ft.PaintingStyle.STROKE,
                    stroke_join=ft.StrokeJoin.ROUND,
                ),
            ),
        ],
        width=(16 if shape in POINTER_SHAPES else 11) * scale,
        height=16 * scale,
    )
    return ft.Container(
        canvas,
        left=0,
        top=0,
        visible=False,
        animate_position=ft.Animation(int(POINTER_GLIDE * 1000), ft.AnimationCurve.LINEAR),
    )


@dataclass(frozen=True)
class MenuBox:
    """Where one menu panel was drawn, in the body's pixels, and what its parts are: enough to
    turn a pointer click into the action a tap on that part sends."""

    depth: int
    left: float
    top: float
    width: float
    pad: float
    header: float
    arrow: float
    line: float  # a list row, or a grid line
    cell: float  # a grid cell and the space after it
    columns: int  # 0 for a list
    count: int  # rows (or cells) in the panel
    start: int  # the first line shown
    stop: int  # one past the last line shown
    lines: int
    step: int  # rows that ▲ and ▼ page by
    active: bool  # the deepest panel, the only one that pages
    back: str  # a submenu header's `menu_pick` target; "" on the top panel
    hint: float  # the hint line's height under the rows, or 0

    @property
    def shown(self) -> int:
        return self.stop - self.start

    @property
    def height(self) -> float:
        more = (self.start > 0) + (self.stop < self.lines)
        return 2 * self.pad + self.header + more * self.arrow + self.shown * self.line + self.hint

    def hit(self, x: float, y: float) -> tuple[Action, str] | None:
        """The action for a click at (`x`, `y`) inside this panel, or None for a dead part."""
        y -= self.top + self.pad
        up = self.arrow if self.start else 0.0
        rows = self.shown * self.line
        page = ("menu_page", str(self.step)) if self.active else None
        if y < 0:
            hit = None
        elif y < self.header:
            hit = ("menu_pick", self.back) if self.back else None
        elif y < self.header + up:
            hit = ("menu_page", str(-self.step)) if self.active else None
        elif y < self.header + up + rows:
            hit = self._row(x, int((y - self.header - up) // self.line))
        elif self.stop < self.lines and y < self.header + up + rows + self.arrow:
            hit = page
        else:
            hit = None
        return hit

    def _row(self, x: float, line: int) -> tuple[Action, str] | None:
        """A list row, or a grid cell found from `x`."""
        index = self.start + line
        if self.columns:
            column = int((x - self.left - self.pad) // self.cell)
            if not 0 <= column < self.columns:
                return None
            index = index * self.columns + column
        return ("menu_pick", f"{self.depth}:{index}") if index < self.count else None


def math(latex: str, theme: Theme, size: float = 20) -> ft.Markdown:
    """LaTeX drawn on the Flutter canvas (decision 0014)."""
    return ft.Markdown(
        f"${latex_for_markdown(latex)}$" if latex else " ",
        extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
        fit_content=True,
        latex_style=ft.TextStyle(color=theme.screen_text, size=size),
    )


def window_start(line: int, lines: int, shown: int) -> int:
    """The first line a panel shows: the highlighted `line` is kept in the middle, except near
    the ends of the list."""
    return max(0, min(line - shown // 2, lines - shown))


def scroll_line(line: int, lines: int, shown: int, step: int) -> int:
    """Where the highlight goes so the window moves one line (`step` 1 down, -1 up). The
    highlight is first brought to the window's middle, since the window centres on it; at the
    end of the list it stops."""
    middle = window_start(line, lines, shown) + shown // 2
    target = max(line, middle) + 1 if step > 0 else min(line, middle) - 1
    return max(0, min(lines - 1, target))


class DragSteps:
    """Turns a vertical drag into whole-row steps: finger up (a negative delta) is a step down
    the list, as when a touch screen list follows the finger."""

    def __init__(self) -> None:
        self.travel = 0.0

    def reset(self) -> None:
        self.travel = 0.0

    def feed(self, delta: float, row: float) -> list[int]:
        """The steps (+1 down the list, -1 up) for a move of `delta` with rows `row` high."""
        self.travel += delta
        steps: list[int] = []
        while row > 0 and abs(self.travel) >= row:
            sign = 1 if self.travel > 0 else -1
            self.travel -= sign * row
            steps.append(-sign)
        return steps


LIVE_LINES = 60  # of a running program: more would make each redraw slow
STATUS_FIELDS = ("angle", "calc", "domain")  # the order of the words in the status line


STUB_NOTICE = "CASSim has no page of this type. Python is written on a Program Editor page."
STUB_HELP = (
    "Doc ▸ Insert ▸ Program Editor adds one, with Pseudocode and Python on in Document "
    "settings…; Doc ▸ Page layout ▸ Delete page removes this one; "
    "undo takes it away again."
)


class CalculatorView:
    """The screen: title bar, history, entry line and the error dialog."""

    _strips: dict[str, Strip]  # long lines scrolled sideways: "entry", "recall"
    touch_screen = False  # fingers are used (the App says): plots get larger text and handles
    on_stop: Callable[[], None] = staticmethod(lambda: None)  # a running program's Stop button
    in_pane = False  # this draws a split page's pane that is not in use: its body alone shows
    pointer_shape = ""  # the pointer's arrow, or what a drag from it does (`POINTER_SHAPES`)

    def __init__(
        self,
        state: AppState,
        theme: Theme = DARK,
        on_action: Callable[[Action, str], None] = lambda action, arg: None,
        shift: Callable[[], bool] = lambda: False,
        on_setting: Callable[[str], None] = lambda name: None,
    ) -> None:
        self.state = state
        self.on_setting = on_setting
        self.theme = theme
        self.on_action = on_action
        self.shift, self._follow = shift, False
        self.status = ft.Row(spacing=8, tight=True)
        self.title = ft.Text(size=12, color=theme.title_text)
        # The entry line sits in the list with a blank line under it, so the end of the list always
        # leaves room below the entry. A Column, not a ListView: it builds every line, so
        # `scroll_to` can find a line by key (Up selects a line to recall, and the view follows
        # it). The scrolling is steered after each redraw (`follow_selection`), never by Flet's
        # `auto_scroll`: turning that off to follow a picked line reset the view to the top, and
        # once off the end it stopped pinning, which hid the last result (Simon, 2026-11-20).
        self.history = ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=False,
            spacing=2,
            on_scroll=self._scrolled,  # where it is scrolled to, for pointer clicks
        )
        self.entry = ft.Container(padding=ft.Padding.symmetric(horizontal=6, vertical=2))
        self.error = ft.Container(visible=False, alignment=ft.Alignment.CENTER, expand=True)
        self.menu = ft.Container(visible=False, alignment=ft.Alignment.TOP_LEFT, expand=True)
        self._form_layer()
        # A one-finger drag on an open menu scrolls it (a CASSim touch feature; the device has
        # none). The detector wraps the lasting menu layer, so a drag outlives each redraw.
        self._drag = DragSteps()
        self._menu_view: MenuView | None = None
        self._boxes: list[MenuBox] = []  # where each open panel was drawn, for pointer clicks
        # While the pointer is in use the history reports its sizes (see `_measure`)
        self.measuring = False
        self._calculator_shown = False
        # history child (by identity: the entry line is the same control every redraw, and
        # Flet reports a size only when it changes) -> height
        self._heights: dict[int, float] = {}
        self._clicked = False  # the next pick came from a click: the line is in view already
        # the line a click picked, which the view does not follow, and where it was scrolled to
        self._held, self._keep = _NO_LINE
        self._tapped: str | None = None  # a line whose maths took a tap its line may see too
        self._to_end = False  # after this redraw, scroll the history to its end (the entry line)
        self._strips = {}
        self._last_drawn: tuple[object, ...] | None = None  # what the last Calculator redraw showed
        self._line_sizes: dict[str, tuple[float, float]] = {}  # "row:entry" -> width, height
        self._side_by_side: dict[int, bool] = {}  # history row -> entry and result on one line
        self._history_page: object | None = None
        self._history_rows: dict[
            int, tuple[tuple[Line, Line, float, float, Theme, float], ft.Control, bool]
        ] = {}
        self._scroll: float | None = None  # the history's scroll offset, once reported
        self._shown = 1  # lines the deepest open panel shows
        # the last click, for double and triple clicks
        self._tap_time, self._tap_count, self._tap_target = -1.0, 0, ""
        # This layer covers the screen, and a detector lets a touch through to what is under
        # it while still taking part in it. With no menu open it took every drag with 18 px
        # of up or down in it, so a pan of a graph that was not level did nothing (Pixel 6,
        # 2026-11-30): until a menu opens it listens to no kind of pointer that is in use.
        # It stays in the page, since the browser's accessibility tree counts on it: without
        # it a click on the sheet arrived as a tap with no place.
        self.menu_layer = menu_layer = ft.GestureDetector(
            self.menu,
            allowed_devices=NO_POINTER,
            on_vertical_drag_start=lambda _: self._drag.reset(),
            on_vertical_drag_update=self._drag_menu,
            on_vertical_drag_end=lambda _: self._drag.reset(),
        )
        # The page number and document name form one group on the left; settings stay right
        # (FR-DOC-010), leaving the centre clear for phone cutouts.
        self.doc_name = ft.Text(
            size=12,
            color=theme.title_text,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self.doc_box = ft.Container(
            self.doc_name,
            width=state.px(DOC_NAME_WIDTH),
        )
        page_number = pressable(
            ft.Container(self.title, tooltip="Page sorter"),
            lambda: self.on_action("dialog", SORTER),
        )
        title_bar = ft.Container(
            ft.Row(
                [
                    page_number,
                    self.doc_box,
                    ft.Container(expand=True),
                    self.status,
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                expand=True,
            ),
            bgcolor=theme.title_bar,
            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        )
        # The Lists & Spreadsheet page draws here instead of the history (slice 3b)
        self.sheet_view = SheetView(
            theme,
            on_action,
            lambda: state.scale,
            click=self._click,
            hold=self._hold,
        )
        self.sheet_view.shift = shift
        self.graphs_view = self._graphs_view(theme, on_action)
        self.statistics_view, self.notes_view, self.program_view = (
            StatisticsView(theme, on_action, lambda: state.scale, self.plot_text_scale),
            NotesView(theme, on_action, lambda: state.scale, self._device_keys, shift),
            ProgramView(
                theme,
                on_action,
                lambda: state.scale,
                self._device_keys,
                hint="Define name()=",
                indent=lambda: state.system.code_indent,
            ),
        )
        # A sheet page's panes (decision 0034 item 2): the sheet and up to three more, placed by
        # `pane_boxes`; `pane_boxes_shown` keeps where each went, for pointer clicks.
        self.sheet_panes = ft.Stack([], expand=True)
        self.pane_boxes_shown: list[tuple[float, float, float, float]] = []
        self.body_size: Callable[[], tuple[float, float]] = lambda: (320.0, 200.0)  # set by the App
        self.trace_view = ProgramTraceView(  # the App shows it, in place of all this
            theme, on_action, lambda: state.system.zoom
        )
        self.split = SplitView(  # a split page: this view draws the pane in use
            self, lambda: CalculatorView(state, theme, on_action, shift)
        )
        self.body = body = ft.Column([self.history], expand=True, spacing=0)
        # The pointer the keypad's centre key moves. Its place is in pixels of this layer, the
        # body's own frame under the title bar, which is also the sheet's frame.
        self._pointer_drawn = (state.px(1), "")  # the scale and shape the arrow is drawn at
        self.pointer = pointer_mark(state.px(1), theme)
        self.page_stack = ft.Stack([body, self.error, menu_layer], expand=True)
        # A dialog is centred on the whole screen, over the title bar too (emulator run 9,
        # R9-I1), so its layer covers the screen; the pointer stays on top, in the body's frame.
        self.control = ft.Container(
            ft.Stack(
                [
                    ft.Column(
                        [title_bar, self.page_stack],
                        spacing=0,
                    ),
                    self.form_layer,
                    # placed straight in the screen's stack, its top moved down by the title
                    # bar: a full-size layer over the page would take the mouse's cursor from
                    # the cells below it (their context-menu cursor gives the right-click)
                    self.pointer,
                ],
            ),
            bgcolor=theme.screen,
            border_radius=6,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        )

    def _form_layer(self) -> None:
        """A dialog on the screen (Handheld and Tablet views, decision 0047), over the page."""
        self.form_layer = ft.Container(visible=False, left=0, top=0, right=0, bottom=0)
        self.form_scroll = screen_form.FormScroll()  # where its rows are scrolled to

    def refresh(self) -> None:
        self.split.place()
        self._refresh()
        if not self.in_pane:
            calculator = calculator_of(self.state.document.current)
            tracing = calculator is not None and self.state.tracing
            self.trace_view.refresh(calculator.trace if calculator and tracing else None)
            layers = [*self.split.controls(), self.error, self.menu_layer]
            self.page_stack.controls = layers
            self._screen_form()

    def page_size(self) -> tuple[float, float]:
        """The room for the application in use: the screen under its title bar, or its pane."""
        box = self.split.box
        return self.body_size() if box is None else box[2:]

    def _screen_form(self) -> None:
        """The dialog open on the screen, if any, drawn over the page."""
        form = self.state.screen_form
        self.form_layer.visible = form is not None
        if form is None:
            self.form_layer.content = None
            return
        width, height = self.body_size()
        look = screen_form.Look(
            self.theme,
            self.state.px,
            (width, height + self.state.px(TITLE_H)),  # the whole screen (R9-I1)
            touch=self.touch_screen,
            plain=True,
        )
        self.form_layer.content = screen_form.draw(
            form, look, lambda arg: self.on_action("form", arg), self.form_scroll
        )

    def _refresh(self) -> None:
        screen = self.state.screen()
        self.title.value = screen.title
        size = self.state.px(12)
        self._refresh_status(screen.status, size)
        self.title.size = size
        self.set_doc_title(self.state.doc_title)
        # a screen narrowed by a larger text size takes the room from the name, not the status
        narrower = SCREEN_W - self.screen_room()[0] if self.state.mode.device else 0.0
        self.doc_box.width = self.state.px(max(0.0, DOC_NAME_WIDTH - narrower))
        sheet = self.state.sheet
        self._prepare_history(screen)
        if sheet is not None and screen.sheet is not None:
            self._calculator_shown = False
            self._refresh_sheet(sheet)
            self._error(screen)
            self._menu(screen.menu)
            return
        if self._refresh_graphs(screen):
            return
        if screen.sorter is None and (
            self._refresh_statistics(screen) or self._refresh_notes(screen)
        ):
            return
        self.body.controls = [self.history]
        if screen.sorter is not None:  # the page sorter, in place of the page
            self.history.controls = [self._sorter_bar(), *map(self._sorter_row, screen.sorter)]
            self._calculator_shown = False
            self._follow = True  # the highlighted tile stays in view
            self._error(screen)
            self._menu(screen.menu)
            return

        if screen.stub is not None or screen.empty:  # nothing behind it yet, or an empty pane
            notice = (
                press_menu(self.theme, self.state.px)
                if screen.stub is None
                else stub_notice(screen.stub, self.theme, self.state.px)
            )
            self.history.controls = [notice]
            self._calculator_shown = self._follow = False
            self._error(screen)
            self._menu(screen.menu)
            return
        self.entry.content = self._entry(screen)
        self._side_by_side.clear()
        pairs = [
            self._history_pair(screen.lines[number], screen.lines[number + 1], number)
            for number in range(0, len(screen.lines) - 1, 2)
        ]
        self._history_rows = {
            n: row for n, row in self._history_rows.items() if n < len(screen.lines)
        }
        picked = next((n for n, line in enumerate(screen.lines) if line.selected), None)
        self.history.controls = [
            ft.Container(height=self.state.px(6)),  # the first line is not cut off by the title bar
            *pairs,
            self.entry,
            *self._live_program(),
            ft.Container(height=self.state.px(ENTRY_ROOM)),
        ]
        self._calculator_shown = True
        self._measure()
        # While a line is picked the view follows it; otherwise it goes to the entry line at the
        # end, when the page, the history or the entry line has changed (a redraw for nothing
        # else leaves a history the user has scrolled back through where it is)
        shown = (id(self.state.document.current), len(screen.lines), screen.entry, picked)
        self._to_end = picked is None and (shown != self._last_drawn or self._running())
        self._last_drawn = shown
        if picked is None:  # the view goes to its end, which Flet may not report
            self._scroll = None
        # follow a picked line (Up, ctrl+7), but not one picked by a click: it is under the
        # finger or the pointer, and scrolling would move it away. A click is followed by more
        # than one redraw, so remember the line it picked until another line is picked.
        if self._clicked:
            self._clicked, self._held = False, picked
        elif picked != self._held:  # another line, or none: the click's line is let go
            self._held = self._keep = None
        self._follow = picked is not None and picked != self._held
        self._error(screen)
        self._menu(screen.menu)

    def _refresh_statistics(self, screen: Screen) -> bool:
        statistics = self.state.statistics
        if statistics is None:
            return False
        self._calculator_shown = False
        self.body.controls = [self.statistics_view.control]
        self.statistics_view.refresh(statistics, *self.page_size())
        self._follow = False
        self._error(screen)
        self._menu(screen.menu)
        return True

    def _device_keys(self) -> bool:
        """Handheld and Tablet view on a touch screen: the device's keys type, as on the device,
        and the phone's keyboard stays down."""
        return self.touch_screen and self.state.mode is not Mode.COMPUTER

    def _refresh_notes(self, screen: Screen) -> bool:
        notes = self.state.notes
        if notes is None:
            return False
        self._calculator_shown = False
        if isinstance(notes, Notes):
            self.body.controls = [self.notes_view.control]
            covered = self.state.covered or self.in_pane
            self.notes_view.touch = self.touch_screen
            self.notes_view.refresh(notes, *self.page_size(), covered=covered)
        elif isinstance(notes, ProgramPage):
            self.body.controls = [self.program_view.control]
            self.program_view.refresh(notes, covered=self.state.covered)
        self._follow = False
        self._error(screen)
        self._menu(screen.menu)
        return True

    def _refresh_graphs(self, screen: Screen) -> bool:
        graphs = self.state.graphs
        if graphs is None or not screen.graphs:
            return False
        self._calculator_shown = False
        self.body.controls = [self.graphs_view.control]
        width, height = self.page_size()
        if self.state.mode is Mode.COMPUTER and self.split.box is None and not self.in_pane:
            width -= 2 * COMPUTER_COLUMN_PADDING
        self.graphs_view.refresh(graphs, width, height)
        self._follow = False
        self._error(screen)
        self._menu(screen.menu)
        return True

    def _refresh_sheet(self, sheet: Spreadsheet) -> None:
        width, height = self.page_size()
        table = self.state.sheet_table()
        if table is not None:
            self.function_table_view.refresh(table, width, height)
            self.body.controls = [self.function_table_view.control]
            return
        boxes = pane_boxes(1 + len(sheet.panes), width, height)
        self.pane_boxes_shown = boxes
        _, _, pane_width, pane_height = boxes[0]
        self.sheet_view.refresh(sheet, pane_width, pane_height)
        # The sheet's own control is placed, not wrapped: a wrapping container stopped a touch
        # long press reaching the grid (the e2e long-press test).
        sheet_control = self.sheet_view.control
        sheet_control.left, sheet_control.top, sheet_control.width, sheet_control.height = boxes[0]
        controls: list[ft.Control] = [sheet_control]
        colours = {
            "ink": self.theme.screen_text,
            "axis": self.theme.sheet_axis,
            "curve1": self.theme.screen_accent,
            "curve2": self.theme.selection,
        }
        for pane, box in zip(sheet.panes, boxes[1:], strict=True):
            _, _, pane_width, pane_height = box
            scene = (
                area_scene(pane.plot, pane_width, pane_height)
                if isinstance(pane, AreaPane)
                else p_value_scene(pane.plot, pane_width, pane_height)
                if pane.plot is not None
                else None
            )
            content = scene_canvas.canvas(scene, colours) if scene is not None else None
            controls.append(self._placed(ft.Container(content), box, divider=True))
        self.sheet_panes.controls = controls
        self.body.controls = [self.sheet_panes]
        self._follow = False

    def _placed(
        self, control: ft.Control, box: tuple[float, float, float, float], *, divider: bool = False
    ) -> ft.Control:
        left, top, width, height = box
        return ft.Container(
            control,
            left=left,
            top=top,
            width=width,
            height=height,
            border=ft.Border.all(0.5, self.theme.sheet_grid) if divider else None,
        )

    def _refresh_status(self, status: str, size: float) -> None:
        words = status.split()
        settings = [word for word in words if word != "CAPS"]
        self.status.controls = [
            *(
                [self._status_field("CAPS", size * 0.65, len(STATUS_FIELDS))]
                if "CAPS" in words
                else []
            ),
            *(self._status_field(word, size, number) for number, word in enumerate(settings)),
        ]

    def set_doc_title(self, title: str) -> None:
        """Append the unsaved marker to the displayed filename."""
        dirty = title.startswith("*")
        name = title[1:] if dirty else title
        self.doc_name.value = f"{name}*" if dirty else name
        self.doc_name.size = self.state.px(12)

    def _prepare_history(self, screen: Screen) -> None:
        page = self.state.document.current
        if (
            page is not self._history_page
            or self.measuring
            or screen.sorter is not None
            or screen.stub is not None
            or screen.sheet is not None
        ):
            self._history_rows.clear()
            self._history_page = page

    def _sorter_unit(self) -> float:
        """Pixels per sorter unit: the Handheld screen's scale, larger on the Computer screen."""
        return self.state.px(1) * (1.6 if self.state.mode is Mode.COMPUTER else 1)

    def _sorter_bar(self) -> ft.Control:
        """Move the highlighted page earlier or later, delete it, undo, redo, and close."""
        unit, theme, act = self._sorter_unit(), self.theme, self.on_action
        buttons = (
            (ft.Icons.ARROW_BACK, "Move page earlier", "move_page", "-1"),
            (ft.Icons.ARROW_FORWARD, "Move page later", "move_page", "1"),
            (ft.Icons.DELETE_OUTLINE, "Delete page (del)", "delete_page", ""),
            (ft.Icons.UNDO, "Undo (ctrl+Z)", "undo_pages", ""),
            (ft.Icons.REDO, "Redo (ctrl+Y)", "redo_pages", ""),
            (ft.Icons.CLOSE, "Close the sorter (enter or esc)", "dialog", SORTER),
        )
        return ft.Container(
            ft.Row(
                [
                    pressable(
                        icon_chip_box(icon, tip, theme, size=14 * unit),
                        lambda a=a, g=g: act(a, g),
                    )
                    for icon, tip, a, g in buttons
                ],
                spacing=4 * unit,
                wrap=True,
            ),
            padding=ft.Padding.only(left=4 * unit, top=4 * unit, right=4 * unit),
        )

    def _sorter_row(self, row: tuple[Tile, ...]) -> ft.Control:
        """One Problem: its name, then its pages as tiles."""
        unit, theme = self._sorter_unit(), self.theme
        return ft.Container(
            ft.Column(
                [
                    ft.Text(f"Problem {row[0].problem + 1}", size=9 * unit, color=theme.key_label),
                    ft.Row([self._tile(tile) for tile in row], spacing=4 * unit, wrap=True),
                ],
                spacing=2 * unit,
            ),
            padding=ft.Padding.symmetric(horizontal=4 * unit),
        )

    def _tile(self, tile: Tile) -> ft.Control:
        unit, theme = self._sorter_unit(), self.theme
        return ft.Container(
            ft.Column(
                [
                    ft.Text(
                        f"{tile.problem + 1}.{tile.page + 1}", size=8 * unit, color=theme.key_label
                    ),
                    *(
                        ft.Text(line, size=7 * unit, color=theme.screen_text, no_wrap=True)
                        for line in tile.lines
                    ),
                ],
                spacing=0,
            ),
            width=72 * unit,
            height=50 * unit,
            padding=3 * unit,
            bgcolor=theme.selection if tile.current else theme.screen,
            border=ft.Border.all(
                2 * unit if tile.current else 1, theme.accent if tile.current else theme.title_bar
            ),
            border_radius=4 * unit,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            key=_scroll_key() if tile.current else None,
            on_click=lambda _, t=tile: self.on_action("sorter_go", f"{t.problem}.{t.page}"),
        )

    def show_pointer(self, pointer: Pointer) -> None:
        """Put the arrow's tip at the pointer's place, or hide it."""
        mark = self.pointer
        scale = self.state.px(1)
        shape = self.pointer_shape if pointer.visible else ""
        if pointer.visible and (scale, shape) != self._pointer_drawn:
            mark.content = pointer_mark(scale, self.theme, shape).content  # zoomed, or reshaped
            self._pointer_drawn = (scale, shape)
        mark.visible = pointer.visible
        hot_x, hot_y = POINTER_SHAPES[shape][1] if shape in POINTER_SHAPES else (0.0, 0.0)
        mark.left = pointer.x - hot_x * scale
        mark.top = pointer.y - hot_y * scale + self.state.px(TITLE_H)  # the body's frame

    def pointer_moved(self, x: float, y: float, *, moved: bool = True) -> None:
        """The keypad's pointer is at (`x`, `y`) in the body's frame, as `click_at`. A Graphs
        page takes it as a mouse moving there (`GraphsView.pointer_at`), and says what shape
        the arrow takes; anywhere else it is the plain arrow."""
        shape = ""
        if self.split.boxes:
            here = self.split.inside(x, y)
            if here is None:
                self.pointer_shape = shape
                return
            x, y = here
        if (
            self._menu_view is None
            and self.state.graphs is not None
            and self.body.controls == [self.graphs_view.control]
        ):
            shape = self.graphs_view.pointer_at(x, y, moved=moved)
        self.pointer_shape = shape

    def click_at(self, x: float, y: float, *, ctrl: bool = False) -> bool:
        """A click by the keypad's pointer at (`x`, `y`) in the body's frame. Returns whether the
        page took it; a page that cannot place a click yet leaves it to the key's `select`.
        An open menu lies over the page and takes every click, as a tap would. `ctrl`: a
        ctrl+click or a held centre key, which takes hold on a Graphs page (R9-G1)."""
        if self._menu_view is not None:
            hit = self.menu_click(x, y)
            if hit is not None:
                self.on_action(*hit)
            return True
        here = self.split.click(x, y) if self.split.boxes else (x, y)
        return here is None or self._page_click(*here, ctrl=ctrl)

    def _page_click(self, x: float, y: float, *, ctrl: bool) -> bool:
        """A click in the frame of the page, or of a split page's pane in use."""
        sheet = self.state.sheet
        if sheet is not None and self.body.controls == [self.sheet_panes]:
            return self._pane_click(x, y)
        if self.body.controls == [self.function_table_view.control]:
            return True  # its cells take their own clicks
        if self.state.statistics is not None and self.body.controls == [
            self.statistics_view.control
        ]:
            return self.statistics_view.click_at(x, y)
        if self.state.graphs is not None and self.body.controls == [self.graphs_view.control]:
            return self.graphs_view.click_at(x, y, ctrl=ctrl)
        if self.body.controls == [self.notes_view.control]:
            return self.notes_view.click_at(x, y)
        return self.history_click(x, y)

    def _pane_click(self, x: float, y: float) -> bool:
        """A pointer click on a sheet page: the sheet takes it, or a shaded pane, which does
        nothing with it."""
        boxes = self.pane_boxes_shown or [(0, 0, *self.page_size())]
        left, top, width, height = boxes[0]
        if left <= x <= left + width and top <= y <= top + height:
            return self.sheet_view.click_at(x - left, y - top)
        return True

    # ---- pointer clicks on the history: sizes reported by Flet while the pointer is in use --

    def _measure(self) -> None:
        """While the pointer is in use, ask Flet for the size of every history row and line, so
        a pointer click can find the row under it. Otherwise ask for nothing: each report is a
        message from the browser, too many to send on every key. The scroll offset is always
        followed (`_scrolled`): it is reported only while the history moves, and a redraw that
        scrolls to a picked line must not leave a stale offset behind."""
        here = {id(control) for control in self.history.controls}
        self._heights = {key: h for key, h in self._heights.items() if key in here}
        self._line_sizes.clear()
        on = self.measuring
        for control in self.history.controls:
            if isinstance(control, ft.LayoutControl):
                control.on_size_change = self._sized(control) if on else None

    def _sized(self, control: ft.Control) -> Callable[[ft.LayoutSizeChangeEvent], None]:
        key = id(control)

        def store(event: ft.LayoutSizeChangeEvent) -> None:
            ft.context.disable_auto_update()  # kept for later: nothing shown changes
            self._heights[key] = event.height

        return store

    def _line_sized(self, spec: str) -> Callable[[ft.LayoutSizeChangeEvent], None]:
        def store(event: ft.LayoutSizeChangeEvent) -> None:
            ft.context.disable_auto_update()  # kept for later: nothing shown changes
            self._line_sizes[spec] = (event.width, event.height)

        return store

    def _scrolled(self, event: ft.OnScrollEvent) -> None:
        ft.context.disable_auto_update()  # kept for later: nothing shown changes
        self._scroll = event.pixels

    def history_click(self, x: float, y: float) -> bool:
        """A pointer click on the Calculator's history, as a tap there: a history line is picked
        (and a second click recalls it), and the entry line takes the cursor at its end. False
        when the page is not the Calculator or the sizes have not arrived yet."""
        controls = self.history.controls
        known = [self._heights.get(id(control)) for control in controls]
        if not self._calculator_shown or None in known:
            return False
        heights = [height or 0.0 for height in known]
        spacing = float(self.history.spacing or 0)
        content = sum(heights) + spacing * (len(heights) - 1)
        offset = self._scroll  # none yet: the history sits at its end, as it scrolls itself
        if offset is None:
            offset = max(0.0, content - self.page_size()[1])
        self._keep = offset  # where the view must stay if the click picks a line
        y += offset
        top = 0.0
        for index, height in enumerate(heights):
            if top <= y < top + height:
                return self._history_hit(index, x, y - top)
            top += height + spacing
        return True

    def _click_line(self, spec: str) -> None:
        """A tap on a history line picks it where it is, without scrolling. It is the first
        click of a double click that the line, now drawn as an editor, goes on with."""
        if self._tapped == spec:  # the maths inside took this tap already (`_tap_line`)
            self._tapped = None
            return
        self._tap_time, self._tap_count, self._tap_target = time.monotonic(), 1, _ANY_PLACE
        self._clicked = True
        self._keep = self._scroll
        self.on_action("recall_at", spec)

    def _context_line(self, spec: str, *, picked: bool) -> None:
        """A right-click on a history line: pick it where it is, then its context menu."""
        if not picked:
            self._click_line(spec)
        self.on_action("context_menu", "")

    def _context_entry(self) -> None:
        """A right-click on the entry line: the entry line's context menu."""
        calculator = calculator_of(self.state.document.current)
        if calculator is not None and calculator.recall is not None:
            self.on_action("escape", "")  # back to the entry line
        self.on_action("context_menu", "")

    def _tap_line(self, spec: str, event: ft.TapEvent) -> None:
        """A tap on a history line's maths: picked as `_click_line` does, with the cursor near
        the tap (the distance from the maths' left edge, in ems)."""
        self._tap_time, self._tap_count, self._tap_target = time.monotonic(), 1, _ANY_PLACE
        position = event.local_position
        if position is None:
            self._click_line(spec)
            return
        self._tapped = spec
        self._clicked = True
        self._keep = self._scroll
        self.on_action("recall_at", f"{spec}@{position.x / self.state.math_size:.2f}")

    def _history_hit(self, index: int, x: float, y: float) -> bool:
        pairs = len(self._side_by_side)
        if 1 <= index <= pairs:
            row = index - 1
            entry = self._line_sizes.get(f"{row}:entry")
            if entry is None:
                return False
            width, height = entry
            in_entry = x < width if self._side_by_side[row] else y < height
            self._clicked = True
            self.on_action("recall_at", f"{row}:{'entry' if in_entry else 'result'}")
        elif index == pairs + 1:
            calculator = calculator_of(self.state.document.current)
            if calculator is not None:  # the end of the entry: the pointer cannot aim at a letter
                self.on_action("place", format_target([], len(calculator.editor.root)))
        return True

    def follow_selection(self) -> None:
        """Steer the history after the page update: to its end (the entry line) when that is
        due, to the picked line, or, for a line picked by a click, back where the view was. The
        same for the Calculators of a split page's other panes. Under a trace none of that is on
        the page, and what is due waits for it."""
        if self.trace_view.trace is not None:
            with contextlib.suppress(RuntimeError):  # not on a page yet
                self.trace_view.control.page.run_task(self.trace_view.follow)
            return
        for _, view in self.split.others.values():
            view.follow_selection()
        if isinstance(self.state.notes, Notes):
            self.notes_view.settle()
        to_end, self._to_end = self._to_end and self._calculator_shown, False
        keep = self._keep if self._held is not None and not self._follow else None
        due = [strip for strip in self._strips.values() if strip.due]
        if not (to_end or self._follow or keep is not None or due):
            return
        try:
            page = self.history.page
        except RuntimeError:  # not on a page yet (Flet raises rather than give None)
            return
        for strip in due:  # long lines: sideways, to where their cursors are
            strip.due = False
            page.run_task(_scroll_strip, strip)
        if not (to_end or self._follow or keep is not None):
            return
        if to_end:
            page.run_task(self._scroll_to_end)
        elif keep is not None:
            self._scroll = keep
            page.run_task(self.history.scroll_to, offset=keep, duration=0)
        else:
            page.run_task(self.history.scroll_to, scroll_key=_scroll_key())

    async def _scroll_to_end(self) -> None:
        """To the end, and again a moment later: the first can run before the new last line is
        laid out, and then stops short of it. By then a trace may have the history's place."""
        with contextlib.suppress(RuntimeError):  # the history is off the page
            await self.history.scroll_to(offset=-1, duration=0)
            await asyncio.sleep(_SETTLE)
            await self.history.scroll_to(offset=-1, duration=0)

    def _status_field(self, word: str, size: float, number: int) -> ft.Control:
        """One word of the status; angle, calculation mode and real/complex cycle when clicked."""
        text = ft.Text(word, size=size, color=self.theme.title_text, weight=ft.FontWeight.BOLD)
        if number >= len(STATUS_FIELDS):
            return text
        name = STATUS_FIELDS[number]
        return pressable(ft.Container(text, tooltip=name), lambda: self.on_setting(name))

    def _entry(self, screen: Screen) -> ft.Control:
        """The entry line, drawn on a canvas from our own layout (decision 0038); a page without
        a calculator shows its LaTeX."""
        calculator = calculator_of(self.state.document.current)
        if calculator is None:
            return math(screen.entry, self.theme, self.state.math_size)
        line = MathLine(
            self.theme,
            self.state.math_size,
            self._click,
            calculator.session.is_defined,
            self._hold,
        )
        line.drop = self._drop
        built = line.build(calculator.editor, active=not self.in_pane)
        # a long entry does not wrap: it scrolls sideways, ◂ and ▸ saying there is more
        # (run 5, H3 f), and follows the cursor as it nears either end
        built = self._follow_cursor("entry", built, calculator.editor, line)
        return ft.GestureDetector(
            built,
            on_secondary_tap_down=lambda _: self._context_entry(),
            mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
        )

    def _running(self) -> bool:
        calculator = calculator_of(self.state.document.current)
        return calculator is not None and calculator.live is not None

    def _live_program(self) -> list[ft.Control]:
        """Under the entry while its program runs: the lines shown so far, the last of them if
        there are many, and a Stop button (FR-PROG-004)."""
        calculator = calculator_of(self.state.document.current)
        live = None if calculator is None else calculator.live
        if live is None:
            return []
        said = "Press a key" if live.waits else "Running"
        note = ft.Text(said, size=self.state.px(12), color=self.theme.screen_text, italic=True)
        stop = ft.OutlinedButton("Stop", on_click=lambda _: self.on_stop(), tooltip="Ctrl+C")
        row = ft.Row([note, stop], spacing=self.state.px(8), alignment=ft.MainAxisAlignment.END)
        return [*(self._printed(text) for text in live.lines[-LIVE_LINES:]), row]

    def _taps(self, target: str) -> int:
        """How many clicks in a row this one is (1, 2, 3...): each at the same place and within
        `MULTI_CLICK` seconds of the one before."""
        now = time.monotonic()
        same = self._tap_target in {target, _ANY_PLACE}
        again = now - self._tap_time <= MULTI_CLICK and same
        self._tap_count = self._tap_count + 1 if again else 1
        self._tap_time, self._tap_target = now, target
        return self._tap_count

    def _click(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """A click in the entry: place the cursor, or extend the selection with shift held (the
        keyboard's Shift, or the keypad's shift key waiting for its next key). A double-click
        selects a token and a triple-click the whole line (run 5, H3 b)."""
        self._pointer_click(path, pos, ("place", "extend", "select_token", "select_all"))

    def _recall_click(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """The same clicks inside a picked history line."""
        self._clicked = True
        self._keep = self._scroll
        self._pointer_click(
            path, pos, ("recall_place", "recall_extend", "recall_token", "select_all")
        )

    def _pointer_click(
        self,
        path: Sequence[tuple[int, int]],
        pos: int,
        actions: tuple[Action, Action, Action, Action],
    ) -> None:
        place, extend_action, token, whole = actions
        extend = self.shift() or self.state.pending == "shift"
        if extend:
            self.state.clear_pending()
        target = format_target(path, pos)
        if extend:
            self._tap_target = ""  # a shift+click starts no double click
            self.on_action(extend_action, target)
            return
        taps = self._taps(target)
        action = (place, token, whole)[min(taps, 3) - 1]  # one, two, three clicks
        self.on_action(action, "" if action == whole else target)

    def _drop(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """Selected text dropped at a place in the entry line moves there (H3 k)."""
        self.on_action("drop", format_target(path, pos))

    def _graphs_view(self, theme: Theme, on_action: Callable[[Action, str], None]) -> GraphsView:
        self.function_table_view = GraphTableView(theme, on_action, lambda: self.state.scale)
        state = self.state
        view = GraphsView(
            theme, on_action, lambda: state.scale, lambda: state.math_size, self._graph_extend
        )
        view.text_scale, view.touch = self.plot_text_scale, self.touch
        view.drag_curves = lambda: state.system.drag_graphs
        return view

    def plot_text_scale(self) -> float:
        """How much larger than its scene's sizes a plot's text is drawn: with the screen in
        Handheld and Tablet view, and larger again on a touch screen, where 10 px tick labels
        and the fit's equation could not be read on a phone (Simon, Pixel 6, 2026-11-30)."""
        return max(1.0, self.state.scale) * (TOUCH_TEXT if self.touch_screen else 1.0)

    def touch(self) -> bool:
        return self.touch_screen

    def _graph_extend(self) -> bool:
        extend = self.shift() or self.state.pending == "shift"
        if extend:
            self.state.clear_pending()
        return extend

    def _hold(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """A long press: the touch screen's shift+click."""
        self.on_action("extend", format_target(path, pos))

    @property
    def _line_room(self) -> float:
        """The width a history row or the entry line has for its maths, in pixels: the screen
        as it is drawn now (the Handheld's, or the Computer view's pane), less the padding."""
        return self.page_size()[0] - LINE_PADDING

    def _drawn(self, ems: float) -> float:
        """About how wide maths of `ems` ems is drawn, in pixels, with a little to spare. The
        canvas gives no layout to measure, so the width comes from the maths itself."""
        return ems * self.state.math_size * WIDTH_SLACK

    def _line_width(self, line: Line) -> float:
        if line.row is not None and not line.error:  # drawn from our own layout: its real width
            return math_layout.width(list(line.row)) * self.state.math_size + 2 * PAD
        return self._drawn(line.width or text_ems(line.text))

    def _recall_hold(self, path: Sequence[tuple[int, int]], pos: int) -> None:
        """A long press in a picked row: the touch screen's shift+click."""
        self._clicked = True
        self._keep = self._scroll
        self.on_action("recall_extend", format_target(path, pos))

    def _fits(self, entry: Line, result: Line) -> bool:
        """Whether an entry and its result share a line, the entry at the left and the result
        at the right: their drawn widths and a gap against the screen's width (run 5, H9 b)."""
        gap = PAIR_GAP * self.state.math_size + LINE_PADDING
        if result.printed:
            return False
        return self._line_width(entry) + self._line_width(result) + gap <= self._line_room

    def _follow_cursor(
        self, name: str, built: ft.Control, editor: Editor, line: MathLine | None = None
    ) -> ft.Control:
        """`built` (the drawing of `editor`) as it is if it fits the screen's width; else cut at
        the edges and scrolled so the cursor stays in view. The offset is kept by `name` between
        redraws and applied after the page update (`follow_selection`). `line` is the drawing
        when it is our own, which knows its width and where its cursor is; LaTeX is estimated."""
        size = self.state.math_size
        room = self._line_room
        total = line.width if line is not None else self._drawn(estimated_width(editor.root))
        if total <= room:
            self._strips.pop(name, None)
            return built
        view = room - 2 * mark_width(size)
        strip = self._strips.setdefault(name, Strip())
        at_end = not editor.path and editor.pos == len(editor.root)
        at_start = not editor.path and editor.pos == 0
        cursor = line.cursor_x if line is not None else self._drawn(cursor_offset(editor))
        before = total - view if strip.offset == TO_END else strip.offset  # where it is now
        offset = scroll_offset(before, cursor, total, view, SCROLL_MARGIN * size)
        if at_end:
            offset = TO_END  # exactly the end, whatever the estimate says
        elif at_start:
            offset = 0.0
        strip.offset, strip.due = offset, True
        more_right = offset != TO_END and offset + view < total - 1
        return cut_strip(strip, built, self.theme, size, more=(offset != 0, more_right))

    def _pair(self, entry: Line, result: Line, number: int) -> ft.Control:
        """An entry and its result: one line if both are short, else the result on a line of its
        own from the left edge (run 5, H9 b, d). Pairs alternate a light band and the plain
        screen, with no rule between them (H9 e)."""
        fits = self._fits(entry, result)
        first = self._line(entry, number)
        shown = [self._printed(text) for text in result.printed]
        second = self._line(result, number + 1, own_line=not fits)
        self._side_by_side[number // 2] = fits
        if fits:
            second.expand = True  # takes the rest of the line, result at the right edge
            body: ft.Control = ft.Row([first, second], spacing=0)
        else:
            body = ft.Column([first, *shown, second], spacing=0)
        banded = number // 2 % 2 == 0  # the first pair is banded, as on the device
        return ft.Container(
            body,
            bgcolor=history_band(self.theme) if banded else None,
            padding=ft.Padding.only(bottom=self.state.px(2)),
        )

    def _printed(self, text: str) -> ft.Control:
        """A line a program showed with `Disp`, between its entry and `Done` (FR-PROG-001)."""
        return ft.Container(
            ft.Text(
                text, size=self.state.math_size, color=self.theme.screen_text, font_family="serif"
            ),
            padding=ft.Padding.only(left=6, right=6, top=self.state.px(3)),
        )

    def _history_pair(self, entry: Line, result: Line, number: int) -> ft.Control:
        if self.measuring:
            return self._pair(entry, result, number)
        key = (entry, result, self.state.scale, self.state.math_size, self.theme, self._line_room)
        old = self._history_rows.get(number)
        if old is not None and old[0] == key:
            self._side_by_side[number // 2] = old[2]
            return old[1]
        control = self._pair(entry, result, number)
        self._history_rows[number] = (key, control, self._side_by_side[number // 2])
        return control

    def _line(self, line: Line, number: int, *, own_line: bool = False) -> ft.GestureDetector:
        """One history row, drawn on a canvas from its maths tree (decision 0038), or as LaTeX
        when it has none (a message, a result SymPy draws). A picked row is highlighted as TI
        does: only the item, same size and place as before; once moved into, the same drawing
        gains a cursor and a selection on layers of their own, so nothing in it moves, and a
        click lands where it was made, at any depth. A row too long for the screen is not
        wrapped: it is cut at the right edge with ▸ (H9 b), and follows its cursor once it has
        one."""
        right = line.kind == "result" and not own_line
        spec = f"{number // 2}:{line.kind}"  # history rows come in entry, result pairs
        calculator = calculator_of(self.state.document.current)
        editor = calculator.recall_editor if calculator is not None and line.part else None
        drawing: MathLine | None = None
        if line.error:
            body: ft.Control = ft.Text(
                line.text,
                size=self.state.math_size,
                color=self.theme.screen_text,
                font_family="serif",
            )
        elif editor is not None:
            # no bold names: a history row is drawn without them (emulator check 4, A4)
            drawing = MathLine(
                self.theme, self.state.math_size, self._recall_click, hold=self._recall_hold
            )
            body = drawing.build(editor)
        elif line.row is not None:
            body = draw(list(line.row), self.theme, self.state.math_size)
        else:
            body = math(line.latex, self.theme, self.state.math_size)
        shown: ft.Control = ft.Container(
            body,
            bgcolor=self.theme.selection if line.selected and not line.part else None,
            # a tap on the maths itself says where: the cursor goes near it. A row that has a
            # cursor takes its own taps: one moves the cursor, two or three select (H3 a, b)
            on_tap_down=(lambda event: self._tap_line(spec, event)) if editor is None else None,
        )
        if line.warnings:  # the triangle sits at the left of the entry (FR-CALC-007)
            mark = warning_mark(line.warnings, self.state.px(14))
            shown = ft.Row(
                [mark, shown],
                spacing=4,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        if editor is not None:  # a long row follows its cursor, as the entry line does
            shown = self._follow_cursor("recall", shown, editor, drawing)
        elif self._line_width(line) > self._line_room:
            shown = cut_off(shown, self.theme, self.state.math_size, left=False, right=True)
        # A right-click picks the line (if it is not picked already) and opens its context menu;
        # the context-menu cursor tells the page to keep the browser's own menu away (H3 j)
        return ft.GestureDetector(
            ft.Container(
                shown,
                on_size_change=self._line_sized(spec) if self.measuring else None,
                alignment=ft.Alignment.CENTER_RIGHT if right else ft.Alignment.CENTER_LEFT,
                padding=ft.Padding.only(left=6, right=6, top=self.state.px(3)),  # air above
                key=_scroll_key() if line.selected else None,
            ),
            # a picked row with a cursor in it takes its own clicks: none brings it down (H3 a)
            on_tap=None if editor is not None else lambda _: self._click_line(spec),
            on_secondary_tap_down=lambda _: self._context_line(spec, picked=line.selected),
            mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
        )

    def _menu(self, view: MenuView | None) -> None:
        """The open menu (FR-DEV-001): each level is a panel, submenus cascading to the right as
        on the handheld. Every row is clickable; a tap outside the panels closes the menu. The
        highlighted row's syntax shows at the foot of the deepest panel (beside every row in
        Computer mode, where there is room)."""
        if self.in_pane:
            return
        self.menu.visible = view is not None
        self.menu_layer.allowed_devices = None if view is not None else NO_POINTER
        self._menu_view = view
        self._boxes = []
        if view is None:
            return
        wide = self.state.mode is Mode.COMPUTER
        px = self.state.px
        # Submenus overlap their parent by half (Computer) or nearly all of it (Handheld).
        step_x, step_y = (
            (px(MENU_W_WIDE) / 2, px(MENU_STEP_Y)) if wide else (px(22), px(MENU_STEP_Y))
        )
        # a list cascading right stays on a screen narrowed by a larger text size
        most = None if wide else max(px(4), px(self.screen_room()[0] - MENU_W - 4))
        places = [
            # a wide grid stays on screen
            (
                px(4) + (0 if panel.columns else depth * step_x)
                if most is None or panel.columns
                else min(px(4) + depth * step_x, most),
                px(4) + depth * step_y,
            )
            for depth, panel in enumerate(view.panels)
        ]
        panels = [
            ft.Container(
                self._panel(view, depth, panel, wide=wide, at=places[depth]),
                left=places[depth][0],
                top=places[depth][1],
            )
            for depth, panel in enumerate(view.panels)
        ]
        outside = ft.Container(
            left=0,
            top=0,
            right=0,
            bottom=0,
            bgcolor=ft.Colors.with_opacity(0.19, self.theme.shadow),
            on_click=lambda _: self.on_action("escape", ""),
        )
        self.menu.content = ft.Stack([outside, *panels])

    def menu_foot(self) -> float | None:
        """How far down the screen the open menu's panels reach, in the screen's own pixels
        from its top (the title bar's included), or None with no menu open."""
        if self._menu_view is None or not self._boxes:
            return None
        return self.state.px(TITLE_H) + max(box.top + box.height for box in self._boxes)

    def _drag_menu(self, event: ft.DragUpdateEvent) -> None:
        """Scroll the deepest panel a row (a grid line) for each row's height the finger
        travels, so the list moves with the finger."""
        view = self._menu_view
        if view is None or not view.panels or event.primary_delta is None:
            return
        panel = view.panels[-1]
        row = self.state.px(GRID_CELL - 3 if panel.columns else LIST_ROW_H)
        for step in self._drag.feed(event.primary_delta, row):
            self._scroll_menu(panel, step)

    def _scroll_menu(self, panel: Panel, step: int) -> None:
        """Move the window a line down (`step` 1) or up (-1), taking the highlight with it."""
        columns = panel.columns or 1
        lines = -(-len(panel.rows) // columns)
        line = selected_index(panel) // columns
        moved = scroll_line(line, lines, self._shown, step)
        if moved != line:
            self.on_action("menu_page", str((moved - line) * columns))

    def menu_click(self, x: float, y: float) -> tuple[Action, str] | None:
        """What a click at (`x`, `y`) in the body's frame does to the open menu, worked out from
        the panels as drawn: pick a row, page with ▲ or ▼, go back with a submenu's header, or
        close the menu from outside it. None when no menu is open, or the click lands on a part
        of a panel that does nothing (its padding, the hint)."""
        if self._menu_view is None:
            return None
        for box in reversed(self._boxes):  # the deepest panel is drawn on top
            if box.left <= x < box.left + box.width and box.top <= y < box.top + box.height:
                return box.hit(x, y)
        return ("escape", "")

    def _panel(
        self,
        view: MenuView,
        depth: int,
        panel: Panel,
        *,
        wide: bool,
        at: tuple[float, float] = (0.0, 0.0),
    ) -> ft.Control:
        theme, px = self.theme, self.state.px
        last = depth == len(view.panels) - 1
        columns = panel.columns or 1
        lines = -(-len(panel.rows) // columns)  # rows of the list or the grid
        foot = view.hint
        if view.extra and not wide:
            foot = f"{EXTRA}. {foot}" if foot else EXTRA
        hinted = last and foot and (not wide or panel.columns or not is_shortcut(foot))
        shown = self._rows_that_fit(depth, panel, lines, hint=bool(hinted), wide=wide)
        chosen = selected_index(panel) // columns
        start = window_start(chosen, lines, shown)
        if last:
            self._shown = shown
        window = range(start, min(lines, start + shown))
        items: list[ft.Control] = [self._header(view, depth, panel)]
        if start:
            items.append(self._more("▲", -shown * columns, active=last))
        if panel.columns:
            items.extend(self._grid_line(depth, panel, line, active=last) for line in window)
        else:
            items.extend(self._menu_row(depth, panel, n, wide=wide, active=last) for n in window)
        if window.stop < lines:
            items.append(self._more("▼", shown * columns, active=last))
        pad, gap = px(4), px(1)
        self._boxes.append(
            MenuBox(
                depth=depth,
                left=at[0],
                top=at[1],
                width=2 * pad
                + (
                    columns * px(GRID_CELL) + (columns - 1) * gap
                    if panel.columns
                    else px(MENU_W_WIDE if wide else MENU_W) - 2 * pad
                ),
                pad=pad,
                header=px(HEADER_H),
                arrow=px(ARROW_H),
                line=px(GRID_CELL - 4) if panel.columns else px(LIST_ROW_H),
                cell=px(GRID_CELL) + gap,
                columns=panel.columns,
                count=len(panel.rows),
                start=start,
                stop=window.stop,
                lines=lines,
                step=shown * columns,
                active=last,
                back=f"{depth - 1}:{selected_index(view.panels[depth - 1])}" if depth else "",
                hint=px(HINT_H) if hinted else 0.0,
            )
        )
        if hinted:
            items.append(
                ft.Container(
                    ft.Text(foot, size=px(10), color=theme.menu_hint, italic=True),
                    padding=ft.Padding.only(left=px(4), top=px(3), right=px(4)),
                    border=ft.Border.only(top=ft.BorderSide(1, theme.key_label)),
                )
            )
        box = ft.Container(
            ft.Column(items, spacing=0, tight=True),
            bgcolor=theme.title_bar,
            padding=px(4),
            border_radius=px(6),
            width=None if panel.columns else px(MENU_W_WIDE if wide else MENU_W),
            shadow=ft.BoxShadow(blur_radius=8, color=ft.Colors.with_opacity(0.5, theme.shadow)),
            on_click=lambda _: None,  # a click between rows is not a click outside the menu
        )
        if not last:
            return box

        def wheel(event: ft.ScrollEvent) -> None:  # the mouse wheel scrolls, as a drag does
            self._scroll_menu(panel, 1 if event.scroll_delta.y > 0 else -1)

        return ft.GestureDetector(box, on_scroll=wheel)

    def _rows_that_fit(
        self, depth: int, panel: Panel, lines: int, *, hint: bool, wide: bool
    ) -> int:
        """How many of a panel's `lines` fit on the screen under it, to its foot: all of them
        when they fit (no ▲ or ▼), else as many as leave room for the ▲ and ▼ rows. Room is
        kept for its header and (on the deepest panel) the syntax hint. The whole screen's
        height counts, in every view (Simon, 2026-12-18: a menu scrolled with room to spare)."""
        known = isinstance(self.control.height, int | float) and self.control.height
        if wide and not known:
            return MENU_ROWS_WIDE
        height = LIST_ROW_H if not panel.columns else GRID_CELL - 3
        taken = TITLE_H + 4 + depth * MENU_STEP_Y + 4 + PANEL_PAD + HEADER_H
        taken += HINT_H if hint else 0
        room = self.screen_room()[1] - taken
        if lines * height <= room:
            return max(1, lines)
        return max(3, int((room - 2 * ARROW_H) / height))

    def screen_room(self) -> tuple[float, float]:
        """The screen's size in the handheld's own pixels: 320 x 240, or less when the text size
        draws its contents larger in a screen of the same size (SDD-15 section 7.4)."""
        scale = self.state.scale or 1.0
        width, height = self.control.width, self.control.height
        return (
            width / scale if isinstance(width, int | float) and width else SCREEN_W,
            height / scale if isinstance(height, int | float) and height else SCREEN_H,
        )

    def _header(self, view: MenuView, depth: int, panel: Panel) -> ft.Control:
        """The panel's title; on a submenu it is a back button (it closes this level)."""
        back = f"{depth - 1}:{selected_index(view.panels[depth - 1])}" if depth else ""
        # a jump list's typed search shows after its title (decision 0034)
        deepest = depth == len(view.panels) - 1
        search = f"  {view.search}▏" if deepest and view.search else ""
        return ft.Container(
            label_text(
                ("◀ " if depth else "") + panel.title + search,
                size=self.state.px(12),
                weight=ft.FontWeight.BOLD,
                color=self.theme.key_label,
            ),
            padding=ft.Padding.symmetric(horizontal=self.state.px(4)),
            height=self.state.px(HEADER_H),  # fixed, so a pointer click can find the rows
            alignment=ft.Alignment.CENTER_LEFT,
            on_click=(lambda _: self.on_action("menu_pick", back)) if back else None,
        )

    def _more(self, text: str, step: int, *, active: bool) -> ft.Control:
        """The ▲ or ▼ that says there is more above or below; a click pages that way."""
        return ft.Container(
            label_text(text, size=self.state.px(11), color=self.theme.menu_accent),
            alignment=ft.Alignment.CENTER,
            height=self.state.px(ARROW_H),
            on_click=(lambda _: self.on_action("menu_page", str(step))) if active else None,
        )

    def _grid_line(self, depth: int, panel: Panel, line: int, *, active: bool) -> ft.Control:
        """One row of a grid menu (trig, templates, symbols): cells without keys."""
        first = line * panel.columns
        cells = [
            self._grid_cell(depth, n, panel.rows[n], active=active)
            for n in range(first, min(first + panel.columns, len(panel.rows)))
        ]
        return ft.Row(cells, spacing=self.state.px(1), tight=True)

    def _grid_cell(self, depth: int, index: int, row: Row, *, active: bool) -> ft.Control:
        theme, px = self.theme, self.state.px
        on = row.selected
        colour = (
            theme.menu_disabled if not row.enabled else theme.accent_text if on else theme.key_text
        )
        icon = ICONS.get(row.icon)
        cell = ft.Container(
            icon_canvas(icon, self.state.scale, colour)
            if icon
            else label_text(
                row.label, size=px(12 if len(row.label) <= SHORT_CELL else 10), color=colour
            ),
            width=px(GRID_CELL),
            height=px(GRID_CELL - 4),
            alignment=ft.Alignment.CENTER,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            bgcolor=(theme.accent if active and row.enabled else theme.key) if on else None,
            border_radius=px(3),
            tooltip=row.hint or None,
        )
        return pressable(cell, lambda: self.on_action("menu_pick", f"{depth}:{index}"))

    def _menu_row(
        self, depth: int, panel: Panel, index: int, *, wide: bool, active: bool
    ) -> ft.Control:
        theme, px = self.theme, self.state.px
        row, keys = panel.rows[index], not panel.keyless
        on = row.selected
        colour = theme.accent_text if on else theme.key_text
        if not row.enabled:  # a placeholder keeps the device's numbering, greyed out
            colour = theme.menu_disabled
        parts: list[ft.Control] = [
            ft.Text(
                row.key if keys else "",
                size=px(12),
                color=colour if on or not row.enabled else theme.key_label,
                width=px(14) if keys else 0,
            ),
            label_text(row.label, size=px(12), color=colour, expand=True, no_wrap=True),
        ]
        if any(other.mark for other in panel.rows) or any(
            other.label.startswith(("✓", "●")) for other in panel.rows
        ):
            mark = (
                mark_control(row.mark, px(10), colour)
                if row.mark in GLYPH_MARKS or row.mark in ("", LOCK_MARK)
                else label_text(row.mark, size=px(11), color=colour, width=px(10))
            )
            parts.insert(1, mark)
        hint_colour = colour if on else theme.menu_hint
        if row.extra:
            parts.append(tag(px(8), hint_colour))
        if wide and is_shortcut(row.hint):
            parts.append(ft.Text(row.hint, size=px(11), color=hint_colour, no_wrap=True))
        if row.submenu:
            parts.append(label_text("▶", size=px(10), color=colour))
        line = ft.Container(
            ft.Row(parts, spacing=px(4), vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=(theme.accent if active and row.enabled else theme.key) if on else None,
            padding=ft.Padding.symmetric(horizontal=px(4)),
            height=px(LIST_ROW_H),  # fixed, so a pointer click can find the row
            alignment=ft.Alignment.CENTER_LEFT,
            border_radius=px(3),
            border=ft.Border(top=ft.BorderSide(1, theme.menu_disabled)) if row.rule else None,
            tooltip=". ".join(filter(None, (EXTRA if row.extra else "", row.hint))) or None,
        )
        return pressable(line, lambda: self.on_action("menu_pick", f"{depth}:{index}"))

    def _error(self, screen: Screen) -> None:
        if self.in_pane:
            return
        self.error.visible = screen.error is not None
        if screen.error is None:
            return
        box = ft.Container(
            ft.Column(
                [
                    ft.Text(
                        screen.error_title,
                        size=self.state.px(14),
                        weight=ft.FontWeight.BOLD,
                        color=self.theme.on_error,
                    ),
                    ft.Text(screen.error, size=self.state.px(14), color=self.theme.on_error),
                    ft.Text(
                        "click or press any key",
                        size=self.state.px(11),
                        color=self.theme.on_error_muted,
                    ),
                ],
                spacing=4,
                tight=True,
            ),
            bgcolor=self.theme.error,
            padding=12,
            border_radius=6,
        )
        self.error.content = pressable(box, lambda: self.on_action("escape", ""))


_NO_LINE: tuple[int | None, float | None] = (None, None)


def press_menu(theme: Theme, px: Callable[[float], float]) -> ft.Control:
    """What an empty pane of a split page shows."""
    return ft.Container(
        label_text(page_layout.PRESS_MENU, size=px(12), color=theme.screen_text),
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.symmetric(vertical=px(28)),
    )


def stub_notice(name: str, theme: Theme, px: Callable[[float], float]) -> ft.Control:
    """What a page type without a model shows: its name and that it is still to be built."""
    return ft.Container(
        ft.Column(
            [
                label_text(name, size=px(18), color=theme.screen_text, weight=ft.FontWeight.BOLD),
                label_text(
                    STUB_NOTICE,
                    size=px(12),
                    color=theme.screen_text,
                    text_align=ft.TextAlign.CENTER,
                ),
                label_text(
                    STUB_HELP,
                    size=px(11),
                    color=theme.screen_text,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
            spacing=px(8),
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=px(16), vertical=px(28)),
        alignment=ft.Alignment.CENTER,
    )


def icon_chip_box(icon: ft.IconData, tip: str, theme: Theme, *, size: float = 16) -> ft.Container:
    """How an icon chip looks, with nothing to press: on the handheld's screen it goes in
    `pressable`, so Tab cannot land on it (cassim.app.press)."""
    return ft.Container(
        ft.Icon(icon, size=size, color=theme.key_text),
        bgcolor=theme.key,
        padding=ft.Padding.symmetric(horizontal=size / 2, vertical=size / 4),
        border_radius=6,
        tooltip=tip,
    )


def icon_chip(
    icon: ft.IconData, tip: str, on_click: Callable[[], None], theme: Theme, *, size: float = 16
) -> ft.Control:
    """A small button with a standard icon, the same shape as a `chip`."""
    box = icon_chip_box(icon, tip, theme, size=size)
    box.ink = True
    box.on_click = lambda _: on_click()
    return box


def chip(text: str, on_click: Callable[[], None], theme: Theme, *, on: bool = False) -> ft.Control:
    """A small text button for toolbars."""
    return ft.Container(
        label_text(text, color=theme.accent_text if on else theme.key_text, size=13),
        bgcolor=theme.accent if on else theme.key,
        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
        border_radius=6,
        ink=True,
        on_click=lambda _: on_click(),
    )


def settings_dialog(
    page: ft.Page, state: AppState, on_change: Callable[[], None], theme: Theme = DARK
) -> None:
    """Document Settings (FR-DOC-002): choices apply to every Problem when OK is pressed."""
    fields: dict[str, ft.Dropdown] = {}
    controls: list[ft.Control] = []
    for box in state.settings_form().fields:  # the boxes the on-screen dialog has too
        fields[box.name] = ft.Dropdown(
            label=box.label,
            value=box.default,
            options=[
                ft.DropdownOption(key=key, text=text, disabled=key in box.greyed)
                for key, text in box.choices
            ],
            width=240,
        )
        controls.append(fields[box.name])

    problems = ft.Text("", color=theme.problem_text, size=12)

    def apply() -> None:
        changes = {name: field.value for name, field in fields.items() if field.value}
        form = state.form
        if form is not None and form.title == "Document settings":
            # The boxes a lesson can name go through the open form, so its gate can judge them
            found = state.finish_form({f.name: changes.get(f.name, "") for f in form.fields})
            if found:
                problems.value = "\n".join(found)
                problems.update()
                return
        state.document.use(updated(state.document.settings, changes))
        page.pop_dialog()
        on_change()

    def show(name: str, value: str) -> None:
        fields[name].value = value
        page.update()

    def closed(_: object) -> None:
        state.close_form()

    form = state.form
    if form is not None and form.title == "Document settings":
        form.show, form.press = show, apply

    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text("Document settings"),
            scrollable=True,  # the boxes scroll on a short screen, above Cancel and OK
            content=ft.Column([*controls, problems], tight=True, spacing=12),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                ft.TextButton("OK", on_click=lambda _: apply()),
            ],
            on_dismiss=closed,
        )
    )


# A checkbox's words in Settings wrap at this width, so a long one stays in a phone's dialog
# (Simon's tester, 2026-12-16: "Column headers and buttons (Computer view only)" ran off the
# right edge at 412 px wide, where the dialog's content is about 284 px)
SETTINGS_LABEL = 220


def system_settings_dialog(
    page: ft.Page,
    state: AppState,
    on_change: Callable[[], None],
    on_appearance: Callable[[], None] | None = None,
    *,
    shared: Sequence[SettingField] = (),
) -> ft.AlertDialog:
    """System Settings: the view the app starts in and the size of the maths, and at the
    bottom CASSim's shared settings (`shared`): the Spare engine choice (decision 0053), then
    "Turn with the phone" (decision 0054). Titled "Settings"; the caller
    retitles it after the item that opened it (SDD-15 section 9.2)."""
    system = state.system
    start = ft.Dropdown(
        label="Start in",
        value=system.start_mode.value if system.start_mode else AUTO_VIEW,
        options=[
            ft.DropdownOption(key=AUTO_VIEW, text="By window size"),
            *(ft.DropdownOption(key=m.value, text=m.name.title()) for m in Mode),
        ],
        width=240,
    )
    size = ft.Dropdown(
        label="Maths size",
        value=next(name for name, px in MATH_SIZES.items() if px == system.math_size),
        options=[ft.DropdownOption(key=name, text=name) for name in MATH_SIZES],
        width=240,
    )

    layouts = list(state.profile.keypads)
    letters = ft.Dropdown(
        label="Keypad letters",
        value=system.letters if system.letters in layouts else (layouts or [""])[0],
        options=[ft.DropdownOption(key=name, text=name) for name in layouts],
        width=240,
        visible=bool(layouts),
    )
    steer = ft.Dropdown(
        label="Centre key pointer",
        value="touchpad" if system.touchpad_pointer else "joystick",
        options=[
            ft.DropdownOption(key="joystick", text="Joystick"),
            ft.DropdownOption(key="touchpad", text="Touchpad"),
        ],
        width=240,
    )
    # Simon, 2026-12-05: "Can we have a setting to disable dragging graphs!"
    drag_graphs = ft.Checkbox(
        label=ft.Text("Drag graphs to change their functions", width=SETTINGS_LABEL),
        value=system.drag_graphs,
        tooltip="Off: a drag on a curve moves the plane; labels and points still move",
    )
    # Simon, 2026-12-05: one setting for the column headers and the keyboard's column buttons,
    # and clear that it is for Computer view only
    column_headers = ft.Checkbox(
        label=ft.Text("Column headers and buttons (Computer view only)", width=SETTINGS_LABEL),
        value=system.computer_column_headers,
        tooltip=(
            "A header on each column to drag it by, and move and resize buttons that Tab reaches"
        ),
    )

    def apply() -> None:
        chosen = start.value or AUTO_VIEW
        system.start_mode = None if chosen == AUTO_VIEW else Mode(chosen)
        system.letters = letters.value or system.letters
        system.touchpad_pointer = steer.value == "touchpad"
        system.drag_graphs = bool(drag_graphs.value)
        system.math_size = MATH_SIZES.get(size.value or "", system.math_size)
        system.computer_column_headers = bool(column_headers.value)
        page.pop_dialog()
        on_change()
        for field in shared:
            field.apply()

    dialog = ft.AlertDialog(
        title=ft.Text("Settings"),
        scrollable=True,  # a phone's short screen: the settings scroll, Cancel and OK stay below
        content=ft.Column(
            [
                start,
                size,
                letters,
                steer,
                column_headers,
                drag_graphs,
                ft.TextButton("Appearance…", on_click=lambda _: on_appearance())
                if on_appearance is not None
                else ft.Container(),
                *(field.control for field in shared),
            ],
            tight=True,
            spacing=12,
        ),
        actions=[
            ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
            ft.TextButton("OK", on_click=apply),
        ],
    )
    page.show_dialog(dialog)
    return dialog


def selected_index(panel: Panel) -> int:
    return next((n for n, row in enumerate(panel.rows) if row.selected), 0)


type TextHandler = Callable[[ft.Event[ft.TextField]], None]
type WizardFieldControl = ft.TextField | ft.Dropdown | ft.Checkbox


def _wizard_value(box: WizardFieldControl) -> str:
    if isinstance(box, ft.Checkbox):
        return "1" if box.value else "0"
    return str(box.value or "")


def _set_wizard_value(box: WizardFieldControl, value: str, *, update: bool = False) -> None:
    if isinstance(box, ft.Checkbox):
        return
    box.value = value
    if update:
        box.update()


def field_box(
    field: Field, on_focus: TextHandler, on_submit: TextHandler, on_change: TextHandler | None
) -> WizardFieldControl:
    """One box of a command dialog: a drop-down for a choice, else a text box."""
    if field.toggle:
        return ft.Checkbox(label=field.label, value=field.default == "1")
    if field.choices:
        return ft.Dropdown(
            label=field.label,
            value=field.default,
            options=[
                ft.DropdownOption(
                    key=value,
                    text=text,
                    disabled=value in field.greyed,
                    style=ft.ButtonStyle(text_style=choice_style(text)),
                )
                for value, text in field.choices
            ],
            text_style=choice_style(*(text for _, text in field.choices)),
            width=280,
        )
    return ft.TextField(
        label=field.label,
        value=field.default,
        width=280,
        dense=True,
        on_focus=on_focus,
        on_submit=on_submit,
        on_change=on_change,
        on_selection_change=keep_cursor,
    )


class _WizardClosing:
    """Tells OK and Cancel from Esc (or a click outside): Esc goes back to the dialog before
    this one where there is one, as a test's fields go back to its Data Input Method box
    (emulator run 6, R6-C3)."""

    def __init__(
        self, page: ft.Page, state: AppState, wizard: Wizard, on_change: Callable[[], None]
    ) -> None:
        self.page, self.state, self.wizard, self.on_change = page, state, wizard, on_change
        self.closed = False

    def close(self) -> None:
        self.closed = True
        self.page.pop_dialog()

    def cancel(self) -> None:
        self.close()
        self.state.close_form()
        self.on_change()  # a program that asked goes on, and that is only started by a redraw

    def dismissed(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.state.close_form()
        if self.wizard.back:
            self.state.escape_wizard(self.wizard)
        self.on_change()


def _lesson_hooks(
    page: ft.Page,
    state: AppState,
    wizard: Wizard,
    boxes: dict[str, WizardFieldControl],
    ok: Callable[[], None],
) -> None:
    """Let a lesson's Show me put values in the boxes and press OK (SDD-17 section 6.4)."""

    def show(name: str, value: str) -> None:
        _set_wizard_value(boxes[name], value)
        page.update()

    form = state.form
    if form is not None and form.title == wizard.title:
        form.show, form.press = show, ok


def _start_in(page: ft.Page, box: ft.TextField, cursor: int | None) -> None:
    """The dialog opens with the keyboard in `box`, its cursor at `cursor` if there is one."""
    box.autofocus = True
    if cursor is not None:
        given = box.value  # once something is typed, the cursor is the person's
        page.run_task(caret_after_text, box, cursor, lambda: box.value == given)


def _wizard_hint(wizard: Wizard) -> list[ft.Control]:
    """The line above a dialog's boxes: a live dialog's hint, or the wizard's message."""
    if wizard.calculate is not None:
        return [ft.Text("Press ENTER in a box to calculate it.", size=12, italic=True)]
    return [ft.Text(wizard.message)] if wizard.message else []


def _wizard_actions(
    wizard: Wizard,
    ok: Callable[[], None],
    cancel: Callable[[], None],
    calculate: Callable[[], None],
) -> list[ft.Control]:
    """A dialog's buttons: Calculate for a live one, OK, and Cancel unless it only tells
    (`notice`: the Graphs slider's Warning, emulator run 12, AE2)."""
    actions: list[ft.Control] = [ft.TextButton("OK", on_click=lambda _: ok())]
    if not wizard.notice:
        actions.append(ft.TextButton("Cancel", on_click=lambda _: cancel()))
    if wizard.calculate is not None:
        actions.insert(0, ft.TextButton("Calculate", on_click=lambda _: calculate()))
    return actions


def wizard_dialog(
    page: ft.Page,
    state: AppState,
    wizard: Wizard,
    on_change: Callable[[], None],
    *,
    problem_colour: str = DARK.problem_text,
) -> ft.AlertDialog:
    """A command's dialog (FR-CALC-005): a box per field, OK pastes the command. A field that
    will not do is reported in the dialog, which stays open.

    A live dialog (`wizard.calculate`, the Finance Solver) works out the box the cursor is in when
    Enter is pressed there or Calculate is clicked, and keeps the other values."""
    live = wizard.calculate
    boxes: dict[str, WizardFieldControl] = {}
    extra: dict[str, str] = {}  # values the dialog keeps that have no box (the field solved last)
    focused = [""]  # the text box the cursor is in, or was in last

    def on_focus(name: str) -> Callable[[ft.Event[ft.TextField]], None]:
        def focus(_: ft.Event[ft.TextField]) -> None:
            focused[0] = name

        return focus

    copies = dict(wizard.copies)  # PpY sets CpY in the Finance Solver

    def copier(name: str) -> Callable[[ft.Event[ft.TextField]], None] | None:
        target = copies.get(name)
        if target is None:
            return None

        def copy(event: ft.Event[ft.TextField]) -> None:
            _set_wizard_value(boxes[target], event.control.value or "", update=True)

        return copy

    def on_submit(name: str) -> Callable[[ft.Event[ft.TextField]], None]:
        return lambda _: calculate(name) if live is not None else ok()

    for field in wizard.fields:
        boxes[field.name] = field_box(
            field, on_focus(field.name), on_submit(field.name), copier(field.name)
        )
    problems = ft.Text("", color=problem_colour, size=12)

    def values() -> dict[str, str]:
        return {**extra, **{name: _wizard_value(box) for name, box in boxes.items()}}

    def report(message: str) -> None:
        problems.value = message
        problems.update()

    def calculate(name: str) -> None:
        assert live is not None
        try:
            found = live(values(), name)
        except ValueError as error:
            report(str(error))
            return
        extra.update({key: value for key, value in found.items() if key not in boxes})
        for key in boxes.keys() & found.keys():
            _set_wizard_value(boxes[key], found[key])
        report("")
        state.store_wizard(wizard, values())
        page.update()

    closing = _WizardClosing(page, state, wizard, on_change)

    def ok() -> None:
        found = state.wizard_problems(wizard, values())
        if found:
            report("\n".join(found))
            return
        closing.close()
        state.finish_wizard(wizard, values())
        on_change()

    _lesson_hooks(page, state, wizard, boxes, ok)

    first = next((box for box in boxes.values() if isinstance(box, ft.TextField)), None)
    if first is not None:
        cursor = next((f.cursor for f in wizard.fields if boxes[f.name] is first), None)
        _start_in(page, first, cursor)
    actions = _wizard_actions(wizard, ok, closing.cancel, lambda: calculate(focused[0]))
    dialog = ft.AlertDialog(
        title=ft.Text(wizard.title),
        content=ft.Column(
            [*_wizard_hint(wizard), *boxes.values(), problems], tight=True, spacing=10
        ),
        actions=actions,
        on_dismiss=closing.dismissed,
    )
    page.show_dialog(dialog)
    return dialog
