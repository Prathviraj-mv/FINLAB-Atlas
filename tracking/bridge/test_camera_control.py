"""Camera servo ownership checks using the existing MODE/SET serial protocol."""

import unittest
from unittest.mock import patch

import read_mpu_com7 as bridge


class CameraControlTests(unittest.TestCase):
    def setUp(self):
        self.feed = bridge.LiveFeed("TEST")
        self.writes = []
        self.now_patch = patch.object(bridge, "monotonic", return_value=10.0)
        self.now = self.now_patch.start()
        self.addCleanup(self.now_patch.stop)
        self.port = unittest.mock.Mock()

        def write(packet):
            self.writes.append(packet)
            for command in packet.decode().splitlines():
                reply = "SET CH" + command[4:] if command.startswith("SET ") else command
                self.feed.accept_reply(reply)
            return len(packet)

        self.port.write.side_effect = write
        self.feed.attach_serial(self.port)
        self.feed.servo_telemetry = "Tilt[deg] roll:25 pitch:-20 | Servo[deg] pin3:98 pin9:89 pin5:82 pin6:91"

    def claim(self):
        self.feed.send_command_nowait("VISION START")

    def test_takes_manual_control_once_and_preserves_last_four_positions(self):
        self.claim()
        expected = b"SET 1 98\nSET 2 89\nSET 3 82\nSET 4 91\n"
        self.assertEqual(self.writes[0], b"MODE BENCH\n" + expected)
        for index in range(1, 10):
            self.now.return_value = 10 + index * 1.0
            self.claim()
            self.feed.write_vision()
        self.assertEqual(self.writes[1:], [expected] * 9)

    def test_camera_output_is_independent_of_changing_mpu_orientation(self):
        self.claim()
        for index in range(1, 51):
            self.now.return_value = 10 + index * .02
            self.feed.servo_telemetry = f"Tilt[deg] roll:{index*5} pitch:{-index*3} | Servo[deg] pin3:90 pin9:90 pin5:90 pin6:90"
            self.feed.send_command_nowait("VISION 10.000 -5.000", camera_only=True)
            self.feed.write_vision()
        expected = b"SET 1 100\nSET 2 85\nSET 3 80\nSET 4 95\n"
        self.assertEqual(self.writes[-1], expected)
        self.assertEqual(sum(packet.count(b"MODE BENCH\n") for packet in self.writes), 1)
        self.assertTrue(all(packet.startswith(b"SET ") for packet in self.writes[1:]))
        self.assertFalse(any(b"VISION" in packet for packet in self.writes))

    def test_loss_and_timeout_hold_physical_servo_commands_not_mpu_offsets(self):
        self.claim()
        self.now.return_value = 10.02
        self.feed.send_command_nowait("VISION -20.000 15.000", camera_only=True)
        self.feed.write_vision()
        held = self.writes[-1]
        self.feed.send_command_nowait("VISION HOLD")
        for timestamp in (10.04, 11, 20, 100):
            self.now.return_value = timestamp
            self.feed.send_command("TILT 0.000 0.000")
            self.feed.write_vision()
            self.assertEqual(self.writes[-1], held)
        self.assertFalse(any(b"VISION OFF" in packet for packet in self.writes))

    def test_explicit_live_mode_restores_existing_live_control(self):
        self.claim()
        self.assertEqual(self.feed.send_command("MODE LIVE"), "MODE LIVE")
        self.assertFalse(self.feed.camera_only)
        count = len(self.writes)
        self.feed.write_vision()
        self.assertEqual(len(self.writes), count)
        self.assertEqual(self.writes[-1], b"MODE LIVE\n")

    def test_camera_mapping_uses_saved_channels_and_keeps_existing_angle_limits(self):
        self.claim()
        for index in range(1, 151):
            self.now.return_value = 10 + index * .02
            self.feed.send_command_nowait("VISION 100.000 -100.000", camera_only=True, channels=(3,1,4,2))
            self.feed.write_vision()
        self.assertEqual(self.writes[-1], b"SET 1 60\nSET 2 120\nSET 3 120\nSET 4 60\n")

    def test_missing_telemetry_does_not_invent_centered_positions(self):
        self.feed.servo_telemetry = None
        with self.assertRaises(bridge.serial.SerialException):
            self.claim()
        self.assertEqual(self.writes, [])
        self.assertFalse(self.feed.camera_only)

    def test_duplicate_channels_are_rejected(self):
        with self.assertRaises(ValueError):
            bridge.tracking_channels_from({"channels": [1,1,3,4]})


if __name__ == "__main__":
    unittest.main()
