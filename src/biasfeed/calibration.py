"""Isotonic (PAV) calibration of conviction score -> P(sign correct | directional call outside neutral band)."""
from __future__ import annotations

from collections.abc import Sequence


class Isotonic:
    def __init__(self):
        self.blocks: list[tuple[float, float, int]] = []  # (x_max, mean_y, n)

    def fit(self, xs: Sequence[float], ys: Sequence[int]) -> Isotonic:
        pts = sorted(zip(xs, ys))
        blocks: list[list[float]] = []  # [x_max, sum_y, n]
        for x, y in pts:
            blocks.append([x, float(y), 1])
            while len(blocks) > 1 and blocks[-2][1] / blocks[-2][2] > blocks[-1][1] / blocks[-1][2]:
                b = blocks.pop()
                blocks[-1] = [b[0], blocks[-1][1] + b[1], blocks[-1][2] + b[2]]
        self.blocks = [(b[0], b[1] / b[2], int(b[2])) for b in blocks]
        return self

    def predict(self, x: float) -> float:
        if not self.blocks:
            raise ValueError("not fitted")
        for x_max, mean, _ in self.blocks:
            if x <= x_max:
                return min(0.99, max(0.01, mean))
        return min(0.99, max(0.01, self.blocks[-1][1]))
