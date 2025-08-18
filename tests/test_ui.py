from __future__ import annotations

from fastapi.testclient import TestClient

from app.ui.server import create_app


def test_ui_endpoints():
    state = {"status": {"ok": True}, "last_image": None}
    app = create_app(state)
    client = TestClient(app)
    r = client.get("/status")
    assert r.status_code == 200
    r = client.get("/image")
    assert r.status_code == 200

