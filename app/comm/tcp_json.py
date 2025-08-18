from __future__ import annotations

import json
import socket
import threading
from typing import Callable, Optional

import orjson


class TcpJsonServer:
    def __init__(self, bind: str) -> None:
        host, port_str = bind.split(":")
        self.host = host
        self.port = int(port_str)
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self.on_message: Optional[Callable[[dict], dict]] = None

    def start(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(5)
        self._running = True
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def _serve(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                client, _ = self._sock.accept()
                threading.Thread(target=self._handle_client, args=(client,), daemon=True).start()
            except OSError:
                break

    def _handle_client(self, client: socket.socket) -> None:
        with client:
            data = client.recv(8192)
            if not data:
                return
            try:
                msg = json.loads(data.decode("utf-8"))
            except Exception:
                return
            resp = {}
            if self.on_message:
                try:
                    resp = self.on_message(msg)
                except Exception as e:
                    resp = {"error": str(e)}
            client.sendall(orjson.dumps(resp))


class TcpJsonClient:
    def __init__(self, target: str) -> None:
        host, port_str = target.split(":")
        self.host = host
        self.port = int(port_str)

    def send(self, payload: dict, timeout_s: float = 0.2) -> Optional[dict]:
        try:
            with socket.create_connection((self.host, self.port), timeout=timeout_s) as s:
                s.sendall(orjson.dumps(payload))
                s.shutdown(socket.SHUT_WR)
                data = s.recv(8192)
                if not data:
                    return None
                return json.loads(data.decode("utf-8"))
        except Exception:
            return None
