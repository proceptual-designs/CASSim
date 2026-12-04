"""The ClassPad's numbers (SDD-16 4.2; digest 3.2 and 5), with no SymPy, so the Graph & Table
screen can write coordinates without loading it (the UI does not; `format` adds the writer).

Number Format, for a non-negative decimal:
- Normal 1 (the default): 10 significant digits, in exponent form below 10⁻² or from 10¹⁰;
- Normal 2: the same, in exponent form below 10⁻⁹ or from 10¹⁰, and a plain decimal cut (not
  rounded) to 13 characters: `0.00066666666` for 6.666666667ᴇ-4 (ClassPad check 2, G1);
- Fix n: n decimal places; from 10¹⁰ Normal 1's exponent form, `1ᴇ+10`, with no fixed
  decimals (check 2, G1);
- Sci n: n significant digits, always in exponent form.
The exponent carries its sign (`2.5ᴇ+10`, `1.666666667ᴇ-3`), and a decimal shows no trailing
point. `floatN`, which the session asks for to keep a result's full value, is N significant digits
in Normal 1's form.
"""

from decimal import ROUND_HALF_UP, Decimal

SIGNIFICANT = 10
_EXPONENT_FROM = Decimal(10) ** 10
_NORMAL_BELOW = {"normal1": Decimal("1e-2"), "normal2": Decimal("1e-9")}
_NORMAL2_WIDTH = 13  # characters a Normal 2 decimal is cut to (our reading of G1's two values)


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
        if _rounded(value, SIGNIFICANT) >= _EXPONENT_FROM:  # `1ᴇ+10`, no fixed decimals (G1)
            return _exponent_form(value, SIGNIFICANT)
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
    width = _NORMAL2_WIDTH if number_format == "normal2" else None
    return _plain(rounded)[:width]
