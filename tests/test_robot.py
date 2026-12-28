#!/usr/bin/env python3
"""Unit tests for the Robot class.

No hardware needed: fake servos remember the last angle they were given.

    python3 -m unittest tests.test_robot -v
"""

import unittest
from unittest.mock import patch

import robot_hat.robot as robot


class FakeServo:
    def __init__(self, pin):
        self.last = None

    def angle(self, angle):
        self.last = angle


class FakeDB:
    def __init__(self, *args, **kwargs):
        pass

    def get(self, name, default_value=None):
        return default_value


class RobotTest(unittest.TestCase):
    def setUp(self):
        for name, fake in (("Servo", FakeServo), ("fileDB", FakeDB)):
            p = patch.object(robot, name, fake)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(robot.time, "sleep", lambda seconds: None)
        p.start()
        self.addCleanup(p.stop)
        self.robot = robot.Robot([0, 1, 2])

    def angles(self):
        return [round(servo.last, 6) for servo in self.robot.servo_list]

    def test_calibration_goes_home_every_time(self):
        for _ in range(2):
            self.robot.calibration()
            self.assertEqual(self.angles(), [0, 0, 0])
            self.robot.servo_move([30, -20, 10], speed=100)
            self.assertEqual(self.angles(), [30, -20, 10])

    def test_reset_does_not_change_the_list_of_the_caller(self):
        stand = [10, 20, 30]
        self.robot.reset(stand)
        self.robot.servo_move([0, 0, 0], speed=100)
        self.assertEqual(stand, [10, 20, 30])
        self.robot.reset(stand)
        self.assertEqual(self.angles(), [10, 20, 30])


if __name__ == "__main__":
    unittest.main()
