"""When the engine sends the screen. Sending stops the main loop for a few ms, so while the beat plays it should
happen right after a step fires, and never wait longer than SCREEN_LATE_MS."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
from box import engine as enginemod  # noqa: E402


def watch_steps(box):
    """Record the engine time of every tick where a step fired."""
    steps = []
    play = box.engine._play_beat_sounds

    def recording(now):
        fired = play(now)
        if fired:
            steps.append(now)
        return fired

    box.engine._play_beat_sounds = recording
    return steps


class ScreenTimingTests(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.box.display.clock = self.box.now_ms
        self.box.run(2)                                  # past the splash
        self.box.display.refreshes = []

    def tearDown(self):
        self.box.close()

    def test_stopped_changes_are_sent_promptly(self):
        self.box.engine.screen_text("HELLO", 1)
        asked = self.box.now_ms()
        self.box.run(0.3)
        self.assertTrue(self.box.display.refreshes)
        self.assertLessEqual(self.box.display.refreshes[0] - asked, enginemod.SCREEN_MS + 10)
        self.assertFalse(self.box.display.dirty)

    def test_nothing_changed_sends_nothing(self):
        self.box.run(1)
        self.assertEqual(self.box.display.refreshes, [])

    def test_playing_sends_on_steps(self):
        steps = watch_steps(self.box)
        self.box.engine.beat.tempo = 120                 # a step every 125 ms
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(2)
        sent = self.box.display.refreshes
        self.assertGreaterEqual(len(sent), 15)           # the playhead moves every step, so nearly every step sends
        for t in sent:
            self.assertIn(t, steps, "screen sent at %d ms, not on a step" % t)

    def test_slow_beat_never_waits_too_long(self):
        steps = watch_steps(self.box)
        self.box.engine.beat.tempo = 40                  # a step every 375 ms
        self.box.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        self.box.display.refreshes = []
        self.box.engine.screen_text("TURNED", 1)         # like a knob turn between steps
        asked = self.box.now_ms()
        self.box.run(0.4)
        first = self.box.display.refreshes[0]
        self.assertLessEqual(first - asked, enginemod.SCREEN_MS + enginemod.SCREEN_LATE_MS + 10)
        self.assertTrue(steps)


if __name__ == "__main__":
    unittest.main()
