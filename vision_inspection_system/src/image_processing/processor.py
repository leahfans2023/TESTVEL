"""
图像处理模块
包含去噪、均衡、畸变校正、ROI提取、可视化叠加等功能
"""

import cv2
import numpy as np
import time
import logging
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
from enum import Enum
import json

logger = logging.getLogger(__name__)

class ProcessingMethod(Enum):
    """处理方法枚举"""
    DENOISE_GAUSSIAN = "gaussian"
    DENOISE_BILATERAL = "bilateral"
    DENOISE_NLM = "nlm"  # Non-Local Means
    EQUALIZE_NORMAL = "normal"
    EQUALIZE_ADAPTIVE = "adaptive"
    EQUALIZE_CLAHE = "clahe"

@dataclass
class ROIConfig:
    """ROI配置"""
    name: str
    x: int
    y: int
    width: int
    height: int
    rotation: float = 0
    enabled: bool = True

@dataclass
class ProcessingResult:
    """处理结果"""
    original: np.ndarray
    processed: np.ndarray
    roi_images: Dict[str, np.ndarray]
    visualization: Optional[np.ndarray]
    processing_time_ms: float
    metadata: Dict[str, Any]

class ImageProcessor:
    """图像处理器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.preprocessing_config = config.get("preprocessing", {})
        self.roi_config = config.get("roi_extraction", {})
        self.visualization_config = config.get("visualization", {})
        
        # 初始化ROI列表
        self.rois: List[ROIConfig] = []
        self._init_rois()
        
        # 畸变校正参数
        self.camera_matrix = None
        self.distortion_coeffs = None
        self._init_distortion_params()
        
        # 透视校正参数
        self.perspective_matrix = None
        self._init_perspective_params()
        
        # 处理统计
        self.stats = {
            "total_processed": 0,
            "avg_processing_time_ms": 0,
            "errors": 0
        }
    
    def _init_rois(self):
        """初始化ROI配置"""
        if self.roi_config.get("enabled", True):
            for roi_data in self.roi_config.get("regions", []):
                roi = ROIConfig(
                    name=roi_data["name"],
                    x=roi_data["x"],
                    y=roi_data["y"],
                    width=roi_data["width"],
                    height=roi_data["height"],
                    rotation=roi_data.get("rotation", 0),
                    enabled=roi_data.get("enabled", True)
                )
                self.rois.append(roi)
                logger.info(f"Initialized ROI: {roi.name} at ({roi.x},{roi.y},{roi.width},{roi.height})")
    
    def _init_distortion_params(self):
        """初始化畸变校正参数"""
        distortion = self.preprocessing_config.get("distortion_correction", {})
        if distortion.get("enabled", False):
            # 从配置或文件加载相机标定参数
            if distortion.get("camera_matrix"):
                self.camera_matrix = np.array(distortion["camera_matrix"])
            if distortion.get("distortion_coeffs"):
                self.distortion_coeffs = np.array(distortion["distortion_coeffs"])
            
            # 从标定文件加载
            calib_file = distortion.get("calibration_file")
            if calib_file:
                self._load_calibration(calib_file)
    
    def _init_perspective_params(self):
        """初始化透视校正参数"""
        perspective = self.preprocessing_config.get("perspective_correction", {})
        if perspective.get("enabled", False):
            ref_points = perspective.get("reference_points")
            if ref_points:
                src_points = np.float32(ref_points["source"])
                dst_points = np.float32(ref_points["destination"])
                self.perspective_matrix = cv2.getPerspectiveTransform(src_points, dst_points)
    
    def process(self, image: np.ndarray, metadata: Optional[Dict] = None) -> ProcessingResult:
        """处理图像"""
        start_time = time.time()
        
        try:
            # 保存原始图像
            original = image.copy()
            processed = image.copy()
            
            # 预处理步骤
            if self.preprocessing_config.get("enabled", True):
                # 1. 畸变校正
                if self._should_apply("distortion_correction"):
                    processed = self._undistort(processed)
                
                # 2. 透视校正
                if self._should_apply("perspective_correction"):
                    processed = self._perspective_transform(processed)
                
                # 3. 去噪
                if self._should_apply("denoise"):
                    processed = self._denoise(processed)
                
                # 4. 直方图均衡
                if self._should_apply("histogram_equalization"):
                    processed = self._equalize(processed)
                
                # 5. 锐化
                if self._should_apply("sharpening"):
                    processed = self._sharpen(processed)
                
                # 6. 对比度调整
                if self._should_apply("contrast_adjustment"):
                    processed = self._adjust_contrast(processed)
            
            # ROI提取
            roi_images = self._extract_rois(processed)
            
            # 创建可视化图像
            visualization = None
            if self.visualization_config.get("enabled", True):
                visualization = self._create_visualization(
                    processed, 
                    roi_images,
                    metadata
                )
            
            # 计算处理时间
            processing_time_ms = (time.time() - start_time) * 1000
            
            # 更新统计
            self._update_stats(processing_time_ms)
            
            return ProcessingResult(
                original=original,
                processed=processed,
                roi_images=roi_images,
                visualization=visualization,
                processing_time_ms=processing_time_ms,
                metadata=metadata or {}
            )
            
        except Exception as e:
            logger.error(f"Image processing failed: {e}")
            self.stats["errors"] += 1
            raise
    
    def _should_apply(self, process_name: str) -> bool:
        """检查是否应用某个处理步骤"""
        return self.preprocessing_config.get(process_name, {}).get("enabled", False)
    
    def _undistort(self, image: np.ndarray) -> np.ndarray:
        """畸变校正"""
        if self.camera_matrix is not None and self.distortion_coeffs is not None:
            h, w = image.shape[:2]
            new_camera_matrix, roi = cv2.getOptimalNewCameraMatrix(
                self.camera_matrix, self.distortion_coeffs, (w, h), 1, (w, h)
            )
            
            # 畸变校正
            undistorted = cv2.undistort(
                image, self.camera_matrix, self.distortion_coeffs, 
                None, new_camera_matrix
            )
            
            # 裁剪有效区域
            x, y, w, h = roi
            undistorted = undistorted[y:y+h, x:x+w]
            
            return undistorted
        return image
    
    def _perspective_transform(self, image: np.ndarray) -> np.ndarray:
        """透视校正"""
        if self.perspective_matrix is not None:
            h, w = image.shape[:2]
            transformed = cv2.warpPerspective(image, self.perspective_matrix, (w, h))
            return transformed
        return image
    
    def _denoise(self, image: np.ndarray) -> np.ndarray:
        """去噪处理"""
        config = self.preprocessing_config.get("denoise", {})
        method = config.get("method", "gaussian")
        
        if method == ProcessingMethod.DENOISE_GAUSSIAN.value:
            kernel_size = config.get("kernel_size", 5)
            sigma = config.get("sigma", 1.0)
            return cv2.GaussianBlur(image, (kernel_size, kernel_size), sigma)
            
        elif method == ProcessingMethod.DENOISE_BILATERAL.value:
            d = config.get("d", 9)
            sigma_color = config.get("sigma_color", 75)
            sigma_space = config.get("sigma_space", 75)
            return cv2.bilateralFilter(image, d, sigma_color, sigma_space)
            
        elif method == ProcessingMethod.DENOISE_NLM.value:
            h = config.get("h", 10)
            template_window_size = config.get("template_window_size", 7)
            search_window_size = config.get("search_window_size", 21)
            
            if len(image.shape) == 2:
                return cv2.fastNlMeansDenoising(
                    image, None, h, template_window_size, search_window_size
                )
            else:
                return cv2.fastNlMeansDenoisingColored(
                    image, None, h, h, template_window_size, search_window_size
                )
        
        return image
    
    def _equalize(self, image: np.ndarray) -> np.ndarray:
        """直方图均衡"""
        config = self.preprocessing_config.get("histogram_equalization", {})
        method = config.get("method", "adaptive")
        
        # 转换为灰度图（如果是彩色）
        if len(image.shape) == 3:
            # 对每个通道分别处理
            channels = cv2.split(image)
            eq_channels = []
            for channel in channels:
                eq_channels.append(self._equalize_channel(channel, method, config))
            return cv2.merge(eq_channels)
        else:
            return self._equalize_channel(image, method, config)
    
    def _equalize_channel(self, channel: np.ndarray, method: str, config: Dict) -> np.ndarray:
        """均衡单通道"""
        if method == ProcessingMethod.EQUALIZE_NORMAL.value:
            return cv2.equalizeHist(channel)
            
        elif method == ProcessingMethod.EQUALIZE_ADAPTIVE.value or \
             method == ProcessingMethod.EQUALIZE_CLAHE.value:
            clip_limit = config.get("clip_limit", 2.0)
            tile_size = config.get("tile_size", 8)
            clahe = cv2.createCLAHE(
                clipLimit=clip_limit,
                tileGridSize=(tile_size, tile_size)
            )
            return clahe.apply(channel)
        
        return channel
    
    def _sharpen(self, image: np.ndarray) -> np.ndarray:
        """锐化处理"""
        config = self.preprocessing_config.get("sharpening", {})
        strength = config.get("strength", 1.0)
        
        # 使用拉普拉斯算子
        kernel = np.array([
            [0, -1, 0],
            [-1, 5, -1],
            [0, -1, 0]
        ]) * strength
        
        sharpened = cv2.filter2D(image, -1, kernel)
        return np.clip(sharpened, 0, 255).astype(np.uint8)
    
    def _adjust_contrast(self, image: np.ndarray) -> np.ndarray:
        """对比度调整"""
        config = self.preprocessing_config.get("contrast_adjustment", {})
        alpha = config.get("alpha", 1.0)  # 对比度
        beta = config.get("beta", 0)      # 亮度
        
        adjusted = cv2.convertScaleAbs(image, alpha=alpha, beta=beta)
        return adjusted
    
    def _extract_rois(self, image: np.ndarray) -> Dict[str, np.ndarray]:
        """提取ROI区域"""
        roi_images = {}
        
        for roi in self.rois:
            if not roi.enabled:
                continue
            
            try:
                # 提取ROI
                x, y = roi.x, roi.y
                w, h = roi.width, roi.height
                
                # 确保ROI在图像范围内
                img_h, img_w = image.shape[:2]
                x = max(0, min(x, img_w - 1))
                y = max(0, min(y, img_h - 1))
                w = min(w, img_w - x)
                h = min(h, img_h - y)
                
                roi_image = image[y:y+h, x:x+w]
                
                # 旋转（如果需要）
                if roi.rotation != 0:
                    center = (w // 2, h // 2)
                    matrix = cv2.getRotationMatrix2D(center, roi.rotation, 1.0)
                    roi_image = cv2.warpAffine(roi_image, matrix, (w, h))
                
                roi_images[roi.name] = roi_image
                
            except Exception as e:
                logger.error(f"Failed to extract ROI {roi.name}: {e}")
        
        return roi_images
    
    def _create_visualization(self, 
                            image: np.ndarray,
                            roi_images: Dict[str, np.ndarray],
                            metadata: Optional[Dict] = None) -> np.ndarray:
        """创建可视化图像"""
        # 转换为彩色（如果是灰度图）
        if len(image.shape) == 2:
            vis_image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        else:
            vis_image = image.copy()
        
        # 绘制ROI框
        if self.visualization_config.get("overlay_roi", True):
            for roi in self.rois:
                if roi.enabled:
                    color = (0, 255, 0)  # 绿色
                    thickness = 2
                    cv2.rectangle(
                        vis_image,
                        (roi.x, roi.y),
                        (roi.x + roi.width, roi.y + roi.height),
                        color,
                        thickness
                    )
                    
                    # 添加ROI名称
                    cv2.putText(
                        vis_image,
                        roi.name,
                        (roi.x, roi.y - 5),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        color,
                        1
                    )
        
        # 添加结果信息
        if self.visualization_config.get("overlay_results", True) and metadata:
            result = metadata.get("result")
            if result:
                # 根据结果选择颜色
                colors = self.visualization_config.get("result_colors", {})
                if result == "pass":
                    color = tuple(colors.get("pass", [0, 255, 0]))
                    text = "PASS"
                elif result == "fail":
                    color = tuple(colors.get("fail", [255, 0, 0]))
                    text = "FAIL"
                else:
                    color = tuple(colors.get("uncertain", [255, 255, 0]))
                    text = "UNCERTAIN"
                
                # 绘制结果
                score = metadata.get("score", 0)
                text = f"{text} ({score:.2f})"
                cv2.putText(
                    vis_image,
                    text,
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    color,
                    2
                )
        
        # 添加时间戳
        if self.visualization_config.get("overlay_timestamp", True):
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            cv2.putText(
                vis_image,
                timestamp,
                (10, vis_image.shape[0] - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1
            )
        
        # 添加其他信息
        if metadata:
            # 处理时间
            proc_time = metadata.get("processing_time_ms", 0)
            if proc_time > 0:
                text = f"Proc: {proc_time:.1f}ms"
                cv2.putText(
                    vis_image,
                    text,
                    (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1
                )
            
            # 周期时间
            cycle_time = metadata.get("cycle_time_ms", 0)
            if cycle_time > 0:
                text = f"Cycle: {cycle_time:.1f}ms"
                cv2.putText(
                    vis_image,
                    text,
                    (10, 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1
                )
        
        return vis_image
    
    def _update_stats(self, processing_time_ms: float):
        """更新统计信息"""
        self.stats["total_processed"] += 1
        
        # 计算移动平均
        alpha = 0.1
        self.stats["avg_processing_time_ms"] = \
            alpha * processing_time_ms + \
            (1 - alpha) * self.stats["avg_processing_time_ms"]
    
    def _load_calibration(self, filename: str):
        """加载相机标定文件"""
        try:
            with open(filename, 'r') as f:
                calib_data = json.load(f)
                
            self.camera_matrix = np.array(calib_data["camera_matrix"])
            self.distortion_coeffs = np.array(calib_data["distortion_coeffs"])
            
            logger.info(f"Loaded calibration from {filename}")
            
        except Exception as e:
            logger.error(f"Failed to load calibration: {e}")
    
    def save_calibration(self, filename: str):
        """保存相机标定参数"""
        if self.camera_matrix is not None and self.distortion_coeffs is not None:
            calib_data = {
                "camera_matrix": self.camera_matrix.tolist(),
                "distortion_coeffs": self.distortion_coeffs.tolist()
            }
            
            with open(filename, 'w') as f:
                json.dump(calib_data, f, indent=2)
            
            logger.info(f"Saved calibration to {filename}")
    
    def calibrate_camera(self, calibration_images: List[np.ndarray],
                        pattern_size: Tuple[int, int] = (9, 6),
                        square_size: float = 1.0) -> bool:
        """相机标定"""
        try:
            # 准备标定板角点
            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
            
            # 准备对象点
            objp = np.zeros((pattern_size[0] * pattern_size[1], 3), np.float32)
            objp[:, :2] = np.mgrid[0:pattern_size[0], 0:pattern_size[1]].T.reshape(-1, 2)
            objp *= square_size
            
            objpoints = []  # 3D点
            imgpoints = []  # 2D点
            
            for img in calibration_images:
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
                
                # 查找棋盘格角点
                ret, corners = cv2.findChessboardCorners(gray, pattern_size, None)
                
                if ret:
                    objpoints.append(objp)
                    
                    # 亚像素精确化
                    corners2 = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)
                    imgpoints.append(corners2)
            
            if len(objpoints) > 0:
                # 相机标定
                ret, mtx, dist, rvecs, tvecs = cv2.calibrateCamera(
                    objpoints, imgpoints, gray.shape[::-1], None, None
                )
                
                if ret:
                    self.camera_matrix = mtx
                    self.distortion_coeffs = dist
                    logger.info("Camera calibration successful")
                    return True
            
            logger.warning("Insufficient calibration points")
            return False
            
        except Exception as e:
            logger.error(f"Camera calibration failed: {e}")
            return False
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取处理统计"""
        return self.stats.copy()
    
    def reset_statistics(self):
        """重置统计"""
        self.stats = {
            "total_processed": 0,
            "avg_processing_time_ms": 0,
            "errors": 0
        }
    
    def update_roi(self, name: str, **kwargs):
        """更新ROI配置"""
        for roi in self.rois:
            if roi.name == name:
                for key, value in kwargs.items():
                    if hasattr(roi, key):
                        setattr(roi, key, value)
                logger.info(f"Updated ROI {name}: {kwargs}")
                return True
        return False
    
    def add_roi(self, roi: ROIConfig):
        """添加ROI"""
        self.rois.append(roi)
        logger.info(f"Added ROI: {roi.name}")
    
    def remove_roi(self, name: str):
        """移除ROI"""
        self.rois = [roi for roi in self.rois if roi.name != name]
        logger.info(f"Removed ROI: {name}")