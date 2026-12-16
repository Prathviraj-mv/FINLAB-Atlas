from __future__ import annotations

from dataclasses import dataclass
import math

from balloon_tracker import TrackingResult
from config import AppConfig


@dataclass(frozen=True)
class OffsetResult:
    valid: bool
    dx_px: float = 0.0
    dy_px: float = 0.0
    horizontal_deg: float = 0.0
    vertical_deg: float = 0.0
    total_deg: float = 0.0
    approximate: bool = True
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0


class OffsetCalculator:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def calculate(self, frame_shape: tuple[int, ...], tracking: TrackingResult) -> OffsetResult:
        if not tracking.detected or tracking.center is None:
            return OffsetResult(False)
        height, width = frame_shape[:2]
        cx, cy = width / 2.0, height / 2.0
        dx, dy = tracking.center[0] - cx, tracking.center[1] - cy
        fx = width / (2.0 * math.tan(math.radians(self.config.horizontal_fov_deg) / 2.0))
        fy = height / (2.0 * math.tan(math.radians(self.config.vertical_fov_deg) / 2.0))
        horizontal = math.degrees(math.atan2(dx, fx))
        vertical = math.degrees(math.atan2(dy, fy))
        return OffsetResult(True, dx, dy, horizontal, vertical, math.hypot(horizontal, vertical), True,
                            horizontal, -vertical)
