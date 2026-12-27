# Requirements traced here: FR-EVAL-006, NFR-REL-002
"""The engine split: a RemoteSession, the Runner and Cancel (decisions 0005, 0016)."""

import asyncio
from collections.abc import Callable

import pytest

from cassim.core.settings import Settings
from cassim.device.engine import EngineCore, LocalEngine, Op, RemoteSession, Reply
from cassim.device.keys import Binding
from cassim.device.live import News, Said
from cassim.devices.nspire.document import Document, loads
from cassim.devices.nspire.pages import PAGES
from cassim.devices.nspire.pages.calculator import calculator_of
from cassim.devices.nspire.pages.spreadsheet import Spreadsheet
from cassim.devices.nspire.runner import Runner, Status
from cassim.doc.serialize import dumps, to_dict


def make() -> tuple[Runner, Document]:
    runner = Runner(LocalEngine())
    return runner, Document(sessions=runner.new_session)


async def enter(runner: Runner, document: Document, text: str) -> None:
    calculator = calculator_of(document.current)
    assert calculator is not None
    for char in text:
        calculator.perform(Binding("insert", char))
    calculator.perform(Binding("enter"))
    assert calculator.pending is not None  # queued, not evaluated
    await runner.evaluate(calculator)


def last(document: Document) -> str:
    calculator = calculator_of(document.current)
    assert calculator is not None
    return calculator.history[-1].result.text


def test_enter_is_deferred_until_the_runner_evaluates() -> None:
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "2+3")

    asyncio.run(go())
    assert last(document) == "5"
    calculator = calculator_of(document.current)
    assert calculator is not None
    assert calculator.pending is None
    assert calculator.editor.linear() == ""


def test_keys_are_ignored_while_an_entry_is_pending() -> None:
    _, document = make()
    calculator = calculator_of(document.current)
    assert calculator is not None
    for char in "1+1":
        calculator.perform(Binding("insert", char))
    calculator.perform(Binding("enter"))
    calculator.perform(Binding("insert", "9"))
    assert calculator.editor.linear() == "1+1"


def test_variables_and_functions_come_from_the_snapshot() -> None:
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "a:=5")
        await enter(runner, document, "f(x):=x*x+a")
        await enter(runner, document, "f(3)")

    asyncio.run(go())
    assert last(document) == "14"
    session = document.problems[0].session
    assert isinstance(session, RemoteSession)
    assert session.is_function("f")
    assert session.is_function("F")  # case insensitive by default
    assert session.is_function("solve")  # built in
    assert not session.is_function("a")
    assert session.is_defined("a")  # drawn bold on the entry line (FR-CALC-003)
    assert session.is_defined("F")
    assert not session.is_defined("solve")
    assert not session.is_defined("b")
    assert [(v.name, v.is_function) for v in session.variables()] == [("a", False), ("f", True)]


def test_an_error_becomes_a_dialog_and_a_quoted_history_entry() -> None:
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "getMode(9")

    asyncio.run(go())
    calculator = calculator_of(document.current)
    assert calculator is not None
    assert calculator.error is not None
    assert [entry.text for entry in calculator.history] == ["getMode(9)"]
    assert calculator.history[0].result.text.startswith('"')


def test_settings_changes_reach_the_engine_on_sync() -> None:
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "x:=1/3")
        document.set(digits="float3")
        assert runner.dirty(document)
        await runner.sync(document)
        assert not runner.dirty(document)
        await enter(runner, document, "1/3.")

    asyncio.run(go())
    session = document.problems[0].session
    assert [v.text for v in session.variables()] == ["1/3"]
    assert last(document) == "0.333"


def test_numbers_stored_by_a_dialog_reach_the_engine() -> None:
    """The Finance Solver's `tvm.` variables are set in the engine, not only in the UI."""
    runner, document = make()
    session = document.problems[0].session
    session.store_numbers({"tvm.n": 12.0, "tvm.pmt": -860.5})

    async def go() -> None:
        await enter(runner, document, "tvm.n")

    asyncio.run(go())
    assert last(document) == "12"


def test_each_problem_has_its_own_variables() -> None:
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "a:=1")
        document.add_problem()
        await enter(runner, document, "a")

    asyncio.run(go())
    assert last(document) == "a"  # undefined variables echo unchanged


class StuckEngine:
    """An engine whose `run` never finishes until cancelled, wrapping a real core."""

    def __init__(self) -> None:
        self.core = EngineCore()
        self.stuck = False
        self.resets: list[dict[int, list[Op]]] = []

    async def run(self, problem: int, ops: list[Op]) -> Reply:
        if self.stuck:
            await asyncio.Event().wait()
        return self.core.apply(problem, ops)

    async def live(self, problem: int, ops: list[Op], heard: Callable[[News], None]) -> Reply:
        return await self.run(problem, ops)

    def say(self, said: Said) -> None:
        pass

    async def reset(self, journals: dict[int, list[Op]]) -> None:
        self.resets.append(journals)
        self.core.reset(journals)

    def cancel(self) -> bool:
        return True


def test_cancel_stops_the_run_and_keeps_every_problem() -> None:
    engine = StuckEngine()
    runner = Runner(engine)
    document = Document(sessions=runner.new_session)

    async def go() -> None:
        await enter(runner, document, "a:=5")
        await enter(runner, document, "f(x):=x*x+a")
        document.add_problem()
        await enter(runner, document, "b:=7")
        engine.stuck = True
        calculator = calculator_of(document.current)
        assert calculator is not None
        for char in "expand(x*y+1)":
            calculator.perform(Binding("insert", char))
        calculator.perform(Binding("enter"))
        run = asyncio.ensure_future(runner.evaluate(calculator))
        await asyncio.sleep(0)
        assert runner.status is Status.BUSY
        assert await runner.cancel()
        assert await run is False
        assert runner.status is Status.IDLE
        assert calculator.pending is None
        assert calculator.editor.linear() == "expand(x*y+1)"  # still there to edit
        assert not calculator.error
        calculator.editor.clear()
        engine.stuck = False
        # Both Problems were rebuilt from their journals.
        document.go(0, 0)
        await enter(runner, document, "f(3)")
        assert last(document) == "14"
        document.go(1, 0)
        await enter(runner, document, "b+1")
        assert last(document) == "8"

    asyncio.run(go())
    assert len(engine.resets) == 1


def test_cancel_with_nothing_running_does_nothing() -> None:
    runner, _ = make()
    assert not asyncio.run(runner.cancel())


def test_local_engine_cannot_be_cancelled() -> None:
    assert LocalEngine().cancel() is False


def test_load_replays_through_the_engine_like_the_synchronous_loader() -> None:
    runner, document = make()

    async def go() -> str:
        await enter(runner, document, "a:=5")
        document.add_page()
        await enter(runner, document, "a+1")
        document.add_problem()
        await enter(runner, document, "2*512")
        return dumps(document)

    text = asyncio.run(go())
    fresh = Runner(LocalEngine())
    loaded = asyncio.run(fresh.load(text, PAGES))
    assert to_dict(loaded) == to_dict(loads(text))
    results = [
        [e.result.text for e in calculator.history]
        for problem in loaded.problems
        for page in problem.pages
        if (calculator := calculator_of(page)) is not None
    ]
    assert results == [["5"], ["6"], ["1024"]]


def test_remote_session_refuses_synchronous_eval() -> None:
    with pytest.raises(NotImplementedError):
        RemoteSession(0, Settings()).eval("1")


def test_ans_follows_the_history_through_the_engine_after_an_undo() -> None:
    """Check 3, H5 g: an undo sets the engine's Ans from the entry left in the history, and a
    repeated entry still sees the new Ans."""
    runner, document = make()

    async def go() -> None:
        await enter(runner, document, "5")
        await enter(runner, document, "7")
        calculator = calculator_of(document.current)
        assert calculator is not None
        calculator.perform(Binding("undo"))
        calculator.editor.clear()
        await runner.sync(document)
        await enter(runner, document, "ans")
        assert last(document) == "5"
        assert calculator.history[-1].text == "5"

    asyncio.run(go())


class WorkerLikeEngine(LocalEngine):
    """A local engine whose answers take a moment, as a worker's do."""

    def __init__(self) -> None:
        super().__init__()
        self.ops: list[str] = []

    async def run(self, problem: int, ops: list[Op]) -> Reply:
        await asyncio.sleep(0.01)
        self.ops += [op["op"] for op in ops]
        reply = await super().run(problem, ops)
        await asyncio.sleep(0.01)
        return reply

    async def live(self, problem: int, ops: list[Op], heard: Callable[[News], None]) -> Reply:
        await asyncio.sleep(0.01)
        self.ops += [op["op"] for op in ops]
        reply = await super().live(problem, ops, heard)
        await asyncio.sleep(0.01)
        return reply


def test_syncs_that_overlap_send_a_change_once() -> None:
    """Each redraw may start a sync while the last still waits for its answer. They all sent
    the change again: one Insert cell moved a sheet's cells down two rows."""
    engine = WorkerLikeEngine()
    runner = Runner(engine)
    document = Document(sessions=runner.new_session)

    async def go() -> None:
        await runner.sync(document)
        engine.ops.clear()
        document.set(digits="float3")
        await asyncio.gather(*(runner.sync(document) for _ in range(3)))

    asyncio.run(go())
    assert len(engine.ops) == 1
    assert not runner.dirty(document)


def test_an_entry_run_during_a_sync_does_not_send_its_changes_again() -> None:
    engine = WorkerLikeEngine()
    runner = Runner(engine)
    document = Document(sessions=runner.new_session)

    async def go() -> None:
        await runner.sync(document)
        engine.ops.clear()
        document.set(digits="float3")
        syncing = asyncio.ensure_future(runner.sync(document))
        await asyncio.sleep(0.005)  # the change is on its way
        await enter(runner, document, "1/3.")
        await syncing

    asyncio.run(go())
    assert len(engine.ops) == 2  # the change, then the entry
    assert engine.ops[-1] == "eval"
    assert last(document) == "0.333"


def test_one_insert_cell_moves_the_cells_down_one_row_when_syncs_overlap() -> None:
    runner = Runner(WorkerLikeEngine())
    document = Document(sessions=runner.new_session)
    document.add_page("spreadsheet")
    sheet = document.current.model
    assert isinstance(sheet, Spreadsheet)

    async def settle(times: int = 1) -> None:
        await asyncio.gather(*(runner.sync(document) for _ in range(times)))
        sheet.update()

    async def go() -> None:
        sheet.go((0, 1))
        sheet.perform(Binding("insert", "9"))
        sheet.perform(Binding("enter"))
        for _ in range(3):
            await settle()
        sheet.go((0, 1))
        sheet.perform(Binding("sheet", "insert_cell"))
        for _ in range(3):
            await settle(3)

    asyncio.run(go())
    assert {key: cell.text for key, cell in sheet.view.items() if cell.text} == {(0, 2): "9"}
