"""Tests for the MIT drum model ports (models/stmlib.py, models/plaits_*.py) and options/plaits.py."""
import math
import unittest

import numpy as np

from drumlab import common
from drumlab.models import plaits_bd, plaits_hh, plaits_sd, stmlib
from drumlab.options import plaits as opts

SR = common.MODEL_RATE


def _last_above(y, rel_db):
    a = np.abs(y)
    idx = np.nonzero(a > a.max() * common.undb(rel_db))[0]
    return idx[-1] / SR


def _peak_hz(y, lo=20.0, hi=20000.0):
    n = 1 << 18
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y)), n))
    fr = np.fft.rfftfreq(n, 1.0 / SR)
    band = (fr >= lo) & (fr <= hi)
    return fr[band][np.argmax(spec[band])]


def _centroid(y):
    spec = np.abs(np.fft.rfft(y)) ** 2
    fr = np.fft.rfftfreq(len(y), 1.0 / SR)
    return float(np.sum(fr * spec) / np.sum(spec))


class TestStmlib(unittest.TestCase):
    def test_svf_block_matches_loop(self):
        rng = np.random.default_rng(3)
        x = rng.uniform(-1, 1, 3000)
        for mode in (stmlib.LOW_PASS, stmlib.BAND_PASS, stmlib.HIGH_PASS, stmlib.BAND_PASS_NORMALIZED):
            for approx in (stmlib.FREQUENCY_DIRTY, stmlib.FREQUENCY_FAST, stmlib.FREQUENCY_ACCURATE):
                a, b = stmlib.Svf(), stmlib.Svf()
                a.set_f_q(0.07, 4.0, approx)
                b.set_f_q(0.07, 4.0, approx)
                np.testing.assert_allclose(a.process_block(x, mode), b.process_loop(x, mode), atol=1e-9)

    def test_tan_approximations_close_to_exact(self):
        for f in (0.001, 0.01, 0.05, 0.1):
            exact = math.tan(math.pi * f)
            self.assertAlmostEqual(stmlib.tan_approx(f, stmlib.FREQUENCY_ACCURATE) / exact, 1.0, places=4)
            self.assertAlmostEqual(stmlib.tan_approx(f, stmlib.FREQUENCY_FAST) / exact, 1.0, places=2)

    def test_random_lcg(self):
        r = stmlib.Random()
        self.assertEqual(r.get_word(), (0x21 * 1664525 + 1013904223) & 0xFFFFFFFF)
        r1, r2 = stmlib.Random(5), stmlib.Random(5)
        words = [r1.get_float() for _ in range(10)]
        np.testing.assert_array_equal(np.array(words), r2.floats(10))
        self.assertEqual(stmlib.seed_state(0), 0x21)

    def test_one_pole_block(self):
        x = np.r_[np.ones(10), np.zeros(10)]
        s, ref = 0.0, []
        for v in x:
            s = stmlib.one_pole(s, v, 0.3)
            ref.append(s)
        np.testing.assert_allclose(stmlib.one_pole_block(x, 0.3), ref, atol=1e-12)

    def test_soft_clip(self):
        self.assertEqual(stmlib.soft_clip(5.0), 1.0)
        self.assertAlmostEqual(stmlib.soft_clip(3.0), 1.0)
        np.testing.assert_allclose(stmlib.soft_clip(np.array([-4.0, 0.0, 4.0])), [-1.0, 0.0, 1.0])


class ModelChecks:
    model = None
    t60_limit_s = None

    def test_deterministic(self):
        np.testing.assert_array_equal(self.model.render(seed=1), self.model.render(seed=1))

    def test_peak_and_finite(self):
        y = self.model.render()
        self.assertEqual(y.dtype, np.float64)
        self.assertTrue(np.all(np.isfinite(y)))
        self.assertLessEqual(float(np.max(np.abs(y))), 1.0)
        self.assertAlmostEqual(common.db(float(np.max(np.abs(y)))), -1.0, places=6)

    def test_decays_to_minus_60_within_length(self):
        y = self.model.render()
        length = len(y) / SR
        self.assertAlmostEqual(length, self.model.DEFAULTS["length_s"], places=6)
        self.assertLess(_last_above(y, -60.0), min(length, self.t60_limit_s))
        tail = y[-int(0.01 * SR):]
        self.assertLess(common.db(float(np.max(np.abs(tail)))), -60.0)


class TestKick(ModelChecks, unittest.TestCase):
    model = plaits_bd
    t60_limit_s = 1.0

    def test_tail_pitch(self):
        y = plaits_bd.raw({**plaits_bd.DEFAULTS})
        f = _peak_hz(y[int(0.3 * SR):int(0.7 * SR)], 20, 500)
        self.assertAlmostEqual(f, 50.0 * (1 + 0.08 * 0.25 * (0.7 - 1.4 / 3)), delta=0.3)

    def test_k2_tail_lands_on_loop_hz(self):
        y = plaits_bd.raw({**plaits_bd.DEFAULTS, **opts.K2_PARAMS})
        self.assertAlmostEqual(_peak_hz(y[int(0.3 * SR):int(0.7 * SR)], 20, 500), opts.K2_LOOP_HZ, delta=0.2)

    def test_attack_is_higher_than_tail(self):
        # the 6 ms attack FM pushes the first cycle up: the first zero-crossing gap is shorter than a tail cycle
        y = plaits_bd.raw({**plaits_bd.DEFAULTS})
        early = _peak_hz(y[:int(0.03 * SR)], 20, 2000)
        self.assertGreater(early, 52.0)

    def test_tail_decay_rate(self):
        y = plaits_bd.raw({**plaits_bd.DEFAULTS})
        env = lambda t: np.max(np.abs(y[int(t * SR):int((t + 0.04) * SR)]))
        tau = 0.3 / math.log(env(0.3) / env(0.6))
        self.assertAlmostEqual(tau / plaits_bd.tail_tau_s(), 1.0, delta=0.1)

    def test_drive_keeps_peak(self):
        y = plaits_bd.render({"drive_db": 3.0})
        self.assertAlmostEqual(common.db(float(np.max(np.abs(y)))), -1.0, places=6)


class TestSnare(ModelChecks, unittest.TestCase):
    model = plaits_sd
    t60_limit_s = 0.35

    def test_seed_changes_noise_only(self):
        a, b = plaits_sd.parts(plaits_sd.DEFAULTS, 0), plaits_sd.parts(plaits_sd.DEFAULTS, 1)
        np.testing.assert_array_equal(a["shell"], b["shell"])
        self.assertGreater(float(np.max(np.abs(a["noise"] - b["noise"]))), 1e-3)

    def test_shell_fundamental(self):
        shell = plaits_sd.parts(plaits_sd.DEFAULTS)["shell"]
        self.assertAlmostEqual(_peak_hz(shell[int(0.02 * SR):], 100, 1000), 190.0, delta=3.0)

    def test_wire_band(self):
        noise = plaits_sd.parts(plaits_sd.DEFAULTS)["noise"]
        self.assertAlmostEqual(_peak_hz(noise, 500, 15000) / (16 * 190.0), 1.0, delta=0.15)
        self.assertGreater(_centroid(noise), 2000.0)


class TestHat(ModelChecks, unittest.TestCase):
    model = plaits_hh
    t60_limit_s = 0.2

    def test_square_noise_levels(self):
        x = plaits_hh.square_noise(414.0 / SR, 4800)
        levels = np.unique(np.round(x, 6))
        self.assertTrue(set(levels) <= {round(0.33 * k - 1.0, 6) for k in range(7)})

    def test_bright(self):
        y = plaits_hh.render()
        self.assertGreater(_centroid(y), 3000.0)
        self.assertLess(abs(float(np.mean(y))), 0.01)

    def test_seed_changes_noise(self):
        self.assertGreater(float(np.max(np.abs(plaits_hh.render(seed=0) - plaits_hh.render(seed=1)))), 1e-3)

    def test_envelope_tau(self):
        self.assertAlmostEqual(plaits_hh.envelope_tau_s(), 0.0233, delta=0.001)


class TestOptions(unittest.TestCase):
    def setUp(self):
        self.options = {o.id: o for o in opts.OPTIONS}

    def test_ids_and_meta(self):
        self.assertEqual(set(self.options), {"K2", "S2", "HC2"})
        self.assertEqual(self.options["HC2"].choke, "hats")
        self.assertEqual(self.options["HC2"].drum, "hat_closed")
        bad = ("808", "909", "707", "plaits", "mutable", "roland", chr(0x2014), chr(0x2013))
        for o in opts.OPTIONS:
            self.assertEqual(o.tier, "B")
            self.assertEqual(o.licence, "MIT port of Plaits (c) Emilie Gillet")
            text = (o.name + " " + o.summary).lower()
            for word in bad:
                self.assertNotIn(word, text, o.id)

    def test_builds(self):
        for o in opts.OPTIONS:
            v = o.build()
            self.assertIsInstance(v, common.Voice)
            self.assertTrue(1 <= len(v.notes) <= 3)
            names = {t.name for t in v.tables}
            for n in v.notes:
                self.assertIn(n.table, names)
                self.assertLess(max(n.amp["table"]), 32768)
            self.assertIsNotNone(v.reference)
            self.assertLessEqual(float(np.max(np.abs(v.reference))), 1.0)
            for t in v.tables:
                self.assertEqual(t.meta["licence"], o.licence)
                if t.pack == "oneshot":
                    box_len = len(t.data) * common.BOX_RATE / t.rate + common.LEAD_ZEROS + common.ZERO_TAIL
                else:
                    box_len = t.head_ms * common.BOX_RATE / 1000.0 + common.BOX_RATE / t.loop_hz
                self.assertLessEqual(box_len, common.MAX_TABLE, o.id)

    def test_k2_headloop(self):
        t = self.options["K2"].build().tables[0]
        self.assertEqual(t.pack, "headloop")
        self.assertAlmostEqual(common.BOX_RATE / t.loop_hz, 441.0)
        self.assertAlmostEqual(t.head_ms * common.BOX_RATE / 1000.0, 3072.0)

    def test_oneshot_gate_compensated(self):
        # amp * linear gate = 1 across the sound
        for oid in ("S2", "HC2"):
            n = self.options[oid].build().notes[0]
            tab = np.array(n.amp["table"]) / 32768.0 * n.amp["scale"]
            dur = 1000.0 / n.amp["rate"]
            t = np.linspace(0, dur, len(tab))
            np.testing.assert_allclose(tab * (1 - t / n.gate_ms), 1.0, atol=1e-3)
            # synthio clamps Note.amplitude at 1: the compensated value times the note level must stay under it
            self.assertLessEqual(np.max(tab) * n.level, common.AMP_MAX + 1e-9, oid)


if __name__ == "__main__":
    unittest.main()
