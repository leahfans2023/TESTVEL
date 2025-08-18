from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class Frame:
    image: np.ndarray
    timestamp_ns: int


class CameraBase:
    def __init__(self) -> None:
        self._connected = False
        self._running = False
        self._last_heartbeat = 0.0
        self._lock = threading.RLock()
        self._dropped_frames = 0
        self._frame_counter = 0

    def connect(self, timeout_s: float = 3.0) -> None:
        raise NotImplementedError

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False
            self._running = False

    def start(self) -> None:
        with self._lock:
            self._running = True

    def stop(self) -> None:
        with self._lock:
            self._running = False

    def configure(self, *, exposure_us: int, gain_db: float, roi: Tuple[int, int, int, int], pixel_format: str, trigger_mode: str) -> None:
        raise NotImplementedError

    def grab(self, timeout_s: float) -> Optional[Frame]:
        raise NotImplementedError

    def heartbeat_ok(self, heartbeat_ms: int) -> bool:
        with self._lock:
            now = time.time()
            return (now - self._last_heartbeat) * 1000.0 <= heartbeat_ms

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "connected": self._connected,
                "running": self._running,
                "dropped_frames": self._dropped_frames,
                "frame_counter": self._frame_counter,
            }
