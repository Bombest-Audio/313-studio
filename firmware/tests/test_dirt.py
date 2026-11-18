"""fx.drive and fx.crush as settings for the two Distortion stages in hw.py (mapping.dirt_settings)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box.mapping import CRUSH_MAX_BITS, DRIVE_MAX, dirt_settings  # noqa: E402


def bits_dropped(lofi_drive):
    """What Distortion.c does with a LOFI drive: zero the lowest round(drive * 14) bits."""
    return round(lofi_drive * 14)


class DirtSettingsTests(unittest.TestCase):
    def test_zero_turns_both_stages_off(self):
        (_, shape_mix), (_, lofi_mix) = dirt_settings(0, 0)
        self.assertEqual((shape_mix, lofi_mix), (0.0, 0.0))

    def test_each_setting_turns_on_only_its_stage(self):
        (_, shape_mix), (_, lofi_mix) = dirt_settings(0.5, 0)
        self.assertEqual((shape_mix, lofi_mix), (1.0, 0.0))
        (_, shape_mix), (_, lofi_mix) = dirt_settings(0, 0.5)
        self.assertEqual((shape_mix, lofi_mix), (0.0, 1.0))

    def test_full_drive_stops_short_of_a_square_wave(self):
        (shape, _), _ = dirt_settings(1, 0)
        self.assertEqual(shape, DRIVE_MAX)
        self.assertLess(2 * shape / (1.0001 - shape), 50)      # WAVESHAPE's k

    def test_full_crush_drops_the_most_bits(self):
        _, (lofi, _) = dirt_settings(0, 1)
        self.assertEqual(bits_dropped(lofi), CRUSH_MAX_BITS)

    def test_more_crush_never_keeps_more_bits(self):
        dropped = [bits_dropped(dirt_settings(0, c / 100)[1][0]) for c in range(101)]
        self.assertEqual(dropped, sorted(dropped))

    def test_out_of_range_is_clamped(self):
        self.assertEqual(dirt_settings(-1, 4), dirt_settings(0, 1))


if __name__ == "__main__":
    unittest.main()
