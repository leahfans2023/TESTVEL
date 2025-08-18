#!/bin/bash

# 视觉检测系统停止脚本

echo "========================================="
echo "Stopping Vision Inspection System"
echo "========================================="

# 读取PID文件
if [ -f logs/main.pid ]; then
    MAIN_PID=$(cat logs/main.pid)
    if ps -p $MAIN_PID > /dev/null 2>&1; then
        echo "Stopping main controller (PID: $MAIN_PID)..."
        kill -TERM $MAIN_PID
        sleep 2
        if ps -p $MAIN_PID > /dev/null 2>&1; then
            echo "Force stopping main controller..."
            kill -KILL $MAIN_PID
        fi
    fi
    rm -f logs/main.pid
fi

if [ -f logs/web.pid ]; then
    WEB_PID=$(cat logs/web.pid)
    if ps -p $WEB_PID > /dev/null 2>&1; then
        echo "Stopping web interface (PID: $WEB_PID)..."
        kill -TERM $WEB_PID
        sleep 2
        if ps -p $WEB_PID > /dev/null 2>&1; then
            echo "Force stopping web interface..."
            kill -KILL $WEB_PID
        fi
    fi
    rm -f logs/web.pid
fi

# 清理残留进程
echo "Cleaning up remaining processes..."
pkill -f "python.*main_controller.py" 2>/dev/null || true
pkill -f "python.*app.py" 2>/dev/null || true

echo ""
echo "========================================="
echo "System stopped successfully!"
echo "========================================="