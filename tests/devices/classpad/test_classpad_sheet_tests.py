"""The Spreadsheet's Calc ▸ Test, Interval and Distribution on a selected range, and Output
(FR-STAT-004, FR-SHEET-001), against ClassPad check 6 AX6."""

from __future__ import annotations

from typing import Any

from tests.devices.classpad.test_classpad_sheet_edit import entry, fill_in, select
from tests.devices.classpad.test_classpad_spreadsheet import opened, type_cell
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import anova
from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import inference as infer
from cassim.devices.classpad.statgraph import Plot
from cassim.devices.classpad.ui.app import SHEET_APP, STAT_APP, ClassPadApp
from cassim.devices.classpad.ui.statistics_view import report_card


def filled(*, handheld: bool = True) -> ClassPadApp:
    app = opened()
    if handheld:
        app.cassim_action("view:handheld")
    for column, items in (("A", "1234"), ("B", "1234"), ("C", "2345")):
        for row, item in enumerate(items, start=1):
            type_cell(app, f"{column}{row}", item)
    select(app, "A1:C4")
    return app


def test_the_wizards_lists_are_the_selected_columns() -> None:
    """AX6: no List or Variable, and the boxes start with the range's columns."""
    app = filled()
    app.sheet.menu("infer:Test")
    form: Any = app.screen_form
    assert [box.name for box in form.fields] == ["type", "command"]
    form.set(infer.COMMAND, "Two-Sample t-Test")
    assert [box.name for box in form.fields] == ["type", "command"]
    form.on_press("OK")
    boxes: Any = app.screen_form
    assert (boxes.value("list1"), boxes.value("list2")) == ("A", "B")
    boxes.set("list2", "C")
    boxes.on_press("OK")
    report = app.sheet.report
    assert report is not None
    assert app.stat.report is None
    assert dict(report.rows)["x̄₂"] == "3.5"
    assert [label for label, _ in app.sheet._report_buttons()] == [
        "<< Back", "Draw", "Output >>", "OK",
    ]  # fmt: skip
    app.sheet._back_from_results()
    back: Any = app.screen_form
    assert back.value("list2") == "C"  # as it was typed


def test_one_way_anova_draws_its_box_plots_under_the_sheet() -> None:
    app = filled()
    app.sheet.open_wizard("infer", infer.TEST)
    form: Any = app.screen_form
    fill_in(form, command=anova.ONE_WAY)
    fill_in(app.screen_form, list1="A", list2="B", list3="C")
    assert app.sheet.report is not None
    assert dict(app.sheet.report.rows)["A F"] == "0.8"
    app.sheet.draw_region()
    assert isinstance(app.sheet.plot, Plot)
    assert app.sheet.graph_box.visible
    app.sheet.open_wizard("dist", "Distribution")
    fill_in(app.screen_form)
    values = {"x": "0"} if app.screen_form is not None else {}
    fill_in(app.screen_form, **values)
    app.sheet.draw_region()
    assert isinstance(app.sheet.plot, dist.Graph)


def test_the_chi_squared_matrix_is_the_range() -> None:
    app = filled()
    select(app, "A1:B2")
    app.sheet.open_wizard("infer", infer.TEST)
    fill_in(app.screen_form, command=anova.CHI)
    boxes: Any = app.screen_form
    assert boxes.value("matrix") == "[[1,1][2,2]]"
    boxes.on_press("OK")
    assert app.sheet.report is not None
    assert dict(app.sheet.report.rows)["χ²"] == "0"


def test_output_writes_labels_and_values() -> None:
    """AX6: the labels down one column and the values down the next, each with its cell; at
    first the first empty columns after the data (check 7, BB11)."""
    app = filled()
    select(app, "A1:A4")
    app.sheet.menu("calc:One-Variable")
    report = app.sheet.report
    assert report is not None
    form: Any = app.sheet.open_output()
    assert (form.value("labels_at"), form.value("results_at")) == ("D1", "E1")
    fill_in(form, labels_at="E1", results_at="F1")
    run(app)
    assert [(entry(app, f"E{n}"), entry(app, f"F{n}")) for n in (1, 2)] == list(report.rows[:2])
    app.sheet.menu("disp_stat")
    assert app.sheet.report == report
    only: Any = app.sheet.open_output()
    fill_in(only, labels="0", results_at="H1")
    run(app)
    assert entry(app, "H1") == report.rows[0][1]


def test_statistics_has_its_own_lists_again() -> None:
    app = filled(handheld=False)
    app.sheet.menu("infer:Test")
    page: Any = app.page
    boxes = [b for b in page.dialogs[-1].content.controls if hasattr(b, "label")]
    assert [b.visible for b in boxes] == [True, False, False]  # only the command
    page.dialogs[-1].actions[-1].on_click(None)
    found = {b.label: b for b in page.dialogs[-1].content.controls if hasattr(b, "label")}
    assert found["List"].value == "A"
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("infer:Test")
    page.dialogs[-1].actions[-1].on_click(None)
    found = {b.label: b for b in page.dialogs[-1].content.controls if hasattr(b, "label")}
    assert found["List"].value == "list1"
    app.show_app(SHEET_APP)


def test_the_results_four_buttons_wrap_rather_than_run_off() -> None:
    app = filled()
    app.sheet.open_wizard("infer", infer.TEST)
    fill_in(app.screen_form)
    fill_in(app.screen_form, mu0="2", sigma="1")
    report = app.sheet.report
    assert report is not None
    card: Any = report_card(app, report, app.sheet._report_buttons())
    row = card.content.controls[-1]
    assert (len(row.controls), row.wrap) == (4, True)


def test_statistics_has_its_own_lists_back_after_a_wizard() -> None:
    """Review of the 2026-12-25 batch: Draw used the sheet's columns."""
    app = filled()
    app.sheet.menu("infer:Test")
    assert app.stat.borrowed is not None
    app.show_app(STAT_APP)
    assert app.stat.borrowed is None
