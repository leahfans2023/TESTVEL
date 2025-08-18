#!/bin/bash

# 视觉检测系统启动脚本

set -e

echo "========================================="
echo "Starting Vision Inspection System"
echo "========================================="

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "Error: Virtual environment not found. Please run install.sh first."
    exit 1
fi

# 激活虚拟环境
source venv/bin/activate

# 加载环境变量
if [ -f .env ]; then
    export $(cat .env | grep -v '^#' | xargs)
    echo "Environment variables loaded"
else
    echo "Warning: .env file not found"
fi

# 检查配置文件
if [ ! -f "config/system_config.json" ]; then
    echo "Error: Configuration file not found"
    exit 1
fi

# 创建日志目录
mkdir -p logs

# 检查端口占用
check_port() {
    local port=$1
    if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
        echo "Error: Port $port is already in use"
        return 1
    fi
    return 0
}

echo "Checking ports..."
check_port ${VISION_WEB_PORT:-5000} || exit 1
check_port ${VISION_TCP_PORT:-5001} || exit 1
check_port ${VISION_MODBUS_PORT:-502} || exit 1

# 启动主程序
echo "Starting main controller..."
python src/core/main_controller.py &
MAIN_PID=$!
echo "Main controller PID: $MAIN_PID"

# 等待主程序初始化
sleep 3

# 启动Web服务器
echo "Starting web interface..."
python src/web/app.py &
WEB_PID=$!
echo "Web interface PID: $WEB_PID"

echo ""
echo "========================================="
echo "System started successfully!"
echo "========================================="
echo ""
echo "Web interface: http://localhost:${VISION_WEB_PORT:-5000}"
echo "TCP server: port ${VISION_TCP_PORT:-5001}"
echo "Modbus server: port ${VISION_MODBUS_PORT:-502}"
echo ""
echo "Process PIDs:"
echo "  Main Controller: $MAIN_PID"
echo "  Web Interface: $WEB_PID"
echo ""
echo "To stop the system, run: ./scripts/stop.sh"
echo ""

# 保存PID到文件
echo $MAIN_PID > logs/main.pid
echo $WEB_PID > logs/web.pid

# 等待进程
wait $MAIN_PID $WEB_PID