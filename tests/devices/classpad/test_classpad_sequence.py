"""Cauchy's Sequence application (UG ch. 6; Examples 0601-0605; emulator checks 2 and 4).

The tables are checked against the guide's pictures (pp. 125-126) and Examples 0601 and 0604;
the formulas go through the real engine (FR-DEV-009). The engine's compile in more than two
variables is checked too (FR-GRAPH-001).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry
from tests.devices.classpad.test_classpad_statistics import run

from cassim.core.compat.math_source import ARGUMENTS, compile_many_source
from cassim.device.engine import EngineError, LocalEngine, check_op, graph_compile_op
from cassim.devices.classpad import document, number_table
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import sequence_editor as model
from cassim.devices.classpad.dialect import CLASSPAD
from cassim.devices.classpad.main import Calculator
from cassim.devices.classpad.ui.app import APP_LABELS, SEQ_APP
from cassim.devices.classpad.ui.sequence_view import FORMULA
from cassim.graph.sampling import Window
from cassim.graph.scene import Dots, Polyline

# ---- the engine's compile in more variables ------------------------------------------------


def compiled(calculator: Calculator, formula: str) -> Any:
    source, error = asyncio.run(
        calculator.define_graph("seq1", model.engine_formula(formula), "n", model.PARAMETERS)
    )
    assert error is None, error
    assert source is not None
    return compile_many_source(source, model.COUNT)


def test_a_formula_compiles_in_n_and_the_six_terms_and_defines_nothing() -> None:
    calculator = Calculator(LocalEngine(CLASSPAD))
    function = compiled(calculator, "aₙ₊₁+2bₙ-naₙ+cₙ₊₁")
    # n, aₙ, aₙ₊₁, bₙ, bₙ₊₁, cₙ, cₙ₊₁
    assert function(3, 1, 10, 100, 0, 0, 5) == 10 + 200 - 3 + 5
    left = asyncio.run(calculator.evaluate("seq1", keep_ans=True))
    assert left.text == "seq1"  # the definition was a step, deleted again
    assert ARGUMENTS[:2] == ("x", "y")


def test_the_engine_checks_the_second_names() -> None:
    op = check_op(graph_compile_op("seq2", "n", "n", "seqa0,seqa1"))
    assert op.get("second") == "seqa0,seqa1"
    for bad in ("a b", "1a", ",".join(f"v{k}" for k in range(11))):
        with pytest.raises(EngineError):
            check_op(graph_compile_op("seq2", "n", "n", bad))
    with pytest.raises(ValueError, match="variables"):
        compile_many_source("x", 12)


def test_terms_next_to_letters_stay_products() -> None:
    assert model.engine_formula("2aₙ+naₙ₊₁") == "2×seqa0+n×seqa1"
    assert model.engine_formula("aₙ(1-aₙ)") == "seqa0×(1-seqa0)"
    assert model.engine_formula("bₙbₙ") == "seqb0×seqb0"


# ---- the tables (UG pp. 125-126; Examples 0601, 0604) -----------------------------------------


@pytest.fixture(scope="module")
def calculator() -> Calculator:
    return Calculator(LocalEngine(CLASSPAD))


def editor_with(
    calculator: Calculator, formula: str, firsts: tuple[float, float], **settings: Any
) -> model.SequenceEditor:
    editor = model.SequenceEditor(**settings)
    line = editor.lines()[0]
    line.formula, line.ticked = formula, True
    line.values = [float(first) for first in firsts]
    line.compiled = compiled(calculator, formula)
    return editor


def table(editor: model.SequenceEditor) -> dict[str, tuple[float | None, ...]]:
    return {column.name: column.values for column in editor.columns()}


def test_fibonacci_table_of_example_0601(calculator: Calculator) -> None:
    editor = editor_with(calculator, "aₙ₊₁+aₙ", (1, 1), kind=model.KINDS[3])
    editor.table = model.FIBONACCI
    assert table(editor) == {
        "n": (1, 2, 3, 4, 5),
        "aₙ": (1, 1, 2, 3, 5),
        "Sum": (None, 2, 3, 5, 8),
    }


def test_fibonacci_table_with_sigma_display_shows_sums_not_sum(calculator: Calculator) -> None:
    """ClassPad check 5 AK3: with Σdisplay On the Fibonacci table shows Σaₙ in place of its
    Sum column (Example 0601)."""
    editor = editor_with(calculator, "aₙ₊₁+aₙ", (1, 1), kind=model.KINDS[3], sigma=True)
    editor.table = model.FIBONACCI
    assert table(editor) == {
        "n": (1, 2, 3, 4, 5),
        "aₙ": (1, 1, 2, 3, 5),
        "Σaₙ": (1, 2, 4, 7, 12),
    }


def test_sigma_display_adds_from_the_first_term(calculator: Calculator) -> None:
    """ClassPad check 5 AK4: aₙ₊₁=aₙ+bₙ, a₀=1 and bₙ₊₁=n·aₙ, b₀=0 with Σdisplay On give the
    columns n, aₙ, Σaₙ, bₙ, Σbₙ, the sums from a₀ and b₀ though the table starts at n = 1.
    Example 0601 (AK3): the Σ column is plain running sums, 1, 2, 4, 7, 12."""
    editor = editor_with(calculator, "aₙ+bₙ", (1, 0), sigma=True)
    b = editor.recursive[1]
    b.formula, b.ticked = "naₙ", True
    b.values = [0.0, 0.0]
    b.compiled = compiled(calculator, "naₙ")
    assert table(editor) == {
        "n": (1, 2, 3, 4, 5),
        "aₙ": (1, 1, 2, 4, 10),
        "Σaₙ": (2, 3, 5, 9, 19),
        "bₙ": (0, 1, 2, 6, 16),
        "Σbₙ": (0, 1, 3, 9, 25),
    }
    assert [c.name for c in editor.columns()] == ["n", "aₙ", "Σaₙ", "bₙ", "Σbₙ"]
    editor = editor_with(calculator, "aₙ₊₁+aₙ", (1, 1), kind=model.KINDS[3], sigma=True)
    assert table(editor)["Σaₙ"] == (1, 2, 4, 7, 12)
    editor = editor_with(calculator, "n^2-2", (0, 0), tab=model.EXPLICIT, sigma=True, start=0)
    assert table(editor)["ΣaₙE"] == (-2, -3, -1, 6, 20, 43)  # AK8
    back = model.SequenceEditor.from_dict(json.loads(json.dumps(editor.to_dict())))
    assert back.sigma


def test_explicit_sigma_display_starts_at_the_tables_start(calculator: Calculator) -> None:
    """Check 6 AP27: aₙE = n from Start 3 gives 3, 7, 12; and CT63 (FR-CPD-003): 50+10(n-1)
    from Start 1 is 950 at n = 10, not 990 with a term for n = 0."""
    editor = editor_with(calculator, "n", (0, 0), tab=model.EXPLICIT, sigma=True, start=3, end=5)
    assert table(editor)["ΣaₙE"] == (3, 7, 12)
    editor = editor_with(calculator, "50+10(n-1)", (0, 0), tab=model.EXPLICIT, sigma=True, end=10)
    assert table(editor)["ΣaₙE"][-1] == 950


def test_explicit_sums_are_undefined_after_an_undefined_term(calculator: Calculator) -> None:
    """aₙE = 1/n: from Start 1 the sums are 1, 1.5, 1.8333…; from Start 0, where the first
    term is undefined, none is defined."""
    editor = editor_with(calculator, "1/n", (0, 0), tab=model.EXPLICIT, sigma=True, end=3)
    sums = table(editor)["ΣaₙE"]
    assert sums[:2] == (1, 1.5)
    assert sums[2] == pytest.approx(11 / 6)
    editor.start = 0
    assert table(editor)["ΣaₙE"][:2] == (None, None)


def test_progression_of_difference_of_example_0604(calculator: Calculator) -> None:
    editor = editor_with(calculator, "2aₙ+1", (1, 0), kind=model.KINDS[1])
    editor.table = model.DIFFERENCE
    assert table(editor) == {
        "n": (1, 2, 3, 4, 5),
        "aₙ": (1, 3, 7, 15, 31),
        "Dfrn": (None, 2, 4, 8, 16),
        "Quot": (None, None, 2, 2, 2),
    }


def test_the_pictured_geometric_and_arithmetic_tables(calculator: Calculator) -> None:
    editor = editor_with(calculator, "2·aₙ", (2.5, 0))  # a₀ = 2.5: the table starts at a₁
    editor.table = model.GEOMETRIC
    assert table(editor)["aₙ"] == (5, 10, 20, 40, 80)
    assert table(editor)["Quot"] == (None, 2, 2, 2, 2)
    editor = editor_with(calculator, "aₙ+3", (1, 0), kind=model.KINDS[1])
    editor.table = model.ARITHMETIC
    assert table(editor)["Dfrn"] == (None, 3, 3, 3, 3)
    # Example 0604's table from the toolbar's first kind, and the check 4 P10 table
    editor = editor_with(calculator, "aₙ+2", (1, 0))
    assert table(editor) == {"n": (1, 2, 3, 4, 5), "aₙ": (3, 5, 7, 9, 11)}


def test_the_table_shows_decimals(calculator: Calculator) -> None:
    """ClassPad check 5 AK7: aₙ₊₁=aₙ/3, a₀=1 shows decimals in Standard too, never
    fractions: 1, 0.3333, 0.1111, 0.0370, 0.0123, 4.1ᴇ-3; the foot has 0.333333333333333."""
    editor = editor_with(calculator, "aₙ/3", (1, 0), start=0, end=5)
    values = table(editor)["aₙ"]
    assert [number_table.cell_text(v) for v in values] == [
        "1", "0.3333", "0.1111", "0.0370", "0.0123", "4.1ᴇ-3",
    ]  # fmt: skip
    assert number_table.full_text(values[1]) == "0.333333333333333"
    assert number_table.cell_text(0.1 + 0.2) == "0.3"  # exact as typed: no zeros


def test_the_explicit_tab(calculator: Calculator) -> None:
    editor = editor_with(calculator, "n^2-2", (0, 0), tab=model.EXPLICIT)
    assert table(editor) == {"n": (1, 2, 3, 4, 5), "aₙE": (-1, 2, 7, 14, 23)}


def test_lines_step_together_and_undefined_terms(calculator: Calculator) -> None:
    editor = editor_with(calculator, "aₙ+bₙ", (1, 0))
    b = editor.recursive[1]
    b.formula, b.ticked = "naₙ", True
    b.values = [0.0, 0.0]
    b.compiled = compiled(calculator, "naₙ")
    assert table(editor)["aₙ"] == (1, 1, 2, 4, 10)
    assert table(editor)["bₙ"] == (0, 1, 2, 6, 16)
    editor = editor_with(calculator, "1/(aₙ-1)", (1, 0))  # 1/0, then nothing after it
    assert table(editor)["aₙ"] == (None, None, None, None, None)
    editor.start, editor.end = 0, 2
    assert table(editor)["n"] == (0, 1, 2)
    assert table(editor)["aₙ"][0] == 1  # a₀


def test_sequence_table_input_checks(calculator: Calculator) -> None:
    """ClassPad check 5 AK5: Start 0 and End 2000 are taken (2000 rows), Start 1.5 starts the
    table at n = 2, and Start 3 with End 1 is an Invalid Table Input Value."""
    bad = model.BAD_TABLE_INPUT
    assert bad == "Invalid Table Input Value"
    assert model.table_input_error(1, 5) == ""
    assert model.table_input_error(0, 2000) == ""
    assert model.table_input_error(1.5, 5) == ""
    assert model.table_input_error(None, 5) == bad
    assert model.table_input_error(3, 1) == bad
    assert model.table_input_error(1.5, 1.7) == bad  # no whole n between them
    assert model.table_input_error(-1, 5) == bad  # [TBC]
    # review fix: End is capped, so a recursion is not worked out to n = 10⁹ on each refresh
    assert model.table_input_error(9001, 9999) == ""
    assert model.table_input_error(10**9, 10**9 + 5) == bad
    editor = editor_with(calculator, "aₙ+1", (0, 0), start=1.5, end=5)
    assert table(editor)["n"] == (2, 3, 4, 5)
    assert table(editor)["aₙ"] == (2, 3, 4, 5)
    editor.start, editor.end = 0, 2000
    assert len(table(editor)["aₙ"]) == 2001
    assert table(editor)["aₙ"][-1] == 2000
    editor.start, editor.end = 3, 1
    assert table(editor)["n"] == ()
    kept = model.SequenceEditor.from_dict({"start": 3, "end": 1.5})
    assert (kept.start, kept.end) == (3, 1.5)  # kept as typed: the table checks them
    assert model.SequenceEditor.from_dict({"start": "x", "end": None}).end == 5


def test_the_editor_keeps_in_a_document() -> None:
    editor = model.SequenceEditor(kind=model.KINDS[2], start=0, end=9, table=model.GEOMETRIC)
    editor.recursive[0] = model.Line("a", "aₙ₊₁+aₙ", True, ["1", "√2"], [1.0, None])
    back = model.SequenceEditor.from_dict(json.loads(json.dumps(editor.to_dict())))
    assert back.kind == model.KINDS[2]
    assert (back.start, back.end, back.table) == (0, 9, model.GEOMETRIC)
    assert back.recursive[0].starts == ["1", "√2"]
    assert back.recursive[0].values == [1.0, None]  # √2 waits for the engine
    assert model.SequenceEditor.from_dict({"kind": 9, "tab": "x"}) == model.SequenceEditor()


def test_the_graph_joins_or_plots_the_points(calculator: Calculator) -> None:
    editor = editor_with(calculator, "2aₙ+1", (1, 0), kind=model.KINDS[1])
    graph = model.SequenceGraph()
    points = editor.points()
    assert points == [(1, [(1, 1), (2, 3), (3, 7), (4, 15), (5, 31)])]
    shapes = graph.scene(points, 300, 200).layers[1].shapes
    assert {type(s) for s in shapes} == {Polyline, Dots}
    graph.style = model.PLOT
    assert {type(s) for s in graph.scene(points, 300, 200).layers[1].shapes} == {Dots}
    graph.fit(points)
    assert graph.window.y_min < 1
    assert graph.window.y_max > 31


# ---- the app ----------------------------------------------------------------------------------


def test_the_sequence_app_in_computer_view() -> None:
    app = started()
    assert APP_LABELS[SEQ_APP] == "Sequence"
    app.show_app(SEQ_APP)
    view = app.seq
    assert app.body.content is view.part
    # Check 2, S0c: aₙ₊₁ Type a₀, a₀ = 0, nothing ticked
    assert view.boxes[model.RECURSIVE, 0, 0].value == "0"
    view.boxes[model.RECURSIVE, 0, FORMULA].value = "aₙ+2"
    view.exe()
    run(app)
    line = view.editor.recursive[0]
    assert (line.formula, line.ticked) == ("aₙ+2", True)
    assert view.focus == (0, 0)  # EXE moves to a₀ (check 4, P10), highlighted:
    view.insert(kb.Key("1", "1"))  # a key types over its 0
    assert view.boxes[model.RECURSIVE, 0, 0].value == "1"
    view.exe()
    run(app)
    assert line.values[0] == 1
    view.make_table()
    assert [c.values for c in view.editor.columns()][1] == (3, 5, 7, 9, 11)
    view.cursor.column = 1
    app.refresh()
    view.draw_graph(model.CONNECT)
    assert view.graph_on
    assert "Close graph" in [t.label for t in view.tools()]
    view.computer_key("Escape")
    assert not view.graph_on
    page: Any = app.page
    view.open_table_input()
    dialog = page.dialogs[-1]
    start, end = (b for b in dialog.content.controls if hasattr(b, "label"))
    start.value, end.value = "2", "4"
    dialog.actions[-1].on_click(None)
    assert view.editor.columns()[0].values == (2, 3, 4)


def test_a_line_with_another_variable_is_stored() -> None:
    """ClassPad check 5 AK9: `bₙ₊₁=x` is stored and ticked with no error; making the table
    gives Invalid Data Type. A first term √2 shows 1.414213562 once stored."""
    app = started()
    app.show_app(SEQ_APP)
    view = app.seq
    shell: Any = app.shell
    view.boxes[model.RECURSIVE, 0, FORMULA].value = "aₙ+1"
    view.exe()
    run(app)
    view.boxes[model.RECURSIVE, 0, 0].value = "√(2)"
    view.exe()
    run(app)
    assert view.boxes[model.RECURSIVE, 0, 0].value == "1.414213562"
    assert view.editor.recursive[0].values[0] == pytest.approx(2**0.5)
    notices = len(shell.notices)
    view.boxes[model.RECURSIVE, 1, FORMULA].value = "x"  # x is not the formula's
    view.focus = (1, FORMULA)
    view.exe()
    run(app)
    assert len(shell.notices) == notices  # no error yet
    line = view.editor.recursive[1]
    assert (line.formula, line.ticked) == ("x", True)
    view.make_table()
    assert shell.notices[-1] == ("ERROR!", "Invalid Data Type")
    assert not view.table_on
    line.ticked = False
    view.make_table()
    assert view.table_on


def test_the_graph_keeps_the_view_window_and_asks_for_the_type() -> None:
    """ClassPad check 5 AK6: the graph uses the View Window as it stands, not fitted to the
    terms; with Σdisplay On a Type dialog (aₙ or Σaₙ) comes first."""
    app = started()
    app.show_app(SEQ_APP)
    view = app.seq
    view.boxes[model.RECURSIVE, 0, FORMULA].value = "aₙ/3"
    view.exe()
    run(app)
    view.boxes[model.RECURSIVE, 0, 0].value = "1"
    view.exe()
    run(app)
    window = Window(-4, 4, -0.15, 0.5)
    view.graph.window = window
    view.draw_graph(model.CONNECT)
    assert view.graph_on
    assert view.graph.window == window  # (0, 1) is off the top, as on the device
    view.close_graph()
    view.menu("sigma:on")
    assert view.editor.sigma
    page: Any = app.page
    dialogs = len(page.dialogs)
    view.draw_graph(model.PLOT)
    assert not view.graph_on
    dialog = page.dialogs[-1]
    assert len(page.dialogs) == dialogs + 1
    (kind,) = (b for b in dialog.content.controls if hasattr(b, "label"))
    assert [o.text for o in kind.options] == ["aₙ", "Σaₙ"]
    kind.value = "sigma"
    dialog.actions[-1].on_click(None)
    assert view.graph_on
    assert view.graph_sigma
    assert view.graph.window == window
    view.zoom_auto()
    assert view.graph.window.y_max > 1.4  # fitted to the sums, which reach 1.4979


def test_the_tables_messages() -> None:
    """ClassPad check 5 AK5: Start 3, End 1 is taken; making the table gives Invalid Table
    Input Value, and with nothing ticked No Sequences Selected."""
    app = started()
    app.show_app(SEQ_APP)
    view = app.seq
    view.boxes[model.RECURSIVE, 0, FORMULA].value = "aₙ+2"
    view.exe()
    run(app)
    view.make_table()
    assert view.table_on
    shell: Any = app.shell
    page: Any = app.page
    view.open_table_input()
    dialog = page.dialogs[-1]
    start, end = (b for b in dialog.content.controls if hasattr(b, "label"))
    start.value, end.value = "3", "1"
    dialog.actions[-1].on_click(None)
    assert (view.editor.start, view.editor.end) == (3, 1)
    assert shell.notices[-1] == ("ERROR!", "Invalid Table Input Value")
    assert not view.table_on
    view.make_table()
    assert shell.notices[-1] == ("ERROR!", "Invalid Table Input Value")
    assert not view.table_on
    for line in view.editor.recursive:
        line.ticked = False
    view.make_table()
    assert shell.notices[-1] == ("ERROR!", "No Sequences Selected")
    view.draw_graph(model.CONNECT)
    assert shell.notices[-1] == ("ERROR!", "No Sequences Selected")


def test_typing_on_the_handhelds_keys_and_a_document() -> None:
    store: dict[str, str] = {}
    app = started(store)
    app.cassim_action("view:handheld")
    app.show_app(SEQ_APP)
    run(app)
    view = app.seq
    view.menu("kind:1")  # aₙ₊₁Type a₁
    assert view.editor.kind.starts("a") == ("a₁",)
    view.menu("insert:2")
    app.press(kb.Key("2", "2"))
    view.menu("insert:aₙ")
    assert view.boxes[model.RECURSIVE, 0, FORMULA].value == "22aₙ"
    for _ in range(3):  # aₙ is two characters
        app.press(kb.Key("⌫", action=kb.BACKSPACE))
    view.menu("insert:aₙ")
    app.press(kb.Key("+", "+"))
    app.press(kb.Key("1", "1"))
    app.press(kb.Key("EXE", action=kb.EXE))
    run(app)
    assert view.editor.recursive[0].formula == "2aₙ+1"
    view.boxes[model.RECURSIVE, 0, 0].value = "√4"  # worked out by the engine
    app.press(kb.Key("EXE", action=kb.EXE))
    run(app)
    assert view.editor.recursive[0].values[0] == pytest.approx(2)
    view.menu(f"table:{model.ARITHMETIC}")
    assert view.table_on
    assert [c.name for c in view.editor.columns()] == ["n", "aₙ", "Dfrn"]
    view.table_active = True
    app.press(kb.Key("▼", action=kb.DOWN))
    assert view.cursor.row == 1
    saved = json.loads(app._dump("seq"))
    assert saved["sequence"]["recursive"][0]["formula"] == "2aₙ+1"
    kept = document.loads(json.dumps(saved))
    other = started()
    asyncio.run(other.seq.load(kept.sequence))
    run(other)
    line = other.seq.editor.recursive[0]
    assert (line.formula, line.ticked, line.values[0]) == ("2aₙ+1", True, pytest.approx(2))
    assert other.seq.editor.kind == model.KINDS[1]
    view.menu("clear_all")
    assert view.editor.recursive[0] == model.Line("a")


def test_rsolve_and_sigma_stay_mains() -> None:
    """The RUN window is Main: the guide's Examples 0602 and 0603 there."""
    app = started()
    type_entry(app, "rSolve(aₙ₊₁=aₙ+2,a₁=1)")
    type_entry(app, "Σ(n^2+2n-1,n,2,10)")
    assert [p.text for p in app.area.pairs] == ["{aₙ=2·n-1}", "483"]


def test_the_sequence_screens_load_without_mpmath() -> None:
    """The app's screens run in the browser's Python, which has no mpmath or SymPy."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    code = (
        "import sys\n"
        "class Block:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('mpmath', 'sympy'):\n"
        "            raise ImportError(name)\n"
        "sys.meta_path.insert(0, Block())\n"
        "from cassim.devices.classpad.ui import sequence_view\n"
        "print(sequence_view.model.engine_formula('2aₙ'))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False, timeout=60,
        encoding="utf-8", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "2×seqa0"


def test_the_view_window_writes_an_exponent_with_e_marker() -> None:
    """Review fix: View Window's boxes showed Python's `1e+12` (FR-DEV-009)."""
    app = started()
    app.show_app(SEQ_APP)
    run(app)
    view = app.seq
    view.graph.window = Window(-1e12, 1e12, -2.5e-7, 10)
    view.open_view_window()
    page: Any = app.page
    boxes = [b.value for b in page.dialogs[-1].content.controls if hasattr(b, "label")]
    assert (boxes[0], boxes[1], boxes[3]) == ("-1ᴇ12", "1ᴇ12", "-2.5ᴇ-7")  # xscale between


def test_the_table_kinds_come_from_the_arrow_beside_the_table_button() -> None:
    """ClassPad check 5 AK3: the ▼ beside the table button lists the table kinds; choosing
    one closes the list and makes that table at once."""
    app = started()
    app.show_app(SEQ_APP)
    run(app)
    view = app.seq
    view.boxes[model.RECURSIVE, 0, FORMULA].value = "3aₙ"
    view.focus = (0, FORMULA)
    app.press(kb.Key("EXE", action=kb.EXE))
    run(app)
    assert [t.label for t in view.tools()][:2] == [model.TABLE_KINDS[model.ORDERED], "Table types"]
    act = {t.label: t for t in view.tools()}["Table types"].act
    assert act is not None
    act()
    view.draw()
    assert view.table_types.visible
    assert len(view.table_types.controls) == len(model.TABLE_KINDS)
    view.choose_table(model.GEOMETRIC)
    run(app)
    assert view.table_on
    assert not view.table_types_open
    assert [c.name for c in view.editor.columns()] == ["n", "aₙ", "Quot"]
