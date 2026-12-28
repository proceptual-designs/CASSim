"""Function Graphs page data and scenes (FR-GRAPH-003, FR-GRAPH-004, FR-GRAPH-006)."""

from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from cassim.core.builtin_names import is_builtin
from cassim.core.compat.math_source import (
    compile_many_source,
    compile_math_source,
    compile_relation_source,
)
from cassim.core.settings import Angle, variable_key
from cassim.device.clipboard import Clipboard
from cassim.device.editor import EMPTY_SLOT, Row, row_latex
from cassim.device.editor_ast import row_from_text
from cassim.device.engine import (
    UNDEFINED_NAME,
    RemoteSession,
    code_runs,
    compile_graph,
    graph_calc_op,
    graph_compile_op,
    graph_points,
    graph_points_op,
    has_code,
)
from cassim.device.entry_session import EntryRules, EntrySession
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_axis,
    graph_curves,
    graph_drag,
    graph_slider_edit,
    graph_sliders,
    graph_table,
    graph_tools,
)
from cassim.devices.nspire.pages.graph_curves import CUSTOM, DIFFEQ, SEQUENCE
from cassim.devices.nspire.pages.written import REPLY_BASE
from cassim.doc.document import PageType
from cassim.graph import conics, diffeq, implicit
from cassim.graph.sampled import Sampled, tidy
from cassim.graph.sampling import (
    FINE,
    ROUGH,
    CompiledFunction,
    Viewport,
    Window,
    sample_function,
    sample_traced,
)
from cassim.graph.scene import Box, Dots, Label, Layer, Polyline, Scene, Segments, Stroke
from cassim.graph.zoom import parse_window_value, window_text
from cassim.stats.data import as_numbers, parse_items

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping

    from cassim.core.session import Session
    from cassim.device.engine import GraphCalcReply, GraphCompileReply, GraphPointsReply
    from cassim.doc.document import Page, Problem
    from cassim.graph.scene import Shape

_FUNCTION_RE = re.compile(r"f([1-9]\d?)$")
# a parametric xN (with yN), a polar rN or a scatter plot sN
# and a relation relN, a differential equation dN (in yN), a sequence uN and a custom plot pN
_CURVE_RE = re.compile(r"(rel|[xrsdup])([1-9]\d?)$")
# The kinds of graph entry built (Menu > 3 Graph entry/edit): fN(x), xN(t) with yN(t),
# rN(θ), and sN, a scatter plot of two lists
FUNCTION, PARAMETRIC, POLAR, SCATTER = "function", "parametric", "polar", "scatter"
RELATION = "relation"  # relN(x,y): `x^2+y^2=9`, `y<x+1`, `x=3`
# A relation's relation symbols, typed or as the editor shows them, by what g = left -
# right must be where it holds
_RELATION_SYMBOLS = (
    ("<=", "≤"), (">=", "≥"), ("≤", "≤"), ("≥", "≥"), ("=", "="), ("<", "<"), (">", ">"),
)  # fmt: skip
# A new parametric or polar graph's t or θ runs from 0 to 2π in steps of π/24, shown as
# `0≤t≤6.28  tstep=0.13` (emulator-graphs6 results; whether the step is π/24 or 0.13: AB1)
DEFAULT_SPAN = (0.0, 2 * math.pi, math.pi / 24)


def default_span(angle: Angle) -> tuple[float, float, float]:
    """One turn in 48 steps, in the document's angle unit: 0 to 360 by 7.5 in Degree."""
    return 0.0, 2 * angle.half_turn, angle.half_turn / 24


def _span_in(span: tuple[float, float, float], angle: Angle) -> tuple[float, float, float]:
    """A range of t or θ, a default one put in the unit now used."""
    return default_span(angle) if span in map(default_span, Angle) else span


SPAN_FIELDS = ("min", "max", "step")
_PAGE_UNDO_DEPTH = 30
# Replies to scatter plots' expressions: past any text object's index, before the Notes'
SCATTER_REPLIES = 500_000
_BY_PAGE = (RELATION, DIFFEQ, SEQUENCE)  # numbered on each page alone (`_reply_name`)
_DEFINE_NOTHING = (SCATTER, RELATION, DIFFEQ, CUSTOM)  # in the Problem
_MAX_FUNCTION_NUMBER = 99
_WINDOW_FIELDS = 4
# The device's default colours in order (emulator run 5, R5-D36; f8 is blue again, G-D12h).
# Names are theme tokens; `ink` is TI's black, the screen's foreground colour.
FUNCTION_COLOURS = (
    "graph_blue",
    "graph_red",
    "ink",
    "graph_magenta",
    "graph_green",
    "graph_orange",
    "graph_brown",
)


def function_colour(name: str) -> str:
    """A function's colour follows its number, so it is the same on every page of a Problem.
    A parametric or polar graph's follows its own number the same way (a guess: check list)."""
    match = _FUNCTION_RE.fullmatch(name) or _CURVE_RE.fullmatch(name)
    number = int(match.groups()[-1]) if match is not None else 1
    if kind_of(name) == DIFFEQ:
        number -= 1  # the first is brown (emulator run 12, AF6), the last of the colours
    return FUNCTION_COLOURS[(number - 1) % len(FUNCTION_COLOURS)]


def kind_of(name: str) -> str:
    """The kind of graph an entry's name gives: f1 a function, x1 (with y1) parametric, r1
    polar, s1 a scatter plot."""
    match = _CURVE_RE.fullmatch(name)
    if match is None:
        return FUNCTION
    kinds = {
        **{"x": PARAMETRIC, "r": POLAR, "rel": RELATION},
        **{"d": DIFFEQ, "u": SEQUENCE, "p": CUSTOM},
    }
    return kinds.get(match[1], SCATTER)


def is_entry_name(name: str) -> bool:
    """A name a graph entry can have: fN, xN, rN, sN, relN, dN, uN or pN."""
    return bool(_FUNCTION_RE.fullmatch(name) or _CURVE_RE.fullmatch(name))


_RELATIONS = frozenset("<>≤≥≠")


def graph_definition(expression: str) -> str:
    """The definition a graph entry stores. A restriction typed with `|` and an inequality
    (`x^2|x>0`, `x^2|-1<x<2`) is kept as a one-piece piecewise, as on the device (graphs4 D13),
    so the graph and the function are undefined outside it; a `|` substitution is left alone."""
    depth = 0
    bar = -1
    for index, character in enumerate(expression):
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif character == "|" and depth == 0:
            bar = index
    if bar <= 0:
        return expression
    value, condition = expression[:bar].strip(), expression[bar + 1 :].strip()
    if not value or not _RELATIONS & set(condition):
        return expression
    return f"when({condition},{value})"


def label_latex(root: Row, is_defined: Callable[[str], bool]) -> str:
    """A function's label as the device draws it (emulator run 6, R6-A9): a restriction as a
    one-row brace, `f9(x)={x², x>0`, and a piecewise template's empty last condition as
    `Else`, `f10(x)={x+1, x<0 ; x², Else`."""
    if "|" in root:
        bar = len(root) - 1 - root[::-1].index("|")
        condition = _trimmed(root[bar + 1 :])
        if bar > 0 and any(node in _RELATIONS for node in condition):
            value = row_latex(_trimmed(root[:bar]), is_defined)
            return rf"\begin{{cases}}{value}, & {row_latex(condition, is_defined)}\end{{cases}}"
    shown = row_latex(root, is_defined)
    return shown.replace(rf", & {EMPTY_SLOT}\end{{cases}}", r", & \mathrm{Else}\end{cases}")


def curve_latex(entry: FunctionEntry, is_defined: Callable[[str], bool]) -> str:
    """The label of a graph that is not a function: a relation as entered, with no name
    (`x²+y²=1`); a parametric graph's two lines; `r1(θ)=…`; a scatter plot's `(xs,ys)`, or
    `s2:user-defined` for lists typed in; a differential equation's `y1_1` (emulator run 13,
    R13-AT2 to AT8). A sequence's is its rule, which `graph_actions.label_latex` names."""
    bodies = [row_latex(part.editor.root, is_defined) for part in entry.parts]
    if entry.kind == DIFFEQ:
        return rf"\mathbf{{y{graph_curves.number_of(entry)}\_1}}"
    if entry.kind == SCATTER:
        if all(text.strip().isidentifier() for text in entry.texts):
            return f"({bodies[0]},{bodies[1]})"
        return rf"\mathbf{{{entry.name}}}\text{{:user-defined}}"
    if entry.kind == CUSTOM:  # emulator run 14, R14-CA1
        one, two = graph_curves.plotted_sequences(entry)
        return rf"{entry.name}{{:}}(\mathbf{{u{one}}}(n),\mathbf{{u{two}}}(n))"
    if entry.kind in (RELATION, SEQUENCE):
        return label_latex(entry.parts[0].editor.root, is_defined)
    variable = r"\theta" if entry.kind == POLAR else entry.variable
    named = [
        rf"\mathbf{{{name}}}({variable})={body}"
        for name, body in zip(entry.names, bodies, strict=True)
    ]
    return named[0] if len(named) == 1 else rf"\begin{{cases}}{r' \\ '.join(named)}\end{{cases}}"


PLOTTING = "Plotting…"  # in place of an error while the engine compiles a function
AXIS_REACH = 6.0  # pixels from an axis at which a drag takes the axis, not the plane
AXIS_ORIGIN_GAP = 10.0  # pixels round the origin where a drag stays a pan


def axis_grabbed(origin: tuple[float, float], start: tuple[float, float]) -> str | None:
    """Which axis a drag starting at `start` takes: "x" on the x axis, "y" on the y axis,
    None for the plane (a pan). Near the origin the distance to it means nothing, so a pan."""
    dx, dy = start[0] - origin[0], start[1] - origin[1]
    if abs(dy) <= AXIS_REACH and abs(dx) > AXIS_ORIGIN_GAP:
        return "x"
    if abs(dx) <= AXIS_REACH and abs(dy) > AXIS_ORIGIN_GAP:
        return "y"
    return None


def axis_drag_factor(
    axis: str, origin: tuple[float, float], before: tuple[float, float], after: tuple[float, float]
) -> float:
    """The zoom an axis drag makes about the origin: the distance from the origin before over
    the distance after. Dragging a tick away from the origin zooms in, toward it zooms out. A
    drag across the origin does nothing.

    CASSim applies it to the dragged axis alone (Simon, 2026-11-30): a pinch or the menu zooms
    both. On the device a plain drag takes the other axis with it (emulator run 6, R6-A1,
    Handheld view: x 50 px out took -10..10 to -4.18..4.18 and y with it)."""
    index = 0 if axis == "x" else 1
    old, new = before[index] - origin[index], after[index] - origin[index]
    if old == 0 or new == 0 or (old > 0) != (new > 0):
        return 1.0
    return old / new


def _trimmed(row: Row) -> Row:
    """A row without spaces at its ends."""
    start, end = 0, len(row)
    while start < end and row[start] == " ":
        start += 1
    while end > start and row[end - 1] == " ":
        end -= 1
    return row[start:end]


class GridStyle(StrEnum):
    NONE = "none"
    DOT = "dot"
    LINED = "lined"


_ANS = re.compile(r"\bans\b", re.IGNORECASE)
GRAPH_ANS = "Ans cannot be used in a graph: type the value or expression instead."


@dataclass
class FunctionEntry:
    """A graph entry: a function fN(x), a parametric graph xN(t) and yN(t), a polar rN(θ), or a
    scatter plot sN of two lists (`xs`, `ys` or typed `{1,2,3}`).

    Only a function has `compiled`, so what works on y = f(x) alone (Trace, Analyze Graph, the
    table, a curve drag, labels) passes the others by; theirs are in `traced`."""

    name: str
    # the lines typed in, two for a parametric graph; no `Ans` in front of an operator typed
    # first
    parts: list[EntrySession] = field(repr=False)
    expression: str = ""
    latex: str = ""
    visible: bool = True
    source: str | None = field(default=None, repr=False)
    compiled: CompiledFunction | None = field(default=None, repr=False)
    # a function with a loop, say: it has no formula, and `compiled` reads these values
    sampled: Sampled | None = field(default=None, repr=False)
    error: str = ""
    kind: str = FUNCTION
    part: int = 0  # the line being typed in
    expression2: str = ""  # a parametric graph's yN(t), a scatter or custom plot's y
    span: tuple[float, float, float] = DEFAULT_SPAN  # t or θ: min, max and step
    traced: list[CompiledFunction | None] = field(default_factory=list, repr=False)
    # a relation: g(x, y) = left - right, and its symbol (=, <, ≤, >, ≥)
    # (a differential equation: y' as f(x, y); a sequence: its rule in n and the terms it uses)
    relation: Callable[..., float] | None = field(default=None, repr=False)
    symbol: str = ""
    expression3: str = ""  # a differential equation's y₀ (its x₀ is `expression2`)
    solving: diffeq.Method = field(default_factory=diffeq.Method)
    start: tuple[float, float] | None = None  # a differential equation's (x₀, y₀)
    initial: tuple[float, ...] = ()  # a sequence's first terms
    uses: tuple[tuple[int, int], ...] = ()  # and the terms it uses (`graph.sequences.Rule`)
    # what is drawn of it, and for what (`graph_curves.lines`)
    lines: tuple[object, list[list[tuple[float, float]]]] | None = field(default=None, repr=False)
    stored: str = field(default="", repr=False)  # and how its terms were last stored

    @property
    def editing(self) -> EntrySession:
        return self.parts[self.part]

    @property
    def variable(self) -> str:
        """What the entry is a function of: x, t or θ (a scatter plot: nothing)."""
        letters = {PARAMETRIC: "t", POLAR: "θ", SCATTER: "", SEQUENCE: "n", CUSTOM: "n"}
        return letters.get(self.kind, "x")

    @property
    def prompts(self) -> tuple[str, ...]:
        """What the entry line shows before each line: `f1(x) =`; `x1(t) =` and `y1(t) =`; a
        scatter plot's `s1  x←` and `y←` (emulator-graphs2 results); `rel1(x,y):`, where the
        device has a line to itself for the name and CASSim puts the relation beside it."""
        if self.kind in graph_curves.KINDS:
            return graph_curves.prompts(self)
        if self.kind == SCATTER:
            return f"{self.name}  x←", "y←"
        if self.kind == RELATION:
            return (f"{self.name}(x,y):",)  # emulator-graphs2 D15
        return tuple(f"{name}({self.variable}) =" for name in self.names)

    @property
    def has_span(self) -> bool:
        """Whether the entry has a range: t, θ, n, or a solution's plot start, end and step."""
        return self.kind in (PARAMETRIC, POLAR, DIFFEQ, SEQUENCE, CUSTOM)

    @property
    def texts(self) -> tuple[str, ...]:
        """What was entered in each of its boxes."""
        return (self.expression, self.expression2, self.expression3)[: len(self.parts)]

    @property
    def defined(self) -> tuple[str, ...]:
        """The functions the entry defines in the Problem: none for a scatter plot."""
        return () if self.kind in _DEFINE_NOTHING else self.names

    @property
    def names(self) -> tuple[str, ...]:
        """The functions the entry defines: `x1` and `y1` for a parametric graph."""
        return (self.name, "y" + self.name[1:]) if self.kind == PARAMETRIC else (self.name,)

    @property
    def drawn(self) -> bool:
        """A parametric or polar graph with every part compiled; a scatter or custom plot
        entered."""
        if self.kind in (SCATTER, CUSTOM):
            return bool(self.expression and self.expression2)
        if self.kind in (RELATION, DIFFEQ, SEQUENCE):
            return self.relation is not None
        return len(self.traced) == len(self.names) and all(part is not None for part in self.traced)


def list_text(entry: FunctionEntry) -> str:
    """An entry as the Graph functions list shows it, named as on its entry line:
    `f1(x) = x^2`, `rel1(x,y): x^2+y^2=9`, `x1(t) = …` with nothing entered."""
    typed = [
        text or part.editor.linear() for text, part in zip(entry.texts, entry.parts, strict=True)
    ]
    return ", ".join(
        f"{prompt} {text or '…'}"
        for n, (prompt, text) in enumerate(zip(entry.prompts, typed, strict=True))
        if text or n == 0
    )


def entry_text(entry: FunctionEntry) -> str:
    """An entry as text: `f1(x)=x^2`, `x1(t)=cos(t), y1(t)=sin(t)`, `r1(θ)=2` or a scatter
    plot's `s1: x←xs, y←ys`."""
    texts = (entry.expression, entry.expression2)
    if entry.kind in (SCATTER, CUSTOM):
        return f"{entry.name}: x←{texts[0]}, y←{texts[1]}"
    if entry.kind == RELATION:
        return f"{entry.name}(x,y): {texts[0]}"
    if entry.kind == SEQUENCE:
        given = f", initial terms {texts[1]}" if texts[1] else ""
        return f"{entry.name}(n)={texts[0]}{given}"
    if entry.kind == DIFFEQ:
        at = f", ({texts[1]},{entry.expression3})" if texts[1] else ""
        return f"y{entry.name[1:]}'={texts[0]}{at}"
    return ", ".join(
        f"{name}({entry.variable})={text}" for name, text in zip(entry.names, texts, strict=False)
    )


_NUMBERS = itertools.count(1)


class Graphs:
    """A Graphs page's function definitions and view settings."""

    def __init__(
        self,
        session: Session | RemoteSession,
        reserved: tuple[str, ...] = (),
        clipboard: Clipboard | None = None,
    ) -> None:
        self.session = session
        self._angle = session.settings.angle  # the unit its graphs were compiled in
        self._samples = 0  # functions drawn from their values so far (`Sampled.number`)
        self._code_ran = code_runs(session)  # and whether functions in code could run then
        self.number = next(_NUMBERS)  # in the names its replies come back by (`_reply_name`)
        self.loaded_with: dict[str, str] | None = None  # variables when a file's page was loaded
        self.calculating: set[int] = set()  # text objects whose answers the engine is to send
        # The Problem's Graphs pages, this one too: a sequence may use one on another page
        self.pages: Callable[[], list[Graphs]] = lambda: [self]
        self.clipboard = clipboard if clipboard is not None else Clipboard()
        self.window = Window()
        self.show_axes = True
        self.show_end_values = True
        self.label_digits = graph_axis.DEFAULT_DIGITS  # Menu > 9 Settings: Display Digits
        # The entry line shows on a new page, and goes after Enter or Esc so the plot has the
        # room, as on the device; Tab, ctrl+G, Menu > Graph entry/edit or typing bring it back
        # (Simon, 2026-11-30)
        self.entry_shown = True
        self.grid_style = GridStyle.NONE
        self._reserved_names = set(reserved)
        # sliders set Problem variables; a function line's undefined names wait in
        # `slider_offer` (its index and the names) for the Create sliders dialog (D16)
        self.sliders: list[graph_sliders.Slider] = []
        self.slider_offer: tuple[int, tuple[str, ...]] | None = None
        # a value set outside its slider's range waits here for the Warning dialog (run 12 AE2)
        self.slider_warning = False
        self.slider_locked = ""  # and a locked variable a slider was asked to change (R14-BN5)
        first = self._next_function_name(reserved)
        self.functions = [self._entry(first)] if int(first[1:]) <= _MAX_FUNCTION_NUMBER else []
        self.active_index = 0
        self._next_name = int(first[1:]) + 1
        self._viewport_width = 1.0
        self._viewport_height = 1.0
        self.tools = graph_tools.ToolState()
        # Analyze Graph results kept on the page, worked out again at each draw (R5-D32)
        self.objects: list[graph_analyze.AnalysisObject] = []
        # Results on graphs that are not functions, by what they were worked out from
        self.worked_out: dict[object, graph_analyze.Result | None] = {}
        self.conics: dict[object, conics.Conic] = {}  # the graphs that are conics, or not
        # Scatter plots' list expressions: the variables' revisions they were asked for at,
        # and their numbers
        # In the browser the Problem's pages share them: whichever page is shown takes the
        # engine's replies.
        self._lists: dict[str, tuple[object, tuple[float | None, ...]]] = (
            session.worked_lists if isinstance(session, RemoteSession) else {}
        )
        # Actions (emulator run 7, R7-B8, R7-B10): each graph's attributes by name, and text
        self.attributes: dict[str, graph_actions.Attributes] = {}
        self.texts: list[graph_actions.TextObject] = []
        # where a curve's label was dragged to, in graph units, by function name
        self.label_places: dict[str, tuple[float, float]] = {}
        # curves whose label is not drawn: its Delete, or the graph's Label item (context menus)
        self.hidden_labels: set[str] = set()
        # the spacing of each axis's ticks, once set (by typing over the first tick's value)
        self.x_scale: float | None = None
        self.y_scale: float | None = None
        self.axis_edit: graph_axis.AxisEdit | None = None  # the axis label picked; not saved
        # the slider that has the keys, by a click on it; not saved
        self.slider_focus: graph_slider_edit.SliderFocus | None = None
        self.table: graph_table.GraphTable | None = None  # the split-screen table, if shown
        self.text_scale = 1.0  # how much larger the view draws a plot's text
        # Where the view drew each curve's label (left, top, width, height), for `graph_pick`
        self.label_boxes: dict[str, tuple[float, float, float, float]] = {}
        # Whether a drag (or the keypad's grab) on a curve rewrites its function: CASSim's
        # Settings, "Drag graphs to change them" (Simon, 2026-12-05); set by the view
        self.drag_curves = True
        # The page's own undo steps (a curve drag, Delete all, deleting a selection: emulator
        # run 8, R8-B3 and R8-B5), as saved page data; not saved with the document
        self._history: list[dict[str, Any]] = []
        self._future: list[dict[str, Any]] = []
        # What Select > Region took (R8-FU-3): ("graph", "f1"), ("text", "0"), ("point", "0")
        self.selected: set[tuple[str, str]] = set()

    @property
    def viewport_size(self) -> tuple[float, float]:
        """The plot's size in pixels when the scene was last built."""
        return self._viewport_width, self._viewport_height

    def _entry(self, name: str) -> FunctionEntry:
        kind = kind_of(name)
        count = {PARAMETRIC: 2, SCATTER: 2, SEQUENCE: 2, CUSTOM: 2, DIFFEQ: 3}.get(kind, 1)
        spans = {
            DIFFEQ: graph_curves.DIFFEQ_SPAN,
            SEQUENCE: graph_curves.SEQUENCE_SPAN,
            CUSTOM: graph_curves.SEQUENCE_SPAN,
        }
        usual = default_span(self.session.settings.angle)
        parts = [EntrySession(self.clipboard, EntryRules(nspire=True)) for _ in range(count)]
        return FunctionEntry(name, parts, kind=kind, span=spans.get(kind, usual))

    def _next_function_name(self, reserved: tuple[str, ...]) -> str:
        numbers = [
            int(match[1])
            for name in (
                *(variable.name for variable in self.session.variables()),
                *reserved,
            )
            if (match := _FUNCTION_RE.fullmatch(name)) is not None
        ]
        return f"f{max(numbers, default=0) + 1}"

    def add_function(self, free: frozenset[str] = frozenset()) -> FunctionEntry:
        """A new empty entry with the next free name; `free`: names just deleted, free though
        the engine may not have said so yet."""
        if self._next_name > _MAX_FUNCTION_NUMBER:
            msg = "all graph function slots are in use"
            raise ValueError(msg)
        name = f"f{self._next_name}"
        while name not in free and (self.session.is_defined(name) or name in self._reserved_names):
            self._next_name += 1
            if self._next_name > _MAX_FUNCTION_NUMBER:
                msg = "all graph function slots are in use"
                raise ValueError(msg)
            name = f"f{self._next_name}"
        entry = self._entry(name)
        self._next_name += 1
        self.functions.append(entry)
        return entry

    def reserve_function_name(self, name: str) -> None:
        self._reserved_names.add(name)

    def add_curve(self, kind: str) -> FunctionEntry:
        """A new empty parametric, polar or scatter entry, numbered by the first number free
        for its kind: x1 and y1 both free, r1, or s1 (not on the page: it defines nothing)."""
        taken = {name for entry in self.functions for name in entry.names} | self._reserved_names
        letters = {
            PARAMETRIC: ("x", "y"),
            POLAR: ("r",),
            RELATION: ("rel",),
            DIFFEQ: ("d",),
            SEQUENCE: ("u",),
            CUSTOM: ("p",),
        }.get(kind, ("s",))
        for number in range(1, _MAX_FUNCTION_NUMBER + 1):
            names = [f"{letter}{number}" for letter in letters]
            if not any(
                name in taken or (kind not in _DEFINE_NOTHING and self.session.is_defined(name))
                for name in names
            ):
                entry = self._entry(names[0])
                self.functions.append(entry)
                return entry
        msg = "all graph slots of this kind are in use"
        raise ValueError(msg)

    def open_kind(self, kind: str) -> None:
        """Menu > Graph entry/edit: the entry line shows the first empty entry of that kind, or
        a new one."""
        if kind == FUNCTION:
            self.select_empty_function()
        else:
            index = next(
                (
                    n
                    for n, entry in enumerate(self.functions)
                    if entry.kind == kind and not entry.expression
                ),
                None,
            )
            if index is None:
                try:
                    self.add_curve(kind)
                except ValueError:
                    return
                index = len(self.functions) - 1
            self.functions[index].part = 0
            self.active_index = index
        self.entry_shown = True

    def open_recent_kind(self) -> None:
        """Tab and ctrl+G: an empty entry of the kind last used, so that after a relation comes
        the next relation, not the next fN (Simon, 2026-12-25; R13-AS33, AB6)."""
        if self.functions:
            self.open_kind(self.functions[self.active_index].kind)

    def next_part(self) -> bool:
        """Enter or Tab goes on to an entry's next box: a parametric graph's yN(t), a scatter
        plot's y←, a sequence's initial terms, a differential equation's x₀ and y₀ (Tab:
        emulator-graphs2 results; Enter: to check)."""
        if not self.functions or not self.entry_visible:
            return False
        entry = self.functions[self.active_index]
        if entry.part + 1 >= len(entry.parts):
            return False
        entry.part += 1
        return True

    def perform_entry(self, argument: str) -> bool:
        """The entry line's own actions: `kind:<kind>` (Menu > Graph entry/edit), `part:<index>
        :<line>` (a click on a parametric graph's line) and `span:<index>:<min>,<max>,<step>`
        (the t or θ range dialog) and `template:<relation>` (Menu > Graph entry/edit >
        Equation templates: a relation entry with the form typed in). False for any other
        argument."""
        name, _, rest = argument.partition(":")
        kinds = (FUNCTION, PARAMETRIC, POLAR, SCATTER, RELATION, *graph_curves.KINDS)
        if name == "kind" and rest in kinds:
            self.open_kind(rest)
        elif name == "template":
            self.open_kind(RELATION)
            entry = self.functions[self.active_index]
            editor = entry.editing.editor
            editor.clear()
            editor.root = row_from_text(rest)
            editor.pos = len(editor.root)
        elif name == "part":
            index, _, line = rest.partition(":")
            entry = self.select_function(int(index))
            if 0 <= int(line) < len(entry.parts):
                entry.part = int(line)
        elif name == "span":
            index, _, values = rest.partition(":")
            low, high, step = (float(value) for value in values.split(","))
            if not (low < high and step > 0):
                msg = f"not a range: {values!r}"
                raise ValueError(msg)
            entry = self.select_function(int(index))
            entry.span = (low, high, step)
            if entry.kind == SEQUENCE:
                graph_curves.define_sequences(self)
        elif name == "diffeq":
            index, _, values = rest.partition(":")
            graph_curves.apply_settings(self.select_function(int(index)), values)
        else:
            return False
        return True

    @property
    def entry_visible(self) -> bool:
        """The entry line is on the screen: asked for, or it has an error to show."""
        if self.entry_shown or not self.functions:
            return self.entry_shown
        error = self.functions[self.active_index].error
        return bool(error) and error != PLOTTING

    def edit(self, binding: Binding) -> None:
        if self.functions:
            self.functions[self.active_index].editing.perform(binding)

    def submit_editor(self, index: int) -> None:
        if not 0 <= index < len(self.functions):
            msg = f"no graph function at index {index}"
            raise IndexError(msg)
        self.active_index = index
        entry = self.functions[index]
        for part in entry.parts:
            part.editor.complete_brackets()
        texts = [part.editor.linear() for part in entry.parts]
        if tuple(text.strip() for text in texts) != entry.texts:
            # A function entered is a page step too, so ctrl+Z takes back the latest change:
            # undoing an earlier curve drag took the functions entered after it off the page.
            self.remember(entering=index)
        self.submit(index, *texts, offer=True)

    def submit(self, index: int, expression: str, *more: str, offer: bool = False) -> None:
        """Enter an entry: a function's expression, or what is in each of another graph's boxes.
        `offer`: the user pressed Enter, so a name that is not defined offers Create sliders
        (D16). Every other path (OK on that dialog, a document opened, an undo step, a drag)
        compiles the line as it is: a function with an undefined name is then not drawn, with
        no error, its entry still ticked (emulator run 12, AE3), and a declined offer does not
        come back (review)."""
        if not 0 <= index < len(self.functions):
            msg = f"no graph function at index {index}"
            raise IndexError(msg)
        entry = self.functions[index]
        if entry.kind != FUNCTION:
            self._submit_curve(entry, expression, *more)
            return
        expression = expression.strip()
        editor = entry.editing.editor
        if editor.linear() != expression:
            # Parsed, so a saved fraction or power comes back as its template (decision 0035)
            editor.clear()
            editor.root = row_from_text(expression)
            editor.pos = len(editor.root)
            entry.editing.forget_undo()
        if not expression:
            entry.error = "Enter an expression for the function."
            return
        if _ANS.search(expression):
            # offered by the Catalog and the ans key, but refused on Enter (emulator run 7,
            # R7-B11); the text stays to be edited. CASSim's own wording.
            entry.error = GRAPH_ANS
            return
        if entry.expression != expression:
            self.label_places.pop(entry.name, None)  # where the old curve's label was put
        offered = [
            name
            for name in (
                graph_sliders.slider_names(expression, self.session.is_defined) if offer else ()
            )
            if graph_sliders.find(self, name) is None
        ]
        if offered:
            # a name to make a slider for: the line is taken, drawn after Create sliders
            entry.expression = expression
            entry.latex = label_latex(editor.root, self.session.is_defined)
            entry.error = ""
            entry.compiled = entry.sampled = None
            entry.source = None
            self.slider_offer = (index, tuple(offered))
            self._add_next_function()  # the line stays taken whatever the answer (D16)
            return
        entry.expression = expression
        entry.latex = label_latex(editor.root, self.session.is_defined)
        entry.error = ""
        entry.compiled = entry.sampled = None
        entry.source = None
        if isinstance(self.session, RemoteSession):
            self.session.outbox.append(graph_compile_op(entry.name, graph_definition(expression)))
            entry.error = PLOTTING
        else:
            self._compile_local(self.session, entry)
        self._add_next_function()

    def _add_next_function(self) -> None:
        """A function was entered: an empty line for the next, if none is left."""
        next_name = f"f{self._next_name}"
        if (
            not any(other.kind == FUNCTION and not other.expression for other in self.functions)
            and self._next_name <= _MAX_FUNCTION_NUMBER
            and not self.session.is_defined(next_name)
            and next_name not in self._reserved_names
        ):
            self.add_function()

    def redraw_using(self, variable: str) -> None:
        """A slider's variable changed: compile again every graph whose line names it (a
        function that calls one of the user's is compiled again too, as any line may). The
        lines as entered are compiled, not what is in their editors, and a curve stays drawn
        until its new parts come (review)."""
        for entry in self.functions:
            texts = [text for text in (entry.expression, entry.expression2) if text]
            if (
                not texts
                or entry.kind == SCATTER
                or not (
                    any(graph_sliders.uses(text, variable) for text in texts)
                    or any(_calls_function(text) for text in texts)
                )
            ):
                continue
            self._recompile(entry)

    def follow_angle(self) -> None:
        """The document's angle unit has changed: every graph is compiled again in it, as
        `sin(x)` is another curve, and a default range of t or θ is still one turn."""
        self._follow_code()
        angle = self.session.settings.angle
        if angle is self._angle:
            return
        self._angle = angle
        for entry in self.functions:
            if entry.kind in (PARAMETRIC, POLAR):
                entry.span = _span_in(entry.span, angle)
            if entry.kind != SCATTER and entry.expression:
                self._recompile(entry)

    def _follow_code(self) -> None:
        """Functions in pseudocode and Python have started to run, or stopped: the graphs that
        may use them are compiled again (NFR-SEC-002: none runs as a document is opened)."""
        runs = code_runs(self.session)
        if runs is self._code_ran:
            return
        self._code_ran = runs
        if not has_code(self.session):
            return
        for entry in self.functions:
            texts = [text for text in (entry.expression, *entry.texts) if text]
            if entry.kind != SCATTER and any(_calls_function(text) for text in texts):
                self._recompile(entry)

    def _recompile(self, entry: FunctionEntry) -> None:
        """Compile an entry again as it was entered."""
        if entry.kind != FUNCTION:
            self._recompile_curve(entry)
        elif isinstance(self.session, RemoteSession):
            # the curve stays until the engine's reply replaces it: no flicker
            self.session.outbox.append(
                graph_compile_op(entry.name, graph_definition(entry.expression))
            )
        else:
            entry.error = ""
            self._compile_local(self.session, entry)

    def _reply_name(self, entry: FunctionEntry, name: str) -> str:
        """What an entry's reply comes back as: its name, with the page's number for one that
        defines nothing, as another page of the Problem can have a `d1` or `rel1` too."""
        return f"{name}@{self.number}" if entry.kind in _BY_PAGE else name

    def _recompile_curve(self, entry: FunctionEntry) -> None:
        """A parametric, polar or relation graph compiled again as it was entered, its lines'
        editors left as they are. In the browser its parts stay drawn till the replies."""
        if entry.kind == CUSTOM:
            return  # its sequences' terms are read each time it is drawn
        texts = list(entry.texts)
        if entry.kind in graph_curves.KINDS:
            if entry.error and entry.relation is None and entry.error != PLOTTING:
                return
            texts = [graph_curves.compiled_as(entry)[0]]
        if not all(texts) or len(entry.traced) != len(texts):
            return  # never entered whole: nothing drawn to follow the slider
        if entry.kind == RELATION:
            found = split_relation(texts[0])
            if found is None:
                return
            texts = [found[0]]
        if isinstance(self.session, RemoteSession):
            error = entry.error
            self._compile_curve(entry, texts)
            entry.error = PLOTTING if error else ""  # a past error shows till the reply
            return
        entry.error = ""
        if not self._compile_curve(entry, texts):
            entry.traced = [None] * len(entry.traced)  # not drawn as it was: the error shows
            entry.relation = None

    def _submit_curve(self, entry: FunctionEntry, *typed: str) -> None:
        """Enter a parametric or polar graph: define xN(t) and yN(t), or rN(θ), and compile
        them. Both of a parametric graph's lines are needed."""
        texts = [text.strip() for text in (*typed, "", "")[: len(entry.parts)]]
        for session, text in zip(entry.parts, texts, strict=True):
            editor = session.editor
            if editor.linear() != text:
                editor.clear()
                editor.root = row_from_text(text)
                editor.pos = len(editor.root)
                session.forget_undo()
        if entry.kind in graph_curves.KINDS:
            self._submit_solved(entry, texts)
            return
        if not all(texts):
            if entry.kind == SCATTER:
                entry.error = "Enter a list for x and for y."
                return
            needed = " and ".join(f"{name}({entry.variable})" for name in entry.names)
            entry.error = f"Enter an expression for {needed}."
            return
        if any(_ANS.search(text) for text in texts):
            entry.error = GRAPH_ANS
            return
        entry.expression = texts[0]
        entry.expression2 = texts[1] if len(texts) > 1 else ""
        entry.error = ""
        entry.latex = curve_latex(entry, self.session.is_defined)
        entry.traced = [None] * len(texts)
        if entry.kind == RELATION:
            found = split_relation(texts[0])
            if found is None:
                entry.error = RELATION_HELP
                return
            entry.relation, entry.symbol = None, found[1]
            texts = [found[0]]
        # a scatter plot's lists are read from the Problem each time it is drawn
        if entry.kind != SCATTER and not self._compile_curve(entry, texts):
            return
        self._add_next_curve(entry)

    def _submit_solved(self, entry: FunctionEntry, texts: list[str]) -> None:
        """Enter a differential equation, a sequence or a custom plot (`graph_curves`)."""
        if any(_ANS.search(text) for text in texts):
            entry.error = GRAPH_ANS
            return
        entry.error = graph_curves.read(self, entry, texts)
        if entry.error:
            return
        entry.expression, entry.expression2, entry.expression3 = (*texts, "")[:3]
        entry.latex = curve_latex(entry, self.session.is_defined)
        entry.relation, entry.traced = None, [None]
        if entry.kind == CUSTOM:
            graph_curves.say_missing(self)
            self._add_next_curve(entry)
        elif self._compile_curve(entry, [graph_curves.compiled_as(entry)[0]]):
            self._add_next_curve(entry)

    def _add_next_curve(self, entry: FunctionEntry) -> None:
        """A curve was entered: an empty one of its kind for the next, if none is left."""
        if not any(other.kind == entry.kind and not other.expression for other in self.functions):
            try:
                self.add_curve(entry.kind)
            except ValueError:
                return

    def _compile_curve(self, entry: FunctionEntry, texts: list[str]) -> bool:
        """Define and compile a parametric or polar graph's parts, here or in the engine.
        False when one will not compile."""
        definitions = [graph_definition(text) for text in texts]
        second = "y" if entry.kind == RELATION else ""
        if entry.kind in graph_curves.KINDS:
            second = graph_curves.compiled_as(entry)[1]
        if isinstance(self.session, RemoteSession):
            for name, definition in zip(entry.names, definitions, strict=True):
                self.session.outbox.append(
                    graph_compile_op(
                        self._reply_name(entry, name), definition, entry.variable, second
                    )
                )
            entry.error = PLOTTING
            return True
        for n, (name, definition) in enumerate(zip(entry.names, definitions, strict=True)):
            reply = compile_graph(self.session, name, definition, entry.variable, second)
            source = reply["source"]
            if source is None:
                entry.error = _compile_error(reply["error"])
                return False
            _take_source(entry, n, source)
        graph_curves.define_sequences(self)
        return True

    def _take_curve_replies(self, entry: FunctionEntry, session: RemoteSession) -> None:
        """The engine's compiled parts of a parametric or polar graph."""
        for n, name in enumerate(entry.names):
            replies = session.graph_inbox.pop(self._reply_name(entry, name), [])
            if not replies or n >= len(entry.traced):
                continue
            reply = replies[-1]
            source = reply["source"]
            if source is None:
                entry.error = _compile_error(reply["error"])
                entry.traced[n] = None
                continue
            _take_source(entry, n, source)
            graph_curves.define_sequences(self)
        if entry.error == PLOTTING and entry.drawn:
            entry.error = ""

    def _start_points(self, entry: FunctionEntry) -> None:
        """A function with no formula (one with a loop) is drawn from its values."""
        self._samples += 1
        entry.sampled = Sampled(self._samples)
        entry.source = None
        entry.error = PLOTTING
        self._follow_points(entry)

    def _follow_points(self, entry: FunctionEntry) -> None:
        """Ask for the values over the window on show, once at a time as it moves."""
        points = entry.sampled
        if points is None or points.asked is not None or points.window == self.window:
            return
        points.asked = self.window
        self._ask_points(entry, points, window=self.window)

    def _ask_points(
        self,
        entry: FunctionEntry,
        points: Sampled,
        *,
        window: Window | None = None,
        at: tuple[float, ...] = (),
    ) -> None:
        op = graph_points_op(entry.name, points.number, window=window, at=at)
        if isinstance(self.session, RemoteSession):
            self.session.outbox.append(op)
        else:
            self._take_points(entry, graph_points(self.session, op))

    def _take_points(self, entry: FunctionEntry, reply: GraphPointsReply) -> None:
        points = entry.sampled
        if points is None or points.number != reply["number"]:
            return  # of the function that had this name before
        values = {x: y for x, y in reply["values"]}
        points.wanted.difference_update(values, reply["missed"])
        if reply["window"] is None:
            points.exact.update(values)
            return
        points.cover(Window(*reply["window"]), values)
        # a window with none is not a function with none: it is still good where it was
        entry.error = "" if points.drawn else reply["error"] or ""
        # a new one each time, so that what was worked out from the last is worked out again
        source = f"values {points.number} {points.window}"
        entry.compiled = None if entry.error else CompiledFunction(source, points)

    def exact(self, entry: FunctionEntry, x: float) -> float:
        """A function's value at x, for a person to read. One drawn from its values may not have
        this one yet: the engine is asked, and until it answers there is none (ValueError)."""
        if entry.compiled is None:  # one drawn from its values, before the first of them
            msg = "not worked out yet"
            raise ValueError(msg)
        points, x_there = entry.sampled, tidy(x)
        if points is not None and x_there not in points.exact:
            if x_there not in points.wanted:
                points.wanted.add(x_there)
                self._ask_points(entry, points, at=(x_there,))
            if x_there not in points.exact:
                msg = "not worked out yet"
                raise ValueError(msg)
        return entry.compiled(x)

    def _compile_local(self, session: Session, entry: FunctionEntry) -> None:
        entry.sampled = None
        reply = compile_graph(session, entry.name, graph_definition(entry.expression))
        self._take_compiled(entry, reply)

    def _take_compiled(self, entry: FunctionEntry, reply: GraphCompileReply) -> None:
        if reply.get("points"):
            self._start_points(entry)
            return
        entry.sampled = None
        entry.source, error = reply["source"], reply["error"]
        entry.error = "" if error in (None, UNDEFINED_NAME) else error  # run 12 AE3
        entry.compiled = (
            None
            if entry.source is None
            else CompiledFunction(entry.source, compile_math_source(entry.source))
        )

    def update(self) -> None:
        self.follow_angle()
        graph_curves.say_missing(self)  # a page with a sequence used here may have gone
        graph_sliders.follow(self)
        if not isinstance(self.session, RemoteSession):
            self.take_functions()
            return
        # a Notes page's Math Box answers are left for it (`REPLY_BASE`), and a text
        # object's for the Graphs page that asked, as two can be on a split page
        inbox = self.session.graph_calc_inbox
        lists = [reply for reply in inbox if SCATTER_REPLIES <= reply["index"] < REPLY_BASE]
        calculated = [reply for reply in inbox if reply["index"] in self.calculating]
        taken = {-1, *(reply["index"] for reply in (*lists, *calculated))}
        inbox[:] = [reply for reply in inbox if reply["index"] not in taken]
        self.calculating -= taken
        self._take_lists(lists)
        graph_sliders.take_numbers(self)
        for reply in calculated:
            graph_actions.place_calculation(self, reply["index"], reply["text"])
        for page in self.pages():
            for entry in page.functions:
                # another page's sequences too: one here may use them
                if entry.kind == SEQUENCE or (page is self and entry.kind != FUNCTION):
                    page._take_curve_replies(entry, self.session)
        self.take_functions()
        graph_tools.start_waiting(self)
        graph_analyze.start_waiting(self)

    def take_functions(self) -> None:
        """The engine's compiled functions, alone: a sheet's function table shows those of
        Graphs pages that are not on the screen."""
        self.follow_angle()
        for entry in self.functions:
            if entry.kind != FUNCTION:
                continue
            if isinstance(self.session, RemoteSession):
                if replies := self.session.graph_inbox.pop(entry.name, []):
                    self._take_compiled(entry, replies[-1])
                for points in self.session.points_inbox.pop(entry.name, []):
                    self._take_points(entry, points)
            self._follow_points(entry)

    def set_window(self, window: Window) -> None:
        self.window = window

    def set_view(self, option: str) -> None:
        if option == "axes":
            self.show_axes = not self.show_axes
        elif option == "end-values":
            if self.show_axes:
                self.show_end_values = not self.show_end_values
        else:
            self.grid_style = GridStyle(option)

    def toggle(self, name: str) -> None:
        entry = next((item for item in self.functions if item.name == name), None)
        if entry is None:
            msg = f"no graph function named {name!r}"
            raise ValueError(msg)
        entry.visible = not entry.visible

    def select_function(self, index: int) -> FunctionEntry:
        if not 0 <= index < len(self.functions):
            raise IndexError(f"no graph function at index {index}")
        self.active_index = index
        return self.functions[index]

    def move_function(self, step: int) -> FunctionEntry:
        """Up or down: to the next line of a parametric graph, else the next entry of the
        same kind."""
        if not self.functions:
            raise ValueError("no graph functions to select")
        entry = self.functions[self.active_index]
        if 0 <= entry.part + step < len(entry.parts):
            entry.part += step
            return entry
        same = [n for n, other in enumerate(self.functions) if other.kind == entry.kind]
        position = same.index(self.active_index) if self.active_index in same else 0
        self.active_index = same[(position + step) % len(same)]
        found = self.functions[self.active_index]
        found.part = 0 if step > 0 else len(found.parts) - 1
        return found

    def select_empty_function(self) -> FunctionEntry:
        functions = [n for n, entry in enumerate(self.functions) if entry.kind == FUNCTION]
        index = next(
            (
                item
                for item in functions
                if not self.functions[item].expression
                and self.functions[item].editing.editor.is_empty
            ),
            functions[-1] if functions else len(self.functions) - 1,
        )
        return self.select_function(index)

    def zoom(self, factor: float) -> None:
        self.gesture(0, 0, factor, self._viewport_width / 2, self._viewport_height / 2)

    def keep_trace_point(self) -> None:
        """Enter during a trace leaves the traced point on the page with its coordinates; it
        stays after Esc and moves with the function (emulator run 6, R6-A3)."""
        state = self.tools
        if state.trace_x is None or not 0 <= state.trace_index < len(self.functions):
            return
        entry = self.functions[state.trace_index]
        if entry.compiled is None:  # not a function: its coordinates stay where they are
            place = graph_tools.trace_place(self, state.trace_index)
            if place is not None:
                _, x, y = place
                shown = (graph_tools.coordinate_text(v, self.label_digits) for v in (x, y))
                self.texts.append(graph_actions.TextObject(x, y, f"({', '.join(shown)})"))
            return
        self.objects.append(graph_analyze.AnalysisObject("point", (entry.name,), (state.trace_x,)))

    def gesture(  # noqa: PLR0913, PLR0917
        self, dx: float, dy: float, factor: float, x: float, y: float, axis: str = ""
    ) -> None:
        """Pan in screen pixels and zoom around a screen-space focal point. With `axis` "x" or
        "y" the zoom changes that axis alone (a drag along it)."""
        values = (dx, dy, factor, x, y)
        if not all(math.isfinite(value) for value in values) or factor <= 0:
            msg = "graph gesture values must be finite and zoom must be positive"
            raise ValueError(msg)
        width, height = self._viewport_width, self._viewport_height
        window = self.window
        x_shift = dx * (window.x_max - window.x_min) / width
        y_shift = dy * (window.y_max - window.y_min) / height
        window = Window(
            window.x_min - x_shift,
            window.x_max - x_shift,
            window.y_min + y_shift,
            window.y_max + y_shift,
        )
        if factor != 1:
            x_anchor = window.x_min + x * (window.x_max - window.x_min) / width
            y_anchor = window.y_max - y * (window.y_max - window.y_min) / height
            x_span = (window.x_max - window.x_min) * (1 if axis == "y" else factor)
            y_span = (window.y_max - window.y_min) * (1 if axis == "x" else factor)
            x_min = x_anchor - x * x_span / width
            y_max = y_anchor + y * y_span / height
            window = Window(x_min, x_min + x_span, y_max - y_span, y_max)
        self.window = window

    def scene(self, width: float, height: float, *, rough: bool = False) -> Scene:
        """The page drawn at `width` by `height`. `rough` samples the curves from a coarse mesh,
        for the redraws while a pinch, drag or resize is still going (a full one follows)."""
        viewport = Viewport(self.window, max(width, 120), max(height, 100))
        self._viewport_width, self._viewport_height = viewport.width, viewport.height
        scales = (self.x_scale, self.y_scale)
        picked = self.axis_edit
        typed = picked.name if picked is not None and picked.editing else ""
        scene = Scene(
            viewport.width,
            viewport.height,
            (
                Layer(
                    "grid",
                    (
                        *_grid_shapes(viewport, self.grid_style, scales),
                        *(
                            graph_axis.axis_shapes(
                                viewport,
                                self.show_end_values,
                                scales,
                                typed,
                                graph_axis.digits(self),
                                text_scale=self.text_scale,
                            )
                            if self.show_axes
                            else ()
                        ),
                    ),
                ),
                Layer(
                    "curves",
                    tuple(
                        shape
                        for entry in self.functions
                        if self.on_plot(entry)
                        for shape in self._curve_shapes(entry, viewport, rough=rough)
                    ),
                ),
                Layer("text", self._text_shapes(viewport)),
                Layer("analysis", graph_analyze.object_shapes(self, viewport)),
                Layer("tool", self.tool_shapes(viewport)),
            ),
        )
        return scene

    def held_label(self, index: int) -> tuple[str, Callable[[float], float] | None] | None:
        """While curve `index` is held and would change: the typeset function its label shows
        live, and the moved curve (the label goes with it), as on the device (R9-G2)."""
        text = graph_drag.held_text(self, index)
        if text is None:
            return None
        latex = label_latex(row_from_text(text), self.session.is_defined)
        return latex, graph_drag.held_function(self, index)

    def tool_shapes(self, viewport: Viewport) -> tuple[Shape, ...]:
        """The scene's top layer: what a tool, a held curve or an axis value being typed shows.
        The view redraws it alone while the mouse moves an Analyze Graph line."""
        return (
            *graph_tools.shapes(self, viewport, self.colour),
            *graph_analyze.tool_shapes(self, viewport, self.colour),
            *graph_drag.grab_shapes(self, viewport, self.colour),
            *graph_axis.edit_shapes(self, viewport),
            *graph_drag.tip_shapes(self, viewport),
        )

    def _curve_shapes(
        self, entry: FunctionEntry, viewport: Viewport, *, rough: bool = False
    ) -> tuple[Shape, ...]:
        """A graph drawn with its attributes: weight, style and discrete points (emulator run 7,
        R7-B8). A hidden graph is grey while Hide/Show is on, and a selected one pale (R8-B5,
        R8-FU-3). Its label is drawn by the view, typeset, in the label style."""
        if entry.kind != FUNCTION:
            return self._other_shapes(entry, viewport, rough=rough)
        compiled = entry.compiled
        if compiled is None:
            return ()
        found = self.attributes.get(entry.name) or graph_actions.Attributes()
        colour = self._shown_colour(entry)
        held = graph_drag.held_index(self)
        if held is not None and self.functions[held] is entry:
            return ()  # held: the curve itself moves, drawn by the tool layer (R9-G2)
        mesh = ROUGH if rough else FINE
        window = viewport.window
        if found.discrete:
            step = found.step or (window.x_max - window.x_min) / (found.points + 1)
            dots = []
            for n in range(1, found.points + 1):
                x = window.x_min + n * step
                try:
                    y = float(compiled(x))
                except ArithmeticError, TypeError, ValueError:
                    continue
                if math.isfinite(y):
                    dots.append(window.to_screen(x, y, viewport.width, viewport.height))
            return (Dots(tuple(dots), colour, 2 + 2 * found.weight),)
        stroke = Stroke(
            colour,
            graph_actions.WEIGHT_PIXELS[found.weight],
            dashed=found.style == 2,  # noqa: PLR2004 (Dashed)
            dotted=found.style == 1,
        )
        return tuple(sample_function(compiled, viewport, stroke=stroke, mesh=mesh))

    def _other_shapes(
        self, entry: FunctionEntry, viewport: Viewport, *, rough: bool = False
    ) -> tuple[Shape, ...]:
        """A scatter plot, a relation, or a parametric or polar graph."""
        if entry.kind == SCATTER:
            return self._scatter_shapes(entry, viewport)
        if entry.kind == RELATION:
            return self._relation_shapes(entry, viewport, rough=rough)
        if entry.kind in graph_curves.KINDS:
            return graph_curves.shapes(self, entry, viewport, self._stroke(entry))
        return self._traced_shapes(entry, viewport)

    def colour(self, name: str) -> str:
        """A graph's colour: its Set conditions' Line color, the one its menu's Color gave it,
        or its number's."""
        if conditional := graph_actions.condition_colour(self, name):
            return conditional
        found = self.attributes.get(name)
        return found.colour if found is not None and found.colour else function_colour(name)

    def shown(self, entry: FunctionEntry) -> bool:
        """Not hidden, by Hide/Show or by its own Show when (R8-FU-3)."""
        return entry.visible and not graph_actions.withheld(self, entry.name)

    def on_plot(self, entry: FunctionEntry) -> bool:
        """Drawn now: a hidden graph is too, in grey, while the tool that hid it is on, so that
        it can be clicked and brought back."""
        if self.shown(entry):
            return True
        tool = self.tools.tool
        if entry.visible:
            return tool is graph_tools.Tool.CONDITIONS
        return tool is graph_tools.Tool.HIDE_SHOW

    def _shown_colour(self, entry: FunctionEntry) -> str:
        """Its colour as drawn: grey when hidden (while Hide/Show or Set conditions is on), pale
        when selected."""
        if not self.shown(entry):
            return "axis"
        return "grid" if ("graph", entry.name) in self.selected else self.colour(entry.name)

    def _stroke(self, entry: FunctionEntry) -> Stroke:
        """How a graph other than a function is drawn: its colour, and its attributes' weight
        and style."""
        found = self.attributes.get(entry.name) or graph_actions.Attributes()
        strict = entry.kind == RELATION and entry.symbol in ("<", ">")
        return Stroke(
            self._shown_colour(entry),
            graph_actions.WEIGHT_PIXELS[found.weight],
            dashed=found.style == 2,  # noqa: PLR2004 (Dashed)
            # the edge of a strict inequality is not in its region (R13-AD1)
            dotted=found.style == 1 or (strict and found.style == 0),
        )

    def curve_point(self, entry: FunctionEntry, t: float) -> tuple[float, float] | None:
        """Where a parametric or polar graph is at t or θ (in the document's angle unit); None
        if undefined."""
        first, second = entry.traced[0], entry.traced[-1]
        if first is None or second is None:
            return None
        try:
            if entry.kind == POLAR:
                radius = float(first(t))
                turn = t * math.pi / self.session.settings.angle.half_turn
                x, y = radius * math.cos(turn), radius * math.sin(turn)
            else:
                x, y = float(first(t)), float(second(t))
        except ArithmeticError, TypeError, ValueError:
            return None
        return (x, y) if math.isfinite(x) and math.isfinite(y) else None

    def radius(self, entry: FunctionEntry, turn: float) -> float | None:
        """A polar graph's r at θ, in the document's angle unit; None if undefined."""
        rule = entry.traced[0]
        try:
            found = math.nan if rule is None else float(rule(turn))
        except ArithmeticError, TypeError, ValueError:
            return None
        return found if math.isfinite(found) else None

    def _relation_shapes(
        self, entry: FunctionEntry, viewport: Viewport, *, rough: bool = False
    ) -> tuple[Shape, ...]:
        """A relation: where g = 0, and an inequality's region shaded in its colour under it
        (emulator-graphs2 D15: translucent, overlaps blend, a bold edge)."""
        relation = entry.relation
        if relation is None:
            return ()
        stroke = self._stroke(entry)
        colour = stroke.colour
        cell = implicit.ROUGH_CELL if rough else implicit.CELL
        holds = _HOLDS.get(entry.symbol)
        fill = graph_actions.condition_colour(self, entry.name, fill=True) or colour
        fills = () if holds is None else implicit.region(relation, viewport, holds, fill, cell=cell)
        drawn = implicit.curve(relation, viewport, stroke, cell=cell)
        if rough or not (stroke.dotted or stroke.dashed):
            return (*fills, *drawn)
        # Dots start again in every piece, and each is shorter than its first dot and gap, so
        # the pieces are put end to end first
        joined = graph_curves.lines(self, entry)
        size = viewport.width, viewport.height
        return (
            *fills,
            *(
                Polyline(tuple(self.window.to_screen(*point, *size) for point in line), stroke)
                for line in joined
            ),
        )

    def _traced_shapes(self, entry: FunctionEntry, viewport: Viewport) -> tuple[Shape, ...]:
        """A parametric or polar graph: its points for t or θ from min to max in its steps.
        θ is in the document's angle unit."""
        first = entry.traced[0] if entry.drawn else None
        if first is None:
            return ()
        stroke = self._stroke(entry)
        second = entry.traced[-1]
        if entry.kind == POLAR or second is None:
            unit = math.pi / self.session.settings.angle.half_turn

            def point(t: float) -> tuple[float, float]:
                radius = float(first(t))
                return radius * math.cos(t * unit), radius * math.sin(t * unit)

        else:

            def point(t: float) -> tuple[float, float]:
                return float(first(t)), float(second(t))

        return tuple(sample_traced(point, viewport, entry.span, stroke))

    def _scatter_shapes(self, entry: FunctionEntry, viewport: Viewport) -> tuple[Shape, ...]:
        """A scatter plot: a dot at each pair of numbers in its two lists, as far as the shorter
        goes; a pair with a void or text item is left out."""
        if not entry.drawn:
            return ()
        found = self.attributes.get(entry.name) or graph_actions.Attributes()
        colour = self._shown_colour(entry)
        window = viewport.window
        dots = tuple(
            window.to_screen(x, y, viewport.width, viewport.height) for x, y in self.pairs(entry)
        )
        return (Dots(dots, colour, 4 + 2 * found.weight),) if dots else ()

    def scatter_points(self) -> list[tuple[float, float]]:
        """Every pair of numbers the shown scatter plots draw, in graph units: what Zoom - Data
        and Zoom - Fit fit."""
        return [
            (x, y)
            for entry in self.functions
            if entry.kind == SCATTER and self.shown(entry) and entry.drawn
            for x, y in self.pairs(entry)
        ]

    def pairs(self, entry: FunctionEntry) -> list[tuple[float, float]]:
        """A scatter plot's points: its two lists' numbers in pairs."""
        ones, twos = self.list_values(entry.expression), self.list_values(entry.expression2)
        return [(x, y) for x, y in zip(ones, twos, strict=False) if x is not None and y is not None]

    def first_dot(self, entry: FunctionEntry) -> tuple[float, float] | None:
        """A sequence's or custom plot's first dot inside the window, where its label goes."""
        window = self.window
        for _, x, y in graph_curves.trace_points(self, entry):
            if window.x_min <= x <= window.x_max and window.y_min <= y <= window.y_max:
                return x, y
        return None

    def sequence_points(self, *kinds: str) -> list[tuple[float, float]]:
        """The shown sequences' and custom plots' points (or those of `kinds`), for Zoom - Fit
        and Zoom - Data."""
        return [
            (x, y)
            for entry in self.functions
            if self.shown(entry) and entry.kind in (kinds or (SEQUENCE, CUSTOM))
            for _, x, y in graph_curves.trace_points(self, entry)
        ]

    def list_values(self, text: str, *, ask: bool = False) -> tuple[float | None, ...]:
        """The numbers of a list typed in a scatter plot's box: a list's name (`xs`), a typed
        list (`{1,2,3}`), or an expression that gives one (`2*xs`), once it is worked out.
        `ask`: always worked out by the engine."""
        text = text.strip()
        if ask or _is_expression(text):
            return self._worked_out(text)
        if text.startswith("{") and text.endswith("}"):
            return as_numbers(parse_items(tuple(_top_level_items(text[1:-1]))))
        key = variable_key(self.session.settings, text)  # `Height` is the Problem's `height`
        row = next((row for row in self.session.variables() if row.name == key), None)
        if row is None or row.items is None or not row.text.startswith("{"):
            return ()
        return as_numbers(parse_items(row.items))

    def _worked_out(self, text: str) -> tuple[float | None, ...]:
        """A list expression's numbers, worked out again when a variable it names has changed.
        In the browser the engine does it: the last ones stay till its reply (`update`)."""
        session = self.session
        names = frozenset(re.findall(r"[^\W\d][\w.]*", text))
        # the settings too: `sin(xs)` in Degree is another list
        key = (session.settings, *((name, session.revision_of(name)) for name in sorted(names)))
        asked, values = self._lists.get(text, (None, ()))
        if asked != key:
            line = f"approx({text})"
            if isinstance(session, RemoteSession):
                # one number for each expression: a scatter plot's reply names it
                numbers = [*dict.fromkeys([*self._lists, text])]
                index = SCATTER_REPLIES + numbers.index(text)
                session.outbox.append(graph_calc_op(index, line, full=True))
            else:
                done = session.preview(line)
                # every digit, whatever Display digits shows
                values = _list_numbers(done.full if done.error is None else None)
            self._lists[text] = (key, values)
        return values

    def _take_lists(self, replies: list[GraphCalcReply]) -> None:
        """The engine's answers to the scatter plots' expressions, and questions for new ones."""
        texts = list(self._lists)
        for reply in replies:
            number = reply["index"] - SCATTER_REPLIES
            if 0 <= number < len(texts):
                key, _ = self._lists[texts[number]]
                self._lists[texts[number]] = (key, _list_numbers(reply["text"]))
        for entry in self.functions:
            if entry.kind == SCATTER and entry.drawn:
                for text in entry.texts:
                    self.list_values(text)  # asks here, before the queue is sent
        graph_actions.ask_conditions(self)

    # ---- the page's own undo steps --------------------------------------------------------

    def remember(self, *, entering: int | None = None) -> None:
        """Keep the graphs and what is on the plot before a change that ctrl+Z takes back.
        `entering`: the function about to be entered, kept as it was before it was typed in."""
        step = self._snapshot()
        if entering is not None:
            name, before = self.functions[entering].name, self.functions[entering].expression
            kept = []
            for saved in step["functions"]:
                if saved["name"] != name:
                    kept.append(saved)
                elif before:  # the old text, not the typed one; a new function is left out
                    # what is in its boxes is the typed text: they show the old one again
                    kept.append({**saved, "nodes": None, "nodes2": None, "nodes3": None})
            step["functions"] = kept
            step["entering"] = name
        self._history.append(step)
        del self._history[:-_PAGE_UNDO_DEPTH]
        self._future.clear()

    def _snapshot(self) -> dict[str, Any]:
        """The page as saved, with every entry's name in order (empty ones too) and the next
        name: an undo step puts back the same entries, so an empty f4 does not come back as f5
        and the next function entered is named as before (Simon, 2026-12-05)."""
        return {
            **dump_graphs(self),
            "entries": [entry.name for entry in self.functions],
            "next_name": self._next_name,
        }

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    @property
    def can_redo(self) -> bool:
        return bool(self._future)

    def undo(self) -> bool:
        """Take back the page's last own change; False when there is none."""
        return self._step(self._history, self._future)

    def redo(self) -> bool:
        return self._step(self._future, self._history)

    def take_back(self) -> None:
        """Undo the last step and forget it, as if it had not happened (Esc on a held thing)."""
        if self._step(self._history, self._future):
            self._future.pop()

    def _step(self, source: list[dict[str, Any]], target: list[dict[str, Any]]) -> bool:
        if not source:
            return False
        target.append(self._snapshot())
        data = source.pop()
        self.selected.clear()
        kept = data.get("functions")
        if isinstance(kept, list):
            # a function the step takes away is deleted from the Problem too: a redo of
            # Delete all deletes them again, as Delete all did (review)
            staying = {
                saved.get("name")
                for saved in kept
                if isinstance(saved, dict) and str(saved.get("expression") or "").strip()
            }
            self._delete_functions(
                [
                    name
                    for entry in self.functions
                    if entry.expression and entry.name not in staying
                    for name in entry.defined
                ]
            )
        _restore_functions(self, data.get("functions"))
        self._restore_entries(data)
        _load_objects(self, data)
        self.active_index = min(self.active_index, len(self.functions) - 1)
        entered = data.get("entering")
        names = [entry.name for entry in self.functions]
        if entered in names:  # a function's entry taken back: the line shows it as it was
            self.active_index = names.index(entered)
            self.entry_shown = True
        return True

    def _restore_entries(self, data: dict[str, Any]) -> None:
        """The entries an undo step kept, in order, with their names: the functions just put
        back, and empty entries for the rest (not the next free name, which skipped ahead)."""
        names, next_name = data.get("entries"), data.get("next_name")
        if not isinstance(names, list) or not names:
            return
        restored = {entry.name: entry for entry in self.functions}
        self.functions = [
            restored.get(name) or self._entry(name)
            for name in names
            if isinstance(name, str) and is_entry_name(name)
        ]
        if isinstance(next_name, int) and not isinstance(next_name, bool):
            self._next_name = next_name
        if not self.functions:
            self._new_empty_entry()

    def delete_all(self) -> None:
        """Actions > Delete all, once confirmed (R8-B5): every graph, its label and everything
        put on the plot go; the window and the axes stay. The functions are deleted from the
        Problem too, so the next one entered is f1 again (R9-B4: the var list shows `<none>`);
        ctrl+Z defines them again."""
        self.remember()
        names = [name for entry in self.functions if entry.expression for name in entry.defined]
        self._delete_functions(names)
        self._next_name = 1
        self.functions = []
        self.attributes.clear()
        self.label_places.clear()
        self.hidden_labels.clear()
        self.texts.clear()
        self.objects.clear()
        self.selected.clear()
        self.tools.tool = self.tools.waiting = None
        self._new_empty_entry(frozenset(names))
        graph_curves.define_sequences(self)  # another page's may have used one of them

    def delete_selected(self) -> bool:
        """The keypad's del with a Region selection (R8-FU-3): the selected graphs with their
        labels, texts and kept points go. False when nothing was selected."""
        if not self.selected:
            return False
        self.remember()
        names = {which for kind, which in self.selected if kind == "graph"}
        # a curve's label selected alone: del takes only the label (R9-B5)
        self.hidden_labels |= {which for kind, which in self.selected if kind == "label"}
        texts = {int(which) for kind, which in self.selected if kind == "text"}
        points = {int(which) for kind, which in self.selected if kind == "point"}
        self.functions = [entry for entry in self.functions if entry.name not in names]
        for name in names:
            self.attributes.pop(name, None)
            self.label_places.pop(name, None)
            self.hidden_labels.discard(name)
        self.texts = [item for n, item in enumerate(self.texts) if n not in texts]
        self.objects = [
            item
            for n, item in enumerate(self.objects)
            if n not in points and not names & set(item.names)
        ]
        self.selected.clear()
        if self.tools.tool is graph_tools.Tool.REGION:
            self.tools.tool = None  # del ends Select > Region (R9-B5)
        if not any(not entry.expression for entry in self.functions):
            self._new_empty_entry()
        self.active_index = min(self.active_index, len(self.functions) - 1)
        graph_curves.define_sequences(self)
        return True

    def _delete_functions(self, names: list[str]) -> None:
        """Delete functions from the Problem (R9-B4), here or in the engine."""
        if not names:
            return
        command = f"DelVar {','.join(names)}"
        if isinstance(self.session, RemoteSession):
            # answered as a Calculate with no text to put it by (`place_calculation`)
            self.session.outbox.append(graph_calc_op(-1, command))
        else:
            self.session.eval(command)
        self._reserved_names -= set(names)

    def _new_empty_entry(self, free: frozenset[str] = frozenset()) -> None:
        """An empty entry row with the next free name, at the end."""
        try:
            self.add_function(free)
        except ValueError:
            return
        self.active_index = len(self.functions) - 1

    def _text_shapes(self, viewport: Viewport) -> tuple[Shape, ...]:
        window = viewport.window
        texts = tuple(
            Label(*window.to_screen(item.x, item.y, viewport.width, viewport.height), item.text, 13)
            for item in self.texts
        )
        return (*texts, *self._selection_shapes())

    def _selection_shapes(self) -> tuple[Shape, ...]:
        """A box round each selected text, curve label or point's label (a selected curve is
        drawn pale instead): R8-B5, R9-B5, R9-G1."""
        from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

        boxes: list[Shape] = []
        drawn = {(kind, which): box for kind, which, box, _ in graph_pick.boxes(self)}
        for kind, which in self.selected:
            box = drawn.get((graph_pick.POINT_LABEL if kind == "point" else kind, which))
            if box is not None and kind != "graph":
                boxes.append(Box(*box, Stroke("grid", 2)))
        return tuple(boxes)


def _compile_error(error: str | None) -> str:
    """What a graph that did not compile shows: its error, or nothing for a name with no
    value (emulator run 12, AE3: `a·x+b` with b undefined is silently not drawn)."""
    if error == UNDEFINED_NAME:
        return ""
    return error or "Graph function must be real-valued."


RELATION_HELP = (
    "Enter a relation in x and y with one of = < ≤ > ≥, such as x^2+y^2=9 or y<x+1; a"
    " condition can follow | or and."
)  # CASSim's wording; the device's message is longer (emulator-graphs2 D15)
# Where a relation's region is, by its symbol, from g = left - right
_HOLDS: dict[str, Callable[[float], bool]] = {
    "<": lambda g: g < 0,
    "≤": lambda g: g <= 0,
    ">": lambda g: g > 0,
    "≥": lambda g: g >= 0,
}


def split_relation(text: str) -> tuple[str, str] | None:
    """A relation typed on the entry line as g = left - right and its symbol: `x^2+y^2=9` is
    `(x^2+y^2)-(9)` and `=`. A condition after a top-level `|` or ` and ` restricts it, as a
    `|` restricts a function: `y=sin(x) and -2π<x≤2π`. None when there is no symbol, or more
    than one before the condition."""
    text = text.strip()
    depth = 0
    cut = len(text)
    for index, character in enumerate(text):
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif depth == 0 and (character == "|" or text.startswith(" and ", index)):
            cut = index
            break
    main, condition = text[:cut], text[cut:].removeprefix("|").removeprefix(" and ").strip()
    found: list[tuple[int, str, str]] = []
    depth = 0
    index = 0
    while index < len(main):
        character = main[index]
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif depth == 0:
            match = next(
                (
                    (typed, symbol)
                    for typed, symbol in _RELATION_SYMBOLS
                    if main.startswith(typed, index)
                ),
                None,
            )
            if match is not None:
                found.append((index, *match))
                index += len(match[0])
                continue
        index += 1
    if len(found) != 1:
        return None
    at, typed, symbol = found[0]
    left, right = main[:at].strip(), main[at + len(typed) :].strip()
    if not left or not right:
        return None
    difference = f"({left})-({right})"
    return (f"{difference}|{condition}" if condition else difference), symbol


def _calls_function(text: str) -> bool:
    """Whether a line calls a function that is not built in (fN, xN, rN or a user's own):
    such a function may use a slider's variable; `cos(` does not."""
    return any(not is_builtin(name.casefold()) for name in _CALLED.findall(text))


_CALLED = re.compile(r"([^\W\d]\w*)\(")


def _take_source(entry: FunctionEntry, n: int, source: str) -> None:
    """A compiled part: a relation's g(x, y), or a parametric or polar graph's part."""
    if entry.kind == RELATION:
        entry.relation = compile_relation_source(source)
    elif entry.kind in graph_curves.KINDS:
        second = graph_curves.compiled_as(entry)[1]
        entry.relation = compile_many_source(source, 2 + second.count(","))
    else:
        entry.traced[n] = CompiledFunction(source, compile_math_source(source))


def _is_expression(text: str) -> bool:
    """Whether a scatter plot's box holds neither a name nor one typed list of plain items."""
    if re.fullmatch(r"[^\W\d][\w.]*", text) or not text:
        return False
    return not re.fullmatch(r"\{[^{}]*\}", text)


def _list_numbers(text: str | None) -> tuple[float | None, ...]:
    if text is None or not (text.startswith("{") and text.endswith("}")):
        return ()
    text = text.replace("@E", "ᴇ")  # as Results as keyboard text writes it
    return as_numbers(parse_items(tuple(_top_level_items(text[1:-1]))))


def _top_level_items(text: str) -> list[str]:
    """`1,2,(3,4)` split at its top-level commas: `1`, `2`, `(3,4)`."""
    items, depth, start = [], 0, 0
    for index, character in enumerate(text):
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
        elif character == "," and depth == 0:
            items.append(text[start:index])
            start = index + 1
    items.append(text[start:])
    return [item for item in items if item.strip()]


def _grid_shapes(
    viewport: Viewport, style: GridStyle, scales: tuple[float | None, float | None] = (None, None)
) -> list[Shape]:
    if style is GridStyle.NONE:
        return []
    window, width, height = viewport.window, viewport.width, viewport.height
    xs = [
        window.to_screen(value, 0, width, height)[0]
        for value in graph_axis.ticks(scales[0], window.x_min, window.x_max)
    ]
    ys = [
        window.to_screen(0, value, width, height)[1]
        for value in graph_axis.ticks(scales[1], window.y_min, window.y_max)
    ]
    if style is GridStyle.DOT:
        return [Dots(tuple((x, y) for x in xs for y in ys), "grid", 2)]
    points = [(point) for x in xs for point in ((x, 0), (x, height))]
    points.extend(point for y in ys for point in ((0, y), (width, y)))
    return [Segments(tuple(points), Stroke("grid", 0.6))]


def new_graphs(problem: Problem) -> Graphs:
    reserved = tuple(
        entry.name
        for page in problem.apps
        if (graphs := graphs_of(page)) is not None
        for entry in graphs.functions
        if entry.expression
        for name in entry.defined
    )
    made = Graphs(problem.session, reserved, problem.clipboard)

    def pages() -> list[Graphs]:
        found = [made]
        for page in problem.apps:
            each = graphs_of(page)
            if each is not None and each is not made:
                found.append(each)
        return found

    made.pages = pages
    return made


def span_wizard(graphs: Graphs) -> Wizard:
    """The t or θ range of the parametric or polar graph on the entry line: min, max, step."""
    index = graphs.active_index
    entry = graphs.functions[index]
    if entry.kind == DIFFEQ:
        return graph_curves.settings_wizard(graphs)
    variable = entry.variable
    fields = tuple(
        Field(which, f"{variable}{which}", window_text(value))
        for which, value in zip(SPAN_FIELDS, entry.span, strict=True)
    )

    def problems(values: Mapping[str, str]) -> list[str]:
        found = []
        for which in SPAN_FIELDS:
            try:
                parse_window_value(values.get(which, ""))
            except ValueError:
                found.append(f"{variable}{which}: enter a number")
        if found:
            return found
        low, high, step = (parse_window_value(values[which]) for which in SPAN_FIELDS)
        if not low < high:
            found.append(f"{variable}min must be less than {variable}max")
        if not step > 0:
            found.append(f"{variable}step must be more than 0")
        if variable == "n" and any(value != int(value) for value in (low, high, step)):
            found.append("n takes whole numbers only")
        return found

    def steps(values: Mapping[str, str]) -> list[Binding]:
        numbers = ",".join(repr(parse_window_value(values[which])) for which in SPAN_FIELDS)
        return [Binding("graphs", f"span:{index}:{numbers}")]

    return Wizard(f"{variable} range", fields, steps=steps, check=problems, variables=False)


def dump_graphs(graphs: Graphs) -> dict[str, Any]:
    from cassim.devices.nspire.pages import dump_nodes  # noqa: PLC0415

    return {
        "window": [
            graphs.window.x_min,
            graphs.window.x_max,
            graphs.window.y_min,
            graphs.window.y_max,
        ],
        "show_axes": graphs.show_axes,
        "show_end_values": graphs.show_end_values,
        "label_digits": graphs.label_digits,
        "entry_shown": graphs.entry_shown,
        "grid_style": graphs.grid_style.value,
        "scales": [graphs.x_scale, graphs.y_scale],
        "objects": [item.dump() for item in graphs.objects],
        "attributes": {name: found.dump() for name, found in graphs.attributes.items()},
        "texts": [item.dump() for item in graphs.texts],
        "sliders": graph_sliders.dump(graphs),
        "label_places": {name: list(place) for name, place in graphs.label_places.items()},
        "hidden_labels": sorted(graphs.hidden_labels),
        "table": None if graphs.table is None else graphs.table.dump(),
        "active": graphs.active_index,
        "functions": [
            {
                "name": item.name,
                "expression": item.expression,
                "visible": item.visible,
                "nodes": dump_nodes(item.parts[0].editor.root),
                **_curve_fields(item),
            }
            for item in graphs.functions
            if item.expression or any(not part.editor.is_empty for part in item.parts)
        ],
    }


def _curve_fields(entry: FunctionEntry) -> dict[str, Any]:
    """What a parametric or polar entry saves besides a function's: its range, and a
    parametric graph's yN(t)."""
    from cassim.devices.nspire.pages import dump_nodes  # noqa: PLC0415

    if entry.kind == FUNCTION:
        return {}
    found: dict[str, Any] = {"span": list(entry.span)} if entry.has_span else {}
    if len(entry.parts) > 1:
        found["expression2"] = entry.expression2
        found["nodes2"] = dump_nodes(entry.parts[1].editor.root)
    if entry.kind == DIFFEQ:
        found["expression3"] = entry.expression3
        found["nodes3"] = dump_nodes(entry.parts[2].editor.root)
        found["solving"] = graph_curves.dump_method(entry.solving)
    return found


def _saved_span(saved: object) -> tuple[float, float, float] | None:
    """A saved t or θ range: three finite numbers, min below max, a step above 0."""
    if not isinstance(saved, list) or len(saved) != len(SPAN_FIELDS):
        return None
    if not all(isinstance(v, int | float) and not isinstance(v, bool) for v in saved):
        return None
    low, high, step = (float(value) for value in saved)
    if not all(math.isfinite(v) for v in (low, high, step)) or not (low < high and step > 0):
        return None
    return low, high, step


def _load_objects(graphs: Graphs, data: dict[str, Any]) -> None:
    objects = data.get("objects")
    if isinstance(objects, list):
        loaded = (graph_analyze.AnalysisObject.load(item) for item in objects)
        graphs.objects = [item for item in loaded if item is not None]
    attributes = data.get("attributes")
    if isinstance(attributes, dict):
        graphs.attributes = {
            str(name): graph_actions.Attributes.load(found) for name, found in attributes.items()
        }
    texts = data.get("texts")
    if isinstance(texts, list):
        kept = (graph_actions.TextObject.load(item) for item in texts)
        graphs.texts = [item for item in kept if item is not None]
    places = data.get("label_places")
    if isinstance(places, dict):
        graphs.label_places = {
            str(name): (float(place[0]), float(place[1]))
            for name, place in places.items()
            if _is_place(place)
        }
    hidden = data.get("hidden_labels")
    graphs.hidden_labels = (
        {name for name in hidden if isinstance(name, str)} if isinstance(hidden, list) else set()
    )


def _is_place(place: object) -> bool:
    """Two finite numbers, as a saved label place is."""
    pair = 2
    return (
        isinstance(place, list)
        and len(place) == pair
        and all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in place
        )
    )


def _load_active(graphs: Graphs, data: dict[str, Any]) -> None:
    active = data.get("active")
    if (
        isinstance(active, int)
        and not isinstance(active, bool)
        and 0 <= active < len(graphs.functions)
    ):
        graphs.active_index = active


def _saved_scales(saved: object) -> tuple[float | None, float | None]:
    """The tick spacings a document kept: a positive number, or None for automatic."""

    def one(value: object) -> float | None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        return float(value) if math.isfinite(value) and value > 0 else None

    if not isinstance(saved, list) or len(saved) != 2:  # noqa: PLR2004
        return None, None
    return one(saved[0]), one(saved[1])


def _saved_digits(saved: object) -> str:
    """The page's Display digits as saved; Float 3 when absent (before 2026-12-02) or unknown."""
    return (
        saved
        if isinstance(saved, str) and saved in graph_axis.DIGITS
        else graph_axis.DEFAULT_DIGITS
    )


def _restore_functions(graphs: Graphs, entries: object, *, loading: bool = False) -> None:
    """Put back the function entries saved as `dump_graphs` keeps them: from a document, or
    for an undo step (then an empty list leaves one empty entry)."""

    if not isinstance(entries, list):
        return
    saved_entries: list[tuple[str, str, dict[str, Any]]] = []
    for saved in entries:
        if not isinstance(saved, dict):
            continue
        name, expression = saved.get("name"), saved.get("expression")
        if not isinstance(name, str) or not is_entry_name(name):
            continue
        if not isinstance(expression, str):
            continue
        saved_entries.append((name, expression, saved))
    if saved_entries:
        graphs.functions = [graphs._entry(name) for name, _, _ in saved_entries]
        numbers = [int(name[1:]) for name, _, _ in saved_entries if kind_of(name) == FUNCTION]
        graphs._next_name = max(graphs._next_name, max(numbers, default=0) + 1)
    elif not loading:
        graphs.functions = []
        graphs._new_empty_entry()
    for index, (_, expression, saved) in enumerate(saved_entries):
        _restore_entry(graphs, index, expression, saved)
    if saved_entries and not any(entry.kind == FUNCTION for entry in graphs.functions):
        graphs._next_name = 1  # the first free fN, as on a new page
        graphs._new_empty_entry()  # a page of parametric or polar graphs: f1 is still there


def _restore_entry(graphs: Graphs, index: int, expression: str, saved: dict[str, Any]) -> None:
    """Put back one saved entry: what it was entered as, and what was typed in its lines."""
    from cassim.devices.nspire.pages import load_nodes  # noqa: PLC0415

    entry = graphs.functions[index]
    for each in entry.defined:
        graphs.reserve_function_name(each)
    entry.visible = saved.get("visible") is not False
    entry.span = _saved_span(saved.get("span")) or entry.span
    if entry.kind in (PARAMETRIC, POLAR):  # its default may have been kept in another unit
        entry.span = _span_in(entry.span, graphs.session.settings.angle)
    if entry.variable == "n" and any(value != int(value) for value in entry.span):
        entry.span = graph_curves.SEQUENCE_SPAN
    entry.solving = graph_curves.load_method(saved.get("solving"))
    more = [saved.get(key) for key in ("expression2", "expression3")]
    second, third = (text if isinstance(text, str) else "" for text in more)
    if expression.strip() or second.strip():
        graphs.submit(index, expression, second, third)
    for part, key in zip(entry.parts, ("nodes", "nodes2", "nodes3"), strict=False):
        nodes = saved.get(key)
        if isinstance(nodes, str | list):
            editor = part.editor
            editor.clear()
            editor.root = load_nodes(nodes)
            editor.pos = len(editor.root)
            part.forget_undo()


def load_graphs(
    page_type: PageType, problem: Problem, data: dict[str, Any]
) -> Generator[Any, None, Graphs]:
    graphs = new_graphs(problem)
    graphs.show_axes = data.get("show_axes") is not False
    graphs.show_end_values = data.get("show_end_values") is not False
    graphs.label_digits = _saved_digits(data.get("label_digits"))
    graphs.entry_shown = data.get("entry_shown") is not False
    graphs.x_scale, graphs.y_scale = _saved_scales(data.get("scales"))
    grid_style = data.get("grid_style")
    if isinstance(grid_style, str) and grid_style in {style.value for style in GridStyle}:
        graphs.grid_style = GridStyle(grid_style)
    window = data.get("window")
    if (
        isinstance(window, list)
        and len(window) == _WINDOW_FIELDS
        and all(isinstance(value, int | float) and not isinstance(value, bool) for value in window)
    ):
        bounds = tuple(float(value) for value in window)
        if (
            all(math.isfinite(value) for value in bounds)
            and bounds[0] < bounds[1]
            and bounds[2] < bounds[3]
        ):
            graphs.window = Window(*bounds)
    graph_sliders.load(graphs, data.get("sliders"))  # their values first: graphs use them
    _restore_functions(graphs, data.get("functions"), loading=True)
    _load_objects(graphs, data)
    _load_active(graphs, data)
    graphs.table = graph_table.GraphTable.load(data.get("table"))
    graphs.loaded_with = _variables(graphs.session)
    yield from ()
    return graphs


def _variables(session: Session | RemoteSession) -> dict[str, str]:
    return {row.name: row.text for row in session.variables()}


def after_graphs(graphs: Graphs) -> None:
    """A document's other pages are loaded: the variables they set are in the graphs, and the
    sliders show them. The page was loaded first, for `f1(3)` on a Calculator page."""
    now = _variables(graphs.session)
    if graphs.loaded_with is None or now == graphs.loaded_with:
        return
    graphs.loaded_with = now
    graph_sliders.take_values(graphs)
    for entry in graphs.functions:
        if entry.kind != SCATTER and entry.expression:
            graphs._recompile(entry)


def graphs_of(page: Page | None) -> Graphs | None:
    return page.model if page is not None and isinstance(page.model, Graphs) else None
