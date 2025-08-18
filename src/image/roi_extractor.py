"""
ROI提取器
提供感兴趣区域的定义、提取和管理功能
"""

import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass
from loguru import logger


@dataclass
class ROIRegion:
    """ROI区域定义"""
    name: str
    x: int
    y: int
    width: int
    height: int
    rotation: float = 0.0  # 旋转角度（度）
    enabled: bool = True
    color: Tuple[int, int, int] = (0, 255, 0)  # BGR颜色
    thickness: int = 2


@dataclass
class ROIResult:
    """ROI提取结果"""
    region: ROIRegion
    roi_image: np.ndarray
    mask: Optional[np.ndarray] = None
    bounding_rect: Optional[Tuple[int, int, int, int]] = None
    center_point: Optional[Tuple[int, int]] = None


class ROIExtractor:
    """ROI提取器"""
    
    def __init__(self, regions: List[ROIRegion] = None):
        self.regions = regions or []
        self._rotation_cache = {}  # 缓存旋转矩阵
    
    def add_region(self, region: ROIRegion) -> None:
        """添加ROI区域"""
        # 检查是否已存在同名区域
        for i, existing_region in enumerate(self.regions):
            if existing_region.name == region.name:
                self.regions[i] = region
                logger.info(f"Updated ROI region: {region.name}")
                return
        
        self.regions.append(region)
        logger.info(f"Added ROI region: {region.name}")
    
    def remove_region(self, name: str) -> bool:
        """移除ROI区域"""
        for i, region in enumerate(self.regions):
            if region.name == name:
                del self.regions[i]
                logger.info(f"Removed ROI region: {name}")
                return True
        return False
    
    def get_region(self, name: str) -> Optional[ROIRegion]:
        """获取ROI区域"""
        for region in self.regions:
            if region.name == name:
                return region
        return None
    
    def extract_roi(self, image: np.ndarray, region_name: str) -> Optional[ROIResult]:
        """
        提取单个ROI区域
        
        Args:
            image: 输入图像
            region_name: ROI区域名称
            
        Returns:
            Optional[ROIResult]: 提取结果，失败返回None
        """
        region = self.get_region(region_name)
        if not region or not region.enabled:
            return None
        
        try:
            if region.rotation == 0.0:
                # 无旋转的简单提取
                return self._extract_simple_roi(image, region)
            else:
                # 有旋转的复杂提取
                return self._extract_rotated_roi(image, region)
                
        except Exception as e:
            logger.error(f"Failed to extract ROI {region_name}: {e}")
            return None
    
    def extract_all_rois(self, image: np.ndarray) -> Dict[str, ROIResult]:
        """
        提取所有启用的ROI区域
        
        Args:
            image: 输入图像
            
        Returns:
            Dict[str, ROIResult]: 所有提取结果
        """
        results = {}
        
        for region in self.regions:
            if region.enabled:
                result = self.extract_roi(image, region.name)
                if result:
                    results[region.name] = result
        
        return results
    
    def _extract_simple_roi(self, image: np.ndarray, region: ROIRegion) -> ROIResult:
        """提取简单ROI（无旋转）"""
        # 确保ROI在图像范围内
        h, w = image.shape[:2]
        x1 = max(0, region.x)
        y1 = max(0, region.y)
        x2 = min(w, region.x + region.width)
        y2 = min(h, region.y + region.height)
        
        # 提取ROI
        roi_image = image[y1:y2, x1:x2]
        
        # 计算中心点
        center_x = (x1 + x2) // 2
        center_y = (y1 + y2) // 2
        
        return ROIResult(
            region=region,
            roi_image=roi_image,
            bounding_rect=(x1, y1, x2 - x1, y2 - y1),
            center_point=(center_x, center_y)
        )
    
    def _extract_rotated_roi(self, image: np.ndarray, region: ROIRegion) -> ROIResult:
        """提取旋转ROI"""
        h, w = image.shape[:2]
        
        # 计算旋转中心
        center_x = region.x + region.width // 2
        center_y = region.y + region.height // 2
        
        # 获取旋转矩阵
        rotation_key = (center_x, center_y, region.rotation)
        if rotation_key not in self._rotation_cache:
            self._rotation_cache[rotation_key] = cv2.getRotationMatrix2D(
                (center_x, center_y), region.rotation, 1.0
            )
        
        rotation_matrix = self._rotation_cache[rotation_key]
        
        # 计算旋转后的边界框
        corners = np.array([
            [region.x, region.y],
            [region.x + region.width, region.y],
            [region.x + region.width, region.y + region.height],
            [region.x, region.y + region.height]
        ], dtype=np.float32)
        
        # 应用旋转变换
        rotated_corners = cv2.transform(corners.reshape(1, -1, 2), rotation_matrix)
        rotated_corners = rotated_corners.reshape(-1, 2)
        
        # 计算新的边界框
        x_min, y_min = rotated_corners.min(axis=0).astype(int)
        x_max, y_max = rotated_corners.max(axis=0).astype(int)
        
        # 确保边界框在图像范围内
        x_min = max(0, x_min)
        y_min = max(0, y_min)
        x_max = min(w, x_max)
        y_max = min(h, y_max)
        
        # 创建掩码
        mask = np.zeros((h, w), dtype=np.uint8)
        roi_corners = corners.astype(np.int32)
        cv2.fillPoly(mask, [roi_corners], 255)
        
        # 应用旋转到掩码
        rotated_mask = cv2.warpAffine(mask, rotation_matrix, (w, h))
        
        # 提取ROI区域
        roi_image = image[y_min:y_max, x_min:x_max]
        roi_mask = rotated_mask[y_min:y_max, x_min:x_max]
        
        return ROIResult(
            region=region,
            roi_image=roi_image,
            mask=roi_mask,
            bounding_rect=(x_min, y_min, x_max - x_min, y_max - y_min),
            center_point=(center_x, center_y)
        )
    
    def draw_rois(self, image: np.ndarray, show_names: bool = True) -> np.ndarray:
        """
        在图像上绘制所有ROI区域
        
        Args:
            image: 输入图像
            show_names: 是否显示区域名称
            
        Returns:
            np.ndarray: 绘制了ROI的图像
        """
        result_image = image.copy()
        
        for region in self.regions:
            if not region.enabled:
                continue
                
            try:
                if region.rotation == 0.0:
                    # 绘制矩形
                    cv2.rectangle(
                        result_image,
                        (region.x, region.y),
                        (region.x + region.width, region.y + region.height),
                        region.color,
                        region.thickness
                    )
                else:
                    # 绘制旋转矩形
                    center = (region.x + region.width // 2, region.y + region.height // 2)
                    rect = (center, (region.width, region.height), region.rotation)
                    box = cv2.boxPoints(rect)
                    box = np.int32(box)
                    cv2.drawContours(result_image, [box], 0, region.color, region.thickness)
                
                # 绘制区域名称
                if show_names:
                    text_pos = (region.x, region.y - 10 if region.y > 20 else region.y + 20)
                    cv2.putText(
                        result_image,
                        region.name,
                        text_pos,
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        region.color,
                        1
                    )
                    
            except Exception as e:
                logger.error(f"Failed to draw ROI {region.name}: {e}")
        
        return result_image
    
    def validate_regions(self, image_shape: Tuple[int, int]) -> List[str]:
        """
        验证ROI区域是否有效
        
        Args:
            image_shape: 图像尺寸 (height, width)
            
        Returns:
            List[str]: 无效区域的名称列表
        """
        h, w = image_shape
        invalid_regions = []
        
        for region in self.regions:
            # 检查边界
            if (region.x < 0 or region.y < 0 or 
                region.x + region.width > w or 
                region.y + region.height > h):
                invalid_regions.append(region.name)
                continue
            
            # 检查尺寸
            if region.width <= 0 or region.height <= 0:
                invalid_regions.append(region.name)
                continue
        
        return invalid_regions
    
    def auto_adjust_regions(self, image_shape: Tuple[int, int]) -> int:
        """
        自动调整ROI区域以适应图像尺寸
        
        Args:
            image_shape: 图像尺寸 (height, width)
            
        Returns:
            int: 调整的区域数量
        """
        h, w = image_shape
        adjusted_count = 0
        
        for region in self.regions:
            original_region = ROIRegion(**region.__dict__)
            
            # 调整坐标
            region.x = max(0, min(region.x, w - 1))
            region.y = max(0, min(region.y, h - 1))
            
            # 调整宽度和高度
            region.width = min(region.width, w - region.x)
            region.height = min(region.height, h - region.y)
            
            # 确保最小尺寸
            region.width = max(1, region.width)
            region.height = max(1, region.height)
            
            # 检查是否有变化
            if (region.x != original_region.x or 
                region.y != original_region.y or
                region.width != original_region.width or
                region.height != original_region.height):
                adjusted_count += 1
                logger.info(f"Adjusted ROI region {region.name}")
        
        return adjusted_count
    
    def get_roi_statistics(self, image: np.ndarray, region_name: str) -> Optional[Dict[str, Any]]:
        """
        获取ROI区域的统计信息
        
        Args:
            image: 输入图像
            region_name: ROI区域名称
            
        Returns:
            Optional[Dict[str, Any]]: 统计信息
        """
        roi_result = self.extract_roi(image, region_name)
        if not roi_result:
            return None
        
        roi_image = roi_result.roi_image
        
        # 转换为灰度图像（如果需要）
        if len(roi_image.shape) == 3:
            gray_roi = cv2.cvtColor(roi_image, cv2.COLOR_BGR2GRAY)
        else:
            gray_roi = roi_image
        
        # 计算统计信息
        stats = {
            "mean": float(np.mean(gray_roi)),
            "std": float(np.std(gray_roi)),
            "min": int(np.min(gray_roi)),
            "max": int(np.max(gray_roi)),
            "median": float(np.median(gray_roi)),
            "area": int(roi_result.region.width * roi_result.region.height),
            "non_zero_pixels": int(np.count_nonzero(gray_roi))
        }
        
        # 计算直方图
        hist = cv2.calcHist([gray_roi], [0], None, [256], [0, 256])
        stats["histogram"] = hist.flatten().tolist()
        
        return stats
    
    def clear_cache(self) -> None:
        """清除旋转矩阵缓存"""
        self._rotation_cache.clear()
        logger.info("ROI rotation cache cleared")
    
    def get_region_count(self) -> int:
        """获取区域数量"""
        return len(self.regions)
    
    def get_enabled_region_count(self) -> int:
        """获取启用的区域数量"""
        return sum(1 for region in self.regions if region.enabled)