# 工业视觉检测系统

## 系统概述

这是一个完整的工业视觉在线检测系统，集成了相机采集、光源控制、图像处理、AI检测和工业通讯功能。系统使用Google Gemini模型进行有/无缺陷的智能判断，支持多种工业通讯协议。

### 主要特性

- **相机支持**：GigE Vision / USB3 Vision，支持软/硬触发
- **光源控制**：多通道控制，支持连续/频闪/脉冲模式
- **图像处理**：去噪、均衡、畸变校正、ROI提取
- **AI检测**：基于Gemini Pro Vision的缺陷检测
- **工业通讯**：TCP/IP、Modbus TCP、Siemens S7协议
- **Web界面**：实时监控、参数配置、统计分析
- **容错机制**：自动重连、降级策略、错误恢复

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                     Web Interface                        │
│                  (Real-time Monitor)                     │
└────────────────────────┬────────────────────────────────┘
                         │
┌────────────────────────┴────────────────────────────────┐
│                   Main Controller                        │
│              (Coordination & Workflow)                   │
└──┬──────────┬──────────┬──────────┬──────────┬─────────┘
   │          │          │          │          │
┌──┴───┐  ┌──┴───┐  ┌──┴───┐  ┌──┴───┐  ┌────┴────┐
│Camera│  │Light │  │Image │  │  AI  │  │  Comm   │
│Module│  │Ctrl  │  │Proc  │  │Detect│  │TCP/MB/S7│
└──────┘  └──────┘  └──────┘  └──────┘  └─────────┘
```

## 快速开始

### 环境要求

- Python 3.8+
- Ubuntu 20.04+ / Windows 10+ / macOS 10.15+
- 4GB+ RAM
- 网络连接（用于Gemini API）

### 安装步骤

1. **克隆仓库**
```bash
git clone https://github.com/your-org/vision-inspection-system.git
cd vision-inspection-system
```

2. **运行安装脚本**
```bash
chmod +x scripts/install.sh
./scripts/install.sh
```

3. **配置系统**
```bash
# 编辑环境变量
nano .env

# 设置Gemini API密钥
GEMINI_API_KEY=your_actual_api_key_here

# 配置相机和设备IP
CAMERA_IP=192.168.1.10
LIGHT_IP=192.168.1.20
PLC_IP=192.168.1.30
```

4. **启动系统**
```bash
./scripts/start.sh
```

5. **访问Web界面**
```
http://localhost:5000
```

## 配置说明

### 相机配置
```json
{
  "camera": {
    "interface": "GigE",
    "ip": "192.168.1.10",
    "exposure_us": 8000,
    "gain_db": 6.0,
    "trigger": {
      "mode": "Software"
    }
  }
}
```

### 光源配置
```json
{
  "light": {
    "protocol": "tcp",
    "endpoint": "192.168.1.20:4000",
    "channels": [
      {
        "id": 1,
        "intensity_percent": 60
      }
    ]
  }
}
```

### AI配置
```json
{
  "ai": {
    "model": "gemini-pro-vision",
    "classification": {
      "threshold": 0.65,
      "prompt_template": "检测产品缺陷..."
    }
  }
}
```

## 通讯协议

### Modbus寄存器映射

| 地址 | 名称 | 类型 | 描述 |
|------|------|------|------|
| 00001 | RESULT_PASS | Coil | 检测通过 |
| 00002 | RESULT_FAIL | Coil | 检测失败 |
| 40001 | SCORE_X1000 | Holding | 置信度×1000 |
| 40002 | ERROR_CODE | Holding | 错误代码 |

### S7 DB映射

| 地址 | 名称 | 类型 | 描述 |
|------|------|------|------|
| DB100.DBX0.0 | RESULT_PASS | Bool | 检测通过 |
| DB100.DBX0.1 | RESULT_FAIL | Bool | 检测失败 |
| DB100.DBW2 | SCORE_X1000 | Word | 置信度×1000 |
| DB100.DBW4 | ERROR_CODE | Word | 错误代码 |

## API接口

### REST API

- `GET /api/status` - 获取系统状态
- `POST /api/start` - 启动检测
- `POST /api/stop` - 停止检测
- `POST /api/trigger` - 手动触发
- `GET /api/statistics` - 获取统计信息

### WebSocket事件

- `status_update` - 系统状态更新
- `image_update` - 实时图像
- `result_update` - 检测结果

## 错误处理

系统包含完整的错误处理机制：

- **1xxx**: 相机相关错误
- **2xxx**: 光源相关错误
- **3xxx**: AI相关错误
- **4xxx**: TCP通讯错误
- **5xxx**: Modbus错误
- **6xxx**: S7通讯错误
- **7xxx**: 图像处理错误
- **8xxx**: 系统性能错误
- **9xxx**: 配置错误

每个错误都有对应的恢复策略。

## 性能指标

- 检测周期：< 120ms
- 图像处理：< 30ms
- AI推理：< 300ms
- 通讯延迟：< 10ms
- 系统稳定性：> 99.9%

## Docker部署

```bash
# 构建镜像
docker build -t vision-inspection:latest .

# 运行容器
docker run -d \
  --name vision-system \
  -p 5000:5000 \
  -p 5001:5001 \
  -p 502:502 \
  -e GEMINI_API_KEY=your_key \
  vision-inspection:latest
```

## 测试

```bash
# 运行单元测试
python -m pytest tests/

# 运行集成测试
python -m pytest tests/test_system.py -v

# 运行性能测试
python tests/performance_test.py
```

## 故障排除

### 相机无法连接
1. 检查网络连接
2. 验证IP地址
3. 检查防火墙设置
4. 确认相机驱动已安装

### AI检测失败
1. 检查API密钥
2. 验证网络连接
3. 查看配额限制
4. 检查图像格式

### 通讯异常
1. 检查端口占用
2. 验证PLC配置
3. 检查网络延迟
4. 查看错误日志

## 维护

### 日志管理
```bash
# 查看实时日志
tail -f logs/vision_system.log

# 清理旧日志
find logs/ -name "*.log" -mtime +30 -delete
```

### 备份配置
```bash
# 备份配置
cp config/system_config.json config/backup/config_$(date +%Y%m%d).json

# 恢复配置
cp config/backup/config_20240101.json config/system_config.json
```

## 许可证

MIT License

## 支持

- 技术文档：docs/
- 问题反馈：GitHub Issues
- 邮件支持：support@vision-system.com

## 贡献

欢迎提交Pull Request和Issue！

## 更新日志

### v1.0.0 (2024-01-01)
- 初始版本发布
- 支持GigE相机
- 集成Gemini AI
- 实现TCP/Modbus/S7通讯
- Web监控界面