"""Flet events built from what the web client sends (FR-GRAPH-005, FR-GRAPH-008).

A finger held on a Graphs slider's thumb and then moved sent a long-press move that Flet 1.0.5
could not build ("missing 1 required keyword-only argument: 'offset_from_origin'"), and the app
was replaced by an error (Pixel 6, 2026-12-17). `cassim.app.flet_events` mends the event class.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, cast

import flet as ft
import flet_web
from flet.messaging.protocol import Message
from flet.messaging.session import Session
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


class _Connection:
    """The least of a client connection a session needs: it keeps what it is sent."""

    pubsubhub = None

    def __init__(self) -> None:
        self.sent: list[Message] = []

    def send_message(self, message: Message) -> None:
        self.sent.append(message)


def test_a_reply_for_a_control_that_has_gone_does_not_stop_the_app() -> None:
    """FR-TUT-007: a `scroll_to` sent to a lesson's words was answered after a redraw had
    replaced them, and Flet 1.0.5 raised in the loop that reads the client's messages, so the
    whole app froze (the Noether's regression and complex-number lessons, Pixel 6, 0.4.0,
    2026-12-17). Flet 1.1 mends it: the reply reaches its waiting call and nothing is raised."""
    connection = _Connection()
    session = Session(cast("Any", connection))
    words = ft.Column()
    session.index[words._i] = words

    async def scroll_and_redraw() -> object:
        call = asyncio.create_task(session.invoke_method(words._i, "scroll_to", {}))
        await asyncio.sleep(0)
        sent = connection.sent[-1].body
        del session.index[words._i]  # a redraw replaced the words before the client answered
        session.handle_invoke_method_results(words._i, sent.call_id, "done", None)
        return await asyncio.wait_for(call, 1)

    assert asyncio.run(scroll_and_redraw()) == "done"
