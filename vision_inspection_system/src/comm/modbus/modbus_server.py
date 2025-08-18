"""
Modbus TCP服务器模块
实现Modbus TCP协议的工业通讯
"""

import threading
import time
import logging
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass
from enum import Enum
from pymodbus.server import StartTcpServer
from pymodbus.device import ModbusDeviceIdentification
from pymodbus.datastore import ModbusSequentialDataBlock, ModbusSlaveContext, ModbusServerContext
from pymodbus.constants import Endian
from pymodbus.payload import BinaryPayloadBuilder, BinaryPayloadDecoder

logger = logging.getLogger(__name__)

class RegisterType(Enum):
    """寄存器类型"""
    COIL = "coil"                    # 线圈（读写，布尔）
    DISCRETE_INPUT = "discrete"       # 离散输入（只读，布尔）
    HOLDING_REGISTER = "holding"      # 保持寄存器（读写，16位）
    INPUT_REGISTER = "input"          # 输入寄存器（只读，16位）

@dataclass
class ModbusMapping:
    """Modbus映射配置"""
    name: str
    register_type: RegisterType
    address: int
    count: int = 1
    scale: float = 1.0
    offset: float = 0.0
    description: str = ""

class ModbusServer:
    """Modbus TCP服务器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.bind_address = config.get("bind_address", "0.0.0.0")
        self.port = config.get("port", 502)
        self.slave_id = config.get("slave_id", 1)
        
        # 寄存器映射
        self.register_mapping = self._init_register_mapping()
        
        # 数据存储
        self.context = None
        self.server = None
        self.server_thread = None
        self.running = False
        
        # 更新线程
        self.update_thread = None
        self.heartbeat_counter = 0
        
        # 回调
        self.on_write_callback: Optional[Callable] = None
        
        # 统计
        self.stats = {
            "reads": 0,
            "writes": 0,
            "errors": 0,
            "uptime": 0
        }
        
        self._start_time = time.time()
    
    def _init_register_mapping(self) -> Dict[str, ModbusMapping]:
        """初始化寄存器映射"""
        mappings = {}
        
        # 从配置加载映射
        mapping_config = self.config.get("register_mapping", {})
        
        # 线圈映射
        for addr, name in mapping_config.get("coils", {}).items():
            mappings[name] = ModbusMapping(
                name=name,
                register_type=RegisterType.COIL,
                address=int(addr),
                description=f"Coil {addr}: {name}"
            )
        
        # 保持寄存器映射
        for addr, name in mapping_config.get("holding_registers", {}).items():
            mappings[name] = ModbusMapping(
                name=name,
                register_type=RegisterType.HOLDING_REGISTER,
                address=int(addr) - 40000 if int(addr) >= 40000 else int(addr),
                description=f"Holding Register {addr}: {name}"
            )
        
        # 输入寄存器映射
        for addr, name in mapping_config.get("input_registers", {}).items():
            mappings[name] = ModbusMapping(
                name=name,
                register_type=RegisterType.INPUT_REGISTER,
                address=int(addr) - 30000 if int(addr) >= 30000 else int(addr),
                description=f"Input Register {addr}: {name}"
            )
        
        # 添加默认映射
        self._add_default_mappings(mappings)
        
        return mappings
    
    def _add_default_mappings(self, mappings: Dict[str, ModbusMapping]):
        """添加默认的寄存器映射"""
        # 如果配置中没有定义，添加默认映射
        default_mappings = [
            # 线圈（布尔值）
            ModbusMapping("RESULT_PASS", RegisterType.COIL, 0),
            ModbusMapping("RESULT_FAIL", RegisterType.COIL, 1),
            ModbusMapping("SYSTEM_READY", RegisterType.COIL, 2),
            ModbusMapping("CAMERA_OK", RegisterType.COIL, 3),
            ModbusMapping("LIGHT_OK", RegisterType.COIL, 4),
            ModbusMapping("AI_OK", RegisterType.COIL, 5),
            ModbusMapping("COMM_OK", RegisterType.COIL, 6),
            ModbusMapping("TRIGGER_ENABLE", RegisterType.COIL, 7),
            
            # 保持寄存器（16位整数）
            ModbusMapping("SCORE_X1000", RegisterType.HOLDING_REGISTER, 0, scale=1000),
            ModbusMapping("ERROR_CODE", RegisterType.HOLDING_REGISTER, 1),
            ModbusMapping("CYCLE_TIME_MS", RegisterType.HOLDING_REGISTER, 2),
            ModbusMapping("TOTAL_COUNT_HIGH", RegisterType.HOLDING_REGISTER, 3),
            ModbusMapping("TOTAL_COUNT_LOW", RegisterType.HOLDING_REGISTER, 4),
            ModbusMapping("PASS_COUNT_HIGH", RegisterType.HOLDING_REGISTER, 5),
            ModbusMapping("PASS_COUNT_LOW", RegisterType.HOLDING_REGISTER, 6),
            ModbusMapping("FAIL_COUNT_HIGH", RegisterType.HOLDING_REGISTER, 7),
            ModbusMapping("FAIL_COUNT_LOW", RegisterType.HOLDING_REGISTER, 8),
            ModbusMapping("HEARTBEAT", RegisterType.HOLDING_REGISTER, 9),
            
            # 输入寄存器（只读）
            ModbusMapping("CAMERA_FPS", RegisterType.INPUT_REGISTER, 0, scale=10),
            ModbusMapping("LIGHT_TEMP_C", RegisterType.INPUT_REGISTER, 1, scale=10),
            ModbusMapping("CPU_USAGE_PERCENT", RegisterType.INPUT_REGISTER, 2),
            ModbusMapping("MEMORY_USAGE_PERCENT", RegisterType.INPUT_REGISTER, 3),
        ]
        
        for mapping in default_mappings:
            if mapping.name not in mappings:
                mappings[mapping.name] = mapping
    
    def start(self) -> bool:
        """启动Modbus服务器"""
        try:
            # 创建数据块
            coils = ModbusSequentialDataBlock(0, [False] * 100)
            discrete_inputs = ModbusSequentialDataBlock(0, [False] * 100)
            holding_registers = ModbusSequentialDataBlock(0, [0] * 100)
            input_registers = ModbusSequentialDataBlock(0, [0] * 100)
            
            # 创建从站上下文
            slave_context = ModbusSlaveContext(
                di=discrete_inputs,
                co=coils,
                hr=holding_registers,
                ir=input_registers
            )
            
            # 创建服务器上下文
            self.context = ModbusServerContext(
                slaves={self.slave_id: slave_context},
                single=True
            )
            
            # 设置设备标识
            identity = ModbusDeviceIdentification()
            identity.VendorName = 'Vision System'
            identity.ProductCode = 'VS'
            identity.VendorUrl = 'http://github.com/vision'
            identity.ProductName = 'Vision Inspection System'
            identity.ModelName = 'VIS-1000'
            identity.MajorMinorRevision = '1.0.0'
            
            self.running = True
            
            # 启动服务器线程
            self.server_thread = threading.Thread(
                target=self._run_server,
                daemon=True
            )
            self.server_thread.start()
            
            # 启动更新线程
            self.update_thread = threading.Thread(
                target=self._update_loop,
                daemon=True
            )
            self.update_thread.start()
            
            logger.info(f"Modbus server started on {self.bind_address}:{self.port}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start Modbus server: {e}")
            self.stats["errors"] += 1
            return False
    
    def stop(self):
        """停止Modbus服务器"""
        self.running = False
        
        # 等待线程结束
        if self.server_thread:
            self.server_thread.join(timeout=5)
        if self.update_thread:
            self.update_thread.join(timeout=2)
        
        logger.info("Modbus server stopped")
    
    def _run_server(self):
        """运行服务器"""
        try:
            StartTcpServer(
                context=self.context,
                identity=None,
                address=(self.bind_address, self.port),
                allow_reuse_address=True,
                defer_start=False
            )
        except Exception as e:
            logger.error(f"Modbus server error: {e}")
            self.stats["errors"] += 1
    
    def _update_loop(self):
        """更新循环"""
        while self.running:
            try:
                # 更新心跳
                self.heartbeat_counter = (self.heartbeat_counter + 1) % 65536
                self.write_register("HEARTBEAT", self.heartbeat_counter)
                
                # 更新运行时间
                self.stats["uptime"] = time.time() - self._start_time
                
                time.sleep(1)
                
            except Exception as e:
                logger.error(f"Update loop error: {e}")
                self.stats["errors"] += 1
    
    def write_coil(self, name: str, value: bool) -> bool:
        """写线圈"""
        try:
            if name not in self.register_mapping:
                logger.warning(f"Unknown coil: {name}")
                return False
            
            mapping = self.register_mapping[name]
            if mapping.register_type != RegisterType.COIL:
                logger.warning(f"{name} is not a coil")
                return False
            
            # 写入数据
            self.context[self.slave_id].setValues(
                1,  # 功能码1: 线圈
                mapping.address,
                [value]
            )
            
            self.stats["writes"] += 1
            logger.debug(f"Write coil {name}[{mapping.address}] = {value}")
            
            # 触发回调
            if self.on_write_callback:
                self.on_write_callback(name, value)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to write coil {name}: {e}")
            self.stats["errors"] += 1
            return False
    
    def write_register(self, name: str, value: int) -> bool:
        """写保持寄存器"""
        try:
            if name not in self.register_mapping:
                logger.warning(f"Unknown register: {name}")
                return False
            
            mapping = self.register_mapping[name]
            if mapping.register_type != RegisterType.HOLDING_REGISTER:
                logger.warning(f"{name} is not a holding register")
                return False
            
            # 应用缩放和偏移
            if mapping.scale != 1.0 or mapping.offset != 0:
                value = int((value - mapping.offset) * mapping.scale)
            
            # 确保值在16位范围内
            value = max(0, min(65535, value))
            
            # 写入数据
            self.context[self.slave_id].setValues(
                3,  # 功能码3: 保持寄存器
                mapping.address,
                [value]
            )
            
            self.stats["writes"] += 1
            logger.debug(f"Write register {name}[{mapping.address}] = {value}")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to write register {name}: {e}")
            self.stats["errors"] += 1
            return False
    
    def write_input_register(self, name: str, value: int) -> bool:
        """写输入寄存器（内部使用）"""
        try:
            if name not in self.register_mapping:
                logger.warning(f"Unknown register: {name}")
                return False
            
            mapping = self.register_mapping[name]
            if mapping.register_type != RegisterType.INPUT_REGISTER:
                logger.warning(f"{name} is not an input register")
                return False
            
            # 应用缩放
            if mapping.scale != 1.0:
                value = int(value * mapping.scale)
            
            # 确保值在范围内
            value = max(0, min(65535, value))
            
            # 写入数据
            self.context[self.slave_id].setValues(
                4,  # 功能码4: 输入寄存器
                mapping.address,
                [value]
            )
            
            logger.debug(f"Update input register {name}[{mapping.address}] = {value}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update input register {name}: {e}")
            return False
    
    def write_32bit_register(self, name_high: str, name_low: str, value: int) -> bool:
        """写32位值到两个16位寄存器"""
        try:
            high_word = (value >> 16) & 0xFFFF
            low_word = value & 0xFFFF
            
            success = self.write_register(name_high, high_word)
            success = success and self.write_register(name_low, low_word)
            
            return success
            
        except Exception as e:
            logger.error(f"Failed to write 32-bit value: {e}")
            return False
    
    def read_coil(self, name: str) -> Optional[bool]:
        """读线圈"""
        try:
            if name not in self.register_mapping:
                return None
            
            mapping = self.register_mapping[name]
            if mapping.register_type != RegisterType.COIL:
                return None
            
            values = self.context[self.slave_id].getValues(
                1,  # 功能码1
                mapping.address,
                1
            )
            
            self.stats["reads"] += 1
            return bool(values[0])
            
        except Exception as e:
            logger.error(f"Failed to read coil {name}: {e}")
            self.stats["errors"] += 1
            return None
    
    def read_register(self, name: str) -> Optional[int]:
        """读寄存器"""
        try:
            if name not in self.register_mapping:
                return None
            
            mapping = self.register_mapping[name]
            
            if mapping.register_type == RegisterType.HOLDING_REGISTER:
                fc = 3
            elif mapping.register_type == RegisterType.INPUT_REGISTER:
                fc = 4
            else:
                return None
            
            values = self.context[self.slave_id].getValues(
                fc,
                mapping.address,
                1
            )
            
            self.stats["reads"] += 1
            
            # 应用缩放和偏移
            value = values[0]
            if mapping.scale != 1.0:
                value = value / mapping.scale
            if mapping.offset != 0:
                value = value + mapping.offset
            
            return int(value)
            
        except Exception as e:
            logger.error(f"Failed to read register {name}: {e}")
            self.stats["errors"] += 1
            return None
    
    def update_inspection_result(self, result: str, score: float, 
                                error_code: int = 0, cycle_time_ms: int = 0):
        """更新检测结果"""
        try:
            # 更新结果线圈
            self.write_coil("RESULT_PASS", result == "pass")
            self.write_coil("RESULT_FAIL", result == "fail")
            
            # 更新分数（乘以1000转为整数）
            self.write_register("SCORE_X1000", int(score * 1000))
            
            # 更新错误码
            self.write_register("ERROR_CODE", error_code)
            
            # 更新周期时间
            self.write_register("CYCLE_TIME_MS", cycle_time_ms)
            
            # 更新计数器
            self._update_counters(result)
            
        except Exception as e:
            logger.error(f"Failed to update inspection result: {e}")
            self.stats["errors"] += 1
    
    def _update_counters(self, result: str):
        """更新计数器"""
        try:
            # 读取当前计数
            total_high = self.read_register("TOTAL_COUNT_HIGH") or 0
            total_low = self.read_register("TOTAL_COUNT_LOW") or 0
            total_count = (total_high << 16) | total_low
            
            # 增加总计数
            total_count += 1
            self.write_32bit_register("TOTAL_COUNT_HIGH", "TOTAL_COUNT_LOW", total_count)
            
            # 更新通过/失败计数
            if result == "pass":
                pass_high = self.read_register("PASS_COUNT_HIGH") or 0
                pass_low = self.read_register("PASS_COUNT_LOW") or 0
                pass_count = (pass_high << 16) | pass_low
                pass_count += 1
                self.write_32bit_register("PASS_COUNT_HIGH", "PASS_COUNT_LOW", pass_count)
            elif result == "fail":
                fail_high = self.read_register("FAIL_COUNT_HIGH") or 0
                fail_low = self.read_register("FAIL_COUNT_LOW") or 0
                fail_count = (fail_high << 16) | fail_low
                fail_count += 1
                self.write_32bit_register("FAIL_COUNT_HIGH", "FAIL_COUNT_LOW", fail_count)
                
        except Exception as e:
            logger.error(f"Failed to update counters: {e}")
    
    def update_system_status(self, camera_ok: bool, light_ok: bool, 
                           ai_ok: bool, comm_ok: bool):
        """更新系统状态"""
        try:
            self.write_coil("SYSTEM_READY", camera_ok and light_ok and ai_ok and comm_ok)
            self.write_coil("CAMERA_OK", camera_ok)
            self.write_coil("LIGHT_OK", light_ok)
            self.write_coil("AI_OK", ai_ok)
            self.write_coil("COMM_OK", comm_ok)
            
        except Exception as e:
            logger.error(f"Failed to update system status: {e}")
    
    def update_performance_metrics(self, camera_fps: float, light_temp: float,
                                  cpu_usage: float, memory_usage: float):
        """更新性能指标"""
        try:
            self.write_input_register("CAMERA_FPS", camera_fps)
            self.write_input_register("LIGHT_TEMP_C", light_temp)
            self.write_input_register("CPU_USAGE_PERCENT", int(cpu_usage))
            self.write_input_register("MEMORY_USAGE_PERCENT", int(memory_usage))
            
        except Exception as e:
            logger.error(f"Failed to update performance metrics: {e}")
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        return self.stats.copy()
    
    def reset_counters(self):
        """重置计数器"""
        try:
            self.write_32bit_register("TOTAL_COUNT_HIGH", "TOTAL_COUNT_LOW", 0)
            self.write_32bit_register("PASS_COUNT_HIGH", "PASS_COUNT_LOW", 0)
            self.write_32bit_register("FAIL_COUNT_HIGH", "FAIL_COUNT_LOW", 0)
            logger.info("Counters reset")
            
        except Exception as e:
            logger.error(f"Failed to reset counters: {e}")