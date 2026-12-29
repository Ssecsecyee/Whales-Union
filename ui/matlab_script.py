"""Static interchange for ordinary, real-valued MATLAB scripts."""

import ast
import math
import re

from commands import _arguments, _range, normalize_expression
from notebook import Cell


LIMIT = 4 * 1024 * 1024
MAX_CELLS = 500
MAX_EXPRESSION = 8192
_NAME = r"[A-Za-z][A-Za-z0-9_]*"
_ASSIGNMENT = re.compile(rf"({_NAME})\s*=(?!=)\s*(.+)")
_GRAPH = re.compile(r"(fplot|fsurf)\(\s*@\(([^()]*)\)\s*(.+?)\s*,\s*\[([^\[\]]+)\]\s*\)")
_VARIABLE = re.compile(_NAME)
_CALLS = dict(zip(
    ("sin", "cos", "tan", "asin", "acos", "atan", "sqrt", "exp", "log", "abs"),
    ("Sin", "Cos", "Tan", "ArcSin", "ArcCos", "ArcTan", "Sqrt", "Exp", "Log", "Abs"),
))
_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}
_RESERVED = set(("break case catch classdef continue else elseif end for function global if "
                 "otherwise parfor persistent return spmd switch try while arguments import "
                 "true false pi i j inf nan eps ans nargin nargout").split())
_RESERVED |= _CALLS.keys() | {"fplot", "fsurf", "plot", "plot3", "surf"}
UNSUPPORTED = "MATLAB 스크립트 {line}줄의 문법을 지원하지 않습니다."
UNEXPORTABLE = "셀 {line}의 수식은 MATLAB 스크립트로 변환할 수 없습니다."
INVALID = "MATLAB 스크립트 형식 또는 크기를 지원하지 않습니다."


class UnsupportedMatlabSyntax(ValueError):
    def __init__(self, source: str, line: int):
        super().__init__(UNSUPPORTED.format(line=line))
        self.source = source
        self.line = line


def _variable(name):
    if not _VARIABLE.fullmatch(name) or name.lower() in _RESERVED or name == "E":
        raise ValueError("Unsupported identifier")
    return name


def _expression(source, *, matlab=False, vector=False):
    if not source or len(source) > MAX_EXPRESSION:
        raise ValueError("Unsupported expression")
    if matlab:
        # Permit MATLAB scalar/element-wise arithmetic only, with no strings,
        # matrix literals, indexing, statement separators or executed functions.
        if not re.fullmatch(r"[a-zA-Z0-9_.+\-*/^(), \t]+", source) or "**" in source or "//" in source:
            raise ValueError("Unsupported MATLAB expression")
        source = re.sub(r"\.([*/^])", r"\1", source)
    else:
        source = normalize_expression(source)
    tree = ast.parse(source.strip().replace("^", "**"), mode="eval")

    def render(node, level=0):
        if level > 32:
            raise ValueError("Expression nesting is too deep")
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            if type(node.value) is float and not math.isfinite(node.value):
                raise ValueError("Nonfinite literal")
            return str(node.value)
        if isinstance(node, ast.Name):
            if node.id == "pi":
                return "Pi" if matlab else "pi"
            if node.id == "E" and not matlab:
                return "exp(1)"
            return _variable(node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            sign = "+" if isinstance(node.op, ast.UAdd) else "-"
            return "(" + sign + render(node.operand, level + 1) + ")"
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            operator = _OPS[type(node.op)]
            if vector and operator in "*/^":
                operator = "." + operator
            return "(" + render(node.left, level + 1) + operator + render(node.right, level + 1) + ")"
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in _CALLS and len(node.args) == 1 and not node.keywords):
            operand = render(node.args[0], level + 1)
            name = node.func.id
            return f"{_CALLS[name]}[{operand}]" if matlab else f"{name}({operand})"
        raise ValueError("Unsupported MATLAB interchange expression")

    return render(tree.body)


def _import_statement(source):
    graph = _GRAPH.fullmatch(source)
    if graph:
        name, arguments, expression, ranges = graph.groups()
        variables = [_variable(value.strip()) for value in arguments.split(",")]
        limits = [value for value in re.split(r"\s*,\s*|\s+", ranges.strip()) if value]
        axes = 1 if name == "fplot" else 2
        if len(variables) != axes or len(set(variables)) != axes or len(limits) != axes * 2:
            raise ValueError("Unsupported graph arguments")
        bounds = [_expression(value, matlab=True) for value in limits]
        domain = ",".join("{" + ",".join((axis, bounds[2 * i], bounds[2 * i + 1])) + "}"
                          for i, axis in enumerate(variables))
        command = "Plot" if axes == 1 else "Plot3D"
        return f"{command}[{_expression(expression, matlab=True)},{domain}]"
    assignment = _ASSIGNMENT.fullmatch(source)
    if assignment:
        name, expression = assignment.groups()
        return f"{_variable(name)}={_expression(expression, matlab=True)}"
    return _expression(source, matlab=True)


def _export_statement(cell):
    source = cell.text.strip()
    if cell.kind == "plot2d":
        source = f"Plot[{source},{{x,{cell.lower},{cell.upper}}}]"
    elif cell.kind == "plot3d":
        source = f"Plot3D[{source},{{x,{cell.lower},{cell.upper}}},{{y,{cell.y_lower},{cell.y_upper}}}]"
    graph = re.match(r"(Plot|Plot3D)\s*(\[.*\])$", source, re.DOTALL)
    if graph:
        command, arguments = graph.groups()
        fields = _arguments(arguments)
        count = 2 if command == "Plot" else 3
        if len(fields) != count:
            raise ValueError("Unsupported Wolfram plot options or arguments")
        ranges = [_range(domain) for domain in fields[1:]]
        variables = ",".join(_variable(axis) for axis, _, _ in ranges)
        bounds = ",".join(_expression(value) for interval in ranges for value in interval[1:])
        name = "fplot" if command == "Plot" else "fsurf"
        return f"{name}(@({variables}) {_expression(fields[0], vector=True)}, [{bounds}])"
    assignment = _ASSIGNMENT.fullmatch(source)
    if assignment:
        name, expression = assignment.groups()
        return f"{_variable(name)} = {_expression(expression)}"
    return _expression(source)


def read_m(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(INVALID)
    try:
        source = data.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(INVALID) from exc
    cells = []
    for line, text in enumerate(source.splitlines(), 1):
        command, sep, comment = text.partition("%")
        command = command.strip().removesuffix(";").strip()
        if sep:
            if comment.startswith(("{", "}", "[", "]")):
                raise UnsupportedMatlabSyntax(source, line)
            cells.append(Cell(kind="text", text=comment.removeprefix(" ")))
        if command:
            try:
                cells.append(Cell(text=_import_statement(command)))
            except (ValueError, SyntaxError, RecursionError) as exc:
                raise UnsupportedMatlabSyntax(source, line) from exc
        if len(cells) > MAX_CELLS:
            raise ValueError(INVALID)
    if not cells:
        raise ValueError(INVALID)
    return cells, 0


def encode_m(cells):
    lines = []
    for index, cell in enumerate(cells, 1):
        if cell.kind == "text":
            lines.extend("% " + line for line in cell.text.splitlines() or [""])
        elif cell.text.strip():
            try:
                lines.append(_export_statement(cell) + ";")
            except (ValueError, SyntaxError, RecursionError) as exc:
                raise ValueError(UNEXPORTABLE.format(line=index)) from exc
    data = ("\n".join(lines) + "\n").encode("utf-8")
    if not lines or len(data) > LIMIT or len(lines) > MAX_CELLS:
        raise ValueError(INVALID)
    return data
