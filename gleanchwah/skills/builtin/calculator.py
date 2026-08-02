"""calculator - Safe math expression evaluation"""

skill_meta = {
    "name": "calculator",
    "description": "Evaluate math expressions with safety restrictions",
    "category": "general",
    "version": "1.0.0",
}

import ast  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import operator  # noqa: E402

logger = logging.getLogger(__name__)

ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.BitXor: operator.xor,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
}
ALLOWED_NAMES = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "int": int,
    "float": float,
    "str": str,
    "len": len,
    "math": math,
    "pi": math.pi,
    "e": math.e,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "ceil": math.ceil,
    "floor": math.floor,
}


def _safe_eval(expr: str) -> str:
    tree = ast.parse(expr.strip(), mode="eval")
    for node in ast.walk(tree):
        # Reject attribute access entirely. This is what closed the
        # sandbox-escape RCE: `().__class__.__bases__[0].__subclasses__()`
        # walks attribute nodes to reach object.__subclasses__ and break out.
        if isinstance(node, ast.Attribute):
            raise ValueError(f"Attribute access '{getattr(node, 'attr', '')}' is not allowed")
        if isinstance(node, (ast.Name, ast.Attribute)):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name.startswith("__") or name.endswith("__"):
                raise ValueError(f"Dunder name '{name}' is not allowed")
        if isinstance(node, ast.Name):  # noqa: SIM102
            if node.id not in ALLOWED_NAMES and node.id not in ("True", "False", "None"):
                raise ValueError(f"Name '{node.id}' not allowed")
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id not in ALLOWED_NAMES:
                raise ValueError(f"Function '{func.id}' not allowed")
    code = compile(tree, "<calc>", "eval")
    result = eval(code, {"__builtins__": {}}, ALLOWED_NAMES)  # nosec B307 (AST-validated vs ALLOWED_NAMES + dunder blocklist)
    return str(result)


async def execute(args: dict, context: dict) -> str:
    # Accept both "expr" and "expression" for LLM compatibility
    expr = args.get("expr") or args.get("expression", "")
    if not expr:
        return "Error: 'expr' required (e.g., sqrt(144) + 2*pi)"
    try:
        result = _safe_eval(expr)
        return f"{expr} = {result}"
    except Exception as e:
        logger.debug("Calculation error for %r: %s", expr, e)
        return f"Calculation error: {e}"
