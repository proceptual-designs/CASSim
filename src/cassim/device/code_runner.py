"""What a Problem's `Scope` holds to run functions in pseudocode and Python (SDD-19 part 4).

Small on purpose: every session has one from the start, while the interpreter it needs
(`device/code_functions.py`) is loaded at the first call, as most documents have no code.

Nothing in a file or a link runs because it was opened (NFR-SEC-002). So code is asleep until the
person runs something: an entry, or Check syntax & store. A graph or a cell that calls it before
then says so, and is worked out again once it is awake.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.core import ast, errors
from cassim.core.errors import TIError
from cassim.core.scope import Function
from cassim.core.settings import CodeCalls

if TYPE_CHECKING:
    from cassim.core.evaluator import Evaluator
    from cassim.core.live import Steps
    from cassim.core.session import Session
    from cassim.core.values import Value
    from cassim.device.code_functions import CodeFunctions


class LazyCode:
    """The core's `CodeRunner`."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._functions: CodeFunctions | None = None
        self.awake = False

    def wake(self) -> None:
        """The person has run something, so the Problem's code may run. What was worked out while
        it could not is worked out again: its functions count as changed."""
        if self.awake:
            return
        self.awake = True
        scope = self._session.scope
        for name in sorted(scope.names()):
            item = scope.get(name)
            if isinstance(item, Function) and isinstance(item.body, ast.Code):
                scope.define(name, item)

    def call(self, evaluator: Evaluator, code: ast.Code, name: str, args: list[Value]) -> Value:
        evaluator.dialogue.call_code(name)
        return self._ready(name).call(evaluator, code, name, args)

    def steps(self, evaluator: Evaluator, code: ast.Code, name: str) -> Steps[None]:
        return self._ready(name).steps(evaluator, code, name)

    def _ready(self, name: str) -> CodeFunctions:
        if self._session.settings.code is CodeCalls.OFF:
            raise TIError(
                errors.IN_CODE,
                f"{name} is code, and Pseudocode and Python is off in Document settings",
            )
        if not self.awake:
            raise TIError(
                errors.IN_CODE,
                f"{name} has not run since the document was opened: press Enter on an entry",
            )
        if self._functions is None:
            from cassim.device.code_functions import CodeFunctions  # noqa: PLC0415

            self._functions = CodeFunctions(self._session)
        return self._functions
