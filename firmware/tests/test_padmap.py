"""Pad numbers count from the bottom-left of the box. The matrix counts from the top-left."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box.padmap import pad_from_key  # noqa: E402


class PadMapTests(unittest.TestCase):
    def test_corners(self):
        self.assertEqual(pad_from_key(12), 0)        # matrix bottom-left is pad 0
        self.assertEqual(pad_from_key(15), 3)        # bottom-right
        self.assertEqual(pad_from_key(0), 12)        # top-left
        self.assertEqual(pad_from_key(3), 15)        # top-right

    def test_bottom_row_is_pads_0_to_3_left_to_right(self):
        self.assertEqual([pad_from_key(k) for k in (12, 13, 14, 15)], [0, 1, 2, 3])

    def test_rows_count_upwards(self):
        for row_from_bottom in range(4):
            matrix_row = 3 - row_from_bottom
            pads = [pad_from_key(matrix_row * 4 + col) for col in range(4)]
            self.assertEqual(pads, [row_from_bottom * 4 + col for col in range(4)])

    def test_every_pad_appears_once(self):
        self.assertEqual(sorted(pad_from_key(k) for k in range(16)), list(range(16)))

    def test_it_is_its_own_inverse(self):
        for k in range(16):
            self.assertEqual(pad_from_key(pad_from_key(k)), k)

    def test_thumb_halves_keep_their_pads(self):
        # pins.py builds the halves from columns, so a row flip must keep every pad in its half
        left = {r * 4 + c for r in range(4) for c in (0, 1)}
        right = {r * 4 + c for r in range(4) for c in (2, 3)}
        self.assertEqual({pad_from_key(k) for k in left}, left)
        self.assertEqual({pad_from_key(k) for k in right}, right)


if __name__ == "__main__":
    unittest.main()
