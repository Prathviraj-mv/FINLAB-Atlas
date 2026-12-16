"""Run the desktop tracker's image analysis for the local browser preview."""

import re
import sys
from threading import Lock
from time import monotonic


class BalloonPreview:
    def __init__(self, folder):
        self.folder = folder
        self.lock = Lock()
        self.sessions = {}

    def frame(self, session, jpeg):
        import cv2
        import numpy as np

        if not re.fullmatch(r"[a-f0-9-]{36}", session):
            raise ValueError("Invalid preview session")
        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None or frame.shape[0] * frame.shape[1] > 1280 * 720:
            raise ValueError("Invalid camera frame")
        with self.lock:
            # Imports are lazy so COM7 works independently of the vision packages.
            folder = str(self.folder)
            if folder not in sys.path:
                sys.path.append(folder)
            from balloon_detector import BalloonDetector
            from balloon_tracker import BalloonTracker
            from config import DEFAULT_CONFIG
            from offset_calculator import OffsetCalculator

            now = monotonic()
            self.sessions = {key: value for key, value in self.sessions.items() if now - value[0] < 15}
            previous = self.sessions.get(session)
            if previous:
                _, detector, tracker = previous
            else:
                if len(self.sessions) >= 4:
                    raise ValueError("Close an unused tracking tab and retry")
                detector = BalloonDetector(DEFAULT_CONFIG)
                tracker = BalloonTracker(DEFAULT_CONFIG)
            self.sessions[session] = (now, detector, tracker)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            result = tracker.update(detector.detect(frame), gray, now)
            offset = OffsetCalculator(DEFAULT_CONFIG).calculate(frame.shape, result)
        return {
            "status": result.status,
            "source": result.motion_source,
            "center": result.center,
            "radius": result.radius,
            "dx": offset.dx_px if offset.valid else None,
            "dy": offset.dy_px if offset.valid else None,
            "yaw": offset.yaw_deg if offset.valid else None,
            "pitch": offset.pitch_deg if offset.valid else None,
        }
