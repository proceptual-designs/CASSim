"""Tree-walking interpreter for the pseudocode dialect.

It records a `Step` per executed line (steps.py) so a run can be stepped forwards and backwards
without re-executing, and it enforces the run limits of FR-SET-009. Errors are reported in
pseudocode terms with a line number.
"""

import cmath
import math
import random
import re
import sys
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass, fields, is_dataclass, replace
from difflib import get_close_matches
from fractions import Fraction
from typing import TypeGuard

from cassim.runtime.pseudocode import arith, exact_complex, list_functions
from cassim.runtime.pseudocode.algebra import (
    Algebra,
    Expression,
    algebra_of,
    holds_expression,
)
from cassim.runtime.pseudocode.errors import (
    PseudocodeError,
    PseudocodeRuntimeError,
    RunLimitError,
)
from cassim.runtime.pseudocode.list_functions import arity as _arity
from cassim.runtime.pseudocode.settings import Settings
from cassim.runtime.pseudocode.steps import Change, RunResult, Step
from cassim.runtime.pseudocode.talk import Steps, Talk, finished
from cassim.runtime.pseudocode.tree import (
    Append,
    Assign,
    AssignAll,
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
    Param,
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

_MISSING = object()
_INT = re.compile(r"[+-]?\d+")
_DECIMAL = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([Eeᴇ][+-]?\d+)?")
_FRACTION = re.compile(r"([+-]?\d+)\s*/\s*(\d+)")
# `1+2i`, `-ⅈ`, `1/2-0.5ⅈ`: an optional real part, then the imaginary one. A lone `i` is text.
_PART = r"(?:\d+\s*/\s*\d+|(?:\d+\.?\d*|\.\d+)(?:[Eeᴇ][+-]?\d+)?)"
_COMPLEX = re.compile(rf"([+-]?{_PART}(?=\s*[+-]))?\s*([+-]?)\s*({_PART})?\s*[iⅈ]")
_ARITHMETIC: dict[str, Callable[[object, object], object]] = {
    "+": arith.add, "-": arith.sub, "*": arith.mul, "div": arith.floordiv, "mod": arith.mod,
}  # fmt: skip
_PYTHON_I = re.compile(r"(?<=[\d.])\s*[jJ]\b")  # `3+4j`: Python's ⅈ
_ONE_PIECE = re.compile(r"[\w.√]+(\([^()]*\))?")  # an expression that needs no brackets: x, √(2)
_MULTIPLY = {"*": "×", "/": "/", "÷": "÷", "+": " + ", "-": " − ", "^": "^", "div": " div ",
             "mod": " mod ", "and": " and ", "or": " or "}  # fmt: skip


class _Return(Exception):
    def __init__(self, value: object) -> None:
        super().__init__()
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Cancelled(Exception):
    pass


class Scope:
    __slots__ = ("parent", "vars")

    def __init__(self, parent: Scope | None = None) -> None:
        self.parent = parent
        self.vars: dict[str, object] = {}

    def get(self, name: str) -> object:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.vars:
                return scope.vars[name]
            scope = scope.parent
        return _MISSING

    def names(self) -> set[str]:
        out: set[str] = set()
        scope: Scope | None = self
        while scope is not None:
            out.update(scope.vars)
            scope = scope.parent
        return out


@dataclass(slots=True)
class UserFunc:
    name: str
    params: tuple[Param, ...]
    body: list[Stmt]
    scope: Scope

    def describe(self) -> str:
        params = ", ".join(param.name for param in self.params)
        return f"function {self.name}({params})"


@dataclass(slots=True)
class ExprFunc:
    """A function made from an expression: an expression-form argument, or `P(x) ← …`."""

    name: str
    params: tuple[str, ...]
    expr: Expr
    scope: Scope

    def describe(self) -> str:
        return f"function {self.name}({', '.join(self.params)})"


@dataclass(slots=True)
class Builtin:
    name: str
    fn: Callable[[Interpreter, list[object]], object]

    def describe(self) -> str:
        return f"function {self.name}"


@dataclass(slots=True)
class GivenFunc:
    """A function a calculator gave as an expression in `variable`: `x^2-2` for `f(x)`."""

    name: str
    variable: str
    value: object

    def describe(self) -> str:
        return f"function {self.name}({self.variable})"


type Function = UserFunc | ExprFunc | Builtin | GivenFunc

# What a call from a calculator may do in all, where no one may be watching to stop it
_MOST_WORK = 100_000


# The start of the error a run stops with when `input` has no value yet: the app asks for one.
WAITING_FOR_INPUT = "waiting for a value for "


_WORD = re.compile(r"[^\W\d]\w*")
_IMAGINARY_UNIT = exact_complex.Gaussian(0, 1)


def infer_input(text: str, settings: Settings) -> object:
    """`input x` reads a line and infers its type: anything that can be a number is one."""
    s = text.strip()
    if _INT.fullmatch(s):
        return int(s)
    if _DECIMAL.fullmatch(s):
        return arith.parse_literal(s.replace("ᴇ", "E"), settings)
    m = _FRACTION.fullmatch(s)
    if m and int(m.group(2)) != 0:
        if settings.number == "approx":
            return int(m.group(1)) / int(m.group(2))
        return arith.norm(Fraction(int(m.group(1)), int(m.group(2))))
    m = _COMPLEX.fullmatch(s.replace("−", "-"))
    if m and s != "i":
        re_part = infer_input(m.group(1) or "0", settings)
        im_part = infer_input(m.group(2) + (m.group(3) or "1"), settings)
        if arith.is_number(re_part) and arith.is_number(im_part):  # not 1/0
            return arith.add(re_part, arith.mul(im_part, _IMAGINARY_UNIT))
    return text


def _snapshot(value: object) -> object:
    """A value as it is now: a list is copied, so a later `append` or `a[i] ← ...` does not
    change what an earlier trace row shows (nor what stepping back restores)."""
    return deepcopy(value) if isinstance(value, list) else value


def _is_function(v: object) -> TypeGuard[Function]:
    return isinstance(v, UserFunc | ExprFunc | Builtin | GivenFunc)


# The statements with others in them. A program that nobody watches runs the rest straight through
_BLOCKS = (If, While, For, ForEach, RepeatTimes, RepeatUntil)


def _placed(error: Exception, line: int) -> Exception:
    """An error in a statement, with its line unless it has one from further in."""
    if isinstance(error, PseudocodeError):
        error.line = error.line or line
        return error
    division = isinstance(error, ZeroDivisionError)
    return PseudocodeRuntimeError("division by zero" if division else "a number is too large", line)


class Interpreter:
    def __init__(  # noqa: PLR0913
        self,
        program: Program,
        settings: Settings | None = None,
        inputs: Iterable[str] = (),
        *,
        trace: bool = True,
        cancelled: Callable[[], bool] | None = None,
        algebra: Algebra | None = None,
        talk: Talk | None = None,
    ) -> None:
        self.program = program
        settings = settings or Settings()
        base = 0 if program.python else settings.index_base
        self.settings = replace(settings, python=program.python, index_base=base)
        self.inputs = iter(inputs)
        self.trace = trace
        self.traced_all = True
        self.globals = Scope()
        self.scope = self.globals
        self.output: list[str] = []
        self.steps: list[Step] = []
        self.depth = 0
        self.iterations = 0
        self.loops: list[list[int]] = []
        self.loop_entries = 0
        self.body_runs = 0
        self.max_loop_depth = 0
        self.functions: list[str] = []
        self.user_calls = 0
        self.altered: list[Change] = []  # lists changed by a call in the line being run
        self.in_place = 0  # how many calls have changed a list
        self.memo: dict[int, object] = {}
        self.rng = random.Random(self.settings.seed)
        self.cancelled = cancelled
        self.algebra = algebra
        self.talk = talk
        # The statement being run may wait. One in a function that a calculation calls may not: it
        # would have to go on from the middle of that calculation.
        self.pausing = talk is not None and talk.live
        self.work = 0  # the loop passes and calls that count towards the limit to them all
        self.symbols: list[str] = []  # names used with no value, in the order met

    # ------------------------------------------------------------------ running

    def run(self) -> RunResult:
        """The whole program, where nobody watches it."""
        return finished(self.run_steps())

    def run_steps(self) -> Steps[RunResult]:
        limit = sys.getrecursionlimit()
        sys.setrecursionlimit(max(limit, 30_000))
        halt, error, error_line = "finished", None, 0
        try:
            for stmt in self.program.body:
                if isinstance(stmt, Define):  # callable before its line; recorded at it
                    self.exec_define(stmt, record=False)
            yield from self.block_steps(self.program.body)
        except _Return:
            pass
        except RunLimitError as e:
            halt, error, error_line = "step_limit", e.message, e.line
        except PseudocodeError as e:
            halt, error, error_line = "error", e.message, e.line
        except RecursionError:
            halt, error = "error", "the program recurses too deeply"
        except _Cancelled:
            halt, error, error_line = "cancelled", "stopped", 0
        finally:
            sys.setrecursionlimit(limit)
        last = self.steps[-1].line if self.steps else 0
        self.steps.append(
            Step(len(self.steps), error_line or last, "halt", 0, calc=error or "finished")
        )
        held = self.globals.vars
        functions = {n: v.describe() for n, v in held.items() if _is_function(v)}
        variables = self.variables()
        change_counts: dict[str, int] = {}
        for step in self.steps:
            for change in step.changes:
                change_counts[change.name] = change_counts.get(change.name, 0) + 1
        # What changed after the last recorded step is not known
        constants = tuple(n for n in variables if self.traced_all and change_counts.get(n, 0) == 1)
        return RunResult(
            self.output, self.steps, self.program.warnings, halt, error, error_line, variables,
            self.loop_entries, self.max_loop_depth, self.body_runs, constants, functions,
            tuple(self.symbols), self.traced_all,
        )  # fmt: skip

    def variables(self) -> dict[str, object]:
        """The program's own variables, as they are now."""
        return {n: v for n, v in self.globals.vars.items() if not _is_function(v)}

    def call_named(self, name: str, args: list[object]) -> object:
        """The value of one of the program's functions, for a calculator that calls it. Capitals
        in the name do not count, as they do not there. Of the rest of the program only
        constants (`g = 9.8`) are set, and those only where there is nothing else to run."""
        limit = sys.getrecursionlimit()
        sys.setrecursionlimit(max(limit, 30_000))
        try:
            body = self.program.body
            for stmt in body:
                if isinstance(stmt, Define):
                    self.exec_define(stmt, record=False)
            plain = is_library(self.program)
            for stmt in body:
                if isinstance(stmt, FuncAssign) or (plain and isinstance(stmt, Assign | AssignAll)):
                    self.exec(stmt)
            held = self.globals.vars
            functions = {n: v for n, v in held.items() if isinstance(v, UserFunc | ExprFunc)}
            wanted = name.casefold()  # a constant `G` may be beside a function `g`
            found = functions.get(name) or next(
                (v for n, v in functions.items() if n.casefold() == wanted), None
            )
            if isinstance(found, UserFunc):
                shown = ", ".join(self.tfmt(arg) for arg in args)
                return self.run_function(found, self.bound(found, args), shown, 0)
            return self.call_function(found, args, 0)
        except RecursionError:
            raise PseudocodeRuntimeError("the program recurses too deeply") from None
        finally:
            sys.setrecursionlimit(limit)

    def bound(self, f: UserFunc, args: list[object]) -> Scope:
        """The inside of a call with these values."""
        if len(args) > len(f.params):
            raise PseudocodeRuntimeError(
                f"{f.name} takes {len(f.params)} argument(s), got {len(args)}"
            )
        local = Scope(f.scope)
        for at, param in enumerate(f.params):
            if at < len(args) and param.sig:
                local.vars[param.name] = GivenFunc(param.name, param.sig[0], args[at])
            elif at < len(args):
                local.vars[param.name] = args[at]
            elif param.default is not None:
                self.scope = local
                try:
                    local.vars[param.name] = self.eval(param.default)
                finally:
                    self.scope = self.globals
            else:
                raise PseudocodeRuntimeError(f"{f.name} needs a value for {param.name}")
        return local

    def spent(self, line: int) -> None:
        """A pass of a loop or a call is begun: there is a limit to them all."""
        if self.cancelled is not None and self.cancelled():
            raise _Cancelled
        self.work += 1
        most = self.settings.max_work if self.algebra is None else _MOST_WORK
        if self.work > most:
            raise RunLimitError(
                f"stopped after {most:,} loop passes and calls: does it ever end?",
                line,
                "iterations",
            )
        if self.algebra is not None and self.algebra.out_of_time:
            raise RunLimitError("too slow", line, "time")

    def record(  # noqa: PLR0913
        self,
        line: int,
        kind: str,
        *,
        changes: tuple[Change, ...] = (),
        cond: tuple[str, bool] | None = None,
        calc: str = "",
        output: str | None = None,
        function: str | None = None,
    ) -> None:
        if not self.trace:
            return
        if self.cancelled is not None and self.cancelled():
            raise _Cancelled
        if len(self.steps) >= self.settings.max_events:
            self.trace = self.traced_all = False  # the run goes on without it
            return
        loop = (self.loops[-1][0], self.loops[-1][1]) if self.loops else None
        if kind != "call":
            changes = self.with_altered(changes)
        changes = tuple(replace(c, old=_snapshot(c.old), new=_snapshot(c.new)) for c in changes)
        if function is None:
            function = self.functions[-1] if self.functions else ""
        self.steps.append(
            Step(
                len(self.steps), line, kind, self.depth, changes, cond, calc, output, loop, function
            )
        )

    def with_altered(self, changes: tuple[Change, ...]) -> tuple[Change, ...]:
        """And the lists that calls in this line have changed, which are then told."""
        named = {change.name for change in changes}
        also = {c.name: c for c in reversed(self.altered) if c.name not in named}
        self.altered = []
        return (*changes, *also.values())

    def body_steps(self, body: list[Stmt]) -> Steps[None]:
        """One pass through a loop body. It may pause even with nothing in it, so that an empty
        loop can be stopped."""
        self.body_runs += 1
        if self.pausing:
            yield from self.breathe()
        try:
            yield from self.block_steps(body)
        except _Continue:
            return

    def breathe(self) -> Steps[None]:
        """Let others in, if it is time to. A program that can be stopped by hand has no limit."""
        assert self.talk is not None
        self.work = 0
        pause = self.talk.rest()
        if pause is not None:
            yield pause

    def worked[T](self, work: Callable[[], T]) -> Steps[T]:
        """A part of a statement, which may need a key or an answer that has not come. It is then
        done again when it has, so none of the program's functions may have been called in it, and
        no list changed: what they did would be done twice."""
        if not self.pausing or self.talk is None:
            return work()
        done = self.user_calls, self.in_place
        same = lambda: (self.user_calls, self.in_place) == done  # noqa: E731
        return (yield from self.talk.worked(work, same))

    def block_steps(self, body: list[Stmt]) -> Steps[None]:
        for stmt in body:
            if self.pausing or isinstance(stmt, _BLOCKS):
                yield from self.statement_steps(stmt)
            else:
                self.exec(stmt)

    def reached(self, s: Stmt) -> None:
        """A statement is about to run: for a trace that wants to know."""

    def exec(self, s: Stmt) -> None:
        """A statement with no others in it, where the program cannot wait."""
        saved, self.memo = self.memo, {}
        try:
            self.reached(s)
            self._exec(s)
        except (PseudocodeError, ZeroDivisionError, OverflowError) as error:
            raise _placed(error, s.line) from None
        finally:
            self.memo = saved

    def statement_steps(self, s: Stmt) -> Steps[None]:  # noqa: PLR0912
        saved, self.memo = self.memo, {}
        try:
            if self.pausing:
                yield from self.breathe()
            self.reached(s)
            match s:
                case If():
                    yield from self.if_steps(s)
                case While():
                    yield from self.while_steps(s)
                case For():
                    yield from self.for_steps(s)
                case ForEach():
                    yield from self.foreach_steps(s)
                case RepeatTimes():
                    yield from self.repeat_times_steps(s)
                case RepeatUntil():
                    yield from self.repeat_until_steps(s)
                case Assign():
                    value = yield from self.value_steps(s.value)
                    yield from self.worked(lambda: self.exec_assign(s, value))
                case Return(value=Call() as call):
                    value = yield from self.value_steps(call)
                    self.exec_return(s, value)
                case ExprStmt():
                    before = self.user_calls
                    yield from self.value_steps(s.expr)
                    self.called_alone(s, before)
                case _:
                    yield from self.worked(lambda: self._exec(s))
        except (PseudocodeError, ZeroDivisionError, OverflowError) as error:
            raise _placed(error, s.line) from None
        finally:
            self.memo = saved

    def value_steps(self, e: Expr) -> Steps[object]:
        """An expression's value. A call of one of the program's functions that is all of it is
        run a statement at a time, so that the function can wait."""
        target = self.scope.get(e.name) if isinstance(e, Call) and not e.builtin else None
        if not isinstance(e, Call) or not isinstance(target, UserFunc):
            return (yield from self.worked(lambda: self.eval(e)))
        local, shown = yield from self.worked(lambda: self.given_to(target, e))
        value = yield from self.function_steps(target, local, shown, e.line)
        self.memo[id(e)] = value
        return value

    def _exec(self, s: Stmt) -> None:
        match s:
            case Assign():
                self.exec_assign(s, self.eval(s.value))
            case AssignAll():
                self.exec_assign_all(s)
            case FuncAssign():
                self.scope.vars[s.name] = ExprFunc(s.name, s.params, s.body, self.scope)
                self.record(
                    s.line,
                    "assign",
                    calc=f"{s.name}({', '.join(s.params)}) ← {self.render(s.body)}",
                )
            case Input():
                self.exec_input(s)
            case Print():
                self.exec_print(s)
            case Append():
                target = self.eval(s.target)
                value = self.eval(s.value)
                if not isinstance(target, list):
                    raise PseudocodeRuntimeError("append needs a list")
                before = _snapshot(target)
                target.append(value)
                # A named list shows its new value on this row, as an assignment would.
                grown = (
                    (Change(s.target.name, before, target),) if isinstance(s.target, Name) else ()
                )
                self.record(s.line, "assign", changes=grown, calc=f"append {self.tfmt(value)}")
            case ExprStmt():
                before = self.user_calls
                self.eval(s.expr)
                self.called_alone(s, before)
            case Return():
                self.exec_return(s, None if s.value is None else self.eval(s.value))
            case Break() | Continue():
                self.leave_pass(s)
            case Define():
                self.exec_define(s)

    # ------------------------------------------------------------------ statements

    def exec_return(self, s: Return, value: object) -> None:
        shown = "" if s.value is None else self.render(s.value)
        result = "" if value is None else self.tfmt(value)
        calc = result if shown == result or not shown else f"{shown} = {result}"
        self.record(s.line, "return", calc=calc)
        raise _Return(value)

    def called_alone(self, s: ExprStmt, before: int) -> None:
        """A call that is a statement: the program's own functions have made their row."""
        if self.altered and isinstance(s.expr, Call):
            given = ", ".join(self.render(arg) for arg in s.expr.args[1:])
            self.record(s.line, "assign", calc=f"{s.expr.name} {given}".strip())
        elif self.user_calls == before:
            self.record(s.line, "call", calc=self.render(s.expr))

    def leave_pass(self, s: Break | Continue) -> None:
        stops = isinstance(s, Break)
        if not self.loops:
            word = "break" if stops else "continue"
            raise PseudocodeRuntimeError(f"{word} is only for inside a loop")
        raise _Break if stops else _Continue

    def exec_define(self, s: Define, *, record: bool = True) -> None:
        """Make the function, and give the `define` line its own trace row (Simon, 2026-11-22)."""
        self.scope.vars[s.name] = UserFunc(s.name, s.params, s.body, self.scope)
        if not record:
            return
        params = ", ".join(
            p.name
            + (f"({', '.join(p.sig)})" if p.sig is not None else "")
            + (f" = {self.render(p.default)}" if p.default is not None else "")
            for p in s.params
        )
        self.record(s.line, "define", calc=f"define {s.name}({params})")

    def set_var(self, name: str, value: object) -> Change:
        old = self.scope.vars.get(name, _MISSING)
        self.scope.vars[name] = value
        return Change(name, None if old is _MISSING else old, value, old is not _MISSING)

    def exec_assign(self, s: Assign, value: object) -> None:
        change, calc = self.assigned(s, value)
        self.record(s.line, "assign", changes=(change,), calc=calc)

    def exec_assign_all(self, s: AssignAll) -> None:
        values = [self.eval(value) for value in s.values]
        done = [
            self.assigned(Assign(target, value, s.line), given)
            for target, value, given in zip(s.targets, s.values, values, strict=True)
        ]
        changes = tuple(change for change, _ in done)
        self.record(s.line, "assign", changes=changes, calc="; ".join(calc for _, calc in done))

    def assigned(self, s: Assign, value: object) -> tuple[Change, str]:
        """The value given to its variable or item, and how a trace says so."""
        if value is None:
            raise PseudocodeRuntimeError("that function returned no value")
        shown, result = self.render(s.value), self.tfmt(value)
        if isinstance(s.target, Name):
            change = self.set_var(s.target.name, value)
            label = s.target.name
        else:
            seq, idx = self.list_slot(self.eval(s.target.target), self.eval(s.target.index))
            old = list(seq)
            seq[idx] = value
            label = f"{self.render(s.target.target)}[{self.render(s.target.index)}]"
            name = s.target.target.name if isinstance(s.target.target, Name) else label
            change = Change(name, old, seq)
        return change, f"{label} = {result}" if shown == result else f"{label} = {shown} = {result}"

    def answer(self, prompt: str, name: str) -> str:
        """What is typed for an `input`, whose value is for `name`."""
        text = next(self.inputs, None)
        if text is not None:
            return text
        if self.talk is None:
            raise PseudocodeRuntimeError(f"{WAITING_FOR_INPUT}{name}")
        text = self.talk.ask(prompt or name)
        if text is None:
            raise PseudocodeRuntimeError(f"stopped: no value was given for {name}")
        return text

    def input_name(self, target: Name | Index) -> str:
        if isinstance(target, Name):
            return target.name
        within = target.target.name if isinstance(target.target, Name) else "the list"
        return f"{within}[{self.fmt(self.eval(target.index))}]"

    def typed(self, text: str) -> object:
        """What was typed, as a value. A calculator also reads a number as it does, so √(2) and
        2π are exact; any other text is text."""
        value = infer_input(text, self.settings)
        if self.algebra is None or not isinstance(value, str) or not text.strip():
            return value
        if any(self._in_problem(self.algebra, word) for word in _WORD.findall(text)):
            return value  # the word `a`, not what the Problem has under that name
        try:
            read = self.algebra.read(text, {})
        except PseudocodeError:
            return value
        real = isinstance(read, Expression) and self.algebra.number(read.value) is not None
        return read if real or arith.is_number(read) else value

    def number_typed(self, text: str) -> object:
        """`input_num()`: a whole number, a decimal, a fraction or a complex number, with Python's
        `j` or the calculator's `i`; and whatever else a calculator reads as a number."""
        value = self.typed(_PYTHON_I.sub("i", text))
        algebra = self.algebra
        if arith.is_number(value) or (
            algebra is not None
            and isinstance(value, Expression)
            and (algebra.number(value.value) is not None)
        ):
            return value
        raise PseudocodeRuntimeError(f"input_num needs a number, not {text.strip() or 'nothing'}")

    def made_of(self, text: str, read: str) -> object:
        """What was typed, as the kind of value the program asked for (`Input.read`)."""
        if read == "text":
            return text
        if read in CONVERSIONS:
            return BUILTINS[read].fn(self, [text])
        return self.number_typed(text) if read == "num" else self.typed(text)

    def python_input(self, e: Call) -> object:
        """`input("…")` or `input_num("…")` anywhere in a calculation."""
        _arity(e.name, list(e.args), 0, 1)
        prompt = self.fmt(self.eval(e.args[0])) if e.args else ""
        text = self.answer(prompt, prompt.strip(" :=?") or "input")
        return self.made_of(text, "text" if e.name == "input" else "num")

    @staticmethod
    def _in_problem(algebra: Algebra, word: str) -> bool:
        return algebra.value_of(word) is not None or algebra.kind(word) == "function"

    def exec_input(self, s: Input) -> None:
        value = self.made_of(self.answer(s.prompt, self.input_name(s.target)), s.read)
        if isinstance(s.target, Name):
            change = self.set_var(s.target.name, value)
        else:
            seq, idx = self.list_slot(self.eval(s.target.target), self.eval(s.target.index))
            old = list(seq)
            seq[idx] = value
            change = Change(str(self.render(s.target.target)), old, seq)
        self.record(s.line, "input", changes=(change,), calc=f"input {self.tfmt(value)}")

    def exec_print(self, s: Print) -> None:
        parts: list[str] = []
        for item in s.items:
            value = self.eval(item)
            if _is_function(value) or value is None:
                raise PseudocodeRuntimeError("cannot print a function")
            parts.append(self.fmt(value))
        text = " ".join(parts)
        self.output.append(text)
        if self.talk is not None:
            self.talk.say(text)
        self.record(s.line, "print", output=text, calc=text)

    def if_steps(self, s: If) -> Steps[None]:
        for cond, body, line in s.branches:
            result = yield from self.test_steps(cond, line, "if")
            if result:
                yield from self.block_steps(body)
                return
        if s.orelse is not None:
            yield from self.block_steps(s.orelse)

    def test_steps(self, cond: Expr, line: int, kind: str) -> Steps[bool]:
        if not self.pausing:
            return self.condition(cond, line, kind)
        return (yield from self.worked(lambda: self.condition(cond, line, kind)))

    def condition(self, cond: Expr, line: int, kind: str) -> bool:
        saved, self.memo = self.memo, {}
        try:
            value = self.eval(cond)
            if isinstance(value, Expression):
                settled = value.algebra.decide(value.value)
                value = value if settled is None else settled
            result = arith.truthy(value)
            if self.trace:
                self.record(line, "condition", cond=(self.render(cond), result), calc=kind)
            return result
        finally:
            self.memo = saved

    def enter_loop(self, line: int) -> None:
        self.loops.append([line, 0])
        self.loop_entries += 1
        self.max_loop_depth = max(self.max_loop_depth, len(self.loops))

    def next_pass(self, line: int) -> None:
        self.loops[-1][1] += 1
        self.iterations += 1
        self.spent(line)
        # per loop run, not across loops; a calculator's program that is watched has no limit
        watched = self.pausing and self.algebra is not None
        if self.loops[-1][1] > self.settings.max_iterations and not watched:
            raise RunLimitError(
                f"stopped after {self.settings.max_iterations:,} loop passes: does it ever end?",
                line,
                "iterations",
            )

    def while_steps(self, s: While) -> Steps[None]:
        self.enter_loop(s.line)
        try:
            while True:
                self.next_pass(s.line)
                if not (yield from self.test_steps(s.cond, s.line, "while")):
                    break
                try:
                    yield from self.body_steps(s.body)
                except _Break:
                    break
        finally:
            self.loops.pop()

    def for_steps(self, s: For) -> Steps[None]:
        start, stop, step = yield from self.worked(
            lambda: (
                self.eval(s.start),
                self.eval(s.stop),
                1 if s.step is None else self.eval(s.step),
            )
        )
        try:
            lo = arith.real_value("from", start)
            hi = arith.real_value("to", stop)
            by = arith.real_value("step", step)
        except PseudocodeRuntimeError as e:
            raise PseudocodeRuntimeError(f"a for loop: {e.message}", s.line) from None
        if by == 0:
            raise PseudocodeRuntimeError("the step of a for loop cannot be 0", s.line)
        count = self.pass_count(lo, hi, by)
        self.enter_loop(s.line)
        try:
            for k in range(count):
                self.next_pass(s.line)
                value = start if k == 0 else arith.add(start, arith.mul(k, step))
                change = self.set_var(s.var, value)
                self.record(s.line, "loop", changes=(change,), calc=f"{s.var} = {self.tfmt(value)}")
                try:
                    yield from self.body_steps(s.body)
                except _Break:
                    break
        finally:
            self.loops.pop()

    @staticmethod
    def pass_count(start: float | Fraction, stop: float | Fraction, step: float | Fraction) -> int:
        quotient = (stop - start) / step
        if isinstance(quotient, float):
            quotient += 1e-9 * max(1.0, abs(quotient))  # 0.1 + 0.1 + ... should reach the stop
        return max(0, math.floor(quotient) + 1)

    def foreach_steps(self, s: ForEach) -> Steps[None]:
        seq = yield from self.worked(lambda: self.eval(s.iterable))
        if not isinstance(seq, list | str):
            raise PseudocodeRuntimeError("for each needs a list", s.line)
        self.enter_loop(s.line)
        try:
            # Python's loop goes by place in the list as it is, so `L.remove(x)` skips an item
            for item in seq if self.settings.python else list(seq):
                self.next_pass(s.line)
                change = self.set_var(s.var, item)
                self.record(s.line, "loop", changes=(change,), calc=f"{s.var} = {self.tfmt(item)}")
                try:
                    yield from self.body_steps(s.body)
                except _Break:
                    break
        finally:
            self.loops.pop()

    def repeat_times_steps(self, s: RepeatTimes) -> Steps[None]:
        n = yield from self.worked(lambda: self.eval(s.count))
        if not isinstance(n, int) or isinstance(n, bool):
            raise PseudocodeRuntimeError("repeat needs a whole number of times", s.line)
        self.enter_loop(s.line)
        try:
            for k in range(1, n + 1):
                self.next_pass(s.line)
                self.record(s.line, "loop", calc=f"pass {k} of {n}")
                try:
                    yield from self.body_steps(s.body)
                except _Break:
                    break
        finally:
            self.loops.pop()

    def repeat_until_steps(self, s: RepeatUntil) -> Steps[None]:
        self.enter_loop(s.line)
        try:
            while True:
                self.next_pass(s.line)
                try:
                    yield from self.body_steps(s.body)
                except _Break:
                    break
                if (yield from self.test_steps(s.cond, s.until_line, "until")):
                    break
        finally:
            self.loops.pop()

    # ------------------------------------------------------------------ expressions

    def fmt(self, v: object) -> str:
        return arith.format_value(v, self.settings)

    def tfmt(self, v: object) -> str:
        """A value for a trace cell, with a true minus sign."""
        return arith.format_value(v, self.settings, minus=arith.MINUS)

    def eval_index(self, e: Index) -> object:
        target, index = self.eval(e.target), self.eval(e.index)
        if isinstance(target, Expression) and isinstance(index, int):  # a matrix's row
            if self.settings.python and index < 0:
                return target.algebra.item(target.value, -index, from_end=True)
            return target.algebra.item(target.value, index - self.settings.index_base + 1)
        seq, i = self.list_slot(target, index)
        return seq[i]

    def list_slot(self, seq: object, index: object) -> tuple[list[object], int]:
        if not isinstance(seq, list):
            raise PseudocodeRuntimeError("only lists can be indexed")
        if not isinstance(index, int) or isinstance(index, bool):
            raise PseudocodeRuntimeError("a list index must be a whole number")
        i = index - self.settings.index_base
        if i < 0 and self.settings.python:
            i += len(seq)  # L[-1] is the last item
        if not 0 <= i < len(seq):
            raise PseudocodeRuntimeError(
                f"index {index} is outside the list (it has {len(seq)} items)"
            )
        return seq, i

    def eval(self, e: Expr) -> object:  # noqa: PLR0911, PLR0912
        match e:
            case Num():
                return arith.parse_literal(e.text, self.settings)
            case Str():
                return e.value
            case Constant(name="ⅇ" | "π" as name):
                return self.special_name(name)
            case Constant(name="ⅈ"):
                return _IMAGINARY_UNIT
            case Name():
                return self.eval_name(e)
            case Paren():
                return self.eval(e.inner)
            case Unary():
                v = self.eval(e.operand)
                match e.op:
                    case "-":
                        return arith.neg(v)
                    case "not":
                        return not arith.truthy(v)
                    case "abs":
                        return BUILTINS["abs"].fn(self, [v])
                    case _:
                        return BUILTINS["sqrt"].fn(self, [v])
            case Binary():
                return self.eval_binary(e)
            case Compare():
                return self.eval_compare(e)
            case Call():
                value = self.eval_call(e)
                self.memo[id(e)] = value
                return value
            case Index():
                value = self.eval_index(e)
                self.memo[id(e)] = value
                return value
            case ListLit():
                return [self.eval(x) for x in e.items]

    def text_as_number(self, e: Expr, value: object, other: object) -> None:
        """In Python `input()` gives text, so the usual slip is to work with it as a number."""
        if not isinstance(value, str) or isinstance(other, str | list):
            return
        if arith.is_number(infer_input(value, self.settings)):
            name = e.name if isinstance(e, Name) else f"'{value}'"
            raise PseudocodeRuntimeError(
                f"{name} is text, not a number: use float(input()) or input_num()"
            )

    def text_with(self, e: Binary, left: object, right: object) -> None:
        """Python's arithmetic with text on one side of it."""
        if e.op == "*" and any(type(side) is int for side in (left, right)):
            return  # "0" * 3 is "000"
        self.text_as_number(e.left, left, right)
        self.text_as_number(e.right, right, left)
        if e.op == "+" and isinstance(left, str) != isinstance(right, str):
            raise PseudocodeRuntimeError(
                "text and a number cannot be added: use str(), or a comma in print"
            )

    def eval_compare(self, e: Compare) -> object:
        """True or false; or, where a link of it cannot be settled, those links together."""
        left_expr, left = e.first, self.eval(e.first)
        open_: object = True
        for op, right_expr in zip(e.ops, e.rest, strict=True):
            right = self.eval(right_expr)
            if self.settings.python and op in "<>≤≥":
                self.text_as_number(left_expr, left, right)
                self.text_as_number(right_expr, right, left)
            found = arith.compare(op, left, right)
            if found is False:
                return False
            if isinstance(found, Expression):
                open_ = found if open_ is True else found.algebra.combine("and", open_, found)
            left_expr, left = right_expr, right
        return open_

    def eval_logic(self, e: Binary) -> object:
        """`and` and `or`: the right side is worked out only when the left does not settle it."""
        left = self.eval(e.left)
        if not isinstance(left, Expression):
            left = arith.truthy(left)
            if (e.op == "and") != left:
                return left
        right = self.eval(e.right)
        if (algebra := algebra_of(left, right)) is not None:
            return algebra.combine(e.op, left, right)
        return arith.truthy(right)

    def eval_binary(self, e: Binary) -> object:
        op = e.op
        if op in ("and", "or"):
            return self.eval_logic(e)
        if op == "^" and isinstance(e.left, Name):
            parts = self.split_name(e.left.name)
            if parts is not None:  # `ax²` is a × x², the power binds to the last letter
                head = parts[0]
                for v in parts[1:-1]:
                    head = arith.mul(head, v)
                return arith.mul(head, arith.power(parts[-1], self.eval(e.right), self.settings))
        left = self.eval(e.left)
        right = self.eval(e.right)
        if self.settings.python:
            self.text_with(e, left, right)
        elif op == "*" and _groups_with_brackets(e):
            raise PseudocodeRuntimeError("[ ] makes a list: use ( ) to group")
        if (worked := _ARITHMETIC.get(op)) is not None:
            return worked(left, right)
        if op in ("/", "÷"):
            return arith.div(left, right, self.settings)
        if self.algebra is not None and isinstance(right, Fraction):
            return self.algebra.combine("^", left, right)  # 2^(1/2) is √2
        return arith.power(left, right, self.settings)

    def split_name(self, name: str) -> list[object] | None:
        """`ax` as a product of the variables a and x, when `ax` itself is not defined."""
        if not self.program.split_names:
            return None
        return self.product_parts(name)

    def product_parts(self, name: str) -> list[object] | None:
        if len(name) < 2 or self.scope.get(name) is not _MISSING:  # noqa: PLR2004
            return None
        values: list[object] = []
        for ch in name:
            v = self.scope.get(ch)
            if v is _MISSING or not arith.is_number(v):
                return None
            values.append(v)
        return values

    def eval_name(self, e: Name) -> object:
        name = e.name
        v = self.scope.get(name)
        if v is _MISSING and self.algebra is not None:
            held = self.algebra.value_of(name)
            v = _MISSING if held is None else held
        if v is _MISSING:
            v = self.special_name(name)
        if v is _MISSING:
            parts = self.split_name(name)
            if parts is not None:
                v = parts[0]
                for p in parts[1:]:
                    v = arith.mul(v, p)
        if v is _MISSING and self.algebra is not None:
            v = self.symbol(name)
        if v is _MISSING:
            raise self.undefined(name, e.line)
        if not _is_function(v):
            self.memo[id(e)] = v
        return v

    def symbol(self, name: str) -> object:
        """A name with no value, as the calculator has it: a letter to do algebra with."""
        assert self.algebra is not None
        if self.algebra.kind(name):
            raise PseudocodeRuntimeError(f"{name} is a function: write {name}(…)")
        if name not in self.symbols:
            self.symbols.append(name)
        return self.algebra.symbol(name)

    def calculators_name(self, name: str) -> object:
        """π, ⅇ and ∞ are exact on a calculator's page, and a plain `i` is a letter there."""
        assert self.algebra is not None
        if name in ("π", "pi"):
            return self.algebra.constant("π")
        if name == "ⅇ" or (name == "e" and self.settings.euler_e):
            return self.algebra.constant("ⅇ")
        return self.algebra.constant("∞") if name in ("∞", "inf") else _MISSING

    def special_name(self, name: str) -> object:  # noqa: PLR0911
        lowered = name.lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
        if self.algebra is not None:
            return BUILTINS.get(lowered) or self.calculators_name(name)
        if name in ("π", "pi"):
            return math.pi
        if name == "ⅇ" or (name == "e" and self.settings.euler_e):
            return math.e
        if name == "i":  # unassigned; `ⅈ` itself is a Constant
            return _IMAGINARY_UNIT
        if name in ("∞", "inf"):
            return math.inf
        builtin = BUILTINS.get(lowered)
        return builtin if builtin is not None else _MISSING

    def undefined(self, name: str, line: int) -> PseudocodeRuntimeError:
        if name.lower() == "getkey":
            return PseudocodeRuntimeError("getKey is only for a program in Noether", line)
        known = sorted(n for n in self.scope.names() if not n.startswith("_"))
        close = get_close_matches(name, known, n=1, cutoff=0.6)
        if not close:
            close = [n for n in known if n.lower() == name.lower()]
        hint = f", did you mean {close[0]}?" if close else ""
        if not self.program.split_names and self.product_parts(name) is not None:
            hint = f", did you mean {'*'.join(name)}? (write a product with * or a space)"
        return PseudocodeRuntimeError(f"{name} is not defined{hint}", line)

    # ------------------------------------------------------------------ calls

    def eval_call(self, e: Call) -> object:
        target = self.own_function(e.name) if e.builtin else self.scope.get(e.name)
        if target is _MISSING:
            found = self.calculators_call(e)
            if found is not _MISSING:
                return found
            target = self.own_function(e.name)
        if isinstance(target, UserFunc):
            return self.call_user(target, e)
        if isinstance(target, ExprFunc):
            return self.call_expr(target, [self.eval(a) for a in e.args], e.line)
        if isinstance(target, Builtin):
            return self.built_in_value(target, e)
        if isinstance(target, GivenFunc):
            return self.call_given(target, [self.eval(a) for a in e.args], e.line)
        # A defined number followed by brackets is a product: `x(a+b)`, `a(x)`.
        value = target if target is not _MISSING else self.special_name(e.name)
        if value is _MISSING:
            parts = self.split_name(e.name)
            if parts is not None:
                value = parts[0]
                for p in parts[1:]:
                    value = arith.mul(value, p)
        if value is _MISSING:
            raise self.undefined(e.name, e.line)
        if len(e.args) != 1:
            raise PseudocodeRuntimeError(f"{e.name} is not a function", e.line)
        return arith.mul(value, self.eval(e.args[0]))

    def own_function(self, name: str) -> object:
        """The language's function of this name, or `_MISSING`."""
        found = BUILTINS.get(name) or BUILTINS.get(name.lower())
        if found is None and self.program.python:
            found = _PYTHON_ONLY.get(name)
        return found or _MISSING

    def built_in_value(self, f: Builtin, e: Call) -> object:
        """After `pop(L)` and the like, the row of the line it is in shows the list's new value."""
        args = [self.eval(a) for a in e.args]
        first = e.args[0] if e.args else None
        if f.name not in list_functions.IN_PLACE:
            return self.call_builtin(f, args)
        self.in_place += 1
        if not (self.trace and isinstance(first, Name)):
            return self.call_builtin(f, args)
        before = _snapshot(args[0])
        value = self.call_builtin(f, args)
        self.altered.append(Change(first.name, before, args[0]))
        return value

    def call_expr(self, f: ExprFunc, args: list[object], line: int) -> object:
        if len(args) != len(f.params):
            raise PseudocodeRuntimeError(
                f"{f.name} takes {len(f.params)} argument(s), got {len(args)}", line
            )
        local = Scope(f.scope)
        local.vars.update(zip(f.params, args, strict=True))
        saved, self.scope = self.scope, local
        try:
            return self.eval(f.expr)
        finally:
            self.scope = saved

    def call_function(self, f: object, args: list[object], line: int) -> object:
        if isinstance(f, ExprFunc):
            return self.call_expr(f, args, line)
        if isinstance(f, Builtin):
            return self.call_builtin(f, args)
        if isinstance(f, GivenFunc):
            return self.call_given(f, args, line)
        raise PseudocodeRuntimeError("that is not a function", line)

    def call_given(self, f: GivenFunc, args: list[object], line: int) -> object:
        if len(args) != 1:
            raise PseudocodeRuntimeError(f"{f.name} takes 1 argument(s), got {len(args)}", line)
        if not isinstance(f.value, Expression):
            return f.value  # a constant
        return f.value.algebra.put(f.value.value, f.variable, args[0])

    def call_builtin(self, f: Builtin, args: list[object]) -> object:
        """One of the language's own functions. With algebra, `sqrt(2)` and `sin(x)` are the
        calculator's, which keeps them exact; a decimal is worked out here, as it always is."""
        if self.algebra is None:
            value = f.fn(self, args)
            decimal = self.settings.python and self.settings.number == "approx"
            if decimal and f.name == "sqrt" and isinstance(value, int):
                return float(value)  # Python's sqrt(9) is 3.0
            return value
        if f.name in ("radians", "degrees") or f.name in CONVERSIONS:
            return f.fn(self, args)
        algebraic = any(holds_expression(arg) for arg in args)
        if f.name == "complex" and len(args) == 2:  # noqa: PLR2004
            return arith.add(args[0], arith.mul(args[1], _IMAGINARY_UNIT))
        plain = args and all(isinstance(arg, float) for arg in args)
        if (algebraic and f.name not in _LISTS_ONLY) or (f.name in _EXACT and not plain):
            return self.algebra.call(f.name, args)
        return f.fn(self, args)

    def calculators_call(self, e: Call) -> object:
        """A call of the Problem's own function, of one of the calculator's commands, or of
        `cas("…")`, which the calculator reads; or `_MISSING` for the language's own. Python's
        `input()` is here too."""
        if self.program.python and e.name in ("input", "input_num"):
            return self.python_input(e)
        if self.algebra is None:
            return _MISSING
        kind = self.algebra.kind(e.name)
        ours = e.name in BUILTINS or e.name.lower() in BUILTINS
        if kind == "function" or (kind and not ours):
            return self.algebra.call(e.name, [self.eval(a) for a in e.args])
        if e.name != "cas" or ours:
            return _MISSING
        args = [self.eval(a) for a in e.args]
        if len(args) != 1 or not isinstance(args[0], str):
            raise PseudocodeRuntimeError('cas needs maths as text, as in cas("solve(x^2=4,x)")')
        names: dict[str, object] = {}
        scope: Scope | None = self.scope
        while scope is not None:
            names = {n: v for n, v in scope.vars.items() if not _is_function(v)} | names
            scope = scope.parent
        return self.algebra.read(args[0], names)

    def call_user(self, f: UserFunc, call: Call) -> object:
        local, shown = self.given_to(f, call)
        return self.run_function(f, local, shown, call.line)

    def given_to(self, f: UserFunc, call: Call) -> tuple[Scope, str]:
        """The inside of a call as it is written, and what it was given as a trace shows it."""
        if self.depth + 1 > self.settings.max_depth:
            raise RunLimitError(
                f"stopped: {f.name} called itself more than {self.settings.max_depth} deep "
                "(the recursion limit; change it in the settings)",
                call.line,
                "depth",
            )
        params, arg_exprs = f.params, call.args
        if len(arg_exprs) > len(params):
            raise PseudocodeRuntimeError(
                f"{f.name} takes {len(params)} argument(s), got {len(arg_exprs)}", call.line
            )
        caller = self.scope
        local = Scope(f.scope)
        variables = {p.sig[0] for p in params if p.sig}
        for idx, p in enumerate(params):
            arg = arg_exprs[idx] if idx < len(arg_exprs) else None
            if p.sig is not None and arg is not None:
                local.vars[p.name] = self.function_argument(p, arg, params, arg_exprs, call.line)
            elif p.name in variables and isinstance(arg, Name) and self.algebra is None:
                continue  # the variable of an expression-form function argument
            elif arg is not None:
                local.vars[p.name] = self.eval(arg)
            elif p.default is not None:
                self.scope = local
                try:
                    local.vars[p.name] = self.eval(p.default)
                finally:
                    self.scope = caller
            else:
                raise PseudocodeRuntimeError(f"{f.name} needs a value for {p.name}", call.line)
        return local, ", ".join(self.render(a) for a in arg_exprs)

    def run_function(self, f: UserFunc, local: Scope, shown: str, line: int) -> object:
        """A call in the middle of a calculation, which cannot wait."""
        pausing, self.pausing = self.pausing, False
        try:
            return finished(self.function_steps(f, local, shown, line))
        finally:
            self.pausing = pausing

    def function_steps(self, f: UserFunc, local: Scope, shown: str, line: int) -> Steps[object]:
        """The body of `f` run in `local`, which has its parameters; `shown` is what was given."""
        caller = self.scope
        self.user_calls += 1
        self.spent(line)
        bound = tuple(
            Change(name, None, value, existed=False)
            for name, value in local.vars.items()
            if not _is_function(value)
        )
        self.record(line, "call", changes=bound, calc=f"{f.name}({shown})", function=f.name)
        recorded = len(self.steps) - 1 if self.trace else -1
        self.depth += 1
        self.functions.append(f.name)
        saved_loops, self.loops = self.loops, []
        self.scope = local
        try:
            yield from self.block_steps(f.body)
            return None
        except _Return as r:
            if recorded >= 0 and r.value is not None:  # the call's row shows its value
                self.steps[recorded] = replace(self.steps[recorded], returned=self.tfmt(r.value))
            return r.value
        finally:
            self.scope = caller
            self.loops = saved_loops
            self.functions.pop()
            self.depth -= 1

    def function_argument(
        self, p: Param, arg: Expr, params: tuple[Param, ...], arg_exprs: tuple[Expr, ...], line: int
    ) -> object:
        """Bind a parameter written `f(x)`: a named function, or an expression in a variable."""
        assert p.sig is not None
        if isinstance(arg, Name):
            existing = self.scope.get(arg.name)
            if _is_function(existing):
                return existing
            if (
                existing is _MISSING
                and self.special_name(arg.name) is not _MISSING
                and _is_function(self.special_name(arg.name))
            ):
                return self.special_name(arg.name)
        var = p.sig[0]
        for j, other in enumerate(params):
            if other.name == var and j < len(arg_exprs):
                named = arg_exprs[j]
                if not isinstance(named, Name):
                    raise PseudocodeRuntimeError(
                        f"the variable for {p.name}({var}) must be a name, as in {var}", line
                    )
                var = named.name
        # with algebra another letter is a constant, as `a` is in a·x²
        stray = [] if self.algebra else sorted(n for n in self.free_names(arg) if n != var)
        if stray:
            raise PseudocodeRuntimeError(
                f"the expression for {p.name} uses {stray[0]} but its variable is {var}", line
            )
        return ExprFunc(p.name, (var,), arg, self.scope)

    def free_names(self, e: Expr) -> set[str]:
        """Names in `e` that are neither defined nor built in: the variables of an expression."""
        found: set[str] = set()

        def walk(node: Expr) -> None:
            match node:
                case Name():
                    n = node.name
                    known = (
                        self.scope.get(n) is not _MISSING or self.special_name(n) is not _MISSING
                    )
                    if not known and self.split_name(n) is None:
                        found.add(n)
                case Paren():
                    walk(node.inner)
                case Unary():
                    walk(node.operand)
                case Binary():
                    walk(node.left)
                    walk(node.right)
                case Compare():
                    walk(node.first)
                    for r in node.rest:
                        walk(r)
                case Call():
                    for a in node.args:
                        walk(a)
                case Index():
                    walk(node.target)
                    walk(node.index)
                case ListLit():
                    for a in node.items:
                        walk(a)

        walk(e)
        return found

    # ------------------------------------------------------------------ rendering with values

    def render_operand(self, e: Expr, op: str) -> str:
        """A complex value in brackets where the operator would split it: `(1+2ⅈ)^2`."""
        text = self.render(e)
        value = self.memo.get(id(e))
        split = isinstance(value, Expression) and not _ONE_PIECE.fullmatch(text)
        if (split or arith.is_complex(value)) and op not in ("+", "and", "or"):
            return f"({text})"
        return text

    def render(self, e: Expr) -> str:  # noqa: PLR0911, PLR0912
        """The expression with the values of its variables and calls substituted (trace cells)."""
        if not self.trace:
            return ""
        match e:
            case Num():
                return e.text.replace("-", "−")
            case Str():
                return f'"{e.value}"'
            case Constant():
                return e.name
            case Name():
                if id(e) in self.memo:
                    return self.tfmt(self.memo[id(e)])
                return e.name
            case Paren():
                return f"({self.render(e.inner)})"
            case Unary():
                inner = self.render(e.operand)
                if e.op in ("-", "not"):
                    inner = self.render_operand(e.operand, e.op)
                return {"-": f"−{inner}", "not": f"not {inner}", "abs": f"|{inner}|"}.get(
                    e.op, f"√({inner})"
                )
            case Binary():
                op = "×" if e.op == "*" else _MULTIPLY.get(e.op, e.op)
                left, right = (self.render_operand(x, e.op) for x in (e.left, e.right))
                if e.implicit and isinstance(e.left, Num) and right == "ⅈ":
                    op = ""  # 2ⅈ, as it is written
                return f"{left}{op}{right}"
            case Compare():
                text = self.render(e.first)
                for op, right in zip(e.ops, e.rest, strict=True):
                    text += f" {op} {self.render(right)}"
                return text
            case Call():
                if id(e) in self.memo and not _is_function(self.memo[id(e)]):
                    return self.tfmt(self.memo[id(e)])
                return f"{e.name}({', '.join(self.render(a) for a in e.args)})"
            case Index():
                if id(e) in self.memo:
                    return self.tfmt(self.memo[id(e)])
                return f"{self.render(e.target)}[{self.render(e.index)}]"
            case ListLit():
                return "[" + ", ".join(self.render(x) for x in e.items) + "]"
        return ""


# ---------------------------------------------------------------------------------------- built-ins


def _real(name: str, v: object) -> float:
    return float(arith.real_value(name, v))


def _number(name: str, v: object) -> arith.Number:
    if not arith.is_number(v):
        raise PseudocodeRuntimeError(f"{name} needs a number")
    return v


def _sqrt(it: Interpreter, args: list[object]) -> object:
    _arity("sqrt", args, 1)
    x = _number("sqrt", args[0])
    if isinstance(x, exact_complex.Gaussian):
        found = exact_complex.complex_root(x)
        return arith.norm(cmath.sqrt(complex(x))) if found is None else found
    if isinstance(x, complex):
        return arith.norm(cmath.sqrt(x))
    if x < 0:
        if it.settings.complex_domain:
            return arith.mul(_sqrt(it, [-x]), _IMAGINARY_UNIT)
        raise PseudocodeRuntimeError(
            f"sqrt of a negative number (Real domain{arith.CHOOSE_COMPLEX})"
        )
    if isinstance(x, int | Fraction):
        exact = exact_complex.root(x)
        if exact is not None:
            return exact
    return math.sqrt(x)


def _abs(_: Interpreter, args: list[object]) -> object:
    _arity("abs", args, 1)
    x = _number("abs", args[0])
    if isinstance(x, exact_complex.Gaussian):
        size = x.modulus_squared()
        exact = exact_complex.root(size)
        return math.sqrt(size) if exact is None else exact
    return arith.norm(abs(x))


def _exp(it: Interpreter, args: list[object]) -> object:
    _arity("exp", args, 1)
    x = _number("exp", args[0])
    try:
        if arith.is_complex(x):
            return arith.norm(cmath.exp(complex(x)))
        return math.exp(float(x))
    except OverflowError:
        raise PseudocodeRuntimeError("exp: the result is too large") from None


def _log(name: str, fn: Callable[[float], float]) -> Callable[[Interpreter, list[object]], object]:
    def run(it: Interpreter, args: list[object]) -> object:
        _arity(name, args, 1)
        x = _number(name, args[0])
        if arith.is_complex(x) or (x < 0 and it.settings.complex_domain):
            z = complex(x)
            return arith.norm(cmath.log10(z) if name == "log10" else cmath.log(z))
        if x <= 0:
            raise PseudocodeRuntimeError(f"{name} needs a positive number")
        return fn(float(x))

    return run


def _trig(name: str, fn: Callable[[float], float]) -> Callable[[Interpreter, list[object]], object]:
    def run(it: Interpreter, args: list[object]) -> object:
        _arity(name, args, 1)
        x = _real(name, args[0])
        return fn(math.radians(x) if it.settings.angle == "degree" else x)

    return run


def _inverse_trig(
    name: str, fn: Callable[[float], float]
) -> Callable[[Interpreter, list[object]], object]:
    def run(it: Interpreter, args: list[object]) -> object:
        _arity(name, args, 1)
        x = _real(name, args[0])
        if name != "atan" and not -1 <= x <= 1:
            raise PseudocodeRuntimeError(f"{name} needs a number from -1 to 1")
        result = fn(x)
        return math.degrees(result) if it.settings.angle == "degree" else result

    return run


def _angle(name: str) -> Callable[[Interpreter, list[object]], object]:
    """Python's `radians` and `degrees`. In Degree the functions of angles take and give degrees
    already, so there `sin(radians(30))` and `degrees(asin(x))` leave the angle as it is."""

    def run(it: Interpreter, args: list[object]) -> object:
        _arity(name, args, 1)
        x = args[0]
        if not isinstance(x, Expression):
            _real(name, x)
        if it.settings.angle == "degree":
            return x
        pi = math.pi if it.algebra is None else it.algebra.constant("π")
        if name == "radians":
            return arith.div(arith.mul(x, pi), 180, it.settings)
        return arith.div(arith.mul(x, 180), pi, it.settings)

    return run


def _floor_like(
    name: str, fn: Callable[[arith.Real], int]
) -> Callable[[Interpreter, list[object]], object]:
    def run(_: Interpreter, args: list[object]) -> object:
        _arity(name, args, 1)
        x = _number(name, args[0])
        if isinstance(x, int):
            return x
        return fn(arith.real_value(name, x))

    return run


def _round(_: Interpreter, args: list[object]) -> object:
    _arity("round", args, 1, 2)
    x = _number("round", args[0])
    digits = 0
    if len(args) == 2:  # noqa: PLR2004
        d = args[1]
        if not isinstance(d, int) or isinstance(d, bool):
            raise PseudocodeRuntimeError("round: the number of places must be a whole number")
        digits = d
    return arith.round_half_up(arith.real_value("round", x), digits)


def _groups_with_brackets(e: Binary) -> bool:
    """`[1+2] × 3`: the brackets of a textbook, not a list to repeat as `[0] × 3` is."""
    return any(
        isinstance(side, ListLit) and len(side.items) == 1 and isinstance(side.items[0], Binary)
        for side in (e.left, e.right)
    )


def _to_int(it: Interpreter, args: list[object]) -> object:
    """Python's `int()`: a number is cut off at the point, and text is a whole number."""
    _arity("int", args, 1)
    x = args[0]
    if isinstance(x, str):
        if not _INT.fullmatch(x.strip()):
            raise PseudocodeRuntimeError(f"int needs a whole number, not {x.strip() or 'nothing'}")
        return int(x)
    return int(x) if isinstance(x, bool) else math.trunc(arith.real_value("int", x))


def _to_float(it: Interpreter, args: list[object]) -> object:
    """Python's `float()`: always a decimal."""
    _arity("float", args, 1)
    x = args[0]
    if isinstance(x, str):
        said = x.strip().replace("ᴇ", "e")
        if not _DECIMAL.fullmatch(said):
            also = ": input_num() takes that" if infer_input(x, it.settings) != x else ""
            raise PseudocodeRuntimeError(f"float needs a number, not {said or 'nothing'}{also}")
        return float(said)
    return float(x) if isinstance(x, bool) else float(arith.real_value("float", x))


def _to_str(it: Interpreter, args: list[object]) -> object:
    _arity("str", args, 1)
    if _is_function(args[0]) or args[0] is None:
        raise PseudocodeRuntimeError("str needs a value")
    return it.fmt(args[0])


def _items(name: str, args: list[object]) -> list[object]:
    first = args[0] if len(args) == 1 else None
    items = list(first) if isinstance(first, list) else list(args)
    if not items:
        raise PseudocodeRuntimeError(f"{name} needs at least one value")
    return items


def _min(_: Interpreter, args: list[object]) -> object:
    items = _items("min", args)
    best = items[0]
    for v in items[1:]:
        if arith.compare("<", v, best) is True:
            best = v
    return best


def _max(_: Interpreter, args: list[object]) -> object:
    items = _items("max", args)
    best = items[0]
    for v in items[1:]:
        if arith.compare(">", v, best) is True:
            best = v
    return best


def _sum(_: Interpreter, args: list[object]) -> object:
    _arity("sum", args, 1)
    if not isinstance(args[0], list):
        raise PseudocodeRuntimeError("sum needs a list")
    total: object = 0
    for v in args[0]:
        total = arith.add(total, v)
    return total


def _len(_: Interpreter, args: list[object]) -> object:
    _arity("len", args, 1)
    if not isinstance(args[0], list | str):
        raise PseudocodeRuntimeError("len needs a list or text")
    return len(args[0])


def _rand(it: Interpreter, args: list[object]) -> object:
    _arity("rand", args, 0)
    return it.rng.random()


def _randint(it: Interpreter, args: list[object]) -> object:
    _arity("randint", args, 2)
    lo, hi = args
    if not (isinstance(lo, int) and isinstance(hi, int)) or hi < lo:
        raise PseudocodeRuntimeError("randint needs whole numbers a ≤ b")
    return it.rng.randint(lo, hi)


def _seed(it: Interpreter, args: list[object]) -> object:
    _arity("seed", args, 1)
    it.rng.seed(args[0] if isinstance(args[0], int) else None)
    return None


def _complex(_: Interpreter, args: list[object]) -> object:
    _arity("complex", args, 2)
    re_part, im_part = (arith.real_value("complex", x) for x in args)
    if isinstance(re_part, float) or isinstance(im_part, float):
        return arith.norm(complex(re_part, im_part))
    return exact_complex.made(re_part, im_part)


def _re(_: Interpreter, args: list[object]) -> object:
    _arity("re", args, 1)
    x = _number("re", args[0])
    return x.re if isinstance(x, exact_complex.Gaussian) else x.real


def _im(_: Interpreter, args: list[object]) -> object:
    _arity("im", args, 1)
    x = _number("im", args[0])
    return x.im if isinstance(x, exact_complex.Gaussian) else x.imag


def _conj(_: Interpreter, args: list[object]) -> object:
    _arity("conj", args, 1)
    return _number("conj", args[0]).conjugate()


def _arg(it: Interpreter, args: list[object]) -> object:
    _arity("arg", args, 1)
    x = _number("arg", args[0])
    if x == 0:
        raise PseudocodeRuntimeError("arg of 0 is not defined")
    angle = cmath.phase(complex(x))
    return math.degrees(angle) if it.settings.angle == "degree" else angle


def _builtins() -> dict[str, Builtin]:
    table: dict[str, Callable[[Interpreter, list[object]], object]] = {
        "sqrt": _sqrt, "√": _sqrt, "abs": _abs, "exp": _exp,
        "loge": _log("loge", math.log), "ln": _log("ln", math.log),
        "log10": _log("log10", math.log10),
        "sin": _trig("sin", math.sin), "cos": _trig("cos", math.cos), "tan": _trig("tan", math.tan),
        "asin": _inverse_trig("asin", math.asin), "acos": _inverse_trig("acos", math.acos),
        "atan": _inverse_trig("atan", math.atan),
        "radians": _angle("radians"), "degrees": _angle("degrees"),
        "floor": _floor_like("floor", math.floor), "ceil": _floor_like("ceil", math.ceil),
        "round": _round, "min": _min, "max": _max, "sum": _sum, "len": _len,
        "rand": _rand, "randint": _randint, "randominteger": _randint, "seed": _seed,
        "int": _to_int, "float": _to_float, "str": _to_str,
        "complex": _complex, "re": _re, "im": _im, "conj": _conj, "arg": _arg,
        **list_functions.FUNCTIONS,
    }  # fmt: skip
    return {name: Builtin(name, fn) for name, fn in table.items()}


CONVERSIONS = frozenset({"int", "float", "str"})  # the program's own, on a calculator too
BUILTINS: dict[str, Builtin] = _builtins()
_PYTHON_ONLY = {name: Builtin(name, fn) for name, fn in list_functions.PYTHON_ONLY.items()}
# Exact on a calculator's page unless given a decimal
_EXACT = frozenset(BUILTINS) - {
    *("round", "min", "max", "sum", "len", "rand", "randint", "randominteger", "seed", "complex"),
    *CONVERSIONS,
    *(list_functions.FUNCTIONS.keys() - {"gcd"}),  # a calculator has a gcd, of lists too
}
_LISTS_ONLY = frozenset(
    {
        *("len", "rand", "randint", "randominteger", "seed"),
        *(list_functions.FUNCTIONS.keys() - {"gcd"}),
        *list_functions.PYTHON_ONLY,
    }
)


def is_library(program: Program) -> bool:
    """Whether a program only defines functions, and constants for them: there is nothing to run.
    `y = f(0)` is work, not a constant, where `f` is one of its functions."""
    body = program.body
    named = {stmt.name for stmt in body if isinstance(stmt, Define | FuncAssign)}
    return bool(named) and all(
        isinstance(stmt, Define | FuncAssign)
        or (isinstance(stmt, Assign) and not _calls(stmt.value, named))
        or (isinstance(stmt, AssignAll) and not _calls(stmt.values, named))
        for stmt in body
    )


def _calls(part: object, named: set[str]) -> bool:
    """Whether an expression calls any of the functions `named`."""
    if isinstance(part, Call) and part.name in named and not part.builtin:
        return True
    if isinstance(part, tuple | list):
        return any(_calls(each, named) for each in part)
    return is_dataclass(part) and any(_calls(getattr(part, f.name), named) for f in fields(part))
