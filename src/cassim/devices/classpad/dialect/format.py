"""The ClassPad's writing rules (SDD-16 4.2; digest 3.2 and 5): its numbers and the shared writer
(`core.writer`) with its conventions.

Number Format: see `numbers`.
"""

from decimal import Decimal

from cassim.core import writer
from cassim.core.settings import Settings
from cassim.core.values import Value
from cassim.devices.classpad.dialect.conventions import CONVENTIONS
from cassim.devices.classpad.dialect.numbers import decimal_text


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
