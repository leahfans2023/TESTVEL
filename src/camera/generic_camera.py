"""
通用相机实现
基于OpenCV的通用相机驱动，支持USB相机和IP相机
"""

import asyncio
import time
from typing import Optional, Dict, Any, List
import numpy as np
import cv2
from loguru import logger

from .camera_interface import (
    CameraInterface, CameraConfig, CameraInfo, FrameData, 
    CameraStats, CameraStatus, TriggerMode
)


class GenericCamera(CameraInterface):
    """通用相机实现（基于OpenCV）"""
    
    def __init__(self, config: CameraConfig):
        super().__init__(config)
        self.cap = None
        self._frame_count = 0
        self._start_time = time.time()
        self._device_index = 0
    
    async def connect(self) -> bool:
        """连接通用相机"""
        try:
            logger.info(f"Connecting to generic camera: {self.config.interface}")
            
            # 确定设备索引或URL
            if self.config.interface == "USB":
                # USB相机使用设备索引
                self._device_index = 0
                self.cap = cv2.VideoCapture(self._device_index)
            elif self.config.interface == "GigE" and self.config.ip:
                # IP相机使用RTSP或HTTP URL
                url = f"rtsp://{self.config.ip}:{self.config.port}/stream"
                self.cap = cv2.VideoCapture(url)
                self._device_index = url
            else:
                logger.error("Invalid camera configuration")
                return False
            
            if not self.cap.isOpened():
                logger.error("Failed to open camera")
                return False
            
            # 获取相机信息
            self.info = CameraInfo(
                device_id=str(self._device_index),
                model="Generic Camera",
                serial_number="unknown",
                firmware_version="unknown",
                interface=self.config.interface,
                ip_address=self.config.ip
            )
            
            # 配置相机参数
            await self.configure(self.config)
            
            self.status = CameraStatus.CONNECTED
            self._start_time = time.time()
            
            logger.info("Successfully connected to generic camera")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to generic camera: {e}")
            self.status = CameraStatus.ERROR
            return False
    
    async def disconnect(self) -> bool:
        """断开通用相机连接"""
        try:
            if self.cap:
                if self._is_acquiring:
                    await self.stop_acquisition()
                
                self.cap.release()
                logger.info("Generic camera disconnected")
            
            self.status = CameraStatus.DISCONNECTED
            self.cap = None
            return True
            
        except Exception as e:
            logger.error(f"Error disconnecting generic camera: {e}")
            return False
    
    async def configure(self, config: CameraConfig) -> bool:
        """配置通用相机参数"""
        try:
            if not self.cap or not self.cap.isOpened():
                logger.error("Camera not connected")
                return False
            
            # 设置分辨率
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.roi_width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.roi_height)
            
            # 设置帧率
            self.cap.set(cv2.CAP_PROP_FPS, config.frame_rate)
            
            # 设置曝光时间（微秒转换为相对值）
            exposure_value = -int(np.log2(config.exposure_us / 1000000.0 * config.frame_rate))
            self.cap.set(cv2.CAP_PROP_EXPOSURE, exposure_value)
            
            # 设置增益
            self.cap.set(cv2.CAP_PROP_GAIN, config.gain_db)
            
            # 设置像素格式（OpenCV通常使用BGR或GRAY）
            if config.pixel_format == "Mono8":
                self.cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
            
            # 设置缓冲区大小
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            self.config = config
            logger.info("Generic camera configured successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to configure generic camera: {e}")
            return False
    
    async def start_acquisition(self) -> bool:
        """开始图像采集"""
        try:
            if not self.cap or not self.cap.isOpened():
                logger.error("Camera not connected")
                return False
            
            if self._is_acquiring:
                logger.warning("Acquisition already started")
                return True
            
            self._is_acquiring = True
            self.status = CameraStatus.ACQUIRING
            
            logger.info("Generic camera acquisition started")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start generic camera acquisition: {e}")
            return False
    
    async def stop_acquisition(self) -> bool:
        """停止图像采集"""
        try:
            self._is_acquiring = False
            self.status = CameraStatus.CONNECTED
            
            logger.info("Generic camera acquisition stopped")
            return True
            
        except Exception as e:
            logger.error(f"Failed to stop generic camera acquisition: {e}")
            return False
    
    async def grab_frame(self, timeout_ms: Optional[int] = None) -> Optional[FrameData]:
        """抓取一帧图像"""
        try:
            if not self.cap or not self._is_acquiring:
                logger.error("Camera not acquiring")
                return None
            
            # OpenCV的read()方法不支持超时，使用默认行为
            ret, frame = self.cap.read()
            
            if not ret or frame is None:
                logger.error("Failed to grab frame")
                self.stats.frames_dropped += 1
                return None
            
            # 转换为灰度图像（如果需要）
            if self.config.pixel_format == "Mono8" and len(frame.shape) == 3:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # 应用ROI裁剪
            if (self.config.roi_x > 0 or self.config.roi_y > 0 or 
                self.config.roi_width < frame.shape[1] or 
                self.config.roi_height < frame.shape[0]):
                
                x1 = self.config.roi_x
                y1 = self.config.roi_y
                x2 = min(x1 + self.config.roi_width, frame.shape[1])
                y2 = min(y1 + self.config.roi_height, frame.shape[0])
                frame = frame[y1:y2, x1:x2]
            
            # 创建帧数据
            frame_data = FrameData(
                image=frame,
                timestamp=time.time(),
                frame_id=self._frame_count,
                width=frame.shape[1],
                height=frame.shape[0],
                pixel_format=self.config.pixel_format,
                exposure_time=self.config.exposure_us,
                gain=self.config.gain_db
            )
            
            self._frame_count += 1
            self.stats.frames_captured += 1
            
            # 计算实际帧率
            elapsed = time.time() - self._start_time
            if elapsed > 0:
                self.stats.fps_actual = self.stats.frames_captured / elapsed
            
            return frame_data
            
        except Exception as e:
            logger.error(f"Error grabbing frame: {e}")
            self.stats.frames_dropped += 1
            return None
    
    async def trigger_software(self) -> bool:
        """软件触发（通用相机不支持真正的软件触发）"""
        try:
            if self.config.trigger_mode == TriggerMode.SOFTWARE:
                # 对于通用相机，软件触发等同于抓取下一帧
                logger.info("Software trigger executed (generic camera)")
                return True
            else:
                logger.warning("Camera not in software trigger mode")
                return False
                
        except Exception as e:
            logger.error(f"Software trigger failed: {e}")
            return False
    
    async def get_parameter(self, param_name: str) -> Any:
        """获取相机参数"""
        try:
            if not self.cap or not self.cap.isOpened():
                return None
            
            # OpenCV参数映射
            param_map = {
                "Width": cv2.CAP_PROP_FRAME_WIDTH,
                "Height": cv2.CAP_PROP_FRAME_HEIGHT,
                "FPS": cv2.CAP_PROP_FPS,
                "Exposure": cv2.CAP_PROP_EXPOSURE,
                "Gain": cv2.CAP_PROP_GAIN,
                "Brightness": cv2.CAP_PROP_BRIGHTNESS,
                "Contrast": cv2.CAP_PROP_CONTRAST,
                "Saturation": cv2.CAP_PROP_SATURATION,
                "Hue": cv2.CAP_PROP_HUE
            }
            
            if param_name in param_map:
                return self.cap.get(param_map[param_name])
            return None
            
        except Exception as e:
            logger.error(f"Error getting parameter {param_name}: {e}")
            return None
    
    async def set_parameter(self, param_name: str, value: Any) -> bool:
        """设置相机参数"""
        try:
            if not self.cap or not self.cap.isOpened():
                return False
            
            # OpenCV参数映射
            param_map = {
                "Width": cv2.CAP_PROP_FRAME_WIDTH,
                "Height": cv2.CAP_PROP_FRAME_HEIGHT,
                "FPS": cv2.CAP_PROP_FPS,
                "Exposure": cv2.CAP_PROP_EXPOSURE,
                "Gain": cv2.CAP_PROP_GAIN,
                "Brightness": cv2.CAP_PROP_BRIGHTNESS,
                "Contrast": cv2.CAP_PROP_CONTRAST,
                "Saturation": cv2.CAP_PROP_SATURATION,
                "Hue": cv2.CAP_PROP_HUE
            }
            
            if param_name in param_map:
                return self.cap.set(param_map[param_name], value)
            return False
            
        except Exception as e:
            logger.error(f"Error setting parameter {param_name}: {e}")
            return False
    
    async def get_available_devices(self) -> List[CameraInfo]:
        """获取可用的通用设备列表"""
        try:
            devices = []
            
            # 检测USB相机
            for i in range(5):  # 检查前5个设备索引
                cap = cv2.VideoCapture(i)
                if cap.isOpened():
                    info = CameraInfo(
                        device_id=str(i),
                        model=f"USB Camera {i}",
                        serial_number="unknown",
                        firmware_version="unknown",
                        interface="USB"
                    )
                    devices.append(info)
                    cap.release()
            
            return devices
            
        except Exception as e:
            logger.error(f"Error enumerating generic devices: {e}")
            return []
    
    async def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            health_info = {
                "connected": self.is_connected(),
                "acquiring": self.is_acquiring(),
                "status": self.status.value,
                "frames_captured": self.stats.frames_captured,
                "frames_dropped": self.stats.frames_dropped,
                "fps_actual": self.stats.fps_actual,
                "uptime_seconds": time.time() - self._start_time,
                "last_error": self.stats.last_error
            }
            
            # 获取当前参数
            if self.cap and self.cap.isOpened():
                try:
                    health_info["current_width"] = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    health_info["current_height"] = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    health_info["current_fps"] = self.cap.get(cv2.CAP_PROP_FPS)
                except:
                    pass
            
            return health_info
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}