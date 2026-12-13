"""Context menus on the marks of a Data & Statistics plot (FR-STAT-001, FR-STAT-003).

From stats4 R5-G2 (a right-click, a long press or ctrl+menu): a box plot, a histogram bar, and a
regression line or its equation label, with the Zoom and Color submenus. Numbers and grey items
are as recorded; actions CASSim has not built (colours, Variable Bin Width,
Shade Under Function, Graph Trace) stay grey so the numbering matches the device.
"""

from __future__ import annotations

from cassim.device.menu import MenuItem
from cassim.devices.nspire.pages.statistics import Statistics
from cassim.stats.plots import PlotType

TARGETS = frozenset({"box", "histogram", "regression"})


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


def _plot(plot: PlotType, key: str, statistics: Statistics | None = None) -> MenuItem:
    enabled = statistics is None or plot in statistics.available_plot_types()
    return _item(plot.value, f"plot:{plot.value}", key, enabled=enabled)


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


def context_menu(statistics: Statistics, target: str) -> MenuItem | None:
    if target == "box":
        return MenuItem(
            "Box plot",
            items=(
                _plot(PlotType.DOT, "1"),
                # one list's only: not with several X lists (stacked box plots)
                _plot(PlotType.HISTOGRAM, "2", statistics),
                _plot(PlotType.NORMAL_PROBABILITY, "3", statistics),
                _item(
                    "Show box plot outliers"
                    if statistics.extend_whiskers
                    else "Extend box plot whiskers",
                    "toggle-whiskers",
                    "4",
                ),
                zoom("5"),
                color("6"),
            ),
        )
    if target == "histogram":
        scales = tuple(
            scale
            for scale in ("Frequency", "Percent", "Density")
            if scale != statistics.histogram_scale
        )
        return MenuItem(
            "Histogram",
            items=(
                _plot(PlotType.DOT, "1"),
                _plot(PlotType.BOX, "2"),
                _plot(PlotType.NORMAL_PROBABILITY, "3"),
                MenuItem(
                    "Scale",
                    key="4",
                    items=tuple(
                        _item(scale, f"histogram-scale:{scale}", str(number))
                        for number, scale in enumerate(scales, start=1)
                    ),
                ),
                MenuItem(
                    "Bin settings",
                    key="5",
                    items=(
                        _item("Equal bin width", "wizard:bin-width", "1"),
                        _grey("Variable bin width", "2"),
                    ),
                ),
                zoom("6"),
                color("7"),
            ),
        )
    if target == "regression":
        return MenuItem(
            "Regression",
            items=(
                _item("Remove regression", "regression:none", "1"),
                _grey("Shade under function", "2"),
                _item(
                    "Hide residual squares"
                    if statistics.residual_squares
                    else "Show residual squares",
                    "toggle-residual-squares",
                    "3",
                ),
                _item(
                    "Hide residual plot" if statistics.residual_plot else "Show residual plot",
                    "toggle-residual-plot",
                    "4",
                ),
                _grey("Graph trace", "5"),
                color("6"),
            ),
        )
    return None
