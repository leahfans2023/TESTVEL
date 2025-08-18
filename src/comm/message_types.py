"""
通讯消息类型定义
定义各种通讯协议使用的消息格式
"""

from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional, List
from enum import Enum
import time
import json


class InspectionStatus(Enum):
    """检测状态枚举"""
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    UNKNOWN = "UNKNOWN"


class SystemState(Enum):
    """系统状态枚举"""
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    ERROR = "ERROR"
    MAINTENANCE = "MAINTENANCE"


@dataclass
class InspectionResult:
    """检测结果消息"""
    # 基本结果
    result: InspectionStatus
    confidence: float
    timestamp: float
    
    # 标识信息
    sequence_id: int
    batch_id: Optional[str] = None
    product_id: Optional[str] = None
    
    # 处理时间
    total_time_ms: float = 0.0
    camera_time_ms: float = 0.0
    ai_time_ms: float = 0.0
    
    # 错误信息
    error_code: int = 0
    error_message: Optional[str] = None
    
    # 图像信息
    image_path: Optional[str] = None
    image_hash: Optional[str] = None
    
    # 质量指标
    image_quality_score: float = 0.0
    defect_types: List[str] = None
    
    def __post_init__(self):
        if self.defect_types is None:
            self.defect_types = []
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return asdict(self)
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'InspectionResult':
        """从字典创建实例"""
        # 处理枚举类型
        if isinstance(data.get('result'), str):
            data['result'] = InspectionStatus(data['result'])
        
        return cls(**data)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'InspectionResult':
        """从JSON字符串创建实例"""
        data = json.loads(json_str)
        return cls.from_dict(data)
    
    def is_pass(self) -> bool:
        """判断是否通过"""
        return self.result == InspectionStatus.PASS
    
    def is_fail(self) -> bool:
        """判断是否失败"""
        return self.result == InspectionStatus.FAIL
    
    def is_error(self) -> bool:
        """判断是否错误"""
        return self.result == InspectionStatus.ERROR
    
    def get_modbus_values(self) -> Dict[str, int]:
        """获取Modbus寄存器值"""
        return {
            "result_pass": 1 if self.is_pass() else 0,
            "result_fail": 1 if self.is_fail() else 0,
            "score_x1000": int(self.confidence * 1000),
            "error_code": self.error_code,
            "cycle_time_ms": int(self.total_time_ms),
            "sequence_id": self.sequence_id
        }
    
    def get_s7_values(self) -> Dict[str, Any]:
        """获取S7 PLC值"""
        return {
            "result_pass": self.is_pass(),
            "result_fail": self.is_fail(),
            "score_x1000": int(self.confidence * 1000),
            "error_code": self.error_code,
            "cycle_time_ms": int(self.total_time_ms),
            "sequence_id": self.sequence_id
        }


@dataclass
class SystemStatus:
    """系统状态消息"""
    # 系统状态
    state: SystemState
    timestamp: float
    uptime_seconds: float
    
    # 组件状态
    camera_connected: bool = False
    light_connected: bool = False
    ai_available: bool = False
    
    # 性能指标
    total_inspections: int = 0
    pass_count: int = 0
    fail_count: int = 0
    error_count: int = 0
    
    # 实时指标
    current_fps: float = 0.0
    average_cycle_time_ms: float = 0.0
    cpu_usage: float = 0.0
    memory_usage: float = 0.0
    
    # 错误信息
    active_errors: List[int] = None
    last_error_message: Optional[str] = None
    
    # 心跳计数
    heartbeat: int = 0
    
    def __post_init__(self):
        if self.active_errors is None:
            self.active_errors = []
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return asdict(self)
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SystemStatus':
        """从字典创建实例"""
        # 处理枚举类型
        if isinstance(data.get('state'), str):
            data['state'] = SystemState(data['state'])
        
        return cls(**data)
    
    def get_pass_rate(self) -> float:
        """获取通过率"""
        if self.total_inspections == 0:
            return 0.0
        return self.pass_count / self.total_inspections
    
    def get_error_rate(self) -> float:
        """获取错误率"""
        if self.total_inspections == 0:
            return 0.0
        return self.error_count / self.total_inspections
    
    def is_healthy(self) -> bool:
        """判断系统是否健康"""
        return (
            self.state in [SystemState.IDLE, SystemState.RUNNING] and
            self.camera_connected and
            self.light_connected and
            self.ai_available and
            len(self.active_errors) == 0
        )
    
    def get_modbus_values(self) -> Dict[str, int]:
        """获取Modbus寄存器值"""
        return {
            "system_ready": 1 if self.is_healthy() else 0,
            "system_error": 1 if self.state == SystemState.ERROR else 0,
            "camera_connected": 1 if self.camera_connected else 0,
            "light_connected": 1 if self.light_connected else 0,
            "ai_available": 1 if self.ai_available else 0,
            "heartbeat": self.heartbeat,
            "total_inspections": self.total_inspections,
            "pass_count": self.pass_count,
            "fail_count": self.fail_count,
            "error_count": self.error_count
        }
    
    def get_s7_values(self) -> Dict[str, Any]:
        """获取S7 PLC值"""
        return {
            "system_ready": self.is_healthy(),
            "system_error": self.state == SystemState.ERROR,
            "camera_connected": self.camera_connected,
            "light_connected": self.light_connected,
            "ai_available": self.ai_available,
            "heartbeat": self.heartbeat,
            "total_inspections": self.total_inspections,
            "pass_count": self.pass_count,
            "fail_count": self.fail_count
        }


@dataclass
class TCPMessage:
    """TCP消息格式"""
    message_type: str  # "inspection_result", "system_status", "command", "response"
    timestamp: float
    data: Dict[str, Any]
    sequence_id: Optional[int] = None
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(asdict(self), ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'TCPMessage':
        """从JSON字符串创建实例"""
        data = json.loads(json_str)
        return cls(**data)
    
    @classmethod
    def create_inspection_result(cls, result: InspectionResult) -> 'TCPMessage':
        """创建检测结果消息"""
        return cls(
            message_type="inspection_result",
            timestamp=time.time(),
            data=result.to_dict(),
            sequence_id=result.sequence_id
        )
    
    @classmethod
    def create_system_status(cls, status: SystemStatus) -> 'TCPMessage':
        """创建系统状态消息"""
        return cls(
            message_type="system_status",
            timestamp=time.time(),
            data=status.to_dict()
        )
    
    @classmethod
    def create_response(cls, success: bool, message: str = "", data: Dict[str, Any] = None) -> 'TCPMessage':
        """创建响应消息"""
        return cls(
            message_type="response",
            timestamp=time.time(),
            data={
                "success": success,
                "message": message,
                "data": data or {}
            }
        )


@dataclass
class CommandMessage:
    """命令消息"""
    command: str  # "start", "stop", "pause", "reset", "get_status", "set_parameter"
    parameters: Dict[str, Any] = None
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()
        if self.parameters is None:
            self.parameters = {}
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return asdict(self)
    
    def to_json(self) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'CommandMessage':
        """从JSON字符串创建实例"""
        data = json.loads(json_str)
        return cls(**data)