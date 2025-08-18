from __future__ import annotations

import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

from app.config import load_config
from app.pipeline.runner import DetectionPipeline
from app.preprocess.ops import overlay_debug


class _Handler(BaseHTTPRequestHandler):
    pipeline: DetectionPipeline = None  # type: ignore
    get_frame_fn = None

    def do_GET(self):  # noqa: N802
        if self.path.startswith('/status'):
            res = self.pipeline.last_result() if self.pipeline else None
            body = {
                "ok": res.ok if res else False,
                "passed": res.passed if res else False,
                "score": res.score if res else 0.0,
                "error": int(res.error) if res else 0,
                "ts": res.timestamp_ns if res else 0,
            }
            data = json.dumps(body).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith('/image'):
            frame = self.get_frame_fn() if self.get_frame_fn else None
            if frame is None:
                self.send_response(204)
                self.end_headers()
                return
            img = overlay_debug(frame, None, None)
            if img is None:
                self.send_response(204)
                self.end_headers()
                return
            buf = io.BytesIO()
            img.save(buf, format='PNG')
            data = buf.getvalue()
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith('/config'):
            cfg = load_config()
            data = json.dumps(cfg.model_dump()).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(404)
        self.end_headers()


class UiServer:
    def __init__(self, pipeline: DetectionPipeline, get_frame_fn):
        self._pipeline = pipeline
        self._get_frame = get_frame_fn
        _Handler.pipeline = pipeline
        _Handler.get_frame_fn = get_frame_fn
        self._server: Optional[HTTPServer] = None

    def start(self, host: str = '0.0.0.0', port: int = 8000):
        self._server = HTTPServer((host, port), _Handler)
        self._server.serve_forever()