"""Trace tables built from a recorded run (docs/pseudocode/trace-tables.md).

Both layouts are views of the same `Step` list: building one never re-runs the program, and each
takes a `cursor` (number of steps shown) so the table fills in as the student steps forwards.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, fields, is_dataclass, replace

from cassim.runtime.pseudocode import arith
from cassim.runtime.pseudocode.settings import Settings
from cassim.runtime.pseudocode.steps import RunResult, Step
from cassim.runtime.pseudocode.tree import (
    Define,
    For,
    ForEach,
    If,
    Program,
    RepeatTimes,
    RepeatUntil,
    Stmt,
    While,
)

TICK, CROSS = "✔", "✘"


@dataclass(frozen=True, slots=True)
class VerticalRow:
    step: int
    line: int
    cells: dict[str, str]  # variable -> value, only where it changed
    calc: str
    conditions: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class VerticalTable:
    variables: list[str]
    conditions: list[str] = field(default_factory=list)
    rows: list[VerticalRow] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class VerticalSelection:
    """Columns requested in a vertical trace view."""

    variables: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HorizontalRow:
    line: int
    code: str
    cells: list[str]  # one per column


@dataclass(slots=True)
class HorizontalTable:
    columns: list[str]
    rows: list[HorizontalRow] = field(default_factory=list)


_MOST_COLUMNS = 1_000  # passes that a table with a column for each can show


def _show(value: object, settings: Settings) -> str:
    return arith.format_value(value, settings, minus=arith.MINUS)


def calc_text(step: Step) -> str:
    """The Calcs / Output cell of a step."""
    if step.cond is not None:
        return f"{step.cond[0]} is {'true' if step.cond[1] else 'false'}"
    if step.output is not None:
        return step.output
    return call_text(step)


def call_text(step: Step) -> str:
    """A step's calculation; a call with a value shows it, as `f(2) → 4`."""
    if step.kind == "call" and step.returned is not None:
        return f"{step.calc} → {step.returned}"
    return step.calc


def _shown(result: RunResult, cursor: int | None) -> list[Step]:
    end = len(result.steps) if cursor is None else cursor
    return [s for s in result.steps[:end] if s.kind != "halt"]


def vertical(
    result: RunResult, settings: Settings, *, cursor: int | None = None, max_depth: int = 0
) -> VerticalTable:
    """One row per executed line; a variable cell is filled only on the row where it changes.

    `max_depth` 0 shows top-level lines only (a function call is one row); a larger value also
    shows the lines run inside functions. A call row shows no variables: the values it starts
    its parameters with belong to the call (its window), not to the program here.
    """
    steps = [
        replace(s, changes=()) if s.kind == "call" and s.depth == max_depth else s
        for s in _shown(result, cursor)
        if s.depth <= max_depth
    ]
    return _vertical_table(steps, settings)


def step_over_stops(result: RunResult) -> list[int]:
    """The cursors the main table's Step stops at: one per top-level row, each taking in the
    lines run inside a call on that row (they are examined in the call's window)."""
    shown = [s for s in result.steps if s.kind != "halt"]
    top = [s.index for s in shown if s.depth == 0]
    return [*top[1:], len(shown)] if top else []


def call_steps(result: RunResult, call: int, *, cursor: int | None = None) -> list[Step]:
    """The lines run directly inside the call recorded as step `call`, up to `cursor`.

    Lines of calls made from inside it are left out; each of those has its own `call` step."""
    shown = _shown(result, cursor)
    if not 0 <= call < len(shown) or shown[call].kind != "call":
        return []
    depth = shown[call].depth
    inside: list[Step] = []
    for s in shown[call + 1 :]:
        if s.depth <= depth:
            break
        if s.depth == depth + 1:
            inside.append(s)
    return inside


def call_table(
    result: RunResult,
    settings: Settings,
    call: int,
    *,
    cursor: int | None = None,
    rows: int | None = None,
) -> VerticalTable:
    """The vertical trace of one function call, as `vertical` draws the top level; `rows`
    keeps only the call's first rows, as its dialog steps through them.

    A call made from inside it is one row whose parameters are left out: they belong to that
    call's own table, not to this call's variables."""
    inside = call_steps(result, call, cursor=cursor)
    steps = [
        replace(s, changes=()) if s.kind == "call" else s
        for s in (inside if rows is None else inside[: max(rows, 0)])
    ]
    return _vertical_table(steps, settings)


def call_parameters(result: RunResult, call: int, settings: Settings) -> str:
    """`n = 1, k = 2`: the values the call recorded as step `call` started with."""
    if not 0 <= call < len(result.steps) or result.steps[call].kind != "call":
        return ""
    return ", ".join(f"{c.name} = {_show(c.new, settings)}" for c in result.steps[call].changes)


def _find_define(body: list[Stmt], name: str) -> Define | None:
    for stmt in body:
        if isinstance(stmt, Define) and stmt.name == name:
            return stmt
        inside = fields(stmt) if is_dataclass(stmt) else ()
        for value in (getattr(stmt, f.name) for f in inside):
            if isinstance(value, list):
                found = _find_define(value, name)
                if found is not None:
                    return found
    return None


def function_source(program: Program, name: str) -> list[tuple[int, str]]:
    """The lines of the function `name` as written: (line number, text), from `define` to its
    `end` (the first line indented no deeper than `define`)."""
    define = _find_define(program.body, name)
    if define is None or not 1 <= define.line <= len(program.lines):
        return []
    lines = program.lines

    def indent(text: str) -> int:
        return len(text) - len(text.lstrip())

    start = define.line
    found = [(start, lines[start - 1])]
    for number in range(start + 1, len(lines) + 1):
        text = lines[number - 1]
        if text.strip() and indent(text) <= indent(lines[start - 1]):
            if text.strip().lower().startswith("end"):
                found.append((number, text))
            break
        found.append((number, text))
    while len(found) > 1 and not found[-1][1].strip():
        found.pop()
    return found


def _vertical_table(steps: list[Step], settings: Settings) -> VerticalTable:
    table = VerticalTable([])
    for s in steps:
        for c in s.changes:
            if c.name not in table.variables:
                table.variables.append(c.name)
        if s.cond is not None and s.cond[0] not in table.conditions:
            table.conditions.append(s.cond[0])
    for s in steps:
        cells = {c.name: _show(c.new, settings) for c in s.changes}
        conditions = {s.cond[0]: "true" if s.cond[1] else "false"} if s.cond is not None else {}
        table.rows.append(VerticalRow(s.index, s.line, cells, calc_text(s), conditions))
    return table


def vertical_choices(
    result: RunResult, settings: Settings, *, max_depth: int = 0
) -> VerticalSelection:
    """The variable and condition columns available for one recorded run."""
    table = vertical(result, settings, max_depth=max_depth)
    return VerticalSelection(tuple(table.variables), tuple(table.conditions))


def selected_vertical(
    result: RunResult,
    settings: Settings,
    selection: VerticalSelection,
    *,
    cursor: int | None = None,
    max_depth: int = 0,
) -> VerticalTable:
    """A vertical table containing only selected variable and condition columns."""
    table = vertical(result, settings, cursor=cursor, max_depth=max_depth)
    variables = [name for name in table.variables if name in selection.variables]
    chosen_conditions = {
        key.partition(": ")[2] if ": " in key else key for key in selection.conditions
    }
    conditions = [name for name in table.conditions if name in chosen_conditions]
    rows = [
        VerticalRow(
            row.step,
            row.line,
            {name: value for name, value in row.cells.items() if name in selection.variables},
            row.calc,
            {name: value for name, value in row.conditions.items() if name in chosen_conditions},
        )
        for row in table.rows
    ]
    return VerticalTable(variables, conditions, rows)


def _lines(stmts: list[Stmt], in_loop: bool, out: set[tuple[int, bool]]) -> None:
    for s in stmts:
        out.add((s.line, in_loop))
        match s:
            case If():
                for _, body, line in s.branches:
                    out.add((line, in_loop))
                    _lines(body, in_loop, out)
                if s.orelse is not None:
                    out.add((s.else_line, in_loop))
                    _lines(s.orelse, in_loop, out)
            case While() | For() | ForEach() | RepeatTimes():
                _lines(s.body, True, out)
            case RepeatUntil():
                _lines(s.body, True, out)
                out.add((s.until_line, True))
            case Define():
                _lines(s.body, in_loop, out)
            case _:
                pass


def _source_lines(stmts: list[Stmt]) -> list[tuple[int, bool]]:
    found: set[tuple[int, bool]] = set()
    _lines(stmts, False, found)
    return sorted(found)


def _region(program: Program, loop_line: int) -> tuple[list[Stmt], str]:
    """The function that holds the loop (and its name), or the whole program if at top level."""
    for s in program.body:
        if isinstance(s, Define) and any(line == loop_line for line, _ in _source_lines(s.body)):
            return [s], s.name
    return [s for s in program.body if not isinstance(s, Define)], ""


def horizontal(
    result: RunResult,
    program: Program,
    settings: Settings,
    *,
    cursor: int | None = None,
    compact: bool = False,
) -> HorizontalTable | None:
    """The desk-check layout, or None when the run has more than one loop or a nested loop.

    Columns are Init, then one per loop pass (the last holds the final failing test and anything
    after the loop). Rows are the source lines of the function holding the loop, or of the program.
    `compact` (Simon, 2026-12-20) heads the passes 1, 2, 3 instead of Loop 1, Loop 2, and gives
    a pass only what the row's code does not already say: a value, not `total ← 6`, and ✓ or ✗
    for a test. Init gets the values too (Simon, 2026-12-20), but keeps each test's worked text,
    and a line that sets two variables keeps their names.
    """
    if not result.horizontal_eligible or result.loop_body_runs > _MOST_COLUMNS:
        return None
    looped = [s for s in result.steps if s.kind != "halt" and s.loop is not None]
    if not looped:
        return None
    assert looped[0].loop is not None
    region, function = _region(program, looped[0].loop[0])
    return _horizontal_table(
        _shown(result, cursor),
        _shown(result, None),
        region,
        function,
        program=program,
        settings=settings,
        compact=compact,
    )


def call_horizontal(  # noqa: PLR0913
    result: RunResult,
    program: Program,
    settings: Settings,
    call: int,
    *,
    cursor: int | None = None,
    compact: bool = False,
) -> HorizontalTable | None:
    """The desk-check layout of one function call (its window), as `horizontal` lays out the
    run: None unless the call's own lines run exactly one loop, once, with none inside it.
    The `define` row's Init holds the call and the values its parameters start with."""

    def own(upto: int | None = None) -> list[Step]:
        """The call's own lines. A call made inside it is left out: its parameters belong to
        that call, and the line that makes it shows the value it gave."""
        return [s for s in call_steps(result, call, cursor=upto) if s.kind != "call"]

    every = own()
    loops = [s.loop for s in every if s.loop is not None]
    numbers = [number for _, number in loops]
    if len(set(numbers)) > _MOST_COLUMNS:
        return None
    # one loop, run once: its pass numbers never go back to an earlier one
    if len({line for line, _ in loops}) != 1 or numbers != sorted(numbers):
        return None
    function = result.steps[call].function
    define = _find_define(program.body, function)
    if define is None:
        return None
    # The call fills the define row's Init; the loop it was made in is its caller's.
    start = replace(result.steps[call], loop=None)
    return _horizontal_table(
        [start, *own(cursor)],
        [start, *every],
        [define],
        function,
        program=program,
        settings=settings,
        compact=compact,
    )


def _horizontal_table(  # noqa: PLR0913
    steps: list[Step],
    every: list[Step],
    region: list[Stmt],
    function: str,
    *,
    program: Program,
    settings: Settings,
    compact: bool,
) -> HorizontalTable:
    """Init, then a column per pass of the loop in `region` (in `function`): `steps` are those
    reached, `every` those of the whole run (or call)."""
    passes = max(s.loop[1] for s in every if s.loop is not None)
    columns = ["Init", *(str(n) if compact else f"Loop {n}" for n in range(1, passes + 1))]
    define_line = region[0].line if function else 0
    cells = _pass_cells(
        steps,
        function,
        define_line,
        passes,
        lambda step, column: _cell(step, settings, values=compact, marks=compact and column > 0),
    )
    # Lines the whole run executes: a pass that did not run one of them skipped it.
    whole = _pass_cells(every, function, define_line, passes, lambda s, _: _cell(s, settings))
    executed = {line for line, _ in whole}
    # A pass the cursor has not finished is not yet skipped: (skip) waits until it is done.
    reached = max((column for _, column in cells), default=0)
    # Once the cursor is on a line after the loop, its last pass is finished too.
    past_loop = _after_loop(steps, function)
    done = len(columns) if len(steps) == len(every) or past_loop else reached
    table = HorizontalTable(columns)
    for line, in_loop in _source_lines(region):
        row = []
        for column in range(len(columns)):
            texts = cells.get((line, column))
            if texts:
                row.append("; ".join(texts))
            elif in_loop and 0 < column < done and line in executed:
                row.append("(skip)")
            else:
                row.append("")
        table.rows.append(HorizontalRow(line, program.lines[line - 1].strip(), row))
    return table


def _pass_cells(
    steps: list[Step],
    function: str,
    define_line: int,
    passes: int,
    word: Callable[[Step, int], str],
) -> dict[tuple[int, int], list[str]]:
    """(line, column) -> what the line did in that column: Init 0, then one per pass, as
    `word` words a step in a column."""
    cells: dict[tuple[int, int], list[str]] = {}
    seen_loop = False
    for s in steps:
        if s.function != function:
            continue
        if s.loop is not None:
            column, seen_loop = s.loop[1], True
        else:
            column = passes if seen_loop else 0
        text = word(s, column)
        line = define_line if s.kind == "call" and define_line else s.line  # a call fills `define`
        if text:
            cells.setdefault((line, column), []).append(text)
    return cells


def _after_loop(steps: list[Step], function: str) -> bool:
    """Whether `steps` reach a step after the loop (in `function`): the loop is over."""
    seen_loop = False
    for s in steps:
        if s.function != function or s.kind == "halt":
            continue
        if s.loop is not None:
            seen_loop = True
        elif seen_loop:
            return True
    return False


def _cell(step: Step, settings: Settings, *, values: bool = False, marks: bool = False) -> str:
    """What a step shows in its column: with `values`, a value alone for one variable set (the
    row's code names it); with `marks`, ✓ or ✗ alone for a test."""
    if step.cond is not None:
        mark = TICK if step.cond[1] else CROSS
        return mark if marks else f"{step.cond[0]} {mark}"
    if step.output is not None:
        return step.output
    if values and step.kind != "call" and len(step.changes) == 1:
        return _show(step.changes[0].new, settings)  # the row's code names the variable
    changes = "; ".join(f"{c.name} ← {_show(c.new, settings)}" for c in step.changes)
    if step.kind == "call":
        return f"{call_text(step)}; {changes}" if changes else call_text(step)
    return changes or step.calc
