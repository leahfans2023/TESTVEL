"""
分类结果数据结构
定义AI分类的输入输出数据格式
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any
from enum import Enum
import time


class ClassificationStatus(Enum):
    """分类状态枚举"""
    PASS = "PASS"
    FAIL = "FAIL"
    UNCERTAIN = "UNCERTAIN"
    ERROR = "ERROR"


class ConfidenceLevel(Enum):
    """置信度等级"""
    HIGH = "high"      # > 0.8
    MEDIUM = "medium"  # 0.5 - 0.8
    LOW = "low"        # < 0.5


@dataclass
class ClassificationConfig:
    """分类配置参数"""
    # 模型配置
    model_name: str = "gemini-1.5-flash"
    api_key_env: str = "GEMINI_API_KEY"
    
    # 阈值配置
    pass_threshold: float = 0.65
    fail_threshold: float = 0.35
    low_confidence_threshold: float = 0.55
    
    # 滞回配置
    hysteresis_enabled: bool = True
    pass_to_fail_threshold: float = 0.6
    fail_to_pass_threshold: float = 0.7
    
    # 请求配置
    timeout_ms: int = 3000
    retry_attempts: int = 2
    retry_delay_ms: int = 500
    max_image_size: int = 1024
    compression_quality: int = 85
    
    # 提示词配置
    system_prompt: str = "You are an industrial quality inspector. Analyze the image and determine if the product PASSES or FAILS quality inspection."
    user_prompt_template: str = "Inspect this product image for defects. Look for: scratches, dents, discoloration, missing parts, dimensional issues. Respond with only 'PASS' or 'FAIL' and confidence score."
    
    # 预处理配置
    image_preprocessing: bool = True
    normalize_brightness: bool = True
    enhance_contrast: bool = False


@dataclass 
class ClassificationResult:
    """分类结果"""
    # 基本结果
    status: ClassificationStatus
    confidence: float
    confidence_level: ConfidenceLevel
    
    # 时间信息
    timestamp: float
    processing_time_ms: float
    
    # 详细信息
    raw_response: Optional[str] = None
    error_message: Optional[str] = None
    model_version: Optional[str] = None
    
    # 图像信息
    image_size: Optional[tuple] = None
    image_hash: Optional[str] = None
    
    # 统计信息
    retry_count: int = 0
    total_processing_time_ms: float = 0.0
    
    # 历史状态（用于滞回）
    previous_status: Optional[ClassificationStatus] = None
    hysteresis_applied: bool = False
    
    @classmethod
    def create_error(cls, error_message: str, processing_time_ms: float = 0.0) -> 'ClassificationResult':
        """创建错误结果"""
        return cls(
            status=ClassificationStatus.ERROR,
            confidence=0.0,
            confidence_level=ConfidenceLevel.LOW,
            timestamp=time.time(),
            processing_time_ms=processing_time_ms,
            error_message=error_message
        )
    
    @classmethod
    def create_timeout(cls, timeout_ms: int) -> 'ClassificationResult':
        """创建超时结果"""
        return cls(
            status=ClassificationStatus.ERROR,
            confidence=0.0,
            confidence_level=ConfidenceLevel.LOW,
            timestamp=time.time(),
            processing_time_ms=timeout_ms,
            error_message=f"Classification timeout after {timeout_ms}ms"
        )
    
    def is_pass(self) -> bool:
        """判断是否为PASS"""
        return self.status == ClassificationStatus.PASS
    
    def is_fail(self) -> bool:
        """判断是否为FAIL"""
        return self.status == ClassificationStatus.FAIL
    
    def is_uncertain(self) -> bool:
        """判断是否为不确定状态"""
        return self.status == ClassificationStatus.UNCERTAIN
    
    def is_error(self) -> bool:
        """判断是否为错误状态"""
        return self.status == ClassificationStatus.ERROR
    
    def is_high_confidence(self) -> bool:
        """判断是否为高置信度"""
        return self.confidence_level == ConfidenceLevel.HIGH
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "status": self.status.value,
            "confidence": self.confidence,
            "confidence_level": self.confidence_level.value,
            "timestamp": self.timestamp,
            "processing_time_ms": self.processing_time_ms,
            "raw_response": self.raw_response,
            "error_message": self.error_message,
            "model_version": self.model_version,
            "image_size": self.image_size,
            "image_hash": self.image_hash,
            "retry_count": self.retry_count,
            "total_processing_time_ms": self.total_processing_time_ms,
            "previous_status": self.previous_status.value if self.previous_status else None,
            "hysteresis_applied": self.hysteresis_applied
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ClassificationResult':
        """从字典创建实例"""
        return cls(
            status=ClassificationStatus(data["status"]),
            confidence=data["confidence"],
            confidence_level=ConfidenceLevel(data["confidence_level"]),
            timestamp=data["timestamp"],
            processing_time_ms=data["processing_time_ms"],
            raw_response=data.get("raw_response"),
            error_message=data.get("error_message"),
            model_version=data.get("model_version"),
            image_size=tuple(data["image_size"]) if data.get("image_size") else None,
            image_hash=data.get("image_hash"),
            retry_count=data.get("retry_count", 0),
            total_processing_time_ms=data.get("total_processing_time_ms", 0.0),
            previous_status=ClassificationStatus(data["previous_status"]) if data.get("previous_status") else None,
            hysteresis_applied=data.get("hysteresis_applied", False)
        )


@dataclass
class ClassificationStats:
    """分类统计信息"""
    total_classifications: int = 0
    pass_count: int = 0
    fail_count: int = 0
    uncertain_count: int = 0
    error_count: int = 0
    
    # 时间统计
    total_processing_time_ms: float = 0.0
    average_processing_time_ms: float = 0.0
    min_processing_time_ms: float = float('inf')
    max_processing_time_ms: float = 0.0
    
    # 置信度统计
    average_confidence: float = 0.0
    high_confidence_count: int = 0
    medium_confidence_count: int = 0
    low_confidence_count: int = 0
    
    # 错误统计
    timeout_count: int = 0
    retry_count: int = 0
    api_error_count: int = 0
    
    # 滞回统计
    hysteresis_applied_count: int = 0
    
    def update(self, result: ClassificationResult) -> None:
        """更新统计信息"""
        self.total_classifications += 1
        
        # 更新状态计数
        if result.status == ClassificationStatus.PASS:
            self.pass_count += 1
        elif result.status == ClassificationStatus.FAIL:
            self.fail_count += 1
        elif result.status == ClassificationStatus.UNCERTAIN:
            self.uncertain_count += 1
        elif result.status == ClassificationStatus.ERROR:
            self.error_count += 1
        
        # 更新时间统计
        processing_time = result.processing_time_ms
        self.total_processing_time_ms += processing_time
        self.average_processing_time_ms = self.total_processing_time_ms / self.total_classifications
        self.min_processing_time_ms = min(self.min_processing_time_ms, processing_time)
        self.max_processing_time_ms = max(self.max_processing_time_ms, processing_time)
        
        # 更新置信度统计
        if result.status != ClassificationStatus.ERROR:
            confidence_sum = (self.average_confidence * (self.total_classifications - 1) + result.confidence)
            self.average_confidence = confidence_sum / self.total_classifications
            
            if result.confidence_level == ConfidenceLevel.HIGH:
                self.high_confidence_count += 1
            elif result.confidence_level == ConfidenceLevel.MEDIUM:
                self.medium_confidence_count += 1
            else:
                self.low_confidence_count += 1
        
        # 更新错误统计
        if result.error_message and "timeout" in result.error_message.lower():
            self.timeout_count += 1
        if result.retry_count > 0:
            self.retry_count += result.retry_count
        if result.error_message and "api" in result.error_message.lower():
            self.api_error_count += 1
        
        # 更新滞回统计
        if result.hysteresis_applied:
            self.hysteresis_applied_count += 1
    
    def get_pass_rate(self) -> float:
        """获取通过率"""
        if self.total_classifications == 0:
            return 0.0
        return self.pass_count / self.total_classifications
    
    def get_fail_rate(self) -> float:
        """获取失败率"""
        if self.total_classifications == 0:
            return 0.0
        return self.fail_count / self.total_classifications
    
    def get_error_rate(self) -> float:
        """获取错误率"""
        if self.total_classifications == 0:
            return 0.0
        return self.error_count / self.total_classifications
    
    def get_high_confidence_rate(self) -> float:
        """获取高置信度率"""
        if self.total_classifications == 0:
            return 0.0
        return self.high_confidence_count / self.total_classifications
    
    def reset(self) -> None:
        """重置统计信息"""
        self.__init__()
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "total_classifications": self.total_classifications,
            "pass_count": self.pass_count,
            "fail_count": self.fail_count,
            "uncertain_count": self.uncertain_count,
            "error_count": self.error_count,
            "pass_rate": self.get_pass_rate(),
            "fail_rate": self.get_fail_rate(),
            "error_rate": self.get_error_rate(),
            "average_processing_time_ms": self.average_processing_time_ms,
            "min_processing_time_ms": self.min_processing_time_ms if self.min_processing_time_ms != float('inf') else 0,
            "max_processing_time_ms": self.max_processing_time_ms,
            "average_confidence": self.average_confidence,
            "high_confidence_rate": self.get_high_confidence_rate(),
            "timeout_count": self.timeout_count,
            "retry_count": self.retry_count,
            "hysteresis_applied_count": self.hysteresis_applied_count
        }