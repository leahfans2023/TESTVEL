"""
Basler相机实现
基于pypylon SDK的Basler相机驱动
"""

import asyncio
import time
from typing import Optional, Dict, Any, List
import numpy as np
from loguru import logger

from .camera_interface import (
    CameraInterface, CameraConfig, CameraInfo, FrameData, 
    CameraStats, CameraStatus, TriggerMode
)

try:
    from pypylon import pylon
    PYPYLON_AVAILABLE = True
except ImportError:
    PYPYLON_AVAILABLE = False
    logger.warning("pypylon not available, Basler camera support disabled")


class BaslerCamera(CameraInterface):
    """Basler相机实现"""
    
    def __init__(self, config: CameraConfig):
        super().__init__(config)
        self.camera = None
        self.converter = None
        self._frame_count = 0
        self._start_time = time.time()
        
        if not PYPYLON_AVAILABLE:
            raise ImportError("pypylon is required for Basler camera support")
    
    async def connect(self) -> bool:
        """连接Basler相机"""
        try:
            logger.info(f"Connecting to Basler camera: {self.config.ip}")
            
            # 获取设备列表
            tlFactory = pylon.TlFactory.GetInstance()
            devices = tlFactory.EnumerateDevices()
            
            if not devices:
                logger.error("No Basler cameras found")
                return False
            
            # 根据IP地址查找设备（如果指定）
            target_device = None
            if self.config.ip:
                for device in devices:
                    if device.GetIpAddress() == self.config.ip:
                        target_device = device
                        break
            else:
                # 使用第一个设备
                target_device = devices[0]
            
            if not target_device:
                logger.error(f"Camera with IP {self.config.ip} not found")
                return False
            
            # 创建相机实例
            self.camera = pylon.InstantCamera(tlFactory.CreateDevice(target_device))
            self.camera.Open()
            
            # 获取相机信息
            self.info = CameraInfo(
                device_id=target_device.GetDeviceClass(),
                model=self.camera.GetDeviceInfo().GetModelName(),
                serial_number=self.camera.GetDeviceInfo().GetSerialNumber(),
                firmware_version=self.camera.GetDeviceInfo().GetDeviceVersion(),
                interface=self.config.interface,
                ip_address=target_device.GetIpAddress() if hasattr(target_device, 'GetIpAddress') else None,
                mac_address=target_device.GetMacAddress() if hasattr(target_device, 'GetMacAddress') else None
            )
            
            # 配置相机参数
            await self.configure(self.config)
            
            # 创建图像格式转换器
            self.converter = pylon.ImageFormatConverter()
            self.converter.OutputPixelFormat = pylon.PixelType_Mono8
            self.converter.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned
            
            self.status = CameraStatus.CONNECTED
            self._start_time = time.time()
            
            logger.info(f"Successfully connected to Basler camera: {self.info.model}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to Basler camera: {e}")
            self.status = CameraStatus.ERROR
            return False
    
    async def disconnect(self) -> bool:
        """断开Basler相机连接"""
        try:
            if self.camera and self.camera.IsOpen():
                if self._is_acquiring:
                    await self.stop_acquisition()
                
                self.camera.Close()
                logger.info("Basler camera disconnected")
            
            self.status = CameraStatus.DISCONNECTED
            self.camera = None
            self.converter = None
            return True
            
        except Exception as e:
            logger.error(f"Error disconnecting Basler camera: {e}")
            return False
    
    async def configure(self, config: CameraConfig) -> bool:
        """配置Basler相机参数"""
        try:
            if not self.camera or not self.camera.IsOpen():
                logger.error("Camera not connected")
                return False
            
            # 停止采集（如果正在采集）
            if self._is_acquiring:
                await self.stop_acquisition()
            
            # 设置像素格式
            if config.pixel_format == "Mono8":
                self.camera.PixelFormat.SetValue(pylon.PixelFormat_Mono8)
            elif config.pixel_format == "Mono12":
                self.camera.PixelFormat.SetValue(pylon.PixelFormat_Mono12)
            
            # 设置ROI
            self.camera.Width.SetValue(config.roi_width)
            self.camera.Height.SetValue(config.roi_height)
            self.camera.OffsetX.SetValue(config.roi_x)
            self.camera.OffsetY.SetValue(config.roi_y)
            
            # 设置曝光时间
            self.camera.ExposureTime.SetValue(config.exposure_us)
            
            # 设置增益
            if self.camera.Gain.IsWritable():
                self.camera.Gain.SetValue(config.gain_db)
            
            # 设置Gamma
            if self.camera.Gamma.IsWritable():
                self.camera.Gamma.SetValue(config.gamma)
            
            # 设置触发模式
            if config.trigger_mode == TriggerMode.SOFTWARE:
                self.camera.TriggerMode.SetValue(pylon.TriggerMode_On)
                self.camera.TriggerSource.SetValue(pylon.TriggerSource_Software)
            elif config.trigger_mode == TriggerMode.HARDWARE:
                self.camera.TriggerMode.SetValue(pylon.TriggerMode_On)
                self.camera.TriggerSource.SetValue(pylon.TriggerSource_Line1)
                self.camera.TriggerActivation.SetValue(pylon.TriggerActivation_RisingEdge)
            else:  # CONTINUOUS
                self.camera.TriggerMode.SetValue(pylon.TriggerMode_Off)
            
            # 设置帧率（连续模式下）
            if config.trigger_mode == TriggerMode.CONTINUOUS:
                if self.camera.AcquisitionFrameRate.IsWritable():
                    self.camera.AcquisitionFrameRate.SetValue(config.frame_rate)
            
            self.config = config
            logger.info("Basler camera configured successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to configure Basler camera: {e}")
            return False
    
    async def start_acquisition(self) -> bool:
        """开始图像采集"""
        try:
            if not self.camera or not self.camera.IsOpen():
                logger.error("Camera not connected")
                return False
            
            if self._is_acquiring:
                logger.warning("Acquisition already started")
                return True
            
            self.camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
            self._is_acquiring = True
            self.status = CameraStatus.ACQUIRING
            
            logger.info("Basler camera acquisition started")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start Basler camera acquisition: {e}")
            return False
    
    async def stop_acquisition(self) -> bool:
        """停止图像采集"""
        try:
            if not self.camera:
                return True
            
            if self._is_acquiring:
                self.camera.StopGrabbing()
                self._is_acquiring = False
            
            self.status = CameraStatus.CONNECTED
            logger.info("Basler camera acquisition stopped")
            return True
            
        except Exception as e:
            logger.error(f"Failed to stop Basler camera acquisition: {e}")
            return False
    
    async def grab_frame(self, timeout_ms: Optional[int] = None) -> Optional[FrameData]:
        """抓取一帧图像"""
        try:
            if not self.camera or not self._is_acquiring:
                logger.error("Camera not acquiring")
                return None
            
            timeout = timeout_ms or self.config.timeout_ms
            
            # 抓取图像
            grabResult = self.camera.RetrieveResult(timeout, pylon.TimeoutHandling_ThrowException)
            
            if grabResult.GrabSucceeded():
                # 转换图像格式
                image = self.converter.Convert(grabResult)
                img_array = image.GetArray()
                
                # 创建帧数据
                frame_data = FrameData(
                    image=img_array,
                    timestamp=time.time(),
                    frame_id=self._frame_count,
                    width=img_array.shape[1],
                    height=img_array.shape[0],
                    pixel_format=self.config.pixel_format,
                    exposure_time=float(grabResult.GetCameraContext()),
                    gain=self.config.gain_db
                )
                
                self._frame_count += 1
                self.stats.frames_captured += 1
                
                # 计算实际帧率
                elapsed = time.time() - self._start_time
                if elapsed > 0:
                    self.stats.fps_actual = self.stats.frames_captured / elapsed
                
                grabResult.Release()
                return frame_data
            else:
                logger.error(f"Frame grab failed: {grabResult.GetErrorCode()}")
                self.stats.frames_dropped += 1
                grabResult.Release()
                return None
                
        except Exception as e:
            logger.error(f"Error grabbing frame: {e}")
            self.stats.frames_dropped += 1
            return None
    
    async def trigger_software(self) -> bool:
        """软件触发"""
        try:
            if not self.camera or not self._is_acquiring:
                logger.error("Camera not ready for trigger")
                return False
            
            if self.config.trigger_mode != TriggerMode.SOFTWARE:
                logger.error("Camera not in software trigger mode")
                return False
            
            self.camera.TriggerSoftware.Execute()
            return True
            
        except Exception as e:
            logger.error(f"Software trigger failed: {e}")
            return False
    
    async def get_parameter(self, param_name: str) -> Any:
        """获取相机参数"""
        try:
            if not self.camera or not self.camera.IsOpen():
                return None
            
            node = self.camera.GetNodeMap().GetNode(param_name)
            if node and pylon.IsReadable(node):
                return node.GetValue()
            return None
            
        except Exception as e:
            logger.error(f"Error getting parameter {param_name}: {e}")
            return None
    
    async def set_parameter(self, param_name: str, value: Any) -> bool:
        """设置相机参数"""
        try:
            if not self.camera or not self.camera.IsOpen():
                return False
            
            node = self.camera.GetNodeMap().GetNode(param_name)
            if node and pylon.IsWritable(node):
                node.SetValue(value)
                return True
            return False
            
        except Exception as e:
            logger.error(f"Error setting parameter {param_name}: {e}")
            return False
    
    async def get_available_devices(self) -> List[CameraInfo]:
        """获取可用的Basler设备列表"""
        try:
            devices = []
            tlFactory = pylon.TlFactory.GetInstance()
            device_list = tlFactory.EnumerateDevices()
            
            for device in device_list:
                info = CameraInfo(
                    device_id=device.GetDeviceClass(),
                    model=device.GetModelName(),
                    serial_number=device.GetSerialNumber(),
                    firmware_version=device.GetDeviceVersion(),
                    interface="GigE" if "GigE" in device.GetDeviceClass() else "USB",
                    ip_address=device.GetIpAddress() if hasattr(device, 'GetIpAddress') else None,
                    mac_address=device.GetMacAddress() if hasattr(device, 'GetMacAddress') else None
                )
                devices.append(info)
            
            return devices
            
        except Exception as e:
            logger.error(f"Error enumerating Basler devices: {e}")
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
            
            # 获取相机温度（如果支持）
            if self.camera and self.camera.IsOpen():
                try:
                    temp_node = self.camera.GetNodeMap().GetNode("DeviceTemperature")
                    if temp_node and pylon.IsReadable(temp_node):
                        health_info["temperature"] = float(temp_node.GetValue())
                except:
                    pass
            
            return health_info
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}