# Requirements traced here: FR-GRAPH-002
"""A pinch, drag or wheel zoom on a graph: its steps come every 16 ms, and a full refresh for each
fell far behind the fingers on a phone (Pixel 6, 2026-11-29). The steps move the window at once,
and one redraw at a time draws the plot alone."""

import asyncio

import flet as ft
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.graph.sampling import Window


def graphs_app():
    app, page = handheld_app(411, 784)
    app.state.run_action("add_page", "graphs")
    graphs = app.state.graphs
    assert graphs is not None
    graphs.submit(0, "sin(x)")
    graphs.set_window(Window(-10, 10, -10, 10))
    app.refresh()
    page.tasks.clear()
    return app, page, graphs


def test_many_pinch_steps_make_one_plot_redraw() -> None:
    app, page, graphs = graphs_app()
    entry_row = list(app.view.graphs_view.functions.controls)
    refreshes: list[int] = []
    full = app.refresh
    app.refresh = lambda: (refreshes.append(1), full())[1]
    for _ in range(5):
        app.act("graphs_gesture", "0,0,0.5,0,0")  # zoom in about the top left
    redraws = [t for t in page.tasks if "redraw_plot" in t.__qualname__]
    assert len(redraws) == 1  # the later steps only moved the window
    assert graphs.window.x_max - graphs.window.x_min == 20 * 0.5**5
    view = app.view.graphs_view
    curves = view._drawing.controls[1]
    shapes_before = list(curves.shapes)
    stack_before = view.plot.content
    page.run_queued()
    assert curves.shapes != shapes_before  # the curves were redrawn
    assert view.plot.content is stack_before  # in the same stack and canvases
    assert view.functions.controls == entry_row  # and the entry line was not
    assert not refreshes  # no full refresh
    app.act("graphs_gesture", "4,0,1,0,0")  # the next step is not locked out
    assert any("redraw_plot" in t.__qualname__ for t in page.tasks)
    page.run_queued()


def test_other_graph_actions_still_refresh_everything() -> None:
    app, page, _ = graphs_app()
    refreshes: list[int] = []
    full = app.refresh
    app.refresh = lambda: (refreshes.append(1), full())[1]
    app.act("graphs_standard", "")
    assert refreshes == [1]
    assert not page.tasks or all("redraw_plot" not in t.__qualname__ for t in page.tasks)
    for task in page.tasks:
        task.close()


def test_a_zoom_moves_the_typeset_labels_it_already_has() -> None:
    """A curve's label is typeset once and then only moved: a new one each step was slow."""
    app, page, graphs = graphs_app()
    graphs.submit(1, "x")
    app.refresh()
    view = app.view.graphs_view
    before = {name: label for name, (_, label) in view._labels.items()}
    assert before
    app.act("graphs_gesture", "3,0,1,0,0")  # a small pan: both labels stay on the screen
    page.run_queued()
    after = {name: label for name, (_, label) in view._labels.items()}
    assert all(after[name] is label for name, label in before.items())


def test_a_gesture_draws_rough_then_once_in_full_when_it_stops() -> None:
    """While the steps come the curves come from a coarse mesh; SETTLE_DELAY after the last one
    the plot is drawn again in full (Simon, 2026-11-29)."""
    app, page, _ = graphs_app()
    view = app.view.graphs_view
    curves = view._drawing.controls[1]
    fine_points = len(curves.shapes[0].points)
    app.act("graphs_gesture", "3,0,1,0,0")  # a pan: the same span, so the same detail
    assert view.rough
    redraw = next(t for t in page.tasks if "redraw_plot" in t.__qualname__)
    page.tasks.remove(redraw)
    asyncio.run(redraw)
    rough_points = len(curves.shapes[0].points)
    assert rough_points < fine_points / 2
    page.run_queued()  # the settle step waits SETTLE_DELAY, then queues the full drawing
    assert not view.rough
    page.run_queued()
    assert len(curves.shapes[0].points) > rough_points * 2


def test_no_rough_drawing_away_from_a_graph() -> None:
    app, page = handheld_app(411, 784)
    app.rough_for_now()
    assert not app.view.graphs_view.rough
    assert not page.tasks


def test_labels_of_functions_no_longer_drawn_are_let_go() -> None:
    app, _, graphs = graphs_app()
    graphs.submit(1, "x")
    app.refresh()
    view = app.view.graphs_view
    assert set(view._labels) == {"f1", "f2"}
    app.act("graphs_toggle", "f2")  # hidden
    assert set(view._labels) == {"f1"}


def test_a_gesture_that_ends_while_the_engine_works_is_drawn_back() -> None:
    """The page moved the plot, but a busy app takes no action: the window is drawn again as it
    is, on a fresh viewer, so the picture does not stay shifted (the review of PR 7)."""
    app, page, graphs = graphs_app()
    view = app.view.graphs_view
    window = graphs.window
    app.sheet_file_busy = True  # the app is busy
    view._live_done = True  # as a pan or pinch leaves it when the fingers lift
    app.act("graphs_gesture", "40,0,1,100,100")
    assert graphs.window == window
    assert any("redraw_plot" in t.__qualname__ for t in page.tasks)
    assert not view._live_done
    app.sheet_file_busy = False
    page.run_queued()


def test_the_drawing_after_a_pan_waits_for_a_second_one_to_end() -> None:
    """A drawing that arrived while a finger was down again ended that drag and held the page
    up (the pauses while moving a graph on a Pixel 6, 2026-11-30)."""
    app, page, _ = graphs_app()
    view = app.view.graphs_view
    viewer = view._viewer
    at = ft.Offset(80, 80)
    view._live_start(_start(viewer, at))
    view._live_update(_update(viewer, ft.Offset(120, 90)))
    view._live_end(_end(viewer))
    assert sum("redraw_plot" in t.__qualname__ for t in page.tasks) == 1
    view._live_start(_start(viewer, at))  # the finger is down again before the drawing
    page.run_queued()
    assert view._viewer is viewer  # nothing was drawn
    view._live_end(_end(viewer))  # lifted where it went down: the drawing is asked for again
    assert sum("redraw_plot" in t.__qualname__ for t in page.tasks) == 1
    page.run_queued()
    assert view._viewer is not viewer
    assert not view.moved


def _start(viewer: ft.InteractiveViewer, at: ft.Offset) -> ft.ScaleStartEvent:
    return ft.ScaleStartEvent(
        name="interaction_start",
        control=viewer,
        local_focal_point=at,
        global_focal_point=at,
        pointer_count=1,
    )


def _update(viewer: ft.InteractiveViewer, at: ft.Offset) -> ft.ScaleUpdateEvent:
    return ft.ScaleUpdateEvent(
        name="interaction_update",
        control=viewer,
        local_focal_point=at,
        global_focal_point=at,
        focal_point_delta=ft.Offset(0, 0),
        pointer_count=1,
        horizontal_scale=1,
        vertical_scale=1,
        scale=1,
        rotation=0,
    )


def _end(viewer: ft.InteractiveViewer) -> ft.ScaleEndEvent:
    return ft.ScaleEndEvent(
        name="interaction_end", control=viewer, pointer_count=0, velocity=ft.Offset(0, 0)
    )


def test_the_drawing_waits_for_a_finger_that_has_just_come_down() -> None:
    """A drag begun within half a second of the last one did nothing on a Pixel 6: the drawing
    put a new viewer under a finger that was down but had not yet moved far enough to pan."""
    app, page, _ = graphs_app()
    view = app.view.graphs_view
    viewer = view._viewer
    at = ft.Offset(80, 80)
    view._live_start(_start(viewer, at))
    view._live_update(_update(viewer, ft.Offset(120, 90)))
    view._live_end(_end(viewer))
    redraw = next(t for t in page.tasks if "redraw_plot" in t.__qualname__)
    page.tasks.clear()

    async def run() -> None:
        task = asyncio.ensure_future(redraw)
        view._finger_down(None)
        await asyncio.sleep(0.3)
        assert view._viewer is viewer  # the drawing waits
        view._live_start(_start(viewer, at))  # the finger has moved: a pan
        await asyncio.wait_for(task, 2)
        assert view._viewer is viewer  # left to the end of this pan
        view._live_end(_end(viewer))

    asyncio.run(run())
    page.run_queued()
    assert view._viewer is not viewer
