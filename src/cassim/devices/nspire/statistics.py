"""Dialogs for confidence intervals and significance tests."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from cassim.device.keys import Action, Binding
from cassim.device.wizard import Field, Wizard

FREQUENCY = Field("freq", "Frequency List", "1")
CONFIDENCE_LEVEL = Field("level", "C-Level", "0.95")
ALTERNATIVE = Field(
    "alternative",
    "Alternate Hyp",
    "0",
    choices=(("0", "Ha: ≠"), ("-1", "Ha: <"), ("1", "Ha: >")),
)
POOLED = Field("pooled", "Pooled", "0", choices=(("0", "No"), ("1", "Yes")))


AT = Field("at", "XVal List")
LEVEL_ROW = Field("levels", "Lvls of Row Factor")


@dataclass(frozen=True)
class Counted:
    """A command on several lists: a first box asks how many, and a second has just that many
    (emulator run 14, R14-BL9). `answers` are the first box's values, in its order."""

    title: str
    command: str
    key: str
    asks: tuple[Field, ...]
    variables: bool = False  # y and its x lists; else groups
    extra: tuple[Field, ...] = ()
    save: bool = False  # Save RegEqn to

    def fields(self, answers: Sequence[str]) -> tuple[Field, ...]:
        """The second box's: the lists, then what else the command takes, in its order."""
        count = int(answers[-1])
        name = "X{} List" if self.variables else "List {}"
        lists = tuple(Field(f"list{n}", name.format(n)) for n in range(1, count + 1))
        first = (Field("y", "Y List"),) if self.variables else ()
        factor = (LEVEL_ROW,) if FACTOR in answers else ()
        return (*first, *lists, *factor, *self.extra)

    def problems(self, answers: Sequence[str]) -> bool:
        """Whether answers (from a menu's argument) would not do."""
        pairs = zip(self.asks, answers, strict=False)
        return len(answers) != len(self.asks) or any(f.problem(value) for f, value in pairs)


FACTOR = "factor"
_VARIABLES = (Field("count", "Num of Ind Vars", "1", whole=(1, 10)),)
_GROUPS = (
    Field("method", "Data Input Method", "data", choices=(("data", "Data"),)),
    Field("count", "Number of Groups", "2", whole=(2, 20)),
)
_COLUMNS = (
    Field("design", "Design", "block", choices=(("block", "Block"), (FACTOR, "2 Factor, Eq Reps"))),
    Field("count", "Lvls of Col Factor", "2", whole=(2, 10)),
)
COUNTED = (
    Counted("Multiple Linear Regression", "MultReg", "F", _VARIABLES, variables=True, save=True),
    Counted(
        "Multiple Reg Intervals",
        "MultRegIntervals",
        "8",
        _VARIABLES,
        variables=True,
        extra=(AT, CONFIDENCE_LEVEL),
    ),
    Counted("Multiple Reg Tests", "MultRegTests", "B", _VARIABLES, variables=True, save=True),
    Counted("ANOVA", "ANOVA", "C", _GROUPS),
    Counted("ANOVA 2-Way", "ANOVA2way", "D", _COLUMNS),
)


def counted(command: str) -> Counted | None:
    return next((each for each in COUNTED if each.command.casefold() == command.casefold()), None)


def ask_wizard(each: Counted, action: Action, prefix: str = "") -> Wizard:
    """The first box; OK opens the second through `action`."""

    def steps(values: Mapping[str, str]) -> list[Binding]:
        answers = ":".join(values[field.name].strip() for field in each.asks)
        return [Binding(action, f"{prefix}{each.command}:{answers}")]

    return Wizard(each.title, each.asks, steps=steps, variables=False)


def counted_wizard(argument: str) -> Wizard | None:
    """A Calculator's second box: `ANOVA:data:3`, `MultReg:2`. None if it is not one."""
    command, *answers = argument.split(":")
    each = counted(command)
    if each is None or each.problems(answers):
        return None
    fields = each.fields(answers)

    def build(values: Mapping[str, str]) -> str:
        save = values.get("save", "").strip()
        copy = f": CopyVar stat.RegEqn,{save}" if save else ""
        return build_command(each.command, fields, values) + copy

    def missing(values: Mapping[str, str]) -> list[str]:
        empty = (field.label for field in fields if not values.get(field.name, "").strip())
        return [f"{label}: this box cannot be left empty" for label in empty]

    saving = (Field("save", "Save RegEqn to", optional=True),) if each.save else ()
    return Wizard(
        each.title,
        (*fields, *saving),
        run=True,
        build=build,
        check=missing,
        back=(Binding("wizard", each.command.casefold()),),
    )


INTERVALS = (
    (
        "z Interval",
        "zInterval",
        "1",
        (
            Field("sigma", "σ", "1"),
            Field("mean", "x̄"),
            Field("n", "n"),
            CONFIDENCE_LEVEL,
        ),
    ),
    (
        "t Interval",
        "tInterval",
        "2",
        (Field("mean", "x̄"), Field("sd", "sx"), Field("n", "n"), CONFIDENCE_LEVEL),
    ),
    (
        "2-Sample z Interval",
        "zInterval_2Samp",
        "3",
        (
            Field("sigma1", "σ1"),
            Field("sigma2", "σ2"),
            Field("mean1", "x̄1"),
            Field("n1", "n1"),
            Field("mean2", "x̄2"),
            Field("n2", "n2"),
            CONFIDENCE_LEVEL,
        ),
    ),
    (
        "2-Sample t Interval",
        "tInterval_2Samp",
        "4",
        (
            Field("x1", "X1 List"),
            Field("x2", "X2 List"),
            Field("freq1", "Frequency List 1", "1"),
            Field("freq2", "Frequency List 2", "1"),
            CONFIDENCE_LEVEL,
            POOLED,
        ),
    ),
    (
        "1-Prop z Interval",
        "zInterval_1Prop",
        "5",
        (Field("successes", "Successes, x"), Field("n", "n"), CONFIDENCE_LEVEL),
    ),
    (
        "2-Prop z Interval",
        "zInterval_2Prop",
        "6",
        (
            Field("successes1", "Successes 1, x1"),
            Field("n1", "n1"),
            Field("successes2", "Successes 2, x2"),
            Field("n2", "n2"),
            CONFIDENCE_LEVEL,
        ),
    ),
    (
        "Linear Reg t Intervals",
        "LinRegtIntervals",
        "7",
        (
            Field("x", "X List"),
            Field("y", "Y List"),
            FREQUENCY,
            Field("slope", "Slope", "0"),
            CONFIDENCE_LEVEL,
        ),
    ),
    ("Multiple Reg Intervals", "MultRegIntervals", "8", ()),  # `COUNTED`, as three tests are
)

TESTS = (
    (
        "z Test",
        "zTest",
        "1",
        (
            Field("null", "μ0"),
            Field("sigma", "σ", "1"),
            Field("mean", "x̄"),
            Field("n", "n"),
            ALTERNATIVE,
        ),
    ),
    (
        "t Test",
        "tTest",
        "2",
        (
            Field("null", "μ0"),
            Field("mean", "x̄"),
            Field("sd", "sx"),
            Field("n", "n"),
            ALTERNATIVE,
        ),
    ),
    (
        "2-Sample z Test",
        "zTest_2Samp",
        "3",
        (
            Field("sigma1", "σ1", "1"),
            Field("sigma2", "σ2", "1"),
            Field("x1", "X1 List"),
            Field("x2", "X2 List"),
            Field("freq1", "Frequency List 1", "1"),
            Field("freq2", "Frequency List 2", "1"),
            ALTERNATIVE,
        ),
    ),
    (
        "2-Sample t Test",
        "tTest_2Samp",
        "4",
        (
            Field("x1", "X1 List"),
            Field("x2", "X2 List"),
            Field("freq1", "Frequency List 1", "1"),
            Field("freq2", "Frequency List 2", "1"),
            ALTERNATIVE,
            POOLED,
        ),
    ),
    (
        "1-Prop z Test",
        "zTest_1Prop",
        "5",
        (
            Field("p0", "p0"),
            Field("successes", "Successes, x"),
            Field("n", "n"),
            ALTERNATIVE,
        ),
    ),
    (
        "2-Prop z Test",
        "zTest_2Prop",
        "6",
        (
            Field("successes1", "Successes 1, x1"),
            Field("n1", "n1"),
            Field("successes2", "Successes 2, x2"),
            Field("n2", "n2"),
            ALTERNATIVE,
        ),
    ),
    (
        "χ² GOF",
        "χ²GOF",
        "7",
        (
            Field("observed", "Observed List"),
            Field("expected", "Expected List"),
            Field("df", "df"),
        ),
    ),
    ("χ² 2-way Test", "χ²2way", "8", (Field("observed", "Observed Matrix"),)),
    (
        "2-Sample F Test",
        "FTest_2Samp",
        "9",
        (
            Field("x1", "X1 List"),
            Field("x2", "X2 List"),
            Field("freq1", "Frequency List 1", "1"),
            Field("freq2", "Frequency List 2", "1"),
            ALTERNATIVE,
        ),
    ),
    (
        "Linear Reg t Test",
        "LinRegtTest",
        "A",
        (
            Field("x", "X List"),
            Field("y", "Y List"),
            FREQUENCY,
            ALTERNATIVE,
        ),
    ),
    ("Multiple Reg Tests", "MultRegTests", "B", ()),
    ("ANOVA", "ANOVA", "C", ()),
    ("ANOVA 2-Way", "ANOVA2way", "D", ()),
)


def command_wizard(title: str, name: str, fields: tuple[Field, ...]) -> Wizard:
    return Wizard(
        title,
        fields,
        run=True,
        build=lambda values: build_command(name, fields, values),
    )


def build_command(name: str, fields: tuple[Field, ...], values: Mapping[str, str]) -> str:
    typed = [values[field.name] for field in fields]
    kept = [t for t, field in zip(typed, fields, strict=True) if t.strip() or not field.optional]
    return f"{name} " + ",".join(kept)
