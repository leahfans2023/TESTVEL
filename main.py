#!/usr/bin/env python3
"""
工业视觉检测系统主程序
Industrial Vision Inspection System Main Entry Point
"""

import asyncio
import os
import sys
import signal
import json
from pathlib import Path
from loguru import logger

# 添加src目录到Python路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.core.system_manager import SystemManager


class InspectionSystemApp:
    """检测系统应用程序"""
    
    def __init__(self):
        self.system_manager = None
        self.running = False
        self._setup_logging()
    
    def _setup_logging(self):
        """设置日志"""
        # 移除默认处理器
        logger.remove()
        
        # 添加控制台输出
        logger.add(
            sys.stdout,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
            level="INFO"
        )
        
        # 添加文件输出
        logger.add(
            "logs/system_{time:YYYY-MM-DD}.log",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
            level="DEBUG",
            rotation="1 day",
            retention="30 days",
            compression="zip"
        )
        
        logger.info("Logging system initialized")
    
    def _setup_signal_handlers(self):
        """设置信号处理器"""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, shutting down...")
            self.running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def initialize(self):
        """初始化系统"""
        try:
            logger.info("Initializing Industrial Vision Inspection System...")
            
            # 检查配置文件
            config_path = Path("config/system_config.json")
            if not config_path.exists():
                logger.error(f"Configuration file not found: {config_path}")
                return False
            
            # 创建系统管理器
            self.system_manager = SystemManager(str(config_path))
            
            # 初始化系统
            if not await self.system_manager.initialize():
                logger.error("System initialization failed")
                return False
            
            logger.info("System initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Initialization failed: {e}")
            return False
    
    async def run(self):
        """运行系统"""
        try:
            if not await self.initialize():
                return 1
            
            # 启动系统
            if not await self.system_manager.start():
                logger.error("System startup failed")
                return 1
            
            logger.info("Industrial Vision Inspection System is running...")
            logger.info("Press Ctrl+C to stop")
            
            self.running = True
            
            # 主循环
            while self.running:
                try:
                    # 系统状态检查
                    await self.system_manager.health_check()
                    
                    # 等待一段时间
                    await asyncio.sleep(10)
                    
                except KeyboardInterrupt:
                    logger.info("Keyboard interrupt received")
                    break
                except Exception as e:
                    logger.error(f"Error in main loop: {e}")
                    await asyncio.sleep(5)
            
            logger.info("Shutting down system...")
            await self.system_manager.shutdown()
            logger.info("System shutdown complete")
            
            return 0
            
        except Exception as e:
            logger.error(f"Runtime error: {e}")
            return 1
    
    async def test_mode(self):
        """测试模式"""
        try:
            logger.info("Running in test mode...")
            
            if not await self.initialize():
                return 1
            
            # 执行系统测试
            test_results = await self.system_manager.run_system_tests()
            
            # 打印测试结果
            logger.info("=== System Test Results ===")
            for test_name, result in test_results.items():
                status = "PASS" if result["success"] else "FAIL"
                logger.info(f"{test_name}: {status}")
                if not result["success"]:
                    logger.error(f"  Error: {result.get('error', 'Unknown error')}")
            
            # 计算通过率
            total_tests = len(test_results)
            passed_tests = sum(1 for r in test_results.values() if r["success"])
            pass_rate = passed_tests / total_tests if total_tests > 0 else 0
            
            logger.info(f"Test Summary: {passed_tests}/{total_tests} passed ({pass_rate:.1%})")
            
            return 0 if pass_rate == 1.0 else 1
            
        except Exception as e:
            logger.error(f"Test mode error: {e}")
            return 1


def main():
    """主函数"""
    # 检查Python版本
    if sys.version_info < (3, 8):
        print("Error: Python 3.8 or higher is required")
        return 1
    
    # 创建必要的目录
    for directory in ["logs", "data/images", "data/models"]:
        Path(directory).mkdir(parents=True, exist_ok=True)
    
    # 解析命令行参数
    import argparse
    parser = argparse.ArgumentParser(description="Industrial Vision Inspection System")
    parser.add_argument("--test", action="store_true", help="Run in test mode")
    parser.add_argument("--config", default="config/system_config.json", help="Configuration file path")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"], help="Log level")
    
    args = parser.parse_args()
    
    # 创建应用实例
    app = InspectionSystemApp()
    
    # 设置信号处理器
    app._setup_signal_handlers()
    
    # 运行应用
    try:
        if args.test:
            exit_code = asyncio.run(app.test_mode())
        else:
            exit_code = asyncio.run(app.run())
        
        return exit_code
        
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
        return 0
    except Exception as e:
        logger.error(f"Application error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())