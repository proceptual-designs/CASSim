"""ClassPad Basic to and from pseudocode, and so Python too (SDD-19 part 5, FR-RUN-011): what it has
otherwise than TI-Basic. Capitals are told apart, a program can return a value, and its variables
are the calculator's unless `Local` names them.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.device.code_from_basic import Reader, opposite, steps_of
from cassim.device.code_to_basic import Writer
from cassim.device.code_translate import Basic
from cassim.devices.classpad.programs import LONGEST_NAME, WORDS, final
from cassim.runtime.pseudocode import tree

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from cassim.core.dialect import Dialect

# What has no equal in code and changes nothing a program works out, or only how it is shown
_LEFT_OUT = frozenset({
    "setstandard", "setdecimal", "setreal", "setcomplex", "setdegree", "setradian", "setgrad",
    "setfix", "setsci", "setnormal", "clrtext", "pause", "wait", "delvar",
})  # fmt: skip
_SHOWS = frozenset({"print", "printnatural", "message"})
_ALWAYS = ast.Compare(ast.Number("1"), (("=", ast.Number("1")),))  # `While 1=1`


class ClassPadReader(Reader):
    calls = MappingProxyType({**Reader.calls, "ceil": "ceil", "int": "int"})
    words = WORDS

    def __init__(self, function: ast.Call, body: ast.Expr | ast.Program, text: str) -> None:
        super().__init__(function, body, text)
        steps = body.body if isinstance(body, ast.Program) else ()
        self.final = final(steps)

    def block(self, steps: Sequence[ast.Step]) -> list[tree.Stmt]:
        """A plain `Return` after one with a value is part of it: together they go back."""
        kept = [
            step
            for at, step in enumerate(steps)
            if step != ast.Return() or not at or id(steps[at - 1]) not in self.final
        ]
        return super().block(kept)

    @staticmethod
    def key(name: str) -> str:
        return name

    def is_function(self) -> bool:
        return any(isinstance(step, ast.Return) and step.value for step in steps_of(self.body))

    def outside(self, params: set[str]) -> None:
        """Most programs name no `Local` variables, so this is said and not refused."""
        own = params | set(self.locals())
        given = [name for step in steps_of(self.body) for name in self.stored(step)]
        if names := sorted({name for name in given if name not in own}):
            self.notes.append(f"{', '.join(names)}: the function's own now, not the calculator's")

    @staticmethod
    def stored(step: ast.Step) -> Iterator[str]:
        match step:
            case ast.Store(target=ast.Name(text=name)) | ast.Assign(target=ast.Name(text=name)):
                yield name
            case ast.For(variable=variable):
                yield variable.text

    def own_statement(self, step: ast.Step, line: int) -> list[tree.Stmt] | None:
        match step:
            case ast.Repeat(condition=condition, body=body, after=False) if condition == _ALWAYS:
                return [tree.While(tree.Name("true", line), self.block(body), line)]
            case ast.Return(value=value) if value is not None and id(step) not in self.final:
                raise self.fail("the lines after this Return still run: put Return under it")
            case ast.Switch(subject=subject, cases=cases):
                return self.switch(subject, cases, line)
            case ast.Define(target=target, body=body) if not isinstance(
                body, ast.Program | ast.Code
            ):
                return [self.assign(target, body, line)]
            case ast.Command(name=name, args=args):
                return self.own_command(name, args, line)
        return None

    def own_command(
        self, name: str, args: tuple[ast.Expr, ...], line: int
    ) -> list[tree.Stmt] | None:
        match name.casefold(), args:
            case "disptext", _:  # the output is always in sight
                return []
            case word, _ if word in _LEFT_OUT:
                self.note(f"{name} is left out: it has no equal here")
                return []
            case word, (value, *_) if word in _SHOWS:
                if word != "print":
                    self.note(f"{name} is a plain print here")
                return [tree.Print([self.expr(value)], line)]
            case "input" | "inputstr" as word, (ast.Name() as target, *rest):
                read = "text" if word == "inputstr" else "num"
                asks = tree.Input(self.variable(target), line, read=read)
                match rest:
                    case []:
                        return [asks]
                    case [ast.String(value=asked), *_] if asked.strip():
                        return [tree.Print([tree.Str(asked)], line), asks]
        return None

    def note(self, said: str) -> None:
        if said not in self.notes:
            self.notes.append(said)

    def switch(
        self,
        subject: ast.Expr,
        cases: Sequence[tuple[ast.Expr | None, tuple[ast.Step, ...]]],
        line: int,
    ) -> list[tree.Stmt]:
        """An `if` with a branch for each case. A case ends with Break; one with nothing in it
        shares the next one's lines."""
        branches: list[tuple[tree.Expr, list[tree.Stmt], int]] = []
        orelse: list[tree.Stmt] | None = None
        wanted: tree.Expr | None = None  # the cases with nothing in them so far
        for number, (value, steps) in enumerate(cases):
            last = number == len(cases) - 1
            if value is None and (not last or wanted is not None):
                raise self.fail("a Default that is not on its own at the end has no equal here")
            ends = bool(steps) and steps[-1] == ast.Jump("Exit")
            inside = steps[:-1] if ends else steps
            if any(step == ast.Jump("Exit") for step in _outside_loops(inside)):
                raise self.fail("a Break part way through a Case has no equal in pseudocode")
            if value is None:
                orelse = self.block(inside) or None
                continue
            test: tree.Expr = tree.Compare(self.expr(subject), ("=",), (self.expr(value),), line)
            wanted = test if wanted is None else tree.Binary("or", wanted, test, line)
            if not steps and not last:
                continue
            if not ends and not last and steps[-1] != ast.Jump("Stop"):
                raise self.fail("a Case that runs on into the next has no equal: end it with Break")
            branches.append((wanted, self.block(inside), self.line))
            wanted = None
        if not branches:
            return orelse or []
        return [tree.If(branches, orelse, line)]

    def own_call(self, name: str, args: tuple[tree.Expr, ...]) -> tree.Expr | None:
        line = self.line
        match name, args:
            case "log", (base, value):  # `log(2,8)`: the base is first here
                top, bottom = (tree.Call("ln", (each,), line) for each in (value, base))
                return tree.Binary("÷", top, bottom, line)
            case "rand", (_, _):
                return tree.Call("randint", args, line)
            case "getkey", _:
                raise self.fail("GetKey gives a key's code, and getKey() its name")
        return None


def _outside_loops(steps: Sequence[ast.Step]) -> Iterator[ast.Step]:
    """Each statement a `Break` in which does not leave a loop. Those of a Switch are its own."""
    for step in steps:
        yield step
        if isinstance(step, ast.If):
            for _, inside in step.branches:
                yield from _outside_loops(inside)
            yield from _outside_loops(step.otherwise or ())


def _last_returns(body: Sequence[tree.Stmt]) -> set[int]:
    """The `id` of each return at the end of the program, which needs nothing after it."""
    match body[-1] if body else None:
        case tree.Return() as last:
            return {id(last)}
        case tree.If(branches=branches, orelse=orelse):
            blocks = [*(inside for _, inside, _ in branches), orelse or []]
            return {each for block in blocks for each in _last_returns(block)}
    return set()


class ClassPadWriter(Writer):
    LANGUAGE = "ClassPad Basic"
    REMARK = "'"
    FUNC = PRGM = "Prgm"  # one kind: a program can return a value
    LONGEST = LONGEST_NAME
    escapes = True
    DEFINES = True
    END_IF, END_WHILE, END_FOR = "IfEnd", "WhileEnd", "Next"
    BREAK, CONTINUE = "Break", "Skip"
    calls = MappingProxyType({
        **Writer.calls, "floor": "intg", "re": "re", "im": "im", "arg": "arg", "rand": "rand",
        "randint": "rand", "randominteger": "rand", "int": "int",
    })  # fmt: skip

    def __init__(
        self,
        is_command: Callable[[str], bool],
        params: Sequence[str],
        body: Sequence[tree.Stmt],
        dialect: Dialect,
    ) -> None:
        super().__init__(is_command, params, body, dialect)
        self.last = _last_returns(body)

    def statement(self, stmt: tree.Stmt, until: tree.Expr | None) -> None:
        """A value to return is set by one `Return`, and another goes back with it."""
        super().statement(stmt, until)
        if isinstance(stmt, tree.Return) and id(stmt) not in self.last:
            self.add(ast.Return())

    @staticmethod
    def key(name: str) -> str:
        return name

    def head(self, call: str, word: str) -> list[str]:
        return [f"Define {call}={word}"]

    def store(self, target: ast.Expr, value: ast.Expr) -> None:
        self.add(f"{value}⇒{target}")

    def define(self, head: ast.Call, body: ast.Expr) -> None:
        self.add(f"Define {head}={body}")

    def ask(self, place: ast.Name, prompt: str, *, text: bool) -> None:
        said = prompt.strip()
        if said.rstrip("?").strip() == place.text:
            said = ""  # what is asked with no words given
        word = "InputStr" if text else "Input"
        self.add(ast.Command(word, (place, ast.String(said, self.escapes)) if said else (place,)))

    def show(self, items: tuple[ast.Expr, ...]) -> None:
        if len(items) > 1:
            self.notes.append("each thing in a print has its own Print, and so its own line")
        for item in items or (ast.String(" "),):
            self.add(ast.Command("Print", (item,)))

    def seed(self, value: ast.Expr) -> None:
        raise self.fail(f"seed({value}) has no equal in {self.LANGUAGE} here")

    def test(self, word: str, test: ast.Expr) -> None:
        self.lines += [f"{word} {test}", "Then"]

    def for_loop(self, variable: str, ends: list[ast.Expr], body: list[tree.Stmt]) -> None:
        low, high, *step = ends
        by = f" Step {step[0]}" if step else ""
        self.inside(f"For {low}⇒{variable} To {high}{by}", body, self.END_FOR)

    def forever(self, body: list[tree.Stmt]) -> None:
        self.inside(f"While {_ALWAYS}", body, self.END_WHILE)

    def until(self, body: list[tree.Stmt], cond: tree.Expr, line: int) -> None:
        self.add("Do")
        self.block(body)
        self.line = line or self.line
        self.add(f"LpWhile {self.expr(opposite(cond))}")

    def joined(self, left: ast.Expr, right: ast.Expr) -> ast.Expr:
        raise self.fail("text joined with +: a ClassPad program does that with StrJoin")

    def as_number(self, value: ast.Expr) -> ast.Expr:
        raise self.fail("text made a number: a ClassPad program does that with StrToExp")

    def list_of(self, items: list[tree.Expr]) -> ast.Expr:
        found = super().list_of(items)
        return ast.Matrix(found.rows, bracketed=True) if isinstance(found, ast.Matrix) else found

    def own_call(self, name: str, args: tuple[ast.Expr, ...]) -> ast.Expr | None:
        match name, args:
            case "log10", (_,):
                return ast.Call("log", (ast.Number("10"), *args))
            case "ceil", (value,):
                return ast.Unary("-", ast.Call("intg", (ast.Unary("-", value),)))
            case "str", _:
                raise self.fail("str(): a ClassPad program does that with ExpToStr")
            case "getkey", _:
                raise self.fail("getKey() gives a key's name, and GetKey its code")
        return None


CLASSPAD_BASIC = Basic(ClassPadWriter.LANGUAGE, ClassPadReader, ClassPadWriter)
