"""Translate explicit notebook commands into transient execution cells."""

from __future__ import annotations

import re

from whales_union import Operation

from notebook import Cell


_COMMAND = re.compile(r"\s*([A-Za-z][A-Za-z0-9_]*)\s*(?=\[)")
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_NUMBER = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_TOKEN = re.compile(rf"\s+|{_NUMBER}|[A-Za-z][A-Za-z0-9_]*|π|[+*/^()\[\]-]")
FUNCTION_ALIASES = {
    "sin": "sin", "cos": "cos", "tan": "tan", "sqrt": "sqrt",
    "exp": "exp", "log": "log", "ln": "log", "abs": "abs",
    "arcsin": "asin", "arccos": "acos", "arctan": "atan",
    "asin": "asin", "acos": "acos", "atan": "atan",
}
_CLOSING = {"[": "]", "(": ")", "{": "}"}
COMMAND_ARITIES = {
    "Expand": (1,), "Factor": (1, 2), "Solve": (2, 3), "D": (2,),
    "Integrate": (2,), "Plot": (2,), "Plot3D": (3,),
}
MAX_DERIVATIVE_ORDER = 12


def _arguments(group: str) -> list[str]:
    """Split a complete bracketed group at commas on its outermost level."""
    closings = []
    fields = []
    start = 1
    for index, character in enumerate(group):
        if character in _CLOSING:
            closings.append(_CLOSING[character])
        elif character in _CLOSING.values():
            if not closings or closings.pop() != character:
                break
            if not closings:
                fields.append(group[start:index].strip())
                if index != len(group) - 1:
                    break
                if not all(fields):
                    raise ValueError("명령의 인수를 비워 둘 수 없습니다.")
                return fields
        elif character == "," and len(closings) == 1:
            fields.append(group[start:index].strip())
            start = index + 1
    raise ValueError("명령의 괄호 짝과 닫는 괄호 뒤에 남은 입력을 확인하세요.")


def _variable(value: str) -> str:
    if (not _IDENTIFIER.fullmatch(value) or value.lower() in FUNCTION_ALIASES
            or value in ("pi", "Pi", "E")):
        raise ValueError("변수에는 예약어가 아닌 영문 식별자를 입력하세요.")
    return value


def _range(value: str) -> tuple[str, str, str]:
    if not value.startswith("{"):
        raise ValueError("범위는 {변수, 시작값, 끝값} 형식으로 입력하세요.")
    fields = _arguments(value)
    if len(fields) != 3:
        raise ValueError("범위는 {변수, 시작값, 끝값} 형식으로 입력하세요.")
    variable, lower, upper = fields
    return _variable(variable), lower, upper


def derivative_spec(value: str) -> tuple[str, int]:
    if not value.startswith("{"):
        return _variable(value), 1
    fields = _arguments(value)
    if (len(fields) != 2 or not re.fullmatch(r"[0-9]{1,2}", fields[1])
            or int(fields[1]) > MAX_DERIVATIVE_ORDER):
        raise ValueError(f"미분 차수는 0~{MAX_DERIVATIVE_ORDER} 사이의 정수여야 합니다.")
    return _variable(fields[0]), int(fields[1])


def _expression(source: str, axes: dict[str, str] | None = None) -> str:
    # Scan whole tokens before inserting multiplication. Never split identifiers
    # such as xy or alpha_1, or the exponent of a scientific number.
    matches = list(_TOKEN.finditer(source))
    if "".join(match[0] for match in matches) != source:
        raise ValueError("명령 안의 수식과 함수 인수를 확인하세요.")
    tokens = [match for match in matches if not match[0].isspace()]
    if not tokens:
        raise ValueError("명령 안의 수식과 함수 인수를 확인하세요.")
    result = []
    closings = []
    previous = ""
    previous_kind = ""
    end = 0
    for index, match in enumerate(tokens):
        token = match[0]
        following = tokens[index + 1][0] if index + 1 < len(tokens) else ""
        name = bool(_IDENTIFIER.fullmatch(token)) or token == "π"
        number = bool(re.fullmatch(_NUMBER, token))
        function = name and following in ("[", "(") and token.lower() in FUNCTION_ALIASES
        gap = match.start() > end
        kind = "function" if function else "name" if name else "number" if number else token
        if previous_kind in ("name", "number", "close") and kind in ("name", "number", "function", "("):
            if previous_kind == "number" and kind == "number" and not gap:
                raise ValueError("명령 안의 수식과 함수 인수를 확인하세요.")
            if kind == "(" and previous_kind == "name" and not gap and len(previous) != 1:
                raise ValueError(f"지원하지 않는 함수입니다 ({previous}).")
            result.append("*")
        if token in ("(", "["):
            if token == "[" and previous_kind != "function":
                raise ValueError(f"지원하지 않는 함수입니다 ({previous}).")
            closings.append(_CLOSING[token])
            value = "("
        elif token in (")", "]"):
            if not closings or closings.pop() != token or previous_kind in ("(", "["):
                raise ValueError("명령 안의 수식과 함수 인수를 확인하세요.")
            value, kind = ")", "close"
        elif function:
            value = FUNCTION_ALIASES[token.lower()]
        elif name:
            value = "pi" if token in ("Pi", "π") else token
            if axes is not None:
                if token in axes:
                    value = axes[token]
                elif token in ("x", "y"):
                    raise ValueError(f"그래프 범위에 {token} 변수를 선언하세요.")
        else:
            value = token
        result.append(value)
        previous, previous_kind, end = token, kind, match.end()
    if closings:
        raise ValueError("명령 안의 수식과 함수 인수를 확인하세요.")
    return "".join(result)


def normalize_expression(source: str) -> str:
    """Normalize a scalar expression without evaluating it or changing stored input.

    Known function calls, π/Pi and token-level implicit products are converted
    to the existing engine syntax. Assignments, lists and arbitrary calls are
    outside this scalar contract.
    """
    return _expression(source)


def _plot_bound(source: str) -> str:
    import numpy as np
    from plot import _BOUND, _expression_tree, _value

    if _BOUND.fullmatch(source):
        return source
    tree = _expression_tree(" ".join(_expression(source).split()))
    constants = {"pi": np.pi, "e": np.e, "E": np.e}
    try:
        with np.errstate(all="ignore"):
            value = float(_value(tree, constants, []))
    except (ValueError, OverflowError) as exc:
        raise ValueError("그래프 범위에는 실수 상수식을 입력하세요.") from exc
    return repr(value)


def _plot_cell(command: str, fields: list[str]) -> Cell:
    from plot import _bounds

    ranges = [_range(value) for value in fields[1:]]
    axes = {variable: axis for (variable, _, _), axis in zip(ranges, "xy")}
    if len(axes) != len(ranges) or "e" in axes:
        raise ValueError("그래프 축에는 서로 다른 변수 이름을 입력하세요 (상수 e 제외).")
    bounds = []
    for (_, lower, upper), axis in zip(ranges, "xy"):
        low, high = _plot_bound(lower), _plot_bound(upper)
        _bounds(low, high, axis)
        bounds.append((low, high))

    lower, upper = bounds[0]
    text = " ".join(_expression(fields[0], axes).split())
    if command == "Plot3D":
        y_lower, y_upper = bounds[1]
        return Cell(kind="plot3d", text=text, lower=lower, upper=upper,
                    y_lower=y_lower, y_upper=y_upper)
    return Cell(kind="plot2d", text=text, lower=lower, upper=upper)


def command_name(source: str) -> str | None:
    match = _COMMAND.match(source)
    return match[1] if match else None


def plot_axis_names(source: str) -> tuple[str, str]:
    """Recover the display labels from a successfully evaluated plot command."""
    match = _COMMAND.match(source)
    if match is None or match[1] not in ("Plot", "Plot3D"):
        return "x", "y"
    fields = _arguments(source[match.end():].rstrip())
    x, _, _ = _range(fields[1])
    y = _range(fields[2])[0] if match[1] == "Plot3D" else "y"
    return x, y


def parse_command(source: str) -> Cell | None:
    """Return an execution cell for a supported command, or None for ordinary input.

    Raises ValueError for unsupported or malformed commands. Pass a math result to
    Cell.evaluate(engine) and a plot result to plot.sample_plot(cell). Keep the
    original source in the document cell for editing, saving, and re-execution.
    """
    match = _COMMAND.match(source)
    if match is None:
        return None
    command = match[1]
    if command.lower() in FUNCTION_ALIASES:
        return None
    if command not in COMMAND_ARITIES:
        raise ValueError(f"지원하지 않는 명령입니다 ({command}).")
    fields = _arguments(source[match.end():].rstrip())
    arities = COMMAND_ARITIES[command]
    if len(fields) not in arities:
        expected = " 또는 ".join(f"{count}개" for count in arities)
        raise ValueError(f"{command} 명령에는 인수 {expected}가 필요합니다.")
    if command in ("Plot", "Plot3D"):
        return _plot_cell(command, fields)

    if command == "Solve":
        if len(fields) == 3 and fields[2] != "Reals":
            raise ValueError("Solve는 실수 범위(Reals)만 지원합니다.")
        sides = re.split(r"==|=", fields[0])
        if len(sides) != 2 or not all(side.strip() for side in sides):
            raise ValueError("방정식에는 등식 하나(== 또는 =)를 입력하세요.")
        text = "=".join(normalize_expression(side) for side in sides)
        return Cell(text=text, operation=Operation.SOLVE.name, variable=_variable(fields[1]))
    text = _expression(fields[0])
    if command == "Expand":
        return Cell(text=text, operation=Operation.EXPAND.name)
    if command == "Factor":
        variable = _variable(fields[1]) if len(fields) == 2 else "x"
        return Cell(text=text, operation=Operation.FACTOR.name, variable=variable)
    if command == "D":
        variable, order = derivative_spec(fields[1])
        return Cell(text=text, operation=Operation.DIFFERENTIATE.name, variable=variable,
                    derivative_order=order)
    if fields[1].startswith("{"):
        variable, lower, upper = _range(fields[1])
        return Cell(text=text, operation=Operation.DEFINITE_INTEGRAL.name, variable=variable,
                    lower=_expression(lower), upper=_expression(upper))
    return Cell(text=text, operation=Operation.INTEGRATE.name, variable=_variable(fields[1]))
