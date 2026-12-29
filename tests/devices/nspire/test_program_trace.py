"""FR-PROG-003: tracing a function or program from a Calculator page and the Program Editor."""

from typing import cast

import flet as ft
import pytest
from tests.devices.nspire.test_computer_columns import descendants
from tests.devices.nspire.test_program_page import new
from tests.devices.nspire.test_splitter_drag import DEVICE, FakePage

from cassim.app.program_trace_view import ProgramTraceView
from cassim.app.shell import Shell
from cassim.app.theme import THEMES
from cassim.app.trace_view import TraceView
from cassim.core.tracing import Trace
from cassim.device.keys import Binding
from cassim.device.program_trace import ProgramTrace
from cassim.device.screen_form import ScreenForm
from cassim.devices.nspire import menus
from cassim.devices.nspire.pages.calculator import Calculator, calculator_on
from cassim.devices.nspire.pages.program import (
    ProgramPage,
    program_menu,
    program_of,
    trace_wizard,
)
from cassim.devices.nspire.ui.app import App
from cassim.devices.nspire.ui.state import AppState, Mode

SAVINGS = "Define b(n)=Func\nLocal i,v\nv:=100\nFor i,1,n\nv:=1.02v+50\nEndFor\nReturn v\nEndFunc"


def _page(state: AppState) -> Calculator:
    return calculator_on(state.document.current)


def _enter(state: AppState, text: str) -> None:
    _page(state).editor.insert_linear(text)
    state.key_event("Enter")


def _traced(line: str = "b(2)", *definitions: str) -> AppState:
    state = AppState()
    for each in definitions or (SAVINGS,):
        _enter(state, each)
    state.run(Binding("trace", f"run:{line}"))
    return state


def _trace(state: AppState) -> ProgramTrace:
    trace = _page(state).trace
    assert trace is not None
    return trace


def test_a_traced_entry_is_in_the_history_with_its_listing() -> None:
    state = _traced()
    assert _page(state).history[-1].result.text == "205.04"
    assert _trace(state).listing.lines[1:4] == ("Func", "Local i,v", "v:=100")


def test_the_line_lit_is_the_one_just_run() -> None:
    state = _traced()
    lines = []
    for _ in range(5):
        state.key_event("Arrow Right")
        lines.append(_trace(state).line)
    assert lines == [3, 4, 5, 6, 5]


def test_keys_step_and_esc_closes() -> None:
    state = _traced()
    for key, cursor in (("Arrow Down", 1), ("Enter", 2), ("Arrow Up", 1), ("End", 8), ("Home", 0)):
        state.key_event(key)
        assert _trace(state).cursor == cursor, key
    state.key_event("Escape")
    assert _page(state).trace is None
    assert _page(state).editor.linear() == ""


def test_typing_closes_the_trace_and_is_not_lost() -> None:
    state = _traced()
    state.key_event("7")
    assert _page(state).trace is None
    assert _page(state).editor.linear() == "7"


def test_an_entry_with_nothing_to_trace_says_so() -> None:
    state = _traced("1+1")
    page = _page(state)
    assert page.trace is None
    assert page.error is not None
    assert "Func or Prgm" in page.error


def test_a_failed_run_is_traced_to_its_error() -> None:
    state = _traced("e(1)", "Define e(x)=Func\nk:=x\nEndFunc")
    trace = _trace(state)
    trace.move("last")
    assert trace.rows[-1].note.startswith("Error: ")


@pytest.mark.parametrize("mode", [Mode.HANDHELD, Mode.TABLET])
def test_the_dialog_starts_with_the_last_entry(mode: Mode) -> None:
    state = AppState(mode=mode)
    _enter(state, SAVINGS)
    assert _page(state).to_trace == ""  # a definition runs nothing
    _enter(state, "b(3)")
    state.run(Binding("program", "trace"))
    assert state.form is not None
    assert state.form.title == "Trace"
    assert state.form.field("Entry").default == "b(3)"


def test_ctrl_t_traces_on_a_calculator_page() -> None:
    state = AppState(mode=Mode.HANDHELD)
    state.key_event("t", ctrl=True)
    assert state.form is not None
    assert state.form.title == "Trace"


def test_both_menus_have_trace() -> None:
    def labels(item: menus.MenuItem) -> set[str]:
        return {item.label}.union(*(labels(each) for each in item.items))

    assert "Trace…" in labels(program_menu())
    assert "Trace…" in labels(menus.MENU)


def test_the_program_editor_stores_the_text_and_asks_for_the_values() -> None:
    state = new("steps")
    page = program_of(state.document.current)
    assert page is not None
    page.show("Define steps(n)=\nPrgm\nDisp n^2\nEndPrgm")
    state.key_event("t", ctrl=True)
    assert state.form is not None
    assert state.form.field("Entry").default == "steps()"
    assert state.finish_form({"entry": "steps(3)"}) == []
    trace = _trace(state)
    trace.move("last")
    assert trace.rows[-2].note == "9"
    assert trace.line == 4  # EndPrgm


# ---- the view -----------------------------------------------------------------------------------


def _view(width: float, height: float = 400.0) -> tuple[ProgramTraceView, list[tuple[str, str]]]:
    sent: list[tuple[str, str]] = []
    view = ProgramTraceView(
        THEMES["Dark"],
        lambda action, arg: sent.append((action, arg)),
        lambda: 1.0,
    )
    view.room = (width, height)
    return view, sent


def test_the_view_shows_the_listing_and_the_rows_reached() -> None:
    trace = _trace(_traced())
    view, sent = _view(700.0)
    trace.move("go:4")
    view.refresh(trace)
    assert view.control.visible
    lit = [n for n, line in enumerate(view.lines, 1) if line.bgcolor is not None]
    assert lit == [trace.line] == [6]
    drawn = view.table(trace.cursor, "vertical")
    assert drawn is not None
    assert [title for _, title, _ in drawn.columns] == ["Line", "n", "v", "i", "Result"]
    assert drawn.rows[0] == ["", "2", "", "", "Values given"]
    assert drawn.rows[-1] == ["6", "", "152.", "", "v = 1.02*100+50 = 152."]
    assert isinstance(view.view, TraceView)
    view.view.go(5)
    assert sent == [("trace", "go:5")]
    view.refresh(None)
    assert not view.control.visible


def test_the_whole_listing_is_beside_the_table_or_above_it() -> None:
    trace = _trace(_traced())
    view, _ = _view(700.0)
    view.refresh(trace)
    assert view.parts is not None
    assert isinstance(view.parts.control.content, ft.Row)
    view.room = (330.0, 700.0)  # the window made narrow
    view.refresh(trace)
    assert isinstance(view.parts.control.content, ft.Column)
    assert len(view.lines) == len(trace.listing.lines) == 9
    assert view.listing.scroll is not None


def test_the_line_between_the_columns_stays_where_it_was_dragged() -> None:
    trace = _trace(_traced())
    view, _ = _view(800.0)
    view.refresh(trace)
    assert view.parts is not None
    view.parts.share = 0.6
    view.refresh(None)
    view.refresh(trace)
    assert view.parts.share == 0.6
    assert view.parts.first.width == pytest.approx(0.6 * view.parts._columns_width())


# ---- in the app ---------------------------------------------------------------------------------


def _app(mode: Mode, size: tuple[int, int]) -> App:
    page = FakePage(*size)
    page.overlay = []
    app = App(Shell(cast("ft.Page", page), DEVICE), AppState(mode=mode))
    app.state.system.computer_keypad = True
    app.arrange()
    _enter(app.state, SAVINGS)
    app.refresh()
    return app


@pytest.mark.parametrize(
    ("mode", "size", "stacked"),
    [
        (Mode.HANDHELD, (390, 800), True),
        (Mode.HANDHELD, (1200, 800), False),
        (Mode.TABLET, (1100, 800), False),
        (Mode.TABLET, (800, 360), False),  # a phone on its side
        (Mode.COMPUTER, (1280, 800), False),
    ],
)
def test_a_trace_has_the_window_until_it_closes(
    mode: Mode, size: tuple[int, int], stacked: bool
) -> None:
    app = _app(mode, size)
    before = (app.state.scale, app.state.pad_scale)
    app.act("trace", "run:b(2)")
    app.refresh()
    shown = descendants(app.frame)
    view = app.view.trace_view
    assert view.control in shown
    assert app.keypad.control not in shown
    assert view.parts is not None
    assert view.parts.stacked is stacked
    assert 0 < view.room[0] <= size[0]
    assert 0 < view.room[1] <= size[1]
    app.act("trace", "close")
    app.refresh()
    shown = descendants(app.frame)
    assert view.control not in shown
    assert app.keypad.control in shown
    assert app.view.control in shown
    assert (app.state.scale, app.state.pad_scale) == before


def test_back_closes_the_trace_and_the_keys_return() -> None:
    app = _app(Mode.HANDHELD, (390, 800))
    app.act("trace", "run:b(2)")
    app.refresh()
    assert app.keypad.control not in descendants(app.frame)
    assert app.close_topmost()
    assert _page(app.state).trace is None
    assert app.keypad.control in descendants(app.frame)


def test_a_menu_opened_under_a_trace_has_the_screen() -> None:
    app = _app(Mode.HANDHELD, (1200, 800))
    app.act("trace", "run:b(2)")
    app.refresh()
    app.state._open_menu("menu")
    app.refresh()
    assert app.state.menu is not None
    assert app.view.control in descendants(app.frame)


@pytest.mark.parametrize("size", [(390, 800), (1200, 800)])
def test_a_lesson_keeps_its_place_during_a_trace(size: tuple[int, int]) -> None:
    app = _app(Mode.HANDHELD, size)
    app.tutorials.toggle()
    app.act("trace", "run:b(2)")
    app.refresh()
    lesson, trace = app.tutorials.frame, app.view.trace_view
    assert trace.control in descendants(app.frame)
    if lesson.beside:
        assert lesson.box in descendants(app.frame)
        assert trace.room[0] + lesson.width <= size[0]
    else:
        assert lesson.box in app.page.overlay


# ---- the view, again ----------------------------------------------------------------------------


def test_a_short_page_leaves_the_slider_out_for_more_rows() -> None:
    trace = _trace(_traced())
    for height, shown in ((280.0, False), (400.0, True)):
        view, _ = _view(330.0, height)
        view.refresh(trace)
        assert view.view is not None
        assert (view.view.slider_row in view.view.content.controls) is shown
        assert (view.title.value == "b(2)") is shown


def test_a_call_row_opens_its_call() -> None:
    fac = "Define fac(n)=Func\nIf n=0\nReturn 1\nReturn n*fac(n-1)\nEndFunc"
    trace = _trace(_traced("fac(2)", fac))
    view, _ = _view(700.0)
    trace.move("last")
    view.refresh(trace)
    drawn = view.table(trace.cursor, "vertical")
    assert drawn is not None
    assert drawn.calls == {2: 2}
    assert view.table(1, "horizontal") is None


def test_a_trace_is_not_kept_past_its_entry() -> None:
    assert Trace(()).steps == ()
    state = _traced()
    state.key_event("Escape")
    _enter(state, "1+1")
    assert _page(state).trace is None


def test_a_program_that_asks_is_traced_once_it_is_answered() -> None:
    state = AppState(mode=Mode.HANDHELD)
    _enter(state, 'Define c()=Prgm\nRequest "Radius",r\nDisp π*r^2\nEndPrgm')
    state.run(Binding("trace", "run:c()"))
    assert _page(state).trace is None
    assert state.screen_form is not None
    state.screen_form.set("answer", "3")
    state.screen_form.press("OK")
    trace = _trace(state)
    trace.move("last")
    assert [row.note for row in trace.rows] == ["Radius 3", "9*π", "the program ends"]
    assert trace.value("r") == "3"


def test_what_was_being_typed_is_there_after_a_trace() -> None:
    state = _traced()
    state.key_event("Escape")
    for call in ("b(1)", "1+1"):  # one that runs a function, and one that does not
        _page(state).editor.insert_linear("1+2")
        state.run(Binding("trace", f"run:{call}"))
        state.key_event("Escape")
        assert _page(state).trace is None
        assert _page(state).editor.linear() == "1+2"
        state.run_action("clear")


def test_undo_has_the_draft_when_the_traced_call_cannot_be_read() -> None:
    state = _traced()
    state.key_event("Escape")
    _page(state).editor.insert_linear("1+2")
    state.run(Binding("trace", "run:b(1,,"))
    page = _page(state)
    assert page.error is not None
    state.key_event("Escape")
    assert page.editor.linear() != "1+2"  # the call, to be mended
    state.run_action("undo")
    assert page.editor.linear() == "1+2"


def test_the_call_being_typed_is_not_put_back_once_traced() -> None:
    state = _traced()
    state.key_event("Escape")
    _page(state).editor.insert_linear("b(1)")
    state.run(Binding("trace", "run:b(1)"))
    assert _page(state).editor.linear() == ""


def test_the_trace_dialog_starts_inside_the_brackets() -> None:
    """Simon, 2026-12-29: a value is typed at once, on the device's screen and in the dialog."""
    assert trace_wizard("fact()").fields[0].cursor == 5
    assert trace_wizard("fact(5)").fields[0].cursor == 6
    assert trace_wizard("").fields[0].cursor is None
    form = ScreenForm("Trace", trace_wizard("fact()").fields, lambda _: None)
    assert (form.cursor, form.selected) == (5, False)
    form = ScreenForm("Trace", trace_wizard("x").fields, lambda _: None)
    assert (form.cursor, form.selected) == (1, True)


def test_a_letter_in_a_program_draws_its_page_and_not_the_whole_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The keypad, the sidebar and the rest drawn for each letter fell behind typing (Simon,
    2026-12-29)."""
    app = _app(Mode.COMPUTER, (1280, 800))
    app.state.document.current.model = ProgramPage(app.state.document.problems[0].session, name="p")
    app.refresh()
    drawn: list[str] = []
    monkeypatch.setattr(app, "refresh", lambda: drawn.append("all"))
    monkeypatch.setattr(ft.context, "disable_auto_update", lambda: drawn.append("alone"))
    app.view.program_view._typed("Disp 1")
    program = program_of(app.state.document.current)
    assert program is not None
    assert program.text == "Disp 1"
    assert app.view.program_view.heading.value == "*p"
    assert drawn == ["alone"]
    app.act("program", "check")
    assert drawn == ["alone", "all"]
