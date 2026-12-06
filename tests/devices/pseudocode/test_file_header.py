# Requirements traced here: FR-EDT-003
"""The settings line at the top of an exported program (decision 0049)."""

from __future__ import annotations

import pytest

from cassim.devices.pseudocode.file_header import FileSettings, header, read_header, with_header

PROGRAM = "x ← 1\nprint x\n"


def test_python_and_pseudocode_lines_use_their_own_comment() -> None:
    python = FileSettings(language="python", number="exact", angle="degree")
    assert header(python) == "# cassim: angle=degree language=python number=exact version=1"
    pseudo = FileSettings()
    assert header(pseudo) == "// cassim: angle=radian language=pseudocode number=approx version=1"


@pytest.mark.parametrize(
    "settings",
    [
        FileSettings(),
        FileSettings(language="python", number="auto", angle="degree"),
        FileSettings(language="pseudocode", number="exact"),
    ],
)
def test_the_line_round_trips(settings: FileSettings) -> None:
    assert read_header(with_header(PROGRAM, settings)) == (settings, PROGRAM)


def test_a_file_with_no_line_is_left_as_it_is() -> None:
    for text in (PROGRAM, "# a comment\nprint(1)\n", "", "cassim: number=exact\n"):
        assert read_header(text) == (None, text)


def test_unknown_keys_are_ignored_and_bad_values_fall_back() -> None:
    text = "// cassim: angle=gradian colour=red number=EXACT version=9 junk\nprint 1\n"
    assert read_header(text) == (FileSettings(number="exact"), "print 1\n")
    # no language: the comment says which
    assert read_header("# cassim:\nprint(1)")[0] == FileSettings(language="python")
    assert read_header("# cassim: language=basic") == (FileSettings(language="python"), "")


def test_windows_line_endings_and_a_byte_order_mark_are_read() -> None:
    text = "﻿# CASSim: number=auto language=python\r\nprint(1)\r\n"
    assert read_header(text) == (FileSettings("python", "auto"), "print(1)\r\n")
