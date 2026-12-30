"""One live run of an entry, a slice at a time (SDD-19 part 2, FR-PROG-004).

`LiveRun.advance` works for a few hundredths of a second, or until the program waits, and says what
is new; between two of them whoever drives it (the browser's engine worker, `app/worker_script.py`,
or `LocalEngine`) takes in the keys, the answers and a Stop. Everything here is JSON.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Literal, TypedDict

from cassim.core.live import SLICE, Interrupted, Live, Pause

if TYPE_CHECKING:
    from cassim.core.results import Question
    from cassim.device.engine import EngineCore, QuestionPayload, Reply

NEWS_EVERY = 0.1  # seconds between the lines sent while a program runs on: each is a redraw
_LONGEST_KEY = 1_000  # characters of a key's name
_LONGEST_ANSWER = 100_000  # and of an answer: what is past that is cut off


class Said(TypedDict):
    """What the person did: pressed a key, answered a dialog (None: cancelled it) or stopped."""

    kind: Literal["key", "answer", "stop"]
    text: str | None


class News(TypedDict):
    """What has happened since the last news, for the page to show."""

    start: int  # the shown lines from here on are `lines`
    lines: list[str]
    asks: QuestionPayload | None
    reads_keys: bool
    waits: bool  # for a key


class Update(TypedDict):
    reply: Reply | None  # the end of the run
    news: News | None
    wait: float | None  # seconds until the next `advance`; None is until something is said


def question_payload(asks: Question) -> QuestionPayload:
    """`title` only where the program gives one."""
    said: QuestionPayload = {
        "prompt": asks.prompt,
        "wants_answer": asks.wants_answer,
        "value": asks.value,
    }
    if asks.title:
        said["title"] = asks.title
    if asks.needs_answer:
        said["needs_answer"] = True
    return said


class LiveRun:
    def __init__(
        self,
        core: EngineCore,
        problem: int,
        ops: Iterable[object],
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._live = Live() if clock is None else Live(clock)
        self._steps = core.applying(problem, ops, self._live)
        self._pause = Pause()
        self._stopping = self._started = False
        self._sent_at = self._live.clock()
        self._told: tuple[object, ...] = (None, False, False, False)

    def advance(self, said: Iterable[object] = ()) -> Update:
        live = self._live
        for each in said:
            self._hear(each)
        live.due = live.clock() + SLICE
        try:
            if self._stopping and self._started:
                self._stopping = False
                self._pause = self._steps.throw(Interrupted())
            else:
                self._started = True
                self._pause = next(self._steps)
        except StopIteration as done:
            return {"reply": done.value, "news": None, "wait": None}
        pause = self._pause
        waits = pause.question is not None or pause.for_key
        return {
            "reply": None,
            "news": self._news(),
            "wait": None if waits else pause.seconds,
        }

    def close(self) -> None:
        """Give the run up where it is: whoever drives it has been cancelled."""
        self._steps.close()

    def _hear(self, raw: object) -> None:
        if not isinstance(raw, dict):
            return
        kind, text = raw.get("kind"), raw.get("text")
        if text is not None and not isinstance(text, str):
            return
        if kind == "stop":
            self._stopping = True
        elif kind == "key" and text and len(text) <= _LONGEST_KEY:
            self._live.press(text)
        elif kind == "answer" and self._pause.question is not None:
            # its dialog has closed, so it is never left unheard: the program would wait for ever
            self._live.answers.append(None if text is None else text[:_LONGEST_ANSWER])
            self._pause = Pause()  # one answer to a question

    def _news(self) -> News | None:
        """What is new. While the program runs on, only now and then."""
        live, pause = self._live, self._pause
        now = live.clock()
        told = (pause.question, live.running, live.reads_keys, pause.for_key)
        rests = pause.question is not None or pause.for_key or pause.seconds > 0
        if told == self._told:
            early = not rests and now - self._sent_at < NEWS_EVERY
            if early or live.changed_from is None:
                return None
        start = len(live.printed) if live.changed_from is None else live.changed_from
        self._sent_at, self._told, live.changed_from = now, told, None
        question = pause.question
        return {
            "start": start,
            "lines": live.printed[start:],
            "asks": None if question is None else question_payload(question),
            "reads_keys": live.reads_keys,
            "waits": pause.for_key,
        }
