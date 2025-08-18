"""
图像处理器
提供图像预处理、增强、滤波等功能
"""

import cv2
import numpy as np
from typing import Optional, Dict, Any, Tuple, List
from dataclasses import dataclass
from loguru import logger

from ..camera.camera_interface import FrameData


@dataclass
class ProcessingParams:
    """图像处理参数"""
    # 去噪参数
    denoise_enabled: bool = True
    denoise_method: str = "gaussian"  # gaussian, bilateral, nlm
    denoise_kernel_size: int = 3
    denoise_sigma: float = 0.8
    
    # 直方图均衡化
    histogram_equalization: bool = False
    clahe_enabled: bool = False
    clahe_clip_limit: float = 2.0
    clahe_tile_size: Tuple[int, int] = (8, 8)
    
    # 几何校正
    geometric_correction: bool = False
    calibration_file: Optional[str] = None
    
    # 亮度对比度调整
    brightness: int = 0  # -100 to 100
    contrast: float = 1.0  # 0.5 to 3.0
    gamma: float = 1.0  # 0.1 to 3.0
    
    # 锐化
    sharpening_enabled: bool = False
    sharpening_strength: float = 1.0
    
    # 边缘检测预处理
    edge_enhancement: bool = False
    edge_threshold: float = 0.1


@dataclass
class ProcessingResult:
    """处理结果"""
    processed_image: np.ndarray
    original_image: np.ndarray
    processing_time_ms: float
    applied_operations: List[str]
    image_quality_score: float = 0.0


class ImageProcessor:
    """图像处理器"""
    
    def __init__(self, params: ProcessingParams):
        self.params = params
        self._clahe = None
        self._setup_clahe()
    
    def _setup_clahe(self):
        """设置CLAHE对象"""
        if self.params.clahe_enabled:
            self._clahe = cv2.createCLAHE(
                clipLimit=self.params.clahe_clip_limit,
                tileGridSize=self.params.clahe_tile_size
            )
    
    def process_frame(self, frame_data: FrameData) -> ProcessingResult:
        """
        处理帧数据
        
        Args:
            frame_data: 输入帧数据
            
        Returns:
            ProcessingResult: 处理结果
        """
        import time
        start_time = time.time()
        
        try:
            original_image = frame_data.image.copy()
            processed_image = frame_data.image.copy()
            applied_operations = []
            
            # 确保图像是单通道或三通道
            if len(processed_image.shape) == 3 and processed_image.shape[2] == 4:
                processed_image = cv2.cvtColor(processed_image, cv2.COLOR_BGRA2BGR)
            
            # 1. 去噪
            if self.params.denoise_enabled:
                processed_image = self._apply_denoising(processed_image)
                applied_operations.append("denoising")
            
            # 2. 亮度对比度调整
            if self.params.brightness != 0 or self.params.contrast != 1.0:
                processed_image = self._adjust_brightness_contrast(processed_image)
                applied_operations.append("brightness_contrast")
            
            # 3. Gamma校正
            if self.params.gamma != 1.0:
                processed_image = self._apply_gamma_correction(processed_image)
                applied_operations.append("gamma_correction")
            
            # 4. 直方图均衡化
            if self.params.histogram_equalization or self.params.clahe_enabled:
                processed_image = self._apply_histogram_equalization(processed_image)
                applied_operations.append("histogram_equalization")
            
            # 5. 锐化
            if self.params.sharpening_enabled:
                processed_image = self._apply_sharpening(processed_image)
                applied_operations.append("sharpening")
            
            # 6. 边缘增强
            if self.params.edge_enhancement:
                processed_image = self._apply_edge_enhancement(processed_image)
                applied_operations.append("edge_enhancement")
            
            # 计算图像质量分数
            quality_score = self._calculate_image_quality(processed_image)
            
            processing_time = (time.time() - start_time) * 1000
            
            return ProcessingResult(
                processed_image=processed_image,
                original_image=original_image,
                processing_time_ms=processing_time,
                applied_operations=applied_operations,
                image_quality_score=quality_score
            )
            
        except Exception as e:
            logger.error(f"Image processing failed: {e}")
            processing_time = (time.time() - start_time) * 1000
            
            return ProcessingResult(
                processed_image=frame_data.image,
                original_image=frame_data.image,
                processing_time_ms=processing_time,
                applied_operations=["error"],
                image_quality_score=0.0
            )
    
    def _apply_denoising(self, image: np.ndarray) -> np.ndarray:
        """应用去噪"""
        try:
            if self.params.denoise_method == "gaussian":
                return cv2.GaussianBlur(
                    image, 
                    (self.params.denoise_kernel_size, self.params.denoise_kernel_size),
                    self.params.denoise_sigma
                )
            elif self.params.denoise_method == "bilateral":
                return cv2.bilateralFilter(
                    image, 
                    self.params.denoise_kernel_size, 
                    self.params.denoise_sigma * 100,
                    self.params.denoise_sigma * 100
                )
            elif self.params.denoise_method == "nlm":
                if len(image.shape) == 3:
                    return cv2.fastNlMeansDenoisingColored(
                        image, None, 
                        self.params.denoise_sigma * 10,
                        self.params.denoise_sigma * 10,
                        7, 21
                    )
                else:
                    return cv2.fastNlMeansDenoising(
                        image, None,
                        self.params.denoise_sigma * 10,
                        7, 21
                    )
            else:
                return image
                
        except Exception as e:
            logger.error(f"Denoising failed: {e}")
            return image
    
    def _adjust_brightness_contrast(self, image: np.ndarray) -> np.ndarray:
        """调整亮度和对比度"""
        try:
            # 转换为float32以避免溢出
            img_float = image.astype(np.float32)
            
            # 应用对比度和亮度调整
            adjusted = img_float * self.params.contrast + self.params.brightness
            
            # 限制值范围并转换回uint8
            adjusted = np.clip(adjusted, 0, 255).astype(np.uint8)
            
            return adjusted
            
        except Exception as e:
            logger.error(f"Brightness/contrast adjustment failed: {e}")
            return image
    
    def _apply_gamma_correction(self, image: np.ndarray) -> np.ndarray:
        """应用Gamma校正"""
        try:
            # 构建查找表
            inv_gamma = 1.0 / self.params.gamma
            table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
            
            # 应用Gamma校正
            return cv2.LUT(image, table)
            
        except Exception as e:
            logger.error(f"Gamma correction failed: {e}")
            return image
    
    def _apply_histogram_equalization(self, image: np.ndarray) -> np.ndarray:
        """应用直方图均衡化"""
        try:
            if len(image.shape) == 3:
                # 彩色图像：转换到YUV空间，只对Y通道进行均衡化
                yuv = cv2.cvtColor(image, cv2.COLOR_BGR2YUV)
                
                if self.params.clahe_enabled and self._clahe:
                    yuv[:, :, 0] = self._clahe.apply(yuv[:, :, 0])
                elif self.params.histogram_equalization:
                    yuv[:, :, 0] = cv2.equalizeHist(yuv[:, :, 0])
                
                return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR)
            else:
                # 灰度图像
                if self.params.clahe_enabled and self._clahe:
                    return self._clahe.apply(image)
                elif self.params.histogram_equalization:
                    return cv2.equalizeHist(image)
                else:
                    return image
                    
        except Exception as e:
            logger.error(f"Histogram equalization failed: {e}")
            return image
    
    def _apply_sharpening(self, image: np.ndarray) -> np.ndarray:
        """应用锐化"""
        try:
            # 创建锐化核
            kernel = np.array([[-1, -1, -1],
                              [-1, 9, -1],
                              [-1, -1, -1]]) * self.params.sharpening_strength
            
            # 调整中心值以保持亮度
            kernel[1, 1] = 8 + self.params.sharpening_strength
            
            # 应用卷积
            sharpened = cv2.filter2D(image, -1, kernel)
            
            return sharpened
            
        except Exception as e:
            logger.error(f"Sharpening failed: {e}")
            return image
    
    def _apply_edge_enhancement(self, image: np.ndarray) -> np.ndarray:
        """应用边缘增强"""
        try:
            # 转换为灰度图像（如果需要）
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # 使用Sobel算子检测边缘
            grad_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            grad_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
            
            # 计算梯度幅值
            magnitude = np.sqrt(grad_x**2 + grad_y**2)
            magnitude = np.clip(magnitude, 0, 255).astype(np.uint8)
            
            # 将边缘信息添加到原图像
            if len(image.shape) == 3:
                # 彩色图像
                enhanced = image.copy()
                for c in range(3):
                    enhanced[:, :, c] = cv2.addWeighted(
                        enhanced[:, :, c], 1.0,
                        magnitude, self.params.edge_threshold,
                        0
                    )
                return enhanced
            else:
                # 灰度图像
                return cv2.addWeighted(
                    image, 1.0,
                    magnitude, self.params.edge_threshold,
                    0
                )
                
        except Exception as e:
            logger.error(f"Edge enhancement failed: {e}")
            return image
    
    def _calculate_image_quality(self, image: np.ndarray) -> float:
        """计算图像质量分数"""
        try:
            # 转换为灰度图像（如果需要）
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image
            
            # 计算拉普拉斯方差（清晰度指标）
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # 计算对比度（标准差）
            contrast = gray.std()
            
            # 计算亮度分布均匀性
            hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
            hist_normalized = hist / hist.sum()
            entropy = -np.sum(hist_normalized * np.log2(hist_normalized + 1e-10))
            
            # 综合质量分数（0-100）
            quality_score = min(100, (laplacian_var / 1000 * 30 + 
                                    contrast / 128 * 40 + 
                                    entropy / 8 * 30))
            
            return quality_score
            
        except Exception as e:
            logger.error(f"Quality calculation failed: {e}")
            return 0.0
    
    def update_params(self, new_params: ProcessingParams) -> None:
        """更新处理参数"""
        self.params = new_params
        self._setup_clahe()
        logger.info("Image processing parameters updated")
    
    def get_params(self) -> ProcessingParams:
        """获取当前处理参数"""
        return self.params
    
    def reset_params(self) -> None:
        """重置为默认参数"""
        self.params = ProcessingParams()
        self._setup_clahe()
        logger.info("Image processing parameters reset to defaults")