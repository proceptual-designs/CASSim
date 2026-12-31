"""Focused state tests for the standalone pseudocode Code view."""

import asyncio
import json
import sys
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

import flet as ft
import pytest

from cassim.app.appearance import Appearance
from cassim.app.cassim_menu import item_label
from cassim.app.sizes import starting_view
from cassim.app.theme import DARK, HIGH_CONTRAST
from cassim.app.trace_grid import (
    CONDITION_COLUMN_WIDTH,
    OUTPUT_COLUMN_WIDTH,
    fit_width,
)
from cassim.app.trace_grid import ROW_HEIGHT as TRACE_ROW_HEIGHT
from cassim.app.trace_view import TraceView
from cassim.app.two_parts import DIVIDER_WIDTH
from cassim.devices.pseudocode.examples import (
    BISECTION,
    D4_SAMPLE_SPACE,
    DICE_MAX_STATS,
    EXAMPLE,
    GCD_LCM,
    LEFT_RIEMANN,
    LINEAR,
    POLYNOMIAL_NEWTON,
    PRIME_SIEVE,
)
from cassim.devices.pseudocode.ui.app import (
    CODE_FONT,
    COLUMN_SPLITTER,
    EDITOR_SETTINGS_KEY,
    EDITOR_SIDE_PADDING,
    EDITOR_TOP,
    LINE_COLUMN_WIDTH,
    ROW_HEIGHT,
    SPLITTER_STEP,
    SYMBOLS_HEIGHT,
    TOOLBAR_SPAN,
    VARIABLE_COLUMN_WIDTH,
    CallTrace,
    CodeApp,
    column_heading,
    fitted_heights,
    moved_caret,
    right_column_left,
    run_group_left,
    runs_in_top_bar,
    wrapped_rows,
)
from cassim.devices.pseudocode.ui.call_window import CallWindow
from cassim.doc.library import Current
from cassim.runtime.pseudocode import TRANSLATION_MARKER, Settings, run, trace


def test_codemirror_is_only_mounted_with_a_page_document(monkeypatch) -> None:
    """The web UI runs in a worker: `js` exists there but has no `document` (start raised)."""
    monkeypatch.setitem(sys.modules, "js", SimpleNamespace())
    assert not CodeApp._has_browser_dom()
    monkeypatch.setitem(sys.modules, "js", SimpleNamespace(document=object()))
    assert CodeApp._has_browser_dom()


class DummyShell:
    def __init__(self) -> None:
        self.page = SimpleNamespace()
        self.update_label = "Check for Updates"
        self.changed = lambda: None
        self.has_unsaved: Callable[[], bool] = lambda: False
        self.home: Callable[[], None] | None = None
        self.notices: list[tuple[str, str]] = []
        self.said: list[str] = []
        self.confirmed: list[str] = []
        self.avoid_cutout = False  # the shell's shared Avoid cutout (`cassim.app.cutout`)

    def toggle_avoid_cutout(self) -> bool:
        self.avoid_cutout = not self.avoid_cutout
        return self.avoid_cutout

    def notice(self, title: str, message: str, closed: Callable[[], None] | None = None) -> None:
        self.notices.append((title, message))
        self.closed = closed  # the test dismisses the dialog by calling it

    def cannot_translate(
        self, message: str, page: str, closed: Callable[[], None] | None = None
    ) -> None:
        self.notice(page, message, closed)

    def say(self, text: str) -> None:
        self.said.append(text)

    def read_failed(self, key: str) -> bool:
        return False

    async def written(self, *keys: str) -> bool:
        return True

    def write(self, key: str, text: str) -> None:
        """Storage is not kept here (StoringShell keeps it)."""

    async def read(self, key: str) -> str | None:
        """Nothing is stored here (StoringShell keeps it)."""
        return None

    async def read_kept(self, key: str, *_also: str) -> str | None:
        return await self.read(key)

    def confirm(self, title: str, message: str, action: str, accept: Any) -> None:
        """Say yes at once (Discard changes?, before an example replaces the program)."""
        self.confirmed.append(title)
        asyncio.run(accept())


def typed(app: CodeApp, text: str, selection_end: int | None) -> SimpleNamespace:
    """Send the fallback editor a change, with the selection Python last heard about, and
    return what the editor then holds (with no event loop the typing aid acts at once)."""
    selection = None if selection_end is None else SimpleNamespace(end=selection_end)
    control = SimpleNamespace(value=text, selection=selection, update=lambda: None)
    app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    return SimpleNamespace(value=app.current_source)


def test_typing_aid_finds_the_edit_without_a_current_selection() -> None:
    """FR-SYN-013: the selection reaches Python separately from the text, so it can be stale.
    After select-all and delete it still points into the old text; `<-` must still convert."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.current_source = "x <"

    assert typed(app, "x <-", selection_end=0).value == "x ←"

    app.current_source = "a\nb"
    assert typed(app, "a <-\nb", selection_end=9).value == "a ←\nb"  # an edit mid-text


def test_typing_aid_is_a_setting_that_starts_on() -> None:
    """FR-SYN-013: no switch in the toolbar; Settings holds it, on by default."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    assert app.typing_aid
    switches = [control for control in app.toolbar.controls if isinstance(control, ft.Switch)]
    assert switches == []


def test_typing_aid_converts_latex_words_but_not_in_strings_or_python() -> None:
    """FR-SYN-013: `\\theta ` became θ only in a mode the UI could not reach; now it works."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.current_source = "x ← \\theta"
    assert typed(app, "x ← \\theta ", selection_end=None).value == "x ← θ "

    app.current_source = 'print "\\theta'
    assert typed(app, 'print "\\theta ', selection_end=None).value == 'print "\\theta '

    app.language = "python"
    app.current_source = "x <"
    assert typed(app, "x <-", selection_end=None).value == "x <-"


def test_typing_aid_off_in_settings_leaves_typing_alone() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.typing_aid = False
    app.current_source = "x <"

    assert typed(app, "x <-", selection_end=None).value == "x <-"


def test_bisection_example_starts_with_expression_function() -> None:
    # a blank line after each function block (Simon, 2026-11-30)
    assert BISECTION.startswith("define f(x)\n  return x * x - 2\nend\n\n")
    from cassim.devices.pseudocode import wiki_samples as examples  # noqa: PLC0415

    for example in (
        BISECTION,
        GCD_LCM,
        LEFT_RIEMANN,
        POLYNOMIAL_NEWTON,
        examples.NEWTON_CUBIC,
        examples.FALSE_POSITION,
        examples.FIXED_POINT,
    ):
        lines = example.splitlines()
        assert all(lines[n + 1] == "" for n, line in enumerate(lines) if line == "end")
    assert "precision ← 0.001" in BISECTION
    assert "while b - a > precision" in BISECTION
    assert run(BISECTION, Settings()).output == ["1.41504"]


def test_home_delegates_to_the_application_shell() -> None:
    shell = DummyShell()
    requested: list[bool] = []
    shell.home = lambda: requested.append(True)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]

    app.cassim_action("home")

    assert requested == [True]


def test_single_device_code_view_does_not_offer_home() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    labels = [
        control.content
        for control in app.cassim_menu.controls
        if isinstance(control, ft.MenuItemButton)
    ]
    assert "Home" not in labels


def test_set_source_clears_the_previous_trace() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.cursor = 12
    app.selection = trace.VerticalSelection(("x",), ())

    app.set_source("x ← 1\nprint x")

    assert app.result is None
    assert app.cursor == 0
    assert app.current_source == "x ← 1\nprint x"
    assert app.trace.controls


def test_line_numbers_and_language_toggle_update_codemirror() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    class CM:
        def __init__(self) -> None:
            self.options: dict[str, object] = {}
            self.refreshed = False
            self.value = EXAMPLE

        def setOption(self, name: str, value: object) -> None:
            self.options[name] = value

        def refresh(self) -> None:
            self.refreshed = True

        def getValue(self) -> str:
            return self.value

        def setValue(self, value: str) -> None:
            self.value = value

    cm = CM()
    app.cm = cm

    app.toggle_line_numbers(SimpleNamespace(control=SimpleNamespace(value=False)))  # ty: ignore[invalid-argument-type]
    assert app.line_numbers_visible is False
    assert cm.options["lineNumbers"] is False

    event = cast(
        ft.Event[ft.SegmentedButton],
        SimpleNamespace(control=SimpleNamespace(selected=["python"], update=lambda: None)),
    )
    app.toggle_language(event)
    assert app.language == "python"
    assert cm.options["mode"] == "python"
    assert "for" in cm.value
    assert "terms" in cm.value


def test_loaded_example_uses_current_language_and_can_switch_back() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    python = cast(
        ft.Event[ft.SegmentedButton],
        SimpleNamespace(control=SimpleNamespace(selected=["python"], update=lambda: None)),
    )
    pseudocode = cast(
        ft.Event[ft.SegmentedButton],
        SimpleNamespace(control=SimpleNamespace(selected=["pseudocode"], update=lambda: None)),
    )

    app.toggle_language(python)
    app.load_example(EXAMPLE)

    assert app.language == "python"
    assert "terms = 10" in app.source()
    assert TRANSLATION_MARKER not in app.source()
    assert "←" not in app.source()

    app.toggle_language(pseudocode)

    assert app.language == "pseudocode"
    assert "terms ← 10" in app.source()
    assert run(app.source(), Settings()).output == ["89"]


TRAPEZIUM = (  # VCAA sample: a function as a parameter has no Python translation here
    "define trapezium(f(x), a, b, n)\n"
    "  h ← (b - a) ÷ n\n"
    "  return h\n"
    "end\n"
    "print trapezium(ln(x), 1, 3, 10)\n"
)


def test_a_failed_translation_puts_the_switch_back_when_the_notice_closes() -> None:
    """The switch moves itself in the browser on a tap; after a failed translation it must be
    sent back, even though the app's own value never changed (Simon, 2026-12-21)."""
    shell = DummyShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.set_source(TRAPEZIUM)
    sent: list[list[str]] = []
    switch = app.language_switch
    object.__setattr__(switch, "update", lambda: sent.append(list(switch.selected or [])))
    tapped = cast(
        ft.Event[ft.SegmentedButton],
        SimpleNamespace(control=SimpleNamespace(selected=["python"], update=lambda: None)),
    )

    app.toggle_language(tapped)

    assert app.language == "pseudocode"
    assert app.source() == TRAPEZIUM  # untouched
    page, message = shell.notices[-1]
    assert page == "Pseudocode.html#which-python-it-runs"  # its link, by the way to get in touch
    assert (
        message == "Line 1 can't be translated to Python: a function such as f(x) can't be an input"
    )
    assert sent == []  # nothing is sent until the notice is dismissed
    assert shell.closed is not None
    shell.closed()
    assert sent == [["python"], ["pseudocode"]]  # a change the browser cannot skip
    assert switch.selected == ["pseudocode"]


def test_console_pane_starts_collapsed_and_keeps_editor_layout_state() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.console_pane.collapsed is True
    assert app.console_pane.body.visible is False

    app.console_pane.toggle_collapsed()
    assert app.console_pane.collapsed is False
    assert app.console_pane.body.visible is True

    app.console_pane.toggle_collapsed()
    assert app.console_pane.collapsed is True
    assert app.console_pane.body.visible is False


def test_new_examples_run_as_intended() -> None:
    assert run(EXAMPLE, Settings()).output == ["89"]
    result = run(LINEAR, Settings(seed=42))
    assert result.output == ["7"]


def test_classic_algorithm_examples_run() -> None:
    assert run(GCD_LCM, Settings()).output == ["GCD of 84 and 30 is 6", "LCM of 84 and 30 is 420"]
    assert run(DICE_MAX_STATS, Settings()).error is None
    sample_space = run(D4_SAMPLE_SPACE, Settings())
    assert sample_space.error is None
    assert sample_space.output[0].count("[") == 17
    assert run(LEFT_RIEMANN, Settings()).error is None
    assert run(POLYNOMIAL_NEWTON, Settings()).error is None


def test_run_discovers_constants_and_starts_at_the_first_trace_step() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(BISECTION)

    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]

    assert app.result is not None
    assert app.cursor == 0
    assert app.constant_names() == ("precision",)
    assert "f" in app.function_names()
    assert "precision" not in app.selection.variables
    assert app.constant_value("precision") == "0.001"
    assert app.console_pane.collapsed is False


def test_code_changed_as_a_run_starts_still_needs_running() -> None:
    """An edit that reaches the app while it shows "Running..." is not in that run, so Run
    keeps its * and the change is not taken as run."""

    async def edit_during_the_run() -> None:
        running = asyncio.create_task(app.run_code(None))
        await asyncio.sleep(0)  # the run has its code and is letting the page draw
        app.fallback_editor.value = "print 2"
        app.on_fallback_source(cast("Any", SimpleNamespace(control=app.fallback_editor)))
        await running

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("print 1")
    asyncio.run(edit_during_the_run())
    assert app.result is not None
    assert app.result.output == ["1"]
    assert (app.dirty, app.run_button.content) == (True, "Run *")

    asyncio.run(app.run_code(None))
    assert app.result.output == ["2"]
    assert (app.dirty, app.run_button.content) == (False, "Run")


def test_the_coloured_copy_of_the_code_is_hidden_from_screen_readers() -> None:
    """NFR-USE-002: the text box says the code; the copy in colour under it is only seen. The
    hidden layer keeps the box's own area: when it shrank with the code the two changed places
    in the accessibility tree, and the box, moved, lost the keyboard."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    layer = app.behind_code
    assert (layer.left, layer.top, layer.right, layer.bottom) == (0, 0, 0, 0)
    hidden = layer.content
    assert isinstance(hidden, ft.Semantics)
    assert hidden.exclude_semantics is True
    assert isinstance(hidden.content, ft.Stack)
    assert app.code_colours_box in hidden.content.controls


def test_constant_toggle_changes_the_table_without_rerunning() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.result = run(BISECTION, Settings(), trace=True)
    app.choices = trace.vertical_choices(app.result, Settings())
    app.selection = trace.VerticalSelection(
        tuple(app.choices.variables),
        app.condition_selection_values(),
    )
    original = app.result
    event = cast(
        ft.Event[ft.Checkbox],
        SimpleNamespace(control=SimpleNamespace(value=False)),
    )

    app.variable_toggle("precision")(event)

    assert app.result is original
    assert "precision" not in app.selection.variables


def test_boxed_pane_resize_is_clamped() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    pane = app.editor_pane
    event = SimpleNamespace(global_delta=SimpleNamespace(y=10_000))

    pane._resize(event)  # ty: ignore[invalid-argument-type]
    assert pane.height == pane.maximum

    event.global_delta.y = -20_000
    pane._resize(event)  # ty: ignore[invalid-argument-type]
    assert pane.height == pane.minimum


def test_workspace_split_and_trace_columns_resize() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.left_host = ft.Container(ft.Text("left"), width=500)
    app.page.width = 1100
    event = SimpleNamespace(global_delta=SimpleNamespace(x=60, y=0))

    app.resize_columns(event)  # ty: ignore[invalid-argument-type]
    assert app.column_split > 0.5

    app.resize_trace_column("__output__", event)  # ty: ignore[invalid-argument-type]
    assert app.trace_widths["__output__"] > OUTPUT_COLUMN_WIDTH

    app.result = run(EXAMPLE, Settings())
    app.choices = trace.vertical_choices(app.result, Settings())
    app.selection = trace.VerticalSelection(tuple(app.choices.variables), ())
    app.build_variables()
    original = tuple(app.symbol_widths)
    app.resize_symbol_columns(0, event)  # ty: ignore[invalid-argument-type]
    assert tuple(app.symbol_widths) != original
    assert len(app.symbol_columns) == 3
    assert app.resize_trace_column("__line__", event) is None  # ty: ignore[invalid-argument-type]
    app.resize_trace_column("__code__", event)  # ty: ignore[invalid-argument-type]
    assert app.trace_widths["__code__"] > 0


def test_calcs_and_output_fills_the_trace_pane() -> None:
    """Simon, 2026-12-20: the table is no wider than its pane, so the body's scroll bar (at
    the table's right edge) is in sight; Calcs / Output takes the room the others leave."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(EXAMPLE)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    grid = app.trace_grid
    grid.room_changed(SimpleNamespace(width=900.0, height=400.0))  # ty: ignore[invalid-argument-type]
    total = sum(grid.widths[key] for key in grid.active_columns)
    assert total == 900.0
    assert grid.container is not None
    assert grid.container.width == 900.0
    grid.room_changed(SimpleNamespace(width=100.0, height=400.0))  # ty: ignore[invalid-argument-type]
    assert grid.widths["__output__"] == OUTPUT_COLUMN_WIDTH  # never narrower than its own
    grid.room_changed(SimpleNamespace(width=900.0, height=400.0))  # ty: ignore[invalid-argument-type]
    event = SimpleNamespace(global_delta=SimpleNamespace(x=30, y=0))
    first = grid.active_columns[1]
    grid.resize(first, event)  # ty: ignore[invalid-argument-type]
    assert sum(grid.widths[key] for key in grid.active_columns) == 900.0  # Calcs gave way


def test_console_entry_does_not_repeat_program_output() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("x ← 4\nprint x")
    app.console.value = "4"
    event = cast(
        ft.Event[ft.TextField],
        SimpleNamespace(
            control=SimpleNamespace(value="x + 1", update=lambda: None),
        ),
    )

    app.submit_console(event)

    assert str(app.console.value).count("\n4\n") == 0
    assert str(app.console.value).endswith("> x + 1\n5")


def test_editor_gutter_shares_the_outer_scroller() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    app.set_source("\n".join(f"print {number}" for number in range(30)))

    assert app.fallback_editor.min_lines == 31
    assert app.fallback_editor.max_lines == 5000
    assert len(app.line_number_gutter.controls) == 30


def test_trace_layout_cycles() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    app.cycle_trace_layout()
    assert app.trace_mode == "horizontal"
    assert app.trace_layout.selected == ["horizontal"]
    app.cycle_trace_layout()  # Vertical | Horizontal only: collapsing the pane is the old None
    assert app.trace_mode == "vertical"
    assert app.trace_layout.selected == ["vertical"]
    app.choose_trace_layout(SimpleNamespace(control=SimpleNamespace(selected=["horizontal"])))
    assert app.trace_mode == "horizontal"


def test_horizontal_trace_at_first_does_not_report_unavailable() -> None:
    shell = DummyShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.result = run(EXAMPLE, Settings(), trace=True)
    app.choices = trace.vertical_choices(app.result, Settings())
    app.selection = trace.VerticalSelection(tuple(app.choices.variables), ())
    app.cursor = 0

    app.change_trace_layout("horizontal")

    assert app.trace_mode == "horizontal"
    assert shell.notices == []
    assert app.trace.controls


def test_fixed_trace_column_widths_are_precomputed() -> None:
    assert (LINE_COLUMN_WIDTH, VARIABLE_COLUMN_WIDTH) == (40, 76)
    assert (CONDITION_COLUMN_WIDTH, OUTPUT_COLUMN_WIDTH) == (130, 140)


def test_python_console_accepts_print_and_expressions() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]

    assert app.submit_python_console("50 * 2") == "100"
    assert app.submit_python_console("print('hi')") == "hi"
    assert app.submit_python_console("x = 6") == ""
    assert app.submit_python_console("x + 1") == "7"


def test_python_console_keeps_random_values_between_lines() -> None:
    """Earlier lines run again before each new one, with the session's own seed."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.submit_python_console("r = randint(1, 1000000)") == ""
    first = app.submit_python_console("r")
    assert app.submit_python_console("r") == first


@pytest.mark.parametrize(
    "line",
    [
        "import os",
        "from js import fetch",
        "__import__('os').system('echo hi')",
        "(1).__class__",
        "open('notes.txt').read()",
        "eval('1 + 1')",
        "exec('x = 1')",
        "getattr(1, 'real')",
        "globals()",
    ],
)
def test_python_console_is_sandboxed(line: str) -> None:
    """SDD-15 section 9.5: a Console line is never executed as Python. It goes through the
    same translator and interpreter as Run, which have no imports, attributes, files, eval or
    network, so each of these is refused with an error and nothing else happens."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.submit_python_console(line).startswith("Error:")
    assert app.python_console_lines == []


def test_pseudocode_console_accepts_print_and_bare_expressions() -> None:
    app = object.__new__(CodeApp)

    assert app.pseudocode_console_source("x ← 4", 'print 50*"hi"') == ('x ← 4\nprint 50*"hi"')
    assert app.pseudocode_console_source("x ← 4", "x + 1") == "x ← 4\nprint x + 1"


DOUBLING = """\
define f(n)
  m ← n*2
  if m > 4 then
    return m
  end if
  return f(m)
end
y ← f(1)
print y"""


def texts(control: object) -> list[str]:
    """Every Text value inside a control tree, in order."""
    found: list[str] = []
    if isinstance(control, ft.Text) and isinstance(control.value, str):
        found.append(control.value)
    for name in ("content", "controls", "title"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child]:
            if isinstance(item, ft.Control):
                found.extend(texts(item))
    return found


def call_window_app(width: float = 1100) -> CodeApp:
    shell = DummyShell()
    shell.page = SimpleNamespace(overlay=[], update=lambda: None, width=width, height=760)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.trace_source = DOUBLING  # the program the run came from, as Run sets it
    app.result = run(DOUBLING, Settings())
    app.cursor = len(app.result.steps)
    return app


def highlighted(window: CallWindow) -> list[str]:
    """The code lines the window highlights (the line of the last trace row shown)."""
    found: list[str] = []

    def walk(control: object) -> None:
        if isinstance(control, ft.Container) and control.bgcolor == DARK.line_highlight:
            found.extend(texts(control))
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child]:
                if isinstance(item, ft.Control):
                    walk(item)

    walk(window.frame)
    return found


def test_a_call_row_opens_its_code_and_trace_in_a_window() -> None:
    """FR-TRC-013: the call's Calcs cell has an expand button; it opens a window with the
    function's code beside that call's trace, and a call inside it has its own button."""
    app = call_window_app()
    table, _, _ = app.update_vertical_trace()
    calls = app.call_rows(table)
    assert calls == {1: 1}  # the top-level row `f(1)`, after the `define` row

    app.show_call(calls[1])
    window = app.call_windows[-1]
    assert app.page.overlay == [window.host]
    shown = texts(window.frame)
    assert shown[0] == "f(1): n = 1"  # the title bar
    assert {"define f(n)", "  return f(m)", "end"} <= set(shown)  # the function's code
    assert {"4 / 4 steps", "Calcs / Output", "f(2) → 8"} <= set(shown)  # its trace
    tooltips = _tooltips(window.frame)
    assert [tip for tip in tooltips if tip.startswith("Expand ")] == ["Expand f(2)"]
    assert {"Resize m column", "Move window", "Resize window", "Close"} <= set(tooltips)
    # NFR-USE-002: a screen reader names the button too, not only the tooltip
    labels: list[str] = []

    def find_labels(control: object) -> None:
        if isinstance(control, ft.Semantics) and control.label:
            labels.append(control.label)
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child]:
                if isinstance(item, ft.Control):
                    find_labels(item)

    find_labels(window.frame)
    assert "Expand f(2)" in labels
    body = window.frame.content.controls[0].controls[1].content  # ty: ignore[missing-attribute]
    assert isinstance(body, ft.Row)  # code beside trace on a desktop

    window.close()
    assert app.page.overlay == []
    assert app.call_windows == []


SUM_TWICE = """\
define sum_to(n)
  total ← 0
  for k from 1 to n
    total ← total + k
  end for
  return total
end
print sum_to(2)
print sum_to(3)
"""


def sum_window_app() -> CodeApp:
    shell = DummyShell()
    shell.page = SimpleNamespace(overlay=[], update=lambda: None, width=1100, height=760)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.trace_source = SUM_TWICE
    app.result = run(SUM_TWICE, Settings())
    app.cursor = len(app.result.steps)
    return app


def calls_of(app: CodeApp) -> list[int]:
    assert app.result is not None
    return [s.index for s in app.result.steps if s.kind == "call" and s.depth == 0]


def test_a_call_window_has_the_main_traces_controls() -> None:
    """FR-TRC-013 (Simon, 2026-12-21): First, Back, Step, Last, a slider with the step count,
    and Vertical | Horizontal, over the call's own steps."""
    app = sum_window_app()
    app.show_call(calls_of(app)[1])  # sum_to(3)
    window = app.call_windows[-1]
    shown = texts(window.frame)
    assert [str(b.content) for b in _buttons(window.frame)][:4] == ["First", "Back", "Step", "Last"]
    switches = [c for c in _controls(window.frame) if isinstance(c, ft.SegmentedButton)]
    assert [[seg.label for seg in c.segments] for c in switches] == [["Vertical", "Horizontal"]]
    assert "Symbols" in shown
    sliders = [c for c in _controls(window.frame) if isinstance(c, ft.Slider)]
    assert len(sliders) == 1
    # total ← 0, the loop's 3 passes (k and total: 6 rows), then return: 8 steps, all reached
    assert "8 / 8 steps" in shown
    view = window_view(app)
    view.first()
    assert "0 / 8 steps" in texts(window.frame)
    assert highlighted(window) == ["1", "define sum_to(n)"]
    view.step()
    view.step()
    assert "2 / 8 steps" in texts(window.frame)
    assert highlighted(window) == ["3", "  for k from 1 to n"]
    view.back()
    assert "1 / 8 steps" in texts(window.frame)
    view.last()
    assert "8 / 8 steps" in texts(window.frame)


def test_a_call_window_lays_out_its_loop_horizontally() -> None:
    app = sum_window_app()
    app.show_call(calls_of(app)[1])
    view = window_view(app)
    view.set_layout("horizontal")
    shown = texts(app.call_windows[-1].frame)
    assert view.layout == "horizontal"
    assert {"Code", "Init", "Loop 1", "Loop 2", "Loop 3"} <= set(shown)
    assert "total ← 6" in shown
    assert cast(DummyShell, app.shell).notices == []


def test_a_call_without_one_loop_falls_back_to_vertical_with_a_notice() -> None:
    app = call_window_app()
    app.show_call(1)
    view = window_view(app)
    view.set_layout("horizontal")
    assert view.layout == "vertical"
    assert view.switch.selected == ["vertical"]
    title, message = cast(DummyShell, app.shell).notices[-1]
    assert title == "Horizontal trace needs one loop"
    assert "the function runs one loop" in message


def test_a_call_windows_symbols_are_shared_by_every_call_of_the_function() -> None:
    app = sum_window_app()
    first, second = calls_of(app)
    app.show_call(first)
    app.show_call(second)
    assert all("total" in texts(window.frame) for window in app.call_windows)
    box = next(
        c
        for c in _controls(app.call_windows[0].frame)
        if isinstance(c, ft.Checkbox) and c.label == "total"
    )
    cast(Any, box.on_change)(SimpleNamespace(control=SimpleNamespace(value=False)))
    for window in app.call_windows:
        headings = texts(window.frame)
        assert "k" in headings
        assert "total" not in headings  # no longer a column, in either call's window
        ticks = {c.label: c.value for c in _controls(window.frame) if isinstance(c, ft.Checkbox)}
        assert ticks == {"total": False, "k": True}


def window_app(source: str, width: float = 1100) -> CodeApp:
    shell = DummyShell()
    shell.page = SimpleNamespace(overlay=[], update=lambda: None, width=width, height=760)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.trace_source = source
    app.result = run(source, Settings())
    app.cursor = len(app.result.steps)
    return app


def tick(app: CodeApp, window: int, name: str, *, on: bool) -> None:
    box = next(
        c
        for c in _controls(app.call_windows[window].frame)
        if isinstance(c, ft.Checkbox) and c.label == name
    )
    cast(Any, box.on_change)(SimpleNamespace(control=SimpleNamespace(value=on)))


def test_unticking_a_variable_hides_no_other_calls_variables() -> None:
    """A variable that only another call sets was hidden too, as this call did not show it."""
    app = window_app(
        "define f(n)\n  a ← n\n  if n > 1 then\n    b ← 5\n  end if\n  return a\nend\n"
        "print f(1)\nprint f(2)\n"
    )
    first, second = calls_of(app)
    app.show_call(first)
    tick(app, 0, "a", on=False)
    app.show_call(second)
    headings = texts(app.call_windows[1].frame)
    assert "b" in headings
    assert "a" not in headings
    app.fallback_editor.update = lambda: None
    app.set_source("print 1")
    assert app.call_hidden == {}  # another program's f starts with every variable


def test_a_call_windows_own_variables_move() -> None:
    app = sum_window_app()
    app.column_order = ("z", "y")  # the program's own order, which stays
    app.show_call(calls_of(app)[1])
    items = [
        item
        for c in _controls(app.call_windows[0].frame)
        if isinstance(c, ft.PopupMenuButton) and c.tooltip == "Column k"
        for item in c.items or []
    ]
    first = next(item for item in items if item.content == "Move to first")
    cast(Any, first.on_click)(None)
    source = cast(Any, app.call_windows[0].refresh).__self__
    assert source.chosen() == ["k", "total"]
    assert [name for name in app.column_order if name in "zy"] == ["z", "y"]


def test_a_call_that_fails_on_its_first_line_still_opens() -> None:
    app = window_app("define f(x)\n  return 1 / x\nend\nprint f(0)\n")
    app.show_call(calls_of(app)[0])
    shown = texts(app.call_windows[0].frame)
    assert {"define f(x)", "  return 1 / x", "0 / 0 steps"} <= set(shown)
    assert "x = 0" in shown[0]


def test_a_long_symbols_list_scrolls_in_a_call_window() -> None:
    lines = "".join(f"  v{n} ← {n}\n" for n in range(8))
    app = window_app(f"define f(x)\n{lines}  return x\nend\nprint f(1)\n", width=390)
    app.show_call(calls_of(app)[0])
    symbols = cast(Any, app.call_windows[0].refresh).__self__.symbols
    assert symbols.scroll == ft.ScrollMode.AUTO
    assert symbols.height == SYMBOLS_HEIGHT


def test_a_switch_that_springs_back_sends_both_choices(monkeypatch: pytest.MonkeyPatch) -> None:
    """The browser moved the switch itself: sending only the value it had here changes nothing."""
    app = call_window_app()
    app.show_call(1)
    view = window_view(app)
    sent: list[list[str]] = []

    def record(control: ft.Control) -> None:
        if control is view.switch:
            sent.append(list(view.switch.selected))

    monkeypatch.setattr("cassim.app.trace_view.safe_update", record)
    view.set_layout("horizontal")
    assert sent == [["horizontal"], ["vertical"]]


def test_a_renamed_column_shows_in_a_call_window() -> None:
    app = sum_window_app()
    app.show_call(calls_of(app)[0])
    app.column_labels["variable:total"] = "Sum"
    app.columns_changed()
    assert "Sum" in texts(app.call_windows[-1].frame)


def window_view(app: CodeApp) -> TraceView:
    window = app.call_windows[-1]
    found = [c for c in _controls(window.frame) if isinstance(c, ft.Slider)]
    assert found
    view = getattr(window.refresh, "__self__", None)
    assert view is not None
    assert view.view is not None
    return view.view


def _controls(control: object) -> list[ft.Control]:
    found: list[ft.Control] = []
    if isinstance(control, ft.Control):
        found.append(control)
    for name in ("content", "controls", "title"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child]:
            if isinstance(item, ft.Control):
                found.extend(_controls(item))
    return found


def test_a_call_window_stacks_code_over_trace_on_a_phone() -> None:
    app = call_window_app(width=390)
    app.show_call(1)
    window = app.call_windows[-1]
    body = window.frame.content.controls[0].controls[1].content  # ty: ignore[missing-attribute]
    assert isinstance(body, ft.Column)
    assert (window.left, window.width) == (8.0, 390 - 16)


def test_a_call_window_steps_through_the_call_and_follows_it_in_the_code() -> None:
    """FR-TRC-013: Step, First and Last move through the call's own rows, as in the pane, and
    the code highlights the line of the last row shown."""
    app = call_window_app()
    app.show_call(1)
    window = app.call_windows[-1]

    def press(label: str) -> list[str]:
        button = next(b for b in _buttons(window.frame) if b.content == label)
        assert button.on_click is not None
        cast("Callable[[object], object]", button.on_click)(None)  # the window's lambdas
        return texts(window.frame)

    assert highlighted(window) == ["6", "  return f(m)"]  # the call's last row
    assert "0 / 4 steps" in press("First")
    assert "m = 1×2 = 2" not in texts(window.frame)
    assert highlighted(window) == ["1", "define f(n)"]
    after_step = press("Step")
    assert "1 / 4 steps" in after_step
    assert "m = 1×2 = 2" in after_step
    assert "f(2) → 8" not in after_step
    assert highlighted(window) == ["2", "  m ← n*2"]
    assert "4 / 4 steps" in press("Last")
    assert "f(2) → 8" in texts(window.frame)


def test_a_call_window_moves_and_resizes_within_the_page() -> None:
    app = call_window_app()
    app.show_call(1)
    window = app.call_windows[-1]
    left, top, width, height = window.left, window.top, window.width, window.height

    def drag(handler: Callable[[ft.DragUpdateEvent], None], x: float, y: float) -> None:
        """A drag from (500, 300) by (x, y) in three updates, as the browser reports it: each
        update carries the pointer's position, not the step."""
        start = SimpleNamespace(global_position=SimpleNamespace(x=500, y=300))
        window.start_drag(start)  # ty: ignore[invalid-argument-type]
        for part in (1, 2, 3):
            at = SimpleNamespace(x=500 + x * part / 3, y=300 + y * part / 3)
            handler(SimpleNamespace(global_position=at))  # ty: ignore[invalid-argument-type]

    drag(window.move, -30, 21)
    assert (window.frame.left, window.frame.top) == (left - 30, top + 21)
    drag(window.resize, 51, 42)
    assert (window.frame.width, window.frame.height) == (width + 51, height + 42)
    drag(window.resize, -5000, -5000)
    assert (window.width, window.height) == (320, 240)  # no smaller than this
    drag(window.move, -5000, -5000)
    assert (window.left, window.top) == (0, 0)  # still on the page


def test_a_call_window_opened_from_another_is_offset() -> None:
    app = call_window_app()
    app.show_call(1)
    app.show_call(4)  # f(2), called inside f(1)
    first, second = app.call_windows
    assert (second.left, second.top) == (first.left + 24, first.top + 24)
    assert app.page.overlay == [first.host, second.host]


def _buttons(control: object) -> list[ft.Button]:
    found: list[ft.Button] = []
    if isinstance(control, ft.Button):
        found.append(control)
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child]:
            if isinstance(item, ft.Control):
                found.extend(_buttons(item))
    return found


def _tooltips(control: object) -> list[str]:
    found: list[str] = []
    tooltip = getattr(control, "tooltip", None)
    if isinstance(control, (ft.IconButton, ft.GestureDetector)) and isinstance(tooltip, str):
        found.append(tooltip)
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child]:
            if isinstance(item, ft.Control):
                found.extend(_tooltips(item))
    return found


def test_newton_example_uses_short_names_and_sits_with_numerical_methods() -> None:
    code = [line for line in POLYNOMIAL_NEWTON.splitlines() if not line.lstrip().startswith("//")]
    assert "coefficient" not in "\n".join(code)  # the comments may say it in full
    assert "for each coeff in coeffs" in POLYNOMIAL_NEWTON
    output = run(POLYNOMIAL_NEWTON, Settings()).output
    assert len(output) == 8  # one x for each step of Newton's method
    assert output[-1] == "2.09455"  # the root after 8 steps of Newton's method

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    groups = {
        str(group.content): [
            str(item.content) for item in group.controls if isinstance(item, ft.MenuItemButton)
        ]
        for group in app.build_examples_menu().controls
        if isinstance(group, ft.SubmenuButton)
    }
    assert groups["Numerical methods"] == ["Bisection", "Polynomial + Newton", "Left Riemann sum"]
    assert "Finance" not in groups  # the wiki-only samples are not in the menu
    assert groups["Number theory"] == ["GCD and LCM", "Prime sieve (1 to 100)"]


@pytest.mark.parametrize(
    ("line", "columns", "rows"),
    [
        ("print x", 20, 1),
        ("print x", 0, 1),  # width not known yet: no wrapping
        ("aaaa bbbb cccc", 9, 2),  # "aaaa bbbb" fits; "cccc" wraps
        ("aaaa bbbb cccc", 4, 3),
        ("  x ← x - polynomial(coeffs, x)/derivative(coeffs, x)", 30, 2),
        ("abcdefghijkl", 5, 3),  # a word longer than a row is split
    ],
)
def test_wrapped_rows_follows_word_wrapping(line: str, columns: int, rows: int) -> None:
    assert wrapped_rows(line, columns) == rows


def gutter(app: CodeApp) -> list[tuple[str, float]]:
    """The gutter's numbers, each with the height of its box."""
    return [
        (str(box.content.value), box.height)  # ty: ignore[missing-attribute]
        for box in app.line_number_gutter.controls
    ]


def test_wrapped_lines_get_no_number_of_their_own() -> None:
    """The gutter numbers source lines; a long line's box spans the rows it wraps onto."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width, app.symbol_char_width = 8.65, 11.37  # as measured in Edge
    app.editor_width = EDITOR_SIDE_PADDING + 9 * 8.65 + 1  # room for 9 code characters
    app.set_source("x ← 1\naaaa bbbb cccc\nprint x")
    assert gutter(app) == [("1", ROW_HEIGHT), ("2", 2 * ROW_HEIGHT), ("3", ROW_HEIGHT)]
    app.set_source("x ← 1\nprint x")  # the boxes are kept, and the extra one goes
    assert gutter(app) == [("1", ROW_HEIGHT), ("2", ROW_HEIGHT)]


def test_symbols_are_measured_wider_than_code_characters() -> None:
    """A line with arrows wraps sooner than its length in characters suggests."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width, app.symbol_char_width = 8.65, 11.37
    app.editor_width = EDITOR_SIDE_PADDING + 460  # the 1100 px layout in Edge
    line = "  x ← x - polynomial(coeffs, x)/derivative(coeffs, x)"  # 461.2 px

    assert wrapped_rows(line, app.text_width(), app.char_width) == 2
    assert wrapped_rows(line.replace("←", "="), app.text_width(), app.char_width) == 1


def test_a_row_can_also_end_after_a_slash() -> None:
    # "x ← f(x)/" ends the first row; "derivative(c)" fits whole on the second (3 rows if
    # the line could only break at spaces).
    assert wrapped_rows("x ← f(x)/derivative(c)", 14) == 2
    assert wrapped_rows("aaaa/bbbb", 6) == 2  # breaks after the slash, not inside a word


def test_prime_sieve_example_lists_the_primes_up_to_100() -> None:
    result = run(PRIME_SIEVE, Settings())

    assert result.error is None
    primes = [int(p) for p in result.output[0].strip("[]").split(", ")]
    assert primes == [p for p in range(2, 101) if all(p % d for d in range(2, p))]
    assert len(primes) == 25


class PausePage(SimpleNamespace):
    """A page whose scheduled tasks are kept, to run when the test says the typing paused."""

    def __init__(self) -> None:
        super().__init__(waiting=[])

    def run_task(self, handler: Callable[..., object], *args: object) -> None:
        self.waiting.append((handler, args))


def paused_app(monkeypatch: pytest.MonkeyPatch) -> tuple[CodeApp, PausePage]:
    async def no_wait(_seconds: float) -> None:
        return None

    monkeypatch.setattr("cassim.devices.pseudocode.ui.app.asyncio.sleep", no_wait)
    shell = DummyShell()
    page = PausePage()
    shell.page = page
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.fallback_editor.update = lambda: None
    app.current_source = ""
    return app, page


def type_keys(app: CodeApp, text: str) -> None:
    for end in range(len(app.current_source) + 1, len(text) + 1):
        control = SimpleNamespace(value=text[:end], selection=None, update=lambda: None)
        app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]


def pause(page: PausePage) -> None:
    """Typing stopped: every scheduled check runs, oldest first, as their sleeps end."""
    waiting, page.waiting = page.waiting, []
    for handler, args in waiting:
        asyncio.run(cast("Callable[..., Any]", handler)(*args))


def test_typing_aid_waits_for_a_pause_then_converts_what_was_typed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-SYN-013: converting sent the whole text back from Python, overwriting keys typed in
    the meantime; now nothing is sent until typing pauses, then everything typed converts."""
    app, page = paused_app(monkeypatch)

    type_keys(app, "y <- @pi")
    assert app.current_source == "y <- @pi"  # nothing sent back while typing
    assert len(page.waiting) == len("y <- @pi")
    pause(page)  # only the last check acts; the others see that typing went on

    assert app.current_source == "y ← π"
    assert app.fallback_editor.value == "y ← π"
    assert app.typing_undo == ("y ← π", "y <- @pi")  # Ctrl+Z restores the typed text


def test_typing_aid_leaves_a_paste_and_strings_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page = paused_app(monkeypatch)
    pasted = "x <- 1\nprint x"
    control = SimpleNamespace(value=pasted, selection=None, update=lambda: None)
    app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    pause(page)
    assert app.current_source == pasted

    type_keys(app, pasted + '\nprint "<-"')
    pause(page)
    assert app.current_source.endswith('print "<-"')


def test_typing_aid_leaves_the_lines_between_two_edits_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-SYN-013: typing on the last line, then on the first before the pause, turned the `^2`
    of a pasted line between them into `²` (Pixel 6, 2026-12-31)."""
    app, page = paused_app(monkeypatch)
    app.current_source = "a\nb <- x^2 + 1\nc"
    for text, caret in (
        ("a\nb <- x^2 + 1\nc@", 17),
        ("a\nb <- x^2 + 1\nc@e", 18),
        ("a@\nb <- x^2 + 1\nc@e", 2),
        ("a@e\nb <- x^2 + 1\nc@e", 3),
    ):
        app.editor_selection = (caret, caret)
        control = SimpleNamespace(value=text, selection=None, update=lambda: None)
        app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    pause(page)
    assert app.current_source == "aⅇ\nb <- x^2 + 1\ncⅇ"
    assert app.editor_selection == (2, 2)  # with the edit it was in, not after the other


def test_typing_aid_converts_what_is_typed_straight_after_a_burst(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-SYN-013: on a busy machine `print @` can reach Python as one change, which looks like a
    paste; `pi` typed before the next pause was then left unconverted too."""
    app, page = paused_app(monkeypatch)
    for value in ("print @", "print @pi"):
        control = SimpleNamespace(value=value, selection=None, update=lambda: None)
        app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    pause(page)
    assert app.current_source == "print π"


def test_a_typed_name_starting_with_e_is_not_an_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    app, page = paused_app(monkeypatch)
    type_keys(app, "print @exp + @e")
    pause(page)
    assert app.current_source == "print @exp + ⅇ"


def test_typing_aid_puts_the_caret_back_after_what_was_typed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-SYN-013: after the conversion the caret is where the typing left it, not at the end
    of the text (setting the text would put it there). The browser applies text after a caret
    sent with it, so the text goes alone and the caret a moment later (Simon, 2026-12-20)."""
    app, page = paused_app(monkeypatch)
    app.current_source = "a\nprint b"
    for text in ("a \nprint b", "a <\nprint b", "a <-\nprint b"):  # typed after the `a`
        control = SimpleNamespace(value=text, selection=None, update=lambda: None)
        app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    pause(page)  # the conversion: the text, with no caret
    assert app.fallback_editor.value == "a ←\nprint b"
    assert app.fallback_editor.selection is None
    pause(page)  # then the caret

    assert app.current_source == "a ←\nprint b"
    selection = app.fallback_editor.selection
    assert selection is not None
    assert (selection.base_offset, selection.extent_offset) == (3, 3)  # just after the ←


def test_the_caret_is_not_placed_if_the_code_changed_meanwhile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, page = paused_app(monkeypatch)
    app.current_source = "a\nprint b"
    control = SimpleNamespace(value="a <-\nprint b", selection=None, update=lambda: None)
    app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]
    pause(page)
    app.current_source = "a ← 1\nprint b"  # typed on before the caret step ran
    pause(page)
    assert app.fallback_editor.selection is None


def test_a_call_window_is_modal_and_rearranges_as_it_is_resized() -> None:
    """FR-TRC-013: a dimmed layer over the page takes its clicks while the window is open, and
    the code and trace sit side by side or stack as the window's width allows."""
    app = call_window_app()
    app.show_call(1)
    window = app.call_windows[-1]
    barrier, frame = window.host.controls
    assert frame is window.frame
    assert isinstance(barrier, ft.Container)
    assert (barrier.left, barrier.top, barrier.right, barrier.bottom) == (0, 0, 0, 0)
    assert barrier.bgcolor is not None
    assert isinstance(window.body.content, ft.Row)  # 960 px wide: side by side

    def resize_to(width: float) -> None:
        start = SimpleNamespace(global_position=SimpleNamespace(x=0, y=0))
        window.start_drag(start)  # ty: ignore[invalid-argument-type]
        to = SimpleNamespace(x=width - window.width, y=0)
        window.resize(SimpleNamespace(global_position=to))  # ty: ignore[invalid-argument-type]

    resize_to(500)
    assert isinstance(window.body.content, ft.Column)  # narrow: code above trace
    resize_to(800)
    assert isinstance(window.body.content, ft.Row)


def test_a_call_window_divider_resizes_its_columns() -> None:
    """FR-TRC-013: the line between code and trace is a resize grip, as in the main view."""
    app = call_window_app()
    app.show_call(1)
    window = app.call_windows[-1]
    assert "Resize columns" in [
        control.tooltip
        for control in window.body.content.controls  # ty: ignore[missing-attribute]
        if isinstance(control, ft.GestureDetector)
        for control in [control.content]
    ]
    width = window.width - 16 - DIVIDER_WIDTH  # less the body's padding and the divider
    start = window.parts.first.width
    assert start is not None
    assert start == pytest.approx(0.42 * width)

    def drag(dx: float) -> None:
        window.parts.resize_columns(SimpleNamespace(global_delta=SimpleNamespace(x=dx, y=0)))  # ty: ignore[invalid-argument-type]

    drag(100)
    assert window.parts.first.width == pytest.approx(start + 100)
    drag(10_000)
    assert window.parts.share == 0.8  # no further than this
    resize = SimpleNamespace(global_position=SimpleNamespace(x=0, y=0))
    window.start_drag(resize)  # ty: ignore[invalid-argument-type]
    window.resize(SimpleNamespace(global_position=SimpleNamespace(x=-100, y=0)))  # ty: ignore[invalid-argument-type]
    assert window.parts.first.width == pytest.approx(
        0.8 * (window.width - 16 - DIVIDER_WIDTH)
    )  # keeps its share


def test_help_opens_the_pseudocode_page_of_the_wiki() -> None:
    shell = DummyShell()
    asked: list[tuple[str, str]] = []
    shell.menu_action = lambda action, page="": asked.append((action, page)) or True  # ty: ignore[missing-attribute]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]

    app.cassim_action("help")  # CASSim > Help (wiki)…, which the shell opens for every app

    assert asked == [("help", "Pseudocode.html")]


def test_step_in_the_main_table_steps_over_a_call_and_highlights_the_line() -> None:
    """Step runs a call's own lines in one step (they are seen in its window), and the band
    behind the editor follows the line of the last row, as the call window does."""
    app = call_window_app()
    app.fallback_editor.value = DOUBLING
    app.to_start(None)
    assert app.status.value == "0 / 4 steps"  # define, the call f(1), y ← its value, print y
    assert app.line_band.visible is False

    app.step_forward(None)
    assert (app.status.value, app.highlighted_line) == ("1 / 4 steps", 1)  # define f(n)
    assert app.line_band.top == EDITOR_TOP

    app.step_forward(None)  # over f(1): its lines have all run
    assert (app.status.value, app.highlighted_line) == ("2 / 4 steps", 8)
    assert app.line_band.top == EDITOR_TOP + 7 * ROW_HEIGHT
    assert [
        row.line for row in trace.call_table(app.result, Settings(), 1, cursor=app.cursor).rows
    ] == [2, 3, 6, 6]

    app.step_back(None)
    assert (app.status.value, app.highlighted_line) == ("1 / 4 steps", 1)
    app.to_end(None)
    assert app.status.value == "4 / 4 steps"


def test_a_condition_inside_a_function_is_not_a_main_table_column() -> None:
    """`m > 4` runs inside f: like f's variables, it belongs to the call's window."""
    app = call_window_app()
    assert app.condition_labels() == ()
    _, columns, _ = app.update_vertical_trace()
    assert not [key for key, _, _ in columns if key.startswith("condition:")]


class StoringShell(DummyShell):
    """A shell with storage, a file picker and dialogs, for Open, Save, Import and Export."""

    def __init__(self) -> None:
        super().__init__()
        self.stored: dict[str, str] = {}
        self.downloads: list[tuple[str, str]] = []
        self.picked: str | None = None
        self.dialogs: list[Any] = []
        self.tasks: list[Any] = []
        self.page = SimpleNamespace(
            width=1000,
            show_dialog=self.dialogs.append,
            pop_dialog=lambda: self.dialogs.pop() if self.dialogs else None,
            run_task=lambda handler, *args: self.tasks.append(handler(*args)),
        )

    async def read(self, key: str) -> str | None:
        return self.stored.get(key)

    def write(self, key: str, text: str) -> None:
        self.stored[key] = text

    def remove(self, key: str) -> None:
        self.stored.pop(key, None)

    def confirm(self, title: str, message: str, action: str, accept) -> None:
        asyncio.run(accept())

    async def save_file(self, name: str, text: str, title: str = "") -> None:
        self.downloads.append((name, text))

    async def pick_file(self, extensions: tuple[str, ...], title: str = "") -> str | None:
        return self.picked

    def run_tasks(self) -> None:
        tasks, self.tasks = self.tasks, []
        for task in tasks:
            asyncio.run(task)


def test_open_and_save_use_app_storage_and_files_are_import_and_export() -> None:
    """FR-EDT-002, FR-EDT-003, FR-DOC-010 (decision 0033): Save and Open keep programs by name
    in the app's storage with their language; only Import and Export touch a file."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    labels = [
        "|"
        if isinstance(item, ft.Divider)
        else item_label(item)
        if isinstance(item, ft.MenuItemButton)
        else str(getattr(item, "content", ""))
        for item in app.doc_menu.controls
    ]
    assert labels[:9] == [
        "New",
        "Open…",
        "Save",
        "Save as…",
        "|",
        "Import file…",
        "Export file…",
        "Share link…",
        "|",
    ]  # SDD-15 section 9.4
    app.saved.fresh()
    app.set_source("x ← 1\nprint x\n")
    assert app.saved.dirty()

    app.saved.save()  # never saved: asks for a name
    dialog = shell.dialogs[-1]
    dialog.content.controls[1].value = "First steps"
    dialog.actions[-1].on_click(None)  # Save, last (Material order)
    shell.run_tasks()
    assert not shell.downloads  # nothing was downloaded
    assert '"language": "pseudocode"' in shell.stored["doc:First steps"]
    assert shell.notices[-1][0] == "Saved"
    assert not app.saved.dirty()

    app.set_source("y ← 2\n")
    app.saved.open()  # the list of saved programs; the open one has changes, so it asks first
    shell.dialogs[-1].content.controls[0].on_click(None)
    shell.run_tasks()
    assert app.source() == "x ← 1\nprint x\n"
    assert app.saved.name == "First steps"

    asyncio.run(app.export_file())
    header = "// cassim: angle=radian domain=real language=pseudocode number=approx version=1"
    assert shell.downloads[-1] == ("First steps.pseudo", f"{header}\nx ← 1\nprint x\n")

    shell.picked = "z ← 3\n"
    app.import_file()
    shell.run_tasks()
    assert app.source() == "z ← 3\n"
    assert app.saved.current.stored is None  # an imported file is saved nowhere here yet


def test_export_writes_the_settings_line_and_import_reads_it_back() -> None:
    """FR-EDT-003, decision 0049: the settings go out as the file's first line, a comment, and
    come back in on Import; the editor never shows the line and nothing runs."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_language("python")
    app.set_modes("exact", "degree", "complex")
    app.set_source("print(1)\n")
    asyncio.run(app.export_file())
    name, text = shell.downloads[-1]
    assert name == "untitled.py"
    line = "# cassim: angle=degree domain=complex language=python number=exact version=1"
    assert text == f"{line}\nprint(1)\n"

    other_shell = StoringShell()
    other = CodeApp(other_shell)  # ty: ignore[invalid-argument-type]
    other.saved.fresh()
    other_shell.picked = text
    other.import_file()
    other_shell.run_tasks()
    assert other.source() == "print(1)\n"  # the line is not in the editor
    assert (other.language, other.number_mode, other.angle_mode) == ("python", "exact", "degree")
    assert other.result is None  # nothing ran
    asyncio.run(other.export_file())
    assert other_shell.downloads[-1] == ("untitled.py", text)  # it round-trips


def test_a_file_with_no_settings_line_opens_with_the_defaults() -> None:
    """Decision 0049: old `.pseudo.txt` and plain `.py` files still import; a bad line is not an
    error."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_modes("exact", "degree")
    shell.picked = "x ← 2\nprint x\n"
    app.import_file()
    shell.run_tasks()
    assert app.source() == "x ← 2\nprint x\n"
    assert (app.language, app.number_mode, app.angle_mode) == ("pseudocode", "approx", "radian")

    shell.picked = "// cassim: number=fast angle=degree shape=round\nprint 1\n"
    app.import_file()
    shell.run_tasks()
    assert app.source() == "print 1\n"
    assert (app.language, app.number_mode, app.angle_mode) == ("pseudocode", "approx", "degree")


class ThemedShell(DummyShell):
    """A shell with the shared theme (SDD-15 section 7.1)."""

    def __init__(self, appearance: Appearance) -> None:
        super().__init__()
        self.appearance = appearance
        self.saved_appearances: list[Appearance] = []
        self.dialogs: list[ft.AlertDialog] = []
        self.page = SimpleNamespace(
            update=lambda: None,
            show_dialog=self.dialogs.append,
            pop_dialog=self.dialogs.pop,
            width=1000,
            height=700,
        )

    def save_appearance(self, appearance: Appearance) -> None:
        self.appearance = appearance
        self.saved_appearances.append(appearance)


def test_the_toolbar_and_page_follow_the_shared_theme() -> None:
    """SDD-15 gaps 1 and 2: the toolbar was drawn in Dark's colours whatever the theme, and
    the theme chosen elsewhere was not used."""
    shell = ThemedShell(Appearance("High contrast", {"High contrast": {"chip_edge": "#101010"}}))
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.apply_theme()
    assert shell.page.bgcolor == HIGH_CONTRAST.background
    for button in app.styled_buttons():
        assert button.style is not None
        side = button.style.side
        assert isinstance(side, ft.BorderSide)
        assert side.color == "#101010"  # a colour changed in Customise colours
    assert app.line_band.bgcolor == HIGH_CONTRAST.line_highlight


def test_appearance_is_saved_for_every_app() -> None:
    """SDD-15 gap 1: Appearance… was applied but never saved, so a reload was Dark again."""
    shell = ThemedShell(Appearance())
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.cassim_action("appearance")
    (shown,) = shell.dialogs
    assert shown.title.value == "Appearance"  # ty: ignore[missing-attribute]
    choice = next(c for c in shown.content.controls if isinstance(c, ft.SegmentedButton))  # ty: ignore[missing-attribute]
    choice.selected = ["Light"]
    choice.on_change(None)
    assert shell.page.theme_mode == ft.ThemeMode.LIGHT  # previewed
    save = shown.actions[-1].controls[-1]  # ty: ignore[missing-attribute]
    save.on_click(None)
    assert [a.theme_name for a in shell.saved_appearances] == ["Light"]
    assert app.appearance.theme_name == "Light"


def test_new_asks_first_then_gives_a_blank_program() -> None:
    """SDD-15 section 9.4: Doc > New, which asks before throwing away unsaved work."""
    shell = StoringShell()
    asked: list[str] = []
    shell.confirm = lambda title, _m, _a, accept: (asked.append(title), asyncio.run(accept()))  # ty: ignore[invalid-assignment]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.new_program()
    assert asked == []  # nothing to lose
    app.set_source("x ← 1\n")
    app.new_program()
    assert asked == ["Discard changes?"]
    assert app.source() == ""
    assert not app.saved.dirty()


def test_an_example_asks_before_replacing_unsaved_work() -> None:
    """SDD-15 gap 15: an example used to replace the program without asking."""
    shell = StoringShell()
    asked: list[str] = []
    shell.confirm = lambda title, _m, _a, _accept: asked.append(title)  # ty: ignore[invalid-assignment]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_source("x ← 1\n")
    app.load_example(BISECTION)
    assert asked == ["Discard changes?"]
    assert app.source() == "x ← 1\n"  # not replaced: the answer was not given


def mode_words(app: CodeApp) -> tuple[object, object]:
    """What the Modes button shows, and what a screen reader says for it."""
    text = app.mode_button.content
    assert isinstance(text, ft.Text)
    return text.value, text.semantics_label


def test_the_modes_panel_offers_every_mode_and_each_choice_holds_at_once() -> None:
    """FR-SET-001, FR-SET-003: one button shows the modes, and its panel has them in words
    (Simon, 2026-12-24)."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.choose_mode("angle_mode", "degree")
    app.open_modes()
    panel = shell.dialogs[-1]
    rows = [c for c in panel.content.controls if isinstance(c, ft.Row)]
    switches = [cast("ft.SegmentedButton", row.controls[1]) for row in rows]
    assert [[cast("ft.Text", s.label).value for s in switch.segments] for switch in switches] == [
        ["Approx", "Auto", "Exact"],
        ["Radian", "Degree"],
        ["ℝ Real", "ℂ Complex"],
    ]
    assert [switch.selected for switch in switches] == [["approx"], ["degree"], ["real"]]
    for switch, value in zip(switches, ("exact", "radian", "complex"), strict=True):
        switch.selected = [value]
        cast("Any", switch.on_change)(SimpleNamespace(control=switch))
    assert (app.number_mode, app.angle_mode, app.domain_mode) == ("exact", "radian", "complex")
    assert mode_words(app) == ("Exact  Rad  ℂ", "Modes: Exact, Radian, Complex")
    assert app.settings().complex_domain
    panel.actions[0].on_click(None)
    assert shell.dialogs == []


def test_number_and_angle_belong_to_the_program_and_live_on_the_toolbar() -> None:
    """SDD-15 section 6: one place for each setting. The toolbar sets them; a saved program
    keeps them; Settings no longer repeats them."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.choose_mode("number_mode", "auto")
    app.choose_mode("angle_mode", "degree")
    app.choose_mode("domain_mode", "complex")
    assert app.saved.dirty()  # a mode change is a change to the program
    text = app._dump("Modes")
    other = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    other._load_saved(text, "Modes")
    assert (other.number_mode, other.angle_mode) == ("auto", "degree")
    assert mode_words(other) == ("Auto  Deg  ℂ", "Modes: Auto, Degree, Complex")
    assert other.settings().complex_domain
    app.open_settings()
    settings = shell.dialogs[-1]
    words = [c.value for c in settings.content.controls if isinstance(c, ft.Text)]
    assert "Number mode" not in words
    assert "Angle" not in words


@pytest.mark.parametrize(
    ("attribute", "value"),
    [("number_mode", "exact"), ("angle_mode", "degree"), ("domain_mode", "complex")],
)
def test_a_mode_change_is_kept_at_once_and_marks_the_program_changed(
    attribute: str, value: str
) -> None:
    """FR-SET-003: chosen last and then reloaded, the mode was lost, and no `*` showed."""
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    named: list[bool] = []
    app.show_name = lambda: named.append(app.saved.dirty())
    app.choose_mode(attribute, value)
    assert named == [True]


def test_run_can_be_pressed_again_after_a_fault_in_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]

    def fault(*_: object, **__: object) -> None:
        raise ValueError("a fault")

    monkeypatch.setattr("cassim.devices.pseudocode.ui.app.run", fault)
    with pytest.raises(ValueError, match="a fault"):
        asyncio.run(app._run_code())
    assert not app.running
    assert not app.run_button.disabled
    assert not app.stop_button.visible


def test_real_or_complex_is_kept_only_when_complex_and_starts_real() -> None:
    """FR-SET-003: Real by default; a program saved before the choice existed is unchanged."""
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    assert mode_words(app)[0] == "Approx  Rad  ℝ"
    assert not app.settings().complex_domain
    old = app._dump("Old")
    assert "domain" not in json.loads(old)
    app.choose_mode("domain_mode", "complex")
    assert json.loads(app._dump("New"))["domain"] == "complex"
    assert "domain=complex" in app.file_text()
    app._load_saved(old, "Old")
    assert mode_words(app)[0] == "Approx  Rad  ℝ"
    app.choose_mode("domain_mode", "complex")
    app.choose_mode("domain_mode", "real")
    assert app.domain_mode == "real"


def test_a_share_link_opens_its_program_without_running_it() -> None:
    """FR-DOC-007, FR-EDT-004: Doc > Share link… puts the program in the link; opening the
    link loads it, saved nowhere here, and nothing runs until Run."""
    shell = StoringShell()
    shell.link = lambda fragment: f"https://example.test/#/{fragment}"  # ty: ignore[missing-attribute]
    shared: list[str] = []
    shell.share_link = lambda url, what, width=420: shared.append(url)  # ty: ignore[missing-attribute]
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.set_source("print 6 × 7\n")
    app.choose_mode("angle_mode", "degree")
    app.open_share_link()
    (url,) = shared
    fragment = url.split("#", 1)[1]
    opened = StoringShell()
    opened.route = fragment  # ty: ignore[missing-attribute]
    other = CodeApp(opened)  # ty: ignore[invalid-argument-type]
    other.open_route()
    assert other.source() == "print 6 × 7\n"
    assert other.angle_mode == "degree"
    assert other.result is None  # loaded, not run
    assert other.saved.current.stored is None


def test_python_console_keeps_a_method_call_that_changes_a_list() -> None:
    """`lst.append(3)` is a statement: it is kept for the next line, not printed as a value."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.submit_python_console("lst = [1, 2]") == ""
    assert app.submit_python_console("lst.append(3)") == ""
    assert app.submit_python_console("print(lst)") == "[1, 2, 3]"


def test_reload_to_update_asks_about_an_unsaved_program() -> None:
    """SDD-15 section 5: the shell asks before a reload while the program is not saved, and stops
    asking about it once the app is left."""
    shell = DummyShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    assert shell.has_unsaved == app.saved.dirty
    shell.page.controls = []  # what unmount clears
    app.unmount()
    assert shell.has_unsaved() is False


def sized_app(width: float, height: float = 760) -> CodeApp:
    shell = DummyShell()
    shell.page = SimpleNamespace(overlay=[], update=lambda: None, width=width, height=height)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.view = starting_view(width, height)
    return app


def body_of(app: CodeApp) -> ft.Control:
    app.arrange()
    return app.root.controls[-1]


def test_each_view_lays_the_columns_out_its_own_way() -> None:
    """SDD-15 section 8.1: Computer has the splitter, Tablet the two columns without it, and
    Handheld stacks them; a narrow Computer window stacks too (section 8.2)."""
    app = sized_app(1200)
    computer = body_of(app)
    assert isinstance(computer, ft.Row)
    assert any(  # the splitter: as Noether's, a line to drag under its two arrows
        isinstance(c, ft.Container) and c.width == COLUMN_SPLITTER for c in computer.controls
    )
    app.set_view("tablet")
    tablet = body_of(app)
    assert isinstance(tablet, ft.Row)
    assert not any(isinstance(c, ft.GestureDetector) for c in tablet.controls)
    app.set_view("handheld")
    assert isinstance(body_of(app), ft.Column)
    narrow = sized_app(800)
    assert isinstance(body_of(narrow), ft.Column)


def test_a_phone_follows_its_orientation_and_has_no_computer_view() -> None:
    assert sized_app(390, 844).view == "handheld"
    phone = sized_app(844, 390)
    assert phone.view == "tablet"
    phone.cassim_action("view:computer")  # greyed on a phone
    assert phone.view == "tablet"


def test_the_view_shortcuts_and_start_in() -> None:
    shell = StoringShell()
    shell.page.height = 760
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.on_keyboard(SimpleNamespace(key="H", shift=True, ctrl=False, alt=True, meta=False))  # ty: ignore[invalid-argument-type]
    assert app.view == "handheld"
    app.start_view = "tablet"
    app.save_editor_settings()
    assert json.loads(shell.stored[EDITOR_SETTINGS_KEY])["start"] == "tablet"


def test_tablet_stacks_the_columns_where_two_cannot_fit() -> None:
    app = sized_app(500, 900)
    app.set_view("tablet")
    assert isinstance(body_of(app), ft.Column)


@pytest.mark.parametrize(
    ("width", "height", "stacked", "expected"),
    [
        (915, 412, False, True),  # a Pixel 6 on its side
        (800, 360, False, True),
        (412, 915, True, False),  # upright: Handheld stacks the columns
        (1366, 768, False, False),  # a computer
        (1024, 768, False, False),  # a tablet on its side is no phone
        (915, 412, True, False),  # Handheld chosen on a phone on its side
    ],
)
def test_the_run_buttons_go_to_the_top_bar_only_on_a_phone_on_its_side(
    width: int, height: int, stacked: bool, expected: bool
) -> None:
    """SDD-15 section 8.9 (Simon, Pixel 6, 2026-12-18)."""
    assert runs_in_top_bar(width, height, stacked=stacked) is expected


def test_fitted_panes_fill_the_room_and_keep_a_least_height() -> None:
    code, trace_table = fitted_heights(330)
    assert code == 330 - 8 - 42  # over the collapsed Console's title
    assert trace_table == 330 - 48 - 42 - 16  # under the step slider and collapsed Symbols
    assert fitted_heights(100) == (160, 160)


def _in(control: ft.Control, tree: ft.Control) -> bool:
    if control is tree:
        return True
    children = list(getattr(tree, "controls", None) or [])
    content = getattr(tree, "content", None)
    if isinstance(content, ft.Control):
        children.append(content)
    return any(_in(control, child) for child in children)


def test_a_phone_on_its_side_puts_run_in_the_top_bar_and_lets_each_column_scroll() -> None:
    """Nothing is out of reach at 915 x 412: the run buttons join the top bar, the panes fit
    the height and each column scrolls when an opened pane does not fit."""
    app = sized_app(915, 412)
    body = body_of(app)
    assert isinstance(body, ft.Row)
    assert _in(app.run_button, app.toolbar)
    assert not _in(app.run_button, body)
    assert _in(app.scrubber, body)
    columns = [c for c in (app.left_host, body.controls[-1]) if c is not None]
    scrolls = [getattr(getattr(c, "content", c), "scroll", None) for c in columns]
    assert scrolls == [ft.ScrollMode.AUTO, ft.ScrollMode.AUTO]
    room = 412 - 2 * 8 - 58
    assert (app.editor_pane.height, app.trace_pane.height) == fitted_heights(room)

    app.page.width, app.page.height = 412, 915  # stood up again: as before
    app.on_resize(SimpleNamespace())  # ty: ignore[invalid-argument-type]
    assert app.view == "handheld"
    assert _in(app.run_button, app.trace_controls)
    assert not _in(app.run_button, app.toolbar)
    assert (app.editor_pane.height, app.trace_pane.height) == (470, 420)


def _run_group_offset(app: CodeApp) -> float:
    """The run group's left edge in the top bar, from the top bar's left."""
    lead = app.toolbar.controls[0]
    assert isinstance(lead, ft.Container)
    assert lead.width is not None
    assert app.toolbar.controls[1] is app.run_row
    return lead.width + app.toolbar.spacing


def _right_column_offset(app: CodeApp) -> float:
    """The right column's left edge, from the body's left (which the top bar shares)."""
    body = body_of(app)
    assert isinstance(body, ft.Row)
    offset = 0.0
    for control in body.controls[:-1]:
        width = getattr(control, "width", None)
        assert width is not None
        offset += width + body.spacing
    return offset


@pytest.mark.parametrize(("width", "height"), [(915, 412), (800, 360)])
@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_run_lines_up_with_the_right_column_on_a_phone_on_its_side(
    width: int, height: int, scale: float
) -> None:
    """Run's left edge is the right column's, at any Text size (Simon, Pixel 6, 2026-12-18)."""
    app = sized_app(width, height)
    app.apply_text_size(scale)
    right = _right_column_offset(app)
    assert _run_group_offset(app) == right
    assert app.left_host is not None
    assert right == right_column_left(app.left_host.width or 0, splitter=False)
    assert right >= TOOLBAR_SPAN + 8  # clear of √π

    app.page.width = width + 60  # a resize keeps it lined up
    app.on_resize(SimpleNamespace())  # ty: ignore[invalid-argument-type]
    assert _run_group_offset(app) == _right_column_offset(app)


def test_run_follows_the_top_bar_when_the_left_column_is_too_narrow() -> None:
    assert run_group_left(TOOLBAR_SPAN + 8) == TOOLBAR_SPAN + 8
    assert run_group_left(TOOLBAR_SPAN) is None
    app = sized_app(915, 412)
    app.column_split = 0.28  # the left column dragged narrow: Run goes back after √π
    body_of(app)
    assert app.toolbar_lead is None
    assert app.toolbar.controls[-1] is app.run_row
    assert app.toolbar.controls[: len(app.toolbar_controls)] == app.toolbar_controls


def test_the_splitter_counts_in_computer_view() -> None:
    assert right_column_left(400, splitter=True) == 400 + 24  # Simon, 2026-12-20: tighter
    assert right_column_left(400, splitter=False) == 400 + 8


def test_two_columns_put_the_run_buttons_in_the_top_bar_over_the_trace() -> None:
    """Simon, 2026-12-20: with two columns Run to Last are in the top bar, Run over the right
    column's left edge; the panes keep their heights, which only a phone on its side fits."""
    app = sized_app(1366, 768)
    body = body_of(app)
    assert not _in(app.run_button, body)
    assert _in(app.run_button, app.toolbar)
    assert app.toolbar_lead is not None
    assert app.left_host is not None
    assert app.left_host.width is not None
    right = right_column_left(app.left_host.width, splitter=True)
    assert app.toolbar_lead.width == right - app.toolbar.spacing
    assert (app.editor_pane.height, app.trace_pane.height) == (470, 420)
    app.move_split(SPLITTER_STEP)  # the arrows and the drag keep Run over the column
    assert app.left_host.width is not None
    right = right_column_left(app.left_host.width, splitter=True)
    assert app.toolbar_lead.width == right - app.toolbar.spacing


def test_symbols_start_collapsed_and_stay_collapsed_after_a_run() -> None:
    """The Symbols pane is only needed to change the trace's columns (Simon, 2026-11-30)."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.items_pane.collapsed is True

    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]

    assert app.items_pane.collapsed is True
    assert app.busy.visible is False  # it spins only while the run holds Python up


def test_back_and_the_slider_move_through_the_trace() -> None:
    """FR-TRC-001: step backwards as well as forwards, or drag to any step."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    stops = app.step_stops()
    assert app.back_button in _buttons(app.trace_controls)
    assert (app.scrubber.max, app.scrubber.value, app.scrubber.disabled) == (len(stops), 0, False)

    app.step_forward(None)
    app.step_forward(None)
    app.step_back(None)
    assert app.cursor == stops[0]
    assert app.scrubber.value == 1

    drag = SimpleNamespace(control=SimpleNamespace(value=5.4))
    app.scrubbing(drag)  # ty: ignore[invalid-argument-type]
    assert app.status.value == f"5 / {len(stops)} steps"
    assert app.cursor == stops[0]  # the table waits for the drag to end
    app.scrubbed(drag)  # ty: ignore[invalid-argument-type]
    assert app.cursor == stops[4]


def scroll_event(pixels: float, room: float, length: float) -> ft.OnScrollEvent:
    return cast(
        "ft.OnScrollEvent",
        SimpleNamespace(pixels=pixels, viewport_dimension=room, max_scroll_extent=length - room),
    )


def lines_drawn(app: CodeApp) -> list[int]:
    """The steps whose rows are built, from the hint on each Line cell."""
    rows = [row for row in app.trace_grid.body.controls if isinstance(row, ft.Row)]
    return [int(str(row.controls[0].tooltip).removeprefix("Step ")) for row in rows]


def test_a_long_trace_scrolls_through_the_whole_run() -> None:
    """FR-TRC-001, FR-TRC-002 (Simon, 2026-12-24): every row of a long run is there to scroll
    to. Only those near the view are built, since Flet sends every cell; blank space stands for
    the rest, so the scroll bar covers the whole run."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("t ← 0\nfor i from 1 to 900\n  t ← t + i\nend for")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.to_end(None)
    assert app.result is not None
    count = len(app.result.steps) - 1  # the last is the halt
    length = count * TRACE_ROW_HEIGHT
    grid = app.trace_grid

    def full_height() -> float:
        return sum(cast("ft.Row", row).height or 0 for row in grid.body.controls)

    drawn = lines_drawn(app)
    assert drawn[-1] == count  # Last shows the last row
    assert drawn[0] > 1
    assert len(drawn) < 200
    assert full_height() == length
    grid.rows_scrolled(scroll_event(0, 400, length))  # dragged up to the top
    drawn = lines_drawn(app)
    assert drawn[0] == 1
    assert drawn[-1] < count
    assert full_height() == length
    kept = grid.body.controls[60]
    grid.rows_scrolled(scroll_event(2000, 400, length))
    assert kept in grid.body.controls  # a row still near the view is not built again
    middle = lines_drawn(app)
    assert middle == list(range(middle[0], middle[-1] + 1))
    grid.rows_scrolled(scroll_event(0, 20, 60))  # a cell's own text scrolled, not the table
    assert lines_drawn(app) == middle


def test_the_trace_table_follows_the_row_a_step_reaches() -> None:
    """A Step's new row is brought into view; a scroll away stays until the next move; a pane
    made shorter keeps the row in view."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("t ← 0\nfor i from 1 to 30\n  t ← t + i\nend for")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.to_end(None)
    grid, rows = app.trace_grid, app.trace_grid.rows
    size = SimpleNamespace(width=600, height=10 * TRACE_ROW_HEIGHT + TRACE_ROW_HEIGHT)
    grid.room_changed(size)  # ty: ignore[invalid-argument-type]
    length = rows.edges[-1]
    assert rows.offset == length - 10 * TRACE_ROW_HEIGHT
    size.height = 5 * TRACE_ROW_HEIGHT + TRACE_ROW_HEIGHT
    grid.room_changed(size)  # ty: ignore[invalid-argument-type]
    assert rows.offset == length - 5 * TRACE_ROW_HEIGHT
    grid.rows_scrolled(scroll_event(38, 5 * TRACE_ROW_HEIGHT, length))
    app.update_trace()  # redrawn, not moved: a column ticked, say
    assert rows.offset == 38
    app.step_back(None)
    app.step_forward(None)
    assert rows.offset == length - 5 * TRACE_ROW_HEIGHT
    app.to_start(None)
    assert rows.offset == 0


def test_a_long_horizontal_trace_scrolls_through_every_pass() -> None:
    """FR-TRC-003: every pass can be scrolled to; those near the view are built, and the pass
    a Step reaches is brought into view."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("t ← 0\nfor i from 1 to 300\n  t ← t + i\nend for")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.change_trace_layout("horizontal")
    grid = app.trace_grid

    def line(number: int) -> ft.Row:
        row = grid.lines.controls[number]
        assert isinstance(row, ft.Row)
        return row

    def full_width() -> set[float]:
        return {
            sum(cast("ft.Container", cell).width or 0 for cell in line(number).controls)
            for number in range(len(grid.lines.controls))
        }

    length = grid.passes.edges[-1]
    assert grid.passes.first == 0
    assert full_width() == {length}
    app.to_end(None)
    assert grid.passes.last == len(grid.active_columns) - 1  # as far as the last pass
    assert grid.passes.first > 0
    assert len(line(0).controls) < 100
    assert {round(width, 6) for width in full_width()} == {round(length, 6)}
    kept = line(1).controls[-1]
    view = grid.frozen_view
    app.step_back(None)
    assert app.trace.controls == [view]  # the same control: it stays where it is scrolled to
    assert line(1).controls[-1] is kept
    grid.passes_scrolled(scroll_event(0, 500, length))
    assert grid.passes.first == 0
    app.update_trace()  # redrawn, not moved: it stays where the user scrolled
    assert grid.passes.offset == 0
    app.step_forward(None)  # in the same pass: back to it all the same
    assert grid.passes.offset == length - 500


def test_horizontal_columns_fit_their_text_and_long_runs_show_recent_passes() -> None:
    """FR-TRC-003: no wasted width or needless wrapping; later passes scroll sideways."""
    assert fit_width("Loop 1", ["x ← 1"]) < VARIABLE_COLUMN_WIDTH
    assert fit_width("Loop 1", ["(−5/4 − −3/2)/2 > 0.2 ✘"]) > 150
    assert fit_width("t", ["405450"]) >= 62  # at 59 px its last digit wrapped (2026-12-24)
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("t ← 0\nfor i from 1 to 100\n  t ← t + i\nend for")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.change_trace_layout("horizontal")

    rows = app.update_horizontal_trace()
    assert rows is not None
    assert len(rows[0]) == 1 + 1 + 100  # Code, Init and every pass

    app.to_end(None)
    titles = [key for key in app.trace_grid.active_columns if key.startswith("pass:")]
    assert titles[0] == "pass:Init"
    assert titles[-1] == "pass:Loop 100"


def test_a_symbol_measured_on_its_own_sets_where_its_line_wraps() -> None:
    """≠ is drawn in the code font, narrower than ←; each is measured in its own sample."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width, app.symbol_char_width = 8.4, 11.12
    app.set_source("while b ≠ 0 do")
    assert "≠" in app.char_samples
    app.char_widths["≠"] = 8.4
    assert app.char_width("≠") == 8.4
    assert app.char_width("←") == 11.12  # not measured on its own yet
    # 14 characters of 8.4 px: they fit in 117.6 px, though the old symbol width did not
    app.editor_width = EDITOR_SIDE_PADDING + 14 * 8.4
    assert wrapped_rows("while b ≠ 0 do", app.text_width(), app.char_width) == 1


def test_the_gutter_allows_for_the_gap_before_the_cursor() -> None:
    """A line within a few pixels of the edge wraps in Flutter's text field (its padding, the
    caret and the gap before it), so its box spans two rows: the field keeps 19 px from its
    text, checked against its selection in Chrome (Simon, 2026-12-20)."""
    assert EDITOR_SIDE_PADDING == 19
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width = 10.0
    app.editor_width = 478.0
    line = "a" * 46  # 460 px: 1 px more than the field gives the text (478 - 19)
    app.set_source(f"{line}\nprint 1")
    assert gutter(app) == [("1", 2 * ROW_HEIGHT), ("2", ROW_HEIGHT)]


def test_every_palette_symbol_is_accepted_by_the_pseudocode() -> None:
    """The √π palette offers only what the syntax page lists, and each one runs."""
    from cassim.devices.pseudocode.ui.symbol_palette import SYMBOL_GROUPS  # noqa: PLC0415
    from cassim.runtime.pseudocode.lexer import SUPERSCRIPT_RUN  # noqa: PLC0415

    programs = {
        "←": "x ← 2\nprint x",
        "≠": "print 1 ≠ 2",
        "≤": "print 1 ≤ 2",
        "≥": "print 1 ≥ 2",
        "×": "print 2 × 3",
        "÷": "print 6 ÷ 3",
        "√()": "print √(4)",
        "||": "print |-2|",
        "π": "print π",
        "ⅇ": "print ⅇ",
        "ⅈ": "print 2ⅈ",
        "∞": "print ∞",
        "ᴇ": "print 2ᴇ3",
        "∧": "print true ∧ false",
        "∨": "print true ∨ false",
        "¬": "print ¬ true",
    }
    for _, symbols in SYMBOL_GROUPS:
        for symbol in symbols:
            if all(char in SUPERSCRIPT_RUN for char in symbol.text):
                continue  # a superscript, read by the lexer's own table
            result = run(programs[symbol.text], Settings())
            assert result.error is None, symbol


def test_the_palette_inserts_at_the_caret_of_the_field_used_last() -> None:
    from cassim.devices.pseudocode.ui.symbol_palette import Symbol, insert_at  # noqa: PLC0415

    assert insert_at("x  2", 2, 2, Symbol("←", "Assign")) == ("x ← 2", 3)
    assert insert_at("y ← 4", 4, 5, Symbol("√()", "Square root", caret=1)) == ("y ← √()", 6)

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("x  2")
    app.editor_selection = (2, 2)
    app.insert_symbol(Symbol("←", "Assign"))
    assert (app.source(), app.editor_selection) == ("x ← 2", (3, 3))
    assert app.fallback_editor.selection is not None
    assert app.fallback_editor.selection.extent_offset == 3

    app.set_insert_target("console")
    app.console_input.value = "1 2"
    app.console_selection = (1, 2)
    app.insert_symbol(Symbol("×", "Multiply"))
    assert app.console_input.value == "1×2"
    assert app.source() == "x ← 2"  # the code is left alone


def test_the_palette_button_replaces_the_trace_toggle_on_the_toolbar() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert app.symbol_button in app.toolbar.controls
    assert app.trace_layout not in app.toolbar.controls
    first_row = app.trace_controls.controls[0].controls  # ty: ignore[missing-attribute]
    assert first_row[0] is app.run_button  # Run, then First | Back | Step | Last
    assert app.trace_layout not in first_row
    # the layout button is in the Trace Table pane's title (Simon, 2026-12-01)
    assert app.trace_layout in _controls_in(app.trace_pane.container)


def test_examples_keep_their_names_in_python_and_use_the_recommended_comment() -> None:
    """dialect.md section 14: the pseudocode and its Python use the same names, so none
    may be a Python builtin the translator has to rename; comments are `//` (the syntax
    page's recommended form)."""
    from cassim.devices.pseudocode import examples, wiki_samples  # noqa: PLC0415
    from cassim.runtime.pseudocode import pseudocode_to_python  # noqa: PLC0415

    for name in (
        "EXAMPLE",
        "LINEAR",
        "BISECTION",
        "GCD_LCM",
        "PRIME_SIEVE",
        "DICE_MAX_STATS",
        "D4_SAMPLE_SPACE",
        "LEFT_RIEMANN",
        "POLYNOMIAL_NEWTON",
        "NEWTON_CUBIC",
        "FALSE_POSITION",
        "FIXED_POINT",
        "MONTE_CARLO",
        "COMPOUND_INTEREST",
        "DEPRECIATION",
    ):
        source = getattr(examples, name, None) or getattr(wiki_samples, name)
        assert "renamed" not in pseudocode_to_python(source), name
        assert not any(line.lstrip().startswith("#") for line in source.splitlines()), name


def test_palette_hints_give_what_the_typing_aid_turns_into_each_symbol() -> None:
    from cassim.devices.pseudocode.typing_aids import convert_region  # noqa: PLC0415
    from cassim.devices.pseudocode.ui.symbol_palette import (  # noqa: PLC0415
        SYMBOL_GROUPS,
        TEMPLATE_WIDTH,
        Symbol,
        hint,
        palette,
        typed_forms,
    )

    assert hint(Symbol("←", "Assign")) == r"Assign (←): <-, \gets, \leftarrow"
    assert hint(Symbol("√()", "Square root", caret=1)) == r"Square root √(): \sqrt"
    assert hint(Symbol("||", "Absolute value", caret=1)) == "Absolute value ||"
    for _, symbols in SYMBOL_GROUPS:
        templates = [symbol.caret > 0 for symbol in symbols]
        assert templates == sorted(templates), "templates go last in their group"
        for symbol in symbols:
            for typed in typed_forms(symbol):
                if typed == "^(…)":
                    continue
                text = f"x{typed} "
                assert (
                    convert_region(text, 0, len(text))
                    == f"x{symbol.text[:1] if symbol.caret else symbol.text} "
                ), typed
    rows = palette(lambda _: None, "f", []).controls[1::2]
    buttons = [b for row in rows for b in row.controls if isinstance(b, ft.TextButton)]  # ty: ignore[missing-attribute]
    # wide: the templates, and ᴇ, shown between two boxes
    templates = sum(1 for _, group in SYMBOL_GROUPS for symbol in group if symbol.caret)
    assert sum(1 for b in buttons if b.width == TEMPLATE_WIDTH) == templates + 1
    # A power is a box with plain text raised beside it: the superscript characters come from
    # different fonts, and as labels some did not show on a phone (Simon, 2026-12-04)
    powers = [b.content.controls for b in buttons[8:24]]
    assert all(box.value == "□" for box, _ in powers)
    raised = [lifted.content.value for _, lifted in powers]
    assert raised[:4] == ["2", "3", "−1", "0"]
    assert raised[-1] == "(□)"
    assert not any(char in "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ˣⁿ⁽⁾" for text in raised for char in text)
    # ᴇ writes a number, so a divider sets it apart from the constants
    constants = rows[3].controls  # ty: ignore[missing-attribute]
    assert [type(c).__name__ for c in constants] == ["TextButton"] * 4 + ["Container", "TextButton"]
    assert constants[-1].content.value == "□ᴇ□"


def test_a_line_number_hints_at_its_step_and_the_call_window_steps_back() -> None:
    app = call_window_app()
    table, columns, rows = app.update_vertical_trace()
    app.draw_trace_table(columns, rows, app.call_rows(table))

    def cell_hints(control: object) -> list[str]:
        found = (
            [control.tooltip]
            if isinstance(control, ft.Container) and isinstance(control.tooltip, str)
            else []
        )
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child]:
                if isinstance(item, ft.Control):
                    found.extend(cell_hints(item))
        return found

    assert [h for h in cell_hints(app.trace) if h.startswith("Step ")][:2] == ["Step 1", "Step 2"]

    app.show_call(1)
    window = app.call_windows[-1]
    labels = [b.content for b in _buttons(window.frame)]
    assert labels[:4] == ["First", "Back", "Step", "Last"]
    back = next(b for b in _buttons(window.frame) if b.content == "Back")
    cast("Callable[[object], object]", back.on_click)(None)
    assert "3 / 4 steps" in texts(window.frame)


def test_the_gutter_uses_each_lines_measured_rows_over_the_estimate() -> None:
    """Flutter wraps each line's hidden copy as it wraps the editor; that height wins over
    the estimate from character widths (Simon, 2026-12-01: a comment wrapped at `big²`
    while the gutter's numbers did not)."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width = 10.0
    app.editor_width = EDITOR_SIDE_PADDING + 200
    app.set_source("// sums of big and of big²\nprint 1")
    assert gutter(app) == [("1", 2 * ROW_HEIGHT), ("2", ROW_HEIGHT)]  # 26 characters, 200 px
    probes = app.line_probes.controls
    assert [p.content.value for p in probes] == ["// sums of big and of big²", "print 1"]  # ty: ignore[missing-attribute]
    assert {p.width for p in probes} == {200}  # ty: ignore[missing-attribute]

    measured = probes[0].on_size_change  # ty: ignore[missing-attribute]
    measured(SimpleNamespace(width=200, height=3 * ROW_HEIGHT))
    assert gutter(app) == [("1", 3 * ROW_HEIGHT), ("2", ROW_HEIGHT)]
    probes[1].on_size_change(SimpleNamespace(width=200, height=ROW_HEIGHT))  # ty: ignore[missing-attribute]
    app.highlight_line(2)
    assert app.line_band.top == EDITOR_TOP + 3 * ROW_HEIGHT


def test_a_line_with_a_symbol_gets_the_height_flutter_draws_it() -> None:
    """Simon, 2026-12-19: the numbers drifted from their lines. A line with an arrow is drawn
    about 20.75 px high (the fallback font's metrics), not 20, so each number's box and the
    trace's line band take the height each line was measured at, not a count of 20 px rows."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width = 10.0
    app.editor_width = EDITOR_SIDE_PADDING + 400
    app.set_source("a ← 0\nb ← 1\nprint a")
    for probe, height in zip(app.line_probes.controls, (20.75, 20.75, 20.0), strict=True):
        probe.on_size_change(SimpleNamespace(width=400, height=height))  # ty: ignore[missing-attribute]
    assert gutter(app) == [("1", 20.75), ("2", 20.75), ("3", 20.0)]
    app.highlight_line(3)
    assert app.line_band.top == EDITOR_TOP + 41.5
    assert app.line_band.height == 20.0
    # the code in colour wraps where the text field does, so the heights hold for both
    padding = app.code_colours_box.padding
    assert isinstance(padding, ft.Padding)
    assert padding.left + padding.right == EDITOR_SIDE_PADDING


def test_the_root_finding_and_monte_carlo_examples_find_their_answers() -> None:
    """The numerical methods examples (Simon, 2026-12-01): false position and Newton reach
    the cubic's zero 2.09455, fixed point x = cos x, Monte Carlo about π/4."""
    from cassim.devices.pseudocode import wiki_samples as examples  # noqa: PLC0415

    cubic = run(examples.NEWTON_CUBIC, Settings(), ["1", "0", "-2", "-5", "2"])
    assert cubic.output[-1] == "2.09455"
    assert run(examples.FALSE_POSITION, Settings()).output[-1] == "2.09452"
    assert run(examples.FIXED_POINT, Settings()).output == ["0.739086", "34"]
    assert run(examples.COMPOUND_INTEREST, Settings()).output[-1] == "3 5772.76"
    assert run(examples.DEPRECIATION, Settings()).output[-1] == "6 12000 11314"
    area = float(run(examples.MONTE_CARLO, Settings()).output[0])
    assert abs(area - 0.785398) < 0.05


def test_a_program_waiting_for_input_asks_for_it_in_the_console() -> None:
    """`input` with no value yet is a prompt, not an error; each value typed reruns it."""
    from cassim.devices.pseudocode import wiki_samples as examples  # noqa: PLC0415

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(examples.NEWTON_CUBIC)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert app.console.value == "Type a value for a in the box above and press Enter"

    for value in ("1", "0", "-2", "-5", "2"):
        event = SimpleNamespace(control=SimpleNamespace(value=value, update=lambda: None))
        app.submit_console(event)  # ty: ignore[invalid-argument-type]
    assert str(app.console.value).endswith("2.09455")
    assert "Type a value" not in str(app.console.value).splitlines()[-1]


def _controls_in(control: object) -> list[object]:
    found: list[object] = [control]
    for name in ("content", "controls"):
        child = getattr(control, name, None)
        for item in child if isinstance(child, list) else [child]:
            if isinstance(item, ft.Control):
                found.extend(_controls_in(item))
    return found


# ---- review of batch 2026-12-01b -------------------------------------------------------------


def _language(app: CodeApp, target: str) -> None:
    event = SimpleNamespace(control=SimpleNamespace(selected=[target], update=lambda: None))
    app.toggle_language(cast(ft.Event[ft.SegmentedButton], event))


def _console(app: CodeApp, value: str) -> None:
    event = SimpleNamespace(control=SimpleNamespace(value=value, update=lambda: None))
    app.submit_console(event)  # ty: ignore[invalid-argument-type]


def test_in_python_a_console_value_reaches_a_program_waiting_for_input() -> None:
    """The Console says to type a value; in Python mode the value is the program's input."""
    from cassim.devices.pseudocode import wiki_samples as examples  # noqa: PLC0415

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(examples.NEWTON_CUBIC)
    _language(app, "python")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert "Type a value for a" in str(app.console.value)
    for value in ("1", "0", "-2", "-5", "2"):
        _console(app, value)
    assert str(app.console.value).endswith("2.09455")


def _python_run(source: str) -> CodeApp:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_language("python")
    app.set_source(source)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    return app


def test_python_is_traced_by_its_own_lines() -> None:
    """FR-TRC-001: the trace has the program's lines and values, not its translation's."""
    app = _python_run(
        "# halve it\nx = 8.0\nwhile x > 1:\n    x = x / 2\n    if x == 2:\n"
        "        print(x > 1)\n    elif x < 2:\n        print(x)\n"
    )
    assert app.console.value == "True\n1.0"
    assert app.result is not None
    assert {step.line for step in app.result.steps if step.kind == "assign"} == {2, 4}
    assert app.condition_labels() == ("3: x > 1", "5: x == 2", "7: x < 2")
    app.to_end(None)
    _, _, rows = app.update_vertical_trace()
    assert any("4.0" in cell for row in rows for cell in row)
    app.trace_mode = "horizontal"
    table = app.update_horizontal_trace()
    assert table
    assert any("x = x / 2" in row[0] for row in table)


def test_a_call_in_python_has_its_own_window() -> None:
    app = _python_run("def f(x):\n    y = x + 1\n    return y\n\nprint(f(2))\n")
    assert app.result is not None
    call = next(step.index for step in app.result.steps if step.kind == "call")
    window = CallTrace(app, call)
    assert [text for _, text in window.source] == ["def f(x):", "    y = x + 1", "    return y"]


def test_input_in_python_is_text_and_input_num_a_number() -> None:
    """FR-XLT-002 (Simon, 2026-12-30)"""
    app = _python_run('name = input("Name? ")\nn = input_num()\nprint(name + "7", n + 1)\n')
    assert "Type a value for name" in str(app.console.value)
    _console(app, "7")
    assert "Type a value for n" in str(app.console.value)
    _console(app, "2")
    assert str(app.console.value).endswith("77 3")


def test_a_run_longer_than_its_trace_says_so() -> None:
    """FR-SET-009"""
    app = _python_run("s = 0\nfor k in range(15000):\n    s += k\nprint(s)\n")
    assert app.console.value == (
        "112492500\nThe trace has the first 20,000 steps; the program ran on."
    )


def test_python_that_cannot_run_says_why() -> None:
    shell = DummyShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.set_language("python")
    app.set_source("x = [k for k in range(3)]\n")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert shell.notices[-1][0] == "Cannot run this Python"
    assert app.result is None


def test_a_console_input_run_traces_against_its_own_code() -> None:
    from cassim.devices.pseudocode import wiki_samples as examples  # noqa: PLC0415

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(examples.NEWTON_CUBIC)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    edited = "// a note\n" + examples.NEWTON_CUBIC
    app.fallback_editor.value = edited  # typed into the code box, not loaded
    typed(app, edited, None)
    assert app.trace_source != edited
    _console(app, "1")
    assert app.trace_source == edited
    assert app.horizontal_full is None


def test_the_symbols_button_is_greyed_in_python() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    assert not app.symbol_button.disabled
    _language(app, "python")
    assert app.symbol_button.disabled
    _language(app, "pseudocode")
    assert not app.symbol_button.disabled


def test_the_typing_aid_moves_the_palettes_caret_with_it() -> None:
    from cassim.devices.pseudocode.ui.symbol_palette import Symbol  # noqa: PLC0415

    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("a  1 + b")
    app.editor_selection = (4, 4)  # what the box last reported: after the typed `<-`
    typed(app, "a <- 1 + b", 4)
    assert app.source() == "a ← 1 + b"
    assert app.editor_selection == (3, 3)  # after the arrow, not where `<-` ended
    app.insert_symbol(Symbol("×", "Multiply"))
    assert app.source() == "a ←× 1 + b"


def test_the_vertical_trace_widths_follow_the_run_not_a_reused_id() -> None:
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.update_trace()
    first = app.vertical_whole
    assert first is not None
    assert first.result is app.result
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.update_trace()
    assert app.vertical_whole is not None
    assert app.vertical_whole.result is app.result
    assert app.vertical_whole.result is not first.result


def test_back_closes_the_call_window_opened_last_then_the_one_below() -> None:
    """SDD-15 section 8.5: Back closes a call window as its close button does, the newest
    first (a call opened from inside another), then goes on (False)."""
    app = call_window_app()
    assert app.shell.close_topmost == app.close_topmost
    app.show_call(1)
    first = app.call_windows[-1]
    app.show_call(1)
    assert len(app.call_windows) == 2
    assert app.close_topmost()
    assert app.call_windows == [first]
    assert app.page.overlay == [first.host]
    assert app.close_topmost()
    assert app.call_windows == []
    assert app.page.overlay == []
    assert not app.close_topmost()


def test_a_redrawn_trace_table_keeps_the_rows_it_draws_again() -> None:
    """A Step late in a long trace drew every cell again (about 2,000, 120 ms on a computer and
    longer in the browser). The rows already drawn are kept, so Flet sends only the new one;
    a row whose text changed, or a change of look, draws afresh."""
    from cassim.app.trace_grid import TraceGrid  # noqa: PLC0415

    grid = TraceGrid(lambda _step: None)
    columns = [("__line__", "Line", 40.0), ("a", "a", 76.0)]
    grid.build(columns, [["1", "0"], ["2", "1"]])
    first = list(grid.body.controls)
    table = grid.build(columns, [["1", "0"], ["2", "1"], ["3", "2"]])
    assert table is grid.grid
    assert grid.body.controls[:2] == first
    assert grid.body.controls[0] is first[0]
    assert grid.body.controls[2] not in first
    grid.build(columns, [["1", "0"], ["2", "5"]])  # the second row's text changed
    assert grid.body.controls[0] is first[0]
    assert grid.body.controls[1] is not first[1]
    grid.edge = "#123456"  # a new theme: every row again
    grid.build(columns, [["1", "0"], ["2", "5"]])
    assert grid.body.controls[0] is not first[0]
    assert len(grid.resize_controls["a"]) == 3  # the header and two cells, for a drag


def test_a_changed_line_keeps_its_measured_height_until_a_new_one_comes() -> None:
    """Code review, 2026-12-19: Flet reports a size only when it changes, so `x ← 1` edited
    to `x ← 12` (as tall) brings no report; the line keeps its probe's height rather than
    dropping to the 20 px estimate, and a line inserted above keeps every number in place."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.code_char_width = 10.0
    app.editor_width = EDITOR_SIDE_PADDING + 400
    app.set_source("x ← 1\nprint x")
    for probe, height in zip(app.line_probes.controls, (20.75, 20.0), strict=True):
        probe.on_size_change(SimpleNamespace(width=400, height=height))  # ty: ignore[missing-attribute]
    app.set_source("x ← 12\nprint x")
    assert gutter(app) == [("1", 20.75), ("2", 20.0)]
    app.set_source("x ← 12\nprint x\nprint x")  # a new line: its probe reports its first size
    app.line_probes.controls[2].on_size_change(SimpleNamespace(width=400, height=20.0))  # ty: ignore[missing-attribute]
    assert gutter(app) == [("1", 20.75), ("2", 20.0), ("3", 20.0)]


def test_unchanged_lines_keep_their_coloured_spans() -> None:
    """Code review, 2026-12-19: a keystroke sends Flet only the lines it changed, so typing
    stays quick in a long program; a line seen twice gets spans of its own."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("x ← 1\nend if\nend if")
    before = list(app.code_colours.spans or [])
    app.set_source("x ← 1\nend if\nend if\nprint x")
    after = list(app.code_colours.spans or [])
    assert after[: len(before)] == before
    assert all(a is b for a, b in zip(before, after, strict=False))
    assert len({id(span) for span in after}) == len(after)  # no span is drawn twice


def test_undoing_a_typing_aid_conversion_redraws_the_code() -> None:
    """Code review, 2026-12-19: Ctrl+Z brings `<-` back, and the code in colour, which is
    what shows, says so too."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("x ← 1")
    app.typing_undo = ("x ← 1", "x <- 1")
    event = SimpleNamespace(key="Z", shift=False, ctrl=True, alt=False, meta=False)
    app.on_keyboard(event)  # ty: ignore[invalid-argument-type]
    assert app.source() == "x <- 1"
    shown = "".join(str(span.text) for span in app.code_colours.spans or [])
    assert shown == "x <- 1"


def test_the_field_lays_out_its_text_as_the_code_in_colour_does() -> None:
    """Simon, 2026-12-20: the caret and selection are the field's, drawn over the code in
    colour, so both need the same font, letter spacing, start and width: the theme gave the
    field 0.25 px more per letter and its outline border moved it 4 px."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    field, colours = app.fallback_editor.text_style, app.code_colours.style
    assert field is not None
    assert colours is not None
    assert field.letter_spacing == colours.letter_spacing == 0
    assert field.font_family == colours.font_family == CODE_FONT
    assert isinstance(app.fallback_editor.border, ft.NoInputBorder)
    padding = app.fallback_editor.content_padding
    box = app.code_colours_box.padding
    assert isinstance(padding, ft.Padding)
    assert isinstance(box, ft.Padding)
    assert (padding.left, padding.top) == (box.left, box.top)


def test_the_code_pane_shows_the_programs_name_and_unsaved_changes() -> None:
    """Simon, 2026-12-20: the name a program is saved under, `*` before it while it has
    unsaved changes (as Noether's title bar), in the Code pane's title and the browser tab."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("x ← 1")
    app.saved.remember(Current("Fib", app.saved.mark()))
    assert app.editor_pane.subtitle.value == "· Fib"
    assert str(app.page.title).startswith("Fib – ")
    app.fallback_editor.value = "x ← 2"  # typed
    app.on_fallback_source(SimpleNamespace(control=app.fallback_editor))  # ty: ignore[invalid-argument-type]
    assert app.editor_pane.subtitle.value == "· *Fib"
    app.new_program()
    assert app.editor_pane.subtitle.value == "· Untitled"


FIBONACCI_COLUMNS = "a ← 0\nb ← 1\nfor i from 1 to 3\n  c ← a + b\n  a ← b\n  b ← c\nend for"


def headings(app: CodeApp) -> list[str]:
    _, columns, _ = app.update_vertical_trace()
    return [title for key, title, _ in columns if key.startswith("variable:")]


def test_a_vertical_trace_column_can_be_renamed_and_moved() -> None:
    """Simon, 2026-12-20: the Variables area renames a column (in maths form) and moves it,
    say the loop variable first; the arrangement is the program's, so it is saved with it."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_source(FIBONACCI_COLUMNS)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert headings(app) == ["a", "b", "i", "c"]

    app.move("i", None)
    assert headings(app) == ["i", "a", "b", "c"]
    app.move("c", -1)
    assert headings(app) == ["i", "a", "c", "b"]
    app.move("i", -1)  # already first
    assert headings(app) == ["i", "a", "c", "b"]

    app.rename("variable:b", "b")
    field = shell.dialogs[-1].content
    assert field.value == "b"
    assert (field.selection.start, field.selection.end) == (0, 1)  # typing replaces it
    assert field.helper_max_lines > 1  # all of it, on a phone (Pixel 6)
    field.value = "F_n"
    field.on_submit(None)
    assert headings(app) == ["i", "a", "c", "Fₙ"]
    assert app.saved.dirty()  # the program changed: Save keeps the arrangement

    stored = json.loads(app._dump(""))
    assert stored["columns"] == {"order": ["i", "a", "c", "b"], "labels": {"variable:b": "Fₙ"}}
    other = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    other._load_saved(app._dump(""), "")
    asyncio.run(other.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert headings(other) == ["i", "a", "c", "Fₙ"]

    app.rename("variable:b", "b")
    shell.dialogs[-1].content.value = ""  # empty: the name in the code again
    shell.dialogs[-1].content.on_submit(None)
    assert headings(app) == ["i", "a", "c", "b"]


def test_the_horizontal_trace_offers_only_rename() -> None:
    """Simon, 2026-12-20: the horizontal trace has no variable columns to reorder, so a
    variable's menu there has Rename only; the Move items come back in the vertical trace."""
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_source(FIBONACCI_COLUMNS)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    assert app.move_items
    assert all(item.visible for item in app.move_items)
    app.change_trace_layout("horizontal")
    assert app.trace_mode == "horizontal"
    assert not any(item.visible for item in app.move_items)
    app.change_trace_layout("vertical")
    assert all(item.visible for item in app.move_items)


def test_a_program_saved_before_columns_could_be_arranged_is_unchanged() -> None:
    """No arrangement, no `columns` key: a program saved earlier is not shown as changed."""
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    app.set_source("print 1")
    assert "columns" not in json.loads(app._dump(""))


def test_another_program_starts_with_the_codes_own_columns() -> None:
    app = CodeApp(StoringShell())  # ty: ignore[invalid-argument-type]
    app.set_source(FIBONACCI_COLUMNS)
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.move("i", None)
    app.column_labels["variable:a"] = "x"
    app.load_example("print 1", ask=False)
    assert (app.column_order, app.column_labels) == ((), {})


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("F_n", "Fₙ"),
        ("x_{n+1}", "xₙ₊₁"),
        ("x^2", "x²"),
        ("total", "total"),
        ("a_b", "a_b"),  # no small b: left as typed
        ("\\theta", "θ"),
    ],
)
def test_a_typed_column_heading_takes_its_maths_form(typed: str, shown: str) -> None:
    assert column_heading(typed) == shown


def test_compact_horizontal_trace_is_a_setting_kept_with_the_code_settings() -> None:
    """Simon, 2026-12-20: off by default (the trace as it was), on in Settings."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    assert app.compact_trace is False
    app.open_settings()
    dialog = shell.dialogs[-1]
    switch = next(
        control
        for control in dialog.content.controls
        if isinstance(control, ft.Switch) and control.label == "Compact horizontal trace"
    )
    switch.value = True
    dialog.actions[-1].on_click(None)
    assert app.compact_trace is True
    again = CodeApp(shell)
    asyncio.run(again.load_editor_settings())
    assert again.compact_trace is True


def test_autoformat_tidies_the_code_and_says_what_it_changed() -> None:
    """Simon, 2026-12-20: Doc ▸ Autoformat (Alt+Shift+F) fixes indenting and spacing, with a
    quick summary for the student; a program with an error is left alone."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    app.saved.fresh()
    app.set_source("for i from 1 to 3\nprint i+ 1\nend for")
    app.saved.fresh()  # as if just opened
    app.shortcut("autoformat")
    assert app.source() == "for i from 1 to 3\n  print i + 1\nend for"
    assert shell.said[-1] == "Indented 1 line · spacing fixed on 1 line."
    assert app.saved.dirty()
    app.autoformat()
    assert shell.said[-1] == "Already tidy: nothing to change."
    app.set_source("for i from 1 to\n")
    app.autoformat()
    assert shell.notices[-1][0] == "Autoformat"
    assert app.source() == "for i from 1 to\n"
    assert app.autoformat_item in app.doc_menu.controls


def test_the_indent_is_a_setting_kept_with_the_code_settings() -> None:
    """Simon, 2026-12-20: 2 spaces by default, 4 for those who prefer it; Autoformat and the
    editor's own indent follow it, in Python too."""
    shell = StoringShell()
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    assert app.indent_width == 2
    app.open_settings()
    dialog = shell.dialogs[-1]
    indent = next(
        control
        for control in dialog.content.controls
        if isinstance(control, ft.Dropdown) and control.label == "Indent"
    )
    indent.value = "4"
    dialog.actions[-1].on_click(None)
    assert app.indent_width == 4
    again = CodeApp(shell)
    asyncio.run(again.load_editor_settings())
    assert again.indent_width == 4
    again.language = "python"
    again.set_source("if x:\n  y=1\n")
    again.autoformat()
    assert again.source() == "if x:\n    y = 1\n"


def kept_app(shell: StoringShell, monkeypatch: pytest.MonkeyPatch) -> CodeApp:
    """A Pseudocode app started on `shell`'s storage, as a visit does: the library, then the
    program kept from the last visit."""
    monkeypatch.setattr("cassim.devices.pseudocode.ui.app.KEEP_DELAY", 0)
    app = CodeApp(shell)  # ty: ignore[invalid-argument-type]
    asyncio.run(app.saved.start())
    asyncio.run(app.restore_kept())
    return app


def edit(app: CodeApp, text: str) -> None:
    """Typing: the field holds the new text, then tells the app."""
    app.fallback_editor.value = text
    control = SimpleNamespace(value=text, selection=None, update=lambda: None)
    app.on_fallback_source(SimpleNamespace(control=control))  # ty: ignore[invalid-argument-type]


def test_the_open_program_comes_back_after_a_trip_home(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simon's Pixel check, 2026-12-20: a typed, unsaved line was gone after Back to Home and
    back. The open program is kept a moment after each change and comes back on the next
    visit, still unsaved."""
    shell = StoringShell()
    app = kept_app(shell, monkeypatch)
    assert app.source() == EXAMPLE  # a first visit: the example, with nothing to lose
    assert not app.saved.dirty()
    edit(app, "x ← 1\nprint x")
    shell.run_tasks()
    assert "autosave" in shell.stored

    again = kept_app(shell, monkeypatch)
    assert again.source() == "x ← 1\nprint x"
    assert again.saved.name == "Untitled"
    assert again.saved.dirty()  # unsaved before, unsaved now: Save still asks for a name


def test_a_saved_program_comes_back_with_its_name_and_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shell = StoringShell()
    app = kept_app(shell, monkeypatch)
    edit(app, "print 1")
    asyncio.run(app.saved.store_as("One"))
    shell.run_tasks()
    again = kept_app(shell, monkeypatch)
    assert (again.source(), again.saved.name, again.saved.dirty()) == ("print 1", "One", False)
    edit(again, "print 2")
    shell.run_tasks()
    third = kept_app(shell, monkeypatch)
    assert (third.source(), third.saved.name, third.saved.dirty()) == ("print 2", "One", True)


def test_a_lessons_program_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    shell = StoringShell()
    app = kept_app(shell, monkeypatch)
    edit(app, "mine ← 1")
    shell.run_tasks()
    app.tutorials.run = MagicMock()  # a lesson is on: its code is not the student's
    edit(app, "total ← 0")
    shell.run_tasks()
    assert kept_app(shell, monkeypatch).source() == "mine ← 1"


@pytest.mark.parametrize(
    ("text", "converted", "caret", "expected"),
    [
        ("x <-\nprint b", "x ←\nprint b", 4, 3),  # just after the arrow: after ←
        ("x <-\nprint b", "x ←\nprint b", 1, 1),  # before the change: unmoved
        ("x <-\nprint b", "x ←\nprint b", 10, 9),  # after it: shifted
        ("a <= b", "a ≤ b", 3, 3),  # inside what changed: after it
        ("x <-", "x ←", 99, 3),  # a stale report: the end of what was typed
    ],
)
def test_the_caret_moves_with_a_conversion_before_it(
    text: str, converted: str, caret: int, expected: int
) -> None:
    """Simon, 2026-12-20: typed, moved and typed again within the pause, the caret went to the
    end of both edits' region, so the next key landed far from where the typing was."""
    assert moved_caret(text, converted, caret, len(converted)) == expected


def test_dragging_the_trace_pane_does_not_redraw_the_trace() -> None:
    """Review, 2026-12-21: the pane calls back as it is dragged; only folding or opening it
    redraws the trace (a long run's table would make a drag stutter)."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    calls: list[int] = []
    app.update_trace = lambda: calls.append(1)
    app.trace_pane_changed()  # a drag
    assert calls == []
    app.trace_pane.collapsed = True
    app.trace_pane_changed()
    app.trace_pane_changed()  # still folded, dragged
    assert calls == [1]


def test_an_example_from_the_menu_opens_in_pseudocode_approx_and_radian() -> None:
    """Simon, 2026-12-21: every example starts in Pseudocode and Approx, whatever was showing
    (exact Python's Fractions put students off, and Newton's grow huge)."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_language("python")
    app.set_modes("exact", "degree")
    app.example_chosen("Numerical methods", "Polynomial + Newton", POLYNOMIAL_NEWTON)
    assert app.language == "pseudocode"
    assert (app.number_mode, app.angle_mode) == ("approx", "radian")
    assert app.source() == POLYNOMIAL_NEWTON
    assert mode_words(app)[0] == "Approx  Rad  ℝ"


def test_the_horizontal_trace_keeps_its_code_column_in_view() -> None:
    """Simon, 2026-12-21: the Code column stays put as the passes scroll sideways, as the
    vertical trace keeps its header row."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.result = run(EXAMPLE, Settings(), trace=True)
    app.cursor = len(app.result.steps)
    app.change_trace_layout("horizontal")
    table = app.trace.controls[-1]
    assert isinstance(table, ft.Column)
    assert table.scroll == ft.ScrollMode.AUTO  # up and down: both parts together
    row = table.controls[0]
    assert isinstance(row, ft.Row)
    first, rest = row.controls
    assert isinstance(rest, ft.Row)
    assert first is app.trace_grid.frozen
    assert first.controls[0].content.controls[0].value == "Code"  # ty: ignore[missing-attribute]
    assert rest.scroll == ft.ScrollMode.AUTO  # sideways: the passes only


def test_the_first_step_after_a_run_opens_a_folded_trace_once() -> None:
    """Simon, 2026-12-21: stepping is for watching the trace, so the first step after a run
    opens it; folded again, it stays folded until the next run."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source(EXAMPLE)
    app.trace_pane.toggle_collapsed()
    asyncio.run(app.run_code(None))
    assert app.trace_pane.collapsed  # Run leaves it folded: a long run stays quick
    app.step_forward(None)
    assert not app.trace_pane.collapsed
    app.trace_pane.toggle_collapsed()
    app.step_forward(None)
    app.to_end(None)
    assert app.trace_pane.collapsed
    asyncio.run(app.run_code(None))
    app.step_back(None)
    assert not app.trace_pane.collapsed


def test_a_size_that_comes_after_the_trace_layout_changed() -> None:
    """The vertical and horizontal tables share their columns: the size of the one just put
    away is kept for its next build, and nothing is drawn from the other's columns."""
    app = CodeApp(DummyShell())  # ty: ignore[invalid-argument-type]
    app.set_source("t ← 0\nfor i from 1 to 30\n  t ← t + i\nend for")
    asyncio.run(app.run_code(SimpleNamespace()))  # ty: ignore[invalid-argument-type]
    app.to_end(None)
    grid = app.trace_grid
    size: Any = SimpleNamespace(width=500.0, height=300.0)
    vertical = [("__line__", "Line", 40.0), ("t", "t", 60.0), ("__output__", "Output", 90.0)]
    horizontal = [("__code__", "Code", 120.0), ("pass:0", "Init", 60.0)]
    grid.build_frozen(horizontal, [["t ← 0", "0"]])
    grid.room_changed(size)
    grid.rows_scrolled(scroll_event(0, 300, grid.rows.edges[-1]))
    assert grid.room == 500.0
    grid.build(vertical, [["1", "0", ""]])
    assert sum(grid.widths[key] for key in grid.active_columns) == 500.0
    size.width = 420.0
    grid.passes_room_changed(size)
    assert grid.passes.room == 420.0
