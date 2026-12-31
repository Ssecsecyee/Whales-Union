"""Parse advanced notebook graph commands into reproducible plot specifications."""

from __future__ import annotations

import re

import numpy as np

from commands import _arguments, _expression, _plot_bound, _range, command_name
from plot import (LEGEND_VALUES, LINE_COLORS, MAX_CURVES, MAX_GROUP_PLOTS, PlotSpec, PlotStyle,
                  _CONSTANTS, _expression_tree, _value)


ADVANCED_GRAPH_COMMANDS = {
    "ParametricPlot": ("parametric2d", 2, 1),
    "ParametricPlot3D": ("parametric3d", 3, 1),
    "DensityPlot": ("density", 1, 2),
    "ContourPlot": ("contour", 1, 2),
}
BASIC_GRAPH_COMMANDS = {"Plot": ("plot2d", 1, 1), "Plot3D": ("plot3d", 1, 2)}
GRAPH_COMMANDS = {**BASIC_GRAPH_COMMANDS, **ADVANCED_GRAPH_COMMANDS}
GRAPH_LAYOUT_COMMANDS = {"GraphicsRow", "Show"}

_STYLE_OPTIONS = {
    "ColorMap": ("colormap", "string"),
    "LineColor": ("line_color", "string"),
    "LineStyle": ("line_style", "string"),
    "LineWidth": ("line_width", "decimal"),
    "PlotStyle": ("line_color", "directive"),
    "Axes": ("axes", "boolean"),
    "Grid": ("grid", "boolean"),
    "ColorBar": ("colorbar", "boolean"),
    "Levels": ("levels", "integer"),
    "PlotLegends": ("legends", "legend"),
}
_COMMON_OPTIONS = {"Axes", "Grid"}
_CURVE_OPTIONS = _COMMON_OPTIONS | {"LineColor", "LineStyle", "LineWidth", "PlotStyle"}
_FIELD_OPTIONS = _COMMON_OPTIONS | {"ColorMap", "ColorBar"}
_OPTIONS_BY_KIND = {
    "plot2d": _CURVE_OPTIONS | {"PlotLegends"},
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
PLOT_COLORS = {color.capitalize(): color for color in LINE_COLORS}
_DIRECTIVE = re.compile(r"Directive\s*(\[.*\])", re.DOTALL)
_THICKNESS = re.compile(r"AbsoluteThickness\s*\[\s*([^\[\]]+)\s*\]")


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
    elif kind == "legend" and value in LEGEND_VALUES:
        return value
    raise ValueError(f"{name} 옵션의 값 형식을 확인하세요.")


def _curve_style(value: str) -> dict:
    """Translate only named colors and literal point widths into native style fields."""
    value = value.strip()
    if value in PLOT_COLORS:
        return {"line_color": PLOT_COLORS[value]}
    directive = _DIRECTIVE.fullmatch(value)
    if directive:
        parts = _arguments(directive[1])
        if len(parts) == 2:
            color, width = parts
            thickness = _THICKNESS.fullmatch(width)
            if color in PLOT_COLORS and thickness:
                return {"line_color": PLOT_COLORS[color],
                        "line_width": _option_value("AbsoluteThickness", thickness[1], "decimal")}
    raise ValueError("PlotStyle에는 지원 색상 또는 Directive[Blue,AbsoluteThickness[3]] 형식을 입력하세요.")


def _plot_style(fields: list[str], plot_kind: str, *, multiple_curves: bool) -> PlotStyle:
    options = {}
    for field in fields:
        match = _OPTION.fullmatch(field)
        if match is None or match[1] not in _STYLE_OPTIONS:
            raise ValueError("지원하는 그래프 옵션을 이름->값 형식으로 입력하세요.")
        name, value = match.groups()
        if name not in _OPTIONS_BY_KIND[plot_kind]:
            raise ValueError(f"이 그래프에 사용할 수 없는 옵션입니다 ({name}).")
        attribute, kind = _STYLE_OPTIONS[name]
        updates = (_curve_style(value) if kind == "directive" else
                   {attribute: _option_value(name, value, kind)})
        if options.keys() & updates.keys():
            raise ValueError(f"그래프 옵션이 중복되었습니다 ({name}).")
        options.update(updates)
        if name == "PlotStyle" and multiple_curves:
            # A single Wolfram PlotStyle directive applies to every curve.
            options["uniform_color"] = True
    return PlotStyle(**options)


def _spatial_layers(command: str, argument: str) -> list[list[str]] | None:
    """Keep each spatial surface or coordinate triple together before expansion."""
    if command not in ("Plot3D", "ParametricPlot3D") or not argument.startswith("{"):
        return None
    parts = _arguments(argument)
    if command == "Plot3D":
        layers = [[part] for part in parts]
    elif any(part.startswith("{") for part in parts):
        if not all(part.startswith("{") for part in parts):
            raise ValueError("3D 그래프에는 세 좌표로 구성된 곡선 목록을 입력하세요.")
        layers = [_arguments(part) for part in parts]
        if any(len(layer) != 3 for layer in layers):
            raise ValueError("각 3D 곡선에는 좌표 수식 3개가 필요합니다.")
    else:
        return None
    if len(layers) > MAX_GROUP_PLOTS:
        raise ValueError(f"3D 그래프에는 1~{MAX_GROUP_PLOTS}개의 곡선 또는 곡면을 입력하세요.")
    return layers


def parse_advanced_command(source: str, *, expand=None) -> PlotSpec | None:
    """Return a graph spec for advanced commands, multi-curve plots or basic options.

    ValueError denotes a recognized but invalid command. The notebook may retain
    the original input and use sample_plot_spec() on the returned specification.
    Basic scalar plots without options return None for legacy parse_command callers.
    """
    command = command_name(source)
    if command not in GRAPH_COMMANDS:
        return None
    if len(source) > 8192:
        raise ValueError("그래프 명령이 너무 깁니다.")
    kind, expression_count, range_count = GRAPH_COMMANDS[command]
    fields = _arguments(source[source.index("["):].rstrip())
    required = 1 + range_count
    curve_list = command == "Plot" and fields[0].startswith("{")
    spatial = _spatial_layers(command, fields[0])
    if command in BASIC_GRAPH_COMMANDS and len(fields) <= required and not curve_list and not spatial:
        return None
    if len(fields) < required:
        raise ValueError(f"{command} 명령의 수식과 범위를 확인하세요.")

    if spatial:
        expressions = [expression for layer in spatial for expression in layer]
    elif curve_list:
        expressions = _arguments(fields[0])
        if not 1 <= len(expressions) <= MAX_CURVES:
            raise ValueError(f"2D 그래프에는 1~{MAX_CURVES}개의 수식을 입력하세요.")
    elif expression_count > 1:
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
    if expand is not None:
        expressions = [expand(expression) for expression in expressions]
        if sum(map(len, expressions)) + sum(map(len, fields[1:])) > 8192:
            raise ValueError("그래프 명령이 너무 깁니다.")
    normalized = tuple(" ".join(_expression(expression).split()) for expression in expressions)
    multi = (curve_list or spatial is not None) and len(expressions) > expression_count
    style = _plot_style(fields[required:], kind, multiple_curves=multi)
    spec = PlotSpec(kind, normalized, tuple(ranges), style)

    # Use the sampler's own allowlist to validate syntax, calls and declared axes.
    # Scalar probe values need not be in the domain; sampling performs domain checks.
    variables = dict(_CONSTANTS)
    variables.update({name: 1.0 for name, _, _ in spec.ranges})
    with np.errstate(all="ignore"):
        for expression in spec.expressions:
            _value(_expression_tree(expression), variables, [])
    return spec


def _layer_count(source: str) -> int:
    command = command_name(source)
    argument = _arguments(source[source.index("["):])[0]
    layers = _spatial_layers(command, argument)
    return len(layers) if layers else 1


def parse_graph_group(source: str) -> tuple[str, ...] | None:
    """Extract 2–6 graph commands from a list or GraphicsRow without evaluation.

    Individual sources remain intact for the notebook session to resolve names
    and ranges before parsing/sampling. Other scalar inputs return None.
    """
    source = source.strip()
    wrapper = command_name(source) == "GraphicsRow"
    if not wrapper and not source.startswith("{"):
        return None
    if len(source) > 8192 * MAX_GROUP_PLOTS:
        raise ValueError("그래프 묶음 명령이 너무 깁니다.")
    if wrapper:
        fields = _arguments(source[source.index("["):])
        if len(fields) != 1 or not fields[0].startswith("{"):
            raise ValueError("GraphicsRow에는 그래프 목록을 입력하세요.")
        source = fields[0]
    plots = _arguments(source)
    if not 2 <= len(plots) <= MAX_GROUP_PLOTS:
        raise ValueError(f"그래프 묶음에는 2~{MAX_GROUP_PLOTS}개의 그래프가 필요합니다.")
    layers = 0
    for plot in plots:
        name = command_name(plot)
        if name not in GRAPH_COMMANDS and name != "Show":
            raise ValueError("그래프 묶음에는 지원하는 그래프 명령만 입력하세요.")
        sources = parse_graph_overlay(plot)[0] if name == "Show" else (plot,)
        layers += sum(_layer_count(item) for item in sources)
    if layers > MAX_GROUP_PLOTS:
        raise ValueError(f"그래프 묶음에는 2~{MAX_GROUP_PLOTS}개의 그래프가 필요합니다.")
    return tuple(plots)


def parse_graph_overlay(source: str) -> tuple[tuple[str, ...], bool] | None:
    """Read Show graph arguments and the optional literal PlotRange->All."""
    if command_name(source) != "Show":
        return None
    if len(source) > 8192 * MAX_GROUP_PLOTS:
        raise ValueError("그래프 묶음 명령이 너무 깁니다.")
    fields = _arguments(source[source.index("["):].rstrip())
    show_all = bool(re.fullmatch(r"PlotRange\s*->\s*All", fields[-1]))
    if show_all:
        fields.pop()
    if len(fields) == 1 and fields[0].startswith("{"):
        fields = _arguments(fields[0])
    if not 1 <= len(fields) <= MAX_GROUP_PLOTS or any(command_name(graph) not in GRAPH_COMMANDS for graph in fields):
        raise ValueError("Show에는 그래프 명령 1~6개와 선택 옵션 PlotRange->All을 입력하세요.")
    if sum(_layer_count(item) for item in fields) > MAX_GROUP_PLOTS:
        raise ValueError(f"Show에는 최대 {MAX_GROUP_PLOTS}개 그래프를 합성할 수 있습니다.")
    return tuple(fields), show_all
