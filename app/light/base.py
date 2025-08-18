from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass
class LightChannelState:
    intensity: int
    pulse_us: int


class LightBase:
    def __init__(self) -> None:
        self.connected = False
        self.channels: Dict[int, LightChannelState] = {}

    def connect(self, timeout_s: float = 1.0) -> None:
        raise NotImplementedError

    def disconnect(self) -> None:
        self.connected = False

    def set_channel(self, ch: int, *, intensity: int, pulse_us: int) -> None:
        raise NotImplementedError

    def arm_for_capture(self) -> None:
        pass

    def flash(self) -> None:
        pass

    def safe_fallback(self) -> None:
        # revert to a conservative brightness if controller has issues
        for ch in list(self.channels.keys()):
            self.channels[ch] = LightChannelState(intensity=30, pulse_us=3000)
