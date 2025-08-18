#!/bin/bash

# Docker容器启动脚本

set -e

echo "Starting Vision Inspection System in Docker..."

# 检查必需的环境变量
if [ -z "$GEMINI_API_KEY" ]; then
    echo "Warning: GEMINI_API_KEY not set. AI detection may not work."
fi

# 创建必要的目录
mkdir -p logs data/images data/models

# 如果配置文件不存在，使用默认配置
if [ ! -f "config/system_config.json" ]; then
    echo "Using default configuration..."
    cp config/system_config.default.json config/system_config.json 2>/dev/null || true
fi

# 启动主控制器（后台）
echo "Starting main controller..."
python src/core/main_controller.py &
MAIN_PID=$!

# 等待初始化
sleep 5

# 启动Web服务器（前台）
echo "Starting web interface..."
exec python src/web/app.py