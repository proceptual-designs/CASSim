"""Algebra: expand, factor, partial fractions and common denominators."""

from collections.abc import Callable

from cassim.core import angles, ast, errors
from cassim.core.catalog.registry import Host, eager, lazy
from cassim.core.compat import sympy_adapter as cas
from cassim.core.errors import TIError
from cassim.core.settings import Calc, variable_key
from cassim.core.valueops import map_value, raw_of
from cassim.core.values import Expr, ListValue, Raw, Shown, Value


def _rewrite(function: Callable[[Raw], Raw]) -> Callable[[Host, list[Value]], Value]:
    """An optional second argument names the variable; the rewrites here do not need it."""

    def run(host: Host, args: list[Value]) -> Value:
        return map_value(lambda value: Expr(function(raw_of(value))), args[0])

    return run


@eager("expand", 1, 2, cas=True)
def expand(host: Host, args: list[Value]) -> Value:
    """`expand(expr[, var])`: with a variable, a quotient is also divided out in it; without
    one, each term is, with the domain warning (emulator run 7, R7-A4)."""
    if len(args) > 1:
        variable = raw_of(args[1])
        return map_value(lambda value: Expr(cas.expand(raw_of(value), variable)), args[0])

    def each(value: Value) -> Value:
        expanded, divided = cas.expand_each(raw_of(value))
        if divided:
            host.warn(errors.DOMAIN_WIDER)
        return Expr(expanded)

    return map_value(each, args[0])


def _product_text(powers: cas.PrimePowers, point: str = "") -> tuple[str, str]:
    """Prime powers as a product, in linear text and in LaTeX: `2^3*3^2*5`, or with a `point`
    `(2.)^3*(3.)^2*5.`."""

    def base(p: int, e: int) -> str:
        return f"({p}{point})" if point and e > 1 else f"{p}{point}"

    text = "*".join(f"{base(p, e)}^{e}" if e > 1 else base(p, e) for p, e in powers)
    latex = r" \cdot ".join(f"{base(p, e)}^{{{e}}}" if e > 1 else base(p, e) for p, e in powers)
    return text, latex


def _factored_number(raw: Raw) -> Shown | None:
    """A rational number factored into primes, kept unevaluated for display only (Reference
    Guide, factor(rationalNumber)): `2^3·3^2·5`, `-2^2·3`, `2^2·3/(5·7)`. None if there is
    nothing to factor."""
    found = cas.prime_factors(raw)
    if found is None:
        return None
    sign, top, bottom = found

    def written(point: str) -> tuple[str, str]:
        text, latex = _product_text(top, point) if top else (f"1{point}", f"1{point}")
        if bottom:
            under, under_latex = _product_text(bottom, point)
            text = f"{text}/({under})" if len(bottom) > 1 else f"{text}/{under}"
            latex = rf"\frac{{{latex}}}{{{under_latex}}}"
        return (f"-{text}", f"-{latex}") if sign < 0 else (text, latex)

    # a fraction's approximate form was not seen on the device: it stays a decimal
    return Shown(Expr(raw), *written(""), decimal=None if bottom else written("."))


@eager("factor", 1, 2)
def factor(host: Host, args: list[Value]) -> Value:
    """`factor(expr[, var])`. An exact rational number is factored into primes, written as
    decimals in Approximate mode: `(2.)^3·(3.)^2·5.` (emulator run 13, AP45)."""

    def each(value: Value) -> Value:
        raw = raw_of(value)
        approximate = host.settings.calc is Calc.APPROXIMATE
        shown = _factored_number(cas.as_whole(raw) if approximate else raw)
        if shown is not None and not approximate:
            return shown
        if shown is not None and shown.decimal is not None:
            return Shown(value, *shown.decimal)
        return Expr(cas.factor(raw))  # a fraction in Approximate mode too: a decimal

    return map_value(each, args[0])


eager("comDenom", 1, 2)(_rewrite(cas.common_denominator))
eager("cFactor", 1, 2, cas=True)(_rewrite(cas.factor_over_gaussian_integers))


@eager("tExpand", 1, cas=True)
def t_expand(host: Host, args: list[Value]) -> Value:
    """`tExpand`: `sin(x+30)` in Degree mode has cos(30) and sin(30) in it."""
    unit = host.settings.angle
    return map_value(
        lambda value: Expr(angles.in_typed_unit(raw_of(value), unit, cas.expand_trig)), args[0]
    )


@eager("tCollect", 1, cas=True)
def t_collect(host: Host, args: list[Value]) -> Value:
    """`tCollect`; using sin²+cos²=1 gives the domain warning (emulator runs 7 and 8)."""

    def collect(value: Value) -> Value:
        def joined(raw: Raw) -> Raw:
            collected, pythagorean = cas.collect_trig_with_note(raw)
            if pythagorean:
                host.warn(errors.DOMAIN_WIDER)
            return collected

        return Expr(angles.in_typed_unit(raw_of(value), host.settings.angle, joined))

    return map_value(collect, args[0])


def _square_variables(nodes: tuple[ast.Expr, ...]) -> list[ast.Expr]:
    variables: list[ast.Expr] = []
    for node in nodes:
        items = node.items if isinstance(node, ast.ListLit) else (node,)
        for item in items:
            if isinstance(item, ast.Name) or (
                isinstance(item, ast.Binary)
                and item.op in {"^", ".^"}
                and isinstance(item.left, ast.Name)
            ):
                variables.append(item)
            else:
                raise TIError(errors.SYNTAX)
    if not variables:
        raise TIError(errors.SYNTAX)
    return variables


def _square_variable_name(node: ast.Expr) -> str:
    if isinstance(node, ast.Name):
        return node.text
    if isinstance(node, ast.Binary) and isinstance(node.left, ast.Name):
        return node.left.text
    raise TIError(errors.SYNTAX)


@lazy("completeSquare", 2, None, cas=True)
def complete_square(host: Host, nodes: tuple[ast.Expr, ...]) -> Value:
    variable_nodes = _square_variables(nodes[1:])
    names = [variable_key(host.settings, _square_variable_name(node)) for node in variable_nodes]
    bindings: dict[str, Value] = {name: Expr(cas.symbol(name)) for name in names}
    with host.bound(bindings):
        expression = raw_of(host.expr(nodes[0]))
        variables = [raw_of(host.expr(node)) for node in variable_nodes]
    result = cas.complete_square(expression, variables)
    if result is None:
        raise TIError(errors.DATA_TYPE)
    return Expr(result)


def _proper_fraction(host: Host, value: Value) -> Value:
    raw = raw_of(value)
    if not raw.is_Rational or raw.is_Integer:
        return Expr(cas.partial_fractions(raw))
    # A rational number is shown as a whole part and a proper fraction: 7/3 is 2+1/3.
    whole, rest = cas.proper_fraction_text(raw)
    fraction = host.text(Expr(abs(rest)))
    sign = "-" if raw < 0 else "+"
    if whole == 0:
        return Expr(raw)
    return Shown(Expr(raw), f"{host.text(Expr(whole))}{sign}{fraction}")


@eager("propFrac", 1, 2)
def prop_frac(host: Host, args: list[Value]) -> Value:
    return map_value(lambda value: _proper_fraction(host, value), args[0])


# ---- Fraction tools and Polynomial tools (Menu ▸ Algebra) -------------------------------------


def _fraction_part(host: Host, value: Value, part: int) -> Value:
    """getNum's or getDenom's part of one value; a variable in the denominator gives the
    domain warning (emulator run 12, AN1)."""
    raw = raw_of(value)
    if cas.denominator_has_variables(raw):
        host.warn(errors.DOMAIN_WIDER)
    return Expr(cas.numerator_denominator(raw)[part])


@eager("getNum", 1)
def get_numerator(host: Host, args: list[Value]) -> Value:
    """The numerator over a reduced common denominator."""
    return map_value(lambda v: _fraction_part(host, v, 0), args[0])


@eager("getDenom", 1)
def get_denominator(host: Host, args: list[Value]) -> Value:
    """The denominator over a reduced common denominator, factored (`x·(x+1)`)."""
    return map_value(lambda v: _fraction_part(host, v, 1), args[0])


def _variable(args: list[Value], index: int) -> Raw | None:
    return raw_of(args[index]) if len(args) > index else None


def _divided(args: list[Value], part: int) -> Value:
    found = cas.polynomial_division(raw_of(args[0]), raw_of(args[1]), _variable(args, 2))
    if found is None:
        raise TIError(errors.ARGUMENT)  # [TBC: the device's message]
    return Expr(found[part])


@eager("polyQuotient", 2, 3)
def poly_quotient(host: Host, args: list[Value]) -> Value:
    return _divided(args, 0)


@eager("polyRemainder", 2, 3)
def poly_remainder(host: Host, args: list[Value]) -> Value:
    return _divided(args, 1)


@eager("polyGcd", 2)
def poly_gcd(host: Host, args: list[Value]) -> Value:
    found = cas.polynomial_gcd(raw_of(args[0]), raw_of(args[1]))
    if found is None:
        raise TIError(errors.ARGUMENT)
    return Expr(found)


@eager("polyCoeffs", 1, 2)
def poly_coeffs(host: Host, args: list[Value]) -> Value:
    found = cas.polynomial_coefficients(raw_of(args[0]), _variable(args, 1))
    if found is None:
        raise TIError(errors.ARGUMENT)
    return ListValue(tuple(Expr(item) for item in found))


@eager("polyDegree", 1, 2)
def poly_degree(host: Host, args: list[Value]) -> Value:
    found = cas.polynomial_degree(raw_of(args[0]), _variable(args, 1))
    if found is None:
        raise TIError(errors.ARGUMENT)
    return Expr(found)
