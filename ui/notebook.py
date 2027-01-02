"""Versioned Whales Union notebook document and native engine requests."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from whales_union import Operation, Result, Status
from saved_graphic import MAX_SAVED_GRAPHS, SavedGraphic


FORMAT = "whales-union-notebook"
VERSION = 2
PLOT_KINDS = ("plot2d", "plot3d")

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
    y_lower: str = "-5"
    y_upper: str = "5"
    plot_ready: bool = False
    fraction_view: bool = False
    direct_view: str = ""
    mathematica_outputs: list[str] = field(default_factory=list)
    mathematica_hidden_outputs: int = 0
    mathematica_index: int | None = field(default=None, compare=False, repr=False)
    mathematica_stale: bool = False
    mathematica_graphics: list[SavedGraphic] = field(default_factory=list)
    derivative_order: int = field(default=1, repr=False)

    @property
    def direct_mode(self) -> str:
        return "fraction" if self.fraction_view else self.direct_view

    @direct_mode.setter
    def direct_mode(self, mode: str):
        self.fraction_view = mode == "fraction"
        self.direct_view = "" if self.fraction_view else mode

    @property
    def input_operation(self) -> Operation:
        operation = Operation[self.operation]
        if self.direct_mode and operation == Operation.EXPAND_STEPS:
            return Operation.NORMALIZE_CALCULUS
        return operation

    @property
    def has_saved_result(self) -> bool:
        """Only recorded execution attempts participate in document restoration."""
        return self.kind != "text" and (self.output is not None or self.plot_ready)

    def execution_request(self) -> Cell:
        """Resolve a command without changing the original document cell."""
        if self.kind == "math":
            from commands import parse_command

            return parse_command(self.text) or self
        return self

    def evaluate(self, engine) -> Output:
        operation = Operation[self.operation]
        if operation == Operation.DIFFERENTIATE and self.derivative_order != 1:
            return self._differentiate_repeatedly(engine)
        return Output.from_result(engine.execute(
            operation, self.text,
            variable=(self.variable.strip() or None) if operation in VARIABLE_OPERATIONS else None,
            lower=self.lower if operation == Operation.DEFINITE_INTEGRAL else None,
            upper=self.upper if operation == Operation.DEFINITE_INTEGRAL else None,
        ))

    def _differentiate_repeatedly(self, engine) -> Output:
        order = self.derivative_order
        source = self.text
        conditions = {}
        operation = Operation.DIFFERENTIATE if order else Operation.NORMALIZE_CALCULUS
        for _ in range(max(1, order)):
            result = engine.execute(operation, source, variable=self.variable)
            if result.status != Status.OK:
                return Output.from_result(result)
            conditions.update(dict.fromkeys(result.conditions))
            source = result.expression
        output = Output.from_result(result)
        output.conditions = list(conditions)
        return output

    @classmethod
    def from_dict(cls, data: dict, version: int) -> Cell:
        kind, operation = string(data["kind"]), string(data["operation"])
        kinds = ("math", "text", *PLOT_KINDS) if version == VERSION else ("math", "text")
        if kind not in kinds or operation not in Operation.__members__:
            raise ValueError("지원하지 않는 셀 종류 또는 연산입니다.")
        output = data["output"]
        plot_fields = {}
        if version == VERSION and kind != "text":
            plot_ready = data["plot_ready"] if kind in PLOT_KINDS else data.get("plot_ready", False)
            if type(plot_ready) is not bool:
                raise ValueError("그래프 결과 상태가 올바르지 않습니다.")
            plot_fields = dict(plot_ready=plot_ready)
            if kind in PLOT_KINDS:
                plot_fields.update(y_lower=string(data["y_lower"]), y_upper=string(data["y_upper"]))
            else:
                plot_fields.update(y_lower=string(data.get("y_lower", "-5")),
                                   y_upper=string(data.get("y_upper", "5")))
        fraction_view = data.get("fraction_view", False) if version == VERSION and kind == "math" else False
        if type(fraction_view) is not bool:
            raise ValueError("분수 편집 상태가 올바르지 않습니다.")
        direct_view = string(data.get("direct_view", "")) if version == VERSION and kind == "math" else ""
        if direct_view not in ("", "root", "power") or (fraction_view and direct_view):
            raise ValueError("수식 직접 편집 상태가 올바르지 않습니다.")
        hidden_outputs = data.get("mathematica_hidden_outputs", 0) if version == VERSION and kind == "math" else 0
        if type(hidden_outputs) is not int or hidden_outputs < 0:
            raise ValueError("저장된 출력 개수가 올바르지 않습니다.")
        has_math_results = version == VERSION and kind == "math"
        source_index = data.get("mathematica_index") if version == VERSION else None
        stale = data.get("mathematica_stale", False) if has_math_results else False
        if ((source_index is not None and (type(source_index) is not int or source_index < 0))
                or type(stale) is not bool):
            raise ValueError("Mathematica 셀 연결이 올바르지 않습니다.")
        result_texts = [string(item) for item in items(data.get("mathematica_outputs", []))] if has_math_results else []
        graphic_records = items(data.get("mathematica_graphics", [])) if has_math_results else []
        if len(graphic_records) > MAX_SAVED_GRAPHS:
            raise ValueError("저장 그래프 개수가 한도를 넘었습니다.")
        graphics = [SavedGraphic.from_dict(record) for record in graphic_records]
        graphic_indices = {graphic.output_index for graphic in graphics}
        if (len(graphic_indices) != len(graphics)
                or max(graphic_indices, default=-1) >= len(result_texts) + len(graphics)):
            raise ValueError("저장 그래프의 출력 순서가 올바르지 않습니다.")
        return cls(
            kind, string(data["text"]), operation, string(data["variable"]),
            string(data["lower"]), string(data["upper"]),
            Output.from_dict(output) if output is not None and kind != "text" else None,
            fraction_view=fraction_view,
            direct_view=direct_view,
            mathematica_outputs=result_texts,
            mathematica_hidden_outputs=hidden_outputs,
            mathematica_index=source_index,
            mathematica_stale=stale,
            mathematica_graphics=graphics,
            **plot_fields,
        )


@dataclass(frozen=True)
class CellGroup:
    first: int
    last: int
    collapsed: bool


def encode(cells: list[Cell], groups: Sequence[CellGroup] = (), *, original_nb: bytes | None = None) -> bytes:
    if sum(len(cell.mathematica_graphics) for cell in cells) > MAX_SAVED_GRAPHS:
        raise ValueError("저장 그래프 개수가 한도를 넘었습니다.")
    records = [asdict(cell) for cell in cells]
    for record in records:
        del record["derivative_order"]
        if record["mathematica_index"] is None:
            del record["mathematica_index"]
        if not record["mathematica_stale"]:
            del record["mathematica_stale"]
        for field in ("fraction_view", "direct_view", "mathematica_outputs",
                      "mathematica_hidden_outputs", "mathematica_graphics"):
            if not record[field]:
                del record[field]
    document = {"format": FORMAT, "version": VERSION, "cells": records}
    if original_nb is not None:
        document["mathematica_source"] = base64.b64encode(original_nb).decode("ascii")
    if groups:
        document["groups"] = [asdict(group) for group in groups]
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def load(path: Path) -> list[Cell]:
    cells, _ = load_document(path)
    return cells


def load_document(path: Path) -> tuple[list[Cell], list[CellGroup]]:
    cells, groups, _ = read_document(path)
    return cells, groups


def read_document(path: Path) -> tuple[list[Cell], list[CellGroup], bytes | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        version = data["version"]
        if data["format"] != FORMAT or type(version) is not int or version not in (1, VERSION):
            raise ValueError("지원하지 않는 노트북 형식 또는 버전입니다.")
        cells = [Cell.from_dict(cell, version) for cell in items(data["cells"])]
        if sum(len(cell.mathematica_graphics) for cell in cells) > MAX_SAVED_GRAPHS:
            raise ValueError("저장 그래프 개수가 한도를 넘었습니다.")
        groups = []
        previous = -1
        if version == VERSION:
            for record in items(data.get("groups", [])):
                first, last, collapsed = record["first"], record["last"], record["collapsed"]
                if (type(first) is not int or type(last) is not int or type(collapsed) is not bool
                        or not previous < first < last < len(cells)):
                    raise ValueError("셀 묶음 범위가 올바르지 않습니다.")
                groups.append(CellGroup(first, last, collapsed))
                previous = last
        original_nb = None
        if "mathematica_source" in data:
            from wolfram_notebook import MAX_BYTES

            payload = string(data["mathematica_source"])
            if not payload or len(payload) > 4 * ((MAX_BYTES + 2) // 3):
                raise ValueError("Mathematica 원본 크기가 올바르지 않습니다.")
            original_nb = base64.b64decode(payload, validate=True)
            if not 0 < len(original_nb) <= MAX_BYTES:
                raise ValueError("Mathematica 원본 크기가 올바르지 않습니다.")
        return cells, groups, original_nb
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"노트북 문서가 올바르지 않습니다. {exc}") from exc
