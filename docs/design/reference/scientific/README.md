# Scientific calculator layout reference (design input)

No screenshots are kept here yet. The six keypad layouts of CASSim Scientific (Casio fx-82 series, Abacus SX-II series, Sharp EL-531 series, HP 10s series, TI-30XS MultiView, TI-34 MultiView; SDD-14 section 4.2) were laid out from the keypad pictures and key sequences in the makers' manuals (the TI guidebooks have no keypad picture, so the TI key positions come from TI's product pictures on its website), which are in `references/scientific/` in the evidence repository:

| Manual | Layout |
|---|---|
| `fx-82AU_PLUS_II_EN.pdf`, `How-Do-I...fx82-and-fx-100AU.pdf` | Casio fx-82 series (and the deferred fx-100 series, FR-FX-UI-006) |
| `ABACUS SX-II MATRIXn manual.pdf` | Abacus SX-II series |
| `Sharp EL-531TH operation guide.pdf` | Sharp EL-531 series |
| `HP 10s+ user guide (EN).pdf` | HP 10s series |
| `TI-30XS MultiView guidebook (EN).pdf` | TI-30XS MultiView (and TI-30XB MultiView) |
| `TI-34 MultiView guidebook (EN).pdf` | TI-34 MultiView |

If a layout screenshot of a maker's emulator or a photograph of a calculator is taken as design input, it goes in this folder, named `layout-<maker>-<what it shows>.png`, and gets a row in a table here, as in `../nspire/README.md`. Images in this folder are kept locally only (`.gitignore`) and never go in the build. Reference only: no maker's logos, artwork or keypad graphics are shipped; CASSim's keys are its own drawing (SDD-14 section 2).

Not kept here:

- Evidence of what the emulators show (the fx-82AU PLUS II and SX-II check): `docs/testing/emulator-scientific-results.md`, with the screenshots in `docs/testing/scientific-shots/`, once the run in `docs/testing/emulator-scientific-capture.md` is done.
- CASSim's own first sketch of the calculator: `docs/design/mockups/cassim_fx_interactive_mockup.html`.
