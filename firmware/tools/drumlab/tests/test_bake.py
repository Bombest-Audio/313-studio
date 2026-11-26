"""bake.py and boxsim: resampler, packing, seams, limits, sidecars, and one golden through the fork's synthio."""
import json
import os
import subprocess
import tempfile
import unittest

import numpy as np
from scipy import signal

from drumlab import bake, common
from drumlab.common import BOX_RATE, LEAD_ZEROS, MAX_TABLE, MODEL_RATE, ZERO_TAIL

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPY = os.path.join(HERE, "out", "upy-build", "upy-box")
RUN_BOX = os.path.join(HERE, "boxsim", "run_box.py")


def sine(hz, secs, rate=MODEL_RATE, amp=0.8):
    return amp * np.sin(2 * np.pi * hz * np.arange(int(secs * rate)) / rate)


def decaying(hz, secs, t60, rate=MODEL_RATE):
    t = np.arange(int(secs * rate)) / rate
    return 0.9 * np.sin(2 * np.pi * hz * t) * 10 ** (-3 * t / t60)


class Resampler(unittest.TestCase):
    def test_length(self):
        for n in (48000, 4800, 12345):
            y = bake.resample_to_box(np.zeros(n), MODEL_RATE)
            self.assertEqual(len(y), int(np.ceil(n * 147 / 320)))

    def test_passband_1k(self):
        y = bake.resample_to_box(sine(1000, 1.0, amp=0.5), MODEL_RATE)
        mid = y[2000:-2000]
        rms_in = 0.5 / np.sqrt(2)
        self.assertLess(abs(common.db(np.sqrt(np.mean(mid ** 2)) / rms_in)), 0.1)
        f, p = signal.periodogram(mid, BOX_RATE)
        self.assertAlmostEqual(f[np.argmax(p)], 1000, delta=2)


class Packing(unittest.TestCase):
    def test_oneshot(self):
        q, s = bake.bake(common.Table("k", decaying(80, 0.4, 0.2), pack="oneshot"))
        self.assertEqual(q.dtype, np.int16)
        self.assertTrue(np.all(q[:LEAD_ZEROS] == 0))
        self.assertTrue(np.all(q[-ZERO_TAIL:] == 0))
        self.assertEqual(s["loop_end"], len(q))
        self.assertEqual(s["loop_end"] - s["loop_start"], ZERO_TAIL)
        self.assertAlmostEqual(s["root_hz"], BOX_RATE / ZERO_TAIL)
        self.assertAlmostEqual(s["peak_db"], -1.0, delta=0.05)
        self.assertNotEqual(q[LEAD_ZEROS + 5], 0)

    def test_trim(self):
        # 1 s render of a 100 ms T60 decay: the -60 dB trim keeps about 100 ms
        q, s = bake.bake(common.Table("t", decaying(200, 1.0, 0.1), pack="oneshot"))
        body = s["loop_start"] - LEAD_ZEROS
        self.assertLess(body, int(0.13 * BOX_RATE))
        self.assertGreater(body, int(0.08 * BOX_RATE))

    def test_deterministic(self):
        t = common.Table("d", decaying(150, 0.3, 0.2))
        a, _ = bake.bake(t)
        b, _ = bake.bake(t)
        self.assertTrue(np.array_equal(a, b))

    def _seam_ok(self, q, ls):
        x = q.astype(np.float64) / 32768.0
        # second difference (deviation from a straight-line continuation) across both seams
        head_seam = x[ls] - (2 * x[ls - 1] - x[ls - 2])
        wrap = np.concatenate([x[-2:], x[ls:ls + 1]])
        wrap_seam = wrap[2] - (2 * wrap[1] - wrap[0])
        inner = np.max(np.abs(np.diff(x[ls:], 2)))
        return abs(head_seam), abs(wrap_seam), inner

    def test_headloop_seam(self):
        for hz in (55.0, 97.3, 180.0, 540.0):
            t = common.Table("h", decaying(hz, 0.6, 0.8), pack="headloop", head_ms=60, loop_hz=hz, xfade_ms=15)
            q, s = bake.bake(t)
            L = s["loop_end"] - s["loop_start"]
            self.assertEqual(L, int(round(BOX_RATE / hz)))
            self.assertAlmostEqual(s["loop_hz"], BOX_RATE / L)
            self.assertEqual(s["loop_start"], LEAD_ZEROS + int(round(60 * BOX_RATE / 1000)))
            self.assertEqual(s["loop_end"], len(q))
            hs, ws, inner = self._seam_ok(q, s["loop_start"])
            self.assertLess(hs, 0.01, f"{hz} Hz head seam")
            self.assertLess(ws, 0.01, f"{hz} Hz wrap seam")

    def test_loop_as_authored(self):
        q, s = bake.bake(common.BUILTINS["dc16"])
        self.assertEqual(len(q), 16)
        self.assertTrue(np.all(q == common.INT16_MAX))
        self.assertEqual((s["loop_start"], s["loop_end"]), (0, 16))

    def test_max_table(self):
        with self.assertRaises(AssertionError):
            bake.bake(common.Table("long", 0.5 * np.ones(int(0.8 * MODEL_RATE)), pack="oneshot"))

    def test_sidecar_keys(self):
        _, s = bake.bake(common.Table("s", decaying(100, 0.2, 0.2), meta={"model": "x", "licence": "original"}))
        for k in ("name", "pack", "root_hz", "loop_start", "loop_end", "length", "ram_bytes", "peak_db", "rms_db",
                  "model", "licence"):
            self.assertIn(k, s)
        self.assertEqual(s["ram_bytes"], 2 * s["length"])
        self.assertLessEqual(s["length"], MAX_TABLE)


class BakeVoice(unittest.TestCase):
    def test_plan_fragment(self):
        v = common.Voice(tables=[common.Table("body", decaying(60, 0.3, 0.3))],
                         notes=[common.NoteSpec("body", ratio=2.0, gate_ms=400),
                                common.ring_noise_note(gate_ms=50, filter={"mode": "HIGH_PASS", "hz": 3000,
                                                                           "q": 0.7})])
        with tempfile.TemporaryDirectory() as d:
            fr = bake.bake_voice(v, d, name="kick", prefix="k_")
            self.assertIn("k_body", fr["tables"])
            self.assertIn("noise_a", fr["tables"])
            self.assertIn("noise_b", fr["tables"])
            n0 = fr["voices"]["kick"]["notes"][0]
            t = fr["tables"]["k_body"]
            self.assertAlmostEqual(n0["frequency"], 2.0 * BOX_RATE / (t["loop_end"] - t["loop_start"]))
            self.assertTrue(os.path.exists(os.path.join(d, "k_body.wav")))
            self.assertTrue(os.path.exists(os.path.join(d, "k_body.json")))
            plan = bake.make_plan([fr], [{"sample": 700, "voice": "kick"}], 4096)
            self.assertEqual(plan["events"][0]["sample"] % common.GRID, 0)


@unittest.skipUnless(os.access(UPY, os.X_OK), "upy-box not built")
class BoxsimGolden(unittest.TestCase):
    def test_oneshot_1k_plays_1to1(self):
        v = common.Voice(tables=[common.Table("sine1k", sine(1000, 0.2), pack="oneshot")],
                         notes=[common.NoteSpec("sine1k", gate_ms=600000)])
        with tempfile.TemporaryDirectory() as d:
            fr = bake.bake_voice(v, d, name="s")
            plan = bake.make_plan([fr], [{"sample": 0, "voice": "s"}], 6144)
            with open(os.path.join(d, "plan.json"), "w") as f:
                json.dump(plan, f)
            out = os.path.join(d, "o.raw")
            subprocess.run([UPY, "-X", "heapsize=32M", RUN_BOX, os.path.join(d, "plan.json"), out], check=True,
                           timeout=60)
            y = np.fromfile(out, "<i2").astype(np.float64)
            q, _ = common.read_wav(os.path.join(d, "sine1k.wav"))
            q = q * 32768
        nz = np.nonzero(y)[0]
        # the DDS reads table[1] first, so the output is the table shifted by one: LEAD_ZEROS - 1 leading zeros
        self.assertEqual(nz[0], LEAD_ZEROS - 1)
        body = q[LEAD_ZEROS: len(q) - ZERO_TAIL]
        got = y[LEAD_ZEROS - 1: LEAD_ZEROS - 1 + len(body)]
        # each note leaves synthio at half scale (word * loudness >> 16); the 600 s envelope still loses about one
        # step of loudness per block, so allow 0.05% of full scale
        err = np.max(np.abs(got - body * 32765 / 65536))
        self.assertLessEqual(err, 16.0)
        self.assertGreater(np.corrcoef(got, body)[0, 1], 0.99999)
        self.assertTrue(np.all(y[LEAD_ZEROS - 1 + len(body):] == 0))

    def _run(self, d, fragments, events, length):
        plan = bake.make_plan(fragments, events, length)
        with open(os.path.join(d, "plan.json"), "w") as f:
            json.dump(plan, f)
        out = os.path.join(d, "o.raw")
        subprocess.run([UPY, "-X", "heapsize=32M", RUN_BOX, os.path.join(d, "plan.json"), out], check=True,
                       timeout=60)
        return np.fromfile(out, "<i2").astype(np.float64) / 32768.0

    def test_amp_lfo_cancels_the_gate(self):
        # a flat curve at level 0.8 under a fitted gate plays flat on the real synthio (Note.amplitude is clamped at
        # 1, so this only works because fit_gate keeps level * compensation under 1)
        n = 100
        cyc = common.Table("cyc", np.sin(2 * np.pi * np.arange(n) / n), rate=BOX_RATE, pack="loop", peak_db=None)
        dur = 300.0
        gate = common.fit_gate(common.flat(1.0), dur, 0.8)
        v = common.Voice(tables=[cyc], notes=[common.NoteSpec("cyc", level=0.8, gate_ms=gate,
                                                              amp=common.amp_lfo(common.flat(1.0), dur, gate))])
        with tempfile.TemporaryDirectory() as d:
            y = self._run(d, [bake.bake_voice(v, d, name="v")], [{"sample": 0, "voice": "v"}], 8192)
        peaks = [np.max(np.abs(y[b * 256: (b + 1) * 256])) for b in range(1, int(dur / 11.61))]
        np.testing.assert_allclose(peaks, 0.8 * 0.5, rtol=0.03)   # each note leaves synthio at half scale
        with self.assertRaises(AssertionError):                      # level 1 cannot be compensated: refused
            common.NoteSpec("cyc", level=1.0, gate_ms=gate, amp=common.amp_lfo(common.flat(1.0), dur, gate))

    def test_lfo_lines_up_with_the_note(self):
        # synthio reads a fresh LFO one block ahead; phase_offset cancels it, so a tail delayed by three blocks
        # starts on block 3, not block 2
        n = 100
        cyc = common.Table("cyc", np.sin(2 * np.pi * np.arange(n) / n), rate=BOX_RATE, pack="loop", peak_db=None)
        dur = 32 * common.LFO_LEAD_MS                                # one LFO point per block, as a live clap tail would
        amp = common.amp_lfo(common.delayed_tail(3 * common.LFO_LEAD_MS, 300.0), dur, dur + 80.0)
        v = common.Voice(tables=[cyc], notes=[common.NoteSpec("cyc", level=0.5, gate_ms=dur + 80.0, amp=amp)])
        with tempfile.TemporaryDirectory() as d:
            y = self._run(d, [bake.bake_voice(v, d, name="v")], [{"sample": 0, "voice": "v"}], 2048)
        self.assertLess(np.max(np.abs(y[2 * 256: 3 * 256])), 0.01)
        self.assertGreater(np.max(np.abs(y[3 * 256 + 64: 4 * 256])), 0.2)

    def test_choke_cuts(self):
        # a 0.5 s tone on voice "a"; voice "b" (same choke group, quiet tick) hits at 2048 and must cut "a" within
        # about two blocks of its 20 ms release
        tone = common.Voice(tables=[common.Table("tone", sine(300, 0.5), pack="oneshot")],
                            notes=[common.NoteSpec("tone", gate_ms=5000, release_ms=20)])
        tick = common.Voice(tables=[common.Table("tick", sine(300, 0.005), pack="oneshot")],
                            notes=[common.NoteSpec("tick", level=0.01, gate_ms=5000, release_ms=20)])
        with tempfile.TemporaryDirectory() as d:
            fa = bake.bake_voice(tone, d, name="a", choke="g")
            fb = bake.bake_voice(tick, d, name="b", choke="g")
            plan = bake.make_plan([fa, fb], [{"sample": 0, "voice": "a"}, {"sample": 2048, "voice": "b"}], 8192)
            with open(os.path.join(d, "plan.json"), "w") as f:
                json.dump(plan, f)
            out = os.path.join(d, "o.raw")
            subprocess.run([UPY, "-X", "heapsize=32M", RUN_BOX, os.path.join(d, "plan.json"), out], check=True,
                           timeout=60)
            y = np.fromfile(out, "<i2").astype(np.float64) / 32768.0
        self.assertGreater(np.max(np.abs(y[1024:2048])), 0.3)
        self.assertLess(np.max(np.abs(y[2048 + 3 * 256:])), 0.01)


if __name__ == "__main__":
    unittest.main()
