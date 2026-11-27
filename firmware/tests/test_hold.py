"""Hold sounds, notes from code, rise, filter mode and layer semis on the running engine (the pretend box).
A hold sound sustains while its pad is down and fades by release_ms when it comes up. From code or the beat it plays
for decay_ms at most, so code can never leave a drone. Run from the repo root:
python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import engine as enginemod  # noqa: E402
from box import sound  # noqa: E402
from test_notes import STUB, use_stub_presets  # noqa: E402

PAD_SOUNDS = {
    "pad": {"wave": "saw", "pitch": 220, "hold": True, "release_ms": 400, "attack_ms": 5, "decay_ms": 300,
            "volume": 0.5},
    "kick": {"wave": "sine", "pitch": 55, "decay_ms": 300},
    "keys": {"wave": "triangle", "note": "C3", "hold": True, "decay_ms": 500,
             "layer": {"wave": "sine", "semis": 12, "decay_ms": 500, "volume": 0.3}},
    "rise": {"wave": "square", "pitch": 440, "drop": {"octaves": -2, "ms": 400}, "decay_ms": 600},
    "hp": {"wave": "pulse", "pitch": 330, "tone_hz": 800, "filter": "high", "resonance": 1.5},
}
PADS = ["pad", "kick", "keys", "rise", "hp"] + [None] * 11


def project(**extra):
    p = {"sounds": dict(PAD_SOUNDS, **extra), "pads": PADS}
    return json.dumps(p)


class Hold(BoxCase):
    PROJECT = project()

    def notes_of(self, i=-1):
        return self.hw.played[i]

    def test_a_hold_pad_sustains_until_it_comes_up(self):
        self.hw.press_pad(0)
        self.box.run(2.0)                              # long past decay_ms: still not let go
        notes = self.notes_of()
        self.assertEqual(self.hw.released, [])
        env = notes[0].settings["envelope"].settings
        self.assertEqual(env["sustain_level"], 1.0)
        self.assertAlmostEqual(env["release_time"], sound.GATE_K * 0.4)
        self.assertEqual(notes[0].settings["amplitude"], 0.5)          # level held flat while down
        self.hw.release_pad(0)
        self.box.run(0.05)
        self.assertIs(self.hw.released[-1], notes)
        fade = notes[0].settings["amplitude"]                          # an exponential fall over release_ms
        self.assertEqual(fade.settings["scale"], 2 * 0.5)
        self.assertTrue(fade.settings["once"])
        self.assertEqual(self.engine._held, [])

    def test_a_re_hit_of_the_same_pad_lets_the_last_note_go(self):
        self.pad(0, hold=0.05)
        first = self.notes_of()
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.assertIn(first, self.hw.released)
        self.hw.release_pad(0)
        self.box.run(0.05)

    def test_two_pads_with_hold_sounds_sound_together(self):
        self.hw.press_pad(0)
        self.box.run(0.05)
        self.hw.press_pad(2)
        self.box.run(0.05)
        self.assertEqual(self.hw.released, [])
        self.assertEqual(len(self.engine._held), 2)
        self.hw.release_pad(0)
        self.hw.release_pad(2)
        self.box.run(0.05)
        self.assertEqual(self.engine._held, [])

    def test_never_more_than_12_held_voices_and_the_oldest_goes_first(self):
        e = self.engine
        for n in range(8):                             # keys has a layer: 2 voices a note
            e.hold_pad(n, "keys")
        voices = sum(len(h[2][0]) for h in e._held)
        self.assertLessEqual(voices, enginemod.HOLD_VOICES)
        self.assertEqual([h[0] for h in e._held], [("pad", n) for n in range(2, 8)])

    def test_fading_held_notes_count_too_so_the_kit_keeps_its_channels(self):
        e = self.engine
        e.project["sounds"]["keys"]["release_ms"] = 3000              # each let-go keeps 2 channels for 4.5 s
        for n in range(10):                                          # quick taps: every note is still fading
            e.hold_pad(n, "keys")
            e.let_go(("pad", n))
        fading = sum(len(t[1][0]) for t in e._tails)
        held = sum(len(h[2][0]) for h in e._held)
        self.assertLessEqual(fading + held, enginemod.HOLD_VOICES)
        cut = [n for played in self.hw.played for n in played if n.settings["envelope"] is sound._CUT]
        self.assertEqual(len(cut), 2 * 10 - enginemod.HOLD_VOICES)  # the oldest ended fast
        self.box.run(4.6)
        self.assertEqual(e._tails, [])

    def test_a_choke_ends_a_held_note_fast(self):
        e = self.engine
        e.project["sounds"]["pad"]["choke"] = "g"
        e.project["sounds"]["keys"]["choke"] = "g"
        e.hold_pad(0, "pad")
        first = self.hw.played[-1]
        e.hold_pad(2, "keys")
        self.assertIs(first[0].settings["envelope"], sound._CUT)
        self.assertEqual([h[0] for h in e._held], [("pad", 2)])

    def test_a_held_note_lets_go_by_itself_after_10_seconds(self):
        self.hw.press_pad(0)
        self.box.run(5)
        self.assertEqual(len(self.engine._held), 1)
        self.box.run(5.2)
        self.assertEqual(self.engine._held, [])
        self.hw.release_pad(0)
        self.box.run(0.05)

    def test_from_code_a_hold_sound_plays_for_its_decay_then_lets_go(self):
        box.sounds["pad"].play()
        self.box.run(0.1)
        self.assertEqual(self.hw.released, [])
        self.box.run(0.3)
        self.assertEqual(len(self.hw.released), 1)
        self.assertEqual(self.engine._held, [])

    def test_stop_fades_out_held_notes(self):
        self.hw.press_pad(0)
        self.box.run(0.05)
        box.sounds["pad"].stop()
        self.assertEqual(self.engine._held, [])
        self.assertTrue(self.hw.released)
        self.hw.release_pad(0)
        self.box.run(0.05)

    def test_an_ordinary_sound_still_cuts_itself_on_a_re_hit(self):
        self.pad(1)
        self.pad(1)
        self.assertEqual(len(self.hw.released), 1)
        self.assertEqual(self.engine._held, [])


class Notes(BoxCase):
    PROJECT = project()

    def test_play_a_note_from_code_leaves_the_sound_as_it_is(self):
        box.sounds["kick"].play("E3")
        self.assertAlmostEqual(self.hw.played[-1][0].frequency, 164.81)
        self.assertEqual(self.engine.project["sounds"]["kick"]["pitch"], 55)
        box.sounds["kick"].play(100)
        self.assertEqual(self.hw.played[-1][0].frequency, 100)
        with self.assertRaises(ValueError):
            box.sounds["kick"].play("Z9")

    def test_note_sets_the_pitch_and_reads_back_the_name(self):
        s = box.sounds["kick"]
        self.assertIsNone(s.note)
        s.note = "a2"
        self.assertEqual((s.note, s.pitch), ("A2", 110.0))
        s.pitch = 60                                   # a pitch in Hz replaces the name
        self.assertIsNone(s.note)
        with self.assertRaises(ValueError):
            s.note = "nope"

    def test_a_layer_with_semis_follows_the_note(self):
        box.sounds["keys"].play("C4")
        main, layer = self.hw.played[-1]
        self.assertAlmostEqual(layer.frequency, main.frequency * 2, places=2)
        box.sounds["keys"].note = "G2"
        self.pad(2)
        main, layer = self.hw.played[-1]
        self.assertAlmostEqual(layer.frequency, 98.0 * 2, places=1)

    def test_rise_starts_low_and_climbs(self):
        self.pad(3)
        bend = self.hw.played[-1][0].settings["bend"].settings
        self.assertEqual(bend["scale"], -2)
        self.assertGreater(bend["waveform"][0], 30000)                 # all the way down at the start
        self.assertEqual(bend["waveform"][-1], 0)

    def test_the_filter_mode_picks_the_biquad(self):
        self.pad(4)
        f = self.hw.played[-1][0].settings["filter"]
        self.assertEqual(f.args[0], "high_pass")
        self.assertEqual(f.settings["Q"], 1.5)

    def test_a_note_set_from_the_app_moves_the_pitch(self):
        self.box.send(set="sounds.kick.note", v="C2")
        self.box.run(0.05)
        self.assertTrue(self.box.link.messages("ack")[-1]["ok"])
        s = self.engine.project["sounds"]["kick"]
        self.assertEqual((s["note"], s["pitch"]), ("C2", 65.41))
        self.box.send(set="sounds.kick.note", v="Q2")
        self.box.run(0.05)
        self.assertFalse(self.box.link.messages("ack")[-1]["ok"])


    def test_a_pitch_set_from_the_app_replaces_the_note(self):
        self.box.send(set="sounds.keys.pitch", v=300)
        self.box.run(0.05)
        self.assertTrue(self.box.link.messages("ack")[-1]["ok"])
        s = self.engine.project["sounds"]["keys"]
        self.assertEqual((s["pitch"], s["note"]), (300, None))


class Make(BoxCase):
    PROJECT = project()

    def setUp(self):
        use_stub_presets(self, STUB)
        super().setUp()

    def test_make_creates_a_sound_from_a_preset(self):
        s = box.sounds.make("bass", like="pluck_bass", note="A1", bright=1)
        self.assertEqual(s.name, "bass")
        got = self.engine.project["sounds"]["bass"]
        self.assertEqual((got["wave"], got["note"], got["pitch"], got["tone_hz"], got["like"]),
                         ("square", "A1", 55.0, 1273, "pluck_bass"))
        box.pads.assign(5, "bass")
        self.pad(5)
        self.assertEqual(len(self.hw.played[-1]), 2)

    def test_make_replaces_a_sound_in_place(self):
        old = self.engine.project["sounds"]["kick"]
        box.sounds.make("kick", like="pluck")
        self.assertIs(self.engine.project["sounds"]["kick"], old)
        self.assertEqual(old["wave"], "saw")

    def test_a_wrong_preset_name_says_the_closest(self):
        with self.assertRaises(ValueError) as caught:
            box.sounds.make("bass", like="plunk")
        self.assertIn('Did you mean "pluck"?', str(caught.exception))
        self.assertNotIn("bass", self.engine.project["sounds"])

    def test_like_in_a_sound_the_app_sends(self):
        self.box.send(set="sounds.kick", v={"like": "soft_pad", "moves": {"length": -1}})
        self.box.run(0.05)
        self.assertTrue(self.box.link.messages("ack")[-1]["ok"])
        s = self.engine.project["sounds"]["kick"]
        self.assertEqual((s["hold"], s["release_ms"]), (True, 750.0))
        self.assertNotIn("moves", s)


class OldProjects(BoxCase):
    def test_the_starter_still_loads_with_no_messages(self):
        logs = [m["log"] for m in self.box.link.messages("log") if m["log"].startswith("project:")]
        self.assertEqual(logs, [])
        for s in self.engine.project["sounds"].values():
            self.assertFalse(s["hold"])


if __name__ == "__main__":
    unittest.main()
