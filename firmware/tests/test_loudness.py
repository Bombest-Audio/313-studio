import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "CIRCUITPY", "lib"))

from box import loudness, power  # noqa: E402
from box.loudness import FLOOR_DB, MAX_GAIN, MIX_HEADROOM, pre_gain_db, voice_level  # noqa: E402


class PreGainTests(unittest.TestCase):
    def test_zero_and_below_are_silent(self):
        self.assertEqual(pre_gain_db(0), FLOOR_DB)
        self.assertEqual(pre_gain_db(-0.5), FLOOR_DB)

    def test_full_is_max_gain_over_the_headroom(self):
        self.assertAlmostEqual(pre_gain_db(1.0), 20 * math.log10(MAX_GAIN / MIX_HEADROOM), places=6)

    def test_the_boost_rises_with_the_knob(self):
        last = None
        for i in range(1, 101):
            db = pre_gain_db(i / 100)
            if last is not None:
                self.assertGreater(db, last)
            last = db

    def test_linear_half_the_knob_is_half_the_level(self):
        self.assertAlmostEqual(pre_gain_db(0.5), pre_gain_db(1.0) - 20 * math.log10(2), places=6)
        self.assertAlmostEqual(pre_gain_db(0.25), pre_gain_db(1.0) - 20 * math.log10(4), places=6)

    def test_the_numbers_the_app_copies(self):
        # app/test/effects.test.ts holds the same list for loudPreGainDb
        want = [-60.0, 1.5836, 9.5424, 15.5630, 21.5836]
        for level, db in zip((0, 0.1, 0.25, 0.5, 1.0), want):
            self.assertAlmostEqual(pre_gain_db(level), db, places=3)

    def test_a_tiny_level_stays_at_the_floor(self):
        self.assertEqual(pre_gain_db(1e-9), FLOOR_DB)

    def test_never_past_what_distortion_takes(self):
        old = loudness.MAX_GAIN
        try:
            loudness.MAX_GAIN = 1e6
            self.assertEqual(pre_gain_db(1.0), loudness.CEILING_DB)
        finally:
            loudness.MAX_GAIN = old

    def test_the_old_full_volume_is_a_quarter_turn_from_the_top(self):
        # With MAX_GAIN 4, a knob at 1/4 gives what the whole knob gave before the loud stage
        self.assertAlmostEqual(pre_gain_db(1 / MAX_GAIN) + 20 * math.log10(MIX_HEADROOM), 0.0, places=6)


class VoiceLevelTests(unittest.TestCase):
    def test_with_the_loud_stage_the_mixer_keeps_its_headroom(self):
        self.assertEqual(voice_level(True, 0.0), 0.0)
        self.assertLessEqual(3 * MIX_HEADROOM, 1.0)          # the synth, a recording and the effects send
        for level in (0.3, 1.0):
            self.assertEqual(voice_level(True, level), MIX_HEADROOM)

    def test_without_it_the_mixer_carries_the_volume(self):
        for level in (0.0, 0.3, 1.0):
            self.assertEqual(voice_level(False, level), level)


class BatteryCapTests(unittest.TestCase):
    def test_batteries_still_halve_the_level(self):
        limit = power.VolumeLimit(0.5)
        usb = pre_gain_db(limit.ask(0.8))
        battery = pre_gain_db(limit.power(False))
        self.assertAlmostEqual(usb - battery, 20 * math.log10(2), places=6)


if __name__ == "__main__":
    unittest.main()
