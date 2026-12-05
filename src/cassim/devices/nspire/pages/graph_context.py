"""The context menus of a Graphs page: what a right click or a long press on the plot offers,
by what is under it.

The lists, their order and their numbers are the device's for empty space, an axis, a graph and
a graph's label (emulator runs graphs2 and graphs4, D2). What CASSim has not built keeps its
place, greyed. The device's lists for a point and for a piece of text were not captured: they
get the list the device shows for a label, which is the one it shows for any object it only
selects.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from cassim.device.menu import MenuItem
from cassim.devices.nspire.pages import graph_analyze, graph_pick, graph_tools

if TYPE_CHECKING:
    from cassim.devices.nspire.pages.graphs import Graphs

PREFIX = "graphs_context_"


def _grey(label: str, key: str) -> MenuItem:
    return MenuItem(label, key=key, enabled=False)


def target_at(
    graphs: Graphs, x: float, y: float, reach: graph_pick.Reach = graph_pick.MOUSE
) -> str:
    """What is at screen point (x, y) by `graph_pick`'s rule (a finger reaches further than a
    mouse): `graph:f1`, `label:f1`, `text:0`, `point:0` (a point or its label), `axis`, or
    `plot` on empty space."""
    found = graph_pick.pick(graphs, x, y, reach)
    if found is None:
        return "plot"
    kind, which = found.kind, found.which
    if kind == graph_pick.CURVE:
        return f"graph:{graphs.functions[int(which)].name}"
    if kind in (graph_pick.POINT, graph_pick.POINT_LABEL):
        return f"point:{which}"
    if kind in (graph_pick.AXIS, graph_pick.AXIS_VALUE):
        return "axis"
    return f"{kind}:{which}"


def _plot() -> MenuItem:
    return MenuItem(
        "Graphs",
        items=(
            _grey("Recent", "1"),
            MenuItem("Hide/show", "graphs", "tool:hide_show", key="2"),
            _grey("Select", "3"),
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
            _grey("Hide/show", "3"),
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
    return MenuItem(
        f"Graph {name}",
        items=(
            _grey("Recent", "1"),
            _grey("Label", "2"),
            MenuItem("Attributes", "graphs", f"attributes_of:{name}", key="3"),
            MenuItem("Hide", "graphs_toggle", name, key="4"),
            MenuItem("Delete", "graphs", f"delete_graph:{name}", key="5"),
            MenuItem("Edit relation", "graphs_select", str(index), key="6"),
            replace(graph_tools.trace_menu(), key="7"),
            replace(graph_analyze.menu(), key="8"),
            _grey("Table", "9"),
            _grey("Pin", "A"),
            _grey("Color", "B"),
            _grey("Conditions…", "C"),
        ),
    )


def _object(title: str, delete: str) -> MenuItem:
    """The list for an object that is only selected. `delete` is the `graphs` argument that
    removes it, or empty where CASSim cannot."""
    return MenuItem(
        title,
        items=(
            _grey("Group", "1"),
            MenuItem("Delete", "graphs", delete, key="2") if delete else _grey("Delete", "2"),
            _grey("Pin", "3"),
            _grey("Color", "4"),
            _grey("Conditions…", "5"),
        ),
    )


def menu(graphs: Graphs, target: str) -> MenuItem | None:
    """The menu for `target`: `plot`, `axis`, `graph:f1`, `label:f1`, `text:0` or `point:0`
    (an index into the page's texts or kept results)."""
    kind, _, which = target.partition(":")
    if kind == "axis":
        return _axis()
    if kind == "graph":
        return _graph(graphs, which) or _plot()
    if kind == "label":
        return _object(f"Label {which}", "")
    if kind == "text" and which.isdigit() and int(which) < len(graphs.texts):
        return _object("Text", f"delete_text:{which}")
    if kind == "point" and which.isdigit() and int(which) < len(graphs.objects):
        return _object("Point", f"delete_object:{which}")
    return _plot()


def perform(graphs: Graphs, argument: str) -> bool:
    """A context menu's own `graphs` actions. False if `argument` is not one."""
    verb, _, rest = argument.partition(":")
    if verb == "attributes_of":
        if any(entry.name == rest for entry in graphs.functions):
            graphs.tools.request = ("attributes", rest)
    elif verb == "delete_text":
        if rest.isdigit() and int(rest) < len(graphs.texts):
            graphs.remember()
            del graphs.texts[int(rest)]
    elif verb == "delete_object":
        if rest.isdigit() and int(rest) < len(graphs.objects):
            graphs.remember()
            del graphs.objects[int(rest)]
    elif verb == "delete_graph":  # with its label and points; ctrl+Z brings it back
        if any(entry.name == rest and entry.expression for entry in graphs.functions):
            graphs.selected = {("graph", rest)}
            graphs.delete_selected()
    else:
        return False
    return True
