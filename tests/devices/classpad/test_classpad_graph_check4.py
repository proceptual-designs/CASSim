"""Graph & Table after ClassPad emulator check 4, part P (SDD-16 section 5.6): Trace's dotted
line with Grid off, the line styles' patterns, Zoom ▸ Round and the Graph Editor's line types."""

from __future__ import annotations

from tests.devices.classpad.test_classpad_main import define, hard, started

from cassim.devices.classpad.graph_table import GraphFormat
from cassim.devices.classpad.ui.app import ClassPadApp
from cassim.graph.sampling import Window
from cassim.graph.scene import Segments


def dotted(app: ClassPadApp) -> list[Segments]:
    scene = app._with_analysis(app.graph.scene(308, 184, look=app.graph_format))
    layer = scene.layer("analysis")
    assert layer is not None
    return [s for s in layer.shapes if isinstance(s, Segments) and s.stroke.dotted]


def test_trace_with_grid_off_draws_a_dotted_line_from_the_y_axis() -> None:
    """Check 4, P3 (FR-GRAPH-002): with Grid off, Trace draws a dotted horizontal line from
    the y axis to the point, and none down to the x axis (a guess); with grid lines, none."""
    app = started()
    define(app, "y1", "x^2")
    app.graph.window = Window(-7.7, 7.7, -4.6, 4.6)
    app.start_trace()
    assert not dotted(app)  # Grid Line, as the device starts
    app.graph_format = GraphFormat(grid="off")
    for _ in range(15):
        app.press(hard("▶"))
    (line,) = dotted(app)
    (ax, ay), (px, py) = line.points
    origin_x, _ = app.graph.window.to_screen(0, 0, 308, 184)
    assert (ax, ay) == (origin_x, py)
    assert px > ax
