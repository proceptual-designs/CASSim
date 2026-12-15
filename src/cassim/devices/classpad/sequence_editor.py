"""The Sequence application's model: the Sequence Editor, its table and its graph (UG ch. 6).

The editor has two tabs. Recursive holds `aₙ₊₁`, `bₙ₊₁` and `cₙ₊₁` (or `aₙ₊₂`… with Type's
two-term types), each with its first terms under it (`a₀=0`); Explicit holds `aₙE`, `bₙE` and
`cₙE`, formulas in n. A ticked line goes into the table, n from Sequence Table Input's Start
to its End, and into the graph. Besides the ordered pair table the toolbar makes four tables
that check a sequence's kind (UG p. 126): arithmetic adds `Dfrn` (aₙ - aₙ₋₁), geometric `Quot`
(aₙ ÷ aₙ₋₁), progression of difference `Dfrn` and the `Quot` of the Dfrns, and Fibonacci
`Sum` (aₙ₋₁ + aₙ), or with Σdisplay On only `Σaₙ` (ClassPad check 5 AK3); a first row with
nothing before it is `Undefined`. The table kinds are chosen from the ▼ beside the toolbar's
table button, which makes the table at once (AK3). With ◆ ▸ Σdisplay On each
line's column is followed by `Σaₙ`, the running sum of its terms from the first term, a₀ or
a₁, even when the table starts later (ClassPad check 5 AK4 and Example 0601: Σaₙ of
1, 1, 2, 3, 5 is 1, 2, 4, 7, 12).

A formula goes to the engine with its terms renamed (`aₙ`, `aₙ₊₁` to `seqa0`, `seqa1`) and
comes back as one math source in n and the six terms (`compile_many_source`), so the table is
worked out here, in floats, as Graph & Table's is (`number_table`).

From the emulator: the editor at first and after Clear All (check 2, S0c and S0d; check 4,
P10): `aₙ₊₁` Type `a₀`, `a₀=b₀=c₀=0`, nothing ticked; the table starts at n = 1 and ends at 5.
Sequence Table Input takes any numbers; the table checks them when it is made ("Invalid Table
Input Value" for Start 3, End 1), a Start of 1.5 starts it at n = 2, Start may be 0 and End
2000 makes 2000 rows (ClassPad check 5 AK5). Guesses [TBC]: the check tables' columns when
two lines are ticked (each line's after it, after its Σ column); an Explicit line's Σ summed
from n = 0; a negative Start, or an End past 9999 (CASSim's
own limit), is an Invalid Table Input Value; the graph's default window. Nothing here imports
Flet or SymPy.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction

from cassim.devices.classpad.graph_table import Scales, axes
from cassim.devices.classpad.number_table import Column
from cassim.graph.sampling import Viewport, Window, automatic_tick_step
from cassim.graph.scene import Dots, Layer, Polyline, Scene, Shape, Stroke

RECURSIVE, EXPLICIT = "Recursive", "Explicit"
TABS = (RECURSIVE, EXPLICIT)
NAMES = ("a", "b", "c")
_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


@dataclass(frozen=True)
class Kind:
    """A recursion type (Type menu): the term it gives (`₊₁` or `₊₂`) and its first n."""

    label: str
    ahead: int  # 1 for aₙ₊₁, 2 for aₙ₊₂
    first: int  # the first term's n: a₀ or a₁

    def head(self, name: str) -> str:
        """The line's term: `aₙ₊₁`."""
        return f"{name}ₙ₊{str(self.ahead).translate(_SUB)}"

    def starts(self, name: str) -> tuple[str, ...]:
        """The first terms' names: `a₀`, or `a₁` and `a₂`."""
        return tuple(f"{name}{str(self.first + k).translate(_SUB)}" for k in range(self.ahead))


KINDS = (
    Kind("aₙ₊₁Type a₀", 1, 0),
    Kind("aₙ₊₁Type a₁", 1, 1),
    Kind("aₙ₊₂Type a₀,a₁", 2, 0),
    Kind("aₙ₊₂Type a₁,a₂", 2, 1),
)

# The table kinds: the toolbar's ordered pair table and the four that check a sequence
ORDERED, ARITHMETIC, GEOMETRIC, DIFFERENCE, FIBONACCI = (
    "ordered",
    "arithmetic",
    "geometric",
    "difference",
    "fibonacci",
)
TABLE_KINDS = {
    ORDERED: "Ordered pair table",
    ARITHMETIC: "Arithmetic sequence table",
    GEOMETRIC: "Geometric sequence table",
    DIFFERENCE: "Progression of difference table",
    FIBONACCI: "Fibonacci sequence table",
}
TABLE_INPUT = "Sequence Table Input"
# End's greatest value: a recursion works out every term up to End on each refresh, so a huge
# End would hold up the app (the device made 2000 rows: check 5 AK5; its own limit [TBC])
MOST_END = 9999
UNDEFINED = "Undefined"
# The device's messages (ClassPad check 5 AK5)
NO_SEQUENCES = "No Sequences Selected"
BAD_TABLE_INPUT = "Invalid Table Input Value"
BAD_TERM = "Invalid Data Type"  # a line with a variable not its own (`bₙ₊₁=x`: AK9)

# A formula's terms as the engine's names for them, and the order they are compiled in after
# n: aₙ, aₙ₊₁, bₙ, bₙ₊₁, cₙ, cₙ₊₁ (x is n, then y, z, u, v, w and s: `ARGUMENTS`)
TERMS = tuple((f"{name}ₙ₊₁", f"seq{name}1") for name in NAMES) + tuple(
    (f"{name}ₙ", f"seq{name}0") for name in NAMES
)
PARAMETERS = ",".join(f"seq{name}{k}" for name in NAMES for k in (0, 1))
COUNT = 7  # n and the six terms
_TERM = re.compile("|".join(re.escape(term) for term, _ in TERMS))


def engine_formula(formula: str) -> str:
    """`formula` with its terms as the engine's names: `2aₙ+n` is `2×seqa0+n`. A name met by a
    letter, digit or bracket is joined to it with ×, so `naₙ` stays a product."""
    names = dict(TERMS)
    pieces: list[str] = []
    end = 0
    for match in _TERM.finditer(formula):
        pieces.append(formula[end : match.start()])
        before = "".join(pieces)[-1:]
        after = formula[match.end() : match.end() + 1]
        name = names[match.group()]
        if before.isalnum() or before == ")":
            name = "×" + name
        if (after.isalnum() or after == "(") and not _TERM.match(formula, match.end()):
            name += "×"
        pieces.append(name)
        end = match.end()
    pieces.append(formula[end:])
    return "".join(pieces)


def number(text: str) -> float | None:
    """A first term typed as a number (`2.5`, `-1`, `1/2`); None for one the engine must work
    out (`√2`)."""
    text = text.strip().replace("−", "-")
    try:
        return float(Fraction(text))
    except ValueError, ZeroDivisionError:
        return None


@dataclass
class Line:
    """One sequence on a tab: its formula, whether it is ticked, and (Recursive) its first
    terms as typed and as numbers. `compiled` is the formula as a function of n and the six
    terms, or None (empty, or the engine refused it: `error`)."""

    name: str
    formula: str = ""
    ticked: bool = False
    starts: list[str] = field(default_factory=lambda: ["0", "0"])
    values: list[float | None] = field(default_factory=lambda: [0.0, 0.0])
    compiled: Callable[..., float] | None = field(default=None, repr=False, compare=False)
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {"formula": self.formula, "ticked": self.ticked, "starts": list(self.starts)}

    @classmethod
    def from_dict(cls, name: str, raw: dict[str, object]) -> Line:
        starts = raw.get("starts")
        kept = [str(s) for s in starts][:2] if isinstance(starts, list) else []
        kept += ["0"] * (2 - len(kept))
        return cls(
            name,
            str(raw.get("formula", "")),
            bool(raw.get("ticked", False)),
            kept,
            [number(s) for s in kept],
        )


@dataclass
class SequenceEditor:
    """Both tabs, the recursion type, Sequence Table Input and the table's kind."""

    tab: str = RECURSIVE
    kind: Kind = KINDS[0]
    recursive: list[Line] = field(default_factory=lambda: [Line(n) for n in NAMES])
    explicit: list[Line] = field(default_factory=lambda: [Line(n) for n in NAMES])
    start: float = 1
    end: float = 5
    table: str = ORDERED
    sigma: bool = False  # ◆ ▸ Σdisplay

    def lines(self, tab: str | None = None) -> list[Line]:
        return self.recursive if (tab or self.tab) == RECURSIVE else self.explicit

    def head(self, line: Line, tab: str | None = None) -> str:
        """A line's name as the editor shows it: `aₙ₊₁` or `aₙE`."""
        if (tab or self.tab) == RECURSIVE:
            return self.kind.head(line.name)
        return f"{line.name}ₙE"

    def column_name(self, line: Line) -> str:
        """The table's head for a line: `aₙ` (Recursive) or `aₙE` (UG p. 126)."""
        return f"{line.name}ₙ" if self.tab == RECURSIVE else f"{line.name}ₙE"

    def ticked(self) -> list[Line]:
        return [line for line in self.lines() if line.ticked and line.formula.strip()]

    def ns(self) -> list[int]:
        """The table's n: the whole numbers from Start to End (none when they will not do)."""
        if table_input_error(self.start, self.end):
            return []
        return list(range(math.ceil(self.start), math.floor(self.end) + 1))

    def terms(self) -> dict[str, dict[int, float | None]]:
        """Every line's terms on the tab shown, from the first n up to End: a recursion's
        lines step together, so `bₙ` may be in `aₙ₊₁`'s formula."""
        if self.tab == EXPLICIT:
            return {
                line.name: {n: _call(line.compiled, n, ()) for n in self.ns()}
                for line in self.explicit
            }
        kind = self.kind
        found: dict[str, dict[int, float | None]] = {}
        for line in self.recursive:
            found[line.name] = (
                {kind.first + k: line.values[k] for k in range(kind.ahead)}
                if line.formula.strip()
                else {}
            )
        last = max(self.ns(), default=kind.first)
        for n in range(kind.first + kind.ahead, last + 1):
            before = n - kind.ahead  # the formula's n
            given: list[float | None] = []
            for name in NAMES:
                given.extend((found[name].get(before), found[name].get(before + 1)))
            for line in self.recursive:
                if line.formula.strip():
                    found[line.name][n] = _call(line.compiled, before, given)
        return found

    def sums(self) -> dict[str, dict[int, float | None]]:
        """Every line's running sums (Σdisplay): each term added to those before it, from the
        first term (a₀ or a₁; on the Explicit tab the first n from 0 where the formula is
        defined, so 1/n adds from n = 1 [TBC] AP27); Undefined after an Undefined term."""
        terms = self.terms()
        if self.tab == EXPLICIT:
            last = max(self.ns(), default=0)
            for line in self.explicit:
                values = {n: _call(line.compiled, n, ()) for n in range(last + 1)}
                first = next((n for n, value in values.items() if value is not None), last + 1)
                terms[line.name] = {n: value for n, value in values.items() if n >= first}
        found: dict[str, dict[int, float | None]] = {}
        for name, values in terms.items():
            total: float | None = 0.0
            found[name] = sums = {}
            for n in sorted(values):
                value = values[n]
                total = None if total is None or value is None else total + value
                sums[n] = total
        return found

    def columns(self) -> list[Column]:
        """The table: n, then each ticked line's terms, its Σ column (Σdisplay On) and its
        check columns after it."""
        ns = self.ns()
        table = [Column("n", tuple(float(n) for n in ns))]
        terms = self.terms()
        sums = self.sums() if self.sigma else {}
        for line in self.ticked():
            values = [terms[line.name].get(n) for n in ns]
            name = self.column_name(line)
            table.append(Column(name, tuple(values)))
            if self.sigma:
                table.append(Column("Σ" + name, tuple(sums[line.name].get(n) for n in ns)))
            if not (self.sigma and self.table == FIBONACCI):  # Σaₙ in Sum's place (AK3)
                table.extend(_checks(self.table, values))
        return table

    def points(self, *, sigma: bool = False) -> list[tuple[int, list[tuple[float, float]]]]:
        """Each ticked line's (n, term) points, or with `sigma` its (n, Σ) points, those that
        are real numbers, with the line's number (1 for a, 2 for b, 3 for c: its colour)."""
        terms = self.sums() if sigma else self.terms()
        found = []
        for line in self.ticked():
            pairs = [(float(n), terms[line.name].get(n)) for n in self.ns()]
            kept = [(n, value) for n, value in pairs if value is not None]
            found.append((NAMES.index(line.name) + 1, kept))
        return found

    def to_dict(self) -> dict[str, object]:
        return {
            "tab": self.tab,
            "kind": KINDS.index(self.kind),
            "recursive": [line.to_dict() for line in self.recursive],
            "explicit": [line.to_dict() for line in self.explicit],
            "start": self.start,
            "end": self.end,
            "table": self.table,
            "sigma": self.sigma,
        }

    @classmethod
    def from_dict(cls, raw: object) -> SequenceEditor:
        if not isinstance(raw, dict) or not raw:
            return cls()
        kind = raw.get("kind", 0)
        start, end = _number(raw.get("start"), 1), _number(raw.get("end"), 5)
        editor = cls(
            tab=str(raw.get("tab")) if raw.get("tab") in TABS else RECURSIVE,
            kind=KINDS[kind] if isinstance(kind, int) and 0 <= kind < len(KINDS) else KINDS[0],
            start=start,
            end=end,
            table=str(raw.get("table")) if raw.get("table") in TABLE_KINDS else ORDERED,
            sigma=raw.get("sigma") is True,
        )
        for tab in TABS:
            kept = raw.get(tab.lower())
            if isinstance(kept, list):
                lines = editor.lines(tab)
                for at, line in enumerate(kept[: len(NAMES)]):
                    if isinstance(line, dict):
                        lines[at] = Line.from_dict(NAMES[at], line)
        return editor


def _number(value: object, default: float) -> float:
    """A document's Start or End: a finite number, else `default`."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return default
    return value if math.isfinite(value) else default


def _call(
    compiled: Callable[..., float] | None, n: int, given: Sequence[float | None]
) -> float | None:
    """A formula's value at `n` with the six terms `given` (nan for those not known)."""
    if compiled is None:
        return None
    terms = [math.nan if value is None else value for value in given]
    terms += [math.nan] * (COUNT - 1 - len(terms))
    try:
        value = float(compiled(float(n), *terms))
    except ArithmeticError, ValueError, TypeError:
        return None
    return value if math.isfinite(value) else None


def _checks(kind: str, values: list[float | None]) -> list[Column]:
    """A check table's columns for one line's terms (UG p. 126)."""
    if kind == ARITHMETIC:
        return [Column("Dfrn", _pairwise(values, _minus))]
    if kind == GEOMETRIC:
        return [Column("Quot", _pairwise(values, _over))]
    if kind == DIFFERENCE:
        differences = _pairwise(values, _minus)
        return [Column("Dfrn", differences), Column("Quot", _pairwise(list(differences), _over))]
    if kind == FIBONACCI:
        return [Column("Sum", _pairwise(values, _plus))]
    return []


def _pairwise(
    values: list[float | None], step: Callable[[float, float], float | None]
) -> tuple[float | None, ...]:
    """Each value with the one before it (`step(before, value)`); the first is Undefined."""
    found: list[float | None] = [None]
    for before, value in itertools.pairwise(values):
        found.append(None if before is None or value is None else step(before, value))
    return tuple(found[: len(values)])


def _minus(before: float, value: float) -> float:
    return value - before


def _plus(before: float, value: float) -> float:
    return value + before


def _over(before: float, value: float) -> float | None:
    return None if before == 0 else value / before


def table_input_error(start: float | None, end: float | None) -> str:
    """Why the table cannot be made from Sequence Table Input's Start and End, or "". The
    dialog takes any numbers; this is asked when the table is made (check 5 AK5)."""
    if start is None or end is None or not math.isfinite(start) or not math.isfinite(end):
        return BAD_TABLE_INPUT
    if start < 0 or end > MOST_END or math.ceil(start) > math.floor(end):
        return BAD_TABLE_INPUT
    return ""


# ---- the graph ----------------------------------------------------------------------------------

CONNECT, PLOT = "connect", "plot"
DEFAULT_WINDOW = Window(0.0, 6.0, -1.0, 10.0)  # [TBC] AK6


@dataclass
class SequenceGraph:
    """The graph window: each ticked line's points, joined (Connect) or not (G-Plot)."""

    style: str = CONNECT
    window: Window = DEFAULT_WINDOW
    scales: Scales = field(default_factory=Scales)

    def fit(self, points: list[tuple[int, list[tuple[float, float]]]]) -> None:
        """Zoom Auto: a window that holds every point, with a margin."""
        xs = [x for _, pairs in points for x, _ in pairs]
        ys = [y for _, pairs in points for _, y in pairs]
        if not xs:
            return
        x_min, x_max = _padded(min(xs), max(xs))
        y_min, y_max = _padded(min(ys), max(ys))
        self.window = Window(x_min, x_max, y_min, y_max)
        self.scales = Scales(automatic_tick_step(x_min, x_max), automatic_tick_step(y_min, y_max))

    def scene(
        self,
        points: list[tuple[int, list[tuple[float, float]]]],
        width: float,
        height: float,
        *,
        label_size: float = 12.0,
    ) -> Scene:
        window = self.window
        viewport = Viewport(window, width, height)
        shapes: list[Shape] = []
        for number, pairs in points:
            paint = f"curve{number}"
            screen = tuple(window.to_screen(x, y, width, height) for x, y in pairs)
            if self.style == CONNECT and len(screen) > 1:
                shapes.append(Polyline(screen, Stroke(paint, 1.5)))
            if screen:
                shapes.append(Dots(screen, paint, 3))
        layers = (
            axes(viewport, self.scales, label_size=label_size),
            Layer("curves", tuple(shapes)),
        )
        return Scene(width, height, layers)


def _padded(low: float, high: float) -> tuple[float, float]:
    if high <= low:
        pad = abs(low) * 0.1 or 1.0
        return low - pad, high + pad
    pad = (high - low) * 0.1
    return low - pad, high + pad
