"""The split-screen table of a Graphs page (PLAN.md M4 slice 4e, FR-GRAPH-002).

As the emulator showed it (graphs2, graphs3 D17 and D28, graphs5 R5-H12, graphs6 R6-D6): ctrl+T,
or Menu > 7 Table > 1 Split-screen Table, splits the page into the graph on the left and a table
on the right, and the table has the focus. Its columns are `x` and one for each function, headed
`f1(x):=` with the expression under it. The rows start at Table Start and go up by Table Step;
Up from the first row shows the rows before it, with no limit. Right from the last function
column asks which function to add. With the table focused, Menu has the table's own menu
(1 Actions, 2 Table). ctrl+T again, or Table > Remove Table, closes it and leaves the window as it
was.

A parametric graph's table has `t` and its x1(t) and y1(t) (emulator run 13, AB8); a polar
graph's, θ and r1(θ), was not tried there. A table has one independent variable, so choosing a
graph of another kind starts it again with that graph's columns.

On a Lists & Spreadsheet page ctrl+T, or Menu > 5 Table > 1, shows the same table over the
sheet, of the functions on the Problem's Graphs pages; ctrl+T goes back.

Not built: Independent and Dependent set to Ask (typing x values), Edit Expression. The device
shows whole numbers as `1.` in the table even in Automatic; CASSim does too.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from cassim.device.menu import MenuItem
from cassim.device.wizard import Field, Wizard
from cassim.graph.zoom import parse_window_value

if TYPE_CHECKING:
    from collections.abc import Mapping

    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs
    from cassim.doc.document import Problem

DIGITS = 7  # significant digits a table cell shows: a column's width (1.682942, run 5 R5-H12)
CHOOSE_MENU = "graph_table_choose"
MENU = "menu_graph_table"


@dataclass
class GraphTable:
    """What the table shows and where its cursor is. Row `n` is x = start + n·step."""

    columns: list[str] = field(default_factory=list)  # function names, in order
    start: float = 0.0
    step: float = 1.0
    top: int = 0  # the first row on show
    row: int = 0  # the cursor's row
    column: int = 1  # the cursor's column: 0 is x, 1 the first function
    rows_shown: int = 8  # set by the view from its height
    focused: bool = True  # the table has the keys, not the graph

    def x(self, row: int) -> float:
        return self.start + row * self.step

    def dump(self) -> dict[str, Any]:
        return {"columns": list(self.columns), "start": self.start, "step": self.step}

    @classmethod
    def load(cls, data: object) -> GraphTable | None:
        if not isinstance(data, dict):
            return None
        columns = data.get("columns")
        start, step = _number(data.get("start")), _number(data.get("step"))
        if not isinstance(columns, list) or not all(isinstance(name, str) for name in columns):
            return None
        if start is None or step is None or step == 0:
            return None
        return cls(list(columns), start, step, focused=False)


def _number(value: object) -> float | None:
    """A saved number, or None if it is not one."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def number_text(value: float | None) -> str:
    """A table cell: up to `DIGITS` significant digits, and a point after a whole number
    (`1.`, `-0.5`, `1.682942`, `1.5ᴇ12`), as the device's table shows them."""
    if value is None or not math.isfinite(value):
        return "undef"
    if value == 0:
        return "0."
    exponent = math.floor(math.log10(abs(value)))
    if exponent >= DIGITS or exponent < -4:  # noqa: PLR2004 (below 0.0001: exponent form)
        mantissa, _, power = f"{value:.{DIGITS - 1}e}".partition("e")
        return f"{mantissa.rstrip('0')}ᴇ{int(power)}"
    text = f"{value:.{max(DIGITS - 1 - exponent, 0)}f}".rstrip("0")
    return text if "." in text else f"{text}."


def _has_values(entry: FunctionEntry) -> bool:
    """Whether the table can show it: a function entered, one still being compiled included."""
    from cassim.devices.nspire.pages.graphs import PLOTTING  # noqa: PLC0415

    return bool(entry.kind == "function" and entry.expression and entry.error in ("", PLOTTING))


def _tabled(entry: FunctionEntry) -> bool:
    """Whether the table beside the graph can show it: a function, or a parametric or polar
    graph entered (`_has_values`: a spreadsheet page's table shows functions alone)."""
    if entry.kind in ("parametric", "polar"):
        return bool(entry.expression) and (entry.drawn or not entry.error)
    return _has_values(entry)


def _found(graphs: Graphs, name: str) -> tuple[FunctionEntry, int] | None:
    """The graph a column belongs to and which of its rules it is: `y1` is x1's second."""
    for entry in graphs.functions:
        if name in entry.names and _tabled(entry):
            return entry, entry.names.index(name)
    return None


def variable(graphs: Graphs) -> str:
    """The first column's heading: x, or t or θ for parametric or polar graphs."""
    names = graphs.table.columns if graphs.table is not None else []
    found = next((place for name in names if (place := _found(graphs, name)) is not None), None)
    return "x" if found is None else found[0].variable


def plotted(graphs: Graphs) -> list[str]:
    """What a new table shows: every function with a definition, hidden or not (run 6 R6-D6:
    f1 hidden is still listed), or every parametric or polar graph when the entry line was last
    on one, or the page has no function."""
    shown = [entry for entry in graphs.functions if _tabled(entry)]
    kinds = [entry.kind for entry in shown]
    if not kinds:
        return []
    last = graphs.functions[graphs.active_index].kind if graphs.functions else ""
    kind = last if last in kinds else "function" if "function" in kinds else kinds[0]
    return [name for entry in shown if entry.kind == kind for name in entry.names]


def can_open(graphs: Graphs) -> bool:
    """Menu > 7 Table is greyed while nothing the table can show is defined (graphs D1)."""
    return bool(plotted(graphs))


def toggle(graphs: Graphs) -> None:
    """ctrl+T: open the table beside the graph, or close it. The window is left as it was."""
    if graphs.table is not None:
        graphs.table = None
    elif can_open(graphs):
        graphs.table = GraphTable(plotted(graphs))


NO_FUNCTIONS = "Enter a function on a Graphs page first: the table shows its values."


def problem_functions(problem: Problem) -> list[FunctionEntry]:
    """The functions entered on a Problem's Graphs pages, each name once, by number."""
    from cassim.devices.nspire.pages.graphs import graphs_of  # noqa: PLC0415

    found = {
        entry.name: entry
        for page in problem.apps
        if (graphs := graphs_of(page)) is not None
        for entry in graphs.functions
        if _has_values(entry)
    }
    return sorted(found.values(), key=lambda entry: int(entry.name[1:]))


def for_sheet(problem: Problem, kept: Graphs | None = None) -> Graphs | None:
    """Menu > 5 Table > 1 Switch to table on a Lists & Spreadsheet page (Data run 8): the
    table of the Problem's functions, or None if it has none. `kept` is the one already open,
    given the functions as they are now. They are the Graphs pages' own, not copies."""
    from cassim.devices.nspire.pages.graphs import Graphs  # noqa: PLC0415

    functions = problem_functions(problem)
    if not functions:
        return None
    graphs = kept or Graphs(problem.session)
    graphs.functions = functions
    if graphs.table is None:
        graphs.table = GraphTable([entry.name for entry in functions])
    names = {entry.name for entry in functions}
    graphs.table.columns = [name for name in graphs.table.columns if name in names]
    graphs.table.focused = True
    return graphs


def value(graphs: Graphs, name: str, x: float) -> float | None:
    found = _found(graphs, name)
    if found is None:
        return None
    entry, part = found
    rule = entry.compiled if entry.kind == "function" else (*entry.traced, None, None)[part]
    if rule is None:
        return None
    try:
        result = graphs.exact(entry, x) if entry.sampled is not None else float(rule(x))
    except ArithmeticError, TypeError, ValueError:
        return None
    return result if math.isfinite(result) else None


_BRACKETED_POWER = re.compile(r"\^\(([\w.]+)\)")


def expression(graphs: Graphs, name: str) -> str:
    """A function's definition as its column's header shows it: `4-x^2`, not the `4-x^(2)` the
    entry line keeps for a power typed with its template."""
    entry = next((item for item in graphs.functions if name in item.names), None)
    if entry is None:
        return ""
    return _BRACKETED_POWER.sub(r"^\1", entry.texts[entry.names.index(name)])


def cells(graphs: Graphs) -> list[tuple[str, list[str]]]:
    """The rows on show: each x and the functions' values there."""
    table = graphs.table
    if table is None:
        return []
    rows = []
    for row in range(table.top, table.top + table.rows_shown):
        x = table.x(row)
        rows.append(
            (number_text(x), [number_text(value(graphs, name, x)) for name in table.columns])
        )
    return rows


def selected_text(graphs: Graphs) -> str:
    """What the line under the table shows: the value in the cursor's cell."""
    table = graphs.table
    if table is None:
        return ""
    x = table.x(table.row)
    if table.column == 0 or table.column > len(table.columns):
        return number_text(x)
    return number_text(value(graphs, table.columns[table.column - 1], x))


def _show(table: GraphTable) -> None:
    """Scroll as little as keeps the cursor's row on show."""
    if table.row < table.top:
        table.top = table.row
    elif table.row >= table.top + table.rows_shown:
        table.top = table.row - table.rows_shown + 1


def scroll(graphs: Graphs, rows: int) -> None:
    """A drag or the wheel over the table: the rows move, and the cursor stays on show."""
    table = graphs.table
    if table is None or not rows:
        return
    table.top += rows
    table.row = min(max(table.row, table.top), table.top + table.rows_shown - 1)


def key(graphs: Graphs, binding: Binding) -> bool:
    """A key while the table has the focus. False if it is not the table's."""
    table = graphs.table
    if table is None or not table.focused:
        return False
    action = binding.action
    if action in ("up", "down"):
        table.row += -1 if action == "up" else 1
        _show(table)
    elif action == "left":
        table.column = max(table.column - 1, 0)
    elif action == "right":
        if table.column >= len(table.columns):
            table.column = len(table.columns) + 1  # a new column: its function is asked for
            return False  # the caller opens the chooser
        table.column += 1
    else:
        return action in ("escape", "enter")  # nothing to type or close in the table
    return True


def wants_choice(graphs: Graphs) -> bool:
    """The cursor went right past the last column: the chooser opens for a new one."""
    table = graphs.table
    return table is not None and table.column > len(table.columns)


def choose(graphs: Graphs, name: str) -> None:
    """3 Choose…: the cursor's column shows `name` instead; past the last, a new column."""
    table = graphs.table
    found = _found(graphs, name)
    if table is None or found is None:
        return
    if table.columns and found[0].variable != variable(graphs):
        table.columns[:] = found[0].names  # another independent variable: a new table
        table.column = found[1] + 1
        table.top = table.row = 0
        return
    if table.column > len(table.columns) or table.column == 0:
        table.columns.append(name)
        table.column = len(table.columns)
    else:
        table.columns[table.column - 1] = name


def delete_column(graphs: Graphs) -> None:
    """2 Delete Column: the cursor's function column goes (the x column stays)."""
    table = graphs.table
    if table is None or not 1 <= table.column <= len(table.columns):
        return
    del table.columns[table.column - 1]
    table.column = max(min(table.column, len(table.columns)), 1 if table.columns else 0)


def tap(graphs: Graphs, row: int, column: int) -> None:
    """A tap on a cell (`row` from the top on show) puts the cursor there and the focus in the
    table."""
    table = graphs.table
    if table is None:
        return
    table.focused = True
    table.row = table.top + max(row, 0)
    table.column = min(max(column, 0), len(table.columns))


def settings_wizard(graphs: Graphs) -> Wizard:
    """5 Edit Table Settings…: the dialog `Table` (graphs2 D17, run 6 R6-D6). Independent and
    Dependent are Auto; Ask is not built."""
    table = graphs.table or GraphTable()
    auto = (("auto", "Auto"),)
    return Wizard(
        "Table",
        (
            Field("start", "Table start", number_text(table.start)),
            Field("step", "Table step", number_text(table.step)),
            Field("independent", "Independent", "auto", choices=auto),
            Field("dependent", "Dependent", "auto", choices=auto),
        ),
        steps=lambda values: [_settings_binding(values)],
        check=settings_problems,
    )


def _settings_binding(values: Mapping[str, str]) -> Binding:
    from cassim.device.keys import Binding  # noqa: PLC0415

    start = parse_window_value(values.get("start", "0"))
    step = parse_window_value(values.get("step", "1"))
    return Binding("graphs", f"table_settings:{start!r},{step!r}")


def settings_problems(values: Mapping[str, str]) -> list[str]:
    problems = []
    for name, label in (("start", "Table start"), ("step", "Table step")):
        try:
            number = parse_window_value(values.get(name, ""))
        except ValueError:
            problems.append(f"{label}: enter a number")
            continue
        if name == "step" and number == 0:
            problems.append("Table step: enter a number other than 0")
    return problems


def apply_settings(graphs: Graphs, argument: str) -> None:
    table = graphs.table
    if table is None:
        return
    start, step = (float(part) for part in argument.split(","))
    if math.isfinite(start) and math.isfinite(step) and step != 0:
        table.start, table.step = start, step
        table.top = table.row = 0


def perform(graphs: Graphs, argument: str) -> bool:
    """The table's own `graphs` actions. False if `argument` is not one."""
    verb, _, rest = argument.partition(":")
    if verb == "table":
        toggle(graphs)
    elif verb == "table_choose":
        choose(graphs, rest)
    elif verb == "table_delete":
        delete_column(graphs)
    elif verb == "table_settings":
        apply_settings(graphs, rest)
    elif verb == "table_tap":
        row, column = (int(part) for part in rest.split(","))
        tap(graphs, row, column)
    elif verb == "table_scroll":
        scroll(graphs, int(rest))
    elif verb == "table_focus":
        if graphs.table is not None:
            graphs.table.focused = rest != "graph"
    else:
        return False
    return True


def menu(graphs: Graphs) -> MenuItem:
    """Menu with the table focused (graphs3 D28, run 6 R6-D6): 1 Actions, 2 Table."""
    return MenuItem(
        "Table",
        items=(
            MenuItem("Actions", key="1", enabled=False),
            MenuItem(
                "Table",
                key="2",
                items=(
                    MenuItem("Remove table", "graphs", "table", key="1", hint="Ctrl+T"),
                    MenuItem(
                        "Delete column",
                        "graphs",
                        "table_delete",
                        key="2",
                        enabled=graphs.table is not None and bool(graphs.table.columns),
                    ),
                    MenuItem("Choose…", "open_menu", CHOOSE_MENU, key="3"),
                    MenuItem("Edit expression", key="4", enabled=False),
                    MenuItem("Edit table settings…", "graphs", "dialog:table", key="5"),
                ),
            ),
        ),
    )


def choose_menu(graphs: Graphs) -> MenuItem:
    """3 Choose… (graphs3 D17): every function the page defines, x1(t) and r1(θ) too."""
    return MenuItem(
        "Choose",
        items=tuple(
            MenuItem(
                f"{name}({entry.variable})={entry.texts[part]}", "graphs", f"table_choose:{name}"
            )
            for entry in graphs.functions
            if _tabled(entry) and not entry.error
            for part, name in enumerate(entry.names)
        ),
    )


def graphs_menu_item(graphs: Graphs) -> MenuItem:
    """The Graphs page's Menu > 7 Table (run 6 R6-D6): greyed while no function is defined."""
    shown = graphs.table is not None
    return MenuItem(
        "Table",
        key="7",
        enabled=can_open(graphs),
        items=(
            MenuItem(
                "Split-screen table",
                "graphs",
                "table",
                key="1",
                hint="Ctrl+T",
                enabled=not shown,
            ),
            MenuItem("Remove table", "graphs", "table", key="2", hint="Ctrl+T", enabled=shown),
        ),
    )
