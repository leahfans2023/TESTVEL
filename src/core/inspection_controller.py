"""
检测控制器
实现完整的检测流程链：相机采集 → 光源控制 → 图像处理 → AI判断 → 结果输出
"""

import asyncio
import time
from typing import Optional, Dict, Any, Callable
from loguru import logger
from dataclasses import dataclass

from ..camera.camera_manager import CameraManager
from ..light.light_manager import LightManager
from ..image.image_processor import ImageProcessor, ProcessingParams
from ..image.roi_extractor import ROIExtractor
from ..ai.gemini_classifier import GeminiClassifier
from ..ai.classification_result import ClassificationResult, ClassificationStatus
from ..comm.message_types import InspectionResult, InspectionStatus


@dataclass
class InspectionStats:
    """检测统计信息"""
    total_inspections: int = 0
    pass_count: int = 0
    fail_count: int = 0
    error_count: int = 0
    
    total_time_ms: float = 0.0
    average_time_ms: float = 0.0
    min_time_ms: float = float('inf')
    max_time_ms: float = 0.0
    
    camera_time_ms: float = 0.0
    light_time_ms: float = 0.0
    processing_time_ms: float = 0.0
    ai_time_ms: float = 0.0
    
    def update(self, result: InspectionResult):
        """更新统计信息"""
        self.total_inspections += 1
        
        if result.result == InspectionStatus.PASS:
            self.pass_count += 1
        elif result.result == InspectionStatus.FAIL:
            self.fail_count += 1
        elif result.result == InspectionStatus.ERROR:
            self.error_count += 1
        
        # 更新时间统计
        total_time = result.total_time_ms
        self.total_time_ms += total_time
        self.average_time_ms = self.total_time_ms / self.total_inspections
        self.min_time_ms = min(self.min_time_ms, total_time)
        self.max_time_ms = max(self.max_time_ms, total_time)
        
        # 更新各阶段时间
        self.camera_time_ms += result.camera_time_ms
        self.ai_time_ms += result.ai_time_ms
    
    def get_pass_rate(self) -> float:
        """获取通过率"""
        if self.total_inspections == 0:
            return 0.0
        return self.pass_count / self.total_inspections
    
    def reset(self):
        """重置统计"""
        self.__init__()


class InspectionController:
    """检测控制器"""
    
    def __init__(self, 
                 camera_manager: CameraManager,
                 light_manager: LightManager,
                 image_processor: ImageProcessor,
                 roi_extractor: ROIExtractor,
                 ai_classifier: GeminiClassifier):
        
        self.camera_manager = camera_manager
        self.light_manager = light_manager
        self.image_processor = image_processor
        self.roi_extractor = roi_extractor
        self.ai_classifier = ai_classifier
        
        self.stats = InspectionStats()
        self._sequence_id = 0
        self._running = False
        self._inspection_lock = asyncio.Lock()
        
        # 回调函数
        self.result_callback: Optional[Callable[[InspectionResult], None]] = None
        self.error_callback: Optional[Callable[[str, int], None]] = None
        
        # 配置参数
        self.save_images = True
        self.save_pass_images = False
        self.save_fail_images = True
        self.image_save_path = "data/images"
        
        logger.info("Inspection controller initialized")
    
    async def start(self) -> bool:
        """启动检测控制器"""
        try:
            logger.info("Starting inspection controller")
            
            # 检查所有组件状态
            if not self.camera_manager.is_connected():
                logger.error("Camera not connected")
                return False
            
            if not self.light_manager.is_connected():
                logger.error("Light controller not connected")
                return False
            
            # 启动相机采集
            if not await self.camera_manager.start_acquisition():
                logger.error("Failed to start camera acquisition")
                return False
            
            self._running = True
            logger.info("Inspection controller started successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start inspection controller: {e}")
            return False
    
    async def stop(self) -> bool:
        """停止检测控制器"""
        try:
            logger.info("Stopping inspection controller")
            
            self._running = False
            
            # 停止相机采集
            await self.camera_manager.stop_acquisition()
            
            # 关闭所有光源
            await self.light_manager.turn_off_all_channels()
            
            logger.info("Inspection controller stopped")
            return True
            
        except Exception as e:
            logger.error(f"Error stopping inspection controller: {e}")
            return False
    
    async def single_inspection(self, save_image: bool = None) -> InspectionResult:
        """
        执行单次检测
        
        Args:
            save_image: 是否保存图像，None使用默认配置
            
        Returns:
            InspectionResult: 检测结果
        """
        async with self._inspection_lock:
            start_time = time.time()
            self._sequence_id += 1
            sequence_id = self._sequence_id
            
            logger.info(f"Starting inspection #{sequence_id}")
            
            try:
                # 1. 光源控制 - 开始光照序列
                light_start_time = time.time()
                if not await self.light_manager.execute_lighting_sequence():
                    return self._create_error_result(
                        sequence_id, 2001, "Light control failed", start_time
                    )
                light_time = (time.time() - light_start_time) * 1000
                
                # 2. 相机采集
                camera_start_time = time.time()
                frame_data = await self.camera_manager.grab_frame(timeout_ms=5000)
                if not frame_data:
                    await self.light_manager.finish_lighting_sequence()
                    return self._create_error_result(
                        sequence_id, 1001, "Camera grab failed", start_time
                    )
                camera_time = (time.time() - camera_start_time) * 1000
                
                # 3. 完成光照序列
                await self.light_manager.finish_lighting_sequence()
                
                # 4. 图像处理
                processing_start_time = time.time()
                processed_result = self.image_processor.process_frame(frame_data)
                processing_time = (time.time() - processing_start_time) * 1000
                
                # 5. ROI提取（如果配置了ROI）
                inspection_image = processed_result.processed_image
                if self.roi_extractor.get_enabled_region_count() > 0:
                    roi_results = self.roi_extractor.extract_all_rois(inspection_image)
                    if roi_results:
                        # 使用第一个ROI区域进行检测
                        first_roi = next(iter(roi_results.values()))
                        inspection_image = first_roi.roi_image
                
                # 6. AI判断
                ai_start_time = time.time()
                classification_result = await self.ai_classifier.classify_image(inspection_image)
                ai_time = (time.time() - ai_start_time) * 1000
                
                # 7. 创建检测结果
                total_time = (time.time() - start_time) * 1000
                
                result = InspectionResult(
                    result=self._map_classification_to_inspection_status(classification_result.status),
                    confidence=classification_result.confidence,
                    timestamp=start_time,
                    sequence_id=sequence_id,
                    total_time_ms=total_time,
                    camera_time_ms=camera_time,
                    ai_time_ms=ai_time,
                    error_code=0,
                    image_quality_score=processed_result.image_quality_score
                )
                
                # 8. 保存图像（如果需要）
                should_save = save_image
                if should_save is None:
                    should_save = (
                        self.save_images and 
                        ((result.is_pass() and self.save_pass_images) or 
                         (result.is_fail() and self.save_fail_images) or
                         result.is_error())
                    )
                
                if should_save:
                    image_path = await self._save_inspection_image(
                        processed_result.processed_image, result
                    )
                    result.image_path = image_path
                
                # 9. 更新统计
                self.stats.update(result)
                
                # 10. 调用回调
                if self.result_callback:
                    try:
                        self.result_callback(result)
                    except Exception as e:
                        logger.error(f"Result callback error: {e}")
                
                logger.info(f"Inspection #{sequence_id} completed: {result.result.value} "
                           f"(confidence: {result.confidence:.3f}, time: {total_time:.1f}ms)")
                
                return result
                
            except Exception as e:
                logger.error(f"Inspection #{sequence_id} failed: {e}")
                
                # 确保关闭光源
                try:
                    await self.light_manager.finish_lighting_sequence()
                except:
                    pass
                
                error_result = self._create_error_result(
                    sequence_id, 9999, f"Inspection error: {str(e)}", start_time
                )
                
                self.stats.update(error_result)
                
                if self.error_callback:
                    try:
                        self.error_callback(str(e), 9999)
                    except Exception as cb_e:
                        logger.error(f"Error callback failed: {cb_e}")
                
                return error_result
    
    def _map_classification_to_inspection_status(self, classification_status: ClassificationStatus) -> InspectionStatus:
        """映射分类状态到检测状态"""
        mapping = {
            ClassificationStatus.PASS: InspectionStatus.PASS,
            ClassificationStatus.FAIL: InspectionStatus.FAIL,
            ClassificationStatus.ERROR: InspectionStatus.ERROR,
            ClassificationStatus.UNCERTAIN: InspectionStatus.UNKNOWN
        }
        return mapping.get(classification_status, InspectionStatus.ERROR)
    
    def _create_error_result(self, sequence_id: int, error_code: int, 
                           error_message: str, start_time: float) -> InspectionResult:
        """创建错误结果"""
        total_time = (time.time() - start_time) * 1000
        
        return InspectionResult(
            result=InspectionStatus.ERROR,
            confidence=0.0,
            timestamp=start_time,
            sequence_id=sequence_id,
            total_time_ms=total_time,
            error_code=error_code,
            error_message=error_message
        )
    
    async def _save_inspection_image(self, image, result: InspectionResult) -> Optional[str]:
        """保存检测图像"""
        try:
            import os
            import cv2
            from datetime import datetime
            
            # 确保目录存在
            os.makedirs(self.image_save_path, exist_ok=True)
            
            # 生成文件名
            timestamp = datetime.fromtimestamp(result.timestamp)
            filename = f"{timestamp.strftime('%Y%m%d_%H%M%S')}_{result.sequence_id:06d}_{result.result.value}.jpg"
            filepath = os.path.join(self.image_save_path, filename)
            
            # 保存图像
            success = cv2.imwrite(filepath, image)
            if success:
                logger.debug(f"Image saved: {filepath}")
                return filepath
            else:
                logger.error(f"Failed to save image: {filepath}")
                return None
                
        except Exception as e:
            logger.error(f"Error saving image: {e}")
            return None
    
    async def continuous_inspection(self, interval_ms: int = 100) -> None:
        """
        连续检测模式
        
        Args:
            interval_ms: 检测间隔（毫秒）
        """
        logger.info(f"Starting continuous inspection (interval: {interval_ms}ms)")
        
        while self._running:
            try:
                # 执行单次检测
                result = await self.single_inspection()
                
                # 等待间隔时间
                if interval_ms > 0:
                    await asyncio.sleep(interval_ms / 1000.0)
                    
            except Exception as e:
                logger.error(f"Error in continuous inspection: {e}")
                await asyncio.sleep(1.0)  # 错误时等待1秒
    
    def set_result_callback(self, callback: Callable[[InspectionResult], None]):
        """设置结果回调函数"""
        self.result_callback = callback
    
    def set_error_callback(self, callback: Callable[[str, int], None]):
        """设置错误回调函数"""
        self.error_callback = callback
    
    def get_stats(self) -> InspectionStats:
        """获取统计信息"""
        return self.stats
    
    def reset_stats(self):
        """重置统计信息"""
        self.stats.reset()
        logger.info("Inspection statistics reset")
    
    def is_running(self) -> bool:
        """检查是否正在运行"""
        return self._running
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态信息"""
        return {
            "running": self._running,
            "sequence_id": self._sequence_id,
            "camera_connected": self.camera_manager.is_connected(),
            "camera_acquiring": self.camera_manager.is_acquiring(),
            "light_connected": self.light_manager.is_connected(),
            "total_inspections": self.stats.total_inspections,
            "pass_rate": self.stats.get_pass_rate(),
            "average_time_ms": self.stats.average_time_ms,
            "roi_count": self.roi_extractor.get_enabled_region_count()
        }
    
    async def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            camera_health = await self.camera_manager.get_status()
            light_health = await self.light_manager.get_status()
            ai_health = self.ai_classifier.health_check()
            
            return {
                "controller_status": "healthy" if self._running else "stopped",
                "camera_health": camera_health,
                "light_health": light_health,
                "ai_health": ai_health,
                "inspection_stats": {
                    "total": self.stats.total_inspections,
                    "pass_rate": self.stats.get_pass_rate(),
                    "average_time_ms": self.stats.average_time_ms
                }
            }
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}