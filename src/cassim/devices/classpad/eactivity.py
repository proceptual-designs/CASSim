"""The eActivity application's page (UG ch. 10; check 6 AY2): rows of text and calculations,
and strips that hold another application's work. Without the screen.

A calculation row is worked out by the engine as Main's history is, `ans` being the result of
the calculation above it; changing one works out those below it again. A strip keeps its
application's own document part, so what is done in it never touches the application itself.
Nothing here imports Flet or SymPy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from cassim.devices.classpad.dialect.syntax import closed
from cassim.devices.classpad.main import Calculator, Pair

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
            row.result = None

    def unworked(self) -> bool:
        """Whether a calculation has no result yet (a document just opened)."""
        return any(r.kind == CALC and r.text.strip() and r.result is None for r in self.rows)

    async def work_out(
        self, first: int, calculator: Calculator, progress: Callable[[], None] = lambda: None
    ) -> None:
        """The calculations from row `first` down, in order, each with the result above it as
        `ans`. A row that is changed meanwhile, or has gone, is left without a result."""
        rows = list(self.rows)
        above = [r.result for r in rows[:first] if r.kind == CALC and r.result is not None]
        ans = next((p.full for p in reversed(above) if p.error is None and p.full), None)
        for row in rows[first:]:
            if row.kind != CALC:
                continue
            row.result = None
            entry = row.text
            if not entry.strip():
                continue
            # Bracketed, so a result such as `-2` is not taken as `ans-2` (as in `MainArea.edit`)
            await calculator.set_ans(f"({ans})" if ans else None)
            pair = Pair(closed(entry))
            pair.show(await calculator.evaluate(entry))
            if row.text == entry and row.kind == CALC:
                row.result = pair
            if pair.error is None and pair.full:
                ans = pair.full
            progress()

    def to_dict(self) -> dict[str, object]:
        rows = [row.to_dict() for row in self.rows]
        return {} if rows == [Row().to_dict()] else {"rows": rows}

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
        return cls(found or [Row()])
