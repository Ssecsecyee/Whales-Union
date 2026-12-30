"""Sequential, document-local evaluation over the existing notebook backends.

Definitions: a=expression, f(x,y)=expression, or f[x_,y_]:=expression.
Call user functions with either parentheses or square brackets. Variables
capture their values immediately; functions resolve globals and history
references at call time. Formal parameters and command variables shadow
global definitions. A name can be redefined within its original kind.
The SOLVE operation retains equation syntax rather than defining names.
Only explicit scalar results without domain conditions or roots can be
referenced. Their expressions are snapshots, as are variable values.
Out[n] indexes all non-text evaluation attempts (including failures, plots
and function definitions). Out[-n] counts back n attempts. % is Out[-1].
Non-scalar entries are never skipped when resolving a reference.
The default operation preserves polynomial stepwise expansion and uses the
exact real normalizer for supported elementary functions and real expressions.
The pi symbol and permitted implicit products are normalized token by token.
Graph commands return transient PlotData or PlotGroup without scalar history.
A group samples its graphs within one evaluation and records one attempt.
Advanced graph coordinate expressions and ranges are resolved in this session;
style options retain their literal values and the source cell is untouched.
Reset before replaying a document. Call evaluate serially for a session.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from whales_union import Engine, Operation

from advanced_commands import (
    ADVANCED_GRAPH_COMMANDS, GRAPH_COMMANDS, GRAPH_LAYOUT_COMMANDS, parse_advanced_command,
    parse_graph_group, parse_graph_overlay,
)
from commands import (
    COMMAND_ARITIES, FUNCTION_ALIASES, _arguments, _range, _variable, command_name,
    normalize_expression, parse_command, plot_axis_names,
)
from notebook import Cell, Output, PLOT_KINDS, VARIABLE_OPERATIONS
from plot import MAX_CURVES, PlotData, PlotGroup, PlotSpec, sample_plot, sample_plot_spec


_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_ASSIGNMENT = re.compile(
    r"\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:\(([^()]*)\)\s*="
    r"|\[([^\[\]]*)\]\s*:=|=)(?!=)\s*(.*)", re.DOTALL
)
_TOKEN = re.compile(
    r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
    r"|[A-Za-z][A-Za-z0-9_]*|==|[^\s]"
)
_RESERVED = set(COMMAND_ARITIES) | set(GRAPH_COMMANDS) | GRAPH_LAYOUT_COMMANDS | {"Out", "pi", "Pi", "E", "e"}
_REAL_FUNCTIONS = set(FUNCTION_ALIASES.values())
_REAL_CONSTANTS = {"pi", "E"}
_MAX_EXPRESSION = 8192
_MAX_DEPTH = 32


@dataclass(frozen=True)
class _Function:
    parameters: tuple[str, ...]
    body: str


@dataclass(frozen=True)
class HistoryEntry:
    """A numbered attempt with an optional reusable scalar expression."""

    kind: str
    expression: str | None = None


def _name(value: str) -> str:
    if (not _IDENTIFIER.fullmatch(value) or value in _RESERVED
            or value.lower() in FUNCTION_ALIASES):
        raise ValueError(f"예약어 또는 잘못된 식별자입니다 ({value}).")
    return value


def _is_name(token: str) -> bool:
    return _IDENTIFIER.fullmatch(token) is not None


def _is_symbol(token: str) -> bool:
    return _is_name(token) or token == "π"


def _is_number(token: str) -> bool:
    return token[:1].isdigit() or (token.startswith(".") and token[1:2].isdigit())


def _group_end(tokens: list[str], start: int) -> int:
    closing = {"(": ")", "[": "]", "{": "}"}
    stack = []
    for index in range(start, len(tokens)):
        token = tokens[index]
        if token in closing:
            stack.append(closing[token])
        elif token in closing.values():
            if not stack or stack.pop() != token:
                break
            if not stack:
                return index
    raise ValueError("수식의 괄호 짝을 확인하세요.")


class NotebookSession:
    """Own variable/function definitions and execution history for one notebook."""

    def __init__(self, engine=None, *, engine_factory=Engine):
        self._engine_instance = engine
        self._engine_factory = engine_factory
        self.reset()

    @property
    def _engine(self):
        """Load the native engine only for an actual symbolic evaluation."""
        if self._engine_instance is None:
            self._engine_instance = self._engine_factory()
        return self._engine_instance

    def reset(self) -> None:
        self._variables: dict[str, str] = {}
        self._functions: dict[str, _Function] = {}
        self._history: list[HistoryEntry] = []

    @property
    def history(self) -> tuple[HistoryEntry, ...]:
        return tuple(self._history)

    def _previous(self, index: int = -1) -> str:
        position = len(self._history) + index if index < 0 else index - 1
        if not 0 <= position < len(self._history):
            raise ValueError("해당 실행 번호의 결과가 없습니다.")
        entry = self._history[position]
        if entry.expression is not None:
            return entry.expression
        if entry.kind == "plot":
            raise ValueError("그래프는 스칼라 수식으로 참조할 수 없습니다.")
        if entry.kind == "function":
            raise ValueError("함수 정의는 스칼라 수식으로 참조할 수 없습니다.")
        if entry.kind == "error":
            raise ValueError("실패한 실행의 결과는 참조할 수 없습니다.")
        raise ValueError("조건이나 해집합이 있는 결과는 스칼라 수식으로 참조할 수 없습니다.")

    def _expand(
        self, source: str, scope: dict[str, str] | None = None,
        active: tuple[str, ...] = (), *, numeric: bool = False, depth: int = 0,
    ) -> str:
        """Substitute complete tokens and calls, retaining grouping and precedence."""
        if len(source) > _MAX_EXPRESSION or depth >= _MAX_DEPTH:
            raise ValueError("수식 또는 함수 호출이 너무 복잡합니다.")
        scope = {} if scope is None else scope
        matches = list(_TOKEN.finditer(source))
        tokens = [match[0] for match in matches]
        pieces: list[str] = []
        size = 0
        index = 0
        previous = ""
        previous_end = 0
        while index < len(tokens):
            token = tokens[index]
            next_token = tokens[index + 1] if index + 1 < len(tokens) else ""
            gap = matches[index].start() > previous_end
            opening = next_token in ("(", "[")
            function = token in self._functions and token not in scope
            builtin = token.lower() in FUNCTION_ALIASES
            call = opening and (function or builtin or token == "Out")
            atom = _is_symbol(token) or _is_number(token) or token == "%"
            previous_atom = _is_symbol(previous) or _is_number(previous) or previous == "%"
            if (previous_atom or previous in (")", "]")) and (atom or token == "("):
                # Check adjacency before substitution hides the original tokens.
                if _is_number(previous) and _is_number(token) and not gap:
                    raise ValueError("숫자 사이에는 연산자를 입력하세요.")
                if token == "(" and _is_symbol(previous) and not gap and len(previous) != 1:
                    raise ValueError(f"지원하지 않는 함수입니다 ({previous}).")
                pieces.append("*")

            end_token = token
            if call:
                end = _group_end(tokens, index + 1)
                arguments = _arguments(source[matches[index + 1].start():matches[end].end()])
                if token == "Out":
                    if len(arguments) != 1 or not re.fullmatch(r"-?[0-9]{1,12}", arguments[0]):
                        raise ValueError("Out[n]에는 0이 아닌 정수 실행 번호를 입력하세요.")
                    if next_token != "[":
                        raise ValueError("이전 결과 참조는 Out[n] 형식입니다.")
                    piece = f"({self._previous(int(arguments[0]))})"
                else:
                    values = [
                        self._expand(argument, scope, active, numeric=numeric, depth=depth + 1)
                        for argument in arguments
                    ]
                    if function:
                        definition = self._functions[token]
                        if token in active:
                            raise ValueError(f"재귀 또는 순환 함수 호출입니다 ({token}).")
                        if len(values) != len(definition.parameters):
                            raise ValueError(f"{token} 함수의 인수 개수가 올바르지 않습니다.")
                        local = dict(zip(definition.parameters, values))
                        # Function bodies always use native math syntax, even when
                        # their already-resolved arguments are graph expressions.
                        body = self._expand(definition.body, local, (*active, token),
                                            depth=depth + 1)
                        piece = f"({body})"
                    else:
                        if len(values) != 1:
                            raise ValueError(f"{token} 함수에는 인수 하나가 필요합니다.")
                        piece = f"{FUNCTION_ALIASES[token.lower()]}({values[0]})"
                index = end
                end_token = ")"
            elif token == "%":
                piece = f"({self._previous()})"
            elif builtin or token == "Out":
                raise ValueError(f"{token}의 인수를 입력하세요.")
            elif token in scope:
                value = scope[token]
                piece = token if value == token else f"({value})"
            elif token in self._variables:
                piece = f"({self._variables[token]})"
            elif token in ("Pi", "π"):
                piece = "pi"
            elif _is_number(token) and not numeric and not re.fullmatch(r"[0-9]+", token):
                raise ValueError("정확한 기호 연산에는 정수 및 유리수를 입력하세요.")
            elif token in ("[", "]", "{", "}", ",", ":", ".", ";", "\0"):
                raise ValueError("지원하지 않는 수식 문법입니다.")
            else:
                piece = token

            size += len(piece) + 2
            if size > _MAX_EXPRESSION:
                raise ValueError("치환한 수식이 너무 깁니다.")
            pieces.append(piece)
            previous = end_token
            previous_end = matches[index].end()
            index += 1
        return " ".join(pieces)

    def _bound_scope(self, variables: list[str]) -> dict[str, str]:
        return {variable: variable for variable in variables}

    def _expanded_ranges(self, ranges: list[tuple[str, str, str]], *, numeric: bool) -> list[str]:
        return [
            "{" + ",".join((
                variable, self._expand(lower, numeric=numeric), self._expand(upper, numeric=numeric),
            )) + "}"
            for variable, lower, upper in ranges
        ]

    def _command(self, source: str, name: str) -> Cell:
        match = re.match(r"\s*[A-Za-z][A-Za-z0-9_]*\s*", source)
        fields = _arguments(source[match.end():].rstrip())
        if len(fields) not in COMMAND_ARITIES[name]:
            raise ValueError(f"{name} 명령의 인수 개수가 올바르지 않습니다.")
        numeric = name in ("Plot", "Plot3D")
        ranges = []
        variables = []
        if numeric or (name == "Integrate" and fields[1].startswith("{")):
            ranges = [_range(field) for field in fields[1:]]
            variables = [variable for variable, _, _ in ranges]
        elif name in ("D", "Integrate", "Factor", "Solve"):
            variables = [_variable(fields[1]) if len(fields) > 1 else "x"]

        fields[0] = self._expand(fields[0], self._bound_scope(variables), numeric=numeric)
        if ranges:
            fields[1:] = self._expanded_ranges(ranges, numeric=numeric)
        return parse_command(name + "[" + ",".join(fields) + "]")

    def _graph_request(self, source: str, name: str) -> Cell | PlotSpec:
        if len(source) > _MAX_EXPRESSION:
            raise ValueError("그래프 명령이 너무 깁니다.")
        _, expression_count, range_count = GRAPH_COMMANDS[name]
        fields = _arguments(source[source.index("["):].rstrip())
        required = 1 + range_count
        if len(fields) < required:
            raise ValueError(f"{name} 명령의 수식과 범위를 확인하세요.")
        curve_list = name == "Plot" and fields[0].startswith("{")
        if name not in ADVANCED_GRAPH_COMMANDS and len(fields) == required and not curve_list:
            return self._command(source, name)

        ranges = [_range(field) for field in fields[1:required]]
        scope = self._bound_scope([variable for variable, _, _ in ranges])
        if curve_list or expression_count > 1:
            if not fields[0].startswith("{"):
                raise ValueError("매개변수 곡선의 좌표 수식을 중괄호로 묶으세요.")
            expressions = _arguments(fields[0])
            if curve_list and len(expressions) > MAX_CURVES:
                raise ValueError(f"2D 그래프에는 1~{MAX_CURVES}개의 수식을 입력하세요.")
            if not curve_list and len(expressions) != expression_count:
                raise ValueError(f"매개변수 곡선에는 좌표 수식 {expression_count}개가 필요합니다.")
            resolved = [self._expand(expression, scope, numeric=True) for expression in expressions]
            fields[0] = "{" + ",".join(resolved) + "}"
        else:
            fields[0] = self._expand(fields[0], scope, numeric=True)
        fields[1:required] = self._expanded_ranges(ranges, numeric=True)
        # The existing parser owns option syntax and typed style validation.
        # Forward the option fields verbatim without session substitution.
        return parse_advanced_command(name + "[" + ",".join(fields) + "]")

    def _sample_group(self, sources: tuple[str, ...]) -> PlotGroup:
        plots = []
        for index, source in enumerate(sources, 1):
            name = command_name(source)
            try:
                overlay = parse_graph_overlay(source)
                data = self._sample_overlay(*overlay) if overlay is not None else self._sample_graph(source)
                plots.append(data)
            except ValueError as exc:
                raise ValueError(f"그래프 묶음의 {index}번째 항목 ({name}): {exc}") from exc
        return PlotGroup(tuple(plots))

    def _sample_graph(self, source: str) -> PlotData:
        name = command_name(source)
        if name not in GRAPH_COMMANDS:
            raise ValueError("지원하는 그래프 명령을 입력하세요.")
        request = self._graph_request(source, name)
        if isinstance(request, PlotSpec):
            return sample_plot_spec(request)
        data = sample_plot(request)
        data.axis_names = (*plot_axis_names(source), "z")
        return data

    def _sample_overlay(self, sources: tuple[str, ...], show_all: bool) -> PlotData:
        spatial = {"plot3d", "parametric3d"}
        dimensions = {GRAPH_COMMANDS[command_name(source)][0] in spatial for source in sources}
        if len(dimensions) != 1:
            raise ValueError("Show에서 2D와 3D 그래프를 함께 겹칠 수 없습니다. GraphicsRow를 사용하세요.")
        first, *layers = (self._sample_graph(source) for source in sources)
        return replace(first, layers=tuple(layers), show_all=show_all)

    def _request(self, cell: Cell) -> Cell | PlotSpec:
        name = command_name(cell.text) if cell.kind == "math" else None
        if name in GRAPH_COMMANDS:
            return self._graph_request(cell.text, name)
        if name in COMMAND_ARITIES:
            return self._command(cell.text, name)
        if cell.kind in PLOT_KINDS:
            axes = ["x", "y"] if cell.kind == "plot3d" else ["x"]
            ranges = [("lower", "upper")]
            if cell.kind == "plot3d":
                ranges.append(("y_lower", "y_upper"))
            # Legacy plot cells still accept expressions in session-defined bounds.
            fields = [
                "{" + ",".join((axis, getattr(cell, low), getattr(cell, high))) + "}"
                for axis, (low, high) in zip(axes, ranges)
            ]
            command = "Plot3D" if cell.kind == "plot3d" else "Plot"
            return self._command(command + "[" + ",".join([cell.text, *fields]) + "]", command)

        operation = Operation[cell.operation]
        variable = cell.variable.strip() or "x"
        scope = self._bound_scope([variable]) if operation in VARIABLE_OPERATIONS else {}
        expanded = self._expand(cell.text, scope)
        if operation == Operation.SOLVE:
            return parse_command(f"Solve[{expanded},{variable}]")
        request = replace(cell, text=normalize_expression(expanded))
        if operation == Operation.DEFINITE_INTEGRAL:
            request.lower = normalize_expression(self._expand(cell.lower))
            request.upper = normalize_expression(self._expand(cell.upper))
        return request

    def _evaluate_scalar(self, source: str, operation: Operation, *, referenced=False) -> Output:
        """Use the real normalizer before algebra can mistake functions for symbols."""
        names = set(_IDENTIFIER.findall(source))
        free = names - _REAL_FUNCTIONS - _REAL_CONSTANTS
        elementary = bool(names & _REAL_FUNCTIONS)
        real_operation = (operation == Operation.NORMALIZE_CALCULUS or elementary
                          or (len(free) <= 1 and bool(names & _REAL_CONSTANTS)))
        if not real_operation:
            output = Cell(text=source, operation=operation.name).evaluate(self._engine)
            if output.status == "OK":
                return output
            # Preserve the algebra-only default for unreferenced plain inputs.
            # Definitions and session references keep their existing fallback.
            if operation == Operation.EXPAND_STEPS:
                if not referenced:
                    return output
                output = Cell(text=source, operation=Operation.EXPAND.name).evaluate(self._engine)
                if output.status == "OK":
                    return output
            if len(free) > 1:
                return output
        if len(free) > 1:
            return Output("ENGINE_ERROR", error="실수 함수 수식은 기호 변수 한 개까지 지원합니다.")
        variable = next(iter(free), "x")
        return Output.from_result(self._engine.execute(
            Operation.NORMALIZE_CALCULUS, source, variable=variable,
        ))

    def _define(self, match: re.Match[str]) -> tuple[Output, str]:
        name, parens, brackets, body = match.groups()
        _name(name)
        if not body.strip() or "=" in body:
            raise ValueError("정의의 오른쪽에는 하나의 수식을 입력하세요.")
        if parens is None and brackets is None:
            if name in self._functions:
                raise ValueError("이미 함수로 정의된 이름입니다.")
            expanded = normalize_expression(self._expand(body))
            if name in _IDENTIFIER.findall(expanded):
                raise ValueError(f"순환 변수 정의입니다 ({name}).")
            output = self._evaluate_scalar(expanded, Operation.EXPAND)
            if output.status == "OK":
                self._variables[name] = expanded if output.conditions else output.expression
            return output, "math"

        if name in self._variables:
            raise ValueError("이미 변수로 정의된 이름입니다.")
        parameters = []
        for parameter in (parens if parens is not None else brackets).split(","):
            parameter = parameter.strip()
            if brackets is not None:
                if not parameter.endswith("_"):
                    raise ValueError("함수 정의의 매개변수는 이름_ 형식입니다.")
                parameter = parameter[:-1]
            parameters.append(_name(parameter))
        if len(set(parameters)) != len(parameters) or name in parameters:
            raise ValueError("함수 매개변수 이름은 서로 달라야 합니다.")
        # Temporarily validate against the new definition, so redefinition
        # cannot introduce a call cycle or accidentally use its old body.
        original = self._functions.get(name)
        self._functions[name] = _Function(tuple(parameters), body)
        validated = False
        try:
            expanded = normalize_expression(self._expand(body, self._bound_scope(parameters), (name,)))
            output = self._evaluate_scalar(expanded, Operation.EXPAND)
            validated = output.status == "OK"
        finally:
            if not validated:
                if original is None:
                    self._functions.pop(name, None)
                else:
                    self._functions[name] = original
        return output, "function"

    def _has_reference(self, source: str) -> bool:
        names = set(_IDENTIFIER.findall(source))
        return bool(names.intersection(self._variables) or names.intersection(self._functions)
                    or "%" in source or "Out" in names)

    def evaluate(self, cell: Cell) -> Output | PlotData | PlotGroup | None:
        """Evaluate a source cell without mutating it; log one non-text attempt."""
        if cell.kind == "text":
            return None
        kind = "math"
        scalar_allowed = True
        try:
            if cell.direct_mode:
                from structured_input import DIRECT_INPUTS, direct_fields

                mode = cell.direct_mode
                parts = direct_fields(mode, cell.text)
                if parts is None:
                    raise ValueError("직접 편집의 각 자리에 올바른 수식을 입력하세요.")
                if not all(parts):
                    fields = "와 ".join(DIRECT_INPUTS[mode][1])
                    raise ValueError(f"{fields} 입력란을 모두 채우세요.")
                cell = replace(cell, operation=cell.input_operation.name)
            definition = (
                _ASSIGNMENT.fullmatch(cell.text)
                if cell.kind == "math" and cell.operation != Operation.SOLVE.name else None
            )
            if definition is not None:
                output, kind = self._define(definition)
            elif cell.kind == "math" and (group := parse_graph_group(cell.text)) is not None:
                output = self._sample_group(group)
                kind = "plot"
            elif cell.kind == "math" and (overlay := parse_graph_overlay(cell.text)) is not None:
                output = self._sample_overlay(*overlay)
                kind = "plot"
            else:
                request = self._request(cell)
                if isinstance(request, PlotSpec):
                    output = sample_plot_spec(request)
                    kind = "plot"
                elif request.kind in PLOT_KINDS:
                    output = sample_plot(request)
                    kind = "plot"
                else:
                    scalar_allowed = request.operation != Operation.SOLVE.name
                    operation = Operation[request.operation]
                    if operation in (Operation.EXPAND_STEPS, Operation.NORMALIZE_CALCULUS):
                        output = self._evaluate_scalar(request.text, operation,
                                                       referenced=self._has_reference(cell.text))
                    else:
                        output = request.evaluate(self._engine)
        except ValueError as exc:
            output = Output("INVALID_REQUEST", error=str(exc))
        except Exception as exc:
            output = Output("INTERNAL_ERROR", error=str(exc))

        scalar = None
        if isinstance(output, Output):
            if output.status not in ("OK", "NO_REAL_ROOTS", "ALL_REAL_NUMBERS"):
                kind = "error"
            elif (kind == "math" and output.status == "OK" and output.expression
                  and not output.conditions and not output.roots
                  and scalar_allowed):
                scalar = output.expression
        self._history.append(HistoryEntry(kind, scalar))
        return output
