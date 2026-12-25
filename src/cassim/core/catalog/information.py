"""Characters and strings, and what a variable holds: `char`, `ord`, `inString`, `format`,
`getType`, `getVarInfo`, `getLockInfo`, `getLangInfo`, `getPlatform`, `CopyVar`, `Lock` and
`unLock`."""

import re
from decimal import ROUND_HALF_UP, Decimal, localcontext

from cassim.core import ast, errors
from cassim.core.catalog.registry import Host, command, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.scope import Function
from cassim.core.settings import variable_key
from cassim.core.valueops import map_value, raw_of
from cassim.core.values import Cell, Expr, ListValue, MatrixValue, Shown, Str, Value, Void

_LAST_CHARACTER = 65535


@eager("char", 1)
def char(host: Host, args: list[Value]) -> Value:
    """The character with a Unicode number."""

    def one(value: Value) -> Value:
        code = cas.integer_value(raw_of(value))
        if code is None or not 0 <= code <= _LAST_CHARACTER:
            raise TIError(errors.DOMAIN)
        return Str(chr(code))

    return map_value(one, args[0])


@eager("ord", 1)
def ordinal(host: Host, args: list[Value]) -> Value:
    """The Unicode number of a string's first character."""

    def one(value: Value) -> Value:
        if not isinstance(value, Str):
            raise TIError(errors.DATA_TYPE)
        if not value.value:
            raise TIError(errors.DOMAIN)
        return Expr(cas.integer(ord(value.value[0])))

    return map_value(one, args[0])


@eager("inString", 2, 3)
def in_string(host: Host, args: list[Value]) -> Value:
    """`inString(source, wanted[, start])`: where `wanted` first is, from 1; 0 if nowhere."""
    source, wanted = args[0], args[1]
    if not isinstance(source, Str) or not isinstance(wanted, Str):
        raise TIError(errors.DATA_TYPE)
    start = cas.integer_value(raw_of(args[2])) if len(args) > 2 else 1  # noqa: PLR2004
    if start is None or start < 1:
        raise TIError(errors.DOMAIN)
    if start > len(source.value):
        return Expr(cas.integer(0))
    return Expr(cas.integer(source.value.find(wanted.value, start - 1) + 1))


# `format`'s codes: a letter, how many decimal places, then for G the mark between thousands,
# then R and the decimal mark
_FORMAT = re.compile(
    r"\s*(?:(?P<kind>[fse])(?P<places>\d*)|g(?P<grouped>\d*)(?P<mark>[^r\d])?)?"
    r"(?:,?\s*r(?P<point>.))?\s*",
    re.IGNORECASE,
)
_GROUP = 3
_DEFAULT_PLACES = 12
_MOST_PLACES = 300  # about the digits a number can have
_DIGITS = 2 * (_MOST_PLACES + 20)  # enough for the largest number to that many places


def _rounded(number: Decimal, places: str) -> str:
    """A number to so many decimal places, or its own digits when no number is given."""
    wanted = int(places) if places else _DEFAULT_PLACES
    if wanted > _MOST_PLACES:
        raise TIError(errors.DOMAIN)
    with localcontext(prec=_DIGITS):
        shown = format(number.quantize(Decimal(1).scaleb(-wanted), ROUND_HALF_UP), "f")
    return shown if places else shown.rstrip("0").rstrip(".")


def _with_power(number: Decimal, places: str, *, threes: bool) -> str:
    """Scientific, or engineering (a power that is a multiple of 3) with `threes`."""
    power = number.adjusted() if number else 0
    power -= power % _GROUP if threes else 0
    text = _rounded(number.scaleb(-power), places)
    limit = 10**_GROUP if threes else 10
    if abs(Decimal(text)) >= limit:  # rounded up to the next power: 9.996 to 2 places
        power += _GROUP if threes else 1
        text = _rounded(number.scaleb(-power), places)
    return f"{text}ᴇ{power}"


@eager("format", 1, 2)
def format_number(host: Host, args: list[Value]) -> Value:
    """`format(value[, code])`: a number as a string. The code is F, S, E or G (fixed,
    scientific, engineering, or fixed with a mark between thousands) and the decimal places;
    R and a character set the decimal mark."""
    code = args[1] if len(args) > 1 else Str("")
    if not isinstance(code, Str):
        raise TIError(errors.DATA_TYPE)
    value = cas.real_float(raw_of(args[0]))
    if value is None:
        raise TIError(errors.DATA_TYPE)
    read = _FORMAT.fullmatch(code.value)
    if read is None:
        raise TIError(errors.DOMAIN)
    number = Decimal(repr(value))
    kind = (read["kind"] or "").lower()
    if kind in ("s", "e"):
        text = _with_power(number, read["places"], threes=kind == "e")
    elif read["grouped"] is not None:
        whole, _, rest = _rounded(number, read["grouped"]).partition(".")
        sign = "-" if whole.startswith("-") else ""  # -0.5 has none left in its whole part
        whole = sign + f"{abs(int(whole)):,}".replace(",", read["mark"] or ",")
        text = f"{whole}.{rest}" if rest else whole
    elif kind == "f":
        text = _rounded(number, read["places"])
    else:
        text = host.text(args[0])
    if read["point"]:
        head, dot, tail = text.rpartition(".")
        text = f"{head}{read['point']}{tail}" if dot else text
    return Str(text)


def _type_of(value: Value | Function | None) -> str:
    if isinstance(value, Shown):
        value = value.value
    if value is None:
        return "NONE"
    if isinstance(value, Function):
        return "FUNC"
    if isinstance(value, ListValue):
        return "LIST"
    if isinstance(value, MatrixValue):
        return "MAT"
    if isinstance(value, Str):
        return "STR"
    number = isinstance(value, Expr) and cas.number_value(value.raw) is not None
    return "NUM" if number else "EXPR"


@lazy("getType", 1)
def get_type(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """What a variable holds: `"NUM"`, `"EXPR"`, `"LIST"`, `"MAT"`, `"STR"`, `"FUNC"`, or
    `"NONE"` for a name with no value."""
    (node,) = args
    if isinstance(node, ast.Name):
        name = variable_key(host.settings, node.text)
        held = host.lookup(name)
        return Str(_type_of(held if held is not None else host.stored(name)))
    return Str(_type_of(host.expr(node)))


@eager("getVarInfo", 0)
def get_variable_information(host: Host, args: list[Value]) -> Value:
    """The Problem's variables, one to a row: the name, its type, whether it is in a library
    (none is) and whether it is locked; `"NONE"` with no variables."""
    names = sorted(name for name in host.scope.names() if "." not in name)
    if not names:
        return Str("NONE")
    rows: list[tuple[Cell, ...]] = [
        (Str(name), Str(_type_of(host.scope.get(name))), Str("[]"), _lock_state(host, name))
        for name in names
    ]
    return MatrixValue(tuple(rows))


def _lock_state(host: Host, name: str) -> Expr:
    return Expr(cas.integer(int(name in host.scope.locked)))


@lazy("getLockInfo", 1)
def get_lock_information(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """1 when a variable is locked; 0 when it is not, or has no value."""
    (node,) = args
    if not isinstance(node, ast.Name):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    return _lock_state(host, variable_key(host.settings, node.text))


_SYSTEM_GROUPS = ("stat.", "tvm.")


def _lockable(host: Host, args: tuple[ast.Expr, ...]) -> list[str]:
    """The names `Lock` and `unLock` are given: a system variable cannot be either."""
    if not args:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    names: list[str] = []
    for node in args:
        if not isinstance(node, ast.Name):
            raise TIError(errors.VARIABLE_NAME_NEEDED)
        name = variable_key(host.settings, node.text)
        if name.casefold() == "ans" or name.casefold().startswith(_SYSTEM_GROUPS):
            raise TIError(errors.RESERVED_NAME)
        names.append(name)
    return names


@command("Lock")
def lock(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`Lock a, b`: nothing changes or deletes these until `unLock`. A list that a spreadsheet
    column holds is refused, as the column writes to it."""
    names = _lockable(host, args)
    if any(host.scope.get(name) is None for name in names):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    if any(name in host.scope.lists or name in host.scope.read_only for name in names):
        raise TIError(errors.VARIABLE_IN_USE)
    host.scope.lock(names)
    return Void()


@command("unLock")
def unlock(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    host.scope.unlock(_lockable(host, args))
    return Void()


@eager("getLangInfo", 0)
def get_language(host: Host, args: list[Value]) -> Value:
    """The short name of the language in use."""
    return Str("en")


@eager("getPlatform", 0)
def get_platform(host: Host, args: list[Value]) -> Value:
    """The kind of device: a computer, as the Teacher Software answers."""
    return Str("dt")


@command("CopyVar")
def copy_variable(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`CopyVar from, to`: the second name gets the first one's value or function."""
    if len(args) != 2:  # noqa: PLR2004
        raise TIError(errors.TOO_FEW_ARGUMENTS if len(args) < 2 else errors.TOO_MANY_ARGUMENTS)  # noqa: PLR2004
    source, target = args
    if not isinstance(source, ast.Name):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    held = host.stored(variable_key(host.settings, source.text))
    if held is None:
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    host.store(target, held)
    return Void()
