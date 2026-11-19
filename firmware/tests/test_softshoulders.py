"""The first box has no shoulder switches. Face-key chords supply SHIFT and LIVE without stealing single keys."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
from box.softshoulders import SoftShoulders  # noqa: E402
sys.path.insert(0, ROOT)
from sim.simbox import SimBox  # noqa: E402


def key(name, down, at):
    return ("key", name, down, at)


class SoftShoulderTests(unittest.TestCase):
    def setUp(self):
        self.s = SoftShoulders()

    def test_a_single_key_keeps_its_down_and_up(self):
        self.assertEqual(self.s.feed([key("SOUND", True, 0)], 0), [])
        self.assertEqual(self.s.feed([], 250), [key("SOUND", True, 0)])
        self.assertEqual(self.s.feed([key("SOUND", False, 280)], 280), [key("SOUND", False, 280)])

    def test_fast_tap_is_delivered_as_a_tap(self):
        self.s.feed([key("STEP", True, 0)], 0)
        self.assertEqual(self.s.feed([key("STEP", False, 60)], 60),
                         [key("STEP", True, 0), key("STEP", False, 60)])

    def test_shift_chord_toggles_without_running_either_key(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        self.assertEqual(self.s.feed([key("PATTERN", True, 40)], 40),
                         [key("SHIFT", True, 40), ("soft", "SHIFT", True, 40)])
        self.assertEqual(self.s.feed([key("SOUND", False, 80), key("PATTERN", False, 90)], 90), [])
        self.s.feed([key("PATTERN", True, 1000)], 1000)
        self.assertEqual(self.s.feed([key("SOUND", True, 1040)], 1040),
                         [key("SHIFT", False, 1040), ("soft", "SHIFT", False, 1040)])

    def test_live_chord_toggles_and_shift_live_is_one_undo(self):
        self.s.feed([key("STEP", True, 0)], 0)
        self.assertEqual(self.s.feed([key("MUTE", True, 40)], 40),
                         [key("LIVE", True, 40), ("soft", "LIVE", True, 40)])
        self.s.feed([key("STEP", False, 50), key("MUTE", False, 60)], 60)
        self.s.feed([key("SOUND", True, 1000)], 1000)
        self.assertEqual(self.s.feed([key("PATTERN", True, 1040)], 1040),
                         [key("LIVE", False, 1040), ("soft", "LIVE", False, 1040),
                          key("SHIFT", True, 1040), ("soft", "SHIFT", True, 1040)])
        self.s.feed([key("SOUND", False, 1050), key("PATTERN", False, 1060)], 1060)
        self.s.feed([key("STEP", True, 2000)], 2000)
        self.assertEqual(self.s.feed([key("MUTE", True, 2040)], 2040),
                         [key("LIVE", True, 2040), key("LIVE", False, 2040)])
        self.assertEqual(self.s.layer, "SHIFT")

    def test_pad_and_play_are_not_delayed(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        pad = ("pad", 0, True, 30)
        self.assertEqual(self.s.feed([pad, key("PLAY", True, 40)], 40),
                         [key("SOUND", True, 0), pad, key("PLAY", True, 40)])

    def test_lost_input_or_demo_lock_clears_pending_state(self):
        self.s.feed([key("SOUND", True, 0)], 0)
        self.s.reset()
        self.assertEqual(self.s.feed([], 200), [])
        self.s.feed([key("SOUND", True, 300)], 300)
        self.assertEqual(self.s.feed([key("PATTERN", True, 320)], 320, locked=True),
                         [key("PATTERN", True, 320)])


class EngineChordTests(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def chord(self, first, second):
        self.box.hw.press_key(first)
        self.box.run(.04)
        self.box.hw.press_key(second)
        self.box.run(.04)
        self.box.hw.release_key(first)
        self.box.hw.release_key(second)
        self.box.run(.15)

    def test_shift_chord_leaves_face_keys_free_for_second_jobs(self):
        self.chord("SOUND", "PATTERN")
        self.assertTrue(self.box.engine.controls.shift)
        self.assertIsNone(self.box.engine.controls.mode)
        self.assertEqual(self.box.engine.toasts.current(self.box.now_ms())[0], "SHIFT ON")
        self.box.engine.beat.set_step("kick", 0, True)
        self.box.hw.press_key("STEP")
        self.box.run(.3)
        self.assertEqual(self.box.engine.beat.pattern().get("kick", "." * 16)[0], ".")
        self.chord("SOUND", "PATTERN")
        self.assertFalse(self.box.engine.controls.shift)

    def test_live_chord_records_and_exits(self):
        self.box.engine.beat.patterns[0] = {}
        self.box.engine.beat.play(self.box.now_ms())
        self.chord("STEP", "MUTE")
        self.assertTrue(self.box.engine.controls.live)
        self.assertIsNone(self.box.engine.controls.mode)
        self.assertEqual(self.box.engine.toasts.current(self.box.now_ms())[0], "LIVE ON")
        self.box.hw.press_pad(0)
        self.box.run(.04)
        self.box.hw.release_pad(0)
        self.box.run(.04)
        self.assertIn("x", self.box.engine.beat.pattern()["kick"])
        self.chord("STEP", "MUTE")
        self.assertFalse(self.box.engine.controls.live)


if __name__ == "__main__":
    unittest.main()
