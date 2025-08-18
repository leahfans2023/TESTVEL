#!/bin/bash

# GitHub自动部署脚本
# 用于初始化Git仓库并推送到GitHub

set -e

echo "╔══════════════════════════════════════════════════════════════╗"
echo "║           GitHub 自动部署脚本                                 ║"
echo "║           Vision Inspection System                            ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 检查是否已经是git仓库
if [ -d .git ]; then
    echo -e "${YELLOW}⚠️  检测到已存在的Git仓库${NC}"
    read -p "是否要重新初始化? (y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf .git
        echo -e "${GREEN}✓ 已清理旧的Git配置${NC}"
    fi
fi

# 获取GitHub用户信息
echo ""
echo "请输入您的GitHub信息："
read -p "GitHub用户名: " github_username
read -p "仓库名称 (默认: vision-inspection-system): " repo_name
repo_name=${repo_name:-vision-inspection-system}

# 配置Git
echo ""
echo -e "${GREEN}📦 配置Git...${NC}"
git init
git config user.name "$github_username"
read -p "Git提交邮箱: " git_email
git config user.email "$git_email"

# 添加所有文件
echo -e "${GREEN}📝 添加项目文件...${NC}"
git add -A

# 创建初始提交
echo -e "${GREEN}💾 创建初始提交...${NC}"
git commit -m "🚀 Initial commit: Complete Industrial Vision Inspection System

Features:
- Camera interface (GigE/USB Vision)
- Light control system
- Image processing pipeline
- AI detection with Gemini Pro Vision
- Industrial protocols (TCP/Modbus/S7)
- Real-time web monitoring
- Complete error handling system

Documentation:
- Bilingual README (EN/CN)
- API documentation
- Deployment guides
- Contributing guidelines"

# 设置主分支
git branch -M main

# 添加远程仓库
echo ""
echo -e "${GREEN}🔗 连接到GitHub仓库...${NC}"
remote_url="https://github.com/$github_username/$repo_name.git"
echo "仓库地址: $remote_url"

# 检查是否需要创建仓库
echo ""
echo -e "${YELLOW}请确保您已经在GitHub上创建了仓库：${NC}"
echo "1. 访问 https://github.com/new"
echo "2. 仓库名称: $repo_name"
echo "3. 设置为Public（公开）"
echo "4. 不要初始化README、.gitignore或License"
echo ""
read -p "仓库已创建? (y/n): " -n 1 -r
echo

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo -e "${RED}请先创建GitHub仓库后再运行此脚本${NC}"
    exit 1
fi

# 添加远程仓库
git remote add origin $remote_url

# 推送到GitHub
echo ""
echo -e "${GREEN}🚀 推送到GitHub...${NC}"
echo "需要输入GitHub密码或Personal Access Token"
echo "(如果启用了2FA，请使用Personal Access Token)"
echo ""

git push -u origin main

# 检查推送结果
if [ $? -eq 0 ]; then
    echo ""
    echo -e "${GREEN}✅ 成功推送到GitHub！${NC}"
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    echo "🎉 项目已成功部署到GitHub！"
    echo ""
    echo "📍 仓库地址: https://github.com/$github_username/$repo_name"
    echo "📄 README: https://github.com/$github_username/$repo_name#readme"
    echo ""
    echo "下一步操作："
    echo "1. 启用GitHub Pages："
    echo "   - 访问: https://github.com/$github_username/$repo_name/settings/pages"
    echo "   - Source: Deploy from a branch"
    echo "   - Branch: main, /docs"
    echo ""
    echo "2. 添加项目描述和主题："
    echo "   - 访问: https://github.com/$github_username/$repo_name/settings"
    echo "   - 添加Description"
    echo "   - 添加Website (GitHub Pages URL)"
    echo "   - 添加Topics: computer-vision, ai, industrial-automation"
    echo ""
    echo "3. 项目展示页面将可访问："
    echo "   https://$github_username.github.io/$repo_name/"
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
else
    echo ""
    echo -e "${RED}❌ 推送失败${NC}"
    echo "可能的原因："
    echo "1. 仓库不存在或名称错误"
    echo "2. 认证失败（密码/Token错误）"
    echo "3. 网络连接问题"
    echo ""
    echo "解决方法："
    echo "1. 确认仓库已创建: https://github.com/$github_username/$repo_name"
    echo "2. 如果启用2FA，使用Personal Access Token代替密码"
    echo "   创建Token: https://github.com/settings/tokens"
    echo "3. 手动推送："
    echo "   git remote set-url origin $remote_url"
    echo "   git push -u origin main"
fi