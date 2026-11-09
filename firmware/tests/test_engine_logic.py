"""Tests for the hardware-free parts of the 313 engine. Run from the repo root:
    python3 -m unittest discover -s firmware/tests -v
They run on CPython; the same modules run on CircuitPython on the box."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIRCUITPY = os.path.join(ROOT, "CIRCUITPY")
sys.path.insert(0, os.path.join(CIRCUITPY, "lib"))
sys.path.insert(0, CIRCUITPY)

import box  # noqa: E402
from box import hooks, mapping  # noqa: E402
from box import project as P  # noqa: E402
from box.controls import Controls  # noqa: E402
from box.link import LineDecoder, encode  # noqa: E402
from box.sequencer import Beat  # noqa: E402


def starter_text():
    with open(os.path.join(CIRCUITPY, "project.json")) as f:
        return f.read()


class ProjectTests(unittest.TestCase):
    def test_starter_project_is_clean(self):
        p, errors = P.load(starter_text())
        self.assertEqual(errors, [])
        self.assertEqual(len(p["pads"]), 16)
        self.assertTrue(all(name in p["sounds"] for name in p["pads"]))
        self.assertEqual(p["beat"]["patterns"][0]["kick"], "x...x...x..x....")

    def test_bad_json_falls_back_to_something_playable(self):
        p, errors = P.load("{not json")
        self.assertTrue(errors)
        self.assertIn("beep", p["sounds"])

    def test_out_of_range_values_are_clamped_and_reported(self):
        p, errors = P.load('{"sounds": {"a": {"pitch": 99999, "volume": 3}}, "pads": ["a"], "beat": {"tempo": 400}}')
        self.assertEqual(p["sounds"]["a"]["pitch"], 12000)
        self.assertEqual(p["sounds"]["a"]["volume"], 1)
        self.assertEqual(p["beat"]["tempo"], P.TEMPO_MAX)
        self.assertEqual(len(errors), 3)

    def test_unknown_pad_sound_is_dropped(self):
        p, errors = P.load('{"sounds": {"a": {}}, "pads": ["a", "nope"]}')
        self.assertIsNone(p["pads"][1])
        self.assertTrue(any("nope" in e for e in errors))

    def test_patterns_are_normalised(self):
        p, _ = P.load('{"sounds": {"a": {}}, "beat": {"patterns": [{"a": "x1X"}]}}')
        self.assertEqual(p["beat"]["patterns"][0]["a"], "xxx" + "." * 13)

    def test_set_path(self):
        p, _ = P.load(starter_text())
        self.assertIsNone(P.set_path(p, "sounds.kick.decay_ms", 500))
        self.assertEqual(p["sounds"]["kick"]["decay_ms"], 500)
        self.assertIsNone(P.set_path(p, "pads.0", "snare"))
        self.assertIn("no such", P.set_path(p, "sounds.kick.decayy", 1))
        self.assertIn("no such", P.set_path(p, "sounds.nope.pitch", 1))


class BeatTests(unittest.TestCase):
    def make(self, tempo=120, swing=0.0):
        b = Beat()
        b.load({"tempo": tempo, "swing": swing, "current": 0, "chain": [],
                "patterns": [{"kick": "x...x...x...x...", "hat": "xxxxxxxxxxxxxxxx"}]})
        return b

    def test_step_length(self):
        self.assertAlmostEqual(self.make().step_seconds(), 0.125)

    def test_ticks_play_steps_on_time(self):
        b = self.make()
        b.play(now=0.0)
        self.assertEqual(b.tick(0.0), [(0, ["kick", "hat"])])
        self.assertEqual(b.tick(0.1), [])
        self.assertEqual(b.tick(0.125), [(1, ["hat"])])

    def test_stall_does_not_burst(self):
        b = self.make()
        b.play(now=0.0)
        b.tick(0.0)
        self.assertLessEqual(len(b.tick(10.0)), 2)
        self.assertEqual(b.tick(10.01), [])

    def test_swing_delays_the_offbeat(self):
        b = self.make(swing=0.2)
        b.play(now=0.0)
        b.tick(0.0)
        self.assertEqual(b.tick(0.125), [])            # step 1 is late
        self.assertEqual(len(b.tick(0.150)), 1)        # 0.125 * 1.2
        self.assertEqual(b.tick(0.249), [])
        self.assertEqual(len(b.tick(0.250)), 1)        # step 2 back on the grid

    def test_tempo_is_clamped(self):
        b = self.make()
        b.tempo += 500
        self.assertEqual(b.tempo, 180)
        b.tempo = 1
        self.assertEqual(b.tempo, 60)

    def test_chain_moves_each_bar(self):
        b = self.make()
        b.patterns.append({"kick": "." * 16})
        b.chain = [0, 1]
        b.play(now=0.0)
        t = 0.0
        b.tick(t)
        self.assertEqual(b.current, 0)
        for _ in range(16):
            t += 0.125
            b.tick(t)
        self.assertEqual(b.current, 1)

    def test_editing(self):
        b = self.make()
        b.toggle("snare", 4)
        self.assertTrue(b.is_on("snare", 4))
        b.clear()
        self.assertEqual(b.sounds_at(0), [])
        b.select(3)
        self.assertEqual(len(b.patterns), 4)
        b.next_pattern()
        self.assertEqual(b.current, 0)


class ControlsTests(unittest.TestCase):
    pads = ["kick", "snare"] + [None] * 14

    def test_plain_pad_plays(self):
        self.assertEqual(Controls().pad_down(0, self.pads, 0), [("play_pad", 0)])

    def test_sound_mode_selects_then_exits(self):
        c = Controls()
        c.key_down("SOUND", 0)
        acts = c.pad_down(1, self.pads, 0)
        self.assertIn(("select_sound", 1), acts)
        self.assertIsNone(c.mode)
        self.assertEqual(c.selected_pad, 1)

    def test_step_mode_toggles_steps_of_selected_sound(self):
        c = Controls()
        c.key_down("STEP", 0)
        self.assertEqual(c.pad_down(5, self.pads, 0), [("toggle_step", "kick", 5)])
        c.key_down("STEP", 0)
        self.assertIsNone(c.mode)

    def test_mute_toggles(self):
        c = Controls()
        c.key_down("MUTE", 0)
        self.assertEqual(c.pad_down(1, self.pads, 0), [("mute", "snare", True)])
        self.assertEqual(c.pad_down(1, self.pads, 0), [("mute", "snare", False)])

    def test_tap_tempo(self):
        c = Controls()
        c.key_down("TEMPO", 0)
        acts = []
        for i in range(4):
            acts = c.pad_down(0, self.pads, i * 0.5)
        self.assertIn(("tempo", 120), acts)

    def test_live_records(self):
        c = Controls()
        c.key_down("LIVE", 0)
        self.assertIn(("record", "kick"), c.pad_down(0, self.pads, 0))


class HookTests(unittest.TestCase):
    def setUp(self):
        hooks.reset()

    def test_crash_is_caught_reported_and_paused(self):
        calls = []

        @box.on_pad
        def bad(n):
            calls.append(n)
            raise ValueError("boom")

        hooks.fire_pad(3)
        hooks.fire_pad(4)
        self.assertEqual(calls, [3])                    # paused after the first crash
        self.assertEqual(len(hooks.errors), 1)
        name, line, text = hooks.errors[0]
        self.assertEqual(name, "bad")
        self.assertIn("boom", text)

    def test_error_line(self):
        tb = 'Traceback:\n  File "code.py", line 3\n  File "my_box.py", line 12, in faster\nAttributeError: x'
        self.assertEqual(hooks.error_line(tb), 12)

    def test_timers(self):
        ticks = []

        @box.every(0.1)
        def t():
            ticks.append(1)

        for i in range(11):
            hooks.run_timers(i * 0.1 + 1e-9)
        self.assertGreaterEqual(len(ticks), 10)

    def test_bad_swipe_direction(self):
        with self.assertRaises(ValueError):
            box.on_swipe("sideways")

    def test_starter_my_box_imports_without_hardware(self):
        sys.modules.pop("my_box", None)
        import my_box  # noqa: F401
        self.assertIn("pad_hit", hooks.summary())
        before = box.beat.current
        hooks.fire_pad(15)
        self.assertEqual(hooks.errors, [])
        self.assertEqual(box.beat.current, before)      # only one pattern: next wraps to itself


class LinkTests(unittest.TestCase):
    def test_round_trip_and_noise(self):
        d = LineDecoder()
        text = "hello from print()\r\n" + encode({"ev": "pad", "n": 3}) + "\r\n" + encode({"cmd": "x"})[:8]
        self.assertEqual(d.feed(text), [{"ev": "pad", "n": 3}])
        self.assertEqual(d.feed(encode({"cmd": "x"})[8:] + "\n"), [{"cmd": "x"}])

    def test_bad_json_is_counted_not_raised(self):
        d = LineDecoder()
        self.assertEqual(d.feed("@313 {oops\n"), [])
        self.assertEqual(d.bad, 1)


class MappingTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(mapping.resolve("selected.tone_hz", "kick"), "sounds.kick.tone_hz")
        self.assertIsNone(mapping.resolve("selected.tone_hz", None))
        self.assertEqual(mapping.resolve("fx.echo.mix", "kick"), "fx.echo.mix")
        self.assertIsNone(mapping.resolve("sounds.kick.wave", "kick"))     # not drivable
        self.assertIsNone(mapping.resolve("none", "kick"))

    def test_tilt_pitch(self):
        spec = {"min": -12, "max": 12}
        self.assertAlmostEqual(mapping.tilt_value(1.0, spec, base=110), 220)
        self.assertAlmostEqual(mapping.tilt_value(0.0, spec, base=110), 110)


if __name__ == "__main__":
    unittest.main()
