"""Working a step at a time: the ClassPad's Assistant mode (FR-CPD-003; check 6 AU17; check 7, BK).

An entry is shown as it was typed, with only the brackets it needs: `2+3` stays `2+3`, and a
variable keeps its letter whatever is stored in it. A command (`diff`, `factor`, `solve`,
`simplify`) is worked out where it stands, so `diff(x^2,x)+1` is `2*x+1`; `replace` puts stored
values in, and `arrange` puts terms in order without collecting them. So a student can do the same
to both sides of an equation, a line at a time.

This works on the parser's syntax tree. The session gives it the two things that need the CAS: a
command worked out, and a stored variable's value, each as a tree. Nothing here imports SymPy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from fractions import Fraction

from cassim.core import ast

# Functions of a number that are part of an expression, not commands: `√(8)` and `sin(π/6)` stay
_KEPT = frozenset(
    {
        *("sin", "cos", "tan", "sec", "csc", "cot"),
        *("sinh", "cosh", "tanh", "sech", "csch", "coth"),
        *("arcsin", "arccos", "arctan", "arcsec", "arccsc", "arccot"),
        *("arcsinh", "arccosh", "arctanh", "ln", "log", "exp", "√", "sqrt", "root", "abs"),
        *("sign", "floor", "ceiling", "int", "intg", "iPart", "fPart", "round"),
        *("nCr", "nPr", "when", "piecewise", "heaviside"),
    }
)
# Commands done to each side of an equation (check 7, BK3)
_SIDE_BY_SIDE = frozenset(
    {
        *("simplify", "expand", "factor", "rFactor", "combine", "collect"),
        *("tExpand", "tCollect", "toFrac", "propFrac", "approx"),
    }
)
_TURNED = {"<": ">", ">": "<", "≤": "≥", "≥": "≤"}
_SPELLED = {"pi": "π", "infinity": "∞"}
_CONSTANTS = frozenset({"π", "∞", "ⅇ", "ⅈ"})
_ONE = ast.Number("1")
_TWO = ast.Number("2")


@dataclass(frozen=True)
class Assistant:
    """What a session gives: `name_of`, the catalogue's spelling of a built-in function ("" for
    another); `worked`, a command worked out with stored values left as letters; `stored`, a
    variable's value, or None; `negative`, whether a number is below 0, with stored values in it;
    and `ans`, the last answer as it was shown."""

    name_of: Callable[[str], str]
    worked: Callable[[ast.Expr], ast.Expr]
    stored: Callable[[str], ast.Expr | None]
    negative: Callable[[ast.Expr], bool]
    ans: ast.Expr | None

    def shown(self, node: ast.Expr) -> ast.Expr:
        """`node` with its commands worked out and nothing else done to it."""
        if isinstance(node, ast.Name):
            if node.text.casefold() == "ans" and self.ans is not None:
                return self.ans
            return ast.Name(_SPELLED.get(node.text, node.text))
        if not isinstance(node, ast.Call):
            return _each_side(_each(node, self.shown), self.negative)
        name, args = self.name_of(node.func), tuple(self.shown(arg) for arg in node.args)
        if not name or name in _KEPT:
            return ast.Call("√" if name == "sqrt" else node.func, args)
        found = self._stepped(name, args[0]) if len(args) == 1 else None
        return self._command(name, ast.Call(node.func, args)) if found is None else found

    def _stepped(self, name: str, given: ast.Expr) -> ast.Expr | None:
        """The commands that change how an expression is written and work nothing out."""
        if name == "apply":
            return given
        if name == "arrange":
            return arranged(given, self._holds_matrix)
        if name == "replace":
            return self._replaced(given)
        if name == "expand" and not self._holds_matrix(given):  # `2*A*B` is not `A*B+B*A`
            return _squared(given)
        return None

    def _holds_matrix(self, node: ast.Expr) -> bool:
        """Whether a matrix, typed or stored, is part of `node`: then the order of a product
        counts."""
        if isinstance(node, ast.Matrix):
            return True
        if isinstance(node, ast.Name):
            return isinstance(self.stored(node.text), ast.Matrix)
        return _any_part(node, self._holds_matrix)

    def _command(self, name: str, call: ast.Call) -> ast.Expr:
        first = call.args[0] if call.args else None
        if name not in _SIDE_BY_SIDE or not isinstance(first, ast.Compare):
            return self.worked(call)
        others = call.args[1:]
        return _each(first, lambda side: self.worked(replace(call, args=(side, *others))))

    def _replaced(self, node: ast.Expr) -> ast.Expr:
        """Each variable's stored value in its place."""
        if isinstance(node, ast.Name):
            return self.stored(node.text) or node
        return _each(node, self._replaced)


def _each(  # noqa: PLR0911 (one answer a kind of node)
    node: ast.Expr, change: Callable[[ast.Expr], ast.Expr]
) -> ast.Expr:
    """`node` with `change` made to each part of it."""
    if isinstance(node, ast.Binary):
        return replace(node, left=change(node.left), right=change(node.right))
    if isinstance(node, ast.Unary | ast.Postfix):
        return replace(node, operand=change(node.operand))
    if isinstance(node, ast.Compare):
        rest = tuple((op, change(term)) for op, term in node.rest)
        return ast.Compare(change(node.first), rest)
    if isinstance(node, ast.Call):
        return replace(node, args=tuple(change(arg) for arg in node.args))
    if isinstance(node, ast.ListLit):
        return ast.ListLit(tuple(change(item) for item in node.items))
    if isinstance(node, ast.Matrix):
        return replace(node, rows=tuple(tuple(change(cell) for cell in row) for row in node.rows))
    return node


def _each_side(node: ast.Expr, negative: Callable[[ast.Expr], bool]) -> ast.Expr:
    """Arithmetic with an equation done to each side: `ans-3` after `2*x+3=7` is
    `2*x+3-3=7-3` (check 7, BK3). An inequality times or over a negative number is turned
    round, and `5-(x<2)` with it. The evaluator has refused any that would not follow."""
    if not (isinstance(node, ast.Binary) and node.op in {"+", "-", "*", "/", "^"}):
        return node
    left, right = node.left, node.right
    if not isinstance(left, ast.Compare):
        if not isinstance(right, ast.Compare):
            return node
        turned = node.op == "-" or (node.op == "*" and negative(left))
        return _turned(_each(right, lambda side: replace(node, right=side)), turned=turned)
    if not isinstance(right, ast.Compare):
        turned = node.op in {"*", "/"} and negative(right)
        return _turned(_each(left, lambda side: replace(node, left=side)), turned=turned)
    if len(left.rest) != len(right.rest):
        return node
    first = replace(node, left=left.first, right=right.first)
    pairs = zip(left.rest, right.rest, strict=True)
    rest = tuple((op, replace(node, left=a, right=b)) for (op, a), (_, b) in pairs)
    return ast.Compare(first, rest)


def _turned(node: ast.Expr, *, turned: bool) -> ast.Expr:
    if not (turned and isinstance(node, ast.Compare)):
        return node
    return ast.Compare(node.first, tuple((_TURNED.get(op, op), side) for op, side in node.rest))


def _squared(node: ast.Expr) -> ast.Expr | None:
    """`(a+b)^2` multiplied out and no more, `a^2+2*a*b+b^2`; None for anything else, which the
    CAS expands (and collects)."""
    if not (isinstance(node, ast.Binary) and node.op == "^" and node.right == _TWO):
        return None
    base = node.left
    if not (isinstance(base, ast.Binary) and base.op in {"+", "-"}):
        return None
    left, right = base.left, base.right
    if any(isinstance(side, ast.Binary) and side.op in {"+", "-"} for side in (left, right)):
        return None
    middle = ast.Binary("*", ast.Binary("*", _TWO, left), right)
    first = ast.Binary(base.op, ast.Binary("^", left, _TWO), middle)
    return ast.Binary("+", first, ast.Binary("^", right, _TWO))


# ---- arrange ----------------------------------------------------------------------------------


def arranged(
    node: ast.Expr, holds_matrix: Callable[[ast.Expr], bool] = lambda _: False
) -> ast.Expr:
    """Terms from the highest power down, and in a product the number first and then the letters
    in order: `3+x^2+2x+x^2` is `x^2+x^2+2*x+3`, and nothing is added up (check 7, BK4). Among
    terms alike the smaller number comes first, `2*x+3-3` giving `2*x-3+3` (BK3). Matrices keep
    their order in a product, after its other factors."""
    node = _each(node, lambda part: arranged(part, holds_matrix))
    if isinstance(node, ast.Binary) and node.op == "*":
        return _product(node, holds_matrix)
    if isinstance(node, ast.Unary) and node.op == "-":
        sign, rest = _unsigned(node)
        return _negated(rest) if sign < 0 else rest
    if not (isinstance(node, ast.Binary) and node.op in {"+", "-"}):
        return node
    terms = sorted(_terms(node, 1), key=_place)
    sign, whole = terms[0]
    whole = _negated(whole) if sign < 0 else whole
    for sign, term in terms[1:]:
        whole = ast.Binary("-" if sign < 0 else "+", whole, term)
    return whole


def _terms(node: ast.Expr, sign: int) -> list[tuple[int, ast.Expr]]:
    """The terms of a sum, each with its sign."""
    if isinstance(node, ast.Binary) and node.op in {"+", "-"}:
        after = -sign if node.op == "-" else sign
        return [*_terms(node.left, sign), *_terms(node.right, after)]
    found, term = _unsigned(node)
    return [(sign * found, term)]


def _unsigned(node: ast.Expr) -> tuple[int, ast.Expr]:
    """A term without the minus it begins with, and its sign."""
    if isinstance(node, ast.Unary) and node.op == "-":
        sign, rest = _unsigned(node.operand)
        return -sign, rest
    if isinstance(node, ast.Binary) and node.op in {"*", "/"}:
        sign, left = _unsigned(node.left)
        return sign, replace(node, left=left)
    return 1, node


def _negated(node: ast.Expr) -> ast.Expr:
    if isinstance(node, ast.Binary) and node.op in {"*", "/"}:
        return replace(node, left=_negated(node.left))
    return ast.Unary("-", node)


def _factors(node: ast.Expr) -> list[ast.Expr]:
    if isinstance(node, ast.Binary) and node.op == "*":
        return [*_factors(node.left), *_factors(node.right)]
    return [node]


def _product(node: ast.Expr, holds_matrix: Callable[[ast.Expr], bool]) -> ast.Expr:
    def place(factor: ast.Expr) -> tuple[int, str]:
        if _number(factor) is not None:
            return 0, ""
        if holds_matrix(factor):
            return 3, ""  # the sort keeps the order of those alike
        base = factor.left if isinstance(factor, ast.Binary) and factor.op == "^" else factor
        return (1, base.text) if isinstance(base, ast.Name) else (2, "")

    sign, rest = _unsigned(node)
    first, *others = sorted(_factors(rest), key=place)
    whole = _negated(first) if sign < 0 else first
    for factor in others:
        whole = ast.Binary("*", whole, factor)
    return whole


def _number(node: ast.Expr) -> Fraction | None:
    if not isinstance(node, ast.Number):
        return None
    try:
        return Fraction(node.text)
    except ValueError:  # `3.ᴇ6`
        return None


def _place(signed: tuple[int, ast.Expr]) -> tuple[float, str, Fraction]:
    """Where a term goes in a sum: its power, its letters, and its number."""
    sign, term = signed
    size, over = Fraction(sign), _ONE
    if isinstance(term, ast.Binary) and term.op == "/":
        term, over = term.left, term.right
    others = []
    for factor in _factors(term):
        number = _number(factor)
        if number is None:
            others.append(factor)
        else:
            size *= number
    size /= _number(over) or 1
    return -_power(term), "*".join(map(str, others)), size


def _power(node: ast.Expr) -> float:
    """A term's power of its letters; a function of one (`sin(x)`) comes after every power and
    before the numbers."""
    if isinstance(node, ast.Name):
        return 0 if node.text in _CONSTANTS else 1
    if isinstance(node, ast.Binary) and node.op == "*":
        return _power(node.left) + _power(node.right)
    if isinstance(node, ast.Binary) and node.op == "^":
        index = _number(node.right)
        return _power(node.left) * float(index) if index is not None else 0.5
    return 0.5 if _has_letter(node) else 0


def _has_letter(node: ast.Expr) -> bool:
    if isinstance(node, ast.Name):
        return node.text not in _CONSTANTS
    return _any_part(node, _has_letter)


def _any_part(node: ast.Expr, has: Callable[[ast.Expr], bool]) -> bool:
    """Whether `has` is true of any part of `node`."""
    found: list[bool] = []

    def look(part: ast.Expr) -> ast.Expr:
        found.append(has(part))
        return part

    _each(node, look)
    return any(found)
