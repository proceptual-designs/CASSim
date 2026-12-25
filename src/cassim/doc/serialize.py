"""Documents as plain, versioned JSON (FR-DOC-003, FR-DOC-004).

Each page type writes and reads its own part of the file (`PageType.dump` and `load`). A page
saves what was typed, not results: loading replays it, so every result and variable is recomputed
by the engine and a file can never hold a stale answer. Random results therefore differ after a
load. The file names its device (FR-PROF-009); one with no name is an Nspire document.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Generator
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from cassim.core.settings import Settings, updated
from cassim.device.engine import RemoteSession, local_session
from cassim.doc import layouts
from cassim.doc.document import EMPTY, SPLIT, Document, Page, PageTypes, Problem

if TYPE_CHECKING:
    from cassim.core.session import Session

# Schema 2 writes Calculator rows as runs of text. Schema 3 adds the optional split-app state to
# spreadsheet pages. Schema 4 adds complete Graphs and Data & Statistics page state. Schema 5 keeps
# a sheet page's other apps as one list of up to three panes (decision 0034 item 2).
# Schema 6 adds split pages: a page of the kind "split" with its panes, layout, focus and dividers.
# At the v1.0 release the format restarts at 1 (PLAN.md section 12, A8).
SCHEMA = 6
FORMAT = "cassim-document"
FIRST_DEVICE = "nspire"  # files written before files named their device
SUFFIX = ".cassim"
"""Import and Export read and write only this native format (FR-DOC-006, decision 0049). Export
names the app with a letter before it (`homework.n.cassim`, `cassim.devices.export_name`).
Foreign formats such as `.tns`, if ever supported, are other entries under Import and Export."""
OLD_SUFFIX = ".cassim.json"  # what Export wrote before decision 0049; Import still takes it
OPEN_EXTENSIONS = ("cassim", "json")
"""What Import offers. Browsers filter on the last extension only, so `.n.cassim` files are
offered as `cassim` and old `.cassim.json` ones as `json`; the app named inside the file decides,
and anything that is not a CASSim document fails in `parse`."""


class DocumentFileError(ValueError):
    """The text is not a CASSim document this version can open."""


# ---- documents ------------------------------------------------------------------------------


def to_dict(document: Document) -> dict[str, Any]:
    """The document as JSON-ready data."""
    problems = []
    for problem in document.problems:
        problems.append({"pages": [_page_dict(page) for page in problem.pages]})
    return {
        "format": FORMAT,
        "schema": SCHEMA,
        "device": document.types.device,
        "name": document.name,
        "settings": {key: str(value) for key, value in asdict(document.settings).items()},
        "problem": document.problem,
        "page": document.page,
        "problems": problems,
    }


def _page_dict(page: Page) -> dict[str, Any]:
    item: dict[str, Any] = {"kind": str(page.kind)}
    if page.panes:
        item["layout"], item["focus"] = page.layout, page.focus
        item["split"] = list(page.split)
        item["panes"] = [_page_dict(pane) for pane in page.panes]
    elif page.model is not None:
        item.update(page.type.dump(page.model))
    return item


def dumps(document: Document, *, compact: bool = False) -> str:
    """The document's text: indented for an exported file, which people may read, or with no
    spaces at all for browser storage (`compact`)."""
    if compact:
        return json.dumps(to_dict(document), ensure_ascii=False, separators=(",", ":"))
    return json.dumps(to_dict(document), ensure_ascii=False, indent=1)


def _migrate_page(page: dict[str, Any]) -> None:
    kind = page.get("kind")
    if kind == "spreadsheet":
        _migrate_sheet_panes(page)
    elif kind == "graphs":
        page.setdefault("window", [-10.0, 10.0, -20 / 3, 20 / 3])
        page.setdefault("show_axes", True)
        page.setdefault("show_end_values", True)
        page.setdefault("grid_style", "none")
        page.setdefault("functions", [])
        page.setdefault("active", 0)
    elif kind == "statistics":
        page.setdefault("x", "")
        page.setdefault("y", "")
        page.setdefault("summary", "")
        page.setdefault("split", "")
        page.setdefault("plot", "dot")
        page.setdefault("function", "")
        page.setdefault("plot_value", "")
        page.setdefault("window", None)


def _migrate_sheet_panes(page: dict[str, Any]) -> None:
    """Schema 3 and 4 kept a sheet's plots (`split_statistics`) and one Shade P Value pane
    (`shade_alternative`, a 1-Prop z Test) apart; schema 5 has one list of panes."""
    if "panes" in page:
        return
    panes: list[Any] = []
    alternative = page.pop("shade_alternative", None)
    if alternative in (0, 1, 2) and not isinstance(alternative, bool):
        panes.append({"kind": "shade", "variable": "z", "alternative": alternative})
    saved = page.pop("split_statistics", [])
    if isinstance(saved, list):
        panes[:0] = [
            {"kind": "statistics", **statistics}
            for statistics in saved
            if isinstance(statistics, dict)
        ]
    page["panes"] = panes


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Bring older files up to `SCHEMA` (FR-DOC-004)."""
    if data.get("format") != FORMAT:
        msg = "this is not a CASSim document"
        raise DocumentFileError(msg)
    version = data.get("schema")
    if not isinstance(version, int) or version < 1:
        msg = "the document has no valid schema version"
        raise DocumentFileError(msg)
    if version > SCHEMA:
        msg = f"the document was saved by a newer CASSim (schema {version}, this reads {SCHEMA})"
        raise DocumentFileError(msg)
    if version < SCHEMA:
        for problem in data.get("problems", []):
            if not isinstance(problem, dict):
                continue
            for page in problem.get("pages", []):
                if not isinstance(page, dict):
                    continue
                _migrate_page(page)
        data["schema"] = SCHEMA
    return data


def from_dict(
    data: dict[str, Any],
    types: PageTypes,
    sessions: Callable[[Settings], Session | RemoteSession] = local_session,
) -> Document:
    """Rebuild a document, replaying every entry through the engine (all in this process)."""
    steps = replay_steps(data, types, sessions)
    while True:
        try:
            next(steps)  # a deferred session would yield here; `Session` never does
        except StopIteration as done:
            return done.value


def replay_steps(
    data: dict[str, Any],
    types: PageTypes,
    sessions: Callable[[Settings], Session | RemoteSession],
) -> Generator[Any, None, Document]:
    """Replay a document's entries: the public interface for loading, shared by `from_dict` (all in
    this process) and `Runner.load` (through a worker).

    A generator: each time an entry waits for a remote engine it yields the page model that is
    waiting, the driver evaluates it (`Runner.evaluate`) and resumes; the finished Document is the
    return value (`StopIteration.value`). Sessions that never yield run straight through."""
    data = migrate(data)
    device = data.get("device", FIRST_DEVICE)
    if device != types.device:
        msg = f"the document is for the {device} device, which this build does not hold"
        raise DocumentFileError(msg)
    try:
        settings = updated(Settings(), dict(data.get("settings", {})))
        document = Document(types, str(data.get("name", "Untitled")), settings, sessions)
        document.problems.clear()
        for saved in data["problems"]:
            document.problem = len(document.problems) - 1
            document.add_problem()  # a fresh Problem (and Session) at the end, with one page
            problem = document.problems[document.problem]
            yield from _load_pages(problem, saved["pages"])
        document.go(
            min(int(data.get("problem", 0)), len(document.problems) - 1),
            0,
        )
        document.page = max(
            0, min(int(data.get("page", 0)), len(document.problems[document.problem].pages) - 1)
        )
    except (KeyError, TypeError, ValueError) as error:
        msg = f"the document is damaged: {error}"
        raise DocumentFileError(msg) from error
    document.forget_history()
    return document


def _load_pages(problem: Problem, saved: list[dict[str, Any]]) -> Generator[Any]:
    """A Problem's pages. Those whose names the others use go first (`PageType.names`): a
    Calculator page's `f1(3)` or `mean(xs)` is worked out again whichever page is before which."""
    every: list[dict[str, Any]] = []  # each application's part of the file, in page order
    for data in saved:
        every += data["panes"] if data["kind"] == SPLIT.kind else [data]

    def later(at: int) -> bool:
        kind = every[at]["kind"]
        return kind == EMPTY.kind or not problem.types[kind].names

    # (a pane cannot itself be split: `types` has no such kind, so `later` refuses it)
    found: dict[int, Page] = {}
    problem.pages.clear()
    others = any(later(at) for at in range(len(every)))
    for at in sorted(range(len(every)), key=later):
        page = found[at] = yield from _load_app(problem, every[at])
        problem.pages.append(page)  # a page may look for those before it
        if others and not later(at):
            page.type.after(page.model)
    apps = iter(found[at] for at in range(len(every)))
    problem.pages[:] = [
        _split_page(data, [next(apps) for _ in data["panes"]])
        if data["kind"] == SPLIT.kind
        else next(apps)
        for data in saved
    ]
    for page in problem.apps:
        page.type.after(page.model)


def _load_app(problem: Problem, data: dict[str, Any]) -> Generator[Any, None, Page]:
    if data["kind"] == EMPTY.kind:
        return Page(EMPTY)
    page_type = problem.types[data["kind"]]
    model = yield from page_type.load(page_type, problem, data)
    return Page(page_type, model)


def _split_page(data: dict[str, Any], panes: list[Page]) -> Page:
    layout = int(data["layout"])
    if layouts.SIZES[layout] != len(panes) or len(panes) == 1:
        msg = f"layout {layout} does not have {len(panes)} panes"
        raise ValueError(msg)
    across, down = (float(part) for part in data["split"])
    focus = max(0, min(int(data["focus"]), len(panes) - 1))
    return Page(SPLIT, None, panes, layout, focus, layouts.moved((across, down), 0, 0))


def parse(text: str) -> dict[str, Any]:
    """The JSON of a document file, checked to be an object."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as error:
        msg = f"the file is not valid JSON: {error}"
        raise DocumentFileError(msg) from error
    if not isinstance(data, dict):
        msg = "this is not a CASSim document"
        raise DocumentFileError(msg)
    return data


def loads(text: str, types: PageTypes) -> Document:
    return from_dict(parse(text), types)
