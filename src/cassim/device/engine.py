"""The engine split (decisions 0005 and 0016): maths runs apart from the UI, so Cancel can end it.

In the browser the UI and the document model live in Flet's Python worker and `cassim.core` runs in
a second worker that Cancel terminates. Nothing synchronous can cross between them, so:

- `EngineCore` runs where the maths runs: one `Session` per Problem, driven by JSON-ready *ops*
  (`new_problem`, `settings`, `store`, `ans`, `eval`, `graph_compile`) and answering with the result
  and the variables that changed since its last reply (a *delta*, decision 0031).
- `RemoteSession` stands in for a `Session` on the UI side. It answers `is_function` and
  `variables` from its `VariableStore`, queues settings changes as ops, and keeps a journal of every
  op the engine has accepted. A fresh engine is rebuilt from the journals after a Cancel.
- `Engine` is the async transport. `LocalEngine` (here) calls an `EngineCore` in-process, for tests
  and `CASSIM_ENGINE=remote` on the desktop; the browser's worker engine is in `cassim.app.web`.

Ops and replies are `TypedDict`s, so they cross `postMessage` as JSON; `check_op` checks each op
where it enters the engine (PLAN.md section 12, A1).
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import re
import time
from dataclasses import asdict, fields
from decimal import Decimal
from typing import TYPE_CHECKING, Literal, NotRequired, Protocol, TypedDict, cast

from cassim.core.builtin_names import is_builtin
from cassim.core.code import is_code
from cassim.core.dialect import Dialect, default_dialect
from cassim.core.live import Live, Steps, finished
from cassim.core.results import Kept, Question, Result, VariableInfo
from cassim.core.settings import CodeCalls, Settings, updated, variable_key
from cassim.core.tracing import Trace, TraceStep
from cassim.core.values import Expr
from cassim.device.live import LiveRun, News, Said, question_payload
from cassim.graph.sampling import Window

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Sequence

    from cassim.core.session import Session
    from cassim.core.values import Raw
    from cassim.device.sheets import ProblemSheets


# ---- the protocol -------------------------------------------------------------------------------


class NewProblemOp(TypedDict):
    op: Literal["new_problem"]


class SettingsOp(TypedDict):
    op: Literal["settings"]
    values: dict[str, str]


class StoreOp(TypedDict):
    op: Literal["store"]
    numbers: dict[str, float]


class AnsOp(TypedDict):
    op: Literal["ans"]
    line: str | None


class KeptPayload(TypedDict):
    """`results.Kept` as JSON; a saved Calculator entry has the same."""

    text: str
    full: str
    error: str | None
    printed: list[str]
    changes: list[list[str]]


class EvalOp(TypedDict):
    op: Literal["eval"]
    line: str
    approximate: bool
    answers: NotRequired[list[str | None]]  # for a program's dialogs (`Session.eval`)
    traced: NotRequired[bool]  # and each statement its programs run (FR-PROG-003)
    live: NotRequired[bool]  # the person watches it run (`device.live`, FR-PROG-004)
    opening: NotRequired[bool]  # an entry of a file being opened: runs no program
    kept: NotRequired[KeptPayload]  # and what its program had left (`Session.reopen`)
    keep_ans: NotRequired[bool]  # leave Ans as it was (a Stat Editor cell: Cauchy's Statistics)


class GraphCompileOp(TypedDict):
    op: Literal["graph_compile"]
    name: str
    expression: str
    variable: NotRequired[str]  # the expression's variable: x unless given (`GRAPH_VARIABLES`)
    # A relation's second variable, y; or more, separated by commas (a ClassPad sequence's
    # terms), compiled as y, z, u and on (`math_source.ARGUMENTS`)
    second: NotRequired[str]


class GraphPointsOp(TypedDict):
    """Values of the graph function `name`, which has no formula: across `window` (x from, x to,
    y from, y to), or at each of `at`. The reply has the same `number`."""

    op: Literal["graph_points"]
    name: str
    number: int
    window: NotRequired[list[float]]
    at: NotRequired[list[float]]


class GraphCalcOp(TypedDict):
    """Graphs ▸ Actions ▸ Calculate on text object `index`: `line` worked out in the Problem."""

    op: Literal["graph_calc"]
    index: int
    line: str
    approximate: NotRequired[bool]  # ctrl+Enter in a Notes page's Math Box
    full: NotRequired[bool]  # every digit, for a scatter plot's list
    settings: NotRequired[dict[str, str]]  # for this line alone: a Math Box's angle and digits
    wakes: NotRequired[bool]  # the person asked for it, so the Problem's code may run


type SheetAction = Literal[
    "cell",
    "formula",
    "name",
    "fill",
    "sort",
    "insert",
    "delete",
    "generate",
    "recalculate",
    "view",
    "restore",
    "drop",
    "put",
    "move",
    "stat",
    "inference",
]


class SheetOp(TypedDict):
    """An action on the Lists & Spreadsheet page `page` of the Problem (slice 3a). `args` are
    checked against `SHEET_ARGS` for the action; the engine side is `cassim.device.sheets`."""

    op: Literal["sheet"]
    page: int
    action: SheetAction
    args: dict[str, object]


type Op = (
    NewProblemOp
    | SettingsOp
    | StoreOp
    | AnsOp
    | EvalOp
    | GraphCompileOp
    | GraphPointsOp
    | GraphCalcOp
    | SheetOp
)

# What each sheet action takes. "span" is [left, top, right, bottom] (columns from 0, rows from
# 1); "choose" maps a name to "cell" or "variable" (Conflict Detected).
SHEET_ARGS: dict[str, dict[str, str]] = {
    "cell": {
        "column": "int",
        "row": "int",
        "text": "str",
        "choose": "choose",
        "confirm": "bool",
    },
    "formula": {"column": "int", "text": "str", "choose": "choose"},
    "name": {"column": "int", "text": "str"},
    "fill": {"source": "span", "target": "span"},
    "sort": {"span": "span", "by": "int", "descending": "bool", "confirm": "bool"},
    "insert": {"what": "part", "column": "int", "row": "int"},
    "delete": {"what": "part", "column": "int", "row": "int"},
    "generate": {
        "column": "int",
        "formula": "str",
        "initial": "str",
        "first": "int",
        "last": "int",
        "step": "int",
        "ceiling": "str",
        "confirm": "bool",
    },
    "recalculate": {},
    "view": {"span": "span"},
    "restore": {"cells": "cells", "columns": "columns"},
    "put": {"cells": "cells", "confirm": "bool"},
    "move": {"column": "int", "to": "int"},
    "stat": {
        "command": "str",
        "lists": "texts",
        "freq": "str",
        "category": "str",
        "include": "str",
        "save": "str",
        "column": "int",
        "choose": "choose",
        "confirm": "bool",
    },
    "inference": {
        "formula": "str",
        "column": "int",
        "choose": "choose",
        "confirm": "bool",
    },
    "drop": {},
}
_PARTS = ("cell", "row", "column")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _arg_ok(kind: str, value: object) -> bool:  # noqa: PLR0911 (one case a kind)
    match kind:
        case "int":
            return _is_int(value)
        case "str":
            return isinstance(value, str)
        case "bool":
            return isinstance(value, bool)
        case "part":
            return value in _PARTS
        case "span":
            return isinstance(value, list) and len(value) == 4 and all(map(_is_int, value))  # noqa: PLR2004
        case "texts":
            return isinstance(value, list) and all(isinstance(item, str) for item in value)
        case "choose":
            return isinstance(value, dict) and all(
                isinstance(k, str) and v in ("cell", "variable") for k, v in value.items()
            )
        case "cells":  # [[column, row, "entry" | "formula", text], ...]; "" text clears
            return isinstance(value, list) and all(
                isinstance(cell, list)
                and len(cell) == 4  # noqa: PLR2004
                and _is_int(cell[0])
                and _is_int(cell[1])
                and cell[2] in ("entry", "formula")
                and isinstance(cell[3], str)
                for cell in value
            )
        case _:  # "columns": [[name, shown name, formula], ...], each text or null
            return isinstance(value, list) and all(
                isinstance(info, list)
                and len(info) == 3  # noqa: PLR2004
                and all(part is None or isinstance(part, str) for part in info)
                for info in value
            )


def _check_sheet_op(raw: dict[str, object]) -> SheetOp:
    action, page, args = raw.get("action"), raw.get("page"), raw.get("args")
    if not isinstance(action, str) or action not in SHEET_ARGS:
        msg = f"unknown sheet action {action!r}"
        raise EngineError(msg)
    if not isinstance(page, int) or isinstance(page, bool) or not isinstance(args, dict):
        msg = "a sheet op needs a page number and args"
        raise EngineError(msg)
    wanted = SHEET_ARGS[action]
    if set(args) != set(wanted) or not all(_arg_ok(wanted[k], args[k]) for k in wanted):
        msg = f"bad args for sheet {action}: {args!r}"
        raise EngineError(msg)
    return {
        "op": "sheet",
        "page": page,
        "action": cast("SheetAction", action),
        "args": {str(k): v for k, v in args.items()},
    }


class ResultPayload(TypedDict):
    text: str
    latex: str
    error: str | None
    full: str
    warnings: list[str]
    hint: str
    unread: bool
    printed: list[str]
    asks: QuestionPayload | None
    ran: list[list[str]] | None  # `Result.ran`
    trace: NotRequired[TracePayload]  # only for an entry that was traced
    setup: NotRequired[list[list[str]]]  # `Result.setup`, where there is any


class TracePayload(TypedDict):
    """`tracing.Trace` as JSON: each step's fields in order."""

    steps: list[list[object]]
    cut: bool
    unknown: list[str]


class QuestionPayload(TypedDict):
    prompt: str
    wants_answer: bool
    value: str
    title: NotRequired[str]
    needs_answer: NotRequired[bool]


class Row(TypedDict):
    """One variable-list row (`VariableInfo` as JSON)."""

    name: str
    text: str
    latex: str
    is_function: bool
    items: list[str] | None
    source: NotRequired[str]
    locked: NotRequired[bool]


class NoticePayload(TypedDict):
    title: str
    message: str


class SheetErrorPayload(TypedDict):
    """A sheet action refused: the dialog to show. `names` lists the Cell-or-Variable choices
    for Conflict Detected; "Data Loss" asks OK before the action is sent again confirmed."""

    title: str
    message: str
    names: list[str]


type ColumnPayload = tuple[str | None, str | None, str | None]


class SheetReply(TypedDict):
    page: int
    revision: int  # raised whenever anything drawn on the sheet changes
    notices: list[NoticePayload]  # dialogs for changes that were kept
    error: SheetErrorPayload | None
    cells: list[tuple[int, int, str, bool, str]]  # a view: column, row, shown, right, entry text
    span: list[int]  # the view's [left, top, right, bottom]; [] when none was asked for
    # The page's definitions as they changed since its last reply, for the UI's copy (it saves
    # the document): cells as (column, row, kind, text) with kind "" for a cleared cell, and every
    # column's (name, shown name, formula) when any of them changed.
    edits: list[tuple[int, int, str, str]]
    columns: list[ColumnPayload]


class GraphCompileReply(TypedDict):
    name: str
    source: str | None
    error: str | None
    points: NotRequired[bool]  # no formula, but it may have values (`GraphPointsOp`)


class GraphPointsReply(TypedDict):
    name: str
    number: int
    window: list[float] | None
    values: list[tuple[float, float | None]]
    error: str | None  # why there is no value anywhere
    missed: list[float]  # those of `at` there was no time for: to be asked for again


class GraphCalcReply(TypedDict):
    index: int
    text: str | None  # None when the text does not work out
    error: NotRequired[str]  # why it did not, as the desktop shows it
    stored: NotRequired[bool]  # it changed the Problem's variables, as a Math Box may


class Reply(TypedDict):
    result: ResultPayload | None  # the last `eval`'s result
    full: bool  # `changed` is every variable: replace, do not merge
    changed: list[Row]  # rows stored since the last reply
    deleted: list[str]  # names deleted since the last reply
    sheets: NotRequired[list[SheetReply]]  # the sheets that changed or were asked about
    graph_compiles: NotRequired[list[GraphCompileReply]]
    graph_calcs: NotRequired[list[GraphCalcReply]]
    graph_points: NotRequired[list[GraphPointsReply]]


class EngineError(RuntimeError):
    """The engine could not run an op (a crashed worker, or an op it does not know); not a TI
    error, which is in the result."""


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        msg = f"{what} must be text"
        raise EngineError(msg)
    return value


def _check_eval_op(raw: dict[str, object]) -> EvalOp:
    approximate = raw.get("approximate")
    if not isinstance(approximate, bool):
        msg = "eval needs approximate: true or false"
        raise EngineError(msg)
    checked: EvalOp = {
        "op": "eval",
        "line": _text(raw.get("line"), "the entry"),
        "approximate": approximate,
    }
    keep = raw.get("keep_ans", False)
    if not isinstance(keep, bool):
        msg = "eval's keep_ans must be true or false"
        raise EngineError(msg)
    if keep:
        checked["keep_ans"] = True
    answers = raw.get("answers")
    if answers is not None:
        if not isinstance(answers, list):
            msg = "eval's answers must be a list"
            raise EngineError(msg)
        checked["answers"] = [
            None if answer is None else _text(answer, "an answer") for answer in answers
        ]
    if raw.get("traced") is True:
        checked["traced"] = True
    if raw.get("live") is True:
        checked["live"] = True
    if raw.get("opening") is True:
        checked["opening"] = True
        if raw.get("kept") is not None:
            checked["kept"] = _check_kept(raw["kept"])
    return checked


def _check_kept(raw: object) -> KeptPayload:
    if not isinstance(raw, dict):
        msg = "what a program left must be a mapping"
        raise EngineError(msg)
    error, printed, changes = raw.get("error"), raw.get("printed"), raw.get("changes")
    pair = 2
    if (
        not isinstance(printed, list)
        or not isinstance(changes, list)
        or not all(isinstance(each, list) and len(each) == pair for each in changes)
    ):
        msg = "what a program left needs printed lines and pairs of changes"
        raise EngineError(msg)
    return {
        "text": _text(raw.get("text"), "a kept result"),
        "full": _text(raw.get("full"), "a kept result"),
        "error": None if error is None else _text(error, "a kept error"),
        "printed": [_text(line, "a printed line") for line in printed],
        "changes": [[_text(part, "a change") for part in each] for each in changes],
    }


def kept_payload(kept: Kept) -> KeptPayload:
    return {
        "text": kept.text,
        "full": kept.full,
        "error": kept.error,
        "printed": list(kept.printed),
        "changes": [list(each) for each in kept.changes],
    }


def kept_from(raw: object) -> Kept | None:
    """What a saved entry says its program left; None if it says nothing usable."""
    try:
        found = _check_kept(raw)
    except EngineError:
        return None
    return Kept(
        found["text"],
        found["full"],
        found["error"],
        tuple(found["printed"]),
        tuple((name, source) for name, source in found["changes"]),
    )


def check_op(raw: object) -> Op:
    """`raw` as an op, checked field by field: what arrives from another worker is only JSON."""
    if not isinstance(raw, dict) or not isinstance(raw.get("op"), str):
        msg = f"not an engine op: {raw!r}"
        raise EngineError(msg)
    name = raw["op"]
    if name == "new_problem":
        return {"op": "new_problem"}
    if name == "settings":
        return _check_settings_op(raw.get("values"))
    if name == "store":
        numbers = raw.get("numbers")
        if not isinstance(numbers, dict) or not all(
            isinstance(v, int | float) and not isinstance(v, bool) for v in numbers.values()
        ):
            msg = "store numbers must be a mapping of names to numbers"
            raise EngineError(msg)
        return {
            "op": "store",
            "numbers": {_text(k, "a name"): float(v) for k, v in numbers.items()},
        }
    if name == "ans":
        line = raw.get("line")
        return {"op": "ans", "line": None if line is None else _text(line, "the Ans line")}
    if name == "eval":
        return _check_eval_op(raw)
    checks = {
        "graph_compile": _check_graph_compile_op,
        "graph_calc": _check_graph_calc_op,
        "graph_points": _check_graph_points_op,
        "sheet": _check_sheet_op,
    }
    if name in checks:
        return checks[name](raw)
    msg = f"unknown engine op {name!r}"
    raise EngineError(msg)


def _check_settings_op(values: object) -> SettingsOp:
    if not isinstance(values, dict):
        msg = "settings values must be a mapping"
        raise EngineError(msg)
    return {
        "op": "settings",
        "values": {_text(k, "a setting"): _text(v, k) for k, v in values.items()},
    }


def _check_graph_calc_op(raw: dict[str, object]) -> GraphCalcOp:
    index = raw.get("index")
    # -1: a line with no text object to answer by, Delete all's `DelVar f1,…` (review)
    if not isinstance(index, int) or isinstance(index, bool) or index < -1:
        msg = "graph_calc needs a text object index"
        raise EngineError(msg)
    op: GraphCalcOp = {
        "op": "graph_calc",
        "index": index,
        "line": _text(raw.get("line"), "the text"),
    }
    if raw.get("approximate") is True:
        op["approximate"] = True
    if raw.get("full") is True:
        op["full"] = True
    if raw.get("settings") is not None:
        op["settings"] = _check_settings_op(raw["settings"])["values"]
    if raw.get("wakes") is True:
        op["wakes"] = True
    return op


def _numbers(value: object, what: str) -> list[float]:
    if not isinstance(value, list) or not all(
        isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in value
    ):
        msg = f"{what} must be numbers"
        raise EngineError(msg)
    return [float(v) for v in value]


def _check_graph_points_op(raw: dict[str, object]) -> GraphPointsOp:
    name, number = _text(raw.get("name"), "the graph function name"), raw.get("number")
    if not re.fullmatch(r"[fy][1-9]\d?", name) or not isinstance(number, int):
        msg = f"invalid graph points {name!r} {number!r}"
        raise EngineError(msg)
    op: GraphPointsOp = {"op": "graph_points", "name": name, "number": number}
    if "window" in raw:
        op["window"] = _numbers(raw["window"], "a graph window")
        if len(op["window"]) != 4:  # noqa: PLR2004 (its four sides)
            msg = "a graph window has four sides"
            raise EngineError(msg)
    if "at" in raw:
        op["at"] = _numbers(raw["at"], "a graph's x values")
    return op


def _check_graph_compile_op(raw: dict[str, object]) -> GraphCompileOp:
    graph_name = _text(raw.get("name"), "the graph function name")
    # f1 to f99 on the Nspire's Graphs page, y1 to y99 in the ClassPad's Graph & Table, and its
    # other line types' r, x, xt and yt; d and u are the Nspire's differential equations and
    # sequences. A graph that defines nothing (one with a `second` variable) may have its page's
    # number after an @, as two pages can each have a d1.
    page = r"(?:@\d{1,9})?" if raw.get("second") else ""
    if not re.fullmatch(rf"(?:[fyrxdu]|xt|yt|rel|seq)[1-9]\d?{page}", graph_name):
        msg = f"invalid graph function name {graph_name!r}"
        raise EngineError(msg)
    op: GraphCompileOp = {
        "op": "graph_compile",
        "name": graph_name,
        "expression": _text(raw.get("expression"), "the graph expression"),
    }
    variable = raw.get("variable", "x")
    if variable not in GRAPH_VARIABLES:
        msg = f"invalid graph variable {variable!r}"
        raise EngineError(msg)
    if variable != "x":
        op["variable"] = str(variable)
    second = raw.get("second", "")
    if not isinstance(second, str) or (second and not _SECONDS.fullmatch(second)):
        msg = f"invalid second graph variable {second!r}"
        raise EngineError(msg)
    if second:
        op["second"] = second
    return op


def check_reply(raw: object) -> Reply:
    """`raw` as a reply, checked where it comes back from the engine's worker."""
    if not (
        isinstance(raw, dict)
        and "result" in raw
        and isinstance(raw.get("full"), bool)
        and isinstance(raw.get("changed"), list)
        and isinstance(raw.get("deleted"), list)
        and (raw.get("result") is None or isinstance(raw.get("result"), dict))
    ):
        msg = f"not an engine reply: {str(raw)[:80]}"
        raise EngineError(msg)
    for row in raw["changed"]:
        if not (
            isinstance(row, dict)
            and set(row)
            in (
                {"name", "text", "latex", "is_function", "items"},
                {"name", "text", "latex", "is_function", "items", "source"},
                {"name", "text", "latex", "is_function", "items", "source", "locked"},
            )
            and all(isinstance(row[key], str) for key in ("name", "text", "latex"))
            and isinstance(row["is_function"], bool)
            and (
                row["items"] is None
                or (
                    isinstance(row["items"], list)
                    and all(isinstance(item, str) for item in row["items"])
                )
            )
            and ("source" not in row or isinstance(row["source"], str))
            and isinstance(row.get("locked", False), bool)
        ):
            msg = f"not a variable row: {row!r}"
            raise EngineError(msg)
    result = raw["result"]
    wanted = set(ResultPayload.__annotations__)
    if result is not None and not (
        set(result) | {"trace", "setup"} == wanted
        and _is_trace(result.get("trace"))
        and _is_setup(result.get("setup", []))
    ):
        msg = f"not a result: {result!r}"
        raise EngineError(msg)
    checked: Reply = {
        "result": result,
        "full": raw["full"],
        "changed": raw["changed"],
        "deleted": [_text(name, "a deleted name") for name in raw["deleted"]],
    }
    if "sheets" in raw:
        sheets = raw["sheets"]
        keys = {"page", "revision", "notices", "error", "cells", "span", "edits", "columns"}
        if not isinstance(sheets, list) or not all(
            isinstance(sheet, dict) and set(sheet) == keys for sheet in sheets
        ):
            msg = f"not sheet replies: {str(sheets)[:80]}"
            raise EngineError(msg)
        checked["sheets"] = sheets
    if "graph_compiles" in raw:
        graph_compiles = raw["graph_compiles"]
        if not isinstance(graph_compiles, list) or not all(
            isinstance(item, dict)
            and set(item) - {"points"} == {"name", "source", "error"}
            and isinstance(item["name"], str)
            and (item["source"] is None or isinstance(item["source"], str))
            and (item["error"] is None or isinstance(item["error"], str))
            for item in graph_compiles
        ):
            msg = f"not graph compile replies: {str(graph_compiles)[:80]}"
            raise EngineError(msg)
        checked["graph_compiles"] = graph_compiles
    if "graph_points" in raw:
        points = raw["graph_points"]
        if not isinstance(points, list) or not all(
            isinstance(item, dict)
            and set(item) == set(GraphPointsReply.__annotations__)
            and isinstance(item["values"], list)
            for item in points
        ):
            msg = f"not graph points replies: {str(points)[:80]}"
            raise EngineError(msg)
        checked["graph_points"] = points
    if "graph_calcs" in raw:
        graph_calcs = raw["graph_calcs"]
        if not isinstance(graph_calcs, list) or not all(
            isinstance(item, dict)
            and {"index", "text"} <= set(item) <= set(GraphCalcReply.__annotations__)
            and isinstance(item["index"], int)
            and (item["text"] is None or isinstance(item["text"], str))
            and isinstance(item.get("error", ""), str)  # a text that did not work out (review)
            and isinstance(item.get("stored", False), bool)
            for item in graph_calcs
        ):
            msg = f"not graph calculate replies: {str(graph_calcs)[:80]}"
            raise EngineError(msg)
        checked["graph_calcs"] = graph_calcs
    return checked


def settings_op(settings: Settings) -> SettingsOp:
    return {"op": "settings", "values": {k: str(v) for k, v in asdict(settings).items()}}


def eval_op(  # noqa: PLR0913 (each is a field of the op)
    line: str,
    *,
    approximate: bool,
    keep_ans: bool = False,
    answers: Sequence[str | None] | None = None,
    traced: bool = False,
    live: bool = False,
) -> EvalOp:
    """Evaluate `line`; with `keep_ans`, Ans stays as it was (a store from another app). With
    `answers`, its programs may ask (`Session.eval`)."""
    op: EvalOp = {"op": "eval", "line": line, "approximate": approximate}
    if answers is not None:
        op["answers"] = list(answers)
    if traced:
        op["traced"] = True
    if live:
        op["live"] = True
    if keep_ans:
        op["keep_ans"] = True
    return op


def reopen_op(line: str, *, approximate: bool, kept: Kept | None) -> EvalOp:
    """An entry of a file being opened, with what its program had left, if it ran one
    (`Session.reopen`)."""
    op: EvalOp = {"op": "eval", "line": line, "approximate": approximate, "opening": True}
    if kept is not None:
        op["kept"] = kept_payload(kept)
    return op


# The variables a graph's expression may be in: x, or a ClassPad line's y (x=), t (xt=, yt=)
# or θ (r=)
GRAPH_VARIABLES = frozenset({"x", "y", "t", "θ", "n"})  # n: a ClassPad sequence's
# A relation's y, or a sequence's terms: up to seven names after the first variable
_SECONDS = re.compile(r"[A-Za-z]\w{0,15}(?:,[A-Za-z]\w{0,15}){0,9}")


def graph_compile_op(
    name: str, expression: str, variable: str = "x", second: str = ""
) -> GraphCompileOp:
    op: GraphCompileOp = {"op": "graph_compile", "name": name, "expression": expression}
    if variable != "x":
        op["variable"] = variable
    if second:
        op["second"] = second
    return op


def graph_points_op(
    name: str, number: int, *, window: Window | None = None, at: Sequence[float] = ()
) -> GraphPointsOp:
    op: GraphPointsOp = {"op": "graph_points", "name": name, "number": number}
    if window is not None:
        op["window"] = [window.x_min, window.x_max, window.y_min, window.y_max]
    if at:
        op["at"] = list(at)
    return op


SAMPLING_SECONDS = 2.0  # for windows: a slow function is then drawn from the values it has
VALUES_SECONDS = 1.0  # for single values: the rest of a table waits its turn, and keys go first
_VALUE_SECONDS = 0.5  # for one value: its loop may never end, and no one can stop it
_LEAST_SECONDS = 0.05  # for one of a window's, when others there have not ended


class PointsTime:
    """What is left of the time that one send may spend on graphs' values, `windows` of them
    being whole windows (AGENTS.md: the keys are not to wait on a loop that never ends)."""

    def __init__(self, windows: int = 1) -> None:
        self.window = SAMPLING_SECONDS / max(1, windows)
        self.values = VALUES_SECONDS


def graph_points(
    session: Session, op: GraphPointsOp, allowed: PointsTime | None = None
) -> GraphPointsReply:
    """The values asked for, each worked out as an entry would be, in decimals."""
    from cassim.core.compat.sympy_adapter import real_float  # noqa: PLC0415 (lazy SymPy import)
    from cassim.graph.sampled import sample  # noqa: PLC0415

    name, window = op["name"], op.get("window")
    first_error: list[str] = []
    allowed = PointsTime() if allowed is None else allowed

    def value(x: float, seconds: float = _VALUE_SECONDS) -> float | None:
        # written out in full, as each calculator has its own sign for a power of ten
        line = f"{name}({Decimal(repr(x)):f})"
        done = session.preview(line, approximate=True, seconds=seconds)
        if done.error is not None and not first_error:
            first_error.append(done.error)
        return real_float(done.value.raw) if isinstance(done.value, Expr) else None

    found: dict[float, float | None] = {}
    missed: list[float] = []
    for x in op.get("at", []):
        if allowed.values <= 0:
            missed.append(x)
            continue
        began = time.monotonic()
        found[x] = value(x)
        allowed.values -= time.monotonic() - began
    if window is not None:
        end = time.monotonic() + allowed.window
        patience = _VALUE_SECONDS

        def in_window(x: float) -> float | None:
            """Less time for each value after one that did not end, so that others are reached."""
            nonlocal patience
            began = time.monotonic()
            y = value(x, patience)
            if y is None and time.monotonic() - began >= patience:
                patience = max(patience / 2, _LEAST_SECONDS)
            return y

        found |= sample(in_window, Window(*window), lambda: time.monotonic() > end)
    none = all(y is None for y in found.values())
    return {
        "name": name,
        "number": op["number"],
        "window": window,
        "values": sorted(found.items()),
        "error": first_error[0] if none and first_error else None,
        "missed": missed,
    }


def _has_programs(session: Session) -> bool:
    """Whether the Problem has a function of statements that can run, which may have a loop."""
    code = code_runs(session)
    return any(
        row.is_function and (code if is_code(row.source) else "func" in row.source.casefold())
        for row in session.variables()
    )


def graph_calc_op(  # noqa: PLR0913 (each is a field of the op)
    index: int,
    line: str,
    *,
    approximate: bool = False,
    full: bool = False,
    settings: dict[str, str] | None = None,
    wakes: bool = False,
) -> GraphCalcOp:
    """`full`: the answer with every digit, not as Display digits shows it. `settings` hold for
    this line alone. `wakes`: the person asked for it now, so the Problem's code may run."""
    op: GraphCalcOp = {"op": "graph_calc", "index": index, "line": line}
    if approximate:
        op["approximate"] = True
    if full:
        op["full"] = True
    if settings:
        op["settings"] = settings
    if wakes:
        op["wakes"] = True
    return op


def graph_calc(  # noqa: PLR0913 (each is a field of the op)
    session: Session,
    index: int,
    line: str,
    *,
    approximate: bool = False,
    full: bool = False,
    settings: dict[str, str] | None = None,
) -> GraphCalcReply:
    """Text object `index`'s `line` worked out without changing Ans (R7-B10: `12` gives 12)."""
    done = session.preview(line, approximate=approximate, based=not full, changes=settings)
    if done.error is None:
        return {"index": index, "text": done.full if full else done.text}
    return {"index": index, "text": None, "error": done.error}


# the name a line stores: `a:=5`, `f(x):=...`, `5→a`, `Define f(x)=...`
_ASSIGNED = re.compile(
    r"([^\W\d]\w*)\s*(?:\([^()]*\))?\s*:=|→\s*([^\W\d]\w*)|(?i:\bdefine\b)\s+([^\W\d]\w*)"
)


def store_op(numbers: dict[str, float]) -> StoreOp:
    return {"op": "store", "numbers": numbers}


def local_session(settings: Settings | None = None, dialect: Dialect | None = None) -> Session:
    """A `Session` that does its maths in this process.

    The import waits until one is wanted: it loads SymPy, which takes seconds in the browser, and
    the UI's worker there only ever makes `RemoteSession`s (decision 0027).
    """
    from cassim.core.session import Session  # noqa: PLC0415
    from cassim.device.code_runner import LazyCode  # noqa: PLC0415

    session = Session(settings, dialect=dialect)
    session.scope.code = LazyCode(session)
    return session


def code_runs(session: Session | RemoteSession) -> bool:
    """Whether the Problem's functions in pseudocode and Python can run now."""
    if session.settings.code is CodeCalls.OFF:
        return False
    if isinstance(session, RemoteSession):
        return session.awake
    from cassim.device.code_runner import LazyCode  # noqa: PLC0415

    return isinstance(session.scope.code, LazyCode) and session.scope.code.awake


def has_code(session: Session | RemoteSession) -> bool:
    return any(is_code(row.source) for row in session.variables())


def wake_code(session: Session) -> None:
    """The person has run something: functions in pseudocode and Python may run from now on."""
    from cassim.device.code_runner import LazyCode  # noqa: PLC0415

    if isinstance(session.scope.code, LazyCode):
        session.scope.code.wake()


# A graph's expression has a name with no value. CASSim's words, with no internal names in them;
# Noether shows nothing and leaves the graph undrawn (emulator run 12, AE3).
UNDEFINED_NAME = "A name in the expression has no value"


def compile_graph(
    session: Session, name: str, expression: str, of: str = "x", second: str = ""
) -> GraphCompileReply:
    """Define `name` and compile it for drawing. With a `second` variable (a relation's y) the
    definition is only a step, under an internal name that is deleted again: a relation
    defines nothing, and a variable of the user's called rel1 is left alone (review)."""
    if second:
        step = "cassim_graph_relation"
        while session.is_defined(step):
            step += "_"
        reply = _compile_relation(session, step, expression, of, second)
        session.eval(f"DelVar {step}")
        return {**reply, "name": name}
    definition = session.eval(f"{name}({of}):={expression}")
    if definition.error is not None:
        return {"name": name, "source": None, "error": definition.error}

    parameter = "cassim_graph_parameter"
    while session.is_defined(parameter):
        parameter += "_"
    expanded = session.each_way(f"{name}({parameter})")
    variable = session.preview(parameter)
    if expanded.error is not None or not isinstance(expanded.value, Expr):
        failed: GraphCompileReply = {
            "name": name,
            "source": None,
            "error": expanded.error or "graph expression is not real-valued",
        }
        if expanded.error is not None and of == "x" and _has_programs(session):
            failed["points"] = True  # no formula, but there may be a value at each x
        return failed
    if variable.error is not None or not isinstance(variable.value, Expr):
        return {"name": name, "source": None, "error": "could not create graph parameter"}

    from cassim.core.compat.sympy_adapter import math_source  # noqa: PLC0415 (lazy SymPy import)

    raw, of_raw = in_radians(session, expanded.value.raw), variable.value.raw
    return _sourced(name, lambda: math_source(raw, of_raw))


def in_radians(session: Session, raw: Raw) -> Raw:
    """A graph's expression for `math`, whose trig is in radians: the graph is in the
    document's angle unit, as on the device (emulator-graphs2 D24)."""
    from cassim.core import angles  # noqa: PLC0415 (lazy SymPy import)

    return angles.trig_to_radians(raw, session.settings.angle)


def _sourced(name: str, make: Callable[[], str]) -> GraphCompileReply:
    """The reply for a graph whose math source `make` writes, or the error it raises."""
    from cassim.core.compat.sympy_adapter import GraphNameError  # noqa: PLC0415 (lazy SymPy)

    try:
        source = make()
    except GraphNameError:
        return {"name": name, "source": None, "error": UNDEFINED_NAME}
    except ValueError as error:
        return {"name": name, "source": None, "error": str(error)}
    return {"name": name, "source": source, "error": None}


def _compile_relation(
    session: Session, name: str, expression: str, of: str, second: str
) -> GraphCompileReply:
    """A relation's `expression` (its left side less its right) as a source in x and y; or,
    with more names in `second` (a sequence's terms), in x, y, z and on."""
    definition = session.eval(f"{name}({of},{second}):={expression}")
    if definition.error is not None:
        return {"name": name, "source": None, "error": definition.error}
    parameters = []
    for base in ["cassim_graph_parameter", *(f"cassim_graph_{n}" for n in second.split(","))]:
        parameter = base
        while session.is_defined(parameter):
            parameter += "_"
        parameters.append(parameter)
    expanded = session.preview(f"{name}({','.join(parameters)})")
    variables = [session.preview(parameter) for parameter in parameters]
    if expanded.error is not None or not isinstance(expanded.value, Expr):
        return {"name": name, "source": None, "error": expanded.error or "not real-valued"}
    if any(v.error is not None or not isinstance(v.value, Expr) for v in variables):
        return {"name": name, "source": None, "error": "could not create graph parameter"}

    from cassim.core.compat.sympy_adapter import math_source  # noqa: PLC0415 (lazy SymPy import)

    first, last, *more = (cast(Expr, v.value).raw for v in variables)
    raw = in_radians(session, expanded.value.raw)
    return _sourced(name, lambda: math_source(raw, first, last, tuple(more)))


# ---- the engine side ----------------------------------------------------------------------------


def _add_replies(
    reply: Reply,
    sheets: dict[int, SheetReply],
    graph_compiles: list[GraphCompileReply],
    graph_calcs: list[GraphCalcReply],
    points: list[GraphPointsReply],
) -> None:
    """Put the pages' own replies in `reply`, those there are."""
    if sheets:
        reply["sheets"] = [sheets[page] for page in sorted(sheets)]
    if graph_compiles:
        reply["graph_compiles"] = graph_compiles
    if graph_calcs:
        reply["graph_calcs"] = graph_calcs
    if points:
        reply["graph_points"] = points


def _evaluated(session: Session, op: EvalOp) -> Result:
    line, approximate = op["line"], op["approximate"]
    if op.get("keep_ans"):
        return session.preview(line, approximate=approximate)
    if op.get("opening"):
        kept = op.get("kept")
        return session.reopen(
            line, approximate=approximate, kept=None if kept is None else kept_from(kept)
        )
    traced = op.get("traced", False)
    return session.eval(line, approximate=approximate, answers=op.get("answers"), traced=traced)


def trace_payload(trace: Trace) -> TracePayload:
    steps = [[getattr(step, each.name) for each in fields(TraceStep)] for step in trace.steps]
    return {"steps": steps, "cut": trace.cut, "unknown": list(trace.unknown)}


def _is_setup(raw: object) -> bool:
    return isinstance(raw, list) and all(
        isinstance(each, list) and len(each) == 2 and all(isinstance(part, str) for part in each)  # noqa: PLR2004
        for each in raw
    )


def _is_trace(raw: object) -> bool:
    """None, or steps of as many fields as `trace_from` reads."""
    if raw is None:
        return True
    steps = raw.get("steps") if isinstance(raw, dict) else None
    return isinstance(steps, list) and all(
        isinstance(step, list) and len(step) == len(fields(TraceStep)) for step in steps
    )


def trace_from(raw: TracePayload | None) -> Trace | None:
    """A trace that came from the engine: its pairs arrive as lists."""
    if raw is None:
        return None
    found: list[TraceStep] = []
    for call, at, kind, function, changes, test, holds, note, returned in raw["steps"]:
        pairs = tuple((str(name), str(value)) for name, value in cast("list[list[str]]", changes))
        numbers = cast("int", call), cast("int", at)
        words = str(kind), str(function), pairs, str(test), bool(holds), str(note), str(returned)
        found.append(TraceStep(*numbers, *words))
    return Trace(tuple(found), raw["cut"], tuple(map(str, raw.get("unknown", ()))))


def question_from(raw: QuestionPayload | None) -> Question | None:
    if raw is None:
        return None
    return Question(
        raw["prompt"],
        raw["wants_answer"],
        raw["value"],
        raw.get("title", ""),
        raw.get("needs_answer", False),
    )


def result_from(found: ResultPayload) -> Result:
    """An entry's result that came from the engine; its value stays there."""
    ran = found["ran"]
    return Result(
        found["text"],
        found["latex"],
        None,
        found["error"],
        found["full"],
        tuple(found["warnings"]),
        found["hint"],
        found["unread"],
        tuple(found["printed"]),
        question_from(found["asks"]),
        None if ran is None else tuple((name, source) for name, source in ran),
        trace_from(found.get("trace")),
        tuple((name, value) for name, value in found.get("setup", ())),
    )


def _result_payload(done: Result) -> ResultPayload:
    asks = done.asks
    payload: ResultPayload = {
        "text": done.text,
        "latex": done.latex,
        "error": done.error,
        "full": done.full,
        "warnings": list(done.warnings),
        "hint": done.hint,
        "unread": done.unread,
        "printed": list(done.printed),
        "asks": None if asks is None else question_payload(asks),
        "ran": None if done.ran is None else [list(each) for each in done.ran],
    }
    if done.trace is not None:
        payload["trace"] = trace_payload(done.trace)
    if done.setup:
        payload["setup"] = [list(each) for each in done.setup]
    return payload


class EngineCore:
    """One Session per Problem id, driven by ops. Pure Python, no UI and no transport. Every
    session reads and writes in `dialect`: the device's, which the worker is told by name."""

    def __init__(self, dialect: Dialect | None = None) -> None:
        dialect = dialect if dialect is not None else default_dialect()
        self.dialect = dialect
        self.sessions: dict[int, Session] = {}
        self.sheets: dict[int, ProblemSheets] = {}  # the Problems that have a sheet
        # Per Problem: the scope revision and settings of the last reply. A Problem with no entry
        # (new, or after `reset`) gets every variable; a settings change does too, since the
        # display text of every value may change with it.
        self._sent: dict[int, tuple[int, Settings]] = {}

    def apply(self, problem: int, ops: Iterable[object]) -> Reply:
        """Apply `ops` in order; the reply holds the last `eval`'s result and the variables that
        changed since the previous reply for this Problem."""
        return finished(self.applying(problem, ops))

    def applying(  # noqa: PLR0912, PLR0915 (a case for each op)
        self, problem: int, ops: Iterable[object], live: Live | None = None
    ) -> Steps[Reply]:
        """`apply`, pausing in an entry that is run live (`device.live.LiveRun`)."""
        checked = [check_op(op) for op in ops]  # all of them before any runs
        session = self.sessions.get(problem)
        if session is None:
            session = self.sessions[problem] = local_session(dialect=self.dialect)
        result: ResultPayload | None = None
        sheet_replies: dict[int, SheetReply] = {}
        graph_compiles: list[GraphCompileReply] = []
        points: list[GraphPointsReply] = []
        allowed = PointsTime(sum(op["op"] == "graph_points" and "window" in op for op in checked))
        graph_calcs: list[GraphCalcReply] = []
        for op in checked:
            settings = session.settings
            match op["op"]:
                case "new_problem":
                    session.new_problem()
                case "settings":
                    session.settings = updated(session.settings, op["values"])
                case "store":
                    session.store_numbers(op["numbers"])
                case "ans":
                    session.set_ans(op["line"])
                case "eval":
                    if not op.get("opening") and not op.get("keep_ans"):
                        wake_code(session)
                    if live is not None and op.get("live"):
                        done = yield from session.live(
                            op["line"],
                            live,
                            approximate=op["approximate"],
                            traced=op.get("traced", False),
                        )
                    else:
                        done = _evaluated(session, op)
                    result = _result_payload(done)
                case "graph_compile":
                    graph_compiles.append(
                        compile_graph(
                            session,
                            op["name"],
                            op["expression"],
                            op.get("variable", "x"),
                            op.get("second", ""),
                        )
                    )
                case "graph_points":
                    points.append(graph_points(session, op, allowed))
                case "graph_calc":
                    if op.get("wakes"):
                        wake_code(session)
                    before = session.scope.revision
                    calculated = graph_calc(
                        session,
                        op["index"],
                        op["line"],
                        approximate=op.get("approximate", False),
                        full=op.get("full", False),
                        settings=op.get("settings"),
                    )
                    if session.scope.revision != before:
                        calculated["stored"] = True
                    graph_calcs.append(calculated)
                case "sheet":
                    self._sheets_of(problem, session).run(op, sheet_replies)
            if problem in self.sheets:
                changed = session.settings != settings
                self.sheets[problem].settle(sheet_replies, recalculate=changed)
        scope = session.scope
        sent = self._sent.get(problem)
        full = sent is None or sent[1] != session.settings
        names = scope.names() if full else scope.changed_since(sent[0])
        self._sent[problem] = (scope.revision, session.settings)
        rows = session.rows(names)
        present = {row.name for row in rows}
        reply: Reply = {
            "result": result,
            "full": full,
            "changed": [
                {
                    "name": r.name,
                    "text": r.text,
                    "latex": r.latex,
                    "is_function": r.is_function,
                    "items": list(r.items) if r.items is not None else None,
                    "source": r.source,
                    "locked": r.locked,
                }
                for r in rows
            ],
            "deleted": [] if full else sorted(names - present),
        }
        _add_replies(reply, sheet_replies, graph_compiles, graph_calcs, points)
        return reply

    def _sheets_of(self, problem: int, session: Session) -> ProblemSheets:
        if problem not in self.sheets:
            from cassim.device.sheets import ProblemSheets  # noqa: PLC0415 (loads SymPy)

            self.sheets[problem] = ProblemSheets(session)
        return self.sheets[problem]

    def reset(self, journals: dict[int, list[Op]]) -> None:
        """Forget everything and rebuild each Problem by replaying its journal. The next reply for
        each Problem is a full one, since the UI did not see the replay's replies. A sheet's
        random numbers are drawn again, as Ctrl+R draws them (decision 0031)."""
        self.sessions.clear()
        self.sheets.clear()
        for problem, ops in journals.items():
            self.apply(problem, ops)
        self._sent.clear()


class Engine(Protocol):
    """The async side the UI talks to."""

    async def run(self, problem: int, ops: list[Op]) -> Reply: ...

    async def live(self, problem: int, ops: list[Op], heard: Callable[[News], None]) -> Reply:
        """`run`, with an entry that the person watches: `heard` is told what it shows and asks,
        and `say` is how they answer."""
        ...

    def say(self, said: Said) -> None:
        """Tell the live run what the person did. Nothing happens when there is none."""

    async def reset(self, journals: dict[int, list[Op]]) -> None:
        """Replace the engine's state with a replay of `journals` (after a Cancel)."""

    def cancel(self) -> bool:
        """Stop the run in progress. False when this engine cannot be interrupted."""
        ...


class LocalEngine:
    """An `EngineCore` called in-process: nothing can interrupt it, so Cancel is refused."""

    def __init__(self, dialect: Dialect | None = None) -> None:
        self.core = EngineCore(dialect)
        self._said: list[Said] = []
        self._spoken: asyncio.Event | None = None  # there while a live run goes on

    async def run(self, problem: int, ops: list[Op]) -> Reply:
        return self.core.apply(problem, ops)

    async def live(self, problem: int, ops: list[Op], heard: Callable[[News], None]) -> Reply:
        self._said, self._spoken = [], asyncio.Event()
        run = LiveRun(self.core, problem, ops)
        try:
            while True:
                said, self._said = self._said, []
                self._spoken.clear()
                update = run.advance(said)
                if update["reply"] is not None:
                    return update["reply"]
                if update["news"] is not None:
                    heard(update["news"])
                if update["wait"] == 0:
                    await asyncio.sleep(0)
                    continue
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._spoken.wait(), update["wait"])
        finally:
            run.close()
            self._spoken = None

    def say(self, said: Said) -> None:
        if self._spoken is not None:
            self._said.append(said)
            self._spoken.set()

    async def reset(self, journals: dict[int, list[Op]]) -> None:
        self.core.reset(journals)

    def cancel(self) -> bool:
        return False


# ---- the UI side --------------------------------------------------------------------------------


class VariableStore:
    """The UI's copy of one Problem's variable list, kept up to date from the engine's replies.

    Each name has a revision of the store's own, raised when its row changes, so a page can record
    what it drew and redraw only when a revision it used is newer (FR-DOC-008). The store's
    revisions are its own, so they keep rising when a Cancel replaces the engine.
    """

    def __init__(self) -> None:
        self._rows: dict[str, VariableInfo] = {}
        self._revisions: dict[str, int] = {}
        self.revision = 0

    def _set(self, name: str, row: VariableInfo | None) -> None:
        if self._rows.get(name) == row:
            return
        if row is None:
            del self._rows[name]
        else:
            self._rows[name] = row
        self.revision += 1
        self._revisions[name] = self.revision

    def apply(self, reply: Reply) -> None:
        rows = {
            row["name"]: VariableInfo(
                row["name"],
                row["text"],
                row["latex"],
                row["is_function"],
                tuple(row["items"]) if row["items"] is not None else None,
                row.get("source", ""),
                row.get("locked", False),
            )
            for row in reply["changed"]
        }
        gone = set(reply["deleted"])
        if reply["full"]:
            gone |= set(self._rows) - set(rows)
        for name in sorted(gone & set(self._rows)):
            self._set(name, None)
        for name, row in rows.items():
            self._set(name, row)

    def variables(self) -> list[VariableInfo]:
        return [self._rows[name] for name in sorted(self._rows)]

    def revision_of(self, name: str) -> int:
        return self._revisions.get(name, 0)

    def get(self, name: str) -> VariableInfo | None:
        return self._rows.get(name)


class RemoteSession:
    """The UI's view of one Problem's session while the maths runs elsewhere.

    It looks like a `Session` to the device model, but `eval` is not available: the Calculator
    notices `deferred` and hands the entry to the app's `Runner` instead.
    """

    deferred = True

    def __init__(self, problem_id: int, settings: Settings | None = None) -> None:
        self.id = problem_id
        self._settings = settings if settings is not None else Settings()
        self.journal: list[Op] = []  # ops the engine has accepted: the state, as a replay
        self.outbox: list[Op] = []  # ops it has not seen yet
        self.awake = False  # the engine may run the Problem's pseudocode and Python
        self._replay_wakes = False  # and will after a replay of the journal
        self.store = VariableStore()
        # Sheet replies by page id, until the page takes them (`cassim.device.sheet_link`)
        self.sheet_inbox: dict[int, list[SheetReply]] = {}
        self.graph_inbox: dict[str, list[GraphCompileReply]] = {}
        self.points_inbox: dict[str, list[GraphPointsReply]] = {}
        self.graph_calc_inbox: list[GraphCalcReply] = []  # until the Graphs page takes them
        # The lists the Problem's scatter plots worked out from expressions: for each, what it
        # was asked for and its numbers (`pages.graphs`)
        self.worked_lists: dict[str, tuple[object, tuple[float | None, ...]]] = {}
        if self._settings != Settings():
            self.outbox.append(settings_op(self._settings))

    @property
    def settings(self) -> Settings:
        return self._settings

    @settings.setter
    def settings(self, settings: Settings) -> None:
        if settings != self._settings:
            self._settings = settings
            self.outbox.append(settings_op(settings))

    def set(self, **changes: str) -> None:
        self.settings = updated(self._settings, changes)

    def new_problem(self) -> None:
        self.outbox.append({"op": "new_problem"})

    def store_numbers(self, numbers: dict[str, float]) -> None:
        self.outbox.append(store_op(numbers))

    def set_ans(self, line: str | None) -> None:
        self.outbox.append({"op": "ans", "line": line})

    def eval(
        self,
        line: str,
        *,
        approximate: bool = False,
        answers: Sequence[str | None] | None = None,
        traced: bool = False,
    ) -> Result:
        msg = "a RemoteSession evaluates through the app's Runner, not synchronously"
        raise NotImplementedError(msg)

    def _row(self, name: str) -> VariableInfo | None:
        return self.store.get(variable_key(self._settings, name))

    def is_function(self, name: str) -> bool:
        row = self._row(name)
        return is_builtin(name.casefold()) or (row is not None and row.is_function)

    def is_defined(self, name: str) -> bool:
        """Defined in the engine's reply, or by an op still queued for it: at load in the
        browser a Notes Math Box's `a:=5` or a slider's value has not been sent yet, and a
        Graphs page must not offer a slider that would set it back to 1 (review)."""
        key = variable_key(self._settings, name)
        return self.store.get(key) is not None or key in self._queued_names()

    def is_queued(self, name: str) -> bool:
        """Whether an op not yet answered may store `name`, so what the store has of it is old."""
        return variable_key(self._settings, name) in self._queued_names()

    def _queued_names(self) -> frozenset[str]:
        """The names the queued ops may store, as the store keys them. A false alarm only
        means a slider is not offered; a new Problem queued starts again with nothing."""
        found: list[str] = []
        for op in self.outbox:
            line = ""
            if op["op"] == "new_problem":
                found.clear()
            elif op["op"] == "store":
                found.extend(op["numbers"])
            elif op["op"] == "graph_compile":
                found.append(op["name"])
            elif op["op"] == "eval" or op["op"] == "graph_calc":
                line = op["line"]
            for match in _ASSIGNED.finditer(line):
                found.extend(name for name in match.groups() if name)
        return frozenset(variable_key(self._settings, name) for name in found)

    def variables(self) -> list[VariableInfo]:
        return self.store.variables()

    def revision_of(self, name: str) -> int:
        """When the variable `name` last changed, by the store's count (FR-DOC-008)."""
        return self.store.revision_of(variable_key(self._settings, name))

    # ---- the Runner's side ------------------------------------------------------------------

    def take(self) -> list[Op]:
        """The queued ops, for sending. They stay queued until `accept`."""
        return list(self.outbox)

    def accept(self, sent: list[Op], reply: Reply) -> None:
        """The engine applied `sent`: move them to the journal and take its changes. Only the
        queued ops that went with it leave the outbox: `sent` also holds the entry's own op, and
        an op queued while it ran (a setting changed meanwhile) waits for the next send."""
        taken = 0
        while taken < min(len(sent), len(self.outbox)) and sent[taken] is self.outbox[taken]:
            taken += 1
        del self.outbox[:taken]
        self.store.apply(reply)
        self.awake = self.awake or any(_wakes(op) for op in sent)
        if self.awake and not self._replay_wakes and has_code(self):
            # what woke it may not be kept, or be kept as an entry that runs nothing
            self.journal.append(graph_calc_op(-1, "0", wakes=True))
            self._replay_wakes = True
        self.journal.extend(_kept_ops(sent, reply))
        for sheet in reply.get("sheets", []):
            self.sheet_inbox.setdefault(sheet["page"], []).append(sheet)
        for graph in reply.get("graph_compiles", []):
            self.graph_inbox.setdefault(graph["name"], []).append(graph)
        self.graph_calc_inbox.extend(reply.get("graph_calcs", []))
        for points in reply.get("graph_points", []):
            self.points_inbox.setdefault(points["name"], []).append(points)

    def compact(self, page: int, restore: SheetOp) -> None:
        """Keep one op for a sheet in the journal: `restore` with its contents now, where its
        last op was. A rebuild then replays the sheet as it is, not every edit (decision 0031).
        An entry made between two of its edits replays against the sheet's later state."""
        last = max(
            (n for n, op in enumerate(self.journal) if op["op"] == "sheet" and op["page"] == page),
            default=None,
        )
        if last is None:
            return
        self.journal[last] = restore
        self.journal[:last] = [
            op for op in self.journal[:last] if not (op["op"] == "sheet" and op["page"] == page)
        ]


def _wakes(op: Op) -> bool:
    """Whether the engine lets the Problem's code run from this op on."""
    if op["op"] == "eval":
        return not op.get("opening") and not op.get("keep_ans")
    return op["op"] == "graph_calc" and op.get("wakes", False)


def _kept_ops(sent: list[Op], reply: Reply) -> Iterator[Op]:
    """The ops that changed something the engine keeps, which a replay needs. A `graph_calc` did
    if its reply says so: a Math Box may store (`a:=5`, `CopyVar a,b`). A program run live had
    keys and answers that a replay does not, so what it left is kept in its place."""
    replies = iter(reply.get("graph_calcs", []))
    result = reply["result"]
    for op in sent:
        if op["op"] == "eval" and op.get("live"):
            yield _after_live(op, result)
        elif op["op"] == "graph_calc":
            answered = next(replies, None)
            if answered is not None and answered.get("stored"):
                yield op
        elif op["op"] != "graph_points" and not (op["op"] == "sheet" and op["action"] == "view"):
            yield op


def _after_live(op: EvalOp, result: ResultPayload | None) -> EvalOp:
    """What a replay does for an entry that was run live."""
    line, approximate = op["line"], op["approximate"]
    if result is None or result["ran"] is None:
        return eval_op(line, approximate=approximate)
    changes = tuple((name, source) for name, source in result["ran"])
    printed = tuple(result["printed"])
    kept = Kept(result["text"], result["full"], result["error"], printed, changes)
    return reopen_op(line, approximate=approximate, kept=kept)
