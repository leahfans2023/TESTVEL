from __future__ import annotations

from typing import Optional

try:
    import snap7  # type: ignore
except Exception:  # pragma: no cover - optional dep
    snap7 = None


class S7Client:
    def __init__(self, plc_ip: str, rack: int, slot: int, db_no: int) -> None:
        self.plc_ip = plc_ip
        self.rack = rack
        self.slot = slot
        self.db_no = db_no
        self._client: Optional["snap7.client.Client"] = None
        self.available = snap7 is not None

    def connect(self) -> None:
        if not self.available:
            return
        self._client = snap7.client.Client()
        self._client.connect(self.plc_ip, self.rack, self.slot)

    def disconnect(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            finally:
                self._client = None

    def write_result(self, passed: bool, score_x1000: int, error_code: int, heartbeat: int) -> None:
        if self._client is None:
            return
        # DB layout:
        # DBX0.0 pass, DBX0.1 fail, DBW2 score, DBW4 error, DBW8 heartbeat
        # Read 10 bytes block then modify
        data = bytearray(self._client.db_read(self.db_no, 0, 10))
        # bits
        if passed:
            data[0] |= 0b0000_0001
            data[0] &= 0b1111_1101
        else:
            data[0] &= 0b1111_1110
            data[0] |= 0b0000_0010
        # score (Int)
        data[2:4] = score_x1000.to_bytes(2, byteorder="big", signed=True)
        data[4:6] = error_code.to_bytes(2, byteorder="big", signed=True)
        data[8:10] = heartbeat.to_bytes(2, byteorder="big", signed=True)
        self._client.db_write(self.db_no, 0, data)
