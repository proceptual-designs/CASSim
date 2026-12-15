# Requirements traced here: FR-CALC-007
"""An error says what in particular is wrong, after the device's message (Simon, 2026-11-30).
The message itself is the device's still, so an error is told by it as before."""

import pytest

from cassim.core.session import Session
from cassim.device.engine import EngineCore
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.ui.state import AppState


@pytest.mark.parametrize(
    ("line", "message", "hint"),
    [
        ("solve(x^2,x)", "Syntax error", "an equation or inequality is needed"),
        ("cSolve(x^2,x)", "Syntax error", "an equation or inequality is needed"),
        ("solve(x=1,2)", "Syntax error", "name the variable after the comma"),
        ("zeros(x=1,x)", "Syntax error", "an expression is needed, not an equation"),
        ("solve(x^2=4)", "Too few arguments", "solve takes at least 2 arguments"),
        ("sin()", "Too few arguments", "sin takes 1 argument"),
        ("expand(1,2,3,4)", "Too many arguments", "expand takes 1 to 2 arguments"),
        ("2+", "Syntax error", "something is missing at the end"),
        ("2*)", "Syntax error", ") is not expected here"),
    ],
)
def test_an_error_has_a_hint(line: str, message: str, hint: str) -> None:
    result = Session().eval(line)
    assert result.error == message  # the device's, unchanged
    assert result.text == message
    assert result.hint.startswith(hint)
    assert result.explained == f"{message}: {result.hint}"


def test_a_function_of_ones_own_says_how_many_arguments_it_takes() -> None:
    session = Session()
    session.eval("g(x):=x+1")
    assert session.eval("g(1,2)").explained == "Too many arguments: g takes 1 argument"


def test_an_error_with_nothing_more_to_say_is_as_it_was() -> None:
    result = Session().eval("(2+3")
    assert (result.error, result.hint, result.explained) == ("Missing )", "", "Missing )")
    assert Session().eval("2+3").explained is None


def test_the_dialog_shows_the_hint_and_the_history_the_devices_message() -> None:
    page = calculator_of(AppState().document.current)
    assert page is not None
    page.finish(Session().eval("solve(x^2,x)"), "solve(x^2,x)", approximate=False)
    assert page.error is not None
    assert page.error.startswith("Syntax error: an equation or inequality is needed")
    # the history writes `Error: ` before it, as the device does (run 12 AN4)
    assert page.history[-1].result.text == '"Error: Syntax error"'


def test_the_hint_comes_back_from_the_engine() -> None:
    core = EngineCore()
    reply = core.apply(1, [{"op": "eval", "line": "sin()", "approximate": False}])
    result = reply["result"]
    assert result is not None
    assert result["hint"] == "sin takes 1 argument"
