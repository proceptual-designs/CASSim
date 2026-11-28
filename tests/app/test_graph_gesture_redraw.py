# Requirements traced here: FR-GRAPH-002
"""A pinch, drag or wheel zoom on a graph: its steps come every 16 ms, and a full refresh for each
fell far behind the fingers on a phone (Pixel 6, 2026-11-29). The steps move the window at once,
and one redraw at a time draws the plot alone."""

from tests.app.test_splitter_drag import handheld_app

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
    assert len(page.tasks) == 1  # the later steps only moved the window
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
    assert len(page.tasks) == 1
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
    app.act("graphs_gesture", "0,0,0.5,0,0")
    page.run_queued()
    after = {name: label for name, (_, label) in view._labels.items()}
    assert all(after[name] is label for name, label in before.items())
