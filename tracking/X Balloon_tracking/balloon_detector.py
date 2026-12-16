from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from config import AppConfig


@dataclass(frozen=True)
class BalloonDetection:
    center: tuple[float, float]
    radius: float
    area: float
    circularity: float


class BalloonDetector:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        self._previous: BalloonDetection | None = None
        self._misses = 0

    def detect(self, frame: np.ndarray) -> BalloonDetection | None:
        blurred = cv2.GaussianBlur(frame, (5, 5), 0)
        hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
        # One sky-blue band: OpenCV hue values use 0..180 (sky blue is typically around 95..105).
        hsv_mask = cv2.inRange(hsv, np.array((80, 40, 45)), np.array((115, 255, 255)))
        # Require blue to dominate the other channels. This rejects grey, white and most teal reflections.
        blue, green, red = cv2.split(blurred)
        sky_blue = ((blue.astype(np.int16) > 65) &
                    (blue.astype(np.int16) > green.astype(np.int16) + 8) &
                    (blue.astype(np.int16) > red.astype(np.int16) + 25)).astype(np.uint8) * 255
        mask = cv2.bitwise_and(hsv_mask, sky_blue)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel, iterations=3)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[BalloonDetection] = []
        for contour in contours:
            area = float(cv2.contourArea(contour))
            if area < self.config.min_area_px:
                continue
            perimeter = float(cv2.arcLength(contour, True))
            circularity = 4.0 * np.pi * area / (perimeter * perimeter) if perimeter > 0 else 0.0
            if circularity < self.config.min_circularity:
                continue
            # Area centroid is less sensitive to a thin reflection or balloon string.
            moments = cv2.moments(contour)
            x, y = moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]
            radius = float(np.sqrt(area / np.pi))
            if radius < 4.0:
                continue
            candidate = BalloonDetection((float(x), float(y)), float(radius), area, float(circularity))
            candidates.append(candidate)
        best = None
        if self._previous is not None:
            previous = self._previous
            gate = max(24.0 * frame.shape[1] / 320.0, previous.radius * 1.6)
            nearby = [candidate for candidate in candidates
                      if np.linalg.norm(np.subtract(candidate.center, previous.center)) < gate
                      and .25 <= candidate.area / previous.area <= 4.0]
            best = min(nearby, key=lambda candidate: np.linalg.norm(np.subtract(candidate.center, previous.center)), default=None)
        else:
            best = max(candidates, key=lambda candidate: candidate.area, default=None)
        if best is not None:
            self._previous, self._misses = best, 0
        else:
            self._misses += 1
            if self._misses > self.config.max_lost_frames:
                self._previous = None
        return best
