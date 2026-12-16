"""Bounded arithmetic adapter for SymPy. No PDF-specific formulas."""

import ast

import sympy as sp

OPS = {
    ast.Add: sp.Add,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: sp.Mul,
    ast.Div: lambda a, b: a / b,
}
FUNCS = {"sqrt": sp.sqrt, "exp": sp.exp, "log": sp.log, "ln": sp.log}


def evaluate(text):
    # Only typed numeric atoms reach SymPy. Never evaluate model text as Python.
    if not isinstance(text, str) or not 0 < len(text) <= 256:
        raise ValueError("length")
    tree = ast.parse(text.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 90:
        raise ValueError("size")

    def convert(n, depth=0):
        if depth > 12:
            raise ValueError("depth")
        if (
            isinstance(n, ast.Constant)
            and type(n.value) in (int, float)
            and abs(n.value) <= 1000000
        ):
            return sp.Rational(str(n.value))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -convert(n.operand, depth + 1)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            if (
                not isinstance(n.right, ast.Constant)
                or type(n.right.value) is not int
                or not 0 <= n.right.value <= 12
                or any(isinstance(t, ast.Pow) for t in ast.walk(n.left))
            ):
                raise ValueError("exponent")
            return convert(n.left, depth + 1) ** n.right.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](
                convert(n.left, depth + 1), convert(n.right, depth + 1)
            )
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in {"min", "max"}
            and 2 <= len(n.args) <= 12
            and not n.keywords
        ):
            args = [convert(a, depth + 1) for a in n.args]
            if not all(a.is_Rational for a in args):
                raise ValueError("comparison")
            return (sp.Min if n.func.id == "min" else sp.Max)(*args)
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in FUNCS
            and len(n.args) == 1
            and not n.keywords
        ):
            arg = convert(n.args[0], depth + 1)
            if arg.is_real is not True or (n.func.id == "exp" and not abs(arg) <= 100):
                raise ValueError("domain")
            return FUNCS[n.func.id](arg)
        raise ValueError("unsupported expression")

    value = sp.simplify(convert(tree.body))
    if value.is_real is not True or value.is_finite is not True:
        raise ValueError("invalid result")
    return value
