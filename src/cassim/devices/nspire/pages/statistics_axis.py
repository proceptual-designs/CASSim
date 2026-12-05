"""Typing over the axis values of a Data & Statistics plot (FR-STAT-001; Simon, 2026-12-05).

As on a Graphs page (`graph_axis`, whose picking state and label boxes this reuses): a click
picks a value, a second click or Enter opens it, what is typed replaces it, Enter keeps it and
Esc drops it; Tab keeps it and goes on, round the ends of the axes or between the two tick
values. An end sets that bound of the window Window Settings shows; the first tick value shown
sets the spacing of its axis's ticks, and opens showing that spacing. Each change is one undo
step of the page's own. Which values a plot offers is `cassim.stats.plots.axis_labels`: the x
axis's on a one-variable plot, not a histogram's lower y end, none on category axes.

The device's Data & Statistics axes cannot be typed over (a CASSim addition, as on its Graphs
page); a value that will not do stays open, as there.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING

from cassim.devices.nspire.pages.graph_axis import ENDS, SCALES, AxisEdit, box
from cassim.graph.scene import Align, Fill, Label, Segments, Shape, Stroke
from cassim.graph.zoom import parse_window_value
from cassim.stats.plots import axis_labels

if TYPE_CHECKING:
    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.statistics import Statistics

_TYPED = frozenset("0123456789.-−ᴇπ·*/pi")  # what `parse_window_value` reads, as on Graphs
_STAY = frozenset({"left", "right", "up", "down", "delete", "home", "end"})
TOUCH_REACH = 8.0  # a label's box grows this much each way under a finger


def _drawn(statistics: Statistics) -> dict[str, Label]:
    return statistics.axis_labels()


def label_box(label: Label, text_scale: float = 1.0) -> tuple[float, float, float, float]:
    """About where `label` is drawn (left, top, width, height): `graph_axis.box`, which also
    places a tick value centred under its tick."""
    left, top, width, height = box(label, text_scale)
    return (left - width / 2 if label.align is Align.CENTRE else left), top, width, height


def label_at(statistics: Statistics, x: float, y: float, reach: float = 2.0) -> str:
    """The axis value under a click, or ""."""
    for name, label in _drawn(statistics).items():
        left, top, width, height = label_box(label, statistics.text_scale)
        if left - reach <= x <= left + width + reach and top - reach <= y <= top + height + reach:
            return name
    return ""


def value_text(statistics: Statistics, name: str) -> str:
    """What a value opens with: an end as it is drawn, a tick value as its axis's spacing."""
    if name in SCALES:
        return _number(statistics.axis_step(name[0]))
    label = _drawn(statistics).get(name)
    return label.text if label is not None else ""


def _number(value: float) -> str:
    return format(value, ".6g").replace("e+", "ᴇ").replace("e", "ᴇ")


def _open(statistics: Statistics, name: str) -> None:
    text = value_text(statistics, name)
    statistics.axis_edit = AxisEdit(name, editing=True, text=text, shown=text)


def tap(statistics: Statistics, name: str) -> None:
    """A click on value `name`: it is picked, and a click on the picked one opens it. A click
    anywhere else (an empty name) lets go, keeping what was typed if it will do."""
    edit = statistics.axis_edit
    if name not in _drawn(statistics):
        _commit(statistics)
        statistics.axis_edit = None
    elif edit is None or edit.name != name:
        if edit is not None and edit.editing:
            _commit(statistics)
        statistics.axis_edit = AxisEdit(name)
    elif not edit.editing:
        _open(statistics, name)


def _commit(statistics: Statistics) -> bool:
    """Keep what was typed. False if it will not do (not a number, a bound past the other, a
    spacing not above 0): the value stays open."""
    edit = statistics.axis_edit
    if edit is None or not edit.editing or edit.fresh or edit.text == edit.shown:
        return True  # nothing typed: the window keeps its own value, not the rounded one drawn
    try:
        value = parse_window_value(edit.text)
    except ValueError:
        return False
    return math.isfinite(value) and statistics.set_axis_value(edit.name, value)


def _next(statistics: Statistics, name: str) -> str:
    order = ENDS if name in ENDS else SCALES
    drawn = _drawn(statistics)
    at = order.index(name)
    for offset in range(1, len(order) + 1):
        found = order[(at + offset) % len(order)]
        if found in drawn:
            return found
    return name


def _keep(statistics: Statistics, then: str | None) -> None:
    edit = statistics.axis_edit
    assert edit is not None
    if not _commit(statistics):
        _open(statistics, edit.name)  # refused: put back as it was, still open
    elif then is None:
        statistics.axis_edit = None
    else:
        _open(statistics, then)


def key(statistics: Statistics, binding: Binding) -> bool:
    """A key while a value is picked. False if the key is not for it (the value is let go)."""
    edit = statistics.axis_edit
    if edit is None:
        return False
    action = binding.action
    if action == "statistics" and binding.arg.startswith("axis_tap:"):
        return False  # a click on a value: `perform` has it
    if not edit.editing:
        if action in ("enter", "tab"):
            _open(statistics, edit.name)
            return True
        statistics.axis_edit = None
        return action == "escape"
    if action in ("insert", "insert_linear"):
        if all(c in _TYPED for c in binding.arg):  # anything else typed is left out
            typed = binding.arg.replace("−", "-")
            edit.text = typed if edit.fresh else edit.text + typed
            edit.fresh = False
    elif action == "backspace" or (action == "delete" and edit.fresh):
        edit.text = "" if edit.fresh else edit.text[:-1]
        edit.fresh = False
    elif action in ("enter", "approximate"):
        _keep(statistics, None)
    elif action == "tab":
        _keep(statistics, _next(statistics, edit.name))
    elif action == "escape":
        statistics.axis_edit = None
    elif action in _STAY:
        edit.fresh = False
    else:
        statistics.axis_edit = None  # anything else is for the page; what was typed is dropped
        return False
    return True


def perform(statistics: Statistics, argument: str) -> bool:
    """The `statistics` action of a click on an axis value (`axis_tap:xmax`, `axis_tap:` off
    them). False if not one."""
    verb, _, name = argument.partition(":")
    if verb != "axis_tap":
        return False
    tap(statistics, name)
    return True


def edit_shapes(statistics: Statistics, width: float, height: float) -> tuple[Shape, ...]:
    """The picked value's frame; while it is open, its box with what is typed and a cursor."""
    edit = statistics.axis_edit
    if edit is None:
        return ()
    label = axis_labels(statistics.plot_data(), width, height).get(edit.name)
    if label is None:
        return ()
    if edit.editing:  # the value selected until a key is typed, then a cursor after it
        label = replace(label, text=edit.text if edit.fresh else edit.text + "|", colour="ink")
    left, top, box_width, box_height = label_box(label, statistics.text_scale)
    left = max(0.0, min(left, width - box_width))
    corners = (
        (left - 2, top - 1),
        (left + box_width, top - 1),
        (left + box_width, top + box_height),
        (left - 2, top + box_height),
    )
    outline = tuple(point for n in range(4) for point in (corners[n], corners[(n + 1) % 4]))
    frame = Segments(outline, Stroke("cursor", 1.2))
    if not edit.editing:
        return (frame,)
    across = {Align.LEFT: 0.0, Align.CENTRE: box_width / 2, Align.RIGHT: box_width}
    typed = replace(label, x=left + across[label.align])
    back: tuple[Shape, ...] = (Fill(corners, "paper", 1.0),)
    if edit.fresh:
        back = (*back, Fill(corners, "selection", 1.0))
    return (*back, frame, typed)
