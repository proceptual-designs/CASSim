"""The Notes page drawn: words and 2D maths in the same lines (`pages/notes`, FR-NOTE-001).

`device/text_flow.py` says where everything goes. Each line is a canvas, kept while the line does
not change, with the selection and a Math Box's dotted frame on a canvas under them and the cursor
on one over them. A click is told to the page as a place on it, and the page says what it means.

A hidden text box takes the typing (`device/typing_box.py`), so that accents and a phone's keyboard
work; other keys come as they do on every page. In Handheld and Tablet view on a touch screen it is
not used: the device's keys type, and the phone's keyboard stays down.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from dataclasses import replace

import flet as ft
import flet.canvas as cv

from cassim.app.math_canvas import CURSOR_WIDTH, DEFAULT_STYLE, HIT, content_shapes
from cassim.app.theme import Theme
from cassim.device import math_layout as ml
from cassim.device import text_flow as tf
from cassim.device.keys import Action, Binding
from cassim.device.typing_box import Reset, TypingBox
from cassim.devices.nspire.pages.notes import Notes, Words

TEXT = 14.0  # the size of the text, before the page's scale
CLICKS = 0.4  # seconds within which a second click at the same place is a double click
_TYPED = frozenset({"insert", "backspace", "enter"})  # keys the hidden box reports
# The page does these, and the hidden box does something else with the same key
_DONE = frozenset({"paste", "cut", "undo", "redo", "delete_word_left", "delete_word_right"})


@ft.control(isolated=True)
class _Line(cv.Canvas):
    """A line as drawn. It never changes (a line that does is drawn anew), so Flet need not compare
    its shapes with what they were, which took most of a key's time on a long page."""


class NotesView:
    def __init__(
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        device_keys: Callable[[], bool] = lambda: False,
        shift: Callable[[], bool] = lambda: False,
    ) -> None:
        self.on_action = on_action
        self.scale = scale
        self.device_keys = device_keys
        # What the hidden box was typed in; the App keeps these while the engine works
        self.on_keys: Callable[[list[Binding]], None] = self._each
        self.touch = False  # a phone's keyboard opens only when the page is tapped
        self.shift = shift  # the computer's own Shift is held
        self.types = True  # false for a pane that is not the one in use
        self.flow = tf.flow([tf.Piece(0)], 60)
        self.lines = ft.Column(spacing=0)
        self.under, self.over = cv.Canvas(), cv.Canvas()
        self.typing = TypingBox()
        self.sink = ft.TextField(
            value=self.typing.value,
            multiline=True,  # so that Enter does not put a phone's keyboard down
            max_lines=2,
            autocorrect=False,
            enable_suggestions=False,
            on_change=self._reported,
            on_focus=lambda _: self.on_action("box_focus", "1"),
            on_blur=lambda _: self.on_action("box_focus", "0"),
        )
        # Not quite invisible, or a screen reader's keyboard could not type in it
        self.sink_box = ft.Container(self.sink, width=1, height=1, opacity=0.01, left=0, top=0)
        self.stack = ft.Stack([self.under, self.lines, self.over])
        self.taps = ft.GestureDetector(
            ft.Container(self.stack, bgcolor=HIT),
            on_tap_up=self._tapped,
            on_long_press_start=lambda event: self._say("notes_extend", event.local_position),
            on_secondary_tap_down=lambda event: self._say("context_menu", event.local_position),
            mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
        )
        # A mouse dragged over text selects it; a finger scrolls the page
        self.drags = ft.GestureDetector(
            self.taps,
            allowed_devices=[ft.PointerDeviceType.MOUSE],
            on_pan_start=lambda event: self._place(event.local_position),
            on_pan_update=lambda event: self._say("notes_extend", event.local_position),
            drag_interval=30,
        )
        self.read = ft.Semantics(content=self.drags, label="", textfield=True, multiline=True)
        self.column = ft.Column(
            [self.read], spacing=0, scroll=ft.ScrollMode.AUTO, on_scroll=self._scrolled, expand=True
        )
        self.control = ft.Container(ft.Stack([self.sink_box, self.column]), expand=True)
        self.set_theme(theme)
        self._kept: dict[object, cv.Canvas] = {}  # the lines drawn, by what is on them
        self._scroll = self._room = 0.0
        self._scroll_due: float | None = None
        self._followed: object = None  # where the cursor was when the page last followed it
        self._wants_keyboard = False
        self._last: tuple[float, float, float] = (0.0, 0.0, 0.0)  # the last click: when and where

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        # maths in the colours of a box's input and its answer
        self._inks = {
            "text": theme,
            "input": replace(theme, screen_text=theme.graph_blue),
            "answer": replace(theme, screen_text=theme.graph_green),
        }
        self._kept = {}

    # ---- typing -----------------------------------------------------------------------------

    def _each(self, keys: list[Binding]) -> None:
        for key in keys:
            self.on_action(key.action, key.arg)

    def _reported(self, event: ft.Event[ft.TextField]) -> None:
        # The event's own text: the control's may be a later one already, or a reset's
        self._changed(event.data if isinstance(event.data, str) else event.control.value or "")

    def _changed(self, value: str) -> None:
        keys = self.typing.changed(value)
        # A report from before a reset may have taken the reset's place before it was sent
        if self.typing.full or (self.typing.behind and self.sink.value != self.typing.value):
            self._reset()
        if keys and self.types:
            self.on_keys(keys)

    def takes(self, action: str) -> bool:
        """A key the hidden box has: it is not to be typed twice. After any other the box's own
        cursor may have moved, so it starts again."""
        if action in _TYPED:
            return True
        self._reset("done" if action in _DONE else "moved")
        return False

    def _reset(self, why: Reset = "room") -> None:
        self.sink.value = value = self.typing.reset(why)
        self.sink.selection = ft.TextSelection(base_offset=len(value), extent_offset=len(value))

    def take_keyboard(self) -> None:
        """Give the hidden box the focus, once it is on the page."""
        with contextlib.suppress(RuntimeError):  # not on a page, as in the tests
            page = self.control.page
            if isinstance(page, ft.Page):
                page.run_task(self._focus)

    async def _focus(self) -> None:
        with contextlib.suppress(RuntimeError, TimeoutError):
            await self.sink.focus()

    # ---- the pointer ------------------------------------------------------------------------

    @property
    def size(self) -> float:
        return TEXT * self.scale()

    def _say(self, action: Action, position: ft.Offset | None) -> None:
        if position is not None:
            size = self.size
            self.on_action(action, f"{position.x / size:.3f},{position.y / size:.3f}")

    def _place(self, position: ft.Offset | None) -> None:
        self._say("notes_extend" if self.shift() else "notes_place", position)

    def _tapped(self, event: ft.TapEvent) -> None:
        position = event.local_position
        if position is None:
            return
        now, (then, x, y) = time.monotonic(), self._last
        near = abs(position.x - x) + abs(position.y - y) < self.size / 2
        double = now - then < CLICKS and near and not self.shift()
        self._last = (0.0 if double else now, position.x, position.y)
        if double:
            self._say("notes_word", position)
        else:
            self._place(position)
        if self.touch and not self.device_keys():
            self.take_keyboard()

    def click_at(self, x: float, y: float) -> bool:
        """The keypad's pointer, at (x, y) pixels in the page."""
        pad = 8 * self.scale()
        size = self.size
        across, down = (x - pad) / size, (y - pad / 2 + self._scroll) / size
        self.on_action("notes_place", f"{across:.3f},{down:.3f}")
        return True

    # ---- drawing ----------------------------------------------------------------------------

    def refresh(self, notes: Notes, width: float, height: float, *, covered: bool = False) -> None:
        """Show the page in `width` by `height` pixels. While a dialog or a menu is over it
        (`covered`) what is typed is not for it."""
        size, scale = self.size, self.scale()
        across, down = 8 * scale, 4 * scale
        self.control.padding = ft.Padding.symmetric(horizontal=across, vertical=down)
        # at the right, room for the cursor at the end of a line and the scroll bar
        notes.width = max(width - 2 * across - 8 * scale, 40.0) / size
        self.flow = flow = notes.flow()
        tall = max(flow.height * size, height - 2 * down)
        wide = max(width - 2 * across, flow.width * size + CURSOR_WIDTH)
        self.stack.width, self.stack.height = wide, tall
        kept: dict[object, cv.Canvas] = {}
        drawn: list[ft.Control] = []
        for line in flow.lines:
            key: object = (size, wide, line.bottom - line.top, *(_seen(run) for run in line.runs))
            while key in kept:  # two lines alike: a control is on the page once
                key = (key, "again")
            canvas = self._kept.get(key) or _Line(
                self._shapes(line), width=wide, height=(line.bottom - line.top) * size
            )
            kept[key] = canvas
            drawn.append(canvas)
        self._kept, self.lines.controls = kept, drawn
        self.under.shapes, self.over.shapes = self._marks(notes), [self._cursor(notes)]
        for canvas in (self.under, self.over):
            canvas.width, canvas.height = wide, tall
        self.read.label = notes.text or "Notes page, empty"
        self.sink.read_only = covered or self.device_keys()
        self.types = not covered
        self._room = height - 2 * down
        self._follow(notes)
        free = not covered and not self.device_keys() and not self.touch
        self._wants_keyboard = free and not notes.focused

    def _shapes(self, line: tf.LineBox) -> list[cv.Shape]:
        size = self.size
        baseline = line.baseline - line.top
        shapes: list[cv.Shape] = []
        for run in line.runs:
            ink = self._inks[run.part]
            if run.mark == tf.ARROW:
                shapes.append(self._arrow(run.x * size, baseline * size, ink.screen_text))
            elif run.mark:
                sign = ml.layout([run.mark])
                x = run.x + (run.inset - sign.width * tf.MATHS) / 2
                shapes += content_shapes(sign, size * tf.MATHS, (x * size, baseline * size), ink)
            left = (run.x + run.inset) * size
            if run.layout is not None:
                shapes += content_shapes(run.layout, size * tf.MATHS, (left, baseline * size), ink)
            elif run.text.strip():
                style = ft.TextStyle(size=size, color=ink.screen_text, letter_spacing=0)
                top = (baseline - tf.ascent()) * size
                shapes.append(cv.Text(left, top, run.text, style))
        if not line.runs[0].text and len(line.runs) == 1 and not line.top and self._empty:
            style = ft.TextStyle(size=size, color=self.theme.menu_disabled)
            shapes.append(cv.Text(0, (baseline - tf.ascent()) * size, "Type a note", style))
        return shapes

    @property
    def _empty(self) -> bool:
        return len(self.flow.runs) == 1 and not self.flow.runs[0].text

    def _arrow(self, x: float, baseline: float, colour: str) -> cv.Shape:
        size = self.size
        left, middle, half = x + 0.25 * size, baseline - 0.36 * size, 0.3 * size
        return cv.Path(
            [
                cv.Path.MoveTo(left, middle - half),
                cv.Path.LineTo(left + 0.62 * size, middle),
                cv.Path.LineTo(left, middle + half),
                cv.Path.Close(),
            ],
            paint=ft.Paint(color=colour, style=ft.PaintingStyle.FILL),
        )

    def _marks(self, notes: Notes) -> list[cv.Shape]:
        """What is selected, and the dotted frame of the box with the cursor and of any that is
        empty (CD9)."""
        size = self.size
        shade = ft.Paint(color=DEFAULT_STYLE.selection, style=ft.PaintingStyle.FILL)
        low, high = notes.span
        boxes = self.flow.selection(notes.place, low, high) if low < high else []
        shapes: list[cv.Shape] = [
            cv.Rect(x * size, y * size, w * size, h * size, paint=shade) for x, y, w, h in boxes
        ]
        line = ft.Paint(
            color=self.theme.graph_red,
            style=ft.PaintingStyle.STROKE,
            stroke_width=1,
            stroke_dash_pattern=[2, 2],
        )
        for index, block in enumerate(notes.blocks):
            if isinstance(block, Words) or (block.text and index != notes.current):
                continue
            for x, y, w, h in self.flow.frames(index):
                shapes.append(cv.Rect(x * size - 1, y * size, w * size + 3, h * size, paint=line))
        return shapes

    def _cursor(self, notes: Notes) -> cv.Shape:
        size = self.size
        x, top, bottom = self.flow.caret(notes.place)
        return cv.Rect(
            x * size - CURSOR_WIDTH / 2,
            top * size,
            CURSOR_WIDTH,
            (bottom - top) * size,
            paint=ft.Paint(color=self.theme.screen_accent, style=ft.PaintingStyle.FILL),
        )

    # ---- scrolling --------------------------------------------------------------------------

    def _scrolled(self, event: ft.OnScrollEvent) -> None:
        self._scroll = event.pixels

    def _follow(self, notes: Notes) -> None:
        """Scroll to keep the cursor's line in view, when the cursor has moved."""
        line = self.flow.lines[self.flow.line_of(notes.place)]
        top, bottom = line.top * self.size, line.bottom * self.size
        place = (id(notes), notes.place, top)
        if place == self._followed:
            return  # the user may have scrolled away to read
        self._followed = place
        if top < self._scroll:
            target = top
        elif bottom > self._scroll + self._room:
            target = bottom - self._room
        else:
            return
        self._scroll = self._scroll_due = target

    def settle(self) -> None:
        """What can only be asked for once the page has been sent: the keyboard for the hidden
        box, and the cursor's line in view."""
        if self._wants_keyboard:
            self._wants_keyboard = False
            self.take_keyboard()
        target, self._scroll_due = self._scroll_due, None
        if target is None:
            return
        with contextlib.suppress(RuntimeError):  # not on a page, as in the tests
            page = self.control.page
            if isinstance(page, ft.Page):
                page.run_task(self._scroll_to, target)

    async def _scroll_to(self, offset: float) -> None:
        with contextlib.suppress(RuntimeError, TimeoutError):
            await self.column.scroll_to(offset=offset, duration=0)


def _seen(run: tf.Run) -> object:
    """What a run looks like, to tell whether its line must be drawn again."""
    if run.layout is None:
        return run.part, run.x, run.mark, run.text
    glyphs = [
        (item.font, item.text, item.x, item.y, item.faint, item.kind)
        for item in run.layout.items
        if isinstance(item, ml.Glyphs)
    ]
    return run.part, run.x, run.mark, len(run.layout.items), run.width, tuple(glyphs)
