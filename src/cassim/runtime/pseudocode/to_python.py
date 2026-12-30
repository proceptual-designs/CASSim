"""Translate the supported pseudocode program tree to readable Python."""

import ast
import builtins
import io
import keyword
import math
import re
import tokenize
from dataclasses import dataclass, field, fields, is_dataclass

from cassim.runtime.pseudocode import comments
from cassim.runtime.pseudocode.interp import BUILTINS
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.settings import Settings
from cassim.runtime.pseudocode.syntax import DEFAULT, Syntax
from cassim.runtime.pseudocode.translation_error import TranslationError
from cassim.runtime.pseudocode.tree import (
    Append,
    Assign,
    Binary,
    Break,
    Call,
    Compare,
    Constant,
    Continue,
    Define,
    Expr,
    ExprStmt,
    For,
    ForEach,
    FuncAssign,
    If,
    Index,
    Input,
    ListLit,
    Name,
    Num,
    Paren,
    Print,
    Program,
    RepeatTimes,
    RepeatUntil,
    Return,
    Stmt,
    Str,
    Unary,
    While,
)

TRANSLATION_MARKER = "# CASSim pseudocode translation"
# Comment lines, then the blank line unparse puts before a `def`.
_COMMENT_BEFORE_DEF = re.compile(r"(?m)^((?:[ \t]*#.*\n)+)\n(?=[ \t]*def )")
# The functions Translate imports from math and random: a variable with one of these names
# is renamed, or `random = random()` would break the second time round.
MATH_IMPORTS = frozenset(
    {"acos", "asin", "atan", "ceil", "cos", "exp", "floor", "log", "log10", "sin", "sqrt", "tan"}
)
RANDOM_IMPORTS = frozenset({"random", "randint", "seed"})
# Of these a program often has its own, which keeps its name: `def factorial(n)`
COUNTING_IMPORTS = frozenset({"factorial", "comb", "gcd"})
CHOOSING_IMPORTS = frozenset({"uniform", "choice"})
_METHODS = frozenset({"sort", "insert", "remove", "pop"})  # `sort(L)` is Python's `L.sort()`
# The pseudocode's constants, as math names: π (or `pi`) and ⅇ (or an unassigned `e` with
# Euler's e on). Kept apart from MATH_IMPORTS: a variable `e` is renamed only when the
# program also needs Euler's e.
MATH_CONSTANTS = {"π": "pi", "pi": "pi", "ⅇ": "e"}
# What these are imported from when a program works with complex numbers: `cmath`'s take and
# give them. `phase` is the pseudocode's `arg`.
CMATH_IMPORTS = frozenset({"sqrt", "exp", "log", "log10", "phase"})
_LOGS = {"ln": "log", "loge": "log"}  # the natural logarithm's name in Python
_PARTS = {"re": "real", "im": "imag"}  # attributes of a Python number
_RESERVED = frozenset(
    set(keyword.kwlist)
    | set(dir(builtins))
    | {"Fraction", "read_value", "input_num", "radians", "degrees", "floor"}
    | MATH_IMPORTS
    | RANDOM_IMPORTS
)
_CMP = {
    "=": ast.Eq,
    "≠": ast.NotEq,
    "<": ast.Lt,
    ">": ast.Gt,
    "≤": ast.LtE,
    "≥": ast.GtE,
    "in": ast.In,
    "not in": ast.NotIn,
}
_BIN = {"+": ast.Add, "-": ast.Sub, "*": ast.Mult, "mod": ast.Mod, "div": ast.FloorDiv}


@dataclass(slots=True)
class _Translator:
    settings: Settings
    names: dict[str, str]
    needs_fraction: bool = False
    needs_inclusive_range: bool = False
    math_names: set[str] = field(default_factory=set)
    random_names: set[str] = field(default_factory=set)
    defined: set[str] = field(default_factory=set)  # the program's own functions
    # Loop variables translated 0-based: the pseudocode's `i` is the Python `i + 1`.
    shifted: set[str] = field(default_factory=set)
    # `// index from 1` in the program: loops keep counting the numbers the positions stand
    # for, and an index reads `a[i - 1]`, instead of the loop being rebased to count from 0.
    index_from_1: bool = False
    # The program's or the current function's body, to see where else a name is used.
    scopes: list[list[Stmt]] = field(default_factory=list)
    # The loops around the statement, innermost last: the test of a `repeat … until`, else None.
    loop_tests: list[Expr | None] = field(default_factory=list)
    # Comments to write before a statement: its line -> placeholder numbers.
    comments_before: dict[int, list[int]] = field(default_factory=dict)
    # Names the program assigns somewhere: there `pi` or `e` is a variable, not a constant.
    bound: set[str] = field(default_factory=set)
    # Variables with a built-in function's name (`re ← re(z)`), and the calls that still mean
    # the function, made before the variable has a value.
    shadowing: set[str] = field(default_factory=set)
    early_calls: set[int] = field(default_factory=set)
    real_names: set[str] = field(default_factory=set)  # variables ever given a decimal
    # The Complex domain, or a program that writes a complex number: roots, logs and `exp`
    # come from cmath, and a division is a Fraction only between plain numbers.
    complex_values: bool = False
    cmath_names: set[str] = field(default_factory=set)
    number_input: str = "float"  # what reads a number that is typed: `float(input())`
    counts: set[str] = field(default_factory=set)  # names that are to be whole numbers

    def imaginary(self, expr: object) -> bool:
        """Whether an expression is ⅈ itself: the symbol, or a plain `i` never assigned."""
        return (isinstance(expr, Constant) and expr.name == "ⅈ") or (
            isinstance(expr, Name) and expr.name == "i" and "i" not in self.bound
        )

    def built_in(self, name: str) -> bool:
        return name not in self.defined and name not in self.bound

    def constant(self, name: str) -> str | None:
        """The math constant a name stands for, or None for an ordinary name."""
        if name in self.bound:
            return None
        if name == "e" and self.settings.euler_e:
            return "e"
        return MATH_CONSTANTS.get(name)

    def rename(self, name: str) -> str:
        return self.names.get(name, name)

    def fail(self, line: int, construct: str, detail: str = "") -> TranslationError:
        return TranslationError(line, construct, detail, language="pseudocode")

    def number(self, expr: Num) -> ast.expr:
        text = expr.text.replace("ᴇ", "E")
        if self.settings.number == "exact" and any(c in text for c in (".", "E", "e")):
            self.needs_fraction = True
            return ast.Call(ast.Name("Fraction"), [ast.Constant(text)], [])
        try:
            return ast.Constant(int(text))
        except ValueError:
            try:
                return ast.Constant(float(text))
            except ValueError as error:
                raise self.fail(expr.line, "number literal", repr(text)) from error

    def call(self, expr: Call) -> ast.expr:
        name = self.rename(expr.name)
        args = [self.expression(a) for a in expr.args]
        if name in {"radians", "degrees"} and self.built_in(expr.name) and len(args) == 1:
            if self.settings.angle == "degree":
                return args[0]  # an angle is in degrees already, and `sin` below converts it
            self.math_names.add(name)
            return ast.Call(ast.Name(name), args, [])
        return self.function_call(expr, name, args)

    def imports(self, called: str, name: str) -> None:
        """Note what `name`, Python's for the function `called`, is imported from."""
        ours = self.built_in(called)  # not the program's own `factorial`
        if name in CMATH_IMPORTS and (self.complex_values or name == "phase"):
            self.cmath_names.add(name)
        elif name in MATH_IMPORTS or (name in COUNTING_IMPORTS and ours):
            self.math_names.add(name)
        elif name in CHOOSING_IMPORTS and ours:
            self.random_names.add(name)

    def function_call(self, expr: Call, name: str, args: list[ast.expr]) -> ast.expr:
        if expr.name in _METHODS and args and self.built_in(expr.name):
            return _method(expr.name, *args)
        early = expr.name in self.shadowing and id(expr) in self.early_calls
        if expr.name in self.shadowing and not early:
            raise self.fail(
                expr.line, f"{expr.name}()", f"{expr.name} is also a variable: rename the variable"
            )
        if early:
            name = expr.name
        if early or self.built_in(expr.name):
            if expr.name in _PARTS and len(args) == 1:
                return ast.Attribute(args[0], _PARTS[expr.name], ast.Load())
            if expr.name == "conj" and len(args) == 1:
                return ast.Call(ast.Attribute(args[0], "conjugate", ast.Load()), [], [])
            name = _LOGS.get(expr.name, name)
            if expr.name == "arg":
                name = "phase"
        self.imports(expr.name, name)
        if expr.name in _RANDOM_CALLS and expr.name not in self.defined:
            # rand() is Python's random(); randominteger is randint, both ends included.
            name = {"rand": "random", "randominteger": "randint"}.get(name, name)
            self.random_names.add(name)
        if self.settings.angle == "degree" and name in {"sin", "cos", "tan"} and len(args) == 1:
            self.math_names.update({"radians"})
            args = [ast.Call(ast.Name("radians"), args, [])]
        result: ast.expr = ast.Call(ast.Name(name), args, [])
        inverse = {"asin", "acos", "atan", "phase"}
        if self.settings.angle == "degree" and name in inverse and len(args) == 1:
            self.math_names.update({"degrees"})
            result = ast.Call(ast.Name("degrees"), [result], [])
        return result

    def expression(self, expr: Expr) -> ast.expr:  # noqa: PLR0911, PLR0912
        match expr:
            case Num():
                return self.number(expr)
            case Str(value=value):
                return ast.Constant(value)
            case Constant() | Name() if self.imaginary(expr):
                return ast.Constant(1j)
            case Constant(name=name):
                return self.math_constant(MATH_CONSTANTS[name])
            case Name(name=name) if self.constant(name) is not None:
                return self.math_constant(self.constant(name) or "")
            case Name(name=name):
                if name.lower() == "true":
                    return ast.Constant(True)
                if name.lower() == "false":
                    return ast.Constant(False)
                if name in self.shifted:
                    return ast.BinOp(
                        ast.Name(self.rename(name), ast.Load()), ast.Add(), ast.Constant(1)
                    )
                return ast.Name(self.rename(name), ast.Load())
            case Paren(inner=inner):
                return self.expression(inner)
            case Unary(op=op, operand=operand):
                value = self.expression(operand)
                node = {"-": ast.USub, "+": ast.UAdd}.get(op)
                if node is not None:
                    return ast.UnaryOp(node(), value)
                if op == "not":
                    return ast.UnaryOp(ast.Not(), value)
                if op == "abs":
                    return ast.Call(ast.Name("abs"), [value], [])
                if op == "sqrt" and self.complex_values:
                    self.cmath_names.add("sqrt")
                    return ast.Call(ast.Name("sqrt"), [value], [])
                if op == "sqrt":
                    return ast.BinOp(value, ast.Pow(), ast.Constant(0.5))
                raise self.fail(expr.line, f"unary {op!r}")
            case Binary(op="*", left=Num(text=text), right=right) if self.imaginary(right):
                return ast.Constant(complex(0, float(text.replace("ᴇ", "E"))))  # 2ⅈ is 2j
            case Binary(op=op, left=left, right=right):
                lhs, rhs = self.expression(left), self.expression(right)
                if op in {"and", "or"}:
                    return ast.BoolOp(ast.And() if op == "and" else ast.Or(), [lhs, rhs])
                if op == "^":
                    return ast.BinOp(lhs, ast.Pow(), rhs)
                if (
                    op in {"/", "÷"}
                    and self.settings.number in {"auto", "exact"}
                    and not (self.real(left) or self.real(right))
                    and (not self.complex_values or (_plain_number(left) and _plain_number(right)))
                ):
                    self.needs_fraction = True
                    lhs = ast.Call(ast.Name("Fraction"), [lhs], [])
                    rhs = ast.Call(ast.Name("Fraction"), [rhs], [])
                    return ast.BinOp(lhs, ast.Div(), rhs)
                if op in {"/", "÷"}:
                    return ast.BinOp(lhs, ast.Div(), rhs)
                node = _BIN.get(op)
                if node is None:
                    raise self.fail(expr.line, f"operator {op!r}")
                return ast.BinOp(lhs, node(), rhs)
            case Compare():
                return ast.Compare(
                    self.expression(expr.first),
                    [
                        _CMP[op]()
                        if op in _CMP
                        else self._raise(self.fail(expr.line, f"comparison {op!r}"))
                        for op in expr.ops
                    ],
                    [self.expression(value) for value in expr.rest],
                )
            case Call():
                return self.call(expr)
            case Index():
                index = _simplify(
                    ast.BinOp(self.expression(expr.index), ast.Sub(), ast.Constant(1))
                )
                return ast.Subscript(self.expression(expr.target), index, ast.Load())
            case ListLit():
                return ast.List([self.expression(item) for item in expr.items], ast.Load())
        raise self.fail(expr.line, type(expr).__name__)

    def find_real_names(self, body: list[Stmt]) -> None:
        """Variables ever given a decimal: dividing by one gives a decimal too, so Fraction
        is not wanted (Simon, 2026-12-21: a decimal anywhere makes it approximate)."""
        assigned = [
            (node.target.name, node.value)
            for node in _walk(body)
            if isinstance(node, Assign) and isinstance(node.target, Name)
        ]
        grew = True
        while grew:  # x ← 0.5, then y ← x*2: both are decimals
            grew = False
            for name, value in assigned:
                if name not in self.real_names and self.real(value):
                    self.real_names.add(name)
                    grew = True

    def real(self, expr: Expr) -> bool:  # noqa: PLR0911
        """Whether an expression is surely a real (a float in Python) in every mode, as the
        interpreter has it: π, ⅇ, a maths function or a root, or a decimal outside Exact. A
        division with one is a float division: `Fraction(pi)` would be pi's binary fraction."""
        match expr:
            case Constant():
                return True
            case Name(name=name):
                return self.constant(name) is not None or name in self.real_names
            case Num(text=text):
                return self.settings.number != "exact" and any(c in text for c in ".Eeᴇ")
            case Call(name="sqrt", args=(arg,)) if "sqrt" not in self.defined:
                return self.real(arg) or _surd(arg)  # sqrt(4) stays exact, as in the interpreter
            case Unary(op="sqrt", operand=arg):
                return self.real(arg) or _surd(arg)
            case Call(name=name):
                return name in _REAL_CALLS and name not in self.defined
            case Unary(operand=operand) | Paren(inner=operand):
                return self.real(operand)
            case Binary(left=left, right=right):
                return self.real(left) or self.real(right)
        return False

    def math_constant(self, name: str) -> ast.expr:
        self.math_names.add(name)
        return ast.Name(name, ast.Load())  # a variable of the same name was renamed

    @staticmethod
    def _raise(error: TranslationError) -> ast.cmpop:
        raise error

    def target(self, target: Name | Index) -> ast.expr:
        if isinstance(target, Name):
            return ast.Name(self.rename(target.name), ast.Store())
        index = _simplify(ast.BinOp(self.expression(target.index), ast.Sub(), ast.Constant(1)))
        return ast.Subscript(self.expression(target.target), index, ast.Store())

    def block(self, body: list[Stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in body:
            out.extend(
                ast.Expr(ast.Name(comments.PLACEHOLDER.format(number), ast.Load()))
                for number in self.comments_before.pop(stmt.line, [])
            )
            out.extend(self.statement(stmt))
        return out

    def suite(self, body: list[Stmt]) -> list[ast.stmt]:
        """The inside of a block, which Python does not let be empty."""
        return self.block(body) or [ast.Pass()]

    def loop_body(self, body: list[Stmt], test: Expr | None = None) -> list[ast.stmt]:
        """The inside of a loop; `test` is what a `repeat … until` ends each pass with."""
        self.loop_tests.append(test)
        try:
            return self.block(body) if test is not None else self.suite(body)
        finally:
            self.loop_tests.pop()

    def statement(self, stmt: Stmt) -> list[ast.stmt]:  # noqa: PLR0911, PLR0912
        match stmt:
            case Assign():
                return [
                    ast.Assign(
                        [self.target(stmt.target)],
                        self.expression(stmt.value),
                        type_comment=None,
                    )
                ]
            case FuncAssign():
                args = _arguments([ast.arg(p) for p in stmt.params])
                body = [ast.Return(self.expression(stmt.body))]
                return [
                    ast.FunctionDef(
                        self.rename(stmt.name),
                        args,
                        body,
                        [],
                        returns=None,
                        type_comment=None,
                        type_params=[],
                    )
                ]
            case Input():
                target = self.target(stmt.target)
                return [ast.Assign([target], self.read(stmt, target), type_comment=None)]
            case Print():
                call = ast.Call(ast.Name("print"), [self.expression(i) for i in stmt.items], [])
                return [ast.Expr(call)]
            case Append():
                return [
                    ast.Expr(
                        ast.Call(
                            ast.Attribute(self.expression(stmt.target), "append", ast.Load()),
                            [self.expression(stmt.value)],
                            [],
                        )
                    )
                ]
            case ExprStmt():
                return [ast.Expr(self.expression(stmt.expr))]
            case Return():
                return [ast.Return(None if stmt.value is None else self.expression(stmt.value))]
            case Break():
                return [ast.Break()]
            case Continue():
                test = self.loop_tests[-1] if self.loop_tests else None
                if test is None:
                    return [ast.Continue()]
                # Python's `while True` would skip the test that `until` makes
                return [ast.If(self.expression(test), [ast.Break()], []), ast.Continue()]
            case If():
                return [self.if_statement(stmt)]
            case While():
                return [ast.While(self.expression(stmt.cond), self.loop_body(stmt.body), [])]
            case For():
                return [self.for_statement(stmt)]
            case ForEach():
                return [
                    ast.For(
                        ast.Name(self.rename(stmt.var), ast.Store()),
                        self.expression(stmt.iterable),
                        self.loop_body(stmt.body),
                        [],
                        type_comment=None,
                    )
                ]
            case RepeatTimes():
                return [
                    ast.For(
                        ast.Name("_", ast.Store()),
                        ast.Call(ast.Name("range"), [self.expression(stmt.count)], []),
                        self.loop_body(stmt.body),
                        [],
                        type_comment=None,
                    )
                ]
            case RepeatUntil():
                body = self.loop_body(stmt.body, stmt.cond)
                body.append(ast.If(self.expression(stmt.cond), [ast.Break()], []))
                return [ast.While(ast.Constant(True), body, [])]
            case Define():
                return [self.define(stmt)]
        raise self.fail(stmt.line, type(stmt).__name__)

    def read(self, stmt: Input, target: ast.expr) -> ast.expr:
        """A maths class reads numbers: float(input()), with the name as the prompt (Simon,
        2026-12-01), and int(input()) for one that a loop or a list counts with. On a calculator's
        page it is CASSim's own `input_num()`, which can be exact."""
        prompt = ast.Constant(stmt.prompt or f"{ast.unparse(target)} = ")
        if self.number_input == "input_num" and stmt.read != "text":
            return ast.Call(ast.Name("input_num"), [prompt], [])
        asked = ast.Call(ast.Name("input"), [prompt], [])
        if stmt.read == "text":
            return asked
        counts = isinstance(stmt.target, Name) and stmt.target.name in self.counts
        return ast.Call(ast.Name("int" if counts else self.number_input), [asked], [])

    def if_statement(self, stmt: If) -> ast.If:
        if not stmt.branches:
            raise self.fail(stmt.line, "if", "it has no branch")
        condition, body, _ = stmt.branches[0]
        result = ast.If(self.expression(condition), self.suite(body), [])
        current = result
        for condition, body, _ in stmt.branches[1:]:
            branch = ast.If(self.expression(condition), self.suite(body), [])
            current.orelse = [branch]
            current = branch
        if stmt.orelse is not None:
            current.orelse = self.suite(stmt.orelse)
        return result

    def scoped_block(self, body: list[Stmt]) -> list[ast.stmt]:
        self.scopes.append(body)
        try:
            return self.block(body)
        finally:
            self.scopes.pop()

    def can_shift(self, stmt: For) -> bool:
        """A counting loop whose variable indexes a list, is not set inside the loop and is
        not used anywhere else in its function (after the loop Python's `i` is one less)."""
        return (
            not self.index_from_1
            and stmt.step is None
            and stmt.var not in self.shifted
            and _indexes_with(stmt.body, stmt.var)
            and stmt.var not in _bound_names(stmt.body)
            and stmt.var not in _names_in(self.scopes[-1] if self.scopes else [], skip=stmt)
        )

    def shifted_for(self, stmt: For) -> ast.For:
        """`for i from 1 to n` indexing lists as `L[i]` becomes `for i in range(n)` with `L[i]`:
        the Python `i` is one less, so its other uses read `i + 1`, folded where they can be
        (`n - i + 1` becomes `n - i`)."""
        start = _simplify(ast.BinOp(self.expression(stmt.start), ast.Sub(), ast.Constant(1)))
        stop = self.expression(stmt.stop)
        zero = isinstance(start, ast.Constant) and start.value == 0
        self.shifted.add(stmt.var)
        try:
            body = [_SumSimplifier().visit(line) for line in self.loop_body(stmt.body)]
        finally:
            self.shifted.discard(stmt.var)
        return ast.For(
            ast.Name(self.rename(stmt.var), ast.Store()),
            ast.Call(ast.Name("range"), [stop] if zero else [start, stop], []),
            body,
            [],
            type_comment=None,
        )

    def for_statement(self, stmt: For) -> ast.For:
        if self.can_shift(stmt):
            return self.shifted_for(stmt)
        start = self.expression(stmt.start)
        stop = self.expression(stmt.stop)
        if stmt.step is None:
            safe_for_range = _integer_expression(stmt.start) and _integer_expression(stmt.stop)
        else:
            safe_for_range = (
                _integer_expression(stmt.start)
                and _integer_expression(stmt.stop)
                and _integer_step(stmt.step)
            )
        if not safe_for_range:
            self.needs_inclusive_range = True
            self.math_names.add("floor")
            args = [start, stop]
            if stmt.step is not None:
                args.append(self.expression(stmt.step))
            return ast.For(
                ast.Name(self.rename(stmt.var), ast.Store()),
                ast.Call(ast.Name("_inclusive_range"), args, []),
                self.loop_body(stmt.body),
                [],
                type_comment=None,
            )
        if stmt.step is None:
            range_args = [start, _past(stmt.stop, stop, 1)]
        else:
            step = self.expression(stmt.step)
            signed = _signed_one(stmt.step)
            if signed is None:
                adjustment: ast.expr = ast.IfExp(
                    ast.Compare(step, [ast.Gt()], [ast.Constant(0)]),
                    ast.Constant(1),
                    ast.Constant(-1),
                )
                range_args = [start, ast.BinOp(stop, ast.Add(), adjustment), step]
            else:
                range_args = [start, _past(stmt.stop, stop, 1 if signed > 0 else -1), step]
        return ast.For(
            ast.Name(self.rename(stmt.var), ast.Store()),
            ast.Call(ast.Name("range"), range_args, []),
            self.loop_body(stmt.body),
            [],
            type_comment=None,
        )

    def define(self, stmt: Define) -> ast.FunctionDef:
        if any(param.sig is not None for param in stmt.params):
            raise self.fail(stmt.line, "a function such as f(x) can't be an input")
        args = [ast.arg(self.rename(param.name)) for param in stmt.params]
        first_default = next(
            (index for index, param in enumerate(stmt.params) if param.default is not None),
            len(stmt.params),
        )
        if any(param.default is None for param in stmt.params[first_default:]):
            raise self.fail(stmt.line, "function default parameter", "defaults must be trailing")
        defaults = [
            self.expression(param.default)
            for param in stmt.params[first_default:]
            if param.default is not None
        ]
        return ast.FunctionDef(
            self.rename(stmt.name),
            _arguments(args, defaults),
            self.scoped_block(stmt.body) or [ast.Pass()],
            [],
            returns=None,
            type_comment=None,
            type_params=[],
        )


def _plain_number(expr: Expr) -> bool:
    """A number written out, as the 1 and 2 of 1/2."""
    if isinstance(expr, Paren):
        return _plain_number(expr.inner)
    if isinstance(expr, Unary) and expr.op == "-":
        return _plain_number(expr.operand)
    return isinstance(expr, Num)


def _signed_one(expr: Expr) -> int | None:
    if isinstance(expr, Num):
        try:
            number = float(expr.text.replace("ᴇ", "E"))
        except ValueError:
            return None
        return 1 if number > 0 else -1 if number < 0 else 0
    if isinstance(expr, Unary) and expr.op == "-":
        return -1
    return None


def _method(name: str, of: ast.expr, *given: ast.expr) -> ast.expr:
    """`insert(L, 1, x)` as `L.insert(0, x)`: a place counts from 0."""
    if name in ("insert", "pop") and given:
        place = _simplify(ast.BinOp(given[0], ast.Sub(), ast.Constant(1)))
        given = (place, *given[1:])
    return ast.Call(ast.Attribute(of, name, ast.Load()), list(given), [])


def _whole_number_literal(text: str) -> bool:
    try:
        int(text.replace("ᴇ", "E"))
    except ValueError:
        return False
    return True


def _integer_expression(expr: Expr) -> bool:
    """Whether a loop bound is a whole number, so the loop can use range(): names, whole
    literals, `len(...)`, and + - * div mod of those."""
    match expr:
        case Name():
            return True
        case Num():
            return _whole_number_literal(expr.text)
        case Unary(op="-" | "+"):
            return _integer_expression(expr.operand)
        case Binary() if expr.op in _WHOLE_NUMBER_OPS:
            return _integer_expression(expr.left) and _integer_expression(expr.right)
        case Call(name="len"):
            return True
    return False


# Operators that keep whole numbers whole (not `/` or `÷`, which can give a decimal).
_WHOLE_NUMBER_OPS = {"+", "-", "*", "div", "mod"}


def _past(stop: Expr, python: ast.expr, adjustment: int) -> ast.expr:
    """The exclusive `range` end for an inclusive `stop`: `8` gives 9 and `n - 1` gives `n`,
    rather than `8 + 1` and `n - 1 + 1`."""
    if isinstance(stop, Num):
        try:
            return ast.Constant(int(stop.text) + adjustment)
        except ValueError:
            pass
    if (
        adjustment == 1
        and isinstance(stop, Binary)
        and stop.op == "-"
        and isinstance(stop.right, Num)
        and stop.right.text == "1"
        and isinstance(python, ast.BinOp)
    ):
        return python.left
    return ast.BinOp(python, ast.Add(), ast.Constant(adjustment))


def _integer_step(expr: Expr) -> bool:
    if isinstance(expr, Name):
        return False
    return _integer_expression(expr)


def _arguments(args: list[ast.arg], defaults: list[ast.expr] | None = None) -> ast.arguments:
    return ast.arguments(
        posonlyargs=[],
        args=args,
        vararg=None,
        kwonlyargs=[],
        kw_defaults=[],
        kwarg=None,
        defaults=[] if defaults is None else defaults,
    )


def _children(node: object) -> list[object]:
    if isinstance(node, (list, tuple)):
        return list(node)
    if is_dataclass(node) and not isinstance(node, type):
        return [getattr(node, f.name) for f in fields(node)]
    return []


def _counts(body: list[Stmt]) -> set[str]:
    """The names that Python needs whole numbers for: the ends of a `range`, an index, how many
    times a list is repeated, what `factorial` and the like are given; and what those are made of.
    """
    found: set[str] = set()
    own = {node.name for node in _walk(body) if isinstance(node, Define)}
    for node in _walk(body):
        match node:
            case RepeatTimes(count=count):
                found |= _whole_names(count)
            case Index(index=index) | Call(name="insert" | "pop", args=(_, index, *_)):
                found |= _whole_names(index)
            case Call(name=name, args=args) if name in _OF_WHOLE_NUMBERS - own:
                found |= _whole_names(args)
            case Binary(op="*", left=left, right=right):
                for held, times in ((left, right), (right, left)):
                    if isinstance(held, ListLit | Str):
                        found |= _whole_names(times)
            case For(start=start, stop=stop, step=step) if all(
                _integer_expression(each) for each in (start, stop)
            ) and (step is None or _integer_step(step)):
                found |= _whole_names([start, stop])
    given = [node for node in _walk(body) if isinstance(node, Assign)]
    more = True
    while more:  # `m ← n`, where m is to be whole
        before = len(found)
        for each in given:
            whole = isinstance(each.target, Name) and each.target.name in found
            if whole and _integer_expression(each.value):
                found |= _whole_names(each.value)
        more = len(found) > before
    return found


_OF_WHOLE_NUMBERS = frozenset({"factorial", "comb", "gcd", "randint", "randominteger"})
_MAKE_WHOLE = frozenset({"round", "floor", "ceil", "int", "len"})


def _whole_names(node: object) -> set[str]:
    """The names in an expression that is to be a whole number, but not those in `round(r × 2)`,
    which makes one of any number."""
    if isinstance(node, Call) and node.name in _MAKE_WHOLE:
        return set()
    found = {node.name} if isinstance(node, Name) else set()
    for child in _children(node):
        found |= _whole_names(child)
    return found


def _names_in(node: object, *, skip: object = None) -> set[str]:
    """Every name used in a statement or expression tree, leaving out the subtree `skip`."""
    if node is skip:
        return set()
    found = {node.name} if isinstance(node, Name) else set()
    for child in _children(node):
        found |= _names_in(child, skip=skip)
    return found


def _indexes_with(node: object, var: str) -> bool:
    """Whether `L[var]` (the bare loop variable as an index) appears in the tree."""
    if isinstance(node, Index) and isinstance(node.index, Name) and node.index.name == var:
        return True
    return any(_indexes_with(child, var) for child in _children(node))


def _simplify(node: ast.expr) -> ast.expr:
    """Fold the whole-number constants of a sum: `(i + 1) - 1` is `i`, `n - (i + 1) + 1` is
    `n - i`. Other terms keep their order; anything that is not a sum is left alone."""
    if not (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub))):
        return node
    terms: list[tuple[int, ast.expr]] = []
    constant = 0

    def walk(part: ast.expr, sign: int) -> None:
        nonlocal constant
        if isinstance(part, ast.BinOp) and isinstance(part.op, (ast.Add, ast.Sub)):
            walk(part.left, sign)
            walk(part.right, sign if isinstance(part.op, ast.Add) else -sign)
        elif isinstance(part, ast.Constant) and type(part.value) is int:
            constant += sign * part.value
        else:
            terms.append((sign, part))

    walk(node, 1)
    if not terms:
        return ast.Constant(constant)
    first_sign, first = terms[0]
    result: ast.expr = first if first_sign > 0 else ast.UnaryOp(ast.USub(), first)
    for sign, term in terms[1:]:
        result = ast.BinOp(result, ast.Add() if sign > 0 else ast.Sub(), term)
    if constant:
        result = ast.BinOp(
            result, ast.Add() if constant > 0 else ast.Sub(), ast.Constant(abs(constant))
        )
    return result


class _SumSimplifier(ast.NodeTransformer):
    """Fold the constants of every sum in a shifted loop's body (see `_simplify`)."""

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        return _simplify(node)


def _walk(tree: object) -> list[object]:
    """Every node in a pseudocode tree (or a list of them)."""
    found: list[object] = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (list, tuple)):
            stack.extend(node)
        elif is_dataclass(node) and not isinstance(node, type):
            found.append(node)
            stack.extend(getattr(node, f.name) for f in fields(node))
    return found


def _bound_names(body: list[Stmt]) -> set[str]:
    found: set[str] = set()
    for stmt in body:
        match stmt:
            case Assign(target=Name(name=name)):
                found.add(name)
            case Input(target=Name(name=name)):
                found.add(name)
            case FuncAssign(name=name, params=params):
                found.add(name)
                found.update(params)
            case For(var=var) | ForEach(var=var):
                found.add(var)
                nested = stmt.body
                found.update(_bound_names(nested))
            case Define(name=name, params=params, body=nested):
                found.add(name)
                found.update(p.name for p in params)
                found.update(_bound_names(nested))
            case If(branches=branches, orelse=orelse):
                for _, nested, _ in branches:
                    found.update(_bound_names(nested))
                if orelse is not None:
                    found.update(_bound_names(orelse))
            case While(body=nested) | RepeatTimes(body=nested) | RepeatUntil(body=nested):
                found.update(_bound_names(nested))
    return found


def _variables(body: list[Stmt]) -> set[str]:
    """The names a program gives values to outside its functions: not functions, parameters."""
    found: set[str] = set()
    functions: set[str] = set()
    for node in _walk(body):
        match node:
            case Assign(target=Name(name=name)) | Input(target=Name(name=name)):
                found.add(name)
            case For(var=name) | ForEach(var=name):
                found.add(name)
            case FuncAssign(name=name, params=params):
                functions.update((name, *params))
            case Define(name=name, params=params):
                functions.update((name, *(p.name for p in params)))
    return found - functions


def _early_calls(body: list[Stmt], valued: set[str]) -> set[int]:
    """The calls (by id) in `body` whose name has surely no value yet, given the names that may
    have one. A loop's own names may have one from its last pass, and a function may be called
    after any of the program's."""
    found: set[int] = set()

    def calls(node: object, hidden: set[str]) -> None:
        found.update(
            id(call) for call in _walk(node) if isinstance(call, Call) and call.name not in hidden
        )

    valued = set(valued)
    outside = _variables([s for s in body if not isinstance(s, Define)])
    for stmt in body:
        match stmt:
            case If(branches=branches, orelse=orelse):
                for condition, nested, _ in branches:
                    calls(condition, valued)
                    found |= _early_calls(nested, valued)
                found |= _early_calls(orelse or [], valued)
            case Define(body=nested):
                found |= _early_calls(nested, valued | outside)
            case For() | ForEach() | While() | RepeatTimes() | RepeatUntil():
                calls(stmt, valued | _bound_names([stmt]))
            case _:
                calls(stmt, valued)
        if not isinstance(stmt, Define):
            valued |= _bound_names([stmt])
    return found


def _constants_in(node: object) -> set[str]:
    """The math names of the explicit constants (π, ⅇ) in a tree."""
    found: set[str] = set()
    if isinstance(node, Constant) and node.name in MATH_CONSTANTS:
        found.add(MATH_CONSTANTS[node.name])
    if isinstance(node, Call) and node.name == "arg":
        found.add("phase")  # its Python name
    for child in _children(node):
        found |= _constants_in(child)
    return found


def _renames(program: Program) -> dict[str, str]:
    """Python names for the program's variables that would hide a built-in, an import or
    a constant the program uses (`e` with ⅇ in the program)."""
    reserved = _RESERVED | _constants_in(program.body)
    bound = sorted(_bound_names(program.body))
    names: dict[str, str] = {}
    taken = set(bound)
    for name in bound:
        if name not in reserved:
            continue
        candidate = f"{name}_"
        while candidate in taken or candidate in reserved:
            candidate += "_"
        names[name] = candidate
        taken.add(candidate)
    return names


def _surd(expr: Expr) -> bool:
    """A whole number that is not a perfect square: its root is surely a decimal."""
    if isinstance(expr, Paren):
        return _surd(expr.inner)
    if not (isinstance(expr, Num) and expr.text.isdigit()):
        return False
    number = int(expr.text)
    return math.isqrt(number) ** 2 != number


# Math functions that always give a float
_REAL_CALLS = (MATH_IMPORTS - {"ceil", "floor"}) | {"ln", "loge", "arg"}
INDEX_FROM_1 = "index from 1"  # a comment that keeps a program's loops counting from 1
_RANDOM_CALLS = {"rand", "randint", "randominteger", "seed"}  # the interpreter's built-ins


def pseudocode_to_python(
    source: str | Program,
    settings: Settings | None = None,
    syntax: Syntax = DEFAULT,
    indent: int = 4,
    *,
    number_input: str = "float",
) -> str:
    """Translate pseudocode (or its program tree) to a safe, readable Python subset, indented
    by `indent` spaces (the app's Indent setting, as Autoformat's: Simon, 2026-12-21).
    `number_input` is what reads a number: `float`, of `input()`, or `input_num`."""
    program = parse(source, syntax) if isinstance(source, str) else source
    translator = _Translator(settings or Settings(), _renames(program))
    translator.defined = {s.name for s in program.body if isinstance(s, Define)}
    translator.bound = _bound_names(program.body)
    translator.number_input, translator.counts = number_input, _counts(program.body)
    translator.shadowing = _variables(program.body) & BUILTINS.keys()
    if translator.shadowing:
        translator.early_calls = _early_calls(program.body, set())
    if any(
        isinstance(node, Name) and node.name == "i"
        for index in _walk(program.body)
        if isinstance(index, Index)
        for node in _walk(index.index)
    ):
        translator.bound.add("i")  # `a[i]`: a position, never ⅈ
    translator.complex_values = translator.settings.complex_domain or any(
        translator.imaginary(node)
        or (isinstance(node, Call) and node.name == "complex" and translator.built_in("complex"))
        for node in _walk(program.body)
    )
    translator.find_real_names(program.body)
    found = comments.pseudocode_comments(program.lines, syntax.comments)
    translator.index_from_1 = any(
        text is not None and text.strip().lower().startswith(INDEX_FROM_1) for _, text in found
    )
    translator.comments_before, texts, trailing = comments.anchor(
        found, comments.statement_lines(program.body)
    )
    module = ast.Module(body=translator.scoped_block(program.body), type_ignores=[])
    ast.fix_missing_locations(module)
    translated = comments.restore(ast.unparse(module), texts, trailing, "#")
    # unparse puts a blank line before each `def`: keep a comment with its function.
    translated = comments.docstrings(_COMMENT_BEFORE_DEF.sub(r"\n\1", translated))
    header: list[str] = []
    if translator.needs_fraction:
        header.append("from fractions import Fraction")
    if translator.math_names:
        header.append(f"from math import {', '.join(sorted(translator.math_names))}")
    if translator.cmath_names:
        header.append(f"from cmath import {', '.join(sorted(translator.cmath_names))}")
    if translator.random_names:
        header.append(f"from random import {', '.join(sorted(translator.random_names))}")
    if translator.needs_inclusive_range:
        header.extend(
            [
                "",
                "def _inclusive_range(start, stop, step=1):",
                "    quotient = (stop - start) / step",
                "    if isinstance(quotient, float):",
                "        quotient += 1e-9 * max(1.0, abs(quotient))",
                "    count = max(0, floor(quotient) + 1)",
                "    for offset in range(count):",
                "        yield start + offset * step",
            ]
        )
    for original, renamed in translator.names.items():
        header.append(f"# CASSim: renamed pseudocode identifier {original!r} as {renamed!r}.")
    header.append(TRANSLATION_MARKER)
    code = "\n".join(header) + "\n" + translated
    return _reindent(code.rstrip(), indent) + "\n"


def _reindent(code: str, width: int) -> str:
    """Python written with 4-space blocks, indented by `width` instead; a string's own rows
    (a docstring's second line) are part of its value and stay as they are."""
    if width == 4:  # noqa: PLR2004 (what unparse writes)
        return code
    inside: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(code).readline):
            if token.type == tokenize.STRING:
                inside.update(range(token.start[0] + 1, token.end[0] + 1))
    except tokenize.TokenError, SyntaxError:
        return code
    rows = code.split("\n")
    for number, row in enumerate(rows, start=1):
        if number in inside:
            continue
        lead = len(row) - len(row.lstrip(" "))
        rows[number - 1] = " " * (lead // 4 * width + lead % 4) + row[lead:]
    return "\n".join(rows)


translate_to_python = pseudocode_to_python
