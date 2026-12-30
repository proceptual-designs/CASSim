"""The Graphs page's Actions menu (FR-GRAPH-007), without Flet: Attributes, Text, Coordinates and
Equations, Calculate, Hide/Show, Select Region, and dragging points, text and labels (emulator
check 6, run 7: R7-B2, R7-B8 and R7-B10; run 8: R8-B2, R8-B5, R8-B7 and R8-FU-3). A curve's own
drag is in `graph_drag`.

Attributes keep, for each function, the rows the device's attribute panel shows: line weight,
line style, label style, continuous or discrete, and for a discrete graph its step and number of
points. CASSim asks for them in a dialog rather than the device's panel of icons. Text,
coordinate labels and Calculate results are text objects at a point in graph units, so they stay
where they were put when the window moves. A kept point, text or a curve's label can be dragged
to move it. A graph's label shows from the start, in label style 3 (R8-B2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from itertools import combinations
from typing import TYPE_CHECKING, Any

from cassim.core.errors import TIError
from cassim.core.parser import parse_expression
from cassim.device.wizard import Field, Wizard
from cassim.graph.sampling import Viewport

if TYPE_CHECKING:
    from collections.abc import Mapping

    from cassim.devices.nspire.pages.graph_analyze import AnalysisObject
    from cassim.devices.nspire.pages.graphs import FunctionEntry, Graphs

WEIGHTS = ("Thin", "Medium", "Thick")
WEIGHT_PIXELS = (2.0, 3.0, 4.5)  # CASSim's thin is the width it always drew
STYLES = ("Continuous", "Dotted", "Dashed")
LABEL_STYLES = 5  # f1; f1(x); f1(x)=x+1; y=f1(x); y=x+1
DEFAULT_LABEL_STYLE = 3  # the device starts on 3/5
DEFAULT_POINTS = 25
NEAR_PIXELS = 8.0  # how close a tap must be to a curve or an object to take it
POINT_REACH = 2 * NEAR_PIXELS  # and a drag to a kept point
# how near the right and lower edges of the plot a dragged label's corner may go
LABEL_EDGE = (40.0, 20.0)

# A graph's Color choices: the theme's graph colours, which its numbers go through
COLOURS = (
    ("graph_blue", "Blue"),
    ("graph_red", "Red"),
    ("ink", "Text colour"),
    ("graph_magenta", "Magenta"),
    ("graph_green", "Green"),
    ("graph_orange", "Orange"),
    ("graph_brown", "Brown"),
)

# Set conditions: what a color expression's value picks, 1 to 15 (run 8, R8-FU-3): blues, green,
# brown, magenta, red, orange, yellow, white (the paper, so unseen), then greys to black
CONDITION_COLOURS = (
    "graph_blue",
    "graph_blue",
    "graph_cyan",
    "graph_green",
    "graph_brown",
    "graph_magenta",
    "graph_red",
    "graph_orange",
    "graph_yellow",
    "paper",
    "grid",
    "grid",
    "axis",
    "axis",
    "ink",
)
_CONDITIONS = ("show_when", "line_colour", "fill_colour")


@dataclass
class Attributes:
    """One function's attributes, as the device's panel lists them."""

    weight: int = 0  # index into WEIGHTS
    style: int = 0  # index into STYLES
    label: int = DEFAULT_LABEL_STYLE  # 1 to 5
    discrete: bool = False
    points: int = DEFAULT_POINTS
    step: float | None = None  # None: the window's width over (points + 1)
    colour: str = ""  # a theme colour chosen from the graph's menu; empty: its number's
    pinned: bool = False  # the menu's Pin: a drag does not move it
    joined: bool = False  # a sequence's or custom plot's points are connected
    web: bool = False  # a sequence is a web plot, not a time plot (`graph_curves.web_points`)
    # Set conditions: expressions in the Problem's variables; empty: no condition
    show_when: str = ""
    line_colour: str = ""
    fill_colour: str = ""

    def dump(self) -> dict[str, Any]:
        conditions = {name: getattr(self, name) for name in _CONDITIONS if getattr(self, name)}
        return {
            **conditions,
            "weight": self.weight,
            "style": self.style,
            "label": self.label,
            "discrete": self.discrete,
            "points": self.points,
            "step": self.step,
            "colour": self.colour,
            "pinned": self.pinned,
            **({"joined": True} if self.joined else {}),
            **({"web": True} if self.web else {}),
        }

    @classmethod
    def load(cls, data: object) -> Attributes:
        found = cls()
        if not isinstance(data, dict):
            return found
        found.weight = _index(data.get("weight"), len(WEIGHTS))
        found.style = _index(data.get("style"), len(STYLES))
        label = data.get("label")
        if isinstance(label, int) and not isinstance(label, bool) and 1 <= label <= LABEL_STYLES:
            found.label = label
        found.discrete = data.get("discrete") is True
        points = data.get("points")
        if isinstance(points, int) and not isinstance(points, bool) and 1 <= points <= 1000:  # noqa: PLR2004
            found.points = points
        step = data.get("step")
        if isinstance(step, int | float) and not isinstance(step, bool) and step > 0:
            found.step = float(step)
        colour = data.get("colour")
        found.colour = colour if colour in dict(COLOURS) else ""
        found.pinned = data.get("pinned") is True
        found.joined, found.web = data.get("joined") is True, data.get("web") is True
        for name in _CONDITIONS:
            text = data.get(name)
            setattr(found, name, text if isinstance(text, str) else "")
        return found


def _index(value: object, count: int) -> int:
    ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value < count
    return int(value) if ok else 0


@dataclass
class TextObject:
    """Text on the page at (x, y) in graph units: typed with Text, a point's coordinates from
    Coordinates and Equations, or a value from Calculate."""

    x: float
    y: float
    text: str
    pinned: bool = False

    def dump(self) -> dict[str, Any]:
        found: dict[str, Any] = {"x": self.x, "y": self.y, "text": self.text}
        return {**found, "pinned": True} if self.pinned else found

    @classmethod
    def load(cls, data: object) -> TextObject | None:
        if not isinstance(data, dict):
            return None
        x, y, text = data.get("x"), data.get("y"), data.get("text")
        numbers = all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in (x, y)
        )
        if not numbers or not isinstance(text, str):
            return None
        pinned = data.get("pinned") is True
        return cls(float(x), float(y), text, pinned)  # ty: ignore[invalid-argument-type]


# ---- labels ---------------------------------------------------------------------------------


def label_latex(entry: FunctionEntry, style: int, body: str | None = None) -> str:
    """A graph's typeset label in its label style (R7-B8), drawn as soon as the graph is entered
    (R8-B2: `f1(x)=x²`, style 3 of 5); `body` in place of its function (a held curve's, R9-G2)."""
    name = rf"\mathbf{{{entry.name}}}"
    latex = entry.latex if body is None else body
    if entry.kind == "sequence":  # `u1(n)=…` (emulator run 12, R12-AF1)
        styles = {1: name, 2: f"{name}(n)", 4: f"y={name}(n)", 5: f"y={latex}"}
        return styles.get(style, f"{name}(n)={latex}")
    if entry.kind != "function":  # named, or not, where it is made (`graphs.curve_latex`)
        return latex
    return {
        1: name,
        2: f"{name}(x)",
        4: f"y={name}(x)",
        5: f"y={latex}",
    }.get(style, f"{name}(x)={latex}")


def label_text(entry: FunctionEntry, style: int) -> str:
    """A graph's label in each of the five label styles (R7-B8)."""
    name, expression = entry.name, entry.expression
    return {
        1: name,
        2: f"{name}(x)",
        3: f"{name}(x)={expression}",
        4: f"y={name}(x)",
        5: f"y={expression}",
    }.get(style, f"{name}(x)={expression}")


# ---- hit testing ----------------------------------------------------------------------------


def _viewport(graphs: Graphs) -> Viewport:
    width, height = graphs.viewport_size
    return Viewport(graphs.window, width, height)


def curve_at(
    graphs: Graphs, x: float, y: float, near: float = NEAR_PIXELS, *, hidden: bool = False
) -> int | None:
    """The plotted function whose curve passes within `near` pixels of screen point (x, y),
    measured to its line (`graph_pick`); with `hidden`, a hidden one too (Hide/Show)."""
    from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

    reach = replace(graph_pick.MOUSE, curve=near)
    want = graph_pick.Want(frozenset((graph_pick.CURVE,)), hidden=hidden)
    found = graph_pick.pick(graphs, x, y, reach, want)
    return None if found is None else int(found.which)


def text_at(graphs: Graphs, x: float, y: float) -> int | None:
    """The text object under screen point (x, y), or within a few pixels of it."""
    from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

    want = graph_pick.Want(frozenset((graph_pick.TEXT,)))
    found = graph_pick.pick(graphs, x, y, graph_pick.MOUSE, want)
    return None if found is None else int(found.which)


# ---- dragging what is on the plot ------------------------------------------------------------
#
# A drag that starts on a kept point, a piece of text or a curve's label moves it; anywhere else
# it moves the plane, also on a curve. The device translates a function whose curve is dragged
# (R7-B2); CASSim does not (Simon, 2026-11-29): a pan that happened to start on a curve rewrote
# the function.


def _graph_point(graphs: Graphs, x: float, y: float) -> tuple[float, float]:
    """Screen point (x, y) in graph units."""
    width, height = graphs.viewport_size
    window = graphs.window
    return (
        window.x_min + x * (window.x_max - window.x_min) / width,
        window.y_max - y * (window.y_max - window.y_min) / height,
    )


def kept_points(graphs: Graphs) -> list[tuple[int, float, float]]:
    """The kept points at one x (a traced point or a dy/dx), which a drag can slide along their
    curve: each one's index in `graphs.objects` and where it is on the screen. Points that are
    worked out (a zero, a maximum) do not move, so they are left out."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    viewport = _viewport(graphs)
    found = []
    for index, item in enumerate(graphs.objects):
        if len(item.bounds) != 1:
            continue
        outcome = graph_analyze.result(graphs, item)
        if outcome is None or outcome.point is None:
            continue
        sx, sy = viewport.window.to_screen(*outcome.point, viewport.width, viewport.height)
        found.append((index, sx, sy))
    return found


def point_at(graphs: Graphs, x: float, y: float) -> int | None:
    """The kept point that can be dragged within reach of screen point (x, y)."""
    from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

    want = graph_pick.Want(frozenset((graph_pick.POINT,)), fixed_points=False)
    found = graph_pick.pick(graphs, x, y, graph_pick.MOUSE, want)
    return None if found is None else int(found.which)


def move_point(graphs: Graphs, index: int, x: float, y: float) -> None:
    """Slide kept point `index` along its curve to screen x; a free one goes to (x, y)."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    if not 0 <= index < len(graphs.objects):
        return
    item = graphs.objects[index]
    if graph_analyze.is_free(graphs, item):
        width, height = graphs.viewport_size
        place = _graph_point(graphs, max(0.0, min(x, width)), max(0.0, min(y, height)))
        moved = replace(item, bounds=place)
        if graph_analyze.result(graphs, moved) is not None:  # a slope, where its graph has one
            graphs.objects[index] = _label_with_it(graphs, item, moved)
        return
    if len(item.bounds) != 1:
        return
    width, _ = graphs.viewport_size
    gx, _ = _graph_point(graphs, max(0.0, min(x, width)), 0)  # not off the plot
    moved = graph_analyze.AnalysisObject(item.kind, item.names, (gx,), item.label, item.place)
    outcome = graph_analyze.result(graphs, moved)
    if outcome is None or outcome.point is None or not math.isfinite(outcome.point[1]):
        return  # no value there (root x left of 0): the point stays, and can still be dragged
    before = graph_analyze.result(graphs, item)
    if item.place is not None and before is not None and before.point is not None:
        # a point dragged takes its label with it (R9-J2)
        (px, py), (bx, by) = outcome.point, before.point
        moved = replace(moved, place=(item.place[0] + px - bx, item.place[1] + py - by))
    graphs.objects[index] = moved


# ---- Redefine ----------------------------------------------------------------------------------
#
# Click a point, then a graph: the point moves onto it, and where two graphs cross it becomes
# their intersection (emulator run 8, R8-FU-3 (c)). It then belongs to what it was moved to.


def object_place(graphs: Graphs, index: int) -> tuple[float, float] | None:
    """Where kept point `index` is on the screen, or None if it is not a point."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    if not 0 <= index < len(graphs.objects):
        return None
    outcome = graph_analyze.result(graphs, graphs.objects[index])
    if outcome is None or outcome.point is None:
        return None
    if outcome.line is not None or outcome.chord is not None:
        return None
    view = _viewport(graphs)
    return view.window.to_screen(*outcome.point, view.width, view.height)


def redefine_click(graphs: Graphs, x: float, y: float) -> None:
    """A click with Redefine on: the point to move (a click on none does nothing), then where it
    goes."""
    state = graphs.tools
    if state.redefined is None or object_place(graphs, state.redefined) is None:
        state.redefined = _point_near(graphs, x, y)
        return
    item = graphs.objects[state.redefined]
    moved = _redefined(graphs, item, x, y)
    if moved is None:
        return
    graphs.remember()
    graphs.objects[state.redefined] = _label_with_it(graphs, item, moved)
    state.redefined = None


def _point_near(graphs: Graphs, x: float, y: float) -> int | None:
    from cassim.devices.nspire.pages import graph_pick  # noqa: PLC0415

    reach = replace(graph_pick.MOUSE, point=POINT_REACH)
    want = graph_pick.Want(frozenset((graph_pick.POINT,)))
    found = graph_pick.candidates(graphs, x, y, reach, want)
    found = [target for target in found if object_place(graphs, int(target.which)) is not None]
    return int(min(found, key=graph_pick.Target.key).which) if found else None


def _redefined(graphs: Graphs, item: AnalysisObject, x: float, y: float) -> AnalysisObject | None:
    """`item` on the graph at screen point (x, y), or where two cross there; on neither, a free
    point there (emulator run 14, R14-BZ1). A slope stays its graph's, at the free point's x
    (check 6 run 15, CJ5)."""
    from cassim.devices.nspire.pages import graph_analyze, graph_pick  # noqa: PLC0415

    reach = replace(graph_pick.MOUSE, curve=NEAR_PIXELS)
    want = graph_pick.Want(frozenset((graph_pick.CURVE,)), functions=True)
    near = sorted(graph_pick.candidates(graphs, x, y, reach, want), key=graph_pick.Target.key)
    names = [graphs.functions[int(target.which)].name for target in near]
    kept = graph_analyze.AnalysisObject
    if not names:
        place = _graph_point(graphs, x, y)
        if item.kind != "dydx":
            return kept(graph_analyze.FREE, (), place, item.label)
        moved = replace(item, bounds=place, place=None)
        free = graph_analyze.is_free(graphs, moved)
        return moved if free and graph_analyze.result(graphs, moved) is not None else None
    if item.kind != "dydx":  # a slope belongs to one graph
        for pair in combinations(names, 2):
            crossing = _crossing(graphs, pair, x)
            if crossing is not None:
                return replace(crossing, label=item.label)
    kind = "dydx" if item.kind == "dydx" else "point"
    for name in names:
        moved = kept(kind, (name,), (_graph_point(graphs, x, y)[0],), item.label)
        if graph_analyze.result(graphs, moved) is not None:
            return moved
    return None


def _crossing(graphs: Graphs, pair: tuple[str, str], x: float) -> AnalysisObject | None:
    """The intersection of two graphs near screen x. Its bounds are as wide as still give that
    crossing, so that the point keeps to it when a slider moves the graphs."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    def between(reach: float) -> tuple[AnalysisObject, tuple[float, float] | None]:
        low, high = (_graph_point(graphs, x + side * reach, 0)[0] for side in (-1, 1))
        found = graph_analyze.AnalysisObject("intersection", pair, (low, high))
        outcome = graph_analyze.result(graphs, found)
        return found, None if outcome is None else outcome.point

    reach = POINT_REACH
    nearest, point = between(reach)
    if point is None:
        return None
    width, _ = graphs.viewport_size
    while reach < width:
        reach *= 2
        wider, same = between(reach)
        if same is None or not math.isclose(same[0], point[0], rel_tol=1e-6, abs_tol=1e-6):
            break
        nearest = wider
    return nearest


def _label_with_it(graphs: Graphs, item: AnalysisObject, moved: AnalysisObject) -> AnalysisObject:
    """`moved`, its label as far from the point as it was dragged from `item` (R9-J2)."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    before, after = (graph_analyze.result(graphs, each) for each in (item, moved))
    if item.place is None or before is None or after is None:
        return moved
    if before.point is None or after.point is None:
        return moved
    (bx, by), (ax, ay) = before.point, after.point
    return replace(moved, place=(item.place[0] + ax - bx, item.place[1] + ay - by))


def move_point_label(graphs: Graphs, index: int, x: float, y: float) -> None:
    """Put the label of kept point `index` with its corner at screen point (x, y), kept on the
    plot. It stays at that place in graph units when its point moves because a function
    changed (R9-J1), and goes with the point when the point is dragged (R9-J2)."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    viewport = _viewport(graphs)
    for found, _, _, _ in graph_analyze.point_labels(graphs, viewport):
        if found == index:
            x = max(0.0, min(x, viewport.width - LABEL_EDGE[0]))
            y = max(0.0, min(y, viewport.height - LABEL_EDGE[1]))
            place = _graph_point(graphs, x, y)
            graphs.objects[index] = replace(graphs.objects[index], label=None, place=place)
            return


def move_text(graphs: Graphs, index: int, x: float, y: float) -> None:
    """Put text `index` at screen point (x, y)."""
    if 0 <= index < len(graphs.texts):
        graphs.texts[index].x, graphs.texts[index].y = _graph_point(graphs, x, y)


def place_label(graphs: Graphs, name: str, x: float, y: float) -> None:
    """Put the label of function `name` at screen point (x, y). It keeps that place in graph
    units, so it moves with the plane; out of the window it goes back beside its curve."""
    if any(entry.name == name for entry in graphs.functions):
        # kept on the plot: dragged past an edge it jumped back beside its curve
        width, height = graphs.viewport_size
        x = max(0.0, min(x, width - LABEL_EDGE[0]))
        y = max(0.0, min(y, height - LABEL_EDGE[1]))
        graphs.label_places[name] = _graph_point(graphs, x, y)


# ---- the tools ------------------------------------------------------------------------------


def attributes_wizard(entry: FunctionEntry, found: Attributes) -> Wizard:
    """Attributes for one graph, row for row as the device's panel has them (R7-B8)."""

    def choices(labels: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
        return tuple((str(index), label) for index, label in enumerate(labels))

    if entry.compiled is None:  # not a function: how its line is drawn
        fields = (
            Field("weight", "Line weight", str(found.weight), choices=choices(WEIGHTS)),
            Field("style", "Line style", str(found.style), choices=choices(STYLES)),
        )
        if entry.kind in ("sequence", "custom"):  # emulator run 14, R14-CA5
            joined = choices(("Points are not connected", "Points are connected"))
            fields += (Field("joined", "Points", str(int(found.joined)), choices=joined),)
        if entry.kind == "sequence":
            kinds = choices(("Time plot", "Web plot"))
            fields += (Field("web", "Plot type", str(int(found.web)), choices=kinds),)
        return Wizard(f"Attributes: graph {entry.name}", fields)
    labels = tuple(f"{n}: {label_text(entry, n)}" for n in range(1, LABEL_STYLES + 1))
    return Wizard(
        f"Attributes: graph {entry.name}",
        (
            Field("weight", "Line weight", str(found.weight), choices=choices(WEIGHTS)),
            Field("style", "Line style", str(found.style), choices=choices(STYLES)),
            Field(
                "label",
                "Label style",
                str(found.label),
                choices=tuple((str(n), labels[n - 1]) for n in range(1, LABEL_STYLES + 1)),
            ),
            Field(
                "discrete",
                "Continuous or discrete",
                "1" if found.discrete else "0",
                choices=(("0", "Graph is continuous"), ("1", "Graph is discrete")),
            ),
            Field("points", "Number of points (discrete)", str(found.points)),
        ),
    )


def attributes_problems(entry: FunctionEntry, values: Mapping[str, str]) -> list[str]:
    """What is wrong with the Attributes dialog's fields, shown before it closes."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    if values.get("web") == "1" and not graph_curves.has_web(entry):
        name = entry.name
        return [f"A web plot needs {name}(n) from {name}(n-1) alone, without n in the rule."]
    try:
        points = int(values.get("points", str(DEFAULT_POINTS)))
    except ValueError:
        return ["Number of points must be a whole number."]
    if not 1 <= points <= 1000:  # noqa: PLR2004
        return ["Number of points must be from 1 to 1000."]
    return []


def apply_attributes(graphs: Graphs, name: str, values: Mapping[str, str]) -> list[str]:
    """Keep the attributes a dialog gave (and a discrete step loaded with the document); the
    problems instead, if a field will not do."""
    entry = next((each for each in graphs.functions if each.name == name), None)
    problems = [] if entry is None else attributes_problems(entry, values)
    if problems:
        return problems
    found = graphs.attributes.get(name, Attributes())
    graphs.attributes[name] = replace(
        found,
        weight=_index(_int(values.get("weight")), len(WEIGHTS)),
        style=_index(_int(values.get("style")), len(STYLES)),
        label=min(max(_int(values.get("label")) or found.label, 1), LABEL_STYLES),
        discrete=values.get("discrete", str(int(found.discrete))) == "1",
        points=int(values.get("points", str(found.points))),
        joined=values.get("joined", str(int(found.joined))) == "1",
        web=values.get("web", str(int(found.web))) == "1",
    )
    return []


def conditions_wizard(entry: FunctionEntry, found: Attributes) -> Wizard:
    """Set conditions for one graph (R8-FU-3): each box is an expression or left empty."""
    return Wizard(
        f"Conditional attributes: graph {entry.name}",
        (
            Field("show_when", "Show when", found.show_when, optional=True),
            Field("line_colour", "Line color", found.line_colour, optional=True),
            Field("fill_colour", "Fill color", found.fill_colour, optional=True),
        ),
        message=(
            "Show when is a test, such as a>0. A color is a number, or an expression for one: "
            "1 and 2 blue, 3 light blue, 4 green, 5 brown, 6 magenta, 7 red, 8 orange, "
            "9 yellow, 10 white, 11 to 14 gray, 15 black."
        ),
        check=_condition_problems,
    )


def _condition_problems(values: Mapping[str, str]) -> list[str]:
    """What is wrong with the conditions typed, one line a box (emulator run 14, R14-BW4)."""
    labels = {"show_when": "Show when", "line_colour": "Line color", "fill_colour": "Fill color"}
    found = []
    for name, label in labels.items():
        if text := values.get(name, ""):
            try:
                parse_expression(text)
            except TIError:
                found.append(f"{label}: {text} is not a complete expression")
    return found


def apply_conditions(graphs: Graphs, name: str, values: Mapping[str, str]) -> None:
    """Keep the conditions a dialog gave; an empty box takes its condition away."""
    given = {key: values.get(key, "").strip() for key in _CONDITIONS}
    graphs.attributes[name] = replace(graphs.attributes.get(name, Attributes()), **given)


def withheld(graphs: Graphs, name: str) -> bool:
    """Whether a graph's Show when is false now. One that is neither true nor false (`x>0`, or a
    variable with no value) leaves the graph shown (R8-B5)."""
    found = graphs.attributes.get(name)
    if found is None or not found.show_when:
        return False
    return graphs.list_values(_test(found.show_when), ask=True) == (0,)


def condition_colour(graphs: Graphs, name: str, *, fill: bool = False) -> str:
    """The colour a graph's Line color or Fill color comes to now; empty without one, or when
    its value is not a whole number from 1 to 15."""
    found = graphs.attributes.get(name)
    text = "" if found is None else found.fill_colour if fill else found.line_colour
    if not text:
        return ""
    numbers = graphs.list_values(_listed(text), ask=True)
    value = numbers[0] if len(numbers) == 1 else None
    if value is None or value != int(value) or not 1 <= value <= len(CONDITION_COLOURS):
        return ""
    return CONDITION_COLOURS[int(value) - 1]


def ask_conditions(graphs: Graphs) -> None:
    """In the browser, ask the engine for the conditions whose variables have changed."""
    for entry in graphs.functions:
        withheld(graphs, entry.name)
        condition_colour(graphs, entry.name)
        condition_colour(graphs, entry.name, fill=True)


def _test(text: str) -> str:
    return f"{{when({text},1,0)}}"


def _listed(text: str) -> str:
    return f"{{{text}}}"


def _int(text: str | None) -> int:
    try:
        return int(text or "")
    except ValueError:
        return 0


def coordinates_text(graphs: Graphs, x: float, y: float) -> str | None:
    """What Coordinates and Equations labels at screen point (x, y): a kept or analysed point's
    coordinates (R7-B10); None if nothing is there. A function's curve gets nothing (R8-B7)."""
    from cassim.devices.nspire.pages import graph_analyze, graph_pick  # noqa: PLC0415
    from cassim.devices.nspire.pages.graph_tools import coordinate_text  # noqa: PLC0415

    want = graph_pick.Want(frozenset((graph_pick.POINT,)))
    found = graph_pick.pick(graphs, x, y, graph_pick.MOUSE, want)
    if found is None:
        return None
    outcome = graph_analyze.result(graphs, graphs.objects[int(found.which)])
    if outcome is None or outcome.point is None:
        return None
    px, py = outcome.point
    digits = graphs.label_digits
    return f"({coordinate_text(px, digits)}, {coordinate_text(py, digits)})"


def _region_graphs(
    graphs: Graphs, across: tuple[float, float], up: tuple[float, float]
) -> set[tuple[str, str]]:
    """The shown graphs a rectangle touches."""
    from cassim.devices.nspire.pages import graph_curves  # noqa: PLC0415

    (left, right), (bottom, top) = across, up

    def inside(x: float, y: float) -> bool:
        return left <= x <= right and bottom <= y <= top

    found: set[tuple[str, str]] = set()
    samples = 60
    for entry in graphs.functions:
        if not graphs.shown(entry):
            continue
        if entry.compiled is None:
            if any(inside(*point) for point in graph_curves.drawn_points(graphs, entry)):
                found.add(("graph", entry.name))
            continue
        values = []
        for n in range(samples + 1):
            gx = left + (right - left) * n / samples
            try:
                values.append(float(entry.compiled(gx)))
            except ArithmeticError, TypeError, ValueError:
                continue
        values = [value for value in values if math.isfinite(value)]
        # in the box, or crossing it between two samples
        if any(bottom <= v <= top for v in values) or (
            values and min(values) < bottom and max(values) > top
        ):
            found.add(("graph", entry.name))
    return found


def region_objects(
    graphs: Graphs, corner: tuple[float, float], other: tuple[float, float]
) -> set[tuple[str, str]]:
    """What Select > Region takes with the rectangle from `corner` to `other` (graph units):
    every whole object it touches, a graph whose curve crosses it, text any part of which it
    overlaps, a kept point in it (R8-FU-3, R9-B5), and a curve's label alone when the
    rectangle touches the label but not its curve (R9-B5)."""
    from cassim.devices.nspire.pages import graph_analyze, graph_pick  # noqa: PLC0415

    left, right = sorted((corner[0], other[0]))
    bottom, top = sorted((corner[1], other[1]))

    def inside(x: float, y: float) -> bool:
        return left <= x <= right and bottom <= y <= top

    found = _region_graphs(graphs, (left, right), (bottom, top))
    width, height = graphs.viewport_size
    (ax, ay), (bx, by) = (graphs.window.to_screen(*p, width, height) for p in (corner, other))
    rectangle = (min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
    for index in range(len(graphs.texts)):
        if _overlaps(graph_pick.text_box(graphs, index)[0], rectangle):
            found.add(("text", str(index)))
    for name, box in graphs.label_boxes.items():
        if ("graph", name) not in found and _overlaps(box, rectangle):
            found.add(("label", name))
    for index, item in enumerate(graphs.objects):
        outcome = graph_analyze.result(graphs, item)
        if outcome is not None and outcome.point is not None and inside(*outcome.point):
            found.add(("point", str(index)))
    return found


def _overlaps(
    box: tuple[float, float, float, float], other: tuple[float, float, float, float]
) -> bool:
    """Whether two screen boxes (left, top, width, height) share any part."""
    return (
        box[0] <= other[0] + other[2]
        and other[0] <= box[0] + box[2]
        and box[1] <= other[1] + other[3]
        and other[1] <= box[1] + box[3]
    )


def marked_points(graphs: Graphs) -> list[tuple[float, float]]:
    """The points on the page that Coordinates and Equations can label."""
    from cassim.devices.nspire.pages import graph_analyze  # noqa: PLC0415

    return graph_analyze.marked_points(graphs)


def calculate(graphs: Graphs, index: int) -> None:
    """Calculate on a text object: its text worked out in the Problem (R7-B10: `12` gives 12),
    shown beside it. In the browser the engine works it out, and the answer is placed when its
    reply comes back (`Graphs.update`)."""
    from cassim.device.engine import RemoteSession, graph_calc, graph_calc_op  # noqa: PLC0415

    if not 0 <= index < len(graphs.texts):
        return
    session = graphs.session
    line = graphs.texts[index].text
    if isinstance(session, RemoteSession):
        graphs.calculating.add(index)
        session.outbox.append(graph_calc_op(index, line))
        return
    place_calculation(graphs, index, graph_calc(session, index, line)["text"])


def place_calculation(graphs: Graphs, index: int, value: str | None) -> None:
    """Show Calculate's answer for text object `index` just after it (nothing if it did not
    work out)."""
    if value is None or not 0 <= index < len(graphs.texts):
        return
    item = graphs.texts[index]
    width = graphs.window.x_max - graphs.window.x_min
    graphs.texts.append(TextObject(item.x + width * 0.06 * len(item.text), item.y, value))
