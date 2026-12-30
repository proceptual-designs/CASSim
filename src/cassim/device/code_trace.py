"""A run of pseudocode or Python taken down as a TI-Basic program's is (FR-PROG-003, SDD-19 part
3), so that one table shows a call from either to the other. Its statements are its lines.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from cassim.runtime.pseudocode.errors import PseudocodeError
from cassim.runtime.pseudocode.interp import Interpreter

if TYPE_CHECKING:
    from cassim.core.tracing import Recorder
    from cassim.runtime.pseudocode.algebra import Algebra
    from cassim.runtime.pseudocode.interp import Scope, UserFunc
    from cassim.runtime.pseudocode.settings import Settings
    from cassim.runtime.pseudocode.steps import Change, RunResult
    from cassim.runtime.pseudocode.talk import Steps, Talk
    from cassim.runtime.pseudocode.tree import Program, Stmt

_KINDS = {"assign": "set", "input": "set", "print": "show", "return": "return", "loop": "loop"}


class TracedCode(Interpreter):
    """`recorder` takes the steps as they are made, and keeps as many as it does for any run."""

    def __init__(
        self,
        program: Program,
        settings: Settings,
        algebra: Algebra,
        talk: Talk | None,
        recorder: Recorder,
    ) -> None:
        super().__init__(program, settings, trace=True, algebra=algebra, talk=talk)
        self._recorder = recorder
        self._whole = False  # the page is run as a program, so its own lines are steps too
        self._failed = False

    def program_steps(self, name: str) -> Steps[RunResult]:
        self._whole = True
        self._recorder.enter(name, ())
        try:
            result = yield from self.run_steps()
            if result.error is not None and not self._failed:
                self._recorder.at_line(result.error_line)
                self._recorder.failed(PseudocodeError(result.error), result.error)
            return result
        finally:
            self._recorder.leave("")

    @property
    def _shows(self) -> bool:
        return self._whole or bool(self.functions)

    def reached(self, s: Stmt) -> None:
        if self._shows:
            self._recorder.at_line(s.line)  # for a call that it makes, which comes before it

    def function_steps(self, f: UserFunc, local: Scope, shown: str, line: int) -> Steps[object]:
        given = [(p.name, self.tfmt(local.vars[p.name])) for p in f.params if not p.sig]
        # with values, as TI-Basic's are; as it was written where a function was given
        made = f"{f.name}({shown})" if len(given) < len(f.params) else ""
        self._recorder.enter(f.name, given, made=made)
        value = None
        try:
            value = yield from super().function_steps(f, local, shown, line)
            return value
        except PseudocodeError as error:
            if not self._failed:
                self._failed = True
                self._recorder.at_line(error.line)
                self._recorder.failed(error, error.message)
            raise
        finally:
            self._recorder.leave("" if value is None else self.tfmt(value))

    def record(  # noqa: PLR0913 (as the interpreter's)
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
        if not self._shows or kind == "define" or function is not None:
            return  # `function`: a call's own row, which `function_steps` has made
        self._recorder.at_line(line)
        for change in changes if kind == "call" else self.with_altered(changes):
            self._recorder.changed(change.name, self.tfmt(change.new))
        if cond is not None:
            self._recorder.tested(cond[0], holds=cond[1])
            return
        if kind == "return":
            self._recorder.done("return", returned=calc)
        elif kind == "loop":  # its value is in its column
            self._recorder.done("loop")
        else:
            self._recorder.done(_KINDS.get(kind, "other"), note=calc if output is None else output)
