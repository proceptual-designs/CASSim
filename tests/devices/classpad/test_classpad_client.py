"""Cauchy's screen as the browser has it, after going from application to application
(FR-CPD-005, FR-DEV-002): `FletClient` applies each update as the browser does."""

from __future__ import annotations

import asyncio
from typing import Any

import flet as ft
import pytest
from tests.app.flet_client import FletClient
from tests.devices.classpad.test_classpad_main import started

import cassim.app.flet_diff  # noqa: F401  (as the shell has it)
from cassim.devices.classpad.ui.app import APP_LABELS, EACT_APP, GRAPH_APP, MAIN_APP, ClassPadApp


@pytest.fixture(autouse=True)
def _no_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stand-in browser has none for `page.run_task` (a column put back on the page)."""
    monkeypatch.setattr(ft.Page, "run_task", lambda *_: None)


def shown(view: str) -> tuple[ClassPadApp, FletClient]:
    app = started()
    app.cassim_action(f"view:{view}")
    client = FletClient()
    client.page.add(app.root)  # `root.update()` reaches it, as in the browser
    return app, client


def tasks(app: ClassPadApp) -> None:
    page: Any = app.page
    page.run_tasks()


def draw(app: ClassPadApp, text: str) -> None:
    asyncio.run(app._define_graph("y1", text))
    app._fill_graph_fields()
    app.draw_graphs()
    tasks(app)


@pytest.mark.parametrize("view", ["computer", "handheld"])
def test_graph_and_table_comes_back_whole_from_main(view: str) -> None:
    """The toolbar was empty in Computer view (beta, 2026-12-25)."""
    app, client = shown(view)
    app.show_app(GRAPH_APP)
    draw(app, "x^2-4")
    for name in (MAIN_APP, GRAPH_APP):
        app.show_app(name)
        tasks(app)
        client.check(app.root)


@pytest.mark.parametrize("view", ["computer", "handheld"])
def test_every_application_is_whole_on_the_second_visit(view: str) -> None:
    app, client = shown(view)
    for _ in range(2):
        for name in APP_LABELS:
            app.show_app(name)
            tasks(app)
            client.check(app.root)


@pytest.mark.parametrize("view", ["computer", "handheld"])
def test_a_graph_strip_is_whole_each_time_it_opens(view: str) -> None:
    app, client = shown(view)
    app.show_app(EACT_APP)
    rows = [{"kind": "strip", "app": "graph_editor", "text": ""}]
    asyncio.run(app.eact.load({"rows": rows}))
    row = app.eact.page.rows[0]
    asyncio.run(app.graph_strip.open(row))
    draw(app, "x^2-4")
    for _ in range(2):
        app.close_graph_strip()
        tasks(app)
        client.check(app.root)
        asyncio.run(app.graph_strip.open(row))
        client.check(app.root)
