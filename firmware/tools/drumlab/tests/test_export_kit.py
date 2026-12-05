"""export_kit: the checked-in kit (firmware/CIRCUITPY/sounds/kit) and previews (firmware/sounds-preview) follow the
kit contract, and one voice played from kit.json alone through boxsim matches its preview."""
import copy
import json
import math
import os
import unittest
import wave

import numpy as np

from drumlab import common, export_kit

KIT_JSON = os.path.join(export_kit.KIT_DIR, "kit.json")


def load_kit():
    with open(KIT_JSON) as f:
        return json.load(f)


def wav_info(path):
    with wave.open(path, "rb") as w:
        return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype(), w.getnframes()


@unittest.skipUnless(os.path.exists(KIT_JSON), "no exported kit; run python3 -m drumlab.export_kit")
class KitContract(unittest.TestCase):
    def setUp(self):
        self.kit = load_kit()

    def test_validates(self):
        export_kit.validate_kit(self.kit, export_kit.KIT_DIR)

    def test_every_drum_once_in_order(self):
        self.assertEqual(list(self.kit["voices"]), list(common.DRUMS))
        self.assertEqual(set(export_kit.PICKS), set(common.DRUMS))

    def test_only_the_hats_choke(self):
        for d, v in self.kit["voices"].items():
            self.assertEqual(v["choke"], "hats" if d in ("hat_closed", "hat_open") else None, d)

    def test_tables_exist_with_matching_length(self):
        used = set()
        for v in self.kit["voices"].values():
            for n in v["notes"]:
                used.add(n["table"])
                if n["ring"]:
                    used.add(n["ring"]["table"])
        self.assertTrue(used <= set(self.kit["tables"]))
        for name, t in self.kit["tables"].items():
            path = os.path.join(export_kit.KIT_DIR, t["file"])
            self.assertTrue(os.path.exists(path), path)
            q = export_kit.read_table(path)
            self.assertEqual(len(q), t["length"], name)
            self.assertTrue(np.all(q[: common.LEAD_ZEROS] == 0) or t["loop_start"] == 0, f"{name}: lead zeros")

    def test_tables_stored_once(self):
        seen = {}
        for name, t in self.kit["tables"].items():
            q = export_kit.read_table(os.path.join(export_kit.KIT_DIR, t["file"]))
            key = (q.tobytes(), t["loop_start"], t["loop_end"])
            self.assertNotIn(key, seen, f"{name} duplicates {seen.get(key)}")
            seen[key] = name
        for shared in ("noise_a", "noise_b", "dc16", "metal"):
            self.assertIn(shared, self.kit["tables"])
        # the open hat and the cymbal share the one metal table
        tabs = lambda d: {n["table"] for n in self.kit["voices"][d]["notes"]}   # noqa: E731
        self.assertIn("metal", tabs("hat_open") & tabs("cymbal"))

    def test_drive_holds_only_kit_files(self):
        files = set(os.listdir(export_kit.KIT_DIR))
        want = {t["file"] for t in self.kit["tables"].values()} | {"kit.json", "CREDITS.txt"}
        self.assertEqual(files, want)

    def test_every_wav_is_22050_mono_int16(self):
        paths = [os.path.join(export_kit.KIT_DIR, t["file"]) for t in self.kit["tables"].values()]
        paths += [os.path.join(export_kit.PREVIEW_DIR, d + ".wav") for d in common.DRUMS]
        for p in paths:
            ch, width, rate, comp, frames = wav_info(p)
            self.assertEqual((ch, width, rate, comp), (1, 2, common.BOX_RATE, "NONE"), p)
            self.assertGreater(frames, 0, p)

    def test_previews_are_full_length(self):
        for d, v in self.kit["voices"].items():
            frames = wav_info(os.path.join(export_kit.PREVIEW_DIR, d + ".wav"))[4]
            self.assertEqual(frames, math.ceil(v["length_ms"] * common.BOX_RATE / 1000.0), d)

    def test_ram_total_reported(self):
        rows, total = export_kit.ram_report(self.kit)
        self.assertEqual(total, sum(2 * t["length"] for t in self.kit["tables"].values()))
        self.assertEqual(len(rows), len(self.kit["tables"]))
        print(f"\nkit tables: {total} bytes ({total / 1024:.1f} KB) in {len(rows)} tables"
              + ("  OVER 110 KB" if total > export_kit.RAM_FLAG_BYTES else ""))

    def test_kick_at_full_level(self):
        self.assertEqual(self.kit["voices"]["kick"]["level"], 1.0)
        for d, v in self.kit["voices"].items():
            self.assertLessEqual(v["level"], export_kit.LEVEL_MAX, d)

    def test_loudness_balanced(self):
        # every voice within 3 dB of its target, except a voice at the level cap, which may sit under it (reported)
        loud = {}
        for d in common.DRUMS:
            y, rate = common.read_wav(os.path.join(export_kit.PREVIEW_DIR, d + ".wav"))
            loud[d] = export_kit.short_term_lufs(y, rate)
        under = []
        for d, lu in loud.items():
            off = lu - loud["kick"] - export_kit.QUIETER.get(d, 0.0)
            self.assertLessEqual(off, 3.0, f"{d}: {off:+.2f} dB over its target")
            if self.kit["voices"][d]["level"] >= export_kit.LEVEL_MAX:
                if off < -3.0:
                    under.append(f"{d} {off:+.1f} dB")
            else:
                self.assertGreaterEqual(off, -3.0, f"{d}: {off:+.2f} dB under its target below the level cap")
        if under:
            print("\nat the level cap, under their loudness target: " + ", ".join(under))

    def test_set_levels_caps_instead_of_scaling_the_kit(self):
        kit = {"voices": {"kick": {}, "snare": {}, "hat_closed": {}}}
        loud = {"kick": -20.0, "snare": -30.0, "hat_closed": -21.0}      # snare needs +10 dB, the hat -2 dB
        peak = {"kick": 0.5, "snare": 0.3, "hat_closed": 0.3}
        levels, short = export_kit.set_levels(kit, loud, peak)
        self.assertEqual(levels["kick"], 1.0)
        self.assertEqual(levels["snare"], 1.0)
        self.assertAlmostEqual(short["snare"], 10.0, delta=0.01)
        self.assertAlmostEqual(levels["hat_closed"], common.undb(-2.0), delta=1e-3)
        self.assertEqual(short["hat_closed"], 0.0)

    def test_credits(self):
        with open(os.path.join(export_kit.KIT_DIR, "CREDITS.txt")) as f:
            text = f.read()
        self.assertIn("Copyright 2012-2016 Emilie Gillet.", text)
        self.assertIn("Copyright (c) 1995-2023 Perry R. Cook and Gary P. Scavone", text)
        self.assertEqual(text.count("Permission is hereby granted"), 2)
        self.assertNotIn("models/", text)
        self.assertNotIn("\u2014", text)
        self.assertNotIn("\u2013", text)


class Validation(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(KIT_JSON), "no exported kit")
    def test_rejects_broken_kits(self):
        kit = load_kit()
        bad = []
        k = copy.deepcopy(kit)
        k["voices"]["kick"]["notes"][0]["table"] = "nope"
        bad.append(k)
        k = copy.deepcopy(kit)
        k["voices"]["kick"]["layer"] = 1
        bad.append(k)
        k = copy.deepcopy(kit)
        k["voices"]["kick"]["level"] = 50.0                          # asks synthio for amplitude over 1
        bad.append(k)
        k = copy.deepcopy(kit)
        k["voices"]["hat_open"]["notes"][0]["filter"]["hz"] = 12000.0  # above what the Biquad can place
        bad.append(k)
        k = copy.deepcopy(kit)
        del k["voices"]["rim"]
        bad.append(k)
        k = copy.deepcopy(kit)
        k["tables"]["metal"]["loop_end"] = k["tables"]["metal"]["length"] + 1
        bad.append(k)
        for b in bad:
            with self.assertRaises(AssertionError):
                export_kit.validate_kit(b)

    def test_k_weighting_1k_is_flat(self):
        # a full-scale 1 kHz sine reads about -3.01 LUFS (BS.1770 is tuned so 1 kHz passes at about 0 dB)
        t = np.arange(int(4 * common.BOX_RATE)) / common.BOX_RATE
        self.assertAlmostEqual(export_kit.short_term_lufs(np.sin(2 * np.pi * 1000 * t)), -3.01, delta=0.15)


@unittest.skipUnless(os.access(export_kit.UPY, os.X_OK) and os.path.exists(KIT_JSON), "upy-box or kit missing")
class RoundTrip(unittest.TestCase):
    def test_voice_from_kit_json_alone_matches_preview(self):
        kit = load_kit()
        for drum in ("snare", "hat_open"):        # a one-shot model render, and two notes on a shared table + ring
            y = export_kit.run_boxsim(export_kit.play_plan(kit, export_kit.KIT_DIR, drum))
            p, rate = common.read_wav(os.path.join(export_kit.PREVIEW_DIR, drum + ".wav"))
            self.assertEqual(rate, common.BOX_RATE)
            self.assertEqual(len(y), len(p))
            rms = lambda x: math.sqrt(float(np.mean(x ** 2)) + 1e-30)   # noqa: E731
            self.assertLess(abs(common.db(rms(y) / rms(p))), 0.5, drum)
            self.assertLess(common.db(rms(y - p) / rms(p)), -40.0, drum)

    def test_recipe_changes(self):
        # decay_ms shortens, pitch is clamped to 2x, volume scales, tone_hz filters: each changes the render
        kit = load_kit()
        d = "tom_mid"
        rms = lambda x: math.sqrt(float(np.mean(x ** 2)) + 1e-30)   # noqa: E731
        base = export_kit.run_boxsim(export_kit.play_plan(kit, export_kit.KIT_DIR, d))
        short = export_kit.run_boxsim(export_kit.play_plan(kit, export_kit.KIT_DIR, d, decay_ms=100))
        cut = int(0.16 * common.BOX_RATE)                       # 100 ms + 20 ms release + block rounding
        self.assertGreater(rms(base[cut:]), 0.01 * rms(base))                  # the full hit still rings there
        self.assertLess(rms(short[cut:]), 0.01 * rms(base[cut:]))              # the cut one is silent
        np.testing.assert_array_equal(short[:int(0.09 * common.BOX_RATE)], base[:int(0.09 * common.BOX_RATE)])
        half = export_kit.run_boxsim(export_kit.play_plan(kit, export_kit.KIT_DIR, d, volume=0.5))
        self.assertAlmostEqual(common.db(rms(half) / rms(base)), -6.02, delta=0.3)
        hi = export_kit.play_plan(kit, export_kit.KIT_DIR, d, pitch=kit["voices"][d]["root_hz"] * 10)
        self.assertAlmostEqual(hi["voices"][d]["notes"][0]["frequency"],
                               kit["voices"][d]["notes"][0]["frequency"] * 2.0)
        dark = export_kit.play_plan(kit, export_kit.KIT_DIR, d, tone_hz=20000)
        self.assertEqual(dark["voices"][d]["notes"][0]["filter"], {"mode": "LOW_PASS", "hz": 9700.0, "q": 0.7})
        hat = export_kit.play_plan(kit, export_kit.KIT_DIR, "hat_open", tone_hz=500)
        self.assertEqual(hat["voices"]["hat_open"]["notes"][0]["filter"]["mode"], "BAND_PASS")   # keeps its own


if __name__ == "__main__":
    unittest.main()
