from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import cv2
import numpy as np


@dataclass
class PreprocessParams:
    denoise_ksize: int = 3
    equalize: bool = True
    roi: Tuple[int, int, int, int] = (0, 0, 1280, 1024)
    undistort: bool = False
    perspective: bool = False


class Preprocessor:
    def __init__(self, params: PreprocessParams) -> None:
        self.params = params

    def run(self, image: np.ndarray) -> np.ndarray:
        proc = image.copy()
        x, y, w, h = self.params.roi
        x = max(0, x)
        y = max(0, y)
        w = min(proc.shape[1] - x, w)
        h = min(proc.shape[0] - y, h)
        proc = proc[y : y + h, x : x + w]
        if self.params.denoise_ksize > 1:
            k = self.params.denoise_ksize
            if k % 2 == 0:
                k += 1
            proc = cv2.GaussianBlur(proc, (k, k), 0)
        if self.params.equalize:
            if len(proc.shape) == 2:
                proc = cv2.equalizeHist(proc)
            else:
                proc = cv2.cvtColor(proc, cv2.COLOR_BGR2YCrCb)
                proc[:, :, 0] = cv2.equalizeHist(proc[:, :, 0])
                proc = cv2.cvtColor(proc, cv2.COLOR_YCrCb2BGR)
        return proc


def draw_overlay(image: np.ndarray, *, roi: Tuple[int, int, int, int], text: str | None = None) -> np.ndarray:
    vis = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if len(image.shape) == 2 else image.copy()
    x, y, w, h = roi
    cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 255, 0), 2)
    if text:
        cv2.putText(vis, text, (x + 10, y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
    return vis
