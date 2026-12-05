# 0043. cassim.app domains on Cloudflare Workers, previews on demand, and small releases

Date: 2026-12-03. Status: accepted (Simon). Supersedes the Cloudflare Pages hosting in PLAN.md
section 14 (2026-11-13) and the site names in section 15.1.

Amended by [0048](0048-app-names.md): the Nspire and ClassPad single-app sites are now
`noether.cassim.app` (`cassim-noether`) and `cauchy.cassim.app` (`cassim-cauchy`), and Prime's
will be `pascal.cassim.app` (`cassim-pascal`).

## Decision

1. **Addresses.** CASSim owns `cassim.app`. The sites are:

   | Address | Site | Worker | Deployed on |
   |---|---|---|---|
   | `cassim.app` | stable, every app | `cassim` | a push to `release` |
   | `beta.cassim.app` | testing, every app (beta icons) | `cassim-beta` | a push to `main` that changes the app |
   | `noether.cassim.app` | Noether alone (was `nspire.cassim.app`, `cassim-nspire`; 0048) | `cassim-noether` | with stable |
   | `cauchy.cassim.app` | Cauchy alone (was `classpad.cassim.app`, `cassim-classpad`; 0048) | `cassim-cauchy` | with stable |
   | `pseudo.cassim.app` | Pseudocode & Python alone | `cassim-pseudo` | with stable |
   | `scientific.cassim.app` | the Scientific calculator alone | `cassim-scientific` | with stable |
   | `help.cassim.app` | the help pages | `cassim-help` | a push to `main` that changes them |

   `www.cassim.app` is sent to `cassim.app` by a Redirect Rule (set up in the dashboard).

2. **Cloudflare Workers, not Pages.** Each site is a Worker with no script whose files are served
   as static assets (requests for them are free and unlimited). Its address is a custom domain in
   its `wrangler.json`, so Cloudflare makes the DNS record and certificate on the first deploy;
   nothing is set up per site in the dashboard. One Worker per site, not one Worker choosing a
   site by address, because a Worker that runs code counts against the request limit, and
   separate Workers deploy and roll back on their own (`wrangler rollback`, the last 100
   versions). Nobody depended on the old `*.pages.dev` addresses, so they were not kept or
   redirected; the old Pages projects are deleted once the new sites work.

3. **One table.** `cassim.sites` holds every address and Worker; `cassim.devices.SITES` holds
   each device's single-app site, built from it. `tools.publish --site WORKER` builds a site with
   its `wrangler.json` (and an `.assetsignore` that keeps the config out of the upload);
   `--list-sites stable|testing` tells the Deploy workflow what to build, so the workflow names no
   site. About, the help link, the site a document needs (FR-PROF-009) and the help pages read
   their addresses from the table. A new device's site is one line.

4. **Previews on demand, not per branch.** Feature branches stay in local worktrees, and a build
   (Flet, Flutter, Pyodide) is too heavy to run on every push. `python -m tools.preview` builds
   the working copy as the testing site and uploads it as a preview version of the beta Worker
   (`wrangler versions upload --preview-alias <branch>`), at
   `https://<branch>-cassim-beta.<account>.workers.dev/`, for checking on a phone or tablet. It
   deploys nothing and uses no GitHub Actions minutes. beta.cassim.app stays the preview of
   `main`, as `main.kinemat.pages.dev` is for Kinemat. A preview per batch PR can be added later
   if it is wanted.

5. **Releases, as in Kinemat.** Small and frequent: a minor version for a new app or a visible
   feature, a patch for fixes, released when a slice is worth giving to students. A release is a
   `Release X.Y.Z` commit that bumps the version (`pyproject.toml`, `uv.lock`) and moves the
   release's items to Done on the Roadmap, and nothing else, as the batch PR's last commit; then
   `git push origin main:release`. The Deploy workflow deploys the stable sites, tags
   `v<version>` and publishes the GitHub release, as before. Home and About show
   `<version> · <build date> · <commit>` (`tools.publish.build_stamp`), and the help has a
   Roadmap page whose Done section names the version each item arrived in.

## Not changed

- The batch PR, branch protection, the tag and release automation, and the stable-only
  single-app sites.
- The help pages' job still installs only the dev tools: `tools.wiki_site` reads the table from
  `src/cassim/sites.py` by its path.

## Set up by Simon

- `cassim.app` active on Cloudflare.
- A new `CLOUDFLARE_API_TOKEN` for GitHub, made from Cloudflare's "Edit Cloudflare Workers"
  template and limited to the account and the `cassim.app` zone. Cloudflare's docs do not say
  which permissions a custom domain needs; if the first deploy cannot attach one, add the zone's
  DNS Edit. `CLOUDFLARE_ACCOUNT_ID` stays.
- A rollback by `ref` works only for tags from v0.3.0 (older tags build Pages sites).
- For previews from this machine: `npx wrangler login` once.
- After the first deploys: the `www` Redirect Rule, and deleting the old Pages projects
  (`cassim-app`, `cassim-calc`, `cassim-tin`, `cassim-pseudo`, `cassim-sci`, `cassim-cp`,
  `cassim-prime`, `cassim-wiki`).

## Next

Single-app builds that hold only what their app imports (the shared packages, fonts and
pictures), with a size report and a test that each is smaller than the all-in-one build.
