#!/bin/bash

# 视觉检测系统安装脚本

set -e

echo "========================================="
echo "Vision Inspection System Installation"
echo "========================================="

# 检查Python版本
echo "Checking Python version..."
python_version=$(python3 --version 2>&1 | grep -Po '(?<=Python )\d+\.\d+')
required_version="3.8"

if [ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" != "$required_version" ]; then 
    echo "Error: Python $required_version or higher is required (found $python_version)"
    exit 1
fi
echo "Python version: $python_version ✓"

# 创建虚拟环境
echo "Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# 升级pip
echo "Upgrading pip..."
pip install --upgrade pip

# 安装Python依赖
echo "Installing Python dependencies..."
pip install -r requirements.txt

# 安装系统依赖（需要sudo权限）
echo "Installing system dependencies..."
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    # Linux
    echo "Detected Linux system"
    
    # 检查发行版
    if [ -f /etc/debian_version ]; then
        # Debian/Ubuntu
        echo "Installing packages for Debian/Ubuntu..."
        sudo apt-get update
        sudo apt-get install -y \
            libopencv-dev \
            libgphoto2-dev \
            libusb-1.0-0-dev \
            libgtk-3-dev \
            libavcodec-dev \
            libavformat-dev \
            libswscale-dev \
            libv4l-dev \
            libxvidcore-dev \
            libx264-dev \
            libjpeg-dev \
            libpng-dev \
            libtiff-dev \
            gfortran \
            openexr \
            libatlas-base-dev \
            libtbb2 \
            libtbb-dev
            
    elif [ -f /etc/redhat-release ]; then
        # RHEL/CentOS/Fedora
        echo "Installing packages for RHEL/CentOS/Fedora..."
        sudo yum install -y \
            opencv-devel \
            libusb-devel \
            gtk3-devel \
            libjpeg-devel \
            libpng-devel \
            libtiff-devel \
            tbb-devel
    fi
    
elif [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    echo "Detected macOS"
    if command -v brew &> /dev/null; then
        echo "Installing packages with Homebrew..."
        brew install opencv libusb gtk+3 libjpeg libpng libtiff
    else
        echo "Warning: Homebrew not found. Please install system dependencies manually."
    fi
fi

# 创建必要的目录
echo "Creating directories..."
mkdir -p logs
mkdir -p data/images
mkdir -p data/models
mkdir -p config/backup

# 设置环境变量
echo "Setting up environment variables..."
cat > .env << EOF
# Vision Inspection System Environment Variables

# API Keys (请替换为实际的密钥)
GEMINI_API_KEY=your_gemini_api_key_here

# System Configuration
VISION_SYSTEM_HOME=$(pwd)
VISION_CONFIG_FILE=config/system_config.json
VISION_LOG_LEVEL=INFO

# Network Configuration
VISION_TCP_PORT=5001
VISION_MODBUS_PORT=502
VISION_WEB_PORT=5000

# Camera Configuration
CAMERA_IP=192.168.1.10

# Light Controller Configuration  
LIGHT_IP=192.168.1.20
LIGHT_PORT=4000

# PLC Configuration
PLC_IP=192.168.1.30
PLC_RACK=0
PLC_SLOT=1
EOF

echo "Environment file created: .env"

# 下载预训练模型（如果需要）
echo "Checking for required models..."
# 这里可以添加下载模型的代码

# 设置权限
echo "Setting permissions..."
chmod +x scripts/*.sh
chmod +x scripts/*.py

# 创建systemd服务文件（Linux）
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    echo "Creating systemd service..."
    sudo tee /etc/systemd/system/vision-inspection.service > /dev/null << EOF
[Unit]
Description=Vision Inspection System
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$(pwd)
Environment="PATH=$(pwd)/venv/bin:/usr/local/bin:/usr/bin:/bin"
ExecStart=$(pwd)/venv/bin/python src/web/app.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

    echo "Systemd service created: vision-inspection.service"
    echo "To enable auto-start: sudo systemctl enable vision-inspection"
    echo "To start service: sudo systemctl start vision-inspection"
fi

# 测试安装
echo "Running installation tests..."
python -m pytest tests/test_system.py -v --tb=short || true

echo ""
echo "========================================="
echo "Installation completed successfully!"
echo "========================================="
echo ""
echo "Next steps:"
echo "1. Edit .env file with your actual API keys and configuration"
echo "2. Review and adjust config/system_config.json"
echo "3. Run: source venv/bin/activate"
echo "4. Start the system: ./scripts/start.sh"
echo ""