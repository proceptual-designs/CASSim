"""FR-GRAPH-002: Graphs pointer gestures and plot layout."""

import math
from collections.abc import Callable
from types import SimpleNamespace
from typing import cast

import flet as ft
import flet.canvas as cv
import pytest

from cassim.app.theme import DARK, THEMES, contrast
from cassim.core.session import Session
from cassim.device.editor import Kind
from cassim.device.keys import Action
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_drag,
    graph_pick,
    graph_tools,
)
from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
from cassim.devices.nspire.pages.graphs import FUNCTION_COLOURS, RELATION_HELP, Graphs
from cassim.devices.nspire.ui.graphs_view import (
    FINGER,
    LIVE_FRICTION,
    TOUCH_AXIS_REACH,
    GraphsView,
    graph_colours,
)
from cassim.graph.sampling import Window


def test_graph_rows_use_shared_entry_renderer_and_target_the_selected_function() -> None:
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    graphs.select_function(1)
    view.refresh(graphs, 600, 400)

    assert len(view.functions.controls) == 1
    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    area = row.controls[2]
    assert isinstance(area, ft.GestureDetector)
    container = area.content
    assert isinstance(container, ft.Container)
    field = container.content
    assert isinstance(field, ft.Row)
    entry = field.controls[0]
    assert isinstance(entry, ft.GestureDetector)
    assert entry.on_tap_up is not None  # a canvas line: the tap's place says where
    tap: Callable[..., object] = entry.on_tap_up
    tap(SimpleNamespace(local_position=SimpleNamespace(x=2.0, y=10.0)))
    assert actions == [("place", "1::0")]


def test_graph_controls_use_cassim_styles_and_menu_actions() -> None:
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    view.refresh(Graphs(Session()), 320, 300)
    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    assert isinstance(row.controls[0], ft.Checkbox)
    assert row.controls[0].fill_color == DARK.accent
    assert isinstance(row.controls[1], ft.Text)
    assert row.controls[1].color == DARK.screen_text
    history = row.controls[-1]
    assert isinstance(history, ft.TextButton)
    assert isinstance(history.content, ft.Semantics)
    assert history.content.label == "Graph function history"
    icon = history.content.content
    assert isinstance(icon, ft.Icon)
    assert icon.icon == ft.Icons.LIST
    assert icon.color == DARK.menu_accent
    assert history.on_click is not None
    click: Callable[..., object] = history.on_click
    click(None)
    assert actions == [("open_menu", "graphs_history")]


def test_only_the_selected_graph_expression_row_is_drawn() -> None:
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    graphs.submit(1, "2*x")
    graphs.select_function(1)

    view.refresh(graphs, 600, 400)

    assert len(view.functions.controls) == 1
    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    assert isinstance(row.controls[1], ft.Text)
    assert row.controls[1].value == "f2(x) ="


def test_tall_templates_expand_the_entry_without_clipping_the_plot() -> None:
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session())
    editor = graphs.functions[0].editing.editor
    editor.insert_template(Kind.MATRIX, (3, 1))  # three lines tall
    view.refresh(graphs, 320, 400)

    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    assert row.height is not None
    assert row.height > 56
    assert isinstance(view.plot.content, ft.Stack)
    assert view.plot.content.height == 400 - row.height


def test_plot_canvas_uses_the_space_below_the_controls() -> None:
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    view.refresh(Graphs(Session()), 320, 300)

    assert isinstance(view.plot.content, ft.Stack)
    assert view.plot.content.height == 248


def test_graph_labels_are_in_the_curve_colour() -> None:
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")

    view.refresh(graphs, 600, 400)

    assert isinstance(view.plot.content, ft.Stack)
    label = view._layer.controls[1]  # the drawing, then each label, inside the viewer
    assert isinstance(label, ft.Container)
    assert isinstance(label.content, ft.Markdown)
    assert label.content.latex_style is not None
    assert label.content.latex_style.color == DARK.graph_blue
    assert "mathbf{f1}" in label.content.value


def test_function_number_sets_the_label_colour_and_black_is_the_screen_text() -> None:
    """FR-GRAPH-001: f3 is TI's black, drawn in the theme's foreground colour."""
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session(), ("f1", "f2"))
    graphs.submit(0, "x")

    view.refresh(graphs, 600, 400)

    assert isinstance(view.plot.content, ft.Stack)
    label = view._layer.controls[1]  # the drawing, then each label, inside the viewer
    assert isinstance(label, ft.Container)
    assert isinstance(label.content, ft.Markdown)
    assert label.content.latex_style is not None
    assert label.content.latex_style.color == DARK.screen_text


@pytest.mark.parametrize("name", list(THEMES))
def test_graph_colours_read_well_on_the_screen_in_every_theme(name: str) -> None:
    """FR-GRAPH-001: TI's colour order as theme tokens, legible on the screen colour."""
    theme = THEMES[name]
    colours = graph_colours(theme)
    values = [colours[colour] for colour in FUNCTION_COLOURS]
    assert len(set(values)) == len(values)
    for value in values:
        assert contrast(value, theme.screen) >= 3


def _live(
    view: GraphsView,
    start: tuple[float, float],
    steps: list[tuple[tuple[float, float], float]],
    fingers: int = 1,
    velocity: tuple[float, float] = (0, 0),
) -> None:
    """A pan or pinch as the viewer reports it: where it starts, then each (focal point, scale
    since the start), then the end."""
    control = view._viewer
    at = ft.Offset(*start)
    view._live_start(
        ft.ScaleStartEvent(
            name="interaction_start",
            control=control,
            local_focal_point=at,
            global_focal_point=at,
            pointer_count=fingers,
        )
    )
    before = start
    for point, scale in steps:
        here = ft.Offset(*point)
        view._live_update(
            ft.ScaleUpdateEvent(
                name="interaction_update",
                control=control,
                local_focal_point=here,
                global_focal_point=here,
                focal_point_delta=ft.Offset(point[0] - before[0], point[1] - before[1]),
                pointer_count=fingers,
                horizontal_scale=scale,
                vertical_scale=scale,
                scale=scale,
                rotation=0,
            )
        )
        before = point
    view._live_end(
        ft.ScaleEndEvent(
            name="interaction_end", control=control, pointer_count=0, velocity=ft.Offset(*velocity)
        )
    )


def test_a_pinch_is_shown_by_the_page_and_sent_once_when_the_fingers_lift() -> None:
    """The viewer moves and scales the drawn plot itself while the fingers are down, so nothing
    is sent then. On release the whole gesture goes as one: a pan from where it started to the
    last focal point, then a zoom about that point, drawn in full on a fresh viewer."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    _live(view, (30, 25), [((36, 30), 1.4), ((42, 45), 2.0)], fingers=2)
    assert actions == [("graphs_gesture", "12,20,0.5,42,45")]
    assert view.moved  # the next drawing comes on a fresh viewer, with no transform
    assert view.take_live_done()  # it wants one full drawing, not rough ones
    assert not view.take_live_done()


def test_a_gesture_that_goes_nowhere_sends_nothing() -> None:
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    viewer = view._viewer
    _live(view, (30, 25), [((30, 25), 1.0)])
    assert actions == []
    assert view._viewer is viewer


def test_wheel_zoom_uses_the_pointer_as_its_anchor() -> None:
    """A notch is taken from the detector round the plot, which gets every one (also over a
    handle, where the viewer is not reached). The viewer shows the same notch itself, by the
    same amount; its own report of it, which can be lost, is not counted as well."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    assert view._viewer.scale_factor == 600  # the viewer shows a notch as the window takes it
    viewer = view._viewer
    point = ft.Offset(30, 25)
    view._wheel(
        ft.ScrollEvent(
            name="scroll",
            control=view._plot_gestures,
            local_position=point,
            global_position=point,
            scroll_delta=ft.Offset(0, 120),
        )
    )
    assert actions == [("graphs_gesture", "0,0,1.2214027581601699,30,25")]
    assert view._viewer is viewer
    assert view.moved  # the full drawing comes on a fresh viewer, with no transform
    assert view.take_live_done()
    actions.clear()
    _live(view, (30, 25), [((30, 25), 1 / 1.2214)], fingers=0)  # the viewer's report of a notch
    assert actions == []


def test_next_to_no_glide_after_a_flick() -> None:
    """The full drawing goes where the fingers lifted, so the picture must not glide on. In
    Flutter's friction formula a coefficient over 1 speeds the picture up; it has to be tiny."""
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    assert 0 < view._viewer.interaction_end_friction_coefficient < 1e-9


def test_a_tap_on_the_plot_goes_to_the_active_tool_only() -> None:
    """FR-GRAPH-002: Zoom - Box, In, Out and Trace take a tap as their point (touch first);
    with no tool on a tap selects what is under it (R9-G1)."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    view.refresh(graphs, 600, 400)
    tap = ft.TapEvent(name="tap_up", control=view._plot_gestures, local_position=ft.Offset(30, 25))
    view._tap(tap)
    assert actions == [("graphs", "select:mouse,30,25")]
    actions.clear()
    graphs.tools.tool = graph_tools.Tool.ZOOM_IN
    view.refresh(graphs, 600, 400)
    view._tap(tap)
    assert actions == [("graphs", "tap:30,25")]


def _handle_at(view: GraphsView, x: float, y: float) -> tuple[str, str] | None:
    """The handle a drag starting at (x, y) on the plot takes: the topmost one there."""
    found = None
    for key, handle in view._handle_controls.items():
        left, top = cast("float", handle.left), cast("float", handle.top)
        width, height = cast("float", handle.width), cast("float", handle.height)
        if left <= x <= left + width and top <= y <= top + height:
            found = key
    return found


def _drag(view: GraphsView, start: tuple[float, float], to: tuple[float, float]) -> None:
    """A one-finger drag: its handle takes it if it starts on one, else the viewer does."""
    key = _handle_at(view, *start)
    if key is None:
        _live(view, start, [(to, 1.0)])
        return
    handle = view._handle_controls[key]
    left, top = cast("float", handle.left), cast("float", handle.top)
    page = (100.0, 300.0)  # where the plot is on the page: handles work from page positions
    view._handle_start(
        key,
        cast(
            "ft.DragStartEvent",
            SimpleNamespace(
                local_position=ft.Offset(start[0] - left, start[1] - top),
                global_position=ft.Offset(start[0] + page[0], start[1] + page[1]),
            ),
        ),
    )
    view._handle_update(
        cast(
            "ft.DragUpdateEvent",
            SimpleNamespace(global_position=ft.Offset(to[0] + page[0], to[1] + page[1])),
        )
    )
    view._handle_end(cast("ft.DragEndEvent", SimpleNamespace()))


def _drawn(expression: str) -> tuple[GraphsView, Graphs, list[tuple[Action, str]]]:
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, expression)
    graphs.set_window(Window(-10, 10, -10, 10))
    view.refresh(graphs, 400, 440)
    return view, graphs, actions


def test_a_drag_that_starts_on_a_curve_moves_the_plane_not_the_curve() -> None:
    """The device translates a function whose curve is dragged (R7-B2). CASSim does not (Simon,
    2026-11-29): on a phone a pan that happened to start on a curve rewrote the function."""
    view, graphs, actions = _drawn("x^2")
    height = view._plot_height
    on_curve = graphs.window.to_screen(3, 9, 400, height)
    _drag(view, on_curve, (on_curve[0] + 20, on_curve[1] + 10))
    assert actions == [
        ("graphs_gesture", f"20,10,1,{on_curve[0] + 20:.17g},{on_curve[1] + 10:.17g}")
    ]
    assert graphs.functions[0].expression == "x^2"


def _moved(graphs: Graphs, actions: list[tuple[Action, str]]) -> tuple[str, tuple[float, float]]:
    """The one drag sent (FR-GRAPH-008: a press, a move and a release, as every pointer sends),
    done on the page: what it held, and where that thing's anchor was taken on the plot."""
    assert [action for action, _ in actions] == ["graphs"] * 3
    press, move, release = (argument for _, argument in actions)
    assert press.startswith("press:")
    assert move.startswith("move:")
    assert release == "release:"
    graph_tools.perform(graphs, press)
    graph_tools.perform(graphs, move)
    held = graphs.tools.grab
    assert held is not None
    assert held.target is not None
    graph_tools.perform(graphs, release)
    assert graphs.tools.grab is None
    return f"drag_{held.target[0]}:{held.target[1]}", held.at


def test_a_drag_on_a_label_or_a_kept_point_moves_it() -> None:
    view, graphs, actions = _drawn("x^2")
    left, top = view._label_boxes["f1"][:2]
    _drag(view, (left + 5, top + 4), (left + 45, top + 34))
    assert _moved(graphs, actions) == ("drag_label:f1", pytest.approx((left + 40, top + 30)))
    actions.clear()
    graphs.objects.append(AnalysisObject("point", ("f1",), (1.0,)))
    view.refresh(graphs, 400, 440)  # the point gets its handle
    point = graphs.window.to_screen(1, 1, 400, view._plot_height)
    _drag(view, (point[0] + 3, point[1] - 2), (point[0] + 23, point[1] - 2))
    assert _moved(graphs, actions) == ("drag_point:0", pytest.approx((point[0] + 20, point[1])))


def test_a_drag_on_an_axis_rescales_about_the_origin() -> None:
    """A drag along an axis rescales that axis about the origin, and only that one (Simon,
    2026-11-30: a pinch or the menu zooms both); the handles leave a gap round the origin,
    where a drag moves the plane."""
    view, _, actions = _drawn("x^2")
    ox, oy = view._origin
    _drag(view, (ox + 100, oy + 2), (ox + 50, oy + 2))  # halfway in along the x axis
    assert actions == [("graphs_gesture", f"0,0,2,{ox:.17g},{oy:.17g},x")]
    assert _handle_at(view, ox + 4, oy) is None


def test_a_tool_has_the_axes_and_curves_but_labels_still_move() -> None:
    """With a zoom tool, a trace or Analyze Graph on, a drag on an axis or a curve moves the
    plane; a label, text or a point's label keeps its handle (Simon, 2026-12-05: "still can't
    move point labels?": Analyze Graph stays on after its result)."""
    view, graphs, _ = _drawn("x^2")
    graphs.objects.append(AnalysisObject("minimum", ("f1",), (-1.0, 1.0)))
    graphs.tools.tool = graph_tools.Tool.ANALYZE
    graphs.tools.analysis = "minimum"
    view.refresh(graphs, 400, 440)
    assert {kind for kind, _ in view._handle_controls} == {"drag_label", "drag_pointlabel"}


def test_a_handle_being_dragged_keeps_its_control() -> None:
    """A redraw moves the handle with its label; a new control would end the drag."""
    view, graphs, _ = _drawn("x^2")
    handle = view._handle_controls["drag_label", "f1"]
    graphs.label_places["f1"] = (-5.0, 5.0)
    view.draw_plot(graphs)
    assert view._handle_controls["drag_label", "f1"] is handle
    box = graph_pick.hit_box(view._label_boxes["f1"], graph_pick.MOUSE)
    assert (handle.left, handle.top) == pytest.approx(box[:2])


def test_a_placed_label_is_drawn_there_and_goes_back_when_out_of_the_window() -> None:
    view, graphs, _ = _drawn("x^2")
    graphs.label_places["f1"] = (-5.0, 5.0)
    view.refresh(graphs, 400, 440)
    label = view._labels["f1"][1]
    assert (label.left, label.top) == graphs.window.to_screen(-5, 5, 400, view._plot_height)
    graphs.set_window(Window(0, 10, -10, 10))  # the place is now off the left edge
    view.refresh(graphs, 400, 440)
    assert cast("float", label.left) > 0


def test_a_handle_cut_by_the_edge_still_holds_its_thing_where_it_is() -> None:
    """A kept point 5 px from the left edge: its handle is cut to the plot, but a drag starts
    from where the point is, so the point does not jump (the review of PR 7)."""
    view, graphs, actions = _drawn("x^2")
    x_at_5px = graphs.window.x_min + 5 * 20 / 400
    graphs.objects.append(AnalysisObject("point", ("f1",), (x_at_5px,)))
    graphs.set_window(Window(-10, 10, 0, 200))  # so the point is on the plot, near the left
    view.refresh(graphs, 400, 440)
    left, top, _, _ = (cast("float", v) for v in _box(view._handle_controls["drag_point", "0"]))
    assert left == 0  # cut at the edge
    _drag(view, (3, top + 4), (23, top + 4))  # 20 px right
    what, (x, _) = _moved(graphs, actions)
    assert what == "drag_point:0"
    assert x == pytest.approx(25)


def _box(handle: ft.GestureDetector) -> tuple[object, object, object, object]:
    return handle.left, handle.top, handle.width, handle.height


def test_a_text_handle_is_as_long_as_its_text() -> None:
    view, graphs, _ = _drawn("x^2")
    graphs.texts.append(graph_actions.TextObject(-8.0, 5.0, "maximum turning point of f1"))
    graphs.texts.append(graph_actions.TextObject(-8.0, -5.0, "a"))
    view.refresh(graphs, 400, 440)
    long, short = (view._handle_controls["drag_text", key] for key in ("0", "1"))
    assert cast("float", long.width) > 200
    assert cast("float", short.width) == graph_pick.MOUSE.least + 2 * graph_pick.MOUSE.box


def test_the_drawing_after_a_gesture_is_on_a_viewer_the_page_takes_as_new() -> None:
    """Flet takes a control equal to the one it replaces, field for field, as no change: the
    page kept its viewer and showed the new drawing moved as the old one was left (the axes
    stopped short of the edges after a drag, and the plot jumped: Pixel 6, 2026-11-30)."""
    view, graphs, _ = _drawn("x^2")
    viewer = view._viewer
    _live(view, (30, 25), [((60, 45), 1.0)])
    view.draw_plot(graphs)
    assert view._viewer is not viewer
    assert view._viewer != viewer  # not equal either, or Flet would keep the old one
    assert view._isolated.content is view._viewer
    assert not view.moved


def test_every_report_of_a_gesture_is_asked_for() -> None:
    """Flet sends a report only when more than the interval has passed since the last, and
    none later for those left out: the last ones of a drag were lost, and the drawing went
    to where the finger had been a frame or two before it lifted."""
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    assert view._viewer.interaction_update_interval < 0


def test_a_pan_let_go_while_moving_counts_the_viewers_glide() -> None:
    """Flutter glides on by the speed over -ln(friction) once the finger lifts, when the speed
    is 50 px a second or more; the drawing goes where the picture comes to rest."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    speed = 10 * math.log(1 / LIVE_FRICTION)  # glides 10 px
    _live(view, (30, 25), [((60, 25), 1.0)], velocity=(speed, 0))
    dx, dy, factor, x, _ = (float(v) for v in actions[0][1].split(","))
    assert (dx, dy, factor, x) == pytest.approx((40, 0, 1, 70))
    actions.clear()
    _live(view, (30, 25), [((60, 25), 1.0)], velocity=(40, 0))  # too slow to glide
    assert actions == [("graphs_gesture", "30,0,1,60,25")]


def test_a_drawing_does_not_replace_the_viewer_under_the_fingers() -> None:
    """A second drag begun before the first one's drawing arrives keeps its viewer: a new one
    would end the drag. When it ends, even where it began, the drawing is asked for again."""
    view, graphs, actions = _drawn("x^2")
    viewer = view._viewer
    _live(view, (30, 25), [((60, 45), 1.0)])
    at = ft.Offset(80, 80)
    view._live_start(
        ft.ScaleStartEvent(
            name="interaction_start",
            control=viewer,
            local_focal_point=at,
            global_focal_point=at,
            pointer_count=1,
        )
    )
    assert view.live
    view.draw_plot(graphs)
    assert view._viewer is viewer
    assert view.moved
    actions.clear()
    view._live_end(
        ft.ScaleEndEvent(
            name="interaction_end", control=viewer, pointer_count=0, velocity=ft.Offset(0, 0)
        )
    )
    assert actions == [("graphs_gesture", "0,0,1,80,80")]
    view.draw_plot(graphs)
    assert view._viewer is not viewer


def test_handles_are_finger_sized_on_a_touch_screen() -> None:
    """By touch the 12 px strip along an axis was missed more often than not (Pixel 6)."""
    view, graphs, _ = _drawn("x^2")
    graphs.texts.append(graph_actions.TextObject(-8.0, 5.0, "a"))
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    view.refresh(graphs, 400, 440)
    by_mouse = {key: _box(handle) for key, handle in view._handle_controls.items()}
    assert by_mouse["axis", "x+"][3] == 12
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    by_touch = {key: _box(handle) for key, handle in view._handle_controls.items()}
    assert by_touch["axis", "x+"][3] == 2 * TOUCH_AXIS_REACH
    assert by_touch["axis", "y+"][2] == 2 * TOUCH_AXIS_REACH
    for key in (("drag_label", "f1"), ("drag_text", "0"), ("drag_point", "0")):
        assert cast("float", by_touch[key][2]) >= FINGER
        assert cast("float", by_touch[key][3]) >= FINGER
        assert cast("float", by_mouse[key][3]) < FINGER


def _text_sizes(view: GraphsView) -> set[float]:
    assert view._drawing is not None
    return {
        cast("float", cast("ft.TextStyle", shape.style).size)
        for layer in view._drawing.controls
        for shape in cast("cv.Canvas", layer).shapes
        if isinstance(shape, cv.Text)
    }


def test_the_plots_text_is_drawn_larger_when_asked() -> None:
    """Tick labels are 10 px in the scene: too small to read on a phone."""
    view, graphs, _ = _drawn("x^2")
    assert min(_text_sizes(view)) == 10
    view.text_scale = lambda: 1.5
    view.refresh(graphs, 400, 440)
    assert min(_text_sizes(view)) == 15
    label = view._labels["f1"][1]
    style = cast("ft.Markdown", label.content).latex_style
    assert style is not None
    assert style.size == 14 * 1.5


def test_a_hidden_entry_line_leaves_its_room_to_the_plot_and_a_mark_to_bring_it_back() -> None:
    view, graphs, actions = _drawn("x^2")
    with_line = view._plot_height
    assert view.functions.controls
    graphs.entry_shown = False
    view.refresh(graphs, 400, 440)
    assert view.functions.controls == []
    assert view._plot_height == 440 > with_line
    opener = view._stack.controls[-1]
    assert isinstance(opener, ft.Container)
    assert opener.on_click is not None
    cast("Callable[[object], None]", opener.on_click)(None)
    assert actions == [("goto", "")]
    graphs.functions[0].error = "Could not plot"  # an error still shows the line
    view.refresh(graphs, 400, 440)
    assert view.functions.controls


def test_an_axis_takes_only_a_drag_along_it() -> None:
    """The strip either side of an axis took every drag that began on it, so a pan that began
    there did nothing (Pixel 6, 2026-11-30). An axis's handles are inside the viewer and take
    a drag one way; the others are over the viewer and take any drag."""
    view, graphs, _ = _drawn("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    handles = view._handle_controls
    inside, over = view._layer.controls, view._stack.controls
    for key in (("axis", "x-"), ("axis", "x+")):
        handle = handles[key]
        assert any(control is handle for control in inside)
        assert not any(control is handle for control in over)
        assert handle.on_horizontal_drag_start is not None
        assert handle.on_pan_start is None
        assert handle.on_vertical_drag_start is None
    for key in (("axis", "y-"), ("axis", "y+")):
        handle = handles[key]
        assert any(control is handle for control in inside)
        assert handle.on_vertical_drag_start is not None
        assert handle.on_pan_start is None
        assert handle.on_horizontal_drag_start is None
    for key in (("drag_label", "f1"), ("drag_point", "0")):
        handle = handles[key]
        assert any(control is handle for control in over)
        assert not any(control is handle for control in inside)
        assert handle.on_pan_start is not None


def test_a_finger_just_down_on_the_plot_counts_until_it_lifts_or_pans(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Before a pan is a pan the page tells only of a possible long press."""
    clock = [100.0]
    monkeypatch.setattr("cassim.devices.nspire.ui.graphs_view.time.monotonic", lambda: clock[0])
    view, _, _ = _drawn("x^2")
    down = cast("ft.LongPressDownEvent", SimpleNamespace())
    gestures = view._plot_gestures
    assert gestures.on_long_press_down == view._finger_down
    assert gestures.on_long_press_cancel == view._finger_off
    assert not view.touched
    view._finger_down(down)
    assert view.touched
    clock[0] += 1.0  # by now it would be a long press
    assert not view.touched
    view._finger_down(down)
    view._finger_off()  # it moved 18 px, or lifted: a pan would start within the grace
    assert view.touched
    clock[0] += 0.5
    assert not view.touched
    view._finger_down(down)
    view._tap(cast("ft.TapEvent", SimpleNamespace(local_position=None)))  # it lifted
    assert not view.touched
    view._finger_down(down)
    view._live_start(
        cast(
            "ft.ScaleStartEvent",
            SimpleNamespace(pointer_count=1, local_focal_point=ft.Offset(10, 10)),
        )
    )
    assert not view.touched  # the pan has it
    assert view.live


def test_the_viewer_is_kept_while_an_axis_is_dragged() -> None:
    """An axis's handle is inside the viewer: a new viewer would end the drag."""
    view, graphs, _ = _drawn("x^2")
    view.refresh(graphs, 400, 440)
    viewer = view._viewer
    view._moved = True
    view._held = (("axis", "x+"), (300.0, 200.0), (0.0, 0.0))
    view.draw_plot(graphs)
    assert view._viewer is viewer
    view._held = None
    view.draw_plot(graphs)
    assert view._viewer is not viewer


def test_a_points_label_is_dragged_by_itself() -> None:
    """A finger on a point's label took the point, which slid along its curve, and the label
    could not be moved off what it covered (Simon, Pixel 6, 2026-11-30)."""
    view, graphs, actions = _drawn("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    ((_, (px, py), (left, top), _),) = graph_analyze.point_labels(
        graphs, graph_pick.viewport(graphs)
    )
    assert math.hypot(left + 6 - px, top + 6 - py) < graph_pick.TOUCH.point  # in the point's reach
    actions.clear()
    _drag(view, (left + 6, top + 6), (left + 46, top - 24))
    assert _moved(graphs, actions) == ("drag_pointlabel:0", pytest.approx((left + 40, top - 30)))
    graph_tools.perform(graphs, f"drag_pointlabel:0,{left + 40},{top - 30}")
    assert graphs.objects[0].bounds == (2.0,)  # the point has not moved

    def offset() -> tuple[float, float]:
        ((_, (px, py), (lx, ly), _),) = graph_analyze.point_labels(
            graphs, graph_pick.viewport(graphs)
        )
        return lx - px, ly - py

    assert offset() == pytest.approx((44.0, -28.0))
    assert AnalysisObject.load(graphs.objects[0].dump()) == graphs.objects[0]  # kept with the page
    graph_actions.move_point(graphs, 0, 300.0, 0)  # the point slides: its label goes with it
    assert offset() == pytest.approx((44.0, -28.0))


def test_a_dragged_curve_label_stays_on_the_plot() -> None:
    """Dragged past an edge it jumped back beside its curve."""
    _, graphs, _ = _drawn("x^2")
    width, height = graphs.viewport_size
    graph_actions.place_label(graphs, "f1", width + 50, -30)
    x, y = graphs.window.to_screen(*graphs.label_places["f1"], width, height)
    assert 0 <= x <= width - graph_actions.LABEL_EDGE[0]
    assert y == pytest.approx(0)


def test_a_right_click_or_long_press_names_what_is_under_it() -> None:
    """FR-GRAPH-002: the context menu is for the thing clicked, as on the device."""
    view, graphs, actions = _drawn("x^2")
    graphs.objects.append(AnalysisObject("point", ("f1",), (2.0,)))
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    ox, oy = view._origin
    actions.clear()
    view._context(cast("ft.TapEvent", SimpleNamespace(local_position=ft.Offset(ox, oy))))
    view._context(cast("ft.TapEvent", SimpleNamespace(local_position=ft.Offset(30, 30))))
    for key in (
        ("axis", "x+"),
        ("drag_label", "f1"),
        ("drag_point", "0"),
        ("drag_pointlabel", "0"),
    ):
        handle = view._handle_controls[key]
        assert handle.on_secondary_tap_down is not None
        assert handle.on_long_press_start is not None
        view._handle_context(key)
    assert actions == [
        ("context_menu", "graphs_context_graph:f1"),  # the curve passes through the origin
        ("context_menu", "graphs_context_plot"),
        ("context_menu", "graphs_context_axis"),
        ("context_menu", "graphs_context_label:f1"),
        ("context_menu", "graphs_context_point:0"),
        ("context_menu", "graphs_context_pointlabel:0"),
    ]


def test_on_an_axis_a_graph_under_the_pointer_gets_the_menu() -> None:
    """A curve that runs along an axis (sin x) is inside the axis's strip."""
    view, graphs, actions = _drawn("sin(x)")
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    handle = view._handle_controls["axis", "x+"]
    left, top = cast("float", handle.left), cast("float", handle.top)
    x = left + 40
    gx = graphs.window.x_min + x * (graphs.window.x_max - graphs.window.x_min) / view._width
    _, on_curve = graphs.window.to_screen(gx, math.sin(gx), view._width, view._plot_height)
    actions.clear()
    view._handle_context(
        ("axis", "x+"),
        cast("ft.TapEvent", SimpleNamespace(local_position=ft.Offset(40, on_curve - top))),
    )
    view._handle_context(("axis", "y+"), None)
    assert actions == [
        ("context_menu", "graphs_context_graph:f1"),
        ("context_menu", "graphs_context_axis"),
    ]


def test_the_axis_values_have_click_targets_inside_the_viewer() -> None:
    """A click on an end value or a first tick's value picks it; a drag from it still pans."""
    view, graphs, actions = _drawn("x^2")
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    for name in ("xmin", "xmax", "ymin", "ymax", "xscale", "yscale"):
        handle = view._handle_controls["axis_label", name]
        assert any(control is handle for control in view._layer.controls)
        assert handle.on_pan_start is None
        assert handle.on_horizontal_drag_start is None
        assert cast("float", handle.height) >= FINGER or name in ("ymin", "ymax")  # cut at an edge
    actions.clear()
    tap = view._handle_controls["axis_label", "xmax"].on_tap
    assert tap is not None
    cast("Callable[[object], None]", tap)(None)
    assert actions == [("graphs", "axis_tap:xmax")]
    graphs.show_end_values = False
    view.refresh(graphs, 400, 440)
    assert ("axis_label", "xmax") not in view._handle_controls
    assert ("axis_label", "xscale") in view._handle_controls


def _hover(view: GraphsView, x: float, y: float) -> None:
    view._hover(cast("ft.HoverEvent", SimpleNamespace(local_position=ft.Offset(x, y))))


def test_with_a_mouse_a_drag_that_starts_on_a_curve_rewrites_it() -> None:
    """FR-GRAPH-008 (R8-B3): the mouse over a curve gives it a handle there; a drag from it
    presses there, moves, and lets go, as every pointer does (`graph_drag`); the curve is drawn
    where it will go meanwhile and rewritten when it is let go, as one undo step."""
    view, graphs, actions = _drawn("x^2")
    on_curve = graphs.window.to_screen(3, 9, 400, view._plot_height)
    _hover(view, *on_curve)
    assert _handle_at(view, *on_curve) == ("drag_curve", "0")
    _drag(view, on_curve, (on_curve[0] + 20, on_curve[1] + 10))
    press, move, release = (argument for _, argument in actions)
    assert press == f"press:mouse,{on_curve[0]:.17g},{on_curve[1]:.17g}"
    assert [float(v) for v in move.removeprefix("move:").split(",")] == pytest.approx(
        [on_curve[0] + 20, on_curve[1] + 10]
    )
    assert release == "release:"
    before = view._labels["f1"][1].content
    assert isinstance(before, ft.Markdown)
    graph_tools.perform(graphs, press)
    graph_tools.perform(graphs, move)
    view.refresh(graphs, 400, 440)
    label = view._labels["f1"][1]  # its own label shows the new function as it goes (R9-G2)
    assert isinstance(label.content, ft.Markdown)
    assert label.content.value != before.value
    assert graph_drag.held_text(graphs, 0) is not None
    assert graphs.functions[0].expression == "x^2"  # not yet
    graph_tools.perform(graphs, release)
    assert graphs.functions[0].expression != "x^2"
    assert graphs.undo()
    assert graphs.functions[0].expression in ("x^2", "x^(2)")


def test_by_touch_a_curve_gets_no_handle() -> None:
    """Simon, 2026-11-29: on a touch screen a pan that began on a curve rewrote it."""
    view, graphs, _ = _drawn("x^2")
    view.touch = lambda: True
    on_curve = graphs.window.to_screen(3, 9, 400, view._plot_height)
    _hover(view, *on_curve)
    view.draw_plot(graphs)
    assert _handle_at(view, *on_curve) != ("drag_curve", "0")


def test_a_label_follows_its_label_style() -> None:
    """R8-B2: the full `f1(x)=…` from the start; Attributes' label style 1 is `f1` alone."""
    view, graphs, _ = _drawn("x^2")
    label = view._labels["f1"][1]
    assert isinstance(label.content, ft.Markdown)
    assert "(x)=" in label.content.value
    graphs.attributes["f1"] = graph_actions.Attributes(label=1)
    view.refresh(graphs, 400, 440)
    label = view._labels["f1"][1]
    assert isinstance(label.content, ft.Markdown)
    assert "(x)" not in label.content.value


def test_a_drag_from_an_axis_end_value_does_not_rescale() -> None:
    """R8-B1: a drag that starts on the number at an axis's end leaves the scale alone (its
    handle takes clicks only, so the drag goes to the plane)."""
    view, _, _ = _drawn("x^2")
    key = next(key for key in view._handle_controls if key[0] == "axis_label")
    handle = view._handle_controls[key]
    assert handle.on_horizontal_drag_update is None
    assert handle.on_vertical_drag_update is None
    assert handle.on_pan_update is None


def test_a_keypad_pointer_click_on_the_plot_grabs_or_taps() -> None:
    """FR-GRAPH-008, R9-G1: a click by the keypad's pointer on the plot, in the view's frame,
    selects with no tool on, a ctrl+click (or a held centre key) takes hold, and with a tool on
    it is the tool's tap; the entry line above the plot is left to the centre key's select."""
    view, graphs, actions = _drawn("x^2")
    top = view._plot_top
    assert top > 0  # the entry line is above the plot
    assert view.click_at(100, top + 50)
    assert actions[-1] == ("graphs", "select:keypad,100,50")
    assert view.click_at(100, top + 50, ctrl=True)
    assert actions[-1] == ("graphs", "grab:100,50")
    assert not view.click_at(100, top / 2)
    graphs.tools.tool = graph_tools.Tool.ZOOM_IN
    view.refresh(graphs, 400, 440)
    assert view.click_at(100, top + 50)
    assert actions[-1] == ("graphs", "tap:100,50")


def test_with_analyze_graph_on_the_line_follows_the_mouse() -> None:
    """FR-GRAPH-003 (Simon, 2026-12-05): the dotted line follows the mouse and only the top
    layer is sent again; by touch there is no hover."""
    view, graphs, actions = _drawn("x^2")
    state = graphs.tools
    graph_analyze.start(graphs, "zero")
    view.refresh(graphs, 400, 440)
    _hover(view, 123, 40)
    assert state.pointer == (123, 40)
    drawing = view._drawing
    assert drawing is not None
    top = cast("cv.Canvas", drawing.controls[-1])
    lines = [shape for shape in top.shapes if isinstance(shape, cv.Path)]  # dotted
    xs = {
        element.x
        for shape in lines
        for element in shape.elements
        if isinstance(element, (cv.Path.MoveTo, cv.Path.LineTo))
    }
    assert 123 in xs
    assert not actions  # nothing goes through the app for a mouse move
    view.touch = lambda: True
    _hover(view, 200, 40)
    assert state.pointer == (123, 40)


def _region_box(view: GraphsView) -> tuple[float, float, float, float] | None:
    drawing = view._drawing
    assert drawing is not None
    top = cast("cv.Canvas", drawing.controls[-1])
    found = [shape for shape in top.shapes if isinstance(shape, cv.Rect)]
    if not found:
        return None
    rect = found[0]
    assert rect.paint is not None
    assert rect.paint.stroke_dash_pattern  # dashed
    return (rect.x, rect.y, rect.width, rect.height)


def test_a_region_being_drawn_follows_the_mouse() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05): after Select > Region's first corner a dashed
    rectangle goes from it to the mouse until the second corner sets it."""
    view, graphs, actions = _drawn("x^2")
    graph_tools.perform(graphs, "tool:region")
    graph_tools.perform(graphs, "tap:100,50")
    view.refresh(graphs, 400, 440)
    _hover(view, 160, 90)
    assert _region_box(view) == pytest.approx((100, 50, 60, 40))
    _hover(view, 60, 30)
    assert _region_box(view) == pytest.approx((60, 30, 40, 20))
    assert not actions


def test_by_touch_a_region_follows_the_finger_and_ends_where_it_lifts() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05): by touch the rectangle follows the finger while it is
    down, and where it lifts is the second corner."""
    view, graphs, actions = _drawn("x^2")
    view.touch = lambda: True
    graph_tools.perform(graphs, "tool:region")
    view.refresh(graphs, 400, 440)
    assert not any(
        isinstance(c, ft.GestureDetector) and c.on_pan_end is not None and c.left == 0
        for c in view._stack.controls
    )
    graph_tools.perform(graphs, "tap:100,50")
    view.refresh(graphs, 400, 440)
    cover = view._stack.controls[-1]
    assert isinstance(cover, ft.GestureDetector)
    assert cover.on_pan_update is not None
    assert cover.on_pan_end is not None
    move: Callable[..., object] = cover.on_pan_update
    lift: Callable[..., object] = cover.on_pan_end
    move(SimpleNamespace(local_position=ft.Offset(150, 120)))
    assert _region_box(view) == pytest.approx((100, 50, 50, 70))
    lift(SimpleNamespace())
    assert actions[-1] == ("graphs", "tap:150,120")


@pytest.mark.parametrize("name", list(THEMES))
def test_the_entry_line_mark_reads_well_on_the_screen_in_every_theme(name: str) -> None:
    """Simon, 2026-12-05: "The >> arrow at the bottom left of the graph page has poor contrast"
    (it was the pale menu accent on the screen colour)."""
    theme = THEMES[name]
    view = GraphsView(theme, lambda *_: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    graphs.entry_shown = False
    view.refresh(graphs, 400, 440)
    opener = cast("ft.Container", view._stack.controls[-1])
    icon = cast("ft.Icon", cast("ft.Semantics", opener.content).content)
    assert contrast(cast("str", icon.color), theme.screen) >= 4.5


def test_with_dragging_graphs_off_a_curve_gets_no_handle() -> None:
    """FR-GRAPH-008 (Simon, 2026-12-05: "a setting to disable dragging graphs"): the mouse over
    a curve gives it no handle, so a drag from it moves the plane; labels still move."""
    view, graphs, _actions = _drawn("x^2")
    view.drag_curves = lambda: False
    view.refresh(graphs, 400, 440)
    on_curve = graphs.window.to_screen(3, 9, 400, view._plot_height)
    _hover(view, *on_curve)
    assert ("drag_curve", "0") not in view._handle_controls
    assert ("drag_label", "f1") in view._handle_controls
    graph_tools.perform(graphs, "drag_curve:0,10,10,40,40")  # and a stray one does nothing
    assert graphs.functions[0].expression == "x^2"


def test_the_pointer_shows_what_a_drag_would_do() -> None:
    """Simon, 2026-12-05: "should the cursor change to indicate this?": a four-way arrow over
    a curve a drag moves, the device's diagonal arrow where it stretches (R8-B3), and an open
    hand over a label or a point (R9-J1, R9-J3)."""
    view, graphs, _ = _drawn("2*sin(x)")
    assert view._handle_controls["drag_label", "f1"].mouse_cursor == ft.MouseCursor.GRAB
    height = view._plot_height
    at_zero = graphs.window.to_screen(0, 0, 400, height)
    _hover(view, *at_zero)
    assert view._handle_controls["drag_curve", "0"].mouse_cursor == ft.MouseCursor.MOVE
    at_top = graphs.window.to_screen(math.pi / 2, 2, 400, height)
    _hover(view, *at_top)
    handle = view._handle_controls["drag_curve", "0"]
    assert handle.mouse_cursor == ft.MouseCursor.RESIZE_UP_RIGHT_DOWN_LEFT
    graphs.objects.append(AnalysisObject("point", ("f1",), (-2.0,)))
    view.refresh(graphs, 400, 440)
    assert view._handle_controls["drag_point", "0"].mouse_cursor == ft.MouseCursor.GRAB


def test_a_line_shows_the_turn_cursor_away_from_its_intercept() -> None:
    """R10-N5: over x+1 away from its y-intercept, and over the constant 2 there, the pointer is
    the device's curved (rotate) arrow (the browser's `alias`); near the intercept a four-way
    arrow."""
    for expression, intercept in (("x+1", 1.0), ("2", 2.0)):
        view, graphs, _ = _drawn(expression)
        height = view._plot_height
        function = graphs.functions[0].compiled
        assert function is not None
        _hover(view, *graphs.window.to_screen(-5, function(-5), 400, height))
        assert view._handle_controls["drag_curve", "0"].mouse_cursor == ft.MouseCursor.ALIAS
        _hover(view, *graphs.window.to_screen(0.05, function(0.05), 400, height))
        assert view._handle_controls["drag_curve", "0"].mouse_cursor == ft.MouseCursor.MOVE
        assert intercept == pytest.approx(function(0))


def test_a_label_drag_is_one_undo_step_and_saved_with_the_page() -> None:
    """FR-GRAPH-008: a drag of a curve's label asks for one undo step, at its first move."""
    view, graphs, actions = _drawn("x^2")
    left, top = view._label_boxes["f1"][:2]
    _drag(view, (left + 5, top + 4), (left + 45, top + 34))
    for action, argument in actions:
        if action == "graphs":
            graph_tools.perform(graphs, argument)
    assert "f1" in graphs.label_places
    assert [argument.partition(":")[0] for _, argument in actions] == ["press", "move", "release"]
    assert graphs.undo()
    assert "f1" not in graphs.label_places
    assert graphs.redo()
    assert "f1" in graphs.label_places


def test_a_drag_takes_what_was_under_the_pointer_when_it_went_down() -> None:
    """A drag is known only after the pointer has moved a little (18 px for a finger): the
    thing it takes is the one where it went down, not where it was known as a drag."""
    view, _graphs, _actions = _drawn("x^2")
    left, top, _width, _height = view._label_boxes["f1"]
    key = ("drag_label", "f1")
    handle = view._handle_controls[key]
    hl, ht = cast("float", handle.left), cast("float", handle.top)
    down = (left + 4, top + 4)
    view._handle_down(
        key,
        cast(
            "ft.DragDownEvent",
            SimpleNamespace(local_position=ft.Offset(down[0] - hl, down[1] - ht)),
        ),
    )
    view._handle_start(
        key,
        cast(
            "ft.DragStartEvent",
            SimpleNamespace(
                local_position=ft.Offset(down[0] - hl + 30, down[1] - ht + 30),  # off the label
                global_position=ft.Offset(500, 500),
            ),
        ),
    )
    assert view._held is not None
    assert view._held[0] == key
    assert view._held[1] == pytest.approx(down)  # the press is where it went down
    graph_tools.perform(_graphs, _actions[-1][1])
    held = _graphs.tools.grab
    assert held is not None
    assert held.target == ("label", "f1")
    assert held.at == pytest.approx((left, top))


def test_a_drag_from_a_zero_on_an_axis_pans() -> None:
    """TIN-G9, FR-GRAPH-008 (Simon, 2026-12-05, of a drag from a zero: "this resizes the axis"):
    the axis's handle is cut round a worked-out point on it, so a drag from the zero goes to the
    plane; either side of it the axis still rescales."""
    for touch in (False, True):
        view, graphs, actions = _drawn("x-2")
        view.touch = lambda touch=touch: touch
        graphs.objects.append(AnalysisObject("zero", ("f1",), (0.5, 4.0)))  # (2, 0)
        view.refresh(graphs, 400, 440)
        zero = graphs.window.to_screen(2, 0, 400, view._plot_height)
        assert (_handle_at(view, *zero) or ("",))[0] != "axis"
        ox, oy = view._origin
        for start in (zero, (zero[0] - 3, zero[1] - 2)):
            actions.clear()
            _drag(view, start, (start[0] + 20, start[1] + 10))  # a pan, by the viewer or a step
            ((action, argument),) = actions
            assert action == "graphs_gesture"
            assert argument.split(",")[:3] == ["20", "10", "1"]
        near = ox + (zero[0] - ox) * 0.3  # between the origin and the zero, clear of the tick 1
        assert touch or _handle_at(view, near, oy - 3) == ("axis", "x+")
        assert ("axis", "x+") in view._handle_controls
        # beyond it, the next piece (by touch the gap and the cut meet: it is the first)
        assert _handle_at(view, zero[0] + 60, oy) == ("axis", "x+" if touch else "x+2")
        assert _handle_at(view, ox - 100, oy) == ("axis", "x-")  # the other side is whole
        _drag(view, (zero[0] + 60, oy), (zero[0] + 30, oy))  # the far piece still rescales
        assert actions[-1][0] == "graphs_gesture"
        assert actions[-1][1].endswith(",x")


def _long(view: GraphsView, x: float, y: float) -> None:
    view._long_press(
        cast("ft.LongPressStartEvent", SimpleNamespace(local_position=ft.Offset(x, y)))
    )


def _hold_move(view: GraphsView, x: float, y: float) -> None:
    view._hold_move(
        cast("ft.LongPressMoveUpdateEvent", SimpleNamespace(local_position=ft.Offset(x, y)))
    )


def test_by_touch_a_hold_on_a_curve_takes_it_and_a_still_hold_opens_its_menu() -> None:
    """TIN-G6, FR-GRAPH-008 (Simon, 2026-12-05): by touch a quick drag from a curve still pans;
    a hold of half a second on it takes the curve, which then follows the finger and is
    rewritten when it lifts, as a mouse drag; a hold that does not move opens the curve's menu
    when the finger lifts. A hold off every curve opens the menu at once."""
    view, graphs, actions = _drawn("x^2")
    view.touch = lambda: True
    view.refresh(graphs, 400, 440)
    arm = graphs.window.to_screen(-2.5, 6.25, 400, view._plot_height)
    _long(view, *arm)
    assert actions == [("graphs", f"press:hold,{arm[0]:.17g},{arm[1]:.17g}")]
    graph_tools.perform(graphs, actions[0][1])
    assert graph_drag.held_index(graphs) == 0
    _hold_move(view, arm[0] + 2, arm[1] - 2)  # a tremble: not yet a drag
    assert len(actions) == 1
    _hold_move(view, arm[0], arm[1] - 30)
    view._hold_end()
    assert [argument.partition(":")[0] for _, argument in actions] == ["press", "move", "release"]
    for _, argument in actions[1:]:
        graph_tools.perform(graphs, argument)
    assert graphs.functions[0].expression != "x^2"
    actions.clear()
    arm = graphs.window.to_screen(-2.5, graphs.functions[0].compiled(-2.5), 400, 440)  # ty: ignore[not-callable]
    view.refresh(graphs, 400, 440)
    _long(view, *arm)
    view._hold_end()  # it did not move
    assert [argument for _, argument in actions[1:]] == [
        "cancel:",
        "graphs_context_graph:f1",
    ]
    actions.clear()
    _long(view, 30, 300)  # off every curve: the plot's menu at once
    assert actions == [("context_menu", "graphs_context_plot")]
    view.touch = lambda: False  # with a mouse a long press is the menu, as before
    actions.clear()
    _long(view, *arm)
    assert actions == [("context_menu", "graphs_context_graph:f1")]


def test_the_keypad_pointer_is_a_mouse_in_the_views_frame() -> None:
    """FR-GRAPH-008: the keypad's pointer, in the view's frame (the plot lies under the entry
    line), shows what a click would take; holding something, it moves it; a click off the
    plot lets go."""
    view, graphs, actions = _drawn("x^2")
    top = view._plot_top
    left, label_top = view._label_boxes["f1"][:2]
    assert view.pointer_at(left + 5, top / 2) == ""  # the entry line is above the plot
    assert view.pointer_at(left + 5, top + label_top + 5) == "grab"
    assert view.pointer_at(30, top + 300) == ""
    assert not actions
    graph_tools.perform(graphs, f"grab:{left + 5},{label_top + 5}")
    view.refresh(graphs, 400, 440)
    assert view.pointer_at(left + 25, top + label_top + 5) == "grab"
    assert actions == [("graphs", f"move:{left + 25:.17g},{label_top + 5:.17g}")]
    assert view.click_at(5, top / 2)  # off the plot while holding: lets go
    assert actions[-1] == ("graphs", "release:")


def test_a_selected_labels_box_follows_a_window_change() -> None:
    """Batch review: the box round a selected curve label is drawn where the label is now, not
    where it was before the zoom."""
    view = GraphsView(DARK, lambda _action, _arg: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    view.refresh(graphs, 600, 400)
    graphs.selected = {("label", "f1")}
    view.draw_plot(graphs)
    graphs.set_window(Window(-3, 3, -2, 12))
    view.draw_plot(graphs)
    left, top = view._label_boxes["f1"][:2]
    assert view._drawing is not None
    rects = [
        (shape.x, shape.y)
        for layer in view._drawing.controls
        for shape in cast("cv.Canvas", layer).shapes
        if isinstance(shape, cv.Rect)
    ]
    assert any(abs(x - left) < 3 and abs(y - top) < 3 for x, y in rects), (left, top, rects)


def test_a_parametric_entry_shows_both_lines_and_its_t_range() -> None:
    """FR-GRAPH-001: x1(t) = and y1(t) = with the t range under them; a click on a line picks
    it, and on the range opens its dialog."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.open_kind("parametric")
    index = graphs.active_index
    view.refresh(graphs, 600, 400)

    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    tick = row.controls[0]
    assert isinstance(tick, ft.Container)
    assert isinstance(tick.content, ft.Checkbox)
    column = row.controls[1]
    assert isinstance(column, ft.Column)
    prompts = []
    for line in column.controls[:2]:
        assert isinstance(line, ft.Row)
        prompt = line.controls[0]
        assert isinstance(prompt, ft.Text)
        prompts.append(prompt.value)
    assert prompts == [
        "x1(t) =",
        "y1(t) =",
    ]
    second = column.controls[1]
    assert isinstance(second, ft.Row)
    area = second.controls[1]
    assert isinstance(area, ft.GestureDetector)
    assert area.on_tap is not None
    tap: Callable[..., object] = area.on_tap
    tap(None)
    assert actions == [("graphs", f"part:{index}:1"), ("place", f"{index}::0")]
    span = column.controls[2]
    assert isinstance(span, ft.GestureDetector)
    assert isinstance(span.content, ft.Container)
    text = span.content.content
    assert isinstance(text, ft.Text)
    assert text.value == "0≤t≤6.28  tstep=0.13"  # as the device shows it (graphs6)
    assert span.on_tap is not None
    open_range: Callable[..., object] = span.on_tap
    open_range(None)
    assert actions[-1] == ("graphs", "dialog:span")


def test_a_scatter_entry_shows_x_and_y_boxes_and_no_range() -> None:
    """FR-GRAPH-001: `s1  x←` and `y←` (emulator-graphs2 results); no t range."""
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.open_kind("scatter")
    view.refresh(graphs, 600, 400)
    container = view.functions.controls[0]
    assert isinstance(container, ft.Container)
    row = container.content
    assert isinstance(row, ft.Row)
    column = row.controls[1]
    assert isinstance(column, ft.Column)
    prompts = []
    for line in column.controls[:2]:
        assert isinstance(line, ft.Row)
        assert isinstance(line.controls[0], ft.Text)
        prompts.append(line.controls[0].value)
    assert prompts == ["s1  x←", "y←"]
    assert column.controls[2].visible is False


def test_a_long_error_has_the_lines_it_needs() -> None:
    """NFR-USE-001: on a phone the relation's message stopped before its example (Pixel 6)."""
    view = GraphsView(DARK, lambda _action, _argument: None, lambda: 1.0)
    graphs = Graphs(Session())
    graphs.entry_shown = True

    def error_height(width: float, message: str) -> float:
        graphs.functions[graphs.active_index].error = message
        view.refresh(graphs, width, 400)
        shown = [c for c in view.functions.controls if isinstance(c, ft.Text)]
        assert [text.value for text in shown] == [message]
        return float(cast("float", shown[0].height))

    short = error_height(900, "Syntax error")
    assert error_height(320, "Syntax error") == short
    assert error_height(320, RELATION_HELP) >= 2 * short
    assert error_height(320, RELATION_HELP * 9) == 4 * short  # the graph keeps its room
