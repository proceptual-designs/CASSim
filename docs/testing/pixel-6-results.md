# Pixel 6 run, 2026-11-29

A Pixel 6 (Android 17, Chrome 158) driven from Windows over wireless adb, after the v0.2.2 release.
It covered the corpus in the phone's own Pyodide, the browser flows, start-up times, rotation,
and the installed app's full screen and cutout. Summary row in `browsers.md`.

## How it was run

- **Device:** reached with `adb connect` over wireless debugging. Chrome's DevTools socket was
  forwarded to the PC (`adb forward tcp:9222 localabstract:chrome_devtools_remote`), and a local
  build was served to the phone with `adb reverse tcp:8765 tcp:8765`.
- **Chrome DevTools MCP (added 2026-11-30, not yet used on the phone):** `.mcp.json` has two
  servers for Claude Code. `chrome-devtools` starts its own Chrome on the PC with a
  throwaway profile; `chrome-devtools-phone` attaches to `http://127.0.0.1:9222`, which is
  the phone's Chrome once the forward above is in place. They are for performance traces
  and reading the console and network. Both run with no usage statistics and no lookups
  of real-user data (NFR: no telemetry). CASSim is drawn on a canvas, so their tools
  that find things by page element do not apply, and real touches still go through `adb`.
- **Driving Chrome:** Playwright's `connect_over_cdp` hung while attaching to the phone's frozen
  background tabs. A small DevTools client drove a single tab instead, which it opened with
  `am start`. Chrome refuses `/json/new` while an installed web app is in front.
- **Keys:** sent with `Input.dispatchKeyEvent`, as a hardware keyboard sends them. Each key's down
  and up went in one batch, so link latency could not make a key look held.
- **Corpus:** a page in the local build booted Pyodide, unpacked `cassim.zip` as the engine worker
  does, and ran `tools/replay.py` over `corpus/seed` one case at a time.
- **Screen checks:** real taps (`adb shell input tap`), with screenshots taken every 0.5 s by
  `adb exec-out screencap`.
- **Afterwards:** every setting that was changed was put back (rotation, Avoid cutout).

## Results

| Check | Result |
|---|---|
| Corpus, 363 cases, in the phone's Pyodide | 337 pass, 0 crash: the same outcome as CPython on the PC for every case. The 26 that fail are all `xfail` or `pending`. 238 s in all (PC 135 s). |
| Start-up, local build in a tab | First visit (storage cleared): 14 to 19 s until Enter works, and 9 to 11 s until Python is running. Return visit: 9.5 s until Enter works. |
| Calculator flows, 5 (`corpus/flows/exam.yaml`) | All pass. |
| Spreadsheet flows, 2 (`corpus/flows/data-pages.yaml`) | Both fail (P2, P3). |
| Installed app (testing site), portrait | Draws to the top edge and keeps the middle of the title bar clear of the camera. |
| Rotation, installed app | The new layout is drawn about 0.6 s after the turn, in both directions. |
| Avoid cutout | On: portrait moves below the camera, and the layout settles in about 1 s after a turn, with one half-drawn frame at about 0.6 s (P5). Landscape keeps the camera side clear either way. |
| Menu ticks | An empty box in place of ✓ (P1). |
| Fullscreen in a Chrome tab | Not run. |

## Issues

**P1. ✓ drew as an empty box (fixed on `fix/pixel-findings`).** This affected the CASSim menu's
Keypad and Avoid cutout items. The tick was left to Flutter's own font fallback, which found no
glyph on the phone. The Nspire menus, the shared menu bar and the Scientific tutorial list now
draw ✓ in the bundled Noto Sans Symbols 2. Desktop Chromium did not show the problem, so check it
on the phone again.

**P2. Tab moves Flutter's keyboard focus as well as acting as the calculator's Tab key (fixed on
`fix/tab-focus`, 2026-11-30; check on the phone).** It also happens in desktop Chromium at
411 × 784, in Handheld view.

- **Fix (Simon chose the second option below):**
  - Keypad keys and the tappable parts of the handheld screen are wrapped in a GestureDetector, which is not focusable. That covers the page number, the status words, menu rows and cells, the error box and the sorter's buttons. They dim while pressed in place of the ink ripple (`cassim.app.press`).
  - The hidden box is in the toolbar only when the on-screen keyboard is in use, and `on_key` leaves keys to it only then.
  - Computer view's toolbar and sidebar keep their focusable buttons.
- **Why not stop Tab itself:** Flet's page key handler always tells Flutter the key was not handled, and Python hears of the key only afterwards (`page.dart` in flet 1.0.5). Stopping Tab needs Dart: a Flutter extension and `flet build web` instead of `flet publish` (decision 0018).
- **Test:** `tests/e2e/test_tab_focus_browser.py` taps 8, presses Tab, then types `+3` and Enter, then calculates again. Before the fix the 8 was lost, then Enter opened the page sorter.

- **Repro:** on a Data & Statistics page, Tab opens Choose X List and Enter does nothing. The
  on-screen enter key works.
- **First cause:** Tab puts the focus in the hidden text box (`sink`). That box is only meant to
  open the on-screen keyboard in Computer view on a touch screen, but it is in the toolbar in
  every view. `on_key` then ignores Enter, leaving it to the box, and the box never submits.
- **Second cause:** with the box out of the toolbar, Tab focuses the first keypad key (sorter ▲)
  instead. Enter then reaches the app and also presses that key, so Choose X List takes the
  list and the page sorter opens.
- **Why it focuses:** keypad keys are Containers with `ink=True`, which Flutter makes focusable,
  and Flet gives no way to keep a control out of the Tab order.
- **Computer view:** the flows pass there because Tab lands on a sidebar control first, which
  is luck, not design.

Options:
- `ink=False` on keypad keys, as the column arrows already do. This loses the tap ripple, which
  is the only press feedback on a touch screen.
- Give press feedback another way (for example, `on_tap_down` sets a pressed colour), then use
  `ink=False`.
- Accept it: Tab with a hardware keyboard in Handheld view is rare.

Whatever is chosen, the box should only be in the toolbar when `soft_keyboard` is true, and
`on_key` should drop keys for the box only then.

**P3. The live-plot flow's formula landed in column B's name cell on the phone (open).** In
`general-sheet-and-live-plot`, the keys `Right Up Up Up Up` from A4 ended one row too high, and
`=a[]*2` was rightly refused there ("Cannot accept change: Invalid input").

- **Logs:** they showed B4 and then no SHEET line for any of the four Ups.
- **Not reproduced:** the same keys sent alone, slowly or 60 ms apart, ended at B= every time
  (3 runs), and desktop Chromium at the phone's size gets past this step.
- **Likely cause:** timing, related to the typeahead fix in PR #5. It needs the flow re-run on
  the phone once P2 is settled.

**P4. Two corpus cases are very slow on the phone (open).** The rest are under 5 s; these may
need a time limit, or a faster method.

| Case | Phone | PC |
|---|---|---|
| `papers.mm2021e2.p6-1.fmin-periodic` | 188 s | 105 s |
| `papers.mm2021e2.p4-1.solve-quotient-of-exponentials` | 25 s | 18 s |

**P5. One half-drawn frame after rotation with Avoid cutout on (minor, open).** About 0.6 s after
turning to portrait, the screen had its new size but the keypad was not yet drawn. It was
complete by 0.95 s.

**P7. Pinch and zoom on a graph were very slow on the phone (Simon; fixed on
`fix/pixel-findings`, check on the phone).**

- **Cause:** every gesture step, one every 16 ms, ran a full refresh. That rebuilt the entry line
  with its typeset maths, the keypad, a new plot stack and canvases, and typeset each curve label
  again.
- **Fix:** a step now only moves the window. One redraw is queued at a time, as the splitter drag
  does, and it draws the plot alone. The canvases and labels are kept, so a step sends new
  points and label positions only.
- **Measured:** 40 wheel-zoom steps on a 411 × 784 page with the CPU slowed 4×, in headless
  Chromium, now get through in about 4 s (8 s before).
- **Still slow on the phone (Simon, the same day), and what was then found.** Timed with touch
  events on a phone-sized page (GPU on, CPU slowed 4×), 60 pan moves took 4.6 s whatever each
  redraw sent, even a transform alone: the cost was the trip to Python and back for every step,
  and Flutter repainting the whole screen, keypad included, for each frame.
- **Second fix.** Two changes, measured the same way:
  - *Repaint boundaries* round the Handheld and Tablet screen and keypad (`cassim.app.repaint`),
    so each repaints alone: typing 30 digits 2.8 s to 2.0 s, the pan 5.3 s to 4.0 s.
  - *The page moves the plot itself during a pan or pinch* (an `InteractiveViewer` round the
    drawing, in repaint boundaries of its own). Python makes no redraw while the fingers are
    down; on release it works out the window from where the gesture started, its last focal
    point and its scale, and draws once in full on a fresh viewer. The pan: 2.8 s at 44 to 51
    frames a second, against about 10 redraws a second before (2.2 s with nothing moving). The
    full drawing lands where the picture was. While a pinch goes the picture is a scaled copy,
    so lines and labels look thick or thin until release.
  - Axes, curve labels, text and kept points have transparent handles above the viewer, so a
    drag that starts on one is still theirs. The wheel is the viewer's and zooms as before.
- **On the phone (Simon, 2026-11-30):** a flick stops quickly, but the plot often jumped on
  release, the axes stopped short of the plot's edges after a drag or a resize, a drag still
  paused now and then, an axis was missed more often than not, and the text was too small.
- **Third fix (2026-11-30).**
  - *The jump and the short axes were one fault.* The drawing after a gesture goes on a new
    viewer, so that it comes with no transform. Flet takes a control that equals the one it
    replaces, field for field, as no change, so the page kept the old viewer and showed the new
    drawing moved and scaled as the old one had been left. Each viewer now has a number.
    Checked in headless Chromium (phone size, touch): the axes are at the same pixel before
    and after the finger lifts, and run to the edges.
  - *Two smaller causes of a jump.* Flet sent a report of the gesture only when more than
    16 ms had passed since the last, and none later for those it left out, so the last ones
    before the finger lifted could be lost (on a 90 Hz screen, about every other one): every
    report is asked for now. And the glide after a flick, small as it is, is counted: the
    speed at release over -ln(friction), when that speed is 50 px a second or more.
  - *Pauses.* A drawing that arrived while a finger was down again replaced the viewer under
    it, which ended that drag and held the page up. The drawing now waits 0.12 s after a
    gesture, and for any finger that is down by then to lift.
  - *By touch,* an axis is taken from 18 px either side (6 px by mouse; 22 px since the fourth fix), and the handles of
    labels, text and kept points are at least 44 px. A plot's text is drawn 1.2 times larger
    on a touch screen and scales with the Handheld screen, on Graphs and on Data & Statistics.
  - *The entry line* hides after Enter or Esc, as on the device, and the plot takes its room.
    Tab, ctrl+G, Menu ▸ Graph entry/edit, typing, or the » mark at the plot's lower left
    bring it back.
- **Measured on the phone (2026-11-30),** with real swipes (`adb shell input swipe`), filmed
  with `screenrecord`, and the y axis found in each frame; pinches by touch events sent over
  the debugging link. The jump is gone: after a pan the axis is within 1 px of where the
  glide left it, slow or flicked. Four more faults showed, fixed in the fourth fix.
- **Fourth fix (2026-11-30).**
  - *A pan that was not level did nothing.* The layer that scrolls an open menu by touch
    covers the screen and takes up-and-down drags. A detector lets a touch through to what is
    under it and still takes part in it, so with no menu open that layer took every drag with
    18 px of up or down in it before the plot's pan began (at about 36 px): a pan straight up
    or down, and a slanted one, did nothing. The layer now listens to no pointer until a menu opens. (It stays in the
    page: without it, with the browser's accessibility tree on, a click on the sheet arrived
    as a tap with no place.) Checked on the phone with the layer taken out while no menu was
    open, and at phone size with touch in headless Chromium as it is now.
  - *The full drawing came late.* Flet looks through the page for changes after every event
    handler, about 14 ms on the phone, and a drag reports 90 times a second: the report that
    the fingers had lifted waited behind the rest, 0.5 s after a 0.3 s drag and 1.5 s after a
    0.8 s one. The handlers of those reports now ask for no update. The drawing comes about
    0.2 s after the fingers lift, whatever the drag's length.
  - *A drag begun within half a second of the last one did nothing.* The drawing put a new
    viewer under a finger that was down but had not yet moved far enough to pan. The page
    tells at once of a finger coming down (as a possible long press), and the drawing waits
    for it. Six drags 0.1 s apart all moved the plot.
  - *A pan that began on an axis did nothing,* since the strip either side of an axis took
    every drag. An axis now takes only a drag along it, and a drag across it pans; the strip
    is 22 px either side by touch. Checked both ways on both axes.
  - *Measured after it:* pans and pinches of 0.3 to 1.5 s with no frame gap over 45 ms while
    the fingers are down; one gap of 80 to 120 ms when the full drawing arrives.
- **Fuzzing and the pointer (2026-11-30, over USB).**
  - *Random real gestures,* about 240 rounds (`adb shell input`: pans any way, flicks, drags
    straight along where the axes are, taps, long presses, quick pairs of pans, keypad keys;
    pinches by touch events over the debugging link). After each the page had to be drawing
    (no frame over 1 s) and the app answering (a small pan had to move the window within
    4 s). No freeze. The worst frame was about 35 ms.
  - *A small slow pinch opens the context menu:* the first finger counts as a long press
    before the pinch is taken for one. With the menu open the plot takes no drag until Esc.
    Not fixed: Flet does not say how many fingers are down at a long press.
  - *A freeze of about 30 s (Simon, by hand) was most likely the curve's points.* Zoomed far
    in on 1/x every piece of the curve is a long way off the plot, and each was worked out to
    the last depth: 256 points for every pixel across, about 98,000, for each drawing (0.5 s
    in CPython on the PC; many seconds in the browser on the phone). Pieces a whole window
    off the plot are no longer worked out further (under 3,000 points), and one curve stops
    at 12,000. Not measured on the phone before the fix.
  - *The centre key's pointer,* filmed while the key was pushed to the right for 2.5 s, the
    arrow found in each frame. Build of 2026-11-29: 13 to 21 moves a second, gaps up to
    0.42 s, jumps of 33 to 51 px. Now: 85 to 90 moves a second, no gap over 23 ms, no jump
    over 15 px. Joystick only; the touchpad way was not measured.
  - *The freeze, measured.* With 1/x and x^2-3 plotted, pinching in on the origin: each full
    drawing took 0.24 s at first and up to 1.7 s by x of about 0.01, with frames of up to
    0.35 s. With the fix (in the engine's worker, where the points are worked out): 0.22 s
    at every depth, no frame over 33 ms. About 220 more rounds of random gestures with the
    two graphs: no freeze.
  - *A held keypad arrow:* held for 2 s in a line of 30 digits, the cursor went 18 places.
  - *The phone's own keyboard* opened in Handheld view and shrank the page: the hidden text
    box that brings it up in Computer view was on the page there too. It is now on the page
    only in Computer view by touch.
  - *A sheet scrolled sideways by a finger* jumped back at once: the number of columns that
    fit changed (the part column at the edge), and a change of size put the cursor back on
    show. A sheet scrolled away from its cursor now stays. A swipe left then showed C to F.

**P6. The Claude in Chrome extension cannot type shifted characters into the app (not a
CASSim bug).** Brackets and `^` arrived as digits (`solve9x62`). Playwright and a real keyboard
are unaffected. Use Playwright, or keys sent over DevTools, for typing checks.

## Not covered

- CASSim ▸ Fullscreen in a Chrome tab, and leaving it.
- The on-screen keypad by touch beyond menu taps.
- Pseudocode & Python and Scientific on the phone.
- The `corpus/pseudocode` cases in the phone's Pyodide.
