from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Optional

from app.config import AppConfig
from app.core.errors import ErrorCode
from app.camera.base import Camera, Frame
from app.light.controller import LightController
from app.preprocess.ops import denoise, equalize, undistort_perspective, crop_roi
from app.ai.gemini_client import GeminiClient
from app.comms.mapper import ModbusMap, S7Map


@dataclass
class PipelineResult:
    ok: bool
    passed: bool
    score: float
    error: ErrorCode
    timestamp_ns: int


class DetectionPipeline:
    def __init__(self, config: AppConfig, camera: Camera, light: LightController, ai: GeminiClient):
        self._cfg = config
        self._camera = camera
        self._light = light
        self._ai = ai
        self._heartbeat = 0
        self._lock = threading.Lock()
        self._last_result: Optional[PipelineResult] = None
        self._modbus_map = ModbusMap()
        self._s7_map = S7Map(db_no=config.comm.s7.db_no)

    def update_config(self, cfg: AppConfig) -> None:
        with self._lock:
            self._cfg = cfg

    def initialize(self) -> bool:
        try:
            self._camera.start()
            self._camera.set_params(
                exposure_us=int(self._cfg.camera.exposure_us),
                gain_db=float(self._cfg.camera.gain_db),
                roi=(self._cfg.camera.roi.x, self._cfg.camera.roi.y, self._cfg.camera.roi.w, self._cfg.camera.roi.h),
                pixel_format=self._cfg.camera.pixel_format,
            )
            self._camera.set_trigger(self._cfg.camera.trigger.mode)
        except Exception:
            return False
        return self._light.connect()

    def shutdown(self) -> None:
        try:
            self._camera.stop()
        except Exception:
            pass
        try:
            self._light.close()
        except Exception:
            pass

    def _preprocess(self, frame: Frame):
        img = frame.image
        img = crop_roi(img, (self._cfg.camera.roi.x, self._cfg.camera.roi.y, self._cfg.camera.roi.w, self._cfg.camera.roi.h))
        img = undistort_perspective(img)
        img = denoise(img, 3)
        img = equalize(img)
        return img

    def _apply_hysteresis(self, score: float) -> bool:
        thr = float(self._cfg.ai.threshold)
        low = float(self._cfg.ai.low_conf_threshold)
        last = self._last_result
        if score >= thr:
            return True
        if score < low:
            return False
        if last is None:
            return False
        return last.passed

    def _inc_heartbeat(self) -> int:
        self._heartbeat = (self._heartbeat + 1) & 0xFFFF
        return self._heartbeat

    def run_once(self) -> PipelineResult:
        start_ns = time.time_ns()
        error = ErrorCode.OK
        passed = False
        score = 0.0

        for ch in self._cfg.light.channels:
            ok = self._light.set_channel(ch.ch, ch.intensity, ch.pulse_us, retries=1)
            if not ok:
                error = ErrorCode.LIGHT_COMMAND_TIMEOUT

        frame = self._camera.grab(timeout_ms=int(self._cfg.timing.cycle_budget_ms))
        if frame is None:
            error = ErrorCode.CAMERA_GRAB_TIMEOUT
            frame = self._camera.grab(timeout_ms=10)
            if frame is None:
                res = PipelineResult(ok=False, passed=False, score=0.0, error=error, timestamp_ns=start_ns)
                self._last_result = res
                return res

        try:
            img = self._preprocess(frame)
        except Exception:
            img = frame.image

        ok, aires = self._ai.infer_yes_no(img)
        if not ok:
            error = ErrorCode.AI_TIMEOUT
            # degrade: simple brightness
            total = 0
            count = 0
            for row in img:
                total += sum(row)
                count += len(row)
            score = (total / count / 255.0) if count else 0.0
            passed = self._apply_hysteresis(score)
        else:
            score = aires.score
            passed = self._apply_hysteresis(score)

        hb = self._inc_heartbeat()
        res = PipelineResult(ok=(error == ErrorCode.OK), passed=passed, score=score, error=error, timestamp_ns=start_ns)
        self._last_result = res
        return res

    def last_result(self) -> Optional[PipelineResult]:
        return self._last_result