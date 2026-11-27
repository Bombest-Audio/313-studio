"""Tests for models/membrane.py and options/membrane.py (toms T1/T2, congas CG1)."""
import math
import re
import unittest

import numpy as np

from drumlab import common
from drumlab.models import membrane
from drumlab.options import membrane as opts

FS = common.MODEL_RATE


def rms_db(x, ref):
    return common.db(math.sqrt(float(np.mean(x * x))) / ref)


def zc_freq(x):
    """Frequency from rising zero crossings, with linear interpolation."""
    i = np.where((x[:-1] < 0) & (x[1:] >= 0))[0]
    t = i + (-x[i]) / (x[i + 1] - x[i])
    return FS / float(np.mean(np.diff(t)))


PARAMS = [
    {"kind": "membrane", "f01": 130.0, "t60_ms": 380.0},
    {"kind": "sine_tom", "f": 90.0, "t60_ms": 450.0},
    {"kind": "conga", "f": 260.0, "t60_ms": 220.0},
]


class ModelTests(unittest.TestCase):
    def test_deterministic_finite_and_bounded(self):
        for p in PARAMS:
            a = membrane.render(p, seed=3)
            b = membrane.render(p, seed=3)
            self.assertTrue(np.array_equal(a, b), p)
            self.assertEqual(a.dtype, np.float64)
            self.assertFalse(np.any(np.isnan(a)), p)
            self.assertLessEqual(np.max(np.abs(a)), 1.0, p)
            self.assertGreater(np.max(np.abs(a)), 0.5, p)

    def test_seed_changes_only_the_noise(self):
        a = membrane.render(PARAMS[0], seed=1)
        b = membrane.render(PARAMS[0], seed=2)
        self.assertFalse(np.array_equal(a, b))
        quiet = dict(PARAMS[0], stick_db=None)
        self.assertTrue(np.array_equal(membrane.render(quiet, 1), membrane.render(quiet, 2)))

    def test_bessel_ratios(self):
        want = [1.0, 1.593, 2.136, 2.295, 2.653, 2.917, 3.156, 3.500]
        got = [r for r, _, _ in membrane.bessel_modes(8)]
        for w, g in zip(want, got):
            self.assertAlmostEqual(w, g, delta=0.002)
        self.assertEqual([m for _, m, _ in membrane.bessel_modes(8)], [0, 1, 2, 0, 3, 1, 4, 2])

    def test_force_spectrum(self):
        self.assertAlmostEqual(float(membrane.force_spectrum(0.0, 2.0)), 1.0)
        self.assertAlmostEqual(float(membrane.force_spectrum(500.0, 2.0)), 0.5)   # f * T = 1
        self.assertLess(float(membrane.force_spectrum(1000.0, 2.0)), 1e-9)       # first null at 2 / T

    def test_decay_reaches_minus_60_within_length(self):
        for p in PARAMS:
            x = membrane.render(p)
            peak = np.max(np.abs(x))
            self.assertLess(rms_db(x[-int(0.002 * FS):], peak), -60.0, p)
            self.assertEqual(x[-1], 0.0)

    def test_membrane_decays_at_t60(self):
        p = dict(PARAMS[0], stick_db=None)
        x = membrane.render(p)
        peak = np.max(np.abs(x))
        t60 = int(p["t60_ms"] / 1000 * FS)
        w = int(0.01 * FS)
        self.assertLess(rms_db(x[t60 - w:t60], peak), -58.0)
        self.assertGreater(rms_db(x[:w], peak), -12.0)

    def test_tension_glide(self):
        # one mode, no stick: the pitch starts sqrt(1 + beta) high and settles on f01
        p = {"kind": "membrane", "f01": 100.0, "t60_ms": 900.0, "beta": 0.07, "n_modes": 1, "stick_db": None,
             "length_ms": 1000.0}
        x = membrane.render(p)
        late = zc_freq(x[int(0.6 * FS):int(0.8 * FS)])
        early = zc_freq(x[:int(0.03 * FS)])
        self.assertAlmostEqual(late, 100.0, delta=0.3)
        cents = 1200 * math.log2(early / late)
        self.assertGreater(cents, 35.0)
        self.assertLess(cents, 1200 * math.log2(math.sqrt(1.07)) + 1.0)
        flat = membrane.render(dict(p, beta=0.0))
        self.assertAlmostEqual(zc_freq(flat[:int(0.03 * FS)]), 100.0, delta=0.5)

    def test_strike_position_changes_colour(self):
        a = membrane.render(dict(PARAMS[0], stick_db=None, strike=0.35))
        b = membrane.render(dict(PARAMS[0], stick_db=None, strike=0.0))   # centre strike: only m = 0 modes
        self.assertFalse(np.allclose(a, b))

    def test_sine_tom_flick_matches_drop_lfo(self):
        lfo = common.drop_lfo(0.35, 15.0)
        pts = np.array(lfo["table"][:-1]) / common.INT16_MAX * lfo["scale"]
        t = np.arange(len(pts)) * 75.0 / (common.LFO_POINTS - 1)
        np.testing.assert_allclose(membrane.flick_octaves(t, 0.35, 15.0), pts, atol=1e-4)

    def test_conga_pitch(self):
        x = membrane.render({"kind": "conga", "f": 260.0, "t60_ms": 220.0, "slap": 0.0, "mode2_db": -200.0})
        self.assertAlmostEqual(zc_freq(x[int(0.06 * FS):int(0.15 * FS)]), 260.0, delta=1.0)


def baked_len(t):
    if t.pack == "loop":
        return len(t.data)
    if t.pack == "headloop":
        return common.LEAD_ZEROS + int(round(t.head_ms * common.BOX_RATE / 1000)) + int(round(common.BOX_RATE /
                                                                                              t.loop_hz))
    return common.LEAD_ZEROS + int(round(len(t.data) * common.BOX_RATE / t.rate)) + common.ZERO_TAIL


class OptionTests(unittest.TestCase):
    def test_option_set(self):
        got = sorted((o.id, o.drum, o.tier) for o in opts.OPTIONS)
        want = sorted([(i, d, tier) for d in ("tom_low", "tom_mid", "tom_high") for i, tier in (("T1", "A"),
                                                                                               ("T2", "B"))]
                      + [("CG1", d, "B") for d in ("conga_low", "conga_mid", "conga_high")])
        self.assertEqual(got, want)
        ids = [o.id + "/" + o.drum for o in opts.OPTIONS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_text_rules(self):
        banned = re.compile(r"808|909|tr-|op-1|roland|\u2014|\u2013", re.I)
        for o in opts.OPTIONS:
            for s in (o.name, o.summary, o.licence):
                self.assertIsNone(banned.search(s), (o.id, s))
            self.assertEqual(o.licence, "original")

    def test_voices(self):
        builtins = set(common.BUILTINS)
        for o in opts.OPTIONS:
            v = o.build()
            names = {t.name for t in v.tables}
            self.assertTrue(1 <= len(v.notes) <= 3, o.id)
            for n in v.notes:
                self.assertIn(n.table, names | builtins, (o.id, n.table))
                if n.ring:
                    self.assertIn(n.ring["table"], builtins)
                if n.amp:
                    self.assertTrue(all(0 <= p <= common.INT16_MAX for p in n.amp["table"]))
                    # the compensation never clamps: amp_lfo stores min(2, g) / 2, so a point at full scale
                    # would mean the gate was too short
                    self.assertLess(max(n.amp["table"]), common.INT16_MAX, o.id)
            for t in v.tables:
                self.assertLessEqual(baked_len(t), common.MAX_TABLE, (o.id, t.name))
                self.assertFalse(np.any(np.isnan(t.data)))
                self.assertLessEqual(np.max(np.abs(t.data)), 1.0)
            r = v.reference
            self.assertIsNotNone(r)
            self.assertFalse(np.any(np.isnan(r)))
            self.assertLessEqual(np.max(np.abs(r)), 1.0)
            self.assertTrue(np.array_equal(r, o.build().reference), o.id)

    def test_t1_loop_is_one_exact_cycle(self):
        for o in opts.OPTIONS:
            if o.id != "T1":
                continue
            t = o.build().tables[0]
            self.assertEqual(t.rate, common.BOX_RATE)
            self.assertAlmostEqual(common.BOX_RATE / len(t.data), opts.TOMS[o.drum][0], delta=0.5)

    def test_t2_headloop_matches_render(self):
        for o in opts.OPTIONS:
            if o.id != "T2":
                continue
            v = o.build()
            t = v.tables[0]
            self.assertEqual(t.pack, "headloop")
            self.assertEqual(t.head_ms, 120.0)
            n = int(round(common.BOX_RATE / t.loop_hz))
            self.assertAlmostEqual(n * t.loop_hz, common.BOX_RATE, places=6)
            # by the end of the head the glide is under 2 cents, so one cycle of f01 continues it
            tau01 = opts.TOMS[o.drum][1] / 1000 / membrane.T60_PER_TAU
            self.assertLess(1200 * math.log2(float(membrane.glide_ratio(0.12, 0.07, tau01))), 2.0)

    def test_cg1_is_whole_oneshot(self):
        for o in opts.OPTIONS:
            if o.id != "CG1":
                continue
            t = o.build().tables[0]
            self.assertEqual(t.pack, "oneshot")
            self.assertEqual(len(t.data), int(0.2 * FS))


if __name__ == "__main__":
    unittest.main()
