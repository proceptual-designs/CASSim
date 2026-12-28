# Requirements traced here: FR-CAT-001
"""Built-in functions and commands (M1d slice 1): elementary, algebra, lists, matrices, `when`."""

import pytest

from cassim.core.session import Session, same_value
from cassim.core.settings import Angle, Calc, CasMode, Settings

DEGREE = Settings(angle=Angle.DEGREE)
GRADIAN = Settings(angle=Angle.GRADIAN)
CAS_OFF = Settings(cas_mode=CasMode.OFF)


def run(*lines, settings=None):
    session = Session(settings)
    result = None
    for line in lines:
        result = session.eval(line)
    assert result is not None
    return result


def text(*lines, settings=None):
    result = run(*lines, settings=settings)
    assert result.error is None, result.error
    return result.text


def error(*lines, settings=None):
    return run(*lines, settings=settings).error


def same(line, wanted, settings=None):
    """The value of `line` equals the value of `wanted`, which is read in Auto mode."""
    got = run(line, settings=settings).value
    expected = run(wanted).value
    assert got is not None
    assert expected is not None
    assert same_value(got, expected), f"{line} gave {text(line, settings=settings)}"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("sec(pi/3)", "2"),
        ("csc(pi/6)", "2"),
        ("cot(pi/4)", "1"),
        ("sinh(ln(2))", "3/4"),
        ("cosh(0)", "1"),
        ("tanh(0)", "0"),
        ("arcsin(1/2)", "pi/6"),
        ("arcsin(-1)", "-pi/2"),
        ("arccos(-1/2)", "2*pi/3"),
        ("arctan(1)", "pi/4"),
        ("abs(3+4*@i)", "5"),
        ("abs(-3)", "3"),
        ("conj(3+4*@i)", "3-4*@i"),
        ("real(3+4*@i)", "3"),
        ("imag(3+4*@i)", "4"),
        ("angle(1+@i)", "pi/4"),
        ("sign(-3)", "-1"),
        ("floor(-2.5)", "-3"),
        ("int(-2.5)", "-3"),
        ("ceiling(2.3)", "3"),
        ("iPart(-7/3)", "-2"),
        ("fPart(-7/3)", "-1/3"),
        ("round(3.14159,2)", "3.14"),
        ("round(-2.5)", "-2.5"),  # 12 places by default (emulator check 6, D4)
        ("round(-2.5,0)", "-3"),
        ("log(1000)", "3"),
        ("log(8,2)", "3"),
        ("exact(0.75)", "3/4"),
        ("nPr(6,2)", "30"),
        ("nCr(10,3)", "120"),
        ("gcd(12,18)", "6"),
        ("lcm(12,18)", "36"),
        ("mod(17,5)", "2"),
        ("sin({0,pi/2})", "{0,1}"),
        ("abs({-1,2,-3})", "{1,2,3}"),
    ],
)
def test_elementary(line, wanted):
    same(line, wanted)


def test_symbolic_results_print_as_ti_does():
    assert text("abs(x-1)") == "abs(x-1)"
    assert text("arcsin(x)") == "sin⁻¹(x)"
    assert text("log(7)") == "log(7)"  # drawn log₁₀(7) (emulator run 9, R9-A3)
    assert text("arcsinh(1)") == "sinh⁻¹(1)"
    assert text("arcsinh(0)") == "0"


@pytest.mark.parametrize(
    ("line", "settings", "wanted"),
    [
        ("arcsin(1/2)", DEGREE, "30"),
        ("arccos(0)", DEGREE, "90"),
        ("arcsin(1)", GRADIAN, "100"),
        ("arctan(1)", GRADIAN, "50"),
        ("sin(30)", DEGREE, "1/2"),
        ("sec(60)", DEGREE, "2"),
        ("arcsin(0.5)", DEGREE, "30."),
        ("sinh(0)", DEGREE, "0"),  # hyperbolic functions take no angle
    ],
)
def test_angle_mode(line, settings, wanted):
    same(line, wanted, settings)


def test_argument_counts_are_checked():
    assert error("sin()") == "Too few arguments"
    assert error("sin(1,2)") == "Too many arguments"
    assert error("round(1,2,3)") == "Too many arguments"
    assert error("nPr(5)") == "Too few arguments"
    assert error("expand()") == "Too few arguments"


def test_round_places_must_be_an_integer():
    assert error("round(1.234,x)") == "Domain error"
    assert error("round(x)") == "Data type"


@pytest.mark.parametrize("line", ["expand((x+1)^2)", "exact(0.5)"])
def test_cas_only_functions_are_refused_in_cas_off(line):
    assert "restricted" in error(line, settings=CAS_OFF)


def test_when_chooses_a_branch_and_runs_only_that_one():
    session = Session()
    session.eval("f(x):=when(x<0,-x,x^2)")
    assert session.eval("f(-2)").text == "2"
    assert session.eval("f(3)").text == "9"
    assert text("when(1>2,5)") == "undef"
    assert text("when(1<2,5,1/0)") == "5"  # the other branch is never run
    assert text("when(x<0,-x,x)") == "when(x<0,-x,x)"  # undecided stays as it is
    assert text("when(x<0,1,2,3)") == "3"


def test_recursive_definition_ends_through_when():
    session = Session()
    session.eval("u(n):=when(n=1,2,u(n-1)+3)")
    assert session.eval("u(5)").text == "14"
    assert session.eval("u(1)").text == "2"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("seq(n^2,n,1,5)", "{1,4,9,16,25}"),
        ("seq(2^k,k,0,4)", "{1,2,4,8,16}"),
        ("seq(n,n,5,1,-2)", "{5,3,1}"),
        ("seq(n,n,1,10,4)", "{1,5,9}"),
        ("seq(n,n,1,0)", "{}"),
        ("seq(3+4*(n-1),n,1,5)", "{3,7,11,15,19}"),
        ("sum({1,2,3})", "6"),
        ("sum({1,2,3,4},2,3)", "5"),
        ("sum(seq(n,n,1,100))", "5050"),
        ("sum(seq(2*k-1,k,1,10))", "100"),
        ("sum(seq(1/(k*(k+1)),k,1,10))", "10/11"),
        ("product({1,2,3,4})", "24"),
        ("max({1,5,3})", "5"),
        ("min({4,2,8})", "2"),
        ("max(3,7)", "7"),
        ("mean({1,2,3,4})", "5/2"),
        ("median({1,2,3,4,10})", "3"),
        ("median({1,2,3,4})", "5/2"),
        ("stDevSamp({2,4,4,4,5,5,7,9})", "4*sqrt(14)/7"),
        ("stDevPop({2,4,4,4,5,5,7,9})", "2"),
        ("varSamp({2,4,4,4,5,5,7,9})", "32/7"),
        ("varPop({2,4,4,4,5,5,7,9})", "4"),
        ("cumulativeSum({1,2,3})", "{1,3,6}"),
        ("dim({1,2,3})", "3"),
        ("dim([1,2,3;4,5,6])", "{2,3}"),
        ("mean({0.5,1.5})", "1."),
    ],
)
def test_lists(line, wanted):
    same(line, wanted)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("seq(x,3,1,5)", "Syntax error"),
        ("seq(n,n,1,10,0)", "Domain error"),
        ("seq(n,n,1,x)", "Data type"),
        ("seq(n,n,1,1ᴇ9)", "Memory"),
        ("sum({1,2,3},4)", "Domain error"),
        ("sum(5)", "Data type"),
        ("median({})", "Dimension error"),  # mean({}) is undef (emulator check 6, D7)
        ("stDevSamp({1})", "Domain error"),
        ("dim(5)", "Data type"),
    ],
)
def test_list_errors(line, message):
    assert error(line) == message


def test_seq_index_does_not_leak_and_sees_variables():
    assert text("a:=2", "seq(a*n,n,1,3)") == "{2,4,6}"
    assert text("seq(n,n,1,3)", "n") == "n"
    assert text("n:=7", "seq(n,n,1,3)", "n") == "7"


def test_seq_inside_a_function_body():
    assert text("f(m):=seq(k^2,k,1,m)", "f(3)") == "{1,4,9}"


def test_sorting_a_stored_list():
    assert text("l:={3,1,2}", "SortA l", "l") == "{1,2,3}"
    assert text("l:={3,1,2}", "SortD l", "l") == "{3,2,1}"
    assert text("l:={3,1,2}", "SortA l") == "Done"


def test_sorting_reorders_the_other_lists_to_match():
    assert text("a:={3,1,2}", "b:={10,20,30}", "SortA a,b", "b") == "{20,30,10}"
    assert text("a:={3,1,2}", "b:={10,20,30}", "SortD a,b", "b") == "{10,30,20}"
    assert error("a:={3,1,2}", "b:={1,2}", "SortA a,b") == "Dimension mismatch"


def test_sorting_needs_a_variable_holding_a_list():
    assert error("SortA {3,1,2}") == "Argument must be a variable name"
    assert error("SortA nothing") == "Data type"
    assert error("a:=5", "SortA a") == "Data type"
    assert error("SortA") == "Too few arguments"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("det([1,2;3,4])", "-2"),
        ("det([2,1;1,3])", "5"),
        ("det([[1,2,3],[4,5,6],[7,8,10]])", "-3"),
        ("identity(2)", "[1,0;0,1]"),
        ("[1,2;3,4]^-1", "[-2,1;3/2,-1/2]"),
        ("[[1,2,3],[4,5,6],[7,8,10]]^(-1)", "[[-2/3,-4/3,1],[-2/3,11/3,-2],[1,-2,1]]"),
        ("[1,2;3,4]^2", "[7,10;15,22]"),
        ("[1,2;3,4]^0", "[1,0;0,1]"),
        ("rref([1,2,3;4,5,6])", "[1,0,-1;0,1,2]"),
        ("rref([[1,2,3,4],[2,5,7,9],[1,0,1,2]])", "[[1,0,1,2],[0,1,1,1],[0,0,0,0]]"),
        ("simult([1,2;3,4],[5;6])", "[-4;9/2]"),
        ("augment([1,2;3,4],[5;6])", "[1,2,5;3,4,6]"),
        ("augment({1,x},{3})", "{1,x,3}"),
        ("augment({},{2})", "{2}"),
        ("dotP([1,2,3],[4,5,6])", "32"),
        ("dotP({1,2,3},{4,5,6})", "32"),
        ("crossP([1,0,0],[0,1,0])", "[0,0,1]"),
        ("crossP([1,2,3],[4,5,6])", "[-3,6,-3]"),
        ("crossP({1,0,0},{0,1,0})", "{0,0,1}"),
        ("crossP([1,0],[0,1])", "[0,0,1]"),
        ("norm([3,4])", "5"),
        ("norm([1,2;3,4])", "sqrt(30)"),
        ("unitV([3,4])", "[3/5,4/5]"),
        ("[1,2;3,4]*[0,1;1,0]", "[2,1;4,3]"),
    ],
)
def test_matrices_and_vectors(line, wanted):
    same(line, wanted)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("[1,2;2,4]^-1", "Singular matrix"),
        ("[1,2,3]^2", "Dimension mismatch"),
        ("[1,2;3,4]^(1/2)", "Domain error"),
        ("det([1,2,3;4,5,6])", "Dimension mismatch"),
        ("dotP([1,2],[1,2,3])", "Dimension mismatch"),
        ("crossP([1,2,3,4],[1,2,3,4])", "Dimension mismatch"),
        ("simult([1,2;2,4],[1;2])", "Singular matrix"),
        ("simult([1,2;3,4],[1;2;3])", "Dimension mismatch"),
        ("augment([1,2;3,4],[1,2,3])", "Dimension mismatch"),
        ("identity(0)", "Domain error"),
        ("unitV([0,0])", "Domain error"),
        ("det(5)", "Data type"),
    ],
)
def test_matrix_errors(line, message):
    assert error(line) == message


def test_a_name_that_is_not_a_function_echoes_even_with_a_list_argument():
    assert text("transpose([1,2;3,4])") == "transpose([1,2;3,4])"
    assert text("stdDev({2,4,4,4,5,5,7,9})") == "stddev({2,4,4,4,5,5,7,9})"
    assert text("sort({3,1,2})") == "sort({3,1,2})"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("expand((x+1)^3)", "x^3+3*x^2+3*x+1"),
        ("expand((x-2)*(x-3))", "x^2-5*x+6"),
        ("factor(x^4-1)", "(x-1)*(x+1)*(x^2+1)"),
        ("factor(x^4-1,x)", "(x-1)*(x+1)*(x^2+1)"),
        ("factor(x^3-8)", "(x-2)*(x^2+2*x+4)"),
        ("completeSquare(x^2+4*x+1,x)", "(x+2)^2-3"),
        ("completeSquare(2*x^2-3*x,x)", "2*(x-3/4)^2-9/8"),
        ("completeSquare(-2*a^2-a,a)", "1/8-2*(a+1/4)^2"),
        (
            "completeSquare(-2*a^2-a+b^2-5*b+1,a,b)",
            "-2*(a+1/4)^2+(b-5/2)^2-41/8",
        ),
        (
            "completeSquare(-2*a^2-a+b^2-5*b+1,{a,b})",
            "-2*(a+1/4)^2+(b-5/2)^2-41/8",
        ),
        (
            "completeSquare(-2*a^2-a+b^2-5*b+a*b,{a,b})",
            "-2*(a+1/4)^2+(b-5/2)^2+(8*a*b-49)/8",
        ),
        ("completeSquare(x^4+4*x^2+1,x^2)", "(x^2+2)^2-3"),
        ("propFrac((x^2+1)/(x-1))", "2/(x-1)+x+1"),
        ("comDenom(1/x+1/(x+1))", "(2*x+1)/(x^2+x)"),
    ],
)
def test_algebra(line, wanted):
    same(line, wanted)


@pytest.mark.parametrize(
    ("line", "shown", "latex"),
    [
        ("factor(360)", "2^3*3^2*5", r"2^{3} \cdot 3^{2} \cdot 5"),
        ("factor(99)", "3^2*11", r"3^{2} \cdot 11"),
        ("factor(-12)", "-2^2*3", r"-2^{2} \cdot 3"),
        ("factor(12/35)", "2^2*3/(5*7)", r"\frac{2^{2} \cdot 3}{5 \cdot 7}"),
        ("factor(12/25)", "2^2*3/5^2", r"\frac{2^{2} \cdot 3}{5^{2}}"),
        ("factor(-1/8)", "-1/2^3", r"-\frac{1}{2^{3}}"),
        ("factor(2^40-1)", "3*5^2*11*17*31*41*61681", None),
        ("factor(7)", "7", "7"),
        ("factor(0)", "0", "0"),
        ("factor(1)", "1", "1"),
        ("factor(-1)", "-1", "-1"),
        ("factor(360.)", "360.", "360."),
        ("factor({12,7,x^2-1})", "{2^2*3,7,(x-1)*(x+1)}", None),
    ],
)
def test_factor_of_a_rational_number_is_its_prime_factors(line, shown, latex) -> None:
    """FR-CAT-001: factor(rationalNumber) factors it into primes (Reference Guide), shown as an
    unevaluated product, smallest prime first; a prime, 0, ±1 and decimals stay as they are."""
    result = run(line)
    assert result.error is None, result.error
    assert result.text == shown
    if latex is not None:
        assert result.latex == latex


def test_a_factored_number_is_still_the_number() -> None:
    assert text("factor(360)+1") == "361"
    assert text("factor(360)", "ans+1") == "361"
    assert text("factor(12/35)", "ans*35") == "12"
    same("factor(360)", "360")


def test_factor_of_a_number_in_approximate_mode_has_decimal_primes() -> None:
    """Emulator run 13, AP45."""
    assert text("factor(360)", settings=Settings(calc=Calc.APPROXIMATE)) == "(2.)^3*(3.)^2*5."
    # a fraction stays a decimal, as with ctrl+Enter (PR 40's review)
    assert text("factor(60/7)", settings=Settings(calc=Calc.APPROXIMATE)) == "8.5714286"


def test_a_number_too_hard_to_factor_stays_as_it_is() -> None:
    """Past 30 digits only small primes are divided out: two 21-digit primes stay a product
    the handheld would take days over (Reference Guide), and come back at once."""
    p, q = 100000000000000000039, 1000000000000000000117
    assert text(f"factor({p * q})") == str(p * q)
    assert text(f"factor({p * p})") == f"{p}^2"
    assert text("factor(2^100+1)") == "17*401*61681*340801*2787601*3173389601"


def test_complete_square_handles_equations() -> None:
    same("completeSquare(x^2+4*x+1=0,x)", "(x+2)^2=3")


def test_complete_square_uses_variable_name_even_if_already_assigned() -> None:
    assert text("x:=5", "completeSquare(x^2+4*x+1,x)") == "(x+2)^2-3"


@pytest.mark.parametrize(
    "line",
    [
        "completeSquare(x^3+1,x)",
        "completeSquare(sin(x)+x^2,x)",
    ],
)
def test_complete_square_rejects_nonquadratic_or_missing_variables(line):
    assert error(line) == "Data type"


def test_complete_square_requires_at_least_one_variable():
    assert error("completeSquare(x^2+1,{})") == "Syntax error"


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("remain(-7,3)", "-1"),
        ("remain(7,-3)", "1"),
        ("remain(7.5,2)", "1.5"),
        ("left({1,2,3,4},2)", "{1,2}"),
        ("right({1,2,3,4},3)", "{2,3,4}"),
        ("left({1,2},5)", "{1,2}"),
        ("subMat([1,2,3;4,5,6;7,8,9],2,2)", "[5,6;8,9]"),
        ("subMat([1,2,3;4,5,6;7,8,9],2,1,3,2)", "[4,5;7,8]"),
        ("subMat([1,2;3,4])", "[1,2;3,4]"),
        ("avgRC(x^2,x=1,0.5)", "5/2"),
        ("avgRC(x^2,x=1)", "2001/1000"),
    ],
)
def test_small_commands(line, wanted):
    same(line, wanted)


def test_strings_and_primes_and_small_command_errors():
    assert text('left("hello",2)') == '"he"'
    assert text('right("hello",3)') == '"llo"'
    assert text('right("hello")') == '"hello"'
    assert text("isPrime(97)") == "true"
    assert text("isPrime(91)") == "false"
    assert error("isPrime(2.5)") == "Domain error"
    assert error("left({1,2},-1)") == "Domain error"
    assert error("subMat([1,2;3,4],3)") == "Domain error"
    assert error("subMat([1,2;3,4],1,1,3,3)") == "Domain error"
    assert error("subMat([1,2;3,4],x)") == "Domain error"


def test_avg_rc_takes_the_value_the_variable_already_has():
    assert text("x:=3", "avgRC(x^2,x,1)") == "7"


def test_approx_of_a_relation_or_an_and_or_combination():
    assert text("approx(solve(x^2=2,x))") == "x=-1.4142136 or x=1.4142136"
    assert text("approx(x=1/3)") == "x=0.33333333"
    assert text("approx(solve({x+y=1,x-y=1/3},{x,y}))") == "x=0.66666667 and y=0.33333333"


# ---- Menu ▸ Algebra's polynomial, fraction and convert tools; Calculus ▸ Arc length; Matrix
# & vector's create, norms, dimensions, row operations and trace; List operations' ΔList and mid
# (2026-12-14, Reference Guide 3.2; emulator rows AN)


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("getNum(x/(x+1)+2/x)", "x^2+2*x+2"),
        ("getDenom(x/(x+1)+2/x)", "x*(x+1)"),  # factored (run 12 AN1)
        ("getNum(x/2+y/3)", "3*x+2*y"),
        ("polyQuotient(x^3+2x-1,x-1)", "x^2+x+3"),
        ("polyRemainder(x^3+2x-1,x-1)", "2"),
        ("polyQuotient(x^2*y+y,x+1,x)", "x*y-y"),
        ("polyGcd(x^2-1,x^2+3x+2)", "x+1"),
        ("polyCoeffs(3x^2-2x+5)", "{3,-2,5}"),
        ("polyCoeffs(a*x^2+b,x)", "{a,0,b}"),
        ("polyDegree(x^3+2x)", "3"),
        ("polyDegree(5)", "0"),
        ("polyDegree(0)", "0"),  # run 12 AN3
        ("arcLen(√(1-x^2),x,0,1)", "1.5707963"),  # a decimal (run 12 AN5)
        ("arcLen({x,2x},x,0,1)", "{√(2),√(5)}"),
        ("cos(x)^2▶sin", "1-sin(x)^2"),
        ("sin(x)^2▶cos", "1-cos(x)^2"),
        ("tan(x)▶sin", "tan(x)"),  # unchanged (run 12 AN6)
        ("rowNorm([1,-2;3,4])", "7"),
        ("colNorm([1,-2;3,4])", "6"),
        ("rowDim([1,2;3,4;5,6])", "3"),
        ("colDim([1,2;3,4;5,6])", "2"),
        ("newMat(2,3)", "[0,0,0;0,0,0]"),
        ("diag({1,2,3})", "[1,0,0;0,2,0;0,0,3]"),
        ("diag([1,2;3,4])", "[1,4]"),
        ("colAugment([1,2],[3,4])", "[1,2;3,4]"),
        ("rowSwap([1,2;3,4],1,2)", "[3,4;1,2]"),
        ("rowAdd([1,2;3,4],1,2)", "[1,2;4,6]"),
        ("mRow(3,[1,2;3,4],2)", "[1,2;9,12]"),
        ("mRowAdd(-3,[1,2;3,4],1,2)", "[1,2;0,-2]"),
        ("trace([1,2;3,4])", "5"),
        ("deltaList({1,4,9,16})", "{3,5,7}"),
        ("mid({1,2,3,4,5},2,3)", "{2,3,4}"),
        ('mid("hello",2)', '"ello"'),
    ],
)
def test_the_menus_tools_built_on_2026_12_14(line: str, wanted: str) -> None:
    """FR-CAT-001: each gives what the Reference Guide's definition does."""
    assert text(line) == wanted


def test_ref_matches_the_reference_guides_example() -> None:
    """ref() by partial pivoting, the largest entry in size to the top of each column."""
    assert text("ref([-2,-2,0,-6;1,-1,9,-9;-5,2,4,-4])") == (
        "[1,-2/5,-4/5,4/5;0,1,4/7,11/7;0,0,1,-62/71]"
    )


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        # a rounding residue is not a pivot: the last row is zero (Reference Guide: Tol)
        ("ref([0.1,0.3;0.3,0.9])", "[1.,3.;0,0]"),
        ("ref([1.,2,3;4,5,6;7,8,9])", "[1.,1.1428571,1.2857143;0,1.,2.;0,0,0]"),
        # a Tol given is used; an exact matrix ignores it
        ("ref([1.,2;2.,4.0000000000001],1@E-20)", "[1.,2.;0,1.]"),
        ("ref([1.,2;2.,4.0000000000001])", "[1.,2.;0,0]"),
        ("ref([1,2;3,4],0.1)", "[1,4/3;0,1]"),
    ],
)
def test_ref_of_a_decimal_matrix_treats_entries_below_tol_as_zero(line: str, wanted: str) -> None:
    """FR-CAT-001: for a matrix with decimals, entries smaller than Tol (default
    5ᴇ-14·max(dim)·rowNorm) count as zero (Reference Guide, ref)."""
    assert text(line) == wanted


@pytest.mark.parametrize(
    ("line", "wanted"),
    [("polyQuotient(5,2)", "5/2"), ("polyRemainder(5,2)", "0"), ("polyCoeffs(5)", "{5}")],
)
def test_the_polynomial_tools_take_numbers(line: str, wanted: str) -> None:
    """FR-CAT-001: a number is a polynomial of degree 0 (was an internal error)."""
    assert text(line) == wanted


@pytest.mark.parametrize(
    "line",
    [
        "polyQuotient(sin(x),x)",
        "polyCoeffs(1/x,x)",
        "rowSwap([1,2],1,3)",
        "polyQuotient(x^2=1,x)",
        "polyQuotient(x^2+1,x=2)",
        "polyGcd(x=1,x)",
        "polyCoeffs(x=1)",
        "polyDegree(x=1)",
    ],
)
def test_the_tools_refuse_what_is_not_theirs(line: str) -> None:
    found = error(line)
    assert found is not None
    assert "Internal" not in found  # the device's own error, not a crash
