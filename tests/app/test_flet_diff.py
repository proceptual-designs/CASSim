"""A control that comes back to the page reaches the browser as it is (FR-DEV-002).

`cassim.app.flet_diff` mends Flet's update; `FletClient` applies it as the browser does.
"""

from __future__ import annotations

import flet as ft
import pytest
from flet.controls.object_patch import DiffBuilder
from tests.app.flet_client import FletClient

from cassim.app import flet_diff


class Screen:
    """A page with one place, for a part with a row of buttons or for something else."""

    def __init__(self) -> None:
        self.client = FletClient()
        self.row = ft.Row()
        self.part = ft.Column([self.row])
        self.other = ft.Text("other")
        self.body = ft.Container(self.other)
        self.root = ft.Container(self.body)
        self.client.page.add(self.root)

    def show(self, control: ft.Control) -> None:
        self.body.content = control
        self.root.update()

    def fill(self, *names: str) -> None:
        self.row.controls = [ft.Button(name) for name in names]

    def seen(self) -> list[str]:
        return [button["content"] for button in self.client.shown(self.row).get("controls", [])]


CASES = [("abcd", "ab"), ("ab", "abcd"), ("abc", "xyz"), ("abc", ""), ("", "abc")]


@pytest.mark.parametrize(("before", "after"), CASES)
def test_a_part_changed_while_away_comes_back_as_it_is(before: str, after: str) -> None:
    screen = Screen()
    screen.fill(*before)
    screen.show(screen.part)
    screen.show(screen.other)
    screen.fill(*after)
    screen.show(screen.part)
    assert screen.seen() == list(after)
    screen.fill("p", "q")  # and what changes next is still sent
    screen.root.update()
    assert screen.seen() == ["p", "q"]


def test_items_moved_and_changed_in_a_list_are_still_sent() -> None:
    screen = Screen()
    screen.fill(*"abc")
    screen.show(screen.part)
    first, second, third = screen.row.controls
    assert isinstance(first, ft.Button)
    first.content = "A"
    screen.row.controls = [third, ft.Button("new"), first]
    screen.root.update()
    assert screen.seen() == ["c", "new", "A"]
    assert second not in screen.row.controls


def test_a_control_moved_to_another_parent_is_sent_once() -> None:
    screen = Screen()
    screen.fill(*"abc")
    screen.show(screen.part)
    screen.fill("a")
    screen.show(screen.row)  # out of its column and into the place itself, with fewer buttons
    assert screen.seen() == ["a"]


def test_flet_still_needs_the_mend(monkeypatch: pytest.MonkeyPatch) -> None:
    """When this fails after an upgrade, Flet has mended it: delete `cassim.app.flet_diff`."""
    monkeypatch.setattr(DiffBuilder, "_compare_dataclasses", flet_diff._compare)
    screen = Screen()
    screen.fill(*"ab")
    screen.show(screen.part)
    screen.show(screen.other)
    screen.fill(*"abcd")
    screen.show(screen.part)
    assert screen.seen() != list("abcd")
