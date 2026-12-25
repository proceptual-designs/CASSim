"""Mends Flet's update of a control that was off the page and comes back changed.

Flet (1.1.4, and still 1.2.0) sends such a control whole, and then also the differences from when
it was last on the page, which the browser applies on top. A list that had got shorter raised an
error there and the rest of the update was lost: Cauchy's Graph & Table came back from Main with
no toolbar in Computer view (2026-12-25). One that had got longer had its new items twice.

`mend()` leaves out the second part: a control being sent whole is not compared with itself. One
that only moves within its list is not sent whole, and is compared as before. It is called when
this module is imported, by the shell. `tests/app/test_flet_diff.py` says when Flet has mended it.
"""

from __future__ import annotations

from typing import Any

from flet.controls.object_patch import DiffBuilder

_compare: Any = DiffBuilder._compare_dataclasses


def _compare_unless_sent(self: DiffBuilder, *compared: object) -> None:
    *_, src, dst, frozen = compared  # after the parent and the path
    if src is dst and not frozen:
        added = self._added_dataclasses
        if added.get(self._get_dataclass_key(dst)) is dst:
            return
    _compare(self, *compared)


def mend() -> None:
    """Put the comparison above in place of Flet's."""
    builder: Any = DiffBuilder
    builder._compare_dataclasses = _compare_unless_sent


mend()
