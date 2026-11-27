"""Noise sounds and the pad name. The six starter sounds made of noise (snare, both hats, clap, shaker, crash) used to
play a 512-sample random table looped at their pitch, which is a buzzing tone, not noise. Now noise reads a long table
at a fixed speed and goes through a band at its pitch. A pad press also shows the sound's name left of the grid.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase, ROOT  # noqa: E402
from box import sound  # noqa: E402  (boxcase installs the pretend synthio first)
from sim.fake_synthio import Synthesizer  # noqa: E402

STARTER = os.path.join(ROOT, "CIRCUITPY", "project.json")
NOISE_PADS = ("snare", "hat_closed", "hat_open", "clap", "cymbal", "maracas")


def starter_sounds():
    with open(STARTER) as f:
        return json.load(f)["sounds"]


def full(recipe):
    """The fields project.py fills in when it loads a sound."""
    out = {"attack_ms": 1, "decay_ms": 200, "volume": 0.8}
    out.update(recipe)
    return out


class NoiseVoice(unittest.TestCase):
    def notes(self, recipe):
        return sound.notes_for(full(recipe), Synthesizer())

    def test_noise_plays_at_a_fixed_speed_whatever_its_pitch(self):
        for pitch in (1500, 9000):
            note = self.notes({"wave": "noise", "pitch": pitch})[0]
            self.assertAlmostEqual(note.args[0], sound.NOISE_HZ)

    def test_noise_reads_less_than_one_table_per_hit_step(self):
        # One pass through the table lasts long enough that no buzz comes from the loop.
        self.assertLess(sound.NOISE_HZ, 50)
        self.assertEqual(len(sound.WAVES["noise"]), sound.NOISE_SIZE)

    def test_noise_goes_through_a_band_at_its_pitch(self):
        band = self.notes({"wave": "noise", "pitch": 1500})[0].settings["filter"]
        self.assertEqual(band.args[0], "band_pass")
        self.assertEqual(band.settings["frequency"], 1500)

    def test_the_band_stays_under_half_the_sample_rate(self):
        band = self.notes({"wave": "noise", "pitch": 15000})[0].settings["filter"]
        self.assertLess(band.settings["frequency"], sound.RATE / 2)

    def test_a_tone_setting_on_noise_is_still_a_low_pass(self):
        filt = self.notes({"wave": "noise", "pitch": 9000, "tone_hz": 2000})[0].settings["filter"]
        self.assertEqual(filt.args[0], "low_pass")
        self.assertEqual(filt.settings["frequency"], 2000)

    def test_a_noise_layer_gets_its_own_band(self):
        body, layer = self.notes({"wave": "sine", "pitch": 180,
                                  "layer": {"wave": "noise", "pitch": 4000, "decay_ms": 150, "volume": 0.7}})
        self.assertNotIn("filter", body.settings)
        self.assertAlmostEqual(layer.args[0], sound.NOISE_HZ)
        self.assertEqual(layer.settings["filter"].settings["frequency"], 4000)

    def test_tonal_sounds_are_unchanged(self):
        note = self.notes({"wave": "sine", "pitch": 55})[0]
        self.assertEqual(note.args[0], 55)
        self.assertNotIn("filter", note.settings)

    def test_every_starter_noise_sound_has_a_band_the_box_can_play(self):
        sounds = starter_sounds()
        for name in NOISE_PADS:
            r = sounds[name]
            voices = [r] + ([r["layer"]] if r.get("layer") else [])
            noisy = [v for v in voices if v["wave"] == "noise"]
            self.assertTrue(noisy, name)
            for v in noisy:
                self.assertLessEqual(v["pitch"], sound.NOISE_TOP, name)


class PadName(BoxCase):
    def test_a_pad_press_shows_the_sound_name_beside_the_grid(self):
        self.pad(1)
        self.box.run(0.05)
        self.assertEqual(self.engine.toasts.note_text(self.engine._now), "SNARE")

    def test_the_name_goes_after_a_second(self):
        self.pad(1)
        self.box.run(1.2)
        self.assertEqual(self.engine.toasts.note_text(self.engine._now), "")

    def test_an_empty_pad_still_says_empty(self):
        self.engine.project["pads"][3] = None
        self.pad(3)
        self.box.run(0.05)
        self.assertEqual(self.engine.toasts.note_text(self.engine._now), "EMPTY")


if __name__ == "__main__":
    unittest.main()
