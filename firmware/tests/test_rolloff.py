"""The roll-off rule (lib/box/rolloff.py): a thumb that lands on a pad often brushes the pad next to it, so a second
pad in the same thumb half within 25 ms is ignored. Run from the repo root:
python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box.rolloff import RollOff  # noqa: E402
from sim.simbox import SimBox  # noqa: E402

LEFT = tuple(r * 4 + c for r in range(4) for c in (0, 1))
RIGHT = tuple(r * 4 + c for r in range(4) for c in (2, 3))


class TheRule(unittest.TestCase):
    def setUp(self):
        self.rule = RollOff(LEFT, RIGHT, 25)

    def test_a_neighbour_in_the_same_half_a_moment_later_is_a_brush(self):
        self.assertFalse(self.rule.brushed(4, 1000, set()))
        self.assertTrue(self.rule.brushed(5, 1010, {4}))

    def test_after_25_ms_it_is_a_press_of_its_own(self):
        self.rule.brushed(4, 1000, set())
        self.assertFalse(self.rule.brushed(5, 1025, {4}))

    def test_a_pad_in_the_other_half_is_never_a_brush(self):
        self.rule.brushed(5, 1000, set())
        self.assertFalse(self.rule.brushed(6, 1001, {5}))

    def test_once_the_first_pad_is_up_the_next_one_counts(self):
        self.rule.brushed(4, 1000, set())
        self.assertFalse(self.rule.brushed(5, 1010, set()))

    def test_a_brush_does_not_start_a_new_25_ms(self):
        """Pad 5 brushed at 1010 must not make pad 4's half deaf until 1035."""
        self.rule.brushed(4, 1000, set())
        self.rule.brushed(5, 1010, {4})
        self.assertFalse(self.rule.brushed(0, 1026, {4}))

    def test_switched_off_every_press_counts(self):
        self.rule.on = False
        self.rule.brushed(4, 1000, set())
        self.assertFalse(self.rule.brushed(5, 1001, {4}))


class OnThePretendBox(unittest.TestCase):
    """The pretend box follows the same rule as the real one, so a test can press two pads at once."""

    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def test_two_neighbours_at_once_play_one_sound(self):
        self.box.hw.press_pad(4)
        self.box.hw.press_pad(5)
        self.box.run(0.05)
        self.assertEqual(len(self.box.hw.played), 1)

    def test_two_pads_under_different_thumbs_both_play(self):
        self.box.hw.press_pad(5)
        self.box.hw.press_pad(6)
        self.box.run(0.05)
        self.assertEqual(len(self.box.hw.played), 2)

    def test_a_brushed_pad_coming_up_says_nothing(self):
        self.box.hw.press_pad(4)
        self.box.hw.press_pad(5)
        self.box.hw.release_pad(5)
        events = self.box.hw.poll(self.box.now_ms())
        self.assertEqual([e[:3] for e in events], [("pad", 4, True)])


if __name__ == "__main__":
    unittest.main()
