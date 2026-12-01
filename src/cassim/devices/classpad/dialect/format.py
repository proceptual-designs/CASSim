"""The ClassPad's writing rules (SDD-16 4.2; digest 3.2 and 5): its numbers and the shared writer
(`core.writer`) with its conventions.

Number Format, for a non-negative decimal:
- Normal 1 (the default): 10 significant digits, in exponent form below 10⁻² or from 10¹⁰;
- Normal 2: the same, in exponent form below 10⁻⁹ or from 10¹⁰;
- Fix n: n decimal places, in exponent form from 10¹⁰ (our reading);
- Sci n: n significant digits, always in exponent form.
The exponent carries its sign (`2.5ᴇ+10`, `1.666666667ᴇ-3`), and a decimal shows no trailing
point. `floatN`, which the session asks for to keep a result's full value, is N significant digits
in Normal 1's form.
"""

from decimal import ROUND_HALF_UP, Decimal

from cassim.core import writer
from cassim.core.settings import Settings
from cassim.core.values import Value
from cassim.devices.classpad.dialect.conventions import CONVENTIONS

SIGNIFICANT = 10
_EXPONENT_FROM = Decimal(10) ** 10
_NORMAL_BELOW = {"normal1": Decimal("1e-2"), "normal2": Decimal("1e-9")}


def _rounded(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(value.adjusted() - places + 1), ROUND_HALF_UP)


def _plain(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _exponent_form(value: Decimal, places: int, *, keep_zeros: bool = False) -> str:
    rounded = _rounded(value, places)
    exponent = rounded.adjusted()
    mantissa = rounded.scaleb(-exponent)
    shown = (
        format(mantissa.quantize(Decimal(1).scaleb(1 - places)), "f")
        if keep_zeros
        else _plain(mantissa)
    )
    return f"{shown}ᴇ{'+' if exponent >= 0 else '-'}{abs(exponent)}"


def decimal_text(value: Decimal, number_format: str) -> str:
    """A non-negative decimal under a Number Format: normal1, normal2, fixN, sciN (or floatN)."""
    if number_format.startswith("fix"):
        places = int(number_format[3:])
        if value >= _EXPONENT_FROM:  # our reading of Casio's Fix: exponent form, n decimals
            return _exponent_form(value, places + 1, keep_zeros=True)
        return format(value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP), "f")
    if number_format.startswith("sci"):
        return _exponent_form(value, max(1, int(number_format[3:])), keep_zeros=True)
    places = int(number_format[5:]) if number_format.startswith("float") else SIGNIFICANT
    if value == 0:
        return "0"
    below = _NORMAL_BELOW.get(number_format, _NORMAL_BELOW["normal1"])
    rounded = _rounded(value, places)  # the form follows the value as shown
    if rounded < below or rounded >= _EXPONENT_FROM:
        return _exponent_form(value, places)
    return _plain(rounded)


def numbers(value: Decimal, settings: Settings) -> str:
    """The ClassPad's number writer, for `core.writer`."""
    return decimal_text(value, settings.digits)


def to_text(value: Value, settings: Settings) -> str:
    return writer.text(value, settings, CONVENTIONS, numbers)


def to_latex(value: Value, settings: Settings | None = None, *, logic_symbols: bool = False) -> str:
    return writer.latex(value, CONVENTIONS, settings, numbers, logic_symbols=logic_symbols)


_ASCII = str.maketrans(
    {"ⅇ": "@e", "ⅈ": "@i", "ᴇ": "@E", "π": "pi", "√": "sqrt", "≤": "<=", "≥": ">=",
     "≠": "<>", "→": "=>", "∠": "@<", "∞": "infinity"}
)  # fmt: skip


def to_ascii(text: str) -> str:
    """Respell canonical text so that it can be typed on a plain keyboard."""
    return text.translate(_ASCII)
