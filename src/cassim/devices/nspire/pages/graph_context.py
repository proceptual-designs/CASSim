"""The context menus of a Graphs page: what a right click or a long press on the plot offers,
by what is under it.

The lists, their order and their numbers are the device's (emulator runs graphs2 and
graphs4, D2; run 11, L1 and L2, for a label, a point, its coordinates and a piece of text).
What CASSim has not built keeps its place, greyed, and says so ("Not in CASSim yet"); every
item that is not greyed does something (Simon, 2026-12-07, TIN-G12: "no options are
implemented!").

Guessed, to check on the emulator (decision 0034, item 25): a label's Delete takes the label
away and leaves the graph, and the graph's Label item shows or hides it again; Select on empty
space is the Actions menu's Select; Hide/show on an axis hides the axes (View > Show axes
brings them back); Table opens the table beside the graph, as ctrl+T does.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from cassim.device.menu import MenuItem
from cassim.devices.nspire.menus import NOT_YET
from cassim.devices.nspire.pages import (
    graph_actions,
    graph_analyze,
    graph_pick,
    graph_table,
    graph_tools,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from cassim.devices.nspire.pages.graphs import Graphs

PREFIX = "graphs_context_"


def _grey(label: str, key: str) -> MenuItem:
    return MenuItem(label, key=key, hint=NOT_YET, enabled=False)


def target_at(
    graphs: Graphs, x: float, y: float, reach: graph_pick.Reach = graph_pick.MOUSE
) -> str:
    """What is at screen point (x, y) by `graph_pick`'s rule (a finger reaches further than a
    mouse): `graph:f1`, `label:f1`, `text:0`, `point:0`, `pointlabel:0`, `axis`, or
    `plot` on empty space."""
    found = graph_pick.pick(graphs, x, y, reach)
    if found is None:
        return "plot"
    kind, which = found.kind, found.which
    if kind == graph_pick.CURVE:
        return f"graph:{graphs.functions[int(which)].name}"
    if kind in (graph_pick.AXIS, graph_pick.AXIS_VALUE):
        return "axis"
    return f"{kind}:{which}"


def _plot() -> MenuItem:
    return MenuItem(
        "Graphs",
        items=(
            _grey("Recent", "1"),
            MenuItem("Hide/show", "graphs", "tool:hide_show", key="2"),
            MenuItem(
                "Select",
                key="3",
                items=(
                    MenuItem("Region", "graphs", "tool:region", key="1"),
                    _grey("Image", "2"),
                    _grey("Grid", "3"),
                ),
            ),
            replace(graph_tools.window_zoom_menu(), key="4"),
            MenuItem("Text", "graphs", "tool:text", key="5"),
            MenuItem("Delete all", "graphs", "ask:delete_all", key="6"),
            _grey("Erase geometry trace", "7"),
            _grey("Pin", "8"),
        ),
    )


def _axis() -> MenuItem:
    return MenuItem(
        "Axes",
        items=(
            _grey("Recent", "1"),
            _grey("Attributes", "2"),
            MenuItem("Hide/show", "graphs_view", "axes", key="3"),
            replace(graph_tools.window_zoom_menu(), key="4"),
            _grey("Pin", "5"),
            _grey("Color", "6"),
            _grey("Conditions…", "7"),
        ),
    )


def _graph(graphs: Graphs, name: str) -> MenuItem | None:
    index = next((n for n, entry in enumerate(graphs.functions) if entry.name == name), None)
    if index is None:
        return None
    is_function = graphs.functions[index].kind == "function"
    tabled = is_function or graphs.functions[index].kind in ("parametric", "polar")
    return MenuItem(
        f"Graph {name}",
        items=(
            _grey("Recent", "1"),
            MenuItem("Label", "graphs", f"label_toggle:{name}", key="2"),
            MenuItem("Attributes", "graphs", f"attributes_of:{name}", key="3"),
            MenuItem("Hide", "graphs_toggle", name, key="4"),
            MenuItem("Delete", "graphs", f"delete_graph:{name}", key="5"),
            MenuItem("Edit relation", "graphs_select", str(index), key="6"),
            replace(graph_tools.trace_menu(), key="7"),
            replace(graph_analyze.menu(graphs), key="8"),
            MenuItem(
                "Table",
                "graphs",
                f"table_of:{name}",
                key="9",
                hint="" if tabled else "This kind of graph has no table",
                enabled=tabled,
            ),
            _pin(graphs, graph_pick.CURVE, str(index), "A"),
            _colours(graphs, name, "B"),
            _grey("Conditions…", "C"),
        ),
    )


def _pin(graphs: Graphs, kind: str, which: str, key: str) -> MenuItem:
    """Pin, or Unpin: a pinned thing is not taken by a drag."""
    label = "Unpin" if graph_pick.pinned(graphs, kind, which) else "Pin"
    return MenuItem(label, "graphs", f"pin:{kind}:{which}", key=key)


def _colours(graphs: Graphs, name: str, key: str) -> MenuItem:
    """Color ▸ 1 Line color, 2 Fill color, 3 Text color (emulator run 11, L1). A graph's label
    and an inequality's region take the line's colour here."""
    now = graphs.colour(name)
    lines = tuple(
        MenuItem(label, "graphs", f"colour:{name}:{token}", key=str(n), enabled=token != now)
        for n, (token, label) in enumerate(graph_actions.COLOURS, start=1)
    )
    return MenuItem(
        "Color",
        key=key,
        items=(
            MenuItem("Line color", key="1", items=lines),
            _grey("Fill color", "2"),
            _grey("Text color", "3"),
        ),
    )


def _label(graphs: Graphs, name: str) -> MenuItem:
    """A graph's label (emulator run 11, L2). Hide and Delete both take the label away; the
    graph's own menu brings it back."""
    return MenuItem(
        f"Label {name}",
        items=(
            _grey("Recent", "1"),
            MenuItem("Hide", "graphs", f"label_toggle:{name}", key="2"),
            MenuItem("Delete", "graphs", f"label_toggle:{name}", key="3"),
            _grey("Calculate", "4"),
            _grey("Convert to geometric", "5"),
            _pin(graphs, graph_pick.LABEL, name, "6"),
            _grey("Attach", "7"),
            _grey("Detach", "8"),
            _colours(graphs, name, "9"),
            _grey("Conditions…", "A"),
        ),
    )


def _text(graphs: Graphs, which: str) -> MenuItem:
    """A piece of text (emulator run 11, L1)."""
    return MenuItem(
        "Text",
        items=(
            _grey("Recent", "1"),
            _grey("Hide", "2"),
            MenuItem("Delete", "graphs", f"delete_text:{which}", key="3"),
            MenuItem("Calculate", "graphs", f"calculate_text:{which}", key="4"),
            _grey("Convert to geometric", "5"),
            _pin(graphs, graph_pick.TEXT, which, "6"),
            _grey("Attach", "7"),
            _grey("Detach", "8"),
            _grey("Conditions…", "9"),
        ),
    )


def _point(graphs: Graphs, which: str) -> MenuItem:
    """A kept point (emulator run 11, L1)."""
    labels = ("Recent", "Label", "Attributes", "Hide")
    after = ("Coordinates and Equations", "Measurement", "Geometry Trace")
    movable = graph_actions.object_place(graphs, int(which)) is not None  # not a conic's line
    return MenuItem(
        "Point",
        items=(
            *(_grey(label, str(n)) for n, label in enumerate(labels, start=1)),
            MenuItem("Delete", "graphs", f"delete_object:{which}", key="5"),
            MenuItem("Redefine", "graphs", f"redefine:{which}", key="6", enabled=movable),
            *(_grey(label, str(n)) for n, label in enumerate(after, start=7)),
            _grey("Pin", "A"),
            _grey("Color", "B"),
            _grey("Conditions…", "C"),
        ),
    )


def _point_label(which: str) -> MenuItem:
    """A kept point's coordinates (emulator run 11, L1). Delete takes the point as well: its
    label is part of it here."""
    after = ("Store", "Variables", "Pin", "Attach", "Detach")
    return MenuItem(
        "Point label",
        items=(
            _grey("Recent", "1"),
            _grey("Attributes", "2"),
            _grey("Hide", "3"),
            MenuItem("Delete", "graphs", f"delete_object:{which}", key="4"),
            *(_grey(label, str(n)) for n, label in enumerate(after, start=5)),
            _grey("Conditions…", "A"),
        ),
    )


def _hinted(item: MenuItem) -> MenuItem:
    """Every greyed item says it is not built (the submenus shared with Menu included)."""
    if item.items:
        return replace(item, items=tuple(_hinted(inner) for inner in item.items))
    if not item.enabled and not item.hint:
        return replace(item, hint=NOT_YET)
    return item


def menu(graphs: Graphs, target: str) -> MenuItem | None:
    """The menu for `target`: `plot`, `axis`, `graph:f1`, `label:f1`, `text:0` or `point:0`
    (an index into the page's texts or kept results)."""
    found = _menu(graphs, target)
    return None if found is None else _hinted(found)


def _menu(graphs: Graphs, target: str) -> MenuItem | None:
    kind, _, which = target.partition(":")
    if kind == "axis":
        return _axis()
    if kind == "graph":
        return _graph(graphs, which) or _plot()
    if kind == "label":
        return _label(graphs, which)
    return _thing(graphs, kind, which) or _plot()


def _thing(graphs: Graphs, kind: str, which: str) -> MenuItem | None:
    """The menu of a piece of text, a point or a slider on the page; None if it is not there."""
    if kind == "text" and which.isdigit() and int(which) < len(graphs.texts):
        return _text(graphs, which)
    if kind in ("point", "pointlabel") and which.isdigit() and int(which) < len(graphs.objects):
        return _point(graphs, which) if kind == "point" else _point_label(which)
    found = [slider for slider in graphs.sliders if slider.variable == which]
    if kind == "slider" and found:
        return _slider(which, animating=bool(found[0].animating))
    return None


def _slider(variable: str, *, animating: bool = False) -> MenuItem:
    """A slider's menu, the device's mouse list (graphs2 D2): Move, Settings..., Minimize,
    Animate (Stop animate while it runs, graphs3 D16), Delete. Move is a drag here."""
    return MenuItem(
        f"Slider {variable}",
        items=(
            _grey("Move", "1"),
            MenuItem("Settings...", "graphs", f"dialog:slider_settings:{variable}", key="2"),
            MenuItem("Minimize", "graphs", f"slider_minimize:{variable}", key="3"),
            MenuItem(
                "Stop animate" if animating else "Animate",
                "graphs",
                f"slider_animate:{variable}",
                key="4",
            ),
            MenuItem("Delete", "graphs", f"slider_delete:{variable}", key="5"),
        ),
    )


def _named(graphs: Graphs, name: str) -> bool:
    return any(entry.name == name for entry in graphs.functions)


def _attributes_of(graphs: Graphs, name: str) -> None:
    if _named(graphs, name):
        graphs.tools.request = ("attributes", name)


def _delete_at(graphs: Graphs, things: list[Any], which: str) -> None:
    if which.isdigit() and int(which) < len(things):
        graphs.remember()
        del things[int(which)]
        graphs.selected.clear()  # held by list index: a later one would name its neighbour


def _label_toggle(graphs: Graphs, name: str) -> None:
    """A label's Delete, the graph's Label: one ctrl+Z step."""
    if _named(graphs, name):
        graphs.remember()
        graphs.hidden_labels ^= {name}


def _delete_graph(graphs: Graphs, name: str) -> None:
    """With its label and points; ctrl+Z brings it back."""
    if any(entry.name == name and entry.expression for entry in graphs.functions):
        graphs.selected = {("graph", name)}
        graphs.delete_selected()


def _calculate_text(graphs: Graphs, which: str) -> None:
    if which.isdigit():
        graph_actions.calculate(graphs, int(which))


def _colour(graphs: Graphs, argument: str) -> None:
    name, _, token = argument.partition(":")
    if _named(graphs, name) and token in dict(graph_actions.COLOURS):
        graphs.remember()
        graphs.attributes.setdefault(name, graph_actions.Attributes()).colour = token


def perform(graphs: Graphs, argument: str) -> bool:
    """A context menu's own `graphs` actions. False if `argument` is not one."""
    verb, _, rest = argument.partition(":")
    actions: dict[str, Callable[[], None]] = {
        "attributes_of": lambda: _attributes_of(graphs, rest),
        "delete_text": lambda: _delete_at(graphs, graphs.texts, rest),
        "delete_object": lambda: _delete_at(graphs, graphs.objects, rest),
        "label_toggle": lambda: _label_toggle(graphs, rest),
        "table_of": lambda: _table_of(graphs, rest),
        "delete_graph": lambda: _delete_graph(graphs, rest),
        "calculate_text": lambda: _calculate_text(graphs, rest),
        "pin": lambda: _toggle_pin(graphs, rest),
        "colour": lambda: _colour(graphs, rest),
    }
    if verb not in actions:
        return False
    actions[verb]()
    return True


def _toggle_pin(graphs: Graphs, argument: str) -> None:
    kind, _, which = argument.partition(":")
    if kind == graph_pick.TEXT:
        if which.isdigit() and int(which) < len(graphs.texts):
            graphs.remember()
            graphs.texts[int(which)].pinned ^= True
        return
    if kind == graph_pick.CURVE:
        which = graphs.functions[int(which)].name
    if any(entry.name == which for entry in graphs.functions):
        graphs.remember()
        graphs.attributes.setdefault(which, graph_actions.Attributes()).pinned ^= True


def _table_of(graphs: Graphs, name: str) -> None:
    """A graph's Table: the table beside the graph, as ctrl+T opens it, on this graph's column
    (added if the table does not show it)."""
    if graphs.table is None:
        graph_table.toggle(graphs)
    table = graphs.table
    if table is None:
        return
    if name not in table.columns:
        table.column = 0  # past the last: a new column
        graph_table.choose(graphs, name)
    table.column = table.columns.index(name) + 1 if name in table.columns else 1
    table.focused = True
