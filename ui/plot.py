"""Bounded numerical sampling for real 2D and 3D notebook plots."""

from __future__ import annotations

import ast
import math
import re
from dataclasses import asdict, dataclass, field, replace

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
_AXIS = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_CONSTANTS = {"pi": np.pi, "E": np.e, "e": np.e}
_SPEC_FIELDS = {
    "plot2d": (1, 1), "plot3d": (1, 2),
    "parametric2d": (2, 1), "parametric3d": (3, 1),
    "density": (1, 2), "contour": (1, 2),
}
LINE_COLORS = {
    "blue": "#3478bf", "orange": "#e68a32", "green": "#29966c",
    "red": "#d34f55", "purple": "#9467bd", "gray": "#808b96",
}
COLOR_MAPS = ("viridis", "plasma", "inferno", "magma", "cividis", "coolwarm", "turbo")
LINE_STYLES = ("solid", "dashed", "dotted", "dashdot")
LEGEND_VALUES = ("None", "Automatic")
MAX_CURVES = 8
MAX_GROUP_PLOTS = 6


@dataclass(frozen=True)
class PlotStyle:
    """Finite, JSON-compatible view settings shared with the notebook adapter."""

    colormap: str = "viridis"
    line_color: str = "blue"
    line_style: str = "solid"
    line_width: float = 1.5
    axes: bool = True
    grid: bool = True
    colorbar: bool = False
    levels: int = 12
    legends: str = "None"
    uniform_color: bool = False

    def __post_init__(self):
        if self.colormap not in COLOR_MAPS:
            raise ValueError("지원하지 않는 색맵입니다.")
        if not isinstance(self.line_color, str) or self.line_color not in LINE_COLORS:
            raise ValueError("지원하지 않는 선 색상입니다.")
        if self.line_style not in LINE_STYLES:
            raise ValueError("지원하지 않는 선 모양입니다.")
        if type(self.line_width) not in (float, int) or not 0.5 <= self.line_width <= 4:
            raise ValueError("선 두께는 0.5에서 4 사이여야 합니다.")
        if any(type(value) is not bool for value in (self.axes, self.grid, self.colorbar)):
            raise ValueError("축·격자·색상표 설정은 참 또는 거짓이어야 합니다.")
        if type(self.levels) is not int or not 3 <= self.levels <= 64:
            raise ValueError("등고선 수는 3에서 64 사이의 정수여야 합니다.")
        if self.legends not in LEGEND_VALUES:
            raise ValueError("범례 설정은 None 또는 Automatic이어야 합니다.")
        if type(self.uniform_color) is not bool:
            raise ValueError("그래프 스타일이 올바르지 않습니다.")


@dataclass(frozen=True)
class PlotSpec:
    """Reproducible source, ranges and style. Sample arrays are intentionally transient."""

    kind: str
    expressions: tuple[str, ...]
    ranges: tuple[tuple[str, str, str], ...]
    style: PlotStyle = field(default_factory=PlotStyle)

    def __post_init__(self):
        if not isinstance(self.kind, str) or self.kind not in _SPEC_FIELDS:
            raise ValueError("지원하지 않는 그래프 종류입니다.")
        expression_count, range_count = _SPEC_FIELDS[self.kind]
        if not isinstance(self.expressions, tuple):
            raise ValueError("그래프 수식 개수를 확인하세요.")
        valid_counts = (expression_count,)
        if self.kind == "plot2d":
            valid_counts = range(1, MAX_CURVES + 1)
        elif self.kind in ("plot3d", "parametric3d"):
            valid_counts = range(expression_count, expression_count * MAX_GROUP_PLOTS + 1, expression_count)
        if len(self.expressions) not in valid_counts:
            raise ValueError("그래프 수식 개수를 확인하세요.")
        if not isinstance(self.ranges, tuple) or len(self.ranges) != range_count:
            raise ValueError("그래프 범위 개수를 확인하세요.")
        if not isinstance(self.style, PlotStyle):
            raise ValueError("그래프 스타일이 올바르지 않습니다.")
        for expression in self.expressions:
            if not isinstance(expression, str):
                raise ValueError("그래프 수식은 문자열이어야 합니다.")
        names = set()
        for interval in self.ranges:
            if (not isinstance(interval, tuple) or len(interval) != 3
                    or not all(isinstance(value, str) for value in interval)):
                raise ValueError("그래프 범위는 변수·시작값·끝값 문자열이어야 합니다.")
            name, lower, upper = interval
            if (not _AXIS.fullmatch(name) or name in _CONSTANTS
                    or name in _FUNCTIONS or name in names):
                raise ValueError("그래프 범위의 변수는 서로 다른 영문 식별자여야 합니다.")
            names.add(name)
            _bounds(lower, upper, name)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind, "expressions": list(self.expressions),
            "ranges": [list(interval) for interval in self.ranges],
            "style": asdict(self.style),
        }

    @classmethod
    def from_dict(cls, data: dict) -> PlotSpec:
        try:
            if not isinstance(data["expressions"], list) or not isinstance(data["ranges"], list):
                raise ValueError("그래프 수식과 범위는 배열이어야 합니다.")
            if not all(isinstance(interval, list) for interval in data["ranges"]):
                raise ValueError("그래프 범위는 배열이어야 합니다.")
            return cls(data["kind"], tuple(data["expressions"]),
                       tuple(tuple(interval) for interval in data["ranges"]),
                       PlotStyle(**data.get("style", {})))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("저장된 그래프 설정이 올바르지 않습니다.") from exc


@dataclass(eq=False)
class PlotData:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray | None = None
    kind: str | None = None
    style: PlotStyle = field(default_factory=PlotStyle)
    axis_names: tuple[str, str, str] = ("x", "y", "z")
    curves: tuple[np.ndarray, ...] = ()
    curve_labels: tuple[str, ...] = ()
    layers: tuple[PlotData, ...] = ()
    show_all: bool = False
    primary_layer_count: int = 1
    faces: tuple[tuple[int, ...], ...] = ()

    @property
    def plot_kind(self) -> str:
        return self.kind or ("plot2d" if self.z is None else "plot3d")

    @property
    def spatial(self) -> bool:
        return self.plot_kind in ("plot3d", "parametric3d", "mesh3d")

    def same_rendered_data(self, other: object) -> bool:
        if not isinstance(other, PlotData):
            return False
        if (self.plot_kind != other.plot_kind or self.style != other.style
                or self.axis_names != other.axis_names or self.curve_labels != other.curve_labels
                or len(self.curves) != len(other.curves)
                or (self.z is None) != (other.z is None)
                or self.show_all != other.show_all or len(self.layers) != len(other.layers)
                or self.primary_layer_count != other.primary_layer_count or self.faces != other.faces):
            return False
        arrays = (self.x, self.y, *self.curves)
        previous = (other.x, other.y, *other.curves)
        if self.z is not None:
            arrays += (self.z,)
            previous += (other.z,)
        return (all(np.array_equal(current, old, equal_nan=True)
                    for current, old in zip(arrays, previous))
                and all(current.same_rendered_data(old) for current, old in zip(self.layers, other.layers)))


@dataclass(eq=False)
class PlotGroup:
    """A bounded row of independently sampled graphs from one notebook input."""

    plots: tuple[PlotData, ...]
    layout: str = "row"

    def __post_init__(self):
        if (not isinstance(self.plots, tuple) or not 2 <= len(self.plots) <= MAX_GROUP_PLOTS
                or not all(isinstance(plot, PlotData) for plot in self.plots)):
            raise ValueError(f"그래프 묶음에는 2~{MAX_GROUP_PLOTS}개의 그래프가 필요합니다.")
        if self.layout != "row":
            raise ValueError("지원하지 않는 그래프 배치입니다.")

    def same_rendered_data(self, other: object) -> bool:
        return (isinstance(other, PlotGroup) and self.layout == other.layout
                and len(self.plots) == len(other.plots)
                and all(current.same_rendered_data(old)
                        for current, old in zip(self.plots, other.plots)))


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
        try:
            value = float(node.value)
        except OverflowError as exc:
            raise ValueError("그래프 숫자가 너무 큽니다.") from exc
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


def _sample(source: str, coordinates: dict, shape: tuple[int, ...]) -> np.ndarray:
    tree = _expression_tree(source)
    with np.errstate(all="ignore"):
        barriers = []
        values = np.broadcast_to(_value(tree, coordinates, barriers), shape).astype(float, copy=True)
        _mask_poles(values, barriers)
    return values


def _require_connected(valid: np.ndarray):
    connected = valid[:-1] & valid[1:]
    if valid.ndim == 2:
        connected = connected[:, :-1] & connected[:, 1:]
    if not connected.any():
        raise ValueError("이 범위에서 그릴 수 있는 연속 표본이 없습니다.")


def sample_plot_spec(spec: PlotSpec) -> PlotData:
    """Sample real expressions over the same bounded line/mesh grids as legacy plots."""
    stride = _SPEC_FIELDS[spec.kind][0]
    if spec.kind in ("plot3d", "parametric3d") and len(spec.expressions) > stride:
        layers = []
        for index, start in enumerate(range(0, len(spec.expressions), stride)):
            style = spec.style
            if spec.kind == "parametric3d" and not style.uniform_color:
                colors = tuple(LINE_COLORS)
                style = replace(style, line_color=colors[(colors.index(style.line_color) + index) % len(colors)])
            elif spec.kind == "plot3d":
                style = replace(style, colormap=COLOR_MAPS[(COLOR_MAPS.index(style.colormap) + index) % len(COLOR_MAPS)])
            part = replace(spec, expressions=spec.expressions[start:start + stride], style=style)
            layers.append(sample_plot_spec(part))
        return replace(layers[0], layers=tuple(layers[1:]), primary_layer_count=len(layers))

    grid = len(spec.ranges) == 2
    names = [name for name, _, _ in spec.ranges]
    axes = [np.linspace(*_bounds(lower, upper, name), 65 if grid else 1201)
            for name, lower, upper in spec.ranges]
    if grid:
        axes = list(np.meshgrid(*axes))
    coordinates = dict(_CONSTANTS)
    coordinates.update(zip(names, axes))
    sampled = [_sample(source, coordinates, axes[0].shape) for source in spec.expressions]

    if spec.kind == "plot2d" and len(sampled) > 1:
        # Independent curves keep their own domain gaps. A shared mask would
        # incorrectly erase curves whose real-valued domains do not overlap.
        connected = [np.isfinite(values[:-1]) & np.isfinite(values[1:]) for values in sampled]
        if not any(mask.any() for mask in connected):
            raise ValueError("이 범위에서 그릴 수 있는 연속 표본이 없습니다.")
        return PlotData(axes[0], sampled[0], kind=spec.kind, style=spec.style,
                        axis_names=(names[0], "y", "z"), curves=tuple(sampled),
                        curve_labels=spec.expressions if spec.style.legends == "Automatic" else ())

    valid = np.logical_and.reduce([np.isfinite(values) for values in sampled])
    _require_connected(valid)
    if spec.kind.startswith("parametric"):
        for values in sampled:
            values[~valid] = np.nan
        return PlotData(*sampled, kind=spec.kind, style=spec.style)
    if grid:
        return PlotData(*axes, sampled[0], kind=spec.kind, style=spec.style,
                        axis_names=(names[0], names[1], "z"))
    return PlotData(axes[0], sampled[0], kind=spec.kind, style=spec.style,
                    axis_names=(names[0], "y", "z"),
                    curve_labels=spec.expressions if spec.style.legends == "Automatic" else ())


def sample_plot(cell) -> PlotData:
    """Preserve the existing Cell-based scalar plot interface."""
    ranges = (("x", cell.lower, cell.upper),)
    if cell.kind == "plot3d":
        ranges += (("y", cell.y_lower, cell.y_upper),)
    kind = "plot3d" if cell.kind == "plot3d" else "plot2d"
    return sample_plot_spec(PlotSpec(kind, (cell.text,), ranges))
