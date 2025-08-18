from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Tuple, List


Image2D = List[List[int]]


@dataclass
class AiResult:
    label: Literal['yes', 'no']
    score: float


class GeminiClient:
    def __init__(self, timeout_ms: int = 300, retries: int = 1):
        self._timeout_ms = timeout_ms
        self._retries = retries

    def infer_yes_no(self, image: Image2D) -> Tuple[bool, AiResult]:
        # Simulated immediate inference
        score = self._mean_brightness(image) / 255.0
        label = 'yes' if score >= 0.5 else 'no'
        return True, AiResult(label=label, score=score)

    def _mean_brightness(self, image: Image2D) -> float:
        total = 0
        count = 0
        for row in image:
            total += sum(row)
            count += len(row)
        return (total / count) if count else 0.0