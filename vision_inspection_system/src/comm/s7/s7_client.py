"""
Siemens S7 PLC通讯模块
支持S7-1200/1500系列PLC的数据交换
"""

import snap7
import struct
import threading
import time
import logging
from typing import Dict, Any, Optional, Union, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

class S7DataType(Enum):
    """S7数据类型"""
    BOOL = "bool"
    BYTE = "byte"
    WORD = "word"
    DWORD = "dword"
    INT = "int"
    DINT = "dint"
    REAL = "real"
    STRING = "string"

@dataclass
class DBMapping:
    """DB映射配置"""
    name: str
    db_number: int
    offset: float  # 支持位地址，如0.0表示DBX0.0
    data_type: S7DataType
    length: int = 1  # 对于STRING类型
    description: str = ""

class S7Client:
    """S7 PLC客户端"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.plc_ip = config.get("plc_ip", "192.168.1.30")
        self.rack = config.get("rack", 0)
        self.slot = config.get("slot", 1)
        
        # 连接配置
        self.connection_config = config.get("connection", {})
        self.timeout_ms = self.connection_config.get("timeout_ms", 3000)
        self.retry_count = self.connection_config.get("retry_count", 3)
        self.retry_delay_ms = self.connection_config.get("retry_delay_ms", 1000)
        
        # DB映射
        self.db_mapping = self._init_db_mapping()
        
        # S7客户端
        self.client = snap7.client.Client()
        self.connected = False
        self.lock = threading.Lock()
        
        # 监控线程
        self.monitor_thread = None
        self.monitoring = False
        
        # 握手管理
        self.handshake_enabled = config.get("handshake_enabled", True)
        self.handshake_timeout_ms = config.get("handshake_timeout_ms", 1000)
        self.last_handshake_time = 0
        
        # 统计
        self.stats = {
            "reads": 0,
            "writes": 0,
            "errors": 0,
            "connection_losses": 0,
            "reconnections": 0
        }
    
    def _init_db_mapping(self) -> Dict[str, DBMapping]:
        """初始化DB映射"""
        mappings = {}
        
        # 从配置加载映射
        db_config = self.config.get("db_mapping", {})
        db_number = db_config.get("db_number", 100)
        layout = db_config.get("layout", {})
        
        for address, name in layout.items():
            mapping = self._parse_db_address(address, name, db_number)
            if mapping:
                mappings[name] = mapping
        
        # 添加默认映射
        self._add_default_mappings(mappings, db_number)
        
        return mappings
    
    def _parse_db_address(self, address: str, name: str, db_number: int) -> Optional[DBMapping]:
        """解析DB地址"""
        try:
            address = address.upper()
            
            if address.startswith("DBX"):
                # 布尔类型 DBX0.0
                parts = address[3:].split(".")
                offset = float(f"{parts[0]}.{parts[1]}")
                return DBMapping(name, db_number, offset, S7DataType.BOOL)
                
            elif address.startswith("DBB"):
                # 字节类型 DBB0
                offset = float(address[3:])
                return DBMapping(name, db_number, offset, S7DataType.BYTE)
                
            elif address.startswith("DBW"):
                # 字类型 DBW0
                offset = float(address[3:])
                return DBMapping(name, db_number, offset, S7DataType.WORD)
                
            elif address.startswith("DBD"):
                # 双字类型 DBD0
                offset = float(address[3:])
                return DBMapping(name, db_number, offset, S7DataType.DWORD)
                
            else:
                logger.warning(f"Unknown address format: {address}")
                return None
                
        except Exception as e:
            logger.error(f"Failed to parse address {address}: {e}")
            return None
    
    def _add_default_mappings(self, mappings: Dict[str, DBMapping], db_number: int):
        """添加默认DB映射"""
        defaults = [
            DBMapping("RESULT_PASS", db_number, 0.0, S7DataType.BOOL),
            DBMapping("RESULT_FAIL", db_number, 0.1, S7DataType.BOOL),
            DBMapping("SYSTEM_READY", db_number, 0.2, S7DataType.BOOL),
            DBMapping("CAMERA_OK", db_number, 0.3, S7DataType.BOOL),
            DBMapping("LIGHT_OK", db_number, 0.4, S7DataType.BOOL),
            DBMapping("AI_OK", db_number, 0.5, S7DataType.BOOL),
            DBMapping("COMM_OK", db_number, 0.6, S7DataType.BOOL),
            DBMapping("TRIGGER_ACK", db_number, 0.7, S7DataType.BOOL),
            DBMapping("TRIGGER_REQUEST", db_number, 1.0, S7DataType.BOOL),
            DBMapping("SCORE_X1000", db_number, 2, S7DataType.WORD),
            DBMapping("ERROR_CODE", db_number, 4, S7DataType.WORD),
            DBMapping("CYCLE_TIME_MS", db_number, 6, S7DataType.WORD),
            DBMapping("TOTAL_COUNT", db_number, 8, S7DataType.DWORD),
            DBMapping("PASS_COUNT", db_number, 12, S7DataType.DWORD),
            DBMapping("FAIL_COUNT", db_number, 16, S7DataType.DWORD),
            DBMapping("HEARTBEAT", db_number, 20, S7DataType.WORD),
        ]
        
        for mapping in defaults:
            if mapping.name not in mappings:
                mappings[mapping.name] = mapping
    
    def connect(self) -> bool:
        """连接到PLC"""
        for attempt in range(self.retry_count):
            try:
                if attempt > 0:
                    time.sleep(self.retry_delay_ms / 1000.0)
                    logger.info(f"Reconnection attempt {attempt + 1}/{self.retry_count}")
                
                # 设置连接超时
                self.client.set_connection_params(self.plc_ip, 0, self.rack, self.slot)
                
                # 连接
                self.client.connect()
                
                if self.client.get_connected():
                    self.connected = True
                    logger.info(f"Connected to S7 PLC at {self.plc_ip}")
                    
                    # 启动监控线程
                    if not self.monitoring:
                        self.start_monitoring()
                    
                    return True
                    
            except Exception as e:
                logger.error(f"Failed to connect to PLC: {e}")
                self.stats["errors"] += 1
        
        return False
    
    def disconnect(self):
        """断开PLC连接"""
        try:
            self.stop_monitoring()
            
            if self.client:
                self.client.disconnect()
            
            self.connected = False
            logger.info("Disconnected from S7 PLC")
            
        except Exception as e:
            logger.error(f"Error during disconnect: {e}")
    
    def start_monitoring(self):
        """启动监控线程"""
        if not self.monitoring:
            self.monitoring = True
            self.monitor_thread = threading.Thread(
                target=self._monitor_loop,
                daemon=True
            )
            self.monitor_thread.start()
    
    def stop_monitoring(self):
        """停止监控线程"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=2)
    
    def _monitor_loop(self):
        """监控循环"""
        heartbeat = 0
        
        while self.monitoring:
            try:
                # 检查连接状态
                if not self._check_connection():
                    self._handle_connection_loss()
                    continue
                
                # 更新心跳
                heartbeat = (heartbeat + 1) % 65536
                self.write_data("HEARTBEAT", heartbeat)
                
                # 检查触发请求
                if self.handshake_enabled:
                    trigger_request = self.read_data("TRIGGER_REQUEST")
                    if trigger_request:
                        self._handle_trigger_request()
                
                time.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Monitor loop error: {e}")
                self.stats["errors"] += 1
    
    def _check_connection(self) -> bool:
        """检查连接状态"""
        try:
            return self.client.get_connected()
        except:
            return False
    
    def _handle_connection_loss(self):
        """处理连接丢失"""
        logger.warning("PLC connection lost")
        self.connected = False
        self.stats["connection_losses"] += 1
        
        # 尝试重连
        if self.connect():
            self.stats["reconnections"] += 1
            logger.info("Reconnected to PLC")
        else:
            time.sleep(1)
    
    def _handle_trigger_request(self):
        """处理触发请求"""
        try:
            # 发送确认
            self.write_data("TRIGGER_ACK", True)
            
            # 等待一段时间后清除
            time.sleep(0.05)
            self.write_data("TRIGGER_ACK", False)
            
            logger.debug("Trigger request acknowledged")
            
        except Exception as e:
            logger.error(f"Failed to handle trigger request: {e}")
    
    def read_data(self, name: str) -> Optional[Union[bool, int, float, str]]:
        """读取数据"""
        with self.lock:
            try:
                if not self.connected:
                    return None
                
                if name not in self.db_mapping:
                    logger.warning(f"Unknown data: {name}")
                    return None
                
                mapping = self.db_mapping[name]
                
                # 读取DB数据
                if mapping.data_type == S7DataType.BOOL:
                    return self._read_bool(mapping)
                elif mapping.data_type == S7DataType.BYTE:
                    return self._read_byte(mapping)
                elif mapping.data_type == S7DataType.WORD:
                    return self._read_word(mapping)
                elif mapping.data_type == S7DataType.DWORD:
                    return self._read_dword(mapping)
                elif mapping.data_type == S7DataType.INT:
                    return self._read_int(mapping)
                elif mapping.data_type == S7DataType.DINT:
                    return self._read_dint(mapping)
                elif mapping.data_type == S7DataType.REAL:
                    return self._read_real(mapping)
                elif mapping.data_type == S7DataType.STRING:
                    return self._read_string(mapping)
                else:
                    return None
                    
            except Exception as e:
                logger.error(f"Failed to read {name}: {e}")
                self.stats["errors"] += 1
                return None
    
    def write_data(self, name: str, value: Union[bool, int, float, str]) -> bool:
        """写入数据"""
        with self.lock:
            try:
                if not self.connected:
                    return False
                
                if name not in self.db_mapping:
                    logger.warning(f"Unknown data: {name}")
                    return False
                
                mapping = self.db_mapping[name]
                
                # 写入DB数据
                if mapping.data_type == S7DataType.BOOL:
                    return self._write_bool(mapping, bool(value))
                elif mapping.data_type == S7DataType.BYTE:
                    return self._write_byte(mapping, int(value))
                elif mapping.data_type == S7DataType.WORD:
                    return self._write_word(mapping, int(value))
                elif mapping.data_type == S7DataType.DWORD:
                    return self._write_dword(mapping, int(value))
                elif mapping.data_type == S7DataType.INT:
                    return self._write_int(mapping, int(value))
                elif mapping.data_type == S7DataType.DINT:
                    return self._write_dint(mapping, int(value))
                elif mapping.data_type == S7DataType.REAL:
                    return self._write_real(mapping, float(value))
                elif mapping.data_type == S7DataType.STRING:
                    return self._write_string(mapping, str(value))
                else:
                    return False
                    
            except Exception as e:
                logger.error(f"Failed to write {name}: {e}")
                self.stats["errors"] += 1
                return False
    
    def _read_bool(self, mapping: DBMapping) -> bool:
        """读取布尔值"""
        byte_offset = int(mapping.offset)
        bit_offset = int((mapping.offset - byte_offset) * 10)
        
        data = self.client.db_read(mapping.db_number, byte_offset, 1)
        self.stats["reads"] += 1
        
        return snap7.util.get_bool(data, 0, bit_offset)
    
    def _write_bool(self, mapping: DBMapping, value: bool) -> bool:
        """写入布尔值"""
        byte_offset = int(mapping.offset)
        bit_offset = int((mapping.offset - byte_offset) * 10)
        
        # 先读取字节
        data = self.client.db_read(mapping.db_number, byte_offset, 1)
        
        # 设置位
        snap7.util.set_bool(data, 0, bit_offset, value)
        
        # 写回
        self.client.db_write(mapping.db_number, byte_offset, data)
        self.stats["writes"] += 1
        
        return True
    
    def _read_byte(self, mapping: DBMapping) -> int:
        """读取字节"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 1)
        self.stats["reads"] += 1
        return data[0]
    
    def _write_byte(self, mapping: DBMapping, value: int) -> bool:
        """写入字节"""
        data = bytearray([value & 0xFF])
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_word(self, mapping: DBMapping) -> int:
        """读取字（16位）"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 2)
        self.stats["reads"] += 1
        return struct.unpack(">H", data)[0]
    
    def _write_word(self, mapping: DBMapping, value: int) -> bool:
        """写入字（16位）"""
        data = struct.pack(">H", value & 0xFFFF)
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_dword(self, mapping: DBMapping) -> int:
        """读取双字（32位）"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 4)
        self.stats["reads"] += 1
        return struct.unpack(">I", data)[0]
    
    def _write_dword(self, mapping: DBMapping, value: int) -> bool:
        """写入双字（32位）"""
        data = struct.pack(">I", value & 0xFFFFFFFF)
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_int(self, mapping: DBMapping) -> int:
        """读取有符号整数（16位）"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 2)
        self.stats["reads"] += 1
        return struct.unpack(">h", data)[0]
    
    def _write_int(self, mapping: DBMapping, value: int) -> bool:
        """写入有符号整数（16位）"""
        data = struct.pack(">h", max(-32768, min(32767, value)))
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_dint(self, mapping: DBMapping) -> int:
        """读取有符号双整数（32位）"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 4)
        self.stats["reads"] += 1
        return struct.unpack(">i", data)[0]
    
    def _write_dint(self, mapping: DBMapping, value: int) -> bool:
        """写入有符号双整数（32位）"""
        data = struct.pack(">i", value)
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_real(self, mapping: DBMapping) -> float:
        """读取浮点数"""
        data = self.client.db_read(mapping.db_number, int(mapping.offset), 4)
        self.stats["reads"] += 1
        return struct.unpack(">f", data)[0]
    
    def _write_real(self, mapping: DBMapping, value: float) -> bool:
        """写入浮点数"""
        data = struct.pack(">f", value)
        self.client.db_write(mapping.db_number, int(mapping.offset), data)
        self.stats["writes"] += 1
        return True
    
    def _read_string(self, mapping: DBMapping) -> str:
        """读取字符串"""
        # S7字符串格式：第一个字节是最大长度，第二个字节是实际长度
        data = self.client.db_read(mapping.db_number, int(mapping.offset), mapping.length + 2)
        self.stats["reads"] += 1
        
        actual_length = data[1]
        string_data = data[2:2+actual_length]
        return string_data.decode('ascii', errors='ignore')
    
    def _write_string(self, mapping: DBMapping, value: str) -> bool:
        """写入字符串"""
        # 限制长度
        value = value[:mapping.length]
        
        # 构建S7字符串
        data = bytearray(mapping.length + 2)
        data[0] = mapping.length  # 最大长度
        data[1] = len(value)      # 实际长度
        data[2:2+len(value)] = value.encode('ascii', errors='ignore')
        
        self.client.db_write(mapping.db_number, int(mapping.offset), bytes(data))
        self.stats["writes"] += 1
        return True
    
    def update_inspection_result(self, result: str, score: float,
                               error_code: int = 0, cycle_time_ms: int = 0):
        """更新检测结果"""
        try:
            # 更新结果
            self.write_data("RESULT_PASS", result == "pass")
            self.write_data("RESULT_FAIL", result == "fail")
            
            # 更新分数
            self.write_data("SCORE_X1000", int(score * 1000))
            
            # 更新错误码
            self.write_data("ERROR_CODE", error_code)
            
            # 更新周期时间
            self.write_data("CYCLE_TIME_MS", cycle_time_ms)
            
            # 更新计数器
            self._update_counters(result)
            
            logger.debug(f"Updated inspection result: {result}, score: {score}")
            
        except Exception as e:
            logger.error(f"Failed to update inspection result: {e}")
    
    def _update_counters(self, result: str):
        """更新计数器"""
        try:
            # 读取并更新总计数
            total_count = self.read_data("TOTAL_COUNT") or 0
            total_count += 1
            self.write_data("TOTAL_COUNT", total_count)
            
            # 更新通过/失败计数
            if result == "pass":
                pass_count = self.read_data("PASS_COUNT") or 0
                pass_count += 1
                self.write_data("PASS_COUNT", pass_count)
            elif result == "fail":
                fail_count = self.read_data("FAIL_COUNT") or 0
                fail_count += 1
                self.write_data("FAIL_COUNT", fail_count)
                
        except Exception as e:
            logger.error(f"Failed to update counters: {e}")
    
    def update_system_status(self, camera_ok: bool, light_ok: bool,
                           ai_ok: bool, comm_ok: bool):
        """更新系统状态"""
        try:
            self.write_data("SYSTEM_READY", camera_ok and light_ok and ai_ok and comm_ok)
            self.write_data("CAMERA_OK", camera_ok)
            self.write_data("LIGHT_OK", light_ok)
            self.write_data("AI_OK", ai_ok)
            self.write_data("COMM_OK", comm_ok)
            
        except Exception as e:
            logger.error(f"Failed to update system status: {e}")
    
    def wait_for_trigger(self, timeout_ms: int = 1000) -> bool:
        """等待PLC触发"""
        if not self.handshake_enabled:
            return True
        
        start_time = time.time()
        
        while (time.time() - start_time) * 1000 < timeout_ms:
            trigger = self.read_data("TRIGGER_REQUEST")
            if trigger:
                # 发送确认
                self.write_data("TRIGGER_ACK", True)
                time.sleep(0.05)
                self.write_data("TRIGGER_ACK", False)
                return True
            
            time.sleep(0.01)
        
        return False
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        return self.stats.copy()
    
    def reset_counters(self):
        """重置计数器"""
        try:
            self.write_data("TOTAL_COUNT", 0)
            self.write_data("PASS_COUNT", 0)
            self.write_data("FAIL_COUNT", 0)
            logger.info("Counters reset")
            
        except Exception as e:
            logger.error(f"Failed to reset counters: {e}")