"""The eActivity application's page (UG ch. 10; check 6 AY2): rows of text and calculations,
and strips that hold another application's work. Without the screen.

A calculation row is worked out by the engine as Main's history is, `ans` being the result of
the calculation above it; changing one works out those below it again. A strip keeps its
application's own document part, so what is done in it never touches the application itself.
The page and its strips have variables of their own, apart from Main's (check 7, BI1).
Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from cassim.core.results import NOT_RUN
from cassim.devices.classpad.dialect.syntax import closed
from cassim.devices.classpad.main import IN_HISTORY_ERRORS, Calculator, Pair

TITLE = "eActivity"
TEXT, CALC, STRIP = "text", "calc", "strip"
MOST_ROWS = 200
NOTES = "notes"
# The strips built, by the name the document keeps: each one's title on the Insert menu
STRIPS = {
    "graph": "Graph",
    "graph_editor": "Graph Editor",
    "spreadsheet": "Spreadsheet",
    NOTES: "Notes",
    "conics": "Conics Editor",
    "diffeq": "DiffEqGraph Editor",
    "financial": "Financial",
    "numsolve": "NumSolve",
    "sequence": "Sequence Editor",
    "verify": "Verify",
}


@dataclass
class Row:
    """A row: its text (a strip's is its title), a calculation's result once it is worked out,
    and a strip's application and work."""

    kind: str = CALC
    text: str = ""
    bold: bool = False
    result: Pair | None = None
    app: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    failed: bool = field(default=False, compare=False)  # worked out, with an error and no result

    def to_dict(self) -> dict[str, object]:
        kept: dict[str, object] = {"kind": self.kind, "text": self.text}
        if self.bold:
            kept["bold"] = True
        if self.kind == STRIP:
            kept |= {"app": self.app, "data": self.data}
        return kept


@dataclass
class Page:
    """The eActivity open: at least one row."""

    rows: list[Row] = field(default_factory=lambda: [Row()])
    # The Graph strip opened last: its lines are the page's y1, … (check 7, BI7)
    graph: Row | None = field(default=None, compare=False)
    # What its strips stored (the Spreadsheet's Export, NumSolve's letters), by name: no row
    # makes these again
    stored: dict[str, str] = field(default_factory=dict)
    defined: bool = field(default=False, compare=False)  # both in the engine, since it opened

    def insert(self, at: int, row: Row) -> int:
        """`row` after row `at`, or in its place if that is empty; where it is now."""
        old = self.rows[at]
        if old.kind != STRIP and not old.text.strip():
            self.rows[at] = row
            return at
        if len(self.rows) >= MOST_ROWS:
            return at
        self.rows.insert(at + 1, row)
        return at + 1

    def delete(self, at: int) -> int:
        """Row `at` gone; the row the cursor goes to."""
        del self.rows[at]
        self.rows = self.rows or [Row()]
        return max(at - 1, 0)

    def convert(self, at: int) -> None:
        """A text row to a calculation row, or back (UG p. 173)."""
        row = self.rows[at]
        if row.kind != STRIP:
            row.kind = CALC if row.kind == TEXT else TEXT
            row.result, row.failed = None, False

    def unworked(self) -> bool:
        """Whether a calculation has no result yet (a document just opened)."""
        return any(
            r.kind == CALC and r.text.strip() and r.result is None and not r.failed
            for r in self.rows
        )

    def block_end(self, at: int) -> int:
        """Where EXE in calculation row `at` stops working out: the next text row, or the end
        (check 7, BI3)."""
        after = range(at + 1, len(self.rows))
        return next((n for n in after if self.rows[n].kind == TEXT), len(self.rows))

    def after_block(self, at: int) -> int:
        """The row the cursor goes to after EXE in calculation row `at`: the one after the last
        that is worked out, a new one if that is not an empty calculation row."""
        worked = range(at, self.block_end(at))
        last = max((n for n in worked if self._calculates(self.rows[n])), default=at)
        if last + 1 < len(self.rows) and self.rows[last + 1].kind == CALC:
            return last + 1
        return self.below(last, Row())

    @staticmethod
    def _calculates(row: Row) -> bool:
        return row.kind == CALC and bool(row.text.strip())

    def below(self, at: int, row: Row) -> int:
        """`row` after row `at`, even an empty one; where it is, or `at` when the page is full."""
        if len(self.rows) >= MOST_ROWS:
            return at
        self.rows.insert(at + 1, row)
        return at + 1

    async def work_out(
        self,
        first: int,
        calculator: Calculator,
        progress: Callable[[], None] = lambda: None,
        end: int | None = None,
        *,
        opening: bool = False,
    ) -> tuple[Row, str] | None:
        """The calculations from row `first` down to `end`, in order, each with the result above
        it as `ans`. A row that is changed meanwhile, or has gone, is left without a result, and
        so is one with an error: the first of those is given back, with its error. While a
        document is `opening`, a row that would run a program or code is left `Not run`."""
        rows = list(self.rows)[:end]
        failure: tuple[Row, str] | None = None
        above = [r.result for r in rows[:first] if r.kind == CALC and r.result is not None]
        ans = next((p.full for p in reversed(above) if p.error is None and p.full), None)
        for row in rows[first:]:
            if row.kind != CALC:
                continue
            row.result, row.failed = None, False
            entry = row.text
            if not entry.strip():
                continue
            # Bracketed, so a result such as `-2` is not taken as `ans-2` (as in `MainArea.edit`)
            await calculator.set_ans(f"({ans})" if ans else None)
            pair = Pair(closed(entry))
            work = calculator.reopen if opening else calculator.evaluate
            pair.show(await work(entry))
            if row.text == entry and row.kind == CALC:
                if pair.error is None or pair.error in IN_HISTORY_ERRORS:
                    row.result = pair
                else:
                    row.failed = True
                    failure = failure or (row, pair.error)
            if pair.text == NOT_RUN:
                ans = None
            elif pair.error is None and pair.full:
                ans = pair.full
            progress()
        return failure

    def to_dict(self) -> dict[str, object]:
        rows = [row.to_dict() for row in self.rows]
        if rows == [Row().to_dict()] and not self.stored:
            return {}
        last = next((n for n, row in enumerate(self.rows) if row is self.graph), None)
        kept: dict[str, object] = {"rows": rows}
        if last is not None:
            kept["graph"] = last
        if self.stored:
            kept["stored"] = dict(self.stored)
        return kept

    @classmethod
    def from_dict(cls, raw: object) -> Page:
        """A document's page; a row of a kind CASSim does not know becomes text."""
        rows = raw.get("rows") if isinstance(raw, dict) else None
        found: list[Row] = []
        for kept in rows[:MOST_ROWS] if isinstance(rows, list) else ():
            if not isinstance(kept, dict):
                continue
            row = Row(TEXT, str(kept.get("text") or ""), bold=kept.get("bold") is True)
            app, data = kept.get("app"), kept.get("data")
            if kept.get("kind") == CALC:
                row.kind = CALC
            elif kept.get("kind") == STRIP and app in STRIPS:
                row.kind, row.app = STRIP, str(app)
                row.data = data if isinstance(data, dict) else {}
            found.append(row)
        last = raw.get("graph") if isinstance(raw, dict) else None
        graph = found[last] if isinstance(last, int) and 0 <= last < len(found) else None
        stored = raw.get("stored") if isinstance(raw, dict) else None
        return cls(
            found or [Row()],
            graph if graph is not None and graph.kind == STRIP else None,
            {
                name: text
                for name, text in (stored.items() if isinstance(stored, dict) else ())
                if isinstance(name, str) and name.isidentifier() and isinstance(text, str)
            },
        )
