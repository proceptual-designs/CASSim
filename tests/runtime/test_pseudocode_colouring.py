"""Syntax colouring for the code editor (Simon, 2026-12-19): pseudocode read by CASSim's own
lexer and syntax file, Python by Python's tokenizer, and the two coloured alike, so a program
and its translation look the same."""

import pytest

from cassim.devices.pseudocode import examples
from cassim.runtime.pseudocode.colouring import KINDS, Line, colour
from cassim.runtime.pseudocode.from_python import python_to_pseudocode
from cassim.runtime.pseudocode.syntax import PRESETS
from cassim.runtime.pseudocode.to_python import pseudocode_to_python

EXAMPLES = {
    name: getattr(examples, name)
    for name in (
        "EXAMPLE", "BISECTION", "GCD_LCM", "PRIME_SIEVE", "DICE_MAX_STATS", "D4_SAMPLE_SPACE",
        "LEFT_RIEMANN", "POLYNOMIAL_NEWTON",
    )
}  # fmt: skip


def kinds(lines: list[Line], kind: str) -> list[str]:
    return [text.strip() for line in lines for text, found in line if found == kind]


def test_the_runs_are_the_source_itself() -> None:
    source = 'x <- 3\nif x > 2 then\n  print "big"  // a note\nend if\n\ns <- "half'
    for language in ("pseudocode", "python"):
        lines = colour(source, language)
        assert "\n".join("".join(text for text, _ in line) for line in lines) == source
        assert all(kind in KINDS for line in lines for _, kind in line)


def test_pseudocode_words_are_coloured_as_the_syntax_reads_them() -> None:
    lines = colour(
        "define square(n)\n  return n ^ 2  // the square\nend define\n"
        'if x ≥ 2 then\n  print "big", square(x), π\nelse if true then\n  append 1 to xs\nend if',
        "pseudocode",
    )
    assert kinds(lines, "keyword") == [
        "define", "return", "end", "define", "if", "then", "print", "else", "if", "true",
        "then", "append", "to", "end", "if",
    ]  # fmt: skip
    assert kinds(lines, "function") == ["square", "square"]
    assert kinds(lines, "comment") == ["// the square"]
    assert kinds(lines, "string") == ['"big"']
    assert kinds(lines, "number") == ["2", "2", "π", "1"]


def test_python_words_that_translate_to_keywords_are_keywords() -> None:
    lines = colour(
        "def square(n):\n    return n ** 2  # the square\nxs.append(3)\nprint(len(xs))",
        "python",
    )
    assert kinds(lines, "keyword") == ["def", "return", "append", "print"]
    assert kinds(lines, "function") == ["square", "len"]
    assert kinds(lines, "comment") == ["# the square"]


@pytest.mark.parametrize("language", ["pseudocode", "python"])
def test_a_string_being_typed_stays_a_string_and_the_rest_is_coloured(language: str) -> None:
    assign = "<-" if language == "pseudocode" else "="
    lines = colour(f'x {assign} 1\ns {assign} "half\ny {assign} 2', language)
    assert kinds(lines, "string") == ['"half']
    assert kinds(lines, "number") == ["1", "2"]


def test_a_spelling_a_syntax_refuses_is_left_plain() -> None:
    """The strict syntax refuses `#` comments: the editor does not show one as a comment."""
    strict = PRESETS["strict"]
    if strict.comments.get("#") != "no":
        pytest.skip("the strict syntax accepts # comments")
    lines = colour("x ← 1 # not a comment here", "pseudocode", strict)
    assert kinds(lines, "comment") == []


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_an_example_and_its_translation_are_coloured_alike(name: str) -> None:
    """What is coloured in each example is coloured the same in its Python translation: its
    strings, its comments (the translation adds a heading) and the words translation pairs up.
    Numbers are not compared: `for i from 1 to 4` becomes `range(1, 5)`."""
    source = EXAMPLES[name]
    python = pseudocode_to_python(source)
    pseudo, translated = colour(source, "pseudocode"), colour(python, "python")

    def texts(strings: list[str]) -> list[str]:  # Python may quote with ' where we wrote "
        return sorted(text[1:-1] for text in strings)

    # A comment just above a function is its docstring in Python.
    strings = kinds(translated, "string")
    docstrings = [text[3:-3].strip() for text in strings if text.startswith('"""')]
    assert texts(kinds(pseudo, "string")) == texts([s for s in strings if s[:3] != '"""'])
    said = [comment[2:].strip() for comment in kinds(pseudo, "comment")]
    python_said = [comment[1:].strip() for comment in kinds(translated, "comment")][1:]
    assert sorted(said) == sorted(python_said + docstrings)
    for word in ("print", "input", "append", "return"):
        assert kinds(pseudo, "keyword").count(word) == kinds(translated, "keyword").count(word)
    back = colour(python_to_pseudocode(python), "pseudocode")
    assert sorted(kinds(back, "string")) == sorted(kinds(pseudo, "string"))
