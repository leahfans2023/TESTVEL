from __future__ import annotations

import threading
from typing import Dict

from pymodbus.datastore import ModbusServerContext, ModbusSlaveContext, ModbusSequentialDataBlock
from pymodbus.server import StartTcpServer


class ModbusMapping:
    def __init__(self):
        # Coils (0xxxx) and Holding registers (4xxxx)
        self.coils = ModbusSequentialDataBlock(1, [0] * 10)
        self.holding = ModbusSequentialDataBlock(1, [0] * 100)
        self.context = ModbusServerContext(
            slaves=ModbusSlaveContext(di=self.coils, co=self.coils, hr=self.holding, ir=self.holding),
            single=True,
        )


class ModbusServer:
    def __init__(self, host: str, port: int):
        self._host = host
        self._port = port
        self._map = ModbusMapping()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        StartTcpServer(self._map.context, address=(self._host, self._port), defer_start=False)

    def set_result(self, passed: bool, score_x1000: int, error_code: int, heartbeat: int) -> None:
        # coils: 1 pass, 2 fail
        self._map.coils.setValues(1, [1 if passed else 0])
        self._map.coils.setValues(2, [0 if passed else 1])
        # holdings
        self._map.holding.setValues(10, [heartbeat])
        self._map.holding.setValues(1, [score_x1000])
        self._map.holding.setValues(2, [error_code])