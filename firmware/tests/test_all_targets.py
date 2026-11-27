"""Knob targets that drive every note at once: all.tone_hz, all.decay_ms, all.attack_ms (mapping.py, settings.py).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import mapping  # noqa: E402


class ResolveTests(unittest.TestCase):
    def test_the_three_targets_are_their_own_path(self):
        for param in ("tone_hz", "decay_ms", "attack_ms"):
            self.assertEqual(mapping.resolve("all." + param, "kick"), "all." + param)
            self.assertEqual(mapping.resolve("all." + param, None), "all." + param)

    def test_nothing_else_works_on_all(self):
        for target in ("all", "all.volume", "all.pitch", "all.fx", "all.wave", "all.tone_hz.x", "all."):
            self.assertIsNone(mapping.resolve(target, "kick"), target)

    def test_the_screen_shows_them_like_one_sounds_setting(self):
        self.assertEqual(mapping.knob_parts("all.tone_hz", 2400), ("TONE", "2400HZ"))
        self.assertEqual(mapping.knob_parts("all.tone_hz", 0), ("TONE", "OFF"))
        self.assertEqual(mapping.knob_parts("all.decay_ms", 350), ("DECAY", "350MS"))
        self.assertEqual(mapping.knob_parts("all.attack_ms", 4), ("ATTAC", "4MS"))


class AllTargetTests(BoxCase):
    def setUp(self):
        super().setUp()
        self.p = self.engine.project
        self.p["knobs"]["tone"] = {"target": "all.tone_hz", "min": 400, "max": 9000}
        self.p["knobs"]["decay"] = {"target": "all.decay_ms", "min": 80, "max": 1200}
        self.p["sounds"]["conga_high"].update(wave="clip", clip="conga_high.wav")          # a recording
        self.p["sounds"]["cymbal"]["volume"] = 0                              # a silent label
        for sound in self.p["sounds"].values():
            sound["tone_hz"], sound["decay_ms"] = 3000, 600

    def values(self, param):
        return set(s[param] for s in self.p["sounds"].values() if s["wave"] != "clip")

    def sweep(self, knob, *stops):
        for v in stops:
            self.turn(knob, v)

    def test_one_turn_moves_every_note_and_leaves_recordings_alone(self):
        self.sweep(0, 0.2, 0.4, 0.8)                                         # crosses 3000 Hz (0.30), then follows
        self.assertEqual(len(self.values("tone_hz")), 1)
        self.assertAlmostEqual(self.values("tone_hz").pop(), 400 + 8600 * 0.8, places=3)
        self.assertEqual(self.p["sounds"]["conga_high"]["tone_hz"], 3000)

    def test_catch_pickup(self):
        self.sweep(0, 0.9, 0.8)                                              # never reached 3000 Hz
        self.assertEqual(self.values("tone_hz"), {3000})
        self.assertIn(self.engine.knobs.arrow[0], ("<", ">"))
        self.sweep(0, 0.25, 0.5)
        self.assertEqual(self.values("tone_hz"), {4700})

    def test_the_top_of_the_tone_knob_is_off(self):
        self.sweep(0, 0.2, 0.4, 1.0)
        self.assertEqual(self.values("tone_hz"), {0})
        self.assertEqual(self.engine.knobs.lines()[0], ("TONE", "OFF", ""))
        self.assertEqual(self.engine.settings.get("all.tone_hz"), 0)

    def test_the_knob_line_shows_the_number(self):
        self.assertEqual(self.engine.knobs.lines()[1][:2], ("DECAY", "600MS"))

    def test_get_reads_the_selected_note(self):
        self.p["sounds"]["snare"]["decay_ms"] = 111
        self.c.selected_pad = 1
        self.assertEqual(self.engine.settings.get("all.decay_ms"), 111)

    def test_get_reads_the_first_pads_note_when_a_recording_or_a_label_is_selected(self):
        self.p["sounds"]["kick"]["decay_ms"] = 222
        for name in ("conga_high", "cymbal"):
            self.c.selected_pad = self.p["pads"].index(name)
            self.assertEqual(self.engine.settings.get("all.decay_ms"), 222, name)

    def test_get_skips_a_first_pad_that_is_empty_or_a_recording(self):
        self.p["pads"][0], self.p["pads"][1] = None, "conga_high"
        self.p["sounds"][self.p["pads"][2]]["decay_ms"] = 333
        self.assertEqual(self.engine.settings.get("all.decay_ms"), 333)

    def test_a_box_of_recordings_has_nothing_to_turn_and_nothing_breaks(self):
        for sound in self.p["sounds"].values():
            sound["wave"] = "clip"
        self.assertIsNone(self.engine.settings.get("all.tone_hz"))
        self.assertEqual(self.engine.knobs.lines()[0], ())
        self.sweep(0, 0.1, 0.5, 1.0)

    def test_a_silent_label_stays_silent(self):
        self.sweep(1, 0.2, 0.6, 0.9)
        self.assertEqual(self.p["sounds"]["cymbal"]["volume"], 0)

    def test_the_app_cannot_set_all_as_a_path(self):
        self.assertIn("no such setting", self.engine.settings.set("all.tone_hz", 500))


if __name__ == "__main__":
    unittest.main()
