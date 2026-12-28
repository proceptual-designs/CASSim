# SDD-17. Tutorials for the Nspire and the ClassPad

Status: agreed with the changes in section 14 (Simon, 2026-12-04); partly built (sections 8.1, 8.2, 12 and 13 say what). Requirements: SRS section 4.13, FR-TUT-001 to -012, shared by every app (merged 2026-12-16; section 11); the tutorial files are FR-TUT-010 to -012 (decision 0050). It builds on the Scientific tutorials (SDD-14 section 7, `devices/scientific/tutorials.py`) and on the shared interface (SDD-15 sections 4, 6 and 8).
Conventions: clean room (decision 0028). A lesson's key sequence is the device's behaviour and may match it; every word of a lesson is CASSim's own. No lesson copies a guide's prose, a maker's worked example or an exam question.

---

## 1. Purpose

A student who opens the Nspire or the ClassPad for the first time does not know where anything is. A lesson shows one task (solve an equation, find a turning point, fit a line) on the calculator itself: the lesson sits beside the handheld, says what to press and why, the student presses it, and the calculator does what the real one does.

The Scientific app already works this way. This design carries its three modes (Guide me, Show me, Test me) to the two CAS devices and settles what has to change, because a CAS calculator is not a row of keys: it has menus, templates, pages, dialogs, a pointer or a stylus, and an engine that answers a moment later.

What Simon asked for (2026-12-03): tutorials for the Nspire and the ClassPad beside the handheld; on a computer the app switches views and puts the lesson next to the handheld, as the Scientific tutorials do. Section 14 settled the view: Handheld view, the only one available while Tutorials is on.

## 2. What carries over, and what does not

| From the Scientific tutorials | On the CAS devices |
|---|---|
| The student drives: nothing advances on a timer (FR-TUT-001) | The same |
| The next key glows (FR-TUT-002) | The next *target* glows: a key, a menu item, a soft-keyboard tab, a toolbar button or a field (section 5.3) |
| A wrong key gives a hint and does not change the calculator (FR-TUT-003) | The same for key, menu and tap steps. A typing step is free: the student may type, delete and correct, and the lesson only watches the entry line (section 5.2) |
| Each step shows the key, the reason and what the screen should then show (FR-TUT-004) | The same; the expected result is drawn as maths, and a test proves the engine gives it (section 6.3) |
| Guide me, Show me, Test me (FR-TUT-005) | The same three, with the same fixed labels |
| Offline and private (FR-TUT-006) | The same: progress is kept in the app's storage on the device only |
| A lesson never overwrites the student's own calculator (FR-FX-SHR-001) | A lesson runs in a document of its own; the student's document is put aside and comes back (section 7) |
| A lesson is a tuple of key ids, replayed on a fresh state | A lesson is a list of typed steps (section 5), replayed in a fresh document |
| The expected screen is computed live by running the lesson | The engine is asynchronous and slower, so the expected results are written in the lesson and checked by the tests instead (section 6.3) |
| One lesson set per key layout (`dialect`) | One lesson set per device; no layouts to vary |

## 3. Layout

### 3.1 The lesson layout

A lesson is shown in **Handheld view** (section 14, items 1 and 2), in one arrangement for both devices: the handheld as it looks (the screen above its keys) at the window's full height on one side, and the lesson panel in the room beside it.

```
+----------------------------------------------------------------------------+
| CASSim  Doc                                              Untitled (lesson) |
+----------------------------+-----------------------------------------------+
|  +----------------------+  |  Tutorials                           [-] [x]  |
|  |                      |  |  Solve an equation                   3 of 7   |
|  |       screen         |  |  [Guide me] [Show me] [Test me]               |
|  |                      |  |                                               |
|  +----------------------+  |  Open the Algebra menu and choose Solve.      |
|  |  keys                |  |                                               |
|  |   (the next target   |  |  [menu]  3 Algebra  1 Solve                   |
|  |    glows)            |  |                                               |
|  |                      |  |  Why: Solve gives every exact solution;       |
|  |                      |  |  nSolve gives one decimal answer.             |
|  |                      |  |                                               |
|  |                      |  |  The entry line should show:  solve(|)        |
|  |                      |  |                                               |
|  +----------------------+  |  [Back]  [Restart]              [Show me]     |
+----------------------------+-----------------------------------------------+
```

- **Next to each other (Simon, 2026-12-05).** The handheld and the panel sit side by side, 12 px apart, and are centred in the window together, so the eyes and the pointer move little between them. The handheld's column is its own width, not the rest of the window.
- **The handheld in its own proportions (2026-12-05).** Handheld view away from a phone draws the Nspire as the CX II is: the screen as wide as the keys (`layout.physical_ratio`; Simon, 2026-12-05, after the keys had been drawn wider than the screen), the whole scaled as one to the room the panel leaves, whether Tutorials is on or off, and every time Handheld view opens, whatever an earlier splitter drag or a saved setting said. A dragged splitter between the screen and the keys sets its own share until the view changes, and is not saved; a phone keeps the screen and the keys each full width. The ClassPad's skin already scales the whole device as one (`skin.plan`).
- **The panel's size (2026-12-05).** The panel is 340 px wide and as tall as the column beside the handheld, and keeps that size whatever the step says, so its buttons never move. It is resized as the Scientific app's Tutorials box is, by a grip in its bottom-right corner (`tutorials_panel.Frame`): beside the handheld the grip sets the width (280 to 640 px, leaving the Nspire at least 360 px and the ClassPad 300 px) and the height (200 px up to the column's); the handheld refits when the grip is let go. The size is kept for the visit. The box's edge follows the pointer one to one (Simon, 2026-12-05: it had grown about ten times faster than the mouse or a finger, since Flet's pan reports its movement from the start of the drag and each update added all of it again); the size is worked out from where the pointer is against where the drag began, and beside the handheld, where the two are centred together, the width changes by twice the move so the right edge stays under the pointer.
- **Keys in the words (2026-12-05).** A key's name is drawn as a keycap. A line holding keycaps is 1.75 times the text's size tall while each cap's face stays one line of text tall, so caps on neighbouring lines never touch (the ▲ and enter of Fix a mistake almost merged); two caps with nothing between them get a thin space. Both scale with the text, so this holds at any text size and in every theme.
- Tablet view, which puts the keys beside the screen, is not used: the device reads as one object and the panel has a column of its own.
- The handheld is on the left by default. The Nspire's "keypad first" setting does not apply to this layout. A setting to put the lesson on the left can follow if left-handed students ask.

### 3.2 Entering and leaving

| The student is in | Turning Tutorials on | Turning Tutorials off |
|---|---|---|
| Computer or Tablet view | The app switches to Handheld view with the panel beside the handheld. The View section shows ● Handheld view and ✓ Tutorials | The app returns to the view it was in |
| Handheld view | The panel appears beside the handheld, or over it in a narrow window or on a phone (section 3.3) | The panel goes |

- Tutorials is a panel in the CASSim menu's View section, as in the Scientific app (SDD-15 section 4: `Panel("tutorials", "Tutorials")`), with the fixed label "Tutorials" and ✓ when on.
- The view to return to is remembered for the visit only. While Tutorials is on, Computer view and Tablet view are greyed in the CASSim menu (section 14, item 2).
- A reload during a lesson comes back to the student's own document in the view they were in, with the panel closed; the lesson's place is kept and it offers to continue.
- **Turning Tutorials off during a lesson** (the ✕, CASSim ▸ Tutorials, or End) ends the lesson first: the gate goes, a dialog the lesson opened closes, the student's document comes back, and the app returns to the view it was in, laid out for the window again (Simon, 2026-12-05: from Computer view the calculator came back squeezed into the handheld's width, and a lesson's open dialog stayed over the student's document). The CASSim key is outside the gate (section 6.1), so CASSim ▸ Tutorials can be reached on the handheld during a lesson.

### 3.3 Small windows

- **A window too narrow for both** (under 760 px wide) **and a phone** (Simon, 2026-12-05, replacing the panel beneath the device, which squeezed the handheld too small): the device keeps its full fit, exactly as with Tutorials off, and the panel slides in from the right edge **over the device's screen**, down to the screen's foot (on the ClassPad, down to the soft keyboard), so every key stays free to press and its ring stays in view. The box is at most 420 px wide and at least 240 px tall; its grip sets the height. ❯ at the left of its title slides it out ("Show the calculator's screen"); then a **tab** at the right edge, at the foot of the screen (or of the room, when the screen reaches below it), shows the step and what to press next (`2/4 Next [doc]`, or a menu path with its numbers), so the student can go on pressing keys with the screen in view, and a tap on the tab slides the box back. **During a lesson the box tucks itself away at a key** (Simon, 2026-12-16): the student needs to see what a key did, so any calculator key pressed in Guide me or Test me while the box is in view over the device slides it out to its tab, as ❯ does: keypad keys, the ClassPad's soft keys, the computer's keys, and menu, toolbar and dialog choices (everything the lesson's gate judges, `Session.on_act`). Not ctrl or shift alone (they only latch, and never reach the gate), the ClassPad's Shift, CAPS, Keyboard key and soft-keyboard tabs (Math1, abc and the rest: nothing on the screen changes), taps in the box itself, Back's own esc (SDD-15 section 8.5) and Back's replay of earlier steps. Show me presses its own keys: the box slides away as its first act runs, and a student who brings it back to read is left alone. The box never comes back by itself, in a lesson: only a tap on the tab (or the box's own control) brings it back; a menu or a dialog that opens and closes leaves it away. While it is tucked the tab keeps saying the step and the next key (`2/4 Next [doc]`); when a step is finished it says so instead, `Step 2 done · tap for step 3`, until the student presses on or taps it, and when the lesson is finished, `Lesson done · tap to see`; each new notice makes the tab pulse once (it grows 6% for about 0.2 s and settles back; CASSim has no reduced-motion setting yet). A notice is spent once the box has been seen: a student who taps the tab, reads the next step and tucks the box again with ❯ sees the step and its Next chip (`3/6 Next [▶]`), not the notice (2026-12-16; Simon's tester). A refused act while it is tucked shows the hint on the tab for 3 seconds (`Not that key: try [trig]`, or `Not that: try` before a menu path, a box or a button), then the tab says the step again (`Frame.pressed`, `Frame.notice`, `refused`). Beside the device none of this applies: the box covers nothing. With no lesson running a calculator key tucks it away too, on the same terms (`Frame.key`; Simon, 2026-12-28: the lesson list hid what was typed on a phone), and it stays away until the tab is tapped; a menu or a dialog opening without a key, by a tap, sends the box aside by itself and brings it back when it closes, unless the student had moved it meanwhile. While a dialog is open the tab moves to the top of the screen, clear of the buttons at its foot (TIN-T7, Simon 2026-12-05); a menu, list or palette moves it only when it reaches down to the tab, and otherwise the tab stays at the foot (Simon, 2026-12-17: it jumped to the top at the trig step of "Solve a trig equation", and for the template palette, though neither comes near it). The device says how much room is left under what is open (`Frame.screen_busy`'s `clear`): the Noether measures its menu's panels as drawn (the trig list, π▸, the template palette, var, the Catalog and the menus all open this way), so on a phone only a menu as tall as the screen sends the tab up; a dialog says none. The Cauchy's menus are Flet's, drawn above the lesson's tab, so only its dialogs on the screen move it. In so short a box only the title row stays put: the lesson list and the modes scroll with the words, and during a lesson they give way to the lesson's name (they are locked then), so the step's words show above the buttons. On the Nspire the box and tab float in the page's overlay, leaving the handheld's own layout untouched; the ClassPad draws them in a Stack over the device. Not done: dragging the box sideways, or peeking at the screen through it.
- **Each new step opens at its heading (2026-12-17; a Pixel 6: a step with a long reason opened with its expected screen cut in half at the box's foot).** Over a device, each new step's words scroll once to its "Step n of m" line (`STEP_KEY`), so the lesson's name gives way to the step and its screen; a redraw for a key keeps where the student scrolled. The redraws as a lesson starts replace the words, so the scroll waits 0.25 s for them to settle and is sent to the words on the page then, trying again (up to 12 times, about 3 s) while a redraw replaces them or they are not yet on the page; a step whose words never stay is left for its next redraw to scroll (`Frame._scroll_step`).
- Every control is at least 48 px high and works by touch (SDD-15 section 8.2).

### 3.4 The panel

The panel's parts, in order, are the Scientific panel's: the title and close button; the topic choice and the lesson list (each lesson shown as "Topic: Title", a ✓ on finished lessons; section 16) when no lesson is open; then for an open lesson the title and step counter, the three mode buttons, the instruction, the target, the reason, the expected screen or result, the hint line, and Back, Restart and (in Show me) the speed. Colours are theme tokens only. The panel is built once in the shell (section 9) so that all three apps show the same one.

- **Three parts (2026-12-05).** The title, the lesson list, the modes and the speed are at the top; the step's words, the reason, the expected screen and the feedback are in the middle, which scrolls when they are longer than the box; the buttons (Start lesson; Check my answer and End test; or Back, Restart and End) are the bottom row, outside the scrolling part, so they stay put. **The Next row and the hint stay in view too (2026-12-16; Simon's tester on a Pixel 6: in Fit a line to two lists, step 5's three-line reason pushed the Next row out of the box):** they sit between the scrolling words and the buttons, so what to press next is never scrolled away.
- **Keys by their faces (2026-12-16; Simon's tester: the Next chip said "right" and "ctrl right").** The Next chip, the tucked tab and the session's hints name a key by the face the keypad shows, never by the lesson's id for it: ▶ ◀ ▲ ▼, `ctrl ▶`, ▦ for the templates key, `del` for backspace on the Noether (`nspire.lessons.key_text`, from the keypad's own labels) and ⌫ on Cauchy, whose lessons already name keys by their faces. The hints' keycaps use the same faces (`Session.key_face`). A test checks every key of every Noether and Cauchy lesson.
- **Keys in the words.** A lesson writes a key's name in square brackets, `Press [ctrl] then [esc]`, and the panel draws it as a keycap: bold, in the colours of the handheld's light keys (SDD-15 section 7.2). A screen reader hears the words without the brackets. A bracket meant as itself is written `\[`. The session's own hints mark the key they name (`Press [enter].`, a chord as `[ctrl] then [enter]`) and keep typed text as it is (`cassim.device.lessons.marked`, `literal`, `key_marks`). Every lesson of both devices marks its keys, and a test checks that every bracket opens or closes a short key name.
- **Code in the words (Simon, 2026-12-20).** A lesson writes code to type in backticks, ``type `total ← 0` ``, and the panel draws it as the device's code editor shows code: in its font and colours (`Look.code`, a `CodeLook`), on the editor's background and never bold, so the student sees exactly what to type; a device without a code editor gets plain monospace. A backtick meant as itself is written `` \` ``. A device's Next chip may give code the same way (Pseudocode's `target_text` gives a `Type` step's line in backticks). Every Pseudocode `Type` step marks its line, and a test checks it.
- **The expected screen as maths.** The device draws a step's `expect` as its history draws a result (`result_row` and `math_canvas.draw`): `1/2` stacked, powers raised, roots and brackets as on the screen. Words the screen shows as they are (a status line such as `RAD AUTO REAL`, a message, a readout set out with wide spaces) stay as text (`tutorials_panel.drawn_as_maths`).

## 4. The devices differ from a keypad

| What a step may ask for | Nspire | ClassPad |
|---|---|---|
| A hard key | `menu`, `ctrl`, `enter`, `tab`, `doc`, the cursor pad | Keyboard, Shift, the cursor pad, Clear, the keypad |
| A menu choice | `menu` then numbered items (`3`, `1`), or a tap on them | A tap on the menu bar, then on the item; Interactive opens a dialog |
| Typing an expression | Keypad, computer keyboard, catalog or templates | Soft keyboard (its tab first), keypad or computer keyboard |
| A template | The template key or `ctrl` shortcuts | A Math-tab key (2D input when it is built) |
| A page or an application | `ctrl`+`doc`, the page sorter, `ctrl` ◀ ▶ | The icon panel's Menu, then an application |
| A dialog | A wizard's fields (`tab`, `enter`) | An Interactive dialog, View Window, Table Input |
| The pointer or stylus | Grab a point, a graph, a column | Tap a graph, drag a box, tap a history line |
| Waiting for a result | Every `enter` | Every EXE |

A lesson for these cannot be a tuple of key ids. It also should not insist on one route where the device offers several: typing `solve(` and choosing Solve from the menu give the same entry, and a student at a computer will type.

## 5. The lesson model

### 5.1 Lessons

Pure Python, no Flet, in a module shared by both devices (section 9):

```python
@dataclass(frozen=True)
class Lesson:
    id: str  # "solve-quadratic"
    title: str  # sentence case, CASSim's own words
    topic: str  # one of TOPICS: "Getting started", "Algebra", "Calculus", ... (section 16)
    course: tuple[str, ...]  # ("methods", "specialist", "general"): which courses list it
    problem: str  # the task, in a sentence
    start: Start  # the document the lesson begins in (settings, pages, data)
    steps: tuple[Step, ...]
    challenge: Challenge  # the Test me problem
    checked: str = ""  # "" or where the route was checked: "emulator 2026-12-10"
```

`Start` names the course's settings and what the document holds before step 1 (an empty Calculator page; a Lists & Spreadsheet page with two named columns filled; a graph already drawn). It is data the device builds a document from, not keys pressed unseen, because building a spreadsheet by keys is slow and the student should not watch it.

### 5.2 Steps

```python
@dataclass(frozen=True)
class Step:
    say: str  # the instruction
    do: tuple[Act, ...]  # the route Show me takes, and the targets that glow in Guide me
    done: Done  # when the step is finished
    why: str = ""
    expect: str = ""  # what the screen should then show, in the device's output text
```

A step is finished by its **outcome** (`done`), and guided by its **route** (`do`). The two are separate so that a student who takes another correct route still finishes the step.

| `Act` | Means | Nspire | ClassPad |
|---|---|---|---|
| `Key(name)` | Press one hard or keypad key | A `keymap` name | A `keyboards.Key` on the keypad or the hard keys |
| `Soft(tab, label)` | Press a soft-keyboard key, showing its tab first | (none) | `keyboards.keyboard(tab)` and a label |
| `Menu(path)` | Choose from a menu by its labels: `("Algebra", "Solve")` | `menu` and the items; the numbers are looked up, not written | The menu bar's menu and its items |
| `Type(text)` | Build this text in the entry line or the focused field | Any keys | Any keys |
| `Tap(target)` | Tap a named place: a toolbar button, a page tab, an application icon, a status word | A named control | A named control |
| `Fill(field, text)` | Put text in a dialog's field | A wizard field | A dialog field |
| `Point(x, y)` | Tap or drag at graph coordinates | Graphs | Graph window |

| `Done` | The step is finished when |
|---|---|
| `Did()` | The route's last act has been done (the default for `Key`, `Menu`, `Tap`) |
| `Entry(text)` | The entry line holds this text, compared token by token, spaces ignored |
| `Result(text)` | The last result equals this, by the symbolic or numeric equality the corpus uses (the project's rule: not the output text) |
| `Holds(check)` | A named check on the document passes: a variable has a value, a function is drawn, a column has n numbers, a page of a kind is showing |

Menu paths are written as labels and resolved against the device's own menu data when the lesson is loaded, so a lesson cannot name an item that is not there, and the panel can show the device's numbers (`menu 3 1`) without the lesson repeating them.

### 5.3 What glows

The next target of the route glows with the accent ring the Scientific keys use:

- a key on the handheld (both devices draw their own keys, so the ring is one more decoration on a key box);
- a menu-bar menu, then the item in the open menu;
- a soft-keyboard tab when the wanted key is on another tab, then the key;
- a toolbar button, page tab or status word;
- a dialog field, then its confirming button.

For a `Type` step the glow follows the entry: the panel works out the next character or token still missing and lights a key that types it. Store, `:=`, is one token: on the Nspire ctrl then the templates key (▦) glows for it, and the lessons say so (Simon, 2026-12-16); `:` then `=` from a computer keyboard is the same entry. If the entry has gone off the route (it is no longer a prefix of the target) the backspace key glows and the hint says what to delete. A student typing on a computer keyboard sees the same glow and may ignore it.

`Point` steps mark the place on the graph with a ring and accept a tap within a tolerance in pixels.

## 6. The session

### 6.1 The gate

Each device has one place that every key, menu choice and tap passes through before it acts. On the Nspire this exists already: everything becomes a `Binding` and goes through `AppState.run`. The ClassPad needs the same seam (section 8.2). The session is asked first:

| The session answers | Then |
|---|---|
| *This is the step's next act* | It runs; the step advances when its `done` holds |
| *This is harmless here* (a caret move, a deletion, or any typing during a `Type` step; scrolling; a hover) | It runs; the step waits |
| *This is something else* | It does not run. The hint names the target and where it is ("Open the menu first: press the menu key") |

Esc is never blocked and never the wrong key twice: the first Esc closes whatever is open, as on the device, and the lesson returns to the start of the step. Cancel (a long calculation) always works. CASSim's own menus (CASSim, Doc) are outside the gate; Doc's items are greyed during a lesson except Export. On the Nspire the CASSim key opens its menu during a lesson and its items run (Simon, 2026-12-05: it had been refused, so Tutorials could not be turned off from the handheld). A click or tap on a graph while Analyze Graph asks for a bound is harmless: it is another way to the point the step's check looks for.

**Another way to the same outcome (2026-12-16; Simon's tester on a Pixel 6: a tap on a spreadsheet cell was refused, "Not that key: try ctrl right").** On the Noether, when the rest of a step's route is arrow keys on a Lists & Spreadsheet page (`Press [▶] twice, or tap cell C1, to move to column C.`), a tap on the cell those arrows lead to does the step: the gate works out the cell from the cursor (`LessonRun.route_cell`) and lets the tap through as the rest of the route (`Session.took_route`), and the box tucks as for a key. A tap on another cell is refused with the hint. The lessons' words say so where it is natural (Fit a line to two lists, Summary statistics of a list). Not done: judging any tap by the state it would leave (the gate cannot run it first), so a tap is accepted only where the route is cursor moves.

**A wrong submenu (2026-12-16; Simon's tester: at menu ▸ 4 Statistics ▸ 1 Stat calculations the student opened 2 Insert, and the chip said "Stat calculations" as if the right submenu were open).** The Noether's chip compares the open menu's levels with the step's path, not only their number: in a submenu off the path the chip says `Back: ◀`, ◀ glows, and the hint says `Not that menu: press [◀] to go back, then choose Statistics ▸ Stat calculations ▸ …` (on the tucked tab, `Not that: try [Back: ◀]`). Once back on the path the chip names the next item again.

In Test me the gate is open: every act runs, nothing glows, and the challenge's check runs when the student presses Check.

### 6.2 Results arrive later

`enter` and EXE return before the engine answers. A step whose `done` is `Result` or `Holds` shows "Calculating…" and waits for the answer; keys pressed meanwhile are kept or refused as the app already does when it is busy. The lesson moves on when the result arrives and matches. A result that does not match in Guide me means the route was followed and the engine disagreed, which is a defect in the lesson or the engine, not the student's mistake: the panel says "CASSim gave a different answer here" and lets the student go on, and the tests of section 10 are there so this never ships.

### 6.3 The expected screen

`expect` is written in the lesson, in the device's output text (`x=-3 or x=2`), and the panel draws it with the maths renderer the history uses. FR-TUT-004's rule that it is "never written by hand" becomes: never *trusted* by hand. A test runs every lesson's route on the local engine and fails unless each `Result` step's answer equals its `expect` by the corpus's comparison, and unless every `Entry` step's text is what the route types. Running the lesson a second time at lesson time, to compute these live, would need a second engine session in the browser and is not worth its cost.

### 6.4 Back, Restart and Show me

- **Show me** performs the route's acts through the same gate, at 0.5× to 2×, waiting for each result. A menu opens visibly and the item is highlighted before it is chosen, so the student sees where it was.
  - *To revisit (Simon, 2026-12-05):* in the Calculator and Main, a `Type` step's text is written into the entry line a whole line at a time. It should instead press the keys one by one, with the glow on each, at the chosen speed, as a student would type it. Graphs, dialogs and the other pages are to be looked at separately.
- **Back** returns to the start of the step, or of the one before. The lesson's document is rebuilt from `Start` and the route is replayed without drawing up to that step. This is the Scientific app's method, and it is exact; it costs one engine evaluation per earlier result, so lessons are kept short (section 12: at most about four results a lesson).
- **Restart** is Back to step 1.

## 7. The student's own work

A lesson runs in a document of its own, named for the lesson, never saved and never autosaved.

1. Starting a lesson serialises the open document (the Nspire's `doc.serialize`, the ClassPad's `document.dumps`) to the app's storage under a key of its own (`tutorial.stash`), with its name and whether it had unsaved changes.
2. The lesson's document replaces it; the engine restarts with the lesson's settings.
3. Closing the panel, or choosing another view, puts the student's document back and calculates it again, as opening a saved document does.
4. If the page is closed or reloaded during a lesson, the next start finds the stash, restores it before anything else and clears it. The ordinary autosave is not written while a lesson is open, so it cannot be overwritten by lesson work.

The cost is the recalculation on the way out, the same as opening the document. A document with a long history shows the usual progress.

Progress (which lessons are finished, the place in the open one, the mode and the Show me speed) is kept under the device's storage prefix and nowhere else. There is no account, no score sent anywhere and no telemetry.

## 8. Each device

### 8.1 Nspire

- **Gate:** in `AppState.run(binding)` (`devices/nspire/ui/state.py`) (and `press_keypad`, `key_event`, the views' taps, which all arrive there). The session maps `Key`, `Menu` and `Type` acts to the bindings they produce, using the keymap and the menu tree, so the lesson data names keys and labels and never bindings.
- **Glow:** `Keypad` draws a ring on a named key; the menu view marks an item; the page tabs and the screen's toolbar take a ring.
- **Lesson layout:** `arrange()` gets a third shape beside Tablet's and Handheld's: Handheld's plan in the left column, the panel in the right. The sidebar is not shown (it is Computer view's).
- **Scope:** Calculator, Graphs, Lists & Spreadsheet and Data & Statistics pages. A lesson may start on a prepared page; inserting a page is its own lesson.
- **Checked on the emulator (2026-12-04, `nspire-tutorials-results.md` rows T1 to T6 in the evidence repository).** The four Getting started lessons were run on the Teacher Software and brought in step: the ÷ key types a slash and the history stacks it (T1); ÷ on an empty line writes `Ans/` at once and the history shows `180/9`, so Use the last answer presses ÷ as a step of its own and its challenge presses − (T2, T6); `:=` is ctrl then the templates key, and Actions (1) ▸ Delete variable (3) types `DelVar ` (T3); Algebra (3) ▸ Solve (1) types `solve()` with the cursor inside, and the `)` the student types steps over the pasted one (T4). Keypad ctrl then esc is **undo**, not harmless (T5, R8-FU-6): in a typing step the gate lets undo through while there is typing on the line, and refuses it on an empty line, where it would take back an earlier step's answer; menu then esc is harmless and keeps the entry. A keypad key pressed straight after `:=` was dropped twice on the emulator (T3, "Also seen"); no lesson depends on that.
- **Built (2026-12-05), the Methods and Specialist lessons** (section 12), with what they needed, all in the Nspire package; `device/lessons.py` and the shared panel did not change.
  - *Dialogs.* A menu item's dialog (a distribution, Derivative at a point, Solve system of equations), Window settings, Table settings and Document settings are open as a `Form` on `AppState` (title, boxes, OK). A step fills it with `Fill(label, text)` acts, a box named by the label the dialog shows, and ends with `Tap("OK")`. In Guide me the student fills the boxes freely; OK goes ahead only when every box the step names holds its value and every other box keeps the dialog's own, else the dialog stays open and says which box to change. What OK pastes runs as one act, past the gate. Show me puts the values in the boxes the student sees and presses OK. A `Fill` is done as soon as its box holds the step's text, in the route's order, so the panel names the next box and Show me goes on to it (it repeated the first box for ever before, 2026-12-05). Cancel or Esc, and Back from part way through the boxes, take the lesson back to the step that opened the dialog. In Handheld view the dialog is on the handheld's screen (decision 0047), so it no longer covers the lesson. Nothing glows in a dialog; the panel names the box and its value.
  - *Graphs pages.* `Start(pages=("graphs",), data=(("f1", "x^2-4*x-5"),))` begins on a Graphs page with the functions drawn. The checks a step can wait for: `graph:f1` (drawn), `window=xmin,xmax,ymin,ymax`, `point=(x,y)` (Analyze Graph or a trace has marked it, to three figures), `table` and `table=start,step`, `form=Title`, joined by ` & `. Analyze Graph's bounds are typed (`0` enter `4` enter), as the device allows, so no lesson needs `Point`.
  - *Typing in a template.* In a derivative, integral or system template a `Type` act builds the box the cursor is in, and tab moves on (`Type("x"), Key("tab"), Type("x^3-2x")`). A power's own brackets (`x^(2)` on the line) are read past, and ▶ glows while the cursor is still in an exponent and the next character belongs outside it.
  - *Glow.* The doc key for a doc-menu path; the key whose list holds a character no key types (ctrl = for `|` `<` `>`, π for `ⅈ`).
  - *Lists in a typing step (2026-12-16; Simon on a phone: π▸ did nothing in Modulus, conjugate and reciprocal, and the trig key was refused).* A key that opens a list (π▸, ctrl =, trig, ?!▸, the templates, the Catalog) is let through in a typing step, and the item chosen from it is judged as typing, by a tap or by the arrows and enter. The glow takes a word or symbol from a list that has it, as the lessons' words say: trig for `sin(` and `cos⁻¹(`, π▸ for `ⅈ` `π` `∞`, ctrl = for `|` `<` `≤`; the eˣ key for `ⅇ^` and ctrl x² for `√`. While the list is open nothing on the keypad glows and the Next box names the item. Spelling `sin` on the letter keys still finishes the step. Also glowed now: space (`Define f(x)`), shift then a letter for a capital, ▶ past the `]` or `}` of a bracket pair, and del for a mistake. A bracketed exponent (`2^(x+1)`) is left only after its `)`, and tab from an exponent in a template's box leaves the exponent without taking the step's tab. Cauchy does the same with its keyboards: a key on another keyboard glows its tab first (ⅈ and ∞ on Math2, `|` and `[ ]` on Math3, letters on Var, then CAPS for a capital), a key that types a word (`solve(`, `sin(`, `ans`) is taken over spelling it, ▶ glows past a closer or a box's edge the key left after the caret, and in the 2D line a template key (d/d■, a matrix) is used only when nothing else types the character. A test plays every built-in lesson of both apps by the keys that glow.
  - *The Next chip fits a phone (2026-12-16; Simon: Linear regression's chip overflowed the tucked tab).* A menu step's chip names only the next item to choose, with its key (`4 Statistics`, then `1 Stat calculations`), a label over 18 characters cut short with `…` and a dialog's trailing `…` dropped; a dialog box's chip drops its `(Optional)`. Cauchy's names the next menu of its path. The all-routes tests do each menu step by the keys the chips name and hold every chip to 24 characters. A result's name with a dot (`stat.r`, `stat.Q3X`) is chosen from [var]'s list as π▸'s items are; typing it still works.
  - *A held keypad arrow lets go when the keypad is drawn again (2026-12-16; Simon: two ▶ in Linear regression ran the sheet's cursor to column Z).* The second ▶ finished the step, so the glow moved and the keypad was rebuilt under the finger; the lift reached a key that was gone and the arrow repeated. Now a rebuild, or a press that rebuilds it, ends the hold.
  - Store and use a value's two menu steps are one step now, so every lesson keeps within seven steps; its route is unchanged.
- **Built (2026-12-15), the statistics pages and sliders**, for the General lessons and the slider lesson of section 12, again all in the Nspire package.
  - *Lists & Spreadsheet and Data & Statistics pages.* `Start.pages` may name `spreadsheet` and `statistics` as well; `Start.data` written as lists (`("hours", "{1,2,4}")`) fills columns A, B, ... of the first sheet, named, as if typed there. A sheet's dialogs (Stat Calculations, One-variable statistics' two) open as the lesson's `Form`, as a Calculator page's do, so `Fill` and `Tap("OK")` fill them. A menu item that opens another menu (Add X variable's list of the Problem's lists) is one `Menu` path through both: `("Plot properties", "Add X variable", "hours")`; the item that opens the second menu passes the gate on the way. The checker has no engine, so on a Data & Statistics page, whose menus follow its lists, it checks a path's first label and leaves the rest to the route's play.
  - *Checks.* `page=spreadsheet` (the page on show), `cell:E3=4.84` (a cell's shown text), `plot:x=hours`, `plot:y=score`, `plot:type=Box Plot` and `plot:regression=LinRegMx`, and `slider:a=2`.
  - *A program's trace (2026-12-26).* Its buttons are `Tap("Step")`, `Back`, `First`, `Last`, `Out` and `Close` (`TRACE_TAPS`). Moving through it by any button, key or the slider passes the gate, and `trace=n`, `trace:v=152.` and `trace=closed` read where the student is.
  - *Sliders.* A Graphs page's slider is stepped by `Tap("Slider ▶")` or `Tap("Slider ◀")` (Show me steps it); dragging the track, or a minimized slider's arrows, pass the gate as typing does, and the step's `slider:` check reads the value reached.

### 8.2 ClassPad

- **Gate:** the ClassPad app has several entry points today (`press`, the menus' `insert` and `interact`, toolbar and status-word taps, the graph's gestures, the dialogs). A first change, with no behaviour change, routes them through one `act()` method that names what was done; the session then sits in front of it. This is worth having without tutorials: it is also the seam a key-press history or a recorder would use.
- **Glow:** `_key_box` takes a ring; the soft keyboard's tab, the menu bar's menus and items, the toolbar buttons and the icon panel take one.
- **Lesson layout:** the skin's Handheld plan in the left column and the panel in the right, replacing Tablet's keys-beside-screen while a lesson is open.
- **Scope:** Main and Graph & Table, which is what is built. Lessons use line input until 2D input is built; a lesson written for line input is reviewed when it arrives.
- **Stylus steps** (a tap on the graph, Box zoom's drag) use `Point` with a tolerance; Show me draws the pointer's path.

**Built (2026-12-04), a first slice for Main:** the four Getting started lessons (`devices/classpad/lessons.py`) and their run and panel (`ui/tutorials.py`). The gate sits in `press` (soft, keypad and hard keys), the computer's keys in the 2D line, Enter, and the Action menu's `insert_command`; Interactive, New, Open, Save and Import do nothing in Guide me and Show me, and say so in the panel. There is no single `act()` yet: toolbar and status-word taps, the Edit menu, another application and the graph's gestures are not judged, so a student can still leave a lesson's route by them. The ring is on keys only (soft, keypad, hard), not on the keyboard's tabs or the menu bar. Lessons run in 2D input and in line input: an entry is compared with its brackets aside, since the 2D fraction writes `((1)/(3))`; in line input the text field's own typing is not judged. Back rebuilds the start and replays the earlier steps on the engine. The panel sits at the right of the Handheld device, or beneath it in a window narrower than 760 px; the phone strip is slice 6.

**Built (2026-12-05), the rest of the ClassPad's lessons (section 12), with Graph & Table:** Set up for your course and Fix a mistake, and every Methods and Specialist lesson of section 12's ClassPad column: 18 lessons in all (`devices/classpad/lessons.py`). What they needed is in the ClassPad package; the shared model and panel are unchanged.

- **More of the gate.** A tap (`Tap`) on a status bar word (`Standard`, `Real`, `Rad` and the words they change to), a Graph & Table toolbar button (`View Window`, `Table input`, `Table`), the ⚙ menu's View Window, or an application on the Menu screen goes through `ClassPadApp.tap_tool`; a G-Solve item (`Menu(("Analysis", "G-Solve", "Min"))`, resolved against `gsolve.MENU`) through `choose_gsolve`; a soft key a step names with its keyboard (`Soft("Math3", "Define")`) counts only with that keyboard showing. Each is judged, glows (the status word, the toolbar button, the application, or the keyboard's tab and then the key) and is refused with a hint when it is not the step's. Zoom, Trace, Sketch, the Graph Editor's ticks and a tap on a history entry are still not judged.
- **Dialogs.** View Window and Table Input are filled in by `Fill` acts, named by the dialog's labels (View Window's two `max` fields are `xmax` and `ymax`). A field is done as soon as it holds the step's text, in the route's order, so a step may end with the dialog still open. OK closes the dialog only when every field the route wants holds its text, else the hint names the field; Cancel is Esc, back to the step that opened the dialog. **On the screen (2026-12-05, decision 0047, after Simon's CCP2: OK seemed not to close View Window, and the dialog covered the lesson):** in Handheld view the two dialogs open on the device's screen (SDD-16 section 5.3), where the keys reach them ahead of the gate; the hint for a refused OK shows in the dialog too, the box a `Fill` wants and then OK have the lesson's ring, a value equal as a number (`-5.0`) will do, and over a phone's device the lesson steps aside while the dialog is open.
- **Checks** (`Holds`, joined by `;`): the status bar's words, the selected Graph Editor line, a graph drawn and its rule, the View Window, Table Input with the table showing, the table's selected value, and G-Solve's readout (the module's docstring lists them).
- **Start** opens Graph & Table when `pages` has `"graph"`, with the graphs in `data` drawn (`("y1", "x^2-2x-3")`); the student's own application comes back with their document.
- **Back** replays taps, dialogs and the Graph Editor's EXE (`ClassPadApp.exe_now`). An entry is compared loosely: a template's brackets, and a `*` the 2D line's reading puts before a letter (`2x` read back as `2*x`), are aside.

Where a route is CASSim's reading and not yet the emulator's: Solve simultaneous equations types `solve({…},{…})`, a route the device has, because the 2D brace template is not built (the `{■` key types `{`); Normal and binomial probabilities uses Action's commands and typing, since Interactive's dialogs are not judged in a lesson; Complex solutions leaves compToPol out, to stay short. The routes are rows CT9 to CT27 of `classpad-tutorials-check.md` in the evidence repository. The General lessons wait for the Statistics application.

**Built (2026-12-12), twenty-four more ClassPad lessons, all in Main, one topic each and none depending on another:** for Specialist, a differential equation (`dSolve`); vectors: the dot product and the angle between vectors, where two lines meet in space, the angle between two lines, the distance from a point to a plane; complex numbers: modulus, argument and polar form, the roots of a complex number, factorising a polynomial over the complex numbers, a locus written in x and y. For Methods and Specialist, probability in the exams' style: a value from a normal probability (`invNormCDf`), binomial at least one, a conditional normal probability, an unknown mean, expected value and variance from two lists, a discrete distribution with an unknown; then exponential and logarithm equations, trig equations on an interval, stationary points, tangent and normal lines, an antiderivative, the area between two curves. For General, matrices and simultaneous equations, right-angled triangles and the summary statistics of a list (the quartiles wait for `Q1` and `Q3`). They add the categories Trigonometry, Vectors, Matrices and Statistics, and need no new acts or checks. Not written, as CASSim's ClassPad lacks the feature: slope fields and graphs of differential equations (the DiffEq Graph application), sliders (Dynamic Graph), a locus drawn in Graph & Table (only `y=` and the other function types draw), and the quartiles. Where a route is CASSim's reading: `invNormCDf` is typed without its tail argument (Left), as a lesson cannot type a quote; a vector is typed `[2,-1,2]` with Math3's bracket key; a locus's modulus is expanded with x and y taken as real. The routes are rows CT28 to CT52 of `classpad-tutorials-check.md`.

**Built (2026-12-15), twelve lessons in the ClassPad's other applications:** for General, in Financial, loan repayments (Compound Interest: PMT, then N), the interest, principal and balance of a loan (Amortization), and simple interest with the days between two dates (Day Count, then Simple Interest, which takes Days from the page before); in Statistics, entering data with its summary statistics (One-Variable, then DispStat), a least-squares line with Copy Formula and a prediction from y1 in Main, an exponential model against the linear one, and a histogram and a box plot (Set StatGraphs, Set Interval); in Sequence, a recurrence relation with its table and graph, and sums with Σdisplay; in Spreadsheet, formulas, Fill Sequence, Fill Range and a scatter graph. For Methods, the Distribution wizard's normal and binomial probabilities (beside the Main-command lesson: the wizard asks for each value in a box and shows the z-scores) and One-Prop Z Int. What they needed, all in the ClassPad package:

- **Start** names the application (`pages`: `statistics`, `financial`, `sequence`, `spreadsheet`), and `data` may fill Stat Editor lists (`list1`).
- **The gate in the other applications.** Their keys are asked first and are harmless (they type, move and store) except the icon panel's Menu, Main and ⚙, which only the step's own key gets past. Their menu items are judged by their path of labels (`Calc`, `Regression`, `Linear Reg`; `ClassPadApp.other_choice`), an item that types (`n,aₙ` ▸ `aₙ`) as typing; their toolbar buttons, a Financial page's buttons (`PMT`, `Solve`) and the Sequence tabs are taps (`tap_tool`); their dialogs on the screen are a lesson's, so `Fill` and OK work as in View Window, and a wizard's Next >> goes ahead as OK does. A Financial box is filled by name like a dialog's. A typing step reads the line or box the application types in.
- **Checks:** `list1={…}`, `stat=x̄=7.5` (a row of the results showing), `plot=Histogram`, `box=PMT=-2101.06`, `term=a5=…` and `sheet=B6=…`; a number passes when it rounds to the one written, to its decimal places. The module docstring of `lessons.py` lists them.
- **Back** replays another application's EXE as its own, not as Main's; **Show me** also waits while the engine is busy with another application's work.
- The built-in `lessons.json` may hold more than a teacher's file (50): `lesson_file.MAX_BUILTIN`.

Where a route is CASSim's reading and not yet the emulator's: the Main key does nothing while Stat Calculation's results show (CASSim's Stat Editor takes every key then), so the least-squares lesson closes them with EXE first; the Financial menu window's list and a page's buttons are judged; Amortization's boxes start empty [TBC]; dates are typed month first, the Financial Format's default; the Sequence sums use the a₁ type, as Σ on the Explicit tab starts at n = 0 in CASSim [TBC]; a Spreadsheet cell's check is the cell as shown, to six figures. The routes are rows CT53 to CT64 of `classpad-tutorials-check.md`.

**Built (2026-12-25), twelve lessons for what emulator check 6 brought,** 66 in all: NumSolve (a starting speed from v² = u² + 2as), Verify (a sign mistake found and put right), Dynamic Graph's sliders, Modify, Conics (a circle's centre and radius; a hyperbola's vertices and asymptotes), G-Solve's area between two graphs and volume of revolution, DiffEq-Graph (a logistic slope field and one solution), a residual plot in Statistics, the cobweb diagram in Sequence, and an eActivity page. Not given a lesson: bonds, ANOVA and the χ² tests, which are outside the VCE courses, and CSV files, which a lesson cannot pick.

- **Start** may name `numsolve`, `diffeq`, `verify`, `conics` or `eactivity`. A graph lesson opens with the window active that its first step uses, so that its menu or button is on the screen.
- **Boxes** of these applications are filled by the letter in front of them (`Fill("u", "10")`), as a Financial page's are (`BoxView.label`). An answer in a dialog of its own (NumSolve's Result) is closed by `Tap("OK")`.
- **Sliders** are free, as typing is: a step reads the value the bar stops at. `Tap("a ▶")` is one step of a bar.
- **Checks:** `slider=a=2`, `modify=x^2-3`, `verify=2=right`, `row=3=7`; `box`, `plot` and `readout` read these applications too, and the strip open on an eActivity page.
- **Back** now waits for each act's work before the next, and for the application to finish opening; it used to lose the first cell of a Statistics lesson, leave Sequence's cursor in the last box used, and pan the graph where ▼ should have changed line. `test_show_me_then_back_work_outside_main` plays every lesson outside Main this way.

The routes have not been played on the emulator (rows CT65 to CT76 of `classpad-tutorials-check.md`).

### 8.2a Pseudocode & Python (Simon, 2026-12-18)

**Built (2026-12-19), a first slice:** two Getting started lessons (`devices/pseudocode/lessons.py`): Trace a loop (load an example, run it, step through the trace and back, and see it in the horizontal layout) and Write an algorithm, then see it in Python (type five lines, run them, translate to Python and back). The run and panel are `devices/pseudocode/ui/tutorials.py`, on the shared model and panel unchanged.

- **Acts.** A Doc ▸ Examples item is a `Menu` by its path (`Doc`, `Examples`, `Intro`, `Loop (Fibonacci)`), resolved against `devices/pseudocode/examples.py`, which builds the menu too. A button is a `Tap` by its label: Run, Step, Back, First, Last, Trace (the trace layout), Pseudocode and Python. A line of code is a `Type`.
- **The gate** is on those buttons, their keyboard shortcuts and the Examples menu. Typing in the code is never refused: a `Type` step is done when any line of the code reads as it asks, spaces aside and the typing aid's spellings (`<-`) read as their symbols, so the student may indent, space and spell it their own way. Other menus (New, Open, Import), the slider and the Console are not judged.
- **Checks** (`Holds`, joined by ` and `): `ran`, `first`, `last`, `horizontal`, `vertical`, `pseudocode`, `python`, and `output:` with a line the Console shows (`output:15`).
- **Start** is an empty Code pane in Pseudocode with the vertical trace. The student's program and trace layout are put aside and come back at End (their trace is not kept: Run again). There is nothing to glow: the panel's Next names the button, the menu item or the line to type.
- **Layout.** Any view: beside the two columns when the window has 1,100 px of room, else over the code (section 3.3), tucking away when a button is pressed. Where the browser mounts CodeMirror (a local build on the page's own thread, not the published site), its editor is drawn above Flet's canvas and would cover the panel over the code.
- **Not yet:** a teacher's own Pseudocode tutorial file (decision 0050), and checks on the trace table's cells.

### 8.3 Checking a route on the real software

A route is the device's behaviour, so it should be the route the real calculator takes. Each lesson's keys are run once on the makers' software on Simon's machine (the `nspire-solver` and `classpad-solver` skills, from the emulator check lists in the evidence repository); `checked` records when. A lesson not yet checked is offered as it is, with no note to the student (section 14, item 5); an error found later is fixed then. Where CASSim's route differs from the device's because something is not built, the lesson is not written yet.

## 9. Where the code goes

```
cassim/device/lessons.py        Lesson, Step, Act, Done, Start, Challenge; Session (the gate's
                                answers, Back, the route still to do); pure Python, no Flet
cassim/device/lesson_file.py    the tutorial file: lessons read and written as JSON (section 15)
cassim/device/tutorial_check.py the checker: a lesson's names against a device, its route played
cassim/app/tutorials_panel.py   the panel and the phone strip: one for every app (SDD-15)
cassim/app/lesson_panel.py      what every app's ui/tutorials.py does the same: the lesson chosen, progress,
                                Check; on the calculators My tutorials and Show me's playback too
cassim/app/my_tutorials.py      imported tutorials: Import, keep, list, Remove (section 15)
devices/nspire/lessons.json     the Nspire's lessons, as a tutorial file
devices/nspire/lessons.py       the run of an Nspire lesson, its named checks and vocabulary
devices/nspire/ui/...           the gate hook, the glow, the lesson layout
devices/classpad/lessons.json   the ClassPad's lessons, as a tutorial file
devices/classpad/lessons.py     the ClassPad's menu lookups, named checks and vocabulary
devices/classpad/ui/...         act(), the gate hook, the glow, the lesson layout
```

- A device never imports another device; both import `cassim.device.lessons`.
- The Scientific app keeps its own `tutorials.py` for now. Its lessons are key tuples and fit the new model as steps of `Key` acts with `Did`, so it can move to the shared session and panel later; that goes in PLAN.md section 12 as a follow-up with the trigger "when the Scientific panel is next changed". Until then two panels exist, and `tutorials_panel.py` copies the Scientific panel's order and wording so the student sees no difference.
- PLAN.md section 3's architecture map gains the new modules in the same commit that adds them.

## 10. Tests

| Test | What it proves |
|---|---|
| Every lesson's route runs on the local engine from `Start` to the end, and each `Result` equals its `expect` | The lessons are true (section 6.3) |
| Every `Menu` path, `Key` name, `Soft` label, `Tap` target and `Fill` field resolves against the device's own data | A lesson cannot ask for something that is not there, and a renamed menu item breaks the test, not the student |
| Every act of every route passes the gate, and a sample of other acts does not and leaves the document unchanged | The gate (FR-TUT-003's rule) |
| Each challenge's check fails on the start document and passes after its model answer | Test me can be passed, and is not passed by doing nothing |
| A lesson started over a document with unsaved work gives the same document back, after a close and after a simulated reload | Section 7 |
| Turning Tutorials on from each view and off again returns to that view; a phone keeps Handheld | Section 3.2 |
| The panel's labels are sentence case and its colours are tokens (`tests/test_interface_rules.py` already covers a new panel) | SDD-15 |
| One browser test per device: a short lesson in Guide me by taps, at tablet and phone sizes | It works in the built app by touch |

## 11. Requirements

The requirements this section proposed (FR-TUT-001 to -007, 2026-12-03) were merged with the Scientific app's (FR-FX-TUT-001 to -010) into one set for every calculator app: SRS section 4.13, FR-TUT-001 to -012 (Simon, 2026-12-16). The table under that section maps each old ID to its new one; the proposed ones went as follows: 001 to FR-TUT-005, 002 to FR-TUT-007 (as built: the lesson beside the handheld, or over its screen and tucked to a tab on a phone), 003 to FR-TUT-002 and -003, 004 to FR-TUT-004, 005 to FR-TUT-008, 006 to FR-TUT-006 and 007 to FR-TUT-009.

## 12. First lessons

**Built for the Nspire (2026-12-05):** all six Getting started lessons and every Methods and Specialist lesson in the table below (`devices/nspire/lessons.py`); the first four Getting started lessons were checked on the emulator (2026-12-04), the rest are in the check list's rows T7 onward. The ClassPad has its four (section 8.2). The General lessons are not written yet (section 14, items 6 and 7).

**More Nspire lessons (2026-12-12):** twenty more, each on one topic and independent of the others, so any can be dropped: Algebra (exponential and trigonometric equations, an inverse function; for Specialist modulus, conjugate and reciprocal, roots of a complex number, a polynomial factorised over the complex numbers), Calculus (a local maximum, a tangent, an antiderivative, area between curves; a differential equation for Specialist), Probability (inverse normal, a discrete distribution's mean and variance, a conditional normal probability, how many trials), Vectors for Specialist (length, dot and cross products; the angle between two lines; where a line meets a plane) and, for General, Recursion and finance (a recurrence relation, loan repayments). Their routes are in the check list's rows after T21. Left for when CASSim has them: slope fields and Diff eq graphs, sliders, Relation graphs (complex loci), parametric graphs.

**More Nspire lessons (2026-12-15):** seven more, independent of the others: Explore a family of graphs with a slider (Methods; `a·x²` offers a slider, then the slider is stepped); for General, Summary statistics of a list (One-variable statistics on a sheet, then the IQR from `stat.`), A box plot and a histogram and A scatterplot and the least squares line (Data & Statistics pages), Fit a line to two lists (Linear regression (mx+b) on a sheet, `stat.r` and a prediction with the saved f1), An investment with regular deposits (`tvmFV` and `tvmN`; Loan repayments already has `tvmPmt`); and for General and Specialist, Simultaneous equations with a matrix (Create ▸ Matrix…, then `rref`). The data lessons start with their lists already in the sheet. Not written: a Finance Solver lesson, as the solver works a box out with [enter] in that box, which a lesson's acts cannot ask for yet (`Fill` and OK only); Loan repayments and the new investment lesson use the TVM functions instead.

Short lessons: three to seven steps and at most about four results, so that Back stays quick and a lesson fits a few minutes of a class. Each belongs to a course list; a lesson can be in more than one. Titles are CASSim's own.

**Getting started (both devices, every course)**

| Lesson | The student learns |
|---|---|
| Set up for your course | Where the angle, exact or decimal and real or complex settings are, and how to read them from the status line |
| A first calculation | Enter, read an exact answer, get its decimal form, use the last answer |
| Fix a mistake | Recall an earlier entry, change it and calculate again |
| Store and use a value | Store to a variable, use it, clear it |

**Methods and Specialist**

| Lesson | Nspire | ClassPad |
|---|---|---|
| Solve an equation | `menu` ▸ Algebra ▸ Solve, exact solutions, then with a domain restriction | Action ▸ Equation/Inequality ▸ solve, or Interactive with the dialog |
| Define a function and use it | Define, then `f(2)` and `f(x+h)` | Define from Math3, then the same |
| Expand and factorise | Algebra ▸ Expand and Factor | Action ▸ Transformation |
| Differentiate and find a gradient | The derivative template; the derivative at a point | The `diff` key or Interactive ▸ Calculation |
| A definite integral | The integral template, exact then decimal | The `∫` key with bounds |
| Graph a function and set the window | A Graphs page, the entry line, Window settings | The Graph Editor, tick the line, View Window |
| Find a turning point and the intercepts | Analyze Graph ▸ Minimum, Zero; Trace to x = 0 for the y-intercept | Analysis ▸ G-Solve ▸ Max, Root, y-Intercept |
| Where two graphs meet | Analyze Graph ▸ Intersection | G-Solve ▸ Intersection, ◀ ▶ for the next |
| A table of values | The function table | Table Input and the table |
| Where a graph rises and bends | | The Summary Table's signs of f' and f'' (2026-12-25) |
| Normal and binomial probabilities | The distribution wizards | The distribution commands with Interactive's dialog |
| Solve simultaneous equations | Solve with `and`, or the system template | The simultaneous-equation key |
| Complex solutions (Specialist) | cSolve; rectangular and polar forms | Complex mode, solve; compToPol |

**General (Nspire; ClassPad when its Statistics application is built)**

| Lesson | The student learns |
|---|---|
| Enter a list and get its summary statistics | Name a column, type the data, One-Variable Statistics; where the quartiles are |
| A box plot and a histogram | A Data & Statistics page from the same list |
| A scatterplot and the least squares line | Two columns, the plot, the regression and its coefficients |
| A recurrence relation | Start value, then repeat the rule with the last answer |

The list is checked against what each device has built when the lessons are written; a lesson for something not built is left out, not greyed.

**Lesson ids** (the same lesson has the same id on both devices): `set-up-for-your-course`, `first-calculation`, `last-answer`, `fix-a-mistake`, `store-a-value`, `solve-from-the-menu`; `solve-an-equation`, `define-a-function-and-use-it`, `expand-and-factorise`, `solve-simultaneous-equations`, `differentiate-and-find-a-gradient`, `a-definite-integral`, `graph-a-function-and-set-the-window`, `find-a-turning-point-and-the-intercepts`, `where-two-graphs-meet`, `a-table-of-values`, `normal-and-binomial-probabilities`, `complex-solutions` (Specialist only). **ClassPad: all built (2026-12-05, section 8.2).**

## 13. Build order

| Slice | What | Notes |
|---|---|---|
| 1 | `cassim/device/lessons.py`: the model and the session, with tests on a toy device | No UI |
| 2 | `cassim/app/tutorials_panel.py`: the panel, from the Scientific one's order and wording | Shown in a test harness only |
| 3 | Nspire: the gate hook, the glow on keys and menu items, the lesson layout and the view switching; the four Getting started lessons | First visible slice; behind Tutorials in the View section |
| 4 | Nspire: the stash and restore (section 7), then the Methods lessons a few at a time | Each lesson with its route test. Built 2026-12-05: every Methods and Specialist lesson of section 12, with dialogs and Graphs pages (section 8.1) |
| 5 | ClassPad: `act()` with no behaviour change, then as slices 3 and 4 | After the ClassPad's 2D input decision, so lessons are not written twice |
| 6 | Phone strip; the browser tests; the help pages (`docs/wiki/`), SDD-15 section 8.1's table | |
| 7 | Routes checked on the makers' software; the Scientific app moved to the shared session and panel | Needs Simon's machine |

## 14. Decided (Simon, 2026-12-04)

Where a line here differs from a section above, this line stands; the section is brought into step when the tutorials are built.

1. **The lesson layout:** as section 3.1. With Tutorials on, Computer and Tablet views show the handheld layout as one column and the lesson as the other. In a narrow window and on a phone the lesson slides over the device's screen from the right, with a tab that keeps the step and the next key in view while it is out of the way (section 3.3; Simon, 2026-12-05, replacing the lesson beneath the device, which squeezed the handheld too small).
2. **Views during a lesson:** with Tutorials on, only Handheld view is available; Computer view and Tablet view are greyed in the CASSim menu (this replaces section 3.2's closing of the panel).
3. **Typing steps are free** (section 5.2): agreed.
4. **Expected results are written in the lesson and proved by tests** (section 6.3): agreed.
5. **Unchecked lessons** are offered as they are, with no note to the student (this replaces section 8.3's note); an error found later is fixed then. The emulator check lists still record which routes have been run on the makers' software.
6. **Priority:** the introductory lessons and the Methods lessons are Should. The rest are Could, for after the ClassPad has caught up.
7. **The first course:** Methods first, then General on the Nspire, then Specialist's extras: agreed.

**Later:** name the courses more generally than Methods, Specialist and General, so the lessons are not tied to the Victorian and Australian curriculum.

## 15. Custom tutorials (decision 0050)

Teachers, and students, can write a tutorial as a file, share it and import it into Noether or Cauchy. Decision 0050 holds the details; in short:

- **The file** is JSON: `"format": "cassim-tutorial"`, `"version": 1`, the one app it is for (`"device": "nspire"` or `"classpad"`) and one or more lessons in the section 5 model, written as data: each act is one of `key`, `soft`, `menu`, `type`, `tap`, `fill`, `point`, each outcome one of `entry`, `result`, `holds` (or none: the route's last act). A lesson may hold guided steps and a Test me challenge. Files are named as documents are (`quadratics.n.cassim`); Import tells a tutorial from a document by `format`.
- **The built-in lessons are in the same format**, in `lessons.json` in each device's package, read by the same codec (`cassim.device.lesson_file`). Section 9's "the lessons (data)" are now these files; `lessons.py` keeps the run of a lesson, the named checks and the device's vocabulary.
- **The checker** (`cassim.device.tutorial_check`) reads a lesson against the device's `Vocabulary` (keys, soft keys, menu paths, checks, taps, start pages) and can play its route on a runner, as section 10's route-running tests do. Every message names the lesson and the step. Import checks names only; the tests play every built-in lesson, and the author plays an imported one with Show me.
- **In the app:** the panel's title row has a ⋯ menu with Import tutorial… and Remove this tutorial (SDD-15: greyed, not hidden, when it cannot be chosen; both greyed during a lesson). Doc ▸ Import file… hands a tutorial file to the panel. Imported lessons are kept in the app's storage, listed after the built-in ones as "My tutorials · <topic>: <title>", with ids `mine/<id>` so they never clash; progress works as for the built-in lessons. A file that does not fit is refused with the checker's messages; a lesson already kept is replaced only after asking; Remove asks first.
- **Help:** the wiki page "Writing tutorials" sets out the format with a complete example per app (the tests import and play both), and the help site serves the JSON Schema, `cassim-tutorial.schema.json`.
- **Later slices:** a share link carrying a tutorial; Record, in the ⋯ menu, writing a lesson from what the author does.

## 16. Topics (Simon, 2026-12-16)

The lessons are filtered by **topic**, never by course: CASSim is not tied to the VCE, so there is no Methods, Specialist or General filter (the lessons' `course` tags stay in the data, unused by the list).

- **One fixed, course-neutral list**, `cassim.device.lessons.TOPICS`, shared by all three apps: Getting started, Number, Algebra, Functions and graphs, Programs, Trigonometry, Calculus, Complex numbers, Matrices and vectors, Sequences, Finance, Probability, Statistics, and Other (for an imported lesson nothing places). Every built-in lesson has one of the others (the tests check it, in every Scientific model family too); the Scientific app's `Lesson` has a `topic` field from the same list.
- **The file:** a lesson's `topic` (optional, one of the list; another word is refused with the list). It replaced `category` without a version bump, since files are read leniently: a file written before topics has its `category` read as a topic (by name, or an older group such as Graphs, Vectors, Matrices or Recursion and finance), else a title written "Topic: Title" gives it (the prefix is taken off the title), else Other. A file is written with `topic` and no `category`. A CASSim from before topics refuses a file with `topic` as an unknown field.
- **The panel:** above the lesson list, a dropdown with All topics first, then only the topics that have lessons in this app (and, in the Scientific app, on this calculator), in the list's order; it is left out when every lesson has one topic, and locked during a lesson as the lesson list is. A topic narrows the list (My tutorials' lessons too, shown as "My tutorials · Topic: Title"); the lesson open stays when it is in the topic, else the topic's first lesson is picked, and "n of m done" counts the lessons listed. A remembered topic with no lessons here (another calculator's) lists every lesson. A lesson just imported is picked, and the topic goes back to All topics if it would hide it.
- **Remembered** in the app's own storage with the rest of the tutorial state: `Progress.topic` in Noether and Cauchy, `topic` in the Scientific app's preferences.
- **Every view:** the dropdown is a Material dropdown like the lesson list, so it works by touch, mouse and keyboard; over the device (Handheld view, a narrow window, a phone) it scrolls with the lesson list below the title row.
