"""The Statistics application's χ² tests and ANOVAs (FR-STAT-004), against ClassPad check 6,
AW1 to AW4."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from scipy import stats
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import anova, statgraph
from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import inference as infer
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.graph_table import START_FORMAT
from cassim.devices.classpad.ui.app import STAT_APP, ClassPadApp
from cassim.graph.scene import Label

LISTS = ("list1", "list2", "list3", "list4", "list5", "list6")


def worked(
    name: str, *lists: list[int], size: str = infer.VARIABLE, **values: str
) -> tuple[list[tuple[str, str]], object]:
    columns = {f"list{n}": [Fraction(v) for v in found] for n, found in enumerate(lists, start=1)}
    result = infer.calculate(name, size, values, columns)
    return list(result.report.rows), result.region or result.boxes


def test_the_chi_squared_test() -> None:
    """AW1, with its curve shaded above χ²."""
    rows, region = worked(anova.CHI, matrix="[[10,20][30,40]]")
    assert rows == [
        ("χ²", "0.7936508"), ("prob", "0.3729985"), ("df", "1"),
        ("Observed", "[[10,20][30,40]]"), ("Expected", "[[12,18][28,42]]"),
    ]  # fmt: skip
    assert isinstance(region, dist.Region)
    assert region.lower == pytest.approx(0.7936508)
    assert region.window == (0, 16)
    layer = dist.Graph(region).scene(300, 200).layer("curves")
    assert layer is not None


def test_the_goodness_of_fit_test() -> None:
    """AW2; its df box starts empty."""
    values = {"observed": "list1", "expected": "list2"}
    rows, _ = worked(anova.GOF, [18, 22, 20], [20, 20, 20], **values, df="2")
    assert rows == [
        ("χ²", "0.4"), ("prob", "0.8187308"), ("df", "2"), ("Contrib", "{0.2,0.2,0}"),
    ]  # fmt: skip
    boxes = infer.fields(anova.GOF, infer.VARIABLE, LISTS)
    assert [(b.label, b.default) for b in boxes] == [
        ("Observed", "list1"), ("Expected", "list2"), ("df", ""),
    ]  # fmt: skip
    for df in ("", "0", "1.5"):
        with pytest.raises(ValueError, match="Stat Calculation"):
            worked(anova.GOF, [18, 22], [20, 20], **values, df=df)


def test_one_way_anova() -> None:
    """AW3: a list for each group, all Off at first; the graph is a box plot for each."""
    boxes = infer.fields(anova.ONE_WAY, infer.VARIABLE, LISTS)
    assert {(b.label, b.default) for b in boxes} == {("List", "Off")}
    chosen = {"list1": "list1", "list2": "Off", "list3": "list2", "list4": "list3"}
    rows, plot = worked(anova.ONE_WAY, [1, 2, 3, 4], [1, 2, 3, 4], [2, 3, 4, 5], **chosen)
    assert rows == [
        ("A df", "2"), ("A MS", "1.3333333"), ("A SS", "2.6666667"), ("A F", "0.8"),
        ("A p", "0.478867"), ("Errdf", "9"), ("ErrMS", "1.6666667"), ("ErrSS", "15"),
    ]  # fmt: skip
    assert isinstance(plot, statgraph.Plot)
    assert [item.xs for item in plot.drawn] == [(1, 2, 3, 4), (1, 2, 3, 4), (2, 3, 4, 5)]


def test_two_way_anova() -> None:
    """AW4: a list for each cell of the table, and no graph."""
    boxes = infer.fields(anova.TWO_WAY, "2×3", LISTS)
    assert [b.label for b in boxes] == ["(1,1)", "(1,2)", "(1,3)", "(2,1)", "(2,2)", "(2,3)"]
    cells = {"cell1_1": "list1", "cell1_2": "list2", "cell2_1": "list3", "cell2_2": "list2"}
    rows, graph = worked(anova.TWO_WAY, [5, 6], [8, 9], [4, 5], size="2×2", **cells)
    assert rows == [
        ("A df", "1"), ("A MS", "0.5"), ("A SS", "0.5"), ("A F", "1"), ("A p", "0.373901"),
        ("B df", "1"), ("B MS", "24.5"), ("B SS", "24.5"), ("B F", "49"), ("B p", "2.1921ᴇ-3"),
        ("AB df", "1"), ("AB MS", "0.5"), ("AB SS", "0.5"), ("AB F", "1"), ("AB p", "0.373901"),
        ("Errdf", "4"), ("ErrMS", "0.5"), ("ErrSS", "2"),
    ]  # fmt: skip
    assert graph is None
    with pytest.raises(ValueError, match="Dimension"):
        worked(anova.TWO_WAY, [5, 6], [8, 9, 9], [4, 5], size="2×2", **cells)


def test_what_cannot_be_worked_out_says_so() -> None:
    for matrix, message in {
        "": "Invalid", "[[1,2][3]]": "Dimension", "[[1,2]]": "Dimension", "[[1,x][3,4]]": "Invalid",
        "[[1,2]3[4,5]]": "Invalid", "[[0,0][3,4]]": "Stat", "[[-1,2][3,4]]": "Stat",
    }.items():  # fmt: skip
        with pytest.raises(ValueError, match=message):
            worked(anova.CHI, matrix=matrix)
    with pytest.raises(ValueError, match="Too few"):
        worked(anova.ONE_WAY, [1, 2], list1="list1")
    with pytest.raises(ValueError, match="Stat"):  # no spread inside the groups
        worked(anova.ONE_WAY, [1, 1], [2, 2], list1="list1", list2="list2")


_counts = st.integers(1, 60)


@given(st.lists(st.tuples(_counts, _counts, _counts), min_size=2, max_size=4))
def test_the_chi_squared_test_agrees_with_scipy(table: list[tuple[int, int, int]]) -> None:
    text = "[" + "".join(f"[{a},{b},{c}]" for a, b, c in table) + "]"
    rows = dict(worked(anova.CHI, matrix=text)[0])
    expected: Any = stats.chi2_contingency(table, correction=False)
    assert float(rows["χ²"].replace("ᴇ", "e")) == pytest.approx(expected[0], rel=1e-3, abs=1e-6)
    assert float(rows["prob"].replace("ᴇ", "e")) == pytest.approx(expected[1], rel=1e-3, abs=1e-6)


_group = st.lists(st.integers(-20, 20), min_size=2, max_size=6).filter(lambda g: len(set(g)) > 1)


@example([0, 0, 0, 0, 1], [0, 0, 1, 0, 0], [0, 0, 0, 0, 1])
@given(_group, _group, _group)
def test_one_way_anova_agrees_with_scipy(a: list[int], b: list[int], c: list[int]) -> None:
    chosen = {"list1": "list1", "list2": "list2", "list3": "list3"}
    rows = dict(worked(anova.ONE_WAY, a, b, c, **chosen)[0])
    if len({Fraction(sum(group), len(group)) for group in (a, b, c)}) == 1:
        assert (rows["A F"], rows["A p"]) == ("0", "1")  # exactly, where SciPy's rounding gives nan
        return
    expected: Any = stats.f_oneway(a, b, c)
    assert float(rows["A F"].replace("ᴇ", "e")) == pytest.approx(expected[0], rel=1e-3, abs=1e-6)
    assert float(rows["A p"].replace("ᴇ", "e")) == pytest.approx(expected[1], rel=1e-3, abs=1e-6)


# ---- in the application -----------------------------------------------------------------------


def statistics_app(*, handheld: bool) -> ClassPadApp:
    app = started()
    type_entry(app, "[[10,20][30,40]]⇒m")
    type_entry(app, "{1,2,3,4}⇒list1")
    type_entry(app, "{2,3,4,5}⇒list2")
    if handheld:
        app.cassim_action("view:handheld")
    app.show_app(STAT_APP)
    run(app)
    return app


def test_the_wizard_takes_a_stored_matrix_and_draws_the_box_plots() -> None:
    app = statistics_app(handheld=True)
    form: Any = app.stat.open_inference(infer.TEST)
    form.set(infer.COMMAND, anova.CHI)
    assert [box.name for box in form.fields] == ["type", "command"]
    form.on_press("OK")
    boxes: Any = app.screen_form
    boxes.set("matrix", "m")
    boxes.on_press("OK")
    assert app.stat.report is not None
    assert dict(app.stat.report.rows)["χ²"] == "0.7936508"
    app.stat.close_report()
    groups: Any = app.stat.open_inference_boxes(infer.TEST, anova.ONE_WAY, infer.VARIABLE)
    groups.set("list1", "list1")
    groups.set("list2", "list2")
    groups.on_press("OK")
    app.stat.draw_region()
    assert isinstance(app.stat.plot, statgraph.Plot)
    assert app.stat.graph_box.visible


def test_two_way_anovas_table_is_chosen_on_the_first_page() -> None:
    handheld = statistics_app(handheld=True)
    form: Any = handheld.stat.open_inference(infer.TEST)
    form.set(infer.COMMAND, anova.TWO_WAY)
    assert [box.name for box in form.fields] == ["type", "command", "size"]
    form.set("size", "3×3")
    form.on_press("OK")
    cells: Any = handheld.screen_form
    assert len(cells.fields) == 9
    handheld.stat.open_wizard(infer.TEST, anova.TWO_WAY, "3×3")  # << Back keeps the size
    back: Any = handheld.screen_form
    assert back.value("size") == "3×3"

    computer = statistics_app(handheld=False)
    computer.stat.menu("infer:Test")
    page: Any = computer.page
    boxes = [b for b in page.dialogs[-1].content.controls if hasattr(b, "label")]
    command, data, size = boxes
    command.value = anova.TWO_WAY
    command.on_select(None)
    assert (data.visible, size.visible) == (False, True)


# ---- Copy Residual ----------------------------------------------------------------------------


def test_copy_residual_keeps_observed_less_fitted() -> None:
    """ClassPad check 6 AW6: y=0.6·x+2.2 over 2, 4, 5, 4, 5 (FR-STAT-004)."""
    app = started()
    type_entry(app, "{1,2,3,4,5}⇒list1")
    type_entry(app, "{2,4,5,4,5}⇒list2")
    app.show_app(STAT_APP)
    run(app)
    boxes = model.calc_fields(app.stat.editor, "Linear Reg")
    residual = next(box for box in boxes if box.name == "residual")
    assert [c for c, _ in residual.choices][:4] == ["Off", "On", "list1", "list2"]
    values = {box.name: box.default for box in boxes}
    for target, kept in (("list3", "list3"), ("On", "residual")):
        values["residual"] = target
        report = model.calculate(app.stat.editor, "Linear Reg", values)
        app.stat._calculated(report, values)
        run(app)
        assert app.stat.editor.items[kept] == ["-0.8", "0.6", "1", "-0.6", "-0.2"]
        app.stat.close_report()
    with pytest.raises(ValueError, match="Copy Residual"):
        model.calculate(app.stat.editor, "Linear Reg", {**values, "residual": "list2"})


def test_a_perfect_fits_residuals_are_exactly_nought() -> None:
    app = started()
    type_entry(app, "{1,2,3,4}⇒list1")
    type_entry(app, "{0.1,0.4,0.9,1.6}⇒list2")
    app.show_app(STAT_APP)
    run(app)
    values = {"xlist": "list1", "ylist": "list2", "residual": "On"}
    report = model.calculate(app.stat.editor, "Quadratic Reg", values)
    left = model.residuals(app.stat.editor, report, values)
    assert left is not None
    assert [float(item) for item in left[1]] == [0, 0, 0, 0]


def test_the_stat_graphs_follow_graph_format() -> None:
    """The ClassPad numbers a stat graph's axes and draws its grid as Graph Format says (check 6,
    AW1 and AW3; FR-STAT-004)."""
    lists = {"list1": "list1", "list2": "list2"}
    _, boxes = worked(anova.ONE_WAY, [1, 2, 3, 4], [2, 3, 4, 5], **lists)
    _, curve = worked(anova.CHI, matrix="[[10,20][30,40]]")
    assert isinstance(boxes, statgraph.Plot)
    assert isinstance(curve, dist.Region)
    for graph in (boxes, dist.Graph(curve)):
        layer = graph.scene(300, 200, look=START_FORMAT).layer("axes")
        assert layer is not None
        numbers = [shape for shape in layer.shapes if isinstance(shape, Label)]
        assert {"1", "2", "3"} <= {label.text for label in numbers}
        assert all(label.y + label.size <= 200 for label in numbers if label.text in "123")
