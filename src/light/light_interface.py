"""
光源控制接口抽象基类
定义所有光源控制器必须遵循的接口规范
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum
import asyncio


class LightStatus(Enum):
    """光源状态枚举"""
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"
    ACTIVE = "active"
    ERROR = "error"


class TriggerMode(Enum):
    """触发模式枚举"""
    MANUAL = "manual"
    EXTERNAL = "external"
    SOFTWARE = "software"


@dataclass
class ChannelConfig:
    """光源通道配置"""
    channel: int
    name: str = ""
    intensity: int = 50  # 0-100%
    pulse_width_us: int = 5000  # 脉冲宽度（微秒）
    trigger_delay_us: int = 0  # 触发延迟（微秒）
    enabled: bool = True
    max_intensity: int = 100
    min_intensity: int = 0


@dataclass
class LightConfig:
    """光源控制器配置"""
    controller_model: str = "Generic"
    protocol: str = "TCP"  # TCP, Serial
    endpoint: str = "tcp://192.168.1.20:4000"
    timeout_ms: int = 1000
    retry_attempts: int = 2
    retry_delay_ms: int = 500
    
    # 通道配置
    channels: List[ChannelConfig] = None
    
    # 时序配置
    pre_trigger_on_time_ms: int = 10
    post_trigger_off_time_ms: int = 5
    
    # 备用配置
    fallback_intensity: int = 50
    
    def __post_init__(self):
        if self.channels is None:
            self.channels = []


@dataclass
class LightInfo:
    """光源控制器信息"""
    controller_id: str
    model: str
    firmware_version: str
    serial_number: str
    channel_count: int
    protocol: str
    endpoint: str


@dataclass
class ChannelStatus:
    """通道状态"""
    channel: int
    name: str
    intensity: int
    is_on: bool
    temperature: float = 0.0
    current_ma: float = 0.0
    voltage_v: float = 0.0
    error_code: int = 0


@dataclass
class LightStats:
    """光源统计信息"""
    total_triggers: int = 0
    successful_triggers: int = 0
    failed_triggers: int = 0
    total_on_time_hours: float = 0.0
    last_error: Optional[str] = None
    uptime_seconds: float = 0.0


class LightInterface(ABC):
    """光源控制接口抽象基类"""
    
    def __init__(self, config: LightConfig):
        self.config = config
        self.status = LightStatus.DISCONNECTED
        self.info: Optional[LightInfo] = None
        self.stats = LightStats()
        self.channel_status: Dict[int, ChannelStatus] = {}
        self._is_connected = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """
        连接光源控制器
        
        Returns:
            bool: 连接成功返回True
        """
        pass
    
    @abstractmethod
    async def disconnect(self) -> bool:
        """
        断开光源控制器连接
        
        Returns:
            bool: 断开成功返回True
        """
        pass
    
    @abstractmethod
    async def set_channel_intensity(self, channel: int, intensity: int) -> bool:
        """
        设置通道亮度
        
        Args:
            channel: 通道号
            intensity: 亮度值 (0-100)
            
        Returns:
            bool: 设置成功返回True
        """
        pass
    
    @abstractmethod
    async def get_channel_intensity(self, channel: int) -> Optional[int]:
        """
        获取通道亮度
        
        Args:
            channel: 通道号
            
        Returns:
            Optional[int]: 亮度值，失败返回None
        """
        pass
    
    @abstractmethod
    async def turn_on_channel(self, channel: int) -> bool:
        """
        打开通道
        
        Args:
            channel: 通道号
            
        Returns:
            bool: 操作成功返回True
        """
        pass
    
    @abstractmethod
    async def turn_off_channel(self, channel: int) -> bool:
        """
        关闭通道
        
        Args:
            channel: 通道号
            
        Returns:
            bool: 操作成功返回True
        """
        pass
    
    @abstractmethod
    async def turn_on_all_channels(self) -> bool:
        """
        打开所有通道
        
        Returns:
            bool: 操作成功返回True
        """
        pass
    
    @abstractmethod
    async def turn_off_all_channels(self) -> bool:
        """
        关闭所有通道
        
        Returns:
            bool: 操作成功返回True
        """
        pass
    
    @abstractmethod
    async def trigger_pulse(self, channel: int, pulse_width_us: Optional[int] = None) -> bool:
        """
        触发脉冲
        
        Args:
            channel: 通道号
            pulse_width_us: 脉冲宽度（微秒），None使用配置值
            
        Returns:
            bool: 触发成功返回True
        """
        pass
    
    @abstractmethod
    async def set_trigger_mode(self, channel: int, mode: TriggerMode) -> bool:
        """
        设置触发模式
        
        Args:
            channel: 通道号
            mode: 触发模式
            
        Returns:
            bool: 设置成功返回True
        """
        pass
    
    @abstractmethod
    async def get_channel_status(self, channel: int) -> Optional[ChannelStatus]:
        """
        获取通道状态
        
        Args:
            channel: 通道号
            
        Returns:
            Optional[ChannelStatus]: 通道状态，失败返回None
        """
        pass
    
    @abstractmethod
    async def get_all_channel_status(self) -> Dict[int, ChannelStatus]:
        """
        获取所有通道状态
        
        Returns:
            Dict[int, ChannelStatus]: 所有通道状态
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
        return self._is_connected
    
    def get_status(self) -> LightStatus:
        """获取当前状态"""
        return self.status
    
    def get_info(self) -> Optional[LightInfo]:
        """获取控制器信息"""
        return self.info
    
    def get_stats(self) -> LightStats:
        """获取统计信息"""
        return self.stats
    
    def get_channel_config(self, channel: int) -> Optional[ChannelConfig]:
        """获取通道配置"""
        for ch_config in self.config.channels:
            if ch_config.channel == channel:
                return ch_config
        return None
    
    def update_channel_config(self, channel: int, **kwargs) -> bool:
        """更新通道配置"""
        for ch_config in self.config.channels:
            if ch_config.channel == channel:
                for key, value in kwargs.items():
                    if hasattr(ch_config, key):
                        setattr(ch_config, key, value)
                return True
        return False
    
    async def lighting_sequence(self, pre_delay_ms: int = 0, post_delay_ms: int = 0) -> bool:
        """
        执行光照序列：预延迟 -> 开灯 -> 拍照时间 -> 关灯 -> 后延迟
        
        Args:
            pre_delay_ms: 开灯前延迟时间
            post_delay_ms: 关灯后延迟时间
            
        Returns:
            bool: 序列执行成功返回True
        """
        try:
            # 预延迟
            if pre_delay_ms > 0:
                await asyncio.sleep(pre_delay_ms / 1000.0)
            
            # 打开所有启用的通道
            success = await self.turn_on_all_channels()
            if not success:
                return False
            
            # 等待稳定时间
            await asyncio.sleep(self.config.pre_trigger_on_time_ms / 1000.0)
            
            return True
            
        except Exception as e:
            self.stats.last_error = str(e)
            return False
    
    async def finish_lighting_sequence(self) -> bool:
        """
        完成光照序列：关灯 -> 后延迟
        
        Returns:
            bool: 序列完成成功返回True
        """
        try:
            # 等待后延迟时间
            await asyncio.sleep(self.config.post_trigger_off_time_ms / 1000.0)
            
            # 关闭所有通道
            success = await self.turn_off_all_channels()
            
            return success
            
        except Exception as e:
            self.stats.last_error = str(e)
            return False