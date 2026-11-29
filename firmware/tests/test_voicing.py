"""The full synth upgrade: chords, unison, filter sweep and wobble, glide, vibrato, ring, the new waves, notes from code
ringing together, box.on_step and box.music. Pure parts run on CPython; the engine parts on the pretend box. Run from
the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import engine as enginemod, hooks, project as projectmod, sound, voicing  # noqa: E402


def built(fields):
    errors = []
    s = projectmod.normalize_sound(fields, "s", errors)
    return s, errors


def lfo_values(lfo):
    """The cutoffs (or bends) a cutoff LFO's table plays, in its own units."""
    st = lfo.settings
    return [v / 32767.0 * st["scale"] + st["offset"] for v in st["waveform"]]


class Pure(unittest.TestCase):
    def test_chords_and_unison_spread(self):
        self.assertEqual(voicing.spread({"chord": "min7"}), [(0, 0.0), (3, 0.0), (7, 0.0), (10, 0.0)])
        self.assertEqual(voicing.spread({"voices": 3, "detune_cents": 10}), [(0, -10.0), (0, 0.0), (0, 10.0)])
        self.assertEqual(voicing.spread({"voices": 2, "detune_cents": 0}), [(0, 0.0), (0, 0.0)])
        self.assertEqual(voicing.spread({}), [(0, 0.0)])

    def test_a_wobble_in_time_follows_the_beat(self):
        self.assertAlmostEqual(voicing.wobble_hz("1/8", 125), 4.0)        # 120 BPM: eighths are 250 ms
        self.assertAlmostEqual(voicing.wobble_hz("1/4", 125), 2.0)
        self.assertEqual(voicing.wobble_hz(0.3, 125), 0.3)

    def test_keys_and_scales(self):
        self.assertEqual(voicing.parse_key("A minor"), {"key": "A", "scale": "minor"})
        self.assertEqual(voicing.parse_key("f# minor pentatonic"), {"key": "F#", "scale": "minor_pent"})
        self.assertEqual(voicing.parse_key("Bb"), {"key": "Bb", "scale": "major"})
        self.assertIsNone(voicing.parse_key("H minor"))
        self.assertIsNone(voicing.parse_key("C sad"))
        self.assertEqual(voicing.scale_notes({"key": "A", "scale": "minor_pent"}, 3),
                         ["A3", "C4", "D4", "E4", "G4", "A4"])
        self.assertEqual(voicing.scale_notes({"key": "C", "scale": "major"}, 4)[-1], "C5")

    def test_the_project_checks_every_new_field(self):
        s, errors = built({"wave": "saw", "chord": "min7", "voices": 3, "wobble": {"rate": "1/3"},
                           "sweep": {"octaves": 9}, "vibrato": {"cents": 5000}, "ring_ratio": 0.1})
        self.assertEqual(s["voices"], 1)                                  # a chord plays 1 voice per note
        self.assertEqual(s["wobble"]["rate"], "1/8")
        self.assertIsNone(s["sweep"])                                     # the wobble moves the filter
        self.assertEqual(s["vibrato"]["cents"], 1200)
        self.assertEqual(s["ring_ratio"], 0.25)
        self.assertEqual(len(errors), 5, errors)
        s, errors = built({"chord": "jazz"})
        self.assertIsNone(s["chord"])
        self.assertIn("min7", errors[0])

    def test_invalid_voicing_fields_preserve_the_rest_of_an_imported_project(self):
        raw = {"name": "My song", "sounds": {"bass": {"wave": "saw", "chord": ["maj"]}},
               "music": {"key": "D", "scale": {"name": "major"}}}
        project, errors = projectmod.load(json.dumps(raw))
        self.assertEqual(project["name"], "My song")
        self.assertEqual(project["sounds"]["bass"]["wave"], "saw")
        self.assertIsNone(project["sounds"]["bass"]["chord"])
        self.assertEqual(project["music"], {"key": "D", "scale": "minor_pent"})
        self.assertTrue(any("bass.chord" in message for message in errors), errors)
        self.assertTrue(any("music.scale" in message for message in errors), errors)

    def test_music_is_checked(self):
        errors = []
        self.assertEqual(projectmod.check_music({"key": "Q", "scale": "sad"}, errors),
                         {"key": "A", "scale": "minor_pent"})
        self.assertEqual(len(errors), 2)
        p, errors = projectmod.load(json.dumps({"sounds": {"a": {}}}))
        self.assertEqual(p["music"], {"key": "A", "scale": "minor_pent"})


class Notes(unittest.TestCase):
    def notes(self, **fields):
        s, errors = built(dict({"wave": "saw", "pitch": 110}, **fields))
        self.assertEqual(errors, [])
        return sound.notes_for(s, None, **fields.pop("_args", {}))

    def test_a_chord_plays_its_notes_and_shares_the_level(self):
        notes = self.notes(chord="maj", volume=0.6)
        self.assertEqual(len(notes), 3)
        self.assertAlmostEqual(notes[1].frequency / notes[0].frequency, 2 ** (4 / 12.0))
        self.assertAlmostEqual(notes[0].settings["amplitude"].settings["scale"], 2 * 0.2)
        self.assertIs(notes[0].settings["envelope"], notes[1].settings["envelope"])
        self.assertIs(notes[0].settings["amplitude"], notes[1].settings["amplitude"])

    def test_unison_copies_are_detuned(self):
        notes = self.notes(voices=2, detune_cents=12)
        self.assertEqual(len(notes), 2)
        self.assertAlmostEqual(notes[1].frequency / notes[0].frequency, 2 ** (24 / 1200.0))
        self.assertIs(notes[0].settings.get("filter"), notes[1].settings.get("filter"))

    def test_a_sweep_moves_the_cutoff_and_stays_in_range(self):
        notes = self.notes(tone_hz=600, sweep={"octaves": 4, "ms": 200})
        f = notes[0].settings["filter"]
        lfo = f.settings["frequency"]
        self.assertTrue(lfo.settings["once"])
        vals = lfo_values(lfo)
        self.assertAlmostEqual(max(vals), 9600, delta=1)                  # 600 x 16, under the 9,700 top
        self.assertAlmostEqual(vals[-1], 600, delta=1)
        notes = self.notes(tone_hz=4000, sweep={"octaves": 4, "ms": 200})
        self.assertLessEqual(max(lfo_values(notes[0].settings["filter"].settings["frequency"])), sound.NOISE_TOP + 1)

    def test_a_wobble_loops_around_the_tone_in_time(self):
        s, _ = built({"wave": "saw", "pitch": 55, "tone_hz": 300, "wobble": {"rate": "1/8", "octaves": 2}})
        notes = sound.notes_for(s, None, step_ms=125)
        lfo = notes[0].settings["filter"].settings["frequency"]
        self.assertFalse(lfo.settings["once"])
        self.assertAlmostEqual(lfo.settings["rate"], 4.0)
        vals = lfo_values(lfo)
        self.assertAlmostEqual(min(vals), 75, delta=1)
        self.assertAlmostEqual(max(vals), 1200, delta=2)

    def test_glide_and_vibrato_ride_on_the_drop(self):
        s, _ = built({"wave": "saw", "pitch": 220, "glide_ms": 80, "drop": {"octaves": 1, "ms": 40},
                      "vibrato": {"rate_hz": 5, "cents": 30, "delay_ms": 200}})
        notes = sound.notes_for(s, None, glide_from=110)
        vib = notes[0].settings["bend"]
        self.assertEqual(vib.settings["rate"], 5)
        self.assertAlmostEqual(vib.settings["scale"].settings["scale"], 30 / 1200.0)   # fades in after 200 ms
        glide = vib.settings["offset"]
        self.assertAlmostEqual(glide.settings["scale"], -1.0)                  # from an octave below
        self.assertAlmostEqual(glide.settings["offset"].settings["scale"], 1)  # the drop under it
        plain = sound.notes_for(s, None)                                      # nothing to glide from
        self.assertIsNot(plain[0].settings["bend"].settings["offset"].settings.get("scale"), -1.0)

    def test_ring_and_new_waves(self):
        notes = self.notes(wave="sine", pitch=440, ring_ratio=3.5)
        self.assertEqual(notes[0].settings["ring_frequency"], 1540)
        notes = self.notes(wave="sine", pitch=4000, ring_ratio=3.5)            # 14 kHz: synthio would skip it
        self.assertNotIn("ring_frequency", notes[0].settings)
        for wave in sound.EXTRA_WAVES:
            t = sound.extra_wave(wave)
            self.assertIs(self.notes(wave=wave)[0].settings["waveform"], t)
            self.assertEqual(len(t), sound.SIZE)
            self.assertLessEqual(max(abs(v) for v in t), sound.AMP)
            self.assertGreater(max(abs(v) for v in t), sound.AMP - 2)
            self.assertLess(abs(sum(t)) / len(t), 3000, wave)                 # no big DC offset


SOUNDS = {
    "keys": {"wave": "triangle", "note": "C3", "decay_ms": 800},
    "lead": {"wave": "saw", "note": "A3", "hold": True, "glide_ms": 80, "decay_ms": 900},
    "pad": {"wave": "sine", "note": "C3", "hold": True, "release_ms": 200},
    "kick": {"wave": "sine", "pitch": 55, "decay_ms": 300},
}
MY_BOX = '''import box
steps = []


@box.on_step
def step(n):
    steps.append(n)


@box.on_pad
def chord(n):
    if n == 3:
        for note in ("C3", "E3", "G3"):
            box.sounds["pad"].play(note)
'''


class Engine(BoxCase):
    PROJECT = json.dumps({"sounds": SOUNDS, "pads": ["keys", "lead", "kick", "pad"] + [None] * 12})
    MY_BOX = MY_BOX

    def test_manual_sound_dispatches_a_due_step_before_starting(self):
        engine = self.engine
        now = engine.clock()
        played = []
        original = engine._play_beat_sounds

        def timed_step(at):
            played.append(at)
            return original(at)

        engine._play_beat_sounds = timed_step
        engine.beat.play(now + 50)
        engine.play_sound("keys")
        self.assertEqual(played, [])

        engine.beat._next_at = engine.clock()
        engine.play_sound("keys")
        self.assertEqual(len(played), 1)
        self.assertLessEqual(played[0], engine.clock())

    def test_screen_preparation_waits_for_a_beat_gap(self):
        engine = self.engine
        draws = []
        engine._draw = lambda *args: draws.append(args)
        now = engine.clock()
        budget = enginemod.SCREEN_PREP_MS + enginemod.SCREEN_GAP_MS

        engine.beat.play(now + budget - 1)
        engine._screen(now, True)
        self.assertEqual(draws, [])

        engine.beat.stop()
        engine.beat.play(now + budget)
        engine._screen(now, True)
        self.assertEqual(len(draws), 1)

    def test_wavetable_work_waits_for_a_gap_or_a_stopped_beat(self):
        engine = self.engine
        work_times = []
        engine._work = lambda: work_times.append(engine.clock())
        now = engine.clock()
        budget = enginemod.WAVE_WORK_MS + enginemod.SCREEN_GAP_MS

        engine.beat.play(now + budget - 1)
        engine.tick(now)
        self.assertEqual(work_times, [])

        engine.beat.stop()
        engine.beat.play(now + budget)
        engine.tick(now)
        self.assertEqual(work_times, [now])

        engine.beat.stop()
        engine.tick(now)
        self.assertEqual(work_times, [now, now])

    def test_notes_from_code_ring_together_up_to_four(self):
        for n in ("C3", "E3", "G3"):
            box.sounds["keys"].play(n)
        self.assertEqual(self.hw.released, [])
        box.sounds["keys"].play("E3")                       # the same note again cuts only that one
        self.assertEqual(len(self.hw.released), 1)
        self.assertAlmostEqual(self.hw.released[0][0].frequency, 164.81)
        for n in ("A3", "B3"):
            box.sounds["keys"].play(n)
        self.assertEqual(len(self.hw.released), 2)          # the fifth note lets the oldest go
        box.sounds["keys"].play()                           # a plain hit cuts them all
        self.assertEqual(len(self.hw.released), 6)
        box.sounds["keys"].play(up=12)
        self.assertAlmostEqual(self.hw.played[-1][0].frequency, 261.62, places=1)

    def test_a_gliding_sound_slides_from_its_last_note(self):
        self.hw.press_pad(1)
        self.box.run(0.05)
        self.hw.release_pad(1)
        self.box.run(0.01)
        box.sounds["lead"].play("C4")
        bend = self.hw.played[-1][0].settings["bend"]
        self.assertAlmostEqual(bend.settings["scale"], -0.25, places=2)       # A3 up to C4: from 3 semitones below

    def test_on_step_runs_on_every_step(self):
        self.engine.beat.tempo = 180
        self.key("PLAY")
        self.box.run(0.5)
        import my_box
        self.assertGreaterEqual(len(my_box.steps), 4)
        self.assertEqual(my_box.steps[:4], [0, 1, 2, 3])
        self.assertIn("step", hooks.summary())

    def test_hold_notes_played_by_an_on_pad_hook_end_with_the_pad(self):
        self.hw.press_pad(3)
        self.box.run(0.05)
        held = [e for e in self.engine._held if e[1] == "pad"]
        self.assertEqual(len(held), 4)                      # the pad's own hold note and the hook's chord
        self.hw.release_pad(3)
        self.box.run(0.05)
        self.assertEqual([e for e in self.engine._held if e[1] == "pad"], [])

    def test_music_key_and_scale(self):
        self.assertEqual(box.music.key, "A minor pentatonic")
        box.music.key = "C major"
        self.assertEqual(self.engine.project["music"], {"key": "C", "scale": "major"})
        self.assertEqual(box.music.scale(4)[:3], ["C4", "D4", "E4"])
        with self.assertRaises(ValueError):
            box.music.key = "sad"
        with self.assertRaises(AttributeError):
            box.music.tempo


if __name__ == "__main__":
    unittest.main()
