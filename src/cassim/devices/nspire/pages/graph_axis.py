"""The axes of a Graphs page: their ticks and labels, and editing a label in place.

The values at the ends of the axes and the first tick's value on each can be picked and typed
over (Simon, 2026-11-30, as on the device): a click picks a label, a second click or Enter
opens it, what is typed replaces it, Enter keeps it and Esc drops it. Tab keeps it and goes on:
round the four ends clockwise, or between the two tick values. An end sets that bound of the
window; a tick value sets the spacing of that axis's ticks.

The values are written under the page's own Display digits, from Menu > 9 Settings (Float 3
unless changed, graphs2 D1; Simon, 2026-12-02), as its coordinates are, and a value opens for
typing just as it is drawn. The document's Display digits are the Calculator's, not these.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.dialect.numbers import decimal_text
from cassim.graph.sampling import Viewport, automatic_tick_step, tick_values
from cassim.graph.scene import Align, Fill, Label, Segments, Shape, Stroke
from cassim.graph.zoom import parse_window_value, window_text

if TYPE_CHECKING:
    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.graphs import Graphs

ENDS = ("xmax", "ymin", "xmin", "ymax")  # clockwise, from the right
SCALES = ("xscale", "yscale")
MAX_TICKS = 60  # a spacing that would draw more ticks than this is not used: automatic instead
MIN_TICKS = 2  # nor one that would draw fewer
_TYPED = frozenset("0123456789.-−ᴇπ·*/pi")  # what `parse_window_value` reads
_TICK = 3.0


@dataclass
class AxisEdit:
    """The axis label that is picked, and what is being typed into it."""

    name: str
    editing: bool = False
    text: str = ""
    fresh: bool = True  # nothing typed yet: the value is drawn selected, and the first key
    # replaces it, so Tab then typing changes the next value at once
    shown: str = ""  # the text it opened with: kept as it is, the window keeps its own value


def step(scale: float | None, minimum: float, maximum: float) -> float:
    """The spacing of an axis's ticks: the one set for it, or the automatic one."""
    # Not one that would draw too many ticks, or too few: a spacing wider than half the
    # window left an axis with no tick but 0, and so no tick value to click to change it.
    if scale is not None and MIN_TICKS <= (maximum - minimum) / scale <= MAX_TICKS:
        return scale
    return automatic_tick_step(minimum, maximum)


def ticks(scale: float | None, minimum: float, maximum: float) -> tuple[float, ...]:
    if scale is None or step(scale, minimum, maximum) != scale:
        return tick_values(minimum, maximum)
    return tuple(
        n * scale for n in range(math.ceil(minimum / scale), math.floor(maximum / scale) + 1)
    )


DEFAULT_DIGITS = "float3"  # the Graphs settings' Display Digits on a new page (graphs2 D1)
DIGITS = tuple(f"float{n}" for n in range(1, 13)) + tuple(f"fix{n}" for n in range(10))


def number_text(value: float, digits: str = DEFAULT_DIGITS) -> str:
    """A value under Display digits (`floatN`, `fixN`): `6.67` in Float 3, `6.6666667` in
    Float 8, with no trailing point (`10`, not the `10.` of a result)."""
    if not math.isfinite(value):
        return ""
    text = decimal_text(abs(Decimal(repr(value))), digits)
    text = text.removesuffix(".")  # `10`, but `9.ᴇ-4` keeps its point, as on the device
    return f"-{text}" if value < 0 and text.strip("0.") else text


def _format_end_values(minimum: float, maximum: float, digits: str) -> tuple[str, str]:
    """Both ends under Display digits; with more digits if they would read the same."""
    found = (number_text(minimum, digits), number_text(maximum, digits))
    for precision in range(3, 15):
        if found[0] != found[1]:
            return found
        found = (
            number_text(minimum, f"float{precision}"),
            number_text(maximum, f"float{precision}"),
        )
    return found if found[0] != found[1] else (repr(minimum), repr(maximum))


def labels(
    viewport: Viewport,
    show_end_values: bool,
    scales: tuple[float | None, float | None],
    digits: str = DEFAULT_DIGITS,
    *,
    text_scale: float = 1.0,
) -> dict[str, Label]:
    """The labels that can be edited, by name: the four ends and the two first ticks, those
    that are drawn. `text_scale`: how much larger the view draws text, so the lowest stays on
    the plot."""
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    found: dict[str, Label] = {}
    if window.y_min <= 0 <= window.y_max:
        label_y = min(max(origin_y + 4, 0), height - 12 * text_scale)
        minimum, maximum = _format_end_values(window.x_min, window.x_max, digits)
        if show_end_values:
            found["xmin"] = Label(2, label_y, minimum, 10, "axis")
            found["xmax"] = Label(width - 2, label_y, maximum, 10, "axis", Align.RIGHT)
        marks = ticks(scales[0], window.x_min, window.x_max)
        positive = (
            next((value for value in marks if 0 < value < window.x_max), None)
            if window.x_min <= 0
            else None
        )
        if positive is not None:
            x, _ = window.to_screen(positive, 0, width, height)
            found["xscale"] = Label(x + 3, label_y, number_text(positive, digits), 10, "axis")
    if window.x_min <= 0 <= window.x_max:
        label_x = max(origin_x - 6, 0)
        minimum, maximum = _format_end_values(window.y_min, window.y_max, digits)
        if show_end_values:
            found["ymax"] = Label(label_x, 1, maximum, 10, "axis", Align.RIGHT)
            found["ymin"] = Label(
                label_x, height - 12 * text_scale, minimum, 10, "axis", Align.RIGHT
            )
        marks = ticks(scales[1], window.y_min, window.y_max)
        positive = (
            next((value for value in marks if 0 < value < window.y_max), None)
            if window.y_min <= 0
            else None
        )
        if positive is not None:
            _, y = window.to_screen(0, positive, width, height)
            found["yscale"] = Label(
                label_x, max(y - 12, 0), number_text(positive, digits), 10, "axis", Align.RIGHT
            )
    return found


def axis_shapes(  # noqa: PLR0913
    viewport: Viewport,
    show_end_values: bool,
    scales: tuple[float | None, float | None] = (None, None),
    hidden: str = "",
    digits: str = DEFAULT_DIGITS,
    *,
    text_scale: float = 1.0,
) -> list[Shape]:
    """The axes with their ticks and labels. `hidden` names a label left out: the one being
    typed over."""
    window, width, height = viewport.window, viewport.width, viewport.height
    origin_x, origin_y = window.to_screen(0, 0, width, height)
    segments: list[tuple[float, float]] = []
    named = {
        name: label
        for name, label in labels(
            viewport, show_end_values, scales, digits, text_scale=text_scale
        ).items()
        if name != hidden
    }
    found: list[Shape] = []  # in the order they have always been drawn

    def add(*names: str) -> None:
        found.extend(named[name] for name in names if name in named)

    if window.y_min <= 0 <= window.y_max:
        segments.extend(((0, origin_y), (width, origin_y)))
        segments.extend(((width - 5, origin_y - 4), (width, origin_y)))
        segments.extend(((width - 5, origin_y + 4), (width, origin_y)))
        for value in ticks(scales[0], window.x_min, window.x_max):
            x, _ = window.to_screen(value, 0, width, height)
            segments.extend(((x, origin_y - _TICK), (x, origin_y + _TICK)))
        add("xmin", "xmax")
        found.append(Label(width - 4, max(origin_y - 15, 0), "x", 11, "axis", Align.RIGHT))
        add("xscale")
    if window.x_min <= 0 <= window.x_max:
        segments.extend(((origin_x, 0), (origin_x, height)))
        segments.extend(((origin_x - 4, 5), (origin_x, 0)))
        segments.extend(((origin_x + 4, 5), (origin_x, 0)))
        for value in ticks(scales[1], window.y_min, window.y_max):
            _, y = window.to_screen(0, value, width, height)
            segments.extend(((origin_x - _TICK, y), (origin_x + _TICK, y)))
        add("ymax", "ymin")
        found.append(Label(min(origin_x + 5, width - 11), 1, "y", 11, "axis"))
        add("yscale")
    return [Segments(tuple(segments), Stroke("axis", 1.2)), *found] if segments else []


def box(label: Label, text_scale: float = 1.0) -> tuple[float, float, float, float]:
    """About where `label` is drawn: left, top, width, height."""
    size = label.size * text_scale
    width = 0.62 * size * max(len(label.text), 1) + 4
    left = label.x - width if label.align is Align.RIGHT else label.x
    return left, label.y, width, 1.35 * size


# ---- picking and typing ---------------------------------------------------------------------


def _scales(graphs: Graphs) -> tuple[float | None, float | None]:
    return graphs.x_scale, graphs.y_scale


def _viewport(graphs: Graphs) -> Viewport:
    return Viewport(graphs.window, *graphs.viewport_size)


def digits(graphs: Graphs) -> str:
    """The page's Display digits for its labels (Menu > 9 Settings)."""
    return graphs.label_digits


def settings_wizard(graphs: Graphs) -> Wizard:
    """Menu > 9 Settings: the page's Display Digits, for its axis values, coordinates and
    readouts. The dialog's other settings are not built."""
    from cassim.device.keys import Binding  # noqa: PLC0415

    return Wizard(
        "Settings",
        (
            Field(
                "digits",
                "Display digits",
                graphs.label_digits,
                choices=tuple((name, name.title()) for name in DIGITS),
            ),
        ),
        steps=lambda values: [
            Binding("graphs", f"label_digits:{values.get('digits', DEFAULT_DIGITS)}")
        ],
    )


def _drawn(graphs: Graphs) -> dict[str, Label]:
    if not graphs.show_axes:
        return {}
    return labels(_viewport(graphs), graphs.show_end_values, _scales(graphs), digits(graphs))


def value_text(graphs: Graphs, name: str) -> str:
    """The value a label stands for, as it is drawn: typing starts from what is seen."""
    label = _drawn(graphs).get(name)
    if label is not None:
        return label.text
    window = graphs.window
    if name in ENDS:
        return window_text(
            {
                "xmin": window.x_min,
                "xmax": window.x_max,
                "ymin": window.y_min,
                "ymax": window.y_max,
            }[name]
        )
    if name == "xscale":
        return f"{step(graphs.x_scale, window.x_min, window.x_max):.12g}"
    return f"{step(graphs.y_scale, window.y_min, window.y_max):.12g}"


def _open(graphs: Graphs, name: str) -> None:
    text = value_text(graphs, name)
    graphs.axis_edit = AxisEdit(name, editing=True, text=text, shown=text)


def tap(graphs: Graphs, name: str) -> None:
    """A click on label `name`: it is picked, and a click on the picked one opens it. A click
    anywhere else (an empty name) lets go, keeping what was typed if it will do."""
    edit = graphs.axis_edit
    if name not in _drawn(graphs):
        _commit(graphs)
        graphs.axis_edit = None
    elif edit is None or edit.name != name:
        if edit is not None and edit.editing:
            _commit(graphs)
        graphs.axis_edit = AxisEdit(name)
    elif not edit.editing:
        _open(graphs, name)


def _typed_value(edit: AxisEdit) -> float | None:
    """The number typed, if it is one that will do for the label."""
    try:
        value = parse_window_value(edit.text)
    except ValueError:
        return None
    if not math.isfinite(value) or (edit.name in SCALES and value <= 0):
        return None
    return value


def _commit(graphs: Graphs) -> bool:
    """Keep what was typed. False if it will not do (not a number, or a bound past the other):
    the label stays open."""
    edit = graphs.axis_edit
    if edit is None or not edit.editing or edit.fresh or edit.text == edit.shown:
        # nothing typed, or the text as it was shown: the window keeps its own value, not
        # the rounded one drawn (review of batch 2026-12-02)
        return True
    value = _typed_value(edit)
    if value is None:
        return False
    if edit.name == "xscale":
        graphs.x_scale = value
    elif edit.name == "yscale":
        graphs.y_scale = value
    else:
        field = {"xmin": "x_min", "xmax": "x_max", "ymin": "y_min", "ymax": "y_max"}[edit.name]
        try:
            graphs.set_window(replace(graphs.window, **{field: value}))
        except ValueError:
            return False
    return True


def _next(graphs: Graphs, name: str) -> str:
    order = ENDS if name in ENDS else SCALES
    drawn = _drawn(graphs)
    at = order.index(name)
    for offset in range(1, len(order) + 1):
        found = order[(at + offset) % len(order)]
        if found in drawn:
            return found
    return name


def key(graphs: Graphs, binding: Binding) -> bool:
    """A key while a label is picked. False if the key is not for it (the label is let go)."""
    edit = graphs.axis_edit
    if edit is None:
        return False
    action = binding.action
    if action == "graphs" and binding.arg.startswith("axis_tap:"):
        return False  # a click on a label: `tap` has it
    if not edit.editing:
        if action in ("enter", "tab"):
            _open(graphs, edit.name)
            return True
        graphs.axis_edit = None
        return action == "escape"
    if action in ("insert", "insert_linear"):
        if all(c in _TYPED for c in binding.arg):  # anything else typed is left out
            typed = binding.arg.replace("−", "-")
            edit.text = typed if edit.fresh else edit.text + typed
            edit.fresh = False
    elif action == "backspace" or (action == "delete" and edit.fresh):  # clears a selection
        edit.text = "" if edit.fresh else edit.text[:-1]
        edit.fresh = False
    elif action in ("enter", "approximate"):
        _keep(graphs, None)
    elif action == "tab":
        _keep(graphs, _next(graphs, edit.name))
    elif action == "escape":
        graphs.axis_edit = None
    elif action in _STAY:
        edit.fresh = False  # an arrow lets go of the selection: typing then adds to the value
    elif action not in _STAY:
        # Anything else is for the page (a click in the entry line, a menu's item, a pan):
        # what was typed is dropped, and the action goes through.
        graphs.axis_edit = None
        return False
    return True


_STAY = frozenset({"left", "right", "up", "down", "delete", "home", "end"})  # do nothing here


def _keep(graphs: Graphs, then: str | None) -> None:
    """Enter or Tab: keep what was typed and close the label, or open `then`. A value that
    will not do is put back as it was, still open, so it is seen to have been refused."""
    edit = graphs.axis_edit
    assert edit is not None
    if not _commit(graphs):
        _open(graphs, edit.name)
    elif then is None:
        graphs.axis_edit = None
    else:
        _open(graphs, then)


def perform(graphs: Graphs, argument: str) -> bool:
    """The `graphs` action of a click on a label (`axis_tap:xmax`) or of the Settings dialog
    (`label_digits:float4`). False if not one of those."""
    verb, _, name = argument.partition(":")
    if verb == "label_digits":
        if name in DIGITS:
            graphs.label_digits = name
        return True
    if verb != "axis_tap":
        return False
    tap(graphs, name)
    return True


def edit_shapes(graphs: Graphs, viewport: Viewport) -> tuple[Shape, ...]:
    """The picked label's frame; while it is open, its box with what is typed and a cursor."""
    edit = graphs.axis_edit
    if edit is None or not graphs.show_axes:
        return ()
    label = labels(
        viewport,
        graphs.show_end_values,
        _scales(graphs),
        digits(graphs),
        text_scale=graphs.text_scale,
    ).get(edit.name)
    if label is None:
        return ()
    if edit.editing:  # the value selected until a key is typed, then a cursor after it
        label = replace(label, text=edit.text if edit.fresh else edit.text + "|", colour="ink")
    left, top, width, height = box(label, graphs.text_scale)
    left = max(0.0, min(left, viewport.width - width))
    corners = (
        (left - 2, top - 1),
        (left + width, top - 1),
        (left + width, top + height),
        (left - 2, top + height),
    )
    outline = tuple(point for n in range(4) for point in (corners[n], corners[(n + 1) % 4]))
    frame = Segments(outline, Stroke("cursor", 1.2))
    if not edit.editing:
        return (frame,)
    typed = replace(label, x=left if label.align is Align.LEFT else left + width)
    back = (Fill(corners, "paper", 1.0),)
    if edit.fresh:  # selected, as a text box's value is when Tab moves into it
        back = (*back, Fill(corners, "selection", 1.0))
    return (*back, frame, typed)
