"""Control functions that choose what to evaluate."""

from cassim.core import ast, errors
from cassim.core.catalog.registry import Host, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import Settings
from cassim.core.valueops import raw_of
from cassim.core.values import Bool, Expr, ListValue, Raw, Shown, Value

# `when(condition, then, otherwise, unknown)` has two arguments after `then`.
_WITH_UNKNOWN = 2


@lazy("when", 2, 4)
def when(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`when(condition, then[, otherwise[, unknown]])`: only the branch that is chosen is run.

    That is what lets a recursive definition such as `u(n):=when(n=1,2,u(n-1)+3)` end.
    """
    test, then, *rest = args
    condition = host.expr(test)
    truth = condition.value if isinstance(condition, Bool) else cas.truth(raw_of(condition))
    if truth is True:
        return host.expr(then)
    if truth is False:
        return host.expr(rest[0]) if rest else Expr(cas.constant("undef"))
    if len(rest) == _WITH_UNKNOWN:
        return host.expr(rest[1])
    # Undecided because the condition is symbolic: keep the choice for later.
    otherwise = raw_of(host.expr(rest[0])) if rest else None
    return Expr(cas.when(raw_of(condition), raw_of(host.expr(then)), otherwise))


@lazy("piecewise", 1, None)
def piecewise(host: Host, args: tuple[ast.Expr, ...]) -> Value:
    """`piecewise(value1, condition1, value2, condition2, ..., [otherwise])`, the piecewise
    template: the first piece whose condition is true. Only the piece chosen is run; no piece
    true gives `undef`; symbolic conditions keep the rest of the choice for later."""
    undecided: list[tuple[Raw, Raw]] = []
    otherwise: Raw | None = None
    for start in range(0, len(args), 2):
        value_node, *condition_node = args[start : start + 2]
        if not condition_node:  # a last value without a condition: otherwise
            otherwise = raw_of(host.expr(value_node))
            break
        condition = host.expr(condition_node[0])
        truth = condition.value if isinstance(condition, Bool) else cas.truth(raw_of(condition))
        if truth is False:
            continue
        if truth is True:
            if not undecided:
                return host.expr(value_node)
            otherwise = raw_of(host.expr(value_node))
            break
        undecided.append((raw_of(host.expr(value_node)), raw_of(condition)))
    if not undecided:
        return Expr(otherwise) if otherwise is not None else Expr(cas.constant("undef"))
    return Expr(cas.piecewise(undecided, otherwise))


# `getMode`'s settings, by mode number: Display Digits, Angle, Exponential Format, Real or
# Complex, Auto or Approximate, Vector Format, Base and Unit System (Reference Guide, getMode)
_MODES = 8
_ANGLES = {"radian": 1, "degree": 2, "gradian": 3}
_FORMATS = {"normal": 1, "scientific": 2, "engineering": 3}
_DOMAINS = {"real": 1, "rectangular": 2, "polar": 3}
_VECTORS = {"rectangular": 1, "cylindrical": 2, "spherical": 3}
_BASES = {"decimal": 1, "hex": 2, "binary": 3}
_CALCS = {"auto": 1, "approximate": 2, "exact": 3}
_FIX_BASE = 14  # Fix 0 is 14 and Fix 12 is 26 (Float is 1, Float 1 to Float 12 are 2 to 13)


def _digits_code(digits: str) -> int:
    """Float is 1, Float n is n+1 (Float 8 is 9: Catalog run 9, part F) and Fix n is 14+n."""
    if digits.startswith("fix"):
        return _FIX_BASE + int(digits[3:])
    places = digits.removeprefix("float")
    return int(places) + 1 if places else 1


def _mode_settings(settings: Settings) -> list[int]:
    """The setting number of each mode, 1 to 8. Unit System is not a setting in CASSim:
    SI, its first choice."""
    return [
        _digits_code(settings.digits),
        _ANGLES.get(settings.angle, 1),
        _FORMATS.get(settings.exp_format, 1),
        _DOMAINS.get(settings.domain, 1),
        _CALCS.get(settings.calc, 1),
        _VECTORS.get(settings.vector, 1),
        _BASES.get(settings.base, 1),
        1,
    ]


@eager("getMode", 1)
def get_mode(host: Host, args: list[Value]) -> Value:
    """`getMode(n)`: the number of mode n's setting; `getMode(0)` lists every mode and its
    setting in pairs, `{1,9,2,1,…}` (Catalog run 9, part F)."""
    number = cas.integer_value(raw_of(args[0]))
    codes = _mode_settings(host.settings)
    if number == 0:
        pairs = [code for mode, setting in enumerate(codes, 1) for code in (mode, setting)]
        return ListValue(tuple(_whole(code) for code in pairs))
    if number is None or not 1 <= number <= _MODES:
        raise TIError(errors.DOMAIN)
    return _whole(codes[number - 1])


# What each mode is called in the settings, with its choices by number: `setMode(2,1)`
_CHOICES: dict[int, tuple[str, dict[str, int]]] = {
    2: ("angle", _ANGLES),
    3: ("exp_format", _FORMATS),
    4: ("domain", _DOMAINS),
    5: ("calc", _CALCS),
    6: ("vector", _VECTORS),
    7: ("base", _BASES),
}
_DIGITS = 1
_UNITS = 8  # SI only (`_mode_settings`)
_SETTINGS = {_digits_code(name): name for name in ("float", *(f"float{n}" for n in range(1, 13)))}
_SETTINGS |= {_digits_code(f"fix{n}"): f"fix{n}" for n in range(13)}


def _mode_change(mode: int | None, code: int | None) -> dict[str, str]:
    """The change of settings that a pair of numbers asks for."""
    if mode == _DIGITS and code in _SETTINGS:
        return {"digits": _SETTINGS[code]}
    if mode == _UNITS and code == 1:
        return {}
    name, choices = _CHOICES.get(mode or 0, ("", {}))
    chosen = [choice for choice, number in choices.items() if number == code]
    if not chosen:
        raise TIError(errors.DOMAIN)
    return {name: chosen[0]}


@eager("setMode", 1, 2)
def set_mode(host: Host, args: list[Value]) -> Value:
    """`setMode(mode,setting)` or `setMode({mode,setting,…})`: changes modes until the function
    or program ends, and gives the settings they had, to put back with another setMode."""
    pairs = args[0]
    if len(args) == 1 and not isinstance(pairs, ListValue):
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    items = pairs.items if isinstance(pairs, ListValue) else tuple(args)
    if len(items) % 2:
        raise TIError(errors.DIMENSION)
    codes = [cas.integer_value(raw_of(item)) for item in items]
    before = _mode_settings(host.settings)
    changes: dict[str, str] = {}
    old: list[int] = []
    for mode, code in zip(codes[::2], codes[1::2], strict=True):
        changes |= _mode_change(mode, code)
        assert mode is not None  # `_mode_change` refuses it
        old += [mode, before[mode - 1]]
    host.change_modes(changes)
    if len(args) == 1:
        return ListValue(tuple(_whole(code) for code in old))
    return _whole(old[1])


def _whole(code: int) -> Value:
    """A mode's number, shown as a whole number even in Approximate mode: `16`, not `16.`
    (emulator run 10, R10-O9)."""
    return Shown(Expr(cas.integer(code)), str(code))
