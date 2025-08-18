from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class GeminiResult:
    label: str  # "yes" or "no"
    score: float
    latency_ms: float


class GeminiClient:
    def __init__(self, timeout_ms: int = 300, retries: int = 1) -> None:
        self.timeout_ms = timeout_ms
        self.retries = retries
        self._api_key = os.getenv("GEMINI_API_KEY")
        self._available = bool(self._api_key)

    def is_available(self) -> bool:
        return self._available

    def infer(self, image: np.ndarray) -> GeminiResult:
        if not self._available:
            # Fallback deterministic result for missing key
            mean_val = float(image.mean()) if image.size > 0 else 0.0
            score = min(1.0, max(0.0, (mean_val / 255.0)))
            label = "yes" if score > 0.5 else "no"
            return GeminiResult(label=label, score=score, latency_ms=1.0)

        # Placeholder synchronous call structure. In production, call Gemini SDK.
        attempts = 0
        last_err: Optional[Exception] = None
        while attempts <= self.retries:
            attempts += 1
            start = time.time()
            try:
                # Encode image to PNG base64
                import cv2  # lazy import

                success, buf = cv2.imencode(".png", image)
                if not success:
                    raise RuntimeError("Image encoding failed")
                b64 = base64.b64encode(buf.tobytes()).decode("ascii")
                # Simulate network call within timeout
                simulated_ms = min(self.timeout_ms - 1, 50)
                time.sleep(simulated_ms / 1000.0)
                # Fake result for skeleton
                mean_val = float(image.mean()) if image.size > 0 else 0.0
                score = min(1.0, max(0.0, (mean_val / 255.0)))
                label = "yes" if score > 0.5 else "no"
                latency_ms = (time.time() - start) * 1000.0
                return GeminiResult(label=label, score=score, latency_ms=latency_ms)
            except Exception as e:
                last_err = e
                if (time.time() - start) * 1000.0 > self.timeout_ms or attempts > self.retries:
                    break
        if last_err is not None:
            raise last_err
        raise TimeoutError("Gemini inference timeout")

