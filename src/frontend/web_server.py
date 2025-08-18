"""
Web服务器
提供Web界面用于系统监控和控制
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Dict, Any, Optional
import base64
from io import BytesIO

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn
from loguru import logger

from ..core.system_manager import SystemManager
from ..comm.message_types import InspectionResult, SystemStatus


class WebServer:
    """Web服务器"""
    
    def __init__(self, system_manager: SystemManager, host: str = "0.0.0.0", port: int = 8000):
        self.system_manager = system_manager
        self.host = host
        self.port = port
        
        # 创建FastAPI应用
        self.app = FastAPI(title="Industrial Vision Inspection System", version="1.0.0")
        
        # WebSocket连接管理
        self.websocket_connections = set()
        
        # 设置模板和静态文件
        self.templates = Jinja2Templates(directory="src/frontend/templates")
        
        # 设置路由
        self._setup_routes()
        
        logger.info(f"Web server initialized on {host}:{port}")
    
    def _setup_routes(self):
        """设置路由"""
        
        @self.app.get("/", response_class=HTMLResponse)
        async def dashboard(request: Request):
            """主控制面板"""
            return self.templates.TemplateResponse("dashboard.html", {"request": request})
        
        @self.app.get("/api/status")
        async def get_system_status():
            """获取系统状态"""
            try:
                health_info = await self.system_manager.health_check()
                return JSONResponse(content=health_info)
            except Exception as e:
                logger.error(f"Failed to get system status: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.post("/api/inspection/single")
        async def trigger_single_inspection():
            """触发单次检测"""
            try:
                if not self.system_manager.inspection_controller:
                    raise HTTPException(status_code=400, detail="Inspection controller not available")
                
                if not self.system_manager.inspection_controller.is_running():
                    raise HTTPException(status_code=400, detail="Inspection controller not running")
                
                # 异步触发检测
                asyncio.create_task(self._trigger_inspection_and_broadcast())
                
                return {"success": True, "message": "Single inspection triggered"}
                
            except Exception as e:
                logger.error(f"Failed to trigger inspection: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/statistics")
        async def get_statistics():
            """获取统计信息"""
            try:
                stats = {}
                
                if self.system_manager.inspection_controller:
                    inspection_stats = self.system_manager.inspection_controller.get_stats()
                    stats["inspection"] = {
                        "total_inspections": inspection_stats.total_inspections,
                        "pass_count": inspection_stats.pass_count,
                        "fail_count": inspection_stats.fail_count,
                        "error_count": inspection_stats.error_count,
                        "pass_rate": inspection_stats.get_pass_rate(),
                        "average_time_ms": inspection_stats.average_time_ms
                    }
                
                if self.system_manager.ai_classifier:
                    ai_stats = self.system_manager.ai_classifier.get_stats()
                    stats["ai"] = ai_stats.to_dict()
                
                return JSONResponse(content=stats)
                
            except Exception as e:
                logger.error(f"Failed to get statistics: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.get("/api/config")
        async def get_config():
            """获取系统配置"""
            try:
                return JSONResponse(content=self.system_manager.config)
            except Exception as e:
                logger.error(f"Failed to get config: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.post("/api/test")
        async def run_system_test():
            """运行系统测试"""
            try:
                test_results = await self.system_manager.run_system_tests()
                return JSONResponse(content=test_results)
            except Exception as e:
                logger.error(f"System test failed: {e}")
                raise HTTPException(status_code=500, detail=str(e))
        
        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            """WebSocket端点"""
            await websocket.accept()
            self.websocket_connections.add(websocket)
            logger.info(f"WebSocket client connected. Total connections: {len(self.websocket_connections)}")
            
            try:
                # 发送初始状态
                await self._send_status_update(websocket)
                
                # 保持连接
                while True:
                    try:
                        # 接收心跳消息
                        data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                        message = json.loads(data)
                        
                        if message.get("type") == "ping":
                            await websocket.send_text(json.dumps({"type": "pong", "timestamp": time.time()}))
                        
                    except asyncio.TimeoutError:
                        # 发送心跳
                        await websocket.send_text(json.dumps({"type": "heartbeat", "timestamp": time.time()}))
                        
            except WebSocketDisconnect:
                logger.info("WebSocket client disconnected")
            except Exception as e:
                logger.error(f"WebSocket error: {e}")
            finally:
                self.websocket_connections.discard(websocket)
                logger.info(f"WebSocket client removed. Total connections: {len(self.websocket_connections)}")
    
    async def _trigger_inspection_and_broadcast(self):
        """触发检测并广播结果"""
        try:
            result = await self.system_manager.inspection_controller.single_inspection()
            await self._broadcast_inspection_result(result)
        except Exception as e:
            logger.error(f"Failed to trigger and broadcast inspection: {e}")
    
    async def _send_status_update(self, websocket: WebSocket):
        """发送状态更新"""
        try:
            health_info = await self.system_manager.health_check()
            message = {
                "type": "status_update",
                "timestamp": time.time(),
                "data": health_info
            }
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.error(f"Failed to send status update: {e}")
    
    async def broadcast_status_update(self):
        """广播状态更新"""
        if not self.websocket_connections:
            return
        
        try:
            health_info = await self.system_manager.health_check()
            message = {
                "type": "status_update",
                "timestamp": time.time(),
                "data": health_info
            }
            
            # 发送给所有连接的客户端
            disconnected_clients = []
            for websocket in self.websocket_connections:
                try:
                    await websocket.send_text(json.dumps(message))
                except Exception as e:
                    logger.warning(f"Failed to send to WebSocket client: {e}")
                    disconnected_clients.append(websocket)
            
            # 移除断开的连接
            for websocket in disconnected_clients:
                self.websocket_connections.discard(websocket)
                
        except Exception as e:
            logger.error(f"Failed to broadcast status update: {e}")
    
    async def _broadcast_inspection_result(self, result: InspectionResult):
        """广播检测结果"""
        if not self.websocket_connections:
            return
        
        try:
            message = {
                "type": "inspection_result",
                "timestamp": time.time(),
                "data": result.to_dict()
            }
            
            # 发送给所有连接的客户端
            disconnected_clients = []
            for websocket in self.websocket_connections:
                try:
                    await websocket.send_text(json.dumps(message))
                except Exception as e:
                    logger.warning(f"Failed to send inspection result to WebSocket client: {e}")
                    disconnected_clients.append(websocket)
            
            # 移除断开的连接
            for websocket in disconnected_clients:
                self.websocket_connections.discard(websocket)
                
        except Exception as e:
            logger.error(f"Failed to broadcast inspection result: {e}")
    
    async def start(self):
        """启动Web服务器"""
        try:
            logger.info(f"Starting web server on {self.host}:{self.port}")
            
            # 启动状态广播任务
            asyncio.create_task(self._status_broadcast_loop())
            
            # 设置检测结果回调
            if self.system_manager.inspection_controller:
                original_callback = self.system_manager.inspection_controller.result_callback
                
                def enhanced_callback(result: InspectionResult):
                    if original_callback:
                        original_callback(result)
                    asyncio.create_task(self._broadcast_inspection_result(result))
                
                self.system_manager.inspection_controller.set_result_callback(enhanced_callback)
            
            # 启动服务器
            config = uvicorn.Config(
                self.app,
                host=self.host,
                port=self.port,
                log_level="info"
            )
            server = uvicorn.Server(config)
            await server.serve()
            
        except Exception as e:
            logger.error(f"Failed to start web server: {e}")
            raise
    
    async def _status_broadcast_loop(self):
        """状态广播循环"""
        while True:
            try:
                await asyncio.sleep(5)  # 每5秒广播一次状态
                await self.broadcast_status_update()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Status broadcast error: {e}")
    
    def get_client_count(self) -> int:
        """获取WebSocket客户端数量"""
        return len(self.websocket_connections)