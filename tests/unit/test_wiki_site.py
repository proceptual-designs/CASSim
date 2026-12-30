"""The help site built from `docs/wiki/` (tools/wiki_site.py)."""

import json
import re
from pathlib import Path

import pytest
from tools import wiki_site

from cassim.app import about


def test_every_wiki_page_builds_and_every_link_resolves(tmp_path: Path) -> None:
    written = wiki_site.build(tmp_path / "wiki")
    names = {p.name for p in written}
    sources = [p for p in wiki_site.SOURCE.glob("*.md") if not p.stem.startswith("_")]
    assert len(written) == len(sources)
    assert "index.html" in names
    assert (tmp_path / "wiki" / "style.css").exists()
    for page in written:
        text = page.read_text(encoding="utf-8")
        assert "[[" not in text
        for href in re.findall(r'href="([^"]+)"', text):
            if not href.startswith(("http:", "https:", "mailto:", "#")):
                assert (tmp_path / "wiki" / href).exists(), f"{page.name}: {href}"


def test_the_current_page_is_marked_in_the_navigation(tmp_path: Path) -> None:
    wiki_site.build(tmp_path)
    text = (tmp_path / "Getting-started.html").read_text(encoding="utf-8")
    assert 'href="Getting-started.html" aria-current="page"' in text
    assert "<title>Getting started · CASSim help</title>" in text


def test_wiki_links_with_and_without_a_label() -> None:
    known = {"index.html", "The-two-views.html"}
    assert wiki_site.link_wiki_pages("[[Home]]", known) == "[Home](index.html)"
    assert (
        wiki_site.link_wiki_pages("[[views|The two views]]", known) == "[views](The-two-views.html)"
    )


def test_a_link_to_a_missing_page_stops_the_build() -> None:
    with pytest.raises(ValueError, match="Nowhere"):
        wiki_site.link_wiki_pages("see [[Nowhere]]", {"index.html"})


def test_every_page_carries_the_cassim_icon_and_links_back_to_the_app(tmp_path: Path) -> None:
    wiki_site.build(tmp_path)
    for icon in wiki_site.ICONS:
        assert (tmp_path / icon).stat().st_size > 0
    text = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" href="favicon.ico"' in text
    assert '<link rel="apple-touch-icon" href="apple-touch-icon.png">' in text
    assert f'href="{about.STABLE_URL}"' in text  # Open CASSim
    assert wiki_site.APP_URL == about.STABLE_URL
    assert f'<a href="mailto:{about.CONTACT_EMAIL}">{about.CONTACT_EMAIL}</a></footer>' in text
    assert wiki_site.CONTACT_EMAIL == about.CONTACT_EMAIL
    reporting = (wiki_site.SOURCE / "Reporting-a-problem.md").read_text(encoding="utf-8")
    assert reporting.count(about.CONTACT_EMAIL) == 2  # how to report, and security problems
    assert '<meta name="description" content="' in text


def test_headings_are_anchors_and_pages_link_to_their_neighbours(tmp_path: Path) -> None:
    body = wiki_site.anchor_headings(
        "<h2>Keys &amp; menus</h2><h3>A <code>b</code></h3><h2>Keys &amp; menus</h2>"
    )
    assert '<h2 id="keys-menus">' in body
    assert '<h3 id="a-b">' in body
    assert '<h2 id="keys-menus-2">' in body
    wiki_site.build(tmp_path)
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'class="next" href="Getting-started.html"' in home  # the sidebar's order
    assert 'class="prev"' not in home


def test_what_a_failed_translation_links_to_is_there(tmp_path: Path) -> None:
    """FR-XLT-003: the message in each app opens the section on what can be translated."""
    wiki_site.build(tmp_path)
    source = Path(__file__).parents[2] / "src" / "cassim"
    files = (
        "devices/nspire/ui/app.py",
        "devices/classpad/ui/program_view.py",
        "devices/pseudocode/ui/app.py",
    )
    for name in files:
        text = (source / name).read_text(encoding="utf-8")
        found = re.search(r"cannot_translate\(.*?\"([\w.{}]+)#([\w-]+)\"", text, re.S)
        assert found is not None, name
        page = found[1].replace("{HELP_PAGE}", "Pseudocode.html")
        assert f'id="{found[2]}"' in (tmp_path / page).read_text(encoding="utf-8"), name
    assert (tmp_path / "Reporting-a-problem.html").exists()


def test_a_description_is_the_first_paragraph_in_plain_text() -> None:
    text = "# Title\n\nSee [[the views|The two views]] and `ctrl+T` for **more**.\n\n## Next"
    assert wiki_site.description_of(text) == "See the views and ctrl+T for more."


def test_pseudocode_python_tables_fit_the_page(tmp_path: Path) -> None:
    """The Algorithms page's tables split 55:45 and wrap long lines, with no sideways scroll."""
    wiki_site.build(tmp_path)
    page = (tmp_path / "Pseudocode-algorithms.html").read_text(encoding="utf-8")
    assert page.count('<table class="code-pair">') >= 9
    assert "table.code-pair th:first-child { width: 55%; }" in (tmp_path / "style.css").read_text(
        encoding="utf-8"
    )


def test_a_renamed_page_redirects_from_its_old_address(tmp_path: Path) -> None:
    """Decision 0048: the Nspire and ClassPad pages are now Noether and Cauchy; a link or
    bookmark to the old page is sent on to the new one."""
    wiki_site.build(tmp_path)
    for old, new in (("Nspire.html", "Noether.html"), ("ClassPad.html", "Cauchy.html")):
        text = (tmp_path / old).read_text(encoding="utf-8")
        assert f'<meta http-equiv="refresh" content="0; url={new}">' in text
        assert f'<a href="{new}">' in text
        assert f'location.replace("{new}" + location.hash)' in text  # keeps #section
        assert (tmp_path / new).exists()


def test_a_redirect_to_a_missing_page_or_from_a_live_one_stops_the_build(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        wiki_site.write_redirects(tmp_path, {"index.html"}, {"Old.html": "New.html"})
    with pytest.raises(ValueError, match="still a page"):
        wiki_site.write_redirects(tmp_path, {"Old.html", "New.html"}, {"Old.html": "New.html"})


def test_the_tutorial_schema_is_published_with_the_pages(tmp_path: Path) -> None:
    """FR-TUT-010: the tutorial file's JSON Schema is served by the help site, at the
    address its `$id` gives, and the Writing tutorials page links to it."""
    wiki_site.build(tmp_path)
    schema = json.loads((tmp_path / "cassim-tutorial.schema.json").read_text(encoding="utf-8"))
    assert schema["$id"] == f"{wiki_site.sites.HELP.url.rstrip('/')}/cassim-tutorial.schema.json"
    page = (tmp_path / "Writing-tutorials.html").read_text(encoding="utf-8")
    assert 'href="cassim-tutorial.schema.json"' in page
