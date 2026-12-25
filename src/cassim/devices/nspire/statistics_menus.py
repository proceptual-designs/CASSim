"""Context menus of a Data & Statistics plot and its axes (FR-STAT-001, FR-STAT-003).

From stats4 R5-G2 and emulator run 11, R11-R1 and S1 to S4 (a right-click, a long press or
ctrl+menu): the plot's empty part, a point, box or bar (the same with Color after it), a
regression line or its label, and each axis. The device lists only what applies, so the numbers
move; what CASSim has not built (colours, Variable Bin Width, Shade Under Function, Graph Trace,
Force Categorical Y) stays grey. A categorical chart's menus were not recorded: a guess.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from cassim.device.menu import MenuItem
from cassim.devices.nspire.pages.statistics import Statistics
from cassim.stats.plots import PlotType

if TYPE_CHECKING:
    from collections.abc import Sequence

_KEYS = "123456789ABCDEF"
_ONE_VARIABLE = (
    PlotType.DOT,
    PlotType.BOX,
    PlotType.HISTOGRAM,
    PlotType.NORMAL_PROBABILITY,
)
_CHARTS = frozenset({PlotType.DOT_CHART, PlotType.BAR, PlotType.PIE})


def _item(label: str, arg: str, key: str, *, enabled: bool = True) -> MenuItem:
    return MenuItem(label, "statistics", arg, key=key, enabled=enabled)


def _grey(label: str, key: str = "") -> MenuItem:
    return MenuItem(label, key=key, enabled=False)


def zoom(key: str, *, window: bool = True) -> MenuItem:
    """The Zoom submenu; `window` False greys Window Settings and Zoom In and Out, as on a
    categorical chart (emulator run 9, R9-C6)."""
    return MenuItem(
        "Zoom",
        key=key,
        items=(
            MenuItem("Window settings…", "statistics", "wizard:window", key="1", enabled=window),
            _item("Zoom - data", "zoom-data", "2"),
            _item("Zoom - in", "zoom-tool:in", "3", enabled=window),
            _item("Zoom - out", "zoom-tool:out", "4", enabled=window),
        ),
    )


def color(key: str) -> MenuItem:
    """Line, Fill and Text Color: the device enables one of them for each mark; CASSim has no
    colour choice yet, so all three are grey."""
    return MenuItem(
        "Color",
        key=key,
        items=(_grey("Line color", "1"), _grey("Fill color", "2"), _grey("Text color", "3")),
    )


# ---- several lists on an axis (Plot Properties > Add X or Y Variable) -----------------------
# The device's menu has Add X Variable (5), Remove X Variable (7), Add Y Variable (8) and Remove
# Y Variable (A). With a list on the axis already, Add puts another beside it: on a numeric x axis
# with no Y list another dot, box or histogram plot stacked under the first, and with a numeric X
# list another scatter plot in its own colour. Add X Variable offers every list in the Problem,
# the one on the axis too (emulator run 9, R9-H1); Remove X Variable takes off the list added
# last at once (R9-H4); Remove Y Variable with several asks which (not seen on the device).


def add_variable(statistics: Statistics, axis: str, key: str = "") -> MenuItem:
    """Add X (or Y) Variable: with no list on the axis it chooses the first, as a click on the
    axis's box does; with one, it lists the numeric lists not yet on the axis."""
    label = f"Add {axis.upper()} variable"
    first = statistics.x_name if axis == "x" else statistics.y_name
    if not first:
        choices = statistics.lists if axis == "x" else statistics.numeric_lists
        # live with several X lists too (R9-H3); choosing a Y list leaves the first X list
        enabled = bool(choices)
        return MenuItem(label, "open_menu", f"statistics_{axis}", key=key, enabled=enabled)
    can_add = statistics.can_add_x() if axis == "x" else statistics.can_add_y()
    return MenuItem(label, "open_menu", f"statistics_add_{axis}", key=key, enabled=can_add)


def remove_variable(statistics: Statistics, axis: str, key: str = "") -> MenuItem:
    """Remove X (or Y) Variable: with several X lists, the one added last goes at once (R9-H4);
    with several Y lists, which one to remove."""
    label = f"Remove {axis.upper()} variable"
    names = statistics.x_names if axis == "x" else statistics.y_names
    if len(names) > 1 and axis == "x":
        return MenuItem(label, "statistics", f"remove-x:#{len(names) - 1}", key=key)
    if len(names) > 1:
        return MenuItem(
            label,
            key=key,
            items=tuple(MenuItem(name, "statistics", f"remove-{axis}:{name}") for name in names),
        )
    return MenuItem(label, "statistics", f"{axis}:", key=key, enabled=bool(names))


def add_list(statistics: Statistics, axis: str) -> MenuItem:
    """The lists Add X (or Y) Variable offers: for X every list (R9-H1), for Y the numeric
    lists not on an axis."""
    return MenuItem(
        f"Add {axis.upper()} list",
        jump=True,
        items=tuple(
            MenuItem(name, "statistics", f"add-{axis}:{name}") for name in statistics.addable(axis)
        ),
    )


def _numbered(title: str, *items: MenuItem) -> MenuItem:
    """A menu of just these items, numbered in turn."""
    keyed = (replace(item, key=key) for item, key in zip(items, _KEYS, strict=False))
    return MenuItem(title, items=tuple(keyed))


def context_menu(statistics: Statistics, target: str) -> MenuItem:
    """The menu for what was right-clicked: `x`, `y`, `regression`, a mark or the plot."""
    if target == "x":
        return _x_axis(statistics)
    if target == "y":
        return _y_axis(statistics)
    if target == "regression":
        return _regression(statistics)
    return _plot_area(statistics, mark=target in ("point", "box", "histogram"))


def _zoom(statistics: Statistics) -> MenuItem:
    return zoom("", window=statistics.plot_type not in _CHARTS)


def _plot_area(statistics: Statistics, *, mark: bool) -> MenuItem:
    """The other plot types, then the plot's own choices, then Zoom, and Color on a mark; a
    scatter plot has just Zoom and Connect Data Points (R11-S1 to S4)."""
    after = (color(""),) if mark else ()
    now = statistics.plot_type
    if now in (PlotType.SCATTER, PlotType.XY_LINE):
        connect = _item("Connect data points", "toggle-connect", "")
        return _numbered("Plot", _zoom(statistics), connect, *after)
    available = statistics.available_plot_types()
    order = [plot for plot in _ONE_VARIABLE if plot in available]
    order += [plot for plot in available if plot not in _ONE_VARIABLE]
    others = (_item(plot.value, f"plot:{plot.value}", "") for plot in order if plot is not now)
    own: tuple[MenuItem, ...] = ()
    if now is PlotType.BOX:
        extended = statistics.extend_whiskers
        label = "Show box plot outliers" if extended else "Extend box plot whiskers"
        own = (_item(label, "toggle-whiskers", ""),)
    elif now is PlotType.HISTOGRAM:
        own = (_scale(statistics), _bins())
    return _numbered("Plot", *others, *own, _zoom(statistics), *after)


def _scale(statistics: Statistics) -> MenuItem:
    now = statistics.histogram_scale
    scales = (scale for scale in ("Frequency", "Percent", "Density") if scale != now)
    return _numbered("Scale", *(_item(scale, f"histogram-scale:{scale}", "") for scale in scales))


def _bins() -> MenuItem:
    equal = _item("Equal bin width", "wizard:bin-width", "")
    return _numbered("Bin settings", equal, _grey("Variable bin width"))


def _x_axis(statistics: Statistics) -> MenuItem:
    """Add X Variable is offered with no Y list, Force Categorical X with one X list."""
    if not statistics.x_name:
        return _numbered("X axis", _first_variable("x", statistics.lists))
    force = "Force numeric X" if statistics.categorical_x else "Force categorical X"
    items = [] if statistics.more_x else [_item(force, "toggle-force-x", "")]
    if not statistics.y_name:
        items.append(add_variable(statistics, "x"))
    return _numbered("X axis", *items, remove_variable(statistics, "x"), _zoom(statistics))


def _y_axis(statistics: Statistics) -> MenuItem:
    lists = statistics.numeric_lists
    enabled = bool(statistics.x_name) and bool(lists)
    summary = MenuItem("Add Y summary list", "open_menu", "statistics_summary", enabled=enabled)
    force = _grey("Force categorical Y")
    if statistics.y_name:
        add, remove = add_variable(statistics, "y"), remove_variable(statistics, "y")
        return _numbered("Y axis", add, force, remove, _zoom(statistics))
    if statistics.summary_name:  # its heights: Remove goes back to counting (R11-R1)
        remove = _item("Remove Y variable", "summary:", "")
        return _numbered("Y axis", force, remove, summary, _zoom(statistics))
    items = [_first_variable("y", lists)]
    if not statistics.more_x:
        items.append(summary)
    if statistics.plot_type is PlotType.HISTOGRAM:
        items.append(_zoom(statistics))
    return _numbered("Y axis", *items)


def _first_variable(axis: str, lists: Sequence[str]) -> MenuItem:
    return MenuItem("Add variable", "open_menu", f"statistics_{axis}", enabled=bool(lists))


def _regression(statistics: Statistics) -> MenuItem:
    squares, residuals = statistics.residual_squares, statistics.residual_plot
    return _numbered(
        "Regression",
        _item("Remove regression", "regression:none", ""),
        _grey("Shade under function"),
        _item(
            "Hide residual squares" if squares else "Show residual squares",
            "toggle-residual-squares",
            "",
        ),
        _item(
            "Hide residual plot" if residuals else "Show residual plot", "toggle-residual-plot", ""
        ),
        _grey("Graph trace"),
        color(""),
    )
