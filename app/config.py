import json
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field, ValidationError


class RoiConfig(BaseModel):
    x: int = 0
    y: int = 0
    w: int = 1280
    h: int = 1024


class TriggerConfig(BaseModel):
    mode: str = Field(default="Software", pattern=r"^(Software|External)$")


class CameraConfig(BaseModel):
    interface: str = Field(default="GigE", pattern=r"^(GigE|USB)$")
    ip: Optional[str] = None
    exposure_us: int = 8000
    gain_db: float = 6.0
    pixel_format: str = "Mono8"
    roi: RoiConfig = RoiConfig()
    trigger: TriggerConfig = TriggerConfig()
    heartbeat_ms: int = 1000


class LightChannelConfig(BaseModel):
    ch: int
    intensity: int = Field(ge=0, le=100, default=60)
    pulse_us: int = 5000


class LightConfig(BaseModel):
    endpoint: str = "tcp://127.0.0.1:4000"
    channels: list[LightChannelConfig] = Field(default_factory=lambda: [LightChannelConfig(ch=1)])


class AIConfig(BaseModel):
    threshold: float = 0.65
    low_conf_threshold: float = 0.55
    timeout_ms: int = 300
    retries: int = 1
    hysteresis_margin: float = 0.05


class TcpConfig(BaseModel):
    mode: str = Field(default="server", pattern=r"^(server|client)$")
    bind: Optional[str] = "0.0.0.0:5001"
    target: Optional[str] = None


class ModbusConfig(BaseModel):
    role: str = Field(default="server", pattern=r"^(server)$")
    port: int = 502


class S7Config(BaseModel):
    rack: int = 0
    slot: int = 1
    plc_ip: str = "192.168.1.30"
    db_no: int = 10


class CommConfig(BaseModel):
    tcp: TcpConfig = TcpConfig()
    modbus: ModbusConfig = ModbusConfig()
    s7: S7Config = S7Config()


class TimingConfig(BaseModel):
    cycle_budget_ms: int = 120
    max_jitter_ms: int = 20


class AppConfig(BaseModel):
    camera: CameraConfig = CameraConfig()
    light: LightConfig = LightConfig()
    ai: AIConfig = AIConfig()
    comm: CommConfig = CommConfig()
    timing: TimingConfig = TimingConfig()


class ConfigManager:
    def __init__(self, config_path: str, schema_path: Optional[str] = None):
        self._lock = threading.RLock()
        self._path = Path(config_path)
        self._schema_path = Path(schema_path) if schema_path else None
        self._config: AppConfig = AppConfig()
        self._schema: Optional[Dict[str, Any]] = None
        if self._schema_path and self._schema_path.exists():
            self._schema = json.loads(self._schema_path.read_text(encoding="utf-8"))
        self.load()

    def load(self) -> None:
        with self._lock:
            if self._path.exists():
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if self._schema:
                    Draft202012Validator(self._schema).validate(data)
                self._config = AppConfig.model_validate(data)
            else:
                self.persist()

    def persist(self) -> None:
        with self._lock:
            data = self._config.model_dump()
            self._path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get(self) -> AppConfig:
        with self._lock:
            return self._config

    def update(self, new_cfg: Dict[str, Any]) -> AppConfig:
        with self._lock:
            try:
                if self._schema:
                    Draft202012Validator(self._schema).validate(new_cfg)
                self._config = AppConfig.model_validate(new_cfg)
                self.persist()
                return self._config
            except ValidationError as e:
                raise

