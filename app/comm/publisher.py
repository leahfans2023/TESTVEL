from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

from ..config import CommConfig
from ..errors import ErrorCode
from .modbus_server import ModbusServer
from .s7_client import S7Client
from .tcp_json import TcpJsonClient, TcpJsonServer


class ResultPublisher:
    def __init__(self, cfg: CommConfig) -> None:
        self.cfg = cfg
        self._tcp_server: Optional[TcpJsonServer] = None
        self._tcp_client: Optional[TcpJsonClient] = None
        self._modbus: Optional[ModbusServer] = None
        self._s7: Optional[S7Client] = None
        self._lock = threading.RLock()
        self._last_payload: Dict[str, Any] = {}

    def start(self) -> None:
        # TCP
        if self.cfg.tcp.mode == "server" and self.cfg.tcp.bind:
            self._tcp_server = TcpJsonServer(self.cfg.tcp.bind)
            self._tcp_server.on_message = self._on_tcp_message
            self._tcp_server.start()
        elif self.cfg.tcp.mode == "client" and self.cfg.tcp.target:
            self._tcp_client = TcpJsonClient(self.cfg.tcp.target)
        # Modbus
        self._modbus = ModbusServer(port=self.cfg.modbus.port)
        self._modbus.start()
        # S7
        self._s7 = S7Client(
            plc_ip=self.cfg.s7.plc_ip,
            rack=self.cfg.s7.rack,
            slot=self.cfg.s7.slot,
            db_no=self.cfg.s7.db_no,
        )
        self._s7.connect()

    def stop(self) -> None:
        # No long-running threads to stop besides servers; they will die with process
        pass

    def _on_tcp_message(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        if msg.get("type") == "get_last":
            with self._lock:
                return {"ok": True, "data": self._last_payload}
        return {"ok": True}

    def publish(self, *, passed: bool, score: float, error_code: ErrorCode, heartbeat: int) -> None:
        payload = {
            "type": "inspection_result",
            "timestamp_ms": int(time.time() * 1000),
            "result": {
                "pass": bool(passed),
                "fail": (not passed),
                "score": float(score),
                "score_x1000": int(round(score * 1000.0)),
                "error_code": int(error_code),
                "heartbeat": int(heartbeat),
            },
        }
        with self._lock:
            self._last_payload = payload
        # TCP
        if self._tcp_client is not None:
            self._tcp_client.send(payload.get("result", {}), timeout_s=0.1)
        # Modbus mapping: coils 00001 pass, 00002 fail; holding 40001 scoreX1000; 40002 error; 40010 heartbeat
        if self._modbus is not None:
            self._modbus.set_result(
                passed=passed,
                score_x1000=int(round(score * 1000.0)),
                error_code=int(error_code),
                heartbeat=int(heartbeat),
            )
        # S7 mapping
        if self._s7 is not None:
            try:
                self._s7.write_result(
                    passed=passed,
                    score_x1000=int(round(score * 1000.0)),
                    error_code=int(error_code),
                    heartbeat=int(heartbeat),
                )
            except Exception:
                # ignore S7 errors in skeleton
                pass

