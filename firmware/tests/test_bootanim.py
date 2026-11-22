"""bootanim.stage: the boot timeline (docs/box-ux.md B9), pure."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box import bootanim as B  # noqa: E402


class StageTests(unittest.TestCase):
    def test_animation_alone_until_2000(self):
        for card in (False, True):
            st = B.stage(1500, card)
            self.assertEqual(st, (29, 0, 0, False, None, 0, False))

    def test_no_card_dithers_out_then_drops(self):
        self.assertEqual(B.stage(2100, False)[1:3], (2, 2))      # halfway: level 2 over "313" and the tagline
        self.assertEqual(B.stage(2199, False)[1], 4)
        st = B.stage(2300, False)
        self.assertEqual((st[1], st[2], st[4]), (4, 4, 2))       # everything hidden, rule dropping
        self.assertFalse(st[6])

    def test_no_card_hands_over_as_the_grid_dithers_in(self):
        self.assertEqual(B.stage(2390, False)[5:], (3, True))
        self.assertEqual(B.stage(2440, False)[5:], (2, True))
        self.assertEqual(B.stage(2490, False)[5:], (1, True))
        self.assertEqual(B.stage(2540, False)[5:], (0, True))
        self.assertFalse(B.finished(2589, False))
        self.assertTrue(B.finished(2590, False))

    def test_handoff_drops_the_rule_into_the_row_with_no_chip(self):
        st = B.stage(2300, False)
        self.assertEqual((st[4], st[5], st[6]), (2, 0, False))   # the rule falls; nothing of the play screen yet

    def test_card_path_shows_the_card_then_drops(self):
        self.assertFalse(B.stage(2199, True)[3])                  # still dithering "313" out
        self.assertEqual(B.stage(2300, True)[1], 2)               # the card dithers in
        self.assertTrue(B.stage(2300, True)[3])
        self.assertEqual(B.stage(3000, True)[1:4], (0, 0, True))  # hold
        self.assertFalse(B.stage(3850, True)[3])                  # card gone, rule dropping
        self.assertEqual(B.stage(3990, True)[5:], (3, True))
        self.assertTrue(B.finished(4190, True))

    def test_levels_never_go_backwards_while_dithering_out(self):
        last = -1
        for ms in range(2000, 2201, 10):
            lv = B.stage(ms, False)[1]
            self.assertGreaterEqual(lv, last)
            last = lv

    def test_has_card(self):
        self.assertFalse(B.has_card("313 READY", None))
        self.assertFalse(B.has_card("", None))
        self.assertTrue(B.has_card("TEAM 7", None))
        self.assertTrue(B.has_card("313 READY", [0] * 32))

    def test_card_layout_fits_the_screen(self):
        for text, logo in (("A", False), ("SEVEN77", False), ("TENCHARSXX", False), ("HI", True), ("TENCHARSXX", True)):
            scale, x, y, shown = B.card_layout(text, logo)
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x + len(shown) * 6 * scale, 128)
            self.assertLessEqual(y + 7 * scale, 51)


if __name__ == "__main__":
    unittest.main()
