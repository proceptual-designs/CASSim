# Deliberate differences from the devices

CASSim aims to be close enough not to confuse a student or teacher (decision 0028 and the SRS). Where it differs from a device on purpose, the choice is listed here with its reason and evidence (decision 0052). Add a row in the same commit as the change; remove it if the choice is reversed. Evidence files are in the evidence repository.

## Cauchy (ClassPad)

| What | The device | CASSim, and why | Evidence |
|---|---|---|---|
| Inequality shading | A 50% checkerboard of the line's full colour; an overlap shows the later line's dots | A pale blend of the line's colour, where overlaps mix and stand out; Graph Format's Inequality Plot ▸ Intersection shows the overlap alone, as on the device (Simon, 2026-12-13) | check 4, Q10 |

## Noether (TI-Nspire)

| What | The device | CASSim, and why | Evidence |
|---|---|---|---|
| Dragging an axis | Scales both axes | Scales the dragged axis alone, so one axis can be stretched without the other | run 11 L4 (also runs 6, 8) |
| Tick spacing typed on an axis | Kept however many ticks it draws (160, or none in view) | Automatic again while it would draw fewer than 2 or more than 60 ticks, so the axis stays readable | run 11 L7 |
| Long press on a touch screen | No menu (mouse; touch not seen) | A long press opens the context menu, since a touch screen has no right-click | run 11 L9 |
| A dragged curve's numbers | The plot label rounds shorter than the entry line (`15.5` beside `15.49`); a dragged line's constant moves only in steps of 0.01 | One rounding for both, finer steps in a narrow window, so small moves still show | run 11 P2 |
| The typed-bound box at the bottom edge | Clipped or hidden | Kept on the plot, so it is never cut off | run 11 P7 |
| nfMax or nfMin with no true extremum | `nfMax(-ⅇ^(-x),x)` is `2301.`, where its numbers underflow, with an underflow warning | `1.ᴇ13`, where the search ends, with a warning that the value only approaches a limit | run 11 Q6 |
| Data & Statistics prompt | Small grey text | The size of the axis names, greyed until a list is chosen, so the two axis boxes match (Simon, H2/H10) | SDD-07 |
| A parametric or polar graph's t or θ range | Typed in boxes on the entry line (guidebook; to check, AB1) | A line under the entry that opens a dialog, as Window settings does, so the range is easy to change by touch | simulator-todo AB1 |
| An equation template's letters | Boxes for m, b, h, k and so on (to check, AD3) | The form typed in as text, its letters to be typed over, until the device's boxes are checked | simulator-todo AD3 |
