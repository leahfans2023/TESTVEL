"""
工业相机接口模块
支持 GigE Vision 和 USB3 Vision 相机
基于 GenICam 标准和 pypylon/harvesters
"""

import time
import threading
import queue
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, Tuple, Callable
from dataclasses import dataclass
from enum import Enum
import numpy as np

logger = logging.getLogger(__name__)

class TriggerMode(Enum):
    """触发模式枚举"""
    SOFTWARE = "Software"
    HARDWARE = "Hardware"
    CONTINUOUS = "Continuous"

class PixelFormat(Enum):
    """像素格式枚举"""
    MONO8 = "Mono8"
    MONO12 = "Mono12"
    RGB8 = "RGB8"
    BAYER_RG8 = "BayerRG8"

class CameraStatus(Enum):
    """相机状态枚举"""
    DISCONNECTED = 0
    CONNECTED = 1
    ACQUIRING = 2
    ERROR = 3

@dataclass
class CameraInfo:
    """相机信息"""
    vendor: str
    model: str
    serial_number: str
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    interface_type: str = "GigE"
    firmware_version: str = ""

@dataclass
class ImageData:
    """图像数据"""
    data: np.ndarray
    timestamp: float
    frame_id: int
    exposure_us: float
    gain_db: float
    metadata: Dict[str, Any]

class CameraInterface(ABC):
    """相机接口基类"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.status = CameraStatus.DISCONNECTED
        self.info: Optional[CameraInfo] = None
        self.frame_callback: Optional[Callable] = None
        self.error_callback: Optional[Callable] = None
        self._frame_counter = 0
        self._error_counter = 0
        self._last_frame_time = 0
        self._fps = 0
        self._lock = threading.Lock()
        
    @abstractmethod
    def connect(self) -> bool:
        """连接相机"""
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        """断开相机"""
        pass
    
    @abstractmethod
    def start_acquisition(self) -> bool:
        """开始采集"""
        pass
    
    @abstractmethod
    def stop_acquisition(self) -> bool:
        """停止采集"""
        pass
    
    @abstractmethod
    def grab_image(self, timeout_ms: int = 1000) -> Optional[ImageData]:
        """采集单帧图像"""
        pass
    
    @abstractmethod
    def trigger_software(self) -> bool:
        """软件触发"""
        pass
    
    @abstractmethod
    def set_exposure(self, exposure_us: float) -> bool:
        """设置曝光时间"""
        pass
    
    @abstractmethod
    def set_gain(self, gain_db: float) -> bool:
        """设置增益"""
        pass
    
    @abstractmethod
    def set_roi(self, x: int, y: int, width: int, height: int) -> bool:
        """设置ROI"""
        pass
    
    @abstractmethod
    def get_parameter(self, name: str) -> Any:
        """获取参数"""
        pass
    
    @abstractmethod
    def set_parameter(self, name: str, value: Any) -> bool:
        """设置参数"""
        pass
    
    def get_status(self) -> CameraStatus:
        """获取相机状态"""
        return self.status
    
    def get_fps(self) -> float:
        """获取帧率"""
        return self._fps
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "status": self.status.name,
            "frames_captured": self._frame_counter,
            "errors": self._error_counter,
            "fps": self._fps,
            "uptime": time.time() - self._last_frame_time if self._last_frame_time > 0 else 0
        }

class GigECamera(CameraInterface):
    """GigE Vision 相机实现"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.camera = None
        self.is_acquiring = False
        self.grab_thread = None
        self.frame_queue = queue.Queue(maxsize=config.get("buffer", {}).get("count", 10))
        
    def connect(self) -> bool:
        """连接GigE相机"""
        try:
            # 这里使用 pypylon 或 harvesters
            # 示例代码，实际需要根据具体SDK实现
            import pypylon.pylon as py
            
            # 查找相机
            tlf = py.TlFactory.GetInstance()
            devices = tlf.EnumerateDevices()
            
            if not devices:
                logger.error("No camera found")
                return False
            
            # 根据IP或序列号选择相机
            target_device = None
            for device in devices:
                if self.config.get("ip") and device.GetIpAddress() == self.config["ip"]:
                    target_device = device
                    break
                elif self.config.get("serial_number") and device.GetSerialNumber() == self.config["serial_number"]:
                    target_device = device
                    break
            
            if not target_device:
                target_device = devices[0]  # 使用第一个相机
            
            # 创建相机对象
            self.camera = py.InstantCamera(tlf.CreateDevice(target_device))
            self.camera.Open()
            
            # 配置相机参数
            self._configure_camera()
            
            # 更新相机信息
            self.info = CameraInfo(
                vendor=self.camera.GetDeviceInfo().GetVendorName(),
                model=self.camera.GetDeviceInfo().GetModelName(),
                serial_number=self.camera.GetDeviceInfo().GetSerialNumber(),
                ip_address=self.config.get("ip"),
                interface_type="GigE"
            )
            
            self.status = CameraStatus.CONNECTED
            logger.info(f"Connected to camera: {self.info.model} ({self.info.serial_number})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect camera: {e}")
            self.status = CameraStatus.ERROR
            self._error_counter += 1
            if self.error_callback:
                self.error_callback(1000, str(e))
            return False
    
    def disconnect(self) -> bool:
        """断开相机连接"""
        try:
            if self.is_acquiring:
                self.stop_acquisition()
            
            if self.camera:
                self.camera.Close()
                self.camera = None
            
            self.status = CameraStatus.DISCONNECTED
            logger.info("Camera disconnected")
            return True
            
        except Exception as e:
            logger.error(f"Failed to disconnect camera: {e}")
            return False
    
    def _configure_camera(self):
        """配置相机参数"""
        if not self.camera:
            return
        
        try:
            # 设置像素格式
            pixel_format = self.config.get("pixel_format", "Mono8")
            self.camera.PixelFormat.SetValue(pixel_format)
            
            # 设置曝光
            exposure = self.config.get("exposure_us", 10000)
            self.camera.ExposureTime.SetValue(exposure)
            
            # 设置增益
            gain = self.config.get("gain_db", 0)
            self.camera.Gain.SetValue(gain)
            
            # 设置触发模式
            trigger_config = self.config.get("trigger", {})
            trigger_mode = trigger_config.get("mode", "Software")
            
            if trigger_mode == "Software":
                self.camera.TriggerMode.SetValue("On")
                self.camera.TriggerSource.SetValue("Software")
            elif trigger_mode == "Hardware":
                self.camera.TriggerMode.SetValue("On")
                self.camera.TriggerSource.SetValue(trigger_config.get("source", "Line1"))
            else:
                self.camera.TriggerMode.SetValue("Off")
            
            # 设置ROI
            roi = self.config.get("roi", {})
            if roi:
                self.set_roi(roi.get("x", 0), roi.get("y", 0),
                           roi.get("width", 1920), roi.get("height", 1080))
            
            # 设置网络参数（GigE特有）
            packet_config = self.config.get("packet", {})
            if hasattr(self.camera, "GevSCPSPacketSize"):
                self.camera.GevSCPSPacketSize.SetValue(packet_config.get("size", 1500))
            
            # 设置心跳
            heartbeat = self.config.get("heartbeat", {})
            if heartbeat.get("enabled", True) and hasattr(self.camera, "GevHeartbeatTimeout"):
                self.camera.GevHeartbeatTimeout.SetValue(heartbeat.get("timeout_ms", 3000))
            
        except Exception as e:
            logger.error(f"Failed to configure camera: {e}")
            raise
    
    def start_acquisition(self) -> bool:
        """开始连续采集"""
        try:
            if not self.camera:
                return False
            
            self.camera.StartGrabbing(py.GrabStrategy_LatestImageOnly)
            self.is_acquiring = True
            self.status = CameraStatus.ACQUIRING
            
            # 启动采集线程
            self.grab_thread = threading.Thread(target=self._grab_loop, daemon=True)
            self.grab_thread.start()
            
            logger.info("Started image acquisition")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start acquisition: {e}")
            self.status = CameraStatus.ERROR
            return False
    
    def stop_acquisition(self) -> bool:
        """停止采集"""
        try:
            self.is_acquiring = False
            
            if self.grab_thread:
                self.grab_thread.join(timeout=2)
            
            if self.camera:
                self.camera.StopGrabbing()
            
            self.status = CameraStatus.CONNECTED
            logger.info("Stopped image acquisition")
            return True
            
        except Exception as e:
            logger.error(f"Failed to stop acquisition: {e}")
            return False
    
    def _grab_loop(self):
        """采集循环线程"""
        while self.is_acquiring:
            try:
                if self.camera.IsGrabbing():
                    grab_result = self.camera.RetrieveResult(100, py.TimeoutHandling_Return)
                    
                    if grab_result.GrabSucceeded():
                        # 转换为numpy数组
                        image = grab_result.GetArray()
                        
                        # 创建图像数据
                        image_data = ImageData(
                            data=image.copy(),
                            timestamp=time.time(),
                            frame_id=grab_result.GetImageNumber(),
                            exposure_us=self.camera.ExposureTime.GetValue(),
                            gain_db=self.camera.Gain.GetValue(),
                            metadata={
                                "width": grab_result.GetWidth(),
                                "height": grab_result.GetHeight(),
                                "pixel_format": grab_result.GetPixelType()
                            }
                        )
                        
                        # 更新统计
                        self._update_statistics()
                        
                        # 放入队列
                        if not self.frame_queue.full():
                            self.frame_queue.put(image_data)
                        else:
                            # 队列满，丢弃最旧的帧
                            try:
                                self.frame_queue.get_nowait()
                                self.frame_queue.put(image_data)
                            except queue.Empty:
                                pass
                        
                        # 调用回调
                        if self.frame_callback:
                            self.frame_callback(image_data)
                    
                    grab_result.Release()
                    
            except Exception as e:
                logger.error(f"Error in grab loop: {e}")
                self._error_counter += 1
                if self.error_callback:
                    self.error_callback(1001, str(e))
                time.sleep(0.01)
    
    def grab_image(self, timeout_ms: int = 1000) -> Optional[ImageData]:
        """采集单帧图像"""
        try:
            if self.config.get("trigger", {}).get("mode") == "Software":
                # 软件触发模式
                if not self.trigger_software():
                    return None
            
            # 从队列获取图像
            timeout_s = timeout_ms / 1000.0
            image_data = self.frame_queue.get(timeout=timeout_s)
            return image_data
            
        except queue.Empty:
            logger.warning("Image grab timeout")
            self._error_counter += 1
            if self.error_callback:
                self.error_callback(1001, "Grab timeout")
            return None
        except Exception as e:
            logger.error(f"Failed to grab image: {e}")
            return None
    
    def trigger_software(self) -> bool:
        """软件触发"""
        try:
            if self.camera and hasattr(self.camera, "TriggerSoftware"):
                self.camera.TriggerSoftware.Execute()
                return True
            return False
        except Exception as e:
            logger.error(f"Software trigger failed: {e}")
            return False
    
    def set_exposure(self, exposure_us: float) -> bool:
        """设置曝光时间（微秒）"""
        try:
            if self.camera:
                self.camera.ExposureTime.SetValue(exposure_us)
                self.config["exposure_us"] = exposure_us
                logger.debug(f"Set exposure to {exposure_us} us")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to set exposure: {e}")
            return False
    
    def set_gain(self, gain_db: float) -> bool:
        """设置增益（dB）"""
        try:
            if self.camera:
                self.camera.Gain.SetValue(gain_db)
                self.config["gain_db"] = gain_db
                logger.debug(f"Set gain to {gain_db} dB")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to set gain: {e}")
            return False
    
    def set_roi(self, x: int, y: int, width: int, height: int) -> bool:
        """设置ROI区域"""
        try:
            if self.camera:
                # 确保坐标和尺寸是偶数（某些相机要求）
                x = x & ~1
                y = y & ~1
                width = width & ~1
                height = height & ~1
                
                self.camera.OffsetX.SetValue(x)
                self.camera.OffsetY.SetValue(y)
                self.camera.Width.SetValue(width)
                self.camera.Height.SetValue(height)
                
                self.config["roi"] = {"x": x, "y": y, "width": width, "height": height}
                logger.debug(f"Set ROI to ({x},{y},{width},{height})")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to set ROI: {e}")
            return False
    
    def get_parameter(self, name: str) -> Any:
        """获取相机参数"""
        try:
            if self.camera and hasattr(self.camera, name):
                param = getattr(self.camera, name)
                if hasattr(param, "GetValue"):
                    return param.GetValue()
                return param
            return None
        except Exception as e:
            logger.error(f"Failed to get parameter {name}: {e}")
            return None
    
    def set_parameter(self, name: str, value: Any) -> bool:
        """设置相机参数"""
        try:
            if self.camera and hasattr(self.camera, name):
                param = getattr(self.camera, name)
                if hasattr(param, "SetValue"):
                    param.SetValue(value)
                    return True
            return False
        except Exception as e:
            logger.error(f"Failed to set parameter {name}: {e}")
            return False
    
    def _update_statistics(self):
        """更新统计信息"""
        with self._lock:
            self._frame_counter += 1
            current_time = time.time()
            if self._last_frame_time > 0:
                dt = current_time - self._last_frame_time
                if dt > 0:
                    # 计算瞬时帧率
                    instant_fps = 1.0 / dt
                    # 指数移动平均
                    alpha = 0.1
                    self._fps = alpha * instant_fps + (1 - alpha) * self._fps
            self._last_frame_time = current_time

class USBCamera(CameraInterface):
    """USB3 Vision 相机实现"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        # USB相机的具体实现
        # 可以使用 pypylon、OpenCV 或其他USB相机SDK
        pass
    
    # 实现所有抽象方法...
    def connect(self) -> bool:
        # USB相机连接实现
        pass
    
    def disconnect(self) -> bool:
        pass
    
    def start_acquisition(self) -> bool:
        pass
    
    def stop_acquisition(self) -> bool:
        pass
    
    def grab_image(self, timeout_ms: int = 1000) -> Optional[ImageData]:
        pass
    
    def trigger_software(self) -> bool:
        pass
    
    def set_exposure(self, exposure_us: float) -> bool:
        pass
    
    def set_gain(self, gain_db: float) -> bool:
        pass
    
    def set_roi(self, x: int, y: int, width: int, height: int) -> bool:
        pass
    
    def get_parameter(self, name: str) -> Any:
        pass
    
    def set_parameter(self, name: str, value: Any) -> bool:
        pass

class CameraFactory:
    """相机工厂类"""
    
    @staticmethod
    def create_camera(config: Dict[str, Any]) -> Optional[CameraInterface]:
        """根据配置创建相机实例"""
        interface_type = config.get("interface", "GigE")
        
        if interface_type == "GigE":
            return GigECamera(config)
        elif interface_type == "USB":
            return USBCamera(config)
        else:
            logger.error(f"Unsupported camera interface: {interface_type}")
            return None

class CameraManager:
    """相机管理器"""
    
    def __init__(self):
        self.cameras: Dict[str, CameraInterface] = {}
        self.lock = threading.Lock()
    
    def add_camera(self, name: str, config: Dict[str, Any]) -> bool:
        """添加相机"""
        with self.lock:
            if name in self.cameras:
                logger.warning(f"Camera {name} already exists")
                return False
            
            camera = CameraFactory.create_camera(config)
            if camera:
                self.cameras[name] = camera
                return True
            return False
    
    def remove_camera(self, name: str) -> bool:
        """移除相机"""
        with self.lock:
            if name in self.cameras:
                camera = self.cameras[name]
                camera.disconnect()
                del self.cameras[name]
                return True
            return False
    
    def get_camera(self, name: str) -> Optional[CameraInterface]:
        """获取相机"""
        return self.cameras.get(name)
    
    def list_cameras(self) -> list:
        """列出所有相机"""
        return list(self.cameras.keys())