"""The Nspire handheld keypad."""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import flet as ft
import flet.canvas as cv

from cassim.app import about
from cassim.app.apart import ApartColumn
from cassim.app.press import dim, pressable
from cassim.app.theme import DARK, Theme, luminance
from cassim.device.keys import Key
from cassim.devices.nspire.ui.layout import KEY_GAP, KEY_H, key_span
from cassim.devices.nspire.ui.state import AppState
from cassim.devices.nspire.ui.views import label_text

STICK_KEY = "click"
ACCENT_KEY = "accent"
LIGHT_KEY_LUMINANCE = 0.3
type Stick = Callable[[str, float, float], None]
type ArrowHold = Callable[[str, bool], None]


def context_menu_icon(scale: float, colour: str) -> cv.Canvas:
    """A menu and pointer, drawn locally so the legend also works offline."""
    paint = ft.Paint(color=colour, stroke_width=scale, style=ft.PaintingStyle.STROKE)
    lines: list[cv.Shape] = [
        cv.Line(scale, y * scale, 8 * scale, y * scale, paint=paint) for y in (1, 4, 7)
    ]
    pointer: list[cv.Path.PathElement] = [
        cv.Path.MoveTo(9 * scale, 2 * scale),
        cv.Path.LineTo(9 * scale, 9 * scale),
        cv.Path.LineTo(11 * scale, 7 * scale),
        cv.Path.LineTo(13 * scale, 10 * scale),
        cv.Path.LineTo(14 * scale, 9 * scale),
        cv.Path.LineTo(12 * scale, 6 * scale),
        cv.Path.LineTo(15 * scale, 6 * scale),
        cv.Path.Close(),
    ]
    lines.append(cv.Path(pointer, paint=ft.Paint(color=colour, style=ft.PaintingStyle.FILL)))
    return cv.Canvas(lines, width=16 * scale, height=10 * scale)


class Keypad:
    """The on-screen keys, laid out as on the handheld (FR-DEV-005). Each key shows its ctrl and
    shift labels small above it; the pending modifier lights up and its layer's labels move onto
    the keys."""

    def __init__(
        self,
        state: AppState,
        on_key: Callable[[str], None],
        theme: Theme = DARK,
        on_cassim: Callable[[], None] | None = None,
        on_stick: Stick | None = None,
    ) -> None:
        self.state = state
        self.on_key = on_key
        # The centre key as a joystick: told "start", "move" (with the travel in key widths),
        # "end" and "tap". Without it the key is a plain button.
        self.on_stick = on_stick
        self.on_arrow_hold: ArrowHold | None = None
        self.held = ""  # the arrow key held down, repeating, until its finger lifts
        self._down = (0.0, 0.0)  # where the finger pressed on the centre key
        self.on_cassim = on_cassim
        self.installable = False
        self.needs_attention = False
        self.attention_tooltip = "CASSim menu"
        self.theme = theme
        # A tutorial's next key, by its keymap name (`enter`, `ctrl+enter`): it is ringed, the
        # modifier first and then the key (SDD-17 section 5.3)
        self.glow = ""
        self.control = ApartColumn(spacing=KEY_GAP, tight=True)  # `refresh` sends it
        self._look: tuple[object, ...] | None = None
        self._ringed = ""  # the glow as drawn
        self._boxes: list[tuple[Key, ft.Container]] = []  # the keys as drawn
        self.refresh()

    def refresh(self) -> None:
        state = self.state
        # Everything that changes how a key looks. Rebuilding ~40 controls costs far more on a
        # phone than the unchanged diff, so an unchanged keypad is left alone.
        look = (
            id(state.keypad),
            state.pending,
            state.caps,
            state.pad_scale,
            state.system.touchpad_pointer,  # the centre key's picture
            self.on_cassim is not None,
            self.on_arrow_hold is not None,
            self.installable,
            self.needs_attention,
            self.theme,
        )
        if look == self._look and self.glow == self._ringed:
            return
        only_glow, self._look, self._ringed = look == self._look, look, self.glow
        if self.held and self.on_arrow_hold is not None:
            # The held arrow's key is about to be replaced, so its finger's lift would reach a
            # control that is gone and the arrow would repeat for ever: a lesson's glow moved on
            # at the second ▶ and the sheet's cursor ran to column Z (Simon, 2026-12-16)
            self.on_arrow_hold(self.held, False)
            self.held = ""
        if only_glow:
            # The keys stay: a finger already down on one would lift from a control that is gone,
            # and quick typing in a lesson lost letters (`sove` for `solve`: Pixel 6)
            for key, box in self._boxes:
                box.border = self._border(key)
            self.control.send()
            return
        self._boxes = []
        gap = self.state.kpx(KEY_GAP)
        self.control.spacing = gap
        keypad = self.state.keypad
        rows: list[ft.Control] = []
        for number, row in enumerate(keypad):
            tallest = self.state.kpx(key_span(max(key.height for key in row), KEY_H))
            keys = [self._key(key, tallest) for key in row]
            if number == 0 and self.on_cassim is not None and not row[-1].name:
                keys[-1] = self._cassim_key(row[-1])
            rows.append(ft.Row(keys, spacing=gap, tight=True))
        self.control.controls = rows
        self.control.send()

    def _cassim_key(self, cell: Key) -> ft.Control:
        on_cassim = self.on_cassim
        assert on_cassim is not None
        labels: list[ft.Control] = []
        if self.installable:
            labels.append(
                label_text("ctrl: Install", size=self.state.kpx(8), color=self.theme.accent_text)
            )
        labels.append(
            ft.Row(
                [
                    label_text(
                        about.product_name(),
                        size=self.state.kpx(11),
                        color=self.theme.title_text,
                    ),
                    *(
                        [
                            ft.Icon(
                                ft.Icons.CIRCLE,
                                size=self.state.kpx(7),
                                color=self.theme.attention,
                            )
                        ]
                        if self.needs_attention
                        else []
                    ),
                ],
                spacing=self.state.kpx(2),
                tight=True,
                alignment=ft.MainAxisAlignment.CENTER,
            )
        )
        box = ft.Container(
            ft.Column(labels, spacing=0, tight=True, alignment=ft.MainAxisAlignment.CENTER),
            width=self.state.kpx(key_span(cell.width)),
            height=self.state.kpx(key_span(cell.height, KEY_H)),
            alignment=ft.Alignment.CENTER,
            bgcolor=self.theme.title_bar,
            border_radius=self.state.kpx(7),
            ink=False,  # not focusable, like the other keys (_key)
            tooltip=self.attention_tooltip if self.needs_attention else "CASSim menu",
        )
        return pressable(box, on_cassim)

    def _key(self, key: Key, row_height: float = 0.0) -> ft.Control:
        state, theme = self.state, self.theme
        width = state.kpx(key_span(key.width))
        height = state.kpx(key_span(key.height, KEY_H))
        if not key.name:
            return ft.Container(width=width, height=height)
        pending = state.pending
        layer = {"ctrl": key.ctrl, "shift": key.shift}.get(pending, "")
        if len(key.name) == 1 and key.name.isalpha():
            uppercase = (pending == "shift") != state.caps
            layer = key.name.upper() if uppercase else key.name
        fill, text = theme.key_colours(key.style)
        light_key = luminance(fill) > LIGHT_KEY_LUMINANCE
        ctrl_colour = theme.ctrl_label_light if light_key else theme.ctrl_label_dark
        shift_colour = theme.shift_label_light if light_key else theme.shift_label
        if pending == key.name == "ctrl":
            fill, text = theme.ctrl_on, theme.ctrl_on_text
        elif pending == key.name == "shift":
            fill = theme.modifier_on
            ctrl_colour = theme.ctrl_on_text
        small = state.kpx(8 if key.width < 1 else 9)
        ctrl_label: ft.Control = label_text(key.ctrl, size=small, color=ctrl_colour, no_wrap=True)
        if key.name == "menu":
            ctrl_label = context_menu_icon(state.kpx(0.9), ctrl_colour)
        shift_label = label_text(key.shift, size=small, color=shift_colour, no_wrap=True)
        legends: list[ft.Control] = (
            [shift_label if pending == "shift" else ctrl_label]
            if key.name == "doc"
            else [ctrl_label, shift_label]
        )
        labels = ft.Row(
            legends,
            spacing=state.kpx(3),
            alignment=ft.MainAxisAlignment.CENTER,
            tight=True,
        )
        size = state.kpx(13 if key.height < 1 or key.width < 1 else 15)
        if key.name == "doc" and pending == "shift":
            layer = key.label
        main: ft.Control = label_text(
            f"{key.label} •" if pending == key.name else layer or key.label,
            size=size * 0.8 if pending == key.name else size,
            color=text,
            weight=ft.FontWeight.W_600,
            no_wrap=True,
        )
        if key.name == ACCENT_KEY:
            main = ft.Row(
                [
                    label_text("é", size=size, color=text),
                    ft.Icon(ft.Icons.SYNC, size=size * 0.75, color=text),
                ],
                spacing=0,
                tight=True,
                alignment=ft.MainAxisAlignment.CENTER,
            )
        elif key.name == "menu" and pending == "ctrl":
            main = context_menu_icon(state.kpx(1.3), text)
        elif key.name == STICK_KEY and self.on_stick is not None and state.system.touchpad_pointer:
            # a touchpad, not the joystick's centre point (Settings > Centre key pointer)
            main = ft.Icon(ft.Icons.TOUCH_APP_OUTLINED, size=size * 1.3, color=text)
        body: list[ft.Control] = [labels, main] if key.ctrl or key.shift else [main]
        stick = key.name == STICK_KEY and self.on_stick is not None
        held_arrow = key.name in {"left", "right", "up", "down"} and bool(self.on_arrow_hold)
        box = ft.Container(
            ft.Column(
                body,
                spacing=0,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
            ),
            width=width,
            height=height,
            alignment=ft.Alignment.CENTER,
            bgcolor=fill,
            border=self._border(key),
            border_radius=key_corners(key, height / 2 if key.style == "pad" else state.kpx(7)),
            # Not ink: an ink key is focusable, so Tab from a hardware keyboard landed on the
            # keypad and Enter then pressed that key too (pixel-6-results P2). A press dims the
            # key instead (cassim.app.press)
            ink=False,
            # No tip on a held arrow: by touch a tip shows on a long press, which took the
            # press from the key after half a second, and the arrow stopped repeating
            # (Simon, 2026-11-30).
            tooltip=None if held_arrow else key_tip(key),
        )
        self._boxes.append((key, box))
        if held_arrow:
            return self._arrow_key(box, key.name)
        if stick:
            return self._stick(box, width)
        return self._pressable_key(key, box, fill, row_height)

    def _border(self, key: Key) -> ft.Border | None:
        """A key's edge: the ring of a lesson's next key, or its own outline."""
        kpx, theme = self.state.kpx, self.theme
        modifier, _, plain = self.glow.rpartition("+")
        next_key = modifier if modifier and self.state.pending != modifier else plain
        if self.glow and key.name == next_key:
            return ft.Border.all(kpx(2.5), theme.panel_accent)
        if key.outline or key.name == "shift":
            shift = key.name == "shift"
            return ft.Border.all(kpx(2), theme.shift_outline if shift else theme.key_outline)
        if theme.key_edge != theme.background:
            return ft.Border.all(kpx(1), theme.key_edge)
        return None

    def _pressable_key(
        self, key: Key, box: ft.Container, fill: str, row_height: float
    ) -> ft.Control:
        """A key that takes taps but never the keyboard focus (cassim.app.press); the upper
        piece of the L-shaped return key carries a seam down to its foot."""
        state = self.state
        width, height = box.width or 0.0, box.height or 0.0

        def press(name: str = key.name) -> None:
            self.on_key(name)

        if key.join == "down":  # fill the gap down to the lower piece, so the two read as one
            seam = ft.Container(
                left=0, top=height - 1, width=width, height=state.kpx(KEY_GAP) + 2, bgcolor=fill
            )
            # sized to the piece, so the seam overflows into the gap without growing the row
            piece = ft.Stack(
                [box, seam], width=width, height=height, clip_behavior=ft.ClipBehavior.NONE
            )
            pressed = pressable(piece, press)
            if row_height <= height:
                return pressed
            # a piece shorter than its row (return's tab) sits at the row's foot, by the gap
            return ft.Container(
                pressed, width=width, height=row_height, alignment=ft.Alignment.BOTTOM_CENTER
            )
        return pressable(box, press)

    def _arrow_key(self, box: ft.Control, name: str) -> ft.Control:
        hold = self.on_arrow_hold
        assert hold is not None
        down = False

        def start(_: ft.TapEvent) -> None:
            nonlocal down
            down = True
            dim(box, on=True)
            self.held = name
            hold(name, True)

        def stop(_: object) -> None:
            dim(box, on=False)
            if self.held == name:
                self.held = ""
            hold(name, False)

        def tap(_: ft.TapEvent) -> None:
            nonlocal down
            if not down:
                self.on_key(name)
            down = False

        def cancel(event: object) -> None:
            nonlocal down
            stop(event)
            down = False

        return ft.GestureDetector(
            content=box,
            on_tap_down=start,
            on_tap_up=stop,
            on_tap_cancel=cancel,
            on_tap=tap,
        )

    def _stick(self, box: ft.Control, width: float) -> ft.Control:
        """The centre key: a tap is a tap, and a drag steers the pointer like a joystick, by how
        far the finger has gone from where it pressed (in key widths, so the feel does not
        change with the keypad's scale)."""
        on_stick = cast("Stick", self.on_stick)

        # Flet looks through the page for changes after every handler, about 14 ms on a
        # Pixel 6. The finger reports 60 times a second, so the pointer's own steps waited
        # behind those checks and it crawled (Simon, 2026-11-30): these ask for none.
        def down(event: ft.DragDownEvent) -> None:
            ft.context.disable_auto_update()
            self._down = (event.local_position.x, event.local_position.y)

        def start(event: ft.DragStartEvent) -> None:
            ft.context.disable_auto_update()
            if self.state.system.touchpad_pointer:
                # A touchpad goes by the finger's travel. Flutter calls a drag a drag after
                # about 36 px: counted from the press, the pointer's first move was that far
                # times the gain, and no small move could be made.
                self._down = (event.local_position.x, event.local_position.y)
            on_stick("start", 0.0, 0.0)

        def move(event: ft.DragUpdateEvent) -> None:
            ft.context.disable_auto_update()
            x, y = self._down
            here = event.local_position
            on_stick("move", (here.x - x) / width, (here.y - y) / width)

        return ft.GestureDetector(
            box,
            on_tap=lambda _: on_stick("tap", 0.0, 0.0),
            # held still: a ctrl+click, which takes hold on a Graphs page (run 9, R9-G1)
            on_long_press_start=lambda _: on_stick("hold", 0.0, 0.0),
            on_pan_down=down,
            on_pan_start=start,
            on_pan_update=move,
            on_pan_end=lambda _: on_stick("end", 0.0, 0.0),
            on_pan_cancel=lambda _: on_stick("end", 0.0, 0.0),
            drag_interval=16,
        )


def key_corners(key: Key, radius: float) -> ft.BorderRadius:
    """Rounded corners, except where a key's two pieces meet (an L-shaped return key): the upper
    piece is square below, and the lower, wider piece square at its top right."""
    if key.join == "down":
        return ft.BorderRadius(radius, radius, 0, 0)
    if key.join == "up":
        return ft.BorderRadius(radius, 0, radius, radius)
    return ft.BorderRadius.all(radius)


def key_tip(key: Key) -> str | None:
    """What the other layers of a key do, for a mouse hover or a long press."""
    layers = (("ctrl", key.ctrl), ("shift", key.shift))
    return ", ".join(f"{layer}: {label}" for layer, label in layers if label) or None
