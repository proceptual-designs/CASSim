"""A Graphs page's selected slider: its keys, and its value and ends typed over in place.

On the device a click selects a slider, and the arrow keys then step its value; a click on the
value and a number typed there, with Enter, sets it (emulator run 12, R12-AE4). The two ends are
typed over in the same way (Simon, 2026-12-26). Right and Up step the value up, Left and Down
step it down. Enter on a selected slider opens its value; Tab goes on to the minimum and the
maximum; Esc drops what is typed, then lets the slider go.

Guessed, to check on the emulator (simulator-todo CE): Up and Down, Enter, Tab, and an arrow
with the value open but nothing typed, which steps the slider.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from cassim.devices.nspire.pages import graph_sliders
from cassim.devices.nspire.pages.graph_axis import TYPED
from cassim.graph.zoom import parse_window_value

if TYPE_CHECKING:
    from cassim.device.keys import Binding
    from cassim.devices.nspire.pages.graph_sliders import Slider
    from cassim.devices.nspire.pages.graphs import Graphs

VALUE, MINIMUM, MAXIMUM = PARTS = ("value", "minimum", "maximum")
_ARROWS = {"left": -1, "down": -1, "right": 1, "up": 1}
_STAY = frozenset({"left", "right", "up", "down", "delete", "home", "end"})


@dataclass
class SliderFocus:
    """The slider that has the keys, and what is being typed over in it."""

    variable: str
    part: str = ""  # the one of PARTS that is open; "" for the slider alone
    text: str = ""
    fresh: bool = True  # nothing typed yet: the first key replaces the value

    @property
    def shown(self) -> str:
        """The text drawn for the open part: with a cursor once something is typed."""
        return self.text if self.fresh else f"{self.text}|"


def focus(graphs: Graphs) -> SliderFocus | None:
    """The page's selected slider, if it is still on the page."""
    found = graphs.slider_focus
    if found is not None and graph_sliders.find(graphs, found.variable) is None:
        graphs.slider_focus = found = None
    return found


def select(graphs: Graphs, variable: str, part: str = "") -> None:
    """A click on a slider, or on its value or one of its ends, which opens it. What was being
    typed elsewhere in a slider is kept if it will do."""
    before = focus(graphs)
    if before is not None and (before.variable, before.part) == (variable, part):
        return  # a second click on what is open keeps what is typed
    _commit(graphs)
    slider = graph_sliders.find(graphs, variable)
    if slider is None:
        return
    graphs.selected.clear()  # one thing has the arrow keys
    graphs.slider_focus = SliderFocus(variable)
    if part in PARTS:
        _open(graphs, slider, part)


def leave(graphs: Graphs) -> None:
    """The slider lets the keys go; what was typed is kept if it will do."""
    _commit(graphs)
    graphs.slider_focus = None


def _open(graphs: Graphs, slider: Slider, part: str) -> None:
    unset = part == VALUE and slider.unset
    text = "" if unset else graph_sliders.plain_number(getattr(slider, part))
    graphs.slider_focus = SliderFocus(slider.variable, part, text)


def _commit(graphs: Graphs) -> bool:
    """Keep what was typed. False if it will not do: not a number, or an end past the other."""
    found = focus(graphs)
    if found is None or not found.part or found.fresh:
        return True
    try:
        value = parse_window_value(found.text)
    except ValueError:
        return False
    if not math.isfinite(value):
        return False
    return graph_sliders.assign(graphs, found.variable, found.part, value)


def takes(graphs: Graphs, binding: Binding) -> bool:
    """Whether a key goes to the selected slider."""
    found = focus(graphs)
    if found is None:
        return False
    action = binding.action
    if action in _ARROWS or action in ("enter", "escape"):
        return True
    return bool(found.part) and (
        action in ("insert", "insert_linear", "backspace", "approximate", "tab") or action in _STAY
    )


def key(graphs: Graphs, binding: Binding) -> bool:
    """A key while a slider is selected. False if it is not for the slider, which then lets the
    keys go, unless it is the slider's own action or its menu."""
    found = focus(graphs)
    if found is None:
        return False
    if not takes(graphs, binding):
        own = binding.action == "graphs" and binding.arg.startswith("slider_")
        if not own:
            keep = binding.action == "context_menu" and binding.arg.endswith(
                f"slider:{found.variable}"
            )
            leave(graphs)
            if keep:
                graphs.slider_focus = SliderFocus(found.variable)
        return False
    if binding.action in _ARROWS and found.fresh:
        graphs.slider_focus = SliderFocus(found.variable)
        graph_sliders.step(graphs, found.variable, _ARROWS[binding.action])
    elif found.part:
        _typing_key(graphs, found, binding)
    elif binding.action == "escape":
        graphs.slider_focus = None
    else:  # Enter: the value opens
        select(graphs, found.variable, VALUE)
    return True


def _typing_key(graphs: Graphs, found: SliderFocus, binding: Binding) -> None:
    action = binding.action
    if action in ("insert", "insert_linear"):
        if all(c in TYPED for c in binding.arg):  # anything else typed is left out
            typed = binding.arg.replace("−", "-")
            found.text = typed if found.fresh else found.text + typed
            found.fresh = False
    elif action == "backspace" or (action == "delete" and found.fresh):
        found.text = "" if found.fresh else found.text[:-1]
        found.fresh = False
    elif action == "escape":
        graphs.slider_focus = SliderFocus(found.variable)
    elif action in ("enter", "approximate", "tab"):
        slider = graph_sliders.find(graphs, found.variable)
        assert slider is not None
        if not _commit(graphs):
            _open(graphs, slider, found.part)  # put back, still open: seen to be refused
        elif action == "tab":
            parts = PARTS if slider.show_scale and not slider.minimized else (VALUE,)
            at = parts.index(found.part) if found.part in parts else -1
            _open(graphs, slider, parts[(at + 1) % len(parts)])
        else:
            graphs.slider_focus = SliderFocus(found.variable)


def perform(graphs: Graphs, argument: str) -> bool:
    """`slider_select:<variable>:<part>`, a click. False if `argument` is not one. A slider
    dragged, or stepped by its buttons, is selected too, and `graph_sliders` then moves it."""
    verb, _, rest = argument.partition(":")
    variable, _, part = rest.partition(":")
    if verb in ("slider_value", "slider_step"):
        select(graphs, variable)
    elif verb == "slider_select":
        select(graphs, variable, part)
        return True
    return False
