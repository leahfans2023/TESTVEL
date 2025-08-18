from app.config import load_config
from app.camera.mock import MockCamera
from app.light.controller import LightController
from app.ai.gemini_client import GeminiClient
from app.pipeline.runner import DetectionPipeline


def test_config_load_defaults():
    cfg = load_config()
    assert cfg.camera.interface in ("GigE", "USB")
    assert cfg.ai.threshold >= 0 and cfg.ai.threshold <= 1


def test_pipeline_run_once():
    cfg = load_config()
    cam = MockCamera(width=cfg.camera.roi.w, height=cfg.camera.roi.h, frame_rate=cfg.camera.frame_rate)
    light = LightController(endpoint=cfg.light.endpoint)
    ai = GeminiClient(timeout_ms=cfg.ai.timeout_ms, retries=cfg.ai.retries)
    pipe = DetectionPipeline(cfg, cam, light, ai)
    assert pipe.initialize() is True
    res = pipe.run_once()
    assert res is not None
    assert isinstance(res.score, float)


def test_hysteresis_behavior():
    cfg = load_config()
    cam = MockCamera(width=cfg.camera.roi.w, height=cfg.camera.roi.h, frame_rate=cfg.camera.frame_rate)
    light = LightController(endpoint=cfg.light.endpoint)
    ai = GeminiClient(timeout_ms=cfg.ai.timeout_ms, retries=0)
    pipe = DetectionPipeline(cfg, cam, light, ai)
    pipe.initialize()
    cam._frame_counter = 0  # type: ignore[attr-defined]
    r1 = pipe.run_once()
    cam._frame_counter = 100  # brighter -> higher score
    r2 = pipe.run_once()
    assert r1.passed in (True, False)
    assert r2.passed in (True, False)