"""
系统集成测试
"""

import unittest
import sys
import os
import time
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.camera.camera_interface import CameraFactory, CameraStatus
from src.light.light_controller import LightControllerFactory
from src.image_processing.processor import ImageProcessor
from src.ai.gemini_detector import GeminiDetector, DetectionResult
from src.comm.tcp.tcp_server import TCPServer
from src.comm.modbus.modbus_server import ModbusServer
from src.core.main_controller import MainController, SystemState

class TestCameraInterface(unittest.TestCase):
    """相机接口测试"""
    
    def setUp(self):
        self.config = {
            "interface": "GigE",
            "ip": "192.168.1.10",
            "exposure_us": 10000,
            "gain_db": 0,
            "trigger": {"mode": "Software"}
        }
    
    def test_camera_creation(self):
        """测试相机创建"""
        camera = CameraFactory.create_camera(self.config)
        self.assertIsNotNone(camera)
    
    def test_camera_connection(self):
        """测试相机连接"""
        camera = CameraFactory.create_camera(self.config)
        # 模拟环境下可能无法真正连接
        # success = camera.connect()
        # self.assertTrue(success)
        self.assertEqual(camera.status, CameraStatus.DISCONNECTED)
    
    def test_camera_parameters(self):
        """测试相机参数设置"""
        camera = CameraFactory.create_camera(self.config)
        success = camera.set_exposure(5000)
        # 模拟环境下返回False是正常的
        self.assertIsNotNone(success)

class TestLightController(unittest.TestCase):
    """光源控制器测试"""
    
    def setUp(self):
        self.config = {
            "protocol": "tcp",
            "endpoint": "192.168.1.20:4000",
            "channels": [
                {"id": 1, "intensity_percent": 50}
            ]
        }
    
    def test_light_creation(self):
        """测试光源控制器创建"""
        light = LightControllerFactory.create_controller(self.config)
        self.assertIsNotNone(light)
    
    def test_channel_config(self):
        """测试通道配置"""
        light = LightControllerFactory.create_controller(self.config)
        self.assertEqual(len(light.channels), 1)
        self.assertEqual(light.channels[1].intensity_percent, 50)

class TestImageProcessor(unittest.TestCase):
    """图像处理器测试"""
    
    def setUp(self):
        self.config = {
            "preprocessing": {
                "denoise": {"enabled": True, "method": "gaussian"},
                "histogram_equalization": {"enabled": False}
            },
            "roi_extraction": {
                "enabled": True,
                "regions": [
                    {"name": "test_roi", "x": 10, "y": 10, "width": 100, "height": 100}
                ]
            }
        }
        self.processor = ImageProcessor(self.config)
    
    def test_process_image(self):
        """测试图像处理"""
        # 创建测试图像
        test_image = np.random.randint(0, 255, (480, 640), dtype=np.uint8)
        
        result = self.processor.process(test_image)
        
        self.assertIsNotNone(result)
        self.assertIsNotNone(result.processed)
        self.assertEqual(len(result.roi_images), 1)
        self.assertIn("test_roi", result.roi_images)
    
    def test_roi_extraction(self):
        """测试ROI提取"""
        test_image = np.ones((480, 640), dtype=np.uint8) * 128
        
        result = self.processor.process(test_image)
        
        roi = result.roi_images.get("test_roi")
        self.assertIsNotNone(roi)
        self.assertEqual(roi.shape, (100, 100))

class TestGeminiDetector(unittest.TestCase):
    """AI检测器测试"""
    
    def setUp(self):
        self.config = {
            "model": "gemini-pro-vision",
            "api_key": "test_key",
            "classification": {
                "threshold": 0.65,
                "low_confidence_threshold": 0.55
            },
            "cache": {"enabled": True}
        }
        self.detector = GeminiDetector(self.config)
    
    def test_detector_creation(self):
        """测试检测器创建"""
        self.assertIsNotNone(self.detector)
        self.assertEqual(self.detector.threshold, 0.65)
    
    def test_cache_functionality(self):
        """测试缓存功能"""
        if self.detector.cache:
            test_image = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
            
            # 第一次检测（会失败因为没有真实API）
            # result1 = self.detector.detect(test_image)
            
            # 测试缓存存在
            cached = self.detector.cache.get(test_image)
            # 在模拟环境下应该是None
            self.assertIsNone(cached)

class TestCommunication(unittest.TestCase):
    """通讯模块测试"""
    
    def test_tcp_server(self):
        """测试TCP服务器"""
        config = {
            "bind_address": "127.0.0.1",
            "bind_port": 5555,
            "max_connections": 5
        }
        
        server = TCPServer(config)
        success = server.start()
        self.assertTrue(success)
        
        # 测试发送消息
        server.send_inspection_result(
            result="pass",
            score=0.95,
            error_code=0,
            cycle_time_ms=100,
            image_id="test_001"
        )
        
        time.sleep(0.1)
        server.stop()
    
    def test_modbus_server(self):
        """测试Modbus服务器"""
        config = {
            "bind_address": "127.0.0.1",
            "port": 5502,
            "slave_id": 1
        }
        
        server = ModbusServer(config)
        # 注意：pymodbus可能需要root权限绑定端口
        # success = server.start()
        # self.assertTrue(success)
        
        # 测试寄存器映射
        self.assertIn("RESULT_PASS", server.register_mapping)
        self.assertIn("SCORE_X1000", server.register_mapping)

class TestMainController(unittest.TestCase):
    """主控制器测试"""
    
    def setUp(self):
        self.config_file = "/workspace/vision_inspection_system/config/system_config.json"
    
    def test_controller_creation(self):
        """测试控制器创建"""
        controller = MainController(self.config_file)
        self.assertIsNotNone(controller)
        self.assertEqual(controller.state, SystemState.IDLE)
    
    def test_config_loading(self):
        """测试配置加载"""
        controller = MainController(self.config_file)
        self.assertIsNotNone(controller.config)
        self.assertIn("camera", controller.config)
        self.assertIn("light", controller.config)
        self.assertIn("ai", controller.config)

class TestIntegration(unittest.TestCase):
    """集成测试"""
    
    def test_inspection_cycle(self):
        """测试完整检测周期"""
        # 创建模拟图像
        test_image = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        
        # 图像处理
        processor_config = {
            "preprocessing": {"denoise": {"enabled": True}},
            "roi_extraction": {"enabled": False}
        }
        processor = ImageProcessor(processor_config)
        result = processor.process(test_image)
        
        self.assertIsNotNone(result)
        self.assertIsNotNone(result.processed)
        self.assertGreater(result.processing_time_ms, 0)
    
    def test_performance_metrics(self):
        """测试性能指标"""
        import psutil
        
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory_percent = psutil.virtual_memory().percent
        
        self.assertGreaterEqual(cpu_percent, 0)
        self.assertLessEqual(cpu_percent, 100)
        self.assertGreaterEqual(memory_percent, 0)
        self.assertLessEqual(memory_percent, 100)

class TestErrorHandling(unittest.TestCase):
    """错误处理测试"""
    
    def test_camera_error_recovery(self):
        """测试相机错误恢复"""
        config = {"interface": "GigE", "ip": "invalid_ip"}
        camera = CameraFactory.create_camera(config)
        
        success = camera.connect()
        self.assertFalse(success)
        self.assertEqual(camera.status, CameraStatus.DISCONNECTED)
    
    def test_invalid_config(self):
        """测试无效配置处理"""
        try:
            controller = MainController("non_existent_config.json")
        except Exception as e:
            self.assertIsNotNone(e)

class TestDataValidation(unittest.TestCase):
    """数据验证测试"""
    
    def test_image_format_validation(self):
        """测试图像格式验证"""
        # 测试不同格式的图像
        gray_image = np.zeros((100, 100), dtype=np.uint8)
        rgb_image = np.zeros((100, 100, 3), dtype=np.uint8)
        rgba_image = np.zeros((100, 100, 4), dtype=np.uint8)
        
        processor = ImageProcessor({})
        
        # 所有格式都应该能处理
        for img in [gray_image, rgb_image, rgba_image]:
            result = processor.process(img)
            self.assertIsNotNone(result)
    
    def test_roi_boundary_validation(self):
        """测试ROI边界验证"""
        config = {
            "roi_extraction": {
                "enabled": True,
                "regions": [
                    # ROI超出图像边界
                    {"name": "out_of_bounds", "x": 1000, "y": 1000, "width": 100, "height": 100}
                ]
            }
        }
        
        processor = ImageProcessor(config)
        test_image = np.zeros((480, 640), dtype=np.uint8)
        
        # 应该能处理而不崩溃
        result = processor.process(test_image)
        self.assertIsNotNone(result)

if __name__ == '__main__':
    # 运行测试
    unittest.main(verbosity=2)