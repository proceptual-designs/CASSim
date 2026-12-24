# Accessibility

NFR-USE-002 (Should) asks for keyboard-only operation in Computer mode and visible focus, and for every gap to be recorded here and stubbed, not skipped. This file lists what is known on 2026-11-08. Nothing here has been tested with a screen reader or an accessibility checker; "not checked" means exactly that.

## What exists

| Area | State |
|---|---|
| Keyboard in Computer mode | Entry, menus (F2, F4, numbers, arrows, Enter, Esc), pages, undo and redo, copy and paste work from the keyboard (`devices/nspire/keymap.py`, `docs/user` and the wiki's Keys page). The toolbar chips, sidebar buttons and dialogs are Flet controls; whether each can be reached and used with Tab alone is **not checked**. |
| Computer columns | The < and > on each resize bar move the columns and take no keyboard focus (Tab and Enter are calculator keys); Settings has one option, “Column headers and buttons (Computer view only)”, that makes them buttons, adds resize buttons and puts a header on each column for dragging it by its name (Simon, 2026-12-05: the two options were one). The option is saved; Tab-only operation and screen-reader labels remain **not checked**. |
| Nspire handheld keys and screen | Keypad keys and the screen's tappable parts (page number, status words, menu rows, error box, sorter buttons) are deliberately not focusable, as in CASSim Scientific: Tab and Enter are calculator keys, and Tab landing on a key made Enter press it too (`cassim.app.press`, pixel-6-results P2). They keep a button role and their tooltips, and dim while pressed. Every key is also on the computer keyboard. Screen-reader use is **not checked**. |
| ClassPad entry line | With template input the entry line is a drawing typed into with the page's own keys, so the EXE, Cancel, Keyboard and New entry buttons take no keyboard focus (`cassim.app.press`): Enter or Space would press a focused button as well as reaching the line. EXE is Enter, New entry is Esc and Cancel is the Clear key; Keyboard has no key of its own yet. Line input gives a text field. Screen-reader use is **not checked**. |
| Text size | Maths size and Zoom (50 to 200%) in Handheld Setup, saved per device. Interface text follows Zoom. The browser's own zoom also works. |
| Touch targets | Handheld keys are sized by the layout code to fit the window; the smallest size on a 360 px phone is **not measured** (NFR-PORT-003 is tested for fit, not target size). |
| Tooltips | Keys, status items and the splitter have tooltips (`devices/nspire/ui/keypad.py`, `views.py`). |
| CASSim Scientific | Every keypad key can be pressed from the keyboard (SDD-14 section 4.1; CASSim ▸ Keyboard shortcuts); keys carry a tooltip with their spoken name and shortcut, and a `Semantics` label and button role. The keys are deliberately not focusable (Tab must not land on a key that Enter would also press), so Tab reaches only the menus and panel buttons. The calculator scales to the window (0.7× to 1.3×). Three themes, including Classroom high contrast; the SHIFT and ALPHA legends on the dark body were lightened for contrast. Contrast ratios, the LCD's natural-display text for screen readers, and Tab order are **not checked**. |
| Theme | Dark, Light and High contrast presets are selectable in CASSim ▸ Appearance… on Home and in every app (and in the Nspire's Handheld Setup), and the choice applies everywhere. Individual colours can be edited per preset and reset; user-edited colours can reduce contrast. Theme-file import and export remain unbuilt (FR-THEME-002). |

## Known gaps

| Gap | Why | Stub or next step |
|---|---|---|
| **Screen readers** | Flet draws to a canvas (CanvasKit). Flutter web adds an accessibility tree only when asked, and CASSim sets no semantic labels. The maths is drawn from LaTeX, so no text equivalent exists for results. | Add `Semantics` labels to keys, menus and the toolbar; give every result a plain-text label from the engine's text form (`to_ascii`). Test with NVDA and VoiceOver. |
| **Visible focus** | The page has one key listener (`autofocus=True`); the entry line shows a cursor, but menu rows and dialog fields use Flet's defaults, which are not checked against the dark theme. | Check focus rings on every control; add a focus style to `Theme`. |
| **Contrast** | NFR-USE-003 asks for WCAG AA. Automated checks cover keypad text, its context-menu icon, selected modifier states, highlighted outlines, and selected sidebar/menu colours in the three default presets. The remaining app surfaces and custom colours have not been comprehensively checked; in Dark the dark keys still have low-contrast boundaries against the background. | Audit all other controls, dialog, sheet, graph and page colours; check on real devices, including the small keypad legend. Custom colours carry a contrast warning. |
| **Colour as the only signal** | Status (Rad/Deg, Auto/Approx) is text. An active Ctrl or Shift also has a dot beside its name, and the context-menu icon has a tooltip. The different secondary layers still rely on colour and the modifier's position to identify them. | Review the layers and other states without colour, and add text or shape cues where needed. |
| **Reduced motion** | Not checked; the app has few animations. | Review when the graph pages arrive. |
| **Reading order and headings** | Not applicable to a canvas; follows from the semantics work above. | As above. |
| **The help site** | Plain HTML built from `docs/wiki/` (`tools.wiki_site`): headings, lists, tables, a labelled navigation, light and dark colours. Contrast has not been measured. | Measure contrast with the app's themes. |
| **Sliders (Flet/Flutter web)** | Any Flet slider (the Pseudocode trace scrubber) adds an empty, full-window node to Flutter's accessibility tree that takes pointer events (found 2026-12-01; a bare Flet page with a button and a slider shows it). A mouse or touch click still reaches the app; a screen reader's tap may not. The browser tests let such nodes pass clicks through (`tests/e2e/conftest.py`). | Check with a screen reader; report it to Flet if it holds, or replace the slider with a control of our own. |
| **Typing after a tap (Noether, touch devices)** | Fixed 2026-12-24: with the accessibility tree on, typing after a tap did nothing, because the hidden text box had no opacity and Flutter leaves such a control out of the tree. A browser test covers it (`tests/e2e/test_storage_and_typing_browser.py`). | Check with TalkBack, VoiceOver and ChromeVox. |
| **Trace table cells (Pseudocode & Python)** | A cell's text can be selected, and in Flet's web build such text is an unnamed, disabled box in the accessibility tree, so a screen reader finds the rows but not what they say (found 2026-12-24). | Give each row one label (line, changes, calculation), or name the cells. |
| **Icon buttons' names** | In Flet's web build a bare icon button's tooltip does not name it in the accessibility tree; in its own semantics container it does. The Pseudocode panes' expand and collapse buttons are wrapped ("Expand Symbols"); other icon buttons are not yet. | Wrap the other icon buttons the same way, or give them a label. |

## Rule for new work

A new control gets a tooltip or label, can be reached from the keyboard in Computer mode, and its colours come from `Theme`. A new gap goes in the table above in the same commit.
