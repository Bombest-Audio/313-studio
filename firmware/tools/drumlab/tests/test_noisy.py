"""Tests for the noise/metal family: models/noise.py, models/metal.py, models/clap.py, options/noisy.py."""
import re
import unittest

import numpy as np
from scipy import signal

from drumlab import common
from drumlab.models import clap, metal, noise
from drumlab.options import noisy

RATE = common.MODEL_RATE
LICENCES = {"MIT port of Plaits (c) Emilie Gillet",
            "STK (c) Perry Cook and Gary Scavone, notice in CREDITS", "original"}
BANNED = re.compile(r"808|909|707|606|727|linn|roland|korg|op-1|\u2014|\u2013", re.I)


def tail_below(x: np.ndarray, rate: int, db: float = -60.0, window_ms: float = 2.0) -> bool:
    """True when the last window_ms of x peaks at least `db` under the whole render's peak."""
    w = int(window_ms * rate / 1000.0)
    return np.max(np.abs(x[-w:])) <= common.undb(db) * np.max(np.abs(x))


class NoiseTests(unittest.TestCase):
    def test_white_deterministic_and_peak(self):
        a, b = noise.white(10000, 3), noise.white(10000, 3)
        np.testing.assert_array_equal(a, b)
        self.assertAlmostEqual(float(np.max(np.abs(a))), 1.0)
        self.assertFalse(np.array_equal(a, noise.white(10000, 4)))

    def test_pink_slope(self):
        for rate in (RATE, common.BOX_RATE):
            x = noise.pinked(rate * 8, 5, rate)
            self.assertTrue(np.all(np.isfinite(x)))
            self.assertLessEqual(np.max(np.abs(x)), 1.0 + 1e-12)
            f, pxx = signal.welch(x, fs=rate, nperseg=8192)
            sel = (f >= 50) & (f <= 0.4 * rate)
            slope_db_per_oct = np.polyfit(np.log2(f[sel]), 10 * np.log10(pxx[sel]), 1)[0]
            self.assertAlmostEqual(slope_db_per_oct, -3.01, delta=0.3, msg=f"rate {rate}")
            # the filter itself stays within 1 dB of the ideal line
            fr = np.geomspace(40, 0.4 * rate, 200)
            _, h = signal.sosfreqz(noise.pink_sos(rate), worN=fr, fs=rate)
            dev = 20 * np.log10(np.abs(h)) + 10 * np.log10(fr)
            self.assertLess(np.ptp(dev - dev.mean()), 2.0)

    def test_bandpass_peak_is_0db(self):
        b, a = noise._rbj("BAND_PASS", 1100.0, 2.0, RATE)
        _, h = signal.freqz(b, a, worN=[1100.0], fs=RATE)
        self.assertAlmostEqual(abs(h[0]), 1.0, places=6)

    def test_render(self):
        for color in ("white", "pink"):
            x = noise.render({"color": color, "ms": 200}, 1)
            np.testing.assert_array_equal(x, noise.render({"color": color, "ms": 200}, 1))
            self.assertLessEqual(np.max(np.abs(x)), 1.0)


class MetalTests(unittest.TestCase):
    def test_frequencies_whole_cycles(self):
        for f in metal.frequencies():
            cycles = f * metal.LOOP_LEN / common.BOX_RATE
            self.assertAlmostEqual(cycles, round(cycles), places=9)
        self.assertEqual(len(set(metal.frequencies())), 6)
        for f, r in zip(metal.frequencies(), metal.RATIOS):
            self.assertLessEqual(abs(f - metal.BASE_HZ * r), metal.GRID_HZ / 2 + 1e-9)

    def test_loop_seam(self):
        """The loop is exactly whole cycles: the waveform continued past the end repeats the start, and the step
        across the seam (last -> first) differs from the true next step by under 1% of full scale."""
        ext = metal.loop_samples(extra=2)
        loop = ext[:metal.LOOP_LEN]
        self.assertLess(abs(ext[metal.LOOP_LEN] - loop[0]), 0.01)
        self.assertLess(abs(ext[metal.LOOP_LEN + 1] - loop[1]), 0.01)
        seam_step = loop[0] - loop[-1]
        true_step = ext[metal.LOOP_LEN] - ext[metal.LOOP_LEN - 1]
        self.assertLess(abs(seam_step - true_step), 0.01)

    def test_loop_table(self):
        t = metal.loop_table()
        self.assertEqual(t.pack, "loop")
        self.assertEqual(t.rate, common.BOX_RATE)
        self.assertEqual(len(t.data), metal.LOOP_LEN)
        self.assertLessEqual(len(t.data), common.MAX_TABLE)
        self.assertLessEqual(np.max(np.abs(t.data)), 1.0)
        np.testing.assert_array_equal(t.data, metal.loop_table().data)

    def test_no_energy_above_nyquist_band(self):
        x = metal.loop_samples()
        spec = np.abs(np.fft.rfft(x))
        f = np.fft.rfftfreq(len(x), 1.0 / common.BOX_RATE)
        self.assertLess(spec[f > 0.95 * common.BOX_RATE / 2].max(), 1e-6 * spec.max())

    def test_render(self):
        x = metal.render({"ms": 100}, 2)
        np.testing.assert_array_equal(x, metal.render({"ms": 100}, 2))
        self.assertTrue(np.all(np.isfinite(x)))
        self.assertLessEqual(np.max(np.abs(x)), 1.0)


class ClapTests(unittest.TestCase):
    def test_deterministic_peak_finite(self):
        x = clap.render(seed=4)
        np.testing.assert_array_equal(x, clap.render(seed=4))
        self.assertTrue(np.all(np.isfinite(x)))
        self.assertLessEqual(np.max(np.abs(x)), 1.0)
        self.assertFalse(np.array_equal(x, clap.render(seed=5)))

    def test_decays_within_length(self):
        self.assertTrue(tail_below(clap.render(), RATE))

    def test_burst_envelope_peaks(self):
        p = clap.DEFAULTS
        env = clap.burst_envelope(RATE, 60, p["times_ms"], p["peaks"], p["rise_ms"], p["tau_ms"])
        for t0 in p["times_ms"]:
            i = int(round((t0 + p["rise_ms"]) * RATE / 1000.0))
            lo, hi = max(0, i - 5), i + 5
            self.assertLessEqual(abs(int(np.argmax(env[lo:hi])) + lo - i), 1, msg=f"burst at {t0} ms")
        self.assertAlmostEqual(float(env.max()), 1.0)
        self.assertEqual(env[0], 0.0)

    def test_tail_silent_before_delay(self):
        _, tail = clap.parts()
        d = int(clap.DEFAULTS["tail_delay_ms"] * RATE / 1000.0)
        self.assertEqual(float(np.max(np.abs(tail[:d - 1]))), 0.0)
        self.assertGreater(float(np.max(np.abs(tail[d:d + RATE // 100]))), 0.0)

    def test_jitter_is_seeded(self):
        a = clap.render({"jitter_ms": 1.0}, 9)
        np.testing.assert_array_equal(a, clap.render({"jitter_ms": 1.0}, 9))


class OptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.voices = {o.id: (o, o.build()) for o in noisy.OPTIONS}

    def test_ids(self):
        self.assertEqual(sorted(self.voices), ["CP1", "CY1", "HC1", "HO1"])

    def test_option_text(self):
        for o, _ in self.voices.values():
            self.assertIn(o.licence, LICENCES)
            self.assertIsNone(BANNED.search(o.name + " " + o.summary), o.id)
            self.assertEqual(o.tier, "B" if o.id == "CP1" else "A", o.id)
        self.assertEqual(self.voices["HC1"][0].choke, "hats")
        self.assertEqual(self.voices["HO1"][0].choke, "hats")

    def test_voice_limits(self):
        builtins = set(common.BUILTINS)
        for oid, (o, v) in self.voices.items():
            self.assertTrue(1 <= len(v.notes) <= 3, oid)
            names = {t.name for t in v.tables} | builtins
            for t in v.tables:
                n_box = len(t.data) if t.rate == common.BOX_RATE else int(len(t.data) * common.BOX_RATE / t.rate)
                self.assertLessEqual(n_box + common.LEAD_ZEROS + common.ZERO_TAIL, common.MAX_TABLE, oid)
                self.assertTrue(np.all(np.isfinite(t.data)))
                self.assertLessEqual(np.max(np.abs(t.data)), 1.0)
            for n in v.notes:
                self.assertIn(n.table, names, oid)
                if n.ring:
                    self.assertIn(n.ring["table"], builtins)
                if n.filter:
                    self.assertLessEqual(n.filter["hz"], common.MAX_FILTER_HZ)
                if n.amp:
                    self.assertLess(1000.0 / n.amp["rate"], n.gate_ms, oid)
                self.assertLessEqual(n.release_ms, 20.0)

    def test_references(self):
        for oid, (o, v) in self.voices.items():
            r = v.reference
            self.assertIsNotNone(r, oid)
            self.assertTrue(np.all(np.isfinite(r)), oid)
            self.assertLessEqual(np.max(np.abs(r)), 1.0, oid)
            self.assertTrue(tail_below(r, RATE), f"{oid} does not reach -60 dB within its render")

    def test_deterministic(self):
        for o in noisy.OPTIONS:
            a, b = o.build(), o.build()
            np.testing.assert_array_equal(a.reference, b.reference)
            for ta, tb in zip(a.tables, b.tables):
                np.testing.assert_array_equal(ta.data, tb.data)

    def test_hc1_tick_ends_silent(self):
        _, v = self.voices["HC1"]
        t = v.tables[0]
        self.assertEqual(t.pack, "oneshot")
        self.assertEqual(t.rate, common.BOX_RATE)
        self.assertLess(abs(t.data[-1]), 1e-9)
        self.assertGreater(v.notes[0].gate_ms, 1000.0 * len(t.data) / common.BOX_RATE)

    def test_cp1_is_the_reference_baked(self):
        _, v = self.voices["CP1"]
        self.assertEqual(len(v.tables), 1)
        self.assertEqual(len(v.notes), 1)
        t, n = v.tables[0], v.notes[0]
        self.assertEqual((t.pack, t.rate, t.peak_db), ("oneshot", common.MODEL_RATE, -1.0))
        np.testing.assert_array_equal(t.data, v.reference)
        self.assertEqual(n.table, t.name)
        self.assertIsNone(n.filter)
        self.assertIsNone(n.ring)
        # a flat amp LFO cancels the gate's ramp, so the table plays as rendered
        self.assertGreater(n.gate_ms, clap.DEFAULTS["ms"])
        self.assertLessEqual(max(n.amp["table"]) / 32768.0 * n.amp["scale"] * n.level, common.AMP_MAX)

    def test_cp1_table_fits_16_kb(self):
        from drumlab import bake
        _, v = self.voices["CP1"]
        q, side = bake.bake(v.tables[0])
        self.assertLessEqual(2 * len(q), 16 * 1024)
        self.assertAlmostEqual(side["peak_db"], -1.0, delta=0.05)

    def test_metal_options_share_table(self):
        for oid in ("HO1", "CY1"):
            _, v = self.voices[oid]
            self.assertEqual([t.name for t in v.tables], [metal.TABLE_NAME])
            np.testing.assert_array_equal(v.tables[0].data, metal.loop_table().data)


if __name__ == "__main__":
    unittest.main()
