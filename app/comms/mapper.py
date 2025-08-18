from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModbusMap:
    coil_result_pass: int = 1  # 00001
    coil_result_fail: int = 2  # 00002
    holding_score_x1000: int = 1  # 40001
    holding_error_code: int = 2  # 40002
    holding_heartbeat: int = 10  # 40010


@dataclass
class S7Map:
    db_no: int = 10
    pass_bit_byte: int = 0  # DBX0.0
    pass_bit_bit: int = 0
    fail_bit_byte: int = 0  # DBX0.1
    fail_bit_bit: int = 1
    score_dbw: int = 2      # DBW2
    error_dbw: int = 4      # DBW4
    heartbeat_dbw: int = 8  # DBW8