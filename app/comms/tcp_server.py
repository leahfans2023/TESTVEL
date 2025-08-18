from __future__ import annotations

import json
import socket
import threading
from typing import Callable, Optional


class TcpJsonEndpoint:
    def __init__(self, mode: str, bind: str):
        self._mode = mode
        self._bind = bind
        self._server_sock: Optional[socket.socket] = None
        self._client_sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._on_message: Optional[Callable[[dict], dict]] = None

    def start(self, on_message: Optional[Callable[[dict], dict]] = None) -> None:
        self._on_message = on_message
        host, port_str = self._bind.split(":")
        port = int(port_str)
        if self._mode == "server":
            self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_sock.bind((host, port))
            self._server_sock.listen(1)
            self._thread = threading.Thread(target=self._run_server, daemon=True)
            self._thread.start()
        else:
            self._client_sock = socket.create_connection((host, port), timeout=0.2)

    def stop(self) -> None:
        self._stop.set()
        if self._server_sock:
            try:
                self._server_sock.close()
            except Exception:
                pass
        if self._client_sock:
            try:
                self._client_sock.close()
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=0.2)

    def _run_server(self) -> None:
        assert self._server_sock is not None
        while not self._stop.is_set():
            try:
                self._server_sock.settimeout(0.2)
                conn, _ = self._server_sock.accept()
                with conn:
                    data = conn.recv(4096)
                    if not data:
                        continue
                    req = json.loads(data.decode('utf-8'))
                    resp = self._on_message(req) if self._on_message else {"ok": True}
                    conn.sendall(json.dumps(resp).encode('utf-8'))
            except Exception:
                continue

    def send(self, payload: dict) -> bool:
        try:
            if self._mode == "client":
                assert self._client_sock is not None
                self._client_sock.sendall(json.dumps(payload).encode('utf-8'))
                return True
            # For server mode, no direct send socket; this helper favors request/response from client side
            return True
        except Exception:
            return False