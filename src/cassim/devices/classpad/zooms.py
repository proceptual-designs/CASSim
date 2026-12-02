"""The Graph window's Zoom menu (SDD-16 section 5; the user's guide, "Zooming the Graph Window").

Each zoom gives a new View Window from the one shown. A "dot" is one of the device's screen dots:
the Graph window is `DOTS_ACROSS` by `dots_down` of them whatever CASSim's view, so Integer and
Round give the device's windows on a computer too.

Our readings, to check on the emulator (check 2, row I12) [TBC]:
- Auto keeps x and fits y to the values drawn, padded by a tenth (as the Nspire's Fit);
- Original is the window last set in View Window (or the default);
- Square keeps y and gives x the same size of dot, about the middle of x;
- Round rounds x min and x max to the place of a dot's size;
- the Quick windows are the guide's table as we read it (its layout is lost in the text), and
  Quick Trig's x is ±7.7 times its scale (π/2 in Radian, 90 in Degree, 100 in Grad).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

from cassim.graph.sampling import Window
from cassim.graph.zoom import zoom_box, zoom_fit

type Function = Callable[[float], float]

DOTS_ACROSS = 309  # [TBC] the Graph window's width in screen dots (half-screen view)
DEFAULT_FACTOR = 2.0  # Zoom In and Out, until Factor sets another
FACTOR_TITLE = "Zoom Factor"  # [TBC] the Factor dialog's title and fields (check 2, row I12)
FACTOR_FIELDS = ("xFact", "yFact")

# (x min, x max, y min, y max) for the Quick zooms; Quick Trig's x depends on the angle
QUICK: dict[str, tuple[float, float, float, float]] = {
    "quick_log": (-2.2, 13.4, -4.6, 4.6),
    "quick_exp": (-7.7, 2.2, -1.4, 9.0),
    "quick_x2": (-7.7, 7.7, -12.0, 80.0),
    "quick_minus_x2": (-7.7, 7.7, -80.0, 12.0),
    "quick_standard": (-10.0, 10.0, -10.0, 10.0),
}
_TRIG_SCALE = {"radian": math.pi / 2, "degree": 90.0, "gradian": 100.0}
_TRIG_Y = 2.1


def quick(name: str, angle: str = "radian") -> Window:
    """A Quick zoom's window."""
    if name == "quick_trig":
        half = 7.7 * _TRIG_SCALE.get(angle, _TRIG_SCALE["radian"])
        return Window(-half, half, -_TRIG_Y, _TRIG_Y)
    return Window(*QUICK[name])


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
    """Auto: x kept, y fitted to the graphs' values across it."""
    return zoom_fit(window, functions, DOTS_ACROSS)


def square(window: Window, dots_down: float) -> Window:
    """Square: y kept, x given y's dot size, about x's middle."""
    y_dot = (window.y_max - window.y_min) / dots_down
    half = y_dot * DOTS_ACROSS / 2
    middle = (window.x_min + window.x_max) / 2
    return Window(middle - half, middle + half, window.y_min, window.y_max)


def integer(window: Window, dots_down: float) -> Window:
    """Integer: each dot is 1 across and up, about the window's middle (whole-number
    coordinates as the pointer moves)."""
    x_mid = round((window.x_min + window.x_max) / 2)
    y_mid = round((window.y_min + window.y_max) / 2)
    x_half, y_half = DOTS_ACROSS / 2, dots_down / 2
    return Window(x_mid - x_half, x_mid + x_half, y_mid - y_half, y_mid + y_half)


def rounded(window: Window) -> Window:
    """Round: x min and x max rounded to the decimal place of a dot's size."""
    dot = (window.x_max - window.x_min) / DOTS_ACROSS
    places = max(0, -math.floor(math.log10(dot))) if dot > 0 else 0
    x_min, x_max = round(window.x_min, places), round(window.x_max, places)
    if x_min >= x_max:
        return window
    return Window(x_min, x_max, window.y_min, window.y_max)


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
