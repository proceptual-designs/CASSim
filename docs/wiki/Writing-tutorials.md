# Writing tutorials

Noether and Cauchy each come with tutorials: short lessons that guide a student through a task on the calculator, step by step (Guide me), play it for them (Show me), then set a problem of the same kind (Test me). You can write your own, share them as a file and import them into the app. They are listed under **My tutorials** and work as the built-in lessons do. The built-in lessons are written in the same format.

A tutorial file is plain text in JSON. It is data only: it names keys, menu items and checks from the calculator's own vocabulary, and its words are shown as they are written. Nothing in it runs when it is imported, and the maths in it goes through CASSim's own engine.

## A complete example for Noether

Save this as `quadratics.n.cassim` (the `.n` says it is for Noether; `.c` is for Cauchy):

```json
{
  "format": "cassim-tutorial",
  "version": 1,
  "device": "nspire",
  "title": "Quadratics",
  "lessons": [
    {
      "id": "solve-a-quadratic",
      "title": "Solve a quadratic",
      "topic": "Algebra",
      "course": ["methods", "specialist"],
      "problem": "Solve x² − 5x + 6 = 0 with the Solve command.",
      "steps": [
        {
          "say": "Press [menu], then choose Algebra, then Solve.",
          "do": [{"key": "menu"}, {"menu": ["Algebra", "Solve"]}],
          "done": {"entry": "solve()"},
          "why": "The menu types the command with both brackets, so its spelling is right."
        },
        {
          "say": "Type the equation, a comma and x: x^2-5x+6=0,x",
          "do": [{"type": "solve(x^2-5x+6=0,x)"}],
          "done": {"entry": "solve(x^2-5x+6=0,x)"},
          "why": "After the 2 of the power, press [▶] to come back down before typing −5x."
        },
        {
          "say": "Press [enter].",
          "do": [{"key": "enter"}],
          "done": {"result": "x=2 or x=3"},
          "expect": "x=2 or x=3"
        }
      ],
      "challenge": {
        "problem": "Solve x² − 7x + 12 = 0.",
        "check": "ans=x=3 or x=4",
        "answer": [{"type": "solve(x^2-7x+12=0,x)"}, {"key": "enter"}],
        "hint": "Use solve from the Algebra menu, then a comma and x."
      }
    }
  ]
}
```

## A complete example for Cauchy

Save this as `quadratics.c.cassim`:

```json
{
  "format": "cassim-tutorial",
  "version": 1,
  "device": "classpad",
  "title": "Quadratics",
  "lessons": [
    {
      "id": "solve-a-quadratic",
      "title": "Solve a quadratic",
      "topic": "Algebra",
      "course": ["methods", "specialist"],
      "problem": "Solve x² − 5x + 6 = 0 with solve from the Action menu.",
      "steps": [
        {
          "say": "Choose Action, Advanced, then solve.",
          "do": [{"menu": ["Action", "Advanced", "solve"]}],
          "done": {"entry": "solve("}
        },
        {
          "say": "Type the equation, a comma, x and the bracket: x^2-5x+6=0,x)",
          "do": [{"type": "solve(x^2-5x+6=0,x)"}],
          "done": {"entry": "solve(x^2-5x+6=0,x)"}
        },
        {
          "say": "Press [EXE].",
          "do": [{"key": "EXE"}],
          "done": {"result": "{x=2,x=3}"},
          "expect": "{x=2,x=3}"
        }
      ],
      "challenge": {
        "problem": "Solve x² − 7x + 12 = 0.",
        "check": "ans={x=3,x=4}",
        "answer": [{"type": "solve(x^2-7x+12=0,x)"}, {"key": "EXE"}],
        "hint": "Use solve from Action, Advanced."
      }
    }
  ]
}
```

## The file

| Field | What it holds |
|---|---|
| `format` | Always `"cassim-tutorial"`. This is how CASSim tells a tutorial from a document. |
| `version` | `1`. A file with a later version is refused with a message to update CASSim. |
| `device` | The one app the file is for: `"nspire"` (Noether) or `"classpad"` (Cauchy). |
| `title`, `author` | Optional: a name for the set, and who wrote it. |
| `lessons` | One or more lessons (at most 50). |

## A lesson

| Field | What it holds |
|---|---|
| `id` | Lower-case letters, digits and hyphens, such as `solve-a-quadratic`. Different for each lesson in the file. Importing a lesson with an id you already have asks before replacing it; it never clashes with a built-in lesson. |
| `title` | Sentence case, as the picker lists it. |
| `topic` | The topic the lesson is listed under, one of: `Getting started`, `Number`, `Algebra`, `Functions and graphs`, `Programs`, `Trigonometry`, `Calculus`, `Complex numbers`, `Matrices and vectors`, `Sequences`, `Finance`, `Probability`, `Statistics`, `Other`. The Tutorials panel can list one topic's lessons. Optional: without it, a file from before topics has its `category` read as a topic (`Graphs` is Functions and graphs, `Vectors` and `Matrices` are Matrices and vectors, `Recursion and finance` is Finance); otherwise a title written `"Calculus: Find a gradient"` gives the topic before the colon, and a lesson none of these places is under Other. |
| `course` | Any of `"methods"`, `"specialist"`, `"general"`. |
| `problem` | The task, in a sentence. |
| `start` | Optional: the document the lesson starts in (below). Without it, Methods settings and an empty Calculator page (Noether) or Main (Cauchy). |
| `steps` | The steps, in order (at most 30; three to seven read best). |
| `challenge` | The Test me problem (below). |

### Its start

| Field | What it holds |
|---|---|
| `course` | The settings: `"methods"` (the default), `"specialist"`, `"general"` or `"none"`. |
| `pages` | Noether: the pages of Problem 1 in order, from `"calculator"`, `"graphs"`, `"spreadsheet"` (Lists & Spreadsheet) and `"statistics"` (Data & Statistics); the lesson opens on the first. Cauchy: `["calculator"]` (Main), `["graph"]` (Graph & Table), or `["statistics"]`, `["financial"]`, `["sequence"]`, `["spreadsheet"]`, `["numsolve"]`, `["diffeq"]`, `["verify"]`, `["conics"]` or `["eactivity"]` to start in that application. |
| `data` | Functions already drawn, by name: `{"f1": "x^2-4*x-5"}` (Noether) or `{"y1": "x^2-2x-3"}` (Cauchy). On Noether, lists instead: `{"hours": "{1,2,4}", "score": "{42,47,58}"}` fills columns A, B, ... of the first Lists & Spreadsheet page, named. Cauchy's Stat Editor lists too: `{"list1": "{2,3,5}"}`. |
| `window` | Noether's graph window: `[x min, x max, y min, y max]`. |

### A step

| Field | What it holds |
|---|---|
| `say` | What to do. A key's name in square brackets, such as `[enter]`, is drawn as a key. For a bracket meant as itself, put a backslash before it, written `\\[` in the file. |
| `do` | The route: the acts Show me takes and Guide me lights up, in order. |
| `done` | When the step is finished (below). Leave it out to finish when the route's last act is done. |
| `why` | Optional: the reason, shown under the step. |
| `expect` | Optional, but needed with a `result`: what the screen should then show, as the app writes it. |

### Acts

| Act | Means | Example |
|---|---|---|
| `key` | Press a key, by the calculator's own name for it | `{"key": "enter"}` |
| `soft` | Cauchy only: press a key on a soft keyboard, showing its tab first | `{"soft": "√", "tab": "Math1"}` |
| `menu` | Choose from a menu by its labels; the app finds the numbers | `{"menu": ["Algebra", "Solve"]}` |
| `type` | Make the entry line read this, by any keys | `{"type": "solve(x+5=2,x)"}` |
| `tap` | Tap a named place: a dialog's OK, a status word, a toolbar button; on Noether also `Slider ▶` and `Slider ◀`, a step of the Graphs page's slider (dragging it does the same), and a program's trace: `First`, `Back`, `Step`, `Last`, `Out` and `Close`; on Cauchy `a ▶` and `a ◀`, a step of Dynamic Graph's bar for a, and `▶ Verify`, the button of an eActivity strip | `{"tap": "OK"}` |
| `fill` | Put text in a dialog's box, by its label | `{"fill": "XMin", "text": "-4"}` |
| `point` | Tap the graph at a point (not available yet) | `{"point": [1, 2]}` |

A `type` act is finished when the entry line reads as it says, whichever keys the student used, so write the whole line as it should end up, including what the menu typed. While the student types, the key for the next character glows; in Noether, `:=` is one key, [ctrl] then the templates key (▦), so a step that stores a value should say so in its words ("Type a, press [ctrl] then [▦] for :=, then type 5."). Noether's key names are the keypad's: `enter`, `menu`, `esc`, `tab`, `del`, `doc`, `up`, `down`, `left`, `right`, `div`, `times`, `minus`, `plus`, `pow`, `square`, `templates`, `catalog`, `var`, `trig`, `pi`, and `ctrl+enter` for a key after [ctrl]; a digit or a letter is its own name. Cauchy's are the labels on its keys: `EXE`, `÷`, `×`, `−`, `(−)`, `▲`, `▼`, `◀`, `▶`, `⌫`, `Clear`, `Keyboard` and the soft keyboards' keys.

### When a step is finished

| `done` | The step is finished when |
|---|---|
| (left out) | the route's last act has been done |
| `{"entry": "solve()"}` | the entry line holds this, spaces aside |
| `{"result": "x=-3"}` | the last answer is this (give the same text in `expect`) |
| `{"holds": "ans=x=3"}` | a named check passes (below) |

### Checks

A check is a name, `=` and a value. Several can be joined: with ` & ` on Noether, with `;` on Cauchy.

| Noether | Passes when |
|---|---|
| `ans=x=3` | the last answer is `x=3` |
| `history=2` | the Calculator page has two lines |
| `setting:angle=degree` | a Document Setting has this value |
| `form=Window settings` | that dialog is open |
| `graph:f1` | f1 is drawn (`graph:rel1` for a relation) |
| `window=-4,8,-12,10` | the graph window is this |
| `point=(2,-9)` | Analyze Graph has marked this point |
| `table=0,1` | the function table shows, starting at 0 in steps of 1 (`table` alone: any table) |
| `slider:a=2` | the Graphs page's slider for a is at 2 |
| `trace=4` | a program's trace shows four rows of the call on show (`trace` alone: any trace; `trace=closed`: none) |
| `trace:v=152.` | the variable v is 152. at that row of the trace |
| `program=area` | the Program Editor page showing has been stored, as `area` |
| `page=statistics` | this kind of page is showing (`calculator`, `graphs`, `spreadsheet`, `statistics`) |
| `cell:E3=4.84` | this Lists & Spreadsheet cell shows this |
| `plot:x=hours` | the Data & Statistics plot has this list on its x-axis (`plot:y` for the y-axis) |
| `plot:type=Box Plot` | the plot is of this type: `Dot Plot`, `Box Plot`, `Histogram`, `Scatter Plot`, ... |
| `plot:regression=LinRegMx` | the plot shows this regression (`LinRegMx`, `LinRegBx`, `MedMed`, `QuadReg`, ...) |

| Cauchy | Passes when |
|---|---|
| `ans={x=3}` | the last answer is `{x=3}` |
| `history=2` | Main holds two entries |
| `status=Decimal Real Deg` | the status bar reads this after Alg |
| `line=y2` | the Graph Editor's line y2 is selected |
| `drawn=y1` | y1 is ticked and drawn |
| `y1=x^2-4` | y1 is this expression |
| `window=-4,8,-12,10` | the View Window is this |
| `table=0,5,1` | Table Input is start 0, end 5, step 1, with the table showing |
| `cell=0` | the table's selected value is this |
| `readout=xc=1 yc=-4` | G-Solve shows this answer under the graph |
| `list1={7,9,6}` | the Stat Editor's list1 holds these |
| `stat=x̄=7.5` | the results showing (Stat Calculation, a wizard's, the Spreadsheet's) have this row |
| `plot=Histogram` | a graph of this kind is drawn: a StatGraph's type, the Sequence graph's `connect` or `plot`, a Spreadsheet chart's |
| `box=PMT=-2101.06` | the Financial page's box holds this |
| `term=a5=1276.28` | the Sequence table shows this term of line a at n = 5 (`Σa5` for its sum) |
| `sheet=B6=11092.6` | the Spreadsheet's cell shows this |
| `slider=a=2` | Dynamic Graph's bar for a is at 2 |
| `modify=x^2-3` | Modify has made the rule this |
| `verify=2=right` | Verify marks line 2 `right`, `wrong` or `unsure` |
| `row=3=7` | the result of an eActivity page's third row is 7 |
| `output=55` | the last line in the Program Output window is 55 |
| `language=python` | the file in the Program Editor is in Python (`pseudocode`, or `basic` for ClassPad Basic) |

In the Statistics, Financial, Sequence and Spreadsheet checks a number passes when it rounds to the one written, to the decimal places written: `box=PMT=-2101.06` passes for -2101.062708. In those applications a `menu` act names the application's own menus (`["Calc", "Regression", "Linear Reg"]`), a `tap` its toolbar buttons by their names (`"Draw stat graph"`, `"Ordered pair table"`), a Financial page's buttons (`"PMT"`, `"Solve"`) or a wizard's `"Next >>"`, and a `fill` a Financial page's box (`{"fill": "I%", "text": "6.2"}`) or a dialog's.

### The challenge

| Field | What it holds |
|---|---|
| `problem` | The Test me problem. Nothing is lit up; the student works it out and presses Check my answer. |
| `check` | The check that passes when it is done (as above). It should not pass before the student starts. |
| `answer` | A model answer: the acts that solve it. CASSim's checks use it to prove the problem can be done. |
| `hint` | Optional: shown after a wrong answer. |

## Trying it out

1. Open the app, then **CASSim ▸ Tutorials**.
2. In the Tutorials panel, choose **⋯ ▸ Import tutorial…** and pick the file. **Doc ▸ Import file…** takes a tutorial file too.
3. If something does not fit, the file is not imported and a message says where: `Lesson 1 (Solve a quadratic), step 2: Noether's keypad has no key 'entr'`. Fix the file and import it again.
4. Otherwise the lesson is listed under My tutorials, with its topic ("My tutorials · Algebra: Solve a quadratic"); choose its topic above the list to see it with the built-in lessons of that topic. Play it with **Show me** to check every step finishes, then try **Guide me** and **Test me**. If a step's result differs from `expect`, the panel says "CASSim gave a different answer here": change `expect` to what the screen shows.

To remove a tutorial, pick it, then **⋯ ▸ Remove this tutorial**. Your file is not changed.

## Sharing

Send the file by email, a learning platform or a shared drive; each student imports it. A file for Noether cannot be imported into Cauchy, and the other way round: write one for each. Tutorials and progress stay in the browser on that device, with no account and nothing sent anywhere.

## The schema

The format is described exactly by a JSON Schema, [cassim-tutorial.schema.json](cassim-tutorial.schema.json). An editor that reads JSON Schemas (such as Visual Studio Code) checks a file as you type when the file starts with `"$schema": "https://help.cassim.app/cassim-tutorial.schema.json"`; CASSim ignores that line.
