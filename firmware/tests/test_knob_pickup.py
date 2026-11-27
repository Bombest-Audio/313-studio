"""Catch pickup: a knob does nothing until it reaches the setting it controls (docs/box-ux.md A4).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, knob_test_project  # noqa: E402
from box import mapping  # noqa: E402

DECAY = {"min": 20, "max": 1500}


class MappingTests(unittest.TestCase):
    def test_inverse_is_the_reverse_of_knob_value(self):
        for raw in (0.0, 0.25, 0.8, 1.0):
            self.assertAlmostEqual(mapping.inverse(mapping.knob_value(raw, DECAY), DECAY), raw)

    def test_inverse_clamps(self):
        self.assertEqual(mapping.inverse(5000, DECAY), 1.0)
        self.assertEqual(mapping.inverse(-1, DECAY), 0.0)

    def test_caught_inside_the_window(self):
        self.assertTrue(mapping.caught(0.52, None, 0.5))
        self.assertFalse(mapping.caught(0.6, None, 0.5))

    def test_caught_by_crossing_between_readings(self):
        self.assertTrue(mapping.caught(0.9, 0.1, 0.5))
        self.assertTrue(mapping.caught(0.1, 0.9, 0.5))
        self.assertFalse(mapping.caught(0.9, 0.7, 0.5))

    def test_tone_top_is_off(self):
        spec = {"min": 400, "max": 9000}
        self.assertEqual(mapping.knob_setting(1.0, spec, "sounds.kick.tone_hz"), 0)
        self.assertEqual(mapping.knob_setting(0.99, spec, "sounds.kick.tone_hz"), 0)
        self.assertAlmostEqual(mapping.knob_setting(0.5, spec, "sounds.kick.tone_hz"), 4700)
        self.assertEqual(mapping.inverse(0, spec, "sounds.kick.tone_hz"), 1.0)
        self.assertEqual(mapping.knob_setting(1.0, DECAY, "sounds.kick.decay_ms"), 1500)   # only TONE does this


class PickupTests(BoxCase):
    PROJECT = knob_test_project()             # a kick with fixed numbers (boxcase.py)
    def decay(self):
        return self.engine.project["sounds"]["kick"]["decay_ms"]

    def test_waits_until_caught(self):
        self.turn(1, 0.9)                                      # decay is 350 ms (about 0.22 of the knob); knob was at 0.5
        self.assertEqual(self.decay(), 350)

    def test_catch_on_crossing(self):
        self.turn(1, 0.1)                                      # from 0.5 to 0.1 crosses 0.22
        self.turn(1, 0.0)
        self.assertEqual(self.decay(), 20)

    def test_catch_within_the_window_then_follow(self):
        self.turn(1, 0.22)
        self.assertEqual(self.decay(), 350)                    # resting on the setting changes nothing
        self.turn(1, 1.0)
        self.assertEqual(self.decay(), 1500)

    def test_a_caught_knob_keeps_following(self):
        self.turn(1, 0.1)
        self.turn(1, 0.8)
        self.turn(1, 0.3)
        self.assertEqual(self.decay(), round(20 + 1480 * 0.3))

    def test_uncaught_shows_the_way_to_turn(self):
        self.turn(1, 0.9)
        self.assertEqual(self.engine.knobs.arrow[1], "<")      # the setting is below the knob: turn down
        self.box.run(0.11)
        self.assertEqual(self.box.display.snapshot()["view"]["take"]["arrow"], "<")      # the takeover shows the way
        self.turn(1, 0.0)                                      # crossing catches it
        self.assertEqual(self.engine.knobs.arrow[1], "")

    def test_rearms_on_sound_change(self):
        self.turn(1, 0.1)
        self.turn(1, 0.0)
        self.assertEqual(self.decay(), 20)
        self.down("SHIFT")
        self.pad(1)                                            # quietly select the snare
        self.up("SHIFT")
        self.box.run(0.1)
        snare = self.engine.project["sounds"]["snare"]["decay_ms"]
        self.assertFalse(self.engine.knobs.caught[1])          # the knob sits at 0, the snare's decay is 80 ms (0.04)
        self.turn(1, 0.0)
        self.assertEqual(self.engine.project["sounds"]["snare"]["decay_ms"], snare)
        self.assertEqual(self.engine.knobs.arrow[1], ">")      # turn up to catch it

    def test_rearms_on_layer_change(self):
        self.turn(1, 0.1)
        self.assertTrue(self.engine.knobs.caught[1])
        self.key("TEMPO")
        self.assertFalse(self.engine.knobs.caught[1])          # DECAY is swing now and must catch swing (0)

    def test_rearms_after_reset_and_undo(self):
        self.turn(1, 0.1)
        self.down("SHIFT")
        self.key("SOUND")
        self.up("SHIFT")
        self.assertFalse(self.engine.knobs.caught[1])

    def test_tone_top_is_off(self):
        self.turn(0, 1.0)                                      # TONE starts at 0 = open = top of the knob
        self.turn(0, 0.5)
        self.assertAlmostEqual(self.engine.project["sounds"]["kick"]["tone_hz"], 4700)
        self.turn(0, 1.0)
        self.assertEqual(self.engine.project["sounds"]["kick"]["tone_hz"], 0)
        self.box.run(0.11)
        take = self.box.display.snapshot()["view"]["take"]
        self.assertEqual((take["label"], take["value"]), ("TONE", "OFF"))

    def test_jitter_is_not_used(self):
        self.down("SOUND")
        for i in range(10):
            self.hw.turn_knob(1, 0.5 + (0.004 if i % 2 else -0.004))
            self.box.run(0.02)
        self.up("SOUND")
        self.assertEqual(self.c.mode, "SOUND")                 # a tap: latched

    def test_knob_takeover_counts_as_used(self):
        self.down("TEMPO")
        self.turn(0, 0.2)                                      # TONE is BPM here and sits on 120 = 0.5: caught, then moved
        self.up("TEMPO")
        self.assertIsNone(self.c.mode)                         # the key was a hold, so it goes home
        self.assertEqual(self.engine.beat.tempo, 84)

    def test_shift_bend_needs_no_catch(self):
        self.down("SHIFT")
        self.turn(0, 0.5)
        self.turn(0, 1.0)
        self.assertAlmostEqual(self.engine.project["sounds"]["kick"]["pitch"], 110, places=1)
        self.up("SHIFT")


if __name__ == "__main__":
    unittest.main()
