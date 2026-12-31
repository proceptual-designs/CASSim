# CASSim

A free, installable family of calculator and programming apps that runs entirely in your browser.
The current all-in-one build contains Noether (TI-Nspire CX CAS-style), Cauchy (Casio ClassPad
II-style), Pseudocode & Python and Scientific apps, with Pascal (HP Prime-style) planned.
Checked against the calculators it follows, so practice carries over, with the extras a screen allows.

**Try it: <https://cassim.app/>** (installable as an app; works offline after setup).

| Site | Address | What it is |
|---|---|---|
| CASSim (stable) | <https://cassim.app/> | The released all-in-one app. |
| CASSim (beta) | <https://beta.cassim.app/> | The newest all-in-one build, updated on every merge. May break. |
| One app alone | <https://noether.cassim.app/>, <https://cauchy.cassim.app/>, <https://pseudo.cassim.app/>, <https://scientific.cassim.app/> | Each app on its own, released with the stable site. |
| Help | <https://help.cassim.app/> | The user guide; the app's Help link opens it. |

Questions and problems: <hello@cassim.app> (also in About CASSim and on the help pages).

Built for the VCE Mathematics courses, but should be more generally useful.
Usable on a desktop, laptop, netbook (Chromebook), tablet or a phone.

> **Status: in development.** The all-in-one Home shell is working. Noether has Calculator, Graphs,
> Lists & Spreadsheet, Data & Statistics and Notes pages; Cauchy has Main, Graph & Table,
> Statistics, Sequence, Spreadsheet and Financial; both have tutorials. The latest release is 0.4.1.
> Pseudocode & Python runs pseudocode with trace tables and translates to and from Python;
> Scientific follows six scientific calculators' keys. A real Python runtime, TI-Basic and later
> devices are still to come. See [PLAN.md](PLAN.md) and [docs/SRS.md](docs/SRS.md).

CASSim's apps are checked against the calculators they follow, so that using them feels
familiar and what students practise carries over to the real thing. Where a screen, keyboard
or touch can do something better, CASSim takes the advantage. The first calculator is the
TI-Nspire CX CAS; future devices keep their own behaviour and corpus.

CASSim is an independent educational program. It is not affiliated with, endorsed by or
sponsored by Texas Instruments, Casio, Hewlett-Packard, Sharp or Abacus, and it is not an
approved exam calculator: do not use it in an assessment that requires an approved device.
TI-Nspire is a trademark of Texas Instruments; ClassPad is a trademark of Casio Computer Co.,
Ltd.; HP Prime is a trademark of HP. Other calculator names belong to their makers and are used
only to say which calculator an app or layout follows.

### Design and IP

CASSim's calculator apps mirror the relevant layout, menus and commands so that practice transfers
to the real calculator. All artwork and help text are CASSim's own. Nspire behaviour was learned by using
TI's software as a user, typing inputs and recording the outputs; nothing was decompiled. It is not
an approved exam calculator. The rule is written up in
[docs/decisions/0028-ip-boundary-and-clean-room.md](docs/decisions/0028-ip-boundary-and-clean-room.md).

**Wolfram Language and Mathematica.** There are no plans to implement the Wolfram Language or
Mathematica in CASSim. If that is what you need, see **Woxi** (<https://github.com/ad-si/Woxi>,
docs at <https://woxi.ad-si.com/>), an open-source interpreter for a subset of the Wolfram
Language with a notebook editor, Woxi Studio. CASSim and Woxi are separate, unaffiliated
projects. Wolfram Language and Mathematica are trademarks of Wolfram Research.

## What it does

- **Home chooser** for the all-in-one app, opened on every launch, with disabled future
  choices.
- **Noether, the TI-Nspire CX CAS-style calculator**, with a TI-Nspire-like keypad, numbered menus, 2D templates (fractions, roots,
  piecewise, systems, calculus) and the document, problem and page model.
- **Noether's CAS engine** (SymPy and mpmath through Pyodide) that parses TI syntax with a real tokenizer
  and parser. Results are judged by symbolic and numeric equality, not TI's exact text.
- **Data and graph pages** for spreadsheets, statistics, charts and function plotting, sharing the
  Problem's variables.
- **Cauchy, the Casio ClassPad II-style calculator**, with the device's applications, soft
  keyboards and Action and Interactive menus, on the same engine with its own dialect.
- **Scientific**, a natural-display scientific calculator with the keys of the fx-82, SX-II,
  EL-531, HP 10s, TI-30X or TI-34 MultiView series, and interactive tutorials.
- **Tutorials** beside Noether and Cauchy (Guide me, Show me, Test me), and lessons teachers
  write as files.
- **Three views**: Handheld (a keypad you tap or type on), Tablet (the keypad beside the screen)
  and Computer (a laptop layout); Back on a phone closes what is open, then goes Home.
- **Pseudocode & Python app** with a standalone editor, pseudocode execution, vertical/horizontal
  trace views and translation between pseudocode and Python. Python is translated and
  interpreted, never run as Python (decision 0040); a real Python runtime is not built.
- **Private and offline.** No server, no telemetry, no account. Wait for “Offline: Ready” in the CASSim menu
  before disconnecting. Documents are saved in browser storage or as files
  or shared as a link that carries the document in the URL fragment.
- **Open and Save, Import and Export.** In every app, Open, Save and Save As keep your work by
  name inside the app (browser storage, or the desktop app's own storage), with no file dialog.
  Import and Export are the only menu items that read or write a file: CASSim's own
  `.cassim` for calculator documents (`homework.n.cassim` for Noether, `.c.cassim` for Cauchy,
  `.s.cassim` for Scientific; old `.cassim.json` files still import), `.py` and `.pseudo` for
  code (decision 0049). TI's `.tns` files
  cannot be opened or saved; if that is ever added it will be under Import and Export.

## Related software

The calculator makers sell their own computer and phone versions, and there are free CAS programs
too. The help page [Other calculators and CAS software](https://help.cassim.app/Other-calculators-and-CAS-software)
compares them for the TI-Nspire CX CAS, ClassPad II and HP Prime G2, and for the computer-based
exam options (Mathematica, Maple, MATLAB).

## How it is tested

A corpus of 186 and counting calculator cases was tested on the TI-Nspire CX CAS and reviewed, 
and every case replays against the engine in CASSim. See `python -m tools.replay` for
progress and [docs/testing/TESTING.md](docs/testing/TESTING.md) for the method.

This repository holds the cases and the written results. The simulator screenshots they were
transcribed from are kept in a separate evidence repository; a screenshot path named in a case
or a results file refers to that repository
([docs/decisions/0039-evidence-repository.md](docs/decisions/0039-evidence-repository.md)).

## Try it

You need [uv](https://docs.astral.sh/uv/). Python 3.14 is installed by uv.

```
uv sync --group web
uv run cassim                         # the app in a window (for development)
uv run cassim --web                   # the app in your browser (for development)
uv run cassim --app pseudocode        # skip Home and open one app (nspire, classpad, pseudocode or scientific)
uv run cassim --view handheld         # choose the view (handheld, tablet or computer)
uv run cassim --course methods        # the app with the Methods settings
uv run cassim --text                  # text interface, like the Calculator page
uv run cassim -c "solve(x^2=2,x)"     # one entry, then exit
uv run python -m tools.publish        # build the installable offline site (--bundle all|tin|cp|pseudo|sci)
```

The text interface is described in [docs/user/repl.md](docs/user/repl.md).
The development `--web` server does not include the published site's browser context-menu routing.

**Deep links.** The all-in-one app opens to Home on every launch. A link can open one app directly
instead; this works on the published sites and on a local build of `tools.publish`:

| Link | Opens |
|---|---|
| `https://cassim.app/#/app/noether` | Noether |
| `https://cassim.app/#/app/cauchy` | Cauchy |
| `https://cassim.app/#/app/pseudocode` | Pseudocode & Python |
| `https://cassim.app/#/app/scientific` | Scientific |
| `https://cassim.app/` | Home |

The short forms `#/noether` and `#/pseudocode` work too, and beta.cassim.app takes the same
links. The device ids still work as names (`#/app/nspire`, `#/app/classpad`), so older links open
the same apps. A share link (`#/doc=...`) opens the app its document belongs to. A link naming an app that
is not in the bundle shows Home; a single-app site (noether.cassim.app and the others) ignores the
link and opens its one app. Developer `#/debug` routes open the first app for the browser tests.

## Builds

CASSim is released as a **static web site** (`tools.publish`). It is the only supported build and the
only one tested: copy `build/web` to the root of any static host, or pass `--base-url SUBPATH` to
serve it below a sub-path. Users can install it as an app (PWA); once the offline-ready indicator
appears, it works offline. Clearing browser storage removes the offline installation.

The stable and beta sites are the all-in-one app. The build also produces a bundle for each app
alone (CASSim Noether, CASSim Cauchy, CASSim-pseudo and CASSim-Sci); CASSim Pascal is a future build. See
[PLAN.md](PLAN.md) sections 14 and 15 for the sites and releases.

## Publishing

Every site is a Cloudflare Worker with no script that serves a static build at its own address
under cassim.app (decision 0043). The sites are listed once, in `src/cassim/sites.py`;
`.github/workflows/deploy.yml` asks `tools.publish` which to build and deploys each with
`wrangler deploy`. Nothing is deployed from a developer's machine in normal use.

| Address | Worker | Built from | Deployed when |
|---|---|---|---|
| beta.cassim.app (testing) | `cassim-beta` | `python -m tools.publish --site cassim-beta` | a merge to `main` that changes the app |
| help.cassim.app | `cassim-help` | `python -m tools.wiki_site`, from `docs/wiki/` | a merge to `main` that changes the help |
| cassim.app (stable) | `cassim` | `python -m tools.publish --site cassim` | a push to the `release` branch |
| noether.cassim.app, cauchy.cassim.app, pseudo.cassim.app, scientific.cassim.app | `cassim-noether` and so on | `python -m tools.publish --site cassim-noether` and so on | a push to the `release` branch |

`tools.publish --site` writes the Worker's `wrangler.json` beside the built files, with its
address as a custom domain: Cloudflare makes the DNS record and certificate on the first deploy.
`python -m tools.publish --list-sites stable` prints the Workers a release deploys.

**Testing and help.** Merge a pull request into `main` (CI's `check` job must pass). The Deploy
workflow then builds and publishes both. Edit the help pages in `docs/wiki/`; a `[[Page name]]` link
to a page that does not exist fails the build.

**Previews.** To try a branch on a phone or tablet before it merges, run `uv run --group web python -m tools.preview`
in its worktree. It builds the beta site and uploads it as a preview version of the `cassim-beta`
Worker, at `https://<branch>-cassim-beta.<account>.workers.dev/` (wrangler prints the address).
Nothing is deployed and no GitHub Actions minutes are used. It needs Node.js 22 and a Cloudflare
login on this machine, once: `npx wrangler login`, which opens a browser to sign in. `--alias NAME`
names the preview instead of the branch, and `--no-build` uploads the last build again. A preview's
address is public to anyone who has it, and uploading the same alias again replaces it. Its Home
shows the commit, with `+dirty` when the worktree has uncommitted changes.

**A stable release.** Releases are small and frequent: a minor version for a new app or a visible
feature, a patch for fixes.

1. Make the batch pull request's last commit `Release X.Y.Z`, and nothing else: it sets
   `version` in `pyproject.toml` (semver) and `uv.lock`, and moves what the release brings
   from Next to Done in `docs/wiki/Roadmap.md`, under the version. Before the push, run
   `uv run python -m tools.local_ci --thorough` on it. Merge the pull request.
2. Check <https://beta.cassim.app/>: it loads, evaluates, reloads offline, and Home shows the new
   version, build date and commit.
3. Move the `release` branch up to `main`: `git push origin main:release` (fast-forward only).
   The Deploy workflow checks that the commit is on `main` and that its version has not been
   released, deploys cassim.app and every single-app site, then tags it `v<version>` and
   publishes the GitHub release with generated notes.
4. Open <https://cassim.app/>. An installed copy indicates an available update in the CASSim menu.

**By hand.** Actions > Deploy > Run workflow, target `testing` or `stable`, or
`gh workflow run deploy.yml -f target=stable -f ref=v0.3.0` (`ref` blank deploys the branch the run
starts on). A manual run makes no tag or release.

**Rolling back.** Redeploy an earlier release from v0.3.0 on (older tags built the Pages sites),
`gh workflow run deploy.yml -f target=stable -f ref=v0.3.0`, or return a Worker to one of its last 100 versions with
`npx wrangler rollback --name cassim` (or in the Cloudflare dashboard). The `release` branch is
never moved back (force pushes are refused); the next release moves it on from a fixed `main`.
A tag from before decision 0048 also deploys the retired `cassim-nspire` and `cassim-classpad`:
delete them again afterwards, or use `wrangler rollback` instead.

**Set-up (done once).** `cassim.app` is a zone on the Cloudflare account. The workflow needs two
repository secrets: `CLOUDFLARE_API_TOKEN` (made from Cloudflare's "Edit Cloudflare Workers"
template, limited to this account and the cassim.app zone; if the first deploy cannot attach a
domain, add the zone's DNS Edit) and `CLOUDFLARE_ACCOUNT_ID`. A Redirect Rule sends
`www.cassim.app` to `cassim.app`.

**Short addresses and retired sites (decision 0048).** `n.cassim.app`, `c.cassim.app` and `s.cassim.app`
are Redirect Rules to `https://noether.cassim.app/`, `https://cauchy.cassim.app/` and
`https://scientific.cassim.app/`; they
are made by hand in the Cloudflare dashboard, not deployed (the steps are in
[decision 0048](docs/decisions/0048-app-names.md)). The old single-app sites, nspire.cassim.app
and classpad.cassim.app, are not built any more and get no redirect: after the first release
deploys `cassim-noether` and `cassim-cauchy`, delete the old Workers and their custom domains
(`npx wrangler delete --name cassim-nspire`, then `--name cassim-classpad`). Ask Simon first.

## Development

```
uv run ruff format && uv run ruff check
uv run ty check
uv run pytest                         # fast suite (no browser, no long simulations; -m slow runs those)
python -m tools.replay                # corpus progress
```

- Core engine (`src/cassim/core`) is pure Python, never imports Flet and passes Ty strict.
  SymPy is touched only in `core/compat/sympy_adapter.py`.
- Every behaviour change ships with a test that cites the SRS requirement ID where one applies.
- Layout: `app` (multi-app shell), `devices` (plug-in device packages), `core` (Nspire engine),
  `device` (shared framework), `doc` (documents), `runtime` (pseudocode), `tools` (build and corpus
  scripts), and `corpus` (golden cases).

## Documents

| | |
|---|---|
| [PLAN.md](PLAN.md) | Architecture, milestones, open work |
| [docs/SRS.md](docs/SRS.md) | Requirements with stable IDs and MoSCoW priorities |
| [docs/decisions/](docs/decisions/) | Decision records and spike results |
| [docs/testing/](docs/testing/) | Test method and emulator comparison results |
| [AGENTS.md](AGENTS.md) | Shared working brief for AI-assisted development |

## Licence

Released under the [MIT licence](LICENSE), copyright (c) 2026 Simon Tyler and CASSim contributors. Third-party
notices for Flet, Pyodide, SymPy, mpmath, CodeMirror, Flutter and the bundled fonts are in the
app's About dialog; Flutter's full list is `assets/NOTICES` on each site.

No TI, Casio or HP logos, artwork or ROM content are included. 