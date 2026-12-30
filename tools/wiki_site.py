"""Build the help site (the wiki) from `docs/wiki/*.md` into static HTML.

    python -m tools.wiki_site [--dist DIR]

`docs/wiki/` is the source of truth. Each page becomes `<name>.html` (`Home.md` becomes
`index.html`), `_Sidebar.md` becomes the navigation on every page, and `[[Page name]]` or
`[[text|Page name]]` links to `Page-name.html`. A link to a page that does not exist stops the
build. Every page carries the CASSim icon (the app's own favicon and touch icons), a header
that links back to the app, its headings as anchors, and links to the pages before and after it
in the sidebar's order. A renamed page leaves a small page at its old address that sends the
browser on to the new one (`RENAMED`), so old links and bookmarks still work. The colours
follow the app's Dark theme, with a light version for a browser set to light. The site is
deployed to its own Cloudflare Worker, and the app's Help link points at it
(`cassim.app.about.WIKI_URL`).
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path
from types import ModuleType

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent.parent


def _load_sites() -> ModuleType:
    """`cassim.sites`, read from its file: the help pages' job installs only the dev tools, not
    CASSim, and the table has no imports of its own."""
    spec = importlib.util.spec_from_file_location(
        "cassim_sites", ROOT / "src" / "cassim" / "sites.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


sites = _load_sites()
SOURCE = ROOT / "docs" / "wiki"
DEFAULT_DIST = ROOT / "build" / "wiki"
SIDEBAR = "_Sidebar"
WIKI_LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
ASSETS = ROOT / "src" / "cassim" / "app" / "assets"
# The app's icons, copied beside the pages: published name -> source
ICONS = {
    "favicon.png": ASSETS / "favicon.png",
    "favicon.ico": ASSETS / "icons" / "cassim.ico",
    "icon-192.png": ASSETS / "icons" / "icon-192.png",
    "apple-touch-icon.png": ASSETS / "icons" / "apple-touch-icon-192.png",
}
APP_URL = sites.STABLE.url  # `cassim.app.about.STABLE_URL`
CONTACT_EMAIL = sites.CONTACT_EMAIL  # `cassim.app.about.CONTACT_EMAIL`
# Pages that have moved: old file -> new file, each given a page that redirects
RENAMED = {
    "Nspire.html": "Noether.html",  # decision 0048: the apps have their own names
    "ClassPad.html": "Cauchy.html",
}
REDIRECT = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved · CASSim help</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{target}">
<script>location.replace("{target}" + location.hash)</script>
<meta http-equiv="refresh" content="0; url={target}">
</head>
<body>
<p>This page has moved to <a href="{target}">{target}</a>.</p>
</body>
</html>
"""
HEADING = re.compile(r"<h([234])>(.*?)</h\1>", re.S)
TAG = re.compile(r"<[^>]+>")

CSS = """
:root {
  color-scheme: dark;
  --bg: #14161a; --surface: #1b1e23; --raised: #23272e; --fg: #e8ebef; --muted: #9aa4b0;
  --accent: #a6d2ff; --accent-strong: #2462a1; --line: #2f343c; --code: #23272e;
  --header: #1d2a38; --kbd: #2b2f36; --kbd-edge: #0d0f12;
  --radius: 10px; --shadow: 0 1px 2px rgb(0 0 0 / 30%);
}
@media (prefers-color-scheme: light) {
  :root {
    color-scheme: light;
    --bg: #f6f7f9; --surface: #ffffff; --raised: #eef1f5; --fg: #1b1f24; --muted: #5b6573;
    --accent: #1f5c99; --accent-strong: #2462a1; --line: #dde2e8; --code: #eef1f5;
    --header: #2f4a63; --kbd: #ffffff; --kbd-edge: #c3cad3;
    --shadow: 0 1px 2px rgb(16 24 40 / 8%);
  }
}
* { box-sizing: border-box; }
html { scroll-padding-top: 76px; }
body {
  margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.65 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  -webkit-text-size-adjust: 100%;
}
a { color: var(--accent); text-underline-offset: 2px; }
a:hover { text-decoration-thickness: 2px; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }
.skip { position: absolute; left: -999px; top: 8px; }
.skip:focus { left: 8px; z-index: 10; background: var(--surface); padding: 6px 10px; }

header.top {
  position: sticky; top: 0; z-index: 5; background: var(--header); color: #fff;
  box-shadow: 0 1px 0 rgb(0 0 0 / 25%);
}
header.top .bar {
  max-width: 1160px; margin: 0 auto; padding: 10px 20px;
  display: flex; align-items: center; gap: 12px;
}
header.top .brand {
  display: flex; align-items: center; gap: 10px; color: #fff; text-decoration: none;
  font-weight: 600; font-size: 18px; letter-spacing: 0.01em;
}
header.top .brand img { width: 32px; height: 32px; border-radius: 7px; }
header.top .brand span { opacity: 0.75; font-weight: 400; }
header.top .open {
  margin-left: auto; color: #fff; text-decoration: none; font-size: 14px; font-weight: 600;
  padding: 7px 14px; border-radius: 999px; background: var(--accent-strong);
  border: 1px solid rgb(255 255 255 / 25%);
}
header.top .open:hover { filter: brightness(1.12); }

.wrap {
  max-width: 1160px; margin: 0 auto; padding: 28px 20px 48px;
  display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 36px;
}
nav.side { position: sticky; top: 76px; align-self: start; max-height: calc(100vh - 96px);
  overflow-y: auto; font-size: 15px; padding-right: 4px; }
nav.side p { margin: 18px 0 6px; font-size: 12px; text-transform: uppercase;
  letter-spacing: 0.08em; color: var(--muted); }
nav.side p:first-child { margin-top: 0; }
nav.side p strong { font-weight: 600; }
nav.side ul { list-style: none; padding: 0; margin: 0; }
nav.side li a {
  display: block; padding: 5px 10px; border-radius: 8px; color: var(--fg);
  text-decoration: none;
}
nav.side li a:hover { background: var(--raised); }
nav.side li a[aria-current] {
  background: var(--raised); color: var(--accent); font-weight: 600;
  box-shadow: inset 3px 0 0 var(--accent);
}

main {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow); padding: 32px 40px 36px; min-width: 0;
}
main > :first-child { margin-top: 0; }
h1, h2, h3 { line-height: 1.25; font-weight: 650; }
h1 { font-size: 2rem; margin: 0 0 0.6em; letter-spacing: -0.01em; }
h2 { font-size: 1.35rem; margin: 1.8em 0 0.6em;
  border-top: 1px solid var(--line); padding-top: 1.1em; }
h1 + h2, h1 + p + h2 { border-top: 0; padding-top: 0; }
h3 { font-size: 1.1rem; margin: 1.5em 0 0.5em; }
h2 .anchor, h3 .anchor, h4 .anchor { margin-left: 8px; color: var(--muted); text-decoration: none;
  opacity: 0; font-weight: 400; }
h2:hover .anchor, h3:hover .anchor, h4:hover .anchor, .anchor:focus { opacity: 1; }
p, ul, ol { margin: 0 0 1em; }
li { margin: 0.25em 0; }
li > ul, li > ol { margin: 0.25em 0 0; }
hr { border: 0; border-top: 1px solid var(--line); margin: 2em 0; }
img { max-width: 100%; height: auto; }

code {
  font: 0.9em/1.4 ui-monospace, "Cascadia Mono", "SF Mono", Menlo, Consolas, monospace;
  background: var(--code); padding: 2px 6px; border-radius: 6px;
}
pre { background: var(--code); padding: 14px 16px; overflow-x: auto; border-radius: 8px;
  border: 1px solid var(--line); }
pre code { padding: 0; background: none; }

table { border-collapse: separate; border-spacing: 0; width: 100%; margin: 0 0 1.2em;
  display: block; overflow-x: auto; border: 1px solid var(--line); border-radius: 8px; }
th, td { padding: 8px 12px; text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--line); }
tr:last-child td { border-bottom: 0; }
th { background: var(--raised); font-weight: 600; font-size: 0.92em; white-space: nowrap; }
tbody tr:hover td { background: color-mix(in srgb, var(--raised) 50%, transparent); }

td code { white-space: pre; }  /* the indents in a pseudocode | Python table */
/* A pseudocode | Python table fits the page: 55:45, long lines (mostly comments) wrap. */
table.code-pair { display: table; table-layout: fixed; }
table.code-pair th:first-child { width: 55%; }
table.code-pair th { white-space: normal; }
table.code-pair td code { white-space: pre-wrap; overflow-wrap: anywhere; }

blockquote {
  margin: 0 0 1.2em; padding: 10px 16px; border-left: 4px solid var(--accent);
  background: var(--raised); border-radius: 0 8px 8px 0; color: var(--fg);
}
blockquote > :last-child { margin-bottom: 0; }

.pager { display: flex; gap: 12px; margin-top: 36px; padding-top: 20px;
  border-top: 1px solid var(--line); }
.pager a { flex: 1; display: block; padding: 10px 14px; border: 1px solid var(--line);
  border-radius: 8px; text-decoration: none; color: var(--fg); }
.pager a:hover { border-color: var(--accent); }
.pager small { display: block; color: var(--muted); font-size: 12px; }
.pager .next { text-align: right; }
.pager span { flex: 1; }

footer.bottom { max-width: 1160px; margin: 0 auto; padding: 0 20px 32px;
  color: var(--muted); font-size: 13px; }

@media (max-width: 820px) {
  .wrap { grid-template-columns: 1fr; gap: 16px; padding: 16px 12px 32px; }
  nav.side { position: static; max-height: none; overflow: visible; order: 2; }
  nav.side::before { content: "All help pages"; display: block; font-weight: 600;
    margin: 4px 0 4px; }
  nav.side li a[aria-current] { box-shadow: none; border-color: var(--accent); }
  nav.side ul { display: flex; flex-wrap: wrap; gap: 4px; }
  nav.side li { margin: 0; }
  nav.side li a { padding: 4px 10px; border: 1px solid var(--line); border-radius: 999px;
    font-size: 14px; }
  nav.side p { margin: 12px 0 6px; }
  main { padding: 22px 18px; }
  h1 { font-size: 1.65rem; }
  header.top .brand span { display: none; }
}
"""

PAGE = """<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · CASSim help</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="#1d2a38">
<link rel="icon" href="favicon.ico" sizes="any">
<link rel="icon" href="favicon.png" type="image/png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="stylesheet" href="style.css">
</head>
<body>
<a class="skip" href="#content">Skip to the page</a>
<header class="top"><div class="bar">
<a class="brand" href="index.html">
<img src="icon-192.png" alt="" width="32" height="32">CASSim <span>help</span></a>
<a class="open" href="{app}">Open CASSim</a>
</div></header>
<div class="wrap">
<nav class="side" aria-label="Help pages">{nav}</nav>
<main id="content">{body}{pager}</main>
</div>
<footer class="bottom">CASSim help ·
<a href="Reporting-a-problem.html">Report a problem</a> ·
<a href="mailto:{email}">{email}</a></footer>
</body>
</html>
"""


COMMENT = re.compile(r"<!--.*?-->\n?", re.DOTALL)


CODE_PAIR = "<table>\n<thead>\n<tr>\n<th>Pseudocode</th>\n<th>Python</th>\n"


def mark_code_pairs(body: str) -> str:
    """Give each pseudocode | Python table the class that sizes it to the page."""
    return body.replace(CODE_PAIR, CODE_PAIR.replace("<table>", '<table class="code-pair">', 1))


def file_name(page: str) -> str:
    """The HTML file for a page name or file stem: `Getting started` -> `Getting-started.html`."""
    stem = page.strip().replace(" ", "-")
    return "index.html" if stem == "Home" else f"{stem}.html"


def link_wiki_pages(text: str, known: set[str]) -> str:
    """Turn `[[Page]]` and `[[text|Page]]` into Markdown links; unknown pages raise ValueError."""

    def replace(match: re.Match[str]) -> str:
        first, second = match.group(1).strip(), match.group(2)
        label, target = (first, second.strip()) if second else (first, first)
        name = file_name(target)
        if name not in known:
            raise ValueError(f"[[{target}]] links to a page that does not exist")
        return f"[{label}]({name})"

    return WIKI_LINK.sub(replace, text)


def title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def description_of(text: str) -> str:
    """The page's first paragraph as plain text, for search results and link previews."""
    for block in re.split(r"\n\s*\n", text):
        line = " ".join(block.split())
        if line and not line.startswith(("#", "|", "-", "*", ">", "```", "<")):
            plain = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", r"\1", line)
            plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", plain)
            plain = re.sub(r"[`*_]", "", plain)
            return plain if len(plain) <= 160 else plain[:157].rsplit(" ", 1)[0] + "…"
    return "Help for CASSim, the calculator simulator."


def slug(text: str) -> str:
    plain = html.unescape(TAG.sub("", text)).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "section"


def anchor_headings(body: str) -> str:
    """Give each heading below the title an id and a link to itself, to be linked to."""
    used: dict[str, int] = {}

    def replace(match: re.Match[str]) -> str:
        level, inner = match.group(1), match.group(2)
        base = slug(inner)
        used[base] = used.get(base, 0) + 1
        ident = base if used[base] == 1 else f"{base}-{used[base]}"
        return (
            f'<h{level} id="{ident}">{inner}'
            f'<a class="anchor" href="#{ident}" aria-label="Link to this section">#</a>'
            f"</h{level}>"
        )

    return HEADING.sub(replace, body)


def sidebar_order(nav_md: str, known: set[str]) -> list[str]:
    """The pages in the sidebar's order, each once, then any it leaves out."""
    order: list[str] = []
    for href in re.findall(r"\]\(([^)]+\.html)\)", nav_md):
        if href in known and href not in order:
            order.append(href)
    return order + sorted(known - set(order))


def pager(name: str, order: list[str], titles: dict[str, str]) -> str:
    """Links to the previous and next pages in the sidebar's order."""
    at = order.index(name)
    parts = ['<nav class="pager" aria-label="Previous and next pages">']
    if at > 0:
        before = order[at - 1]
        parts.append(
            f'<a class="prev" href="{before}"><small>Previous</small>'
            f"{html.escape(titles[before])}</a>"
        )
    else:
        parts.append("<span></span>")
    if at + 1 < len(order):
        after = order[at + 1]
        parts.append(
            f'<a class="next" href="{after}"><small>Next</small>{html.escape(titles[after])}</a>'
        )
    parts.append("</nav>")
    return "".join(parts)


def write_redirects(dist: Path, known: set[str], renamed: dict[str, str]) -> list[Path]:
    """A page at each old address that sends the browser to the page's new one. A redirect to
    a page that does not exist, or from one that still does, stops the build."""
    written = []
    for old, new in renamed.items():
        if new not in known:
            raise ValueError(f"{old} redirects to {new}, a page that does not exist")
        if old in known:
            raise ValueError(f"{old} is still a page, so it cannot redirect to {new}")
        out = dist / old
        out.write_text(REDIRECT.format(target=new), encoding="utf-8", newline="\n")
        written.append(out)
    return written


def build(
    dist: Path = DEFAULT_DIST, source: Path = SOURCE, renamed: dict[str, str] | None = None
) -> list[Path]:
    """Write the site into `dist` (replaced) and return the pages written (not the redirects
    for renamed pages, `RENAMED` unless `renamed` is given)."""
    pages = sorted(p for p in source.glob("*.md") if not p.stem.startswith("_"))
    known = {file_name(p.stem) for p in pages}
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    sidebar = source / f"{SIDEBAR}.md"
    nav_md = link_wiki_pages(sidebar.read_text(encoding="utf-8"), known) if sidebar.exists() else ""
    # HTML is off, so a comment (a generator's marker) is dropped rather than shown.
    texts = {file_name(p.stem): COMMENT.sub("", p.read_text(encoding="utf-8")) for p in pages}
    titles = {
        name: title_of(text, page.stem.replace("-", " "))
        for (name, text), page in zip(texts.items(), pages, strict=True)
    }
    order = sidebar_order(nav_md, known)

    dist = dist.resolve()
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True)
    (dist / "style.css").write_text(CSS.lstrip(), encoding="utf-8", newline="\n")
    for published, icon in ICONS.items():
        shutil.copyfile(icon, dist / published)
    # JSON Schemas the pages describe, served beside them (the tutorial file's, decision 0050)
    for schema in sorted(source.glob("*.schema.json")):
        shutil.copyfile(schema, dist / schema.name)
    written = []
    for name, text in texts.items():
        nav = md.render(nav_md).replace(f'href="{name}"', f'href="{name}" aria-current="page"')
        out = dist / name
        out.write_text(
            PAGE.format(
                title=html.escape(titles[name]),
                description=html.escape(description_of(text)),
                app=APP_URL,
                email=CONTACT_EMAIL,
                nav=nav,
                body=anchor_headings(mark_code_pairs(md.render(link_wiki_pages(text, known)))),
                pager=pager(name, order, titles),
            ),
            encoding="utf-8",
            newline="\n",
        )
        written.append(out)
    write_redirects(dist, known, RENAMED if renamed is None else renamed)
    # The help site's Worker (`cassim.sites.HELP`), deployed with `wrangler deploy --config`
    config = json.dumps(sites.worker_config(sites.HELP), indent=2) + "\n"
    (dist / sites.CONFIG).write_text(config, encoding="utf-8", newline="\n")
    (dist / ".assetsignore").write_text(sites.ASSETS_IGNORE, encoding="utf-8", newline="\n")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=DEFAULT_DIST)
    args = parser.parse_args()
    written = build(args.dist)
    print(f"built {args.dist.resolve()} : {len(written)} pages")


if __name__ == "__main__":
    main()
