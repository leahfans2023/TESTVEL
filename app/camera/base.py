from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple


Image2D = List[List[int]]  # HxW, 0..255


@dataclass
class Frame:
    image: Image2D
    timestamp_ns: int


class Camera:
    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def grab(self, timeout_ms: int) -> Optional[Frame]:
        raise NotImplementedError

    def set_params(self, exposure_us: int, gain_db: float, roi: Tuple[int, int, int, int], pixel_format: str) -> None:
        raise NotImplementedError

    def set_trigger(self, mode: str) -> None:
        raise NotImplementedError

    def health(self) -> dict:
        raise NotImplementedError