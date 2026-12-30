"""A program's trace (FR-PROG-003): the whole listing with the line reached lit, and the Code view's
trace controls and table beside it, or under it where the room is narrow, as in that view's window
for a call. It has the app's window to itself, with no calculator screen or keypad. What it shows
is `device.program_trace`; its buttons are actions (`trace`), as keys are."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import replace
from typing import Any, cast

import flet as ft

from cassim.app.code_text import ProgramLines, code_style
from cassim.app.theme import Theme
from cassim.app.trace_grid import Column, TraceGrid, fit_width
from cassim.app.trace_view import Drawn, TraceView, control_style
from cassim.app.two_parts import SHARE, TwoParts
from cassim.device.keys import Action
from cassim.device.program_text import Words
from cassim.device.program_trace import ProgramTrace

NO_VALUE = "The code used these names, which had no value, so they stayed as letters"
SHORT = 330.0  # room lower than this (a phone on its side) leaves the slider out, for more rows
EDGE = 8  # the room kept clear at each side
TEXT = 14.0  # as the Code view's editor


def _line_key(number: int) -> ft.ScrollKey:
    """A listing line's name for scrolling to (the type checker misses ScrollKey's argument)."""
    return cast("Any", ft.ScrollKey)(value=f"line{number}")


class ProgramTraceView:
    """`control` fills the room it is given, whose size `room` is set to (the App does both).
    `refresh` is called at every redraw."""

    def __init__(
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        words: Words | None = None,
    ) -> None:
        self.words = words  # the calculator's own language, for colour; TI-Basic if not given
        self.theme, self.on_action, self.scale = theme, on_action, scale
        self.room = (1000.0, 700.0)
        self.control = ft.Container(visible=False, expand=True, bgcolor=theme.screen)
        self.trace: ProgramTrace | None = None
        self.view: TraceView | None = None
        self.lines: list[ft.Container] = []
        self.listing = ft.Column([], spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
        self.parts: TwoParts | None = None  # the listing and the table; None with no listing
        self._share = SHARE  # the listing's share of the width, kept for the next trace
        self.title = ft.Text(weight=ft.FontWeight.BOLD, expand=True, no_wrap=True)
        self._built: tuple[object, ...] = ()

    # ---- what the table shows (`TraceSource`) ------------------------------------------------

    unavailable = ""

    def stops(self) -> list[int]:
        return [] if self.trace is None else list(range(1, len(self.trace.rows) + 1))

    def table(self, cursor: int, layout: str) -> Drawn | None:
        """A column for each variable, filled where it changes, and one for tests and output."""
        trace = self.trace
        if trace is None or layout != "vertical":
            return None
        rows, names = trace.rows, trace.variables
        given = trace.given
        columns: list[Column] = [("__line__", "Line", 40.0)]
        for name in names:
            values = [given.get(name, ""), *(row.values.get(name, "") for row in rows)]
            columns.append((name, name, fit_width(name, values)))
        notes = [row.note for row in rows]
        columns.append(("__output__", "Result", fit_width("Result", notes)))
        cells = [
            [str(row.line or ""), *(row.values.get(name, "") for name in names), row.note]
            for row in rows[:cursor]
        ]
        first = 0
        if given:  # what the call began with, above its first line
            cells.insert(0, ["", *(given.get(name, "") for name in names), "Values given"])
            first = 1
        calls = {n + first: row.step for n, row in enumerate(rows[:cursor]) if row.is_call}
        return Drawn(columns, cells, calls)

    def moved(self, cursor: int) -> None:
        """The line reached is lit, and in view."""
        trace = self.trace
        if trace is None:
            return
        for number, line in enumerate(self.lines, 1):
            lit = number == trace.line
            line.bgcolor = self.theme.line_highlight if lit else None

    # ---- drawing -----------------------------------------------------------------------------

    async def follow(self) -> None:
        """Bring the line reached into view in a long listing, after the page is updated."""
        if self.trace is not None and self.trace.line and self.lines:
            with contextlib.suppress(RuntimeError, TimeoutError):  # the view has gone
                await self.listing.scroll_to(scroll_key=_line_key(self.trace.line), duration=0)

    def refresh(self, trace: ProgramTrace | None) -> None:
        self.control.visible = trace is not None
        self.trace = trace
        if trace is None:
            self._keep_share()
            self.view, self.parts, self._built, self.control.content = None, None, (), None
            return
        width, height = self.room
        self.control.width, self.control.height = width, height
        look = (id(trace), trace.call, self.scale(), height < SHORT, self.theme)
        if look != self._built or self.view is None:
            self._build(trace)
            self._built = look
        assert self.view is not None
        count = f"  ({trace.cursor}/{len(trace.rows)})" if height < SHORT else ""
        self.title.value = trace.title + count
        self.view.cursor = trace.cursor
        if self.parts is not None:
            self.parts.fit(width - 2 * EDGE)
        self.view.draw()

    def _keep_share(self) -> None:
        if self.parts is not None:
            self._share = self.parts.share

    def _build(self, trace: ProgramTrace) -> None:
        """The controls for the call on show; stepping through it only redraws them."""
        scale, theme = self.scale(), self.theme
        grid = TraceGrid(lambda step: self.on_action("trace", f"open:{step}"))
        grid.scale, grid.edge = scale, theme.chip_edge
        grid.widths["__output__"] = fit_width("Result", [row.note for row in trace.rows])
        self.view = TraceView(
            self,
            grid,
            theme,
            notice=lambda _title, _text: None,
            layouts=False,
            go_to=lambda cursor: self.on_action("trace", f"go:{cursor}"),
        )
        self.view.status.color = theme.screen_text
        if self.room[1] < SHORT:
            self.view.content.controls.remove(self.view.slider_row)
        self.title.size, self.title.color = 13 * scale, theme.screen_text
        style = control_style(theme)
        heading: list[ft.Control] = [self.title]
        if trace.trace.cut:
            heading.append(ft.Text("Only the first 5,000 steps are kept", size=11 * scale))
        if trace.trace.unknown:
            names = ", ".join(trace.trace.unknown)
            heading.append(ft.Text(f"No value: {names}", size=11 * scale, tooltip=NO_VALUE))
        if trace.can_go_out:
            out = ft.Button("Out", on_click=lambda _: self.on_action("trace", "out"), style=style)
            out.tooltip = "Back to the call that made this one (Esc)"
            heading.append(out)
        close = ft.Button("Close", on_click=lambda _: self.on_action("trace", "close"), style=style)
        heading.append(close)
        size, room = TEXT * scale, 2.2 * TEXT * scale  # for the line numbers
        drawn = ProgramLines(self.words)
        listing = trace.listing
        drawn.draw("\n".join(listing.lines), theme, size, before=room, language=listing.language)
        shown = drawn.controls if trace.listing.lines else []
        self.lines = [self._line(n, line, size) for n, line in enumerate(shown, 1)]
        self.listing.controls = list(self.lines)
        self._keep_share()
        self.parts = None
        body: ft.Control = self.view.content
        if self.lines:
            table = ft.Container(self.view.content, expand=True)
            self.parts = TwoParts(ft.Container(self.listing), table, self.room[0] - 2 * EDGE)
            self.parts.share = self._share
            body = self.parts.control
        self.control.content = ft.Column([ft.Row(heading, spacing=6), body], spacing=4, expand=True)
        self.control.padding = ft.Padding.symmetric(horizontal=EDGE, vertical=4)

    def _line(self, number: int, line: ft.Control, size: float) -> ft.Container:
        style = replace(code_style(size), color=self.theme.screen_text)
        return ft.Container(
            ft.Stack([line, ft.Text(f"{number:>2}", style=style)]), key=_line_key(number)
        )
