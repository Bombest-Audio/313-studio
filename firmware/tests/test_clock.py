import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CIRCUITPY", "lib"))

from box.clock import PERIOD, make_clock  # noqa: E402

BOOT_TICKS = 0x1FFF0000      # what supervisor.ticks_ms() returns at power-on: it wraps ~65 s later


class FakeTicks:
    def __init__(self, start):
        self.ms = start

    def __call__(self):
        return self.ms % PERIOD

    def advance(self, ms):
        self.ms += ms


class ClockTest(unittest.TestCase):
    def test_starts_at_zero(self):
        ticks = FakeTicks(BOOT_TICKS + 1234)
        now = make_clock(ticks)
        self.assertEqual(now(), 0)
        ticks.advance(50)
        self.assertEqual(now(), 50)

    def test_keeps_counting_through_the_65_second_wrap(self):
        ticks = FakeTicks(BOOT_TICKS)
        now = make_clock(ticks)
        times = []
        for _ in range(200):            # 200 s in 1 s steps: crosses the first wrap at ~65.5 s
            ticks.advance(1000)
            times.append(now())
        self.assertEqual(times, [1000 * (i + 1) for i in range(200)])

    def test_survives_many_wraps(self):
        ticks = FakeTicks(BOOT_TICKS)
        now = make_clock(ticks)
        step = PERIOD // 3              # still called well inside each wrap period
        for i in range(1, 10):
            ticks.advance(step)
            self.assertEqual(now(), step * i)

    def test_small_int_range_for_twelve_days(self):
        ticks = FakeTicks(BOOT_TICKS)
        now = make_clock(ticks)
        day = 24 * 60 * 60 * 1000
        for _ in range(12):
            ticks.advance(day // 2)
            ticks.advance(day // 2)
            now()                       # called at least every half day, as the main loop would
        self.assertLess(now(), 1 << 30)  # CircuitPython small ints go up to 2**30 - 1

    def test_same_tick_twice_does_not_move(self):
        ticks = FakeTicks(BOOT_TICKS)
        now = make_clock(ticks)
        ticks.advance(10)
        self.assertEqual(now(), now())


if __name__ == "__main__":
    unittest.main()
