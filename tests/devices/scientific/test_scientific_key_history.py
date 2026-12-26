"""Every key in the key press history draws, on every calculator layout (Simon, 2026-12-16).

The history beside the calculator in Computer view shows each key pressed as a small keycap with
the key's face. The fx-82's S⇔D drew as S▯D there: its chip asked only for the default font,
which has no ⇔, and the browser's own fallback for ⇔ is a Chinese font CASSim does not ship.
These tests press every key of every layout, on each of its layers and from the computer
keyboard, and check that each chip's text is the key's face (never a key's id) and that every
character in it is in a font the chip will use.

Requirements: FR-FX-UI-005 (each layout's keys in CASSim's own fonts), FR-FX-UI-004 (the computer
keyboard).
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import cache
from pathlib import Path

import flet as ft
import pytest
from fontTools.ttLib import TTFont
from tests.devices.scientific.test_scientific_ui import FakePage, started

from cassim.devices.scientific import keys as k
from cassim.devices.scientific.keylog import KEYBOARD_FACES, face_of, name_of
from cassim.devices.scientific.layouts import LAYOUTS, Layout
from cassim.devices.scientific.ui import render
from cassim.devices.scientific.ui.app import ScientificApp

ROOT = Path(__file__).resolve().parents[3]
ASSETS = ROOT / "src" / "cassim" / "app" / "assets"
# Flutter draws text in Roboto unless a control names another font; Flet ships it.
DEFAULT_FONT = "Roboto"
# What Flutter itself falls back to for a character none of a control's fonts has: Noto Sans,
# which the build ships (`tools.publish.FALLBACK_FONTS`) and so works offline. Flutter picks it
# for letters such as ⁻ ʸ ˣ, but for ⇔ it picked Noto Sans SC, which is not shipped (404).
FLUTTER_FALLBACK = next((ROOT / "tools" / "fallback_fonts" / "notosans").rglob("*.woff2"))


@cache
def covered(family: str) -> frozenset[int]:
    """The characters a font family has, by the files the app registers for it."""
    if family == DEFAULT_FONT:
        flet_web = pytest.importorskip("flet_web", reason="Roboto comes with flet-web (web group)")
        path = Path(flet_web.__file__).parent / "web" / "assets" / "fonts" / "roboto.woff2"
    elif family == "Flutter fallback":
        path = FLUTTER_FALLBACK
    else:
        path = ASSETS / render.FONTS[family]
    cmap = TTFont(path).getBestCmap()
    assert cmap is not None, path
    return frozenset(cmap)


def chip_texts(app: ScientificApp) -> list[ft.Text]:
    """Every piece of text drawn in the history's chips."""
    found: list[ft.Text] = []

    def walk(control: object) -> None:
        if isinstance(control, ft.Text):
            found.append(control)
            return
        for name in ("content", "controls"):
            child = getattr(control, name, None)
            for item in child if isinstance(child, list) else [child]:
                if isinstance(item, ft.Control):
                    walk(item)

    for line in app.log_lines.controls:
        walk(line)
    return found


def missing_glyphs(text: ft.Text) -> list[str]:
    """The characters of `text` no font of its chain has."""
    style = text.style or ft.TextStyle()
    chain = [
        text.font_family or style.font_family or DEFAULT_FONT,
        *(style.font_family_fallback or []),
        "Flutter fallback",
    ]
    fonts = set().union(*(covered(family) for family in chain))
    return [
        f"U+{ord(c):04X} {c}" for c in str(text.value) if not c.isspace() and ord(c) not in fonts
    ]


@pytest.fixture
def page() -> Iterator[FakePage]:
    """A computer-sized window; the saves and key flashes the presses start are dropped."""
    page = FakePage(1500, 900)
    yield page
    page.drop_tasks()


def history_app(page: FakePage, layout: Layout) -> ScientificApp:
    app, _, _ = started(page)
    assert app.view == "computer"
    assert app.side_shown
    assert app.keylog_open
    app.set_layout(layout.id)
    app.clear_keylog()
    return app


def press_everything(app: ScientificApp, layout: Layout) -> None:
    """Each key on its own, then after SHIFT and after ALPHA where it has those layers."""
    shift = layout.key("SHIFT")
    alpha = next((key for key in layout.all_keys() if key.id == "ALPHA"), None)
    clear = next(key for key in layout.all_keys() if key.plain == (k.AC,) or key.id == k.ON)
    for key in layout.all_keys():
        app.on_layout_key(key)
        if key.shift and key is not shift:
            app.on_layout_key(shift)
            app.on_layout_key(key)
        if key.alpha and alpha is not None and key is not alpha:
            app.on_layout_key(alpha)
            app.on_layout_key(key)
        app.on_layout_key(clear)  # out of any menu the key opened


def drawn_faces(app: ScientificApp) -> list[str]:
    return [key.face for line in app.keylog.lines for key in line]


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
def test_every_keypad_key_draws_in_the_history(page: FakePage, layout: Layout) -> None:
    """Every key, on every layer, gets a chip with its face, in fonts that have every character
    of it (the fx-82's S⇔D, the SX-II's F↔D, the TI's ◂▸ and sto▸, the arrows, x⁻¹, x■)."""
    app = history_app(page, layout)
    press_everything(app, layout)
    faces = {key.face for key in layout.all_keys()}
    logged = drawn_faces(app)
    assert faces <= set(logged)  # every key reached the history
    assert set(logged) <= faces  # as its face: nothing else
    # The keylog keeps 400 keys; draw each face once, so each chip is checked.
    app.clear_keylog()
    for face in sorted(faces):
        app.keylog.press(face, face)
    app._draw_keylog()
    texts = chip_texts(app)
    assert texts, "the history drew nothing"
    assert all(str(text.value).strip() for text in texts), "an empty chip"
    missing = {str(text.value): missing_glyphs(text) for text in texts}
    assert {face: gaps for face, gaps in missing.items() if gaps} == {}


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
def test_keys_typed_on_the_computer_keyboard_show_their_faces(
    page: FakePage, layout: Layout
) -> None:
    """A key typed on the computer keyboard shows as the shown keypad's key, or, when that
    keypad has none (the TI-34's sin, Home), as the fx-82's face: never as a key id."""
    app = history_app(page, layout)
    sent = sorted(
        {key for binding in k.COMPUTER.values() for key in k.sequence(binding)}
        | {k.MODE, k.REL_EQ, k.AC}
    )
    for key in sent:
        app.on_key(key)
        app.on_key(k.AC)
    faces = {key.face for key in layout.all_keys()}
    for key in sent:
        assert key in k.KEYS_BY_ID or key in KEYBOARD_FACES, f"{key} has no face"
    assert set(drawn_faces(app)) <= faces | {face_of(key) for key in sent}
    app._draw_keylog()
    gaps = {str(t.value): missing_glyphs(t) for t in chip_texts(app) if missing_glyphs(t)}
    assert gaps == {}


def spoken_chips(app: ScientificApp) -> list[str | None]:
    """What a screen reader says for each chip drawn, in order."""
    labels: list[str | None] = []
    for line in app.log_lines.controls:
        assert isinstance(line, ft.Container)
        assert isinstance(line.content, ft.Row)
        for chip in line.content.controls:
            assert isinstance(chip, ft.Semantics)
            assert chip.exclude_semantics  # the face is not read as well
            labels.append(chip.label)
    return labels


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.id)
def test_a_screen_reader_hears_each_chip_by_its_keys_name(page: FakePage, layout: Layout) -> None:
    """NFR-USE-002 (Simon, 2026-12-26): a chip is read as the keypad reads its key ("Square
    root", not √), whether the key was pressed on the keypad or typed."""
    app = history_app(page, layout)
    for key in layout.all_keys():
        app.clear_keylog()
        app.on_layout_key(key)
        app._draw_keylog()
        assert spoken_chips(app) == [key.spoken]
    app.set_layout("fx82")
    app.clear_keylog()
    for typed in (k.SQRT, k.MUL, k.REL_LT):
        app.on_key(typed)
    app._draw_keylog()
    assert spoken_chips(app) == [name_of(k.SQRT), "Multiply", "Less than"]
    assert name_of(k.SQRT) != face_of(k.SQRT)
