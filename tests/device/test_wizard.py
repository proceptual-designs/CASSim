# Requirements traced here: FR-DEV-009
"""Dialogs that build commands (FR-CALC-005) and pasting linear text into the 2D editor."""

import pytest

from cassim.device.editor import Editor, Kind, Template
from cassim.device.keys import Binding
from cassim.device.wizard import CURSOR, Field, Wizard
from cassim.devices.nspire.menus import MENU, WIZARDS, polynomial
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of
from cassim.devices.nspire.ui.state import AppState


def _calculator(state: AppState) -> Calculator:
    calculator = calculator_of(state.document.current)
    assert calculator is not None
    return calculator


def _finish(name: str, **values: str) -> AppState:
    state = AppState()
    wizard = WIZARDS[name]
    assert state.finish_wizard(wizard, {**wizard.defaults(), **values}) == []
    return state


def test_normal_cdf_pastes_and_runs() -> None:
    state = _finish("normCdf", lower="-1", upper="1")
    entry = _calculator(state).history[-1]
    assert entry.text == "normCdf(-1,1,0,1)"
    assert entry.result.text == "0.68268949"


def test_normal_cdf_starts_from_minus_infinity() -> None:
    """The device's Lower Bound default is the symbol −∞; Upper Bound starts blank."""
    state = _finish("normCdf", upper="1.96")
    entry = _calculator(state).history[-1]
    assert entry.text == "normCdf(-∞,1.96,0,1)"
    assert entry.result.text == "0.9750021"


def test_empty_trailing_arguments_are_dropped() -> None:
    state = _finish("binomPdf", n="3", p="0.5")
    assert _calculator(state).history[-1].text == "binomPdf(3,0.5)"


def test_derivative_at_a_point_leaves_the_cursor_in_the_expression() -> None:
    state = _finish("derivative_at", value="2", order="2")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "derivative(,x,2)|x=2"
    calculator.editor.insert_text("x")
    calculator.editor.insert_linear("^3")
    state.run_action("enter")
    assert calculator.history[-1].result.text == "12"


def test_create_matrix_is_a_template_and_checks_its_size() -> None:
    state = AppState()
    wizard = WIZARDS["matrix"]
    assert state.finish_wizard(wizard, {"rows": "0", "cols": "2"})
    assert state.finish_wizard(wizard, {"rows": "3", "cols": "1"}) == []
    node = _calculator(state).editor.root[0]
    assert isinstance(node, Template)
    assert (node.kind, len(node.slots), node.cols) == (Kind.MATRIX, 3, 1)


def test_solve_system_has_a_slot_per_equation() -> None:
    state = _finish("solve_system", count="3", vars="x,y,z")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "solve({,,},{x,y,z})"
    template = calculator.editor.root[len("solve(")]
    assert isinstance(template, Template)
    assert (template.kind, len(template.slots)) == (Kind.SYSTEM, 3)
    assert calculator.editor.path == [(len("solve("), 0)]  # the cursor in the first equation


def test_find_roots_of_polynomial_pastes_without_running() -> None:
    """As on the device: the command is pasted, the cursor at its end; Enter runs it."""
    state = _finish("poly_roots", coeffs="1,-3,2")
    calculator = _calculator(state)
    assert calculator.history == []
    state.run_action("enter")
    assert calculator.history[-1].result.text == "{1,2}"


@pytest.mark.parametrize(
    ("coeffs", "text"),
    [
        ("1,-3,2", "x^2-3*x+2"),
        ("2,0,0", "2*x^2"),
        ("-1,1", "-x+1"),
        ("a+1,0", "(a+1)*x"),
        ("0", "0"),
    ],
)
def test_polynomial_from_coefficients(coeffs: str, text: str) -> None:
    assert polynomial(coeffs, "x") == text


_LOAN = {"n": "10", "i": "5", "pv": "-100", "pmt": "0", "fv": "", "ppy": "1", "cpy": "1"}


def test_finance_solver_works_out_the_box_it_is_asked_for() -> None:
    """Live, as on the handheld: Enter in a box calculates that box from the others."""
    wizard = WIZARDS["finance"]
    assert wizard.calculate is not None
    values = wizard.calculate({**wizard.defaults(), **_LOAN}, "fv")
    assert values["fv"] == "162.889463"
    assert wizard.calculate({**values, "n": ""}, "n")["n"] == "10"
    rate = wizard.calculate({**values, "i": "99"}, "i")["i"]  # the box's own value is ignored
    assert float(rate) == pytest.approx(5, abs=1e-6)  # FV was rounded to 9 digits
    payment = wizard.calculate({**values, "pmtat": "1"}, "pmt")["pmt"]
    assert float(payment) == pytest.approx(0, abs=1e-6)


def test_finance_solver_reports_what_is_missing() -> None:
    wizard = WIZARDS["finance"]
    assert wizard.calculate is not None
    with pytest.raises(ValueError, match="PV: enter a number"):
        wizard.calculate({**_LOAN, "pv": "lots"}, "fv")
    with pytest.raises(ValueError, match="Choose"):
        wizard.calculate(_LOAN, "ppy")
    assert wizard.calculate({**_LOAN, "pv": "-1/2", "i": "5ᴇ0"}, "fv")["fv"] == "0.814447313"


def test_closing_the_finance_solver_pastes_nothing() -> None:
    """As on the device; its boxes start at 0, PpY and CpY at 1."""
    wizard = WIZARDS["finance"]
    assert wizard.calculate is not None
    assert wizard.defaults() == {
        "n": "0",
        "i": "0",
        "pv": "0",
        "pmt": "0",
        "fv": "0",
        "ppy": "1",
        "cpy": "1",
        "pmtat": "0",
    }
    state = AppState()
    solved = wizard.calculate({**wizard.defaults(), **_LOAN}, "fv")
    assert state.finish_wizard(wizard, solved) == []
    assert _calculator(state).history == []
    assert _calculator(state).editor.linear() == ""


def test_stat_dialogs_show_the_results() -> None:
    state = _finish("one_var", x="{1,2,3,4}")
    assert "One-Variable Statistics" in _calculator(state).history[-1].result.text
    state = _finish("linregmx", x="{1,2,3}", y="{2,4,6}")
    assert "Linear Regression" in _calculator(state).history[-1].result.text


def test_a_regression_saves_its_equation() -> None:
    """Save RegEqn to starts at the first function not in use (FR-STAT-002); empty, none is."""
    state = AppState()
    session = _calculator(state).session
    session.eval("f1(x):=x^2")
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    state.run(Binding("wizard", "linregmx"))
    values = shown[-1].defaults()
    assert values["save"] == "f2"
    assert state.finish_wizard(shown[-1], values | {"x": "{1,2,3}", "y": "{2,4,6}"}) == []
    calculator = _calculator(state)
    assert calculator.history[-1].text == (
        "LinRegMx {1,2,3},{2,4,6},1: CopyVar stat.RegEqn,f2: stat.results"
    )
    assert session.eval("f2(5)").text == "10"
    state = _finish("quadreg", x="{1,2,3,4}", y="{1,4,9,16}", save="")
    assert "CopyVar" not in _calculator(state).history[-1].text


def _counted(name: str, asked: dict[str, str], **values: str) -> tuple[AppState, list[str]]:
    """The first box answered, then the second: the app, and the second's labels."""
    state = AppState()
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    state.run(Binding("wizard", name))
    assert state.finish_wizard(shown[-1], {**shown[-1].defaults(), **asked}) == []
    assert len(shown) == 2
    second = shown[-1]
    assert second.problems(second.defaults())  # no list may be left empty
    assert state.finish_wizard(second, {**second.defaults(), **values}) == []
    return state, [field.label for field in second.fields]


def test_a_command_on_several_lists_asks_how_many_first() -> None:
    """Emulator run 14, R14-BL9: then just that many boxes."""
    lists = {"y": "{2,4,7,8,3}", "list1": "{1,2,3,4,7}", "list2": "{1,0,0,2,5}"}
    state, labels = _counted("multreg", {"count": "2"}, **lists, save="g")
    assert labels == ["Y List", "X1 List", "X2 List", "Save RegEqn to"]
    entry = _calculator(state).history[-1]
    assert entry.text == ("MultReg {2,4,7,8,3},{1,2,3,4,7},{1,0,0,2,5}: CopyVar stat.RegEqn,g")
    assert entry.result.error is None
    groups = {"list1": "{1,2,3,5}", "list2": "{2,4,6,6}", "list3": "{5,6,7,9}"}
    state, labels = _counted("anova", {"count": "3"}, **groups)
    assert labels == ["List 1", "List 2", "List 3"]
    assert _calculator(state).history[-1].text == "ANOVA {1,2,3,5},{2,4,6,6},{5,6,7,9}"
    assert _calculator(state).history[-1].result.text == "Done"
    del groups["list3"]
    state, labels = _counted("anova2way", {"design": "factor"}, **groups, levels="2")
    assert labels == ["List 1", "List 2", "Lvls of Row Factor"]
    assert _calculator(state).history[-1].text == "ANOVA2way {1,2,3,5},{2,4,6,6},2"
    assert _calculator(state).history[-1].result.text == "Done"
    state, labels = _counted("anova2way", {}, **groups)
    assert (labels, _calculator(state).history[-1].result.text) == (["List 1", "List 2"], "Done")


def test_inference_dialogs_build_and_run_commands() -> None:
    state = _finish("tinterval", mean="7", sd="3", n="6", level="0.95")
    assert _calculator(state).history[-1].text == "tInterval 7,3,6,0.95"
    assert _calculator(state).history[-1].result.text == "Done"

    state = _finish(
        "ztest_1prop",
        p0="0.5",
        successes="14",
        n="20",
        alternative="0",
    )
    assert _calculator(state).history[-1].text == "zTest_1Prop 0.5,14,20,0"
    assert _calculator(state).history[-1].result.text == "Done"


def test_two_sample_t_test_and_linear_reg_t_test_put_hypoth_where_ti_reads_it() -> None:
    """Reference Guide: `tTest_2Samp List1,List2,Freq1,Freq2,Hypoth,Pooled` and
    `LinRegtTest X,Y,Freq,Hypoth` (emulator run 6 follow-up)."""
    state = _finish("ttest_2samp", x1="{1,2,3,4}", x2="{2,3,4,5}", alternative="1", pooled="0")
    assert _calculator(state).history[-1].text == "tTest_2Samp {1,2,3,4},{2,3,4,5},1,1,1,0"
    state = _finish("linregttest", x="{1,2,3,4}", y="{3,5,7,9.5}", alternative="-1")
    assert _calculator(state).history[-1].text == "LinRegtTest {1,2,3,4},{3,5,7,9.5},1,-1"
    assert _calculator(state).history[-1].result.text == "Done"


def test_every_dialog_builds_with_its_defaults_filled() -> None:
    for name, wizard in WIZARDS.items():
        values = {field.name: field.default or "1" for field in wizard.fields}
        assert wizard.problems(values) == [], name
        if wizard.calculate is not None:
            assert wizard.calculate(values, "fv")["fv"], name  # live: nothing to paste
        else:
            assert wizard.bindings(values), name


def test_field_checks() -> None:
    choice = Field("c", "Pick", "a", choices=(("a", "A"), ("b", "B")))
    toggle = Field("shade", "Shade P Value", "0", toggle=True)
    whole = Field("n", "Rows", whole=(1, 99))
    assert choice.problem("a") is None
    assert choice.problem("z")
    assert toggle.problem("1") is None
    assert toggle.problem("true")
    assert whole.problem("5") is None
    assert whole.problem("100")
    assert whole.problem("x")
    wizard = Wizard("t", (whole,), "f({n}" + CURSOR + ")")
    assert [b.action for b in wizard.bindings({"n": "2"})] == ["insert_linear"]


def test_a_dialog_opens_through_the_gui_hook() -> None:
    state = AppState()
    shown: list[Wizard] = []
    state.show_wizard = shown.append
    for key in ("F2", "5", "5", "2"):  # Probability > Distributions > Normal Cdf
        state.key_event(key)
    assert shown == [WIZARDS["normCdf"]]


# ---- insert_linear ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["x^2+1", "x^(n+1)-2", "2^-3*a", "√(x+1)+2", "ⅇ^(2*x)", "(x+1)^2/3", "a^b^c"],
)
def test_linear_paste_round_trips(text: str) -> None:
    editor = Editor()
    editor.insert_linear(text)
    assert editor.linear().replace("(", "").replace(")", "") == text.replace("(", "").replace(
        ")", ""
    )
    assert editor.path == []


def test_linear_paste_exponent_takes_only_its_operand() -> None:
    editor = Editor()
    editor.insert_linear("x^2+1")
    assert editor.root[0] == "x"
    power = editor.root[1]
    assert isinstance(power, Template)
    assert power.slots == [["2"]]
    assert editor.root[2:] == ["+", "1"]


def test_linear_paste_preserves_symbols_in_quoted_strings() -> None:
    editor = Editor()
    editor.insert_linear('"a^2 √x"+x^2')
    assert editor.root[:8] == list('"a^2 √x"')
    assert isinstance(editor.root[-1], Template)


def test_typing_preserves_symbols_in_quoted_strings() -> None:
    editor = Editor()
    editor.insert_text('"a^2 √x"+x^2')
    assert editor.root[:8] == list('"a^2 √x"')
    assert isinstance(editor.root[-1], Template)


def test_linear_paste_leaves_the_cursor_at_the_mark() -> None:
    editor = Editor()
    editor.insert_linear("f(" + CURSOR + ",x)", CURSOR)
    editor.insert_text("y")
    assert editor.linear() == "f(y,x)"


def test_paste_from_outside_keeps_exponents_in_place() -> None:
    state = AppState()
    state.paste_text("x^2+1")
    calculator = _calculator(state)
    state.run_action("enter")
    assert calculator.history[-1].result.text == "x^2+1"  # not x^(2+1)


def test_solve_system_of_linear_equations_pastes_lin_solve() -> None:
    state = _finish("solve_linear_system")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "linSolve({,},{x,y})"
    calculator.editor.insert_text("x+y=3")
    calculator.editor.tab()
    calculator.editor.insert_text("x-y=1")
    state.run_action("enter")
    assert calculator.history[-1].result.text == "{2,1}"


def test_differential_equation_solver_joins_the_conditions() -> None:
    """Tutorials check, T32: the three boxes start empty and are needed; OK pastes the call
    without running it."""
    assert WIZARDS["desolve"].check is not None
    assert WIZARDS["desolve"].check({"equation": "", "x": "", "y": "y", "c1": "", "c2": ""}) == [
        "Equation: enter a value",
        "Independent Var: enter a value",
    ]
    state = _finish("desolve", equation="y'=2*y", x="x", y="y", c1="y(0)=1")
    calculator = _calculator(state)
    assert calculator.editor.linear() == "deSolve(y'=2*y and y(0)=1,x,y)"
    assert not calculator.history  # not run: Enter runs it


def test_inverse_binomial_n_dialog() -> None:
    wizard = WIZARDS["invBinomN"]
    assert wizard.title == "Num Trials"
    state = _finish("invBinomN", c="0.5", p="0.5", x="5")
    assert _calculator(state).history[-1].result.text == "12"


def test_finance_solver_ppy_sets_cpy() -> None:
    assert WIZARDS["finance"].copies == (("ppy", "cpy"),)


def test_finance_solver_stores_the_tvm_variables() -> None:
    """The device leaves `tvm.n`, `tvm.i`, ... behind after a calculation (E6)."""
    state = AppState()
    wizard = WIZARDS["finance"]
    known = {"n": "12", "i": "6", "pv": "10000", "fv": "0", "ppy": "12", "cpy": "12"}
    values = {**wizard.defaults(), **known}
    assert wizard.calculate is not None
    found = wizard.calculate(values, "pmt")
    state.store_wizard(wizard, found)
    session = _calculator(state).session
    assert session.eval("tvm.n").text == "12"
    assert session.eval("tvm.pmtat").text == "0"
    assert session.eval("tvm.pv").text == "10000"
    assert abs(float(session.eval("tvm.pmt").text) + 860.664297) < 1e-5


def test_inverse_binomial_dialogs_have_a_matrix_form_box_and_run() -> None:
    """Run 5, E2: "Num Successes" and "Num Trials", each ending with an unticked Matrix Form."""
    for name, title, values, text, result in (
        (
            "invBinom",
            "Num Successes",
            {"c": "0.5", "n": "10", "p": "0.3"},
            "invBinom(0.5,10,0.3)",
            "3",
        ),
        (
            "invBinomN",
            "Num Trials",
            {"c": "0.9", "p": "0.3", "x": "3"},
            "invBinomN(0.9,0.3,3)",
            "7",
        ),
    ):
        wizard = WIZARDS[name]
        assert wizard.title == title
        last = wizard.fields[-1]
        assert (last.label, last.toggle, last.default) == ("Matrix Form", True, "0")
        entry = _calculator(_finish(name, **values)).history[-1]
        assert (entry.text, entry.result.text) == (text, result)


def test_a_ticked_matrix_form_box_pastes_a_last_argument_one() -> None:
    """Run 6, R6-D1: Matrix Form adds `,1` and the answer is a matrix."""
    entry = _calculator(_finish("invBinom", c="0.9", n="10", p="0.5", matrix="1")).history[-1]
    assert entry.text == "invBinom(0.9,10,0.5,1)"
    assert entry.result.text == "[6,0.828125;7,0.9453125]"
    entry = _calculator(_finish("invBinomN", c="0.9", p="0.5", x="5", matrix="1")).history[-1]
    assert entry.text == "invBinomN(0.9,0.5,5,1)"


def test_calculator_statistics_menus_match_the_device_lists() -> None:
    """FR-STAT-004 (emulator run 6, S3): Stat Calculations to G Correlation Matrix,
    Distributions to K Poisson Cdf, Confidence Intervals 1 to 8, Stat Tests 1 to D; unbuilt
    items are grey."""
    statistics = next(item for item in MENU.items if item.label == "Statistics")
    lists = {
        item.label: [(child.key, child.label) for child in item.items] for item in statistics.items
    }
    regressions = ["Linear regression (mx+b)", "Linear regression (a+bx)", "Median-median line"]
    regressions += [f"{kind} regression" for kind in ("Quadratic", "Cubic", "Quartic", "Power")]
    regressions += [f"{kind} regression" for kind in ("Exponential", "Logarithmic", "Sinusoidal")]
    regressions += ["Logistic regression (d=0)", "Logistic regression (d≠0)"]
    calculations = [
        "One-variable statistics…",
        "Two-variable statistics…",
        *(f"{label}…" for label in regressions),
        "Multiple linear regression…",
        "Correlation matrix",
    ]
    keys = "123456789ABCDEFGHIJK"
    assert lists["Stat calculations"] == list(zip(keys, calculations, strict=False))
    distributions = [label for _, label in lists["Distributions"]]
    assert [key for key, _ in lists["Distributions"]] == list(keys)
    assert (distributions[0], distributions[12], distributions[-1]) == (
        "Normal Pdf…",
        "Inverse binomial N…",
        "Poisson Cdf…",
    )
    assert [label for _, label in lists["Confidence intervals"]] == [
        "z Interval…",
        "t Interval…",
        "2-Sample z Interval…",
        "2-Sample t Interval…",
        "1-Prop z Interval…",
        "2-Prop z Interval…",
        "Linear Reg t Intervals…",
        "Multiple Reg Intervals…",
    ]
    assert lists["Stat tests"] == list(
        zip(
            keys,
            [
                "z Test…",
                "t Test…",
                "2-Sample z Test…",
                "2-Sample t Test…",
                "1-Prop z Test…",
                "2-Prop z Test…",
                "χ² GOF…",
                "χ² 2-way Test…",
                "2-Sample F Test…",
                "Linear Reg t Test…",
                "Multiple Reg Tests…",
                "ANOVA…",
                "ANOVA 2-Way…",
            ],
            strict=False,
        )
    )
