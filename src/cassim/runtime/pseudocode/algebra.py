"""Algebra in a program (SDD-19 part 1): one more kind of value, an expression the CAS holds.

The interpreter does not import the CAS. A calculator hands it an `Algebra`, and it passes each
`Expression` back to that for arithmetic, tests and calls. With none, as in the Code view on its
own, a name with no value is an error and `sqrt(2)` a decimal.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, Protocol

type CallKind = Literal["function", "command", ""]


class Algebra(Protocol):
    """What a calculator does for a program. Values go both ways as the interpreter's own
    (numbers, text, lists, true and false), or as an `Expression`. An error is a
    `PseudocodeRuntimeError` in the calculator's words."""

    def value_of(self, name: str) -> object | None:
        """The value the Problem gives `name`, or None."""
        ...

    def kind(self, name: str) -> CallKind:
        """What a call of `name` is: the Problem's own function, a command the calculator has,
        or neither."""
        ...

    def symbol(self, name: str) -> Expression:
        """A name with no value."""
        ...

    def constant(self, name: str) -> object:
        """`π`, `ⅇ` or `∞`."""
        ...

    def combine(self, op: str, left: object, right: object) -> object:
        """Arithmetic (`+ - * / ^ div mod`), or two conditions joined (`and`, `or`)."""
        ...

    def compare(self, op: str, left: object, right: object) -> bool | Expression:
        """A comparison, or the equation or inequality itself where it cannot be settled."""
        ...

    def call(self, name: str, args: list[object]) -> object: ...

    def read(self, text: str, names: Mapping[str, object]) -> object:
        """The value of `text` as the calculator reads it, with the program's `names`."""
        ...

    @property
    def out_of_time(self) -> bool:
        """Whether the run is to be given up: it is one value of a graph, say."""
        ...

    def decide(self, condition: object) -> bool | None:
        """Which way a test on an expression is to go, or None where nothing says."""
        ...

    def put(self, value: object, name: str, given: object) -> object:
        """The expression `value` with `given` in place of its letter `name`."""
        ...

    def number(self, value: object) -> float | None:
        """An expression that is a real number, such as √2, as a decimal."""
        ...

    def item(self, value: object, index: int, *, from_end: bool = False) -> object:
        """Row `index`, from 1, of a matrix; `from_end`: 1 is the last."""
        ...


@dataclass(frozen=True, slots=True)
class Expression:
    """An algebraic value: `value` is the calculator's own, and `text` is how it writes it."""

    value: object
    text: str
    algebra: Algebra = field(compare=False, repr=False)


def algebra_of(a: object, b: object) -> Algebra | None:
    """The algebra to work these two out with, or None where both are plain. Every operation of
    every program asks, so it is kept short."""
    if isinstance(a, Expression):
        return a.algebra
    return b.algebra if isinstance(b, Expression) else None


def holds_expression(value: object) -> bool:
    """Whether `value` is an expression, or a list with one in it."""
    if isinstance(value, list):
        return any(holds_expression(item) for item in value)
    return isinstance(value, Expression)
