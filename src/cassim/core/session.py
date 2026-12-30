"""The engine's public API: one calculator session, as specified in docs/testing/TESTING.md."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict, replace
from time import monotonic

from cassim.core import ast, errors
from cassim.core.assistant import Assistant as StepAtATime
from cassim.core.catalog.conversions import as_set
from cassim.core.catalog.random_numbers import random_state, restore_random
from cassim.core.compat import sympy_adapter as cas
from cassim.core.compat.sympy_adapter import Raw
from cassim.core.dialect import Dialect, default_dialect
from cassim.core.errors import TIError
from cassim.core.evaluator import Evaluator
from cassim.core.live import Live, Signal, Steps, finished
from cassim.core.parser import parse_expression
from cassim.core.programs import MOST_TESTS, MOST_WAYS, Dialogue, Held, NeedAnswer, Undecided
from cassim.core.results import NOT_RUN, Kept, Result, VariableInfo
from cassim.core.scope import Function, Scope, definition
from cassim.core.settings import (
    Ascii,
    Assistant,
    Calc,
    Case,
    Logic,
    Settings,
    updated,
    variable_key,
)
from cassim.core.tracing import Recorder
from cassim.core.valueops import map_value, parts_of, raw_of
from cassim.core.values import (
    Bool,
    Expr,
    ListValue,
    MatrixValue,
    Shown,
    Str,
    Unevaluated,
    Value,
    Void,
)

__all__ = ["NOT_RUN", "Result", "Session", "VariableInfo"]  # the two rows are defined in `results`


# Statements Assistant mode leaves as they are: a definition, a command, or part of a program
_NOT_SHOWN = (
    ast.Define | ast.Command | ast.Program | ast.If | ast.For | ast.Repeat | ast.Try
    | ast.Switch | ast.Return | ast.Jump | ast.Store | ast.Assign
)  # fmt: skip


class Session:
    """One Problem's calculations, read and written in `dialect` (the Nspire's unless named)."""

    def __init__(self, settings: Settings | None = None, *, dialect: Dialect | None = None) -> None:
        self.dialect = dialect = dialect if dialect is not None else default_dialect()
        self._settings = settings if settings is not None else dialect.default_settings()
        self._ans: Value | None = None
        self._ans_shown: ast.Expr | None = None  # as Assistant mode showed it
        self.scope = Scope()
        # The Problem's last `c` and `n` numbers (emulator run 6, R6-B3)
        self._arbitrary = cas.ArbitraryConstants()

    @property
    def settings(self) -> Settings:
        return self._settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        if settings.case is Case.INSENSITIVE and self._settings.case is Case.SENSITIVE:
            self.scope.fold_names()
        self._settings = settings

    def eval(
        self,
        line: str,
        *,
        approximate: bool = False,
        answers: Sequence[str | None] | None = None,
        traced: bool = False,
    ) -> Result:
        """Evaluate one entry line. TI errors come back in `Result.error`.

        `approximate=True` is Ctrl+Enter on the handheld: the same as wrapping the entry in
        `approx(...)`, whatever the Calculation Mode is. On an empty line it gives the previous
        result (`Ans`) as a decimal, and does nothing if there is no previous result.

        `answers` are for the dialogs a program opens (`Request`), None for one cancelled. When
        they run out the entry has done nothing, and `Result.asks` is the next question: call
        again with its answer added. Without `answers` at all, a program cannot ask.

        `traced` also records each statement of the functions and programs run (`Result.trace`).
        """
        recorder = Recorder() if traced else None
        dialogue, start = Dialogue(answers, runs=True, recorder=recorder), self.scope.revision
        before, random, setup = self.scope.snapshot(), random_state(), self._settings
        try:
            done = self._evaluate(line, approximate=approximate, remember=True, dialogue=dialogue)
        except NeedAnswer as asked:
            self._settings = setup
            self.scope.restore(before)
            restore_random(random)
            return Result("", "", None, None, asks=asked.question)
        if recorder is not None:
            done = replace(done, trace=recorder.trace())
        done = replace(done, setup=self._setup_since(setup))
        return replace(done, ran=self._changes(start)) if dialogue.ran else done

    def _setup_since(self, before: Settings) -> tuple[tuple[str, str], ...]:
        """For `Result.setup`."""
        if self._settings is before:
            return ()
        then, now = asdict(before), asdict(self._settings)
        return tuple((name, str(now[name])) for name in now if now[name] != then[name])

    def live(
        self, line: str, live: Live, *, approximate: bool = False, traced: bool = False
    ) -> Steps[Result]:
        """`eval`, while the person watches: it pauses for keys, answers and times, and to let
        what has been shown be seen (`core.live`). `Interrupted` thrown in at a pause stops it,
        and what it had done by then stays done, as on the calculator."""
        recorder = Recorder() if traced else None
        dialogue, start = Dialogue(runs=True, recorder=recorder, live=live), self.scope.revision
        setup = self._settings
        done = yield from self._evaluating(
            line, approximate=approximate, remember=True, dialogue=dialogue
        )
        if recorder is not None:
            done = replace(done, trace=recorder.trace())
        done = replace(done, setup=self._setup_since(setup))
        return replace(done, ran=self._changes(start)) if dialogue.ran else done

    def _changes(self, start: int) -> tuple[tuple[str, str], ...]:
        """What has changed since the scope's revision `start`, for `Result.ran`."""
        names = self.scope.changed_since(start)
        whole = replace(self.settings, digits="float14")
        found = dict.fromkeys(names, "")
        for row in self.rows(names):
            item = self.scope.get(row.name)
            if isinstance(item, Function):
                found[row.name] = row.source
            elif item is not None:
                found[row.name] = self.dialect.text(item, whole)
        return tuple(sorted(found.items()))

    def reopen(self, line: str, *, approximate: bool = False, kept: Kept | None = None) -> Result:
        """An entry of a file that is being opened. It is worked out again, unless it runs a
        program: that is never done unasked (NFR-SEC-002). What the program had left is `kept`
        with the entry; without that, the answer says that it has not been run."""
        if kept is not None:
            for name, source in kept.changes:
                self._put_back(name, source)
            if kept.error is None and kept.text.casefold() != "done":
                ans = self._evaluate(kept.full, approximate=False, remember=False)
                if ans.value is not None and not isinstance(ans.value, Void):
                    self._ans, self._ans_shown = parts_of(ans.value), None
            text, full, error = kept.text, kept.full, kept.error
            return Result(text, "", None, error, full, printed=kept.printed, ran=kept.changes)
        before, random = self.scope.snapshot(), random_state()
        try:
            opening = Dialogue(opening=True)
            return self._evaluate(line, approximate=approximate, remember=True, dialogue=opening)
        except Held:
            self.scope.restore(before)
            restore_random(random)
            return Result(NOT_RUN, "", None, None, NOT_RUN, ran=())

    def _put_back(self, name: str, source: str) -> None:
        """Give a variable the definition a program had left it with."""
        scope = self.scope
        if name in scope.locked or name in scope.lists or name in scope.read_only:
            return
        if not source:
            scope.delete(name)
            return
        if source.startswith((f"{name}(", "Define ")) and "=" in source:
            self._evaluate(source, approximate=False, remember=False)
            return
        # Auto: Exact would make a fraction of a decimal
        settings, self.settings = self.settings, replace(self.settings, calc=Calc.AUTO)
        value = self._evaluate(source, approximate=False, remember=False).value
        self.settings = settings
        if value is not None and not isinstance(value, Void):
            scope.define(name, parts_of(value))

    def preview(
        self,
        line: str,
        *,
        approximate: bool = False,
        based: bool = False,
        changes: dict[str, str] | None = None,
        seconds: float | None = None,
    ) -> Result:
        """Evaluate a line without changing Ans: graph compilation, Calculate on a graph's text,
        a Notes page's Math Box. `approximate` works it out as ctrl+Enter does; `based`
        shows whole numbers in the document's Base, for a result that is read by a person.
        `changes` are settings for this line alone (a Math Box's own Angle). A program in it
        is stopped after `seconds`."""
        kept = self._settings
        if changes:
            self._settings = updated(kept, changes)
        try:
            return self._evaluate(
                line,
                approximate=approximate,
                remember=False,
                based=based,
                dialogue=None if seconds is None else Dialogue(until=monotonic() + seconds),
            )
        finally:
            self._settings = kept

    def each_way(self, line: str) -> Result:
        """`preview`, for a graph: a `Func` that tests a variable with no value (`If x<0`) is
        worked out once for each way the test can go, and the answer is the pieces together. A
        way with no Return is undefined. One that ends in another error (its loop needs x's
        value) is the answer, as the pieces without it would be a wrong graph."""
        errors_met: list[Result] = []
        ways = 0

        def worked(choices: dict[Raw, bool]) -> Raw:
            nonlocal ways
            ways += 1
            if ways > MOST_WAYS or len(choices) > MOST_TESTS:
                raise TIError(errors.UNDECIDED_TEST)
            try:
                taken = Dialogue(choices=choices)
                found = self._evaluate(line, approximate=False, remember=False, dialogue=taken)
            except Undecided as test:
                holds = worked({**choices, test.condition: True})
                return cas.when(test.condition, holds, worked({**choices, test.condition: False}))
            if isinstance(found.value, Expr):
                return found.value.raw
            errors_met.append(found)
            return cas.undef()

        try:
            raw = worked({})
        except TIError as error:
            message = error.message_in(self.dialect)
            return Result(message, "", None, message)
        no_return = self.dialect.error_message(errors.NO_VALUE_RETURNED)
        for met in errors_met:
            if met.error not in (None, no_return) or cas.is_undefined(raw):
                return met
        return Result("", "", Expr(raw), None)

    def _evaluate(
        self,
        line: str,
        *,
        approximate: bool,
        remember: bool,
        based: bool = True,
        dialogue: Dialogue | None = None,
    ) -> Result:
        return finished(
            self._evaluating(
                line, approximate=approximate, remember=remember, based=based, dialogue=dialogue
            )
        )

    def _worked(self, evaluator: Evaluator, tree: ast.Line) -> Steps[Value | None]:
        """The entry's value. The settings a program changes may be the document's from then on,
        after an error or a Stop too."""
        try:
            return (yield from evaluator.steps(tree))
        finally:
            if self.dialect.syntax.form.setup_stays:
                self._settings = evaluator.settings

    def _evaluating(
        self,
        line: str,
        *,
        approximate: bool,
        remember: bool,
        based: bool = True,
        dialogue: Dialogue | None = None,
    ) -> Steps[Result]:
        if approximate and not line.strip():
            if self._ans is None:
                return Result("", "", None, None)
            line = "ans"
        fresh = self.dialect.syntax.constants_restart  # the ClassPad (check 2, H4a, H4e)
        counters = cas.ArbitraryConstants() if fresh else replace(self._arbitrary)
        unread = True
        dialogue = Dialogue() if dialogue is None else dialogue
        try:
            tree: ast.Line = self.dialect.parse(line, self._letter_functions())
            _refuse_assigned_programs(tree, dialogue)
            unread = False
            evaluator = Evaluator(
                self.settings,
                self._ans,
                self.scope,
                dialect=self.dialect,
                dialogue=dialogue,
            )
            with cas.arbitrary_constants(counters):
                value = yield from self._worked(evaluator, tree)
            if value is None:
                return Result("", "", None, None)
            if approximate:
                value = _approximated(value, self.settings)
            dialect = self.dialect
            shown = self._assisted(tree, value) if remember and not approximate else None
            result = value  # Ans keeps the value itself, whatever format or base shows it
            value = _as_shown(as_set(evaluator, tree, value, based=based), shown)
            text = dialect.text(value, self.settings)
            if self.settings.ascii is Ascii.ON:
                text = dialect.ascii(text)
            latex = dialect.latex(
                value, self.settings, logic_symbols=self.settings.logic is Logic.SYMBOLS
            )
            full = text
            if self.settings.digits != "float14":
                full = dialect.text(value, replace(self.settings, digits="float14"))
                full = dialect.ascii(full) if self.settings.ascii is Ascii.ON else full
        except TIError as error:
            message = error.message_in(self.dialect)  # in this session's dialect's words
            unread = unread or error.code == errors.TOO_FEW_ARGUMENTS  # `sin()`
            hint, shown = error.hint, tuple(dialogue.printed)
            return Result(message, "", None, message, hint=hint, unread=unread, printed=shown)
        except Signal:
            raise
        except RecursionError:
            # A result with thousands of terms nests deeper than Python's stack allows.
            message = TIError(errors.MEMORY).message_in(self.dialect)
            return Result(message, "", None, message)
        except Exception as error:  # a bug, perhaps in formatting: shown, not raised
            message = errors.internal(error).message_in(self.dialect)
            return Result(message, "", None, message)
        value = result
        if remember and not isinstance(value, Void):
            self._ans, self._ans_shown = parts_of(value), shown
        if remember:
            # Only the constants the answer shows are used up, not those of a discarded attempt,
            # and those an answer holds without showing them (emulator run 8, R8-A6).
            used = _arbitrary_numbers(value)
            self._arbitrary = cas.ArbitraryConstants(
                max(self._arbitrary.c, used.c), max(self._arbitrary.n, used.n, counters.held)
            )
        warnings = tuple(evaluator.warnings)
        return Result(text, latex, value, None, full, warnings, printed=tuple(dialogue.printed))

    def _assisted(self, tree: ast.Line, value: Value) -> ast.Expr | None:
        """What Assistant mode shows for an entry (`core.assistant`): its last statement, or the
        value stored. None where the answer is shown as usual: another mode, a definition, a
        command with no answer, or one with a part that does not read back."""
        if self.settings.assistant is Assistant.OFF:
            return None
        last = tree.statements[-1]
        if isinstance(last, ast.Store | ast.Assign):
            last = last.value
        if isinstance(value, Void) or isinstance(last, _NOT_SHOWN | ast.Code):
            return None
        # A stored value goes in only with `replace` (check 7, BK5), but a command needs a list or
        # a matrix itself: `mean(list1)`
        functions = Scope()
        for name in self.scope.names():
            item = self.scope.get(name)
            if isinstance(item, Function | ListValue | MatrixValue | Str):
                functions.define(name, item)

        def worked(node: ast.Expr) -> ast.Expr:
            evaluator = Evaluator(
                self.settings, self._ans, functions, dialect=self.dialect, dialogue=Dialogue()
            )
            with cas.arbitrary_constants(cas.ArbitraryConstants()):
                return self._tree(evaluator.evaluated(node))

        def stored(name: str) -> ast.Expr | None:
            item = self.scope.get(variable_key(self.settings, name))
            return None if item is None or isinstance(item, Function) else self._tree(item)

        def negative(node: ast.Expr) -> bool:
            evaluator = Evaluator(
                self.settings, self._ans, self.scope, dialect=self.dialect, dialogue=Dialogue()
            )
            found = evaluator.evaluated(node)
            size = cas.real_float(found.raw) if isinstance(found, Expr) else None
            return size is not None and size < 0

        def name_of(name: str) -> str:
            entry = self.dialect.catalog.lookup(name)
            return "" if entry is None else entry.name

        try:
            ans = self._ans_shown
            if ans is None and self._ans is not None:
                ans = self._tree(self._ans)
            return StepAtATime(name_of, worked, stored, negative, ans).shown(last)
        except TIError:  # the entry has its answer, so that is what is shown: `identity(n)`
            return None

    def _tree(self, value: Value) -> ast.Expr:
        """A value as a syntax tree: its text, read again."""
        return parse_expression(self.dialect.text(value, self.settings), self.dialect.syntax)

    def set_ans(self, line: str | None) -> None:
        """Make `Ans` the value of `line`, the last result left in the history after an undo or a
        delete (emulator check 3, H5 g). None clears it. A line that fails changes nothing."""
        if line is None:
            self._ans = self._ans_shown = None
        elif line.strip():
            self._evaluate(line, approximate=False, remember=True)  # and runs no program

    def is_function(self, name: str) -> bool:
        """Whether `name` is a built-in command or a user function defined in this Problem."""
        return self.dialect.catalog.is_builtin(name.casefold()) or isinstance(
            self.scope.get(variable_key(self.settings, name)), Function
        )

    def _letter_functions(self) -> list[str]:
        """The stored functions among the letters whose brackets would otherwise multiply."""
        letters = self.dialect.syntax.product_letters
        return [name for name in letters if isinstance(self.scope.get(name), Function)]

    def is_defined(self, name: str) -> bool:
        """Whether the Problem gives `name` a value or a function (it is then drawn bold)."""
        return self.scope.get(variable_key(self.settings, name)) is not None

    def variables(self) -> list[VariableInfo]:
        """The Problem's variables and user functions, sorted by name (the variable list)."""
        return self.rows(self.scope.names())

    def rows(self, names: Iterable[str]) -> list[VariableInfo]:
        """The variable-list rows of `names` (already folded), sorted; names not defined are left
        out. Only these are formatted, which is most of the cost (decision 0031, spike B)."""
        rows: list[VariableInfo] = []
        text, latex = self.dialect.text, self.dialect.latex
        for name in sorted(names):
            item = self.scope.get(name)
            locked = name in self.scope.locked
            if isinstance(item, Function):
                head = f"{name}({','.join(item.params)})"
                rows.append(
                    VariableInfo(
                        name,
                        head,
                        rf"\mathbf{{{name}}}({','.join(item.params)})",
                        True,
                        source=definition(name, item),
                        locked=locked,
                    )
                )
            elif item is not None:
                items = None
                if isinstance(item, ListValue):
                    items = tuple(text(value, self.settings) for value in item.items)
                elif isinstance(item, MatrixValue):
                    if len(item.rows) == 1:
                        items = tuple(text(cell, self.settings) for cell in item.rows[0])
                    else:
                        items = tuple(
                            text(row[0], self.settings)
                            if len(row) == 1
                            else text(MatrixValue((row,)), self.settings)
                            for row in item.rows
                        )
                rows.append(
                    VariableInfo(
                        name,
                        text(item, self.settings),
                        latex(item, self.settings),
                        False,
                        items,
                        f"{name}:={text(item, replace(self.settings, digits='float14'))}",
                        locked,
                    )
                )
        return rows

    def revision_of(self, name: str) -> int:
        """When the variable `name` last changed (FR-DOC-008); 0 if it never has."""
        return self.scope.revision_of(variable_key(self.settings, name))

    def store_numbers(self, numbers: dict[str, float]) -> None:
        """Set variables to numbers from outside the entry line, as a dialog does (`tvm.n`).
        Whole numbers are stored as integers, the rest as decimals; a locked one is left."""
        for name, number in numbers.items():
            if variable_key(self.settings, name) in self.scope.locked:
                continue
            raw = cas.integer(int(number)) if number.is_integer() else cas.from_float(number)
            self.scope.define(variable_key(self.settings, name), Expr(raw))

    def new_problem(self) -> None:
        self._ans = self._ans_shown = None
        self.scope.clear()
        self._arbitrary = cas.ArbitraryConstants()

    def set(self, **changes: str) -> None:
        self.settings = updated(self.settings, changes)


def _refuse_assigned_programs(tree: ast.Line, dialogue: Dialogue) -> None:
    """`g(x):=Func…EndFunc` is a syntax error on the device, which takes only `Define g(x)=…`
    (emulator run 14, CC0). An entry of a file that was saved with one is still read."""
    for statement in tree.statements if dialogue.runs else ():
        if isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Program):
            hint = f"use Define {statement.target}=… for a function or program with its own lines"
            raise TIError(errors.SYNTAX, hint=hint)


def _as_shown(value: Value, shown: ast.Expr | None) -> Value:
    """`value`, printed as Assistant mode shows it."""
    if shown is None:
        return value
    return Shown(value.value if isinstance(value, Shown) else value, str(shown))


def _arbitrary_numbers(value: Value) -> cas.ArbitraryConstants:
    """The highest `c` and `n` numbers anywhere in a value."""
    if isinstance(value, Shown):
        return _arbitrary_numbers(value.value)
    if isinstance(value, Expr):
        return cas.arbitrary_numbers(value.raw)
    parts: list[Value] = []
    if isinstance(value, ListValue):
        parts = list(value.items)
    elif isinstance(value, MatrixValue):
        parts = [cell for row in value.rows for cell in row]
    found = cas.ArbitraryConstants()
    for part in parts:
        used = _arbitrary_numbers(part)
        found = cas.ArbitraryConstants(max(found.c, used.c), max(found.n, used.n))
    return found


def _approximated(value: Value, settings: Settings) -> Value:
    """The decimal form of a result; text, truth values and `Done` are left as they are."""
    if isinstance(value, Void | Str | Bool | Unevaluated):
        return value
    if isinstance(value, Shown) and value.decimal is not None:
        return Shown(_approximated(value.value, settings), *value.decimal)
    decimal = replace(settings, calc=Calc.APPROXIMATE)

    def one(item: Value) -> Value:
        if isinstance(item, Shown) and item.decimal is not None:
            return _approximated(item, settings)
        return Expr(cas.finish(raw_of(item), decimal))

    return map_value(one, value)


def same_value(left: Value, right: Value, tolerance: float | None = None) -> bool:
    """Decide whether two values are mathematically equal, element by element."""
    left = left.value if isinstance(left, Shown) else left
    right = right.value if isinstance(right, Shown) else right
    if isinstance(left, Expr) and isinstance(right, Expr):
        return cas.equal(left.raw, right.raw, tolerance)
    if isinstance(left, ListValue) and isinstance(right, ListValue):
        pairs = zip(left.items, right.items, strict=False)
        return len(left.items) == len(right.items) and all(
            same_value(a, b, tolerance) for a, b in pairs
        )
    if isinstance(left, MatrixValue) and isinstance(right, MatrixValue):
        return same_value(
            ListValue(tuple(ListValue(row) for row in left.rows)),
            ListValue(tuple(ListValue(row) for row in right.rows)),
            tolerance,
        )
    return left == right
