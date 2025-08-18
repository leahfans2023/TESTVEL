from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, List, Optional


@dataclass
class Roi:
    x: int = 0
    y: int = 0
    w: int = 1280
    h: int = 1024


@dataclass
class Trigger:
    mode: str = "Software"  # or "External"


@dataclass
class CameraConfig:
    interface: str = "GigE"  # or "USB"
    ip: Optional[str] = None
    exposure_us: int = 8000
    gain_db: float = 6.0
    pixel_format: str = "Mono8"
    roi: Roi = field(default_factory=Roi)
    trigger: Trigger = field(default_factory=Trigger)
    frame_rate: float = 30.0
    model: Optional[str] = None
    brand: Optional[str] = None


@dataclass
class LightChannel:
    ch: int = 1
    intensity: int = 60  # 0..100
    pulse_us: int = 5000


@dataclass
class LightConfig:
    endpoint: str = "tcp://192.168.1.20:4000"
    channels: List[LightChannel] = field(default_factory=lambda: [LightChannel()])
    controller_model: Optional[str] = None
    protocol: str = "TCP"  # or "SerialOverTCP"


@dataclass
class AiConfig:
    threshold: float = 0.65
    low_conf_threshold: float = 0.55
    timeout_ms: int = 300
    retries: int = 1


@dataclass
class TcpCommConfig:
    mode: str = "server"  # or "client"
    bind: str = "0.0.0.0:5001"


@dataclass
class ModbusConfig:
    role: str = "server"  # or "client"
    port: int = 15020
    host: str = "0.0.0.0"


@dataclass
class S7Config:
    rack: int = 0
    slot: int = 1
    plc_ip: str = "192.168.1.30"
    db_no: int = 10


@dataclass
class CommConfig:
    tcp: TcpCommConfig = field(default_factory=TcpCommConfig)
    modbus: ModbusConfig = field(default_factory=ModbusConfig)
    s7: S7Config = field(default_factory=S7Config)


@dataclass
class TimingConfig:
    cycle_budget_ms: int = 120
    max_jitter_ms: int = 20
    strategy_on_exception: str = "retry"  # drop|retry|degrade


@dataclass
class AppConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    light: LightConfig = field(default_factory=LightConfig)
    ai: AiConfig = field(default_factory=AiConfig)
    comm: CommConfig = field(default_factory=CommConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)


DEFAULT_CONFIG = AppConfig()


def schema_path() -> Path:
    return Path(__file__).parent / "schemas" / "config.schema.json"


def write_schema() -> None:
    spath = schema_path()
    spath.parent.mkdir(parents=True, exist_ok=True)
    # Minimal static schema capturing key fields
    schema = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "VisionPipelineConfig",
        "type": "object",
        "properties": {
            "camera": {
                "type": "object",
                "properties": {
                    "interface": {"type": "string", "enum": ["GigE", "USB"]},
                    "ip": {"type": ["string", "null"]},
                    "exposure_us": {"type": "integer", "minimum": 1},
                    "gain_db": {"type": "number", "minimum": 0},
                    "pixel_format": {"type": "string"},
                    "roi": {
                        "type": "object",
                        "properties": {
                            "x": {"type": "integer", "minimum": 0},
                            "y": {"type": "integer", "minimum": 0},
                            "w": {"type": "integer", "minimum": 1},
                            "h": {"type": "integer", "minimum": 1}
                        },
                        "required": ["x", "y", "w", "h"]
                    },
                    "trigger": {"type": "object", "properties": {"mode": {"type": "string", "enum": ["Software", "External"]}}, "required": ["mode"]},
                    "frame_rate": {"type": "number", "minimum": 0.1}
                },
                "required": ["interface", "exposure_us", "gain_db", "pixel_format", "roi", "trigger", "frame_rate"]
            },
            "light": {
                "type": "object",
                "properties": {
                    "endpoint": {"type": "string"},
                    "channels": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "ch": {"type": "integer", "minimum": 1},
                                "intensity": {"type": "integer", "minimum": 0, "maximum": 100},
                                "pulse_us": {"type": "integer", "minimum": 0}
                            },
                            "required": ["ch", "intensity", "pulse_us"]
                        }
                    }
                },
                "required": ["endpoint", "channels"]
            },
            "ai": {
                "type": "object",
                "properties": {
                    "threshold": {"type": "number", "minimum": 0, "maximum": 1},
                    "low_conf_threshold": {"type": "number", "minimum": 0, "maximum": 1},
                    "timeout_ms": {"type": "integer", "minimum": 1},
                    "retries": {"type": "integer", "minimum": 0, "maximum": 3}
                },
                "required": ["threshold", "low_conf_threshold", "timeout_ms", "retries"]
            },
            "comm": {
                "type": "object",
                "properties": {
                    "tcp": {
                        "type": "object",
                        "properties": {
                            "mode": {"type": "string", "enum": ["server", "client"]},
                            "bind": {"type": "string"}
                        },
                        "required": ["mode", "bind"]
                    },
                    "modbus": {
                        "type": "object",
                        "properties": {
                            "role": {"type": "string", "enum": ["server", "client"]},
                            "port": {"type": "integer", "minimum": 1, "maximum": 65535},
                            "host": {"type": "string"}
                        },
                        "required": ["role", "port", "host"]
                    },
                    "s7": {
                        "type": "object",
                        "properties": {
                            "rack": {"type": "integer", "minimum": 0},
                            "slot": {"type": "integer", "minimum": 0},
                            "plc_ip": {"type": "string"},
                            "db_no": {"type": "integer", "minimum": 1}
                        },
                        "required": ["rack", "slot", "plc_ip", "db_no"]
                    }
                },
                "required": ["tcp", "modbus", "s7"]
            },
            "timing": {
                "type": "object",
                "properties": {
                    "cycle_budget_ms": {"type": "integer", "minimum": 1},
                    "max_jitter_ms": {"type": "integer", "minimum": 0},
                    "strategy_on_exception": {"type": "string", "enum": ["drop", "retry", "degrade"]}
                },
                "required": ["cycle_budget_ms", "max_jitter_ms", "strategy_on_exception"]
            }
        },
        "required": ["camera", "light", "ai", "comm", "timing"]
    }
    spath.write_text(json.dumps(schema, indent=2))


def default_config_path() -> Path:
    return Path("/workspace/config.json")


# Helper merge functions

def _merge(dst: dict, src: dict) -> dict:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            dst[k] = _merge(dst.get(k, {}), v)
        else:
            dst[k] = v
    return dst


def _dataclass_from_dict(cls, data: dict):
    if cls is Roi:
        return Roi(**{**asdict(Roi()), **data})
    if cls is Trigger:
        return Trigger(**{**asdict(Trigger()), **data})
    if cls is CameraConfig:
        roi = _dataclass_from_dict(Roi, data.get("roi", {}))
        trig = _dataclass_from_dict(Trigger, data.get("trigger", {}))
        base = asdict(CameraConfig())
        base.update({k: v for k, v in data.items() if k not in ("roi", "trigger")})
        return CameraConfig(**base, roi=roi, trigger=trig)
    if cls is LightChannel:
        return LightChannel(**{**asdict(LightChannel()), **data})
    if cls is LightConfig:
        channels = [
            _dataclass_from_dict(LightChannel, c) for c in data.get("channels", [asdict(LightChannel())])
        ]
        base = asdict(LightConfig())
        base.update({k: v for k, v in data.items() if k != "channels"})
        return LightConfig(**base, channels=channels)
    if cls is AiConfig:
        return AiConfig(**{**asdict(AiConfig()), **data})
    if cls is TcpCommConfig:
        return TcpCommConfig(**{**asdict(TcpCommConfig()), **data})
    if cls is ModbusConfig:
        return ModbusConfig(**{**asdict(ModbusConfig()), **data})
    if cls is S7Config:
        return S7Config(**{**asdict(S7Config()), **data})
    if cls is CommConfig:
        tcp = _dataclass_from_dict(TcpCommConfig, data.get("tcp", {}))
        modbus = _dataclass_from_dict(ModbusConfig, data.get("modbus", {}))
        s7 = _dataclass_from_dict(S7Config, data.get("s7", {}))
        base = asdict(CommConfig())
        base.update({k: v for k, v in data.items() if k not in ("tcp", "modbus", "s7")})
        return CommConfig(**base, tcp=tcp, modbus=modbus, s7=s7)
    if cls is TimingConfig:
        return TimingConfig(**{**asdict(TimingConfig()), **data})
    if cls is AppConfig:
        base = asdict(AppConfig())
        base.update({k: v for k, v in data.items() if k not in ("camera", "light", "ai", "comm", "timing")})
        return AppConfig(
            camera=_dataclass_from_dict(CameraConfig, data.get("camera", {})),
            light=_dataclass_from_dict(LightConfig, data.get("light", {})),
            ai=_dataclass_from_dict(AiConfig, data.get("ai", {})),
            comm=_dataclass_from_dict(CommConfig, data.get("comm", {})),
            timing=_dataclass_from_dict(TimingConfig, data.get("timing", {})),
        )
    raise TypeError(f"Unsupported dataclass: {cls}")


def load_config(path: Optional[Path] = None) -> AppConfig:
    cfg_path = path or default_config_path()
    if not cfg_path.exists():
        cfg_path.write_text(json.dumps(asdict(DEFAULT_CONFIG), indent=2))
        write_schema()
        return DEFAULT_CONFIG
    try:
        raw = json.loads(cfg_path.read_text())
        if not isinstance(raw, dict):
            return DEFAULT_CONFIG
        return _dataclass_from_dict(AppConfig, raw)
    except Exception:
        return DEFAULT_CONFIG


class HotReloader:
    def __init__(self, path: Path, on_update: Callable[[AppConfig], None], poll_ms: int = 100):
        self._path = path
        self._on_update = on_update
        self._poll_ms = poll_ms
        self._stop = threading.Event()
        self._last_mtime: float = 0.0
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="config-hot-reloader", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self._path.exists():
                    mtime = self._path.stat().st_mtime
                    if mtime != self._last_mtime:
                        self._last_mtime = mtime
                        cfg = load_config(self._path)
                        self._on_update(cfg)
                time.sleep(self._poll_ms / 1000.0)
            except Exception:
                time.sleep(self._poll_ms / 1000.0)