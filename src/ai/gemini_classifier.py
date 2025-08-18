"""
Gemini分类器
基于Google Gemini模型的图像分类实现
"""

import asyncio
import time
import base64
import hashlib
import re
import os
from io import BytesIO
from typing import Optional, Dict, Any
import numpy as np
import cv2
from PIL import Image
from loguru import logger

from .classification_result import (
    ClassificationResult, ClassificationConfig, ClassificationStatus, 
    ConfidenceLevel, ClassificationStats
)

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    logger.warning("google-generativeai not available, Gemini classifier disabled")


class GeminiClassifier:
    """Gemini分类器"""
    
    def __init__(self, config: ClassificationConfig):
        self.config = config
        self.model = None
        self.stats = ClassificationStats()
        self._last_status: Optional[ClassificationStatus] = None
        self._initialization_time = time.time()
        
        if not GENAI_AVAILABLE:
            raise ImportError("google-generativeai is required for Gemini classifier")
        
        # 初始化Gemini API
        self._initialize_gemini()
    
    def _initialize_gemini(self) -> None:
        """初始化Gemini API"""
        try:
            # 获取API密钥
            api_key = os.getenv(self.config.api_key_env)
            if not api_key:
                raise ValueError(f"API key not found in environment variable: {self.config.api_key_env}")
            
            # 配置API
            genai.configure(api_key=api_key)
            
            # 创建模型实例
            self.model = genai.GenerativeModel(self.config.model_name)
            
            logger.info(f"Gemini classifier initialized with model: {self.config.model_name}")
            
        except Exception as e:
            logger.error(f"Failed to initialize Gemini classifier: {e}")
            raise
    
    async def classify_image(self, image: np.ndarray) -> ClassificationResult:
        """
        对图像进行分类
        
        Args:
            image: 输入图像 (numpy array)
            
        Returns:
            ClassificationResult: 分类结果
        """
        start_time = time.time()
        total_start_time = start_time
        retry_count = 0
        
        try:
            # 预处理图像
            processed_image = self._preprocess_image(image)
            
            # 编码图像
            image_data = self._encode_image(processed_image)
            if not image_data:
                return ClassificationResult.create_error("Failed to encode image")
            
            # 计算图像哈希
            image_hash = self._calculate_image_hash(processed_image)
            
            # 执行分类（带重试）
            result = None
            for attempt in range(self.config.retry_attempts + 1):
                try:
                    result = await self._classify_with_gemini(image_data)
                    break
                except Exception as e:
                    retry_count = attempt
                    if attempt < self.config.retry_attempts:
                        logger.warning(f"Classification attempt {attempt + 1} failed: {e}, retrying...")
                        await asyncio.sleep(self.config.retry_delay_ms / 1000.0)
                    else:
                        logger.error(f"All classification attempts failed: {e}")
                        result = ClassificationResult.create_error(f"Classification failed after {self.config.retry_attempts + 1} attempts: {str(e)}")
            
            if not result:
                result = ClassificationResult.create_error("No classification result obtained")
            
            # 设置额外信息
            processing_time = (time.time() - start_time) * 1000
            total_processing_time = (time.time() - total_start_time) * 1000
            
            result.processing_time_ms = processing_time
            result.total_processing_time_ms = total_processing_time
            result.retry_count = retry_count
            result.image_size = processed_image.shape[:2]
            result.image_hash = image_hash
            result.model_version = self.config.model_name
            
            # 应用滞回逻辑
            if self.config.hysteresis_enabled and not result.is_error():
                result = self._apply_hysteresis(result)
            
            # 更新统计信息
            self.stats.update(result)
            
            # 更新上次状态
            if not result.is_error():
                self._last_status = result.status
            
            return result
            
        except Exception as e:
            processing_time = (time.time() - start_time) * 1000
            error_result = ClassificationResult.create_error(str(e), processing_time)
            error_result.retry_count = retry_count
            self.stats.update(error_result)
            return error_result
    
    async def _classify_with_gemini(self, image_data: str) -> ClassificationResult:
        """使用Gemini进行分类"""
        start_time = time.time()
        
        try:
            # 准备提示词
            prompt = self.config.user_prompt_template
            
            # 创建图像部分
            image_part = {
                "mime_type": "image/jpeg",
                "data": image_data
            }
            
            # 生成内容
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    self.model.generate_content,
                    [prompt, image_part]
                ),
                timeout=self.config.timeout_ms / 1000.0
            )
            
            processing_time = (time.time() - start_time) * 1000
            
            # 解析响应
            return self._parse_gemini_response(response.text, processing_time)
            
        except asyncio.TimeoutError:
            processing_time = (time.time() - start_time) * 1000
            return ClassificationResult.create_timeout(int(processing_time))
        except Exception as e:
            processing_time = (time.time() - start_time) * 1000
            return ClassificationResult.create_error(f"Gemini API error: {str(e)}", processing_time)
    
    def _parse_gemini_response(self, response_text: str, processing_time_ms: float) -> ClassificationResult:
        """解析Gemini响应"""
        try:
            # 清理响应文本
            clean_text = response_text.strip().upper()
            
            # 提取状态和置信度
            status = None
            confidence = 0.0
            
            # 查找PASS或FAIL
            if "PASS" in clean_text and "FAIL" not in clean_text:
                status = ClassificationStatus.PASS
            elif "FAIL" in clean_text and "PASS" not in clean_text:
                status = ClassificationStatus.FAIL
            else:
                # 如果同时包含或都不包含，尝试更精确的匹配
                pass_match = re.search(r'\bPASS\b', clean_text)
                fail_match = re.search(r'\bFAIL\b', clean_text)
                
                if pass_match and not fail_match:
                    status = ClassificationStatus.PASS
                elif fail_match and not pass_match:
                    status = ClassificationStatus.FAIL
                else:
                    status = ClassificationStatus.UNCERTAIN
            
            # 提取置信度分数
            confidence_patterns = [
                r'confidence[:\s]+(\d+(?:\.\d+)?)',
                r'score[:\s]+(\d+(?:\.\d+)?)',
                r'(\d+(?:\.\d+)?)%',
                r'(\d+(?:\.\d+)?)/100',
                r'(\d\.\d+)',
                r'(\d+)%'
            ]
            
            for pattern in confidence_patterns:
                match = re.search(pattern, clean_text.lower())
                if match:
                    try:
                        conf_value = float(match.group(1))
                        if conf_value > 1.0:  # 假设是百分比
                            confidence = conf_value / 100.0
                        else:
                            confidence = conf_value
                        break
                    except ValueError:
                        continue
            
            # 如果没有找到置信度，根据状态设置默认值
            if confidence == 0.0:
                if status == ClassificationStatus.PASS:
                    confidence = 0.8  # 默认高置信度
                elif status == ClassificationStatus.FAIL:
                    confidence = 0.8  # 默认高置信度
                else:
                    confidence = 0.3  # 不确定状态的低置信度
            
            # 根据阈值调整状态
            if status != ClassificationStatus.UNCERTAIN:
                if confidence >= self.config.pass_threshold:
                    if status == ClassificationStatus.FAIL:
                        status = ClassificationStatus.PASS  # 高置信度覆盖
                elif confidence <= self.config.fail_threshold:
                    if status == ClassificationStatus.PASS:
                        status = ClassificationStatus.FAIL  # 高置信度覆盖
                elif confidence < self.config.low_confidence_threshold:
                    status = ClassificationStatus.UNCERTAIN
            
            # 确定置信度等级
            if confidence >= 0.8:
                confidence_level = ConfidenceLevel.HIGH
            elif confidence >= 0.5:
                confidence_level = ConfidenceLevel.MEDIUM
            else:
                confidence_level = ConfidenceLevel.LOW
            
            return ClassificationResult(
                status=status,
                confidence=confidence,
                confidence_level=confidence_level,
                timestamp=time.time(),
                processing_time_ms=processing_time_ms,
                raw_response=response_text
            )
            
        except Exception as e:
            logger.error(f"Failed to parse Gemini response: {e}")
            return ClassificationResult.create_error(f"Response parsing error: {str(e)}", processing_time_ms)
    
    def _apply_hysteresis(self, result: ClassificationResult) -> ClassificationResult:
        """应用滞回逻辑"""
        if not self._last_status or result.is_error():
            return result
        
        original_status = result.status
        
        # 检查是否需要应用滞回
        if (self._last_status == ClassificationStatus.PASS and 
            result.status == ClassificationStatus.FAIL):
            # PASS -> FAIL 转换，检查是否超过阈值
            if result.confidence < self.config.pass_to_fail_threshold:
                result.status = ClassificationStatus.PASS
                result.hysteresis_applied = True
                
        elif (self._last_status == ClassificationStatus.FAIL and 
              result.status == ClassificationStatus.PASS):
            # FAIL -> PASS 转换，检查是否超过阈值
            if result.confidence < self.config.fail_to_pass_threshold:
                result.status = ClassificationStatus.FAIL
                result.hysteresis_applied = True
        
        result.previous_status = self._last_status
        
        if result.hysteresis_applied:
            logger.debug(f"Hysteresis applied: {original_status.value} -> {result.status.value}")
        
        return result
    
    def _preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """预处理图像"""
        try:
            processed_image = image.copy()
            
            if not self.config.image_preprocessing:
                return processed_image
            
            # 调整图像大小
            if max(processed_image.shape[:2]) > self.config.max_image_size:
                h, w = processed_image.shape[:2]
                if h > w:
                    new_h = self.config.max_image_size
                    new_w = int(w * new_h / h)
                else:
                    new_w = self.config.max_image_size
                    new_h = int(h * new_w / w)
                
                processed_image = cv2.resize(processed_image, (new_w, new_h), interpolation=cv2.INTER_AREA)
            
            # 亮度归一化
            if self.config.normalize_brightness:
                if len(processed_image.shape) == 3:
                    # 彩色图像
                    yuv = cv2.cvtColor(processed_image, cv2.COLOR_BGR2YUV)
                    yuv[:, :, 0] = cv2.equalizeHist(yuv[:, :, 0])
                    processed_image = cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR)
                else:
                    # 灰度图像
                    processed_image = cv2.equalizeHist(processed_image)
            
            # 对比度增强
            if self.config.enhance_contrast:
                if len(processed_image.shape) == 3:
                    # 彩色图像
                    lab = cv2.cvtColor(processed_image, cv2.COLOR_BGR2LAB)
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    lab[:, :, 0] = clahe.apply(lab[:, :, 0])
                    processed_image = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
                else:
                    # 灰度图像
                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    processed_image = clahe.apply(processed_image)
            
            return processed_image
            
        except Exception as e:
            logger.error(f"Image preprocessing failed: {e}")
            return image
    
    def _encode_image(self, image: np.ndarray) -> Optional[str]:
        """编码图像为base64字符串"""
        try:
            # 转换为PIL图像
            if len(image.shape) == 3:
                # BGR -> RGB
                rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                pil_image = Image.fromarray(rgb_image)
            else:
                pil_image = Image.fromarray(image)
            
            # 保存为JPEG格式
            buffer = BytesIO()
            pil_image.save(buffer, format='JPEG', quality=self.config.compression_quality)
            
            # 编码为base64
            image_bytes = buffer.getvalue()
            encoded_image = base64.b64encode(image_bytes).decode('utf-8')
            
            return encoded_image
            
        except Exception as e:
            logger.error(f"Image encoding failed: {e}")
            return None
    
    def _calculate_image_hash(self, image: np.ndarray) -> str:
        """计算图像哈希值"""
        try:
            # 使用图像内容计算MD5哈希
            image_bytes = image.tobytes()
            hash_obj = hashlib.md5(image_bytes)
            return hash_obj.hexdigest()
            
        except Exception as e:
            logger.error(f"Image hash calculation failed: {e}")
            return "unknown"
    
    def update_config(self, new_config: ClassificationConfig) -> None:
        """更新配置"""
        self.config = new_config
        logger.info("Gemini classifier configuration updated")
    
    def get_stats(self) -> ClassificationStats:
        """获取统计信息"""
        return self.stats
    
    def reset_stats(self) -> None:
        """重置统计信息"""
        self.stats.reset()
        logger.info("Gemini classifier statistics reset")
    
    def get_uptime_seconds(self) -> float:
        """获取运行时间"""
        return time.time() - self._initialization_time
    
    def health_check(self) -> Dict[str, Any]:
        """健康检查"""
        try:
            health_info = {
                "model_name": self.config.model_name,
                "uptime_seconds": self.get_uptime_seconds(),
                "total_classifications": self.stats.total_classifications,
                "error_rate": self.stats.get_error_rate(),
                "average_processing_time_ms": self.stats.average_processing_time_ms,
                "high_confidence_rate": self.stats.get_high_confidence_rate(),
                "api_available": self.model is not None,
                "last_status": self._last_status.value if self._last_status else None
            }
            
            return health_info
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {"error": str(e)}