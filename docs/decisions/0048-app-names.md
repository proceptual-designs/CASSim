# 0048: CASSim's apps have their own names: Noether, Cauchy and Pascal

Status: accepted 2026-12-05 (Simon). Requirements: NFR-LEG-002, NFR-LEG-005, C-2. Amends decision 0043's site list (and PLAN.md section 15.1); follows decision 0028.

## Context

Until now CASSim named its CAS apps after the calculators they follow: the Home tiles said Nspire and Classpad, the single-app sites were nspire.cassim.app and classpad.cassim.app, installed as CASSim-TIN and CASSim-CP, and the help pages, messages and titles spoke of "CASSim's ClassPad" and "the Nspire app". The product name is CASSim (C-2); the apps inside it now get names of their own.

## Decision

1. **Own names.** CASSim's apps have their own names. The calculator an app follows is named only to describe it: the Home subtitle ("…-style"), "a simulator of the TI-Nspire CX CAS" and similar descriptions, the Scientific layout chooser, comparisons with the real device ("as the handheld does"), and one attribution line per page. Noether, Cauchy and Pascal are app names inside CASSim; the product stays CASSim.

   | Device id | App name | Subtitle (descriptive) | Single-app address | Worker | Installed name |
   |---|---|---|---|---|---|
   | `nspire` | **Noether** | TI-Nspire CAS-style | `noether.cassim.app` | `cassim-noether` | CASSim Noether |
   | `classpad` | **Cauchy** | Casio ClassPad-style | `cauchy.cassim.app` | `cassim-cauchy` | CASSim Cauchy |
   | `prime` | **Pascal** (later) | HP Prime-style | `pascal.cassim.app` | `cassim-pascal` | CASSim Pascal |
   | `pseudocode` | Pseudocode & Python | unchanged | `pseudo.cassim.app` | `cassim-pseudo` | CASSim-pseudo |
   | `scientific` | Scientific | "Six calculator models to choose from" | `scientific.cassim.app` | `cassim-scientific` | CASSim-Sci |

   The subtitles name the calculator families, not a generation: they were "TI-Nspire CX CAS-style" and "Casio ClassPad II-style" until 2026-12-12, when Simon chose the family names so the two match and owners of any CX, CX II or ClassPad recognise theirs (batch check REN1).

   The ℕ ℂ ℙ marks on the Home tiles and the icons stay; they now match the initials. Pascal is not built: its tile and future site follow the rule already.

2. **Ids stay.** The device ids, storage prefixes, module paths and bundle short names (`tin`, `cp`) do not change: saved `.cassim.json` files and share links carry `"device": "nspire"` and `"classpad"`, and the ids are used across the source, tests, tools and corpus. An id describes the device being followed; it is not a product name. The names live in one table, `cassim.devices.NAMES` (with `STYLES` for the subtitles), which Home, the device titles and the messages read.

3. **Links.** `#/app/noether` and `#/app/cauchy`, and the short `#/noether` and `#/cauchy`, open the apps (`cassim.devices.ALIASES`, read by `cassim.app.main.direct_device` and `devices.load`). They are the forms the README and the help use; `#/app/nspire` and `#/app/classpad` keep working.

4. **The Scientific TI layouts** are titled as TI sells them: TI-30X MultiView (series TI-30X; still the generic TI-30X of decision 0046, covering the TI-30XS and TI-30XB) and TI-34 MultiView (series TI-34).

5. **Help pages.** `Nspire.md` is now `Noether.md` and `ClassPad.md` is now `Cauchy.md`. `tools.wiki_site` writes a small redirect page at each old address (`Nspire.html`, `ClassPad.html`; `RENAMED`), so old links and bookmarks still work.

6. **Descriptions.** Each single-app site's manifest and page carry their own description (`tools.publish.DESCRIPTIONS`); the all-in-one sites use "Free calculator and programming apps for school mathematics, in the browser." A single-app site's Uninstall steps and About title use its installed name (`about.installed_name`).

## Standard wording

Use these texts as they are.

**Checking sentence** (in place of claims such as "checked against Casio's ClassPad Manager" or "checked against the makers' own emulators" in user-facing text):

> CASSim's apps are checked against the calculators they follow, so that using them feels familiar and what students practise carries over to the real thing. Where a screen, keyboard or touch can do something better, CASSim takes the advantage.

Short form (the README's tagline, or About if space is tight):

> Checked against the calculators it follows, so practice carries over, with the extras a screen allows.

**Disclaimer** (one text, in the README, the About dialog and the help's Home page):

> CASSim is an independent educational simulator. It is not affiliated with, endorsed by or sponsored by Texas Instruments, Casio, Hewlett-Packard, Sharp or Abacus, and it is not an approved exam calculator: do not use it in an assessment that requires an approved device. TI-Nspire is a trademark of Texas Instruments; ClassPad is a trademark of Casio Computer Co., Ltd.; HP Prime is a trademark of HP. Other calculator names belong to their makers and are used only to say which calculator an app or layout follows.

**Per-page line** (at the top of each app's help page, with that app's maker and mark):

> Noether is CASSim's own app, styled on the TI-Nspire CX CAS. It is not made or endorsed by Texas Instruments, and it is not an approved exam calculator. TI-Nspire is a trademark of Texas Instruments.

Cauchy's names the Casio ClassPad II, Casio and "ClassPad is a trademark of Casio Computer Co., Ltd."; Scientific's says it is styled on the scientific calculators listed in Choosing your calculator and is not made or endorsed by any of their makers. No ™ or ® symbols are needed; one attribution line per page is enough.

## Retired addresses

CASSim has no users yet, so there is no moved-site notice or export banner.

1. `cassim-noether` and `cassim-cauchy` replace `cassim-nspire` and `cassim-classpad` in `cassim.devices.SITES`; nothing builds the old Workers any more.
2. There is no redirect from nspire.cassim.app or classpad.cassim.app.
3. cassim.app and beta.cassim.app are not affected.
4. A stable rollback by a manual Deploy run with `ref` set to a tag from before this change deploys every site that tag lists, so it would make `cassim-nspire` and `cassim-classpad` again. Roll the new sites back with `wrangler rollback --name cassim-noether` (or `cassim-cauchy`) instead, or delete the two old Workers again after such a run.

## Manual steps in Cloudflare (Simon)

Nothing here is done by the Deploy workflow or by an agent; ask Simon before each.

1. **After the first release that deploys `cassim-noether` and `cassim-cauchy`** (the Deploy workflow makes their custom domains, DNS records and certificates), check <https://noether.cassim.app/> and <https://cauchy.cassim.app/>, then delete the old Workers and their custom domains: `npx wrangler delete --name cassim-nspire`, then `npx wrangler delete --name cassim-classpad` (or Workers & Pages ▸ the Worker ▸ Settings ▸ Delete in the dashboard). Check in DNS that the `nspire` and `classpad` records went with them.
2. **Short addresses**, redirects only (never built or installed), made like the `www.cassim.app` one:

   | Short address | Redirects to |
   |---|---|
   | `n.cassim.app` | `https://noether.cassim.app/` |
   | `c.cassim.app` | `https://cauchy.cassim.app/` |
   | `p.cassim.app` | reserved for `pascal.cassim.app`; add it when Pascal ships |
   | `s.cassim.app` | `https://scientific.cassim.app/` |

   For each: in the cassim.app zone, DNS ▸ Records ▸ Add record: type `AAAA`, name `n` (or `c`), IPv6 address `100::`, Proxied. Then Rules ▸ Redirect Rules ▸ Create rule (Single Redirect): when the hostname equals `n.cassim.app`, redirect dynamically to `concat("https://noether.cassim.app", http.request.uri.path)`, status 301, with Preserve query string ticked. The browser keeps a `#…` fragment across the redirect, so `n.cassim.app/#/doc=…` share links work. No short address is made for the retired `nspire.` and `classpad.` names. Done for `n`, `c` and `s` on 2026-12-12, at Simon's request (the three rules are the zone's Single Redirects).

## Consequences

- Code: `cassim.devices` (`NAMES`, `STYLES`, `ALIASES`, `app_name`, `SITES`), Home's names and hints, the device titles (About's edition text), the page titles (`CASSim Noether`, `CASSim Cauchy`), the Tutorials panel, Cauchy's "Not in Cauchy yet" tooltips and defaults question, the messages for another app's document, the About disclaimer, `tools.publish`'s descriptions and `tools.wiki_site`'s redirects.
- Tests: Home's tiles have CASSim's own names and "-style" hints (NFR-LEG-002); no single-app host, Worker or installed name contains `nspire`, `classpad` or `prime`; the About disclaimer names Texas Instruments, Casio and HP (NFR-LEG-005); both spellings of each app link open it; the old help addresses redirect.
- Docs: README, the help pages, PLAN.md section 15.1, decision 0043 and SDD-16 use the new names and addresses. PLAN.md, the SRS and the SDDs still say Nspire and ClassPad where they mean the device being followed.
