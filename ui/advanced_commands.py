"""Parse advanced notebook graph commands into reproducible plot specifications."""

from __future__ import annotations

import re

import numpy as np

from commands import _arguments, _expression, _plot_bound, _range, command_name
from plot import PlotSpec, PlotStyle, _CONSTANTS, _expression_tree, _value


ADVANCED_GRAPH_COMMANDS = {
    "ParametricPlot": ("parametric2d", 2, 1),
    "ParametricPlot3D": ("parametric3d", 3, 1),
    "DensityPlot": ("density", 1, 2),
    "ContourPlot": ("contour", 1, 2),
}
BASIC_GRAPH_COMMANDS = {"Plot": ("plot2d", 1, 1), "Plot3D": ("plot3d", 1, 2)}
GRAPH_COMMANDS = {**BASIC_GRAPH_COMMANDS, **ADVANCED_GRAPH_COMMANDS}

_STYLE_OPTIONS = {
    "ColorMap": ("colormap", "string"),
    "LineColor": ("line_color", "string"),
    "LineStyle": ("line_style", "string"),
    "LineWidth": ("line_width", "decimal"),
    "Axes": ("axes", "boolean"),
    "Grid": ("grid", "boolean"),
    "ColorBar": ("colorbar", "boolean"),
    "Levels": ("levels", "integer"),
}
_COMMON_OPTIONS = {"Axes", "Grid"}
_CURVE_OPTIONS = _COMMON_OPTIONS | {"LineColor", "LineStyle", "LineWidth"}
_FIELD_OPTIONS = _COMMON_OPTIONS | {"ColorMap", "ColorBar"}
_OPTIONS_BY_KIND = {
    "plot2d": _CURVE_OPTIONS,
    "plot3d": _FIELD_OPTIONS,
    "parametric2d": _CURVE_OPTIONS,
    "parametric3d": _CURVE_OPTIONS,
    "density": _FIELD_OPTIONS,
    "contour": _FIELD_OPTIONS | {"LineStyle", "LineWidth", "Levels"},
}
_OPTION = re.compile(r"([A-Za-z]+)\s*->\s*(.+)", re.DOTALL)
_QUOTED = re.compile(r'"([A-Za-z]+)"')
_DECIMAL = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")
_INTEGER = re.compile(r"[0-9]+")


def _option_value(name: str, value: str, kind: str):
    value = value.strip()
    if kind == "string":
        match = _QUOTED.fullmatch(value)
        if match is not None:
            return match[1]
    elif kind == "boolean":
        if value in ("True", "False"):
            return value == "True"
    elif kind == "decimal":
        if len(value) <= 16 and _DECIMAL.fullmatch(value):
            return float(value)
    elif kind == "integer":
        if len(value) <= 3 and _INTEGER.fullmatch(value):
            return int(value)
    raise ValueError(f"{name} 옵션의 값 형식을 확인하세요.")


def _plot_style(fields: list[str], plot_kind: str) -> PlotStyle:
    options = {}
    for field in fields:
        match = _OPTION.fullmatch(field)
        if match is None or match[1] not in _STYLE_OPTIONS:
            raise ValueError("지원하는 그래프 옵션을 이름->값 형식으로 입력하세요.")
        name, value = match.groups()
        if name not in _OPTIONS_BY_KIND[plot_kind]:
            raise ValueError(f"이 그래프에 사용할 수 없는 옵션입니다 ({name}).")
        attribute, kind = _STYLE_OPTIONS[name]
        if attribute in options:
            raise ValueError(f"그래프 옵션이 중복되었습니다 ({name}).")
        options[attribute] = _option_value(name, value, kind)
    return PlotStyle(**options)


def parse_advanced_command(source: str) -> PlotSpec | None:
    """Return a graph spec for advanced commands and basic plots with options.

    ValueError denotes a recognized but invalid command. The notebook may retain
    the original input and use sample_plot_spec() on the returned specification.
    Basic plots without options return None for legacy parse_command callers.
    """
    command = command_name(source)
    if command not in GRAPH_COMMANDS:
        return None
    if len(source) > 8192:
        raise ValueError("그래프 명령이 너무 깁니다.")
    kind, expression_count, range_count = GRAPH_COMMANDS[command]
    fields = _arguments(source[source.index("["):].rstrip())
    required = 1 + range_count
    if command in BASIC_GRAPH_COMMANDS and len(fields) <= required:
        return None
    if len(fields) < required:
        raise ValueError(f"{command} 명령의 수식과 범위를 확인하세요.")

    if expression_count > 1:
        if not fields[0].startswith("{"):
            raise ValueError("매개변수 곡선의 좌표 수식을 중괄호로 묶으세요.")
        expressions = _arguments(fields[0])
        if len(expressions) != expression_count:
            raise ValueError(f"매개변수 곡선에는 좌표 수식 {expression_count}개가 필요합니다.")
    else:
        expressions = [fields[0]]

    ranges = []
    for field in fields[1:required]:
        name, low, high = _range(field)
        ranges.append((name, _plot_bound(low), _plot_bound(high)))
    normalized = tuple(" ".join(_expression(expression).split()) for expression in expressions)
    spec = PlotSpec(kind, normalized, tuple(ranges), _plot_style(fields[required:], kind))

    # Use the sampler's own allowlist to validate syntax, calls and declared axes.
    # Scalar probe values need not be in the domain; sampling performs domain checks.
    variables = dict(_CONSTANTS)
    variables.update({name: 1.0 for name, _, _ in spec.ranges})
    with np.errstate(all="ignore"):
        for expression in spec.expressions:
            _value(_expression_tree(expression), variables, [])
    return spec
