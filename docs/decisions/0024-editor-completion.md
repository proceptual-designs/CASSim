# 0024 Editor completion: lists, matrix rows and columns, touch selection, tall radicals (M2d)

Date: 2026-11-08. Status: built and checked in the browser (headless Edge). Screenshots in
`docs/testing/app-shots/2d-*.png`. Code: `device/editor.py`, `app/entry.py`, `app/ui.py`; tests
`tests/device/test_matrix_list.py` and `tests/app/test_entry_touch.py`.

## What

**List template** (`Kind.LIST`). Not on the device, whose lists are typed as `{1,2,3}` text and still
can be. It is a one-row grid drawn with braces. A comma inside an element ends it and the text after
the cursor starts the next element; Backspace at the start of an element undoes the comma. It reads as
`{a,b,c}`. It is the last cell of the Templates menu, after the device's 25 icons, and the template key
action takes a count (`list:4`).

**Cells of a matrix** (`Editor.cell_sel`, `select_cells`). Since 2026-12-11 this follows emulator
run 9 (R9-D4; decision 0017): a selection is a block of cells from the cursor's cell. Shift+Up/Down
(the keypad's shift, then up or down) grows it a cell at a time down or up a column; Shift+Left/Right
on the Nspire take the cell's text first, then whole cells along the row; Alt+Shift+Left/Right grow it
along the row at once. (Before, Shift+Up/Down selected whole rows and Alt+Shift+Left/Right whole
columns, on the Computer keymap only.) Selected cells are highlighted. Copy and cut take a matrix of
the block, and pasting a matrix of the same shape over a selection fills those cells (otherwise it
nests, as any paste does). Backspace or Delete removes the block's rows or columns when it covers
whole rows or whole columns, and otherwise empties its cells, which stay selected; typing over a
selection empties it first. Any move or click drops the selection.

**Selecting by touch.** A long press on the entry line extends the selection to that place, as
shift+click does. The keypad's shift key, pressed and then followed by a tap in the entry, does the
same and is used up by it, as it is for any key.

**Stretching radical.** The radical sign (square root and nth root) is set larger for a taller
radicand. `row_height` in `app/entry.py` estimates a row's height in lines of text (a fraction is the
sum of its parts plus the bar, a matrix is its rows, a power is raised a little); the sign's font size
follows it. It is an estimate, not a measured layout, so a very unusual radicand may be a little off.

## Not done, on purpose

- **Typed characters on other keyboard layouts** (Simon, 2026-11-08: cannot be checked here, so do it
  later). Flet's key event names the key, not the character: Shift+6 arrives as `6` with shift, so
  `app/keyboard.py` still maps shifted symbols with a US/AU table. An attempt was made (the page posts
  `event.key` over the `cassim` BroadcastChannel and the app uses it in place of the table) but it was
  taken out again because it had only unit tests and no way to run it on a UK, French or German layout.
  To pick up: page-side keydown listener in `tools/publish.py` (skip ctrl/meta, keep AltGr, ignore dead
  keys and composition), a `Bridge` method in `app/web.py` that returns the fresh character or waits
  about 20 ms for it, and a `typed_name` in `keyboard.py` that the key handler tries before `key_name`.
  The race between the DOM event and Flutter's own is the thing to test on real hardware.
- No stretching for brackets, absolute-value bars or the derivative and limit templates.
- No handles for selecting a row or column by touch; the keys are the only way.

## Caps Lock (added 2026-11-08, branch `keyboard-caps-lock`)

Flet's key event has no Caps Lock state, so with the lock on a typed letter came out small (`ans`,
not `Ans`). Fixed by tracking the lock in the app rather than reading it: `AppState.caps` is toggled
by the Caps Lock key (Flet reports it as `Caps Lock`) and by the keypad's ctrl then shift (the
handheld's CAPS, `ctrl+shift` in the keymap; `Keyboard.press` now lets a bound modifier pair through
instead of replacing the pending modifier). With the lock on, a typed letter swaps case, so Shift
still gives a small letter as on a PC. The title bar shows `CAPS`. Checked in the browser (key press
on, `aNS`, key press off, `b`) and by `tests/devices/nspire/test_state.py` and the `methods-caps-lock` flow.

Since 2026-12-27 the page says whether the lock is on: it reads `getModifierState("CapsLock")` on
every key and press, before Flet has it, and sends it over the BroadcastChannel the first time, when
it changes, and again after the window was left (`BODY_TAGS`, `Shell.caps_lock`). So a lock that was
on before the app opened, or turned over in another window, counts, and so does one a Chromebook
turns on with its own key combination. The Nspire app takes each change as its lock
(`AppState.caps_heard`), so the keypad's ctrl then shift still turns it over between them; the
ClassPad app, where `A` is not `a`, uses it for the letters typed on a computer (its own CAPS key is
for the soft keyboard). The scientific calculators take either case for a key, and text fields and
the code editor have the browser's own letters.

Limits: on the desktop there is no page to ask, so the Nspire app still follows the Caps Lock key
and the ClassPad app gives small letters. Tested with a stand-in for the lock, not a real keyboard,
Mac or Chromebook.

