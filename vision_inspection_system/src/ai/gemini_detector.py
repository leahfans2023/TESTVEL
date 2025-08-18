"""
Gemini AI 检测模块
使用 Google Gemini Pro Vision 进行有/无缺陷分类
"""

import os
import base64
import time
import hashlib
import logging
import threading
from typing import Optional, Dict, Any, Tuple, List
from dataclasses import dataclass
from enum import Enum
import numpy as np
import cv2
import requests
import json
from collections import OrderedDict
import google.generativeai as genai

logger = logging.getLogger(__name__)

class DetectionResult(Enum):
    """检测结果枚举"""
    PASS = "pass"
    FAIL = "fail"
    UNCERTAIN = "uncertain"
    ERROR = "error"

@dataclass
class AIResult:
    """AI检测结果"""
    result: DetectionResult
    confidence: float
    raw_response: str
    processing_time_ms: float
    cached: bool = False
    error_message: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

class HysteresisFilter:
    """滞回滤波器"""
    
    def __init__(self, high_threshold: float, low_threshold: float):
        self.high_threshold = high_threshold
        self.low_threshold = low_threshold
        self.current_state = DetectionResult.UNCERTAIN
        self.history: List[Tuple[float, DetectionResult]] = []
        self.max_history = 10
    
    def update(self, score: float, raw_result: DetectionResult) -> DetectionResult:
        """更新滤波器"""
        # 添加到历史
        self.history.append((score, raw_result))
        if len(self.history) > self.max_history:
            self.history.pop(0)
        
        # 滞回逻辑
        if self.current_state == DetectionResult.PASS:
            # 当前是PASS，需要低于低阈值才切换到FAIL
            if score < self.low_threshold:
                self.current_state = DetectionResult.FAIL
            elif score < self.high_threshold:
                self.current_state = DetectionResult.UNCERTAIN
        elif self.current_state == DetectionResult.FAIL:
            # 当前是FAIL，需要高于高阈值才切换到PASS
            if score > self.high_threshold:
                self.current_state = DetectionResult.PASS
            elif score > self.low_threshold:
                self.current_state = DetectionResult.UNCERTAIN
        else:
            # 当前是UNCERTAIN，根据阈值决定
            if score > self.high_threshold:
                self.current_state = DetectionResult.PASS
            elif score < self.low_threshold:
                self.current_state = DetectionResult.FAIL
        
        return self.current_state

class ResultCache:
    """结果缓存"""
    
    def __init__(self, max_size: int = 100, ttl_ms: int = 5000):
        self.max_size = max_size
        self.ttl_ms = ttl_ms
        self.cache = OrderedDict()
        self.lock = threading.Lock()
    
    def _get_hash(self, image: np.ndarray) -> str:
        """计算图像哈希"""
        # 简化图像用于哈希计算
        small = cv2.resize(image, (32, 32))
        return hashlib.md5(small.tobytes()).hexdigest()
    
    def get(self, image: np.ndarray) -> Optional[AIResult]:
        """从缓存获取结果"""
        with self.lock:
            img_hash = self._get_hash(image)
            
            if img_hash in self.cache:
                result, timestamp = self.cache[img_hash]
                
                # 检查是否过期
                if (time.time() - timestamp) * 1000 < self.ttl_ms:
                    # 移到最后（LRU）
                    self.cache.move_to_end(img_hash)
                    return result
                else:
                    # 过期，删除
                    del self.cache[img_hash]
            
            return None
    
    def put(self, image: np.ndarray, result: AIResult):
        """添加到缓存"""
        with self.lock:
            img_hash = self._get_hash(image)
            
            # 检查容量
            if len(self.cache) >= self.max_size:
                # 删除最旧的
                self.cache.popitem(last=False)
            
            self.cache[img_hash] = (result, time.time())

class GeminiDetector:
    """Gemini AI 检测器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.api_key = self._get_api_key()
        self.model = None
        self.initialized = False
        
        # 分类配置
        self.classification_config = config.get("classification", {})
        self.prompt_template = self.classification_config.get("prompt_template")
        self.threshold = self.classification_config.get("threshold", 0.65)
        self.low_threshold = self.classification_config.get("low_confidence_threshold", 0.55)
        
        # 请求配置
        self.request_config = config.get("request", {})
        self.timeout_ms = self.request_config.get("timeout_ms", 300)
        self.retry_count = self.request_config.get("retry_count", 1)
        self.retry_delay_ms = self.request_config.get("retry_delay_ms", 100)
        self.max_image_size_kb = self.request_config.get("max_image_size_kb", 4096)
        
        # 滞回滤波器
        hysteresis = self.classification_config.get("hysteresis", {})
        if hysteresis.get("enabled", False):
            self.hysteresis_filter = HysteresisFilter(
                hysteresis.get("high", 0.70),
                hysteresis.get("low", 0.60)
            )
        else:
            self.hysteresis_filter = None
        
        # 结果缓存
        cache_config = config.get("cache", {})
        if cache_config.get("enabled", True):
            self.cache = ResultCache(
                max_size=cache_config.get("max_entries", 100),
                ttl_ms=cache_config.get("ttl_ms", 5000)
            )
        else:
            self.cache = None
        
        # 统计
        self.stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "cache_hits": 0,
            "avg_processing_time_ms": 0,
            "pass_count": 0,
            "fail_count": 0,
            "uncertain_count": 0
        }
        
        # 初始化模型
        self._init_model()
    
    def _get_api_key(self) -> str:
        """获取API密钥"""
        # 优先从环境变量获取
        api_key = os.getenv("GEMINI_API_KEY")
        if api_key:
            return api_key
        
        # 从配置获取
        api_key = self.config.get("api_key", "")
        if api_key.startswith("${") and api_key.endswith("}"):
            # 环境变量引用
            env_var = api_key[2:-1]
            api_key = os.getenv(env_var, "")
        
        return api_key
    
    def _init_model(self):
        """初始化Gemini模型"""
        try:
            if not self.api_key:
                logger.error("Gemini API key not configured")
                return
            
            # 配置Gemini
            genai.configure(api_key=self.api_key)
            
            # 创建模型
            generation_config = {
                "temperature": 0.1,  # 低温度以获得更一致的结果
                "top_p": 0.95,
                "top_k": 40,
                "max_output_tokens": 256,
            }
            
            safety_settings = [
                {
                    "category": "HARM_CATEGORY_HARASSMENT",
                    "threshold": "BLOCK_NONE"
                },
                {
                    "category": "HARM_CATEGORY_HATE_SPEECH",
                    "threshold": "BLOCK_NONE"
                },
                {
                    "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                    "threshold": "BLOCK_NONE"
                },
                {
                    "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                    "threshold": "BLOCK_NONE"
                }
            ]
            
            self.model = genai.GenerativeModel(
                model_name="gemini-pro-vision",
                generation_config=generation_config,
                safety_settings=safety_settings
            )
            
            self.initialized = True
            logger.info("Gemini model initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Gemini model: {e}")
            self.initialized = False
    
    def detect(self, image: np.ndarray, metadata: Optional[Dict] = None) -> AIResult:
        """执行检测"""
        start_time = time.time()
        
        try:
            # 更新统计
            self.stats["total_requests"] += 1
            
            # 检查缓存
            if self.cache:
                cached_result = self.cache.get(image)
                if cached_result:
                    self.stats["cache_hits"] += 1
                    cached_result.cached = True
                    logger.debug("Using cached result")
                    return cached_result
            
            # 预处理图像
            processed_image = self._preprocess_image(image)
            
            # 调用AI模型
            result = self._call_gemini_with_retry(processed_image, metadata)
            
            # 添加到缓存
            if self.cache and result.result != DetectionResult.ERROR:
                self.cache.put(image, result)
            
            # 更新统计
            if result.result != DetectionResult.ERROR:
                self.stats["successful_requests"] += 1
                self._update_stats(result)
            else:
                self.stats["failed_requests"] += 1
            
            return result
            
        except Exception as e:
            logger.error(f"Detection failed: {e}")
            self.stats["failed_requests"] += 1
            
            processing_time_ms = (time.time() - start_time) * 1000
            return AIResult(
                result=DetectionResult.ERROR,
                confidence=0.0,
                raw_response="",
                processing_time_ms=processing_time_ms,
                error_message=str(e)
            )
    
    def _preprocess_image(self, image: np.ndarray) -> bytes:
        """预处理图像用于API调用"""
        # 确保是RGB格式
        if len(image.shape) == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
        elif image.shape[2] == 4:
            image = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
        elif image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # 压缩图像以满足大小限制
        quality = 95
        while True:
            _, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, quality])
            size_kb = len(buffer) / 1024
            
            if size_kb <= self.max_image_size_kb or quality <= 30:
                break
            
            quality -= 5
        
        return buffer.tobytes()
    
    def _call_gemini_with_retry(self, image_data: bytes, metadata: Optional[Dict]) -> AIResult:
        """调用Gemini API（带重试）"""
        last_error = None
        
        for attempt in range(self.retry_count + 1):
            try:
                if attempt > 0:
                    time.sleep(self.retry_delay_ms / 1000.0)
                    logger.info(f"Retry attempt {attempt}/{self.retry_count}")
                
                result = self._call_gemini(image_data, metadata)
                if result.result != DetectionResult.ERROR:
                    return result
                
                last_error = result.error_message
                
            except Exception as e:
                last_error = str(e)
                logger.error(f"API call failed: {e}")
        
        # 所有重试都失败
        return AIResult(
            result=DetectionResult.ERROR,
            confidence=0.0,
            raw_response="",
            processing_time_ms=0,
            error_message=last_error
        )
    
    def _call_gemini(self, image_data: bytes, metadata: Optional[Dict]) -> AIResult:
        """调用Gemini API"""
        start_time = time.time()
        
        try:
            if not self.initialized or not self.model:
                raise Exception("Model not initialized")
            
            # 准备图像
            from PIL import Image
            import io
            image = Image.open(io.BytesIO(image_data))
            
            # 构建提示
            prompt = self._build_prompt(metadata)
            
            # 生成内容
            response = self.model.generate_content(
                [prompt, image],
                request_options={"timeout": self.timeout_ms / 1000.0}
            )
            
            # 解析响应
            result = self._parse_response(response.text)
            
            # 应用滞回滤波
            if self.hysteresis_filter:
                filtered_result = self.hysteresis_filter.update(
                    result.confidence,
                    result.result
                )
                result.result = filtered_result
            
            processing_time_ms = (time.time() - start_time) * 1000
            result.processing_time_ms = processing_time_ms
            
            return result
            
        except Exception as e:
            processing_time_ms = (time.time() - start_time) * 1000
            return AIResult(
                result=DetectionResult.ERROR,
                confidence=0.0,
                raw_response="",
                processing_time_ms=processing_time_ms,
                error_message=str(e)
            )
    
    def _build_prompt(self, metadata: Optional[Dict]) -> str:
        """构建提示词"""
        base_prompt = self.prompt_template
        
        # 添加上下文信息
        if metadata:
            context_parts = []
            
            # 添加产品信息
            if "product_type" in metadata:
                context_parts.append(f"Product type: {metadata['product_type']}")
            
            # 添加检测要求
            if "inspection_criteria" in metadata:
                context_parts.append(f"Inspection criteria: {metadata['inspection_criteria']}")
            
            # 添加历史信息
            if "previous_result" in metadata:
                context_parts.append(f"Previous result: {metadata['previous_result']}")
            
            if context_parts:
                context = "\n".join(context_parts)
                base_prompt = f"{base_prompt}\n\nContext:\n{context}"
        
        # 添加输出格式要求
        base_prompt += "\n\nRespond in JSON format: {\"result\": \"pass\" or \"fail\", \"confidence\": 0.0-1.0, \"reason\": \"brief explanation\"}"
        
        return base_prompt
    
    def _parse_response(self, response_text: str) -> AIResult:
        """解析AI响应"""
        try:
            # 尝试解析JSON响应
            # 清理响应文本
            response_text = response_text.strip()
            
            # 查找JSON部分
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_str = response_text[json_start:json_end]
                response_data = json.loads(json_str)
            else:
                # 尝试简单文本解析
                response_data = self._parse_text_response(response_text)
            
            # 提取结果
            result_str = response_data.get("result", "").lower()
            confidence = float(response_data.get("confidence", 0.5))
            reason = response_data.get("reason", "")
            
            # 确定检测结果
            if result_str == "pass":
                if confidence >= self.threshold:
                    result = DetectionResult.PASS
                elif confidence >= self.low_threshold:
                    result = DetectionResult.UNCERTAIN
                else:
                    result = DetectionResult.FAIL
            elif result_str == "fail":
                if confidence >= self.threshold:
                    result = DetectionResult.FAIL
                elif confidence >= self.low_threshold:
                    result = DetectionResult.UNCERTAIN
                else:
                    result = DetectionResult.PASS
            else:
                result = DetectionResult.UNCERTAIN
            
            return AIResult(
                result=result,
                confidence=confidence,
                raw_response=response_text,
                processing_time_ms=0,
                details={"reason": reason}
            )
            
        except Exception as e:
            logger.error(f"Failed to parse response: {e}")
            logger.debug(f"Raw response: {response_text}")
            
            # 尝试基础解析
            if "pass" in response_text.lower():
                return AIResult(
                    result=DetectionResult.PASS,
                    confidence=self.threshold,
                    raw_response=response_text,
                    processing_time_ms=0
                )
            elif "fail" in response_text.lower():
                return AIResult(
                    result=DetectionResult.FAIL,
                    confidence=self.threshold,
                    raw_response=response_text,
                    processing_time_ms=0
                )
            else:
                return AIResult(
                    result=DetectionResult.UNCERTAIN,
                    confidence=0.5,
                    raw_response=response_text,
                    processing_time_ms=0
                )
    
    def _parse_text_response(self, text: str) -> Dict[str, Any]:
        """解析纯文本响应"""
        result = {"result": "uncertain", "confidence": 0.5, "reason": text}
        
        text_lower = text.lower()
        
        # 查找pass/fail
        if "pass" in text_lower:
            result["result"] = "pass"
        elif "fail" in text_lower:
            result["result"] = "fail"
        
        # 尝试提取置信度
        import re
        confidence_match = re.search(r'(\d+(?:\.\d+)?)\s*%', text)
        if confidence_match:
            result["confidence"] = float(confidence_match.group(1)) / 100.0
        else:
            confidence_match = re.search(r'confidence[:\s]+(\d+(?:\.\d+)?)', text_lower)
            if confidence_match:
                result["confidence"] = float(confidence_match.group(1))
        
        return result
    
    def _update_stats(self, result: AIResult):
        """更新统计信息"""
        # 更新平均处理时间
        alpha = 0.1
        self.stats["avg_processing_time_ms"] = \
            alpha * result.processing_time_ms + \
            (1 - alpha) * self.stats["avg_processing_time_ms"]
        
        # 更新结果计数
        if result.result == DetectionResult.PASS:
            self.stats["pass_count"] += 1
        elif result.result == DetectionResult.FAIL:
            self.stats["fail_count"] += 1
        else:
            self.stats["uncertain_count"] += 1
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self.stats.copy()
        
        # 计算额外指标
        total = stats["total_requests"]
        if total > 0:
            stats["success_rate"] = stats["successful_requests"] / total
            stats["cache_hit_rate"] = stats["cache_hits"] / total
            stats["pass_rate"] = stats["pass_count"] / total
            stats["fail_rate"] = stats["fail_count"] / total
        
        return stats
    
    def reset_statistics(self):
        """重置统计"""
        self.stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "cache_hits": 0,
            "avg_processing_time_ms": 0,
            "pass_count": 0,
            "fail_count": 0,
            "uncertain_count": 0
        }
    
    def clear_cache(self):
        """清空缓存"""
        if self.cache:
            self.cache.cache.clear()
            logger.info("Cache cleared")

class LocalFallbackDetector:
    """本地备用检测器（当Gemini不可用时）"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.threshold = config.get("threshold", 0.5)
        
    def detect(self, image: np.ndarray) -> AIResult:
        """简单的本地检测逻辑"""
        try:
            # 这里可以实现简单的图像分析
            # 例如：基于亮度、对比度、边缘检测等
            
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
            
            # 计算一些基础特征
            mean_brightness = np.mean(gray)
            std_brightness = np.std(gray)
            
            # 边缘检测
            edges = cv2.Canny(gray, 50, 150)
            edge_ratio = np.sum(edges > 0) / edges.size
            
            # 简单的判断逻辑
            score = 0.5
            if mean_brightness > 100 and mean_brightness < 200:
                score += 0.2
            if std_brightness > 20:
                score += 0.2
            if edge_ratio < 0.1:
                score += 0.1
            
            result = DetectionResult.PASS if score > self.threshold else DetectionResult.FAIL
            
            return AIResult(
                result=result,
                confidence=score,
                raw_response="Local detection",
                processing_time_ms=0,
                details={
                    "mean_brightness": float(mean_brightness),
                    "std_brightness": float(std_brightness),
                    "edge_ratio": float(edge_ratio)
                }
            )
            
        except Exception as e:
            logger.error(f"Local detection failed: {e}")
            return AIResult(
                result=DetectionResult.ERROR,
                confidence=0.0,
                raw_response="",
                processing_time_ms=0,
                error_message=str(e)
            )