# SDD-15. Shared interface (CASSim's own menus, themes, views and dialogs)

Status: Standard agreed with Simon on 2026-11-26. It is written against `main` on that date; section 10 lists where the code does not follow it yet. The shared theme (section 7) was built on 2026-11-27, which closed gaps 1 to 3 and most of 17; the shared CASSim menu (sections 3 to 6) closed gaps 4 to 7 and 12; dialogs and wording (section 9) closed 8 to 11, 16 and 20 (the Nspire moved onto `SavedDocuments` on 2026-11-27); the Doc menu (section 9.4) closed 14 and 15; decision 0040 closed 21; `cassim.app.sizes` closed 18 on 2026-11-28. Touch sizes closed 19 the same day: Scientific's chips take taps over the bar's 48 px, and Pseudocode's grips and dividers are 40 px or more (hover hints are Flet tooltips, which also show on a long press). Most of 17 closed on 2026-11-28: Data & Statistics' plot colours, shadows, the pointer, error text and the swatches are tokens or live in `theme.py`. Views closed 13 the same day: every app has Computer, Tablet and Handheld (`STANDARD_VIEWS`, `sizes.starting_view`), a phone follows its orientation, and Settings ▸ Start in keeps the view each app opens in.
Applies to: the Home screen and every app (Nspire, Pseudocode & Python, Scientific, and later ClassPad and Prime).
Requirements: FR-DEV-002, FR-DEV-003, FR-DEV-004, FR-DEV-006, FR-DEV-008, FR-DEV-010, FR-THEME-001, FR-THEME-002, FR-DOC-010, FR-PROF-010 to FR-PROF-013, NFR-PORT-002, NFR-PORT-003.
Decisions: 0028 (clean room), 0032 (device interface and shell), 0033 (named documents).
Related: SDD-05 (the shell and the Nspire UI), SDD-14 (Scientific).

## 1. Scope

Every CASSim app has two kinds of interface, and they follow different rules.

| Kind | Examples | Rule |
|---|---|---|
| Follows the device | The Nspire Calculator Menu and Doc menu, its keypad and key labels, Document Settings; the Scientific key legends and modes | The device's order, numbering, structure and vocabulary (FR-DEV-005, FR-DEV-008, decision 0028). This document only sets their case (section 9.2). A learning aid may relabel a key for a moment, and a feature the device lacks may be offered, as long as it is marked as CASSim's own and can be switched off. The Scientific app's hyp names and its extras are examples (SDD-14 section 4.3, decision 0041). |
| CASSim's own | The CASSim menu; the Doc menu of an app that has no device Doc menu; Open and Save; Import, Export and Share link; themes; views; install and update; toolbars; tutorials; trace tables; Home | This document. The same words, order, look and behaviour in every app. |

Where the two meet, the device's structure wins and CASSim's items fit into it. For example, CASSim's Import, Export and Share link items go at the end of the Nspire's own File menu.

## 2. Principles

1. **Build it once, in the shell.** Menus, dialogs, the theme choice, update and view logic, and the size constants live in `cassim.app`. An app passes in its own items; it does not re-implement the menu or the dialog.
2. **Fixed sections and positions.** The CASSim and Doc menus have the same sections in the same order in every app. What is in a section can differ between apps. An item that can't be used right now is greyed, not hidden, so positions and Nspire menu numbers never move. Only a fact fixed when the app is built (Home exists in this bundle, this app has a keypad) can leave an item out.
3. **One setting, everywhere.** A choice made once, such as the theme or Start in, applies in Home and in every app. A choice that only one app has, such as the Scientific calculator model, sits beside it in the same dialog.
4. **State is visible.** A toggle shows whether it is on, the same way everywhere. A control that cycles shows its current value.
5. **Ask before losing work.** New, Open, Import, an example, Reset all and a reload for an update ask first when the work is unsaved.
6. **Touch everywhere.** Every view must work by touch as well as by mouse and keyboard, because many computers have touch screens (section 8.3).
7. **Material Design** (Material 3, which Flet implements) is the default for anything this document does not settle.

## 3. The top bar

The **CASSim** button comes first and the **Doc** button second, in every app and on Home. The CASSim button's label is `about.product_name()`, so it reads CASSim, or CASSimᵝ on the testing site. In the Nspire's Handheld and Tablet views, the keypad's CASSim key opens the same menu.

When `BrowserOffers.needs_attention` is true, the CASSim button (and the Nspire's CASSim key) shows a dot in the theme's `attention` colour. That happens when an update is ready or offline setup has failed. Its tooltip then reads "CASSim menu: update ready" or "CASSim menu: offline setup failed".

## 4. CASSim menu

### 4.1 Sections, in this order

| Section | Items | Notes |
|---|---|---|
| 1. Navigate | Home | All-in-one bundle only. |
| 2. View | The app's views as a one-of choice: Computer view, Tablet view, Handheld view. Then the app's panels as on/off items: Keypad, Tutorials, Sidebar. Then Fullscreen, or Avoid cutout on an installed phone. | One-of items show ● on the current view; on/off items show ✓ when on (section 6). An app with one view shows no view items. An app leaves out a panel item only when it has no such panel. |
| 3. Set up | Settings…, Appearance…, Keyboard shortcuts… | Settings… opens a dialog titled "Settings". Appearance… is described in section 7.3. |
| 4. The app | Install CASSim… or Uninstall CASSim…; the update item; the offline status | Section 5. |
| 5. Help | Help (wiki)…, About CASSim… | Use `about.product_name()` in the label, not a literal. |

Sections are separated by a divider in a menu bar, and by a thin rule in the Nspire's numbered menu panel. "Retry offline setup" is not a separate item: when offline setup has failed, choosing the offline status offers Retry in its notice, so the Nspire's numbers do not shift.

Home shows the same menu with its own subset: Settings…, Appearance…, the app section, and Help.

### 4.2 Form

Pseudocode and Scientific use `ft.MenuBar`. The Nspire draws its menus as numbered device-style panels, so its CASSim menu is one too, numbered 1–9 then A–Z. A shell function builds the item list once from the sections above plus the app's own items. Each app then renders that list: the menu bar, the Nspire panel, or Home.

## 5. Update, offline and install items

**The update item** has one label at a time, from `BrowserOffers.update_label`. Choosing it calls `Shell.activate_update`. No app writes its own label or fallback.

| Label | When | Choosing it |
|---|---|---|
| Check for updates | Nothing is known | Asks the site, then shows the answer in a notice titled "Check for updates". |
| Fetching update… | A new version is downloading | Checks again. |
| Reload to update | A new version is ready; the attention dot shows | Reloads. With unsaved work it first asks "Reload CASSim?" [Cancel] [Reload]. |

The unsaved-work question belongs in `Shell.activate_update`. The app passes in a callback that says whether it has unsaved work (`SavedDocuments` already knows).

**Offline status** reads "Offline: preparing", "Offline: ready", "Offline: unavailable", "Offline: unknown" or "Update failed". Choosing it shows the details; when setup failed, the notice has a [Retry] action. Every app shows it, because every app is part of the same installed site.

**Install CASSim…** is greyed unless the browser offers to install. Where the browser offers it, the item opens the browser's own prompt. Safari never offers a prompt (it fires no `beforeinstallprompt`) but installs from its own menus, so on an iPhone, an iPad (whose Safari says it is a Mac; the page tells it apart by its touch points) and Safari on a Mac, and in the other browsers of an iPhone or iPad, the item is enabled and opens a notice titled "Install CASSim" with the steps: Share, then Add to Home Screen, then Add (where the Share button is differs on an iPhone and an iPad; another iOS browser is told to use its own Share button or open the page in Safari), or on a Mac File, then Add to Dock (Simon's iPad, 2026-12-17). The page names the browser in its `env` message (`apple`: `appleBrowser` in `tools/publish.py`); the steps are `shell.INSTALL_STEPS`. Elsewhere with no prompt (Firefox on a computer) the item stays greyed. Once CASSim is installed, the item becomes **Uninstall CASSim…**, which asks first and then explains the steps (`Shell.uninstall`).

## 6. Toggles and choices

| Kind | Use for | Looks | Label and tooltip |
|---|---|---|---|
| On/off menu item | Showing a panel; Fullscreen; Avoid cutout | ✓ before the label when on | A fixed noun: "Keypad", "Tutorials", "Fullscreen". The label never swaps (not "Show tutorials" and "Hide tutorials"). |
| One-of menu items | Views | ● before the current one | "Computer view", "Tablet view", "Handheld view". A shortcut picks its view; it does not toggle. |
| Toolbar toggle button | The same panels, on a toolbar | `accent` fill when on, `key` fill when off; the same label both ways | The tooltip says what a click does ("Hide the keypad"). Screen readers announce it as a toggle with its state. |
| Segmented choice | Two to four named options seen together: Handheld \| Computer, Pseudocode \| Python, Guide me \| Show me \| Test me | The selected segment has the `accent` fill and no tick icon | Each segment is a word. |
| Cycle chip | A mode with a short value: Rad/Deg, Auto/Approx, Math/Line, Trace | Shows the current value as an outlined chip | Tooltip: "Angle: radian. Click for degree." It must take keyboard focus. |
| Modes button | Several modes saved with a document that are seldom changed while working: Pseudocode & Python's number mode, angle and domain (Simon, 2026-12-24: three chips crowded a phone's toolbar) | One outlined button with every current value, short: `Approx  Rad  ℝ` | It opens a "Modes" panel with a segmented choice for each, in full words; a choice holds at once. Screen readers hear "Modes: Approx, Radian, Real". |

A setting appears in one place only. Remembered states:

| Remembered per browser | Saved in the document | Not remembered |
|---|---|---|
| The theme and colour changes; Start in; which panels show (keypad, tutorials, sidebar), except on a phone; how the Nspire's centre key steers the pointer and whether a drag on a Graphs curve rewrites it; column splits; the text size (Appearance, section 7.4); Avoid cutout (section 8.4); Turn with the phone; editor preferences; the calculator model; the Scientific app's TABLE extra and hyp names; tutorial progress and the topic the lesson list shows (SDD-17 section 16); the spare engine (Settings ▸ Spare engine, last in the dialog, in the apps with an engine worker: Noether and Cauchy; decision 0053) | Maths settings (angle, number mode, display format, the Scientific app's exact-surds extra); trace orientation; which page is open | Fullscreen; open menus; collapsed panes; a view chosen during a session |

## 7. Colour schemes

### 7.1 One theme for CASSim

There is one theme choice for the whole of CASSim, saved shell-wide as `theme_name` under `cassim.system`, which Home already writes. Every app reads it when it starts and whenever it changes. No app keeps its own list of theme names. The presets are Dark (the default, FR-THEME-001), Light and High contrast, and Outline when FR-THEME-002 adds it. Flet's `ThemeMode` is LIGHT for Light and DARK for the rest, set in one shell function.

### 7.2 Tokens

- `cassim.app.theme.Theme` holds the shared tokens: page, panels, text, accent, menus, error, attention, warning, success and focus.
- An app's own tokens go in a skin derived from the shared theme under the same preset names. That covers Scientific's chassis, LCD and key faces, and the Nspire's key styles.
- A key's name in a lesson's words (the Tutorials panel, SDD-17 section 3.4) is drawn as a keycap: bold, in the colours of the handheld's light keys (`key_styles["nav"]`, its fill and text), which stand out on the panel in every preset. No other key styling is used in running text.
- No literal colours in UI code: every colour comes from a token. The tokens to add first are `attention`, `warning`, `success`, `chip_edge` and `line_highlight` (section 10).
- The whole app follows the theme, including its toolbars and top bar. A button that is not a calculator's key is drawn in the panel tokens, as Cauchy's entry row and Pseudocode's toolbar and run controls are: outlined in `chip_edge` with `panel_text`, the main one (EXE, Run) filled with `ctrl_on`, a chosen segment in `accent`; never in `key`, which is a calculator key's colour and stays dark in the Light preset (Pseudocode's buttons were, until 2026-12-18).
- A test checks every token with `contrast()` in each preset: at least 4.5 : 1 for text and 3 : 1 for borders and focus rings.

### 7.3 Appearance dialog

One dialog, built in the shell. It opens from CASSim ▸ Appearance… everywhere, on Home too.

1. **Theme:** a segmented choice, Dark | Light | High contrast.
2. **The app's own look**, if it has one: Scientific's Calculator model drop-down, supplied by the app.
3. **Text size:** a slider from 50% to 200% in steps of 5%, its percent beside it (section 7.4); to 150% in the calculators, with the note "Calculators show up to 150%." under it. The app is drawn again at the new size when the slider is let go.
4. **Calculator screen:** a segmented choice, Match the theme | Like the calculator (section 7.5). Pseudocode & Python, which has no calculator screen, shows it greyed with the note "Calculators only." (`CodeAppearanceDialog`).
5. **Customise colours** (key colours: Simon, 2026-12-20): folded away by default and available in every app. Each colour has the Nspire's editor (a swatch, a `#RRGGBB` box, the error "Use #RRGGBB"). First come seven **key colours** (Background, Text, Accent, Error, Calculator screen, Screen text, Keys; `KEY_COLOURS` in `cassim.app.theme`); then **Graph and plot colours**, folded; then **Every colour**, folded, with the rest. Changing a key colour moves the colours worked out from it (`FOLLOWS`) by the same change of lightness, hue and strength in OKLab; text drawn on a colour that moved, and a colour behind text, are then kept readable (4.5:1, and 7:1 for Text and Screen text; `READ_ON`, `BEHIND`). Each worked-out colour says where it comes from ("From Accent"); a colour set by hand says **Custom**, no longer follows, and has a ↺ button that puts it back (to the preset's colour, for a key colour). **Show only custom colours** hides the rest of Every colour. Only custom colours are saved, so a preset is exactly as built until something is changed, and colours saved before key colours existed stay custom. A colour chosen or typed previews at once, with the colours worked out from it. An app with a few colours of its own lists them in a folded section above it instead (Pseudocode & Python's **Code colours**, `CodeAppearanceDialog.own_colours`; Simon, 2026-12-20). Changes are saved per preset. Theme files to import and export (FR-THEME-002) attach here later.
6. **Buttons:** [Reset preset] on the left; [Cancel] [Save] on the right (section 9.1). Changes preview live, and Cancel puts the previous look back.

### 7.4 Text size (Simon, 2026-12-18)

Text size (NFR-USE-003) is kept with the theme (`text_size` in `cassim.appearance`, absent until one is chosen) and is the same in every app. It replaced Noether's Settings ▸ Zoom (everything on screen), with the same range: a browser with a saved zoom other than 100% and no text size takes the zoom as its text size once, when Noether next starts (`App.adopt_zoom`); the System Settings keep their `zoom` field, now a copy of the text size. The calculators (Noether, Cauchy and Scientific) use at most 150% (`CALCULATOR_TEXT_SIZE`; Simon, 2026-12-18): a stored 200% shows as 150% there, and their Appearance dialog's slider stops at 150% (`CalculatorAppearanceDialog`). The stored size stays the shared one: a calculator's dialog saves it unchanged unless its slider is moved, so Pseudocode keeps a 200% chosen there. What each app makes larger:

- **Noether:** in Computer view everything, as Zoom did (the screen, the sidebar and the keypad column). In Handheld and Tablet view (and the split of a fold or a phone on its side) the screen's contents and the Tutorials box's words: the screen and the keypad keep the size that fits the window, as at 100%, and the screen's contents are built that much larger in it (`App.text_zoom`), so it shows less (at 150% on a phone, 213 of the handheld's 320 pixels across). Menus there stay on the narrower screen (a submenu cascades no further right than fits, and a menu is as tall as the screen allows, showing every row that fits; SDD-04), and the document's name in the title bar gives way before the status. Before this (Simon, Pixel 6, 2026-12-18) the whole device grew, so on a phone the keypad ran off the screen and the window scrolled; the full-screen layouts and the fold's split now stay at every size.
- **Cauchy:** Computer view's text: the work area's entries and results, the entry line, the status bar, tables, the Graph Editor and graph labels. Handheld and Tablet draw the device at the scale that fits the window, and keep it.
- **Scientific:** the Tutorials panel and box, and the key press history's note. The calculator already fills the window.
- **Pseudocode & Python:** the code (and its line numbers, wrapping and trace band), the console and its input box, and the trace tables (their text, rows and default column widths, in call windows too).

The CASSim and Doc menus, dialogs and Home stay at their size.

### 7.5 Calculator screen (Simon, 2026-12-18)

The calculators' screens (Noether, Cauchy and Scientific's display) either match the theme, the default, or look like the calculator. The choice is kept with the theme (`calculator_screen` in `cassim.appearance`: `theme` or `calculator`; a missing or unknown value matches the theme) and is the same in every app. Matching the theme (`SCREEN_MATCHING` in `cassim.app.theme`) makes the screen dark in Dark, white in Light and black in High contrast, with its text, selection, sheet lines and headers and the graph curves changed to show on it; Like the calculator keeps each preset's light LCD colours (and Scientific's skins). A colour customised for the preset still wins, and Customise colours starts from the screen colours in use. `tests/app/test_calculator_screen.py` checks the contrast of each matched screen.

## 8. Views and screen sizes

### 8.1 Views (chosen)

| View | What it is | Nspire | Pseudocode & Python | Scientific |
|---|---|---|---|---|
| Computer | Keyboard and mouse first: the toolbar, side panels, resizable columns, a large work area | Sidebar, workspace, optional keypad | Code and Console beside Run controls, Symbols and Trace, with a splitter | Calculator beside the tutorials, with menu bar and chips |
| Tablet | Handheld with two columns side by side, with targets sized for touch | Display beside keypad, at first as tall as the keys (more lines than the handheld's); a grip at the display's bottom-right corner makes it wider or narrower and taller or shorter, the keys taking the rest, the corner following the pointer, kept for the visit (Simon, 2026-12-05) | The two columns, without the splitter; on a phone on its side the run buttons in the top bar and each column scrolling (section 8.9) | Calculator beside the tutorials |
| Handheld | One column: the device as it looks, scaled to fit | Display above keypad, the display as wide as the keys, every time the view opens, away from a phone (SDD-17 section 3.1; Simon, 2026-12-05); a splitter drag lasts until the view changes and is not saved | Columns stacked in reading order | Calculator only; with Tutorials on, the tutorials beside it in a window at least 760 px wide, else (a phone, a narrow window) in the Tutorials box over it (SDD-14 section 7) |

All three views work by touch, mouse and keyboard. An app that cannot sensibly offer a view leaves it out of the menu.

### 8.2 Screen sizes (found)

| Size | Test | Effect |
|---|---|---|
| Phone | Shorter side under 600 px | Handheld in portrait, Tablet in landscape (a calculator's Tablet view there is split, section 8.7). Computer view is greyed with the hint "Not on a phone". Optional chips hide. Margins are small. Which panels show is not saved. |
| Narrow | Width under 900 px | Computer view stacks its columns, as in Handheld. |
| Installed phone | `offers.installed` on a phone | Avoid cutout replaces Fullscreen, in every app and every view (section 8.4). Kept upright unless Turn with the phone is on (section 8.4). |

The constants, the tests and the dialog width rule live in `cassim.app.sizes`. A dialog's content is `clamp(200, preferred, window − 128)` wide: an AlertDialog keeps 40 px either side and pads its content by 24 px, so a 360 px phone leaves 232 px.

### 8.3 Touch in every view

- Every control works by tap. Nothing needs hover, right-click or a modifier key: a hover hint also shows on long press, and a context menu also opens on long press.
- Touch targets are at least 48 px in Tablet and Handheld (Material), and at least 40 px in Computer, where the hit area may be larger than what is drawn. That includes splitters, resize grips and drag handles.
- Typing in a text box on a touch screen brings up the on-screen keyboard (the Nspire's `soft_keys.py` does this today). A calculator's own dialogs in Handheld and Tablet are the exception: they are on the device's screen and its keys type into them (section 9.6).

### 8.4 Choosing the view

On the first visit the screen size picks the view, and keeps picking it on resize until the person chooses one. After that, Settings ▸ Start in decides which view each launch opens in. A view chosen during a session lasts until the app is closed and is not saved.

**A calculator starts in Tablet or Handheld (Simon, 2026-12-05).** The Nspire and the ClassPad open in Tablet view on a large window and in Handheld on a phone (Tablet on its side): Computer view does not look like the device a student practises on, so it opens only when chosen, from the CASSim menu for the session or, in the Nspire, by Settings ▸ Start in, whose first choice is now *By window size*. The Nspire tells a choice from the old default this way: its settings now keep `start_view` (null when not chosen); an older save has only `start_mode`, written with every setting and `computer` by default, so a saved `computer` there counts as not chosen, while `tablet` or `handheld` there was a choice. The Scientific app is different and keeps its views and default: it always shows the handheld, with the display and the key-press history beside it; its display goes beside its keys only by Settings ▸ Display beside the keys, on one body (section 8.7). Pseudocode & Python keeps Computer. The browser tests name the view in the address (`#/debug/computer`, `#/classpad/debug/handheld`, read by `cassim.app.sizes.route_view`) rather than relying on the window's size.

**A phone's installed app stays upright (Simon, 2026-12-16; decision 0054).** On a phone (the screen's shorter side under 600 px, decided again on every resize, so a foldable is a phone folded and a tablet unfolded; a foldable half open splits the calculator, section 8.7), the installed app and a tab made fullscreen are locked to portrait, so they stay in Handheld view. In a browser tab the page cannot lock (Chrome refuses), so a phone on its side still shows Tablet view. **Turn with the phone**, a switch at the bottom of every app's CASSim Settings dialog (after Spare engine where that is shown), off by default, unlocks: the window turns and Tablet view shows in landscape, as before. Its line: "Off keeps the installed app upright on a phone. On lets it turn, with Tablet view in landscape." It is kept for every app (`cassim.turn_with_phone`) and applies at OK. It is greyed in the desktop app and where the window is not phone-sized (a tablet, an unfolded foldable, a Chromebook, a computer), where it changes nothing; it stays open in a phone's browser tab, so it can be set before installing. Tablets, Chromebooks, computers and Safari (which has no lock) are unchanged. The page does the locking (`ORIENTATION_SCRIPT` in `tools/publish.py`), the app sends the choice (`cassim.app.orientation`).

**Avoid cutout, one choice for every app (Simon, 2026-12-18).** The installed app covers the whole screen of a phone, camera cutout and system bars' strips included: the page asks for it (`viewport-fit=cover` in `tools/publish.py`, the manifest's fullscreen display) and reports the strips as the CSS safe area (`offers.safe_area`). CASSim ▸ Avoid cutout, a ✓ item in place of Fullscreen in the View section of every app's CASSim menu, on an installed phone and in every view, chooses whether an app keeps clear of them. Off, the default, the app draws into the strips (its top bar moves up beside the camera); on, it pads its root by the safe area (Noether and Scientific their outer box, Cauchy round the device or the work area, its plan fitted to the room left, Pseudocode its page margin). It is kept for the browser (`cassim.avoid_cutout`, read with the appearance before an app's first layout; `cassim.app.cutout`), so a choice made in one app holds in the others and after a reload. Before 0.4.2 only Noether and Scientific had it, in Handheld view, for the session (nothing was saved, so nothing is carried over); Cauchy and Pseudocode showed a greyed Fullscreen there.

**Back from another app (2027-01-01).** Chrome on Android can forget the page's `viewport-fit=cover` while another app is in front: the app came back shorter by the cutout's strip, under a black band, until it was closed (a Pixel 6, each time with the gesture along the bottom edge). `COVER_SCRIPT` in `tools/publish.py` asks for it again when the page is shown and the strip it had is gone.

### 8.5 Back (Simon, 2026-12-15: layered)

Android's Back button or gesture, and the browser's Back, work inside CASSim (`cassim.app.back`, one implementation for Home and every app):

1. **The topmost thing closes first, one a press:** a dialog (not a snack bar); then the Flet menu or submenu opened last; then what the app itself has open, through `Shell.close_topmost`, which each app sets when it starts. The Noether closes what esc would on its screen (a dialog drawn there, the page sorter), and its menus one level a press (a submenu back to its menu, as the left arrow does, then the menu); then what esc closes on the page (`NspireState.escapable`): on Lists & Spreadsheet a dialog drawn on the sheet, a cell being edited, Fill or Move; on Graphs a tool in use (Trace, Zoom, Analyze Graph and the rest) or the value typed into it, a curve held, an axis value typed over, then the entry line; on Data & Statistics Zoom In or Out and an axis value (a selection is not something open, and stays); then it slides the Tutorials box over the handheld out to its tab (the lesson goes on). The esc Back sends to close a menu does not also tuck the box, though any other key in a lesson does (SDD-17 section 3.3). The Cauchy closes the dialog on its screen (as Esc), the Graph Editor's palette of line types, the Tutorials box over the device, then a window of Statistics, Spreadsheet or Sequence (`close_window`: the results of Stat Calculation or Calc on the screen, as Esc or OK; then the graph under the editor or sheet, as its ✕ or Close graph; Sequence's graph back to its editor, as Esc), then on Graph & Table a Zoom Box, Sketch, Trace, G-Solve or Modify under way, as Esc, and Dynamic Graph's sliders, as their ✕ (2026-12-28: Back during Modify went Home on a Pixel 6), then its soft keyboard. The Scientific app on a phone slides the Tutorials box over the calculator out to its tab, as the Noether does (the lesson goes on). Pseudocode & Python closes its call windows (FR-TRC-013), the one opened last first, as their close button does.
2. **With nothing open, Back from an app goes Home,** as CASSim ▸ Home does: the app saves as it goes, so nothing is lost.
3. **At Home the first Back says "Press back again to close CASSim"** (a snack bar, about 3 seconds) and stays; a second Back within 3 seconds lets the browser go back, or closes the installed app.
4. **A single-app site's app is its Home** for rule 3 (the message names the site's app).

How (2026-12-15, after the Pixel 6 check): the page keeps a stack of four guard entries above its own, the same address with `?back=1` to `?back=4`, pushed with Flet's `page.push_route`. A Back lands on the guard below and Flet reports it as a route change with a lower number: one layer a press, and nothing is pushed. Chrome skips, on Back, history entries a page added after a Back with no tap or key since (its history manipulation intervention; measured on the Pixel 6), so guards pushed again after each Back made the second Back with no tap leave the app. Guards pushed after a tap are kept, so the stack is topped up when the page next has a tap or a key: the page's bridge (`index.html`) tells the app of the first tap or key after a Back. A push closes an open Flet menu, so the top-up waits 0.3 s for the tap's own events and, while a Flet menu is open, until the menus close. With no guard left the stack is pushed again at once (Chrome skips it until a tap). At Home's first press the page goes back past the guards left (`history.go` through the bridge), so the second press leaves; 3 seconds later, with no tap, the guards are pushed again. Without the bridge (the development server) there is one guard, pushed again after each press. A reload at a guard keeps the entries below it. A share link (`#/doc=...`) is read from the address the page was opened at (`Shell.route`), never from the route, and a link made later leaves `?back=n` out. The guard shows in a browser tab's address bar: Flet's `push_route` takes only an address, and a fragment would clash with share links. Simon (2026-12-16) keeps the visible `?back=n` for now: the installed app has no address bar, and a copied address with it opens as usual. The way to hide it, if wanted later, is for the bridge to push the guards itself with `history.pushState` at the plain address, the guard's number in the entry's state, and tell the app which it landed on. On the desktop app there is no Back and nothing is pushed.

**Why the screen jumped with each Back swipe** (Simon's screen recording of the installed beta on the Pixel 6, Chrome 159, 2026-12-16), two causes, neither CASSim's Back itself:

- *The system bars.* The installed app is fullscreen (the manifest's `display_override`), with the status and navigation bars hidden. A swipe from the edge shows them, so the page gets shorter, and Chrome hides them again 3 seconds later and the page is its full height again (Chromium's WebAPK sets immersive mode again after `RESTORE_IMMERSIVE_MODE_DELAY_MILLIS`, 3000 ms: [CL 2636833003](https://codereview.chromium.org/2636833003); the recording shows Home's layout moving every few seconds with no swipe). Each change laid the app out again, so the keypad shrank and then grew back at each Back. The swipe is a real Back as well (the View submenu closed on the first one), so Back is not ignored in fullscreen. The fix (`cassim.app.system_bars`, every app and Home): in the installed fullscreen app only (`display-mode: fullscreen`, not a tab made fullscreen, whose Back leaves fullscreen for good), a resize that only makes the page shorter by no more than the bars (120 px) is held for 3.5 s; if the page is its old size by then nothing is laid out, else it is laid out then. Any other resize (a turn, a window, the on-screen keyboard) is laid out at once. While the bars show, the page is drawn as before under them: its bottom edge is hidden for those 3 seconds.

  *The page's report with the bars* (the Pixel 6, installed beta, 2026-12-17: after one Back swipe the Noether and the Scientific app stayed drawn for the shorter page, an empty band at the bottom, until the next resize; the Cauchy kept its size). The safe area the page reports is not the same while the bars show (the camera cutout is under the status bar), so the report that comes with them, and the one that comes as they go, changed what a layout depends on (section 8.6), and the two apps laid out again for it at once. The page's report reaches the app before Flet's resize does, so the report as the bars went was laid out at the shorter height still, and the resize to the full height that followed was then "the size laid out" and held as no change (reproduced in desktop Chromium with the installed app and a cutout faked: a 73 px band). Now, while a resize is held, an app's layout for the page's report waits as well (`SteadyResize.waits`), and the report is looked at again when the hold ends, at the size then. In the fullscreen app a report with no resize held waits 0.25 s for the resize that may come with it (`REPORT_SECONDS`), and waits with the hold if one has begun by then; elsewhere it is laid out at once, as before. An app that closes while a resize is held (a Back swipe that goes Home) drops the hold and the report waiting with it (`SteadyResize.stop`, from the app's `unmount`; a hold whose handler is no longer the page's does nothing either), so nothing of the closed app runs when the hold's time is up. The Cauchy lays out again for its report only when a finger or the segments change, which the bars do not.

  *A menu open at the swipe.* The bars' resize closes every open Flet menu: Flutter's `RawMenuAnchor` closes its menus whenever the view changes size ("Close the menus if the view changes size"). The bars show as the swipe starts, so the Back that ends it found no menu open and closed the next thing as well (the Cauchy's Action ▸ Transformation ▸ factor and its soft keyboard went with one swipe; the Scientific app's CASSim menu went straight Home). A single Back key event, with no bars, closes one layer as designed. Now a Back that comes within 3.5 s of the bars showing, when a Flet menu closed by itself within 1 s after they showed, or at most 0.3 s before Flet reported them (Flutter closes the menus in the frame the page changes size, and Flet's report of the resize can come a moment later), and not closed by Back, is taken as that menu's Back and closes nothing more. A menu closed by a choice earlier than that (a choice that opened a dialog, then a quick swipe) does not take the swipe's Back: it closes the dialog (`BackButton.bars_shown`, told by `cassim.app.system_bars` when a hold begins). All the menus open still close together (Flutter closes the whole menu tree; Python cannot keep them open), so a submenu's parents do not stay as one Back each would leave them. *The first menu in a fresh Scientific app* (the Pixel 6, 2026-12-17: a Back swipe with the CASSim or Doc menu open, the first thing done after the app opened, went Home 4 times of 4; later in the visit the same menus closed with it): the app laid itself out for the bars' report at once, and the report comes between the menu's close and Flet's resize, so on the phone the bars were heard more than 0.3 s after the menu closed and the Back was not taken as the menu's (the first layout after an app opens is the slowest; the Cauchy, which does not lay out for that report, was not affected). The report now waits for its resize, as above, so nothing is laid out between the close and the bars. Not reproduced in desktop Chromium, where the layout is fast; the unit test makes the layout take 0.6 s.

- *Chrome's preview of the page Back goes to.* Chrome on Android animates a Back swipe with a picture of the entry it goes to, and for a same-document entry (our guards, `pushState`) the picture is the last frame the page drew before it left that entry: here, when the guard above it was pushed. The guards are pushed together after a tap, so their pictures can be old (the page as it was then, perhaps fullscreen at the other size or with a menu open), and the swipe shows that picture first and then the page as Back left it. Sources: Chromium's `navigation_transition_utils.cc` (a picture is kept on the entry being left, a replacement such as `replaceState` takes none, and none is taken when the system asks for reduced motion), [the nsh report of the same effect](https://github.com/longbridge/nsh/issues/2568), and [the CSS WG issue on disabling UA transitions for same-document navigations](https://github.com/w3c/csswg-drafts/issues/8747), still open, so no page can turn the preview off (`hasUAVisualTransition` only says one ran). A picture is taken only when the page leaves an entry by a push, and pushing again after a Back needs a new tap (the history intervention), so the pictures of the guards below cannot be refreshed; with the bars no longer laying the app out again, the pictures at least have the page's size. Android's Settings ▸ Accessibility ▸ Remove animations turns the previews off, which tells the two causes apart on a phone.

On a Noether Graphs page with nothing else open, Back first hides the entry line, as esc does, and only the next Back goes Home (Simon, 2026-12-16: kept).

Flet cannot close a menu from Python: Back draws the menu again with a new `key`, then the menu bar or menu it hangs from with a new key too, which closes it and leaves the one it hangs from open (a new key on one of them alone left the menu on the Pixel 6's screen). A menu whose button is any control (the Scientific app's CASSim and calculators in the title on the calculator, the Tutorials box's ⋯) is a `SubmenuButton` laid over that control in a menu bar that draws nothing of its own (`cassim_menu.menu_over`), clipped to the control's size, not a `PopupMenuButton`: a popup's menu is a route Flet 1.0 gives Python no way to close (its client has no close for it, and a new key leaves the route open). A menu drawn again later (the Tutorials box's, at each redraw) is passed to `Shell.watch_menus` when it is drawn, so that the guards wait while it is open. A new overlay an app adds must close with Back: through the shell's dialogs or a Flet `SubmenuButton` (both closed by the shell), or through the app's `close_topmost`.

### 8.6 A resize scales, a large one lays out again (Simon, 2026-12-16)

When the page changes size (a phone's system bars, the address bar, a window dragged), a calculator's face is drawn again smoothly. Its keys and screen are sized in Python from the page's size, and laying them all out again took most of the time a resize took. So a part already laid out is drawn at the new size by scaling it, which Flutter does in one frame with no Python (`cassim.app.fit.Fitted`: the part laid out at its own size, in a box that takes its scaled size in the layout and scales it from its top left corner; taps go through Flutter's hit test with the same scale, so a tap on a scaled key presses that key).

**The rule** (`cassim.app.fit.fits`): a resize of the page scales what is laid out when the layout keeps its shape (the same view, the keys under or beside the screen as before, no lesson opened or closed, a phone still a phone) and each part's new scale is within 0.85 to 1.15 of the scale it was laid out at. Anything else lays out again at the new scales: a change of view, a turn, a large change of width or height, and any layout not caused by the page's resize (a splitter, a setting, a theme), so text is drawn at its own size again after them. The range is measured from the scale last laid out, so small steps that add up to more lay out once they pass it. Why 0.85 to 1.15: a phone's status and navigation bars take 72 px of a Pixel 6's 915, which shrinks a part that takes the height (the Noether's keys) by about 10%, so the range holds them with room to spare; beyond about 15% the scaled text would differ visibly from text drawn at that size, and a margin or share of the room the layout's rules keep would be off.

What each app scales:

- **Noether** (Handheld and Tablet): the screen and the keys, each in its own box, each by the ratio of the plan's scale for the new page to the scale it was laid out at; so the result has the plan's sizes, as a layout would. In full screen the screen's height (its lines) follows the page, in its own pixels.
- **Cauchy** (Handheld and Tablet): the whole device in one box. On a phone, where the width sets the scale, a change of height changes only the screen's height (a property of one control); a graph, table or dialog on the screen is then drawn again to that height.
- **Scientific**: the calculator in one box. On a phone the width sets the scale and the keys stretch to the height; a change of height draws the calculator taller or shorter as laid out (scaled up and down only, as the stretch itself makes the keys taller), anything that changes the scale lays it out again.

Measured in desktop Chromium (Edge, headless, touch) at 412×860 ↔ 412×800, Handheld view, twelve resizes each, medians; "Python" is the app's resize handler with the update sent (`CASSIM: LAYOUT <ms>`), "drawn" the time from the resize to the last frame it caused (Noether, Cauchy), or until the lower part of the page last changed in screenshots (Scientific, whose display keeps drawing frames):

| App | Python before | Python after | Drawn before | Drawn after |
|---|---|---|---|---|
| Noether | 84 ms | 13 ms | 221 ms | 146 ms |
| Cauchy | 164 ms | 17 ms | 341 ms | 163 ms |
| Scientific | 146 ms | 48 ms | 328 ms | 303 ms (noisy) |

What is left of "drawn" is mostly Flutter laying out the whole page for its new size, which no app can avoid. A phone runs the Python several times slower, so it gains more. Scaled keys look as sharp as keys laid out at that size (Flutter draws the text at the scaled size, not a scaled picture); the Scientific app's text is a few per cent flatter while its height alone is scaled. Scaling the keys down beats leaving them as they were with the bottom row under the bars: every key stays on the page and can be pressed.

The page also reports what the browser offers at every resize (`index.html`'s `env` message: installed, a finger, the safe area). An app lays itself out again for that report only when what a layout depends on has changed (`cassim.app.fit.reported`), and leaves the size to its resize handler: the Noether and the Scientific app laid out again at every report, so each resize was laid out twice, and a resize held back for the system bars (8.5) was laid out anyway. While a resize is held for the bars, a layout for the report waits for the hold to end (8.5).

A box is kept for the app's life and given its content again at each layout (`Fitted.hold`). Flet 1.0 takes a control assigned in the place of one of its kind as that one (`Container.content = Column(...)` keeps the Column already there and copies the new one into it), so a reference to a control made at each layout can be to one no longer on the page, and later changes to it are lost: the Cauchy's screen, made afresh at each layout, did not change height until its frame was kept instead.

### 8.7 A foldable, and a phone on its side (Simon, 2026-12-16)

A calculator can draw its screen and its keys apart, each in its own part of the window, each as large as its part allows (`cassim.app.fold`: the Noether and the Cauchy; the Scientific app keeps one body, below). Two windows get this:

- **A foldable, half open.** Chrome and Edge report the window's parts either side of the fold, the viewport segments (the Viewport Segments API: `window.viewport.segments`, an array of `DOMRect`s, one for an unfolded or flat window, shipped in Chrome 138, [Chrome's announcement](https://developer.chrome.com/blog/viewport-segments-api-shipped), [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Viewport_segments_API), [the CSS Viewport draft](https://drafts.csswg.org/css-viewport/)), and its posture (the Device Posture API: `navigator.devicePosture.type`, `continuous` or `folded`, with a `change` event, Chrome 132, [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Device_Posture_API), [the W3C draft](https://w3c.github.io/device-posture/)). With two segments side by side (the book posture, the fold upright; `horizontal-viewport-segments: 2`) the screen fills the left one and the keys the right; with two one above the other (the laptop or tabletop posture; `vertical-viewport-segments: 2`) the screen is above and the keys below. Nothing is drawn across the fold: the two parts are the segments' rects, and the gap between them (the fold's width) is left bare. One segment (flat, or folded shut) is the window as before: Tablet view where it is tablet-sized, Handheld on a phone.
- **A phone on its side** (the shorter side under 600 px, landscape: a browser tab on a Pixel turned sideways, or the installed app with Turn with the phone on), in Tablet view (or in a lesson, which is in Handheld view): the screen at the left and the keys at the right, where Tablet view drew the whole calculator to the phone's height and its keys too small to use (Simon: "the keypad will need to be bigger to be usable"). The keys' part is as wide as the keys need at the phone's full height (their width over their height, times the height), at most half the width; the screen takes the rest.

**Which wins.** While there are two segments the calculator is split, and the menu shows it as Tablet view, whatever view it was in (a saved Start in of Computer or Tablet), unless a view was picked from the CASSim menu in this session (or named in the address, as the browser tests do), or the saved Start in is Handheld. With Tutorials on, the view stays Handheld (the only one Tutorials allows) and the calculator is split all the same, the lesson over the screen's part. The split follows the fold as it opens and closes. With two segments (Simon, 2026-12-16):

- **Tablet view** (the fold's own, or picked): the screen in one segment and the keys in the other, as above.
- **Handheld view** (picked, or the saved Start in): the calculator drawn whole in **one segment**, sized to it as on a phone (a segment is phone-sized when its shorter side is under 600 px), and the other segment left empty, the page's background, for a second app (Simon: "If we have phone mode on an open foldable it should go on one screen and leave the other free for a 2nd app"). Which segment (`fold.one_segment`, `fold.handheld_segment`): the left one of a book; of two one above the other, the one with more height, the top one when they are as tall (a laptop's top half is the screen a person faces; the bottom half lies flat, where a second app's keyboard would go). The rest of the page is the app's outer padding (`fold.outside`), so nothing is drawn across the fold. The Noether, the Cauchy and the Scientific app.
- **Computer view** (picked): drawn as usual, across the fold.

With Android's own split screen (two apps side by side, each in its own window) the browser's window has one segment and no fold, so the usual rules apply there with no change. On a phone on its side, choosing Handheld view gives the usual Handheld; turning the phone picks the view again (section 8.4), so the split comes back with Tablet view.

**The Scientific app: one body, in one segment (Simon, 2026-12-16).** Its display and keys on two bodies, one per segment, looked strange in the laptop posture ("very strange, not keen on that at all": a small display in the top half under the Tutorials box, a small keypad in the bottom half, much empty space), and in Tablet view Simon is "not keen on having the screen next to the keypad (unless the foldable is very small and has little vertical height)". So the Scientific app never splits across a fold: on two segments, in every view but Computer, its one body (display and keys together) is drawn in one segment, chosen as for Handheld view above and as large as that segment allows, and the Tutorials box, when shown, goes in the other segment instead of beside, below or over the calculator. Within that segment, or the whole window elsewhere, its display is above its keys, or beside them (at the left, the keys at the right, both on one body with the menu bar above) by **Settings ▸ View ▸ Display beside the keys**, kept with the app's preferences (`beside`):

| Choice | Tablet view (and a fold's) | Handheld view | Computer view |
|---|---|---|---|
| Automatic (default) | Beside only when stacked digit keys would be under 30 px tall | Above | As before |
| Always | Beside | Above | As before |
| Never | Above, however small the keys | Above | As before |

The 30 px is from the digit keys' heights stacked in the six keypads (`stacked_key`, the menu bar and margins taken off as the layout does): a phone on its side (915×412) 16 to 19 px; the 1100×390 half of a foldable in the laptop posture 15 to 17 px, an 884×532 half 22 to 25 px; a book's 540×800 half 34 to 39 px; a 1100×800 or 1280×800 tablet 33 to 38 px. So Automatic keeps the display above the keys on tablets and in a book's half, and puts it beside them on a phone on its side and in a laptop posture's short half. Beside, the fx-82's digit keys are 25 px on the phone on its side (28 px when its two parts were apart, with the menu bar over the display alone; one body puts the bar above both) and 23 px in the 1100×390 half. Handheld view is the calculator as it looks, so its display is always above the keys.

**Sizes.** The keys are sized as in Handheld view, as large as their part allows: the Noether's keypad and the Cauchy's hard keys and keypad keep their shape and fill the part's width or height. The screen: the Noether's is as wide as its part allows and as tall as the part, so it shows more lines, with the status line above it in its part; the Cauchy's glass is as wide as its part allows and its screen as tall (no shorter than its least, 360 device pixels), with CASSim's menus on its body's strip. The Tutorials box goes over the screen's part, never the keys'. The Scientific app with its display beside its keys: the keys as tall as the area under the menu bar allows, at most half its width, and taller still when the width holds them back (as on a phone upright); the title and display in the column at the left, scaled to its width (to at most half its height with the tutorials there), the tutorials under them unless they are in a foldable's other segment; no shadow, which would reach into a fold, and the phone's menu bar (no angle or display chips, no Tutorials button) in an area narrower than 560 px. In one segment the Scientific app's area is clipped to the segment. A split is laid out again at every resize (the scaling of section 8.6 is for the usual views), and on the page's report too when its segments change, which a fold can do with no resize.

**Measured** (Edge 159, headless, 915×412 with touch, the digit keys' heights from the accessibility nodes): the Noether's 32 px in Tablet view before, 34 px split (its keypad is 11 keys tall, so a 412 px phone allows no more); the Cauchy's 21 px before, 42 px split; the Scientific app's 19 px before, 28 px with its display and keys on two bodies, and 25 px as one body with the menu bar above both (its keys are 10 rows tall). On a 1100×800 foldable the Scientific app's digit keys measured 39 px stacked in a book's left segment and 23 px beside the display in the laptop posture's top segment (Edge 159, the same way, 2026-12-16). The page's script sends `segments` (each `x`, `y`, `width`, `height`) and `posture` in its `env` message, again on a resize, on a change of either media feature and on the posture's `change`; the app's `Bridge` keeps them, `BrowserOffers` carries them, and `cassim.app.fit.reported` counts them, so a fold with no resize lays the app out again. A report whose segments do not fit the page Flet reports (one from before a resize) is ignored until the next.

**Testing without a foldable.** Chromium's DevTools protocol emulates one: a display feature (`orientation`, `offset`, `maskLength`) given to `Emulation.setDeviceMetricsOverride` makes two segments, and `Emulation.setDevicePostureOverride` the posture once the page has loaded ([the protocol](https://chromedevtools.github.io/devtools-protocol/tot/Emulation/)). The standalone `Emulation.setDisplayFeaturesOverride` changed nothing in Edge 159 with Playwright's viewport in place, and a fold changed by DevTools changes the segments with no resize. `tests/e2e/test_fold_browser.py` checks the Noether and the Cauchy split in both postures, the Scientific app's one body in one segment (display above the keys on a book, beside them in a laptop's half), Handheld view picked on a book in the left segment with the right one bare (all three), the fold with no resize, a phone on its side and a tap on its keys. Not checked on a real foldable or the Android emulator: whether a real fold's resize and the page's report arrive in either order without a wrong layout between them, CASSim's own dialogs (a Flet dialog is centred on the window, so on a book-posture foldable it lies across the fold), and the keys' size in the hand.

**Cauchy on a tabletop fold (Simon, 2026-12-16).** With the segments one above the other, the Cauchy's screen fills the top segment and its keys are at the right of the bottom one, with the room at their left kept for the soft keyboard (section 8.8), open or not, so the keys stay the same size and in the same place when it opens. Nothing is drawn across the fold.

### 8.8 The Cauchy's soft keyboard by the keys (Simon, 2026-12-16)

Simon: "With Cauchy in tablet mode, I was thinking of having the catalog that opens when you press the "Keyboard" button opening above the keypad, so the screen remains uncovered. It is a toggle button, so maybe we give it three states?" On the ClassPad the Keyboard key shows or hides the soft keyboard over the lower part of the screen. Where the layout has room for it off the screen, the key goes round three states: **closed → on the screen (as on the device) → by the keys → closed**; where it has none, it shows and hides it on the screen, as on the device. Closing it from either place (the key, or Back, section 8.5) leaves it to open on the screen next time.

- **Where there is room** is measured (`classpad.ui.skin.keyboard_room`), not read from the view's name, and the keyboard's keys must be at least as big as on the screen. *Above the keys*: in Tablet view the keys are beside the glass and the glass is taller than the keys and the keyboard together, so the keys stay where they were and the keyboard sits in the room above them; on a book-posture fold, with the keys beside the screen, the keys' part holds the keys and the keyboard at no less than the screen's scale (the keys get smaller while it is there). *Beside the keys*: on a tabletop fold, at the keys' left in the bottom segment (section 8.7; reserving that room costs the keys little: on a 1100×800 window folded across the middle their scale is 1.58 instead of 1.64). *None*: Handheld view (the keys are under the screen), Computer view (its keyboard is under the entry line, shown and hidden as before) and **a phone on its side** (the split that is not a fold): there the room above the keys shrank them while the keyboard was in it (on a 915×412 phone their scale went from 1.33 to 1.00 against the screen's 0.92, a keypad key about 26 px tall instead of 34), so the key keeps the device's two states, closed and on the screen, and the keys keep their size (Simon, 2026-12-16).
- **The cycle keeps the on-screen state first**, on a tabletop fold too, though the screen has its segment to itself: the key then does the same thing in every layout, and a dialog on the screen still has its keyboard just under it, as on the device.
- **By the keys the screen is uncovered**: the work area, a graph, a table, a spreadsheet's grid and a dialog on the screen take its full height, as when the keyboard is closed; the Tutorials box over the screen goes down to the status bar.
- **The Keyboard key shows the state**: lit (the theme's `ctrl_on` colours) while the keyboard is open, with a small ▲ when it is above the keys or ◀ when it is beside them, and its tooltip says where it is and what a press does ("Soft keyboard on the screen: press to move it above the keys").
- **For the session only**: the place stays while the layout changes (Handheld view puts an open keyboard on the screen; back in Tablet view it is by the keys again) and is not saved.
- **Tested** by `tests/devices/classpad/test_classpad_keyboard_place.py` (the cycle in each layout, where the keyboard is drawn, Back, typing in both places, nothing across a tabletop fold) and `tests/e2e/test_cauchy_keyboard_browser.py` (the three states at 1280×800 and on a tabletop fold at 1100×800, the two states at 915×412 with the keys' size kept). Playwright's `page.screenshot` puts its own viewport back and so drops a fold emulated through DevTools (one segment after it, and the same override sent again did not bring it back), so that test takes its screenshots with `Page.captureScreenshot`.
- **Not checked on a device**: the sizes in the hand, on a tablet and on a real foldable.

### 8.9 Pseudocode & Python on a phone on its side (Simon, 2026-12-18)

On a phone on its side (the shorter side under 600 px, landscape, with the two columns side by side: Tablet view, `pseudocode.ui.app.runs_in_top_bar`) the Pixel 6's 412 px left the Console under the Code pane and the Trace Table under the run controls, off the bottom with no way to reach them. There:

- **Run, First, Back, Step and Last go up into the top bar**, Run lined up with the right column's left edge (Simon, Pixel 6, 2026-12-18), or just after √π where the left column is too narrow for that (with Stop in Run's place during a run); the step slider, with the busy ring and the step count, heads the right column instead. The top bar scrolls sideways if a narrower phone cannot hold it all.
- **The Code and Trace Table panes are fitted to the height** under the top bar (`fitted_heights`): Code over the collapsed Console's title, the Trace Table under the slider and the collapsed Symbols, never under 160 px. They are fitted again when the height changes (a pane dragged by hand keeps its height until then), and given back their heights when the phone stands up.
- **Each column scrolls by itself** when what is open does not fit (an opened Console or Symbols), in every two-column layout; a column that fits does not scroll, so a computer's layout is as before. A drag on the editor or the trace table scrolls them; a drag on a pane's title or the gaps scrolls the column (a mouse wheel too).

Upright, and on a computer or tablet, the run controls stay at the head of the right column.

## 9. Dialogs and wording

### 9.1 Dialog buttons (Material 3)

- Actions are text buttons at the bottom right. The confirming action is last (rightmost) and the dismissive action (Cancel) comes just before it. A third, neutral action (Reset preset) goes at the left.
- The confirming button's label is the verb for what happens: Save, Replace, Delete, Discard, Reload, Open, Copy link. A notice with one button uses OK. A read-only panel (Keyboard shortcuts, About) uses Close.
- Change `Shell.confirm` and `Shell.notice` once, and every app follows.
- A dialog whose content can be taller than a phone's screen (Settings, Document settings) is `scrollable`: its content scrolls and the actions stay below it, never drawn over (Simon's tester, Pixel 6 at 412×860, 2026-12-16: the Spare engine's explanation lay over Cancel and OK). Its words wrap inside the content's width (about 284 px on a 412 px screen): a checkbox's label is a `Text` given a width, not a bare string, which runs off the edge.

### 9.2 Words

| Rule | Do | Not |
|---|---|---|
| Sentence case everywhere: CASSim's labels, titles, notices, and the device menus' labels | Save as…, New document, Settings & status, Check for updates | Save As…, Check for Updates |
| Ellipsis when the item opens a dialog that asks for something more | Settings…, Open…, Uninstall CASSim… | Settings, Open Document |
| Write menu paths with ▸ | Doc ▸ Export file… | Doc > File > Save to file |
| A confirmation title is a question | Reset all?, Replace saved program? | Reset all |
| Names go in curly quotes | Delete “Quadratics”? | Delete "Quadratics"? |
| Say where things are kept the same way everywhere | Saved in this app, on this device. | Saved in this browser. |
| A dialog's title matches the item that opened it | Settings… opens "Settings" | Handheld Setup… opens "System Settings" |
| A command CASSim does not do yet | Greyed, with the hint "Not in CASSim yet" | Hidden |
| Shortcuts: each key capitalised, joined with + | Ctrl+O, Alt+Shift+C | ctrl+O |
| Menu hints: a keyboard shortcut sits beside its item, in the hint colour, the keys of a menu in one column (`cassim_menu.with_key`: Flet 1.0.5 draws no `MenuItemButton.trailing`, so they had never shown until 2026-12-20); an app may name them only in Computer view (`AppMenu.keys`, Pseudocode) and names F1 by Help only where F1 opens it (`AppMenu.help_key`); any other hint (a command's syntax, "Not in CASSim yet") goes in the line under the menu for the highlighted item, in every view | Normal Pdf… with normPdf(XVal,μ,σ) under the menu | the syntax beside each item, widening the menu past the screen |
| A menu drawn on a calculator's own screen (Scientific's SETUP, FSE, TAB…) is explained by an ⓘ beside the calculator's name while it is open, which opens the notice dialog (2026-12-13) | ⓘ, then "Norm 1 and Norm 2 both show…" | the explanation written on the calculator's screen |
| The product name comes from `about.product_name()` | About CASSimᵝ… on the testing site | A literal "About CASSim…"; the page title "CASSim-pseudocode" |

Sentence case changes only the capital letters of a device menu's labels. Their words, order and numbering still follow the device. Command names keep their spelling (`completeSquare`, `solve`).

### 9.3 Shared dialogs

These come from `cassim.app` (`saved.py`, `shell.py`, `warning.py`):

- Open, Save as, Replace, Delete, Discard changes and Saved
- Import, Export and Share link
- About, Warning, Check for updates, Install (the steps in Safari) and Uninstall

The app supplies only its noun ("document", "program", "calculation") and its file types.

### 9.4 Doc menu

**Sections, in this order:**

1. **Document:** New, Open…, Save, Save as…
2. **Files:** Import file…, Export file…, Share link…
3. **The app's own sections**, such as Examples ▸, or the Nspire's Edit and Settings & status
4. **Clear:** Reset all…, only where the app has settings or memory to clear (Scientific)

**What New does:** the Nspire opens a new document. Pseudocode opens a blank program. Scientific clears the calculation and keeps the settings, unlike Reset all.

**Asking first:** New, Open, Import and an example all ask "Discard changes?" first when the work is unsaved.

**Device Doc menus:** a CAS calculator with its own Doc menu (the Nspire now, ClassPad and Prime later) keeps the device's sections and numbers. CASSim's Import file…, Export file… and Share link… go at the end of its File section.

### 9.5 Running code

The Pseudocode & Python runner is sandboxed, so Run runs at once, with no permission prompt (decision 0040). No user code runs as Python: a Pseudocode program, a Python program (translated to pseudocode first) and a Console line all go through CASSim's own interpreter. Code that arrives from Open, Import, an example or a share link never runs by itself: it waits for Run. Stop must end a run within 1 s.

### 9.6 A calculator's dialogs on its screen (decision 0047, Simon 2026-12-05)

In Handheld and Tablet views a calculator's own dialogs (a menu command's dialog, Document settings, Window settings, Table settings and the rest) open inside the device's screen, over the page, as on the handheld; in Computer view they are Flet `AlertDialog`s as in section 9.1. CASSim's own dialogs (Settings, Appearance, Open, Save as, the questions) stay Flet's in every view.

- **One implementation for every device.** `cassim.device.screen_form.ScreenForm` is the dialog as data: its boxes (the `Field`s a `Wizard` has: text, choice or toggle), their values, the focus, the text cursor and the message of a box that will not do; keys arrive as the device's `Binding`s and the buttons call back to the owner. `cassim.app.screen_form.draw` draws it from the shared theme: the title in the accent, a row per box (label, then box), the message in `dialog_problem_text` straight under the rows, the buttons at the foot in the device's order (the Nspire's OK, Cancel; Calculate first in a live dialog). It is sized to the screen (300 screen pixels wide when there is room). Every part has a fixed height (`measure`), so the dialog is as tall as its parts, with no blank above the message (Simon, 2026-12-05).
- **Scrolling (Simon, 2026-12-05).** When the rows do not fit, they scroll by CASSim's own arithmetic inside a clipped window, following the focus and keeping their place at every redraw (a key typed in a low box of the Finance Solver had sent them back to the top). A scroll bar at the right shows where they are, with ▲ and ▼ at its ends as on the handheld: a tap steps a row; a drag on the rows and the mouse wheel move them too.
- **Choice boxes (Simon's choice, 2026-12-05).** A choice box shows ▾ (▴ while open). One tap opens its list; a tap on an option sets it and closes the list. The open list lies over the rows below the box, never pushing them down, or over the rows above when there is more room there; it keeps inside the screen, scrolls when long and opens with the chosen option in view. Its options are the screen's text on the screen's ground, the chosen one in the accent: 4.5:1 or more in every theme. The keypad route is unchanged: ▲ ▼ (◀ ▶) change the value, and Enter or Esc close an open list. An option the device has and CASSim has not built yet (a `Field`'s `greyed`, such as the ClassPad's χ² tests and ANOVAs in Calc ▸ Test) keeps its place in the list, greyed in `menu_disabled`, as principle 2 asks (Simon, 2026-12-15): a tap on it does nothing and the arrows pass over it. In Computer view the drop-down has it disabled.
- **No system keyboard.** The boxes are drawn, not Flutter text fields, so nothing takes the browser's focus and a phone or tablet keeps its keyboard down. The device's keypad and the computer's keyboard type into the focused box. A small keyboard button at the dialog's foot turns the focused text box into a text field for the system keyboard, until it is pressed again; it is never on by itself, and it is greyed while the focus is not in a text box. It is on every touch screen's dialog, whatever has the focus (Simon, 2026-12-05: drawn only while a text box had the focus, he saw none), and not on a computer, whose own keyboard types into the boxes (Simon, 2026-12-05).
- **Keys.** Tab and shift+Tab go round the boxes and the buttons; the focus arriving at a text box selects its text, so typing replaces it; ◀ ▶ Home End move the cursor; del and Delete delete; clear empties the box; ▲ ▼ (and ◀ ▶ on a choice) change a choice box, ▲ ▼ move between text boxes; space flips a toggle; Enter is OK, or the focused button, or Calculate in a live dialog's box; Esc closes an open choice list, else is Cancel (or back to the dialog before, where there is one). A tap focuses a box (on a choice box it also opens the list), and a tap on an option picks it. The dialog is modal: a tap outside it does nothing.
- **What does not change.** Each dialog's boxes, defaults, checks and what OK pastes or sets are the same as in Computer view; only where it is drawn and how it is typed into differ.
- **Devices.** The Nspire draws it over the page under the screen's title bar. The ClassPad (decision 0047 item 10, SDD-16 section 5.3) draws it over the menu bar, toolbar and work area, above the soft keyboard, with OK, Cancel (and View Window's Default) in its order; its EXE goes on to the next box, as the device's does. A lesson's target in the dialog (the box a step fills, then OK) can be ringed in the lesson's colour (`Look.glow`): the ClassPad's lessons do this, the Nspire's do not.

### 9.7 CASSim extras (Simon, 2026-12-29)

A feature that the calculator does not have is a **CASSim extra**, and says so, so that a student does not look for it on their own calculator:

- its menu item, or the submenu that holds only extras, has the **CASSim** tag (`extra=True` on `MenuItem` or `Choice`; drawn by `cassim.app.extras.tag`), with "A CASSim extra: not on the …" as its tooltip or the menu's foot;
- its dialog says the same in its message. A page has no tag: where it was chosen is enough (Simon, 2026-12-29);
- the wiki page `CASSim-extras.md` lists it, with what the calculator does instead. `tests/test_extras.py` fails when a tagged item is not there.

The CASSim and Doc menu bars, Tutorials, themes and views are CASSim's own in every app and are not tagged. A small change in how a device feature behaves is not an extra: it goes in `deliberate-differences.md`.

## 10. Where the code differs (2026-11-26)

Paths are under `src/cassim/`; line numbers are approximate. The list is ordered by what to fix first. A row is deleted when its gap is closed, so the numbers are not consecutive.

| # | Gap | Where | Change |
|---|---|---|---|
| 17 | Two sets of colours are not tokens yet: the cursor bar the editor writes into its LaTeX and the maths selection's defaults (`COLOURS_LEFT` in `tests/test_interface_rules.py`) | `device/editor.py`, `app/math_canvas.py` | Pass the theme's `accent` and `selection` to the editor's LaTeX. (The frame round the code editor has a light `code_background` in the Light preset since 2026-12-18.) |

## 11. Checklist for a new extra

Before a CASSim-own feature, panel or app merges, check that the items below hold. Three of them are tested for every app (`tests/test_interface_rules.py`): labels in sentence case, Cancel before the confirming button, and no new literal colours. Each has a frozen list of what does not follow it yet, which may only shrink; the test prints the fix for a label (`sentence()`).

- [ ] Its menu items are in the right section of the CASSim or Doc menu, in sentence case, with an ellipsis if they open a dialog, and greyed (not hidden) when they can't be used.
- [ ] It uses the shell's menus, dialogs, Open and Save, theme, update and size helpers, and adds none of its own.
- [ ] Every colour comes from a theme token. A new token has a value in every preset and a contrast test.
- [ ] It works in each view the app has (Computer, Tablet, Handheld), by touch, at phone size (360 px wide, in both orientations; NFR-PORT-003).
- [ ] Its toggles and choices use the kinds in section 6, and its remembered states fit the table there.
- [ ] It asks before discarding work.
- [ ] What it opens over the app (a dialog, a menu, a panel over the device) closes with Back (section 8.5): through the shell's dialogs or a `SubmenuButton`, or the app's `close_topmost`.
- [ ] It can be reached by keyboard, with a visible focus ring. Any gaps are listed in `docs/accessibility.md`.
- [ ] Its help page in `docs/wiki/` and this document are updated in the same change.
