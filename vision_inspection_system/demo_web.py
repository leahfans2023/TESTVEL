#!/usr/bin/env python3
"""
简化的Web演示系统
不依赖外部库，可直接运行查看效果
"""

import http.server
import socketserver
import json
import threading
import time
import random
import os
from urllib.parse import urlparse, parse_qs

# 模拟数据生成器
class DataSimulator:
    def __init__(self):
        self.cycle_count = 0
        self.pass_count = 0
        self.fail_count = 0
        self.start_time = time.time()
        
    def get_status(self):
        """获取系统状态"""
        self.cycle_count += 1
        
        # 随机生成检测结果
        result = "pass" if random.random() > 0.2 else "fail"
        score = random.uniform(0.5, 1.0) if result == "pass" else random.uniform(0.1, 0.5)
        
        if result == "pass":
            self.pass_count += 1
        else:
            self.fail_count += 1
            
        uptime = time.time() - self.start_time
        
        return {
            "state": "running",
            "mode": "continuous",
            "stats": {
                "total_cycles": self.cycle_count,
                "pass_count": self.pass_count,
                "fail_count": self.fail_count,
                "avg_cycle_time_ms": random.uniform(80, 120),
                "uptime": uptime
            },
            "performance": {
                "cpu_percent": random.uniform(20, 60),
                "memory_percent": random.uniform(30, 50),
                "camera_fps": random.uniform(25, 30),
                "light_temp": random.uniform(35, 45)
            },
            "current_result": {
                "result": result,
                "score": score,
                "cycle_time": random.uniform(80, 120)
            }
        }

# 全局数据模拟器
simulator = DataSimulator()

# HTML页面内容
HTML_CONTENT = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>视觉检测系统 - 演示版</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
        }
        
        .header {
            background: white;
            border-radius: 15px;
            padding: 20px 30px;
            margin-bottom: 20px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .header h1 {
            color: #333;
            font-size: 24px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .status-dot {
            width: 12px;
            height: 12px;
            border-radius: 50%;
            background: #4CAF50;
            animation: pulse 2s infinite;
        }
        
        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(76, 175, 80, 0.7); }
            70% { box-shadow: 0 0 0 10px rgba(76, 175, 80, 0); }
            100% { box-shadow: 0 0 0 0 rgba(76, 175, 80, 0); }
        }
        
        .grid {
            display: grid;
            grid-template-columns: 2fr 1fr;
            gap: 20px;
        }
        
        .card {
            background: white;
            border-radius: 15px;
            padding: 20px;
            box-shadow: 0 5px 20px rgba(0,0,0,0.1);
        }
        
        .card-header {
            font-size: 18px;
            font-weight: 600;
            color: #333;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
        }
        
        .image-container {
            background: #000;
            border-radius: 10px;
            height: 400px;
            display: flex;
            align-items: center;
            justify-content: center;
            position: relative;
            overflow: hidden;
        }
        
        .simulated-image {
            width: 100%;
            height: 100%;
            background: linear-gradient(45deg, #333 25%, transparent 25%, transparent 75%, #333 75%, #333),
                        linear-gradient(45deg, #333 25%, transparent 25%, transparent 75%, #333 75%, #333);
            background-size: 30px 30px;
            background-position: 0 0, 15px 15px;
            opacity: 0.3;
        }
        
        .overlay-info {
            position: absolute;
            top: 10px;
            left: 10px;
            background: rgba(0,0,0,0.7);
            color: white;
            padding: 10px;
            border-radius: 5px;
            font-size: 12px;
        }
        
        .result-display {
            text-align: center;
            padding: 30px;
        }
        
        .result-badge {
            display: inline-block;
            padding: 15px 40px;
            border-radius: 50px;
            font-size: 24px;
            font-weight: bold;
            color: white;
            text-transform: uppercase;
            margin-bottom: 20px;
        }
        
        .result-pass {
            background: linear-gradient(135deg, #4CAF50, #45a049);
        }
        
        .result-fail {
            background: linear-gradient(135deg, #f44336, #da190b);
        }
        
        .metrics {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 15px;
            margin-top: 20px;
        }
        
        .metric {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            padding: 15px;
            border-radius: 10px;
            text-align: center;
        }
        
        .metric-value {
            font-size: 28px;
            font-weight: bold;
            margin: 5px 0;
        }
        
        .metric-label {
            font-size: 12px;
            opacity: 0.9;
        }
        
        .status-list {
            list-style: none;
        }
        
        .status-item {
            padding: 10px;
            margin-bottom: 10px;
            background: #f8f9fa;
            border-radius: 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .status-ok {
            color: #4CAF50;
            font-weight: 600;
        }
        
        .control-buttons {
            display: flex;
            gap: 10px;
            margin-top: 20px;
        }
        
        .btn {
            padding: 10px 20px;
            border: none;
            border-radius: 25px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
            color: white;
        }
        
        .btn-start {
            background: linear-gradient(135deg, #4CAF50, #45a049);
        }
        
        .btn-stop {
            background: linear-gradient(135deg, #f44336, #da190b);
        }
        
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.2);
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
            margin-top: 15px;
        }
        
        .stat-item {
            background: #f8f9fa;
            padding: 10px;
            border-radius: 8px;
        }
        
        .stat-label {
            font-size: 12px;
            color: #666;
        }
        
        .stat-value {
            font-size: 20px;
            font-weight: bold;
            color: #333;
        }
        
        @media (max-width: 768px) {
            .grid {
                grid-template-columns: 1fr;
            }
            .metrics {
                grid-template-columns: 1fr;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>
                <span class="status-dot"></span>
                视觉检测系统 - 实时监控
            </h1>
            <div>
                <span>运行时间: <strong id="uptime">00:00:00</strong></span>
            </div>
        </div>
        
        <div class="grid">
            <div class="left-panel">
                <div class="card">
                    <div class="card-header">📷 实时图像</div>
                    <div class="image-container">
                        <div class="simulated-image"></div>
                        <div class="overlay-info">
                            <div>FPS: <span id="fps">30.0</span></div>
                            <div>曝光: 8000 μs</div>
                            <div>增益: 6.0 dB</div>
                        </div>
                    </div>
                </div>
                
                <div class="card" style="margin-top: 20px;">
                    <div class="card-header">📊 检测结果</div>
                    <div class="result-display">
                        <div id="result-badge" class="result-badge result-pass">PASS</div>
                        <div class="metrics">
                            <div class="metric">
                                <div class="metric-label">置信度</div>
                                <div class="metric-value"><span id="confidence">95</span>%</div>
                            </div>
                            <div class="metric" style="background: linear-gradient(135deg, #4CAF50, #45a049);">
                                <div class="metric-label">通过数</div>
                                <div class="metric-value" id="pass-count">0</div>
                            </div>
                            <div class="metric" style="background: linear-gradient(135deg, #f44336, #da190b);">
                                <div class="metric-label">失败数</div>
                                <div class="metric-value" id="fail-count">0</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            
            <div class="right-panel">
                <div class="card">
                    <div class="card-header">🎛️ 控制面板</div>
                    <div class="control-buttons">
                        <button class="btn btn-start" onclick="startSystem()">▶ 启动</button>
                        <button class="btn btn-stop" onclick="stopSystem()">⏹ 停止</button>
                    </div>
                </div>
                
                <div class="card" style="margin-top: 20px;">
                    <div class="card-header">💚 系统状态</div>
                    <ul class="status-list">
                        <li class="status-item">
                            <span>📷 相机</span>
                            <span class="status-ok">正常</span>
                        </li>
                        <li class="status-item">
                            <span>💡 光源</span>
                            <span class="status-ok">正常</span>
                        </li>
                        <li class="status-item">
                            <span>🤖 AI引擎</span>
                            <span class="status-ok">正常</span>
                        </li>
                        <li class="status-item">
                            <span>🔌 通讯</span>
                            <span class="status-ok">正常</span>
                        </li>
                    </ul>
                </div>
                
                <div class="card" style="margin-top: 20px;">
                    <div class="card-header">📈 性能监控</div>
                    <div class="stats-grid">
                        <div class="stat-item">
                            <div class="stat-label">CPU使用率</div>
                            <div class="stat-value"><span id="cpu">0</span>%</div>
                        </div>
                        <div class="stat-item">
                            <div class="stat-label">内存使用率</div>
                            <div class="stat-value"><span id="memory">0</span>%</div>
                        </div>
                        <div class="stat-item">
                            <div class="stat-label">周期时间</div>
                            <div class="stat-value"><span id="cycle-time">0</span>ms</div>
                        </div>
                        <div class="stat-item">
                            <div class="stat-label">总检测数</div>
                            <div class="stat-value" id="total-count">0</div>
                        </div>
                    </div>
                </div>
                
                <div class="card" style="margin-top: 20px;">
                    <div class="card-header">📊 统计信息</div>
                    <div class="stats-grid">
                        <div class="stat-item" style="background: #d4edda;">
                            <div class="stat-label">合格率</div>
                            <div class="stat-value" style="color: #155724;"><span id="pass-rate">0</span>%</div>
                        </div>
                        <div class="stat-item" style="background: #f8d7da;">
                            <div class="stat-label">不良率</div>
                            <div class="stat-value" style="color: #721c24;"><span id="fail-rate">0</span>%</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        let running = true;
        
        function updateStatus() {
            fetch('/api/status')
                .then(response => response.json())
                .then(data => {
                    // 更新运行时间
                    const uptime = data.stats.uptime;
                    const hours = Math.floor(uptime / 3600);
                    const minutes = Math.floor((uptime % 3600) / 60);
                    const seconds = Math.floor(uptime % 60);
                    document.getElementById('uptime').textContent = 
                        `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
                    
                    // 更新性能指标
                    document.getElementById('cpu').textContent = Math.round(data.performance.cpu_percent);
                    document.getElementById('memory').textContent = Math.round(data.performance.memory_percent);
                    document.getElementById('fps').textContent = data.performance.camera_fps.toFixed(1);
                    document.getElementById('cycle-time').textContent = data.stats.avg_cycle_time_ms.toFixed(1);
                    
                    // 更新统计
                    document.getElementById('total-count').textContent = data.stats.total_cycles;
                    document.getElementById('pass-count').textContent = data.stats.pass_count;
                    document.getElementById('fail-count').textContent = data.stats.fail_count;
                    
                    // 更新合格率
                    const total = data.stats.total_cycles;
                    if (total > 0) {
                        const passRate = (data.stats.pass_count / total * 100).toFixed(1);
                        const failRate = (data.stats.fail_count / total * 100).toFixed(1);
                        document.getElementById('pass-rate').textContent = passRate;
                        document.getElementById('fail-rate').textContent = failRate;
                    }
                    
                    // 更新当前结果
                    if (data.current_result) {
                        const badge = document.getElementById('result-badge');
                        if (data.current_result.result === 'pass') {
                            badge.className = 'result-badge result-pass';
                            badge.textContent = 'PASS';
                        } else {
                            badge.className = 'result-badge result-fail';
                            badge.textContent = 'FAIL';
                        }
                        document.getElementById('confidence').textContent = 
                            Math.round(data.current_result.score * 100);
                    }
                });
        }
        
        function startSystem() {
            running = true;
            alert('系统已启动');
        }
        
        function stopSystem() {
            running = false;
            alert('系统已停止');
        }
        
        // 每秒更新一次
        setInterval(() => {
            if (running) {
                updateStatus();
            }
        }, 1000);
        
        // 初始更新
        updateStatus();
    </script>
</body>
</html>"""

class RequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        """处理GET请求"""
        parsed_path = urlparse(self.path)
        
        if parsed_path.path == '/':
            # 返回HTML页面
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML_CONTENT.encode('utf-8'))
            
        elif parsed_path.path == '/api/status':
            # 返回状态数据
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            status = simulator.get_status()
            self.wfile.write(json.dumps(status).encode('utf-8'))
            
        else:
            self.send_error(404)
    
    def log_message(self, format, *args):
        """禁用日志输出"""
        pass

def run_server(port=8080):
    """运行Web服务器"""
    with socketserver.TCPServer(("", port), RequestHandler) as httpd:
        print(f"\n{'='*60}")
        print(f"视觉检测系统 Web 演示")
        print(f"{'='*60}")
        print(f"\n✅ 服务器已启动!")
        print(f"\n📱 请在浏览器中访问:")
        print(f"   http://localhost:{port}")
        print(f"\n💡 功能说明:")
        print(f"   - 实时数据模拟更新")
        print(f"   - 检测结果动态显示")
        print(f"   - 性能指标实时监控")
        print(f"   - 统计数据自动计算")
        print(f"\n按 Ctrl+C 停止服务器")
        print(f"{'='*60}\n")
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器已停止")

if __name__ == "__main__":
    run_server(8080)