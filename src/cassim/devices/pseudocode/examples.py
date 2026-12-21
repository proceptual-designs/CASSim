"""Doc > Examples: the example programs, in the groups the menu lists them in.
Tutorials name one by its menu path (`cassim.devices.pseudocode.lessons`).
"""

EXAMPLE = (
    "terms ← 10\n"
    "// initialise a and b to the first two Fibonacci numbers\n"
    "a ← 0\n"
    "b ← 1\n"
    "for i from 1 to terms\n"
    "  // the next number is the sum of the last two\n"
    "  c ← a + b\n"
    "  a ← b\n"
    "  b ← c\n"
    "end for\n"
    "print b"
)
LINEAR = (
    "// roll two six-sided dice and print their sum\n"
    "die1 ← randint(1, 6)\n"
    "die2 ← randint(1, 6)\n"
    "total ← die1 + die2\n"
    "print total"
)
BISECTION = (
    "define f(x)\n"
    "  return x * x - 2\n"
    "end\n"
    "\n"
    "// the root of f (√2) is between a and b: halve the gap until it is small\n"
    "precision ← 0.001\n"
    "a ← 1\n"
    "b ← 2\n"
    "while b - a > precision\n"
    "  c ← (a + b) / 2\n"
    "  // stop at an exact root; else keep the half where f changes sign\n"
    "  if f(c) = 0 then\n"
    "    a ← c\n"
    "    b ← c\n"
    "  else if f(c) < 0 then\n"
    "    a ← c\n"
    "  else\n"
    "    b ← c\n"
    "  end if\n"
    "end while\n"
    "print c"
)
GCD_LCM = (
    "// Euclid's algorithm\n"
    "define gcd(a, b)\n"
    "  while b ≠ 0 do\n"
    "    // r: the remainder when a is divided by b\n"
    "    r ← a mod b\n"
    "    a ← b\n"
    "    b ← r\n"
    "  end while\n"
    "  return a\n"
    "end\n"
    "\n"
    "a ← 84\n"
    "b ← 30\n"
    "g ← gcd(a, b)\n"
    'print "GCD of", a, "and", b, "is", g\n'
    "// the lcm × gcd = a × b\n"
    'print "LCM of", a, "and", b, "is", a × b div g'
)
PRIME_SIEVE = (
    "// index from 1: is_prime[k] says whether k is prime\n"
    "n ← 100\n"
    "is_prime ← []\n"
    "for i from 1 to n\n"
    "  append true to is_prime\n"
    "end for\n"
    "is_prime[1] ← false\n"
    "// cross out the multiples of each prime\n"
    "for p from 2 to n\n"
    "  if is_prime[p] then\n"
    "    // m: each multiple of p, from p² up\n"
    "    m ← p * p\n"
    "    while m ≤ n do\n"
    "      is_prime[m] ← false\n"
    "      m ← m + p\n"
    "    end while\n"
    "  end if\n"
    "end for\n"
    "// collect the numbers left\n"
    "primes ← []\n"
    "for i from 2 to n\n"
    "  if is_prime[i] then\n"
    "    append i to primes\n"
    "  end if\n"
    "end for\n"
    "print primes"
)
DICE_MAX_STATS = (
    "seed(42)\n"
    "trials ← 20\n"  # small, so the trace table draws quickly (Simon, 2026-11-22)
    "// big: the larger die; total and total_sq: sums of big and of big²\n"
    "total ← 0\n"
    "total_sq ← 0\n"
    "for trial from 1 to trials\n"
    "  die1 ← randint(1, 6)\n"
    "  die2 ← randint(1, 6)\n"
    "  if die1 > die2 then\n"
    "    big ← die1\n"
    "  else\n"
    "    big ← die2\n"
    "  end if\n"
    "  total ← total + big\n"
    "  total_sq ← total_sq + big * big\n"
    "end for\n"
    "mean ← total / trials\n"
    "// sample standard deviation (divide by trials - 1)\n"
    "sd ← sqrt((total_sq - trials * mean * mean) / (trials - 1))\n"
    "print mean\n"
    "print sd"
)
D4_SAMPLE_SPACE = (
    "// every ordered pair from two four-sided dice\n"
    "outcomes ← []\n"
    "for first from 1 to 4\n"
    "  for second from 1 to 4\n"
    "    append [first, second] to outcomes\n"
    "  end for\n"
    "end for\n"
    "print outcomes"
)
LEFT_RIEMANN = (
    "define f(x)\n"
    "  return eˣ\n"
    "end\n"
    "\n"
    "// left Riemann sum: n rectangles of width h, from a to b\n"
    "n ← 10\n"
    "a ← 0\n"
    "b ← 1\n"
    "h ← (b - a) / n\n"
    "total ← 0\n"
    "for i from 0 to n - 1\n"
    "  total ← total + f(a + i * h) * h\n"
    "end for\n"
    "print total"
)
POLYNOMIAL_NEWTON = (
    "// a polynomial is represented by the list of its coefficients\n"
    "\n"
    "// Evaluate the polynomial with coeffs at the value of x\n"
    "define poly(coeffs, x)\n"
    "  value ← 0\n"
    "  for each coeff in coeffs\n"
    "    value ← value * x + coeff\n"
    "  end for\n"
    "  return value\n"
    "end\n"
    "\n"
    "// Calculate the coeffs of the derivative polynomial\n"
    "define derivative(coeffs)\n"
    "  dcoeffs ← []\n"
    "  n ← len(coeffs) - 1\n"
    "  for i from 1 to len(coeffs) - 1\n"
    "    append (n - i + 1) * coeffs[i] to dcoeffs\n"
    "  end for\n"
    "  return dcoeffs\n"
    "end\n"
    "\n"
    "// f(x) = x³ + 0x² - 2x - 5\n"
    "// f'(x) = 3x² + 0x - 2\n"
    "f ← [1, 0, -2, -5]\n"
    "df ← derivative(f)\n"
    "// Newton's method, from x = 1\n"
    "x ← 1\n"
    "for i from 1 to 8\n"
    "  x ← x - poly(f, x) / poly(df, x)\n"
    "  print x\n"
    "end for"
)

# Doc > Examples, group by group: (group, ((label, program), ...))
EXAMPLE_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Intro", (("Linear (two D6)", LINEAR), ("Loop (Fibonacci)", EXAMPLE))),
    ("Number theory", (("GCD and LCM", GCD_LCM), ("Prime sieve (1 to 100)", PRIME_SIEVE))),
    ("Probability", (("Two D6: larger", DICE_MAX_STATS), ("Two D4 sample space", D4_SAMPLE_SPACE))),
    (
        "Numerical methods",
        (
            ("Bisection", BISECTION),
            ("Polynomial + Newton", POLYNOMIAL_NEWTON),
            ("Left Riemann sum", LEFT_RIEMANN),
        ),
    ),
)


def example(group: str, label: str) -> str | None:
    """The program Doc > Examples > `group` > `label` loads, or None when there is none."""
    for name, items in EXAMPLE_GROUPS:
        if name == group:
            return dict(items).get(label)
    return None
