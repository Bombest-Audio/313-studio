"""Tests for models/kick_sweep.py, models/phisem.py and options/classic.py (K1, S1, SH1).

Run from firmware/tools: python3 -m unittest discover -s drumlab/tests -t . -v
"""
import inspect
import math
import os
import unittest

import numpy as np

from drumlab import common
from drumlab.models import kick_sweep, phisem
from drumlab.options import classic

FS = common.MODEL_RATE
EM, EN = chr(0x2014), chr(0x2013)   # em and en dash, spelled by code point so this file has neither
BANNED = ("808", "909", "606", "707", "727", "tr-", "roland", "linn", "plaits", "op-1")
LICENCES = ("original", "MIT port of Plaits (c) Emilie Gillet", "STK (c) Perry Cook and Gary Scavone, notice in CREDITS")


def db_rel(x, ref):
    return common.db(x) - common.db(ref)


def tail_db(x, ms=10.0):
    """RMS of the last `ms`, in dB against the peak."""
    n = max(1, int(ms * FS / 1000.0))
    return db_rel(float(np.sqrt(np.mean(x[-n:] ** 2))), float(np.max(np.abs(x))))


def window_rms(x, t0_ms, t1_ms):
    a, b = int(t0_ms * FS / 1000.0), int(t1_ms * FS / 1000.0)
    return float(np.sqrt(np.mean(x[a:b] ** 2)))


def zero_cross_hz(x, t0_ms, t1_ms):
    a, b = int(t0_ms * FS / 1000.0), int(t1_ms * FS / 1000.0)
    seg = x[a:b]
    up = np.nonzero((seg[:-1] < 0) & (seg[1:] >= 0))[0]
    if len(up) < 2:
        return 0.0
    return (len(up) - 1) * FS / (up[-1] - up[0])


def lfo_value(lfo, t_ms):
    """A once-LFO's value at t_ms (linear interpolation over len - 1 intervals, then held). synthio reads one block
    ahead; the LFO's phase_offset cancels that, so the position is t_ms's own."""
    pts = np.asarray(lfo["table"], dtype=np.float64) / 32768.0 * lfo["scale"] + lfo["offset"]
    dur = 1000.0 / lfo["rate"]
    pos = min(1.0, max(0.0, t_ms / dur)) * (len(pts) - 1)
    i = min(int(pos), len(pts) - 2)
    return pts[i] + (pts[i + 1] - pts[i]) * (pos - i)


def note_gain(note, t_ms):
    """Amp LFO (times NoteSpec.level, as bake applies it), clamped at 1 like synthio, times the sustain-0 linear
    gate, at t_ms."""
    lfo = min(common.AMP_MAX, lfo_value(note.amp, t_ms) * note.level) if note.amp else note.level
    return lfo * max(0.0, 1.0 - t_ms / note.gate_ms)


class KickSweepModel(unittest.TestCase):
    def setUp(self):
        self.x = kick_sweep.render({}, seed=0)

    def test_deterministic(self):
        np.testing.assert_array_equal(self.x, kick_sweep.render({}, seed=0))
        self.assertFalse(np.array_equal(self.x, kick_sweep.render({}, seed=1)), "the click noise follows the seed")

    def test_sane(self):
        self.assertEqual(self.x.dtype, np.float64)
        self.assertTrue(np.all(np.isfinite(self.x)))
        self.assertLessEqual(np.max(np.abs(self.x)), 1.0)
        self.assertAlmostEqual(np.max(np.abs(self.x)), common.undb(-1.0), places=6)

    def test_decay_reaches_minus_60_db(self):
        t60 = kick_sweep.DEFAULTS["t60_ms"]
        self.assertEqual(len(self.x), int(round((t60 + 20.0) * FS / 1000.0)))
        self.assertLess(db_rel(window_rms(self.x, t60 - 20, t60), window_rms(self.x, 5, 25)), -55.0)
        self.assertLess(tail_db(self.x), -60.0)

    def test_sweep_lands_on_pitch(self):
        late = zero_cross_hz(self.x, 300, 500)
        self.assertAlmostEqual(late, 49.0, delta=0.5)
        # the body starts at phase 0 going up, so its first downward crossing is half a period in (skip the click)
        a = int(0.002 * FS)
        down = np.nonzero((self.x[a:-1] >= 0) & (self.x[a + 1:] < 0))[0][0] + a
        early = FS / (2.0 * down)
        self.assertGreater(early, 1.5 * late, "the start should sit well above the pitch")

    def test_no_click_and_pure_sine(self):
        y = kick_sweep.render({"click_db": None, "drive": 0.0, "sweep_oct": 0.0, "pitch_hz": 60.0}, seed=0)
        self.assertEqual(y[0], 0.0)
        self.assertAlmostEqual(zero_cross_hz(y, 0, 200), 60.0, delta=0.5)


class PhisemModel(unittest.TestCase):
    def setUp(self):
        self.x = phisem.render({}, seed=0)

    def test_deterministic_and_seeded(self):
        np.testing.assert_array_equal(self.x, phisem.render({}, seed=0))
        self.assertFalse(np.array_equal(self.x, phisem.render({}, seed=1)), "each seed is a different shake")

    def test_sane(self):
        self.assertTrue(np.all(np.isfinite(self.x)))
        self.assertLessEqual(np.max(np.abs(self.x)), 1.0)
        self.assertEqual(len(self.x), int(round(phisem.DEFAULTS["length_ms"] * FS / 1000.0)))

    def test_decay_reaches_minus_60_db(self):
        self.assertLess(tail_db(self.x, 40.0), -60.0)

    def test_maraca_resonance_near_3200_hz(self):
        spec = np.abs(np.fft.rfft(self.x)) ** 2
        f = np.fft.rfftfreq(len(self.x), 1.0 / FS)
        smooth = np.convolve(spec, np.ones(64) / 64, mode="same")
        self.assertAlmostEqual(f[np.argmax(smooth)], 3200.0, delta=300.0)

    def test_back_stroke_renews_energy(self):
        solo = phisem.render_stk_rate({"strokes": ((0.0, 1.0),)}, seed=0)
        both = phisem.render_stk_rate({}, seed=0)
        a, b = int(0.075 * phisem.STK_RATE), int(0.110 * phisem.STK_RATE)
        self.assertGreater(np.sqrt(np.mean(both[a:b] ** 2)), 3.0 * np.sqrt(np.mean(solo[a:b] ** 2)))

    def test_matches_stk_constants(self):
        m = phisem.PRESETS["maraca"]
        self.assertEqual((m["n_objects"], m["system_decay"], m["sound_decay"], m["base_gain"]), (25.0, 0.999, 0.95, 4.0))
        self.assertEqual((m["freqs"], m["radii"], m["eq"]), ((3200.0,), (0.96,), (1.0, -1.0, 0.0)))

    def test_stk_notice_kept(self):
        doc = phisem.__doc__
        self.assertIn("Copyright (c) 1995-2023 Perry R. Cook and Gary P. Scavone", doc)
        self.assertIn("Permission is hereby granted, free of charge", doc)


class ClassicOptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.opts = {o.id: o for o in classic.OPTIONS}
        cls.voices = {k: o.build() for k, o in cls.opts.items()}

    def test_ids(self):
        self.assertEqual(set(self.opts), {"K1", "S1", "SH1"})
        self.assertEqual({o.drum for o in classic.OPTIONS}, {"kick", "snare", "maracas"})
        self.assertTrue(all(o.tier == "A" for o in classic.OPTIONS))

    def test_names_and_licences(self):
        for o in classic.OPTIONS:
            self.assertIn(o.licence, LICENCES)
            text = (o.name + " " + o.summary).lower()
            for b in BANNED:
                self.assertNotIn(b, text, f"{o.id} mentions {b}")
            self.assertNotIn(EM, o.name + o.summary)
            self.assertNotIn(EN, o.name + o.summary)

    def test_no_em_dashes_in_sources(self):
        for mod in (kick_sweep, phisem, classic):
            src = inspect.getsource(mod)
            self.assertNotIn(EM, src, mod.__name__)
            self.assertNotIn(EN, src, mod.__name__)
        with open(os.path.abspath(__file__), encoding="utf-8") as f:
            self.assertNotIn(EM, f.read())

    def test_deterministic_builds(self):
        for k, o in self.opts.items():
            v = o.build()
            np.testing.assert_array_equal(v.reference, self.voices[k].reference)
            for a, b in zip(v.tables, self.voices[k].tables):
                np.testing.assert_array_equal(a.data, b.data)
            self.assertEqual([n.__dict__ for n in v.notes], [n.__dict__ for n in self.voices[k].notes])

    def test_voice_limits(self):
        for k, v in self.voices.items():
            names = {t.name for t in v.tables} | set(common.BUILTINS)
            self.assertTrue(1 <= len(v.notes) <= 3, k)
            for t in v.tables:
                self.assertEqual(t.rate, common.BOX_RATE, f"{k} {t.name}: tier A tables are authored at the box rate")
                self.assertLessEqual(len(t.data) + common.LEAD_ZEROS + common.ZERO_TAIL, common.MAX_TABLE)
                self.assertLessEqual(np.max(np.abs(t.data)), 1.0)
                self.assertTrue(np.all(np.isfinite(t.data)))
            for n in v.notes:
                self.assertIn(n.table, names)
                if n.filter:
                    self.assertLessEqual(n.filter["hz"], common.MAX_FILTER_HZ)
                if n.ring:
                    self.assertIn(n.ring["table"], names)
                    main = len(({t.name: t for t in v.tables} | common.BUILTINS)[n.table].data)
                    step = n.ring["hz"] * len(common.BUILTINS[n.ring["table"]].data) / common.BOX_RATE
                    self.assertLess(step, main / 2.0, f"{k}: synthio skips a ring whose step passes loop_end/2")
                    self.assertGreaterEqual(main, 4, f"{k}: a ring voice needs a main table of 4+ samples")
                for lfo in (n.amp, n.bend):
                    if lfo:
                        self.assertEqual(len(lfo["table"]), common.LFO_POINTS)
                        self.assertTrue(all(-32768 <= p <= 32767 for p in lfo["table"]))
                        self.assertGreaterEqual(lfo.get("offset", 0.0), 0.0)
                if n.amp:
                    self.assertGreater(n.gate_ms, 1000.0 / n.amp["rate"], "the gate must outlast the amp curve")

    def test_references(self):
        for k, v in self.voices.items():
            self.assertEqual(v.reference.dtype, np.float64)
            self.assertTrue(np.all(np.isfinite(v.reference)))
            self.assertLessEqual(np.max(np.abs(v.reference)), 1.0)
            self.assertLess(tail_db(v.reference, 5.0), -60.0, k)

    def test_loop_cycles_are_exact_and_cross_zero_early(self):
        for k, name, hz in (("K1", "k1_body", 49.0), ("S1", "s1_body", 185.0)):
            t = {t.name: t for t in self.voices[k].tables}[name]
            self.assertEqual(t.pack, "loop")
            self.assertEqual(len(t.data), round(common.BOX_RATE / hz))
            self.assertAlmostEqual(t.data[common.LEAD_ZEROS], 0.0, places=12)
            self.assertLess(t.data[common.LEAD_ZEROS - 1], 0.0)
            self.assertGreater(t.data[common.LEAD_ZEROS + 1], 0.0)
        self.assertEqual(round(common.BOX_RATE / 450, 6), 49.0)   # K1 plays exactly 49 Hz

    def test_amp_curves_reach_minus_60_db(self):
        k1 = self.voices["K1"].notes[0]
        self.assertLess(db_rel(note_gain(k1, classic.K1["t60_ms"]), k1.level), -59.0)
        self.assertAlmostEqual(note_gain(k1, 0.0), k1.level, places=3)
        for n in self.voices["S1"].notes[:2]:
            t60 = 1000.0 / n.amp["rate"]
            self.assertLess(db_rel(note_gain(n, t60), n.level), -59.0)
        for n in (self.voices["K1"].notes + self.voices["S1"].notes + self.voices["SH1"].notes):
            self.assertEqual(note_gain(n, n.gate_ms), 0.0, "every note frees itself at its gate")

    def test_envelope_tables(self):
        wires = {t.name: t for t in self.voices["S1"].tables}["s1_wire_env"].data
        sh = self.voices["SH1"].tables[0].data
        for env in (wires, sh):
            self.assertEqual(env.min() >= 0.0, True)
            self.assertAlmostEqual(env.max(), 1.0, places=9)
            self.assertEqual(env[-1], 0.0)
        hold = int(classic.S1["wire_hold_ms"] * common.BOX_RATE / 1000.0)
        self.assertTrue(np.all(wires[:hold] == 1.0))
        t60_i = int(round((classic.S1["wire_hold_ms"] + classic.S1["wire_t60_ms"]) * common.BOX_RATE / 1000.0))
        self.assertLess(common.db(wires[t60_i]), -59.0)
        self.assertEqual(sh[0], 0.0, "the shaker swells in from zero")
        peak_ms = 1000.0 * np.argmax(sh) / common.BOX_RATE
        self.assertAlmostEqual(peak_ms, classic.SH1["rise_ms"], delta=1.0)
        back = int(classic.SH1["back_ms"] * common.BOX_RATE / 1000.0)
        self.assertGreater(sh[back], sh[back - int(0.008 * common.BOX_RATE)], "the back stroke lifts the envelope")

    def test_tier_a_sketch_decays(self):
        """Envelope table times white noise (the SH1 note without its filter) falls below -60 dB by its end."""
        env = self.voices["SH1"].tables[0].data
        noise = np.random.default_rng(0).uniform(-1, 1, len(env))
        y = env * noise
        n = int(0.010 * common.BOX_RATE)
        self.assertLess(common.db(np.sqrt(np.mean(y[-n:] ** 2))) - common.db(np.max(np.abs(y))), -55.0)


if __name__ == "__main__":
    unittest.main()
