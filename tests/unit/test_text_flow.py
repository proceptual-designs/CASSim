# Requirements traced here: FR-NOTE-001
"""Words and 2D maths set in lines together (emulator check 6 run 14, CD1 to CD7)."""

import json

import pytest
from tools import text_metrics

from cassim.device.editor import Row
from cassim.device.editor_ast import row_from_text
from cassim.device.text_flow import ARROW, Flow, Piece, Place, flow, text_width


def _maths(block: int, text: str, answer: str = "") -> list[Piece]:
    pieces = [Piece(block, "input", row=row_from_text(text))]
    if answer:
        pieces.append(Piece(block, "answer", row=row_from_text(answer), mark=ARROW))
    return pieces


def _lines(page: Flow) -> list[str]:
    return [
        "".join(r.text if r.layout is None else f"[{r.part}]" for r in line.runs)
        for line in page.lines
    ]


def test_the_widths_are_those_of_the_font_that_draws() -> None:
    path = text_metrics.font_file()
    if path is None:
        pytest.skip("needs flet_web's Roboto")
    saved = json.loads(text_metrics.OUT.read_text(encoding="utf-8"))
    assert saved == text_metrics.metrics(path)
    assert text_width("iii") < text_width("WWW")
    assert text_width("中") == 1.0


def test_words_wrap_at_the_width_and_spaces_hang() -> None:
    page = flow([Piece(0, text="one two three\n\nfour")], text_width("one two") + 0.01)
    assert _lines(page) == ["one two ", "three", "", "four"]
    assert page.caret(Place(0, pos=8))[0] == 0  # the start of `three`, not after the space
    assert page.caret(Place(0, pos=13))[0] == pytest.approx(text_width("three"))
    long = flow([Piece(0, text="w" * 40)], 10)
    assert len(long.lines) > 1
    assert "".join(_lines(long)) == "w" * 40


def test_a_box_sits_in_the_line_with_the_words_round_it() -> None:
    page = flow([Piece(0, text="before "), *_maths(1, "1/2", "1/2"), Piece(2, text=" after")], 60)
    assert len(page.lines) == 1
    assert _lines(page) == ["before [input][answer] after"]
    plain = flow([Piece(0, text="before after")], 60)
    assert page.height > plain.height  # the line grows to hold the fraction
    assert len({run.baseline for run in page.runs}) == 1


def test_a_box_that_does_not_fit_goes_whole_to_the_next_line_and_breaks_at_the_arrow() -> None:
    """CD4."""
    page = flow(
        [
            Piece(0, text="This text runs to here so "),
            *_maths(1, "expand((x+1)^6)", "x^6+6*x^5+15*x^4+20*x^3+15*x^2+6*x+1"),
            Piece(2),
        ],
        16,
    )
    assert _lines(page)[:2] == ["This text runs to here so ", "[input]"]
    assert page.lines[2].runs[0].part == "answer"
    assert page.lines[2].runs[0].mark


def test_a_long_answer_wraps_after_its_operators() -> None:
    """Ours, not the device's, which cuts it off (CD5)."""
    row = row_from_text("+".join(f"a{n}" for n in range(30)))
    page = flow([Piece(0, "answer", row=row, mark=ARROW)], 20)
    runs = page.runs
    assert len(runs) > 2
    assert all(run.width <= 20 for run in runs)
    assert [run.start for run in runs[1:]] == [run.end for run in runs[:-1]]
    for run in runs[1:]:
        assert row[run.start - 1] == "+"
        assert page.line_of(Place(0, "answer", run.start)) == run.line


@pytest.mark.parametrize("width", [60, 12])
def test_a_click_where_the_cursor_is_drawn_finds_its_place(width: float) -> None:
    fraction = Piece(1, "input", row=row_from_text("(x+1)/2+3"))
    assert fraction.row is not None
    pieces = [Piece(0, text="some words here "), fraction, Piece(2, text=" and more after")]
    page = flow(pieces, width)
    places = [Place(0, pos=n) for n in range(16)]
    places += [Place(1, "input", n) for n in range(1, len(fraction.row))]
    places += [Place(1, "input", n, ((0, slot),)) for slot, n in ((0, 1), (0, 2), (1, 0), (1, 1))]
    places += [Place(2, pos=n) for n in range(1, 16)]
    for place in places:
        x, top, bottom = page.caret(place)
        assert page.hit(x, (top + bottom) / 2) == place


def test_up_and_down_keep_across_and_stop_at_the_edges() -> None:
    page = flow([Piece(0, text="iiiiiiii\nWWWW\nend")], 60)
    down = page.beside(Place(0, pos=8), 1)
    assert down is not None
    assert 9 < down.pos < 13
    assert page.beside(Place(0, pos=3), -1) is None
    assert page.beside(Place(0, pos=16), 1) is None
    assert page.edge(Place(0, pos=11), end=False).pos == 9
    assert page.edge(Place(0, pos=11), end=True).pos == 13


def test_the_end_of_a_broken_line_stays_on_it() -> None:
    page = flow([Piece(0, text="one two three")], text_width("one two") + 0.01)
    end = page.edge(Place(0, pos=1), end=True)
    assert page.line_of(end) == 0


def test_what_is_selected_and_framed() -> None:
    page = flow([Piece(0, text="one two three"), *_maths(1, "2+3", "5"), Piece(2)], 60)
    (box, *more) = page.selection(Place(0), 1, 6)
    left = min(b[0] for b in [box, *more])
    right = max(b[0] + b[2] for b in [box, *more])
    assert left == pytest.approx(text_width("o"))
    assert right == pytest.approx(text_width("one tw"))
    assert len(page.selection(Place(1, "input"), 0, 2)) == 1
    (frame,) = page.frames(1)
    assert frame[2] == pytest.approx(sum(run.width for run in page.runs if run.block == 1))


def test_kept_maths_follows_its_letters_and_the_names_defined() -> None:
    row: Row = ["r", "a", "t", "e"]
    names: set[str] = set()

    def drawn() -> object:
        layout = flow([Piece(0, "input", row=row)], 40, names.__contains__).runs[0].layout
        assert layout is not None
        return layout

    first = drawn()
    assert drawn() is first
    names.add("rate")
    assert drawn() is not first
    row.append("2")
    longer = drawn()
    row.pop()
    assert drawn() is not longer
