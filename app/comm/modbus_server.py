from __future__ import annotations

import threading
from typing import Optional

try:
    from pymodbus.datastore import ModbusSequentialDataBlock
    from pymodbus.datastore import ModbusServerContext, ModbusSlaveContext
    from pymodbus.server import StartTcpServer
except Exception:  # pragma: no cover - optional dep
    ModbusSequentialDataBlock = None  # type: ignore
    ModbusServerContext = None  # type: ignore
    ModbusSlaveContext = None  # type: ignore
    StartTcpServer = None  # type: ignore


class ModbusServer:
    def __init__(self, port: int = 1502) -> None:
        self.port = port
        self._thread: Optional[threading.Thread] = None
        self._context = None
        self.available = all([ModbusSequentialDataBlock, ModbusServerContext, ModbusSlaveContext, StartTcpServer])

    def start(self) -> None:
        if not self.available:
            return
        store = ModbusSlaveContext(
            di=ModbusSequentialDataBlock(0, [0] * 100),
            co=ModbusSequentialDataBlock(0, [0] * 100),
            hr=ModbusSequentialDataBlock(0, [0] * 100),
            ir=ModbusSequentialDataBlock(0, [0] * 100),
            zero_mode=True,
        )
        self._context = ModbusServerContext(slaves=store, single=True)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        if not self.available:
            return
        StartTcpServer(context=self._context, address=("0.0.0.0", self.port), defer_start=False)

    # mapping helpers
    def set_result(self, passed: bool, score_x1000: int, error_code: int, heartbeat: int) -> None:
        if not self._context:
            return
        # Coils
        self._context[0x00].setValues(1, 0, [1 if passed else 0])
        self._context[0x00].setValues(1, 1, [0 if passed else 1])
        # Holding registers
        self._context[0x00].setValues(3, 0, [score_x1000])
        self._context[0x00].setValues(3, 1, [error_code])
        self._context[0x00].setValues(3, 9, [heartbeat])
