"""Sliders on a Noether Graphs page (FR-GRAPH-005; emulator-graphs2 and graphs3, D16).

A slider sets a variable of the Problem. A function line with names that are neither x nor
defined offers to make a slider for each (`Create sliders`, every name ticked); OK makes them,
value 1 from -5 to 5, and draws the graph. Menu > 1 Actions > B Insert slider asks for one in
the Slider settings dialog, its variable `v1` (the next free vN). A slider's own menu has the
device's mouse list: Move, Settings..., Minimize, Animate, Delete. Delete all leaves the
sliders on the page, as the device does.

Guessed, to check on the emulator (simulator-todo AE): the automatic step is a tenth of the
range; the slider's place is a share of the plot. A value outside the range keeps the range, a
warning says so and no knob is drawn (emulator run 12, AE2).
Animate runs the value a step at a time to one end and back again until Stop animate (graphs3
D16: from 1 toward -5 and back); its pace is CASSim's. Style Vertical stands the track up, its
maximum at the top and its ends to the left (run 14, R14-CB2). Not built: Move by keys or menu.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any, TypeGuard

from cassim.core.ast import Name, Node
from cassim.core.builtin_names import is_builtin
from cassim.core.parser import parse_expression
from cassim.core.settings import variable_key
from cassim.device.engine import RemoteSession
from cassim.device.keys import Binding
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.dialect.numbers import decimal_text
from cassim.devices.nspire.pages.graph_axis import DIGITS
from cassim.graph.zoom import parse_window_value

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import Graphs

DEFAULT_RANGE = (-5.0, 5.0)  # D16: Minimum -5, Maximum 5, Value 1
DEFAULT_VALUE = 1.0
DEFAULT_DIGITS = "float3"  # D16: Display Digits Float 3
# where a new slider goes, as shares of the plot: an offered one at the lower left, an inserted
# one at the top right (graphs2 D16). A later one goes in the same place, over the one before:
# the device does not stack them (emulator run 12, AE5)
SPOTS = {"offer": (0.03, 0.64), "insert": (0.62, 0.04)}  # above the » opener
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*$")
# names that are not variables a slider could set
_NOT_VARIABLES = frozenset(
    {"x", "pi", "π", "ⅇ", "ⅈ", "∞", "infinity", "true", "false", "ans", "undef"}
)


@dataclass
class Slider:
    """One slider: its variable and the Slider settings dialog's values."""

    variable: str
    value: float = DEFAULT_VALUE
    minimum: float = DEFAULT_RANGE[0]
    maximum: float = DEFAULT_RANGE[1]
    step: float | None = None  # None: Automatic
    digits: str = DEFAULT_DIGITS
    minimized: bool = False
    show_variable: bool = True
    show_scale: bool = True
    vertical: bool = False  # Slider settings' Style
    place: tuple[float, float] = SPOTS["offer"]  # its top left, as shares of the plot
    # Animate: the step it moves by each tick, +1 or -1 strides; 0 while still (graphs3 D16)
    animating: int = 0
    # its variable has been deleted: `a =_`, with no knob (emulator run 13, T49)
    unset: bool = False
    # the variable's value as the Problem last wrote it, and under which settings: another page
    # changed it when this does. None after the slider's own change, whose text is to come.
    known: tuple[str, object] | None = None
    locked: bool = False  # its variable is: drawn in grey (emulator run 14, R14-BN5)
    asked: str = ""  # an exact value, `√(2)`, whose number the engine is asked for

    @property
    def inside(self) -> bool:
        """Whether the value is in the range: one outside has no knob (emulator run 12, AE2)."""
        return not self.unset and self.minimum <= self.value <= self.maximum

    @property
    def stride(self) -> float:
        """The step a drag moves in: the one set, or a tenth of the range (to check, AE1)."""
        return self.step or (self.maximum - self.minimum) / 10

    def snapped(self, value: float) -> float:
        """`value` kept in range and on a step from the minimum."""
        value = min(max(value, self.minimum), self.maximum)
        steps = round((value - self.minimum) / self.stride)
        return round(min(self.minimum + steps * self.stride, self.maximum), 12)


def value_text(value: float, digits: str = DEFAULT_DIGITS) -> str:
    """The value as the slider shows it: `1.` and `-4.` in Float 3, with the point a result
    has (graphs2 D16: `a =1.`, the scale `-5.` to `5.`)."""
    if not math.isfinite(value):
        return ""
    text = decimal_text(abs(Decimal(repr(value))), digits)
    return f"-{text}" if value < 0 and text.strip("0.") else text


def slider_names(expression: str, is_defined: Callable[[str], bool]) -> list[str]:
    """The names in a function line that a slider could set, in the order typed: not x, not a
    built-in or constant, not defined in the Problem (graphs2 D16: `a*x^2` offers `a`,
    `t^2` offers `t`). None for text that does not parse; its error comes when it is entered."""
    try:
        tree = parse_expression(expression)
    except Exception:
        return []
    found: list[str] = []
    for node in _nodes(tree):
        if not isinstance(node, Name):
            continue
        name = node.text
        if (
            name in found
            or name.casefold() in _NOT_VARIABLES
            or not _NAME.match(name)
            or is_builtin(name)
            or is_defined(name)
        ):
            continue
        found.append(name)
    return found


def _nodes(node: object) -> list[Node]:
    """Every node in a tree, parents first, left to right."""
    if isinstance(node, tuple | list):
        return [found for item in node for found in _nodes(item)]
    if not isinstance(node, Node):
        return []
    found: list[Node] = [node]
    for field in getattr(node, "__dataclass_fields__", {}):
        found.extend(_nodes(getattr(node, field)))
    return found


def uses(expression: str, variable: str) -> bool:
    """Whether a line mentions `variable` as a name."""
    try:
        tree = parse_expression(expression)
    except Exception:
        return False
    return any(isinstance(node, Name) and node.text == variable for node in _nodes(tree))


def find(graphs: Graphs, variable: str) -> Slider | None:
    return next((slider for slider in graphs.sliders if slider.variable == variable), None)


def next_variable(graphs: Graphs) -> str:
    """Insert slider's variable: `v1`, or the next vN that is neither defined nor a slider's."""
    n = 1
    while graphs.session.is_defined(f"v{n}") or find(graphs, f"v{n}") is not None:
        n += 1
    return f"v{n}"


def add(graphs: Graphs, slider: Slider) -> None:
    """Put a slider on the page and its value in the Problem."""
    graphs.sliders.append(slider)
    graphs.session.store_numbers({slider.variable: slider.value})


def set_value(graphs: Graphs, variable: str, value: float) -> None:
    """A slider moved: its value in the Problem, and every graph that uses it drawn again."""
    slider = find(graphs, variable)
    if slider is None:
        return
    if _is_locked(graphs, variable):
        graphs.slider_locked, slider.animating = variable, 0
        return
    slider.value = slider.snapped(value)
    slider.unset, slider.known, slider.asked = False, None, ""
    graphs.session.store_numbers({variable: slider.value})
    graphs.redraw_using(variable)


def assign(graphs: Graphs, variable: str, part: str, value: float) -> bool:
    """A number typed over a slider's value, minimum or maximum. A value is kept as typed, off
    the steps or outside the range too, with the warning of Slider settings (run 12, AE2).
    False for an end past the other."""
    slider = find(graphs, variable)
    if slider is None:
        return False
    if part != "value":
        low = value if part == "minimum" else slider.minimum
        high = value if part == "maximum" else slider.maximum
        if not low < high:
            return False
        slider.minimum, slider.maximum = low, high
    elif _is_locked(graphs, variable):
        graphs.slider_locked = variable
        return True
    else:
        slider.value = round(value, 12)
        slider.unset, slider.known, slider.asked = False, None, ""
        graphs.session.store_numbers({variable: slider.value})
        graphs.redraw_using(variable)
    graphs.slider_warning = not (slider.inside or slider.unset)
    return True


def _is_locked(graphs: Graphs, variable: str) -> bool:
    """`Lock a` on a Calculator page: its slider stays where it is."""
    key = variable_key(graphs.session.settings, variable)
    return any(row.locked for row in graphs.session.variables() if row.name == key)


def follow(graphs: Graphs) -> None:
    """Each slider shows its variable as the Problem has it: a value given on another page, or
    nothing after `DelVar`, when the graphs that use it go too (emulator run 13, T49)."""
    session = graphs.session
    if not graphs.sliders:
        return
    rows = {row.name: row for row in session.variables()}
    for slider in graphs.sliders:
        if isinstance(session, RemoteSession) and session.is_queued(slider.variable):
            continue  # the slider's own change is on its way
        row = rows.get(variable_key(session.settings, slider.variable))
        if row is None:
            if not slider.unset:
                slider.unset, slider.known, slider.animating = True, None, 0
                graphs.redraw_using(slider.variable)
            slider.locked = False
            continue
        slider.locked = row.locked
        before, slider.known = slider.known, (row.text, session.settings)
        elsewhere = before is not None and before[1] == session.settings and before[0] != row.text
        if not (slider.unset or elsewhere):
            continue
        slider.unset = False
        value = _numeric(row.text)
        slider.asked = row.text if value is None else ""
        if value is not None:
            slider.value = round(value, 12)
        graphs.redraw_using(slider.variable)
    take_numbers(graphs)


def take_numbers(graphs: Graphs) -> None:
    """A slider whose variable has an exact value the text alone does not give (`√(2)`, `ln(2)`)
    takes its number once the engine has worked it out; a value with no number leaves it."""
    for slider in graphs.sliders:
        if not slider.asked:
            continue
        numbers = graphs.list_values(f"{{{slider.asked}}}", ask=True)
        if len(numbers) == 1 and numbers[0] is not None:
            slider.value, slider.asked = round(numbers[0], 12), ""


def _numeric(text: str) -> float | None:
    """A variable's value as a number, `1/2` and `π` too; None if it is not one."""
    try:
        value = parse_window_value(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def step(graphs: Graphs, variable: str, way: int) -> None:
    """A minimized slider's `<` (way -1) or `>` (+1): the value one step down or up, kept in
    range (emulator run 12, AE4: `>` took a from 1. to 2. to 3.)."""
    slider = find(graphs, variable)
    if slider is not None:
        set_value(graphs, variable, slider.value + way * slider.stride)


# CASSim's words for the device's Warning after a value outside the range (run 12 AE2)
OUTSIDE_RANGE = "The value is outside the slider's range, so the slider cannot show it."


def warning_wizard() -> Wizard:
    """The Warning after Slider settings' OK with a value outside the range: OK alone."""
    return Wizard(
        "Warning", (), steps=lambda _: [], message=OUTSIDE_RANGE, notice=True, variables=False
    )


def locked_wizard(name: str) -> Wizard:
    """What a slider says when its variable is locked (emulator run 14, R14-BN5): OK alone."""
    message = f"{name} is locked, so the slider cannot change it. unLock {name} lets it change."
    return Wizard("Error", (), steps=lambda _: [], message=message, notice=True, variables=False)


def offer_wizard(graphs: Graphs) -> Wizard:
    """`Create sliders`: a ticked box for each name the function line needs (graphs2 D16). Esc
    closes the entry line and draws nothing; the function's place stays taken."""
    offer = graphs.slider_offer
    index, names = offer if offer is not None else (graphs.active_index, ())
    fields = tuple(Field(name, name, "1", toggle=True) for name in names)

    def steps(values: Mapping[str, str]) -> list[Binding]:
        chosen = ",".join(name for name in names if values.get(name) == "1")
        return [Binding("graphs", f"sliders_create:{index}:{chosen}")]

    return Wizard(
        "Create sliders",
        fields,
        steps=steps,
        back=(Binding("graphs", f"sliders_cancel:{index}"),),
        variables=False,
    )


_WHOLE = 1e15  # below this a whole value is typed without its point
_FIELDS = ("variable", "value", "minimum", "maximum", "step")
AUTOMATIC = "Automatic"


def settings_wizard(graphs: Graphs, variable: str = "") -> Wizard:
    """Slider settings, in the device's order (graphs3 D16): a slider's own, or Insert
    slider's with the next vN."""
    slider = find(graphs, variable) if variable else None
    shown = slider if slider is not None else Slider(next_variable(graphs))
    step = AUTOMATIC if shown.step is None else repr(shown.step)
    fields = (
        Field("variable", "Variable", shown.variable),
        Field("value", "Value", plain_number(shown.value)),
        Field("minimum", "Minimum", plain_number(shown.minimum)),
        Field("maximum", "Maximum", plain_number(shown.maximum)),
        Field("step", "Step size", step, suggestions=(AUTOMATIC,)),
        Field(
            "style",
            "Style",
            "vertical" if shown.vertical else "horizontal",
            choices=(("horizontal", "Horizontal"), ("vertical", "Vertical")),
        ),
        Field(
            "digits",
            "Display digits",
            shown.digits,
            choices=tuple((name, name.title()) for name in DIGITS),
        ),
        Field("minimized", "Minimized", "1" if shown.minimized else "0", toggle=True),
        Field("show_variable", "Show variable", "1" if shown.show_variable else "0", toggle=True),
        Field("show_scale", "Show scale", "1" if shown.show_scale else "0", toggle=True),
    )

    def problems(values: Mapping[str, str]) -> list[str]:
        return _problems(graphs, values, slider)

    def steps(values: Mapping[str, str]) -> list[Binding]:
        found = {name: values.get(name, "") for name in (*_FIELDS, "style", "digits", "minimized")}
        found |= {name: values.get(name, "") for name in ("show_variable", "show_scale")}
        return [Binding("graphs", f"slider_set:{variable}:{json.dumps(found)}")]

    return Wizard("Slider settings", fields, steps=steps, check=problems, variables=False)


def plain_number(value: float) -> str:
    return str(int(value)) if value == int(value) and abs(value) < _WHOLE else repr(value)


def _number(text: str) -> float | None:
    try:
        value = float(text.replace("−", "-").replace("ᴇ", "e"))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _typed(text: object) -> float:
    """A number the dialog's check passed, as typed (`1ᴇ-1`, `−5`)."""
    value = _number(str(text))
    if value is None:
        msg = f"not a number: {text!r}"
        raise ValueError(msg)
    return value


def _problems(graphs: Graphs, values: Mapping[str, str], slider: Slider | None) -> list[str]:
    found = []
    variable = values.get("variable", "")
    if not _NAME.match(variable) or is_builtin(variable) or variable.casefold() in _NOT_VARIABLES:
        found.append("Variable: enter a name such as a or v1")
    elif find(graphs, variable) not in (None, slider):
        found.append(f"Variable: {variable} has a slider already")
    for name, label in (("value", "Value"), ("minimum", "Minimum"), ("maximum", "Maximum")):
        if _number(values.get(name, "")) is None:
            found.append(f"{label}: enter a number")
    step = values.get("step", "")
    if step != AUTOMATIC and ((_number(step) or 0) <= 0):
        found.append("Step size: Automatic or a number more than 0")
    if found:
        return found
    low, high = _number(values["minimum"]), _number(values["maximum"])
    if low is not None and high is not None and not low < high:
        found.append("Minimum must be less than Maximum")
    return found


def perform(graphs: Graphs, argument: str) -> bool:
    """The sliders' `graphs` actions. False if `argument` is not one."""
    verb, _, rest = argument.partition(":")
    if verb == "sliders_create":
        index_text, _, names = rest.partition(":")
        _create(graphs, int(index_text), [name for name in names.split(",") if name])
    elif verb == "sliders_cancel":
        graphs.slider_offer = None
        graphs.entry_shown = False
    elif verb == "slider_set":
        variable, _, values = rest.partition(":")
        _settle(graphs, variable, json.loads(values))
    elif verb in ("slider_value", "slider_step"):
        _move(graphs, verb, rest)
    elif verb in ("slider_minimize", "slider_animate"):
        slider = find(graphs, rest)
        if slider is not None and verb == "slider_minimize":
            slider.minimized = not slider.minimized
        elif slider is not None:
            slider.animating = 0 if slider.animating else -1  # downwards first, as on D16
    elif verb == "slider_tick":
        tick(graphs)
    elif verb == "slider_delete":
        graphs.sliders[:] = [slider for slider in graphs.sliders if slider.variable != rest]
    elif verb == "slider_place":
        variable, _, place = rest.partition(":")
        slider = find(graphs, variable)
        left, top = (float(share) for share in place.split(","))
        if slider is not None:
            slider.place = (min(max(left, 0.0), 0.95), min(max(top, 0.0), 0.95))
    else:
        return False
    return True


def _move(graphs: Graphs, verb: str, rest: str) -> None:
    """`slider_value:<variable>:<value>` from the track, or `slider_step:<variable>:<±1>` from a
    minimized slider's `<` and `>`."""
    variable, _, number = rest.rpartition(":")
    if verb == "slider_step":
        step(graphs, variable, 1 if int(number) > 0 else -1)
    else:
        set_value(graphs, variable, float(number))


ANIMATION_TICK = 0.4  # seconds between an animated slider's steps (CASSim's pace)


def animating(graphs: Graphs) -> bool:
    return any(slider.animating for slider in graphs.sliders)


def tick(graphs: Graphs) -> None:
    """One step of every animated slider, turning back at each end."""
    for slider in graphs.sliders:
        if not slider.animating:
            continue
        value = slider.value + slider.animating * slider.stride
        if not slider.minimum - 1e-9 <= value <= slider.maximum + 1e-9:
            slider.animating = -slider.animating
            value = slider.value + slider.animating * slider.stride
        set_value(graphs, slider.variable, value)


def _create(graphs: Graphs, index: int, names: list[str]) -> None:
    """OK on `Create sliders`: a slider for each name ticked, then the function drawn. An
    unticked name stays undefined, and the function is then not drawn, with no error shown
    (emulator run 12, AE3)."""
    graphs.slider_offer = None
    for name in names:
        if find(graphs, name) is None:
            add(graphs, Slider(name, place=SPOTS["offer"]))
    if 0 <= index < len(graphs.functions):
        entry = graphs.functions[index]
        graphs.submit(index, entry.expression)


def _settle(graphs: Graphs, variable: str, values: dict[str, Any]) -> None:
    """OK on Slider settings: the slider changed, or a new one put on the page."""
    slider = find(graphs, variable) if variable else None
    new = slider is None
    if slider is None:
        slider = Slider(str(values["variable"]), place=SPOTS["insert"])
    old = slider.variable
    slider.variable = str(values["variable"])
    slider.minimum = _typed(values["minimum"])
    slider.maximum = _typed(values["maximum"])
    step = str(values.get("step", AUTOMATIC))
    slider.step = None if step == AUTOMATIC else _typed(step)
    slider.vertical = values.get("style") == "vertical"
    digits = str(values.get("digits", DEFAULT_DIGITS))
    slider.digits = digits if digits in DIGITS else DEFAULT_DIGITS
    slider.minimized = values.get("minimized") == "1"
    slider.show_variable = values.get("show_variable") != "0"
    slider.show_scale = values.get("show_scale") != "0"
    # a value outside the range is kept, and the range too: a warning says the slider cannot
    # show it, and it has no knob (emulator run 12, AE2)
    slider.value = round(_typed(values["value"]), 12)
    slider.unset, slider.known, slider.asked = False, None, ""
    graphs.slider_warning = not slider.inside
    if new:
        add(graphs, slider)
    else:
        graphs.session.store_numbers({slider.variable: slider.value})
    if _is_locked(graphs, slider.variable):
        wanted = slider.value
        take_values(graphs)  # it keeps the value it is locked at
        if slider.value != wanted:
            graphs.slider_locked = slider.variable
    graphs.redraw_using(slider.variable)
    if old != slider.variable:
        graphs.redraw_using(old)


def dump(graphs: Graphs) -> list[dict[str, Any]]:
    return [
        {
            "variable": slider.variable,
            "value": slider.value,
            "range": [slider.minimum, slider.maximum],
            "step": slider.step,
            "digits": slider.digits,
            "minimized": slider.minimized,
            "show_variable": slider.show_variable,
            "show_scale": slider.show_scale,
            "place": list(slider.place),
            **({"vertical": True} if slider.vertical else {}),
            **({"unset": True} if slider.unset else {}),
        }
        for slider in graphs.sliders
    ]


def load(graphs: Graphs, saved: object) -> None:
    """The page's sliders, their values put back in the Problem before its graphs are drawn.
    A variable the Problem has already (set on another page, decision 0031) keeps its value,
    and the slider shows it when it is a number: the saved value is only the slider's own."""
    if not isinstance(saved, list):
        return
    for item in saved:
        slider = _loaded(item)
        if slider is None or find(graphs, slider.variable) is not None:
            continue
        if not graphs.session.is_defined(slider.variable):
            if slider.unset:  # deleted before the document was saved, and still
                graphs.sliders.append(slider)
            else:
                add(graphs, slider)
            continue
        slider.unset = False
        graphs.sliders.append(slider)
    take_values(graphs)


def take_values(graphs: Graphs) -> None:
    """Every slider shows its variable's value in the Problem, when that is a number. Outside
    the range it has no knob (run 12 AE2)."""
    for slider in graphs.sliders:
        text = _problem_text(graphs, slider.variable)
        if text is None:
            continue
        known = _numeric(text)
        slider.unset, slider.known, slider.asked = False, None, text if known is None else ""
        if known is not None:
            slider.value = round(known, 12)


def _problem_text(graphs: Graphs, variable: str) -> str | None:
    """The variable's value in the Problem, as it is written."""
    key = variable_key(graphs.session.settings, variable)
    row = next((row for row in graphs.session.variables() if row.name == key), None)
    return None if row is None else row.text


def _loaded(item: object) -> Slider | None:
    if not isinstance(item, dict) or not isinstance(item.get("variable"), str):
        return None
    variable = item["variable"]
    if not _NAME.match(variable):
        return None
    found = [item.get("value"), *(item.get("range") or [None, None])]
    numbers = [float(number) for number in found if _finite(number)]
    if len(found) != 3 or len(numbers) != 3:  # noqa: PLR2004 (the value and the two ends)
        return None
    value, low, high = numbers
    if not low < high:
        return None
    step = item.get("step")
    place = item.get("place")
    spot = (
        (float(place[0]), float(place[1]))
        if isinstance(place, list) and len(place) == 2 and all(_finite(n) for n in place)  # noqa: PLR2004
        else SPOTS["offer"]
    )
    digits = item.get("digits")
    return Slider(
        variable,
        value,
        low,
        high,
        float(step) if _finite(step) and float(step) > 0 else None,
        digits if digits in DIGITS else DEFAULT_DIGITS,
        item.get("minimized") is True,
        item.get("show_variable") is not False,
        item.get("show_scale") is not False,
        vertical=item.get("vertical") is True,
        place=spot,
        unset=item.get("unset") is True,
    )


def _finite(value: object) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
