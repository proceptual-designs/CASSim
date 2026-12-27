"""Documents, Problems and Pages (FR-DOC-001, FR-DOC-002, FR-DOC-005).

A document holds Problems; a Problem holds Pages and one variable namespace (a `Session`), so a new
Page keeps the variables and a new Problem starts clean. The document settings apply to every
Problem.

Page types are registered, not named here (FR-PROF-006, decision 0032): a device gives the document
its `PageTypes`, and each `PageType` makes, saves and loads its own page model. A type whose `new`
gives None is a placeholder for a page that is not built yet.

A page can be split into up to four panes, each an application of its own (FR-DOC-009). The panes
are `Page` objects held by a page of the type `SPLIT`, and `Document.current` is the one in use,
so everything that acts on the current page acts on that pane. Every change to a split page replaces
the page that holds the panes, which is all that undo needs to put it back.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from cassim.core.dialect import Dialect, default_dialect
from cassim.core.settings import Settings
from cassim.device.clipboard import Clipboard
from cassim.device.engine import RemoteSession, local_session
from cassim.doc import layouts

if TYPE_CHECKING:
    from cassim.core.session import Session

MAX_PAGES = 50  # per Problem, as on the emulator (docs/testing/emulator-editor-capture.md)


def _no_model(problem: Problem) -> None:
    return None


def _dump_nothing(model: object) -> dict[str, Any]:
    return {}


def _after_nothing(model: object) -> None:
    return None


def _load_new(
    page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Any, None, Any]:
    """Load a page that saves nothing: a new model. (A generator that never yields.)"""
    yield from ()
    return page_type.new(problem)


@dataclass(frozen=True)
class PageType:
    """One kind of page, as its device registers it.

    `load` is a generator so a page can replay entries through an engine in another worker: it
    yields whatever is waiting to be evaluated (see `serialize.replay_steps`) and returns the model.
    """

    kind: str  # what a file stores, and what the menus ask for
    title: str  # what the device calls it
    new: Callable[[Problem], Any] = _no_model  # the page's model; None for a page not built yet
    dump: Callable[[Any], dict[str, Any]] = _dump_nothing  # the model's part of a document file
    load: Callable[[PageType, Problem, dict[str, Any]], Generator[Any, None, Any]] = _load_new
    # Called once all the pages of the model's Problem are loaded: a sheet rebuilds itself in the
    # engine then, so its saved values win over the Problem's older Calculator entries.
    after: Callable[[Any], None] = _after_nothing
    # Whether the page names things the Problem's other pages use (a graph's `f1`, a sheet's
    # columns). It is loaded before them, wherever it is, so that their entries find those names;
    # `after` is then called twice, before the others and once they are all loaded.
    names: bool = False


class PageTypes:
    """A device's page types, by kind. The first is the type of a new document's only page."""

    def __init__(self, device: str, types: tuple[PageType, ...]) -> None:
        self.device = device  # the device's id, written into every file (FR-PROF-009)
        self._types = {str(page_type.kind): page_type for page_type in types}
        self.default = types[0]

    def __getitem__(self, kind: str) -> PageType:
        try:
            return self._types[str(kind)]
        except KeyError:
            msg = f"{kind!r} is not a page type of the {self.device} device"
            raise ValueError(msg) from None

    def __iter__(self) -> Iterator[PageType]:
        return iter(self._types.values())


SPLIT = PageType("split", "Split page")  # a page that holds panes
EMPTY = PageType("empty", "Empty")  # a pane with no application yet


@dataclass
class Page:
    type: PageType
    model: Any = None  # None on a page whose type is not built yet
    panes: list[Page] = field(default_factory=list)  # a SPLIT page's, in the layout's order
    layout: int = 1  # `layouts` number
    focus: int = 0  # which pane is in use
    split: layouts.Split = layouts.MIDDLE

    @property
    def kind(self) -> str:
        return self.type.kind

    @property
    def shown(self) -> Page:
        """The application in use: the page itself, or a split page's pane."""
        return self.panes[self.focus] if self.panes else self

    @property
    def apps(self) -> list[Page]:
        """The page's applications, leaving out empty panes."""
        return [pane for pane in self.panes if pane.type is not EMPTY] if self.panes else [self]

    @property
    def in_turn(self) -> list[Page]:
        """The applications clockwise from the top left (`layouts.clockwise`)."""
        panes = [self.panes[n] for n in layouts.clockwise(self.layout)] if self.panes else [self]
        return [pane for pane in panes if pane.type is not EMPTY]


@dataclass
class Problem:
    session: Session | RemoteSession
    clipboard: Clipboard
    types: PageTypes
    pages: list[Page] = field(default_factory=list)

    @property
    def apps(self) -> list[Page]:
        """Every application of every page."""
        return [app for page in self.pages for app in page.apps]

    def new_page(self, kind: str) -> Page:
        page_type = self.types[kind]
        return Page(page_type, page_type.new(self))


@dataclass(frozen=True)
class _Layout:
    """Which pages sit in which Problems, and where we are (for document undo)."""

    problems: tuple[tuple[Problem, tuple[Page, ...]], ...]
    problem: int
    page: int
    # A page move's step: the page it arrived on (the page itself: an id can be reused once a
    # page is freed) and that page's own undo state then. It is undone before the page's own
    # steps only if the page has not changed since.
    mark: tuple[Page, object] | None = None


def _without(layout: _Layout, page: Page) -> _Layout:
    """`layout` with `page` taken out; where it was at stays on the same page, or on the one
    `delete_page` would go to. A Problem left with no pages is left out."""
    problems: list[tuple[Problem, tuple[Page, ...]]] = []
    at_problem, at_page = layout.problem, layout.page
    for p, (problem, pages) in enumerate(layout.problems):
        q = next((q for q, each in enumerate(pages) if each is page), None)
        if q is None:
            problems.append((problem, pages))
            continue
        kept = pages[:q] + pages[q + 1 :]
        if kept:
            problems.append((problem, kept))
            if p == layout.problem and q <= layout.page:
                at_page = layout.page - 1 if q < layout.page else min(q, len(kept) - 1)
        elif p < layout.problem:
            at_problem -= 1
        elif p == layout.problem:
            at_page = 0
    if not problems:
        return layout  # never a document with no pages
    at_problem = min(at_problem, len(problems) - 1)
    return replace(layout, problems=tuple(problems), problem=at_problem, page=at_page)


class Document:
    """The pages in order, grouped by Problem, and which page is showing."""

    def __init__(
        self,
        types: PageTypes,
        name: str = "Untitled",
        settings: Settings | None = None,
        sessions: Callable[[Settings], Session | RemoteSession] = local_session,
        dialect: Dialect | None = None,
    ) -> None:
        self.types = types
        self.name = name
        self.sessions = sessions  # makes each Problem's session (a RemoteSession in the browser)
        dialect = dialect if dialect is not None else default_dialect()
        self.dialect = dialect  # the CAS dialect of the device the document belongs to
        self.settings = settings if settings is not None else dialect.default_settings()
        self.clipboard = Clipboard()  # shared by every page, so copy works across them
        self.problems: list[Problem] = []
        self.problem = 0  # the current Problem
        self.page = 0  # the current Page within it
        self._new_problem(types.default.kind)
        self._undo: list[_Layout] = []  # structure only; page contents have their own undo
        self._redo: list[_Layout] = []

    # ---- looking ---------------------------------------------------------------------------

    @property
    def whole(self) -> Page:
        """The page showing, with its panes if it is split."""
        return self.problems[self.problem].pages[self.page]

    @property
    def current(self) -> Page:
        """The application in use: the page showing, or the pane of it with the focus."""
        return self.whole.shown

    def sorter(self) -> list[tuple[int, int, str]]:
        """Every page as (problem, page, kind), numbered from 0, for the page sorter."""
        return [
            (p, q, page.kind)
            for p, problem in enumerate(self.problems)
            for q, page in enumerate(problem.pages)
        ]

    def can_add_page(self) -> bool:
        return len(self.problems[self.problem].pages) < MAX_PAGES

    # ---- adding and removing ---------------------------------------------------------------

    def add_problem(self, kind: str | None = None) -> Page:
        """Insert a Problem after the current one, with one page, and go to it."""
        self._remember()
        return self._new_problem(kind or self.types.default.kind)

    def _new_problem(self, kind: str) -> Page:
        problem = Problem(self.sessions(self.settings), self.clipboard, self.types)
        index = self.problem + 1 if self.problems else 0
        self.problems.insert(index, problem)
        page = problem.new_page(kind)
        problem.pages.append(page)
        self.problem, self.page = index, 0
        return page

    def add_page(self, kind: str | None = None, *, remember: bool = True) -> Page:
        """Insert a page after the current one in the same Problem, and go to it. Without
        `remember` it is not an undo step of the document's (a page's own undo removes it)."""
        if not self.can_add_page():
            msg = f"a Problem holds at most {MAX_PAGES} pages"
            raise ValueError(msg)
        if remember:
            self._remember()
        problem = self.problems[self.problem]
        page = problem.new_page(kind or self.types.default.kind)
        self.page += 1
        problem.pages.insert(self.page, page)
        return page

    def delete_page(self, *, remember: bool = True) -> None:
        """Remove the current page. Removing the last page of a Problem removes the Problem,
        and a document is never left empty: its last page is replaced by a blank default page.
        Without `remember` it is not an undo step of the document's."""
        if remember:
            self._remember()
        problem = self.problems[self.problem]
        del problem.pages[self.page]
        if problem.pages:
            self.page = min(self.page, len(problem.pages) - 1)
            return
        del self.problems[self.problem]
        if not self.problems:
            self.problem = 0
            self._new_problem(self.types.default.kind)
            return
        self.problem = min(self.problem, len(self.problems) - 1)
        self.page = min(self.page, len(self.problems[self.problem].pages) - 1)

    def forget_page(self, page: Page) -> None:
        """Take `page` out of the undo and redo history: a page removed by another's undo (a
        shaded test's page, `delete_page(remember=False)`) does not come back with the
        document's own steps."""
        for stack in (self._undo, self._redo):
            stack[:] = [_without(layout, page) for layout in stack]

    def delete_problem(self) -> None:
        self._remember()
        del self.problems[self.problem]
        if not self.problems:
            self._new_problem(self.types.default.kind)
            return
        self.problem = min(self.problem, len(self.problems) - 1)
        self.page = 0

    # ---- split pages (Doc > Page layout) ---------------------------------------------------

    def _arrange(self, layout: int, panes: list[Page], in_use: Page, split: layouts.Split) -> None:
        """Show the page as these panes, or as the one application when there is only one."""
        pages = self.problems[self.problem].pages
        if len(panes) == 1:
            only = panes[0]
            if only.type is EMPTY:  # an empty page is a new one of the default type
                only = self.problems[self.problem].new_page(self.types.default.kind)
            pages[self.page] = only
            return
        focus = next((n for n, pane in enumerate(panes) if pane is in_use), 0)
        pages[self.page] = Page(SPLIT, None, panes, layout, focus, split)

    def layout_fits(self, layout: int) -> bool:
        """Whether the page can be laid out so: every application needs a pane, and it is not
        laid out so now."""
        whole = self.whole
        return layout != whole.layout and layouts.SIZES[layout] >= len(whole.apps)

    def set_layout(self, layout: int, *, remember: bool = True) -> None:
        """Select layout: the applications go in clockwise, and new panes are empty."""
        if not self.layout_fits(layout):
            return
        if remember:
            self._remember()
        whole, in_use = self.whole, self.current
        self._arrange(layout, self._placed(layout, whole.in_turn), in_use, whole.split)

    @staticmethod
    def _placed(layout: int, apps: list[Page]) -> list[Page]:
        """A layout's panes with these applications put in clockwise, the rest empty."""
        panes = [Page(EMPTY) for _ in range(layouts.SIZES[layout])]
        for place, app in zip(layouts.clockwise(layout), apps, strict=False):
            panes[place] = app
        return panes

    def fill_pane(self, kind: str) -> Page:
        """Put a new application in the pane in use, which is empty."""
        whole = self.whole
        self._remember()
        page = self.problems[self.problem].new_page(kind)
        panes = [page if n == whole.focus else pane for n, pane in enumerate(whole.panes)]
        self._arrange(whole.layout, panes, page, whole.split)
        return page

    def add_application(self, kind: str, model: object, *, remember: bool = True) -> Page:
        """Put an application on the page beside those there, in an empty pane if it has one, and
        use it; a full page is left as it is and the application has a page of its own."""
        if remember:
            self._remember()
        whole = self.whole
        apps = whole.apps
        page = Page(self.types[kind], model)
        if len(apps) >= layouts.MOST:
            self.problems[self.problem].pages.insert(self.page + 1, page)
            self.page += 1
            return page
        if len(apps) < len(whole.panes):
            empty = next(n for n, pane in enumerate(whole.panes) if pane.type is EMPTY)
            panes = [page if n == empty else pane for n, pane in enumerate(whole.panes)]
            layout = whole.layout
        else:
            layout, places, place = layouts.with_another(whole.layout, len(apps))
            panes = [Page(EMPTY) for _ in range(layouts.SIZES[layout])]
            for at, app in zip((*places, place), (*apps, page), strict=True):
                panes[at] = app
        self._arrange(layout, panes, page, whole.split)
        return page

    def focus_pane(self, place: int) -> None:
        """Use another pane. (Not an undo step.)"""
        if 0 <= place < len(self.whole.panes):
            self.whole.focus = place

    def next_pane(self, step: int = 1) -> bool:
        """The next pane clockwise (emulator run 14, R14-BM2). False on a page with one."""
        whole = self.whole
        if not whole.panes:
            return False
        whole.focus = self.pane_after(whole.focus, step)
        return True

    def pane_after(self, place: int, step: int = 1) -> int:
        """The pane `step` places clockwise from one of a split page's."""
        turn = layouts.clockwise(self.whole.layout)
        return turn[(turn.index(place) + step) % len(turn)]

    def delete_application(self) -> None:
        """Take the pane in use off the page; its neighbour takes the room (emulator, H10). The
        only application of a page goes with the page."""
        whole = self.whole
        if not whole.panes:
            self.delete_page()
            return
        self._remember()
        panes = [pane for n, pane in enumerate(whole.panes) if n != whole.focus]
        layout = layouts.without(whole.layout, whole.focus)
        # the first left, clockwise, is in use then (emulator run 14, R14-BM5)
        turn = [panes[n] for n in layouts.clockwise(layout)]
        in_use = next((pane for pane in turn if pane.type is not EMPTY), turn[0])
        self._arrange(layout, panes, in_use, whole.split)

    def swap_panes(self, place: int, other: int) -> None:
        """Swap two applications; the one in use stays in use."""
        whole, in_use = self.whole, self.current
        if place == other:
            return
        self._remember()
        panes = list(whole.panes)
        panes[place], panes[other] = panes[other], panes[place]
        self._arrange(whole.layout, panes, in_use, whole.split)

    def move_dividers(self, across: float, down: float, *, remember: bool) -> None:
        """Custom split: move the dividers by these parts of the page."""
        if remember:
            self._remember()
        whole = self.whole
        split = layouts.moved(whole.split, across, down)
        self._arrange(whole.layout, whole.panes, whole.shown, split)

    def can_group(self) -> bool:
        """This page and the next, if they have no more than four applications between them
        (emulator run 14, R14-BM6)."""
        pages = self.problems[self.problem].pages[self.page : self.page + 2]
        count = sum(len(page.in_turn) for page in pages)
        return len(pages) == 2 and 0 < count <= layouts.MOST  # noqa: PLR2004 (a pair)

    def group(self) -> None:
        """Put the next page's applications beside this one's, on one page, clockwise (emulator,
        R5-H17; run 14, R14-BM6). A page with none goes, and the other stays as it is."""
        if not self.can_group():
            return
        self._remember()
        pages = self.problems[self.problem].pages
        first, second = pages[self.page], pages.pop(self.page + 1)
        if not first.in_turn or not second.in_turn:
            pages[self.page] = first if first.in_turn else second
            return
        apps = [*first.in_turn, *second.in_turn]
        layout = layouts.for_count(len(apps))
        in_use = first.shown if first.shown.type is not EMPTY else apps[0]
        self._arrange(layout, self._placed(layout, apps), in_use, layouts.MIDDLE)

    def can_ungroup(self) -> bool:
        whole = self.whole
        room = MAX_PAGES - len(self.problems[self.problem].pages)
        return bool(whole.panes) and len(whole.apps) <= room + 1

    def ungroup(self) -> None:
        """Give each application a page of its own; empty panes go."""
        if not self.can_ungroup():
            return
        self._remember()
        pages, whole = self.problems[self.problem].pages, self.whole
        apps = whole.in_turn or [self.problems[self.problem].new_page(self.types.default.kind)]
        at = next((n for n, app in enumerate(apps) if app is whole.shown), 0)
        pages[self.page : self.page + 1] = apps
        self.page += at

    # ---- moving ----------------------------------------------------------------------------

    def go(self, problem: int, page: int) -> None:
        if not (
            0 <= problem < len(self.problems) and 0 <= page < len(self.problems[problem].pages)
        ):
            msg = f"no page {problem}.{page}"
            raise IndexError(msg)
        self.problem, self.page = problem, page

    def next_page(self, step: int = 1) -> None:
        """Go forward (or back with a negative step) one page, across Problem boundaries."""
        flat = [(p, q) for p, q, _ in self.sorter()]
        at = flat.index((self.problem, self.page)) + step
        self.problem, self.page = flat[max(0, min(at, len(flat) - 1))]

    def turn_page(self, step: int, state: Callable[[Page], object]) -> None:
        """`next_page`, as an undo step of its own (ctrl with an arrow: emulator run 8, R8-D2
        H1 i). `state` gives a page's own undo state, so that undo knows whether the page has
        changed since it was arrived at (`move_first`)."""
        before = self._layout()
        self.next_page(step)
        if (before.problem, before.page) != (self.problem, self.page):
            self._undo.append(replace(before, mark=(self.current, state(self.current))))
            self._redo.clear()

    def move_first(self, state: Callable[[Page], object], *, redo: bool = False) -> bool:
        """Undo (or redo) the last page move if nothing has changed on this page since it: a
        page move is undone before the page's own steps from before it. False if not."""
        source, target = (self._redo, self._undo) if redo else (self._undo, self._redo)
        here = state(self.current)
        mark = source[-1].mark if source else None
        if here is None or mark is None or mark[0] is not self.current or mark[1] != here:
            return False
        before = self._layout()
        self._restore(source.pop())
        target.append(replace(before, mark=(self.current, state(self.current))))
        return True

    def move_page(self, to: int) -> None:
        """Reorder: put the current page at position `to` of its Problem."""
        self._remember()
        pages = self.problems[self.problem].pages
        to = max(0, min(to, len(pages) - 1))
        pages.insert(to, pages.pop(self.page))
        self.page = to

    def move_problem(self, to: int) -> None:
        self._remember()
        to = max(0, min(to, len(self.problems) - 1))
        self.problems.insert(to, self.problems.pop(self.problem))
        self.problem = to

    # ---- undo ------------------------------------------------------------------------------

    def _layout(self) -> _Layout:
        return _Layout(
            tuple((problem, tuple(problem.pages)) for problem in self.problems),
            self.problem,
            self.page,
        )

    def _remember(self) -> None:
        self._undo.append(self._layout())
        self._redo.clear()

    def _restore(self, layout: _Layout) -> None:
        for problem, pages in layout.problems:
            problem.pages[:] = pages
        self.problems[:] = [problem for problem, _ in layout.problems]
        self.problem, self.page = layout.problem, layout.page

    def forget_history(self) -> None:
        """Drop the page-change undo history (after loading a document)."""
        self._undo.clear()
        self._redo.clear()

    def undo(self) -> bool:
        """Undo the last add, delete or move of a page or Problem. False when there is none."""
        return self._step(self._undo, self._redo)

    def redo(self) -> bool:
        return self._step(self._redo, self._undo)

    def _step(self, source: list[_Layout], target: list[_Layout]) -> bool:
        if not source:
            return False
        target.append(self._layout())
        self._restore(source.pop())
        return True

    # ---- settings --------------------------------------------------------------------------

    def use(self, settings: Settings) -> None:
        """Make `settings` the Document Settings of every Problem (the settings dialog)."""
        for problem in self.problems:
            problem.session.settings = settings
        self.settings = settings

    def set(self, **changes: str) -> None:
        """Change Document Settings (angle, display digits, calculation mode...) everywhere."""
        for problem in self.problems:
            problem.session.set(**changes)
        self.settings = self.problems[0].session.settings
