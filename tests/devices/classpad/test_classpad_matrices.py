"""Cauchy's matrix commands where the ClassPad differs from the Nspire (FR-CAT-001).

ClassPad check 5 AN9 (emulator): `ref` takes the first nonzero entry down each column as the
pivot, not the largest, and Copy puts a matrix on the clipboard with commas between its rows.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.devices.classpad.test_classpad_main import started, type_entry

from cassim.devices.classpad import keyboards as kb
from cassim.devices.classpad import main as history_model


@pytest.mark.parametrize(
    ("entry", "result"),
    [
        ("ref([[1,2,3][4,5,6]])", "[[1,2,3][0,1,2]]"),  # the Nspire: [[1,5/4,3/2][0,1,2]]
        ("ref([[-2,-2,0,-6][1,-1,9,-9][-5,2,4,-4]])", "[[1,1,0,3][0,1,-9/2,6][0,0,1,-62/71]]"),
        ("ref([[0,1][2,3]])", "[[1,3/2][0,1]]"),  # a zero entry is passed over
        ("diag([[1,2][3,4]])", "[1,4]"),
        ("rowNorm([[1,-2,3][4,-5,-6]])", "15"),
    ],
)
def test_the_classpads_ref_and_the_other_matrix_lines(entry: str, result: str) -> None:
    """Check 5 AN9: the emulator's results."""
    app = started()
    type_entry(app, entry)
    assert app.area.pairs[-1].text == result


def test_a_copied_matrix_has_commas_between_its_rows() -> None:
    assert history_model.copied("[[1,1,0,3][0,1,-9/2,6]]") == "[[1,1,0,3],[0,1,-9/2,6]]"
    assert history_model.copied("{1,2}") == "{1,2}"
    app = started()
    type_entry(app, "ref([[-2,-2,0,-6][1,-1,9,-9][-5,2,4,-4]])")
    app.choose((len(app.area.pairs) - 1, history_model.RESULT))
    app.press(kb.Key("Copy", action=kb.COPY))
    shell: Any = app.shell
    assert shell.clipboard == "[[1,1,0,3],[0,1,-9/2,6],[0,0,1,-62/71]]"
    type_entry(app, shell.clipboard)  # Main reads it back as the same matrix
    assert app.area.pairs[-1].text == "[[1,1,0,3][0,1,-9/2,6][0,0,1,-62/71]]"
