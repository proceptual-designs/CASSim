"""The Statistics application's Distribution and Inv. Distribution, as a model (no Flet; SDD-16;
slice 8h).

Calc ▸ Distribution and Calc ▸ Inv. Distribution open a wizard: a command chosen from a list,
then its boxes, then its results with the boxes' values after them, and a graph of the region
(user's guide pp. 139-149; How Do I pp. 97-105; Examples booklet 0709-0714). The labels and the
examples are the guide's; the empty boxes, the error wording, the inverse tails and the bars are
the emulator's (ClassPad check 5, rows AI); the continuous graphs' windows are a guess.

The continuous distributions are `densities` (`math` only: the browser's UI has no mpmath); the
discrete ones are worked out here from their terms, in floating point (each term from `lgamma`,
so a large Numtrial or a tiny pos stays quick), summed outward from the mode until the terms
left are too small to change the sum.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from cassim.device.wizard import Field
from cassim.devices.classpad import densities as dist
from cassim.devices.classpad.graph_table import PLAIN_FORMAT, GraphFormat, Scales, axes
from cassim.devices.classpad.statgraph import Plot
from cassim.devices.classpad.statistics import Report, number, shown
from cassim.graph.sampling import Viewport, Window, automatic_tick_step, sample_function
from cassim.graph.scene import Align, Box, Fill, Label, Layer, Scene, Segments, Shape, Stroke

DISTRIBUTION, INVERSE = "Distribution", "Inv. Distribution"
COMMAND = "command"  # the first page's box
INFINITY, MINUS_INFINITY = "∞", "-∞"
TAILS = ("Center", "Left", "Right")  # Inverse Normal CD's Tail setting (p. 145; AI2)
_ERROR = "Stat Calculation"  # the emulator's message for a box that will not do (AI8)
DOMAIN = "Domain"  # a sample or success count above the population (AI8)
_MANY = 60  # a discrete distribution with more values than this is drawn in part
_FAINT = 1e-4  # a bar this share of the tallest or less is not drawn (a guess, AI)
_BARS = 500  # at most this many bars each side of the mode
_NEGLIGIBLE = 1e-17  # a term this share of the sum so far ends the sum (past the mode)
_WALK = 10**6  # a sum needing more terms than this each side is refused, not left to run


@dataclass(frozen=True)
class Command:
    """A wizard command: its name, its boxes as (key, label, default), and the status bar's
    name for it."""

    name: str
    boxes: tuple[tuple[str, str, str], ...]
    short: str


# Every box starts empty but σ 1 and μ 0 (check 5 AI2)
_X, _LOWER, _UPPER = ("x", "x", ""), ("lower", "Lower", ""), ("upper", "Upper", "")
_SIGMA, _MU = ("sigma", "σ", "1"), ("mu", "μ", "0")
_DF, _NDF, _DDF = ("df", "df", ""), ("ndf", "n:df", ""), ("ddf", "d:df", "")
_TRIALS, _POS = ("trials", "Numtrial", ""), ("pos", "pos", "")
_LAMBDA, _PROB = ("lam", "λ", ""), ("prob", "prob", "")
_HYPER = (("n", "n", ""), ("big_m", "M", ""), ("big_n", "N", ""))

# Calc ▸ Distribution's list, in the guide's order (pp. 145-147)
DISTRIBUTIONS: tuple[Command, ...] = (
    Command("Normal PD", (_X, _SIGMA, _MU), "NormPD"),
    Command("Normal CD", (_LOWER, _UPPER, _SIGMA, _MU), "NormCD"),
    Command("Student's t PD", (_X, _DF), "TPD"),
    Command("Student's t CD", (_LOWER, _UPPER, _DF), "TCD"),
    Command("χ² PD", (_X, _DF), "ChiPD"),
    Command("χ² CD", (_LOWER, _UPPER, _DF), "ChiCD"),
    Command("F PD", (_X, _NDF, _DDF), "FPD"),
    Command("F CD", (_LOWER, _UPPER, _NDF, _DDF), "FCD"),
    Command("Binomial PD", (_X, _TRIALS, _POS), "BinomialPD"),
    Command("Binomial CD", (_LOWER, _UPPER, _TRIALS, _POS), "BinomialCD"),
    Command("Poisson PD", (_X, _LAMBDA), "PoissonPD"),
    Command("Poisson CD", (_LOWER, _UPPER, _LAMBDA), "PoissonCD"),
    Command("Geometric PD", (_X, _POS), "GeoPD"),
    Command("Geometric CD", (_LOWER, _UPPER, _POS), "GeoCD"),
    Command("Hypergeometric PD", (_X, *_HYPER), "HypergeoPD"),
    Command("Hypergeometric CD", (_LOWER, _UPPER, *_HYPER), "HypergeoCD"),
)
# Calc ▸ Inv. Distribution's list (p. 147)
INVERSES: tuple[Command, ...] = (
    Command(
        "Inverse Normal CD", (("tail", "Tail setting", "Center"), _PROB, _SIGMA, _MU), "InvNormCD"
    ),
    Command("Inverse t CD", (_PROB, _DF), "InvTCD"),
    Command("Inverse χ² CD", (_PROB, _DF), "InvChiCD"),
    Command("Inverse F CD", (_PROB, _NDF, _DDF), "InvFCD"),
    Command("Inverse Binomial CD", (_PROB, _TRIALS, _POS), "InvBinomialCD"),
    Command("Inverse Poisson CD", (_PROB, _LAMBDA), "InvPoissonCD"),
    Command("Inverse Geo CD", (_PROB, _POS), "InvGeoCD"),
    Command("Inverse Hypergeometric", (_PROB, *_HYPER), "InvHypergeoCD"),
)
COMMANDS = {command.name: command for command in (*DISTRIBUTIONS, *INVERSES)}


def command_field(kind: str) -> Field:
    """The wizard's first page: the command, from the Distribution or Inv. Distribution list."""
    listed = DISTRIBUTIONS if kind == DISTRIBUTION else INVERSES
    return Field(COMMAND, kind, listed[0].name, choices=tuple((c.name, c.name) for c in listed))


def fields(name: str, values: dict[str, str] | None = None) -> tuple[Field, ...]:
    """The command's boxes, in the device's order, with `values` (Back keeps what was typed)."""
    kept = values or {}
    found: list[Field] = []
    for key, label, default in COMMANDS[name].boxes:
        value = kept.get(key, default)
        if key == "tail":
            found.append(Field(key, label, value, choices=tuple((t, t) for t in TAILS)))
        else:
            found.append(Field(key, label, value))
    return tuple(found)


# ---- reading the boxes -------------------------------------------------------------------------


def _value(text: str) -> float:
    """A box's number; ±∞ for a bound."""
    cleaned = text.strip().replace("−", "-")
    if cleaned in (INFINITY, "+∞", "inf", "infinity"):
        return math.inf
    if cleaned in (MINUS_INFINITY, "-inf", "-infinity"):
        return -math.inf
    found = number(cleaned) if cleaned else None
    if found is None or (isinstance(found, float) and math.isnan(found)):
        raise ValueError(_ERROR)
    return float(found)


def _whole(text: str, *, least: int = 0) -> int:
    value = _value(text)
    if not math.isfinite(value) or value != int(value) or value < least:
        raise ValueError(_ERROR)
    return int(value)


def _chance(text: str) -> Fraction:
    """A probability as an exact fraction (a decimal as the fraction it stands for)."""
    found = number(text.strip())
    if found is None:
        raise ValueError(_ERROR)
    value = Fraction(found)
    if not 0 <= value <= 1:
        raise ValueError(_ERROR)
    return value


def _positive(text: str) -> float:
    value = _value(text)
    if not (math.isfinite(value) and value > 0):
        raise ValueError(_ERROR)
    return value


# ---- the discrete distributions ----------------------------------------------------------------


@dataclass(frozen=True)
class Discrete:
    """A discrete distribution: its least and greatest values, its terms and a mode (the terms
    rise to it and fall after it, for each of the four)."""

    low: int
    high: int | None  # None: no greatest value (Poisson, geometric)
    term: Callable[[int], float]
    mode: int = 0

    def total(self, lower: int, upper: int) -> float:
        """P(lower ≤ X ≤ upper): the terms from the mode (or the end of the range nearest it)
        outward, until a term is too small to matter or the range ends."""
        start = max(lower, self.low)
        end = upper if self.high is None else min(upper, self.high)
        if start > end:
            return 0.0
        middle = min(max(self.mode, start), end)
        found = 0.0
        for keys in (range(middle, end + 1), range(middle - 1, start - 1, -1)):
            for steps, k in enumerate(keys):
                value = self.term(k)
                found += value
                falling = k > self.mode if keys.step > 0 else k < self.mode
                if falling and value <= found * _NEGLIGIBLE:
                    break
                if steps > _WALK:
                    raise ValueError(_ERROR)
        return found

    def least_with(self, prob: float) -> int:
        """The least x with P(X ≤ x) at least `prob` (the inverse commands, p. 86)."""
        if not 0 <= prob <= 1:
            raise ValueError(_ERROR)
        total, k = 0.0, self.low
        while True:
            total += float(self.term(k))
            if total >= prob - 1e-12 or (self.high is not None and k >= self.high):
                return k
            k += 1
            if k - self.low > 10**6:
                raise ValueError(_ERROR)

    def span(self) -> tuple[int, int]:
        """The values drawn: all of them, or when there are many the ones around the mode
        whose bars can be seen, at most `_BARS` each side."""
        if self.high is not None and self.high - self.low <= _MANY:
            return self.low, self.high
        faint = self.term(self.mode) * _FAINT
        low = high = self.mode
        while low > self.low and self.mode - low < _BARS and self.term(low - 1) > faint:
            low -= 1
        while (
            (self.high is None or high < self.high)
            and high - self.mode < _BARS
            and self.term(high + 1) > faint
        ):
            high += 1
        return low, high


def _log_choose(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def binomial(trials: int, pos: Fraction) -> Discrete:
    if pos in (0, 1):  # every trial fails, or every one succeeds
        certain = 0 if pos == 0 else trials
        return Discrete(0, trials, lambda k: float(k == certain), certain)
    log_p, log_q = math.log(pos), math.log1p(-float(pos))

    def term(k: int) -> float:
        return math.exp(_log_choose(trials, k) + k * log_p + (trials - k) * log_q)

    return Discrete(0, trials, term, min(trials, math.floor((trials + 1) * pos)))


def poisson(lam: float) -> Discrete:
    return Discrete(
        0, None, lambda k: math.exp(k * math.log(lam) - lam - math.lgamma(k + 1)), math.floor(lam)
    )


def geometric(pos: Fraction) -> Discrete:
    if pos == 0:
        raise ValueError(_ERROR)
    if pos == 1:
        return Discrete(1, None, lambda k: float(k == 1), 1)
    log_q, p = math.log1p(-float(pos)), float(pos)
    return Discrete(1, None, lambda k: math.exp((k - 1) * log_q) * p, 1)


def hypergeometric(sample: int, successes: int, population: int) -> Discrete:
    if not sample <= population or not successes <= population:
        raise ValueError(DOMAIN)
    whole = _log_choose(population, sample)
    low, high = max(0, sample + successes - population), min(sample, successes)

    def term(k: int) -> float:
        return math.exp(
            _log_choose(successes, k) + _log_choose(population - successes, sample - k) - whole
        )

    mode = (sample + 1) * (successes + 1) // (population + 2)
    return Discrete(low, high, term, min(max(mode, low), high))


def _discrete(name: str, values: dict[str, str]) -> Discrete:
    if name.startswith(("Binomial", "Inverse Binomial")):
        return binomial(_whole(values["trials"]), _chance(values["pos"]))
    if name.startswith(("Poisson", "Inverse Poisson")):
        return poisson(_positive(values["lam"]))
    if name.startswith(("Geometric", "Inverse Geo")):
        return geometric(_chance(values["pos"]))
    return hypergeometric(
        _whole(values["n"]), _whole(values["big_m"]), _whole(values["big_n"], least=1)
    )


# ---- the results -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Region:
    """What the graph shades: a density from `lower` to `upper`, or a discrete distribution's
    bars from `lower` to `upper`; `point` marks a PD command's x."""

    density: Callable[[float], float] | None
    discrete: Discrete | None
    window: tuple[float, float]  # x from and to
    lower: float = -math.inf
    upper: float = math.inf
    point: float | None = None
    caption: str = ""  # the line at the top (`p=0.6914624 Lower=-∞ Upper=0.5`)
    outside: bool = False  # shade both tails, outside `lower` to `upper` (a ≠ test)
    fixed: bool = False  # the window is not widened to show a bound past it (a test, AJ7)
    tallest: float = 10.0  # the most the graph shows of a curve with no top


@dataclass(frozen=True)
class Result:
    report: Report
    region: Region | None  # None: no graph (the inverses but Normal, p. 140)
    boxes: Plot | None = None  # One-Way ANOVA's graph, a box plot for each group


def _bound(value: float) -> str:
    return INFINITY if value == math.inf else MINUS_INFINITY if value == -math.inf else shown(value)


def calculate(name: str, values: dict[str, str]) -> Result:
    """The command worked out from its boxes. Raises ValueError for a box that will not do."""
    command = COMMANDS[name]
    try:
        rows, region = _worked(name, values)
    except (ArithmeticError, KeyError) as error:
        raise ValueError(_ERROR) from error
    echoed = []
    for key, label, _ in command.boxes:
        text = values.get(key, "").strip()
        echoed.append((label, text if key == "tail" else _bound(_value(text))))
    second = _second_answer(name, values, rows) if name in _DISCRETE_INVERSES else []
    return Result(Report(name, (*rows, *echoed, *second)), region)


_DISCRETE_INVERSES = ("Inverse Binomial CD", "Inverse Poisson CD", "Inverse Geo CD",
                      "Inverse Hypergeometric")  # fmt: skip


def _least(found: Discrete, prob: Fraction) -> str:
    """xInv: the least x with P(X ≤ x) at least prob; ∞ for prob 1 when X has no greatest
    value (Inverse Poisson CD, ClassPad check 5 AI5)."""
    if prob == 1 and found.high is None:
        return INFINITY
    return str(found.least_with(float(prob)))


def _second_answer(
    name: str, values: dict[str, str], rows: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """The discrete inverses also work xInv out for prob less one in the digit after its last
    (UG p. 86: `*xInv`), and show it under a `prob−0.1` line only when the two differ (ClassPad
    check 5 AI5: prob 1, λ 2.26 gives xInv ∞ and *xInv 4; 0.6331 and 0.38228 for Inverse
    Binomial CD give no second row). [TBC] the step for other probs: the one case seen is 1."""
    text = values.get("prob", "").strip()
    if not text.replace(".", "", 1).isdigit():
        return []
    places = len(text.partition(".")[2]) + 1
    step = Fraction(1, 10**places)
    lowered = _chance(text) - step
    if lowered < 0:
        return []
    again = _least(_discrete(name, values), lowered)
    if again == rows[0][1]:
        return []
    return [(f"prob−{shown(float(step))}", ""), ("*xInv", again)]


def _worked(name: str, v: dict[str, str]) -> tuple[list[tuple[str, str]], Region | None]:
    if name in ("Normal PD", "Normal CD", "Inverse Normal CD"):
        return _normal(name, v)
    if name in ("Student's t PD", "Student's t CD", "χ² PD", "χ² CD", "F PD", "F CD"):
        return _continuous(name, v)
    if name in ("Inverse t CD", "Inverse χ² CD", "Inverse F CD"):
        return _continuous_inverse(name, v), None
    found = _discrete(name, v)
    if name.startswith("Inverse"):
        return [("xInv", _least(found, _chance(v["prob"])))], None
    if name.endswith("PD"):
        x = _whole(v["x"])
        prob = found.total(x, x)
        # no caption: the graph opens in trace at x, `xc=3  Fc=0.2149908` (check 5 AI7)
        return [("prob", shown(prob))], Region(None, found, found.span(), x, x, x)
    lower, upper = _whole(v["lower"]), _whole(v["upper"])
    prob = found.total(lower, upper)
    caption = f"p={shown(prob)}"  # the bounds are not shown (check 5 AI7)
    return [("prob", shown(prob))], Region(None, found, found.span(), lower, upper, None, caption)


def _normal(name: str, v: dict[str, str]) -> tuple[list[tuple[str, str]], Region]:
    sigma, mu = _positive(v["sigma"]), _value(v["mu"])

    def density(x: float) -> float:
        return dist.norm_pdf(x, mu, sigma)

    window = (mu - 4 * sigma, mu + 4 * sigma)
    if name == "Normal PD":
        x = _value(v["x"])
        prob = density(x)
        return [("prob", shown(prob))], Region(
            density, None, window, point=x, caption=f"p={shown(prob)}"
        )
    if name == "Normal CD":
        lower, upper = _value(v["lower"]), _value(v["upper"])
        prob = dist.norm_cdf(lower, upper, mu, sigma)
        rows = [("prob", shown(prob)), ("z Low", _bound((lower - mu) / sigma)),
                ("z Up", _bound((upper - mu) / sigma))]  # fmt: skip
        caption = f"p={shown(prob)} Lower={_bound(lower)} Upper={_bound(upper)}"
        return rows, Region(density, None, window, lower, upper, caption=caption)
    tail, prob = v.get("tail", "Center"), float(_chance(v["prob"]))

    def inverse(area: float) -> float:
        """Prob 0 and 1 are -∞ and ∞, not an error (check 5 AI8)."""
        if area <= 0:
            return -math.inf
        return math.inf if area >= 1 else dist.inv_norm(area, mu, sigma)

    if tail == "Center":
        x1, x2 = (mu, mu) if prob == 0 else (inverse((1 - prob) / 2), inverse((1 + prob) / 2))
        caption = f"x1={_bound(x1)} x2={_bound(x2)}"
        rows = [("x₁InvN", _bound(x1)), ("x₂InvN", _bound(x2))]
        return rows, Region(density, None, window, x1, x2, caption=caption)
    x1 = inverse(prob if tail == "Left" else 1 - prob)
    lower, upper = (-math.inf, x1) if tail == "Left" else (x1, math.inf)
    region = Region(density, None, window, lower, upper, caption=f"x1={_bound(x1)}")
    return [("x₁InvN", _bound(x1))], region


def _continuous(name: str, v: dict[str, str]) -> tuple[list[tuple[str, str]], Region]:
    if name.startswith("Student"):
        df = _positive(v["df"])
        density: Callable[[float], float] = lambda x: dist.t_pdf(x, df)  # noqa: E731
        area = lambda a, b: dist.t_cdf(a, b, df)  # noqa: E731
        window, low, high = (-5.0, 5.0), "t Low", "t Up"
    elif name.startswith("χ²"):
        df = _positive(v["df"])
        density = lambda x: dist.chi2_pdf(x, df) if x > 0 else 0.0  # noqa: E731
        area = lambda a, b: dist.chi2_cdf(max(a, 0.0), max(b, 0.0), df)  # noqa: E731
        window, low, high = (0.0, max(df + 4 * math.sqrt(2 * df), 8.0)), "", ""
    else:
        ndf, ddf = _positive(v["ndf"]), _positive(v["ddf"])
        density = lambda x: dist.f_pdf(x, ndf, ddf) if x > 0 else 0.0  # noqa: E731
        area = lambda a, b: dist.f_cdf(max(a, 0.0), max(b, 0.0), ndf, ddf)  # noqa: E731
        window, low, high = (0.0, 5.0), "", ""
    if name.endswith("PD"):
        x = _value(v["x"])
        prob = density(x)
        return [("prob", shown(prob))], Region(
            density, None, window, point=x, caption=f"p={shown(prob)}"
        )
    lower, upper = _value(v["lower"]), _value(v["upper"])
    prob = area(lower, upper)
    rows = [("prob", shown(prob))]
    if low:
        rows += [(low, _bound(lower)), (high, _bound(upper))]
    caption = f"p={shown(prob)} Lower={_bound(lower)} Upper={_bound(upper)}"
    return rows, Region(density, None, window, lower, upper, caption=caption)


def _continuous_inverse(name: str, v: dict[str, str]) -> list[tuple[str, str]]:
    """xInv: the lower bound of the upper tail with area prob (p. 147; which tail, AI4). The
    whole line for prob 1, and nothing for 0 (check 6 AP23)."""
    prob = float(_chance(v["prob"]))
    if prob in (0, 1):
        for box in ("df",) if name != "Inverse F CD" else ("ndf", "ddf"):
            _positive(v[box])
        lowest = -math.inf if name == "Inverse t CD" else 0.0
        return [("xInv", _bound(lowest if prob else math.inf))]
    if name == "Inverse t CD":
        found = dist.inv_t(1 - prob, _positive(v["df"]))
    elif name == "Inverse χ² CD":
        found = dist.inv_chi2(1 - prob, _positive(v["df"]))
    else:
        found = dist.inv_f(1 - prob, _positive(v["ndf"]), _positive(v["ddf"]))
    return [("xInv", shown(found))]


# ---- the graph ---------------------------------------------------------------------------------


@dataclass
class Graph:
    """A result's graph: the curve or the bars, the region shaded, and its caption."""

    region: Region

    def scene(
        self,
        width: float,
        height: float,
        *,
        label_size: float = 12.0,
        look: GraphFormat = PLAIN_FORMAT,
    ) -> Scene:
        region = self.region
        x_min, x_max = region.window
        if region.discrete is not None:  # the bar for k stands on [k, k + 1] (check 5 AI7)
            x_min, x_max = x_min - 0.5, x_max + 1.5
        for bound in (region.lower, region.upper, region.point):  # a bound past the window
            if bound is not None and math.isfinite(bound) and not region.fixed:
                x_min, x_max = min(x_min, bound - 0.5), max(x_max, bound + 0.5)
        tallest = self._tallest(x_min, x_max)
        y_max = tallest * 1.25 or 1.0
        foot = 0.2 if region.discrete is not None and region.point is not None else 0.18
        window = Window(x_min, x_max, -y_max * foot, y_max)  # a trace's readout under the axis
        viewport = Viewport(window, width, height)
        # no mark up the y axis, so Graph Format's grid is upright lines only (check 6 AW1)
        scales = Scales(automatic_tick_step(x_min, x_max), 2 * y_max)
        shapes = (
            self._discrete(viewport, label_size) if region.discrete else self._density(viewport)
        )
        if region.caption:
            shapes.append(Label(width - 4, 2, region.caption, label_size, "ink", Align.RIGHT))
        layers = (
            axes(viewport, scales, look=look, label_size=label_size),
            Layer("curves", tuple(shapes)),
        )
        return Scene(width, height, layers)

    def _tallest(self, x_min: float, x_max: float) -> float:
        region = self.region
        if region.discrete is not None:
            low, high = region.discrete.span()
            return max(float(region.discrete.term(k)) for k in range(low, high + 1))
        density = region.density
        assert density is not None
        steps = [x_min + (x_max - x_min) * i / 200 for i in range(201)]
        found = [density(x) for x in steps]
        return min(max(found), region.tallest)

    def _density(self, viewport: Viewport) -> list[Shape]:
        region, window = self.region, viewport.window
        density = region.density
        assert density is not None
        stroke = Stroke("curve1", 1.5)
        shapes: list[Shape] = []
        lower = max(region.lower, window.x_min)
        upper = min(region.upper, window.x_max)
        if region.outside:
            for low, high in ((window.x_min, lower), (upper, window.x_max)):
                if low < high:
                    shapes.append(_area(density, low, high, viewport))
        elif region.point is None and lower < upper:
            shapes.append(_area(density, lower, upper, viewport))
        if region.point is not None:
            x, y = window.to_screen(region.point, 0, viewport.width, viewport.height)
            _, top = window.to_screen(
                region.point, density(region.point), viewport.width, viewport.height
            )
            shapes.append(Segments(((x, y), (x, top)), Stroke("curve2", 1.5)))
        shapes.extend(sample_function(density, viewport, stroke=stroke))
        return shapes

    def _discrete(self, viewport: Viewport, label_size: float) -> list[Shape]:
        """The bars, each standing on [k, k + 1] and shaded alike, the CD's range no
        differently; a PD's graph opens in trace at its x: a cursor on top of x's bar and
        the readout `xc=3  Fc=0.2149908` at the foot (check 5 AI7)."""
        region, window = self.region, viewport.window
        width, height = viewport.width, viewport.height
        found = region.discrete
        assert found is not None
        low, high = found.span()
        shapes: list[Shape] = []
        for k in range(low, high + 1):
            left, base = window.to_screen(k, 0, width, height)
            right, top = window.to_screen(k + 1, float(found.term(k)), width, height)
            corners = ((left, base), (right, base), (right, top), (left, top))
            shapes.append(Fill(corners, "curve1", 0.25))
            shapes.append(Box(left, top, right - left, base - top, Stroke("curve1", 1)))
        if region.point is not None:
            k = int(region.point)
            x, y = window.to_screen(k + 0.5, float(found.term(k)), width, height)
            arm = 6.0
            cross = ((x - arm, y), (x + arm, y), (x, y - arm), (x, y + arm))
            shapes.append(Segments(cross, Stroke("curve2", 2)))
            foot = height - label_size - 2
            shapes.append(Label(4, foot, f"xc={k}", label_size, "ink"))
            readout = f"Fc={shown(found.total(k, k))}"
            shapes.append(Label(width - 4, foot, readout, label_size, "ink", Align.RIGHT))
        return shapes


def _area(
    density: Callable[[float], float], lower: float, upper: float, viewport: Viewport
) -> Fill:
    window, width, height = viewport.window, viewport.width, viewport.height
    steps = 120
    top = [
        window.to_screen(
            x := lower + (upper - lower) * i / steps,
            min(_safe(density, x), window.y_max),
            width,
            height,
        )
        for i in range(steps + 1)
    ]
    edge = [window.to_screen(upper, 0, width, height), window.to_screen(lower, 0, width, height)]
    return Fill(tuple(top + edge), "curve1", 0.35)


def _safe(density: Callable[[float], float], x: float) -> float:
    try:
        found = density(x)
    except ArithmeticError, ValueError:
        return 0.0
    return found if math.isfinite(found) else 0.0


def names(commands: Sequence[Command]) -> list[str]:
    return [command.name for command in commands]
