#!/bin/bash

# 一键部署到GitHub脚本

echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║         📦 Vision Inspection System                           ║"
echo "║         一键部署到GitHub                                      ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""

# 检查Python3
if ! command -v python3 &> /dev/null; then
    echo "❌ 需要Python3"
    exit 1
fi

# 检查git
if ! command -v git &> /dev/null; then
    echo "❌ 需要Git"
    echo "安装: sudo apt-get install git"
    exit 1
fi

# 检查requests库
python3 -c "import requests" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "📦 安装requests库..."
    pip3 install requests --user
fi

# 运行Python部署脚本
python3 scripts/create_github_repo.py

# 如果Python脚本失败，提供手动方法
if [ $? -ne 0 ]; then
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    echo "自动部署失败，请使用手动方法："
    echo ""
    echo "1️⃣  创建GitHub仓库："
    echo "   访问: https://github.com/new"
    echo "   仓库名: vision-inspection-system"
    echo "   设为Public，不要初始化README"
    echo ""
    echo "2️⃣  在本地执行以下命令："
    echo ""
    echo "   git init"
    echo "   git add -A"
    echo "   git commit -m '🚀 Initial commit'"
    echo "   git branch -M main"
    echo "   git remote add origin https://github.com/YOUR_USERNAME/vision-inspection-system.git"
    echo "   git push -u origin main"
    echo ""
    echo "3️⃣  启用GitHub Pages："
    echo "   访问: Settings > Pages"
    echo "   Source: Deploy from a branch"
    echo "   Branch: main, /docs"
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
fi