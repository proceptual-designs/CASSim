"""The ONLY module allowed to touch SymPy internals; TI-compat fixes live here."""

import contextlib
import math
import operator
import re
from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from itertools import pairwise
from typing import Any

import sympy as sp
from sympy.core.function import AppliedUndef
from sympy.core.relational import Relational
from sympy.logic.boolalg import And, Boolean, Not, Or
from sympy.printing.latex import LatexPrinter
from sympy.simplify.fu import TR8

from cassim.core import ast, units
from cassim.core.compat.math_source import ARGUMENTS, check_math_source
from cassim.core.conventions import Conventions
from cassim.core.settings import CasMode, Settings
from cassim.core.values import Raw

ARITHMETIC: dict[str, Callable[[Raw, Raw], Raw]] = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "^": operator.pow,
}


def _keeps_decimal(function: Callable[[Raw], Raw]) -> Callable[[Raw], Raw]:
    """A rounding function that gives a decimal for a decimal argument: `floor(2.7)` is `2.`."""

    def apply(raw: Raw) -> Raw:
        result = function(raw)
        return sp.Float(result, 15) if raw.is_Float and result.is_Integer else result

    return apply


# One-argument functions, by the name typed. Angle handling is the catalog's business.
FUNCTIONS: dict[str, Callable[[Raw], Raw]] = {
    "sqrt": sp.sqrt,
    "√": sp.sqrt,
    "exp": sp.exp,
    "ln": sp.log,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "sec": sp.sec,
    "csc": sp.csc,
    "cot": sp.cot,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "sech": sp.sech,
    "csch": sp.csch,
    "coth": sp.coth,
    "arcsin": sp.asin,
    "arccos": sp.acos,
    "arctan": sp.atan,
    "arcsec": sp.asec,
    "arccsc": sp.acsc,
    "arccot": sp.acot,
    "arcsinh": sp.asinh,
    "arccosh": sp.acosh,
    "arctanh": sp.atanh,
    "arcsech": sp.asech,
    "arccsch": sp.acsch,
    "arccoth": sp.acoth,
    "abs": sp.Abs,
    "sign": sp.sign,
    "floor": _keeps_decimal(sp.floor),
    "int": _keeps_decimal(sp.floor),
    "ceiling": _keeps_decimal(sp.ceiling),
    "conj": sp.conjugate,
    "real": sp.re,
    "imag": sp.im,
    "angle": sp.arg,
}
_RELATIONS: dict[str, Callable[[Raw, Raw], Raw]] = {
    "=": sp.Eq,
    "≠": sp.Ne,
    "<": sp.Lt,
    "≤": sp.Le,
    ">": sp.Gt,
    "≥": sp.Ge,
}
# `x>=a` read the other way round is `a<=x`: the relation for that reading, by SymPy's rel_op
_LOWER_BOUNDS = {">=": "<=", ">": "<"}
_UPPER_BOUNDS = {"<=": "<=", "<": "<"}
# The constants a result can hold, by the neutral keys of `Conventions.constants`
_CONSTANT_KEYS: dict[Raw, str] = {
    sp.pi: "pi",
    sp.E: "e",
    sp.I: "i",
    sp.oo: "infinity",
    sp.nan: "undefined",
}
_CHAIN_LENGTH = 2
_CONSTANTS: dict[str, Raw] = {
    "pi": sp.pi,
    "π": sp.pi,
    "ⅇ": sp.E,
    "ⅈ": sp.I,
    "∞": sp.oo,
    "infinity": sp.oo,
    "undef": sp.nan,
}
# How TI prints a function SymPy calls something else. Every inverse is `sin⁻¹`, `sinh⁻¹`, ...;
# `arcsin` is the same function typed on a plain keyboard (see `to_ascii`).

is_constant = _CONSTANTS.__contains__
factorial = sp.factorial
pi = sp.pi


def constant(name: str) -> Raw:
    return _CONSTANTS[name]


def symbol(name: str) -> Raw:
    # TI variables are real unless the entry says otherwise, as in `z_`.
    return sp.Symbol(name, real=True)


# Arbitrary constants: `c1`, `c2`, ... (free parameters and constants of integration) and the
# arbitrary integers `@n1`, `@n2`, ... (shown `n1`). Each kind has one counter that runs through
# a Problem (emulator run 6, R6-B3; decision 0034 item 4). The session sets the counters for an
# entry with `arbitrary_constants`; outside one, each answer starts at 1.
_ARBITRARY_NAME = re.compile(r"(c|@n)([1-9]\d*)")


@dataclass
class ArbitraryConstants:
    """The last `c` and `n` numbers used. `held` is the last `n` used up by an answer that does
    not show it: `fMin(sin(x)^2,x)` numbers two families and shows the second (emulator run 8,
    R8-A6)."""

    c: int = 0
    n: int = 0
    held: int = 0


_ARBITRARY: ContextVar[ArbitraryConstants | None] = ContextVar("arbitrary", default=None)


@contextmanager
def arbitrary_constants(counters: ArbitraryConstants) -> Generator[None]:
    """Number the new constants of the entry evaluated inside from `counters`, which it updates."""
    token = _ARBITRARY.set(counters)
    try:
        yield
    finally:
        _ARBITRARY.reset(token)


def arbitrary_snapshot() -> ArbitraryConstants | None:
    """A copy of the entry's counters, to go back to with `restore_arbitrary`."""
    counters = _ARBITRARY.get()
    return None if counters is None else replace(counters)


def restore_arbitrary(snapshot: ArbitraryConstants | None) -> None:
    """Put the entry's counters back as `arbitrary_snapshot` found them: an attempt that is
    thrown away uses up no constants."""
    counters = _ARBITRARY.get()
    if counters is not None and snapshot is not None:
        counters.c, counters.n, counters.held = snapshot.c, snapshot.n, snapshot.held


def _fresh(kind: str) -> int:
    counters = _ARBITRARY.get()
    if counters is None:
        return 1
    number = getattr(counters, kind) + 1
    setattr(counters, kind, number)
    return number


def fresh_constant() -> Raw:
    """The next arbitrary constant, `c1`, `c2`, ..."""
    return symbol(f"c{_fresh('c')}")


def fresh_integer() -> Raw:
    """The next arbitrary integer, `@n1`, `@n2`, ..."""
    return symbol(f"@n{_fresh('n')}")


def fresh_integers(count: int) -> list[Raw]:
    """The next `count` arbitrary integers, all used up whether or not the answer shows them."""
    integers = [fresh_integer() for _ in range(count)]
    counters = _ARBITRARY.get()
    if counters is not None:
        counters.held = max(counters.held, counters.n)
    return integers


def arbitrary_numbers(raw: Raw) -> ArbitraryConstants:
    """The highest `c` and `n` numbers in an expression."""
    found = ArbitraryConstants()
    for item in getattr(raw, "free_symbols", ()):
        match = _ARBITRARY_NAME.fullmatch(item.name)
        if match:
            kind = "c" if match[1] == "c" else "n"
            setattr(found, kind, max(getattr(found, kind), int(match[2])))
    return found


def undefined_function(name: str, args: tuple[Raw, ...]) -> Raw:
    function: Raw = sp.Function(name)
    return function(*args)


def replace_calls(raw: Raw, name: str, value_of: Callable[[Raw], Raw | None]) -> Raw:
    """`raw` with each call `name(k)` of an undefined function replaced by `value_of(k)`, where
    that is not None: the earlier terms in a recursive sequence, `u(n-1)` in `seqgen`."""

    def wanted(node: Raw) -> bool:
        return (
            isinstance(node, AppliedUndef)
            and str(node.func) == name
            and len(node.args) == 1
            and value_of(node.args[0]) is not None
        )

    return raw.replace(wanted, lambda node: value_of(node.args[0]))


def calls(raw: Raw, name: str) -> bool:
    """Whether `raw` still holds a call to the undefined function `name`."""
    return any(str(node.func) == name for node in raw.atoms(AppliedUndef))


def integer(value: int) -> Raw:
    return sp.Integer(value)


def fraction(numerator: int, denominator: int) -> Raw:
    return sp.Rational(numerator, denominator)


def decimal(text: str, *, exact: bool, digits: int = 0) -> Raw:
    """Read a decimal literal: as a fraction in Exact mode, otherwise as a float. With `digits`,
    the fraction is a near one, as the ClassPad's Standard mode makes it (`near_fraction`)."""
    plain = text.replace("ᴇ", "e")
    if exact and digits:
        near = near_fraction(plain, digits)
        return sp.Rational(near.numerator, near.denominator)
    return sp.Rational(plain) if exact else sp.Float(plain, 15)


_NEAR = Fraction(1, 10**15)  # how near a fraction must be (scaled in near_fraction)


def near_fraction(text: str, digits: int) -> Fraction:
    """The fraction the ClassPad's Standard mode makes of a typed decimal (SDD-16 4.2).

    Our reading of eight emulator values, not a known algorithm: the first convergent of the
    decimal's continued fraction within 10⁻¹⁵ of it (times the decimal when it is above 1), else
    the decimal exactly: `0.0099999999999` is `999999999/99999999901`, `0.3333333333333` is
    `3333333333333/10¹³`, `0.234` is `117/500`, and (check 3, M1) `3.14159265358979` is
    `69305155/22060516` (8.9ᴇ-16 away; 5419351/1725033 is 2.5ᴇ-14 away), `0.12345678901234` is
    `2743468/22222091` and `0.1428571428571` is `476190476190/3333333333331`, not 1/7. A decimal of
    `digits` (15) or more significant digits is worked in `digits`-digit arithmetic, each step
    trying the current term rounded to the nearest whole number: that gives the device's
    `6858705/55555511` for `0.123456789012345`, which no exact reading gives
    (exact, the nearest convergents are 5486966/44444425 and 12345671/99999936).
    """
    exact = Fraction(text)
    if exact == 0:
        return exact
    sign, exact = (-1 if exact < 0 else 1), abs(exact)
    typed = Decimal(text.lstrip("+-")).normalize()

    # 10⁻¹⁵ for a decimal from 0.1 up, times the decimal above 1, and scaled with the decimal's
    # size below 0.1, so a small decimal never becomes 0 or a coarse fraction: `1ᴇ-15` (review)
    scale = max(1, exact) if exact >= Fraction(1, 10) else Fraction(10) ** (typed.adjusted() + 1)

    def near(found: Fraction) -> bool:
        return found != 0 and abs(found - exact) <= _NEAR * scale

    h0, h1, k0, k1 = 0, 1, 1, 0  # the convergents before this one
    if len(typed.as_tuple().digits) < digits:
        x = exact
        while True:
            term = x.numerator // x.denominator
            h0, h1, k0, k1 = h1, term * h1 + h0, k1, term * k1 + k0
            if near(Fraction(h1, k1)) or x == term:
                return sign * Fraction(h1, k1)
            x = 1 / (x - term)
    with localcontext() as context:
        context.prec, context.rounding = digits, ROUND_HALF_UP
        y = +typed
        for _ in range(100):
            term = int(y.to_integral_value(rounding=ROUND_FLOOR))
            rounded = int(y.to_integral_value(rounding=ROUND_HALF_UP))
            tried = Fraction(rounded * h1 + h0, rounded * k1 + k0)
            if near(tried):
                return sign * tried
            h0, h1, k0, k1 = h1, term * h1 + h0, k1, term * k1 + k0
            if y == term:
                return sign * Fraction(h1, k1)
            y = 1 / (y - term)
    return sign * exact


def approximate(raw: Raw) -> Raw:
    """The decimal form, also of a relation (`x=√(2)`) or a combination of them with and/or."""
    if isinstance(raw, sp.And | sp.Or):
        return raw.func(*(approximate(arg) for arg in raw.args))
    if isinstance(raw, sp.core.relational.Relational):
        return raw.func(approximate(raw.lhs), approximate(raw.rhs), evaluate=False)
    return raw.evalf()


def relation(op: str, left: Raw, right: Raw) -> Raw:
    """Build `left op right`. An equation with symbols in it stays as typed, even if SymPy would
    call it false, as `x=-1+2ⅈ` for a real symbol `x`; the answers of `cSolve` rely on this."""
    if op in ("=", "≠") and (left.free_symbols or right.free_symbols) and left != right:
        return (sp.Eq if op == "=" else sp.Ne)(left, right, evaluate=False)
    return _RELATIONS[op](left, right)


def boolean(value: bool) -> Raw:
    return sp.true if value else sp.false


_WORD_BITS = 64


def signed_word(number: int) -> int:
    """A whole number as the signed 64-bit one with the same last 64 bits, as the device's bit by
    bit operators and other bases take it: 2^64 is 0, and 0hFFFFFFFFFFFFFFFF is -1."""
    half = 1 << (_WORD_BITS - 1)
    return (number + half) % (1 << _WORD_BITS) - half


_BITWISE = {
    "and": operator.and_,
    "or": operator.or_,
    "xor": operator.xor,
    "nand": lambda left, right: ~(left & right),
    "nor": lambda left, right: ~(left | right),
    "⇒": lambda left, right: ~left | right,
    "⇔": lambda left, right: ~(left ^ right),
}


def _either(left: Raw, right: Raw, *, same: bool) -> Raw:
    """`left` and `right` both true or both false (`same`), or just one of them true."""
    other = right if same else sp.Not(right)
    return sp.Or(sp.And(left, other), sp.And(sp.Not(left), sp.Not(other)))


LOGIC_OPS = frozenset(_BITWISE)
_LOGICAL = {
    "and": sp.And,
    "or": sp.Or,
    "xor": lambda left, right: _either(left, right, same=False),
    "nand": sp.Nand,
    "nor": sp.Nor,
    "⇒": lambda left, right: sp.Or(sp.Not(left), right),
    "⇔": lambda left, right: _either(left, right, same=True),
}


def _one_bound(raw: Raw) -> Raw:
    """`x≥3 and x≥4` is `x≥4`, and with `or` it is `x≥3` (emulator run 9, F): of the numbers a
    letter must pass in one direction, the one that settles it. Bounds no number can meet are
    false (`x>2 and x<1`), and ones every number does are true (`x>1 or x<2`)."""
    if not isinstance(raw, sp.And | sp.Or):
        return raw
    both = isinstance(raw, sp.And)
    kept: dict[tuple[Raw, bool], Raw] = {}  # by letter and direction: the part and its bound
    others: list[Raw] = []
    for part in map(_one_bound, raw.args):
        bound = _bound(part)
        if bound is None:
            others.append(part)
            continue
        key = (bound.lhs, isinstance(bound, sp.Gt | sp.Ge))
        before = _bound(kept[key]) if key in kept else None
        if before is None or _settles(bound, before, upward=key[1] == both, strict=both):
            kept[key] = part
    for (letter, upward), part in kept.items():
        if upward and (letter, False) in kept:
            low, high = _bound(part), _bound(kept[letter, False])
            assert low is not None
            assert high is not None
            strict = isinstance(low, sp.Gt), isinstance(high, sp.Lt)
            if both and (low.rhs > high.rhs or (low.rhs == high.rhs and any(strict))):
                return sp.false
            if both and low.rhs == high.rhs:  # `x≥1 and x≤1` (emulator run 14, BR3)
                others.append(sp.Eq(letter, low.rhs, evaluate=False))
                del kept[letter, False], kept[letter, True]
                return raw.func(*others, *kept.values())
            if not both and (low.rhs < high.rhs or (low.rhs == high.rhs and not all(strict))):
                return sp.true
    return raw.func(*others, *kept.values())


def _settles(bound: Raw, before: Raw, *, upward: bool, strict: bool) -> bool:
    """Whether `bound` takes the place of `before`, the bound of the same letter and direction:
    the further one `upward`; of two at one number, the `strict` one."""
    if bound.rhs == before.rhs:
        return isinstance(bound, sp.Gt | sp.Lt) == strict
    return bool(bound.rhs > before.rhs) == upward


def _bound(raw: Raw) -> Raw | None:
    """`x<5` or `5>x` as a letter against a number, or None for any other condition."""
    if not isinstance(raw, sp.Gt | sp.Ge | sp.Lt | sp.Le):
        return None
    turned = raw.reversed if raw.rhs.is_Symbol else raw
    fits = turned.lhs.is_Symbol and turned.rhs.is_number and turned.rhs.is_extended_real
    return turned if fits else None


def logic(op: str, left: Raw, right: Raw) -> Raw | None:
    """`and`, `or`, `xor`, `nand`, `nor`, `⇒` and `⇔`: bitwise on two integers (`3 or 4` is 7,
    `2 xor 3` is 1), else logical, written with `and`, `or` and `not` alone (`a⇔b` is `not a and
    not b or a and b`; emulator run 8, D1 F2); None if neither fits."""
    if left.is_Integer and right.is_Integer:
        return sp.Integer(_BITWISE[op](signed_word(int(left)), signed_word(int(right))))
    try:
        result = _LOGICAL[op](left, right)
        if op not in ("and", "or"):
            result = result.to_nnf()  # `x≤1 or x≥2`, with no `not`
        return _one_bound(result)
    except TypeError:  # a number or expression that is not true or false
        return None


def logical_not(raw: Raw) -> Raw | None:
    """`not`: every bit of an integer turned over (`not 5` is -6), or a condition's opposite;
    None if neither fits."""
    if raw.is_Integer:
        return sp.Integer(~signed_word(int(raw)))
    return sp.Not(raw).to_nnf() if isinstance(raw, Boolean) else None


def logic_all(relations: list[Raw]) -> Raw:
    return sp.And(*relations)


def is_boolean(raw: Raw) -> bool:
    return isinstance(raw, Boolean)


def truth(raw: Raw) -> bool | None:
    """Return the value of a decided relation, or None if it is still symbolic."""
    if raw == sp.true:
        return True
    return False if raw == sp.false else None


def matrix_product(left: list[list[Raw]], right: list[list[Raw]]) -> list[list[Raw]]:
    return (sp.Matrix(left) * sp.Matrix(right)).tolist()


def _is_decimal_result(raw: Raw, settings: Settings) -> bool:
    if settings.calc == "approximate" or raw.has(sp.Float):
        return True
    return settings.cas_mode == CasMode.OFF and not raw.is_Rational


def finish(raw: Raw, settings: Settings) -> Raw:
    """Apply the rules that decide a result's final form.

    A float anywhere makes the whole result approximate, which SymPy does not do by itself: it
    leaves `√(2)+0.5` as a sum. CAS Off keeps fractions but no other exact form.
    """
    if isinstance(raw, sp.And | sp.Or):
        return raw.func(*(finish(arg, settings) for arg in raw.args))
    if isinstance(raw, sp.Eq) and raw.rhs.is_number and not raw.rhs.has(sp.zoo, sp.nan):
        # `t=-150·ln(40/59)` is `t=150·ln(59/40)` (emulator run 7, R7-A8)
        return sp.Eq(raw.lhs, finish(raw.rhs, settings), evaluate=False)
    if raw.has(sp.zoo, sp.nan):
        return sp.nan
    if _is_decimal_result(raw, settings):
        # evalf() turns a decimal zero into an exact 0; the handheld shows `0.` (check 6, D19).
        return raw if raw.is_Float else raw.evalf()
    if raw.is_number and raw.is_real is False:
        return _complex_form(raw)
    # Numbers are always in simplest form: (1+ⅈ)^2 is 2*ⅈ, while (x+1)^2 stays as typed.
    return _simplest_number(raw) if raw.is_number else raw


def _simplest_number(raw: Raw) -> Raw:
    """A number multiplied out. The logarithm of a fraction stays whole, `ln(9/2)/8` (emulator
    run 6, R6-B5), where `ln(4)` is `2*ln(2)`; a fraction below 1 is turned over, `-ln(2)`; and
    logarithms of fractions in a sum are one: `ln(3)/4-ln(2)/8` is `ln(9/2)/8` (run 7, R7-A8)."""
    raw = _logs_combined(raw)
    fractions = [log for log in raw.atoms(sp.log) if log.args[0].is_Rational]
    fractions = [log for log in fractions if not log.args[0].is_Integer]
    if not fractions:
        return sp.expand(raw)
    turned = {log: -sp.log(1 / log.args[0]) for log in fractions if log.args[0] < 1}
    return sp.expand(raw.xreplace(turned), log=False)


_MAX_COMBINED_LOG_BITS = 4096  # the combined argument's rough size in bits


def _log_term(term: Raw) -> tuple[Raw, Raw, Raw] | None:
    """A term `a·ln(p)` as (a, p, ⅇ), or `a·ln(p)/ln(b)`, a logarithm in base b as SymPy keeps
    `log(p)`, as (a, p, b), with a, p and b rational; None for any other term."""
    coefficient, rest = term.as_coeff_Mul()
    if not coefficient.is_Rational:
        return None
    factors = sp.Mul.make_args(rest)
    logs = [f for f in factors if isinstance(f, sp.log) and f.args[0].is_Rational]
    bases = [
        f.base.args[0]
        for f in factors
        if isinstance(f, sp.Pow) and f.exp == -1 and isinstance(f.base, sp.log)
    ]
    if len(logs) != 1 or len(factors) != 1 + len(bases) or len(bases) > 1:
        return None
    if bases and not (bases[0].is_Rational and bases[0] > 1):
        return None
    return coefficient, logs[0].args[0], bases[0] if bases else sp.E


def _logs_combined(raw: Raw) -> Raw:
    """`a·ln(p)+b·ln(q)` with rational a, b, p and q as `ln(p^(a·d)·q^(b·d))/d`, d the least common
    denominator of a and b, and the same for logarithms in one base: `log(2)+log(5)` is 1
    (emulator run 8, R8-A8). Other terms stay as they are."""
    if not isinstance(raw, sp.Add):
        return raw
    groups: dict[Raw, list[tuple[Raw, Raw]]] = {}
    rest: list[Raw] = []
    for term in sp.Add.make_args(sp.expand(raw)):
        found = _log_term(term)
        if found is None:
            rest.append(term)
        else:
            groups.setdefault(found[2], []).append(found[:2])
    if all(len(logs) < 2 for logs in groups.values()):  # noqa: PLR2004 (nothing to combine)
        return raw
    for base, logs in groups.items():
        combined = _one_log(logs, base)
        if combined is None:
            return raw
        rest.append(combined)
    return sp.Add(*rest)


def _one_log(logs: list[tuple[Raw, Raw]], base: Raw) -> Raw | None:
    """Rational multiples of logarithms of rational numbers in one base, as one; None if the
    combined argument would be huge."""
    scale = 1 if base == sp.E else 1 / sp.log(base)
    if len(logs) == 1:
        coefficient, number = logs[0]
        return coefficient * sp.log(number) * scale
    denominator = math.lcm(*(int(c.q) for c, _ in logs))
    size = sum(
        abs(c * denominator) * (int(q.p).bit_length() + int(q.q).bit_length()) for c, q in logs
    )
    if size > _MAX_COMBINED_LOG_BITS:  # ln(2)/1000003+ln(3)/999983 would build a huge power
        return None
    argument = sp.Mul(*(q ** (c * denominator) for c, q in logs))
    if argument == 1:
        return sp.S.Zero
    if base != sp.E:
        exact = sp.log(argument, base)  # `log(10)` in base 10 is 1
        if exact.is_Rational:
            return exact / denominator
    combined = sp.log(argument, evaluate=False) / denominator
    if argument < 1:
        combined = -sp.log(1 / argument, evaluate=False) / denominator
    return combined * scale


_INVERSE_FUNCTIONS = (sp.asin, sp.acos, sp.acot, sp.asec, sp.acsc, sp.asinh, sp.acosh, sp.atanh)


def _complex_form(raw: Raw) -> Raw:
    """A non-real number as a+bⅈ: (-8)^(1/3) is 1+√3·ⅈ, and sin⁻¹(2) is π/2-ln(2+√3)·ⅈ."""
    source = raw.rewrite(sp.log) if raw.has(*_INVERSE_FUNCTIONS) else raw
    tidy = sp.expand_complex(source)
    return sp.expand(raw) if tidy.has(sp.re, sp.im) else tidy


def real_power(base: Raw, exponent: Raw) -> Raw | None:
    """The real value of a negative number to a fraction with an odd denominator, which Real mode
    takes: (-8)^(1/3) is -2 and (-8)^(2/3) is 4. None when this does not apply."""
    if not (base.is_number and base.is_negative and exponent.is_Rational and exponent.q % 2):
        return None
    return (-1) ** exponent.p * (-base) ** exponent


def is_symbolic(raw: Raw) -> bool:
    return bool(raw.free_symbols or raw.atoms(AppliedUndef))


def is_symbol(raw: Raw) -> bool:
    """Whether `raw` is just a variable with no value. SymPy counts one as a condition too."""
    return bool(raw.is_Symbol)


def undef() -> Raw:
    return sp.nan


def infinity(*, negative: bool = False) -> Raw:
    return -sp.oo if negative else sp.oo


def is_undefined(raw: Raw) -> bool:
    """Whether `raw` is `undef`, as from 1/0 (a spreadsheet cell shows #UNDEF)."""
    return raw is sp.nan


def number_value(raw: Raw) -> complex | None:
    """Return a numeric value as a complex number, or None if `raw` is not a finite number."""
    if not raw.is_number or raw.has(sp.oo, sp.nan, sp.zoo, -sp.oo):
        return None
    return complex(raw)


def real_float(raw: Raw) -> float | None:
    """A finite real number as a float, or None if `raw` is not one."""
    value = number_value(raw)
    return None if value is None or value.imag else value.real


def bound_float(raw: Raw) -> float | None:
    """Like `real_float`, but ∞ and -∞ are allowed, as for the limits of a probability."""
    if raw == sp.oo:
        return math.inf
    if raw == -sp.oo:
        return -math.inf
    return real_float(raw)


def to_fraction(raw: Raw) -> Fraction | None:
    """An exact number as a Fraction (a decimal is read as the decimal it shows), else None."""
    if raw.is_Rational:
        return Fraction(int(raw.p), int(raw.q))
    if raw.is_Float:
        return Fraction(Decimal(str(raw)))
    return None


_GRAPH_FUNCTIONS: dict[Any, str] = {
    sp.sin: "sin",
    sp.cos: "cos",
    sp.tan: "tan",
    sp.asin: "asin",
    sp.acos: "acos",
    sp.atan: "atan",
    sp.sinh: "sinh",
    sp.cosh: "cosh",
    sp.tanh: "tanh",
    sp.asinh: "asinh",
    sp.acosh: "acosh",
    sp.atanh: "atanh",
    sp.exp: "exp",
    sp.log: "log",
    sp.Abs: "fabs",
    sp.floor: "floor",
    sp.ceiling: "ceil",
    sp.Min: "min",
    sp.Max: "max",
}
_GRAPH_MATH_NAMES = frozenset(_GRAPH_FUNCTIONS.values()) | {
    "pi",
    "e",
    "inf",
    "nan",
}
_GRAPH_BINARY_OPERATORS = {
    "==": "==",
    "!=": "!=",
    "<": "<",
    "<=": "<=",
    ">": ">",
    ">=": ">=",
}


class GraphNameError(ValueError):
    """A graph's expression has a name with no value: the graph is not drawn, and no error is
    shown (emulator run 12, AE3: `a·x+b` with b undefined)."""


class _GraphMathPrinter:
    def __init__(
        self, variable: Raw, second: Raw | None = None, more: tuple[Raw, ...] = ()
    ) -> None:
        self.variable = variable
        self.second = second  # a relation's y, printed `y`
        self.more = more  # after y, printed z, u, v and on (`ARGUMENTS`)

    def emit(self, raw: Raw) -> str:
        for printer in (
            self._constant,
            self._relation,
            self._logic,
            self._piecewise,
            self._arithmetic,
            self._function,
        ):
            source = printer(raw)
            if source is not None:
                return source
        msg = f"unsupported graph expression: {raw}"
        raise ValueError(msg)

    def _constant(self, raw: Raw) -> str | None:
        variables = (self.variable, *([] if self.second is None else [self.second]), *self.more)
        if raw in variables:
            return ARGUMENTS[variables.index(raw)]
        for value, source in (
            (sp.true, "True"),
            (sp.false, "False"),
            (sp.pi, "math.pi"),
            (sp.E, "math.e"),
            (sp.oo, "math.inf"),
            (-sp.oo, "-math.inf"),
            (sp.nan, "math.nan"),
        ):
            if raw is value:
                return source
        if raw.is_Rational:
            return str(int(raw)) if raw.is_Integer else f"({int(raw.p)} / {int(raw.q)})"
        if raw.is_Float:
            value = float(raw)
            return (
                repr(value)
                if math.isfinite(value)
                else "math.nan"
                if math.isnan(value)
                else "math.inf"
                if value > 0
                else "-math.inf"
            )
        if raw.is_Symbol:
            msg = f"graph expressions may only use the variable {self.variable}"
            raise GraphNameError(msg)
        return None

    def _relation(self, raw: Raw) -> str | None:
        if not isinstance(raw, Relational):
            return None
        operation = _GRAPH_BINARY_OPERATORS.get(raw.rel_op)
        if operation is None:
            msg = f"unsupported graph relation: {raw.rel_op}"
            raise ValueError(msg)
        return f"({self.emit(raw.lhs)} {operation} {self.emit(raw.rhs)})"

    def _logic(self, raw: Raw) -> str | None:
        if isinstance(raw, And):
            return "(" + " and ".join(self.emit(part) for part in raw.args) + ")"
        if isinstance(raw, Or):
            return "(" + " or ".join(self.emit(part) for part in raw.args) + ")"
        if isinstance(raw, Not):
            return f"(not {self.emit(raw.args[0])})"
        return None

    def _piecewise(self, raw: Raw) -> str | None:
        if raw.func is not sp.Piecewise:
            return None
        result = "math.nan"
        for value, condition in reversed(raw.args):
            if condition is sp.true:
                result = self.emit(value)
            else:
                result = f"({self.emit(value)} if {self.emit(condition)} else {result})"
        return result

    def _arithmetic(self, raw: Raw) -> str | None:
        if raw.is_Add:
            return "(" + " + ".join(self.emit(part) for part in raw.args) + ")"
        if raw.is_Mul:
            return "(" + " * ".join(self.emit(part) for part in raw.args) + ")"
        if raw.is_Pow:
            base, exponent = raw.args
            if exponent.is_Rational and not exponent.is_Integer and exponent.q % 2:
                # The real odd root, as Real mode has it: x^(1/3) is drawn for x<0 too (R6-A10)
                size = f"(math.fabs({self.emit(base)}) ** {self.emit(exponent)})"
                return f"math.copysign({size}, {self.emit(base)})" if exponent.p % 2 else size
            shown = self.emit(base)
            if shown.startswith("-"):  # in Python -1 ** n is -(1 ** n)
                shown = f"({shown})"
            return f"({shown} ** {self.emit(exponent)})"
        return None

    def _function(self, raw: Raw) -> str | None:
        function_name = _GRAPH_FUNCTIONS.get(raw.func)
        if function_name is None:
            return None
        args = ", ".join(self.emit(arg) for arg in raw.args)
        if function_name in {"min", "max"}:
            return f"{function_name}({args})"
        return f"math.{function_name}({args})"


def math_source(
    expression: Raw, variable: Raw, second: Raw | None = None, more: tuple[Raw, ...] = ()
) -> str:
    """Print a real-valued expression as a checked Python expression over `math`, in `x`, and
    in `y` too when a `second` variable is given (a relation), and in z, u and on for `more`
    (`ARGUMENTS`)."""
    given = (variable, *([] if second is None else [second]), *more)
    if not all(each.is_Symbol for each in given) or (more and second is None):
        msg = "the graph variable must be a symbol"
        raise ValueError(msg)
    if len(given) > len(ARGUMENTS):
        msg = f"a graph expression has at most {len(ARGUMENTS)} variables"
        raise ValueError(msg)
    source = _GraphMathPrinter(variable, second, more).emit(expression)
    check_math_source(source, ARGUMENTS[: len(given)])
    return source


def compile_math(expression: Raw, variable: Raw) -> tuple[str, Callable[[float], float]]:
    """Compile a checked math expression for local graph sampling in the UI worker."""
    source = math_source(expression, variable)
    from cassim.core.compat.math_source import compile_math_source  # noqa: PLC0415

    function = compile_math_source(source)
    return source, function


_check_math_source = check_math_source


def plain_number(raw: Raw) -> int | Fraction | float | None:
    """A whole number, fraction or finite decimal as Python's own, or None for anything else."""
    if raw.is_Integer:
        return int(raw)
    if raw.is_Rational:
        return Fraction(int(raw.p), int(raw.q))
    return float(raw) if raw.is_Float and raw.is_finite else None


def from_float(value: float) -> Raw:
    return sp.Float(value, 15)


def from_complex(value: complex) -> Raw:
    return from_float(value.real) + (from_float(value.imag) * sp.I if value.imag else 0)


def equal(left: Raw, right: Raw, tolerance: float | None = None) -> bool:
    """Decide mathematical equality, within a relative tolerance if one is given."""
    if left == right:
        return True
    if isinstance(left, sp.core.relational.Relational):
        left = left.canonical
        right = right.canonical if isinstance(right, sp.core.relational.Relational) else right
        return (
            type(left) is type(right)
            and equal(left.lhs, right.lhs, tolerance)
            and equal(left.rhs, right.rhs, tolerance)
        )
    if isinstance(left, sp.And | sp.Or):
        return (
            type(left) is type(right)
            and len(left.args) == len(right.args)
            and all(any(equal(a, b, tolerance) for b in right.args) for a in left.args)
        )
    if is_boolean(left) or is_boolean(right):
        return False
    return _close(left, right, tolerance)


# Two exact numbers that SymPy cannot prove equal are still equal if they agree this closely.
_NUMERIC_AGREEMENT = 1e-30
_AGREEMENT_DIGITS = 60


def _close(left: Raw, right: Raw, tolerance: float | None) -> bool:
    a, b = number_value(left), number_value(right)
    if tolerance is not None and a is not None and b is not None:
        return abs(a - b) <= tolerance * max(abs(a), abs(b), 1.0)
    # Logarithms of products and quotients are equal once expanded: ln(a/b) is ln(a)-ln(b).
    difference = sp.simplify(sp.expand_log(left - right, force=True))
    if tolerance is not None and not difference.is_number:
        difference = sp.simplify(difference.evalf())
        coefficients = [abs(c) for c in difference.atoms(sp.Float)]
        return all(c <= tolerance for c in coefficients)
    if difference == 0:
        return True
    if difference.is_number:
        return bool(abs(difference.evalf(_AGREEMENT_DIGITS)) < _NUMERIC_AGREEMENT)
    return False


class _TILatexPrinter(LatexPrinter):
    """SymPy's LaTeX printer with a dialect's conventions (`core.conventions`): the symbols for
    ⅇ, ⅈ and undefined, `ln`, the inverse functions' style, and the words between conditions
    (`∧`/`∨` when `symbols_for_logic`)."""

    symbols_for_logic = False
    decimal_text: Callable[[Decimal], str] | None = None
    conventions: Conventions = Conventions()

    def _print_Float(self, expr: Raw) -> str:
        if self.decimal_text is None:
            return super()._print_Float(expr)
        sign = "-" if expr < 0 else ""
        text = self.decimal_text(abs(Decimal(str(expr))))
        mantissa, marker, exponent = text.partition("ᴇ")
        if marker:
            return rf"{sign}{mantissa} \cdot 10^{{{exponent}}}"
        return sign + text

    def _print(self, expr: Any, **kwargs: Any) -> str:  # noqa: ANN401
        constants = self.conventions.latex_constants
        if expr is sp.E and "e" in constants:
            return constants["e"]
        if expr is sp.I and "i" in constants:
            return constants["i"]
        if expr is sp.nan and "undefined" in constants:
            return constants["undefined"]  # SymPy would print NaN
        if isinstance(expr, sp.exp) and "e" in constants:
            return rf"{constants['e']}^{{{self._exponent(expr.exp)}}}"
        if (
            self.conventions.imaginary_last
            and not self.in_exponent
            and isinstance(expr, sp.Mul)
            and sp.I in expr.args
        ):
            return self._imaginary_last(expr)
        return super()._print(expr, **kwargs)

    in_exponent = False

    def _exponent(self, exponent: Raw) -> str:
        """An exponent, where ⅈ keeps its place: `ⅇ^(ⅈ·π/2)`."""
        before, self.in_exponent = self.in_exponent, True
        try:
            return self._print(exponent)
        finally:
            self.in_exponent = before

    def _imaginary_last(self, expr: Raw) -> str:
        """A term with ⅈ written last: `\\frac{\\pi}{2} i`, as TI writes `π/2·ⅈ`."""
        rest = expr / sp.I
        sign = "-" if rest.could_extract_minus_sign() else ""
        inner = -rest if sign else rest
        text = self._print(inner)
        if isinstance(inner, sp.Add):
            text = rf"\left({text}\right)"
        return rf"{sign}{text} {self._print(sp.I)}"

    def _joined(self, expr: Any, words: str, symbol: str, inner: type) -> str:  # noqa: ANN401
        """The arguments of an `And` or `Or`; the other connective inside is bracketed."""
        parts = [
            rf"\left({self._print(arg)}\right)" if isinstance(arg, inner) else self._print(arg)
            for arg in expr.args
        ]
        joint = rf" {symbol} " if self.symbols_for_logic else words
        return joint.join(parts)

    def _print_CommonLog(self, e: Any) -> str:  # noqa: ANN401
        base = self._print(e.args[1]) if len(e.args) > 1 else "10"
        return rf"\log_{{{base}}}\left({self._print(e.args[0])}\right)"

    def _print_And(self, e: Any) -> str:  # noqa: ANN401
        return self._joined(e, self.conventions.latex_and, r"\wedge", sp.Or)

    def _print_Not(self, e: Any) -> str:  # noqa: ANN401
        return rf"\mathrm{{not}}\ {self._print(e.args[0])}"

    def _print_Or(self, e: Any) -> str:  # noqa: ANN401
        return self._joined(e, self.conventions.latex_or, r"\vee", sp.And)


def latex(
    raw: Raw,
    conventions: Conventions,
    *,
    decimal_text: Callable[[Decimal], str] | None = None,
    logic_symbols: bool = False,
) -> str:
    """`raw` as LaTeX, with a dialect's `conventions`."""
    printer = _TILatexPrinter(
        {"inv_trig_style": conventions.latex_inverse_trig, "ln_notation": conventions.latex_ln}
    )
    printer.decimal_text = decimal_text
    printer.symbols_for_logic = logic_symbols
    printer.conventions = conventions
    return printer.doprint(_common_logs(raw) if conventions.common_log else raw)


def _negate(node: ast.Expr) -> ast.Expr:
    """Negate by signing the leftmost factor, so `-x/2` does not print as `-(x/2)`."""
    if isinstance(node, ast.Binary) and node.op in ("*", "/"):
        return ast.Binary(node.op, _negate(node.left), node.right)
    if isinstance(node, ast.Unary) and node.op == "-":
        return node.operand  # never `--x` (review)
    return ast.Unary("-", node)


def _unevaluated_product(factors: list[Raw]) -> Raw:
    if not factors:
        return sp.Integer(1)
    return factors[0] if len(factors) == 1 else sp.Mul(*factors, evaluate=False)


def _split_quotient(raw: Raw) -> tuple[Raw, Raw]:
    """A product's numerator and denominator as TI shows them. Unlike SymPy's `as_numer_denom`,
    `ⅇ^(-a)` stays on top (`2·ⅇ^(-a)`, not `2/ⅇ^a`) and a number is not multiplied into a
    bracket (`-6·(x³-1)`, not `-6·x³+6`)."""
    top: list[Raw] = []
    bottom: list[Raw] = []
    factors: list[Raw] = list(sp.Mul.make_args(raw))
    for factor in factors:
        if factor.is_Rational and not factor.is_Integer:
            if factor.p != 1:
                top.append(sp.Integer(factor.p))
            bottom.append(sp.Integer(factor.q))
        elif factor.is_Pow and factor.exp.is_number and factor.exp.is_negative:
            bottom.append(sp.Pow(factor.base, -factor.exp))
        else:
            top.append(factor)
    return _unevaluated_product(top), _unevaluated_product(bottom)


def _linear_factors_by_root(factors: list[Raw]) -> list[Raw]:
    """The ClassPad's order of a factored polynomial with real coefficients: numbers and single
    terms first (`x·(x+1)·(x-1)`), then the higher degree first (`(x²+x+1)·(x-1)`), then a sum
    whose terms after the first are added before one with a minus (`(x+y)·(x-y)`, check 3 M3),
    and linear factors in one variable by root, lowest first (`(x+3)·(2·x-1)`, check 2 K11).
    Any other product keeps its order."""
    singles = [f for f in factors if not isinstance(f.as_base_exp()[0], sp.Add)]
    sums = [f for f in factors if isinstance(f.as_base_exp()[0], sp.Add)]
    if len(sums) < 2:  # noqa: PLR2004
        return factors
    keys: list[tuple[int, int, float]] = []
    for factor in sums:
        base = factor.as_base_exp()[0]
        if not base.free_symbols or not base.is_polynomial() or base.has(sp.I):
            return factors
        poly = sp.Poly(base, *sorted(base.free_symbols, key=str))
        if not all(c.is_real for c in poly.coeffs()):
            return factors
        tail = base - sp.LT(base, *poly.gens)
        root = 0.0
        if poly.total_degree() == 1 and len(poly.gens) == 1:
            root = float(sp.solve(base, poly.gens[0])[0])
        keys.append((-poly.total_degree(), int(tail.could_extract_minus_sign()), root))
    ordered = sorted(zip(keys, sums, strict=True), key=lambda pair: pair[0])
    return [*singles, *(factor for _, factor in ordered)]


def _surds_after_variables(factors: list[Raw]) -> list[Raw]:
    """A product's factors with any surd (√3) moved after the last factor with a variable:
    TI writes `h^3*√(3)` (emulator check 6, K4). Products with no variable keep their order."""
    surds = [f for f in factors if f.is_Pow and f.base.is_Rational and not f.free_symbols]
    variables = [i for i, f in enumerate(factors) if f.free_symbols]
    if not surds or not variables:
        return factors
    rest = [f for f in factors if not any(f is s for s in surds)]
    last = max(i for i, f in enumerate(rest) if f.free_symbols)
    return [*rest[: last + 1], *surds, *rest[last + 1 :]]


def _bare_variables(term: Raw) -> bool:
    """Whether a term has a variable, or a power of one, as a factor (not only inside a
    function): `x²·cos(x)` does, `-40·cos(3·t/2)` does not."""
    for factor in sp.Mul.make_args(term):
        base = factor.as_base_exp()[0]
        if base.is_Symbol:
            return True
    return False


def _monomial_in(term: Raw, variable: Raw) -> bool:
    """Whether `variable` is in `term` only as a power that is a factor: `3·x²·h` and `h` are,
    `a/(b·x+c)`, `(x+h)²` and `sin(x)` are not."""
    rest = sp.Mul(*(f for f in sp.Mul.make_args(term) if f.as_base_exp()[0] != variable))
    return variable not in rest.free_symbols


def _power_of(term: Raw, variable: Raw) -> float:
    """The power of `variable` that is a factor of `term`: 2 for `3·x²·h`, 0 for `sin(x)`."""
    for factor in sp.Mul.make_args(term):
        base, exponent = factor.as_base_exp()
        if base == variable and exponent.is_number and exponent.is_real:
            return float(exponent)
    return 0.0


def _integers_before_pi(factors: list[Raw]) -> list[Raw]:
    """A factor with an arbitrary integer before π: TI writes `n2·π` and `(2·n1-1)·π/2`
    (emulator run 6, R6-B2 and R6-B3)."""
    if sp.pi not in factors:
        return factors
    integers = [f for f in factors if any(s.name.startswith("@n") for s in f.free_symbols)]
    rest = [f for f in factors if f not in integers]
    at = rest.index(sp.pi)
    return [*rest[:at], *integers, *rest[at:]]


def _angle_multiple(term: Raw) -> Raw:
    """The largest multiple of an angle in a sine or cosine of a term: 3 for `-sin(3·x)`."""
    multiples = [abs(trig.args[0].as_coeff_Mul()[0]) for trig in term.atoms(sp.sin, sp.cos)]
    return max(multiples, default=sp.S.Zero)


def _multiple_angle_sum(terms: list[Raw]) -> bool:
    """Whether a sum is of sines and cosines (and a number), one of a multiple angle, as
    tCollect leaves one: `cos(2·x)-1`, `sin(3·x)-3·sin(x)`, not `sin(x)²-1`."""
    return any(_angle_multiple(term) > 1 for term in terms) and all(
        term.is_number or (term.has(sp.sin, sp.cos) and not _bare_variables(term)) for term in terms
    )


class _Printer:
    """Build the AST of a result, so the dialect's printer decides the parentheses. Names,
    symbols and the order of terms and factors follow the dialect's `conventions`."""

    def __init__(self, decimal_text: Callable[[Decimal], str], conventions: Conventions) -> None:
        self._decimal_text = decimal_text
        self._conventions = conventions
        self._in_exponent = False  # ⅈ keeps its place in an exponent: `ⅇ^(ⅈ·π/2)`

    def _exponent(self, raw: Raw) -> ast.Expr:
        before, self._in_exponent = self._in_exponent, True
        try:
            return self.node(raw)
        finally:
            self._in_exponent = before

    def node(self, raw: Raw) -> ast.Expr:
        if raw is sp.true or raw is sp.false:
            return ast.Name("true" if raw is sp.true else "false")
        if raw.is_Number or raw.is_NumberSymbol or raw is sp.I:
            return self._number(raw)
        for kind, build in self._builders():
            if isinstance(raw, kind):
                return build(raw)
        if raw.is_Symbol and self._conventions.arbitrary_calls:
            return self._arbitrary(raw.name)
        return ast.Name(str(raw))

    def _arbitrary(self, name: str) -> ast.Expr:
        """An arbitrary constant as the dialect writes it: `@n1` as `constn(1)` on the ClassPad."""
        match = _ARBITRARY_NAME.fullmatch(name)
        call = match and self._conventions.arbitrary_calls.get(match.group(1).lstrip("@"))
        if not match or not call:
            return ast.Name(name)
        return ast.Call(call, (ast.Number(match.group(2)),))

    def _builders(self) -> tuple[tuple[type | tuple[type, ...], Callable[[Raw], ast.Expr]], ...]:
        return (
            (sp.Add, self._sum),
            (sp.Mul, self._product),
            (sp.exp, lambda raw: ast.Binary("^", self._constant(sp.E), self._exponent(raw.exp))),
            (sp.Pow, self._power),
            (sp.core.relational.Relational, self._relation),
            (sp.Piecewise, self._when),
            (sp.And, lambda raw: self._logic("and", raw)),
            (sp.Or, lambda raw: self._logic("or", raw)),
            (sp.Not, lambda raw: ast.Unary("not", self.node(raw.args[0]))),
            # `a!` stays postfix, as typed (emulator check 6, A10 shows `a!=b`).
            (sp.factorial, lambda raw: ast.Postfix("!", self.node(raw.args[0]))),
            ((sp.Function,), self._call),
        )

    def _number(self, raw: Raw) -> ast.Expr:
        if raw.is_Float:
            text = self._decimal_text(abs(Decimal(str(raw))))
            return _negate(ast.Number(text)) if raw < 0 else ast.Number(text)
        if raw.is_Integer:
            number = ast.Number(str(abs(raw)))
            return _negate(number) if raw < 0 else number
        if raw.is_Rational:
            quotient = ast.Binary("/", ast.Number(str(abs(raw.p))), ast.Number(str(raw.q)))
            return _negate(quotient) if raw < 0 else quotient
        return _negate(self._constant(sp.oo)) if raw == -sp.oo else self._constant(raw)

    def _constant(self, raw: Raw) -> ast.Expr:
        key = _CONSTANT_KEYS[raw]
        return ast.Name(self._conventions.constants.get(key, key))

    def _terms(self, raw: Raw) -> list[Raw]:
        """A sum's terms in TI's order: highest degree first, and sines or cosines of multiples
        of one angle with the highest multiple first, `sin(3·x)+sin(x)` (emulator run 10,
        R10-O3)."""
        terms = raw.as_ordered_terms(order="grlex")
        if self._conventions.negative_sum_out and _multiple_angle_sum(terms):
            terms.sort(key=lambda term: -_angle_multiple(term))
        main = self._conventions.main_variable
        found = [s for s in raw.free_symbols if s.name == main] if main else []
        if (
            found
            and len(raw.free_symbols) > 1
            and all(_monomial_in(term, found[0]) for term in terms)
        ):
            # x leads, its highest power first: `x+h`, `x²+2·h·x+h²` (decision 0052);
            # the sort is stable, so terms with the same power keep their order
            terms.sort(key=lambda term: -_power_of(term, found[0]))
        return terms

    def _sum(self, raw: Raw, *, numerator: bool = False) -> ast.Expr:
        # Highest degree first, as TI orders terms: `t^2+k`, `x^3+a*x+2`. A negative leading
        # term is taken out: `-(3*c1-1)`, `-(√3+2)` (emulator check 6, K4 and K7), and always
        # in a numerator of sines and cosines of a multiple angle: `-(cos(2·x)-1)/2` (R10-O3).
        terms = self._terms(raw)
        if self._conventions.imaginary_last:
            terms.sort(key=_is_imaginary_family)
        first, *rest = terms
        negative_out = self._conventions.negative_sum_out
        if (
            negative_out
            and first.could_extract_minus_sign()
            and not first.is_number
            and not _is_power_sum(raw)  # `-1/x²-2/x³` as it is (emulator run 8, R8-A3)
        ):
            if not numerator and not any(_bare_variables(term) for term in (first, *rest)):
                # No term is a power of a variable: a positive term leads, `41-40·cos(3·t/2)`
                # (emulator run 6, R6-B7), where `1-x` is `-(x-1)`.
                return self._sum_positive_first(raw)
            return ast.Unary("-", self.node(-raw))
        total = self.node(first)
        for term in rest:
            if term.could_extract_minus_sign():
                total = ast.Binary("-", total, self.node(-term))
            else:
                total = ast.Binary("+", total, self.node(term))
        return total

    def _product(self, raw: Raw) -> ast.Expr:
        coefficient, _ = raw.as_coeff_Mul()
        if coefficient.is_negative:
            return _negate(self.node(-raw))
        if self._conventions.imaginary_last and not self._in_exponent and sp.I in raw.args:
            # TI writes ⅈ after the rest of the term: `π/2·ⅈ`, `5·√(3)/2·ⅈ` (decision 0052)
            return ast.Binary("*", self.node(raw / sp.I), self._number(sp.I))
        numerator, denominator = _split_quotient(raw)
        if denominator != 1:
            top = None
            if isinstance(numerator, sp.Add) and _multiple_angle_sum(list(numerator.args)):
                top = self._sum(numerator, numerator=True)
            return ast.Binary("/", top or self.node(numerator), self.node(denominator))
        # A surd after the variables: TI writes `h^3*√(3)` (emulator check 6, K4).
        conventions = self._conventions
        factors = raw.as_ordered_factors()
        if conventions.integers_before_pi:
            factors = _integers_before_pi(factors)
        if conventions.surds_after_variables:
            factors = _surds_after_variables(factors)
        if conventions.factors_by_root:
            factors = _linear_factors_by_root(factors)
        exponential = conventions.positive_first_beside_exponential and any(
            isinstance(f, sp.exp) for f in factors
        )
        nodes = [
            self._sum_positive_first(f) if exponential and isinstance(f, sp.Add) else self.node(f)
            for f in factors
        ]
        # A factor printed `-(x-1)` gives its sign to the product: `-(x-1)·y`, not `y·-(x-1)`.
        negative = False
        for index, node in enumerate(nodes):
            if isinstance(node, ast.Unary) and node.op == "-":
                nodes[index], negative = node.operand, not negative
        product = nodes[0]
        for node in nodes[1:]:
            product = ast.Binary("*", product, node)
        return _negate(product) if negative else product

    def _sum_positive_first(self, raw: Raw) -> ast.Expr:
        """A sum beside an exponential, led by a positive term: TI writes `(1-x)·ⅇ^(-x)`
        (emulator run 6, R6-B4), where alone it writes `-(x-1)`."""
        terms = self._terms(raw)
        positive = [t for t in terms if not t.could_extract_minus_sign()]
        if not positive:
            return ast.Unary("-", self.node(-raw))
        # Built from the terms here, never through `self.node(raw)`: `_sum` sends a sum led by
        # a negative term back here, so that would recurse, `sin(x)-sin(2·x)` (review).
        first, *rest = [positive[0], *[t for t in terms if t is not positive[0]]]
        total = self.node(first)
        for term in rest:
            if term.could_extract_minus_sign():
                total = ast.Binary("-", total, self.node(-term))
            else:
                total = ast.Binary("+", total, self.node(term))
        return total

    def _power(self, raw: Raw) -> ast.Expr:
        base, exponent = raw.as_base_exp()
        if exponent == sp.Rational(1, 2):
            inside = self.node(base)
            if self._conventions.bare_roots and isinstance(inside, ast.Number | ast.Name):
                return ast.Name(f"{self._conventions.square_root}{inside}")
            return ast.Call(self._conventions.square_root, (inside,))
        if exponent.is_negative:
            return ast.Binary("/", ast.Number("1"), self.node(1 / raw))
        return ast.Binary("^", self.node(base), self._exponent(exponent))

    def _symbol(self, rel_op: str) -> str:
        return self._conventions.relations.get(rel_op, rel_op)

    def _relation(self, raw: Raw) -> ast.Expr:
        return ast.Compare(self.node(raw.lhs), ((self._symbol(raw.rel_op), self.node(raw.rhs)),))

    def _chain(self, raw: Raw) -> ast.Expr | None:
        """Show `x>=-3 and x<=1` as the chained relation `-3≤x≤1`, as TI does."""
        if not self._conventions.chain_bounds:
            return None
        parts = [
            r.canonical if isinstance(r, sp.core.relational.Relational) else r for r in raw.args
        ]
        lows = [r for r in parts if getattr(r, "rel_op", None) in _LOWER_BOUNDS]
        highs = [r for r in parts if getattr(r, "rel_op", None) in _UPPER_BOUNDS]
        if len(raw.args) != _CHAIN_LENGTH or len(lows) != 1 or len(highs) != 1:
            return None
        low, high = lows[0], highs[0]
        if low.lhs != high.lhs:
            return None
        rest = ((self._symbol(_LOWER_BOUNDS[low.rel_op]), self.node(low.lhs)),)
        rest += ((self._symbol(high.rel_op), self.node(high.rhs)),)
        return ast.Compare(self.node(low.rhs), rest)

    def _logic(self, op: str, raw: Raw) -> ast.Expr:
        if op == "and" and (chain := self._chain(raw)) is not None:
            return chain
        ordered = _ordered(op, raw.args)
        if op == "and" and self._conventions.arbitrary_calls:
            # the ClassPad keeps a condition before a family: `x>0 and x=2·π·constn(1)+π/6`
            ordered.sort(key=has_arbitrary_integer)
        first, *rest = ordered
        result = self.node(first)
        for arg in rest:
            result = ast.Binary(op, result, self.node(arg))
        return result

    def _when(self, raw: Raw) -> ast.Expr:
        args: list[ast.Expr] = []
        for value, condition in raw.args:
            if condition is not sp.true:
                args.append(self.node(condition))
            args.append(self.node(value))
        return ast.Call(self._conventions.piecewise, tuple(args))

    def _call(self, raw: Raw) -> ast.Expr:
        name = str(raw.func)
        given = raw.args[:1] if raw.func is sp.Heaviside else raw.args  # its second is H(0)
        args = tuple(self.node(arg) for arg in given)
        return ast.Call(self._conventions.function_names.get(name, name), args)


def _is_imaginary_family(term: Raw) -> bool:
    """`(2·n1·π+π/4)·ⅈ`, which the device writes after the real part (run 13, AC1)."""
    return sp.I in term.args and has_arbitrary_integer(term)


def _root_key(clause: Raw) -> tuple[tuple[float, float], str]:
    """Order roots by value, and symbolic ones by their text (so `-√(a)` comes before `√(a)`)."""
    target = clause
    if isinstance(clause, sp.And):
        target = next((a for a in clause.args if isinstance(a, sp.Eq)), clause)
    rhs = getattr(target, "rhs", clause)
    # With the parameters taken as zero, `2*π*@n1+π/6` sorts by its π/6.
    at_zero = rhs.subs({symbol: 0 for symbol in rhs.free_symbols})
    if at_zero in (sp.oo, -sp.oo):  # `x=-∞ or x=n2·π or x=∞` (emulator run 8, R8-A6)
        return ((float(at_zero), 0.0), str(rhs))
    usable = at_zero.is_number and at_zero.is_finite
    return (_real_key(at_zero) if usable else (math.inf, 0.0), str(rhs))


def _literals(raw: Raw) -> list[tuple[str, bool]]:
    """The conditions in a part of `and` or `or` by name, a `not` before the same one without
    (`not a and not b or a and b`; emulator run 8, D1 F2)."""
    if isinstance(raw, sp.Not):
        return [(str(raw.args[0]), False)]
    parts = raw.args if isinstance(raw, sp.And | sp.Or) else ()
    return sorted(pair for part in parts for pair in _literals(part)) or [(str(raw), True)]


def _ordered(op: str, args: tuple[Raw, ...]) -> list[Raw]:
    """Order the parts of `and` and `or` as TI reads them: roots rising, variables by name."""
    relational = sp.core.relational.Relational
    if op == "or" and all(
        isinstance(arg, relational)
        or (isinstance(arg, sp.And) and all(isinstance(part, relational) for part in arg.args))
        for arg in args
    ):
        return sorted(args, key=_root_key)
    if not all(isinstance(arg, relational) for arg in args):
        return sorted(args, key=_literals)
    if op == "and":
        # The equation for the unknown comes first, then conditions on parameters.
        return sorted(args, key=lambda arg: (not isinstance(arg, sp.Eq), str(arg.lhs)))
    return sorted(args, key=_root_key)


def to_ast(raw: Raw, decimal_text: Callable[[Decimal], str], conventions: Conventions) -> ast.Expr:
    """`raw` as a syntax tree, with a dialect's `conventions`."""
    if conventions.common_log:
        raw = _common_logs(raw)
    return _Printer(decimal_text, conventions).node(raw)


class CommonLog(sp.Function):
    """A logarithm with a base, for printing only: SymPy keeps `log(2)` as `ln(2)/ln(10)` and
    `log(3,2)` as `ln(3)/ln(2)`. `CommonLog(a)` is base 10, `CommonLog(a, b)` base `b`."""

    nargs = (1, 2)


def _is_log_base(raw: Raw) -> bool:
    return raw.is_Integer and raw > 1


def _common_log_parts(raw: Raw) -> tuple[Raw, Raw, Raw] | None:
    """A product with `1/ln(b)`, b a whole number, and one natural logarithm, as (the rest, the
    logarithm's argument, b). With no logarithm and b=10, a quotient of polynomials over ln(10)
    gives the argument ⅇ: `1/(x·ln(10))` is `log₁₀(ⅇ)/x` (emulator run 10, R10-O6)."""
    if not isinstance(raw, sp.Mul):
        return None
    factors = sp.Mul.make_args(raw)
    over = [
        f
        for f in factors
        if isinstance(f, sp.Pow)
        and f.exp == -1
        and isinstance(f.base, sp.log)
        and _is_log_base(f.base.args[0])
    ]
    if len(over) != 1:
        return None
    base = over[0].base.args[0]
    logs = [f for f in factors if isinstance(f, sp.log) and f.args[0] != base]
    if len(logs) > 1:
        return None
    if logs:
        return raw * sp.log(base) / logs[0], logs[0].args[0], base
    rest = raw * sp.log(base)
    if base != 10 or not rest.free_symbols or not rest.is_rational_function():  # noqa: PLR2004
        return None
    return rest, sp.E, base


def _common_logs(raw: Raw) -> Raw:
    """`ln(a)/ln(b)` as the logarithm in base b, as the Nspire writes it: `log₁₀(2)`, `log₂(3)`
    (emulator run 9, R9-A3, R9-A7; run 10, R10-O6)."""
    if not isinstance(raw, sp.Basic) or not raw.has(sp.log):
        return raw

    def common(part: Raw) -> Raw:
        parts = _common_log_parts(part)
        if parts is None:
            return part
        rest, argument, base = parts
        return rest * (CommonLog(argument) if base == 10 else CommonLog(argument, base))  # noqa: PLR2004

    return raw.replace(lambda part: _common_log_parts(part) is not None, common)


# Functions whose SymPy result is not the form TI shows


def inverse_hyperbolic(name: str, raw: Raw) -> Raw:
    """`arcsinh(1)` stays as typed in Auto, where SymPy would give `ln(1+√(2))`."""
    if name == "arccsch" and not raw.free_symbols and not raw.is_zero:
        return inverse_hyperbolic("arcsinh", 1 / raw)  # `csch⁻¹(1)` is `sinh⁻¹(1)`
    if name == "arccoth" and raw.is_Rational and abs(raw) > 1:
        return sp.log((raw + 1) / (raw - 1)) / 2  # `coth⁻¹(2)` is `ln(3)/2`
    if name != "arcsinh" or raw.is_Float or raw.free_symbols or raw == 0:
        return FUNCTIONS[name](raw)
    return sp.asinh(raw, evaluate=False)


def hyperbolic(name: str, raw: Raw) -> Raw:
    """`sinh(ln(2))` is `3/4`, but `sinh(1)` stays as typed."""
    result = FUNCTIONS[name](raw)
    if raw.free_symbols or raw.is_Float:
        return result
    rewritten = result.rewrite(sp.exp)
    return rewritten if rewritten.is_Rational else result


def log(value: Raw, base: Raw | None) -> Raw:
    """`log(x)` is the common logarithm; `log(x,b)` uses base `b`."""
    return sp.log(value, 10 if base is None else base)


def integer_part(raw: Raw) -> Raw:
    """`iPart`: the whole part, a decimal for a decimal argument (`iPart(-2.3)` is `-2.`)."""
    return _keeps_decimal(lambda value: sp.sign(value) * sp.floor(sp.Abs(value)))(raw)


def fractional_part(raw: Raw) -> Raw:
    return raw - integer_part(raw)


def round_to(raw: Raw, places: int) -> Raw:
    """Round half away from zero to `places` decimals, giving a decimal number."""
    step = Decimal(1).scaleb(-places)
    return sp.Float(str(Decimal(str(raw.evalf(30))).quantize(step, ROUND_HALF_UP)), 15)


def permutations(n: Raw, k: Raw) -> Raw:
    return sp.factorial(n) / sp.factorial(n - k)


def combinations(n: Raw, k: Raw) -> Raw:
    return sp.binomial(n, k)


def gcd(left: Raw, right: Raw) -> Raw:
    return sp.gcd(left, right)


def lcm(left: Raw, right: Raw) -> Raw:
    return sp.lcm(left, right)


def modulo(left: Raw, right: Raw) -> Raw:
    return sp.Mod(left, right)


def exact(raw: Raw) -> Raw:
    return sp.nsimplify(raw, rational=True)


def operation_count(raw: Raw) -> int:
    """How many operations `raw` takes to write: a rough measure of how simple it is."""
    return int(sp.count_ops(raw))


def integer_value(raw: Raw) -> int | None:
    return int(raw) if raw.is_Integer else None


def nth_root(raw: Raw, index: Raw) -> Raw:
    """`root(x, n)`: an odd root of a negative number is real (root(-8,3) is -2), as on TI."""
    if index.is_integer and index.is_odd and raw.is_negative:
        return -sp.root(-raw, index)
    return sp.root(raw, index)


def is_non_real_number(raw: Raw) -> bool:
    """A number with an imaginary part (ⅈ, 2·ⅈ), as opposed to a real or a symbolic value."""
    return bool(raw.is_number and raw.is_real is False and not raw.has(sp.nan, sp.zoo))


def piecewise(pieces: list[tuple[Raw, Raw]], otherwise: Raw | None) -> Raw:
    """A piecewise value whose conditions are still symbolic: (value, condition) in order, then
    the value when none holds."""
    tail = [(otherwise, sp.true)] if otherwise is not None else []
    return sp.Piecewise(*pieces, *tail)


def when(condition: Raw, then: Raw, otherwise: Raw | None) -> Raw:
    """A piecewise value that is still undecided because the condition is symbolic."""
    if otherwise is None:
        return sp.Piecewise((then, condition))
    return sp.Piecewise((then, condition), (otherwise, True))


# Algebra


def expand(raw: Raw, variable: Raw | None = None) -> Raw:
    """`expand`; with a variable, a quotient of polynomials in it is divided out:
    `expand((x²+a)/(b·x+c),x)` is `(a·b²+c²)/(b²·(b·x+c))+x/b-c/b²` (emulator run 6, R6-B7)."""
    if isinstance(variable, sp.Symbol):
        divided = _divided_out(raw, variable)
        if divided is not None:
            return divided
    return sp.expand(raw)


def expand_each(raw: Raw) -> tuple[Raw, bool]:
    """`expand` with no variable: each term of the expansion whose numerator has as high a degree
    as its denominator in some variable is divided out in it, `x²/(b·x+c)` becoming
    `x/b-c/b²+c²/(b²·(b·x+c))` (emulator run 7, R7-A4); and whether any term was."""
    expanded = sp.expand(raw)
    terms: list[Raw] = []
    divided_any = False
    for term in sp.Add.make_args(expanded):
        done = None
        for variable in sorted(term.free_symbols, key=str, reverse=True):
            done = _divided_out(term, variable)
            if done is not None:
                break
        divided_any = divided_any or done is not None
        terms.append(done if done is not None else term)
    return sp.Add(*terms), divided_any


def _divided_out(raw: Raw, variable: Raw) -> Raw | None:
    """The polynomial part of a quotient and the rest over the denominator; None unless the
    numerator's degree in `variable` is at least the denominator's."""
    numerator, denominator = sp.fraction(sp.together(raw))
    if not denominator.has(variable):
        return None
    try:
        top, bottom = sp.Poly(numerator, variable), sp.Poly(denominator, variable)
    except sp.PolynomialError:
        return None
    if top.degree() < bottom.degree():
        return None
    quotient, rest = sp.div(top, bottom)
    whole = sp.expand(quotient.as_expr())
    return whole if rest.is_zero else whole + sp.factor(rest.as_expr() / denominator)


def factor(raw: Raw) -> Raw:
    return sp.factor(raw)


# Numbers up to this size are factored fully: two 15-digit primes take well under a second.
# A larger one is factored only if what is left after dividing out its small primes is prime or
# within this size; otherwise it stays as it is, where the handheld would run on for days.
_FACTOR_FULLY_BELOW = 10**30
_SMALL_PRIMES_BELOW = 2**16

type PrimePowers = list[tuple[int, int]]


def _prime_powers(n: int) -> PrimePowers | None:
    """The prime powers of a whole number n >= 1, smallest prime first; None if too hard."""
    if n < _FACTOR_FULLY_BELOW:
        found = sp.factorint(n)
    else:
        found = {}
        for part, power in sp.factorint(n, limit=_SMALL_PRIMES_BELOW).items():
            if part < _FACTOR_FULLY_BELOW or sp.isprime(part):
                for prime, inner in sp.factorint(part).items():
                    found[prime] = found.get(prime, 0) + inner * power
            else:
                return None
    return sorted((int(prime), int(power)) for prime, power in found.items())


def as_whole(raw: Raw) -> Raw:
    """A decimal with a whole value as that whole number, for factor; others as they are."""
    whole = isinstance(raw, sp.Float) and abs(raw) < 10**12 and raw == int(raw)
    return sp.Integer(int(raw)) if whole else raw


def prime_factors(raw: Raw) -> tuple[int, PrimePowers, PrimePowers] | None:
    """`factor` of an exact rational number (Reference Guide, factor(rationalNumber)): its sign
    and the prime powers of its numerator and denominator. None when there is nothing to
    factor (not an exact rational, 0, ±1, or a prime) or the number is too hard to factor."""
    if not raw.is_Rational or raw.is_zero or abs(raw) == 1:
        return None
    top, bottom = _prime_powers(abs(int(raw.p))), _prime_powers(int(raw.q))
    if top is None or bottom is None:
        return None
    if not bottom and len(top) == 1 and top[0][1] == 1:
        return None  # a prime is itself
    return (-1 if raw.p < 0 else 1), top, bottom


_QUADRATIC_DEGREE = 2


def _square_target(variable: Raw) -> tuple[Raw, Raw] | None:
    if isinstance(variable, sp.Symbol):
        return variable, sp.Integer(1)
    if (
        isinstance(variable, sp.Pow)
        and isinstance(variable.base, sp.Symbol)
        and variable.exp.is_Rational
        and variable.exp != 0
    ):
        return variable.base, variable.exp
    return None


def _quadratic_coefficients(
    expression: Raw, targets: list[tuple[Raw, Raw]]
) -> dict[tuple[int, ...], Raw] | None:
    coefficients: dict[tuple[int, ...], Raw] = {}
    for term in sp.Add.make_args(sp.expand(expression)):
        exponents: list[int] = []
        monomial = sp.Integer(1)
        powers = term.as_powers_dict()
        for target, target_power in targets:
            exponent = powers.get(target, sp.Integer(0))
            degree = sp.cancel(exponent / target_power)
            if degree.is_Integer is not True or degree < 0:
                return None
            exponents.append(int(degree))
            monomial *= target**exponent
        if sum(exponents) > _QUADRATIC_DEGREE:
            return None
        coefficient = sp.cancel(term / monomial)
        if any(coefficient.has(target) for target, _ in targets):
            return None
        key = tuple(exponents)
        coefficients[key] = coefficients.get(key, sp.Integer(0)) + coefficient
    return coefficients


def _complete_square_parts(
    expression: Raw, targets: list[tuple[Raw, Raw]]
) -> tuple[list[Raw], Raw] | None:
    residual = sp.expand(expression)
    squares: list[Raw] = []
    for position, (base, power) in enumerate(targets):
        coefficients = _quadratic_coefficients(residual, targets)
        if coefficients is None:
            return None
        quadratic = tuple(_QUADRATIC_DEGREE if i == position else 0 for i in range(len(targets)))
        linear = tuple(1 if i == position else 0 for i in range(len(targets)))
        leading = sp.cancel(coefficients.get(quadratic, sp.Integer(0)))
        middle = sp.cancel(coefficients.get(linear, sp.Integer(0)))
        if leading == 0:
            return None

        term = base**power
        squares.append(leading * (term + middle / (2 * leading)) ** 2)
        residual = sp.expand(
            residual - leading * term**2 - middle * term - middle**2 / (4 * leading)
        )
    return squares, residual


def complete_square(raw: Raw, variables: list[Raw]) -> Raw | None:
    """Complete each requested variable's pure quadratic terms, leaving cross terms intact."""
    is_equation = isinstance(raw, sp.Equality)
    if raw.is_Equality and not is_equation:
        return None
    expression = raw.lhs - raw.rhs if is_equation else raw

    targets = [_square_target(variable) for variable in variables]
    if not targets or any(target is None for target in targets):
        return None
    typed_targets = [target for target in targets if target is not None]
    if len({base for base, _ in typed_targets}) != len(typed_targets):
        return None

    parts = _complete_square_parts(expression, typed_targets)
    if parts is None:
        return None
    squares, residual = parts
    left = sp.Add(*squares)
    if is_equation:
        return sp.Eq(left, -residual, evaluate=False)
    return sp.Add(left, residual)


def partial_fractions(raw: Raw) -> Raw:
    return sp.apart(raw)


def common_denominator(raw: Raw) -> Raw:
    return sp.together(raw)


# Lists and statistics


def add_all(items: list[Raw]) -> Raw:
    return sp.Add(*items)


def multiply_all(items: list[Raw]) -> Raw:
    return sp.Mul(*items)


def _sorted(items: list[Raw]) -> list[Raw]:
    return sorted(items, key=lambda item: float(item.evalf()))


def sort_order(items: list[Raw], *, descending: bool = False) -> list[int]:
    """The indices that put `items` in order; ties keep their place."""
    keys = [float(item.evalf()) for item in items]
    return sorted(range(len(items)), key=keys.__getitem__, reverse=descending)


def smallest(items: list[Raw]) -> Raw:
    return _sorted(items)[0]


def largest(items: list[Raw]) -> Raw:
    return _sorted(items)[-1]


def mean(items: list[Raw]) -> Raw:
    return sp.Add(*items) / len(items)


def median(items: list[Raw]) -> Raw:
    ordered = _sorted(items)
    middle, odd = divmod(len(ordered), 2)
    return ordered[middle] if odd else (ordered[middle - 1] + ordered[middle]) / 2


def variance(items: list[Raw], *, sample: bool) -> Raw:
    centre = mean(items)
    total = sp.Add(*[(item - centre) ** 2 for item in items])
    return total / (len(items) - 1 if sample else len(items))


def standard_deviation(items: list[Raw], *, sample: bool) -> Raw:
    return sp.sqrt(variance(items, sample=sample))


def running_sums(items: list[Raw]) -> list[Raw]:
    total: Raw = sp.Integer(0)
    sums: list[Raw] = []
    for item in items:
        total = total + item
        sums.append(total)
    return sums


# Matrices and vectors


def matrix_determinant(rows: list[list[Raw]]) -> Raw:
    return sp.Matrix(rows).det()


def matrix_power(rows: list[list[Raw]], exponent: int) -> list[list[Raw]]:
    return (sp.Matrix(rows) ** exponent).tolist()


def matrix_rref(rows: list[list[Raw]]) -> list[list[Raw]]:
    return sp.Matrix(rows).rref()[0].tolist()


def matrix_identity(size: int) -> list[list[Raw]]:
    return sp.eye(size).tolist()


def matrix_solve(coefficients: list[list[Raw]], constants: list[list[Raw]]) -> list[list[Raw]]:
    return (sp.Matrix(coefficients).inv() * sp.Matrix(constants)).tolist()


def cross_product(left: list[Raw], right: list[Raw]) -> list[Raw]:
    return list(sp.Matrix(left).cross(sp.Matrix(right)))


def dot_product(left: list[Raw], right: list[Raw]) -> Raw:
    return sp.Matrix(left).dot(sp.Matrix(right))


def vector_norm(items: list[Raw]) -> Raw:
    return sp.sqrt(sp.Add(*[sp.Abs(item) ** 2 for item in items]))


# Solving

# A root is kept if the equation holds to this much when it is put back in.
_ROOT_CHECK = 1e-9


def as_equation(raw: Raw) -> Raw:
    """`solve(expr,x)` with no `=` means `expr=0`."""
    return raw if isinstance(raw, Boolean) else sp.Eq(raw, 0, evaluate=False)


def with_trig_in_radians(raw: Raw, to_radians: Callable[[Raw], Raw]) -> Raw:
    """Convert the arguments of trig functions of a variable from the document's angle unit.

    Trig of a symbol is left alone when it is entered, so that `sin(x)` prints as typed. A solver
    reads it as radians, so the conversion is done here, just before solving.
    """
    trig = (sp.sin, sp.cos, sp.tan, sp.sec, sp.csc, sp.cot)

    def convert(call: Raw) -> Raw:
        return call.func(to_radians(call.args[0]))

    return raw.replace(lambda e: isinstance(e, trig) and bool(e.args[0].free_symbols), convert)


_FORWARD = (sp.sin, sp.cos, sp.tan, sp.sec, sp.csc, sp.cot)
_INVERSE = (sp.asin, sp.acos, sp.atan, sp.asec, sp.acsc, sp.acot)


def _rescaled(
    raw: Raw, forward: Raw, inverse: Raw, *, numbers: bool, evaluate: bool = False
) -> Raw:
    """`raw` with its trig functions' arguments times `forward` and its inverse ones' values
    times `inverse`: those of a number, or (not `numbers`) those of a variable. Trig of a
    number is left as written unless `evaluate`."""
    if not isinstance(raw, sp.Basic) or not raw.has(*_FORWARD, *_INVERSE):
        return raw

    def visit(part: Raw) -> Raw:
        if not part.args or not part.has(*_FORWARD, *_INVERSE):
            return part
        args = [visit(arg) for arg in part.args]
        wanted = isinstance(part, _FORWARD + _INVERSE) and numbers is not bool(part.free_symbols)
        if wanted and isinstance(part, _FORWARD):
            turned = args[0] * forward
            turned = sp.expand(turned) if isinstance(args[0], sp.Add) else turned
            exact = evaluate or not numbers
            return part.func(turned) if exact else part.func(turned, evaluate=False)
        if tuple(args) != part.args:
            part = part.func(*args)
        return part * inverse if wanted else part

    return visit(raw)


def trig_to_radians(raw: Raw, half_turn: int) -> Raw:
    """Trig of a variable is held in the document's angle unit, so that `sin(x)` prints as it
    was typed; calculus needs it in radians. `half_turn` is 180 or 200. Trig of a number was
    converted when it was entered and is left alone."""
    return _rescaled(raw, sp.pi / half_turn, half_turn / sp.pi, numbers=False)


def trig_from_radians(raw: Raw, half_turn: int) -> Raw:
    """The opposite of `trig_to_radians`, for a result: d/dx(sin(x)) in Degree mode is
    `π·cos(x)/180` (emulator run 4, D17)."""
    turned = _rescaled(raw, half_turn / sp.pi, sp.pi / half_turn, numbers=False)
    if turned is raw or turned == raw or not isinstance(turned, sp.Mul):
        return turned
    # `180·(sin(x)·cos(x)/2+π·x/360)/π` is written without the bracket
    return sp.expand_mul(turned) if turned.has(1 / sp.pi) else turned


def in_typed_unit(raw: Raw, half_turn: int, function: Callable[[Raw], Raw]) -> Raw:
    """`function` applied with every angle in the document's unit, for one that splits or joins
    angles: `sin(x+30)` has a variable's trig (held in that unit) and gives a number's (held in
    radians)."""
    found = function(number_trig_as_typed(raw, half_turn))
    return _rescaled(found, sp.pi / half_turn, half_turn / sp.pi, numbers=True, evaluate=True)


def number_trig_as_typed(raw: Raw, half_turn: int) -> Raw:
    """For showing only: `sin(1)+1` in Degree mode, held as sin(π/180)+1 (check 6), and
    `tan⁻¹(3/4)`, held as 180·tan⁻¹(3/4)/π."""
    return _rescaled(raw, half_turn / sp.pi, sp.pi / half_turn, numbers=True)


def _real_key(root: Raw) -> tuple[float, float]:
    """Sort numbers by real part, then imaginary part descending; symbolic roots go last."""
    if not root.is_number:
        return (math.inf, 0.0)
    value = complex(root.evalf())
    return (value.real, -value.imag)


def _sorted_roots(roots: Iterable[Raw]) -> list[Raw]:
    return sorted(roots, key=_real_key)


def _holds(equation: Raw, variable: Raw, root: Raw) -> bool:
    """Does `root` really satisfy `equation`? SymPy sometimes returns a root that is not real."""
    if not isinstance(equation, sp.Eq) or (equation.free_symbols - {variable}):
        return True
    residual = (equation.lhs - equation.rhs).subs(variable, root).evalf()
    if residual.has(sp.nan, sp.zoo) or not residual.is_number:
        return False
    value = complex(residual)
    return abs(value.imag) <= _ROOT_CHECK and abs(value.real) <= _ROOT_CHECK


def _constraint_set(constraint: Raw, variable: Raw) -> Raw:
    if isinstance(constraint, sp.And):
        return sp.Intersection(*[_constraint_set(c, variable) for c in constraint.args])
    if isinstance(constraint, sp.Or):
        return sp.Union(*[_constraint_set(c, variable) for c in constraint.args])
    return sp.solveset(constraint, variable, sp.S.Reals)


def _family_pieces(found: Raw) -> list[tuple[Raw, Raw]] | None:
    """A set of integer families as (offset, step) pairs, `{2nπ} or {2nπ+π}` as [(0, 2π), (π, 2π)];
    None unless every piece is a linear family in one integer."""
    pieces = found.args if isinstance(found, sp.Union) else (found,)
    families: list[tuple[Raw, Raw]] = []
    for piece in pieces:
        if not (isinstance(piece, sp.ImageSet) and piece.base_set == sp.S.Integers):
            return None
        parameter, formula = piece.lamda.variables[0], sp.expand(piece.lamda.expr)
        step = sp.simplify(sp.diff(formula, parameter))
        if step.has(parameter) or step == 0:
            return None
        families.append((sp.simplify(formula - step * parameter), step))
    return families


def _mod_step(offset: Raw, step: Raw) -> Raw:
    """`offset` reduced by whole steps into [0, step), for a real offset and a positive step;
    else as it is: SymPy leaves `Mod(ln(2), 2·ⅈ·π)` for a complex family (review)."""
    if not (step.is_positive and offset.is_extended_real):
        return offset
    return sp.simplify(offset % step)


def _merged(families: list[tuple[Raw, Raw]]) -> list[tuple[Raw, Raw]]:
    """Families with one step whose offsets are evenly spaced over it are one family with a
    smaller step: `2nπ` and `2nπ+π` are `nπ` (emulator run 6, R6-B3: `x=n2·π`)."""
    steps = {step for _, step in families}
    if len(families) < 2 or len(steps) != 1:  # noqa: PLR2004 (one family needs no merging)
        return families
    step = steps.pop()
    gap = step / len(families)
    offsets = sorted((_mod_step(offset, step) for offset, _ in families), key=_real_key)
    if all(sp.simplify(later - earlier - gap) == 0 for earlier, later in pairwise(offsets)):
        return [(offsets[0], gap)]
    return families


def _symmetric_about_zero(families: list[tuple[Raw, Raw]]) -> bool:
    """Whether families with one step hold -x for every x they hold: {π/3, 5·π/3} in steps of
    2·π does, and so does {π}; {π/6, 5·π/6} does not."""
    steps = {step for _, step in families}
    if len(steps) != 1:
        return False
    step = steps.pop()
    offsets = [_mod_step(offset, step) for offset, _ in families]
    if not all(offset.is_number for offset in offsets):
        return False
    return all(any(_mod_step(offset + other, step) == 0 for other in offsets) for offset in offsets)


def _family(found: Raw, variable: Raw) -> Raw | None:
    """An infinite set of solutions as `x=2*@n1*π+π/6 or ...`, with @n1 any integer: one new
    integer for the whole answer."""
    families = _family_pieces(found)
    if families is None:
        return None
    counter = fresh_integer()
    merged = _merged(families)
    if len(merged) < len(families):
        # Families the device joined itself are written its own way: `x=(2·n1-1)·π/2` for
        # cos(x)=0 (emulator run 7, R7-A5), `x=n1·π` for sin(x)=0.
        return sp.Or(
            *[
                sp.Eq(variable, _family_text(offset, step, counter), evaluate=False)
                for offset, step in merged
            ]
        )
    if _symmetric_about_zero(merged):
        # Solutions that come in pairs ±a, as a cosine's do, are written about 0 and factored:
        # `x=(6·n1-1)·π/3 or x=(6·n1+1)·π/3` for cos(x)=1/2 and `x=(2·n1-1)·π` for cos(x)=-1
        # (emulator run 8, R8-A7), where sin(x)=1/2 keeps `2·n1·π+π/6`.
        return sp.Or(
            *[
                sp.Eq(
                    variable,
                    sp.factor(_nearest_offset(offset, step) + step * counter),
                    evaluate=False,
                )
                for offset, step in merged
            ]
        )
    if len(merged) == 1:
        # A lone family is written about 0, multiplied out: `x=2·n1·π-π/2` for sin(x)=-1
        # (emulator run 9, R9-A6), `x=n1·π+π/4` for tan(x)=1.
        ((offset, step),) = merged
        family = _parts_apart(sp.expand(_offset_about_zero(offset, step) + step * counter))
        return sp.Eq(variable, family, evaluate=False)
    return sp.Or(
        *[
            sp.Eq(variable, sp.expand(offset + step * counter), evaluate=False)
            for offset, step in _offsets_from_nearest(merged)
        ]
    )


def _parts_apart(raw: Raw) -> Raw:
    """A complex family's real part, then its imaginary part in one bracket:
    `ln(2)/2+(2·n1·π+π/4)·ⅈ` for ⅇ^z=1+ⅈ (emulator run 13, AC1)."""
    terms = sp.Add.make_args(raw)
    imaginary = [term for term in terms if term.has(sp.I)]
    if len(imaginary) < 2:  # noqa: PLR2004 (nothing to collect)
        return raw
    bracket = sp.Add(*(sp.expand(term / sp.I) for term in imaginary))
    if bracket.has(sp.I):
        return raw
    return sp.Add(*(t for t in terms if not t.has(sp.I)), sp.Mul(bracket, sp.I, evaluate=False))


def _offsets_from_nearest(families: list[tuple[Raw, Raw]]) -> list[tuple[Raw, Raw]]:
    """Families with one step, the offset nearest 0 moved about 0 and the others into the step
    that follows it: sin(x)=-1/2 is `x=2·n1·π-π/6 or x=2·n1·π+7·π/6`, the offsets a and π-a with
    a=arcsin(-1/2) (emulator run 10, R10-O5), and sin(x)=1/2 keeps π/6 and 5·π/6."""
    steps = {step for _, step in families}
    if len(steps) != 1:
        return families
    step = steps.pop()
    about_zero = [_offset_about_zero(offset, step) for offset, _ in families]
    if not all(offset.is_number and offset.is_extended_real for offset in about_zero):
        return families
    nearest = min(about_zero, key=lambda offset: abs(float(offset)))
    moved = [
        offset if offset is nearest else nearest + _mod_step(offset - nearest, step)
        for offset in about_zero
    ]
    return [(offset, step) for offset in moved]


def _offset_about_zero(offset: Raw, step: Raw) -> Raw:
    """A number offset moved by whole steps into (-step/2, step/2]: 3·π/2 in steps of 2·π is
    -π/2 (emulator run 9, R9-A6). An offset that is not a number is left as it is."""
    principal = _mod_step(offset, step)
    if not principal.is_number:
        return offset
    if sp.simplify(principal - step / 2).is_positive:
        principal = sp.simplify(principal - step)
    return principal


def separate_families(parts: Sequence[Raw]) -> list[Raw]:
    """Solutions `x=offset+step·n` written as the ClassPad writes them: the offset in
    [-step/2, step/2), in order of offset, and each family with an integer of its own,
    `{x=2·π·constn(1)-π/3,x=2·π·constn(2)+π/3}` (ClassPad emulator check 1, F2 and F10). Parts
    that are not such families are returned unchanged."""
    families = []
    for part in parts:
        if not isinstance(part, sp.Eq):
            return list(parts)
        integers = [s for s in part.rhs.free_symbols if _is_integer(s)]
        if len(integers) != 1:
            return list(parts)
        (integer,) = integers
        step = sp.expand(part.rhs).coeff(integer)
        offset = sp.expand(part.rhs - step * integer)
        ratio = sp.simplify(offset / step) if step != 0 else None
        # a step or offset with a parameter in it (`π/a`) cannot be put in order: as it is
        if (
            ratio is None
            or not ratio.is_Rational
            or integer in step.free_symbols
            or step.is_positive is not True
            or not offset.is_number
        ):
            return list(parts)
        offset -= sp.floor(ratio + sp.Rational(1, 2)) * step  # `π·constn(1)-π/2` (H4c)
        families.append((offset, step, integer, part.lhs))
    families.sort(key=lambda family: float(family[0]))
    written, used = [], set()
    for offset, step, integer, name in families:
        own = integer if integer not in used else fresh_integer()
        used.add(own)
        written.append(sp.Eq(name, sp.expand(offset + step * own), evaluate=False))
    return written


def integer_simplified(raw: Raw) -> Raw:
    """An expression in arbitrary integers simplified knowing they are integers, and multiplied
    out: `sin((2·n1+1/2)·π)` is 1 and `(4·n1+1)·π/2` is `2·π·n1+π/2` (ClassPad emulator check 1,
    F1c). Unchanged without one."""
    integers = {s: sp.Dummy(s.name, integer=True) for s in raw.free_symbols if _is_integer(s)}
    if not integers:
        return raw
    simplified = sp.simplify(raw.xreplace(integers))
    return sp.expand(simplified.xreplace({dummy: s for s, dummy in integers.items()}))


def _is_integer(item: Raw) -> bool:
    return item.name.startswith("@n")


def has_arbitrary_integer(raw: Raw) -> bool:
    """Whether an expression is a family, with an arbitrary integer `@n1` in it."""
    return any(_is_integer(item) for item in getattr(raw, "free_symbols", ()))


_MOST_PICKED = 1000


def kept_with(relations: Sequence[Raw], solution: Raw) -> Raw:
    """`x>0 and x=2·π·n+π/6`: conditions kept before a solution they do not decide, in that
    order (ClassPad check 2, H5b)."""
    return sp.And(*relations, solution)


def in_order_of_value[T](found: list[T]) -> list[T]:
    """Solutions `x=300`, `x=60` in order of value, `x=60`, `x=300`, when each is a number;
    otherwise as they are."""
    keys = []
    for item in found:
        raw = getattr(item, "raw", None)
        if not isinstance(raw, sp.Eq) or not raw.rhs.is_number or not raw.rhs.is_real:
            return found
        keys.append(float(raw.rhs))
    return [item for _, item in sorted(zip(keys, found, strict=True), key=lambda pair: pair[0])]


def solution_meets(solution: Raw, relations: Sequence[Raw]) -> bool | None:
    """Whether a solution `x=π/3` meets the conditions on x (None if it cannot be told)."""
    if not isinstance(solution, sp.Eq) or not solution.lhs.is_Symbol:
        return None
    held = [truth(relation.subs(solution.lhs, solution.rhs)) for relation in relations]
    if any(h is False for h in held):
        return False
    return True if all(h is True for h in held) else None


def family_values(equation: Raw, relations: Sequence[Raw]) -> list[Raw] | None:
    """The members of a family `x=offset+step·n` that meet conditions on x, `-π≤x≤π`, as
    equations in order; None if `equation` is not a family or the conditions do not bound it
    (ClassPad emulator check 1, F2b: `ans|-π≤x≤π` picks `{x=-π/3,x=π/3}`)."""
    if not isinstance(equation, sp.Eq) or not equation.lhs.is_Symbol:
        return None
    name, value = equation.lhs, equation.rhs
    integers = [s for s in value.free_symbols if _is_integer(s)]
    if len(integers) != 1:
        return None
    (integer,) = integers
    span = _integers_allowed(name, value, integer, relations)
    if span is None:
        return None
    return [sp.Eq(name, value.subs(integer, k), evaluate=False) for k in span]


def _integers_allowed(
    name: Raw, value: Raw, integer: Raw, relations: Sequence[Raw]
) -> range | None:
    """The integers n for which `name=value(n)` meets the conditions on `name`; None if the
    conditions do not bound them (or allow too many)."""
    allowed: Raw = sp.Reals
    bounded = False
    for relation in relations:
        for each in sp.And.make_args(relation):
            if name in getattr(each, "free_symbols", ()):
                allowed = allowed.intersect(sp.solveset(each.subs(name, value), integer, sp.Reals))
                bounded = True
    if allowed is sp.S.EmptySet:
        return range(0) if bounded else None
    finite = isinstance(allowed, sp.Interval) and allowed.inf.is_finite and allowed.sup.is_finite
    if not (bounded and finite):
        return None
    low = int(sp.ceiling(allowed.inf)) + (1 if allowed.left_open and allowed.inf.is_integer else 0)
    high = int(sp.floor(allowed.sup)) - (1 if allowed.right_open and allowed.sup.is_integer else 0)
    return range(low, high + 1) if high - low <= _MOST_PICKED else None


def _negative_offset(offset: Raw, step: Raw) -> Raw:
    """The offset of a family moved into (-step, 0], as TI writes `x≠(2·n1-1)·π/2` and
    `x=(4·n1-3)·π/4` (emulator run 6, R6-B2 and R6-B3)."""
    moved = _mod_step(offset, step)
    return sp.simplify(moved - step) if moved != 0 else moved


def _family_text(offset: Raw, step: Raw, counter: Raw) -> Raw:
    """`offset+step·n` with the offset in (-step, 0] and the common factor taken out:
    `(2·n1-1)·π/2`, as TI writes a family it builds itself."""
    return sp.factor(_negative_offset(offset, step) + step * counter)


def _needs_nonnegative(root: Raw) -> list[Raw]:
    """`a>=0` for each square root (or other even root) of an expression in a parameter."""
    conditions = []
    for power in root.atoms(sp.Pow):
        exponent = power.exp
        if exponent.is_Rational and exponent.q % 2 == 0 and power.base.free_symbols:
            conditions.append(sp.Ge(power.base, 0))
    return conditions


def _general_quadratic_roots(equation: Raw, variable: Raw) -> list[Raw] | None:
    """The two roots of `a·x²+b·x+c=0` with a letter in it and b not 0. The device gives them
    with no condition on b²-4·a·c (check 5, C3), though those of `x²=a` do have one. None for
    any other equation, and where b²-4·a·c is a square."""
    expression = equation.lhs - equation.rhs if isinstance(equation, sp.Eq) else equation
    if not isinstance(expression, sp.Expr) or not expression.free_symbols - {variable}:
        return None
    try:
        polynomial = sp.Poly(expression, variable)
    except sp.PolynomialError:
        return None
    if polynomial.degree() != _QUADRATIC_DEGREE:
        return None
    a, b, c = polynomial.all_coeffs()
    if b == 0 or not _needs_nonnegative(sp.sqrt(sp.factor(b**2 - 4 * a * c))):
        return None
    root = sp.sqrt(sp.expand(b**2 - 4 * a * c))
    return [
        sp.Eq(variable, value, evaluate=False)
        for value in (
            sp.factor_terms(root - b) / (2 * a),
            -sp.factor_terms(root + b) / (2 * a),
        )
    ]


def _numeric_root_objects(raw: Raw) -> Raw:
    """A root SymPy can only name (`CRootOf(x**7+...)`) as its decimal value, as TI gives it."""
    return raw.replace(lambda e: isinstance(e, sp.CRootOf), lambda e: e.evalf(15))


def _finite_part(found: Raw) -> Raw:
    """{-b/a} intersected with the reals: the answer is the finite part."""
    if isinstance(found, sp.Intersection):
        finite = [part for part in found.args if isinstance(part, sp.FiniteSet)]
        return finite[0] if finite else found
    return found


def _without_excluded(found: Raw) -> Raw:
    """Roots less the points where the equation is undefined (a zero denominator): SymPy gives
    them as a set difference, which TI does not show."""
    if not isinstance(found, sp.Complement):
        return found
    kept, excluded = (_finite_part(part) for part in found.args)
    if not isinstance(kept, sp.FiniteSet) or not isinstance(excluded, sp.FiniteSet):
        return found
    return sp.FiniteSet(*[root for root in kept.args if root not in excluded.args])


def _plausibly_real(root: Raw, *, complex_roots: bool) -> bool:
    """A root in a parameter written with ⅈ (the other two roots of a cubic) is not real."""
    return complex_roots or not (root.free_symbols and root.has(sp.I))


def _as_condition(
    found: Raw, variable: Raw, equation: Raw, *, complex_roots: bool = False
) -> Raw | None:
    """Turn a solution set into the condition TI shows, or None if it is not a finite answer."""
    found = _finite_part(_without_excluded(_finite_part(found)))
    if found == sp.S.EmptySet:
        return sp.false
    if isinstance(found, sp.FiniteSet):
        candidates = [
            _numeric_root_objects(r)
            for r in found.args
            if _plausibly_real(r, complex_roots=complex_roots)
        ]
        roots = [r for r in _sorted_roots(candidates) if _holds(equation, variable, r)]
        general = _general_quadratic_roots(equation, variable) if len(roots) == 2 else None  # noqa: PLR2004
        clauses = general or [
            sp.And(sp.Eq(variable, r, evaluate=False), *_needs_nonnegative(r)) for r in roots
        ]
        return sp.Or(*clauses) if clauses else sp.false
    if found in (sp.S.Reals, sp.S.Complexes):
        return sp.true
    family = _family(found, variable)
    if family is not None:
        return family
    if found.has(sp.ImageSet, sp.ConditionSet) or isinstance(found, sp.Intersection):
        return None
    condition = found.as_relational(variable).replace(
        lambda e: isinstance(e, sp.core.relational.Relational), lambda e: e.canonical
    )
    # Only relations joined by and/or can be shown; never SymPy's `~(Eq(...))`.
    return None if condition.has(sp.Not) else condition


def _unconditioned(found: Raw, variable: Raw) -> Raw:
    """`sin(x)=y` is solved only for |y|<=1, a condition on the parameter that TI leaves unsaid."""
    if isinstance(found, sp.ConditionSet) and variable not in found.condition.free_symbols:
        return found.args[2]
    return found


_NONZERO = sp.Float("1e-20")


def _solveset(equation: Raw, variable: Raw, domain: Raw) -> Raw:
    """`solveset`, quicker for a quotient: solve the numerator, then drop the roots where the
    denominator is 0. SymPy proves a denominator non-zero exactly, which took over a minute for
    nested radicals (`solve(√3=(1-(2·ⅇ^(-a)-2·ⅇ^(-2·a)))/(1+2·ⅇ^(-a)-2·ⅇ^(-2·a)),a)`); here a
    root is kept when the denominator is clearly non-zero (and real, over the reals) at 30
    digits. Anything less clear-cut is left to `solveset`."""
    if isinstance(equation, sp.Eq):
        numerator, denominator = sp.together(equation.lhs - equation.rhs).as_numer_denom()
        if variable in denominator.free_symbols:
            roots = sp.solveset(numerator, variable, domain)
            if isinstance(roots, sp.FiniteSet) and all(
                _clearly_nonzero(denominator.subs(variable, root), real=domain == sp.S.Reals)
                for root in roots
            ):
                return roots
    return sp.solveset(equation, variable, domain)


def _clearly_nonzero(value: Raw, *, real: bool) -> bool:
    try:
        number = complex(sp.N(value, 30))
    except TypeError, ValueError:
        return False
    if real and abs(number.imag) > 0:
        return False
    return abs(number) > _NONZERO


def solve_equation(
    equation: Raw,
    variable: Raw,
    constraints: Iterable[Raw],
    to_radians: Callable[[Raw], Raw] | None,
    *,
    complex_roots: bool,
) -> Raw | None:
    """Solve for one variable. `constraints` restrict the real answers, as `|x>0` does."""
    equation = as_equation(equation)
    if to_radians is not None:
        equation = with_trig_in_radians(equation, to_radians)
    try:
        found = _solveset(equation, variable, sp.S.Complexes if complex_roots else sp.S.Reals)
        found = _unconditioned(found, variable)
        if not complex_roots:
            for constraint in constraints:
                if constraint.free_symbols <= {variable}:
                    found = found.intersect(_constraint_set(constraint, variable))
    except NotImplementedError, ValueError, TypeError:
        return None
    condition = _as_condition(found, variable, equation, complex_roots=complex_roots)
    bounds = [c for c in constraints if variable in c.free_symbols and c.free_symbols - {variable}]
    if condition is None or not bounds or complex_roots:
        return condition
    return _within_parametric_bounds(condition, variable, bounds)


def _within_parametric_bounds(condition: Raw, variable: Raw, bounds: list[Raw]) -> Raw:
    """Keep the roots that meet bounds with a parameter, `|0<x<h/2`, taking the parameters as
    positive, as TI does: a root kept that way gets `and h>0` (emulator check 6, K4)."""
    clauses = condition.args if isinstance(condition, sp.Or) else (condition,)
    kept: list[Raw] = []
    for clause in clauses:
        parts = conjuncts(clause)
        root = next((p.rhs for p in parts if isinstance(p, sp.Eq) and p.lhs == variable), None)
        if root is None:
            kept.append(clause)
            continue
        parameters = sorted(root.free_symbols, key=str)
        positive = {p: sp.Dummy(str(p), positive=True) for p in parameters}
        held = [sp.simplify(b.subs(variable, root).subs(positive)) for b in bounds]
        if any(h == sp.false for h in held):
            continue
        if all(h == sp.true for h in held) and parameters:
            parts += [sp.Gt(p, 0) for p in parameters]
        elif not parameters:
            # A bound the root does not decide is carried into the answer: `x=2 and a>2` for
            # `solve(x^2=4,x)|0<x<a` (emulator run 8, R8-A9).
            parts += [_parameter_first(each) for h in held if h != sp.true for each in conjuncts(h)]
        kept.append(sp.And(*parts))
    return sp.Or(*kept) if kept else sp.false


def _parameter_first(relation: Raw) -> Raw:
    """`2<a` as `a>2`: the parameter on the left."""
    if isinstance(relation, sp.core.relational.Relational) and relation.lhs.is_number:
        return relation.reversed
    return relation


def conjunction(left: Raw, right: Raw) -> Raw:
    """`left and right`."""
    return sp.And(left, right)


def conjuncts(raw: Raw) -> list[Raw]:
    """The parts of `a and b and c`, or just `raw`: a system can be typed either way."""
    return list(raw.args) if isinstance(raw, sp.And) else [raw]


def linear_solve(equations: list[Raw], variables: list[Raw]) -> list[Raw] | None:
    """The values of a linear system's unknowns in order, or None if it has no solution. A system
    with infinitely many keeps the free unknowns in the answer."""
    try:
        found = sp.linsolve([as_equation(e) for e in equations], variables)
    except ValueError, NotImplementedError, sp.PolynomialError:
        return None
    if not found:
        return None
    return list(next(iter(found)))


def solve_system(equations: list[Raw], variables: list[Raw]) -> Raw | None:
    """Solve a system. One with more equations than unknowns that holds only for a value of
    another variable solves for that too, as TI does: `[2+l;r-l;-3+4·l]=[4;3;t]` in l and t
    gives `l=2 and r=5 and t=5` (emulator check 6, K6)."""
    system = [as_equation(e) for e in equations]
    try:
        solutions = sp.solve(system, variables, dict=True)
        if not solutions and len(system) > len(variables):
            others = set().union(*(e.free_symbols for e in system)) - set(variables)
            variables = sorted([*variables, *others], key=str)
            solutions = sp.solve(system, variables, dict=True)
    except NotImplementedError:
        return None
    if not solutions:
        return sp.false
    cases = [
        sp.And(
            *[
                sp.Eq(v, _numeric_root_objects(solution[v]), evaluate=False)
                for v in variables
                if v in solution
            ]
        )
        for solution in (_with_free_parameters(s, variables) for s in solutions)
    ]
    return sp.Or(*cases)


_SYSTEM_STARTS = ((0.5, 0.5), (1, 1), (1, -1), (-1, 1), (-1, -1), (2, 1), (1, 2), (0.1, 0.1))


def numeric_system(
    equations: list[Raw], variables: list[Raw], constraints: Iterable[Raw] = ()
) -> Raw | None:
    """One decimal solution of as many equations as unknowns with no exact answer, or None:
    `solve({sin(x)=y,cos(y)=x},{x,y})` (check 6). One that breaks a condition (`|x<0`) is
    passed over."""
    conditions = list(constraints)
    system = [e.lhs - e.rhs if isinstance(e, sp.Eq) else e for e in equations]
    letters = set().union(*(e.free_symbols for e in system))
    if len(system) != len(variables) or not letters <= set(variables):
        return None
    for pair in _SYSTEM_STARTS:
        start = [pair[n % 2] for n in range(len(variables))]
        try:
            found = sp.nsolve(system, variables, start)
        except ValueError, ZeroDivisionError, NotImplementedError, TypeError:
            continue
        if not all(value.is_real for value in found):
            continue
        at = dict(zip(variables, found, strict=True))
        if not any(condition.subs(at) == sp.false for condition in conditions):
            return sp.And(
                *[sp.Eq(v, x, evaluate=False) for v, x in zip(variables, found, strict=True)]
            )
    return None


def within(condition: Raw, constraints: Iterable[Raw]) -> Raw:
    """A system's solutions without those that break a condition: `|x<0` leaves x=-2 of x=-2
    or x=2. One that cannot be decided (`x=√(a)`) stays."""
    limits = list(constraints)

    def kept(solution: Raw) -> bool:
        parts = solution.args if isinstance(solution, sp.And) else (solution,)
        at = {part.lhs: part.rhs for part in parts if isinstance(part, sp.Eq)}
        try:
            return not any(limit.subs(at) == sp.false for limit in limits)
        except TypeError:  # a complex number is neither more nor less
            return False

    solutions = condition.args if isinstance(condition, sp.Or) else (condition,)
    staying = [solution for solution in solutions if kept(solution)]
    return condition if len(staying) == len(solutions) else sp.Or(*staying)


def _with_free_parameters(solution: dict[Raw, Raw], variables: list[Raw]) -> dict[Raw, Raw]:
    """An unknown the system leaves free is named `c1`, `c2`, ... and the others are given in
    terms of it, as TI does: `x=-(3·c1-1) and y=2·(c1+1)/3 and z=c1` (decision 0034, item 4).
    The numbers run on through the Problem (emulator run 6, R6-B3)."""
    free = [v for v in variables if v not in solution]
    if not free:
        return solution
    names = {v: fresh_constant() for v in free}
    named = {v: sp.factor(value.xreplace(names)) for v, value in solution.items()}
    return named | names


def roots_of(
    expression: Raw, variable: Raw, to_radians: Callable[[Raw], Raw] | None, *, complex_roots: bool
) -> list[Raw] | None:
    """The zeros of an expression as a sorted list, or None if they are not a finite set."""
    found = solve_equation(expression, variable, [], to_radians, complex_roots=complex_roots)
    if found is None:
        return None
    if found == sp.false:
        return []
    clauses = found.args if isinstance(found, sp.Or) else (found,)
    if not all(isinstance(clause, sp.Eq) for clause in clauses):
        return None
    return _sorted_roots(clause.rhs for clause in clauses)


def polynomial_roots(expression: Raw, variable: Raw) -> list[Raw] | None:
    """The real roots of a polynomial, repeated by multiplicity, in increasing order."""
    found = sp.roots(sp.Poly(expression, variable), filter="R")
    roots: list[Raw] = []
    for root, multiplicity in found.items():
        roots.extend([root] * multiplicity)
    return _sorted_roots(roots)


def polynomial_value(coefficients: list[Raw], point: Raw) -> Raw:
    """Horner's rule, with the highest power's coefficient first as `polyEval` has it."""
    total: Raw = sp.Integer(0)
    for coefficient in coefficients:
        total = total * point + coefficient
    return total


# Calculus


def substitute(raw: Raw, variable: Raw, value: Raw) -> Raw:
    return raw.subs(variable, value)


def has_circular_measure(raw: Raw) -> bool:
    """Whether a value has π or an inverse trigonometric function in it, for arcLen."""
    return raw.has(sp.pi, sp.asin, sp.acos, sp.atan)


def _polynomial_denominator(raw: Raw) -> Raw:
    """The factors of a term's denominator that are powers of a polynomial in its variables,
    whole or fractional: `(x+1)/(x-1)²` has `(x-1)²` and `1/√(t²+k)` has `√(t²+k)`, while
    `x·ⅇ^(-x)` has none (1)."""
    _, denominator = sp.fraction(raw)
    symbols = raw.free_symbols
    kept = []
    for factor in sp.Mul.make_args(denominator):
        base, _ = factor.as_base_exp()
        if symbols and base.free_symbols and base.is_polynomial(*symbols):
            kept.append(factor)
    return sp.Mul(*kept)


def _is_monomial(raw: Raw) -> bool:
    """A product of powers of variables, such as `x³`, with no sum in it."""
    return all(factor.as_base_exp()[0].is_Symbol for factor in sp.Mul.make_args(raw))


def widens_domain(raw: Raw) -> bool:
    """Whether putting `raw` over one denominator cancels a factor in a variable, which is when
    the device warns that the result's domain may be larger than the input's. The device appears
    to combine fractions over the product of their denominators: `d/dx((x+1)/(x-1))`, which is
    `1/(x-1)-(x+1)/(x-1)²`, cancels `x-1` over `(x-1)³`, and `d/dx(t/√(t²+k))` cancels
    `√(t²+k)`; `d/dx(ln(x²-1))`, `d/dx(x·ⅇ^(-x))` and `d/dx(√(x²+1))` cancel nothing and show no
    warning. Terms over powers of a variable alone are not combined (the device leaves
    `-1/x²-2/x³` a sum), so they cancel nothing (emulator check 6, runs 5 to 8)."""
    if not isinstance(raw, sp.Expr) or not raw.free_symbols:
        return False
    denominators = [_polynomial_denominator(term) for term in sp.Add.make_args(raw)]
    product = sp.Mul(*denominators)
    if not product.free_symbols or all(_is_monomial(d) for d in denominators):
        return False
    try:
        reduced = _polynomial_denominator(sp.cancel(sp.together(raw)))
        left = sp.fraction(sp.cancel(sp.powsimp(product / reduced)))[0]
    except sp.PolynomialError:
        return False
    return bool(left.free_symbols)


class _Tangent(sp.Function):
    """`tan(u)` while a derivative is taken: its derivative is `u'/(cos(u))²`, as the device
    writes it, not SymPy's `u'·(tan(u)²+1)`."""

    def fdiff(self, argindex: int = 1) -> Raw:
        return sp.cos(self.args[0]) ** -2


def _tangent_derivative(expression: Raw, variable: Raw, order: int) -> Raw:
    """The derivative with `tan(u)` held as `_Tangent(u)`, so that `d/dx(tan(u))` is
    `u'/(cos(u))²`."""
    current = expression.replace(  # a constant's tan, `tan(2)`, stays tan (batch review)
        lambda part: isinstance(part, sp.tan) and part.args[0].has(variable),
        lambda part: _Tangent(part.args[0]),
    )
    for _ in range(order):
        current = sp.diff(current, variable)
    return current


def _tangent_term_warns(term: Raw) -> bool:
    """One term of a derivative taken with `_Tangent`: it warns when it is a number over
    `(cos(u))²` (the derivative of tan(u) itself, simplified by sin²+cos²=1) or when a `tan(u)`
    meets a `cos(u)`, which it cancels (`cos(x)·tan(x)` is `sin(x)`)."""
    factors = sp.Mul.make_args(term)
    cosines = {
        f.as_base_exp()[0].args[0]: f.as_base_exp()[1]
        for f in factors
        if isinstance(f.as_base_exp()[0], sp.cos)
    }
    others = [f for f in factors if f.free_symbols and not isinstance(f.as_base_exp()[0], sp.cos)]
    if not others and len(cosines) == 1 and next(iter(cosines.values())) == -2:  # noqa: PLR2004
        return True
    tangents = {
        f.as_base_exp()[0].args[0] for f in factors if isinstance(f.as_base_exp()[0], _Tangent)
    }
    return any(cosines.get(u, 0) > 0 for u in tangents)


def derivative_widens_domain(expression: Raw, variable: Raw, order: int) -> bool:
    """Whether the derivative, as the product and quotient rules give it, cancels a factor when
    it is put over one denominator (`widens_domain`). With tan in it, the rule found to fit the
    device is `_tangent_term_warns` on each term: `d/dx(tan(x))`, `d/dx(tan(2·x))` and
    `d/dx(sin(x)·tan(x))` warn, `d/dx(x·tan(x))` and `d/dx((tan(x))²)` do not (emulator run 8,
    R8-A3; run 9, R9-A2; run 10, R10-O2). A higher derivative warns if any step does."""
    current = expression
    for _ in range(order):
        try:
            if current.has(sp.tan):
                held = _tangent_derivative(current, variable, 1)
                if any(_tangent_term_warns(term) for term in sp.Add.make_args(held)):
                    return True
                derived = held.replace(_Tangent, sp.tan)
            else:
                derived = sp.diff(current, variable)
        except ValueError, TypeError:
            return False
        if derived.has(sp.Derivative, AppliedUndef, sp.Piecewise) or isinstance(derived, Boolean):
            return False
        if not derived.has(sp.tan) and not current.has(sp.tan) and widens_domain(derived):
            return True
        current = derived
    return False


def division_widens_domain(left: Raw, right: Raw) -> bool:
    """Whether `left/right` loses points where it is undefined: a factor in a variable that the
    top and bottom share (`x/x` is 1, `(x²+x)/x` is x+1; emulator run 8, R8-A2), or a divisor
    with a polynomial denominator of its own (`1/f1(x)` where f1(x) is `3·x/(x³+x+2)`, whose
    denominator goes on top; run 8, R8-FU-2)."""
    if not (isinstance(left, sp.Expr) and isinstance(right, sp.Expr)) or not right.free_symbols:
        return False
    top, bottom = sp.fraction(left)
    divisor_top, divisor_bottom = sp.fraction(right)
    if _polynomial_denominator(right).free_symbols:
        return True
    return _share_a_factor(top * divisor_bottom, bottom * divisor_top)


def _share_a_factor(top: Raw, bottom: Raw) -> bool:
    if not (top.free_symbols and bottom.free_symbols):
        return False

    def bases(raw: Raw) -> set[Raw]:
        found = set()
        for factor in sp.Mul.make_args(raw):
            base, exponent = factor.as_base_exp()
            if base.free_symbols and exponent.is_Integer and exponent > 0:
                found.add(base)
        return found

    if bases(top) & bases(bottom):
        return True
    symbols = top.free_symbols | bottom.free_symbols
    if not (top.is_polynomial(*symbols) and bottom.is_polynomial(*symbols)):
        return False
    try:
        return bool(sp.gcd(top, bottom).free_symbols)
    except sp.PolynomialError:
        return False


def has_polynomial_denominator(equation: Raw, unknowns: Sequence[Raw]) -> bool:
    """Whether an equation has an unknown in a polynomial denominator. The device clears such
    denominators to solve it and warns that the domain may be larger: `solve(1/f1(x)=0,x)` and
    `solve(1/20=(100+2·t)/(3000+20·t),t)` warn, an exponential quotient does not (emulator check
    6, K4 and K7; run 8, R8-A1). A denominator that is a power of the unknown alone is not
    counted, whatever is over it: `solve(1/x=2,x)` and `solve((x+1)/x=2,x)` show no warning, and
    `solve(1/(x-1)=2,x)` does (run 9, R9-A1; run 10, R10-O1)."""
    wanted = set(unknowns)
    sides = equation.args if isinstance(equation, sp.core.relational.Relational) else (equation,)
    for side in sides:
        if not isinstance(side, sp.Expr):
            continue
        for term in sp.Add.make_args(side):
            for part in sp.preorder_traversal(term):
                if isinstance(part, sp.Pow) and part.exp.is_negative:
                    base = part.base
                    if _is_monomial(base):
                        continue
                    if base.free_symbols & wanted and base.is_polynomial(*base.free_symbols):
                        return True
    return False


def is_simple_constraint(raw: Raw) -> bool:
    """A condition the device uses as it is: a variable compared with a constant, or a chain or
    conjunction of those (`0<x<5`). `x<h/2` is not (emulator run 7, R7-A1d)."""
    if isinstance(raw, sp.And):
        return all(is_simple_constraint(part) for part in raw.args)
    if not isinstance(raw, sp.core.relational.Relational):
        return True
    sides = (raw.lhs, raw.rhs)
    return (
        any(isinstance(side, sp.Symbol) for side in sides)
        and sum(bool(side.free_symbols) for side in sides) == 1
    )


def cancel_quotient(raw: Raw) -> Raw | None:
    """A typed quotient of polynomials with a common factor, cancelled: `(x²-1)/(x-1)` is `x+1`
    (emulator run 5, H9h); None if there is nothing to cancel."""
    if not isinstance(raw, sp.Mul | sp.Pow):
        return None
    symbols = raw.free_symbols
    numerator, denominator = sp.fraction(raw)
    if not (symbols and denominator.free_symbols):
        return None
    if not (numerator.is_polynomial(*symbols) and denominator.is_polynomial(*symbols)):
        return None
    if not sp.gcd(numerator, denominator).free_symbols:
        return None
    return sp.cancel(raw)


def differentiate(expression: Raw, variable: Raw, order: int) -> Raw:
    """A derivative in TI's simplified form: a polynomial expanded (`12·x²-300·x+1250`), and a
    sum of quotients over one denominator with common factors cancelled (`1/(x+1)`,
    `k/(t²+k)^(3/2)`, `-6·(x³-1)/(x³+a·x+2)²`; emulator check 6, K4, K5 and K7)."""
    if any(tangent.args[0].has(variable) for tangent in expression.atoms(sp.tan)):
        held = _tangent_derivative(expression, variable, order)
        if held.has(sp.Derivative, AppliedUndef, sp.Piecewise) or isinstance(held, Boolean):
            return held.replace(_Tangent, sp.tan)
        return _over_cosine(held.replace(_Tangent, lambda u: sp.sin(u) / sp.cos(u)))
    derived = sp.diff(expression, variable, order)
    if derived.has(sp.Derivative, AppliedUndef, sp.Piecewise) or isinstance(derived, Boolean):
        return derived
    return _tidy_derivative(derived)


def _over_cosine(raw: Raw) -> Raw:
    """A derivative of something with tan in it, with `tan(u)` written `sin(u)/cos(u)` and put
    over one denominator, the numerator's common factor taken out: `d/dx(x·tan(x))` is
    `(sin(x)·cos(x)+x)/(cos(x))²`, `d/dx(sin(x)·tan(x))` is `sin(x)·((cos(x))²+1)/(cos(x))²`
    and `d/dx((tan(x))²)` is `2·sin(x)/(cos(x))³` (emulator run 9, R9-A2; run 10, R10-O2)."""
    numerator, denominator = sp.fraction(sp.together(raw))
    return sp.factor_terms(numerator) / denominator


def _is_power_sum(raw: Raw) -> bool:
    """A sum of numbers over powers of variables, `-1/x²-2/x³`, which the device leaves a sum
    (emulator run 8, R8-A3)."""
    terms = sp.Add.make_args(raw)
    if len(terms) < 2:  # noqa: PLR2004 (one term is not a sum)
        return False
    for term in terms:
        numerator, denominator = sp.fraction(term)
        if not numerator.is_number or not _is_monomial(denominator):
            return False
    return True


def _tidy_derivative(derived: Raw) -> Raw:
    symbols = derived.free_symbols
    if _is_power_sum(derived):
        return derived
    if symbols and derived.is_polynomial(*symbols):
        # Multiplied out when that is no longer: the product rule's sum of products is, but
        # `6·x·(x²+1)²` stays.
        expanded = sp.expand(derived)
        return expanded if sp.count_ops(expanded) <= sp.count_ops(derived) else derived
    numerator, denominator = sp.fraction(sp.together(derived))
    if denominator == 1 or denominator.has(sp.exp) or not denominator.free_symbols:
        return _exponential_out(derived)
    if denominator.is_polynomial(*symbols) and numerator.is_polynomial(*symbols):
        quotient = sp.factor(numerator) / sp.factor(denominator)
        numerator, denominator = sp.fraction(quotient)
    numerator = sp.expand(numerator)
    # A negative leading coefficient comes out: `-6·(x³-1)`, not `6·(1-x³)`.
    sign = -1 if _leading_term(numerator).could_extract_minus_sign() else 1
    tidy = sign * sp.factor_terms(sign * numerator) / denominator
    return tidy if sp.count_ops(tidy) <= sp.count_ops(derived) else derived


def _exponential_out(derived: Raw) -> Raw:
    """A sum whose terms all have the same exponential with it taken out: `(1-x)·ⅇ^(-x)`, not
    `-x·ⅇ^(-x)+ⅇ^(-x)` (emulator run 6, R6-B4). Different exponentials stay apart:
    `2·ⅇ^(-a)-2·ⅇ^(-2·a)` (run 5, K4 4.1 #9)."""
    if not isinstance(derived, sp.Add):
        return derived
    shared = {
        tuple(f for f in sp.Mul.make_args(term) if isinstance(f, sp.exp))
        for term in sp.Add.make_args(derived)
    }
    if len(shared) != 1 or len(next(iter(shared))) != 1:
        return derived
    taken = sp.factor_terms(derived, sign=False)
    if not (isinstance(taken, sp.Mul) and any(isinstance(f, sp.exp) for f in taken.args)):
        return derived
    return taken if sp.count_ops(taken) <= sp.count_ops(derived) else derived


def _leading_term(raw: Raw) -> Raw:
    """The term of highest total degree (of a polynomial), else the first term."""
    terms = sp.Add.make_args(raw)
    if raw.free_symbols and raw.is_polynomial(*raw.free_symbols):
        return max(terms, key=lambda term: sp.Poly(term, *raw.free_symbols).total_degree())
    return terms[0]


def sum_factored_out(raw: Raw, argument: Raw) -> Raw:
    """A polynomial with a sum `argument` as a factor, written with it taken out: x²-3·x at
    x+h is `(x+h)·(x+h-3)` (tutorials check, T10). Anything else is returned as it is."""
    if not (isinstance(argument, sp.Add) and argument.free_symbols and isinstance(raw, sp.Expr)):
        return raw
    if raw.has(sp.Float) or argument.has(sp.Float):
        return raw  # `cancel` leaves `1.·h` in a decimal quotient (review)
    symbols = raw.free_symbols | argument.free_symbols
    if not (raw.is_polynomial(*symbols) and argument.is_polynomial(*symbols)):
        return raw
    quotient = sp.expand(sp.cancel(raw / argument))
    if quotient.is_number or not quotient.is_polynomial(*symbols):
        return raw
    if sp.cancel(quotient / argument).is_polynomial(*symbols):
        return raw  # a power of the sum, `3·(a+1)²`, is kept as it is
    # the argument factored too: f(f(y)) is `y·(y-3)·(y²-3·y-3)` (emulator run 11, U1)
    return sp.factor(argument) * quotient


def tidy_substitution(raw: Raw) -> Raw:
    """A result with values put in, multiplied out when that is shorter: `v(x)|x=...` gives
    `h³·√3/9`, not a product of brackets (emulator check 6, K4). `(x+1)^2` stays as it is."""
    if isinstance(raw, Boolean) or not raw.free_symbols or raw.has(AppliedUndef):
        return raw
    expanded = sp.expand(raw)
    return expanded if sp.count_ops(expanded) < sp.count_ops(raw) else raw


def _inverse_hyperbolics_as_logs(raw: Raw) -> Raw:
    """TI writes `ln(2+√(5))`, where SymPy writes `asinh(2)`."""
    return raw.replace(
        lambda e: isinstance(e, sp.asinh), lambda e: sp.log(e.args[0] + sp.sqrt(e.args[0] ** 2 + 1))
    )


def _logs_of_absolute_values(raw: Raw) -> Raw:
    """An antiderivative such as `ln(x)` is written `ln(abs(x))` unless the argument is positive."""
    return raw.replace(
        lambda e: isinstance(e, sp.log) and not e.args[0].is_positive,
        lambda e: sp.log(sp.Abs(e.args[0])),
    )


def _without_abs(expression: Raw, variable: Raw, lower: Raw, upper: Raw) -> Raw | None:
    """Integrate across the points where an `abs(...)` changes sign, one piece at a time."""
    bars = expression.atoms(sp.Abs)
    breaks = {lower, upper}
    for bar in bars:
        found = sp.solveset(bar.args[0], variable, sp.Interval(lower, upper))
        if not isinstance(found, sp.FiniteSet):
            return None
        breaks.update(found)
    points = sorted(breaks, key=lambda point: float(point.evalf()))
    total: Raw = sp.Integer(0)
    for start, end in pairwise(points):
        middle = (start + end) / 2
        signs = {bar: sp.sign(bar.args[0].subs(variable, middle)) * bar.args[0] for bar in bars}
        total += sp.integrate(expression.xreplace(signs), (variable, start, end))
    return total


def _generic_case(result: Raw, variable: Raw) -> Raw:
    """TI integrates with the parameters taken as generic: `∫sin(a·x)dx` is `-cos(a·x)/a`, where
    SymPy adds the special case a=0. A piecewise part whose conditions are only on parameters
    becomes its first piece; one that depends on the variable (from the integrand) stays."""

    def parametric(node: Raw) -> bool:
        return isinstance(node, sp.Piecewise) and all(
            condition is sp.true or variable not in condition.free_symbols
            for _, condition in node.args
        )

    return result.replace(parametric, lambda node: node.args[0][0])


# Functions an exact definite integral may show; anything else (Si, erf, ...) gives a decimal.
_ELEMENTARY = (
    sp.exp,
    sp.log,
    sp.sin,
    sp.cos,
    sp.tan,
    sp.asin,
    sp.acos,
    sp.atan,
    sp.sinh,
    sp.cosh,
    sp.tanh,
    sp.asinh,
    sp.Abs,
)
# An exact value with more operations than this, once its logarithms of numbers are combined,
# is shown as a decimal. TI gives `∫₀² π·f1(x)²dx` (f1 = 3x/(x³+x+2)) as 2.2880103 (emulator
# check 6, K7) but keeps `∫₀² 1/(x³+x+2)dx` as two `tan⁻¹` terms and `ln(9/2)/8` (run 6, R6-B5):
# 34 and 20 operations.
_LONGEST_EXACT_INTEGRAL = 25


def _combined_logs(result: Raw) -> Raw:
    """A sum's logarithms of numbers as one: `ln(3)/4-ln(2)/8` is `ln(9/2)/8`."""
    terms = sp.Add.make_args(sp.expand(sp.expand_log(result, force=True)))
    logs: list[tuple[Raw, Raw]] = []
    rest: list[Raw] = []
    for term in terms:
        coefficient, factor = term.as_coeff_Mul()
        if isinstance(factor, sp.log) and factor.args[0].is_Rational and coefficient.is_Rational:
            logs.append((coefficient, factor.args[0]))
        else:
            rest.append(term)
    if len(logs) < 2:  # noqa: PLR2004 (one logarithm is already combined)
        return result
    denominator = sp.ilcm(*[coefficient.q for coefficient, _ in logs])
    argument = sp.Mul(*[number ** (coefficient * denominator) for coefficient, number in logs])
    return sp.Add(*rest, sp.log(argument) / denominator)


def _wants_decimal(result: Raw, expression: Raw, variable: Raw, bounds: tuple[Raw, Raw]) -> bool:
    """Whether a definite integral between numbers is better given as a decimal."""
    if expression.free_symbols - {variable} or not all(bound.is_number for bound in bounds):
        return False
    if result.has(sp.Integral):
        return True
    functions = {type(node) for node in result.atoms(sp.Function)}
    if any(not issubclass(kind, _ELEMENTARY) for kind in functions):
        return True
    return sp.count_ops(result) > _LONGEST_EXACT_INTEGRAL


def integrate(expression: Raw, variable: Raw, lower: Raw | None, upper: Raw | None) -> Raw | None:
    """An antiderivative (no constant) or a definite integral; None if SymPy cannot do it.

    A definite integral between numbers with no usable closed form is a decimal, as TI gives
    `∫₀^π 5·√(5-4·cos(3·t/2))dt` as 36.607844 and `∫₁² sin(x)/x dx` as 0.65932991.
    """
    if lower is None or upper is None:
        result = sp.integrate(expression, variable)
    else:
        result = sp.integrate(expression, (variable, lower, upper))
        if result.has(sp.Integral) and expression.has(sp.Abs):
            result = _without_abs(expression, variable, lower, upper) or result
        if not result.has(sp.Integral):
            result = _combined_logs(result)
        if _wants_decimal(result, expression, variable, (lower, upper)):
            return numerical_integral(expression, variable, lower, upper)
    if result.has(sp.Integral):
        return None
    if not expression.has(sp.Piecewise, sp.Abs, sp.sign, sp.Heaviside, sp.floor, sp.ceiling):
        result = _generic_case(result, variable)
    result = _inverse_hyperbolics_as_logs(result)
    return result if lower is not None else _logs_of_absolute_values(result)


def series_total(
    expression: Raw, variable: Raw, lower: Raw, upper: Raw, *, product: bool
) -> Raw | None:
    """`sumSeq` or `prodSeq`; None if SymPy has no closed form."""
    bounds = (variable, lower, upper)
    result = sp.product(expression, bounds) if product else sp.summation(expression, bounds)
    return None if result.has(sp.Sum, sp.Product) else result


def limit(expression: Raw, variable: Raw, point: Raw, direction: int | None) -> Raw | None:
    """A limit; `direction` is 1 from the right, -1 from the left and None for both sides."""
    side = "+-" if direction is None else "+" if direction > 0 else "-"
    try:
        result = sp.limit(expression, variable, point, side)
    except ValueError:  # the one-sided limits differ, as for sign(x) at 0: TI gives undef
        return sp.nan
    if result.has(sp.AccumBounds):  # it oscillates, as sin(x) at ∞ does: TI gives undef
        return sp.nan
    return None if result.has(sp.Limit) else result


def taylor(expression: Raw, variable: Raw, order: int, point: Raw) -> Raw:
    return sp.series(expression, variable, point, order + 1).removeO()


def tangent_line(expression: Raw, variable: Raw, point: Raw) -> Raw:
    slope = sp.diff(expression, variable).subs(variable, point)
    return sp.expand(expression.subs(variable, point) + slope * (variable - point))


def normal_line(expression: Raw, variable: Raw, point: Raw) -> Raw:
    slope = sp.diff(expression, variable).subs(variable, point)
    return sp.expand(expression.subs(variable, point) - (variable - point) / slope)


def implicit_derivative(equation: Raw, variable: Raw, dependent: Raw) -> Raw:
    """dy/dx of an equation in x and y."""
    expression = equation.lhs - equation.rhs if isinstance(equation, sp.Eq) else equation
    return sp.idiff(expression, dependent, variable)


def _interval_condition(piece: Raw, variable: Raw) -> Raw:
    """`a<x<b` for an interval, with ∞ written as TI writes it: `-∞<x<∞`, `-∞<x<-1`."""
    low = (sp.Le if not piece.left_open else sp.Lt)(piece.start, variable, evaluate=False)
    high = (sp.Le if not piece.right_open else sp.Lt)(variable, piece.end, evaluate=False)
    return sp.And(low, high)


def _punctured(pieces: list[Raw]) -> list[Raw] | None:
    """The points left out if open intervals cover the real line but for them (`1/x`)."""
    ordered = sorted(pieces, key=lambda piece: float(piece.start.evalf()))
    if ordered[0].start != -sp.oo or ordered[-1].end != sp.oo:
        return None
    if not all(isinstance(piece, sp.Interval) for piece in ordered):
        return None
    points = []
    for left, right in pairwise(ordered):
        if left.end != right.start or not (left.right_open and right.left_open):
            return None
        points.append(left.end)
    return points


def domain_of(expression: Raw, variable: Raw) -> Raw | None:
    """`domain(expr, x)`: where the real expression is defined, as a condition on `x`;
    None if SymPy cannot tell."""
    try:
        found = sp.calculus.util.continuous_domain(expression, variable, sp.S.Reals)
    except NotImplementedError, ValueError, TypeError:
        return None
    if found == sp.S.EmptySet:
        return sp.false
    if isinstance(found, sp.Complement) and found.args[0] == sp.S.Reals:
        return _periodic_gaps(found.args[1], variable)
    pieces = list(found.args) if isinstance(found, sp.Union) else [found]
    if not all(isinstance(piece, sp.Interval) for piece in pieces):
        return None
    points = _punctured(pieces) if len(pieces) > 1 else None
    if points:
        return sp.And(*[sp.Ne(variable, point, evaluate=False) for point in points])
    conditions = [_interval_condition(piece, variable) for piece in pieces]
    return conditions[0] if len(conditions) == 1 else sp.Or(*conditions)


def _periodic_gaps(excluded: Raw, variable: Raw) -> Raw | None:
    """The reals less families of points as `x≠(2·n1-1)·π/2` (emulator run 6, R6-B2)."""
    families = _family_pieces(excluded)
    if families is None:
        return None
    counter = fresh_integer()
    return sp.And(
        *[
            sp.Ne(variable, _family_text(offset, step, counter), evaluate=False)
            for offset, step in _merged(families)
        ]
    )


def euler_table(
    slope: Callable[[Raw, Raw], Raw],
    span: tuple[Raw, Raw],
    initial: Raw,
    step: Raw,
    substeps: int,
) -> list[list[Raw]]:
    """Euler's method for y'=slope(t,y) over t in `span`: the rows of t and y values."""
    start, end = span
    times, values = [sp.Float(start, 15)], [sp.Float(initial, 15)]
    count = int(sp.floor((end - start) / step + sp.Rational(1, 10**9)))
    small = sp.Float(step, 15) / substeps
    t, y = times[0], values[0]
    for _ in range(count):
        for _ in range(substeps):
            y = sp.Float(y + small * slope(t, y), 15)
            t = sp.Float(t + small, 15)
        times.append(t)
        values.append(y)
    return [times, values]


def pieces_integrated(pieces: Raw, variable: Raw, lower: Raw, upper: Raw) -> Raw:
    """A definite integral of a function in pieces, as a decimal where its ends are numbers."""
    exact = integrate(pieces, variable, lower, upper)
    return numerical_integral(pieces, variable, lower, upper) if exact is None else sp.N(exact)


def numerical_integral(expression: Raw, variable: Raw, lower: Raw, upper: Raw) -> Raw:
    return sp.Integral(expression, (variable, lower, upper)).evalf()


# The search for real roots when there is no exact answer: samples over [-_SEARCH_SPAN, ...].
_SEARCH_SPAN = 100.0
_SEARCH_SAMPLES = 20000
_BISECTIONS = 100
# A refined point is a root if the expression is this small there (relative to its size).
_ROOT_RESIDUAL = 1e-9


def _bisected(function: Callable[[float], float], low: float, high: float) -> float:
    below = function(low) < 0
    for _ in range(_BISECTIONS):
        middle = (low + high) / 2
        if (function(middle) < 0) == below:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def numeric_solutions(equation: Raw, variable: Raw) -> Raw | None:
    """Real roots found by a bounded numeric search, for an equation in one unknown that has no
    exact answer: `x=-0.750403` for `ⅇ^(-2x)-2ⅇ^(-x)+1=x+2`. None if there is none to find."""
    if not isinstance(equation, sp.Eq):
        return None
    difference = equation.lhs - equation.rhs
    if difference.free_symbols != {variable} or difference.atoms(AppliedUndef):
        return None
    function = sp.lambdify(variable, difference, "math")

    def sample(point: float) -> float | None:
        try:
            value = float(function(point))
        except ValueError, ZeroDivisionError, OverflowError, TypeError:
            return None
        return value if math.isfinite(value) else None

    step = 2 * _SEARCH_SPAN / _SEARCH_SAMPLES
    points = [-_SEARCH_SPAN + k * step for k in range(_SEARCH_SAMPLES + 1)]
    roots: list[float] = []
    for left, right in pairwise(points):
        low, high = sample(left), sample(right)
        if low is None or high is None or (low < 0) == (high < 0):
            continue
        root = _bisected(lambda p: sample(p) or 0.0, left, right)
        residual = sample(root)
        scale = max(abs(low), abs(high), 1.0)
        if residual is not None and abs(residual) <= _ROOT_RESIDUAL * scale:
            roots.append(root)
    if not roots:
        return None
    clauses = [sp.Eq(variable, sp.Float(root, 15), evaluate=False) for root in roots]
    return sp.Or(*clauses)


_GUESSES = (0, 1, -1, 2, -2, 10, -10)  # from 0: `nSolve(x^3-x=0,x)` is 0. (check 6)


_ROUNDING = 1e-10


def numerical_root(equation: Raw, variable: Raw, guess: Raw | None) -> Raw | None:
    expression = equation.lhs - equation.rhs if isinstance(equation, sp.Eq) else equation
    for start in (guess,) if guess is not None else _GUESSES:
        try:
            real, imaginary = sp.nsolve(expression, variable, start).as_real_imag()
        except ValueError, ZeroDivisionError, NotImplementedError, TypeError:
            continue
        if not (real.is_finite and imaginary.is_finite):  # `x*ln(x)` from 0 is not a number
            continue
        # the search can pass through complex numbers (`√(x)` from a negative x): a trace of
        # one left at the end is rounding, more than that is not a real root
        if abs(imaginary) <= _ROUNDING * max(1, abs(real)):
            return sp.Float(real)
    return None


_TRIG = (sp.sin, sp.cos, sp.tan, sp.sec, sp.csc, sp.cot)
# Samples per period for the numeric search of a periodic function's extremum.
_PERIOD_SAMPLES = 2000
# Extrema whose values agree this closely are the same extremum, repeated.
_SAME_EXTREMUM = 1e-9


def _period(expression: Raw, variable: Raw) -> Raw | None:
    """The period of a trigonometric expression in `variable`, or None if it is not periodic."""
    if not expression.has(*_TRIG):
        return None
    try:
        # Decimals as fractions, so that `cos(0.5·x)` has a period too.
        period = sp.periodicity(sp.nsimplify(expression, rational=True), variable)
    except NotImplementedError, ValueError, TypeError:
        return None
    return period if period is not None and period.is_positive else None


def _refined(slope: Callable[[float], float], low: float, high: float) -> float:
    """A zero of `slope` between two points where it changes sign, by bisection."""
    for _ in range(80):
        middle = (low + high) / 2
        if (slope(low) <= 0) == (slope(middle) <= 0):
            low = middle
        else:
            high = middle
    return (low + high) / 2


def _periodic_extremum(expression: Raw, variable: Raw, period: Raw, *, maximum: bool) -> Raw | None:
    """The extremum of a periodic function by a bounded numeric search over one period each
    side of 0: the best value, at the point nearest 0 where it is reached (TI gives
    `fMin(sin(x/2)+cos(2·x),x)` as `x=-1.65576`). It always returns, unlike solving f'=0."""
    sign = -1.0 if maximum else 1.0
    value = sp.lambdify(variable, sign * expression, "math")
    slope = sp.lambdify(variable, sign * sp.diff(expression, variable), "math")
    span = float(period)
    count = 2 * _PERIOD_SAMPLES
    points = [-span + 2 * span * k / count for k in range(count + 1)]
    found: list[tuple[float, float]] = []
    for left, right in pairwise(points):
        try:
            if slope(left) < 0 <= slope(right):
                where = _refined(slope, left, right)
                found.append((value(where), where))
        except ValueError, ZeroDivisionError, OverflowError:
            continue
    if not found:
        return None
    best = min(height for height, _ in found)
    nearest = min((where for height, where in found if height - best <= _SAME_EXTREMUM), key=abs)
    return sp.Eq(variable, sp.Float(nearest, 15), evaluate=False)


_FREQUENCY_RATIO = 3


def _close_frequencies(expression: Raw, variable: Raw) -> bool:
    """Whether solving f'=0 exactly is quick: the trig arguments are rational multiples of x
    within a ratio of 3. Further apart, SymPy isolates the complex roots of a polynomial of
    degree 8 or more, which took minutes for `sin(x/2)+cos(2·x)` (a ratio of 4), and TI gives
    a decimal there anyway (run 5 K4)."""
    rates: set[Raw] = set()
    for call in expression.atoms(sp.sin, sp.cos, sp.tan):
        rate = sp.diff(call.args[0], variable)
        if rate == 0:
            continue
        if not rate.is_Rational:
            return False
        rates.add(abs(rate))
    return not rates or max(rates) / min(rates) <= _FREQUENCY_RATIO


def _critical_family(expression: Raw, variable: Raw) -> tuple[Raw, Raw, Raw] | None:
    """Where f'=0, as one family `start+step·n` with its start in (-step, 0], and how much f
    falls from one member to the next; None unless f repeats every two steps."""
    if not _close_frequencies(expression, variable):
        return None
    try:
        critical = sp.solveset(sp.diff(expression, variable), variable, sp.S.Reals)
        families = _family_pieces(critical)
        merged = _merged(families) if families is not None else []
        if len(merged) != 1:
            return None
        offset, step = merged[0]
        start = _negative_offset(offset, step)
        repeats = sp.simplify(expression.subs(variable, variable + 2 * step) - expression) == 0
        here = sp.simplify(expression.subs(variable, start))
        difference = sp.simplify(here - expression.subs(variable, start + step))
    except NotImplementedError, ValueError, TypeError:
        return None
    return (start, step, difference) if repeats and difference.is_number else None


def _extremum_family(expression: Raw, variable: Raw, *, maximum: bool) -> Raw | None:
    """The extrema of a periodic function as a family, when f'=0 solves exactly as one:
    `fMin(sin(x)+cos(x),x)` is `x=(4·n1-3)·π/4 and (-1)^n1>0` (emulator run 6, R6-B3). The
    offset is in (-step, 0]; when minima and maxima alternate along the family, `(-1)^n>0` keeps
    the even members. None if the critical points are not one family (TI then gives a decimal,
    as `fMin(sin(x/2)+cos(2·x),x)` is `x=-1.65576`, run 5 K4)."""
    single = _single_trig_extremum(expression, variable, maximum=maximum)
    if single is not None:
        return single
    found = _critical_family(expression, variable)
    if found is None:
        return None
    start, step, difference = found
    sign = -1 if maximum else 1
    counter = fresh_integer()
    point = sp.Eq(variable, _family_text(start, step, counter), evaluate=False)
    if difference == 0:
        curvature = sp.simplify(sp.diff(expression, variable, 2).subs(variable, start))
        return point if curvature.is_number and sign * curvature > 0 else None
    parity = sp.Pow(-1, counter, evaluate=False)
    even = sign * difference < 0  # the start is the extremum wanted, so even members
    return sp.And(point, sp.Gt(parity, 0) if even else sp.Lt(parity, 0))


def _single_trig_extremum(expression: Raw, variable: Raw, *, maximum: bool) -> Raw | None:
    """fMax and fMin of an expression in one sine or cosine, solved as f = its greatest or least
    value: `fMax(sin(x),x)` is `x=(4·n1+1)·π/2`, `fMin(sin(x),x)` is `x=(4·n1-1)·π/2`,
    `fMax(cos(x),x)` is `x=2·n1·π` and `fMin(cos(x)²,x)` gives `(2·n1-1)·π/2` (emulator run 7,
    R7-A5 and R7-A10), with no `(-1)^n` condition. An offset half a step from 0 is taken
    below it: `fMin(cos(2·x),x)` is `x=(2·n1-1)·π/2` (run 8, R8-A6). When f' is a product of a
    sine and a cosine, as for sin(x)², see `_extremum_of_factors`. A sum such as sin(x)+cos(x)
    keeps the family of f'=0 with its condition (run 6, R6-B3). None for anything else."""
    trig = [a for a in expression.atoms(sp.sin, sp.cos) if a.has(variable)]
    if len(trig) != 1 or expression.atoms(sp.tan, sp.cot, sp.sec, sp.csc):
        return None
    families = _families_where_extreme(expression, variable, maximum=maximum) or []
    merged = _merged(families) if families else []
    if len(merged) != 1:
        return None
    offset, step = merged[0]
    factored = _extremum_of_factors(expression, variable, offset, step)
    if factored is not None:
        return factored
    counter = fresh_integer()
    if len(merged) < len(families):
        return sp.Eq(variable, _family_text(offset, step, counter), evaluate=False)
    family = sp.factor(_nearest_offset(offset, step) + step * counter)
    return sp.Eq(variable, family, evaluate=False)


def _nearest_offset(offset: Raw, step: Raw) -> Raw:
    """The offset of a family nearest 0, a tie going below: π/2 in steps of 2·π, -π/2 in steps
    of π (emulator run 8, R8-A6 and R8-A7)."""
    principal = _mod_step(offset, step)
    if sp.simplify(principal - step / 2).is_nonnegative:
        principal = sp.simplify(principal - step)
    return principal


def _slope_factors(expression: Raw, variable: Raw) -> list[Raw]:
    """The sines and cosines that f' is a product of, cosines first: [cos(x), sin(x)] for
    sin(x)², whose f' is 2·sin(x)·cos(x)."""
    slope = sp.factor(sp.diff(expression, variable))
    found = {
        factor.as_base_exp()[0]
        for factor in sp.Mul.make_args(slope)
        if isinstance(factor.as_base_exp()[0], sp.sin | sp.cos)
        and factor.as_base_exp()[0].has(variable)
    }
    return sorted(found, key=str)


def _extremum_of_factors(expression: Raw, variable: Raw, offset: Raw, step: Raw) -> Raw | None:
    """fMax and fMin when f' is a sine times a cosine, as for sin(x)² and cos(x)²: the device
    numbers each factor's zeros with an integer of its own, the cosine's first, and gives the
    family where the extremum is between `x=-∞` and `x=∞`: `fMin(sin(x)^2,x)` in a new Problem
    is `x=-∞ or x=n2·π or x=∞` and `fMax(sin(x)^2,x)` is `x=-∞ or x=(2·n1-1)·π/2 or x=∞`
    (emulator run 8, R8-A6; run 7, R7-A10). None unless f' is such a product."""
    factors = _slope_factors(expression, variable)
    if len(factors) < 2:  # noqa: PLR2004 (one factor is the ordinary case)
        return None
    where = None
    for index, factor in enumerate(factors):
        zeros = _family_pieces(sp.solveset(factor, variable, sp.S.Reals))
        joined = _merged(zeros) if zeros else []
        if (
            len(joined) == 1
            and sp.simplify(joined[0][1] - step) == 0
            and sp.simplify((joined[0][0] - offset) / step).is_integer
        ):
            where = index
    if where is None:
        return None
    integers = fresh_integers(len(factors))
    family = _family_text(offset, step, integers[where])
    return sp.Or(
        sp.Eq(variable, -sp.oo, evaluate=False),
        sp.Eq(variable, family, evaluate=False),
        sp.Eq(variable, sp.oo, evaluate=False),
    )


def _families_where_extreme(
    expression: Raw, variable: Raw, *, maximum: bool
) -> list[tuple[Raw, Raw]] | None:
    """The families of x where `expression` takes its greatest (or least) value, if finite."""
    try:
        bound = (sp.maximum if maximum else sp.minimum)(expression, variable, sp.S.Reals)
        if not bound.is_finite:
            return None
        found = sp.solveset(sp.expand(expression - bound), variable, sp.S.Reals)
    except NotImplementedError, ValueError, TypeError:
        return None
    return _family_pieces(found)


def _domain_ends(
    expression: Raw, variable: Raw, domain: Raw
) -> tuple[list[Raw], list[tuple[Raw, float]]] | None:
    """The closed ends of the domain, and each open or unbounded end with what the expression
    approaches there; None if the domain is not intervals or the expression oscillates at an
    end."""
    closed: list[Raw] = []
    reaches: list[tuple[Raw, float]] = []
    for piece in domain.args if isinstance(domain, sp.Union) else (domain,):
        if not isinstance(piece, sp.Interval):
            return None
        sides = ((piece.start, piece.left_open, "+"), (piece.end, piece.right_open, "-"))
        for end, is_open, side in sides:
            if end.is_finite and not is_open:
                closed.append(end)
                continue
            reach = (
                sp.limit(expression, variable, end, side)
                if end.is_finite
                else sp.limit(expression, variable, end)
            )
            if reach.has(sp.AccumBounds):  # it oscillates, so there may be no extremum
                return None
            if end.is_finite and reach.is_extended_real is not True:
                continue  # no limit at an open end (a pole from both sides): left out
            reaches.append((end, float(reach.evalf())))
    return closed, reaches


def extremum(
    expression: Raw, variable: Raw, constraints: Iterable[Raw], *, maximum: bool
) -> Raw | None:
    """The `x=a` where `expression` is greatest (or least) in the domain, or None if none is."""
    domain: Raw = sp.S.Reals
    for constraint in constraints:
        if constraint.free_symbols <= {variable}:
            domain = domain.intersect(_constraint_set(constraint, variable))
    if domain == sp.S.Reals and expression.free_symbols == {variable}:
        period = _period(expression, variable)
        if period is not None:
            exact = _extremum_family(expression, variable, maximum=maximum)
            return (
                exact
                if exact is not None
                else _periodic_extremum(expression, variable, period, maximum=maximum)
            )
    # Decimals are made exact to find the critical points, then made decimals again: SymPy's
    # solveset recurses without end on `((t-3)^2+(2*t+1)^2)^0.5` (a ClassPad Decimal-mode `ans`).
    decimal = expression.has(sp.Float)
    slope = sp.diff(sp.nsimplify(expression, rational=True) if decimal else expression, variable)
    critical = sp.solveset(slope, variable, domain)
    if critical != sp.S.EmptySet and not isinstance(critical, sp.FiniteSet):
        return None
    if decimal:
        critical = [point.evalf() for point in critical]
    ends = _domain_ends(expression, variable, domain)
    if ends is None:
        return None
    return _best_of(expression, variable, [*critical, *ends[0]], ends[1], maximum=maximum)


# Points tried across bounds when the exact search finds nothing, before the best is refined
_EXTREMUM_SAMPLES = 400


_SEARCH_END = 10**13  # where nfMax and nfMin stop looking (emulator run 10, R10-O10)


def has_other_variables(raw: Raw, variable: Raw) -> bool:
    """Whether `raw` holds a variable besides `variable`: `a·x-x²` in x does."""
    return isinstance(raw, sp.Basic) and not raw.free_symbols <= {variable}


def numeric_extremum(
    expression: Raw,
    variable: Raw,
    constraints: Iterable[Raw],
    bounds: Sequence[Raw],
    *,
    maximum: bool,
) -> Raw | None:
    """`nfMax` and `nfMin`: a decimal x where `expression` is greatest (least), between the
    `bounds` (a low one, then a high one) if given; None if there is no such point. One at
    infinity is where the device's search ends: `nfMax(x,x)` is `1.ᴇ13` (emulator run 10,
    R10-O10)."""
    if not expression.free_symbols <= {variable}:  # a parameter: no single decimal answer
        return None
    if expression.atoms(AppliedUndef):  # `nfMax(f(x),x)` with f undefined: never run a name
        return None
    limits = [*constraints]
    if bounds:
        limits.append(variable >= bounds[0])
    if len(bounds) > 1:
        limits.append(variable <= bounds[1])
    try:
        found = extremum(expression, variable, limits, maximum=maximum)
    except NotImplementedError, TypeError, ValueError, ArithmeticError:
        found = None  # the numeric search below still answers: `nfMin(x+1/x,x,0,5)` (review)
    if isinstance(found, sp.Eq) and found.lhs == variable and found.rhs in (sp.oo, -sp.oo):
        return sp.Float(_SEARCH_END if found.rhs is sp.oo else -_SEARCH_END)
    if isinstance(found, sp.Eq) and found.lhs == variable and found.rhs.is_number:
        value = found.rhs.evalf()
        if value.is_real and value.is_finite:
            return sp.Float(value)
    if len(bounds) < 2 or not all(bound.is_number for bound in bounds):  # noqa: PLR2004
        return None
    return _sampled_extremum(expression, variable, bounds[0], bounds[1], maximum=maximum)


def _sampled_extremum(
    expression: Raw, variable: Raw, low: Raw, high: Raw, *, maximum: bool
) -> Raw | None:
    """The best of evenly spaced points between two bounds, refined by golden-section search."""
    sign = 1 if maximum else -1
    function = sp.lambdify(variable, sign * expression, modules="mpmath")

    def value(point: float) -> float:
        try:
            result = complex(function(point))
        except ArithmeticError, ValueError, TypeError:
            return -math.inf
        return result.real if abs(result.imag) < 1e-12 and math.isfinite(result.real) else -math.inf  # noqa: PLR2004

    start, end = float(low), float(high)
    if not start < end:
        return None
    width = (end - start) / _EXTREMUM_SAMPLES
    points = [start + width * k for k in range(_EXTREMUM_SAMPLES + 1)]
    best = max(points, key=value)
    if value(best) == -math.inf:
        return None
    left, right = max(start, best - width), min(end, best + width)
    ratio = (math.sqrt(5) - 1) / 2
    for _ in range(60):
        one, two = right - ratio * (right - left), left + ratio * (right - left)
        if value(one) >= value(two):
            right = two
        else:
            left = one
    return sp.Float((left + right) / 2)


def approaches_a_limit(expression: Raw, variable: Raw, found: Raw) -> bool:
    """Whether a numeric extremum at the end of the search (±1.ᴇ13) is where `expression` only
    approaches a finite limit, as `-ⅇ^(-x)` does 0, rather than growing without end, as `x` does
    (emulator run 11, Q6)."""
    if not (isinstance(found, sp.Float) and abs(float(found)) == _SEARCH_END):
        return False
    try:
        limit = sp.limit(expression, variable, sp.oo if found > 0 else -sp.oo)
    except NotImplementedError, ValueError, TypeError:
        return False
    return bool(limit.is_finite)


def underflows_at_infinity(expression: Raw, variable: Raw, found: Raw) -> bool:
    """Whether an extremum found at x=∞ alone is where an exponential in the expression shrinks
    towards 0: the device warns of an underflow for `fMin(ⅇ^(-x),x)`, `x=∞`, though not for
    `fMin(ⅇ^x,x)`, `x=-∞` (emulator run 9, R9-A4; run 8, R8-A5)."""
    if not (isinstance(found, sp.Eq) and found.lhs == variable and found.rhs is sp.oo):
        return False
    for part in sp.preorder_traversal(expression):
        if isinstance(part, sp.exp) and variable in part.exp.free_symbols:
            try:
                if sp.limit(part.exp, variable, sp.oo) == -sp.oo:
                    return True
            except NotImplementedError, ValueError:
                continue
    return False


def _best_of(
    expression: Raw,
    variable: Raw,
    candidates: list[Raw],
    reaches: list[tuple[Raw, float]],
    *,
    maximum: bool,
) -> Raw | None:
    """The candidate where `expression` is most extreme, or the unbounded ends it grows without
    bound towards: `fMin(x^3,x)` is `x=-∞` (emulator run 7, R7-A6). An end at ±∞ is also the
    answer when the expression only approaches its least (or greatest) value there:
    `fMin(ⅇ^x,x)` is `x=-∞` (run 8, R8-A5). None when the value is approached at an open end of
    the domain, such as x=1 in `fMax(-x^2,x)|x>1`."""
    unbounded = math.inf if maximum else -math.inf
    infinite = [(end, value) for end, value in reaches if not end.is_finite]
    endless = [end for end, value in infinite if value == unbounded]
    if endless:
        return sp.Or(*(sp.Eq(variable, end, evaluate=False) for end in endless))
    values = {
        c: v for c in candidates if (v := _real_value(expression.subs(variable, c))) is not None
    }
    candidates = [c for c in candidates if c in values]
    pick = max if maximum else min
    every = [*values.values(), *(value for _, value in reaches)]
    if not every:
        return None
    extreme = pick(every)
    reached = [c for c in candidates if values[c] == extreme]
    if reached:
        return sp.Eq(variable, pick(reached, key=values.__getitem__), evaluate=False)
    if any(end.is_finite and value == extreme for end, value in reaches):
        return None
    toward = [end for end, value in infinite if value == extreme]
    return sp.Or(*(sp.Eq(variable, end, evaluate=False) for end in toward)) if toward else None


def _real_value(raw: Raw) -> float | None:
    """A number's value as a float, or None when it is not a finite real: a candidate at a bound
    where the function is undefined, `ln(0)/0` (review)."""
    value = raw.evalf()
    if not (value.is_number and value.is_extended_real and value.is_finite):
        return None
    return float(value)


def function_of(name: str, variable: Raw) -> Raw:
    return undefined_function(name, (variable,))


def derivative_of_function(name: str, variable: Raw, order: int) -> Raw:
    return function_of(name, variable).diff(variable, order)


_CONSTANT_NAME = re.compile(r"C\d+")


def solve_ode(conditions: Raw, variable: Raw, name: str) -> Raw | None:
    """Solve an ordinary differential equation, with initial values if they are given.

    `conditions` is the equation, or the equation and `y(a)=b` joined by `and`. The constants of
    integration are named `c1`, `c2`, ... as TI names them.
    """
    parts = conditions.args if isinstance(conditions, sp.And) else (conditions,)
    given = sp.core.function.AppliedUndef | sp.Subs  # y(a) and y'(a)
    initial = {p.lhs: p.rhs for p in parts if isinstance(p, sp.Eq) and isinstance(p.lhs, given)}
    equations = [
        p for p in parts if isinstance(p, sp.Eq) and p.has(sp.Derivative) and p.lhs not in initial
    ]
    if len(equations) != 1:
        return None
    try:
        solution = sp.dsolve(
            sp.Eq(equations[0].lhs, equations[0].rhs),
            function_of(name, variable),
            ics=initial or None,
        )
    except (
        NotImplementedError,
        ValueError,
        TypeError,
    ):  # TypeError: SymPy's Riccati solver on y'=x²+y²
        return None
    if isinstance(solution, list):
        return None
    return sp.Eq(symbol_named(name), _renumbered(solution.rhs), evaluate=False)


def _renumbered(expression: Raw) -> Raw:
    """Name the constants c1, c2, ... in the order their terms print, as TI does. The numbers run
    on through the Problem, as `solve`'s do: the Reference Guide gives both as `ck`, k from 1 to
    255 (not yet seen on the emulator: run 7, J1g)."""
    constants = [s for s in expression.free_symbols if _CONSTANT_NAME.fullmatch(s.name)]
    terms = [t for t in sp.expand(expression).as_ordered_terms() if t.free_symbols & set(constants)]

    def shape(term: Raw) -> str:
        return str(term.xreplace({c: sp.Integer(1) for c in constants}))

    renamed: dict[Raw, Raw] = {}
    for term in sorted(terms, key=shape):
        for constant in sorted(term.free_symbols & set(constants), key=lambda s: s.name):
            if constant not in renamed:
                renamed[constant] = fresh_constant()
    return expression.xreplace(renamed)


def symbol_named(name: str) -> Raw:
    return symbol(name)


def derivative_at(name: str, variable: Raw, order: int, point: Raw) -> Raw:
    """The order-th derivative of the function `name` of `variable` at `point`, as an initial
    condition for `solve_ode`: `y'(0)` (order 0 is `y(0)`)."""
    function = function_of(name, variable)
    if order == 0:
        return function.subs(variable, point)
    return sp.Subs(function.diff(variable, order), variable, point)


def function_at(derivative: Raw, point: Raw) -> Raw:
    """`y'(0)`, given what `y'` stands for in a differential equation."""
    return sp.Subs(derivative, derivative.variables[0], point)


def solve_recurrence(equation: Raw, initial: list[Raw]) -> Raw | None:
    """`a(n)=…` from a recurrence such as `a(n+1)=3*a(n)` and its first terms `a(1)=2`, or None.
    The sequence is the one undefined function in the equation; its variable is in its
    arguments."""
    if not isinstance(equation, sp.Eq):
        return None
    calls = list(equation.atoms(sp.core.function.AppliedUndef))
    names = {call.func for call in calls}
    variables = {s for call in calls for s in call.args[0].free_symbols}
    if len(names) != 1 or len(variables) != 1:
        return None
    sequence, (variable,) = names.pop(), variables
    values = {
        part.lhs: part.rhs
        for part in initial
        if isinstance(part, sp.Eq) and isinstance(part.lhs, sp.core.function.AppliedUndef)
    }
    try:
        found = sp.rsolve(equation.lhs - equation.rhs, sequence(variable), values or None)
    except NotImplementedError, ValueError:
        return None
    if found is None:
        return None
    return sp.Eq(sequence(variable), sp.simplify(found), evaluate=False)


def complex_order(items: list[Raw]) -> list[Raw] | None:
    """Numbers in the ClassPad's order of solutions: the real ones first, then by real and
    imaginary part [TBC]; None if any is not a number, or none is complex."""
    values = [value for item in items if (value := number_value(item)) is not None]
    if len(values) != len(items) or all(value.imag == 0 for value in values):
        return None
    keys = [(value.imag != 0, value.real, value.imag) for value in values]
    return [item for _key, item in sorted(zip(keys, items, strict=True), key=lambda p: p[0])]


def vector_angle(left: list[Raw], right: list[Raw]) -> Raw:
    """The angle between two vectors, in radians, from 0 to π."""
    cosine = dot_product(left, right) / (vector_norm(left) * vector_norm(right))
    return sp.simplify(sp.acos(sp.nsimplify(cosine) if cosine.is_Float else cosine))


def absolute_value_cases(relation: Raw) -> Raw | None:
    """`|u|=v` written without the absolute value, `u=v or u=-v`; None if `relation` is not an
    equation with `|u|` alone on one side."""
    cases = absolute_value_case_list(relation)
    return None if cases is None else sp.Or(*cases)


def absolute_value_case_list(relation: Raw) -> tuple[Raw, Raw] | None:
    """The cases of `absolute_value_cases` in order, `u=v` then `u=-v`."""
    if not isinstance(relation, sp.Eq):
        return None
    left, right = relation.lhs, relation.rhs
    if not isinstance(left, sp.Abs):
        left, right = right, left
    if not isinstance(left, sp.Abs):
        return None
    inside = left.args[0]
    return sp.Eq(inside, right, evaluate=False), sp.Eq(inside, -right, evaluate=False)


# Conversions and presentation

APPROX_FRACTION_TOLERANCE = 5e-14


def nearby_fraction(raw: Raw, tolerance: float) -> Raw:
    """The simplest fraction within `tolerance` of a number."""
    return sp.nsimplify(raw, tolerance=tolerance, rational=True)


def polar_parts(raw: Raw) -> tuple[Raw, Raw]:
    """(modulus, argument in radians) of a complex number. An argument with no exact value is
    written from the imaginary axis, `π/2-tan⁻¹(3/4)` for 3+4ⅈ, as the device writes it."""
    return sp.Abs(raw), _from_the_side(sp.arg(raw), *raw.as_real_imag())


def _from_the_side(angle: Raw, x: Raw, y: Raw) -> Raw:
    """The direction of (x, y), when it has no exact value, from the y axis: the device writes
    `π/2-tan⁻¹(1/2)` for [1,2] (Catalog run 9) and `sign(y)·π/2-tan⁻¹(x/y)` for letters."""
    letters = angle.has(sp.atan2)
    if (letters or angle.has(sp.atan)) and not y.is_zero and (letters or y.is_nonzero):
        return sp.sign(y) * sp.pi / 2 - sp.atan(sp.radsimp(x / y))
    return angle


def polar_number(modulus: Raw, argument: Raw) -> Raw:
    """`(r∠θ)`, θ in radians: exact as a+bⅈ where the angle is a known one, else `r·ⅇ^(ⅈ·θ)`."""
    turned = sp.exp(sp.I * argument)
    return modulus * turned if turned.has(sp.exp) else sp.expand(modulus * turned)


# ---- units (`core/units.py`) ------------------------------------------------------------------


def unit_symbol(name: str) -> Raw:
    return sp.Symbol(name, positive=True)


def quantity(size: Fraction, powers: Sequence[int], *, exact: bool) -> Raw:
    """`size` base units to `powers`: a decimal unless `exact`, as on the device, where `3_m` is
    `3.·_m` (emulator check 5, D32)."""
    number = sp.Rational(size.numerator, size.denominator)
    names = zip(units.BASE, powers, strict=True)
    product = sp.Mul(*(unit_symbol(name) ** power for name, power in names if power))
    return (number if exact else sp.Float(number, 15)) * product


def _units_in(raw: Raw) -> set[Raw]:
    return {s for s in getattr(raw, "free_symbols", ()) if s.name.startswith("_")}


def has_units(raw: Raw) -> bool:
    return bool(_units_in(raw))


def without_units(raw: Raw) -> Raw:
    """`raw` with each unit taken as 1, to see what else is in it."""
    return raw.subs(dict.fromkeys(_units_in(raw), 1))


def units_agree(raw: Raw) -> bool:
    """Whether every sum in `raw` adds like quantities; a variable may stand for anything."""
    for total in raw.atoms(sp.Add) if has_units(raw) else ():
        kinds = {
            term.as_independent(*_units_in(total), as_Add=False)[1]
            for term in total.args
            if not (term.free_symbols - _units_in(total))
        }
        if len(kinds) > 1:
            return False
    return True


def in_named_unit(raw: Raw) -> Raw:
    """A quantity in the one named unit that fits it exactly: `_kg·_m/_s²` is `_N`."""
    if not isinstance(raw, sp.Mul):
        return raw
    size, unit = raw.as_independent(*_units_in(raw), as_Add=False)
    powers = unit.as_powers_dict()
    name = units.NAMED.get(tuple(powers.get(unit_symbol(base), 0) for base in units.BASE))
    if name is None or len(powers) != sum(unit_symbol(base) in powers for base in units.BASE):
        return raw
    return size * unit_symbol(name)


def in_us_units(raw: Raw, *, exact: bool) -> Raw:
    """A quantity, or anything with quantities in it, in feet and pounds: `_N` is `_lbf`."""

    def replacement(name: str) -> Raw:
        size = units.UNITS[name].size / units.UNITS[units.US_UNITS[name]].size
        return quantity(size, (0,) * len(units.BASE), exact=exact) * unit_symbol(
            units.US_UNITS[name]
        )

    changes = {unit_symbol(name): replacement(name) for name in units.US_UNITS}
    return in_named_unit(raw).xreplace(changes)


def quotient(left: Raw, right: Raw) -> Raw:
    return left / right


def is_sum(raw: Raw) -> bool:
    return raw.is_Add


def exact_fraction(raw: Raw) -> Fraction | None:
    """A real number as a fraction (a decimal's own value), or None."""
    number = raw if raw.is_Rational else raw.evalf(15)
    if not number.is_Float and not number.is_Rational:
        return None
    return Fraction(str(number)) if number.is_finite else None


def names_in(raw: Raw) -> set[str]:
    """The names of the variables a result still holds."""
    return {s.name for s in getattr(raw, "free_symbols", ())}


def polar_expression(modulus: Raw, argument: Raw) -> Raw:
    """`r*ⅇ^(ⅈ*θ)`, kept as a product so that it is not expanded back to `a+bⅈ`."""
    return sp.Mul(modulus, sp.exp(sp.I * argument, evaluate=False), evaluate=False)


def rectangular(raw: Raw) -> Raw:
    return sp.expand(raw, complex=True)


def _azimuth(x: Raw, y: Raw) -> Raw:
    """The angle round from the x-axis; 0 for a vector with no length across it."""
    return sp.Integer(0) if x.is_zero and y.is_zero else _from_the_side(sp.atan2(y, x), x, y)


def cylindrical(x: Raw, y: Raw) -> tuple[Raw, Raw]:
    return _length(x, y), _azimuth(x, y)


def _length(*parts: Raw) -> Raw:
    """√(x²+y²…), with sin² and cos² of one angle taken together: a vector typed with an angle
    that has no exact sine has its own length back."""
    square = sp.Add(*(part**2 for part in parts))
    return sp.sqrt(sp.trigsimp(square) if square.has(sp.sin) and square.has(sp.cos) else square)


def polar_point(length: Raw, turn: Raw) -> tuple[Raw, Raw]:
    return length * sp.cos(turn), length * sp.sin(turn)


def spherical(x: Raw, y: Raw, z: Raw) -> tuple[Raw, Raw, Raw]:
    radius = _length(x, y, z)
    return radius, _azimuth(x, y), sp.Integer(0) if radius.is_zero else sp.acos(z / radius)


def alternatives(raw: Raw) -> tuple[Raw, ...] | None:
    """A result's alternatives, neutrally (SDD-16 3.1): the parts of an `or` (`x=-2 or x=3`), a
    lone relation as one, none for `false`. None for anything else, which is not a set of
    solutions. A dialect writes them its own way: the ClassPad as a list `{x=-2,x=3}`."""
    if raw is sp.false:
        return ()
    if isinstance(raw, sp.Or):
        return tuple(_ordered("or", raw.args))
    if isinstance(raw, sp.core.relational.Relational | sp.And):
        return (raw,)
    return None


def simplified(raw: Raw) -> Raw:
    """`raw` simplified as far as SymPy goes, trigonometric identities included: the ClassPad's
    `simplify` (`sin(x)^2+cos(x)^2` is 1)."""
    return sp.simplify(raw)


def equation_sides(raw: Raw) -> tuple[Raw, Raw] | None:
    """An equation's two sides, or None if `raw` is not an equation."""
    return (raw.lhs, raw.rhs) if isinstance(raw, sp.Eq) else None


def equation(lhs: Raw, rhs: Raw) -> Raw:
    """`lhs=rhs`, left as written."""
    return sp.Eq(lhs, rhs, evaluate=False)


def proper_fraction_text(raw: Raw) -> tuple[Raw, Raw]:
    """Split a rational number into its integer part and fractional part, both of its sign."""
    whole = integer_part(raw)
    return whole, raw - whole


def factor_over_gaussian_integers(raw: Raw) -> Raw:
    return sp.factor(raw, extension=sp.I)


def factor_over_complex(raw: Raw) -> Raw:
    """The ClassPad's `factor` in Complex mode: over the complex numbers only where that splits
    more factors off, so `z^2+9` is `(z+3ⅈ)(z-3ⅈ)` and `2x^2+5x-3` stays `(x+3)(2x-1)`."""
    real = sp.factor(raw)
    complex_ = sp.factor(raw, extension=sp.I)

    def count(factored: Raw) -> int:
        return sum(not part.is_number for part in sp.Mul.make_args(factored))

    return complex_ if count(complex_) > count(real) else real


def expand_trig(raw: Raw) -> Raw:
    return sp.expand_trig(raw)


def collect_trig(raw: Raw) -> Raw:
    """`tCollect`: products and powers of trig functions as sums of multiple angles. A sum of
    squares is multiplied out first when that ends shorter: the dot product of
    `[5cos(t)-4cos(5t/2), 5sin(t)-4sin(5t/2)]` with itself is `41-40·cos(3·t/2)` (emulator run 6,
    R6-B7)."""
    return collect_trig_with_note(raw)[0]


def collect_trig_with_note(raw: Raw) -> tuple[Raw, bool]:
    """`collect_trig`, and whether sin²+cos²=1 comes into it, when the device warns that the
    domain may be larger: `tCollect(sin(x)²+cos(x)²)` and `tCollect((sin(x)+cos(x))²)` warn,
    `tCollect(2·sin(x)·cos(x))` does not (emulator run 7, R7-A1b; run 8, R8-A4)."""
    collected = sp.fu(raw)
    expanded = sp.fu(sp.expand(raw))
    pythagorean = _has_pythagorean_pair(raw)
    if sp.count_ops(expanded) < sp.count_ops(collected):
        collected = expanded
    if _has_trig_power(collected):
        # A power left over is reduced to multiple angles, with the domain warning for an even
        # one: `tCollect(cos(x)²)` is `(cos(2·x)+1)/2` (emulator run 9, R9-A8).
        even = _has_trig_power(collected, even=True)
        return sp.together(TR8(collected)), pythagorean or even
    return collected, pythagorean


def _has_trig_power(raw: Raw, *, even: bool = False) -> bool:
    """Whether `raw` has a sine or cosine to a whole power above 1 (an even one if `even`)."""
    return any(
        isinstance(power.base, sp.sin | sp.cos)
        and power.exp.is_Integer
        and power.exp > 1
        and (power.exp.is_even or not even)
        for power in raw.atoms(sp.Pow)
    )


def squares_joined(raw: Raw, *, one_less: bool = True) -> Raw:
    """`a·sin(u)²+a·cos(u)²` as `a`, anywhere in a result (corpus m4.trig.inverse-and-solve).
    With `one_less`, `1-cos(x)²` is `sin(x)²`, and `cos(x)²-1` is `-sin(x)²` (emulator run 14,
    BO4)."""
    if not (isinstance(raw, sp.Basic) and raw.has(sp.sin, sp.cos)):
        return raw
    return raw.replace(
        lambda part: isinstance(part, sp.Add), lambda total: _join_squares(total, one_less=one_less)
    )


def _join_squares(total: Raw, *, one_less: bool) -> Raw:
    terms = list(sp.Add.make_args(total))
    found: dict[tuple[Raw, Raw], Raw] = {}  # what multiplies each cos(u)², by it and u
    for term in terms:
        for factor in sp.Mul.make_args(term):
            if isinstance(factor, sp.Pow) and factor.exp == 2 and isinstance(factor.base, sp.cos):  # noqa: PLR2004
                found[(term / factor, factor.base.args[0])] = term
    for (rest, angle), cosine in found.items():
        sine = rest * sp.sin(angle) ** 2
        if cosine in terms and sine in terms:
            terms.remove(cosine)
            terms.remove(sine)
            terms.append(rest)
    return (_one_less_square(terms) if one_less else None) or sp.Add(*terms)


def _one_less_square(terms: list[Raw]) -> Raw | None:
    """`a-a·cos(u)²` as `a·sin(u)²`, and the same with sin and cos the other way about; None for
    any other sum."""
    if len(terms) != 2:  # noqa: PLR2004
        return None
    for whole, square in (terms, terms[::-1]):
        power = -square / whole
        if isinstance(power, sp.Pow) and power.exp == 2 and isinstance(power.base, sp.sin | sp.cos):  # noqa: PLR2004
            other = sp.cos if isinstance(power.base, sp.sin) else sp.sin
            return whole * other(power.base.args[0]) ** 2
    return None


def _has_pythagorean_pair(raw: Raw) -> bool:
    """Whether, multiplied out, an expression has even powers of both sin(u) and cos(u)."""
    if not isinstance(raw, sp.Expr) or not raw.has(sp.sin) or not raw.has(sp.cos):
        return False
    expanded = sp.expand(raw)

    def arguments(kind: type) -> set[Raw]:
        return {
            power.base.args[0]
            for power in expanded.atoms(sp.Pow)
            if isinstance(power.base, kind) and power.exp.is_even and power.exp > 0
        }

    return bool(arguments(sp.sin) & arguments(sp.cos))


def _eigen_key(value: Raw) -> tuple[float, float]:
    number = complex(value.evalf())
    return (-number.real, -number.imag)


def eigenvalues(rows: list[list[Raw]]) -> list[Raw]:
    """Eigenvalues as decimals, repeated by multiplicity, largest first."""
    found = sp.Matrix(rows).eigenvals()
    values = [value.evalf() for value, count in found.items() for _ in range(count)]
    return sorted(values, key=_eigen_key)


def eigenvectors(rows: list[list[Raw]]) -> list[list[Raw]]:
    """Unit eigenvectors as the columns of a matrix, in the order of `eigenvalues`."""
    columns: list[tuple[Raw, list[Raw]]] = []
    for value, count, vectors in sp.Matrix(rows).eigenvects():
        for vector in vectors[:count]:
            length = sp.sqrt(sum((abs(entry) ** 2 for entry in vector), sp.Integer(0)))
            columns.append((value.evalf(), [(entry / length).evalf() for entry in vector]))
    columns.sort(key=lambda column: _eigen_key(column[0]))
    return [list(row) for row in zip(*[vector for _, vector in columns], strict=True)]


def remainder(left: Raw, right: Raw) -> Raw:
    """`remain(a,b)`: the remainder of a/b, with the sign of `a`."""
    return left - right * integer_part(left / right)


def is_prime(raw: Raw) -> bool | None:
    """Whether a whole number is prime; None if `raw` is not a whole number."""
    return bool(sp.isprime(raw)) if raw.is_Integer else None


def gamma(raw: Raw) -> Raw:
    """Γ: `gamma(5)` is 24, `gamma(1/2)` is √π; a symbol's stays unevaluated."""
    return sp.gamma(raw)


def has_imaginary_unit(raw: Raw) -> bool:
    """Whether ⅈ appears in `raw` (a symbolic result, not only a number)."""
    return bool(raw.has(sp.I))


# The Fourier transform's constants (a, b) for its parameter n, 0 to 4: modern physics, pure
# mathematics, probability, classical physics and signal processing (the ClassPad's guide)
_FOURIER = {0: (0, 1), 1: (1, -1), 2: (1, 1), 3: (-1, 1), 4: (0, -2 * sp.pi)}


def fourier(expression: Raw, variable: Raw, parameter: Raw, n: int) -> Raw | None:
    """The Fourier transform of `expression` in `variable`, at `parameter`, with the constants
    of `n`: √(|b|/(2π)^(1-a))·∫f(x)·ⅇ^(ⅈ·b·ω·x)dx. None when SymPy cannot do it, or `n` is not
    one of 0 to 4."""
    constants = _FOURIER.get(n)
    if constants is None or not isinstance(variable, sp.Symbol):
        return None
    a, b = constants
    scale = sp.sqrt(sp.Abs(b) / (2 * sp.pi) ** (1 - a))
    waves = _fourier_of_waves(expression, variable, parameter, b)
    if waves is not None:  # constants, sines and cosines: deltas (check 5 P25)
        return scale * waves
    k = sp.Dummy("k")
    try:
        found = sp.fourier_transform(expression, variable, k, simplify=True)
    except NotImplementedError, ValueError, TypeError:
        return None
    # SymPy gives 0 for some it cannot integrate
    if found.has(sp.FourierTransform) or (found == 0 and expression != 0):
        return None
    return sp.simplify(scale * found.subs(k, -b * parameter / (2 * sp.pi)))


def _fourier_of_waves(expression: Raw, variable: Raw, parameter: Raw, b: Raw) -> Raw | None:
    """The transform's integral, ∫f(x)·ⅇ^(ⅈ·b·ω·x)dx, of a sum of constant multiples of
    ⅇ^(ⅈ·c·x) with c real (constants, sines and cosines, which SymPy cannot integrate): each
    is 2π/|b|·δ(ω+c/b). `sin(x)` with Pure Math's b = -1 is δ(ω+1)·π·ⅈ-δ(ω-1)·π·ⅈ, as the
    ClassPad gives it (check 5 P25). None for anything else."""
    total = sp.Integer(0)
    for term in sp.Add.make_args(sp.expand(expression.rewrite(sp.exp))):
        coefficient, wave = term.as_independent(variable, as_Add=False)
        if wave == 1:
            c = sp.Integer(0)
        elif isinstance(wave, sp.exp):
            c = sp.expand(wave.args[0] / (sp.I * variable))
            if c.has(variable) or c.is_real is not True:
                return None
        else:
            return None
        total += coefficient * 2 * sp.pi / sp.Abs(b) * sp.DiracDelta(parameter + c / b)
    return total


# Polynomial and fraction tools, row echelon form and the ▶ rewrites (Nspire Menu ▸ Algebra,
# Matrix & vector)


def numerator_denominator(raw: Raw) -> tuple[Raw, Raw]:
    """`getNum` and `getDenom`: over a reduced common denominator, the numerator expanded and
    the denominator factored (emulator run 12, AN1: `getDenom(x/(x+1)+2/x)` is `x·(x+1)`),
    unless it has a decimal in it: then the leading number is divided out of both, so
    `1/(2.5x²-2.5)` is 0.4 over `x²-1.` (run 13, AP44)."""
    numerator, denominator = sp.fraction(sp.together(raw))
    common = sp.gcd(numerator, denominator)
    denominator = sp.cancel(denominator / common)
    numerator = sp.cancel(numerator / common)
    if not denominator.has(sp.Float):
        return numerator, sp.factor(denominator)
    if symbols := sorted(denominator.free_symbols, key=str):
        with contextlib.suppress(sp.PolynomialError):
            leading = sp.Poly(denominator, *symbols).LC()
            scaled = sp.expand(denominator / leading)
            whole = {one: 1 for one in scaled.atoms(sp.Float) if float(one) == 1}
            terms = [
                term.xreplace(whole) if term.free_symbols else term
                for term in sp.Add.make_args(scaled)
            ]
            return sp.expand(numerator / leading), sp.Add(*terms)
    return numerator, denominator


def denominator_has_variables(raw: Raw) -> bool:
    """Whether `raw` over a common denominator divides by a variable: its getNum and getDenom
    are then defined where it is not (emulator run 12, AN1: the domain triangle)."""
    return bool(sp.fraction(sp.together(raw))[1].free_symbols)


def _generators(variable: Raw | None) -> tuple[Raw, ...]:
    return () if variable is None else (variable,)


def polynomial_division(left: Raw, right: Raw, variable: Raw | None) -> tuple[Raw, Raw] | None:
    """`polyQuotient` and `polyRemainder`; None when they are not polynomials. Two numbers
    divide exactly: `polyQuotient(5,2)` is 5/2, its remainder 0."""
    if right == 0 or not _is_polynomial(left, variable) or not _is_polynomial(right, variable):
        return None
    if variable is None and not left.free_symbols and not right.free_symbols:
        return left / right, sp.Integer(0)
    try:
        quotient, remainder = sp.div(sp.expand(left), sp.expand(right), *_generators(variable))
    except sp.PolynomialError:
        return None
    return sp.expand(quotient), sp.expand(remainder)


def _is_polynomial(raw: Raw, variable: Raw | None) -> bool:
    """A polynomial in `variable`, or in every symbol it has when none is given. An equation
    is not one, and nor is a variable that is not a name (`x=2`)."""
    if not isinstance(raw, sp.Expr) or (variable is not None and not variable.is_Symbol):
        return False
    symbols = (variable,) if variable is not None else tuple(raw.free_symbols)
    return bool(raw.is_polynomial(*symbols)) and not raw.has(sp.Function)


def _is_polynomial_in_kernels(raw: Raw) -> bool:
    """A polynomial once each function call in it is taken as a variable of its own: `sin(x)`
    and `x` are two, so `polyGcd(sin(x),x)` is 1 (emulator run 12, AN4)."""
    if not isinstance(raw, sp.Expr):
        return False
    frozen = raw.xreplace({call: sp.Dummy() for call in raw.atoms(sp.Function)})
    return bool(frozen.is_polynomial(*frozen.free_symbols))


def polynomial_gcd(left: Raw, right: Raw) -> Raw | None:
    if not _is_polynomial_in_kernels(left) or not _is_polynomial_in_kernels(right):
        return None
    try:
        return sp.gcd(left, right)
    except sp.PolynomialError:
        return None


def _polynomial(raw: Raw, variable: Raw | None) -> sp.Poly | None:
    if not _is_polynomial(raw, variable):
        return None
    try:
        return sp.Poly(sp.expand(raw), *_generators(variable))
    except sp.PolynomialError, sp.GeneratorsNeeded:
        return None


def polynomial_coefficients(raw: Raw, variable: Raw | None) -> list[Raw] | None:
    """`polyCoeffs`: highest power first; a constant is a list of one."""
    if variable is None and not raw.free_symbols:
        return [raw]
    poly = _polynomial(raw, variable)
    if poly is None or len(poly.gens) != 1:
        return None
    return list(poly.all_coeffs())


def polynomial_degree(raw: Raw, variable: Raw | None) -> Raw | None:
    """`polyDegree`: 0 for a constant, 0 itself too (emulator run 12, AN3; the guide's example
    has undef)."""
    if raw == 0 or (variable is None and not raw.free_symbols):
        return sp.Integer(0)
    poly = _polynomial(raw, variable)
    if poly is None:
        return None
    return sp.Integer(poly.total_degree() if variable is None else poly.degree(variable))


def matrix_ref(
    rows: list[list[Raw]],
    tolerance: Raw | None = None,
    on_symbolic_pivot: Callable[[], None] | None = None,
    *,
    largest: bool = True,
) -> list[list[Raw]]:
    """Row echelon form as the Nspire gives it: down each column the row with the largest
    entry in size is swapped up (partial pivoting), its row divided to make the entry 1, and
    the entries below cleared. With `largest` False the first row with a nonzero entry is
    taken instead, as the ClassPad does (`[[1,2,3][4,5,6]]` gives `[[1,2,3][0,1,2]]`).

    A matrix with a decimal in it is worked in decimals, and an entry smaller in size than
    the tolerance counts as zero (the Reference Guide's Tol): `tolerance` if given, else
    5ᴇ-14 times the larger dimension times the row norm. So a residue such as 1ᴇ-16 left by
    rounding is not taken as a pivot. An exact matrix is worked exactly, with no tolerance.

    `on_symbolic_pivot` is called when a row is divided by a pivot with a variable in it: the
    result then holds where that pivot is 0 too (emulator run 12, AN7: `ref([a,1;2,3])` has
    the domain triangle)."""
    matrix = sp.Matrix(rows)
    height, width = matrix.shape
    smallest = _ref_tolerance(matrix, tolerance)
    if smallest is not None:
        matrix = matrix.applyfunc(sp.N)
    top = 0
    for column in range(width):
        if top >= height:
            break
        sizes = [(_size(matrix[row, column]), row) for row in range(top, height)]
        if not largest:  # the first entry that is not zero
            sizes = [
                pair for pair in sizes if pair[0] != 0 and (smallest is None or pair[0] > smallest)
            ][:1] or [(0, top)]
        best, pivot = max(sizes, key=lambda pair: pair[0])
        if best == 0 or (smallest is not None and best <= smallest):
            continue
        matrix.row_swap(top, pivot)
        if on_symbolic_pivot is not None and matrix[top, column].free_symbols:
            on_symbolic_pivot()
        matrix[top, :] = matrix[top, :] / matrix[top, column]
        for row in range(top + 1, height):
            matrix[row, :] = (matrix[row, :] - matrix[row, column] * matrix[top, :]).applyfunc(
                sp.simplify
            )
        top += 1
    if smallest is not None:
        matrix = matrix.applyfunc(lambda cell: sp.Integer(0) if _size(cell) <= smallest else cell)
    return matrix.tolist()


def _ref_tolerance(matrix: sp.Matrix, tolerance: Raw | None) -> float | None:
    """The size below which `matrix_ref` takes an entry as zero; None to work exactly (no
    decimal in the matrix, or a symbol in it)."""
    if not matrix.has(sp.Float) or matrix.free_symbols:
        return None
    if tolerance is not None:
        return _size(tolerance)
    height, width = matrix.shape
    row_norm = max(sum(_size(cell) for cell in matrix.row(row)) for row in range(height))
    return 5e-14 * max(height, width) * row_norm


def _size(raw: Raw) -> float:
    try:
        return float(abs(sp.N(raw)))
    except TypeError:  # a symbol: taken as not zero, after every number
        return 0.5 if raw != 0 else 0.0


_HYPERBOLIC = (sp.sinh, sp.cosh, sp.tanh, sp.coth, sp.sech, sp.csch)


def rewritten(raw: Raw, target: str) -> Raw:
    """`▶exp`, `▶sin` and `▶cos`, as the emulator gives them (run 12, AN6).

    ▶exp writes hyperbolic functions with ⅇ and leaves trigonometric ones, in Rectangular mode
    too (run 13, AP2). ▶sin writes tan, cot, sec and csc with sin and
    cos and an even power of cos with sin (`cos(x)^2▶sin` is `1-sin(x)^2`, as the Reference
    Guide's example has it); ▶cos the other way about. A term that keeps a cos (a sin for
    ▶cos) is left as it was: `tan(x)▶sin` is `tan(x)`. A denominator is written with its
    highest power positive: `sec(x)^2▶sin` is `-1/(sin(x)^2-1)`."""
    if target == "exp":
        return raw.rewrite(list(_HYPERBOLIC), sp.exp)
    gone, kept = (sp.cos, sp.sin) if target == "sin" else (sp.sin, sp.cos)

    def even_power(node: Raw) -> bool:
        return (
            node.is_Pow
            and isinstance(node.base, gone)
            and node.exp.is_Integer
            and node.exp % 2 == 0
        )

    def convert(term: Raw) -> Raw:
        found = (
            term.replace(sp.tan, lambda u: sp.sin(u) / sp.cos(u))
            .replace(sp.cot, lambda u: sp.cos(u) / sp.sin(u))
            .replace(sp.sec, lambda u: 1 / sp.cos(u))
            .replace(sp.csc, lambda u: 1 / sp.sin(u))
            .replace(even_power, lambda node: (1 - kept(node.base.args[0]) ** 2) ** (node.exp // 2))
        )
        return term if found.has(gone) else _leading_positive_denominator(found, kept)

    if isinstance(raw, sp.Add):
        return sp.Add(*(convert(term) for term in raw.args))
    return convert(raw) if isinstance(raw, sp.Expr) else raw


def _leading_positive_denominator(raw: Raw, kept: Callable[..., Raw]) -> Raw:
    """`1/(1-sin(x)^2)` as `-1/(sin(x)^2-1)`: a denominator whose highest power of the kept
    function has a negative coefficient is negated, and the numerator with it."""
    numerator, denominator = sp.fraction(raw)
    if not isinstance(denominator, sp.Add):
        return raw
    calls = sorted(denominator.atoms(kept), key=sp.default_sort_key)
    if not calls:
        return raw
    try:
        leading = sp.Poly(denominator, *calls).LC()
    except sp.PolynomialError:
        return raw
    return -numerator / -denominator if leading.is_negative else raw


def magnitude(raw: Raw) -> Raw:
    return sp.Abs(raw)


# The ClassPad's Action menu: factors over the reals, forms, transforms and matrix parts


def factor_over_reals(raw: Raw) -> Raw:
    """`factor`, then each quadratic in one variable with real roots split at them, with surds
    (`rFactor(x^2-3)` is `(x+√3)·(x-√3)`)."""
    factored = sp.factor(raw)
    parts: list[Raw] = []
    for part in sp.Mul.make_args(factored):
        base, power = part.as_base_exp()
        parts.extend(sp.Pow(piece, power) for piece in _real_linear_factors(base))
    return sp.Mul(*parts) if len(parts) > 1 else factored


def _real_linear_factors(base: Raw) -> list[Raw]:
    symbols = list(getattr(base, "free_symbols", ()))
    if len(symbols) != 1 or not base.is_polynomial(symbols[0]):
        return [base]
    quadratic = sp.Poly(base, symbols[0])
    if quadratic.degree() != 2:  # noqa: PLR2004
        return [base]
    a, b, c = quadratic.all_coeffs()
    discriminant = b**2 - 4 * a * c
    if not discriminant.is_positive:
        return [base]
    root = sp.sqrt(discriminant)
    pair = [symbols[0] - (-b + sign * root) / (2 * a) for sign in (-1, 1)]
    return [*([a] if a != 1 else []), *pair]


def factored_out(raw: Raw, divisor: Raw) -> Raw:
    """`raw` as `divisor` times the rest, the rest expanded: `2·x·(3·x+2)`."""
    rest = sp.expand(sp.cancel(raw / divisor))
    if rest == 1:
        return divisor
    return sp.Mul(*sp.Mul.make_args(divisor), rest, evaluate=False)


def collected(raw: Raw, variable: Raw) -> Raw:
    return sp.collect(sp.expand(raw), variable)


def exponentials_as_trig(raw: Raw) -> Raw:
    return sp.expand(raw.rewrite(sp.cos))


def trig_as_exponentials(raw: Raw) -> Raw:
    return sp.factor_terms(sp.expand(raw.rewrite(sp.exp)))


def relation_sides(raw: Raw) -> tuple[Raw, Raw] | None:
    """The two sides of an equation or an inequality, or None."""
    return (raw.lhs, raw.rhs) if isinstance(raw, sp.core.relational.Relational) else None


def with_sides(relation: Raw, left: Raw, right: Raw) -> Raw:
    """The same relation between two other sides, left as written."""
    return relation.func(left, right, evaluate=False)


def is_equation(raw: Raw) -> bool:
    return isinstance(raw, sp.Eq)


def is_inequality(raw: Raw) -> bool:
    return isinstance(raw, sp.StrictLessThan | sp.LessThan | sp.StrictGreaterThan | sp.GreaterThan)


def added_relation(first: Raw, second: Raw, left: Raw, right: Raw) -> Raw | None:
    """What follows of `left` and `right`, the sums of the sides of two inequalities the same way
    round: strict if either is. None where nothing follows."""
    up = (sp.StrictLessThan, sp.LessThan, sp.Eq)
    down = (sp.StrictGreaterThan, sp.GreaterThan, sp.Eq)
    for strict, loose, equal in (up, down):
        if all(isinstance(each, strict | loose | equal) for each in (first, second)):
            either = isinstance(first, strict) or isinstance(second, strict)
            return (strict if either else loose)(left, right, evaluate=False)
    return None


def turned_round(relation: Raw) -> Raw:
    """An inequality with its sign the other way and its sides where they are: `<` for `>`."""
    return relation.reversedsign.func(relation.lhs, relation.rhs, evaluate=False)


def on_each_side(function: Callable[[Raw], Raw], raw: Raw) -> Raw:
    """`function` of an expression, or of each side of an equation or an inequality."""
    sides = relation_sides(raw)
    if sides is None:
        return function(raw)
    return with_sides(raw, function(sides[0]), function(sides[1]))


def exchanged(relation: Raw) -> Raw:
    """A relation read the other way: `3>5·x-2` is `5·x-2<3`."""
    return relation.reversed


def heaviside(raw: Raw) -> Raw:
    """0 below 0, 1 above it and 1/2 at 0."""
    return sp.Heaviside(raw)


def dirac_delta(raw: Raw) -> Raw:
    return sp.DiracDelta(raw)


def laplace(expression: Raw, variable: Raw, parameter: Raw) -> Raw | None:
    """The Laplace transform; None when SymPy cannot do it."""
    if not isinstance(variable, sp.Symbol):
        return None
    time = sp.Dummy("t", positive=True)
    found = sp.laplace_transform(expression.subs(variable, time), time, parameter, noconds=True)
    if found.has(sp.LaplaceTransform, time):
        return None
    return sp.simplify(found)


def inverse_laplace(expression: Raw, variable: Raw, parameter: Raw) -> Raw | None:
    """The inverse Laplace transform for a positive `parameter`; None when SymPy cannot do
    it."""
    if not isinstance(variable, sp.Symbol):
        return None
    time = sp.Dummy("t", positive=True)
    found = sp.inverse_laplace_transform(expression, variable, time)
    if found.has(sp.InverseLaplaceTransform, variable):
        return None
    return sp.simplify(found).subs(time, parameter)


def inverse_fourier(expression: Raw, variable: Raw, parameter: Raw, n: int) -> Raw | None:
    """The function whose `fourier` transform with the same `n` is `expression`."""
    constants = _FOURIER.get(n)
    if constants is None or not isinstance(variable, sp.Symbol):
        return None
    a, b = constants
    scale = sp.sqrt(sp.Abs(b) / (2 * sp.pi) ** (1 - a))
    wave = sp.exp(-sp.I * b * variable * parameter)
    outside = sp.Abs(b) / (2 * sp.pi * scale)
    spikes, rest = sp.Integer(0), sp.Integer(0)
    for term in sp.Add.make_args(sp.expand(expression)):
        if term.has(sp.DiracDelta):
            spikes += sp.integrate(term * wave, (variable, -sp.oo, sp.oo))
        else:
            rest += term
    if spikes.has(sp.Integral, sp.DiracDelta):
        return None
    if rest == 0:
        return sp.simplify(outside * spikes)
    # ∫F(w)·ⅇ^(-ⅈ·b·w·x)dw is the pure mathematics transform (n = 1) of F at b·x
    found = fourier(rest, variable, b * parameter, 1)
    return None if found is None else sp.simplify(outside * (spikes + found))


def discrete_fourier(items: list[Raw], *, inverse: bool = False) -> list[Raw]:
    """The discrete Fourier transform, Σxₖ·ⅇ^(-2π·ⅈ·j·k/n), or its inverse (over n)."""
    size = len(items)
    turn = (2 if inverse else -2) * sp.pi * sp.I / size
    return [
        sp.expand(
            sum(item * sp.exp(turn * (j * k % size)) for k, item in enumerate(items))
            / (size if inverse else 1),
            complex=True,
        )
        for j in range(size)
    ]


def sequence_formula(xs: list[Raw], ys: list[Raw], variable: Raw) -> Raw:
    """The polynomial of least degree through the points."""
    return sp.expand(sp.interpolate(list(zip(xs, ys, strict=True)), variable))


def summed_from_one(formula: Raw, variable: Raw) -> Raw:
    """The sum of `formula` at 1, 2, … up to `variable`, expanded."""
    k = sp.Dummy("k", integer=True)
    return sp.expand(sp.summation(formula.subs(variable, k), (k, 1, variable)))


def matrix_rank(rows: list[list[Raw]]) -> int:
    return int(sp.Matrix(rows).rank())


def lu_parts(rows: list[list[Raw]]) -> tuple[list[list[Raw]], list[list[Raw]]] | None:
    """L, with ones on its diagonal, and U, with no row swapped; None for a matrix that needs
    a swap."""
    matrix = sp.Matrix(rows)
    lower, upper, swaps = matrix.LUdecomposition()
    return None if swaps else (lower.tolist(), upper.tolist())


def qr_parts(rows: list[list[Raw]]) -> tuple[list[list[Raw]], list[list[Raw]]]:
    """Q, with columns of length 1 at right angles, and R, exact."""
    q, r = sp.Matrix(rows).QRdecomposition()
    return sp.simplify(q).tolist(), sp.simplify(r).tolist()


def swapped(raw: Raw, first: Raw, second: Raw) -> Raw:
    """`raw` with two variables in each other's places, an equation's sides left as they are."""
    both = {first: second, second: first}
    if isinstance(raw, sp.core.relational.Relational):
        sides = (side.subs(both, simultaneous=True) for side in (raw.lhs, raw.rhs))
        return raw.func(*sides, evaluate=False)
    return raw.subs(both, simultaneous=True)


def least_trials(area: float, chance: float) -> int:
    """The least k ≥ 1 with 1-(1-chance)^k at least `area`."""
    if chance >= 1 or area <= chance:
        return 1
    guess = max(1, math.floor(math.log1p(-area) / math.log1p(-chance)) - 1)
    while -math.expm1(guess * math.log1p(-chance)) < area - 1e-12:
        guess += 1
    return guess


def hypergeometric_term(k: int, drawn: int, marked: int, size: int) -> Raw:
    """The chance of k marked in `drawn` taken without replacement from `size`, exact."""
    if k > marked or drawn - k > size - marked or k > drawn:
        return sp.Integer(0)
    ways = math.comb(marked, k) * math.comb(size - marked, drawn - k)
    return sp.Rational(ways, math.comb(size, drawn))


# ---- more matrices, series and logarithms (the TI-Nspire's Advanced and Series menus) ----------


def characteristic_polynomial(rows: list[list[Raw]], variable: Raw) -> Raw:
    """det(λ·I-A) with `variable` for λ, multiplied out."""
    return sp.expand(polynomial_value(sp.Matrix(rows).charpoly().all_coeffs(), variable))


def characteristic_at_matrix(rows: list[list[Raw]], point: list[list[Raw]]) -> list[list[Raw]]:
    """The characteristic polynomial of one matrix worked out at another, by Horner's rule."""
    matrix = sp.Matrix(point)
    unit = sp.eye(matrix.rows)
    total = sp.zeros(matrix.rows)
    for coefficient in sp.Matrix(rows).charpoly().all_coeffs():
        total = total * matrix + coefficient * unit
    return total.applyfunc(sp.expand).tolist()


type Rows = list[list[Raw]]


def lu_with_pivoting(rows: Rows, tolerance: Raw | None = None) -> tuple[Rows, Rows, Rows]:
    """L, U and P with L·U = P·matrix: L has ones on its diagonal, and down each column the row
    with the largest entry in size is swapped up (partial pivoting, as the Nspire's LU does).
    An entry with a variable in it is taken as larger than 0 and smaller than any number."""
    upper = sp.Matrix(rows)
    smallest = _ref_tolerance(upper, tolerance)
    if smallest is not None:
        upper = upper.applyfunc(sp.N)
    height, width = upper.shape
    lower, order = sp.eye(height), sp.eye(height)
    top = 0
    for column in range(width):
        if top >= height:
            break
        sizes = [(_size(upper[row, column]), row) for row in range(top, height)]
        largest = max(size for size, _ in sizes)
        rows_with_it = [row for size, row in sizes if size == largest]
        # of entries with a variable in them the last is taken, as the Reference Guide has it
        pivot = rows_with_it[-1 if upper[rows_with_it[0], column].free_symbols else 0]
        if largest <= (smallest or 0):
            top += 1
            continue
        if pivot != top:
            upper.row_swap(top, pivot)
            order.row_swap(top, pivot)
            for earlier in range(top):
                lower[top, earlier], lower[pivot, earlier] = (
                    lower[pivot, earlier],
                    lower[top, earlier],
                )
        for row in range(top + 1, height):
            factor = sp.simplify(upper[row, column] / upper[top, column])
            lower[row, top] = factor
            upper[row, :] = (upper[row, :] - factor * upper[top, :]).applyfunc(sp.simplify)
            upper[row, column] = sp.Integer(0)
        top += 1
    return lower.tolist(), upper.tolist(), order.tolist()


def orthogonal_factors(rows: Rows, tolerance: Raw | None = None) -> tuple[Rows, Rows]:
    """Q, with columns of length 1 at right angles, and R, upper triangular, with
    Q·R = matrix, by Gram-Schmidt. For more rows than columns Q has only as many columns as the
    matrix, and R as many rows (emulator run 14, BL6). A column that depends on the ones before
    it gives 0 on R's diagonal, and Q is filled up with any columns at right angles to the rest,
    each with its first nonzero entry positive."""
    matrix = sp.Matrix(rows)
    smallest = _ref_tolerance(matrix, tolerance)
    if smallest is not None:
        matrix = matrix.applyfunc(sp.N)
    height, width = matrix.shape
    columns: dict[int, Raw] = {}

    def left_over(vector: Raw) -> tuple[Raw, Raw]:
        """What is left of a vector at right angles to the columns so far, and its length."""
        for _ in range(1 if smallest is None else 2):  # twice, to clear a decimal's rounding
            for unit in columns.values():
                vector = vector - unit * unit.dot(vector)
        vector = vector.applyfunc(sp.simplify)
        return vector, sp.sqrt(sp.simplify(vector.dot(vector)))

    for column in range(min(height, width)):
        rest, length = left_over(matrix[:, column])
        if _size(length) > (smallest or 0):
            columns[column] = (rest / length).applyfunc(sp.simplify)
    size = min(height, width)
    for column in (c for c in range(size) if c not in columns):
        for axis in range(height):
            rest, length = left_over(sp.eye(height)[:, axis])
            if _size(length) > (1e-9 if smallest is not None else 0):
                unit = (rest / length).applyfunc(sp.simplify)
                first = next(entry for entry in unit if _size(entry) > 1e-12)  # noqa: PLR2004
                columns[column] = -unit if first.is_negative else unit
                break
    q = sp.Matrix.hstack(*(columns[c] for c in range(size)))
    r = sp.zeros(size, width)
    for row in range(size):
        for column in range(row, width):
            entry = sp.simplify(q[:, row].dot(matrix[:, column]))
            r[row, column] = (
                sp.Float(0)
                if smallest is not None and _size(entry) <= max(smallest, 1e-12)
                else entry
            )
    return q.tolist(), r.tolist()


_MOST_SERIES_TERMS = 24  # how far a series is taken to find its first terms


def _moved_to_zero(expression: Raw, variable: Raw, point: Raw) -> tuple[Raw, Raw, Raw]:
    """`expression` in a small positive t, t itself, and what t stands for: the distance from
    the point, or 1/variable for a point at infinity."""
    small = sp.Dummy("t", positive=True)
    if point in (sp.oo, -sp.oo):
        sign = 1 if point == sp.oo else -1
        return expression.subs(variable, sign / small), small, sign / variable
    return expression.subs(variable, point + small), small, variable - point


def _series_terms(moved: Raw, small: Raw, order: Raw) -> list[tuple[Raw, Raw]] | None:
    """The terms c·t^k of an expression in t up to t^order, as (k, c), lowest power first; None
    if it has no such series (an essential singularity)."""
    count = max(1, int(sp.ceiling(order)) + 1)
    while count <= _MOST_SERIES_TERMS + abs(int(sp.ceiling(order))):
        try:
            found = sp.series(moved, small, 0, count)
        except ValueError, TypeError, NotImplementedError, sp.PoleError, AttributeError:
            return None
        rest = found.getO()
        if rest is None or sp.simplify(sp.O(small**order, small).contains(rest)) is sp.true:
            break
        count += 2
    terms: dict[Raw, Raw] = {}
    for term in sp.Add.make_args(sp.expand(found.removeO())):
        if term == 0:
            continue
        coefficient, power = term.as_independent(small, as_Add=False)
        exponent = sp.powsimp(power).as_base_exp()[1] if power != 1 else sp.Integer(0)
        base = sp.powsimp(power).as_base_exp()[0] if power != 1 else small
        if base != small or not exponent.is_Rational:
            return None  # a logarithm of t, or t inside another function
        if exponent <= order:
            terms[exponent] = terms.get(exponent, sp.Integer(0)) + coefficient
    return sorted((k, c) for k, c in terms.items() if c != 0)


def generalized_series(expression: Raw, variable: Raw, order: Raw, point: Raw) -> Raw | None:
    """The power series about `point` up to degree `order`, with negative and fractional powers;
    None if there is none."""
    moved, small, distance = _moved_to_zero(expression, variable, point)
    terms = _series_terms(moved, small, order)
    if terms is None:
        return None
    return sp.Add(*(c * distance**k for k, c in terms))


def dominant_term(expression: Raw, variable: Raw, point: Raw) -> Raw | None:
    """The term of the power series about `point` that matters most near it; None if there is no
    such series."""
    if variable not in expression.free_symbols:
        return expression
    moved, small, distance = _moved_to_zero(expression, variable, point)
    for order in range(1, _MOST_SERIES_TERMS, 4):
        terms = _series_terms(moved, small, sp.Integer(order))
        if terms is None:
            return None
        if terms:
            power, coefficient = terms[0]
            return coefficient * distance**power
    return None


def logarithms_in(raw: Raw, base: Raw | None) -> Raw:
    """The logarithms of an expression as calls to a function called `ln`, or `log` with the
    base, for `▶ln` and `▶logbase`: SymPy itself would put the usual form back."""

    if base is None:
        return raw.replace(
            lambda part: isinstance(part, sp.log),
            lambda part: undefined_function("ln", (part.args[0],)),
        )
    in_base: dict[Raw, Raw] = {}
    for part in raw.atoms(sp.log):
        argument = part.args[0]
        in_base[part] = sp.Dummy() if argument != base else sp.Integer(1)
    # ln(a) is log(a,b)·ln(b); where the factors ln(b) do not cancel they are 1/log(ⅇ,b)
    scale = sp.Dummy(positive=True)
    changed = sp.simplify(raw.xreplace({part: new * scale for part, new in in_base.items()}))
    changed = changed.subs(scale, 1 / CommonLog(sp.E, base))
    back = {new: CommonLog(part.args[0], base) for part, new in in_base.items() if new != 1}
    return changed.xreplace(back)


def polar_angle(x: Raw, y: Raw, quarter: Raw | None = None) -> Raw:
    """The angle round from the x-axis to (x,y), in radians. With a variable, and a quarter
    turn in the document's unit, `90·sign(y)-tan⁻¹(x/y)` (Catalog run 9, `R▶Pθ`)."""
    if quarter is not None:
        return quarter * sp.sign(y) - sp.atan(x / y)
    return sp.nan if x.is_zero and y.is_zero else sp.atan2(y, x)


def is_rational(raw: Raw) -> bool:
    return bool(raw.is_Rational)


def is_infinite(raw: Raw) -> bool:
    return raw in (sp.oo, -sp.oo)


def central_quotient(ahead: Raw, behind: Raw, step: Raw) -> Raw:
    """(f(x+h)-f(x-h))/(2h); a polynomial multiplied out, so `centralDiff(x^2,x)` is `2.·x`."""
    top = ahead - behind
    if top.is_polynomial():
        return (sp.expand(top) / (2 * step)).expand()
    return top / (2 * step)


def numbers_at(expressions: list[Raw], symbols: list[Raw], values: list[float]) -> list[float]:
    """Expressions as real numbers with the symbols given values; a ValueError when one is not
    a real number there."""
    places = dict(zip(symbols, (sp.Float(value, 15) for value in values), strict=True))
    found: list[float] = []
    for expression in expressions:
        number = real_float(sp.N(expression.xreplace(places)))
        if number is None or not math.isfinite(number):
            raise ValueError(expression)
        found.append(number)
    return found


def complex_polynomial_roots(expression: Raw, variable: Raw) -> list[Raw]:
    """Every root of a polynomial, repeated by multiplicity: the real ones first, then the pairs
    `a-bⅈ, a+bⅈ` by real part. Roots with no exact form are decimals."""
    polynomial = sp.Poly(expression, variable)
    exact = sp.roots(polynomial)
    if sum(exact.values()) == polynomial.degree():
        found = [root for root, times in exact.items() for _ in range(times)]
        found = [sp.expand(root, complex=True) for root in found]
    else:
        found = polynomial.nroots(n=15, maxsteps=200)

    def place(root: Raw) -> tuple[bool, float, float, float]:
        number = complex(sp.N(root))
        size = abs(number.imag)
        real = size < 1e-12  # noqa: PLR2004
        return (not real, round(number.real, 9), round(size, 9), 0.0 if real else number.imag)

    return found if polynomial.free_symbols_in_domain else sorted(found, key=place)


def solution_values(condition: Raw, variables: list[Raw]) -> list[Raw] | None:
    """The right sides of `x=a or x=b`, or of `x=a and y=b or …` in the order of the
    variables; None when a part is not such an equation."""
    clauses = condition.args if isinstance(condition, sp.Or) else (condition,)
    found: list[Raw] = []
    for clause in clauses:
        parts = clause.args if isinstance(clause, sp.And) else (clause,)
        if not all(isinstance(part, sp.Eq) and part.lhs in variables for part in parts):
            return None
        values = {part.lhs: part.rhs for part in parts}
        found.extend(values[variable] for variable in variables if variable in values)
    return _sorted_roots(found) if len(variables) == 1 else found
