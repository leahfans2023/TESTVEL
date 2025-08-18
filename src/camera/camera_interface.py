"""
相机接口抽象基类
定义所有相机实现必须遵循的接口规范
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, Tuple, List
from dataclasses import dataclass
from enum import Enum
import numpy as np


class CameraStatus(Enum):
    """相机状态枚举"""
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"
    ACQUIRING = "acquiring"
    ERROR = "error"


class TriggerMode(Enum):
    """触发模式枚举"""
    SOFTWARE = "software"
    HARDWARE = "hardware"
    CONTINUOUS = "continuous"


@dataclass
class CameraConfig:
    """相机配置参数"""
    # 连接参数
    interface: str = "GigE"  # GigE, USB
    ip: Optional[str] = None
    port: int = 3956
    timeout_ms: int = 5000
    
    # 图像参数
    exposure_us: int = 8000
    gain_db: float = 6.0
    gamma: float = 1.0
    pixel_format: str = "Mono8"
    
    # ROI参数
    roi_x: int = 0
    roi_y: int = 0
    roi_width: int = 1920
    roi_height: int = 1080
    
    # 触发参数
    trigger_mode: TriggerMode = TriggerMode.SOFTWARE
    trigger_source: str = "Line1"
    trigger_activation: str = "RisingEdge"
    trigger_delay_us: int = 0
    
    # 采集参数
    frame_rate: float = 30.0
    burst_count: int = 1
    continuous: bool = False


@dataclass
class CameraInfo:
    """相机信息"""
    device_id: str
    model: str
    serial_number: str
    firmware_version: str
    interface: str
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None


@dataclass
class FrameData:
    """帧数据结构"""
    image: np.ndarray
    timestamp: float
    frame_id: int
    width: int
    height: int
    pixel_format: str
    exposure_time: float
    gain: float


@dataclass
class CameraStats:
    """相机统计信息"""
    frames_captured: int = 0
    frames_dropped: int = 0
    fps_actual: float = 0.0
    temperature: float = 0.0
    last_error: Optional[str] = None
    uptime_seconds: float = 0.0


class CameraInterface(ABC):
    """相机接口抽象基类"""
    
    def __init__(self, config: CameraConfig):
        self.config = config
        self.status = CameraStatus.DISCONNECTED
        self.info: Optional[CameraInfo] = None
        self.stats = CameraStats()
        self._is_acquiring = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """
        连接相机
        
        Returns:
            bool: 连接成功返回True
        """
        pass
    
    @abstractmethod
    async def disconnect(self) -> bool:
        """
        断开相机连接
        
        Returns:
            bool: 断开成功返回True
        """
        pass
    
    @abstractmethod
    async def configure(self, config: CameraConfig) -> bool:
        """
        配置相机参数
        
        Args:
            config: 相机配置参数
            
        Returns:
            bool: 配置成功返回True
        """
        pass
    
    @abstractmethod
    async def start_acquisition(self) -> bool:
        """
        开始图像采集
        
        Returns:
            bool: 启动成功返回True
        """
        pass
    
    @abstractmethod
    async def stop_acquisition(self) -> bool:
        """
        停止图像采集
        
        Returns:
            bool: 停止成功返回True
        """
        pass
    
    @abstractmethod
    async def grab_frame(self, timeout_ms: Optional[int] = None) -> Optional[FrameData]:
        """
        抓取一帧图像
        
        Args:
            timeout_ms: 超时时间(毫秒)，None使用默认超时
            
        Returns:
            Optional[FrameData]: 成功返回帧数据，失败返回None
        """
        pass
    
    @abstractmethod
    async def trigger_software(self) -> bool:
        """
        软件触发
        
        Returns:
            bool: 触发成功返回True
        """
        pass
    
    @abstractmethod
    async def get_parameter(self, param_name: str) -> Any:
        """
        获取相机参数
        
        Args:
            param_name: 参数名称
            
        Returns:
            Any: 参数值
        """
        pass
    
    @abstractmethod
    async def set_parameter(self, param_name: str, value: Any) -> bool:
        """
        设置相机参数
        
        Args:
            param_name: 参数名称
            value: 参数值
            
        Returns:
            bool: 设置成功返回True
        """
        pass
    
    @abstractmethod
    async def get_available_devices(self) -> List[CameraInfo]:
        """
        获取可用设备列表
        
        Returns:
            List[CameraInfo]: 设备信息列表
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """
        健康检查
        
        Returns:
            Dict[str, Any]: 健康状态信息
        """
        pass
    
    # 通用方法
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.status in [CameraStatus.CONNECTED, CameraStatus.ACQUIRING]
    
    def is_acquiring(self) -> bool:
        """检查是否正在采集"""
        return self.status == CameraStatus.ACQUIRING
    
    def get_status(self) -> CameraStatus:
        """获取当前状态"""
        return self.status
    
    def get_info(self) -> Optional[CameraInfo]:
        """获取相机信息"""
        return self.info
    
    def get_stats(self) -> CameraStats:
        """获取统计信息"""
        return self.stats
    
    def update_config(self, **kwargs) -> None:
        """更新配置参数"""
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)