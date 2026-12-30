"""The commands of ClassPad Basic that are not its blocks (SDD-19 part 5, FR-PROG-005; user's
guide 12-4). `syntax.PROGRAM` names them and the shared parser reads them; the shared runner
(`core.programs`) runs the blocks round them.

What a program shows, asks and reads goes through the entry's `Dialogue`, as a TI-Basic
program's does, so a live run, Stop and the trace need nothing here. Cancel on any dialog ends
the program with the error Break. Checked on the ClassPad (check 8, rows CR1 to CR31); `[TBC]`
marks what is not.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from cassim.core import ast, errors
from cassim.core.catalog.registry import CommandRun, Host, command, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.programs import shown
from cassim.core.results import Question
from cassim.core.values import Bool, Expr, MatrixValue, Str, Value, Void
from cassim.devices.classpad.dialect.catalog import CATALOG
from cassim.devices.classpad.dialect.syntax import CLEARS, LATER

if TYPE_CHECKING:
    from cassim.core.evaluator import Evaluator

type _Args = tuple[ast.Expr, ...]
type _Run = Callable[[Evaluator, _Args], None]

LONGEST_WAIT = 360  # seconds: the guide's six minutes


def _command(name: str, low: int, high: int | None = None) -> Callable[[_Run], _Run]:
    """Register a command that takes `low` to `high` arguments."""
    most = low if high is None else high

    def decorate(run: _Run) -> _Run:
        def checked(host: Host, args: _Args) -> Value:
            if not low <= len(args) <= most:
                few = len(args) < low
                raise TIError(errors.TOO_FEW_ARGUMENTS if few else errors.TOO_MANY_ARGUMENTS)
            run(cast("Evaluator", host), args)
            return Void()

        command(name, into=CATALOG)(cast(CommandRun, checked))
        return run

    return decorate


def _string(evaluator: Evaluator, node: ast.Expr) -> str:
    """A string argument: `"text"`, or a variable that holds one."""
    value = evaluator.evaluated(node)
    if not isinstance(value, Str):
        raise TIError(errors.DATA_TYPE)
    return value.value


def _whole(evaluator: Evaluator, node: ast.Expr) -> int:
    number = cas.integer_value(evaluator.number(node))
    if number is None:
        raise TIError(errors.DOMAIN)
    return number


def _ask(evaluator: Evaluator, question: Question) -> str:
    answer = evaluator.dialogue.ask(question)
    if answer is None:
        raise TIError(errors.BREAK)
    return answer


# ---- output -------------------------------------------------------------------------------------


@_command("Print", 1, 2)
def print_line(evaluator: Evaluator, args: _Args) -> None:
    """`Print expression[, color]`: one line. The color is not drawn yet. An equation is printed
    as one though it is true, and a matrix has commas between its rows (check 8, CR7)."""
    match args[0]:
        case ast.Compare(first=first, rest=rest) if all(sign == "=" for sign, _ in rest):
            found = evaluator.evaluated(args[0])
            if isinstance(found, Bool):
                sides = [shown(evaluator, (side,)) for side in (first, *(each for _, each in rest))]
                evaluator.dialogue.show("=".join(sides))
                return
        case _:
            found = evaluator.evaluated(args[0])
    if isinstance(found, Str):
        evaluator.dialogue.show(found.value)
        return
    text = evaluator.text(found)
    evaluator.dialogue.show(text.replace("][", "],[") if isinstance(found, MatrixValue) else text)


@_command("PrintNatural", 1, 2)
def print_natural(evaluator: Evaluator, args: _Args) -> None:
    title = shown(evaluator, args[1:])
    _ask(evaluator, Question(shown(evaluator, args[:1]), wants_answer=False, title=title))


@_command("Message", 1, 2)
def message(evaluator: Evaluator, args: _Args) -> None:
    title = shown(evaluator, args[1:])
    _ask(evaluator, Question(shown(evaluator, args[:1]), wants_answer=False, title=title))


@_command("ClrText", 0)
def clear_text(evaluator: Evaluator, _: _Args) -> None:
    """The output window keeps what earlier programs showed, so it is told to clear too."""
    evaluator.dialogue.clear()
    evaluator.dialogue.show(CLEARS)


@_command("DispText", 0)
def show_output(_evaluator: Evaluator, _: _Args) -> None:
    """The output window is always in sight in Cauchy."""


# ---- input --------------------------------------------------------------------------------------


def _question(
    evaluator: Evaluator, name: str, args: _Args, *, needs_answer: bool = True
) -> Question:
    """`name?` is asked where the program gives no words of its own."""
    prompt = shown(evaluator, args[:1]) if args else f"{name}?"
    title = shown(evaluator, args[1:2])
    return Question(prompt, title=title, needs_answer=needs_answer)


@_command("Input", 1, 3)
def input_value(evaluator: Evaluator, args: _Args) -> None:
    target = args[0]
    if not isinstance(target, ast.Name):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    answer = _ask(evaluator, _question(evaluator, target.text, args[1:]))
    evaluator.statement(ast.Store(evaluator.typed(answer), target))


@_command("InputStr", 1, 3)
def input_string(evaluator: Evaluator, args: _Args) -> None:
    target = args[0]
    if not isinstance(target, ast.Name):
        raise TIError(errors.VARIABLE_NAME_NEEDED)
    answer = _ask(evaluator, _question(evaluator, target.text, args[1:], needs_answer=False))
    evaluator.store(target, Str(answer))


@_command("InputFunc", 1, 3)
def input_function(evaluator: Evaluator, args: _Args) -> None:
    target = args[0]
    if not isinstance(target, ast.Call):
        raise TIError(errors.NOT_A_FUNCTION)
    answer = _ask(evaluator, _question(evaluator, str(target), args[1:]))
    evaluator.statement(ast.Define(target, evaluator.typed(answer)))


@_command("GetKey", 1)
def get_key(evaluator: Evaluator, args: _Args) -> None:
    """The code of the last key pressed, 0 for none. The page sends a key by its code."""
    pressed = evaluator.dialogue.last_key()
    code = int(pressed) if pressed.isdecimal() else 0
    evaluator.store(args[0], Expr(cas.integer(code)))


@_command("Pause", 0)
def pause(evaluator: Evaluator, _: _Args) -> None:
    _ask(evaluator, Question("", wants_answer=False, title="Pause"))


@_command("Wait", 0, 1)
def wait(evaluator: Evaluator, args: _Args) -> None:
    """`Wait seconds`; with none, until a key or a tap: here, until its dialog's OK."""
    if not args:
        pause(evaluator, args)
        return
    length = cas.number_value(evaluator.number(args[0]))
    if length is None or length.imag or not 0 <= length.real <= LONGEST_WAIT:
        raise TIError(errors.DOMAIN)
    evaluator.dialogue.sleep(length.real)


# ---- the setup, which stays as a program leaves it (check 8, CR25) ------------------------------

_SETUP = {
    "SetStandard": ("calc", "auto"),
    "SetDecimal": ("calc", "approximate"),
    "SetReal": ("domain", "real"),
    "SetComplex": ("domain", "rectangular"),
    "SetDegree": ("angle", "degree"),
    "SetRadian": ("angle", "radian"),
    "SetGrad": ("angle", "gradian"),
}


def _set_up(name: str, setting: str, value: str) -> None:
    @_command(name, 0)
    def change(evaluator: Evaluator, _: _Args) -> None:
        evaluator.change_modes({setting: value})


for _name, (_setting, _value) in _SETUP.items():
    _set_up(_name, _setting, _value)


def _set_digits(name: str, form: str) -> None:
    @_command(name, 1)
    def change(evaluator: Evaluator, args: _Args) -> None:
        digits = _whole(evaluator, args[0])
        if not 0 <= digits <= 9:  # noqa: PLR2004 (the guide's 0 to 9)
            raise TIError(errors.DOMAIN)
        evaluator.change_modes({"digits": f"{form}{digits}"})


_set_digits("SetFix", "fix")
_set_digits("SetSci", "sci")


@_command("SetNormal", 1)
def set_normal(evaluator: Evaluator, args: _Args) -> None:
    which = _whole(evaluator, args[0])
    if which not in (1, 2):
        raise TIError(errors.DOMAIN)
    evaluator.change_modes({"digits": f"normal{which}"})


# ---- strings ------------------------------------------------------------------------------------


def _makes(name: str, count: int, work: Callable[[Evaluator, _Args], str | int]) -> None:
    """A command that stores what it works out: its variable comes after `count` arguments, and
    after that perhaps one more argument."""

    @_command(name, count + 1, count + 2)
    def make(evaluator: Evaluator, args: _Args) -> None:
        made = work(evaluator, (*args[:count], *args[count + 1 :]))
        value = Str(made) if isinstance(made, str) else Expr(cas.integer(made))
        evaluator.store(args[count], value)


def _of_string(work: Callable[[str], str | int]) -> Callable[[Evaluator, _Args], str | int]:
    def run(evaluator: Evaluator, args: _Args) -> str | int:
        if len(args) > 1:
            raise TIError(errors.TOO_MANY_ARGUMENTS)
        return work(_string(evaluator, args[0]))

    return run


def _count(evaluator: Evaluator, args: _Args, at: int, otherwise: int) -> int:
    return _whole(evaluator, args[at]) if len(args) > at else otherwise


def _left(evaluator: Evaluator, args: _Args) -> str:
    return _string(evaluator, args[0])[: max(0, _whole(evaluator, args[1]))]


def _right(evaluator: Evaluator, args: _Args) -> str:
    text, count = _string(evaluator, args[0]), _whole(evaluator, args[1])
    return text[max(0, len(text) - count) :] if count > 0 else ""


def _middle(evaluator: Evaluator, args: _Args) -> str:
    text, start = _string(evaluator, args[0]), _whole(evaluator, args[1])
    if start < 1:
        raise TIError(errors.DOMAIN)
    return text[start - 1 :][: max(0, _count(evaluator, args, 2, len(text)))]


def _join(evaluator: Evaluator, args: _Args) -> str:
    return _string(evaluator, args[0]) + _string(evaluator, args[1])


def _compare(evaluator: Evaluator, args: _Args) -> int:
    first, second = _string(evaluator, args[0]), _string(evaluator, args[1])
    return (first > second) - (first < second)


def _search(evaluator: Evaluator, args: _Args) -> int:
    """Where the second string starts in the first, counted from 1; 0 if nowhere [TBC]."""
    start = _count(evaluator, args, 2, 1)
    if start < 1:
        raise TIError(errors.DOMAIN)
    return _string(evaluator, args[0]).find(_string(evaluator, args[1]), start - 1) + 1


def _rotate(evaluator: Evaluator, args: _Args) -> str:
    text = _string(evaluator, args[0])
    turn = _count(evaluator, args, 1, 1) % len(text) if text else 0
    return text[turn:] + text[:turn]


def _shift(evaluator: Evaluator, args: _Args) -> str:
    """Spaces come in where characters go out [TBC]."""
    text = _string(evaluator, args[0])
    by = max(-len(text), min(len(text), _count(evaluator, args, 1, 1)))
    return text[by:] + " " * by if by >= 0 else " " * -by + text[:by]


def _codes(evaluator: Evaluator, args: _Args) -> str:
    """One character for each code, or the characters of a list of them."""
    code = _whole(evaluator, args[0])
    if not 0 < code <= 0xFFFF or 0xD800 <= code < 0xE000:  # noqa: PLR2004 (no lone surrogates)
        raise TIError(errors.DOMAIN)
    return chr(code)


def _number_text(evaluator: Evaluator, args: _Args) -> str:
    """`NumToStr 1.5,"Fix 2",s`."""
    form, _, digits = _string(evaluator, args[1]).strip().partition(" ")
    if form.casefold() not in ("fix", "sci") or not (len(digits) == 1 and digits.isdecimal()):
        raise TIError(errors.ARGUMENT)
    settings = evaluator.settings
    evaluator.change_modes({"calc": "approximate", "digits": f"{form.casefold()}{digits}"})
    try:
        return evaluator.text(evaluator.evaluated(args[0]))
    finally:
        evaluator.change_modes({"calc": settings.calc, "digits": settings.digits})


_makes("StrLen", 1, _of_string(len))
_makes("StrInv", 1, _of_string(lambda text: text[::-1]))
_makes("StrUpr", 1, _of_string(str.upper))
_makes("StrLwr", 1, _of_string(str.lower))
_makes("StrLeft", 2, _left)
_makes("StrRight", 2, _right)
_makes("StrMid", 2, _middle)
_makes("StrJoin", 2, _join)
_makes("StrCmp", 2, _compare)
_makes("StrSrc", 2, _search)
_makes("StrRotate", 1, _rotate)
_makes("StrShift", 1, _shift)
_makes("ExpToStr", 1, lambda evaluator, args: shown(evaluator, args[:1]))
_makes("NumToChr", 1, _codes)
_makes("NumToStr", 2, _number_text)


@lazy("strToExp", 1, into=CATALOG)
def string_to_expression(host: Host, args: _Args) -> Value:
    evaluator = cast("Evaluator", host)
    return evaluator.evaluated(evaluator.typed(_string(evaluator, args[0])))


# ---- what Cauchy's programs cannot do yet -------------------------------------------------------


def _not_yet(name: str) -> None:
    @command(name, into=CATALOG)
    def refuse(_host: Host, _args: _Args) -> Value:
        raise TIError(errors.NOT_IMPLEMENTED, hint=f"{name} is not in Cauchy yet")


for _name in LATER:
    _not_yet(_name)
