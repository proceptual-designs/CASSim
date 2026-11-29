"""FR-GRAPH-002: Graphs pointer gestures and plot layout."""

from collections.abc import Callable
from types import SimpleNamespace
from typing import cast

import flet as ft
import pytest

from cassim.app.theme import DARK, THEMES, contrast
from cassim.core.session import Session
from cassim.device.editor import Kind
from cassim.device.keys import Action
from cassim.devices.nspire.pages import graph_actions, graph_tools
from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
from cassim.devices.nspire.pages.graphs import FUNCTION_COLOURS, Graphs
from cassim.devices.nspire.ui.graphs_view import GraphsView, graph_colours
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
            name="interaction_end", control=control, pointer_count=0, velocity=ft.Offset(0, 0)
        )
    )


def test_a_pinch_is_shown_by_the_page_and_sent_once_when_the_fingers_lift() -> None:
    """The viewer moves and scales the drawn plot itself while the fingers are down, so nothing
    is sent then. On release the whole gesture goes as one: a pan from where it started to the
    last focal point, then a zoom about that point, drawn in full on a fresh viewer."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    viewer = view._viewer
    _live(view, (30, 25), [((36, 30), 1.4), ((42, 45), 2.0)], fingers=2)
    assert actions == [("graphs_gesture", "12,20,0.5,42,45")]
    assert view._viewer is not viewer  # the next drawing comes with no transform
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
    assert view._viewer is not viewer  # the full drawing comes with no transform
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
    """FR-GRAPH-002: Zoom - Box, In, Out and Trace take a tap as their point (touch first)."""
    actions: list[tuple[Action, str]] = []
    view = GraphsView(DARK, lambda action, arg: actions.append((action, arg)), lambda: 1.0)
    graphs = Graphs(Session())
    graphs.submit(0, "x^2")
    view.refresh(graphs, 600, 400)
    tap = ft.TapEvent(name="tap_up", control=view._plot_gestures, local_position=ft.Offset(30, 25))
    view._tap(tap)
    assert actions == []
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


def _moved(actions: list[tuple[Action, str]]) -> tuple[str, tuple[float, float]]:
    """The one move sent: what was moved, and to where on the plot."""
    ((action, argument),) = actions
    assert action == "graphs"
    what, x, y = argument.rsplit(",", 2)
    return what, (float(x), float(y))


def test_a_drag_on_a_label_or_a_kept_point_moves_it() -> None:
    view, graphs, actions = _drawn("x^2")
    left, top = view._label_boxes["f1"][:2]
    _drag(view, (left + 5, top + 4), (left + 45, top + 34))
    assert _moved(actions) == ("drag_label:f1", pytest.approx((left + 40, top + 30)))
    actions.clear()
    graphs.objects.append(AnalysisObject("point", ("f1",), (1.0,)))
    view.refresh(graphs, 400, 440)  # the point gets its handle
    point = graphs.window.to_screen(1, 1, 400, view._plot_height)
    _drag(view, (point[0] + 3, point[1] - 2), (point[0] + 23, point[1] - 2))
    assert _moved(actions) == ("drag_point:0", pytest.approx((point[0] + 20, point[1])))


def test_a_drag_on_an_axis_rescales_about_the_origin() -> None:
    """R6-A1: a drag along an axis zooms both axes about the origin; the handles leave a gap
    round the origin, where a drag moves the plane."""
    view, _, actions = _drawn("x^2")
    ox, oy = view._origin
    _drag(view, (ox + 100, oy + 2), (ox + 50, oy + 2))  # halfway in along the x axis
    assert actions == [("graphs_gesture", f"0,0,2,{ox:.17g},{oy:.17g}")]
    assert _handle_at(view, ox + 4, oy) is None


def test_a_tool_has_the_whole_plot() -> None:
    """With a zoom tool or a trace active there are no handles: every drag moves the plane."""
    view, graphs, _ = _drawn("x^2")
    assert view._handle_controls
    graphs.tools.tool = graph_tools.Tool.ZOOM_IN
    view.refresh(graphs, 400, 440)
    assert not view._handle_controls


def test_a_handle_being_dragged_keeps_its_control() -> None:
    """A redraw moves the handle with its label; a new control would end the drag."""
    view, graphs, _ = _drawn("x^2")
    handle = view._handle_controls["drag_label", "f1"]
    graphs.label_places["f1"] = (-5.0, 5.0)
    view.draw_plot(graphs)
    assert view._handle_controls["drag_label", "f1"] is handle
    assert (handle.left, handle.top) == view._label_boxes["f1"][:2]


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
    what, (x, _) = _moved(actions)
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
    assert cast("float", short.width) == 64
