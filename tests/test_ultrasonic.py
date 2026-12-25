#!/usr/bin/env python3
"""Unit tests for the Ultrasonic driver (robot-hat issue #26).

No hardware needed: a fake clock and fake pins simulate the echo waveform.

    python3 -m unittest tests.test_ultrasonic -v

Semantics under test (2.5.x API: _read() / read(times)):
    -1  NO_ECHO  no echo came back within ``timeout`` (out of range)
    -2  ERROR    echo line stuck high before the trigger, or pulse too short
"""

import unittest
from unittest.mock import patch

import robot_hat.modules as modules
from robot_hat.modules import Ultrasonic

TICK = 0.00001  # simulated time a busy-wait poll costs


class FakeClock:
    """Stands in for the module's ``time`` object."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += TICK
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class SimulatedSensor:
    """Echo waveform of an HC-SR04.

    width: how long echo stays high after the rising edge (seconds);
           None = the line never rises (no echo at all).
    rise_delay: time from the trigger to the rising edge.
    stuck_high: echo line permanently high.
    """

    def __init__(self, clock, width=None, rise_delay=0.0002, stuck_high=False):
        self.clock = clock
        self.width = width
        self.rise_delay = rise_delay
        self.stuck_high = stuck_high
        self.triggered_at = None

    def trigger(self):
        self.triggered_at = self.clock.now

    def level(self):
        if self.stuck_high:
            return 1
        if self.triggered_at is None or self.width is None:
            return 0
        dt = self.clock.now - self.triggered_at
        return 1 if self.rise_delay <= dt < self.rise_delay + self.width else 0


def make_pin_class(sensor):
    class FakePin:
        IN = 0
        PULL_DOWN = 0

        def __init__(self, pin_num, mode=None, pull=None):
            self._pin_num = pin_num
            self.mode = mode
            self.pull = pull

        def close(self):
            pass

        def off(self):
            pass

        def on(self):
            if self._pin_num == 27:  # trig (echo is 22)
                sensor.trigger()

        def value(self):
            return sensor.level()

    return FakePin


class UltrasonicTest(unittest.TestCase):
    def make(self, **kwargs):
        self.clock = FakeClock()
        self.sensor = SimulatedSensor(self.clock, **kwargs)
        fake_pin = make_pin_class(self.sensor)
        p_pin = patch.object(modules, "Pin", fake_pin)
        p_time = patch.object(modules, "time", self.clock)
        p_pin.start()
        p_time.start()

        def stop():
            p_time.stop()
            p_pin.stop()

        self.addCleanup(stop)
        return Ultrasonic(fake_pin(27), fake_pin(22))

    def test_no_echo_returns_no_echo(self):
        u = self.make(width=None)
        self.assertEqual(u._read(), Ultrasonic.NO_ECHO)

    def test_valid_echo_is_converted_to_cm(self):
        u = self.make(width=0.001)  # 1 ms -> ~17.2 cm
        self.assertAlmostEqual(u._read(), 17.17, delta=0.1)

    def test_previous_no_object_pulse_does_not_leak_into_next_reading(self):
        # A ping without a reply leaves echo high for ~38 ms. The old code
        # returned -1 for the first read, then -2 on the immediate retry
        # (pulse_start stayed 0). Now every read is NO_ECHO (-1).
        u = self.make(width=0.038)
        self.assertEqual([u._read(), u._read(), u._read()],
                         [Ultrasonic.NO_ECHO] * 3)

    def test_echo_stuck_high_is_an_error(self):
        u = self.make(stuck_high=True)
        self.assertEqual(u._read(), Ultrasonic.ERROR)

    def test_too_short_pulse_is_an_error(self):
        u = self.make(width=0.00003, rise_delay=0.0)
        self.assertEqual(u._read(), Ultrasonic.ERROR)

    def test_read_retries_on_error_and_returns_distance(self):
        # Old read(): "if a != -1: return a" handed the -2 straight to the
        # caller. Now any negative value is retried.
        u = self.make(width=None)
        with patch.object(u, "_read", side_effect=[-2, 12.34]):
            self.assertEqual(u.read(3), 12.34)

    def test_read_returns_no_echo_when_all_attempts_fail(self):
        u = self.make(width=None)
        with patch.object(u, "_read", side_effect=[-2, -1, -2]):
            self.assertEqual(u.read(3), Ultrasonic.NO_ECHO)


if __name__ == "__main__":
    unittest.main()
