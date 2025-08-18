from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np


@dataclass
class MockAIResult:
    label: str
    score: float
    latency_ms: float


class MockAI:
    def __init__(self, timeout_ms: int = 50) -> None:
        self.timeout_ms = timeout_ms

    def infer(self, image: np.ndarray) -> MockAIResult:
        time.sleep(min(0.02, self.timeout_ms / 1000.0))
        score = float(image.mean()) / 255.0 if image.size > 0 else 0.0
        label = "yes" if score > 0.5 else "no"
        return MockAIResult(label=label, score=score, latency_ms=20.0)
