"""
TCP光源控制器实现
支持基于TCP协议的光源控制器通讯
"""

import asyncio
import time
import json
from typing import Optional, Dict, Any
from loguru import logger

from .light_interface import (
    LightInterface, LightConfig, LightInfo, ChannelStatus, 
    LightStats, LightStatus, TriggerMode
)


class TCPLightController(LightInterface):
    """TCP光源控制器实现"""
    
    def __init__(self, config: LightConfig):
        super().__init__(config)
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self._start_time = time.time()
        self._lock = asyncio.Lock()
        
        # 解析TCP端点
        self._parse_endpoint()
    
    def _parse_endpoint(self):
        """解析TCP端点配置"""
        try:
            # 支持格式: tcp://host:port 或 host:port
            endpoint = self.config.endpoint
            if endpoint.startswith('tcp://'):
                endpoint = endpoint[6:]
            
            if ':' in endpoint:
                self.host, port_str = endpoint.split(':', 1)
                self.port = int(port_str)
            else:
                self.host = endpoint
                self.port = 4000  # 默认端口
                
        except Exception as e:
            logger.error(f"Invalid TCP endpoint format: {self.config.endpoint}")
            self.host = "localhost"
            self.port = 4000
    
    async def connect(self) -> bool:
        """连接TCP光源控制器"""
        try:
            logger.info(f"Connecting to TCP light controller: {self.host}:{self.port}")
            
            # 建立TCP连接
            self.reader, self.writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.config.timeout_ms / 1000.0
            )
            
            # 发送握手命令
            handshake_success = await self._send_handshake()
            if not handshake_success:
                await self.disconnect()
                return False
            
            # 获取控制器信息
            await self._get_controller_info()
            
            # 初始化通道状态
            await self._initialize_channels()
            
            self._is_connected = True
            self.status = LightStatus.CONNECTED
            self._start_time = time.time()
            
            logger.info(f"Successfully connected to TCP light controller")
            return True
            
        except asyncio.TimeoutError:
            logger.error("TCP light controller connection timeout")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to TCP light controller: {e}")
            return False
    
    async def disconnect(self) -> bool:
        """断开TCP光源控制器连接"""
        try:
            if self.writer:
                # 关闭所有通道
                await self.turn_off_all_channels()
                
                # 发送断开连接命令
                await self._send_command({"command": "disconnect"})
                
                # 关闭连接
                self.writer.close()
                await self.writer.wait_closed()
            
            self.reader = None
            self.writer = None
            self._is_connected = False
            self.status = LightStatus.DISCONNECTED
            
            logger.info("TCP light controller disconnected")
            return True
            
        except Exception as e:
            logger.error(f"Error disconnecting TCP light controller: {e}")
            return False
    
    async def _send_handshake(self) -> bool:
        """发送握手命令"""
        try:
            handshake_cmd = {
                "command": "handshake",
                "version": "1.0",
                "client": "industrial_vision_system"
            }
            
            response = await self._send_command(handshake_cmd)
            if response and response.get("status") == "ok":
                return True
            else:
                logger.error(f"Handshake failed: {response}")
                return False
                
        except Exception as e:
            logger.error(f"Handshake error: {e}")
            return False
    
    async def _get_controller_info(self) -> None:
        """获取控制器信息"""
        try:
            info_cmd = {"command": "get_info"}
            response = await self._send_command(info_cmd)
            
            if response and response.get("status") == "ok":
                data = response.get("data", {})
                self.info = LightInfo(
                    controller_id=data.get("id", "unknown"),
                    model=data.get("model", self.config.controller_model),
                    firmware_version=data.get("firmware", "unknown"),
                    serial_number=data.get("serial", "unknown"),
                    channel_count=data.get("channels", len(self.config.channels)),
                    protocol="TCP",
                    endpoint=self.config.endpoint
                )
            
        except Exception as e:
            logger.error(f"Failed to get controller info: {e}")
    
    async def _initialize_channels(self) -> None:
        """初始化通道状态"""
        try:
            for ch_config in self.config.channels:
                if ch_config.enabled:
                    # 设置通道亮度
                    await self.set_channel_intensity(ch_config.channel, ch_config.intensity)
                    
                    # 获取通道状态
                    status = await self.get_channel_status(ch_config.channel)
                    if status:
                        self.channel_status[ch_config.channel] = status
            
        except Exception as e:
            logger.error(f"Failed to initialize channels: {e}")
    
    async def _send_command(self, command: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """发送命令并接收响应"""
        async with self._lock:
            try:
                if not self.writer or not self.reader:
                    return None
                
                # 发送命令
                cmd_json = json.dumps(command) + '\n'
                self.writer.write(cmd_json.encode('utf-8'))
                await self.writer.drain()
                
                # 接收响应
                response_data = await asyncio.wait_for(
                    self.reader.readline(),
                    timeout=self.config.timeout_ms / 1000.0
                )
                
                if not response_data:
                    return None
                
                response = json.loads(response_data.decode('utf-8').strip())
                return response
                
            except asyncio.TimeoutError:
                logger.error("TCP command timeout")
                return None
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON response: {e}")
                return None
            except Exception as e:
                logger.error(f"TCP command error: {e}")
                return None
    
    async def set_channel_intensity(self, channel: int, intensity: int) -> bool:
        """设置通道亮度"""
        try:
            # 限制亮度范围
            ch_config = self.get_channel_config(channel)
            if ch_config:
                intensity = max(ch_config.min_intensity, min(intensity, ch_config.max_intensity))
            else:
                intensity = max(0, min(intensity, 100))
            
            cmd = {
                "command": "set_intensity",
                "channel": channel,
                "intensity": intensity
            }
            
            response = await self._send_command(cmd)
            success = response and response.get("status") == "ok"
            
            if success:
                # 更新通道状态
                if channel in self.channel_status:
                    self.channel_status[channel].intensity = intensity
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to set channel {channel} intensity: {e}")
            return False
    
    async def get_channel_intensity(self, channel: int) -> Optional[int]:
        """获取通道亮度"""
        try:
            cmd = {
                "command": "get_intensity",
                "channel": channel
            }
            
            response = await self._send_command(cmd)
            if response and response.get("status") == "ok":
                return response.get("data", {}).get("intensity")
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get channel {channel} intensity: {e}")
            return None
    
    async def turn_on_channel(self, channel: int) -> bool:
        """打开通道"""
        try:
            cmd = {
                "command": "turn_on",
                "channel": channel
            }
            
            response = await self._send_command(cmd)
            success = response and response.get("status") == "ok"
            
            if success:
                # 更新通道状态
                if channel in self.channel_status:
                    self.channel_status[channel].is_on = True
                self.stats.total_triggers += 1
                self.stats.successful_triggers += 1
            else:
                self.stats.failed_triggers += 1
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to turn on channel {channel}: {e}")
            self.stats.failed_triggers += 1
            return False
    
    async def turn_off_channel(self, channel: int) -> bool:
        """关闭通道"""
        try:
            cmd = {
                "command": "turn_off",
                "channel": channel
            }
            
            response = await self._send_command(cmd)
            success = response and response.get("status") == "ok"
            
            if success:
                # 更新通道状态
                if channel in self.channel_status:
                    self.channel_status[channel].is_on = False
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to turn off channel {channel}: {e}")
            return False
    
    async def turn_on_all_channels(self) -> bool:
        """打开所有启用的通道"""
        try:
            success_count = 0
            total_count = 0
            
            for ch_config in self.config.channels:
                if ch_config.enabled:
                    total_count += 1
                    if await self.turn_on_channel(ch_config.channel):
                        success_count += 1
            
            return success_count == total_count
            
        except Exception as e:
            logger.error(f"Failed to turn on all channels: {e}")
            return False
    
    async def turn_off_all_channels(self) -> bool:
        """关闭所有通道"""
        try:
            cmd = {"command": "turn_off_all"}
            response = await self._send_command(cmd)
            success = response and response.get("status") == "ok"
            
            if success:
                # 更新所有通道状态
                for channel in self.channel_status:
                    self.channel_status[channel].is_on = False
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to turn off all channels: {e}")
            return False
    
    async def trigger_pulse(self, channel: int, pulse_width_us: Optional[int] = None) -> bool:
        """触发脉冲"""
        try:
            ch_config = self.get_channel_config(channel)
            if not ch_config:
                return False
            
            pulse_width = pulse_width_us or ch_config.pulse_width_us
            
            cmd = {
                "command": "trigger_pulse",
                "channel": channel,
                "pulse_width_us": pulse_width,
                "delay_us": ch_config.trigger_delay_us
            }
            
            response = await self._send_command(cmd)
            success = response and response.get("status") == "ok"
            
            if success:
                self.stats.total_triggers += 1
                self.stats.successful_triggers += 1
            else:
                self.stats.failed_triggers += 1
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to trigger pulse on channel {channel}: {e}")
            self.stats.failed_triggers += 1
            return False
    
    async def set_trigger_mode(self, channel: int, mode: TriggerMode) -> bool:
        """设置触发模式"""
        try:
            cmd = {
                "command": "set_trigger_mode",
                "channel": channel,
                "mode": mode.value
            }
            
            response = await self._send_command(cmd)
            return response and response.get("status") == "ok"
            
        except Exception as e:
            logger.error(f"Failed to set trigger mode for channel {channel}: {e}")
            return False
    
    async def get_channel_status(self, channel: int) -> Optional[ChannelStatus]:
        """获取通道状态"""
        try:
            cmd = {
                "command": "get_channel_status",
                "channel": channel
            }
            
            response = await self._send_command(cmd)
            if response and response.get("status") == "ok":
                data = response.get("data", {})
                ch_config = self.get_channel_config(channel)
                
                status = ChannelStatus(
                    channel=channel,
                    name=ch_config.name if ch_config else f"Channel {channel}",
                    intensity=data.get("intensity", 0),
                    is_on=data.get("is_on", False),
                    temperature=data.get("temperature", 0.0),
                    current_ma=data.get("current_ma", 0.0),
                    voltage_v=data.get("voltage_v", 0.0),
                    error_code=data.get("error_code", 0)
                )
                
                return status
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get channel {channel} status: {e}")
            return None
    
    async def get_all_channel_status(self) -> Dict[int, ChannelStatus]:
        """获取所有通道状态"""
        try:
            status_dict = {}
            
            for ch_config in self.config.channels:
                status = await self.get_channel_status(ch_config.channel)
                if status:
                    status_dict[ch_config.channel] = status
            
            return status_dict
            
        except Exception as e:
            logger.error(f"Failed to get all channel status: {e}")
            return {}
    
    async def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            health_info = {
                "connected": self.is_connected(),
                "status": self.status.value,
                "total_triggers": self.stats.total_triggers,
                "successful_triggers": self.stats.successful_triggers,
                "failed_triggers": self.stats.failed_triggers,
                "success_rate": (
                    self.stats.successful_triggers / max(self.stats.total_triggers, 1)
                ),
                "uptime_seconds": time.time() - self._start_time,
                "last_error": self.stats.last_error,
                "channel_count": len(self.config.channels),
                "active_channels": sum(1 for status in self.channel_status.values() if status.is_on)
            }
            
            # 获取控制器系统状态
            try:
                cmd = {"command": "get_system_status"}
                response = await self._send_command(cmd)
                if response and response.get("status") == "ok":
                    system_data = response.get("data", {})
                    health_info.update({
                        "controller_temperature": system_data.get("temperature", 0.0),
                        "power_supply_voltage": system_data.get("voltage", 0.0),
                        "total_on_time_hours": system_data.get("total_on_time_hours", 0.0)
                    })
            except:
                pass
            
            return health_info
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}