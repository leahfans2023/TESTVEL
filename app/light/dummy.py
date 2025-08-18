from __future__ import annotations

import time

from .base import LightBase, LightChannelState


class DummyLight(LightBase):
    def connect(self, timeout_s: float = 0.5) -> None:
        time.sleep(min(0.02, timeout_s))
        self.connected = True

    def set_channel(self, ch: int, *, intensity: int, pulse_us: int) -> None:
        self.channels[ch] = LightChannelState(intensity=intensity, pulse_us=pulse_us)

    def arm_for_capture(self) -> None:
        # prepare strobe
        pass

    def flash(self) -> None:
        # emulate strobe
        time.sleep(0.001)
