# Requirements traced here: FR-EDT-003
"""The settings line at the top of an exported program (decision 0049)."""

from __future__ import annotations

import pytest

from cassim.devices.pseudocode.file_header import FileSettings, header, read_header, with_header

PROGRAM = "x ← 1\nprint x\n"


def test_python_and_pseudocode_lines_use_their_own_comment() -> None:
    python = FileSettings(language="python", number="exact", angle="degree")
    assert header(python) == (
        "# cassim: angle=degree domain=real language=python number=exact version=1"
    )
    pseudo = FileSettings(domain="complex")  # FR-SET-003
    assert header(pseudo) == (
        "// cassim: angle=radian domain=complex language=pseudocode number=approx version=1"
    )


@pytest.mark.parametrize(
    "settings",
    [
        FileSettings(),
        FileSettings(language="python", number="auto", angle="degree"),
        FileSettings(language="pseudocode", number="exact"),
        FileSettings(domain="complex"),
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
    assert read_header("// cassim: domain=quaternion\nx") == (FileSettings(), "x")
    # a line with no known setting is the program's own comment, kept (batch review)
    assert read_header("# cassim:\nprint(1)") == (None, "# cassim:\nprint(1)")

    assert read_header("# cassim: language=basic") == (FileSettings(language="python"), "")


def test_windows_line_endings_and_a_byte_order_mark_are_read() -> None:
    text = "﻿# CASSim: number=auto language=python\r\nprint(1)\r\n"
    assert read_header(text) == (FileSettings("python", "auto"), "print(1)\r\n")


def test_an_ordinary_comment_starting_cassim_is_kept() -> None:
    """Batch review: `# CASSim: question 3 working` has no known setting, so it is the
    program's own comment and stays in the editor."""
    text = "# CASSim: question 3 working\nprint(1)"
    assert read_header(text) == (None, text)
