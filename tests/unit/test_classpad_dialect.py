# Requirements traced here: FR-CPD-002, FR-PROF-001
"""The ClassPad's CAS dialect, slice 8d (SDD-16 sections 3 and 4): registered beside the
Nspire's but not the default; its numbers, words, errors, store key and solution lists."""

import time
from dataclasses import replace
from decimal import Decimal

import pytest

from cassim.core.compat import sympy_adapter as cas
from cassim.core.dialect import default_dialect, dialect_named
from cassim.core.session import Session, same_value
from cassim.core.settings import Angle, Calc, Domain
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.dialect.format import decimal_text
from cassim.devices.nspire.dialect import NSPIRE


def classpad() -> Session:
    return Session(dialect=CLASSPAD)


def test_the_classpad_is_registered_beside_the_nspire_which_stays_the_default() -> None:
    assert dialect_named("classpad") is CLASSPAD
    assert default_dialect() is NSPIRE


@pytest.mark.parametrize(
    ("value", "number_format", "shown"),
    [
        ("0.09132454269", "normal1", "0.09132454269"),  # digest 3.2: 10 significant digits
        ("16.666666666667", "normal1", "16.66666667"),
        ("0.001666666666667", "normal1", "1.666666667ᴇ-3"),  # below 10⁻²: exponent form
        # Normal 2 waits until 10⁻⁹, and cuts the digits to 13 characters (check 2, G1)
        ("0.001666666666667", "normal2", "0.00166666666"),
        ("0.0006666666666667", "normal2", "0.00066666666"),
        ("0.000911881965555", "normal2", "0.00091188196"),
        ("0.3333333333333", "normal2", "0.3333333333"),
        ("25000000000", "normal1", "2.5ᴇ+10"),  # from 10¹⁰, with the sign
        ("0.5", "normal1", "0.5"),  # no trailing point
        ("16.666666666667", "fix3", "16.667"),
        ("0.0016666", "fix3", "0.002"),
        ("16.666666666667", "sci3", "1.67ᴇ+1"),
        ("25000000000", "sci3", "2.50ᴇ+10"),
        # Fix from 10¹⁰: Normal 1's exponent form, no fixed decimals (check 2, G1)
        ("1" + "0" * 30, "fix2", "1ᴇ+30"),
        ("9999999999.6", "fix2", "1ᴇ+10"),
        ("10000000000", "sci3", "1.00ᴇ+10"),
        ("0.000666666666667", "sci3", "6.67ᴇ-4"),
        ("9999999999.6", "normal1", "1ᴇ+10"),  # the form follows the rounded value
        ("0.00999999999999", "normal1", "0.01"),
    ],
)
def test_numbers_follow_the_number_format(value: str, number_format: str, shown: str) -> None:
    assert decimal_text(Decimal(value), number_format) == shown


def test_basic_format_maps_to_the_shared_settings() -> None:
    standard = basic_format.default_settings()
    assert (standard.calc, standard.angle, standard.domain) == (
        Calc.AUTO,
        Angle.RADIAN,
        Domain.REAL,
    )
    assert standard.digits == "normal1"
    decimal = basic_format.settings({"format": "decimal", "angle": "deg", "domain": "complex"})
    assert (decimal.calc, decimal.angle, decimal.domain) == (
        Calc.APPROXIMATE,
        Angle.DEGREE,
        Domain.RECTANGULAR,
    )
    changed = basic_format.settings({"number_format": "fix2"}, base=decimal)
    assert (changed.digits, changed.angle) == ("fix2", Angle.DEGREE)  # the rest is kept


def test_solutions_are_a_list_and_none_is_no_solution() -> None:
    """Digest section 5: `{x=-2,x=3}`; `solve(abs(x)=-1,x)` is `No Solution`."""
    session = classpad()
    assert session.eval("solve(x^2-x-6=0,x)").text == "{x=-2,x=3}"
    assert session.eval("solve(abs(x)=-1,x)").text == "No Solution"
    assert Session().eval("solve(x^2-x-6=0,x)").text == "x=-2 or x=3"  # the Nspire's own


def test_the_store_key_words_and_errors_are_the_classpads() -> None:
    session = classpad()
    assert session.eval("5=>a").text == "5"  # the store key ⇒, typed =>
    assert session.eval("a+1").text == "6"
    assert session.eval("3<2").text == "FALSE"
    assert session.eval("1+").text == "Invalid Syntax"
    assert session.eval("approx(1/600)").text == "1.666666667ᴇ-3"


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("log(2,8)", "3"),  # log(base,x)
        ("diff(x^4)", "4*x^3"),  # x when no variable is given
        ("diff(x^3-5x^2+x,x,1,2)", "-7"),  # the first derivative at x=2
        ("diff(x^3-5x^2+x,x,2)", "6*x-10"),
        ("int(-2.5)", "-2"),  # int truncates
        ("intg(-2.5)", "-3"),  # intg is the floor
        ("solve(2x-7)", "{x=7/2}"),
        ("solve({2x+y=7,x-y=2},{x,y})", "{x=3,y=1}"),  # a system's solution
        ("solve(x^2-x-6<0,x)", "{-2<x<3}"),  # an inequality's stays whole
        ("fMin(x^2-4x+7,x)", "{MinValue=3,x=2}"),
        ("fMax(-x^2+6x,x,0,5)", "{MaxValue=9,x=3}"),  # with bounds
        ("re(3-4@i)", "3"),
        ("simplify(sin(x)^2+cos(x)^2)", "1"),
    ],
)
def test_the_classpads_spellings_and_argument_orders(line: str, shown: str) -> None:
    """Digest 3.4: the ClassPad's names and argument orders, over the shared catalogue."""
    assert classpad().eval(line).text == shown


@pytest.mark.parametrize(
    ("line", "value"),
    [
        ("normCDf(40,60,10,50)", 0.6826894921),  # (lo,hi,σ,μ)
        ("normCDf(-1,1,2)", 0.3829249225),  # σ=2 with μ left out: μ=0
        ("normCDf(-1,1)", 0.6826894921),  # σ=1, μ=0
        ("invNormCDf(0.95,2,10)", 13.28970725),  # (p,σ,μ)
        ("invNormCDf(0.975)", 1.959963985),  # σ=1, μ=0
        ('invNormCDf("R",0.025)', 1.959963985),  # the right tail
        ('invNormCDf("C",0.95)', 1.959963985),  # a central interval's upper bound
        ("normPDf(37.5,2,35)", 0.09132454269),  # (x,σ,μ): the Examples booklet's 0709
        ("normPDf(1,2)", 0.1760326634),  # σ=2 with μ left out: μ=0
        ("normPDf(0)", 0.3989422804),  # σ=1, μ=0
        ("poissonPDf(10,6)", 0.04130309341),  # (x,λ): 0712
        ("poissonCDf(2,3,2.26)", 0.4672462698),  # (lo,hi,λ): 0713
        ("invPoissonCDf(0.8074,2.26)", 3),  # (p,λ): the least x with P(X<=x) >= p, 0714
        ("invPoissonCDf(0,2)", 0),
        ("binomialPDf(3,6,0.4)", 0.27648),  # (x,n,p)
        ("binomialCDf(0,2,8,0.3)", 0.55177381),  # (lo,hi,n,p)
        ("stdDev({3,4,4,6,7,9,10,12})", 3.226563851),  # the sample form
    ],
)
def test_the_classpads_distributions_and_statistics(line: str, value: float) -> None:
    assert float(classpad().eval(f"approx({line})").text) == pytest.approx(value, rel=1e-9)


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("solve(sin(x)=1/2,x)", "{x=2*π*constn(1)+π/6,x=2*π*constn(2)+5*π/6}"),  # check 1
        ("dSolve(y''=-9y,x,y)", "{y=const(1)*cos(3*x)+const(2)*sin(3*x)}"),
        ("dSolve(y'=2y,x,y,x=0,y=3)", "{y=3*ⅇ^(2*x)}"),  # conditions in pairs
        ("dSolve(y''=-9y,x,y,x=0,y=1,x=0,y'=0)", "{y=cos(3*x)}"),  # a derivative's value
        ("dSolve(y'=x^2+y^2,x,y)", "{y'=x^2+y^2}"),  # no solution: the equation (check 1)
        ("impDiff(x^2+y^2=25,x,y)", "y'=-x/y"),
        ("rSolve(a(n+1)=a(n)+5,a(1)=4)", "{a(n)=5*n-1}"),
        ("trn([[1,2][3,4]])", "[[1,3][2,4]]"),  # each row in its own brackets
        ("[[1][1]]", "[[1][1]]"),
        ("[2,5]", "[2,5]"),  # one row
        ("angle([1,0],[1,√3])", "π/3"),
        ("toPol([1,1])", "[√2 ∠(π/4)]"),
        ("arg(-1+√3*@i)", "2*π/3"),
        ("toFrac(0.375)", "3/8"),
        ("a*x+b|{a=2,b=5}", "2*x+5"),  # a list of conditions after |
        ("x^2/4+y^2/9=1", "x^2/4+y^2/9=1"),
    ],
)
def test_more_of_the_classpads_catalogue_and_forms(line: str, shown: str) -> None:
    """Slice 8d: the ClassPad's arbitrary constants, prime notation, matrices, vectors and
    recurrences (digest 3.3, 3.4 and 5)."""
    assert classpad().eval(line).text == shown


def test_sum_takes_frequencies() -> None:
    """Check 6 AP32 (FR-CPD-003): 1·5+2·4+3·6 is 31. A number is still the item to start
    from."""
    assert classpad().eval("sum({1,2,3})").text == "6"
    assert classpad().eval("sum({1,2,3},{5,4,6})").text == "31"
    assert classpad().eval("sum({1,2,3},{5,4})").error is not None
    assert classpad().eval("sum({1,2,3},2)").text == "5"


def test_solve_reads_a_stored_equation_and_drops_where_a_root_is_real() -> None:
    session = classpad()
    session.eval("x^2/4+y^2/9=1")
    found = session.eval("solve(ans,y)")
    assert found.text.startswith("{y=")
    assert "≥" not in found.text
    wanted = session.eval("{y=-3*√(4-x^2)/2,y=3*√(4-x^2)/2}").value
    assert found.value is not None
    assert wanted is not None
    assert same_value(found.value, wanted)


def test_names_are_case_sensitive_on_the_classpad() -> None:
    """Digest 3.7: `A` and `a` are two variables; the Nspire folds them."""
    session = classpad()
    session.eval("1=>A")
    assert session.eval("a").text == "a"
    assert Session().eval("1→A").text == "1"


def test_complex_mode_solves_over_the_complex_numbers_real_roots_first() -> None:
    session = Session(basic_format.settings({"domain": "complex"}), dialect=CLASSPAD)
    assert session.eval("solve(z^3=8,z)").text == "{z=2,z=-1-√3*ⅈ,z=-1+√3*ⅈ}"
    assert classpad().eval("solve(z^2+2z+5=0,z)").text == "No Solution"  # Real


def test_fmin_of_a_stored_decimal_expression() -> None:
    """`ans` in Decimal mode keeps `^0.5`, on which SymPy's solveset never ends."""
    session = Session(basic_format.settings({"format": "decimal"}), dialect=CLASSPAD)
    session.eval("((t-3)^2+(2*t+1)^2)^0.5")
    assert session.eval("fMin(ans,t,0,3)").text == "{MinValue=3.130495168,t=0.2}"


def test_an_unknown_run_of_letters_is_single_letter_variables() -> None:
    """SDD-16 3.3 and digest 3.3: `ab` is `a·b` unless `ab` is stored or built in; a power or
    `!` takes the last letter; `ab(3+b)` is a call. The Nspire keeps `ab` whole."""
    session = classpad()
    assert session.eval("2ab").text == "2*a*b"
    assert session.eval("xy^2").text == "x*y^2"
    session.eval("3=>a")
    session.eval("4=>b")
    assert session.eval("ab").text == "12"
    session.eval("7=>abc")
    assert session.eval("abc").text == "7"  # a stored name stays whole
    assert session.eval("solve(xy=1,y)").text == "{y=1/x}"
    assert session.eval("fMin(x^2,x)").text == "{MinValue=0,x=0}"  # a ClassPad word
    assert session.eval("ab(3+b)").text == "ab(7)"
    assert Session().eval("xy^2").text == "xy^2"


def test_a_line_starting_with_an_operator_starts_with_ans() -> None:
    """Digest 3.3: `+`, `×`, `÷` and `^` first insert ans; `-` is the (−) key."""
    session = classpad()
    session.eval("5")
    assert session.eval("+2").text == "7"
    assert session.eval("*3").text == "21"
    assert session.eval("^2").text == "441"
    assert session.eval("-1").text == "-1"


def test_with_is_the_weakest_operator() -> None:
    """Digest 3.3: `|` is below `and` and `or`."""
    assert classpad().eval("x+y|x=1 and y=2").text == "3"


def test_a_false_condition_says_no_solution_on_the_classpad_only() -> None:
    """ClassPad emulator check 1 (restricted-domain-3): `g(5)` outside `Define g(x)=…|0≤x≤3`
    gives `No Solution`. The Nspire's `|` is unchanged until its emulator says otherwise."""
    session = classpad()
    session.eval("Define g(x)=(x-2)^2+1|0<=x<=3")
    assert [session.eval(line).text for line in ("g(1)", "g(5)", "g(x)")] == [
        "2",
        "No Solution",
        "(x-2)^2+1",
    ]
    assert session.eval("x^2|x=5 and x>7").text == "No Solution"
    assert session.eval("x^2+1|0<=x<=3").text == "x^2+1"  # nothing known: kept
    assert Session(dialect=NSPIRE).eval("x^2|x=5 and x>7").text == "25"


def test_the_classpad_reads_back_undefined_and_expr_reads_its_own_syntax() -> None:
    session = classpad()
    assert session.eval("Undefined").text == "Undefined"  # not U·d²·e²·f·i·n²
    assert session.eval("Undefined+1").text == "Undefined"
    assert session.eval('expr("√4")').text == "2"  # the ClassPad's √ without brackets
    nspire = Session(dialect=NSPIRE)
    assert nspire.eval("3→undefined").text == "3"  # still a variable name on the Nspire


def test_fmax_of_a_sum_of_sines_finishes_with_the_devices_value() -> None:
    """2024 Methods B Q3 (Chajgm1wP-8 5:55): the device gives `{MaxValue=725.395632, x=22.…}`.
    Looking for every tie hung on the radical maximum; now only a simple value is tied."""
    session = classpad()
    found = session.eval("fMax(-350*pi/3*sin(pi*x/6)-400*pi/3*sin(pi*x/3)+30,x,0,36)")
    value, point = session.eval(f"approx({found.text})").text.strip("{}").split(",")
    assert float(value.split("=")[1]) == pytest.approx(725.395632, rel=1e-8)
    # The maxima repeat every 12 (10.24, 22.24, 34.24): the device's numeric search gave 22.2,
    # CASSim's exact one gives the first. A known difference, not yet matched.
    offset = (float(point.split("=")[1]) - 10.2437) % 12
    assert min(offset, 12 - offset) == pytest.approx(0, abs=1e-3)


def test_standard_mode_turns_a_typed_decimal_into_a_fraction() -> None:
    """ClassPad emulator check 1, E2 and E1: Standard reads a decimal as a fraction (a long one as
    a near fraction); Decimal keeps it. The Nspire's Auto mode keeps its decimals."""
    session = classpad()
    lines = ("0.234+0.0716", "(0.234-0.0716)*35", "0.0099999999999", "diff(x^2.5)")
    assert [session.eval(line).text for line in lines] == [
        "191/625",
        "1421/250",
        "999999999/99999999901",
        "5*x^(3/2)/2",
    ]
    # ClassPad check 2, H1: thirteen 3s stay exact; fifteen digits give the device's fraction
    assert session.eval("0.3333333333333").text == "3333333333333/10000000000000"
    assert session.eval("0.123456789012345").text == "6858705/55555511"
    # check 3, M1: within 1ᴇ-15, not 1ᴇ-14 (π's 5419351/1725033 is 2.5ᴇ-14 off; 1/7 is too far)
    assert session.eval("3.14159265358979").text == "69305155/22060516"
    assert session.eval("0.12345678901234").text == "2743468/22222091"
    assert session.eval("0.1428571428571").text == "476190476190/3333333333331"
    assert session.eval("0.1+0.2").text == "3/10"
    assert session.eval("1.5x+0.25").text == "3*x/2+1/4"
    assert session.eval("sin(0.5)").text == "sin(1/2)"
    assert session.eval("2/4ᴇ10").text == "1/20000000000"  # ᴇ binds before ÷ (G2)
    assert session.eval("9999999999.6").text == "49999999998/5"
    session.settings = basic_format.settings({"format": "decimal"})
    assert session.eval("0.234+0.0716").text == "0.3056"
    assert Session(dialect=NSPIRE).eval("0.234+0.0716").text == "0.3056"


def test_factor_works_over_the_complex_numbers_in_complex_mode_and_there_is_no_cfactor() -> None:
    """ClassPad emulator check 1 (factor-over-c, abs-equation)."""
    session = classpad()
    assert session.eval("cFactor(z^2+9)").text == "cFactor(z^2+9)"  # an unknown function
    assert session.eval("factor(z^2+9)").text == "z^2+9"
    assert session.eval("absExpand(abs(2x-1)=5)").text == "2*x-1=5 or 2*x-1=-5"
    session.settings = basic_format.settings({"domain": "complex"})
    assert session.eval("factor(z^2+9)").text == "(z-3*ⅈ)*(z+3*ⅈ)"
    assert session.eval("factor(2x^2+5x-3)").text == "(x+3)*(2*x-1)"  # no monic factors
    assert Session(dialect=NSPIRE).eval("cFactor(z^2+9)").text != "cFactor(z^2+9)"


def test_general_solutions_are_written_as_the_classpad_writes_them() -> None:
    """ClassPad emulator check 1 (F1c, F2, F10, trig-general): each family has its own constant,
    written after π, with its offset nearest zero; a condition on x picks the members."""
    session = classpad()
    assert session.eval("solve(2cos(x)=1,x)").text == "{x=2*π*constn(1)-π/3,x=2*π*constn(2)+π/3}"
    assert session.eval("ans|-pi<=x<=pi").text == "{x=-π/3,x=π/3}"
    session.new_problem()
    assert session.eval("solve(sin(2x+pi/6)=1/2,x)").text == "{x=π*constn(1),x=π*constn(2)+π/3}"
    session.new_problem()
    assert session.eval("fMax(sin(x),x,-infinity,infinity)").text == (
        "{MaxValue=1,x=2*π*constn(1)+π/2}"
    )
    session.new_problem()
    session.eval("solve(sin(x)=1/2,x)")
    assert session.eval("ans|10<x<11").text == "No Solution"


def test_what_the_interactive_dialogs_enter_runs() -> None:
    """ClassPad emulator check 1, C2c, C6 and C11: a tolerance on ∫ and fMax, and dSolve's
    conditions written `y(0)=2`."""
    session = classpad()
    assert session.eval("dSolve(y'=y,x,y,y(0)=2)").text == "{y=2*ⅇ^x}"
    assert session.eval("dSolve(y''=-9y,x,y,y(0)=1,y'(0)=3)").text == "{y=sin(3*x)+cos(3*x)}"
    assert session.eval("dSolve(y'=y,x,y,x=0,y=2)").text == "{y=2*ⅇ^x}"
    assert session.eval("fMax(x^2,x,-2,1,4)").text == "{MaxValue=4,x=-2}"
    assert session.eval("∫(x^2,x,0,1,1ᴇ-5)").text == "0.3333333333"


def test_the_classpad_closes_the_brackets_left_open() -> None:
    """ClassPad emulator check 1, E4d: `(2` gives 2. The Nspire reports the missing bracket."""
    session = classpad()
    assert [session.eval(line).text for line in ("(2", "sin(pi/2", '"(("')] == ["2", "1", '"(("']
    assert session.eval("2+3)").error is not None
    assert Session(dialect=NSPIRE).eval("(2").error is not None


def test_normal_and_a_systems_order_as_the_emulator_gives_them() -> None:
    """ClassPad emulator check 1, F4a and F5: answers follow the variable list, normal gives the
    right side only, and a negative sum is not taken out of brackets."""
    session = classpad()
    assert session.eval("solve({x+y=3,x-y=1},{y,x})").text == "{y=1,x=2}"
    assert session.eval("solve(x^3-2x^2-9x+18=0,x)").text == "{x=-3,x=2,x=3}"
    assert session.eval("normal(x^2,x,1)").text == "-x/2+3/2"
    assert session.eval("tanLine(x^2,x,1)").text == "2*x-1"


def test_a_letter_before_brackets_is_a_function_call() -> None:
    """`a(a-3)` is the function a at a-3, not a product, and stays as typed: `ans|a=1` gives
    `a(-2)` (the owner's emulator screenshot, 2026-12-02, of x from a computer's keyboard). x, y
    and z multiply (Simon, 2026-12-27): `test_classpad_products.py`."""
    session = Session(basic_format.default_settings(), dialect=CLASSPAD)
    assert session.eval("a(a-3)").text == "a(a-3)"
    assert session.eval("ans|a=1").text == "a(-2)"


def test_a_family_with_a_parameter_in_its_step_and_an_empty_list_with_a_condition() -> None:
    """Batch review 2026-12-02: `solve(sin(a*x)=0,x)` gave an internal error putting
    `π/a`-step families in order, and `{}|x>0` showed No Solution though nothing was left
    out."""
    session = classpad()
    assert "Internal error" not in session.eval("solve(sin(a*x)=0,x)").text
    assert session.eval("{}|x>0").text == "{}"
    assert classpad().eval("solve(sin(x)=0,x)").text == "{x=π*constn(1)}"  # a fresh session


def test_inv_poisson_cdf_refuses_an_area_outside_0_to_1() -> None:
    assert classpad().eval("invPoissonCDf(1.5,2)").text == "Domain"
    assert classpad().eval("invPoissonCDf(0.5,-2)").text == "Domain"


def test_inv_poisson_cdf_agrees_with_poisson_cdf_and_is_quick_for_a_large_rate() -> None:
    """Batch review 2026-12-03: it added up poissCdf from 0 at every count, which took minutes
    for a large λ (Cancel must work within 1 s, NFR-PERF-004)."""
    session = classpad()
    for area, rate in ((0.8074, 2.26), (0.5, 7), (0.05, 30), (0.999, 4)):
        found = int(session.eval(f"invPoissonCDf({area},{rate})").text)
        below = float(session.eval(f"poissonCDf(0,{found},{rate})").text)
        assert below >= area
        if found:
            assert float(session.eval(f"poissonCDf(0,{found - 1},{rate})").text) < area
    started = time.process_time()
    assert 5000 < int(session.eval("invPoissonCDf(0.999,5000)").text) < 5300
    assert time.process_time() - started < 1


def test_each_entry_numbers_its_arbitrary_constants_from_one() -> None:
    """ClassPad check 2, H4: a second solve or dSolve starts at constn(1) and const(1) again;
    a tie between offsets takes the negative one."""
    session = classpad()
    first = session.eval("solve(sin(x)=1/2,x)").text
    assert first == "{x=2*π*constn(1)+π/6,x=2*π*constn(2)+5*π/6}"
    assert session.eval("solve(sin(x)=1/2,x)").text == first
    assert session.eval("solve(cos(x)=0,x)").text == "{x=π*constn(1)-π/2}"
    assert session.eval("solve(tan(x)=1,x)").text == "{x=π*constn(1)+π/4}"
    assert session.eval("dSolve(y'=y,x,y)").text == "{y=const(1)*ⅇ^x}"
    assert session.eval("dSolve(y'=y,x,y)").text == "{y=const(1)*ⅇ^x}"
    nspire = Session(dialect=NSPIRE)
    nspire.eval("solve(sin(x)=1/2,x)")
    assert "@n2" in nspire.eval("solve(sin(x)=1/2,x)").text  # the Nspire goes on counting


def test_conditions_on_solutions_as_the_classpad_applies_them() -> None:
    """ClassPad check 2, H5: a condition that bounds no family is kept beside it, joined by
    `and`; one that leaves nothing is No Solution, and so is a false list of equations."""
    session = classpad()
    assert session.eval("solve(sin(x)=1/2,x)|x>0").text == (
        "{x>0 and x=2*π*constn(1)+π/6,x>0 and x=2*π*constn(2)+5*π/6}"
    )
    assert session.eval("solve(sin(x)=1/2,x)|0<=x<=4pi").text == (
        "{x=π/6,x=5*π/6,x=13*π/6,x=17*π/6}"
    )
    assert session.eval("solve(cos(x)=1/2,x)|-pi<x<pi").text == "{x=-π/3,x=π/3}"
    assert session.eval("ans|x>5").text == "No Solution"
    assert session.eval("x^2|{x=3}").text == "9"
    assert session.eval("{x=2}|{x=3}").text == "No Solution"
    assert session.eval("solve(x^2=4,x)|x>0").text == "{x=2}"


def test_a_solve_the_conditions_cannot_pick_from_leaves_no_trace_of_the_first_attempt() -> None:
    """FR-CPD-002: `solve(...)|conditions` solves without the conditions first, to pick from a
    family; when nothing can be picked it solves again, and the first attempt's warnings and
    arbitrary constants are not kept."""
    session = classpad()
    result = session.eval("solve(sin(x)*(x-2)=0,x)|x>0 and y>2")
    assert result.text == "solve((x-2)*sin(x)=0,x)"
    assert "Solved numerically: there may be other solutions" not in result.warnings
    counters = cas.ArbitraryConstants()
    with cas.arbitrary_constants(counters):
        before = cas.arbitrary_snapshot()
        cas.fresh_integers(2)
        cas.restore_arbitrary(before)
        assert str(cas.fresh_integer()) == "@n1"  # the thrown-away attempt used none up


def test_an_empty_or_unclosed_argument_is_ans() -> None:
    """ClassPad check 2, H7: `sin(` and `sin()` are sin(ans), and ans is 0 before a result."""
    session = classpad()
    assert session.eval("sin(").text == "0"
    assert session.eval("7").text == "7"
    assert session.eval("cos()").text == "cos(7)"
    assert session.eval("sin(").text == "sin(cos(7))"
    assert Session(dialect=NSPIRE).eval("sin()").error is not None


def test_define_refuses_a_function_that_calls_itself() -> None:
    """ClassPad check 2, G3 and follow-up 1: Circular Reference at Define, directly, through
    another function or in a piecewise branch; a refused redefinition leaves none."""
    session = classpad()
    assert session.eval("Define r(x)=r(x-1)").error == "Circular Reference"
    assert session.eval("Define r(x)=piecewise(x<0,0,r(x-1))").error == "Circular Reference"
    assert session.eval("Define p(x)=q(x-1)").text == "done"
    assert session.eval("Define q(x)=p(x)").error == "Circular Reference"
    assert session.eval("DelVar p").text == "done"
    assert session.eval("p(1)").text == "p(1)"
    assert session.eval("Define r(x)=x").text == "done"
    assert session.eval("Define r(x)=r(x-1)+1").error == "Circular Reference"
    assert session.eval("r(5)").text == "r(5)"  # the old r went with it
    assert Session(dialect=NSPIRE).eval("Define r(x)=r(x-1)").text == "Done"


def test_the_classpads_piecewise_dms_proper_fractions_and_factor_order() -> None:
    """ClassPad check 2: piecewise(condition, value, otherwise) (G9a, K14); dms exact in
    Standard (K17); propFrac puts a negative's fraction first (K23); factor's linear factors
    in order of their roots (K11)."""
    session = classpad()
    assert session.eval("piecewise(x<0,x^2,piecewise(x≥0,x,1/0))").text == "Undefined"
    assert session.eval("piecewise(2>0,5,6)").text == "5"
    assert session.eval("piecewise(2<0,5,6)").text == "6"
    assert session.eval("dms(3,5,6)").text == "617/200"
    assert session.eval("dms(2,30,0)").text == "5/2"
    assert session.eval("propFrac(7/3)").text == "2+1/3"
    assert session.eval("propFrac(1.2)").text == "1+1/5"
    assert session.eval("propFrac(-7/3)").text == "-1/3-2"
    assert session.eval("propFrac(-1/3)").text == "-1/3"
    assert session.eval("factor(x^2-1)").text == "(x+1)*(x-1)"
    assert session.eval("factor(x^2-5x+6)").text == "(x-2)*(x-3)"
    # check 3, M3: the higher degree first, a + before a −; single terms first (corpus factor-1)
    assert session.eval("factor(x^2-y^2)").text == "(x+y)*(x-y)"
    assert session.eval("factor(x^3-1)").text == "(x^2+x+1)*(x-1)"
    assert session.eval("factor(x^3-x)").text == "x*(x+1)*(x-1)"
    session.settings = basic_format.settings({"format": "decimal"})
    assert session.eval("dms(3,5,6)").text == "3.085"


def test_a_negative_zero_keeps_its_sign_in_fix() -> None:
    """ClassPad check 2, G1: -0.0016666 in Fix 2 is `-0.00`."""
    session = Session(
        basic_format.settings({"format": "decimal", "number_format": "fix2"}), dialect=CLASSPAD
    )
    assert session.eval("-0.0016666").text == "-0.00"


@pytest.mark.parametrize("domain", [Domain.REAL, Domain.RECTANGULAR])
def test_factor_of_a_number_is_its_prime_factors_on_the_classpad(domain: Domain) -> None:
    """FR-CAT-001: `factor(360)` is `2^3·3^2·5` on the ClassPad as on the Nspire, in Real and
    in Complex mode (where `factor` otherwise factors over the complex numbers)."""
    session = classpad()
    session.settings = replace(session.settings, domain=domain)
    result = session.eval("factor(360)")
    assert (result.text, result.latex) == ("2^3*3^2*5", r"2^{3} \cdot 3^{2} \cdot 5")
    assert session.eval("factor(-12)").text == "-2^2*3"
    assert session.eval("ans+12").text == "0"
