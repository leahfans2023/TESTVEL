# 多阶段构建 - 工业视觉检测系统

# 第一阶段：构建环境
FROM python:3.10-slim AS builder

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    cmake \
    libopencv-dev \
    libusb-1.0-0-dev \
    libgphoto2-dev \
    && rm -rf /var/lib/apt/lists/*

# 复制requirements
COPY requirements.txt .

# 创建虚拟环境并安装Python依赖
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# 第二阶段：运行环境
FROM python:3.10-slim

# 安装运行时依赖
RUN apt-get update && apt-get install -y \
    libopencv-core4.5 \
    libopencv-imgproc4.5 \
    libopencv-imgcodecs4.5 \
    libusb-1.0-0 \
    libgphoto2-6 \
    && rm -rf /var/lib/apt/lists/*

# 创建非root用户
RUN useradd -m -u 1000 vision && \
    mkdir -p /app/logs /app/data/images /app/data/models && \
    chown -R vision:vision /app

# 设置工作目录
WORKDIR /app

# 复制虚拟环境
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 复制应用代码
COPY --chown=vision:vision . .

# 设置环境变量
ENV PYTHONPATH=/app/src:$PYTHONPATH \
    VISION_SYSTEM_HOME=/app \
    VISION_CONFIG_FILE=/app/config/system_config.json \
    VISION_LOG_LEVEL=INFO

# 暴露端口
EXPOSE 5000 5001 502

# 切换到非root用户
USER vision

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/api/status')" || exit 1

# 启动脚本
COPY --chown=vision:vision docker-entrypoint.sh /app/
RUN chmod +x /app/docker-entrypoint.sh

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["python", "src/web/app.py"]