"""Calc's Copy Formula on a phone: the Graph Editor shows the copied line (FR-STAT-002)."""

from __future__ import annotations

from typing import Any

from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_screen_dialogs import form_of

from cassim.app import sizes
from cassim.device.keys import Binding
from cassim.devices.classpad.ui.app import STAT_APP


def test_a_copied_formula_shows_in_the_selected_lines_2d_editor() -> None:
    """Phone check: Copy Formula into y1 (the selected line) left its 2D editor empty, and
    Draw then stored the empty line over the formula."""
    app = started(line=False)
    page: Any = app.page
    app.set_view(sizes.HANDHELD, chosen=True)
    type_entry(app, "{2000,2001,2002,2003,2004,2005}=>list1")
    type_entry(app, "{3,4,5,6,8,10}=>list2")
    app.show_app(STAT_APP)
    page.run_tasks()
    app.stat.open_calc("Exponential Reg")
    form = form_of(app)
    copy = next(n for n, box in enumerate(form.fields) if box.label == "Copy Formula")
    app.form_key(Binding("form", f"tap:{copy}"))
    app.form_key(Binding("form", "pick:y1"))
    app.form_key(Binding("form", "press:OK"))
    page.run_tasks()
    assert app.graph_line == "y1"
    expression = app.graph.named("y1").expression
    assert expression.startswith("(9.1751985957")
    assert app.graph_2d.text()  # the line shows the formula, not an empty box
    app.show_app("graph")
    app.draw_graphs()
    assert app.graph.named("y1").expression == expression  # Draw kept it
