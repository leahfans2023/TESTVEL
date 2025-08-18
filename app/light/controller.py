from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class ChannelState:
    intensity: int = 0
    pulse_us: int = 0


class LightController:
    def __init__(self, endpoint: str, timeout_s: float = 0.2):
        self._endpoint = endpoint  # e.g. tcp://127.0.0.1:4000
        self._timeout_s = timeout_s
        self._connected = False
        self._lock = threading.Lock()
        self._channels: Dict[int, ChannelState] = {}

    def connect(self) -> bool:
        # Mock connect: mark as connected
        with self._lock:
            self._connected = True
        return True

    def close(self) -> None:
        with self._lock:
            self._connected = False

    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def set_channel(self, ch: int, intensity: int, pulse_us: int, retries: int = 1) -> bool:
        for _ in range(max(1, retries + 1)):
            with self._lock:
                if not self._connected:
                    self._connected = True  # auto-reconnect in mock
                # simulate latency
                time.sleep(min(self._timeout_s * 0.25, 0.02))
                self._channels.setdefault(ch, ChannelState())
                self._channels[ch].intensity = max(0, min(100, intensity))
                self._channels[ch].pulse_us = max(0, pulse_us)
                return True
        return False

    def pre_expose(self) -> None:
        # Hook for strobe before shot
        pass

    def post_expose(self) -> None:
        # Hook to turn off if needed
        pass

    def state(self) -> Dict[int, ChannelState]:
        with self._lock:
            return {k: ChannelState(v.intensity, v.pulse_us) for k, v in self._channels.items()}