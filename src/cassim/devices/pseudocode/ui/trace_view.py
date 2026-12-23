"""One trace's controls and table, for a function call's window: First, Back, Step and Last,
the slider and step count, Vertical | Horizontal, and the grid. A `TraceSource` says where
Step stops and what the table holds at a cursor, so the same view can show any part of a run.

The style, the update guard and the row and pass windows are the main trace pane's too
(`cassim.devices.pseudocode.ui.app` imports them from here).
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

import flet as ft

from cassim.app.theme import Theme
from cassim.devices.pseudocode.ui.trace_grid import Column, TraceGrid

# Drawing every row of a long trace made each Step slow (Flet sends every cell): the table
# draws the last rows and loop passes up to the cursor, and the slider reaches earlier ones.
TRACE_ROW_WINDOW = 200
TRACE_PASS_WINDOW = 40
SCRUBBER_TICKS = 50  # a slider with more steps than this has no tick marks
HORIZONTAL_TITLE = "Horizontal trace needs one loop"


def control_style(theme: Theme, *, primary: bool = False) -> ft.ButtonStyle:
    """The toolbar's and the run controls' buttons, in the theme's panel colours as Cauchy's
    entry row has them (SDD-15 section 7.2): outlined, Run filled, a chosen segment in the
    accent. They were in the calculator keys' colours (`key`), dark in the Light theme too."""
    fill, text = (theme.ctrl_on, theme.ctrl_on_text) if primary else (None, theme.panel_text)
    return ft.ButtonStyle(
        bgcolor={
            ft.ControlState.SELECTED: theme.accent,
            ft.ControlState.DISABLED: ft.Colors.TRANSPARENT,
            ft.ControlState.DEFAULT: fill or ft.Colors.TRANSPARENT,
        },
        color={
            ft.ControlState.SELECTED: theme.accent_text,
            ft.ControlState.DISABLED: theme.menu_disabled,
            ft.ControlState.DEFAULT: text,
        },
        elevation=0,
        side=ft.BorderSide(1, theme.chip_edge),
        shape=ft.RoundedRectangleBorder(radius=6),
        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
        text_style=ft.TextStyle(size=12),
    )


def safe_update(control: ft.Control) -> None:
    with contextlib.suppress(RuntimeError):
        control.update()


def layout_switch(
    theme: Theme, on_change: Callable[[ft.Event[ft.SegmentedButton]], None]
) -> ft.SegmentedButton:
    """Vertical | Horizontal, styled as Pseudocode | Python."""
    return ft.SegmentedButton(
        selected=["vertical"],
        segments=[
            ft.Segment(value="vertical", label="Vertical"),
            ft.Segment(value="horizontal", label="Horizontal"),
        ],
        show_selected_icon=False,
        style=control_style(theme),
        on_change=on_change,
    )


def spring_back(switch: ft.SegmentedButton, tapped: str, real: str) -> None:
    """Put a switch back on `real` after a tap on `tapped` that did not take. It moved itself in
    the browser but never changed here, so setting the same value sends nothing: send the tapped
    choice, then the real one (Simon, 2026-12-21)."""
    for value in (tapped, real):
        switch.selected = [value]
        safe_update(switch)


@dataclass
class Drawn:
    """A table to draw: its columns, rows, the rows that open a call, and a note above it.
    `frozen` keeps the first column in view (the horizontal layout's Code)."""

    columns: list[Column]
    rows: list[list[str]]
    calls: dict[int, int] = field(default_factory=dict)
    note: str = ""
    frozen: bool = False


class TraceSource(Protocol):
    """What a `TraceView` shows."""

    unavailable: str  # why the horizontal layout is not available, for its notice

    def stops(self) -> list[int]:
        """The cursors Step stops at, in order; the cursor starts before the first."""
        ...

    def table(self, cursor: int, layout: str) -> Drawn | None:
        """The table at `cursor` in `layout`; None when that layout is not available."""
        ...

    def moved(self, cursor: int) -> None:
        """The cursor moved: show where it is (the code's highlighted line)."""
        ...


class TraceView:
    def __init__(  # noqa: PLR0913
        self,
        source: TraceSource,
        grid: TraceGrid,
        theme: Theme,
        *,
        notice: Callable[[str, str], None],
        cursor: int = 0,
        layout: str = "vertical",
    ) -> None:
        self.source, self.grid, self.notice = source, grid, notice
        self.cursor = cursor
        self.layout = layout
        style = control_style(theme)
        self.buttons = [
            ft.Button("First", on_click=lambda _: self.first(), style=style),
            ft.Button("Back", on_click=lambda _: self.back(), style=style),
            ft.Button("Step", on_click=lambda _: self.step(), style=style),
            ft.Button("Last", on_click=lambda _: self.last(), style=style),
        ]
        self.status = ft.Text("", size=12)
        self.scrubber = ft.Slider(
            min=0,
            max=1,
            value=0,
            expand=True,
            on_change=self.scrubbing,
            on_change_end=self.scrubbed,
        )
        self.switch = layout_switch(theme, self.choose_layout)
        self.switch.selected = [layout]
        self.note = ft.Text("", size=12, italic=True, visible=False)
        self.host = ft.Column([], expand=True, spacing=4)
        self.button_row = ft.Row([*self.buttons, self.switch], spacing=6, wrap=True, run_spacing=6)
        self.step_row = ft.Row(
            [self.scrubber, self.status],
            spacing=6,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.content = ft.Column(
            [self.button_row, self.step_row, self.host], spacing=6, expand=True
        )

    # ---- moving -------------------------------------------------------------------------------

    def first(self) -> None:
        self.go(0)

    def last(self) -> None:
        stops = self.source.stops()
        self.go(stops[-1] if stops else 0)

    def back(self) -> None:
        self.go(max((stop for stop in self.source.stops() if stop < self.cursor), default=0))

    def step(self) -> None:
        stops = self.source.stops()
        self.go(next((stop for stop in stops if stop > self.cursor), self.cursor))

    def go(self, cursor: int) -> None:
        self.cursor = cursor
        self.draw()

    def reached(self) -> int:
        return sum(1 for stop in self.source.stops() if stop <= self.cursor)

    def scrubbing(self, event: ft.Event[ft.Slider]) -> None:
        """While the slider is dragged only the count follows it: the table waits."""
        self.status.value = f"{round(event.control.value or 0)} / {len(self.source.stops())} steps"
        safe_update(self.status)

    def scrubbed(self, event: ft.Event[ft.Slider]) -> None:
        stops = self.source.stops()
        reached = min(len(stops), max(0, round(event.control.value or 0)))
        self.go(stops[reached - 1] if reached else 0)

    # ---- layout -------------------------------------------------------------------------------

    def choose_layout(self, event: ft.Event[ft.SegmentedButton]) -> None:
        selected = event.control.selected
        self.set_layout(selected[0] if selected else self.layout)

    def set_layout(self, layout: str) -> None:
        self.layout = layout if layout in ("vertical", "horizontal") else "vertical"
        self.draw()

    # ---- drawing ------------------------------------------------------------------------------

    def draw(self) -> None:
        drawn = self.source.table(self.cursor, self.layout)
        if drawn is None and self.layout == "horizontal":
            self.notice(HORIZONTAL_TITLE, self.source.unavailable)
            self.layout = "vertical"
            drawn = self.source.table(self.cursor, self.layout)
            spring_back(self.switch, "horizontal", self.layout)
        else:
            self.switch.selected = [self.layout]
            safe_update(self.switch)
        drawn = drawn or Drawn([], [])
        if drawn.frozen:
            grid = self.grid.build_frozen(drawn.columns, drawn.rows)
            note = drawn.note
        else:
            rows, calls = drawn.rows, drawn.calls
            hidden = max(0, len(rows) - TRACE_ROW_WINDOW)
            if hidden:
                rows = rows[hidden:]
                calls = {row - hidden: step for row, step in calls.items() if row >= hidden}
            grid = self.grid.build(drawn.columns, rows, calls, first_step=hidden + 1)
            note = drawn.note or (
                f"Rows 1 to {hidden} are hidden; drag the slider back to see them."
                if hidden
                else ""
            )
        self.note.value, self.note.visible = note, bool(note)
        self.host.controls = [self.note, grid]
        safe_update(self.host)
        stops = self.source.stops()
        reached = self.reached()
        self.status.value = f"{reached} / {len(stops)} steps"
        self.scrubber.max = max(1, len(stops))
        self.scrubber.value = reached
        self.scrubber.divisions = len(stops) if 0 < len(stops) <= SCRUBBER_TICKS else None
        self.scrubber.disabled = not stops
        safe_update(self.status)
        safe_update(self.scrubber)
        self.source.moved(self.cursor)
