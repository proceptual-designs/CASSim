"""Trace and Zoom on the Statistics application's graphs (FR-STAT-004), against ClassPad
check 6, AW5."""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import statgraph as graphs
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.stat_trace import Trace
from cassim.devices.classpad.ui.app import STAT_APP, ClassPadApp
from cassim.graph.sampling import Window


def drawn(*, handheld: bool = True, regression: bool = True) -> ClassPadApp:
    """AW5's scatter of 2, 4, 5, 4, 5, with its line drawn over it."""
    app = started()
    type_entry(app, "{1,2,3,4,5}⇒list1")
    type_entry(app, "{2,4,5,4,5}⇒list2")
    if handheld:
        app.cassim_action("view:handheld")
    app.show_app(STAT_APP)
    run(app)
    app.stat.graphs[0].draw = True
    if regression:
        boxes = model.calc_fields(app.stat.editor, "Linear Reg")
        values = {box.name: box.default for box in boxes}
        app.stat._calculated(model.calculate(app.stat.editor, "Linear Reg", values), values)
        app.stat.close_report()  # its OK draws
    else:
        app.stat.draw_graphs()
    return app


def readout(app: ClassPadApp) -> tuple[str, str, str]:
    trace = app.stat.trace
    assert trace is not None
    here = trace.here()
    assert here is not None
    name, stop = here
    return name, stop.left, stop.right


def press(app: ClassPadApp, action: str, times: int = 1) -> None:
    for _ in range(times):
        assert app.stat.press(kb.Key("", action=action))


def bar(app: ClassPadApp) -> list[str]:
    return [app.device_menus[menu] for menu in app.stat.menus]


def test_trace_starts_on_the_line_and_goes_to_the_points() -> None:
    app = drawn()
    app.stat.menu("trace")
    assert readout(app) == ("y=0.6·x+2.2", "xc=3", "yc=4")
    press(app, kb.RIGHT)
    assert readout(app)[1:] == ("xc=3.0311688", "yc=4.0187013")
    press(app, kb.DOWN)
    assert readout(app) == ("StatGraph1", "xc=1", "yc=2")
    press(app, kb.RIGHT)
    assert readout(app) == ("StatGraph1", "xc=2", "yc=4")
    press(app, kb.LEFT, 3)  # it stops at the first point
    assert readout(app)[1] == "xc=1"
    press(app, kb.UP)
    assert readout(app)[0] == "y=0.6·x+2.2"
    press(app, kb.ESC)  # Trace ends and the graph stays
    assert app.stat.trace is None
    assert app.stat.plot is not None


def test_the_menu_bar_is_the_active_windows() -> None:
    """AW5: Zoom, Analysis and Calc over the graph; a tap on a cell brings the editor's back."""
    app = drawn()
    assert bar(app) == ["Zoom", "Analysis", "Calc", "◆"]
    app.stat.tap(0, 1)
    assert bar(app) == ["Edit", "Calc", "SetGraph", "◆"]
    click: Any = app.stat.graph_box.on_click
    click(None)
    assert bar(app)[0] == "Zoom"
    app.stat.close_graph()
    assert bar(app)[0] == "Edit"
    computer = drawn(handheld=False)
    assert bar(computer) == ["Edit", "Calc", "SetGraph", "Zoom", "Analysis", "◆"]
    computer.stat.menu("trace")
    assert computer.stat.computer_key("Arrow Right")
    assert readout(computer)[1] == "xc=3.0311688"
    computer.stat.computer_key("Shift Left")
    assert computer.stat.trace is not None
    assert computer.stat.computer_key("Escape")
    assert (computer.stat.trace, computer.stat.plot is None) == (None, False)


def test_zoom_and_back() -> None:
    app = drawn()
    plot = app.stat.plot
    assert isinstance(plot, graphs.Plot)
    fitted = plot.window
    assert fitted is not None
    app.stat.menu("zoom:zoom_in")
    assert plot.window is not None
    assert plot.window.x_max - plot.window.x_min == pytest.approx((fitted.x_max - fitted.x_min) / 2)
    closer = plot.window
    app.stat.menu("zoom:previous")
    assert plot.window == fitted
    app.stat.menu("zoom:previous")
    assert plot.window == closer
    app.stat.menu("zoom:original")
    assert plot.window == fitted
    app.stat.menu("zoom:quick_standard")
    assert (plot.window.x_min, plot.window.y_max) == (-10, 10)
    for item in ("square", "round", "integer", "initialize", "zoom_out"):
        app.stat.menu(f"zoom:{item}")
        assert app.stat.graph_box.visible


def test_the_window_follows_the_pointer() -> None:
    app = drawn()
    app.stat.menu("trace")
    press(app, kb.RIGHT, 90)
    plot, trace = app.stat.plot, app.stat.trace
    assert isinstance(plot, graphs.Plot)
    assert plot.window is not None
    assert trace is not None
    assert trace.x == pytest.approx(plot.window.x_max)


@pytest.mark.parametrize(
    ("kind", "first", "after"),
    [
        (graphs.MED_BOX, ("minX=2", ""), ("Q₁=3", "")),
        (graphs.HISTOGRAM, ("xc=2", "Fc=1"), ("xc=3", "Fc=0")),
        (graphs.NP_PLOT, ("xc=2", "yc=-1.281552"), ("xc=4", "yc=-0.524401")),
    ],
)
def test_the_other_graphs_have_their_own_stops(
    kind: str, first: tuple[str, str], after: tuple[str, str]
) -> None:
    app = drawn(regression=False)
    graph = app.stat.graphs[0]
    graph.kind, graph.xlist = kind, "list2"
    found = graphs.gather(app.stat.graphs, app.stat._columns())
    app.stat._show_plot(graphs.Plot(found, {1: graphs.Interval(2, 1)}))
    app.stat.menu("trace")
    assert readout(app) == ("StatGraph1", *first)
    press(app, kb.RIGHT)
    assert readout(app) == ("StatGraph1", *after)


def test_every_regression_shows_its_equation() -> None:
    for name, (formula, letters, _, _) in model.REGRESSIONS.items():
        rows = tuple((letter, "2") for letter in letters)
        text = model.fitted(model.Report(name, rows, formula=formula))
        assert text.count("2") >= len(letters), (name, text)
        assert not [word for word in ("ln", "sin") if word in formula and word not in text]


def test_a_curve_that_is_not_real_there_is_undefined() -> None:
    """Review of the 2026-12-25 batch: a Power regression at x=-1 is a complex number."""
    plot = graphs.Plot([], curve=lambda x: x**0.5, equation="y=x^0.5")
    plot.window = Window(-3, 1, 0, 1)
    here = Trace(plot).here()
    assert here is not None
    assert here[1].right == "yc=Undefined"
