"""A program's trace on a Calculator page (FR-PROG-003): the listing with the line reached lit,
beside the Code view's trace controls and table. It covers the page and not the window, so a
lesson's panel stays in reach. What it shows is `device.program_trace`; its buttons are actions
(`trace`), as keys are."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import replace
from typing import Any, cast

import flet as ft

from cassim.app.code_text import ProgramLines, code_style, screen_spans
from cassim.app.theme import Theme
from cassim.app.trace_grid import Column, TraceGrid, fit_width
from cassim.app.trace_view import Drawn, TraceView, control_style
from cassim.device.keys import Action
from cassim.device.program_text import coloured
from cassim.device.program_trace import ProgramTrace
from cassim.runtime.pseudocode.colouring import colour

NO_VALUE = "The code used these names, which had no value, so they stayed as letters"
SIDE_BY_SIDE = 520.0  # a page narrower than this shows the line reached, not the listing
SHORT = 330.0  # a page lower than this (a phone's) leaves the slider out, for more rows
TEXT = 12.0
LISTING_SHARE = 0.36
SMALLER = 0.7  # a table needs less than the page's maths does, down to its own size


def _line_key(number: int) -> ft.ScrollKey:
    """A listing line's name for scrolling to (the type checker misses ScrollKey's argument)."""
    return cast("Any", ft.ScrollKey)(value=f"line{number}")


class ProgramTraceView:
    """`control` is the layer over the page. `refresh` is called at every redraw."""

    def __init__(
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        size: Callable[[], tuple[float, float]],
    ) -> None:
        self.theme, self.on_action, self.scale, self.size = theme, on_action, scale, size
        self.control = ft.Container(
            visible=False, left=0, top=0, right=0, bottom=0, bgcolor=theme.screen
        )
        self.trace: ProgramTrace | None = None
        self.view: TraceView | None = None
        self.lines: list[ft.Container] = []
        self.listing = ft.Column([], spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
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

    def _text_scale(self) -> float:
        return max(1.0, SMALLER * self.scale())

    async def follow(self) -> None:
        """Bring the line reached into view in a long listing, after the page is updated."""
        if self.trace is not None and self.trace.line and self.lines:
            with contextlib.suppress(RuntimeError, TimeoutError):  # the view has gone
                await self.listing.scroll_to(scroll_key=_line_key(self.trace.line), duration=0)

    def refresh(self, trace: ProgramTrace | None) -> None:
        self.control.visible = trace is not None
        self.trace = trace
        if trace is None:
            self.view, self._built, self.control.content = None, (), None
            return
        width, height = self.size()
        shape = (width >= SIDE_BY_SIDE, height < SHORT)
        look = (id(trace), trace.call, self.scale(), shape, self.theme)
        if look != self._built or self.view is None:
            self._build(trace, wide=width >= SIDE_BY_SIDE)
            self._built = look
        assert self.view is not None
        count = f"  ({trace.cursor}/{len(trace.rows)})" if height < SHORT else ""
        self.title.value = trace.title + count
        self.view.cursor = trace.cursor
        if not self.lines:
            self._show_line(trace)
        self.view.draw()

    def _build(self, trace: ProgramTrace, *, wide: bool) -> None:
        """The controls for the call on show; stepping through it only redraws them."""
        scale, theme = self._text_scale(), self.theme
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
        if self.size()[1] < SHORT:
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
        drawn = ProgramLines()
        listing = trace.listing
        drawn.draw("\n".join(listing.lines), theme, size, before=room, language=listing.language)
        shown = drawn.controls if trace.listing.lines else []
        self.lines = [self._line(n, line, size) for n, line in enumerate(shown, 1)]
        self.listing.controls = list(self.lines)
        self.reached = ft.Text(style=code_style(size), no_wrap=True)
        body: ft.Control = self.view.content
        if self.lines and wide:
            side = ft.Container(self.listing, width=LISTING_SHARE * self.size()[0])
            body = ft.Row(
                [side, ft.VerticalDivider(width=9, color=theme.chip_edge), self.view.content],
                spacing=0,
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        else:
            self.lines = []
        parts: list[ft.Control] = [ft.Row(heading, spacing=6)]
        if not self.lines and trace.listing.lines:
            parts.append(self.reached)
        self.control.content = ft.Column([*parts, body], spacing=4, expand=True)
        self.control.padding = ft.Padding.symmetric(horizontal=8, vertical=4)

    def _line(self, number: int, line: ft.Control, size: float) -> ft.Container:
        style = replace(code_style(size), color=self.theme.screen_text)
        return ft.Container(
            ft.Stack([line, ft.Text(f"{number:>2}", style=style)]), key=_line_key(number)
        )

    def _show_line(self, trace: ProgramTrace) -> None:
        lines, at = trace.listing.lines, trace.line
        runs: list[tuple[str, str]] = []
        if lines and at:
            line, language = lines[at - 1].strip(), trace.listing.language
            words = colour(line, language)[0] if language else coloured(line)
            runs = [(f"{at}  ", "plain"), *words]
        self.reached.spans = screen_spans(runs or [(" ", "plain")], self.theme)
