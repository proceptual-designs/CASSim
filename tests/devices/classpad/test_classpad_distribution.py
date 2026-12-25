"""Cauchy's Statistics app: Calc ▸ Distribution and Inv. Distribution (slice 8h; FR-STAT-004,
FR-DEV-009).

The cases are the ClassPad II user's guide's, How Do I book's and Examples booklet's (0709-0714)
worked examples; the emulator checks are rows AI in the evidence repository's simulator-todo.
"""

from __future__ import annotations

import math
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started
from tests.devices.classpad.test_classpad_statistics import run

from cassim.devices.classpad import distribution as dist
from cassim.devices.classpad import statistics as model
from cassim.devices.classpad.ui.app import STAT_APP, ClassPadApp
from cassim.graph.scene import Fill, Label, Polyline, Segments


def rows(name: str, **values: str) -> dict[str, str]:
    return dict(dist.calculate(name, values).report.rows)


def close(text: str, wanted: float) -> bool:
    """The device's 8 digits, give or take one in the last (its numeric integration)."""
    return math.isclose(float(text), wanted, rel_tol=0, abs_tol=2e-7 * max(1, abs(wanted)))


# ---- the lists and their boxes ---------------------------------------------------------------


def test_the_two_lists_in_the_guides_order() -> None:
    assert dist.names(dist.DISTRIBUTIONS) == [
        "Normal PD", "Normal CD", "Student's t PD", "Student's t CD", "χ² PD", "χ² CD",
        "F PD", "F CD", "Binomial PD", "Binomial CD", "Poisson PD", "Poisson CD",
        "Geometric PD", "Geometric CD", "Hypergeometric PD", "Hypergeometric CD",
    ]  # fmt: skip
    assert dist.names(dist.INVERSES) == [
        "Inverse Normal CD", "Inverse t CD", "Inverse χ² CD", "Inverse F CD",
        "Inverse Binomial CD", "Inverse Poisson CD", "Inverse Geo CD", "Inverse Hypergeometric",
    ]  # fmt: skip
    first = dist.command_field(dist.INVERSE)
    assert first.default == "Inverse Normal CD"


def test_each_commands_boxes() -> None:
    def labels(name: str) -> list[str]:
        return [f.label for f in dist.fields(name)]

    assert labels("Normal CD") == ["Lower", "Upper", "σ", "μ"]
    assert labels("Binomial CD") == ["Lower", "Upper", "Numtrial", "pos"]
    assert labels("Hypergeometric PD") == ["x", "n", "M", "N"]
    assert labels("F CD") == ["Lower", "Upper", "n:df", "d:df"]
    assert labels("Inverse Normal CD") == ["Tail setting", "prob", "σ", "μ"]
    normal = {f.name: f.default for f in dist.fields("Normal CD")}
    assert normal == {"lower": "", "upper": "", "sigma": "1", "mu": "0"}


def test_every_box_starts_empty_but_sigma_and_mu() -> None:
    """ClassPad check 5 AI2: only σ 1 and μ 0 are filled; Inverse Normal CD's Tail setting
    comes first, Center by default, then Left and Right (FR-STAT-004)."""
    for command in (*dist.DISTRIBUTIONS, *dist.INVERSES):
        for box in dist.fields(command.name):
            wanted = {"sigma": "1", "mu": "0", "tail": "Center"}.get(box.name, "")
            assert box.default == wanted, (command.name, box.name)
    tail = dist.fields("Inverse Normal CD")[0]
    assert [value for value, _ in tail.choices] == ["Center", "Left", "Right"]
    kept = dist.fields("Normal CD", {"upper": "2"})
    assert kept[1].default == "2"  # what was typed comes back


# ---- the guide's examples ----------------------------------------------------------------------


def test_normal_pd_and_cd() -> None:
    """Ex 0709 and 0710; How Do I p. 102."""
    found = rows("Normal PD", x="37.5", sigma="2", mu="35")
    assert found["prob"] == "0.0913245"
    found = rows("Normal CD", lower="-∞", upper="36", sigma="2", mu="35")
    assert close(found["prob"], 0.6914624)
    assert (found["z Low"], found["z Up"]) == ("-∞", "0.5")
    assert close(rows("Normal CD", lower="-∞", upper="2", sigma="1", mu="0")["prob"], 0.9772499)


def test_inverse_normal_each_tail() -> None:
    """Ex 0711; How Do I pp. 103-105."""
    assert (
        rows("Inverse Normal CD", tail="Left", prob="0.7", sigma="2", mu="35")["x₁InvN"]
        == "36.048801"
    )
    assert (
        rows("Inverse Normal CD", tail="Left", prob="0.35", sigma="2.7", mu="130")["x₁InvN"]
        == "128.95963"
    )
    assert (
        rows("Inverse Normal CD", tail="Right", prob="0.05", sigma="1", mu="0")["x₁InvN"]
        == "1.6448536"
    )
    centre = rows("Inverse Normal CD", tail="Center", prob="0.9370", sigma="1", mu="0")
    assert (centre["x₁InvN"], centre["x₂InvN"]) == ("-1.859191", "1.8591915")


def test_binomial_and_poisson() -> None:
    """How Do I pp. 98-99; Ex 0712-0714."""
    assert rows("Binomial PD", x="4", trials="10", pos="0.4")["prob"] == "0.2508227"
    assert rows("Binomial CD", lower="0", upper="6", trials="10", pos="0.4")["prob"] == (
        "0.9452381"
    )
    assert close(rows("Poisson PD", x="10", lam="6")["prob"], 0.041303)
    assert close(rows("Poisson CD", lower="2", upper="3", lam="2.26")["prob"], 0.4672462)
    assert rows("Inverse Poisson CD", prob=".8074", lam="2.26")["xInv"] == "3"


def test_geometric_hypergeometric_and_their_inverses() -> None:
    assert rows("Geometric PD", x="3", pos="0.5")["prob"] == "0.125"
    assert rows("Geometric CD", lower="1", upper="3", pos="0.5")["prob"] == "0.875"
    assert rows("Inverse Geo CD", prob="0.875", pos="0.5")["xInv"] == "3"
    # 2 red of 5 drawn from 20 with 8 red: C(8,2)·C(12,3)/C(20,5)
    wanted = math.comb(8, 2) * math.comb(12, 3) / math.comb(20, 5)
    assert close(rows("Hypergeometric PD", x="2", n="5", big_m="8", big_n="20")["prob"], wanted)
    assert (
        rows("Hypergeometric CD", lower="0", upper="5", n="5", big_m="8", big_n="20")["prob"] == "1"
    )
    assert rows("Inverse Binomial CD", prob="0.5", trials="10", pos="0.4")["xInv"] == "4"
    assert rows("Inverse Hypergeometric", prob="1", n="5", big_m="8", big_n="20")["xInv"] == "5"


def test_t_chi2_and_f() -> None:
    t = rows("Student's t CD", lower="-∞", upper="2.228", df="10")
    assert float(t["prob"]) == pytest.approx(0.975, abs=1e-4)  # 2.228 is rounded
    assert (t["t Low"], t["t Up"]) == ("-∞", "2.228")
    assert float(rows("χ² CD", lower="0", upper="3.841", df="1")["prob"]) == pytest.approx(
        0.95, abs=1e-4
    )
    assert close(rows("F CD", lower="0", upper="1", ndf="5", ddf="5")["prob"], 0.5)
    assert close(rows("Inverse t CD", prob="0.025", df="10")["xInv"], 2.2281389)
    assert close(rows("Inverse χ² CD", prob="0.05", df="1")["xInv"], 3.8414588)
    assert close(rows("Student's t PD", x="0", df="1")["prob"], 1 / math.pi)
    assert close(rows("χ² PD", x="2", df="2")["prob"], math.exp(-1) / 2)
    assert close(rows("F PD", x="1", ndf="2", ddf="2")["prob"], 0.25)


def test_the_boxes_values_follow_the_results() -> None:
    report = dist.calculate("Binomial PD", {"x": "4", "trials": "10", "pos": "2/5"}).report
    assert [label for label, _ in report.rows] == ["prob", "x", "Numtrial", "pos"]
    assert report.rows[-1] == ("pos", "0.4")


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("Normal CD", {"lower": "0", "upper": "1", "sigma": "0", "mu": "0"}),
        ("Binomial PD", {"x": "1.5", "trials": "10", "pos": "0.4"}),
        ("Binomial PD", {"x": "1", "trials": "10", "pos": "1.4"}),
        ("Poisson PD", {"x": "1", "lam": "x"}),
    ],
)
def test_a_box_that_will_not_do(name: str, values: dict[str, str]) -> None:
    """ClassPad check 5 AI8: pos 1.4, x 1.5 and σ 0 are "Stat Calculation" (FR-STAT-004)."""
    with pytest.raises(ValueError, match=r"^Stat Calculation$"):
        dist.calculate(name, values)


def test_more_drawn_than_there_are_is_a_domain_error() -> None:
    """ClassPad check 5 AI8: Hypergeometric PD x 1, n 12, M 5, N 10 is "Domain"."""
    with pytest.raises(ValueError, match=r"^Domain$"):
        dist.calculate("Hypergeometric PD", {"x": "1", "n": "12", "big_m": "5", "big_n": "10"})


def test_inverse_normal_of_prob_1_is_infinite_not_an_error() -> None:
    """ClassPad check 5 AI8: Center gives -∞ and ∞, Left gives ∞ (and DispStat shows it)."""
    centre = rows("Inverse Normal CD", tail="Center", prob="1", sigma="1", mu="0")
    assert (centre["x₁InvN"], centre["x₂InvN"]) == ("-∞", "∞")
    assert rows("Inverse Normal CD", tail="Left", prob="1", sigma="1", mu="0")["x₁InvN"] == "∞"
    assert rows("Inverse Normal CD", tail="Right", prob="1", sigma="1", mu="0")["x₁InvN"] == "-∞"
    assert rows("Inverse Normal CD", tail="Left", prob="0", sigma="1", mu="0")["x₁InvN"] == "-∞"


# ---- the graphs --------------------------------------------------------------------------------


def shapes(result: dist.Result) -> list[Any]:
    assert result.region is not None
    scene = dist.Graph(result.region).scene(300, 200)
    layer = scene.layer("curves")
    assert layer is not None
    return list(layer.shapes)


def test_a_cd_shades_its_region_under_the_curve() -> None:
    result = dist.calculate("Normal CD", {"lower": "-∞", "upper": "36", "sigma": "2", "mu": "35"})
    found = shapes(result)
    assert isinstance(found[0], Fill)
    assert any(isinstance(s, Polyline) for s in found)
    caption = next(s for s in found if isinstance(s, Label))
    assert caption.text == "p=0.6914625 Lower=-∞ Upper=36"


def test_a_pd_marks_its_x_and_a_discrete_one_shades_its_bars() -> None:
    found = shapes(dist.calculate("Normal PD", {"x": "1", "sigma": "1", "mu": "0"}))
    assert any(isinstance(s, Segments) for s in found)
    assert not any(isinstance(s, Fill) for s in found)


def test_a_binomial_graph_stands_each_bar_on_k_to_k_plus_1() -> None:
    """ClassPad check 5 AI7 (FR-STAT-004): every bar is shaded alike, the CD's range no
    differently, and the bar for k stands on [k, k + 1]; the CD's caption is p alone, and a
    PD's graph opens in trace at x with the readout `xc=3  Fc=0.2149908`."""
    bars = dist.calculate("Binomial CD", {"lower": "0", "upper": "6", "trials": "10", "pos": ".4"})
    found = shapes(bars)
    fills = [s for s in found if isinstance(s, Fill)]
    assert len(fills) == 11  # 0 to 10, each alike
    assert len({(f.colour, f.opacity) for f in fills}) == 1
    widths = {round(max(x for x, _ in f.points) - min(x for x, _ in f.points), 6) for f in fills}
    assert len(widths) == 1  # touching: each is one unit wide
    first, second = fills[0].points, fills[1].points
    assert math.isclose(max(x for x, _ in first), min(x for x, _ in second))
    assert [s.text for s in found if isinstance(s, Label)] == ["p=0.9452381"]
    pd = dist.calculate("Binomial PD", {"x": "3", "trials": "10", "pos": "0.4"})
    labels = [s.text for s in shapes(pd) if isinstance(s, Label)]
    assert labels == ["xc=3", "Fc=0.2149908"]
    assert any(isinstance(s, Segments) for s in shapes(pd))  # the trace cursor


def test_only_inverse_normal_of_the_inverses_has_a_graph() -> None:
    normal = {"tail": "Right", "prob": "0.05", "sigma": "1", "mu": "0"}
    assert dist.calculate("Inverse Normal CD", normal).region is not None
    assert dist.calculate("Inverse t CD", {"prob": "0.05", "df": "3"}).region is None


# ---- the app ------------------------------------------------------------------------------------


def stat_app(view: str = "") -> ClassPadApp:
    app = started()
    if view:
        app.cassim_action(f"view:{view}")
    app.show_app(STAT_APP)
    run(app)
    return app


def test_the_calc_menu_opens_both_wizards() -> None:
    labels = {c.label: c.action for c in model.CALC_MENU}
    assert labels["Distribution"] == "dist:Distribution"
    assert labels["Inv. Distribution"] == "dist:Inv. Distribution"
    assert labels["Test"] == "infer:Test"


def test_the_wizard_in_computer_view_and_its_graph() -> None:
    app = stat_app()
    app.stat.menu("dist:Distribution")
    page: Any = app.page
    first = page.dialogs[-1]
    (command, _) = first.content.controls
    command.value = "Normal CD"
    first.actions[-1].on_click(None)
    second = page.dialogs[-1]
    assert second.title.value == "Distribution: Normal CD"
    boxes = {b.label: b for b in second.content.controls if hasattr(b, "label")}
    boxes["Lower"].value = "-∞"
    boxes["Upper"].value = "2"
    second.actions[-1].on_click(None)
    report = app.stat.report
    assert report is not None
    assert close(dict(report.rows)["prob"], 0.9772499)
    result = page.dialogs[-1]
    assert [a.content for a in result.actions] == ["Draw graph", "OK"]
    result.actions[0].on_click(None)
    assert app.stat.report is None
    assert isinstance(app.stat.plot, dist.Graph)
    assert app.stat.graph_box.visible
    app.stat.menu("disp_stat")  # the last result again
    assert app.stat.report is report


def test_a_box_that_will_not_do_stays_in_the_dialog() -> None:
    app = stat_app()
    dialog: Any = app.stat.open_distribution_boxes(dist.DISTRIBUTION, "Poisson PD")
    boxes = {b.label: b for b in dialog.content.controls if hasattr(b, "label")}
    boxes["λ"].value = "-1"
    dialog.actions[-1].on_click(None)
    assert app.stat.report is None
    assert dialog.content.controls[-1].value == "Stat Calculation"


def test_the_wizard_on_the_handhelds_screen() -> None:
    app = stat_app("handheld")
    form: Any = app.stat.open_distribution(dist.INVERSE)
    assert form is app.screen_form
    assert form.title == dist.INVERSE
    form.on_press("OK")  # Next >>: Inverse Normal CD, the first
    boxes: Any = app.screen_form
    assert boxes.hint == "Inverse Normal CD"
    boxes.set("tail", "Left")
    boxes.set("prob", "0.7")
    boxes.set("sigma", "2")
    boxes.set("mu", "35")
    boxes.on_press("OK")
    assert app.stat.report is not None
    assert dict(app.stat.report.rows)["x₁InvN"] == "36.048801"
    assert app.stat.report_box.visible
    assert app.stat.region is not None
    app.stat.draw_region()
    assert isinstance(app.stat.plot, dist.Graph)
    assert app.stat.report is None


# ---- the densities: `math` only, against mpmath -------------------------------------------------


def test_the_wizards_load_without_mpmath() -> None:
    """The app's screens run in the browser's Python, which has no mpmath (the engine's worker
    has it): the Statistics view must import without it."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('mpmath', 'sympy'):\n"
        "            raise ImportError(name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from cassim.devices.classpad import distribution as d\n"
        "r = d.calculate('Student\\'s t CD', {'lower': '-1', 'upper': '1', 'df': '4'})\n"
        "print(r.report.rows[0][1])\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "0.626099"


@pytest.mark.parametrize("df", [1, 2.5, 4, 10, 30, 120])
def test_the_densities_agree_with_mpmath(df: float) -> None:
    from cassim.core.compat import distributions as exact  # noqa: PLC0415
    from cassim.devices.classpad import densities as mine  # noqa: PLC0415

    for x in (-6.0, -2.5, -0.3, 0.0, 0.7, 1.9, 4.2, 15.0):
        assert mine.t_cdf(-math.inf, x, df) == pytest.approx(
            exact.t_cdf(-math.inf, x, df), abs=1e-12
        )
        assert mine.t_pdf(x, df) == pytest.approx(exact.t_pdf(x, df), rel=1e-12)
        assert mine.norm_cdf(-math.inf, x, 1, 2) == pytest.approx(
            exact.norm_cdf(-math.inf, x, 1, 2), abs=1e-14
        )
        if x > 0:
            assert mine.chi2_cdf(0, x, df) == pytest.approx(exact.chi2_cdf(0, x, df), abs=1e-12)
            assert mine.chi2_pdf(x, df) == pytest.approx(exact.chi2_pdf(x, df), rel=1e-11)
            assert mine.f_cdf(0, x, df, 7) == pytest.approx(exact.f_cdf(0, x, df, 7), abs=1e-12)
            assert mine.f_pdf(x, df, 7) == pytest.approx(exact.f_pdf(x, df, 7), rel=1e-11)
    for area in (0.001, 0.025, 0.3, 0.5, 0.9, 0.999):
        assert mine.inv_t(area, df) == pytest.approx(exact.inv_t(area, df), rel=1e-9, abs=1e-12)
        assert mine.inv_chi2(area, df) == pytest.approx(exact.inv_chi2(area, df), rel=1e-9)
        assert mine.inv_f(area, df, 7) == pytest.approx(exact.inv_f(area, df, 7), rel=1e-9)
        assert mine.inv_norm(area, 3, 2) == pytest.approx(exact.inv_norm(area, 3, 2), rel=1e-12)
    assert mine.norm_cdf(8, 9, 0, 1) == pytest.approx(exact.norm_cdf(8, 9, 0, 1), rel=1e-9)


def test_the_symmetric_inverses_at_half_the_area_are_the_centre_exactly() -> None:
    """Review fix: invNorm and invT at area 0.5 give the centre, not a tiny -6.96ᴇ-17
    (FR-STAT-004)."""
    from cassim.devices.classpad import densities  # noqa: PLC0415

    assert densities.inv_norm(0.5, 0, 1) == 0
    assert densities.inv_norm(0.5, 3, 2) == 3
    assert densities.inv_t(0.5, 5) == 0


@pytest.mark.parametrize(
    ("name", "values", "wanted"),
    [
        ("Poisson CD", {"lower": "0", "upper": "1ᴇ99", "lam": "3"}, "1"),
        ("Geometric PD", {"x": "1", "pos": "0.001"}, "1ᴇ-3"),
        ("Geometric CD", {"lower": "1", "upper": "1000", "pos": "0.001"}, "0.6323046"),
        ("Binomial PD", {"x": "500000", "trials": "1000000", "pos": "0.5"}, "7.9788ᴇ-4"),
        ("Hypergeometric PD", {"x": "50", "n": "100", "big_m": "5000", "big_n": "10000"},
         "0.0799902"),  # mpmath: 0.07999017306
    ],
)  # fmt: skip
def test_a_wide_or_long_discrete_distribution_is_quick(
    name: str, values: dict[str, str], wanted: str
) -> None:
    """Review fix: the terms were summed exactly from Lower to Upper (Poisson to 1ᴇ99 never
    ended; geometric pos 0.001 took seconds), and its graph's span the same (FR-STAT-004)."""
    import time  # noqa: PLC0415

    began = time.perf_counter()
    result = dist.calculate(name, values)
    assert dict(result.report.rows)["prob"] == wanted
    assert result.region is not None
    assert shapes(result)
    assert time.perf_counter() - began < 2


def card_buttons(app: ClassPadApp) -> dict[str, Any]:
    """The results' buttons on the screen, by label."""
    card: Any = app.stat.report_box.content
    row = card.content.controls[-1]
    return {button.content: button for button in row.controls}


def test_on_the_screen_calc_is_one_wizard_with_type_next_and_back() -> None:
    """ClassPad check 5 AI1, AI2 (FR-STAT-004): a first page with Type (Test, Interval,
    Distribution, Inv. Distribution: a choice swaps the command list in place), the command
    and Next >>; the boxes with << Back and Next >>, and the results with << Back. Back then
    Next keeps what was typed; another command shows empty boxes again."""
    app = stat_app("handheld")
    form: Any = app.stat.open_distribution(dist.DISTRIBUTION)
    assert form.buttons == ("Next >>",)
    assert [(f.name, f.default) for f in form.fields] == [
        ("type", "Distribution"), ("command", "Normal PD"),
    ]  # fmt: skip
    assert [value for value, _ in form.fields[0].choices] == [
        "Test", "Interval", "Distribution", "Inv. Distribution",
    ]  # fmt: skip
    form.set("type", "Test")
    assert (form.title, form.value("command")) == ("Test", "One-Sample Z-Test")
    assert [f.name for f in form.fields] == ["type", "command", "data"]
    form.set("type", "Inv. Distribution")
    assert (form.title, form.value("command")) == ("Inv. Distribution", "Inverse Normal CD")
    form.set("type", "Distribution")
    form.set("command", "Binomial PD")
    form.on_press("Next >>")
    boxes: Any = app.screen_form
    assert (boxes.hint, boxes.buttons) == ("Binomial PD", ("<< Back", "Next >>"))
    boxes.set("x", "3")
    boxes.set("trials", "10")
    boxes.on_press("<< Back")
    first: Any = app.screen_form
    assert first.value("command") == "Binomial PD"
    first.on_press("Next >>")
    kept: Any = app.screen_form
    assert (kept.value("x"), kept.value("trials"), kept.value("pos")) == ("3", "10", "")
    kept.set("pos", "0.4")
    kept.on_press("Next >>")
    assert app.screen_form is None
    report = app.stat.report
    assert report is not None
    assert dict(report.rows)["prob"] == "0.2149908"
    buttons = card_buttons(app)
    assert list(buttons) == ["<< Back", "Draw", "OK"]
    buttons["<< Back"].on_click(None)
    assert app.stat.report is None
    again: Any = app.screen_form
    assert (again.hint, again.value("pos")) == ("Binomial PD", "0.4")
    again.on_press("<< Back")
    start: Any = app.screen_form
    start.set("command", "Poisson PD")
    start.on_press("Next >>")
    other: Any = app.screen_form
    assert (other.value("x"), other.value("lam")) == ("", "")


def test_a_second_answer_for_prob_less_a_step() -> None:
    """FR-STAT-004, ClassPad check 5 AI5 (UG p. 86): Inverse Poisson CD at prob 1, λ 2.26 gives
    xInv ∞, then a `prob−0.1` line and *xInv 4; Inverse Binomial CD at 0.6331 and 0.38228
    (10, 0.4) gives one answer only, as the two agree."""
    found = dist.calculate("Inverse Poisson CD", {"prob": "1", "lam": "2.26"}).report.rows
    assert list(found) == [
        ("xInv", "∞"), ("prob", "1"), ("λ", "2.26"), ("prob−0.1", ""), ("*xInv", "4"),
    ]  # fmt: skip
    for prob, x in (("0.6331", "4"), ("0.38228", "3")):
        rows_ = dist.calculate(
            "Inverse Binomial CD", {"prob": prob, "trials": "10", "pos": "0.4"}
        ).report.rows
        assert rows_[0] == ("xInv", x)
        assert "*xInv" not in dict(rows_)


@pytest.mark.parametrize(
    ("name", "boxes", "at_0", "at_1"),
    [
        ("Inverse t CD", {"df": "10"}, "∞", "-∞"),
        ("Inverse χ² CD", {"df": "5"}, "∞", "0"),
        ("Inverse F CD", {"ndf": "5", "ddf": "10"}, "∞", "0"),
    ],
)
def test_the_inverses_at_the_ends(name: str, boxes: dict[str, str], at_0: str, at_1: str) -> None:
    """Check 6 AP23 (FR-STAT-004): not an error; but a df that will not do still is one."""
    assert rows(name, prob="0", **boxes)["xInv"] == at_0
    assert rows(name, prob="1", **boxes)["xInv"] == at_1
    with pytest.raises(ValueError, match="Stat Calculation"):
        rows(name, prob="0", **dict.fromkeys(boxes, "-1"))
