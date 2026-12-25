"""Typed Value union: Expr, Str, Bool, List, Matrix, Void, Unevaluated and Shown.

Numbers, symbolic expressions and relations are all `Expr`, which holds a SymPy object that only
`compat/sympy_adapter.py` may look inside. Unit values arrive with the catalog (M1d).
"""

from dataclasses import dataclass
from typing import Any

type Raw = Any


@dataclass(frozen=True, slots=True)
class Expr:
    raw: Raw


@dataclass(frozen=True, slots=True)
class Str:
    value: str


@dataclass(frozen=True, slots=True)
class Bool:
    value: bool


@dataclass(frozen=True, slots=True)
class Unevaluated:
    """A call to a name that is not a function, kept as typed because an argument is a list,
    matrix or string. Calls with plain arguments are symbolic expressions instead."""

    name: str
    args: tuple[Value, ...]


@dataclass(frozen=True, slots=True)
class Shown:
    """A number that prints differently from its usual form: `0hFF`, `30°30'`, `2+1/3`.

    Arithmetic and comparison use `value`; only printing uses `text`, and `latex` in the 2D
    display when it is given (the powers of `factor(360)`). `decimal` is the pair for the same
    thing made approximate with ctrl+Enter, `(2.)^3*(3.)^2*5.`.
    """

    value: Value
    text: str
    latex: str = ""
    decimal: tuple[str, str] | None = None


@dataclass(frozen=True, slots=True)
class Void:
    """What a statement with nothing to show returns; the calculator prints `Done`."""


@dataclass(frozen=True, slots=True)
class Empty:
    """An empty (void) element, typed `_` or `void` and shown `_`: a gap in a list or a blank
    spreadsheet cell. Most calculations with it give `_`; the list statistics skip it."""


@dataclass(frozen=True, slots=True)
class ListValue:
    items: tuple[Value, ...]


type Cell = Expr | Str | Empty
"""A matrix cell. Strings are allowed because `stat.results` mixes labels and numbers."""


@dataclass(frozen=True, slots=True)
class MatrixValue:
    rows: tuple[tuple[Cell, ...], ...]


type Value = Expr | Str | Bool | ListValue | MatrixValue | Void | Empty | Unevaluated | Shown
