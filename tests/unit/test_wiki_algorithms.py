"""The Algorithms help page: its sample tables match the app, and its starters parse."""

import re

from tools import wiki_algorithms

from cassim.runtime.pseudocode import parse

TEXT = wiki_algorithms.PAGE.read_text(encoding="utf-8")


def test_sample_tables_are_the_app_examples_and_their_translation() -> None:
    """Rerun `uv run python -m tools.wiki_algorithms` when an example or Translate changes."""
    assert wiki_algorithms.BLOCK.findall(TEXT), "the page has no sample tables"
    assert wiki_algorithms.PYTHON_BLOCK.findall(TEXT), "the page has no translation exercises"
    assert wiki_algorithms.refresh(TEXT) == TEXT


def test_every_sample_table_lines_each_statement_up_with_its_python() -> None:
    rows = wiki_algorithms.aligned_rows(
        "define f(x)\n  return x\nend\n\nfor i from 1 to 3\n  print f(i)\nend for"
    )
    assert rows == [
        ("define f(x)", "def f(x):"),
        ("  return x", "    return x"),
        ("end", ""),
        ("", ""),
        ("for i from 1 to 3", "for i in range(1, 4):"),
        ("  print f(i)", "    print(f(i))"),
        ("end for", ""),
    ]


def test_every_starter_parses_once_its_gaps_are_filled() -> None:
    starters = re.findall(r"```text\n(.*?)```", TEXT, re.DOTALL)
    assert len(starters) >= 8
    for starter in starters:
        parse(starter.replace("???", "0"))


def test_the_page_is_in_the_sidebar() -> None:
    sidebar = (wiki_algorithms.PAGE.parent / "_Sidebar.md").read_text(encoding="utf-8")
    assert "[[Pseudocode algorithms]]" in sidebar
