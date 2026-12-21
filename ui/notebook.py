"""Versioned Whales Union notebook document and native engine requests."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from whales_union import Operation, Result, Status


FORMAT = "whales-union-notebook"
VERSION = 1

OPERATIONS = {
    Operation.EXPAND: "전개",
    Operation.COLLECT: "동류항 정리",
    Operation.EXPAND_STEPS: "단계별 전개",
    Operation.FACTOR: "인수분해",
    Operation.SOLVE: "방정식 풀이",
    Operation.NORMALIZE_CALCULUS: "수식 정규화",
    Operation.DIFFERENTIATE: "미분",
    Operation.DIFFERENTIATE_STEPS: "단계별 미분",
    Operation.INTEGRATE: "부정적분",
    Operation.DEFINITE_INTEGRAL: "정적분",
}

VARIABLE_OPERATIONS = {
    Operation.FACTOR, Operation.SOLVE, Operation.DIFFERENTIATE,
    Operation.DIFFERENTIATE_STEPS, Operation.INTEGRATE, Operation.DEFINITE_INTEGRAL,
}


def string(value: object) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("문자열 필드가 올바르지 않습니다.")
    return value


def items(value: object) -> list:
    if not isinstance(value, list):
        raise ValueError("목록 필드가 올바르지 않습니다.")
    return value


@dataclass
class Output:
    status: str
    expression: str = ""
    error: str = ""
    steps: list[dict[str, str]] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    roots: list[str] = field(default_factory=list)
    primitive: str = ""
    lower_value: str = ""
    upper_value: str = ""

    @classmethod
    def from_result(cls, result: Result) -> Output:
        return cls(
            result.status.name, result.expression, result.error,
            [asdict(step) for step in result.steps], list(result.conditions),
            list(result.roots), result.primitive, result.lower_value, result.upper_value,
        )

    @classmethod
    def from_dict(cls, data: dict) -> Output:
        status = string(data["status"])
        if status not in Status.__members__:
            raise ValueError("지원하지 않는 결과 상태입니다.")
        steps = [
            {key: string(step[key]) for key in ("rule_id", "before", "after", "variable")}
            for step in items(data["steps"])
        ]
        return cls(
            status, string(data["expression"]), string(data["error"]), steps,
            [string(item) for item in items(data["conditions"])],
            [string(item) for item in items(data["roots"])],
            string(data["primitive"]), string(data["lower_value"]), string(data["upper_value"]),
        )


@dataclass
class Cell:
    kind: str = "math"
    text: str = ""
    operation: str = Operation.EXPAND_STEPS.name
    variable: str = "x"
    lower: str = "0"
    upper: str = "1"
    output: Output | None = None

    def evaluate(self, engine) -> Output:
        operation = Operation[self.operation]
        return Output.from_result(engine.execute(
            operation, self.text,
            variable=(self.variable.strip() or None) if operation in VARIABLE_OPERATIONS else None,
            lower=self.lower if operation == Operation.DEFINITE_INTEGRAL else None,
            upper=self.upper if operation == Operation.DEFINITE_INTEGRAL else None,
        ))

    @classmethod
    def from_dict(cls, data: dict) -> Cell:
        kind, operation = string(data["kind"]), string(data["operation"])
        if kind not in ("math", "text") or operation not in Operation.__members__:
            raise ValueError("지원하지 않는 셀 종류 또는 연산입니다.")
        output = data["output"]
        return cls(
            kind, string(data["text"]), operation, string(data["variable"]),
            string(data["lower"]), string(data["upper"]),
            Output.from_dict(output) if output is not None and kind == "math" else None,
        )


def encode(cells: list[Cell]) -> bytes:
    document = {"format": FORMAT, "version": VERSION, "cells": [asdict(cell) for cell in cells]}
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def load(path: Path) -> list[Cell]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["format"] != FORMAT or type(data["version"]) is not int or data["version"] != VERSION:
            raise ValueError("지원하지 않는 노트북 형식 또는 버전입니다.")
        return [Cell.from_dict(cell) for cell in items(data["cells"])]
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"노트북 문서가 올바르지 않습니다. {exc}") from exc
