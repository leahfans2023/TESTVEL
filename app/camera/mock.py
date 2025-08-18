from __future__ import annotations

import threading
import time
from typing import Optional, Tuple, List

from .base import Camera, Frame, Image2D


class MockCamera(Camera):
    def __init__(self, width: int = 1280, height: int = 1024, frame_rate: float = 30.0):
        self._width = width
        self._height = height
        self._frame_interval = 1.0 / frame_rate
        self._running = False
        self._lock = threading.Lock()
        self._last_frame_time = 0.0
        self._dropped_frames = 0
        self._frame_counter = 0
        self._trigger_mode = "Software"
        self._roi = (0, 0, width, height)
        self._gain_db = 0.0
        self._exposure_us = 8000
        self._pixel_format = "Mono8"

    def start(self) -> None:
        with self._lock:
            self._running = True
            self._last_frame_time = time.time()

    def stop(self) -> None:
        with self._lock:
            self._running = False

    def set_params(self, exposure_us: int, gain_db: float, roi: Tuple[int, int, int, int], pixel_format: str) -> None:
        with self._lock:
            self._exposure_us = exposure_us
            self._gain_db = gain_db
            self._roi = roi
            self._pixel_format = pixel_format

    def set_trigger(self, mode: str) -> None:
        with self._lock:
            self._trigger_mode = mode

    def grab(self, timeout_ms: int) -> Optional[Frame]:
        deadline = time.time() + (timeout_ms / 1000.0)
        while time.time() < deadline:
            with self._lock:
                if not self._running:
                    return None
                now = time.time()
                if now - self._last_frame_time >= self._frame_interval:
                    self._last_frame_time = now
                    self._frame_counter += 1
                    image = self._generate_frame()
                    ts = time.time_ns()
                    return Frame(image=image, timestamp_ns=ts)
            time.sleep(0.001)
        with self._lock:
            self._dropped_frames += 1
        return None

    def _generate_frame(self) -> Image2D:
        brightness = (self._frame_counter * 5) % 256
        w = self._roi[2]
        h = self._roi[3]
        img: Image2D = [[int(brightness) for _ in range(w)] for _ in range(h)]
        size = max(10, min(w, h) // 8)
        x0 = (w - size) // 2
        y0 = (h - size) // 2
        high = min(255, brightness + 40)
        for yy in range(y0, y0 + size):
            row = img[yy]
            for xx in range(x0, x0 + size):
                row[xx] = high
        return img

    def health(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "dropped_frames": self._dropped_frames,
                "trigger_mode": self._trigger_mode,
                "roi": self._roi,
                "gain_db": self._gain_db,
                "exposure_us": self._exposure_us,
                "pixel_format": self._pixel_format,
            }