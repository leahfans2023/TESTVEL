"""
集成测试
测试系统各组件的集成工作
"""

import pytest
import asyncio
import json
import numpy as np
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.core.system_manager import SystemManager
from src.core.inspection_controller import InspectionController
from src.comm.message_types import InspectionResult, InspectionStatus


class TestSystemIntegration:
    """系统集成测试"""
    
    @pytest.fixture
    def mock_config_file(self, tmp_path):
        """创建测试配置文件"""
        config = {
            "system": {
                "name": "Test System",
                "version": "1.0.0",
                "debug": True
            },
            "camera": {
                "interface": "USB",
                "exposure_us": 5000,
                "gain_db": 5.0,
                "roi": {"x": 0, "y": 0, "w": 640, "h": 480}
            },
            "light": {
                "controller": "Test",
                "protocol": "TCP",
                "endpoint": "tcp://localhost:4000",
                "channels": [
                    {"ch": 1, "name": "Test Light", "intensity": 50}
                ]
            },
            "image_processing": {
                "preprocessing": {
                    "denoise": {"enabled": True, "method": "gaussian"}
                },
                "roi_extraction": {
                    "enabled": False,
                    "regions": []
                }
            },
            "ai": {
                "model": "gemini-1.5-flash",
                "api_key_env": "TEST_GEMINI_API_KEY",
                "classification": {
                    "threshold": 0.65,
                    "hysteresis": {"enabled": True}
                },
                "request": {
                    "timeout_ms": 3000,
                    "retries": 2
                }
            },
            "communication": {
                "tcp": {
                    "enabled": True,
                    "bind_ip": "0.0.0.0",
                    "port": 5001
                }
            }
        }
        
        config_file = tmp_path / "test_config.json"
        config_file.write_text(json.dumps(config, indent=2))
        return str(config_file)
    
    @pytest.mark.asyncio
    async def test_system_manager_initialization(self, mock_config_file):
        """测试系统管理器初始化"""
        with patch.dict('os.environ', {'TEST_GEMINI_API_KEY': 'test_key'}):
            with patch('src.camera.camera_manager.CameraManager') as MockCameraManager, \
                 patch('src.light.light_manager.LightManager') as MockLightManager, \
                 patch('src.ai.gemini_classifier.GeminiClassifier') as MockGeminiClassifier, \
                 patch('src.comm.tcp_server.TCPServer') as MockTCPServer:
                
                # 设置mock对象
                mock_camera_manager = AsyncMock()
                mock_camera_manager.initialize.return_value = True
                MockCameraManager.return_value = mock_camera_manager
                
                mock_light_manager = AsyncMock()
                mock_light_manager.initialize.return_value = True
                MockLightManager.return_value = mock_light_manager
                
                mock_ai_classifier = Mock()
                MockGeminiClassifier.return_value = mock_ai_classifier
                
                mock_tcp_server = AsyncMock()
                mock_tcp_server.start.return_value = True
                MockTCPServer.return_value = mock_tcp_server
                
                # 创建系统管理器
                system_manager = SystemManager(mock_config_file)
                
                # 测试初始化
                result = await system_manager.initialize()
                assert result is True
                
                # 验证各组件被创建
                assert system_manager.camera_manager is not None
                assert system_manager.light_manager is not None
                assert system_manager.ai_classifier is not None
                assert system_manager.tcp_server is not None
                assert system_manager.inspection_controller is not None
    
    @pytest.mark.asyncio
    async def test_system_manager_startup_shutdown(self, mock_config_file):
        """测试系统启动和关闭"""
        with patch.dict('os.environ', {'TEST_GEMINI_API_KEY': 'test_key'}):
            with patch('src.camera.camera_manager.CameraManager') as MockCameraManager, \
                 patch('src.light.light_manager.LightManager') as MockLightManager, \
                 patch('src.ai.gemini_classifier.GeminiClassifier') as MockGeminiClassifier, \
                 patch('src.comm.tcp_server.TCPServer') as MockTCPServer:
                
                # 设置mock对象
                mock_camera_manager = AsyncMock()
                mock_camera_manager.initialize.return_value = True
                MockCameraManager.return_value = mock_camera_manager
                
                mock_light_manager = AsyncMock()
                mock_light_manager.initialize.return_value = True
                MockLightManager.return_value = mock_light_manager
                
                mock_ai_classifier = Mock()
                MockGeminiClassifier.return_value = mock_ai_classifier
                
                mock_tcp_server = AsyncMock()
                mock_tcp_server.start.return_value = True
                mock_tcp_server.stop.return_value = None
                MockTCPServer.return_value = mock_tcp_server
                
                # 创建系统管理器
                system_manager = SystemManager(mock_config_file)
                await system_manager.initialize()
                
                # 创建mock检测控制器
                mock_inspection_controller = AsyncMock()
                mock_inspection_controller.start.return_value = True
                mock_inspection_controller.stop.return_value = True
                system_manager.inspection_controller = mock_inspection_controller
                
                # 测试启动
                result = await system_manager.start()
                assert result is True
                assert system_manager.running is True
                
                # 验证检测控制器启动被调用
                mock_inspection_controller.start.assert_called_once()
                
                # 测试关闭
                await system_manager.shutdown()
                assert system_manager.running is False
                
                # 验证各组件关闭被调用
                mock_inspection_controller.stop.assert_called_once()
                mock_tcp_server.stop.assert_called_once()


class TestInspectionWorkflow:
    """检测工作流测试"""
    
    @pytest.fixture
    def mock_components(self):
        """创建mock组件"""
        # Mock相机管理器
        mock_camera_manager = AsyncMock()
        mock_camera_manager.is_connected.return_value = True
        mock_camera_manager.is_acquiring.return_value = True
        mock_camera_manager.start_acquisition.return_value = True
        mock_camera_manager.stop_acquisition.return_value = True
        
        # Mock帧数据
        mock_frame_data = Mock()
        mock_frame_data.image = np.ones((480, 640, 3), dtype=np.uint8) * 128
        mock_frame_data.timestamp = 1234567890.0
        mock_frame_data.frame_id = 1
        mock_frame_data.width = 640
        mock_frame_data.height = 480
        mock_frame_data.pixel_format = "RGB"
        mock_frame_data.exposure_time = 5000.0
        mock_frame_data.gain = 5.0
        
        mock_camera_manager.grab_frame.return_value = mock_frame_data
        
        # Mock光源管理器
        mock_light_manager = AsyncMock()
        mock_light_manager.is_connected.return_value = True
        mock_light_manager.execute_lighting_sequence.return_value = True
        mock_light_manager.finish_lighting_sequence.return_value = True
        
        # Mock图像处理器
        mock_image_processor = Mock()
        mock_processing_result = Mock()
        mock_processing_result.processed_image = np.ones((480, 640, 3), dtype=np.uint8) * 128
        mock_processing_result.original_image = np.ones((480, 640, 3), dtype=np.uint8) * 128
        mock_processing_result.processing_time_ms = 10.0
        mock_processing_result.applied_operations = ["denoising"]
        mock_processing_result.image_quality_score = 85.0
        mock_image_processor.process_frame.return_value = mock_processing_result
        
        # Mock ROI提取器
        mock_roi_extractor = Mock()
        mock_roi_extractor.get_enabled_region_count.return_value = 0
        mock_roi_extractor.extract_all_rois.return_value = {}
        
        # Mock AI分类器
        mock_ai_classifier = AsyncMock()
        mock_classification_result = Mock()
        mock_classification_result.status.value = "PASS"
        mock_classification_result.confidence = 0.85
        mock_classification_result.processing_time_ms = 200.0
        mock_classification_result.is_error.return_value = False
        mock_ai_classifier.classify_image.return_value = mock_classification_result
        
        return {
            "camera_manager": mock_camera_manager,
            "light_manager": mock_light_manager,
            "image_processor": mock_image_processor,
            "roi_extractor": mock_roi_extractor,
            "ai_classifier": mock_ai_classifier
        }
    
    @pytest.mark.asyncio
    async def test_single_inspection_success(self, mock_components):
        """测试单次检测成功流程"""
        # 创建检测控制器
        controller = InspectionController(
            camera_manager=mock_components["camera_manager"],
            light_manager=mock_components["light_manager"],
            image_processor=mock_components["image_processor"],
            roi_extractor=mock_components["roi_extractor"],
            ai_classifier=mock_components["ai_classifier"]
        )
        
        # 启动控制器
        await controller.start()
        
        # 执行单次检测
        result = await controller.single_inspection()
        
        # 验证结果
        assert result is not None
        assert result.sequence_id == 1
        assert result.total_time_ms > 0
        assert result.camera_time_ms > 0
        assert result.ai_time_ms > 0
        assert result.error_code == 0
        
        # 验证各组件方法被调用
        mock_components["light_manager"].execute_lighting_sequence.assert_called_once()
        mock_components["camera_manager"].grab_frame.assert_called_once()
        mock_components["light_manager"].finish_lighting_sequence.assert_called_once()
        mock_components["image_processor"].process_frame.assert_called_once()
        mock_components["ai_classifier"].classify_image.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_single_inspection_camera_failure(self, mock_components):
        """测试相机采集失败的检测流程"""
        # 模拟相机采集失败
        mock_components["camera_manager"].grab_frame.return_value = None
        
        controller = InspectionController(
            camera_manager=mock_components["camera_manager"],
            light_manager=mock_components["light_manager"],
            image_processor=mock_components["image_processor"],
            roi_extractor=mock_components["roi_extractor"],
            ai_classifier=mock_components["ai_classifier"]
        )
        
        await controller.start()
        
        # 执行单次检测
        result = await controller.single_inspection()
        
        # 验证错误结果
        assert result is not None
        assert result.result == InspectionStatus.ERROR
        assert result.error_code == 1001
        assert result.error_message == "Camera grab failed"
        
        # 验证光源关闭被调用
        mock_components["light_manager"].finish_lighting_sequence.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_single_inspection_light_failure(self, mock_components):
        """测试光源控制失败的检测流程"""
        # 模拟光源控制失败
        mock_components["light_manager"].execute_lighting_sequence.return_value = False
        
        controller = InspectionController(
            camera_manager=mock_components["camera_manager"],
            light_manager=mock_components["light_manager"],
            image_processor=mock_components["image_processor"],
            roi_extractor=mock_components["roi_extractor"],
            ai_classifier=mock_components["ai_classifier"]
        )
        
        await controller.start()
        
        # 执行单次检测
        result = await controller.single_inspection()
        
        # 验证错误结果
        assert result is not None
        assert result.result == InspectionStatus.ERROR
        assert result.error_code == 2001
        assert result.error_message == "Light control failed"
    
    @pytest.mark.asyncio
    async def test_inspection_statistics(self, mock_components):
        """测试检测统计功能"""
        controller = InspectionController(
            camera_manager=mock_components["camera_manager"],
            light_manager=mock_components["light_manager"],
            image_processor=mock_components["image_processor"],
            roi_extractor=mock_components["roi_extractor"],
            ai_classifier=mock_components["ai_classifier"]
        )
        
        await controller.start()
        
        # 执行多次检测
        for i in range(5):
            await controller.single_inspection()
        
        # 获取统计信息
        stats = controller.get_stats()
        
        # 验证统计信息
        assert stats.total_inspections == 5
        assert stats.pass_count >= 0
        assert stats.fail_count >= 0
        assert stats.error_count >= 0
        assert stats.average_time_ms > 0
    
    @pytest.mark.asyncio
    async def test_inspection_callback(self, mock_components):
        """测试检测结果回调"""
        callback_results = []
        
        def result_callback(result):
            callback_results.append(result)
        
        controller = InspectionController(
            camera_manager=mock_components["camera_manager"],
            light_manager=mock_components["light_manager"],
            image_processor=mock_components["image_processor"],
            roi_extractor=mock_components["roi_extractor"],
            ai_classifier=mock_components["ai_classifier"]
        )
        
        # 设置回调
        controller.set_result_callback(result_callback)
        
        await controller.start()
        
        # 执行检测
        await controller.single_inspection()
        
        # 验证回调被调用
        assert len(callback_results) == 1
        assert callback_results[0].sequence_id == 1


class TestCommunicationIntegration:
    """通讯集成测试"""
    
    @pytest.mark.asyncio
    async def test_tcp_message_handling(self):
        """测试TCP消息处理"""
        from src.comm.tcp_server import TCPServer
        from src.comm.message_types import TCPMessage
        
        # 创建TCP服务器
        server = TCPServer(host="127.0.0.1", port=0)  # 使用随机端口
        
        # 设置消息处理器
        received_messages = []
        
        def message_handler(client_id, message):
            received_messages.append((client_id, message))
            return TCPMessage.create_response(True, "Message received")
        
        server.set_message_handler(message_handler)
        
        # 由于这是单元测试，我们不启动实际的服务器
        # 而是直接测试消息处理逻辑
        test_message = TCPMessage(
            message_type="test",
            timestamp=1234567890.0,
            data={"test": "data"}
        )
        
        response = message_handler("test_client", test_message)
        
        assert response is not None
        assert response.data["success"] is True
        assert len(received_messages) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])