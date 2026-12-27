"""Runs entries on the engine and owns Cancel (decisions 0005 and 0016).

The device model is synchronous, so a Calculator on a `RemoteSession` only queues an entry
(`Calculator.pending`). The app calls `Runner.evaluate` to send it to the `Engine` and finish it,
and `Runner.cancel` to stop a run: the engine is replaced and rebuilt from the journals of every
`RemoteSession` the runner has made, so Problems, variables and functions survive.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import TYPE_CHECKING

from cassim.core.results import Question, Result
from cassim.core.settings import Settings
from cassim.device.engine import (
    Engine,
    EngineError,
    Op,
    RemoteSession,
    Reply,
    eval_op,
    reopen_op,
    trace_from,
)
from cassim.doc.serialize import parse, replay_steps

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.device.live import News
    from cassim.devices.nspire.pages.calculator import Calculator
    from cassim.doc.document import Document, PageTypes


STOP_WAIT = 0.8  # seconds: Cancel is to take effect within one (FR-EVAL-006)


class Status(StrEnum):
    IDLE = "idle"
    BUSY = "busy"
    RESTARTING = "restarting"  # a Cancel is rebuilding the engine


class Runner:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.status = Status.IDLE
        self.sessions: list[RemoteSession] = []  # every one made, so a rebuild keeps them all
        self._task: asyncio.Future[Reply | None] | None = None
        self.on_news: Callable[[], None] = lambda: None  # a live program has shown something
        self._sending = asyncio.Lock()  # one send at a time (`_send`)

    def new_session(self, settings: Settings) -> RemoteSession:
        """The `Document` session factory."""
        session = RemoteSession(len(self.sessions), settings)
        self.sessions.append(session)
        return session

    def retain(self, document: Document) -> None:
        """Forget the sessions of Problems that were closed, so a rebuild replays only live ones."""
        live = {id(p.session) for p in document.problems}
        self.sessions = [s for s in self.sessions if id(s) in live]

    @property
    def idle(self) -> bool:
        return self.status is Status.IDLE

    # ---- running ----------------------------------------------------------------------------

    async def _send(
        self, session: RemoteSession, *ops: Op, heard: Callable[[News], None] | None = None
    ) -> Reply | None:
        """Send the session's queued ops, then `ops`, and take the engine's changes; None if
        there is nothing to send. Queued ops stay queued until the reply, so a second send
        meanwhile would send them again, and an Insert cell sent twice inserts two: it waits,
        then sends only what is still queued. With `heard` the last op is run live."""
        async with self._sending:
            sent = [*session.take(), *ops]
            if not sent:
                return None
            if heard is None:
                reply = await self.engine.run(session.id, sent)
            else:
                reply = await self.engine.live(session.id, sent, heard)
            session.accept(sent, reply)
            return reply

    async def evaluate(self, calculator: Calculator) -> bool:
        """Send the Calculator's pending entry to the engine and finish it. False if cancelled."""
        pending = calculator.pending
        session = calculator.session
        if pending is None or not isinstance(session, RemoteSession):
            return True
        line, approximate = pending.text, pending.approximate
        if pending.opening:
            entry = reopen_op(line, approximate=approximate, kept=pending.kept)
        else:
            entry = eval_op(line, approximate=approximate, traced=pending.traced, live=True)
        self.status = Status.BUSY

        def heard(news: News) -> None:
            calculator.hear(news, self.engine.say)
            self.on_news()

        live = None if pending.opening else heard
        self._task = asyncio.ensure_future(self._send(session, entry, heard=live))
        try:
            reply = await self._task
        except asyncio.CancelledError:
            calculator.pending = None  # the entry stays in the editor, as typed
            return False
        except EngineError as error:
            calculator.finish(Result(str(error), "", None, str(error)), pending.text, False)
            return True
        finally:
            calculator.stop_live()
            self._task = None
            if self.status is Status.BUSY:
                self.status = Status.IDLE
        found = None if reply is None else reply["result"]
        if found is None:  # an eval op always has a result; a crashed engine has none
            msg = "the engine sent no result"
            raise EngineError(msg)
        asks, ran = found["asks"], found["ran"]
        calculator.take(
            Result(
                found["text"],
                found["latex"],
                None,
                found["error"],
                found["full"],
                tuple(found["warnings"]),
                found["hint"],
                found["unread"],
                tuple(found["printed"]),
                None if asks is None else Question(asks["prompt"], asks["wants_answer"]),
                None if ran is None else tuple((name, source) for name, source in ran),
                trace_from(found.get("trace")),
            ),
            pending,
        )
        return True

    def dirty(self, document: Document) -> bool:
        """Whether a settings change has not reached the engine yet."""
        return any(
            isinstance(p.session, RemoteSession) and p.session.outbox for p in document.problems
        )

    async def sync(self, document: Document) -> None:
        """Send queued settings changes, so the variable list is redrawn in the new format."""
        for problem in document.problems:
            session = problem.session
            if isinstance(session, RemoteSession) and session.outbox:
                await self._send(session)

    # ---- a live program ---------------------------------------------------------------------

    async def stop(self) -> None:
        """Stop the program that is running, as Break does: what it has done stays done. If it is
        in one long step it cannot hear, and after a second the engine is ended instead."""
        task = self._task
        if task is None or self.status is not Status.BUSY:
            return
        self.engine.say({"kind": "stop", "text": None})
        await asyncio.wait({task}, timeout=STOP_WAIT)
        if self._task is task and not task.done():
            await self.cancel()

    # ---- cancel -----------------------------------------------------------------------------

    async def cancel(self) -> bool:
        """Stop the run in progress. False when there is none or the engine cannot be stopped."""
        if self.status is not Status.BUSY or not self.engine.cancel():
            return False
        self.status = Status.RESTARTING
        if self._task is not None:
            self._task.cancel()
        try:
            await self.engine.reset({s.id: list(s.journal) for s in self.sessions})
        finally:
            self.status = Status.IDLE
        return True

    # ---- loading ----------------------------------------------------------------------------

    async def load(self, text: str, types: PageTypes) -> Document:
        """`loads` for a remote engine: replay the document's entries through it."""
        steps = replay_steps(parse(text), types, self.new_session)
        while True:
            try:
                calculator = next(steps)
            except StopIteration as done:
                return done.value
            if not await self.evaluate(calculator):
                msg = "loading was cancelled"
                raise asyncio.CancelledError(msg)
