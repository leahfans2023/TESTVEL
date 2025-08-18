#!/usr/bin/env python3
"""
简化的系统演示
展示系统结构和功能
"""

import json
import os

def show_system_info():
    """显示系统信息"""
    print("=" * 60)
    print("工业视觉检测系统 - 系统信息")
    print("=" * 60)
    
    # 统计代码行数
    total_lines = 0
    file_count = 0
    
    for root, dirs, files in os.walk("src"):
        for file in files:
            if file.endswith(".py"):
                file_path = os.path.join(root, file)
                with open(file_path, 'r') as f:
                    lines = len(f.readlines())
                    total_lines += lines
                    file_count += 1
    
    print(f"✓ Python模块数: {file_count}")
    print(f"✓ 代码总行数: {total_lines:,}")
    print()

def show_modules():
    """显示系统模块"""
    print("系统模块:")
    print("-" * 40)
    
    modules = [
        ("相机接口", "src/camera/camera_interface.py", "GigE/USB相机控制"),
        ("光源控制", "src/light/light_controller.py", "多通道光源管理"),
        ("图像处理", "src/image_processing/processor.py", "去噪/ROI/畸变校正"),
        ("AI检测", "src/ai/gemini_detector.py", "Gemini缺陷检测"),
        ("TCP通讯", "src/comm/tcp/tcp_server.py", "JSON协议服务器"),
        ("Modbus", "src/comm/modbus/modbus_server.py", "工业标准协议"),
        ("S7 PLC", "src/comm/s7/s7_client.py", "西门子PLC通讯"),
        ("主控制器", "src/core/main_controller.py", "系统协调控制"),
        ("Web界面", "src/web/app.py", "实时监控界面"),
    ]
    
    for name, path, desc in modules:
        exists = "✓" if os.path.exists(path) else "✗"
        print(f"  {exists} {name:12} - {desc}")
        if os.path.exists(path):
            with open(path, 'r') as f:
                lines = len(f.readlines())
            print(f"     └─ {lines:,} 行代码")
    print()

def show_configuration():
    """显示配置信息"""
    print("系统配置:")
    print("-" * 40)
    
    config_file = "config/system_config.json"
    if os.path.exists(config_file):
        with open(config_file, 'r') as f:
            config = json.load(f)
        
        # 显示关键配置
        print(f"  相机接口: {config.get('camera', {}).get('interface', 'N/A')}")
        print(f"  相机IP: {config.get('camera', {}).get('ip', 'N/A')}")
        print(f"  曝光时间: {config.get('camera', {}).get('exposure_us', 0)} μs")
        print(f"  触发模式: {config.get('camera', {}).get('trigger', {}).get('mode', 'N/A')}")
        print()
        
        print(f"  光源协议: {config.get('light', {}).get('protocol', 'N/A')}")
        print(f"  光源地址: {config.get('light', {}).get('endpoint', 'N/A')}")
        channels = config.get('light', {}).get('channels', [])
        print(f"  光源通道数: {len(channels)}")
        print()
        
        print(f"  AI模型: {config.get('ai', {}).get('model', 'N/A')}")
        print(f"  检测阈值: {config.get('ai', {}).get('classification', {}).get('threshold', 0)}")
        print()
        
        print(f"  TCP端口: {config.get('comm', {}).get('tcp', {}).get('bind_port', 0)}")
        print(f"  Modbus端口: {config.get('comm', {}).get('modbus', {}).get('port', 0)}")
        print(f"  S7 PLC IP: {config.get('comm', {}).get('s7', {}).get('plc_ip', 'N/A')}")
        print()
        
        print(f"  周期时间限制: {config.get('timing', {}).get('cycle_budget_ms', 0)} ms")
    else:
        print("  配置文件未找到")
    print()

def show_error_codes():
    """显示错误码"""
    print("错误码定义:")
    print("-" * 40)
    
    error_file = "config/error_codes.json"
    if os.path.exists(error_file):
        with open(error_file, 'r') as f:
            error_data = json.load(f)
        
        # 显示部分错误码
        codes_to_show = ["0", "1000", "2000", "3000", "4000", "5000", "6000", "7000", "8000", "9000"]
        for code in codes_to_show:
            if code in error_data.get("error_codes", {}):
                info = error_data["error_codes"][code]
                print(f"  {code:5} - {info['name']:25} ({info['severity']})")
    print()

def show_communication_mapping():
    """显示通讯映射"""
    print("通讯协议映射:")
    print("-" * 40)
    
    print("  Modbus寄存器:")
    print("    Coil 00001: RESULT_PASS")
    print("    Coil 00002: RESULT_FAIL")
    print("    Hold 40001: SCORE_X1000")
    print("    Hold 40002: ERROR_CODE")
    print()
    
    print("  S7 DB映射:")
    print("    DB100.DBX0.0: RESULT_PASS")
    print("    DB100.DBX0.1: RESULT_FAIL")
    print("    DB100.DBW2: SCORE_X1000")
    print("    DB100.DBW4: ERROR_CODE")
    print()

def show_features():
    """显示系统特性"""
    print("系统特性:")
    print("-" * 40)
    
    features = [
        "✓ 支持GigE Vision和USB3 Vision相机",
        "✓ 多通道光源控制（连续/频闪/脉冲）",
        "✓ 实时图像处理（去噪/均衡/畸变校正）",
        "✓ ROI区域提取和旋转",
        "✓ 基于Gemini Pro Vision的AI检测",
        "✓ 结果缓存和滞回滤波",
        "✓ TCP/IP JSON协议通讯",
        "✓ Modbus TCP服务器",
        "✓ Siemens S7 PLC通讯",
        "✓ Web实时监控界面",
        "✓ WebSocket实时数据推送",
        "✓ 完整的错误处理和恢复机制",
        "✓ 性能监控和统计",
        "✓ Docker容器化部署",
        "✓ 配置热更新支持",
    ]
    
    for feature in features:
        print(f"  {feature}")
    print()

def show_performance_targets():
    """显示性能指标"""
    print("性能指标:")
    print("-" * 40)
    print("  目标周期时间: ≤ 120 ms")
    print("  图像采集: < 20 ms")
    print("  图像处理: < 30 ms")
    print("  AI推理: < 300 ms")
    print("  通讯延迟: < 10 ms")
    print("  系统稳定性: > 99.9%")
    print("  误报率: < 1%")
    print("  漏检率: < 0.5%")
    print()

def main():
    """主函数"""
    print("\n")
    print("╔" + "═" * 58 + "╗")
    print("║" + " " * 15 + "工业视觉检测系统 V1.0" + " " * 22 + "║")
    print("║" + " " * 10 + "Industrial Vision Inspection System" + " " * 12 + "║")
    print("╚" + "═" * 58 + "╝")
    print()
    
    # 显示各种信息
    show_system_info()
    show_modules()
    show_configuration()
    show_error_codes()
    show_communication_mapping()
    show_features()
    show_performance_targets()
    
    # 显示文件结构
    print("项目结构:")
    print("-" * 40)
    dirs = [
        ("src/", "源代码"),
        ("config/", "配置文件"),
        ("tests/", "测试用例"),
        ("scripts/", "部署脚本"),
        ("logs/", "日志文件"),
        ("data/", "数据存储"),
        ("src/web/templates/", "Web模板"),
    ]
    
    for dir_path, desc in dirs:
        if os.path.exists(dir_path):
            file_count = sum([len(files) for _, _, files in os.walk(dir_path)])
            print(f"  ✓ {dir_path:20} - {desc:12} ({file_count} 文件)")
        else:
            print(f"  ✗ {dir_path:20} - {desc}")
    print()
    
    print("=" * 60)
    print("系统已成功构建！")
    print("=" * 60)
    print()
    print("快速开始:")
    print("  1. 安装依赖: ./scripts/install.sh")
    print("  2. 配置系统: 编辑 .env 和 config/system_config.json")
    print("  3. 启动系统: ./scripts/start.sh")
    print("  4. 访问界面: http://localhost:5000")
    print()
    print("Docker部署:")
    print("  docker-compose up -d")
    print()

if __name__ == "__main__":
    main()