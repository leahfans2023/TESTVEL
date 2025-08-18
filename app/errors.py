from enum import IntEnum
from dataclasses import dataclass


class ErrorCode(IntEnum):
    OK = 0

    CAMERA_CONNECT_TIMEOUT = 1001
    CAMERA_GRAB_TIMEOUT = 1002
    CAMERA_DROPPED_FRAMES = 1003
    CAMERA_HEARTBEAT_LOST = 1004

    LIGHT_CONNECT_TIMEOUT = 1010
    LIGHT_SET_TIMEOUT = 1011
    LIGHT_PROTOCOL_ERROR = 1012

    AI_TIMEOUT = 1020
    AI_UNAVAILABLE = 1021
    AI_LOW_CONFIDENCE = 1022

    COMM_TCP_SEND_FAIL = 1030
    MODBUS_WRITE_FAIL = 1031
    S7_WRITE_FAIL = 1032

    CONFIG_INVALID = 1090
    RESOURCE_BUSY = 1091
    UNKNOWN = 1099


ERROR_DESCRIPTIONS = {
    ErrorCode.OK: "OK",
    ErrorCode.CAMERA_CONNECT_TIMEOUT: "Camera connection timeout",
    ErrorCode.CAMERA_GRAB_TIMEOUT: "Camera grab timeout",
    ErrorCode.CAMERA_DROPPED_FRAMES: "Camera dropped frames",
    ErrorCode.CAMERA_HEARTBEAT_LOST: "Camera heartbeat lost",
    ErrorCode.LIGHT_CONNECT_TIMEOUT: "Light controller connection timeout",
    ErrorCode.LIGHT_SET_TIMEOUT: "Light controller set timeout",
    ErrorCode.LIGHT_PROTOCOL_ERROR: "Light controller protocol error",
    ErrorCode.AI_TIMEOUT: "AI inference timeout",
    ErrorCode.AI_UNAVAILABLE: "AI service unavailable",
    ErrorCode.AI_LOW_CONFIDENCE: "AI low confidence",
    ErrorCode.COMM_TCP_SEND_FAIL: "TCP send failure",
    ErrorCode.MODBUS_WRITE_FAIL: "Modbus write failure",
    ErrorCode.S7_WRITE_FAIL: "S7 write failure",
    ErrorCode.CONFIG_INVALID: "Configuration invalid",
    ErrorCode.RESOURCE_BUSY: "Resource busy",
    ErrorCode.UNKNOWN: "Unknown error",
}


@dataclass
class PipelineError(Exception):
    code: ErrorCode
    message: str

    def __str__(self) -> str:
        return f"{self.code} - {self.message}"


def exception_to_error_code(exc: Exception) -> ErrorCode:
    if isinstance(exc, PipelineError):
        return exc.code
    return ErrorCode.UNKNOWN
