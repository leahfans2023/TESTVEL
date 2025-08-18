"""
光源控制器模块
支持TCP/串口通讯，多通道控制，亮度/脉宽/触发设置
"""

import socket
import serial
import threading
import time
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
from enum import Enum
import struct
import json

logger = logging.getLogger(__name__)

class LightType(Enum):
    """光源类型"""
    CONTINUOUS = "continuous"  # 连续光
    STROBE = "strobe"          # 频闪光
    PULSE = "pulse"            # 脉冲光

class ChannelStatus(Enum):
    """通道状态"""
    OFF = 0
    ON = 1
    FAULT = 2
    OVER_TEMP = 3

@dataclass
class ChannelConfig:
    """通道配置"""
    id: int
    name: str
    type: LightType
    intensity_percent: float  # 0-100
    pulse_width_us: int       # 脉冲宽度（微秒）
    trigger_delay_us: int     # 触发延迟（微秒）
    max_intensity: float      # 最大允许亮度
    fallback_intensity: float # 故障时的回退亮度

@dataclass
class LightStatus:
    """光源状态"""
    connected: bool
    temperature_c: float
    channels: Dict[int, ChannelStatus]
    errors: List[str]
    uptime_s: float

class LightControllerInterface(ABC):
    """光源控制器接口基类"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.connected = False
        self.channels: Dict[int, ChannelConfig] = {}
        self.status = LightStatus(
            connected=False,
            temperature_c=0,
            channels={},
            errors=[],
            uptime_s=0
        )
        self.lock = threading.Lock()
        self.monitor_thread = None
        self.monitoring = False
        self._start_time = time.time()
        
        # 初始化通道配置
        self._init_channels()
    
    def _init_channels(self):
        """初始化通道配置"""
        for ch_config in self.config.get("channels", []):
            channel = ChannelConfig(
                id=ch_config["id"],
                name=ch_config.get("name", f"Channel_{ch_config['id']}"),
                type=LightType(ch_config.get("type", "continuous")),
                intensity_percent=ch_config.get("intensity_percent", 50),
                pulse_width_us=ch_config.get("pulse_width_us", 5000),
                trigger_delay_us=ch_config.get("trigger_delay_us", 0),
                max_intensity=ch_config.get("max_intensity", 100),
                fallback_intensity=ch_config.get("fallback_intensity", 30)
            )
            self.channels[channel.id] = channel
            self.status.channels[channel.id] = ChannelStatus.OFF
    
    @abstractmethod
    def connect(self) -> bool:
        """连接光源控制器"""
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        """断开连接"""
        pass
    
    @abstractmethod
    def set_intensity(self, channel: int, intensity: float) -> bool:
        """设置通道亮度（0-100%）"""
        pass
    
    @abstractmethod
    def set_pulse_width(self, channel: int, width_us: int) -> bool:
        """设置脉冲宽度（微秒）"""
        pass
    
    @abstractmethod
    def turn_on(self, channel: int) -> bool:
        """打开通道"""
        pass
    
    @abstractmethod
    def turn_off(self, channel: int) -> bool:
        """关闭通道"""
        pass
    
    @abstractmethod
    def trigger(self, channel: int) -> bool:
        """触发通道（用于频闪/脉冲模式）"""
        pass
    
    @abstractmethod
    def get_temperature(self) -> float:
        """获取温度"""
        pass
    
    def set_channel_config(self, channel: int, config: ChannelConfig) -> bool:
        """设置通道配置"""
        with self.lock:
            if channel in self.channels:
                self.channels[channel] = config
                # 应用配置
                self.set_intensity(channel, config.intensity_percent)
                if config.type == LightType.PULSE:
                    self.set_pulse_width(channel, config.pulse_width_us)
                return True
            return False
    
    def get_status(self) -> LightStatus:
        """获取光源状态"""
        with self.lock:
            self.status.uptime_s = time.time() - self._start_time
            return self.status
    
    def start_monitoring(self, interval_ms: int = 1000):
        """启动状态监控"""
        if not self.monitoring:
            self.monitoring = True
            self.monitor_thread = threading.Thread(
                target=self._monitor_loop,
                args=(interval_ms / 1000.0,),
                daemon=True
            )
            self.monitor_thread.start()
    
    def stop_monitoring(self):
        """停止状态监控"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=2)
    
    def _monitor_loop(self, interval: float):
        """监控循环"""
        while self.monitoring:
            try:
                # 检查温度
                temp = self.get_temperature()
                self.status.temperature_c = temp
                
                # 检查过热
                if temp > self.config.get("safety", {}).get("over_temp_threshold_c", 60):
                    self._handle_over_temperature()
                
                # 检查连接状态
                if not self._check_connection():
                    self._handle_connection_lost()
                
                time.sleep(interval)
                
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                self.status.errors.append(str(e))
    
    def _handle_over_temperature(self):
        """处理过热"""
        logger.warning("Light controller over temperature!")
        # 降低所有通道亮度
        for ch_id, channel in self.channels.items():
            reduced_intensity = channel.intensity_percent * 0.8
            self.set_intensity(ch_id, reduced_intensity)
            self.status.channels[ch_id] = ChannelStatus.OVER_TEMP
    
    def _handle_connection_lost(self):
        """处理连接丢失"""
        logger.error("Light controller connection lost!")
        self.connected = False
        self.status.connected = False
        # 尝试重连
        self._reconnect()
    
    def _reconnect(self):
        """重连"""
        retry_config = self.config.get("connection", {})
        retry_count = retry_config.get("retry_count", 3)
        retry_delay = retry_config.get("retry_delay_ms", 500) / 1000.0
        
        for i in range(retry_count):
            logger.info(f"Reconnection attempt {i+1}/{retry_count}")
            if self.connect():
                logger.info("Reconnection successful")
                return
            time.sleep(retry_delay)
        
        logger.error("Failed to reconnect")
        # 使用回退配置
        self._apply_fallback()
    
    def _apply_fallback(self):
        """应用回退配置"""
        for ch_id, channel in self.channels.items():
            channel.intensity_percent = channel.fallback_intensity
            logger.info(f"Channel {ch_id} using fallback intensity: {channel.fallback_intensity}%")
    
    @abstractmethod
    def _check_connection(self) -> bool:
        """检查连接状态"""
        pass

class TCPLightController(LightControllerInterface):
    """TCP光源控制器"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.socket: Optional[socket.socket] = None
        self.endpoint = config.get("endpoint", "192.168.1.20:4000")
        self.protocol = config.get("protocol", "custom")  # custom, modbus, ascii
        self.timeout = config.get("connection", {}).get("timeout_ms", 3000) / 1000.0
    
    def connect(self) -> bool:
        """连接TCP光源控制器"""
        try:
            # 解析地址
            if ":" in self.endpoint:
                host, port = self.endpoint.split(":")
                port = int(port)
            else:
                host = self.endpoint
                port = 4000
            
            # 创建socket
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            
            # 连接
            self.socket.connect((host, port))
            
            # 发送握手命令
            if self._handshake():
                self.connected = True
                self.status.connected = True
                logger.info(f"Connected to light controller at {self.endpoint}")
                
                # 初始化所有通道
                for ch_id, channel in self.channels.items():
                    self.set_intensity(ch_id, channel.intensity_percent)
                    if channel.type != LightType.CONTINUOUS:
                        self.set_pulse_width(ch_id, channel.pulse_width_us)
                
                return True
            else:
                self.disconnect()
                return False
                
        except Exception as e:
            logger.error(f"Failed to connect: {e}")
            self.status.errors.append(f"Connection failed: {e}")
            return False
    
    def disconnect(self) -> bool:
        """断开连接"""
        try:
            # 关闭所有通道
            for ch_id in self.channels:
                self.turn_off(ch_id)
            
            if self.socket:
                self.socket.close()
                self.socket = None
            
            self.connected = False
            self.status.connected = False
            logger.info("Disconnected from light controller")
            return True
            
        except Exception as e:
            logger.error(f"Failed to disconnect: {e}")
            return False
    
    def _handshake(self) -> bool:
        """握手协议"""
        try:
            if self.protocol == "custom":
                # 自定义协议握手
                cmd = self._build_command("HELLO", {})
                response = self._send_command(cmd)
                return response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                # Modbus协议握手（读取设备ID）
                return self._modbus_read_device_id()
            else:
                # ASCII协议
                return self._ascii_handshake()
                
        except Exception as e:
            logger.error(f"Handshake failed: {e}")
            return False
    
    def set_intensity(self, channel: int, intensity: float) -> bool:
        """设置通道亮度"""
        try:
            if not self.connected:
                return False
            
            # 限制范围
            intensity = max(0, min(100, intensity))
            
            if self.protocol == "custom":
                cmd = self._build_command("SET_INTENSITY", {
                    "channel": channel,
                    "intensity": intensity
                })
                response = self._send_command(cmd)
                success = response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                # Modbus写保持寄存器
                register = 40000 + channel * 10  # 假设每个通道占10个寄存器
                value = int(intensity * 10)  # 0-1000
                success = self._modbus_write_register(register, value)
            else:
                # ASCII协议
                cmd = f"CH{channel:02d}I{int(intensity*10):04d}\r\n"
                success = self._ascii_send(cmd)
            
            if success:
                self.channels[channel].intensity_percent = intensity
                logger.debug(f"Set channel {channel} intensity to {intensity}%")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to set intensity: {e}")
            return False
    
    def set_pulse_width(self, channel: int, width_us: int) -> bool:
        """设置脉冲宽度"""
        try:
            if not self.connected:
                return False
            
            if self.protocol == "custom":
                cmd = self._build_command("SET_PULSE", {
                    "channel": channel,
                    "width_us": width_us
                })
                response = self._send_command(cmd)
                success = response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                register = 40001 + channel * 10
                success = self._modbus_write_register(register, width_us)
            else:
                cmd = f"CH{channel:02d}P{width_us:08d}\r\n"
                success = self._ascii_send(cmd)
            
            if success:
                self.channels[channel].pulse_width_us = width_us
                logger.debug(f"Set channel {channel} pulse width to {width_us} us")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to set pulse width: {e}")
            return False
    
    def turn_on(self, channel: int) -> bool:
        """打开通道"""
        try:
            if not self.connected:
                return False
            
            if self.protocol == "custom":
                cmd = self._build_command("TURN_ON", {"channel": channel})
                response = self._send_command(cmd)
                success = response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                # 写线圈
                coil = channel
                success = self._modbus_write_coil(coil, True)
            else:
                cmd = f"CH{channel:02d}ON\r\n"
                success = self._ascii_send(cmd)
            
            if success:
                self.status.channels[channel] = ChannelStatus.ON
                logger.debug(f"Turned on channel {channel}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to turn on channel: {e}")
            return False
    
    def turn_off(self, channel: int) -> bool:
        """关闭通道"""
        try:
            if not self.connected:
                return False
            
            if self.protocol == "custom":
                cmd = self._build_command("TURN_OFF", {"channel": channel})
                response = self._send_command(cmd)
                success = response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                coil = channel
                success = self._modbus_write_coil(coil, False)
            else:
                cmd = f"CH{channel:02d}OFF\r\n"
                success = self._ascii_send(cmd)
            
            if success:
                self.status.channels[channel] = ChannelStatus.OFF
                logger.debug(f"Turned off channel {channel}")
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to turn off channel: {e}")
            return False
    
    def trigger(self, channel: int) -> bool:
        """触发通道"""
        try:
            if not self.connected:
                return False
            
            if self.protocol == "custom":
                cmd = self._build_command("TRIGGER", {"channel": channel})
                response = self._send_command(cmd)
                return response and response.get("status") == "OK"
            elif self.protocol == "modbus":
                # 写触发寄存器
                register = 40100 + channel
                return self._modbus_write_register(register, 1)
            else:
                cmd = f"CH{channel:02d}TRG\r\n"
                return self._ascii_send(cmd)
                
        except Exception as e:
            logger.error(f"Failed to trigger channel: {e}")
            return False
    
    def get_temperature(self) -> float:
        """获取温度"""
        try:
            if not self.connected:
                return 0
            
            if self.protocol == "custom":
                cmd = self._build_command("GET_TEMP", {})
                response = self._send_command(cmd)
                if response:
                    return response.get("temperature", 0)
            elif self.protocol == "modbus":
                # 读输入寄存器
                value = self._modbus_read_input_register(30100)
                return value / 10.0 if value else 0
            else:
                cmd = "TEMP?\r\n"
                response = self._ascii_query(cmd)
                if response:
                    return float(response)
            
            return 0
            
        except Exception as e:
            logger.error(f"Failed to get temperature: {e}")
            return 0
    
    def _check_connection(self) -> bool:
        """检查连接状态"""
        try:
            if not self.socket:
                return False
            
            # 发送心跳
            if self.protocol == "custom":
                cmd = self._build_command("PING", {})
                response = self._send_command(cmd, timeout=0.5)
                return response is not None
            else:
                # 简单的socket检查
                self.socket.setblocking(False)
                try:
                    data = self.socket.recv(1, socket.MSG_PEEK)
                    return True
                except socket.error:
                    return True
                finally:
                    self.socket.setblocking(True)
                    
        except Exception:
            return False
    
    def _build_command(self, cmd_type: str, params: Dict[str, Any]) -> bytes:
        """构建自定义协议命令"""
        command = {
            "type": cmd_type,
            "params": params,
            "timestamp": time.time()
        }
        json_str = json.dumps(command)
        # 添加长度头
        length = len(json_str)
        return struct.pack(">I", length) + json_str.encode()
    
    def _send_command(self, cmd: bytes, timeout: float = None) -> Optional[Dict]:
        """发送命令并接收响应"""
        try:
            if not self.socket:
                return None
            
            old_timeout = self.socket.gettimeout()
            if timeout:
                self.socket.settimeout(timeout)
            
            # 发送命令
            self.socket.sendall(cmd)
            
            # 接收响应
            if self.protocol == "custom":
                # 先读长度
                length_data = self.socket.recv(4)
                if len(length_data) < 4:
                    return None
                length = struct.unpack(">I", length_data)[0]
                
                # 读数据
                data = self.socket.recv(length)
                response = json.loads(data.decode())
                return response
            
            if timeout:
                self.socket.settimeout(old_timeout)
                
        except Exception as e:
            logger.error(f"Command failed: {e}")
            return None
    
    def _modbus_write_register(self, register: int, value: int) -> bool:
        """Modbus写保持寄存器"""
        # 简化的Modbus实现
        # 实际应使用pymodbus库
        try:
            # 功能码06: 写单个寄存器
            data = struct.pack(">HH", register, value)
            cmd = struct.pack(">BBH", 1, 0x06, len(data)) + data
            self.socket.sendall(cmd)
            
            response = self.socket.recv(8)
            return len(response) == 8
            
        except Exception:
            return False
    
    def _modbus_write_coil(self, coil: int, value: bool) -> bool:
        """Modbus写线圈"""
        try:
            # 功能码05: 写单个线圈
            coil_value = 0xFF00 if value else 0x0000
            data = struct.pack(">HH", coil, coil_value)
            cmd = struct.pack(">BBH", 1, 0x05, len(data)) + data
            self.socket.sendall(cmd)
            
            response = self.socket.recv(8)
            return len(response) == 8
            
        except Exception:
            return False
    
    def _modbus_read_input_register(self, register: int) -> Optional[int]:
        """Modbus读输入寄存器"""
        try:
            # 功能码04: 读输入寄存器
            data = struct.pack(">HH", register, 1)
            cmd = struct.pack(">BBH", 1, 0x04, len(data)) + data
            self.socket.sendall(cmd)
            
            response = self.socket.recv(7)
            if len(response) >= 5:
                value = struct.unpack(">H", response[3:5])[0]
                return value
            return None
            
        except Exception:
            return None
    
    def _modbus_read_device_id(self) -> bool:
        """Modbus读设备ID"""
        try:
            # 功能码17: 读设备识别
            cmd = struct.pack(">BB", 1, 0x11)
            self.socket.sendall(cmd)
            
            response = self.socket.recv(256)
            return len(response) > 0
            
        except Exception:
            return False
    
    def _ascii_send(self, cmd: str) -> bool:
        """ASCII协议发送"""
        try:
            self.socket.sendall(cmd.encode())
            response = self.socket.recv(256).decode().strip()
            return "OK" in response or "ACK" in response
        except Exception:
            return False
    
    def _ascii_query(self, cmd: str) -> Optional[str]:
        """ASCII协议查询"""
        try:
            self.socket.sendall(cmd.encode())
            response = self.socket.recv(256).decode().strip()
            return response
        except Exception:
            return None
    
    def _ascii_handshake(self) -> bool:
        """ASCII协议握手"""
        try:
            self.socket.sendall(b"*IDN?\r\n")
            response = self.socket.recv(256).decode()
            return len(response) > 0
        except Exception:
            return False

class SerialLightController(LightControllerInterface):
    """串口光源控制器"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.serial: Optional[serial.Serial] = None
        self.port = config.get("port", "/dev/ttyUSB0")
        self.baudrate = config.get("baudrate", 9600)
        self.timeout = config.get("timeout", 1)
    
    def connect(self) -> bool:
        """连接串口光源控制器"""
        try:
            self.serial = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE
            )
            
            self.connected = True
            self.status.connected = True
            logger.info(f"Connected to serial light controller on {self.port}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect serial: {e}")
            return False
    
    # 实现其他抽象方法...
    def disconnect(self) -> bool:
        if self.serial:
            self.serial.close()
            self.serial = None
        self.connected = False
        return True
    
    def set_intensity(self, channel: int, intensity: float) -> bool:
        # 串口实现
        pass
    
    def set_pulse_width(self, channel: int, width_us: int) -> bool:
        pass
    
    def turn_on(self, channel: int) -> bool:
        pass
    
    def turn_off(self, channel: int) -> bool:
        pass
    
    def trigger(self, channel: int) -> bool:
        pass
    
    def get_temperature(self) -> float:
        pass
    
    def _check_connection(self) -> bool:
        return self.serial and self.serial.is_open

class LightControllerFactory:
    """光源控制器工厂"""
    
    @staticmethod
    def create_controller(config: Dict[str, Any]) -> Optional[LightControllerInterface]:
        """根据配置创建光源控制器"""
        protocol = config.get("protocol", "tcp")
        
        if protocol == "tcp":
            return TCPLightController(config)
        elif protocol == "serial":
            return SerialLightController(config)
        else:
            logger.error(f"Unsupported protocol: {protocol}")
            return None