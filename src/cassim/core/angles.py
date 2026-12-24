"""Conversions between the document's angle unit and radians."""

from cassim.core.compat import sympy_adapter as cas
from cassim.core.settings import Angle
from cassim.core.values import Raw

# How many of each unit make a half turn.
_HALF_TURN = {Angle.DEGREE: 180, Angle.GRADIAN: 200}


def to_radians(raw: Raw, unit: Angle) -> Raw:
    half_turn = _HALF_TURN.get(unit)
    return raw if half_turn is None else raw * cas.pi / half_turn


def from_radians(raw: Raw, unit: Angle) -> Raw:
    half_turn = _HALF_TURN.get(unit)
    return raw if half_turn is None else raw * half_turn / cas.pi


def trig_to_radians(raw: Raw, unit: Angle) -> Raw:
    """Trig of a variable, held in the document's unit, as calculus needs it."""
    half_turn = _HALF_TURN.get(unit)
    return raw if half_turn is None else cas.trig_to_radians(raw, half_turn)


def trig_from_radians(raw: Raw, unit: Angle) -> Raw:
    half_turn = _HALF_TURN.get(unit)
    return raw if half_turn is None else cas.trig_from_radians(raw, half_turn)


def substitute(raw: Raw, variable: Raw, value: Raw, unit: Angle) -> Raw:
    """`raw` with `value` for `variable`: `cos(x)|x=90` in Degree mode is 0."""
    if unit not in _HALF_TURN:
        return cas.substitute(raw, variable, value)
    found = cas.substitute(trig_to_radians(raw, unit), variable, trig_to_radians(value, unit))
    return trig_from_radians(found, unit)


def shown(raw: Raw, unit: Angle) -> Raw:
    """`raw` as it is written: trig of a number in the document's unit, `sin(1)+1`."""
    half_turn = _HALF_TURN.get(unit)
    return raw if half_turn is None else cas.number_trig_as_typed(raw, half_turn)


def convert(raw: Raw, unit: Angle, target: Angle) -> Raw:
    """Convert an angle typed in `unit` to `target`."""
    return raw if unit == target else from_radians(to_radians(raw, unit), target)
