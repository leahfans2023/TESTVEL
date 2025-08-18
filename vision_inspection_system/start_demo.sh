#!/bin/bash

echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║           工业视觉检测系统 - Web演示版                        ║"
echo "║           Industrial Vision Inspection System Demo            ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""

# 检查端口是否被占用
PORT=8080
if lsof -Pi :$PORT -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo "⚠️  端口 $PORT 已被占用，尝试使用端口 8081..."
    PORT=8081
fi

# 启动服务器
echo "🚀 正在启动Web服务器..."
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "   🌐 Web界面地址: http://localhost:$PORT"
echo ""
echo "   📊 API接口:"
echo "      - 系统状态: http://localhost:$PORT/api/status"
echo ""
echo "   ✨ 功能特性:"
echo "      • 实时检测结果显示（PASS/FAIL）"
echo "      • 动态性能监控（CPU/内存/FPS）"
echo "      • 统计数据自动更新"
echo "      • 响应式界面设计"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "   按 Ctrl+C 停止服务器"
echo ""

# 启动Python服务器
python3 demo_web.py