#!/usr/bin/env python3
"""
演示运行脚本
用于快速测试系统功能
"""

import sys
import os
import time
import logging
import numpy as np
import cv2

# 添加项目路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from image_processing.processor import ImageProcessor
from comm.tcp.tcp_server import TCPServer
from comm.modbus.modbus_server import ModbusServer

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def create_test_image():
    """创建测试图像"""
    # 创建一个模拟的工业检测图像
    image = np.ones((480, 640, 3), dtype=np.uint8) * 128
    
    # 添加一些特征
    cv2.rectangle(image, (100, 100), (300, 300), (255, 255, 255), -1)
    cv2.circle(image, (400, 240), 50, (0, 0, 0), -1)
    
    # 添加噪声
    noise = np.random.randint(0, 50, image.shape, dtype=np.uint8)
    image = cv2.add(image, noise)
    
    return image

def test_image_processing():
    """测试图像处理"""
    logger.info("Testing image processing...")
    
    config = {
        "preprocessing": {
            "denoise": {
                "enabled": True,
                "method": "gaussian",
                "kernel_size": 5
            }
        },
        "roi_extraction": {
            "enabled": True,
            "regions": [
                {
                    "name": "inspection_area",
                    "x": 50,
                    "y": 50,
                    "width": 540,
                    "height": 380
                }
            ]
        },
        "visualization": {
            "overlay_roi": True,
            "overlay_results": True
        }
    }
    
    processor = ImageProcessor(config)
    test_image = create_test_image()
    
    result = processor.process(test_image, {"test": True})
    
    logger.info(f"Processing time: {result.processing_time_ms:.2f}ms")
    logger.info(f"ROIs extracted: {list(result.roi_images.keys())}")
    
    # 保存结果
    if result.visualization is not None:
        cv2.imwrite("data/images/test_result.jpg", result.visualization)
        logger.info("Saved visualization to data/images/test_result.jpg")
    
    return result

def test_tcp_communication():
    """测试TCP通讯"""
    logger.info("Testing TCP communication...")
    
    config = {
        "bind_address": "127.0.0.1",
        "bind_port": 5555,
        "max_connections": 5
    }
    
    server = TCPServer(config)
    
    if server.start():
        logger.info("TCP server started successfully")
        
        # 发送测试消息
        server.send_inspection_result(
            result="pass",
            score=0.95,
            error_code=0,
            cycle_time_ms=85.3,
            image_id="test_001"
        )
        
        time.sleep(2)
        
        stats = server.get_statistics()
        logger.info(f"TCP statistics: {stats}")
        
        server.stop()
        logger.info("TCP server stopped")
    else:
        logger.error("Failed to start TCP server")

def test_modbus_communication():
    """测试Modbus通讯"""
    logger.info("Testing Modbus communication...")
    
    config = {
        "bind_address": "127.0.0.1",
        "port": 5502,
        "slave_id": 1
    }
    
    server = ModbusServer(config)
    
    # 注意：Modbus服务器可能需要特殊权限
    logger.info("Modbus server configured (not started due to permission requirements)")
    
    # 测试寄存器映射
    logger.info(f"Register mappings: {len(server.register_mapping)} registers")
    
    # 模拟更新数据
    server.write_coil("RESULT_PASS", True)
    server.write_register("SCORE_X1000", 950)
    server.write_register("ERROR_CODE", 0)
    
    logger.info("Modbus registers updated")

def main():
    """主函数"""
    logger.info("=" * 50)
    logger.info("Vision Inspection System Demo")
    logger.info("=" * 50)
    
    # 创建必要的目录
    os.makedirs("data/images", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    
    # 运行测试
    try:
        # 测试图像处理
        test_image_processing()
        logger.info("")
        
        # 测试TCP通讯
        test_tcp_communication()
        logger.info("")
        
        # 测试Modbus
        test_modbus_communication()
        logger.info("")
        
        logger.info("=" * 50)
        logger.info("Demo completed successfully!")
        logger.info("=" * 50)
        
        # 系统信息
        import psutil
        logger.info(f"CPU Usage: {psutil.cpu_percent()}%")
        logger.info(f"Memory Usage: {psutil.virtual_memory().percent}%")
        
    except Exception as e:
        logger.error(f"Demo failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()