"""Bounded numerical sampling for real 2D and 3D notebook plots."""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass

import numpy as np


_FUNCTIONS = {
    "sin": np.sin, "cos": np.cos, "tan": np.tan, "sqrt": np.sqrt,
    "exp": np.exp, "log": np.log, "ln": np.log, "abs": np.abs,
    "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan,
    "arcsin": np.arcsin, "arccos": np.arccos, "arctan": np.arctan,
}
_OPERATORS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply,
              ast.Div: np.divide, ast.Pow: np.power}
_EXPRESSION = re.compile(r"[0-9a-zA-Z.+*/^() \t-]+")
_BOUND = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


@dataclass(eq=False)
class PlotData:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray | None = None


def _bounds(lower: str, upper: str, axis: str) -> tuple[float, float]:
    if not all(_BOUND.fullmatch(value.strip()) for value in (lower, upper)):
        raise ValueError(f"{axis} 범위에는 숫자 두 개를 입력하세요.")
    start, stop = float(lower), float(upper)
    width = stop - start
    if not (math.isfinite(width) and width > 0 and max(abs(start), abs(stop)) <= 1e12):
        raise ValueError(f"{axis} 범위는 증가하는 유한한 값이어야 합니다 (최댓값 ±10¹²).")
    if width < 1e-12:
        raise ValueError(f"{axis} 범위의 폭은 10⁻¹² 이상이어야 합니다.")
    return start, stop


def _expression_tree(source: str) -> ast.expr:
    source = source.strip()
    if len(source) > 400 or not _EXPRESSION.fullmatch(source) or "**" in source:
        raise ValueError("수식을 입력하세요. 거듭제곱에는 ^를 사용합니다.")
    try:
        tree = ast.parse(source.replace("^", "**"), mode="eval")
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("그래프 수식의 문법을 확인하세요. 곱셈에는 *를 사용합니다.") from exc
    if sum(1 for _ in ast.walk(tree)) > 160:
        raise ValueError("그래프 수식이 너무 복잡합니다.")
    return tree.body


def _value(node: ast.expr, coordinates: dict, barriers: list, *, denominator=False):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = float(node.value)
        if math.isfinite(value):
            return value
    if isinstance(node, ast.Name) and node.id in coordinates:
        return coordinates[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _value(node.operand, coordinates, barriers, denominator=denominator)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        product_denominator = denominator and isinstance(node.op, ast.Mult)
        left = _value(node.left, coordinates, barriers, denominator=product_denominator)
        right = _value(node.right, coordinates, barriers,
                       denominator=product_denominator or isinstance(node.op, ast.Div))
        if product_denominator:
            barriers.extend((left, right))
        if isinstance(node.op, ast.Div):
            barriers.append(right)
        if isinstance(node.op, ast.Pow):
            # A squared denominator can contain a pole even without a sign change.
            pole = np.not_equal(right, 0) if denominator else np.less(right, 0)
            barriers.append(np.where(pole, left, 1.0))
        return _OPERATORS[type(node.op)](left, right)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCTIONS and len(node.args) == 1 and not node.keywords):
        argument = _value(node.args[0], coordinates, barriers)
        if node.func.id == "tan":
            barriers.append(np.cos(argument))
        return _FUNCTIONS[node.func.id](argument)
    raise ValueError("지원하지 않는 그래프 수식입니다. 변수와 함수 이름을 확인하세요.")


def _mask_poles(values: np.ndarray, barriers: list):
    invalid = ~np.isfinite(values) | (np.abs(values) > 1e100)
    for barrier in barriers:
        denominator = np.broadcast_to(barrier, values.shape)
        invalid |= denominator == 0
        for axis in range(values.ndim):
            view = np.moveaxis(denominator, axis, 0)
            crossing = np.signbit(view[:-1]) != np.signbit(view[1:])
            # Leave a gap at suspected poles instead of connecting opposite sides.
            marked = np.moveaxis(invalid, axis, 0)
            marked[:-1] |= crossing
            marked[1:] |= crossing
    values[invalid] = np.nan


def sample_plot(cell) -> PlotData:
    """Evaluate only the allowlisted AST nodes over a fixed-size floating-point grid."""
    tree = _expression_tree(cell.text)
    x_bounds = _bounds(cell.lower, cell.upper, "x")
    surface = cell.kind == "plot3d"
    x = np.linspace(*x_bounds, 65 if surface else 1201)
    coordinates = {"x": x, "pi": np.pi, "E": np.e, "e": np.e}
    if surface:
        y_bounds = _bounds(cell.y_lower, cell.y_upper, "y")
        x, y = np.meshgrid(x, np.linspace(*y_bounds, 65))
        coordinates.update(x=x, y=y)

    with np.errstate(all="ignore"):
        barriers = []
        values = np.broadcast_to(_value(tree, coordinates, barriers), x.shape).copy()
        _mask_poles(values, barriers)
        valid = np.isfinite(values)
        connected = valid[:-1] & valid[1:]
        if surface:
            connected = connected[:, :-1] & connected[:, 1:]
    if not connected.any():
        raise ValueError("이 범위에서 그릴 수 있는 연속 표본이 없습니다.")
    return PlotData(x, y, values) if surface else PlotData(x, values)
