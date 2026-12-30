"""AST to Value, mode-aware."""

import dataclasses
import operator
import sys
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from functools import reduce
from itertools import pairwise
from typing import Any, TypeGuard, cast

from cassim.core import angles, ast, builtin_names, catalog, errors, programs, tracing, units
from cassim.core.catalog.conversions import (
    is_turned,
    polar_form,
    rectangular_parts,
    temperature_shown,
)
from cassim.core.catalog.matrices import matrix_power
from cassim.core.catalog.matrix_functions import exponential
from cassim.core.code import CodeRunner
from cassim.core.compat import sympy_adapter as cas
from cassim.core.dialect import Dialect, default_dialect
from cassim.core.errors import TIError
from cassim.core.live import Interrupted, Steps, finished
from cassim.core.scope import Function, Scope
from cassim.core.settings import Angle, Calc, CasMode, Domain, Settings, updated, variable_key
from cassim.core.syntax import Syntax
from cassim.core.valueops import as_expr, cell_of, map_value, parts_of, raw_of, raw_rows
from cassim.core.values import (
    Bool,
    Empty,
    Expr,
    ListValue,
    MatrixValue,
    Raw,
    Shown,
    Str,
    Unevaluated,
    Value,
    Void,
)

_ELEMENTWISE = {".+": "+", ".-": "-", ".*": "*", "./": "/", ".^": "^"}
# The unit each angle post operator means.
_POST_UNITS = {"°": Angle.DEGREE, "ᵍ": Angle.GRADIAN, "ʳ": Angle.RADIAN}
# The two spellings of an empty (void) element.
_EMPTY_NAMES = frozenset({"_", "void"})
# Names that mean something already, so a variable or function cannot take them.
_RESERVED = frozenset({"true", "false", "ans"}) | _EMPTY_NAMES
# Functions that leave out the empty elements of their list arguments (Reference Guide, Empty
# (Void) Elements); the commands OneVar, TwoVar and the regressions do the same in `_read`.
_SKIP_EMPTY = frozenset(
    {
        "count",
        "countif",
        "freqtable▶list",
        "frequency",
        "max",
        "mean",
        "median",
        "min",
        "product",
        "stdevpop",
        "stdevsamp",
        "sum",
        "sumif",
        "varpop",
        "varsamp",
    }
)
# Functions that look at empty elements themselves rather than giving `_` for one. The loan
# functions read an empty argument as left out: `amortTbl(3,12,5,5000,,0,12,12,1)` works the
# payment out (emulator check 6, D19).
_TAKE_EMPTY = frozenset(
    {"cumulativesum", "delvoid", "dim", "isvoid", "amorttbl", "bal", "σint", "σprn"}
)
# How many user-function calls may be open at once. Each takes several Python frames.
# (check 6 run 4: `f(254)` is worked out and `f(255)` is refused, for f(n) calling f(n-1))
_MAX_CALL_DEPTH = 255
# Python's own limit while functions call each other: a call takes a dozen or so frames.
_CALL_FRAMES = 30_000
# Commands whose second argument names the variables they solve for (`|` leaves those alone)
_SOLVERS = frozenset({"solve", "csolve", "zeros", "czeros", "nsolve", "linsolve"})


_TEMPERATURE_HINT = "For temperatures use tmpCnv, or ΔtmpCnv for a difference"


def _unsupported(what: str) -> TIError:
    return TIError(errors.NOT_IMPLEMENTED, f"Not implemented yet: {what}")


def _from_truth(raw: Raw) -> Value:
    decided = cas.truth(raw)
    return Expr(raw) if decided is None else Bool(decided)


def _not(value: Value) -> Value:
    if isinstance(value, ListValue):
        return map_value(_not, value)
    result = cas.logical_not(as_expr(value).raw)
    if result is None:
        raise _unsupported("the not operator here")  # `not a`, a variable with no value
    return Expr(result) if result.is_Integer else _from_truth(result)


def _logic(op: str, left: Value, right: Value) -> Value:
    """`and`, `or` and the like: element by element over lists, bitwise on integers, else
    logical."""
    if isinstance(left, ListValue) and isinstance(right, ListValue):
        if len(left.items) != len(right.items):
            raise TIError(errors.DIMENSION_MISMATCH)
        pairs = zip(left.items, right.items, strict=True)
        return ListValue(tuple(_logic(op, a, b) for a, b in pairs))
    if isinstance(left, ListValue):
        return map_value(lambda item: _logic(op, item, right), left)
    if isinstance(right, ListValue):
        return map_value(lambda item: _logic(op, left, item), right)
    if isinstance(left, MatrixValue) or isinstance(right, MatrixValue):
        return _logic_of_matrices(op, left, right)
    if isinstance(left, Empty) or isinstance(right, Empty):
        return Empty()
    result = cas.logic(op, as_expr(left).raw, as_expr(right).raw)
    if result is None:
        raise TIError(errors.DATA_TYPE)
    return Expr(result) if result.is_Integer else _from_truth(result)


def _logic_of_matrices(op: str, left: Value, right: Value) -> Value:
    """`[true,false] and [true,true]`, entry by entry (emulator run 14, BR4)."""
    if not isinstance(left, MatrixValue):
        return map_value(lambda item: _logic(op, left, item), right)
    if not isinstance(right, MatrixValue):
        return map_value(lambda item: _logic(op, item, right), left)
    a, b = (ListValue(tuple(ListValue(row) for row in side.rows)) for side in (left, right))
    found = _logic(op, a, b)
    assert isinstance(found, ListValue)
    return _rows_of(found.items)


_ORDER: dict[str, Callable[[str, str], bool]] = {
    "=": operator.eq,
    "≠": operator.ne,
    "<": operator.lt,
    "≤": operator.le,
    ">": operator.gt,
    "≥": operator.ge,
}


def _compare_values(op: str, left: Value, right: Value) -> Value:
    """One comparison, element by element over a list or matrix: `{1,2,3}<2.5` is
    `{true,true,false}` (Reference Guide, = to ≥). Two strings compare by their letters."""
    if isinstance(left, Str) and isinstance(right, Str):
        return Bool(_ORDER[op](left.value, right.value))
    if isinstance(left, ListValue) and isinstance(right, ListValue):
        if len(left.items) != len(right.items):
            raise TIError(errors.DIMENSION_MISMATCH)
        items = zip(left.items, right.items, strict=True)
        return ListValue(tuple(_compare_values(op, a, b) for a, b in items))
    if isinstance(left, MatrixValue) and isinstance(right, MatrixValue):
        a, b = (ListValue(tuple(ListValue(row) for row in side.rows)) for side in (left, right))
        found = _compare_values(op, a, b)
        return _rows_of(found.items) if isinstance(found, ListValue) else found
    if isinstance(left, ListValue | MatrixValue):
        return map_value(lambda item: _compare_values(op, item, right), left)
    if isinstance(right, ListValue | MatrixValue):
        return map_value(lambda item: _compare_values(op, left, item), right)
    return _compare_plain(op, left, right)


def _compare_plain(op: str, left: Value, right: Value) -> Value:
    if isinstance(left, Empty) or isinstance(right, Empty):
        return Empty()
    if isinstance(left, Str) or isinstance(right, Str):
        return Unevaluated(op, (left, right))  # `{1,"a"}<2.5`: neither true nor false
    return _from_truth(cas.relation(op, as_expr(left).raw, as_expr(right).raw))


def _rows_of(rows: tuple[Value, ...]) -> MatrixValue:
    return MatrixValue(
        tuple(
            tuple(cell_of(item) for item in row.items) for row in rows if isinstance(row, ListValue)
        )
    )


def _arithmetic(op: str, left: Value, right: Value) -> Value:
    if isinstance(left, Empty) or isinstance(right, Empty):
        return Empty()  # 3+_ is _
    first, second = as_expr(left).raw, as_expr(right).raw
    sides = _each_side(op, first, second)
    return Expr(cas.ARITHMETIC[op](first, second) if sides is None else sides)


def _each_side(op: str, left: Raw, right: Raw) -> Raw | None:  # noqa: PLR0911 (a case each)
    """Arithmetic with an equation or an inequality, done to each side: `(2x+3=7)-3` is
    `2*x=4`, and two equations are taken side by side. An inequality times or over a negative
    number is turned round. None with neither a relation; an error where the result would not
    follow, such as an inequality times a letter that may be negative."""
    ours, theirs = cas.relation_sides(left), cas.relation_sides(right)
    if ours is None and theirs is None:
        return None
    work = cas.ARITHMETIC[op]
    relation = left if ours is not None else right
    pairs = zip(ours or (left, left), theirs or (right, right), strict=True)
    sides = [work(a, b) for a, b in pairs]
    whole = cas.with_sides(relation, *sides)
    if all(cas.is_equation(each) for each in (left, right) if cas.relation_sides(each)):
        return whole
    if ours is not None and theirs is not None:  # `(x<2)+(y<3)` is `x+y<5`
        if op == "+" and (both := cas.added_relation(left, right, *sides)) is not None:
            return both
        raise TIError(errors.DATA_TYPE)
    if op == "+" or (op == "-" and ours is not None):
        return whole
    other = right if ours is not None else left
    size = cas.real_float(other)
    if op == "-":  # `5-(x<2)`
        return cas.turned_round(whole)
    if op == "*" or (op == "/" and ours is not None):
        if size is not None and size > 0:
            return whole
        if size is not None and size < 0:
            return cas.turned_round(whole)
    raise TIError(errors.DATA_TYPE)


def _left_as_typed(op: str, left: Value, right: Value) -> Value | None:
    """`(x<2)*a` and `(x<2)^2`, which the Nspire only puts in order: `a*(x<2)` (check 6, CO1)."""
    if op not in ("*", "^") or not (isinstance(left, Expr) and isinstance(right, Expr)):
        return None
    ours, theirs = cas.is_inequality(left.raw), cas.is_inequality(right.raw)
    if op == "^":
        return Unevaluated(op, (left, right)) if ours and not theirs else None
    if ours == theirs or cas.real_float((right if ours else left).raw) is not None:
        return None
    return Unevaluated(op, (right, left) if ours else (left, right))


def _elementwise_lists(op: str, left: ListValue, right: ListValue) -> Value:
    if len(left.items) != len(right.items):
        raise TIError(errors.DIMENSION_MISMATCH)
    pairs = zip(left.items, right.items, strict=True)
    return ListValue(tuple(_combine(op, a, b) for a, b in pairs))


def _matrix_sum(op: str, left: MatrixValue, right: MatrixValue) -> Value:
    if [len(row) for row in left.rows] != [len(row) for row in right.rows]:
        raise TIError(errors.DIMENSION_MISMATCH)
    rows = zip(left.rows, right.rows, strict=True)
    return MatrixValue(
        tuple(
            tuple(as_expr(_arithmetic(op, a, b)) for a, b in zip(*pair, strict=True))
            for pair in rows
        )
    )


def _matrix_product(left: MatrixValue, right: MatrixValue) -> Value:
    if len(left.rows[0]) != len(right.rows):
        raise TIError(errors.DIMENSION_MISMATCH)
    product = cas.matrix_product(raw_rows(left), raw_rows(right))
    return MatrixValue(tuple(tuple(Expr(cell) for cell in row) for row in product))


def _leaves_of(value: Value) -> Iterator[Value]:
    if isinstance(value, ListValue):
        for item in value.items:
            yield from _leaves_of(item)
    elif isinstance(value, MatrixValue):
        for row in value.rows:
            yield from row
    elif _is_kept_product(value):
        for part in value.args:
            yield from _leaves_of(part)
    else:
        yield value


def _is_kept_product(value: Value) -> TypeGuard[Unevaluated]:
    """`(x<2)*a` or `(x<2)^n`: see `_left_as_typed`."""
    return isinstance(value, Unevaluated) and value.name in ("*", "^")


def _tidied(value: Value) -> Value:
    if _is_kept_product(value):
        return value
    return map_value(lambda v: Expr(cas.tidy_substitution(raw_of(v))), value)


def _with_text(op: str, left: Value, right: Value) -> Value:
    """`3+"x"` is not worked out: `"x"+3` (check 6). Any other sum with a string in it is a
    Data type error."""
    text, other = (left, right) if isinstance(left, Str) else (right, left)
    if op != "+" or not isinstance(text, Str) or not isinstance(other, Expr):
        raise TIError(errors.DATA_TYPE)
    if cas.is_symbolic(other.raw):
        raise TIError(errors.DATA_TYPE)
    return Unevaluated("+", (text, other))


def _cell_by_cell(op: str, left: Value, right: Value) -> Value:
    """The dot operators: `m.*n` multiplies the entries in the same places, and `m.^2` squares
    each one."""
    if isinstance(left, MatrixValue) and isinstance(right, MatrixValue):
        return _matrix_sum(op, left, right)
    if isinstance(left, MatrixValue):
        return map_value(lambda item: _arithmetic(op, item, right), left)
    return map_value(lambda item: _arithmetic(op, left, item), right)


def _on_diagonal(value: Value, other: Value) -> Value:
    """A number to be added to a matrix, as that number down the diagonal of one its size."""
    if not isinstance(other, MatrixValue) or not isinstance(value, Expr):
        return value
    raw_rows(other)  # a Data type error for `stat.results+1`, which has words in it
    if len(other.rows) != len(other.rows[0]):
        raise TIError(errors.DIMENSION_MISMATCH)
    size, zero = len(other.rows), Expr(cas.integer(0))
    return MatrixValue(
        tuple(tuple(value if r == c else zero for c in range(size)) for r in range(size))
    )


def _combine_matrices(op: str, left: MatrixValue, right: MatrixValue) -> Value:
    if op in ("+", "-"):
        return _matrix_sum(op, left, right)
    if op == "*":
        return _matrix_product(left, right)
    raise _unsupported(f"matrix {op}")


def _matrix_power(left: Value, right: Value) -> Value:
    """`m^n`, where `m^-1` is an inverse and not each element's, and `2^m`."""
    if isinstance(left, MatrixValue):
        return matrix_power(left, right)
    if isinstance(left, ListValue):
        raise TIError(errors.DATA_TYPE)
    return exponential(left, right)


def _combine(op: str, left: Value, right: Value) -> Value:
    """Apply an arithmetic operator, broadcasting a scalar over a list or matrix."""
    if isinstance(left, Str) or isinstance(right, Str):
        return _with_text(op, left, right)
    if isinstance(left, ListValue | MatrixValue) and type(left) is type(right):
        combine: Any = _combine_matrices if isinstance(left, MatrixValue) else _elementwise_lists
        return combine(op, left, right)
    if op == "^" and (isinstance(left, MatrixValue) or isinstance(right, MatrixValue)):
        return _matrix_power(left, right)
    if op == "/" and isinstance(right, MatrixValue):
        raise TIError(errors.DATA_TYPE)  # emulator run 14, BL2
    if isinstance(left, ListValue | MatrixValue):
        return map_value(lambda item: _combine(op, item, right), left)
    if isinstance(right, ListValue | MatrixValue):
        return map_value(lambda item: _combine(op, left, item), right)
    return _arithmetic(op, left, right)


def _without_empty(value: Value) -> Value:
    """A list with its empty elements left out; anything else as it is."""
    if isinstance(value, ListValue):
        return ListValue(tuple(item for item in value.items if not isinstance(item, Empty)))
    return value


def _transpose(value: Value) -> Value:
    if not isinstance(value, MatrixValue):
        raise TIError(errors.DATA_TYPE)
    return MatrixValue(tuple(zip(*value.rows, strict=True)))


def _takes(name: str, low: int, high: int | None) -> str:
    """How many arguments a function takes, for the hint of an error about their number."""

    def count(n: int) -> str:
        return f"{n} argument" if n == 1 else f"{n} arguments"

    if high is None:
        return f"{name} takes at least {count(low)}"
    if low == high:
        return f"{name} takes {count(low)}"
    return f"{name} takes {low} to {count(high)}"


# Commands that act on the Problem's own variables, which a function may not (DelVar can delete
# its own: `_delete`)
_CHANGE_THE_PROBLEM = frozenset({"ClearAZ", "Lock", "unLock"})


class Evaluator:
    """Evaluate one entry line under fixed settings."""

    def __init__(
        self,
        settings: Settings,
        ans: Value | None = None,
        scope: Scope | None = None,
        *,
        dialect: Dialect | None = None,
        dialogue: programs.Dialogue | None = None,
    ) -> None:
        """`dialogue` takes what programs show, so that it is kept if one ends in an error, and
        answers what they ask. `dialect` gives the built-in commands (`Dialect.catalog`), the
        way a value is written (`Dialect.text`) and the rule for unknown names
        (`Syntax.single_letter_names`); the default dialect's unless named."""
        dialect = dialect if dialect is not None else default_dialect()
        self._dialect = dialect
        self._catalog = dialect.catalog
        syntax = dialect.syntax
        self._form = syntax.form
        self._split: Syntax | None = syntax if syntax.single_letter_names else None
        self._false_condition = syntax.false_condition
        self._constant_names = dict(syntax.constant_names)
        self._syntax = syntax
        self._writer = dialect.text
        self._settings = settings
        self._ans = ans
        self._scope = scope if scope is not None else Scope()
        # Bindings from a user-function call or a `|` constraint; the last one wins.
        self._frames: list[dict[str, Value]] = []
        # Relations from enclosing `|` constraints that no binding consumes, such as `x>0`.
        self._constraints: list[Raw] = []
        self._calls = 0
        self._whole: ast.Expr | None = None  # the entry being evaluated, for its top call
        # The `|` bindings in force, which also reach into stored values and Ans.
        self._substitutions: list[dict[str, Value]] = []
        self._non_real = False
        self._python_limit = sys.getrecursionlimit()  # put back when the calls end
        self._converted = False  # the entry ended in a conversion such as ▶sin
        self.warnings: list[str] = []  # for the entry's warning triangle (FR-CALC-007)
        # The call of a Func or Prgm being run, with its own variables; and what the entry's
        # programs have shown with Disp, a line each (FR-PROG-001)
        self._activation: programs.Activation | None = None
        self._steps = 0
        self.dialogue = dialogue if dialogue is not None else programs.Dialogue()
        self._dispatch: dict[type, Callable[[Any], Value]] = {
            ast.Number: self._number,
            ast.Dms: self._dms,
            ast.String: lambda node: Str(node.value),
            tracing.Worked: lambda node: node.value,
            ast.Name: self._name,
            ast.Call: self._call,
            ast.Index: self._index,
            ast.ListLit: lambda node: ListValue(tuple(self.expr(i) for i in node.items)),
            ast.Matrix: self._matrix,
            ast.Unary: self._unary,
            ast.Postfix: self._postfix,
            ast.Binary: self._binary,
            ast.Compare: self._compare,
            ast.Convert: self._convert,
            ast.Program: self._program,
        }

    @property
    def settings(self) -> Settings:
        return self._settings

    @property
    def scope(self) -> Scope:
        return self._scope

    @property
    def constraints(self) -> tuple[Raw, ...]:
        return tuple(self._constraints)

    @contextmanager
    def bound(self, bindings: dict[str, Value]) -> Generator[None]:
        """Evaluate with these names bound to values, as for a `seq` index or a `|` constraint."""
        self._frames.append(bindings)
        try:
            yield
        finally:
            self._frames.pop()

    def _key(self, name: str) -> str:
        return variable_key(self._settings, name)

    def lookup(self, name: str) -> Value | None:
        for frame in reversed(self._frames):
            if name in frame:
                return frame[name]
        if self._activation is not None and name in self._activation.unset:
            if self._form.unset_is_name:
                return None
            raise TIError(errors.NOT_DEFINED, hint=name)  # `Local a`, and a used before its value
        stored = self._scope.get(name)
        return None if stored is None or isinstance(stored, Function) else stored

    def line(self, line: ast.Line) -> Value | None:
        """An entry's value, where it is not a live run."""
        return finished(self.steps(line))

    def steps(self, line: ast.Line) -> Steps[Value | None]:
        result: Value | None = None
        try:
            for statement in line.statements:
                result = yield from self.statement_steps(statement)
        except programs.Stopped:
            return Void()
        except Interrupted:
            raise TIError(errors.BREAK) from None
        except TIError, RecursionError, programs.Signal:
            raise
        except Exception as error:
            raise errors.internal(error) from error
        return result

    def statement_steps(self, statement: ast.Stmt) -> Steps[Value]:
        """A statement that may wait, and may be a program's call."""
        function = self._program_called(statement)
        if function is None or not isinstance(statement, ast.Call):
            return (yield from self.dialogue.worked(lambda: self.statement(statement)))
        args = yield from self.dialogue.worked(lambda: self._arguments(statement))
        self._check_call(function, statement, args)
        code = function.body if isinstance(function.body, ast.Code) else None
        called = _called(function.body) if code is None else [code.source]
        reads = any("getkey" in name.casefold() for name in called)
        self.dialogue.run_program(statement.func, self._form.where, reads_keys=reads)
        if code is not None:
            yield from self._code_runner().steps(self, code, statement.func)
            return Void()
        program = cast(ast.Program, function.body)
        with self._running(function, statement, args) as activation:
            assert activation is not None
            return (yield from programs.Runner(self, activation).steps(program))

    def check_known(self, call: ast.Call) -> None:
        """`zz()` alone on a program's line, where nothing has that name (check 8, CR24)."""
        if self.stored(self._key(call.func)) is None and self._catalog.lookup(call.func) is None:
            raise TIError(errors.NOT_DEFINED, hint=call.func)

    def _program_called(self, statement: ast.Stmt) -> Function | None:
        """The program that a statement calls: `p()` alone, and not in a function."""
        if not isinstance(statement, ast.Call) or self._in_function:
            return None
        stored = self.stored(self._key(statement.func))
        if not isinstance(stored, Function) or not isinstance(stored.body, ast.Program | ast.Code):
            return None
        return None if stored.body.is_function else stored

    def _code_runner(self) -> CodeRunner:
        runner = self._scope.code
        if runner is None:
            raise _unsupported("functions in other languages")
        return runner

    def statement(self, statement: ast.Stmt) -> Value:
        if isinstance(statement, ast.Assign):
            return self._assign(statement.target, statement.value)
        if isinstance(statement, ast.Store):
            return self._assign(statement.target, statement.value)
        if isinstance(statement, ast.Define):
            return self._define(statement)
        if isinstance(statement, ast.Command):
            return self._command(statement)
        return self._evaluated(statement)

    # What a running program asks (`core.programs`)

    def step(self, *, live: bool = False) -> None:
        """One more statement of a program is run. A live program can be stopped by hand, so it
        has no limit; each function it calls has the whole of it."""
        self._steps = 0 if live else self._steps + 1
        if self._steps > programs.MOST_STEPS:
            raise TIError(errors.TOO_MANY_STEPS)
        if self.dialogue.out_of_time:
            raise TIError(errors.TOO_SLOW)

    def condition(self, node: ast.Expr) -> Value:
        return self._evaluated(node)

    def number(self, node: ast.Expr) -> Raw:
        return as_expr(self._evaluated(node)).raw

    def each_way(self, work: Callable[[], Raw], variable: str) -> Raw:
        """`work` done once for each way that tests on `variable` can go (`If x<0` in a function
        being integrated over x), as one value in pieces."""
        outer = self.dialogue.choices
        ways = 0

        def worked(choices: dict[Raw, bool]) -> Raw:
            nonlocal ways
            ways += 1
            if ways > programs.MOST_WAYS:
                raise TIError(errors.UNDECIDED_TEST)
            self.dialogue.choices = {**(outer or {}), **choices}
            try:
                return work()
            except programs.Undecided as test:
                condition = test.condition
            finally:
                self.dialogue.choices = outer
            if cas.names_in(condition) != {variable}:  # another letter decides it
                raise TIError(errors.UNDECIDED_TEST)
            holds = worked({**choices, condition: True})
            return cas.when(condition, holds, worked({**choices, condition: False}))

        return worked({})

    def assign_value(self, target: ast.Name, value: Value) -> None:
        self._put(self._variable_name(target), value)

    def set_error_code(self, code: int) -> None:
        self._scope.define(programs.ERROR_VARIABLE, Expr(cas.integer(code)))

    def _program(self, program: ast.Program) -> Value:
        assert self._activation is not None
        return programs.Runner(self, self._activation).run(program)

    def change_modes(self, changes: dict[str, str]) -> None:
        if self._activation is None:
            raise TIError(errors.OUTSIDE_PROGRAM)
        self._settings = updated(self._settings, changes)

    def stored(self, name: str) -> Value | Function | None:
        """What a name holds: a running program's own variable, else the Problem's."""
        own = self._activation
        if own is not None and own.owns(name):
            return own.functions.get(name) or own.names.get(name)
        return self._scope.get(name)

    def _put(self, name: str, value: Value | Function) -> None:
        """Store under a name's key: in a running program's own variable if it has one of that
        name, else in the Problem, which a function may not change (the guide's Local)."""
        self._keep(name, value)
        recorder = self.dialogue.recorder
        if recorder is not None and self._activation is not None:
            is_function = isinstance(value, Function)
            recorder.changed(name, "a function" if is_function else self.text(value))

    def _keep(self, name: str, value: Value | Function) -> None:
        own = self._activation
        if own is not None and own.owns(name):
            if isinstance(value, Function):
                own.forget(name)
                own.functions[name] = value
            else:
                own.put(name, value)
            return
        if own is not None and own.is_function:
            raise TIError(errors.INVALID_IN_FUNCTION, hint=f"{name} is not Local")
        self._check_store(name, value)
        self._scope.define(name, value)

    def _is_own(self, name: str) -> bool:
        return self._activation is not None and self._activation.owns(name)

    def _evaluated(self, node: ast.Expr) -> Value:
        self._non_real = False
        whole, self._whole = self._whole, node
        try:
            return map_value(self._finish, self.expr(node))
        finally:
            self._whole = whole

    @property
    def syntax(self) -> Syntax:
        return self._syntax

    def note_non_real(self) -> None:
        self._non_real = True

    def text(self, value: Value, settings: Settings | None = None) -> str:
        return self._writer(value, settings or self._settings)

    def with_values(self, node: ast.Expr) -> str:
        """An expression with its variables' values put in, for a trace."""
        return tracing.with_values(node, self._value_text)

    def _value_text(self, node: ast.Name | ast.Index) -> str | None:
        """What a name holds, or a list's item; None for a constant, or for an item whose place
        a function gives, since `randInt(1,3)` worked out twice is two numbers."""
        if isinstance(node, ast.Name) and self._constant(node.text) is not None:
            return None
        if isinstance(node, ast.Index) and any("(" in str(each) for each in node.subscripts):
            return None
        try:
            if isinstance(node, ast.Index):
                value = self._evaluated(node)
            else:
                value = self.lookup(self._key(node.text))
        except TIError:  # Local, with no value yet
            return None
        return None if value is None else self.text(value)

    def message(self, error: TIError) -> str:
        """An error in this dialect's words, with its hint."""
        said = error.message_in(self._dialect)
        return f"{said}: {error.hint}" if error.hint else said

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def evaluated(self, node: ast.Expr) -> Value:
        """One expression, finished as an entry's result is (a spreadsheet formula)."""
        try:
            return self._evaluated(node)
        except TIError, RecursionError, programs.Signal:
            raise
        except Exception as error:
            raise errors.internal(error) from error

    def name_for_store(self, text: str) -> str:
        """The key a variable called `text` is stored under, or the TIError a store to it gives
        (a built-in name, a constant, `ans`): for naming a spreadsheet column."""
        return self._variable_name(ast.Name(text))

    def store(self, target: ast.Expr, value: Value | Function) -> None:
        if not isinstance(target, ast.Name):
            raise TIError(errors.VARIABLE_NAME_NEEDED)
        self._put(self._variable_name(target), value)

    def _variable_name(self, node: ast.Expr) -> str:
        """The key for a name being stored to; constants and built-ins are refused."""
        if isinstance(node, ast.Name):
            text = node.text
        elif isinstance(node, ast.Call):
            text = node.func
        else:
            raise TIError(errors.SYNTAX)
        folded = text.casefold()
        function = self._catalog.is_builtin(folded) or (
            builtin_names.canonical(folded) in self._syntax.unbuilt_names
        )
        if function and isinstance(node, ast.Name):
            # The handheld reads a function's name as the start of a call: `count:={5,3,1,1}`
            # gives "Missing (" (emulator check 6), for functions CASSim has not built too.
            raise TIError(errors.MISSING_OPEN_PAREN)
        unit = self._syntax.units and (text in units.UNITS or text in units.TEMPERATURES)
        if function or unit or folded in _RESERVED or self._constant(text) is not None:
            raise TIError(errors.RESERVED_NAME)
        return self._key(text)

    def _check_store(self, name: str, value: Value | Function | None) -> None:
        """Refuse a store to a locked variable, and one the spreadsheet does not allow: none to
        a formula column's variable, and nothing but a list to a linked list (check run 2, G4,
        G9, G14). None is a delete."""
        if name in self._scope.locked:
            raise TIError(errors.LOCKED)
        if name in self._scope.read_only:
            raise TIError(errors.INVALID_INPUT)
        if name in self._scope.lists and value is not None and not isinstance(value, ListValue):
            raise TIError(errors.VARIABLE_IN_USE)

    def _assign(self, target: ast.Expr, body: ast.Expr | ast.Program | ast.Code) -> Value:
        """`target:=body` and `body→target`: a variable gets the value, a function the body."""
        if isinstance(target, ast.Call):
            self._put(self._variable_name(target), self._make_function(target, body))
            return Void()
        if isinstance(body, ast.Program | ast.Code):
            raise TIError(errors.SYNTAX, hint="a function or program needs brackets: f(x) or p()")
        if isinstance(target, ast.Index):
            return self._assign_index(target, body)
        name = self._variable_name(target)
        value = self._evaluated(body)
        kept = parts_of(value)
        if self._is_own(name):
            self._put(name, kept)
            return value
        self._check_store(name, value)
        if self._syntax.stored_values_follow and any(
            name in cas.names_in(item.raw) for item in _leaves_of(kept) if isinstance(item, Expr)
        ):
            raise TIError(errors.CIRCULAR)  # `x:=x+1` with x undefined
        self._put(name, kept)
        return value

    def _make_function(self, target: ast.Call, body: ast.Expr | ast.Program | ast.Code) -> Function:
        params = tuple(self._key(arg.text) for arg in target.args if isinstance(arg, ast.Name))
        if len(params) != len(target.args) or len(set(params)) != len(params):
            raise TIError(errors.SYNTAX)
        return Function(params, body)

    def _define(self, statement: ast.Define) -> Value:
        if statement.visibility is not None:
            raise _unsupported(statement.visibility)
        if self._syntax.refuses_circular and isinstance(statement.target, ast.Call):
            self._refuse_circular(statement.target, statement.body)
        self._assign(statement.target, statement.body)
        return Void()

    def _refuse_circular(self, target: ast.Call, body: ast.Expr | ast.Program | ast.Code) -> None:
        """The ClassPad's Define refuses a function that calls itself, directly, through
        others (p calls q calls p) or in a branch of a piecewise; a refused redefinition
        leaves the name with no definition (ClassPad check 2, G3 and follow-up 1)."""
        name = self._key(target.func)
        seen: set[str] = set()
        waiting = [self._key(called) for called in _called(body)]
        while waiting:
            called = waiting.pop()
            if called == name:
                self._scope.delete(name)
                raise TIError(errors.CIRCULAR)
            if called in seen:
                continue
            seen.add(called)
            stored = self._scope.get(called)
            if isinstance(stored, Function):
                waiting.extend(self._key(more) for more in _called(stored.body))

    def typed(self, text: str) -> ast.Expr:
        """An expression typed in answer to a program."""
        return programs.expression(self, text)

    def _command(self, statement: ast.Command) -> Value:
        if statement.name in self._form.commands.values():  # the dialect's, for programs only
            run = self._catalog.lookup_command(statement.name)
            if self._activation is None or run is None:
                raise TIError(errors.OUTSIDE_PROGRAM, hint=statement.name)
            return run(self, statement.args)
        if statement.name in ("Disp", "DispAt", "Text", "Request", "RequestStr", "Wait"):
            return self._talk(statement)
        if statement.name in ("Local", "ClrErr", "PassErr"):
            raise TIError(errors.OUTSIDE_PROGRAM)
        if statement.name in _CHANGE_THE_PROBLEM and self._in_function:
            raise TIError(errors.INVALID_IN_FUNCTION, hint=statement.name)
        if statement.name == "DelVar":
            return self._delete(statement.args)
        if statement.name == "ClearAZ":
            self._scope.clear_az()
            if any(len(name) == 1 and "a" <= name <= "z" for name in self._scope.locked):
                raise TIError(errors.LOCKED)
            return Void()
        run = self._catalog.lookup_command(statement.name)
        if run is None:
            if self._form.strict_names and self._activation is not None:
                raise TIError(errors.SYNTAX, hint=f"{statement.name} is not a command")
            raise _unsupported(statement.name)
        return run(self, statement.args)

    @property
    def _in_function(self) -> bool:
        return self._activation is not None and self._activation.is_function

    def _talk(self, statement: ast.Command) -> Value:
        """`Disp`, `Wait` and the commands that open a dialog: programs only, bar a `Disp` alone."""
        name, args = statement.name, statement.args
        if self._in_function:
            raise TIError(errors.INVALID_IN_FUNCTION, hint=name)
        if name == "Disp":
            self.dialogue.show(programs.shown(self, args))
        elif self._activation is None:
            raise TIError(errors.OUTSIDE_PROGRAM, hint=name)
        elif name == "DispAt":
            programs.show_at(self, args)
        elif name == "Wait":
            programs.wait(self, args)
        elif name == "Text":
            programs.message(self, args)
        else:
            programs.request(self, args, as_text=name == "RequestStr")
        return Void()

    def _delete(self, args: tuple[ast.Expr, ...]) -> Value:
        """`DelVar a,b`; in a function, its own variables only."""
        locked, own = False, self._activation
        for arg in args:
            if not isinstance(arg, ast.Name):
                raise TIError(errors.SYNTAX)
            name = self._key(arg.text)
            if own is not None and own.owns(name):
                own.forget(name)
                continue
            if own is not None and own.is_function:
                raise TIError(errors.INVALID_IN_FUNCTION, hint=f"{name} is not Local")
            if name in self._scope.locked:
                locked = True  # the others are still deleted, then the error is shown
                continue
            self._check_store(name, None)
            self._scope.delete(name)
        if locked:
            raise TIError(errors.LOCKED)
        return Void()

    def _finish(self, value: Value) -> Value:
        if not isinstance(value, Expr):
            return value
        decided = cas.truth(value.raw)
        if decided is not None:
            return Bool(decided)  # `eqn|x=4 and y=-2` that holds is `true`, never SymPy's True
        cancelled = cas.cancel_quotient(value.raw)
        if cancelled is not None:
            # `(x²-1)/(x-1)` is `x+1`, with the domain warning (emulator run 5, H9h)
            self.warn(errors.DOMAIN_WIDER)
            value = Expr(cancelled)
        if self._syntax.units and not cas.units_agree(value.raw):
            raise TIError(errors.INCONSISTENT_UNITS)
        if self._settings.cas_mode != CasMode.ON and cas.is_symbolic(cas.without_units(value.raw)):
            raise TIError(errors.CAS_RESTRICTED)
        joined = value.raw
        if self._syntax.squares_make_one:
            joined = cas.squares_joined(value.raw, one_less=not self._converted)
        finished = Expr(cas.finish(joined, self._settings))
        if self._non_real and cas.is_non_real_number(finished.raw):
            raise TIError(errors.NON_REAL)  # only ever set in Real mode
        if self._non_real and errors.NON_REAL_CALCULATION not in self.warnings:
            # a non-real step with a real answer, as in √(-1)·√(-1): kept, with a warning
            self.warnings.append(errors.NON_REAL_CALCULATION)
        # In Polar mode a complex number is written as r*ⅇ^(ⅈ*θ).
        if self._settings.domain == Domain.POLAR:
            return polar_form(finished, self)
        return finished

    def expr(self, node: ast.Expr) -> Value:
        return self._dispatch[type(node)](node)

    def _number(self, node: ast.Number) -> Value:
        text = node.text
        if text[:2].lower() == "0b":
            return Expr(cas.integer(cas.signed_word(int(text[2:], 2))))
        if text[:2].lower() == "0h":
            return Expr(cas.integer(cas.signed_word(int(text[2:], 16))))
        if "." not in text and "ᴇ" not in text:
            return Expr(cas.integer(int(text)))
        digits = self._syntax.decimal_fractions
        if digits and self._settings.calc == "auto":
            return Expr(cas.decimal(text, exact=True, digits=digits))
        return Expr(cas.decimal(text, exact=self._settings.calc == "exact"))

    def _dms(self, node: ast.Dms) -> Value:
        degrees, rest = node.text.split("°")
        minutes, _, seconds = rest.partition("'")
        total = cas.decimal(degrees, exact=True) + cas.decimal(minutes, exact=True) / 60
        total += cas.decimal(seconds.rstrip('"') or "0", exact=True) / 3600
        return Expr(self._from_unit(total, Angle.DEGREE))

    def _name(self, node: ast.Name) -> Value:
        folded = node.text.casefold()
        if folded in {"true", "false"} or folded in _EMPTY_NAMES:
            return Empty() if folded in _EMPTY_NAMES else Bool(folded == "true")
        constant = self._constant(node.text)
        if constant is not None:
            return Expr(cas.constant(constant))
        name = self._key(node.text)
        unit = self._unit(node.text)
        if unit is not None:
            return unit
        bound = self.lookup(name)
        if bound is not None:
            return bound if self._in_frame(name) else self._substituted(self._now(name, bound))
        if folded == "ans" and self._ans is not None:
            return self._substituted(self._ans)
        return self._unknown(node.text, name)

    def _unknown(self, text: str, name: str) -> Value:
        """A name with no value: a symbol, or on the ClassPad single-letter variables, `ab` as
        `a·b`."""
        if "exit" in self._form.statements and text.casefold() in ("exit", "cycle"):
            raise TIError(errors.OUTSIDE_LOOP, hint=text.capitalize())  # run 14, BT9
        if self._syntax.units and text.startswith("_"):
            meant = units.spelled_like(text)
            if meant:  # the device takes `5_Km` for `5_km`, and so `_Mg` for `_mg` (run 14, BQ7)
                self.warn(f"{text} is not a unit CASSim knows. Did you mean {' or '.join(meant)}?")
            return Expr(cas.unit_symbol(text))  # a unit of the user's own, or a temperature's
        # A program's names are whole words, as it was typed and not tapped in
        if self._split is None or self._activation is not None or not self._splits(text):
            return Expr(cas.symbol(name))
        factors = [self._name(ast.Name(letter)) for letter in text]
        return reduce(lambda left, right: _combine("*", left, right), factors)

    def _unit(self, text: str) -> Value | None:
        """A built-in unit or constant (`_cm`, `_c`) in base units, or None for another name."""
        unit = units.UNITS.get(text) if self._syntax.units else None
        if unit is None:
            return None
        return Expr(cas.quantity(*unit, exact=self._settings.calc == Calc.EXACT))

    def _last_letter(self, node: ast.Expr) -> tuple[ast.Name, ast.Name] | None:
        """A name that will be single-letter variables, as (its other letters, its last)."""
        if self._split is None or not isinstance(node, ast.Name) or not self._splits(node.text):
            return None
        if self._constant(node.text) is not None or self.lookup(self._key(node.text)) is not None:
            return None
        return ast.Name(node.text[:-1]), ast.Name(node.text[-1])

    def _constant(self, text: str) -> str | None:
        """The shared constant `text` names (`pi`, `∞`, the ClassPad's `Undefined`), or None."""
        folded = text.casefold()
        return self._constant_names.get(text) or (folded if cas.is_constant(folded) else None)

    def _splits(self, text: str) -> bool:
        """Whether an unknown name is single-letter variables: two or more plain letters that
        are not a built-in name, `ans` or one of the dialect's own words."""
        assert self._split is not None
        return (
            len(text) > 1
            and text.isascii()
            and text.isalpha()
            and text.casefold() != "ans"
            and text not in self._split.whole_names
            and not self._catalog.is_builtin(text)
        )

    def _in_frame(self, name: str) -> bool:
        return any(name in frame for frame in self._frames)

    def _held_symbolic(self, name: str) -> bool:
        """Whether the innermost binding of `name` keeps it a symbol: the variable of a
        derivative or a solve, which a `|` binding must not reach into until the end."""
        for frame in reversed(self._frames):
            if name in frame:
                held = frame[name]
                return isinstance(held, Expr) and held.raw == cas.symbol(name)
        return False

    def _substituted(self, value: Value) -> Value:
        """Apply the enclosing `|` bindings to a stored value or Ans: `Ans|x=1` with Ans `x^2`."""
        for bindings in self._substitutions:
            for name, replacement in bindings.items():
                if self._held_symbolic(name):
                    continue
                value = self._with(value, name, raw_of(as_expr(replacement)))
        return value

    def _with(self, value: Value, name: str, new: Raw) -> Value:
        """`value` with `new` in place of the variable `name`."""
        if _is_kept_product(value):
            left, right = (self._with(part, name, new) for part in value.args)
            return self._product(value.name, left, right)
        symbol, unit = cas.symbol(name), self._settings.angle
        return map_value(lambda v: Expr(angles.substitute(raw_of(v), symbol, new, unit)), value)

    def _product(self, op: str, left: Value, right: Value) -> Value:
        """`left*right` or `left^right`, of values that were kept as they were typed."""
        if (kept := _left_as_typed(op, left, right)) is not None:
            return kept
        if op == "^" and isinstance(left, Expr) and isinstance(right, Expr):
            return Expr(self._power(left.raw, right.raw))
        return _combine(op, left, right)

    def _now(self, name: str, value: Value, using: tuple[str, ...] = ()) -> Value:
        """A stored value whose variables have since been given values, worked out again:
        `a:=x+1`, `x:=2`, then a is 3 (check 6). A variable bound here (a derivative's, a
        function's own) stays as it is."""
        if not self._syntax.stored_values_follow:
            return value
        if name in using:
            raise TIError(errors.CIRCULAR)
        letters = {
            letter
            for item in _leaves_of(value)
            if isinstance(item, Expr)
            for letter in cas.names_in(item.raw)
        }
        for letter in sorted(letters):
            stored = None if self._in_frame(letter) else self.lookup(letter)
            if stored is None or not isinstance(stored, Expr):
                continue
            new = raw_of(self._now(letter, stored, (*using, name)))
            value = _tidied(self._with(value, letter, new))
        return value

    def _arguments(self, node: ast.Call) -> list[Value]:
        return [self.expr(arg) for arg in node.args]

    def _call(self, node: ast.Call) -> Value:
        name = self._key(node.func)
        own = None if self._activation is None else self._activation.functions.get(name)
        stored = own or self._scope.get(name)
        if isinstance(stored, Function):
            return self._user_call(stored, node)
        if stored is not None:
            # `a:=5` then `a(2)` is not a product (emulator check 6, C5).
            raise TIError(errors.NOT_A_FUNCTION)
        entry = self._catalog.lookup(node.func)
        if entry is None:
            return self._prime_at(node) if "'" in node.func else self._unresolved(name, node)
        if entry.cas and self._settings.cas_mode != CasMode.ON:
            raise TIError(errors.CAS_RESTRICTED)
        if not node.args and entry.low == 1 and self._syntax.empty_argument_is_ans:
            # `sin()` and `sin(` are sin(ans), and ans is 0 before any result (check 2, H7)
            node = ast.Call(
                node.func, (ast.Name("ans") if self._ans is not None else ast.Number("0"),)
            )
        if len(node.args) < entry.low:
            raise TIError(errors.TOO_FEW_ARGUMENTS, hint=_takes(entry.name, entry.low, entry.high))
        if entry.high is not None and len(node.args) > entry.high:
            raise TIError(errors.TOO_MANY_ARGUMENTS, hint=_takes(entry.name, entry.low, entry.high))
        if isinstance(entry, catalog.LazyEntry):
            return entry.run(self, node.args)
        args = self._arguments(node)
        folded = entry.name.casefold()
        if folded in _SKIP_EMPTY:
            args = [_without_empty(arg) for arg in args]
        elif folded not in _TAKE_EMPTY and any(isinstance(arg, Empty) for arg in args):
            return Empty()  # gcd(100,_) is _
        return entry.run(self, args)

    def _unresolved(self, name: str, node: ast.Call) -> Value:
        """A call to a name that is not a function stays as typed, with its arguments evaluated."""
        if name == "getkey":  # a program would go on with the call itself as the key pressed
            return self._get_key(node)
        if self._syntax.own_name_call_errors and any(
            self._key(text) == name for arg in node.args for text in _names_in(arg, calls=False)
        ):
            # `x(4-x)` is a product missing its `*` (tutorials check, T15); a nested call of the
            # same undefined function, `g(g(y))`, is not (batch review)
            raise TIError(
                errors.IMPLIED_MULTIPLY, hint=f"put * between {node.func} and the bracket"
            )
        args = self._arguments(node)
        if all(isinstance(arg, Expr | Bool) for arg in args):
            return Expr(cas.undefined_function(name, tuple(as_expr(arg).raw for arg in args)))
        return Unevaluated(name, tuple(args))

    def _get_key(self, node: ast.Call) -> Value:
        """`getKey([0|1])`: the next key pressed, by its name; 1 waits for one."""
        if len(node.args) > 1:
            raise TIError(errors.TOO_MANY_ARGUMENTS, hint=_takes(node.func, 0, 1))
        wait = bool(node.args) and self.number(node.args[0]) != cas.integer(0)
        return Str(self.dialogue.key(wait=wait))

    def _check_call(self, function: Function, node: ast.Call, args: list[Value]) -> None:
        count = len(function.params)
        if len(args) != count:
            few = len(args) < count
            code = errors.TOO_FEW_ARGUMENTS if few else errors.TOO_MANY_ARGUMENTS
            raise TIError(code, hint=_takes(node.func, count, count))
        if self._calls >= _MAX_CALL_DEPTH:
            raise TIError(errors.RECURSION)

    def _user_call(self, function: Function, node: ast.Call) -> Value:
        """A function's call. A program's is a statement of its own (`statement_steps`), but
        where a program can give a value it may be part of an expression."""
        args = self._arguments(node)
        body = function.body
        whole = node is self._whole
        if isinstance(body, ast.Program) and not body.is_function and self._form.returns_values:
            self._check_call(function, node, args)
            reads = any("getkey" in name.casefold() for name in _called(body))
            self.dialogue.run_program(node.func, self._form.where, reads_keys=reads)
            with self.dialogue.inside(), self._running(function, node, args) as activation:
                assert activation is not None
                return programs.Runner(self, activation, inside=True).run(body)
        if isinstance(body, ast.Program | ast.Code) and not body.is_function:
            hint = f"{node.func} is a program, not a function"
            raise TIError(errors.INVALID_IN_FUNCTION, hint=hint)
        if isinstance(body, ast.Code):  # it counts its own arguments: some may be left out
            return self._code_runner().call(self, body, node.func, args)
        self._check_call(function, node, args)
        with self._running(function, node, args):
            value = self._dispatch[type(body)](body)
            # only when the call is the whole result: inside a larger expression the factored
            # form would leave `f(x+h)-f(x)` half factored (batch review)
            plain = whole and not isinstance(body, ast.Program)
            if self._syntax.sum_argument_factored and len(args) == 1 and plain:
                (argument,) = args
                if isinstance(value, Expr) and isinstance(argument, Expr):
                    # `f(x+h)` for f(x)=x²-3·x is `(x+h)·(x+h-3)` (tutorials check, T10)
                    value = Expr(cas.sum_factored_out(value.raw, argument.raw))
            return value

    @contextmanager
    def _running(
        self, function: Function, node: ast.Call, args: list[Value]
    ) -> Generator[programs.Activation | None]:
        """The inside of a call. The body sees its parameters and the Problem's variables, not
        the caller's bindings."""
        body = function.body
        names = dict(zip(function.params, args, strict=True))
        caller, self._frames = self._frames, [names]
        running, self._activation = self._activation, None
        settings = self._settings  # `setMode` lasts until the call ends
        if isinstance(body, ast.Program):
            self._activation = programs.Activation(names, body.is_function, name=node.func)
        self._calls += 1
        if self._calls == 1:
            self._python_limit = sys.getrecursionlimit()
            sys.setrecursionlimit(max(self._python_limit, _CALL_FRAMES))
        try:
            yield self._activation
        finally:
            self._calls -= 1
            self._frames = caller
            self._activation = running
            if self._activation_ends(body):
                self._settings = settings
            if not self._calls:
                sys.setrecursionlimit(self._python_limit)

    def _activation_ends(self, body: ast.Expr | ast.Program | ast.Code) -> bool:
        """Whether the settings go back as a call ends: not after a ClassPad program (CR25)."""
        return not (self._form.setup_stays and isinstance(body, ast.Program))

    def _from_unit(self, raw: Raw, unit: Angle) -> Raw:
        """Convert an angle typed in `unit` to the document's angle mode."""
        return angles.convert(raw, unit, self._settings.angle)

    def _position(self, node: ast.Expr) -> int:
        """A subscript as a whole number; a fraction or symbol is a Domain error."""
        position = cas.number_value(as_expr(self.expr(node)).raw)
        if position is None or position.imag or int(position.real) != position.real:
            raise TIError(errors.DOMAIN)
        return int(position.real)

    def _index(self, node: ast.Index) -> Value:
        base = self.expr(node.base)
        if isinstance(base, MatrixValue):
            return self._matrix_part(base, node.subscripts)
        if not isinstance(base, ListValue):
            raise TIError(errors.DATA_TYPE)
        if len(node.subscripts) != 1:
            raise TIError(errors.DIMENSION)
        position = self._position(node.subscripts[0])
        if not 1 <= position <= len(base.items):
            raise TIError(errors.DIMENSION)
        return base.items[position - 1]

    def _matrix_part(self, matrix: MatrixValue, subscripts: tuple[ast.Expr, ...]) -> Value:
        """`m[r]` is a row, as a matrix, and `m[r,c]` a cell."""
        places = [self._position(node) for node in subscripts]
        sizes = (len(matrix.rows), len(matrix.rows[0]))
        if len(places) > len(sizes):
            raise TIError(errors.DIMENSION)
        if not all(1 <= place <= size for place, size in zip(places, sizes, strict=False)):
            raise TIError(errors.DIMENSION)
        row = matrix.rows[places[0] - 1]
        return MatrixValue((row,)) if len(places) == 1 else row[places[1] - 1]

    def _assign_cell(self, name: str, target: ast.Index, body: ast.Expr) -> Value:
        """`m[r,c]:=v` replaces a cell of a stored matrix."""
        stored = self.stored(name)
        if not isinstance(stored, MatrixValue):
            raise TIError(errors.DATA_TYPE)
        self._matrix_part(stored, target.subscripts)  # an error outside the matrix
        row, column = (self._position(node) for node in target.subscripts)
        value = self._evaluated(body)
        if isinstance(value, ListValue | MatrixValue | Void):
            raise TIError(errors.DATA_TYPE)
        rows = [list(each) for each in stored.rows]
        rows[row - 1][column - 1] = cell_of(value)
        self._put(name, MatrixValue(tuple(tuple(each) for each in rows)))
        return value

    def _assign_index(self, target: ast.Index, body: ast.Expr) -> Value:
        """`xs[k]:=v`: replaces element k, or appends when k is one past the end (emulator
        check 6, G7); further on is a Dimension error. A new name starts as an empty list."""
        if not isinstance(target.base, ast.Name) or len(target.subscripts) > 2:  # noqa: PLR2004
            raise _unsupported("indexed assignment to this")
        name = self._variable_name(target.base)
        if name in self._scope.locked and not self._is_own(name):
            raise TIError(errors.LOCKED)
        if name in self._scope.read_only and not self._is_own(name):
            raise TIError(errors.INVALID_INPUT)  # check run 2, G14: `sq[1]:=3`
        if len(target.subscripts) == 2:  # noqa: PLR2004
            return self._assign_cell(name, target, body)
        stored = self.stored(name)
        if stored is not None and not isinstance(stored, ListValue):
            raise TIError(errors.DIMENSION)  # `k:=5` then `k[1]:=2` (emulator check 6, S13)
        items = list(stored.items) if stored is not None else []
        position = self._position(target.subscripts[0])
        if not 1 <= position <= len(items) + 1:
            raise TIError(errors.DIMENSION)
        value = self._evaluated(body)
        if isinstance(value, ListValue | MatrixValue):
            raise TIError(errors.DOMAIN)  # a list element is a single value (check 6, S13)
        if isinstance(value, Void):
            raise TIError(errors.DATA_TYPE)
        if position > len(items):
            items.append(value)
        else:
            items[position - 1] = value
        self._put(name, ListValue(tuple(items)))
        return value

    def _matrix(self, node: ast.Matrix) -> Value:
        if len({len(row) for row in node.rows}) != 1:
            raise TIError(errors.INVALID_LIST_OR_MATRIX)
        if any(is_turned(cell) for row in node.rows for cell in row):
            return self._turned_vector(node)
        return MatrixValue(
            tuple(tuple(cell_of(self.expr(cell)) for cell in row) for row in node.rows)
        )

    def _turned_vector(self, node: ast.Matrix) -> Value:
        """`[5,∠60°]`, a vector typed by its length and direction, kept as its x and y."""
        column = len(node.rows[0]) == 1
        if len(node.rows) > 1 and not column:
            raise TIError(errors.DATA_TYPE)
        parts = rectangular_parts(self, [row[0] for row in node.rows] if column else node.rows[0])
        cells = [Expr(cas.finish(part, self._settings)) for part in parts]
        return MatrixValue(tuple((cell,) for cell in cells) if column else (tuple(cells),))

    def _unary(self, node: ast.Unary) -> Value:
        if node.op == "-":
            return _combine("*", Expr(cas.integer(-1)), self.expr(node.operand))
        if node.op == "not":
            return map_value(_not, self.expr(node.operand))
        raise _unsupported(f"the {node.op} operator here")

    def _prime(self, node: ast.Postfix) -> Value:
        """`y'` and `y''` mean a derivative only where a differential equation binds them."""
        count, inner = 1, node.operand
        while isinstance(inner, ast.Postfix) and inner.op == "'":
            count, inner = count + 1, inner.operand
        bound = (
            self.lookup(self._key(inner.text) + "'" * count)
            if isinstance(inner, ast.Name)
            else None
        )
        if bound is None:
            raise _unsupported("the ' operator here")
        return bound

    def _prime_at(self, node: ast.Call) -> Value:
        """`y'(0)=2`, a condition of a differential equation (check 6); with a variable inside
        the brackets, `y'(x+1)`, a product."""
        name, primes = node.func.rstrip("'"), node.func.count("'")
        derivative: ast.Expr = ast.Name(name)
        for _ in range(primes):
            derivative = ast.Postfix("'", derivative)
        bound = raw_of(self.expr(derivative))
        (argument,) = node.args if len(node.args) == 1 else (ast.Name("_"),)
        point = raw_of(self.expr(argument))
        if cas.is_symbolic(point):
            return _combine("*", Expr(bound), Expr(point))
        return Expr(cas.function_at(bound, point))

    def _postfix(self, node: ast.Postfix) -> Value:
        if node.op == "'":
            return self._prime(node)
        if (last := self._last_letter(node.operand)) is not None:  # `ab!` is `a·b!`
            return self.expr(ast.Binary("*", last[0], ast.Postfix(node.op, last[1])))
        value = self.expr(node.operand)
        if node.op == "ᵀ":
            return _transpose(value)
        if node.op == "!":
            return map_value(lambda v: Expr(cas.factorial(as_expr(v).raw)), value)
        if node.op == "%":
            return _combine("/", value, Expr(cas.integer(100)))
        if node.op in _POST_UNITS:
            unit = _POST_UNITS[node.op]
            return map_value(lambda v: Expr(self._from_unit(as_expr(v).raw, unit)), value)
        raise _unsupported(f"the {node.op} operator here")

    def _constrain(self, node: ast.Binary) -> Value:
        """`expr|x=value` binds a variable for `expr`; other conditions such as `x>0` are kept
        for the functions that solve within a domain, and `expr` itself is not changed by them.
        """
        bindings: dict[str, Value] = {}
        relations: list[Raw] = []
        for part in _conjuncts(node.right):
            equality = _equality(part, self._key)
            if equality is not None:
                bindings[equality[0]] = self.expr(equality[1])
            else:
                relations.append(as_expr(self.expr(part)).raw)
        if self._false_condition and any(
            cas.truth(raw_of(_apply_bindings(bindings, Expr(relation), self._settings.angle)))
            is False
            for relation in relations
        ):
            return Shown(Bool(value=False), self._false_condition)
        if _uses_constraints(node.left) and not all(
            cas.is_simple_constraint(relation) for relation in relations
        ):
            # `solve(…)|0<x<h/2` (emulator run 7, R7-A1d)
            self.warn(errors.CONSTRAINT_IGNORED)
        picks = self._syntax.conditions_pick_families and bool(relations)
        if picks and self._solved_for(node.left):
            # The ClassPad solves first and then picks what meets the conditions: `x>0` is kept
            # beside a family it does not bound (ClassPad check 2, H5b)
            warnings, non_real = list(self.warnings), self._non_real
            counters = cas.arbitrary_snapshot()
            solved = self._bound_value(node.left, bindings, [])
            if _has_family(solved):
                picked = self._picked(solved, relations)
                if picked is not None:
                    return picked
            # Not picked: solved again with the conditions in force, as if for the first time
            self.warnings[:], self._non_real = warnings, non_real
            cas.restore_arbitrary(counters)
        value = self._bound_value(node.left, bindings, relations)
        # Then into the result: `impDif(eqn,x,y)|x=4 and y=-2` differentiates first, and a user
        # function's result `eq(z)|a=-8` has the Problem's `a` in it (emulator check 6, K5, K6).
        # A variable a solving command solves for is its own: `solve(x^2=4,x)|x=2` is
        # `x=-2 or x=2` (emulator run 6, R6-B7).
        own = self._solved_for(node.left)
        value = _apply_bindings(
            {k: v for k, v in bindings.items() if k not in own}, value, self._settings.angle
        )
        if self._false_condition and _all_false(value):
            return Shown(Bool(value=False), self._false_condition)  # `{x=2}|{x=3}` (H5e)
        if picks:
            picked = self._picked(value, relations)
            return value if picked is None else picked
        return value

    def _bound_value(
        self, node: ast.Expr, bindings: dict[str, Value], relations: list[Raw]
    ) -> Value:
        """`node` worked out with the `|` values bound and the conditions in force."""
        mark = len(self._constraints)
        self._constraints.extend(relations)
        self._substitutions.append(bindings)
        try:
            with self.bound(bindings):
                return self.expr(node)
        finally:
            del self._constraints[mark:]
            self._substitutions.pop()

    def _picked(self, value: Value, relations: list[Raw]) -> Value | None:
        """A list of solutions with only the ones that meet the conditions (the ClassPad):
        a family's members, `{x=2·π·constn(1)-π/3,…}|-π≤x≤π` is `{x=-π/3,x=π/3}`; a family the
        conditions do not bound joined to them, `{x>0 and x=2·π·constn(1)+π/6,…}`; a single
        solution kept or left out. None when an item cannot be decided."""
        if not isinstance(value, ListValue) or not value.items:
            return value  # `{}|x>0` is `{}`: nothing was left out
        found: list[Value] = []
        for item in value.items:
            if not isinstance(item, Expr):
                return None
            members = cas.family_values(item.raw, relations)
            if members is not None:
                found.extend(Expr(member) for member in members)
            elif cas.has_arbitrary_integer(item.raw):
                found.append(Expr(cas.kept_with(relations, item.raw)))
            else:
                held = cas.solution_meets(item.raw, relations)
                if held is None:
                    return None
                if held:
                    found.append(item)
        if not found and self._false_condition:
            return Shown(Bool(value=False), self._false_condition)
        return ListValue(tuple(cas.in_order_of_value(found)))

    def _solved_for(self, node: ast.Expr) -> set[str]:
        """The variables a call to a solving command names (its second argument)."""
        if not (isinstance(node, ast.Call) and node.func.casefold() in _SOLVERS):
            return set()
        if len(node.args) < 2:  # noqa: PLR2004 (the expression, then the variables)
            return set()
        second = node.args[1]
        names = second.items if isinstance(second, ast.ListLit) else (second,)
        return {self._key(name.text) for name in names if isinstance(name, ast.Name)}

    def _dotted(self, node: ast.Binary, left: Value, right: Value) -> Value | None:
        """A dot operator with a matrix, or None for another operator. In `2.^m` the point is
        the number's, as on the device (emulator run 14, BL14): the entry is told so."""
        if node.op in _ELEMENTWISE:
            return _cell_by_cell(_ELEMENTWISE[node.op], left, right)
        typed = node.left.text if isinstance(node.left, ast.Number) else ""
        if typed.endswith(".") and node.op in ("^", "+", "-"):
            self.warn(errors.POINT_OF_NUMBER)
        return None

    def _binary(self, node: ast.Binary) -> Value:  # noqa: PLR0911 (an operator's kinds)
        if node.op == "|":
            return self._constrain(node)
        if node.op == "^" and (last := self._last_letter(node.left)) is not None:
            # `xy^2` is `x·y^2` where `xy` is single-letter variables
            power = ast.Binary("^", last[1], node.right)
            return self.expr(ast.Binary("*", last[0], power))
        left, right = self.expr(node.left), self.expr(node.right)
        if node.op == "/" and isinstance(node.right, ast.Binary) and node.right.quantity:
            self.warn(errors.UNIT_WITH_NUMBER)
        if isinstance(left, MatrixValue) or isinstance(right, MatrixValue):
            dotted = self._dotted(node, left, right)
            if dotted is not None:
                return dotted
        op = _ELEMENTWISE.get(node.op, node.op)
        if op in ("+", "-") and self._syntax.number_added_to_diagonal:
            if isinstance(left, MatrixValue) != isinstance(right, MatrixValue):
                self.warn(errors.ADDED_TO_DIAGONAL)  # emulator run 14, BL1
            left, right = _on_diagonal(left, right), _on_diagonal(right, left)
        if self._syntax.inequalities_stay and (kept := _left_as_typed(op, left, right)):
            return kept
        if op == "^" and isinstance(left, Expr) and isinstance(right, Expr):
            return Expr(self._power(left.raw, right.raw))
        if (
            op == "/"
            and isinstance(left, Expr)
            and isinstance(right, Expr)
            and cas.division_widens_domain(left.raw, right.raw)
        ):
            self.warn(errors.DOMAIN_WIDER)  # `x/x` is 1, with the warning (emulator run 8, R8-A2)
        if op in cas.ARITHMETIC:
            return _combine(op, left, right)
        return self._other_operator(op, left, right)

    def _other_operator(self, op: str, left: Value, right: Value) -> Value:
        if op == "∠" and isinstance(left, Expr) and isinstance(right, Expr):
            turn = angles.to_radians(right.raw, self._settings.angle)
            return Expr(cas.polar_number(left.raw, turn))
        if op in cas.LOGIC_OPS:
            return _logic(op, left, right)
        if op == "&" and isinstance(left, Str) and isinstance(right, Str):
            return Str(left.value + right.value)
        raise _unsupported(f"the {op} operator here")

    def _power(self, base: Raw, exponent: Raw) -> Raw:
        """`base^exponent`. In Real mode an odd root of a negative number is real, and a complex
        result from real operands (the square root of -4, written (-4)^(1/2)) is flagged."""
        if (sides := _each_side("^", base, exponent)) is not None:
            return sides
        if self._settings.domain == Domain.REAL and base.is_real is True and exponent.is_real:
            real = cas.real_power(base, exponent)
            if real is not None:
                return real
            result = cas.ARITHMETIC["^"](base, exponent)
            if cas.is_non_real_number(result):
                self.note_non_real()
            return result
        return cas.ARITHMETIC["^"](base, exponent)

    def _compare(self, node: ast.Compare) -> Value:
        terms = [self.expr(node.first)] + [self.expr(term) for _, term in node.rest]
        if any(isinstance(term, ListValue | MatrixValue) for term in terms) or all(
            isinstance(term, Str) for term in terms
        ):
            links = zip(node.rest, pairwise(terms), strict=True)
            return reduce(
                lambda met, link: _logic("and", met, link),
                [_compare_values(op, a, b) for (op, _), (a, b) in links],
            )
        relations = [
            cas.relation(op, as_expr(a).raw, as_expr(b).raw)
            for (op, _), (a, b) in zip(node.rest, pairwise(terms), strict=True)
        ]
        # A chain like `0≤x≤2*π` means every link holds.
        return _from_truth(relations[0] if len(relations) == 1 else cas.logic_all(relations))

    def _convert(self, node: ast.Convert) -> Value:
        target = node.target
        if not isinstance(target, ast.Name | ast.Call) or (
            self._syntax.units and str(target).startswith("_")
        ):
            return self._in_units(node.value, target)
        name = target.text if isinstance(target, ast.Name) else target.func
        run = self._catalog.lookup_conversion(name)
        if run is None:
            raise _unsupported(f"▶{target}")
        args = [] if isinstance(target, ast.Name) else self._arguments(target)
        self._converted = True  # `cos(x)^2▶sin` is `1-sin(x)^2`, and stays so
        return run(self, self.expr(node.value), args)

    def _in_units(self, typed: ast.Expr, target: ast.Expr) -> Value:
        """`2_km▶_mi`: only the display changes; what is kept is in base units."""
        value = self.expr(typed)
        if isinstance(target, ast.Name) and target.text in units.TEMPERATURES:
            temperature = temperature_shown(self, typed, value, target.text)
            if temperature is not None:
                return temperature
        unit = raw_of(self.expr(target))

        def convert(item: Value) -> Value:
            number = cas.finish(cas.quotient(raw_of(item), unit), self._settings)
            if cas.has_units(number) or not cas.units_agree(raw_of(item)):
                named = cas.names_in(raw_of(item)) | cas.names_in(unit)
                hint = _TEMPERATURE_HINT if named & units.TEMPERATURES.keys() else ""
                raise TIError(errors.INCONSISTENT_UNITS, hint=hint)
            text = self.text(Expr(number))
            written = f"({text})*{target}" if cas.is_sum(number) else f"{text}*{target}"
            return Shown(item, written, decimal=(written, ""))

        if isinstance(value, MatrixValue):
            rows = [",".join(self.text(convert(cell)) for cell in row) for row in value.rows]
            return Shown(value, f"[{';'.join(rows)}]")
        return map_value(convert, value)


def _called(node: object) -> list[str]:
    """The names of every function called anywhere in `node`."""
    found: list[str] = []
    if isinstance(node, ast.Call | ast.Command):  # `GetKey k` is a command on the ClassPad
        found.append(node.func if isinstance(node, ast.Call) else node.name)
    if isinstance(node, tuple | list):
        for item in node:
            found.extend(_called(item))
    elif dataclasses.is_dataclass(node):
        for each in dataclasses.fields(node):
            found.extend(_called(getattr(node, each.name)))
    return found


def _has_family(value: Value) -> bool:
    """Whether a list of solutions has a family in it, `x=2·π·constn(1)+π/6`."""
    return isinstance(value, ListValue) and any(
        isinstance(item, Expr) and cas.has_arbitrary_integer(item.raw) for item in value.items
    )


def _all_false(value: Value) -> bool:
    """Whether a value is false, or a list of nothing but false: `{3=2}`."""
    if isinstance(value, ListValue):
        return bool(value.items) and all(_all_false(item) for item in value.items)
    return isinstance(value, Bool) and not value.value


def _names_in(node: object, *, calls: bool = True) -> Generator[str]:
    """The names a syntax tree mentions, as variables or (with `calls`) called functions."""
    if isinstance(node, ast.Name):
        yield node.text
    elif calls and isinstance(node, ast.Call):
        yield node.func
    if isinstance(node, tuple):
        for item in node:
            yield from _names_in(item, calls=calls)
    elif dataclasses.is_dataclass(node) and not isinstance(node, type):
        for field in dataclasses.fields(node):
            yield from _names_in(getattr(node, field.name), calls=calls)


def _apply_bindings(bindings: dict[str, Value], value: Value, unit: Angle) -> Value:
    """Put the `|` values into whatever of their variables a result still holds."""
    replacements = {
        name: raw_of(binding)
        for name, binding in bindings.items()
        if isinstance(binding, Expr | Bool | Shown)
    }
    if not replacements:
        return value

    def put(item: Value) -> Value:
        if not isinstance(item, Expr):
            return item
        raw = item.raw
        for name, new in replacements.items():
            raw = angles.substitute(raw, cas.symbol(name), new, unit)
        if cas.is_boolean(raw):
            return _from_truth(raw)
        return Expr(cas.tidy_substitution(raw))

    return map_value(put, value)


_CONSTRAINED = frozenset({"solve", "csolve", "nsolve", "zeros", "czeros", "fmin", "fmax"})


def _uses_constraints(node: ast.Expr) -> bool:
    """A call that solves within the conditions after `|`."""
    return isinstance(node, ast.Call) and node.func.lower() in _CONSTRAINED


def _conjuncts(node: ast.Expr) -> list[ast.Expr]:
    """Split `a and b and c` into its parts."""
    if isinstance(node, ast.Binary) and node.op == "and":
        return _conjuncts(node.left) + _conjuncts(node.right)
    return [node]


def _equality(node: ast.Expr, key: Callable[[str], str]) -> tuple[str, ast.Expr] | None:
    """Read `x=value` into (name, value)."""
    if isinstance(node, ast.Compare) and len(node.rest) == 1:
        (op, value), name = node.rest[0], node.first
        if op == "=" and isinstance(name, ast.Name):
            return key(name.text), value
    return None
