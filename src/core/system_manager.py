"""
系统管理器
整合所有组件，提供统一的系统控制接口
"""

import asyncio
import time
import json
from typing import Dict, Any, Optional
from pathlib import Path
from loguru import logger

from ..camera.camera_manager import CameraManager
from ..camera.camera_interface import CameraConfig
from ..light.light_manager import LightManager
from ..light.light_interface import LightConfig, ChannelConfig
from ..image.image_processor import ImageProcessor, ProcessingParams
from ..image.roi_extractor import ROIExtractor, ROIRegion
from ..ai.gemini_classifier import GeminiClassifier
from ..ai.classification_result import ClassificationConfig
from ..comm.tcp_server import TCPServer
from ..comm.message_types import SystemStatus, SystemState, InspectionResult, TCPMessage
from .inspection_controller import InspectionController


class SystemManager:
    """系统管理器"""
    
    def __init__(self, config_file: str):
        self.config_file = config_file
        self.config = {}
        self.running = False
        self.start_time = 0.0
        
        # 组件实例
        self.camera_manager: Optional[CameraManager] = None
        self.light_manager: Optional[LightManager] = None
        self.image_processor: Optional[ImageProcessor] = None
        self.roi_extractor: Optional[ROIExtractor] = None
        self.ai_classifier: Optional[GeminiClassifier] = None
        self.tcp_server: Optional[TCPServer] = None
        self.inspection_controller: Optional[InspectionController] = None
        
        # 系统状态
        self.system_status = SystemStatus(
            state=SystemState.IDLE,
            timestamp=time.time(),
            uptime_seconds=0.0
        )
        
        # 后台任务
        self._status_update_task: Optional[asyncio.Task] = None
        self._heartbeat_counter = 0
        
        logger.info(f"System manager created with config: {config_file}")
    
    async def initialize(self) -> bool:
        """初始化系统"""
        try:
            logger.info("Initializing system components...")
            
            # 加载配置
            if not self._load_config():
                return False
            
            # 初始化各组件
            if not await self._initialize_camera():
                return False
            
            if not await self._initialize_light():
                return False
            
            if not await self._initialize_image_processing():
                return False
            
            if not await self._initialize_ai():
                return False
            
            if not await self._initialize_communication():
                return False
            
            if not await self._initialize_inspection_controller():
                return False
            
            logger.info("All system components initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"System initialization failed: {e}")
            return False
    
    def _load_config(self) -> bool:
        """加载配置文件"""
        try:
            config_path = Path(self.config_file)
            if not config_path.exists():
                logger.error(f"Configuration file not found: {self.config_file}")
                return False
            
            with open(config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
            
            logger.info("Configuration loaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load configuration: {e}")
            return False
    
    async def _initialize_camera(self) -> bool:
        """初始化相机"""
        try:
            camera_config_data = self.config.get("camera", {})
            
            # 创建相机配置
            camera_config = CameraConfig(
                interface=camera_config_data.get("interface", "GigE"),
                ip=camera_config_data.get("ip"),
                port=camera_config_data.get("port", 3956),
                timeout_ms=camera_config_data.get("timeout_ms", 5000),
                exposure_us=camera_config_data.get("exposure_us", 8000),
                gain_db=camera_config_data.get("gain_db", 6.0),
                gamma=camera_config_data.get("gamma", 1.0),
                pixel_format=camera_config_data.get("pixel_format", "Mono8"),
                roi_x=camera_config_data.get("roi", {}).get("x", 0),
                roi_y=camera_config_data.get("roi", {}).get("y", 0),
                roi_width=camera_config_data.get("roi", {}).get("w", 1920),
                roi_height=camera_config_data.get("roi", {}).get("h", 1080),
                frame_rate=camera_config_data.get("acquisition", {}).get("frame_rate", 30.0)
            )
            
            # 创建相机管理器
            self.camera_manager = CameraManager(camera_config)
            
            # 初始化相机
            if not await self.camera_manager.initialize():
                logger.error("Camera initialization failed")
                return False
            
            logger.info("Camera initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Camera initialization error: {e}")
            return False
    
    async def _initialize_light(self) -> bool:
        """初始化光源"""
        try:
            light_config_data = self.config.get("light", {})
            
            # 创建通道配置
            channels = []
            for ch_data in light_config_data.get("channels", []):
                channel = ChannelConfig(
                    channel=ch_data.get("ch", 1),
                    name=ch_data.get("name", f"Channel {ch_data.get('ch', 1)}"),
                    intensity=ch_data.get("intensity", 50),
                    pulse_width_us=ch_data.get("pulse_us", 5000),
                    trigger_delay_us=ch_data.get("trigger_delay_us", 0)
                )
                channels.append(channel)
            
            # 创建光源配置
            light_config = LightConfig(
                controller_model=light_config_data.get("controller", "Generic"),
                protocol=light_config_data.get("protocol", "TCP"),
                endpoint=light_config_data.get("endpoint", "tcp://192.168.1.20:4000"),
                timeout_ms=light_config_data.get("timeout_ms", 1000),
                retry_attempts=light_config_data.get("fallback", {}).get("retry_attempts", 2),
                channels=channels,
                pre_trigger_on_time_ms=light_config_data.get("sequence", {}).get("pre_trigger_on_time_ms", 10),
                post_trigger_off_time_ms=light_config_data.get("sequence", {}).get("post_trigger_off_time_ms", 5),
                fallback_intensity=light_config_data.get("fallback", {}).get("intensity", 50)
            )
            
            # 创建光源管理器
            self.light_manager = LightManager(light_config)
            
            # 初始化光源
            if not await self.light_manager.initialize():
                logger.error("Light controller initialization failed")
                return False
            
            logger.info("Light controller initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Light initialization error: {e}")
            return False
    
    async def _initialize_image_processing(self) -> bool:
        """初始化图像处理"""
        try:
            processing_config_data = self.config.get("image_processing", {})
            
            # 创建图像处理参数
            preprocessing = processing_config_data.get("preprocessing", {})
            processing_params = ProcessingParams(
                denoise_enabled=preprocessing.get("denoise", {}).get("enabled", True),
                denoise_method=preprocessing.get("denoise", {}).get("method", "gaussian"),
                denoise_kernel_size=preprocessing.get("denoise", {}).get("kernel_size", 3),
                denoise_sigma=preprocessing.get("denoise", {}).get("sigma", 0.8),
                histogram_equalization=preprocessing.get("histogram_equalization", {}).get("enabled", False),
                clahe_enabled=preprocessing.get("histogram_equalization", {}).get("enabled", False),
                clahe_clip_limit=preprocessing.get("histogram_equalization", {}).get("clip_limit", 2.0),
                geometric_correction=preprocessing.get("geometric_correction", {}).get("enabled", False)
            )
            
            # 创建图像处理器
            self.image_processor = ImageProcessor(processing_params)
            
            # 创建ROI提取器
            roi_regions = []
            roi_config = processing_config_data.get("roi_extraction", {})
            if roi_config.get("enabled", False):
                for region_data in roi_config.get("regions", []):
                    region = ROIRegion(
                        name=region_data.get("name", "roi"),
                        x=region_data.get("x", 0),
                        y=region_data.get("y", 0),
                        width=region_data.get("w", 800),
                        height=region_data.get("h", 600),
                        rotation=region_data.get("rotation", 0)
                    )
                    roi_regions.append(region)
            
            self.roi_extractor = ROIExtractor(roi_regions)
            
            logger.info("Image processing initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Image processing initialization error: {e}")
            return False
    
    async def _initialize_ai(self) -> bool:
        """初始化AI分类器"""
        try:
            ai_config_data = self.config.get("ai", {})
            
            # 创建AI配置
            classification_config = ClassificationConfig(
                model_name=ai_config_data.get("model", "gemini-1.5-flash"),
                api_key_env=ai_config_data.get("api_key_env", "GEMINI_API_KEY"),
                pass_threshold=ai_config_data.get("classification", {}).get("threshold", 0.65),
                low_confidence_threshold=ai_config_data.get("classification", {}).get("low_conf_threshold", 0.55),
                hysteresis_enabled=ai_config_data.get("classification", {}).get("hysteresis", {}).get("enabled", True),
                pass_to_fail_threshold=ai_config_data.get("classification", {}).get("hysteresis", {}).get("pass_to_fail", 0.6),
                fail_to_pass_threshold=ai_config_data.get("classification", {}).get("hysteresis", {}).get("fail_to_pass", 0.7),
                timeout_ms=ai_config_data.get("request", {}).get("timeout_ms", 3000),
                retry_attempts=ai_config_data.get("request", {}).get("retries", 2),
                retry_delay_ms=ai_config_data.get("request", {}).get("retry_delay_ms", 500),
                max_image_size=ai_config_data.get("request", {}).get("max_image_size", 1024),
                compression_quality=ai_config_data.get("request", {}).get("compression_quality", 85),
                system_prompt=ai_config_data.get("prompt", {}).get("system", "You are an industrial quality inspector."),
                user_prompt_template=ai_config_data.get("prompt", {}).get("user_template", "Inspect this product image for defects.")
            )
            
            # 创建AI分类器
            self.ai_classifier = GeminiClassifier(classification_config)
            
            logger.info("AI classifier initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"AI initialization error: {e}")
            return False
    
    async def _initialize_communication(self) -> bool:
        """初始化通讯"""
        try:
            comm_config = self.config.get("communication", {})
            
            # 初始化TCP服务器
            tcp_config = comm_config.get("tcp", {})
            if tcp_config.get("enabled", True):
                self.tcp_server = TCPServer(
                    host=tcp_config.get("bind_ip", "0.0.0.0"),
                    port=tcp_config.get("port", 5001),
                    max_connections=tcp_config.get("max_connections", 10)
                )
                
                # 设置消息处理器
                self.tcp_server.set_message_handler(self._handle_tcp_message)
                
                # 启动TCP服务器
                if not await self.tcp_server.start():
                    logger.error("TCP server startup failed")
                    return False
            
            logger.info("Communication initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Communication initialization error: {e}")
            return False
    
    async def _initialize_inspection_controller(self) -> bool:
        """初始化检测控制器"""
        try:
            # 创建检测控制器
            self.inspection_controller = InspectionController(
                camera_manager=self.camera_manager,
                light_manager=self.light_manager,
                image_processor=self.image_processor,
                roi_extractor=self.roi_extractor,
                ai_classifier=self.ai_classifier
            )
            
            # 设置回调函数
            self.inspection_controller.set_result_callback(self._on_inspection_result)
            self.inspection_controller.set_error_callback(self._on_inspection_error)
            
            logger.info("Inspection controller initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Inspection controller initialization error: {e}")
            return False
    
    async def start(self) -> bool:
        """启动系统"""
        try:
            logger.info("Starting system...")
            
            # 启动检测控制器
            if not await self.inspection_controller.start():
                logger.error("Failed to start inspection controller")
                return False
            
            # 启动状态更新任务
            self._status_update_task = asyncio.create_task(self._status_update_loop())
            
            self.running = True
            self.start_time = time.time()
            self.system_status.state = SystemState.RUNNING
            
            logger.info("System started successfully")
            return True
            
        except Exception as e:
            logger.error(f"System startup failed: {e}")
            return False
    
    async def shutdown(self) -> None:
        """关闭系统"""
        try:
            logger.info("Shutting down system...")
            
            self.running = False
            self.system_status.state = SystemState.MAINTENANCE
            
            # 停止状态更新任务
            if self._status_update_task:
                self._status_update_task.cancel()
                try:
                    await self._status_update_task
                except asyncio.CancelledError:
                    pass
            
            # 关闭检测控制器
            if self.inspection_controller:
                await self.inspection_controller.stop()
            
            # 关闭通讯服务器
            if self.tcp_server:
                await self.tcp_server.stop()
            
            # 关闭各组件
            if self.camera_manager:
                await self.camera_manager.shutdown()
            
            if self.light_manager:
                await self.light_manager.shutdown()
            
            logger.info("System shutdown complete")
            
        except Exception as e:
            logger.error(f"System shutdown error: {e}")
    
    async def _status_update_loop(self):
        """状态更新循环"""
        while self.running:
            try:
                await asyncio.sleep(10)  # 每10秒更新一次
                await self._update_system_status()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Status update error: {e}")
    
    async def _update_system_status(self):
        """更新系统状态"""
        try:
            current_time = time.time()
            
            # 更新基本信息
            self.system_status.timestamp = current_time
            self.system_status.uptime_seconds = current_time - self.start_time
            self.system_status.heartbeat = self._heartbeat_counter
            self._heartbeat_counter += 1
            
            # 更新组件状态
            self.system_status.camera_connected = (
                self.camera_manager and self.camera_manager.is_connected()
            )
            self.system_status.light_connected = (
                self.light_manager and self.light_manager.is_connected()
            )
            self.system_status.ai_available = (
                self.ai_classifier is not None
            )
            
            # 更新性能指标
            if self.inspection_controller:
                stats = self.inspection_controller.get_stats()
                self.system_status.total_inspections = stats.total_inspections
                self.system_status.pass_count = stats.pass_count
                self.system_status.fail_count = stats.fail_count
                self.system_status.error_count = stats.error_count
                self.system_status.average_cycle_time_ms = stats.average_time_ms
            
            # 发送状态更新
            if self.tcp_server:
                await self.tcp_server.send_system_status(self.system_status)
            
        except Exception as e:
            logger.error(f"Failed to update system status: {e}")
    
    def _handle_tcp_message(self, client_id: str, message: TCPMessage) -> Optional[TCPMessage]:
        """处理TCP消息"""
        try:
            if message.message_type == "command":
                return self._handle_command_message(message)
            elif message.message_type == "get_status":
                return self._handle_status_request()
            else:
                return TCPMessage.create_response(
                    success=False,
                    message=f"Unknown message type: {message.message_type}"
                )
                
        except Exception as e:
            logger.error(f"TCP message handling error: {e}")
            return TCPMessage.create_response(
                success=False,
                message=f"Message handling error: {str(e)}"
            )
    
    def _handle_command_message(self, message: TCPMessage) -> TCPMessage:
        """处理命令消息"""
        try:
            data = message.data
            command = data.get("command")
            
            if command == "single_inspection":
                # 触发单次检测
                asyncio.create_task(self._trigger_single_inspection())
                return TCPMessage.create_response(
                    success=True,
                    message="Single inspection triggered"
                )
            elif command == "get_stats":
                # 获取统计信息
                stats_data = {}
                if self.inspection_controller:
                    stats = self.inspection_controller.get_stats()
                    stats_data = {
                        "total_inspections": stats.total_inspections,
                        "pass_count": stats.pass_count,
                        "fail_count": stats.fail_count,
                        "error_count": stats.error_count,
                        "pass_rate": stats.get_pass_rate(),
                        "average_time_ms": stats.average_time_ms
                    }
                
                return TCPMessage.create_response(
                    success=True,
                    message="Statistics retrieved",
                    data=stats_data
                )
            else:
                return TCPMessage.create_response(
                    success=False,
                    message=f"Unknown command: {command}"
                )
                
        except Exception as e:
            return TCPMessage.create_response(
                success=False,
                message=f"Command execution error: {str(e)}"
            )
    
    def _handle_status_request(self) -> TCPMessage:
        """处理状态请求"""
        status_data = self.system_status.to_dict()
        return TCPMessage.create_response(
            success=True,
            message="System status retrieved",
            data=status_data
        )
    
    async def _trigger_single_inspection(self):
        """触发单次检测"""
        try:
            if self.inspection_controller and self.inspection_controller.is_running():
                await self.inspection_controller.single_inspection()
            else:
                logger.warning("Cannot trigger inspection: controller not running")
        except Exception as e:
            logger.error(f"Single inspection trigger error: {e}")
    
    def _on_inspection_result(self, result: InspectionResult):
        """检测结果回调"""
        try:
            logger.info(f"Inspection result: {result.result.value} "
                       f"(confidence: {result.confidence:.3f}, "
                       f"time: {result.total_time_ms:.1f}ms)")
            
            # 发送结果到TCP客户端
            if self.tcp_server:
                asyncio.create_task(self.tcp_server.send_inspection_result(result))
                
        except Exception as e:
            logger.error(f"Inspection result callback error: {e}")
    
    def _on_inspection_error(self, error_message: str, error_code: int):
        """检测错误回调"""
        logger.error(f"Inspection error {error_code}: {error_message}")
        self.system_status.last_error_message = error_message
        
        if error_code not in self.system_status.active_errors:
            self.system_status.active_errors.append(error_code)
    
    async def health_check(self) -> Dict[str, Any]:
        """系统健康检查"""
        try:
            health_info = {
                "system_state": self.system_status.state.value,
                "uptime_seconds": self.system_status.uptime_seconds,
                "components": {}
            }
            
            # 检查各组件健康状态
            if self.camera_manager:
                health_info["components"]["camera"] = await self.camera_manager.get_status()
            
            if self.light_manager:
                health_info["components"]["light"] = await self.light_manager.get_status()
            
            if self.ai_classifier:
                health_info["components"]["ai"] = self.ai_classifier.health_check()
            
            if self.inspection_controller:
                health_info["components"]["inspection"] = await self.inspection_controller.health_check()
            
            if self.tcp_server:
                health_info["components"]["tcp"] = self.tcp_server.get_statistics()
            
            return health_info
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}
    
    async def run_system_tests(self) -> Dict[str, Dict[str, Any]]:
        """运行系统测试"""
        test_results = {}
        
        try:
            # 测试相机
            test_results["camera_test"] = await self._test_camera()
            
            # 测试光源
            test_results["light_test"] = await self._test_light()
            
            # 测试AI
            test_results["ai_test"] = await self._test_ai()
            
            # 测试通讯
            test_results["communication_test"] = await self._test_communication()
            
            # 测试完整检测流程
            test_results["full_inspection_test"] = await self._test_full_inspection()
            
        except Exception as e:
            logger.error(f"System test error: {e}")
            test_results["system_test_error"] = {
                "success": False,
                "error": str(e)
            }
        
        return test_results
    
    async def _test_camera(self) -> Dict[str, Any]:
        """测试相机"""
        try:
            if not self.camera_manager:
                return {"success": False, "error": "Camera manager not initialized"}
            
            # 检查连接状态
            if not self.camera_manager.is_connected():
                return {"success": False, "error": "Camera not connected"}
            
            # 尝试抓取一帧
            frame_data = await self.camera_manager.grab_frame(timeout_ms=3000)
            if not frame_data:
                return {"success": False, "error": "Failed to grab frame"}
            
            return {
                "success": True,
                "frame_size": f"{frame_data.width}x{frame_data.height}",
                "pixel_format": frame_data.pixel_format
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _test_light(self) -> Dict[str, Any]:
        """测试光源"""
        try:
            if not self.light_manager:
                return {"success": False, "error": "Light manager not initialized"}
            
            # 检查连接状态
            if not self.light_manager.is_connected():
                return {"success": False, "error": "Light controller not connected"}
            
            # 测试光照序列
            if not await self.light_manager.execute_lighting_sequence():
                return {"success": False, "error": "Failed to execute lighting sequence"}
            
            await asyncio.sleep(0.1)  # 短暂等待
            
            if not await self.light_manager.finish_lighting_sequence():
                return {"success": False, "error": "Failed to finish lighting sequence"}
            
            return {"success": True}
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _test_ai(self) -> Dict[str, Any]:
        """测试AI"""
        try:
            if not self.ai_classifier:
                return {"success": False, "error": "AI classifier not initialized"}
            
            # 创建测试图像
            import numpy as np
            test_image = np.ones((480, 640, 3), dtype=np.uint8) * 128
            
            # 执行分类
            result = await self.ai_classifier.classify_image(test_image)
            if result.is_error():
                return {"success": False, "error": result.error_message}
            
            return {
                "success": True,
                "result": result.status.value,
                "confidence": result.confidence,
                "processing_time_ms": result.processing_time_ms
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _test_communication(self) -> Dict[str, Any]:
        """测试通讯"""
        try:
            if not self.tcp_server:
                return {"success": False, "error": "TCP server not initialized"}
            
            if not self.tcp_server.is_running():
                return {"success": False, "error": "TCP server not running"}
            
            stats = self.tcp_server.get_statistics()
            
            return {
                "success": True,
                "tcp_running": stats["running"],
                "client_count": stats["current_connections"]
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def _test_full_inspection(self) -> Dict[str, Any]:
        """测试完整检测流程"""
        try:
            if not self.inspection_controller:
                return {"success": False, "error": "Inspection controller not initialized"}
            
            if not self.inspection_controller.is_running():
                return {"success": False, "error": "Inspection controller not running"}
            
            # 执行单次检测
            result = await self.inspection_controller.single_inspection(save_image=False)
            
            return {
                "success": not result.is_error(),
                "result": result.result.value,
                "confidence": result.confidence,
                "total_time_ms": result.total_time_ms,
                "error_message": result.error_message
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}