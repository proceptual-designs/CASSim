"""Running TI-Basic: the statements of `Func…EndFunc` and `Prgm…EndPrgm` (FR-PROG-001, SDD-09).

The parser gives a program as a tree (`ast.Program`), and `Runner` walks it: each expression in
it is worked out by the evaluator that called it, so a program can do what an entry can. Python's
`exec` and `eval` are never used. The walk is made of generators, so that a live run can pause
between statements (`core.live`). A block ends early by returning a `Left`, which the blocks round
it pass on until one of them knows what to do with it: a loop takes `Exit` and `Cycle`, and the
program takes `Return` and `Stop`.

A function has its parameters and its `Local` variables and can read the Problem's, but not
change them; a program can. `activation` is what one call has of its own.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from time import monotonic
from typing import TYPE_CHECKING, cast

from cassim.core import ast, errors, tracing
from cassim.core.catalog.conversions import as_set
from cassim.core.catalog.random_numbers import random_state, restore_random
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.live import Live, Needs, Pause, Signal, Steps, finished
from cassim.core.parser import parse
from cassim.core.results import Question
from cassim.core.scope import Function
from cassim.core.tracing import Recorder, equation
from cassim.core.valueops import raw_of
from cassim.core.values import Bool, Expr, ListValue, MatrixValue, Str, Value, Void

if TYPE_CHECKING:
    from cassim.core.compat.sympy_adapter import Raw
    from cassim.core.evaluator import Evaluator

# Statements one entry may run, so that a loop with no end stops on the desktop too, where there
# is no worker to end (in the browser, On or Esc ends the engine's worker: FR-EVAL-006)
MOST_STEPS = 100_000
ERROR_VARIABLE = "errcode"
# The ways through its tests that a graphed function may have: each is a run of its own
MOST_WAYS = 200
# and the tests on one of them: with more it is a loop, whose test has no end of ways to go
MOST_TESTS = 12


@dataclass
class Activation:
    """One call's own variables. `names` is also the evaluator's frame for the call."""

    names: dict[str, Value]
    is_function: bool
    unset: set[str] = field(default_factory=set)  # `Local a` before a has a value
    functions: dict[str, Function] = field(default_factory=dict)
    name: str = ""  # what was called

    def owns(self, name: str) -> bool:
        return name in self.names or name in self.unset or name in self.functions

    def put(self, name: str, value: Value) -> None:
        self.unset.discard(name)
        self.functions.pop(name, None)
        self.names[name] = value

    def forget(self, name: str) -> None:
        self.names.pop(name, None)
        self.functions.pop(name, None)
        self.unset.add(name)


@dataclass(frozen=True, slots=True)
class Left:
    """A block ended before its last statement: by which word, with a value or a label."""

    word: str
    value: Value | None = None
    label: str = ""


# Statements that are not an expression to show with its variables' values
_NO_WORKING = (
    ast.Program
    | ast.Code
    | ast.Command
    | ast.Jump
    | ast.Define
    | ast.If
    | ast.For
    | ast.Repeat
    | ast.Switch
    | ast.Try
)
# What a traced statement is called. The blocks have none: their tests and passes are the steps
_KINDS: dict[type, str] = {
    ast.Assign: "set",
    ast.Store: "set",
    ast.Define: "set",
    ast.Return: "return",
    ast.If: "",
    ast.For: "",
    ast.Repeat: "",
    ast.Switch: "",
    ast.Try: "",
}


class Runner:
    """Runs one call of a function or program."""

    def __init__(
        self, evaluator: Evaluator, activation: Activation, *, inside: bool = False
    ) -> None:
        """`inside`: it is part of an expression, so the statement it is in runs as one."""
        self._evaluator = evaluator
        self._activation = activation
        self._last: Value | None = None  # the last value worked out: what a Func gives
        self._given: Value | None = None  # what a program's `Return a` has set
        self._loops = self._switches = 0
        self._form = evaluator.syntax.form
        self._recorder = evaluator.dialogue.recorder
        # A function is part of the statement that calls it, so only a program pauses
        alone = not activation.is_function and not inside
        self._live = evaluator.dialogue.live if alone else None
        self._caught: list[TIError] = []  # the errors of the Try blocks being handled

    def run(self, program: ast.Program) -> Value:
        """A function's call, or a program's that is not live."""
        return finished(self.steps(program))

    def steps(self, program: ast.Program) -> Steps[Value]:
        recorder = self._recorder
        if recorder is None:
            return (yield from self._run(program))
        text = self._evaluator.text
        given = [(name, text(value)) for name, value in self._activation.names.items()]
        recorder.enter(self._activation.name, given, program)
        returned = ""
        try:
            value = yield from self._run(program)
            returned = "" if isinstance(value, Void) else text(value)
        finally:
            recorder.leave(returned)
        return value

    def _run(self, program: ast.Program) -> Steps[Value]:
        left = yield from self._block(program.body)
        if left is not None and left.word == "Goto":
            raise TIError(errors.LABEL_NOT_FOUND, hint=f"Lbl {left.label}")
        recorder = self._recorder if left is None else None  # it ran on to its last line
        if not self._activation.is_function:
            if recorder is not None:
                recorder.ended("the program ends")
            return Void() if self._given is None else self._given
        value = left.value if left is not None else self._last
        if value is None or isinstance(value, Void):
            raise TIError(errors.NO_VALUE_RETURNED)
        if recorder is not None:
            recorder.ended(f"the function gives {self._evaluator.text(value)}")
        return value

    def _worked[T](self, work: Callable[[], T]) -> Steps[T]:
        """A part of a statement; in a live run it may wait for a key or an answer."""
        if self._live is None:
            return work()
        return (yield from self._evaluator.dialogue.worked(work))

    def _block(self, body: Sequence[ast.Step]) -> Steps[Left | None]:
        at = 0
        while at < len(body):
            left = yield from self._statement(body[at])
            at += 1
            if left is None:
                continue
            place = _label(body, left.label) if left.word == "Goto" else None
            if place is None:
                return left
            at = place
        return None

    def _statement(self, statement: ast.Step) -> Steps[Left | None]:
        live = self._live
        if live is not None and live.clock() >= live.due:
            yield Pause()
        self._evaluator.step(live=live is not None)
        recorder = self._recorder
        if recorder is None:
            return (yield from self._done(statement))
        recorder.reach(statement)
        target, working = self._working(statement)
        try:
            left = yield from self._done(statement)
        except TIError as error:
            recorder.failed(error, self._evaluator.message(error))
            raise
        kind = _KINDS.get(type(statement), "other")
        if kind == "return":
            given = self._given if left is None else left.value
            plain = given is None or cast("ast.Return", statement).value is None
            value = "" if plain or given is None else self._evaluator.text(given)
            recorder.done(kind, returned=equation(working, value))
        elif kind == "other" and not (isinstance(statement, ast.Jump) and statement.word == "Lbl"):
            last = self._last
            plain = not isinstance(statement, ast.Command | ast.Jump) and last is not None
            show = plain and not isinstance(last, Void | None)
            note = equation(working, self._evaluator.text(last)) if show else ""
            recorder.done("show" if show else kind, note=note)
        elif kind == "set":
            last = self._last
            stored = target and not isinstance(last, Void | None)
            note = equation(target, working, self._evaluator.text(last)) if stored else ""
            recorder.done(kind, note=note)
        return left

    def _working(self, statement: ast.Step) -> tuple[str, str]:
        """For a trace: what a statement stores to ("" for none), and the expression it works
        out, with the variables' values as they are before it runs."""
        assert self._recorder is not None
        target: ast.Expr | None = None
        match statement:
            case ast.Assign() | ast.Store():
                target, node = statement.target, statement.value
            case ast.Return():
                node = statement.value
            case _:
                node = statement
        if self._recorder.full or node is None or isinstance(node, _NO_WORKING):
            return "", ""
        if isinstance(target, ast.Call):  # a function, whose expression is not worked out here
            return "", ""
        values = self._evaluator.with_values
        name = str(target or "")
        if isinstance(target, ast.Index):
            name = f"{target.base}[{','.join(map(values, target.subscripts))}]"
        return name, values(node)

    def _done(self, statement: ast.Step) -> Steps[Left | None]:
        left: Left | None = None
        match statement:
            case ast.If():
                left = yield from self._if(statement)
            case ast.For():
                left = yield from self._for(statement)
            case ast.Repeat():
                left = yield from self._repeat(statement)
            case ast.Switch():
                left = yield from self._switch(statement)
            case ast.Try():
                left = yield from self._try(statement)
            case ast.Return():
                left = yield from self._worked(lambda: self._return(statement))
            case ast.Jump():
                left = self._jump(statement)
            case ast.Command(name="Local"):
                self._local(statement)
            case ast.Command(name="ClrErr" | "PassErr" as name):
                self._after_error(passes=name == "PassErr")
            case _:
                if self._form.strict_names and isinstance(statement, ast.Call):
                    self._evaluator.check_known(statement)
                self._last = yield from self._evaluator.statement_steps(statement)
        return left

    def _after_error(self, *, passes: bool) -> None:
        """`ClrErr` in a Try's `Else` forgets the error; `PassErr` hands it on."""
        if not passes:
            self._evaluator.set_error_code(0)
        if self._caught:
            error = self._caught.pop()
            if passes:
                raise error

    def _local(self, statement: ast.Command) -> None:
        for argument in statement.args:
            if not isinstance(argument, ast.Name):
                raise TIError(errors.SYNTAX)
            self._activation.forget(self._evaluator.name_for_store(argument.text))

    def _test(
        self, statement: ast.If | ast.Repeat | ast.Switch, condition: ast.Expr, branch: int = 0
    ) -> Steps[bool]:
        """A test of an If or a While. In a trace it is a step of its own."""
        if self._recorder is None:
            return (yield from self._worked(lambda: self._holds(condition)))
        self._recorder.reach(statement, branch)
        tested = "" if self._recorder.full else self._evaluator.with_values(condition)
        holds = yield from self._worked(lambda: self._holds(condition))
        self._recorder.tested(tested, holds=holds)
        return holds

    def _holds(self, condition: ast.Expr) -> bool:
        found = self._evaluator.condition(condition)
        listed = self._form.undecided_lists and isinstance(found, ListValue | MatrixValue)
        holds = None if listed else decided(self._evaluator.dialogue, found)
        if holds is None:
            raise TIError(errors.UNDECIDED_TEST, hint=str(condition))
        return holds

    def _if(self, statement: ast.If) -> Steps[Left | None]:
        chosen = statement.otherwise or ()
        for branch, (condition, body) in enumerate(statement.branches):
            if (yield from self._test(statement, condition, branch)):
                chosen = body
                break
        return (yield from self._block(chosen))

    def _switch(self, statement: ast.Switch) -> Steps[Left | None]:
        """From the case that has the subject's value, or `Default`, through those after it."""
        start = next((at for at, (value, _) in enumerate(statement.cases) if value is None), None)
        evaluator = self._evaluator
        found = yield from self._worked(lambda: evaluator.condition(statement.subject))
        # once, as `Switch rand(1,3)` would be another number at each case
        subject = cast("ast.Expr", tracing.Worked(evaluator.text(found), found))
        for at, (value, _) in enumerate(statement.cases):
            if value is None:
                continue
            same = ast.Compare(subject, (("=", value),))
            if (yield from self._test(statement, same, at + 1)):
                start = at
                break
        if start is None:
            return None
        self._switches += 1
        try:
            for _, body in statement.cases[start:]:
                left = yield from self._block(body)
                if left is not None:
                    return None if left.word == "Exit" else left
        finally:
            self._switches -= 1
        return None

    def _loop_body(self, body: Sequence[ast.Step]) -> Steps[Left | None]:
        """One pass. `Left("Exit")` ends the loop; anything else goes out through it."""
        self._loops += 1
        try:
            left = yield from self._block(body)
        finally:
            self._loops -= 1
        return None if left is not None and left.word == "Cycle" else left

    def _for(self, statement: ast.For) -> Steps[Left | None]:
        evaluator = self._evaluator
        given = statement.step
        low, high, step = yield from self._worked(
            lambda: (
                evaluator.number(statement.low),
                evaluator.number(statement.high),
                evaluator.number(given) if given is not None else cas.integer(1),
            )
        )
        rising = cas.truth(cas.relation("≥", step, cas.integer(0)))
        if step == cas.integer(0) or rising is None:
            raise TIError(errors.DOMAIN)
        evaluator.assign_value(statement.variable, Expr(low))
        while True:
            now = evaluator.number(statement.variable)
            inside = cas.truth(cas.relation("≤" if rising else "≥", now, high))
            if inside is None:
                raise TIError(errors.UNDECIDED_TEST)
            if self._recorder is not None:
                self._recorder.done("loop", note="" if inside else "the loop ends")
            if not inside:
                return None
            left = yield from self._loop_body(statement.body)
            if left is not None:
                return None if left.word == "Exit" else left
            yield from self._breathe()
            if self._recorder is not None:
                self._recorder.reach(statement)
            after = evaluator.number(statement.variable) + step  # the block may have changed it
            if self._form.keeps_last:
                more = cas.truth(cas.relation("≤" if rising else "≥", after, high))
                if more is None:
                    raise TIError(errors.UNDECIDED_TEST)
                if not more:
                    if self._recorder is not None:
                        self._recorder.done("loop", note="the loop ends")
                    return None
            evaluator.assign_value(statement.variable, Expr(after))

    def _breathe(self) -> Steps[None]:
        """A pass of a loop is a step, even with nothing in it, so an empty one can be stopped."""
        live = self._live
        if live is not None and live.clock() >= live.due:
            yield Pause()
        self._evaluator.step(live=live is not None)

    def _repeat(self, statement: ast.Repeat) -> Steps[Left | None]:
        condition, after = statement.condition, statement.after
        first = True
        while (
            condition is None
            or (after and first)
            or (yield from self._test(statement, condition, int(after)))
        ):
            first = False
            yield from self._breathe()
            left = yield from self._loop_body(statement.body)
            if left is not None:
                return None if left.word == "Exit" else left
        return None

    def _try(self, statement: ast.Try) -> Steps[Left | None]:
        try:
            return (yield from self._block(statement.body))
        except TIError as error:
            if error.code in (errors.TOO_MANY_STEPS, errors.TOO_SLOW):
                raise
            self._caught.append(error)
            self._evaluator.set_error_code(max(error.code, 0))
        before = len(self._caught) - 1
        try:
            return (yield from self._block(statement.handler))
        finally:
            del self._caught[before:]

    def _return(self, statement: ast.Return) -> Left | None:
        if statement.value is None:
            if self._activation.is_function:
                raise TIError(errors.NO_VALUE_RETURNED)
            return Left("Return")
        if self._form.returns_values and not self._activation.is_function:
            self._given = self._evaluator.evaluated(statement.value)
            return None  # the run goes on
        if not self._activation.is_function:
            raise TIError(errors.INVALID_IN_FUNCTION, hint="a program's Return has no value")
        return Left("Return", self._evaluator.evaluated(statement.value))

    def _jump(self, statement: ast.Jump) -> Left | None:
        if statement.word == "Lbl":
            return None
        places = self._loops
        if statement.word == "Exit":
            places += self._switches
        if statement.word in ("Exit", "Cycle") and not places:
            own = {"Exit": "Break", "Cycle": "Skip"} if self._form.returns_values else {}
            raise TIError(errors.OUTSIDE_LOOP, hint=own.get(statement.word, statement.word))
        if statement.word == "Stop":
            if self._activation.is_function:
                raise TIError(errors.INVALID_IN_FUNCTION, hint="Stop")
            if self._recorder is not None:
                self._recorder.done("other")
            raise Stopped
        return Left(statement.word, label=statement.label.casefold())


class Stopped(Signal):
    """`Stop`: the entry's programs all end here."""


class Held(Signal):
    """A program was called while a file was being opened, which runs none."""


class NeedAnswer(Signal):
    """The program asks something that has no answer yet. The session puts back what the entry
    had changed, and the page runs it again with the answer (SDD-09)."""

    def __init__(self, question: Question) -> None:
        super().__init__(question.prompt)
        self.question = question


class Undecided(Signal):
    """A test on a symbol, in an entry that is worked out once for each way it can go."""

    def __init__(self, condition: Raw) -> None:
        super().__init__(str(condition))
        self.condition = condition


class Dialogue:
    """What an entry's programs and the person say to each other: `printed` is what they have
    shown, a line each, and `answers` what was typed in their dialogs, in the order they ask.
    None for `answers` is an entry that cannot ask; None for one is a dialog cancelled.
    `choices` are the ways that undecided tests are taken to go (`Session.each_way`).
    `runs` says whether a program may be run: only from an entry. A graph, a cell or a Math Box
    is worked out again unasked, so it may call a function but not a program. `ran` is set when
    one has been, or a key read. `live` is there while the person watches the run. `until` is when
    the work is given up, by `monotonic`: a graph's, which no one can stop."""

    def __init__(  # noqa: PLR0913 (each kind of run names what it allows)
        self,
        answers: Sequence[str | None] | None = None,
        choices: Mapping[Raw, bool] | None = None,
        *,
        runs: bool = False,
        opening: bool = False,
        recorder: Recorder | None = None,
        live: Live | None = None,
        until: float | None = None,
    ) -> None:
        self.live = live
        self._until = until
        self._inside = 0  # programs being run as part of an expression
        self._sleep = 0.0  # what a `Wait` just run asks for
        self.runs, self._opening = runs, opening  # `runs`: an entry someone has typed
        self.recorder = recorder  # takes down each statement of a traced entry
        self.ran = False
        self.choices = choices
        self._answers = None if answers is None else list(answers)
        self.printed: list[str] = [] if live is None else live.printed

    @property
    def out_of_time(self) -> bool:
        return self._until is not None and monotonic() > self._until

    def call_code(self, name: str) -> None:
        """A function in another language is about to run. An entry's answer is then kept with it
        in a file, as a program's is: opening one runs no code (NFR-SEC-002)."""
        if self._opening:
            raise Held(name)
        self.ran = self.ran or self.runs

    def run_program(self, name: str, where: str, *, reads_keys: bool = False) -> None:
        """A program is about to run: refuse it where it may not, saying `where` it can be."""
        if self._opening:
            raise Held(name)
        if not self.runs:
            raise TIError(errors.INVALID_IN_FUNCTION, hint=f"run {name} {where}")
        self.ran = True
        if self.live is not None:
            self.live.running = True
            self.live.reads_keys |= reads_keys

    @contextmanager
    def inside(self) -> Generator[None]:
        """A program is run as part of an expression. A live statement is run again when an
        answer comes, which would do all that the program had done a second time."""
        self._inside += 1
        try:
            yield
        finally:
            self._inside -= 1

    def show(self, line: str) -> None:
        self.show_at(len(self.printed), line)

    def clear(self) -> None:
        """Take away all that has been shown."""
        self.printed.clear()
        if self.live is not None:
            self.live.line_changed(0)

    def show_at(self, at: int, line: str) -> None:
        """Write on line `at`, from 0, of what has been shown; it may be the next new one."""
        self.printed.extend([""] * (at + 1 - len(self.printed)))
        self.printed[at] = line
        if self.live is not None:
            self.live.line_changed(at)
        if self.recorder is not None:
            self.recorder.say(line)

    def worked[T](self, work: Callable[[], T]) -> Steps[T]:
        """A statement of a live run, or a part of one: dropped and run again when what it needs
        has come. A `Wait` in it is waited for."""
        live = self.live
        if live is None:
            return work()
        random, traced = random_state(), 0 if self.recorder is None else self.recorder.mark()
        while True:
            live.start_statement()
            try:
                value = work()
                break
            except Needs as needs:
                live.put_back()
                restore_random(random)
                if self.recorder is not None:
                    self.recorder.rewind(traced)
                pause = needs.pause
            yield pause
        ends = live.clock() + self._sleep
        self._sleep = 0.0
        while (left := ends - live.clock()) > 0:
            yield Pause(seconds=left)
        return value

    def sleep(self, seconds: float) -> None:
        self._sleep = seconds if self.live is not None else 0.0

    def key(self, *, wait: bool) -> str:
        """`getKey`: a key pressed while the entry runs."""
        if self._opening:
            raise Held("getKey")
        if not self.runs:
            raise TIError(errors.INVALID_IN_FUNCTION, hint="use getKey on a Calculator page")
        if self.live is None:
            if wait:
                raise TIError(errors.CANNOT_ASK)
            return ""
        key = self.live.key(wait=wait)
        self.ran = True  # another run would not be given the same keys
        return key

    def last_key(self) -> str:
        """The last key pressed since this was last asked, and any before it are gone."""
        pressed = ""
        while key := self.key(wait=False):
            pressed = key
        return pressed

    def ask(self, question: Question) -> str | None:
        if self.live is not None:
            if self._inside:
                raise TIError(errors.CANNOT_ASK, hint="call the program on a line of its own")
            return self.live.answer(question)
        if self._answers is None:
            raise TIError(errors.CANNOT_ASK)
        if not self._answers:
            raise NeedAnswer(question)
        return self._answers.pop(0)


def decided(dialogue: Dialogue, value: Value) -> bool | None:
    """Which way a test goes; None if nothing says. In an entry worked out each way a test can
    go, one not met before is `Undecided`."""
    if isinstance(value, Bool):
        return value.value
    choices, raw = dialogue.choices, raw_of(value)
    opposite = None if choices is None or cas.is_symbol(raw) else cas.logical_not(raw)
    if choices is None or opposite is None:
        return None
    if raw in choices or opposite in choices:
        return choices[raw] if raw in choices else not choices[opposite]
    raise Undecided(raw)


def _label(body: Sequence[ast.Step], label: str) -> int | None:
    """Where in a block `Lbl label` is."""
    for at, statement in enumerate(body):
        if isinstance(statement, ast.Jump) and statement.word == "Lbl":  # noqa: SIM102
            if statement.label.casefold() == label:
                return at
    return None


def shown(evaluator: Evaluator, args: Sequence[ast.Expr]) -> str:
    """The line `Disp` shows for its arguments: a string without its quote marks, and a value as
    an answer is written, in the document's units, Base and Vector format."""

    def written(argument: ast.Expr) -> str:
        value = evaluator.evaluated(argument)
        if isinstance(value, Str):
            return value.value
        return evaluator.text(as_set(evaluator, argument, value, based=True))

    return " ".join([written(argument) for argument in args])


_LINES = 8  # the lines DispAt can write on
_LONGEST_WAIT = 100  # seconds


def show_at(evaluator: Evaluator, args: Sequence[ast.Expr]) -> None:
    """`DispAt line, expr1[, expr2, …]`: writes on that line of what the program has shown, in
    place of what was there. Lines above it that nothing has written on are left empty."""
    if len(args) < 2:  # noqa: PLR2004
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    wanted = evaluator.number(args[0])
    lines = range(1, _LINES + 1)
    line = next((n for n in lines if cas.truth(cas.relation("=", wanted, cas.integer(n)))), None)
    if line is None:
        raise TIError(errors.DISPLAY_LINE)
    text = shown(evaluator, args[1:])
    evaluator.dialogue.show_at(line - 1, text)


def wait(evaluator: Evaluator, args: Sequence[ast.Expr]) -> None:
    """`Wait seconds`, 0 to 100. Only a live run waits: any other shows its lines when it ends,
    so a pause would only make its answer late."""
    if len(args) != 1:
        raise TIError(errors.TOO_MANY_ARGUMENTS if args else errors.TOO_FEW_ARGUMENTS)
    seconds = evaluator.number(args[0])
    for relation, bound in (("≥", 0), ("≤", _LONGEST_WAIT)):
        if not cas.truth(cas.relation(relation, seconds, cas.integer(bound))):
            raise TIError(errors.DOMAIN)
    length = cas.number_value(seconds)
    evaluator.dialogue.sleep(0.0 if length is None else length.real)


_MOST_REQUEST = 4  # Request prompt, var, flag, status


def request(evaluator: Evaluator, args: Sequence[ast.Expr], *, as_text: bool) -> None:
    """`Request prompt, var[, flag[, status]]`: the answer is read as an expression, or kept as
    text (`RequestStr`), and stored; `var` may be `f(x)`. Cancel stores nothing."""
    if not 2 <= len(args) <= _MOST_REQUEST:  # noqa: PLR2004
        few = len(args) < 2  # noqa: PLR2004
        raise TIError(errors.TOO_FEW_ARGUMENTS if few else errors.TOO_MANY_ARGUMENTS)
    prompt = shown(evaluator, args[:1])
    present = _present(evaluator, args[1], as_text=as_text)
    answer = evaluator.dialogue.ask(Question(prompt, value=present))
    if answer is not None:
        if as_text:
            evaluator.store(args[1], Str(answer))
        else:
            evaluator.statement(ast.Assign(args[1], expression(evaluator, answer)))
        if _wanted(evaluator, args[2:3]):
            evaluator.dialogue.show(f"{prompt} {answer}")
    if len(args) == _MOST_REQUEST:
        evaluator.store(args[3], Expr(cas.integer(int(answer is not None))))


def _present(evaluator: Evaluator, target: ast.Expr, *, as_text: bool) -> str:
    """The value a `Request`'s variable has now, as it would be typed; "" for none. In full, as
    recall brings a result down: OK stores what is in the box."""
    if not isinstance(target, ast.Name):
        return ""
    value = evaluator.stored(evaluator.name_for_store(target.text))
    if value is None or isinstance(value, Function):
        return ""
    if as_text:
        return value.value if isinstance(value, Str) else ""
    whole = replace(evaluator.settings, digits="float14")
    return evaluator.text(value, whole)


def message(evaluator: Evaluator, args: Sequence[ast.Expr]) -> None:
    """`Text prompt[, flag]`: a message that waits for OK."""
    if not args:
        raise TIError(errors.TOO_FEW_ARGUMENTS)
    prompt = shown(evaluator, args[:1])
    evaluator.dialogue.ask(Question(prompt, wants_answer=False))
    if _wanted(evaluator, args[1:2]):
        evaluator.dialogue.show(prompt)


def _wanted(evaluator: Evaluator, flag: Sequence[ast.Expr]) -> bool:
    """Whether a DispFlag, if there is one, lets the history show it: anything but 0."""
    return not flag or evaluator.number(flag[0]) != cas.integer(0)


def expression(evaluator: Evaluator, text: str) -> ast.Expr:
    """What was typed in a program's dialog, read as an entry is; no command and no store."""
    if not text.strip():
        raise TIError(errors.ARGUMENT)  # OK on an emptied box (run 14, BT7)
    line = parse(text, evaluator.syntax)
    if len(line.statements) != 1:
        raise TIError(errors.SYNTAX)
    (statement,) = line.statements
    if isinstance(statement, ast.Assign | ast.Store | ast.Define | ast.Command):
        raise TIError(errors.SYNTAX)
    return statement
