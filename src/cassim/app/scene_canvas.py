"""A `Scene` drawn as Flet canvas shapes (FR-GRAPH-006): the only Flet code that knows the scene.

Every device's pages draw through this, so it lives in the shell. One `Polyline` is one `Points`
shape (decision 0004); `Segments` is one `Points` shape in lines mode; a `Fill` is one
`Path`, and so is a line with dots or dashes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import flet as ft
import flet.canvas as cv

from cassim.app.kept import Kept
from cassim.app.theme import DARK, Theme
from cassim.graph.scene import (
    Align,
    Box,
    Dots,
    Fill,
    Label,
    Layer,
    Marker,
    Point,
    Polyline,
    Scene,
    Segments,
    Shape,
    Stroke,
)


def scene_colours(theme: Theme) -> dict[str, str]:
    """The colour names a scene uses, from the theme's tokens (SDD-15 section 7.2)."""
    return {
        "ink": theme.screen_text,
        "axis": theme.sheet_axis,
        "grid": theme.sheet_grid,
        "cursor": theme.accent,
        "selection": theme.selection,
        "header": theme.sheet_header,  # a sheet's column heads and row numbers
        "edit": theme.sheet_edit,  # the cell being typed in
        **{f"curve{n}": getattr(theme, f"plot_{n}") for n in range(1, 7)},
    }


# The Dark theme's: what a scene is drawn with when it is given no colours of its own
COLOURS: Mapping[str, str] = scene_colours(DARK)

_ALIGN = {
    Align.LEFT: (ft.Alignment.TOP_LEFT, ft.TextAlign.LEFT),
    Align.CENTRE: (ft.Alignment.TOP_CENTER, ft.TextAlign.CENTER),
    Align.RIGHT: (ft.Alignment.TOP_RIGHT, ft.TextAlign.RIGHT),
}


def _colour(name: str, colours: Mapping[str, str]) -> str:
    return colours.get(name) or COLOURS.get(name) or name


def _dashes(stroke: Stroke) -> list[float] | None:
    if stroke.pattern:
        return list(stroke.pattern)
    return [4, 4] if stroke.dashed else [1, 3] if stroke.dotted else None


def _paint(stroke: Stroke, colours: Mapping[str, str]) -> ft.Paint:
    return ft.Paint(
        color=_colour(stroke.colour, colours),
        stroke_width=stroke.width,
        style=ft.PaintingStyle.STROKE,
        stroke_dash_pattern=_dashes(stroke),
    )


def _lines(
    points: Sequence[Point], mode: cv.PointMode, stroke: Stroke, colours: Mapping[str, str]
) -> cv.Shape:
    """Joined points, or separate pieces. With dots or dashes, a path: a dash pattern has no
    effect on `cv.Points`, which drew them solid (seen in the browser, 2026-12-25)."""
    paint = _paint(stroke, colours)
    if _dashes(stroke) is None:
        return cv.Points(list(points), mode, paint)
    each = 2 if mode is cv.PointMode.LINES else max(len(points), 1)
    elements: list[cv.Path.PathElement] = [
        cv.Path.LineTo(x, y) if n % each else cv.Path.MoveTo(x, y)
        for n, (x, y) in enumerate(points)
    ]
    return cv.Path(elements, paint)


def shape(item: Shape, colours: Mapping[str, str] = COLOURS, text_scale: float = 1.0) -> cv.Shape:
    """One scene shape as one canvas shape. `text_scale` draws its text that much larger than
    the scene gives it (a plot on a touch screen, or a zoomed handheld screen)."""
    match item:
        case Polyline(points, stroke):
            return _lines(points, cv.PointMode.POLYGON, stroke, colours)
        case Segments(points, stroke):
            return _lines(points, cv.PointMode.LINES, stroke, colours)
        case Dots(points, colour, size, marker):
            paint = ft.Paint(
                color=_colour(colour, colours),
                stroke_width=size,
                stroke_cap=ft.StrokeCap.SQUARE if marker is Marker.SQUARE else ft.StrokeCap.ROUND,
            )
            return cv.Points(list(points), cv.PointMode.POINTS, paint)
        case Fill(points, colour, opacity):
            elements: list[cv.Path.PathElement] = [cv.Path.MoveTo(*points[0])]
            elements += [cv.Path.LineTo(*point) for point in points[1:]]
            elements.append(cv.Path.Close())
            paint = ft.Paint(
                color=ft.Colors.with_opacity(opacity, _colour(colour, colours)),
                style=ft.PaintingStyle.FILL,
            )
            return cv.Path(elements, paint)
        case Box(x, y, width, height, stroke):
            return cv.Rect(x, y, width, height, paint=_paint(stroke, colours))
        case Label(x, y, text, size, colour, align, line_height, width, rotate, bold):
            alignment, text_align = _ALIGN[align]
            style = ft.TextStyle(
                size=size * text_scale,
                color=_colour(colour, colours),
                height=None if line_height is None else line_height / size,
                weight=ft.FontWeight.BOLD if bold else None,
            )
            return cv.Text(
                x,
                y,
                text,
                style,
                alignment=alignment,
                text_align=text_align,
                max_width=float("inf") if width is None else width,
                rotate=rotate,
            )
    msg = f"not a scene shape: {item!r}"
    raise TypeError(msg)


def layer_shapes(
    layer: Layer, colours: Mapping[str, str] = COLOURS, text_scale: float = 1.0
) -> list[cv.Shape]:
    return [shape(item, colours, text_scale) for item in layer.shapes if _drawable(item)]


class KeptScene:
    """A scene on a stack, one canvas to a layer. A layer that has not changed keeps its canvas,
    so a key or a drag sends only the layers it changes (NFR-PERF-006)."""

    def __init__(self) -> None:
        self.stack = ft.Stack()
        self._layers: Kept[cv.Canvas] = Kept()

    def draw(self, scene: Scene, width: float, height: float, colours: Mapping[str, str]) -> None:
        look = (width, height, dict(colours))
        self.stack.controls = [
            self._layers.get(
                at,
                (layer, look),
                lambda layer=layer: cv.Canvas(
                    shapes=layer_shapes(layer, colours), width=width, height=height
                ),
            )
            for at, layer in enumerate(scene.layers)
        ]
        self.stack.width, self.stack.height = width, height


def _drawable(item: Shape) -> bool:
    """A curve or fill of one point or none draws nothing; leave it out."""
    if isinstance(item, Polyline | Fill):
        return len(item.points) > 1
    return True


def canvas(scene: Scene, colours: Mapping[str, str] = COLOURS, text_scale: float = 1.0) -> ft.Stack:
    """The scene as a stack of canvases, one per layer, so a layer is redrawn on its own."""
    layers: list[ft.Control] = [
        cv.Canvas(layer_shapes(layer, colours, text_scale), width=scene.width, height=scene.height)
        for layer in scene.layers
    ]
    return ft.Stack(layers, width=scene.width, height=scene.height)
