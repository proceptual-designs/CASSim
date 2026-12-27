"""The colours of a sheet's cells: Color ▸ Fill color and Text color (FR-SHEET-001).

A colour is one of the theme's graph colours, by name, so it suits every theme. It is given to a
cell, a whole row or a whole column, and the last one given is what shows. The colours belong to
the page, as its column widths do: the engine knows nothing of them. They move with their cells
when rows, columns or cells are put in or taken out, and Copy, Cut and Fill take them along
(emulator run 14, R14-BV5).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from cassim.sheet.refs import COLUMNS, ROWS

type Key = tuple[int, int]
type Kind = Literal["fill", "text"]
type Block = dict[tuple[Kind, int, int], str]

KINDS: tuple[Kind, ...] = ("fill", "text")
EVERY = -9  # as a key's row, the whole column; as its column, the whole row
NONE = ""  # no colour: a cell can have none in a column that has one
PALETTE = (
    ("graph_blue", "Blue"),
    ("graph_red", "Red"),
    ("graph_magenta", "Magenta"),
    ("graph_green", "Green"),
    ("graph_orange", "Orange"),
    ("graph_brown", "Brown"),
)
TOKENS = frozenset(token for token, _ in PALETTE)


class SheetColours:
    """Looking a cell up tries its own colour, then its row's, then its column's. `paint` keeps
    that order true to which was given last."""

    def __init__(self) -> None:
        self._given: dict[Kind, dict[Key, str]] = {"fill": {}, "text": {}}

    def __bool__(self) -> bool:
        return any(self._given.values())

    def of(self, kind: Kind, column: int, row: int) -> str:
        given = self._given[kind]
        for key in ((column, row), (EVERY, row), (column, EVERY)):
            if key in given:
                return given[key]
        return NONE

    def paint(self, kind: Kind, span: tuple[int, int, int, int], token: str) -> None:
        """Colour a block: (left, top, right, bottom). One that takes in every row is a block of
        whole columns, and one that takes in every column is a block of whole rows."""
        given = self._given[kind]
        left, top, right, bottom = span
        if (top, bottom) == (1, ROWS):
            rows = [row for column, row in given if column == EVERY]
            for column in range(left, right + 1):
                self._drop(given, lambda key, c=column: key[0] == c)
                given[(column, EVERY)] = token
                given.update({(column, row): token for row in rows})
        elif (left, right) == (0, COLUMNS - 1):
            for row in range(top, bottom + 1):
                self._drop(given, lambda key, r=row: key[1] == r)
                given[(EVERY, row)] = token
        else:
            for column in range(left, right + 1):
                given.update({(column, row): token for row in range(top, bottom + 1)})

    @staticmethod
    def _drop(given: dict[Key, str], which: Callable[[Key], bool]) -> None:
        for key in [key for key in given if which(key)]:
            del given[key]

    # ---- moving with the cells -------------------------------------------------------------------

    def _move(self, place: Callable[[Key], Key | None]) -> None:
        for kind, given in self._given.items():
            moved = {place(key): token for key, token in given.items()}
            self._given[kind] = {
                key: token
                for key, token in moved.items()
                if key is not None and key[0] < COLUMNS and key[1] <= ROWS
            }

    def shift(self, what: str, column: int, row: int, by: Literal[1, -1]) -> None:
        """A row, column or cell was put in (`by` 1) or taken out (-1) at `column`, `row`."""

        def along(at: int, start: int) -> int | None:
            if at == EVERY or at < start:
                return at
            return None if by < 0 and at == start else at + by

        def place(key: Key) -> Key | None:
            c: int | None = key[0]
            r: int | None = key[1]
            if what == "column":
                c = along(key[0], column)
            elif what == "row" or key[0] == column:
                r = along(key[1], row)
            return None if c is None or r is None else (c, r)

        self._move(place)

    def move_column(self, start: int, to: int) -> None:
        order = list(range(COLUMNS))
        order.insert(to, order.pop(start))
        now = {was: at for at, was in enumerate(order)}
        self._move(lambda key: (now.get(key[0], key[0]), key[1]))

    # ---- copying ---------------------------------------------------------------------------------

    def taken(self, span: tuple[int, int, int, int]) -> Block:
        """A block's colours, for Copy: (kind, columns across, rows down) to the colour."""
        left, top, right, bottom = span
        return {
            (kind, c - left, r - top): token
            for kind in KINDS
            if self._given[kind]
            for c in range(left, right + 1)
            for r in range(top, bottom + 1)
            if (token := self.of(kind, c, r))
        }

    def put(self, block: Block, source: tuple[int, int], target: tuple[int, int, int, int]) -> None:
        """Give the cells of `target` a block's colours, the block (`source` wide and high)
        repeated to fill it. A cell copied with no colour takes the colour off."""
        left, top, right, bottom = target
        for kind in KINDS:
            for c in range(left, min(right, COLUMNS - 1) + 1):
                for r in range(top, min(bottom, ROWS) + 1):
                    at = (kind, (c - left) % source[0], (r - top) % source[1])
                    token = block.get(at, NONE)
                    if self.of(kind, c, r) != token:
                        self._given[kind][(c, r)] = token

    # ---- keeping ---------------------------------------------------------------------------------

    def copy(self) -> SheetColours:
        found = SheetColours()
        found._given = {kind: dict(given) for kind, given in self._given.items()}
        return found

    def dump(self) -> dict[str, list[list[Any]]]:
        return {
            kind: [[c, r, token] for (c, r), token in sorted(given.items())]
            for kind, given in self._given.items()
            if given
        }

    @classmethod
    def load(cls, data: object) -> SheetColours:
        """From a file; what is not a colour here is left out."""
        found = cls()
        for kind in KINDS:
            rows = data.get(kind) if isinstance(data, dict) else None
            for item in rows if isinstance(rows, list) else ():
                match item:
                    case [int(c), int(r), str(token)] if token in TOKENS or token == NONE:
                        if (c == EVERY or 0 <= c < COLUMNS) and (r == EVERY or 1 <= r <= ROWS):
                            found._given[kind][(c, r)] = token
        return found
