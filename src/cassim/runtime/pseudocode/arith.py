"""The numeric tower (integer, rational, real, complex), string operations and display.

Number modes (dialect section 8): Approx makes every `/` a real; Auto keeps integers and fractions
exact while a decimal literal makes a real; Exact also reads decimal literals as fractions.
Irrational results (`sqrt(2)`, `sin(1)`) are reals in every mode.
"""

import math
import operator
from collections.abc import Callable
from fractions import Fraction
from typing import Any, TypeGuard, TypeIs

from cassim.runtime.pseudocode import exact_complex
from cassim.runtime.pseudocode.algebra import Expression, algebra_of
from cassim.runtime.pseudocode.errors import PseudocodeRuntimeError
from cassim.runtime.pseudocode.exact_complex import Exact, Gaussian
from cassim.runtime.pseudocode.settings import Settings

type Real = int | Fraction | float
type Complex = complex | Gaussian  # decimal parts, or exact ones
type Number = Real | Complex

MINUS = "−"
CHOOSE_COMPLEX = "; choose Complex to allow it"  # after "Real domain" in an error


def is_number(v: object) -> TypeGuard[Number]:
    return isinstance(v, int | Fraction | float | complex | Gaussian) and not isinstance(v, bool)


def is_complex(v: object) -> TypeIs[Complex]:
    return isinstance(v, complex | Gaussian)


def norm(v: Number) -> Number:
    """A fraction with denominator 1 is an integer; a zero imaginary part leaves a real."""
    if isinstance(v, Fraction) and v.denominator == 1:
        return int(v.numerator)
    return exact_complex.collapsed(v) if isinstance(v, complex) else v


def parse_literal(text: str, settings: Settings) -> Number:
    if "." in text or "E" in text or "e" in text:
        if settings.number == "exact":
            return norm(Fraction(text))
        return float(text)
    return int(text)


def type_name(v: object) -> str:
    if isinstance(v, bool):
        return "a true/false value"
    if isinstance(v, str):
        return "text"
    if isinstance(v, list):
        return "a list"
    if is_number(v):
        return "a number"
    return f"the expression {v.text}" if isinstance(v, Expression) else "a function"


def _numbers(op: str, a: object, b: object) -> tuple[Number, Number]:
    if is_number(a) and is_number(b):
        return a, b
    raise PseudocodeRuntimeError(f"cannot apply {op} to {type_name(a)} and {type_name(b)}")


def _reals(op: str, a: object, b: object) -> tuple[Real, Real]:
    x, y = _numbers(op, a, b)
    if is_complex(x) or is_complex(y):
        raise PseudocodeRuntimeError(f"{op} needs real numbers")
    return x, y


def _plain(x: Number) -> Real | complex:
    """A number Python's own operators take: an exact complex number as a decimal one."""
    return complex(x) if isinstance(x, Gaussian) else x


def _combine(
    x: Number,
    y: Number,
    exact: Callable[[Exact, Exact], Exact],
    plain: Callable[[Any, Any], Number],
) -> Number:
    if isinstance(x, Gaussian) or isinstance(y, Gaussian):
        if not isinstance(x, float | complex) and not isinstance(y, float | complex):
            return exact(x, y)
        x, y = _plain(x), _plain(y)
    return norm(plain(x, y))


def add(a: object, b: object) -> object:
    if isinstance(a, str) and isinstance(b, str):
        return a + b
    if isinstance(a, list) and isinstance(b, list):
        return a + b
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("+", a, b)
    x, y = _numbers("+", a, b)
    return _combine(x, y, exact_complex.add, operator.add)


def sub(a: object, b: object) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("-", a, b)
    x, y = _numbers("-", a, b)
    return _combine(x, y, exact_complex.sub, operator.sub)


def mul(a: object, b: object) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("*", a, b)
    x, y = _numbers("×", a, b)
    return _combine(x, y, exact_complex.mul, operator.mul)


def div(a: object, b: object, settings: Settings) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("/", a, b)
    x, y = _numbers("÷", a, b)
    if y == 0:
        raise PseudocodeRuntimeError("division by zero")
    if settings.number != "approx":
        if isinstance(x, int | Fraction) and isinstance(y, int | Fraction):
            return norm(Fraction(x) / Fraction(y))
        return _combine(x, y, exact_complex.div, operator.truediv)
    return norm(_plain(x) / _plain(y))


def floordiv(a: object, b: object) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("div", a, b)
    x, y = _reals("div", a, b)
    if y == 0:
        raise PseudocodeRuntimeError("division by zero")
    return norm(x // y)


def mod(a: object, b: object) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("mod", a, b)
    x, y = _reals("mod", a, b)
    if y == 0:
        raise PseudocodeRuntimeError("division by zero")
    return norm(x % y)


def neg(a: object) -> object:
    if isinstance(a, Expression):
        return a.algebra.combine("*", -1, a)
    if not is_number(a):
        raise PseudocodeRuntimeError(f"cannot negate {type_name(a)}")
    return norm(-a)


def power(a: object, b: object, settings: Settings) -> object:
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.combine("^", a, b)
    x, y = _numbers("^", a, b)
    try:
        return _power(x, y, settings)
    except ZeroDivisionError:
        raise PseudocodeRuntimeError("division by zero") from None
    except OverflowError:
        raise PseudocodeRuntimeError("the result of ^ is too large") from None


def _power(a: Number, b: Number, settings: Settings) -> Number:
    if isinstance(a, int | Fraction) and isinstance(b, int):
        if b >= 0 and isinstance(a, int):
            return a**b
        if settings.number == "approx":
            return float(a) ** b
        return norm(Fraction(a) ** b)
    if isinstance(b, Fraction):
        if b.denominator == 1:
            return _power(a, int(b.numerator), settings)
        b = float(b)
    if isinstance(a, Gaussian) and isinstance(b, int) and (b >= 0 or settings.number != "approx"):
        return exact_complex.power(a, b)
    real_inputs = not (is_complex(a) or is_complex(b))
    result = _plain(a) ** _plain(b)
    if isinstance(result, complex) and real_inputs and not settings.complex_domain:
        raise PseudocodeRuntimeError(
            f"the result is not a real number (Real domain{CHOOSE_COMPLEX})"
        )
    return norm(result)


_ORDER: dict[str, Callable[[Real, Real], bool]] = {
    "<": operator.lt,
    ">": operator.gt,
    "≤": operator.le,
    "≥": operator.ge,
}


def compare(op: str, a: object, b: object) -> bool | Expression:
    """Whether the comparison holds; or, with a letter that has no value, the equation or
    inequality itself, which a calculator's command such as `solve` can take."""
    if (algebra := algebra_of(a, b)) is not None:
        return algebra.compare(op, a, b)
    if op == "=":
        return _equal(a, b)
    if op == "≠":
        return not _equal(a, b)
    if isinstance(a, str) and isinstance(b, str):
        return {"<": a < b, ">": a > b, "≤": a <= b, "≥": a >= b}[op]
    if not (is_number(a) and is_number(b)):
        raise PseudocodeRuntimeError(f"cannot compare {type_name(a)} with {type_name(b)}")
    x, y = _reals("comparison", a, b)
    return _ORDER[op](x, y)


def _equal(a: object, b: object) -> bool:
    if (algebra := algebra_of(a, b)) is not None:  # inside a list
        return algebra.compare("=", a, b) is True
    if is_number(a) and is_number(b):
        return a == b
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b, strict=True))
    return False


def truthy(v: object) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, Expression):
        raise PseudocodeRuntimeError(f"cannot tell whether {v.text} is true: a name has no value")
    raise PseudocodeRuntimeError(f"a condition must be true or false, not {type_name(v)}")


def real_value(name: str, v: object) -> Real:
    """`v` as a real number, or an error saying what `name` needed."""
    if is_number(v) and not is_complex(v):
        return v
    if isinstance(v, Expression) and (number := v.algebra.number(v.value)) is not None:
        return number  # √2, π
    raise PseudocodeRuntimeError(f"{name} needs a real number")


def round_half_up(x: Real, digits: int = 0) -> Number:
    """School rounding: halves go away from zero (Python's round() is banker's rounding)."""
    scale = Fraction(10) ** digits
    exact = Fraction(x) * scale
    r = math.floor(abs(exact) + Fraction(1, 2))
    value = Fraction(r if exact >= 0 else -r) / scale
    return norm(value) if digits <= 0 else float(value)


# ---------------------------------------------------------------------------------------- display


def format_float(x: float, display: int | str) -> str:
    if math.isnan(x):
        return "undef"
    if math.isinf(x):
        return "∞" if x > 0 else "-∞"
    s = repr(x) if display == "full" else f"{x:.{display}g}"
    if "e" in s:
        mantissa, exponent = s.split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0")
        else:
            mantissa += "."
        return f"{mantissa}ᴇ{int(exponent)}"
    if "." in s:
        return s.rstrip("0")
    return s + "."  # a whole real keeps its point, so 5. differs from the integer 5


# A decimal part this many times smaller than the other is rounding error, as in ⅇ^(ⅈπ), which is
# -1 + 1.2ᴇ-16ⅈ in decimals: it is left out of what is shown, and kept in the value.
_NEGLIGIBLE = 1e-14


def _format_complex(z: Complex, display: int | str) -> str:
    """`5+5ⅈ`, `-ⅈ`, `1/2+3ⅈ/4` (exact), `0.5-2.ⅈ` (decimals); a part that is zero is left out."""
    if isinstance(z, Gaussian):
        real = "" if z.re == 0 else str(z.re)
        size = Fraction(abs(z.im))
        imaginary = "ⅈ" if size.numerator == 1 else f"{size.numerator}ⅈ"
        if size.denominator != 1:
            imaginary += f"/{size.denominator}"
        negative = z.im < 0
    else:
        a, b = abs(z.real), abs(z.imag)
        if display != "full" and b < a * _NEGLIGIBLE and math.isfinite(a):
            return format_float(z.real, display)
        hidden = a == 0 or (display != "full" and a < b * _NEGLIGIBLE and math.isfinite(b))
        real = "" if hidden else format_float(z.real, display)
        imaginary = f"{format_float(b, display)}ⅈ"
        negative = math.copysign(1, z.imag) < 0
    sign = "-" if negative else "+" if real else ""
    return f"{real}{sign}{imaginary}"


def format_value(v: object, settings: Settings, *, minus: str = "-") -> str:
    """`v` as text. `minus` is the sign written on numbers (text is never altered)."""
    try:
        return _format_value(v, settings, minus)
    except ValueError:  # Python writes out whole numbers of up to 4,300 digits
        raise PseudocodeRuntimeError("a number is too large") from None


def _format_value(v: object, settings: Settings, minus: str) -> str:
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        return v
    if isinstance(v, list):  # as Python shows a list: strings in single quotes
        items = (
            f"'{x}'" if isinstance(x, str) else format_value(x, settings, minus=minus) for x in v
        )
        return "[" + ", ".join(items) + "]"
    if isinstance(v, int):
        text = str(v)
    elif isinstance(v, Fraction):
        text = f"{v.numerator}/{v.denominator}"
    elif isinstance(v, float):
        text = format_float(v, settings.display)
    elif is_complex(v):
        text = _format_complex(v, settings.display)
    elif isinstance(v, Expression):
        text = v.text
    else:
        return str(getattr(v, "describe", lambda: "function")())
    return text if minus == "-" else text.replace("-", minus)
