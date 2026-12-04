"""The Data & Statistics page model (FR-STAT-001, FR-STAT-003, FR-STAT-005)."""

from __future__ import annotations

import math
import re
import statistics as py_statistics
import weakref
from collections.abc import Callable
from fractions import Fraction
from typing import TYPE_CHECKING, Any

from cassim.core.compat.statistics import Fit, fit_regression
from cassim.core.results import VariableInfo
from cassim.device.wizard import Field, Wizard
from cassim.devices.nspire.statistics_plot import PValuePlot, p_value_scene
from cassim.graph.scene import Dots, Label, Layer, Point, Scene, Shape
from cassim.stats.data import DataValue, NumericExpression, as_numbers, parse_items
from cassim.stats.plots import (
    PlotData,
    PlottedPoint,
    PlotType,
    dot_data_at,
    dot_points,
    plot_scene,
    scatter_data_at,
    scatter_points,
    zoomed_window,
)

if TYPE_CHECKING:
    from cassim.core.session import Session
    from cassim.device.engine import RemoteSession
    from cassim.doc.document import Page, Problem

type PlotPoint = tuple[float, float]
MIN_NORMAL_SAMPLE = 2
WINDOW_FIELDS = 4

REGRESSIONS = (
    ("LinRegMx", "Linear (mx+b)"),
    ("LinRegBx", "Linear (a+bx)"),
    ("MedMed", "Median-Median"),
    ("QuadReg", "Quadratic"),
    ("CubicReg", "Cubic"),
    ("QuartReg", "Quartic"),
    ("PowerReg", "Power"),
    ("ExpReg", "Exponential"),
    ("LnReg", "Logarithmic"),
    ("SinReg", "Sinusoidal"),
    ("Logistic", "Logistic (d=0)"),
    ("LogisticD", "Logistic (d≠0)"),
)


# The selected points of a Problem, by list row: one set for every plot of the Problem, so a point
# selected in one plot is selected in the others (R5-G1). Not saved (R5-Q3).
_SELECTIONS: weakref.WeakKeyDictionary[object, set[int]] = weakref.WeakKeyDictionary()


def selected_rows(session: object) -> set[int]:
    return _SELECTIONS.setdefault(session, set())


def _float_values(values: tuple[DataValue, ...]) -> tuple[float | None, ...]:
    return as_numbers(values)


def _fraction(value: float) -> Fraction:
    return Fraction(str(value))


def _fit_label(command: str, fit: Fit) -> str:
    equation = {
        "LinRegMx": "m·x+b",
        "LinRegBx": "a+b·x",
        "MedMed": "m·x+b",
        "QuadReg": "a·x²+b·x+c",
        "CubicReg": "a·x³+b·x²+c·x+d",
        "QuartReg": "a·x⁴+b·x³+c·x²+d·x+e",
        "PowerReg": "a·x^b",
        "ExpReg": "a·b^x",
        "LnReg": "a+b·ln(x)",
        "SinReg": "a·sin(b·x+c)+d",
        "Logistic": "c/(1+a·ⅇ^(-b·x))",
        "LogisticD": "c/(1+a·ⅇ^(-b·x))+d",
    }[command]
    for name, value in fit.coefficients.items():
        equation = re.sub(rf"(?<![A-Za-z]){name}(?![A-Za-z])", _format(value), equation)
    score = f", r²={fit.r_squared:.6g}" if fit.r_squared is not None else ""
    return f"y = {equation}{score}"


class Statistics:
    """A view over list variables in one Problem; no data is copied into the document."""

    def __init__(self, session: Session | RemoteSession) -> None:
        self.session = session
        self.x_name = ""
        self.y_name = ""
        self.summary_name = ""
        self.split_name = ""
        self.plot_type = PlotType.DOT
        self.force_categorical_x = False
        self.force_numeric_x = False
        self.connect_points = False
        self.show_all_labels = False
        self.extend_whiskers = False
        self.category_order = "Alpha Order"
        self.histogram_width = 1.0
        self.histogram_scale = "Frequency"
        self.regression = ""
        self.residual_plot = False
        self.residual_squares = False
        self.normal_pdf = False
        self.function_text = ""
        self.plot_value_text = ""
        self.window: tuple[float, float, float, float] | None = None
        # Window/Zoom > Zoom - In or Out: a tool until Esc, a click zooms by 2 about it (R8-C5)
        self.zoom_tool = ""
        # A shaded test's density, when this page was made to show one: a test with Shade P
        # Value on a full 2×2 page gets a page of its own (emulator run 7, R7-C4).
        self.shade: PValuePlot | None = None
        # the sheet whose test made this page, so ctrl+Z here steps the sheet back (R8-FU-5);
        # not saved
        self.shade_owner: object | None = None
        self.message = ""
        self._rows: dict[str, VariableInfo] = {}
        self._values: dict[str, tuple[DataValue, ...]] = {}
        self._revisions: dict[str, int] = {}
        self._scene_size: tuple[float, float, bool, frozenset[int]] | None = None
        self._scene: Scene | None = None
        # Lists this page has seen in the session. A chosen list is dropped only when it has
        # gone (deleted), not when it has not arrived yet: a saved page is loaded before the
        # browser's engine has replayed the sheet that defines its lists.
        self._seen_lists: set[str] = set()
        # No variable is chosen for a new page: it shows the first list as a caption plot until
        # one is (emulator runs 3, 5 and 7; `_caption_scene`).
        self.update()

    @property
    def lists(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                (
                    name
                    for name, row in self._rows.items()
                    if row.items is not None and row.text.startswith("{")
                ),
                key=str.casefold,
            )
        )

    @property
    def numeric_lists(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in self.lists
            if any(isinstance(value, float) for value in self._values.get(name, ()))
        )

    @property
    def category_lists(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in self.lists
            if any(isinstance(value, str) for value in self._values.get(name, ()))
        )

    @property
    def categorical_x(self) -> bool:
        return self.force_categorical_x or (
            not self.force_numeric_x and self._categorical(self.x_name)
        )

    def update(self) -> None:
        rows = self.session.variables()
        names = {row.name for row in rows}
        self._rows = {row.name: row for row in rows}
        self._values = {name: values for name, values in self._values.items() if name in names}
        self._revisions = {
            name: revision for name, revision in self._revisions.items() if name in names
        }
        for row in rows:
            if row.items is None or not row.text.startswith("{"):
                continue
            revision = self.session.revision_of(row.name)
            if self._revisions.get(row.name) != revision:
                self._values[row.name] = parse_items(row.items)
                self._revisions[row.name] = revision
                self._scene = None
        present = set(self.lists)
        self._seen_lists |= present
        for attribute in ("x_name", "y_name", "summary_name", "split_name"):
            name = getattr(self, attribute)
            if name and name not in present and name in self._seen_lists:
                setattr(self, attribute, "")  # the list was deleted
                self._scene = None

    def available_plot_types(self) -> tuple[PlotType, ...]:
        if not self.x_name:
            return ()
        if self.summary_name:  # a numeric X List summarised is a histogram (R5-Q2)
            return (
                (PlotType.HISTOGRAM,)
                if not self.categorical_x
                else (PlotType.BAR,)
                if self.split_name
                else (PlotType.BAR, PlotType.PIE)
            )
        if self.y_name and self.categorical_x:
            return (
                PlotType.DOT,
                PlotType.BOX,
                PlotType.HISTOGRAM,
                PlotType.NORMAL_PROBABILITY,
            )
        if self.categorical_x:
            return (
                (PlotType.DOT_CHART, PlotType.BAR)
                if self.split_name
                else (
                    PlotType.DOT_CHART,
                    PlotType.BAR,
                    PlotType.PIE,
                )
            )
        if self.y_name:
            return (
                PlotType.SCATTER,
                PlotType.XY_LINE,
            )
        return (PlotType.DOT, PlotType.BOX, PlotType.HISTOGRAM, PlotType.NORMAL_PROBABILITY)

    def perform(self, action: str) -> None:
        """Apply one menu action and invalidate the cached scene."""
        self.message = ""
        name, _, value = action.partition(":")
        if name in {"x", "y", "summary", "split"}:
            self._select_variable(name, value)
        elif name.startswith("toggle-"):
            self._toggle(name)
        elif name == "wizard":
            self.message = value
            return
        elif name == "clear":
            self._clear()
        elif name == "zoom":
            self.zoom(*(float(part) for part in value.split(",")))
        elif name == "zoom-tool":
            self.zoom_tool = value if value in ("in", "out") else ""
            self.message = f"Zoom - {value}: click the plot" if self.zoom_tool else ""
        elif not self._set_option(name, value):
            self.message = f"Unsupported Data & Statistics action: {action}"
            return
        self._scene = None

    def _select_variable(self, name: str, value: str) -> None:
        match name:
            case "x":
                self.x_name = value
                self.summary_name = ""
                self.force_categorical_x = False
                self.force_numeric_x = False
                self.plot_type = self._default_plot_type()
            case "y":
                self.y_name = value
                if value:
                    self.plot_type = self._default_plot_type()
            case "summary":
                self.summary_name = value
                self.split_name = ""
                self.plot_type = PlotType.BAR if self.categorical_x else PlotType.HISTOGRAM
            case "split":
                self.split_name = value
        self._scene = None

    def _default_plot_type(self) -> PlotType:
        if self.categorical_x:
            return PlotType.DOT if self.y_name else PlotType.DOT_CHART
        return PlotType.SCATTER if self.y_name else PlotType.DOT

    def _set_option(self, name: str, value: str) -> bool:
        match name:
            case "plot":
                self.plot_type = PlotType(value)
            case "regression":
                self.regression = "" if value == "none" else value
                self.residual_plot = False
                self.residual_squares = False
            case "set-function":
                self.function_text = value
            case "sort-order":
                if value in ("List Order", "Value Order", "Alpha Order"):
                    self.category_order = value
            case "histogram-scale":
                self.histogram_scale = value
            case "zoom-data":
                self.window = None
            case _:
                return False
        return True

    def _toggle(self, name: str) -> None:
        match name:
            case "toggle-force-x":
                if self._categorical(self.x_name):
                    self.force_numeric_x = not self.force_numeric_x
                    self.force_categorical_x = False
                else:
                    self.force_categorical_x = not self.force_categorical_x
                    self.force_numeric_x = False
                self.plot_type = self._default_plot_type()
            case "toggle-connect":
                self.connect_points = not self.connect_points
            case "toggle-labels":
                self.show_all_labels = not self.show_all_labels
            case "toggle-whiskers":
                self.extend_whiskers = not self.extend_whiskers
            case "toggle-residual-plot":
                self.residual_plot = not self.residual_plot
            case "toggle-residual-squares":
                self.residual_squares = not self.residual_squares
            case "toggle-normal-pdf":
                self.normal_pdf = not self.normal_pdf
            case _:
                self.message = f"Unsupported Data & Statistics action: {name}"
        self._scene = None

    def _clear(self) -> None:
        self.x_name = self.y_name = self.summary_name = self.split_name = ""
        self.force_categorical_x = self.force_numeric_x = False
        self.regression = ""
        self.residual_plot = self.residual_squares = self.normal_pdf = False
        self.function_text = ""
        self.plot_value_text = ""
        self.plot_type = PlotType.DOT
        self._scene = None

    def wizard(self, action: str) -> Wizard:
        match action:
            case "window":
                if self.plot_type is PlotType.BOX:
                    # XMin and XMax only, the data's range padded by a tenth (R8-C5: 0.3, 8.7)
                    xmin, xmax, _, _ = self.window or self._padded_window()
                    fields = (
                        Field("xmin", "XMin", _format(xmin)),
                        Field("xmax", "XMax", _format(xmax)),
                    )
                    return Wizard("Window settings", fields)
                if self.plot_type is PlotType.HISTOGRAM:
                    xmin, xmax, _, ymax = self.window or self._default_histogram_window()
                    fields = (
                        Field("xmin", "XMin", _format(xmin)),
                        Field("xmax", "XMax", _format(xmax)),
                        Field("ymax", "YMax", _format(ymax)),
                    )
                    return Wizard("Window settings", fields)
                xmin, xmax, ymin, ymax = self.window or self._default_window()
                fields = tuple(
                    Field(name, label, _format(value))
                    for name, label, value in (
                        ("xmin", "XMin", xmin),
                        ("xmax", "XMax", xmax),
                        ("ymin", "YMin", ymin),
                        ("ymax", "YMax", ymax),
                    )
                )
                return Wizard("Window settings", fields)
            case "function":
                return Wizard(
                    "Plot function", (Field("expression", "f(x)", self.function_text or "x"),)
                )
            case "value":
                return Wizard("Plot value", (Field("x", "x", self.plot_value_text or "0"),))
            case "bin-width":
                return Wizard(
                    "Equal bin width settings",
                    (Field("width", "Width", _format(self.histogram_width)),),
                )
        raise ValueError(f"unknown statistics dialog: {action}")

    def finish_wizard(self, action: str, values: dict[str, str]) -> list[str]:
        problem = ""
        try:
            match action:
                case "window":
                    problem = self._finish_window(values)
                case "function":
                    problem = self._finish_text(values, "expression", "function")
                case "value":
                    problem = self._finish_text(values, "x", "value")
                case "bin-width":
                    problem = self._finish_bin_width(values)
                case _:
                    problem = f"Unknown statistics dialog: {action}"
        except ValueError, KeyError:
            problem = "Enter valid numeric values."
        if problem:
            return [problem]
        self._scene = None
        return []

    def _finish_window(self, values: dict[str, str]) -> str:
        xmin = float(values["xmin"])
        xmax = float(values["xmax"])
        if self.plot_type is PlotType.BOX:
            if not all(math.isfinite(value) for value in (xmin, xmax)) or xmin >= xmax:
                return "Window minimums must be less than their maximums."
            _, _, ymin, ymax = self.window or self._padded_window()
            self.window = (xmin, xmax, ymin, ymax)
            return ""
        if self.plot_type is PlotType.HISTOGRAM:
            ymax = float(values["ymax"])
            if (
                not all(math.isfinite(value) for value in (xmin, xmax, ymax))
                or xmin >= xmax
                or ymax <= 0
            ):
                return "Window minimums must be less than their maximums."
            self.window = (xmin, xmax, 0.0, ymax)
            return ""
        ymin = float(values["ymin"])
        ymax = float(values["ymax"])
        bounds = xmin, xmax, ymin, ymax
        if not all(math.isfinite(value) for value in bounds) or xmin >= xmax or ymin >= ymax:
            return "Window minimums must be less than their maximums."
        self.window = bounds
        return ""

    def _finish_text(self, values: dict[str, str], key: str, kind: str) -> str:
        expression = values[key].strip()
        if not expression:
            return "Enter a function of x." if kind == "function" else "Enter a numeric x value."
        numeric = NumericExpression(
            {"x": Fraction(1)} if kind == "function" else {},
            self._numeric_lists(),
        )
        try:
            numeric.validate(expression)
        except SyntaxError, ValueError:
            return (
                "Enter a supported numeric function of x."
                if kind == "function"
                else "Enter a supported numeric expression."
            )
        if kind == "function":
            self.function_text = expression
        else:
            self.plot_value_text = expression
        return ""

    def _finish_bin_width(self, values: dict[str, str]) -> str:
        width = float(values["width"])
        if not math.isfinite(width) or width <= 0:
            return "Width must be a positive number."
        self.histogram_width = width
        return ""

    def plot_data(self) -> PlotData:
        self.update()
        x = self._values.get(self.x_name, ())
        if self.force_numeric_x:
            x = tuple(_numeric_text(value) for value in x)
        y = self._values.get(self.y_name, ())
        summary_values = _float_values(self._values.get(self.summary_name, ()))
        split = self._values.get(self.split_name, ())
        regression_points: tuple[PlotPoint, ...] = ()
        residuals: tuple[PlotPoint, ...] = ()
        regression_label = ""
        residual_squares: float | None = None
        if self.regression and x and y:
            pairs = [
                (float(xv), float(yv))
                for xv, yv in zip(x, y, strict=False)
                if isinstance(xv, float) and isinstance(yv, float)
            ]
            if len(pairs) > 1:
                fit = self._fit(pairs)
                if fit is not None:
                    low, high = min(px for px, _ in pairs), max(px for px, _ in pairs)
                    if low == high:
                        low, high = low - 1, high + 1
                    regression_points = self._sample(fit.predict, low, high)
                    residuals = tuple((px, py - fit.predict(px)) for px, py in pairs)
                    residual_squares = sum(value * value for _, value in residuals)
                    regression_label = _fit_label(self.regression, fit)
        function = self._function_points()
        plot_value = self._plot_value()
        distribution = y if y and self.categorical_x else x
        normal_pdf = (
            self._normal_curve(distribution, self.histogram_width, self.histogram_scale)
            if self.normal_pdf
            else ()
        )
        plot_type = self.plot_type
        if self.force_categorical_x and plot_type not in (
            PlotType.DOT_CHART,
            PlotType.BAR,
            PlotType.PIE,
        ):
            plot_type = PlotType.DOT_CHART
        if self.summary_name and plot_type is PlotType.DOT_CHART:
            plot_type = PlotType.BAR
        return PlotData(
            plot_type=plot_type,
            x_name=self.x_name,
            x=x,
            y_name=self.y_name,
            y=y,
            summary=summary_values,
            summary_name=self.summary_name,
            split_name=self.split_name,
            split=split,
            force_categorical_x=self.force_categorical_x,
            category_order=self.category_order,
            connect_points=self.connect_points,
            show_all_labels=self.show_all_labels,
            extend_whiskers=self.extend_whiskers,
            histogram_width=self.histogram_width,
            histogram_scale=self.histogram_scale,
            regression=regression_points,
            regression_label=regression_label,
            residuals=residuals,
            residual_plot=self.residual_plot and bool(residuals),
            residual_squares=residual_squares if self.residual_squares else None,
            normal_pdf=normal_pdf,
            function=function,
            function_label=self.function_text,
            plot_value=plot_value,
            window=self.window,
            selected=frozenset(self.selected),
        )

    def scene(self, width: float, height: float, *, axis_labels: bool = True) -> Scene:
        if self.shade is not None:
            return p_value_scene(self.shade, width, height)
        self.update()
        if not self.x_name and not self.y_name and self.lists:
            return self._caption_scene(width, height)
        # the selection is the Problem's, so another plot may have changed it
        size = (width, height, axis_labels, frozenset(self.selected))
        if self._scene is None or self._scene_size != size:
            self._scene = plot_scene(self.plot_data(), width, height, axis_labels=axis_labels)
            self._scene_size = size
        return self._scene

    def _caption_scene(self, width: float, height: float) -> Scene:
        """A page with no variable chosen yet shows the alphabetically first list as loose dots
        labelled with its values, under `Caption: name` (emulator runs 3, 5 and 7: `cat` among
        cat, fr, xs and ys; `xs` among xs and ys). Clicking an axis box still chooses. There is a
        dot for each row of the longest list; those past the caption list's end have no label
        (run 8, R8-C7: `a1` of 3 values among 8-value `ys` labels 3 of 8 dots)."""
        name = self.lists[0]
        values = self._values.get(name, ())
        count = max((len(self._values.get(other, ())) for other in self.lists), default=0)
        dots: list[Point] = []
        labels: list[Shape] = [Label(8, 6, f"Caption: {name}", size=12)]
        golden = (math.sqrt(5) - 1) / 2
        for index in range(max(count, len(values))):
            # spread over the plot without a pattern, the same way every time
            x = 24 + (width - 60) * ((index * golden + 0.37) % 1)
            y = 30 + (height - 70) * ((index * golden * golden + 0.61) % 1)
            dots.append((x, y))
            if index >= len(values):
                continue
            value = values[index]
            text = _format(value) if isinstance(value, float) else str(value or "")
            labels.append(Label(x + 6, y - 16, text, size=11, colour="axis"))
        return Scene(
            width,
            height,
            (Layer("caption", (Dots(tuple(dots)), *labels)),),
        )

    def plotted_points(self, width: float, height: float) -> tuple[PlottedPoint, ...]:
        data = self.plot_data()
        if self.y_name and self.plot_type in (PlotType.SCATTER, PlotType.XY_LINE):
            return scatter_points(data, width, height)
        if not self.y_name and self.plot_type is PlotType.DOT:
            return dot_points(data, width, height)
        return ()

    def zoom(self, width: float, height: float, factor: float, x: float, y: float) -> None:
        """Zoom by `factor` about a screen point of the plot: the wheel and a pinch (Simon's
        note 4). The new window is kept, as one set in Window Settings is."""
        window = zoomed_window(self.plot_data(), (width, height), factor, (x, y))
        if window is not None:
            self.window = window
            self._scene = None

    def drag_value_at(
        self, width: float, height: float, screen_x: float, screen_y: float
    ) -> tuple[float, float] | None:
        data = self.plot_data()
        if self.y_name and self.plot_type in (PlotType.SCATTER, PlotType.XY_LINE):
            return scatter_data_at(data, width, height, screen_x, screen_y)
        if not self.y_name and self.plot_type is PlotType.DOT:
            x = dot_data_at(data, width, height, screen_x, screen_y)
            return (x, 0.0) if x is not None else None
        return None

    @property
    def selected(self) -> set[int]:
        """The Problem's selected list rows (0 is the first)."""
        return selected_rows(self.session)

    def select(self, index: int | None) -> None:
        """A click on a point adds its row to the selection; a click on nothing clears it."""
        if index is None:
            self.selected.clear()
        else:
            self.selected.add(index)
        self._scene = None

    def drag_expression(self, index: int, x: float, y: float) -> str | None:
        """Where a dragged point goes, as assignments to its lists. A selected point takes every
        selected point with it, by the same amount in each coordinate (R5-G1)."""
        rows = sorted(self.selected) if index in self.selected else [index]
        own = self._drag_one(index, x, y)
        if own is None or len(rows) == 1:
            return own
        x_values = self._values.get(self.x_name, ())
        y_values = self._values.get(self.y_name, ()) if self.y_name else ()
        start_x = x_values[index]
        start_y = y_values[index] if index < len(y_values) else 0.0
        if not isinstance(start_x, float) or not isinstance(start_y, float):
            return own
        dx, dy = x - start_x, y - start_y
        moved = []
        for row in rows:
            row_x = x_values[row] if row < len(x_values) else None
            row_y = y_values[row] if row < len(y_values) else 0.0
            if not isinstance(row_x, float) or not isinstance(row_y, float):
                continue
            expression = self._drag_one(row, row_x + dx, row_y + dy)
            if expression is not None:
                moved.append(expression)
        return ":".join(moved) or own

    def _drag_one(self, index: int, x: float, y: float) -> str | None:
        if (
            not self.x_name
            or index < 0
            or not math.isfinite(x)
            or not math.isfinite(y)
            or index >= len(self._values.get(self.x_name, ()))
        ):
            return None
        x_values = self._values.get(self.x_name, ())
        x_value = _numeric_text(x_values[index]) if self.force_numeric_x else x_values[index]
        if not isinstance(x_value, float):
            return None
        x_step, y_step = self._drag_steps()
        if not self.y_name and self.plot_type is PlotType.DOT:
            return f"{self.x_name}[{index + 1}]:={_input_number(x, x_step)}"
        if (
            self.plot_type not in (PlotType.SCATTER, PlotType.XY_LINE)
            or not self.y_name
            or self.x_name == self.y_name
        ):
            return None
        y_values = self._values.get(self.y_name, ())
        if index >= len(y_values) or not isinstance(y_values[index], float):
            return None
        return (
            f"{self.x_name}[{index + 1}]:={_input_number(x, x_step)}:"
            f"{self.y_name}[{index + 1}]:={_input_number(y, y_step)}"
        )

    def _drag_steps(self) -> tuple[float, float]:
        """How finely a dragged point's coordinates are stored: about a ten-thousandth of each
        axis's range, rounded up to a power of ten. On a window of x 0 to 100 and y 0 to 1000 a
        drag stores 40.06 and 567.8 (emulator run 7, R7-C1); on run 6's small window, 6.949."""
        if self.window is not None:
            xmin, xmax, ymin, ymax = self.window
        else:
            xmin, xmax, ymin, ymax = self._default_window()
            # the automatic window has a margin of a tenth of the data's range on each side
            xmin, xmax = xmin - (xmax - xmin) / 10, xmax + (xmax - xmin) / 10
            ymin, ymax = ymin - (ymax - ymin) / 10, ymax + (ymax - ymin) / 10
        return _drag_step(xmax - xmin), _drag_step(ymax - ymin)

    def _fit(self, pairs: list[tuple[float, float]]) -> Fit | None:
        try:
            return fit_regression(
                self.regression,
                [_fraction(x) for x, _ in pairs],
                [_fraction(y) for _, y in pairs],
            )
        except (ValueError, ZeroDivisionError, OverflowError) as error:
            self.message = str(error) or "The selected regression cannot be fitted to these data."
            return None

    @staticmethod
    def _sample(
        function: Callable[[float], float], low: float, high: float
    ) -> tuple[PlotPoint, ...]:
        points = []
        for step in range(101):
            x = low + (high - low) * step / 100
            try:
                y = float(function(x))
            except ValueError, ZeroDivisionError, OverflowError:
                continue
            if math.isfinite(y):
                points.append((x, y))
        return tuple(points)

    def _function_points(self) -> tuple[PlotPoint, ...]:
        if not self.function_text or not self.x_name or not self.y_name:
            return ()
        xs = _float_values(self._values.get(self.x_name, ()))
        if self.force_numeric_x:
            xs = _float_values(
                tuple(_numeric_text(value) for value in self._values.get(self.x_name, ()))
            )
        values = tuple(value for value in xs if value is not None)
        if not values:
            return ()
        low, high = min(values), max(values)
        numeric_lists = self._numeric_lists()

        def evaluate(x: float) -> float:
            return float(
                NumericExpression({"x": _fraction(x)}, numeric_lists).evaluate(self.function_text)
            )

        return self._sample(evaluate, low, high)

    def _numeric_lists(self) -> dict[str, tuple[Fraction, ...]]:
        return {
            name: tuple(_fraction(value) for value in values if isinstance(value, float))
            for name, values in self._values.items()
        }

    def _plot_value(self) -> float | None:
        if not self.plot_value_text:
            return None
        try:
            return float(
                NumericExpression(lists=self._numeric_lists()).evaluate(self.plot_value_text)
            )
        except SyntaxError, ValueError, ZeroDivisionError, OverflowError:
            self.message = "Plot Value must be a numeric expression."
            return None

    @staticmethod
    def _normal_curve(
        values: tuple[DataValue, ...], bin_width: float, scale: str
    ) -> tuple[PlotPoint, ...]:
        numbers = _float_values(values)
        numbers = tuple(value for value in numbers if value is not None)
        if len(numbers) < MIN_NORMAL_SAMPLE:
            return ()
        mean = py_statistics.mean(numbers)
        deviation = py_statistics.pstdev(numbers)
        if deviation == 0:
            return ()
        low, high = min(numbers), max(numbers)
        factor = {
            "Frequency": len(numbers) * bin_width,
            "Percent": 100 * bin_width,
            "Density": 1.0,
        }[scale]
        return tuple(
            (
                x,
                factor
                * math.exp(-0.5 * ((x - mean) / deviation) ** 2)
                / (deviation * math.sqrt(math.tau)),
            )
            for x in (low + (high - low) * step / 100 for step in range(101))
        )

    def _categorical(self, name: str) -> bool:
        return any(isinstance(value, str) for value in self._values.get(name, ()))

    def _padded_window(self) -> tuple[float, float, float, float]:
        """The automatic window: the data's range with a tenth of it added at each end."""
        xmin, xmax, ymin, ymax = self._default_window()
        x_pad, y_pad = (xmax - xmin) / 10, (ymax - ymin) / 10
        return xmin - x_pad, xmax + x_pad, ymin - y_pad, ymax + y_pad

    def _default_window(self) -> tuple[float, float, float, float]:
        xs = _float_values(self._values.get(self.x_name, ()))
        if self.force_numeric_x:
            xs = _float_values(
                tuple(_numeric_text(value) for value in self._values.get(self.x_name, ()))
            )
        ys = _float_values(self._values.get(self.y_name, ()))
        x = tuple(value for value in xs if value is not None) or (0.0, 1.0)
        y = tuple(value for value in ys if value is not None) or (0.0, 1.0)
        x_min, y_min = min(x), min(y)
        x_max = max(x) if x_min != max(x) else x_min + 1
        y_max = max(y) if y_min != max(y) else y_min + 1
        return x_min, x_max, y_min, y_max

    def _default_histogram_window(self) -> tuple[float, float, float, float]:
        values = self._values.get(self.y_name, ()) if self.y_name and self.categorical_x else ()
        numbers = _float_values(values or self._values.get(self.x_name, ()))
        if self.force_numeric_x:
            numbers = _float_values(
                tuple(_numeric_text(value) for value in self._values.get(self.x_name, ()))
            )
        numbers = tuple(value for value in numbers if value is not None)
        if not numbers:
            return self._default_window()
        width = self.histogram_width
        low, high = min(numbers), max(numbers)
        xmin = low - width / 2
        xmax = high + width / 2
        counts: dict[int, int] = {}
        for value in numbers:
            index = math.floor((value - low) / width)
            counts[index] = counts.get(index, 0) + 1
        maximum = max(counts.values(), default=1)
        if self.histogram_scale == "Percent":
            maximum = maximum / len(numbers) * 100
        elif self.histogram_scale == "Density":
            maximum = maximum / (len(numbers) * width)
        return xmin, xmax, 0.0, float(maximum) * 1.15


def _format(value: float) -> str:
    return f"{value:.6g}"


# A dragged point's value is stored to about a ten-thousandth of its axis's range (`_drag_step`):
# 6.949 on run 6's small window, 40.06 and 567.8 on run 7's window of 0 to 100 by 0 to 1000.
_DRAG_PLACES = 3  # when the window has no size to go by
_DRAG_STEPS = 10_000  # a dragged coordinate is stored to about a ten-thousandth of the axis


def _drag_step(span: float) -> float:
    if not math.isfinite(span) or span <= 0:
        return 10.0**-_DRAG_PLACES
    return 10.0 ** math.ceil(math.log10(span / _DRAG_STEPS))


def _input_number(value: float, step: float = 10.0**-_DRAG_PLACES) -> str:
    places = max(0, -round(math.log10(step)))
    rounded = round(round(value / step) * step, places) + 0.0  # + 0.0 turns -0.0 into 0.0
    return re.sub(r"[eE]", "ᴇ", format(rounded, ".15g"))


def _numeric_text(value: DataValue) -> DataValue:
    if not isinstance(value, str):
        return value
    try:
        result = float(NumericExpression().evaluate(value))
    except SyntaxError, ValueError, ZeroDivisionError, OverflowError:
        return None
    return result if math.isfinite(result) else None


def new_statistics(problem: Problem) -> Statistics:
    return Statistics(problem.session)


def dump_statistics(statistics: Statistics) -> dict[str, Any]:
    return {
        "x": statistics.x_name,
        "y": statistics.y_name,
        "summary": statistics.summary_name,
        "split": statistics.split_name,
        "plot": statistics.plot_type.value,
        "force_categorical_x": statistics.force_categorical_x,
        "force_numeric_x": statistics.force_numeric_x,
        "connect_points": statistics.connect_points,
        "show_all_labels": statistics.show_all_labels,
        "extend_whiskers": statistics.extend_whiskers,
        "category_order": statistics.category_order,
        "histogram_width": statistics.histogram_width,
        "histogram_scale": statistics.histogram_scale,
        "regression": statistics.regression,
        "residual_plot": statistics.residual_plot,
        "residual_squares": statistics.residual_squares,
        "normal_pdf": statistics.normal_pdf,
        "function": statistics.function_text,
        "plot_value": statistics.plot_value_text,
        "window": list(statistics.window) if statistics.window is not None else None,
        "shade": _dump_shade(statistics.shade),
    }


def _dump_shade(plot: PValuePlot | None) -> dict[str, Any] | None:
    if plot is None:
        return None
    return {
        "variable": plot.variable,
        "alternative": plot.alternative,
        "statistic": plot.statistic,
        "p_value": plot.p_value,
        "df": plot.df,
    }


def _load_shade(saved: object) -> PValuePlot | None:
    if not isinstance(saved, dict):
        return None
    numbers = {}
    for key in ("statistic", "p_value", "df"):
        value = saved.get(key)
        ok = isinstance(value, int | float) and not isinstance(value, bool)
        numbers[key] = float(value) if ok and math.isfinite(value) else None
    variable = saved.get("variable") if saved.get("variable") in ("z", "t") else "z"
    alternative = saved.get("alternative")
    if alternative not in (0, 1, 2) or isinstance(alternative, bool):
        alternative = 0
    if numbers["statistic"] is None or numbers["p_value"] is None:
        return None
    return PValuePlot(
        numbers["statistic"], numbers["p_value"], int(alternative), str(variable), numbers["df"]
    )


def load_statistics(statistics: Statistics, data: dict[str, Any]) -> Statistics:
    statistics.shade = _load_shade(data.get("shade"))
    statistics.x_name = _saved_text(data.get("x"))
    statistics.y_name = _saved_text(data.get("y"))
    statistics.summary_name = _saved_text(data.get("summary"))
    statistics.split_name = _saved_text(data.get("split"))
    try:
        statistics.plot_type = PlotType(data.get("plot", PlotType.DOT.value))
    except ValueError:
        statistics.plot_type = PlotType.DOT
    for key in (
        "force_categorical_x",
        "force_numeric_x",
        "connect_points",
        "show_all_labels",
        "extend_whiskers",
        "residual_plot",
        "residual_squares",
        "normal_pdf",
    ):
        setattr(statistics, key, data.get(key) is True)
    if data.get("category_order") in ("List Order", "Value Order", "Alpha Order"):
        statistics.category_order = data["category_order"]
    width = data.get("histogram_width", 1.0)
    if (
        isinstance(width, int | float)
        and not isinstance(width, bool)
        and math.isfinite(width)
        and width > 0
    ):
        statistics.histogram_width = float(width)
    scale = data.get("histogram_scale")
    if scale in ("Frequency", "Percent", "Density"):
        statistics.histogram_scale = scale
    statistics.regression = _saved_text(data.get("regression"))
    if statistics.regression not in {command for command, _ in REGRESSIONS}:
        statistics.regression = ""
    statistics.function_text = _saved_text(data.get("function"))
    statistics.plot_value_text = _saved_text(data.get("plot_value"))
    window = data.get("window")
    if (
        isinstance(window, list)
        and len(window) == WINDOW_FIELDS
        and all(
            isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)
            for value in window
        )
        and window[0] < window[1]
        and window[2] < window[3]
    ):
        statistics.window = (
            float(window[0]),
            float(window[1]),
            float(window[2]),
            float(window[3]),
        )
    statistics.update()
    statistics._scene = None
    statistics._scene_size = None
    return statistics


def _saved_text(value: object) -> str:
    return value if isinstance(value, str) else ""


def statistics_of(page: Page | None) -> Statistics | None:
    return page.model if page is not None and isinstance(page.model, Statistics) else None
