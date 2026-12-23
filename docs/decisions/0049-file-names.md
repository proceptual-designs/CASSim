# 0049: File names for Import and Export: `.cassim` with the app's letter, `.pseudo` with a settings line

Status: accepted 2026-12-06 (Simon). Requirements: FR-DOC-010, FR-DOC-004, FR-DOC-006, FR-EDT-003. Amends decision 0033 item 6 (the file endings); uses the app names of decision 0048.

## Context

Export wrote calculator documents as `<name>.cassim.json` and programs as `<name>.py` or `<name>.pseudo.txt`. A folder of exports did not say which app a document was for, and the double endings were long. A program's file held only its text, so its number and angle modes were lost on the way out and back in.

## Decision

1. **Calculator documents end in `.cassim`.** The content is the same JSON as before. Export suggests `<name>.<letter>.cassim`, the letter naming the app: `homework.n.cassim` (Noether), `homework.c.cassim` (Cauchy), `homework.s.cassim` (Scientific), and `.p.cassim` kept for Pascal. The letters are in one table, `cassim.devices.LETTERS`, beside `NAMES`; `cassim.devices.export_name` gives the suggested name.
2. **Import takes the new and old endings.** Import offers `.cassim` files and `.json` ones (the old `.cassim.json`). The app named inside the file decides, not the ending: another app's document is refused by that app's name ("this document is for Cauchy, not Noether"), in every app. An imported document keeps the name inside the file. A name typed into Save as loses any document ending (`.n.cassim`, `.cassim`, `.cassim.json`, `.json`; `cassim.doc.library.clean_name`).
3. **The picker on Apple devices.** Safari on an iPhone or iPad greys out a file whose extension it does not know when the picker filters by extension. So in the browser on iOS, and on macOS (an iPad's Safari reports itself as a Mac), a picker for `.cassim`, `.pseudo` or `.py` files offers every file; the app checks what it reads. Pickers for CSV, XLSX, JSON and text files still filter there, and every other browser filters as before (`cassim.app.shell.picker_filter`).
4. **Programs.** Pseudocode & Python exports `<name>.pseudo` (was `.pseudo.txt`) or `<name>.py`. The first line is a settings line, a comment in the file's own language: `#` for Python and `//` for pseudocode, the comment every syntax preset accepts (Strict refuses `#`):

   ```
   # cassim: angle=degree language=python number=exact version=1
   // cassim: angle=radian language=pseudocode number=approx version=1
   ```

   (From 2026-12-23 the line also has `domain=real` or `domain=complex`, the Real or Complex button; a file without it opens as Real.)

   The keys are sorted, one `key=value` each: the angle (`radian`, `degree`), the language (`pseudocode`, `python`), the number mode (`approx`, `auto`, `exact`) and the format version. These are the settings a program keeps; the syntax preset, Euler's `e` and the run limits are not settings a user changes in the app yet, so they are not written. A later key joins the sorted list.
5. **Reading the line.** Import takes the line off and applies it: the editor never shows it, and it is never run or translated. Export writes it back, so a file round-trips. A file without the line (an old `.pseudo.txt`, a plain `.py`) opens in the language that is showing, with the default modes (Approx, Radian). A key CASSim does not know is ignored, and a value it does not accept falls back to the default, so an odd line never stops a file opening. A first line that starts `# cassim:` or `// cassim:` but has none of the known keys (angle, language, number, version) is the program's own comment and is kept. Nothing runs on import (decision 0040). Saved programs and share links keep their JSON form and are unchanged (`cassim.devices.pseudocode.file_header`).

## Consequences

- Files exported before this change still import.
- Tests: `tests/device/test_devices.py` (names per app), `tests/devices/nspire/test_import_another_app.py`, `tests/devices/classpad/test_classpad_main.py` and `tests/devices/scientific/test_scientific_ui.py` (export names, Import's endings, names), `tests/devices/nspire/test_library.py` (name tidying), `tests/app/test_file_picker.py` (the picker on Apple devices), `tests/devices/pseudocode/test_file_header.py` and `tests/app/test_pseudocode_view.py` (the settings line).
- Whether Safari on an iPhone or iPad offers a `.cassim` file to pick can only be checked on the device; it is on the batch's checklist for Simon.
