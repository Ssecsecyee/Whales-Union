"""Interchange a static subset of Wolfram Notebook expressions without evaluation."""

from dataclasses import dataclass, replace
from os import fstat
import re

from notebook import Cell
from saved_graphic import MAX_SAVED_GRAPHS, MAX_SAVED_LINES, MAX_SAVED_POINTS, SavedGraphic


MAX_BYTES = 4 * 1024 * 1024
MAX_DEPTH = 64
MAX_CELLS = 500
INVALID_NOTEBOOK = "Mathematica 노트북 형식이 올바르지 않거나 지원 범위를 벗어났습니다."
NO_CELLS = "가져올 수 있는 Mathematica 수식 또는 텍스트 셀이 없습니다."
_LEX = re.compile(r'\s+|\(\*|"(?:[^"\\]|\\[\s\S])*"|[\[\]{}(),]|[^\s"\[\]{}(),]+')
_COMMENT = re.compile(r"\(\*|\*\)")
_PAIRS = {"[": "]", "{": "}", "(": ")"}
_ESCAPE = re.compile(r'\\(?:\[([A-Za-z]+)\]|:([0-9a-fA-F]{4})|([^\n]))')
_NAMED = {
    "Pi": "Pi", "ExponentialE": "E", "InvisibleTimes": "*", "Times": "*",
    "Divide": "/", "Minus": "-", "Rule": "->", "Equal": "==",
    "IndentingNewLine": "\n", "NewLine": "\n", "InvisibleSpace": " ",
}
_INPUT_STYLES = {"Input", "Code"}
_TEXT_STYLES = {"Text", "Title", "Subtitle", "Subsubtitle", "Section", "Subsection",
                "Subsubsection", "Item", "Subitem"}
_GRAPHIC_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)`?(?:\*\^[+-]?[0-9]+)?")
_STATIC_STYLES = ("RGBColor", "GrayLevel", "Hue", "AbsoluteThickness", "Thickness", "Opacity", "Dashing")


class MathematicaSizeLimit(ValueError):
    def __init__(self, size: int, limit: int):
        super().__init__(INVALID_NOTEBOOK)
        self.size = size
        self.limit = limit


@dataclass(frozen=True)
class ImportReport:
    skipped_cells: int
    output_cells: int
    skipped_outputs: int


def _unquote(token, *, formula=False):
    def decode(match):
        name, point, simple = match.groups()
        if name:
            return _NAMED.get(name, match[0]) if formula else match[0]
        if point:
            codepoint = int(point, 16)
            return match[0] if 0xD800 <= codepoint <= 0xDFFF else chr(codepoint)
        return {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}.get(simple, match[0])

    return _ESCAPE.sub(decode, token[1:-1])


class _Syntax:
    """Tokenize delimiters, strings and nested comments. Other expressions stay opaque."""

    def __init__(self, source):
        self.tokens = []
        self.closers = {}
        stack = []
        offset = 0
        while offset < len(source):
            match = _LEX.match(source, offset)
            if match is None:
                raise ValueError(INVALID_NOTEBOOK)
            token = match[0]
            offset = match.end()
            if token == "(*":
                depth = 1
                while depth:
                    comment = _COMMENT.search(source, offset)
                    if comment is None:
                        raise ValueError(INVALID_NOTEBOOK)
                    offset = comment.end()
                    depth += 1 if comment[0] == "(*" else -1
                continue
            if token.isspace():
                continue
            index = len(self.tokens)
            if token in _PAIRS:
                stack.append((token, index))
                if len(stack) > MAX_DEPTH:
                    raise ValueError(INVALID_NOTEBOOK)
            elif token in _PAIRS.values():
                if not stack or _PAIRS[stack[-1][0]] != token:
                    raise ValueError(INVALID_NOTEBOOK)
                self.closers[stack.pop()[1]] = index
            self.tokens.append(token)
        if stack:
            raise ValueError(INVALID_NOTEBOOK)

    def fields(self, start, end):
        result = []
        previous = start
        while start < end:
            if self.tokens[start] == ",":
                result.append((previous, start))
                previous = start + 1
            start = self.closers.get(start, start) + 1
        if result or previous < end:
            result.append((previous, end))
        return result

    def call(self, span, name):
        first, end = span
        if end - first >= 3 and self.tokens[first:first + 2] == [name, "["]:
            if self.closers[first + 1] == end - 1:
                return self.fields(first + 2, end - 1)
        return None

    def items(self, span):
        first, end = span
        if end - first >= 2 and self.tokens[first] == "{" and self.closers[first] == end - 1:
            return self.fields(first + 1, end - 1)
        return None

    def string(self, span, *, formula=False):
        first, end = span
        if end == first + 1 and self.tokens[first].startswith('"'):
            return _unquote(self.tokens[first], formula=formula)
        return None

    def saved_graphic(self, span):
        box = self.call(span, "BoxData")
        if not box or len(box) != 1:
            return None
        args = self.call(box[0], "GraphicsBox")
        dimension = 2
        if not args:
            dimension = 3
            args = self.call(box[0], "Graphics3DBox")
        if not args:
            return None

        lines = []
        point_count = 0

        def add_line(points):
            nonlocal point_count
            if (not points or len(points) < 2 or len(lines) >= MAX_SAVED_LINES
                    or point_count + len(points) > MAX_SAVED_POINTS):
                raise ValueError("Unsupported saved graph geometry")
            coordinates = []
            for point in points:
                values = self.items(point)
                if values is None or len(values) != dimension:
                    raise ValueError("Invalid saved graph coordinate")
                point_values = []
                for start, end in values:
                    token = self.tokens[start] if start + 1 == end else ""
                    if len(token) > 40 or not _GRAPHIC_NUMBER.fullmatch(token):
                        raise ValueError("Invalid saved graph coordinate")
                    point_values.append(float(token.replace("`", "").replace("*^", "e")))
                coordinates.append(tuple(point_values))
            lines.append(tuple(coordinates))
            point_count += len(points)

        def visit(part):
            pieces = self.items(part)
            if pieces is not None:
                for piece in pieces:
                    visit(piece)
                return
            if any(self.call(part, name) is not None for name in _STATIC_STYLES):
                return
            line_args = self.call(part, "LineBox")
            if dimension == 3 and line_args is None:
                line_args = self.call(part, "Line3DBox")
            geometry = self.items(line_args[0]) if line_args and len(line_args) == 1 else None
            if not geometry:
                raise ValueError("Missing saved graph geometry")
            # One line is a list of points. A multiline adds one list level.
            first = self.items(geometry[0])
            if first and self.items(first[0]) is not None:
                for line in geometry:
                    add_line(self.items(line))
            else:
                add_line(geometry)

        try:
            visit(args[0])
            return SavedGraphic(dimension, tuple(lines))
        except ValueError:
            return None

    def content(self, span, *, formula=False):
        value = self.string(span, formula=formula)
        if value is not None:
            return value
        if not formula:
            return self.text_content(span)
        args = self.call(span, "RowBox")
        items = self.items(args[0]) if args and len(args) == 1 else None
        if items is not None:
            parts = [self.content(item, formula=formula) for item in items]
            if all(part is not None for part in parts):
                return "".join(parts)
        formats = {"FractionBox": "({})/({})", "SuperscriptBox": "({})^({})",
                   "SqrtBox": "Sqrt[{}]"}
        for head, form in formats.items():
            args = self.call(span, head)
            if args and len(args) == form.count("{}"):
                parts = [self.content(arg, formula=True) for arg in args]
                if all(part is not None for part in parts):
                    return form.format(*parts)
        return None

    def text_content(self, span):
        args = self.call(span, "TextData")
        if args and len(args) == 1:
            items = self.items(args[0])
            if items is None:
                return self.content(args[0])
            parts = [self.content(item) for item in items]
            if any(part is not None for part in parts):
                return "".join(part if part is not None else "[…]" for part in parts)
        for head in ("StyleBox", "ButtonBox"):
            args = self.call(span, head)
            if args:
                return self.content(args[0])
        args = self.call(span, "Cell")
        if args:
            box = self.call(args[0], "BoxData")
            if box and len(box) == 1:
                form = self.call(box[0], "FormBox")
                if form and len(form) == 2:
                    return self.content(form[0], formula=True)
            return self.cell_content(args[0])
        return None

    def cell_content(self, span, *, formula=False):
        box = self.call(span, "BoxData")
        if box and len(box) == 1:
            return self.content(box[0], formula=True)
        return self.content(span, formula=formula)


def read_nb(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise MathematicaSizeLimit(max(len(raw), fstat(stream.fileno()).st_size), MAX_BYTES)
    try:
        source = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(INVALID_NOTEBOOK) from exc
    syntax = _Syntax(source)
    notebook = syntax.call((0, len(syntax.tokens)), "Notebook")
    entries = syntax.items(notebook[0]) if notebook else None
    if entries is None:
        raise ValueError(INVALID_NOTEBOOK)
    cells = []
    skipped = 0
    outputs = 0
    skipped_outputs = 0
    imported = 0
    imported_graphics = 0

    def visit(siblings):
        nonlocal skipped, outputs, skipped_outputs, imported, imported_graphics
        previous_input = None
        for entry in siblings:
            args = syntax.call(entry, "Cell")
            group = syntax.call(args[0], "CellGroupData") if args else None
            grouped = syntax.items(group[0]) if group else None
            if grouped is not None:
                previous_input = None
                visit(grouped)
                continue

            style = syntax.string(args[1]) if args and len(args) >= 2 else None
            if style == "Output":
                outputs += 1
                value = syntax.cell_content(args[0]) if previous_input is not None else None
                if value is not None and "\0" not in value:
                    previous_input.mathematica_outputs.append(value)
                elif (previous_input is not None and imported_graphics < MAX_SAVED_GRAPHS
                      and (graphic := syntax.saved_graphic(args[0])) is not None):
                    index = len(previous_input.mathematica_outputs) + len(previous_input.mathematica_graphics)
                    previous_input.mathematica_graphics.append(replace(graphic, output_index=index))
                    imported_graphics += 1
                else:
                    skipped += 1
                    skipped_outputs += 1
                    if previous_input is not None:
                        previous_input.mathematica_hidden_outputs += 1
                    continue
            else:
                if style not in ("Print", "Message"):
                    previous_input = None
                if style in _INPUT_STYLES:
                    value = syntax.cell_content(args[0], formula=True)
                    kind = "math"
                elif style in _TEXT_STYLES:
                    value = syntax.content(args[0])
                    kind = "text"
                else:
                    value = None
                if value is None or "\0" in value:
                    skipped += 1
                    continue
                cell = Cell(kind=kind, text=value)
                cells.append(cell)
                if kind == "math":
                    previous_input = cell
            imported += 1
            if imported > MAX_CELLS:
                raise ValueError(INVALID_NOTEBOOK)

    visit(entries)
    if not cells:
        raise ValueError(NO_CELLS)
    return cells, ImportReport(skipped, outputs, skipped_outputs)


_FORMULA = re.compile(r'"(?:[^"\\]|\\[\s\S])*"|[A-Za-z][A-Za-z0-9]*|'
                      r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)|:=|==|->|<=|>=|!=|'
                      r'\s+|.', re.DOTALL)
_QUOTE = {ord(c): "\\" + r for c, r in (("\\", "\\"), ('"', '"'), ("\n", "n"),
                                         ("\r", "r"), ("\t", "t"))}


def _quoted(text):
    return '"' + text.translate(_QUOTE) + '"'


def encode_nb(cells):
    """Write readable Notebook/Cell/BoxData expressions for editable source cells."""
    result = []
    for cell in cells:
        if cell.kind == "text":
            result.append(f'Cell[{_quoted(cell.text)}, "Text"]')
            continue
        source = cell.text
        if cell.kind == "plot2d":
            source = f"Plot[{source},{{x,{cell.lower},{cell.upper}}}]"
        elif cell.kind == "plot3d":
            source = f"Plot3D[{source},{{x,{cell.lower},{cell.upper}}},{{y,{cell.y_lower},{cell.y_upper}}}]"
        tokens = ", ".join(_quoted(token) for token in _FORMULA.findall(source))
        result.append(f'Cell[BoxData[RowBox[{{{tokens}}}]], "Input"]')
    data = ("Notebook[{\n" + ",\n".join(result) + "\n}]\n").encode("utf-8")
    if len(result) > MAX_CELLS or len(data) > MAX_BYTES:
        raise ValueError(INVALID_NOTEBOOK)
    return data
