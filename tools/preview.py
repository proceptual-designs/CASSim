"""Upload a preview of the working copy for checking on a phone, tablet or Chromebook.

    uv run --group web python -m tools.preview [--alias NAME] [--no-build]

Builds the testing site (as beta.cassim.app has it) from this worktree and uploads it as a
preview version of the beta Worker (`wrangler versions upload --preview-alias`, decision 0043).
It is not deployed: beta.cassim.app does not change. The preview is served at
`https://<alias>-cassim-beta.<account>.workers.dev/`, which wrangler prints; the alias defaults
to the branch's name. A preview is its own address, so its saved documents and install are
separate from every other site's.

Needs a Cloudflare login on this machine, once: `npx wrangler login` (or CLOUDFLARE_API_TOKEN
and CLOUDFLARE_ACCOUNT_ID in the environment). Uses no GitHub Actions minutes.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path

from tools import publish

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "build" / "preview"
# The same wrangler the Deploy workflow pins (`.github/workflows/deploy.yml`, WRANGLER)
WRANGLER = ("npx", "--yes", "wrangler@4.160.1")
ALIAS_LENGTH = 30  # the alias and the Worker's name share one DNS label of at most 63


def alias_for(branch: str) -> str:
    """A preview alias from a branch name: lowercase letters, digits and hyphens, starting with
    a letter (`feat/classpad-0.3` gives `feat-classpad-0-3`)."""
    alias = re.sub(r"[^a-z0-9]+", "-", branch.lower()).strip("-")[:ALIAS_LENGTH].strip("-")
    if not alias or not alias[0].isalpha():
        alias = f"b-{alias}".rstrip("-")
    return alias


def current_branch() -> str:
    done = subprocess.run(
        ("git", "rev-parse", "--abbrev-ref", "HEAD"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def upload_command(dist: Path, alias: str, message: str) -> list[str]:
    config = str(dist / "wrangler.json")
    return [*WRANGLER, "versions", "upload", "--config", config, "--preview-alias", alias,
            "--message", message]  # fmt: skip


def main() -> None:
    from cassim import sites

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alias", help="the preview's name (default: from the branch)")
    parser.add_argument("--no-build", action="store_true", help="upload the last build again")
    args = parser.parse_args()
    publish.utf8_output()
    if not args.no_build and importlib.util.find_spec("flet") is None:
        raise SystemExit(
            "Flet is not installed here: run `uv run --group web python -m tools.preview`"
        )
    branch = current_branch()
    alias = alias_for(args.alias or branch)
    if not args.no_build:
        publish.build_site(sites.BETA, DIST)
    env = {**os.environ, "WRANGLER_SEND_METRICS": "false"}
    command = upload_command(DIST, alias, f"preview of {branch}")
    npx = shutil.which("npx")  # npx.cmd on Windows
    if npx is None:
        raise SystemExit("npx was not found: install Node.js 22")
    subprocess.run([npx, *command[1:]], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
