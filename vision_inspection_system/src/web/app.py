"""
Web应用主程序
提供实时监控界面和REST API
"""

from flask import Flask, render_template, jsonify, request, send_file
from flask_socketio import SocketIO, emit
from flask_cors import CORS
import base64
import io
import cv2
import numpy as np
import threading
import time
import json
import os
import sys

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.main_controller import MainController, SystemState, InspectionMode

app = Flask(__name__)
app.config['SECRET_KEY'] = 'vision-inspection-system-2024'
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# 全局控制器实例
controller = None
config_file = "/workspace/vision_inspection_system/config/system_config.json"

# 数据缓存
latest_image = None
latest_result = None
system_status = {}

def init_controller():
    """初始化控制器"""
    global controller
    if not controller:
        controller = MainController(config_file)
        controller.initialize()

@app.route('/')
def index():
    """主页"""
    return render_template('index.html')

@app.route('/api/status')
def get_status():
    """获取系统状态"""
    if controller:
        return jsonify(controller.get_status())
    return jsonify({"state": "not_initialized"})

@app.route('/api/start', methods=['POST'])
def start_system():
    """启动系统"""
    if controller:
        success = controller.start()
        return jsonify({"success": success})
    return jsonify({"success": False, "error": "System not initialized"})

@app.route('/api/stop', methods=['POST'])
def stop_system():
    """停止系统"""
    if controller:
        controller.stop()
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route('/api/mode', methods=['POST'])
def set_mode():
    """设置检测模式"""
    mode = request.json.get('mode')
    if controller and mode:
        try:
            controller.set_mode(InspectionMode(mode))
            return jsonify({"success": True})
        except:
            pass
    return jsonify({"success": False})

@app.route('/api/trigger', methods=['POST'])
def trigger_inspection():
    """手动触发检测"""
    if controller:
        controller.trigger_inspection()
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route('/api/config')
def get_config():
    """获取配置"""
    if controller:
        return jsonify(controller.config)
    return jsonify({})

@app.route('/api/config', methods=['POST'])
def update_config():
    """更新配置"""
    config = request.json
    if controller and config:
        # 更新配置（简化版本）
        controller.config.update(config)
        return jsonify({"success": True})
    return jsonify({"success": False})

@app.route('/api/statistics')
def get_statistics():
    """获取统计信息"""
    if controller:
        stats = {
            "system": controller.stats,
            "camera": controller.camera.get_statistics() if controller.camera else {},
            "light": controller.light.get_status().__dict__ if controller.light else {},
            "ai": controller.detector.get_statistics() if controller.detector else {},
            "tcp": controller.tcp_server.get_statistics() if controller.tcp_server else {},
            "modbus": controller.modbus_server.get_statistics() if controller.modbus_server else {},
            "s7": controller.s7_client.get_statistics() if controller.s7_client else {}
        }
        return jsonify(stats)
    return jsonify({})

@app.route('/api/image/latest')
def get_latest_image():
    """获取最新图像"""
    global latest_image
    if latest_image is not None:
        # 转换为JPEG
        _, buffer = cv2.imencode('.jpg', latest_image)
        io_buf = io.BytesIO(buffer)
        return send_file(io_buf, mimetype='image/jpeg')
    return "", 204

@socketio.on('connect')
def handle_connect():
    """WebSocket连接"""
    print('Client connected')
    emit('connected', {'data': 'Connected to vision system'})

@socketio.on('disconnect')
def handle_disconnect():
    """WebSocket断开"""
    print('Client disconnected')

def broadcast_status():
    """广播系统状态"""
    while True:
        if controller:
            status = controller.get_status()
            socketio.emit('status_update', status)
        time.sleep(1)

def broadcast_image():
    """广播实时图像"""
    while True:
        if latest_image is not None:
            # 压缩图像
            small = cv2.resize(latest_image, (640, 480))
            _, buffer = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 70])
            image_base64 = base64.b64encode(buffer).decode('utf-8')
            
            socketio.emit('image_update', {
                'image': f'data:image/jpeg;base64,{image_base64}',
                'timestamp': time.time()
            })
        time.sleep(0.1)  # 10 FPS

def broadcast_result():
    """广播检测结果"""
    while True:
        if latest_result:
            socketio.emit('result_update', latest_result)
        time.sleep(0.5)

# 启动后台线程
def start_background_threads():
    """启动后台线程"""
    threading.Thread(target=broadcast_status, daemon=True).start()
    threading.Thread(target=broadcast_image, daemon=True).start()
    threading.Thread(target=broadcast_result, daemon=True).start()

if __name__ == '__main__':
    # 初始化控制器
    init_controller()
    
    # 启动后台线程
    start_background_threads()
    
    # 运行Web服务器
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)