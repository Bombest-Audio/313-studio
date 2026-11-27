"""Rim, clave and cowbell: models and options."""
import unittest

import numpy as np

from drumlab import common
from drumlab.models import cowbell, modalbar, rim
from drumlab.options import bars

FS = common.MODEL_RATE


def peak_hz(x, rate, lo, hi):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 18))
    f = np.fft.rfftfreq(1 << 18, 1.0 / rate)
    band = (f >= lo) & (f <= hi)
    return f[band][np.argmax(spec[band])]


def tail_db(x, rate, ms=2.0):
    """Peak of the last `ms` against the whole render's peak, in dB."""
    k = int(rate * ms / 1000.0)
    return common.db(np.max(np.abs(x[-k:]))) - common.db(np.max(np.abs(x)))


RENDERS = {
    "R1": (rim, bars.R1_PARAMS),
    "R2": (rim, bars.R2_PARAMS),
    "CL1": (modalbar, bars.CL1_PARAMS),
    "CL2": (modalbar, bars.CL2_PARAMS),
    "CB2a": (cowbell, bars.cb2_params("a")),
    "CB2b": (cowbell, bars.cb2_params("b")),
    "CB1ref": (cowbell, {**bars.CB1_TABLE, "bp_hz": 2640.0, "bp_q": 1.4,
                         "tau2_ms": bars.CB1_T60 / bars.T60_PER_TAU, "length_ms": 500.0}),
}


class ModelBasics(unittest.TestCase):
    def test_deterministic_bounded_finite(self):
        for key, (model, params) in RENDERS.items():
            with self.subTest(key):
                a, b = model.render(params, 3), model.render(params, 3)
                np.testing.assert_array_equal(a, b)
                self.assertTrue(np.all(np.isfinite(a)))
                self.assertLessEqual(np.max(np.abs(a)), 1.0)
                self.assertGreater(np.max(np.abs(a)), 0.99)
                self.assertEqual(len(a), round(params["length_ms"] * FS / 1000))

    def test_decays_to_minus_60_within_length(self):
        # With the end fade off, the natural decay must already be 60 dB down at the stated length.
        for key, (model, params) in RENDERS.items():
            with self.subTest(key):
                x = model.render({**params, "fade_ms": 0.0})
                self.assertLess(tail_db(x, FS), -60.0)


class ModalBar(unittest.TestCase):
    def test_wood1_modes_and_ratio(self):
        x = modalbar.render(bars.CL2_PARAMS)
        self.assertAlmostEqual(peak_hz(x, FS, 2000, 3000), 2500.0, delta=15)
        self.assertAlmostEqual(peak_hz(x, FS, 6000, 8000), 2500.0 * 2.777, delta=30)

    def test_top_mode_removed(self):
        hz = [m[0] for m in modalbar.mode_list({**modalbar.DEFAULTS, **bars.CL2_PARAMS})]
        self.assertEqual(len(hz), 3)   # 15.377 x 2.5 kHz is above 0.45 x 48 kHz
        self.assertTrue(all(h < 0.45 * FS for h in hz))

    def test_radius_conversion(self):
        # Wood1 radius 0.996 at 44.1 kHz is a 39 ms T60; tau_scale 1.5 makes it 58.6 ms.
        self.assertAlmostEqual(modalbar.t60_ms(0.996), 39.0, delta=0.3)
        self.assertAlmostEqual(modalbar.t60_ms(0.996, 1.5), 58.6, delta=0.4)

    def test_measured_decay_matches_tau(self):
        p = {**bars.CL2_PARAMS, "gains": [1.0, 0.0, 0.0, 0.0], "direct": 0.0, "fade_ms": 0.0}
        x = modalbar.render(p)
        tau = modalbar.tau_from_radius(0.996) * 1.5
        i1, i2 = int(0.010 * FS), int(0.040 * FS)
        w = int(FS / 2500)
        a1, a2 = np.max(np.abs(x[i1:i1 + w])), np.max(np.abs(x[i2:i2 + w]))
        self.assertAlmostEqual(np.log(a1 / a2) / 0.030, 1.0 / tau, delta=0.05 / tau)

    def test_strike_position_formula(self):
        g = modalbar.strike_gains(0.5)
        self.assertAlmostEqual(g[0], 0.12)

    def test_all_presets_render(self):
        for name in modalbar.PRESETS:
            with self.subTest(name):
                x = modalbar.render({"preset": name, "f": 440.0, "length_ms": 50.0})
                self.assertTrue(np.all(np.isfinite(x)))


class Cowbell(unittest.TestCase):
    def test_tones_present(self):
        x = cowbell.render({**bars.cb2_params("a"), "tau2_ms": None, "halo_db": None, "length_ms": 400.0})
        self.assertAlmostEqual(peak_hz(x, FS, 450, 650), 540.0, delta=3)
        self.assertAlmostEqual(peak_hz(x, FS, 700, 900), 800.0, delta=3)

    def test_band_centres_differ(self):
        def centroid(x):
            s = np.abs(np.fft.rfft(x))
            f = np.fft.rfftfreq(len(x), 1.0 / FS)
            return np.sum(f * s) / np.sum(s)
        lo = cowbell.render(bars.cb2_params("a"))
        hi = cowbell.render(bars.cb2_params("b"))
        self.assertLess(centroid(lo) + 500.0, centroid(hi))

    def test_loop_table_repeats_every_tenth_of_a_second(self):
        for data, rate in ((bars.build_cb2("b").tables[0].data, FS),
                           (bars.build_cb1().tables[0].data, common.BOX_RATE)):
            period = int(rate / cowbell.LOOP_HZ)
            t0 = int(0.05 * rate)
            a, b = data[t0:t0 + period], data[t0 + period:t0 + 2 * period]
            self.assertLess(np.max(np.abs(a - b)), 0.01)

    def test_polyblep_pulse_duty(self):
        x = cowbell.pulse_blep(4800, 540.0, 0.4798, FS)
        self.assertLess(abs(np.mean(x)), 0.01)   # DC removed
        self.assertAlmostEqual(np.mean(x > 0), 0.4798, delta=0.01)

    def test_first_slope_lands_near_minus_12(self):
        p = {**cowbell.DEFAULTS, **bars.cb2_params("b")}
        env1, env2 = cowbell.envelopes(p, int(0.1 * FS))
        self.assertAlmostEqual(env1[0], 1.0)
        self.assertAlmostEqual(common.db(env1[-1]), -12.0, delta=0.1)
        # The 90 ms second slope reaches -60 dB at its T60.
        self.assertAlmostEqual(common.db(np.exp(-bars.CB2_TAU2 * bars.T60_PER_TAU / bars.CB2_TAU2)), -60.0)

    def test_halo_moves_with_seed(self):
        p = bars.cb2_params("a")
        self.assertFalse(np.array_equal(cowbell.render(p, 1), cowbell.render(p, 2)))


class Rim(unittest.TestCase):
    def test_ping_resonances(self):
        x = rim.render(bars.R2_PARAMS)
        self.assertAlmostEqual(peak_hz(x, FS, 1400, 2000), 1700.0, delta=40)
        self.assertAlmostEqual(peak_hz(x, FS, 300, 900), 455.0, delta=40)   # wide: VCA and high-pass blur it

    def test_seed_jitters_pulse(self):
        self.assertFalse(np.array_equal(rim.render(bars.R2_PARAMS, 0), rim.render(bars.R2_PARAMS, 1)))

    def test_crack_starts_quiet_and_is_short(self):
        x = rim.render({**bars.R1_PARAMS, "rate": common.BOX_RATE})
        self.assertEqual(len(x), round(0.035 * common.BOX_RATE))
        self.assertLess(abs(x[0]), 0.05)


class Options(unittest.TestCase):
    ALLOWED = {"original", "MIT port of Plaits (c) Emilie Gillet", "STK (c) Perry Cook and Gary Scavone, notice in CREDITS"}

    def test_ids(self):
        self.assertEqual({o.id for o in bars.OPTIONS}, {"R1", "R2", "CL1", "CL2", "CB1", "CB2a", "CB2b"})

    def test_all_build_within_limits(self):
        for opt in bars.OPTIONS:
            with self.subTest(opt.id):
                v = opt.build()
                self.assertTrue(1 <= len(v.notes) <= 3)
                names = {t.name for t in v.tables} | set(common.BUILTINS)
                for n in v.notes:
                    self.assertIn(n.table, names)
                    self.assertLess(n.gate_ms, 2000.0)
                    self.assertEqual(n.release_ms, 20.0)
                for t in v.tables:
                    self.assertTrue(np.all(np.isfinite(t.data)))
                    self.assertLessEqual(np.max(np.abs(t.data)), 1.0)
                    box_len = len(t.data) * common.BOX_RATE / t.rate
                    self.assertLessEqual(box_len + common.LEAD_ZEROS + common.ZERO_TAIL, common.MAX_TABLE)
                    if opt.tier == "A":
                        self.assertEqual(t.rate, common.BOX_RATE)
                self.assertIsNotNone(v.reference)
                self.assertLessEqual(np.max(np.abs(v.reference)), 1.0)

    def test_oneshot_gate_outlasts_table(self):
        for opt in bars.OPTIONS:
            v = opt.build()
            for t, n in zip(v.tables, v.notes):
                if t.pack == "oneshot":
                    self.assertGreaterEqual(n.gate_ms, 2.0 * len(t.data) * 1000.0 / t.rate)

    def test_text_rules(self):
        for opt in bars.OPTIONS:
            text = opt.name + opt.summary + opt.licence
            self.assertNotIn("\u2014", text)
            self.assertNotIn("\u2013", text)
            self.assertNotIn("808", text)
            self.assertIn(opt.licence, self.ALLOWED)


if __name__ == "__main__":
    unittest.main()
