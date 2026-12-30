"""CASSim pseudocode: tokenizer, parser, tree interpreter and run trace (M7b)."""

from collections.abc import Callable, Iterable

from cassim.runtime.pseudocode.algebra import Algebra
from cassim.runtime.pseudocode.errors import PseudocodeError, PseudocodeSyntaxError
from cassim.runtime.pseudocode.from_python import python_to_program, python_to_pseudocode
from cassim.runtime.pseudocode.interp import Interpreter
from cassim.runtime.pseudocode.parser import parse
from cassim.runtime.pseudocode.printer import PrintError, print_expr, print_program, shape
from cassim.runtime.pseudocode.settings import Settings
from cassim.runtime.pseudocode.steps import RunResult, Step
from cassim.runtime.pseudocode.syntax import DEFAULT, PRESETS, Syntax, SyntaxFileError, load_syntax
from cassim.runtime.pseudocode.to_python import TRANSLATION_MARKER, pseudocode_to_python
from cassim.runtime.pseudocode.translation_error import TranslationError
from cassim.runtime.pseudocode.tree import Diagnostic, Program

__all__ = [
    "DEFAULT",
    "PRESETS",
    "TRANSLATION_MARKER",
    "Algebra",
    "Diagnostic",
    "Interpreter",
    "PrintError",
    "Program",
    "PseudocodeError",
    "PseudocodeSyntaxError",
    "RunResult",
    "Settings",
    "Step",
    "Syntax",
    "SyntaxFileError",
    "TranslationError",
    "load_syntax",
    "parse",
    "print_expr",
    "print_program",
    "pseudocode_to_python",
    "python_to_program",
    "python_to_pseudocode",
    "run",
    "run_python",
    "shape",
]  # fmt: skip


def run(  # noqa: PLR0913
    source: str,
    settings: Settings | None = None,
    inputs: Iterable[str] = (),
    *,
    trace: bool = True,
    syntax: Syntax = DEFAULT,
    cancelled: Callable[[], bool] | None = None,
    algebra: Algebra | None = None,
) -> RunResult:
    """Parse and run `source`. A syntax error is returned as a result with halt == "error".
    With a calculator's `algebra` a name with no value is a symbol (SDD-19 part 1)."""
    try:
        program = parse(source, syntax)
    except PseudocodeSyntaxError as e:
        step = Step(0, e.line, "halt", 0, calc=e.message)
        return RunResult([], [step], [], "error", e.message, e.line)
    return Interpreter(
        program, settings, inputs, trace=trace, cancelled=cancelled, algebra=algebra
    ).run()


def run_python(
    source: str,
    settings: Settings | None = None,
    inputs: Iterable[str] = (),
    *,
    trace: bool = True,
    cancelled: Callable[[], bool] | None = None,
) -> RunResult:
    """Run CASSim's Python with its own interpreter, never Python's (decision 0040). What is not
    in it raises `TranslationError`, and what is not Python `SyntaxError`."""
    program = python_to_program(source)
    return Interpreter(program, settings, inputs, trace=trace, cancelled=cancelled).run()
