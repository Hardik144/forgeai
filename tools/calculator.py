"""Safe AST-based mathematical calculator tool (no eval())."""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

from tools.base import BaseTool, ToolResult

_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS: dict[str, Any] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "ceil": math.ceil,
    "floor": math.floor,
}

_SAFE_CONSTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


class SafeExpressionError(ValueError):
    """Raised when an expression contains disallowed syntax or unsafe values."""


def safe_calculate(expression: str) -> float:
    """Safely evaluate an arithmetic expression via Python AST traversal."""
    if not isinstance(expression, str):
        raise SafeExpressionError("Expression must be a string.")
    expr = expression.strip()
    if not expr or len(expr) > 200:
        raise SafeExpressionError("Expression must be between 1 and 200 characters.")

    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise SafeExpressionError(f"Invalid mathematical syntax: {exc}") from exc

    result = _eval_node(tree.body)
    if not isinstance(result, (int, float)) or isinstance(result, bool) or math.isnan(result) or math.isinf(result):
        raise SafeExpressionError("Expression did not produce a finite real number.")
    return float(result)


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise SafeExpressionError(f"Unsupported constant type: {type(node.value).__name__}")

    if isinstance(node, ast.Name):
        if node.id in _SAFE_CONSTS:
            return _SAFE_CONSTS[node.id]
        raise SafeExpressionError(f"Identifier '{node.id}' is not permitted.")

    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise SafeExpressionError(f"Unsupported unary operator: {type(node.op).__name__}")
        return float(op_fn(_eval_node(node.operand)))

    if isinstance(node, ast.BinOp):
        op_fn = _BINARY_OPS.get(type(node.op))
        if op_fn is None:
            raise SafeExpressionError(f"Unsupported binary operator: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise SafeExpressionError("Division by zero is not permitted.")
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise SafeExpressionError("Exponent exceeds safe limit (|exp| <= 100).")
        return float(op_fn(left, right))

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
            raise SafeExpressionError("Only whitelisted math functions (abs, round, min, max, sqrt, ceil, floor) are allowed.")
        if node.keywords:
            raise SafeExpressionError("Keyword arguments are not permitted in calculator calls.")
        args = [_eval_node(arg) for arg in node.args]
        if isinstance(node.func, ast.Name) and node.func.id == "round" and len(args) == 2:
            return float(round(args[0], int(args[1])))
        return float(_SAFE_FUNCS[node.func.id](*args))

    raise SafeExpressionError(f"Disallowed expression construct: {type(node).__name__}")


class CalculatorTool(BaseTool):
    """Performs safe arithmetic and unit/cost calculations without eval()."""

    name = "calculator"
    description = "Safely evaluate arithmetic expressions (quantities, totals, percentages, lead-time sums)."
    parameters_schema = {"expression": "Arithmetic expression string, e.g. '4 * 1250 + 300'"}

    def run(self, expression: str = "", **_: Any) -> ToolResult:
        try:
            value = safe_calculate(expression)
            formatted = int(value) if value.is_integer() else round(value, 4)
            return ToolResult(
                tool_name=self.name,
                ok=True,
                data={"expression": expression, "result": formatted},
                summary=f"{expression} = {formatted}",
                source="calculator",
            )
        except (SafeExpressionError, ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error=str(exc),
                source="calculator",
            )
