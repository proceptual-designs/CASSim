"""The ClassPad's spellings, read by the shared lexer and parser (SDD-16 4.1; digest 3.3).

Typed spellings are CASSim's, as in the Nspire's: `@e`, `@i`, `pi`, `infinity`, `<=` and `>=`.
The ClassPad's store key `⇒` (typed `=>`) stores, as `→` does: `x+1⇒a`. The Nspire reads the same
spelling as "implies"; the ClassPad has no implication operator in Main.

Letters are single-letter variables: an unknown `ab` is `a·b`, as from the Var keyboard, while
a stored or built-in multi-letter name stays whole (SDD-16 3.3; the Computer view's rule awaits
the emulator check). `ab(3+b)` is still a call. A line that starts with `+`, `×`, `÷` or `^`
starts with `ans` (digest 3.3); `-` is the (−) key. `|` is already the weakest operator below
the store, as on the ClassPad. Still to come: the ClassPad's statements.
"""

from types import MappingProxyType

from cassim.core.syntax import ProgramForm, Syntax

_COMMANDS = "DelVar"  # statements written without parentheses; more as the corpus needs them
# ClassPad Basic (SDD-19 part 5; user's guide 12-4): the commands a program has, and those that
# are read but not built yet, so that a program that uses one says which
_IN_PROGRAMS = """
Local Print PrintNatural Message ClrText DispText Input InputStr InputFunc GetKey Pause Wait
SetStandard SetDecimal SetReal SetComplex SetDegree SetRadian SetGrad SetFix SetSci SetNormal
StrLen StrInv StrUpr StrLwr StrLeft StrRight StrMid StrJoin StrCmp StrSrc StrRotate StrShift
ExpToStr NumToChr NumToStr
"""
_LATER = """
Locate GetPen ChrToNum CopyVar MoveVar Rename Lock Unlock GetType GetFolder SetFolder NewFolder
DelFolder LockFolder UnlockFolder DefaultSetup ClrGraph Cls ClrPict RclPict StoPict ClearSheet
SheetActive SheetName DrawGraph DrawShade DrawConics DrawStat DrawFTGCon DrawFTGPlot DrawSeqCon
DrawSeqPlt DrawSeqEtrCon DrawSeqEtrPlt GraphType GTSelOn GTSelOff ViewWindow StoVWin RclVWin
ZAuto ZFactor Plot PlotOn PlotOff PlotChg PxlOn PxlOff PxlChg Line Circle Vertical Horizontal
Text TangentLine NormalLine Inverse Distance DispFTable DispDfrTbl DispDQTbl DispFibTbl
DispListEditor DispQutTbl DispSeqTbl DispSmryTbl DispStat StatGraph StatGraphSel LinearReg
MedMedLine QuadReg CubicReg QuartReg LogReg ExpReg abExpReg PowerReg SinReg LogisticReg
MultiSortA MultiSortD
"""
LATER = tuple(_LATER.split())
CLEARS = "\f"  # a line that ClrText shows: it takes away those before it
_ENDS = "Then ElseIf Else IfEnd To Step Next WhileEnd LpWhile Case Default SwitchEnd EndPrgm"
PROGRAM = ProgramForm(
    statements=MappingProxyType(
        {
            **{"if": "_if_then", "for": "_for_to", "while": "_while_end", "do": "_do"},
            **{"switch": "_switch", "return": "_return", "break": "_leaves", "skip": "_leaves"},
            **{"stop": "_leaves", "goto": "_leaves", "lbl": "_leaves"},
        }
    ),
    stops=MappingProxyType({word.casefold(): word for word in _ENDS.split()}),
    bodies=frozenset({"prgm"}),  # CASSim's own wrapper: the page shows only what is inside it
    remark="'",
    commands=MappingProxyType({name.casefold(): name for name in (*_IN_PROGRAMS.split(), *LATER)}),
    only_in_blocks=True,
    returns_values=True,
    where="from Main",
    store="⇒",
    lines_apart=True,
    keeps_last=True,
    setup_stays=True,
    strict_names=True,
    unset_is_name=True,
    undecided_lists=True,
)
_ONE_CHAR_NAMES = frozenset("π∞ⅈⅇ√∫∏∑")

SYNTAX = Syntax(
    operators=MappingProxyType(
        {
            ":=": ":=",
            "=>": "→",  # the store key ⇒
            "⇒": "→",
            "<=": "≤",
            ">=": "≥",
            "/=": "≠",
            "<>": "≠",
            "->": "→",
            "@<": "∠",
            "−": "-",
            "·": "*",
            "×": "*",
            "∗": "*",
            "÷": "/",
            **{ch: ch for ch in "+-*/^=<>≤≥≠(){}[],;:|!%°'&#∠→ᵀʳᵍ"},
        }
    ),
    postfix_at=MappingProxyType({"t": "ᵀ", "r": "ʳ", "g": "ᵍ", "d": "°"}),
    at_constants=MappingProxyType({"e": "ⅇ", "i": "ⅈ"}),
    word_operators=frozenset({"and", "or", "not", "xor"}),
    one_char_names=_ONE_CHAR_NAMES,
    not_name_chars=_ONE_CHAR_NAMES | frozenset("ᵀʳᵍᴇ"),
    commands=MappingProxyType({name.casefold(): name for name in _COMMANDS.split()}),
    number=r"0[bB][01]+|0[hH][0-9a-fA-F]+|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:(?:ᴇ|@E)[+-]?[0-9]+)?",
    dms=r"""[0-9]+(?:\.[0-9]*)?(?:°|@d)[0-9]+(?:\.[0-9]*)?'(?:[0-9]+(?:\.[0-9]*)?")?""",
    # and the two commands whose names have a sign no other name may (check 6 AU6, AU8)
    inverse_name=r"(?:sin|cos|tan|sec|csc|cot)h?⁻¹|Q[₁₃](?=\()|⊿list(?=\()",
    caret_inverse=r"(sin|cos|tan|sec|csc|cot)(h?)\^(?:-1|\(-1\))(?=\()",
    arrow_name=r"(?!)",  # the ClassPad has no names with an arrow inside
    prefix_roots=True,  # `√3`, `√2/2` (digest 5)
    adjacent_matrix_rows=True,  # `[[1,2][3,4]]` (digest 3.3)
    listed_conditions=True,  # `a*x+b|{a=2,b=5}`
    # `g(5)` outside `Define g(x)=…|0≤x≤3` (ClassPad emulator check 1, restricted-domain-3)
    false_condition="No Solution",
    conditions_pick_families=True,  # `ans|-π≤x≤π` (ClassPad emulator check 1, F2b)
    closes_brackets=True,  # `(2` is 2 (ClassPad emulator check 1, E4d)
    # Standard turns a typed decimal into a fraction (check 1, E2: `0.234+0.0716` is `191/625`),
    # a long one into a near fraction: `0.0099999999999` is `999999999/99999999901`, and
    # `0.123456789012345` is `6858705/55555511` (check 2, H1c, H1d; our reading in near_fraction)
    decimal_fractions=15,
    product_letters=frozenset("xyz"),
    single_letter_names=True,  # `ab` is `a·b` [TBC: the Computer view's typing rule]
    whole_names=frozenset({"MinValue", "MaxValue"}),
    constant_names=(("Undefined", "undef"),),  # as the ClassPad writes it (conventions.py)
    ans_before="+*/^×÷·",  # not `-`, which is typed for the (−) key (digest 3.3)
    code=True,  # CASSim's own: pseudocode and Python in the Program application (SDD-19 part 5)
    constants_restart=True,  # each solve starts at constn(1) (check 2, H4a, H4e)
    empty_argument_is_ans=True,  # `sin(` and `cos()` take ans (check 2, H7)
    refuses_circular=True,  # Define r(x)=r(x-1) is Circular Reference (check 2, G3)
    programs=True,
    form=PROGRAM,
    string_escapes=True,  # `"say \\"hi\\""` (user's guide 12-1)
    primed_names=True,  # `y'=2y` in dSolve; impDiff's `y'=-x/y` (digest 3.4)
)


def closed(text: str) -> str:
    """An entry with the round brackets it leaves open closed at its end, as EXE runs it
    (`closes_brackets`) and the history shows it: `factor(22/35` is `factor(22/35)`. Brackets in
    a string do not count, and a line the lexer cannot read is left as typed for the parser to
    report."""
    from cassim.core.errors import TISyntaxError  # noqa: PLC0415 (the lexer, when first used)
    from cassim.core.lexer import Kind, tokenize  # noqa: PLC0415

    try:
        tokens = tokenize(text, SYNTAX)
    except TISyntaxError:
        return text
    depth = 0
    for token in tokens:
        if token.kind is Kind.OP and token.text in "()":
            depth += 1 if token.text == "(" else -1
    return text + ")" * depth if depth > 0 else text
