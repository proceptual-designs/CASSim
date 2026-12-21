"""Doc > Autoformat (Simon, 2026-12-20): a program's layout tidied, what it does unchanged, and
a short summary of what changed for the student."""

import pytest

from cassim.devices.pseudocode import examples
from cassim.runtime.pseudocode import pseudocode_to_python
from cassim.runtime.pseudocode.autoformat import (
    FormatError,
    Formatted,
    format_pseudocode,
    format_python,
)

MESSY = """

terms<-10
// a and b
a ← 0
b←1


FOR i FROM 1 TO terms
    c ← a+ b   // sum
      a ← b
  // the next pair
    b ← c*2 ^ 2
END FOR
if a>=3 then
print "big",a
  // a comment before else stays in its block
else
   print -a , f( 2 ) , x[ 1 ]
end if
"""

TIDY = """terms ← 10
// a and b
a ← 0
b ← 1

for i from 1 to terms
  c ← a + b   // sum
  a ← b
  // the next pair
  b ← c * 2^2
end for
if a ≥ 3 then
  print "big", a
  // a comment before else stays in its block
else
  print -a, f(2), x[1]
end if
"""


def test_a_messy_program_is_indented_and_spaced() -> None:
    result = format_pseudocode(MESSY)
    assert result.text == TIDY
    assert result.summary() == (
        "Indented 5 lines · spacing fixed on 7 lines · 2 spellings written as symbols · "
        "5 keywords in lower case · 3 extra blank lines taken out."
    )


def test_the_indent_width_is_a_setting() -> None:
    """Simon, 2026-12-20: 2 spaces by default; 4 for those who like it."""
    result = format_pseudocode("for i from 1 to 3\nprint i\nend for\n", indent=4)
    assert result.text == "for i from 1 to 3\n    print i\nend for\n"


@pytest.mark.parametrize(
    ("source", "tidy"),
    [
        ("while x<3 do\nx<-x+1\nendwhile\n", "while x < 3 do\n  x ← x + 1\nendwhile\n"),
        ("for i from 1 to 2\nprint i\nnext i\n", "for i from 1 to 2\n  print i\nnext i\n"),
        ("repeat\nx ← x - 1\nuntil x≤0\n", "repeat\n  x ← x - 1\nuntil x ≤ 0\n"),
        (
            "define f(x)\nif x>0 then\nreturn x\nelse if x=0 then\nreturn 1\nend if\nend\n",
            "define f(x)\n  if x > 0 then\n    return x\n  else if x = 0 then\n    return 1\n"
            "  end if\nend\n",
        ),
        ("repeat 3 times\nprint 1\nend repeat\n", "repeat 3 times\n  print 1\nend repeat\n"),
    ],
)
def test_every_kind_of_block_is_indented(source: str, tidy: str) -> None:
    assert format_pseudocode(source).text == tidy


def test_what_the_spacing_means_is_kept() -> None:
    """`a [i]` (a list after a name) and `a[i]` (an index) differ, and `2x` is a product."""
    result = format_pseudocode("a ← [1, 2]\nprint a[1], 2x\n")
    assert result.text == "a ← [1, 2]\nprint a[1], 2x\n"
    assert result.summary() == "Already tidy: nothing to change."


@pytest.mark.parametrize(
    "name",
    [name for name in dir(examples) if name.isupper() and "\n" in str(getattr(examples, name))],
)
def test_the_examples_are_already_tidy_in_both_languages(name: str) -> None:
    source = getattr(examples, name)
    assert format_pseudocode(source).text == source
    python = pseudocode_to_python(source)
    assert format_python(python, 4).text == python


def test_a_program_with_an_error_is_left_alone() -> None:
    with pytest.raises(FormatError, match="without errors"):
        format_pseudocode("for i from 1 to\n")
    with pytest.raises(FormatError, match="without errors"):
        format_python("def f(:\n")


def test_a_name_that_looks_like_a_keyword_keeps_its_case() -> None:
    """Lower case would make `Next` the keyword `next`, so the program would change."""
    result = format_pseudocode("Next ← 3\nprint Next\n")
    assert result.text == "Next ← 3\nprint Next\n"


def test_python_is_indented_and_spaced_as_pep_8_has_it() -> None:
    source = (
        "def f(x ,y=1):\n"
        "  if x>=y :   # check\n"
        "        return x ** 2+ -y\n"
        "  print( f'{x}' , y )\n"
        "x=[1,2 , 3]\n"
        "print(f(x[0],y = 2)) # done\n"
    )
    result = format_python(source, 4)
    assert result.text == (
        "def f(x, y=1):\n"
        "    if x >= y:   # check\n"
        "        return x ** 2 + -y\n"
        "    print(f'{x}', y)\n"
        "x = [1, 2, 3]\n"
        "print(f(x[0], y=2))  # done\n"
    )
    assert result.summary() == "Indented 2 lines · spacing fixed on 6 lines."
    assert format_python(result.text, 2).text.splitlines()[1] == "  if x >= y:   # check"


def test_python_keeps_two_blank_lines_and_brackets_over_lines() -> None:
    source = "x = [\n  1,\n  2]\n\n\n\ndef f():\n    return x\n"
    result = format_python(source, 4)
    assert result.text == "x = [\n  1,\n  2]\n\n\ndef f():\n    return x\n"
    assert result.blanks == 1


def test_the_summary_counts_in_words() -> None:
    assert Formatted("", indented=1).summary() == "Indented 1 line."
    assert Formatted("", spaced=2, blanks=1).summary() == (
        "Spacing fixed on 2 lines · 1 extra blank line taken out."
    )


def test_a_superscript_and_a_root_keep_their_operands_close() -> None:
    """Review, 2026-12-21: 2ˣ and 2√4 are tidy as typed."""
    assert format_pseudocode("x ← 2ˣ\nprint 2√4").summary() == "Already tidy: nothing to change."


def test_a_docstring_over_several_lines_is_kept_as_typed_when_the_indent_changes() -> None:
    source = 'def f(x):\n    """line one\n    line two\n    """\n    return x\n'
    assert format_python(source, 2).text == (
        'def f(x):\n  """line one\n    line two\n    """\n  return x\n'
    )
