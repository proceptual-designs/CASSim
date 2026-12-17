"""Where CASSim is published: one table of sites, each a Cloudflare Worker that serves a static
build at its own address (decision 0043; PLAN.md section 14).

`tools.publish --site WORKER` builds a site and writes its Worker's `wrangler.json`, the Deploy
workflow deploys each one, and the app's links (About, the help, the site a document needs) are
read from here, so an address is written in one place.
"""

from __future__ import annotations

from dataclasses import dataclass

DOMAIN = "cassim.app"
# Where people write to CASSim: forwarded by the domain's email routing (About, the help pages)
CONTACT_EMAIL = f"hello@{DOMAIN}"


@dataclass(frozen=True)
class Site:
    """A published site: its Worker and address, and the build it serves."""

    worker: str  # the Cloudflare Worker's name
    host: str  # its address (a custom domain on the Worker)
    bundle: str = ""  # the `tools.publish` bundle it serves; "" for the help pages
    source: str = ""  # the build's source, written into its `cassim/bundle.py`
    product: str = "CASSim"  # the installed app's name

    @property
    def url(self) -> str:
        return f"https://{self.host}/"


# The all-in-one sites: stable from the `release` branch, beta (testing) from `main`
STABLE = Site("cassim", DOMAIN, "all", "CASSim-app")
BETA = Site("cassim-beta", f"beta.{DOMAIN}", "all", "CASSim-calc", "CASSimᵝ")
# The help pages (`docs/wiki`, built by `tools.wiki_site`)
HELP = Site("cassim-help", f"help.{DOMAIN}")


COMPATIBILITY_DATE = "2026-12-01"  # Workers' runtime behaviour the sites were checked with
CONFIG = "wrangler.json"  # each site's Worker config, written beside its files
# Kept out of the uploaded files: the config, this list and wrangler's own cache folder
ASSETS_IGNORE = f"{CONFIG}\n.assetsignore\n.wrangler\n"


def worker_config(site: Site) -> dict[str, object]:
    """The `wrangler.json` that deploys a built site, from the folder it is written in: a Worker
    with no script, its files served as static assets, at its own address (a custom domain,
    whose DNS record and certificate Cloudflare makes on the first deploy). Only the beta
    Worker has a workers.dev address, for the preview versions `tools.preview` uploads."""
    preview = site is BETA
    return {
        "name": site.worker,
        "compatibility_date": COMPATIBILITY_DATE,
        "assets": {"directory": "."},
        "routes": [{"pattern": site.host, "custom_domain": True}],
        "workers_dev": preview,
        "preview_urls": preview,
    }


def device_site(name: str, bundle: str, product: str) -> Site:
    """A single-app site: stable only, at `<name>.cassim.app` (Worker `cassim-<name>`), serving
    one device alone."""
    return Site(f"cassim-{name}", f"{name}.{DOMAIN}", bundle, product, product)
