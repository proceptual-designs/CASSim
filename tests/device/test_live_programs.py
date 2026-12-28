# Requirements traced here: FR-PROG-004, FR-EVAL-006
"""Programs that run while the person watches: `getKey`, `Wait`, `Request` and Stop (SDD-19 part 2;
the device's behaviour from emulator check 6 run 14, CF1 to CF8)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from cassim.core.settings import Settings
from cassim.device.engine import EngineCore, LocalEngine, eval_op
from cassim.device.keys import Binding
from cassim.device.live import LiveRun, News, Update
from cassim.devices.nspire.pages.calculator import Calculator
from cassim.devices.nspire.program_keys import computer_text, keypad_text, typed_text
from cassim.devices.nspire.runner import Runner


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1e-4  # it goes on a little at each look, as a real one does
        return self.now


class Watched:
    """An engine and one live entry in it, on a clock of the test's own."""

    def __init__(self, *before: str) -> None:
        self.core, self.clock = EngineCore(), Clock()
        for line in before:
            result = self.core.apply(0, [eval_op(line, approximate=False)])["result"]
            assert result is not None
            assert result["error"] is None, result["error"]
        self.lines: list[str] = []
        self.news: News | None = None

    def start(self, line: str, *, traced: bool = False) -> Update:
        op = eval_op(line, approximate=False, traced=traced, live=True)
        self.run = LiveRun(self.core, 0, json.loads(json.dumps([op])), self.clock)
        return self.say()

    def say(self, *said: tuple[str, str | None]) -> Update:
        """Go on until the program waits for the person or ends; times pass at once."""
        update = self.run.advance([{"kind": kind, "text": text} for kind, text in said])
        for _ in range(2_000):
            news = json.loads(json.dumps(update))["news"]
            if news is not None:
                self.news = news
                self.lines[news["start"] :] = news["lines"]
            if update["reply"] is not None or update["wait"] is None:
                return update
            self.clock.now += update["wait"] or 0.03
            update = self.run.advance()
        pytest.fail("the program neither waits nor ends")

    def keys(self, *keys: str) -> Update:
        return self.say(*(("key", key) for key in keys))

    def value(self, line: str) -> str:
        result = self.core.apply(0, [eval_op(line, approximate=False)])["result"]
        assert result is not None
        return result["text"]


def ended(update: Update) -> Any:
    assert update["reply"] is not None
    return update["reply"]["result"]


MOVES = (
    'Define k4()=Prgm:Local k,x:x:=0:k:="":While k≠"esc":k:=getKey(1):If k="right" Then:'
    "x:=x+1:EndIf:DispAt 1,x:EndWhile:EndPrgm"
)


def test_get_key_waits_and_redraws_in_place() -> None:
    """CF6: the arrows and esc are the program's, no press is lost, and line 1 is rewritten."""
    watched = Watched(MOVES)
    assert watched.start("k4()")["wait"] is None
    assert watched.news is not None
    assert watched.news["waits"]
    assert watched.news["reads_keys"]
    watched.keys("right")
    assert watched.lines == ["1"]
    watched.keys(*["right"] * 10)
    assert watched.lines == ["11"]
    result = ended(watched.keys("esc"))
    assert (result["text"], result["printed"], result["error"]) == ("Done", ["11"], None)


def test_keys_pressed_in_a_wait_are_queued_in_order() -> None:
    """CF7: a, b, c, then an empty text."""
    program = "Define q()=Prgm:Wait 3:Disp getKey(),getKey():Disp getKey():Disp getKey():EndPrgm"
    watched = Watched(program)
    op = eval_op("q()", approximate=False, live=True)
    run = LiveRun(watched.core, 0, [op], watched.clock)
    first = run.advance()
    while not first["wait"]:
        watched.clock.now += 0.03
        first = run.advance()
    assert first["wait"] == pytest.approx(3, abs=0.1)
    keys = [{"kind": "key", "text": key} for key in "abc"]
    assert run.advance(keys)["wait"] == pytest.approx(3, abs=0.1)  # a key does not end the wait
    watched.clock.now += 3
    update = run.advance()
    while update["reply"] is None:
        update = run.advance()
    assert ended(update)["printed"] == ["a b", "c", ""]


def test_get_key_outside_a_program() -> None:
    """CF3 and CF8: on a line alone and in a Func; `getKey()` and `getKey(0)` do not wait."""
    watched = Watched("Define gf()=Func:Return getKey(1):EndFunc")
    assert ended(watched.start("getKey()"))["text"] == '""'
    assert ended(watched.start("getKey(0)"))["text"] == '""'
    assert watched.start("getKey(1)")["wait"] is None
    assert ended(watched.keys("r"))["text"] == '"r"'
    assert watched.start("gf()&gf()")["wait"] is None
    assert watched.keys("x")["wait"] is None  # both calls are in the one statement
    assert ended(watched.keys("y"))["text"] == '"xy"'


def test_get_key_is_refused_where_nobody_is_watching() -> None:
    core = EngineCore()
    reply = core.apply(0, [{"op": "graph_calc", "index": 0, "line": "getKey()"}])
    assert reply["graph_calcs"][0]["error"]


def test_a_statement_run_again_is_one_step_of_the_trace_and_draws_once() -> None:
    watched = Watched("Define t()=Prgm:Local k:k:=getKey(1):Disp k:EndPrgm")
    watched.start("t()", traced=True)
    result = ended(watched.keys("5"))
    kinds = [step[2] for step in result["trace"]["steps"]]
    assert kinds.count("set") == 1
    assert result["printed"] == ["5"]


def test_lines_are_shown_as_they_are_made() -> None:
    """CF4: the device does this for a program with getKey in it; CASSim for any (Simon's plan,
    2026-12-26)."""
    watched = Watched("Define k3()=Prgm:Local i:For i,1,5:Disp i:Wait 1:EndFor:EndPrgm")
    op = eval_op("k3()", approximate=False, live=True)
    run, seen = LiveRun(watched.core, 0, [op], watched.clock), []
    update = run.advance()
    while update["reply"] is None:
        if update["news"] is not None and update["news"]["lines"]:
            seen.append((round(watched.clock.now), update["news"]["lines"]))
        watched.clock.now += update["wait"] or 0.0
        update = run.advance()
    assert seen == [(n, [str(n + 1)]) for n in range(5)]


def test_request_goes_on_from_where_it_was() -> None:
    watched = Watched('Define r()=Prgm:n:=1:Request "How many",a:n:=n+a:Text "ok":EndPrgm')
    watched.start("r()")
    assert watched.news is not None
    assert watched.news["asks"] == {"prompt": "How many", "wants_answer": True, "value": ""}
    assert watched.value("1+1") == "2"
    watched.say(("answer", "4"))
    assert watched.news["asks"] == {"prompt": "ok", "wants_answer": False, "value": ""}
    assert ended(watched.say(("answer", "")))["printed"] == ["How many 4", "ok"]
    assert watched.value("n") == "5"


def test_stop_keeps_what_was_done() -> None:
    """CF5: the lines stay, and an error says that the program was stopped. No step limit."""
    watched = Watched("Define s()=Prgm:n:=0:Loop:n:=n+1:DispAt 1,n:EndLoop:EndPrgm")
    op = eval_op("s()", approximate=False, live=True)
    run = LiveRun(watched.core, 0, [op], watched.clock)
    for _ in range(3):
        watched.clock.now += 1
        assert run.advance()["reply"] is None
    result = ended(run.advance([{"kind": "stop", "text": None}]))
    assert result["error"] == "Break"
    assert result["printed"] == [watched.value("n")]


def test_try_does_not_catch_a_stop() -> None:
    watched = Watched("Define s()=Prgm:Loop:Try:Wait 1:Else:ClrErr:EndTry:EndLoop:EndPrgm")
    op = eval_op("s()", approximate=False, live=True)
    run = LiveRun(watched.core, 0, [op], watched.clock)
    while not run.advance()["wait"]:
        watched.clock.now += 1
    assert ended(run.advance([{"kind": "stop", "text": None}]))["error"] == "Break"


def test_a_rebuild_does_not_run_the_program_again() -> None:
    """What the keys had led to is kept; a Cancel's rebuild has no keys to give (FR-EVAL-006)."""

    async def go() -> None:
        engine = LocalEngine()
        runner = Runner(engine)
        calculator = Calculator(runner.new_session(Settings()))

        async def enter(line: str) -> None:
            calculator.editor.insert_linear(line)
            calculator.perform(Binding("enter"))
            await runner.evaluate(calculator)

        await enter("Define p()=Prgm:v:=getKey(1):EndPrgm")
        calculator.editor.insert_linear("p()")
        calculator.perform(Binding("enter"))
        run = asyncio.ensure_future(runner.evaluate(calculator))
        while calculator.live is None or not calculator.live.waits:
            await asyncio.sleep(0)
        calculator.live.tell({"kind": "key", "text": "q"})
        await run
        assert calculator.live is None
        await engine.reset({s.id: list(s.journal) for s in runner.sessions})
        await enter("v")
        assert calculator.history[-1].result.text == '"q"'

    asyncio.run(asyncio.wait_for(go(), 10))


def test_stop_reaches_a_running_program() -> None:
    async def go() -> None:
        runner = Runner(LocalEngine())
        calculator = Calculator(runner.new_session(Settings()))
        for line in ("Define s()=Prgm:Loop:EndLoop:EndPrgm", "s()"):
            calculator.editor.insert_linear(line)
            calculator.perform(Binding("enter"))
            run = asyncio.ensure_future(runner.evaluate(calculator))
            if line == "s()":
                while calculator.live is None:
                    await asyncio.sleep(0)
                await runner.stop()
            await run
        assert calculator.history[-1].result.error == "Break"

    asyncio.run(asyncio.wait_for(go(), 10))


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("5", "5"),
        ("a", "a"),
        ("minus", "−"),
        ("neg", "-"),
        ("times", "*"),
        ("click", "center"),
        ("10x", "10power"),
        ("templates", "template"),
        ("catalog", "cat"),
        ("punct", "?!"),
        ("space", " "),
        ("return", "return"),
        ("exp", "exp"),
        ("accent", ""),
        ("ctrl", ""),
    ],
)
def test_the_names_of_the_keypads_keys(key: str, text: str) -> None:
    assert keypad_text(key) == text
    assert not keypad_text(key, "ctrl")


def test_the_names_of_a_computers_keys() -> None:
    assert keypad_text("a", "shift") == "A"
    names = ["A", "Enter", "Escape", "ArrowLeft", " ", "Tab", "Backspace", "F1", "ctrl+5"]
    wanted = ["A", "enter", "esc", "left", " ", "tab", "del", "", ""]
    assert [computer_text(name) for name in names] == wanted
    assert typed_text("-") == "−"


def test_requests_box_starts_with_the_present_value() -> None:
    """BT7: the second time, the box holds what r is now; OK on an emptied box is an error."""
    watched = Watched('Define ask()=Prgm:Request "Radius",r:RequestStr "Name",m:EndPrgm')
    held = []
    for _ in range(2):
        watched.start("ask()")
        assert watched.news is not None
        held.append((watched.news["asks"] or {})["value"])
        watched.say(("answer", "6/2"))
        held.append((watched.news["asks"] or {})["value"])
        ended(watched.say(("answer", "Kim")))
    assert held == ["", "", "3", "Kim"]
    watched.start("ask()")
    assert ended(watched.say(("answer", "")))["error"]


def test_request_shows_the_value_in_full_so_ok_changes_nothing() -> None:
    watched = Watched("a:=1.23456789", 'Define ask()=Prgm:Request "a",a:EndPrgm')
    watched.start("ask()")
    assert watched.news is not None
    held = (watched.news["asks"] or {})["value"]
    assert held == "1.23456789"
    ended(watched.say(("answer", held)))
    assert watched.value("a-1.23456789=0") == "true"


def test_a_long_answer_is_heard() -> None:
    watched = Watched('Define ask()=Prgm:RequestStr "text",s:EndPrgm')
    watched.start("ask()")
    assert ended(watched.say(("answer", "x" * 1_200)))["error"] is None
    assert watched.value("dim(s)") == "1200"
