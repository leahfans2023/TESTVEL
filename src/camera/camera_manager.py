"""
相机管理器
负责相机的创建、连接管理、健康监测和自动重连
"""

import asyncio
import time
from typing import Optional, Dict, Any, Type
from loguru import logger

from .camera_interface import CameraInterface, CameraConfig, CameraStatus
from .basler_camera import BaslerCamera
from .generic_camera import GenericCamera


class CameraManager:
    """相机管理器"""
    
    def __init__(self, config: CameraConfig):
        self.config = config
        self.camera: Optional[CameraInterface] = None
        self._health_check_task: Optional[asyncio.Task] = None
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 3
        self._health_check_interval = 30  # 秒
        self._last_health_check = 0
        
        # 相机类型映射
        self._camera_classes: Dict[str, Type[CameraInterface]] = {
            "basler": BaslerCamera,
            "generic": GenericCamera
        }
    
    def _get_camera_class(self) -> Type[CameraInterface]:
        """根据配置获取相机类"""
        # 根据品牌或配置选择相机类
        brand = getattr(self.config, 'brand', '').lower()
        
        if brand in ['basler', 'pylon']:
            return BaslerCamera
        else:
            return GenericCamera
    
    async def initialize(self) -> bool:
        """初始化相机管理器"""
        try:
            logger.info("Initializing camera manager")
            
            # 创建相机实例
            camera_class = self._get_camera_class()
            self.camera = camera_class(self.config)
            
            # 连接相机
            if await self.camera.connect():
                logger.info("Camera manager initialized successfully")
                
                # 启动健康检查任务
                self._health_check_task = asyncio.create_task(self._health_check_loop())
                return True
            else:
                logger.error("Failed to connect camera during initialization")
                return False
                
        except Exception as e:
            logger.error(f"Camera manager initialization failed: {e}")
            return False
    
    async def shutdown(self) -> None:
        """关闭相机管理器"""
        try:
            logger.info("Shutting down camera manager")
            
            # 停止健康检查任务
            if self._health_check_task:
                self._health_check_task.cancel()
                try:
                    await self._health_check_task
                except asyncio.CancelledError:
                    pass
            
            # 断开相机连接
            if self.camera:
                await self.camera.disconnect()
            
            logger.info("Camera manager shutdown complete")
            
        except Exception as e:
            logger.error(f"Error during camera manager shutdown: {e}")
    
    async def start_acquisition(self) -> bool:
        """开始图像采集"""
        if not self.camera:
            logger.error("Camera not initialized")
            return False
        
        return await self.camera.start_acquisition()
    
    async def stop_acquisition(self) -> bool:
        """停止图像采集"""
        if not self.camera:
            logger.error("Camera not initialized")
            return False
        
        return await self.camera.stop_acquisition()
    
    async def grab_frame(self, timeout_ms: Optional[int] = None):
        """抓取一帧图像"""
        if not self.camera:
            logger.error("Camera not initialized")
            return None
        
        return await self.camera.grab_frame(timeout_ms)
    
    async def trigger_software(self) -> bool:
        """软件触发"""
        if not self.camera:
            logger.error("Camera not initialized")
            return False
        
        return await self.camera.trigger_software()
    
    async def update_config(self, new_config: CameraConfig) -> bool:
        """更新相机配置"""
        try:
            if not self.camera:
                logger.error("Camera not initialized")
                return False
            
            # 停止采集
            was_acquiring = self.camera.is_acquiring()
            if was_acquiring:
                await self.camera.stop_acquisition()
            
            # 应用新配置
            if await self.camera.configure(new_config):
                self.config = new_config
                
                # 恢复采集状态
                if was_acquiring:
                    await self.camera.start_acquisition()
                
                logger.info("Camera configuration updated successfully")
                return True
            else:
                logger.error("Failed to update camera configuration")
                return False
                
        except Exception as e:
            logger.error(f"Error updating camera configuration: {e}")
            return False
    
    async def get_status(self) -> Dict[str, Any]:
        """获取相机状态"""
        if not self.camera:
            return {
                "status": "not_initialized",
                "connected": False,
                "acquiring": False,
                "error": "Camera not initialized"
            }
        
        health_info = await self.camera.health_check()
        health_info.update({
            "reconnect_attempts": self._reconnect_attempts,
            "last_health_check": self._last_health_check
        })
        
        return health_info
    
    async def reconnect(self) -> bool:
        """重新连接相机"""
        try:
            logger.info("Attempting to reconnect camera")
            
            if self.camera:
                # 断开当前连接
                await self.camera.disconnect()
                
                # 等待一段时间
                await asyncio.sleep(2)
                
                # 重新连接
                if await self.camera.connect():
                    logger.info("Camera reconnected successfully")
                    self._reconnect_attempts = 0
                    return True
                else:
                    self._reconnect_attempts += 1
                    logger.error(f"Camera reconnection failed (attempt {self._reconnect_attempts})")
                    return False
            else:
                logger.error("No camera instance to reconnect")
                return False
                
        except Exception as e:
            logger.error(f"Error during camera reconnection: {e}")
            self._reconnect_attempts += 1
            return False
    
    async def _health_check_loop(self) -> None:
        """健康检查循环"""
        while True:
            try:
                await asyncio.sleep(self._health_check_interval)
                await self._perform_health_check()
                
            except asyncio.CancelledError:
                logger.info("Health check loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")
    
    async def _perform_health_check(self) -> None:
        """执行健康检查"""
        try:
            self._last_health_check = time.time()
            
            if not self.camera:
                logger.warning("Camera not initialized during health check")
                return
            
            health_info = await self.camera.health_check()
            
            # 检查连接状态
            if not health_info.get("connected", False):
                logger.warning("Camera disconnected, attempting reconnection")
                
                if self._reconnect_attempts < self._max_reconnect_attempts:
                    await self.reconnect()
                else:
                    logger.error(f"Max reconnection attempts ({self._max_reconnect_attempts}) exceeded")
            
            # 检查帧率
            fps_actual = health_info.get("fps_actual", 0)
            fps_expected = self.config.frame_rate
            
            if fps_actual < fps_expected * 0.8:  # 如果实际帧率低于期望的80%
                logger.warning(f"Low frame rate detected: {fps_actual:.1f} < {fps_expected * 0.8:.1f}")
            
            # 检查丢帧率
            frames_captured = health_info.get("frames_captured", 0)
            frames_dropped = health_info.get("frames_dropped", 0)
            
            if frames_captured > 0:
                drop_rate = frames_dropped / (frames_captured + frames_dropped)
                if drop_rate > 0.05:  # 丢帧率超过5%
                    logger.warning(f"High frame drop rate: {drop_rate:.2%}")
            
            logger.debug(f"Health check completed: {health_info}")
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
    
    def is_connected(self) -> bool:
        """检查相机是否已连接"""
        return self.camera is not None and self.camera.is_connected()
    
    def is_acquiring(self) -> bool:
        """检查相机是否正在采集"""
        return self.camera is not None and self.camera.is_acquiring()
    
    def get_camera_info(self):
        """获取相机信息"""
        if self.camera:
            return self.camera.get_info()
        return None
    
    def get_camera_stats(self):
        """获取相机统计信息"""
        if self.camera:
            return self.camera.get_stats()
        return None