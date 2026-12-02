"""The Nspire's own writing rules: its numbers (Float n, Fix n, scientific and engineering), its
ASCII spellings for the REPL, and the shared writer (`core.writer`) with its conventions."""

import re
from decimal import Decimal

from cassim.core import writer
from cassim.core.settings import Settings
from cassim.core.values import Value
from cassim.devices.nspire.dialect.conventions import CONVENTIONS
from cassim.devices.nspire.dialect.numbers import decimal_text

# Fix mode keeps fixed form up to this size.

# Canonical text is Unicode, which the GUI shows directly. These are TI's own keyboard spellings
# (CAS guide 3.2, pp. 164-165), for the REPL.
_ASCII = str.maketrans(
    {
        "ⅇ": "@e",
        "ⅈ": "@i",
        "ᴇ": "@E",
        "π": "pi",
        "√": "sqrt",
        "≤": "<=",
        "≥": ">=",
        "≠": "/=",
        "→": "->",
        "▶": "@>",
        "⇒": "=>",
        "⇔": "<=>",
        "ᵀ": "@t",
        "ʳ": "@r",
        "ᵍ": "@g",
        "°": "@d",
        "∠": "@<",
        "∞": "infinity",
    }
)
# String contents must not change, and the `"` of 45" does not open a string.
_LITERAL_RE = re.compile(r"""([0-9.]+°[0-9.]+'(?:[0-9.]+")?|"[^"]*")""")


_INVERSE_RE = re.compile(r"([a-z]+)⁻¹")


def to_ascii(text: str) -> str:
    """Respell canonical text so that it can be typed on a plain keyboard.

    The result reads back as the same entry, because the lexer accepts every spelling used here.
    """
    parts = _LITERAL_RE.split(text)
    return "".join(p if p.startswith('"') else _spell(p) for p in parts)


def _spell(text: str) -> str:
    return _INVERSE_RE.sub(r"arc\1", text).translate(_ASCII)


def numbers(value: Decimal, settings: Settings) -> str:
    """The Nspire's number writer, for `core.writer`."""
    return decimal_text(value, settings.digits, settings.exp_format)


def to_text(value: Value, settings: Settings) -> str:
    """Show a value as TI linear text in canonical Unicode."""
    return writer.text(value, settings, CONVENTIONS, numbers)


def to_pretty(value: Value, settings: Settings, *, unicode: bool = True) -> str:
    """Show a value in two dimensions, like SymPy's `pprint`; `unicode=False` draws in ASCII."""
    return writer.drawing(value, settings, CONVENTIONS, numbers, unicode=unicode)


def to_latex(value: Value, settings: Settings | None = None, *, logic_symbols: bool = False) -> str:
    return writer.latex(value, CONVENTIONS, settings, numbers, logic_symbols=logic_symbols)
