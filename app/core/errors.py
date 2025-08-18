from __future__ import annotations

from enum import IntEnum
from typing import Dict


class ErrorCode(IntEnum):
    OK = 0
    CAMERA_INIT_FAILED = 1001
    CAMERA_GRAB_TIMEOUT = 1002
    CAMERA_DISCONNECTED = 1003

    LIGHT_CONNECT_FAILED = 2001
    LIGHT_COMMAND_TIMEOUT = 2002

    AI_TIMEOUT = 3001
    AI_INFERENCE_FAILED = 3002

    COMMS_TCP_SEND_FAILED = 4001
    COMMS_MODBUS_ERROR = 4002
    COMMS_S7_ERROR = 4003

    CONFIG_INVALID = 5001

    INTERNAL_ERROR = 9000


ERROR_MESSAGES: Dict[ErrorCode, str] = {
    ErrorCode.OK: "OK",
    ErrorCode.CAMERA_INIT_FAILED: "Camera initialization failed",
    ErrorCode.CAMERA_GRAB_TIMEOUT: "Camera grab timeout",
    ErrorCode.CAMERA_DISCONNECTED: "Camera disconnected",
    ErrorCode.LIGHT_CONNECT_FAILED: "Light controller connection failed",
    ErrorCode.LIGHT_COMMAND_TIMEOUT: "Light controller command timeout",
    ErrorCode.AI_TIMEOUT: "AI inference timeout",
    ErrorCode.AI_INFERENCE_FAILED: "AI inference failed",
    ErrorCode.COMMS_TCP_SEND_FAILED: "TCP send failed",
    ErrorCode.COMMS_MODBUS_ERROR: "Modbus communication error",
    ErrorCode.COMMS_S7_ERROR: "S7 communication error",
    ErrorCode.CONFIG_INVALID: "Invalid configuration",
    ErrorCode.INTERNAL_ERROR: "Internal error",
}


def error_message(code: ErrorCode) -> str:
    return ERROR_MESSAGES.get(code, "Unknown error")