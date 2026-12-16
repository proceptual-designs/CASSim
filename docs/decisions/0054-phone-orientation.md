# 0054: A phone's installed app stays upright, unless Turn with the phone is on

Status: accepted 2026-12-16 (Simon). Requirements: FR-DEV-003, FR-DEV-004, NFR-PORT-003. Follows 0013 (the phone size) and SDD-15 section 8.4.

## Context

A phone turned on its side has switched every app to Tablet view since the views were built (SDD-15 section 8.4). In the installed app that is rarely what a student wants: the phone turns in a hand or on a desk, and the calculator they were using is replaced by another view. Chrome on Android lets a page lock its orientation (`screen.orientation.lock`), but only when it is the installed app or fullscreen; in a tab it refuses. Safari has no lock. A foldable is a phone folded and a tablet unfolded, so the choice has to be made again when its size changes.

## Decision

1. **Phones are locked upright in the installed app and a fullscreen tab.** A phone is a screen whose shorter side is under 600 CSS px (`sizes.PHONE_SIDE`). The page decides again on every resize and on entering or leaving fullscreen: a phone in the installed app (display mode standalone, fullscreen or minimal-ui) or in a fullscreen tab is locked to portrait; anything else is unlocked. A refused lock is ignored silently and tried again at the next resize.
2. **The page does it, the app tells it the setting.** The page script (`ORIENTATION_SCRIPT` in `tools/publish.py`) has `screen.orientation` and the sizes at once, before the app has loaded, so a launch is upright from its first frame. The app sends the setting (`{op: "orientation", turn}`, `Bridge.orientation`) when it starts and when it changes; the page keeps a copy in localStorage (`cassim-turn-with-phone`) for the next start. The page measures the screen, not the window, so a tablet's on-screen keyboard, which makes the window short, never locks it.
3. **A browser tab is unchanged.** It cannot be locked, so a phone on its side shows Tablet view, as before.
4. **Turn with the phone.** A switch at the bottom of every app's CASSim Settings dialog (after Spare engine where that is shown; Cauchy's Settings… holds only these), off by default, with the line "Off keeps the installed app upright on a phone. On lets it turn, with Tablet view in landscape." On unlocks at once, and landscape shows Tablet view again. It is kept for every app (`cassim.turn_with_phone`). It is greyed in the desktop app and where the window is not phone-sized (tablets, unfolded foldables, Chromebooks, computers), where it changes nothing; it is open in a phone's browser tab, where it changes nothing yet, so it can be set before installing.
5. **Tablets, Chromebooks, computers, iPhones and iPads are unchanged.** The view rules in `cassim.app.sizes` are not changed: a locked phone never turns, so it stays in Handheld view.

## Consequences

- The manifest keeps no `orientation`: a manifest lock would also lock a tablet and an unfolded foldable.
- Only a real phone shows the lock working; the browser tests replace `screen.orientation` and check the page's choices (`tests/e2e/test_orientation_browser.py`).
