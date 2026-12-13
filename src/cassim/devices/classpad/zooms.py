"""The Graph window's Zoom menu (SDD-16 section 5; the user's guide, "Zooming the Graph Window").

Each zoom gives a new View Window from the one shown, and some give new scales too. A "dot" is
one of the device's screen dots: the half-screen Graph window is `DOTS_ACROSS` by `DOTS_DOWN` of
them whatever CASSim's view (emulator check 2, row I17: Integer gives -154..154 by -92..92, and the
default window's dot is 15.4/308 = 9.2/184 = 0.05), so Square, Integer and Round give the
device's windows on a computer too.

What the emulator showed (check 2, rows I12, I16, I18, I19 and follow-up 3):
- Auto keeps x and fits y to the graphs' least and greatest values across it, with no padding
  (`x^3-3x` on the default window gives y from -433.433 to 433.433);
- Original is the window last set in View Window (not the factory one);
- Square keeps y and gives x the same size of dot, about the middle of x;
- Integer makes each dot 1, about the middle, with scales of 10;
- Zoom In and Out act at once about the middle, by Factor's xFactor and yFactor (2 and 2);
- the Quick windows and their scales are the emulator's (`QUICK`); Quick Trig's x is ±7.7 times
  its scale (π/2 in Radian, 90 in Degree).
- Round (check 4, P7) keeps each centre, rounds x's dot to one significant figure and gives x
  154 dots each side; y's dot is (y max - y min)/92 to one figure, 92 dots each side.
Still our reading [TBC]: Round's y rule is the simplest that fits the three windows tried, and the
centres are kept as they are; Quick Trig in Grad (100 a scale, from the other two).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

from cassim.devices.classpad.graph_table import Scales
from cassim.graph.sampling import Window
from cassim.graph.zoom import zoom_box

type Function = Callable[[float], float]

DOTS_ACROSS = 308  # the Graph window's width in screen dots (half-screen view; check 2, I17)
DOTS_DOWN = 184  # and its height
DEFAULT_FACTOR = 2.0  # Zoom In and Out, until Factor sets another
FACTOR_TITLE = "Factor"  # the Factor dialog's title and fields (check 2, row I16)
FACTOR_FIELDS = ("xFactor", "yFactor")
INTEGER_SCALE = 10.0  # Integer's scales (check 2, row I17)

# The Quick zooms' windows and scales (check 2, rows I12 and I18); Quick Trig's x follows the angle
QUICK: dict[str, tuple[Window, Scales]] = {
    "quick_log": (Window(-2.0, 13.4, -4.6, 4.6), Scales(2.0, 1.0)),
    "quick_exp": (Window(-2.2, 2.2, -1.4, 9.0), Scales(1.0, 1.0)),
    "quick_x2": (Window(-7.7, 7.7, -12.0, 80.0), Scales(2.0, 5.0)),
    "quick_minus_x2": (Window(-7.7, 7.7, -80.0, 12.0), Scales(2.0, 5.0)),
    "quick_standard": (Window(-10.0, 10.0, -10.0, 10.0), Scales(1.0, 1.0)),
}
_TRIG_SCALE = {"radian": math.pi / 2, "degree": 90.0, "gradian": 100.0}
_TRIG_Y = 2.1


def quick(name: str, angle: str = "radian") -> tuple[Window, Scales]:
    """A Quick zoom's window and scales."""
    if name == "quick_trig":
        scale = _TRIG_SCALE.get(angle, _TRIG_SCALE["radian"])
        half = 7.7 * scale
        return Window(-half, half, -_TRIG_Y, _TRIG_Y), Scales(scale, 1.0)
    return QUICK[name]


def by_factor(window: Window, x_factor: float, y_factor: float, *, zoom_in: bool) -> Window:
    """Zoom In (or Out) by the factors, about the window's middle."""
    if not (x_factor > 0 and y_factor > 0 and math.isfinite(x_factor * y_factor)):
        msg = "the factors must be more than 0"
        raise ValueError(msg)
    x_mid, y_mid = (window.x_min + window.x_max) / 2, (window.y_min + window.y_max) / 2
    x_half = (window.x_max - window.x_min) / 2 * (1 / x_factor if zoom_in else x_factor)
    y_half = (window.y_max - window.y_min) / 2 * (1 / y_factor if zoom_in else y_factor)
    return Window(x_mid - x_half, x_mid + x_half, y_mid - y_half, y_mid + y_half)


def auto(window: Window, functions: Iterable[Function]) -> Window:
    """Auto: x kept, y from the graphs' least to their greatest value at the window's dots, with
    no padding. The window stays when there is nothing to fit (or a flat line)."""
    low, high = math.inf, -math.inf
    dot = (window.x_max - window.x_min) / DOTS_ACROSS
    for function in functions:
        for i in range(DOTS_ACROSS + 1):
            try:
                y = float(function(window.x_min + i * dot))
            except ArithmeticError, ValueError, TypeError, IndexError:
                continue
            if math.isfinite(y):
                low, high = min(low, y), max(high, y)
    if not (math.isfinite(low) and math.isfinite(high)) or low >= high:
        return window
    return Window(window.x_min, window.x_max, low, high)


def square(window: Window) -> Window:
    """Square: y kept, x given y's dot size, about x's middle."""
    y_dot = (window.y_max - window.y_min) / DOTS_DOWN
    half = y_dot * DOTS_ACROSS / 2
    middle = (window.x_min + window.x_max) / 2
    return Window(_tidy(middle - half), _tidy(middle + half), window.y_min, window.y_max)


def _tidy(value: float) -> float:
    """A bound to 15 significant digits, as View Window shows it: -7.7, not -7.699999999999999."""
    return float(f"{value:.15g}")


def integer(window: Window) -> Window:
    """Integer: each dot is 1 across and up, about the window's middle (whole-number
    coordinates as the pointer moves)."""
    x_mid = round((window.x_min + window.x_max) / 2)
    y_mid = round((window.y_min + window.y_max) / 2)
    x_half, y_half = DOTS_ACROSS / 2, DOTS_DOWN / 2
    return Window(x_mid - x_half, x_mid + x_half, y_mid - y_half, y_mid + y_half)


def rounded(window: Window) -> Window:
    """Round: each centre kept; x's dot rounded to one significant figure, with 154 dots each
    side (0.0195 → 0.02 gives ±3.08); y's dot is (y max - y min)/92 to one figure, with 92 dots
    each side (y −5 … 5 gives 0.1, so ±9.2; y −2 … 2 gives 0.04, so ±3.68). The y rule is the
    simplest that fits the emulator's three windows (check 4, P7). y's figure is cut, not
    rounded: y −30 … 30 gives 0.652, so 0.6 and ±55.2 (Q7)."""
    x_dot = _one_figure((window.x_max - window.x_min) / DOTS_ACROSS)
    y_dot = _one_figure((window.y_max - window.y_min) / (DOTS_DOWN / 2), cut=True)
    if not (x_dot > 0 and y_dot > 0):
        return window
    x_mid, y_mid = (window.x_min + window.x_max) / 2, (window.y_min + window.y_max) / 2
    x_half, y_half = x_dot * DOTS_ACROSS / 2, y_dot * DOTS_DOWN / 2
    return Window(
        _tidy(x_mid - x_half), _tidy(x_mid + x_half), _tidy(y_mid - y_half), _tidy(y_mid + y_half)
    )


def _one_figure(value: float, *, cut: bool = False) -> float:
    """`value` rounded half up to one significant figure: 0.0357 → 0.04, 0.15 → 0.2; with
    `cut`, cut to it: 0.652 → 0.6."""
    if not (value > 0 and math.isfinite(value)):
        return 0.0
    place = 10.0 ** math.floor(math.log10(value))
    return _tidy(math.floor(value / place + (0.0 if cut else 0.5) + 1e-9) * place)


def dots(window: Window) -> tuple[float, float]:
    """The size of a dot across and up: View Window's `dot` fields."""
    return (window.x_max - window.x_min) / DOTS_ACROSS, (window.y_max - window.y_min) / DOTS_DOWN


def box(window: Window, width: float, height: float, start: tuple[float, float],
        end: tuple[float, float]) -> Window | None:  # fmt: skip
    """Box: the window inside a rectangle dragged on a `width` by `height` graph, in screen
    pixels; None for one too thin to zoom into (a tap)."""
    if abs(end[0] - start[0]) < 2 or abs(end[1] - start[1]) < 2:  # noqa: PLR2004 (pixels)
        return None

    def to_window(point: tuple[float, float]) -> tuple[float, float]:
        x = window.x_min + point[0] / width * (window.x_max - window.x_min)
        y = window.y_max - point[1] / height * (window.y_max - window.y_min)
        return x, y

    return zoom_box(to_window(start), to_window(end))
