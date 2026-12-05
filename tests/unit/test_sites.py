"""The sites table (`cassim.sites`, decision 0043): one Cloudflare Worker per site, each at its
own address under cassim.app, and the builds and deploys that come from it."""

from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import pytest
import yaml
from tools import preview, publish, wiki_site

from cassim import bundle, devices, sites

ROOT = Path(__file__).resolve().parents[2]


def test_the_sites_are_at_the_addresses_chosen() -> None:
    assert sites.STABLE.url == "https://cassim.app/"
    assert sites.BETA.url == "https://beta.cassim.app/"
    assert sites.HELP.url == "https://help.cassim.app/"
    hosts = {device_id: site.host for device_id, site in devices.SITES.items()}
    assert hosts["nspire"] == "noether.cassim.app"
    assert hosts["classpad"] == "cauchy.cassim.app"
    assert hosts["prime"] == "pascal.cassim.app"
    assert hosts["pseudocode"] == "pseudo.cassim.app"
    assert hosts["scientific"] == "scientific.cassim.app"


def test_a_single_app_site_is_named_for_cassims_app_not_the_calculator() -> None:
    """NFR-LEG-002, decision 0048: a site's address, Worker and installed name use the app's own
    name; the maker's product name is never CASSim's own."""
    for site in devices.SITES.values():
        for maker_name in ("nspire", "classpad", "prime"):
            assert maker_name not in site.host
            assert maker_name not in site.worker
            assert maker_name not in site.product.lower()
    products = {device_id: site.product for device_id, site in devices.SITES.items()}
    assert products["nspire"] == "CASSim Noether"
    assert products["classpad"] == "CASSim Cauchy"
    assert products["prime"] == "CASSim Pascal"


def test_every_site_has_its_own_worker_and_address() -> None:
    every = [sites.STABLE, sites.BETA, sites.HELP, *devices.SITES.values()]
    assert len({site.worker for site in every}) == len(every)
    assert len({site.host for site in every}) == len(every)
    assert all(site.host.endswith(sites.DOMAIN) for site in every)


def test_a_stable_deploy_builds_cassim_app_and_a_site_for_each_app() -> None:
    """FR-PROF-008: every device in the bundle is published alone too; testing is the beta."""
    stable = publish.deployed_sites("stable")
    assert stable[0] is sites.STABLE
    assert [site.worker for site in stable[1:]] == [
        devices.SITES[device_id].worker for device_id in bundle.DEVICES
    ]
    assert {"cassim-noether", "cassim-cauchy"} <= {site.worker for site in stable}
    assert publish.deployed_sites("testing") == [sites.BETA]
    assert all(site.bundle in publish.bundles() for site in stable)


def test_a_site_is_found_by_its_worker() -> None:
    assert publish.site_named("cassim-beta") is sites.BETA
    assert publish.site_named("cassim-scientific").bundle == "sci"
    with pytest.raises(ValueError, match="cassim-abacus"):
        publish.site_named("cassim-abacus")


def test_each_worker_serves_its_files_at_its_own_address(tmp_path: Path) -> None:
    """A Worker with no script: the files are static assets, the address a custom domain;
    the config and wrangler's cache stay out of the upload. Only the beta has previews."""
    publish.write_worker_config(tmp_path, sites.STABLE)
    config = json.loads((tmp_path / "wrangler.json").read_text(encoding="utf-8"))
    assert config["name"] == "cassim"
    assert config["assets"] == {"directory": "."}
    assert config["routes"] == [{"pattern": "cassim.app", "custom_domain": True}]
    assert "main" not in config  # no Worker script
    assert not config["preview_urls"]
    ignored = (tmp_path / ".assetsignore").read_text(encoding="utf-8").split()
    assert {"wrangler.json", ".assetsignore", ".wrangler"} <= set(ignored)
    assert sites.worker_config(sites.BETA)["preview_urls"]
    assert sites.worker_config(sites.BETA)["workers_dev"]


def test_the_help_site_is_built_with_its_worker(tmp_path: Path) -> None:
    wiki_site.build(tmp_path)
    config = json.loads((tmp_path / "wrangler.json").read_text(encoding="utf-8"))
    assert config["name"] == "cassim-help"
    assert config["routes"][0]["pattern"] == "help.cassim.app"


def test_the_deploy_workflow_builds_from_the_table() -> None:
    """The workflow names no site: it asks `tools.publish` for them, and previews use the same
    wrangler it pins."""
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "--list-sites" in workflow
    assert "pages deploy" not in workflow
    pinned = re.search(r"WRANGLER: npx --yes (wrangler@\S+)", workflow)
    assert pinned is not None
    assert preview.WRANGLER[-1] == pinned.group(1)


def test_a_release_is_tagged_even_though_changes_is_skipped() -> None:
    """On a push to `release` the `changes` job is skipped, which skips every job after it
    unless that job's condition starts with always(): v0.3.0 deployed but was not tagged."""
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "deploy.yml").read_text("utf-8"))
    condition = workflow["jobs"]["tag"]["if"]
    assert condition.startswith("always()")
    assert "needs.site.result == 'success'" in condition
    assert "needs.release-check.result == 'success'" in condition


@pytest.mark.parametrize(
    ("branch", "alias"),
    [
        ("feat/classpad-0.3", "feat-classpad-0-3"),
        ("main", "main"),
        ("1-fix", "b-1-fix"),
        ("Fix/Very_Long_Branch_Name_That_Goes_On", "fix-very-long-branch-name-that"),
    ],
)
def test_a_preview_alias_comes_from_the_branch(branch: str, alias: str) -> None:
    """`tools.preview` names a preview after the branch, as a DNS label allows."""
    assert preview.alias_for(branch) == alias


def test_a_preview_is_uploaded_not_deployed() -> None:
    command = preview.upload_command(Path("build/preview"), "feat-x", "preview of feat/x")
    assert command[3:5] == ["versions", "upload"]
    assert "deploy" not in command
    assert command[command.index("--preview-alias") + 1] == "feat-x"


def test_the_build_tools_print_utf8_on_any_console(monkeypatch: pytest.MonkeyPatch) -> None:
    """The size report names `CASSimᵝ`, which a Windows console's cp1252 cannot print: the
    preview build once failed there after building (2026-12-05)."""
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", out)
    publish.utf8_output()
    print("bundle all (CASSimᵝ)")
    out.flush()
    assert "CASSimᵝ".encode() in out.buffer.getvalue()


def test_the_help_site_is_built_by_its_own_tool() -> None:
    with pytest.raises(ValueError, match=r"tools.wiki_site"):
        publish.site_named("cassim-help")
