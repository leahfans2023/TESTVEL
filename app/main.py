from __future__ import annotations

import threading
import time
from typing import Optional, List

from app.config import AppConfig, load_config, default_config_path, HotReloader
from app.camera.mock import MockCamera
from app.light.controller import LightController
from app.ai.gemini_client import GeminiClient
from app.pipeline.runner import DetectionPipeline
from app.ui.server import UiServer


class App:
    def __init__(self) -> None:
        self.cfg: AppConfig = load_config()
        self.camera = MockCamera(width=self.cfg.camera.roi.w, height=self.cfg.camera.roi.h, frame_rate=self.cfg.camera.frame_rate)
        self.light = LightController(endpoint=self.cfg.light.endpoint)
        self.ai = GeminiClient(timeout_ms=self.cfg.ai.timeout_ms, retries=self.cfg.ai.retries)
        self.pipeline = DetectionPipeline(self.cfg, self.camera, self.light, self.ai)
        self._last_frame: Optional[List[List[int]]] = None

    def start(self) -> None:
        ok = self.pipeline.initialize()
        if not ok:
            print("Initialization failed; continuing with degraded mode")
        reloader = HotReloader(default_config_path(), on_update=self._on_config_update)
        reloader.start()
        ui = UiServer(self.pipeline, self._get_last_frame)
        threading.Thread(target=lambda: ui.start(host="0.0.0.0", port=8000), daemon=True).start()
        budget_ms = int(self.cfg.timing.cycle_budget_ms)
        try:
            while True:
                start = time.time()
                result = self.pipeline.run_once()
                self._last_frame = self.camera._generate_frame()  # type: ignore[attr-defined]
                score_x1000 = int(result.score * 1000)
                print({
                    "pass": result.passed,
                    "score_x1000": score_x1000,
                    "error": int(result.error),
                })
                elapsed_ms = (time.time() - start) * 1000.0
                sleep_ms = max(0.0, budget_ms - elapsed_ms)
                time.sleep(sleep_ms / 1000.0)
        except KeyboardInterrupt:
            pass

    def _on_config_update(self, cfg: AppConfig) -> None:
        print("Config hot-reloaded")
        self.cfg = cfg
        self.pipeline.update_config(cfg)

    def _get_last_frame(self):
        return self._last_frame


if __name__ == "__main__":
    App().start()