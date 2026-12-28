"""Function graph entry controls and scene rendering."""

from __future__ import annotations

import contextlib
import dataclasses
import math
import time
from collections.abc import Callable, Sequence
from typing import cast

import flet as ft
import flet.canvas as cv

from cassim.app import flet_events  # noqa: F401  (the long-press move event, held curves)
from cassim.app.context_menu import context_menu_region
from cassim.app.math_canvas import HIT, PAD, MathLine
from cassim.app.repaint import repaint_boundary
from cassim.app.scene_canvas import canvas, layer_shapes, scene_colours
from cassim.app.theme import Theme
from cassim.core.results import latex_for_markdown
from cassim.device.editor import format_target
from cassim.device.keys import Action
from cassim.device.math_layout import lines
from cassim.device.text_flow import text_width
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_context,
    graph_curves,
    graph_drag,
    graph_pick,
    graph_slider_edit,
    graph_sliders,
    graph_tools,
)
from cassim.devices.nspire.pages.graph_curves import CUSTOM, DIFFEQ, SEQUENCE
from cassim.devices.nspire.pages.graphs import (
    AXIS_ORIGIN_GAP,
    AXIS_REACH,
    FUNCTION,
    FUNCTION_COLOURS,
    PARAMETRIC,
    SCATTER,
    FunctionEntry,
    Graphs,
    axis_drag_factor,
)
from cassim.devices.nspire.ui.graph_table_view import GraphTableView
from cassim.graph.diffeq import RUNGE_KUTTA
from cassim.graph.sampling import Viewport, Window
from cassim.graph.scene import Layer

_FUNCTION_HEIGHT = 52
_ERROR_HEIGHT = 16  # of each line of an error
_ERROR_LINES = 4  # the most it takes from the graph
_CONTROL_SPACING = 2
_WHEEL_ZOOM_STEP = 600
_LABEL_MARGIN = 6
_LABEL_SIZE = 14
_TEXT_SIZE = 13  # text objects on the plot, as the scene draws them


def graph_colours(theme: Theme) -> dict[str, str]:
    """The scene's colour names for a Graphs page: TI's black is the screen text."""
    colours = {**scene_colours(theme), "paper": theme.screen}
    colours.update((name, getattr(theme, name)) for name in FUNCTION_COLOURS if name != "ink")
    colours.update(graph_cyan=theme.graph_cyan, graph_yellow=theme.graph_yellow)
    return colours


LIVE_MIN_SCALE, LIVE_MAX_SCALE = 0.05, 20.0  # how far one pinch can zoom
LIVE_FRICTION = 1e-30  # a flick at 1000 px a second glides about 14 px, in a few milliseconds
LIVE_GLIDE = -1 / math.log(LIVE_FRICTION)  # seconds of a flick's speed the picture glides on by
# A finger that has come down on the plot and not yet moved far enough to be a pan (Flutter
# wants about 36 px) is known only by the long press it might become. That ends when the finger
# moves 18 px, or lifts, or after half a second is a long press: the finger counts as down for
# TOUCH_HELD at most, and for TOUCH_GRACE after it moved off (the pan starts in that time).
TOUCH_HELD = 0.7
TOUCH_GRACE = 0.3
LIVE_FLING = 50.0  # px a second: under this Flutter does not glide at all (kMinFlingVelocity)
type _Box = tuple[float, float, float, float]  # left, top, width, height on the plot
# By touch an axis is taken from further off than by mouse (6 px either side was missed more
# often than not on a phone: Simon, Pixel 6, 2026-11-30), and a handle is as tall as a fingertip
TOUCH_AXIS_REACH = 22.0
TOUCH_AXIS_GAP = 24.0  # round the origin a drag stays a pan
FINGER = graph_pick.FINGER
_LINE = 1.35  # a line of text, in its font size
_TRACK = 48.0  # a Flet slider's height
_SLIDER_LENGTH = 150.0  # a slider's track; a vertical one's is at most this share of the plot
_SLIDER_SHARE = 0.55
# The handle of each kind of thing a drag moves (`graph_pick` kind to the `graphs` verb)
_HANDLE = {
    graph_pick.POINT: "drag_point",
    graph_pick.POINT_LABEL: "drag_pointlabel",
    graph_pick.TEXT: "drag_text",
    graph_pick.LABEL: "drag_label",
    graph_pick.CURVE: "drag_curve",
}
# The mouse pointer over what a drag moves (Simon, 2026-12-05: "should the cursor change?"):
# a four-way arrow for what moves anywhere, left-right for a point that slides along its curve,
# and the device's diagonal arrow on a curve that a drag stretches (R8-B3). The keypad's pointer
# takes the same shapes (`graph_drag.hover`). Empty space keeps the context-menu cursor: the web
# page reads it to leave a right-click to CASSim's menu (`cassim.app.context_menu`).
_CURSORS = {
    # a label, text or a point: the device's open hand (emulator check 6, run 9, R9-J1, R9-J3)
    "drag_point": ft.MouseCursor.GRAB,
    "drag_pointlabel": ft.MouseCursor.GRAB,
    "drag_text": ft.MouseCursor.GRAB,
    "drag_label": ft.MouseCursor.GRAB,
    "drag_curve": ft.MouseCursor.MOVE,
}
# A curve's cursor by what a drag from there does: a four-way arrow for a move, a diagonal one
# for a stretch, and for a line turned the device's curved arrow (R10-N5), which no CSS cursor
# draws: the browser's `alias` arrow (an arrow with a small curved one) is the nearest
_CURVE_CURSORS = {
    graph_drag.MOVE: ft.MouseCursor.MOVE,
    graph_drag.STRETCH: ft.MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT,
    graph_drag.TURN: ft.MouseCursor.ALIAS,
}
PAN = "pan"  # a drag on a handle that found nothing to take where it started
HOLD_SLOP = 4.0  # px a finger moves after a hold before it is a drag, not a press for the menu


class _At:
    """A place on the plot, where an event's is wanted."""

    def __init__(self, local_position: ft.Offset | None) -> None:
        self.local_position = local_position


_finger_sized = graph_pick.finger_sized


def _cut(
    start: float, end: float, holes: Sequence[float], around: float
) -> list[tuple[float, float]]:
    """The stretch from `start` to `end` (either way) less `around` either side of each hole,
    in pieces from `start` outwards; empty pieces are left out."""
    sign = 1.0 if end >= start else -1.0
    pieces: list[tuple[float, float]] = []
    here = start
    for hole in sorted(holes, key=lambda h: sign * h):
        near, far = hole - sign * around, hole + sign * around
        if sign * (far - here) <= 0 or sign * (near - end) >= 0:
            continue  # behind what is cut already, or past the end
        if sign * (near - here) > 0:
            pieces.append((here, near))
        here = far
    if sign * (end - here) > 0:
        pieces.append((here, end))
    return pieces


_PROMPT_GAP = 6  # between a curve's name and what is typed, on its entry line


def _span_text(value: float) -> str:
    """A t or θ range value on the entry line, to two decimal places as the device shows them
    (`0≤t≤6.28  tstep=0.13`, emulator-graphs6 results)."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return ("0" if text in ("", "-0") else text).replace("-", "−")


@dataclasses.dataclass
class _SliderControls:
    """A slider's controls and what they were built for, all but its value."""

    shape: object
    placed: ft.Container
    label: ft.Text
    track: ft.Slider | None


_SLIDER_STEPS = 1000  # more steps than this: the track moves freely, snapped on release


def _on_track(slider: graph_sliders.Slider) -> float:
    """The track's value: the slider's, or the nearer end for one outside the range (whose
    knob is not drawn, emulator run 12, AE2)."""
    return min(max(slider.value, slider.minimum), slider.maximum)


class GraphsView:
    def __init__(
        self,
        theme: Theme,
        on_action: Callable[[Action, str], None],
        scale: Callable[[], float],
        math_size: Callable[[], float] | None = None,
        extend_click: Callable[[], bool] | None = None,
    ) -> None:
        self.theme = theme
        self.on_action = on_action
        self.scale = scale
        self.math_size = math_size if math_size is not None else lambda: 20 * self.scale()
        self.extend_click = extend_click if extend_click is not None else lambda: False
        # the plot's text against the sizes its scene gives, and whether fingers are used:
        # handles are then as large as a fingertip
        self.text_scale: Callable[[], float] = lambda: 1.0
        self.touch: Callable[[], bool] = lambda: False
        # CASSim's Settings: whether a drag on a curve rewrites its function (default on)
        self.drag_curves: Callable[[], bool] = lambda: True
        self._width = 320.0
        self._height = 200.0
        self._plot_height = 100.0
        self._plot_top = 0.0  # the entry line's height above the plot
        self._tool_active = False
        self._origin = (160.0, 50.0)  # the origin on the plot, in pixels
        self._axis_at = (0.0, 0.0)  # where an axis drag was at its last step (R6-A1)
        self._graphs: Graphs | None = None
        # a drag that starts on an axis, a kept point, text or a curve label belongs to its
        # handle: which is held, where its anchor was on the plot, and where the pointer was
        # (for an axis, where on the plot it is; for anything else, where the pointer went down)
        self._held: tuple[tuple[str, str], tuple[float, float], tuple[float, float]] | None = None
        self._down: tuple[float, float] | None = None  # where the pointer went down on a handle
        self._dragged: tuple[str, str] | None = None  # the handle a drag is going on
        # A finger held still on a curve took hold of it (`graph_drag`, by "hold"): where it went
        # down, and whether it has moved since (else, when it lifts, the menu opens)
        self._hold: tuple[float, float] | None = None
        self._hold_moved = False
        self._handle_controls: dict[tuple[str, str], ft.GestureDetector] = {}
        self._anchors: dict[tuple[str, str], tuple[float, float]] = {}
        self._label_boxes: dict[str, _Box] = {}
        # With a mouse, the curve under the pointer gets a handle there, so a drag that starts
        # on it rewrites the function (R8-B3, `graph_drag`): which, and where. Not by touch,
        # where a pan that began on a curve rewrote it (Simon, 2026-11-29).
        self._curve_hover: tuple[int, float, float] | None = None
        self._curve_drag = graph_drag.MOVE  # what a drag from there does (`curve_drag`)
        self.functions = ft.Column(spacing=0)
        self.plot = ft.Container(expand=True, clip_behavior=ft.ClipBehavior.HARD_EDGE)
        # Kept between redraws, so a zoom step sends new points and label positions only: a new
        # stack, canvases and typeset labels each step kept a phone's browser busy (2026-11-29)
        self._stack = ft.Stack()
        self._drawing: ft.Stack | None = None
        self._labels: dict[str, tuple[tuple[str, str, float], ft.Container]] = {}
        # each graph's label point in graph units, and whether the label goes below it
        self._label_anchors: dict[str, tuple[tuple[float, float], bool]] = {}
        # Each slider's controls by its variable, kept while only its value changes: an
        # animation tick rebuilt them, which ended a long press on a phone before it opened
        # the slider's menu, so Stop animate could not be reached by touch
        self._sliders: dict[str, _SliderControls] = {}
        self.rough = False  # a gesture or resize is going: draw the curves from a coarse mesh
        self._context_region = context_menu_region()
        # The page moves and scales the drawn plot itself while a pan or pinch goes (an
        # InteractiveViewer round the drawing): a redraw from Python for each step could not
        # keep up with the fingers on a phone, whatever it sent. Python only notes where the
        # gesture is, and on release works out the window and draws once in full.
        self._layer = ft.Stack()
        # Two repaint boundaries (Flet's Screenshot control is one; nothing is captured). Round
        # the drawing, so a frame of the gesture moves the picture already painted instead of
        # painting it again; and round the viewer, so that frame repaints the plot and not the
        # whole screen with its keypad. Measured 2026-11-29: 60 pan moves, CPU slowed 4x, took
        # 4.7 s with neither, 3.9 s with the outer one and 3.2 s with both (2.2 s: nothing moves).
        self._painted = repaint_boundary(self._layer)
        self._isolated = repaint_boundary(ft.Container())
        self._viewers = 0
        self._viewer = self._new_viewer()
        self._live: list[float] | None = None  # start x, y; latest x, y; latest scale
        self._live_done = False
        # the viewer holds a transform the window has already taken in: the next drawing goes
        # on a fresh viewer. Not swapped while fingers are down, which would end their gesture.
        self._moved = False
        self._finger_until = 0.0  # a finger may be down on the plot till then
        self._plot_gestures = ft.GestureDetector(
            content=self.plot,
            on_scroll=self._wheel,
            on_tap_up=self._tap,
            on_secondary_tap_down=self._context,
            on_long_press_start=self._long_press,
            on_long_press_move_update=self._hold_move,
            on_long_press_end=self._hold_end,
            on_long_press_down=self._finger_down,
            on_long_press_cancel=self._finger_off,
            on_hover=self._hover,
            hover_interval=50,
            drag_interval=16,
            expand=True,
        )
        # ctrl+T splits the page: the plot on the left, the table on the right (4e)
        self.table = GraphTableView(theme, on_action, scale)
        self._left = ft.Column([self.functions, self._plot_gestures], spacing=0, expand=True)
        self.control = ft.Row([self._left, self.table.control], spacing=0, expand=True)

    def refresh(self, graphs: Graphs, width: float, height: float) -> None:
        if graphs.table is not None:  # the table takes the right half
            table_width = width / 2
            width -= table_width
            self.table.refresh(graphs, table_width, height)
        else:
            self.table.refresh(graphs, 0, height)
        self._width, self._height = max(width, 120), max(height, 100)
        # a held curve has the plot as a tool does: no handles, no mark over its prompt
        self._tool_active = graphs.tools.tool is not None or graphs.tools.grab is not None
        self._graphs = graphs
        scale = self.scale()
        controls: list[ft.Control] = []
        controls_height = 0.0
        if graphs.functions and graphs.entry_visible:
            index = graphs.active_index
            entry = graphs.functions[index]
            if entry.kind == FUNCTION:
                controls_height += self._function_entry(graphs, index, entry, controls)
            else:
                controls_height += self._curve_entry(graphs, index, entry, controls)
            if entry.error:
                # its example is at its end, which one line of a phone's screen cut off
                across = text_width(entry.error) * 11 * scale / (self._width * 0.92)
                error_height = min(math.ceil(across), _ERROR_LINES) * _ERROR_HEIGHT * scale
                controls.append(
                    ft.Text(
                        entry.error,
                        size=11 * scale,
                        color=self.theme.screen_error,
                        height=error_height,
                    )
                )
                controls_height += error_height
        self.functions.controls = controls
        self.functions.spacing = _CONTROL_SPACING * scale
        self._plot_top = controls_height + _CONTROL_SPACING * scale * max(len(controls) - 1, 0)
        self._plot_height = max(self._height - controls_height, 100)
        self.draw_plot(graphs)

    def _function_entry(
        self, graphs: Graphs, index: int, entry: FunctionEntry, controls: list[ft.Control]
    ) -> float:
        """A function's entry line, `f1(x) =`; returns its height."""
        scale = self.scale()
        function_height = max(
            _FUNCTION_HEIGHT * scale,
            lines(entry.editing.editor.root) * self.math_size() + 2 * PAD + 8 * scale,
        )
        field = MathLine(
            self.theme,
            self.math_size(),
            lambda path, pos: self._place(index, path, pos, self.extend_click()),
            graphs.session.is_defined,
            lambda path, pos: self._place(index, path, pos, True),
        ).build(entry.editing.editor, active=True)
        field_area = ft.GestureDetector(
            ft.Container(
                ft.Row([field], scroll=ft.ScrollMode.AUTO),
                height=function_height,
                alignment=ft.Alignment.CENTER_LEFT,
                bgcolor=HIT,
            ),
            expand=True,
            on_tap=lambda _, editor=entry.editing.editor: self._place(
                index, [], len(editor.root), self.extend_click()
            ),
            on_long_press_start=lambda _, editor=entry.editing.editor: self._place(
                index, [], len(editor.root), True
            ),
        )
        controls.append(
            ft.Container(
                ft.Row(
                    [
                        ft.Checkbox(
                            value=entry.visible,
                            on_change=lambda _, name=entry.name: self._act("graphs_toggle", name),
                            fill_color=self.theme.screen_accent,
                            check_color=self.theme.screen_text,
                            visual_density=ft.VisualDensity.COMPACT,
                            semantics_label=f"Show {entry.name}",
                        ),
                        ft.Text(
                            f"{entry.name}(x) =",
                            size=13 * scale,
                            weight=ft.FontWeight.BOLD,
                            color=self.theme.screen_text,
                            no_wrap=True,
                        ),
                        field_area,
                        ft.TextButton(
                            content=ft.Semantics(
                                content=ft.Icon(
                                    ft.Icons.LIST,
                                    color=self.theme.menu_accent,
                                    size=20 * scale,
                                ),
                                label="Graph function history",
                            ),
                            tooltip="Graph function history",
                            style=ft.ButtonStyle(padding=ft.Padding.all(2 * scale)),
                            on_click=lambda _: self._act("open_menu", "graphs_history"),
                        ),
                    ],
                    spacing=2 * scale,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    height=function_height,
                ),
                border=ft.Border(bottom=ft.BorderSide(2 * scale, self.theme.screen_accent)),
                padding=ft.Padding.symmetric(horizontal=4 * scale),
            )
        )
        return function_height

    def _curve_entry(
        self, graphs: Graphs, index: int, entry: FunctionEntry, controls: list[ft.Control]
    ) -> float:
        """A parametric graph's `x1(t) =` and `y1(t) =` lines, or a polar graph's `r1(θ) =`,
        with the t or θ range under them: a click on it opens its dialog. Returns the height."""
        scale = self.scale()
        rows: list[ft.Control] = []
        height = 0.0
        for line, (prompt_text, session) in enumerate(zip(entry.prompts, entry.parts, strict=True)):
            editor = session.editor
            line_height = max(
                _FUNCTION_HEIGHT * scale * 0.8,
                lines(editor.root) * self.math_size() + 2 * PAD + 4 * scale,
            )
            field = MathLine(
                self.theme,
                self.math_size(),
                lambda path, pos, line=line: self._place_part(
                    index, line, path, pos, self.extend_click()
                ),
                graphs.session.is_defined,
                lambda path, pos, line=line: self._place_part(index, line, path, pos, True),
            ).build(editor, active=line == entry.part)
            area = ft.GestureDetector(
                ft.Container(
                    ft.Row([field], scroll=ft.ScrollMode.AUTO),
                    height=line_height,
                    alignment=ft.Alignment.CENTER_LEFT,
                    bgcolor=HIT,
                ),
                expand=True,
                on_tap=lambda _, line=line, editor=editor: self._place_part(
                    index, line, [], len(editor.root), self.extend_click()
                ),
            )
            prompt = ft.Text(
                prompt_text,
                size=13 * scale,
                weight=ft.FontWeight.BOLD,
                color=self.theme.screen_text,
                no_wrap=True,
            )
            if entry.kind == DIFFEQ and line == 2:  # noqa: PLR2004 (y₀ goes beside x₀)
                row = cast("ft.Row", rows[-1])
                row.controls += [prompt, area]
                taller = max(line_height, row.height or 0)
                height += taller - (row.height or 0)
                row.height = taller
                continue
            rows.append(
                ft.Row(
                    [prompt, area],
                    spacing=_PROMPT_GAP * scale,
                    height=line_height,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
            height += line_height
        low, high, step = (_span_text(value) for value in entry.span)
        variable = entry.variable
        span_height = 22 * scale if entry.has_span else 0.0
        span_text = f"{low}≤{variable}≤{high}  {variable}step={step}"
        tip = f"Change the {variable} range"
        if entry.kind == DIFFEQ:
            method = "Runge-Kutta" if entry.solving.method == RUNGE_KUTTA else "Euler"
            span_text, tip = f"{method}  {span_text}  …", "Differential equation settings"
        rows.append(
            ft.GestureDetector(
                ft.Container(
                    ft.Text(
                        span_text,
                        size=12 * scale,
                        color=self.theme.screen_text,
                        no_wrap=True,
                        tooltip=tip,
                    ),
                    height=span_height,
                    alignment=ft.Alignment.CENTER_LEFT,
                    bgcolor=HIT,
                ),
                on_tap=lambda _: self._act("graphs", "dialog:span"),
                visible=entry.has_span,
            )
        )
        height += span_height
        controls.append(
            ft.Container(
                ft.Row(
                    [
                        ft.Container(  # level with the first line's name
                            ft.Checkbox(
                                value=entry.visible,
                                on_change=lambda _, name=entry.name: self._act(
                                    "graphs_toggle", name
                                ),
                                fill_color=self.theme.screen_accent,
                                check_color=self.theme.screen_text,
                                visual_density=ft.VisualDensity.COMPACT,
                                semantics_label=f"Show {entry.name}",
                            ),
                            height=cast("ft.Row", rows[0]).height,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column(rows, spacing=0, expand=True),
                    ],
                    spacing=2 * scale,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                border=ft.Border(bottom=ft.BorderSide(2 * scale, self.theme.screen_accent)),
                padding=ft.Padding.symmetric(horizontal=4 * scale),
            )
        )
        return height

    def _place_part(
        self, index: int, line: int, path: Sequence[tuple[int, int]], pos: int, extend: bool
    ) -> None:
        """A click in one of a parametric graph's lines: that line is typed in, at the click."""
        self._act("graphs", f"part:{index}:{line}")
        self._place(index, path, pos, extend)

    def draw_plot(self, graphs: Graphs) -> None:
        """Draw the plot alone, at the size the last refresh gave it. A pinch or wheel zoom
        changes only the window, so it redraws just this (not the entry line above it)."""
        self._graphs = graphs
        graphs.text_scale = self.text_scale()
        graphs.drag_curves = self.drag_curves()
        self._origin = graphs.window.to_screen(0, 0, self._width, self._plot_height)
        scene = graphs.scene(self._width, self._plot_height, rough=self.rough)
        colours = graph_colours(self.theme)
        drawing = self._keep_drawing(canvas(scene, colours, self.text_scale()))
        labels = self._curve_labels(graphs, colours)
        moved = graphs.label_boxes != self._label_boxes
        graphs.label_boxes = dict(self._label_boxes)  # where `graph_pick` finds them
        if moved and any(kind == "label" for kind, _ in graphs.selected):
            # a selected label's box is drawn from where the labels were: once more, from
            # where they are now, so it follows a zoom or pan (review)
            scene = graphs.scene(self._width, self._plot_height, rough=self.rough)
            drawing = self._keep_drawing(canvas(scene, colours, self.text_scale()))
        self._context_region.visible = True
        self._context_region.left = 0
        self._context_region.top = 0
        self._context_region.width = self._width
        self._context_region.height = self._plot_height
        # the right-click region goes inside the viewer: on top of it, it took the gestures
        inner, outer = self._handles(graphs)
        self._layer.controls = [drawing, *labels, self._context_region, *inner]
        self._layer.width, self._layer.height = self._width, self._plot_height
        # not while an axis is dragged either: its handle is inside the viewer
        if self._moved and self._live is None and self._held is None:
            self._viewer = self._new_viewer()
            self._moved = False
        self._viewer.content = self._painted
        self._viewer.width, self._viewer.height = self._width, self._plot_height
        self._isolated.content = self._viewer
        self._restack(graphs, outer)
        self._stack.width, self._stack.height = self._width, self._plot_height
        self.plot.content = self._stack

    def _restack(self, graphs: Graphs, outer: list[ft.Control]) -> None:
        opener = [] if graphs.entry_visible or self._tool_active else [self._entry_opener()]
        # By touch, while a region is drawn, a finger takes the whole plot: the rectangle
        # follows it while it is down, and where it lifts (or taps) is the second corner
        region = (
            [self._region_cover()] if self.touch() and graph_tools.drawing_region(graphs) else []
        )
        kept, self._sliders = self._sliders, {}
        sliders = [self._slider(slider, kept) for slider in graphs.sliders]
        self._stack.controls = [self._isolated, *outer, *sliders, *opener, *region]

    def _slider(  # noqa: PLR0915
        self, slider: graph_sliders.Slider, kept: dict[str, _SliderControls]
    ) -> ft.Control:
        """A slider over the plot where it was put, fixed while the plot pans (graphs3 D16): a
        box with `a =1.`, its track, and the ends by it; minimized, one line with `<` and `>`
        buttons (one above the other if it is vertical) that step the value, then the name and
        value (emulator run 12, AE4; run 14, R14-CB3). A drag on
        its name moves it; a right click or a long press opens its menu."""
        scale = self.scale()
        name = slider.variable
        width = self._slider_length(slider, scale)
        focus = None if self._graphs is None else graph_slider_edit.focus(self._graphs)
        if focus is not None and focus.variable != name:
            focus = None

        def caption(value: float, *, unset: bool = False) -> str:
            shown = "_" if unset else graph_sliders.value_text(value, slider.digits)
            return f"{name} ={shown}" if slider.show_variable else shown

        shape = (
            dataclasses.replace(slider, value=0.0, animating=0, known=None, asked=""),
            slider.inside,  # outside its range, the track has no knob (run 12 AE2)
            scale,
            self._width,
            self._plot_height,
            self.theme,
            None if focus is None else dataclasses.astuple(focus),
        )
        old = kept.get(name)
        if old is not None and old.shape == shape:  # only the value moved: the same controls
            old.label.value = caption(slider.value, unset=slider.unset)
            if old.track is not None:
                old.track.value = _on_track(slider)
            self._sliders[name] = old
            return old.placed

        typing = focus is not None and focus.part == graph_slider_edit.VALUE
        shown = caption(slider.value, unset=slider.unset)
        if focus is not None and typing:
            shown = f"{name} ={focus.shown}" if slider.show_variable else focus.shown
        label = ft.Text(
            shown,
            size=12 * scale,
            color=self._slider_ink(slider, self.theme.screen_text),
            bgcolor=self.theme.selection if typing else None,
        )
        rows: list[ft.Control] = []
        box = ft.Container(
            ft.Column(rows, spacing=0, tight=True),
            # the selected slider has a thicker frame, in the room its padding gives up
            padding=ft.Padding.symmetric(
                horizontal=6 * scale - (focus is not None), vertical=3 * scale - (focus is not None)
            ),
            bgcolor=self.theme.screen,
            border=ft.Border.all(1 if focus is None else 2, self.theme.screen_accent),
            border_radius=4 * scale,
        )

        def select(_: object = None) -> None:
            self._act("graphs", f"slider_select:{name}:")

        def menu(_: object = None) -> None:
            self._act("context_menu", f"{graph_context.PREFIX}slider:{name}")

        # A finger held anywhere on the box, its thumb too, opens the slider's menu, not the
        # plot's: the plot's long press took a held thumb and then its move (Pixel 6, 2026-12-17)
        placed = ft.Container(
            ft.GestureDetector(
                box,
                on_tap=select,
                on_long_press_start=menu,
                on_secondary_tap_down=menu,
                # tells the page to leave a right click to CASSim's menu (`_CURSORS`)
                mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
            ),
            left=0.0,
            top=0.0,
        )

        def move(event: ft.DragUpdateEvent) -> None:
            delta = event.local_delta
            if delta is not None:
                placed.left = cast("float", placed.left) + delta.x
                placed.top = cast("float", placed.top) + delta.y
                placed.update()

        def put(_: ft.DragEndEvent) -> None:
            left = cast("float", placed.left) / max(self._width, 1.0)
            top = cast("float", placed.top) / max(self._plot_height, 1.0)
            self._act("graphs", f"slider_place:{name}:{left!r},{top!r}")

        handle = ft.GestureDetector(
            label,
            on_tap=lambda _: self._act("graphs", f"slider_select:{name}:value"),
            on_pan_update=move,
            on_pan_end=put,
            on_secondary_tap_down=menu,
            on_long_press_start=menu,
            mouse_cursor=ft.MouseCursor.MOVE,
        )
        rows.append(self._slider_head(slider, handle, scale))
        track: ft.Slider | None = None
        if not slider.minimized:
            span = slider.maximum - slider.minimum
            steps = round(span / slider.stride)

            def moving(event: ft.Event[ft.Slider]) -> None:
                label.value = caption(slider.snapped(event.control.value or 0.0))
                label.update()

            def moved(event: ft.Event[ft.Slider]) -> None:
                self._act("graphs", f"slider_value:{name}:{event.control.value or 0.0!r}")

            track = ft.Slider(
                value=_on_track(slider),
                min=slider.minimum,
                max=slider.maximum,
                divisions=steps if 0 < steps <= _SLIDER_STEPS else None,
                width=width,
                active_color=self._slider_ink(slider, self.theme.screen_accent),
                # a value outside the range: no knob, drawn in the box's own colour (AE2)
                thumb_color=None if slider.inside else self.theme.screen,
                on_change=moving,
                on_change_end=moved,
                mouse_cursor=ft.MouseCursor.GRAB,  # and leaves a right click to CASSim's menu
                label=f"{name} {{value}}",
            )
            rows += self._slider_track(slider, track, scale, focus)
        placed.left = slider.place[0] * self._width
        placed.top = self._slider_top(slider, slider.place[0] * self._width, scale)
        self._sliders[name] = _SliderControls(shape, placed, label, track)
        return placed

    def _slider_track(
        self,
        slider: graph_sliders.Slider,
        track: ft.Slider,
        scale: float,
        focus: graph_slider_edit.SliderFocus | None = None,
    ) -> list[ft.Control]:
        """The track with its two ends under it, or beside it when it stands up. A tap on an
        end opens it to be typed over."""

        def end(part: str, value: float) -> ft.Control:
            typing = focus is not None and focus.part == part
            shown = graph_sliders.value_text(value, slider.digits)
            return ft.GestureDetector(
                ft.Text(
                    focus.shown if focus is not None and typing else shown,
                    size=10 * scale,
                    color=self._slider_ink(slider, self.theme.screen_text),
                    bgcolor=self.theme.selection if typing else None,
                ),
                on_tap=lambda _: self._act("graphs", f"slider_select:{slider.variable}:{part}"),
                mouse_cursor=ft.MouseCursor.CONTEXT_MENU,
            )

        length = self._slider_length(slider, scale)
        parts = (("minimum", slider.minimum), ("maximum", slider.maximum))
        ends = [end(*part) for part in parts] if slider.show_scale else []
        apart = ft.MainAxisAlignment.SPACE_BETWEEN
        if slider.vertical:  # stood on its left end, so the maximum is at the top
            # its ends to the left of the track (emulator run 14, R14-CB2)
            right = ft.CrossAxisAlignment.END
            beside = ft.Column(
                ends[::-1],
                alignment=apart,
                horizontal_alignment=right,
                height=length,
                spacing=0,
            )
            return [ft.Row([beside, ft.RotatedBox(3, track)], spacing=0, tight=True)]
        return [track, ft.Row(ends, alignment=apart, width=length)] if ends else [track]

    @staticmethod
    def _slider_ink(slider: graph_sliders.Slider, colour: str) -> str:
        """A colour of a slider's, pale when its variable is locked (run 14, R14-BN5)."""
        return ft.Colors.with_opacity(0.45, colour) if slider.locked else colour

    def _slider_length(self, slider: graph_sliders.Slider, scale: float) -> float:
        """How long a slider's track is: a vertical one's fits a short plot."""
        length = _SLIDER_LENGTH * scale
        return min(length, _SLIDER_SHARE * self._plot_height) if slider.vertical else length

    def _slider_top(self, slider: graph_sliders.Slider, left: float, scale: float) -> float:
        """Where a slider's box goes down the plot: where it was put, but clear of the » opener
        at the lower left, which on a phone's short plot drew over the box's `-5.` (Pixel 6,
        2026-12-17), and a vertical one whole on the plot. The box's height is reckoned from
        its rows, as it is not known here."""
        top = slider.place[1] * self._plot_height
        side = max(26 * scale, FINGER if self.touch() else 0.0)
        text = 12 * scale * _LINE
        height = text + 6 * scale + 2
        if slider.vertical and not slider.minimized:
            height += self._slider_length(slider, scale)
            if left > 2 + side:
                return max(0.0, min(top, self._plot_height - height))
        elif left > 2 + side:
            return top
        elif slider.vertical:
            height += text  # its two arrows, one above the other
        elif not slider.minimized:
            height += _TRACK + (10 * scale * _LINE if slider.show_scale else 0.0)
        return max(0.0, min(top, self._plot_height - side - 4 - height))

    def _slider_head(
        self, slider: graph_sliders.Slider, handle: ft.Control, scale: float
    ) -> ft.Control:
        """A slider's first line: its name and value, after `<` and `>` when minimized."""
        if not slider.minimized:
            return handle
        buttons = [self._slider_step(slider.variable, way, scale) for way in (-1, 1)]
        if slider.vertical:  # up over down: `<` and `>` turned
            turned: list[ft.Control] = [ft.RotatedBox(3, button) for button in buttons[::-1]]
            buttons = [ft.Column(turned, spacing=0, tight=True)]
        return ft.Row([*buttons, handle], spacing=2 * scale, tight=True)

    def _slider_step(self, name: str, way: int, scale: float) -> ft.Control:
        """A minimized slider's `<` or `>`: a tap steps its value down or up (run 12, AE4)."""
        return ft.GestureDetector(
            ft.Container(
                ft.Text("<" if way < 0 else ">", size=12 * scale, color=self.theme.screen_accent),
                padding=ft.Padding.symmetric(horizontal=4 * scale),
            ),
            on_tap=lambda _: self._act("graphs", f"slider_step:{name}:{way}"),
            mouse_cursor=ft.MouseCursor.CONTEXT_MENU,  # a right click is the slider's menu
        )

    def _region_cover(self) -> ft.Control:
        def move(event: ft.DragUpdateEvent) -> None:
            graphs = self._graphs
            if graphs is None:
                return
            graph_tools.region_to(graphs, event.local_position.x, event.local_position.y)
            self._redraw_tool_layer(graphs)

        def lift(_: ft.DragEndEvent) -> None:
            graphs = self._graphs
            pointer = None if graphs is None else graphs.tools.pointer
            if pointer is not None:
                self._act("graphs", f"tap:{pointer[0]:.17g},{pointer[1]:.17g}")

        return ft.GestureDetector(
            content=ft.Container(bgcolor=HIT),
            left=0,
            top=0,
            width=self._width,
            height=self._plot_height,
            on_tap_up=self._tap,
            on_pan_start=lambda event: move(cast("ft.DragUpdateEvent", event)),
            on_pan_update=move,
            on_pan_end=lift,
            drag_interval=16,
        )

    def _hover(self, event: ft.HoverEvent) -> None:
        """A mouse over the plot: a curve under it gets a handle there (`_curve_hover`); with
        an Analyze Graph item on, its dotted line follows the mouse."""
        graphs = self._graphs
        position = event.local_position
        if (
            graphs is not None
            and position is not None
            and not self.touch()
            and graphs.tools.tool is graph_tools.Tool.ANALYZE
        ):
            graph_analyze.hover(graphs, position.x, position.y)
            self._redraw_tool_layer(graphs)
            return
        if graphs is not None and position is not None and graph_tools.drawing_region(graphs):
            graph_tools.region_to(graphs, position.x, position.y)  # the rectangle follows
            self._redraw_tool_layer(graphs)
            return
        if self.touch() or self._tool_active or graphs is None or self._held is not None:
            return
        if position is None:
            return
        # The curve that a drag from here would take, by the rule every pointer uses: none
        # over a label or a point, which keep their own handles, or with dragging graphs off;
        # none over a zero or a maximum either, so a drag from one pans the plane
        target = graph_drag.target(graphs, position.x, position.y, "mouse")
        found = None
        if target is not None and target.kind == graph_pick.CURVE:
            found = (int(target.which), position.x, position.y)
        held = self._curve_hover
        if found is None and held is None:
            ft.context.disable_auto_update()
            return
        if (
            found is not None
            and held is not None
            and found[0] == held[0]
            and math.hypot(found[1] - held[1], found[2] - held[2]) < graph_actions.NEAR_PIXELS / 2
        ):
            ft.context.disable_auto_update()
            return
        self._curve_hover = found
        self._curve_drag = (
            graph_drag.MOVE if found is None else graph_drag.curve_drag(graphs, *found)
        )
        _, outer = self._handles(graphs)
        self._restack(graphs, outer)

    def _redraw_tool_layer(self, graphs: Graphs) -> None:
        """Send the plot's top layer alone (the Analyze Graph line and prompt): a whole drawing
        for each mouse move would resample every curve."""
        ft.context.disable_auto_update()
        drawing = self._drawing
        if drawing is None or not drawing.controls:
            return
        top = cast("cv.Canvas", drawing.controls[-1])
        viewport = Viewport(graphs.window, self._width, self._plot_height)
        layer = Layer("tool", graphs.tool_shapes(viewport))
        top.shapes = layer_shapes(layer, graph_colours(self.theme), self.text_scale())
        with contextlib.suppress(RuntimeError):  # not on a page (the tests' stand-in)
            top.update()

    def _on_plot(self, x: float, y: float) -> tuple[float, float] | None:
        """The keypad's pointer at (x, y) in the view's frame, on the plot's own frame (under the
        entry line); None off the plot."""
        x_plot, y_plot = x, y - self._plot_top
        if self._graphs is None or not (
            0 <= x_plot <= self._width and 0 <= y_plot <= self._plot_height
        ):
            return None
        return x_plot, y_plot

    def click_at(self, x: float, y: float, *, ctrl: bool = False) -> bool:
        """A click by the keypad's pointer at (x, y) in the view's frame. On the plot it is a
        tool's tap; with no tool on, a plain click selects what is under it, and a ctrl+click
        (or a held centre key) takes hold of it, or of the plane (run 9, R9-G1); a click while
        something is held lets it go (`graph_drag.grab`). On the entry line or the table it is
        left to the centre key's `select`."""
        graphs = self._graphs
        here = self._on_plot(x, y)
        if graphs is None:
            return False
        if here is None:
            if graphs.tools.grab is None:
                return False
            self._act("graphs", "release:")  # a click off the plot lets go too
            return True
        if graphs.tools.tool is not None:
            self._act("graphs", f"tap:{here[0]:.17g},{here[1]:.17g}")
        elif ctrl or graphs.tools.grab is not None:
            self._act("graphs", f"grab:{here[0]:.17g},{here[1]:.17g}")
        else:
            self._act("graphs", f"select:keypad,{here[0]:.17g},{here[1]:.17g}")
        return True

    def pointer_at(self, x: float, y: float, *, moved: bool = True) -> str:
        """The keypad's pointer is at (x, y) in the view's frame. If it `moved` there, what it
        holds goes with it, as with a mouse. Returns the arrow's shape: what a click and a move
        from here would do (a `graph_drag.hover` name), or "" for the plain arrow."""
        graphs = self._graphs
        if graphs is None:
            return ""
        here = self._on_plot(x, y)
        held = graphs.tools.grab
        if held is not None and held.by == "keypad":
            if here is not None and moved:
                self._act("graphs", f"move:{here[0]:.17g},{here[1]:.17g}")
            if held.target is not None and held.target[0] != graph_drag.PLANE:
                return graph_drag.GRAB  # a label, text or a point: a hand (R9-J1)
            if held.target is None:
                return self._curve_drag_of(held)
            return graph_drag.MOVE  # the plane
        if here is None or graphs.tools.tool is not None:
            return ""
        return graph_drag.hover(graphs, *here, "keypad")

    def _curve_drag_of(self, held: graph_tools.Grab) -> str:
        graphs = self._graphs
        if graphs is None or not 0 <= held.index < len(graphs.functions):
            return graph_drag.MOVE
        return graph_drag.curve_drag(graphs, held.index, *held.start)

    def _entry_opener(self) -> ft.Control:
        """The mark at the plot's lower left that brings the hidden entry line back (the
        device has one there too), for a finger with no Tab key in reach."""
        scale = self.scale()
        side = max(26 * scale, FINGER if self.touch() else 0.0)
        return ft.Container(
            ft.Semantics(
                # the screen's own text colour: the menu accent was pale on the screen (Simon,
                # 2026-12-05: "poor contrast")
                content=ft.Icon(
                    ft.Icons.KEYBOARD_DOUBLE_ARROW_RIGHT,
                    color=self.theme.screen_text,
                    size=18 * scale,
                ),
                label="Show the entry line",
                button=True,
            ),
            left=2,
            top=self._plot_height - side - 2,
            width=side,
            height=side,
            alignment=ft.Alignment.CENTER,
            tooltip="Show the entry line (tab)",
            on_click=lambda _: self._act("goto", ""),
        )

    def _new_viewer(self) -> ft.InteractiveViewer:
        """A viewer with no transform yet: one is made for each gesture, so that the full
        drawing and the reset of the transform reach the page in the same update."""
        # Numbered, so that it differs from the one it replaces. Flet takes a control that
        # equals the old one, field for field, as no change: the page then kept its viewer,
        # and the new drawing came out moved and scaled as the old one was left (the axes
        # stopping short of the edges after a drag: Simon, Pixel 6, 2026-11-30).
        self._viewers += 1
        return ft.InteractiveViewer(
            data=self._viewers,
            content=ft.Container(),
            min_scale=LIVE_MIN_SCALE,
            max_scale=LIVE_MAX_SCALE,
            boundary_margin=ft.Margin.all(float("inf")),
            # Every report: the last one before the fingers lift is where the full drawing
            # goes. Flet sends a report only when more than this many ms have passed since the
            # last, and sends none later for those it left out: at 16, and even at 0 for the
            # reports that arrive together in one frame, the last ones of a drag were lost and
            # the drawing jumped back on release (Pixel 6, 2026-11-30).
            interaction_update_interval=-1,
            # next to no glide after the fingers lift: the full drawing goes where they were
            # (a coefficient over 1 would speed the picture up instead)
            interaction_end_friction_coefficient=LIVE_FRICTION,
            scale_factor=_WHEEL_ZOOM_STEP,  # a wheel notch zooms as it always has
            on_interaction_start=self._live_start,
            on_interaction_update=self._live_update,
            on_interaction_end=self._live_end,
        )

    def _live_start(self, event: ft.ScaleStartEvent) -> None:
        ft.context.disable_auto_update()  # nothing the page shows changes: see `_live_update`
        if event.pointer_count == 0:
            self._live = None  # a wheel notch, which the viewer also shows: `_wheel` takes it
            return
        x, y = event.local_focal_point.x, event.local_focal_point.y
        self._live = [x, y, x, y, 1.0]
        self._finger_until = 0.0  # the pan or pinch has it now

    def _finger_down(self, _: ft.LongPressDownEvent) -> None:
        ft.context.disable_auto_update()  # nothing the page shows changes: see `_live_update`
        self._finger_until = time.monotonic() + TOUCH_HELD

    def _finger_off(self) -> None:
        """The finger moved too far for a long press, or lifted."""
        ft.context.disable_auto_update()  # nothing the page shows changes: see `_live_update`
        self._finger_until = time.monotonic() + TOUCH_GRACE

    def _wheel(self, event: ft.ScrollEvent) -> None:
        """A wheel notch zooms about the pointer. The viewer shows it at once where the pointer
        is over it (not over a handle), by the same amount; its own reports of a notch are
        thinned out and can be lost, so the notch is taken here, where every one arrives."""
        delta = event.scroll_delta.y
        if delta == 0:
            return
        self._moved = self._live_done = True
        factor = math.exp(delta / _WHEEL_ZOOM_STEP)
        self._gesture(0, 0, factor, event.local_position.x, event.local_position.y)

    def _live_update(self, event: ft.ScaleUpdateEvent) -> None:
        # Flet looks through the page for changes after every handler. That took about 14 ms
        # on a Pixel 6, for each of the 90 reports a second of a drag: the report that the
        # fingers had lifted waited behind them, half a second after a short drag and
        # longer after a long one, and the full drawing came that late (2026-11-30).
        ft.context.disable_auto_update()
        if self._live is None:
            return
        self._live[2], self._live[3] = event.local_focal_point.x, event.local_focal_point.y
        if math.isfinite(event.scale) and event.scale > 0:
            self._live[4] = event.scale

    def _live_end(self, event: ft.ScaleEndEvent) -> None:
        live, self._live = self._live, None
        if live is None:
            return
        x0, y0, x1, y1, scale = live
        scale = max(LIVE_MIN_SCALE, min(LIVE_MAX_SCALE, scale))
        velocity = event.velocity
        if scale == 1.0 and velocity is not None:
            # a pan let go while moving: the viewer glides on a little, by this much
            vx, vy = velocity.x, velocity.y
            if math.isfinite(vx) and math.isfinite(vy) and math.hypot(vx, vy) >= LIVE_FLING:
                x1, y1 = x1 + vx * LIVE_GLIDE, y1 + vy * LIVE_GLIDE
        if (x0, y0, scale) == (x1, y1, 1.0) and not self._moved:
            return
        # The viewer kept the point under the fingers under them, and scaled about it: the
        # same as a pan from the start point to the last one, then a zoom about the last one.
        # Sent also when nothing moved but an earlier gesture's drawing is still to come (it
        # waited for these fingers to lift).
        self._moved = self._live_done = True
        values = (x1 - x0, y1 - y0, 1 / scale, x1, y1)
        self._act("graphs_gesture", ",".join(format(value, ".17g") for value in values))

    @property
    def live(self) -> bool:
        """Fingers are down on the plot, and the page is moving it."""
        return self._live is not None

    @property
    def touched(self) -> bool:
        """A finger has just come down on the plot, and may be starting a pan: a new viewer
        now would not know of it, and the pan would do nothing."""
        return time.monotonic() < self._finger_until

    @property
    def moved(self) -> bool:
        """The page shows the plot moved or scaled; the next drawing puts it straight."""
        return self._moved

    def take_live_done(self) -> bool:
        """True once after a pan or pinch the page itself showed: the plot wants one full
        drawing now, not rough ones."""
        done, self._live_done = self._live_done, False
        return done

    def _keep_drawing(self, fresh: ft.Stack) -> ft.Stack:
        """The layers' canvases from last time with the new shapes, or `fresh` the first time."""
        kept = self._drawing
        if kept is None or len(kept.controls) != len(fresh.controls):
            self._drawing = fresh
            return fresh
        for old, new in zip(kept.controls, fresh.controls, strict=True):
            old_canvas, new_canvas = cast("cv.Canvas", old), cast("cv.Canvas", new)
            old_canvas.shapes = new_canvas.shapes
            old_canvas.width, old_canvas.height = new_canvas.width, new_canvas.height
        kept.width, kept.height = fresh.width, fresh.height
        return kept

    def _curve_labels(self, graphs: Graphs, colours: dict[str, str]) -> list[ft.Control]:
        labels: list[ft.Control] = []
        drawn: set[str] = set()
        for entry in graphs.functions:
            if not graphs.shown(entry) or not entry.latex or entry.name in graphs.hidden_labels:
                continue  # hidden: deleted from its own menu, or Label off in the graph's
            live = graphs.held_label(graphs.functions.index(entry))  # held: shown as it goes
            point = self._label_start(graphs, entry, (live and live[1]) or entry.compiled)
            if point is None:
                continue
            x, y = point
            colour = colours[graphs.colour(entry.name)]
            found_style = graphs.attributes.get(entry.name)
            style = found_style.label if found_style else graph_actions.DEFAULT_LABEL_STYLE
            latex = graph_actions.label_latex(entry, style, live[0] if live else None)
            size = _LABEL_SIZE * max(self.scale(), self.text_scale())
            key = (latex, colour, size)
            found = self._labels.get(entry.name)
            if found is not None and found[0] == key:
                label = found[1]  # the same typeset label, moved
            else:
                label = ft.Container(
                    ft.Markdown(
                        f"${latex_for_markdown(latex)}$",
                        extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                        fit_content=True,
                        latex_style=ft.TextStyle(size=size, color=colour),
                    )
                )
                self._labels[entry.name] = (key, label)
            # a sequence's label starts further right and has more signs in it, which are spaced out
            each = 0.75 if entry.kind == SEQUENCE else 0.55
            signs, up, tall = len(entry.expression) + 6, 1.6 * size, 1.7 * size
            if entry.kind == PARAMETRIC:  # a line for each part
                signs, up, tall = max(map(len, entry.texts)) + 8, 3.1 * size, 3.2 * size
            elif entry.kind in (SCATTER, CUSTOM):
                signs = sum(map(len, entry.texts)) + 3
            elif entry.kind == DIFFEQ:
                signs = 5
            if entry.name in self._label_anchors and self._label_anchors[entry.name][1]:
                up = -0.2 * size  # below its point
            across = max(60 * self.scale(), each * size * signs)
            label.left = max(
                _LABEL_MARGIN, min(x + 5 * self.scale(), self._width - across - _LABEL_MARGIN)
            )
            label.top = max(_LABEL_MARGIN, min(y - up, self._plot_height - tall))
            placed = graphs.label_places.get(entry.name)
            # dragged there; out of the window it goes back by its curve
            if placed is not None and live is None:
                px, py = graphs.window.to_screen(*placed, self._width, self._plot_height)
                if 0 <= px <= self._width - _LABEL_MARGIN and 0 <= py <= self._plot_height - 12:
                    label.left, label.top = px, py
            self._label_boxes[entry.name] = (label.left, label.top, across, tall)
            labels.append(label)
            drawn.add(entry.name)
        for name in set(self._labels) - drawn:  # hidden, deleted or another page's functions
            del self._labels[name]
            self._label_boxes.pop(name, None)
            self._label_anchors.pop(name, None)
        return labels

    # ---- handles ---------------------------------------------------------------------------
    #
    # The viewer takes every drag on the plot, to move the plane. What a drag moves instead (a
    # kept point, a piece of text, a curve label) has a transparent handle over it, above the
    # viewer, so a drag that starts there belongs to the handle. The handle only catches the
    # drag: it is sent on as a pointer's press, moves and release (`graph_drag`), the same
    # calls as a finger's hold and the keypad's pointer make.
    #
    # An axis has its handles inside the viewer, and they take only a drag along the axis. So
    # a drag across an axis is still a pan: over the viewer, the strip either side of an axis
    # took every drag that began on it, and a pan that began there did nothing (Pixel 6,
    # 2026-11-30). A drag along it goes to the handle because Flutter gives a one-way drag to
    # its detector after 18 px, before the viewer's pan at about 36. Inside the viewer the
    # handles also move with the plot while the page pans or pinches it.

    def _handle_boxes(self, graphs: Graphs) -> dict[tuple[str, str], _Box]:
        """Where each handle goes: (kind, which) to its box on the plot. A handle only catches
        a drag; which thing the drag then takes is `graph_pick`'s choice where it went down."""
        if graphs.tools.grab is not None:
            # A drag holds something: its handle stays where it is (a new one would end the
            # drag), and no other is wanted. The keypad's pointer holds it: drags pan.
            dragged = self._handle_controls.get(self._dragged) if self._dragged else None
            if dragged is None or self._dragged is None:
                return {}
            box = cast("_Box", (dragged.left, dragged.top, dragged.width, dragged.height))
            return {self._dragged: box}
        boxes: dict[tuple[str, str], _Box] = {}
        width, height = self._width, self._plot_height
        touch = self.touch()
        # With a tool on (a zoom, a trace, Analyze Graph), a drag on a label, text or a point
        # still moves it (Simon, 2026-12-05: "still can't move point labels?": the Analyze
        # Graph tool stays on after its result); the axes and curves are the tool's
        if graphs.show_axes and not self._tool_active:
            self._axis_boxes(graphs, boxes)
        anchors: dict[tuple[str, str], tuple[float, float]] = {}
        if not self._tool_active:
            self._curve_handle(graphs, boxes, anchors)
        reach = graph_pick.TOUCH if touch else graph_pick.MOUSE
        # The values at the ends of the axes and at their first ticks: a click picks one, and
        # a click on the picked one opens it to be typed over (`graph_axis`). Then the labels,
        # texts and points' labels, as `graph_pick` has them, in the order they are drawn
        for kind, which, box, anchor in graph_pick.boxes(graphs):
            if kind == graph_pick.AXIS_VALUE:
                if not self._tool_active:
                    boxes["axis_label", which] = _finger_sized(box) if touch else box
                continue
            if graph_pick.pinned(graphs, kind, which):
                continue  # a drag from it pans the plane; a click finds it all the same
            key = (_HANDLE[kind], which)
            boxes[key] = graph_pick.hit_box(box, reach)
            anchors[key] = anchor
        for index, sx, sy, movable in graph_pick.points(graphs):
            if not movable:
                continue  # a zero or a maximum stays where it is worked out
            radius = graph_pick.DOT + reach.point
            key = ("drag_point", str(index))
            boxes[key] = (sx - radius, sy - radius, 2 * radius, 2 * radius)
            anchors[key] = (sx, sy)
        self._anchors = anchors
        shown: dict[tuple[str, str], _Box] = {}
        for key, (x, y, w, h) in boxes.items():  # the part of each that is on the plot
            left, top = max(x, 0.0), max(y, 0.0)
            right, bottom = min(x + w, width), min(y + h, height)
            if right > left and bottom > top:
                shown[key] = (left, top, right - left, bottom - top)
        return shown

    def _axis_boxes(self, graphs: Graphs, boxes: dict[tuple[str, str], _Box]) -> None:
        """The axes' handles, either side of the origin (a drag along one rescales it). Each is
        cut round a worked-out point on its axis (a zero), where a drag pans the plane (Simon,
        2026-12-05, of a drag from a zero: "this resizes the axis"). The first piece out from the
        origin on each side keeps the name `x-`, `x+`, `y-` or `y+`; the next are `x+2` and on."""
        width, height = self._width, self._plot_height
        ox, oy = self._origin
        reach, gap = AXIS_REACH, AXIS_ORIGIN_GAP
        pick = graph_pick.MOUSE
        if self.touch():
            reach, gap, pick = TOUCH_AXIS_REACH, TOUCH_AXIS_GAP, graph_pick.TOUCH
        around = graph_pick.DOT + pick.point  # a drag that starts this near a point is on it
        fixed = [(sx, sy) for _, sx, sy, movable in graph_pick.points(graphs) if not movable]
        if 0 <= oy <= height:  # the x axis, either side of the origin
            holes = [sx for sx, sy in fixed if abs(sy - oy) <= reach + around]
            for name, low, high in (("x-", ox - gap, 0.0), ("x+", ox + gap, width)):
                for number, (a, b) in enumerate(_cut(low, high, holes, around), 1):
                    key = name if number == 1 else f"{name}{number}"
                    boxes["axis", key] = (min(a, b), oy - reach, abs(b - a), 2 * reach)
        if 0 <= ox <= width:
            holes = [sy for sx, sy in fixed if abs(sx - ox) <= reach + around]
            for name, low, high in (("y-", oy - gap, 0.0), ("y+", oy + gap, height)):
                for number, (a, b) in enumerate(_cut(low, high, holes, around), 1):
                    key = name if number == 1 else f"{name}{number}"
                    boxes["axis", key] = (ox - reach, min(a, b), 2 * reach, abs(b - a))

    def _curve_handle(
        self,
        graphs: Graphs,
        boxes: dict[tuple[str, str], _Box],
        anchors: dict[tuple[str, str], tuple[float, float]],
    ) -> None:
        """The handle on the curve under the mouse (`_curve_hover`). Added before the labels',
        texts' and points', so one of those over the curve keeps its own handle."""
        hover = self._curve_hover
        if hover is None or self.touch() or not 0 <= hover[0] < len(graphs.functions):
            return
        reach = graph_actions.NEAR_PIXELS
        index, x, y = hover
        boxes["drag_curve", str(index)] = (x - reach, y - reach, 2 * reach, 2 * reach)
        anchors["drag_curve", str(index)] = (x, y)

    def _handles(self, graphs: Graphs) -> tuple[list[ft.Control], list[ft.Control]]:
        """The handles as they are now: those that go inside the viewer (the axes'), then those
        that go over it. One being dragged keeps its control, so the drag goes on while the
        thing under it moves."""
        boxes = self._handle_boxes(graphs)
        for key in set(self._handle_controls) - set(boxes):
            del self._handle_controls[key]
        inner: list[ft.Control] = []
        outer: list[ft.Control] = []
        for key, (left, top, width, height) in boxes.items():
            handle = self._handle_controls.get(key)
            if handle is None:
                handle = self._new_handle(key)
                self._handle_controls[key] = handle
            handle.left, handle.top, handle.width, handle.height = left, top, width, height
            if key[0] == "drag_curve":
                handle.mouse_cursor = _CURVE_CURSORS.get(self._curve_drag, ft.MouseCursor.MOVE)
            (inner if key[0] in ("axis", "axis_label") else outer).append(handle)
        return inner, outer

    def _new_handle(self, key: tuple[str, str]) -> ft.GestureDetector:
        handle = ft.GestureDetector(
            content=ft.Container(bgcolor=HIT),
            drag_interval=16,
            # what a drag moves shows a move cursor; the axes are as the region under them
            mouse_cursor=_CURSORS.get(key[0], ft.MouseCursor.CONTEXT_MENU),
            exclude_from_semantics=True,
        )

        def start(event: ft.DragStartEvent) -> None:
            self._handle_start(key, event)

        handle.on_secondary_tap_down = lambda event: self._handle_context(key, event)
        if key[0] in ("axis", "axis_label"):
            # A finger held on a curve that runs along an axis (sin x) takes the curve
            def on_plot(position: ft.Offset | None) -> ft.Offset | None:
                control = self._handle_controls.get(key)
                if control is None or position is None:
                    return None
                left, top = cast("float", control.left), cast("float", control.top)
                return ft.Offset(left + position.x, top + position.y)

            handle.on_long_press_start = lambda event: self._long_press(
                cast("ft.LongPressStartEvent", _At(on_plot(event.local_position))), empty="axis"
            )
            handle.on_long_press_move_update = lambda event: self._hold_to(
                on_plot(event.local_position)
            )
            handle.on_long_press_end = lambda event: self._hold_end(event, empty="axis")
        else:
            handle.on_long_press_start = lambda event: self._handle_context(key, event)
        if key[0] == "axis_label":
            # Only a click: inside the viewer, so a drag that starts on it still pans
            handle.on_tap = lambda _: self._act("graphs", f"axis_tap:{key[1]}")
            return handle
        if key[0] != "axis":
            handle.on_pan_down = lambda event: self._handle_down(key, event)
            handle.on_pan_start = start
            handle.on_pan_update = self._handle_update
            handle.on_pan_end = self._handle_end
        elif key[1][0] == "x":
            handle.on_horizontal_drag_start = start
            handle.on_horizontal_drag_update = self._handle_update
            handle.on_horizontal_drag_end = self._handle_end
        else:
            handle.on_vertical_drag_start = start
            handle.on_vertical_drag_update = self._handle_update
            handle.on_vertical_drag_end = self._handle_end
        return handle

    def _handle_down(self, key: tuple[str, str], event: ft.DragDownEvent) -> None:
        """Where the pointer went down on a handle: a drag is known only once it has moved a
        little (18 px for a finger), and what it takes is what was under it at the start."""
        ft.context.disable_auto_update()  # see `_live_update`
        handle = self._handle_controls.get(key)
        if handle is not None:
            left, top = cast("float", handle.left), cast("float", handle.top)
            self._down = (left + event.local_position.x, top + event.local_position.y)

    def _handle_start(self, key: tuple[str, str], event: ft.DragStartEvent) -> None:
        """A drag starts on a handle. On an axis it rescales the axis; on anything else it is
        the pointer going down where it started (`graph_drag.press`, which takes what
        `graph_pick` finds there, not whichever handle is on top: Simon, 2026-12-05, "the wrong
        element gets selected for moving")."""
        ft.context.disable_auto_update()  # see `_live_update`
        handle = self._handle_controls.get(key)
        graphs = self._graphs
        down, self._down = self._down, None
        if handle is None or graphs is None:
            return
        at = (event.global_position.x, event.global_position.y)
        left, top = cast("float", handle.left), cast("float", handle.top)
        start = down or (left + event.local_position.x, top + event.local_position.y)
        if key[0] == "axis":  # where on the plot the pointer is
            here = (left + event.local_position.x, top + event.local_position.y)
            self._axis_at = here
        elif graph_drag.target(graphs, *start, self._by()) is None:
            # Nothing to take where it started (a worked-out point under a label's handle, a
            # finger's handle being larger than what it holds): the drag pans the plane
            key = (PAN, "")
            here = start
            self._axis_at = start
        else:
            here = start
            self._dragged = key
            self._act("graphs", f"press:{self._by()},{start[0]:.17g},{start[1]:.17g}")
        self._held = (key, here, at)

    def _by(self) -> str:
        return "touch" if self.touch() else "mouse"

    def _handle_update(self, event: ft.DragUpdateEvent) -> None:
        ft.context.disable_auto_update()  # see `_live_update`
        if self._held is None:
            return
        (kind, which), (x0, y0), (gx, gy) = self._held
        x = x0 + event.global_position.x - gx
        y = y0 + event.global_position.y - gy
        if kind == "axis":  # rescales that axis about the origin
            factor = axis_drag_factor(which[0], self._origin, self._axis_at, (x, y))
            self._axis_at = (x, y)
            self._gesture(0, 0, factor, *self._origin, axis=which[0])
        elif kind == PAN:  # moves the plane, step by step
            dx, dy = x - self._axis_at[0], y - self._axis_at[1]
            self._axis_at = (x, y)
            self._gesture(dx, dy, 1, x, y)
        else:  # what was taken follows the pointer (`graph_drag.move`)
            self._act("graphs", f"move:{x:.17g},{y:.17g}")

    def _handle_end(self, _: ft.DragEndEvent) -> None:
        ft.context.disable_auto_update()  # see `_live_update`
        held, self._held = self._held, None
        self._dragged = None
        if held is not None and held[0][0] not in ("axis", PAN):
            self._curve_hover = None
            self._act("graphs", "release:")  # one undo step; a curve is rewritten now

    # ---- a finger held still: a curve, or the menu -------------------------------------------

    def _long_press(self, event: ft.LongPressStartEvent, *, empty: str = "plot") -> None:
        """A long press on the plot. By touch on a curve (with no tool on, and dragging graphs
        on) it takes hold of the curve, which then follows the finger as a mouse drag would; if
        the finger lifts without moving, the menu opens then (Simon, 2026-12-05, TIN-G6).
        Anywhere else, and with a mouse, it opens the menu at once."""
        graphs, position = self._graphs, event.local_position
        if self.touch() and graphs is not None and position is not None and not self._tool_active:
            found = graph_drag.target(graphs, position.x, position.y, "hold")
            if found is not None and found.kind == graph_pick.CURVE:
                self._finger_until = 0.0  # a hold: no pan comes of it
                self._hold = (position.x, position.y)
                self._hold_moved = False
                self._act("graphs", f"press:hold,{position.x:.17g},{position.y:.17g}")
                return
        self._context(cast("ft.TapEvent", event), empty=empty)

    def _hold_move(self, event: ft.LongPressMoveUpdateEvent) -> None:
        self._hold_to(event.local_position)

    def _hold_to(self, position: ft.Offset | None) -> None:
        """The held finger moved: past `HOLD_SLOP` it drags the curve."""
        ft.context.disable_auto_update()  # see `_live_update`
        start = self._hold
        if start is None or position is None:
            return
        if not self._hold_moved:
            if math.hypot(position.x - start[0], position.y - start[1]) < HOLD_SLOP:
                return
            self._hold_moved = True
        self._act("graphs", f"move:{position.x:.17g},{position.y:.17g}")

    def _hold_end(self, _: object = None, *, empty: str = "plot") -> None:
        """The held finger lifted: the curve is let go where it was taken to, or, if it did not
        move, put back and its menu opened."""
        start, self._hold = self._hold, None
        if start is None:
            return
        if self._hold_moved:
            self._act("graphs", "release:")
            return
        self._act("graphs", "cancel:")
        self._context(cast("ft.TapEvent", _At(ft.Offset(*start))), empty=empty)

    def _label_start(
        self, graphs: Graphs, entry: FunctionEntry, function: Callable[[float], float] | None
    ) -> tuple[float, float] | None:
        """Where a graph's label goes: by a function's curve, or by the point of another graph
        that `graph_curves.label_anchor` picks. In a gesture it keeps to the point it had, as
        a relation's line is slow to follow again for every frame."""
        if function is not None:
            return self._label_point(function, graphs.window)
        if entry.kind == FUNCTION or not entry.drawn:
            return None
        kept = self._label_anchors.get(entry.name) if self.rough else None
        if kept is None:
            anchor = graph_curves.label_anchor(graphs, entry)
            if anchor is None:
                self._label_anchors.pop(entry.name, None)
                return None
            kept = anchor, graph_curves.label_below(graphs, entry, anchor)
        self._label_anchors[entry.name] = kept
        x, y = graphs.window.to_screen(*kept[0], self._width, self._plot_height)
        return (x, y) if 0 <= x <= self._width and 0 <= y <= self._plot_height else None

    def _label_point(
        self, function: Callable[[float], float], window: Window
    ) -> tuple[float, float] | None:
        fractions = (0.7, 0.6, 0.8, 0.5, 0.9, 0.4)
        for fraction in fractions:
            x = window.x_min + fraction * (window.x_max - window.x_min)
            try:
                value = function(x)
            except ArithmeticError, TypeError, ValueError:
                continue
            if not math.isfinite(value):
                continue
            point = window.to_screen(x, value, self._width, self._plot_height)
            if 0 <= point[1] <= self._plot_height:
                return point
        return None

    def _place(self, index: int, path: Sequence[tuple[int, int]], pos: int, extend: bool) -> None:
        self._act("extend" if extend else "place", f"{index}:{format_target(path, pos)}")

    def _tap(self, event: ft.TapEvent) -> None:
        """A tap on the plot is a zoom tool's point or a trace's x (touch first, FR-GRAPH-002)."""
        position = event.local_position
        self._finger_until = 0.0  # it lifted
        table = None if self._graphs is None else self._graphs.table
        focusing = table is not None and table.focused
        if focusing:
            self._act("graphs", "table_focus:graph")  # a tap on the plot gives it the keys
        if self._tool_active and position is not None:
            self._act("graphs", f"tap:{position.x:.17g},{position.y:.17g}")
        elif self._graphs is not None and self._graphs.axis_edit is not None:
            self._act("graphs", "axis_tap:")  # a click off the picked axis value lets it go
        elif position is not None and not focusing:
            # a plain click selects what is under it (pale), or drops the selection (R9-G1)
            self._act("graphs", f"select:{self._by()},{position.x:.17g},{position.y:.17g}")

    def _context(self, event: ft.TapEvent | ft.LongPressStartEvent, *, empty: str = "plot") -> None:
        """A right click or a long press on the plot that no handle took: the menu of the
        graph under it, or of empty space (`empty`)."""
        self._finger_until = 0.0  # a long press: no pan comes of it
        target, position = empty, event.local_position
        if self._graphs is not None and position is not None:
            reach = graph_pick.TOUCH if self.touch() else graph_pick.MOUSE
            found = graph_context.target_at(self._graphs, position.x, position.y, reach)
            target = empty if found == "plot" else found
        self._act("context_menu", graph_context.PREFIX + target)

    def _handle_context(
        self, key: tuple[str, str], event: ft.TapEvent | ft.LongPressStartEvent | None = None
    ) -> None:
        """A right click or a long press on a handle: the menu of what `graph_pick` finds there,
        as for a drag. On an axis's strip a graph under the pointer comes first: a curve that
        runs along an axis (sin x) would otherwise never get its own menu."""
        kind, which = key
        self._finger_until = 0.0  # a long press: no pan comes of it
        handle = self._handle_controls.get(key)
        position = None if event is None else event.local_position
        if handle is not None and position is not None:
            at = ft.Offset(
                cast("float", handle.left) + position.x, cast("float", handle.top) + position.y
            )
            empty = "axis" if kind in ("axis", "axis_label") else "plot"
            self._context(cast("ft.TapEvent", _At(at)), empty=empty)
            return
        target = {
            "axis": "axis",
            "axis_label": "axis",
            "drag_label": f"label:{which}",
            "drag_curve": f"graph:{self._curve_name(which)}",
            "drag_text": f"text:{which}",
            "drag_point": f"point:{which}",
            "drag_pointlabel": f"pointlabel:{which}",
        }[kind]
        self._act("context_menu", graph_context.PREFIX + target)

    def _curve_name(self, which: str) -> str:
        graphs = self._graphs
        index = int(which) if which.isdigit() else -1
        if graphs is None or not 0 <= index < len(graphs.functions):
            return ""
        return graphs.functions[index].name

    def _gesture(  # noqa: PLR0913
        self, dx: float, dy: float, factor: float, x: float, y: float, *, axis: str = ""
    ) -> None:
        if dx == 0 and dy == 0 and factor == 1:
            return
        values = (dx, dy, factor, x, y)
        argument = ",".join(format(value, ".17g") for value in values)
        self._act("graphs_gesture", f"{argument},{axis}" if axis else argument)

    def _act(self, action: Action, argument: str) -> None:
        self.on_action(action, argument)
