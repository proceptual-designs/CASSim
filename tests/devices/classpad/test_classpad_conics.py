"""Conics (UG ch. 4; ClassPad check 6 AY5): features, forms and the screen. FR-CPD-003."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.devices.classpad.test_classpad_main import started

from cassim.devices.classpad import conics as model
from cassim.devices.classpad import document, gsolve
from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad.ui.app import APP_LABELS, CONICS_APP, ClassPadApp
from cassim.graph import conics as shapes

type G = Callable[[float, float], float]


def shape(g: G) -> model.Conic:
    return shapes.conic(shapes.coefficients(g))


def points(g: G, command: str) -> list[model.Point]:
    return [a.point for a in model.answers(shape(g), command) if a.point is not None]


def lines(g: G, command: str) -> list[str]:
    found = model.answers(shape(g), command)
    return [shapes.equation_of(a.line, lambda v: f"{v:.6g}") for a in found if a.line]


def value(g: G, command: str) -> float:
    (answer,) = model.answers(shape(g), command)
    return answer.value


def ellipse(x: float, y: float) -> float:  # the emulator's (AY5)
    return (x - 1) ** 2 / 4 + y**2 - 1


def parabola(x: float, y: float) -> float:  # the guide's: x = 2(y-1)²-2
    return x - (2 * (y - 1) ** 2 - 2)


def hyperbola(x: float, y: float) -> float:  # the guide's 0406
    return (x - 1) ** 2 / 4 - (y - 2) ** 2 / 9 - 1


def test_the_emulators_ellipse() -> None:
    assert shape(ellipse).kind == model.ELLIPSE
    (x1, y1), (x2, y2) = points(ellipse, model.FOCUS)
    assert (x1, y1, x2, y2) == pytest.approx((2.7320508, 0, -0.732051, 0), abs=1e-6)
    assert points(ellipse, model.VERTEX) == [(3, 0), (1, 1), (-1, 0), (1, -1)]
    assert value(ellipse, model.ECCENTRICITY) == pytest.approx(0.8660254)
    greyed = {model.DIRECTRIX, model.SYMMETRY, model.LATUS, model.RADIUS, model.ASYMPTOTES}
    assert greyed == model.FEATURES - model.COMMANDS[model.ELLIPSE]
    assert all(model.answers(shape(ellipse), command) == [] for command in greyed)


def test_the_guides_parabola() -> None:
    assert points(parabola, model.FOCUS) == [(-1.875, 1)]
    assert points(parabola, model.VERTEX) == [(-2, 1)]
    assert lines(parabola, model.DIRECTRIX) == ["x=-2.125"]
    assert lines(parabola, model.SYMMETRY) == ["y=1"]
    assert value(parabola, model.LATUS) == pytest.approx(0.5)
    assert value(parabola, model.ECCENTRICITY) == 1
    found = model.crossings(shapes.coefficients(parabola), model.X_INTERCEPT)
    assert [a.point for a in found] == [(0, 0)]
    found = model.crossings(shapes.coefficients(parabola), model.Y_INTERCEPT)
    assert [a.point for a in found] == [(0, 0), (0, 2)]


def test_the_guides_circle_hyperbola_and_upright_ellipse() -> None:
    def circle(x: float, y: float) -> float:
        return x * x + y * y + 4 * x - 6 * y + 9

    assert shape(circle).kind == model.CIRCLE
    assert points(circle, model.CENTER) == [(-2, 3)]
    assert value(circle, model.RADIUS) == pytest.approx(2)
    assert lines(hyperbola, model.ASYMPTOTES) == ["y=1.5x+0.5", "y=-1.5x+3.5"]
    assert points(hyperbola, model.VERTEX) == [(3, 2), (-1, 2)]

    def upright(x: float, y: float) -> float:
        return (x - 1) ** 2 / 4 + (y - 2) ** 2 / 9 - 1

    assert value(upright, model.ECCENTRICITY) == pytest.approx(math.sqrt(5) / 3)
    assert points(upright, model.VERTEX) == [(3, 2), (1, 5), (-1, 2), (1, -1)]
    (up, down) = points(upright, model.FOCUS)
    assert up == pytest.approx((1, 2 + math.sqrt(5)))
    assert down == pytest.approx((1, 2 - math.sqrt(5)))


def test_a_tilted_hyperbola() -> None:
    """xy = 1: foci at ±(√2, √2), the axes its asymptotes."""

    def g(x: float, y: float) -> float:
        return x * y - 1

    assert shape(g).kind == model.HYPERBOLA
    assert points(g, model.VERTEX)[0] == pytest.approx((1, 1))
    assert points(g, model.FOCUS)[0] == pytest.approx((-math.sqrt(2), -math.sqrt(2)))
    assert sorted(lines(g, model.ASYMPTOTES)) == ["x=0", "y=0"]


SIZES = st.floats(0.3, 5)
PLACES = st.floats(-5, 5)


@given(SIZES, SIZES, PLACES, PLACES, st.floats(-1.5, 1.5), st.sampled_from([1, -1]))
def test_any_central_conic_keeps_its_distances(  # noqa: PLR0913, PLR0917 (a conic's numbers)
    a: float, b: float, h: float, k: float, turn: float, sign: int
) -> None:
    """Every drawn point is on the curve, and its distances from the foci add (or differ) to 2a."""
    if sign > 0 and abs(a - b) < 0.05:
        return  # all but a circle

    def g(x: float, y: float) -> float:
        u = (x - h) * math.cos(turn) + (y - k) * math.sin(turn)
        v = -(x - h) * math.sin(turn) + (y - k) * math.cos(turn)
        return u * u / a**2 + sign * v * v / b**2 - 1

    found = shape(g)
    first, second = points(g, model.FOCUS)
    for piece in model.pieces(found, (-8, 8, -8, 8)):
        for p in piece[::40]:
            near, far = math.dist(p, first), math.dist(p, second)
            total = near + far if sign > 0 else abs(near - far)
            assert total == pytest.approx(2 * found.a, rel=1e-5, abs=1e-5)


@given(st.floats(0.1, 4), PLACES, PLACES, st.floats(-3.1, 3.1))
def test_any_parabola_is_as_far_from_focus_as_directrix(
    focal: float, h: float, k: float, turn: float
) -> None:
    def g(x: float, y: float) -> float:
        u = (x - h) * math.cos(turn) + (y - k) * math.sin(turn)
        v = -(x - h) * math.sin(turn) + (y - k) * math.cos(turn)
        return u * u - 4 * focal * v

    found = shape(g)
    assert found.kind == model.PARABOLA
    (focus,) = points(g, model.FOCUS)
    (directrix,) = model.answers(found, model.DIRECTRIX)
    assert directrix.line is not None
    for p in model.pieces(found, (-8, 8, -8, 8))[0][::40]:
        away = abs(directrix.line.a * p[0] + directrix.line.b * p[1] - directrix.line.c)
        assert math.dist(p, focus) == pytest.approx(away, rel=1e-4, abs=1e-4)


@pytest.mark.parametrize(
    ("g", "form", "text"),
    [
        (parabola, "horizontal_parabola_1", "x=2*(y-1)^2-2"),
        (parabola, "horizontal_parabola_2", "x=2*y^2-4*y"),
        (parabola, "general", "-2*y^2+x+4*y=0"),
        (lambda x, y: x * x - 2 * x - y, "vertical_parabola_1", "y=(x-1)^2-1"),
        (lambda x, y: x * x - 2 * x - y, "vertical_parabola_2", "y=x^2-2*x"),
        (lambda x, y: x * x + y * y + 4 * x - 6 * y + 9, "circle_1", "(x+2)^2+(y-3)^2=4"),
        (lambda x, y: (x + 2) ** 2 + (y - 3) ** 2 - 5, "circle_2", "x^2+y^2+4*x-6*y+8=0"),
        (lambda x, y: (x + 2) ** 2 + (y - 3) ** 2 - 5, "circle_1", "(x+2)^2+(y-3)^2=5"),
        (ellipse, "ellipse", "(x-1)^2/2^2+y^2/1^2=1"),
        (hyperbola, "horizontal_hyperbola", "(x-1)^2/2^2-(y-2)^2/3^2=1"),
        (lambda x, y: 4 * y * y - x * x - 9, "vertical_hyperbola", "y^2/(3/2)^2-x^2/3^2=1"),
        # the guide's 0402: ((x-1)/2)² + ((y-2)/2)² = x²/4
        (
            lambda x, y: (x - 1) ** 2 / 4 + (y - 2) ** 2 / 4 - x * x / 4,
            "horizontal_parabola_2",
            "x=1/2*y^2-2*y+5/2",
        ),
    ],
)
def test_fitting_a_form(g: G, form: str, text: str) -> None:
    assert model.fit(shapes.coefficients(g), form) == text


@pytest.mark.parametrize("form", ["circle_1", "vertical_parabola_1", "vertical_hyperbola"])
def test_a_form_that_does_not_fit(form: str) -> None:
    with pytest.raises(ValueError, match="cannot be written"):
        model.fit(shapes.coefficients(ellipse), form)


@pytest.mark.parametrize(
    "g",
    [
        lambda x, y: y - x**3,
        lambda x, y: 2 * x + y,
        lambda _x, _y: 0.0,
        lambda x, y: y - 1 / x,
        lambda x, y: y - math.sin(x),
    ],
)
def test_what_is_not_a_conic(g: G) -> None:
    with pytest.raises(ValueError, match="not the equation"):
        shapes.coefficients(g)


def test_points_and_pairs_of_lines_have_no_features() -> None:
    for g in (
        lambda x, y: x * x + y * y,
        lambda x, y: x * x + y * y + 1,
        lambda x, y: x * x - y * y,
        lambda x, _y: x * x - 4,
    ):
        assert shape(g).kind == model.OTHER
        assert model.pieces(shape(g), (-5, 5, -5, 5)) == []


def test_x_cal_and_y_cal() -> None:
    found = shapes.coefficients(ellipse)
    xs = [a.point for a in model.crossings(found, model.X_CAL, 0.5)]
    assert xs[0] == pytest.approx((1 - math.sqrt(3), 0.5))
    assert [a.point for a in model.crossings(found, model.Y_CAL, 1)] == [(1, -1), (1, 1)]
    assert [a.point for a in model.crossings(found, model.Y_CAL, 3)] == [(3, 0)]
    assert model.crossings(found, model.Y_CAL, 9) == []


def test_the_first_window_shows_it_all() -> None:
    assert model.first_window(shape(ellipse), 2) == (-7.6, 7.6, -3.8, 3.8)
    low_x, high_x, low_y, high_y = model.first_window(
        shape(lambda x, y: (x - 20) ** 2 + (y - 9) ** 2 - 100), 2
    )
    assert (low_x < 0, high_x > 30) == (True, True)
    assert (low_y < -1, high_y > 19) == (True, True)
    assert high_x - low_x == pytest.approx(2 * (high_y - low_y))


def test_what_the_document_keeps() -> None:
    editor = model.Editor("x^2+y^2=R^2", {"R": "2"}, (-1, 1, -2, 2))
    assert model.Editor.from_dict(editor.to_dict()) == editor
    assert model.Editor().to_dict() == {}
    assert model.Editor.from_dict({"window": [1, 0, 0, 1], "values": 3}) == model.Editor()


# ---- the application --------------------------------------------------------------------------


def opened(equation: str, *, handheld: bool = True, **values: str) -> ClassPadApp:
    app = started()
    app.show_app(CONICS_APP)
    if handheld:
        app.cassim_action("view:handheld")
    app.conics.fill("equation", equation)
    app.conics.exe()
    for name, text in values.items():
        app.conics.fill(f"={name}", text)
    return app


def shown(app: ClassPadApp, action: str) -> list[str]:
    """Each answer of a G-Solve command, by ▶."""
    drawn = app.conics.drawn
    assert drawn is not None
    app.conics.menu(action)
    found = []
    for _ in drawn.answers:
        found.append(app.conics.answer_text(drawn.answers[drawn.at]))
        assert app.conics.press(kb.Key("right", action=kb.RIGHT))
    return found


@pytest.mark.parametrize("handheld", [True, False])
def test_the_emulators_ellipse_on_the_screen(handheld: bool) -> None:
    app = opened("(x-1)^2/4+y^2=1", handheld=handheld)
    assert asyncio.run(app.conics.make_graph())
    assert shown(app, model.FOCUS) == ["xc=2.7320508 yc=0", "xc=-0.732051 yc=0"]
    assert shown(app, model.ECCENTRICITY) == ["e=0.8660254"]
    app.refresh()
    items = app.conics.feature_items
    assert set(items) == model.FEATURES
    greyed = {command for command, item in items.items() if item.disabled}
    assert greyed == model.FEATURES - model.COMMANDS[model.ELLIPSE]
    for action in (*model.FEATURES, model.X_INTERCEPT, "trace"):
        app.conics.menu(action)
        assert app.conics.drawn is not None
        assert app.conics.scene(app.conics.drawn, 12).layers


def test_a_form_with_its_letters() -> None:
    app = opened("")
    app.conics.open_form()
    form: Any = app.screen_form
    form.set("form", "x=A*(y-K)^2+H")
    form.on_press("OK")
    assert app.conics.names() == ["equation", "=A", "=K", "=H"]
    assert app.conics.focus == "=A"
    for name, text in (("=A", "2"), ("=K", "1"), ("=H", "-2")):
        app.conics.fill(name, text)
    assert asyncio.run(app.conics.make_graph())
    assert shown(app, model.DIRECTRIX) == ["x=-2.125"]
    assert asyncio.run(app.conics.fit("horizontal_parabola_2"))
    assert app.conics.editor.equation == "x=2*y^2-4*y"
    assert app.conics.names() == ["equation"]


@pytest.mark.parametrize("form", [text for _, text in model.FORMS])
def test_every_form_draws_once_its_letters_have_values(form: str) -> None:
    """All ten, the general one with its six letters; what Fit writes is read back the same."""
    app = opened(form)
    values = (2, 1, 3, 2 if "/B^2" in form else 1, 1, -5)  # not a circle in the ellipse's form
    for name, value in zip(app.conics.letters(), values, strict=False):
        app.conics.fill(f"={name}", str(value))
    assert asyncio.run(app.conics.make_graph())
    assert app.conics.drawn is not None
    before = app.conics.drawn.shape
    key = next(key for key, text in model.FORMS if text == form)
    assert asyncio.run(app.conics.fit(key))
    assert asyncio.run(app.conics.make_graph())
    assert app.conics.drawn.shape == before


def test_what_will_not_do_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    notices: list[str] = []
    app = opened("")
    monkeypatch.setattr(app.shell, "notice", lambda _title, text: notices.append(text))
    for text in ("", "x^2+y^2", "y=x^3", "y=2x+1"):
        app.conics.fill("equation", text)
        assert not asyncio.run(app.conics.make_graph())
    assert notices == [model.NO_EQUATION] * 2 + [shapes.NOT_CONIC] * 2
    app.conics.menu(model.FOCUS)
    assert notices[-1] == "Draw the graph first."
    app.conics.fill("equation", "x^2+y^2=4")
    assert not asyncio.run(app.conics.fit("vertical_parabola_1"))
    assert notices[-1] == model.NO_FIT
    app.conics.menu("y_cal")
    form: Any = app.screen_form
    form.set("value", "9")
    form.on_press("OK")
    assert notices[-1] == gsolve.NOT_FOUND


def test_pan_zoom_trace_and_close() -> None:
    app = opened("x^2-y^2=1")
    view = app.conics
    assert asyncio.run(view.make_graph())
    before = view.window()
    view.menu("zoom_in")
    assert view.window()[1] == pytest.approx(before[1] / 2)
    view.finger = (10, 10)
    view.drag(10 + view._size()[0] / 4, 10)
    assert view.window()[0] == pytest.approx(before[0] * 0.75)
    view.menu("original")
    assert view.window() == before
    view.menu("trace")
    assert view.drawn is not None
    view.press(kb.Key("left", action=kb.LEFT))
    assert view.drawn.trace is not None
    assert view.drawn.trace[0] == 1  # on to the other branch
    x, y = view._traced(view.drawn)
    assert x * x - y * y == pytest.approx(1, abs=1e-6)
    assert view.press(kb.Key("esc", action=kb.ESC))
    assert view.drawn is None
    assert not view.close_window()


def test_view_window_and_the_document() -> None:
    app = opened("x^2+y^2=R^2", R="2")
    assert asyncio.run(app.conics.make_graph())
    app.conics.open_view_window()
    form: Any = app.screen_form
    form.set("xmin", "9")
    form.set("xmax", "5")
    form.on_press("OK")
    assert "max" in str(form.problems)
    form.set("xmin", "-5")
    form.on_press("OK")
    kept = document.loads(app.dump_document())
    other = started()
    asyncio.run(other.conics.load(kept.conics))
    assert other.conics.editor == app.conics.editor
    assert other.conics.window()[:2] == (-5, 5)
    assert other.conics.boxes["=R"].value == "2"
    assert APP_LABELS[CONICS_APP] == "Conics"


@pytest.mark.parametrize(
    ("g", "kind", "a", "b"),
    [
        (lambda x, y: x * x + y * y - 200000**2, model.CIRCLE, 2e5, 2e5),
        (lambda x, y: x * x / 149600000**2 + y * y / 149580000**2 - 1,
         model.ELLIPSE, 149600000, 149580000),
        (lambda x, y: x * x - y * y - 4e18, model.HYPERBOLA, 2e9, 2e9),
        (lambda x, y: y - x * x / 4e9, model.PARABOLA, 1e9, 0),
        (lambda x, y: x * x + y * y - 1e-10, model.CIRCLE, 1e-5, 1e-5),
    ],
)  # fmt: skip
def test_conics_of_any_size(g: G, kind: str, a: float, b: float) -> None:
    """Review of the 2026-12-25 batch: an orbit in kilometres was refused."""
    found = shape(g)
    assert found.kind == kind
    assert (found.a, found.b) == pytest.approx((a, b), rel=1e-9)
    assert found.centre == pytest.approx((0, 0), abs=1e-3)


@pytest.mark.parametrize(
    "g", [lambda x, y: x + y - 1, lambda x, y: x * x + math.sin(y), lambda x, _: 1e9 * x - 3]
)
def test_what_is_not_a_conic_is_still_refused(g: G) -> None:
    with pytest.raises(ValueError, match=shapes.NOT_CONIC):
        shapes.coefficients(g)


@pytest.mark.parametrize(
    ("g", "text"),
    [
        (hyperbola, "y=-3·(x-1)/2+2,y=3·(x-1)/2+2"),  # as the device writes them
        (lambda x, y: x * x - y * y - 1, "y=-x,y=x"),
        (lambda x, y: x * x / 4 - y * y - 1, "y=-x/2,y=x/2"),
        (lambda x, y: x * y - 1, "y=0,x=0"),
    ],
)
def test_both_asymptotes_are_written_together(g: G, text: str) -> None:
    """ClassPad check 7, BH2 (FR-GRAPH-002)."""
    found = model.asymptotes_text(shapes.coefficients(g), shape(g))
    assert sorted(found.split(",")) == sorted(text.split(","))


def test_a_circle_does_not_fit_the_ellipses_form() -> None:
    """ClassPad check 7, BH3."""
    with pytest.raises(ValueError, match=model.NO_FIT):
        model.fit(shapes.coefficients(lambda x, y: x * x + y * y - 4), "ellipse")
