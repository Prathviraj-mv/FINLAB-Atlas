from __future__ import annotations

import sys
import time

import cv2
from PySide6.QtCore import QThread, Signal

from balloon_detector import BalloonDetector
from balloon_tracker import BalloonTracker, TrackingResult
from config import AppConfig


class CameraWorker(QThread):
    frame_ready = Signal(object, object, float)  # ndarray, TrackingResult, FPS
    status_changed = Signal(str)
    camera_error = Signal(str)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config

    def stop(self) -> None:
        self.requestInterruption()
        self.wait(2000)

    def run(self) -> None:
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        capture = cv2.VideoCapture(self.config.camera_index, backend)
        if not capture.isOpened() and backend != cv2.CAP_ANY:
            capture.release()
            capture = cv2.VideoCapture(self.config.camera_index, cv2.CAP_ANY)
        if not capture.isOpened():
            self.camera_error.emit(f"Unable to open camera index {self.config.camera_index}.")
            return
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        capture.set(cv2.CAP_PROP_FPS, self.config.fps)
        detector, tracker = BalloonDetector(self.config), BalloonTracker(self.config)
        last_time = time.perf_counter()
        fps = 0.0
        self.status_changed.emit(f"Camera {self.config.camera_index} active")
        try:
            while not self.isInterruptionRequested():
                ok, frame = capture.read()
                if not ok or frame is None:
                    self.camera_error.emit("Camera frame read failed. Tracking stopped.")
                    break
                # Flip before any processing: display and all tracking coordinates are mirrored together.
                frame = cv2.flip(frame, 1)
                now = time.perf_counter()
                elapsed = max(now - last_time, 1e-6)
                last_time = now
                fps = 0.15 * (1.0 / elapsed) + 0.85 * fps if fps else 1.0 / elapsed
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                tracking = tracker.update(detector.detect(frame), gray, now)
                self.frame_ready.emit(frame, tracking, fps)
        finally:
            capture.release()
            self.status_changed.emit("Camera stopped")
