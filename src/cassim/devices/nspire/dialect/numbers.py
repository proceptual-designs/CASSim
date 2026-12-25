"""The Nspire's Display digits: a number written under Float n or Fix n.

Kept apart from `format.py`, and free of SymPy, so the Graphs page (which runs where SymPy
is not loaded, decision 0027) can write its axis values the way results are written.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

_LARGEST_FIX = Decimal(10) ** 12
_ENGINEERING_STEP = 3
_ALL_DIGITS = 12


def _round_significant(value: Decimal, places: int) -> Decimal:
    step = Decimal(1).scaleb(value.adjusted() - places + 1)
    return value.quantize(step, ROUND_HALF_UP)


def _with_point(text: str) -> str:
    """TI shows a decimal point on every approximate number, as in `2.`."""
    return text if "." in text else f"{text}."


def _trimmed(value: Decimal) -> str:
    text = format(value, "f")
    return _with_point(text.rstrip("0") if "." in text else text)


def _float_text(value: Decimal, places: int) -> str:
    """Float n: n significant digits from 1 up; below 1, n decimal places down to 10^-n, so the
    zeros after the point count (`0.02666667` in Float 8); smaller still, scientific form.
    Emulator checks 5 and 6: `0.0000012` and `-0.0010101` in Float 8, `9.ᴇ-4` in Float 3."""
    smallest = Decimal(1).scaleb(-places)
    if smallest <= value < 1:
        return _trimmed(value.quantize(smallest, ROUND_HALF_UP))
    rounded = _round_significant(value, places)
    exponent = rounded.adjusted()
    if 0 <= exponent < places:
        return _trimmed(rounded)
    return f"{_trimmed(rounded.scaleb(-exponent))}ᴇ{exponent}"


def _fix_text(value: Decimal, places: int) -> str:
    step = Decimal(1).scaleb(-places)
    if step <= value < _LARGEST_FIX:
        return _with_point(format(value.quantize(step, ROUND_HALF_UP), "f"))
    rounded = _round_significant(value, places + 1)
    exponent = rounded.adjusted()
    mantissa = format(rounded.scaleb(-exponent).quantize(step), "f")
    return f"{_with_point(mantissa)}ᴇ{exponent}"


def _scaled_text(value: Decimal, places: int, *, engineering: bool, is_fix: bool) -> str:
    """Scientific form (one digit before the point) or engineering (exponent a multiple of 3),
    with `places` significant digits; Fix has one more, zeros and all, in both: `1.235ᴇ4` and
    `12.35ᴇ3` in Fix 3 (emulator run 13, AS2)."""
    rounded = _round_significant(value, places + 1 if is_fix else places)
    exponent = rounded.adjusted()
    if engineering:
        exponent -= exponent % _ENGINEERING_STEP
    mantissa = rounded.scaleb(-exponent)
    if is_fix:
        fixed = mantissa.quantize(Decimal(1).scaleb(min(0, mantissa.adjusted() - places)))
        return f"{_with_point(format(fixed, 'f'))}ᴇ{exponent}"
    return f"{_trimmed(mantissa)}ᴇ{exponent}"


def decimal_text(value: Decimal, digits: str, exp_format: str = "normal") -> str:
    """Show a non-negative decimal under a `floatN` or `fixN` display setting; plain
    `float` is all the digits, 12 (a guess: `simulator-todo.md`, AS1)."""
    is_fix = digits.startswith("fix")
    places = int(digits.removeprefix("fix" if is_fix else "float") or _ALL_DIGITS)
    if value == 0:
        zero = _with_point(format(Decimal(0).scaleb(-places), "f")) if is_fix else "0."
        return zero if exp_format == "normal" else f"{zero}ᴇ0"  # `0.ᴇ0` (run 13, AS3)
    if exp_format != "normal":
        engineering = exp_format == "engineering"
        return _scaled_text(value, places, engineering=engineering, is_fix=is_fix)
    return _fix_text(value, places) if is_fix else _float_text(value, places)
