"""A page of words and 2D maths in one flow: where each thing goes, and where the cursor does.

`flow()` breaks a list of pieces (runs of text, a Math Box's input, its answer) into lines of a
given width. Maths sits in the line with the words, on their baseline, so a fraction's bar is level
with the middle of the text and the line grows to hold it (emulator check 6 run 14, CD1 to CD6).
Nothing here draws or imports Flet: a painter turns the runs into shapes, and the cursor, clicks,
the selection and the up and down arrows are arithmetic on them, as in `device/math_layout.py`.

Units are ems of the text's own size, x to the right and y down from the top of the page.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cache, lru_cache
from pathlib import Path as FilePath
from typing import Literal

from cassim.device import math_layout as ml
from cassim.device.editor import Row

type Part = Literal["text", "input", "answer"]
type Path = tuple[tuple[int, int], ...]
type Rect = tuple[float, float, float, float]  # x, y (top), width, height

MATHS = 1.2  # maths is set this much larger, or its letters look smaller than the text's
ARROW = "▶"
ARROW_WIDTH = 1.15  # the triangle between a Math Box's input and its answer, with its space
_GAP = 0.3  # either side of another mark
GAP = 0.18  # clear space above and below each line's tallest thing
_UNKNOWN = 0.6  # a character the font has not: drawn from another font
_WIDE = 0x2E80  # from here up (Chinese, Japanese, Korean) such a character is a whole em
_TOKEN = re.compile(r"[^\S\n]+|[^\s]+")
# An answer in words or a long list may break after these too, as it may have no spaces
_ANSWER_TOKEN = re.compile(r"[^\S\n]+|[^\s,;]*[,;]|[^\s,;]+")
_BREAK_AFTER = frozenset(",;+-−·*=<>≤≥≠ ")


@cache
def _metrics() -> tuple[float, float, dict[int, float]]:
    data = json.loads(FilePath(__file__).with_name("text_metrics.json").read_text(encoding="utf-8"))
    return data["ascent"], data["descent"], {int(k): v for k, v in data["advances"].items()}


def ascent() -> float:
    """How far below the top of its line the text font puts the baseline."""
    return _metrics()[0]


@lru_cache(maxsize=4096)
def text_width(text: str) -> float:
    advances = _metrics()[2]
    return sum(advances.get(ord(char), 1.0 if ord(char) >= _WIDE else _UNKNOWN) for char in text)


def mark_width(mark: str | None) -> float:
    """The room a mark has, with the space either side."""
    if not mark:
        return 0.0 if mark is None else _GAP
    return ARROW_WIDTH if mark == ARROW else ml.layout([mark]).width * MATHS + 2 * _GAP


@dataclass(frozen=True)
class Place:
    """Where the cursor can be: in a part of a block, at `pos` in its text or its maths row."""

    block: int
    part: Part = "text"
    pos: int = 0
    path: Path = ()


@dataclass(frozen=True)
class Piece:
    """Something to set: `text`, or maths when it has a `row`."""

    block: int
    part: Part = "text"
    text: str = ""
    row: Row | None = None
    # Between a Math Box's input and its answer, before the answer: ARROW, another sign, "" for a
    # space, or None for nothing
    mark: str | None = None
    closers: str = ""  # brackets Enter will add, drawn faintly after maths being typed


@dataclass
class Run:
    """A word, or a stretch of maths, set on a line. `start` and `end` are positions in its
    piece's text or root row."""

    block: int
    part: Part
    start: int
    end: int
    x: float
    width: float
    up: float
    down: float
    text: str = ""
    layout: ml.Layout | None = None
    mark: str | None = None  # its piece's mark comes first, in this run's width
    line: int = 0
    baseline: float = 0.0

    @property
    def inset(self) -> float:
        return mark_width(self.mark)

    def x_at(self, pos: int) -> float:
        """Where gap `pos` of a word is."""
        return self.x + self.inset + text_width(self.text[: max(pos - self.start, 0)])


@dataclass
class LineBox:
    top: float
    bottom: float
    baseline: float
    runs: list[Run] = field(default_factory=list)


class _Setter:
    """Puts runs on lines, starting a new one where the next does not fit."""

    def __init__(self, width: float) -> None:
        self.width = width
        self.lines: list[list[Run]] = [[]]
        self.x = 0.0

    def new_line(self) -> None:
        self.lines.append([])
        self.x = 0.0

    def put(self, run: Run, *, hangs: bool = False) -> None:
        """`hangs`: spaces may go past the edge, for the next word starts a new line."""
        if self.x and not hangs and self.x + run.width > self.width + 1e-6:
            self.new_line()
        run.x = self.x
        self.x += run.width
        self.lines[-1].append(run)


def _word(piece: Piece, start: int, text: str, *, mark: str | None = None) -> Run:
    up, down, _ = _metrics()
    width = text_width(text) + mark_width(mark)
    end = start + len(text)
    return Run(piece.block, piece.part, start, end, 0.0, width, up, down, text, mark=mark)


def _pieces_of_word(word: str, width: float) -> Iterator[str]:
    """A word too long for a line of its own, cut where each line ends."""
    held = ""
    for char in word:
        if held and text_width(held + char) > width:
            yield held
            held = ""
        held += char
    yield held


def _set_text(setter: _Setter, piece: Piece) -> None:
    mark = piece.mark
    pattern = _ANSWER_TOKEN if piece.part == "answer" else _TOKEN
    at = 0
    for number, line in enumerate(piece.text.split("\n")):
        if number:
            setter.new_line()
            at += 1
        words = list(pattern.finditer(line))
        if not words:
            setter.put(_word(piece, at, "", mark=mark), hangs=True)
            mark = None
        for found in words:
            start, word = at + found.start(), found.group()
            if word.isspace():
                setter.put(_word(piece, start, word), hangs=True)
                continue
            for cut in _pieces_of_word(word, setter.width - mark_width(piece.mark)):
                setter.put(_word(piece, start, cut, mark=mark))
                start += len(cut)
                mark = None
        at += len(line)


_KEPT = 500  # layouts kept
_layouts: dict[tuple[str, str], tuple[ml.Layout, dict[str, bool]]] = {}


def _layout(row: Row, is_defined: Callable[[str], bool], closers: str) -> ml.Layout:
    """The maths laid out, kept while it is the same: a page of boxes is set again at each key.
    With it, the names it asked about, as a name that has become defined is drawn otherwise."""
    key = (repr(row), closers)
    kept = _layouts.pop(key, None)
    if kept is None or any(is_defined(name) != was for name, was in kept[1].items()):
        asked: dict[str, bool] = {}

        def ask(name: str) -> bool:
            asked[name] = is_defined(name)
            return asked[name]

        kept = (ml.layout(row, ask, closers=closers), asked)
    _layouts[key] = kept  # last, so that the first is the longest unused
    if len(_layouts) > _KEPT:
        del _layouts[next(iter(_layouts))]
    return kept[0]


def _cuts(row: Row, width: float) -> list[tuple[int, int]]:
    """Where a row of maths too wide for a line is broken: after an operator or a comma."""
    gaps = ml.layout(row).rows[()].gaps
    cuts: list[tuple[int, int]] = []
    start = 0
    best: int | None = None
    for index, node in enumerate(row):
        if (gaps[index + 1] - gaps[start]) * MATHS > width and best is not None:
            cuts.append((start, best))
            start, best = best, None
        if isinstance(node, str) and node in _BREAK_AFTER:
            best = index + 1
    return [*cuts, (start, len(row))]


def _set_maths(setter: _Setter, piece: Piece, row: Row, is_defined: Callable[[str], bool]) -> None:
    mark = piece.mark
    room = setter.width - mark_width(mark)
    whole = _layout(row, is_defined, piece.closers)
    spans = _cuts(row, room) if whole.width * MATHS > room and len(row) > 1 else [(0, len(row))]
    for start, end in spans:
        out = whole
        if len(spans) > 1:
            closers = piece.closers if end == len(row) else ""
            out = _layout(row[start:end], is_defined, closers)
        up = max(out.height, ml.LINE_ASCENT) * MATHS
        down = max(out.depth, ml.LINE_DESCENT) * MATHS
        width = max(out.width * MATHS, 0.0 if row else 0.6) + mark_width(mark)
        run = Run(piece.block, piece.part, start, end, 0.0, width, up, down)
        run.layout, run.mark = out, mark
        setter.put(run)
        mark = None


class Flow:
    """The page as set: its lines, from the top, and the runs on each."""

    def __init__(self, lines: Sequence[list[Run]]) -> None:
        self.lines: list[LineBox] = []
        up, down, _ = _metrics()
        top = 0.0
        for number, runs in enumerate(lines):
            above = max((run.up for run in runs), default=up) + GAP
            below = max((run.down for run in runs), default=down) + GAP
            box = LineBox(top, top + above + below, top + above, runs)
            for run in runs:
                run.line, run.baseline = number, box.baseline
            self.lines.append(box)
            top = box.bottom
        self.height = top
        self.runs = [run for line in self.lines for run in line.runs]
        self.width = max((run.x + run.width for run in self.runs), default=0.0)

    # ---- the cursor ---------------------------------------------------------------------------

    def _run_at(self, place: Place) -> Run:
        """The run a place is in: at the end of a line, the start of the next."""
        at = place.path[0][0] if place.path else place.pos
        found = [r for r in self.runs if r.block == place.block and r.part == place.part]
        if not found:
            return min(self.runs, key=lambda run: abs(run.block - place.block))
        before = [run for run in found if run.start <= at]
        return before[-1] if before else found[0]

    def line_of(self, place: Place) -> int:
        return self._run_at(place).line

    def caret(self, place: Place) -> tuple[float, float, float]:
        """The cursor's x, top and bottom."""
        run = self._run_at(place)
        if run.layout is None:
            up, down, _ = _metrics()
            return run.x_at(place.pos), run.baseline - up, run.baseline + down
        path, pos = _local(place, run)
        x, top, bottom = run.layout.caret(path, pos)
        left = run.x + run.inset
        return left + x * MATHS, run.baseline + top * MATHS, run.baseline + bottom * MATHS

    def hit(self, x: float, y: float) -> Place:
        """The place a click at (x, y) means."""
        for number, line in enumerate(self.lines):
            if y < line.bottom:
                return self._on_line(number, x, y)
        return self._on_line(len(self.lines) - 1, x, y)

    def _on_line(self, number: int, x: float, y: float) -> Place:
        runs = self.lines[number].runs

        def away(run: Run) -> tuple[float, int]:
            outside = max(run.x - x, x - run.x - run.width, 0.0)
            return outside, -runs.index(run)  # of two that touch there, the later

        run = min(runs, key=away)
        if run.layout is None:
            gaps = range(run.start, run.end + 1)
            pos = min(gaps, key=lambda at: abs(run.x_at(at) - x))
            return Place(run.block, run.part, pos)
        left = run.x + run.inset
        path, pos = run.layout.hit((x - left) / MATHS, (y - run.baseline) / MATHS)
        if not path:
            return Place(run.block, run.part, pos + run.start)
        (index, slot), *rest = path
        return Place(run.block, run.part, pos, ((index + run.start, slot), *rest))

    def beside(self, place: Place, step: int) -> Place | None:
        """The place on the line above (`step` -1) or below, or None at the page's edge."""
        number = self.line_of(place) + step
        if not 0 <= number < len(self.lines):
            return None
        line = self.lines[number]
        return self._on_line(number, self.caret(place)[0], line.baseline - 0.2)

    def edge(self, place: Place, *, end: bool) -> Place:
        """Home and End: the start or end of the line the cursor is on."""
        runs = self.lines[self.line_of(place)].runs
        run = runs[-1] if end else runs[0]
        at = run.end if end else run.start
        wrapped = end and run.text.isspace() and run.line + 1 < len(self.lines)
        if wrapped and any(r.block == run.block and r.start == at for r in self.runs[1:]):
            at -= 1  # the end of a line that was broken there is before its last space
        return Place(run.block, run.part, max(at, run.start))

    # ---- what is selected ---------------------------------------------------------------------

    def selection(self, place: Place, low: int, high: int) -> list[Rect]:
        """The boxes round `low` to `high` in the text or row that `place` is in."""
        boxes: list[Rect] = []
        for run in self.runs:
            if (run.block, run.part) != (place.block, place.part):
                continue
            if place.path:  # inside a template: all of it is in one run
                index = place.path[0][0]
                if run.layout is None or not run.start <= index < run.end:
                    continue
                path, _ = _local(place, run)
                boxes += self._maths_boxes(run, path, low, high)
                continue
            first, last = max(low, run.start), min(high, run.end)
            if first >= last:
                continue
            if run.layout is not None:
                boxes += self._maths_boxes(run, (), first - run.start, last - run.start)
                continue
            line, left = self.lines[run.line], run.x_at(first)
            boxes.append((left, line.top, run.x_at(last) - left, line.bottom - line.top))
        return boxes

    @staticmethod
    def _maths_boxes(run: Run, path: Path, low: int, high: int) -> list[Rect]:
        assert run.layout is not None
        left = run.x + run.inset
        return [
            (left + x * MATHS, run.baseline + y * MATHS, width * MATHS, height * MATHS)
            for x, y, width, height in run.layout.selections(path, low, high)
        ]

    def frames(self, block: int) -> list[Rect]:
        """A Math Box's frame, one for each line it is on: round its input and its answer."""
        found: dict[int, list[Run]] = {}
        for run in self.runs:
            if run.block == block and run.part != "text":
                found.setdefault(run.line, []).append(run)
        return [
            (
                runs[0].x,
                min(run.baseline - run.up for run in runs),
                runs[-1].x + runs[-1].width - runs[0].x,
                max(run.up for run in runs) + max(run.down for run in runs),
            )
            for runs in found.values()
        ]


def _local(place: Place, run: Run) -> tuple[Path, int]:
    """A place in a row as the part of it in `run` counts it."""
    if not place.path:
        return (), max(place.pos - run.start, 0)
    (index, slot), *rest = place.path
    return ((index - run.start, slot), *rest), place.pos


def flow(
    pieces: Sequence[Piece], width: float, is_defined: Callable[[str], bool] = lambda _: False
) -> Flow:
    """Set `pieces` in lines `width` ems wide."""
    setter = _Setter(max(width, 4.0))
    for piece in pieces:
        if piece.row is None:
            _set_text(setter, piece)
        else:
            _set_maths(setter, piece, piece.row, is_defined)
    return Flow(setter.lines)
