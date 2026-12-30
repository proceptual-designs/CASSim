"""A ClassPad document as a file (decision 0033, FR-DOC-003, FR-DOC-010; slice 8e).

The same envelope as every CASSim file (`doc/serialize.py`): `format`, `schema`, `device` and
`name`. The ClassPad's part holds the Basic Format settings and the history's entries as typed,
not their results: opening one calculates the entries again in order, so every result and
variable comes from the engine and a file never holds a stale answer. Graph & Table's part holds
the Graph Editor's entries (with a line style and colour when not the default), the View Window,
Table Input and Graph Format where it differs from the device's start. Nothing here imports Flet.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from cassim import devices
from cassim.core.results import Kept
from cassim.device.engine import kept_from, kept_payload
from cassim.devices.classpad import dynamic, menus
from cassim.devices.classpad.dialect import settings as basic_format
from cassim.devices.classpad.graph_table import (
    COLOURS,
    NORMAL,
    OLD_STYLES,
    SHEET_NAME_LENGTH,
    SHEET_NAMES,
    START_FORMAT,
    STYLES,
    TYPES,
    Y_TYPE,
    GraphFormat,
)
from cassim.devices.classpad.main import LIMIT
from cassim.devices.classpad.number_table import TableInput
from cassim.doc.serialize import FORMAT, DocumentFileError

if TYPE_CHECKING:
    from cassim.core.settings import Settings

SCHEMA = 1
_WINDOW_SIZE = 4  # x min, x max, y min, y max
_TABLE_SIZE = 3  # start, end, step
DEVICE_ID = "classpad"
UNTITLED = "Untitled"


@dataclass(frozen=True)
class Saved:
    """What a file holds: its name, the settings, and the entries in order."""

    name: str
    settings: Settings
    entries: tuple[str, ...]
    graphs: tuple[Graph, ...] = ()  # the Graph Editor's entries that hold an expression
    window: tuple[float, float, float, float] | None = None  # x min, x max, y min, y max
    table: tuple[float, float, float] | None = None  # Table Input: start, end, step
    scales: tuple[float, float] | None = None  # View Window's x and y scales
    graph_format: GraphFormat = START_FORMAT  # Axes, Grid and Labels
    theta: tuple[float, float, float] | None = None  # View Window's tθ min, max and step
    statistics: dict[str, Any] = field(default_factory=dict)  # the Stat Editor's lists
    sequence: dict[str, Any] = field(default_factory=dict)  # the Sequence Editor's lines
    spreadsheet: dict[str, Any] = field(default_factory=dict)  # the Spreadsheet's cells
    financial: dict[str, Any] = field(default_factory=dict)  # the Financial app's pages

    sliders: tuple[tuple[str, float], ...] = ()  # Dynamic Graph's bars: a letter and its value
    variables: dict[str, str] = field(default_factory=dict)  # those no entry in Main makes
    numsolve: dict[str, Any] = field(default_factory=dict)  # the Numeric Solver's window
    diffeq: dict[str, Any] = field(default_factory=dict)  # DiffEq-Graph's editor
    verify: dict[str, Any] = field(default_factory=dict)  # Verify's lines
    conics: dict[str, Any] = field(default_factory=dict)  # the Conics editor
    eactivity: dict[str, Any] = field(default_factory=dict)  # eActivity's rows
    sheet: int = 0  # the Graph Editor's sheet in front, from 0
    sheet_names: tuple[tuple[int, str], ...] = ()  # those not named as they started
    memory: dict[str, tuple[Graph, ...]] = field(default_factory=dict)  # Graph Memory's sets
    programs: dict[str, Any] = field(default_factory=dict)  # the Program application's files
    # What the entries that ran a program had left, by their place: opening runs none of them
    kept: dict[int, Kept] = field(default_factory=dict)
    made: dict[str, str] = field(default_factory=dict)  # functions a program defined; deletions

    @property
    def labels(self) -> bool:
        """Graph Format's Labels: the axes' names drawn."""
        return self.graph_format.labels


@dataclass(frozen=True)
class Graph:
    """A Graph Editor entry: `y1`, its expression in x, and whether it is drawn."""

    name: str
    expression: str
    checked: bool = True
    style: str = NORMAL  # Style Settings' Graph Plot
    colour: str = ""  # its Line Color; "" is its place's
    kind: str = Y_TYPE  # its line type (`graph_table.TYPES`)
    expression2: str = ""  # a parametric line's yt


def _graph_dict(graph: Graph) -> dict[str, Any]:
    kept: dict[str, Any] = {
        "name": graph.name,
        "expression": graph.expression,
        "checked": graph.checked,
    }
    if graph.style != NORMAL:
        kept["style"] = graph.style
    if graph.colour:
        kept["colour"] = graph.colour
    if graph.kind != Y_TYPE:
        kept["type"] = graph.kind
    if graph.expression2:
        kept["expression2"] = graph.expression2
    return kept


def dumps(  # noqa: PLR0913  (each part of the document)
    name: str,
    settings: Settings,
    entries: list[str],
    graphs: Iterable[Graph] = (),
    window: tuple[float, float, float, float] | None = None,
    *,
    table: tuple[float, float, float] | None = None,
    scales: tuple[float, float] | None = None,
    graph_format: GraphFormat = START_FORMAT,
    theta: tuple[float, float, float] | None = None,
    sliders: Iterable[tuple[str, float]] = (),
    sheet: int = 0,
    sheet_names: Iterable[tuple[int, str]] = (),
    memory: Mapping[str, Iterable[Graph]] | None = None,
    variables: dict[str, str] | None = None,
    made: dict[str, str] | None = None,
    statistics: dict[str, Any] | None = None,
    sequence: dict[str, Any] | None = None,
    spreadsheet: dict[str, Any] | None = None,
    financial: dict[str, Any] | None = None,
    numsolve: dict[str, Any] | None = None,
    diffeq: dict[str, Any] | None = None,
    verify: dict[str, Any] | None = None,
    conics: dict[str, Any] | None = None,
    eactivity: dict[str, Any] | None = None,
    programs: dict[str, Any] | None = None,
    kept: Mapping[int, Kept] | None = None,
    compact: bool = False,
) -> str:
    main: dict[str, Any] = {
        "basic_format": basic_format.basic_format(settings),
        "entries": entries,
    }
    if kept:  # what the entries that ran a program had left: they are not run again
        main["kept"] = [[at, kept_payload(left)] for at, left in kept.items()]
    document: dict[str, Any] = {
        "format": FORMAT,
        "schema": SCHEMA,
        "device": DEVICE_ID,
        "name": name or UNTITLED,
        "main": main,
    }
    graph_table: dict[str, Any] = {"functions": [_graph_dict(g) for g in graphs]}
    if window is not None:
        graph_table["window"] = list(window)
    if table is not None:
        graph_table["table_input"] = list(table)
    if scales is not None:
        graph_table["scales"] = list(scales)
    if theta is not None:  # polar and parametric lines' range (batch review)
        graph_table["theta"] = list(theta)
    if bars := [list(bar) for bar in sliders]:  # Dynamic Graph's
        graph_table["sliders"] = bars
    if sheet:
        graph_table["sheet"] = sheet
    if names := [list(each) for each in sheet_names]:
        graph_table["sheet_names"] = names
    if memory:
        graph_table["memory"] = {
            kept: [_graph_dict(line) for line in lines] for kept, lines in memory.items()
        }
    changed = {
        key: value
        for key, value in dataclasses.asdict(graph_format).items()
        if value != getattr(START_FORMAT, key)
    }
    if changed:  # only what differs from the device's start
        graph_table["graph_format"] = changed
    document["graph_table"] = graph_table
    applications = {
        "variables": variables,  # stored by an application, not by an entry
        "made": made,  # functions a program defined, and names it deleted (no text)
        "statistics": statistics,  # its lists, columns and Cal formulas
        "sequence": sequence,  # its lines, type and Table Input
        "spreadsheet": spreadsheet,  # its cells
        "financial": financial,  # its pages and Financial Format
        "numsolve": numsolve,  # the Numeric Solver's equation and values
        "diffeq": diffeq,  # DiffEq-Graph's equations, conditions and window
        "verify": verify,  # Verify's lines
        "conics": conics,  # the Conics equation, its letters and window
        "eactivity": eactivity,  # its rows, with each strip's work
        "programs": programs,  # the Program application's files
    }
    document |= {name: part for name, part in applications.items() if part}
    if compact:
        return json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(document, ensure_ascii=False, indent=1)


def device_of(text: str) -> str | None:
    """The app a CASSim document is for, or None when the text is not one."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError, RecursionError:
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None
    device = data.get("device", "nspire")
    return device if isinstance(device, str) else None


def graph_part(fields: dict[str, Any]) -> dict[str, Any]:
    """Graph & Table's part of a document alone, from `dumps`' arguments for it: what a Graph
    strip of an eActivity keeps."""
    return json.loads(dumps("", basic_format.default_settings(), [], **fields))["graph_table"]


def saved_graphs(part: dict[str, Any], settings: Settings) -> Saved:
    """A `graph_part` read back, as a document with nothing else in it."""
    whole = json.loads(dumps("", settings, []))
    return loads(json.dumps(whole | {"graph_table": part or whole["graph_table"]}))


def loads(text: str) -> Saved:
    """The file's contents. Raises DocumentFileError, naming the app that opens it when it
    belongs to another device (FR-PROF-009)."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as error:
        msg = f"the file is not valid JSON: {error}"
        raise DocumentFileError(msg) from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        msg = "this is not a CASSim document"
        raise DocumentFileError(msg)
    device = data.get("device", "nspire")
    if device != DEVICE_ID:
        msg = f"this document is for {devices.app_name(device)}, not Cauchy"
        raise DocumentFileError(msg)
    schema = data.get("schema")
    if not isinstance(schema, int) or schema > SCHEMA:
        msg = "this document was saved by a newer CASSim"
        raise DocumentFileError(msg)
    main = data.get("main")
    if not isinstance(main, dict):
        msg = "the document has no Main history"
        raise DocumentFileError(msg)
    part = data.get("graph_table", {})
    graphs, window = _graph_table(part)
    return Saved(
        _name(data.get("name")),
        _settings(main.get("basic_format")),
        _entries(main),
        graphs,
        window,
        _table_input(part),
        _scales(part),
        _graph_format(part),
        _theta(part),
        _statistics(data.get("statistics")),
        _statistics(data.get("sequence")),
        _statistics(data.get("spreadsheet")),
        _statistics(data.get("financial")),
        tuple((bar.name, bar.value) for bar in dynamic.load(part.get("sliders"))),
        _variables(data.get("variables")),
        _statistics(data.get("numsolve")),
        _statistics(data.get("diffeq")),
        _statistics(data.get("verify")),
        _statistics(data.get("conics")),
        _statistics(data.get("eactivity")),
        *_sheets(part),
        _memory(part),
        _statistics(data.get("programs")),
        _kept(main),
        _made(data.get("made")),
    )


def _kept(main: dict[str, Any]) -> dict[int, Kept]:
    """By the entries' places in `Saved.entries`, which holds the last `LIMIT` of the file's."""
    found: dict[int, Kept] = {}
    part, gone = main.get("kept"), max(0, len(main.get("entries", [])) - LIMIT)
    for each in part if isinstance(part, list) else ():
        match each:
            case [int(at), raw] if (left := kept_from(raw)) is not None:
                found[at - gone] = left
    return found


def _statistics(part: object) -> dict[str, Any]:
    """The Statistics or Sequence application's part, if the document has one (checked when
    it is loaded: `StatisticsView.load` takes only names and text, and `SequenceEditor` only
    what it knows)."""
    return dict(part) if isinstance(part, dict) else {}


def _variables(part: object) -> dict[str, str]:
    """The variables an application stored: a name and its value; what is not one is left out."""
    items = part.items() if isinstance(part, dict) else ()
    return {
        name: text
        for name, text in items
        if isinstance(text, str) and text.strip() and name.isidentifier()
    }


def _made(part: object) -> dict[str, str]:
    """What a program defined, by name, or deleted; what is not that is left out."""
    items = part.items() if isinstance(part, dict) else ()
    return {name: text for name, text in items if isinstance(text, str) and name.isidentifier()}


def _theta(part: object) -> tuple[float, float, float] | None:
    """View Window's tθ min, max and step, if the document has them."""
    theta = part.get("theta") if isinstance(part, dict) else None
    if theta is None:
        return None
    if not (
        isinstance(theta, list)
        and len(theta) == 3  # noqa: PLR2004
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in theta)
        and all(math.isfinite(v) for v in theta)
        and theta[0] < theta[1]
        and theta[2] > 0
    ):
        msg = "the View Window's tθ settings are damaged"
        raise DocumentFileError(msg)
    low, high, step = (float(v) for v in theta)
    return low, high, step


def _graph_format(part: object) -> GraphFormat:
    """Graph Format's Axes, Grid and Labels (the device's start where the document does not
    say: older documents name Labels only)."""
    graph_format = part.get("graph_format", {}) if isinstance(part, dict) else {}
    start = START_FORMAT
    if not isinstance(graph_format, dict):
        graph_format = None
    labels = None if graph_format is None else graph_format.get("labels", start.labels)
    axes = None if graph_format is None else graph_format.get("axes", start.axes)
    grid = None if graph_format is None else graph_format.get("grid", start.grid)
    inequality = None if graph_format is None else graph_format.get("inequality", start.inequality)
    axes_names = {key for key, _ in menus.AXES_CHOICES}
    grid_names = {key for key, _ in menus.GRID_CHOICES}
    inequality_names = {key for key, _ in menus.INEQUALITY_CHOICES}
    if (
        not isinstance(labels, bool)
        or axes not in axes_names
        or grid not in grid_names
        or inequality not in inequality_names
    ):
        msg = "the Graph Format settings are damaged"
        raise DocumentFileError(msg)
    return GraphFormat(labels, str(axes), str(grid), str(inequality))


def _scales(part: object) -> tuple[float, float] | None:
    """View Window's scales, if the document has them (older ones do not: scale 1)."""
    scales = part.get("scales") if isinstance(part, dict) else None
    if scales is None:
        return None
    if not (
        isinstance(scales, list)
        and len(scales) == 2  # noqa: PLR2004 (x and y)
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in scales)
        and all(0 < v < math.inf for v in scales)
    ):
        msg = "the View Window's scales are damaged"
        raise DocumentFileError(msg)
    return float(scales[0]), float(scales[1])


def _name(name: object) -> str:
    return name if isinstance(name, str) and name.strip() else UNTITLED


def _settings(values: object) -> Settings:
    start = basic_format.default_settings()
    if values is None:
        return start
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        msg = "the Basic Format settings are damaged"
        raise DocumentFileError(msg)
    try:
        return basic_format.from_basic_format(values, start)
    except (KeyError, ValueError) as error:
        msg = f"the Basic Format settings are damaged: {error}"
        raise DocumentFileError(msg) from error


def _entries(main: dict[str, Any]) -> tuple[str, ...]:
    entries = main.get("entries", [])
    if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
        msg = "the history's entries are damaged"
        raise DocumentFileError(msg)
    return tuple(entries[-LIMIT:])


_GRAPH_NAME = re.compile(r"y([1-9]|[1-9]\d|100)")  # five sheets of 20


def _sheets(part: dict[str, Any]) -> tuple[int, tuple[tuple[int, str], ...]]:
    """The Graph Editor's sheet in front and the sheets' names."""
    front, names = part.get("sheet", 0), part.get("sheet_names", [])
    places = range(len(SHEET_NAMES))
    if type(front) is not int or front not in places or not isinstance(names, list):
        msg = "the Graph Editor's sheets are damaged"
        raise DocumentFileError(msg)
    found: list[tuple[int, str]] = []
    for each in names:
        match each:
            case [int(at), str(name)] if at in places and name.strip():
                found.append((int(at), name.strip()[:SHEET_NAME_LENGTH]))
            case _:
                msg = "the Graph Editor's sheets are damaged"
                raise DocumentFileError(msg)
    return front, tuple(found)


def _memory(part: dict[str, Any]) -> dict[str, tuple[Graph, ...]]:
    """Graph Memory's sets of lines, by name."""
    kept = part.get("memory", {})
    if not isinstance(kept, dict) or not all(isinstance(lines, list) for lines in kept.values()):
        msg = "the Graph Memory is damaged"
        raise DocumentFileError(msg)
    return {str(name): _graph_table({"functions": lines})[0] for name, lines in kept.items()}


def _graph_table(
    part: object,
) -> tuple[tuple[Graph, ...], tuple[float, float, float, float] | None]:
    if not isinstance(part, dict):
        msg = "the Graph & Table part is damaged"
        raise DocumentFileError(msg)
    graphs: list[Graph] = []
    for item in part.get("functions", []):
        if not (
            isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and _GRAPH_NAME.fullmatch(item["name"])
            and isinstance(item.get("expression"), str)
            and isinstance(item.get("checked", True), bool)
            and OLD_STYLES.get(item.get("style", NORMAL), item.get("style", NORMAL)) in STYLES
            and item.get("colour", "") in ("", *COLOURS)
            and item.get("type", Y_TYPE) in TYPES
            and isinstance(item.get("expression2", ""), str)
        ):
            msg = "a Graph Editor entry is damaged"
            raise DocumentFileError(msg)
        graphs.append(
            Graph(
                item["name"],
                item["expression"],
                item.get("checked", True),
                OLD_STYLES.get(item.get("style", NORMAL), item.get("style", NORMAL)),
                item.get("colour", ""),
                item.get("type", Y_TYPE),
                item.get("expression2", ""),
            )
        )
    window = part.get("window")
    if window is None:
        return tuple(graphs), None
    if not (
        isinstance(window, list)
        and len(window) == _WINDOW_SIZE
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in window)
        and window[0] < window[1]
        and window[2] < window[3]
    ):
        msg = "the View Window is damaged"
        raise DocumentFileError(msg)
    x_min, x_max, y_min, y_max = (float(v) for v in window)
    return tuple(graphs), (x_min, x_max, y_min, y_max)


def _table_input(part: object) -> tuple[float, float, float] | None:
    """Table Input's start, end and step, if the document has them."""
    table = part.get("table_input") if isinstance(part, dict) else None
    if table is None:
        return None
    if not (
        isinstance(table, list)
        and len(table) == _TABLE_SIZE
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in table)
    ):
        msg = "the Table Input settings are damaged"
        raise DocumentFileError(msg)
    start, end, step = (float(v) for v in table)
    try:
        TableInput(start, end, step)
    except ValueError as error:
        msg = f"the Table Input settings are damaged: {error}"
        raise DocumentFileError(msg) from error
    return start, end, step
