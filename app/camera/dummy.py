from __future__ import annotations

import time
from typing import Optional, Tuple

import numpy as np

from .base import CameraBase, Frame


class DummyCamera(CameraBase):
    def __init__(self, width: int = 1280, height: int = 1024, pixel_format: str = "Mono8") -> None:
        super().__init__()
        self.width = width
        self.height = height
        self.pixel_format = pixel_format
        self._exposure_us = 8000
        self._gain_db = 6.0
        self._roi = (0, 0, width, height)
        self._trigger_mode = "Software"

    def connect(self, timeout_s: float = 1.0) -> None:
        time.sleep(min(0.01, timeout_s))
        self._connected = True
        self._last_heartbeat = time.time()

    def configure(self, *, exposure_us: int, gain_db: float, roi: Tuple[int, int, int, int], pixel_format: str, trigger_mode: str) -> None:
        self._exposure_us = exposure_us
        self._gain_db = gain_db
        self._roi = roi
        self.pixel_format = pixel_format
        self._trigger_mode = trigger_mode

    def grab(self, timeout_s: float) -> Optional[Frame]:
        if not self._connected or not self._running:
            return None
        start = time.time()
        # simulate exposure time
        time.sleep(min(timeout_s, max(0.0, self._exposure_us / 1_000_000.0)))
        w = max(8, self._roi[2])
        h = max(8, self._roi[3])
        # synthetic gradient + noise; brighter if exposure higher
        base = np.linspace(0, 255, w, dtype=np.float32)
        image = np.tile(base, (h, 1))
        image += np.random.normal(0, 10.0, size=(h, w))
        image = image * (0.3 + min(1.5, self._exposure_us / 8000.0))
        image = np.clip(image, 0, 255).astype(np.uint8)
        self._frame_counter += 1
        self._last_heartbeat = time.time()
        elapsed = time.time() - start
        if elapsed > timeout_s:
            self._dropped_frames += 1
            return None
        return Frame(image=image, timestamp_ns=time.time_ns())
