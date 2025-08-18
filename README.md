# 工业视觉检测系统

一个完整的工业视觉检测系统，集成相机控制、光源管理、图像处理、AI分类和多协议通讯功能。

## 系统特性

### 🎯 核心功能
- **完整检测链**：相机采集 → 光源控制 → 图像处理 → AI判断 → 结果输出
- **多相机支持**：Basler (pypylon)、通用USB/GigE相机 (OpenCV)
- **光源控制**：TCP/串口协议，多通道亮度控制，脉冲触发
- **AI分类**：基于Google Gemini模型的有/无二分类，支持滞回逻辑
- **多协议通讯**：TCP、Modbus TCP、西门子S7 PLC

### 🔧 技术特性
- **异步架构**：基于asyncio的高性能异步处理
- **模块化设计**：组件解耦，易于扩展和维护
- **实时监控**：Web界面实时显示系统状态和检测结果
- **健康监测**：自动重连、故障恢复、性能统计
- **配置热更新**：支持运行时参数调整
- **错误处理**：完善的错误码体系和恢复策略

## 快速开始

### 环境要求
- Python 3.8+
- 操作系统：Windows/Linux
- 内存：4GB+
- 网络：支持TCP/IP通讯

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置API密钥

设置Google Gemini API密钥：
```bash
export GEMINI_API_KEY="your_api_key_here"
```

### 配置系统

编辑 `config/system_config.json`：

```json
{
  "camera": {
    "interface": "GigE",
    "ip": "192.168.1.10",
    "exposure_us": 8000,
    "gain_db": 6.0
  },
  "light": {
    "endpoint": "tcp://192.168.1.20:4000",
    "channels": [
      {"ch": 1, "intensity": 60, "pulse_us": 5000}
    ]
  },
  "ai": {
    "threshold": 0.65,
    "timeout_ms": 3000
  }
}
```

### 启动系统

```bash
python main.py
```

### 访问Web界面

打开浏览器访问：http://localhost:8000

## 系统架构

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   相机模块      │    │   光源模块      │    │  图像处理模块   │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ Basler相机  │ │    │ │ TCP控制器   │ │    │ │ 预处理      │ │
│ │ 通用相机    │ │    │ │ 串口控制器  │ │    │ │ ROI提取     │ │
│ │ 相机管理器  │ │    │ │ 光源管理器  │ │    │ │ 图像增强    │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │  检测控制器     │
                    │ ┌─────────────┐ │
                    │ │ 检测流程    │ │
                    │ │ 统计分析    │ │
                    │ │ 错误处理    │ │
                    │ └─────────────┘ │
                    └─────────────────┘
                                 │
         ┌───────────────────────┼───────────────────────┐
         │                       │                       │
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   AI分类模块    │    │   通讯模块      │    │   前端界面      │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ Gemini分类  │ │    │ │ TCP服务器   │ │    │ │ Web界面     │ │
│ │ 结果处理    │ │    │ │ Modbus服务  │ │    │ │ 实时监控    │ │
│ │ 滞回逻辑    │ │    │ │ S7通讯      │ │    │ │ 参数配置    │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 配置说明

### 相机配置

```json
{
  "camera": {
    "interface": "GigE",           // 接口类型：GigE/USB
    "brand": "basler",             // 相机品牌：basler/generic
    "ip": "192.168.1.10",          // GigE相机IP地址
    "exposure_us": 8000,           // 曝光时间（微秒）
    "gain_db": 6.0,                // 增益（dB）
    "pixel_format": "Mono8",       // 像素格式
    "roi": {                       // 感兴趣区域
      "x": 0, "y": 0,
      "w": 1920, "h": 1080
    },
    "trigger": {
      "mode": "Software"           // 触发模式：Software/Hardware
    }
  }
}
```

### 光源配置

```json
{
  "light": {
    "controller": "OPT-LS400",     // 控制器型号
    "protocol": "TCP",             // 通讯协议：TCP/Serial
    "endpoint": "tcp://192.168.1.20:4000",
    "channels": [
      {
        "ch": 1,                   // 通道号
        "name": "Ring Light",      // 通道名称
        "intensity": 60,           // 亮度（0-100%）
        "pulse_us": 5000,          // 脉冲宽度（微秒）
        "trigger_delay_us": 100    // 触发延迟（微秒）
      }
    ],
    "sequence": {
      "pre_trigger_on_time_ms": 10,  // 预触发点亮时间
      "post_trigger_off_time_ms": 5  // 后触发关闭时间
    }
  }
}
```

### AI配置

```json
{
  "ai": {
    "model": "gemini-1.5-flash",   // Gemini模型
    "api_key_env": "GEMINI_API_KEY",
    "classification": {
      "threshold": 0.65,           // 分类阈值
      "hysteresis": {              // 滞回配置
        "enabled": true,
        "pass_to_fail": 0.6,       // PASS→FAIL阈值
        "fail_to_pass": 0.7        // FAIL→PASS阈值
      }
    },
    "request": {
      "timeout_ms": 3000,          // 请求超时
      "retries": 2,                // 重试次数
      "max_image_size": 1024       // 最大图像尺寸
    }
  }
}
```

### 通讯配置

```json
{
  "communication": {
    "tcp": {
      "enabled": true,
      "bind_ip": "0.0.0.0",
      "port": 5001
    },
    "modbus_tcp": {
      "enabled": true,
      "port": 502,
      "registers": {
        "coils": {
          "result_pass": 1,        // 线圈地址映射
          "result_fail": 2
        },
        "holding_registers": {
          "score_x1000": 40001,    // 保持寄存器映射
          "error_code": 40002
        }
      }
    },
    "s7": {
      "enabled": false,
      "plc_ip": "192.168.1.30",
      "db_number": 10,
      "mapping": {
        "result_pass": "DBX0.0",   // S7地址映射
        "score_x1000": "DBW2"
      }
    }
  }
}
```

## 错误码表

| 错误码 | 名称 | 描述 | 严重程度 | 处理方式 |
|--------|------|------|----------|----------|
| 0 | NO_ERROR | 系统正常运行 | INFO | 无 |
| 1000 | CAMERA_CONNECTION_FAILED | 相机连接失败 | ERROR | 重试连接 |
| 1001 | CAMERA_TIMEOUT | 相机采集超时 | WARNING | 重试抓取 |
| 2000 | LIGHT_CONNECTION_FAILED | 光源控制器连接失败 | ERROR | 重试连接 |
| 2001 | LIGHT_TIMEOUT | 光源控制超时 | WARNING | 使用备用亮度 |
| 3000 | AI_SERVICE_UNAVAILABLE | AI服务不可用 | ERROR | 重试请求 |
| 3001 | AI_TIMEOUT | AI推理超时 | WARNING | 标记为FAIL |
| 4000 | TCP_CONNECTION_FAILED | TCP连接失败 | ERROR | 重试连接 |
| 4001 | MODBUS_CONNECTION_FAILED | Modbus连接失败 | ERROR | 重试连接 |
| 5000 | SYSTEM_OVERLOAD | 系统过载 | WARNING | 降低帧率 |

## API接口

### REST API

#### 获取系统状态
```http
GET /api/status
```

#### 触发单次检测
```http
POST /api/inspection/single
```

#### 获取统计信息
```http
GET /api/statistics
```

#### 运行系统测试
```http
POST /api/test
```

### WebSocket API

连接：`ws://localhost:8000/ws`

消息格式：
```json
{
  "type": "status_update",
  "timestamp": 1234567890.0,
  "data": {
    "system_state": "RUNNING",
    "components": {
      "camera": {"connected": true},
      "light": {"connected": true},
      "ai": {"api_available": true}
    }
  }
}
```

### TCP通讯协议

消息格式（JSON）：
```json
{
  "message_type": "inspection_result",
  "timestamp": 1234567890.0,
  "data": {
    "result": "PASS",
    "confidence": 0.85,
    "sequence_id": 123,
    "total_time_ms": 150.5
  }
}
```

### Modbus TCP寄存器映射

| 地址 | 类型 | 名称 | 描述 |
|------|------|------|------|
| 00001 | 线圈 | RESULT_PASS | 检测通过 |
| 00002 | 线圈 | RESULT_FAIL | 检测失败 |
| 40001 | 保持寄存器 | SCORE_X1000 | 置信度×1000 |
| 40002 | 保持寄存器 | ERROR_CODE | 错误码 |
| 40010 | 保持寄存器 | HEARTBEAT | 心跳计数 |

## 运行测试

```bash
# 运行所有测试
python -m pytest tests/ -v

# 运行特定测试
python -m pytest tests/test_camera.py -v

# 系统测试模式
python main.py --test
```

## 性能指标

### 目标性能
- **检测周期**：≤ 120ms
- **稳定运行**：≥ 8小时
- **通讯成功率**：≥ 99.9%
- **误报率**：≤ 2%
- **漏检率**：≤ 1%

### 系统资源
- **CPU使用率**：< 50%
- **内存使用**：< 2GB
- **网络延迟**：< 10ms
- **磁盘空间**：建议 > 10GB

## 故障排除

### 常见问题

1. **相机连接失败**
   - 检查网络连接和IP地址
   - 确认相机电源和网线连接
   - 验证防火墙设置

2. **光源控制异常**
   - 检查TCP连接和端口配置
   - 验证光源控制器网络设置
   - 确认通讯协议匹配

3. **AI服务不可用**
   - 检查API密钥配置
   - 验证网络连接
   - 确认Gemini服务状态

4. **通讯超时**
   - 检查网络延迟和带宽
   - 调整超时参数
   - 验证目标设备状态

### 日志分析

系统日志位置：`logs/system_YYYY-MM-DD.log`

重要日志关键词：
- `ERROR`：系统错误
- `WARNING`：警告信息
- `Health check`：健康检查
- `Inspection`：检测流程

## 开发指南

### 项目结构
```
├── src/                    # 源代码
│   ├── camera/            # 相机模块
│   ├── light/             # 光源模块
│   ├── image/             # 图像处理
│   ├── ai/                # AI分类
│   ├── comm/              # 通讯模块
│   ├── core/              # 核心控制
│   └── frontend/          # Web界面
├── config/                # 配置文件
├── tests/                 # 测试用例
├── logs/                  # 日志文件
├── data/                  # 数据文件
└── docs/                  # 文档
```

### 扩展开发

#### 添加新相机支持
1. 继承 `CameraInterface`
2. 实现所有抽象方法
3. 在 `CameraManager` 中注册

#### 添加新通讯协议
1. 继承相应的通讯接口
2. 实现协议逻辑
3. 在 `CommunicationManager` 中集成

#### 自定义图像处理
1. 扩展 `ImageProcessor`
2. 添加新的处理参数
3. 更新配置文件格式

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

## 贡献

欢迎提交 Issue 和 Pull Request！

## 联系方式

- 项目主页：[GitHub Repository]
- 技术支持：[Support Email]
- 文档：[Documentation Site]

---

**注意**：本系统为工业级应用设计，请在生产环境中充分测试后使用。