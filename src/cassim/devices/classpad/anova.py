"""The Statistics application's χ² tests and analyses of variance (no Flet; SDD-16;
FR-STAT-004), four of Calc ▸ Test's commands (`inference`).

χ² Test takes a matrix of counts; χ² GOF Test two lists and the degrees of freedom; One-Way
ANOVA a list for each group; Two-Way ANOVA a list for each cell of a table, whose size is chosen
first. The boxes, the rows' order and the graphs follow ClassPad check 6, AW1 to AW4. The sums
of squares are worked out exactly, so equal groups give exactly 0.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from fractions import Fraction

from cassim.device.wizard import Field
from cassim.devices.classpad import densities
from cassim.devices.classpad.distribution import Region
from cassim.devices.classpad.statgraph import MED_BOX, Drawn, Plot, StatGraph
from cassim.devices.classpad.statistics import number, shown

CHI, GOF = "χ² Test", "χ² GOF Test"
ONE_WAY, TWO_WAY = "One-Way ANOVA", "Two-Way ANOVA"
NAMES = (CHI, GOF, ONE_WAY, TWO_WAY)
SIZE = "size"
SIZES = (*(f"2×{b}" for b in range(2, 10)), *(f"3×{b}" for b in range(3, 7)), "4×4")
SIZE_BOX = Field(SIZE, "Data Table", SIZES[0], choices=tuple((s, s) for s in SIZES))
OFF = "Off"
_GROUPS = 6  # One-Way ANOVA's boxes, as many as the lists (four were seen: a guess)
_ERROR = "Stat Calculation"
_DIMENSION = "Dimension mismatch"
_WINDOW = 16.0  # χ² is drawn from 0 to about 16 (AW1), further for more degrees of freedom
_HEIGHT = 0.5  # and no higher, since with 1 degree of freedom the curve has no top (AW1)
_ROW = re.compile(r"\[([^\[\]]*)\]")

Rows = list[tuple[str, str]]
Table = list[list[Fraction]]


def fields(name: str, size: str, lists: Sequence[str]) -> list[Field]:
    """The command's boxes: `size` is Two-Way ANOVA's table (`2×3`)."""
    names = tuple((n, n) for n in lists)
    first = lists[0] if lists else "list1"
    if name == CHI:
        return [Field("matrix", "Matrix", "")]
    if name == GOF:
        second = lists[1] if len(lists) > 1 else first
        return [
            Field("observed", "Observed", first, choices=names),
            Field("expected", "Expected", second, choices=names),
            Field("df", "df", ""),
        ]
    if name == ONE_WAY:
        choices = ((OFF, OFF), *names)
        return [Field(f"list{n}", "List", OFF, choices=choices) for n in range(1, _GROUPS + 1)]
    return [
        Field(_cell(a, b), f"({a},{b})", first, choices=names)
        for a, b in _cells(size if size in SIZES else SIZES[0])
    ]


def _cell(a: int, b: int) -> str:
    return f"cell{a}_{b}"


def _cells(size: str) -> list[tuple[int, int]]:
    high, wide = map(int, size.split("×"))
    return [(a, b) for a in range(1, high + 1) for b in range(1, wide + 1)]


def calculate(
    name: str, size: str, values: dict[str, str], columns: dict[str, list[Fraction]]
) -> tuple[Rows, Region | Plot | None]:
    """The command's rows and its graph. Raises ValueError with a message."""

    def column(key: str) -> list[Fraction]:
        found = columns.get(values[key])
        if found is None:
            raise ValueError("Invalid data type")
        if not found:
            raise ValueError("Too few data")
        return found

    if name == CHI:
        return _chi(table(values["matrix"]))
    if name == GOF:
        return _goodness(column("observed"), column("expected"), values["df"])
    if name == ONE_WAY:
        chosen = [box.name for box in fields(ONE_WAY, "", ()) if values.get(box.name, OFF) != OFF]
        return _one_way([column(key) for key in chosen])
    return _two_way({(a, b): column(_cell(a, b)) for a, b in _cells(size)}), None


# ---- χ² ---------------------------------------------------------------------------------------


def table(text: str) -> Table:
    """A matrix of numbers as it is typed or stored: `[[10,20][30,40]]`."""
    inside = text.strip()
    if not (inside.startswith("[[") and inside.endswith("]]")):
        raise ValueError("Invalid data type")
    if _ROW.sub("", inside[1:-1]).strip(" ,"):  # something between the rows
        raise ValueError("Invalid data type")
    rows: Table = []
    for row in _ROW.findall(inside[1:-1]):
        found = [number(item.strip()) for item in row.split(",")]
        kept = [Fraction(v) for v in found if v is not None and math.isfinite(v)]
        if len(kept) != len(found):
            raise ValueError("Invalid data type")
        rows.append(kept)
    if len({len(row) for row in rows}) != 1:
        raise ValueError(_DIMENSION)
    return rows


def _chi(observed: Table) -> tuple[Rows, Region]:
    """Whether the rows and columns are independent (AW1)."""
    if len(observed) < 2 or len(observed[0]) < 2:  # noqa: PLR2004 (no degrees of freedom)
        raise ValueError(_DIMENSION)
    down = [sum(row, Fraction(0)) for row in observed]
    across = [sum(column, Fraction(0)) for column in zip(*observed, strict=True)]
    if min(*down, *across) <= 0 or min(map(min, observed)) < 0:
        raise ValueError(_ERROR)
    expected = [[r * c / sum(down) for c in across] for r in down]
    chi = sum(
        (o - e) ** 2 / e
        for seen, due in zip(observed, expected, strict=True)
        for o, e in zip(seen, due, strict=True)
    )
    rows, region = _chi_result(float(chi), (len(down) - 1) * (len(across) - 1))
    return [*rows, ("Observed", _matrix(observed)), ("Expected", _matrix(expected))], region


def _goodness(observed: list[Fraction], expected: list[Fraction], df: str) -> tuple[Rows, Region]:
    """Whether the counts fit those expected (AW2)."""
    freedom = number(df.strip())
    if freedom is None or not freedom > 0 or freedom != int(freedom):
        raise ValueError(_ERROR)
    if len(observed) != len(expected):
        raise ValueError(_DIMENSION)
    if min(expected) <= 0 or min(observed) < 0:
        raise ValueError(_ERROR)
    parts = [(o - e) ** 2 / e for o, e in zip(observed, expected, strict=True)]
    rows, region = _chi_result(float(sum(parts)), int(freedom))
    return [*rows, ("Contrib", "{" + ",".join(map(shown, parts)) + "}")], region


def _chi_result(chi: float, df: int) -> tuple[Rows, Region]:
    prob = 1 - densities.chi2_cdf(0, chi, df)
    region = Region(
        lambda x: densities.chi2_pdf(x, df),
        None,
        (0.0, max(_WINDOW, df + 4 * math.sqrt(2 * df))),
        chi,
        math.inf,
        caption=f"χ²={shown(chi)} p={shown(prob)}",
        fixed=True,
        tallest=_HEIGHT,
    )
    return [("χ²", shown(chi)), ("prob", shown(prob)), ("df", str(df))], region


def _matrix(rows: Table) -> str:
    return "[" + "".join(f"[{','.join(map(shown, row))}]" for row in rows) + "]"


# ---- analysis of variance ---------------------------------------------------------------------


def _mean(values: Sequence[Fraction]) -> Fraction:
    return sum(values, Fraction(0)) / len(values)


def _spread(values: Sequence[Fraction]) -> Fraction:
    """The sum of the squares of the distances from the mean."""
    mean = _mean(values)
    return sum(((v - mean) ** 2 for v in values), Fraction(0))


def _error(groups: Sequence[Sequence[Fraction]]) -> tuple[int, Fraction]:
    """What is left inside the groups: its degrees of freedom and sum of squares."""
    df = sum(len(group) - 1 for group in groups)
    inside = sum((_spread(group) for group in groups), Fraction(0))
    if df < 1:
        raise ValueError("Too few data")
    if inside == 0:
        raise ValueError(_ERROR)
    return df, inside


def _source(label: str, df: int, squares: Fraction, error: tuple[int, Fraction]) -> Rows:
    """One source of variation: df, MS, SS, F and p, in the device's order (AW3)."""
    mean = squares / df
    f = float(mean / (error[1] / error[0]))
    p = 1 - densities.f_cdf(0, f, df, error[0])
    return [(f"{label} df", str(df)), (f"{label} MS", shown(mean)), (f"{label} SS", shown(squares)),
            (f"{label} F", shown(f)), (f"{label} p", shown(p))]  # fmt: skip


def _error_rows(error: tuple[int, Fraction]) -> Rows:
    df, squares = error
    return [("Errdf", str(df)), ("ErrMS", shown(squares / df)), ("ErrSS", shown(squares))]


def _one_way(groups: list[list[Fraction]]) -> tuple[Rows, Plot]:
    """Whether the groups have one mean, with a box plot for each (AW3)."""
    if len(groups) < 2:  # noqa: PLR2004 (nothing to compare)
        raise ValueError("Too few data")
    error = _error(groups)
    between = _spread([v for group in groups for v in group]) - error[1]
    rows = [*_source("A", len(groups) - 1, between, error), *_error_rows(error)]
    box = StatGraph(draw=True, kind=MED_BOX)
    boxes = [Drawn(n, box, tuple(map(float, group))) for n, group in enumerate(groups, start=1)]
    return rows, Plot(boxes)


def _two_way(cells: dict[tuple[int, int], list[Fraction]]) -> Rows:
    """The rows' effect A, the columns' B and AB, what they do together (AW4). The cells must
    have as many data as each other."""
    if len({len(cell) for cell in cells.values()}) != 1:
        raise ValueError(_DIMENSION)
    error = _error(list(cells.values()))

    def between(key: Callable[[tuple[int, int]], object]) -> tuple[int, Fraction]:
        """How many groups `key` makes of the cells, and the spread of their means."""
        groups: dict[object, list[Fraction]] = {}
        for at, cell in cells.items():
            groups.setdefault(key(at), []).extend(cell)
        everything = _mean([v for cell in cells.values() for v in cell])
        spread = sum(
            (len(group) * (_mean(group) - everything) ** 2 for group in groups.values()),
            Fraction(0),
        )
        return len(groups), spread

    high, a = between(lambda at: at[0])
    wide, b = between(lambda at: at[1])
    _, whole = between(lambda at: at)
    return [
        *_source("A", high - 1, a, error),
        *_source("B", wide - 1, b, error),
        *_source("AB", (high - 1) * (wide - 1), whole - a - b, error),
        *_error_rows(error),
    ]
