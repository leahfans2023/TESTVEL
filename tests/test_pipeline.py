from __future__ import annotations

import time

from app.config import AppConfig
from app.pipeline import DetectionPipeline


def test_pipeline_runs_minimal_cycle():
    cfg = AppConfig()
    cfg.timing.cycle_budget_ms = 50
    pipe = DetectionPipeline(cfg)
    pipe.start()
    time.sleep(0.2)
    state = pipe.get_ui_state()["status"].get("last", {})
    assert "score" in state
    assert "passed" in state
    pipe.stop()

