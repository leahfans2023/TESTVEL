"""
主控制器模块
协调相机、光源、AI、通讯等所有子系统
"""

import os
import sys
import json
import time
import threading
import logging
import psutil
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum
import numpy as np

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from camera.camera_interface import CameraFactory, CameraInterface, ImageData
from light.light_controller import LightControllerFactory, LightControllerInterface
from image_processing.processor import ImageProcessor, ProcessingResult
from ai.gemini_detector import GeminiDetector, DetectionResult, AIResult
from comm.tcp.tcp_server import TCPServer
from comm.modbus.modbus_server import ModbusServer
from comm.s7.s7_client import S7Client

logger = logging.getLogger(__name__)

class SystemState(Enum):
    """系统状态"""
    IDLE = "idle"
    INITIALIZING = "initializing"
    READY = "ready"
    RUNNING = "running"
    ERROR = "error"
    SHUTDOWN = "shutdown"

class InspectionMode(Enum):
    """检测模式"""
    CONTINUOUS = "continuous"  # 连续检测
    TRIGGERED = "triggered"    # 触发检测
    MANUAL = "manual"         # 手动检测

@dataclass
class InspectionCycle:
    """检测周期数据"""
    cycle_id: int
    start_time: float
    image_capture_time: float = 0
    processing_time: float = 0
    ai_detection_time: float = 0
    communication_time: float = 0
    total_time: float = 0
    result: Optional[str] = None
    score: float = 0
    error_code: int = 0

class MainController:
    """主控制器"""
    
    def __init__(self, config_file: str):
        """
        初始化主控制器
        
        Args:
            config_file: 配置文件路径
        """
        # 加载配置
        self.config = self._load_config(config_file)
        self.error_codes = self._load_error_codes()
        
        # 系统状态
        self.state = SystemState.IDLE
        self.mode = InspectionMode.CONTINUOUS
        self.running = False
        
        # 子系统
        self.camera: Optional[CameraInterface] = None
        self.light: Optional[LightControllerInterface] = None
        self.processor: Optional[ImageProcessor] = None
        self.detector: Optional[GeminiDetector] = None
        self.tcp_server: Optional[TCPServer] = None
        self.modbus_server: Optional[ModbusServer] = None
        self.s7_client: Optional[S7Client] = None
        
        # 检测循环
        self.inspection_thread: Optional[threading.Thread] = None
        self.cycle_counter = 0
        self.current_cycle: Optional[InspectionCycle] = None
        
        # 统计
        self.stats = {
            "total_cycles": 0,
            "pass_count": 0,
            "fail_count": 0,
            "error_count": 0,
            "avg_cycle_time_ms": 0,
            "uptime": 0,
            "start_time": time.time()
        }
        
        # 性能监控
        self.performance_thread: Optional[threading.Thread] = None
        self.performance_data = {
            "cpu_percent": 0,
            "memory_percent": 0,
            "camera_fps": 0,
            "light_temp": 0
        }
        
        # 锁
        self.lock = threading.Lock()
        
        # 设置日志
        self._setup_logging()
    
    def _load_config(self, config_file: str) -> Dict[str, Any]:
        """加载配置文件"""
        try:
            with open(config_file, 'r') as f:
                config = json.load(f)
            logger.info(f"Loaded configuration from {config_file}")
            return config
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            raise
    
    def _load_error_codes(self) -> Dict[str, Any]:
        """加载错误码定义"""
        try:
            error_codes_file = os.path.join(
                os.path.dirname(self.config.get("__file__", "")),
                "error_codes.json"
            )
            if not os.path.exists(error_codes_file):
                error_codes_file = "/workspace/vision_inspection_system/config/error_codes.json"
            
            with open(error_codes_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load error codes: {e}")
            return {"error_codes": {}}
    
    def _setup_logging(self):
        """设置日志"""
        log_config = self.config.get("logging", {})
        
        # 设置日志级别
        level = getattr(logging, log_config.get("level", "INFO"))
        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        
        # 文件日志
        if log_config.get("file", {}).get("enabled", True):
            from logging.handlers import RotatingFileHandler
            
            log_file = log_config["file"].get("path", "logs/vision_system.log")
            os.makedirs(os.path.dirname(log_file), exist_ok=True)
            
            handler = RotatingFileHandler(
                log_file,
                maxBytes=log_config["file"].get("max_size_mb", 100) * 1024 * 1024,
                backupCount=log_config["file"].get("backup_count", 10)
            )
            handler.setFormatter(logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            ))
            logging.getLogger().addHandler(handler)
    
    def initialize(self) -> bool:
        """初始化所有子系统"""
        self.state = SystemState.INITIALIZING
        logger.info("Initializing vision inspection system...")
        
        try:
            # 初始化相机
            if not self._init_camera():
                raise Exception("Camera initialization failed")
            
            # 初始化光源
            if not self._init_light():
                raise Exception("Light controller initialization failed")
            
            # 初始化图像处理器
            if not self._init_processor():
                raise Exception("Image processor initialization failed")
            
            # 初始化AI检测器
            if not self._init_detector():
                raise Exception("AI detector initialization failed")
            
            # 初始化通讯
            if not self._init_communication():
                raise Exception("Communication initialization failed")
            
            # 启动性能监控
            self._start_performance_monitoring()
            
            self.state = SystemState.READY
            logger.info("System initialization completed successfully")
            return True
            
        except Exception as e:
            logger.error(f"System initialization failed: {e}")
            self.state = SystemState.ERROR
            self._handle_error(9000, str(e))
            return False
    
    def _init_camera(self) -> bool:
        """初始化相机"""
        try:
            camera_config = self.config.get("camera", {})
            self.camera = CameraFactory.create_camera(camera_config)
            
            if self.camera:
                # 连接相机
                if self.camera.connect():
                    # 设置回调
                    self.camera.frame_callback = self._on_frame_received
                    self.camera.error_callback = self._on_camera_error
                    
                    # 开始采集
                    if camera_config.get("trigger", {}).get("mode") == "Continuous":
                        self.camera.start_acquisition()
                    
                    logger.info("Camera initialized successfully")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Camera initialization error: {e}")
            return False
    
    def _init_light(self) -> bool:
        """初始化光源"""
        try:
            light_config = self.config.get("light", {})
            self.light = LightControllerFactory.create_controller(light_config)
            
            if self.light:
                if self.light.connect():
                    # 启动监控
                    self.light.start_monitoring()
                    logger.info("Light controller initialized successfully")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Light initialization error: {e}")
            return False
    
    def _init_processor(self) -> bool:
        """初始化图像处理器"""
        try:
            processor_config = self.config.get("image_processing", {})
            self.processor = ImageProcessor(processor_config)
            logger.info("Image processor initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Processor initialization error: {e}")
            return False
    
    def _init_detector(self) -> bool:
        """初始化AI检测器"""
        try:
            ai_config = self.config.get("ai", {})
            self.detector = GeminiDetector(ai_config)
            logger.info("AI detector initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"AI detector initialization error: {e}")
            return False
    
    def _init_communication(self) -> bool:
        """初始化通讯"""
        success = True
        
        # TCP服务器
        tcp_config = self.config.get("comm", {}).get("tcp", {})
        if tcp_config.get("enabled", True):
            try:
                self.tcp_server = TCPServer(tcp_config)
                self.tcp_server.start()
                logger.info("TCP server initialized")
            except Exception as e:
                logger.error(f"TCP server initialization error: {e}")
                success = False
        
        # Modbus服务器
        modbus_config = self.config.get("comm", {}).get("modbus", {})
        if modbus_config.get("enabled", True):
            try:
                self.modbus_server = ModbusServer(modbus_config)
                self.modbus_server.start()
                logger.info("Modbus server initialized")
            except Exception as e:
                logger.error(f"Modbus server initialization error: {e}")
                success = False
        
        # S7客户端
        s7_config = self.config.get("comm", {}).get("s7", {})
        if s7_config.get("enabled", True):
            try:
                self.s7_client = S7Client(s7_config)
                self.s7_client.connect()
                logger.info("S7 client initialized")
            except Exception as e:
                logger.error(f"S7 client initialization error: {e}")
                success = False
        
        return success
    
    def _start_performance_monitoring(self):
        """启动性能监控"""
        self.performance_thread = threading.Thread(
            target=self._performance_monitor_loop,
            daemon=True
        )
        self.performance_thread.start()
    
    def _performance_monitor_loop(self):
        """性能监控循环"""
        while self.state != SystemState.SHUTDOWN:
            try:
                # CPU和内存使用率
                self.performance_data["cpu_percent"] = psutil.cpu_percent(interval=1)
                self.performance_data["memory_percent"] = psutil.virtual_memory().percent
                
                # 相机帧率
                if self.camera:
                    self.performance_data["camera_fps"] = self.camera.get_fps()
                
                # 光源温度
                if self.light:
                    self.performance_data["light_temp"] = self.light.get_temperature()
                
                # 更新到通讯模块
                self._update_performance_metrics()
                
                time.sleep(1)
                
            except Exception as e:
                logger.error(f"Performance monitoring error: {e}")
    
    def start(self) -> bool:
        """启动检测系统"""
        if self.state != SystemState.READY:
            logger.error("System not ready to start")
            return False
        
        try:
            self.running = True
            self.state = SystemState.RUNNING
            
            # 启动检测线程
            self.inspection_thread = threading.Thread(
                target=self._inspection_loop,
                daemon=True
            )
            self.inspection_thread.start()
            
            logger.info("Vision inspection system started")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start system: {e}")
            self.state = SystemState.ERROR
            return False
    
    def stop(self):
        """停止检测系统"""
        logger.info("Stopping vision inspection system...")
        self.running = False
        
        # 等待检测线程结束
        if self.inspection_thread:
            self.inspection_thread.join(timeout=5)
        
        self.state = SystemState.READY
        logger.info("Vision inspection system stopped")
    
    def shutdown(self):
        """关闭系统"""
        logger.info("Shutting down vision inspection system...")
        self.state = SystemState.SHUTDOWN
        self.running = False
        
        # 停止所有子系统
        if self.camera:
            self.camera.disconnect()
        
        if self.light:
            self.light.disconnect()
        
        if self.tcp_server:
            self.tcp_server.stop()
        
        if self.modbus_server:
            self.modbus_server.stop()
        
        if self.s7_client:
            self.s7_client.disconnect()
        
        logger.info("System shutdown complete")
    
    def _inspection_loop(self):
        """检测循环"""
        while self.running:
            try:
                # 根据模式执行检测
                if self.mode == InspectionMode.CONTINUOUS:
                    self._perform_inspection()
                    time.sleep(0.01)  # 小延迟避免CPU占用过高
                    
                elif self.mode == InspectionMode.TRIGGERED:
                    # 等待触发信号
                    if self._wait_for_trigger():
                        self._perform_inspection()
                    else:
                        time.sleep(0.01)
                        
                elif self.mode == InspectionMode.MANUAL:
                    # 手动模式，等待命令
                    time.sleep(0.1)
                    
            except Exception as e:
                logger.error(f"Inspection loop error: {e}")
                self._handle_error(8000, str(e))
                time.sleep(0.1)
    
    def _wait_for_trigger(self) -> bool:
        """等待触发信号"""
        # 从S7 PLC等待触发
        if self.s7_client:
            return self.s7_client.wait_for_trigger(timeout_ms=100)
        return True
    
    def _perform_inspection(self):
        """执行一次完整的检测"""
        with self.lock:
            self.cycle_counter += 1
            cycle = InspectionCycle(
                cycle_id=self.cycle_counter,
                start_time=time.time()
            )
            self.current_cycle = cycle
        
        try:
            # 1. 打开光源
            if self.light:
                for ch_id in self.light.channels:
                    self.light.turn_on(ch_id)
            
            # 2. 触发相机采集
            t1 = time.time()
            image_data = self._capture_image()
            if not image_data:
                raise Exception("Image capture failed")
            cycle.image_capture_time = (time.time() - t1) * 1000
            
            # 3. 关闭光源
            if self.light:
                for ch_id in self.light.channels:
                    self.light.turn_off(ch_id)
            
            # 4. 图像处理
            t2 = time.time()
            processing_result = self.processor.process(
                image_data.data,
                {"frame_id": image_data.frame_id}
            )
            cycle.processing_time = (time.time() - t2) * 1000
            
            # 5. AI检测
            t3 = time.time()
            # 使用处理后的图像或ROI进行检测
            detect_image = processing_result.processed
            if processing_result.roi_images:
                # 使用第一个ROI
                roi_name = list(processing_result.roi_images.keys())[0]
                detect_image = processing_result.roi_images[roi_name]
            
            ai_result = self.detector.detect(detect_image)
            cycle.ai_detection_time = (time.time() - t3) * 1000
            
            # 6. 处理结果
            cycle.result = ai_result.result.value
            cycle.score = ai_result.confidence
            
            # 7. 发送结果到通讯模块
            t4 = time.time()
            self._send_results(cycle, ai_result, processing_result)
            cycle.communication_time = (time.time() - t4) * 1000
            
            # 8. 计算总时间
            cycle.total_time = (time.time() - cycle.start_time) * 1000
            
            # 9. 更新统计
            self._update_statistics(cycle)
            
            # 10. 检查周期时间
            self._check_cycle_time(cycle)
            
            logger.debug(f"Inspection cycle {cycle.cycle_id} completed: "
                        f"result={cycle.result}, score={cycle.score:.3f}, "
                        f"time={cycle.total_time:.1f}ms")
            
        except Exception as e:
            logger.error(f"Inspection cycle {cycle.cycle_id} failed: {e}")
            cycle.error_code = self._get_error_code(e)
            self._handle_error(cycle.error_code, str(e))
    
    def _capture_image(self) -> Optional[ImageData]:
        """采集图像"""
        if not self.camera:
            return None
        
        # 根据触发模式采集
        trigger_mode = self.config.get("camera", {}).get("trigger", {}).get("mode")
        
        if trigger_mode == "Software":
            # 软件触发
            self.camera.trigger_software()
        
        # 获取图像
        return self.camera.grab_image(timeout_ms=1000)
    
    def _send_results(self, cycle: InspectionCycle, 
                     ai_result: AIResult,
                     processing_result: ProcessingResult):
        """发送检测结果到通讯模块"""
        # TCP
        if self.tcp_server:
            self.tcp_server.send_inspection_result(
                result=cycle.result,
                score=cycle.score,
                error_code=cycle.error_code,
                cycle_time_ms=cycle.total_time,
                image_id=str(cycle.cycle_id),
                details={
                    "processing_time_ms": cycle.processing_time,
                    "ai_time_ms": cycle.ai_detection_time,
                    "ai_details": ai_result.details
                }
            )
        
        # Modbus
        if self.modbus_server:
            self.modbus_server.update_inspection_result(
                result=cycle.result,
                score=cycle.score,
                error_code=cycle.error_code,
                cycle_time_ms=int(cycle.total_time)
            )
        
        # S7
        if self.s7_client:
            self.s7_client.update_inspection_result(
                result=cycle.result,
                score=cycle.score,
                error_code=cycle.error_code,
                cycle_time_ms=int(cycle.total_time)
            )
    
    def _update_statistics(self, cycle: InspectionCycle):
        """更新统计信息"""
        with self.lock:
            self.stats["total_cycles"] += 1
            
            if cycle.result == "pass":
                self.stats["pass_count"] += 1
            elif cycle.result == "fail":
                self.stats["fail_count"] += 1
            elif cycle.error_code > 0:
                self.stats["error_count"] += 1
            
            # 更新平均周期时间
            alpha = 0.1
            self.stats["avg_cycle_time_ms"] = \
                alpha * cycle.total_time + \
                (1 - alpha) * self.stats["avg_cycle_time_ms"]
            
            self.stats["uptime"] = time.time() - self.stats["start_time"]
    
    def _check_cycle_time(self, cycle: InspectionCycle):
        """检查周期时间是否超限"""
        max_cycle_time = self.config.get("timing", {}).get("cycle_budget_ms", 120)
        
        if cycle.total_time > max_cycle_time:
            logger.warning(f"Cycle time exceeded: {cycle.total_time:.1f}ms > {max_cycle_time}ms")
            self._handle_error(8000, f"Cycle time exceeded: {cycle.total_time:.1f}ms")
    
    def _update_performance_metrics(self):
        """更新性能指标到通讯模块"""
        if self.modbus_server:
            self.modbus_server.update_performance_metrics(
                camera_fps=self.performance_data["camera_fps"],
                light_temp=self.performance_data["light_temp"],
                cpu_usage=self.performance_data["cpu_percent"],
                memory_usage=self.performance_data["memory_percent"]
            )
    
    def _update_system_status(self):
        """更新系统状态到通讯模块"""
        camera_ok = self.camera and self.camera.get_status().value == 1
        light_ok = self.light and self.light.get_status().connected
        ai_ok = self.detector is not None
        comm_ok = True  # 简化判断
        
        if self.modbus_server:
            self.modbus_server.update_system_status(
                camera_ok, light_ok, ai_ok, comm_ok
            )
        
        if self.s7_client:
            self.s7_client.update_system_status(
                camera_ok, light_ok, ai_ok, comm_ok
            )
    
    def _on_frame_received(self, image_data: ImageData):
        """相机帧接收回调"""
        # 连续模式下的帧处理
        pass
    
    def _on_camera_error(self, error_code: int, error_msg: str):
        """相机错误回调"""
        logger.error(f"Camera error {error_code}: {error_msg}")
        self._handle_error(error_code, error_msg)
    
    def _handle_error(self, error_code: int, error_msg: str):
        """处理错误"""
        # 查找错误定义
        error_info = self.error_codes.get("error_codes", {}).get(str(error_code), {})
        
        logger.error(f"Error {error_code}: {error_info.get('name', 'UNKNOWN')} - {error_msg}")
        
        # 执行恢复策略
        recovery = error_info.get("recovery", "none")
        if recovery == "reconnect":
            # 重连设备
            pass
        elif recovery == "retry":
            # 重试操作
            pass
        elif recovery == "use_default":
            # 使用默认值
            pass
    
    def _get_error_code(self, exception: Exception) -> int:
        """根据异常获取错误码"""
        # 简化的错误码映射
        error_msg = str(exception).lower()
        
        if "camera" in error_msg:
            return 1000
        elif "light" in error_msg:
            return 2000
        elif "ai" in error_msg:
            return 3000
        elif "tcp" in error_msg:
            return 4000
        elif "modbus" in error_msg:
            return 5000
        elif "s7" in error_msg:
            return 6000
        else:
            return 9999
    
    def get_status(self) -> Dict[str, Any]:
        """获取系统状态"""
        with self.lock:
            return {
                "state": self.state.value,
                "mode": self.mode.value,
                "stats": self.stats.copy(),
                "performance": self.performance_data.copy(),
                "current_cycle": {
                    "id": self.current_cycle.cycle_id if self.current_cycle else 0,
                    "result": self.current_cycle.result if self.current_cycle else None,
                    "score": self.current_cycle.score if self.current_cycle else 0
                }
            }
    
    def set_mode(self, mode: InspectionMode):
        """设置检测模式"""
        self.mode = mode
        logger.info(f"Inspection mode set to {mode.value}")
    
    def trigger_inspection(self):
        """手动触发检测"""
        if self.mode == InspectionMode.MANUAL:
            threading.Thread(target=self._perform_inspection).start()

if __name__ == "__main__":
    # 测试主控制器
    config_file = "/workspace/vision_inspection_system/config/system_config.json"
    
    controller = MainController(config_file)
    
    if controller.initialize():
        controller.start()
        
        try:
            # 运行一段时间
            time.sleep(60)
        except KeyboardInterrupt:
            pass
        
        controller.stop()
        controller.shutdown()