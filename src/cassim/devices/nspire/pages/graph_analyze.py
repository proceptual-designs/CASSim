"""Analyze Graph on the Graphs page (FR-GRAPH-003), without Flet.

An item asks `graph?` when it needs one graph and the page has several (graphs2 D14), then
`lower bound?` and `upper bound?` with a dotted vertical line at the pointer (dy/dx asks
`position?`). A bound is set by a tap, by Enter at the pointer (Left and Right move it) or by a
typed number and Enter (R5-D33). By the keys `graph?` is answered as on the device: Up and Down
choose, Enter takes. A click takes one answer, as on the device (emulator check 6, run 9, R9-G6,
R9-G8, R9-J4): the graph (one graph a click, even where two cross), then the lower bound, then
the upper: three clicks for a Zero, four for an Intersection. While `graph?` is asked there is
no dotted line; the graph under the pointer is drawn thick with the tag "graph f2" beside the
pointer, and the prompt stays `graph?` (R9-G7). After the first bound the region to the pointer
is shaded. A typed bound shows in a small box at the pointer beside the dotted line, not in the
prompt (run 10, R10-A3). After an Error and after every result the tool ends, whether the
bounds were typed or clicked (R9-J1, R9-FU-J7, T18; run 10, R10-N1, R10-N2).

The result stays on the page as an object that keeps only its graphs' names and its bounds, so
it is worked out again from the function each time the page is drawn: a marked point moves
when the function is redefined, and an integral's shading and value follow it (R5-D32,
R5-D33).

Analyze conics (menu 9, its items in run 13's order, AS10) asks only `graph?`, on a relation or
a function whose graph is a conic. Each answer is an object of its own: a point with its
coordinates, a dashed line with its equation, a latus rectum's chord, or a value such as
`e=4/5`, exact where the equation is (run 14, BS1 to BS5; what differs on purpose is in
`docs/design/deliberate-differences.md`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields, is_dataclass
from typing import TYPE_CHECKING, Any

from cassim.core import ast
from cassim.core.dialect import default_dialect
from cassim.core.errors import TISyntaxError
from cassim.core.settings import Calc
from cassim.device.menu import MenuItem
from cassim.devices.nspire.pages import graph_tools
from cassim.devices.nspire.pages.graph_tools import Tool, coordinate_text, plotted, to_graph
from cassim.graph import conics, curves
from cassim.graph.analysis import (
    bounded_area,
    derivative,
    find_inflection,
    find_intersection,
    find_maximum,
    find_minimum,
    integral,
    middle_zero,
)
from cassim.graph.sampling import sample_function
from cassim.graph.scene import Align, Box, Dots, Fill, Label, Polyline, Segments, Shape, Stroke
from cassim.graph.zoom import parse_window_value

if TYPE_CHECKING:
    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs
    from cassim.graph.sampling import Viewport

type Function = Callable[[float], float]

# Menu > 6 Analyze Graph (graphs4 D1): argument, label, graphs used, bounds asked
ITEMS: tuple[tuple[str, str, int, int], ...] = (
    ("zero", "Zero", 1, 2),
    ("minimum", "Minimum", 1, 2),
    ("maximum", "Maximum", 1, 2),
    ("intersection", "Intersection", 2, 2),
    ("inflection", "Inflection", 1, 2),
    ("dydx", "dy/dx", 1, 1),
    ("integral", "Integral", 1, 2),
    ("bounded", "Bounded Area", 2, 2),
)
# Menu > 6 > 9 Analyze Conics (run 13, AS10): argument, label, the feature it asks for
FREE = "free"  # a point on no graph
CONIC_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("conic_center", "Center", conics.CENTER),
    ("conic_vertices", "Vertices", conics.VERTEX),
    ("conic_foci", "Foci", conics.FOCUS),
    ("conic_axes", "Axes of symmetry", conics.SYMMETRY),
    ("conic_directrix", "Directrix", conics.DIRECTRIX),
    ("conic_asymptotes", "Asymptotes", conics.ASYMPTOTES),
    ("conic_radius", "Radius", conics.RADIUS),
    ("conic_eccentricity", "Eccentricity", conics.ECCENTRICITY),
    ("conic_latus", "Latus rectum", conics.LATUS),
)
_FEATURE = {name: feature for name, _, feature in CONIC_ITEMS}
_SPEC = {name: (label, graphs, bounds) for name, label, graphs, bounds in ITEMS}
_SPEC |= {name: (label, 1, 0) for name, label, _ in CONIC_ITEMS}
# A point Enter leaves during a trace (R6-A3): kept like the results, not on the menu
_SPEC["point"] = ("Point", 1, 1)
_SPEC[FREE] = ("Point", 0, 2)  # on no graph, its bounds its x and y: Redefine onto empty space
# The items for functions alone: the others work on parametric, polar and relation graphs too
_FUNCTIONS_ONLY = frozenset(("inflection", "integral", "bounded", "point"))
_POINTER_STEPS = 160  # 2 handheld px a press, as the zoom pointer (R6-A6)
_SHADE_POINTS = 80
_KEPT_RESULTS = 50
_MIN_FILL_POINTS = 2
_MOST_PARTS = 4  # an ellipse's vertices
_EDGE = 1e-6  # a turning point this close to a bound (as a share of the span) is the bound
_LABEL_ALONG = 0.8  # how far along a line in the window its label is
_TINY = 1e-8  # a found coordinate this small is shown as 0, as the device does
_TYPED = frozenset("0123456789.-−")


@dataclass(frozen=True)
class AnalysisObject:
    """A kept result: which item, on which graphs (by name), between which bounds."""

    kind: str
    names: tuple[str, ...]
    bounds: tuple[float, ...]
    # where a point's label is, in pixels from the point (documents saved before run 9)
    label: tuple[float, float] | None = None
    # where a point's label was dragged to, in graph units: it stays there when the point
    # moves because its function changed, and goes with the point when the point is dragged
    # (run 9, R9-J1, R9-J2)
    place: tuple[float, float] | None = None
    part: int = 0  # which of a conic's answers: its first vertex, its second...

    def dump(self) -> dict[str, Any]:
        data = {"kind": self.kind, "names": list(self.names), "bounds": list(self.bounds)}
        if self.label is not None:
            data["label"] = list(self.label)
        if self.place is not None:
            data["place"] = list(self.place)
        if self.part:
            data["part"] = self.part
        return data

    @classmethod
    def load(cls, data: object) -> AnalysisObject | None:
        if not isinstance(data, dict):
            return None
        kind, names, bounds = data.get("kind"), data.get("names"), data.get("bounds")
        if kind not in _SPEC or not isinstance(names, list) or not isinstance(bounds, list):
            return None
        _, graphs, count = _SPEC[kind]
        if len(names) != graphs or not all(isinstance(name, str) for name in names):
            return None
        most = 2 if kind == "dydx" else count  # and y, on a graph with several at one x
        if not count <= len(bounds) <= most or not all(
            isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
            for value in bounds
        ):
            return None
        return cls(
            kind,
            tuple(names),
            tuple(float(value) for value in bounds),
            _pair(data.get("label")),
            _pair(data.get("place")),
            part if isinstance(part := data.get("part"), int) and 0 <= part < _MOST_PARTS else 0,
        )


def _pair(saved: object) -> tuple[float, float] | None:
    """Two finite numbers, as saved, or None."""
    if (
        isinstance(saved, list)
        and len(saved) == 2  # noqa: PLR2004
        and all(
            isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
            for value in saved
        )
    ):
        return float(saved[0]), float(saved[1])
    return None


@dataclass(frozen=True)
class Result:
    point: tuple[float, float] | None = None  # a marked point
    value: float | None = None  # an integral, an area or a slope
    name: str = "dy/dx"  # what the value at a point is
    line: conics.Line | None = None  # a conic's line, `point` being where its label goes
    chord: tuple[conics.Point, conics.Point] | None = None  # a conic's latus rectum
    centre: conics.Point | None = None  # of a conic whose numbers are written exactly
    pointed: tuple[bool, bool] = (False, False)  # a centre's x, y: a whole one is written `-2.`
    beside: tuple[float, float] | None = None  # where the label goes, if not at `point`


NEEDS_TWO = "Needs two graphs on the page"
FUNCTIONS_ONLY = "Works on functions only"
NEEDS_FORMULA = "Needs a formula. This function has only values: use Trace or a table."
NEEDS_CONIC = "Needs a conic, such as x²+y²=4"


def as_conic(graphs: Graphs, entry: FunctionEntry) -> conics.Conic | None:
    """The conic an entry draws: a relation such as x²+y²=4 (an inequality's edge too), or a
    function such as x². None for any other graph."""
    relation, function = entry.relation, entry.compiled
    if entry.kind == "relation" and relation is not None:
        equation = relation
    elif function is not None:

        def equation(x: float, y: float) -> float:
            return y - function(x)
    else:
        return None
    key = ("conic", relation, function)
    if key not in graphs.conics:
        try:
            shape = conics.conic(conics.coefficients(equation))
        except ValueError:
            shape = conics.Conic(conics.OTHER)
        if len(graphs.conics) > _KEPT_RESULTS:
            graphs.conics.clear()
        graphs.conics[key] = shape
    found = graphs.conics[key]
    return None if found.kind == conics.OTHER else found


def _conic_result(graphs: Graphs, item: AnalysisObject) -> Result | None:
    entry = next((entry for entry in graphs.functions if entry.name == item.names[0]), None)
    shape = None if entry is None else as_conic(graphs, entry)
    if entry is None or shape is None:
        return None
    centre = shape.centre if _exactly(graphs, entry) else None
    if item.kind == "conic_latus":  # its length, beside the chord
        ends = conics.chords(shape)
        return _chord_result(ends[item.part], centre) if item.part < len(ends) else None
    found = _answers(shape, item.kind)
    if item.part >= len(found):
        return None
    answer = found[item.part]
    if answer.line is not None:
        return Result(_line_label_at(graphs, answer.line), line=answer.line, centre=centre)
    if answer.point is not None:
        pointed = _pointed(entry) if item.kind == "conic_center" else (False, False)
        return Result(answer.point, centre=centre, pointed=pointed)
    return Result(shape.centre, answer.value, answer.name, centre=centre)


def _chord_result(chord: tuple[conics.Point, conics.Point], centre: conics.Point | None) -> Result:
    (x1, y1), (x2, y2) = sorted(chord, key=lambda end: (end[1], end[0]))
    # its label is part way to the upper end, clear of a focus's or a vertex's
    beside = (x1 + 3 * x2) / 4, (y1 + 3 * y2) / 4
    return Result(beside, math.dist(*chord), "length", chord=chord, centre=centre)


def _answers(shape: conics.Conic, kind: str) -> list[conics.Answer]:
    """An item's answers: of an ellipse's four vertices, the two on its longer axis (emulator run
    14, R14-BS1)."""
    found = conics.features(shape, _FEATURE[kind])
    if kind == "conic_vertices" and shape.kind == conics.ELLIPSE:
        far = shape.a - conics.ZERO
        return [each for each in found if each.point and math.dist(each.point, shape.centre) >= far]
    return found


def _exactly(graphs: Graphs, entry: FunctionEntry) -> bool:
    """Whether a conic's numbers are written exactly (`4/5`, `√(13)`: R14-BS1, BS2): not with a
    decimal or a variable in its equation, nor in Approximate mode."""
    text = " ".join(entry.texts)
    names = set(re.findall(r"[^\W\d_]+", text)) - {"x", "y", "sqrt"}
    approximate = graphs.session.settings.calc is Calc.APPROXIMATE
    return not approximate and "." not in text and not names


def _pointed(entry: FunctionEntry) -> tuple[bool, bool]:
    """Whether the terms a centre's x and y are worked out from were typed with a decimal point:
    `x²+y²+9.·x+4.·y=-20` has its centre at `(-4.5,-2.)`, but `(x+4.5)²+(y-2)²=9` at `(-4.5,2)`
    (check 6 run 15, CJ2)."""
    try:
        statements = default_dialect().parse(entry.expression).statements
    except TISyntaxError:
        return False, False
    terms = [term for statement in statements for term in _terms(statement)]
    found = [set(ast.names_used(term)) for term in terms if _has_point(term)]
    return any("x" in names for names in found), any("y" in names for names in found)


def _terms(node: object) -> list[object]:
    """What is added or taken away on each side of an equation."""
    if isinstance(node, ast.Compare):
        return [term for side in (node.first, *(s for _, s in node.rest)) for term in _terms(side)]
    if isinstance(node, ast.Binary) and node.op in ("+", "-"):
        return [*_terms(node.left), *_terms(node.right)]
    return [node]


def _has_point(node: object) -> bool:
    if isinstance(node, ast.Number):
        return "." in node.text
    if isinstance(node, tuple):
        return any(_has_point(item) for item in node)
    if is_dataclass(node):
        return any(_has_point(getattr(node, item.name)) for item in fields(node))
    return False


def _number(value: float, outcome: Result, axis: int, digits: str) -> str:
    """A number of a conic's label, exact if it can be; `axis`: 0 an x, 1 a y, 2 neither."""
    if outcome.centre is not None:
        base = 0.0 if axis > 1 else outcome.centre[axis]
        if (text := conics.exact(value, base)) is not None:
            return text
    return coordinate_text(value, digits)


def _object_label(outcome: Result, digits: str) -> str:
    """What is written beside a kept point, line or value."""
    if outcome.line is not None:
        axis = 0 if abs(outcome.line.b) <= conics.ZERO else 1
        return conics.equation_of(outcome.line, lambda value: _number(value, outcome, axis, digits))
    if outcome.value is not None:
        return f"{outcome.name}={_number(outcome.value, outcome, 2, digits)}"
    assert outcome.point is not None
    if any(outcome.pointed):
        x, y = (
            f"{text}." if pointed and text.lstrip("-−").isdigit() else text
            for text, pointed in zip(
                (coordinate_text(value, digits) for value in outcome.point),
                outcome.pointed,
                strict=True,
            )
        )
        return f"({x},{y})"
    if outcome.centre is None:
        return _point_label(outcome.point, digits)
    x, y = (_number(value, outcome, axis, digits) for axis, value in enumerate(outcome.point))
    return f"({x},{y})"


def _line_label_at(graphs: Graphs, line: conics.Line) -> tuple[float, float]:
    """A point of a line in the window for its label, near its right (or top) end."""
    ends = _line_ends(graphs, line)
    if ends is None:  # out of sight: the point of the line nearest the origin
        return line.a * line.c, line.b * line.c
    (x, y), (right, top) = ends
    return x + (right - x) * _LABEL_ALONG, y + (top - y) * _LABEL_ALONG


def _line_ends(
    graphs: Graphs, line: conics.Line
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Where a line enters and leaves the window, from the left or from below."""
    window = graphs.window
    found = []
    if abs(line.b) > conics.ZERO:
        for x in (window.x_min, window.x_max):
            y = (line.c - line.a * x) / line.b
            if window.y_min <= y <= window.y_max:
                found.append((x, y))
    if abs(line.a) > conics.ZERO:
        for y in (window.y_min, window.y_max):
            x = (line.c - line.b * y) / line.a
            if window.x_min <= x <= window.x_max:
                found.append((x, y))
    return (min(found), max(found)) if len(found) > 1 and min(found) != max(found) else None


def usable(graphs: Graphs, kind: str) -> list[int]:
    """The shown graphs an item can use: functions, and for most items parametric, polar and
    relation graphs too."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    if kind in _FEATURE:
        return [
            index
            for index, entry in enumerate(graphs.functions)
            if graphs.shown(entry) and as_conic(graphs, entry) is not None
        ]
    functions = plotted(graphs)
    if kind in _FUNCTIONS_ONLY:
        return functions
    return [
        index
        for index, entry in enumerate(graphs.functions)
        if index in functions
        or (graphs.shown(entry) and graph_curves.as_curve(graphs, entry) is not None)
    ]


def _greyed(graphs: Graphs, kind: str, needed: int) -> str:
    """Why an item cannot be used on this page, or nothing."""
    if len(usable(graphs, kind)) >= needed:
        return ""
    if kind in _FUNCTIONS_ONLY and len(usable(graphs, "zero")) >= needed:
        return FUNCTIONS_ONLY
    return NEEDS_TWO


def menu(graphs: Graphs | None = None) -> MenuItem:
    """Analyze Graph. Given the page, an item that needs more graphs than it shows is greyed
    and says so (a graph's context menu: TIN-G12, no item silently does nothing)."""
    why = {
        name: "" if graphs is None else _greyed(graphs, name, needed)
        for name, _, needed, _ in ITEMS
    }
    items = tuple(
        MenuItem(label, key=str(number), hint=why[name], enabled=False)
        if why[name]
        else MenuItem(label, "graphs", f"analyze:{name}", key=str(number))
        for number, (name, label, _, _) in enumerate(ITEMS, start=1)
    )
    lacking = "" if graphs is None or usable(graphs, "conic_center") else NEEDS_CONIC
    features = tuple(
        MenuItem(
            label,
            "" if lacking else "graphs",
            "" if lacking else f"analyze:{name}",
            key=str(number),
            hint=lacking,
            enabled=not lacking,
        )
        for number, (name, label, _) in enumerate(CONIC_ITEMS, start=1)
    )
    return MenuItem(
        "Analyze graph",
        key="6",
        items=(*items, MenuItem("Analyze conics", key="9", items=features)),
    )


def _function(graphs: Graphs, name: str) -> Function | None:
    """The rule of a function that has one: a function drawn from its values has not."""
    entry = next((item for item in graphs.functions if item.name == name), None)
    if entry is None or entry.sampled is not None:
        return None
    return entry.compiled


def _zero(function: Function, lower: float, upper: float) -> tuple[float, float]:
    """The zero between the bounds nearest their middle, the left one of a tie, a crossing or
    a touch (x² at 0): `middle_zero` (R10-A1)."""
    return middle_zero(function, lower, upper), 0.0


def _at_bound(
    point: tuple[float, float], function: Function, lower: float, upper: float
) -> tuple[float, float]:
    """A minimum or maximum reached at a bound is that bound's point: Minimum on x² from 0.943
    to 3 is `(0.943, 0.89)` (emulator run 6, R6-A8)."""
    edge = (upper - lower) * _EDGE
    for bound in (lower, upper):
        if abs(point[0] - bound) <= edge:
            return bound, function(bound)
    return point


def is_free(graphs: Graphs, item: AnalysisObject) -> bool:
    """Whether a kept point goes anywhere: one on no graph, or a slope's that was put on empty
    space. (On a curve that is no function a slope has a y too, to say which part it is on.)"""
    if item.kind == FREE:
        return True
    return (
        item.kind == "dydx"
        and len(item.bounds) > 1
        and _function(graphs, item.names[0]) is not None
    )


def result(graphs: Graphs, item: AnalysisObject) -> Result | None:
    """The object's result from the functions as they are now, or None if there is none."""
    if item.kind in _FEATURE:
        return _conic_result(graphs, item)
    functions = [_function(graphs, name) for name in item.names]
    if item.kind == FREE or any(function is None for function in functions):
        return _curve_result(graphs, item)
    first = functions[0]
    assert first is not None
    second = functions[-1]
    assert second is not None
    lower, upper = min(item.bounds), max(item.bounds)
    points: dict[str, Callable[[], tuple[float, float]]] = {
        "zero": lambda: _zero(first, lower, upper),
        "point": lambda: (lower, first(lower)),
        "minimum": lambda: _at_bound(find_minimum(first, lower, upper), first, lower, upper),
        "maximum": lambda: _at_bound(find_maximum(first, lower, upper), first, lower, upper),
        "inflection": lambda: find_inflection(first, lower, upper),
        "intersection": lambda: find_intersection(first, second, lower, upper),
    }
    values: dict[str, Callable[[], float]] = {
        "integral": lambda: integral(first, lower, upper),
        "bounded": lambda: bounded_area(first, second, lower, upper),
    }
    try:
        if item.kind in points:
            return Result(points[item.kind]())
        if item.kind in values:
            return Result(value=values[item.kind]())
        x = item.bounds[0]
        on_graph = x, first(x)
        # of a free one the point is off the graph, and the slope still on it (CJ5)
        point = (x, item.bounds[1]) if is_free(graphs, item) else on_graph
        return Result(point, derivative(first, x), beside=on_graph)
    except ArithmeticError, ValueError, TypeError:
        return None


def _valued_result(graphs: Graphs, entry: FunctionEntry, item: AnalysisObject) -> Result | None:
    """On a function drawn from its values, a point is exact, and nothing else would be."""
    if item.kind != "point":
        return None
    try:
        return Result((item.bounds[0], graphs.exact(entry, item.bounds[0])))
    except ArithmeticError, ValueError, TypeError:
        return None


def _curve_result(graphs: Graphs, item: AnalysisObject) -> Result | None:
    """A result on graphs of which one at least is not a function (`cassim.graph.curves`).
    Worked out again only when a graph or the window changes: every drawing asks for it."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    if item.kind == FREE:
        return Result((item.bounds[0], item.bounds[1]))
    entries = [entry for name in item.names for entry in graphs.functions if entry.name == name]
    valued = next((entry for entry in entries if entry.sampled is not None), None)
    if valued is not None:
        return _valued_result(graphs, valued, item)
    if item.kind in _FUNCTIONS_ONLY or len(entries) != len(item.names):
        return None
    key = (item, graphs.window, *((e.compiled, e.relation, e.span, *e.traced) for e in entries))
    if key in graphs.worked_out:
        return graphs.worked_out[key]
    found = [graph_curves.as_curve(graphs, entry) for entry in entries]
    if any(curve is None for curve in found):
        return None
    outcome = _on_curves([curve for curve in found if curve is not None], item)
    if len(graphs.worked_out) > _KEPT_RESULTS:
        graphs.worked_out.clear()
    graphs.worked_out[key] = outcome
    return outcome


def _on_curves(found: list[curves.Curve], item: AnalysisObject) -> Result | None:
    first, second = found[0], found[-1]
    if item.kind == "dydx":
        x, y = (*item.bounds, 0.0)[:2]
        slope = curves.gradient(first, (x, y))
        return None if slope is None else Result(*slope)
    lower, upper = min(item.bounds), max(item.bounds)
    if item.kind in ("minimum", "maximum"):
        point = curves.turning_point(first, lower, upper, highest=item.kind == "maximum")
    else:
        points = (
            curves.zeros(first, lower, upper)
            if item.kind == "zero"
            else curves.crossings(first, second, lower, upper)
        )
        point = curves.nearest_middle(points, lower, upper)
    return None if point is None else Result(point)


def start(graphs: Graphs, kind: str) -> None:
    if kind not in _SPEC:
        msg = f"unknown Analyze Graph item {kind!r}"
        raise ValueError(msg)
    indices = usable(graphs, kind)
    needed = _SPEC[kind][1]
    state = graphs.tools
    if len(indices) < needed:
        if graph_tools.plotting(graphs):  # its graph is on the way: `start_waiting`
            graph_tools.leave(graphs)
            state.waiting, state.waiting_analysis = Tool.ANALYZE, kind
        elif kind in _FEATURE:
            graph_tools.leave(graphs)
            state.tool, state.analysis, state.message = Tool.ANALYZE, kind, NEEDS_CONIC
        return
    graph_tools.leave(graphs)
    state.tool = Tool.ANALYZE
    state.analysis = kind
    names = [graphs.functions[index].name for index in indices]
    if len(names) == needed:
        state.picked = names  # one graph (or two for Intersection): no `graph?` prompt
    width, height = graphs.viewport_size
    state.pointer = state.pointer or (width / 2, height / 2)
    state.trace_index = indices[0]
    if kind in _FEATURE and state.picked:
        _mark_conic(graphs)


def _mark_conic(graphs: Graphs) -> None:
    """The answers for the conic just chosen, each kept as an object; or why there are none."""
    state = graphs.tools
    kind, (name,) = state.analysis, state.picked
    entry = next(entry for entry in graphs.functions if entry.name == name)
    shape = as_conic(graphs, entry)
    found: Sequence[object] = ()
    if shape is not None:
        found = conics.chords(shape) if kind == "conic_latus" else _answers(shape, kind)
    if not found:
        what = "This graph" if shape is None else f"This {shape.kind}"
        state.message = f"{what} has no {_SPEC[kind][0].lower()}"
        return
    items = [AnalysisObject(kind, (name,), (), part=part) for part in range(len(found))]
    graphs.objects.extend(item for item in items if item not in graphs.objects)
    if len(usable(graphs, kind)) > 1:
        state.picked = []  # stays on for the next one, until Esc (R14-BS5)
    else:
        graph_tools.leave(graphs)


def start_waiting(graphs: Graphs) -> None:
    """The engine has answered: an item chosen while its graph was being plotted starts now,
    or is dropped if there is nothing to analyse (PLAN.md section 12, A26)."""
    state = graphs.tools
    if state.waiting is not Tool.ANALYZE:
        return
    kind = state.waiting_analysis
    if len(usable(graphs, kind)) >= _SPEC[kind][1]:
        start(graphs, kind)
    elif not graph_tools.plotting(graphs):
        state.waiting = None


def prompt(graphs: Graphs) -> str:
    state = graphs.tools
    if state.tool is not Tool.ANALYZE:
        return ""
    if state.message:
        return ""  # the dialog shows it
    _, needed, bounds = _SPEC[state.analysis]
    if len(state.picked) < needed:
        # the device asks `graph?` then `2nd graph?` for Intersection (R6-A8), and does not
        # name the graph (R9-G7): the tag beside the pointer does
        return "2nd graph?" if state.picked else "graph?"
    # a typed bound shows in its own box at the pointer, never in the prompt (R10-A3)
    return "position?" if bounds == 1 else "upper bound?" if state.bounds else "lower bound?"


def _choose_graph(graphs: Graphs, name: str) -> None:
    state = graphs.tools
    if name not in state.picked:
        state.picked.append(name)
    if state.analysis in _FEATURE:
        _mark_conic(graphs)


def _set_bound(graphs: Graphs, x: float) -> None:
    """A bound at x; the last one works the item out, and the tool ends with the result,
    whether the bounds were typed or clicked (R9-J1, T18; run 10, R10-N2: the tool icon was
    gone after clicked bounds too)."""
    state = graphs.tools
    _, _, count = _SPEC[state.analysis]
    if any(entry.sampled and entry.name in state.picked for entry in graphs.functions):
        state.bounds, state.message = [], NEEDS_FORMULA
        return
    state.bounds.append(x)
    if len(state.bounds) < count:
        return
    if state.analysis == "dydx" and _function(graphs, state.picked[0]) is None:
        # which side of the curve: the pointer's
        width, height = graphs.viewport_size
        state.bounds.append(to_graph(graphs, *(state.pointer or (width / 2, height / 2)))[1])
    item = AnalysisObject(state.analysis, tuple(state.picked), tuple(state.bounds))
    state.bounds = []
    if len(usable(graphs, state.analysis)) > _SPEC[state.analysis][1]:
        state.picked = []
    if result(graphs, item) is None:
        label = _SPEC[item.kind][0].lower()
        noun = "zero" if item.kind == "zero" else label
        state.message = f"No {noun} found within the specified bounds"
        return
    graphs.objects.append(item)
    graph_tools.leave(graphs)


def _close_message(graphs: Graphs) -> None:
    """The Error dialog's OK: the tool ends with it (R9-FU-J7)."""
    graph_tools.leave(graphs)


def key(graphs: Graphs, binding: Binding) -> bool:
    """A key while an Analyze Graph item is on; False leaves it to the page."""
    state = graphs.tools
    if state.tool is not Tool.ANALYZE:
        return False
    action = binding.action
    if state.message:
        # The no-result dialog (R6-A8): Enter or Esc closes it, and the tool ends; other keys
        # wait for it.
        if action in ("enter", "escape"):
            _close_message(graphs)
        return True
    picking = len(state.picked) < _SPEC[state.analysis][1]
    width, height = graphs.viewport_size
    x, y = state.pointer or (width / 2, height / 2)
    if action in ("left", "right"):
        step = width / _POINTER_STEPS
        state.pointer = (min(max(x + (step if action == "right" else -step), 0), width), y)
    elif action in ("up", "down") and picking:
        indices = usable(graphs, state.analysis)
        position = indices.index(state.trace_index) if state.trace_index in indices else 0
        state.trace_index = indices[(position + (1 if action == "down" else -1)) % len(indices)]
        state.hovered = graphs.functions[state.trace_index].name  # drawn thick
    elif (action == "insert" and not picking) or action == "backspace":
        _type(state, binding)
    elif action == "enter":
        _enter(graphs, x)
    elif action == "escape":
        if state.typed:
            state.typed = ""
        else:
            graph_tools.leave(graphs)
    else:
        return action in ("insert_linear", "delete", "up", "down")
    return True


def _type(state: graph_tools.ToolState, binding: Binding) -> None:
    """A typed bound: digits, a point and a minus are added; Backspace takes one off."""
    if binding.action == "backspace":
        state.typed = state.typed[:-1]
    elif all(character in _TYPED for character in binding.arg):
        state.typed += binding.arg.replace("−", "-")


def _enter(graphs: Graphs, pointer_x: float) -> None:
    state = graphs.tools
    if len(state.picked) < _SPEC[state.analysis][1]:
        _choose_graph(graphs, graphs.functions[state.trace_index].name)
        state.hovered = ""  # the graph taken is no longer the one Enter would take (review)
        return
    if state.typed:
        typed, state.typed = state.typed, ""
        try:
            value = parse_window_value(typed)
        except ValueError:
            return
        _set_bound(graphs, value)
        return
    _set_bound(graphs, to_graph(graphs, pointer_x, 0)[0])


def _nearest(graphs: Graphs, gx: float, gy: float) -> list[int]:
    """The plotted graphs not yet picked that have a value at gx, nearest (gx, gy) first."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    state = graphs.tools
    found: list[tuple[float, int]] = []
    for index in usable(graphs, state.analysis):
        entry = graphs.functions[index]
        function = _function(graphs, entry.name)
        if function is None and entry.name not in state.picked:
            points = [p for line in graph_curves.lines(graphs, entry) for p in line]
            if points:
                found.append((min(math.dist(p, (gx, gy)) for p in points), index))
            continue
        try:
            value = function(gx) if function is not None else math.nan
        except ArithmeticError, ValueError, TypeError:
            continue
        if math.isfinite(value) and entry.name not in state.picked:
            found.append((abs(value - gy), index))
    return [index for _, index in sorted(found)]


def hover(graphs: Graphs, x: float, y: float) -> None:
    """The mouse over the plot: the dotted line follows it once the graphs are chosen; while
    `graph?` is asked, the graph under it (within the pointer's reach) is the one a click
    takes, drawn thick with its tag (R9-G7)."""
    from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

    state = graphs.tools
    if state.tool is not Tool.ANALYZE or state.message:
        return
    state.pointer = (x, y)
    if len(state.picked) < _SPEC[state.analysis][1]:
        only = state.analysis in _FUNCTIONS_ONLY
        want = graph_pick.Want(frozenset((graph_pick.CURVE,)), functions=only)
        found = graph_pick.pick(graphs, x, y, graph_pick.MOUSE, want)
        if found is not None and int(found.which) not in usable(graphs, state.analysis):
            found = None  # a scatter plot, a sequence or a differential equation
        name = "" if found is None else graphs.functions[int(found.which)].name
        state.hovered = "" if name in state.picked else name
        if state.hovered:
            state.trace_index = int(found.which) if found is not None else state.trace_index


def click(graphs: Graphs, x: float, y: float) -> None:
    """A tap: one answer, as on the device (R9-G6, R9-G8, R9-J4). While `graph?` is asked it
    takes one graph, the one under it (else the nearest above or below it): even where two
    cross it takes one. Then each tap is a bound at its x: three taps for a Zero, four for an
    Intersection."""
    state = graphs.tools
    if state.message:  # a tap is the no-result dialog's OK, and the tool ends
        _close_message(graphs)
        return
    state.pointer = (x, y)
    state.typed = ""
    gx, gy = to_graph(graphs, x, y)
    if len(state.picked) < _SPEC[state.analysis][1]:
        hover(graphs, x, y)
        name = state.hovered
        if not name:
            nearest = _nearest(graphs, gx, gy)
            if not nearest:
                return  # no graph has a value here
            name = graphs.functions[nearest[0]].name
        _choose_graph(graphs, name)
        state.hovered = ""
        return
    _set_bound(graphs, gx)


def perform(graphs: Graphs, argument: str) -> bool:
    """`analyze:<item>`, or a tap while an item is on. False: not Analyze Graph's."""
    verb, _, rest = argument.partition(":")
    if verb == "analyze":
        start(graphs, rest)
        return True
    if verb == "tap" and graphs.tools.tool is Tool.ANALYZE:
        x, y = (float(value) for value in rest.split(","))
        click(graphs, x, y)
        return True
    return False


def _point_label(point: tuple[float, float], digits: str) -> str:
    x, y = (0.0 if abs(value) < _TINY else value for value in point)
    return f"({coordinate_text(x, digits)},{coordinate_text(y, digits)})"


def _shade(graphs: Graphs, viewport: Viewport, item: AnalysisObject) -> list[tuple[float, float]]:
    window, width, height = viewport.window, viewport.width, viewport.height
    lower, upper = min(item.bounds), max(item.bounds)
    functions = [_function(graphs, name) for name in item.names]
    xs = [lower + (upper - lower) * index / _SHADE_POINTS for index in range(_SHADE_POINTS + 1)]

    def values(function: Function | None) -> list[tuple[float, float]]:
        found = []
        for x in xs:
            try:
                y = function(x) if function is not None else 0.0
            except ArithmeticError, ValueError, TypeError:
                continue
            if math.isfinite(y):
                found.append(window.to_screen(x, y, width, height))
        return found

    top = values(functions[0])
    bottom = values(functions[1]) if len(functions) > 1 else values(None)
    return [*top, *reversed(bottom)]


def marked_points(graphs: Graphs) -> list[tuple[float, float]]:
    """The points the kept results mark, as they are now (for Coordinates and Equations)."""
    found = []
    for item in graphs.objects:
        outcome = result(graphs, item)
        if outcome is None or outcome.point is None:
            continue
        if outcome.line is None and outcome.chord is None:
            found.append(outcome.point)
    return found


POINT_LABEL_OFFSET = (4.0, 2.0)  # a point's label from its point, until it is dragged
POINT_LABEL_SIZE = 13


def point_labels(
    graphs: Graphs, viewport: Viewport
) -> list[tuple[int, tuple[float, float], tuple[float, float], str]]:
    """The kept points and their labels: each one's index in `graphs.objects`, where the point
    and its label's corner are on the screen, and the label's text."""
    window, width, height = viewport.window, viewport.width, viewport.height
    found = []
    for index, item in enumerate(graphs.objects):
        outcome = result(graphs, item)
        if outcome is None or outcome.point is None:
            continue
        x, y = window.to_screen(*outcome.point, width, height)
        text = _object_label(outcome, graphs.label_digits)
        if item.place is not None:
            corner = window.to_screen(*item.place, width, height)
        else:
            dx, dy = item.label or POINT_LABEL_OFFSET
            if outcome.beside is not None:
                x, y = window.to_screen(*outcome.beside, width, height)
            corner = (x + dx, y + dy)
        point = window.to_screen(*outcome.point, width, height)
        found.append((index, point, corner, text))
    return found


def object_shapes(graphs: Graphs, viewport: Viewport) -> tuple[Shape, ...]:
    """The kept results, worked out from the functions as they are now."""
    window, width, height = viewport.window, viewport.width, viewport.height
    found: list[Shape] = []
    points = {
        index: (point, corner, text)
        for index, point, corner, text in point_labels(graphs, viewport)
    }
    for index, item in enumerate(graphs.objects):  # in their order: a later one is drawn over
        if index in points:
            point, corner, text = points[index]
            outcome = result(graphs, item)
            line = None if outcome is None else outcome.line
            chord = None if outcome is None else outcome.chord
            if chord is not None:
                across = tuple(window.to_screen(*end, width, height) for end in chord)
                found.append(Segments(across, Stroke("ink", 1, dotted=True)))
                found.append(Dots(across, "ink", 7))
            elif line is None:
                found.append(Dots((point,), "ink", 7))
            elif (ends := _line_ends(graphs, line)) is not None:
                shown = tuple(window.to_screen(*end, width, height) for end in ends)
                found.append(Segments(shown, Stroke("ink", 1, dashed=True)))
            found.append(Label(*corner, text, POINT_LABEL_SIZE))
            continue
        outcome = result(graphs, item)
        if outcome is None:
            continue
        outline = _shade(graphs, viewport, item)
        if len(outline) > _MIN_FILL_POINTS:
            found.append(Fill(tuple(outline), "axis", 0.45))
        ends = tuple(window.to_screen(bound, 0, width, height) for bound in sorted(item.bounds))
        if item.kind == "integral":
            found.append(Dots(ends, "ink", 6))
        middle = (item.bounds[0] + item.bounds[1]) / 2
        mx, my = window.to_screen(middle, 0, width, height)
        found.append(
            Label(
                mx,
                max(min(my - 18, height - 16 * graphs.text_scale), 0),
                coordinate_text(outcome.value, graphs.label_digits),
                13,
                "ink",
                Align.CENTRE,
            )
        )
    return tuple(found)


_DIALOG_WIDTH = 220
_DIALOG_HEIGHT = 74


def _message_dialog(message: str, width: float, height: float) -> tuple[Shape, ...]:
    """A no-result dialog over the graph, closed by OK (Enter), Esc or a tap: the device shows
    "No zero found within the specified bounds" in an Error dialog (emulator run 6, R6-A8)."""
    box_width = min(_DIALOG_WIDTH, width - 8)
    left, top = (width - box_width) / 2, (height - _DIALOG_HEIGHT) / 2
    corners = (
        (left, top),
        (left + box_width, top),
        (left + box_width, top + _DIALOG_HEIGHT),
        (left, top + _DIALOG_HEIGHT),
    )
    return (
        Fill(corners, "paper", 1.0),
        Box(left, top, box_width, _DIALOG_HEIGHT, Stroke("ink", 1)),
        Label(left + 8, top + 6, "Error", 12),
        Label(left + 8, top + 24, message, 11, width=box_width - 16),
        Label(left + box_width - 8, top + _DIALOG_HEIGHT - 18, "OK", 12, align=Align.RIGHT),
    )


def tool_shapes(
    graphs: Graphs, viewport: Viewport, colour: Callable[[str], str] = lambda _: "ink"
) -> tuple[Shape, ...]:
    """The item's prompt at the lower left; while `graph?` is asked, the graph under the
    pointer drawn thick with its tag beside the pointer (R9-G7); then the dotted line at the
    pointer and, once the lower bound is set, the region from it to the pointer shaded as it
    grows (R9-G6: a grey band, no dot)."""
    state = graphs.tools
    if state.tool is not Tool.ANALYZE:
        return ()
    width, height = viewport.width, viewport.height
    if state.message:
        return _message_dialog(state.message, width, height)
    x, y = state.pointer or (width / 2, height / 2)
    prompt_label = Label(4, height - 18 * graphs.text_scale, prompt(graphs), 12)
    if len(state.picked) < _SPEC[state.analysis][1]:
        return (*_hovered(graphs, viewport, colour, (x, y)), prompt_label)
    found: list[Shape] = []
    for bound in state.bounds[:1]:
        left, _ = viewport.window.to_screen(bound, 0, width, height)
        low, high = sorted((left, x))
        band = ((low, 0.0), (high, 0.0), (high, height), (low, height))
        found.append(Fill(band, "axis", 0.18))
        found.append(Segments(((left, 0), (left, height)), Stroke("ink", 1, dashed=True)))
    found.append(Segments(((x, 0), (x, height)), Stroke("ink", 1, dashed=True)))
    if state.typed:
        found.extend(_typed_box(state.typed, (x, y), viewport, graphs.text_scale))
    # drawn larger on a touch screen (`text_scale`): raised to match, so it stays on the plot
    found.append(prompt_label)
    return tuple(found)


_BOX_CHARACTER = 7.0  # a typed character's width in the bound box, at text size 12
_BOX_HEIGHT = 16.0


def _typed_box(
    typed: str, pointer: tuple[float, float], viewport: Viewport, scale: float
) -> tuple[Shape, ...]:
    """A typed bound in a small box with a grey border and a text cursor, at the pointer beside
    the dotted line, widening as it is typed (run 10, R10-A3). The device's box is cut off at
    the bottom edge when the pointer is there; this one is kept on the plot so it can be read."""
    width = (8 + _BOX_CHARACTER * len(typed)) * scale
    height = _BOX_HEIGHT * scale
    x, y = pointer
    left = min(max(x + 3, 0.0), max(viewport.width - width, 0.0))
    top = min(max(y - height / 2, 0.0), max(viewport.height - height, 0.0))
    cursor = left + width - 3 * scale
    return (
        Fill(
            ((left, top), (left + width, top), (left + width, top + height), (left, top + height)),
            "paper",
            1.0,
        ),
        Box(left, top, width, height, Stroke("axis", 1)),
        Label(left + 3 * scale, top + 1, typed, 12),
        Segments(((cursor, top + 3), (cursor, top + height - 3)), Stroke("ink", 1)),
    )


def _hovered(
    graphs: Graphs,
    viewport: Viewport,
    colour: Callable[[str], str],
    pointer: tuple[float, float],
) -> list[Shape]:
    """While `graph?` is asked: the graph a click takes drawn thick, and its tag beside the
    pointer (R9-G7: "graph f2"). A chosen graph is drawn as usual (R9-J4)."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    name = graphs.tools.hovered
    entry = next((item for item in graphs.functions if name and item.name == name), None)
    if entry is None:
        return []
    stroke = Stroke(colour(name), 5.0)
    found: list[Shape] = []
    if entry.compiled is not None:
        found += sample_function(entry.compiled, viewport, stroke=stroke)
    else:
        size = viewport.width, viewport.height
        for line in graph_curves.lines(graphs, entry):
            shown = tuple(viewport.window.to_screen(*point, *size) for point in line)
            found.append(Polyline(shown, stroke))
    x, y = pointer
    width = viewport.width
    found.append(Label(min(x + 10, width - 60 * graphs.text_scale), y + 10, f"graph {name}", 11))
    return found
