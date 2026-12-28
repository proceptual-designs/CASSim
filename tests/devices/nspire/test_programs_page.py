"""Programs on a Calculator page: what they show, their dialogs and their menu (FR-PROG-001)."""

import asyncio

import pytest

from cassim.device.engine import LocalEngine, RemoteSession
from cassim.device.keys import Binding
from cassim.devices.nspire.pages.calculator import Calculator, calculator_of
from cassim.devices.nspire.runner import Runner
from cassim.devices.nspire.ui.state import AppState, Mode

ASK = 'Define ask()=Prgm:Request "Radius:",r:Text "Working":Disp "Area",π*r^2:EndPrgm'


def _enter(state: AppState, line: str) -> None:
    page = calculator_of(state.document.current)
    assert page is not None
    page.editor.clear()
    page.editor.insert_linear(line)
    state.run(Binding("enter"))


def _page(state: AppState) -> Calculator:
    page = calculator_of(state.document.current)
    assert page is not None
    return page


@pytest.mark.parametrize("mode", [Mode.HANDHELD, Mode.TABLET])
def test_a_program_asks_on_the_screen(mode: Mode) -> None:
    state = AppState(mode=mode)
    _enter(state, ASK)
    _enter(state, "ask()")
    form = state.screen_form
    assert form is not None
    assert (form.title, form.hint) == ("Program", "Radius:")
    form.set("answer", "3")
    form.press("OK")
    told = state.screen_form
    assert told is not None
    assert (told.hint, list(told.fields)) == ("Working", [])
    told.press("OK")
    assert state.screen_form is None
    entry = _page(state).history[-1]
    assert entry.result.printed == ("Radius: 3", "Working", "Area 9*π")
    assert state.screen().lines[-1].printed == entry.result.printed


def test_cancel_lets_the_program_go_on_with_no_answer() -> None:
    state = AppState(mode=Mode.HANDHELD)
    _enter(state, "r:=5")
    _enter(state, ASK)
    _enter(state, "ask()")
    form = state.screen_form
    assert form is not None
    form.press("Cancel")
    assert state.screen_form is not None
    state.screen_form.press("OK")
    assert _page(state).history[-1].result.printed == ("Working", "Area 25*π")


def test_the_engine_carries_the_question_and_the_answer() -> None:
    """The run stays open while the program asks, and goes on from there (FR-PROG-004)."""

    async def run() -> Calculator:
        page = Calculator(RemoteSession(1))
        runner = Runner(LocalEngine())

        async def asked(prompt: str) -> None:
            while page.question is None or page.question.prompt != prompt:
                await asyncio.sleep(0)

        page.editor.insert_linear(ASK)
        page.perform(Binding("enter"))
        await runner.evaluate(page)
        page.editor.insert_linear("ask()")
        page.perform(Binding("enter"))
        going = asyncio.ensure_future(runner.evaluate(page))
        await asked("Radius:")
        assert len(page.history) == 1
        page.answer("2")
        await asked("Working")
        page.answer("")
        await going
        return page

    page = asyncio.run(asyncio.wait_for(run(), 20))
    assert page.question is None
    assert page.history[-1].result.printed[-1] == "Area 4*π"


def test_a_saved_page_keeps_what_a_program_showed() -> None:
    state = AppState(mode=Mode.HANDHELD)
    _enter(state, ASK)
    _enter(state, "ask()")
    for answer in ("3", None):
        assert state.screen_form is not None
        if answer is not None:
            state.screen_form.set("answer", answer)
        state.screen_form.press("OK")
    problem = state.document.problems[0]
    kind = state.document.current.type
    saved = kind.dump(_page(state))
    loading = kind.load(kind, problem, saved)
    try:
        while True:
            next(loading)
    except StopIteration as done:
        page = done.value
    assert page.history[-1].result.printed[-1] == "Area 9*π"
    assert page.question is None


def _pick(state: AppState, *keys: str) -> str:
    _page(state).editor.clear()
    for key in ("F2", "9", *keys):
        state.key_event(key)
    return _page(state).editor.linear()


@pytest.mark.parametrize(
    ("keys", "typed"),
    [
        (("2",), "Func\n\nEndFunc"),
        (("3",), "Prgm\n\nEndPrgm"),
        (("5", "3"), "If  Then\n\nElse\n\nEndIf"),
        (("5", "5"), "For ,,\n\nEndFor"),
        (("6", "1"), "Return "),
        (("7", "1"), "Disp "),
        (("7", "2"), "DispAt ,"),
        (("5", "D"), "Wait "),
        (("8", "1", "A"), "setMode(1,10)"),  # Float9 (emulator run 8, E7)
        (("8", "2", "2"), "setMode(2,2)"),
        (("8", "8", "1"), "setMode(8,1)"),
    ],
)
def test_the_functions_and_programs_menu_types_its_statements(
    keys: tuple[str, ...], typed: str
) -> None:
    assert _pick(AppState(), *keys) == typed


def test_enter_in_the_answer_box_is_ok_at_once() -> None:
    """The Reference Guide: Enter answers a Request as OK does."""
    state = AppState(mode=Mode.HANDHELD)
    _enter(state, 'Define ask()=Prgm:Request "n",n:EndPrgm')
    _enter(state, "ask()")
    state.run(Binding("insert", "7"))
    state.run(Binding("enter"))
    assert state.screen_form is None
    assert _page(state).history[-1].result.printed == ("n 7",)


def test_the_words_of_a_program_are_spelled_as_the_catalog_spells_them() -> None:
    """Only in a line with a program in it: `if` alone is a variable's name."""
    state = AppState()
    _enter(state, "define g(x)=func:if x<0 then:return 0:endif:return x:endfunc")
    assert _page(state).history[-1].text == (
        "Define g(x)=Func:If x<0 Then:Return 0:EndIf:Return x:EndFunc"
    )
    _enter(state, "if+then")
    assert _page(state).history[-1].text == "if+then"
    assert r"\mathrm{I}\mathrm{f}" in _page(state).history[0].latex.replace(" ", "")
