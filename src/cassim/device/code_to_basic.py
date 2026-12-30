"""Pseudocode written as a function or program in a calculator's own Basic (SDD-19 parts 5 and 6,
FR-RUN-011). `Writer` writes TI-Basic; another calculator's is one made from it. Python goes
through pseudocode. A page holds one function or program, so code with more is refused.
"""

from __future__ import annotations

import re
from dataclasses import fields, is_dataclass, replace
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TISyntaxError
from cassim.device.code_text import CodeMistake
from cassim.runtime.pseudocode import comments, tree
from cassim.runtime.pseudocode.interp import BUILTINS
from cassim.runtime.pseudocode.syntax import DEFAULT

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

    from cassim.core.dialect import Dialect

_CONSTANTS = {"π": "π", "pi": "π", "ⅇ": "ⅇ", "e": "ⅇ", "ⅈ": "ⅈ", "∞": "∞", "inf": "∞"}
_CALLS = {
    "ln": "ln", "loge": "ln", "sqrt": "√", "asin": "sin⁻¹", "acos": "cos⁻¹", "atan": "tan⁻¹",
    "ceil": "ceiling", "len": "dim", "length": "dim", "re": "real", "im": "imag", "arg": "angle",
    "randint": "randInt", "randominteger": "randInt", "rand": "rand", "getkey": "getKey",
    "int": "iPart", "float": "approx", "str": "string", "comb": "nCr",
}  # fmt: skip
_OPS = {"+": "+", "-": "-", "*": "*", "÷": "/", "/": "/", "^": "^", "and": "and", "or": "or"}
_LISTS, _TEXTS = "augment", "&"
_WORD = re.compile(r"[^\W\d]\w*")
_RANDOM = frozenset({"rand", "randint", "randominteger"})


def _calls_in(node: object) -> Iterator[tree.Call]:
    if isinstance(node, tree.Call):
        yield node
    if isinstance(node, tuple | list):
        for each in node:
            yield from _calls_in(each)
    elif is_dataclass(node):
        for each in fields(node):
            yield from _calls_in(getattr(node, each.name))


def to_basic(  # noqa: PLR0913 (a page, and the calculator's language)
    name: str,
    program: tree.Program,
    *,
    dialect: Dialect,
    is_command: Callable[[str], bool],
    kind: type[Writer] | None = None,
    notes: list[str] | None = None,
) -> str:
    """The page's text, `name` being the program's where its lines are not in a function. `kind`
    writes the calculator's own language, TI-Basic if not given; `notes` is given what is not
    quite the same."""
    basic = kind or Writer
    if basic.DEFINES and any(not isinstance(stmt, tree.Define) for stmt in program.body):
        program = replace(program, body=[_one_line(stmt) for stmt in program.body])
    body = [stmt for stmt in program.body if not isinstance(stmt, tree.Define)]
    defined = [stmt for stmt in program.body if isinstance(stmt, tree.Define)]
    if len(defined) > 1 or (defined and body):
        names = ", ".join(stmt.name for stmt in defined)
        also = " and lines outside them" if body else ""
        raise CodeMistake(
            defined[-1].line,
            f"a {basic.LANGUAGE} page holds one function or program: this has {names}{also}",
        )
    if len(body) == 1 and isinstance(body[0], tree.FuncAssign):
        only = body[0]
        writer = basic(is_command, only.params, [tree.Return(only.body, only.line)], dialect)
        head = ast.Call(writer.checked(only.name), tuple(map(ast.Name, only.params)))
        return f"Define {head}={writer.expr(only.body)}"
    params: tuple[str, ...] = ()
    inside: list[tree.Stmt] = list(body)
    if defined:
        (function,) = defined
        name, inside = function.name, function.body
        for param in function.params:
            if param.sig is not None or param.default is not None:
                raise CodeMistake(function.line, f"the argument {param.name} is not a plain name")
        params = tuple(param.name for param in function.params)
    writer = basic(is_command, params, inside, dialect)
    found = comments.pseudocode_comments(program.lines, DEFAULT.comments)
    words: list[tuple[int, str | None]] = [each for each in found if each[1] is not None]
    writer.before, texts, trailing = comments.anchor(words, comments.statement_lines(program.body))
    writer.remarks = texts
    kinds = {
        type(stmt)
        for stmt in walk(inside)
        if isinstance(stmt, tree.Return | tree.Print | tree.Input)
    }
    acts = bool(kinds & {tree.Print, tree.Input})
    if defined and tree.Return in kinds and acts and basic.FUNC != basic.PRGM:
        raise CodeMistake(
            defined[0].line,
            f"a {basic.LANGUAGE} function cannot show or ask for a value: only a program can",
        )
    word = basic.FUNC if defined and not acts else basic.PRGM
    head = ast.Call(writer.checked(name), tuple(ast.Name(p) for p in params))
    first = (
        [f"{basic.REMARK}{texts[n]}" for n in writer.before.pop(defined[0].line, ())]
        if defined
        else []
    )
    writer.block(inside)
    local = writer.given if defined else []  # in code, they were the function's own
    lines = [
        *writer.head(str(head), word), *first,
        *([f"Local {','.join(local)}"] if local else []),
        *writer.lines, *(f"{basic.REMARK}{texts[n]}" for n in trailing), f"End{word}",
    ]  # fmt: skip
    if notes is not None:
        notes += dict.fromkeys(writer.notes)
    return "\n".join(lines)


def _one_line(stmt: tree.Stmt) -> tree.Stmt:
    """A function that only returns a value, as `g(x) ← value`."""
    match stmt:
        case tree.Define(name=name, params=params, body=[tree.Return(value=value)], line=line) if (
            value is not None and not any(p.sig or p.default for p in params)
        ):
            return tree.FuncAssign(name, tuple(p.name for p in params), value, line)
    return stmt


def walk(node: object) -> Iterator[object]:
    yield node
    if isinstance(node, list | tuple):
        for each in node:
            yield from walk(each)
    elif is_dataclass(node) and not isinstance(node, type):
        for each in fields(node):
            yield from walk(getattr(node, each.name))


def _names(node: object) -> list[str]:
    """The names a part of the tree is written with, those in the calculator's text too."""
    match node:
        case tree.Call(name="cas", args=(tree.Str(value=text),)):
            return _WORD.findall(text)
        case tree.Name(name=name) | tree.Call(name=name):
            return [name]
    return []


def plain(node: tree.Expr) -> tree.Expr:
    while isinstance(node, tree.Paren):
        node = node.inner
    return node


class Writer:
    """TI-Basic's; what another calculator has otherwise is here to be replaced."""

    LANGUAGE = "TI-Basic"
    REMARK = "©"
    FUNC, PRGM = "Func", "Prgm"  # the bodies of a function and a program
    LONGEST = 16  # letters in a name
    escapes = False  # a string can have a quote mark, as `\"`
    DEFINES = False  # a program can define a function of one line
    END_IF, END_WHILE, END_FOR = "EndIf", "EndWhile", "EndFor"
    BREAK, CONTINUE = "Exit", "Cycle"
    calls: Mapping[str, str] = _CALLS

    def __init__(
        self,
        is_command: Callable[[str], bool],
        params: Sequence[str],
        body: Sequence[tree.Stmt],
        dialect: Dialect,
    ) -> None:
        self.is_command, self.dialect = is_command, dialect
        self.lines: list[str] = []
        self.notes: list[str] = []
        self.before: dict[int, list[int]] = {}
        self.remarks: list[str | None] = []
        self.line = 0
        self.kinds: dict[str, str] = {}  # names known to hold a list or text
        self.given: list[str] = []  # names given a value, the arguments left out
        self.spelled: dict[str, str] = {}
        self.functions: set[str] = set()
        for name in params:
            self.checked(name)
        for stmt in walk(body):
            name, value = "", None
            match stmt:
                case tree.Assign(target=tree.Name(name=name), value=value):
                    pass
                case tree.Input(target=tree.Name(name=name), read=read):
                    if read == "text":
                        self.kinds[name] = _TEXTS
                case tree.For(var=name) | tree.ForEach(var=name):
                    pass
                case tree.FuncAssign(name=name):
                    self.functions.add(name)
                case tree.Append(target=tree.Name(name=grown)):
                    self.kinds[grown] = _LISTS
            if name:
                self.line = getattr(stmt, "line", 0)
                self.checked(name)
                if name not in params and name not in self.given:
                    self.given.append(name)
            if value is not None and name and (kind := self.kind(value)):
                self.kinds[name] = kind
        self.bound = {*params, *self.given}
        self.read = {self.key(name) for node in walk(body) for name in _names(node)}

    def fail(self, what: str) -> CodeMistake:
        return CodeMistake(self.line, what)

    @staticmethod
    def key(name: str) -> str:
        """What two spellings of one name share: TI-Basic does not tell capitals apart."""
        return name.casefold()

    def checked(self, name: str) -> str:
        """A name that the calculator can have."""
        if self.spelled.setdefault(self.key(name), name) != name:
            other = self.spelled[self.key(name)]
            said = f"{other} and {name} are one name in {self.LANGUAGE}: change one of them"
            raise self.fail(said)
        if self.is_command(name):
            raise self.fail(f"{name} is a command of the calculator's: use another name")
        if len(name) > self.LONGEST or "'" in name:
            most = f"use up to {self.LONGEST} letters"
            raise self.fail(f"{name} cannot be a name in {self.LANGUAGE}: {most}")
        return name

    def fresh(self, name: str) -> str:
        """A name for a counter that the program did not need one for."""
        taken = {*self.spelled, *self.read}
        while name in taken:
            name += "0" if name[-1].isdigit() else "1"
        self.spelled[name] = name
        self.given.append(name)
        self.bound.add(name)
        return name

    def kind(self, node: tree.Expr) -> str:
        """`augment` for a list, `&` for text, empty when neither is known."""
        match plain(node):
            case tree.ListLit():
                return _LISTS
            case tree.Str():
                return _TEXTS
            case tree.Name(name=name):
                return self.kinds.get(name, "")
            case tree.Binary(op="+" | "*", left=left, right=right):
                return self.kind(left) or self.kind(right)
            case tree.Call(name="str"):
                return _TEXTS
        return ""

    # ---- the calculator's own way of writing each ---------------------------------------------

    def head(self, call: str, word: str) -> list[str]:
        """The first lines, for a function or program called as `call`."""
        return [f"Define {call}=", word]

    def store(self, target: ast.Expr, value: ast.Expr) -> None:
        self.add(ast.Assign(target, value))

    def define(self, head: ast.Call, body: ast.Expr) -> None:
        self.add(ast.Assign(head, body))

    def ask(self, place: ast.Name, prompt: str, *, text: bool) -> None:
        word = "RequestStr" if text else "Request"
        self.add(ast.Command(word, (ast.String(prompt.strip() or f"{place}?"), place)))

    def show(self, items: tuple[ast.Expr, ...]) -> None:
        self.add(ast.Command("Disp", items or (ast.String(""),)))

    def seed(self, value: ast.Expr) -> None:
        self.add(ast.Command("RandSeed", (value,)))

    def test(self, word: str, test: ast.Expr) -> None:
        """`word` is `If` or `ElseIf`."""
        self.add(f"{word} {test} Then")

    def for_loop(self, variable: str, ends: list[ast.Expr], body: list[tree.Stmt]) -> None:
        """`ends` are the first value, the last and, if it is not 1, the step."""
        self.inside(f"For {variable},{','.join(map(str, ends))}", body, self.END_FOR)

    def forever(self, body: list[tree.Stmt]) -> None:
        self.inside("Loop", body, "EndLoop")

    def until(self, body: list[tree.Stmt], cond: tree.Expr, line: int) -> None:
        self.add("Loop")
        self.block(body, cond)
        self.line = line or self.line
        self.lines += [f"If {self.expr(cond)} Then", "Exit", "EndIf", "EndLoop"]

    def joined(self, left: ast.Expr, right: ast.Expr) -> ast.Expr:
        """Two pieces of text as one."""
        return ast.Binary(_TEXTS, left, right)

    def own_call(self, name: str, args: tuple[ast.Expr, ...]) -> ast.Expr | None:
        """A function this calculator has otherwise, by its name in small letters."""
        return None

    # ---- statements -------------------------------------------------------------------------

    def add(self, step: object) -> None:
        self.lines.append(str(step))

    def block(self, body: list[tree.Stmt], until: tree.Expr | None = None) -> None:
        asked = ""
        for number, stmt in enumerate(body):
            self.line = stmt.line
            after = body[number + 1] if number + 1 < len(body) else None
            if (
                isinstance(stmt, tree.Print)
                and len(stmt.items) == 1
                and isinstance(stmt.items[0], tree.Str)
                and isinstance(after, tree.Input)
                and not after.prompt
                and after.line not in self.before
            ):  # words shown just before a value is asked for: what `Request` asks
                asked = stmt.items[0].value
                self.lines += (
                    f"{self.REMARK}{self.remarks[n]}" for n in self.before.pop(stmt.line, ())
                )
                continue
            if isinstance(stmt, tree.Input) and asked:
                stmt, asked = replace(stmt, prompt=asked), ""  # noqa: PLW2901
            self.lines += (
                f"{self.REMARK}{self.remarks[n]}" for n in self.before.pop(stmt.line, ())
            )
            self.statement(stmt, until)

    def inside(self, head: str, body: list[tree.Stmt], end: str) -> None:
        self.add(head)
        self.block(body)
        self.add(end)

    def statement(self, stmt: tree.Stmt, until: tree.Expr | None) -> None:  # noqa: PLR0912, PLR0915
        match stmt:
            case tree.Assign(target=target, value=value):
                self.store(self.expr(target), self.expr(value))
            case tree.FuncAssign(name=name, params=params, body=body):
                head = ast.Call(name, tuple(map(ast.Name, params)))
                self.define(head, self.expr(body))
            case tree.Input(target=target, prompt=prompt, read=read):
                place = self.expr(target)
                if not isinstance(place, ast.Name):
                    raise self.fail("a value asked for is stored in a variable first")
                self.ask(place, prompt, text=read == "text")
            case tree.Print(items=items):
                self.show(tuple(map(self.expr, items)))
            case tree.Append(value=value, target=target):
                if self.kind(value) == _LISTS:
                    raise self.fail(f"a list of lists that grows: {self.LANGUAGE} has none")
                place = self.expr(target)
                grown = ast.Call("augment", (place, ast.ListLit((self.expr(value),))))
                self.store(place, grown)
            case tree.ExprStmt(expr=expr):
                self.expression(expr)
            case tree.Return(value=value):
                if value is None:
                    raise self.fail("a return with no value")
                self.add(ast.Return(self.expr(value)))
            case tree.Break():
                self.add(self.BREAK)
            case tree.Continue():
                if until is not None:
                    raise self.fail("continue in a repeat … until, whose test it goes to")
                self.add(self.CONTINUE)
            case tree.If(branches=branches, orelse=orelse):
                for number, (test, body, line) in enumerate(branches):
                    self.line = line or self.line
                    self.test("ElseIf" if number else "If", self.expr(test))
                    self.block(body, until)
                if orelse:
                    self.add("Else")
                    self.block(orelse, until)
                self.add(self.END_IF)
            case tree.While(cond=cond, body=body):
                if isinstance(cond, tree.Name) and cond.name.casefold() == "true":
                    self.forever(body)
                else:
                    self.inside(f"While {self.expr(cond)}", body, self.END_WHILE)
            case tree.For(var=var, start=start, stop=stop, step=step, body=body):
                ends = [self.expr(each) for each in (start, stop, step) if each is not None]
                self.for_loop(var, ends, body)
            case tree.RepeatTimes(count=count, body=body):
                self.for_loop(self.fresh("i"), [ast.Number("1"), self.expr(count)], body)
            case tree.ForEach(var=var, iterable=iterable, body=body):
                items = self.expr(iterable)
                if not isinstance(items, ast.Name):
                    held = ast.Name(self.fresh("items"))
                    self.store(held, items)
                    items = held
                at = ast.Name(self.fresh("i"))
                self.for_loop(at.text, [ast.Number("1"), ast.Call("dim", (items,))], [])
                end = self.lines.pop()
                self.store(ast.Name(var), ast.Index(items, (at,)))
                self.block(body)
                self.add(end)
            case tree.RepeatUntil(body=body, cond=cond, until_line=line):
                self.until(body, cond, line)
            case tree.Define():
                raise self.fail("a function inside a function")

    def expression(self, expr: tree.Expr) -> None:
        match plain(expr):
            case tree.Call(name=name, args=(value,)) if name == "seed":
                self.seed(self.expr(value))
            case tree.Call(name="sort", args=(tree.Name() as items,)):
                self.add(ast.Command("SortA", (self.expr(items),)))
            case found:
                self.add(self.expr(found))

    # ---- expressions ------------------------------------------------------------------------

    def expr(self, node: tree.Expr) -> ast.Expr:  # noqa: PLR0911, PLR0912
        match node:
            case tree.Num(text=text):
                return ast.Number(text.replace("E", "ᴇ").removesuffix(".0") + "."
                                  if text.endswith(".0") else text.replace("E", "ᴇ"))  # fmt: skip
            case tree.Str(value=value):
                if "\n" in value or ('"' in value and not self.escapes):
                    quote = "" if self.escapes else "a quote mark or "
                    raise self.fail(f"text with {quote}a new line in it")
                return ast.String(value, self.escapes)
            case tree.Constant(name=name):
                return ast.Name(_CONSTANTS.get(name, name))
            case tree.Name(name=name):
                if name not in self.bound and name in _CONSTANTS:
                    return ast.Name(_CONSTANTS[name])
                return ast.Name(self.spelled.setdefault(self.key(name), name))
            case tree.Paren(inner=inner):
                return self.expr(inner)
            case tree.Unary(op=op, operand=operand):
                inside = self.expr(operand)
                if op in ("abs", "sqrt"):
                    return ast.Call("abs" if op == "abs" else "√", (inside,))
                return ast.Unary(op, inside)
            case tree.Binary(op=op, left=left, right=right):
                return self.binary(op, left, right)
            case tree.Compare(ops=ops) if {"in", "not in"} & set(ops):
                raise self.fail("in, as a test: look through the list with a for loop")
            case tree.Compare(first=first, ops=ops, rest=rest):
                others = tuple(zip(ops, map(self.expr, rest), strict=True))
                return ast.Compare(self.expr(first), others)
            case tree.Index(target=target, index=index):
                base, place = self.expr(target), self.expr(index)
                if isinstance(base, ast.Index):  # a row's item: `m[1,2]`
                    return ast.Index(base.base, (*base.subscripts, place))
                return ast.Index(base, (place,))
            case tree.ListLit(items=items):
                return self.list_of([plain(item) for item in items])
            case tree.Call(name=name, args=args):
                return self.call(name, args)

    def list_of(self, items: list[tree.Expr]) -> ast.Expr:
        rows = [item.items for item in items if isinstance(item, tree.ListLit)]
        if not rows:
            return ast.ListLit(tuple(map(self.expr, items)))
        if len(rows) != len(items) or len({len(row) for row in rows}) != 1 or not rows[0]:
            raise self.fail("a list of lists that is not a matrix")
        return ast.Matrix(tuple(tuple(map(self.expr, row)) for row in rows))

    def binary(self, op: str, left: tree.Expr, right: tree.Expr) -> ast.Expr:
        if op == "*" and (self.kind(left) or self.kind(right)):
            return self.repeated(left, right)
        sides = self.expr(left), self.expr(right)
        if op == "div":
            return ast.Call(self.calls.get("floor", "floor"), (ast.Binary("/", *sides),))
        if op == "mod":
            return ast.Call("mod", sides)
        kind = (self.kind(left) or self.kind(right)) if op == "+" else ""
        if kind == _LISTS:  # `+` joins two lists in code, and adds their items on the calculator
            return ast.Call("augment", sides)
        return self.joined(*sides) if kind == _TEXTS else ast.Binary(_OPS[op], *sides)

    def repeated(self, left: tree.Expr, right: tree.Expr) -> ast.Expr:
        """`[0] * n`: `*` works on each item of a list on the calculator."""
        held, times = (left, right) if self.kind(left) else (right, left)
        match plain(held):
            case tree.ListLit(items=(item,)) if self.kind(item) != _LISTS:
                if any(self.varies(call) for call in _calls_in(item)):  # `seq` works out each item
                    raise self.fail(
                        "a list of one call, repeated with *: work the call out first, in a "
                        "variable of its own"
                    )
                taken = {*self.spelled, *self.read}
                names = ("k", "j", *(f"k{number}" for number in range(1, len(taken) + 2)))
                at = next(name for name in names if name not in taken)
                ends = (ast.Name(at), ast.Number("1"), self.expr(times))
                return ast.Call("seq", (self.expr(item), *ends))
        raise self.fail("a list or text repeated with *: only a list of one item can be")

    def varies(self, call: tree.Call) -> bool:
        """Whether a call may give another value the next time, or do something."""
        name = call.name.casefold()
        return call.name in self.bound or name not in BUILTINS or name in _RANDOM

    def as_number(self, value: ast.Expr) -> ast.Expr:
        """Text as the number it says."""
        return ast.Call("expr", (value,))

    def call(self, name: str, args: tuple[tree.Expr, ...]) -> ast.Expr:  # noqa: PLR0911, PLR0912
        if name == "cas" and len(args) == 1 and isinstance(args[0], tree.Str):
            return self.quoted(args[0].value)
        given = tuple(map(self.expr, args))
        if name in self.bound and name not in self.functions:
            if len(given) == 1 and self.kinds.get(name) is None:
                return ast.Binary("*", ast.Name(name), given[0])  # `a(b+1)`
            raise self.fail(
                f"{name} is given to this function as a function: {self.LANGUAGE} cannot"
            )
        key = name.casefold()
        if (own := self.own_call(key, given)) is not None:
            return own
        if key in ("int", "float") and len(args) == 1 and self.kind(args[0]) == _TEXTS:
            return self.as_number(given[0])
        match key, given:
            case "log10", (value,):
                return ast.Call("log", (value, ast.Number("10")))
            case "exp", (value,):
                return ast.Binary("^", ast.Name("ⅇ"), value)
            case "round", (value,):
                return ast.Call("round", (value, ast.Number("0")))
            case "complex", (real, imaginary):
                return ast.Binary("+", real, ast.Binary("*", imaginary, ast.Name("ⅈ")))
            case "min" | "max", (first, second, *more) if more:
                found = ast.Call(key, (first, second))
                for each in more:
                    found = ast.Call(key, (found, each))
                return found
            case "factorial", (value,):
                return ast.Postfix("!", value)
            case (
                "seed" | "radians" | "degrees" | "input"
                | "sorted" | "sort" | "insert" | "remove" | "pop" | "uniform" | "choice"
            ), _:  # fmt: skip
                raise self.fail(f"{name} has no equal in {self.LANGUAGE} here")
        return ast.Call(self.calls.get(key, name), given)

    def quoted(self, text: str) -> ast.Expr:
        try:
            statements = self.dialect.parse(text).statements
        except TISyntaxError:
            raise self.fail(f"{text} cannot be read") from None
        if len(statements) != 1 or isinstance(
            statements[0], ast.Assign | ast.Store | ast.Define | ast.Command
        ):
            raise self.fail(f"{text} is not a calculation")
        return statements[0]
