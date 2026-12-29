"""FR-PROG-002: a program's text set out: blocks indented, and words by kind for their colour."""

import pytest

from cassim.core import dialect
from cassim.device import math_layout as ml
from cassim.device import program_text
from cassim.device.editor import Editor, Kind, Template
from cassim.device.program_text import blocks, brackets, coloured, indented_blocks, is_program

FULL = """Define z(n)=
Func
Local i
For i,1,n
  If i=1 Then
    Disp "If: Then"
  ElseIf i=2 Then
    Disp 2
  Else
    While i>3
      i:=i-1
    EndWhile
  EndIf
EndFor
Try
  a:=1
Else
  a:=2
EndTry
Return a
EndFunc"""


def test_python_and_pseudocode_have_brackets_too() -> None:
    """As TI-Basic has (Simon, 2026-12-29), by how far in the lines are."""
    python = "def f(n):\n  p = 1\n\n  if n:\n    p = 2\n  else:\n    p = 3\n  return p\nf(1)"
    assert indented_blocks(python) == [(0, 7, 0), (3, 6, 1)]
    pseudocode = "for k from 1 to 3\n  if k > 1 then\n    print k\n  end if\nend for\nprint 1"
    assert indented_blocks(pseudocode) == [(0, 4, 0), (1, 3, 1)]
    assert indented_blocks("repeat\n  x ← 1\nuntil x = 1\nwhile y\n  y ← 0") == [
        (0, 2, 0),
        (3, 4, 0),
    ]
    assert indented_blocks("x = 1\nif x:\n  ") == [(1, 2, 0)]  # still being typed
    assert indented_blocks("a\nb\n\nc") == []
    assert brackets("if x:\n  y", "python") == [[(0, "first")], [(0, "last")]]


def test_each_block_has_its_lines_and_how_many_it_is_in() -> None:
    assert blocks(FULL) == [(3, 13, 0), (4, 12, 1), (9, 11, 2), (14, 18, 0)]


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("If n=0\nReturn 1\nReturn 2", []),  # with no Then, one statement and no block
        ("Define b(n)=Func:For i,1,n\nx:=x+1\nEndFor:Return x\nEndFunc", [(0, 2, 0)]),
        ("Loop:x:EndLoop\ny", []),  # on one line there is nothing to join
        ("EndIf\nEndFor\nx", []),  # more ends than starts
        ('Disp "For"\nx © Loop\ny', []),
        ("format:=1\nx", []),
        ("loop\nx\nif x then\ny", [(0, 3, 0), (2, 3, 1)]),  # still being typed
    ],
)
def test_which_lines_a_block_has(text: str, wanted: list[tuple[int, int, int]]) -> None:
    assert blocks(text) == wanted


def test_the_brackets_beside_each_line() -> None:
    assert brackets("a\nLoop\nIf b Then\nEndIf\nEndLoop") == [
        [],
        [(0, "first")],
        [(0, "middle"), (1, "first")],
        [(0, "middle"), (1, "last")],
        [(0, "last")],
    ]


def test_words_have_their_kinds() -> None:
    assert coloured('Disp "a b",f(x)+2.5 © note') == (
        ("Disp", "function"), (" ", "plain"), ('"a b"', "string"), (",", "plain"),
        ("f", "plain"), ("(", "plain"), ("x", "plain"), (")", "plain"), ("+", "operator"),
        ("2.5", "number"), (" ", "plain"), ("© note", "comment"),
    )  # fmt: skip
    for line in FULL.split("\n"):
        assert "".join(text for text, _ in coloured(line)) == line
    assert is_program("Define f(x)=Func:x:EndFunc")
    assert not is_program('func2(x)+"Func"')


@pytest.mark.parametrize(
    ("line", "word", "kind"),
    [
        ("Local a", "Local", "definition"),
        ("EndFunc", "EndFunc", "definition"),
        ("elseif a then", "then", "keyword"),
        ("Return solve(x=1,x)", "solve", "function"),
        ("Return Sin(x)", "Sin", "function"),
        ("Return sin+1", "sin", "plain"),  # not called
        ("If a and b", "and", "operator"),
        ("Return mine(x)", "mine", "plain"),
    ],
)
def test_words_are_of_a_kind_by_what_they_do(line: str, word: str, kind: str) -> None:
    assert dict(coloured(line))[word] == kind


def _layout(text: str) -> ml.Layout:
    editor = Editor()
    editor.multiline = True
    editor.insert_linear(text)
    return ml.layout(editor.root)


def test_a_calculator_entry_has_brackets_and_its_lines_start_level() -> None:
    lines = "Define f(n)=Func\nLoop\nIf n=0 Then\nReturn 1\nEndIf\nEndLoop\nEndFunc"
    layout = _layout(lines)
    starts = [0, *(n + 1 for n, char in enumerate(lines) if char == "\n")]
    lefts = {layout.caret((), start)[0] for start in starts}
    assert len(lefts) == 1
    x, top, bottom = layout.caret((), starts[3])
    assert layout.hit(x, (top + bottom) / 2) == ((), starts[3])
    sides = [i for i in layout.items if isinstance(i, ml.Rule) and i.kind and i.height > 1]
    assert [side.kind for side in sides] == ["block0", "block1"]
    assert sides[0].x < sides[1].x < x
    assert sides[0].height > sides[1].height
    assert not [i for i in _layout("a\nb").items if isinstance(i, ml.Rule)]


def test_only_a_program_has_its_words_coloured() -> None:
    def kinds(text: str) -> dict[str, str]:
        return {i.text: i.kind for i in _layout(text).items if isinstance(i, ml.Glyphs) and i.kind}

    assert "Return" in kinds("Define f(n)=Func\nReturn 1\nEndFunc")
    assert kinds("solve(x=1 and y=2,x)") == {}


def test_a_function_inside_a_template_is_coloured_too() -> None:
    row = [*"Define f(x)=Func:Return ", Template(Kind.FRACTION, [[*"sin(x)"], [*"2"]]), *":EndFunc"]
    kinds = {i.text: i.kind for i in ml.layout(row).items if isinstance(i, ml.Glyphs) and i.kind}
    assert kinds["sin"] == "function"


def test_with_no_calculator_dialect_a_program_is_plain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cauchy alone: typing `func` on its 2D entry line draws the line, with no colours. Nothing
    is kept, so they come once a dialect is registered."""
    program_text._word_kinds.cache_clear()
    program_text._coloured.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(dialect, "_default", [])
        assert coloured("x+func") == (("x+func", "plain"),)
        assert coloured("") == ()
        assert ml.layout(list("func(x)")).items
    assert ("func", "definition") in coloured("x+func")
