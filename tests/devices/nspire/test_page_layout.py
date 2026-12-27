"""Split pages: Doc > Page layout (FR-DOC-009; emulator part H, R5-H16 and R5-H17)."""

from __future__ import annotations

from typing import Any

import flet as ft
import pytest

from cassim.device.engine import EngineCore, RemoteSession
from cassim.device.menu import MenuItem
from cassim.devices.nspire.document import loads
from cassim.devices.nspire.pages import graph_actions, spreadsheet
from cassim.devices.nspire.pages.graph_actions import TextObject
from cassim.devices.nspire.pages.graphs import Graphs, graphs_of
from cassim.devices.nspire.pages.notes import MathBox, Notes
from cassim.devices.nspire.pages.written import written_of
from cassim.devices.nspire.screen import thumbnail
from cassim.devices.nspire.ui.page_layout import SPLIT, SWAP
from cassim.devices.nspire.ui.state import AppState, Mode
from cassim.devices.nspire.ui.views import CalculatorView
from cassim.doc import layouts
from cassim.doc.document import EMPTY, Page
from cassim.doc.serialize import DocumentFileError, dumps

FOUR = ("calculator", "graphs", "spreadsheet", "notes")


def kinds(state: AppState) -> list[str]:
    return [str(pane.kind) for pane in state.document.whole.panes]


def layout(state: AppState, arg: str) -> None:
    state.run_action("page_layout", arg)


def typed(state: AppState, text: str) -> None:
    for character in text:
        state.key_event(character)
    state.key_event("Enter")


def split(*apps: str, number: int | None = None) -> AppState:
    """Page 1.1 split, with these applications in its panes and the last in use."""
    state = AppState()
    layout(state, f"layout:{number or layouts.for_count(len(apps))}")
    for place, app in enumerate(apps[1:], 1):
        layout(state, f"focus:{place}")
        state.run_action("fill_pane", app)
    return state


def page_menu(state: AppState) -> dict[str, MenuItem]:
    state.run_action("open_menu", "doc")
    assert state.menu is not None
    found = next(item for item in state.menu.root.items if item.label == "Page layout")
    state.run_action("open_menu", "doc")
    return {item.label: item for item in found.items}


# ---- the layouts ---------------------------------------------------------------------------


@pytest.mark.parametrize("number", layouts.SIZES)
def test_the_panes_fill_the_page_without_overlapping(number: int) -> None:
    found = layouts.boxes(number, 320, 218, (0.4, 0.3))
    assert len(found) == layouts.SIZES[number]
    assert sum(w * h for _, _, w, h in found) == pytest.approx(320 * 218)
    lines = layouts.dividers(number, 320, 218, (0.4, 0.3))
    assert len(lines) == {1: 0, 2: 1, 3: 1}.get(number, 2)


def test_the_emulators_layouts() -> None:
    """H8: wide top, then two; tall right; 2 by 2, in reading order."""
    assert layouts.boxes(4, 100, 80) == [(0, 0, 100, 40), (0, 40, 50, 40), (50, 40, 50, 40)]
    assert layouts.boxes(6, 100, 80)[2] == (50, 0, 50, 80)
    assert layouts.boxes(8, 100, 80)[1] == (50, 0, 50, 40)


@pytest.mark.parametrize("number", [n for n, size in layouts.SIZES.items() if size > 1])
def test_a_deleted_panes_neighbour_takes_the_room(number: int) -> None:
    for place in range(layouts.SIZES[number]):
        assert layouts.SIZES[layouts.without(number, place)] == layouts.SIZES[number] - 1


def test_a_divider_stops_short_of_the_edge() -> None:
    assert layouts.moved((0.5, 0.5), -3, 3) == (layouts.LEAST, 1 - layouts.LEAST)


# ---- the document ----------------------------------------------------------------------------


def test_select_layout_keeps_the_applications_in_order_and_adds_empty_panes() -> None:
    state = AppState()
    typed(state, "2+3")
    layout(state, "layout:8")
    assert kinds(state) == ["calculator", "empty", "empty", "empty"]
    typed(state, "ans*2")  # still in use
    calculator: Any = state.document.current.model
    assert [entry.result.text for entry in calculator.history] == ["5", "10"]
    layout(state, "layout:3")
    assert kinds(state) == ["calculator", "empty"]
    layout(state, "layout:1")
    assert not state.document.whole.panes
    assert state.document.current.model is calculator


def test_two_side_by_side_keep_their_sides() -> None:
    """H9: from layout 2 the second application stays at the right."""
    state = split("calculator", "graphs")
    layout(state, "layout:6")
    assert kinds(state) == ["calculator", "empty", "graphs"]
    assert state.graphs is not None  # and in use


def test_every_application_works_in_a_pane_and_the_document_keeps_them() -> None:
    state = split(*FOUR)
    assert kinds(state) == list(FOUR)
    layout(state, "focus:1")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "x^2-1")
    layout(state, "focus:2")
    typed(state, "5")
    layout(state, "focus:0")
    typed(state, "f1(3)")  # the Problem is shared
    state.document.move_dividers(0.1, -0.2, remember=True)
    opened = loads(dumps(state.document))
    whole = opened.whole
    assert [str(pane.kind) for pane in whole.panes] == list(FOUR)
    assert (whole.layout, whole.focus, whole.split) == (8, 0, (0.6, 0.3))
    calculator: Any = whole.panes[0].model
    assert calculator.history[0].result.text == "8"
    page = graphs_of(whole.panes[1])
    assert page is not None
    assert page.functions[0].expression == "x^2-1"
    assert whole.panes[2].model.cells


@pytest.mark.parametrize(
    "damage",
    [
        {"layout": 2},  # four panes
        {"layout": 9},
        {"split": [0.5]},
        {"panes": [{"kind": "empty"}, {"kind": "split", "panes": []}], "layout": 2},
    ],
)
def test_a_damaged_split_page_is_refused(damage: dict[str, object]) -> None:
    import json  # noqa: PLC0415

    data = json.loads(dumps(split(*FOUR).document))
    data["problems"][0]["pages"][0].update(damage)
    with pytest.raises(DocumentFileError):
        loads(json.dumps(data))


def test_ctrl_tab_goes_clockwise() -> None:
    """Emulator run 14, R14-BM2: layout 8, then layout 4."""
    state = split(*FOUR)
    layout(state, "focus:0")
    for expected in (1, 3, 2, 0):
        state.press_keypad("ctrl")
        state.press_keypad("tab")
        assert state.document.whole.focus == expected
    state = split("calculator", "graphs", "notes", number=4)
    layout(state, "focus:0")
    for expected in (2, 1, 0):
        state.key_event("Tab", ctrl=True)
        assert state.document.whole.focus == expected


def test_ctrl_k_selects_the_application_and_backspace_deletes_it() -> None:
    """Emulator run 14, R14-BM2. CASSim's own: Ctrl+K again goes to the next one."""
    state = split("calculator", "graphs", "notes")
    layout(state, "focus:1")
    state.key_event("k", ctrl=True)
    assert state.document.whole.focus == 1
    assert state.layout.mode is not None
    state.key_event("Backspace")
    assert kinds(state) == ["calculator", "notes"]
    assert state.layout.mode is None
    assert state.document.whole.focus == 0  # the first left, clockwise
    state.run_action("undo")
    assert kinds(state) == ["calculator", "graphs", "notes"]
    layout(state, "focus:0")
    state.key_event("k", ctrl=True)
    state.key_event("k", ctrl=True)
    assert state.document.whole.focus == 1
    state.key_event("Escape")
    state.key_event("Backspace")  # the mode is over: nothing of the page goes
    assert len(state.document.whole.panes) == 3
    layout(state, "focus:0")
    state.key_event("k", ctrl=True)
    typed(state, "2+3")  # any other key ends it and does its work
    calculator: Any = state.document.current.model
    assert calculator.history[-1].result.text == "5"
    assert state.layout.mode is None


def test_group_takes_up_to_four_applications_clockwise() -> None:
    """Emulator run 14, R14-BM6: one and three, two and two; not two and three."""
    state = AppState()
    state.run_action("add_page", "graphs")
    layout(state, "layout:4")
    document = state.document
    document.focus_pane(2)
    document.fill_pane("notes")
    document.focus_pane(1)
    document.fill_pane("spreadsheet")
    document.go(0, 0)
    assert document.can_group()
    layout(state, "group")
    assert document.whole.layout == 8
    # clockwise: the calculator, then graphs, notes at its lower right, the sheet
    assert kinds(state) == ["calculator", "graphs", "spreadsheet", "notes"]
    layout(state, "ungroup")
    pages = document.problems[0].pages
    assert [str(page.kind) for page in pages] == ["calculator", "graphs", "notes", "spreadsheet"]
    document.go(0, 2)
    layout(state, "group")
    document.go(0, 0)
    layout(state, "group")
    assert [len(page.panes) for page in document.problems[0].pages] == [2, 2]
    layout(state, "group")
    assert document.whole.layout == 8
    state.run_action("add_page", "notes")
    document.go(0, 0)
    assert not document.can_group()  # five


def test_grouping_with_an_empty_page_leaves_the_applications_as_they_are() -> None:
    state = split("calculator", "graphs", "notes", number=5)
    pages = state.document.problems[0].pages
    pages.append(Page(EMPTY))
    layout(state, "group")
    assert len(pages) == 1
    assert (state.document.whole.layout, kinds(state)) == (5, ["calculator", "graphs", "notes"])


def test_delete_application_and_undo() -> None:
    state = split(*FOUR)
    layout(state, "focus:1")
    layout(state, "delete")
    assert kinds(state) == ["calculator", "spreadsheet", "notes"]
    assert state.document.whole.layout == 4
    assert state.document.undo()
    assert kinds(state) == list(FOUR)
    for _ in range(3):
        layout(state, "delete")
    assert not state.document.whole.panes  # the one left has the page
    assert len(state.document.problems[0].pages) == 1


def test_undo_goes_past_what_is_in_an_empty_pane() -> None:
    state = AppState()
    layout(state, "layout:2")
    layout(state, "next")
    state.run_action("undo")
    assert not state.document.whole.panes


def test_swap_waits_for_enter() -> None:
    """R5-H16: the mark first, then Enter swaps; the application in use stays in use."""
    state = split("graphs", "spreadsheet")
    layout(state, "swap")
    assert state.layout.mode is not None
    assert kinds(state) == ["calculator", "spreadsheet"]
    state.key_event("Enter")
    assert kinds(state) == ["spreadsheet", "calculator"]
    assert state.sheet is not None
    assert state.layout.mode is None
    layout(state, "swap")
    state.key_event("Escape")
    assert kinds(state) == ["spreadsheet", "calculator"]


def test_a_swap_with_any_of_four_never_with_itself() -> None:
    state = split(*FOUR)
    layout(state, SWAP)
    mode = state.layout.mode
    assert mode is not None
    seen = [mode.target]
    for _ in range(3):
        state.key_event("ArrowRight")
        seen.append(mode.target)
    assert seen == [2, 0, 1, 2]  # clockwise (emulator run 14, R14-BM3)
    state.key_event("ArrowLeft")
    state.key_event("Enter")
    assert kinds(state) == ["calculator", "notes", "spreadsheet", "graphs"]


def test_custom_split_moves_the_dividers_as_one_undo_step() -> None:
    state = split("calculator", "graphs")
    layout(state, SPLIT)
    for _ in range(3):
        state.key_event("ArrowLeft")
    across, _ = state.document.whole.split
    assert across == pytest.approx(0.5 - 3 / 64, abs=1e-3)
    layout(state, "drag:-0.1:0")
    state.key_event("+")
    assert state.document.whole.layout == 3
    state.key_event("Enter")
    assert state.layout.mode is None
    assert state.document.undo()
    assert (state.document.whole.layout, state.document.whole.split) == (2, layouts.MIDDLE)


def test_another_key_ends_custom_split_and_does_its_work() -> None:
    state = split("calculator", "graphs")
    layout(state, SPLIT)
    state.run_action("open_menu", "doc")
    assert state.layout.mode is None
    assert state.menu is not None


def test_group_and_ungroup() -> None:
    """R5-H17: the next page comes beside this one, and each has its own again."""
    state = AppState()
    typed(state, "1")
    state.run_action("add_page", "graphs")
    state.key_event("4", ctrl=True)
    assert not state.document.whole.panes  # the last page has none after it
    state.document.go(0, 0)
    state.key_event("4", ctrl=True)
    assert kinds(state) == ["calculator", "graphs"]
    assert len(state.document.problems[0].pages) == 1
    layout(state, "next")
    state.key_event("6", ctrl=True)
    pages = state.document.problems[0].pages
    assert [str(page.kind) for page in pages] == ["calculator", "graphs"]
    assert state.document.page == 1  # the one in use


def test_the_menu_greys_what_cannot_be_done() -> None:
    state = AppState()
    items = page_menu(state)
    greyed = {label for label, item in items.items() if not item.enabled}
    assert greyed == {"Select app", "Swap applications", "Group", "Ungroup"}
    assert [n.enabled for n in items["Select layout"].items] == [False] + [True] * 7
    items = page_menu(split("calculator", "graphs", "notes"))
    greyed = {label for label, item in items.items() if not item.enabled}
    assert greyed == {"Group"}
    ways = [n.label for n in items["Select layout"].items if n.enabled]
    assert ways == ["Layout 4", "Layout 5", "Layout 6", "Layout 8"]


def test_menu_in_an_empty_pane_lists_the_applications() -> None:
    state = AppState()
    layout(state, "layout:2")
    layout(state, "next")
    state.run_action("open_menu", "menu")
    assert state.menu is not None
    assert state.menu.root.label == "Add an application"
    state.key_event("2")
    assert kinds(state) == ["calculator", "graphs"]
    assert state.graphs is not None


def test_the_page_sorter_names_a_split_pages_applications() -> None:
    state = split("calculator", "graphs")
    assert state.page_title(0, 0) == "Calculator, Graphs"
    assert thumbnail(state.document.whole, names=state.profile.pages) == ("Calculator", "Graphs")


# ---- what the other panes show -----------------------------------------------------------------


def test_the_panes_not_in_use_follow_the_problem() -> None:
    """A Math Box beside a Calculator is worked out again when its variable changes."""
    state = split("calculator", "notes")
    notes = state.notes
    assert notes is not None
    state.run_action("notes", "math_box")
    typed(state, "a+1")
    layout(state, "next")
    state.prepare()
    typed(state, "a:=4")
    state.prepare()
    beside = written_of(state.document.whole.panes[1])
    assert isinstance(beside, Notes)
    box = beside.blocks[1]
    assert isinstance(box, MathBox)
    assert box.result == "5"
    assert state.document.whole.focus == 0


def test_two_graphs_panes_each_take_their_own_answers() -> None:
    """In the browser both take replies from the one engine: Calculate on a text in each."""
    remote, engine = RemoteSession(0), EngineCore()
    first, second = Graphs(remote), Graphs(remote)
    for graphs, text in ((first, "1+1"), (second, "2*5")):
        graphs.texts.append(TextObject(0, 0, text))
    graph_actions.calculate(second, 0)
    sent = remote.take()
    remote.accept(sent, engine.apply(0, sent))
    first.update()
    second.update()
    assert [text.text for text in first.texts] == ["1+1"]
    assert [text.text for text in second.texts] == ["2*5", "10"]


# ---- the screen ---------------------------------------------------------------------------------


def screen(state: AppState, *, mode: Mode = Mode.HANDHELD) -> CalculatorView:
    state.mode = mode
    view = CalculatorView(state, on_action=state.run_action)
    view.refresh()
    return view


@pytest.mark.parametrize("mode", Mode)
def test_every_pane_is_drawn_in_its_place(mode: Mode) -> None:
    state = split(*FOUR)
    view = screen(state, mode=mode)
    assert len(view.split.boxes) == 4
    assert set(view.split.others) == {0, 1, 2}
    left, top, width, height = view.split.boxes[3]
    body = view.body
    assert (body.left, body.top, body.width, body.height) == (left, top, width, height)
    _, graphs = view.split.others[1]
    assert graphs.body.controls == [graphs.graphs_view.control]
    kept = view.split.others[0][1]
    view.refresh()
    assert view.split.others[0][1] is kept  # its scrolling with it


def test_a_page_that_is_not_split_has_the_whole_screen_again() -> None:
    state = split("calculator", "graphs")
    view = screen(state)
    layout(state, "delete")
    view.refresh()
    assert (view.body.left, view.body.width) == (None, None)
    assert view.page_stack.controls == [view.body, view.error, view.menu_layer]
    assert not view.split.others


def test_a_click_of_the_pointer_uses_the_pane_under_it() -> None:
    state = AppState()
    layout(state, "layout:2")
    view = screen(state)
    assert view.click_at(300, 100)
    assert state.document.whole.focus == 1
    view.refresh()
    assert view.click_at(300, 100)  # an empty pane in use: the list for it
    assert state.menu is not None
    state.run_action("escape")
    state.run_action("fill_pane", "graphs")
    view.refresh()
    layout(state, SWAP)
    view.refresh()
    assert view.click_at(10, 100)
    assert kinds(state) == ["graphs", "calculator"]


def test_a_tap_uses_a_pane_and_the_swap_mark_shows() -> None:
    state = split("calculator", "graphs")
    view = screen(state)
    cover = next(c for c in view.page_stack.controls[1:] if isinstance(c, ft.GestureDetector))
    assert cover.on_tap is not None
    tap: Any = cover.on_tap
    tap(None)
    assert state.document.whole.focus == 0
    layout(state, SWAP)
    view.refresh()
    icons = [
        c.content.icon
        for c in view.page_stack.controls
        if isinstance(c, ft.Container) and isinstance(c.content, ft.Icon)
    ]
    assert icons == [ft.Icons.SWAP_HORIZ]


# ---- a reopened document --------------------------------------------------------------------


def test_entries_find_the_names_of_pages_after_them() -> None:
    """FR-DOC-003: page 1.1 uses f1 and a list of pages 1.2 and 1.3. Reopened, its answers were
    `f1(3)` and `mean(xs)`, as the pages were loaded in order."""
    state = AppState()
    state.run_action("add_page", "graphs")
    graphs = state.graphs
    assert graphs is not None
    graphs.submit(0, "a*x^2-1")
    state.run_action("add_page", "spreadsheet")
    sheet = state.sheet
    assert sheet is not None
    cells = [[0, row, "entry", text] for row, text in enumerate(("2", "4", "9"), 1)]
    spreadsheet.load(sheet, {"cells": cells, "columns": {"A": ["xs", "xs", None]}})
    sheet.loaded()
    state.document.go(0, 0)
    for text in ("a:=2", "f1(3)", "mean(xs)"):
        typed(state, text)
    opened = loads(dumps(state.document))
    first, second, third = opened.problems[0].pages
    calculator: Any = first.model
    assert [entry.result.text for entry in calculator.history] == ["2", "17", "5"]
    page = graphs_of(second)
    assert page is not None
    compiled = page.functions[0].compiled
    assert compiled is not None
    assert compiled(3.0) == 17  # drawn with the a that page 1.1 sets
    assert len(third.model.cells) == 3
