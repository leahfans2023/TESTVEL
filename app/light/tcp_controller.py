from __future__ import annotations

import socket
import time
from typing import Optional

from .base import LightBase, LightChannelState


class TcpLightController(LightBase):
    def __init__(self, host: str, port: int, timeout_s: float = 0.5) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self.timeout_s = timeout_s
        self._sock: Optional[socket.socket] = None

    def connect(self, timeout_s: float = 0.5) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=timeout_s)
        self._sock.settimeout(self.timeout_s)
        self.connected = True

    def disconnect(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            finally:
                self._sock = None
        super().disconnect()

    def _send_cmd(self, cmd: str) -> str:
        assert self._sock is not None
        self._sock.sendall((cmd + "\n").encode("ascii"))
        data = self._sock.recv(1024)
        return data.decode("ascii").strip()

    def set_channel(self, ch: int, *, intensity: int, pulse_us: int) -> None:
        if not self.connected:
            raise RuntimeError("Light not connected")
        resp = self._send_cmd(f"SET CH={ch} INT={intensity} PULSE={pulse_us}")
        if resp != "OK":
            raise RuntimeError(f"Light protocol error: {resp}")
        self.channels[ch] = LightChannelState(intensity=intensity, pulse_us=pulse_us)

    def arm_for_capture(self) -> None:
        if self.connected:
            self._send_cmd("ARM")

    def flash(self) -> None:
        if self.connected:
            self._send_cmd("TRIG")
            time.sleep(0.0005)
