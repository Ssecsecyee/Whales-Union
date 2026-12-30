"""Bounded numeric geometry for a saved Mathematica line preview."""

import math
from dataclasses import dataclass


MAX_SAVED_GRAPHS = 12
MAX_SAVED_LINES = 100
MAX_SAVED_POINTS = 4000
MAX_COORDINATE = 1e12


@dataclass(frozen=True)
class SavedGraphic:
    dimension: int
    lines: tuple[tuple[tuple[float, ...], ...], ...]
    output_index: int = 0

    def __post_init__(self):
        if (type(self.dimension) is not int or self.dimension not in (2, 3)
                or type(self.output_index) is not int or self.output_index < 0):
            raise ValueError("저장 그래프의 차원이 올바르지 않습니다.")
        if (not 1 <= len(self.lines) <= MAX_SAVED_LINES
                or sum(map(len, self.lines)) > MAX_SAVED_POINTS):
            raise ValueError("저장 그래프의 점 또는 선 개수가 한도를 벗어났습니다.")
        if any(len(line) < 2 for line in self.lines) or any(
            len(point) != self.dimension
            or any(type(value) not in (int, float) or not -MAX_COORDINATE <= value <= MAX_COORDINATE
                   or not math.isfinite(value) for value in point)
            for line in self.lines for point in line
        ):
            raise ValueError("저장 그래프 좌표가 올바르지 않습니다.")

    @classmethod
    def from_dict(cls, record: dict):
        raw = record["lines"]
        if not isinstance(raw, list) or any(
            not isinstance(line, list) or any(not isinstance(point, list) for point in line) for line in raw
        ):
            raise ValueError("저장 그래프의 좌표는 배열이어야 합니다.")
        return cls(record["dimension"], tuple(tuple(tuple(point) for point in line) for line in raw),
                   record["output_index"])


def saved_graphic_plot(graphic: SavedGraphic):
    """Adapt validated line coordinates for the regular graph renderer."""
    import numpy as np

    from plot import PlotData

    kind = "parametric3d" if graphic.dimension == 3 else "parametric2d"
    first, *layers = (PlotData(*np.asarray(line, dtype=float).T, kind=kind) for line in graphic.lines)
    first.layers = tuple(layers)
    first.show_all = True
    return first
