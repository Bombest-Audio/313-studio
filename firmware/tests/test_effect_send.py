"""The "Effect send" of a sound (project.json sounds.<name>.fx, 0 to 1) is how much of that sound goes into the echo,
on top of whatever echo the FX knob puts on everything. It is done with a second copy of the sound, played into an
echo that only lets the repeats through (docs/project-format.md).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import fxsend  # noqa: E402

KICK = {"wave": "sine", "pitch": 60, "attack_ms": 1, "decay_ms": 200, "volume": 0.8, "fx": 0.5,
        "tone_hz": 0, "resonance": 0.7, "drop": None, "layer": None, "choke": None, "clip": None}


class SendRecipe(unittest.TestCase):
    def test_a_sound_that_sends_nothing_has_no_copy(self):
        for amount in (0, None, -1):
            with self.subTest(fx=amount):
                self.assertIsNone(fxsend.recipe(dict(KICK, fx=amount)))

    def test_the_copy_is_the_same_sound_at_that_share_of_its_volume(self):
        copy = fxsend.recipe(KICK)
        self.assertAlmostEqual(copy["volume"], 0.4)
        self.assertEqual(copy["pitch"], 60)
        self.assertEqual(KICK["volume"], 0.8)                  # the sound itself is not changed

    def test_a_second_voice_is_scaled_too(self):
        snare = dict(KICK, layer={"wave": "noise", "pitch": 220, "decay_ms": 150, "volume": 0.5})
        copy = fxsend.recipe(snare)
        self.assertAlmostEqual(copy["layer"]["volume"], 0.25)
        self.assertEqual(snare["layer"]["volume"], 0.5)

    def test_a_recorded_clip_has_no_copy(self):
        """Clips play through the mixer, not the synth, so there is nothing to send."""
        self.assertIsNone(fxsend.recipe(dict(KICK, wave="clip", clip="voice.wav")))


def amplitude(notes):
    """How loud the first note is: a plain number, or the size of its amplitude LFO (every sound has one now)."""
    a = notes[0].settings["amplitude"]
    return a.settings["scale"] if hasattr(a, "settings") else a


class BoxSend(BoxCase):
    def send(self, name, amount):
        self.box.send(set="sounds.%s.fx" % name, v=amount)

    def test_with_no_send_only_the_sound_itself_plays(self):
        self.pad(0)
        self.assertEqual(len(self.hw.played), 1)
        self.assertEqual(self.hw.sent, [])

    def test_with_a_send_a_quieter_copy_goes_to_the_echo(self):
        self.send("kick", 0.5)
        self.pad(0)
        self.assertEqual(len(self.hw.sent), 1)
        self.assertAlmostEqual(amplitude(self.hw.sent[0]), amplitude(self.hw.played[-1]) * 0.5)
        self.send("kick", 0)
        self.pad(0)
        self.assertAlmostEqual(amplitude(self.hw.played[-1]), amplitude(self.hw.sent[0]) * 2)   # as loud as before

    def test_the_beat_sends_too(self):
        self.send("kick", 1)
        self.key("PLAY")
        self.box.run(0.6)
        self.assertGreater(len(self.hw.sent), 0)

    def test_hitting_the_sound_again_lets_go_of_the_copy_as_well(self):
        self.send("kick", 0.5)
        self.pad(0)
        first = self.hw.sent[0]
        self.pad(0)
        self.assertIn(first, self.hw.send_released)

    def test_a_choke_cuts_the_other_sounds_copy_as_well(self):
        """The closed hat stops the open hat. It must stop the open hat's echo copy too."""
        sounds = self.engine.project["sounds"]
        sounds["hat_open"]["choke"] = sounds["hat_closed"]["choke"] = "hats"
        self.send("hat_open", 0.5)
        self.pad(self.engine.project["pads"].index("hat_open"))
        copy = self.hw.sent[0]
        self.pad(self.engine.project["pads"].index("hat_closed"))
        self.assertIn(copy, self.hw.send_released)

    def test_team_code_can_set_the_send(self):
        box.sounds["kick"].fx = 1
        self.pad(0)
        self.assertAlmostEqual(amplitude(self.hw.sent[0]), amplitude(self.hw.played[-1]))

    def test_a_box_with_no_send_path_just_plays_the_sound(self):
        """Every optional part is optional: if the second echo could not be made, the box still plays."""
        self.hw.send_synth = None
        self.send("kick", 0.5)
        self.pad(0)
        self.assertEqual(len(self.hw.played), 1)
        self.assertEqual(self.hw.sent, [])

    def test_a_copy_that_can_not_be_made_does_not_stop_the_box(self):
        """Building the copy needs memory. If there is none left on one hit, the sound itself still plays and is
        still tracked (so the next hit can cut it), the box says so once, and the loop goes on."""
        self.send("kick", 0.5)
        real = self.engine._notes_for

        def no_room_for_the_copy(recipe, synth, **voice):
            if synth is self.hw.send_synth:
                raise MemoryError("memory allocation failed")
            return real(recipe, synth, **voice)
        self.engine._notes_for = no_room_for_the_copy
        self.pad(0)
        self.pad(0)
        self.assertEqual(len(self.hw.played), 2)
        self.assertEqual(self.hw.sent, [])
        self.assertEqual(len(self.hw.released), 1)             # the second hit let go of the first
        logs = [m["log"] for m in self.box.link.messages("log")]
        self.assertEqual(len([t for t in logs if "effect send" in t]), 1)
        self.key("PLAY")
        self.box.run(0.4)
        self.assertGreater(self.engine.beat.step, 0)

    def test_working_out_the_copy_can_fail_too_and_the_box_still_plays(self):
        """Even the small recipe for the copy needs memory."""
        self.send("kick", 0.5)
        real = fxsend.recipe

        def no_room(sound):
            raise MemoryError("memory allocation failed")
        fxsend.recipe = no_room
        self.addCleanup(setattr, fxsend, "recipe", real)
        self.pad(0)
        self.assertEqual(len(self.hw.played), 1)
        self.assertEqual(self.hw.sent, [])


if __name__ == "__main__":
    unittest.main()
