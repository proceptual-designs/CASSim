# SDD-18. HP Prime device (Pascal)

Status: **draft for discussion, not agreed; nothing is built.** Pascal stays "coming soon" in Home until Simon says otherwise. Requirements: FR-HPP-001 (go or no-go), FR-HPP-002, FR-PROF-001 to FR-PROF-009, NFR-LEG-005, NFR-LEG-006, NFR-LEG-008. Milestone M9 (PLAN.md), Won't for now in the SRS; a "go" changes that priority first.
Conventions: clean room (decision 0028). Behaviour, structure, names, syntax and key positions follow the device; wording, artwork, icons and fonts are CASSim's own. Colours and textures need not match (Simon, 2026-12-25): the aim is close enough to help a student learn, with the affordances CASSim's other apps have.

---

## 1. Sources

- **Emulator:** HP Prime Virtual Calculator 2.4.2 (CAS 1.5.0), check 1, 2026-12-25: 46 rows, in the evidence repository (`docs/testing/prime-check1-results.md`, screenshots `prime-shots/`). Rows are cited here as HP*n*. The complete menus are there (HP26 to HP28, HP31) and are not repeated here.
- **User's guide**, 2014 edition (`references/prime/`): older than the emulator, so the emulator wins.
- **Licence:** read in full (HP1). It forbids reverse engineering, and says nothing about screenshots, teaching or publishing results. Results are learnt by using the software only, and no screenshot goes in the build or on a site.

What one check cannot tell: how the apps other than Function behave in depth, and how the CAS answers a whole VCE paper. Those are for check 2 (section 8).

## 2. What is different about this calculator

1. **Two calculators in one.** Home works in decimals (12 significant digits); the CAS view is exact. Each has its own key, history and soft buttons. They share one angle setting (HP7) and can read each other's variables, but `a` and `A` are different names (HP12).
2. **Apps with three views.** Every app has Symb (define), Plot (draw) and Num (table or data), each with a Setup page. A student learns the pattern once. Statistics, Inference and Finance use the same three keys.
3. **Six soft buttons** under the screen change with what is on it; much that is in a menu on the other two calculators is here.
4. **Entry is textbook 2D,** and typed `/` and `^` take in everything after them until → (HP2).
5. **It rarely refuses.** Many entries the other two reject get an answer or an empty bracket (HP24).

## 3. Where a student is caught out

Each of these gives a believable wrong mark in an exam, so none should be smoothed over in silence. **Copy the device's answer and say what happened** (Simon, 2026-12-26):

- where the device gives an error, the error, with a message in CASSim's own words that says what to type instead;
- where it gives an answer that is easily misread, the same answer with a warning flag beside it, as Noether's warning triangle (FR-CALC-007), that opens the explanation.

| Entry | The device | Pascal |
|---|---|---|
| `2(3+4)`, `x(x+1)`, `(x+1)(x-1)`, `1/2x` in CAS | A syntax error; Home accepts `2(3+4)` (HP10, HP11) | The error, with our words: a `*` is needed there |
| `ab` in CAS | One name, not a × b | The same; the note says so when `a` and `b` both have values |
| `stddev`, `stddevp` | `stddev` is the population value and `stddevp` the sample value, against what the names suggest (HP20) | The same values, with the warning flag, saying which is which |
| `quartiles` in CAS | Picks data values: 4 and 36 for the squares from 1 to 64, where Statistics 1Var has 6.5 and 42.5 (HP20, HP37) | The same, with the warning flag, naming the app that uses the school's rule |
| `x^2+3` typed | x to the power 2+3 until → is pressed (HP2) | The same: the 2D line shows it |
| `binomial(n,k,p)`, `binomial_cdf(n,p,k)` | The order changes between the two (HP23) | The same, and the order shown while typing (the device shows none) |
| `solve` with no real solution | An empty bracket, even with Complex on; Use 𝑖 is the setting that matters (HP14) | The same, with a note |
| `[1,2]+[1,2,3]` | `[2 4 3]`, no error (HP24) | The same, with a note |
| `(x^2-1)/(x-1)` | Left alone until `simplify`, or with Simplify at Maximum (HP10) | The same |

## 4. Layouts

The screen is 320 × 240 in both of the device's layouts, with the same text, lines and keys; only the place of the keys changes (HP43 to HP46). They map onto CASSim's views:

| CASSim view | From the device | Ours |
|---|---|---|
| **Handheld** | Upright: screen, then the app keys and wheel, then the main keys | The screen takes the width; keys at least the size SDD-15 asks for touch |
| **Tablet** | Sideways: screen at the left, all the keys at the right | The device leaves an empty strip under the screen (28% of the height). The screen should grow into it, showing more history and a taller graph |
| **Computer** | None: the device has no layout without keys | CASSim's own, as in Cauchy: menus at the top, app tabs, a wide work area, typing first |

The keys are three blocks (HP3): app keys around a wheel, three rows of six, four rows of five. The blue and orange second labels are kept. The wheel becomes four arrows. On a computer, F2 to F9 reach the app keys, as the emulator has them (HP2).

## 5. Architecture

- A plug-in package `devices/prime` that imports no other device (decision 0032), with a third dialect over the shared CAS (SDD-16 section 3.1).
- **Two evaluators' settings, one engine.** Home is the same engine with decimal results at 12 digits; Intelligent Math (exact answers in Home, HP5) is then only a setting.
- **Shared already:** distributions, intervals and tests, quartiles by halves, the 2D maths editor, the lesson runner, documents, appearance, the engine worker.
- **To share when Pascal is built, and not before:** the spreadsheet's and statistics graphs' calculations (PLAN.md section 12, A24).
- **Not to share:** screens, menus and wording. The Symb, Plot and Num pattern is this device's own.

## 6. Scope

| Release | Content | Course |
|---|---|---|
| 1 | Home and CAS views, Toolbox, templates, settings; Function (Symb, Plot, Num, the Fcn tools and Trace); Advanced Graphing for circles and regions | Methods, Specialist |
| 2 | Statistics 1Var and 2Var, Inference, Finance, Sequence, Solve, Spreadsheet, Parametric and Polar | General, Specialist |
| Greyed | Geometry, Graph 3D, Explorer, Data Streamer, Triangle Solver, Linear Solver, Python, programs (HP PPL), Exam Mode, RPN entry | |

## 7. Decisions for Simon

| # | Question | Recommended |
|---|---|---|
| P1 | Go or no-go (FR-HPP-001): do any of the students or teachers it is for use a Prime? | Hold until Cauchy matches Noether and a stable release is out |
| P2 | The entries in section 3: copy and explain, or correct them? | **Decided 2026-12-26: copy and explain** (section 3) |
| P3 | Advanced Graphing shades `y>x` and `y≥x` alike, with no boundary line (HP40). Courses draw a dashed or a solid line. | Draw the line, as an affordance, and list it in `deliberate-differences.md` |
| P4 | A graph has no label on it (HP32). Noether labels every graph from entry. | Label them, as in Noether |
| P5 | The default theme: the device's is light, CASSim's dark | CASSim's |
| P6 | Python in the first releases (SRS Q22)? | No: greyed; Pseudocode & Python is one tap away in Home |
| P7 | HP's name and the Prime's in the app's description (decision 0048 has the app called Pascal) | As for Cauchy: named only to describe what it follows |

## 8. Before building

1. **Check 2 on the emulator:** CAS answers for entries shaped like Methods and Specialist questions, with our own numbers; the Solve, Sequence, Finance and Inference apps in depth; what the Insert key does.
2. **A corpus** (`corpus/prime/`) from checks 1 and 2, as for the ClassPad, before any screen.
3. Then the slices, as in SDD-16 section 7: dialect, Home and CAS views, Function, and an emulator check before release 1.
