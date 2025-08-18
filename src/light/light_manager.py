"""
光源管理器
负责光源控制器的创建、连接管理、健康监测和自动重连
"""

import asyncio
import time
from typing import Optional, Dict, Any, Type
from loguru import logger

from .light_interface import LightInterface, LightConfig, LightStatus
from .tcp_light_controller import TCPLightController


class LightManager:
    """光源管理器"""
    
    def __init__(self, config: LightConfig):
        self.config = config
        self.controller: Optional[LightInterface] = None
        self._health_check_task: Optional[asyncio.Task] = None
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 3
        self._health_check_interval = 30  # 秒
        self._last_health_check = 0
        
        # 控制器类型映射
        self._controller_classes: Dict[str, Type[LightInterface]] = {
            "tcp": TCPLightController
        }
    
    def _get_controller_class(self) -> Type[LightInterface]:
        """根据配置获取控制器类"""
        protocol = self.config.protocol.lower()
        return self._controller_classes.get(protocol, TCPLightController)
    
    async def initialize(self) -> bool:
        """初始化光源管理器"""
        try:
            logger.info("Initializing light manager")
            
            # 创建控制器实例
            controller_class = self._get_controller_class()
            self.controller = controller_class(self.config)
            
            # 连接控制器
            if await self.controller.connect():
                logger.info("Light manager initialized successfully")
                
                # 启动健康检查任务
                self._health_check_task = asyncio.create_task(self._health_check_loop())
                return True
            else:
                logger.error("Failed to connect light controller during initialization")
                return False
                
        except Exception as e:
            logger.error(f"Light manager initialization failed: {e}")
            return False
    
    async def shutdown(self) -> None:
        """关闭光源管理器"""
        try:
            logger.info("Shutting down light manager")
            
            # 停止健康检查任务
            if self._health_check_task:
                self._health_check_task.cancel()
                try:
                    await self._health_check_task
                except asyncio.CancelledError:
                    pass
            
            # 断开控制器连接
            if self.controller:
                await self.controller.disconnect()
            
            logger.info("Light manager shutdown complete")
            
        except Exception as e:
            logger.error(f"Error during light manager shutdown: {e}")
    
    async def execute_lighting_sequence(self) -> bool:
        """执行完整的光照序列"""
        if not self.controller:
            logger.error("Light controller not initialized")
            return False
        
        try:
            # 执行光照序列
            success = await self.controller.lighting_sequence()
            if success:
                self.controller.status = LightStatus.ACTIVE
            return success
            
        except Exception as e:
            logger.error(f"Lighting sequence failed: {e}")
            return False
    
    async def finish_lighting_sequence(self) -> bool:
        """完成光照序列"""
        if not self.controller:
            logger.error("Light controller not initialized")
            return False
        
        try:
            success = await self.controller.finish_lighting_sequence()
            if success:
                self.controller.status = LightStatus.CONNECTED
            return success
            
        except Exception as e:
            logger.error(f"Failed to finish lighting sequence: {e}")
            return False
    
    async def set_channel_intensity(self, channel: int, intensity: int) -> bool:
        """设置通道亮度"""
        if not self.controller:
            logger.error("Light controller not initialized")
            return False
        
        return await self.controller.set_channel_intensity(channel, intensity)
    
    async def turn_on_all_channels(self) -> bool:
        """打开所有通道"""
        if not self.controller:
            logger.error("Light controller not initialized")
            return False
        
        return await self.controller.turn_on_all_channels()
    
    async def turn_off_all_channels(self) -> bool:
        """关闭所有通道"""
        if not self.controller:
            logger.error("Light controller not initialized")
            return False
        
        return await self.controller.turn_off_all_channels()
    
    async def update_config(self, new_config: LightConfig) -> bool:
        """更新光源配置"""
        try:
            if not self.controller:
                logger.error("Light controller not initialized")
                return False
            
            # 断开当前连接
            await self.controller.disconnect()
            
            # 更新配置
            self.config = new_config
            self.controller.config = new_config
            
            # 重新连接
            if await self.controller.connect():
                logger.info("Light configuration updated successfully")
                return True
            else:
                logger.error("Failed to reconnect after configuration update")
                return False
                
        except Exception as e:
            logger.error(f"Error updating light configuration: {e}")
            return False
    
    async def get_status(self) -> Dict[str, Any]:
        """获取光源状态"""
        if not self.controller:
            return {
                "status": "not_initialized",
                "connected": False,
                "error": "Light controller not initialized"
            }
        
        health_info = await self.controller.health_check()
        health_info.update({
            "reconnect_attempts": self._reconnect_attempts,
            "last_health_check": self._last_health_check
        })
        
        return health_info
    
    async def get_all_channel_status(self) -> Dict[int, Any]:
        """获取所有通道状态"""
        if not self.controller:
            return {}
        
        return await self.controller.get_all_channel_status()
    
    async def reconnect(self) -> bool:
        """重新连接控制器"""
        try:
            logger.info("Attempting to reconnect light controller")
            
            if self.controller:
                # 断开当前连接
                await self.controller.disconnect()
                
                # 等待一段时间
                await asyncio.sleep(2)
                
                # 重新连接
                if await self.controller.connect():
                    logger.info("Light controller reconnected successfully")
                    self._reconnect_attempts = 0
                    return True
                else:
                    self._reconnect_attempts += 1
                    logger.error(f"Light controller reconnection failed (attempt {self._reconnect_attempts})")
                    return False
            else:
                logger.error("No light controller instance to reconnect")
                return False
                
        except Exception as e:
            logger.error(f"Error during light controller reconnection: {e}")
            self._reconnect_attempts += 1
            return False
    
    async def _health_check_loop(self) -> None:
        """健康检查循环"""
        while True:
            try:
                await asyncio.sleep(self._health_check_interval)
                await self._perform_health_check()
                
            except asyncio.CancelledError:
                logger.info("Light health check loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in light health check loop: {e}")
    
    async def _perform_health_check(self) -> None:
        """执行健康检查"""
        try:
            self._last_health_check = time.time()
            
            if not self.controller:
                logger.warning("Light controller not initialized during health check")
                return
            
            health_info = await self.controller.health_check()
            
            # 检查连接状态
            if not health_info.get("connected", False):
                logger.warning("Light controller disconnected, attempting reconnection")
                
                if self._reconnect_attempts < self._max_reconnect_attempts:
                    await self.reconnect()
                else:
                    logger.error(f"Max reconnection attempts ({self._max_reconnect_attempts}) exceeded")
            
            # 检查触发成功率
            success_rate = health_info.get("success_rate", 1.0)
            if success_rate < 0.95:  # 成功率低于95%
                logger.warning(f"Low light trigger success rate: {success_rate:.2%}")
            
            # 检查通道状态
            active_channels = health_info.get("active_channels", 0)
            total_channels = health_info.get("channel_count", 0)
            
            if active_channels > 0:
                logger.debug(f"Active light channels: {active_channels}/{total_channels}")
            
            logger.debug(f"Light health check completed: {health_info}")
            
        except Exception as e:
            logger.error(f"Light health check failed: {e}")
    
    def is_connected(self) -> bool:
        """检查控制器是否已连接"""
        return self.controller is not None and self.controller.is_connected()
    
    def get_controller_info(self):
        """获取控制器信息"""
        if self.controller:
            return self.controller.get_info()
        return None
    
    def get_controller_stats(self):
        """获取控制器统计信息"""
        if self.controller:
            return self.controller.get_stats()
        return None