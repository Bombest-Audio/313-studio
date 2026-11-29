"""Note names, the wave bands and band-limited tables, presets read through like, and the new recipe fields.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boxcase  # noqa: E402,F401  (puts lib/ and sim/ on the path)
from sim import fake_synthio  # noqa: E402

fake_synthio.install()

import box  # noqa: E402
from box import notes, sound  # noqa: E402
from box import project as P  # noqa: E402

STUB_PRESETS = (
    ("pluck", "pluck", ("pop",), "a short plucked note",
     (("wave", "saw"), ("note", "C4"), ("attack_ms", 1), ("decay_ms", 250), ("tone_hz", 3000))),
    ("pluck_bass", "bass", ("hip_hop",), "a round bass with a quick start",
     (("wave", "square"), ("note", "C2"), ("decay_ms", 400), ("tone_hz", 900),
      ("layer", (("wave", "sine"), ("semis", -12), ("decay_ms", 400), ("volume", 0.4))))),
    ("soft_pad", "pad", ("lo_fi",), "a slow warm pad",
     (("wave", "triangle"), ("note", "C3"), ("attack_ms", 400), ("decay_ms", 3000), ("hold", True),
      ("release_ms", 1200))),
)


def use_stub_presets(case, stub=None):
    """Put a tiny presets module in place of lib/box/presets.py for one test, so these tests don't move when the
    real presets change. stub None: a box with no presets file at all."""
    old_module = sys.modules.get("box.presets")
    old_attr = getattr(box, "presets", None)
    sys.modules["box.presets"] = stub
    if stub is None:
        if hasattr(box, "presets"):
            delattr(box, "presets")
    else:
        box.presets = stub

    def restore():
        if old_module is None:
            sys.modules.pop("box.presets", None)
        else:
            sys.modules["box.presets"] = old_module
        if old_attr is not None:
            box.presets = old_attr
        elif hasattr(box, "presets"):
            delattr(box, "presets")
    case.addCleanup(restore)


def _fields(pairs):
    return {k: _fields(v) if isinstance(v, tuple) else v for k, v in pairs}


STUB = types.SimpleNamespace(names=lambda: [p[0] for p in STUB_PRESETS],
                             fields=lambda n: next((_fields(p[-1]) for p in STUB_PRESETS if p[0] == n), None))


def load_one(recipe, name="s"):
    errors = []
    s = P.normalize_sound(recipe, name, errors)
    return s, errors


class NoteNames(unittest.TestCase):
    def test_every_case_the_app_runs_too(self):
        """fixtures/note_names.json: app/test/soundRecipe.test.ts reads the same names the same way."""
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "note_names.json")) as f:
            cases = json.load(f)
        for c in cases:
            self.assertEqual(notes.midi(c["name"]), c["midi"], c["name"])
            try:
                got = notes.hz(c["name"])
            except ValueError:
                got = None
            self.assertEqual(got, c["hz"], c["name"])

    def test_music_signs_are_kept_as_plain_sharps_and_flats(self):
        self.assertEqual(notes.name(" b\u266d2 "), "B" + "b2")
        self.assertEqual(notes.name("C\u266f3"), "C#3")

    def test_a4_is_440_and_c4_is_middle_c(self):
        self.assertEqual(notes.hz("A4"), 440.0)
        self.assertEqual(notes.hz("C4"), 261.63)
        self.assertEqual(notes.hz("C3"), 130.81)
        self.assertEqual(notes.midi("C4"), 60)

    def test_sharps_flats_and_lower_case(self):
        self.assertEqual(notes.hz("F#2"), notes.hz("Gb2"))
        self.assertEqual(notes.hz("Bb4"), 466.16)
        self.assertEqual(notes.hz("c3"), notes.hz("C3"))
        self.assertEqual(notes.name("bb4"), "Bb4")

    def test_a_number_is_hz_never_a_midi_note(self):
        self.assertEqual(notes.hz(60), 60)
        self.assertEqual(notes.hz(220.5), 220.5)

    def test_names_it_can_not_read_say_what_a_note_looks_like(self):
        for bad in ("H2", "C", "", "C#", "Cx3", "C10", None, True, [3]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as caught:
                    notes.hz(bad)
                self.assertIn('like "C3"', str(caught.exception))

    def test_a_note_too_low_for_the_box_says_the_range(self):
        with self.assertRaises(ValueError) as caught:
            notes.hz("C0")
        self.assertIn("20 to 12000 Hz", str(caught.exception))

    def test_box_note_helper(self):
        self.assertEqual(box.note("A4"), 440.0)


class Bands(unittest.TestCase):
    def test_the_band_comes_from_the_pitch(self):
        self.assertEqual(notes.band(55), 0)
        self.assertEqual(notes.band(110), 0)
        self.assertEqual(notes.band(111), 1)
        self.assertEqual(notes.band(3520), 5)
        self.assertEqual(notes.band(4000), 5)
        self.assertEqual(notes.band(5000), len(notes.BAND_TOPS))       # a sine

    def test_no_harmonic_passes_9_khz_at_the_top_of_its_band(self):
        for wave in sound.BAND_WAVES:
            for b, top in enumerate(notes.BAND_TOPS):
                ks = [k for k, _ in notes.harmonics(wave, b)]
                self.assertTrue(ks)
                self.assertLessEqual(max(ks) * top, notes.HARM_TOP)

    def test_a_square_has_only_odd_harmonics_and_a_pulse_misses_every_fourth(self):
        self.assertTrue(all(k % 2 for k, _ in notes.harmonics("square", 0)))
        self.assertNotIn(4, [k for k, _ in notes.harmonics("pulse", 0)])
        self.assertIn(2, [k for k, _ in notes.harmonics("pulse", 0)])

    def test_tables_are_512_samples_and_full_scale(self):
        for wave in sound.BAND_WAVES:
            t = sound.build_band(wave, 2)
            self.assertEqual(t.typecode, "h")
            self.assertEqual(len(t), sound.SIZE)
            self.assertLessEqual(max(abs(v) for v in t), sound.AMP)
            self.assertGreater(max(abs(v) for v in t), sound.AMP * 0.99)

    def test_the_saw_still_rises(self):
        t = sound.build_band("saw", 0)
        self.assertLess(t[40], t[200])
        self.assertLess(t[200], t[400])


class BandTables(unittest.TestCase):
    def setUp(self):
        self.reset()
        self.addCleanup(self.reset)

    @staticmethod
    def reset():
        sound._bands.clear()
        del sound._band_order[:], sound._queue[:], sound._wanted[:], sound._extra_queue[:]
        sound._job = sound._extra_job = None

    def finish_work(self):
        passes = 0
        while sound.work():
            passes += 1
            self.assertLess(passes, 200)
        return passes

    def note(self, recipe):
        s, _ = load_one(recipe)
        return sound.notes_for(s, fake_synthio.Synthesizer())

    def test_a_low_and_a_high_saw_play_different_tables(self):
        self.note({"wave": "saw", "pitch": 100})
        self.note({"wave": "saw", "pitch": 1000})
        self.finish_work()
        low = self.note({"wave": "saw", "pitch": 100})[0].settings["waveform"]
        high = self.note({"wave": "saw", "pitch": 1000})[0].settings["waveform"]
        self.assertIsNot(low, high)
        self.assertIs(low, sound._bands[("saw", 0)])
        self.assertIs(high, sound._bands[("saw", notes.band(1000))])

    def test_a_hit_never_builds_even_a_short_band(self):
        first = self.note({"wave": "saw", "pitch": 1000})[0].settings["waveform"]   # 10 harmonics: still 70 ms on the box
        self.assertIs(first, sound.WAVES["triangle"])
        self.assertEqual(sound._bands, {})
        self.finish_work()
        self.assertIs(self.note({"wave": "saw", "pitch": 1000})[0].settings["waveform"],
                      sound._bands[("saw", notes.band(1000))])

    def test_extra_waves_are_built_at_load_or_by_work(self):
        sound._extras.clear()
        del sound._extra_queue[:]
        sound.prepare({"a": load_one({"wave": "organ", "pitch": 200})[0],
                       "b": load_one({"wave": "saw", "pitch": 100, "layer": {"wave": "warm", "pitch": 50}})[0]})
        self.assertEqual(sorted(sound._extras), ["organ", "warm"])
        sound.prepare({"c": load_one({"wave": "dirty", "pitch": 200})[0]}, False)
        self.assertNotIn("dirty", sound._extras)
        self.assertEqual(sound._extra_queue, ["dirty"])
        self.finish_work()
        self.assertIn("dirty", sound._extras)
        self.assertEqual(sound._extra_queue, [])
        self.assertEqual(list(sound._extras["dirty"]), list(sound.extra_wave("dirty")))

    def test_a_hit_on_an_unbuilt_extra_wave_plays_a_stand_in(self):
        sound._extras.clear()
        del sound._extra_queue[:]
        sound._extra_job = None
        first = self.note({"wave": "organ", "pitch": 200})[0].settings["waveform"]
        self.assertIs(first, sound.WAVES["sine"])
        self.assertEqual(sound._extra_queue, ["organ"])
        passes = self.finish_work()
        self.assertGreaterEqual(passes, sound.SIZE // sound.EXTRA_STEP - 1)    # in pieces, never at once
        built = sound._extras["organ"]
        sound._extras.clear()
        self.assertEqual(list(built), list(sound.extra_wave("organ")))
        self.assertIs(self.note({"wave": "organ", "pitch": 200})[0].settings["waveform"], sound._extras["organ"])

    def test_the_band_is_picked_from_the_pitch_the_note_lands_on(self):
        sound.prepare({"s": load_one({"wave": "square", "pitch": 200})[0]})
        n = self.note({"wave": "square", "pitch": 200, "drop": {"octaves": 3, "ms": 50}})[0]
        self.assertIs(n.settings["waveform"], sound._bands[("square", 1)])

    def test_a_hit_never_builds_a_long_table_it_plays_a_stand_in_until_work_has(self):
        first = self.note({"wave": "saw", "pitch": 60})[0].settings["waveform"]
        self.assertIs(first, sound.WAVES["triangle"])
        self.assertEqual(sound._bands, {})
        passes = self.finish_work()
        self.assertGreaterEqual(passes, len(notes.harmonics("saw", 0)) // sound.STEP_HARMONICS - 1)
        self.assertIs(self.note({"wave": "saw", "pitch": 60})[0].settings["waveform"], sound._bands[("saw", 0)])

    def test_a_queued_band_plays_a_higher_band_meanwhile(self):
        sound.prepare({"s": load_one({"wave": "saw", "pitch": 1000})[0]})
        n = self.note({"wave": "saw", "pitch": 60})[0]
        self.assertIs(n.settings["waveform"], sound._bands[("saw", notes.band(1000))])
        self.finish_work()
        self.assertIn(("saw", 0), sound._bands)

    def test_prepare_while_playing_only_queues(self):
        sound.prepare({"s": load_one({"wave": "pulse", "pitch": 70})[0]}, False)
        self.assertEqual(sound._bands, {})
        self.assertEqual(sound._queue, [("pulse", 0)])
        self.finish_work()
        self.assertIn(("pulse", 0), sound._bands)
        self.assertEqual(sound.build_band("pulse", 0), sound._bands[("pulse", 0)])   # the same table, in pieces

    def test_very_high_notes_play_a_sine(self):
        n = self.note({"wave": "saw", "pitch": 6000})[0]
        self.assertIs(n.settings["waveform"], sound.WAVES["sine"])

    def test_prepare_builds_what_the_sounds_play_and_never_more_than_the_limit(self):
        sounds = {"n%d" % i: load_one({"wave": w, "pitch": 55 * 2 ** i})[0]
                  for i, w in enumerate(("saw", "saw", "saw", "square", "square", "pulse", "pulse", "pulse"))}
        sound.prepare(sounds)
        self.assertEqual(len(sound._bands), sound.TABLE_LIMIT)
        for recipe in sounds.values():                 # every one still plays a table of its own wave or a sine
            n = sound.notes_for(recipe, None)[0]
            self.assertEqual(len(n.settings["waveform"]), sound.SIZE)
        self.assertLessEqual(len(sound._bands), sound.TABLE_LIMIT)

    def test_a_drum_project_builds_no_band_tables(self):
        sound.prepare({"kick": load_one({"wave": "sine", "pitch": 50})[0]})
        self.assertEqual(sound._bands, {})


class NewFields(unittest.TestCase):
    def test_old_sounds_load_as_before_with_the_new_fields_off(self):
        s, errors = load_one({"wave": "saw", "pitch": 110, "decay_ms": 300})
        self.assertEqual(errors, [])
        self.assertEqual((s["hold"], s["release_ms"], s["filter"], s["note"], s["like"]),
                         (False, 150, "low", None, None))

    def test_note_wins_over_pitch(self):
        s, errors = load_one({"wave": "saw", "pitch": 99, "note": "a2"})
        self.assertEqual(errors, [])
        self.assertEqual((s["pitch"], s["note"]), (110.0, "A2"))

    def test_a_note_it_can_not_read_keeps_the_pitch(self):
        s, errors = load_one({"wave": "saw", "pitch": 99, "note": "Q9"})
        self.assertEqual((s["pitch"], s["note"]), (99, None))
        self.assertIn("sounds.s.note", errors[0])
        s, errors = load_one({"note": 60})
        self.assertIsNone(s["note"])
        self.assertTrue(errors)

    def test_a_rise_is_a_negative_drop(self):
        s, errors = load_one({"drop": {"octaves": -2, "ms": 300}})
        self.assertEqual(errors, [])
        self.assertEqual(s["drop"]["octaves"], -2)
        s, errors = load_one({"drop": {"octaves": -5, "ms": 300}})
        self.assertEqual(s["drop"]["octaves"], -4)

    def test_filter_and_hold_are_checked(self):
        s, errors = load_one({"filter": "notch", "hold": "yes"})
        self.assertEqual((s["filter"], s["hold"]), ("low", False))
        self.assertEqual(len(errors), 2)
        s, errors = load_one({"release_ms": 9000})
        self.assertEqual(s["release_ms"], 3000)

    def test_synth_resonance_stops_at_2_and_noise_keeps_its_range(self):
        s, errors = load_one({"wave": "pulse", "resonance": 5})
        self.assertEqual(s["resonance"], 2.0)
        self.assertIn("up to 2", errors[0])
        s, errors = load_one({"wave": "noise", "resonance": 5})
        self.assertEqual((s["resonance"], errors), (5, []))

    def test_layer_semis_is_checked(self):
        s, errors = load_one({"layer": {"wave": "sine", "semis": 40}})
        self.assertEqual(s["layer"]["semis"], 24)
        s, errors = load_one({"layer": {"wave": "sine", "pitch": 300}})
        self.assertIsNone(s["layer"]["semis"])

    def test_moves_in_a_file_are_applied_once_and_not_kept(self):
        s, errors = load_one({"wave": "saw", "tone_hz": 1000, "moves": {"bright": 2}})
        self.assertEqual(errors, [])
        self.assertEqual(s["tone_hz"], 2000)
        self.assertNotIn("moves", s)
        again, _ = load_one(s)
        self.assertEqual(again, s)

    def test_a_wrong_move_gets_the_closest_name(self):
        s, errors = load_one({"moves": {"brigth": 1, "lower": 1, "fat": 9}})
        text = " | ".join(errors)
        self.assertIn("Did you mean bright?", text)
        self.assertIn('Use octave (-1 is lower)', text)
        self.assertIn("so it used 3", text)
        self.assertIsNotNone(s["layer"])


class Presets(unittest.TestCase):
    def setUp(self):
        use_stub_presets(self, STUB)

    def test_like_starts_from_the_preset_and_given_fields_win(self):
        s, errors = load_one({"like": "pluck", "decay_ms": 100})
        self.assertEqual(errors, [])
        self.assertEqual((s["wave"], s["decay_ms"], s["tone_hz"], s["note"], s["like"]),
                         ("saw", 100, 3000, "C4", "pluck"))
        self.assertEqual(s["pitch"], 261.63)

    def test_a_pitch_given_with_like_wins_over_the_presets_note(self):
        s, _ = load_one({"like": "pluck", "pitch": 300})
        self.assertEqual((s["pitch"], s["note"]), (300, None))

    def test_a_presets_layer_and_hold_come_through(self):
        s, _ = load_one({"like": "pluck_bass", "note": "E1"})
        self.assertEqual(s["layer"]["semis"], -12)
        self.assertEqual(s["pitch"], 41.2)
        self.assertTrue(load_one({"like": "soft_pad"})[0]["hold"])

    def test_like_then_moves(self):
        s, _ = load_one({"like": "pluck", "moves": {"length": 1}})
        self.assertEqual(s["decay_ms"], 400.0)

    def test_an_unknown_preset_gets_the_closest_name(self):
        s, errors = load_one({"like": "plcuk"})
        self.assertIn('Did you mean "pluck"?', errors[0])
        self.assertIsNone(s["like"])
        self.assertEqual(s["wave"], "sine")

    def test_with_no_presets_module_like_is_ignored_and_said(self):
        use_stub_presets(self, None)               # an import of it fails, as on a box without the file
        s, errors = load_one({"like": "pluck"})
        self.assertIn("no presets", errors[0])
        self.assertEqual(s["wave"], "sine")


if __name__ == "__main__":
    unittest.main()
