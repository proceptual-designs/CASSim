"""Differential equations and sequences on a Graphs page, and the points a trace visits on any
graph that is not a function (FR-GRAPH-001, FR-GRAPH-002).

Menu > 3 Graph entry/edit > 8 Diff eq is `y1' =` with a starting point, and > 7 Sequence >
1 Sequence is `u1(n) =` with its initial terms, both drawn as the device draws them (emulator
run 12, R12-AF1 to AF6). > 7 Sequence > 2 Custom is `p1`, one sequence against another: `x←u1`,
`y←u2`, by their names alone (R12-AF5). The maths is in `cassim.graph.diffeq` and
`cassim.graph.sequences`.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from cassim.device.engine import RemoteSession, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.pages import graph_tools
from cassim.graph import curves, diffeq, implicit, sequences
from cassim.graph.sampling import Viewport, sample_function
from cassim.graph.scene import Dots, Polyline, Stroke
from cassim.graph.zoom import parse_window_value, window_text

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs
    from cassim.graph.scene import Shape

DIFFEQ, SEQUENCE, CUSTOM = "diffeq", "sequence", "custom"
KINDS = (DIFFEQ, SEQUENCE, CUSTOM)
DIFFEQ_SPAN = (-10.0, 10.0, 0.1)  # Plot Start, Plot End and Plot Step (R12-AF6)
SEQUENCE_SPAN = (1.0, 99.0, 1.0)  # 1≤n≤99 nstep=1 (R12-AF1)
_LABEL_NEAR = 0.08  # of the window: how near a label the graph is looked for
_LABEL_X, _LABEL_Y = 0.75, 0.9  # the part of the window a label is best started in
_MOST_DENOMINATOR = 10_000  # of a sequence's term written as a fraction
_MOST_PRODUCT = 10**10  # of its numerator and denominator
_TRACE_STRIDE, _TRACE_PLACES = 0.1, 1000  # of t or θ
_NOWHERE = 1e-6  # pixels
_NEEDS_IT = "uses it."  # how the message for a missing sequence ends
# y alone, a number before it or not: 0.5y
_LONE_Y = re.compile(r"(?<![\w.])(?:\d+\.?\d*|\.\d+)?y(?![\w(])")
# a sequence named in a custom plot: u1 or u1(n), and no other term (R12-AF5)
_NAMED = re.compile(r"\s*u([1-9]\d?)\s*(?:\(\s*n\s*\))?\s*", re.IGNORECASE)
_METHODS = ((diffeq.EULER, "Euler"), (diffeq.RUNGE_KUTTA, "Runge-Kutta"))
_FIELDS = ((diffeq.FIELD_NONE, "None"), (diffeq.FIELD_SLOPE, "Slope"), ("direction", "Direction"))

type TracePoint = tuple[float, float, float]  # the parameter (t, θ, n or x), then x and y


def number_of(entry: FunctionEntry) -> int:
    return int(entry.name[1:])


def prompts(entry: FunctionEntry) -> tuple[str, ...]:
    """What the entry shows before each box (R12-AF1, AF6)."""
    if entry.kind == SEQUENCE:
        return f"{entry.name}(n) =", "Initial terms:="
    if entry.kind == CUSTOM:
        return f"{entry.name}  x←", "y←"
    y = f"y{number_of(entry)}"
    return f"{y}' =", "x₀ =", f"{y}₀ ="


# ---- entering -------------------------------------------------------------------------------


def numbers(text: str) -> tuple[float, ...]:
    """Numbers typed with commas between them, `1,1` or `0.5,2π`."""
    return tuple(parse_window_value(part) for part in text.split(",") if part.strip())


def read(graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    """Take in what was typed (not yet compiled): why it will not do, or nothing. The entry
    changes only when all of it will do, so a refused edit leaves the graph as it was."""
    if entry.kind == CUSTOM:
        if all(_NAMED.fullmatch(text) for text in texts):
            return ""
        return "Enter the name of a sequence for x and for y, such as u1 or u2(n)."
    if not texts[0]:
        return f"Enter an expression for {prompts(entry)[0].removesuffix(' =')}."
    read_boxes = _read_sequence if entry.kind == SEQUENCE else _read_diffeq
    return read_boxes(graphs, entry, texts)


def _read_sequence(_graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    try:
        _, uses = sequences.read_rule(number_of(entry), texts[0])
    except sequences.SequenceError as error:
        return str(error)
    try:
        initial = numbers(texts[1])
    except ValueError:
        return "Initial terms: enter numbers with commas between them, such as 1,1."
    needed = sequences.terms_needed(number_of(entry), uses)
    if len(initial) < needed:
        return f"This sequence needs {needed} initial term{'s' if needed > 1 else ''}."
    entry.start, entry.initial, entry.uses = None, initial, uses
    return ""


def _read_diffeq(graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    y = f"y{number_of(entry)}"
    if _LONE_Y.search(texts[0]) and not graphs.session.is_defined("y"):
        return f"Type {y} in place of y."
    if bool(texts[1]) != bool(texts[2]):
        return f"Enter both x₀ and {y}₀, or neither for the slope field alone."
    start = None
    if texts[1]:
        try:
            start = parse_window_value(texts[1]), parse_window_value(texts[2])
        except ValueError:
            return f"x₀ and {y}₀ must be numbers."
    entry.start, entry.initial, entry.uses = start, (), ()
    return ""


def compiled_as(entry: FunctionEntry) -> tuple[str, str]:
    """What the engine compiles for the entry, and its arguments after x or n."""
    if entry.kind == DIFFEQ:
        return entry.expression, f"y{number_of(entry)}"
    text, uses = sequences.read_rule(number_of(entry), entry.expression)
    return text, sequences.argument_names(uses)


def _sequences(graphs: Graphs) -> dict[int, FunctionEntry]:
    """The sequences entered on the Problem's Graphs pages by number, this page's first."""
    found: dict[int, FunctionEntry] = {}
    for page in graphs.pages():
        for entry in page.functions:
            if entry.kind == SEQUENCE and entry.expression:
                found.setdefault(number_of(entry), entry)
    return found


def _rules(graphs: Graphs) -> dict[int, sequences.Rule]:
    return {
        number: sequences.Rule(
            other.relation, other.uses, other.initial, int(other.span[0]), int(other.span[1])
        )
        for number, other in _sequences(graphs).items()
        if other.relation is not None
    }


def plotted_sequences(entry: FunctionEntry) -> tuple[int, ...]:
    """The numbers of the sequences a custom plot has for x and for y."""
    found = [_NAMED.fullmatch(text) for text in (entry.expression, entry.expression2)]
    return tuple(int(match[1]) for match in found if match is not None)


def custom_points(graphs: Graphs, entry: FunctionEntry) -> list[TracePoint]:
    """A custom plot's points, (n, x, y), at each n of its own range where both of its
    sequences have a value."""
    rules = _rules(graphs)
    named = plotted_sequences(entry)
    if len(named) != 2 or not rules.keys() >= set(named):  # noqa: PLR2004 (x and y)
        return []
    across, up = (dict(sequences.terms(rules, number)) for number in named)
    low, high, step = (int(value) for value in entry.span)
    found: list[TracePoint] = []
    for n in range(low, min(high, low + sequences.MAX_TERMS * step - 1) + 1, step):
        x, y = across.get(n), up.get(n)
        if x is not None and y is not None:
            found.append((float(n), x, y))
    return found


def say_missing(graphs: Graphs) -> None:
    """Say which sequence a drawn one, or a custom plot, still needs, while nobody has entered
    it: it has no terms till then. Not refused, as two sequences may each use the other."""
    entered = _sequences(graphs)
    for page in graphs.pages():
        for entry in page.functions:
            if entry.kind != CUSTOM or not entry.expression:
                continue
            missing = [which for which in plotted_sequences(entry) if which not in entered]
            if missing:
                entry.error = f"Enter u{missing[0]}(n) too: {entry.name} {_NEEDS_IT}"
            elif entry.error.endswith(_NEEDS_IT):
                entry.error = ""
    for entry in entered.values():
        if entry.relation is None:
            continue
        missing = [which for which, _ in entry.uses if which not in entered]
        if missing:
            entry.error = f"Enter u{missing[0]}(n) too: u{number_of(entry)}(n) {_NEEDS_IT}"
        elif entry.error.endswith(_NEEDS_IT):
            entry.error = ""


def sequence_terms(graphs: Graphs, entry: FunctionEntry) -> list[tuple[int, float]]:
    """A sequence's terms that have a value, each `nstep`-th from its first."""
    rules = _rules(graphs)
    if number_of(entry) not in rules:
        return []
    found = sequences.terms(rules, number_of(entry))
    return [(n, value) for n, value in found[:: max(1, int(entry.span[2]))] if value is not None]


def has_web(entry: FunctionEntry) -> bool:
    """Whether a sequence can be a web plot: its rule takes the term before, and no n."""
    return (
        entry.kind == SEQUENCE
        and entry.relation is not None
        and bool(entry.initial)
        and sequences.web_rule(number_of(entry), entry.expression, entry.uses)
    )


def as_web(graphs: Graphs, entry: FunctionEntry) -> bool:
    """Whether a sequence is drawn as a web plot. One whose rule was changed to one that has none
    is a time plot until it is changed back."""
    found = graphs.attributes.get(entry.name)
    return found is not None and found.web and has_web(entry)


def _next_term(entry: FunctionEntry) -> Callable[[float], float]:
    """u(n) as a function of u(n-1), for a sequence with a web plot."""
    rule = entry.relation
    assert rule is not None
    return lambda x: float(rule(entry.span[0], x))


def web_points(entry: FunctionEntry) -> list[TracePoint]:
    """A web plot's corners, n first: from (u(1), 0) up to the rule's line and across to y = x
    (emulator run 14, R14-CA5). A corner on the rule's line is half way to the next n."""
    low, high, _ = entry.span
    terms = min(int(high - low), sequences.MAX_TERMS)
    found = sequences.web(_next_term(entry), entry.initial[0], 2 * terms)
    return [(low + at / 2, x, y) for at, (x, y) in enumerate(found)]


def define_sequences(graphs: Graphs) -> None:
    """Store each sequence's terms in the Problem, so `u1(5)` works in the Calculator within
    its n, as on the device (R12-AF4), one with no value as `undef`. Only when they have
    changed. Every page's, as one may use another's."""
    say_missing(graphs)
    for entry in _sequences(graphs).values():
        if entry.relation is None:
            continue
        low, high, _ = entry.span
        every = dict(_each_term(graphs, entry))
        texts = []
        # a decimal in the rule or the first terms makes the rest decimals
        exact = "." not in entry.expression and all(v == int(v) for v in entry.initial)
        for n in range(int(low), min(int(high), int(low) + sequences.MAX_TERMS - 1) + 1):
            value = every.get(n)
            if value is None:
                texts.append("undef")
                continue
            texts.append(_term_text(value, exact=exact))
        place = "n" if low == 1 else f"n-({int(low) - 1})"
        line = f"{entry.name}(n):={{{','.join(texts)}}}[{place}]"
        if line == entry.stored:
            continue
        entry.stored = line
        if isinstance(graphs.session, RemoteSession):
            graphs.session.outbox.append(graph_calc_op(-1, line))
        else:
            graphs.session.eval(line)


def _term_text(value: float, *, exact: bool) -> str:
    """A term as the Calculator is given it: a whole number, a simple fraction where the rule
    has no decimal in it (`u1(5)` is 1/4 for 1/(n-1): emulator run 13, AS24), or a decimal."""
    if value == int(value) and abs(value) < 1e15:  # noqa: PLR2004 (exact)
        return str(int(value))
    near = Fraction(value).limit_denominator(_MOST_DENOMINATOR)
    # a large number is this close to some such fraction by chance (review: √(2)*10^7)
    simple = abs(near.numerator) * near.denominator <= _MOST_PRODUCT
    if exact and simple and math.isclose(float(near), value, rel_tol=1e-14):
        return f"{near.numerator}/{near.denominator}"
    return repr(value).replace("e", "ᴇ")


def _each_term(graphs: Graphs, entry: FunctionEntry) -> list[tuple[int, float]]:
    span = entry.span
    entry.span = (span[0], span[1], 1.0)
    try:
        return sequence_terms(graphs, entry)
    finally:
        entry.span = span


# ---- drawing --------------------------------------------------------------------------------


def shapes(
    graphs: Graphs, entry: FunctionEntry, viewport: Viewport, stroke: Stroke
) -> tuple[Shape, ...]:
    window, width, height = viewport.window, viewport.width, viewport.height
    if entry.kind == CUSTOM:
        return _dotted(graphs, entry, viewport, stroke, custom_points(graphs, entry))
    if entry.relation is None:
        return ()
    if entry.kind == SEQUENCE:
        return _dotted(graphs, entry, viewport, stroke, _parameter_points(graphs, entry))
    how = entry.solving
    found: list[Shape] = []
    if how.field == diffeq.FIELD_SLOPE:
        found += diffeq.slope_field(entry.relation, viewport, how.resolution, Stroke("axis", 1))
    if entry.start is not None:
        points = diffeq.solution(entry.relation, entry.start, entry.span, how)
        found += diffeq.curve(points, viewport, stroke)
        x, y = window.to_screen(*entry.start, width, height)
        if 0 <= x <= width and 0 <= y <= height:
            found.append(Dots(((x, y),), stroke.colour, 6))
    return tuple(found)


def _dotted(
    graphs: Graphs,
    entry: FunctionEntry,
    viewport: Viewport,
    stroke: Stroke,
    points: list[TracePoint],
) -> tuple[Shape, ...]:
    """A sequence or a custom plot: separate dots, connected if its attributes say so, the
    initial terms' with a green edge. A web plot has its steps, the rule's line and y = x."""
    if not points:
        return ()
    found: list[Shape] = []
    attributes = graphs.attributes.get(entry.name)
    web = as_web(graphs, entry)
    if web:
        thin = Stroke("axis", 1)
        found += sample_function(_next_term(entry), viewport, stroke=thin)
        found += sample_function(lambda x: x, viewport, stroke=thin)
    window, width, height = viewport.window, viewport.width, viewport.height
    first = entry.span[0] + (0.5 if web else len(entry.initial))
    placed = [(n, *window.to_screen(x, y, width, height)) for n, x, y in points]
    if web:  # one that grows is soon far off both ways: its steps are upright or level, so a
        # corner drawn a plot away leaves them where they are
        placed = [
            (n, min(max(x, -width), 2 * width), min(max(y, -height), 2 * height))
            for n, x, y in placed
        ]
        found.append(Polyline(tuple((x, y) for _, x, y in placed), stroke))
    elif attributes is not None and attributes.joined:
        found += diffeq.curve([(x, y) for _, x, y in points], viewport, stroke)
    size = 4 + 2 * stroke.width
    if entry.kind == CUSTOM:  # where either sequence has an initial term (R14-CA4's shot)
        known = _sequences(graphs)
        used = [known[number] for number in plotted_sequences(entry) if number in known]
        first = 1 + max((len(each.initial) for each in used), default=0)
    given = tuple((x, y) for n, x, y in placed if n < first)
    if given:
        found.append(Dots(given, "graph_green", size + 3))
    found.append(Dots(tuple((x, y) for _, x, y in placed), stroke.colour, size))
    return tuple(found)


# ---- tracing --------------------------------------------------------------------------------


def _relation_lines(graphs: Graphs, entry: FunctionEntry) -> list[curves.Line]:
    """A relation's curve as it is drawn, its short pieces put end to end."""
    if entry.relation is None:
        return []
    view = Viewport(graphs.window, *graphs.viewport_size)
    drawn = implicit.curve(entry.relation, view, Stroke())
    pixels = [
        point
        for shape in drawn
        for piece in zip(shape.points[::2], shape.points[1::2], strict=True)
        if math.dist(*piece) > _NOWHERE  # at a cell's corner, a piece can have no length
        for point in piece
    ]
    ends: dict[tuple[int, int], list[int]] = {}

    def key(point: tuple[float, float]) -> tuple[int, int]:
        return round(point[0] * 1000), round(point[1] * 1000)

    for n, point in enumerate(pixels):
        ends.setdefault(key(point), []).append(n)
    left = set(range(len(pixels) // 2))

    def follow(line: list[int]) -> None:
        while True:
            onward = next((n for n in ends[key(pixels[line[-1]])] if n // 2 in left), None)
            if onward is None:
                return
            left.discard(onward // 2)
            line.append(onward ^ 1)  # the piece's other end

    found = []
    while left:
        piece = min(left)
        left.discard(piece)
        back, forward = [2 * piece, 2 * piece + 1], [2 * piece + 1, 2 * piece]
        follow(back)
        follow(forward)
        found.append([pixels[n] for n in (*reversed(forward[2:]), *back)])
    return [[graph_tools.to_graph(graphs, *p) for p in line] for line in _joined(found)]


def _joined(lines_: list[curves.Line]) -> list[curves.Line]:
    """Lines (on the screen) put end to end where one stops within a cell of another: the
    drawing leaves such a gap where a curve goes exactly through a cell's corner."""
    near = 1.5 * implicit.CELL
    waiting = [line for line in lines_ if line]
    found: list[curves.Line] = []
    while waiting:
        line = waiting.pop(0)
        grown = True
        while grown:
            grown = False
            for n, other in enumerate(waiting):
                if math.dist(line[-1], other[0]) <= near:
                    line = [*line, *other]
                elif math.dist(line[-1], other[-1]) <= near:
                    line = [*line, *reversed(other)]
                elif math.dist(line[0], other[-1]) <= near:
                    line = [*other, *line]
                elif math.dist(line[0], other[0]) <= near:
                    line = [*reversed(other), *line]
                else:
                    continue
                del waiting[n]
                grown = True
                break
        found.append(line)
    return found


def lines(graphs: Graphs, entry: FunctionEntry) -> list[curves.Line]:
    """What is drawn of a graph that is not a function, as joined points in graph units: a
    click, a trace and the Analyze Graph items go by it. Kept until the graph or the window
    changes."""
    key = (
        *(graphs.window, graphs.viewport_size, entry.span, entry.start, entry.solving),
        *(entry.initial, entry.relation, *entry.traced),
    )
    if entry.kind in (SEQUENCE, CUSTOM):  # it may use the others
        key = (*key, *entry.texts, as_web(graphs, entry), *_rules(graphs).items())
    if entry.lines is None or entry.lines[0] != key:
        if entry.kind == "relation":
            found = _relation_lines(graphs, entry)
        else:
            found = [[(x, y) for _, x, y in _parameter_points(graphs, entry)]]
        entry.lines = (key, found)
    return entry.lines[1]


def label_anchor(graphs: Graphs, entry: FunctionEntry) -> tuple[float, float] | None:
    """The point of a graph that is not a function which its label goes beside: a sequence's
    first dot, a scatter plot's last (R13-AT6), a solution's starting point (R12-AF6), else
    the drawn point furthest to the upper right, where a label that starts there is clear of a
    closed curve. Points near the right and top edges come second, as a label there would be
    pushed back over the curve.
    None when no part of the graph is in the window."""
    if entry.kind in (SEQUENCE, CUSTOM):
        return graphs.first_dot(entry)
    window = graphs.window
    wide, high = window.x_max - window.x_min, window.y_max - window.y_min

    def across(point: tuple[float, float]) -> tuple[float, float]:
        return (point[0] - window.x_min) / wide, (point[1] - window.y_min) / high

    if entry.kind == "scatter":
        for point in reversed(graphs.pairs(entry)):
            x, y = across(point)
            if 0 <= x <= 1 and 0 <= y <= 1:
                return point
        return None
    if entry.kind == DIFFEQ and entry.start is not None:
        x, y = across(entry.start)
        if 0 <= x <= 1 and 0 <= y <= 1:
            return entry.start
    best: tuple[tuple[bool, float], tuple[float, float]] | None = None
    for point in drawn_points(graphs, entry):
        x, y = across(point)
        if 0 <= x <= 1 and 0 <= y <= 1:  # not a NaN either
            rank = (x <= _LABEL_X and y <= _LABEL_Y, x + y)
            if best is None or rank > best[0]:
                best = rank, point
    return None if best is None else best[1]


def label_below(graphs: Graphs, entry: FunctionEntry, at: tuple[float, float]) -> bool:
    """Whether the label at `at` goes below the point, not above it: by a starting point as on
    the device (R13-AT8), and where the graph goes on up to the right, through the place above
    (`y<x+1`'s is just under its line, R13-AT2)."""
    if entry.kind == DIFFEQ:
        return True
    if entry.kind in ("scatter", SEQUENCE, CUSTOM):
        return False
    window = graphs.window
    wide, high = window.x_max - window.x_min, window.y_max - window.y_min
    return any(
        0 < (x - at[0]) / wide <= _LABEL_NEAR and 0 < (y - at[1]) / high <= _LABEL_NEAR
        for x, y in drawn_points(graphs, entry)
    )


def drawn_points(graphs: Graphs, entry: FunctionEntry) -> list[tuple[float, float]]:
    """Every point drawn of a graph that is not a function, a scatter plot's included."""
    if entry.kind == "scatter":
        return graphs.pairs(entry) if entry.drawn else []
    return [point for line in lines(graphs, entry) for point in line]


def as_curve(graphs: Graphs, entry: FunctionEntry) -> curves.Curve | None:
    """A graph for `cassim.graph.curves`; None for one Analyze Graph cannot use."""
    if entry.compiled is not None:
        compiled, window = entry.compiled, graphs.window
        wide = window.x_max - window.x_min

        def at(x: float) -> tuple[float, float] | None:
            try:
                y = float(compiled(x))
            except ArithmeticError, TypeError, ValueError:
                return None
            return (x, y) if math.isfinite(y) else None

        return curves.Traced(at, window.x_min - wide, window.x_max + wide, function=compiled)
    if entry.kind == "relation" and entry.relation is not None:
        return curves.Implicit(entry.relation, lines(graphs, entry))
    if entry.kind in ("parametric", "polar") and entry.drawn:
        low, high, _ = entry.span
        return curves.Traced(lambda t: graphs.curve_point(entry, t), low, high)
    return None


def trace_points(graphs: Graphs, entry: FunctionEntry) -> list[TracePoint]:
    """The points a trace visits on a graph that is not a function, in order. A relation's go
    along its curve, numbered, and a scatter plot's are its dots."""
    if entry.kind == "scatter":
        shown = graphs.pairs(entry) if entry.drawn else []
        return [(float(n), x, y) for n, (x, y) in enumerate(shown)]
    if entry.kind in ("parametric", "polar"):
        return _parameter_points(graphs, entry, step=_trace_stride(graphs, entry))
    if entry.kind != "relation":
        return _parameter_points(graphs, entry)
    along = [point for line in lines(graphs, entry) for point in line]
    return [(float(n), x, y) for n, (x, y) in enumerate(along)]


def _trace_stride(graphs: Graphs, entry: FunctionEntry) -> float:
    """How far a press moves t or θ: 0.1, whatever the graph's own step (emulator run 13,
    AB15). In Degree, where that was not seen and would take 3600 presses to go round, the
    graph's step; a very long range is taken in a thousand."""
    low, high, step = entry.span
    if graphs.session.settings.angle.half_turn != math.pi:
        return step
    return max(_TRACE_STRIDE, (high - low) / _TRACE_PLACES)


def _parameter_points(
    graphs: Graphs, entry: FunctionEntry, step: float | None = None
) -> list[TracePoint]:
    """The points of a parametric or polar graph, a sequence or a differential equation's
    solution, `step` apart if given; none for any other entry."""
    from cassim.devices.nspire.pages.graphs import PARAMETRIC, POLAR  # noqa: PLC0415

    if entry.kind == SEQUENCE:
        terms = [(float(n), float(n), value) for n, value in sequence_terms(graphs, entry)]
        return web_points(entry) if as_web(graphs, entry) else terms
    if entry.kind == CUSTOM:
        return custom_points(graphs, entry)
    if entry.kind == DIFFEQ:
        if entry.relation is None or entry.start is None:
            return []
        points = diffeq.solution(entry.relation, entry.start, entry.span, entry.solving)
        return [(x, x, y) for x, y in points]
    if entry.kind not in (PARAMETRIC, POLAR) or not entry.drawn:
        return []
    low, high, own = entry.span
    step = step or own
    found: list[TracePoint] = []
    for n in range(min(int((high - low) / step + 1e-9), diffeq.MAX_STEPS) + 1):
        t = low + n * step
        place = graphs.curve_point(entry, t)
        if place is not None:
            found.append((t, *place))
    return found


def trace_name(entry: FunctionEntry) -> str:
    return f"y{number_of(entry)}_1" if entry.kind == DIFFEQ else entry.name


# ---- the settings dialog --------------------------------------------------------------------


def dump_method(how: diffeq.Method) -> dict[str, Any]:
    return {
        "method": how.method,
        "iterations": how.iterations,
        "field": how.field,
        "resolution": how.resolution,
    }


def load_method(saved: object) -> diffeq.Method:
    """A saved method, with the default for anything missing or out of range."""
    default = diffeq.Method()
    if not isinstance(saved, dict):
        return default

    def whole(key: str, most: int, usual: int) -> int:
        value = saved.get(key)
        fits = isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= most
        return value if fits else usual

    method, field = saved.get("method"), saved.get("field")
    return diffeq.Method(
        method if method in (diffeq.EULER, diffeq.RUNGE_KUTTA) else default.method,
        whole("iterations", diffeq.MAX_ITERATIONS, default.iterations),
        field if field in (diffeq.FIELD_NONE, diffeq.FIELD_SLOPE) else default.field,
        whole("resolution", diffeq.MAX_RESOLUTION, default.resolution),
    )


def settings_wizard(graphs: Graphs) -> Wizard:
    """The "…" beside a differential equation (R12-AF6), the device's boxes in its order. The
    direction field and the axes are for systems of equations, which CASSim does not have."""
    index = graphs.active_index
    entry = graphs.functions[index]
    how = entry.solving
    spans = (("start", "Plot start"), ("end", "Plot end"), ("step", "Plot step"))
    fields = (
        Field("method", "Solution method", how.method, choices=_METHODS),
        Field(
            "iterations",
            "Iterations between plot step",
            str(how.iterations),
            whole=(1, diffeq.MAX_ITERATIONS),
        ),
        Field("field", "Field", how.field, choices=_FIELDS, greyed=("direction",)),
        *(
            Field(which, label, window_text(value))
            for (which, label), value in zip(spans, entry.span, strict=True)
        ),
        Field(
            "resolution",
            "Field resolution",
            str(how.resolution),
            whole=(1, diffeq.MAX_RESOLUTION),
        ),
    )

    def problems(values: Mapping[str, str]) -> list[str]:
        found = []
        for which, label in spans:
            try:
                parse_window_value(values.get(which, ""))
            except ValueError:
                found.append(f"{label}: enter a number")
        if found:
            return found
        low, high, step = (parse_window_value(values[which]) for which, _ in spans)
        if not low < high:
            found.append("Plot start must be less than plot end")
        if not step > 0:
            found.append("Plot step must be more than 0")
        return found

    def steps(values: Mapping[str, str]) -> list[Binding]:
        chosen = {
            "method": values["method"],
            "iterations": int(values["iterations"]),
            "field": values["field"],
            "resolution": int(values["resolution"]),
            "span": [parse_window_value(values[which]) for which, _ in spans],
        }
        return [Binding("graphs", f"diffeq:{index}:{json.dumps(chosen)}")]

    return Wizard("Differential equation", fields, steps=steps, check=problems, variables=False)


def apply_settings(entry: FunctionEntry, argument: str) -> None:
    chosen = json.loads(argument)
    low, high, step = (float(value) for value in chosen["span"])
    if not (low < high and step > 0 and math.isfinite(high - low)):
        msg = f"not a range: {argument!r}"
        raise ValueError(msg)
    entry.span = low, high, step
    entry.solving = load_method(chosen)
