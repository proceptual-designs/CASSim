"""Noether refuses another app's document by that app's name (decision 0048, FR-DOC-010)."""

from __future__ import annotations

import asyncio

import pytest
from tests.devices.nspire.test_splitter_drag import handheld_app

from cassim.devices.nspire.document import check_app, loads
from cassim.doc.serialize import DocumentFileError

CAUCHY = '{"format":"cassim-document","device":"classpad","schema":5}'


@pytest.mark.parametrize(
    ("device", "name"), [("classpad", "Cauchy"), ("scientific", "Scientific"), ("odd", "odd")]
)
def test_another_apps_document_is_refused_by_that_apps_name(device: str, name: str) -> None:
    text = f'{{"format":"cassim-document","device":"{device}","schema":5}}'
    with pytest.raises(DocumentFileError, match=f"this document is for {name}, not Noether"):
        loads(text)


def test_text_that_is_not_a_document_is_left_for_the_loader() -> None:
    check_app("not json")
    check_app("[1, 2]")
    check_app('{"device": "nspire"}')


def test_importing_a_cauchy_document_names_cauchy_and_keeps_the_open_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _ = handheld_app(1200, 800)
    before = app.state.document
    notices: list[tuple[str, str]] = []

    async def pick_file(extensions: object, title: str) -> str:
        return CAUCHY

    monkeypatch.setattr(app.shell, "pick_file", pick_file)
    monkeypatch.setattr(app, "notice", lambda title, message: notices.append((title, message)))
    asyncio.run(app.import_file())
    assert notices == [("Cannot open that file", "this document is for Cauchy, not Noether")]
    assert app.state.document is before
