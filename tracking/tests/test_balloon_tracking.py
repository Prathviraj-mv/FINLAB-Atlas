import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "X Balloon_tracking"))
from balloon_detector import BalloonDetection, BalloonDetector
from balloon_tracker import BalloonTracker
from config import DEFAULT_CONFIG
from offset_calculator import OffsetCalculator


def detection(x, y=360):
    return BalloonDetection((float(x), float(y)), 40.0, 5000.0, .9)


def frame(blobs):
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    for x, y, radius in blobs:
        cv2.circle(image, (x, y), radius, (235, 170, 70), -1)
    return image


class BalloonTrackingTests(unittest.TestCase):
    def setUp(self):
        self.gray = np.zeros((720, 1280), dtype=np.uint8)

    def test_detector_keeps_target_when_distant_blob_grows(self):
        detector = BalloonDetector(DEFAULT_CONFIG)
        first = detector.detect(frame([(320, 360, 45), (1000, 360, 25)]))
        self.assertAlmostEqual(first.center[0], 320, delta=1)
        second = detector.detect(frame([(324, 360, 45), (1000, 360, 95)]))
        self.assertAlmostEqual(second.center[0], 324, delta=1)

    def test_detector_ignores_distant_blob_until_lock_expires(self):
        detector = BalloonDetector(DEFAULT_CONFIG)
        detector.detect(frame([(320, 360, 45)]))
        other = frame([(1000, 360, 95)])
        for _ in range(DEFAULT_CONFIG.max_lost_frames + 1):
            self.assertIsNone(detector.detect(other))
        self.assertAlmostEqual(detector.detect(other).center[0], 1000, delta=1)

    def test_stationary_jitter_and_moving_response(self):
        tracker = BalloonTracker(DEFAULT_CONFIG)
        tracker.update(detection(400), self.gray, 0)
        xs = [tracker.update(detection(400 + (8 if i % 2 else -8)), self.gray, i / 30).center[0]
              for i in range(1, 91)]
        self.assertLess(max(xs[10:]) - min(xs[10:]), 4)
        for i in range(1, 31):
            result = tracker.update(detection(400 + i * 8), self.gray, 3 + i / 30)
        self.assertGreater(result.center[0], 592)
        self.assertEqual(result.predicted_path, ())

    def test_loss_is_invalid_for_offsets_and_reacquisition_resets_velocity(self):
        tracker = BalloonTracker(DEFAULT_CONFIG)
        original = tracker.update(detection(400), self.gray, 0)
        lost = tracker.update(None, self.gray, .033)
        self.assertFalse(lost.detected)
        self.assertEqual(lost.center, original.center)
        self.assertFalse(OffsetCalculator(DEFAULT_CONFIG).calculate(self.gray.shape, lost).valid)
        expired = tracker.update(None, self.gray, .3)
        self.assertIsNone(expired.center)
        fresh = tracker.update(detection(1100), self.gray, .333)
        self.assertEqual(fresh.center, (1100, 360))
        self.assertEqual(fresh.velocity_px_s, (0.0, 0.0))

    def test_frame_rate_independence(self):
        def run(fps):
            tracker = BalloonTracker(DEFAULT_CONFIG)
            tracker.update(detection(400), self.gray, 0)
            for i in range(1, fps + 1):
                result = tracker.update(detection(400 + 120 * i / fps), self.gray, i / fps)
            return result.center[0]
        self.assertLess(abs(run(15) - run(60)), 8)


if __name__ == "__main__":
    unittest.main()
