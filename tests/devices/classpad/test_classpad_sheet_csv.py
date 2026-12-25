"""The Spreadsheet's Import CSV… and Export CSV… (FR-SHEET-003)."""

from __future__ import annotations

import asyncio

import pytest
from tests.devices.classpad.test_classpad_sheet_edit import entry, select
from tests.devices.classpad.test_classpad_spreadsheet import opened, shown, type_cell

from cassim.devices.classpad import sheet_edit
from cassim.devices.classpad import spreadsheet as model
from cassim.sheet.fileio import read_csv


def test_a_file_goes_in_from_the_cell() -> None:
    sheet = model.Spreadsheet()
    sheet.put((2, 1), "old")
    sheet.cells[2, 1].calc = True
    sheet_edit.place_csv(sheet, (1, 1), b'\xef\xbb\xbfName,Mark\r\n"cat, dog",-1.5e-3\r\n=B2,')
    found = {model.cell_name(key): cell.entry for key, cell in sheet.cells.items()}
    assert found == {"B2": "Name", "C2": "Mark", "B3": "cat, dog", "C3": "-1.5ᴇ-3", "B4": "=B2"}
    assert not sheet.cells[2, 1].calc
    sheet.cells[2, 2].settle()
    assert sheet.cells[2, 2].value is not None  # a number, not text


@pytest.mark.parametrize(("start", "data"), [((63, 0), b"1,2"), ((0, 998), b"1\n2")])
def test_a_file_that_does_not_fit_changes_nothing(start: model.Key, data: bytes) -> None:
    sheet = model.Spreadsheet()
    with pytest.raises(ValueError, match="does not fit"):
        sheet_edit.place_csv(sheet, start, data)
    assert not sheet.cells


def test_import_and_export_in_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    app = opened()
    saved: list[tuple[str, bytes]] = []
    notices: list[tuple[str, str]] = []
    files = [b"1,=A1+2,word\n1/3,=1/3,12345678901234567890\n", b"\xff\xfe\x00", None]

    async def pick(extensions: tuple[str, ...], title: str) -> bytes | None:
        assert (extensions, title) == (("csv",), "Import CSV data")
        return files.pop(0)

    async def save(name: str, data: bytes, title: str) -> None:
        assert title == "Export CSV data"
        saved.append((name, data))

    monkeypatch.setattr(app.shell, "pick_file_bytes", pick, raising=False)
    monkeypatch.setattr(app.shell, "save_bytes_file", save, raising=False)
    monkeypatch.setattr(app.shell, "notice", lambda *words: notices.append(words))
    select(app, "A1")
    asyncio.run(app.sheet.import_csv())
    assert (shown(app, "B1"), entry(app, "B1")) == ("3", "=A1+2")
    assert shown(app, "B2") == "0.33333"
    asyncio.run(app.sheet.export_csv())
    assert saved[0][0] == "spreadsheet.csv"
    assert saved[0][1].startswith(b"\xef\xbb\xbf")  # so Excel reads `x̄` as UTF-8
    rows = [[cell.text for cell in row] for row in read_csv(saved[0][1])]
    assert rows == [["1", "3", "word"], ["1/3", "0.333333333333333", "12345678901234567890"]]
    asyncio.run(app.sheet.import_csv())
    assert notices[0][0] == "Cannot import CSV data"
    asyncio.run(app.sheet.import_csv())  # nothing picked
    assert shown(app, "B1") == "3"
    assert len(notices) == 1


def test_an_empty_sheet_and_gaps_export() -> None:
    assert sheet_edit.csv_rows(model.Spreadsheet()) == []
    app = opened()
    type_cell(app, "B2", "2ᴇ5")
    assert sheet_edit.csv_rows(app.sheet.sheet) == [["", ""], ["", "2e5"]]
