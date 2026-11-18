"""Keys read late are judged by when they really moved. A hold is timed (a tap is under 350 ms, SHIFT + PLAY saves
after 500 ms), so when the loop is busy and a press and its release are read in one pass, the time between them
must still count (docs/box-ux.md A2, A3).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402


class LateKeys(BoxCase):
    def late_pass(self, events, busy_for):
        """Queue events stamped (seconds after now), then run one pass `busy_for` seconds later."""
        t = self.box.now_ms()
        self.hw._events = [(kind, which, down, t + int(after * 1000)) for kind, which, down, after in events]
        self.box.now += busy_for
        self.engine.tick(self.box.now_ms())

    def test_a_mode_key_held_long_is_a_hold_even_when_read_in_one_pass(self):
        self.late_pass([("key", "STEP", True, 0.0), ("key", "STEP", False, 0.4)], busy_for=0.5)
        self.assertIsNone(self.c.mode)             # 400 ms: a peek, not a tap. It went back home

    def test_a_mode_key_tapped_is_a_tap_even_when_the_pass_was_long(self):
        self.late_pass([("key", "STEP", True, 0.0), ("key", "STEP", False, 0.1)], busy_for=0.5)
        self.assertEqual(self.c.mode, "STEP")      # 100 ms: a tap. The mode stays on

    def test_shift_play_held_half_a_second_saves_even_if_let_go_in_the_same_pass(self):
        self.engine.beat.tempo = 99
        self.late_pass([("key", "SHIFT", True, 0.0), ("key", "PLAY", True, 0.01),
                        ("key", "PLAY", False, 0.6), ("key", "SHIFT", False, 0.61)], busy_for=0.7)
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertEqual(saved["beat"]["tempo"], 99)

    def test_shift_play_let_go_early_does_not_save_however_long_the_pass_was(self):
        self.engine.beat.tempo = 99
        self.late_pass([("key", "SHIFT", True, 0.0), ("key", "PLAY", True, 0.01),
                        ("key", "PLAY", False, 0.2), ("key", "SHIFT", False, 0.21)], busy_for=0.9)
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertNotEqual(saved["beat"]["tempo"], 99)

    def test_tempo_taps_read_late_still_give_the_tempo_that_was_tapped(self):
        """Two taps 0.4 s apart are 150 BPM, whenever the box got round to reading them."""
        self.key("TEMPO")
        self.late_pass([("pad", 0, True, 0.0), ("pad", 0, False, 0.05),
                        ("pad", 0, True, 0.4), ("pad", 0, False, 0.45)], busy_for=0.6)
        self.assertEqual(self.engine.beat.tempo, 150)


class LostInput(BoxCase):
    """The hardware's event queue can overflow if the loop is stopped for a long time while keys are hammered. Then
    some presses or releases are gone, and the box can't know which. It treats every pad and key as up."""

    def lose_input(self):
        self.hw._events = [("lost_input",)]
        self.box.run(0.02)

    def test_a_roll_stops_when_input_was_lost(self):
        self.engine.beat.clear()
        self.key("PLAY")
        self.down("LIVE")
        self.hw.press_pad(0)
        self.box.run(0.5)
        self.lose_input()                          # the pad's release, or LIVE's, may be among what was lost
        hits = self.engine.beat.pattern().get("kick", "").count("x")
        self.box.run(1.0)
        self.assertEqual(self.engine.beat.pattern().get("kick", "").count("x"), hits)
        self.assertFalse(self.c.live)

    def test_a_take_cut_short_by_lost_input_is_still_one_undo(self):
        self.engine.beat.clear()
        self.key("PLAY")
        self.down("LIVE")
        self.pad(0)
        self.pad(0)
        self.assertGreater(self.engine.beat.pattern().get("kick", "").count("x"), 0)
        self.lose_input()                          # LIVE's release may be among what was lost
        self.down("SHIFT")
        self.key("LIVE")                           # undo
        self.assertEqual(self.engine.beat.pattern().get("kick", "").count("x"), 0)

    def test_a_held_mode_and_shift_are_let_go(self):
        self.down("SHIFT")
        self.down("STEP")
        self.lose_input()
        self.assertFalse(self.c.shift)
        self.assertIsNone(self.c.mode)

    def test_it_is_logged_so_the_app_can_show_it(self):
        self.lose_input()
        logs = [m["log"] for m in self.box.link.messages("log")]
        self.assertTrue(any("key presses were lost" in text for text in logs), logs)

    def test_the_box_plays_on_afterwards(self):
        self.lose_input()
        before = len(self.hw.played)
        self.pad(0)
        self.assertEqual(len(self.hw.played), before + 1)


if __name__ == "__main__":
    unittest.main()
