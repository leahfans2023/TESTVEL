"""
相机模块测试
"""

import pytest
import asyncio
import numpy as np
from unittest.mock import Mock, AsyncMock, patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from src.camera.camera_interface import CameraConfig, CameraStatus, TriggerMode
from src.camera.generic_camera import GenericCamera
from src.camera.camera_manager import CameraManager


class TestCameraInterface:
    """相机接口测试"""
    
    @pytest.fixture
    def camera_config(self):
        """测试用相机配置"""
        return CameraConfig(
            interface="USB",
            exposure_us=5000,
            gain_db=5.0,
            pixel_format="Mono8",
            roi_width=640,
            roi_height=480,
            frame_rate=25.0
        )
    
    def test_camera_config_creation(self, camera_config):
        """测试相机配置创建"""
        assert camera_config.interface == "USB"
        assert camera_config.exposure_us == 5000
        assert camera_config.gain_db == 5.0
        assert camera_config.roi_width == 640
        assert camera_config.roi_height == 480


class TestGenericCamera:
    """通用相机测试"""
    
    @pytest.fixture
    def camera_config(self):
        return CameraConfig(
            interface="USB",
            exposure_us=5000,
            gain_db=5.0,
            roi_width=640,
            roi_height=480
        )
    
    @pytest.fixture
    def mock_cv2(self):
        """Mock OpenCV"""
        with patch('src.camera.generic_camera.cv2') as mock_cv2:
            # 模拟VideoCapture
            mock_cap = Mock()
            mock_cap.isOpened.return_value = True
            mock_cap.read.return_value = (True, np.ones((480, 640, 3), dtype=np.uint8) * 128)
            mock_cap.set.return_value = True
            mock_cap.get.return_value = 30.0
            
            mock_cv2.VideoCapture.return_value = mock_cap
            mock_cv2.CAP_PROP_FRAME_WIDTH = 3
            mock_cv2.CAP_PROP_FRAME_HEIGHT = 4
            mock_cv2.CAP_PROP_FPS = 5
            mock_cv2.CAP_PROP_EXPOSURE = 15
            mock_cv2.CAP_PROP_GAIN = 14
            
            yield mock_cv2, mock_cap
    
    @pytest.mark.asyncio
    async def test_camera_connection(self, camera_config, mock_cv2):
        """测试相机连接"""
        mock_cv2_module, mock_cap = mock_cv2
        
        camera = GenericCamera(camera_config)
        
        # 测试连接成功
        result = await camera.connect()
        assert result is True
        assert camera.status == CameraStatus.CONNECTED
        assert camera.info is not None
        
        # 验证VideoCapture被调用
        mock_cv2_module.VideoCapture.assert_called_once_with(0)
    
    @pytest.mark.asyncio
    async def test_camera_connection_failure(self, camera_config):
        """测试相机连接失败"""
        with patch('src.camera.generic_camera.cv2') as mock_cv2:
            # 模拟连接失败
            mock_cap = Mock()
            mock_cap.isOpened.return_value = False
            mock_cv2.VideoCapture.return_value = mock_cap
            
            camera = GenericCamera(camera_config)
            result = await camera.connect()
            
            assert result is False
            assert camera.status == CameraStatus.ERROR
    
    @pytest.mark.asyncio
    async def test_camera_configuration(self, camera_config, mock_cv2):
        """测试相机配置"""
        mock_cv2_module, mock_cap = mock_cv2
        
        camera = GenericCamera(camera_config)
        await camera.connect()
        
        # 测试配置
        result = await camera.configure(camera_config)
        assert result is True
        
        # 验证参数设置被调用
        assert mock_cap.set.call_count > 0
    
    @pytest.mark.asyncio
    async def test_frame_acquisition(self, camera_config, mock_cv2):
        """测试图像采集"""
        mock_cv2_module, mock_cap = mock_cv2
        
        camera = GenericCamera(camera_config)
        await camera.connect()
        await camera.start_acquisition()
        
        # 测试抓取帧
        frame_data = await camera.grab_frame()
        
        assert frame_data is not None
        assert frame_data.image is not None
        assert frame_data.width > 0
        assert frame_data.height > 0
        assert frame_data.frame_id >= 0
        
        # 验证read被调用
        mock_cap.read.assert_called()
    
    @pytest.mark.asyncio
    async def test_frame_acquisition_failure(self, camera_config, mock_cv2):
        """测试图像采集失败"""
        mock_cv2_module, mock_cap = mock_cv2
        
        # 模拟read失败
        mock_cap.read.return_value = (False, None)
        
        camera = GenericCamera(camera_config)
        await camera.connect()
        await camera.start_acquisition()
        
        frame_data = await camera.grab_frame()
        assert frame_data is None
    
    @pytest.mark.asyncio
    async def test_camera_disconnect(self, camera_config, mock_cv2):
        """测试相机断开"""
        mock_cv2_module, mock_cap = mock_cv2
        
        camera = GenericCamera(camera_config)
        await camera.connect()
        
        result = await camera.disconnect()
        assert result is True
        assert camera.status == CameraStatus.DISCONNECTED
        
        # 验证release被调用
        mock_cap.release.assert_called_once()


class TestCameraManager:
    """相机管理器测试"""
    
    @pytest.fixture
    def camera_config(self):
        return CameraConfig(
            interface="USB",
            exposure_us=5000,
            gain_db=5.0,
            roi_width=640,
            roi_height=480
        )
    
    @pytest.mark.asyncio
    async def test_camera_manager_initialization(self, camera_config):
        """测试相机管理器初始化"""
        with patch('src.camera.camera_manager.GenericCamera') as MockCamera:
            # 创建mock相机实例
            mock_camera = AsyncMock()
            mock_camera.connect.return_value = True
            mock_camera.is_connected.return_value = True
            MockCamera.return_value = mock_camera
            
            manager = CameraManager(camera_config)
            result = await manager.initialize()
            
            assert result is True
            assert manager.camera is not None
            
            # 验证相机连接被调用
            mock_camera.connect.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_camera_manager_initialization_failure(self, camera_config):
        """测试相机管理器初始化失败"""
        with patch('src.camera.camera_manager.GenericCamera') as MockCamera:
            # 模拟连接失败
            mock_camera = AsyncMock()
            mock_camera.connect.return_value = False
            MockCamera.return_value = mock_camera
            
            manager = CameraManager(camera_config)
            result = await manager.initialize()
            
            assert result is False
    
    @pytest.mark.asyncio
    async def test_camera_manager_health_check(self, camera_config):
        """测试相机管理器健康检查"""
        with patch('src.camera.camera_manager.GenericCamera') as MockCamera:
            mock_camera = AsyncMock()
            mock_camera.connect.return_value = True
            mock_camera.is_connected.return_value = True
            mock_camera.health_check.return_value = {
                "connected": True,
                "acquiring": False,
                "frames_captured": 100
            }
            MockCamera.return_value = mock_camera
            
            manager = CameraManager(camera_config)
            await manager.initialize()
            
            status = await manager.get_status()
            
            assert status["connected"] is True
            assert "frames_captured" in status
    
    @pytest.mark.asyncio
    async def test_camera_manager_config_update(self, camera_config):
        """测试相机管理器配置更新"""
        with patch('src.camera.camera_manager.GenericCamera') as MockCamera:
            mock_camera = AsyncMock()
            mock_camera.connect.return_value = True
            mock_camera.is_connected.return_value = True
            mock_camera.is_acquiring.return_value = False
            mock_camera.configure.return_value = True
            MockCamera.return_value = mock_camera
            
            manager = CameraManager(camera_config)
            await manager.initialize()
            
            # 更新配置
            new_config = CameraConfig(
                interface="USB",
                exposure_us=8000,  # 修改曝光时间
                gain_db=6.0,       # 修改增益
                roi_width=800,
                roi_height=600
            )
            
            result = await manager.update_config(new_config)
            assert result is True
            
            # 验证配置被调用
            mock_camera.configure.assert_called_with(new_config)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])