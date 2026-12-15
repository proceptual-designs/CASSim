# 0050: Custom tutorials: a tutorial file teachers write, share and import

Status: accepted 2026-12-06 (Simon). Requirements: FR-FX-TUT-007, FR-FX-TUT-008, FR-FX-TUT-009, FR-FX-TUT-010. Design: SDD-17 section 15. Uses the app names of decision 0048 and the file names of decision 0049; follows decision 0040 (nothing runs on import).

## Context

Noether and Cauchy have built-in tutorials (SDD-17): lessons with Guide me, Show me and Test me. Teachers want to write their own for their classes and share them; students may too. Simon's answers (2026-12-06): the authors are mainly teachers; the built-in lessons should move to the same format; a shared tutorial may hold both guided steps and a Test me challenge; a Record mode may come later, unobtrusively (a ⋯ menu inside the tutorial).

## Decision

1. **The format.** A tutorial is a JSON file a person can write by hand:

   ```json
   {"format": "cassim-tutorial", "version": 1, "device": "nspire", "lessons": [ ... ]}
   ```

   Each lesson has an `id`, `title`, `category` (from 2026-12-16 a `topic` from a fixed list, the `category` of an older file read as one: SDD-17 section 16), `course`, `problem`, an optional `start` (course settings, pages, functions already drawn, a graph window), `steps` and a `challenge`. A step has `say`, `do` (the route: a list of acts), an optional `done` (when it is finished), `why` and `expect`. The acts are `key`, `soft`, `menu`, `type`, `tap`, `fill` and `point`; the outcomes `did` (the default, left out), `entry`, `result` and `holds`. The challenge has `problem`, `check`, a model `answer` and a `hint`. The file may give a `title`, an `author` and `$schema`. The codec is `cassim.device.lesson_file` (pure Python, no Flet); it writes each act on one line, so files stay readable.
2. **One app per file.** `device` names it (`nspire` or `classpad`; the names a person sees are Noether and Cauchy). A file for another app is refused by that app's name: "this tutorial is for Cauchy, not Noether". A file may hold several lessons. Files are named as documents are (decision 0049): `quadratics.n.cassim`, `quadratics.c.cassim`. Import tells a tutorial from a document by its `format` field, not its name, so Doc ▸ Import file… takes either.
3. **Ids.** A lesson's id is lower-case letters, digits and hyphens, unique in its file. In the app an imported lesson's id is `mine/` and the file's id, so it never clashes with a built-in lesson; progress is kept under it as for any lesson.
4. **Data only.** A file holds no code. Its acts and checks come from the device's fixed vocabulary (the keypad's key names, the menus' labels, the named checks `LessonRun.holds` answers); the maths in it is typed into the entry line and goes through CASSim's own engine; its words are shown as plain text, with `[key]` drawn as a keycap. Nothing in a file runs on import (as decision 0040 has for programs): its acts run only when a lesson is started, through the same gate as the built-in lessons'.
5. **Validation and the checker.** Import reads the file (errors say where: "lesson 2, step 3, act 1: unknown act 'kye'") and then checks it against the device (`cassim.device.tutorial_check`): every key, soft key, menu path, check, tap and start page must be the device's. A file that fails is refused with the messages, each naming the lesson and step, and nothing is kept. The checker can also play a lesson's route as Show me does and report the first step that does not finish, a stated screen the engine did not give, and a challenge whose model answer does not pass its check or that passes before anything is done. The tests play every built-in lesson that way. Import in the app checks names only: playing needs the engine, which in the browser runs in another worker, so the author plays the lesson with Show me after importing it.
6. **Limits.** At most 256 KB, 50 lessons, 30 steps a lesson, 40 acts a route, 1,000 characters of words and 200 of a name. Unknown fields are refused, so a misspelt field is found rather than ignored.
7. **Storage and My tutorials.** An imported file's lessons are kept in the app's own storage (IndexedDB in the browser), as a tutorial file again, beside the tutorials progress. They are listed after the built-in lessons, as "My tutorials: <title>". Importing a lesson whose id is already kept asks before replacing it. The Tutorials panel has a ⋯ menu with Import tutorial… and Remove this tutorial (greyed for a built-in lesson, and both greyed during a lesson); Remove asks first (Cancel, then Remove) and forgets the lesson's progress.
8. **The built-in lessons are tutorial files.** Each device's lessons are in `lessons.json` in its package, read with the same codec when the module loads, in the order the picker lists them. The Python names the tests use (`lessons.FIRST_CALCULATION`) stay, looked up by id.
9. **Sharing.** For now a tutorial is shared as a file. A share link holding a tutorial, and a Record mode that writes a lesson from what the author does (in the panel's ⋯ menu), are later slices.
10. **Versions.** `version` is 1. A file with a later version is refused with a message to update CASSim, never guessed at. A change that old files still satisfy keeps version 1; one that they do not raises it, and CASSim then reads both.
11. **The schema.** The format is also a JSON Schema (draft 2020-12), `docs/wiki/cassim-tutorial.schema.json`, published with the help pages at `https://help.cassim.app/cassim-tutorial.schema.json`. The tests hold the schema and the codec together (the act and outcome names, the fields, the limits) and validate every built-in lesson against it. jsonschema is a test dependency only.

## Consequences

- A teacher writes a tutorial from the help page "Writing tutorials" (a complete example per app, the vocabulary, the checks per device), imports it, and plays it with Show me.
- The built-in lessons and a teacher's go through the same reader, so a new field or act is added once, to the codec, the schema and the help page together.
- Not done in this slice: playing a route at import in the app; a share link; Record.
- Tests: `tests/device/test_lesson_file.py` (round trip, located errors, the schema), `tests/device/test_tutorial_check.py` (the checker, the help page's examples), `tests/app/test_my_tutorials.py` (import, refuse, keep, list, replace, remove, in both apps), `tests/devices/classpad/test_classpad_lessons.py` (the checker's player on the ClassPad app), `tests/unit/test_wiki_site.py` (the schema published), `tests/unit/test_bundles.py` (the lessons in the build), `tests/e2e/test_classpad_browser.py` (the lessons listed and a tutorial imported in the browser).
