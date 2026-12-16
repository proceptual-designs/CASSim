"""Flet events built from what the web client sends (FR-GRAPH-005, FR-GRAPH-008).

A finger held on a Graphs slider's thumb and then moved sent a long-press move that Flet 1.0.5
could not build ("missing 1 required keyword-only argument: 'offset_from_origin'"), and the app
was replaced by an error (Pixel 6, 2026-12-17). `cassim.app.flet_events` mends the event class.
"""

from __future__ import annotations

from pathlib import Path

import flet as ft
import flet_web
from flet.utils.from_dict import from_dict

import cassim.app.flet_events  # noqa: F401  (mends the classes when imported)


def _payload(**extra: object) -> dict[str, object]:
    # the keys the web client sends for a long-press move (its main.dart.js)
    return {"control": ft.Container(), "name": "long_press_move_update", **extra}


def test_a_long_press_move_from_the_client_builds_its_event() -> None:
    event = from_dict(
        ft.LongPressMoveUpdateEvent,
        _payload(
            l={"x": 1, "y": 2},
            g={"x": 3, "y": 4},
            ofo={"x": 5, "y": 6},
            lofo={"x": 7, "y": 8},
        ),
    )
    assert event.local_position == ft.Offset(1, 2)
    assert event.offset_from_origin == ft.Offset(5, 6)
    assert event.local_offset_from_origin == ft.Offset(7, 8)


def test_a_long_press_move_missing_its_offsets_still_builds() -> None:
    event = from_dict(ft.LongPressMoveUpdateEvent, _payload(l={"x": 1, "y": 2}))
    assert event.local_position == ft.Offset(1, 2)
    assert event.offset_from_origin == ft.Offset(0, 0)


def test_the_bundled_client_sends_the_key_the_event_reads() -> None:
    """When Flet is upgraded, the client must still send the keys read here: if this fails,
    check `_RENAMED` in `cassim.app.flet_events` against the new client."""
    script = Path(flet_web.__file__).parent / "web" / "main.dart.js"
    text = script.read_text(encoding="utf-8")
    assert '"l",' in text
    assert '"ofo",' in text
    assert '"lofo",' in text
