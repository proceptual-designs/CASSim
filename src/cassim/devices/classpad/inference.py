"""The Statistics application's Test and Interval, as a model (no Flet; SDD-16; slice 8i).

Calc ▸ Test and Calc ▸ Interval open the same wizard as Distribution: the command and whether
the data are a list or typed values (List or Variable), then the command's boxes, then the
results (user's guide pp. 139-144 and 148-149; Examples booklet 0702-0708). A test's graph shades
its p-value under the statistic's distribution. The χ² tests and the ANOVAs are `anova`'s.

The boxes after the guide's examples (1-Sample Z Test and Z Int) and the rows' order for the
others are a guess (simulator-todo AJ). The normal, t and F distributions are `densities`
(`math` only), as the distribution wizards' are.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

from cassim.device.wizard import Field
from cassim.devices.classpad import anova, densities
from cassim.devices.classpad.distribution import (
    DISTRIBUTION,
    INVERSE,
    Region,
    Result,
    command_field,
)
from cassim.devices.classpad.statgraph import Plot
from cassim.devices.classpad.statistics import Report, number, shown

TEST, INTERVAL = "Test", "Interval"
COMMAND, DATA, TYPE = "command", "data", "type"
LIST, VARIABLE = "List", "Variable"
CONDITIONS = ("≠", "<", ">")
RHO = "\N{GREEK SMALL LETTER RHO}"  # the population correlation
LINEAR_FORMULA = "ŷ=a+b·x"  # Linear Reg t-Test's first row (check 5 AJ4)
_ERROR = "Stat Calculation"  # the emulator's message (check 5 AJ6)
_WINDOW = 3.7  # z is drawn from -3.7 to 3.7, whatever the statistic (check 5 AJ7)
_T_WINDOW = 4.0  # and t from -4 to 4 (check 6 AP26)

Columns = dict[str, list[Fraction]]


@dataclass(frozen=True)
class Command:
    """A Test or Interval command: its name, whether it takes List or Variable data, and the
    status bar's name."""

    name: str
    sampled: bool  # List or Variable (a proportion's command has only values)
    short: str


# Calc ▸ Test's list in the guide's order (pp. 141-143)
TESTS: tuple[Command, ...] = (
    Command("One-Sample Z-Test", True, "OneSampleZTest"),
    Command("Two-Sample Z-Test", True, "TwoSampleZTest"),
    Command("One-Prop Z-Test", False, "OnePropZTest"),
    Command("Two-Prop Z-Test", False, "TwoPropZTest"),
    Command("One-Sample t-Test", True, "OneSampleTTest"),
    Command("Two-Sample t-Test", True, "TwoSampleTTest"),
    Command("Linear Reg t-Test", False, "LinRegTTest"),
    Command(anova.CHI, False, "ChiTest"),
    Command(anova.GOF, False, "ChiGOFTest"),
    Command("Two-Sample F-Test", True, "TwoSampleFTest"),
    Command(anova.ONE_WAY, False, "OneWayANOVA"),
    Command(anova.TWO_WAY, False, "TwoWayANOVA"),
)
INTERVALS: tuple[Command, ...] = (
    Command("One-Sample Z Int", True, "OneSampleZInt"),
    Command("Two-Sample Z Int", True, "TwoSampleZInt"),
    Command("One-Prop Z Int", False, "OnePropZInt"),
    Command("Two-Prop Z Int", False, "TwoPropZInt"),
    Command("One-Sample t Int", True, "OneSampleTInt"),
    Command("Two-Sample t Int", True, "TwoSampleTInt"),
)
COMMANDS = {command.name: command for command in (*TESTS, *INTERVALS)}


def first_fields(kind: str) -> tuple[Field, ...]:
    """The wizard's first page: the command, and List or Variable, List first (p. 140;
    check 5 AJ1)."""
    listed = TESTS if kind == TEST else INTERVALS
    return (
        Field(
            COMMAND,
            kind,
            listed[0].name,
            choices=tuple((c.name, c.name) for c in listed),
        ),
        Field(DATA, "Data", LIST, choices=((LIST, LIST), (VARIABLE, VARIABLE))),
    )


def takes_list(command: str) -> bool:
    """Whether the command offers List or Variable: χ² Test, Linear Reg t-Test and the
    proportions' commands hide the choice (check 5 AJ1; the proportions' tests a guess)."""
    found = COMMANDS.get(command)
    return found is not None and found.sampled


def data_of(command: str, values: dict[str, str]) -> str:
    """How the first page says the command's data come: List, Variable, or a table's size."""
    if command == anova.TWO_WAY:
        return values.get(anova.SIZE, anova.SIZES[0])
    return values.get(DATA, LIST) if takes_list(command) else VARIABLE


# Calc's wizard: its first page's Type list, which swaps the command list in place (AI1)
TYPES = (TEST, INTERVAL, DISTRIBUTION, INVERSE)


def wizard_fields(kind: str, command: str = "", data: str = LIST) -> tuple[Field, ...]:
    """The wizard's first page on the screen: Type, the command, and List or Variable for a
    command that takes a list (check 5 AI1, AJ1), or Two-Way ANOVA's table size, which the
    device asks on a page of its own (check 6 AW4)."""
    found = [Field(TYPE, "Type", kind, choices=tuple((t, t) for t in TYPES))]
    if kind in (TEST, INTERVAL):
        listed, data_box = first_fields(kind)
    else:
        listed, data_box = command_field(kind), None
    if command:
        listed = replace(listed, default=command)
    found.append(listed)
    if data_box is not None and takes_list(listed.default):
        found.append(replace(data_box, default=data))
    if listed.default == anova.TWO_WAY:
        found.append(replace(anova.SIZE_BOX, default=data if data in anova.SIZES else "2×2"))
    return tuple(found)


def wizard_changed(before: dict[str, str], after: dict[str, str]) -> dict[str, str]:
    """The first page's values after a box changed: another Type lists its own commands from
    the first, and another command sets List again (check 5 AJ1)."""
    kind = after.get(TYPE, before.get(TYPE, TEST))
    command = after.get(COMMAND, "")
    if kind != before.get(TYPE):
        command = wizard_fields(kind)[1].default
    elif command == before.get(COMMAND):
        return {**after, TYPE: kind}
    return {TYPE: kind, COMMAND: command, DATA: LIST}


# ---- the boxes -------------------------------------------------------------------------------


def _condition(key: str, label: str) -> Field:
    return Field(key, label, CONDITIONS[0], choices=tuple((c, c) for c in CONDITIONS))


def fields(name: str, data: str, lists: Sequence[str]) -> tuple[Field, ...]:
    """The command's boxes in order (pp. 140-144; the guess for those the guide does not
    picture, AJ2)."""
    if name in anova.NAMES:
        return tuple(anova.fields(name, data, lists))
    by_list = data == LIST and COMMANDS[name].sampled
    names = tuple((n, n) for n in lists)
    first = lists[0] if lists else "list1"
    second = lists[1] if len(lists) > 1 else first

    def chosen(key: str, label: str, default: str) -> Field:
        return Field(key, label, default, choices=names)

    def freq(key: str, label: str) -> Field:
        return Field(key, label, "1", choices=(("1", "1"), *names))

    def one(suffix: str = "", *, with_sx: bool = False) -> list[Field]:
        """One sample: a list and its frequencies, or its mean, sx and n."""
        if by_list:
            default = first if suffix in ("", "1") else second
            return [chosen(f"list{suffix}", f"List{suffix and f'({suffix})'}", default),
                    freq(f"freq{suffix}", f"Freq{suffix and f'({suffix})'}")]  # fmt: skip
        found = [Field(f"mean{suffix}", f"x̄{_sub(suffix)}", "")]
        if with_sx:
            found.append(Field(f"sx{suffix}", f"sx{_sub(suffix)}", ""))
        found.append(Field(f"n{suffix}", f"n{_sub(suffix)}", ""))
        return found

    level = Field("level", "C-Level", "")
    pooled = Field("pooled", "Pooled", "Off", choices=(("Off", "Off"), ("On", "On")))
    boxes: dict[str, list[Field]] = {
        "One-Sample Z-Test": [
            _condition("cond", "μ condition"), Field("mu0", "μ₀", ""),
            Field("sigma", "σ", ""), *one(),
        ],
        "Two-Sample Z-Test": [
            _condition("cond", "μ1 condition"), Field("sigma1", "σ₁", ""),
            Field("sigma2", "σ₂", ""), *one("1"), *one("2"),
        ],
        "One-Prop Z-Test": [
            _condition("cond", "Prop condition"), Field("p0", "p₀", ""),
            Field("x", "x", ""), Field("n", "n", ""),
        ],
        "Two-Prop Z-Test": [
            _condition("cond", "p1 condition"), Field("x1", "x₁", ""), Field("n1", "n₁", ""),
            Field("x2", "x₂", ""), Field("n2", "n₂", ""),
        ],
        "One-Sample t-Test": [
            _condition("cond", "μ condition"), Field("mu0", "μ₀", ""), *one(with_sx=True),
        ],
        "Two-Sample t-Test": [
            _condition("cond", "μ1 condition"), *one("1", with_sx=True),
            *one("2", with_sx=True), pooled,
        ],
        "Linear Reg t-Test": [
            _condition("cond", f"β & {RHO} condition"), chosen("xlist", "XList", first),
            chosen("ylist", "YList", second), freq("freq", "Freq"),
        ],
        "Two-Sample F-Test": [
            _condition("cond", "σ1 condition"), *_f_samples(by_list, chosen, freq, first, second),
        ],
        "One-Sample Z Int": [level, Field("sigma", "σ", ""), *one()],
        "Two-Sample Z Int": [
            level, Field("sigma1", "σ₁", ""), Field("sigma2", "σ₂", ""), *one("1"), *one("2"),
        ],
        "One-Prop Z Int": [level, Field("x", "x", ""), Field("n", "n", "")],
        "Two-Prop Z Int": [
            level, Field("x1", "x₁", ""), Field("n1", "n₁", ""),
            Field("x2", "x₂", ""), Field("n2", "n₂", ""),
        ],
        "One-Sample t Int": [level, *one(with_sx=True)],
        "Two-Sample t Int": [level, *one("1", with_sx=True), *one("2", with_sx=True), pooled],
    }  # fmt: skip
    return tuple(boxes[name])


def _f_samples(
    by_list: bool,
    chosen: Callable[[str, str, str], Field],
    freq: Callable[[str, str], Field],
    first: str,
    second: str,
) -> list[Field]:
    if by_list:
        return [chosen("list1", "List(1)", first), freq("freq1", "Freq(1)"),
                chosen("list2", "List(2)", second), freq("freq2", "Freq(2)")]  # fmt: skip
    return [Field("sx1", "sx₁", ""), Field("n1", "n₁", ""),
            Field("sx2", "sx₂", ""), Field("n2", "n₂", "")]  # fmt: skip


def _sub(suffix: str) -> str:
    return {"1": "₁", "2": "₂"}.get(suffix, "")


# ---- reading the boxes -------------------------------------------------------------------------


def _value(values: dict[str, str], key: str) -> float:
    found = number(values.get(key, "").strip())
    if found is None or not math.isfinite(float(found)):
        raise ValueError(_ERROR)
    return float(found)


def _count(values: dict[str, str], key: str) -> int:
    value = _value(values, key)
    if value != int(value) or value < 0:
        raise ValueError(_ERROR)
    return int(value)


def _level(values: dict[str, str]) -> float:
    level = _value(values, "level")
    if not 0 < level < 1:
        raise ValueError(_ERROR)
    return level


def _positive(values: dict[str, str], key: str) -> float:
    value = _value(values, key)
    if not value > 0:
        raise ValueError(_ERROR)
    return value


@dataclass(frozen=True)
class Sample:
    mean: float
    sx: float  # NaN when not known (a Z command's typed values)
    n: int
    listed: bool  # from a list: sx is shown


def _sample(
    values: dict[str, str], columns: Columns, suffix: str, *, by_list: bool, with_sx: bool
) -> Sample:
    if not by_list:
        n = _count(values, f"n{suffix}")
        if n < 1:
            raise ValueError(_ERROR)
        sx = _positive(values, f"sx{suffix}") if with_sx else math.nan
        return Sample(_value(values, f"mean{suffix}"), sx, n, listed=False)
    data = _expanded(columns, values[f"list{suffix}"], values.get(f"freq{suffix}", "1"))
    if not data:
        raise ValueError("Too few data")
    floats = [float(v) for v in data]
    sx = statistics.stdev(floats) if len(floats) > 1 else math.nan
    return Sample(statistics.fmean(floats), sx, len(floats), listed=True)


def _expanded(columns: Columns, name: str, freq: str) -> list[Fraction]:
    data = columns.get(name)
    if data is None:
        raise ValueError("Invalid data type")
    if freq == "1":
        return list(data)
    weights = columns.get(freq)
    if weights is None or len(weights) != len(data):
        raise ValueError("Dimension mismatch")
    found: list[Fraction] = []
    for value, weight in zip(data, weights, strict=True):
        if weight < 0 or weight.denominator != 1:
            raise ValueError(_ERROR)
        found.extend([value] * int(weight))
    return found


# ---- p-values and their graphs -----------------------------------------------------------------


def _p_value(below: Callable[[float], float], statistic: float, condition: str) -> float:
    lower = below(statistic)
    if condition == "<":
        return lower
    if condition == ">":
        return 1 - lower
    return min(1.0, 2 * min(lower, 1 - lower))


def _symmetric_region(
    density: Callable[[float], float],
    statistic: float,
    condition: str,
    caption: str,
    reach: float = _WINDOW,
) -> Region:
    """z's or t's p-value shaded: one tail, or both for ≠. The window stays as it is, so a
    statistic far outside it shades nothing (check 5 AJ7: z = 56.58)."""
    at, window = statistic, (-reach, reach)
    if condition == "<":
        return Region(density, None, window, -math.inf, at, caption=caption, fixed=True)
    if condition == ">":
        return Region(density, None, window, at, math.inf, caption=caption, fixed=True)
    return Region(
        density, None, window, -abs(at), abs(at), caption=caption, outside=True, fixed=True
    )


def _normal(x: float) -> float:
    return densities.norm_pdf(x, 0, 1)


def _normal_below(x: float) -> float:
    return densities.norm_cdf(-math.inf, x, 0, 1)


def _z_result(
    title: tuple[str, str], z: float, condition: str, rows: list[tuple[str, str]]
) -> tuple[list[tuple[str, str]], Region]:
    prob = _p_value(_normal_below, z, condition)
    caption = f"z={shown(z)} p={shown(prob)}"
    found = [title, ("z", shown(z)), ("prob", shown(prob)), *rows]
    return found, _symmetric_region(_normal, z, condition, caption)


def _t_result(
    title: tuple[str, str], t: float, df: float, condition: str, rows: list[tuple[str, str]]
) -> tuple[list[tuple[str, str]], Region]:
    prob = _p_value(lambda x: densities.t_cdf(-math.inf, x, df), t, condition)
    caption = f"t={shown(t)} p={shown(prob)}"
    found = [title, ("t", shown(t)), ("prob", shown(prob)), ("df", shown(df)), *rows]
    return found, _symmetric_region(
        lambda x: densities.t_pdf(x, df), t, condition, caption, _T_WINDOW
    )


def _rows(sample: Sample, suffix: str = "") -> list[tuple[str, str]]:
    sub = _sub(suffix)
    found = [(f"x̄{sub}", shown(sample.mean))]
    if sample.listed or not math.isnan(sample.sx):
        found.append((f"sx{sub}", shown(sample.sx)))
    found.append((f"n{sub}", str(sample.n)))
    return found


# ---- the commands -------------------------------------------------------------------------------


def calculate(name: str, data: str, values: dict[str, str], columns: Columns) -> Result:
    """The command worked out. Raises ValueError with the device's kind of message (a guess at
    the wording, AJ6)."""
    by_list = data == LIST and COMMANDS[name].sampled
    try:
        if name in (c.name for c in INTERVALS):
            rows = _interval(name, values, columns, by_list=by_list)
            return Result(Report(name, tuple(rows)), None)
        if name in anova.NAMES:
            found, graph = anova.calculate(name, data, values, columns)
            report = Report(name, tuple(found))
            if isinstance(graph, Plot):
                return Result(report, None, graph)
            return Result(report, graph)
        rows, region = _test(name, values, columns, by_list=by_list)
        formula = LINEAR_FORMULA if name == "Linear Reg t-Test" else ""
    except (ArithmeticError, KeyError, TypeError) as error:
        raise ValueError(_ERROR) from error
    except ValueError as error:  # a density's own check carries a number, not a message
        if error.args and isinstance(error.args[0], str):
            raise
        raise ValueError(_ERROR) from error
    return Result(Report(name, tuple(rows), formula=formula), region)


def _test(
    name: str, v: dict[str, str], columns: Columns, *, by_list: bool
) -> tuple[list[tuple[str, str]], Region]:
    condition = v.get("cond", "≠")
    if name in ("One-Prop Z-Test", "Two-Prop Z-Test"):
        return _proportion_test(name, v, condition)
    if name == "Linear Reg t-Test":
        return _linear_reg_t(v, columns, condition)
    if name == "Two-Sample F-Test":
        return _f_test(v, columns, condition, by_list=by_list)
    return _mean_test(name, v, columns, condition, by_list=by_list)


def _mean_test(
    name: str, v: dict[str, str], columns: Columns, condition: str, *, by_list: bool
) -> tuple[list[tuple[str, str]], Region]:
    """The Z and t tests of one mean or two."""

    def sample(suffix: str = "", *, with_sx: bool = False) -> Sample:
        return _sample(v, columns, suffix, by_list=by_list, with_sx=with_sx)

    if name == "One-Sample Z-Test":
        mu0, sigma, s = _value(v, "mu0"), _positive(v, "sigma"), sample()
        z = (s.mean - mu0) / (sigma / math.sqrt(s.n))
        return _z_result((f"μ{condition}", shown(mu0)), z, condition, _rows(s))
    if name == "Two-Sample Z-Test":
        sigma1, sigma2 = _positive(v, "sigma1"), _positive(v, "sigma2")
        s1, s2 = sample("1"), sample("2")
        z = (s1.mean - s2.mean) / math.sqrt(sigma1**2 / s1.n + sigma2**2 / s2.n)
        rows = [*_rows(s1, "1"), *_rows(s2, "2")]
        return _z_result((f"μ1{condition}", "μ2"), z, condition, rows)
    if name == "One-Sample t-Test":
        mu0, s = _value(v, "mu0"), sample(with_sx=True)
        if not s.sx > 0 or s.n < 2:  # noqa: PLR2004  (t needs n - 1 ≥ 1 degrees of freedom)
            raise ValueError(_ERROR)
        t = (s.mean - mu0) / (s.sx / math.sqrt(s.n))
        return _t_result((f"μ{condition}", shown(mu0)), t, s.n - 1, condition, _rows(s))
    return _two_sample_t(v, sample("1", with_sx=True), sample("2", with_sx=True), condition)


def _proportion_test(
    name: str, v: dict[str, str], condition: str
) -> tuple[list[tuple[str, str]], Region]:
    if name == "One-Prop Z-Test":
        p0, x, n = _value(v, "p0"), _count(v, "x"), _count(v, "n")
        if not 0 < p0 < 1 or not n > 0 or x > n:
            raise ValueError(_ERROR)
        z = (x / n - p0) / math.sqrt(p0 * (1 - p0) / n)
        rows = [("p̂", shown(x / n)), ("n", str(n))]
        return _z_result((f"Prop{condition}", shown(p0)), z, condition, rows)
    x1, n1, x2, n2 = (_count(v, k) for k in ("x1", "n1", "x2", "n2"))
    if not (n1 > 0 and n2 > 0 and x1 <= n1 and x2 <= n2):
        raise ValueError(_ERROR)
    pooled = (x1 + x2) / (n1 + n2)
    if not 0 < pooled < 1:
        raise ValueError(_ERROR)
    z = (x1 / n1 - x2 / n2) / math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    rows = [("p̂₁", shown(x1 / n1)), ("p̂₂", shown(x2 / n2)), ("p̂", shown(pooled)),
            ("n₁", str(n1)), ("n₂", str(n2))]  # fmt: skip
    return _z_result((f"p1{condition}", "p2"), z, condition, rows)


def _two_sample_t(
    v: dict[str, str], s1: Sample, s2: Sample, condition: str
) -> tuple[list[tuple[str, str]], Region]:
    error, df, sp = _two_sample_spread(s1, s2, pooled=v.get("pooled") == "On")
    t = (s1.mean - s2.mean) / error
    rows = [*_rows(s1, "1"), *_rows(s2, "2")]
    if sp is not None:
        rows.insert(-2, ("sp", shown(sp)))
    return _t_result((f"μ1{condition}", "μ2"), t, df, condition, rows)


def _two_sample_spread(
    s1: Sample, s2: Sample, *, pooled: bool
) -> tuple[float, float, float | None]:
    """The standard error, the degrees of freedom and the pooled sp (None unpooled)."""
    if s1.n < 2 or s2.n < 2 or not (s1.sx > 0 and s2.sx > 0):  # noqa: PLR2004
        raise ValueError(_ERROR)
    if pooled:
        df = s1.n + s2.n - 2
        sp = math.sqrt(((s1.n - 1) * s1.sx**2 + (s2.n - 1) * s2.sx**2) / df)
        return sp * math.sqrt(1 / s1.n + 1 / s2.n), df, sp
    a, b = s1.sx**2 / s1.n, s2.sx**2 / s2.n
    df = (a + b) ** 2 / (a**2 / (s1.n - 1) + b**2 / (s2.n - 1))
    return math.sqrt(a + b), df, None


def _linear_reg_t(
    v: dict[str, str], columns: Columns, condition: str
) -> tuple[list[tuple[str, str]], Region]:
    """β and rho: the slope of y=a+b·x tested against 0 (p. 142); the rows end with the
    slope's standard error SEb (check 5 AJ4)."""
    xs = [float(x) for x in _expanded(columns, v["xlist"], v.get("freq", "1"))]
    ys = [float(y) for y in _expanded(columns, v["ylist"], v.get("freq", "1"))]
    if len(xs) != len(ys):
        raise ValueError("Dimension mismatch")
    if len(xs) < 3:  # noqa: PLR2004 (a slope and a spread need three points)
        raise ValueError("Too few data")
    n = len(xs)
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    if sxx == 0:
        raise ValueError(_ERROR)
    b = sxy / sxx
    a = my - b * mx
    residual = sum((y - a - b * x) ** 2 for x, y in zip(xs, ys, strict=True))
    se = math.sqrt(residual / (n - 2))
    if se == 0:
        raise ValueError(_ERROR)
    t = b / (se / math.sqrt(sxx))
    r = sxy / math.sqrt(sxx * syy) if syy else math.nan
    rows = [("a", shown(a)), ("b", shown(b)), ("se", shown(se)), ("r", shown(r)),
            ("r²", shown(r * r)), ("SEb", shown(se / math.sqrt(sxx)))]  # fmt: skip
    return _t_result((f"β&{RHO}{condition}", "0"), t, n - 2, condition, rows)


def _f_test(
    v: dict[str, str], columns: Columns, condition: str, *, by_list: bool
) -> tuple[list[tuple[str, str]], Region]:
    if by_list:
        s1 = _sample(v, columns, "1", by_list=True, with_sx=True)
        s2 = _sample(v, columns, "2", by_list=True, with_sx=True)
    else:
        s1 = Sample(math.nan, _positive(v, "sx1"), _count(v, "n1"), listed=False)
        s2 = Sample(math.nan, _positive(v, "sx2"), _count(v, "n2"), listed=False)
    if s1.n < 2 or s2.n < 2 or not (s1.sx > 0 and s2.sx > 0):  # noqa: PLR2004
        raise ValueError(_ERROR)
    f = s1.sx**2 / s2.sx**2
    df1, df2 = s1.n - 1, s2.n - 1
    prob = _p_value(lambda x: densities.f_cdf(0, x, df1, df2), f, condition)
    rows = [(f"σ1{condition}", "σ2"), ("F", shown(f)), ("prob", shown(prob))]
    if s1.listed:  # the means only from lists, before sx (ClassPad check 5 AJ5)
        rows += [("x̄₁", shown(s1.mean)), ("x̄₂", shown(s2.mean))]
    rows += [("sx₁", shown(s1.sx)), ("sx₂", shown(s2.sx)), ("n₁", str(s1.n)), ("n₂", str(s2.n))]
    high = max(5.0, min(f * 1.5, 20.0))
    upper_side = condition == ">" or (condition == "≠" and densities.f_cdf(0, f, df1, df2) > 0.5)  # noqa: PLR2004
    lower, upper = (f, math.inf) if upper_side else (0.0, f)
    region = Region(
        lambda x: densities.f_pdf(x, df1, df2) if x > 0 else 0.0,
        None,
        (0.0, high),
        lower,
        upper,
        caption=f"F={shown(f)} p={shown(prob)}",
    )
    return rows, region


def _interval(
    name: str, v: dict[str, str], columns: Columns, *, by_list: bool
) -> list[tuple[str, str]]:
    level = _level(v)
    z = densities.inv_norm((1 + level) / 2, 0, 1)

    def sample(suffix: str = "", *, with_sx: bool = False) -> Sample:
        return _sample(v, columns, suffix, by_list=by_list, with_sx=with_sx)

    def bounds(centre: float, margin: float) -> list[tuple[str, str]]:
        return [("Lower", shown(centre - margin)), ("Upper", shown(centre + margin))]

    if name == "One-Sample Z Int":
        sigma, s = _positive(v, "sigma"), sample()
        return [*bounds(s.mean, z * sigma / math.sqrt(s.n)), *_rows(s)]
    if name == "Two-Sample Z Int":
        sigma1, sigma2 = _positive(v, "sigma1"), _positive(v, "sigma2")
        s1, s2 = sample("1"), sample("2")
        margin = z * math.sqrt(sigma1**2 / s1.n + sigma2**2 / s2.n)
        return [*bounds(s1.mean - s2.mean, margin), *_rows(s1, "1"), *_rows(s2, "2")]
    if name == "One-Prop Z Int":
        x, n = _count(v, "x"), _count(v, "n")
        if not n > 0 or x > n:
            raise ValueError(_ERROR)
        p = x / n
        return [*bounds(p, z * math.sqrt(p * (1 - p) / n)), ("p̂", shown(p)), ("n", str(n))]
    if name == "Two-Prop Z Int":
        x1, n1, x2, n2 = (_count(v, k) for k in ("x1", "n1", "x2", "n2"))
        if not (n1 > 0 and n2 > 0 and x1 <= n1 and x2 <= n2):
            raise ValueError(_ERROR)
        p1, p2 = x1 / n1, x2 / n2
        margin = z * math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
        rows = [("p̂₁", shown(p1)), ("p̂₂", shown(p2)), ("n₁", str(n1)), ("n₂", str(n2))]
        return [*bounds(p1 - p2, margin), *rows]
    if name == "One-Sample t Int":
        s = sample(with_sx=True)
        if s.n < 2 or not s.sx > 0:  # noqa: PLR2004
            raise ValueError(_ERROR)
        critical = densities.inv_t((1 + level) / 2, s.n - 1)
        return [*bounds(s.mean, critical * s.sx / math.sqrt(s.n)), *_rows(s)]
    s1, s2 = sample("1", with_sx=True), sample("2", with_sx=True)
    error, df, sp = _two_sample_spread(s1, s2, pooled=v.get("pooled") == "On")
    critical = densities.inv_t((1 + level) / 2, df)
    rows = [("df", shown(df)), *_rows(s1, "1"), *_rows(s2, "2")]
    if sp is not None:
        rows.insert(-2, ("sp", shown(sp)))
    return [*bounds(s1.mean - s2.mean, critical * error), *rows]
