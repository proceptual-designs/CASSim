"""Doc > Page layout: up to four applications on one page (FR-DOC-009; emulator part H and R5-H16,
R5-H17). The document keeps the panes (`Document.set_layout` and what follows it); this is the
menu and the modes that take the keys: Custom split and Swap applications until Enter, Select app
until the next key."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from cassim.device.keys import Action, Binding
from cassim.device.menu import MenuItem
from cassim.devices.nspire.menus import DOC
from cassim.devices.nspire.pages.graphs import graphs_of
from cassim.devices.nspire.pages.written import WrittenPage, written_of
from cassim.doc import layouts
from cassim.doc.document import EMPTY, Document

if TYPE_CHECKING:
    from cassim.doc.document import Page

ACTION: Action = "page_layout"
SPLIT, SWAP, SELECT = "split", "swap", "select"
FILL: Action = "fill_pane"  # the list of applications for an empty pane
PRESS_MENU = "Press menu"  # what an empty pane says
HINTS = {
    SPLIT: "Arrows move the dividers, + or − chooses a layout, Enter ends",
    SWAP: "Choose the application to swap with, then press Enter",
    SELECT: "Backspace deletes this application, Ctrl+K goes to the next",
}
# About five of the handheld's pixels, as parts of the page (H7)
_STEPS = {"left": (-1 / 64, 0), "right": (1 / 64, 0), "up": (0, -1 / 42), "down": (0, 1 / 42)}
_LAYOUTS = tuple(layouts.SIZES)


@dataclass
class Arranging:
    """A mode that is on: what it does, the pane a swap is with, and whether it has changed the
    page yet, as a whole mode is one undo step."""

    kind: str
    target: int = 0
    changed: bool = False


class PageLayout:
    """The page's layout as the menus, the keys and the pointer change it."""

    def __init__(self) -> None:
        self.mode: Arranging | None = None
        self._notes: dict[int, object] = {}  # a Notes pane: the variables its answers came from

    # ---- what is done -----------------------------------------------------------------------

    def perform(self, document: Document, arg: str) -> None:
        """A menu item, a shortcut or a tap: `layout:4`, `swap`, `focus:2`..."""
        name, _, rest = arg.partition(":")
        if name == "drag":
            across, down = (float(part) for part in rest.split(":"))
            self._move(document, across, down)
            return
        if name == "swap_with":
            self._swap(document, int(rest))
            return
        if name == SELECT:
            self._select(document)
            return
        self.mode = None
        if name == "layout":
            document.set_layout(int(rest))
        elif name == "focus":
            document.focus_pane(int(rest))
        elif name == "next":
            document.next_pane()
        elif name == "delete":
            document.delete_application()
        elif name == "group":
            document.group()
        elif name == "ungroup":
            document.ungroup()
        elif name == SPLIT:
            self.mode = Arranging(SPLIT)
        elif name == SWAP and document.whole.panes:
            self.mode = Arranging(SWAP, document.pane_after(document.whole.focus))

    def _select(self, document: Document) -> None:
        """Select app (Ctrl+K): the application in use is marked, for Backspace to delete
        (emulator run 14, R14-BM2). Again goes to the next, as a browser keeps Ctrl+Tab."""
        if self.mode is not None and self.mode.kind == SELECT:
            document.next_pane()
        self.mode = Arranging(SELECT) if document.whole.panes else None

    def key(self, document: Document, binding: Binding) -> bool:
        """A key while a mode is on. Any other key ends the mode and does what it does."""
        mode = self.mode
        if mode is None or binding.action == ACTION:
            return False
        action, sign = binding.action, binding.arg if binding.action == "insert" else ""
        if mode.kind == SELECT:
            self.mode = None  # any other key ends it and does its work
            if action in ("backspace", "delete"):
                document.delete_application()
            return action in ("backspace", "delete", "escape")
        if action in ("enter", "select", "escape"):
            if mode.kind == SWAP and action != "escape":
                self._swap(document, mode.target)
            self.mode = None
        elif mode.kind == SPLIT and action in _STEPS:
            self._move(document, *_STEPS[action])
        elif mode.kind == SPLIT and sign in ("+", "-", "−"):
            self._next_layout(document, 1 if sign == "+" else -1)
        elif mode.kind == SWAP and action in ("left", "up", "right", "down", "tab", "shift_tab"):
            self._next_target(document, -1 if action in ("left", "up", "shift_tab") else 1)
        else:
            self.mode = None
            return False
        return True

    def _move(self, document: Document, across: float, down: float) -> None:
        mode = self.mode
        if mode is None or not document.whole.panes:
            return
        document.move_dividers(across, down, remember=not mode.changed)
        mode.changed = True

    def _next_layout(self, document: Document, way: int) -> None:
        mode, at = self.mode, _LAYOUTS.index(document.whole.layout)
        assert mode is not None
        for step in range(1, len(_LAYOUTS)):
            layout = _LAYOUTS[(at + way * step) % len(_LAYOUTS)]
            if document.layout_fits(layout):
                document.set_layout(layout, remember=not mode.changed)
                mode.changed = True
                return

    def _next_target(self, document: Document, way: int) -> None:
        mode, whole = self.mode, document.whole
        assert mode is not None
        mode.target = document.pane_after(mode.target, way)
        if mode.target == whole.focus:  # it does not swap with itself
            mode.target = document.pane_after(mode.target, way)

    def _swap(self, document: Document, other: int) -> None:
        whole = document.whole
        if 0 <= other < len(whole.panes):
            document.swap_panes(whole.focus, other)
        self.mode = None

    # ---- the menu -----------------------------------------------------------------------------

    @staticmethod
    def menu(document: Document) -> MenuItem:
        """The Doc menu, its Page layout items greyed as the device's are: the layout the page
        has, those with too few panes, and what needs a split page or one that is not."""
        split = bool(document.whole.panes)

        def item(label: str, arg: str, key: str, hint: str = "", *, on: bool = True) -> MenuItem:
            return MenuItem(label, ACTION, arg, key=key, hint=hint, enabled=on)

        choices = tuple(
            item(f"Layout {n}", f"layout:{n}", str(n), shape, on=document.layout_fits(n))
            for n, shape in layouts.SHAPES.items()
        )
        built = {
            "Custom split": item("Custom split", SPLIT, "1"),
            "Select layout": MenuItem("Select layout", items=choices, key="2"),
            "Select app": item("Select app", SELECT, "3", "Ctrl+K", on=split),
            "Swap applications": item("Swap applications", SWAP, "4", on=split),
            "Delete application": item("Delete application", "delete", "5"),
            "Group": item("Group", "group", "7", "Ctrl+4", on=document.can_group()),
            "Ungroup": item("Ungroup", "ungroup", "8", "Ctrl+6", on=document.can_ungroup()),
        }
        return replace(
            DOC,
            items=tuple(
                replace(part, items=tuple(built.get(each.label, each) for each in part.items))
                if part.label == "Page layout"
                else part
                for part in DOC.items
            ),
        )

    # ---- the panes not in use -----------------------------------------------------------------

    @contextmanager
    def looking_at(self, document: Document, place: int) -> Generator[Page]:
        """The pane at `place` as the one in use, for what works on the current page: drawing it
        and taking its answers."""
        whole = document.whole
        focus, whole.focus = whole.focus, place
        try:
            yield whole.shown
        finally:
            whole.focus = focus

    def others(self, document: Document) -> list[int]:
        """The panes shown and not in use."""
        whole = document.whole
        return [n for n in range(len(whole.panes)) if n != whole.focus]

    def update(self, page: Page) -> None:
        """A pane not in use follows the Problem as the one in use changes it."""
        notes = written_of(page)
        if notes is not None:
            self._recalculate(notes)
            notes.take_replies()
            return
        model: Any = page.model
        if page.type is EMPTY or model is None:
            return
        graphs = graphs_of(page)
        if graphs is not None:
            graphs.update()
        elif hasattr(model, "update"):  # a sheet or a plot
            model.update()

    def _recalculate(self, notes: WrittenPage) -> None:
        session = notes.session
        if session is None:
            return
        now = (session.settings, tuple((row.name, row.text) for row in session.variables()))
        if self._notes.get(id(notes)) != now:
            self._notes[id(notes)] = now
            notes.recalculate()
