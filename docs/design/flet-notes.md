# Using Flet well, and making it fast

Status: draft for review, 2026-12-31. Written from building CASSim with Flet 1.0.5 to 1.1.4 (a static web build, Python in a Pyodide worker), and checked against the source of Flet 1.1.4. It may become an agent skill, so the rules are general and CASSim's own code is only named as an example.

Each rule says how it is known: **measured** (a number is given), **read** (in Flet's source) or **seen** (a fault it caused). The timings marked "bench" are from desktop Python 3.14 with a stand-in for the browser, whose own decoding is included; use them to compare, not as what a user waits. Python in a browser is several times slower, and on a phone slower again.

## 1. How an update works

Knowing this explains most of the rules.

1. Python holds a tree of controls. `x.update()` walks the tree below `x`, finds what differs from what was last sent, and sends a patch. Flutter applies it and paints.
2. **The walk costs time for every control below `x`, changed or not** (measured, bench): one word changed on a page with 1,000 idle items took 51 ms with `page.update()`, 143 ms with 3,000, and 0.06 to 0.12 ms with the word's own `update()`. The same few bytes were sent.
3. **Setting a property to the value it has costs nothing** (read): it is not marked as changed. Setting it to an equal list or a new control is another matter, as below.
4. **In a list (`controls`, `shapes`, `spans`), an item is matched by which Python object it is** (read). A new object that looks the same is a removal and an addition, sent whole with all it holds. If it has an explicit `key`, and the old list had that key, it is compared field by field instead.
5. **In a single field (`content`)**, an equal control sends nothing. A different one is sent whole.
6. **After every event handler Flet updates by itself** (read): it climbs from the control to the nearest isolated one, in practice the page, and updates that. It does not if the handler called `update()` itself, or called `ft.context.disable_auto_update()`.
7. In a web build Python is in one worker with one event loop. While Python is busy, every handler, timer and `print` waits; Flutter goes on painting at full speed (measured: 60 frames a second through a 3 s busy loop).

So the time after a key press is: the handler, **plus** building controls, **plus** the walk, **plus** encoding and sending, **plus** Flutter's layout and paint. Measure which it is before changing anything.

## 2. Send less

**2.1 Keep controls; do not build them again.** One of 200 cells changed (measured, bench):

| Way | Build | Update | Sent |
|---|---|---|---|
| All built again | 9.0 ms | 41 ms | 37,187 bytes |
| All built again, each with a `key` | 9.0 ms | 10.6 ms | 1,600 bytes |
| Only the changed one built again, the rest kept | 0.06 ms | 6.0 ms | 209 bytes |
| Its property set | 0 | 5.6 ms | 55 bytes |
| Its property set, and only that control updated | 0 | 0.06 ms | 28 bytes |

Prefer them from the bottom up. In a real app, keeping what had not changed took a key with 25 lines of history from 168 to 50 ms.

**2.2 When a whole view is redrawn from a model, keep its parts by what they are drawn from.** A small cache does it: `get(place, drawn_from, draw)` gives back the old control while `drawn_from` is equal (`cassim.app.kept.Kept`). Two traps, both seen:

- `drawn_from` must name **everything** the part's look and actions depend on: theme, scale, text size, view, selection. One left out shows an old picture, and only in the rare case.
- Number things that scroll out of a list by a number that does not change, not by their index, or every item is new when the first goes.

**2.3 A new parent sends all its old children.** Keeping 40 lines of coloured code is no use if the `Stack` round them is made again: 40 KB were sent for each key, and 4 KB once the `Stack` was kept too (measured, 2026-12-31). Keep the whole chain from the page down to the kept part, and change only the leaf.

**2.4 Use one control for many small things.**

- A curve is one `canvas.Points` with `PointMode.POLYGON`, not a `Line` for each piece: 5 ms against over 1,200 ms for 2,000 points in the browser (measured). A `Path` is between (35 ms); keep it for filled regions.
- Coloured text is one `Text` with `spans`, not a `Text` for each word: 1.5 KB against 14 KB for 300 words (measured, bench).
- Text drawn on a canvas costs little to send but cannot be selected and is not read by a screen reader: add a `Semantics` label.

**2.5 Build only what is seen.** A long table draws the rows in view and a few round them. Keep the rows already drawn: a step late in a long trace went from 121 to 14 ms (measured on a computer).

**2.6 Building hidden views in advance costs on every update**, as the walk goes through them (measured). Keep the model and the kept parts, and build a page when it is shown.

## 3. Walk less

**3.1 Update the smallest thing.** `self.label.update()`, not `self.page.update()`. Calling it also stops the automatic update of the page after the handler.

**3.2 Turn off the automatic update in handlers that change nothing shown**, or that ask for a redraw later: `ft.context.disable_auto_update()` in the handler. For drags, scrolls, hovers and pointer moves it matters most: a drag reports up to 90 times a second, and at 14 ms a walk on a phone the report that the finger had lifted waited 0.5 to 1.5 s behind the others (measured). Handlers that only store a number (where a column is scrolled to, a control's size) are easy to miss, as they look free.

**3.3 Isolate large parts that change by themselves** (measured, bench). A control of a class made with `@ft.control(isolated=True)` is stepped over when its parents are updated, and must be updated by itself:

```python
@ft.control(isolated=True)
class Alone(ft.Container):
    """Updated only by its own update()."""
```

With 500 items inside, an update of the page took 0.2 ms in place of 14.6. The risk is plain: a change inside is not shown until someone calls the part's own `update()`. Use it where one method draws the part, and end that method with the update. Three more things to know:

- **After a handler inside the part, Flet updates the part and not the page**, as it stops at the nearest isolated control. A button there that changes something elsewhere seems to do nothing. Give the class an `update()` that updates the page too, and another method (`send()`) for the part alone.
- The part's own list of children is still compared with the page; what is inside each child is not.
- Anything that reaches in from outside (a new `key`, an `on_open` handler) must send the part too.

`cassim.app.apart` has all three. It took a pass over Noether's page with nothing changed from 13.5 to 0.6 ms, and Cauchy's from 28 to 7 (measured, bench).

## 4. Events, drags and the event loop

**4.1 One redraw at a time.** When reports come faster than redraws, keep the latest value and have one redraw queued, not one for each report.

**4.2 Let Flutter do the moving.** During a pan or a pinch, put the picture in an `InteractiveViewer` and have Python draw once when the fingers lift. Every step through Python was about 10 pictures a second; this way 44 to 51 (measured).

**4.3 Put repaint boundaries round parts that change separately.** `ft.Screenshot(content=…)` is one, with nothing captured (read). Without it a moving graph repainted a keypad of 60 keys for each frame: 30 digits took 2.8 s, then 2.0 (measured on a phone).

**4.4 Work over about 50 ms does not belong in Flet's worker.** Run it in a worker of its own and post messages; cancel by `terminate()` (under 2 ms, measured). Python threads do not help in the browser.

**4.5 Anything asynchronous may answer into a changed screen.** After an `await`, check that what you were drawing is still what is shown. Seen: a graph drawn between Enter and the engine's answer stayed empty for good, as the drawing had copied what was there. Keep what is awaited in the model, and have the answer finish the job.

**4.6 A control may be gone when a call to it is answered.** Suppress `RuntimeError` from `update()` on a control that may be off the page, and `TimeoutError` from `focus()` and `scroll_to()`.

**4.7 `page.run_task` for coroutines.** A coroutine called and not awaited does nothing, with only a warning.

## 5. Text boxes

Most lost letters and jumping cursors came from here.

- **Never write to a box being typed in** if it can wait. The browser is ahead of Python: the text you send replaces letters typed since. Wait for a pause (about 0.25 s).
- **Send new text first, the cursor after.** The browser puts the cursor at the end when text arrives, after any cursor sent with it. Set `value` and `selection=None`, wait about 0.05 s, check the text is still the same, then set `selection`.
- **Give every box whose `selection` you set an `on_selection_change` handler**, even an empty one. Without it Flet puts the cursor back to the last place *you* sent each time the box is drawn (read, and seen: fast typing came out in the wrong order).
- **Redraw little for each letter.** Update the page's title and the coloured line, not the whole app, and never the box.
- **`focus()` on a box that is not on the page yet does nothing.** Put it on, update, then focus in a task. `autofocus` does nothing while something else has the focus.
- **`keyboard_type` is ignored on a multiline box.** To keep a phone's keyboard down, make the box `read_only` and draw your own cursor.
- **Coloured code** is a `Text` with spans over a `TextField`. They line up only with the same font, size, `height`, letter spacing (set it to 0: the field takes the theme's) and padding, no border, and a font that holds every symbol, as a field ignores fallback fonts.

## 6. Layout

- **`Row` and `Column` have `spacing=10` unless told** (read), and it does not scale. When sizes are multiplied by a scale, give `spacing` too, even with `SPACE_BETWEEN`. Seen: two keys cut off at the right on small screens only.
- **A plain `Container` takes no taps unless it has a colour.** Use one that is nearly clear (alpha 1 of 255).
- **An `ink` `Container` with `on_click` can take the keyboard's focus**, so Tab goes to it and Enter presses it. Use a `GestureDetector` for keys that must not.
- **A layer over the page takes part in drags even with nothing shown.** Take pointers off it (`ignore_interactions`) until it is needed.
- **Give fingers 40 to 48 px**, and test narrow buttons with a finger.
- **`Column.scroll_to` needs the size of what is shown.** `on_scroll` tells it only after a scroll: use `on_size_change` too. Scroll only when the place wanted has changed, or the user cannot scroll away to read (`cassim.app.follow`).
- **For a small resize, scale what is drawn** (`scale=`) and lay it out again after a pause.

## 7. Starting up

- **Import late.** Python's imports were the largest part of the wait: leaving a maths library out of the UI's worker took 3.3 s off, and precompiled packages with no `micropip` most of the rest. The first screen went from 6.2 to 2.6 s on a warm start, 9.1 to 4.9 cold (measured). Have a test that imports the UI in a new process and lists what it must not load. Once the heavy ones are out, stop: leaving out any one of an app's own modules saved 16 ms at most of an import of 160 to 270 ms (measured, on a computer), and each would add a pause at its first use. Measure by putting an empty module in its place.
- **Show the first screen before reading saved work**, and start spare workers some seconds after.
- **Host everything yourself** (fonts, Pyodide, packages) if it must work offline or behind a filter. Flutter's service worker no longer caches; write one.

## 8. Testing and measuring

- **Test the patch, not only the tree.** A stand-in client that takes Flet's messages and applies them to its own copy finds updates the real one could not apply, and counts the bytes (`tests/app/flet_client.py`).
- **Pin the size of a redraw**: "this key sends under 10,000 bytes". It does not depend on the machine's speed; a test of time does, and must use `time.process_time()`.
- **Use the app at random**, and compare what is kept with a fresh drawing after some steps.
- **Put the fault back** to see a new test fail.
- **Look at a real screen at phone size, and at a real phone.** Layout, touch and the on-screen keyboard fail there and nowhere else.
- **A tool for driving a browser has faults too.** Repeat a strange result another way before calling it a fault of the app.

## 9. Faults of Flet worked round (check at each upgrade)

| Fault | Seen in | What to do |
|---|---|---|
| A control that comes back to the page changed is sent whole and then patched too: errors, or items twice | 1.1.4 to 1.2.3 | Skip the second comparison (`cassim.app.flet_diff`) |
| A long press that moves fails to build its event and ends the app | 1.0.5 to 1.2.3 | Point the field at the client's key (`cassim.app.flet_events`) |
| A key press with an empty `code` (sent by software, not a keyboard) is dropped | 1.2.3 (Flutter 3.50) | Name the key's place in the page, before Flutter hears it (`CODE_SCRIPT` in `tools/publish.py`) |
| A control cannot be taken out of the Tab order | 1.0.5; check later versions | `GestureDetector`, or a Dart extension |

Give each a test that fails when Flet has mended it, so the workaround can go.

## 10. Checklist for a review

1. Does a handler that runs often (typing, drag, scroll, hover) call `page.update()`, or let it happen?
2. For one key press, how many controls are sent, and of what kinds? More than a few dozen needs a reason.
3. Is a kept control inside a parent that is made each time?
4. Is a toolbar, menu or list of choices built again though nothing in it changed?
5. Does the cache's `drawn_from` have the theme, scale, text size and view?
6. After each `await`: is the screen still the one it was for?
7. Does each box whose cursor is set listen for its selection?
8. Is there a `Row` or `Column` with no `spacing` among scaled sizes?
9. Is there heavy work, or a heavy import, on the way to the first screen?

## 11. What a review of CASSim with these notes found (2026-12-31)

(For CASSim only: leave this out of a skill.) Figures are the middle of seven key presses, bench as above, with other work going on the computer: the bytes are exact, the times rough.

**Mended:**

| Where | Fault | Sent for a key, before and after |
|---|---|---|
| A program page with the device's keys (Noether, Cauchy) | The layers round the text were made again, so every line was sent (2.3) | 40,384 to 3,815 bytes (40 lines of Python); about 98 to 44 ms |
| Noether, Computer view | The toolbar, page list and variable list were made again | 5,947 to 2,293 (Calculator) |
| Scientific | The tutorials' list of lessons was made again | 6,763 to 2,345 (Handheld), 10,234 to 5,283 (Computer) |
| Cauchy, Computer view | The row of apps was made again | 3,344 to 2,365 (Program) |
| Scrolling and size reports, all apps | Each set off a walk of the page to store one number (3.2) | nothing sent before or after; one walk less for each |
| Noether's keypad and Cauchy's menus | Looked through at each update though they seldom change; now isolated (3.3) | the same bytes; a pass over the page 13.5 to 0.6 ms, and 28 to 7 |
| Cauchy's Statistics | Every cell was made again; now each is kept until it changes | 48,879 to 2,242 (30 values, Handheld), 43,883 to 150 (Computer) |
| Cauchy's Spreadsheet | A drag drew the whole app for each report, even over the same cell; now only its own part, when the cell changes (4.1) | 9,286 to 563 for a new cell, none for the same one; 18 to 1.4 ms |
| Cauchy's other graphs and tables (Sequence, Conics, DiffEq-Graph, stat graphs) | Every layer was made again; `KeptScene` keeps those that have not changed | not measured |
| Scientific's title row | Flet's own 10 px between its two parts did not scale (6) | |

**Left:** nothing found that is worth a slice of its own. A digit in Cauchy's Statistics on the device's screen still takes about 20 ms, nearly all of it the app's drawing and Flet's pass over the page.
