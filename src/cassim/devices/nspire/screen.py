"""The screen buffer (FR-DEV-001): what a Calculator page shows, as data a GUI can draw.

It holds LaTeX and plain text only; the GUI decides fonts, sizes and layout.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from cassim.core.results import Result
from cassim.device.editor import Kind, Node, Template, estimated_width
from cassim.device.editor_ast import result_latex, result_row, text_ems
from cassim.device.menu import MenuView
from cassim.devices.nspire.pages.calculator import calculator_of, calculator_on
from cassim.devices.nspire.pages.graphs import entry_text, graphs_of
from cassim.devices.nspire.pages.spreadsheet import SheetScreen, spreadsheet_of
from cassim.devices.nspire.pages.statistics import statistics_of
from cassim.devices.nspire.pages.written import written_of
from cassim.doc.document import EMPTY, Document, Page


@dataclass(frozen=True)
class Line:
    kind: Literal["entry", "result"]
    latex: str
    text: str
    selected: bool = False  # Up has picked this row for recall
    part: bool = False  # the LaTeX draws its own cursor and selection (the row was moved into)
    warnings: tuple[str, ...] = ()  # an entry row's warning triangle (FR-CALC-007)
    error: bool = False  # error result text is drawn as ordinary text to keep ASCII quotes straight
    width: float = 0.0  # about how wide the row is drawn, in ems (`editor.estimated_width`)
    # The maths tree the row is drawn from (decision 0038); None when there is none (a message,
    # an error, a result SymPy draws): the GUI then draws `latex`
    row: tuple[Node, ...] | None = None
    printed: tuple[str, ...] = ()  # what a program showed, on lines above its result


@dataclass(frozen=True)
class Tile:
    """One page in the page sorter."""

    problem: int  # numbered from 0
    page: int
    lines: tuple[str, ...]  # its thumbnail
    current: bool  # the highlighted page: Enter opens it, Delete removes it


@dataclass(frozen=True)
class Screen:
    title: str  # "1.1" (problem.page)
    status: str
    lines: tuple[Line, ...]
    entry: str  # LaTeX of the entry line, cursor drawn
    error: str | None
    menu: MenuView | None = None  # drawn over the page while a menu is open
    # The page type's name when the page has no model yet (Notes...): the GUI shows a
    # notice instead of an entry line. None on a page that works.
    stub: str | None = None
    # The page sorter, drawn on the screen in place of the page: a row of tiles per Problem.
    sorter: tuple[tuple[Tile, ...], ...] | None = None
    sheet: SheetScreen | None = None  # a Lists & Spreadsheet page
    graphs: bool = False  # a Graphs page with its own view
    empty: bool = False  # a pane of a split page with no application yet
    error_title: str = "Error"  # the dialog's title ("Warning" for Show Warning Info)


def _result_latex(result: Result) -> str:
    """A result is drawn from its text through the editor tree, as the same row is once picked
    and moved into (decision 0035 stage 3); SymPy's LaTeX is the fallback."""
    if result.error is not None:
        return result.latex
    return common_logs(result_latex(result.text) or result.latex)


# `log(` drawn by the editor tree as a Catalog name, not as part of a longer one
_PLAIN_LOG = re.compile(r"(?<!\\mathrm\{.\})\\mathrm\{l\}\\mathrm\{o\}\\mathrm\{g\}((?:\\left)?\()")


def common_logs(latex: str) -> str:
    """A one-argument `log(` in a history row drawn `log₁₀(`, as the device draws both the
    entry and the result once Enter is pressed (emulator run 9, R9-A3). The entry line being
    typed keeps `log(`."""
    return _PLAIN_LOG.sub(lambda found: r"\log_{10}" + found[1], latex)


def common_log_row(row: Sequence[Node]) -> tuple[Node, ...]:
    """The tree a history row is drawn from, with each one-argument `log(…)` made the log
    template with base 10, as `common_logs` does for the LaTeX (R9-A3). A new tree: the one
    given may be shared (`result_row` is cached)."""
    out: list[Node] = []
    index = 0
    while index < len(row):
        node = row[index]
        if isinstance(node, Template):
            out.append(
                Template(node.kind, [list(common_log_row(s)) for s in node.slots], node.cols)
            )
            index += 1
            continue
        end = _log_argument_end(row, index)
        if end is None:
            out.append(node)
            index += 1
            continue
        argument = list(common_log_row(row[index + 4 : end]))
        out.append(Template(Kind.LOG, [["1", "0"], argument]))
        index = end + 1
    return tuple(out)


def _log_argument_end(row: Sequence[Node], index: int) -> int | None:
    """Where the `)` closing a one-argument `log(` that starts at `index` is, or None when
    `log(` does not start there, is the end of a longer name, or has a second argument."""
    if [*row[index : index + 4]] != ["l", "o", "g", "("]:
        return None
    before = row[index - 1] if index else None
    if isinstance(before, str) and (before.isalnum() or before == "_"):
        return None
    depth = 0
    for at in range(index + 3, len(row)):
        node = row[at]
        if node in ("(", "[", "{"):
            depth += 1
        elif node in (")", "]", "}"):
            depth -= 1
            if depth == 0:
                return at
        elif node == "," and depth == 1:
            return None
    return None


def page_name(page: Page, names: Mapping[str, str] | None = None) -> str:
    """What the device calls this page's type (`names` comes from the profile), or a split page's
    applications."""
    if page.panes:
        return ", ".join(page_name(app, names) for app in page.apps) or "Empty"
    return (names or {}).get(str(page.kind), str(page.kind))


def thumbnail(page: Page, rows: int = 3, names: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """The last few lines of a page as plain text, for the page sorter; a split page's
    applications by name."""
    if page.panes:
        return tuple(page_name(app, names) for app in page.apps)
    sheet = spreadsheet_of(page)
    if sheet is not None:
        headings = ", ".join(shown for _, shown, _ in sheet.columns if shown)
        return (
            page_name(page, names),
            *((headings,) if headings else ()),
            f"{len(sheet.cells)} cells",
        )
    statistics = statistics_of(page)
    if statistics is not None:
        if statistics.x_name and statistics.y_name:
            variables = f"{statistics.y_name} vs {statistics.x_name}"
        elif statistics.x_name:
            variables = f"X: {statistics.x_name}"
        elif statistics.y_name:
            variables = f"Y: {statistics.y_name}"
        else:
            variables = "(no variables)"
        return (page_name(page, names), variables, statistics.plot_type.value)
    graphs = graphs_of(page)
    if graphs is not None:
        functions = (entry_text(item) for item in graphs.functions if item.expression)
        return (page_name(page, names), *functions)
    if calculator_of(page) is None:
        notes = written_of(page)
        text = "(not built yet)" if notes is None else notes.written()
        written = [line for line in text.splitlines() if line.strip()]
        return (page_name(page, names), *written[:rows])
    lines = [
        text
        for entry in calculator_on(page).history[-rows:]
        for text in (entry.text, entry.result.text)
    ]
    return tuple(lines[-rows:])


def sorter_tiles(
    document: Document, names: Mapping[str, str] | None = None
) -> tuple[tuple[Tile, ...], ...]:
    """Every page as a tile, a row per Problem; the current page is highlighted."""
    here = (document.problem, document.page)
    return tuple(
        tuple(
            Tile(p, q, thumbnail(page, names=names), (p, q) == here)
            for q, page in enumerate(problem.pages)
        )
        for p, problem in enumerate(document.problems)
    )


def render(
    document: Document,
    status: str = "",
    menu: MenuView | None = None,
    names: Mapping[str, str] | None = None,
    *,
    sorter: bool = False,
) -> Screen:
    """Describe the current page, or the page sorter over it. A page without a model is a stub:
    only its type's name."""
    title = f"{document.problem + 1}.{document.page + 1}"
    if sorter:
        return Screen(title, status, (), "", None, menu, sorter=sorter_tiles(document, names))
    sheet = spreadsheet_of(document.current)
    if sheet is not None:
        return Screen(title, status, (), "", None, menu, sheet=sheet.screen())
    if graphs_of(document.current) is not None:
        return Screen(title, status, (), "", None, menu, graphs=True)
    page = calculator_of(document.current)
    if document.current.type is EMPTY:
        return Screen(title, status, (), "", None, menu, empty=True)
    if page is None:
        return Screen(title, status, (), "", None, menu, page_name(document.current, names))
    lines: list[Line] = []
    for index, entry in enumerate(page.history):
        for kind in ("entry", "result"):
            picked = page.recall == (index, kind)
            latex = common_logs(entry.latex) if kind == "entry" else _result_latex(entry.result)
            text = entry.text if kind == "entry" else entry.result.text
            editor = page.recall_editor
            part = picked and page.recall_touched and editor is not None
            if part and editor is not None:  # drawn from its editor: its cursor and selection show
                # no bold names: a history row is drawn without them (emulator check 4, A4)
                latex = editor.latex()
            warnings = entry.result.warnings if kind == "entry" else ()
            row: tuple[Node, ...] | None = None
            if part and editor is not None:
                width = estimated_width(editor.root)
                row = tuple(editor.root)
            elif kind == "entry" and entry.nodes:
                width = estimated_width(list(entry.nodes))
                row = common_log_row(entry.nodes)
            else:
                width = text_ems(text)
                if kind == "result" and entry.result.error is None:
                    found = result_row(text)
                    row = None if found is None else common_log_row(found)
            shown = latex or rf"\text{{{text}}}"
            lines.append(
                Line(
                    kind,
                    shown,
                    text,
                    picked,
                    bool(part),
                    warnings,
                    kind == "result" and entry.result.error is not None,
                    width,
                    row,
                    entry.result.printed if kind == "result" else (),
                )
            )
    return Screen(
        title,
        status,
        tuple(lines),
        page.editor.latex(is_defined=page.session.is_defined),
        page.error,
        menu,
        error_title=page.error_title,
    )
