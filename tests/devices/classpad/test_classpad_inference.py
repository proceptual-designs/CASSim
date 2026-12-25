"""Cauchy's Statistics app: Calc ▸ Test and Calc ▸ Interval (slice 8i; FR-STAT-004,
FR-DEV-009).

The guide's examples (Examples booklet 0702 and 0708) and CASSim's own mpmath inference
(`core.compat.inference`) are the checks; the emulator rows are AJ in the evidence repository's
simulator-todo.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_statistics import run

from cassim.core.compat import inference as exact
from cassim.device.keys import Binding
from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import inference as infer
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.ui.app import STAT_APP
from cassim.graph.scene import Fill

LISTS = model.LISTS


def rows(
    name: str, data: str = infer.VARIABLE, columns: infer.Columns | None = None, **values: str
) -> dict[str, str]:
    return dict(infer.calculate(name, data, values, columns or {}).report.rows)


def near(text: str, wanted: float) -> bool:
    """As shown: 9 characters, so up to 5 in the 7th decimal place off (`ᴇ` is the exponent)."""
    return math.isclose(float(text.replace("ᴇ", "e")), wanted, rel_tol=1e-6, abs_tol=6e-7)


def column(*values: float) -> list[Fraction]:
    return [Fraction(v) for v in values]


# ---- the lists and the boxes -----------------------------------------------------------------


def test_the_lists_and_the_first_page() -> None:
    """The guide's lists (pp. 141-144). The χ² tests and the ANOVAs are not built: they keep
    their places, greyed rather than hidden (SDD-15; Simon, 2026-12-15)."""
    assert [c.name for c in infer.TESTS] == [
        "One-Sample Z-Test", "Two-Sample Z-Test", "One-Prop Z-Test", "Two-Prop Z-Test",
        "One-Sample t-Test", "Two-Sample t-Test", "Linear Reg t-Test", "χ² Test", "χ² GOF Test",
        "Two-Sample F-Test", "One-Way ANOVA", "Two-Way ANOVA",
    ]  # fmt: skip
    assert [c.name for c in infer.INTERVALS] == [
        "One-Sample Z Int", "Two-Sample Z Int", "One-Prop Z Int", "Two-Prop Z Int",
        "One-Sample t Int", "Two-Sample t Int",
    ]  # fmt: skip
    command, data = infer.first_fields(infer.TEST)
    assert (command.default, data.label, data.default) == ("One-Sample Z-Test", "Data", "List")
    greyed = ("χ² Test", "χ² GOF Test", "One-Way ANOVA", "Two-Way ANOVA")
    assert command.greyed == greyed
    assert not set(greyed) & set(infer.COMMANDS)  # nothing to work out
    assert command.problem("χ² Test") == "Test: choose one of the options"
    assert infer.first_fields(infer.INTERVAL)[0].greyed == ()


def test_the_boxes_for_variable_and_list() -> None:
    def labels(name: str, data: str = infer.VARIABLE) -> list[str]:
        return [f.label for f in infer.fields(name, data, LISTS)]

    assert labels("One-Sample Z-Test") == ["μ condition", "μ₀", "σ", "x̄", "n"]
    assert labels("One-Sample Z-Test", infer.LIST) == ["μ condition", "μ₀", "σ", "List", "Freq"]
    assert labels("One-Sample Z Int", infer.LIST) == ["C-Level", "σ", "List", "Freq"]
    assert labels("One-Prop Z Int", infer.LIST) == ["C-Level", "x", "n"]  # no list form
    assert labels("Two-Sample t-Test") == [
        "μ1 condition", "x̄₁", "sx₁", "n₁", "x̄₂", "sx₂", "n₂", "Pooled",
    ]  # fmt: skip
    assert labels("Two-Sample Z Int", infer.LIST) == [
        "C-Level", "σ₁", "σ₂", "List(1)", "Freq(1)", "List(2)", "Freq(2)",
    ]  # fmt: skip
    assert labels("Linear Reg t-Test")[1:] == ["XList", "YList", "Freq"]
    conditions = infer.fields("One-Prop Z-Test", infer.VARIABLE, LISTS)[0]
    assert [c for c, _ in conditions.choices] == ["≠", "<", ">"]


def test_every_number_box_starts_empty() -> None:
    """ClassPad check 5 AJ2: no x̄ 0, n 1, σ 1, μ₀ 0 or C-Level 0.95; the conditions start
    at ≠, the lists at list1, Freq at 1 and Pooled at Off (FR-STAT-004)."""
    for name in infer.COMMANDS:
        for data in (infer.VARIABLE, infer.LIST):
            for box in infer.fields(name, data, LISTS):
                if box.choices:
                    assert box.default, (name, box.name)
                else:
                    assert box.default == "", (name, box.name)
    pooled = infer.fields("Two-Sample t-Test", infer.LIST, LISTS)[-1]
    assert (pooled.label, pooled.default) == ("Pooled", "Off")


# ---- the guide's examples ----------------------------------------------------------------------


def test_one_sample_z_test_as_the_booklet() -> None:
    """Ex 0702: x̄ 24.5, n 48, σ 3 against μ₀ 0."""
    found = rows("One-Sample Z-Test", cond="≠", mu0="0", sigma="3", mean="24.5", n="48")
    assert list(found)[:3] == ["μ≠", "z", "prob"]
    assert (found["μ≠"], found["z"], found["prob"]) == ("0", "56.580326", "0")
    assert (found["x̄"], found["n"]) == ("24.5", "48")


def test_one_sample_z_interval_as_the_booklet() -> None:
    """Ex 0708: Lower 296.63288, Upper 301.43379 for x̄ 299.03333, σ 3, n 6."""
    data = {"list1": column(297.5, 300.2, 298.4, 301.1, 297.9, 299.1)}
    found = rows(
        "One-Sample Z Int", infer.LIST, data, level="0.95", sigma="3", list="list1", freq="1"
    )
    assert list(found) == ["Lower", "Upper", "x̄", "sx", "n"]
    assert near(found["x̄"], 299.03333)
    assert near(found["Lower"], 299.0333333 - 1.959964 * 3 / math.sqrt(6))
    typed = rows("One-Sample Z Int", level="0.95", sigma="3", mean="897.1/3", n="6")
    assert (typed["Lower"], typed["Upper"]) == ("296.63288", "301.43379")
    assert "sx" not in typed


# ---- against CASSim's mpmath inference -----------------------------------------------------------


def test_the_mean_tests_agree_with_mpmath() -> None:
    sample = exact.Sample(3.0, 1.5811388300841898, 5)
    data = {"list1": column(1, 2, 3, 4, 5), "list2": column(2, 4, 4, 5, 7, 8)}
    for condition, alternative in (("≠", 0), ("<", -1), (">", 1)):
        t, p = exact.mean_test(sample, 2, degrees=4, alternative=alternative)
        found = rows("One-Sample t-Test", infer.LIST, data, cond=condition, mu0="2",
                     list="list1", freq="1")  # fmt: skip
        assert near(found["t"], t)
        assert near(found["prob"], p)
        assert found["df"] == "4"
        z, p = exact.mean_test(sample, 2, alternative=alternative)
        found = rows("One-Sample Z-Test", cond=condition, mu0="2", sigma="1.5811388300841898",
                     mean="3", n="5")  # fmt: skip
        assert near(found["z"], z)
        assert near(found["prob"], p)
    second = exact.Sample(5.0, math.sqrt(4.8), 6)
    for pooled in (False, True):
        t, p, df = exact.two_sample_mean_test(sample, second, 0, pooled=pooled)
        found = rows("Two-Sample t-Test", infer.LIST, data, cond="≠", list1="list1",
                     freq1="1", list2="list2", freq2="1",
                     pooled="On" if pooled else "Off")  # fmt: skip
        assert near(found["t"], t)
        assert near(found["prob"], p)
        assert near(found["df"], df)
        assert ("sp" in found) is pooled
        low, high, *_ = exact.two_sample_mean_interval(sample, second, 0.9, pooled=pooled)
        found = rows("Two-Sample t Int", infer.LIST, data, level="0.9", list1="list1",
                     freq1="1", list2="list2", freq2="1",
                     pooled="On" if pooled else "Off")  # fmt: skip
        assert near(found["Lower"], low)
        assert near(found["Upper"], high)


def test_the_proportions_agree_with_mpmath() -> None:
    z, p = exact.proportion_test(42, 100, 0.5, alternative=-1)
    found = rows("One-Prop Z-Test", cond="<", p0="0.5", x="42", n="100")
    assert near(found["z"], z)
    assert near(found["prob"], p)
    assert found["p̂"] == "0.42"
    z, p = exact.two_proportion_test(42, 100, 30, 90)
    found = rows("Two-Prop Z-Test", cond="≠", x1="42", n1="100", x2="30", n2="90")
    assert near(found["z"], z)
    assert near(found["prob"], p)
    low, high, _ = exact.proportion_interval(42, 100, 0.95)
    found = rows("One-Prop Z Int", level="0.95", x="42", n="100")
    assert near(found["Lower"], low)
    assert near(found["Upper"], high)
    low, high, _ = exact.two_proportion_interval(42, 100, 30, 90, 0.95)
    found = rows("Two-Prop Z Int", level="0.95", x1="42", n1="100", x2="30", n2="90")
    assert near(found["Lower"], low)
    assert near(found["Upper"], high)


def test_linear_reg_and_f_tests_agree_with_mpmath() -> None:
    xs, ys = (1, 2, 3, 4, 5, 6), (2.1, 3.9, 6.2, 7.8, 10.1, 12.2)
    data = {"list1": column(*xs), "list2": column(*ys)}
    t, p, _, a, b, se = exact.regression_slope_test(xs, ys)
    found = rows("Linear Reg t-Test", infer.LIST, data, cond="≠", xlist="list1",
                 ylist="list2", freq="1")  # fmt: skip
    assert near(found["t"], t)
    assert near(found["prob"], p)
    assert (found["df"], found[f"β&{infer.RHO}≠"]) == ("4", "0")
    assert near(found["a"], a)
    assert near(found["b"], b)
    assert near(found["se"], se)
    first, second = exact.Sample(0, 2.0, 10), exact.Sample(0, 1.5, 12)
    f, p, _, _ = exact.f_test(first, second, alternative=1)
    found = rows("Two-Sample F-Test", cond=">", sx1="2", n1="10", sx2="1.5", n2="12")
    assert near(found["F"], f)
    assert near(found["prob"], p)


def test_f_test_from_lists_adds_the_means() -> None:
    """FR-STAT-004, ClassPad check 5 AJ5: typed values give no x̄ rows; from lists (1 to 6,
    and 2.1 to 12.2) x̄₁ and x̄₂ come after prob, before sx₁ and sx₂, as on the emulator."""
    typed = rows("Two-Sample F-Test", cond="≠", sx1="3", n1="10", sx2="2", n2="12")
    assert list(typed) == ["σ1≠", "F", "prob", "sx₁", "sx₂", "n₁", "n₂"]
    assert (typed["F"], typed["prob"]) == ("2.25", "0.2055789")
    lists = {"list1": column(1, 2, 3, 4, 5, 6), "list2": column(2.1, 3.9, 6.2, 7.8, 10.1, 12.2)}
    found = rows(
        "Two-Sample F-Test", infer.LIST, lists,
        cond="≠", list1="list1", freq1="1", list2="list2", freq2="1",
    )  # fmt: skip
    assert list(found) == ["σ1≠", "F", "prob", "x̄₁", "x̄₂", "sx₁", "sx₂", "n₁", "n₂"]
    assert [found[k] for k in ("F", "prob", "x̄₁", "x̄₂", "sx₁", "sx₂", "n₁", "n₂")] == [
        "0.2446355", "0.1484413", "3.5", "7.05", "1.8708287", "3.7824595", "6", "6",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("One-Sample Z-Test", {"cond": "≠", "mu0": "0", "sigma": "0", "mean": "1", "n": "4"}),
        ("One-Prop Z-Test", {"cond": "≠", "p0": "0.5", "x": "12", "n": "10"}),
        ("One-Prop Z Int", {"level": "1.2", "x": "4", "n": "10"}),
        ("One-Prop Z Int", {"level": "0.95", "x": "120", "n": "100"}),
        ("One-Sample t Int", {"level": "0.95", "mean": "1", "sx": "2", "n": "1"}),
        # review fix: n = 1 leaves t no degrees of freedom (it showed the message `0`)
        ("One-Sample t-Test", {"cond": "≠", "mu0": "0", "mean": "1", "sx": "2", "n": "1"}),
        ("One-Sample Z Int", {"level": "0.95", "sigma": "1", "mean": "x", "n": "4"}),
    ],
)
def test_a_box_that_will_not_do(name: str, values: dict[str, str]) -> None:
    """ClassPad check 5 AJ6: σ 0, C-Level 1.2 and x above n read "Stat Calculation"."""
    with pytest.raises(ValueError, match=r"^Stat Calculation$"):
        infer.calculate(name, infer.VARIABLE, values, {})


def test_a_one_value_list_for_t_int() -> None:
    """ClassPad check 5 AJ6: One-Sample t Int on a one-value list reads "Stat Calculation"."""
    with pytest.raises(ValueError, match=r"^Stat Calculation$"):
        infer.calculate(
            "One-Sample t Int",
            infer.LIST,
            {"level": "0.95", "list": "list6", "freq": "1"},
            {"list6": column(5)},
        )


def test_a_list_that_will_not_do() -> None:
    with pytest.raises(ValueError, match="Dimension mismatch"):
        infer.calculate(
            "Linear Reg t-Test",
            infer.LIST,
            {"cond": "≠", "xlist": "list1", "ylist": "list2", "freq": "1"},
            {"list1": column(1, 2, 3), "list2": column(1, 2)},
        )


# ---- the graphs ----------------------------------------------------------------------------------


def shaded(result: dist.Result) -> list[Fill]:
    assert result.region is not None
    layer = dist.Graph(result.region).scene(300, 200).layer("curves")
    assert layer is not None
    return [s for s in layer.shapes if isinstance(s, Fill)]


def test_a_tests_graph_shades_its_p_value() -> None:
    values = {"mu0": "0", "sigma": "1", "mean": "0.3", "n": "25"}
    both = infer.calculate("One-Sample Z-Test", "Variable", {"cond": "≠", **values}, {})
    assert len(shaded(both)) == 2  # both tails
    upper = infer.calculate("One-Sample Z-Test", "Variable", {"cond": ">", **values}, {})
    assert len(shaded(upper)) == 1
    assert upper.region is not None
    assert upper.region.caption == "z=1.5 p=0.0668072"
    huge = infer.calculate(
        "One-Sample Z-Test",
        "Variable",
        {"cond": "≠", "mu0": "0", "sigma": "3", "mean": "24.5", "n": "48"},
        {},
    )
    assert huge.region is not None
    assert shaded(huge) == []  # ClassPad check 5 AJ7: z = 56.58 is off the window


def test_a_z_tests_window_stays_put() -> None:
    """ClassPad check 5 AJ7 (FR-STAT-004): ≠ shades both tails beyond ±z; with z = 56.58 the
    window stays at -3.7 to 3.7, nothing is shaded, and the caption still reads z and p."""
    values = {"cond": "≠", "mu0": "0", "sigma": "1", "mean": "0.5", "n": "10"}
    result = infer.calculate("One-Sample Z-Test", "Variable", values, {})
    assert result.region is not None
    assert result.region.caption == "z=1.5811388 p=0.1138463"
    assert len(shaded(result)) == 2
    far = infer.calculate(
        "One-Sample Z-Test", "Variable", {**values, "mean": "56.58", "n": "1"}, {}
    )
    assert far.region is not None
    assert far.region.caption == "z=56.58 p=0"
    assert shaded(far) == []
    scene = dist.Graph(far.region).scene(300, 200)
    same = dist.Graph(result.region).scene(300, 200)
    assert scene.layer("axes") == same.layer("axes")  # the same window
    interval = infer.calculate(
        "One-Prop Z Int", "Variable", {"level": ".95", "x": "4", "n": "9"}, {}
    )
    assert interval.region is None  # intervals have no graph (p. 140)


def test_a_t_tests_window_is_wider_than_zs() -> None:
    """Check 6 AP26: -4 to 4, however far out t is."""
    values = {"cond": "≠", "mu0": "0", "mean": "-31.4", "sx": "10", "n": "10"}
    region = infer.calculate("One-Sample t-Test", "Variable", values, {}).region
    assert region is not None
    assert region.window == (-4, 4)
    assert region.fixed


# ---- the app -------------------------------------------------------------------------------------


def test_the_calc_menu_opens_test_and_interval() -> None:
    labels = {c.label: c.action for c in model.CALC_MENU}
    assert (labels["Test"], labels["Interval"]) == ("infer:Test", "infer:Interval")


def test_a_test_from_the_lists_in_computer_view() -> None:
    app = started()
    type_entry(app, "{1,2,3,4,5}=>list1")
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("infer:Test")
    page: Any = app.page
    first = page.dialogs[-1]
    command, data = (b for b in first.content.controls if hasattr(b, "label"))
    command.value, data.value = "One-Sample t-Test", "List"
    first.actions[-1].on_click(None)
    boxes = page.dialogs[-1]
    assert boxes.title.value == "Test: One-Sample t-Test"
    found = {b.label: b for b in boxes.content.controls if hasattr(b, "label")}
    assert found["List"].value == "list1"
    found["μ₀"].value = "2"
    boxes.actions[-1].on_click(None)
    report = app.stat.report
    assert report is not None
    assert dict(report.rows)["t"] == "1.4142136"
    assert [a.content for a in page.dialogs[-1].actions] == ["Draw graph", "OK"]
    page.dialogs[-1].actions[0].on_click(None)
    assert isinstance(app.stat.plot, dist.Graph)


def test_the_greyed_tests_cannot_be_chosen_in_either_view() -> None:
    """SDD-15 (Simon, 2026-12-15: greyed, not hidden). Computer view's drop-down lists the χ²
    tests and the ANOVAs disabled; on the handheld's screen the arrows pass over them, and OK
    on one that got there anyway asks for a command."""
    app = started()
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("infer:Test")
    page: Any = app.page
    command = next(b for b in page.dialogs[-1].content.controls if hasattr(b, "label"))
    assert [o.key for o in command.options if o.disabled] == [
        "χ² Test", "χ² GOF Test", "One-Way ANOVA", "Two-Way ANOVA",
    ]  # fmt: skip
    handheld = started()
    handheld.cassim_action("view:handheld")
    handheld.show_app(STAT_APP)
    run(handheld)
    form: Any = handheld.stat.open_inference(infer.TEST)
    form.set(infer.COMMAND, "Linear Reg t-Test")
    form.focus_field(infer.COMMAND)
    form.key(Binding("down"))
    assert form.value(infer.COMMAND) == "Two-Sample F-Test"  # over the two χ² tests
    form.key(Binding("down"))
    assert form.value(infer.COMMAND) == "One-Sample Z-Test"  # over the ANOVAs, round again
    form.set(infer.COMMAND, "One-Way ANOVA")
    form.on_press("OK")
    assert (handheld.screen_form, form.problems) == (form, "Choose a command")


def test_an_interval_on_the_handhelds_screen() -> None:
    app = started()
    app.cassim_action("view:handheld")
    app.show_app(STAT_APP)
    run(app)
    form: Any = app.stat.open_inference(infer.INTERVAL)
    assert form is app.screen_form
    form.set(infer.COMMAND, "One-Prop Z Int")
    form.on_press("OK")
    boxes: Any = app.screen_form
    assert boxes.hint == "One-Prop Z Int"
    boxes.set("level", "0.95")
    boxes.set("x", "42")
    boxes.set("n", "100")
    boxes.on_press("OK")
    report = app.stat.report
    assert report is not None
    assert list(dict(report.rows))[:2] == ["Lower", "Upper"]
    assert app.stat.region is None  # no Draw for an interval


def test_the_wizards_load_without_mpmath() -> None:
    """The app's screens run in the browser's Python, which has no mpmath or SymPy."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('mpmath', 'sympy'):\n"
        "            raise ImportError(name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from cassim.devices.classpad import inference as i\n"
        "from cassim.devices.classpad.ui import statistics_view\n"
        "v = {'level': '0.95', 'mean': '1', 'sx': '2', 'n': '10'}\n"
        "print(i.calculate('One-Sample t Int', 'Variable', v, {}).report.rows[0][1])\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "-0.430714"  # 1 - 2.262157·2/√10


def test_linear_reg_t_test_shows_its_formula_first_and_seb_last() -> None:
    """ClassPad check 5 AJ4 (FR-STAT-004): list1 = 1…6 and list2 = 2.1 … 12.2 give the
    formula row ŷ=a+b·x, then the β & rho row, t, prob, df, a, b, se, r, r² and SEb 0.0427618."""
    columns = {"list1": column(1, 2, 3, 4, 5, 6),
               "list2": column(2.1, 3.9, 6.2, 7.8, 10.1, 12.2)}  # fmt: skip
    values = {"cond": "≠", "xlist": "list1", "ylist": "list2", "freq": "1"}
    report = infer.calculate("Linear Reg t-Test", infer.LIST, values, columns).report
    assert report.formula == "ŷ=a+b·x"
    assert [label for label, _ in report.rows] == [
        f"β&{infer.RHO}≠", "t", "prob", "df", "a", "b", "se", "r", "r²", "SEb",
    ]  # fmt: skip
    found = dict(report.rows)
    assert (found["t"], found["a"], found["b"]) == ("47.238425", "-0.02", "2.02")
    assert (found["se"], found["SEb"]) == ("0.1788854", "0.0427618")


def test_list_or_variable_is_hidden_for_a_command_without_a_list() -> None:
    """ClassPad check 5 AJ1 (FR-STAT-004): List is first; for χ² Test, One-Prop Z Int and
    Linear Reg t-Test the List and Variable choice is hidden, not greyed; another command
    sets List again."""
    assert infer.takes_list("One-Sample Z-Test")
    for name in ("χ² Test", "One-Prop Z Int", "Linear Reg t-Test"):
        assert not infer.takes_list(name)
    assert [f.name for f in infer.wizard_fields(infer.TEST)] == ["type", "command", "data"]
    assert infer.wizard_fields(infer.TEST)[2].default == infer.LIST
    for name in ("χ² Test", "Linear Reg t-Test"):
        assert [f.name for f in infer.wizard_fields(infer.TEST, name)] == ["type", "command"]
    app = started()
    app.show_app(STAT_APP)
    run(app)
    app.stat.menu("infer:Test")
    page: Any = app.page
    command, data = (b for b in page.dialogs[-1].content.controls if hasattr(b, "label"))
    assert (data.visible, data.value) == (True, "List")
    data.value = "Variable"
    command.value = "Linear Reg t-Test"
    command.on_select(None)
    assert data.visible is False
    command.value = "Two-Sample t-Test"
    command.on_select(None)
    assert (data.visible, data.value) == (True, "List")
    handheld = started()
    handheld.cassim_action("view:handheld")
    handheld.show_app(STAT_APP)
    run(handheld)
    form: Any = handheld.stat.open_inference(infer.INTERVAL)
    assert [f.name for f in form.fields] == ["type", "command", "data"]
    form.set(infer.DATA, infer.VARIABLE)
    form.set(infer.COMMAND, "One-Prop Z Int")
    assert [f.name for f in form.fields] == ["type", "command"]
    form.set(infer.COMMAND, "One-Sample t Int")
    assert form.value(infer.DATA) == infer.LIST
