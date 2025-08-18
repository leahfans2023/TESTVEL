"""
TCP服务器实现
提供基于JSON的TCP通讯服务
"""

import asyncio
import json
import time
from typing import Dict, Any, Optional, Callable, Set, List
from loguru import logger
import weakref

from .message_types import TCPMessage, InspectionResult, SystemStatus, CommandMessage


class TCPClientHandler:
    """TCP客户端处理器"""
    
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, client_id: str):
        self.reader = reader
        self.writer = writer
        self.client_id = client_id
        self.connected_time = time.time()
        self.last_activity = time.time()
        self.message_count = 0
        
        # 获取客户端信息
        peername = writer.get_extra_info('peername')
        self.client_ip = peername[0] if peername else "unknown"
        self.client_port = peername[1] if peername else 0
    
    async def send_message(self, message: TCPMessage) -> bool:
        """发送消息"""
        try:
            json_data = message.to_json() + '\n'
            self.writer.write(json_data.encode('utf-8'))
            await self.writer.drain()
            
            self.message_count += 1
            self.last_activity = time.time()
            return True
            
        except Exception as e:
            logger.error(f"Failed to send message to client {self.client_id}: {e}")
            return False
    
    async def receive_message(self, timeout: float = 5.0) -> Optional[TCPMessage]:
        """接收消息"""
        try:
            data = await asyncio.wait_for(
                self.reader.readline(),
                timeout=timeout
            )
            
            if not data:
                return None
            
            json_str = data.decode('utf-8').strip()
            if not json_str:
                return None
            
            message = TCPMessage.from_json(json_str)
            self.last_activity = time.time()
            return message
            
        except asyncio.TimeoutError:
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON from client {self.client_id}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error receiving message from client {self.client_id}: {e}")
            return None
    
    async def close(self):
        """关闭连接"""
        try:
            if self.writer:
                self.writer.close()
                await self.writer.wait_closed()
        except Exception as e:
            logger.error(f"Error closing client {self.client_id}: {e}")
    
    def is_connected(self) -> bool:
        """检查是否连接"""
        return self.writer and not self.writer.is_closing()
    
    def get_connection_time(self) -> float:
        """获取连接时间"""
        return time.time() - self.connected_time
    
    def get_idle_time(self) -> float:
        """获取空闲时间"""
        return time.time() - self.last_activity


class TCPServer:
    """TCP服务器"""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 5001, max_connections: int = 10):
        self.host = host
        self.port = port
        self.max_connections = max_connections
        
        self.server: Optional[asyncio.Server] = None
        self.clients: Dict[str, TCPClientHandler] = {}
        self.running = False
        self._client_counter = 0
        
        # 回调函数
        self.message_handler: Optional[Callable[[str, TCPMessage], Optional[TCPMessage]]] = None
        self.client_connected_handler: Optional[Callable[[str], None]] = None
        self.client_disconnected_handler: Optional[Callable[[str], None]] = None
        
        # 心跳配置
        self.heartbeat_interval = 30.0  # 秒
        self.client_timeout = 60.0  # 秒
        self._heartbeat_task: Optional[asyncio.Task] = None
        
        # 统计信息
        self.total_connections = 0
        self.total_messages_sent = 0
        self.total_messages_received = 0
        self.start_time = 0.0
    
    async def start(self) -> bool:
        """启动TCP服务器"""
        try:
            logger.info(f"Starting TCP server on {self.host}:{self.port}")
            
            self.server = await asyncio.start_server(
                self._handle_client,
                self.host,
                self.port
            )
            
            self.running = True
            self.start_time = time.time()
            
            # 启动心跳任务
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            
            logger.info(f"TCP server started successfully on {self.host}:{self.port}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start TCP server: {e}")
            return False
    
    async def stop(self) -> None:
        """停止TCP服务器"""
        try:
            logger.info("Stopping TCP server")
            
            self.running = False
            
            # 停止心跳任务
            if self._heartbeat_task:
                self._heartbeat_task.cancel()
                try:
                    await self._heartbeat_task
                except asyncio.CancelledError:
                    pass
            
            # 关闭所有客户端连接
            for client_id in list(self.clients.keys()):
                await self._disconnect_client(client_id)
            
            # 关闭服务器
            if self.server:
                self.server.close()
                await self.server.wait_closed()
            
            logger.info("TCP server stopped")
            
        except Exception as e:
            logger.error(f"Error stopping TCP server: {e}")
    
    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """处理客户端连接"""
        client_id = f"client_{self._client_counter}"
        self._client_counter += 1
        
        try:
            # 检查连接数限制
            if len(self.clients) >= self.max_connections:
                logger.warning(f"Max connections reached, rejecting client {client_id}")
                writer.close()
                await writer.wait_closed()
                return
            
            # 创建客户端处理器
            client = TCPClientHandler(reader, writer, client_id)
            self.clients[client_id] = client
            self.total_connections += 1
            
            logger.info(f"Client {client_id} connected from {client.client_ip}:{client.client_port}")
            
            # 调用连接回调
            if self.client_connected_handler:
                self.client_connected_handler(client_id)
            
            # 发送欢迎消息
            welcome_msg = TCPMessage(
                message_type="welcome",
                timestamp=time.time(),
                data={
                    "client_id": client_id,
                    "server_version": "1.0.0",
                    "max_message_size": 1024 * 1024  # 1MB
                }
            )
            await client.send_message(welcome_msg)
            
            # 处理客户端消息
            await self._client_message_loop(client)
            
        except Exception as e:
            logger.error(f"Error handling client {client_id}: {e}")
        finally:
            await self._disconnect_client(client_id)
    
    async def _client_message_loop(self, client: TCPClientHandler):
        """客户端消息循环"""
        while self.running and client.is_connected():
            try:
                # 接收消息
                message = await client.receive_message(timeout=5.0)
                if not message:
                    continue
                
                self.total_messages_received += 1
                
                # 处理消息
                response = None
                if self.message_handler:
                    try:
                        response = self.message_handler(client.client_id, message)
                    except Exception as e:
                        logger.error(f"Message handler error: {e}")
                        response = TCPMessage.create_response(
                            success=False,
                            message=f"Message processing error: {str(e)}"
                        )
                
                # 发送响应
                if response:
                    await client.send_message(response)
                    self.total_messages_sent += 1
                
            except Exception as e:
                logger.error(f"Error in client message loop for {client.client_id}: {e}")
                break
    
    async def _disconnect_client(self, client_id: str):
        """断开客户端连接"""
        if client_id in self.clients:
            client = self.clients[client_id]
            
            try:
                await client.close()
                logger.info(f"Client {client_id} disconnected (connected for {client.get_connection_time():.1f}s)")
                
                # 调用断开回调
                if self.client_disconnected_handler:
                    self.client_disconnected_handler(client_id)
                    
            except Exception as e:
                logger.error(f"Error disconnecting client {client_id}: {e}")
            finally:
                del self.clients[client_id]
    
    async def _heartbeat_loop(self):
        """心跳循环"""
        while self.running:
            try:
                await asyncio.sleep(self.heartbeat_interval)
                
                if not self.running:
                    break
                
                # 检查客户端超时
                current_time = time.time()
                timeout_clients = []
                
                for client_id, client in self.clients.items():
                    if client.get_idle_time() > self.client_timeout:
                        timeout_clients.append(client_id)
                
                # 断开超时客户端
                for client_id in timeout_clients:
                    logger.warning(f"Client {client_id} timed out")
                    await self._disconnect_client(client_id)
                
                # 发送心跳消息
                if self.clients:
                    heartbeat_msg = TCPMessage(
                        message_type="heartbeat",
                        timestamp=current_time,
                        data={
                            "server_time": current_time,
                            "client_count": len(self.clients)
                        }
                    )
                    
                    await self.broadcast_message(heartbeat_msg)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in heartbeat loop: {e}")
    
    async def send_message_to_client(self, client_id: str, message: TCPMessage) -> bool:
        """发送消息给指定客户端"""
        if client_id not in self.clients:
            logger.warning(f"Client {client_id} not found")
            return False
        
        client = self.clients[client_id]
        success = await client.send_message(message)
        
        if success:
            self.total_messages_sent += 1
        
        return success
    
    async def broadcast_message(self, message: TCPMessage, exclude_clients: Set[str] = None) -> int:
        """广播消息给所有客户端"""
        if exclude_clients is None:
            exclude_clients = set()
        
        success_count = 0
        failed_clients = []
        
        for client_id, client in self.clients.items():
            if client_id in exclude_clients:
                continue
            
            if await client.send_message(message):
                success_count += 1
                self.total_messages_sent += 1
            else:
                failed_clients.append(client_id)
        
        # 断开发送失败的客户端
        for client_id in failed_clients:
            await self._disconnect_client(client_id)
        
        return success_count
    
    async def send_inspection_result(self, result: InspectionResult) -> int:
        """发送检测结果"""
        message = TCPMessage.create_inspection_result(result)
        return await self.broadcast_message(message)
    
    async def send_system_status(self, status: SystemStatus) -> int:
        """发送系统状态"""
        message = TCPMessage.create_system_status(status)
        return await self.broadcast_message(message)
    
    def set_message_handler(self, handler: Callable[[str, TCPMessage], Optional[TCPMessage]]):
        """设置消息处理器"""
        self.message_handler = handler
    
    def set_client_connected_handler(self, handler: Callable[[str], None]):
        """设置客户端连接处理器"""
        self.client_connected_handler = handler
    
    def set_client_disconnected_handler(self, handler: Callable[[str], None]):
        """设置客户端断开处理器"""
        self.client_disconnected_handler = handler
    
    def get_client_count(self) -> int:
        """获取客户端数量"""
        return len(self.clients)
    
    def get_client_info(self) -> List[Dict[str, Any]]:
        """获取客户端信息"""
        client_info = []
        
        for client_id, client in self.clients.items():
            info = {
                "client_id": client_id,
                "ip": client.client_ip,
                "port": client.client_port,
                "connected_time": client.connected_time,
                "connection_duration": client.get_connection_time(),
                "idle_time": client.get_idle_time(),
                "message_count": client.message_count
            }
            client_info.append(info)
        
        return client_info
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取服务器统计信息"""
        uptime = time.time() - self.start_time if self.running else 0
        
        return {
            "running": self.running,
            "uptime_seconds": uptime,
            "host": self.host,
            "port": self.port,
            "current_connections": len(self.clients),
            "max_connections": self.max_connections,
            "total_connections": self.total_connections,
            "total_messages_sent": self.total_messages_sent,
            "total_messages_received": self.total_messages_received,
            "messages_per_second": (
                (self.total_messages_sent + self.total_messages_received) / max(uptime, 1)
            )
        }
    
    def is_running(self) -> bool:
        """检查服务器是否运行"""
        return self.running