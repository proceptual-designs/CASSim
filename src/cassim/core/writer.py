"""Write a value as a dialect does: linear text, a 2D drawing, or LaTeX (SDD-16 3.1).

The machinery is shared; what differs between devices is data. A dialect's formatter passes its
`Conventions` (names, symbols, the order of terms and factors, its words for Done, true and false)
and its number writer (the Nspire's Float n and Fix n, the ClassPad's Normal 1 and Fix n). The
syntax tree a result becomes is the parser's, so the AST printer (`ast` and `pretty`) decides the
parentheses.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from cassim.core import angles, ast, pretty
from cassim.core.compat import sympy_adapter as cas
from cassim.core.conventions import Conventions
from cassim.core.settings import Settings
from cassim.core.values import (
    Bool,
    Empty,
    Expr,
    ListValue,
    Shown,
    Str,
    Unevaluated,
    Value,
    Void,
)

# A dialect's number writer: a non-negative decimal under the given settings.
type Numbers = Callable[[Decimal, Settings], str]


def _atom_node(value: Str | Bool | Void | Empty | Shown, conventions: Conventions) -> ast.Expr:
    if isinstance(value, Empty):
        return ast.Name("_")
    if isinstance(value, Shown):
        return ast.Name(value.text)
    if isinstance(value, Str):
        return ast.String(value.value, conventions.escaped_strings)
    if isinstance(value, Bool):
        return ast.Name(conventions.true_word if value.value else conventions.false_word)
    return ast.Name(conventions.done_word)


# What a string beside a number leaves as it was typed, `"x"+3` and `"x"<3`, with its LaTeX
_OPERATORS = {
    "+": "+",
    "=": "=",
    "≠": r"\ne ",
    "<": "<",
    "≤": r"\le ",
    ">": ">",
    "≥": r"\ge ",
}


def _as_typed(name: str, args: tuple[ast.Expr, ...]) -> ast.Expr:
    if name not in (*_OPERATORS, "*", "^"):
        return ast.Call(name, args)
    left, right = args
    if name in ("+", "*", "^"):  # `"x"+3`, `a*(x<2)` and `(x<2)^2`
        return ast.Binary(name, left, right)
    return ast.Compare(left, ((name, right),))


def _as_typed_latex(value: Unevaluated, again: Callable[[Value], str]) -> str:
    parts = [again(arg) for arg in value.args]
    if value.name == "^":
        return rf"\left({parts[0]}\right)^{{{parts[1]}}}"
    if value.name == "*":
        first = value.args[0]
        if isinstance(first, Expr) and cas.is_sum(first.raw):
            parts[0] = rf"\left({parts[0]}\right)"
        return rf"{parts[0]}\cdot \left({parts[1]}\right)"
    if value.name in _OPERATORS:
        return _OPERATORS[value.name].join(parts)
    return rf"\text{{{value.name}}}\left({','.join(parts)}\right)"


def node(value: Value, settings: Settings, conventions: Conventions, numbers: Numbers) -> ast.Expr:
    """`value` as a syntax tree, written with the dialect's conventions and numbers."""

    def again(item: Value) -> ast.Expr:
        return node(item, settings, conventions, numbers)

    if isinstance(value, Expr):
        raw = angles.shown(value.raw, settings.angle)
        return cas.to_ast(raw, lambda d: numbers(d, settings), conventions)
    if isinstance(value, Str | Bool | Void | Empty | Shown):
        return _atom_node(value, conventions)
    if isinstance(value, Unevaluated):
        return _as_typed(value.name, tuple(again(arg) for arg in value.args))
    if isinstance(value, ListValue):
        return ast.ListLit(tuple(again(item) for item in value.items))
    rows = tuple(tuple(again(cell) for cell in row) for row in value.rows)
    return ast.Matrix(rows, bracketed=conventions.bracketed_rows)


def text(value: Value, settings: Settings, conventions: Conventions, numbers: Numbers) -> str:
    """Linear text in canonical Unicode."""
    return str(node(value, settings, conventions, numbers))


def drawing(
    value: Value,
    settings: Settings,
    conventions: Conventions,
    numbers: Numbers,
    *,
    unicode: bool = True,
) -> str:
    """In two dimensions, like SymPy's `pprint`; `unicode=False` draws in ASCII."""
    return pretty.draw(node(value, settings, conventions, numbers), unicode=unicode)


def _atom_latex(value: Str | Bool | Void | Empty | Shown, conventions: Conventions) -> str:
    if isinstance(value, Empty):
        return r"\_"
    if isinstance(value, Shown) and value.latex:
        return value.latex
    if isinstance(value, Shown):
        # a whole number kept whole, as getMode's `16` (emulator run 10, R10-O9), is maths
        return value.text if value.text.isdigit() else rf"\text{{{value.text}}}"
    if isinstance(value, Str):
        return rf"\text{{{value.value}}}"
    if isinstance(value, Bool):
        return rf"\text{{{conventions.true_word if value.value else conventions.false_word}}}"
    return rf"\text{{{conventions.done_word}}}"


def latex(
    value: Value,
    conventions: Conventions,
    settings: Settings | None = None,
    numbers: Numbers | None = None,
    *,
    logic_symbols: bool = False,
) -> str:
    """LaTeX for the 2D display. With no settings, numbers are SymPy's own."""

    def again(item: Value) -> str:
        return latex(item, conventions, settings, numbers, logic_symbols=logic_symbols)

    if isinstance(value, Expr):
        decimal = (
            None
            if settings is None or numbers is None
            else lambda number: numbers(number, settings)
        )
        raw = value.raw if settings is None else angles.shown(value.raw, settings.angle)
        return cas.latex(raw, conventions, decimal_text=decimal, logic_symbols=logic_symbols)
    if isinstance(value, Str | Bool | Void | Empty | Shown):
        return _atom_latex(value, conventions)
    if isinstance(value, Unevaluated):
        return _as_typed_latex(value, again)
    if isinstance(value, ListValue):
        return r"\{" + ",".join(again(item) for item in value.items) + r"\}"
    rows = r"\\".join("&".join(again(cell) for cell in row) for row in value.rows)
    return rf"\begin{{bmatrix}}{rows}\end{{bmatrix}}"
