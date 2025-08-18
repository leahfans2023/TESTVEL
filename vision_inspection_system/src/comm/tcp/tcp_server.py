"""
TCP通讯服务器模块
支持JSON协议的自由TCP通讯
"""

import socket
import threading
import json
import time
import logging
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, asdict
from enum import Enum
import queue

logger = logging.getLogger(__name__)

class ConnectionState(Enum):
    """连接状态"""
    DISCONNECTED = 0
    CONNECTED = 1
    ERROR = 2

@dataclass
class InspectionMessage:
    """检测消息"""
    timestamp: float
    sequence: int
    result: str  # "pass", "fail", "uncertain"
    score: float
    error_code: int
    cycle_time_ms: float
    image_id: str
    details: Optional[Dict[str, Any]] = None

class TCPServer:
    """TCP服务器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.bind_address = config.get("bind_address", "0.0.0.0")
        self.bind_port = config.get("bind_port", 5001)
        self.max_connections = config.get("max_connections", 10)
        self.buffer_size = config.get("buffer_size", 4096)
        self.heartbeat_interval = config.get("heartbeat_interval_ms", 1000) / 1000.0
        
        self.server_socket: Optional[socket.socket] = None
        self.clients: Dict[str, socket.socket] = {}
        self.client_threads: Dict[str, threading.Thread] = {}
        self.running = False
        self.accept_thread: Optional[threading.Thread] = None
        self.heartbeat_thread: Optional[threading.Thread] = None
        
        self.message_queue = queue.Queue(maxsize=1000)
        self.sequence_number = 0
        self.lock = threading.Lock()
        
        # 回调函数
        self.on_client_connected: Optional[Callable] = None
        self.on_client_disconnected: Optional[Callable] = None
        self.on_message_received: Optional[Callable] = None
        
        # 统计
        self.stats = {
            "total_connections": 0,
            "active_connections": 0,
            "messages_sent": 0,
            "messages_received": 0,
            "bytes_sent": 0,
            "bytes_received": 0,
            "errors": 0
        }
    
    def start(self) -> bool:
        """启动服务器"""
        try:
            # 创建服务器socket
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.bind_address, self.bind_port))
            self.server_socket.listen(self.max_connections)
            
            self.running = True
            
            # 启动接受连接线程
            self.accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
            self.accept_thread.start()
            
            # 启动心跳线程
            self.heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
            self.heartbeat_thread.start()
            
            logger.info(f"TCP server started on {self.bind_address}:{self.bind_port}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start TCP server: {e}")
            self.stats["errors"] += 1
            return False
    
    def stop(self):
        """停止服务器"""
        self.running = False
        
        # 关闭所有客户端连接
        for client_id in list(self.clients.keys()):
            self._disconnect_client(client_id)
        
        # 关闭服务器socket
        if self.server_socket:
            self.server_socket.close()
            self.server_socket = None
        
        # 等待线程结束
        if self.accept_thread:
            self.accept_thread.join(timeout=2)
        if self.heartbeat_thread:
            self.heartbeat_thread.join(timeout=2)
        
        logger.info("TCP server stopped")
    
    def _accept_loop(self):
        """接受连接循环"""
        while self.running:
            try:
                # 设置超时以便能够检查running标志
                self.server_socket.settimeout(1.0)
                
                try:
                    client_socket, client_address = self.server_socket.accept()
                except socket.timeout:
                    continue
                
                # 检查连接数限制
                if len(self.clients) >= self.max_connections:
                    logger.warning(f"Max connections reached, rejecting {client_address}")
                    client_socket.close()
                    continue
                
                # 生成客户端ID
                client_id = f"{client_address[0]}:{client_address[1]}"
                
                # 保存客户端
                with self.lock:
                    self.clients[client_id] = client_socket
                    self.stats["total_connections"] += 1
                    self.stats["active_connections"] = len(self.clients)
                
                # 启动客户端处理线程
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_id, client_socket),
                    daemon=True
                )
                self.client_threads[client_id] = client_thread
                client_thread.start()
                
                logger.info(f"Client connected: {client_id}")
                
                # 触发回调
                if self.on_client_connected:
                    self.on_client_connected(client_id)
                
            except Exception as e:
                if self.running:
                    logger.error(f"Accept loop error: {e}")
                    self.stats["errors"] += 1
    
    def _handle_client(self, client_id: str, client_socket: socket.socket):
        """处理客户端连接"""
        try:
            client_socket.settimeout(5.0)  # 5秒超时
            
            while self.running and client_id in self.clients:
                try:
                    # 接收数据
                    data = client_socket.recv(self.buffer_size)
                    
                    if not data:
                        # 连接关闭
                        break
                    
                    self.stats["bytes_received"] += len(data)
                    
                    # 处理接收到的数据
                    self._process_received_data(client_id, data)
                    
                except socket.timeout:
                    # 超时正常，继续
                    continue
                except Exception as e:
                    logger.error(f"Error handling client {client_id}: {e}")
                    self.stats["errors"] += 1
                    break
            
        finally:
            self._disconnect_client(client_id)
    
    def _process_received_data(self, client_id: str, data: bytes):
        """处理接收到的数据"""
        try:
            # 解码JSON消息
            message = json.loads(data.decode('utf-8'))
            self.stats["messages_received"] += 1
            
            logger.debug(f"Received from {client_id}: {message}")
            
            # 触发回调
            if self.on_message_received:
                response = self.on_message_received(client_id, message)
                
                # 如果有响应，发送回客户端
                if response:
                    self.send_to_client(client_id, response)
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON from {client_id}: {e}")
            self.stats["errors"] += 1
        except Exception as e:
            logger.error(f"Error processing data from {client_id}: {e}")
            self.stats["errors"] += 1
    
    def _disconnect_client(self, client_id: str):
        """断开客户端连接"""
        with self.lock:
            if client_id in self.clients:
                try:
                    self.clients[client_id].close()
                except:
                    pass
                
                del self.clients[client_id]
                self.stats["active_connections"] = len(self.clients)
                
                if client_id in self.client_threads:
                    del self.client_threads[client_id]
                
                logger.info(f"Client disconnected: {client_id}")
                
                # 触发回调
                if self.on_client_disconnected:
                    self.on_client_disconnected(client_id)
    
    def _heartbeat_loop(self):
        """心跳循环"""
        while self.running:
            try:
                time.sleep(self.heartbeat_interval)
                
                # 发送心跳到所有客户端
                heartbeat = {
                    "type": "heartbeat",
                    "timestamp": time.time(),
                    "server_time": time.strftime("%Y-%m-%d %H:%M:%S")
                }
                
                self.broadcast(heartbeat)
                
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
                self.stats["errors"] += 1
    
    def send_to_client(self, client_id: str, data: Any) -> bool:
        """发送数据到指定客户端"""
        with self.lock:
            if client_id not in self.clients:
                logger.warning(f"Client {client_id} not found")
                return False
            
            try:
                # 转换为JSON
                if isinstance(data, dict):
                    json_data = json.dumps(data)
                else:
                    json_data = data
                
                # 发送
                client_socket = self.clients[client_id]
                client_socket.sendall(json_data.encode('utf-8'))
                
                self.stats["messages_sent"] += 1
                self.stats["bytes_sent"] += len(json_data)
                
                return True
                
            except Exception as e:
                logger.error(f"Failed to send to {client_id}: {e}")
                self.stats["errors"] += 1
                # 断开有问题的连接
                self._disconnect_client(client_id)
                return False
    
    def broadcast(self, data: Any):
        """广播数据到所有客户端"""
        failed_clients = []
        
        for client_id in list(self.clients.keys()):
            if not self.send_to_client(client_id, data):
                failed_clients.append(client_id)
        
        # 清理失败的客户端
        for client_id in failed_clients:
            self._disconnect_client(client_id)
    
    def send_inspection_result(self, result: str, score: float, 
                              error_code: int = 0, cycle_time_ms: float = 0,
                              image_id: str = "", details: Optional[Dict] = None):
        """发送检测结果"""
        with self.lock:
            self.sequence_number += 1
            
        message = InspectionMessage(
            timestamp=time.time(),
            sequence=self.sequence_number,
            result=result,
            score=score,
            error_code=error_code,
            cycle_time_ms=cycle_time_ms,
            image_id=image_id,
            details=details
        )
        
        # 添加到队列
        try:
            self.message_queue.put_nowait(asdict(message))
        except queue.Full:
            # 队列满，移除最旧的
            try:
                self.message_queue.get_nowait()
                self.message_queue.put_nowait(asdict(message))
            except:
                pass
        
        # 广播消息
        self.broadcast(asdict(message))
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        return self.stats.copy()
    
    def get_connected_clients(self) -> List[str]:
        """获取已连接的客户端列表"""
        with self.lock:
            return list(self.clients.keys())

class TCPClient:
    """TCP客户端（用于测试）"""
    
    def __init__(self, server_address: str, server_port: int):
        self.server_address = server_address
        self.server_port = server_port
        self.socket: Optional[socket.socket] = None
        self.connected = False
        self.receive_thread: Optional[threading.Thread] = None
        self.running = False
        self.on_message_received: Optional[Callable] = None
    
    def connect(self) -> bool:
        """连接到服务器"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.server_address, self.server_port))
            self.connected = True
            self.running = True
            
            # 启动接收线程
            self.receive_thread = threading.Thread(target=self._receive_loop, daemon=True)
            self.receive_thread.start()
            
            logger.info(f"Connected to server {self.server_address}:{self.server_port}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect: {e}")
            return False
    
    def disconnect(self):
        """断开连接"""
        self.running = False
        self.connected = False
        
        if self.socket:
            self.socket.close()
            self.socket = None
        
        if self.receive_thread:
            self.receive_thread.join(timeout=2)
        
        logger.info("Disconnected from server")
    
    def _receive_loop(self):
        """接收循环"""
        while self.running and self.connected:
            try:
                self.socket.settimeout(1.0)
                data = self.socket.recv(4096)
                
                if not data:
                    # 服务器关闭连接
                    self.connected = False
                    break
                
                # 解析JSON
                try:
                    message = json.loads(data.decode('utf-8'))
                    logger.debug(f"Received: {message}")
                    
                    if self.on_message_received:
                        self.on_message_received(message)
                        
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON: {e}")
                    
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    logger.error(f"Receive error: {e}")
                    self.connected = False
                    break
    
    def send(self, data: Any) -> bool:
        """发送数据"""
        if not self.connected:
            return False
        
        try:
            json_data = json.dumps(data) if isinstance(data, dict) else data
            self.socket.sendall(json_data.encode('utf-8'))
            return True
        except Exception as e:
            logger.error(f"Send error: {e}")
            return False