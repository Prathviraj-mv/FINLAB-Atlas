"""Regression checks for the Python tracking stream; no hardware is opened."""

import unittest
from threading import Event, Thread
from unittest.mock import patch

import read_mpu_com7 as bridge


class RecordingPort:
    def __init__(self):
        self.writes = []

    def write(self, data):
        self.writes.append(data)
        return len(data)


class VisionStreamTests(unittest.TestCase):
    def setUp(self):
        self.feed = bridge.LiveFeed("TEST")
        self.port = RecordingPort()
        self.feed.attach_serial(self.port)
        self.clock = patch.object(bridge, "monotonic", return_value=10.0)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_repeats_target_without_new_http_updates(self):
        self.feed.send_command_nowait("VISION 1.000 -2.000")
        for index in range(8):
            self.now.return_value = 10 + index * bridge.VISION_INTERVAL
            self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION 1.000 -2.000\n"] * 8)

    def test_replaces_target_without_replaying_queued_positions(self):
        for pitch in range(10):
            self.feed.send_command_nowait(f"VISION {pitch}.000 0.000")
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION 9.000 0.000\n"])

    def test_browser_timeout_holds_last_output_without_sending_off(self):
        self.feed.send_command_nowait("VISION 1.000 2.000")
        self.now.return_value = 10.4
        self.feed.send_command_nowait("VISION 3.000 4.000")
        self.now.return_value = 10.6
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION 3.000 4.000\n"])
        self.now.return_value = 10.91
        self.feed.write_vision()
        self.feed.write_vision()
        self.now.return_value = 60.0
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION 3.000 4.000\n"] * 4)
        self.assertTrue(self.feed.vision_holding)

    def test_hold_freezes_last_sent_output_instead_of_finishing_the_old_move(self):
        self.feed.send_command_nowait("VISION 0.000 0.000")
        self.feed.write_vision()
        self.feed.send_command_nowait("VISION 10.000 -10.000")
        self.now.return_value = 10.02
        self.feed.write_vision()
        held = self.port.writes[-1]
        self.assertNotEqual(held, b"VISION 10.000 -10.000\n")
        self.feed.send_command_nowait(bridge.command_from({"action": "vision_hold"}))
        for timestamp in (10.04, 10.2, 11, 30, 100):
            self.now.return_value = timestamp
            self.feed.write_vision()
        self.assertEqual(self.port.writes[1:], [held] * 6)
        self.assertNotIn(b"VISION HOLD\n", self.port.writes)
        self.assertNotIn(b"VISION OFF\n", self.port.writes)

    def test_timeout_also_freezes_a_move_midway_and_reacquires_smoothly(self):
        self.feed.send_command_nowait("VISION 0.000 0.000")
        self.feed.write_vision()
        self.feed.send_command_nowait("VISION 10.000 -10.000")
        self.now.return_value = 10.02
        self.feed.write_vision()
        held = self.port.writes[-1]
        self.now.return_value = 11.0
        self.feed.write_vision()
        self.assertEqual(self.port.writes[-1], held)
        self.feed.send_command_nowait("VISION -10.000 10.000")
        self.now.return_value = 11.02
        self.feed.write_vision()
        self.assertFalse(self.feed.vision_holding)
        previous_pitch = float(held.split()[1])
        new_pitch = float(self.port.writes[-1].split()[1])
        self.assertLess(new_pitch, previous_pitch)
        self.assertLessEqual(previous_pitch - new_pitch, bridge.VISION_MAX_SPEED * .02)
        self.assertNotIn(b"VISION OFF\n", self.port.writes)

    def test_hold_before_first_detection_does_not_invent_a_zero_target(self):
        self.feed.send_command_nowait("VISION HOLD")
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [])

    def test_old_browser_vision_off_requests_hold_instead_of_resetting(self):
        self.feed.send_command_nowait("VISION 7.000 -4.000")
        self.feed.write_vision()
        command = bridge.command_from({"action": "vision_off"})
        self.assertEqual(command, "VISION HOLD")
        self.feed.send_command_nowait(command)
        self.now.return_value = 20.0
        self.feed.write_vision()
        self.assertTrue(self.feed.vision_holding)
        self.assertEqual(self.port.writes, [b"VISION 7.000 -4.000\n"] * 2)

    def test_stop_clears_target_before_next_writer_tick(self):
        self.feed.send_command_nowait("VISION 1.000 2.000")
        self.feed.write_vision()
        self.feed.send_command_nowait("VISION OFF")
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION 1.000 2.000\n", b"VISION OFF\n"])

    def test_disconnect_does_not_resume_old_target_on_reconnect(self):
        self.feed.send_command_nowait("VISION 1.000 2.000")
        self.feed.detach_serial(self.port)
        self.feed.attach_serial(self.port)
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [])

    def test_manual_mode_takes_over_without_old_tracking_reappearing(self):
        self.feed.send_command_nowait("VISION 1.000 2.000")
        write = self.port.write

        def acknowledge(data):
            write(data)
            self.feed.accept_reply(data.decode("ascii").strip())
            return len(data)

        with patch.object(self.port, "write", side_effect=acknowledge):
            self.assertEqual(self.feed.send_command("MODE BENCH"), "MODE BENCH")
        self.feed.write_vision()
        self.assertEqual(self.port.writes, [b"VISION OFF\n", b"MODE BENCH\n"])

    def test_imu_echo_cannot_cancel_active_tracking_or_held_output(self):
        self.feed.send_command_nowait("VISION 7.000 -4.000")
        self.feed.write_vision()
        write = self.port.write

        def acknowledge(data):
            write(data)
            self.feed.accept_reply(data.decode("ascii").strip())
            return len(data)

        with patch.object(self.port, "write", side_effect=acknowledge):
            for holding in (False, True):
                if holding:
                    self.feed.send_command_nowait("VISION HOLD")
                for index in range(20):
                    command = "TILT 0.000 0.000" if index % 2 == 0 else "ANGLES 0.000 0.000"
                    self.assertEqual(self.feed.send_command(command), command)
                    self.now.return_value += bridge.VISION_INTERVAL
                    self.feed.write_vision()
                    self.assertEqual(self.port.writes[-1], b"VISION 7.000 -4.000\n")
                    self.assertEqual(self.feed.vision_holding, holding)
        self.assertNotIn(b"VISION OFF\n", self.port.writes)

    def test_other_nowait_commands_still_write_immediately(self):
        self.feed.send_command_nowait("CENTER")
        self.assertEqual(self.port.writes, [b"CENTER\n"])

    def test_tracking_does_not_wait_for_manual_command_ack_lock(self):
        completed = Event()

        def send():
            self.feed.send_command_nowait("VISION 1.000 2.000")
            self.feed.write_vision()
            completed.set()

        with self.feed.command_lock:
            thread = Thread(target=send, daemon=True)
            thread.start()
            finished = completed.wait(0.5)
        thread.join(timeout=1)
        self.assertTrue(finished, "Tracking blocked behind a manual acknowledgement")
        self.assertEqual(self.port.writes, [b"VISION 1.000 2.000\n"])

    def test_writer_runs_on_its_own_clock(self):
        stop = Event()
        timestamps = []
        clock_value = 10.0

        def wait(delay):
            nonlocal clock_value
            timestamps.append(clock_value)
            self.assertAlmostEqual(delay, bridge.VISION_INTERVAL)
            clock_value += delay
            self.now.return_value = clock_value
            if len(timestamps) == 6:
                stop.set()

        self.feed.send_command_nowait("VISION 1.000 2.000")
        with patch.object(stop, "wait", side_effect=wait):
            bridge.forward_vision(self.feed, stop)
        self.assertEqual(len(self.port.writes), 6)
        self.assertAlmostEqual(timestamps[-1] - timestamps[0], 5 * bridge.VISION_INTERVAL)

    def test_new_target_eases_into_serial_output_without_changing_stream_rate(self):
        self.feed.send_command_nowait("VISION 0.000 0.000")
        self.feed.write_vision()
        self.feed.send_command_nowait("VISION 10.000 -5.000")
        for index in range(1, 21):
            self.now.return_value = 10 + index * bridge.VISION_INTERVAL
            self.feed.write_vision()
        angles = [tuple(map(float, data.decode().split()[1:])) for data in self.port.writes]
        self.assertEqual(len(angles), 21)
        self.assertGreater(angles[1][0], 0)
        self.assertLess(angles[1][0], 2)
        for previous, current in zip(angles, angles[1:]):
            self.assertLessEqual(previous[0], current[0])
            self.assertLessEqual(current[0], 10)
            self.assertGreaterEqual(previous[1], current[1])
            self.assertGreaterEqual(current[1], -5)
        self.assertAlmostEqual(angles[-1][0], 10, delta=0.1)
        self.assertAlmostEqual(angles[-1][1], -5, delta=0.05)

    def test_large_target_changes_have_bounded_angle_steps(self):
        smoother = bridge.VisionSmoother()
        previous = smoother.update((0.0, 0.0), 0.0)
        for index in range(1, 101):
            now = index * bridge.VISION_INTERVAL
            target = (80.0, -80.0) if now < 1 else (-80.0, 80.0)
            current = smoother.update(target, now)
            for before, after in zip(previous, current):
                self.assertLessEqual(abs(after - before), bridge.VISION_MAX_SPEED * bridge.VISION_INTERVAL + 1e-9)
            previous = current

    def test_expired_or_stopped_targets_do_not_leak_filter_history_into_restart(self):
        self.feed.send_command_nowait("VISION 10.000 10.000")
        self.feed.write_vision()
        self.feed.send_command_nowait("VISION OFF")
        self.now.return_value = 11.0
        self.feed.send_command_nowait("VISION -10.000 -10.000")
        self.feed.write_vision()
        self.assertEqual(self.port.writes[-1], b"VISION -10.000 -10.000\n")


if __name__ == "__main__":
    unittest.main()
