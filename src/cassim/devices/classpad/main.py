"""The ClassPad's Main application, as a model (SDD-16 section 4.3; slice 8e).

The work area is a history of entry and result pairs, at most 30 as on the device. Editing an
earlier entry and pressing EXE calculates it again and then every entry below it, in order, so a
stored variable or `ans` carries down the history as it did the first time.

The maths runs on the engine (decisions 0005 and 0016): `Calculator` sends each entry with the
settings changes queued before it, and owns Cancel, which ends the engine's run and rebuilds it
from the journal of every op it accepted. Nothing here imports Flet.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import TYPE_CHECKING

from cassim.core import errors
from cassim.core.results import Kept, Result
from cassim.core.settings import updated
from cassim.device.engine import (
    Engine,
    EngineError,
    EvalOp,
    RemoteSession,
    Reply,
    eval_op,
    graph_compile_op,
    reopen_op,
    result_from,
)
from cassim.device.live import News, Said
from cassim.devices.classpad import sequences
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.dialect.syntax import closed

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from cassim.core.settings import Settings

LIMIT = 30  # pairs kept, as on the device (SDD-16 section 4.3; check 2, G5)
# An entry that fails is shown in an error dialog and stays in the entry line, not run, with no
# history line (ClassPad check 2, G3, G11, K2); this one also leaves a history line (FU8)
_GRAPH_LINE = re.compile(r"(y|r|x|xt|yt)[0-9]+")  # what a graph line defines: y1, r2, xt3
# A program is made in the Program application only: these words are CASSim's own wrapper for one
_WRAPPER = re.compile(r"\b(?:End)?Prgm\b", re.IGNORECASE)
STOP_WAIT = 0.8  # seconds: Cancel is to take effect within one (FR-EVAL-006)
IN_HISTORY_ERRORS = frozenset({"Non-Real in Calc"})


# The history's selection (the tutorials check, CT10): ▲ from the entry line selects the last
# result, ▲ again its entry, then the result above, and so on; ▼ goes back down to the entry line
ENTRY, RESULT = "entry", "result"
Chosen = tuple[int, str]  # a pair's index and ENTRY or RESULT


def moved(chosen: Chosen | None, editing: int | None, count: int, step: int) -> Chosen | None:
    """The history's selection after ▲ (`step` -1) or ▼ (+1), from `chosen`, or from the entry
    being changed (`editing`), or from the entry line (both None), in a history of `count`
    pairs. The places run entry, result, entry, result, ... then the entry line, which is
    None; ▲ at the first entry stays there."""
    if editing is not None:
        at = 2 * editing
    elif chosen is not None:
        at = 2 * chosen[0] + (chosen[1] == RESULT)
    else:
        at = 2 * count
    at = max(0, min(2 * count, at + step))
    return None if at == 2 * count else (at // 2, RESULT if at % 2 else ENTRY)


def other_format(text: str) -> str:
    """The Basic Format to show a result in for 0.5⇄½ (CT25): a decimal goes to Standard (a
    fraction), anything else to Decimal."""
    return "standard" if re.search(r"\d\.|\.\d", text) else "decimal"


def copied(text: str) -> str:
    """A result as Copy puts it on the clipboard: a matrix with commas between its rows,
    `[[1,1,0,3],[0,1,-9/2,6]]` (check 5 AN9), which Main reads back as the same matrix."""
    return text.replace("][", "],[") if text.startswith("[[") else text


def _near_fraction(text: str) -> str:
    """A decimal result as the simple fraction it rounds (`0.66666666666667` is 2/3), so
    0.5⇄½ gives the fraction the decimal was; else the text as it is (the engine makes an
    exact decimal of it)."""
    try:
        value = Fraction(text)
    except ValueError:
        return text
    near = value.limit_denominator(10_000)
    # never 0 for a small decimal: 1.6ᴇ-19 stays as it is (review)
    if near not in (0, value) and abs(near - value) <= Fraction(1, 10**12) * max(1, abs(value)):
        return f"{near.numerator}/{near.denominator}"
    return text


def _replayable(entry: str) -> bool:
    """Whether an entry can be worked out again for 0.5⇄½ without changing anything: it
    stores, defines and deletes nothing, and has no random numbers."""
    return not any(word in entry for word in ("⇒", ":=", "Define", "DelVar", "Clear", "rand"))


@dataclass
class Pair:
    """One entry and its result: the result's text, LaTeX, and error message if it failed."""

    entry: str
    text: str = ""
    latex: str = ""
    error: str | None = None
    full: str = ""  # the result at full precision: what `ans` stands for after it
    line: bool = False  # typed with Line on: the history shows it as text (check 2, K8)
    # What a program it ran left: opening the document shows this and runs nothing (NFR-SEC-002)
    kept: Kept | None = None

    def show(self, result: Result) -> None:
        self.text, self.latex, self.error = result.text, result.latex, result.error
        self.full = result.full or result.text
        self.kept = None
        if result.ran is not None:
            changes = result.ran
            self.kept = Kept(result.text, self.full, result.error, result.printed, changes)
        if sequences.has_terms(self.entry) and result.error is None:
            self.text = sequences.as_terms(self.text)  # `{aₙ=2ⁿ⁻¹}`, as typed (check 3, N13)


class Calculator:
    """One ClassPad session on an engine: entries run in order, with the settings before them.
    `beside` another it shares the engine and has variables of its own, as eActivity's pages
    have (check 7, BI1)."""

    def __init__(
        self,
        engine: Engine,
        settings: Settings | None = None,
        *,
        beside: Calculator | None = None,
        set_up: Callable[[Settings], None] | None = None,
    ) -> None:
        self.engine = engine
        self._all: list[Calculator] = beside._all if beside is not None else []
        self.session = RemoteSession(len(self._all), settings or basic_format.default_settings())
        self._all.append(self)
        self._task: asyncio.Future[Reply] | None = None
        self.set_up = set_up or self.use  # told the settings that a program has left

    @property
    def settings(self) -> Settings:
        return self.session.settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        self.session.settings = settings  # sent with the next entry

    @property
    def busy(self) -> bool:
        """Whether the engine is at work, for this one or one beside it."""
        return any(each._task is not None for each in self._all)

    def use(self, settings: Settings) -> None:
        """Settings for this one and those beside it: the status bar's are every application's."""
        for each in self._all:
            each.settings = settings

    async def _send(self, ops: list, heard: Callable[[News], None] | None = None) -> Reply:
        """Apply `ops`; with `heard` the last, an entry, is run live (`device.live`)."""
        sent, at = [*self.session.take(), *ops], self.session.id
        run = self.engine.run(at, sent) if heard is None else self.engine.live(at, sent, heard)
        self._task = asyncio.ensure_future(run)
        try:
            reply = await self._task
        finally:
            self._task = None
        self.session.accept(sent, reply)
        return reply

    async def evaluate(
        self,
        entry: str,
        *,
        keep_ans: bool = False,
        heard: Callable[[News], None] | None = None,
        traced: bool = False,
    ) -> Result:
        """`entry`'s result. Raises `asyncio.CancelledError` if Cancel ended it. A sequence's
        terms, `aₙ₊₁`, go to the engine as calls, `a(n+1)`. With `keep_ans`, `ans` stays as
        it was (the Statistics app's cells and lists are not Main's results), and no program is
        run. `heard` is told what a program shows and asks as it runs, and `say` answers it."""
        if _WRAPPER.search(entry):
            message = CLASSPAD.error_message(errors.SYNTAX)
            return Result(message, "", None, message)
        line, live = sequences.as_calls(entry), heard is not None
        op = eval_op(line, approximate=False, keep_ans=keep_ans, live=live, traced=traced)
        return await self._result(op, heard)

    async def reopen(self, entry: str, kept: Kept | None = None) -> Result:
        """`entry` of a document being opened: what a program had left is shown, not run again."""
        return await self._result(
            reopen_op(sequences.as_calls(entry), approximate=False, kept=kept)
        )

    async def put_back(self, changes: Mapping[str, str]) -> None:
        """Definitions as a program left them, by name; one with no text is deleted."""
        kept = Kept("Done", "Done", None, (), tuple(changes.items()))
        await self._result(reopen_op("", approximate=False, kept=kept))

    async def define(self, source: str) -> Result:
        """Store the Program application's file; `source` is a definition and nothing else."""
        return await self._result(eval_op(source, approximate=False))

    def say(self, said: Said) -> None:
        """A key, an answer or a Stop for the program that is running."""
        self.engine.say(said)

    async def stop(self) -> None:
        """Clear on a running program: what it has done stays done. If it is in one long step it
        cannot hear, and then the engine is ended instead."""
        running = next((each._task for each in self._all if each._task is not None), None)
        if running is None:
            return
        self.say({"kind": "stop", "text": None})
        await asyncio.wait({running}, timeout=STOP_WAIT)
        if not running.done():
            await self.cancel()

    async def _result(self, op: EvalOp, heard: Callable[[News], None] | None = None) -> Result:
        try:
            reply = await self._send([op], heard)
        except EngineError as error:
            return Result(str(error), "", None, str(error))
        found = reply["result"]
        if found is None:
            msg = "the engine sent no result"
            raise EngineError(msg)
        result = result_from(found)
        if result.setup:  # a program's SetDecimal stays (check 8, CR25)
            self._all[0].set_up(updated(self.settings, dict(result.setup)))
        return result

    async def define_graph(
        self, name: str, expression: str, variable: str = "x", second: str = ""
    ) -> tuple[str | None, str | None]:
        """Define Graph Editor entry `name` (y1…, r6, x8) as `expression` in `variable`, for
        drawing and for Main; an empty one is deleted. Returns the engine's math source, or
        None and why not. With `second` (names, separated by commas: a sequence's terms) the
        source is in them too, and nothing stays defined."""
        if not expression.strip():
            await self._send([eval_op(f"DelVar {name}", approximate=False)])
            return None, None
        try:
            reply = await self._send([graph_compile_op(name, expression, variable, second)])
        except EngineError as error:
            return None, str(error)
        self.session.graph_inbox.pop(name, None)  # the reply is read here, not from the inbox
        found = next((r for r in reply.get("graph_compiles", []) if r["name"] == name), None)
        if found is None:
            return None, "the engine sent no graph"
        return found["source"], found["error"]

    async def set_ans(self, entry: str | None) -> None:
        """Make `ans` the result of `entry` (None clears it), before a recalculation."""
        self.session.set_ans(entry)
        await self._send([])

    async def clear_variables(self, *, lines: bool = False) -> None:
        """Edit > Clear All Variables: the engine forgets every variable but keeps the functions
        made with Define (ClassPad emulator check 1, B2); the history stays. With `lines` it
        forgets a graph's lines too, as in eActivity (check 7, BI7)."""
        names = [
            row.name
            for row in self.session.variables()
            if not row.is_function or (lines and _GRAPH_LINE.fullmatch(row.name))
        ]
        if names:
            await self._send([eval_op(f"DelVar {','.join(names)}", approximate=False)])

    async def restart(self, settings: Settings) -> None:
        """A new session with `settings` and no variables, before a document is opened; those
        beside it start again too."""
        for each in self._all:
            each.session = RemoteSession(each.session.id, settings)
        await self.engine.reset({each.session.id: [] for each in self._all})

    async def cancel(self) -> bool:
        """End the run in progress; False when there is none or the engine cannot stop it."""
        running = next((each._task for each in self._all if each._task is not None), None)
        if running is None or not self.engine.cancel():
            return False
        running.cancel()
        await self.engine.reset({c.session.id: list(c.session.journal) for c in self._all})
        return True


@dataclass
class MainArea:
    """The history: pairs in order, newest last."""

    pairs: list[Pair] = field(default_factory=list)

    async def submit(
        self,
        entry: str,
        calculator: Calculator,
        *,
        line: bool = False,
        refused: bool = False,
        heard: Callable[[News], None] | None = None,
    ) -> Pair:
        """Calculate a new entry at the end of the history; `line` if typed with Line on. With
        `refused`, one that fails is not added (`IN_HISTORY_ERRORS` aside): the device shows
        the error and leaves the entry line as it was. The history keeps the entry with the
        brackets EXE closed (`factor(22/35` is `factor(22/35)`), so it is drawn as maths."""
        pair = Pair(closed(entry), line=line)
        pair.show(await calculator.evaluate(entry, heard=heard))
        if refused and pair.error is not None and pair.error not in IN_HISTORY_ERRORS:
            return pair
        self._add(pair)
        return pair

    @property
    def ans(self) -> str | None:
        """The last result, bracketed so that `-2` is not taken as `ans-2`: what `ans` is."""
        last = next((p.full for p in reversed(self.pairs) if p.error is None and p.full), None)
        return f"({last})" if last else None

    def _add(self, pair: Pair) -> None:
        self.pairs.append(pair)
        del self.pairs[:-LIMIT]

    async def edit(
        self,
        index: int,
        entry: str,
        calculator: Calculator,
        progress: Callable[[int], None] = lambda _index: None,
        heard: Callable[[News], None] | None = None,
    ) -> None:
        """Change entry `index` and calculate it and every entry below it again, in order;
        `progress` hears each index as its result arrives. `ans` starts as the result of the
        entry above it: its stored result, not its entry run again (that would repeat its stores
        and read a leading operator as `ans` from the end of the history)."""
        self.pairs[index].entry = closed(entry)
        above = [pair for pair in self.pairs[:index] if pair.error is None and pair.full]
        # Bracketed, so a result such as `-2` is not taken as `ans-2` (the ans start rule).
        await calculator.set_ans(f"({above[-1].full})" if above else None)
        for at in range(index, len(self.pairs)):
            pair = self.pairs[at]
            pair.show(await calculator.evaluate(pair.entry, heard=heard))
            progress(at)

    async def convert(self, index: int, calculator: Calculator) -> None:
        """0.5⇄½ on a selected result (the tutorials check, CT25): the result is shown again
        in the other Basic Format, a decimal as a fraction or a fraction as a decimal. The
        setting, the entry and `ans` stay as they were."""
        pair = self.pairs[index]
        if pair.error is not None or not pair.full or pair.kept is not None:
            return
        kept = calculator.settings
        wanted = other_format(pair.text)
        source = f"({_near_fraction(pair.full)})"
        if wanted == "standard" and source == f"({pair.full})" and _replayable(pair.entry):
            # no simple fraction: the entry's own exact result, √2 for 1.414213562 (check 5
            # P18), with `ans` the result above it as when it was first worked out
            above = [p.full for p in self.pairs[:index] if p.error is None and p.full]
            await calculator.set_ans(f"({above[-1]})" if above else None)
            # only while the entry still gives the decimal shown: a variable may have changed
            # since, or the entry be a change kept but never calculated (batch review)
            again = await calculator.evaluate(pair.entry)
            if again.error is None and (again.full or again.text) == pair.full:
                source = pair.entry
        calculator.settings = basic_format.settings({"format": wanted}, base=kept)
        try:
            result = await calculator.evaluate(source)
        finally:
            calculator.settings = kept
        await calculator.set_ans(self.ans)
        if result.error is None:
            pair.text, pair.latex = result.text, result.latex

    async def replay(
        self,
        entries: tuple[str, ...] | list[str],
        calculator: Calculator,
        progress: Callable[[int], None] = lambda _index: None,
        kept: Mapping[int, Kept] | None = None,
    ) -> None:
        """Replace the history with `entries`, each calculated in order (an opened document),
        but for those that ran a program: `kept` has what each of them had left."""
        self.pairs.clear()
        for at, entry in enumerate(entries):
            pair = Pair(closed(entry))
            pair.show(await calculator.reopen(entry, (kept or {}).get(at)))
            self._add(pair)
            progress(at)

    def entries(self) -> list[str]:
        return [pair.entry for pair in self.pairs]

    def kept(self) -> dict[int, Kept]:
        """What the entries that ran a program had left, by their place in `entries`."""
        return {at: pair.kept for at, pair in enumerate(self.pairs) if pair.kept is not None}

    def clear(self) -> None:
        self.pairs.clear()
