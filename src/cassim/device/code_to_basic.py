"""Pseudocode written as a TI-Basic function or program (SDD-19 part 6, FR-RUN-011). Python goes
through pseudocode. A TI-Basic page holds one function or program, so code with more is refused.
"""

from __future__ import annotations

import re
from dataclasses import fields, is_dataclass, replace
from typing import TYPE_CHECKING

from cassim.core import ast
from cassim.core.errors import TISyntaxError
from cassim.device.code_text import CodeMistake
from cassim.runtime.pseudocode import comments, tree
from cassim.runtime.pseudocode.syntax import DEFAULT

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from cassim.core.dialect import Dialect

_LONGEST = 16  # letters in a name
_CONSTANTS = {"π": "π", "pi": "π", "ⅇ": "ⅇ", "e": "ⅇ", "ⅈ": "ⅈ", "∞": "∞", "inf": "∞"}
_CALLS = {
    "ln": "ln", "loge": "ln", "sqrt": "√", "asin": "sin⁻¹", "acos": "cos⁻¹", "atan": "tan⁻¹",
    "ceil": "ceiling", "len": "dim", "length": "dim", "re": "real", "im": "imag", "arg": "angle",
    "randint": "randInt", "randominteger": "randInt", "rand": "rand", "getkey": "getKey",
}  # fmt: skip
_OPS = {"+": "+", "-": "-", "*": "*", "÷": "/", "/": "/", "^": "^", "and": "and", "or": "or"}
_LISTS, _TEXTS = "augment", "&"
_WORD = re.compile(r"[^\W\d]\w*")


def to_basic(
    name: str, program: tree.Program, dialect: Dialect, is_command: Callable[[str], bool]
) -> str:
    """The page's text, `name` being the program's where its lines are not in a function."""
    body = [stmt for stmt in program.body if not isinstance(stmt, tree.Define)]
    defined = [stmt for stmt in program.body if isinstance(stmt, tree.Define)]
    if len(defined) > 1 or (defined and body):
        names = ", ".join(stmt.name for stmt in defined)
        also = " and lines outside them" if body else ""
        raise CodeMistake(
            defined[-1].line,
            f"a TI-Basic page holds one function or program: this has {names}{also}",
        )
    if len(body) == 1 and isinstance(body[0], tree.FuncAssign):
        only = body[0]
        writer = _Writer(is_command, only.params, [tree.Return(only.body, only.line)], dialect)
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
    writer = _Writer(is_command, params, inside, dialect)
    found = comments.pseudocode_comments(program.lines, DEFAULT.comments)
    words: list[tuple[int, str | None]] = [each for each in found if each[1] is not None]
    writer.before, texts, trailing = comments.anchor(words, comments.statement_lines(program.body))
    writer.remarks = texts
    kinds = {
        type(stmt)
        for stmt in _walk(inside)
        if isinstance(stmt, tree.Return | tree.Print | tree.Input)
    }
    acts = bool(kinds & {tree.Print, tree.Input})
    if defined and tree.Return in kinds and acts:
        raise CodeMistake(
            defined[0].line,
            "a TI-Basic function cannot show or ask for a value: only a program can",
        )
    kind = "Func" if defined and not acts else "Prgm"
    head = ast.Call(writer.checked(name), tuple(ast.Name(p) for p in params))
    first = (
        [f"{REMARK}{texts[n]}" for n in writer.before.pop(defined[0].line, ())] if defined else []
    )
    writer.block(inside)
    local = writer.given if defined else []  # in code, they were the function's own
    lines = [
        f"Define {head}=", kind, *first, *([f"Local {','.join(local)}"] if local else []),
        *writer.lines, *(f"{REMARK}{texts[n]}" for n in trailing), f"End{kind}",
    ]  # fmt: skip
    return "\n".join(lines)


REMARK = "©"


def _walk(node: object) -> Iterator[object]:
    yield node
    if isinstance(node, list | tuple):
        for each in node:
            yield from _walk(each)
    elif is_dataclass(node) and not isinstance(node, type):
        for each in fields(node):
            yield from _walk(getattr(node, each.name))


def _names(node: object) -> list[str]:
    """The names a part of the tree is written with, those in the calculator's text too."""
    match node:
        case tree.Call(name="cas", args=(tree.Str(value=text),)):
            return _WORD.findall(text)
        case tree.Name(name=name) | tree.Call(name=name):
            return [name]
    return []


def _plain(node: tree.Expr) -> tree.Expr:
    while isinstance(node, tree.Paren):
        node = node.inner
    return node


class _Writer:
    def __init__(
        self,
        is_command: Callable[[str], bool],
        params: Sequence[str],
        body: Sequence[tree.Stmt],
        dialect: Dialect,
    ) -> None:
        self.is_command, self.dialect = is_command, dialect
        self.lines: list[str] = []
        self.before: dict[int, list[int]] = {}
        self.remarks: list[str | None] = []
        self.line = 0
        self.kinds: dict[str, str] = {}  # names known to hold a list or text
        self.given: list[str] = []  # names given a value, the arguments left out
        self.spelled: dict[str, str] = {}
        self.functions: set[str] = set()
        for name in params:
            self.checked(name)
        for stmt in _walk(body):
            name, value = "", None
            match stmt:
                case tree.Assign(target=tree.Name(name=name), value=value):
                    pass
                case tree.Input(target=tree.Name(name=name)):
                    pass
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
        self.read = {name.casefold() for node in _walk(body) for name in _names(node)}

    def fail(self, what: str) -> CodeMistake:
        return CodeMistake(self.line, what)

    def checked(self, name: str) -> str:
        """A name that TI-Basic can have: capitals are not told apart there."""
        if self.spelled.setdefault(name.casefold(), name) != name:
            other = self.spelled[name.casefold()]
            raise self.fail(f"{other} and {name} are one name in TI-Basic: change one of them")
        if self.is_command(name):
            raise self.fail(f"{name} is a command of the calculator's: use another name")
        if len(name) > _LONGEST or "'" in name:
            raise self.fail(f"{name} cannot be a name in TI-Basic: use up to 16 letters")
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
        match _plain(node):
            case tree.ListLit():
                return _LISTS
            case tree.Str():
                return _TEXTS
            case tree.Name(name=name):
                return self.kinds.get(name, "")
            case tree.Binary(op="+", left=left, right=right):
                return self.kind(left) or self.kind(right)
        return ""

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
                self.lines += (f"{REMARK}{self.remarks[n]}" for n in self.before.pop(stmt.line, ()))
                continue
            if isinstance(stmt, tree.Input) and asked:
                stmt, asked = replace(stmt, prompt=asked), ""  # noqa: PLW2901
            self.lines += (f"{REMARK}{self.remarks[n]}" for n in self.before.pop(stmt.line, ()))
            self.statement(stmt, until)

    def inside(self, head: str, body: list[tree.Stmt], end: str) -> None:
        self.add(head)
        self.block(body)
        self.add(end)

    def statement(self, stmt: tree.Stmt, until: tree.Expr | None) -> None:  # noqa: PLR0912, PLR0915
        match stmt:
            case tree.Assign(target=target, value=value):
                self.add(ast.Assign(self.expr(target), self.expr(value)))
            case tree.FuncAssign(name=name, params=params, body=body):
                head = ast.Call(name, tuple(map(ast.Name, params)))
                self.add(ast.Assign(head, self.expr(body)))
            case tree.Input(target=target, prompt=prompt):
                place = self.expr(target)
                if not isinstance(place, ast.Name):
                    raise self.fail("a value asked for is stored in a variable first")
                asked = ast.String(prompt.strip() or f"{place}?")
                self.add(ast.Command("Request", (asked, place)))
            case tree.Print(items=items):
                shown = tuple(map(self.expr, items)) or (ast.String(""),)
                self.add(ast.Command("Disp", shown))
            case tree.Append(value=value, target=target):
                if self.kind(value) == _LISTS:
                    raise self.fail("a list of lists that grows: TI-Basic has none")
                place = self.expr(target)
                grown = ast.Call("augment", (place, ast.ListLit((self.expr(value),))))
                self.add(ast.Assign(place, grown))
            case tree.ExprStmt(expr=expr):
                self.expression(expr)
            case tree.Return(value=value):
                if value is None:
                    raise self.fail("a return with no value")
                self.add(ast.Return(self.expr(value)))
            case tree.Break():
                self.add("Exit")
            case tree.Continue():
                if until is not None:
                    raise self.fail("continue in a repeat … until, whose test it goes to")
                self.add("Cycle")
            case tree.If(branches=branches, orelse=orelse):
                for number, (test, body, line) in enumerate(branches):
                    self.line = line or self.line
                    self.add(f"{'ElseIf' if number else 'If'} {self.expr(test)} Then")
                    self.block(body, until)
                if orelse:
                    self.add("Else")
                    self.block(orelse, until)
                self.add("EndIf")
            case tree.While(cond=cond, body=body):
                if isinstance(cond, tree.Name) and cond.name.casefold() == "true":
                    self.inside("Loop", body, "EndLoop")
                else:
                    self.inside(f"While {self.expr(cond)}", body, "EndWhile")
            case tree.For(var=var, start=start, stop=stop, step=step, body=body):
                ends = [self.expr(each) for each in (start, stop, step) if each is not None]
                self.inside(f"For {var},{','.join(map(str, ends))}", body, "EndFor")
            case tree.RepeatTimes(count=count, body=body):
                self.inside(f"For {self.fresh('i')},1,{self.expr(count)}", body, "EndFor")
            case tree.ForEach(var=var, iterable=iterable, body=body):
                items = self.expr(iterable)
                if not isinstance(items, ast.Name):
                    held = ast.Name(self.fresh("items"))
                    self.add(ast.Assign(held, items))
                    items = held
                at = ast.Name(self.fresh("i"))
                self.add(f"For {at},1,dim({items})")
                self.add(ast.Assign(ast.Name(var), ast.Index(items, (at,))))
                self.block(body)
                self.add("EndFor")
            case tree.RepeatUntil(body=body, cond=cond, until_line=line):
                self.add("Loop")
                self.block(body, cond)
                self.line = line or self.line
                self.lines += [f"If {self.expr(cond)} Then", "Exit", "EndIf", "EndLoop"]
            case tree.Define():
                raise self.fail("a function inside a function")

    def expression(self, expr: tree.Expr) -> None:
        match _plain(expr):
            case tree.Call(name=name, args=(value,)) if name == "seed":
                self.add(ast.Command("RandSeed", (self.expr(value),)))
            case found:
                self.add(self.expr(found))

    # ---- expressions ------------------------------------------------------------------------

    def expr(self, node: tree.Expr) -> ast.Expr:  # noqa: PLR0911, PLR0912
        match node:
            case tree.Num(text=text):
                return ast.Number(text.replace("E", "ᴇ").removesuffix(".0") + "."
                                  if text.endswith(".0") else text.replace("E", "ᴇ"))  # fmt: skip
            case tree.Str(value=value):
                if '"' in value or "\n" in value:
                    raise self.fail("text with a quote mark or a new line in it")
                return ast.String(value)
            case tree.Constant(name=name):
                return ast.Name(_CONSTANTS.get(name, name))
            case tree.Name(name=name):
                if name not in self.bound and name in _CONSTANTS:
                    return ast.Name(_CONSTANTS[name])
                return ast.Name(self.spelled.setdefault(name.casefold(), name))
            case tree.Paren(inner=inner):
                return self.expr(inner)
            case tree.Unary(op=op, operand=operand):
                inside = self.expr(operand)
                if op in ("abs", "sqrt"):
                    return ast.Call("abs" if op == "abs" else "√", (inside,))
                return ast.Unary(op, inside)
            case tree.Binary(op=op, left=left, right=right):
                return self.binary(op, left, right)
            case tree.Compare(first=first, ops=ops, rest=rest):
                others = tuple(zip(ops, map(self.expr, rest), strict=True))
                return ast.Compare(self.expr(first), others)
            case tree.Index(target=target, index=index):
                base, place = self.expr(target), self.expr(index)
                if isinstance(base, ast.Index):  # a row's item: `m[1,2]`
                    return ast.Index(base.base, (*base.subscripts, place))
                return ast.Index(base, (place,))
            case tree.ListLit(items=items):
                return self.list_of([_plain(item) for item in items])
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
        sides = self.expr(left), self.expr(right)
        if op == "div":
            return ast.Call("floor", (ast.Binary("/", *sides),))
        if op == "mod":
            return ast.Call("mod", sides)
        kind = (self.kind(left) or self.kind(right)) if op == "+" else ""
        if kind == _LISTS:  # `+` joins two lists in code, and adds their items on the calculator
            return ast.Call("augment", sides)
        return ast.Binary(_TEXTS if kind == _TEXTS else _OPS[op], *sides)

    def call(self, name: str, args: tuple[tree.Expr, ...]) -> ast.Expr:  # noqa: PLR0911
        if name == "cas" and len(args) == 1 and isinstance(args[0], tree.Str):
            return self.quoted(args[0].value)
        given = tuple(map(self.expr, args))
        if name in self.bound and name not in self.functions:
            if len(given) == 1 and self.kinds.get(name) is None:
                return ast.Binary("*", ast.Name(name), given[0])  # `a(b+1)`
            raise self.fail(f"{name} is given to this function as a function: TI-Basic cannot")
        key = name.casefold()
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
            case "seed" | "radians" | "degrees" | "input", _:
                raise self.fail(f"{name} has no equal in TI-Basic here")
        return ast.Call(_CALLS.get(key, name), given)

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
