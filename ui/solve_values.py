"""Structured session values for the supported Solve, Part and ReplaceAll subset."""

from dataclasses import dataclass
import re
from typing import Union


@dataclass(frozen=True)
class Rule:
    variable: str
    expression: str


Value = Union[str, Rule, tuple["Value", ...]]


def display(value: Value) -> str:
    if isinstance(value, Rule):
        return f"{value.variable}->{value.expression}"
    if isinstance(value, tuple):
        return "{" + ", ".join(display(item) for item in value) + "}"
    return value


def part(value: Value, indices: list[str]) -> Value:
    for index in indices:
        if not re.fullmatch(r"[+-]?[0-9]{1,12}", index) or int(index) == 0:
            raise ValueError("Part에는 0이 아닌 정수 위치를 입력하세요.")
        if isinstance(value, Rule):
            values = (value.variable, value.expression)
        elif isinstance(value, tuple):
            values = value
        else:
            raise ValueError("Part로 꺼낼 수 있는 해집합 또는 규칙이 필요합니다.")
        position = int(index)
        try:
            value = values[position - 1 if position > 0 else position]
        except IndexError:
            raise ValueError("Part 위치가 해집합 또는 규칙의 범위를 벗어났습니다.") from None
    return value


def split_top_level(source: str, separator: str) -> list[str]:
    """Split one unquoted input at the selected top-level operator."""
    closings = {"[": "]", "(": ")", "{": "}"}
    stack = []
    fields = []
    start = 0
    index = 0
    while index < len(source):
        token = source[index]
        if token in closings:
            stack.append(closings[token])
        elif token in closings.values():
            if not stack or stack.pop() != token:
                raise ValueError("수식의 괄호 짝을 확인하세요.")
        elif not stack and source.startswith(separator, index):
            fields.append(source[start:index].strip())
            index += len(separator)
            start = index
            continue
        index += 1
    if stack:
        raise ValueError("수식의 괄호 짝을 확인하세요.")
    fields.append(source[start:].strip())
    return fields
