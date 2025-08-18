from __future__ import annotations

import threading
import time
from typing import Dict, Optional, Tuple

import numpy as np

from .ai import GeminiClient
from .camera import CameraBase, DummyCamera, Frame
from .config import AppConfig
from .errors import ErrorCode
from .light import DummyLight, LightBase
from .preprocess import PreprocessParams, Preprocessor, draw_overlay
from .comm.publisher import ResultPublisher


class DetectionPipeline:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self._camera: CameraBase = DummyCamera(cfg.camera.roi.w, cfg.camera.roi.h, cfg.camera.pixel_format)
        self._light: LightBase = DummyLight()
        self._ai = GeminiClient(timeout_ms=cfg.ai.timeout_ms, retries=cfg.ai.retries)
        self._pre = Preprocessor(
            PreprocessParams(
                roi=(cfg.camera.roi.x, cfg.camera.roi.y, cfg.camera.roi.w, cfg.camera.roi.h)
            )
        )
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._status: Dict = {
            "camera": {"connected": False},
            "light": {"connected": False},
            "ai": {"available": self._ai.is_available()},
            "comm": {},
            "last": {},
        }
        self._last_image: Optional[np.ndarray] = None
        self._heartbeat = 0
        self._publisher = ResultPublisher(cfg.comm)

    def get_ui_state(self) -> Dict:
        return {
            "status": self._status,
            "last_image": self._last_image,
        }

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._publisher.start()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _connect_devices(self) -> Tuple[ErrorCode, str]:
        # Camera
        try:
            self._camera.connect(timeout_s=max(0.1, self.cfg.camera.heartbeat_ms / 1000.0))
            self._camera.configure(
                exposure_us=self.cfg.camera.exposure_us,
                gain_db=self.cfg.camera.gain_db,
                roi=(self.cfg.camera.roi.x, self.cfg.camera.roi.y, self.cfg.camera.roi.w, self.cfg.camera.roi.h),
                pixel_format=self.cfg.camera.pixel_format,
                trigger_mode=self.cfg.camera.trigger.mode,
            )
            self._camera.start()
            self._status["camera"] = {**self._status.get("camera", {}), **self._camera.get_stats()}
        except Exception as e:
            return ErrorCode.CAMERA_CONNECT_TIMEOUT, str(e)
        # Light
        try:
            self._light.connect(timeout_s=0.5)
            for ch in self.cfg.light.channels:
                self._light.set_channel(ch.ch, intensity=ch.intensity, pulse_us=ch.pulse_us)
            self._status["light"] = {"connected": True}
        except Exception as e:
            # degrade to safe fallback values
            self._light.safe_fallback()
            self._status["light"] = {"connected": False, "error": str(e)}
            return ErrorCode.LIGHT_CONNECT_TIMEOUT, str(e)
        return ErrorCode.OK, ""

    def _run_loop(self) -> None:
        code, msg = self._connect_devices()
        if code != ErrorCode.OK:
            self._status["last"] = {"error": int(code), "message": msg}
        cycle_budget = self.cfg.timing.cycle_budget_ms / 1000.0
        while self._running:
            t0 = time.time()
            code, passed, score = self._one_cycle()
            self._heartbeat = (self._heartbeat + 1) % 10000
            self._status["last"] = {
                "error": int(code),
                "passed": passed,
                "score": score,
                "heartbeat": self._heartbeat,
            }
            # publish outputs
            self._publisher.publish(passed=passed, score=score, error_code=code, heartbeat=self._heartbeat)
            # Sleep to respect cycle budget and jitter
            elapsed = time.time() - t0
            to_sleep = cycle_budget - elapsed
            if to_sleep > 0:
                time.sleep(to_sleep)

    def _one_cycle(self) -> Tuple[ErrorCode, bool, float]:
        # 1) Arm light
        try:
            self._light.arm_for_capture()
        except Exception:
            self._light.safe_fallback()
        # 2) Grab frame
        frame: Optional[Frame] = None
        for attempt in range(2):  # retry once
            self._light.flash()
            frame = self._camera.grab(timeout_s=max(0.05, self.cfg.ai.timeout_ms / 1000.0))
            if frame is not None:
                break
            time.sleep(0.005)
        if frame is None:
            return ErrorCode.CAMERA_GRAB_TIMEOUT, False, 0.0
        raw = frame.image
        # 3) Preprocess
        proc = self._pre.run(raw)
        # 4) AI
        try:
            result = self._ai.infer(proc)
        except Exception:
            return ErrorCode.AI_TIMEOUT, False, 0.0
        # 5) Decision with hysteresis
        threshold = self.cfg.ai.threshold
        low = self.cfg.ai.low_conf_threshold
        score = result.score
        passed = score >= threshold
        if not passed and score >= low:
            # hysteresis: keep previous pass if near the boundary
            prev = self._status.get("last", {}).get("passed", False)
            if prev:
                passed = True
        # 6) Overlay and publish image to UI
        overlay = draw_overlay(raw, roi=(self.cfg.camera.roi.x, self.cfg.camera.roi.y, self.cfg.camera.roi.w, self.cfg.camera.roi.h), text=f"{('PASS' if passed else 'FAIL')} {score:.3f}")
        self._last_image = overlay
        return ErrorCode.OK, bool(passed), float(score)

