# Requirements traced here: FR-CAT-002
"""The Reference Guide commands added on 2026-12-26. `DEVICE` holds the results the Teacher
Software gave (Catalog run 9, part C3, and calculator run 9; evidence repository); the rest are
worked by hand or follow from the guide's description."""

import pytest

from cassim.core.compat import finance, runge_kutta
from cassim.core.errors import DOMAIN_WIDER, OLD_DATES
from cassim.core.session import Session, same_value
from cassim.core.settings import Angle, Settings
from cassim.devices.classpad.dialect import CLASSPAD

DEGREE = Settings(angle=Angle.DEGREE)


def run(line, settings=None):
    session = Session(settings)
    result = None
    for part in line.split(" ;; "):
        result = session.eval(part)
    assert result is not None
    return result


def same(line, wanted, settings=None):
    got, expected = run(line, settings), run(wanted)
    assert got.error is None, got.error
    assert got.value is not None
    assert expected.value is not None
    assert same_value(got.value, expected.value), f"{line} gave {got.text}"


DEVICE = [
    ("[1,2;3,4]→am ;; Fill 1.01,am ;; am", "[1.01,1.01;1.01,1.01]"),
    ("RandSeed 1147 ;; randMat(3,3)", "[8,-3,6;-2,3,-6;0,4,-6]"),
    ("RandSeed 1147 ;; randPoly(x,5)", "-2*x^5+3*x^4-6*x^3+4*x-6"),
    ("seqn(u(n-1)/n,{2},6)", "{2,1,1/3,1/12,1/60,1/360}"),
    ("count(2,4,6)", "3"),
    ('countIf({1,3,"abc",undef,3,1},3)', "2"),
    ("sumIf({1,2,@e,3,π,4,5,6},2.5<?<4.5)", "@e+π+7"),
    ("cPolyRoots(x^2+1,x)", "{-@i,@i}"),
    ("cPolyRoots(y^3+1,y)", "{-1,1/2-√(3)/2*@i,1/2+√(3)/2*@i}"),
    ('datalist:={1,2,@e,3,π,4,5,6,"hello",7} ;; frequency(datalist,{2.5,4.5})', "{2,4,3}"),
    ("shift(256,1)", "0b1000000000"),
    ("shift(0b1111010110000110101)", "0b111101011000011010"),
    ("newList(4)", "{0,0,0,0}"),
    ("constructMat(1/(i+j),i,j,3,4)", "[1/2,1/3,1/4,1/5;1/3,1/4,1/5,1/6;1/4,1/5,1/6,1/7]"),
    ("constructMat(i+j,i,j,2,2)", "[2,3;3,4]"),
    ("centralDiff(cos(x),x,h)", "-(cos(x-h)-cos(x+h))/(2*h)"),
    ("centralDiff(x^2,x)", "2.*x"),
    ("series((1-cos(x-1))/(x-1)^2,x,4,1)", "1/2-(x-1)^2/24+(x-1)^4/720"),
    ("series(sin(x),x,5)", "x-x^3/6+x^5/120"),
    ("dominantTerm(tan(sin(x))-sin(tan(x)),x)", "x^7/30"),
    ("dominantTerm(x^3+x,x,∞)", "x^3"),
    ("intDiv(-7,2)", "-3"),
    ("dbd(12.3103,1.0104)", "1"),
    ("exp@>list(solve(x^2-x-2=0,x),x)", "{-1,2}"),
    ('ord("hello")', "104"),
    ("P@>Rx(r,θ)", "cos(θ)*r"),
    ("P@>Ry(r,θ)", "sin(θ)*r"),
    ("R@>Pr(3,2)", "√(13)"),
    ("R@>Ptheta(3,2)", "arctan(2/3)"),
    ("arccsch(1)", "arcsinh(1)"),
    ("arcsech(1)", "0"),
    ('inString("Hello there","the")', "7"),
    ("ifFn({1,2,3}<2.5,{5,6,7},{8,9,10})", "{5,6,10}"),
    ("Define a(x)=1/x ;; CopyVar a,c:c(4)", "1/4"),
    ("approxRational(0.333,5*10^-5)", "333/1000"),
]


@pytest.mark.parametrize(("line", "wanted"), DEVICE)
def test_the_devices_own_results(line, wanted):
    same(line, wanted)


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ('format(1.234567,"f3")', '"1.235"'),
        ("{1,2,3}→temp ;; getType(temp)", '"LIST"'),
        ("getVarInfo()", '"NONE"'),
        ("getLangInfo()", '"en"'),
        ("getPlatform()", '"dt"'),
        ("(log(x,2))@>ln", "ln(x)/ln(2)"),
        ("npv(10,5000,{6000,-8000,2000,-3000},{2,2,2,1})", "4769.9132"),
        ("irr(5000,{6000,-8000,2000,-3000},{2,2,2,1})", "-4.6448367"),
        ("mirr(4.65,12,5000,{6000,-8000,2000,-3000},{2,2,2,1})", "13.416086"),
        ("arccoth(3.5)", "0.29389333"),
        ("centralDiff(x^3,x=2,0.1)", "12.01"),
        ("centralDiff(x^3,x,{0.1,0.2})|x=2", "{12.01,12.04}"),
    ],
)
def test_the_devices_own_text(line, shown):
    assert run(line).text == shown


def test_lu_gives_the_guides_factors():
    line = "[6,12,18;5,14,31;3,8,18]→m1 ;; LU m1,lower,upper,perm"
    same(f"{line} ;; lower", "[1,0,0;5/6,1,0;1/2,1/2,1]")
    same(f"{line} ;; upper", "[6,12,18;0,4,16;0,0,1]")
    same(f"{line} ;; perm", "[1,0,0;0,1,0;0,0,1]")
    # letters: the second row is swapped up
    letters = "LU [m,n;o,p],l,u,p1"
    same(f"{letters} ;; l", "[1,0;m/o,1]")
    same(f"{letters} ;; u", "[o,p;0,n-m*p/o]")
    same(f"{letters} ;; p1", "[0,1;1,0]")
    same("LU [0,2;3,4],l,u,q ;; l*u-q*[0,2;3,4]", "[0,0;0,0]")  # a swap


def test_qr_gives_the_devices_factors():
    line = "[1,2,3;4,5,6;7,8,9.]→m1 ;; QR m1,qm,rm"
    wanted = (
        "[0.12309149,0.90453403,0.40824829;0.49236596,0.30151134,-0.81649658;"
        "0.86164044,-0.30151134,0.40824829]"
    )
    same(f"{line} ;; round(qm,8)", wanted)
    same(f"{line} ;; round(rm,6)", "[8.124038,9.601136,11.078234;0,0.904534,1.809068;0,0,0]")
    same("QR [1,1;1,1;0,1],q,r ;; q*r", "[1,1;1,1;0,1]")  # more rows than columns


def test_runge_kutta_gives_the_devices_digits():
    logistic = "rk23(0.001*y*(100-y),t,y,{0,100},10,1)"
    for column, value in ((2, "10.936668"), (3, "11.949309"), (4, "13.041974")):
        same(f"round({logistic}[2,{column}],6)", value)
    steep = "rk:=rk23(-3*y+6*t+5,t,y,{0,10},5,1)"
    for column, value in ((2, "3.1949894"), (3, "5.0039375"), (4, "6.9995687")):
        same(f"{steep} ;; round(rk[2,{column}],7)", value)
    between = (
        f"{steep} ;; xl:=mat@>list(rk[1]) ;; yl:=mat@>list(rk[2]) ;; "
        "yp:=-3*y+6*t+5|y=yl and t=xl ;; round(interpolate({0,0.5,1,1.5},xl,yl,yp),6)"
    )
    same(between, "{5.,2.670616,3.194989,4.027819}")


def test_runge_kutta_for_a_system_and_backwards():
    system = "rk23({y2,-y1},t,{y1,y2},{0,1},{0,1},0.5,1@E-8)"  # sin and cos
    same(f"round({system},5)", "round([0.,0.5,1;0.,sin(0.5),sin(1.);1.,cos(0.5),cos(1.)],5)")
    back = runge_kutta.table(lambda _t, y: [y[0]], (1.0, 0.0), [1.0], -0.5, 1e-9)
    assert back[1][-1] == pytest.approx(0.36787944, abs=1e-6)
    assert run("rk23(y^2,t,y,{0,2},1,1)").error == "Domain error"  # it has no value at t=1


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("count(2,{4,6},[8,10;12,14])", "7"),
        ('count(1/2,3+4*@i,undef,"hello",x+5)', "2"),
        ("countIf({1,3,5,7,9},2<?<8)", "3"),
        ('countIf({"abc","def",3},"def")', "1"),
        ('countIf({1,"a",9},?<5 or ?>8)', "2"),
        ("sumIf({1,2,3,4},2<?<5,{10,20,30,40})", "70"),
        ("ifFn({1,2,3}<2.5,4,{8,9,10})", "{4,4,10}"),
        ("seqn(n^2,4)", "{1,4,9,16}"),
        ("seqn(n^2,10,30)", "{1,4,9,16,25}"),
        ("dim(seqn(n))", "2500"),
        ("rotate({1,2,3,4})", "{4,1,2,3}"),
        ("rotate({1,2,3,4},2)", "{3,4,1,2}"),
        ("rotate(1)", "-2^63"),
        ("shift({1,2,3,4},2)[1]", "3"),
        ("shift(-4)", "-2"),
        ("freqTable@>list({1,2,3,4},{1,4,0,1})", "{1,2,2,2,2,4}"),
        ("charPoly([1,3,0;2,-1,0;-2,2,5],x)", "x^3-5*x^2-7*x+35"),
        ("charPoly([1,2;3,4],x^2+1)", "x^4-3*x^2-6"),
        ("charPoly([1,2;3,4],[1,2;3,4])", "[0,0;0,0]"),
        ("cPolyRoots({1,2,1})", "{-1,-1}"),
        ("polyRoots({1,0,-1})", "{-1,1}"),
        ("series(1/sin(x),x,3)", "1/x+x/6+7*x^3/360"),
        ("series((1+1/x)^2,x,2,∞)", "1+2/x+1/x^2"),
        ("series({@e^x,cos(x)},x,2)", "{1+x+x^2/2,1-x^2/2}"),
        ("dominantTerm((1-cos(x-1))/(x-1)^3,x,1)", "1/(2*(x-1))"),
        ("dbd_MDY(1.0107,6.0107)", "151"),
        ("dbd_DMY(3112.03,101.04)", "1"),
        ("dbd_MDY({1.0107,2.0107},3.0107)", "{59,28}"),
        ("arccoth(2)", "ln(3)/2"),
        ("P@>Rx(4,π/3)", "2"),
        ("R@>Ptheta(-1,0)", "π"),
        ("R@>Pr({3,5},{4,12})", "{5,13}"),
        ("solve(system(x+y=3,x-y=1),{x,y})", "x=2 and y=1"),
        ("getType(qq)=getType(rr)", "true"),
        ("dim(randSamp({1,2,3,4,5},5,1))", "5"),
        ("sum(randSamp({1,2,3,4,5},5,1))", "15"),
        ("round(corrMat({1,2,3},{2,4,7}),6)", "[1.,0.993399;0.993399,1.]"),
        ("FiveNumSummary {1,4,9,16,25,36,49,64} ;; stat.Q1x", "6.5"),
        ("FiveNumSummary {1,4,9,16,25,36,49,64} ;; stat.Q3x", "42.5"),
    ],
)
def test_worked_by_hand(line, wanted):
    same(line, wanted)


@pytest.mark.parametrize(
    ("code", "shown"),
    [
        ('1.234567,"s2"', "1.23ᴇ0"),
        ('9.996,"s2"', "1.00ᴇ1"),
        ('12345.6,"e2"', "12.35ᴇ3"),
        ('1234.567,"g3"', "1,234.567"),
        ('1.234567,"g3,r:"', "1:235"),
        ("1/2", "1/2"),
    ],
)
def test_format_codes(code, shown):
    assert run(f"format({code})").text == f'"{shown}"'


def test_characters_and_strings():
    assert run("char(38)").text == '"&"'
    assert run('ord({"alpha","beta"})').text == "{97,98}"
    assert run('shift("abcd")').text == '" abc"'
    assert run('rotate("abcd",1)').text == '"bcda"'
    assert run('inString("ABCEFG","D")').text == "0"
    assert run('ifFn({1,2,"a"}<2.5,{6,7,8},{9,10,11},"err")').text == '{6,7,"err"}'
    assert run('"a"<"b"').text == "true"


def test_what_the_problem_holds():
    shown = run("n1:=3 ;; f(x):=x^2 ;; getVarInfo()").text
    assert shown == '["f","FUNC","[]",0;"n1","NUM","[]",0]'


def test_logarithms_in_another_base():
    assert run("ln(x)@>logbase(2)").text == "log(x,2)/log(ⅇ,2)"
    same("(log(10,3)-log(5,5))@>logbase(5)", "log(10,3)-1")


def test_a_term_that_cannot_be_found_stays_as_typed():
    assert run("dominantTerm(sin(1/x),x)").text == "dominantTerm(sin(1/x),x)"
    assert run("series(@e^(1/x),x,2)").text == "series(ⅇ^(1/x),x,2)"


def test_warnings():
    assert DOMAIN_WIDER in run("dominantTerm(x^3+x,x,∞)").warnings
    assert OLD_DATES in run("dbd(12.3103,1.0104)").warnings
    assert not run("dbd_MDY(12.3103,1.0104)").warnings


@pytest.mark.parametrize(
    "line",
    [
        "randSamp({1,2},3,1)",
        "dbd_MDY(13.0107,1.0107)",
        "rotate({1,2},0.5)",
        "frequency({1,2},{3,2})",
        "constructMat(i,i,j,0,2)",
        "irr(100,{1,2})",
        "series(x,x,y)",
        'format(1,"q")',
        "newList(-1)",
        "char(-1)",
    ],
)
def test_outside_the_domain(line):
    assert run(line).error == "Domain error"


def test_polar_angle_in_degrees():
    assert run("R@>Ptheta(x,y)", DEGREE).text == "90*sign(y)-tan⁻¹(x/y)"  # Catalog run 9
    same("R@>Ptheta(1,1)", "45", DEGREE)
    same("P@>Rx(4,60)", "2", DEGREE)


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("[1,2;3,4].*[5,6;7,8]", "[5,12;21,32]"),
        ("[1,2;3,4]./[5,6;7,8]", "[1/5,1/3;3/7,1/2]"),
        ("[1,2;3,4].^2", "[1,4;9,16]"),
        ("[1,2;3,4].^[1,2;3,4]", "[1,4;27,256]"),
        ("[1,2;3,4].+1", "[2,3;4,5]"),
        ("[1,2;3,4]+1", "[2,2;3,5]"),  # down the diagonal (Reference Guide, +)
        ("1-[1,2;3,4]", "[0,-2;-3,-3]"),
        ("[1,2;3,4]^2", "[7,10;15,22]"),
    ],
)
def test_dot_operators_and_a_number_added_to_a_matrix(line, wanted):
    same(line, wanted)


def test_a_number_is_added_to_square_matrices_only():
    assert run("[1,2,3;4,5,6]+1").error == "Dimension mismatch"
    assert run("[1,2,3;4,5,6].+1").error is None


def test_parts_of_a_matrix():
    same("m:=[1,2;3,4] ;; m[1]", "[1,2]")
    same("m:=[1,2;3,4] ;; m[2,1]", "3")
    same("m:=[1,2;3,4] ;; m[1,2]:=7 ;; m", "[1,7;3,4]")
    assert run("m:=[1,2;3,4] ;; m[3]").error == "Dimension error"
    assert run("m:=[1,2;3,4] ;; m[1,3]:=5").error == "Dimension error"


def test_lists_are_compared_element_by_element():
    assert run("{1,2,3}<2.5").text == "{true,true,false}"
    assert run("{1,2}={1,3}").text == "{true,false}"
    assert run("{1,2}={1,2,3}").error == "Dimension mismatch"


def test_the_classpad_does_not_have_them():
    """They are the TI-Nspire's names: on Cauchy `count(` is an unknown function (FR-CPD-002)."""
    for name in ("count", "countIf", "series", "format", "npv", "system"):
        assert not CLASSPAD.catalog.is_builtin(name)


def test_the_rate_nearest_zero_is_chosen():
    assert finance.internal_rate([-100.0, 110.0]) == pytest.approx(10)
    assert finance.internal_rate([-100.0, 230.0, -132.0]) == pytest.approx(10)  # and 20


# ---- Lock, unLock and getLockInfo (from the guide; emulator rows BN1 to BN5) ------------


LOCKED_LINES = [
    "k:=5",
    "5→k",
    "k[1]:=5",
    "DelVar k",
    "CopyVar b,k",
    "k(x):=x",
    "SortA k",
    "Fill 0,k",
]


@pytest.mark.parametrize("line", LOCKED_LINES)
def test_a_locked_variable_is_not_changed_or_deleted(line):
    session = Session()
    for before in ("k:={3,1,2}", "b:=4", "Lock k"):
        assert session.eval(before).error is None
    assert "protected" in (session.eval(line).error or "")
    assert session.eval("k").text == "{3,1,2}"
    session.eval("unLock k")
    session.eval("DelVar k")
    assert session.eval("k").text == "k"


def test_getlockinfo_and_the_list_of_variables_say_what_is_locked():
    session = Session()
    for line in ("a:=1", "b:=2", "f(x):=x^2", "Lock a,f"):
        assert session.eval(line).error is None
    states = [session.eval(f"getLockInfo({name})").text for name in ("a", "b", "f", "nosuch")]
    assert states == ["1", "0", "1", "0"]
    assert (
        session.eval("getVarInfo()").text == '["a","NUM","[]",1;"b","NUM","[]",0;"f","FUNC","[]",1]'
    )
    assert session.eval("a+f(3)").text == "10"  # still used as before


def test_deletes_take_the_unlocked_variables_and_then_say_so():
    session = Session()
    for line in ("a:=1", "b:=2", "c:=3", "Lock b"):
        session.eval(line)
    assert "protected" in (session.eval("DelVar a,b,c").error or "")
    assert [session.eval(name).text for name in "abc"] == ["a", "2", "c"]
    session.eval("a:=1")
    assert "protected" in (session.eval("ClearAZ").error or "")
    assert [session.eval(name).text for name in "ab"] == ["a", "2"]


@pytest.mark.parametrize("line", ["Lock ans", "Lock stat.n", "Lock nosuch", "Lock 3", "Lock"])
def test_what_cannot_be_locked(line):
    assert run(line).error is not None


def test_a_new_problem_has_nothing_locked():
    session = Session()
    session.eval("a:=1: Lock a")
    session.new_problem()
    assert session.eval("a:=2").error is None
