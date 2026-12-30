"""The calculator's CAS, handed to pseudocode and Python programs (SDD-19 part 1).

`SessionAlgebra` is the runtime's `Algebra` for one Problem: it reads the Problem's variables and
functions and changes none of them. A program's text is only ever read by the calculator's own
parser (NFR-SEC-004).
"""

import math
from collections.abc import Mapping
from dataclasses import replace
from fractions import Fraction
from typing import cast

from cassim.core import ast
from cassim.core.catalog.registry import LazyEntry
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.evaluator import Evaluator
from cassim.core.parser import parse_expression
from cassim.core.programs import Dialogue, decided
from cassim.core.scope import Function
from cassim.core.session import Session
from cassim.core.settings import Angle, Calc, Domain, variable_key
from cassim.core.settings import Settings as CasSettings
from cassim.core.valueops import cell_of
from cassim.core.values import (
    Bool,
    Expr,
    ListValue,
    MatrixValue,
    Str,
    Value,
    Void,
)
from cassim.runtime.pseudocode import arith
from cassim.runtime.pseudocode.algebra import CallKind, Expression
from cassim.runtime.pseudocode.errors import PseudocodeRuntimeError
from cassim.runtime.pseudocode.exact_complex import Gaussian
from cassim.runtime.pseudocode.settings import NumberMode, Settings

# The code's own names for what the calculators call something else
_SPELLED = {
    "loge": "ln", "log10": "log", "asin": "arcsin", "acos": "arccos", "atan": "arctan",
    "ceil": "ceiling", "re": "real", "im": "imag", "arg": "angle",
}  # fmt: skip
_COMPARED = {"=": "=", "≠": "≠", "<": "<", ">": ">", "≤": "≤", "≥": "≥"}
_NUMBER: dict[Calc, NumberMode] = {
    Calc.AUTO: "auto", Calc.EXACT: "exact", Calc.APPROXIMATE: "approx",
}  # fmt: skip


def code_settings(
    session: Session, base: Settings | None = None, ours: CasSettings | None = None
) -> Settings:
    """The run settings that match the Problem's own: its number mode, angle and Real or Complex.
    `ours` is given where a TI-Basic function that calls the code has changed them (`setMode`)."""
    ours = ours if ours is not None else session.settings
    number = _NUMBER[Calc(ours.calc)]
    if number == "auto" and session.dialect.syntax.decimal_fractions:
        number = "exact"  # the ClassPad's Standard mode reads 0.5 as 1/2
    base = base if base is not None else Settings()
    figures = ours.digits.removeprefix("float")  # `float6`; `fix2` and plain `float` have none
    return replace(
        base,
        number=number,
        display=int(figures) if figures.isdigit() else base.display,
        angle="degree" if ours.angle == Angle.DEGREE else "radian",
        complex_domain=ours.domain != Domain.REAL,
    )


class SessionAlgebra:
    def __init__(
        self,
        session: Session,
        dialogue: Dialogue | None = None,
        settings: CasSettings | None = None,
    ) -> None:
        """`dialogue` is that of the entry whose work this is part of, and `settings` are those of
        the function that called the code."""
        self._session = session
        self._settings = settings if settings is not None else session.settings
        self._dialogue = dialogue
        self._dialect = session.dialect
        self._arbitrary = cas.ArbitraryConstants()  # `c1`, `n1`: counted through the whole run
        self.warnings: list[str] = []

    # ---- names ------------------------------------------------------------------------------

    def _key(self, name: str) -> str:
        return variable_key(self._settings, name)

    def value_of(self, name: str) -> object | None:
        held = self._session.scope.get(self._key(name))
        return None if held is None or isinstance(held, Function) else self.given(held)

    def kind(self, name: str) -> CallKind:
        if isinstance(self._session.scope.get(self._key(name)), Function):
            return "function"
        if name.casefold() == "getkey":  # the evaluator's own: it is in no catalogue
            return "command"
        entry = self._dialect.catalog.lookup(_SPELLED.get(name, name))
        return "" if entry is None else "command"

    def symbol(self, name: str) -> Expression:
        return self._expression(Expr(cas.symbol(self._key(name))))

    def constant(self, name: str) -> object:
        return self._worked(ast.Name(name))

    # ---- working out ------------------------------------------------------------------------

    def combine(self, op: str, left: object, right: object) -> object:
        values = {"arg 1": self.taken(left), "arg 2": self.taken(right)}
        first, second = ast.Name("arg 1"), ast.Name("arg 2")
        if op == "div":  # the whole number below the quotient, as `//` is
            return self._worked(ast.Call("floor", (ast.Binary("/", first, second),)), values)
        if op == "mod":
            return self._worked(ast.Call("mod", (first, second)), values)
        return self._worked(ast.Binary("/" if op == "÷" else op, first, second), values)

    def compare(self, op: str, left: object, right: object) -> bool | Expression:
        values = {"arg 1": self.taken(left), "arg 2": self.taken(right)}
        rest = ((_COMPARED[op], ast.Name("arg 2")),)
        found = self._worked(ast.Compare(ast.Name("arg 1"), rest), values)
        if isinstance(found, bool | Expression):
            return found
        raise PseudocodeRuntimeError("those cannot be compared")

    def call(self, name: str, args: list[object]) -> object:
        name = _SPELLED.get(name, name)
        given = [self.taken(arg) for arg in args]
        if isinstance(self._dialect.catalog.lookup(name), LazyEntry):
            # solve( and its like read what they are given, so they get it as it would be typed
            return self._worked(ast.Call(name, tuple(self._typed(value) for value in given)))
        values = {f"arg {at}": value for at, value in enumerate(given, 1)}
        return self._worked(ast.Call(name, tuple(ast.Name(key) for key in values)), values)

    def read(self, text: str, names: Mapping[str, object]) -> object:
        try:
            node = parse_expression(text, self._dialect.syntax)
        except TIError as error:
            raise PseudocodeRuntimeError(f"cas: {error.message_in(self._dialect)}") from None
        return self._worked(node, {self._key(n): self.taken(v) for n, v in names.items()})

    @property
    def out_of_time(self) -> bool:
        return self._dialogue is not None and self._dialogue.out_of_time

    def decide(self, condition: object) -> bool | None:
        """In a graph, a test on its variable is worked out each way (`Session.each_way`)."""
        if self._dialogue is None or not isinstance(condition, Expr | Bool):
            return None
        return decided(self._dialogue, condition)

    def put(self, value: object, name: str, given: object) -> object:
        if not isinstance(value, Expr):
            raise PseudocodeRuntimeError("only an expression can be used as a function")
        letter, new = cas.symbol(self._key(name)), self.taken(given)
        if not isinstance(new, Expr):
            raise PseudocodeRuntimeError(f"{name} is to be a number or an expression")
        raw = cas.finish(cas.substitute(value.raw, letter, new.raw), self._settings)
        return self.given(Expr(raw))

    def number(self, value: object) -> float | None:
        return cas.real_float(value.raw) if isinstance(value, Expr) else None

    def item(self, value: object, index: int, *, from_end: bool = False) -> object:
        if not isinstance(value, MatrixValue):
            raise PseudocodeRuntimeError("only lists and matrices can be indexed")
        if not 1 <= index <= len(value.rows):
            raise PseudocodeRuntimeError(
                f"row {-index if from_end else index} is outside the matrix "
                f"(it has {len(value.rows)} rows)"
            )
        return [self.given(cell) for cell in value.rows[-index if from_end else index - 1]]

    def _worked(self, node: ast.Expr, values: dict[str, Value] | None = None) -> object:
        session = self._session
        evaluator = Evaluator(
            self._settings, None, session.scope, dialect=self._dialect, dialogue=self._dialogue
        )
        try:
            with cas.arbitrary_constants(self._arbitrary), evaluator.bound(values or {}):
                found = evaluator.evaluated(node)
        except TIError as error:
            raise PseudocodeRuntimeError(evaluator.message(error)) from None
        except RecursionError:
            raise PseudocodeRuntimeError("that is nested too deeply") from None
        self.warnings += [w for w in evaluator.warnings if w not in self.warnings]
        return self.given(found)

    def _typed(self, value: Value) -> ast.Expr:
        """A value as a syntax tree: its text in full, read again."""
        return parse_expression(self._text(value), self._dialect.syntax)

    def _text(self, value: Value, *, whole: bool = True) -> str:
        settings = self._settings
        return self._dialect.text(value, replace(settings, digits="float14") if whole else settings)

    # ---- the interpreter's values and the calculator's --------------------------------------

    def _expression(self, value: Value) -> Expression:
        return Expression(value, self._text(value, whole=False), self)

    def given(self, value: Value) -> object:
        """A value of the calculator's for the program: a plain number, text, a list or a truth
        value as the interpreter's own, so that loops and tests are as fast as ever."""
        match value:
            case Bool():
                return value.value
            case Str():
                return value.value
            case ListValue():
                return [self.given(item) for item in value.items]
            case Void():
                return None
            case Expr():
                plain = cas.plain_number(value.raw)
                return self._expression(value) if plain is None else arith.norm(plain)
        return self._expression(value)

    def taken(self, value: object) -> Value:  # noqa: PLR0911 (one answer a kind of value)
        """A value of the program's for the calculator."""
        match value:
            case Expression():
                return cast("Value", value.value)
            case bool():
                return Bool(value)
            case str():
                return Str(value)
            case int():
                return Expr(cas.integer(value))
            case Fraction():
                return Expr(cas.fraction(value.numerator, value.denominator))
            case float() if math.isfinite(value):
                return Expr(cas.from_float(value))
            case complex():
                return Expr(cas.from_complex(value))
            case Gaussian():
                imaginary = self.combine("*", value.im, self.constant("ⅈ"))
                return self.taken(self.combine("+", value.re, imaginary))
            case list():
                return self._listed(value)
        if isinstance(value, float):
            return Expr(cas.undef() if math.isnan(value) else cas.infinity(negative=value < 0))
        name = str(getattr(value, "name", "a function"))
        raise PseudocodeRuntimeError(f"{name} is a function: write {name}(x), with its variable")

    def _listed(self, items: list[object]) -> Value:
        """A list, or a matrix where it is a list of rows of one length."""
        rows = [row for row in items if isinstance(row, list)]
        if rows and len(rows) == len(items) and len({len(row) for row in rows}) == 1 and rows[0]:
            return MatrixValue(tuple(tuple(cell_of(self.taken(c)) for c in row) for row in rows))
        return ListValue(tuple(self.taken(item) for item in items))
