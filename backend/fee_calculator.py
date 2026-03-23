"""
Fee Calculator — safe expression evaluator for marketplace fee formulas.
No raw eval(). Supports: price * rate, (price * rate) + flat, and constants.
"""
import re
import ast
import operator
from typing import Union

# Allowed operators for safe evaluation
SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def _safe_eval_node(node: ast.AST, variables: dict[str, float]) -> float:
    """Recursively evaluate an AST node with only safe operations."""
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body, variables)
    elif isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError(f"Unsupported constant type: {type(node.value)}")
    elif isinstance(node, ast.Name):
        if node.id in variables:
            return variables[node.id]
        raise ValueError(f"Unknown variable: {node.id}")
    elif isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in SAFE_OPS:
            raise ValueError(f"Unsupported operator: {op_type.__name__}")
        left = _safe_eval_node(node.left, variables)
        right = _safe_eval_node(node.right, variables)
        return SAFE_OPS[op_type](left, right)
    elif isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in SAFE_OPS:
            raise ValueError(f"Unsupported unary operator: {op_type.__name__}")
        operand = _safe_eval_node(node.operand, variables)
        return SAFE_OPS[op_type](operand)
    else:
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")


def calculate_fee(formula: str, price: float) -> float:
    """
    Calculate marketplace fee using a safe expression evaluator.

    Supported formulas:
      - "(price * 0.15) + 1.80"
      - "price * 0.157"
      - "0"  (no fee)

    Args:
        formula: Fee formula string from config
        price: The item price (revenue)

    Returns:
        Calculated fee amount
    """
    if not formula or formula.strip() == "0":
        return 0.0

    try:
        tree = ast.parse(formula.strip(), mode="eval")
        return _safe_eval_node(tree, {"price": price})
    except Exception as e:
        raise ValueError(f"Failed to evaluate fee formula '{formula}': {e}")


def calculate_profit(
    revenue: float,
    fee: float,
    cost: float,
    shipping: float,
) -> dict[str, float]:
    """
    Calculate profit and margin for a single SKU on a single channel.

    Returns dict with: profit, margin_pct, revenue, fee, cost, shipping
    """
    profit = revenue - fee - cost - shipping
    margin_pct = (profit / revenue * 100) if revenue > 0 else 0.0
    return {
        "revenue": round(revenue, 2),
        "fee": round(fee, 2),
        "cost": round(cost, 2),
        "shipping": round(shipping, 2),
        "profit": round(profit, 2),
        "margin_pct": round(margin_pct, 2),
    }


def calculate_break_even_price(
    cost: float,
    shipping: float,
    fee_formula: str,
    iterations: int = 20,
) -> float:
    """
    Find the minimum price to break even for a given cost + shipping + fee formula.
    Uses iterative approach since fee depends on price.
    """
    # Start with cost + shipping as minimum
    price = cost + shipping
    for _ in range(iterations):
        fee = calculate_fee(fee_formula, price)
        required = cost + shipping + fee
        if abs(price - required) < 0.01:
            break
        price = required
    return round(price, 2)
