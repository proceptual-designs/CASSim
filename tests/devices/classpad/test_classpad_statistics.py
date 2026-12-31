"""Cauchy's Statistics application (slice 8f): the Stat Editor, Calc's One-Variable,
Two-Variable and regressions, and the lists kept in the document (FR-STAT-001, FR-STAT-002).

The forms and orders are from the ClassPad II user's guide and How Do I book; the emulator
checks are rows AG in the evidence repository's simulator-todo.
"""

from __future__ import annotations

import json
import math
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry

from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.statistics import CAL, NAME
from cassim.devices.classpad.ui.app import STAT_APP, ClassPadApp

SQUARES = [Fraction(n * n) for n in range(1, 9)]  # 1, 4, 9, ..., 64


def rows(report: model.Report) -> dict[str, str]:
    return dict(report.rows)


# ---- the calculations ---------------------------------------------------------------------------


def test_one_variable_rows_in_the_device_order_with_school_quartiles() -> None:
    """FR-STAT-001: the order of How Do I p. 59; Q1 and Q3 are the medians of the halves.
    Check 5 AG1 (emulator): every mode has its own `Mode` row, with no ▶ModeStat."""
    report = model.one_variable(SQUARES)
    assert [label for label, _ in report.rows] == [
        "x̄", "Σx", "Σx²", "σx", "sx", "n", "minX", "Q₁", "Med", "Q₃", "maxX",
        *["Mode"] * 8, "ModeN", "ModeF",
    ]  # fmt: skip
    found = rows(report)
    assert (found["x̄"], found["Σx"], found["Σx²"], found["n"]) == ("25.5", "204", "8772", "8")
    assert (found["Q₁"], found["Med"], found["Q₃"]) == ("6.5", "20.5", "42.5")
    assert (found["σx"], found["sx"]) == ("21.12463", "22.58318")
    modes = [value for label, value in report.rows if label == "Mode"]
    assert modes == ["1", "4", "9", "16", "25", "36", "49", "64"]
    assert (found["ModeN"], found["ModeF"]) == ("8", "1")


def test_one_mode_is_shown_and_frequencies_repeat_values() -> None:
    values = [Fraction(v) for v in (4, 5, 6, 6, 7)]
    found = rows(model.one_variable(values))
    assert (found["Mode"], found["ModeN"], found["ModeF"]) == ("6", "1", "2")
    weighted = model.expanded([Fraction(1), Fraction(2)], [Fraction(3), Fraction(1)])
    assert weighted == [1, 1, 1, 2]
    with pytest.raises(ValueError, match="Dimension"):
        model.expanded([Fraction(1)], [Fraction(1), Fraction(2)])


def test_two_variable_rows() -> None:
    xs = [Fraction(v) for v in (1, 2, 3, 4)]
    ys = [Fraction(v) for v in (2, 4, 5, 9)]
    report = model.two_variable(xs, ys)
    assert [label for label, _ in report.rows][:9] == [
        "x̄", "Σx", "Σx²", "σx", "sx", "n", "ȳ", "Σy", "Σy²",
    ]  # fmt: skip
    found = rows(report)
    assert (found["ȳ"], found["Σy"], found["Σy²"], found["Σxy"]) == ("5", "20", "126", "61")
    assert (found["minY"], found["maxY"]) == ("2", "9")


LINE_X = [Fraction(v) for v in (1, 2, 3, 4, 5, 6)]
LINE_Y = [Fraction(v) for v in ("2.1", "3.9", "6.2", "7.8", "10.1", "12.2")]


def test_linear_regression_and_its_two_forms() -> None:
    """a·x+b by default; y=a+b·x swaps the letters (How Do I p. 144). MSe divides by n-2."""
    report = model.regression("Linear Reg", LINE_X, LINE_Y)
    assert report.formula == "y=a·x+b"
    assert [label for label, _ in report.rows] == ["a", "b", "r", "r²", "MSe"]
    found = rows(report)
    assert (found["a"], found["b"], found["MSe"]) == ("2.02", "-0.02", "0.032")
    other = rows(model.regression("Linear Reg", LINE_X, LINE_Y, "y=a+b·x"))
    assert (other["a"], other["b"]) == ("-0.02", "2.02")
    assert report.equation == "2.02·x-0.02"


@pytest.mark.parametrize(
    ("command", "labels"),
    [
        ("MedMed Line", ["a", "b"]),
        ("Quadratic Reg", ["a", "b", "c", "r²", "MSe"]),
        ("Cubic Reg", ["a", "b", "c", "d", "r²", "MSe"]),
        ("Quartic Reg", ["a", "b", "c", "d", "e", "r²", "MSe"]),
        ("Logarithmic Reg", ["a", "b", "r", "r²", "MSe"]),
        ("Exponential Reg", ["a", "b", "r", "r²", "MSe"]),
        ("abExponential Reg", ["a", "b", "r", "r²", "MSe"]),
        ("Power Reg", ["a", "b", "r", "r²", "MSe"]),
        ("Logistic Reg", ["a", "b", "c", "MSe"]),
    ],
)
def test_each_regression_shows_its_rows(command: str, labels: list[str]) -> None:
    """FR-STAT-002: the rows of UG p. 138 for each model."""
    report = model.regression(command, LINE_X, LINE_Y)
    assert [label for label, _ in report.rows] == labels
    assert report.formula == model.REGRESSIONS[command][0]


def test_sinusoidal_reg_on_line_like_data_matches_the_emulator() -> None:
    """Check 5 AG3 (FR-STAT-002): b stops at π/20, not a huge flat wave (a was 84576.694);
    Sinusoidal and Logistic show MSe and no r, abExponential shows r."""
    report = model.regression("Sinusoidal Reg", LINE_X, LINE_Y)
    assert report.rows == (
        ("a", "13.311916"), ("b", "0.1570796"), ("c", "-0.715757"), ("d", "9.1710411"),
        ("MSe", "0.0282358"),
    )  # fmt: skip
    assert [label for label, _ in model.regression("abExponential Reg", LINE_X, LINE_Y).rows][
        2
    ] == "r"
    assert "r" not in rows(model.regression("Logistic Reg", LINE_X, LINE_Y))
    xs = [Fraction(x) for x in range(13)]  # a real wave is still found
    ys = [Fraction(3 * math.sin(0.5 * float(x) + 1) + 2) for x in xs]
    wave = rows(model.regression("Sinusoidal Reg", xs, ys))
    assert (wave["a"], wave["b"], wave["c"], wave["d"]) == ("3", "0.5", "1", "2")


def test_exponential_forms_agree() -> None:
    """a·e^(b·x) and a·b^x are the same curve: b is ln of the other's b."""
    e_form = rows(model.regression("Exponential Reg", LINE_X, LINE_Y))
    ab_form = rows(model.regression("abExponential Reg", LINE_X, LINE_Y))
    assert e_form["a"] == ab_form["a"]
    assert math.isclose(math.exp(float(e_form["b"])), float(ab_form["b"]), rel_tol=1e-6)
    equation = model.regression("Exponential Reg", LINE_X, LINE_Y).equation
    assert "ⅇ^(" in equation  # Euler's number, not the variable e


def test_quadratic_mse_divides_by_n_minus_3() -> None:
    xs = [Fraction(v) for v in (0, 1, 2, 3, 4)]
    ys = [Fraction(v) for v in (1, 2, 5, 9, 17)]
    report = model.regression("Quadratic Reg", xs, ys)
    a, b, c = (float(rows(report)[k]) for k in "abc")
    fitted = [a * float(x) ** 2 + b * float(x) + c for x in xs]
    squares = sum((float(y) - f) ** 2 for y, f in zip(ys, fitted, strict=True))
    assert math.isclose(float(rows(report)["MSe"]), squares / 2, rel_tol=1e-5)


def test_too_few_data_and_mismatched_lists_are_errors() -> None:
    with pytest.raises(ValueError, match="Too few"):
        model.regression("Quadratic Reg", LINE_X[:2], LINE_Y[:2])
    with pytest.raises(ValueError, match="Dimension"):
        model.two_variable(LINE_X, LINE_Y[:3])


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.92433761, "0.9243376"),
        (11.2632141, "11.263214"),
        (-1221.53472, "-1221.535"),
        (92776.8143, "92776.814"),
        (0.0027465, "2.7465ᴇ-3"),
        (-0.00395, "-3.95ᴇ-3"),
        (0.0064814815, "6.4815ᴇ-3"),  # check 5 AG3: the exponent takes the mantissa's room
        (0.0010087412, "1.0087ᴇ-3"),
        (Decimal("7.1512e-509"), "7.15ᴇ-509"),  # check 5 AG12: beyond a float
        (177.8, "177.8"),
        (Fraction(51, 2), "25.5"),
        (9.999999999, "10"),
        (math.nan, "Undefined"),
    ],
)
def test_results_show_nine_characters(value: float | Fraction | Decimal, text: str) -> None:
    """How Do I pp. 59, 144 and UG p. 138: `0.9243376`, `-1221.535`, `2.7465ᴇ-3`; the ᴇ form
    is 9 characters too (emulator, check 5 AG3 and AG12; FR-STAT-002)."""
    assert model.shown(value) == text


# ---- the editor ---------------------------------------------------------------------------------


def test_items_and_numbers_from_the_engines_lists() -> None:
    assert model.items_of("{1,1/3,{2,3},f(1,2)}") == ["1", "1/3", "{2,3}", "f(1,2)"]
    assert model.items_of("{}") == []
    assert model.items_of("list1") is None
    assert model.numbers(["1/3", "-4", "2.5", "√2"]) is not None
    assert model.numbers(["x"]) is None
    assert model.sorted_items(["3", "1/2", "-1"]) == ["-1", "1/2", "3"]
    assert model.sorted_items(["3", "1/2", "-1"], descending=True) == ["3", "1/2", "-1"]


def test_the_cursor_and_the_edit_lines_label() -> None:
    editor = model.StatEditor(items={"list1": ["1", "2"]})
    assert editor.prompt() == "[  1]="
    editor.move(down=-1)
    assert (editor.row, editor.prompt(), editor.current_text()) == (NAME, "list=", "list1")
    editor.move(down=5)
    assert editor.row == 2  # the empty cell after the items, where the next goes
    editor.select(1, CAL)
    assert editor.prompt() == "Cal="
    editor.move(across=3)
    assert (editor.column, editor.first) == (4, 2)  # three columns shown: the view follows
    editor.select(0, 0)
    assert editor.first == 0


def test_set_calculation_fields() -> None:
    """UG p. 134: XList, YList, Freq, Copy Formula, Copy Residual. Linear Reg's form is on the
    results, not here (check 5 AG3)."""
    editor = model.StatEditor()
    one = model.calc_fields(editor, model.ONE_VARIABLE)
    assert [(f.label, f.default) for f in one] == [("XList", "list1"), ("Freq", "1")]
    linear = model.calc_fields(editor, "Linear Reg")
    assert [f.label for f in linear] == [
        "XList", "YList", "Freq", "Copy Formula", "Copy Residual",
    ]  # fmt: skip
    assert linear[1].default == "list2"


def test_calculate_uses_a_frequency_list() -> None:
    editor = model.StatEditor(items={"list1": ["1", "2", "3"], "list2": ["2", "1", "1"]})
    values = {"xlist": "list1", "freq": "list2"}
    report = model.calculate(editor, model.ONE_VARIABLE, values)
    assert rows(report)["n"] == "4"
    assert rows(report)["x̄"] == "1.75"
    assert editor.last is report  # DispStat shows it again
    editor.items["list3"] = ["{1,2}"]
    with pytest.raises(ValueError, match="Invalid data type"):
        model.calculate(editor, model.ONE_VARIABLE, {"xlist": "list3", "freq": "1"})


def test_the_menus_keep_the_device_order() -> None:
    labels = {label: [c.label for c in choices] for label, choices in model.MENUS}
    assert list(labels) == ["Edit", "Calc", "SetGraph", "◆"]
    assert labels["Calc"] == [
        "One-Variable", "Two-Variable", "Regression", "Test", "Interval", "Distribution",
        "Inv. Distribution", "DispStat",
    ]  # fmt: skip
    regression = next(c for c in model.CALC_MENU if c.label == "Regression")
    assert [c.label for c in regression.items] == list(model.REGRESSIONS)


# ---- the app ------------------------------------------------------------------------------------


def run(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def type_cell(app: ClassPadApp, text: str) -> None:
    app.stat.line.value = text
    app.stat.exe()
    run(app)


def test_typing_in_the_stat_editor_stores_the_list_and_leaves_ans() -> None:
    app = started()
    type_entry(app, "7")
    app.show_app(STAT_APP)
    run(app)
    assert app.stat.part is app.body.content
    for text in ("1", "1/2+1", "3"):
        type_cell(app, text)
    assert app.stat.editor.items["list1"] == ["1", "3/2", "3"]
    assert app.stat.editor.row == 3  # the cursor goes down
    type_entry(app, "ans")
    assert app.area.pairs[-1].text == "7"  # the cells left Main's ans alone
    type_entry(app, "list1*2")
    assert app.area.pairs[-1].text == "{2,3,6}"


def test_main_changes_a_list_and_the_editor_shows_it() -> None:
    app = started()
    type_entry(app, "{5,6}=>list2")
    app.show_app(STAT_APP)
    run(app)
    assert app.stat.editor.items["list2"] == ["5", "6"]


def test_a_name_cell_opens_a_list_and_cal_fills_a_column() -> None:
    app = started()
    type_entry(app, "{1,2,3}=>temp")
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(1, NAME)
    type_cell(app, "temp")
    assert app.stat.editor.names[1] == "temp"
    assert app.stat.editor.items["temp"] == ["1", "2", "3"]
    app.stat.tap(2, CAL)
    type_cell(app, "temp^2")
    assert app.stat.editor.items["list3"] == ["1", "4", "9"]
    assert app.stat.editor.formulas["list3"] == "temp^2"
    app.stat.tap(2, NAME)
    type_cell(app, "2bad")
    shell: Any = app.shell
    assert shell.notices[-1] == ("ERROR!", "Invalid name")


def test_a_cell_that_fails_is_an_error_and_changes_nothing() -> None:
    app = started()
    app.show_app(STAT_APP)
    run(app)
    type_cell(app, "1+")
    shell: Any = app.shell
    assert shell.notices[-1][0] == "ERROR!"
    assert app.stat.editor.items.get("list1", []) == []


def test_edit_menu_sort_delete_and_clear() -> None:
    app = started()
    type_entry(app, "{3,1,2}=>list1")
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("sort_up")
    run(app)
    assert app.stat.editor.items["list1"] == ["1", "2", "3"]
    app.stat.tap(0, 0)
    app.stat.menu("delete_cell")
    run(app)
    assert app.stat.editor.items["list1"] == ["2", "3"]
    app.stat.menu("clear_all")
    run(app)
    type_entry(app, "list1")
    assert app.area.pairs[-1].text == "list1"


def test_one_variable_shows_stat_calculation_in_computer_view() -> None:
    app = started()
    type_entry(app, "{1,4,9,16,25,36,49,64}=>list1")
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("calc:One-Variable")
    page: Any = app.page
    dialog = page.dialogs[-1]
    ok = dialog.actions[-1]
    ok.on_click(None)
    assert app.stat.report is not None
    assert rows(app.stat.report)["Q₃"] == "42.5"
    assert page.dialogs[-1].title.value == model.TITLE
    app.stat.close_report()
    assert app.stat.report is None
    app.stat.menu("disp_stat")
    assert app.stat.report is not None


def test_a_regression_copies_its_formula_to_a_graph_line() -> None:
    app = started()
    type_entry(app, "{1,2,3,4}=>list1")
    type_entry(app, "{3,5,7,9}=>list2")
    app.show_app(STAT_APP)
    run(app)
    app.stat.open_calc("Linear Reg")
    page: Any = app.page
    dialog = page.dialogs[-1]
    boxes = dialog.content.controls
    copy = next(box for box in boxes if getattr(box, "label", "") == "Copy Formula")
    copy.value = "y1"
    dialog.actions[-1].on_click(None)
    run(app)
    assert app.stat.report is not None
    assert rows(app.stat.report) == {"a": "2", "b": "1", "r": "1", "r²": "1", "MSe": "0"}
    assert app.graph.named("y1").expression == "2·x+1"
    type_entry(app, "y1(10)")
    assert app.area.pairs[-1].text == "21"


def test_linear_regs_form_is_chosen_on_the_results_and_remembered() -> None:
    """Check 5 AG3 and AG9 (FR-STAT-002): the results' drop-down works Linear Reg out again in
    the other form; the next Linear Reg and its Copy Formula use it."""
    app = started()
    type_entry(app, "{1,2,3,4,5,6}=>list1")
    type_entry(app, "{2.1,3.9,6.2,7.8,10.1,12.2}=>list2")
    app.show_app(STAT_APP)
    run(app)
    page: Any = app.page
    app.stat.open_calc("Linear Reg")
    page.dialogs[-1].actions[-1].on_click(None)
    run(app)
    results = page.dialogs[-1]
    forms = results.content.controls[1]
    assert forms.value == "y=a·x+b"
    assert [option.key for option in forms.options] == list(model.LINEAR_FORMS)
    forms.value = "y=a+b·x"
    forms.on_select(SimpleNamespace(control=forms))
    assert app.stat.report is not None
    assert (rows(app.stat.report)["a"], rows(app.stat.report)["b"]) == ("-0.02", "2.02")
    assert results.content.controls[1].value == "y=a+b·x"
    assert results.content.controls[2].value == "a =-0.02"
    app.stat.close_report()
    app.stat.open_calc("Linear Reg")
    dialog = page.dialogs[-1]
    copy = next(b for b in dialog.content.controls if getattr(b, "label", "") == "Copy Formula")
    copy.value = "y1"
    dialog.actions[-1].on_click(None)
    run(app)
    assert app.graph.named("y1").expression == "-0.02+2.02·x"


def test_the_handheld_view_draws_the_editor_and_the_result_box() -> None:
    app = started()
    app.cassim_action("view:handheld")
    type_entry(app, "{2,4}=>list1")
    app.show_app(STAT_APP)
    run(app)
    assert app.stat.grid.controls  # the name row, then the data rows
    form: Any = app.stat.open_calc(model.ONE_VARIABLE)
    assert form is app.screen_form
    assert form.hint == model.ONE_VARIABLE
    form.on_press("OK")
    assert app.stat.report is not None
    assert app.stat.report_box.visible
    app.press(app_key("exe"))
    assert app.stat.report is None


def test_the_list_scrolls_to_the_cell_being_typed_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """FR-STAT-001: after EXE down a list the next cell was out of sight (Pixel 6)."""
    app = started()
    app.cassim_action("view:handheld")
    app.show_app(STAT_APP)
    run(app)
    offsets: list[float] = []

    async def scroll_to(*, offset: float, duration: int) -> None:
        offsets.append(offset)

    follow = app.stat.follow
    monkeypatch.setattr(app.stat.grid, "scroll_to", scroll_to)
    row: Any = app.stat.grid.controls[0]
    height = row.controls[0].height
    follow.room = 4 * height
    for n in range(6):
        type_cell(app, str(n))
    run(app)
    assert app.stat.editor.row == 6
    assert offsets[-1] == pytest.approx(3 * height)  # rows 4 to 7 of the list
    follow.at, offsets[:] = 0.0, []  # scrolled away to read: a redraw leaves it there
    app.refresh()
    run(app)
    assert offsets == []


def app_key(action: str) -> Any:
    from cassim.devices.classpad import keyboards as kb  # noqa: PLC0415

    return kb.Key("EXE", "", 1, action=action)


def test_the_lists_are_kept_in_the_document() -> None:
    app = started()
    app.show_app(STAT_APP)
    run(app)
    for text in ("2", "4"):
        type_cell(app, text)
    app.stat.tap(1, CAL)
    type_cell(app, "list1+1")
    text = app._dump("Data")
    kept = json.loads(text)["statistics"]
    assert kept == {"lists": {"list1": ["2", "4"], "list2": ["3", "5"]},
                    "formulas": {"list2": "list1+1"}}  # fmt: skip
    again = started({})
    asyncio_load(again, text)
    assert again.stat.editor.items["list2"] == ["3", "5"]
    type_entry(again, "mean(list1)")
    assert again.area.pairs[-1].text == "3"


def asyncio_load(app: ClassPadApp, text: str) -> None:
    import asyncio  # noqa: PLC0415

    asyncio.run(app._load_saved(text, "Data"))


@pytest.mark.parametrize(
    ("command", "xs", "ys"),
    [
        ("Logistic Reg", range(2000, 2006), (10, 20, 40, 60, 75, 80)),  # it overflowed
        ("Exponential Reg", (1, 2, 3), (-1, 2, 3)),  # ln of -1: the message was the list
        ("Power Reg", (1, 2, 3), (-1, 2, 3)),
        ("Logarithmic Reg", (0, 2, 3), (1, 2, 3)),
        ("Linear Reg", (1, 1, 1), (1, 2, 3)),  # one x: the message was `1`
    ],
)
def test_data_a_regression_cannot_take_is_invalid_data(command: str, xs: Any, ys: Any) -> None:
    """Review fix: a fit that fails gives the device's kind of message, not Python's
    (FR-STAT-002)."""
    with pytest.raises(ValueError, match=r"^Invalid data$"):
        model.regression(command, [Fraction(x) for x in xs], [Fraction(y) for y in ys])


def test_copy_formula_keeps_a_tiny_coefficient_to_significant_figures() -> None:
    """Review fix: a was rounded to 12 decimal places, so 4.18ᴇ-41 became 0 in y1 (FR-STAT-002)."""
    xs = [Fraction(x) for x in range(2000, 2006)]
    ys = [Fraction(100 * 1.05**k) for k in range(6)]
    equation = model.regression("Exponential Reg", xs, ys).equation
    assert equation.startswith("(4.182171")
    assert "ᴇ-41)·ⅇ^(0.04879016416" in equation
    assert model._exact(-5e-7) == "-(5ᴇ-7)"
    assert model._exact(2.0) == "2"
    assert model._exact(-1221.5347) == "-1221.5347"
    small = model.regression("Linear Reg", xs[:4], [x / 1000 - Fraction(5, 10**7) for x in xs[:4]])
    assert small.equation == "0.001·x-(5ᴇ-7)"


def test_a_copied_formula_with_an_exponent_graphs() -> None:
    app = started()
    type_entry(app, "{2000,2001,2002,2003}=>list1")
    type_entry(app, "{100,105,110.25,115.7625}=>list2")
    app.show_app(STAT_APP)
    run(app)
    app.stat.open_calc("Exponential Reg")
    page: Any = app.page
    dialog = page.dialogs[-1]
    copy = next(b for b in dialog.content.controls if getattr(b, "label", "") == "Copy Formula")
    copy.value = "y1"
    dialog.actions[-1].on_click(None)
    run(app)
    assert "ᴇ-" in app.graph.named("y1").expression
    type_entry(app, "approx(y1(2003))")
    assert app.area.pairs[-1].text.startswith("115.76")


def fix_two(app: ClassPadApp) -> None:
    page: Any = app.page
    app.settings_action("basic_format")
    dialog = page.dialogs[-1]
    number, _angle, _complex, decimal_box = dialog.content.controls[:4]
    decimal_box.value, number.value = True, "fix2"
    dialog.actions[-1].on_click(None)


def test_the_stat_editor_keeps_full_values_under_a_rounding_number_format() -> None:
    """Review fix: Fix 2 rounded the cells' items, and editing a cell or Cal wrote the rounded
    values back to the list (FR-STAT-001)."""
    app = started()
    fix_two(app)
    type_entry(app, "{1.23456,2.5}=>list1")
    app.show_app(STAT_APP)
    run(app)
    assert app.stat.editor.items["list1"] == ["1.23456", "2.5"]
    assert app.stat.editor.shown_item("list1", 0) == "1.23"  # the cell as Fix 2 shows it
    assert model.numbers(app.stat.editor.items["list1"]) == [Fraction("1.23456"), Fraction(5, 2)]
    app.stat.tap(0, 1)
    type_cell(app, "7.891")
    app.stat.tap(1, CAL)
    type_cell(app, "list1*2")
    assert app.stat.editor.items["list2"] == ["2.46912", "15.782"]
    type_entry(app, "list1[1]")
    assert app.area.pairs[-1].full == "1.23456"
    report = model.calculate(app.stat.editor, model.ONE_VARIABLE, {"xlist": "list1"})
    assert dict(report.rows)["Σx"] != "9.12"  # 9.12456, shown by Statistics' own rounding


def test_a_reopened_document_keeps_the_stat_editors_change_over_mains() -> None:
    """Review fix: the saved lists were stored before Main's entries ran again, so Main's
    `{1,2,3}⇒list1` undid a later Stat Editor change on reopening (FR-DOC-010)."""
    app = started()
    type_entry(app, "{1,2,3}=>list1")
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(0, 1)
    type_cell(app, "5")
    text = app._dump("Data")
    again = started({})
    asyncio_load(again, text)
    assert again.stat.editor.items["list1"] == ["1", "5", "3"]
    type_entry(again, "list1")
    assert again.area.pairs[-1].text == "{1,5,3}"


def test_a_list_main_changed_after_the_stat_editor_is_kept() -> None:
    """The lists kept are the engine's when saved, even when Statistics was not opened again
    after Main changed one."""
    app = started()
    app.show_app(STAT_APP)
    run(app)
    type_cell(app, "4")
    app.show_app("main")
    run(app)
    type_entry(app, "{7,8}=>list1")
    text = app._dump("Data")
    assert json.loads(text)["statistics"]["lists"]["list1"] == ["7", "8"]
    again = started({})
    asyncio_load(again, text)
    type_entry(again, "list1")
    assert again.area.pairs[-1].text == "{7,8}"


def test_a_reopened_sequence_and_sheet_can_use_mains_variables() -> None:
    """Review fix: the sequences were compiled and the sheet worked out before Main's entries
    ran again, so a formula using Main's variable failed (FR-DOC-010)."""
    from cassim.devices.classpad import sequence_editor as seq_model  # noqa: PLC0415
    from cassim.devices.classpad.ui.app import SEQ_APP, SHEET_APP  # noqa: PLC0415

    app = started()
    type_entry(app, "2=>r")
    app.show_app(SEQ_APP)
    run(app)
    view = app.seq
    view.boxes[seq_model.RECURSIVE, 0, -1].value = "r·aₙ"
    view.focus = (0, -1)
    view.exe()
    run(app)
    assert view.editor.recursive[0].compiled is not None
    app.show_app(SHEET_APP)
    run(app)
    app.sheet.cursor.go((0, 0))
    app.sheet.line.value = "=r+1"
    app.sheet.exe()
    run(app)
    assert app.sheet.sheet.cells[0, 0].shown == "3"
    text = app._dump("Data")
    again = started({})
    shell: Any = again.shell
    before = len(shell.notices)
    asyncio_load(again, text)
    assert len(shell.notices) == before  # no Invalid data type
    assert again.seq.editor.recursive[0].compiled is not None
    assert again.sheet.sheet.cells[0, 0].shown == "3"


def test_a_tap_below_a_lists_end_selects_the_cell_after_it() -> None:
    """Review fix: a tap five rows below a two-item list typed into the cell after the items
    while the cursor showed the tapped one (FR-STAT-001)."""
    app = started()
    type_entry(app, "{1,2}=>list1")
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(0, 6)
    assert app.stat.editor.row == 2
    type_cell(app, "9")
    assert app.stat.editor.items["list1"] == ["1", "2", "9"]
    assert app.stat.editor.row == 3


def test_insert_cell_delete_column_and_close_list() -> None:
    """Check 5 AG4 (FR-STAT-001): Insert Cell puts in Undefined; Delete Column empties the
    column and keeps its name; Close List leaves an empty name cell and keeps the list, which
    its name brings back."""
    app = started()
    type_entry(app, "{1,2,3}=>list1")
    type_entry(app, "{4,5}=>list2")
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(0, 1)
    app.stat.menu("insert_cell")
    run(app)
    assert app.stat.editor.items["list1"] == ["1", "Undefined", "2", "3"]
    app.stat.tap(1, 0)
    app.stat.menu("delete_column")
    run(app)
    assert app.stat.editor.names[1] == "list2"
    assert app.stat.editor.items["list2"] == []
    app.stat.tap(0, 0)
    app.stat.menu("close_list")
    run(app)
    assert app.stat.editor.names[0] == ""
    assert ("", "") not in model.list_choices(app.stat.editor)
    type_entry(app, "list1")
    assert app.area.pairs[-1].text == "{1,Undefined,2,3}"  # the variable is kept
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(0, 0)  # a closed column has no cells: the name box (check 6 AP12)
    assert app.stat.editor.row == NAME
    type_cell(app, "7")  # not a name
    assert app.stat.editor.names[0] == ""
    app.stat.tap(0, NAME)
    type_cell(app, "list1")
    assert app.stat.editor.items["list1"] == ["1", "Undefined", "2", "3"]


def test_a_list_can_be_shown_in_two_columns() -> None:
    """Check 5 AG5 (FR-STAT-001): list2 typed in list1's name cell while list2 is shown is no
    error; both columns show list2, and a change in one shows in the other."""
    app = started()
    type_entry(app, "{4,5}=>list2")
    app.show_app(STAT_APP)
    run(app)
    app.stat.tap(0, NAME)
    type_cell(app, "list2")
    shell: Any = app.shell
    assert not shell.notices or shell.notices[-1][1] != "Invalid name"
    assert app.stat.editor.names[:2] == ["list2", "list2"]
    app.stat.tap(0, 0)
    type_cell(app, "9")
    assert app.stat.editor.shown_item("list2", 0) == "9"  # the one list, in both columns
    assert [n for n, _ in model.list_choices(app.stat.editor)][:2] == ["list2", "list3"]


def test_a_typed_decimal_stays_a_decimal_in_standard() -> None:
    """Check 5 AG6 (FR-STAT-001): in Standard a cell typed `1.5` stays 1.5 (not 3/2), `1/3+1`
    gives 4/3, and a list stored from Main shows its decimals as fractions (2.1 as 21/10)."""
    assert model.list_text(["1.5", "-2.5ᴇ-3", "1/3+1", "21/10"]) == (
        "{approx(1.5),approx(-2.5ᴇ-3),1/3+1,21/10}"
    )
    app = started()
    type_entry(app, "{2.1,3}=>list2")
    app.show_app(STAT_APP)
    run(app)
    assert app.stat.editor.items["list2"] == ["21/10", "3"]
    for text in ("1.5", "1/3+1", "2"):
        type_cell(app, text)
    assert app.stat.editor.items["list1"] == ["1.5", "4/3", "2"]  # 1.5 kept on a later store
    report = model.calculate(app.stat.editor, model.ONE_VARIABLE, {"xlist": "list1"})
    assert rows(report)["Σx"] == "4.8333333"


def test_the_emulators_messages_and_a_two_point_regression() -> None:
    """Check 5 AG7 (FR-STAT-002): lists of different lengths are Invalid Dimension, a list
    holding `x` is Undefined Variable, and two points calculate with MSe left blank."""
    editor = model.StatEditor(
        items={"list1": ["1", "2", "3"], "list2": ["3", "5"], "list3": ["1", "x"]}
    )
    with pytest.raises(ValueError, match=r"^Invalid Dimension$"):
        model.calculate(editor, model.TWO_VARIABLE, {"xlist": "list1", "ylist": "list2"})
    with pytest.raises(ValueError, match=r"^Undefined Variable$"):
        model.calculate(editor, model.ONE_VARIABLE, {"xlist": "list3"})
    two = model.regression("Linear Reg", [Fraction(0), Fraction(1)], [Fraction(1), Fraction(3)])
    assert two.rows == (("a", "2"), ("b", "1"), ("r", "1"), ("r²", "1"), ("MSe", ""))


def test_typing_on_a_selected_cell_replaces_its_entry() -> None:
    """Check 5 AG11 (FR-STAT-001): a cell holding 3, selected, then 1 on the keypad gives 1,
    not 31. The entry shows faintly in the empty edit line; EXE alone keeps it, Backspace edits
    it."""
    from cassim.devices.classpad import keyboards as kb  # noqa: PLC0415

    app = started()
    type_entry(app, "{3,5}=>list1")
    app.show_app(STAT_APP)
    run(app)
    view = app.stat
    view.tap(0, 0)
    assert (view.line.value, view.line.hint_text, view.fresh) == ("", "3", True)
    view.press(kb.Key("1", "1"))
    assert (view.line.value, view.line.hint_text) == ("1", None)
    view.exe()
    run(app)
    assert view.editor.items["list1"] == ["1", "5"]
    assert view.line.hint_text == "5"  # the next cell's entry
    view.exe()  # EXE alone keeps it and moves down
    run(app)
    assert view.editor.items["list1"] == ["1", "5"]
    assert view.editor.row == 2
    view.tap(0, 1)
    view.press(kb.Key("⌫", action=kb.BACKSPACE))
    assert view.line.value == ""  # 5 put in the line, then its last character deleted
    view.press(kb.Key("7", "7"))
    view.exe()
    run(app)
    assert view.editor.items["list1"] == ["1", "7"]
    view.tap(0, NAME)
    assert view.line.hint_text == "list1"


def test_an_exponential_reg_with_a_beyond_a_float_calculates_and_graphs() -> None:
    """Check 5 AG12 (FR-STAT-002): years 2000 to 2005 give a = 7.15ᴇ-509, not Invalid data;
    the fit is kept in logs, and the copied formula carries ln a in the power so it graphs."""
    xs = [Fraction(x) for x in range(2000, 2006)]
    ys = [Fraction(y) for y in (3, 5, 9, 16, 30, 55)]
    report = model.regression("Exponential Reg", xs, ys)
    assert report.rows == (
        ("a", "7.15ᴇ-509"), ("b", "0.5855499"), ("r", "0.9995229"), ("r²", "0.999046"),
        ("MSe", "1.4324ᴇ-3"),
    )  # fmt: skip
    assert report.equation.startswith("ⅇ^(0.5855499152")
    assert report.curve is not None
    assert math.isclose(report.curve(2003), 16.563, rel_tol=1e-4)
    ab = rows(model.regression("abExponential Reg", xs, ys))
    assert (ab["a"], ab["b"], ab["r"]) == ("7.15ᴇ-509", "1.7959784", "0.9995229")
    app = started()
    type_entry(app, "{2000,2001,2002,2003,2004,2005}=>list1")
    type_entry(app, "{3,5,9,16,30,55}=>list2")
    app.show_app(STAT_APP)
    run(app)
    app.stat.open_calc("Exponential Reg")
    page: Any = app.page
    dialog = page.dialogs[-1]
    copy = next(b for b in dialog.content.controls if getattr(b, "label", "") == "Copy Formula")
    copy.value = "y1"
    dialog.actions[-1].on_click(None)
    run(app)
    compiled = app.graph.named("y1").compiled
    assert compiled is not None
    assert math.isclose(compiled(2003.0), 16.563, rel_tol=1e-4)  # the graph's floats draw it
