from __future__ import annotations

import base64
import io
from typing import Any, Dict

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse


def create_app(state: Dict[str, Any]) -> FastAPI:
    app = FastAPI()

    @app.get("/")
    def index() -> HTMLResponse:
        html = """
        <html><head><title>Industrial Vision UI</title></head>
        <body style="font-family: Arial;">
        <h2>Status</h2>
        <div id="status"></div>
        <h2>Image</h2>
        <img id="img" width="640"/>
        <script>
        async function refresh(){
          const s = await fetch('/status').then(r=>r.json());
          document.getElementById('status').innerText = JSON.stringify(s);
          const img = await fetch('/image').then(r=>r.json());
          if(img.data){ document.getElementById('img').src = 'data:image/png;base64,' + img.data; }
        }
        setInterval(refresh, 500);
        refresh();
        </script>
        </body></html>
        """
        return HTMLResponse(content=html)

    @app.get("/status")
    def status() -> JSONResponse:
        return JSONResponse(state.get("status", {}))

    @app.get("/image")
    def image() -> JSONResponse:
        img = state.get("last_image")
        if img is None:
            return JSONResponse({"data": None})
        success, buf = cv2.imencode(".png", img)
        if not success:
            return JSONResponse({"data": None})
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        return JSONResponse({"data": b64})

    @app.post("/config")
    async def update_config(new_cfg: Dict[str, Any]) -> JSONResponse:
        # hot update hook; orchestrator should watch this state key
        state["config_update"] = new_cfg
        return JSONResponse({"ok": True})

    return app

