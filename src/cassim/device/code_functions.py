"""Pseudocode and Python functions and programs in a Problem (SDD-19 part 4, FR-RUN-011).

`CodeFunctions` does the work of a Problem's `CodeRunner` (`device/code_runner.py`): it runs
the code in CASSim's own interpreter with the calculator's CAS (`device/code_algebra.py`).
A function reads the Problem's variables; a program can change them too, as in TI-Basic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.core import ast, errors
from cassim.core.errors import TIError
from cassim.core.live import Interrupted, Signal
from cassim.core.values import Void
from cassim.device.code_algebra import SessionAlgebra, code_settings
from cassim.device.code_talk import CodeTalk
from cassim.device.code_text import CodeMistake, read_code
from cassim.device.code_trace import TracedCode
from cassim.runtime.pseudocode.errors import PseudocodeError, RunLimitError
from cassim.runtime.pseudocode.interp import WAITING_FOR_INPUT, Interpreter
from cassim.runtime.pseudocode.settings import Settings

if TYPE_CHECKING:
    from cassim.core.evaluator import Evaluator
    from cassim.core.live import Steps
    from cassim.core.session import Session
    from cassim.core.values import Value

# Code may call a TI-Basic function that calls code, and so on: each time deeper in Python's stack
_MOST_NESTED = 20
_BASE = Settings(max_iterations=100_000)  # a loop may do what all of them together may


class CodeFunctions:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._nested = 0

    # ---- the core's `CodeRunner` ------------------------------------------------------------

    def call(self, evaluator: Evaluator, code: ast.Code, name: str, args: list[Value]) -> Value:
        interpreter, algebra = self._ready(evaluator, code, name)
        asked = False
        try:
            found = interpreter.call_named(name, [algebra.given(arg) for arg in args])
            if found is None and interpreter.output and evaluator.dialogue.runs:
                return Void()  # it showed something, as a program does: `Done`
            if found is None:
                raise TIError(errors.NO_VALUE_RETURNED)
            return algebra.taken(found)
        except PseudocodeError as error:
            raise _said(name, error) from None
        except Signal:
            asked = True  # it is called again when the key or the answer has come
            raise
        finally:
            if evaluator.dialogue.runs and not asked:
                for line in interpreter.output:
                    evaluator.dialogue.show(line)
            self._done(evaluator, interpreter, algebra)

    def steps(self, evaluator: Evaluator, code: ast.Code, name: str) -> Steps[None]:
        interpreter, algebra = self._ready(evaluator, code, name, CodeTalk(evaluator.dialogue))
        try:
            if isinstance(interpreter, TracedCode):
                result = yield from interpreter.program_steps(name)
            else:
                result = yield from interpreter.run_steps()
        except Interrupted:
            self._keep(evaluator, interpreter, algebra)
            raise
        finally:
            self._done(evaluator, interpreter, algebra)
        self._keep(evaluator, interpreter, algebra)
        if result.error is not None:
            raise _said(name, PseudocodeError(result.error, result.error_line))

    def _keep(
        self, evaluator: Evaluator, interpreter: Interpreter, algebra: SessionAlgebra
    ) -> None:
        """A program's variables are the Problem's. What it had done before an error or a Stop
        stays done, as in TI-Basic."""
        for variable, value in interpreter.variables().items():
            try:
                self._store(evaluator, variable, algebra.taken(value))
            except PseudocodeError as error:
                evaluator.warn(f"{variable} was not stored: {error.message}")

    def _store(self, evaluator: Evaluator, name: str, value: Value) -> None:
        try:
            evaluator.assign_value(ast.Name(name), value)
        except TIError as error:
            if error.code not in (errors.RESERVED_NAME, errors.MISSING_OPEN_PAREN):
                raise
            evaluator.warn(f"{name} was not stored: the calculator has its own {name}")

    def _ready(
        self, evaluator: Evaluator, code: ast.Code, name: str, talk: CodeTalk | None = None
    ) -> tuple[Interpreter, SessionAlgebra]:
        if self._nested >= _MOST_NESTED:
            raise TIError(errors.RECURSION)
        try:
            program = read_code(code.language, code.source)
        except CodeMistake as mistake:
            raise _said(name, PseudocodeError(mistake.said, mistake.line)) from None
        algebra = SessionAlgebra(self._session, evaluator.dialogue, evaluator.settings)
        settings = code_settings(self._session, _BASE, evaluator.settings)
        self._nested += 1
        recorder = evaluator.dialogue.recorder
        if recorder is not None:
            return TracedCode(program, settings, algebra, talk, recorder), algebra
        return Interpreter(program, settings, trace=False, algebra=algebra, talk=talk), algebra

    def _done(
        self, evaluator: Evaluator, interpreter: Interpreter, algebra: SessionAlgebra
    ) -> None:
        self._nested -= 1
        if evaluator.dialogue.recorder is not None:
            evaluator.dialogue.recorder.unknown(interpreter.symbols)
        for warning in algebra.warnings:
            evaluator.warn(warning)


def _said(name: str, error: PseudocodeError) -> TIError:
    """An error in the code, with whose it is and its line."""
    message = error.message
    if message.startswith(WAITING_FOR_INPUT):
        message = "input is for programs: give the function its value as an argument"
    elif isinstance(error, RunLimitError) and error.limit == "depth":
        message = "it called itself more than 100 deep"
    elif isinstance(error, RunLimitError) and error.limit == "time":
        return TIError(errors.TOO_SLOW)
    where = f"{name}, line {error.line}" if error.line else name
    return TIError(errors.IN_CODE, f"{where}: {message}")
