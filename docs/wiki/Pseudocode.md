# Pseudocode & Python

The Pseudocode & Python app runs VCE Maths pseudocode in your browser, shows each step in a trace table, and translates between pseudocode and Python. Nothing is sent anywhere: programs run on your device.

Open it from the Home screen of <https://cassim.app/>, or use its own site, <https://pseudo.cassim.app/>, which opens straight into it.

- [[Pseudocode syntax]]: everything the app accepts, with the Python for each
- [[Pseudocode algorithms]]: the examples explained beside their Python, and exercises to write

## Save and open

**Doc ▸ New** starts a blank program. **Doc ▸ Save** keeps your program under a name in this browser, with its number mode, angle and Real or Complex setting, and **Doc ▸ Open…** lists the programs you have saved, as in the other CASSim apps. The Code pane's title shows the name it is saved under, with `*` in front while it has changes you have not saved. Saved programs live on this device and browser only. To keep a copy elsewhere, **Doc ▸ Export file…** downloads the program as a text file (`.pseudo`, or `.py` for Python) and **Import file…** opens one. The file's first line is a comment such as `// cassim: angle=radian domain=real language=pseudocode number=approx version=1`: it keeps the program's language, number mode, angle and Real or Complex setting, and Import reads it back without showing it. A file without that line, such as an older `.pseudo.txt`, opens with Approx, Radian and Real. **Doc ▸ Share link…** makes a link that holds the program, so you can send it to a class; the link never sends anything to a server. New, Open, Import and an example ask first if your program has changes you have not saved. Nothing you open, import or follow a link to runs until you press Run.

**Doc ▸ Autoformat** tidies the code's layout without changing what it does: each line indented by its block, one space around `←`, comparisons and the words between them, one after a comma and none inside brackets, `<-` written as `←` (and `>=`, `<=` and `!=` as their symbols), keywords in lower case and no more than one blank line in a row (two in Python, as Python's style guide has it). Arithmetic typed with no spaces, such as `x*x - 2`, stays as it is. A short note says what it changed, and Ctrl+Z puts the code back. A program with an error is left as it is until the error is fixed.

## Write and run

1. Type a program in the Code pane, or choose one from **Examples** (linear, loops, bisection, GCD and LCM, a prime sieve, dice simulations, Riemann sums, Newton's method). [[Pseudocode algorithms]] explains each one beside its Python, with more algorithms and exercises.
2. Press **Run**. Output appears below the code. If something goes wrong, the error is shown after the output so far.
3. A program with `input` asks for each value in the Console: "Type a value for a in the box above and press Enter". Type it in the Console's box and press Enter; the program runs again from the start with every value so far. A value that looks like a number (`3`, `-1.5`, `2/3`) is a number; anything else is text, and is never run as code.
4. **Stop** ends a program that runs too long. Loops are also limited to 1,000 passes, so a mistake cannot run forever.

The **√π** button on the toolbar lists the symbols the pseudocode accepts (`←`, `≠`, `≤`, `×`, `÷`, `π`, `ⅇ`, superscript powers and more) and templates such as `√□` and `|□|`. Tap one to put it at the cursor in the Code pane, or in the Console's input box if you used that last; a template puts the cursor inside its brackets. Hover over a button to see what you can type instead, such as `<-` for `←` or `\sqrt` for `√`: the typing aid turns it into the symbol. **Vertical | Horizontal** in the Trace Table pane's title picks the trace layout; collapse the pane (the arrow at the right of its title) to run a long program without drawing its table.

Switch the Code pane between **Pseudocode** and **Python** to see the translation. Comments on their own line are kept in both directions.

The code is coloured as CASSim reads it: keywords, functions, numbers, text in quotes, comments and operators each have a colour, and the words the translation pairs up (such as `print`, `input` and `append`) have the same colour in both languages. A word that is not coloured as you expect may not be read the way you meant.

## Which Python it runs

CASSim runs the part of Python that matches VCE pseudocode, with its own interpreter, so a program does the same in both languages. Anything else stops with a message that names the line and, where it can, what to write instead.

| | Works | Not in CASSim |
|---|---|---|
| **Variables** | `x = 1`, `L[0] = 5`, `x += 1` (also `-=`, `*=`, `/=`, `//=`, `%=`, `**=`) | `a = b = 1`, `a, b = b, a` |
| **Selection** | `if`, `elif`, `else`, `pass` | `x = 1 if a > b else 0`, `match` |
| **Loops** | `for k in range(1, 10, 2)`, `for v in L`, `while`, `while True`, `break`, `continue` | `enumerate(L)`, `else` after a loop |
| **Functions** | `def f(x, n=2)`, `return`, recursion, a function given to a function | `f(3, n=5)`, `lambda`, `global`, `def f(x: int)`, `return 1, 2` |
| **Operators** | `+`, `-`, `*`, `/`, `//`, `%`, `**`, `==`, `!=`, `<`, `<=`, `0 < x < 1`, `and`, `or`, `not` | `1 in L`, `x is 1` |
| **Lists** | `[1, 2]`, `L[0]`, `M[1][0]`, `L.append(5)`, `L + [5]`, `len(L)`, `sum(L)`, `min(L)`, `max(L)` | `L[-1]`, `L[0:2]`, `[k for k in L]`, `[0] * 3`, `sorted(L)`, `L.pop()` |
| **Text** | `"a" + "b"`, `len("abc")`, `print("x =", x)` | `f"{x}"`, `print(x, end="")`, `str(x)`, `"abc"[0]`, `"abc".upper()` |
| **Maths** | `abs`, `round`, `sqrt`, `exp`, `log`, `log10`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `radians`, `degrees`, `floor`, `ceil`, `pi`, `e` | `log(8, 2)`, `factorial(5)` |
| **Random** | `random()`, `randint(1, 6)`, `seed(1)` | `choice(L)` |
| **Complex** | `3 + 4j`, `z.real`, `z.imag`, `z.conjugate()`, `abs(z)`, `phase(z)` | `complex("3+4j")` |
| **Input** | `x = input()`, `x = int(input())`, `x = float(input("x = "))` | `x = 2 * float(input())` |
| **Imports** | `import math`, `from math import sqrt`, `from math import *`, `import random` | `import numpy` |
| **Other** | comments, docstrings | `(1, 2)`, `{"a": 1}`, `{1, 2}`, `None`, `try`, `class` |

- **You don't need to import anything.** The maths and random functions above work as they are, as in pseudocode, and so do `math.sqrt(2)` and `random.randint(1, 6)`. Python outside CASSim does need the import, so keep it in a program you will run elsewhere. **Translate** writes it for you.
- **A list is shared, not copied**, as in Python. If a function appends to a list it was given, the caller's list changes too. Pseudocode does the same. The one exception: `L += M`, where `M` is another list, makes a new list.
- **Angles** follow the program's Angle setting. In Degree, `sin(30)` is 0.5, and `radians` and `degrees` leave an angle as it is, so `sin(radians(30))` is 0.5 in both settings.
- **Limits:** 1,000 passes of a loop, and functions that call themselves up to 100 deep.

Python in a Noether document has a few differences: see [[Noether]], "Pages in Python or pseudocode".

## Trace table

The trace table records every change to a variable, in order, as a desk check would.

- **Step** and **Back** move through the run one row at a time, **First** and **Last** jump to either end, and the slider below them goes to any step of a long run. The line reached is highlighted in the code.
- The **Symbols** pane starts folded. Open it to tick the variables and conditions you want as columns. Drag the line between columns to resize them.
- The **⋮** beside a variable or condition renames its column, for a heading in maths form: type `F_n` for Fₙ, `x_{n+1}` for xₙ₊₁ or `x^2` for x². It also moves a variable's column (**Move to first**, **Move left**, **Move right**), to put the loop variable first, say. The headings and order are saved with the program.
- The table scrolls through the whole run, however long it is, and follows you as you step: the row (or loop pass) you reach comes into view.
- A call row shows the value it returned, as in `poly([3, 0, −2], 1) → 1`.
- A `define` line has its own row, where the function is defined.
- **Step steps over a call** to one of your own functions: the whole call runs in one step. Its row has an open button, which opens that call's own trace in a window beside the function's code, with its own Step, First and Last. The window can be moved and resized, and stacks the two parts on a narrow screen.
- Lists show their value at each step.

## Settings

The button beside **Doc** shows the program's modes, such as `Approx  Rad  ℝ`. Tap it to change them; they are saved with the program and hold from the next run.

**Numbers** sets how numbers are kept:

- **Approx:** division gives decimals, as in Python.
- **Auto:** whole numbers and fractions stay exact.
- **Exact:** decimals are also read as fractions.

**Angle** is Radian or Degree.

**Domain** is Real (ℝ) or Complex (ℂ). In Real, the square root or logarithm of a negative number is an error. In Complex it has an answer: `√(-4)` is `2ⅈ`. You can write complex numbers such as `1+2ⅈ` in either (see [[Pseudocode syntax]]).

**CASSim ▸ Settings…** has:

- the code style and symbols the translation writes;
- line numbers;
- **Indent**, 2 spaces or 4: how far the code in a block is indented, when you press Tab or start a new line in a block, and by Autoformat;
- **Compact horizontal trace**, off by default. The horizontal layout then heads its passes 1, 2, 3 instead of Loop 1, Loop 2, and a pass shows only what the code does not: the value a line stores and ✓ or ✗ for a test. Init shows the values too, but keeps each test's worked text.
- the **typing aid**, on by default. It turns `<-` into `←`, `<=` into `≤`, `\pi` into `π`, `x^2` into `x²` and so on, a moment after you stop typing.

## Tutorials

**CASSim ▸ Tutorials** opens the lessons beside the code (over it in a narrow window). **Trace a loop** loads an example, runs it and steps through its trace table in both layouts; **Write an algorithm, then see it in Python** has you type a short algorithm, run it, and translate it to Python and back. **Guide me** walks you through each step, **Show me** plays the lesson, and **Test me** sets a problem and checks your answer. Your own program is put aside during a lesson and comes back when it ends.

## Keyboard shortcuts

**CASSim ▸ Keyboard shortcuts…** lists them, and hovering over a button shows its own. Ctrl+Enter runs the program; Alt+→ and Alt+← step forward and back through the trace, and Alt+Shift+← and Alt+Shift+→ go to its first and last step (Alt+Page Up and Alt+Page Down do too; the plain arrows, Home and End move the cursor in the code). Alt+P switches between Pseudocode and Python, Alt+T switches the trace between vertical and horizontal, Alt+C opens or closes the Console, Alt+S opens the symbols, Ctrl+/ comments out the lines selected (or puts them back), Alt+Shift+F autoformats the code, and Alt+= and Alt+− make the text larger or smaller (on a Chromebook, only when CASSim is full screen or installed as an app, as ChromeOS keeps them otherwise). On a Mac, use Cmd for Ctrl and Option for Alt. On a Mac or iPad, Option+arrows keep their usual job in the code and the Console input (moving by a word), and step through the trace everywhere else; press Esc to leave the code, then they step. Ctrl+S saves the program, Ctrl+O opens a saved one and F1 opens this page; in Computer view the menus show each item's keys beside it.

## Views

**CASSim ▸ Computer view**, **Tablet view** or **Handheld view** (Alt+Shift+C, T or H) chooses the layout. Computer has two columns with a bar between them to drag (on a narrow window they stack); Tablet has the two columns without the bar; Handheld stacks the panes one above the other. **Start in**, in **CASSim ▸ Settings…**, chooses the view CASSim opens in.

## On a phone

The view follows the way you hold it: Handheld upright, with the panes one above the other, and Tablet on its side (Computer view is greyed). On its side, **Run**, **First**, **Back**, **Step** and **Last** move up into the top bar, with **Run** above the right column, the step slider heads the right column, and the Code and Trace Table panes fit the screen's height; when you open the Console or Symbols, swipe on a pane's title to scroll that column. The typing aid is the quickest way to get `←`, `≤`, `≠` and powers.
