"""Differential equations and sequences on a Graphs page, and the points a trace visits on any
graph that is not a function (FR-GRAPH-001, FR-GRAPH-002).

Menu > 3 Graph entry/edit > 8 Diff eq is `y1' =` with a starting point, and > 7 Sequence >
1 Sequence is `u1(n) =` with its initial terms, both drawn as the device draws them (emulator
run 12, R12-AF1 to AF6). The maths is in `cassim.graph.diffeq` and `cassim.graph.sequences`.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from cassim.device.engine import RemoteSession, graph_calc_op
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.graph import diffeq, sequences
from cassim.graph.scene import Dots, Label, Stroke
from cassim.graph.zoom import parse_window_value, window_text

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs
    from cassim.graph.sampling import Viewport
    from cassim.graph.scene import Shape

DIFFEQ, SEQUENCE = "diffeq", "sequence"
KINDS = (DIFFEQ, SEQUENCE)
DIFFEQ_SPAN = (-10.0, 10.0, 0.1)  # Plot Start, Plot End and Plot Step (R12-AF6)
SEQUENCE_SPAN = (1.0, 99.0, 1.0)  # 1≤n≤99 nstep=1 (R12-AF1)
_LONE_Y = re.compile(r"(?<![\w.])y(?![\w(])")
_METHODS = ((diffeq.EULER, "Euler"), (diffeq.RUNGE_KUTTA, "Runge-Kutta"))
_FIELDS = ((diffeq.FIELD_NONE, "None"), (diffeq.FIELD_SLOPE, "Slope"), ("direction", "Direction"))

type TracePoint = tuple[float, float, float]  # the parameter (t, θ, n or x), then x and y


def number_of(entry: FunctionEntry) -> int:
    return int(entry.name[1:])


def prompts(entry: FunctionEntry) -> tuple[str, ...]:
    """What the entry shows before each box (R12-AF1, AF6)."""
    if entry.kind == SEQUENCE:
        return f"{entry.name}(n) =", "Initial terms:="
    y = f"y{number_of(entry)}"
    return f"{y}' =", "x₀ =", f"{y}₀ ="


# ---- entering -------------------------------------------------------------------------------


def numbers(text: str) -> tuple[float, ...]:
    """Numbers typed with commas between them, `1,1` or `0.5,2π`."""
    return tuple(parse_window_value(part) for part in text.split(",") if part.strip())


def read(graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    """Take in what was typed (not yet compiled): why it will not do, or nothing."""
    if not texts[0]:
        return f"Enter an expression for {prompts(entry)[0].removesuffix(' =')}."
    entry.start, entry.initial, entry.uses = None, (), ()
    read_boxes = _read_sequence if entry.kind == SEQUENCE else _read_diffeq
    return read_boxes(graphs, entry, texts)


def _read_sequence(_graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    try:
        _, entry.uses = sequences.read_rule(number_of(entry), texts[0])
    except sequences.SequenceError as error:
        return str(error)
    try:
        entry.initial = numbers(texts[1])
    except ValueError:
        return "Initial terms: enter numbers with commas between them, such as 1,1."
    needed = sequences.terms_needed(number_of(entry), entry.uses)
    if len(entry.initial) < needed:
        return f"This sequence needs {needed} initial term{'s' if needed > 1 else ''}."
    return ""


def _read_diffeq(graphs: Graphs, entry: FunctionEntry, texts: list[str]) -> str:
    y = f"y{number_of(entry)}"
    if _LONE_Y.search(texts[0]) and not graphs.session.is_defined("y"):
        return f"Type {y} in place of y."
    if bool(texts[1]) != bool(texts[2]):
        return f"Enter both x₀ and {y}₀, or neither for the slope field alone."
    if texts[1]:
        try:
            entry.start = parse_window_value(texts[1]), parse_window_value(texts[2])
        except ValueError:
            return f"x₀ and {y}₀ must be numbers."
    return ""


def compiled_as(entry: FunctionEntry) -> tuple[str, str]:
    """What the engine compiles for the entry, and its arguments after x or n."""
    if entry.kind == DIFFEQ:
        return entry.expression, f"y{number_of(entry)}"
    text, uses = sequences.read_rule(number_of(entry), entry.expression)
    return text, sequences.argument_names(uses)


def sequence_terms(graphs: Graphs, entry: FunctionEntry) -> list[tuple[int, float]]:
    """A sequence's terms that have a value, each `nstep`-th from its first."""
    rules = {
        number_of(other): sequences.Rule(
            other.relation, other.uses, other.initial, int(other.span[0]), int(other.span[1])
        )
        for other in graphs.functions
        if other.kind == SEQUENCE and other.relation is not None
    }
    if number_of(entry) not in rules:
        return []
    found = sequences.terms(rules, number_of(entry))
    return [(n, value) for n, value in found[:: max(1, int(entry.span[2]))] if value is not None]


def define_sequences(graphs: Graphs) -> None:
    """Store each sequence's terms in the Problem, so `u1(5)` works in the Calculator within
    its n, as on the device (R12-AF4). Only when they have changed."""
    for entry in graphs.functions:
        if entry.kind != SEQUENCE or entry.relation is None:
            continue
        low, high, _ = entry.span
        every = dict(_each_term(graphs, entry))
        texts = []
        for n in range(int(low), int(high) + 1):
            value = every.get(n)
            if value is None:
                break
            whole = value == int(value) and abs(value) < 1e15  # noqa: PLR2004 (exact)
            texts.append(str(int(value)) if whole else repr(value).replace("e", "ᴇ"))
        if not texts:
            continue
        place = "n" if low == 1 else f"n-({int(low) - 1})"
        line = f"{entry.name}(n):={{{','.join(texts)}}}[{place}]"
        if line == entry.stored:
            continue
        entry.stored = line
        if isinstance(graphs.session, RemoteSession):
            graphs.session.outbox.append(graph_calc_op(-1, line))
        else:
            graphs.session.eval(line)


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
    if entry.relation is None:
        return ()
    window, width, height = viewport.window, viewport.width, viewport.height
    if entry.kind == SEQUENCE:
        # separate dots, the initial terms' with a green edge
        points = sequence_terms(graphs, entry)
        size = 4 + 2 * stroke.width
        first = int(entry.span[0]) + len(entry.initial)
        given = tuple(window.to_screen(n, v, width, height) for n, v in points if n < first)
        dots = tuple(window.to_screen(n, v, width, height) for n, v in points)
        found: list[Shape] = [Dots(given, "graph_green", size + 3)] if given else []
        return (*found, Dots(dots, stroke.colour, size)) if dots else ()
    how = entry.solving
    found = []
    if how.field == diffeq.FIELD_SLOPE:
        found += diffeq.slope_field(entry.relation, viewport, how.resolution, Stroke("axis", 1))
    if entry.start is not None:
        points = diffeq.solution(entry.relation, entry.start, entry.span, how)
        found += diffeq.curve(points, viewport, stroke)
        x, y = window.to_screen(*entry.start, width, height)
        if 0 <= x <= width and 0 <= y <= height:
            found.append(Dots(((x, y),), stroke.colour, 6))
            found.append(Label(x + 3, y + 2, f"y{number_of(entry)}_1", 13, stroke.colour))
    return tuple(found)


# ---- tracing --------------------------------------------------------------------------------


def trace_points(graphs: Graphs, entry: FunctionEntry) -> list[TracePoint]:
    """The points a trace visits on a parametric or polar graph, a sequence or a differential
    equation's solution, in order; none for any other entry."""
    from cassim.devices.nspire.pages.graphs import PARAMETRIC, POLAR  # noqa: PLC0415

    if entry.kind == SEQUENCE:
        return [(float(n), float(n), value) for n, value in sequence_terms(graphs, entry)]
    if entry.kind == DIFFEQ:
        if entry.relation is None or entry.start is None:
            return []
        points = diffeq.solution(entry.relation, entry.start, entry.span, entry.solving)
        return [(x, x, y) for x, y in points]
    if entry.kind not in (PARAMETRIC, POLAR) or not entry.drawn:
        return []
    low, high, step = entry.span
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
