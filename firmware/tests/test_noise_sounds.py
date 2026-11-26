"""The synth waves students build sounds from (sine, triangle, square, saw, noise) and the pad name.
Noise is ring noise: a 4,096-sample white table at 1:1 times the 1,024-sample noise table as the ring, so it never
repeats within a hit and every hit is different. Every note is a gate (sustain 0, 20 ms release) with decay_ms read as
T60 by an exponential amplitude LFO, a pitch drop falls exponentially, and no filter sits above 9,700 Hz.
docs/research-drum-synthesis.md has the why. A pad press also shows the sound's name left of the grid.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import array
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import sound  # noqa: E402  (boxcase installs the pretend synthio first)
from sim import fake_synthio  # noqa: E402
from sim.fake_synthio import Synthesizer  # noqa: E402

RATE = 22050
HALF_SECOND = RATE // 2


def full(recipe):
    """The fields project.py fills in when it loads a sound."""
    out = {"attack_ms": 1, "decay_ms": 200, "volume": 0.8}
    out.update(recipe)
    return out


def correlation(x, lag):
    """How alike x is to itself `lag` samples later (1 = it repeats exactly)."""
    a, b = x[:-lag], x[lag:]
    num = sum(p * q for p, q in zip(a, b))
    den = (sum(p * p for p in a) * sum(q * q for q in b)) ** 0.5
    return abs(num) / den if den else 0.0


def repeat_lags(note):
    """The lags at which a note's tables could line up again within half a second: whole passes of the main table,
    of the ring, and of the old 1.618 noise read (633 samples)."""
    lags = {633, 1266}
    main = note.settings["waveform_loop_end"] if "waveform_loop_end" in note.settings else len(note.settings["waveform"])
    lags.update(range(main, HALF_SECOND, main))
    ring = note.settings.get("ring_waveform")
    if ring is not None:
        period = RATE / note.settings["ring_frequency"]            # one pass of the ring table, in samples
        lags.update(int(round(k * period)) + d for k in range(1, int(HALF_SECOND / period)) for d in (-1, 0, 1))
    return sorted(lag for lag in lags if 0 < lag < HALF_SECOND - 1000)


class NoiseVoice(unittest.TestCase):
    def notes(self, recipe):
        return sound.notes_for(full(recipe), Synthesizer())

    def test_noise_plays_its_long_table_one_sample_at_a_time_whatever_its_pitch(self):
        for pitch in (1500, 9000):
            note = self.notes({"wave": "noise", "pitch": pitch})[0]
            self.assertAlmostEqual(note.frequency, RATE / len(note.settings["waveform"]))
            self.assertEqual(len(note.settings["waveform"]), sound.NOISE_MAIN)

    def test_noise_rings_with_the_noise_table(self):
        note = self.notes({"wave": "noise", "pitch": 4000})[0]
        self.assertIs(note.settings["ring_waveform"], sound.WAVES["noise"])
        self.assertAlmostEqual(note.settings["ring_frequency"], sound.RING_HZ)
        self.assertGreaterEqual(len(note.settings["waveform"]), 4)       # shorter, and synthio skips the ring

    def test_ring_noise_does_not_repeat_within_half_a_second(self):
        note = self.notes({"wave": "noise", "pitch": 4000})[0]
        x = fake_synthio.dds_samples(note, HALF_SECOND)
        worst = max(correlation(x, lag) for lag in repeat_lags(note))
        self.assertLess(worst, 0.1)

    def test_the_check_would_catch_noise_that_repeats(self):
        """Without the ring, the main table alone repeats every 4,096 samples."""
        note = self.notes({"wave": "noise", "pitch": 4000})[0]
        del note.settings["ring_waveform"]
        x = fake_synthio.dds_samples(note, HALF_SECOND)
        self.assertGreater(correlation(x, sound.NOISE_MAIN), 0.99)

    def test_noise_goes_through_a_band_at_its_pitch(self):
        band = self.notes({"wave": "noise", "pitch": 1500})[0].settings["filter"]
        self.assertEqual(band.args[0], "band_pass")
        self.assertEqual(band.settings["frequency"], 1500)

    def test_no_band_or_tone_sits_above_9700_hz(self):
        for recipe in ({"wave": "noise", "pitch": 15000}, {"wave": "noise", "pitch": 9000, "tone_hz": 20000},
                       {"wave": "saw", "pitch": 220, "tone_hz": 12000}):
            with self.subTest(recipe=recipe):
                filt = self.notes(recipe)[0].settings["filter"]
                self.assertLessEqual(filt.settings["frequency"], 9700)

    def test_a_tone_setting_on_noise_is_still_a_low_pass(self):
        filt = self.notes({"wave": "noise", "pitch": 9000, "tone_hz": 2000})[0].settings["filter"]
        self.assertEqual(filt.args[0], "low_pass")
        self.assertEqual(filt.settings["frequency"], 2000)

    def test_a_noise_layer_gets_its_own_band_and_ring(self):
        body, layer = self.notes({"wave": "sine", "pitch": 180,
                                  "layer": {"wave": "noise", "pitch": 4000, "decay_ms": 150, "volume": 0.7}})
        self.assertNotIn("filter", body.settings)
        self.assertNotIn("ring_waveform", body.settings)
        self.assertIn("ring_waveform", layer.settings)
        self.assertEqual(layer.settings["filter"].settings["frequency"], 4000)

    def test_tonal_sounds_play_at_their_pitch_with_no_filter(self):
        note = self.notes({"wave": "sine", "pitch": 55})[0]
        self.assertEqual(note.frequency, 55)
        self.assertNotIn("filter", note.settings)


class Envelope(unittest.TestCase):
    def note(self, **recipe):
        return sound.notes_for(full(dict({"wave": "sine", "pitch": 110}, **recipe)), Synthesizer())[0]

    def test_a_note_is_a_gate_that_lets_go_in_20_ms(self):
        env = self.note(decay_ms=900).settings["envelope"].settings
        self.assertEqual(env["sustain_level"], 0)
        self.assertEqual(env["release_time"], 0.02)                       # not the decay: a choke cuts at once
        self.assertGreater(env["decay_time"], 0.9)                        # the gate outlasts the T60

    def test_decay_is_a_60_db_fall_over_decay_ms(self):
        amp = self.note(decay_ms=400, volume=1.0).settings["amplitude"]
        s = amp.settings
        points = [v * 2 / 32768 for v in s["waveform"]]                   # played with scale 2
        dur = 1000.0 / s["rate"]
        gate = sound.gate_ms(1, 400)

        def level(t):                                                     # what amplitude x gate gives at t ms
            pos = (t + sound.LEAD_MS) / dur * 32
            i = min(int(pos), 31)
            v = points[i] + (points[i + 1] - points[i]) * (pos - i)
            return v * max(0.0, 1 - max(0.0, t - 1) / gate)
        self.assertAlmostEqual(level(0), 1.0, places=2)
        for t, want_db in ((101, -15), (201, -30), (301, -45)):
            got = 20 * __import__("math").log10(level(t))
            self.assertAlmostEqual(got, want_db, delta=1.0)

    def test_the_amplitude_never_asks_synthio_for_more_than_full(self):
        for decay in (5, 30, 200, 2000, 5000):
            s = self.note(decay_ms=decay, volume=1.0).settings["amplitude"].settings
            self.assertLessEqual(max(s["waveform"]) / 32768 * s["scale"], 32767 / 32768)

    def test_lfos_start_at_phase_0_and_their_first_read_is_the_hit(self):
        """synthio moves an LFO one block before it reads it, so the tables start one block early."""
        note = self.note(drop={"octaves": 2, "ms": 60}, volume=1.0)
        for lfo in (note.settings["amplitude"], note.settings["bend"]):
            self.assertEqual(lfo.settings["phase_offset"], 0)
            pos = lfo.first_read() * 32
            table = lfo.settings["waveform"]
            first = table[int(pos)]
            self.assertGreater(first, 0.9 * table[0])                       # still at the top on the first block

    def test_the_pitch_drop_is_exponential(self):
        """How far above its pitch the note is (in Hz, as a share of the pitch) shrinks by the same factor in each
        equal step of time: drumlab common.drop_lfo's shape."""
        pts = sound.drop_points(2, 60)
        above = [2 ** (2 * p / 32767) - 1 for p in pts]
        lead = int(sound.LEAD_MS / (60 + sound.LEAD_MS) * 32) + 1
        ratios = [b / a for a, b in zip(above[lead:-2], above[lead + 1:-1])]
        for r in ratios:
            self.assertAlmostEqual(r, ratios[0], delta=0.02)
        self.assertLess(ratios[0], 1)
        self.assertEqual(pts[-1], 0)                                       # lands on the pitch

    def test_tables_are_arrays_the_collector_does_not_walk(self):
        note = self.note(drop={"octaves": 1, "ms": 40})
        for t in (note.settings["waveform"], note.settings["amplitude"].settings["waveform"],
                  note.settings["bend"].settings["waveform"], sound.WAVES["noise"], sound.NOISE_MAIN_TABLE):
            self.assertIsInstance(t, array.array)
            self.assertEqual(t.typecode, "h")

    def test_lfo_tables_are_reused_not_rebuilt_on_every_hit(self):
        a = self.note(decay_ms=333).settings["amplitude"].settings["waveform"]
        b = self.note(decay_ms=333).settings["amplitude"].settings["waveform"]
        self.assertIs(a, b)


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
