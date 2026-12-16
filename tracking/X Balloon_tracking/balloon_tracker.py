from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from balloon_detector import BalloonDetection
from config import AppConfig


@dataclass(frozen=True)
class TrackingResult:
    detected: bool
    center: tuple[float, float] | None
    radius: float
    status: str
    lost_frames: int
    velocity_px_s: tuple[float, float] = (0.0, 0.0)
    predicted_path: tuple[tuple[float, float], ...] = ()
    motion_source: str = "NONE"


class BalloonTracker:
    """Time-based smoothing with a small deadband; only real detections are valid."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.reset()

    def reset(self) -> None:
        self._smoothed_center: tuple[float, float] | None = None
        self._smoothed_radius = 0.0
        self._lost_frames = 0
        self._last_raw_center: tuple[float, float] | None = None
        self._last_time: float | None = None
        self._velocity = np.zeros(2, dtype=np.float32)

    def update(self, detection: BalloonDetection | None, gray: np.ndarray, timestamp: float) -> TrackingResult:
        if self._last_time is not None and timestamp - self._last_time > .25:
            self.reset()
        if detection is not None and self._smoothed_center is not None:
            jump = math.dist(detection.center, self._last_raw_center)
            if jump > self.config.max_position_jump_px:
                # Treat an implausible jump as a non-detection rather than switching to another blue object.
                detection = None
        if detection is None:
            self._lost_frames += 1
            if self._lost_frames <= self.config.max_lost_frames and self._smoothed_center is not None:
                return TrackingResult(False, self._smoothed_center, self._smoothed_radius, "LOST", self._lost_frames)
            lost_frames = self._lost_frames
            self.reset()
            return TrackingResult(False, None, 0.0, "SEARCHING", lost_frames)

        self._lost_frames = 0
        dt = min(.1, max(timestamp - self._last_time, 1e-3)) if self._last_time is not None else 0.0
        previous_center = self._smoothed_center
        if self._smoothed_center is None:
            self._smoothed_center = detection.center
            self._smoothed_radius = detection.radius
        else:
            scale = gray.shape[1] / 320.0
            distance = math.dist(detection.center, self._smoothed_center)
            tau = .14 - .085 * min(1.0, distance / (20.0 * scale))
            # Keep the configured alpha as a response-speed adjustment (default .35).
            tau *= .35 / max(.01, self.config.smoothing_alpha)
            a = (1.0 - math.exp(-dt / tau)) * max(0.0, 1.0 - .8 * scale / max(distance, .8 * scale))
            x = a * detection.center[0] + (1.0 - a) * self._smoothed_center[0]
            y = a * detection.center[1] + (1.0 - a) * self._smoothed_center[1]
            self._smoothed_center = (x, y)
            self._smoothed_radius = a * detection.radius + (1.0 - a) * self._smoothed_radius
        if previous_center is not None and dt > 0:
            motion = (np.asarray(self._smoothed_center) - np.asarray(previous_center)) / dt
            weight = 1.0 - math.exp(-dt / .12)
            self._velocity += weight * (motion - self._velocity)
        self._last_raw_center, self._last_time = detection.center, timestamp
        return TrackingResult(True, self._smoothed_center, self._smoothed_radius, "TRACKING", 0,
                              (float(self._velocity[0]), float(self._velocity[1])), (), "FILTERED CENTER")
