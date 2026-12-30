# Pseudocode syntax

For the Python that CASSim runs, see [[Pseudocode & Python|Pseudocode]], "Which Python it runs".

This page lists what the Pseudocode & Python app accepts with its default settings. The style follows the VCAA Mathematics pseudocode and the conventions taught in VCE Maths classes, but the app is deliberately tolerant: most constructs can be written several ways, so code copied from an exam paper, a textbook or a classmate usually runs as it is.

- **ok** means accepted silently.
- **warning** means it runs, but it is not the usual spelling. (The app does not show these warnings yet.)
- Keywords can be in any case (`if`, `If`, `IF`). Variable names are case-sensitive: `A` and `a` are different variables.
- Each column shows the same thing in pseudocode and in the Python that **Translate** writes. Pseudocode lists count from 1 and Python lists from 0; the translation takes care of that.

## Statements

| What | Pseudocode (recommended) | Also accepted | Python |
|---|---|---|---|
| Comment | `// a note` | `# a note` | `# a note` |
| Assignment | `count ← 5` | `count <- 5`, `count := 5`; `count = 5` (warning, because `=` also means "is equal to") | `count = 5` |
| Input | `input n` | `Input n` | `n = float(input("n = "))`, or `int(…)` for a number that a loop counts to (in pseudocode, `input` also takes a fraction such as `2/3`, or text) |
| Output | `print x, 5, x*x` | `print(x, 5, x*x)`, `output x`, `Output x`; `print "x is" x` without a comma (warning) | `print(x, 5, x*x)` |
| Define a function | `define f(x)` … `end` | `function f(x)` … `end function`; `end define`; a colon after the header (`define f(x):`); no `end` at all, if the next line is back at the indent of `define` | `def f(x):` |
| One-line function | `f(x) ← x² + 1` | | `def f(x):` / `return x ** 2 + 1` |
| Default value | `define newton(f, x0, h=10⁻⁶)` | | `def newton(f, x0, h=10**-6):` |
| Return | `return x*x` | | `return x*x` |
| Call a function | `y ← f(5)` | `f(5)` on its own line (the result is thrown away) | `y = f(5)` |
| Break out of a loop | `break` | | `break` |
| Go on to the next pass of a loop | `continue` | | `continue` |

## Selection

| What | Pseudocode (recommended) | Also accepted | Python |
|---|---|---|---|
| If | `if x > 0 then` … `end if` | no `then`; `endif` | `if x > 0:` |
| If … else | `if c then` … `else` … `end if` | as above | `if c:` … `else:` |
| Else if | `else if c2 then` | `elseif c2`, `elif c2` (`then` is optional) | `elif c2:` |

## Iteration (loops)

| What | Pseudocode (recommended) | Also accepted | Python |
|---|---|---|---|
| Count-controlled | `for k from 1 to n` … `end for` | `do` at the end of the first line; `endfor`, `next`, `next k` | `for k in range(1, n + 1):` |
| With a step | `for k from 10 to 0 step -2` | as above | `for k in range(10, -1, -2):` |
| Pre-condition (zero or more times) | `while x < 10 do` … `end while` | no `do`; `endwhile`, `wend`; `while done is true` | `while x < 10:` |
| Fixed number of times | `repeat 5 times` … `end repeat` | `endrepeat` | `for _ in range(5):` |
| Post-condition (at least once) | `repeat` … `until x > 10` | `Repeat` … `Until` | `while True:` … `if x > 10: break` |
| For each item of a list | `for each v in data` … `end for` | `for v in data` (Python style); `next v` | `for v in data:` |

`for` ranges include both ends: `for k from 1 to 3` runs with k = 1, 2 and 3. A `repeat … until` loop stops when its condition becomes **true**.

## Lists

| What | Pseudocode | Python |
|---|---|---|
| Make a list | `data ← [2, 3, 4]`, an empty list `[]` | `data = [2, 3, 4]` |
| An item (first is 1) | `data[1]` | `data[0]` |
| Change an item | `data[2] ← 7` | `data[1] = 7` |
| Add to the end | `append 5 to data` (or `Append`) | `data.append(5)` |
| Length, total | `len(data)`, `sum(data)` | `len(data)`, `sum(data)` |
| Is it in the list? | `5 in data`, `5 not in data` | `5 in data`, `5 not in data` |
| A list of zeros | `[0] × 10` | `[0] * 10` |

Square brackets always make a list. Use round brackets `( )` to group.

In the Python, Translate makes a loop that only picks out list items count from 0, so `data[i]` reads the same in both. When positions stand for the numbers themselves, as in a prime sieve where `is_prime[k]` is about the number k, start the program with the comment `// index from 1`: the Python loops then count the same numbers as the pseudocode, and each index reads `is_prime[k - 1]`.

## Operators

| What | Recommended | Also accepted | Python |
|---|---|---|---|
| Add, subtract | `+`, `-` | `−` and `–` (the minus signs in exam papers) | `+`, `-` |
| Multiply | `×` | `*`, `·`; nothing at all between a number and a name or bracket: `2a`, `2(a+1)`, `(a+1)(a-1)` | `*` |
| Divide | `÷` | `/` | `/` |
| Whole-number division and remainder | `div`, `mod` | `DIV`, `MOD`; `%` (warning) | `//`, `%` |
| Power | `x²`, `x⁻¹`, `2ˣ⁺¹` | `x^2`, `x**2`, `2^(x+1)` | `x**2` |
| Square root | `√(x)` | `√x`, `sqrt(x)` | `x ** 0.5` |
| Absolute value | `\|x\|` | `abs(x)` | `abs(x)` |
| Equal | `=` | `==` | `==` |
| Not equal | `≠` | `<>`, `!=` | `!=` |
| Less, greater | `<`, `>` | | `<`, `>` |
| Less or equal | `≤` | `<=`, `⩽` | `<=` |
| Greater or equal | `≥` | `>=`, `⩾` | `>=` |
| And, or, not | `and`, `or`, `not` | `∧`, `∨`, `¬` | `and`, `or`, `not` |

Comparisons can be chained as in maths: `0 < x ≤ 1`. `and` and `or` stop early, as in Python, so `i ≥ 1 and a[i] > 0` never looks at `a[0]`.

Superscripts: a run of superscript digits is a power (`x²`, `10⁻⁶`). A run that has letters, `⁺`, `⁻` or brackets is the whole exponent, so `2ˣ⁺¹` means `2^(x+1)`. There is no superscript `q`, `×` or `÷`, so write those powers with `^`. With the typing aid on (Settings), typing `x^2` or `2^(x+1)` becomes the superscript form after a short pause.

## Values and built-in functions

| What | Accepted |
|---|---|
| Numbers | `12`, `-2`, `0.5`, `.5`, and powers of ten as `1E-3` or `1ᴇ-3` (a lower-case `e` is never a power of ten: `2e3` is 2 × e3) |
| True and false | `true`, `false`, in any case; printed as `TRUE` and `FALSE` |
| Text | `"straight"` or `“curly”` quotes |
| π | `π`, `pi`, `@pi` |
| Euler's number | `ⅇ`, `@e`, and a plain `e` unless your program gives `e` its own value (Settings can turn this off) |
| Imaginary unit | `ⅈ`, `@i`, and a plain `i` unless your program gives `i` its own value |
| Infinity | `∞`, `inf` |
| Functions | `sqrt`, `√`, `abs`, `exp`, `ln` or `loge`, `log10`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `floor`, `ceil`, `round`, `min`, `max`, `sum`, `len`, `radians`, `degrees`; for complex numbers `re`, `im`, `conj`, `arg` |
| Random numbers | `rand()` (between 0 and 1), `randint(a, b)` or `randominteger(a, b)` (both ends included), `uniform(a, b)` (a decimal between them), `choice(L)` (an item of a list), `seed(n)` to repeat the same numbers |
| Counting | `factorial(n)`, `comb(n, r)` (ways to choose r from n), `gcd(a, b)` |
| Lists | `sorted(L)` gives a new list in order. These change the list itself: `sort(L)`, `insert(L, 2, x)` (x becomes item 2), `remove(L, x)` (the first x), `pop(L)` (takes the last item off and gives it) and `pop(L, 1)` (the first) |

Angles are in radians unless the toolbar says Degree.

## Complex numbers

| What | Recommended | Also accepted | Python |
|---|---|---|---|
| A complex number | `3+4ⅈ`, `a+bⅈ` | `3+4i`, `complex(3, 4)` | `3+4j`, `a + b*1j` |
| Real and imaginary parts | `re(z)`, `im(z)` | | `z.real`, `z.imag` |
| Conjugate | `conj(z)` | | `z.conjugate()` |
| Modulus | `\|z\|` | `abs(z)` | `abs(z)` |
| Argument, from -π to π | `arg(z)` | | `phase(z)`, from `cmath` |

- Whole numbers stay exact: `(1+2ⅈ)(3-ⅈ)` is `5+5ⅈ`. Division follows the number mode: `(1+2ⅈ)÷(3-ⅈ)` is `0.1+0.7ⅈ` in Approx and `1/10+7ⅈ/10` in Auto and Exact.
- The **Domain** mode, **Real** or **Complex** (the button beside **Doc**), decides what the square root, logarithm or fractional power of a negative *real* number gives: an error in Real, a complex number in Complex. `(-8)^(1/3)` is then `1.+1.73205ⅈ`, the principal root, not `-2`.
- `=` and `≠` compare complex numbers. `<` and `>` do not: they have no order.
- `sin`, `cos`, `tan` and their inverses take real numbers only.
- A part that is only rounding error is not shown: `ⅇ^(ⅈπ)` prints `-1.`
- In Complex, **Translate** takes `sqrt`, `log` and `exp` from Python's `cmath`. Run outside CASSim, those print a real answer as `(2+0j)`, which cannot be compared with `<`.

## Functions as inputs

A function can be given to another function in two ways:

- **By name:** define `f` first, then call `bisection(f, 0, 2, 0.001)` with the header `define bisection(f, a, b, tol)`.
- **As an expression, as on a CAS:** write the header as `define trapezium(f(x), x, a, b, n)` and call `trapezium(4 - (x-1)², x, 0, 3, 6)`. Inside, `f(t)` works out the expression with `x` replaced by `t`.

Variables given a value inside a function belong to that function. A list is the exception, as in Python: the function works on the same list, not a copy, so appending to it or changing an item changes the caller's list too. `b ← a` gives a list a second name in the same way.

## Layout

- One statement per line. Blank lines are ignored.
- Indent the inside of a block (two or four spaces is usual). The `end` words decide where blocks finish. If one is missing, the closing word of an outer block, or a line back at the outer indent, closes it with a warning.
- A colon is allowed only after a `define` header. `if x > 0:` is an error: use `then` or nothing.
- A comment can be on its own line or at the end of a line. **Translate** keeps comments on their own lines and blank lines in both directions (several blank lines in a row become one); comments at the end of a line are not kept yet.

## Not supported yet

- Sets, tuples, dictionaries and `case of` statements
- Taking part of a piece of text (joining it with `+` is fine)
- `∑` and derivative notation such as `x'(t)`
- Several statements on one line
